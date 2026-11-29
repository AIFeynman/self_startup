"""第 11 课综合项目：一支 AI 软件团队（lead + builders + reviewer + 验收门 + 人批准）在 minishop 上真改代码。

每个 builder 在自己的 git worktree 里干活，只能改工单授权的文件；工单测试过了才提交到自己的分支；
integrate 节点串行合并到 main，冲突就退回重做；全部合并后独立评审看 diff、跑全量 pytest，最后 interrupt 等人批准再回写。
"""
from __future__ import annotations

import json
import operator
import subprocess
import time
from pathlib import Path
from typing import Annotated, TypedDict

import ss
import team_lab as L


def git(root, *args) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "user.name=team", "-c", "user.email=team@local", *args], cwd=str(root), capture_output=True, text=True)


def setup_repo(name: str = "minishop-team") -> Path:
    root = L.make_shop(name)
    (root / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init: minishop with failing tests")
    git(root, "branch", "-M", "main")
    return root


def failing_summary(root) -> str:
    r = L.pytest_run(root)
    return r["tail"].split("short test summary info")[-1].strip()


def plan_tickets(root) -> list[dict]:
    files = [str(f.relative_to(root)) for f in sorted(root.rglob("*.py")) if ".git" not in f.parts]
    prompt = (f"项目文件：\n{chr(10).join(files)}\n\npytest 失败摘要：\n{failing_summary(root)}\n\n"
              "把修复工作拆成工单。一个工单负责一个源码文件和它对应的测试文件。输出 JSON："
              "{\"tickets\": [{\"id\": \"T1\", \"title\": \"…\", \"files\": [\"minishop/xxx.py\"], \"tests\": [\"tests/test_xxx.py\"], \"acceptance\": \"…\"}]}")
    plan = L.ask_json(prompt, "你是技术负责人，负责拆解任务。工单要可独立并行，验收标准必须是可运行的测试。你不写代码。", agent="lead")
    return plan.get("tickets", [])


def check_plan(root, tickets: list[dict]) -> tuple[list[dict], list[str]]:
    """确定性检查 Lead 的拆解：失败的测试文件都要有工单覆盖；同一个源码文件只能归一张工单（否则合并）。"""
    notes, merged = [], []
    for t in tickets:
        hit = next((m for m in merged if set(m["files"]) & set(t["files"])), None)
        if hit:
            hit["files"] = sorted(set(hit["files"]) | set(t["files"]))
            hit["tests"] = sorted(set(hit["tests"]) | set(t["tests"]))
            hit["title"] += " + " + t["title"]
            notes.append(f"{t['id']} 与 {hit['id']} 改同一文件，已合并")
        else:
            merged.append(dict(t))
    failing = {line.split("::")[0].split()[-1] for line in failing_summary(root).splitlines() if line.startswith("FAILED")}
    covered = {x for t in merged for x in t["tests"]}
    for i, f in enumerate(sorted(failing - covered)):
        src = "minishop/" + Path(f).name.replace("test_", "")
        merged.append({"id": f"T-补{i + 1}", "title": f"修复 {f}（Lead 漏派，调度器补单）", "files": [src], "tests": [f], "acceptance": f"{f} 全部通过"})
        notes.append(f"{f} 没有工单覆盖，已补单")
    for t in merged:
        t.update(status="todo", attempts=0, max_attempts=3, owner="", last_error="", branch=f"ticket/{t['id']}", gate="", claim="")
    return merged, notes


class Team(TypedDict, total=False):
    board: Annotated[dict, L.merge_board]
    log: Annotated[list, operator.add]
    review: dict
    final: dict
    approved: dict


BUILDER_SYS = ("你是 builder。只修改工单授权的源码文件，绝不改测试。先读工单相关的测试和源码，修改后用 run_tests 跑工单的测试确认通过，"
               "最后用一句话汇报你改了什么、测试是否通过。")


def builder(arg: dict) -> dict:
    from langchain.agents import create_agent
    t, root = dict(arg["ticket"]), Path(arg["root"])
    wt = root.parent / f"{root.name}-wt-{t['id']}"
    git(root, "worktree", "remove", "--force", str(wt))
    git(root, "branch", "-D", t["branch"])
    git(root, "worktree", "add", "-q", "-b", t["branch"], str(wt), "main")
    owner = f"builder-{t['id']}"
    agent = create_agent(L.chat(owner), L.shop_tools(wt, writable=True, allow=t["files"]), system_prompt=BUILDER_SYS, name=owner.replace("-", "_"))
    fb = f"\n上一次没通过验收：{t['last_error']}" if t["last_error"] else ""
    task = f"工单 {t['id']}：{t['title']}\n可修改：{t['files']}\n验收：{t['acceptance']}（运行 {' '.join(t['tests'])}）{fb}"
    t0 = time.time()
    out = agent.invoke({"messages": [("user", task)]}, {"recursion_limit": 30})
    gate = L.pytest_run(wt, "-q " + " ".join(t["tests"]))
    t.update(owner=owner, attempts=t["attempts"] + 1, claim=L.short(out["messages"][-1].content, 160), gate=f"{gate['passed']} passed / {gate['failed']} failed")
    if gate["ok"]:
        git(wt, "add", "-A")
        git(wt, "commit", "-qm", f"{t['id']}: {t['title']}")
        t.update(status="built", last_error="")
    else:
        t.update(status="failed" if t["attempts"] >= t["max_attempts"] else "todo",
                 last_error=gate["tail"].split("short test summary info")[-1].strip()[:400])
    steps = L.steps_of(out["messages"])
    return {"board": {t["id"]: t}, "log": [{"ticket": t["id"], "owner": owner, "attempt": t["attempts"], "gate": t["gate"], "status": t["status"],
                                            "secs": round(time.time() - t0, 1), "steps": steps}]}


def build_graph(root, cap: int = 3, checkpointer=None, human=None):
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import Send, interrupt

    root = Path(root)

    def dispatch(s: Team):
        return {}

    def route(s: Team):
        ready = [t for t in s["board"].values() if t["status"] == "todo"][:cap]
        if ready:
            return [Send("builder", {"ticket": t, "root": str(root)}) for t in ready]
        return "review"

    def integrate(s: Team):
        upd = {}
        for t in s["board"].values():
            if t["status"] != "built":
                continue
            r = git(root, "merge", "--no-ff", "--no-edit", "-m", f"merge {t['branch']}", t["branch"])
            if r.returncode == 0:
                upd[t["id"]] = {"status": "merged"}
            else:
                git(root, "merge", "--abort")
                upd[t["id"]] = {"status": "todo", "last_error": "合并冲突，基于最新 main 重做"}
            git(root, "worktree", "remove", "--force", str(root.parent / f"{root.name}-wt-{t['id']}"))
        return {"board": upd}

    def review(s: Team):
        diff = git(root, "diff", git(root, "rev-list", "--max-parents=0", "HEAD").stdout.strip(), "HEAD").stdout
        touched = [l[6:] for l in diff.splitlines() if l.startswith("+++ b/")]
        hard = [f for f in touched if f.startswith("tests/")]
        verdict = L.json_call("reviewer", [
            ("system", "你是独立评审，没有参与编写。对照每个函数的 docstring 检查 diff 是否正确、是否有越界改动。只报会导致错误的问题。"
                       "只输出 JSON：{\"pass\": true 或 false, \"issues\": [\"最多 3 条\"]}"),
            ("human", diff[:12000])], 800, {"pass": False, "issues": ["评审输出无法解析"]})
        full = L.pytest_run(root)
        return {"review": {**verdict, "touched": touched, "tests_touched": hard},
                "final": {"passed": full["passed"], "failed": full["failed"], "ok": full["ok"], "tail": full["tail"][-600:]}}

    def approve(s: Team):
        b, f, rv = s["board"], s["final"], s["review"]
        green = f["ok"] and not rv["tests_touched"]
        card = {"问题": "是否合入并发布这次修复？", "全量测试": f"{f['passed']} passed / {f['failed']} failed",
                "改动文件": rv["touched"], "动了测试文件": rv["tests_touched"] or "无",
                "评审意见": rv.get("issues") or "无", "工单": {k: v["status"] for k, v in b.items()},
                "本次花费": f"{L.BOOK.total(0)['yuan']:.3f} 元（本内核累计）", "选项": ["ship", "reject"], "推荐": "ship" if green else "reject"}
        return {"approved": interrupt(card)}

    def writeback(s: Team):
        if s["approved"].get("decision") != "ship":
            return {}
        rows = "\n".join(f"| {t['id']} | {t['title']} | {t['owner']} | {t['attempts']} | {t['gate']} |" for t in s["board"].values())
        (root / "TEAM_REPORT.md").write_text(f"# 修复报告\n\n| 工单 | 内容 | 负责人 | 尝试 | 工单测试 |\n|---|---|---|---|---|\n{rows}\n\n"
                                             f"全量测试：{s['final']['passed']} passed\n评审：{json.dumps(s['review'].get('issues', []), ensure_ascii=False)}\n"
                                             f"批准人：{s['approved'].get('by', '')}\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "ship: minishop 修复（AI 团队 + 人工批准）")
        git(root, "tag", "v0.1.0")
        return {}

    g = StateGraph(Team)
    for n, f in [("dispatch", dispatch), ("builder", builder), ("integrate", integrate), ("review", review), ("approve", approve), ("writeback", writeback)]:
        g.add_node(n, f)
    g.add_edge(START, "dispatch")
    g.add_conditional_edges("dispatch", route, ["builder", "review"])
    g.add_edge("builder", "integrate")
    g.add_edge("integrate", "dispatch")
    g.add_edge("review", "approve")
    g.add_edge("approve", "writeback")
    g.add_edge("writeback", END)
    return g.compile(checkpointer=checkpointer)


def board_rows(board: dict) -> list:
    return [[t["id"], t["title"], ",".join(t["files"]), t["status"], t["owner"] or "—", f"{t['attempts']}/{t['max_attempts']}", t["gate"] or "—", L.short(t["last_error"], 60) or "—"]
            for t in board.values()]


BOARD_COLS = ["工单", "内容", "授权文件", "状态", "负责人", "尝试", "工单测试", "最近失败"]

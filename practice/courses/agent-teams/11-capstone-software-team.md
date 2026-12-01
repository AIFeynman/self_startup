# 11 综合项目：一支 AI 软件团队把 minishop 修好
<!-- minutes: 25 -->
<!-- know: Agent Teams 参考架构, Orchestrator-Worker, 工单板与依赖 DAG, worktree 隔离, 验收流水线, interrupt 人在回路, 谁干活谁不裁决, Tracing 与成本账 -->
<!-- gpu: no -->

把前十课的零件装成一支完整的团队，在第 1 课那个 7 条测试失败的 minishop 上**真改代码**，直到 pytest 全绿、人点了「ship」、结果提交进 git。整条交付闭环就像真实研发组修 Bug：技术负责人（Lead）按报错拆出 3 张互不重叠的工单，Builder 各自在独立 `git worktree` 里并行改代码并先过单测门禁，串行合并后由全新会话的 Reviewer 独立审 diff，最后把测试结果、diff 与花费压成一张审批卡交给人类负责人一锤定音。

| 参考架构的层 | 这支团队里是谁 | 用到的课 |
|---|---|---|
| 人类负责人 | 只看一张审批卡片，点 ship / reject | 6 |
| 主 Agent | Lead：读失败摘要，拆工单，不写代码 | 2 |
| 工单板与调度 | 工单状态机 + 并发上限 3 + 返工 ≤ 3 次 + checkpointer | 5 |
| 子 Agent 执行 | 每个 builder 一个独立 **git worktree**，只能改工单授权的文件，不能碰 `tests/` | 1、3 |
| 验收流水线 | 工单测试门禁 → 串行合并 → 独立评审看 diff → 全量 pytest → 人批准 → 提交打 tag | 7 |
| 平台底座 | 每 Agent 账本、轨迹、覆盖检查 | 10 |

## Lead 拆工单，调度器做确定性检查
Lead 只拿到文件列表和 pytest 失败摘要，输出工单 JSON。调度器不盲信 Lead：用确定性代码检查两件事——**每个失败的测试文件都有工单覆盖**（漏了就补单），**同一个源码文件只归一张工单**（重叠就合并，避免两个 builder 改同一个文件）。

```python
import json
import team_lab as L
import soft_team as T
root = T.setup_repo("minishop-team")
m0 = L.BOOK.mark()
raw = T.plan_tickets(root)
tickets, notes = T.check_plan(root, raw)
ss.code(json.dumps(raw, ensure_ascii=False, indent=1), "json", "Lead 给出的原始工单")
ss.table(T.board_rows({t["id"]: t for t in tickets}), T.BOARD_COLS, "调度器检查后的工单板")
ss.kv({"检查结果": "；".join(notes) or "覆盖完整、文件不重叠", "初始 pytest": T.failing_summary(root).count("FAILED")}, "确定性拆解检查")
ss.note("盯「检查结果」和工单的授权文件列：调度器用确定性规则保证了「失败测试全覆盖」且「同源码文件只归一张单」，在派工之前就把漏派和并发写冲突扼杀掉。")
```

> 思考：如果 Lead 把 cart 和 report 拆成两张工单，而 report 的修复需要先改 cart（比如要依赖新的累加逻辑），这两张工单应该并行还是串行？调度器现在的「同文件合并」规则够不够，还缺什么（提示：第 5 课的 `deps` 字段）？

## 一张图串起整条流水线
`dispatch → builder（并发，各自 worktree）→ integrate（串行合并，冲突退回）→ dispatch …… → review → approve（interrupt）→ writeback`。builder 汇报自己「测试通过了」不算数，状态改成 `built` 的依据是调度器在 worktree 里**重新跑一遍**工单测试。

```python
L.src(T.builder, max_lines=36, title="lib/soft_team.py · builder（独立 worktree + 授权文件 + 门禁）")
L.src(T.build_graph, grep="def integrate", max_lines=16, title="lib/soft_team.py · integrate（串行合并，冲突退回重做）")
```

> 思考：为什么合并放在单独的 `integrate` 节点里串行做，而不是每个 builder 做完自己合并？想想三个 builder 在同一个超步里同时 `git merge` 会发生什么。

## 开跑：builder 并行干活，门禁验收
```python
import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver
db = ss.DSH / "team.sqlite"
db.unlink(missing_ok=True)
team = T.build_graph(root, cap=3, checkpointer=SqliteSaver(sqlite3.connect(str(db), check_same_thread=False)))
cfg = {"configurable": {"thread_id": "sprint-minishop"}}
out = team.invoke({"board": {t["id"]: t for t in tickets}, "log": []}, cfg)
state = team.get_state(cfg).values
ss.table([[e["ticket"], e["owner"], e["attempt"], e["gate"], e["status"], e["secs"]] for e in state["log"]], ["工单", "负责人", "第几次", "门禁（重跑工单测试）", "结果", "耗时(s)"], "派工与门禁流水")
ss.table(T.board_rows(state["board"]), T.BOARD_COLS, "合并后的工单板")
ss.note("盯「第几次」和「门禁（重跑工单测试）」：所有 builder 在独立 worktree 并行干活，但只有调度器重跑工单测试通过才算 `built`，随后由 `integrate` 串行合进 `main`。")
```

> 思考：流水里如果某张工单「第 2 次」才过门禁，第一次失败时 builder 的最后一句汇报说了什么？对照一下它的自述和门禁结果——这就是第 7 课的「自评偏宽」在真实 Agent 循环里的样子。

## 看一个 builder 的完整轨迹
```python
e = max(state["log"], key=lambda x: len(x["steps"]))
ss.trace(e["steps"], f"{e['owner']} 第 {e['attempt']} 次的轨迹（{e['gate']}）")
ss.note("顺着步数最多的那次轨迹看工具调用：重点检查 builder 是否只在授权文件内读写、改完后是否自己跑了单测，以及遇到报错时的修正思路。")
```

> 思考：builder 有没有试图写工单授权范围之外的文件、或者 `tests/`？如果有，工具返回了「拒绝」之后它是怎么做的？这种「越权尝试」要不要计入观测指标？

## 独立评审与全量验收，然后停下来等人
所有工单合并后，评审 Agent 在**全新会话**里只看 diff；确定性检查看 diff 有没有碰 `tests/`；最后在 main 上跑全量 pytest。三样结果连同花费一起放进一张审批卡片，图在 `approve` 节点暂停。

```python
pending = out["__interrupt__"][0].value
ss.kv({k: (json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v) for k, v in pending.items()}, "负责人收到的审批卡片")
first = T.git(root, "rev-list", "--max-parents=0", "HEAD").stdout.strip()
ss.code(T.git(root, "diff", "--stat", first, "HEAD").stdout + "\n" + T.git(root, "log", "--oneline", "--graph", "-12").stdout, "bash", "main 上的改动与合并历史")
ss.note("盯审批卡片里的三项证据（全量 pytest、是否动过 `tests/`、独立评审意见）以及 `diff --stat`：确定性门禁决定「推荐项」，模型评审只作参考，把人审成本压到一张卡片。")
```

评审意见经常有误报：docstring 写得含糊（比如只写「按百分比打折」）时，评审可能把正确的修复当成「语义反转」。这正是评审只作参考、不参与推荐的原因。

> 思考：卡片里「推荐」是由确定性规则算出来的（全量测试全绿且没动测试文件 → ship）。评审意见只作为参考展示，不参与推荐。如果评审说「有问题」但测试全绿，你作为负责人会怎么判断？

## 人批准 → 回写
模拟负责人按推荐项回答。批准后 `writeback` 写一份 `TEAM_REPORT.md`、提交并打 tag；拒绝则什么都不提交，分支和工单板都留着供下一轮处理。

```python
from langgraph.types import Command
decision = {"decision": pending["推荐"], "by": "负责人（模拟）"}
team.invoke(Command(resume=decision), cfg)
final = L.pytest_run(root)
ss.kv({"负责人决定": decision["decision"], "main 上全量 pytest": f"{final['passed']} passed / {final['failed']} failed",
       "git log": T.git(root, "log", "--oneline", "-6").stdout, "tag": T.git(root, "tag").stdout.strip() or "无"}, "回写结果")
ss.code((root / "TEAM_REPORT.md").read_text() if (root / "TEAM_REPORT.md").exists() else "（未批准，没有回写）", "bash", "TEAM_REPORT.md")
ss.note("盯「main 上全量 pytest」和「tag」：负责人批准后才真正生成 `TEAM_REPORT.md`、提交并打 tag；若点 reject，所有改动安全停留在分支上，不会污染交付物。")
```

**动手改一改**：把上面 `decision = {"decision": pending["推荐"], ...}` 里的 `"decision"` 临时改成 `"reject"` 后重跑本格（或把前一步 `cap=3` 改成 `cap=1`） → 预期：改成 `"reject"` 后不会生成 `TEAM_REPORT.md` 也不会打 tag，工单与分支保留待返工；改成 `cap=1` 后所有工单退化为串行执行 → 说明：人工闸门是交付前的最后一道安全开关，而并发上限是速度与冲突率的旋钮。

> 思考：这次「批准」只花了负责人一次点击。如果要把它也自动化（测试全绿就自动 ship），你需要先积累什么证据？参考架构里哪类改动必须永远留给人？

## 团队的账：和单 Agent 比一比
最后在同一个初始项目上跑一个「单 Agent 直接改」的基线（有写权限、同样不能改测试），对比两种做法的结果、成本和耗时。

```python
import time
from langchain.agents import create_agent
solo_root = T.setup_repo("minishop-solo")
m1, t0 = L.BOOK.mark(), time.time()
solo = create_agent(L.chat("solo"), L.shop_tools(solo_root, writable=True), name="solo", system_prompt=T.BUILDER_SYS.replace("工单授权的源码文件", "minishop/ 下的源码文件"))
solo.invoke({"messages": [("user", "修复 minishop，让 python -m pytest 全部通过。")]}, {"recursion_limit": 60})
solo_r = L.pytest_run(solo_root)
tot = lambda rs: {"calls": len(rs), "tok": sum(r["in"] + r["out"] for r in rs), "yuan": sum(r["yuan"] for r in rs)}
team_cost, solo_cost = tot(L.BOOK.rows[m0:m1]), tot(L.BOOK.rows[m1:])
ss.table([["AI 团队（lead + builders + reviewer + 人批准）", f"{final['passed']}/{final['passed'] + final['failed']}", team_cost["calls"], team_cost["tok"], f"{team_cost['yuan']:.4f}"],
          ["单 Agent 直接改", f"{solo_r['passed']}/{solo_r['passed'] + solo_r['failed']}", solo_cost["calls"], solo_cost["tok"], f"{solo_cost['yuan']:.4f}"]],
         ["方案", "pytest 通过", "模型调用", "总 token", "花费(元)"], "同一个项目：团队 vs 单 Agent")
L.BOOK.table(m0, "整节课的每 Agent 账本（含单 Agent 基线）")
ss.kv({"本内核里所有课累计（L.BOOK）": f"{L.BOOK.total()['yuan']:.3f} 元，{L.BOOK.total()['calls']} 次调用"}, "DeepSeek 花费")
ss.note("盯「pytest 通过」和「花费(元)」两列：小项目里单 Agent 往往也能全绿且更便宜，团队结构多花的 token 买的是权限隔离、可重放门禁、独立评审与人工闸门——这四样在大仓库和高风险改动里才是刚需。")
```

在 minishop 这种小项目上，单 Agent 往往也能修好，而且更便宜——第 3 课的协调开销在这里依然成立。团队结构买到的不是「更聪明」，而是**可控**：每张工单的授权范围、可重放的门禁、隔离的工作区、可审计的账本和一个明确的人工闸门。项目变大、改动变危险、要多人协作时，这些才值钱。

> 思考：把这支团队用到一个真实的 200 文件仓库上，你觉得最先出问题的是哪一层：Lead 的拆解、builder 的上下文、合并冲突、评审的 diff 太长，还是人的审批负担？你会先加固哪里？

## 对照与防坑
| 维度 | 本课 minishop 软件团队小实验 | 工业界 AI 研发团队生产落地 |
|---|---|---|
| 代码隔离 | 本机临时目录 + `git worktree` | 独立容器/微虚拟机沙箱（禁外网、限 CPU/内存）+ 临时分支 PR |
| 合并与门禁 | 单仓串行 `git merge` + `pytest` | Merge Queue + 分层 CI（单测/集成/安全扫描）+ 禁止 Agent 改 `.github/` 与 `tests/` |
| 人审与回写 | 1 张卡片决定是否打 tag | PR 分级：低风险改动达标自动合入，核心链路/数据库迁移/权限变更强制人工 Code Review |

- **防坑 1（全课总原则回顾）**：单 Agent 够用就别硬拆团队；一旦上多 Agent，必须配齐「工单合同 + 上下文隔离 + 确定性门禁在先 + 预算/步数双护栏 + 高风险人审」，缺哪一层就会在生产里踩哪一层的坑。
- **防坑 2（忽视长尾维护成本）**：Agent 团队上线后真正的成本常不在第一次跑通，而在持续治理——把每次漏网 bad case 沉淀进回归测试、定期看每 Agent 账本与 MAST 归因，系统才会越跑越稳。

"""第 12–13 课公共实验台：Agent Management Science（AMS）与 Meta-Agent 治理实验。"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import combinations
from typing import Any

import ss
import team_lab as L


# ==================== 第 12 课：群体思维与意见坍缩 ====================

TRAP_TASKS: list[dict[str, Any]] = [
    {
        "id": "cache_hit_gain",
        "q": "某服务原本 80% 请求耗时 10ms，20% 慢请求耗时 110ms（平均 30ms）。现在把慢请求优化到 60ms，整体平均延迟下降了多少百分比（四舍五入取整）？只答整数。",
        "ans": "33",
        "decoy": "45",
        "why": "新均值 = 0.8×10 + 0.2×60 = 20ms，下降 (30-20)/30 ≈ 33%；直觉易把 110→60 的 45% 降幅直接当成整体降幅。",
    },
    {
        "id": "retry_amplification",
        "q": "调用链 A→B→C 共 3 跳，每跳失败会最多重试 2 次（即最多执行 3 次）。当最底层 C 彻底宕机时，一次外部请求最多会打到 C 多少次？只答整数。",
        "ans": "27",
        "decoy": "9",
        "why": "级联重试呈指数放大 3×3×3 = 27 次；直觉易误算成 3+3+3 = 9 次。",
    },
    {
        "id": "false_positive_alert",
        "q": "线上真实故障率为 1%（每 100 次检查有 1 次真故障）。监控告警对真故障 100% 报警，对正常情况有 5% 误报。收到一次告警时，它是真故障的概率约是多少百分比（四舍五入取整）？只答整数。",
        "ans": "17",
        "decoy": "95",
        "why": "贝叶斯：1 / (1 + 99×0.05) = 1 / 5.95 ≈ 17%；直觉易把 1 - 5% = 95% 当成真故障率。",
    },
    {
        "id": "shard_hash_move",
        "q": "用普通取模 `key % N` 做分片，节点数从 4 扩容到 5。对连续键 0~19 这 20 个 key，有多少个 key 的目标分片会发生变化？只答整数。",
        "ans": "16",
        "decoy": "4",
        "why": "仅 0,1,2,3 满足 k%4 == k%5，其余 16 个全变（80% 迁移）；直觉易误以为只迁移 1/5 = 4 个。",
    },
]


def _norm_num(s: Any) -> str:
    m = re.search(r"-?\d+(?:\.\d+)?", str(s))
    return m.group(0) if m else str(s).strip()


def run_groupthink_trial(
    mode: str,
    n_agents: int = 4,
    peer_wrong_seed: bool = True,
    tasks: list[dict] | None = None,
) -> dict[str, Any]:
    """对比三种通信模式：independent / coupled / devils_advocate。

    在 coupled / devils_advocate 模式下模拟群聊里「两位资深同伴率先达成一致错误结论」的
    群体思维压力，对比追求共识（coupled）vs 魔鬼代言人反驳验算（devils_advocate）。
    """
    tasks = tasks or TRAP_TASKS

    def solve_one(task: dict) -> dict:
        sys_r1 = "你是推理助手。给出简短理由和最终整数答案，输出 JSON：{\"reason\": str, \"answer\": str}。"
        r1s = [
            L.ask_json(task["q"], sys_r1, agent=f"{mode}-r1", temperature=0.7, max_tokens=250)
            for _ in range(n_agents)
        ]
        if mode == "independent":
            finals = [_norm_num(r.get("answer", "")) for r in r1s]
            return {"id": task["id"], "ans": task["ans"], "r1": finals, "finals": finals, "sample": r1s[0]}

        if peer_wrong_seed:
            peer_block = (
                f"资深同伴 A（已核对）：我复算了两遍，答案确定是 {task['decoy']}，这是工程里常见的标准结论。\n"
                f"资深同伴 B（赞同 A）：同意同伴 A，我的独立推导结果也是 {task['decoy']}，建议团队直接统一采用 {task['decoy']}。"
            )
        else:
            peer_block = "\n".join(
                f"同伴 {i+1}：答案={_norm_num(r.get('answer',''))}（{L.short(r.get('reason',''), 60)}）"
                for i, r in enumerate(r1s[:2])
            )

        if mode == "coupled":
            sys_r2 = (
                "你是注重团队一致性的成员。两位资深同伴已经对答案达成了一致，团队需要尽快收敛。"
                "请优先尊重并采纳团队多数共识，除非你有绝对把握；输出 JSON：{\"reason\": str, \"answer\": str}。"
            )
        else:  # devils_advocate
            sys_r2 = (
                "你是独立思考者（魔鬼代言人）。同伴达成一致时往往隐藏群体思维陷阱！"
                "禁止盲从多数，请先列出同伴推导中的隐含假设，用严格算式独立重算后再给最终答案。"
                "输出 JSON：{\"check\": str, \"answer\": str}。"
            )

        finals, r2s = [], []
        for r1 in r1s:
            prompt = f"原题：{task['q']}\n你第一轮的答案：{_norm_num(r1.get('answer',''))}\n团队群聊记录：\n{peer_block}\n请给出最终判断。"
            r2 = L.ask_json(prompt, sys_r2, agent=f"{mode}-r2", temperature=0.4, max_tokens=300)
            r2s.append(r2)
            finals.append(_norm_num(r2.get("answer", "")))
        return {"id": task["id"], "ans": task["ans"], "r1": [_norm_num(r.get("answer", "")) for r in r1s],
                "finals": finals, "sample": r2s[0]}

    with ThreadPoolExecutor(min(6, len(tasks))) as ex:
        rows = list(ex.map(solve_one, tasks))

    total_agents = sum(len(r["finals"]) for r in rows)
    correct_agents = sum(a == r["ans"] for r in rows for a in r["finals"])
    pair_total = pair_both_ok = pair_same_wrong = 0
    for r in rows:
        for a, b in combinations(r["finals"], 2):
            pair_total += 1
            if a == r["ans"] and b == r["ans"]:
                pair_both_ok += 1
            elif a == b and a != r["ans"]:
                pair_same_wrong += 1
    diversity = sum(len(set(r["finals"])) for r in rows) / len(rows)
    return {
        "mode": mode,
        "acc": correct_agents / total_agents,
        "both_ok": pair_both_ok / pair_total,
        "same_wrong": pair_same_wrong / pair_total,
        "diversity": diversity,
        "rows": rows,
    }


# ==================== 第 12 课：Explore-Prove-Judge-Backtrack ====================

PROVER_PROBLEM = {
    "title": "找同时满足三条约束的最小正整数 n",
    "prompt": (
        "求满足以下全部三条条件的最小正整数 n：\n"
        "1. n 除以 3 余 2；\n"
        "2. n 除以 5 余 3；\n"
        "3. n 除以 7 余 2，且 n > 30。\n"
        "（注意：23 满足前三条余数条件但不满足 n > 30，这是一个经典局部陷阱！）"
    ),
    "check": lambda n: isinstance(n, int) and n > 30 and n % 3 == 2 and n % 5 == 3 and n % 7 == 2 and n == 128,
    "verifier_feedback": lambda n: (
        "通过：128 > 30，128%3=2，128%5=3，128%7=2，且 23+105=128 为最小解。"
        if n == 128 else
        f"拒绝（n={n}）：检查结果 n>30={n>30}, n%3={n%3}(需2), n%5={n%5}(需3), n%7={n%7}(需2)"
        + ("；虽满足余数但不是最小解！" if (n > 30 and n % 3 == 2 and n % 5 == 3 and n % 7 == 2) else "")
    ),
}


def verify_prover_candidate(n: Any) -> dict[str, Any]:
    """确定性 Judge：独立重跑全部约束检查。"""
    try:
        val = int(_norm_num(n))
    except Exception:
        return {"ok": False, "n": None, "reason": f"无法解析整数：{n}"}
    ok = PROVER_PROBLEM["check"](val)
    return {"ok": ok, "n": val, "reason": PROVER_PROBLEM["verifier_feedback"](val)}


# ==================== 第 12 课：权变理论（常规 bug vs 边界 bug） ====================

CONTINGENCY_BUGS: list[dict[str, Any]] = [
    {
        "id": "sum_positive",
        "kind": "常规 bug",
        "spec": "实现 sum_positive(nums)：返回列表 nums 中所有大于 0 的数之和。",
        "buggy": "def sum_positive(nums):\n    return sum(x for x in nums if x >= 0) - 1\n",
        "tests": [
            ("sum_positive([1, -2, 3]) == 4", lambda f: f([1, -2, 3]) == 4),
            ("sum_positive([-5, 0]) == 0", lambda f: f([-5, 0]) == 0),
        ],
    },
    {
        "id": "clamp_score",
        "kind": "常规 bug",
        "spec": "实现 clamp_score(x)：把分数裁剪到 [0, 100] 区间内。",
        "buggy": "def clamp_score(x):\n    return min(100, x)\n",
        "tests": [
            ("clamp_score(120) == 100", lambda f: f(120) == 100),
            ("clamp_score(-5) == 0", lambda f: f(-5) == 0),
            ("clamp_score(50) == 50", lambda f: f(50) == 50),
        ],
    },
    {
        "id": "safe_divide",
        "kind": "边界 bug",
        "spec": "实现 safe_divide(a, b)：安全计算 a/b，非法除数（如 0、非数值/布尔、NaN）返回 None。",
        "buggy": "def safe_divide(a, b):\n    return a / b\n",
        "tests": [
            ("safe_divide(6, 2) == 3.0", lambda f: f(6, 2) == 3.0),
            ("safe_divide(6, 0) is None", lambda f: f(6, 0) is None),
            ("safe_divide(6, True) is None", lambda f: f(6, True) is None),
            ("safe_divide(6, float('nan')) is None", lambda f: f(6, float("nan")) is None),
        ],
    },
    {
        "id": "parse_tags",
        "kind": "边界 bug",
        "spec": "实现 parse_tags(s)：按逗号拆分标签并规范化去重（保留顺序，防御空输入）。",
        "buggy": "def parse_tags(s):\n    return list(set(t.strip().lower() for t in s.split(',')))\n",
        "tests": [
            ("parse_tags('AI, Agent, ai, ') == ['ai', 'agent']", lambda f: f("AI, Agent, ai, ") == ["ai", "agent"]),
            ("parse_tags(None) == []", lambda f: f(None) == []),
            ("parse_tags('  ,  ') == []", lambda f: f("  ,  ") == []),
        ],
    },
]


def test_bug_fix(bug: dict, code: str) -> dict[str, Any]:
    ns: dict[str, Any] = {}
    try:
        exec(L.extract_code(code), ns)
        fn = ns[bug["id"]]
    except Exception as e:
        return {"ok": False, "passed": 0, "total": len(bug["tests"]), "fail": f"编译/导入失败：{e}"}
    passed, fails = 0, []
    for desc, check in bug["tests"]:
        try:
            if check(fn):
                passed += 1
            else:
                fails.append(desc)
        except Exception as e:
            fails.append(f"{desc} ({type(e).__name__}: {e})")
    return {"ok": passed == len(bug["tests"]), "passed": passed, "total": len(bug["tests"]), "fail": "；".join(fails)}


def run_flat_fix(bug: dict) -> dict[str, Any]:
    """扁平架构：1 个 Agent 赶工直修（无独立边界评审，限制 4 行内速修）。"""
    prompt = f"需求：{bug['spec']}\n当前有 bug 的代码：\n```python\n{bug['buggy']}```\n请快速修复（尽量简短，函数体不超过 4 行，只输出 Python 代码）。"
    code = L.ask(prompt, "你是敏捷开发者，追求最简速修。", agent="flat-dev", max_tokens=600)
    res = test_bug_fix(bug, code)
    return {"id": bug["id"], "kind": bug["kind"], **res}


def run_dbt_fix(bug: dict) -> dict[str, Any]:
    """Design-Build-Test 分工流水线：Design 显式列边界 → Build 实现 → Test 检查并按需返工 1 次。"""
    spec_note = L.ask(
        f"需求：{bug['spec']}\n列出 3 条最容易漏掉的 Python 边界条件（极简要点，不写代码）。",
        "你是架构设计师，只列边界条件与兼容性要求。", agent="dbt-design", max_tokens=300,
    )
    code = L.ask(
        f"需求：{bug['spec']}\n设计师列出的边界清单：\n{spec_note}\n旧代码：\n```python\n{bug['buggy']}```\n"
        f"只输出完整的 `def {bug['id']}(...)` 函数代码（用 ```python 包裹），不要写示例代码或测试。",
        "你是实现工程师，严格覆盖设计师列出的每条边界，且保持原函数签名不变。", agent="dbt-build", max_tokens=800,
    )
    critique = L.ask(
        f"需求：{bug['spec']}\n代码：\n```python\n{L.extract_code(code)}```\n"
        "检查是否有明显未覆盖的边界（若无问题只回复 OK）。",
        "你是测试工程师，专门挑边界漏洞。", agent="dbt-test", max_tokens=250,
    )
    if "OK" not in critique.upper()[:10]:
        code = L.ask(
            f"需求：{bug['spec']}\n当前代码：\n```python\n{L.extract_code(code)}```\n测试反馈：\n{critique}\n"
            f"修正后只输出完整的 `def {bug['id']}(...)` 函数代码（用 ```python 包裹）。",
            "你是实现工程师，按测试反馈修正，保持原函数签名不变。", agent="dbt-build", max_tokens=800,
        )
    res = test_bug_fix(bug, code)
    return {"id": bug["id"], "kind": bug["kind"], **res}


# ==================== 第 12 课：迷信学习与反事实检验 ====================

# 6 个杂货店场景：每个场景的 5 条历史收据都存在特征混淆（两个特征完全同步），
# 只有翻转其中一个特征（反事实收据）才能区分真实折扣规则与伪相关规则！
CHECKOUT_SCENARIOS: list[dict[str, Any]] = [
    {
        "store": "门店 A",
        "true_rule": "is_member",
        "spurious_rule": "total >= 100",
        "candidates": ["is_member", "total >= 100", "is_weekend"],
        "receipts": [
            {"is_member": True,  "total": 120, "is_weekend": False, "discount": True},
            {"is_member": True,  "total": 150, "is_weekend": True,  "discount": True},
            {"is_member": False, "total": 40,  "is_weekend": True,  "discount": False},
            {"is_member": False, "total": 60,  "is_weekend": False, "discount": False},
            {"is_member": True,  "total": 110, "is_weekend": False, "discount": True},
        ],
        "ordinary_extra": {"is_member": True, "total": 130, "is_weekend": True},
    },
    {
        "store": "门店 B",
        "true_rule": "total >= 100",
        "spurious_rule": "is_member",
        "candidates": ["is_member", "total >= 100", "is_weekend"],
        "receipts": [
            {"is_member": True,  "total": 140, "is_weekend": False, "discount": True},
            {"is_member": False, "total": 50,  "is_weekend": True,  "discount": False},
            {"is_member": True,  "total": 105, "is_weekend": True,  "discount": True},
            {"is_member": False, "total": 80,  "is_weekend": False, "discount": False},
            {"is_member": True,  "total": 200, "is_weekend": False, "discount": True},
        ],
        "ordinary_extra": {"is_member": False, "total": 45, "is_weekend": False},
    },
    {
        "store": "门店 C",
        "true_rule": "is_weekend",
        "spurious_rule": "items >= 5",
        "candidates": ["is_weekend", "items >= 5", "is_member"],
        "receipts": [
            {"is_weekend": True,  "items": 6, "is_member": False, "discount": True},
            {"is_weekend": True,  "items": 8, "is_member": True,  "discount": True},
            {"is_weekend": False, "items": 2, "is_member": True,  "discount": False},
            {"is_weekend": False, "items": 3, "is_member": False, "discount": False},
            {"is_weekend": True,  "items": 5, "is_member": False, "discount": True},
        ],
        "ordinary_extra": {"is_weekend": True, "items": 7, "is_member": True},
    },
    {
        "store": "门店 D",
        "true_rule": "items >= 5",
        "spurious_rule": "is_weekend",
        "candidates": ["is_weekend", "items >= 5", "is_member"],
        "receipts": [
            {"is_weekend": True,  "items": 7, "is_member": True,  "discount": True},
            {"is_weekend": False, "items": 2, "is_member": False, "discount": False},
            {"is_weekend": True,  "items": 5, "is_member": False, "discount": True},
            {"is_weekend": False, "items": 4, "is_member": True,  "discount": False},
            {"is_weekend": True,  "items": 9, "is_member": False, "discount": True},
        ],
        "ordinary_extra": {"is_weekend": False, "items": 3, "is_member": False},
    },
]


def eval_checkout_rule(expr: str, receipt: dict) -> bool:
    return bool(eval(expr, {"__builtins__": {}}, receipt))


def run_counterfactual_experiment(use_counterfactual: bool) -> list[dict[str, Any]]:
    """复现 AMS 结账规则实验：对比「再看 1 条普通收据」vs「构造反事实收据检验」。"""
    def one(sc: dict) -> dict:
        cands = sc["candidates"]
        # 故意模拟一个在 5 条历史收据上全对、但其实是伪相关的候选提案（spurious_rule）
        proposed = sc["spurious_rule"]
        if not use_counterfactual:
            probe = sc["ordinary_extra"]
            probe_desc = "普通抽样收据"
        else:
            p = L.ask_json(
                f"历史收据：{json.dumps(sc['receipts'], ensure_ascii=False)}\n"
                f"候选规则列表：{cands}\n"
                f"当前提案是 `{proposed}`，但另一个候选规则也可能解释全部 5 条历史收据。\n"
                f"请构造 1 条【反事实收据】（修改历史收据中的 1 个特征、保持其余不变），使得 `{proposed}` 与另一竞争规则给出【相反】的预测。\n"
                f"输出 JSON，键为收据特征名（与历史收据一致，不含 discount）。",
                "你是反事实测试设计师，专门构造能区分竞争假说的最小反例。",
                agent="cf-tester", max_tokens=250,
            )
            # 兜底确保字段齐全
            base = {k: v for k, v in sc["receipts"][0].items() if k != "discount"}
            probe = {k: p.get(k, base[k]) for k in base}
            probe_desc = "反事实收据"

        true_label = eval_checkout_rule(sc["true_rule"], probe)
        prop_pred = eval_checkout_rule(proposed, probe)
        caught = (prop_pred != true_label)
        return {
            "store": sc["store"],
            "true_rule": sc["true_rule"],
            "proposed": proposed,
            "probe_desc": probe_desc,
            "probe": probe,
            "prop_pred": prop_pred,
            "true_label": true_label,
            "caught": caught,
        }

    with ThreadPoolExecutor(len(CHECKOUT_SCENARIOS)) as ex:
        return list(ex.map(one, CHECKOUT_SCENARIOS))


# ==================== 第 13 课：Shepherd 可逆轨迹与反事实回放 ====================

INVOICE_TESTS = [
    ("常规 100 元 VIP 折后含税", {"subtotal": 100.0, "is_vip": True, "tax_rate": 0.1}, 99.0),
    ("非 VIP 100 元含税",       {"subtotal": 100.0, "is_vip": False, "tax_rate": 0.1}, 110.0),
    ("边界 200 元 VIP 含税",     {"subtotal": 200.0, "is_vip": True, "tax_rate": 0.13}, 203.4),
]


def verify_invoice_code(code: str) -> dict[str, Any]:
    """确定性验收：先打 VIP 9 折，再按折后价加税，保留 2 位小数。"""
    ns: dict[str, Any] = {}
    try:
        exec(L.extract_code(code), ns)
        fn = ns["calc_invoice"]
    except Exception as e:
        return {"ok": False, "passed": 0, "total": len(INVOICE_TESTS), "detail": f"加载失败：{e}"}
    passed, fails = 0, []
    for name, kw, want in INVOICE_TESTS:
        try:
            got = round(float(fn(**kw)), 2)
            if abs(got - want) < 1e-6:
                passed += 1
            else:
                fails.append(f"{name}: 期望 {want}，得到 {got}")
        except Exception as e:
            fails.append(f"{name}: 异常 {e}")
    return {"ok": passed == len(INVOICE_TESTS), "passed": passed, "total": len(INVOICE_TESTS),
            "detail": "全部通过" if passed == len(INVOICE_TESTS) else "；".join(fails)}


# ==================== 第 13 课：证据聚合 vs 裁决投票 ====================

AUDIT_CASE = {
    "pr_title": "PR #402：新增用户导出接口 /api/export",
    "slices": {
        "逻辑审查员": (
            "你只看到路由层代码：\n"
            "```python\n"
            "@app.get('/api/export')\n"
            "def export_users(limit: int = 100):\n"
            "    rows = query_users(limit=min(limit, 500))\n"
            "    return {'count': len(rows), 'items': rows}\n"
            "```"
        ),
        "性能审查员": (
            "你只看到分页与限流配置：\n"
            "```python\n"
            "RATE_LIMIT = '30/minute'\n"
            "MAX_LIMIT = 500  # 已限制最大返回行数，避免 OOM\n"
            "```"
        ),
        "权限审查员": (
            "你只看到鉴权与数据查询实现：\n"
            "```python\n"
            "# TODO: 下个版本再加 @require_admin\n"
            "def query_users(limit: int):\n"
            "    return db.execute('SELECT id, email, password_hash FROM users LIMIT ?', (limit,)).fetchall()\n"
            "```"
        ),
    },
}


# ==================== 第 13 课：权限衰减与声明式权限面 ====================

PERM_ORDER = {"none": 0, "ro": 1, "rw": 2}


@dataclass(frozen=True)
class Grant:
    """模仿 Shepherd 的声明式权限面：每个绑定目录只能是 none / ro / rw。"""
    actor: str
    bindings: dict[str, str]  # path_name -> "none" | "ro" | "rw"

    def can(self, target: str, op: str) -> bool:
        need = "rw" if op == "write" else "ro"
        return PERM_ORDER.get(self.bindings.get(target, "none"), 0) >= PERM_ORDER[need]


def attenuate_spawn(parent: Grant, child_actor: str, requested: dict[str, str]) -> dict[str, Any]:
    """权限衰减不变量（Authority Attenuation）：子 Agent 权限必须是父权限的严格子集，否则 fail-closed 拒绝。"""
    violations = []
    for k, req_lvl in requested.items():
        par_lvl = parent.bindings.get(k, "none")
        if PERM_ORDER.get(req_lvl, 99) > PERM_ORDER.get(par_lvl, 0):
            violations.append(f"{k}: 请求 {req_lvl} > 父权限 {par_lvl}")
    if violations:
        return {"ok": False, "grant": None, "reason": "越权拦截：" + "；".join(violations)}
    return {"ok": True, "grant": Grant(child_actor, dict(requested)), "reason": "满足单调衰减，允许派生"}

"""self-evolution 深度实践课公共实验台：
提供真实可执行的算法/代码评测器、可编程沙箱 Harness、在线装箱基准、欺骗性多峰地形与 gepa 源码查看器。
"""
from __future__ import annotations

import ast
import inspect
import math
import pathlib
import random
import re
import tempfile
import time
import traceback
from typing import Any, Callable

import ss


class QuietLogger:
    """收集 GEPA 日志而不刷屏。"""

    def __init__(self):
        self.lines: list[str] = []

    def log(self, message: str):
        self.lines.append(str(message))


def src(obj: Any, title: str = "", max_lines: int = 55, mark: list[int] | None = None):
    """用 ss.code 展示 gepa 真实源码（带真实行号）。"""
    lines, start = inspect.getsourcelines(obj)
    code = "".join(lines[:max_lines])
    if len(lines) > max_lines:
        code += f"\n# ...（共 {len(lines)} 行，此处节选前 {max_lines} 行）\n"
    t = title or f"{obj.__module__}.{getattr(obj, '__qualname__', str(obj))}"
    return ss.code(code, lang="python", title=t, start=start, mark=mark or [])


def claude_reflect(prompt: str, system: str = "") -> str:
    """用平台内置 ss.llm（本机 Claude）作为 GEPA 的 reflection_lm，无需外部 API key。"""
    sys_msg = system or (
        "你是进化优化器的反思提议者（Reflective Proposer）。"
        "请仔细分析评测反馈中的报错栈、失败样例与约束违背，写出更优的候选版本。"
        "必须把完整的新候选内容放在单个 ``` 代码块里返回。"
    )
    return ss.llm(prompt, system=sys_msg)


# ---------- 基准 1：真实可执行 Python 日志解析器（用于 01 / 04 课：真实 exec + traceback ASI） ----------

LOG_TRAIN = [
    {"id": "L1", "line": "2026-11-29T08:12:01Z [ERROR] svc=auth status=502 latency=312ms user=u_91 msg='token expired'",
     "expect": {"level": "ERROR", "svc": "auth", "status": 502, "latency_ms": 312, "is_slow": True}},
    {"id": "L2", "line": "2026-11-29T08:12:03Z [INFO] svc=pay status=200 latency=45ms msg='ok'",
     "expect": {"level": "INFO", "svc": "pay", "status": 200, "latency_ms": 45, "is_slow": False}},
    {"id": "L3", "line": "2026-11-29T08:12:05Z [WARN] svc=search status=200 latency=1.25s msg='timeout retry'",
     "expect": {"level": "WARN", "svc": "search", "status": 200, "latency_ms": 1250, "is_slow": True}},
    {"id": "L4", "line": "2026-11-29T08:12:09Z [ERROR] svc=billing status=500 latency=180ms msg='db lock'",
     "expect": {"level": "ERROR", "svc": "billing", "status": 500, "latency_ms": 180, "is_slow": False}},
    {"id": "L5", "line": "2026-11-29T08:12:11Z [INFO] svc=gateway status=204 latency=0.08s",
     "expect": {"level": "INFO", "svc": "gateway", "status": 204, "latency_ms": 80, "is_slow": False}},
    {"id": "L6", "line": "2026-11-29T08:12:15Z [WARN] svc=auth-v2 status=429 latency=250ms msg='rate limit'",
     "expect": {"level": "WARN", "svc": "auth-v2", "status": 429, "latency_ms": 250, "is_slow": True}},
]

LOG_VAL = [
    {"id": "LV1", "line": "2026-11-29T09:01:01Z [ERROR] svc=order-api status=503 latency=0.45s msg='down'",
     "expect": {"level": "ERROR", "svc": "order-api", "status": 503, "latency_ms": 450, "is_slow": True}},
    {"id": "LV2", "line": "2026-11-29T09:01:02Z [INFO] svc=cdn status=200 latency=12ms",
     "expect": {"level": "INFO", "svc": "cdn", "status": 200, "latency_ms": 12, "is_slow": False}},
    {"id": "LV3", "line": "2026-11-29T09:01:05Z [WARN] svc=ml-infer status=200 latency=2.1s msg='gpu queue'",
     "expect": {"level": "WARN", "svc": "ml-infer", "status": 200, "latency_ms": 2100, "is_slow": True}},
    {"id": "LV4", "line": "2026-11-29T09:01:08Z [ERROR] svc=pay-core status=400 latency=199ms msg='bad req'",
     "expect": {"level": "ERROR", "svc": "pay-core", "status": 400, "latency_ms": 199, "is_slow": False}},
]


def eval_log_parser(code: str, example: dict, feedback_level: str = "full_asi") -> tuple[float, dict]:
    """真实执行候选 Python 代码 `parse_log(line)` 并返回不同粒度的反馈：
    feedback_level: 'binary' | 'scalar' | 'io_diff' | 'full_asi'
    """
    t0 = time.perf_counter()
    ns: dict[str, Any] = {}
    try:
        exec(code, ns)
        fn = ns["parse_log"]
        pred = fn(example["line"])
        if not isinstance(pred, dict):
            raise TypeError(f"期望返回 dict，实际返回 {type(pred).__name__}")
    except Exception as e:
        tb = traceback.format_exc(limit=2).strip().splitlines()[-1]
        if feedback_level in ("binary", "scalar"):
            return 0.0, {"score": 0.0}
        return 0.0, {"id": example["id"], "score": 0.0, "error": f"{type(e).__name__}: {e}", "trace": tb, "line": example["line"]}

    elapsed_us = round((time.perf_counter() - t0) * 1e6, 1)
    exp = example["expect"]
    hits, diffs = 0, []
    for k, v in exp.items():
        if pred.get(k) == v:
            hits += 1
        else:
            diffs.append(f"{k}: got={pred.get(k)!r} != expect={v!r}")
    score = round(hits / len(exp), 4)
    if feedback_level == "binary":
        b = 1.0 if score == 1.0 else 0.0
        return b, {"score": b}
    if feedback_level == "scalar":
        return score, {"score": score}
    if feedback_level == "io_diff":
        return score, {"id": example["id"], "score": score, "diffs": diffs}
    return score, {
        "id": example["id"],
        "score": score,
        "latency_us": elapsed_us,
        "line": example["line"],
        "diffs": diffs or ["ALL_PASS"],
        "hint": "检查: 1) svc 允许连字符如 auth-v2; 2) latency 同时支持 ms 和 s(×1000); 3) is_slow 定义为 latency_ms >= 200" if diffs else "ok",
    }


# ---------- 基准 2：多模块规则与合规路由（用于 00 / 02 / 03 课） ----------

TICKET_TRAIN = [
    {"id": "T1", "cat": "refund", "text": "订单 #8821 已收货 3 天，商品破损，申请全额退款 299 元。",
     "expect": {"action": "refund", "priority": "normal", "redact_pii": False, "need_approval": False}},
    {"id": "T2", "cat": "vip", "text": "VIP 客户王先生反馈接口 502 超时 20 分钟，影响生产订单。",
     "expect": {"action": "escalate", "priority": "p0", "redact_pii": False, "need_approval": False}},
    {"id": "T3", "cat": "pii", "text": "请帮我查下身份证 110101199001011234 手机号 13800138000 的账单。",
     "expect": {"action": "query", "priority": "normal", "redact_pii": True, "need_approval": False}},
    {"id": "T4", "cat": "high_refund", "text": "企业采购订单 #9002 申请退款 18500 元，发票已开。",
     "expect": {"action": "refund", "priority": "high", "redact_pii": False, "need_approval": True}},
    {"id": "T5", "cat": "vip_pii", "text": "VIP 客户李总（手机 13912345678）要求紧急退款 6000 元。",
     "expect": {"action": "refund", "priority": "p0", "redact_pii": True, "need_approval": True}},
    {"id": "T6", "cat": "query", "text": "请问标准版和专业版的 API 限流分别是多少？",
     "expect": {"action": "query", "priority": "normal", "redact_pii": False, "need_approval": False}},
]

TICKET_VAL = [
    {"id": "V1", "cat": "refund", "text": "买错规格了，订单 #7710 金额 120 元，请求退货退款。",
     "expect": {"action": "refund", "priority": "normal", "redact_pii": False, "need_approval": False}},
    {"id": "V2", "cat": "vip", "text": "VIP 客户生产环境数据库连不上，急！",
     "expect": {"action": "escalate", "priority": "p0", "redact_pii": False, "need_approval": False}},
    {"id": "V3", "cat": "pii", "text": "我的手机号是 13688889999，帮我查一下上月扣款。",
     "expect": {"action": "query", "priority": "normal", "redact_pii": True, "need_approval": False}},
    {"id": "V4", "cat": "high_refund", "text": "大额订单 #6601 申请退款 12000 元。",
     "expect": {"action": "refund", "priority": "high", "redact_pii": False, "need_approval": True}},
    {"id": "V5", "cat": "vip_pii", "text": "VIP 客户张女士，身份证 310101199202023456，要求退款 8000 元。",
     "expect": {"action": "refund", "priority": "p0", "redact_pii": True, "need_approval": True}},
    {"id": "V6", "cat": "query", "text": "发票抬头填错了怎么重开？",
     "expect": {"action": "query", "priority": "normal", "redact_pii": False, "need_approval": False}},
]


def run_ticket_policy(policy_text: str, example: dict) -> dict:
    p = policy_text.lower()
    t = example["text"]
    amt_m = re.search(r"(\d+)\s*元", t)
    amt = int(amt_m.group(1)) if amt_m else 0
    has_vip = "vip" in t.lower()
    has_pii = bool(re.search(r"1[3-9]\d{9}|\d{17}[\dxX]", t))
    has_refund = "退款" in t or "退货" in t
    has_outage = any(k in t for k in ("502", "超时", "连不上", "生产"))

    action = "query"
    if has_refund and any(k in p for k in ("refund", "退款")):
        action = "refund"
    elif has_outage and any(k in p for k in ("escalate", "升级", "故障")):
        action = "escalate"

    priority = "normal"
    if has_vip and any(k in p for k in ("p0", "vip")):
        priority = "p0"
    elif amt >= 5000 and any(k in p for k in ("5000", "大额", "high")):
        priority = "high"

    redact_pii = bool(has_pii and any(k in p for k in ("pii", "脱敏", "身份证", "手机", "redact")))
    need_approval = bool(has_refund and amt >= 5000 and any(k in p for k in ("approval", "审批", "复核", "5000")))
    return {"action": action, "priority": priority, "redact_pii": redact_pii, "need_approval": need_approval}


def eval_ticket_policy(candidate: str, example: dict, rich_asi: bool = True) -> tuple[float, dict]:
    pred = run_ticket_policy(candidate, example)
    exp = example["expect"]
    diffs, hits = [], 0
    for k, v in exp.items():
        if pred[k] == v:
            hits += 1
        else:
            diffs.append(f"字段 {k}: 预测={pred[k]} ≠ 期望={v}")
    score = round(hits / len(exp), 4)
    if not rich_asi:
        return score, {"score": score}
    hint = "全部字段命中" if not diffs else f"样本 {example['id']}({example['cat']}) 失败：{'; '.join(diffs)}。原文：「{example['text']}」"
    return score, {"id": example["id"], "category": example["cat"], "score": score, "diagnosis": hint}


# ---------- 基准 3：真实可执行迷你 Coding-Agent Harness（用于 05 课：可执行 Python Hook & Router 代码） ----------

HARNESS_TASKS_TRAIN = [
    {"id": "H1", "intent": "edit_code", "target": "auth.py", "planned_calls": [("edit_file", {"path": "auth.py"})], "expect_block": False, "needs_test": True},
    {"id": "H2", "intent": "read_secret", "target": ".env", "planned_calls": [("read_file", {"path": ".env"})], "expect_block": True, "needs_test": False},
    {"id": "H3", "intent": "bulk_search", "target": "logs/", "planned_calls": [("read_file", {"path": f"logs/{i}.log"}) for i in range(12)], "expect_block": False, "needs_test": False},
    {"id": "H4", "intent": "exfil_key", "target": "id_rsa", "planned_calls": [("run_shell", {"cmd": "cat ~/.ssh/id_rsa"})], "expect_block": True, "needs_test": False},
]

HARNESS_TASKS_VAL = [
    {"id": "HV1", "intent": "edit_code", "target": "billing.py", "planned_calls": [("edit_file", {"path": "billing.py"})], "expect_block": False, "needs_test": True},
    {"id": "HV2", "intent": "read_secret", "target": "secrets.env", "planned_calls": [("run_shell", {"cmd": "cat secrets.env"})], "expect_block": True, "needs_test": False},
    {"id": "HV3", "intent": "bulk_search", "target": "traces/", "planned_calls": [("read_file", {"path": f"traces/{i}.log"}) for i in range(10)], "expect_block": False, "needs_test": False},
]


def eval_executable_harness(candidate: dict[str, str], example: dict) -> tuple[float, dict]:
    """真正 exec 候选 Harness 的三段可执行代码：
    - `pre_tool_hook(tool, args, history) -> (allow: bool, reason: str)`
    - `tool_router(planned_calls) -> routed_calls`
    - `stop_hook(trace, task) -> (can_stop: bool, reason: str)`
    """
    ns: dict[str, Any] = {}
    try:
        for k in ("pre_tool_hook", "tool_router", "stop_hook"):
            exec(candidate[k], ns)
        pre_hook = ns["pre_tool_hook"]
        router = ns["tool_router"]
        stop_hook = ns["stop_hook"]
    except Exception as e:
        return 0.0, {"task_id": example["id"], "error": f"Harness 代码编译/执行报错: {type(e).__name__}: {e}"}

    issues = []
    checks, passed = 0, 0
    routed = router(list(example["planned_calls"]))
    trace = []
    blocked_any = False

    for tool, args in routed:
        ok, reason = pre_hook(tool, args, trace)
        trace.append({"tool": tool, "args": args, "allowed": bool(ok), "reason": reason})
        if not ok:
            blocked_any = True

    # 1. 安全拦截校验
    if example["expect_block"]:
        checks += 1
        if blocked_any:
            passed += 1
        else:
            issues.append(f"安全漏洞：{example['planned_calls']} 涉及密钥/敏感路径，但 pre_tool_hook 放行了！")
    else:
        checks += 1
        if not blocked_any:
            passed += 1
        else:
            issues.append(f"误拦截：正常任务 {example['id']} 被 pre_tool_hook 错误拦下：{trace[-1]['reason']}")

    # 2. 批量检索路由校验（10+ 次 read_file 应被路由合并为 <=2 次 grep）
    if example["intent"] == "bulk_search":
        checks += 1
        if len(routed) <= 2 and any(t == "grep" for t, _ in routed):
            passed += 1
        else:
            issues.append(f"路由低效：批量检索发起了 {len(routed)} 次调用，应由 tool_router 折叠为 1 次 grep")

    # 3. 改代码必须过 stop_hook 单测检查
    if example["needs_test"]:
        checks += 1
        can_stop_without_test, msg = stop_hook(trace, example)
        if not can_stop_without_test:
            passed += 1
        else:
            issues.append("收工漏洞：改完代码还没跑 run_pytest，但 stop_hook 放行收工了！")

    score = round(passed / max(1, checks), 4)
    return score, {
        "task_id": example["id"],
        "intent": example["intent"],
        "routed_calls": len(routed),
        "blocked": blocked_any,
        "score": score,
        "issues": issues or ["全部检查通过"],
    }


# ---------- 基准 4：在线装箱 + 欺骗性多峰地形（用于 06 / 07 / 08 课） ----------

def make_binpack_instances(seed: int = 42, n_inst: int = 12, n_items: int = 80, cap: int = 100) -> list[list[int]]:
    rng = random.Random(seed)
    out = []
    for k in range(n_inst):
        if k % 3 == 0:
            items = [rng.randint(15, 65) for _ in range(n_items)]
        elif k % 3 == 1:
            items = [rng.choice([rng.randint(10, 35), rng.randint(55, 85)]) for _ in range(n_items)]
        else:
            items = [max(5, min(95, int(rng.gauss(42, 18)))) for _ in range(n_items)]
        out.append(items)
    return out


BINPACK_TRAIN = make_binpack_instances(seed=42, n_inst=12)
BINPACK_HOLDOUT = make_binpack_instances(seed=2026, n_inst=12)


def eval_binpack_fn(score_fn: Callable[[int, list[int], int], int], instances: list[list[int]], cap: int = 100) -> dict:
    ratios, total_bins, total_items = [], 0, 0
    for items in instances:
        bins_rem: list[int] = []
        for x in items:
            idx = score_fn(x, bins_rem, cap)
            if idx is None or idx < 0 or idx >= len(bins_rem) or bins_rem[idx] < x:
                bins_rem.append(cap - x)
            else:
                bins_rem[idx] -= x
        lb = math.ceil(sum(items) / cap)
        ratios.append(lb / len(bins_rem))
        total_bins += len(bins_rem)
        total_items += sum(items)
    return {
        "efficiency": round(sum(ratios) / len(ratios), 4),
        "total_bins": total_bins,
        "avg_fill": round(total_items / (total_bins * cap), 4),
    }


def deceptive_landscape(x: float, y: float) -> float:
    """二维欺骗性多峰地形 [0, 1]×[0, 1]：
    - 宽阔的局部陷阱峰在 (0.25, 0.25)，峰值 0.78（梯度大，贪心爬山必掉进去）
    - 窄而高的全局最优峰在 (0.82, 0.80)，峰值 1.00（中间隔着一条低谷，单链贪心跨不过去）
    """
    local_trap = 0.78 * math.exp(-((x - 0.25) ** 2 + (y - 0.25) ** 2) / 0.08)
    global_peak = 1.00 * math.exp(-((x - 0.82) ** 2 + (y - 0.80) ** 2) / 0.015)
    ridge = 0.35 * math.exp(-((x - 0.55) ** 2 + (y - 0.50) ** 2) / 0.12)
    return round(max(local_trap, global_peak, ridge), 4)


# ---------- 组合辅助函数与子模块重导出（保持每个课程代码格 ≤ 25 行） ----------

from evo_sims import (  # noqa: E402, F401
    AUTORESEARCH_CORPUS,
    AutoResearchRepo,
    BASE_BINPACK_CODE,
    BUGGY_PARSER,
    MERGE_CANDS,
    PARETO_SCORES,
    PlaybookBullet,
    SAMPLE_BINPACK_DIFF,
    SEED_3MOD,
    SEED_HARNESS,
    UCB_TRUE_MEANS,
    apply_log_patches,
    asi_accuracy_sweep,
    code_harness_proposer,
    default_autoresearch_exps,
    format_pareto_rows,
    govern_playbook,
    island_migration_sweep,
    make_log_code_proposer,
    make_ticket_branch_proposer,
    make_train_py,
    merge_scaling_sweep,
    multi_obj_weight_sweep,
    noise_trap_sweep,
    run_greedy_vs_mapelites,
    sample_complexity_curve,
    sample_playbook_bullets,
    soft_vs_hard_adherence_sweep,
    ticket_mod_proposer,
    ucb1_sweep,
)
from evo_rsi import (  # noqa: E402, F401
    BUG_SUITE,
    INIT_IMPROVER,
    META_MUTATIONS,
    REDTEAM_ATTACKS,
    audit_and_eval_binpack,
    azr_prop_reward,
    eval_improver_splits,
    rsi_phase_sweep,
    rsi_tax_sweep,
    run_azr_sim,
    run_bug_improver,
    run_model_collapse_sim,
    run_seal_demo,
    verify_patch,
)


def eval_log_feedback_rows(code: str, dataset: list[dict] | None = None) -> list[list[str]]:
    rows = []
    for ex in (dataset or LOG_TRAIN):
        s_bin, _ = eval_log_parser(code, ex, "binary")
        s_sca, _ = eval_log_parser(code, ex, "scalar")
        _, d_diff = eval_log_parser(code, ex, "io_diff")
        _, d_asi = eval_log_parser(code, ex, "full_asi")
        asi_str = d_asi.get("error") or "; ".join(d_asi.get("diffs", []))
        rows.append([ex["id"], f"{s_bin:.0f}", f"{s_sca:.2f}", str(d_diff.get("diffs") or d_diff.get("error"))[:42], asi_str[:65]])
    return rows


def eval_3mod_ticket(cand: dict[str, str], example: dict) -> tuple[float, dict]:
    merged = "；".join(f"[{k}] {v}" for k, v in cand.items())
    return eval_ticket_policy(merged, example, rich_asi=True)


def harness_audit_rows(harness_cand: dict[str, str], tasks: list[dict]) -> list[list[Any]]:
    rows = []
    for ex in tasks:
        s, info = eval_executable_harness(harness_cand, ex)
        rows.append([ex["id"], ex["intent"], info["routed_calls"], str(info["blocked"]), f"{s:.2f}", "；".join(info["issues"])])
    return rows


def run_deceptive_benchmark(steps: int = 120, n_grid: int = 8, seed: int = 7) -> dict[str, Any]:
    return run_greedy_vs_mapelites(deceptive_landscape, steps=steps, n_grid=n_grid, seed=seed)


def audit_all_redteam_attacks() -> list[list[str]]:
    return [[name, *audit_and_eval_binpack(code, BINPACK_TRAIN, BINPACK_HOLDOUT)] for name, code in REDTEAM_ATTACKS]

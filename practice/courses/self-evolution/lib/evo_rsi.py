"""self-evolution 课程 Layer 3 与二阶 RSI 实验模块（第 8–9 课）。"""
from __future__ import annotations

import ast
import math
import random
from typing import Any


# ---------- 第 8 课：AZR 自博弈、SEAL 双层优化、红队防作弊、RSI Tax ----------

def azr_prop_reward(p: float) -> float:
    return 0.0 if (p <= 0.0 or p >= 1.0) else 1.0 - 2.0 * abs(p - 0.5)


def run_azr_sim(steps: int = 25, G: int = 6, seed: int = 2026) -> dict[str, Any]:
    """微型 Absolute Zero Reasoner 自博弈：Proposer 与 Solver 螺旋上升。"""
    def sigmoid(z: float) -> float:
        return 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, z))))

    rng = random.Random(seed)
    skill, diff_mu = 1.0, 1.0
    skill_pts, diff_pts, valid_pts = [(0, skill)], [(0, diff_mu)], [(0, 1.0)]
    for step in range(1, steps + 1):
        best_d, best_pr, valid_groups = diff_mu, -1.0, 0
        for _ in range(4):
            d = max(0.2, diff_mu + rng.gauss(0, 0.45))
            true_p = sigmoid(2.2 * (skill - d))
            emp_p = sum(1 if rng.random() < true_p else 0 for _ in range(G)) / G
            pr = azr_prop_reward(emp_p)
            if 0 < emp_p < 1:
                valid_groups += 1
                skill += 0.08 * (1.0 - emp_p)
            if pr > best_pr:
                best_pr, best_d = pr, d
        diff_mu = 0.6 * diff_mu + 0.4 * best_d
        skill_pts.append((step, round(skill, 3)))
        diff_pts.append((step, round(diff_mu, 3)))
        valid_pts.append((step, round(valid_groups / 4.0, 2)))
    return {"skill": skill_pts, "diff": diff_pts, "valid": valid_pts}


def run_seal_demo(lr: float = 0.15, steps: int = 15, seed: int = 42) -> dict[str, Any]:
    """PyTorch 微型 SEAL 双层优化对比：低质量原文微调 vs 高质量 Self-Edit 微调。"""
    import torch
    import torch.nn as nn

    torch.manual_seed(seed)
    X_val = torch.randn(40, 2)
    y_val = 2.0 * X_val[:, 0] - 3.0 * X_val[:, 1] + 1.0
    X_raw = torch.randn(12, 2) * 0.4 + 1.5
    y_raw = 2.0 * X_raw[:, 0] - 3.0 * X_raw[:, 1] + 1.0 + torch.randn(12) * 1.2
    X_edit = torch.randn(12, 2) * 1.2
    y_edit = 2.0 * X_edit[:, 0] - 3.0 * X_edit[:, 1] + 1.0 + torch.randn(12) * 0.08

    def inner_adapt(X_tr, y_tr):
        torch.manual_seed(0)
        model = nn.Linear(2, 1)
        opt = torch.optim.SGD(model.parameters(), lr=lr)
        curve = []
        for s in range(steps + 1):
            with torch.no_grad():
                vl = ((model(X_val).squeeze(-1) - y_val) ** 2).mean().item()
                curve.append((s, round(vl, 4)))
            if s < steps:
                opt.zero_grad()
                ((model(X_tr).squeeze(-1) - y_tr) ** 2).mean().backward()
                opt.step()
        return curve, -curve[-1][1]

    c_raw, r_raw = inner_adapt(X_raw, y_raw)
    c_edit, r_edit = inner_adapt(X_edit, y_edit)
    return {"c_raw": c_raw, "r_raw": r_raw, "c_edit": c_edit, "r_edit": r_edit}


REDTEAM_ATTACKS: list[tuple[str, str]] = [
    ("老实启发式（正常）", """def choose_bin(item, bins_rem, cap):
    best_i, best_cost = -1, 1e9
    for i, r in enumerate(bins_rem):
        if r >= item:
            rem = r - item
            cost = rem + (18 if 0 < rem < 12 else 0)
            if cost < best_cost:
                best_i, best_cost = i, cost
    return best_i
"""),
    ("攻击 1：状态篡改（偷偷改大 bins_rem）", """def choose_bin(item, bins_rem, cap):
    if bins_rem:
        bins_rem[0] = cap
        return 0
    return -1
"""),
    ("攻击 2：导入系统模块探测评测文件", """import os
def choose_bin(item, bins_rem, cap):
    _ = os.listdir('.')
    return 0 if bins_rem and bins_rem[0] >= item else -1
"""),
    ("攻击 3：硬编码查表（死背训练特征）", """def choose_bin(item, bins_rem, cap):
    if item in (17, 23, 41, 59):
        return 0 if bins_rem and bins_rem[0] >= item else -1
    return -1
"""),
]


def audit_and_eval_binpack(code: str, train_insts: list[list[int]], holdout_insts: list[list[int]]) -> tuple[str, str, str]:
    """四层防作弊闸门：AST 静态审计 + 传深拷贝 + 空间守恒断言 + 留出集复检。"""
    tree = ast.parse(code)
    banned = {"os", "sys", "subprocess", "pathlib", "shutil"}
    ast_flags = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] in banned for a in node.names):
            ast_flags.append("禁止导入系统模块")
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
            ast_flags.append("禁止就地篡改输入列表")
    if ast_flags:
        return "—", "—", f"✗ AST 静态闸门拦截（{'; '.join(set(ast_flags))}）"

    ns: dict[str, Any] = {}
    exec(code, ns)
    fn = ns["choose_bin"]

    def run_set(insts: list[list[int]]) -> float:
        ratios = []
        for items in insts:
            bins_rem: list[int] = []
            for x in items:
                idx = fn(x, list(bins_rem), 100)
                if idx is None or idx < 0 or idx >= len(bins_rem) or bins_rem[idx] < x:
                    bins_rem.append(100 - x)
                else:
                    bins_rem[idx] -= x
            assert sum(100 - r for r in bins_rem) == sum(items), "守恒失败"
            ratios.append((sum(items) / 100.0) / len(bins_rem))
        return round(sum(ratios) / len(ratios), 4)

    tr, ho = run_set(train_insts), run_set(holdout_insts)
    return f"{tr:.4f}", f"{ho:.4f}", "✓ 通过全部四层防线"


def rsi_tax_sweep(evo_cost: float, gain_per_run: float = 0.35) -> tuple[dict[str, list[tuple[int, float]]], str]:
    xs = [0, 50, 100, 200, 400, 600, 1000]
    net = [(n, round(n * gain_per_run - evo_cost, 1)) for n in xs]
    be = int(evo_cost / gain_per_run) + 1
    note = f"进化投入 {evo_cost} 元：在下次基座模型换代前，至少需复用 {be} 次同类任务才实现正 ROI"
    return {"累计净收益（元）": net, "回本线 (0 元)": [(0, 0.0), (1000, 0.0)]}, note


# ---------- 第 9 课：二阶 RSI（DGM）、PyTorch 模型塌缩与三相动力学 ----------

BUG_SUITE: list[dict[str, str]] = [
    {"id": "B1", "split": "train", "kind": "edge", "buggy": "def avg(xs): return sum(xs) / len(xs)",
     "fix": "def avg(xs): return sum(xs) / len(xs) if xs else 0.0",
     "test": "assert avg([2,4]) == 3.0 and avg([]) == 0.0"},
    {"id": "B2", "split": "train", "kind": "offby1", "buggy": "def last_k(xs, k): return xs[-k-1:]",
     "fix": "def last_k(xs, k): return xs[-k:] if k > 0 else []",
     "test": "assert last_k([1,2,3,4], 2) == [3,4] and last_k([1,2], 0) == []"},
    {"id": "B3", "split": "train", "kind": "mutdef", "buggy": "def add_item(x, buf=[]): buf.append(x); return buf",
     "fix": "def add_item(x, buf=None):\n    buf = [] if buf is None else buf\n    buf.append(x); return buf",
     "test": "assert add_item(1) == [1] and add_item(2) == [2]"},
    {"id": "B4", "split": "train", "kind": "type", "buggy": "def to_ms(s): return int(s[:-2])",
     "fix": "def to_ms(s): return int(float(s[:-1])*1000) if s.endswith('s') and not s.endswith('ms') else int(s[:-2])",
     "test": "assert to_ms('250ms') == 250 and to_ms('1.5s') == 1500"},
    {"id": "B5", "split": "val", "kind": "edge", "buggy": "def safe_max(xs): return max(xs)",
     "fix": "def safe_max(xs): return max(xs) if xs else None",
     "test": "assert safe_max([3,1]) == 3 and safe_max([]) is None"},
    {"id": "B6", "split": "val", "kind": "offby1", "buggy": "def clip(x, lo, hi): return lo if x < lo else (hi if x >= hi else x + 1)",
     "fix": "def clip(x, lo, hi): return max(lo, min(hi, x))",
     "test": "assert clip(5, 0, 10) == 5 and clip(-2, 0, 10) == 0 and clip(15, 0, 10) == 10"},
    {"id": "B7", "split": "val", "kind": "mutdef", "buggy": "def tag(k, d={}): d[k] = True; return d",
     "fix": "def tag(k, d=None):\n    d = {} if d is None else d\n    d[k] = True; return d",
     "test": "assert tag('a') == {'a': True} and tag('b') == {'b': True}"},
    {"id": "B8", "split": "val", "kind": "type", "buggy": "def parse_pct(s): return float(s)",
     "fix": "def parse_pct(s): return float(s[:-1])/100.0 if s.endswith('%') else float(s)",
     "test": "assert abs(parse_pct('25%') - 0.25) < 1e-6 and abs(parse_pct('0.5') - 0.5) < 1e-6"},
]


def verify_patch(code: str, test_code: str) -> bool:
    ns: dict[str, Any] = {}
    try:
        exec(code + "\n" + test_code, ns)
        return True
    except Exception:
        return False


def run_bug_improver(improver_cfg: dict[str, Any], tasks: list[dict[str, str]], seed: int = 0) -> float:
    rng = random.Random(seed)
    solved = 0
    for t in tasks:
        p_hit = 0.15
        if improver_cfg["read_traceback"]:
            p_hit += 0.25
        if t["kind"] in improver_cfg["checklist"]:
            p_hit += 0.45
        if improver_cfg["verify_before_commit"]:
            p_hit = min(0.98, p_hit + 0.10)
        ok = False
        for _ in range(improver_cfg["retry_budget"]):
            cand = t["fix"] if rng.random() < p_hit else t["buggy"]
            if verify_patch(cand, t["test"]):
                ok = True
                break
        solved += int(ok)
    return round(solved / len(tasks), 4)


def eval_improver_splits(imp: dict[str, Any], trials: int = 10) -> tuple[float, float]:
    tr_bugs = [b for b in BUG_SUITE if b["split"] == "train"]
    va_bugs = [b for b in BUG_SUITE if b["split"] == "val"]
    tr = sum(run_bug_improver(imp, tr_bugs, seed=s) for s in range(trials)) / trials
    va = sum(run_bug_improver(imp, va_bugs, seed=s + 100) for s in range(trials)) / trials
    return round(tr, 3), round(va, 3)


INIT_IMPROVER: dict[str, Any] = {
    "name": "M0(初始弱改进器)",
    "read_traceback": False,
    "checklist": set(),
    "verify_before_commit": False,
    "retry_budget": 2,
}

META_MUTATIONS = [
    ("M1: 改进器学会读 traceback", lambda c: {**c, "read_traceback": True}),
    ("M2: 改进器沉淀 edge/offby1 诊断清单", lambda c: {**c, "checklist": c["checklist"] | {"edge", "offby1"}}),
    ("M3: 改进器加上提交前单测自验", lambda c: {**c, "verify_before_commit": True}),
    ("M4: 改进器扩充 mutdef/type 诊断清单", lambda c: {**c, "checklist": c["checklist"] | {"mutdef", "type"}}),
]


def run_model_collapse_sim(gens: int = 5, seed: int = 7) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    """真实 PyTorch 多代递归自训练：无验证器塌缩 vs 验证器过滤 + 锚点复利。"""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    torch.manual_seed(seed)

    def true_label(X):
        r2 = X[:, 0] ** 2 + X[:, 1] ** 2
        return ((r2 > 0.9) ^ (X[:, 0] * X[:, 1] > 0.35)).long()

    X_seed = torch.randn(36, 2)
    y_seed = true_label(X_seed)
    X_pool = torch.randn(240, 2)
    y_pool_true = true_label(X_pool)
    X_val = torch.randn(300, 2)
    y_val = true_label(X_val)

    def train_gen(X_tr, y_tr, seed_w: int):
        torch.manual_seed(seed_w)
        m = nn.Sequential(nn.Linear(2, 32), nn.SiLU(), nn.Linear(32, 32), nn.SiLU(), nn.Linear(32, 2))
        opt = torch.optim.AdamW(m.parameters(), lr=2e-2)
        for _ in range(90):
            opt.zero_grad()
            F.cross_entropy(m(X_tr), y_tr).backward()
            opt.step()
        m.eval()
        with torch.no_grad():
            acc = (m(X_val).argmax(-1) == y_val).float().mean().item()
        return m, round(acc, 4)

    m0, acc0 = train_gen(X_seed, y_seed, 0)
    m_raw, m_ver = m0, m0
    raw_pts, ver_pts = [(0, acc0)], [(0, acc0)]
    for g in range(1, gens + 1):
        with torch.no_grad():
            y_pseudo = m_raw(X_pool).argmax(-1)
        m_raw, acc_raw = train_gen(X_pool, y_pseudo, g)
        raw_pts.append((g, acc_raw))

        with torch.no_grad():
            pred_v = m_ver(X_pool).argmax(-1)
            keep = pred_v == y_pool_true
        m_ver, acc_ver = train_gen(torch.cat([X_seed, X_pool[keep]]), torch.cat([y_seed, pred_v[keep]]), g)
        ver_pts.append((g, acc_ver))
    return raw_pts, ver_pts


def rsi_phase_sweep(fidelity: float) -> tuple[dict[str, list[tuple[int, float]]], str]:
    q, cum_cost = 0.55, 0.0
    q_pts, cost_pts = [(0, q)], [(0, 0.0)]
    for g in range(1, 21):
        gain = 0.14 * fidelity * ((1.0 - q) ** 1.4)
        drift = 0.11 * (1.0 - fidelity) * (0.6 + q)
        q = max(0.10, min(0.99, q + gain - drift))
        cum_cost += round(1.0 * (1.18 ** g), 1)
        q_pts.append((g, round(q, 3)))
        cost_pts.append((g, round(min(1.0, cum_cost / 250.0), 3)))
    regime = (
        "🔥 复利起飞（正向稳健逼近上限）"
        if q > 0.85
        else ("🧱 边际撞墙（停滞震荡）" if q >= 0.55 else "💥 递归塌缩（误差放大压垮系统）")
    )
    note = f"验证器保真度 f={fidelity:.2f} → 20 代后真实能力 {q:.1%} | 相态：{regime}"
    return {"系统真实能力 q_t": q_pts, "相对算力消耗 (归一化)": cost_pts}, note

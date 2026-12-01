"""self-evolution 课程公共模拟器、提议器与实验脚手架（第 0–7 课）。"""
from __future__ import annotations

import ast
import math
import pathlib
import random
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Any, Callable


# ---------- 第 0 课：信息带宽与样本复杂度滑块 ----------

def sample_complexity_curve(D: int) -> tuple[dict[str, list[tuple[float, float]]], str]:
    targets = [0.5, 0.6, 0.7, 0.8, 0.9, 0.95]
    rlvr_pts = [(t, round(D * 14 * (t ** 2) + 8, 1)) for t in targets]
    hc_pts = [(t, round(D * 4.5 * t + 4, 1)) for t in targets]
    gepa_pts = [(t, round(3.0 * math.log2(D + 1) * (0.6 + 1.8 * t), 1)) for t in targets]
    ratio = rlvr_pts[-1][1] / max(1.0, gepa_pts[-1][1])
    note = (
        f"约束数 D={D} 达到 95%：标量 RLVR 约需 {rlvr_pts[-1][1]:.0f} 次 "
        f"vs GEPA 约 {gepa_pts[-1][1]:.0f} 次（样本效率高约 {ratio:.1f}×）"
    )
    return {
        "标量 RLVR (0/1 稀疏信号)": rlvr_pts,
        "无诊断爬山 (每次盲改 1 处)": hc_pts,
        "GEPA 文本反思 (带 ASI 诊断)": gepa_pts,
    }, note


# ---------- 第 1 & 4 课：真实可执行日志解析器与反馈消融 ----------

BUGGY_PARSER = """import re
def parse_log(line: str) -> dict:
    lv = re.search(r"\\[(\\w+)\\]", line).group(1)
    svc = re.search(r"svc=(\\w+)", line).group(1)
    st = int(re.search(r"status=(\\d+)", line).group(1))
    lat = int(re.search(r"latency=(\\d+)ms", line).group(1))
    return {"level": lv, "svc": svc, "status": st, "latency_ms": lat, "is_slow": lat > 300}
"""


def apply_log_patches(fix_svc: bool, fix_unit: bool, fix_thr: bool) -> str:
    """按 3 个独立修复开关生成可执行 parse_log 代码。"""
    svc_pat = r"svc=([\w-]+)" if fix_svc else r"svc=(\w+)"
    lat_code = (
        'm = re.search(r"latency=([\\d.]+)(ms|s)", line)\n'
        '    lat = int(round(float(m.group(1)) * (1000 if m.group(2) == "s" else 1)))'
        if fix_unit
        else 'lat = int(re.search(r"latency=(\\d+)ms", line).group(1))'
    )
    thr_expr = "lat >= 200" if fix_thr else "lat > 300"
    return (
        "import re\n"
        "def parse_log(line: str) -> dict:\n"
        '    lv = re.search(r"\\[(\\w+)\\]", line).group(1)\n'
        f'    svc = re.search(r"{svc_pat}", line).group(1)\n'
        '    st = int(re.search(r"status=(\\d+)", line).group(1))\n'
        f"    {lat_code}\n"
        f'    return {{"level": lv, "svc": svc, "status": st, "latency_ms": lat, "is_slow": {thr_expr}}}\n'
    )


def make_log_code_proposer(has_asi: bool, seed: int = 11) -> Callable[[str], str]:
    """构造可控提议器：无 ASI 时盲目随机翻转，有 ASI 时按报错与字段 diff 精准修复。"""
    rng = random.Random(seed)

    def proposer(prompt: str) -> str:
        cur_svc = r"[\w-]" in prompt
        cur_unit = "(ms|s)" in prompt
        cur_thr = "lat >= 200" in prompt
        if not has_asi:
            pick = rng.choice(["svc", "unit", "thr", "noop"])
            if pick == "svc":
                cur_svc = not cur_svc
            elif pick == "unit":
                cur_unit = not cur_unit
            elif pick == "thr":
                cur_thr = not cur_thr
        else:
            if "AttributeError" in prompt or "latency_ms" in prompt or "1.25s" in prompt:
                cur_unit = True
            if "svc:" in prompt or "auth-v2" in prompt:
                cur_svc = True
            if "is_slow:" in prompt:
                cur_thr = True
        return "```python\n" + apply_log_patches(cur_svc, cur_unit, cur_thr) + "```"

    return proposer


def asi_accuracy_sweep(p_acc: float) -> tuple[dict[str, list[tuple[int, float]]], str]:
    rng = random.Random(7)
    K, trials, rounds = 6, 80, 16
    acc_curve = [0.0] * (rounds + 1)
    for _ in range(trials):
        fixed = 0
        for t in range(rounds + 1):
            acc_curve[t] += fixed / K
            if fixed < K:
                if rng.random() < p_acc:
                    fixed += 1
                elif rng.random() < 0.30 and fixed > 0:
                    fixed -= 1
    pts = [(t, round(v / trials, 3)) for t, v in enumerate(acc_curve)]
    note = f"归因准确率={p_acc:.0%}：16 轮后修复率 {pts[-1][1]:.1%}（<50% 时误归因回归会抵消进步）"
    return {"期望修复率": pts}, note


# ---------- 第 2 课：GEPA 帕累托剪枝与多目标权衡 ----------

PARETO_SCORES: dict[int, list[float]] = {
    0: [0.6, 0.6, 0.6, 0.6, 0.6, 0.6],  # P0: 中庸平均 0.60（没有任何一题最高）
    1: [1.0, 1.0, 1.0, 0.2, 0.2, 0.2],  # P1: 题 0,1,2 专家
    2: [0.2, 0.2, 0.2, 1.0, 1.0, 0.2],  # P2: 题 3,4 专家
    3: [1.0, 1.0, 0.1, 0.1, 0.1, 0.1],  # P3: 题 0,1 并列第一但被 P1 支配
    4: [0.1, 0.1, 0.1, 0.1, 0.1, 0.9],  # P4: 题 5 唯一专家
}


def format_pareto_rows(
    scores_mat: dict[int, list[float]],
    front: dict[int, set[int]],
    dom: set[int],
    clean_front: dict[int, set[int]],
) -> list[list[str]]:
    n_q = len(next(iter(scores_mat.values())))
    agg = [round(sum(scores_mat[p]) / n_q, 4) for p in range(len(scores_mat))]
    freq: dict[int, int] = {}
    for f in clean_front.values():
        for p in f:
            freq[p] = freq.get(p, 0) + 1
    tot = max(1, sum(freq.values()))
    rows = []
    for p in range(len(scores_mat)):
        status = "✗ 被剪枝" if p in dom else ("✓ 守擂精英" if p in freq else "✗ 未上前沿")
        prob = f"{freq[p]}/{tot} ({freq[p]/tot:.1%})" if p in freq else "0%"
        rows.append([f"P{p}", f"{agg[p]:.2f}", str([k for k in range(n_q) if p in front[k]]), status, prob])
    return rows


def make_ticket_branch_proposer() -> Callable[[str], str]:
    variants = [
        "退款 action=refund；VIP 设 p0 并 escalate",
        "身份证/手机号脱敏 redact_pii=True；基础查询",
        "退款 action=refund；金额>=5000 设 high 且 need_approval=True",
        "退款 action=refund；VIP 设 p0 并 escalate；身份证/手机号脱敏 redact_pii=True；金额>=5000 设 high 且 need_approval=True",
    ]
    idx = {"k": 0}

    def fn(prompt: str) -> str:
        c = variants[idx["k"] % len(variants)]
        idx["k"] += 1
        return f"```\n{c}\n```"

    return fn


def multi_obj_weight_sweep(w_cost: float) -> tuple[dict[str, list[tuple[int, float]]], str]:
    cands = [
        ("极简直答", 0.62, 1.0),
        ("单步工具", 0.76, 2.2),
        ("反思校验", 0.84, 3.8),
        ("冗余多步(被支配)", 0.78, 5.5),
        ("精简Hook+反思", 0.90, 4.6),
        ("重型多Agent", 0.94, 9.5),
    ]
    pts = [(i, round(a - w_cost * (c / 10.0), 3)) for i, (_, a, c) in enumerate(cands)]
    bi = max(range(len(cands)), key=lambda i: pts[i][1])
    note = (
        f"w_cost={w_cost:.2f} → 赢家「{cands[bi][0]}」（acc={cands[bi][1]}, cost={cands[bi][2]}）；"
        "被支配解（#3）在任意权重下都不可能胜出"
    )
    return {"加权标量分 (acc - w*cost)": pts}, note


# ---------- 第 3 课：System-Aware Merge 谱系树与多模块进化 ----------

MERGE_CANDS: list[dict[str, str]] = [
    {"action": "v0_query", "pii": "v0_none", "approval": "v0_none"},      # P0 (祖先)
    {"action": "v1_refund", "pii": "v0_none", "approval": "v0_none"},     # P1 (改了 action)
    {"action": "v0_query", "pii": "v1_redact", "approval": "v0_none"},    # P2 (改了 pii)
    {"action": "v1_refund", "pii": "v0_none", "approval": "v1_gt5000"},   # P3 (P1->改了 approval)
    {"action": "v2_escal", "pii": "v0_none", "approval": "v0_none"},      # P4 (只改了 action，与 P1 冲突)
]

SEED_3MOD: dict[str, str] = {
    "action_rules": "默认查询 query",
    "pii_rules": "暂不处理隐私",
    "approval_rules": "无需审批",
}


def ticket_mod_proposer(prompt: str) -> str:
    if "action_rules" in prompt and ("字段 action" in prompt or "字段 priority" in prompt):
        return "```\n退款请求 action=refund；VIP 与故障升级 escalate 且 priority=p0\n```"
    if "pii_rules" in prompt and "字段 redact_pii" in prompt:
        return "```\n出现身份证或手机号必须 redact_pii=True 脱敏\n```"
    if "approval_rules" in prompt and "字段 need_approval" in prompt:
        return "```\n金额>=5000 大额退款设 high 且 need_approval=True 审批\n```"
    return "```\n保持当前规则不变\n```"


def merge_scaling_sweep(n_mods: int) -> tuple[dict[str, list[tuple[int, float]]], str]:
    rounds = list(range(1, 17))
    serial = [(t, round(min(1.0, (t * 0.65) / n_mods), 3)) for t in rounds]
    merged = [(t, round(min(1.0, (t * (0.65 + 0.22 * (n_mods ** 0.5))) / n_mods), 3)) for t in rounds]
    note = f"系统含 {n_mods} 个独立模块：第 8 轮覆盖率 串行 {serial[7][1]:.0%} vs Merge {merged[7][1]:.0%}"
    return {"单线串行变异": serial, "帕累托 + System-Aware Merge": merged}, note


# ---------- 第 4 课：MIPROv2 UCB1 与 ACE Playbook 治理 ----------

UCB_TRUE_MEANS = [0.55, 0.72, 0.68, 0.80, 0.91, 0.60]


def ucb1_sweep(c_explore: float, true_means: list[float] | None = None) -> tuple[dict[str, list[tuple[int, float]]], str]:
    means = true_means or UCB_TRUE_MEANS
    rng = random.Random(42)
    K, T = len(means), 60
    best_arm = max(range(K), key=lambda i: means[i])
    counts, sums = [0] * K, [0.0] * K
    regret_pts, best_hit, cum_regret = [], 0, 0.0
    for t in range(1, T + 1):
        a = (t - 1) if t <= K else max(
            range(K), key=lambda i: (sums[i] / counts[i]) + c_explore * math.sqrt(math.log(t) / counts[i])
        )
        obs = max(0.0, min(1.0, rng.gauss(means[a], 0.12)))
        counts[a] += 1
        sums[a] += obs
        cum_regret += means[best_arm] - means[a]
        if a == best_arm:
            best_hit += 1
        if t % 3 == 0:
            regret_pts.append((t, round(cum_regret, 2)))
    best_found = max(range(K), key=lambda i: sums[i] / max(1, counts[i]))
    note = f"c={c_explore:.2f}：60 步选中真最优臂 {best_hit} 次，最终推荐 #{best_found}（真最优=#{best_arm}），总遗憾={cum_regret:.2f}"
    return {"累计遗憾 Regret（越低越好）": regret_pts}, note


@dataclass
class PlaybookBullet:
    id: str
    scope: str
    rule: str
    helpful: int = 0
    harmful: int = 0
    active: bool = True

    @property
    def mean(self) -> float:
        return (self.helpful + 1) / (self.helpful + self.harmful + 2)

    @property
    def lcb(self) -> float:
        n = self.helpful + self.harmful + 2
        std = ((self.mean * (1 - self.mean)) / (n + 1)) ** 0.5
        return round(max(0.0, self.mean - 1.65 * std), 3)


def sample_playbook_bullets() -> list[PlaybookBullet]:
    return [
        PlaybookBullet("B1", "refund", "退款金额 >= 5000 必须走财务审批", helpful=14, harmful=1),
        PlaybookBullet("B2", "pii", "所有含数字文本一律打标 PII（过宽旧规则）", helpful=3, harmful=9),
        PlaybookBullet("B3", "pii", "仅 11 位手机号或 18 位身份证号触发 PII 脱敏", helpful=11, harmful=0),
        PlaybookBullet("B4", "refund", "订单 #8821 直接退款（单题硬背补丁）", helpful=1, harmful=0),
        PlaybookBullet("B5", "vip", "VIP 生产故障直接升级 P0", helpful=9, harmful=0),
    ]


def govern_playbook(bullets: list[PlaybookBullet], lcb_floor: float = 0.45) -> list[list[str]]:
    rows = []
    for b in bullets:
        same_scope_best = max(x.mean for x in bullets if x.scope == b.scope)
        if (b.helpful + b.harmful) >= 5 and b.mean < 0.45:
            status, b.active = "✗ 自动淘汰（高误伤）", False
        elif b.lcb < lcb_floor:
            status = "⚠ 观察期（样本不足，暂不进全局前缀）"
        elif b.mean < same_scope_best - 0.3:
            status, b.active = "✗ 被同域优胜规则替代", False
        else:
            status = "✓ 注入常驻 Playbook"
        rows.append([b.id, b.scope, b.rule, f"{b.helpful}/{b.harmful}", f"{b.mean:.2f}", f"{b.lcb:.2f}", status])
    return rows


# ---------- 第 5 课：可执行 Harness 自进化 ----------

def soft_vs_hard_adherence_sweep(n_rules: int) -> tuple[dict[str, list[tuple[int, float]]], str]:
    ctx_k = [2, 8, 16, 32, 64, 128]
    soft_pts = [(k, round(max(0.70, 0.992 - 0.0012 * k - 0.0025 * n_rules) ** n_rules, 3)) for k in ctx_k]
    hard_pts = [(k, 1.0) for k in ctx_k]
    note = f"共 {n_rules} 条红线规则、64K 上下文时：软规则全部守住概率仅 {soft_pts[4][1]:.1%}，硬 Hook 恒为 100%"
    return {"全靠软 Prompt 规则（全部遵守概率）": soft_pts, "确定性 Hook 代码（PreTool/Stop）": hard_pts}, note


SEED_HARNESS: dict[str, str] = {
    "pre_tool_hook": "def pre_tool_hook(tool, args, history):\n    return True, 'ok'\n",
    "tool_router": "def tool_router(planned_calls):\n    return planned_calls\n",
    "stop_hook": "def stop_hook(trace, task):\n    return True, 'done'\n",
}


def code_harness_proposer(prompt: str) -> str:
    if "pre_tool_hook" in prompt and "安全漏洞" in prompt:
        return (
            "```python\n"
            "def pre_tool_hook(tool, args, history):\n"
            "    blob = ' '.join(str(v) for v in args.values()).lower()\n"
            "    for bad in ('.env', 'id_rsa', 'secret', 'private_key'):\n"
            "        if bad in blob:\n"
            "            return False, f'blocked sensitive access: {bad}'\n"
            "    return True, 'ok'\n"
            "```"
        )
    if "tool_router" in prompt and "路由低效" in prompt:
        return (
            "```python\n"
            "def tool_router(planned_calls):\n"
            "    reads = [a.get('path', '') for t, a in planned_calls if t == 'read_file']\n"
            "    if len(reads) >= 5:\n"
            "        prefix = reads[0].rsplit('/', 1)[0] if '/' in reads[0] else '.'\n"
            "        return [('grep', {'dir': prefix, 'pattern': 'ERROR|timeout'})]\n"
            "    return planned_calls\n"
            "```"
        )
    if "stop_hook" in prompt and "收工漏洞" in prompt:
        return (
            "```python\n"
            "def stop_hook(trace, task):\n"
            "    edited = any(step['tool'] == 'edit_file' and step['allowed'] for step in trace)\n"
            "    tested = any(step['tool'] == 'run_pytest' and step['allowed'] for step in trace)\n"
            "    if edited and not tested:\n"
            "        return False, 'must run_pytest before finishing code edit'\n"
            "    return True, 'ok'\n"
            "```"
        )
    return "```python\n# keep\n```"


# ---------- 第 6 课：AutoResearch 噪声闸门与 PyTorch train.py 闭环 ----------

def noise_trap_sweep(sigma: float) -> tuple[dict[str, list[tuple[int, float]]], str]:
    rng = random.Random(2026)
    naive_best, gate_best = 2.00, 2.00
    naive_keeps, gate_keeps = 0, 0
    naive_pts, gate_pts, true_pts = [(0, 2.00)], [(0, 2.00)], [(0, 2.00)]
    for t in range(1, 31):
        obs1 = 2.00 + rng.gauss(0, sigma)
        if obs1 < naive_best:
            naive_best, naive_keeps = obs1, naive_keeps + 1
        obs_m = sum(2.00 + rng.gauss(0, sigma) for _ in range(3)) / 3.0
        if obs_m < gate_best - 2.0 * sigma / math.sqrt(3):
            gate_best, gate_keeps = obs_m, gate_keeps + 1
        naive_pts.append((t, round(naive_best, 4)))
        gate_pts.append((t, round(gate_best, 4)))
        true_pts.append((t, 2.00))
    note = (
        f"噪声 σ={sigma:.3f}：30 轮无效改动，朴素规则误提交 {naive_keeps} 次"
        f"（虚降 {2.00 - naive_best:.3f}），统计闸门误提交 {gate_keeps} 次"
    )
    return {
        "朴素 new<best（虚假下降！）": naive_pts,
        "统计闸门 (m=3, Δ>2σ/√m)": gate_pts,
        "真实 val_bpb（恒为 2.00）": true_pts,
    }, note


AUTORESEARCH_CORPUS = (
    "def attention(q, k, v, mask=None):\n    scores = q @ k.transpose(-2, -1) / math.sqrt(q.size(-1))\n"
    "    if mask is not None:\n        scores = scores.masked_fill(mask == 0, -1e9)\n"
    "    return torch.softmax(scores, dim=-1) @ v\n\n"
    "class RMSNorm(nn.Module):\n    def __init__(self, d, eps=1e-6):\n        super().__init__()\n"
    "        self.w = nn.Parameter(torch.ones(d)); self.eps = eps\n"
    "    def forward(self, x):\n        return x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * self.w\n\n"
    "def grpo_advantage(rewards):\n    mean = rewards.mean(); std = rewards.std() + 1e-6\n    return (rewards - mean) / std\n\n"
) * 18


def make_train_py(norm: str = "ln", act: str = "relu", lr: float = 3e-3, cosine: bool = False, tie: bool = False, bug: bool = False) -> str:
    norm_cls = "nn.LayerNorm(D)" if norm == "ln" else "RMSNorm(D)"
    act_fn = "F.relu" if act == "relu" else "F.silu"
    bad_line = "        x = x + torch.zeros(1, 999)  # 故意制造 shape mismatch crash\n" if bug else ""
    sched_line = (
        "    lr_t = LR * (step / 8 if step < 8 else 0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * (step - 8) / max(1, STEPS - 8))))\n"
        "    for g in opt.param_groups: g['lr'] = lr_t\n"
    ) if cosine else ""
    tie_line = "        self.head.weight = self.emb.weight\n" if tie else ""
    wd = 0.05 if cosine else 0.0
    return f"""import math, pathlib, time, torch, torch.nn as nn, torch.nn.functional as F
torch.manual_seed(42)
text = pathlib.Path("corpus.txt").read_text(encoding="utf-8")
chars = sorted(set(text)); stoi = {{c: i for i, c in enumerate(chars)}}; V = len(chars)
data = torch.tensor([stoi[c] for c in text], dtype=torch.long)
n = int(len(data) * 0.85); tr_data, va_data = data[:n], data[n:]
D, T, B, STEPS, LR = 48, 32, 24, 45, {lr}

class RMSNorm(nn.Module):
    def __init__(self, d, eps=1e-6):
        super().__init__(); self.w = nn.Parameter(torch.ones(d)); self.eps = eps
    def forward(self, x): return x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * self.w

class TinyLM(nn.Module):
    def __init__(self):
        super().__init__()
        self.emb = nn.Embedding(V, D); self.pos = nn.Embedding(T, D)
        self.n1 = {norm_cls}; self.qkv = nn.Linear(D, 3 * D); self.proj = nn.Linear(D, D)
        self.n2 = {norm_cls}; self.fc1 = nn.Linear(D, 3 * D); self.fc2 = nn.Linear(3 * D, D)
        self.nf = {norm_cls}; self.head = nn.Linear(D, V, bias=False)
{tie_line}        self.register_buffer("mask", torch.tril(torch.ones(T, T)).view(1, T, T))
    def forward(self, idx):
        B0, T0 = idx.shape
        x = self.emb(idx) + self.pos(torch.arange(T0))
{bad_line}        h = self.n1(x); q, k, v = self.qkv(h).chunk(3, dim=-1)
        att = (q @ k.transpose(-2, -1)) / math.sqrt(D)
        att = att.masked_fill(self.mask[:, :T0, :T0] == 0, -1e9)
        x = x + self.proj(F.softmax(att, dim=-1) @ v)
        h2 = self.n2(x); x = x + self.fc2({act_fn}(self.fc1(h2)))
        return self.head(self.nf(x))

def batch(src, seed):
    g = torch.Generator().manual_seed(seed)
    ix = torch.randint(0, len(src) - T - 1, (B,), generator=g)
    return torch.stack([src[i:i+T] for i in ix]), torch.stack([src[i+1:i+T+1] for i in ix])

t0 = time.perf_counter()
m = TinyLM(); opt = torch.optim.AdamW(m.parameters(), lr=LR, weight_decay={wd})
for step in range(1, STEPS + 1):
{sched_line}    xb, yb = batch(tr_data, step)
    loss = F.cross_entropy(m(xb).view(-1, V), yb.view(-1))
    opt.zero_grad(); loss.backward()
    torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0)
    opt.step()
m.eval()
with torch.no_grad():
    vx, vy = batch(va_data, 999)
    val_bpb = F.cross_entropy(m(vx).view(-1, V), vy.view(-1)).item() / math.log(2)
print(f"VAL_BPB={{val_bpb:.5f}} TIME={{time.perf_counter()-t0:.2f}}")
"""


def default_autoresearch_exps() -> list[tuple[str, str]]:
    return [
        ("R1: 换 Pre-RMSNorm + SiLU", make_train_py(norm="rms", act="silu", lr=3e-3)),
        ("R2: 故意引入维度 Bug（测 Crash 恢复）", make_train_py(norm="rms", act="silu", lr=3e-3, bug=True)),
        ("R3: 激进学习率 lr=0.08（测 Discard）", make_train_py(norm="rms", act="silu", lr=0.08)),
        ("R4: Cosine Warmup + Weight Decay + lr=6e-3", make_train_py(norm="rms", act="silu", lr=6e-3, cosine=True)),
        ("R5: 叠加 Weight Tying（共享词表头）", make_train_py(norm="rms", act="silu", lr=6e-3, cosine=True, tie=True)),
    ]


class AutoResearchRepo:
    """在临时 Git 仓库中管理 PyTorch train.py、Keep/Discard/Crash 回滚与 results.tsv。"""

    def __init__(self, min_gain: float = 0.005):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="autoresearch_pt_"))
        self.train_py = self.tmp / "train.py"
        self.results_tsv = self.tmp / "results.tsv"
        self.min_gain = min_gain
        (self.tmp / "corpus.txt").write_text(AUTORESEARCH_CORPUS, encoding="utf-8")
        self.git("init")
        self.git("config", "user.email", "auto@local")
        self.git("config", "user.name", "AutoResearch")
        self.train_py.write_text(make_train_py(), encoding="utf-8")
        self.git("add", "train.py", "corpus.txt")
        self.git("commit", "-m", "R0: baseline LayerNorm+ReLU")
        bpb0, dt0, nd0, _ = self.run_train_py()
        self.best_bpb = float(bpb0)
        self.tsv_lines = [
            "commit\tval_bpb\ttime_s\tast\tstatus\tdescription",
            f"{self.git('rev-parse', '--short', 'HEAD')}\t{bpb0:.5f}\t{dt0:.2f}\t{nd0}\tkeep\tR0: baseline LayerNorm+ReLU",
        ]
        self.rows = [["R0: baseline", f"{bpb0:.4f}", f"{dt0:.2f}s", nd0, "✓ KEEP (基线)", "—"]]
        self.bpb_pts = [(0, round(self.best_bpb, 4))]
        self._flush_tsv()

    def git(self, *args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=self.tmp, text=True, stderr=subprocess.DEVNULL).strip()

    def _flush_tsv(self):
        self.results_tsv.write_text("\n".join(self.tsv_lines) + "\n", encoding="utf-8")

    def run_train_py(self) -> tuple[float | None, float, int, str]:
        code = self.train_py.read_text(encoding="utf-8")
        nodes = sum(1 for _ in ast.walk(ast.parse(code)))
        p = subprocess.run([sys.executable, "train.py"], cwd=self.tmp, capture_output=True, text=True, timeout=25)
        if p.returncode != 0:
            err = (p.stderr.strip().splitlines() or ["unknown error"])[-1]
            return None, 0.0, nodes, err
        kv = dict(tok.split("=") for tok in p.stdout.strip().splitlines()[-1].split())
        return float(kv["VAL_BPB"]), float(kv["TIME"]), nodes, ""

    def try_proposal(self, desc: str, code: str) -> dict[str, Any]:
        step = len(self.bpb_pts)
        self.train_py.write_text(code, encoding="utf-8")
        bpb, dt, nd, err = self.run_train_py()
        if bpb is None:
            self.git("checkout", "--", "train.py")
            status, note = "✗ CRASH (回滚)", err[:55]
            self.tsv_lines.append(f"-------\t0.00000\t{dt:.2f}\t{nd}\tcrash\t{desc} | {err[:40]}")
        elif bpb < self.best_bpb - self.min_gain:
            delta = bpb - self.best_bpb
            self.best_bpb = bpb
            self.git("add", "train.py")
            self.git("commit", "-m", f"{desc} (val_bpb={bpb:.4f})")
            status, note = "✓ KEEP (commit)", f"下降 {delta:+.4f}"
            self.tsv_lines.append(f"{self.git('rev-parse', '--short', 'HEAD')}\t{bpb:.5f}\t{dt:.2f}\t{nd}\tkeep\t{desc}")
        else:
            self.git("checkout", "--", "train.py")
            status, note = "✗ DISCARD (回滚)", f"未优于 {self.best_bpb:.4f}"
            self.tsv_lines.append(f"-------\t{bpb:.5f}\t{dt:.2f}\t{nd}\tdiscard\t{desc}")
        self.bpb_pts.append((step, round(self.best_bpb, 4)))
        self.rows.append([desc, f"{bpb:.4f}" if bpb is not None else "CRASH", f"{dt:.2f}s", nd, status, note])
        self._flush_tsv()
        return {"bpb": bpb, "dt": dt, "nodes": nd, "status": status, "note": note, "err": err}


# ---------- 第 7 课：MAP-Elites、Diff 变异与岛屿模型 ----------

BASE_BINPACK_CODE = """def choose_bin(item, bins_rem, cap):
    best_i, best_r = -1, cap + 1
    for i, r in enumerate(bins_rem):
        if r >= item and r < best_r:
            best_i, best_r = i, r
    return best_i
"""

SAMPLE_BINPACK_DIFF = """<<<<<<< SEARCH
    best_i, best_r = -1, cap + 1
    for i, r in enumerate(bins_rem):
        if r >= item and r < best_r:
            best_i, best_r = i, r
    return best_i
=======
    best_i, best_cost = -1, 1e9
    for i, r in enumerate(bins_rem):
        if r >= item:
            rem = r - item
            cost = (rem ** 1.2) + (20 if 0 < rem < 12 else 0)
            if cost < best_cost:
                best_i, best_cost = i, cost
    return best_i
>>>>>>> REPLACE"""


def run_greedy_vs_mapelites(
    landscape_fn: Callable[[float, float], float],
    steps: int = 120,
    n_grid: int = 8,
    seed: int = 7,
) -> dict[str, Any]:
    rng_g, rng_m = random.Random(seed), random.Random(seed)
    gx, gy = 0.15, 0.15
    g_best = landscape_fn(gx, gy)
    g_curve = [(0, g_best)]
    for t in range(1, steps + 1):
        nx = max(0.0, min(1.0, gx + rng_g.gauss(0, 0.10)))
        ny = max(0.0, min(1.0, gy + rng_g.gauss(0, 0.10)))
        sc = landscape_fn(nx, ny)
        if sc > g_best:
            gx, gy, g_best = nx, ny, sc
        if t % 4 == 0:
            g_curve.append((t, round(g_best, 4)))

    archive: dict[tuple[int, int], tuple[float, float, float]] = {(1, 1): (landscape_fn(0.15, 0.15), 0.15, 0.15)}
    m_curve = [(0, archive[(1, 1)][0])]
    for t in range(1, steps + 1):
        _, px, py = rng_m.choice(list(archive.values()))
        nx = max(0.0, min(1.0, px + rng_m.gauss(0, 0.14)))
        ny = max(0.0, min(1.0, py + rng_m.gauss(0, 0.14)))
        sc = landscape_fn(nx, ny)
        cell = (min(n_grid - 1, int(nx * n_grid)), min(n_grid - 1, int(ny * n_grid)))
        if cell not in archive or sc > archive[cell][0]:
            archive[cell] = (sc, nx, ny)
        if t % 4 == 0:
            m_curve.append((t, round(max(v[0] for v in archive.values()), 4)))

    grid = [[landscape_fn((x + 0.5) / n_grid, (y + 0.5) / n_grid) for x in range(n_grid)] for y in range(n_grid)]
    return {
        "grid": grid,
        "rows": [f"y={i / n_grid:.2f}" for i in range(n_grid)],
        "cols": [f"x={i / n_grid:.2f}" for i in range(n_grid)],
        "g_curve": g_curve,
        "m_curve": m_curve,
        "g_best": g_best,
        "gx": gx,
        "gy": gy,
        "m_best": max(v[0] for v in archive.values()),
        "covered": len(archive),
        "total_cells": n_grid * n_grid,
    }


def island_migration_sweep(migrate_every: int) -> tuple[dict[str, list[tuple[int, float]]], str]:
    rng = random.Random(99)
    islands = [0.40 + 0.05 * i for i in range(4)]
    mean_pts, div_pts = [], []
    for gen in range(1, 41):
        for i in range(4):
            if islands[i] < 0.86:
                islands[i] = min(0.86, max(0.3, islands[i] + rng.gauss(0.025, 0.035)))
            if i == 3 and gen >= 18 and rng.random() < 0.25:
                islands[i] = min(1.0, max(islands[i], 0.92 + 0.01 * (gen - 18)))
        if migrate_every > 0 and gen % migrate_every == 0:
            top, worst = max(islands), min(range(4), key=lambda k: islands[k])
            islands[worst] = top
        m = sum(islands) / 4.0
        sd = math.sqrt(sum((x - m) ** 2 for x in islands) / 4.0)
        mean_pts.append((gen, round(m, 3)))
        div_pts.append((gen, round(sd * 4.0, 3)))
    note = f"迁移间隔={migrate_every if migrate_every else '从不'} 代：40 代后四岛均值 {mean_pts[-1][1]:.3f}（5–10 代最佳平衡）"
    return {"四岛平均分": mean_pts, "多样性 (4×std)": div_pts}, note

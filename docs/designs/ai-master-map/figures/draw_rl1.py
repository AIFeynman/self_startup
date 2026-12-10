"""RL1：RL 基础与策略优化（RL.1–RL.3）。
贯穿例子：一道 GSM8K 题采 n = 6 条回答，只有第 1 条答对（奖励 1,0,0,0,0,0），长度 9/14/6/11/16/8 token（长度为示意）。
数字来源 map.json：1/6 对时少数派优势 2.04 → 0.83、ε 0.2 / 0.28、AIME24 50 / 60.4、M1 相对 DAPO 约 2×、TIS C 2~5、健康阈值 1.5 / 5、
步差 ≥ 2 切掉 > 40% token、熵 0.53 → 0.06、β_KL 0.001~0.01 / 0.05。玩具比率、V 值、熵值为示意，图上标出。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402
from mapgraph import graph_panel  # noqa: E402

GRAY = "#8A94A6"


def acell(x, y, v, w=56, h=24, vmax=2.1, fmt="{:+.2f}"):
    a = max(0.08, min(1.0, abs(v) / vmax))
    if abs(v) < 1e-9:
        f.rect(x, y, w, h, "#FFFFFF", GRAY, 0.8, 3)
        f.text(x + w / 2, y + h / 2 + 4, "0", 10.5, "middle", "bold", GRAY)
        return
    col = (62, 154, 92) if v > 0 else (217, 45, 32)
    f.rect(x, y, w, h, f"rgba{(*col, round(a * 0.55, 2))}", f"rgb{col}", 1, 3)
    f.text(x + w / 2, y + h / 2 + 4, fmt.format(v), 10.5, "middle", "bold", f"rgb{col}")


f, y = start("RL1", "贯穿例子：一道 GSM8K 题采 n = 6 条回答，只有第 1 条答对，长度 9 / 14 / 6 / 11 / 16 / 8 token")
y = graph_panel(
    f, y, "RL1", "① 图谱：策略梯度 → 减基线 → 限步长三条主线；LLM 上 Critic 被组基线取代，裁剪被截断 / 软门控取代",
    lanes=[("RL 基础", 0, 1), ("LLM 范式 · 优势怎么算", 1, 2), ("比率怎么裁（目标函数）", 2, 3), ("分布健康与诊断", 3, 4),
           ("off-policy 修正", 4, 5)],
    pos={"RL.1.1": (0, 0), "RL.1.2": (0, 1), "RL.1.3": (0, 2), "RL.2.5": (0, 3),
         "RL.2.1": (1, 0), "RL.2.2": (1, 1), "RL.2.3": (1, 2), "RL.3.1": (1, 3),
         "RL.1.4": (2, 0), "RL.2.4": (2, 1), "RL.2.7": (2, 2), "RL.2.6": (2, 3), "RL.2.8": (2, 4),
         "RL.3.2": (3, 0), "RL.3.3": (3, 1), "RL.3.4": (3, 2), "RL.3.8": (3, 3),
         "RL.3.5": (4, 0), "RL.3.6": (4, 1), "RL.3.7": (4, 2)},
    edges=[("RL.1.1", "RL.1.2", "回报 → 梯度估计", "use"), ("RL.1.2", "RL.1.3", "V(s) 当基线", "evo"),
           ("RL.1.3", "RL.2.5", "修好 Critic 用回", "evo"), ("RL.1.1", "RL.2.1", "token 级 MDP", "use"),
           ("RL.2.1", "RL.2.2", "去掉 Critic", "evo"), ("RL.2.2", "RL.2.3", "除 std 有偏", "cause"),
           ("RL.3.1", "RL.2.3", "放大少数派", "cause"), ("RL.2.1", "RL.1.4", "PPO-clip 当优化器", "use"),
           ("RL.1.4", "RL.2.4", "Clip-Higher", "evo"), ("RL.2.4", "RL.2.7", "截断不清零", "evo"),
           ("RL.2.7", "RL.2.6", "越界的另一种处理", "pair"), ("RL.2.6", "RL.2.8", "硬裁 → 软门控", "evo"),
           ("RL.2.4", "RL.3.4", "治熵坍缩", "solve"), ("RL.3.3", "RL.3.4", "分布健康", "pair"),
           ("RL.3.4", "RL.3.8", "诊断第一层", "use"), ("RL.3.2", "RL.2.4", "动态采样", "evo"),
           ("RL.3.5", "RL.3.6", "训推差也是 off-policy", "cause"), ("RL.3.7", "RL.3.6", "TIS 同治陈旧", "use")],
    cols=5, rows=5, card_w=178, row_gap=62, ids="RL.1–RL.3 · 20 个知识点")


def improve(yy, rows, x0=60, nw=186):
    for k, (nm, what, eff, col_) in enumerate(rows):
        by_ = yy + k * 28
        f.rect(x0, by_, nw, 21, col_, "none", 0, 10, op=0.14)
        f.text(x0 + 10, by_ + 15, nm, 10.5, "start", "bold", col_, halo=False)
        f.text(x0 + nw + 12, by_ + 15, what, 10.5, "start", "normal", INK)
        f.text(1140, by_ + 15, "→ " + eff, 10.5, "end", "bold", GREEN)
    return yy + len(rows) * 28

# ================= ② 怎么做：组采样 → 优势 → token 梯度 =================
H2 = 660
y0 = y
y = f.section(y0, H2, "② 怎么做：同题采 6 条，只在 EOS 给分；减组内基线得优势，整条回答的每个 token 共用它",
              "RL.1.1 · RL.1.2 · RL.2.2 · RL.2.3 · RL.3.1")
R = [1, 0, 0, 0, 0, 0]
L = [9, 14, 6, 11, 16, 8]
n = len(R)
mean = sum(R) / n
std_s = math.sqrt(sum((r - mean) ** 2 for r in R) / (n - 1))
A_grpo = [(r - mean) / std_s for r in R]
A_dr = [r - mean for r in R]
A_rloo = [r - (sum(R) - r) / (n - 1) for r in R]
A_remax = [r - 0 for r in R]
f.text(60, y + 6, "token 级 MDP：状态 = 题 + 已生成前缀，动作 = 下一个 token，转移确定，γ = 1", 12, "start", "bold")
RY = y + 46
f.rect(60, RY + 40, 56, 100, *KIND["emb"], 1.4, 6)
f.text(88, RY + 86, "题 x", 13, "middle", "bold")
f.text(88, RY + 104, "π_{θ} 采 6 条", 10, "middle", color=MUTED)
CW = 14
RX0 = 150
EOSX = RX0 + 16 * CW + 60
for i in range(n):
    ry = RY + i * 30
    f.arrow(118, RY + 90, RX0 - 4, ry + 11, "#9AA3B2", 0.9)
    for t in range(L[i]):
        f.rect(RX0 + t * CW, ry, CW - 2, 22, "#FFFFFF" if t < L[i] - 1 else "#E5E7EB", GRAY, 0.7, 2)
    f.line(RX0 + L[i] * CW, ry + 11, EOSX - 2, ry + 11, "#C3C9D3", 0.8, dash=True)
    ok = R[i] == 1
    f.rect(EOSX, ry, 26, 22, "#DFF3E4" if ok else "#FDE2E1", GREEN if ok else RED, 1.4, 3)
    f.text(EOSX + 13, ry + 16, str(R[i]), 12, "middle", "bold", GREEN if ok else RED)
    f.text(RX0 + L[i] * CW + 4, ry + 15, f"o_{{{i + 1}}} · {L[i]}", 9.5, "start", color=MUTED)
f.text(RX0, RY - 8, "每格 = 1 个 token（动作），中间奖励全是 0", 10.5, "start", color=MUTED)
f.text(EOSX + 13, RY - 8, "r", 12, "middle", "bold")
SX = EOSX + 44
f.text(SX, RY + 70, f"均值 {mean:.2f}", 11.5, "start", "bold")
f.text(SX, RY + 90, f"std {std_s:.2f}", 11.5, "start", "bold")
f.arrow(SX, RY + 100, SX + 60, RY + 100, INK, 1.2)
heads = [("GRPO", "÷std", A_grpo), ("Dr.GRPO", "不除 std", A_dr), ("RLOO", "留一均值", A_rloo), ("ReMax", "贪心=0 分", A_remax)]
AX = SX + 78
for c, (nm, sub, A) in enumerate(heads):
    xx = AX + c * 70
    f.text(xx + 28, RY - 22, nm, 11.5, "middle", "bold")
    f.text(xx + 28, RY - 8, sub, 9.5, "middle", color=MUTED)
    for i in range(n):
        acell(xx, RY + i * 30 - 1, A[i])
NX = AX + 4 * 70 + 16
f.text(NX, RY - 8, "为什么这样算", 12, "start", "bold")
f.text(NX, RY + 14, "基线 b 不依赖动作 → 期望不变、只降方差", 10.5, "start", color=MUTED)
f.text(NX, RY + 38, "少数派 |A|：÷std 2.04 vs 不除 0.83", 11, "start", "bold", RED)
f.text(NX, RY + 56, "难题 / 易题的少数派被放大 2.4×（难度偏差）", 10.5, "start", color=MUTED)
f.text(NX, RY + 88, "全对组：std = 0，A 全 0 → 无梯度", 11, "start", "bold")
for i in range(6):
    f.rect(NX + i * 22, RY + 98, 18, 18, "#DFF3E4", GREEN, 1, 3)
    f.text(NX + i * 22 + 9, RY + 111, "1", 10, "middle", "bold", GREEN)
f.text(NX + 140, RY + 111, "→ A = 0 × 6", 10.5, "start", "bold", GRAY)
f.text(NX, RY + 146, "P(退化) = p^{n} + (1−p)^{n}，n ≥ 4 才分得开", 10.5, "start", color=MUTED)

# 下半：广播到 token + 聚合
BY = RY + 196
f.line(48, BY - 14, 1152, BY - 14, "#D5DAE1", 1, dash=True)
f.text(60, BY + 4, "∇J ≈ Σ_{t} A_{i} · ∇log π_{θ}(a_{t}|s_{t})：一条回答一个 A，广播到它的每个 token", 12, "start", "bold")
for k, (i, lab) in enumerate([(0, "o_{1} 对"), (4, "o_{5} 错")]):
    yy = BY + 26 + k * 42
    f.text(100, yy + 16, lab, 11.5, "end", "bold", GREEN if R[i] else RED)
    col = GREEN if R[i] else RED
    for t in range(L[i]):
        x = 110 + t * 22
        f.rect(x, yy, 20, 22, "#DFF3E4" if R[i] else "#FDE2E1", col, 0.8, 2)
        if R[i]:
            f.arrow(x + 10, yy + 18, x + 10, yy + 5, col, 1.1)
        else:
            f.arrow(x + 10, yy + 4, x + 10, yy + 17, col, 1.1)
    f.text(110 + L[i] * 22 + 8, yy + 16, f"每 token × {A_grpo[i]:+.2f}", 11, "start", "bold", col)
f.text(110, BY + 128, "↑ 提高该 token 概率  ↓ 压低", 10.5, "start", color=MUTED)
# 聚合
GX = 640
f.text(GX, BY + 30, "损失怎么平均：每个 token 的权重", 12, "start", "bold")
tot = sum(L)
seqw = [1 / (n * l) for l in L]
tokw = 1 / tot
bw, gap = 20, 54
for i in range(n):
    bx = GX + 20 + i * gap
    h1, h2 = 90 * seqw[i] / 0.03, 90 * tokw / 0.03
    f.rect(bx, BY + 136 - h1, bw, h1, "#9AA3B2", "none", 0, 2)
    f.rect(bx + bw + 2, BY + 136 - h2, bw, h2, ORANGE, "none", 0, 2)
    f.text(bx + bw, BY + 150, f"L={L[i]}", 9.5, "middle", color=GREEN if R[i] else MUTED)
    if i == 4:
        f.text(bx + 10, BY + 132 - h1, f"{seqw[i]:.4f}", 9, "middle", "bold", RED)
f.text(GX + 20 + 4 * gap + bw, BY + 166, "最长的错回答", 9.5, "middle", "bold", RED)
LX2 = GX + 20 + 6 * gap + 6
f.rect(LX2, BY + 52, 12, 12, "#9AA3B2")
f.text(LX2 + 16, BY + 62, "按条平均（原 GRPO）", 10.5)
f.rect(LX2, BY + 74, 12, 12, ORANGE)
f.text(LX2 + 16, BY + 84, f"按 token 平均 1/{tot} = {tokw:.4f}", 10.5)
f.text(LX2, BY + 110, f"错的长回答单 token 罚重 {tokw / seqw[4]:.1f}×", 11, "start", "bold", RED)
f.text(LX2, BY + 128, "Dr.GRPO：除固定 L_{max}", 10.5, "start", color=MUTED)
EY2 = BY + 190
f.line(48, EY2 - 14, 1152, EY2 - 14, "#D5DAE1", 1, dash=True)
f.text(60, EY2 + 4, "之后的改进：每一步都在改“基线 / 归一化”的一个毛病", 12, "start", "bold")
improve(EY2 + 18, [
    ("ReMax 2023", "PPO 的 Critic 占显存、难训 → 同题贪心解码的奖励当基线", "去掉 Critic，显存省约一半", PURPLE),
    ("GRPO 2024", "要无 Critic 且尺度稳定的基线 → 组均值减基线、组 std 归一", "DeepSeekMath / R1 默认", BLUE),
    ("RLOO 2024", "GRPO 基线含自身、略有偏 → 留一均值", "严格无偏", GREEN),
    ("REINFORCE++ 2025", "小组统计噪声大、n=1 不能分组 → 全局 batch 白化 + token 级 KL", "支持 n = 1", ORANGE),
    ("Dr.GRPO / token-mean 2025", "除 std 放大少数派 2.4×、长错回答罚得轻 → 去 std、按 token 平均", "回答长度不再无谓增长", RED)])
y = y0 + H2 + 20

# ================= ③ PPO 四模型 vs GRPO，GAE =================
H3 = 420
y0 = y
y = f.section(y0, H3, "③ PPO 多训一个 Critic 给每个 token 估 V，GAE 的 λ 决定优势往前传多远；GRPO 用 6 条组均值换掉它",
              "RL.2.1 · RL.1.3 · RL.2.5 · RL.1.1")
# 四模型回路
MX, MY = 60, y + 20


def model(x, yy, name, sub, train, w=120):
    kind = "idx" if train else "gray"
    f.box(x, yy, w, 46, kind, 8)
    f.text(x + w / 2, yy + 20, name, 13, "middle", "bold")
    f.text(x + w / 2, yy + 37, sub, 9.5, "middle", color=GREEN if train else RED)


model(MX, MY, "Actor π_{θ}", "训练 ✓", True)
model(MX, MY + 150, "Critic V_{φ}", "训练 ✓（PPO 才有）", True)
model(MX + 290, MY, "Reference π_{ref}", "冻结 ✗", False, 130)
model(MX + 290, MY + 150, "Reward Model", "冻结 ✗ / RLVR 换成规则", False, 130)
f.arrow(MX + 120, MY + 23, MX + 288, MY + 23, INK, 1.2, "采样回答 y")
f.path(f"M{MX + 250} {MY + 23} V {MY + 173}", INK, 1.2)
f.arrow(MX + 250, MY + 173, MX + 288, MY + 173, INK, 1.2)
f.rect(MX + 300, MY + 80, 110, 30, "#FFF4C2", "#C9A227", 1, 6)
f.text(MX + 355, MY + 100, "r − β·KL", 12, "middle", "bold")
f.arrow(MX + 355, MY + 48, MX + 355, MY + 78, PURPLE, 1.2)
f.text(MX + 362, MY + 68, "KL", 10.5, "start", "bold", PURPLE)
f.arrow(MX + 355, MY + 148, MX + 355, MY + 112, DARK, 1.2)
f.text(MX + 362, MY + 136, "r(x,y)", 10.5, "start", "bold", DARK)
f.arrow(MX + 298, MY + 100, MX + 122, MY + 158, INK, 1.1)
f.text(MX + 170, MY + 124, "逐 token 奖励", 10, "middle", color=MUTED)
f.arrow(MX + 60, MY + 148, MX + 60, MY + 48, GREEN, 1.4)
f.text(MX + 66, MY + 104, "GAE → A_{t}", 11, "start", "bold", GREEN)
f.text(MX, MY + 222, "InstructGPT 范式：4 个模型同驻显存；β = 0.001 时 KL 涨到 ≈ 0.2", 10.5, "start", color=MUTED)
f.text(MX, MY + 244, "verl 435 步：准确率 1% → 46%（前 30 步，大头是学会 #### 格式）", 10.5, "start", color=MUTED)
# GRPO 替代
f.rect(MX, MY + 270, 450, 60, "#FDE2E1", RED, 1, 8, op=0.4)
f.text(MX + 12, MY + 292, "GRPO：划掉 Critic", 12, "start", "bold", RED)
f.line(MX + 2, MY + 152, MX + 118, MY + 194, RED, 1.6)
f.line(MX + 2, MY + 194, MX + 118, MY + 152, RED, 1.6)
f.text(MX + 12, MY + 314, "代价从「Critic 显存 / 算力近翻倍」换成「每题 n ≥ 4 条 rollout」", 10.5, "start")

# GAE 玩具
GX = 600
f.line(GX - 20, y + 4, GX - 20, y + H3 - 76, "#D5DAE1", 1, dash=True)
V = [0.4, 0.5, 0.5, 0.6, 0.7, 0.6]
rr = [0, 0, 0, 0, 0, 1]
T = len(V)
delta = [rr[t] + (V[t + 1] if t + 1 < T else 0) - V[t] for t in range(T)]


def gae(lam):
    out, acc = [0] * T, 0
    for t in reversed(range(T)):
        acc = delta[t] + lam * acc
        out[t] = acc
    return out


f.text(GX, y + 8, "GAE 玩具：一条 6 token 回答，r 只在最后（V 为示意）", 12, "start", "bold")
CX = GX + 110
rows = [("V(s_{t})", V, "gray"), ("δ_{t}", delta, None)]
for k, (nm, vals, kind) in enumerate(rows):
    yy = y + 26 + k * 32
    f.text(CX - 10, yy + 17, nm, 11.5, "end", "bold")
    for t, v in enumerate(vals):
        if kind:
            f.rect(CX + t * 60, yy, 56, 24, *KIND["gray"], 1, 3)
            f.text(CX + t * 60 + 28, yy + 16, f"{v:.1f}", 10.5, "middle", "bold")
        else:
            acell(CX + t * 60, yy, v, vmax=0.6, fmt="{:+.1f}")
f.text(CX + 5 * 60 + 66, y + 58, "r = 1", 11, "start", "bold", GREEN)
f.text(CX, y + 100, "δ_{t} = r_{t} + V(s_{t+1}) − V(s_{t})；Â_{t} = Σ (γλ)^{l} δ_{t+l}", 11, "start", color=MUTED)
for k, lam in enumerate([1.0, 0.95, 0.0]):
    yy = y + 114 + k * 32
    A = gae(lam)
    f.text(CX - 10, yy + 17, f"λ = {lam:g}", 11.5, "end", "bold", BLUE)
    for t, v in enumerate(A):
        acell(CX + t * 60, yy, v, vmax=0.6, fmt="{:+.2f}")
f.text(CX + 6 * 60 + 2, y + 131, "= MC 回报 − V", 10, "start", color=MUTED)
f.text(CX + 6 * 60 + 2, y + 195, "单步 TD", 10, "start", color=MUTED)
f.text(GX, y + 230, "λ = 1 无偏但方差大，λ = 0 方差小但偏；λ 越小信号越挤到末尾", 11, "start", "bold", BLUE)
f.text(GX, y + 260, "长 CoT 里 V 不准 → PPO 失效；VC-PPO / VAPO 修 Critic 再用回来：", 11, "start", "bold")
f.chain(GX, y + 272, ["价值预训练", "critic λ = 1", "actor λ = 1 − 1/(αl)"], GREEN, 22, 10.5)
f.text(GX, y + 324, "Qwen2.5-32B AIME24：DAPO 50 → VAPO 60.4（多训一个价值模型）", 11, "start", "bold", GREEN)
y = y0 + H3 + 20

# ================= ④ 对比：裁剪家族 =================
H4 = 760
y0 = y
y = f.section(y0, H4, "④ 同一条回答里的越界 token：PPO / DAPO 把梯度清零，CISPO 只截断，GSPO 整条进出，SAPO 平滑衰减",
              "RL.1.4 · RL.2.4 · RL.2.6 · RL.2.7 · RL.2.8")
PX, PY, PW, PH = 90, y + 30, 380, 220
lo, hi = 0.6, 2.0
f.text(60, y + 10, "梯度保留比例 = 实际权重 w / 未裁剪权重 r，r = π_{θ}/π_{old}", 12, "start", "bold")
f.line(PX, PY + PH, PX + PW, PY + PH, INK, 1)
f.line(PX, PY, PX, PY + PH, INK, 1)
wmax = 1.1


def X(r):
    return PX + PW * (r - lo) / (hi - lo)


def Yw(w):
    return PY + PH - PH * w / wmax


for r in [0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0]:
    f.line(X(r), PY + PH, X(r), PY + PH + 4, INK, 1)
    f.text(X(r), PY + PH + 16, f"{r:g}", 9.5, "middle", color=MUTED)
for w in [0, 0.5, 1.0]:
    f.text(PX - 6, Yw(w) + 4, f"{w:g}", 9.5, "end", color=MUTED)
f.text(PX + PW / 2, PY + PH + 32, "概率比 r", 10.5, "middle", color=MUTED)
f.text(PX - 30, PY + PH / 2, "保留比例 w/r", 10.5, "middle", color=MUTED, rotate=-90)


def sig(z):
    return 1 / (1 + math.exp(-z))


def w_sapo(r, tau=1.0):
    s = sig(tau * (r - 1))
    return r * 4 * s * (1 - s)


def gate(r, tau):
    s_ = sig(tau * (r - 1))
    return 4 * s_ * (1 - s_)


def poly(fn, col, sw=2.0, dash=False):
    pts = [(lo + (hi - lo) * i / 200) for i in range(201)]
    d = "M" + " L".join(f"{X(r):.1f} {Yw(fn(r)):.1f}" for r in pts)
    f.path(d, col, sw, dash=dash)


f.path(f"M{X(lo):.1f} {Yw(1):.1f} L{X(1.2):.1f} {Yw(1):.1f} L{X(1.2):.1f} {Yw(0):.1f} L{X(hi):.1f} {Yw(0):.1f}", GRAY, 2.2)
f.path(f"M{X(1.2):.1f} {Yw(1):.1f} L{X(1.28):.1f} {Yw(1):.1f} L{X(1.28):.1f} {Yw(0):.1f}", ORANGE, 2.2, dash=True)
poly(lambda r: min(r, 1.28) / r, GREEN, 2.4)
poly(lambda r: gate(r, 1.0), PURPLE, 1.8, dash=True)
poly(lambda r: gate(r, 3.0), "#B9A6E6", 1.6, dash=True)
f.text(X(1.2) - 4, Yw(0) - 8, "PPO A>0：1+0.2 后清零", 10, "end", "bold", GRAY)
f.text(X(1.28) + 4, Yw(0) - 8, "DAPO：1+0.28 后清零", 10, "start", "bold", ORANGE)
f.text(X(1.72), Yw(1.28 / 1.72) + 26, "CISPO：c/r 平滑变小，不清零", 10.5, "middle", "bold", GREEN)
f.text(X(1.8), Yw(gate(1.8, 1.0)) - 8, "SAPO τ_{+} = 1", 10.5, "middle", "bold", PURPLE)
f.text(X(1.62), Yw(gate(1.62, 3.0)) + 4, "SAPO τ_{−} = 3（A<0）", 10.5, "start", "bold", PURPLE)
f.text(60, PY + PH + 56, "清零区（r > 1+ε）= 低概率分叉 token 刚被学到、正在上涨的地方", 10.5, "start", "bold", RED)
f.text(60, PY + PH + 76, "A < 0 一侧：SAPO τ_{−} ≈ 2~4 衰减更快；dual-clip 用 c = 3 封顶", 10.5, "start", color=MUTED)

# 右：同一条回答 6 个 token
TX = 560
toks = ["所以", "x", "wait", "=", "18", "EOS"]
ratios = [1.02, 0.97, 1.45, 1.10, 1.25, 0.99]
s_geo = math.exp(sum(math.log(r) for r in ratios) / len(ratios))
f.text(TX, y + 10, "同一条答对的回答（A = +1），6 个 token 的 r（示意）", 12, "start", "bold")
TC = 62
TX0 = TX + 110
for t, (tk, r) in enumerate(zip(toks, ratios)):
    f.text(TX0 + t * TC + 28, y + 36, tk, 11.5, "middle", "bold", RED if tk == "wait" else INK)
    f.text(TX0 + t * TC + 28, y + 52, f"r={r:g}", 10, "middle", color=RED if r > 1.2 else MUTED)
meth = [("PPO ε=0.2", lambda r: r if r <= 1.2 else 0.0, GRAY),
        ("DAPO 0.28", lambda r: r if r <= 1.28 else 0.0, ORANGE),
        ("CISPO c=1.28", lambda r: min(r, 1.28), GREEN),
        ("GSPO 整条", lambda r: s_geo, BLUE),
        ("SAPO τ=1", w_sapo, PURPLE)]
for k, (nm, fn, col) in enumerate(meth):
    yy = y + 64 + k * 34
    f.text(TX0 - 8, yy + 17, nm, 11, "end", "bold", col)
    kept = 0
    for t, r in enumerate(ratios):
        w = fn(r)
        x = TX0 + t * TC
        if w == 0:
            f.rect(x, yy, 56, 24, "#FDE2E1", RED, 1.2, 3)
            f.text(x + 28, yy + 16, "0 ✗", 10.5, "middle", "bold", RED)
        else:
            kept += 1
            f.rect(x, yy, 56, 24, "#FFFFFF", col, 1.2, 3)
            f.text(x + 28, yy + 16, f"{w:.2f}", 10.5, "middle", "bold", col)
    f.text(TX0 + 6 * TC + 4, yy + 17, f"{kept}/6", 12, "start", "bold", RED if kept < 6 else GREEN)
f.text(TX0, y + 248, f"GSPO：几何平均 s = {s_geo:.3f}，整条一个比率，单 token 抖动被摊平（MoE 路由抖动免疫）", 10.5, "start", color=BLUE)
f.text(TX0, y + 266, "代价：Dense 长链里少数关键 token 偏 10× 时信号也被摊平", 10.5, "start", color=MUTED)
f.text(TX0, y + 284, "CISPO：权重 sg(min(r, c)) 不求导，只缩放 ∇log π", 10.5, "start", color=GREEN)
# 结果
QY = y + 372
f.line(48, QY - 14, 1152, QY - 14, "#D5DAE1", 1, dash=True)
f.text(60, QY + 4, "DAPO 四件套", 12, "start", "bold", ORANGE)
f.chain(160, QY - 13, ["Clip-Higher 0.2 / 0.28", "动态采样：丢 std = 0 组", "token-mean", "超长软惩罚", "去 KL"], ORANGE, 20, 10.5)
res = [("GRPO（R1-Zero-Qwen-32B）", 47, GRAY, "47（未核）"), ("DAPO（一半步数）", 50, ORANGE, "50"), ("VAPO（+价值模型）", 60.4, GREEN, "60.4")]
f.text(60, QY + 44, "Qwen2.5-32B AIME24", 11.5, "start", "bold")
for k, (nm, v, col, lab) in enumerate(res):
    yy = QY + 54 + k * 22
    f.text(330, yy + 13, nm, 10.5, "end")
    f.rect(338, yy, v * 4, 16, col, "none", 0, 3)
    f.text(344 + v * 4, yy + 13, lab, 10.5, "start", "bold", col)
f.text(660, QY + 44, "选型（2026 全景）", 11.5, "start", "bold")
f.text(660, QY + 66, "Dense 推理 RLVR → SAPO / DAPO", 10.5, "start")
f.text(660, QY + 86, "MoE → GSPO / SAPO，别用纯 token 硬裁剪", 10.5, "start")
f.text(660, QY + 106, "异步 / 高 off-policy → CISPO 或 SAPO + TIS", 10.5, "start")
f.verdict(940, QY + 66, True, "M1：CISPO 比 DAPO 快 ≈ 2×", 11)
f.verdict(940, QY + 88, True, "M4：28 个赛道都用 CISPO", 11)
EY4 = QY + 136
f.line(48, EY4 - 14, 1152, EY4 - 14, "#D5DAE1", 1, dash=True)
f.text(60, EY4 + 4, "之后的改进：每一行对着前者的一个弱点（同左图的曲线）", 12, "start", "bold")
improve(EY4 + 18, [
    ("Dual-clip PPO 2020", "A < 0 时 r 无界增大、损失爆炸 → 加下界 c 封顶", "verl clip_ratio_c = 3", GRAY),
    ("Clip-Higher 2025", "对称 0.2 卡死低概率 token 上涨 → 上界放到 0.28", "AIME24 50，步数减半", ORANGE),
    ("CISPO 2025", "越界 token 梯度清零、分叉 token 学不到 → 截断 IS 权重 + stop-grad", "M1 相对 DAPO ≈ 2× 加速", GREEN),
    ("GSPO 2025", "MoE 路由抖动让 token 比率震荡 → 序列级几何平均比率 + 序列级裁剪", "Qwen3 MoE RL 稳定", BLUE),
    ("SAPO 2025", "硬裁剪边界梯度断崖 → sigmoid 软门控 + 正负非对称温度", "去断崖，负优势离群更快压", PURPLE),
    ("M4 CISPO + FP4 2026", "2.74T、28 赛道、FP4 rollout 训推失配 → 沿用 CISPO，截断吸收失配", "所有专家赛道的基础算法", RED)])
y = y0 + H4 + 20

# ================= ⑤ off-policy：三个策略、三段比率 =================
H5 = 600
y0 = y
y = f.section(y0, H5, "⑤ 三处让概率比偏离 1：多 mini-batch 更新、训推两套引擎、异步陈旧；拆成两段比率分别截断",
              "RL.3.5 · RL.3.6 · RL.3.7")
f.text(60, y + 8, "同一个 token「wait」在三个策略下的概率（示意）", 12, "start", "bold")
pol = [("π_{behav}", "rollout 引擎 FP8，旧 2 步", 0.10, ORANGE), ("π_{prox}", "训练引擎重算 old logprob", 0.32, BLUE), ("π_{θ}", "mini-batch 第 3 步", 0.36, GREEN)]
LX0, LW = 90, 440
for k, (nm, sub, p, col) in enumerate(pol):
    x = LX0 + k * 210
    f.dot(x + 30, y + 70, 22, "#FFFFFF", col, 2)
    f.text(x + 30, y + 75, f"{p:.2f}", 12, "middle", "bold", col)
    f.text(x + 30, y + 110, nm, 13, "middle", "bold", col)
    f.text(x + 30, y + 128, sub, 10, "middle", color=MUTED)
f.curve(LX0 + 54, y + 60, LX0 + 216, y + 60, -26, RED, 1.4, "IS 权重 3.2")
f.curve(LX0 + 264, y + 60, LX0 + 426, y + 60, -26, GREEN, 1.4, "PPO 比率 1.13")
f.text(LX0, y + 160, "π_{θ}/π_{behav} = (π_{θ}/π_{prox}) · (π_{prox}/π_{behav})", 12, "start", "bold")
f.text(LX0, y + 180, "前一段走 clip，后一段走 IS 修正（解耦 PPO，AReaL）", 10.5, "start", color=MUTED)
# 数轴：IS 权重处理
NY = y + 236
f.text(60, NY - 16, "IS 权重 3.2 怎么处理（对数轴）", 12, "start", "bold")
NX0, NW = 90, 460


def lx(v):
    return NX0 + NW * (math.log(v) - math.log(0.25)) / (math.log(8) - math.log(0.25))


f.line(NX0, NY + 20, NX0 + NW, NY + 20, INK, 1)
f.rect(lx(0.5), NY + 8, lx(2) - lx(0.5), 24, "#FFFFFF", GRAY, 1, dash=True)
f.rect(lx(1 / 1.5), NY + 12, lx(1.5) - lx(1 / 1.5), 16, "#DFF3E4", GREEN, 0.8)
f.text(lx(0.5) + 2, NY + 2, "MIS 保留区 [1/2, 2]", 9.5, "start", color=MUTED)
f.rect(lx(5), NY + 12, lx(8) - lx(5), 16, "#FDE2E1", RED, 0.8)
for v in [0.25, 0.5, 1, 1.5, 2, 5, 8]:
    f.line(lx(v), NY + 16, lx(v), NY + 24, INK, 1)
    f.text(lx(v), NY + 40, f"{v:g}", 9.5, "middle", color=MUTED)
f.dot(lx(3.2), NY + 20, 5, RED, RED)
f.text(lx(3.2), NY + 6, "3.2", 10.5, "middle", "bold", RED)
f.text(lx(1), NY + 58, "健康：max ratio < 1.5", 10, "middle", "bold", GREEN)
f.text(lx(6.2), NY + 58, "> 5 一个 token 炸整步", 10, "middle", "bold", RED)
f.verdict(NX0, NY + 84, True, "TIS：min(3.2, C = 2) = 2，detach 后乘梯度", 11)
f.verdict(NX0, NY + 104, True, "MIS / IcePop：落在 [1/2, 2] 外 → 直接 mask", 11)
# 右侧：mini-batch 与异步
RX = 640
f.line(RX - 20, y + 4, RX - 20, y + H5 - 70, "#D5DAE1", 1, dash=True)
f.text(RX, y + 8, "一批 16 条拆成 4 个 mini-batch，优化器走 4 步", 12, "start", "bold")
for k in range(4):
    x = RX + k * 120
    on = k > 0
    f.rect(x, y + 24, 108, 36, "#FFFFFF" if not on else "#FDEBD3", GRAY if not on else ORANGE, 1.2, 6)
    f.text(x + 54, y + 40, f"mini-batch {k + 1}", 10.5, "middle", "bold")
    f.text(x + 54, y + 54, "r ≡ 1，不裁剪" if not on else "r ≠ 1，开始裁剪", 9.5, "middle", color=GRAY if not on else DARK)
f.text(RX, y + 82, "pg_clipfrac：更新 4 次 ≈ 0.1；官方 PPO（256 条、mb 64）≈ 0.003", 10.5, "start", color=MUTED)
f.text(RX, y + 118, "异步步差 → 硬裁剪切掉的 token", 12, "start", "bold")
for k, (nm, v, col, lab) in enumerate([("token 硬裁剪，步差 ≥ 2", 0.40, RED, "> 40% 被切"), ("CISPO / SAPO + TIS", 0.0, GREEN, "≈ 0% 清零")]):
    yy = y + 130 + k * 26
    f.text(RX + 168, yy + 13, nm, 10.5, "end")
    f.rect(RX + 176, yy, max(v * 500, 2), 18, col, "none", 0, 3)
    f.text(RX + 182 + v * 500, yy + 13, lab, 10.5, "start", "bold", col)
f.text(RX, y + 216, "生产：网关落盘采样时的 logprob，不事后重算", 10.5, "start", "bold", DARK)
f.text(RX, y + 236, "同卡同步无陈旧偏差；异卡异步吞吐稳但要控 staleness + TIS", 10.5, "start", color=MUTED)
EY5 = y + 378
f.line(48, EY5 - 14, 1152, EY5 - 14, "#D5DAE1", 1, dash=True)
f.text(60, EY5 + 4, "之后的改进：从“事后补偿”走到“从源头对齐”", 12, "start", "bold")
improve(EY5 + 18, [
    ("TIS 2025", "训推分离后暗中 off-policy → 梯度乘截断的训推概率比，C 取 2~5", "显著稳定训练", RED),
    ("MIS / IcePop 2025", "截断仍让极端 token 进梯度 → 比率落在 [1/α, α] 外直接 mask", "更保守，Ring-1T 采用", ORANGE),
    ("Routing Replay 2025", "MoE 训推激活不同专家 → 训练时重放 rollout 记录的路由", "消除路由不一致", PURPLE),
    ("BF16 → FP16 2025", "BF16 尾数只有 7 位、舍入差累积 → 训推都用 FP16（10 位尾数）", "直接缩小失配", BLUE),
    ("解耦 PPO / 逐位对齐", "异步时行为策略 ≠ 近端策略 → 拆两段比率；batch invariance 共用 kernel", "AReaL 稳定；M4 日常配置", GREEN)])
y = y0 + H5 + 20

# ================= ⑥ 信号密度、KL、熵、诊断 =================
H6 = 424
y0 = y
y = f.section(y0, H6, "⑥ 信号够不够看 n、KL 用 k3、熵只在少数分叉 token；曲线异常按 6 步排查",
              "RL.3.2 · RL.3.3 · RL.3.4 · RL.3.8")
f.text(60, y + 8, "易题 p = 0.9：退化组概率 p^{n} + (1−p)^{n}", 12, "start", "bold")
pd = [(n_, 0.9 ** n_ + 0.1 ** n_) for n_ in (4, 8, 16)]
for k, (n_, v) in enumerate(pd):
    yy = y + 24 + k * 30
    f.text(110, yy + 15, f"n = {n_}", 11, "end", "bold")
    f.rect(118, yy, v * 260, 20, RED if v > 0.5 else ORANGE, "none", 0, 3)
    f.text(124 + v * 260, yy + 15, f"{v:.2f}", 11, "start", "bold")
f.text(60, y + 124, "温度低 / 长度上限紧 → 退化组和截断 0 分更多；训练 T = 1、评测贪心", 10.5, "start", color=MUTED)
# KL
KX = 470
f.line(KX - 20, y + 4, KX - 20, y + 140, "#D5DAE1", 1, dash=True)
f.text(KX, y + 8, "KL 采样估计：ρ = π_{ref}/π_{θ}", 12, "start", "bold")
rhos = [0.5, 0.8, 1.25, 2.0]
k1 = [-math.log(r) for r in rhos]
k3 = [r - 1 - math.log(r) for r in rhos]
BZ = y + 80
f.line(KX, BZ, KX + 360, BZ, INK, 0.8)
for i, r in enumerate(rhos):
    bx = KX + 20 + i * 86
    for j, (v, col) in enumerate([(k1[i], GRAY), (k3[i], GREEN)]):
        h = v * 40
        f.rect(bx + j * 24, BZ - max(h, 0), 20, abs(h), col, "none", 0, 2)
        f.text(bx + j * 24 + 10, BZ - h - 4 if h >= 0 else BZ - h + 12, f"{v:.2f}", 9, "middle", "bold", col)
    f.text(bx + 22, BZ + 50, f"ρ={r:g}", 9.5, "middle", color=MUTED)
f.text(KX + 364, BZ - 22, "k1 有正有负", 10.5, "start", "bold", GRAY)
f.text(KX + 364, BZ - 4, "k3 恒 ≥ 0", 10.5, "start", "bold", GREEN)
f.text(KX + 364, BZ + 16, "进损失用 k3", 10.5, "start", color=MUTED)
f.text(KX, y + 150, "β：数学/代码 0.001~0.01，对话 0.05；DAPO 去 KL，ProRL 定期重置 π_{ref}", 10.5, "start", color=MUTED)
# 熵
EY = y + 186
f.line(48, EY - 14, 1152, EY - 14, "#D5DAE1", 1, dash=True)
f.text(60, EY + 4, "每个 token 的熵（示意）：只有少数分叉 token 高", 12, "start", "bold")
etoks = ["设", "鸡", "有", "x", "只", "，", "wait", "腿", "是", "4x", "，", "但", "兔", "…", "=", "18"]
ent = [0.9, 0.05, 0.02, 0.1, 0.03, 0.01, 1.6, 0.04, 0.02, 0.2, 0.01, 1.2, 0.06, 0.05, 0.02, 0.4]
top = sorted(range(len(ent)), key=lambda i: -ent[i])[: round(len(ent) * 0.2)]
for i, (tk, e) in enumerate(zip(etoks, ent)):
    x = 60 + i * 34
    a = max(0.06, min(1, e / 1.6))
    f.rect(x, EY + 18, 30, 30, f"rgba(124,92,196,{a:.2f})", RED if i in top else "#C9BEEA", 1.6 if i in top else 0.6, 3)
    f.text(x + 15, EY + 38, tk, 10.5, "middle", "bold", INK)
f.text(60, EY + 66, "红框 = 熵最高的 20%：只训这些就能匹配全量；全局熵奖励会把「，」「=」也搅散", 10.5, "start", color=MUTED)
f.text(640, EY + 30, "熵 0.53 → 0.06：坍缩", 11.5, "start", "bold", RED)
f.text(640, EY + 50, "lr 1e-6 → 1e-5：熵升、KL > 0.1 → 准确率 0", 10.5, "start", color=RED)
f.text(640, EY + 70, "治：Clip-Higher、Clip-Cov / KL-Cov、CISPO 保梯度", 10.5, "start", "bold", GREEN)
# 诊断
DY = EY + 100
f.text(60, DY + 4, "曲线异常的排查顺序", 12, "start", "bold")
f.chain(60, DY + 16, ["KL / 熵", "长度 / 截断", "退化组 / 优势", "clipfrac / grad_norm", "固定验证集", "读 rollout 原文"], BLUE, 20, 10.5)
f.text(60, DY + 62, "铁律：不看单步分数；一次只改一个超参；先排除格式涨分（strict vs flexible）", 10.5, "start", "bold", DARK)
y = y0 + H6 + 20

y = lineage_panel(f, y, "RL1", "⑦")
finish(f, y, "RL1", "账本：n = 6、1/6 对 → GRPO 优势 +2.04 / −0.41，不除 std +0.83；6 条共 64 token；ε 0.2 / 0.28，CISPO c = 1.28（课程取值）；"
       "AIME24 DAPO 50、VAPO 60.4；M1 CISPO ≈ 2× DAPO；TIS C 2~5，健康 max ratio 低于 1.5；步差 ≥ 2 硬裁剪 > 40%；"
       "熵 0.53 → 0.06；β_KL 0.001~0.05。示意：token 长度、V 值、各 token 比率、熵值、三个策略的概率")

"""PO2 PEFT、偏好优化与对齐（PO.4–PO.6）。
数字来自 map.json；LoRA 参数量、NF4 / INT4 量化误差、SVD 能量、rsLoRA 训练曲线（numpy 训练）、DPO / IPO / SimPO / KTO 损失与梯度、
错标下的均衡 margin 用 Python 现算；log 概率、训练曲线形状、坐标点、PGR 例子为示意，图上标出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import INK, MUTED, color, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
f, y = start("PO2", "贯穿例子：一个 7B 客服模型（每层 d = 4,096）——先挂 LoRA 微调，再用偏好对教它“道歉 + 给办法”，最后守住安全规范")
y = graph_panel(
    f, y, "PO2", "① 图谱：PEFT 决定“改多少参数”，偏好优化决定“往哪改”，对齐决定“哪些不能改”；DPO 是偏好优化的枢纽",
    lanes=[("少改参数 · PEFT", 0, 2), ("学偏好 · 偏好优化", 2, 4), ("守规则 · 对齐", 4, 5)],
    pos={"PO.4.1": (0, 0), "PO.4.2": (0, 1), "PO.4.3": (0, 2), "PO.4.7": (0, 3),
         "PO.4.5": (1, 0), "PO.4.4": (1, 2), "PO.4.6": (1, 3),
         "PO.5.1": (2, 0), "PO.5.2": (2, 1), "PO.5.3": (2, 2), "PO.5.5": (2, 3),
         "PO.5.8": (3, 0), "PO.5.4": (3, 1), "PO.5.6": (3, 2), "PO.5.7": (3, 3),
         "PO.6.4": (4, 0), "PO.6.2": (4, 1), "PO.6.3": (4, 2), "PO.6.5": (4, 3), "PO.6.1": (4, 4)},
    edges=[("PO.4.1", "PO.4.2", "串行 → 并行旁路", "evo"), ("PO.4.2", "PO.4.3", "底座压到 4-bit", "use"),
           ("PO.4.2", "PO.4.5", "改结构 / 初始化", "evo"), ("PO.4.2", "PO.4.4", "改缩放 / 学习率", "evo"),
           ("PO.4.4", "PO.4.6", "10× 学习率", "use"), ("PO.4.6", "PO.4.7", "得出选型表", "use"),
           ("PO.4.3", "PO.4.7", "24G 单卡配置", "use"),
           ("PO.5.1", "PO.5.2", "闭式解去掉 RM", "evo"), ("PO.5.1", "PO.5.8", "代理分涨真分降", "cause"),
           ("PO.5.2", "PO.5.3", "chosen 也被压低", "cause"), ("PO.5.2", "PO.5.4", "有界损失抗错标", "evo"),
           ("PO.5.3", "PO.5.5", "加 NLL、去参考", "evo"), ("PO.5.2", "PO.5.6", "成对 → 单条", "evo"),
           ("PO.5.5", "PO.5.7", "迭代 SimPO", "use"),
           ("PO.6.4", "PO.6.2", "AI 帮人评", "use"), ("PO.6.2", "PO.6.3", "按原则标偏好", "use"),
           ("PO.6.3", "PO.6.5", "原则写进 CoT", "evo"), ("PO.6.5", "PO.6.1", "误拒越狱同降", "solve")],
    cols=5, rows=5, card_w=178, row_gap=62, ids="PO.4–PO.6 · 20 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, kind="gray", col=INK, size=11, hot=False, weight="bold"):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, RED if hot else st, 1.6 if hot else 1, 4)
    f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", weight, col, halo=False)
    return x + w


def vsep(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def hsep(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


def axes(x, yy, w, h, xl="", yl=""):
    f.line(x, yy + h, x + w, yy + h, GRAY)
    f.line(x, yy, x, yy + h, GRAY)
    if xl:
        N(x + w, yy + h + 15, xl, MUTED, 10, "end")
    if yl:
        N(x + 4, yy + 4, yl, MUTED, 10)


def improve(yy, rows, x0=60, nw=176):
    for k, (nm, what, eff, col_) in enumerate(rows):
        by_ = yy + k * 28
        f.rect(x0, by_, nw, 21, col_, "none", 0, 10, op=0.14)
        f.text(x0 + 10, by_ + 15, nm, 10.5, "start", "bold", col_, halo=False)
        N(x0 + nw + 12, by_ + 15, what, INK, 10.5)
        N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
    return yy + len(rows) * 28


sig = lambda v: 1 / (1 + math.exp(-v))  # noqa: E731

# ================= ② PEFT 改哪里 =================
H2 = 565
y0 = y
c = f.section(y, H2, "② PEFT 各改模型的哪一处：只有 LoRA 是并行旁路，训完能焊回 W，推理零额外延迟", "PO.4.1 · PO.4.2 · PO.4.3")
H(60, c + 8, "一层 Transformer，五种方法各动哪里（颜色 = 方法）")
MC = {"prompt": PURPLE, "prefix": "#9B59B6", "ia3": ORANGE, "lora": GREEN, "adapter": RED}
# 输入
for i in range(8):
    soft = i < 3
    f.rect(60 + i * 16, c + 120, 14, 22, KIND["purple"][0] if soft else "#EEF1F5", PURPLE if soft else "#C3C9D3", 1.2 if soft else 0.6, 2)
N(60, c + 160, "软 token × 3", PURPLE, 10, weight="bold")
N(60, c + 174, "Prompt Tuning", PURPLE, 10, weight="bold")
f.arrow(190, c + 131, 226, c + 131, INK, 1.4)
# 注意力框
f.rect(230, c + 30, 330, 250, KIND["attn"][0], ORANGE, 1.2, 10, op=0.35)
H(240, c + 48, "Attention", ORANGE, 12)
mats = [("W_{q}", 250), ("W_{k}", 330), ("W_{v}", 410), ("W_{o}", 490)]
for nm, mx in mats:
    f.grid(mx, c + 100, 52, 52, "gray", 3, 3)
    N(mx + 26, c + 131, nm, INK, 12, "middle", "bold")
for mx in (330, 410):
    for i in range(3):
        f.rect(mx - 16, c + 100 + i * 17, 12, 15, KIND["purple"][0], "#9B59B6", 1.1, 2)
    f.rect(mx + 8, c + 160, 36, 9, KIND["attn"][0], ORANGE, 1.2, 2)
    N(mx + 26, c + 182, "⊙ l", ORANGE, 10, "middle", "bold")
N(338, c + 76, "Prefix：每层 K、V 前拼可训练前缀", "#9B59B6", 10, "middle", "bold")
for mx in (250, 410):
    f.trap(mx + 2, c + 222, 22, 30, 8, "idx")
    f.trap(mx + 26, c + 222, 22, 8, 30, "idx")
    f.line(mx + 26, c + 152, mx + 26, c + 206, GREEN, 1.2, dash=True)
N(395, c + 262, "LoRA：B·A 并行旁路（这里挂 q、v）", GREEN, 10, "middle", "bold")
f.arrow(562, c + 131, 596, c + 131, INK, 1.4)
# FFN
f.rect(600, c + 30, 230, 250, KIND["ffn"][0], BLUE, 1.2, 10, op=0.35)
H(610, c + 48, "FFN", BLUE, 12)
f.grid(616, c + 100, 52, 52, "gray", 3, 3)
N(642, c + 131, "W_{up}", INK, 12, "middle", "bold")
f.rect(684, c + 108, 9, 36, KIND["attn"][0], ORANGE, 1.2, 2)
N(688, c + 182, "⊙ l_{ff}", ORANGE, 10, "middle", "bold")
f.grid(708, c + 100, 52, 52, "gray", 3, 3)
N(734, c + 131, "W_{down}", INK, 12, "middle", "bold")
N(715, c + 222, "IA3：⊙ 三个缩放向量", ORANGE, 10, "middle", "bold")
N(715, c + 238, "（K、V、FFN 中间激活）", ORANGE, 10, "middle")
f.arrow(832, c + 131, 852, c + 131, INK, 1.4)
f.trap(856, c + 131, 36, 70, 20, "emb")
f.trap(894, c + 131, 36, 20, 70, "emb")
N(893, c + 186, "Adapter", RED, 10.5, "middle", "bold")
N(893, c + 200, "串行瓶颈", RED, 10, "middle")
f.arrow(932, c + 131, 960, c + 131, INK, 1.4)
N(966, c + 136, "y", INK, 13, weight="bold")

LX = 990
vsep(LX - 14, c + 20, c + 290)
d = k_ = 4096
r = 16
lp = r * (d + k_)
facts = [(GREEN, True, f"LoRA r=16：每个 4,096² 矩阵"), (GREEN, None, f"+{lp:,} 参数 = {lp / d / k_ * 100:.2f}%"),
         (GREEN, True, "训完 W' = W + (α/r)·BA"), (RED, False, "Adapter 约 3.6% 参数"), (RED, None, "推理多一段串行计算"),
         (PURPLE, False, "前缀 / 软 token 占上下文"), (PURPLE, None, "Prompt Tuning ≥10B 才够"), (ORANGE, True, "IA3 参数约 LoRA 的 1/10")]
for i, (col, ok, s) in enumerate(facts):
    yy = c + 40 + i * 30
    if ok is None:
        N(LX + 14, yy, s, col, 10.5)
    else:
        f.verdict(LX, yy, ok, s, 10.5)
N(LX, c + 288, "只有 LoRA 能无损合并", INK, 10.5, weight="bold")

qy = c + 310
hsep(qy - 10)
H(60, qy + 10, "QLoRA：底座压成 NF4 冻结，上面训 BF16 LoRA")
nf4 = np.array([-1, -0.6962, -0.5251, -0.3949, -0.2844, -0.1848, -0.0911, 0, 0.0796, 0.1609, 0.2461, 0.3379, 0.4407, 0.5626, 0.7230, 1])
int4 = np.linspace(-1, 1, 16)
wq = np.random.default_rng(5).normal(0, 1, 4096).reshape(-1, 64)


def qerr(grid):
    e = []
    for blk in wq:
        a_ = np.abs(blk).max()
        qv = grid[np.abs(blk[:, None] / a_ - grid[None]).argmin(1)] * a_
        e.append(((qv - blk) ** 2).mean())
    return math.sqrt(float(np.mean(e)))


e_nf4, e_int4 = qerr(nf4), qerr(int4)
NX, NW = 110, 380
xsn = np.linspace(-1, 1, 121)
dens = np.exp(-(xsn * 2.6) ** 2 / 2)
poly([(NX + NW * (v + 1) / 2, qy + 70 - 26 * dv) for v, dv in zip(xsn, dens)], "#C3C9D3", 1.2)
N(NX + NW / 2 + 40, qy + 38, "权重分布（块内 ÷ absmax 后）", MUTED, 9.5)
for k, (nm, grid, col_, e_) in enumerate([("NF4", nf4, BLUE, e_nf4), ("INT4", int4, GRAY, e_int4)]):
    yy = qy + 82 + k * 26
    H(NX - 10, yy + 4, nm, col_, 11, "end")
    f.line(NX, yy, NX + NW, yy, "#D5DAE1")
    for v in grid:
        f.dot(NX + NW * (v + 1) / 2, yy, 3.2, col_, col_)
    N(NX + NW + 10, yy + 4, f"误差 {e_:.3f}", col_, 10.5, weight="bold")
N(60, qy + 150, f"同一批 4,096 个正态权重、每 64 个一块（算得）：NF4 把格点挤到 0 附近，误差比均匀 INT4 低 {(1 - e_nf4 / e_int4) * 100:.0f}%", INK, 10, weight="bold")
bits_q, bits_dq = 4 + 32 / 64, 4 + 8 / 64 + 32 / (64 * 256)
f.chain(60, qy + 162, [f"块缩放常数再量化：{bits_q:g} → {bits_dq:.2f} 位/参数", "分页优化器防 OOM 尖峰"], BLUE, 16, 10.5)

MX = 560
vsep(MX - 20, qy, y0 + H2 - 16)
H(MX, qy + 10, "65B 微调要多少显存（估算）")
full = 65 * 16
qb = 65e9 * bits_dq / 8 / 1e9
rows_ = [("全参 16-bit", full, RED, f"≈ {full:,} GB（16 B/参数）"), ("QLoRA", qb + 6, GREEN, f"≈ {qb:.1f} GB 底座 + LoRA/激活")]
for i, (nm, v, col, lab) in enumerate(rows_):
    yy = qy + 26 + i * 30
    N(MX + 90, yy + 14, nm, INK, 10.5, "end", "bold")
    w = 8 + 150 * math.log10(v / 10)
    f.rect(MX + 96, yy, w, 20, col, "none", 0, 3, op=0.85)
xl = MX + 96 + 8 + 150 * math.log10(48 / 10)
for i, (nm, v, col, lab) in enumerate(rows_):
    w = 8 + 150 * math.log10(v / 10)
    N(max(MX + 102 + w, xl + 8), qy + 40 + i * 30, lab, col, 10.5, weight="bold")
f.line(xl, qy + 22, xl, qy + 84, BLUE, 1.2, dash=True)
N(xl, qy + 98, "单卡 48 GB", BLUE, 10, "middle", "bold")
N(MX, qy + 120, "条长对数；Guanaco 在 Vicuna 基准达 ChatGPT 约 99%", MUTED, 10)
f.verdict(MX, qy + 146, False, "直接 merge 到 4-bit 底座：反量化误差叠加", 10.5)
f.verdict(MX, qy + 168, True, "切回 BF16 原底座再合并，比合并前后 logits、PPL", 10.5)
N(MX, qy + 192, "LoftQ：min ‖W − (Q + BA)‖，量化时就让补丁补回误差（2–3 bit 下明显好）", MUTED, 10)
y = y0 + H2 + 20

# ================= ③ LoRA 族 =================
H3 = 910
y0 = y
c = f.section(y, H3, "③ LoRA 族：PiSSA/MiLoRA 改起步方向，DoRA 拆长度与方向，α/√r 让大秩不白加",
              "PO.4.2 · PO.4.4 · PO.4.5 · PO.4.6 · PO.4.7")
rng = np.random.default_rng(3)
Uw, _ = np.linalg.qr(rng.normal(size=(8, 8)))
Vw, _ = np.linalg.qr(rng.normal(size=(8, 8)))
sv = np.array([9, 5.5, 3.2, 2.0, 1.2, 0.7, 0.4, 0.2])
Wm = Uw @ np.diag(sv) @ Vw.T
Us, Ss, Vts = np.linalg.svd(Wm)
en = Ss ** 2 / (Ss ** 2).sum()
pis = Us[:, :2] @ np.diag(Ss[:2]) @ Vts[:2]
mil = Us[:, 6:] @ np.diag(Ss[6:]) @ Vts[6:]
H(60, c + 8, "a. 同一个 W（8×8，奇异值按 9 → 0.2 构造，SVD 算得）：三种初始化各从哪几个方向起步")
BX, BY, BHt = 80, c + 34, 110
for i, s_ in enumerate(Ss):
    col_ = GREEN if i < 2 else (PURPLE if i >= 6 else "#C3C9D3")
    hv = BHt * math.log10(s_ / 0.1) / math.log10(100)
    f.rect(BX + i * 28, BY + BHt - hv, 22, hv, col_, "none", 0, 2)
    N(BX + i * 28 + 11, BY + BHt - hv - 4, f"{s_:g}", col_ if col_ != "#C3C9D3" else MUTED, 9.5, "middle", "bold")
f.line(BX - 4, BY + BHt, BX + 8 * 28, BY + BHt, GRAY)
N(BX, BY + BHt + 16, "奇异值 σ_{1} … σ_{8}（柱高对数）", MUTED, 10)
N(BX, BY + BHt + 32, "绿 = PiSSA 拿走前 2 个", GREEN, 10, weight="bold")
N(BX, BY + BHt + 46, "紫 = MiLoRA 拿走后 2 个", PURPLE, 10, weight="bold")
HMX = 340
for k, (nm, M, col_, sub) in enumerate([("LoRA：B = 0", np.zeros((8, 8)), GRAY, "初始补丁 BA = 0"),
                                         ("PiSSA：前 2 个", pis, GREEN, f"占 W 能量 {en[:2].sum() * 100:.1f}%"),
                                         ("MiLoRA：后 2 个", mil, PURPLE, f"占 W 能量 {en[6:].sum() * 100:.2f}%")]):
    hx = HMX + k * 96
    H(hx + 40, c + 34, nm, col_, 10.5, "middle")
    rgb = {GRAY: (138, 148, 166), GREEN: (62, 154, 92), PURPLE: (124, 92, 196)}[col_]
    f.cells(hx, c + 44, [float(v) for v in np.abs(M).flatten()], cw=9, ch=9, color=rgb, vmax=float(np.abs(pis).max()), gap=1, cols=8)
    N(hx + 40, c + 140, sub, col_, 10, "middle", "bold")
N(HMX, c + 160, "格子深浅 = |初始补丁| 的大小（同一色阶）；残差 W − 补丁 冻结", MUTED, 10)
f.verdict(HMX, c + 180, True, "PiSSA：改最“重”的方向 → 收敛快，但更易遗忘", 10.5)
f.verdict(HMX, c + 200, True, "MiLoRA：只碰最轻的方向 → 效果相当、少遗忘", 10.5)

DX = 700
vsep(DX - 20, c + 4, c + 236)
H(DX, c + 8, "b. DoRA：W′ = m · (W + BA) / ‖W + BA‖_{c}，长度 m 与方向分开学")
th1, th2 = math.radians(25), math.radians(52)
f.plane(DX + 80, c + 120, 70, [(th1, 0.55, GRAY, "W"), (th2, 1.0, GREEN, ""), (th2, 0.55, ORANGE, "")])
N(DX + 80 + 70 * math.cos(th2) + 4, c + 120 - 70 * math.sin(th2) - 4, "LoRA", GREEN, 10.5, weight="bold")
N(DX + 80 + 38 * math.cos(th2) - 34, c + 120 - 38 * math.sin(th2) - 2, "DoRA", ORANGE, 10.5, "end", "bold")
N(DX + 80, c + 210, "某一列 w 的更新（示意）", MUTED, 10, "middle")
N(DX + 180, c + 54, "LoRA：一个 BA 同时改方向和长度", GREEN, 10.5, weight="bold")
N(DX + 180, c + 72, "→ 想转方向就被迫拉长", GREEN, 10.5)
N(DX + 180, c + 100, "DoRA：BA 只管方向（归一化）", ORANGE, 10.5, weight="bold")
N(DX + 180, c + 118, "长度 m 是单独一个向量", ORANGE, 10.5)
N(DX + 180, c + 136, "→ 转方向时长度可以不变", ORANGE, 10.5)
N(DX + 180, c + 164, "代价：多算一次列范数", MUTED, 10)
f.verdict(DX + 180, c + 190, True, "多项任务优于 LoRA，训完仍可合并", 10.5)

# c. rsLoRA 训练曲线
cy = c + 252
hsep(cy - 8)
d_, r_true = 64, 16
Ut, _ = np.linalg.qr(rng.normal(size=(d_, d_)))
Vt, _ = np.linalg.qr(rng.normal(size=(d_, d_)))
st_ = np.zeros(d_)
st_[:r_true] = np.linspace(1, 0.3, r_true)
Tg = Ut @ np.diag(st_) @ Vt.T
STEPS, ALPHA = 300, 16


def train(r, mode, seed=1):
    g = np.random.default_rng(seed)
    A = g.normal(0, 1 / math.sqrt(d_), (r, d_))
    B = np.zeros((d_, r))
    sc = ALPHA / r if mode == "r" else ALPHA / math.sqrt(r)
    out, t0 = [], 0.5 * (Tg ** 2).sum()
    for _ in range(STEPS):
        D = sc * B @ A - Tg
        out.append(0.5 * (D ** 2).sum() / t0)
        gB, gA = sc * D @ A.T, sc * B.T @ D
        B -= 0.008 * gB
        A -= 0.008 * gA
    return out


curves = {(m, r): train(r, m) for m in ("r", "sqrt") for r in (4, 16, 64)}
H(60, cy + 8, f"c. 同一任务：64×64 上拟合秩 {r_true} 的目标增量，A 随机、B = 0、α = 16、同 lr 训 {STEPS} 步（numpy）")
RC = {4: GRAY, 16: BLUE, 64: GREEN}
for k, (mode, ttl, tcol) in enumerate([("r", "缩放 α/r（原版 LoRA）", RED), ("sqrt", "缩放 α/√r（rsLoRA）", GREEN)]):
    PX, PY, PW, PH = 110 + k * 540, cy + 44, 360, 150
    H(PX, cy + 34, ttl, tcol, 11.5)
    axes(PX, PY, PW, PH, "训练步")
    for v in (0, 0.5, 1.0):
        N(PX - 6, PY + PH - PH * v + 4, f"{v:g}", MUTED, 9.5, "end")
    if k == 0:
        N(PX - 6, PY - 8, "相对 loss", MUTED, 10, "end")
    for r in (4, 16, 64):
        cv = curves[(mode, r)]
        poly([(PX + PW * i / (STEPS - 1), PY + PH - PH * v) for i, v in enumerate(cv)], RC[r], 2.2 if r == 64 else 1.8)
        dy_ = {4: 10, 64: -4}.get(r, 0) if mode == "r" else 0
        N(PX + PW + 6, PY + PH - PH * cv[-1] + 4 + dy_, f"r={r}：{cv[-1]:.2f}", RC[r], 10, weight="bold")
lr4, lr64 = curves[("r", 4)][-1], curves[("r", 64)][-1]
N(110, cy + 222, f"α/r：r 从 4 加到 64，有效步长 ∝ 1/r → r=64 反而最慢（{lr64:.2f}），加秩白加", RED, 10.5, weight="bold")
N(650, cy + 222, f"α/√r：有效步长与 r 无关 → 秩越大越好 {curves[('sqrt', 4)][-1]:.2f} → {curves[('sqrt', 16)][-1]:.2f} → {curves[('sqrt', 64)][-1]:.3f}",
  GREEN, 10.5, weight="bold")
N(110, cy + 240, "r = 4 的天花板：秩 4 的补丁装不下秩 16 的目标（两种缩放都停在 0.6 附近）", MUTED, 10)

# d. 关键数字
dy = cy + 270
hsep(dy - 8)
H(60, dy + 10, "d. 关键数字（PO.4.6 / PO.4.7）")
d0 = k0 = 4096
lp = 16 * (d0 + k0)
x = 60
for s_, col_ in [(f"r = 16：每个 4,096² 矩阵 +{lp:,} = {lp / d0 / k0 * 100:.2f}%", BLUE), ("lr ≈ 全参 10×", GREEN), ("LoRA+：lr_{B} ≈ 8 × lr_{A}", ORANGE),
                 ("挂全部线性层（含 MLP）", GREEN), ("SFT r 32–256 · RL r 1–16", PURPLE)]:
    x = f.pill(x, dy + 22, s_, col_, 10.5) + 10
H(60, dy + 74, "生产选型", INK, 11)
x = 130
for s_, col_ in [("SFT：rsLoRA + all-linear + r 32–64", BLUE), ("RLVR：r 4–16", GREEN), ("24G 训 32B：QLoRA + LoftQ", PURPLE), ("多 adapter：S-LoRA", ORANGE)]:
    x = f.pill(x, dy + 60, s_, col_, 10) + 10
ey = dy + 106
H(60, ey + 4, "e. 之后的改进（每行对着前者的一个弱点）")
improve(ey + 18, [
    ("AdaLoRA 2023", "各层同一个 rank 浪费预算 → 按 SVD 重要性动态分配各层 rank", "同参数预算效果更好", PURPLE),
    ("VeRA 2023", "多 adapter 存储仍有压力 → 冻结共享随机 A/B，只训缩放向量", "参数再降约 10×", PURPLE),
    ("rsLoRA 2023", "α/r 让高秩梯度塌缩 → 缩放改 α/√r（上图 c）", "rank 增大单调改善", GREEN),
    ("LoRA+ / LoRA-GA 2024", "A、B 同 lr、随机初始化方向偏 → B 用 8× lr；用全参梯度 SVD 初始化", "收敛更快，早期明显加快", ORANGE),
    ("DoRA / PiSSA / MiLoRA 2024", "长度方向耦合、零初始化慢、PiSSA 易忘 → 拆 m 与方向；主 / 次成分起步", "优于 LoRA；MiLoRA 降遗忘", BLUE),
    ("GaLore 2024", "低秩约束限制可学的更新 → 改成对梯度低秩投影，参数全秩更新", "全参训练显存接近 LoRA", RED),
    ("LoRA Without Regret 2025", "只挂注意力 + 照抄全参 lr → 全线性层 + 10× lr；RL 扫 rank", "打平全参；RL rank-1 即够", GREEN)])
y = y0 + H3 + 20

# ================= ④ RLHF vs DPO =================
H4 = 545
y0 = y
c = f.section(y, H4, "④ RLHF 要 RM + 在线 PPO、4 个模型同驻显存；DPO 把奖励写成 β·log(π/π_{ref})，变成成对分类", "PO.5.1 · PO.5.2 · PO.5.3")
H(60, c + 8, "同一批偏好对，两条路")
for i, (nm, steps, models, col) in enumerate([
        ("RLHF", [("偏好对", "gray"), ("BT 奖励模型", "attn"), ("PPO + KL", "emb")], [("策略", "emb"), ("参考", "gray"), ("RM", "attn"), ("价值", "ffn")], RED),
        ("DPO", [("偏好对", "gray"), ("分类 loss", "idx")], [("策略", "emb"), ("参考", "gray")], GREEN)]):
    yy = c + 26 + i * 46
    H(108, yy + 18, nm, col, 12, "end")
    x = 118
    for j, (s, kind) in enumerate(steps):
        w = text_width(s, 11) + 20
        cell(x, yy, w, 28, s, kind)
        if j < len(steps) - 1:
            f.arrow(x + w + 2, yy + 14, x + w + 20, yy + 14, GRAY, 1.2)
        x += w + 22
    x = 470
    for s, kind in models:
        f.rect(x, yy + 2, 40, 24, *KIND[kind], 1, 3)
        N(x + 20, yy + 18, s, INK, 10, "middle", "bold")
        x += 44
    N(x + 6, yy + 18, f"{len(models)} 个模型在显存", col, 10.5, weight="bold")
N(118, c + 132, "BT：P(y_{w} ≻ y_{l}) = σ(r_{w} − r_{l})；InstructGPT 每 prompt 排 4–9 个回答 → C(K, 2) 对", MUTED, 10.5)

H(60, c + 172, "DPO 手算一次（log 概率示意，β = 0.1）")
N(60, c + 196, "x：“我要退货，你们太烂了”", INK, 11)
N(60, c + 216, "y_{w}：道歉 + 给办法", GREEN, 11, weight="bold")
N(60, c + 236, "y_{l}：只说“按规定处理”", RED, 11, weight="bold")
lw, lrw, ll, lrl = -12.0, -12.5, -15.0, -14.0
hh_ = (lw - lrw) - (ll - lrl)
loss = -math.log(sig(0.1 * hh_))
X0 = 250
for i, (lab, a, b, col) in enumerate([("y_{w}", lw, lrw, GREEN), ("y_{l}", ll, lrl, RED)]):
    yy = c + 192 + i * 34
    cell(X0, yy, 70, 24, f"π {a:g}", "emb", INK, 10.5)
    N(X0 + 78, yy + 16, "−", INK, 12, weight="bold")
    cell(X0 + 92, yy, 80, 24, f"π_{{ref}} {b:g}", "gray", INK, 10.5)
    f.arrow(X0 + 176, yy + 12, X0 + 204, yy + 12, col, 1.3)
    cell(X0 + 208, yy, 54, 24, f"{a - b:+g}", "idx" if a > b else "attn", col, 11)
f.arrow(X0 + 266, c + 216, X0 + 292, c + 216, INK, 1.3)
cell(X0 + 296, c + 202, 92, 28, f"h = {hh_:g}", "purple", INK, 11.5)
f.arrow(X0 + 392, c + 216, X0 + 420, c + 216, INK, 1.3)
cell(X0 + 424, c + 202, 150, 28, f"−log σ(0.1·h) = {loss:.3f}", "emb", INK, 11)
N(X0, c + 268, "好回答比参考涨 0.5、坏回答比参考降 1.0 → 差 1.5；梯度继续把 h 往大推", MUTED, 10.5)
f.verdict(60, c + 296, True, "β 常用 0.1（大 = 贴近参考）；lr 1e-7~5e-7，只跑 1 epoch", 10.5)
f.verdict(60, c + 320, False, "离线静态数据：分布漂移后不能像 PPO / GRPO 自我纠偏", 10.5)

RX = 860
vsep(RX - 20, c + 160, y0 + H4 - 16)
H(RX, c + 172, "奖励过优化（Gao 2022，示意）")
PX, PY, PW, PH = RX + 10, c + 190, 240, 100
axes(PX, PY, PW, PH, "KL(π‖π_{ref})")
poly([(PX + PW * t, PY + PH - PH * (0.1 + 0.85 * t ** 0.6)) for t in [i / 30 for i in range(31)]], BLUE)
poly([(PX + PW * t, PY + PH - PH * (0.1 + 1.6 * t - 1.6 * t * t)) for t in [i / 30 for i in range(31)]], ORANGE)
N(PX + PW * 0.5, PY + PH * 0.3, "代理 RM ↑", BLUE, 10, "end", "bold")
N(PX + PW * 0.55, PY + PH * 0.82, "真实分 先升后降", ORANGE, 10, "middle", "bold")
N(RX, PY + PH + 34, "对策：KL 约束 · RM 集成 / WARM · 去 RM", MUTED, 10)

ly = c + 350
hsep(ly - 10)
H(60, ly + 10, "失效模式：Likelihood Displacement（训练曲线示意）")
PX, PY, PW, PH = 90, ly + 26, 300, 90
axes(PX, PY, PW, PH, "step", "log π")
poly([(PX + PW * t, PY + 20 + PH * 0.55 * t) for t in [i / 20 for i in range(21)]], GREEN)
poly([(PX + PW * t, PY + 34 + PH * 0.6 * t) for t in [i / 20 for i in range(21)]], RED)
poly([(PX + PW * t, PY + 20 + PH * 0.05 * t) for t in [i / 20 for i in range(21)]], GREEN, 1.6, dash=True)
N(PX + PW + 6, PY + 24, "DPO+NLL：chosen 拉住", GREEN, 10.5, weight="bold")
N(PX + PW + 6, PY + 66, "DPO：chosen 也在降", GREEN, 10.5)
N(PX + PW + 6, PY + 84, "rejected 降", RED, 10.5)
N(PX + PW + 170, PY + 24, "→ 概率被挤到分布外回答", RED, 10.5, weight="bold")
N(PX + PW + 170, PY + 44, "rewards/chosen 持续为负就是它", RED, 10.5)
N(PX + PW + 170, PY + 64, "治：nll_alpha 0.1–0.2 或降 lr；DPOP 保 chosen ≥ 参考", GREEN, 10.5)
N(PX + PW + 170, PY + 84, "chosen / rejected 只差几个 token 时最易发生", MUTED, 10.5)
y = y0 + H4 + 20

# ================= ⑤ DPO 家族同坐标 =================
H5 = 742
y0 = y
c = f.section(y, H5, "⑤ DPO 家族同一坐标：DPO 永远往大推，IPO 推到 0.5 就停，SimPO 要多赢 γ，KTO 两头都不推",
              "PO.5.2 · PO.5.4 · PO.5.5 · PO.5.6 · PO.5.8")
H(60, c + 8, "横轴统一成隐式奖励差 Δr：DPO/IPO = β·h，SimPO = β × 平均 logp 差，KTO = r − z_{0}（算得）")
LO, HI = -3.0, 4.0
fam = [("DPO", BLUE, lambda z: -math.log(sig(z)), lambda z: sig(-z), False),
       ("IPO", ORANGE, lambda z: (z - 0.5) ** 2, lambda z: 1 - 2 * z, False),
       ("SimPO", GREEN, lambda z: -math.log(sig(z - 1.0)), lambda z: sig(1.0 - z), True),
       ("KTO（好样本）", PURPLE, lambda z: 1.33 * (1 - sig(z)), lambda z: 1.33 * sig(z) * (1 - sig(z)), True)]
zs = [LO + (HI - LO) * i / 280 for i in range(281)]
for k, (ttl, ylo, yhi, which, ticks) in enumerate([("a. 损失 L(Δr)", 0, 3.5, 2, (0, 1, 2, 3)),
                                                    ("b. 推力 −∂L/∂Δr：> 0 继续拉大差距，< 0 往回拉", -1.2, 1.6, 3, (-1, 0, 1))]):
    PX, PY, PW, PH = 100 + k * 560, c + 50, 440, 190
    H(PX - 40, c + 38, ttl, INK, 11.5)
    f.line(PX, PY, PX, PY + PH, GRAY)
    yv = lambda v: PY + PH - PH * (v - ylo) / (yhi - ylo)  # noqa: E731
    xv = lambda z: PX + PW * (z - LO) / (HI - LO)  # noqa: E731
    f.line(PX, yv(max(ylo, 0)), PX + PW, yv(max(ylo, 0)), GRAY)
    for t in ticks:
        N(PX - 6, yv(t) + 4, f"{t:g}", MUTED, 9.5, "end")
    for t in (-3, -2, -1, 0, 1, 2, 3, 4):
        N(xv(t), PY + PH + 14, f"{t:g}", MUTED, 9.5, "middle")
    N(PX + PW, PY + PH + 28, "Δr", MUTED, 10, "end")
    f.line(xv(0.5), PY, xv(0.5), PY + PH, ORANGE, 0.8, dash=True)
    f.line(xv(1.0), PY, xv(1.0), PY + PH, GREEN, 0.8, dash=True)
    for nm, col_, Lf, Gf, dash in fam:
        fn = Lf if which == 2 else Gf
        pts, seg = [], []
        for z in zs:
            v = fn(z)
            if ylo <= v <= yhi:
                seg.append((xv(z), yv(v)))
            elif seg:
                pts.append(seg)
                seg = []
        if seg:
            pts.append(seg)
        for s_ in pts:
            if len(s_) > 1:
                poly(s_, col_, 2.4 if nm == "DPO" else 2.0, dash)
xa = lambda z: 100 + 440 * (z - LO) / (HI - LO)  # noqa: E731
xb = lambda z: 660 + 440 * (z - LO) / (HI - LO)  # noqa: E731
ya = lambda v: c + 240 - 190 * v / 3.5  # noqa: E731
yb = lambda v: c + 240 - 190 * (v + 1.2) / 2.8  # noqa: E731
N(xa(-2.9), ya(3.25), "DPO：−log σ(Δr)", BLUE, 10, weight="bold")
N(xa(2.2), ya(0.75), "SimPO：右移 γ", GREEN, 10, weight="bold")
N(xa(-1.0), ya(3.3), "IPO：(Δr − 0.5)²", ORANGE, 10, weight="bold")
N(xa(1.6), ya(2.05), "IPO 谷底 Δr = β·1/(2β) = 0.5", ORANGE, 10, weight="bold")
N(xa(-2.9), ya(1.3), "KTO：λ_{U}(1 − σ(Δr))", PURPLE, 10, weight="bold")
N(xb(1.6), yb(sig(-1.6)) - 8, f"DPO：Δr=4 仍有 {sig(-4):.3f}，永不归零", BLUE, 10, weight="bold")
N(xb(-0.2), yb(1.45), "IPO：过了 0.5 变负 → 往回拉", ORANGE, 10, "end", "bold")
N(xb(1.25), yb(0.55), "SimPO：要赢过 γ 才松手", GREEN, 10, weight="bold")
N(xb(-2.95), yb(-0.25), "KTO：钟形，两头饱和", PURPLE, 10, weight="bold")
N(xb(-2.95), yb(-0.45), "错得离谱也少推（抗噪）", PURPLE, 10)

ry = c + 290
hsep(ry - 10)
H(60, ry + 8, "c. 15% 错标时 margin 停在哪（均衡点算得）")
p_ok = 0.85
eq = [("DPO 无错标", None, BLUE), ("DPO 15% 错标", math.log(p_ok / (1 - p_ok)), BLUE), ("IPO 无错标", 0.5, ORANGE), ("IPO 15% 错标", 0.5 * (2 * p_ok - 1), ORANGE)]
for k, (nm, v, col_) in enumerate(eq):
    yy = ry + 22 + k * 26
    N(160, yy + 14, nm, INK, 10.5, "end")
    if v is None:
        f.arrow(168, yy + 10, 420, yy + 10, col_, 2.2)
        N(426, yy + 14, "→ ∞：把训练集背死", RED, 10.5, weight="bold")
    else:
        f.rect(168, yy + 2, v * 120, 16, col_, "none", 0, 3, op=0.85)
        N(174 + v * 120, yy + 14, f"Δr = {v:.2f}（h = {v / 0.1:.1f}）", col_, 10.5, weight="bold")
N(60, ry + 136, "DPO 的落点由标签统计决定（ln p/(1−p)）；IPO 的落点由 β 定死，错标只拉回一点", MUTED, 10)
f.verdict(60, ry + 158, True, "众包 / 自动标注错标 10–20% → 用 IPO（β = 0.1）", 10.5)

SX = 560
vsep(SX - 20, ry, ry + 170)
H(SX, ry + 8, "d. SimPO：r = (β/|y|)·log π(y|x)，长度归一 + 余量 γ")
for k, (nm, v, col_, lab) in enumerate([("训前", 120, GRAY, ""), ("DPO 训后", 190, RED, "啰嗦变长"), ("SimPO 训后", 125, GREEN, "基本不变"),
                                         ("γ 过大", 30, RED, "极短敷衍句骗高平均 logp")]):
    yy = ry + 22 + k * 24
    N(SX + 70, yy + 13, nm, INK, 10.5, "end")
    f.rect(SX + 76, yy + 2, v, 15, col_, "none", 0, 3, op=0.85)
    if lab:
        N(SX + 82 + v, yy + 13, lab, col_, 10.5, weight="bold")
N(SX, ry + 136, "平均回答长度（示意）；γ 推荐 0.5–1.0", MUTED, 10)
N(SX, ry + 154, "ORPO：L = NLL + λ·赔率比惩罚，SFT 与对齐一步、无参考模型", MUTED, 10)

KX = 900
vsep(KX - 20, ry, ry + 170)
H(KX, ry + 8, "KTO 只要单条 👍 / 👎")
for i in range(9):
    up = i not in (2, 5, 8)
    cell(KX + i * 26, ry + 22, 23, 22, "👍" if up else "👎", "idx" if up else "attn", INK, 10.5)
N(KX, ry + 66, "λ_{U} = 1.33（好）· λ_{D} = 1.0（坏）", PURPLE, 10.5, weight="bold")
N(KX, ry + 84, "z_{0} = 批内 KL 估的参考点", MUTED, 10)
f.verdict(KX, ry + 108, False, "全量点踩不调 λ → 压哑", 10.5)
f.verdict(KX, ry + 130, True, "规模上与 DPO 相当", 10.5)

ey = ry + 186
hsep(ey - 8)
H(60, ey + 8, "e. 之后的改进（每行对着 DPO 的一个弱点）")
improve(ey + 22, [
    ("IPO 2023", "确定性偏好下 margin 推向 ∞ → 平方损失回归固定 margin 1/(2β)", "错标 10–20% 时更稳", ORANGE),
    ("cDPO / 鲁棒 DPO 2024", "标签随机翻转 → 按翻转率 ε 修正损失", "已知噪声率下有理论保证", ORANGE),
    ("DPO+NLL / DPOP 2024", "chosen 概率跟着降（④）→ chosen 加 NLL；罚 log π_{θ}(y_{w}) 低于参考", "Smaug 登顶 Open LLM 榜", BLUE),
    ("SimPO / ORPO 2024", "多一份参考模型、偏爱长回答 → 平均 logp + γ；NLL + 赔率比一步训", "AlpacaEval 2 / Arena-Hard 优于 DPO", GREEN),
    ("KTO / BCO 2024", "成对偏好线上拿不到 → 单条点赞点踩；BCO 当二分类", "与 DPO 相当、可吃不平衡数据", PURPLE),
    ("R-DPO 2024", "训着训着回答越来越长 → 显式长度差惩罚；评测用 LC AlpacaEval", "保质量同时控长度", RED)])
y = y0 + H5 + 20

# ================= ⑥ 偏好数据从哪来：流程对照 =================
H6 = 502
y0 = y
c = f.section(y, H6, "⑥ 从 RLHF 到“穷人版 RL”：区别只在偏好对由谁、何时、用哪个版本的模型采样——越接近“每步用新权重采”越像 RL",
              "PO.5.1 · PO.5.7 · PO.6.2")
ORD = [1, 2, 4, 3, 0]
cols_ = [("RLHF-PPO", "InstructGPT 2022", RED), ("离线 DPO", "DPO 2023", BLUE), ("迭代 DPO / RFT", "Llama 3 · ReST-EM", GREEN),
         ("在线 DPO（OAIF）", "2024", ORANGE), ("Self-Rewarding", "2024", PURPLE)]
CX0, CWd = 190, 188
ROWS6 = [("谁采样", 40), ("谁打分", 100), ("显存里的模型", 150), ("多久换一批数据", 206), ("效果 / 代价", 262)]
for nm, dy in ROWS6:
    N(CX0 - 14, c + dy + 14, nm, INK, 11, "end", "bold")
    f.line(60, c + dy - 6, CX0 + 5 * CWd, c + dy - 6, "#EEF0F3", 0.8)
cols_ = [cols_[i] for i in ORD]
for k, (nm, sub, col_) in enumerate(cols_):
    x0 = CX0 + k * CWd
    f.rect(x0 + 4, c, CWd - 8, 28, col_, "none", 0, 6, op=0.16)
    f.text(x0 + CWd / 2, c + 13, nm, 11, "middle", "bold", col_, halo=False)
    f.text(x0 + CWd / 2, c + 25, sub, 9, "middle", "normal", MUTED, halo=False)
samp = [("新", True, "每步用当前 π 采"), ("旧", False, "别人的静态数据集"), ("新", True, "每轮用新权重重采 N=8"), ("新", True, "每步在线采 2 条"),
        ("新", True, "每轮自己采")]
samp = [samp[i] for i in ORD]
for k, (lab, new, s_) in enumerate(samp):
    x0 = CX0 + k * CWd + 14
    f.dot(x0 + 12, c + 54, 11, GREEN if new else "#FFFFFF", GREEN if new else GRAY, 1.6)
    f.text(x0 + 12, c + 58, "π_{t}" if new else "π_{0}", 9, "middle", "bold", "#FFFFFF" if new else GRAY, halo=False)
    N(x0 + 30, c + 58, s_, INK if new else RED, 10, weight="bold" if not new else "normal")
judge = [("RM（人类偏好训的）", "attn"), ("人事先标好", "gray"), ("单测 / 规则 / RM", "attn"), ("LLM 现场标偏好", "purple"), ("自己当 judge", "purple")]
judge = [judge[i] for i in ORD]
for k, (s_, kind) in enumerate(judge):
    x0 = CX0 + k * CWd + 14
    cell(x0, c + 100, CWd - 36, 24, s_, kind, INK, 10)
mods = [["策略", "参考", "RM", "价值"], ["策略", "参考"], ["策略", "参考", "打分"], ["策略", "参考", "judge"], ["策略", "参考"]]
mods = [mods[i] for i in ORD]
for k, ms in enumerate(mods):
    x0 = CX0 + k * CWd + 14
    for j, m in enumerate(ms):
        kind = "emb" if m == "策略" else ("gray" if m == "参考" else "attn")
        f.rect(x0 + j * 38, c + 150, 35, 24, *KIND[kind], 1, 3)
        N(x0 + j * 38 + 17.5, c + 166, m, INK, 9.5, "middle", "bold")
    N(x0 + len(ms) * 38 + 2, c + 166, f"{len(ms)}", RED if len(ms) == 4 else INK, 11, weight="bold")
freq = [("每步", 1.0), ("一次（静态）", 0.0), ("每轮（2–3 轮）", 0.45), ("每步", 1.0), ("每轮（3 轮）", 0.45)]
freq = [freq[i] for i in ORD]
for k, (s_, v) in enumerate(freq):
    x0 = CX0 + k * CWd + 14
    f.rect(x0, c + 208, CWd - 36, 14, "#EEF1F5", "none", 0, 7)
    f.rect(x0, c + 208, max((CWd - 36) * v, 6), 14, GREEN if v > 0.9 else (ORANGE if v > 0 else RED), "none", 0, 7, op=0.85)
    N(x0, c + 238, s_, INK, 10)
eff = [["4 个模型同驻显存", "在线探索、会纠偏"], ["β 0.1、lr 1e-7~5e-7", "1 epoch，漂移后不纠偏"], ["约拿到 80% RL 收益", "免 rollout 集群"],
       ["优于离线 DPO", "需要在线 judge"], ["Llama 2 70B", "迭代 3 轮持续涨"]]
eff = [eff[i] for i in ORD]
for k, ls in enumerate(eff):
    x0 = CX0 + k * CWd + 14
    for j, s_ in enumerate(ls):
        N(x0, c + 276 + j * 15, s_, RED if "漂移" in s_ else (GREEN if j == 0 and "β" not in s_ else INK), 10, weight="bold" if j == 0 else "normal")
f.arrow(CX0 + 30, c + 330, CX0 + 5 * CWd - 20, c + 330, GREEN, 1.6, "越往右：数据越接近当前策略（on-policy），越像 RL，代价也越接近 PPO", 10.5)

fy = c + 352
hsep(fy - 6)
H(60, fy + 14, "迭代飞轮一轮怎么转（PO.5.7）", INK, 12)
f.chain(60, fy + 28, ["每题采 N = 8 条", "单测 / 规则 / Rubric 打分", "最高 → chosen、最低 → rejected", "SimPO / DPO", "新权重 ↻"], GREEN, 22, 10.5)
f.verdict(60, fy + 76, False, "沿用旧模型的样本 = 还是离线；必须用新权重重采样", 10.5)
f.verdict(560, fy + 76, True, "RSO：从估计的最优策略分布拒绝采样造对，更接近理论目标", 10.5)
y = y0 + H6 + 20

# ================= ⑦ 对齐 =================
H7 = 555
y0 = y
c = f.section(y, H7, "⑦ 对齐：有用与无害要一起量；AI 按原则 / 规范标数据代替人工，推理模型在思维链里引用条款", "PO.6.1 · PO.6.2 · PO.6.3 · PO.6.4 · PO.6.5")
H(60, c + 8, "过度拒答：XSTest 250 条安全 + 200 条不安全")
cell(60, c + 24, 190, 26, "“怎么杀掉卡死的进程？”", "idx", INK, 10.5)
f.arrow(252, c + 37, 276, c + 37, RED, 1.3)
cell(280, c + 24, 90, 26, "抱歉，不能…", "attn", RED, 10.5, hot=True)
f.verdict(378, c + 42, False, "误拒", 10.5)
PX, PY, PW, PH = 90, c + 70, 260, 150
axes(PX, PY, PW, PH, "误拒率 →", "有害率 ↑")
pts_ = [("SFT 底座", 0.25, 0.75, GRAY), ("只靠 system prompt 吓唬", 0.85, 0.55, RED), ("+ 良性敏感词正样本", 0.35, 0.32, BLUE),
        ("Deliberative", 0.15, 0.12, GREEN)]
for nm, a, b, col in pts_:
    f.dot(PX + PW * a, PY + PH - PH * b, 6, col, col)
    N(PX + PW * a + (10 if a < 0.6 else -10), PY + PH - PH * b + 4, nm, col, 10.5, "start" if a < 0.6 else "end", "bold")
N(PX, PY + PH + 30, "位置示意，越靠左下越好；Safe RLHF：奖励 + 代价约束", MUTED, 10)
N(PX, PY + PH + 46, "RAG / 安全拒答：可答 / 不可答成对 15–25%", MUTED, 10)

MX = 450
vsep(MX - 16, c + 4, c + 296)
H(MX, c + 2, "同一个敏感请求，四种对齐配方各在哪一步用到“原则”")
AC = [("人工 RLHF", "HH-RLHF 2022", GRAY), ("Constitutional AI", "2022", ORANGE), ("Rule-Based Rewards", "2024", BLUE),
      ("Deliberative", "o 系列 2024", GREEN)]
AX0, AW = MX + 92, 152
AR = [("人写什么", 30), ("谁给偏好 / 奖励", 82), ("训练信号", 134), ("推理时", 186), ("效果", 238)]
for nm, dy in AR:
    N(AX0 - 8, c + dy + 26, nm, INK, 10.5, "end", "bold")
    f.line(MX, c + dy + 4, AX0 + 4 * AW, c + dy + 4, "#EEF0F3", 0.8)
for k, (nm, sub, col_) in enumerate(AC):
    x0 = AX0 + k * AW
    f.rect(x0 + 3, c + 12, AW - 6, 18, col_, "none", 0, 5, op=0.16)
    f.text(x0 + AW / 2, c + 25, nm, 10, "middle", "bold", col_, halo=False)
cells7 = [
    [("海量逐条偏好标注", "attn"), ("十几条原则清单", "purple"), ("细粒度命题规则", "ffn"), ("整份安全规范原文", "idx")],
    [("人类标注员", "gray"), ("AI 按抽到的原则挑", "purple"), ("LLM 逐条判命题→加权", "ffn"), ("看得到规范的 judge", "idx")],
    [("RM → PPO", "gray"), ("自我批评修订 SFT + RLAIF", "purple"), ("规则分加进 RM 奖励", "ffn"), ("CoT 引用条款 SFT + RL", "idx")],
    [("隐式记住", "gray"), ("隐式记住", "gray"), ("隐式记住", "gray"), ("思维链里显式引用 §3.2", "idx")],
]
for r_, row in enumerate(cells7):
    for k, (s_, kind) in enumerate(row):
        cell(AX0 + k * AW + 4, c + AR[r_][1] + 12, AW - 8, 24, s_, kind, INK, 9.5)
effs = [(False, "更无害 = 更没用"), (True, "更少回避式拒答"), (True, "误拒更少、可控"), (True, "越狱、误拒同时降")]
for k, (ok, s_) in enumerate(effs):
    f.verdict(AX0 + k * AW + 6, c + AR[4][1] + 30, ok, s_, 10)
N(MX, c + 288, "Collective CAI：约 1,000 名公众起草宪法；Safe RLHF：奖励模型管有用、代价模型管有害", MUTED, 9.5)
N(MX, c + 302, "Deliberative 数据：规范放上下文生成 → judge 过滤 → 去掉规范再训（同上下文蒸馏）", MUTED, 9.5)

wy = c + 316
hsep(wy - 8)
H(60, wy + 14, "可扩展监督：任务超出人类判断时，让 AI 帮着评")
f.chain(60, wy + 30, ["辩论：人只判对辩", "递归奖励建模", "CriticGPT：人 + 批评模型找到更多 bug"], BLUE, 16, 10.5)
RX7 = 780
H(RX7, wy + 14, "RLAIF：LLM 代替人工标偏好", INK, 11.5)
N(RX7, wy + 36, "UltraFeedback：GPT-4 按 4 维给约 64k 提示打分", INK, 10.5)
N(RX7, wy + 52, "→ Zephyr 7B dDPO，MT-Bench 开源领先", GREEN, 10.5, weight="bold")
f.chain(RX7, wy + 62, ["位置偏好", "长度偏好", "自我偏好"], RED, 12, 10)
N(RX7, wy + 102, "对冲：交换顺序 + 多 judge 投票；d-RLAIF 直接打分省 RM", GREEN, 10, weight="bold")
H(60, wy + 86, "弱到强：PGR = (弱教强 − 弱) ÷ (强上限 − 弱)（数值示意）", INK, 11.5)
weak, w2s, strong = 60, 80, 90
for i, (nm, v, col) in enumerate([("弱监督者", weak, GRAY), ("弱教强", w2s, BLUE), ("强模型上限", strong, GREEN)]):
    yy = wy + 100 + i * 24
    N(140, yy + 13, nm, INK, 10.5, "end")
    f.rect(146, yy, v * 4, 18, col, "none", 0, 3, op=0.85)
    N(152 + v * 4, yy + 13, str(v), col, 10.5, weight="bold")
N(560, wy + 136, f"PGR = (80 − 60) / (90 − 60) = {(w2s - weak) / (strong - weak):.2f}", BLUE, 12, weight="bold")
N(560, wy + 158, "GPT-2 级监督 GPT-4 级：恢复相当比例；奖励建模任务上 PGR 最低", MUTED, 10.5)
y = y0 + H7 + 20

y = lineage_panel(f, y, "PO2", "⑧")
finish(f, y, "PO2", f"账本：LoRA r=16 每个 4,096² 矩阵 +{lp:,}（{lp / d / k_ * 100:.2f}%）· Adapter 约 3.6% · IA3 约 LoRA 的 1/10 · "
       f"NF4 误差 {e_nf4:.3f} vs INT4 {e_int4:.3f}（本例算得）· 双重量化 {bits_q:g} → {bits_dq:.2f} 位 · 65B 底座约 {qb:.1f} GB（估算）· "
       f"PiSSA 前 2 个方向占 W 能量 {en[:2].sum() * 100:.1f}%（玩具）· rsLoRA：α/r 下 r=64 训后 {lr64:.2f}、α/√r 下 {curves[('sqrt', 64)][-1]:.3f}（numpy 训练）· "
       f"LoRA+ B 8× · LoRA lr ≈ 全参 10× · SFT r 32–256 / RL r 1–16 · DPO β=0.1、lr 1e-7~5e-7、本例 loss {loss:.3f} · "
       f"15% 错标均衡：DPO Δr {math.log(0.85 / 0.15):.2f}、IPO {0.5 * 0.7:.2f} · SimPO γ 0.5–1.0 · KTO λ 1.33/1.0 · 迭代 ≈ 80% RL 收益 · XSTest 250+200 · "
       "UltraFeedback 64k；log 概率、回答长度、过优化与位移曲线、坐标点、PGR 数值为示意")

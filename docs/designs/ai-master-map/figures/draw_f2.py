"""F2 Scaling Law 与数值格式（F.3 / F.4）。数字照抄 map.json；IsoFLOP / 推理最优 / 数据受限曲线用公开拟合式现算
（Chinchilla 法 3 的 Besiroglu 2024 复核参数、Muennighoff 2023 的 R*≈15.4），量化误差用 numpy + ml_dtypes 现算；µP 曲线、涌现曲线标“示意”。"""
import math
import sys
from pathlib import Path

import ml_dtypes as md
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("F2", "贯穿例子：约 6×10²³ FLOPs 造多大模型、训多少 token；再把同一块权重（含 30× 离群值）存成 8 种低比特格式")
y = graph_panel(
    f, y, "F2", "① 图谱：先用幂律定 N 和 D，再把超参从小模型搬上去；落到硬件时，权重怎么存又是一层按块缩放的取舍",
    lanes=[("预测：算力 → loss → 能力", 0, 1), ("搬家：小模型超参上大模型", 1, 2), ("新维度：专家与后训练", 2, 3),
           ("落地：低比特怎么存", 3, 4)],
    pos={"F.3.7": (0, 0), "F.3.1": (0, 1), "F.3.2": (0, 2), "F.3.5": (0, 3),
         "F.3.3": (1, 1), "F.3.4": (1, 2),
         "F.3.8": (2, 0), "F.3.6": (2, 2),
         "F.4.1": (3, 1), "F.4.2": (3, 2), "F.4.3": (3, 3)},
    edges=[("F.3.7", "F.3.1", "两步预测的第一步", "use"), ("F.3.7", "F.3.8", "测试时算力改能力曲线", "evo"),
           ("F.3.1", "F.3.2", "算上推理 → 小模型", "evo"), ("F.3.2", "F.3.5", "过训练撞数据墙", "cause"),
           ("F.3.1", "F.3.3", "小模型实验要能外推", "use"), ("F.3.3", "F.3.4", "LR、batch 规模律", "evo"),
           ("F.3.4", "F.3.6", "多一个专家维度", "evo"), ("F.3.3", "F.4.1", "u-µP 利于低精度", "use"),
           ("F.4.1", "F.4.2", "整数 → 浮点", "evo"), ("F.4.2", "F.4.3", "块 scale 用 E4M3", "use")],
    cols=4, rows=4, row_gap=60, ids="F.3–F.4 · 11 个知识点")


def H(x, yy, s, col=INK, size=12, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=10.5, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.8, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, fill, st, size=10.5, col=INK, sw=1.0):
    f.rect(x, yy, w, h, fill, st, sw, 3)
    if s != "":
        f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", "bold", col, halo=False)


def polyline(pts, col, sw=2, dash=False):
    d = ' stroke-dasharray="6 4"' if dash else ""
    f.out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{col}" stroke-width="{sw}"{d}/>')


def vsep(x, y0_, y1_):
    f.line(x, y0_, x, y1_, "#D5DAE1", 1, dash=True)


def hsep(yy, x0=48, x1=1152):
    f.line(x0, yy, x1, yy, "#D5DAE1", 1, dash=True)


def frame(x0, y0_, w, h, xlo, xhi, ylo, yhi, logx=True, logy=True):
    tx = (lambda v: math.log10(v)) if logx else (lambda v: v)
    ty = (lambda v: math.log10(v)) if logy else (lambda v: v)
    fx = lambda v: x0 + w * (tx(v) - xlo) / (xhi - xlo)  # noqa: E731
    fy = lambda v: y0_ + h - h * (ty(v) - ylo) / (yhi - ylo)  # noqa: E731
    f.rect(x0, y0_, w, h, "#FFFFFF", "#C3C9D3", 1)
    return fx, fy


# ================= ② Scaling 曲线族 =================
E_, A_, B_, al, be = 1.8172, 482.01, 2085.43, 0.3478, 0.3658
Lf = lambda n, d: E_ + A_ / n ** al + B_ / d ** be  # noqa: E731
C0 = 5.88e23
H2 = 1050
y0 = y
c = f.section(y, H2, "② Scaling 曲线族：同一条 IsoFLOP 曲线上 Chinchilla 在谷底，Gopher 太大，8B 太小但推理便宜",
              "F.3.1 · F.3.2 · F.3.5")
H(60, c + 8, "a. 原理：固定算力 C = 6ND，扫 N，loss 是一条 U 形曲线；谷底连起来就是 N_{opt}(C)（拟合式现算）")
N(60, c + 26, "L(N, D) = E + A/N^{α} + B/D^{β}（Besiroglu 2024 复核 Chinchilla 法 3）", MUTED, 10)
N(440, c + 26, "E = 1.82、A = 482、B = 2,085、α = 0.348、β = 0.366", MUTED, 10)
PX0, PY0, PW, PH = 110, c + 44, 520, 300
fx, fy = frame(PX0, PY0, PW, PH, 8.5, 12.5, 1.86, 2.6, True, False)
for e in (9, 10, 11, 12):
    N(fx(10 ** e), PY0 + PH + 15, ["1B", "10B", "100B", "1T"][e - 9], MUTED, 10, "middle")
for v in (2.0, 2.2, 2.4, 2.6):
    f.line(PX0, fy(v), PX0 + PW, fy(v), "#EEF0F3", 0.8)
    N(PX0 - 6, fy(v) + 4, f"{v:.1f}", MUTED, 10, "end")
N(PX0 + PW / 2, PY0 + PH + 32, "参数 N（对数）", MUTED, 10.5, "middle", "bold")
N(PX0 - 40, PY0 + PH / 2, "loss", MUTED, 10.5, "middle", "bold")
Cs = [(1e21, "10^{21}"), (1e22, "10^{22}"), (1e23, "10^{23}"), (C0, "5.9×10^{23}"), (1e25, "10^{25}")]
Ns = np.logspace(8.5, 12.5, 300)
opts = []
for k, (C, lab) in enumerate(Cs):
    Ls = Lf(Ns, C / 6 / Ns)
    ok = (Ls < 2.6)
    col = ORANGE if C == C0 else "#9DB4CF"
    poly([(fx(n), fy(v)) for n, v in zip(Ns[ok], Ls[ok])], col, 2.4 if C == C0 else 1.4)
    i = int(Ls.argmin())
    opts.append((Ns[i], Ls[i]))
    f.dot(fx(Ns[i]), fy(Ls[i]), 3.5, col, col)
    if C != C0:
        N(fx(Ns[i]), fy(Ls[i]) - 9, f"C={lab}", "#5B7FA8", 9.5, "middle", "bold")
    else:
        N(fx(Ns[i]) + 60, fy(Ls[i]) - 34, f"C={lab}", ORANGE, 10, "middle", "bold")
poly([(fx(n), fy(v)) for n, v in opts], GREEN, 1.4, dash=True)
iN = opts[3][0]
for nm, n, col, dx, dy_, anc in [("Chinchilla 70B", 70e9, GREEN, -40, 26, "middle"), ("Gopher 280B", 280e9, RED, 6, -8, "start"),
                                 ("8B × 12T（Llama 式）", 8e9, PURPLE, -6, -8, "end")]:
    v = Lf(n, C0 / 6 / n)
    f.dot(fx(n), fy(v), 6, col, col)
    H(fx(n) + dx, fy(v) + dy_, f"{nm} → {v:.3f}", col, 10, anc)
gx = 660
vsep(gx - 18, c + 40, c + 380)
H(gx, c + 52, f"同为 5.9×10^{{23}} FLOPs（谷底 N = {iN / 1e9:.0f}B）", INK, 11.5)
for k, (nm, n, col) in enumerate([("Gopher 280B", 280e9, RED), ("Chinchilla 70B", 70e9, GREEN), ("8B 过训练", 8e9, PURPLE)]):
    d_ = C0 / 6 / n
    v = Lf(n, d_)
    yy = c + 68 + k * 52
    H(gx, yy + 12, f"{nm}：D = {d_ / 1e12:.2f}T（{(f'{d_ / n:.1f}' if d_ / n < 10 else f'{d_ / n:,.0f}')} token/参数）", col, 10.5)
    f.rect(gx, yy + 20, 2 * n / 1e9 * 0.5, 12, col, "none", 0, 2, op=0.8)
    N(gx + 2 * n / 1e9 * 0.5 + 6, yy + 31, f"推理 {2 * n / 1e9:.0f} GFLOP/token · loss {v:.3f}", col, 10, weight="bold")
f.verdict(gx, c + 238, True, "Chinchilla 70B/1.4T 超过 280B 的 Gopher：约 20 token/参数", 10.5)
f.verdict(gx, c + 260, False, "Kaplan 偏向 N：没按 token 数调 LR 衰减长度、没计嵌入", 10.5)
f.verdict(gx, c + 282, True, "LLaMA-7B 训 1T（≈143/参数），Llama 3 8B 训 15T（≈1,875）", 10.5)
N(gx, c + 304, "scaling 实验要固定 tokenizer、配比和超参协议，否则斜率不可比", MUTED, 10)
N(gx, c + 322, "WSD：从同一稳定段分叉退火，一次跑出多个 D 的终点 loss", MUTED, 10)

# b. N_opt vs C 三条律
by = c + 404
hsep(by - 12)
H(60, by + 4, "b. 同一起点（10^{21} 时 N_{opt}）出发的两条律：Kaplan 指数 0.73 一路长到 Gopher 的尺寸")
QX0, QY0, QW, QH = 110, by + 22, 440, 250
qx, qy = frame(QX0, QY0, QW, QH, 21, 25, 9, 12.3)
for e in (21, 22, 23, 24, 25):
    N(qx(10 ** e), QY0 + QH + 15, f"10^{{{e}}}", MUTED, 9.5, "middle")
for e, lab in [(9, "1B"), (10, "10B"), (11, "100B"), (12, "1T")]:
    f.line(QX0, qy(10 ** e), QX0 + QW, qy(10 ** e), "#EEF0F3", 0.8)
    N(QX0 - 6, qy(10 ** e) + 4, lab, MUTED, 9.5, "end")
N(QX0 + QW / 2, QY0 + QH + 30, "训练算力 C（FLOPs，对数）", MUTED, 10, "middle", "bold")
Cg = np.logspace(21, 25, 40)
laws = [("Kaplan：N ∝ C^{0.73}", 0.73, RED, True), ("Chinchilla：N ∝ C^{0.5}", 0.5, GREEN, False)]
Gk = (al * A_ / (be * B_)) ** (1 / (al + be))
nfit = lambda cc: Gk * (cc / 6) ** (be / (al + be))  # noqa: E731
N1 = nfit(1e21)
lawf = [lambda cc: N1 * (cc / 1e21) ** 0.73, nfit]
laws[1] = (f"Chinchilla（a 的谷底拟合）：N ∝ C^{{{be / (al + be):.2f}}}", 0.51, GREEN, False)
for (nm, ex, col, dash), fn in zip(laws, lawf):
    poly([(qx(cc), qy(fn(cc))) for cc in Cg if 1e9 <= fn(cc) <= 2e12], col, 2, dash)
f.dot(qx(1e21), qy(N1), 4.5, INK, INK)
H(qx(1e21) + 6, qy(N1) + 16, f"起点 {N1 / 1e9:.1f}B", INK, 9.5)
kN = lawf[0](C0)
f.dot(qx(C0), qy(kN), 4, RED, RED)
H(qx(C0) + 8, qy(kN) + 4, f"Kaplan 律 → {kN / 1e9:.0f}B", RED, 9.5)
f.dot(qx(C0), qy(70e9), 5.5, GREEN, GREEN)
H(qx(C0) + 8, qy(70e9) + 16, "Chinchilla 70B", GREEN, 10)
f.dot(qx(C0), qy(280e9), 5.5, "#fff", RED, 2)
H(qx(C0) - 8, qy(280e9) - 8, "Gopher 280B", RED, 10, "end")
H(QX0 + 10, QY0 + 18, laws[0][0], RED, 10)
H(QX0 + 10, QY0 + 36, laws[1][0], GREEN, 10)
N(QX0, QY0 + QH + 50, "算力 ×10：Kaplan N ×5.4、D ×1.9；Chinchilla N、D 各 ×3.2", INK, 10.5, weight="bold")

# c. 推理最优
RX = 640
vsep(RX - 20, by + 14, by + 330)
Lstar = Lf(70e9, 1.4e12)
H(RX, by + 30, f"c. 推理最优：同一目标 loss {Lstar:.3f}，总成本 = 训练 6ND + 推理 2N·D_{{inf}}", INK, 11)
RW, RHh = 430, 200
RY0 = by + 44
Nn = np.logspace(9.5, 12, 300)
den = Lstar - E_ - A_ / Nn ** al
okm = den > 0
Dd = (B_ / den[okm]) ** (1 / be)
Nn = Nn[okm]
rx, ry = frame(RX + 40, RY0, RW, RHh, 9.5, 12, 23.5, 25.5)
for e, lab in [(10, "10B"), (11, "100B"), (12, "1T")]:
    N(rx(10 ** e), RY0 + RHh + 15, lab, MUTED, 9.5, "middle")
for e in (24, 25):
    f.line(RX + 40, ry(10 ** e), RX + 40 + RW, ry(10 ** e), "#EEF0F3", 0.8)
    N(RX + 34, ry(10 ** e) + 4, f"10^{{{e}}}", MUTED, 9.5, "end")
N(RX + 40 + RW / 2, RY0 + RHh + 30, "参数 N（沿等 loss 曲线走，N 小就得多训 D）", MUTED, 10, "middle")
mins = []
for k, (Dinf, lab, col) in enumerate([(0, "只算训练", GREEN), (2e12, "推理 2T token", ORANGE), (2e13, "推理 20T token", RED)]):
    tot = 6 * Nn * Dd + 2 * Nn * Dinf
    m = tot < 10 ** 25.5
    poly([(rx(n), ry(t)) for n, t in zip(Nn[m], tot[m])], col, 2)
    i = int(tot.argmin())
    mins.append((Nn[i], Dd[i], tot[i]))
    f.dot(rx(Nn[i]), ry(tot[i]), 5, col, col)
    f.line(RX + 190, RY0 + 14 + k * 16, RX + 210, RY0 + 14 + k * 16, col, 2)
    H(RX + 216, RY0 + 18 + k * 16, f"{lab}：最优 {Nn[i] / 1e9:.0f}B × {Dd[i] / 1e12:.1f}T", col, 9.5)
N(RX, by + 300, f"推理量越大，最优点越往小模型、多 token 移（{mins[0][0] / 1e9:.0f}B → {mins[2][0] / 1e9:.0f}B；算得）", RED, 10.5, weight="bold")
N(RX, by + 318, "Sardana 2023：请求 ≳10^{9} 次时显著小于 Chinchilla 点；过训练区仍可外推（Gadre 2024）", MUTED, 10)

# d. 数据受限
dy = by + 350
hsep(dy - 8)
H(60, dy + 10, "d. 数据不够时重复：有效数据 D′ = U + U·R*·(1 − e^{−R/R*})")
N(560, dy + 10, "R = 遍数 − 1，R* ≈ 15.4（Muennighoff 2023 拟合）", MUTED, 10)
DX0, DY0, DW, DH = 110, dy + 26, 440, 170
dx_, dy2 = frame(DX0, DY0, DW, DH, 0, 40, 0, 40, False, False)
ep = np.linspace(1, 40, 80)
Dp = 1 + 15.4 * (1 - np.exp(-(ep - 1) / 15.4))
poly([(dx_(e), dy2(e)) for e in ep], GRAY, 1.4, True)
poly([(dx_(e), dy2(v)) for e, v in zip(ep, Dp)], BLUE, 2.2)
for e in (4, 16, 40):
    v = 1 + 15.4 * (1 - math.exp(-(e - 1) / 15.4))
    f.dot(dx_(e), dy2(v), 4.5, BLUE, BLUE)
    H(dx_(e) + (10 if e < 40 else -6), dy2(v) + 16, f"{e} 遍 → {v:.1f}（{v / e * 100:.0f}%）", GREEN if e == 4 else (ORANGE if e == 16 else RED), 9.5, "start" if e < 40 else "end")
for e in (0, 10, 20, 30, 40):
    N(dx_(e), DY0 + DH + 14, f"{e}", MUTED, 9.5, "middle")
    N(DX0 - 6, dy2(e) + 4, f"{e}", MUTED, 9.5, "end")
N(dx_(22), dy2(26), "全新数据：D′ = 遍数", GRAY, 10, weight="bold")
N(DX0 + DW, DY0 + DH + 28, "训练遍数（epoch）", MUTED, 9.5, "end")
N(DX0 - 40, DY0 + DH / 2, "D′/U", MUTED, 10, "middle", "bold")
SX = 640
vsep(SX - 20, dy + 20, dy + 220)
f.verdict(SX, dy + 40, True, "≤ 4 遍：几乎等于新数据", 11)
f.verdict(SX, dy + 64, False, "≳ 16 遍：每多一遍的价值迅速趋零", 11)
H(SX, dy + 100, "破墙的三条路", INK, 11)
f.chain(SX, dy + 112, ["教科书式合成（Phi-1）", "网页改写扩量", "混代码 / 放宽过滤"], BLUE, 20, 10)
N(SX, dy + 160, "推理最优把 D 推得更大 → 更早撞上数据墙（F.3.2 → F.3.5）", RED, 10.5, weight="bold")
y = y0 + H2 + 20

# ================= ③ 超参迁移 =================
H3 = 400
y0 = y
y = f.section(y, H3, "③ 超参从小模型搬到大模型：µP 让最优 LR 不随宽度漂；或把最优 LR、batch 拟合成算力的幂律", "F.3.3 · F.3.4")
GX, GY, GW, GH = 80, y + 34, 240, 150


def lrcurve(x0, title, shift, ok):
    f.text(x0, GY - 14, title, 11.5, "start", "bold", GREEN if ok else RED)
    f.rect(x0, GY, GW, GH, "#FFFFFF", "#C3C9D3", 1)
    for k, (w, c) in enumerate([("宽 256", "#9DC3E6"), ("宽 1,024", BLUE), ("宽 4,096", "#1F4E79")]):
        opt = 0.5 - (k * shift)
        base = GY + GH - 50 + k * 16
        pts = [(x0 + GW * t, base - 110 * (t - opt) ** 2 * 3.2) for t in [i / 40 for i in range(41)]]
        pts = [(a, max(b, GY + 2)) for a, b in pts]
        polyline(pts, c, 1.8)
        mx_ = x0 + GW * opt
        f.dot(mx_, base, 3.5, c, c)
        f.text(x0 + GW + 6, GY + GH - 46 + k * 16, w, 9.5, "start", "bold", c)
    f.text(x0 + GW / 2, GY + GH + 14, "学习率（对数）", 10, "middle", "normal", MUTED)
    f.text(x0 - 6, GY + GH / 2, "loss", 10, "end", "normal", MUTED)


lrcurve(GX, "标准参数化 SP：越宽最优 LR 越小，要重调", 0.16, False)
lrcurve(GX + 330, "µP：三条曲线最低点对齐，直接搬", 0.0, True)
f.line(GX + 330 + GW * 0.5, GY, GX + 330 + GW * 0.5, GY + GH, GREEN, 1, dash=True)
f.text(GX, GY + GH + 40, "µP 三件套：隐藏层 Adam LR ∝ 1/width · 输出 logits × 1/width · 注意力用 1/d 不用 1/√d（曲线示意）", 10.5, "start", "bold")
f.chain(GX, GY + GH + 54, ["40M 代理模型搜参", "零调参搬到 GPT-3 6.7B", "只花预训练算力 7%", "比原超参更好"], GREEN, size=10.5)
f.text(GX, GY + GH + 104, "深度方向：Depth-µP 残差分支 × 1/√L", 10.5, "start", "normal", MUTED)
f.text(GX, GY + GH + 122, "Muon：更新乘 0.2·√max(A,B)（7,168×5,120 → 16.9）对齐 AdamW 的 RMS → 复用 Adam 超参", 10.5, "start", "normal", MUTED)

SX = 760
f.line(SX - 14, y - 4, SX - 14, y0 + H3 - 14, "#D5DAE1", 1, dash=True)
f.text(SX, y + 6, "DeepSeek LLM 拟合：η = 0.3118·C^{−0.125}，B = 0.2920·C^{0.3271}", 11, "start", "bold")
rows = [(1e20, "10^{20}"), (1e22, "10^{22}"), (1e24, "10^{24}")]
for k, (C, lab) in enumerate(rows):
    eta, B = 0.3118 * C ** -0.125, 0.2920 * C ** 0.3271
    yy = y + 26 + k * 40
    f.text(SX + 50, yy + 16, f"C = {lab}", 10.5, "end", "bold")
    f.rect(SX + 58, yy + 2, eta / 1e-3 * 120, 14, ORANGE, "none", 0, 2)
    f.text(SX + 62 + eta / 1e-3 * 120, yy + 13, f"η {eta:.1e}".replace("e-0", "e−"), 9.5, "start", "bold", ORANGE)
    f.rect(SX + 58, yy + 18, B / 2.1e7 * 200, 12, BLUE, "none", 0, 2)
    f.text(SX + 62 + B / 2.1e7 * 200, yy + 28, f"B {B / 1e6:.1f}M token", 9.5, "start", "bold", BLUE)
f.text(SX, y + 152, "算力越大：最优 LR 越小、batch 越大（7B / 67B 验证）", 10.5, "start", "bold", DARK)

cy0 = y + 176
f.text(SX, cy0, "临界 batch B_{crit} ≈ tr(Σ) / |G|^{2}（示意）", 11.5, "start", "bold")
for k, (nm, g, B) in enumerate([("训练早期", 50, "≈100"), ("后期 loss 更低", 12, "≈2,500")]):
    cx = SX + 60 + k * 190
    cyy = cy0 + 70
    import random
    random.seed(3 + k)
    for _ in range(26):
        f.dot(cx + random.gauss(0, 14), cyy + random.gauss(0, 14), 2, "#C3C9D3", GRAY, 0.6)
    f.arrow(cx, cyy, cx + g, cyy - g * 0.4, RED, 2)
    f.text(cx, cyy + 48, nm, 10.5, "middle", "bold")
    f.text(cx, cyy + 64, f"|G| {'大' if k == 0 else '小'} → B_{{crit}} {B}", 10, "middle", "bold", RED if k == 0 else GREEN)
f.text(SX, cy0 + 150, "灰点 = 单样本梯度噪声；所以早期小 batch、后期 ramp up", 10, "start", "normal", MUTED)
y = y0 + H3 + 20

# ================= ④ 涌现 / MoE / 测试时 =================
H4 = 380
y0 = y
y = f.section(y, H4, "④ 涌现多是度量造成的阶跃；MoE 把专家切细、只激活 2.4%；算力继续流向 RL 和推理时思考", "F.3.6 · F.3.7 · F.3.8")
EX, EY, EW, EH = 80, y + 30, 340, 170
f.text(EX - 20, y + 6, "同一模型族：每 token 对的概率 p 平滑上升（示意）", 11.5, "start", "bold")
f.rect(EX, EY, EW, EH, "#FFFFFF", "#C3C9D3", 1)


def sig(t):
    return 1 / (1 + math.exp(-t))


ps = [(i / 60, sig((i / 60 - 0.45) * 9)) for i in range(61)]
polyline([(EX + EW * t, EY + EH - EH * p) for t, p in ps], BLUE, 2)
polyline([(EX + EW * t, EY + EH - EH * p ** 10) for t, p in ps], RED, 2.2)
f.rect(EX + EW * 0.55, EY, EW * 0.2, EH, RED, "none", 0, 0, op=0.08)
f.text(EX + EW * 0.65, EY + EH + 14, "10^{22}–10^{23} FLOPs", 9.5, "middle", "bold", RED)
f.text(EX + 8, EY + EH + 30, "训练算力（对数）→", 10, "start", "normal", MUTED)
f.text(EX + EW * 0.35, EY + EH * 0.42, "对数似然 / 每 token 正确率 p", 10, "end", "bold", BLUE)
f.text(EX + EW * 0.92, EY + EH * 0.25, "精确匹配 p^{10}", 10, "end", "bold", RED)
f.text(EX - 20, EY + EH + 52, "答案 10 个 token 全对才算对 = p^{10}", 10.5, "start", "normal", MUTED)
f.text(EX - 20, EY + EH + 70, "p 从 0.7 到 0.9：精确匹配 0.03 → 0.35，像突然会了", 10.5, "start", "bold", RED)
f.text(EX - 20, EY + EH + 90, "Wei 2022 列 137 个涌现能力；换连续度量多数变平滑", 10.5, "start", "normal", MUTED)
f.text(EX - 20, EY + EH + 108, "预测下游两步：算力 → loss → 准确率 sigmoid", 10.5, "start", "bold", DARK)

MX = 500
f.line(MX - 14, y - 4, MX - 14, y0 + H4 - 14, "#D5DAE1", 1, dash=True)
f.text(MX, y + 6, "M4：384 个 routed 专家选 4 个 + 1 个 shared", 11.5, "start", "bold")
for i in range(384):
    r_, c_ = divmod(i, 32)
    hot = i in (37, 118, 205, 330)
    f.rect(MX + c_ * 10, y + 22 + r_ * 10, 8, 8, ORANGE if hot else "#E7EAEF", RED if hot else "#D5DAE1", 1.2 if hot else 0.5, 1)
f.rect(MX + 330, y + 22, 26, 116, KIND["ffn"][0], BLUE, 1.4, 3)
f.text(MX + 343, y + 84, "S", 11, "middle", "bold", BLUE)
f.text(MX, y + 160, "激活 / 总参 ≈ 66B / 2.74T ≈ 2.4%", 11, "start", "bold", ORANGE)
f.text(MX, y + 180, "细粒度：同宽度切成 G 份小专家，最优 G 随算力变大（常见 ≥8）", 10, "start", "normal", MUTED)
f.text(MX, y + 198, "专家数收益对数线性，模型越大越递减", 10, "start", "normal", MUTED)
for k, (g, n) in enumerate([(1, 1), (8, 8)]):
    yy = y + 216 + k * 30
    f.text(MX, yy + 14, f"G={g}", 10.5, "start", "bold", GREEN if k else GRAY)
    for j in range(n):
        w = 160 / n
        f.rect(MX + 40 + j * w, yy, w - 2, 18, KIND["ffn"][0] if k else "#E7EAEF", BLUE if k else GRAY, 1, 2)
    f.text(MX + 210, yy + 14, "1 个大专家" if not k else "8 个小专家，组合多 8 倍", 10, "start", "normal", MUTED)

TX = 900
f.line(TX - 14, y - 4, TX - 14, y0 + H4 - 14, "#D5DAE1", 1, dash=True)
f.text(TX, y + 6, "测试时算力：按难度分配", 11.5, "start", "bold")
for k, (nm, v, c) in enumerate([("best-of-N", 4, GRAY), ("自适应分配", 1, GREEN)]):
    yy = y + 24 + k * 34
    f.text(TX, yy + 14, nm, 10.5, "start", "bold", c)
    f.rect(TX + 76, yy + 2, v * 40, 16, c, "none", 0, 3)
    f.text(TX + 80 + v * 40, yy + 15, f"{v}×", 10.5, "start", "bold", c)
f.text(TX, y + 106, "同准确率省约 4×；部分题", 10.5, "start", "normal", MUTED)
f.text(TX, y + 122, "等价 14× 更大的模型", 10.5, "start", "bold", GREEN)
f.text(TX, y + 160, "后训练算力（占预训练）", 11.5, "start", "bold")
f.stacked(TX, y + 172, 230, 22, [(100, "#C3C9D3", "预训练"), (20, ORANGE, "mid"), (21, RED, "RL")], show_pct=False)
f.text(TX, y + 214, "M4：mid 20% + RL 21%，RL 未饱和", 10.5, "start", "bold", RED)
f.text(TX, y + 232, "RL 算力与思维长度一起涨，", 10.5, "start", "normal", MUTED)
f.text(TX, y + 248, "准确率对数线性上升（R1）", 10.5, "start", "normal", MUTED)
y = y0 + H4 + 20

# ================= ⑤ 低比特怎么存 =================
H5 = 1090
y0 = y
y = f.section(y, H5, "⑤ 低比特格式族：同一块权重存成 8 种格式，误差差 30 倍；整数靠细粒度 scale，浮点靠对数码点", "F.4.1 · F.4.2 · F.4.3")
row = [0.08, -0.12, 0.05, 0.10, -0.07, 3.0, 0.11, -0.09]
f.text(60, y + 6, "a. 原理：q = round(x/s)，s = max|x|/7；玩具 8 个权重，第 6 个是 30× 离群值", 12, "start", "bold")
QX = 200


def qrow(yy, label, vals, hot=(), kind="gray", col=INK, fmt="{:g}"):
    f.text(QX - 10, yy + 16, label, 10.5, "end", "bold", col)
    for i, v in enumerate(vals):
        cell(QX + i * 50, yy, 46, 24, fmt.format(v) if not isinstance(v, str) else v, KIND[kind][0], RED if i in hot else KIND[kind][1], 10)


qrow(y + 20, "原值 x", row, hot={5}, kind="emb")
s_t = 3.0 / 7
qt = [round(x / s_t) for x in row]
qrow(y + 52, "整张量 s=3/7：q", qt, hot={i for i in range(8) if i != 5}, kind="gray", col=RED)
g1 = row[:4]
s1 = max(map(abs, g1)) / 7
qg = [round(x / s1) for x in g1] + [round(x / s_t) for x in row[4:]]
qrow(y + 84, "分组 g=4：q", qg, hot={4, 6, 7}, kind="idx", col=GREEN)
f.text(QX + 410, y + 68, "7 个正常值全变 0", 10.5, "start", "bold", RED)
f.text(QX + 410, y + 92, f"组 1：s={s1:.4f}，4 个值保住", 10.5, "start", "bold", GREEN)
f.text(QX + 410, y + 108, "组 2 仍被离群值拖累", 10, "start", "normal", RED)
f.text(60, y + 132, "s = max|x| / (2^{b−1}−1)，还原 x ≈ s·q；实际 g = 128，每组 1 个 FP16 scale → 4.125 bit", 10.5, "start", "normal", MUTED)

gy = y + 156
hsep(gy - 12)
H(60, gy + 6, "b. 码点长什么样：都缩放到最大值 = 1 后，在同一根 [0, 1] 轴上的非负码点")
GX0, GW = 150, 420
grids = [("INT4", np.arange(8) / 7, BLUE, "均匀"), ("NF4", np.array([0, 0.0796, 0.1609, 0.2461, 0.3379, 0.4407, 0.5626, 0.7230, 1.0]), PURPLE,
                                                   "正态分位：0 附近密"),
         ("FP4 E2M1", np.array([0, 0.5, 1, 1.5, 2, 3, 4, 6]) / 6, ORANGE, "对数：越大越稀"),
         ("FP8 E4M3", np.unique(np.abs(np.arange(256, dtype=np.uint8).view(md.float8_e4m3fn).astype(float)))[:-1] / 448, GREEN, "127 个码，挤在小值端")]
wx = np.abs(np.random.default_rng(5).normal(0, 1, 4000))
wx = wx[wx < 3] / 3
hist, edg = np.histogram(wx, bins=30, range=(0, 1))
for hv, e0 in zip(hist, edg[:-1]):
    hh = hv / hist.max() * 26
    f.rect(GX0 + e0 * GW, gy + 46 - hh, GW / 30 - 1, hh, "#D5DAE1", "none", 0, 0)
N(GX0 + GW + 8, gy + 40, "灰 = 正态权重的 |w| 分布", MUTED, 9.5)
for k, (nm, g_, col, note) in enumerate(grids):
    yy = gy + 66 + k * 34
    H(GX0 - 10, yy + 4, nm, col, 10.5, "end")
    f.line(GX0, yy, GX0 + GW, yy, "#C3C9D3")
    for v in g_[np.isfinite(g_)]:
        f.dot(GX0 + v * GW, yy, 2.2 if len(g_) > 20 else 3.6, col, col, 0.6)
    N(GX0 + GW + 8, yy + 4, note, col, 9.5, weight="bold")
for t in (0, 0.25, 0.5, 0.75, 1):
    N(GX0 + t * GW, gy + 210, f"{t:g}", MUTED, 9, "middle")
N(GX0, gy + 228, "NF4（QLoRA）按正态分位放 16 个码；FP 格式把码集中到小值端，天然扛离群值", MUTED, 10)

# c. 同一块权重，8 种存法
rng = np.random.default_rng(1)
Rr, Cc = 16, 256
Wq = rng.normal(0, 1, (Rr, Cc)) * np.exp(rng.normal(0, 0.6, Rr))[:, None] * 0.02
outl = [(3, 17), (9, 200)]
for r_, c_ in outl:
    Wq[r_, c_] = 30 * np.abs(Wq[r_]).max()
msk = np.ones_like(Wq, bool)
for r_, c_ in outl:
    msk[r_, c_] = False
E2 = np.array([0, 0.5, 1, 1.5, 2, 3, 4, 6])
NF4 = np.array([-1, -0.6962, -0.5251, -0.3949, -0.2844, -0.1848, -0.0911, 0, 0.0796, 0.1609, 0.2461, 0.3379, 0.4407, 0.5626, 0.7230, 1.0])


def iq(x, b, s):
    return np.clip(np.round(x / s), -(2 ** (b - 1) - 1), 2 ** (b - 1) - 1) * s


def by_group(x, g, fn):
    return np.vstack([fn(r) for r in x.reshape(-1, g)]).reshape(x.shape)


def e2m1(v):
    a = np.abs(v)
    return np.sign(v) * E2[np.abs(a[..., None] - E2).argmin(-1)]


def mxq(r):
    s = 2.0 ** (np.floor(np.log2(np.abs(r).max())) - 2)
    return e2m1(np.clip(r / s, -6, 6)) * s


gt = np.abs(Wq).max() / (6 * 448)


def nvq(r):
    s = float(np.array(np.abs(r).max() / (6 * gt)).astype(md.float8_e4m3fn)) * gt
    return e2m1(np.clip(r / s, -6, 6)) * s


def rel(Q):
    return float(np.sqrt(((Q - Wq)[msk] ** 2).mean()) / np.sqrt((Wq[msk] ** 2).mean()))


amax = np.abs(Wq).max()
schemes = [("INT8 整张量", 8, rel(iq(Wq, 8, amax / 127)), "1 个 scale"),
           ("FP8 E4M3 整张量", 8, rel((Wq / (amax / 448)).astype(md.float8_e4m3fn).astype(float) * (amax / 448)), "1 个 scale"),
           ("INT4 整张量", 4, rel(iq(Wq, 4, amax / 7)), "1 个 scale"),
           ("INT4 每通道", 4.06, rel(np.vstack([iq(r, 4, np.abs(r).max() / 7) for r in Wq])), "每行 1 个"),
           ("INT4 g = 128", 4.125, rel(by_group(Wq, 128, lambda r: iq(r, 4, np.abs(r).max() / 7))), "每 128 个 FP16"),
           ("NF4 g = 64", 4.25, rel(by_group(Wq, 64, lambda r: NF4[np.abs(r[:, None] / np.abs(r).max() - NF4).argmin(1)] * np.abs(r).max())), "每 64 个"),
           ("MXFP4", 4.25, rel(by_group(Wq, 32, mxq)), "每 32 个 E8M0"),
           ("NVFP4", 4.5, rel(by_group(Wq, 16, nvq)), "每 16 个 E4M3")]
CX = 680
vsep(CX - 30, gy, gy + 240)
H(CX, gy + 6, "c. 同一块 16×256 权重（行尺度不一、2 个 30× 离群值），8 种存法的误差（算得）")
N(CX, gy + 24, "相对 RMSE 只算正常值；条长对数；右侧 = 每元素比特 · scale 粒度", MUTED, 9.5)
BX0, BW = CX + 108, 170
bl = lambda v: BX0 + BW * (math.log10(v * 100) - 0) / 2  # noqa: E731
for v in (1, 10, 100):
    f.line(bl(v / 100), gy + 34, bl(v / 100), gy + 40 + 8 * 24, "#EEF0F3", 0.8)
    N(bl(v / 100), gy + 52 + 8 * 24, f"{v}%", MUTED, 9, "middle")
for k, (nm, bits, err, gran) in enumerate(schemes):
    yy = gy + 40 + k * 24
    col = RED if err > 0.5 else (ORANGE if err > 0.2 else (GREEN if err < 0.13 else BLUE))
    N(BX0 - 8, yy + 13, nm, INK, 10, "end", "bold")
    f.rect(BX0, yy + 2, max(bl(err) - BX0, 2), 15, col, "none", 0, 2, op=0.85)
    H(bl(err) + 4, yy + 14, f"{err * 100:.1f}%", col, 9.5)
    N(BX0 + BW + 46, yy + 14, f"{bits:g} bit · {gran}", MUTED, 9.5)
f.verdict(CX, gy + 260, False, "INT4 整张量：离群值把 s 撑大，正常值全舍成 0", 10)
f.verdict(CX, gy + 278, True, f"FP8 整张量就 {schemes[1][2] * 100:.1f}%：浮点码天生对数分布（map：RMS=1 随机阵约 2.6%）", 10)

fy = gy + 300
hsep(fy - 12)
f.text(60, fy + 6, "d. FP8 两种编码：[1, 2) 里的格点间距", 12, "start", "bold")
f.numberline(80, fy + 56, 460, 1.0, 2.0, 0.125, [(1.34, 1.375)], "E4M3：间距 0.125，最大相对误差 6.25%，最大值 448 → 前向权重 / 激活", BLUE, tick_labels=False)
f.numberline(80, fy + 118, 460, 1.0, 2.0, 0.25, [(1.34, 1.25)], "E5M2：间距 0.25，最大相对误差 12.5%，最大值 57,344 → 反向梯度", PURPLE, tick_labels=True)
f.text(600, fy + 6, "动态范围（log₂ 轴）", 12, "start", "bold")
lx0, lw = 620, 480


def l2(v):
    return lx0 + lw * (math.log2(v) + 17) / 34


for nm, lo, hi, c, yy in [("E4M3", 2 ** -9, 448, BLUE, fy + 30), ("E5M2", 2 ** -16, 57344, PURPLE, fy + 62)]:
    f.rect(l2(lo), yy, l2(hi) - l2(lo), 18, c, "none", 0, 3, op=0.75)
    f.text(l2(lo) - 6, yy + 14, nm, 10.5, "end", "bold", c)
    f.text(l2(hi) + 6, yy + 14, f"{hi:,}", 10, "start", "bold", c)
for e in (-16, -9, 0, 9, 16):
    f.text(l2(2 ** e), fy + 100, f"2^{{{e}}}", 9.5, "middle", "normal", MUTED)
f.text(600, fy + 128, "E4M3fn 没有 inf：不缩放超过 448 直接 NaN", 10.5, "start", "bold", RED)
f.text(600, fy + 146, "FP8 tensor core 峰值是 BF16 的 2 倍", 10.5, "start", "normal", MUTED)

py = fy + 186
f.line(48, py - 12, 1152, py - 12, "#D5DAE1", 1, dash=True)
f.text(60, py + 6, "e. FP4 E2M1 的 8 个非负码：块内先除 scale，再落到最近的码", 12, "start", "bold")
codes = [0, 0.5, 1, 1.5, 2, 3, 4, 6]
cx0, cw = 80, 70
f.line(cx0, py + 46, cx0 + 6 * cw, py + 46, GRAY, 1.2)
for c in codes:
    f.dot(cx0 + c * cw, py + 46, 5, ORANGE, ORANGE)
    f.text(cx0 + c * cw, py + 66, f"{c:g}", 10.5, "middle", "bold", ORANGE)
f.text(cx0 + 3 * cw, py + 84, "越往大越稀：4 和 6 之间没有码", 10, "middle", "normal", MUTED)
blk = [0.3, -0.9, 2.4, 1.1, -0.5, 0.7, -1.6, 0.15]


def fp4(v):
    return math.copysign(min(codes, key=lambda c: abs(c - abs(v))), v)


def e4m3(v):
    e = math.floor(math.log2(v))
    return round(v / 2 ** e * 8) / 8 * 2 ** e


s_mx = 2 ** math.ceil(math.log2(2.4 / 6))
s_nv = e4m3(2.4 / 6)
q_mx = [fp4(x / s_mx) * s_mx for x in blk]
q_nv = [fp4(x / s_nv) * s_nv for x in blk]
err = lambda q: math.sqrt(sum((a - b) ** 2 for a, b in zip(blk, q)) / sum(a * a for a in blk))
BX = 640
f.text(BX, py + 6, "同一块 8 个数（块最大 2.4），两种 FP4", 11, "start", "bold")
for r_, (nm, vals, col, kind) in enumerate([("原值", blk, INK, "emb"), (f"MXFP4 s=2^{{{int(math.log2(s_mx))}}}", q_mx, RED, "gray"),
                                            (f"NVFP4 s={s_nv:g}", q_nv, GREEN, "idx")]):
    yy = py + 18 + r_ * 30
    f.text(BX + 104, yy + 16, nm, 10, "end", "bold", col)
    for i, v in enumerate(vals):
        cell(BX + 110 + i * 50, yy, 46, 24, "2.4375" if v == 2.4375 else f"{v:.3g}", KIND[kind][0], RED if (i == 2 and r_ == 1) else KIND[kind][1], 9.5)
f.text(BX, py + 122, f"MXFP4：每 32 个 1 个 E8M0（2 的幂）：2.4/0.5=4.8 → 码 4 → 2.0（−17%）", 10, "start", "bold", RED)
f.text(BX, py + 138, f"块相对误差 {err(q_mx) * 100:.1f}%", 10, "start", "normal", RED)
f.text(BX, py + 160, f"NVFP4：每 16 个 1 个 E4M3（0.4 → {s_nv:g}）+ FP32 张量级 → 2.4375", 10, "start", "bold", GREEN)
f.text(BX, py + 176, f"块相对误差 {err(q_nv) * 100:.1f}%（玩具块，代码算）", 10, "start", "normal", GREEN)
f.text(60, py + 116, "每权重比特：INT4 g128 = 4.125 · MXFP4 = 4 + 8/32 = 4.25 · NVFP4 = 4 + 8/16 = 4.5", 10.5, "start", "bold", DARK)
f.text(60, py + 136, "M4：routed 专家用一维块 FP4、不加 Hadamard；部署时 lm_head、router、首尾层留高精度", 10.5, "start", "normal", MUTED)
iy = py + 206
hsep(iy - 12)
H(60, iy + 6, "f. 每一步对准前者一个弱点")
imp = [("per-channel 2018", "单 scale 被离群通道拉爆 → 每输出通道一个 scale", "INT8 权重成标配", BLUE),
       ("group-wise 2022", "INT4 每通道还不够 → 每 64/128 个一组（GPTQ / AWQ）", "约 4.125 bit/权重", BLUE),
       ("NF4 2023", "权重近似正态 → 按分位数放码 + 双重量化 scale", "QLoRA 4-bit 底座微调几乎无损", PURPLE),
       ("块缩放 FP8 2024", "per-tensor 长 CoT 掉点、延迟缩放滞后 → 激活 1×128、权重 128×128", "几乎无损、吞吐近 2×", GREEN),
       ("NVFP4 2025", "MXFP4 的 2 的幂 scale 浪费近 50% 范围 → E4M3 scale + 块长 16", "4-bit 精度最好的硬件格式", GREEN),
       ("M4 1D 块 2026", "2D 16×16 混入不同输出通道 → 反向 BF16 取反量化操作数，用 1D 块", "去掉 Hadamard", ORANGE)]
for k, (nm, what, eff, col_) in enumerate(imp):
    yy = iy + 18 + k * 26
    f.rect(60, yy, 150, 21, col_, "none", 0, 10, op=0.14)
    N(70, yy + 15, nm, col_, 10, weight="bold")
    N(222, yy + 15, what, INK, 10)
    N(1140, yy + 15, "→ " + eff, GREEN, 10, "end", "bold")
y = y0 + H5 + 20


y = lineage_panel(f, y, "F2", "⑥")
finish(f, y, "F2", f"账本：同算力谷底 {iN / 1e9:.0f}B，Chinchilla 每参数约 20 token · Kaplan 律从同一起点长到 {kN / 1e9:.0f}B · "
       f"推理 20T token 时最优降到 {mins[2][0] / 1e9:.0f}B · 重复 4 遍约等于新数据，16 遍起价值趋零 · µTransfer 只花 7% 算力 · "
       "涌现的 p^10 阶跃为示意 · M4 激活 2.4% · 测试时省 4 倍 · INT4 g128 为 4.125 bit · E4M3 误差 6.25%，E5M2 12.5% · "
       f"同一块权重：INT4 整张量 {schemes[2][2] * 100:.0f}%，NVFP4 {schemes[7][2] * 100:.1f}% · 块最大 2.4：MXFP4 存成 2.0，NVFP4 存成 2.4375；曲线与误差均为代码算得")

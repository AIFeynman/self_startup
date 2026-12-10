"""A1 Transformer 主干与注意力头（A.1 / A.2）。数字照抄 map.json；Norm 位置的残差范数与梯度、logit 上界、RoPE 顺序、激活离群值、
HC 乘积增益用 numpy 现算（玩具规模，标“模拟 / 算得”）；注意力热力图为示意。"""
import math
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("A1", "贯穿例子：minimind-3 的一个块（d = 768、8 个 Q 头 / 4 组 KV、d_{h} = 96），再放大到 M4 的 128 头 × 256 维")
y = graph_panel(
    f, y, "A1", "① 图谱：块的骨架定下残差流，稳定性靠 norm 与 logit 上界；注意力的 KV 再沿“头 / 宽 / 层”三个维度压小",
    lanes=[("块的骨架", 0, 1), ("稳住深层：norm、logit、残差", 1, 2), ("注意力头", 2, 3), ("KV 压缩", 3, 4)],
    pos={"A.1.1": (0, 0), "A.1.4": (0, 1), "A.1.6": (0, 2),
         "A.1.2": (1, 0), "A.1.3": (1, 1), "A.1.5": (1, 2),
         "A.2.1": (2, 0), "A.2.2": (2, 1), "A.2.5": (2, 2),
         "A.2.3": (3, 0), "A.2.4": (3, 1)},
    edges=[("A.1.1", "A.1.2", "Norm 放哪定稳定", "use"), ("A.1.2", "A.1.3", "norm 用到 logit 上", "evo"),
           ("A.1.1", "A.1.5", "单流 → 多流", "evo"), ("A.1.1", "A.1.4", "FFN 逐 token 加工", "use"),
           ("A.1.4", "A.1.6", "参数怎么分深宽", "use"), ("A.2.1", "A.1.3", "训练中 logit 涨", "cause"),
           ("A.2.1", "A.2.2", "KV 随头数涨", "cause"), ("A.2.2", "A.2.5", "压头 × 压层", "pair"),
           ("A.2.2", "A.2.4", "G 推到 128、K=V", "evo"), ("A.2.3", "A.2.4", "去掉上投影", "evo"),
           ("A.2.2", "A.2.3", "不减头、压 latent", "evo"), ("A.1.2", "A.1.5", "另一条稳深层的路", "pair")],
    cols=4, rows=3, row_gap=62, ids="A.1–A.2 · 11 个知识点")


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


def softmax(z):
    m = max(z)
    e = [math.exp(v - m) for v in z]
    return [v / sum(e) for v in e]


def vsep(x, y0_, y1_):
    f.line(x, y0_, x, y1_, "#D5DAE1", 1, dash=True)


def hsep(yy, x0=48, x1=1152):
    f.line(x0, yy, x1, yy, "#D5DAE1", 1, dash=True)


def frame(x0, y0_, w, h, xlo, xhi, ylo, yhi, logx=False, logy=False):
    tx = (lambda v: math.log10(v)) if logx else (lambda v: v)
    ty = (lambda v: math.log10(v)) if logy else (lambda v: v)
    fx = lambda v: x0 + w * (tx(v) - xlo) / (xhi - xlo)  # noqa: E731
    fy = lambda v: y0_ + h - h * (ty(v) - ylo) / (yhi - ylo)  # noqa: E731
    f.rect(x0, y0_, w, h, "#FFFFFF", "#C3C9D3", 1)
    return fx, fy


def legend(x, yy, items, size=9.5):
    for k, (lab, col, dash) in enumerate(items):
        f.line(x, yy + k * 15, x + 20, yy + k * 15, col, 2, dash)
        N(x + 26, yy + 4 + k * 15, lab, col, size, weight="bold")


def improve(yy, rows, w0=170):
    for k, (nm, what, eff, col_) in enumerate(rows):
        by_ = yy + k * 26
        f.rect(60, by_, w0, 21, col_, "none", 0, 10, op=0.14)
        N(70, by_ + 15, nm, col_, 10, weight="bold")
        N(70 + w0, by_ + 15, what, INK, 10)
        N(1140, by_ + 15, "→ " + eff, GREEN, 10, "end", "bold")


HEADC = ["#E0893A", "#F2B47A", "#3F86CC", "#8DB8E3", "#3E9A5C", "#8CCB9D", "#7C5CC4", "#B7A3E3"]
KVC = ["#E0893A", "#3F86CC", "#3E9A5C", "#7C5CC4"]

# ================= ② 一个块 =================
H2 = 560
y0 = y
y = f.section(y, H2, "② 一个块 = 两次“读残差流 → 算增量 → 加回去”：注意力跨 token 搬信息，SwiGLU 逐 token 加工", "A.1.1 · A.1.3 · A.1.4 · A.2.1 · A.2.2")
YR = y + 318
f.rect(48, YR - 7, 1100, 14, KIND["emb"][0], KIND["emb"][1], 1.4, 7)
f.text(60, YR + 30, "残差流 x_{l}：[5 token × 768]", 11.5, "start", "bold", KIND["emb"][1])
f.text(1140, YR + 30, "x_{l+1} = x_{l} + Attn(Norm(x_{l})) + FFN(Norm(·))", 11.5, "end", "bold", KIND["emb"][1])
# --- attention branch
f.arrow(80, YR - 8, 80, y + 196, INK, 1.3)
f.rect(66, y + 136, 28, 58, *KIND["norm"], 1.4, 4)
f.text(80, y + 168, "RMS", 9.5, "middle", "bold")
f.text(80, y + 126, "Norm", 10, "middle", "bold", DARK)
for k, (nm, cy, hout, cols, colors, lab) in enumerate([("W_{Q}", y + 70, 56, 8, HEADC, "Q：8 头 × 96"),
                                                         ("W_{K}", y + 165, 28, 4, KVC, "K：4 组 × 96"),
                                                         ("W_{V}", y + 240, 28, 4, KVC, "V：4 组 × 96")]):
    f.path(f"M94 {y + 165} C 110 {y + 165} 110 {cy} 120 {cy}", INK, 1.1)
    f.trap(122, cy, 48, 56, hout, "attn", "")
    f.text(146, cy + 4, nm, 10, "middle", "bold")
    gw = 8 * cols
    for c in range(cols):
        f.rect(180 + c * 8 * (8 / cols) / 1, cy - 20, 8 * 8 / cols - 1, 40, colors[c], "#FFFFFF", 0.5, 0, op=0.85)
    f.text(212, cy + 34, lab, 9.5, "middle", "normal", MUTED)
f.text(212, y + 18, "768 → 768 / 384 / 384", 10, "middle", "normal", MUTED)
for cy in (y + 70, y + 165):
    f.arrow(246, cy, 262, cy, INK, 1.1)
    f.rect(264, cy - 14, 40, 28, *KIND["norm"], 1.3, 4)
    f.text(284, cy + 4, "QKNorm", 8.5, "middle", "bold")
    f.arrow(304, cy, 318, cy, INK, 1.1)
    f.dot(332, cy, 13, "#fff", PURPLE, 1.4)
    f.text(332, cy + 4, "RoPE", 8.5, "middle", "bold", PURPLE)
f.text(298, y + 112, "先 norm 后 RoPE", 9.5, "middle", "bold", RED)
# scores heat
HX, HY, CS = 384, y + 40, 15
toks = ["猫", "坐", "在", "垫", "上"]
import random
random.seed(7)
W = []
for i in range(5):
    raw = [random.gauss(0, 1.2) for _ in range(i + 1)]
    p = softmax(raw)
    W.append(p + [0] * (4 - i))
for i in range(5):
    f.text(HX - 6, HY + i * CS + 11, toks[i], 9.5, "end", "bold")
    f.text(HX + i * CS + 7, HY - 5, toks[i], 9.5, "middle", "bold")
    for j in range(5):
        if j > i:
            f.rect(HX + j * CS, HY + i * CS, CS - 1, CS - 1, "#F3F4F6", "#E5E7EB", 0.4)
        else:
            f.rect(HX + j * CS, HY + i * CS, CS - 1, CS - 1, f"rgba(224,137,58,{max(0.1, W[i][j]):.2f})", ORANGE, 0.4)
f.path(f"M346 {y + 70} C 356 {y + 70} 358 {HY + 30} {HX - 24} {HY + 34}", INK, 1.1)
f.path(f"M346 {y + 165} C 356 {y + 165} 358 {HY + 50} {HX - 24} {HY + 46}", INK, 1.1)
f.text(HX + 37, HY + 92, "softmax(QKᵀ/√96 + 因果 mask)", 9.5, "middle", "bold", ORANGE)
f.text(HX + 37, HY + 106, "头 1 的 5×5 权重（示意）", 9.5, "middle", "normal", MUTED)
f.text(HX + 37, HY + 124, "灰 = 未来 token，看不到", 9.5, "middle", "normal", MUTED)
f.arrow(260, y + 240, HX + 30, y + 240, INK, 1.1)
f.text(HX - 40, y + 234, "× V", 10.5, "middle", "bold")
f.rect(HX + 34, y + 220, 64, 40, KIND["attn"][0], ORANGE, 1.2, 2)
for c in range(1, 8):
    f.line(HX + 34 + c * 8, y + 220, HX + 34 + c * 8, y + 260, ORANGE, 0.5)
f.text(HX + 66, y + 274, "8 头输出拼回 768", 9.5, "middle", "normal", MUTED)
f.trap(HX + 108, y + 240, 40, 40, 40, "attn", "")
f.text(HX + 128, y + 244, "W_{O}", 9.5, "middle", "bold")
f.plus(560, YR)
f.path(f"M{HX + 150} {y + 240} H 560 V {YR - 12}", INK, 1.3)
f.out.append(f'<polygon points="556,{YR - 20} 564,{YR - 20} 560,{YR - 12}" fill="#4B5563"/>')
# GQA mapping
GX0 = 470
f.text(GX0, y + 12, "GQA 2:1：每 2 个 Q 头共用 1 组 K/V", 10.5, "start", "bold")
for h in range(8):
    f.dot(GX0 + 8 + h * 14, y + 34, 4.5, HEADC[h], HEADC[h])
for g in range(4):
    kx = GX0 + 8 + g * 28 + 7
    f.rect(kx - 6, y + 64, 12, 10, KVC[g], "none", 0, 1)
    for h in (2 * g, 2 * g + 1):
        f.line(GX0 + 8 + h * 14, y + 38, kx, y + 64, KVC[g], 1)
f.text(GX0 + 130, y + 54, "KV 减半", 10, "start", "bold", GREEN)
f.text(GX0 + 130, y + 70, "32K：384 → 192 MB", 9.5, "start", "normal", MUTED)
# --- FFN branch
FX = 640
f.arrow(FX, YR - 8, FX, y + 196, INK, 1.3)
f.rect(FX - 14, y + 136, 28, 58, *KIND["norm"], 1.4, 4)
f.text(FX, y + 168, "RMS", 9.5, "middle", "bold")
f.text(FX, y + 126, "Norm", 10, "middle", "bold", DARK)
for nm, cy, lab in [("W_{gate}", y + 90, "SiLU(x W_{gate})：开关"), ("W_{up}", y + 230, "x W_{up}：内容")]:
    f.path(f"M{FX + 14} {y + 165} C {FX + 30} {y + 165} {FX + 30} {cy} {FX + 40} {cy}", INK, 1.1)
    f.trap(FX + 42, cy, 70, 30, 76, "ffn", "")
    f.text(FX + 77, cy + 4, nm, 10, "middle", "bold")
    for i in range(12):
        f.rect(FX + 122, cy - 38 + i * 6.4, 14, 6, BLUE if nm == "W_{up}" else ("#3E9A5C" if i % 3 else "#E7EAEF"), "#FFFFFF", 0.4)
    f.text(FX + 129, cy + 54, "2,048", 9.5, "middle", "normal", MUTED)
    f.text(FX + 146, cy - 40 if nm == "W_{gate}" else cy + 44, lab, 9.5, "start", "bold", GREEN if nm == "W_{gate}" else BLUE)
f.dot(FX + 180, y + 160, 11, "#fff", INK, 1.4)
f.text(FX + 180, y + 165, "⊙", 13, "middle", "bold")
f.arrow(FX + 138, y + 90, FX + 172, y + 152, INK, 1.1)
f.arrow(FX + 138, y + 230, FX + 172, y + 168, INK, 1.1)
f.arrow(FX + 192, y + 160, FX + 210, y + 160, INK, 1.1)
f.trap(FX + 212, y + 160, 70, 76, 30, "ffn", "")
f.text(FX + 247, y + 164, "W_{down}", 9.5, "middle", "bold")
f.text(FX + 247, y + 212, "2,048 → 768", 9.5, "middle", "normal", MUTED)
f.plus(1000, YR)
f.path(f"M{FX + 284} {y + 160} H 1000 V {YR - 12}", INK, 1.3)
f.out.append(f'<polygon points="996,{YR - 20} 1004,{YR - 20} 1000,{YR - 12}" fill="#4B5563"/>')
f.text(FX + 300, y + 40, "参数 3·d·I = 3×768×2,048", 10.5, "start", "bold", BLUE)
f.text(FX + 300, y + 58, f"= {3 * 768 * 2048 / 1e6:.2f}M，约占层参数 70%", 10.5, "start", "normal", MUTED)
f.text(FX + 300, y + 76, "I ≈ 8d/3 对齐两层 MLP（minimind 取 768×π）", 10, "start", "normal", MUTED)
f.text(FX + 100, y + 22, "绿 = 门开，灰 = 门关（示意）", 9.5, "start", "normal", MUTED)

# numeric row
ny = YR + 52
f.line(48, ny - 10, 1152, ny - 10, "#D5DAE1", 1, dash=True)
f.text(60, ny + 8, "数值例子（4 维玩具）", 12, "start", "bold")
x4 = [2, -1, 3, 0.5]
rms = math.sqrt(sum(v * v for v in x4) / 4)
f.vec(60, ny + 26, x4, kind="emb", cell=30)
f.arrow(184, ny + 41, 222, ny + 41, INK, 1.2, f"÷ rms {rms:.2f}")
f.vec(226, ny + 26, [round(v / rms, 2) for v in x4], kind="norm", cell=34)
f.text(60, ny + 80, "RMSNorm：只除均方根，不减均值、无偏置；再乘 (1+γ)", 10, "start", "normal", MUTED)
raw = [12.0, 4.0, -6.0, 9.0]
p0, p1 = softmax(raw), softmax([v / 8 for v in raw])
SX = 420
f.text(SX, ny + 8, "√d 缩放：d = 64 时点积标准差约 8", 10.5, "start", "bold")
f.text(SX, ny + 44, "不缩放", 10, "start", "bold", RED)
f.cells(SX + 50, ny + 30, p0, cw=40, ch=20, hot={0}, vmax=1)
for i, v in enumerate(p0):
    f.text(SX + 50 + i * 41 + 20, ny + 44, f"{v:.2f}", 9.5, "middle", "bold", INK)
f.text(SX + 220, ny + 44, "≈ one-hot", 10, "start", "bold", RED)
f.text(SX, ny + 70, "÷√64", 10, "start", "bold", GREEN)
f.cells(SX + 50, ny + 56, p1, cw=40, ch=20, vmax=1)
for i, v in enumerate(p1):
    f.text(SX + 50 + i * 41 + 20, ny + 70, f"{v:.2f}", 9.5, "middle", "bold", INK)
f.text(SX + 220, ny + 70, "梯度还流得动", 10, "start", "bold", GREEN)
f.text(SX, ny + 96, "logit (12, 4, −6, 9) 的 softmax", 9.5, "start", "normal", MUTED)
GX = 820
f.text(GX, ny + 8, "SwiGLU 门控：内容 × 开关", 10.5, "start", "bold")
cont, gate = [2.0, -1.5, 3.0, 0.8], [0.9, 0.01, 0.8, 0.0]
f.vec(GX, ny + 24, cont, kind="ffn", cell=30)
f.text(GX + 128, ny + 44, "⊙", 13, "middle", "bold")
f.vec(GX + 140, ny + 24, gate, kind="idx", cell=34)
f.vec(GX + 40, ny + 62, [round(a * b, 3) for a, b in zip(cont, gate)], kind="ffn", cell=34, hot={1, 3})
f.text(GX + 22, ny + 84, "=", 13, "middle", "bold")
f.text(GX, ny + 112, "门把第 2、4 维几乎关掉；乘积也会冒出 100× 离群值", 10, "start", "normal", MUTED)
y = y0 + H2 + 20

# ================= ③ Norm 位置族 =================
dN, LN_ = 128, 48


def rms(v):
    return float(np.sqrt((v ** 2).mean()))


def nrm(v):
    return v / rms(v)


def jn(v):
    r = rms(v)
    u = v / r
    return (np.eye(dN) - np.outer(u, u) / dN) / r


def simulate(kind, gains, seed=0):
    rng = np.random.default_rng(seed)
    Ws = [rng.normal(0, 1 / math.sqrt(dN), (dN, dN)) * g for g in gains]
    al_, be_ = (2 * LN_) ** 0.25, (8 * LN_) ** -0.25
    if kind == "deep":
        Ws = [W * be_ for W in Ws]
    x = rng.normal(0, 1, dN)
    xs, cache = [x], []
    for W in Ws:
        if kind == "post":
            z = x + W @ x
            cache.append((x, z))
            x = nrm(z)
        elif kind == "deep":
            z = al_ * x + W @ x
            cache.append((x, z))
            x = nrm(z)
        elif kind == "pre":
            u = nrm(x)
            cache.append((x, u))
            x = x + W @ u
        else:
            u = nrm(x)
            v = W @ u
            cache.append((x, u, v))
            x = x + nrm(v)
        xs.append(x)
    w = rng.normal(0, 1, dN)
    g = jn(x).T @ w if kind in ("pre", "peri") else w.copy()
    gn = []
    for W, cc in zip(reversed(Ws), reversed(cache)):
        if kind in ("post", "deep"):
            x0, z = cc
            gz = jn(z).T @ g
            gn.append(np.linalg.norm(gz) * np.linalg.norm(x0))
            g = (al_ if kind == "deep" else 1) * gz + W.T @ gz
        elif kind == "pre":
            x0, u = cc
            gn.append(np.linalg.norm(g) * np.linalg.norm(u))
            g = g + jn(x0).T @ (W.T @ g)
        else:
            x0, u, v = cc
            gv = jn(v).T @ g
            gn.append(np.linalg.norm(gv) * np.linalg.norm(u))
            g = g + jn(x0).T @ (W.T @ gv)
    return np.array([rms(v) for v in xs]), np.array(gn[::-1])


VAR = [("post", "Post-LN：x ← N(x + F(x))", RED, False), ("pre", "Pre-LN：x ← x + F(N(x))", BLUE, False),
       ("peri", "Peri-LN：x ← x + N(F(N(x)))", GREEN, False), ("deep", "DeepNorm：x ← N(α·x + F(x))，F 初值 ×β", PURPLE, True)]
spike = [1.0] * LN_
for l_ in (12, 24, 36):
    spike[l_] = 8.0
res_norm = {k: simulate(k, spike)[0] for k, *_ in VAR}
res_grad = {k: simulate(k, [1.0] * LN_)[1] for k, *_ in VAR}

H3 = 776
y0 = y
c = f.section(y, H3, "③ Norm 放哪：Post-LN 梯度堆顶层，Pre-LN 残差越叠越大，Peri-LN / DeepNorm 两头稳",
              "A.1.2 · A.1.5 · A.1.6")
H(60, c + 8, f"a. 同一个 {LN_} 层玩具网络（d = {dN}，F 随机线性），只换 norm 位置：前向残差、反向梯度（模拟）")
legend(60, c + 30, [(lab, col, dash) for _, lab, col, dash in VAR])
AX0, AY0, AW, AH = 110, c + 112, 460, 200
ax, ay = frame(AX0, AY0, AW, AH, 0, LN_, 0, 12)
for v in (0, 4, 8, 12):
    N(AX0 - 6, ay(v) + 4, f"{v}", MUTED, 9.5, "end")
for l_ in (0, 12, 24, 36, 48):
    N(ax(l_), AY0 + AH + 14, f"{l_}", MUTED, 9.5, "middle")
    if l_ in (12, 24, 36):
        f.line(ax(l_), AY0, ax(l_), AY0 + AH, "#F3C4C0", 1, dash=True)
for k, lab, col, dash in VAR:
    poly([(ax(i), ay(min(v, 12))) for i, v in enumerate(res_norm[k])], col, 2, dash)
H(AX0, AY0 - 8, "b. 残差流 RMS vs 层；第 12 / 24 / 36 层输出被放大 ×8（模拟训练中冒出的大激活）", INK, 10.5)
N(AX0 + AW, AY0 + AH + 30, "层号", MUTED, 9.5, "end")
pre_end, peri_end = res_norm["pre"][-1], res_norm["peri"][-1]
H(ax(44), ay(min(pre_end, 12)) + 18, f"Pre {pre_end:.1f}" + ("↑" if pre_end > 12 else ""), BLUE, 10, "middle")
H(ax(44), ay(peri_end) + 18, f"Peri {peri_end:.1f}", GREEN, 10, "middle")
N(ax(2), ay(1) - 6, "Post / DeepNorm 恒为 1", RED, 9.5, weight="bold")

BX0 = 660
BY0, BW = AY0, 460
bx, by_ = frame(BX0, BY0, BW, AH, 0, LN_, 1, 2.2, False, True)
for v in (10, 30, 100):
    N(BX0 - 6, by_(v) + 4, f"{v}", MUTED, 9.5, "end")
for l_ in (0, 12, 24, 36, 48):
    N(bx(l_), BY0 + AH + 14, f"{l_}", MUTED, 9.5, "middle")
for k, lab, col, dash in VAR:
    poly([(bx(i + 0.5), by_(v)) for i, v in enumerate(res_grad[k])], col, 2, dash)
H(BX0, BY0 - 8, "c. 初始化时每层权重梯度 ‖∂L/∂W_{l}‖（对数）", INK, 10.5)
gp, gpre, gdp = res_grad["post"], res_grad["pre"], res_grad["deep"]
H(bx(46), by_(gp[-1]) - 10, f"Post 顶层 {gp[-1] / gp[0]:.1f}× 底层", RED, 9.5, "end")
H(bx(8), by_(gpre[0]) + 4, f"Pre 底层 {gpre[0] / gpre[-1]:.1f}× 顶层", BLUE, 9.5)
H(bx(24), by_(gdp.mean()) + 18, f"DeepNorm 最大 / 最小 = {gdp.max() / gdp.min():.1f}", PURPLE, 9.5, "middle")
N(BX0 + BW, BY0 + AH + 30, "层号", MUTED, 9.5, "end")
ry = AY0 + AH + 44
f.verdict(60, ry, False, "Post-LN：顶层梯度大 → 不 warmup 就发散（Xiong 2020）", 10.5)
f.verdict(60, ry + 20, False, "Pre-LN：残差 RMS 随层 √l 涨，深层增量被稀释；一层冒大激活就永久留在流里", 10.5)
f.verdict(640, ry, True, "Peri-LN / 输出侧 norm：每层增量 RMS 恒 1，大激活被挡住（OLMo 2、Gemma 2/3）", 10.5)
f.verdict(640, ry + 20, True, f"DeepNorm：残差 ×α = (2L)^{{1/4}} = {(2 * LN_) ** 0.25:.2f}、F 初值 ×β，训到 1,000 层", 10.5)

# d. 增益参数化 + e. 多流残差
gy = ry + 44
hsep(gy - 10)
H(60, gy + 8, "d. 增益加 weight decay 会被拉向哪（M4：zero-centered）")
f.numberline(70, gy + 56, 300, 0, 1.2, 0.2, [(1.0, 0.2)], "标准 γ（初值 1）+ WD → 拉向 0，等于关掉 norm", RED)
f.numberline(70, gy + 124, 300, 0, 1.2, 0.2, [(1.15, 1.0)], "1 + γ（γ 初值 0）+ WD → 拉向 1，恒等", GREEN)
N(60, gy + 160, "RMSNorm = x / √(mean(x²)+ε) ⊙ γ：比 LayerNorm 少一次均值，快 7%–64%", MUTED, 10)
N(60, gy + 178, "M4 对 QK-Norm 参数也加 WD：qk_drift 小于不加；Qwen3-Next 同做法", MUTED, 10)
MX = 480
vsep(MX - 16, gy, gy + 190)
H(MX, gy + 8, "e. 残差扩成 n = 4 条流：混合矩阵连乘 8 层后的最大行和（算得）")
rng_ = np.random.default_rng(1)
Ms = [rng_.uniform(0.2, 1.6, (4, 4)) for _ in range(8)]


def sinkhorn(m, it=30):
    m = m.copy()
    for _ in range(it):
        m = m / m.sum(1, keepdims=True)
        m = m / m.sum(0, keepdims=True)
    return m


for k, (nm, mats, col) in enumerate([("HC：无约束", Ms, RED), ("mHC：Sinkhorn 投到双随机", [sinkhorn(m) for m in Ms], GREEN)]):
    mx0 = MX + k * 330
    H(mx0, gy + 30, nm, col, 10.5)
    m0 = mats[0]
    for i in range(4):
        for j in range(4):
            v = m0[i, j]
            cell(mx0 + j * 36, gy + 40 + i * 20, 34, 18, f"{v:.2f}", f"rgba(63,134,204,{min(0.9, v / 1.6):.2f})", "#FFFFFF", 9, INK)
        N(mx0 + 150, gy + 53 + i * 20, f"Σ {m0[i].sum():.2f}", col, 9.5, weight="bold")
    P = np.eye(4)
    prods = []
    for m in mats:
        P = m @ P
        prods.append(P.sum(1).max())
    for i, v in enumerate(prods):
        hb = 6 + 40 * math.log10(v) / math.log10(max(prods[-1], 2)) if k == 0 else 6
        f.rect(mx0 + 210 + i * 12, gy + 120 - hb, 9, hb, col, "none", 0, 1, op=0.8)
    H(mx0 + 210, gy + 136, f"8 层后 ×{prods[-1]:,.0f}" if k == 0 else f"8 层后 ×{prods[-1]:.2f}", col, 10)
    N(mx0, gy + 136, "第 1 层矩阵", MUTED, 9.5)
N(MX, gy + 160, "乘积仍双随机 → 保持恒等映射与信号范数；AttnRes（Kimi 2026）则对历史层输出做注意力加权", MUTED, 10)
N(MX, gy + 178, "深宽：MobileLLM 125M 30–42 层优于 12 层；minimind 8 层；M4 前 4 层 dense、64 层 MoE", MUTED, 10)

iy = gy + 200
hsep(iy - 8)
improve(iy + 4, [("Pre-LN 2020", "Post-LN 深层要 warmup → norm 挪到子层前，梯度直通", "无需 warmup，成 LLM 默认", BLUE),
                 ("DeepNorm 2022", "Post-LN 深不了 → 残差 ×α、初始化 ×β", "训练 1,000 层", PURPLE),
                 ("Peri-LN / OLMo 2", "Pre-LN 残差范数随深度涨、冒大激活 → 子层输出侧再 norm", "训练更稳", GREEN),
                 ("mHC 2025", "Hyper-Connections 规模化不稳 → Sinkhorn 双随机约束", "恢复稳定，可上大模型", GREEN)])
y = y0 + H3 + 20

# ================= ④ logit 上界族 + FFN 激活族 =================
H4 = 690
y0 = y
c = f.section(y, H4, "④ logit 上界与 FFN 激活：QK-Norm 钉在 √d_{h} 内，soft-cap / QK-Clip 截顶；SwiGLU 尾巴更重",
              "A.1.3 · A.1.4")
H(60, c + 8, "a. Q、K 权重增益 g 一路变大时，同一组 q、k 的最大注意力 logit（d_{h} = 128，256 个 key，算得）")
rq = np.random.default_rng(3)
dh = 128
q0 = rq.normal(0, 1, dh)
K0 = rq.normal(0, 1, (256, dh))
K0[7] = q0 * 1.2 + rq.normal(0, 0.3, dh)
gs = np.linspace(1, 4, 40)
raw = np.array([(g * q0) @ (g * K0).T / math.sqrt(dh) for g in gs]).max(1)
qn = q0 / np.sqrt((q0 ** 2).mean())
Kn = K0 / np.sqrt((K0 ** 2).mean(1, keepdims=True))
qkn = float((qn @ Kn.T / math.sqrt(dh)).max())
curves = [("无约束：∝ g²", raw, RED, False), ("soft-cap 50·tanh(x/50)（Gemma 2）", 50 * np.tanh(raw / 50), ORANGE, False),
          ("QK-Clip τ = 100（Kimi K2）", np.minimum(raw, 100), PURPLE, True), ("QK-Norm（γ = 1）", np.full_like(gs, qkn), GREEN, False)]
LX0, LY0, LW, LH = 110, c + 30, 440, 220
lx, ly = frame(LX0, LY0, LW, LH, 1, 4, 0, 180)
for v in (0, 50, 100, 150):
    f.line(LX0, ly(v), LX0 + LW, ly(v), "#EEF0F3", 0.8)
    N(LX0 - 6, ly(v) + 4, f"{v}", MUTED, 9.5, "end")
for g in (1, 2, 3, 4):
    N(lx(g), LY0 + LH + 14, f"×{g}", MUTED, 9.5, "middle")
N(LX0 + LW, LY0 + LH + 30, "W_{q}、W_{k} 的增益 g（训练中 logit 自己会涨）", MUTED, 9.5, "end")
for nm, arr, col, dash in curves:
    poly([(lx(g), ly(min(v, 180))) for g, v in zip(gs, arr)], col, 2.2, dash)
legend(LX0 + 12, LY0 + 14, [(nm, col, dash) for nm, _, col, dash in curves])
H(lx(4) - 6, ly(qkn) - 8, f"≤ √128 = 11.3，本例 {qkn:.1f}", GREEN, 10, "end")
N(60, LY0 + LH + 52, "nanolm（lr 6e-3）：QK-Norm 开 / 关 max logit 11.5 / 47.4，bpb 0.305 / 0.384", INK, 10.5, weight="bold")
N(60, LY0 + LH + 70, "输出 logit 另有 z-loss：10^{−4}·log²Z 把 log Z 拉向 0（PaLM）；MoE 路由也用 router z-loss", MUTED, 10)

# b. 顺序
rp = np.random.default_rng(4)
qv, kv = rp.normal(0, 1, 64), rp.normal(0, 1, 64)
gam = rp.uniform(0.3, 1.7, 64)
theta = 10000 ** (-np.arange(32) / 32)


def rope(v, pos):
    a = pos * theta
    x1, x2 = v[0::2], v[1::2]
    out = np.empty_like(v)
    out[0::2] = x1 * np.cos(a) - x2 * np.sin(a)
    out[1::2] = x1 * np.sin(a) + x2 * np.cos(a)
    return out


off = 5
s1 = [rope(gam * qv, m + off) @ rope(gam * kv, m) for m in range(0, 400, 20)]
s2 = [(gam * rope(qv, m + off)) @ (gam * rope(kv, m)) for m in range(0, 400, 20)]
oy = LY0 + LH + 96
hsep(oy - 12, 48, 600)
H(60, oy + 6, "b. 为什么先 norm 再 RoPE：同一相对距离 5、换 20 个绝对位置，分数变不变（算得）")
for k, (nm, sc, col, ok) in enumerate([("先 norm（γ）再 RoPE", s1, GREEN, True), ("先 RoPE 再 norm（γ）", s2, RED, False)]):
    yy = oy + 22 + k * 40
    N(200, yy + 14, nm, col, 10.5, "end", "bold")
    lo_, hi_ = min(min(s1), min(s2)), max(max(s1), max(s2))
    for i, v in enumerate(sc):
        hb = 4 + 24 * (v - lo_) / (hi_ - lo_ + 1e-9)
        f.rect(210 + i * 13, yy + 28 - hb, 10, hb, col, "none", 0, 1, op=0.8)
    f.verdict(480, yy + 16, ok, f"std {np.std(sc):.2f}", 10)
N(60, oy + 108, "逐通道 γ 与旋转不交换 → 相对位置被破坏；只 norm 一侧也没有上界", MUTED, 10)

# c. 激活函数族
RX = 640
vsep(RX - 22, c + 4, c + 470)
H(RX, c + 8, "c. 同一输入 x ∈ [−4, 4]：FFN 激活函数族")
x_ = np.linspace(-4, 4, 161)
erf = np.vectorize(math.erf)
acts = [("ReLU", np.maximum(x_, 0), GRAY, True), ("GELU", 0.5 * x_ * (1 + erf(x_ / math.sqrt(2))), BLUE, False),
        ("SiLU = x·σ(x)（SwiGLU 的门）", x_ / (1 + np.exp(-x_)), GREEN, False), ("ReLU²（Primer）", np.maximum(x_, 0) ** 2 / 4, ORANGE, True)]
CX0, CY0, CW, CH = RX + 30, c + 30, 450, 170
cx, cy = frame(CX0, CY0, CW, CH, -4, 4, -1, 4)
f.line(cx(0), CY0, cx(0), CY0 + CH, "#EEF0F3", 0.8)
f.line(CX0, cy(0), CX0 + CW, cy(0), "#EEF0F3", 0.8)
for nm, arr, col, dash in acts:
    poly([(cx(a), cy(min(b, 4))) for a, b in zip(x_, arr)], col, 2, dash)
legend(CX0 + 12, CY0 + 14, [(nm, col, dash) for nm, _, col, dash in acts])
for v in (-4, -2, 0, 2, 4):
    N(cx(v), CY0 + CH + 14, f"{v}", MUTED, 9.5, "middle")
N(CX0 + CW, CY0 + CH + 28, "ReLU² 纵向 ÷4 画", MUTED, 9.5, "end")
H(RX, c + 246, "SwiGLU = SiLU(x W_{gate}) ⊙ (x W_{up})：门开关 × 内容，3·d·I 参数，I ≈ 8d/3")

# d. 离群值
ra = np.random.default_rng(6)
dm, Im = 256, 683
X = ra.normal(0, 1, (2048, dm))
Wg, Wu, W1 = (ra.normal(0, 1 / math.sqrt(dm), (dm, Im)) for _ in range(3))
gelu_h = 0.5 * (X @ W1) * (1 + erf((X @ W1) / math.sqrt(2)))
zg = X @ Wg
swi_h = zg / (1 + np.exp(-zg)) * (X @ Wu)
ratio = [(float(np.abs(h).max() / np.median(np.abs(h)))) for h in (gelu_h, swi_h)]
kurt = [float(((h - h.mean()) ** 4).mean() / h.var() ** 2) for h in (gelu_h, swi_h)]
oy2 = c + 268
H(RX, oy2 + 10, "d. 同一批 2,048 个随机 token，FFN 中间激活的尾巴（算得）")
for k, (nm, rt, ku, col) in enumerate([("GELU MLP", ratio[0], kurt[0], BLUE), ("SwiGLU", ratio[1], kurt[1], RED)]):
    yy = oy2 + 26 + k * 30
    N(RX + 80, yy + 14, nm, col, 10.5, "end", "bold")
    f.rect(RX + 88, yy + 2, rt * 3.2, 16, col, "none", 0, 2, op=0.8)
    H(RX + 94 + rt * 3.2, yy + 14, f"max / 中位 = {rt:.0f}× · 峰度 {ku:.1f}", col, 10)
N(RX, oy2 + 100, "两个高斯相乘 → 尾巴更重；真实模型里少数通道达普通值 100× 以上（多在首 token）", MUTED, 10)
f.verdict(RX, oy2 + 124, False, "FP8 / INT8 整张量量化：离群通道挤占动态范围", 10.5)
f.verdict(RX, oy2 + 146, True, "Smooth-SwiGLU / 通道缩放把离群值迁到权重，支撑 FP8 训练", 10.5)
N(RX, oy2 + 170, "minimind 门控例子：[2.0, −1.5, 3.0, 0.8] ⊙ [0.9, 0.01, 0.8, 0.0]（见 ②）", MUTED, 10)

iy = c + 482
hsep(iy - 8)
improve(iy + 4, [("QK-Norm 2020 → ViT-22B 2023", "logit 发散 → Q、K 各做 norm，上界只看 γ", "大规模训练标配", GREEN),
                 ("soft-cap 2024 → QK-Clip 2025", "可导截顶（Gemma 2）→ 监测每头 max logit、超 τ 就缩 W_{q}/W_{k}", "Kimi K2 万亿规模零 spike", PURPLE),
                 ("M4 2026", "per-head QK-Norm 先于 partial RoPE，γ 用 1+γ 并加 WD", "max logit 稳定、消除尖峰", ORANGE),
                 ("GLU 变体 2020", "ReLU / GELU 单路 → 门控两路相乘", "一致降低困惑度", BLUE),
                 ("Smooth-SwiGLU 2024", "SwiGLU 离群值让 FP8 约 200B token 后发散 → 平滑缩放", "万亿 token FP8 训练", GREEN)], w0=220)
y = y0 + H4 + 20

# ================= ④ KV 压缩 =================
H5 = 850
y0 = y
y = f.section(y, H5, "⑤ KV 怎么压小：同为 H_{q}=128、d_{h}=256，每 token 每层存的元素从 65,536 压到 256", "A.2.1 · A.2.2 · A.2.3 · A.2.4 · A.2.5")
rows = [("MHA", 65536, "每头独立 K、V", "mha", 1), ("GQA-8", 4096, "8 组，每组 16 头共用", "gqa", 16), ("MQA", 512, "全部头共用 1 组 K、V", "mqa", 128),
        ("MLA", 576, "存 512 latent + 64 RoPE", "mla", 128), ("Shared-KV（M4）", 256, "1 个向量同时当 K 和 V", "skv", 128)]
QX0 = 210
for k, (nm, e, how, kind, G) in enumerate(rows):
    yy = y + 14 + k * 62
    m4 = kind == "skv"
    if m4:
        f.rect(52, yy - 8, 1096, 60, "#FFF7ED", ORANGE, 1.4, 8)
    f.text(60, yy + 16, nm, 12.5, "start", "bold", DARK if m4 else INK)
    f.text(60, yy + 34, how, 9.5, "start", "normal", MUTED)
    qs = [QX0 + j * 15 for j in range(16)]
    for q in qs:
        f.dot(q, yy + 6, 4, "#fff", ORANGE, 1.2)
    ky = yy + 34
    if kind == "mha":
        for q in qs:
            f.line(q, yy + 10, q, ky, ORANGE, 0.8)
            f.rect(q - 3, ky, 3, 10, BLUE, "none")
            f.rect(q, ky, 3, 10, GREEN, "none")
    elif kind == "gqa":
        for g in range(2):
            gx = QX0 + 52 + g * 120
            for q in qs[g * 8:(g + 1) * 8]:
                f.line(q, yy + 10, gx, ky, ORANGE, 0.8)
            f.rect(gx - 7, ky, 7, 10, BLUE, "none")
            f.rect(gx, ky, 7, 10, GREEN, "none")
    elif kind == "mla":
        cx = QX0 + 112
        for q in qs:
            f.line(q, yy + 10, cx, ky, PURPLE, 0.6)
        f.rect(cx - 20, ky, 32, 10, PURPLE, "none", 0, 1)
        f.rect(cx + 12, ky, 6, 10, DARK, "none")
    else:
        cx = QX0 + 112
        for q in qs:
            f.line(q, yy + 10, cx, ky, ORANGE, 0.6)
        if m4:
            f.rect(cx - 8, ky, 4, 10, DARK, "none")
            f.rect(cx - 4, ky, 12, 10, ORANGE, "none")
        else:
            f.rect(cx - 8, ky, 8, 10, BLUE, "none")
            f.rect(cx, ky, 8, 10, GREEN, "none")
    w = 14 + 300 * math.log10(e / 128) / math.log10(65536 / 128)
    f.rect(470, yy + 4, w, 20, RED if e > 4000 else (ORANGE if m4 else BLUE), "none", 0, 3, op=0.85)
    f.text(476 + w, yy + 19, f"{e:,} 元素", 11.5, "start", "bold", DARK if m4 else INK)
    f.text(870, yy + 12, f"G = {G}", 11, "start", "bold", GREEN if G >= 128 else (ORANGE if G > 1 else RED))
    f.text(870, yy + 30, {"mha": "强度 ≈1 FLOP/B", "gqa": "常见 G 8–16", "mqa": "K、V 仍分存两份", "mla": "吸收后 = 128 头 MQA", "skv": "强度 224（G=8 时 14）"}[kind], 9.5, "start", "normal", MUTED)
f.text(QX0 - 4, y + 4, "16 个 query 头（共 128，示意）→ 缓存", 9.5, "start", "normal", MUTED)
f.text(470, y + 4, "每 token 每层元素（对数）", 9.5, "start", "normal", MUTED)
by_ = y + 330
f.line(48, by_ - 8, 1152, by_ - 8, "#D5DAE1", 1, dash=True)
f.text(60, by_ + 10, "MLA 推理时“吸收”：不还原 K、V，把上投影并进 Q、O", 12, "start", "bold", PURPLE)
f.chain(60, by_ + 24, ["c = W^{D}h（存 512 维）", "W^{UK} 并进 W_{Q}", "W^{UV} 并进 W_{O}", "RoPE 走独立 64 维"], PURPLE, size=10)
f.text(60, by_ + 72, "DeepSeek-V2：KV −93.3%、吞吐 5.76×；训练 / prefill 仍要解压 → 两套 kernel", 10, "start", "normal", MUTED)
f.text(60, by_ + 90, "Kimi K2 把头数 128 → 64：128K 下 128 头推理 FLOPs 多约 83%", 10, "start", "normal", MUTED)
CX = 700
f.text(CX, by_ + 10, "M4 的 c_{j}（256 维，FP8 每 token 每层 256 B）", 12, "start", "bold", DARK)
f.rect(CX, by_ + 26, 64, 22, DARK, "none", 0, 2, op=0.85)
f.rect(CX + 64, by_ + 26, 192, 22, ORANGE, "none", 0, 2, op=0.55)
f.text(CX + 32, by_ + 41, "64 RoPE", 9.5, "middle", "bold", "#FFFFFF", halo=False)
f.text(CX + 160, by_ + 41, "192 不旋转", 9.5, "middle", "bold", INK, halo=False)
f.path(f"M{CX} {by_ + 54}V{by_ + 60}H{CX + 256}V{by_ + 54}", BLUE, 1.2)
f.text(CX + 128, by_ + 72, "key 用全部 256", 10, "middle", "bold", BLUE)
f.path(f"M{CX + 64} {by_ + 78}V{by_ + 84}H{CX + 256}V{by_ + 78}", GREEN, 1.2)
f.text(CX + 160, by_ + 96, "value 只取 192", 10, "middle", "bold", GREEN)
f.text(CX + 270, by_ + 41, "68 层 17 KiB/token", 10, "start", "bold", DARK)
f.text(CX + 270, by_ + 60, "24 GB 放约 138 万 token", 10, "start", "normal", MUTED)
f.text(CX + 270, by_ + 76, "（MHA BF16 约 2,700）", 10, "start", "normal", MUTED)
f.text(CX, by_ + 118, "跨层再压：CLA 每 2 层共 1 份 KV（再 ÷2）；YOCO 只存 1 份全局 KV；M4 每层已只 256，未采用", 10, "start", "normal", MUTED)
gy = by_ + 146
hsep(gy - 10)
H(60, gy + 8, "f. 压哪一维：同一个 8 层 × 16 头的模型，每个格子 = 某层某头存一份 K、V（示意规模）；层内共享压“头”，跨层共享压“层”")
GL, GH_ = 8, 16
designs = [("MHA", lambda l, h: (l, h), "每层每头一份"), ("GQA-8 → 这里 4 组", lambda l, h: (l, h // 4), "4 头共 1 份"),
           ("MQA", lambda l, h: (l, 0), "全层 1 份"), ("MQA + CLA", lambda l, h: (l // 2, 0), "再 2 层共 1 份"),
           ("YOCO", lambda l, h: (0, 0) if l >= GL // 2 else (l, 0), "上半网络复用 1 份全局 KV")]
for k, (nm, fn, note) in enumerate(designs):
    gx0 = 60 + k * 220
    H(gx0, gy + 34, nm, INK, 10.5)
    owners = {}
    for l in range(GL):
        for h in range(GH_):
            owners.setdefault(fn(l, h), []).append((l, h))
    cols = ["#E0893A", "#3F86CC", "#3E9A5C", "#7C5CC4", "#CC5B83", "#B45309", "#0891b2", "#64748b"]
    for i, (key, cells_) in enumerate(sorted(owners.items())):
        col = cols[i % len(cols)]
        for (l, h) in cells_:
            stored = (l, h) == cells_[0]
            f.rect(gx0 + h * 11, gy + 44 + (GL - 1 - l) * 11, 10, 10, col if stored else "#FFFFFF", col, 0.8, 1, op=0.85)
    H(gx0, gy + 150, f"存 {len(owners)} 份", RED if len(owners) > 40 else GREEN, 10.5)
    N(gx0 + 62, gy + 150, note, MUTED, 9.5)
N(60, gy + 172, "实心 = 真正存的那份，空心同色 = 复用；纵轴层、横轴头。可相乘：头 × 宽（MLA）× 层（CLA / YOCO）", MUTED, 10)
N(60, gy + 190, "CLA 在 MQA 上再减半；YOCO 约省 L 倍；Character.AI 总体 >20×；Gemma 3n 首 token 约减半", MUTED, 10)
iy = gy + 212
hsep(iy - 8)
improve(iy + 4, [("MQA 2019", "MHA 每头一份 KV、decode 带宽受限 → 全部头共用 1 份", "KV ÷H，质量略降", BLUE),
                 ("GQA 2023", "MQA 掉点、TP 不好切 → 分 8 组，均值池化 + 5% 算力 uptrain", "接近 MHA 质量、KV ÷8", BLUE),
                 ("MLA 2024", "再压就掉点 → 存 512 维 latent + 64 维 RoPE，推理吸收上投影", "KV −93.3%、吞吐 5.76×", PURPLE),
                 ("Shared-KV 2026", "MLA 两套形态 + 上投影 → 256 维 c_{j} 同时当 K、V，value 取 192 不旋转维", "KV 再 ÷2.25、强度 224", ORANGE)], w0=150)
y = y0 + H5 + 20


y = lineage_panel(f, y, "A1", "⑥")
finish(f, y, "A1", "账本：minimind 宽 768、8 个 Q 头配 4 组 KV，FFN 共 4.72M 参数 · RMSNorm 比 LayerNorm 快 7%–64% · "
       f"48 层玩具网络里 Pre-LN 残差涨到 {pre_end:.1f}、Peri-LN 停在 {peri_end:.1f}（模拟）· QK-Norm 把最大 logit 钉在 √128 内，"
       "nanolm 从 47.4 降到 11.5 · 每 token 每层 KV 元素：MHA 65536，GQA-8 为 4096，MQA 512，MLA 576，M4 只有 256 · "
       "组大小 8 到 128，强度 14 到 224 · M4 用 FP8 每词 17 KiB，24 GB 约存 138 万 token · 注意力热力、层×头网格为示意，其余玩具数值为代码算得")

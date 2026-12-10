"""INF1：模型压缩（INF.1 PTQ、INF.2 QAT、INF.3 剪枝）。
贯穿例子：一层带 5 个离群通道的线性层（激活 256 token × 256 通道），在同一份数据上比较各家量化 / 剪枝 / 低秩做法。
数字来源 map.json；离群激活、GPTQ / AWQ、FP4 块、码本、KV、剪枝、低秩都用 numpy 小仿真现算，图上标“模拟 / 本例算得 / 示意”。"""
import struct
import sys
from pathlib import Path

import ml_dtypes as md
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
FP4 = np.array([0, .5, 1, 1.5, 2, 3, 4, 6])

f, y = start("INF1", "贯穿例子：一层带 5 个离群通道的线性层（256 token × 256 通道，模拟），同一份数据上比各家量化、剪枝、低秩")
y = graph_panel(
    f, y, "INF1", "① 图谱：离群值逼出 PTQ 的两条路；格式与 QAT 让训推一致；剪枝复用 GPTQ 的补偿框架",
    lanes=[("剪枝 · 低秩 · 稀疏", 0, 1), ("PTQ：先消离群，再量化", 1, 3), ("QAT：训推同一量化器", 3, 4), ("评测 · 救场 · 交付", 4, 5)],
    pos={"INF.3.5": (0, 0), "INF.3.3": (0, 1), "INF.3.4": (0, 2), "INF.3.1": (0, 3), "INF.3.2": (0, 4),
         "INF.1.3": (1, 0), "INF.1.5": (1, 1), "INF.1.4": (1, 3), "INF.1.6": (1, 4),
         "INF.1.1": (2, 1), "INF.1.2": (2, 2),
         "INF.2.3": (3, 0), "INF.2.2": (3, 1), "INF.2.1": (3, 2), "INF.2.4": (3, 4),
         "INF.1.8": (4, 1), "INF.2.5": (4, 2), "INF.1.7": (4, 3)},
    edges=[("INF.1.3", "INF.1.5", "搬给权重", "solve"), ("INF.1.3", "INF.1.1", "旋转摊平", "solve"),
           ("INF.1.5", "INF.1.1", "W4A4 两条路", "pair"), ("INF.1.1", "INF.1.2", "+ E8 格点码本", "evo"),
           ("INF.1.1", "INF.2.2", "1D 块代替旋转", "evo"), ("INF.2.2", "INF.2.3", "FP4 线性 kernel", "use"),
           ("INF.2.1", "INF.2.2", "按模块分精度", "use"), ("INF.1.2", "INF.2.1", "三值 = 极端 QAT", "evo"),
           ("INF.3.1", "INF.1.4", "同一 H⁻¹ 补偿", "pair"), ("INF.3.1", "INF.3.2", "常作 2:4 起点", "evo"),
           ("INF.3.3", "INF.3.5", "删维即低秩", "pair"), ("INF.3.4", "INF.3.1", "动态 vs 静态", "pair"),
           ("INF.1.4", "INF.1.7", "校准错补偿错", "cause"), ("INF.1.7", "INF.2.5", "掉点 > 2 分", "solve"),
           ("INF.2.5", "INF.2.1", "自蒸馏短 QAT", "evo"), ("INF.1.6", "INF.2.4", "训练期 FP8 qkv", "evo"),
           ("INF.2.2", "INF.1.8", "落成 NVFP4 包", "use")],
    cols=5, rows=5, card_w=196, row_gap=60, ids="INF.1–INF.3 · 18 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col, halo=col != "#FFFFFF")


def poly(pts, col, sw=1.8, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def dashed_h(y_, x0=48, x1=1152):
    f.line(x0, y_, x1, y_, "#D5DAE1", 1, dash=True)


def dashed_v(x_, y0_, y1_):
    f.line(x_, y0_, x_, y1_, "#D5DAE1", 1, dash=True)


def axes(x0, y0_, w, h, xlim, ylim, xt, yt, xlab="", log_x=False):
    lx = (lambda v: np.log10(v)) if log_x else (lambda v: v)

    def X(v):
        return x0 + (lx(v) - lx(xlim[0])) / (lx(xlim[1]) - lx(xlim[0])) * w

    def Y(v):
        return y0_ + h - (v - ylim[0]) / (ylim[1] - ylim[0]) * h

    f.line(x0, y0_ + h, x0 + w, y0_ + h, GRAY)
    f.line(x0, y0_, x0, y0_ + h, GRAY)
    for v, s in xt:
        f.line(X(v), y0_ + h, X(v), y0_ + h + 4, GRAY)
        N(X(v), y0_ + h + 16, s, MUTED, 9.5, "middle")
    for v, s in yt:
        f.line(x0 - 4, Y(v), x0, Y(v), GRAY)
        f.line(x0, Y(v), x0 + w, Y(v), "#EEF0F3", 0.8)
        N(x0 - 7, Y(v) + 3.5, s, MUTED, 9.5, "end")
    if xlab:
        N(x0 + w, y0_ + h + 32, xlab, MUTED, 9.5, "end")
    return X, Y


def fp4r(v):
    a = np.abs(v)
    return np.sign(v) * FP4[np.abs(a[..., None] - FP4).argmin(-1)]


def e4m3(v):
    return np.asarray(v, dtype=np.float32).astype(md.float8_e4m3fn).astype(np.float64)


def had(n):
    m = np.array([[1.]])
    while m.shape[0] < n:
        m = np.block([[m, m], [m, -m]])
    return m / np.sqrt(n)


def rel(a, b):
    return float(np.sum((a - b) ** 2) / np.sum(b ** 2))


# ================= ② 离群值：拆出去 / 搬给权重 / 旋转摊平 =================
rng = np.random.default_rng(0)
T_, C_, O_ = 256, 256, 128
X0 = rng.normal(0, 1, (T_, C_))
OUTL = [5, 23, 41, 100, 180]
X0[:, OUTL] *= rng.uniform(25, 45, len(OUTL))
W0 = rng.normal(0, 0.1, (C_, O_))
Y0 = X0 @ W0


def qsym(v, b, axis):
    m = 2 ** (b - 1) - 1
    s = np.abs(v).max(axis=axis, keepdims=True) / m
    s[s == 0] = 1
    return np.round(v / s) * s


def oerr(Yh):
    return float(np.linalg.norm(Y0 - Yh) / np.linalg.norm(Y0))


def wa(Xt, Wt, b):
    return oerr(qsym(Xt, b, 1) @ qsym(Wt, b, 0))


def smooth(a):
    s = np.abs(X0).max(0) ** a / np.abs(W0).max(1) ** (1 - a)
    return X0 / s, W0 * s[:, None]


ROT = np.diag(rng.choice([-1, 1], C_)) @ had(C_)
XS, WS = smooth(0.5)
VAR = {"原始": (X0, W0), "SmoothQuant α=0.5": (XS, WS), "随机 Hadamard 旋转": (X0 @ ROT, ROT.T @ W0)}
mask6 = np.abs(X0).max(0) > 6
METH = [("直接量化", wa(X0, W0, 8), wa(X0, W0, 4)),
        ("LLM.int8()：>6 走 FP16", oerr(X0[:, mask6] @ W0[mask6] + qsym(X0[:, ~mask6], 8, 1) @ qsym(W0[~mask6], 8, 0)), None),
        ("SmoothQuant α=0.5", wa(XS, WS, 8), wa(XS, WS, 4)),
        ("Hadamard 旋转", wa(X0 @ ROT, ROT.T @ W0, 8), wa(X0 @ ROT, ROT.T @ W0, 4)),
        ("Smooth + 旋转", wa(XS @ ROT, ROT.T @ WS, 8), wa(XS @ ROT, ROT.T @ WS, 4))]
ALPHA = np.linspace(0, 1, 21)
SWEEP = []
for a_ in ALPHA:
    xs_, ws_ = smooth(a_)
    SWEEP.append((oerr(qsym(xs_, 4, 1) @ ws_), oerr(xs_ @ qsym(ws_, 4, 0)), wa(xs_, ws_, 4)))
SWEEP = np.array(SWEEP)


def blockq(M, bs, mx=False):
    t, c = M.shape
    B = M.reshape(t, c // bs, bs)
    s = np.abs(B).max(-1, keepdims=True) / 6
    s[s == 0] = 1
    s = 2.0 ** np.ceil(np.log2(s)) if mx else s
    return (fp4r(B / s) * s).reshape(t, c)


def fp4_rot(bs, mx, g):
    if g == 0:
        return rel(blockq(X0, bs, mx), X0)
    hg = had(g)
    xr = (X0.reshape(T_, C_ // g, g) @ hg).reshape(T_, C_)
    back = (blockq(xr, bs, mx).reshape(T_, C_ // g, g) @ hg.T).reshape(T_, C_)
    return rel(back, X0)


GROUPS = [0, 16, 64, 256]
FP4ROT = {k: [fp4_rot(bs, mx, g) for g in GROUPS] for k, bs, mx in
          (("NVFP4 · 16 块", 16, False), ("MXFP4 · 32 块 2ᵏ scale", 32, True), ("FP4 · 每 token 一个 scale", 256, False))}

H2 = 790
y0 = y
c = f.section(y, H2, "② 离群值：几个通道大 30–45 倍；拆出去、搬给权重、旋转摊平，三条路误差差几倍",
              "INF.1.3 · INF.1.5 · INF.1.1")
H(60, c + 8, "a. 同一批激活，三种处理后的每通道 max|X|（上）与 max|W|（下），同一纵轴")
xmax_all = max(np.abs(v[0]).max() for v in VAR.values())
wmax_all = max(np.abs(v[1]).max() for v in VAR.values())
for k, (nm, (xv, wv)) in enumerate(VAR.items()):
    bx = 70 + k * 210
    col = [RED, GREEN, BLUE][k]
    N(bx, c + 34, nm, col, 10.5, weight="bold")
    mx_c, mw_c = np.abs(xv).max(0), np.abs(wv).max(1)
    f.line(bx, c + 140, bx + 190, c + 140, GRAY)
    f.line(bx, c + 196, bx + 190, c + 196, GRAY)
    d = "".join(f"M{bx + (i + .5) * 190 / C_:.2f} {c + 140:.1f} V{c + 140 - v / xmax_all * 92:.1f} " for i, v in enumerate(mx_c))
    f.path(d, col, 0.8)
    d = "".join(f"M{bx + (i + .5) * 190 / C_:.2f} {c + 196:.1f} V{c + 196 - v / wmax_all * 40:.1f} " for i, v in enumerate(mw_c))
    f.path(d, GRAY, 0.8)
    N(bx, c + 212, f"X 最大 {mx_c.max():.0f} · 中位 {np.median(mx_c):.1f}", INK, 10, weight="bold")
    N(bx, c + 228, f"W 最大 {mw_c.max():.2f} · 中位 {np.median(mw_c):.2f}", MUTED, 10)
N(70, c + 246, "Smooth：离群通道 ÷s、对应 W 行 ×s（s 并进 LayerNorm）；旋转：XR、RᵀW，RRᵀ = I 输出不变", MUTED, 10)
BX = 730
dashed_v(BX - 24, c + 4, c + 262)
H(BX, c + 8, "b. 同一层输出相对误差（本例算得）")
N(BX, c + 26, "逐 token 激活 × 逐输出通道权重，对称量化", MUTED, 10)
f.rect(BX + 230, c + 34, 12, 10, BLUE, "none", 0, 2)
N(BX + 246, c + 43, "W8A8", BLUE, 10, weight="bold")
f.rect(BX + 300, c + 34, 12, 10, ORANGE, "none", 0, 2)
N(BX + 316, c + 43, "W4A4", ORANGE, 10, weight="bold")
for k, (nm, e8, e4) in enumerate(METH):
    yy = c + 56 + k * 40
    N(BX + 150, yy + 17, nm, INK, 10.5, "end", "bold")
    f.rect(BX + 158, yy + 2, max(e8 * 100 / 25 * 200, 1.5), 12, BLUE, "none", 0, 2)
    N(BX + 164 + e8 * 100 / 25 * 200, yy + 12, f"{e8 * 100:.1f}%", BLUE, 9.5, weight="bold")
    if e4 is None:
        N(BX + 164, yy + 27, "W4A4 不适用：FP16 部分仍是 16 位", MUTED, 9.5)
    else:
        f.rect(BX + 158, yy + 17, e4 * 100 / 25 * 200, 12, ORANGE, "none", 0, 2)
        N(BX + 164 + e4 * 100 / 25 * 200, yy + 27, f"{e4 * 100:.1f}%", ORANGE, 9.5, weight="bold")
N(BX, c + 262, "int8() 误差最小但 kernel 不规则、慢；后三条保住规则 GEMM", MUTED, 10)
dashed_h(c + 274)
r2 = c + 286
H(60, r2 + 8, "c. 迁移强度 α 把难度在激活和权重之间分（W4A4，本例算得）")
X_, Y_ = axes(110, r2 + 30, 400, 150, (0, 1), (0, 0.25), [(v, f"{v:g}") for v in (0, .25, .5, .75, 1)],
              [(v, f"{v * 100:.0f}%") for v in (0, .1, .2)], "α")
for j, (nm, col) in enumerate((("只量化激活", ORANGE), ("只量化权重", BLUE), ("两边都量化", RED))):
    poly([(X_(a_), Y_(SWEEP[i, j])) for i, a_ in enumerate(ALPHA)], col, 2.2 if j == 2 else 1.6)
    N(X_(1) + 6, Y_(SWEEP[-1, j]) + 4 + (8 if j == 1 else 0) - (6 if j == 2 else 0), nm, col, 10, weight="bold")
ib = int(np.argmin(SWEEP[:, 2]))
f.dot(X_(ALPHA[ib]), Y_(SWEEP[ib, 2]), 4.5, RED, RED)
N(X_(ALPHA[ib]), Y_(SWEEP[ib, 2]) + 20, f"最优 α = {ALPHA[ib]:.2f}：{SWEEP[ib, 2] * 100:.1f}%", RED, 10, "middle", "bold")
N(110, r2 + 230, "α = 0 难度全留在激活，α = 1 全搬给权重；材料：α 通常 0.5", MUTED, 10)
DX = 730
dashed_v(DX - 24, r2 + 4, r2 + 240)
H(DX, r2 + 8, "d. FP4 块越小，旋转越没用（激活 FP4 相对 MSE，本例算得）")
X_, Y_ = axes(DX + 40, r2 + 30, 300, 150, (0, 3), (0, 0.04), [(i, s) for i, s in enumerate(["不旋转", "H16", "H64", "H256"])],
              [(v, f"{v * 100:.0f}%") for v in (0, .01, .02, .03, .04)], "Hadamard 组大小")
for (nm, vals), col in zip(FP4ROT.items(), (GREEN, ORANGE, PURPLE)):
    poly([(X_(i), Y_(v)) for i, v in enumerate(vals)], col, 2)
    for i, v in enumerate(vals):
        f.dot(X_(i), Y_(v), 3, col, col)
nv, mx_ = FP4ROT["NVFP4 · 16 块"], FP4ROT["MXFP4 · 32 块 2ᵏ scale"]
pt = FP4ROT["FP4 · 每 token 一个 scale"]
N(DX + 40, r2 + 228, f"NVFP4-16：{nv[0] * 100:.2f}% → 加旋转 {nv[1] * 100:.2f}%，反而变差", GREEN, 10, weight="bold")
N(DX + 40, r2 + 244, f"MXFP4-32：{mx_[0] * 100:.2f}% → {mx_[1] * 100:.2f}%；每 token：{pt[0] * 100:.1f}% → {pt[3] * 100:.1f}%", ORANGE, 10, weight="bold")
for k, ((nm, _), col) in enumerate(zip(FP4ROT.items(), (GREEN, ORANGE, PURPLE))):
    f.line(X_(1.55), Y_(0.039) + k * 15, X_(1.75), Y_(0.039) + k * 15, col, 2)
    N(X_(1.8), Y_(0.039) + k * 15 + 4, nm, col, 9.5, weight="bold")
N(X_(1.55), Y_(0.039) + 56, "小块已把离群隔在一个块里，", MUTED, 9.5)
N(X_(1.55), Y_(0.039) + 70, "旋转把它摊进多个块，反抬 scale", MUTED, 9.5)
dashed_h(r2 + 262)
e0 = r2 + 274
H(60, e0 + 8, "e. 演进：每一步对准前者的弱点")
EVO = [("2022 LLM.int8()", "幅值 > 6 的维度拆出走 FP16，其余向量级 INT8", "约 0.1% 维度 FP16 即零掉点；kernel 慢", BLUE),
       ("2022 SmoothQuant", "不绕开离群而是消掉：s 离线并进 LayerNorm", "W8A8 近无损，吞吐约 1.5×、显存减半", GREEN),
       ("2024 QuaRot", "迁移到 4-bit 不够 → 随机 Hadamard，down_proj 在线 FWHT", "端到端 W4A4KV4", GREEN),
       ("2024 SpinQuant", "随机旋转方差大 → Cayley 优化学 R", "W4A4KV4 更稳、掉点更小", GREEN),
       ("2023–25 FP8 W8A8", "Hopper 原生 E4M3，动态范围大，几乎不用平滑", "生产主流，INT8 退居旧卡", ORANGE),
       ("2026 M4 1D-16", "块已隔离离群（见 d）→ routed expert 不加 Hadamard", "1D-16 块 FP4 直接上", PURPLE)]
for k, (nm, what, eff, col) in enumerate(EVO):
    yy = e0 + 26 + k * 22
    N(60, yy + 12, nm, col, 10.5, weight="bold")
    N(210, yy + 12, what, INK, 10.5)
    N(700, yy + 12, "✓ " + eff, GREEN, 10.5, weight="bold")
y = y0 + H2 + 20

# ================= ③ 只量化权重：RTN / AWQ / GPTQ =================
rng = np.random.default_rng(1)
NN, II, OO, GG = 1024, 128, 64, 32
WQ = rng.normal(0, 1, (OO, II)) * 0.05


def calib(seed, outl, corr, sample=0):
    lm = np.random.default_rng(seed).normal(0, 1, (II, 16))
    r_ = np.random.default_rng(100 + sample)
    z = r_.normal(0, 1, (NN, 16)) @ lm.T * corr + r_.normal(0, 1, (NN, II))
    z[:, outl] *= 8
    return z


def qgroup(w, b):
    mx, mn = w.max(1, keepdims=True), w.min(1, keepdims=True)
    s = (mx - mn) / (2 ** b - 1)
    s[s == 0] = 1
    z = np.round(-mn / s)
    return (np.clip(np.round(w / s) + z, 0, 2 ** b - 1) - z) * s


def rtn(w, b):
    q = w.copy()
    for g in range(0, II, GG):
        q[:, g:g + GG] = qgroup(w[:, g:g + GG], b)
    return q


def gptq(w, xc, b):
    h = 2 * xc.T @ xc / len(xc)
    h += 0.01 * np.mean(np.diag(h)) * np.eye(II)
    hi = np.linalg.cholesky(np.linalg.inv(h)).T
    wc, q = w.copy(), np.zeros_like(w)
    for i in range(II):
        if i % GG == 0:
            mx, mn = wc[:, i:i + GG].max(1), wc[:, i:i + GG].min(1)
            s = (mx - mn) / (2 ** b - 1)
            z = np.round(-mn / s)
        q[:, i] = (np.clip(np.round(wc[:, i] / s) + z, 0, 2 ** b - 1) - z) * s
        e = (wc[:, i] - q[:, i]) / hi[i, i]
        wc[:, i + 1:] -= np.outer(e, hi[i, i + 1:])
    return q


def werr(q, xt):
    return float(np.linalg.norm(xt @ (WQ - q).T) / np.linalg.norm(xt @ WQ.T))


def awq(xc, b):
    m = np.abs(xc).mean(0)
    best = None
    for a_ in np.linspace(0, 1, 21):
        s = m ** a_
        s /= np.sqrt(s.max() * s.min())
        q = rtn(WQ * s, b) / s
        e = werr(q, xc)
        if best is None or e < best[0]:
            best = (e, q)
    return best[1]


XA = calib(2, [3, 50, 90], 1.0)
XB = calib(3, [3, 50, 90, 17, 111], 2.0)
XT = calib(3, [3, 50, 90, 17, 111], 2.0, 1)
BITS = {b: (werr(rtn(WQ, b), XT), werr(awq(XB, b), XT), werr(gptq(WQ, XB, b), XT)) for b in (2, 3, 4)}
CAL = [("RTN（不用校准）", werr(rtn(WQ, 3), XT), GRAY), ("AWQ · 通用校准", werr(awq(XA, 3), XT), BLUE),
       ("AWQ · 同分布校准", BITS[3][1], BLUE), ("GPTQ · 通用校准", werr(gptq(WQ, XA, 3), XT), RED),
       ("GPTQ · 同分布校准", BITS[3][2], GREEN)]

Hh = np.array([[1, .9, .8], [.9, 1, .9], [.8, .9, 1.]])
w3 = np.array([0.62, 0.31, -0.45])
qf = lambda v: np.round(v / 0.25) * 0.25  # noqa: E731
rtn3 = qf(w3)
e_rtn = float((w3 - rtn3) @ Hh @ (w3 - rtn3))
wtmp, qg3, hist = w3.copy(), np.zeros(3), [w3.copy()]
for j in range(3):
    Hi = np.linalg.inv(Hh[j:, j:])
    qg3[j] = qf(wtmp[j])
    wtmp[j + 1:] -= (wtmp[j] - qg3[j]) / Hi[0, 0] * Hi[0, 1:]
    hist.append(wtmp.copy())
e_g = float((w3 - qg3) @ Hh @ (w3 - qg3))

H3 = 700
y0 = y
c = f.section(y, H3, "③ 只量化权重：GPTQ 把舍入误差推给后面的列；校准集选错，补偿方向就错",
              "INF.1.4 · INF.1.7")
H(60, c + 8, "a. GPTQ 一步步：一行 3 个权重，输入通道相关 0.8–0.9，格点 0.25（示意数，现算）")
N(150, c + 50, "逐个四舍五入", RED, 11, "end", "bold")
f.vec(160, c + 30, list(w3), kind="ffn", cell=44)
N(300, c + 52, "→", INK, 14, "middle", "bold")
f.vec(320, c + 30, list(rtn3), kind="gray", cell=44)
N(470, c + 52, f"输出误差 eᵀHe = {e_rtn:.4f}", RED, 11.5, weight="bold")
gy = c + 86
N(150, gy + 26, "GPTQ 逐列", GREEN, 11, "end", "bold")
for k in range(3):
    xx = 160 + k * 190
    for cc in range(3):
        frozen, hot_ = cc < k, k > 0 and cc >= k
        f.rect(xx + cc * 44, gy, 44, 44, "#E5E7EB" if frozen else KIND["ffn"][0],
               RED if hot_ else (GRAY if frozen else KIND["ffn"][1]), 1.6 if hot_ else 1)
        N(xx + cc * 44 + 22, gy + 26, f"{qg3[cc]:g}" if frozen else f"{hist[k][cc]:.2f}", MUTED if frozen else INK, 10.5,
          "middle", "bold")
    if k < 2:
        f.arrow(xx + 136, gy + 22, xx + 186, gy + 22, GREEN, 1.2)
        N(xx + 161, gy + 14, f"量化第 {k + 1} 列", GREEN, 9, "middle")
        N(xx + 161, gy + 40, "误差推给后面", GREEN, 9, "middle")
f.arrow(722, gy + 22, 742, gy + 22, GREEN, 1.2)
f.vec(746, gy, list(qg3), kind="gray", cell=44)
N(890, gy + 18, f"eᵀHe = {e_g:.4f}", GREEN, 11.5, weight="bold")
N(890, gy + 36, f"降 {e_rtn / e_g:.0f}×（第 2 列故意向上取）", GREEN, 10.5, weight="bold")
N(160, gy + 62, "灰格 = 已量化冻结；红框 = 被 H⁻¹ 补偿更新的未量化列；H = 2XXᵀ 来自校准集", MUTED, 10)
dashed_h(gy + 76)
r2 = gy + 88
H(60, r2 + 8, "b. 同一层（128→64，5 个离群输入通道）：比特 × 方法")
N(60, r2 + 24, "输出相对误差 ‖X(W−Ŵ)ᵀ‖/‖XWᵀ‖，组 32，本例算得", MUTED, 10)
X_, Y_ = axes(110, r2 + 40, 380, 150, (0, 3), (0, 0.45), [(i + .5, f"{b} bit") for i, b in enumerate((2, 3, 4))],
              [(v, f"{v * 100:.0f}%") for v in (0, .1, .2, .3, .4)])
for i, b in enumerate((2, 3, 4)):
    for j, (v, col) in enumerate(zip(BITS[b], (GRAY, BLUE, GREEN))):
        bx = X_(i + .5) - 45 + j * 31
        f.rect(bx, Y_(v), 28, Y_(0) - Y_(v), col, "none", 0, 2)
        N(bx + 14, Y_(v) - 4, f"{v * 100:.0f}" if v >= 0.1 else f"{v * 100:.1f}", col, 9, "middle", "bold")
for j, (nm, col) in enumerate((("RTN", GRAY), ("AWQ", BLUE), ("GPTQ", GREEN))):
    f.rect(380 + j * 0, r2 + 44 + j * 16, 10, 10, col, "none", 0, 2)
    N(394, r2 + 53 + j * 16, nm, col, 10, weight="bold")
N(110, r2 + 230, f"3 bit：RTN {BITS[3][0] * 100:.1f}% → AWQ {BITS[3][1] * 100:.1f}% → GPTQ {BITS[3][2] * 100:.1f}%", INK, 10.5,
  weight="bold")
CX = 600
dashed_v(CX - 24, r2 + 4, r2 + 240)
H(CX, r2 + 8, "c. 3 bit，测在推理 CoT 分布上：校准集换成通用文本会怎样")
N(CX, r2 + 24, "通用校准 = 另一种协方差、少 2 个离群通道（本例算得）", MUTED, 10)
for k, (nm, v, col) in enumerate(CAL):
    yy = r2 + 40 + k * 30
    N(CX + 140, yy + 15, nm, col if col != GRAY else INK, 10.5, "end", "bold")
    f.rect(CX + 148, yy + 3, v * 100 / 25 * 240, 16, col, "none", 0, 3, op=0.55 if "通用" in nm else 1)
    N(CX + 154 + v * 100 / 25 * 240, yy + 15, f"{v * 100:.1f}%", col if col != GRAY else INK, 10.5, weight="bold")
f.line(CX + 148 + CAL[0][1] * 100 / 25 * 240, r2 + 38, CX + 148 + CAL[0][1] * 100 / 25 * 240, r2 + 194, GRAY, 1, dash=True)
N(CX, r2 + 212, "✗ GPTQ 通用校准比 RTN 还差：补偿方向按错的协方差拟合", RED, 10.5, weight="bold")
N(CX, r2 + 230, "✓ AWQ 只搜每通道缩放、不求逆，换校准集几乎不动", BLUE, 10.5, weight="bold")
dashed_h(r2 + 248)
r3 = r2 + 260
H(60, r3 + 8, "d. 为什么 PPL 无损 ≠ 推理无损：误差沿长 CoT 级联（示意）")
X_, Y_ = axes(110, r3 + 30, 380, 110, (0, 4000), (0, 1), [(v, f"{v:,}") for v in (0, 1000, 2000, 3000, 4000)],
              [(v, f"{v * 100:.0f}%") for v in (0, .5, 1)], "CoT token 数")
for p, col in ((1e-4, GREEN), (5e-4, ORANGE), (1e-3, RED)):
    Ls = np.linspace(0, 4000, 41)
    poly([(X_(L_), Y_((1 - p) ** L_)) for L_ in Ls], col, 2)
    N(X_(4000) + 6, Y_((1 - p) ** 4000) + 4, f"每 token 翻转 {p * 100:g}%", col, 9.5, weight="bold")
N(110, r3 + 192, "纵轴 = 整条链一次都没走偏的概率 (1 − p)ᴸ；PPL 只看单步平均，看不见这条曲线", MUTED, 10)
N(CX, r3 + 30, "放行标准（材料）", INK, 11, weight="bold")
for k, (s, col) in enumerate((("看业务 Pass@1、长文检索、JSON 合法率，不只看 PPL", INK),
                               ("SwiGLU 极端离群让 4-bit 误差集中；逐层看 SQNR 找 down_proj", INK),
                               ("长 CoT 雪崩：每步 0.5% logits 误差在上千 token 里放大", INK),
                               ("4-bit 后推理掉点 > 2 分 → 触发 QAT-OPD 救场（见 ⑤ d）", RED),
                               ("校准集换成模型自己生成的同分布 CoT 轨迹", GREEN))):
    N(CX, r3 + 52 + k * 20, "· " + s, col, 10.5, weight="bold" if col != INK else "normal")
N(CX, r3 + 162, "演进：OBQ → GPTQ（175B 约 4 GPU 小时）→ AWQ（约 1% 显著通道，", DARK, 10)
N(CX, r3 + 178, "MLSys 2024 最佳）→ OmniQuant 学裁剪 → SignRound 学舍入偏移", DARK, 10)
y = y0 + H3 + 20

# ================= ④ 格式：同一组数在 INT4 / MXFP4 / NVFP4 / FP8 =================
rng = np.random.default_rng(7)
xs32 = np.round(rng.normal(0, 0.6, 32), 2)
xs32[11] = 3.1
s_int = np.abs(xs32).max() / 7
s_mx = 2.0 ** np.ceil(np.log2(np.abs(xs32).max() / 6))
s_nv = [float(e4m3(np.abs(xs32[b * 16:b * 16 + 16]).max() / 6)) for b in range(2)]
q_int = np.round(xs32 / s_int) * s_int
q_mx = fp4r(xs32 / s_mx) * s_mx
q_nv = np.concatenate([fp4r(xs32[b * 16:b * 16 + 16] / s_nv[b]) * s_nv[b] for b in range(2)])
q_f8 = e4m3(xs32)
all8 = np.unique(np.arange(256, dtype=np.uint8).view(md.float8_e4m3fn).astype(np.float64))
all8 = all8[np.isfinite(all8)]
FMT = [("INT4 · 32 元素一个 scale", [np.arange(-7, 8) * s_int], q_int, RED, f"scale = 3.1/7 = {s_int:.3f}，等距 15 格"),
       ("MXFP4 · 32 块，scale 取 2ᵏ", [np.concatenate([-FP4, FP4]) * s_mx], q_mx, ORANGE, f"scale = 2^⌈log₂(3.1/6)⌉ = {s_mx:g}，大值处稀"),
       ("NVFP4 · 16 块，E4M3 scale", [np.concatenate([-FP4, FP4]) * s for s in s_nv], q_nv, GREEN,
        f"前 16 个 scale {s_nv[0]:g}、后 16 个 {s_nv[1]:g}：各贴各的"),
       ("FP8 E4M3（参照）", [all8], q_f8, BLUE, "3 位尾数，格点密")]
rngw = np.random.default_rng(7)
Wb = rngw.normal(0, 1, (256, 256)) * np.exp(rngw.normal(0, 0.8, (256, 1)))


def q1d(w, bs, pow2=False):
    B = w.reshape(256, 256 // bs, bs)
    s = np.abs(B).max(-1, keepdims=True) / 6
    s = 2.0 ** np.ceil(np.log2(s)) if pow2 else e4m3(s)
    return (fp4r(B / s) * s).reshape(256, 256)


def q2d(w, bs=16):
    B = w.reshape(256 // bs, bs, 256 // bs, bs)
    s = e4m3(np.abs(B).max((1, 3), keepdims=True) / 6)
    return (fp4r(B / s) * s).reshape(256, 256)


SHAPE = [("1D-16（NVFP4）", rel(q1d(Wb, 16), Wb), GREEN), ("1D-32，E4M3 scale", rel(q1d(Wb, 32), Wb), ORANGE),
         ("MXFP4：1D-32，2ᵏ scale", rel(q1d(Wb, 32, True), Wb), ORANGE), ("2D 16×16 方块", rel(q2d(Wb), Wb), RED)]
P2 = rng.normal(0, 1, (4000, 2)) @ np.array([[1, .85], [0, .45]])


def lloyd(v, k=4):
    cc = np.quantile(v, np.linspace(.1, .9, k))
    for _ in range(50):
        a_ = np.abs(v[:, None] - cc).argmin(1)
        cc = np.array([v[a_ == j].mean() for j in range(k)])
    return cc


gx, gy_ = lloyd(P2[:, 0]), lloyd(P2[:, 1])
P2s = np.stack([gx[np.abs(P2[:, 0, None] - gx).argmin(1)], gy_[np.abs(P2[:, 1, None] - gy_).argmin(1)]], 1)
CB = P2[rng.choice(4000, 16, replace=False)]
for _ in range(100):
    a_ = ((P2[:, None] - CB) ** 2).sum(-1).argmin(1)
    CB = np.array([P2[a_ == j].mean(0) if np.any(a_ == j) else CB[j] for j in range(16)])
P2v = CB[((P2[:, None] - CB) ** 2).sum(-1).argmin(1)]
mse_s, mse_v = float(np.mean((P2 - P2s) ** 2)), float(np.mean((P2 - P2v) ** 2))
Kc = rng.normal(0, 1, (128, 32))
Kc[:, [4, 19]] *= 10
Vc = rng.normal(0, 1, (128, 32))


def q2bit(M, axis):
    mx, mn = M.max(axis, keepdims=True), M.min(axis, keepdims=True)
    s = (mx - mn) / 3
    return np.round((M - mn) / s) * s + mn


KV = [("Key · 逐 token", rel(q2bit(Kc, 1), Kc), RED), ("Key · 逐通道", rel(q2bit(Kc, 0), Kc), GREEN),
      ("Value · 逐 token", rel(q2bit(Vc, 1), Vc), GREEN), ("Value · 逐通道", rel(q2bit(Vc, 0), Vc), RED)]

H4 = 610
y0 = y
c = f.section(y, H4, "④ 格式：同样 4 bit，误差差 5 倍看块长和 scale；2 bit 靠码本；Key 要按通道量",
              "INF.2.2 · INF.1.2 · INF.1.6 · INF.1.8")
H(60, c + 8, "a. 同一组 32 个权重（含一个 3.1 的离群值，模拟）落到四种格点上")
LX0, LX1, LO, HI = 250, 690, -3.3, 3.3
lx = lambda v: LX0 + (v - LO) / (HI - LO) * (LX1 - LX0)  # noqa: E731
for k, (nm, grids, q, col, note) in enumerate(FMT):
    yy = c + 48 + k * 50
    N(240, yy + 4, nm, col, 10.5, "end", "bold")
    N(240, yy + 20, note, MUTED, 9, "end")
    f.line(LX0, yy, LX1, yy, "#C3C9D3", 1)
    for gi, g in enumerate(grids):
        for v in g:
            if LO <= v <= HI:
                y1, y2 = (yy - 7, yy) if gi == 0 else (yy, yy + 7)
                f.line(lx(v), y1, lx(v), y2, col, 0.9 if len(g) < 100 else 0.5)
    for i, v in enumerate(xs32):
        low = len(grids) == 2 and i >= 16
        f.dot(lx(v), yy + 12 if low else yy - 12, 2.2, "#FFFFFF" if low else INK, INK, 0.9)
    N(LX1 + 10, yy + 4, f"相对 MSE {rel(q, xs32) * 100:.2f}%", col, 10.5, weight="bold")
for v in (-3, -2, -1, 0, 1, 2, 3):
    N(lx(v), c + 230, f"{v:g}", MUTED, 9, "middle")
N(LX0, c + 246, "竖线 = 可表示的值；NVFP4 上方竖线 / 黑点是前 16 个，下方竖线 / 白点是后 16 个", MUTED, 9.5)
BX = 840
dashed_v(BX - 20, c + 4, c + 256)
H(BX, c + 8, "b. 块的形状（256×256 权重，行间幅度")
H(BX, c + 26, "差 e^{N(0,0.8)}，FP4 相对 MSE，本例算得）")
for k, (nm, v, col) in enumerate(SHAPE):
    yy = c + 44 + k * 34
    N(BX, yy + 12, nm, col, 10.5, weight="bold")
    f.rect(BX, yy + 17, v * 100 / 3 * 200, 10, col, "none", 0, 2)
    N(BX + 6 + v * 100 / 3 * 200, yy + 26, f"{v * 100:.2f}%", col, 10, weight="bold")
N(BX, c + 196, "方块混进 16 个输出通道，大行撑大", INK, 10)
N(BX, c + 212, "整块 scale；M4 反向用 BF16，不需方块", INK, 10)
N(BX, c + 228, "保转置对齐，所以选 1D-16", INK, 10)
dashed_h(c + 262)
r2 = c + 274
H(60, r2 + 8, "c. 2 bit / 维：16 个点怎么放（相关高斯，模拟）")
for k, (nm, pts_, mse, col) in enumerate((("标量：每维 4 级 → 4×4 方阵", np.array([[a_, b_] for a_ in gx for b_ in gy_]), mse_s, RED),
                                          ("向量码本：k-means 16 码字", CB, mse_v, GREEN))):
    cx, cy = 150 + k * 230, r2 + 120
    f.rect(cx - 90, cy - 80, 180, 160, "#FFFFFF", "#E3E6EB", 0.8)
    for p in P2[:500]:
        f.dot(cx + p[0] * 26, cy - p[1] * 26, 1.3, "#C3C9D3", "#C3C9D3", 0)
    for p in pts_:
        f.dot(cx + p[0] * 26, cy - p[1] * 26, 3.6, col, col)
    N(cx, r2 + 30, nm, col, 10.5, "middle", "bold")
    N(cx, r2 + 220, f"MSE {mse:.3f}", col, 11, "middle", "bold")
N(60, r2 + 244, f"方阵一半点落在没数据的角上；码本贴着分布放，MSE ↓ {mse_s / mse_v:.1f}×", INK, 10)
N(60, r2 + 260, "代价：查表解码，GPU 上不如规则 INT4 快；三值 BitNet b1.58 要从头训", MUTED, 10)
KX = 540
dashed_v(KX - 20, r2 + 4, r2 + 270)
H(KX, r2 + 8, "d. KV cache 2 bit：Key 有固定离群通道，Value 没有（模拟）")
for i_ in range(12):
    for j_ in range(32):
        a_ = min(1.0, abs(Kc[i_, j_]) / 12)
        rgb = tuple(int(255 - (255 - c_) * max(a_, 0.08)) for c_ in (224, 137, 58))
        f.rect(KX + j_ * 8, r2 + 28 + i_ * 8, 7, 7, "#%02X%02X%02X" % rgb, "none", 0)
N(KX, r2 + 136, "Key 前 12 个 token × 32 通道", MUTED, 9.5)
N(KX, r2 + 150, "两列深色 = 离群通道", MUTED, 9.5)
for k, (nm, v, col) in enumerate(KV):
    yy = r2 + 30 + k * 28
    N(KX + 400, yy + 13, nm, col, 10.5, "end", "bold")
    f.rect(KX + 408, yy + 3, v * 100 / 40 * 150, 14, col, "none", 0, 3)
    N(KX + 414 + v * 100 / 40 * 150, yy + 14, f"{v * 100:.0f}%", col, 10, weight="bold")
N(KX + 300, r2 + 150, "相对 MSE；KIVI：K 按通道、V 按 token", INK, 10, weight="bold")
N(KX, r2 + 178, "材料：KIVI 2-bit 近乎无损、峰值显存 ↓ 约 2.6×；KVQuant 在 RoPE 前量化 Key，", INK, 10)
N(KX, r2 + 194, "3-bit 近无损，1 卡 1M、8 卡 10M 上下文；H100/H200 上线 FP8 KV", INK, 10)
N(KX, r2 + 210, "M4 训练期 qkv 就是 FP8 E4M3，推理零额外 PTQ 损失；KV 块 16×256×int8 = 4 KiB", INK, 10)
N(KX, r2 + 230, "✗ 短任务看不出，长文多针检索才暴露，上线前必测", RED, 10.5, weight="bold")
P = 2.74
N(KX, r2 + 254, "M4 2.74T 参数：routed expert 98% 用 FP4、attn / shared 用 FP8", DARK, 10, weight="bold")
N(KX, r2 + 270, f"→ 权重约 {P:.2f} → {P * .98 * .5 + P * .02:.2f} TB（相对全 FP8，估算，未计 scale）", DARK, 10, weight="bold")
y = y0 + H4 + 20

# ================= ⑤ QAT：阶段 × 属性 =================
H5 = 590
y0 = y
c = f.section(y, H5, "⑤ QAT：M4 从 1M mid-training 起，训练前向、rollout、部署同一个量化器",
              "INF.2.1 · INF.2.3 · INF.2.4 · INF.2.5")
H(60, c + 8, "a. 阶段列 × 属性行（M4 做法；起点覆盖比例按 M4 §1 算力比例推算）")
COLS = [("预训练", 200, 380), ("1M mid-training", 384, 560), ("SFT", 564, 700), ("RL", 704, 880), ("部署", 884, 1140)]
for nm, x0_, x1_ in COLS:
    f.rect(x0_, c + 22, x1_ - x0_, 22, "#EEF1F5", "none", 0, 4)
    N((x0_ + x1_) / 2, c + 37, nm, INK, 10.5, "middle", "bold")


def span(row_y, i0, i1, s, fill, st, h=22, size=10):
    x0_, x1_ = COLS[i0][1], COLS[i1][2]
    f.rect(x0_ + 2, row_y, x1_ - x0_ - 4, h, fill, st, 1, 5)
    N((x0_ + x1_) / 2, row_y + h / 2 + 4, s, INK, size, "middle")


N(190, c + 66, "QAT 起点", INK, 10.5, "end", "bold")
START = [("PTQ", 4, 4, "#FBE3E1", RED, "部署时第一次见量化 · 0%"), ("只在 RL", 3, 4, "#FDEBD3", ORANGE, "约 15%（推算）"),
         ("M4", 1, 4, "#DFF3E4", GREEN, "约 24%：mid-training → SFT → RL → 部署"), ("从头 QAT / 三值", 0, 4, "#ECE6FA", PURPLE, "100%，代价最高")]
for k, (nm, i0, i1, fill, st, s) in enumerate(START):
    yy = c + 54 + k * 22
    N(COLS[i0][1] - 6, yy + 14, nm, st, 9.5, "end", "bold") if i0 > 0 else N(196, yy + 14, nm, st, 9.5, "end", "bold")
    span(yy, i0, i1, s, fill, st, 18, 9.5)
ry = c + 148
ROWS = [("线性层前向", [(0, 0, "BF16", "#F6F7F9", GRAY), (1, 4, "routed expert：1D-16 块 FP4（98% 参数）；attention / shared：FP8", "#FDEBD3", ORANGE)]),
        ("线性层反向", [(0, 0, "BF16", "#F6F7F9", GRAY), (1, 3, "BF16 GEMM，操作数用前向的反量化值 Q(x)、Q(W)", "#DCEBFA", BLUE),
                     (4, 4, "无反向", "#F6F7F9", GRAY)]),
        ("注意力", [(0, 0, "BF16", "#F6F7F9", GRAY), (1, 4, "qkv FP8 E4M3 无块缩放（QK-Norm 限幅）· indexer q/k FP4 → 反量化 → BF16 打分", "#ECE6FA", PURPLE)]),
        ("量化器", [(1, 4, "同一个量化器：训练前向 = RL rollout = 线上部署 → 消除训推量化不一致", "#DFF3E4", GREEN)])]
for k, (nm, cells_) in enumerate(ROWS):
    yy = ry + k * 30
    N(190, yy + 15, nm, INK, 10.5, "end", "bold")
    for i0, i1, s, fill, st in cells_:
        span(yy, i0, i1, s, fill, st)
N(200, ry + 132, "RL 尤其要一致：rollout 分布直接决定梯度；材料：覆盖约 24% 已拿到大部分收益，再往前提收益递减", MUTED, 10)
dashed_h(ry + 146)
r2 = ry + 158
H(60, r2 + 8, "b. STE：台阶的真导数几乎处处为 0")
X_, Y_ = axes(90, r2 + 30, 230, 130, (-2, 2), (-2, 2), [(v, f"{v:g}") for v in (-2, -1, 0, 1, 2)],
              [(v, f"{v:g}") for v in (-2, 0, 2)], "w")
xs_ = np.linspace(-2, 2, 400)
qs = np.clip(np.round(xs_ * 2) / 2, -1.5, 1.5)
poly([(X_(a_), Y_(b_)) for a_, b_ in zip(xs_, qs)], ORANGE, 2)
poly([(X_(-1.5), Y_(-1.5)), (X_(1.5), Y_(1.5))], GREEN, 1.6, dash=True)
N(X_(-1.9), Y_(1.7), "前向 ŵ = Q(w)", ORANGE, 10, weight="bold")
N(X_(0.15), Y_(-1.2), "反向当作 ŵ = w", GREEN, 10, weight="bold")
N(90, r2 + 196, "∂L/∂w ≈ ∂L/∂ŵ（裁剪区间外置 0）", GREEN, 10, weight="bold")
N(90, r2 + 212, "M4：对反量化值求导，梯度对应真实前向", MUTED, 10)
KX = 400
dashed_v(KX - 20, r2 + 4, r2 + 232)
H(KX, r2 + 8, "c. FP4 量化融进一个 kernel（M4 FC1，K = 7168）")
for k, (nm, v, col) in enumerate((("两步：写回 BF16 再读回打包", 47044, RED), ("融合：寄存器里一次完成", 18372, GREEN))):
    yy = r2 + 28 + k * 30
    N(KX, yy + 12, nm, col, 10, weight="bold")
    f.rect(KX, yy + 16, v / 47044 * 230, 10, col, "none", 0, 2)
    N(KX + 6 + v / 47044 * 230, yy + 25, f"{v:,} B/token", col, 9.5, weight="bold")
N(KX, r2 + 108, "3×14336 + 4036 vs 14336 + 4036 → 流量 ↓ 2.56×", INK, 10)
xv = 2.5009765625


def bf16(v):
    b = struct.unpack(">I", struct.pack(">f", v))[0]
    b = (b + 0x7FFF + ((b >> 16) & 1)) & 0xFFFF0000
    return struct.unpack(">f", struct.pack(">I", b))[0]


def fp4_even(v):
    return sorted(FP4, key=lambda g: (abs(g - v), [0, 1, 0, 1, 0, 1, 0, 1][list(FP4).index(g)]))[0]


b1 = bf16(xv)
r_two, r_one = fp4_even(b1), fp4_even(xv)
f.numberline(KX + 10, r2 + 150, 300, 2, 3, 0.5, [], "", INK, True)
for v, col in ((xv, INK), (b1, RED)):
    f.dot(KX + 10 + (v - 2) * 300, r2 + 150, 4, "#FFFFFF", col)
f.dot(KX + 10 + (r_two - 2) * 300, r2 + 150, 5, RED, RED)
f.dot(KX + 10 + (r_one - 2) * 300, r2 + 150, 5, GREEN, GREEN)
N(KX + 10 + (r_two - 2) * 300, r2 + 136, f"两步 → {r_two:g}", RED, 9.5, "start", "bold")
N(KX + 10 + (r_one - 2) * 300, r2 + 136, f"融合 → {r_one:g}", GREEN, 9.5, "end", "bold")
N(KX + 10 + (xv - 2) * 300, r2 + 136, "中点 2.5", INK, 9.5, "middle", "bold")
N(KX, r2 + 196, f"✗ 两步：x/scale = {xv} 先舍成 BF16 {b1:g}，正好中点 → {r_two:g}", RED, 10, weight="bold")
N(KX, r2 + 212, f"✓ 融合：FP32 只舍一次 → {r_one:g}（示意数）", GREEN, 10, weight="bold")
xg = np.linspace(-5, 5, 801)
dx = xg[1] - xg[0]


def gauss(m, s):
    return np.exp(-(xg - m) ** 2 / (2 * s * s)) / (s * np.sqrt(2 * np.pi))


pT = 0.6 * gauss(-2, 0.6) + 0.4 * gauss(2, 0.6)
mf = float(np.sum(xg * pT) * dx)
sf = float(np.sqrt(np.sum((xg - mf) ** 2 * pT) * dx))
best = min(((float(np.sum(gauss(m, s) * np.log((gauss(m, s) + 1e-300) / (pT + 1e-300))) * dx), m, s)
            for m in np.linspace(-3, 3, 61) for s in np.linspace(0.3, 2.5, 45)))
mr, sr = best[1], best[2]
QX = 790
dashed_v(QX - 20, r2 + 4, r2 + 232)
H(QX, r2 + 8, "d. 救场 QAT-OPD：为什么用 Reverse-KL")
X_, Y_ = axes(QX + 10, r2 + 30, 320, 110, (-5, 5), (0, 0.75), [(v, f"{v:g}") for v in (-4, -2, 0, 2, 4)], [])
poly([(X_(a_), Y_(b_)) for a_, b_ in zip(xg, pT)], INK, 2)
poly([(X_(a_), Y_(b_)) for a_, b_ in zip(xg, gauss(mf, sf))], ORANGE, 1.6, dash=True)
poly([(X_(a_), Y_(b_)) for a_, b_ in zip(xg, gauss(mr, sr))], GREEN, 2)
N(X_(2.3), Y_(0.35), "老师 p_{fp}", INK, 10, weight="bold")
N(X_(-0.2), Y_(0.27), "正向 KL：摊在谷里", ORANGE, 10, weight="bold")
N(X_(-1.3), Y_(0.62), "Reverse-KL：贴一个峰", GREEN, 10, weight="bold")
N(QX, r2 + 176, "D_{KL}(p_{quant} ‖ p_{fp}) mode-seeking，不在老师低概率处放质量", INK, 10)
N(QX, r2 + 194, "50–300 步捞回 80%–95% 掉点；课内 8 步回升", GREEN, 10, weight="bold")
N(QX, r2 + 212, "✗ 别用静态 CE 硬训量化权重，易遗忘", RED, 10, weight="bold")
y = y0 + H5 + 20

# ================= ⑥ 剪枝与低秩 =================
rng = np.random.default_rng(5)
NP_, IP, OP = 2048, 128, 64
Lp = rng.normal(0, 1, (IP, 16))
XP = rng.normal(0, 1, (NP_, 16)) @ Lp.T * 0.3 + rng.normal(0, 1, (NP_, IP))
XP[:, [3, 50, 90, 17, 111]] *= 8
WP = rng.normal(0, 1, (OP, IP)) * 0.05
HP = XP.T @ XP / NP_
YP = XP @ WP.T


def perr(q, w=WP, yref=YP):
    return float(np.linalg.norm(XP @ (w - q).T) / np.linalg.norm(yref))


def prune_mask(S, sp, nm=False):
    M = np.ones_like(S, bool)
    if nm:
        for g in range(0, IP, 4):
            idx = np.argsort(S[:, g:g + 4], 1)[:, :2]
            for r_ in range(OP):
                M[r_, g + idx[r_]] = False
        return M
    k = int(round(sp * IP))
    idx = np.argsort(S, 1)[:, :k]
    for r_ in range(OP):
        M[r_, idx[r_]] = False
    return M


def recon(M):
    q = np.zeros_like(WP)
    for r_ in range(OP):
        k = M[r_]
        q[r_, k] = np.linalg.solve(HP[np.ix_(k, k)] + 1e-6 * np.eye(k.sum()), HP[k] @ WP[r_])
    return q


xn = np.linalg.norm(XP, axis=0)
Hinv = np.linalg.inv(HP + 1e-3 * np.eye(IP))
S_MAG, S_WAN, S_OBS = np.abs(WP), np.abs(WP) * xn, WP ** 2 / np.diag(Hinv)
SPS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
CURV = {"幅值 |W|": [perr(WP * prune_mask(S_MAG, s)) for s in SPS],
        "Wanda |W|·‖X‖": [perr(WP * prune_mask(S_WAN, s)) for s in SPS],
        "SparseGPT 式：剪后补偿": [perr(recon(prune_mask(S_OBS, s))) for s in SPS]}
NM = [perr(WP * prune_mask(S_MAG, .5, True)), perr(WP * prune_mask(S_WAN, .5, True)), perr(recon(prune_mask(S_OBS, .5, True)))]
WL = (rng.normal(0, 1, (OP, IP)) * (np.arange(1, IP + 1) ** -0.3)) @ np.linalg.qr(rng.normal(0, 1, (IP, IP)))[0] * 0.05
YL = XP @ WL.T
U, sv, Vt = np.linalg.svd(WL, full_matrices=False)
SX = np.linalg.cholesky(HP + 1e-6 * np.eye(IP))
U2, sv2, V2 = np.linalg.svd(WL @ SX, full_matrices=False)
SXi = np.linalg.inv(SX)
RANKS = [4, 8, 12, 16, 24, 32]
LR = {"权重 SVD": [perr((U[:, :r_] * sv[:r_]) @ Vt[:r_], WL, YL) for r_ in RANKS],
      "激活感知 SVD（白化后截断）": [perr((U2[:, :r_] * sv2[:r_]) @ V2[:r_] @ SXi, WL, YL) for r_ in RANKS]}
Wr8 = np.array([0.9, -0.2, 0.5, 0.1, -0.7, 0.3, 0.05, -0.4])
Xn8 = np.array([0.5, 8.0, 1.0, 7.0, 0.4, 1.0, 12.0, 1.0])
sc8 = np.abs(Wr8) * Xn8
lost = lambda keep: float(sum(abs(Wr8[j]) * Xn8[j] for j in range(8) if j not in keep))  # noqa: E731
keep_mag, keep_w = set(np.argsort(-np.abs(Wr8))[:4].tolist()), set(np.argsort(-sc8)[:4].tolist())

H6 = 545
y0 = y
c = f.section(y, H6, "⑥ 剪枝：打分要乘上激活，剪后要补偿；只有 2:4 和结构化剪枝真能变快",
              "INF.3.1 · INF.3.2 · INF.3.3 · INF.3.4 · INF.3.5")
H(60, c + 8, "a. 一行 8 个权重剪一半（示意数）")
CX0, cw8 = 150, 40
N(CX0 - 8, c + 42, "W", INK, 11, "end", "bold")
N(CX0 - 8, c + 72, "‖X‖", INK, 11, "end", "bold")
for j in range(8):
    f.rect(CX0 + j * cw8, c + 26, cw8, 24, *KIND["ffn"], 1)
    N(CX0 + j * cw8 + cw8 / 2, c + 42, f"{Wr8[j]:g}", INK, 10, "middle", "bold")
    f.rect(CX0 + j * cw8, c + 56, cw8, 24, *KIND["emb"], 1)
    N(CX0 + j * cw8 + cw8 / 2, c + 72, f"{Xn8[j]:g}", INK, 10, "middle", "bold")
for k, (nm, keep, col) in enumerate((("按 |W|", keep_mag, RED), ("Wanda", keep_w, GREEN))):
    yy = c + 92 + k * 32
    N(CX0 - 8, yy + 17, nm, col, 10.5, "end", "bold")
    for j in range(8):
        kept = j in keep
        f.rect(CX0 + j * cw8, yy, cw8, 24, "#DFF3E4" if kept else "#F3F4F6", col if kept else "#C3C9D3", 1.2 if kept else 0.6)
        N(CX0 + j * cw8 + cw8 / 2, yy + 16, f"{Wr8[j]:g}" if kept else "✗", INK if kept else "#9AA3B2", 10, "middle", "bold")
    N(CX0 + 8 * cw8 + 10, yy + 17, f"丢 Σ|w·x| = {lost(keep):.2f}", col, 10.5, weight="bold")
N(60, c + 176, "小权重 × 大激活通道（8.0、12.0）照样重要：", INK, 10)
N(60, c + 192, "Wanda 在每个输出行内比 |W_{ij}|·‖X_{j}‖，免更新", INK, 10)
BX = 560
dashed_v(BX - 20, c + 4, c + 236)
H(BX, c + 8, "b. 同一层（5 个离群输入通道）：稀疏度 → 输出相对误差（本例算得）")
X_, Y_ = axes(BX + 40, c + 30, 330, 160, (0.1, 0.7), (0, 0.5), [(s, f"{s * 100:.0f}%") for s in SPS],
              [(v, f"{v * 100:.0f}%") for v in (0, .1, .2, .3, .4, .5)], "稀疏度")
for (nm, vals), col in zip(CURV.items(), (RED, ORANGE, GREEN)):
    poly([(X_(s), Y_(v)) for s, v in zip(SPS, vals)], col, 2)
    N(X_(0.7) + 6, Y_(vals[-1]) + 4, nm, col, 10, weight="bold")
for v, col in zip(NM, (RED, ORANGE, GREEN)):
    f.rect(X_(0.5) - 4, Y_(v) - 4, 8, 8, "#FFFFFF", col, 1.6)
N(X_(0.12), Y_(0.46), "□ = 同稀疏度的 2:4（每 4 个留 2 个）", MUTED, 9.5)
N(BX, c + 232, f"50%：幅值 {CURV['幅值 |W|'][4] * 100:.0f}% → Wanda {CURV['Wanda |W|·‖X‖'][4] * 100:.0f}% → 补偿 "
  f"{CURV['SparseGPT 式：剪后补偿'][4] * 100:.0f}%；2:4 只多一点约束：{NM[1] * 100:.0f}% / {NM[2] * 100:.0f}%", INK, 10, weight="bold")
dashed_h(c + 246)
r2 = c + 258
H(60, r2 + 8, "c. 低秩：同样参数，按激活白化再截（本例算得）")
X_, Y_ = axes(110, r2 + 30, 300, 140, (4, 32), (0, 0.8), [(r_, f"{r_ * (OP + IP) / (OP * IP) * 100:.0f}%") for r_ in (4, 8, 16, 24, 32)],
              [(v, f"{v * 100:.0f}%") for v in (0, .2, .4, .6, .8)], "参数占原矩阵")
for (nm, vals), col in zip(LR.items(), (RED, GREEN)):
    poly([(X_(r_), Y_(v)) for r_, v in zip(RANKS, vals)], col, 2)
    for r_, v in zip(RANKS, vals):
        f.dot(X_(r_), Y_(v), 2.6, col, col)
N(X_(13), Y_(LR["权重 SVD"][2]) - 16, "权重 SVD", RED, 10, weight="bold")
N(X_(12), Y_(LR["激活感知 SVD（白化后截断）"][2]) + 24, "激活感知 SVD", GREEN, 10, weight="bold")
N(60, r2 + 206, f"秩 16（参数 {16 * (OP + IP) / (OP * IP) * 100:.0f}%）：{LR['权重 SVD'][3] * 100:.0f}% → "
  f"{LR['激活感知 SVD（白化后截断）'][3] * 100:.0f}%；最小化输出误差", INK, 10, weight="bold")
N(60, r2 + 222, "LLM 权重谱衰减慢，纯 SVD 损失大；MLA 训练时就低秩", MUTED, 10)
SX0 = 480
dashed_v(SX0 - 20, r2 + 4, r2 + 232)
H(SX0, r2 + 8, "d. 剪掉 ≠ 变快：GEMM 加速上限")
for k, (nm, v, col, note) in enumerate((("非结构化 50%", 1.0, RED, "不规则访存，≈ 1×"), ("2:4 半结构化", 2.0, BLUE, "Sparse Tensor Core ≤ 2×"),
                                         ("结构化：删头 / 通道 / 层", 2.0, GREEN, "标准小稠密模型，任何引擎都快"))):
    yy = r2 + 28 + k * 30
    N(SX0, yy + 12, nm, col, 10.5, weight="bold")
    f.rect(SX0 + 170, yy + 2, v / 2 * 120, 14, col, "none", 0, 3, op=0.85)
    N(SX0 + 176 + v / 2 * 120, yy + 13, note, col, 9.5, weight="bold")
N(SX0, r2 + 136, "2:4 decode 主要省带宽：FP16 值减半 + 每元素约 0.5 bit", INK, 10)
N(SX0, r2 + 152, f"元数据 → 读取量 (8 + 0.5)/16 = {8.5 / 16 * 100:.0f}%（推算）", INK, 10)
N(SX0, r2 + 172, "Minitron：宽度剪枝 + logit 蒸馏，8B → 4B，token 比从头训少约 40×", GREEN, 10, weight="bold")
N(SX0, r2 + 188, "Sheared-LLaMA：目标结构约束剪枝 + 动态批次续训；SliceGPT 删约 25%", INK, 10)
N(SX0, r2 + 206, "不删参数：Deja Vu 预测每层要的头 / 神经元，OPT-175B 延迟减半以上；", INK, 10)
N(SX0, r2 + 222, "PowerInfer 热神经元放 GPU、冷的放 CPU；SwiGLU 不是精确 0，需 ReLU 化", INK, 10)
y = y0 + H6 + 20

y = lineage_panel(f, y, "INF1", "⑦")
finish(f, y, "INF1",
       f"账本（本例算得）：W4A4 输出误差 直接 {METH[0][2] * 100:.0f}%，Smooth {METH[2][2] * 100:.0f}%，旋转 {METH[3][2] * 100:.0f}%，"
       f"两者叠加 {METH[4][2] * 100:.0f}%；NVFP4 加旋转反而变差；3 bit 权重 RTN {BITS[3][0] * 100:.0f}%，AWQ {BITS[3][1] * 100:.0f}%，"
       f"GPTQ {BITS[3][2] * 100:.0f}%，通用校准的 GPTQ {CAL[3][1] * 100:.0f}%；码本误差降 {mse_s / mse_v:.1f} 倍；"
       f"50% 稀疏：幅值 {CURV['幅值 |W|'][4] * 100:.0f}%，Wanda {CURV['Wanda |W|·‖X‖'][4] * 100:.0f}%，"
       f"补偿后 {CURV['SparseGPT 式：剪后补偿'][4] * 100:.0f}%。材料：int8() 约 0.1% 维走 FP16；SmoothQuant 吞吐 1.5 倍；"
       "KIVI 显存降 2.6 倍；融合 FP4 流量降 2.56 倍；QAT 覆盖约 24%；OPD 捞回 80%–95%；Minitron 少 40 倍 token。"
       "估算：M4 权重字节")

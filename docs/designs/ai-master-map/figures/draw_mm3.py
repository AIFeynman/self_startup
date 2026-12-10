"""MM3 生成：图像、视频、3D 与世界模型（MM.8、MM.10）。
数字照抄 map.json；2D 玩具（两团高斯数据上的 DDPM / DDIM / Rectified Flow 轨迹、步数误差、CFG 落点）用解析 score 现算；
ā_t、latent 尺寸、视频 token 数、MaskGIT 余弦调度、NeRF / 3DGS 同一条光线的权重也用 numpy 现算；8×8 去噪格子、ε 取值为示意，图上标出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAYL = "#C3C9D3"
GRAY = "#8A94A6"
f, y = start("MM3", "贯穿例子：生成一张 512² 的「戴红围巾的柴犬」，再把它做成 5 秒 720p 视频、一个 3D 资产、一个能按键操作的世界")
y = graph_panel(
    f, y, "MM3", "① 图谱：压缩器 + 去噪目标 + 主干定出一张图；再把采样变快、变听话，然后走向视频、3D 与可交互世界",
    lanes=[("地基：压缩与离散 token", 0, 1), ("训练：去噪目标与主干", 1, 2), ("采样：更快 · 更听话", 2, 3),
           ("走出单图：视频 / 3D / 世界", 3, 5)],
    pos={"MM.8.1": (0, 0), "MM.8.3": (0, 1), "MM.8.9": (0, 2),
         "MM.8.2": (1, 0), "MM.8.5": (1, 1), "MM.8.4": (1, 2),
         "MM.8.7": (2, 0), "MM.8.6": (2, 1), "MM.8.8": (2, 2),
         "MM.10.1": (3, 2), "MM.10.4": (4, 2), "MM.10.2": (4, 0), "MM.10.3": (4, 1)},
    edges=[("MM.8.1", "MM.8.2", "扩散取代 GAN", "evo"), ("MM.8.1", "MM.8.3", "VAE 当压缩器", "use"),
           ("MM.8.2", "MM.8.5", "弯路改直线", "evo"),
           ("MM.8.4", "MM.8.5", "SD3 用 RF 训", "use"), ("MM.8.3", "MM.8.4", "潜空间主干", "use"),
           ("MM.8.2", "MM.8.6", "让模型听条件", "solve"), ("MM.8.2", "MM.8.7", "1000 步太慢", "cause"),
           ("MM.8.6", "MM.8.7", "顺手蒸掉 CFG", "use"),
           ("MM.8.6", "MM.8.8", "再叠空间条件", "evo"), ("MM.8.8", "MM.8.4", "挂在主干上", "use"),
           ("MM.8.9", "MM.8.4", "token 路线 vs 扩散", "pair"), ("MM.8.4", "MM.10.1", "时空 DiT", "evo"),
           ("MM.10.1", "MM.10.4", "加动作可交互", "evo"), ("MM.10.2", "MM.10.3", "显式高斯接棒", "evo")],
    cols=5, rows=3, card_w=178, row_gap=64, ids="MM.8 · MM.10 · 13 个知识点")


def H(x, yy, s, col=INK, size=12, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=10.5, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def sep(yy, x0=48, x1=1152):
    f.line(x0, yy, x1, yy, "#D5DAE1", 1, dash=True)


def vsep(x, y0_, y1_):
    f.line(x, y0_, x, y1_, "#D5DAE1", 1, dash=True)


rng = np.random.default_rng(0)
beta = np.linspace(1e-4, 0.02, 1000)
abar = np.cumprod(1 - beta)
yy_, xx_ = np.mgrid[0:8, 0:8]
X0 = np.where((yy_ - 3.5) ** 2 + (xx_ - 3.5) ** 2 < 7, 1.4, -1.0) + np.where((yy_ == 5) & (xx_ > 1) & (xx_ < 6), 0.8, 0)
EPS = rng.standard_normal((8, 8))


def heat(x, y_, arr, cw=9, color=(224, 137, 58)):
    v = np.clip((arr + 2.5) / 5, 0.02, 1).ravel().tolist()
    f.cells(x, y_, v, cw=cw, ch=cw, color=color, vmax=1, cols=8, gap=0)


def dog(x, y_, s):
    """示意柴犬：橙色头 + 两只耳朵 + 红围巾。"""
    f.dot(x + s / 2, y_ + s * 0.5, s * 0.3, "#F2B36B", "#E0893A", 1)
    f.path(f"M{x + s * 0.25} {y_ + s * 0.35} L{x + s * 0.3} {y_ + s * 0.12} L{x + s * 0.42} {y_ + s * 0.25} Z", "#E0893A", 1, "#F2B36B")
    f.path(f"M{x + s * 0.75} {y_ + s * 0.35} L{x + s * 0.7} {y_ + s * 0.12} L{x + s * 0.58} {y_ + s * 0.25} Z", "#E0893A", 1, "#F2B36B")
    f.rect(x + s * 0.27, y_ + s * 0.74, s * 0.46, s * 0.1, "#E5484D", "none", 0, 2)


# ---------- 2D 玩具：两团数据（A = 柴犬，B = 猫），解析 score ----------
MU = np.array([[1.6, 1.2], [-1.4, 0.9]])
WK = np.array([0.5, 0.5])
S2 = 0.05
ONLY_A = np.array([1.0, 1e-12])


def eps_vp(x, a, b, wk=WK):
    var = a * a * S2 + b * b
    d = x[None] - a * MU
    lg = np.log(wk) - (d ** 2).sum(1) / (2 * var)
    r = np.exp(lg - lg.max())
    r /= r.sum()
    return b * (r[:, None] * d).sum(0) / var


def ddim(x, steps, guide=None):
    ts = np.linspace(999, 0, steps + 1).astype(int)
    path = [x.copy()]
    for i in range(steps):
        t, t2 = ts[i], ts[i + 1]
        a, b = math.sqrt(abar[t]), math.sqrt(1 - abar[t])
        e = eps_vp(x, a, b) if guide is None else guide(x, a, b)
        x0 = (x - b * e) / a
        x = x0 if i == steps - 1 else math.sqrt(abar[t2]) * x0 + math.sqrt(1 - abar[t2]) * e
        path.append(x.copy())
    return np.array(path)


def ddpm(x, seed=3):
    g = np.random.default_rng(seed)
    path = [x.copy()]
    for t in range(999, -1, -1):
        b = math.sqrt(1 - abar[t])
        e = eps_vp(x, math.sqrt(abar[t]), b)
        x = (x - beta[t] / b * e) / math.sqrt(1 - beta[t])
        if t > 0:
            x = x + math.sqrt(beta[t]) * g.standard_normal(2)
        path.append(x.copy())
    return np.array(path)


def rf_v(x, t):
    var = (1 - t) ** 2 * S2 + t * t
    d = x[None] - (1 - t) * MU
    lg = np.log(WK) - (d ** 2).sum(1) / (2 * var)
    r = np.exp(lg - lg.max())
    r /= r.sum()
    ex0 = (r[:, None] * (MU + (1 - t) * S2 / var * d)).sum(0)
    ee = (r[:, None] * (t / var * d)).sum(0)
    return ee - ex0


def rflow(x, steps):
    ts = np.linspace(1, 0, steps + 1)
    path = [x.copy()]
    for i in range(steps):
        x = x - (ts[i] - ts[i + 1]) * rf_v(x, ts[i])
        path.append(x.copy())
    return np.array(path)


E0 = np.array([0.25, 1.6])
P_DDPM = ddpm(E0)
P_DDIM = ddim(E0, 50)
P_RF = rflow(E0, 50)
REF_D, REF_R = ddim(E0, 1000)[-1], rflow(E0, 2000)[-1]
NSTEP = [1, 2, 4, 8, 16, 50]
ERR_D = [float(np.linalg.norm(ddim(E0, n)[-1] - REF_D)) for n in NSTEP]
ERR_R = [float(np.linalg.norm(rflow(E0, n)[-1] - REF_R)) for n in NSTEP]
P_D4, P_R4 = ddim(E0, 4), rflow(E0, 4)


# ================= ② latent 扩散 =================
y0 = y
H2 = 520
y = f.section(y0, H2, "② 怎么做：VAE 把 512² 压成 64×64×4（少 48 倍），在 latent 上加噪、训练网络猜噪声，采样时一步步减掉",
              "MM.8.3 · MM.8.2 · MM.8.4 · MM.8.1")
f.text(60, y + 8, "512×512×3", 11.5, "start", "bold")
f.rect(60, y + 20, 90, 90, "#F6F7F9", "#8A94A6", 1, 2)
dog(60, y + 20, 90)
f.trap(160, y + 65, 60, 90, 44, "ffn", "E")
f.text(190, y + 124, "VAE 8×", 10, "middle", color=MUTED)
f.text(232, y + 8, "z_{0}：64×64×4", 11.5, "start", "bold", BLUE)
heat(232, y + 30, X0, cw=7, color=(63, 134, 204))
f.text(262, y + 104, "16,384 个数", 10, "middle", "bold", BLUE)
f.text(105, y + 124, "786,432 个数", 10, "middle", color=MUTED)
f.text(60, y + 150, "SD3 / FLUX：通道 4 → 16（细节、文字更好）；DC-AE 压到 32×", 10, color=MUTED)
# 前向加噪
FX = 340
f.text(FX, y + 8, "前向加噪：z_{t} = √ā_{t}·z_{0} + √(1−ā_{t})·ε（1000 步，β 线性 1e-4 → 0.02）", 11.5, "start", "bold")
ts = [0, 250, 500, 750, 999]
for k, t in enumerate(ts):
    xk = FX + k * 120
    zt = math.sqrt(abar[t]) * X0 + math.sqrt(1 - abar[t]) * EPS
    heat(xk, y + 30, zt, cw=8)
    f.text(xk + 32, y + 104, f"t = {t}", 10.5, "middle", "bold")
    f.text(xk + 32, y + 120, f"√ā = {math.sqrt(abar[t]):.2f}", 10, "middle", color=MUTED)
    if k < 4:
        f.arrow(xk + 68, y + 62, xk + 114, y + 62, "#9AA3B2", 1.2, "+噪")
# 训练
ty = y + 150
f.line(48, ty + 14, 1152, ty + 14, "#D5DAE1", 1, dash=True)
f.text(60, ty + 38, "训练一步（单个数的玩具）", 12, "start", "bold")
a5 = math.sqrt(abar[500]); s5 = math.sqrt(1 - abar[500])
z0v, ev = 0.8, -1.2
ztv = a5 * z0v + s5 * ev
f.chain(60, ty + 50, [f"z_{{0}} = {z0v}", f"抽 ε = {ev}、t = 500", f"z_{{t}} = {a5:.2f}×{z0v} + {s5:.2f}×({ev}) = {ztv:.2f}"], BLUE, size=10.5, gap=18)
f.chain(60, ty + 84, ["网络猜 ε_{θ} = −1.05", "loss = (ε − ε_{θ})² = 0.0225", "反传"], ORANGE, size=10.5, gap=18)
f.text(60, ty + 128, "参数化：猜 ε / 猜 z_{0} / 猜 v；v 在高噪声端更稳。网络输入 z_{t} 和 t，条件文本走交叉注意力", 10.5, color=MUTED)
# 生成器前史
SX = 620
f.line(SX - 20, ty + 24, SX - 20, ty + 144, "#D5DAE1", 1, dash=True)
f.text(SX, ty + 38, "扩散之前：VAE 糊、GAN 清晰但难训；今天退成扩散的零件", 12, "start", "bold")
for k, (nm, what, c) in enumerate([("VAE 2013", "z = μ + σ·ε 可导；KL 权重大 → 后验坍塌、样本糊", "#8A94A6"),
                                   ("GAN 2014", "生成器 vs 判别器博弈：清晰，但不稳、模式坍塌", RED),
                                   ("WGAN-GP 2017", "Wasserstein 距离 + 梯度惩罚 → 训练显著稳定", ORANGE),
                                   ("StyleGAN 2019–20", "映射网络 + AdaIN 注入风格 → FFHQ 1024² FID 约 4", GREEN),
                                   ("GigaGAN 2023", "大规模文生图 GAN，单步快，但质量与扩展性不及扩散", PURPLE)]):
    yy = ty + 50 + k * 19
    f.rect(SX, yy, 116, 16, c, "none", 0, 8, op=0.15)
    f.text(SX + 6, yy + 12, nm, 10, "start", "bold", c)
    f.text(SX + 124, yy + 12, what, 10, "start", "normal", INK)
# DiT
dy = ty + 152
f.line(48, dy, 1152, dy, "#D5DAE1", 1, dash=True)
f.text(60, dy + 24, "去噪网络：U-Net → DiT → MMDiT", 12, "start", "bold")
heat(60, dy + 40, X0, cw=7)
for i in range(1, 4):
    f.line(60 + i * 14, dy + 40, 60 + i * 14, dy + 96, "#FFFFFF", 1.2)
    f.line(60, dy + 40 + i * 14, 116, dy + 40 + i * 14, "#FFFFFF", 1.2)
f.text(88, dy + 112, "patch 2 → 32×32", 10, "middle", color=MUTED)
f.text(88, dy + 126, "= 1,024 token", 10, "middle", "bold", ORANGE)
f.arrow(124, dy + 68, 160, dy + 68, INK, 1.3)
for k in range(10):
    f.rect(166 + k * 18, dy + 58, 16, 20, *KIND["attn"], 1, 2)
for k in range(5):
    f.rect(166 + k * 18, dy + 84, 16, 20, *KIND["ffn"], 1, 2)
f.text(166, dy + 120, "图像 token（橙）+ 文本 token（蓝）", 10, "start", color=MUTED)
f.text(380, dy + 52, "MMDiT（SD3）：两路各用自己的权重，", 10.5, "start", "bold", PURPLE)
f.text(380, dy + 70, "拼起来做一次联合自注意力；FLUX 混双流 + 单流", 10.5, "start", "bold", PURPLE)
f.text(380, dy + 96, "adaLN-Zero：h ← h + α(c)·f(γ(c)·LN(h) + β(c))", 10.5, "start", "bold")
f.text(380, dy + 114, "α 初始化 0 → 每块起步是恒等，t 和条件从 scale / shift 注入", 10.5, color=MUTED)
f.text(840, dy + 52, "DiT-XL/2：ImageNet 256² FID 2.27", 11, "start", "bold", GREEN)
f.text(840, dy + 70, "Gflops 越大 FID 越低（可扩展）", 10.5, color=GREEN)
f.text(840, dy + 96, "老零件仍在用：VAE 压缩器、GAN 判别器损失", 10.5, "start", "bold", DARK)
f.text(840, dy + 114, "VAE：z = μ + σ·ε 让采样可导", 10.5, color=MUTED)
y = y0 + H2 + 20


# ================= ③ 轨迹：DDPM / DDIM / RF / 一致性 =================
def curl(p):
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
    return seg / np.linalg.norm(p[-1] - p[0])


CUR_D, CUR_R = curl(P_DDIM), curl(P_RF)
i4 = NSTEP.index(4)
H3 = 980
y0 = y
c = f.section(y, H3, f"③ 从噪声到数据：DDPM 抖、DDIM 弯、RF 弯得少、Reflow 拉直；同样 4 步误差 {ERR_D[i4]:.2f} → {ERR_R[i4]:.2f}",
              "MM.8.2 · MM.8.5 · MM.8.7")
H(60, c + 8, "a. 同一个起点 ε，三种采样走到数据（2D 玩具：两团数据，A = 柴犬、B = 猫；解析 score 现算）")
PX0, PX1, PY0, PY1 = 80, 560, c + 40, c + 320
ALLP = np.vstack([P_DDIM, P_RF, MU])
XLO, XHI = -2.3, 2.6
YLO, YHI = 0.35, float(ALLP[:, 1].max()) + 0.12
sx = lambda v: PX0 + (v - XLO) / (XHI - XLO) * (PX1 - PX0)  # noqa: E731
sy = lambda v: PY1 - (v - YLO) / (YHI - YLO) * (PY1 - PY0)  # noqa: E731
f.rect(PX0, PY0, PX1 - PX0, PY1 - PY0, "#FFFFFF", "#D5DAE1", 1, 4)
smp = rng.standard_normal((2, 40, 2)) * math.sqrt(S2)
for m, col_ in [(0, ORANGE), (1, PURPLE)]:
    for p_ in MU[m] + smp[m]:
        f.dot(sx(p_[0]), sy(p_[1]), 2.2, col_, "none", 0)
N(sx(MU[0][0]) + 30, sy(MU[0][1]) + 62, "团 A：柴犬", ORANGE, 10.5, "start", "bold")
N(sx(MU[1][0]), sy(MU[1][1]) + 52, "团 B：猫", PURPLE, 10.5, "middle", "bold")


def clip_path(p):
    q = np.clip(p, [XLO + 0.02, YLO + 0.02], [XHI - 0.02, YHI - 0.02])
    return [(sx(a), sy(b)) for a, b in q]


poly(clip_path(P_DDPM[880::6]), GRAY, 1.0)
f.dot(sx(P_DDPM[-1][0]), sy(P_DDPM[-1][1]), 3.5, GRAY, GRAY)
poly(clip_path(P_DDIM), RED, 2.2)
poly(clip_path(P_RF), GREEN, 2.2)
f.line(sx(E0[0]), sy(E0[1]), sx(REF_R[0]), sy(REF_R[1]), GREEN, 1.2, dash=True)
for p_, col_ in [(P_D4, RED), (P_R4, GREEN)]:
    for a, b in p_[1:]:
        f.dot(sx(a), sy(b), 4, "#FFFFFF", col_, 1.6)
one_d, one_r = ddim(E0, 1)[-1], rflow(E0, 1)[-1]
for p_, col_ in [(one_d, RED), (one_r, GREEN)]:
    xx, yy = sx(p_[0]), sy(p_[1])
    f.line(xx - 5, yy - 5, xx + 5, yy + 5, col_, 2)
    f.line(xx - 5, yy + 5, xx + 5, yy - 5, col_, 2)
N(sx(one_d[0]), sy(one_d[1]) + 20, "× 只走 1 步：落在两团中间（= 均值，糊）", RED, 10, "middle", "bold")
f.dot(sx(E0[0]), sy(E0[1]), 6, "#4B5563", "#4B5563")
N(sx(E0[0]) - 10, sy(E0[1]) + 4, "起点 ε", INK, 11, "end", "bold")
for k, (lab, col_, dash) in enumerate([("DDPM 最后 120 步（每步都加新噪声，抖）", GRAY, False), ("DDIM 50 步（确定 ODE）", RED, False),
                                       ("Rectified Flow 50 步", GREEN, False), ("Reflow 后：直线 1 步", GREEN, True)]):
    lx, ly = PX0 + 12, PY0 + 16 + k * 17
    f.line(lx, ly - 4, lx + 22, ly - 4, col_, 2, dash=dash)
    N(lx + 28, ly, lab, col_, 10, weight="bold")
N(PX0, PY1 + 18, f"空心点 = 只给 4 步时每步落点；弯曲度（路径长 / 直线距离）：DDIM {CUR_D:.2f} · RF {CUR_R:.2f}（本例算得）", MUTED, 10)

# b. 步数-误差
EX0, EX1, EY0, EY1 = 680, 1110, c + 60, c + 250
H(640, c + 30, "b. 给定步数，终点偏多远（同一起点；参考 = 1000 / 2000 步终点）", INK, 11.5)
lx_ = lambda n: EX0 + math.log10(n) / math.log10(50) * (EX1 - EX0)  # noqa: E731
ly_ = lambda e: EY1 - (math.log10(e) + 2) / 2.3 * (EY1 - EY0)  # noqa: E731
f.line(EX0, EY1, EX1, EY1, GRAY)
f.line(EX0, EY0, EX0, EY1, GRAY)
for v in [0.01, 0.1, 1]:
    f.line(EX0, ly_(v), EX1, ly_(v), "#EEF0F3", 0.8)
    N(EX0 - 6, ly_(v) + 4, f"{v:g}", MUTED, 9.5, "end")
for n in NSTEP:
    N(lx_(n), EY1 + 14, f"{n}", MUTED, 9.5, "middle")
N(EX1, EY1 + 28, "步数（对数）", MUTED, 9.5, "end")
N(EX0 - 6, EY0 - 8, "终点误差", MUTED, 9.5, "end")
for errs, col_, lab in [(ERR_D, RED, "DDIM"), (ERR_R, GREEN, "RF")]:
    pts = [(lx_(n), ly_(e)) for n, e in zip(NSTEP, errs)]
    poly(pts, col_, 2)
    for p_ in pts:
        f.dot(*p_, 3.2, col_, col_)
    N(pts[-1][0] + 6, pts[-1][1] + 4, lab, col_, 10, weight="bold")
N(lx_(4) + 6, ly_(ERR_D[i4]) - 8, f"{ERR_D[i4]:.2f}", RED, 10, weight="bold")
N(lx_(4) - 4, ly_(ERR_R[i4]) + 16, f"{ERR_R[i4]:.2f}", GREEN, 10, "middle", "bold")
f.dot(lx_(1), EY1 - 4, 5, "#FFFFFF", GREEN, 1.8)
N(lx_(1) + 10, EY1 - 8, "Reflow / 一致性：1 步即到（理想 ≈ 0）", GREEN, 10, weight="bold")
N(640, EY1 + 48, f"同步数下 RF 误差约为 DDIM 的 {np.mean(np.array(ERR_R[2:]) / np.array(ERR_D[2:])) * 100:.0f}%：路径越直，", DARK, 10.5, weight="bold")
N(640, EY1 + 64, "每步沿切线走的偏差越小（本例算得，非论文数字）", DARK, 10.5, weight="bold")

# c. 三种目标
cy_ = c + 370
sep(cy_ - 14)
H(60, cy_ + 4, "c. 训练时造什么 x_{t}、网络学什么、采样怎么走：三族的本质差异")
cards = [("DDPM / DDIM（猜噪声）", RED, ["造：x_{t} = √ā_{t}·x_{0} + √(1−ā_{t})·ε", "学：ε_{θ}(x_{t}, t) ≈ ε，loss ‖ε − ε_{θ}‖²",
                                          "走：DDPM 1000 步随机；DDIM η = 0 确定性跳 50 步、可反演"]),
         ("Flow Matching / RF（猜速度）", GREEN, ["造：x_{t} = (1 − t)·x_{0} + t·ε（直线插值）", "学：v_{θ}(x_{t}, t) ≈ ε − x_{0}",
                                                "走：Euler 沿直线；SD3 用 logit-normal 采 t 偏重中间"]),
         ("Consistency / LCM（猜终点）", PURPLE, ["约束：f(x_{t}, t) = f(x_{t'}, t')", "学：轨迹上任一点 → 同一个 x_{0}",
                                                "走：1 步可出；LCM 在 latent 蒸馏 SD → 4 步"])]
for k, (nm, col_, lines) in enumerate(cards):
    bx = 60 + k * 362
    f.rect(bx, cy_ + 16, 348, 92, "#FFFFFF", col_, 1.4, 8)
    f.rect(bx, cy_ + 16, 5, 92, col_, "none", 0, 2)
    H(bx + 14, cy_ + 36, nm, col_, 11.5)
    for j, s in enumerate(lines):
        N(bx + 14, cy_ + 56 + j * 17, s, INK, 10.5)

# d. 步数账 + 一致性图
dy_ = c + 500
sep(dy_ - 12)
H(60, dy_ + 6, "d. 一张图跑几次网络（条长 = log 次数；开 CFG 每次还要 ×2）")
items = [("DDPM", 1000, RED), ("DDIM", 50, ORANGE), ("DPM-Solver / EDM", 15, ORANGE), ("渐进蒸馏", 6, BLUE), ("LCM", 4, GREEN),
         ("InstaFlow（Reflow）", 1, GREEN), ("SDXL-Turbo（ADD）", 1, GREEN), ("DMD2", 1, GREEN)]
for k, (nm, n, col_) in enumerate(items):
    yy = dy_ + 20 + k * 21
    N(200, yy + 13, nm, col_, 10.5, "end", "bold")
    wv = 6 + 100 * math.log10(n)
    f.rect(208, yy + 2, wv, 15, col_, "none", 0, 2, op=0.8)
    lab = {15: "10–20", 6: "4–8"}.get(n, f"{n:,}")
    N(214 + wv, yy + 14, lab, col_, 10.5, weight="bold")
KX = 640
vsep(KX - 24, dy_ + 4, dy_ + 190)
H(KX, dy_ + 6, "一致性蒸馏：把 a 里 DDIM 轨迹上每个点都直接连到终点", PURPLE, 11.5)
QX0, QX1, QY0, QY1 = KX + 10, KX + 270, dy_ + 24, dy_ + 180
qlo, qhi = P_DDIM.min(0) - 0.05, P_DDIM.max(0) + 0.05
qx = lambda v: QX0 + (v - qlo[0]) / (qhi[0] - qlo[0]) * (QX1 - QX0)  # noqa: E731
qy = lambda v: QY1 - (v - qlo[1]) / (qhi[1] - qlo[1]) * (QY1 - QY0)  # noqa: E731
poly([(qx(a), qy(b)) for a, b in P_DDIM], RED, 1.6)
endp = P_DDIM[-1]
for j in [0, 10, 20, 30, 40]:
    a, b = P_DDIM[j]
    f.dot(qx(a), qy(b), 3.6, "#FFFFFF", PURPLE, 1.4)
    f.curve(qx(a), qy(b), qx(endp[0]) - 5, qy(endp[1]) - 4, bend=-8, color=PURPLE, sw=1)
f.dot(qx(endp[0]), qy(endp[1]), 5, ORANGE, ORANGE)
N(qx(endp[0]) - 8, qy(endp[1]) + 18, "x_{0}（团 A）", ORANGE, 10, "middle", "bold")
N(KX + 290, dy_ + 40, "f(x_{t}, t) = f(x_{t'}, t')", PURPLE, 11, weight="bold")
N(KX + 290, dy_ + 58, "→ 任一点一步跳到终点", PURPLE, 10.5)
N(KX + 290, dy_ + 86, "LCM：latent 里蒸馏 SD，4 步", INK, 10.5, weight="bold")
N(KX + 290, dy_ + 103, "LCM-LoRA 可插拔", MUTED, 10)
N(KX + 290, dy_ + 130, "ADD：一步学生 + 判别器", INK, 10.5, weight="bold")
N(KX + 290, dy_ + 147, "（复用 GAN 损失，见 ②）", MUTED, 10)
N(KX + 290, dy_ + 172, "DMD2：分布匹配 + GAN 损失", INK, 10.5, weight="bold")

# e. 改进
ry = c + 710
sep(ry - 14)
H(60, ry + 4, "e. 每一步改进都对着前者的一个弱点")
imp = [("DDIM 2021", "DDPM 必须逐步走马尔可夫链 → 非马尔可夫、η = 0 确定性跳步", "50 步接近 1000 步，可反演", ORANGE),
       ("DPM-Solver / EDM 2022", "一阶 Euler 每步偏差大 → 高阶 ODE 求解器 + 统一预条件", "10–20 步高质量", ORANGE),
       ("渐进蒸馏 2022", "求解器仍要十几步 → 学生一步学老师两步，每轮步数减半", "4–8 步，但要多轮蒸馏", BLUE),
       ("Consistency / LCM 2023", "多轮蒸馏麻烦 → 一致性约束直接学「任一点 → x_{0}」", "1–4 步出图", GREEN),
       ("RF + Reflow 2023", "扩散路径弯、少步偏 → 直线插值，再用自己的 (ε, x_{0}) 配对拉直", "InstaFlow 一步", GREEN),
       ("ADD / DMD2 2023–24", "一步出图发糊 → 加判别器 / 分布匹配损失", "1 步 512²，接近教师", GREEN)]
for k, (nm, what, eff, col_) in enumerate(imp):
    by_ = ry + 18 + k * 30
    f.rect(60, by_, 180, 22, col_, "none", 0, 11, op=0.14)
    N(70, by_ + 15, nm, col_, 10.5, weight="bold")
    N(252, by_ + 15, what, INK, 10.5)
    N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
y = y0 + H3 + 20

# ================= ④ CFG =================
EC = rng.standard_normal((60, 2))


def guided(w):
    def fn(x, a, b):
        eu = eps_vp(x, a, b)
        return eu + w * (eps_vp(x, a, b, ONLY_A) - eu)
    return fn


WS = [0, 1, 3, 7.5]
ENDS = {w: np.array([ddim(e, 50, guided(w))[-1] for e in EC]) for w in WS}
ST = {w: ((np.linalg.norm(P - MU[0], axis=1) < 0.7).mean() * 100, P[:, 0].mean(), P[:, 0].std()) for w, P in ENDS.items()}
H4 = 510
y0 = y
c = f.section(y, H4, f"④ CFG：同一网络带 / 不带 prompt 各跑一次再放大差；w 越大越听话，但样本被推过头、散度 {ST[1][2]:.2f} → {ST[7.5][2]:.2f}",
              "MM.8.6")
H(60, c + 8, "a. 每步的噪声预测（单个数，示意）：ε_{cfg} = ε_{∅} + w·(ε_{c} − ε_{∅})")
eu, ec, w = 0.2, 0.5, 7.5
eg = eu + w * (ec - eu)
f.numberline(70, c + 70, 480, -0.5, 3.0, 0.5, [], "", INK)
for v, lab, col_, dy in [(eu, "ε(x_{t}, ∅) = 0.2", GRAY, -14), (ec, "ε(x_{t}, c) = 0.5", BLUE, -30), (eg, f"w = 7.5 → {eg:.2f}", RED, -14)]:
    xv = 70 + 480 * (v + 0.5) / 3.5
    f.dot(xv, c + 70, 5, col_, col_)
    N(xv, c + 70 + dy, lab, col_, 10.5, "middle", "bold")
f.arrow(70 + 480 * 0.7 / 3.5, c + 92, 70 + 480 * (eg + 0.5) / 3.5, c + 92, RED, 1.3)
N(70 + 480 * 1.6 / 3.5, c + 108, "差 0.3 × 7.5 = 2.25，沿「更像柴犬」的方向外推", RED, 10.5, "middle", "bold")
H(60, c + 140, "b. 它和 classifier guidance 是同一个式子，只是梯度从哪来不同", INK, 11.5)
f.rect(60, c + 152, 520, 46, "#FFFFFF", GRAY, 1.2, 6)
N(72, c + 170, "classifier guidance 2021：ε_{∅} − w·√(1−ā_{t})·∇log p_{φ}(c | x_{t})", INK, 10.5, weight="bold")
N(72, c + 188, "要另训一个吃带噪图的分类器 p_{φ}，只适合类别条件", RED, 10)
f.arrow(320, c + 200, 320, c + 220, PURPLE, 1.3)
N(330, c + 214, "贝叶斯：∇log p(c|x_{t}) = ∇log p(x_{t}|c) − ∇log p(x_{t})", PURPLE, 10)
f.rect(60, c + 224, 520, 46, "#FFFFFF", GREEN, 1.4, 6)
N(72, c + 242, "CFG 2022：两个 score 都由同一网络给 → (ε_{c} − ε_{∅})", INK, 10.5, weight="bold")
N(72, c + 260, "训练时约 10% 样本丢掉条件，一个网络学会两种预测；文生图标配", GREEN, 10)

# b. 同一坐标系的落点
GX0 = 630
vsep(GX0 - 24, c + 4, c + 290)
H(GX0, c + 8, "c. 同一批 60 个起点、同一 2D 坐标，条件 = 柴犬（团 A），DDIM 50 步", INK, 11.5)
XL, XR, YB, YT = -2.4, 2.8, 0.25, 1.95
for k, wv in enumerate(WS):
    bx, by, bw_, bh = GX0 + k * 130, c + 24, 118, 112
    f.rect(bx, by, bw_, bh, "#FFFFFF", "#D5DAE1", 1, 4)
    gx = lambda v: bx + (v - XL) / (XR - XL) * bw_  # noqa: E731,B023
    gy = lambda v: by + bh - (v - YB) / (YT - YB) * bh  # noqa: E731,B023
    f.line(gx(MU[0][0]), by + 4, gx(MU[0][0]), by + bh - 4, ORANGE, 0.9, dash=True)
    for p_ in ENDS[wv]:
        f.dot(gx(np.clip(p_[0], XL, XR)), gy(np.clip(p_[1], YB, YT)), 1.8, RED if wv else GRAY, "none", 0)
    mx = ST[wv][1]
    f.line(gx(mx), by + bh - 14, gx(mx), by + bh, RED, 2.2)
    pct, mxv, sd = ST[wv]
    H(bx + bw_ / 2, by + bh + 16, "w = 0（无条件）" if wv == 0 else f"w = {wv:g}", INK if wv else GRAY, 11, "middle")
    N(bx + bw_ / 2, by + bh + 32, f"落进 A {pct:.0f}%", GREEN if pct > 90 else RED, 10, "middle", "bold")
    N(bx + bw_ / 2, by + bh + 47, f"x 均值 {mxv:.2f}", RED if mxv > 1.75 else INK, 10, "middle")
    N(bx + bw_ / 2, by + bh + 62, f"x 散度 {sd:.2f}", RED if sd < 0.12 else INK, 10, "middle")
N(GX0, c + 222, "橙虚线 = 团 A 中心 x = 1.6；红短线 = 落点均值", MUTED, 10)
N(GX0, c + 246, f"w 从 1 → 7.5：均值被推过团心 {ST[1][1]:.2f} → {ST[7.5][1]:.2f}（2D 版「过饱和」），", RED, 10.5, weight="bold")
N(GX0, c + 263, f"x 散度 {ST[1][2]:.2f} → {ST[7.5][2]:.2f}（多样性掉一半以上）；本例算得", RED, 10.5, weight="bold")

ry = c + 300
sep(ry - 12)
H(60, ry + 6, "d. 之后的改进：一条去掉分类器，一条省掉第二次前向，一条治过饱和")
imp = [("Classifier guidance 2021", "额外分类器梯度引导", "首次超过 GAN；但只适合类别条件", GRAY),
       ("CFG 2022", "丢条件训练，同一网络两次前向，无需分类器", "成为文生图标配；SD 常用 w = 5–7.5", BLUE),
       ("Guidance 蒸馏 2024", "把「两次前向 + 放大」蒸进一个模型（FLUX-dev）", "推理成本减半", GREEN),
       ("限定区间 / APG 2024", "只在中段噪声加引导 / 去掉引起过饱和的平行分量", "高引导下保持色彩与多样性", GREEN)]
for k, (nm, what, eff, col_) in enumerate(imp):
    by_ = ry + 20 + k * 28
    f.rect(60, by_, 196, 22, col_, "none", 0, 11, op=0.14)
    N(70, by_ + 15, nm, col_ if col_ != GRAY else INK, 10.5, weight="bold")
    N(268, by_ + 15, what, INK, 10.5)
    N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
y = y0 + H4 + 20

# ================= ⑤ 离散 token 路线 =================
NT, TR = 256, 8
prev, MG = NT, []
for t in range(1, TR + 1):
    m = int(math.floor(NT * math.cos(math.pi / 2 * t / TR)))
    MG.append(prev - m)
    prev = m
SC = [1, 2, 3, 4, 5, 6, 8, 10, 13, 16]
H5 = 430
y0 = y
c = f.section(y, H5, f"⑤ 图当 token：逐个预测要 256 次前向，MaskGIT 并行填 8 轮，VAR 按尺度出 10 张图（共 {sum(s * s for s in SC)} token）",
              "MM.8.9")
H(60, c + 8, "a. 同一张 16×16 token 图，格子深浅 = 第几次前向生成的")
CW = 7
H(60, c + 30, "逐 token（Parti / LlamaGen）", PURPLE, 11)
f.cells(60, c + 40, list(range(1, NT + 1)), cw=CW, ch=CW, color=(124, 92, 196), vmax=NT, gap=0, cols=16)
N(60, c + 172, "256 次前向，每次 1 个", PURPLE, 10.5, weight="bold")
order = rng.permutation(NT)
rnd_of = np.zeros(NT)
acc = 0
for r_, n_ in enumerate(MG):
    rnd_of[order[acc:acc + n_]] = r_ + 1
    acc += n_
MX = 260
H(MX, c + 30, "MaskGIT（余弦调度）", BLUE, 11)
f.cells(MX, c + 40, rnd_of.tolist(), cw=CW, ch=CW, color=(63, 134, 204), vmax=TR, gap=0, cols=16)
N(MX, c + 172, "8 次前向，每轮并行填一批", BLUE, 10.5, weight="bold")
f.bars(MX + 128, c + 60, MG, labels=[str(i + 1) for i in range(TR)], bw=12, gap=3, hmax=60, color=BLUE, fmt="{:d}")
N(MX + 128, c + 150, "每轮新填数：先少后多", MUTED, 9.5)
N(MX + 128, c + 162, "（置信度最高的先定）", MUTED, 9.5)
VX = 560
vsep(VX - 20, c + 26, c + 180)
H(VX, c + 30, "VAR next-scale：每次前向出一整张更细的 token 图", GREEN, 11)
xv = VX
for k, s in enumerate(SC):
    side = 44
    for a in range(s):
        for b in range(s):
            f.rect(xv + b * side / s, c + 44 + a * side / s, side / s, side / s, GREEN, "#FFFFFF", 0.3 if s > 6 else 0.6, 0,
                   op=0.2 + 0.08 * k)
    N(xv + side / 2, c + 104, f"{s}×{s}", MUTED, 9.5, "middle")
    N(xv + side / 2, c + 118, f"{k + 1}", GREEN, 9.5, "middle", "bold")
    xv += side + 13
N(VX, c + 140, "第 k 步看前面所有粗尺度，一次并行出第 k 张；共 10 次前向", GREEN, 10.5, weight="bold")
N(VX, c + 158, "从粗到细，像画家先铺色块再描细节；尺度表 1,2,3,4,5,6,8,10,13,16", MUTED, 10)

ry = c + 200
sep(ry - 12)
H(60, ry + 6, "b. 路线演进：每一步对着前者的一个弱点（FID 越低越好；对照扩散 DiT-XL/2 为 2.27）")
imp = [("VQGAN + Transformer / Parti 2021–22", "图切成码本 token 逐个预测，Parti 20B", "质量高但逐 token 慢", GRAY),
       ("MaskGIT 2022", "单向逐个太慢 → 双向 Transformer 每轮并行填一批", "8 步出图", BLUE),
       ("VAR 2024", "逐 token 的光栅顺序不自然 → 改成逐尺度预测", "ImageNet 256 FID 1.73，首次自回归超扩散", GREEN),
       ("LlamaGen 2024", "专用结构难复用 → 原版 Llama 架构直接做类条件生成", "与 LLM 基础设施同构", PURPLE),
       ("MAR 2024", "码本量化丢细节 → 连续 token + 小扩散头算损失", "去掉码本，质量提升", GREEN)]
for k, (nm, what, eff, col_) in enumerate(imp):
    by_ = ry + 20 + k * 28
    f.rect(60, by_, 250, 22, col_, "none", 0, 11, op=0.14)
    N(70, by_ + 15, nm, col_ if col_ != GRAY else INK, 10.5, weight="bold")
    N(322, by_ + 15, what, INK, 10.5)
    N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
y = y0 + H5 + 20
# ================= ⑤ 可控生成 =================
y0 = y
H5 = 260
y = f.section(y0, H5, "⑥ 可控：原模型冻住，ControlNet 复制一份编码器吃边缘图、零卷积接回，起步不改输出；IP-Adapter 只加 22M",
              "MM.8.8")
f.rect(60, y + 20, 70, 70, "#FFFFFF", "#8A94A6", 1, 2)
f.ellipse(95, y + 58, 22, 20, "none", INK, 1.4)
f.path(f"M78 {y + 44} L82 {y + 28} L90 {y + 40} M112 {y + 44} L108 {y + 28} L100 {y + 40}", INK, 1.4)
f.text(95, y + 106, "边缘图条件", 10, "middle", color=MUTED)
f.arrow(134, y + 55, 170, y + 55, GREEN, 1.3)
f.rect(174, y + 30, 120, 50, *KIND["idx"], 1.4, 6)
f.text(234, y + 52, "编码器副本", 11, "middle", "bold")
f.text(234, y + 68, "训练", 10, "middle", "bold", GREEN)
f.rect(306, y + 40, 46, 30, "#FFFFFF", GREEN, 1.4, 4)
f.text(329, y + 60, "0-conv", 10, "middle", "bold", GREEN)
f.rect(174, y + 110, 120, 50, *KIND["gray"], 1.4, 6)
f.text(234, y + 132, "原 U-Net / DiT", 11, "middle", "bold")
f.text(234, y + 148, "❄ 冻结", 10, "middle", "bold", RED)
f.arrow(352, y + 55, 380, y + 120, GREEN, 1.3)
f.plus(390, y + 135)
f.arrow(296, y + 135, 378, y + 135, INK, 1.3)
f.arrow(402, y + 135, 440, y + 135, INK, 1.3)
dog(446, y + 100, 70)
f.text(400, y + 182, "零卷积权重 = 0：第 0 步副本输出 0，生成和原模型一样", 10.5, "middle", "bold", GREEN)
EX = 620
f.line(EX - 20, y + 6, EX - 20, y + H5 - 70, "#D5DAE1", 1, dash=True)
f.text(EX, y + 8, "其他控制与编辑方式", 12, "start", "bold")
for k, (items_, c) in enumerate([(["参考图", "解耦交叉注意力", "IP-Adapter 22M"], BLUE),
                                 (["3–5 张主体照", "DreamBooth / LoRA 微调", "定制主体"], ORANGE),
                                 (["原图加噪到 t", "再去噪", "SDEdit"], PURPLE),
                                 (["换 prompt 词", "改交叉注意力图", "Prompt-to-Prompt"], PURPLE),
                                 (["“给狗戴墨镜”", "指令编辑模型", "InstructPix2Pix"], GREEN)]):
    f.chain(EX, y + 22 + k * 32, items_, c, size=10, gap=14)
y = y0 + H5 + 20

# ================= ⑥ 视频 =================
y0 = y
H6 = 270
T_lat = 1 + 120 // 4
per = (720 // 8 // 2) * (1280 // 8 // 2)
y = f.section(y0, H6, f"⑦ 5 秒 720p 视频：3D VAE 压成 {T_lat} 个 latent 帧 × {per:,} = {T_lat * per:,} token，是单图的 109 倍",
              "MM.10.1")
f.text(60, y + 8, "121 帧 × 720×1280", 11.5, "start", "bold")
for k in range(10):
    f.rect(60 + k * 9, y + 20 + k * 4, 80, 45, "#F6F7F9", "#8A94A6", 0.8, 2)
dog(130, y + 52, 40)
f.trap(232, y + 70, 70, 80, 36, "ffn", "3D VAE")
f.text(267, y + 124, "4×8×8 压缩", 10, "middle", color=MUTED)
f.text(320, y + 8, f"{T_lat} × 90 × 160 latent", 11.5, "start", "bold", BLUE)
for k in range(5):
    f.rect(320 + k * 8, y + 30 + k * 6, 60, 34, *KIND["ffn"], 0.8, 2)
f.text(400, y + 100, "→ 切 1×2×2 时空 patch", 10.5, "start", "bold", ORANGE)
f.text(400, y + 118, f"每 latent 帧 45×80 = {per:,} token", 10.5, "start", color=MUTED)
for k, (nm, n, c) in enumerate([("512² 图（DiT）", 1024, "#8A94A6"), ("5 s 720p 视频", T_lat * per, RED)]):
    yy = y + 20 + k * 30
    f.text(760, yy + 13, nm, 10.5, "end", "bold")
    wv = 30 * math.log2(n / 256)
    f.rect(768, yy + 2, wv, 18, c, "none", 0, 2, op=0.8)
    f.text(774 + wv, yy + 15, f"{n:,} token", 10.5, "start", "bold", c)
f.text(620, y + 88, "条长 = log；全时空注意力成本 ∝ token²：约 1.2 万倍（计算）", 10.5, "start", "bold", RED)
f.chain(60, y + 150, ["2D U-Net + 时间层（AnimateDiff）", "全时空 DiT（Sora、HunyuanVideo 13B、Wan2.1 14B）", "Diffusion Forcing：每帧不同噪声，可续写"],
        BLUE, size=10.5, gap=18)
f.text(60, y + 196, "Sora 报告三件事：spacetime patch、原生分辨率 / 时长训练、重写 caption", 10.5, color=MUTED)
f.text(620, y + 116, "假设 patch 1×2×2、帧数按 1 + 120/4 计", 10, color=MUTED)
y = y0 + H6 + 20


# ================= ⑧ 3D + 世界模型 =================
NS = 16
zb = np.linspace(0, 6, NS + 1)
zm = (zb[:-1] + zb[1:]) / 2
dl = 6 / NS


def sigma(z):
    return 0.9 * np.exp(-0.5 * ((z - 2) / 0.3) ** 2) + 12 * np.exp(-0.5 * ((z - 4) / 0.25) ** 2)


sg = sigma(zm)
al_n = 1 - np.exp(-sg * dl)
T_n = np.concatenate([[1], np.cumprod(1 - al_n)[:-1]])
w_n = T_n * al_n
col_z = np.where(zm < 3, 0.2, 0.9)
C_n = float((w_n * col_z).sum())
GS = [(2.0, 0.45, 0.3, 0.5, 0.2), (4.0, 0.95, 0.1, 0.4, 0.9)]  # 深度、不透明度 o、光线离中心 d、尺度 s、颜色
al_g = np.array([o * math.exp(-0.5 * d_ ** 2 / s_ ** 2) for _, o, d_, s_, _ in GS])
T_g = np.concatenate([[1], np.cumprod(1 - al_g)[:-1]])
w_g = T_g * al_g
C_g = float((w_g * np.array([g[4] for g in GS])).sum())
H8 = 590
y0 = y
c = f.section(y, H8, f"⑧ 3D：NeRF 与 3DGS 用同一个合成公式 w = T·α，差在 α 从哪来——查 MLP {NS} 次 vs 光栅化 2 个高斯",
              "MM.10.2 · MM.10.3 · MM.10.4")
H(60, c + 8, "a. 同一条光线：前面一层半透明的「玻璃」（颜色 0.2），后面是柴犬的毛（颜色 0.9）；示意场景，权重现算")
ZX0, ZX1 = 150, 650
zx = lambda z: ZX0 + z / 6 * (ZX1 - ZX0)  # noqa: E731
# NeRF 行
ny = c + 40
H(60, ny + 16, "NeRF", RED, 12)
N(60, ny + 32, f"MLP 查 {NS} 次", MUTED, 10)
N(60, ny + 46, "（原文 64 + 128）", MUTED, 10)
zz = np.linspace(0, 6, 200)
sgz = sigma(zz)
poly([(zx(a), ny + 60 - math.sqrt(b / 12) * 56) for a, b in zip(zz, sgz)], ORANGE, 1.4)
N(ZX0 + 4, ny + 10, "σ(z) 密度（√ 刻度）", ORANGE, 10, weight="bold")
N(zx(4) + 28, ny + 16, "薄表面：16 个点只踩中 2 个 → 原文再加 128 个细采样", RED, 9.5, weight="bold")
f.line(ZX0, ny + 60, ZX1, ny + 60, GRAY)
for i in range(NS):
    f.dot(zx(zm[i]), ny + 60, 2.8, "#FFFFFF", RED, 1.2)
for i in range(NS):
    hb = w_n[i] * 60
    f.rect(zx(zm[i]) - 9, ny + 130 - hb, 18, max(hb, 0.5), RED, "none", 0, 1, op=0.8)
    if w_n[i] > 0.02:
        N(zx(zm[i]), ny + 126 - hb, f"{w_n[i]:.2f}", RED, 9, "middle", "bold")
f.line(ZX0, ny + 130, ZX1, ny + 130, GRAY)
N(ZX0 - 6, ny + 128, "w_{i}", RED, 10, "end", "bold")
N(ZX1 + 8, ny + 112, f"C = Σ w·c = {C_n:.2f}", RED, 11.5, weight="bold")
# 3DGS 行
gy_ = c + 190
H(60, gy_ + 16, "3DGS", GREEN, 12)
N(60, gy_ + 32, "2 个高斯", MUTED, 10)
N(60, gy_ + 46, "按深度排好序", MUTED, 10)
f.line(ZX0, gy_ + 40, ZX1, gy_ + 40, GRAY)
for k, (z_, o, d_, s_, cc) in enumerate(GS):
    f.ellipse(zx(z_), gy_ + 40 - d_ * 50, s_ * 50, s_ * 60, f"rgba(62,154,92,{o * 0.35:.2f})", GREEN, 1)
    N(zx(z_) + s_ * 50 + 6, gy_ + 18, f"o = {o}，偏 {d_}", GREEN, 9.5)
    N(zx(z_) + s_ * 50 + 6, gy_ + 32, f"α = o·e^{{−d²/2s²}} = {al_g[k]:.2f}", GREEN, 9.5, weight="bold")
for k, (z_, *_rest) in enumerate(GS):
    hb = w_g[k] * 60
    f.rect(zx(z_) - 14, gy_ + 130 - hb, 28, hb, GREEN, "none", 0, 1, op=0.8)
    N(zx(z_), gy_ + 126 - hb, f"{w_g[k]:.2f}", GREEN, 9.5, "middle", "bold")
f.line(ZX0, gy_ + 130, ZX1, gy_ + 130, GRAY)
N(ZX0 - 6, gy_ + 128, "w_{k}", GREEN, 10, "end", "bold")
N(ZX1 + 8, gy_ + 112, f"C = {C_g:.2f}", GREEN, 11.5, weight="bold")
N(60, c + 342, "同一公式 w = T·α（T = 前面各层透过的比例），整条可微 → 多视角光度误差回传", INK, 10.5)
N(60, c + 358, "NeRF：α 靠沿光线密集采样、每点过一遍 MLP；3DGS：每个高斯投到屏幕算一次 α，排序混合", INK, 10.5)
# 右：耗时 + 改进
RX = 790
vsep(RX - 20, c + 26, c + 330)
H(RX, c + 30, "b. 每一步改进对着前者的弱点", INK, 11.5)
for k, (nm, what, lab, v, col_) in enumerate([("NeRF 2020", "单场景 MLP", "训练 1–2 天", 5.0, RED),
                                             ("Instant-NGP 2022", "多分辨率哈希网格", "秒到分钟", 2.0, GREEN),
                                             ("Mip-NeRF 360 2022", "锥体积分抗锯齿", "360° 无界场景", 3.0, ORANGE),
                                             ("3DGS 2023", "显式高斯光栅化", "1080p ≥ 30 fps", 1.0, GREEN)]):
    yy = c + 46 + k * 48
    H(RX, yy + 12, nm, col_, 11)
    N(RX, yy + 30, what, MUTED, 10)
    f.rect(RX + 140, yy + 2, v * 28, 16, col_, "none", 0, 2, op=0.8)
    N(RX + 146 + v * 28, yy + 14, lab, col_, 10.5, weight="bold")
N(RX, c + 252, "3DGS 质量达 Mip-NeRF 360 水平，", GREEN, 10.5, weight="bold")
N(RX, c + 268, "逐步取代 NeRF", GREEN, 10.5, weight="bold")
N(RX, c + 292, "条长 = 相对耗时（示意，越短越快）", MUTED, 10)
# 3D 生成 + 世界模型
gy = c + 380
sep(gy - 6)
H(60, gy + 14, "c. 文生 3D：没有 3D 数据，借 2D 扩散")
f.chain(60, gy + 26, ["渲染一张视图", "加噪给 2D 扩散", "(ε_{φ} − ε) 当梯度回传 3D"], RED, size=10.5, gap=16)
N(60, gy + 66, "DreamFusion SDS：零 3D 数据，但慢，还会长出多张脸（Janus）", RED, 10.5, weight="bold")
f.chain(60, gy + 80, ["多视角扩散 Zero123 / MVDream", "LRM 单图 5 秒出 3D"], GREEN, size=10.5, gap=16)
N(60, gy + 120, "多视角一致缓解 Janus；前馈大重建（LRM / TRELLIS）把分钟级优化变成一次前向", GREEN, 10.5)
WX = 640
vsep(WX - 20, gy, gy + 140)
H(WX, gy + 14, "d. 世界模型：s_{t+1} ~ p_{θ}(s_{t+1} | s_{≤t}, a_{t})")
for k in range(3):
    xk = WX + k * 140
    f.rect(xk, gy + 28, 70, 50, "#F6F7F9", "#8A94A6", 1, 3)
    dog(xk + 2 + k * 10, gy + 30, 46)
    N(xk + 35, gy + 92, ["s_{t-1}", "s_{t}", "s_{t+1}（预测）"][k], GREEN if k == 2 else INK, 10.5, "middle", "bold")
    if k < 2:
        f.arrow(xk + 74, gy + 53, xk + 136, gy + 53, PURPLE, 1.3, "按 → 右" if k == 1 else "")
N(WX, gy + 112, "Dreamer 潜空间想象训练 → Genie 无标注视频学 8 个隐动作（11B）", PURPLE, 10.5, weight="bold")
N(WX, gy + 130, "→ GameNGen 实时模拟 DOOM 约 20 fps → V-JEPA 2 / Cosmos 走向机器人规划", PURPLE, 10.5, weight="bold")
y = y0 + H8 + 20

y = lineage_panel(f, y, "MM3", "⑨")
finish(f, y, "MM3", f"账本：512² → 64×64×4（÷48）· t = 500 时 √ā = {a5:.2f} · DDIM 50 · DPM-Solver 10–20 · LCM 4 · Turbo 1 · DiT-XL/2 FID 2.27 · "
       f"VAR 1.73 · MaskGIT 8 步 · CFG w 5–7.5 · 丢条件约 10% · IP-Adapter 约 22M 参数 · 5 秒 720p 视频 {T_lat * per:,} token · 3DGS ≥30 fps · Genie 11B · GameNGen 20 fps · "
       f"算得：4 步误差 DDIM {ERR_D[i4]:.2f} / RF {ERR_R[i4]:.2f}，CFG w=7.5 均值 {ST[7.5][1]:.2f}、散度 {ST[7.5][2]:.2f}，NeRF C={C_n:.2f} / 3DGS C={C_g:.2f}；"
       "示意：去噪格子、ε 0.2 / 0.5、光线场景")

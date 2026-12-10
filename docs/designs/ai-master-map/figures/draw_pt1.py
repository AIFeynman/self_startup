"""PT1 预训练算法：目标函数、优化器、学习率与 batch（PT.1–PT.3）。
数字照抄 map.json。图上标“算得 / 模拟”的都用 numpy 现算：狭长碗上 SGD / 动量 / Adam / Lion 轨迹、同一梯度矩阵在四种优化器下的奇异值谱、
β₂ 尖峰记忆、NS5 / DSV4 hybrid 多项式复合、按形状缩放的 update RMS、fc1 拆块正交化、动量自相关、噪声二次型上各调度的期望 loss、
Adam 早期 v̂ 波动；例句、相似度矩阵、logit 曲线形状为示意。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
TEAL = "#0D9488"
f, y = start("PT1", "贯穿例子：一句「猫 坐 在 垫 子 上」→ 用什么目标算 loss → 梯度矩阵怎么变成一步更新 → 学习率与 batch 怎么排")

y = graph_panel(
    f, y, "PT1", "① 图谱：目标定 loss，优化器把梯度变成方向，Muon 把方向的奇异值拉平，调度决定每步走多远",
    lanes=[("目标 · loss 怎么算", 0, 1), ("经典优化器 · 逐元素自适应", 1, 2), ("Muon · 整矩阵正交化与配套", 2, 4),
           ("调度 · 步长与 batch", 4, 5)],
    pos={"PT.1.6": (0, 0), "PT.1.1": (0, 1), "PT.1.3": (0, 2), "PT.1.2": (0, 3), "PT.1.5": (0, 4), "PT.1.4": (0, 5),
         "PT.2.1": (1, 0), "PT.2.2": (1, 1), "PT.2.3": (1, 2), "PT.2.5": (1, 3), "PT.2.4": (1, 4), "PT.2.13": (1, 5),
         "PT.2.6": (2, 2), "PT.2.9": (2, 3), "PT.2.7": (2, 4), "PT.2.8": (2, 5),
         "PT.2.11": (3, 1), "PT.2.10": (3, 3), "PT.2.12": (3, 5),
         "PT.3.1": (4, 0), "PT.3.2": (4, 1), "PT.3.3": (4, 2), "PT.3.4": (4, 3), "PT.3.6": (4, 4), "PT.3.5": (4, 5)},
    edges=[("PT.1.1", "PT.1.6", "多预测几个", "evo"), ("PT.1.3", "PT.1.1", "FIM 仍用交叉熵", "use"),
           ("PT.1.2", "PT.1.3", "单 token → 片段", "evo"), ("PT.1.2", "PT.1.5", "全遮盖率加权", "evo"),
           ("PT.2.1", "PT.2.2", "动量 = 一阶矩", "evo"), ("PT.2.2", "PT.2.3", "m、v 太占显存", "cause"),
           ("PT.2.4", "PT.2.13", "加速被高估", "cause"),
           ("PT.2.5", "PT.2.6", "去累积 = 正交化", "evo"), ("PT.2.6", "PT.2.9", "1e-5 推不动", "cause"),
           ("PT.2.9", "PT.2.7", "RMS 偏低", "cause"), ("PT.2.7", "PT.2.8", "按语义块缩放", "evo"),
           ("PT.2.6", "PT.2.11", "整矩阵 vs 分片", "cause"), ("PT.2.6", "PT.2.10", "谱更满 logit 爆", "cause"),
           ("PT.2.7", "PT.2.12", "微调失配", "cause"),
           ("PT.3.1", "PT.3.2", "warmup 后接余弦", "use"), ("PT.3.2", "PT.3.3", "去掉总步数", "evo"),
           ("PT.3.3", "PT.3.4", "衰减期换数据", "use"), ("PT.3.4", "PT.3.6", "免调度的另一路", "evo")],
    cols=5, rows=6, card_w=178, row_gap=62, ids="PT.1–PT.3 · 25 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.8, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def vsep(x, y0_, y1_):
    f.line(x, y0_, x, y1_, "#D5DAE1", 1, dash=True)


def hsep(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


class Ax:
    def __init__(s, x, yy, w, h, xr, yr, xlog=False, ylog=False):
        s.x, s.y, s.w, s.h, s.xr, s.yr, s.xlog, s.ylog = x, yy, w, h, xr, yr, xlog, ylog

    def X(s, v):
        a, b = s.xr
        if s.xlog:
            v, a, b = math.log10(max(v, 1e-12)), math.log10(a), math.log10(b)
        return s.x + s.w * (v - a) / (b - a)

    def Y(s, v):
        a, b = s.yr
        if s.ylog:
            v, a, b = math.log10(max(v, 1e-12)), math.log10(a), math.log10(b)
        return s.y + s.h - s.h * (min(max(v, a), b) - a) / (b - a)

    def frame(s, xt=(), yt=(), xl="", yl=""):
        f.rect(s.x, s.y, s.w, s.h, "#FFFFFF", "#C3C9D3", 1)
        for v, lab in xt:
            f.line(s.X(v), s.y, s.X(v), s.y + s.h, "#EEF0F3", 0.8)
            N(s.X(v), s.y + s.h + 13, lab, MUTED, 9.5, "middle")
        for v, lab in yt:
            f.line(s.x, s.Y(v), s.x + s.w, s.Y(v), "#EEF0F3", 0.8)
            N(s.x - 5, s.Y(v) + 4, lab, MUTED, 9.5, "end")
        if xl:
            N(s.x + s.w, s.y + s.h + 27, xl, MUTED, 9.5, "end")
        if yl:
            N(s.x, s.y - 6, yl, MUTED, 9.5)

    def plot(s, xs, ys, col, sw=1.8, dash=False):
        poly([(s.X(a), s.Y(b)) for a, b in zip(xs, ys)], col, sw, dash)


def imp_rows(x, yy, rows, w_name=150, gap=24, eff_x=1140):
    for k, (nm, what, eff, col) in enumerate(rows):
        by = yy + k * gap
        f.rect(x, by, w_name, 19, col, "none", 0, 9, op=0.14)
        N(x + 8, by + 14, nm, col, 10.5, weight="bold")
        N(x + w_name + 10, by + 14, what, INK, 10.5)
        N(eff_x, by + 14, "→ " + eff, GREEN, 10.5, "end", "bold")


# ================= ② 训练目标 =================
H2 = 800
y0 = y
c = f.section(y, H2, "② 训练目标：自回归每位都监督，MLM 只学 15%，掩码扩散把所有遮盖率加权积分", "PT.1.1–PT.1.6")
H(60, c + 8, "a. 同一句 6 个 token：有色格 = 算 loss 的位置；右侧柱 = 每句拿到几个监督信号（算得）")
toks = ["猫", "坐", "在", "垫", "子", "上"]
TX, CWd = 196, 50
objs = [("自回归 CLM", "attn", [(t, i < 5) for i, t in enumerate(toks)], 5, "→ 下一个：−ln p，p=0.5→0.69，p=0.01→4.61"),
        ("MLM（BERT）", "ffn", [("猫", False), ("[M]", True), ("在", False), ("垫", False), ("子", False), ("上", False)], 0.9,
         "15% 位置：80% [MASK]、10% 随机、10% 不变"),
        ("ELECTRA", "idx", [("猫", True), ("站", True), ("在", True), ("垫", True), ("子", True), ("上", True)], 6,
         "每格判断“被换过吗”：站 = 生成器换的"),
        ("Span / FIM", "purple", [("猫", False), ("<X>", True), ("<X>", True), ("子", False), ("上", False), ("", False)], 0.9,
         "T5 遮 15%、平均 span 3；FIM 把中段挪到末尾"),
        ("掩码扩散", "emb", [("[M]", True), ("坐", False), ("[M]", True), ("垫", False), ("[M]", True), ("上", False)], 3,
         "遮盖率 t ~ U(0,1)，期望遮一半，按 1/t 加权"),
        ("MTP（深度 1）", "attn", [(t, i < 5) for i, t in enumerate(toks)], 9, "每位预测 t+1，再额外预测 t+2（绿弧）")]
BX0 = TX + 6 * CWd + 20
for r, (nm, kind, cells, nsup, note) in enumerate(objs):
    yy = c + 24 + r * 40
    H(TX - 12, yy + 18, nm, INK, 11.5, "end")
    fill, st = KIND[kind]
    for i, (t, sup) in enumerate(cells):
        if not t:
            continue
        f.rect(TX + i * CWd, yy, CWd - 6, 26, fill if sup else "#FFFFFF", st if sup else "#C3C9D3", 1.6 if sup else 0.8, 4)
        f.text(TX + i * CWd + (CWd - 6) / 2, yy + 18, t, 11, "middle", "bold", INK if sup else MUTED)
        if r == 5 and i < 4:
            f.curve(TX + i * CWd + 26, yy + 26, TX + (i + 2) * CWd + 14, yy + 27, bend=9, color=GREEN, sw=0.9)
    bw = nsup / 9 * 150
    f.rect(BX0, yy + 5, bw, 16, st, "none", 0, 3, op=0.85)
    N(BX0 + bw + 6, yy + 18, f"{nsup:g} / 句", st, 10.5, weight="bold")
    N(BX0 + 210, yy + 18, note, INK, 10.5)
N(BX0, c + 24 + 6 * 40 + 6, "MLM 0.9 = 6 × 15%；扩散 3 = 6 × E[t]；MTP 9 = 5 + 4", MUTED, 10)

# b. 遮盖率坐标
bt = c + 300
hsep(bt - 14)
H(60, bt + 8, "b. 同一坐标：训练时用到哪些遮盖率（横轴 = 被遮比例 t）")
ax = Ax(100, bt + 40, 440, 160, (0, 1), (0, 8))
ax.frame([(0, "0"), (0.15, "0.15"), (0.5, "0.5"), (1, "1")], [], "遮盖率 t", "训练权重（示意高度）")
ts = np.linspace(0.125, 1, 120)
ax.plot(ts, 1 / ts, PURPLE, 2.2)
f.rect(ax.X(0.02), ax.Y(1.0), ax.X(1) - ax.X(0.02), ax.Y(0) - ax.Y(1.0), PURPLE, "none", 0, 0, op=0.0)
N(ax.X(0.56), ax.Y(7.2), "MDLM / LLaDA：t ~ U(0,1)，权重 1/t", PURPLE, 10.5, weight="bold")
N(ax.X(0.56), ax.Y(7.2) + 15, "= 所有遮盖率 MLM 的加权积分", PURPLE, 10)
f.curve(ax.X(0.55), ax.Y(6.9), ax.X(0.2), ax.Y(5.2), bend=-10, color=PURPLE, sw=1)
for tv, hgt, col, lab, dx in [(0.15, 7.0, BLUE, "BERT / T5：固定 15%", 6), (0.5, 4.5, ORANGE, "UL2 X：高遮盖 / 长 span", 6)]:
    f.line(ax.X(tv), ax.Y(0), ax.X(tv), ax.Y(hgt), col, 4)
    f.dot(ax.X(tv), ax.Y(hgt), 4, col, col)
    N(ax.X(tv) + dx, ax.Y(hgt) + 4, lab, col, 10.5, weight="bold")
f.rect(ax.X(0.6), ax.Y(2.2), ax.X(1) - ax.X(0.6), ax.Y(0) - ax.Y(2.2), ORANGE, "none", 0, 0, op=0.18)
N(ax.X(0.8), ax.Y(2.2) - 6, "UL2 S：遮整段后缀", ORANGE, 10, "middle", weight="bold")
N(100, bt + 232, "UL2 = R（15%、短 span）+ S + X 三种去噪器混合，用模式 token 切换", MUTED, 10)

# c. InfoNCE vs SigLIP
CX0 = 640
vsep(CX0 - 30, bt - 4, bt + 240)
H(CX0, bt + 8, "c. 同一个 4×4 batch：softmax 整行竞争 vs sigmoid 每格独立（梯度 |∂L/∂s| 算得）")
S = np.array([[0.9, 0.2, 0.1, 0.15], [0.6, 0.85, 0.2, 0.05], [0.2, 0.1, 0.8, 0.15], [0.1, 0.2, 0.1, 0.9]])
tau = 0.2
Z = S / tau
P = np.exp(Z - Z.max(1, keepdims=True))
P /= P.sum(1, keepdims=True)
g_nce = np.abs(P - np.eye(4))
tt, bb = 10.0, -5.0
lab = 2 * np.eye(4) - 1
g_sig = np.abs(1 / (1 + np.exp(lab * (tt * S + bb))))
for k, (nm, G, col, rgb) in enumerate([("InfoNCE（CLIP）", g_nce, BLUE, (63, 134, 204)), ("SigLIP", g_sig, GREEN, (62, 154, 92))]):
    gx = CX0 + 20 + k * 250
    H(gx, bt + 36, nm, col, 11.5)
    f.cells(gx, bt + 46, [float(v) for v in G.flatten()], cw=38, ch=26, cols=4, color=rgb, vmax=1.0, hot={4})
    for i in range(4):
        for j in range(4):
            N(gx + j * 39 + 19, bt + 46 + i * 27 + 17, f"{G[i, j]:.2f}", INK, 9.5, "middle", "bold" if i == j else "normal")
N(CX0 + 20, bt + 172, "行 = 图，列 = 文本；红框 = 难负例（s = 0.6）", MUTED, 10)
N(CX0 + 20, bt + 188, f"InfoNCE：一行共享分母 Σ e^{{s/τ}}（τ = {tau}），对角梯度被难负例拖大", BLUE, 10.5, weight="bold")
N(CX0 + 20, bt + 204, "→ 要全 batch 同步归一化，CLIP 用 32K batch、可学习 τ", BLUE, 10)
N(CX0 + 20, bt + 220, f"SigLIP：每格 σ(z(t·s + b)) 二分类（t = {tt:g}，b = {bb:g}）→ 小 batch 也稳", GREEN, 10.5, weight="bold")

# d. 改进
ry = bt + 262
hsep(ry - 12)
H(60, ry + 4, "d. 每一步改了前者的哪个弱点")
imp_rows(60, ry + 16, [
    ("RoBERTa 2019", "BERT 没训够：静态 → 动态掩码，删 NSP，更大 batch 与更多数据", "同架构显著提升", BLUE),
    ("ELECTRA 2020", "MLM 只学 15% 位置 → 生成器换词、判别器判全部位置", "同算力 GLUE 显著优于 BERT", GREEN),
    ("FIM 2022", "自回归补不了中间 → 50% 样本改成 PSM / SPM 顺序，不改架构", "左到右几乎零损失", PURPLE),
    ("MDLM · LLaDA", "D3PM 配方复杂 → 掩码扩散 = 加权 MLM；8B 从零训 2.3T token", "≈ Llama 3 8B，缓解反转诅咒", "#CC5B83"),
    ("MTP 2024", "一位只有 1 个监督 → 共享主干多预测 t+2…t+4（DSV3 权重 0.3 → 0.1）", "13B HumanEval +12%、MBPP +17%", ORANGE),
    ("z-loss · Rho-1", "softmax 归一化因子漂移 → 加 log²Z 惩罚；不是每个 token 都值得学 → 只学高价值", "logit 受控；数学提升", RED),
], w_name=118)
f.verdict(60, ry + 172, True, "开训检查：loss ≈ ln V，V = 6,400 → 8.76；初始 20 = logits 尺度错", 11)
N(640, ry + 172, "跨分词器比 bpb；ppl = e^{loss}；ModernBERT：RoPE + 8K", MUTED, 10.5)
y = y0 + H2 + 20

# ================= ③ 经典优化器 =================
H3 = 740
y0 = y
c = f.section(y, H3, "③ 经典优化器：SGD 被陡方向拖住，Adam / Lion 逐元素拉平步长，但拉不平整矩阵的谱", "PT.2.1–PT.2.5 · PT.2.13")


def run(kind, steps=30):
    p = np.array([-0.3, 0.9])
    m, v = np.zeros(2), np.zeros(2)
    pts = [p.copy()]
    for t in range(1, steps + 1):
        g = np.array([10 * p[0], p[1]])
        if kind == "sgd":
            p = p - 0.19 * g
        elif kind == "mom":
            m = 0.8 * m + g
            p = p - 0.04 * m
        elif kind == "adam":
            m = 0.9 * m + 0.1 * g
            v = 0.95 * v + 0.05 * g * g
            p = p - 0.08 * (m / (1 - 0.9 ** t)) / (np.sqrt(v / (1 - 0.95 ** t)) + 1e-8)
        else:
            u = np.sign(0.9 * m + 0.1 * g)
            m = 0.99 * m + 0.01 * g
            p = p - 0.05 * u
        pts.append(p.copy())
    return np.array(pts)


H(60, c + 8, "a. 同一个狭长碗 f = ½(10x² + y²)，从 (−0.3, 0.9) 走 30 步（真实迭代）")
BX, BY, BW, BH_ = 60, c + 22, 400, 220
f.rect(BX, BY, BW, BH_, "#FFFFFF", "#C3C9D3", 1)
bcx, bcy = BX + BW / 2, BY + BH_ / 2
sxs, sys_ = BW / 0.8, BH_ / 2.2
for lv in (0.02, 0.1, 0.25, 0.45):
    f.ellipse(bcx, bcy, math.sqrt(2 * lv / 10) * sxs, math.sqrt(2 * lv) * sys_, "none", "#D5DAE1", 0.9)
trj = [("SGD η=0.19", "sgd", RED), ("动量 μ=0.8", "mom", ORANGE), ("Adam β₂=0.95", "adam", GREEN), ("Lion sign", "lion", PURPLE)]
for k, (nm, kind, col) in enumerate(trj):
    P_ = run(kind)
    pts = [(bcx + a * sxs, bcy - b * sys_) for a, b in P_ if abs(a) < 0.4 and abs(b) < 1.1]
    poly(pts, col, 1.6)
    fl = 0.5 * (10 * P_[-1, 0] ** 2 + P_[-1, 1] ** 2)
    f.rect(BX + BW + 10, BY + 8 + k * 24, 14, 4, col, "none", 0, 1)
    N(BX + BW + 30, BY + 13 + k * 24, f"{nm}", col, 10, weight="bold")
    N(BX + BW + 30, BY + 25 + k * 24, f"30 步后 f = {fl:.3g}", MUTED, 9)
f.dot(bcx - 0.3 * sxs, bcy - 0.9 * sys_, 4, INK, INK)
f.dot(bcx, bcy, 3, "#fff", INK, 1.2)
N(BX + 4, BY + BH_ + 16, "红：陡方向来回弹；橙：来回抵消；绿 / 紫：两方向步长一样大", MUTED, 10)

# b. 奇异值谱
rng = np.random.default_rng(0)
m_, n_ = 48, 24
U0, _ = np.linalg.qr(rng.normal(size=(m_, m_)))
V0, _ = np.linalg.qr(rng.normal(size=(n_, n_)))
G0 = (U0[:, :n_] * np.array([10 ** (-i * 0.22) for i in range(n_)])) @ V0.T
Mm, Vv = np.zeros_like(G0), np.zeros_like(G0)
for t in range(200):
    g = G0 + 0.02 * rng.normal(size=G0.shape)
    Mm, Vv = 0.9 * Mm + 0.1 * g, 0.95 * Vv + 0.05 * g * g
upd = {"SGD / 动量": Mm, "Adam": Mm / (np.sqrt(Vv) + 1e-8), "Lion": np.sign(Mm)}
uu, _, vt = np.linalg.svd(Mm, full_matrices=False)
upd["Muon"] = uu @ vt
SX = 640
vsep(SX - 36, c + 4, c + 262)
H(SX, c + 8, "b. 同一个 48×24 梯度矩阵（谱被前几个方向垄断）的更新方向奇异值谱（算得）")
ax = Ax(SX + 30, c + 30, 290, 180, (0.5, 24.5), (0.005, 1.5), ylog=True)
ax.frame([(1, "1"), (8, "8"), (16, "16"), (24, "24")], [(1, "1"), (0.1, "0.1"), (0.01, "0.01")], "第 i 大奇异值", "σ_{i} / σ_{1}")
ecol = {"SGD / 动量": RED, "Adam": GREEN, "Lion": PURPLE, "Muon": TEAL}
for k, (nm, X) in enumerate(upd.items()):
    sv = np.linalg.svd(X, compute_uv=False)
    sv = sv / sv[0]
    ax.plot(np.arange(1, 25), sv, ecol[nm], 2.4 if nm == "Muon" else 1.8, dash=nm == "Lion")
    top = sv[0] ** 2 / np.sum(sv ** 2)
    N(SX + 334, c + 46 + k * 34, nm, ecol[nm], 11, weight="bold")
    N(SX + 334, c + 60 + k * 34, f"第 1 方向占能量 {top * 100:.0f}%", MUTED, 9.5)
N(SX + 334, c + 196, "逐元素除 √v、取符号", MUTED, 9.5)
N(SX + 334, c + 210, "都不改谱的形状", MUTED, 9.5)
N(SX + 30, c + 248, "Muon 取 UVᵀ：全部方向一样大 → 次要方向也学得动（见 ④）", TEAL, 10.5, weight="bold")

# c. β2 尖峰
r2 = c + 290
hsep(r2 - 14)
H(60, r2 + 4, "c. β₂ 记忆：30 倍梯度尖峰后的步长 1/√v（算得）")
ax = Ax(100, r2 + 24, 340, 120, (0, 1500), (0, 1.05))
ax.frame([(0, "0"), (500, "500"), (1000, "1000"), (1500, "1500 步")], [(0, "0"), (0.5, "0.5"), (1, "1")], "", "相对步长")
ks = np.arange(0, 1501, 5)
for b2, col in [(0.95, ORANGE), (0.999, RED)]:
    mult = 1 / np.sqrt(1 + (1 - b2) * 899 * b2 ** ks)
    ax.plot(ks, mult, col, 2)
    k90 = int(np.argmax(mult > 0.9) * 5)
    f.dot(ax.X(k90), ax.Y(0.9), 3.5, col, col)
    if b2 > 0.99:
        N(ax.X(k90) - 6, ax.Y(0.9) + 18, f"β₂ = {b2}：{k90} 步回到 90%", col, 10, "end", "bold")
    else:
        N(ax.X(130), ax.Y(0.35), f"β₂ = {b2}：跌得深，{k90} 步回到 90%", col, 10, "start", "bold")
N(100, r2 + 176, "0.999 的二阶矩记约 1000 步 → 预训练 / 后训练都用 0.95", RED, 10.5, weight="bold")

# d. 状态字节
DX = 500
vsep(DX - 20, r2 - 6, r2 + 180)
H(DX, r2 + 4, "d. 每参数额外存的优化器状态（FP32 字节，估算）")
st = [("SGD", 0, GRAY), ("动量 / Lion", 4, ORANGE), ("Adam m + v", 8, RED), ("Adam-mini", 4.4, GREEN), ("8-bit Adam", 2, GREEN),
      ("Adafactor", 0.3, GREEN)]
for k, (nm, b, col) in enumerate(st):
    yy = r2 + 18 + k * 24
    N(DX + 86, yy + 13, nm, INK, 10.5, "end")
    f.rect(DX + 92, yy + 2, max(2, b * 22), 15, col, "none", 0, 3, op=0.8)
    N(DX + 98 + b * 22, yy + 14, f"{b:g} B", col, 10.5, weight="bold")
N(DX, r2 + 172, "8-bit 降 75% · Adam-mini 降 45–50% · Adafactor 行列 O(m+n)", MUTED, 9.5)
EX = 860
vsep(EX - 20, r2 - 6, r2 + 180)
H(EX, r2 + 4, "AdamW：w ← w − η(m/(√v+ε) + λw)")
N(EX, r2 + 22, "衰减不被 √v 缩放，才是真正的权重衰减", DARK, 10.5, weight="bold")
for k, s_ in enumerate(["1D / Embedding：wd = 0", "β₂ = 0.95", "梯度裁剪 max_grad_norm 1.0", "update RMS ≈ 0.2"]):
    f.rect(EX, r2 + 34 + k * 24, 220, 20, "#FDE2E1", RED, 0.8, 4)
    N(EX + 8, r2 + 48 + k * 24, f"红线 {k + 1}：{s_}", RED, 10.5, weight="bold")
N(EX, r2 + 148, "对 RMSNorm γ 加 wd 会破坏激活方差", MUTED, 10)
N(EX, r2 + 164, "RL 极长 CoT 裁剪压到 0.5", MUTED, 10)

# e. 改进
ry = r2 + 196
hsep(ry - 8)
H(60, ry + 8, "e. 每一步改了前者的哪个弱点")
imp_rows(60, ry + 18, [
    ("Nesterov 1983", "动量冲过头 → 在前瞻点 w − ημv 处求梯度；Muon 内部仍用它", "凸问题最优速率", ORANGE),
    ("AdamW 2019", "L2 正则被 √v 缩放、弱化 → 衰减直接作用于参数", "成为 LLM 默认", GREEN),
    ("Lion 2023", "存 m、v 两份 → 只存一份动量取符号；lr 小 3–10×、wd 大 3–10×", "大 batch 下优于 AdamW", PURPLE),
    ("Sophia 2023", "经验预条件 → 对角 Hessian 估计 + 逐元素裁剪", "GPT-2 规模步数约一半", PURPLE),
    ("Shampoo · SOAP", "逐元素 → 左右 Kronecker 因子 L^{−1/4}GR^{−1/4}；SOAP 在其特征基跑 Adam", "墙钟 −28%；迭代 −40%、墙钟 −35%", BLUE),
    ("GaLore 2024", "全秩状态 → 梯度投影到低秩子空间存状态", "24GB 消费卡预训练 7B", GREEN),
    ("严格横评 2025", "各自弱调参基线 → 每个优化器同等调参、多规模比到同一 loss", "1.2B 上仅约 1.1×", RED),
], w_name=118, gap=23)
y = y0 + H3 + 20

# ================= ④ Muon =================
H4 = 690
y0 = y
c = f.section(y, H4, "④ Muon：奇异值全推到 1；NS5 推不动 1e-5，M4 10 步表推到 0.997；按形状缩放对齐 AdamW", "PT.2.6–PT.2.9")
a5 = (3.4445, -4.7750, 2.0315)
NS5 = [a5] * 5
HYB = [a5] * 8 + [(2, -1.5, 0.5)] * 2


def comp(s, steps):
    for A, B_, C in steps:
        s = A * s + B_ * s ** 3 + C * s ** 5
    return s


def traj(s, steps):
    out = [s]
    for A, B_, C in steps:
        s = A * s + B_ * s ** 3 + C * s ** 5
        out.append(s)
    return out


H(60, c + 8, "a. 每步 σ ← aσ+bσ³+cσ⁵，U、V 不动（算得）")
ax = Ax(90, c + 30, 330, 180, (1e-6, 1), (0, 1.25), xlog=True)
ax.frame([(10.0 ** e, f"1e{e}" if e else "1") for e in range(-6, 1)], [(0, "0"), (0.5, "0.5"), (1, "1")], "输入奇异值 σ（对数）", "F(σ)")
sg = np.logspace(-6, 0, 160)
ax.plot(sg, [comp(v, NS5) for v in sg], ORANGE, 2)
ax.plot(sg, [comp(v, HYB) for v in sg], BLUE, 2)
f.line(ax.X(1e-5), ax.y, ax.X(1e-5), ax.y + ax.h, RED, 1, dash=True)
f.dot(ax.X(1e-5), ax.Y(0.997), 5, GREEN, GREEN)
f.dot(ax.X(1e-5), ax.Y(comp(1e-5, HYB)), 4, BLUE, BLUE)
f.dot(ax.X(1e-5), ax.Y(comp(1e-5, NS5)), 4, ORANGE, ORANGE)
N(ax.X(1e-5) + 8, ax.Y(0.997) - 6, "M4 表 3：0.997", GREEN, 10, weight="bold")
N(ax.X(1e-5) + 8, ax.Y(comp(1e-5, HYB)) + 4, f"DSV4 hybrid {comp(1e-5, HYB):.2f}", BLUE, 10, weight="bold")
N(ax.X(1e-5) + 8, ax.Y(comp(1e-5, NS5)) - 6, f"NS5 {comp(1e-5, NS5):.3f}", ORANGE, 10, weight="bold")
N(ax.X(0.02), ax.Y(1.18), "NS5 在 0.7–1.2 振荡", ORANGE, 10, "middle")

# b. 逐步轨迹
TX2 = 470
vsep(TX2 - 20, c + 4, c + 276)
H(TX2, c + 8, "b. σ = 1e-5 逐步被放大多少（对数，算得）")
ax2 = Ax(TX2 + 30, c + 30, 270, 180, (0, 10), (1e-5, 2), ylog=True)
ax2.frame([(k, str(k)) for k in range(0, 11, 2)], [(1e-5, "1e-5"), (1e-3, "1e-3"), (0.1, "0.1"), (1, "1")], "迭代步", "σ")
t5 = traj(1e-5, NS5)
th = traj(1e-5, HYB)
ax2.plot(range(6), t5, ORANGE, 2)
ax2.plot(range(11), th, BLUE, 2)
f.dot(ax2.X(5), ax2.Y(t5[-1]), 3.5, ORANGE, ORANGE)
f.dot(ax2.X(10), ax2.Y(0.997), 5, GREEN, GREEN)
N(ax2.X(5) - 4, ax2.Y(t5[-1]) - 8, f"5 步停：∏a = 3.4445⁵ ≈ {3.4445 ** 5:.0f}", ORANGE, 9.5, "end", "bold")
N(ax2.X(10) - 8, ax2.Y(th[-1]) + 16, "8+2 步：∏a ≈ 7.9×10⁴", BLUE, 9.5, "end", "bold")
N(ax2.X(10) - 8, ax2.Y(0.997) - 8, "∏a ≈ 1.94×10⁵", GREEN, 9.5, "end", "bold")
N(TX2 + 10, c + 254, "M4：首步 a = 4.7325，之后约 4.47", GREEN, 10)
N(TX2 + 10, c + 270, "末步 (2, −1.5, 0.5) 锁 f(1)=1、f′(1)=0", GREEN, 10)

# c. 课程算例
RX3 = 840
vsep(RX3 - 20, c + 4, c + 276)
H(RX3, c + 8, "c. 课程算例 128×384 块：update RMS")
N(RX3, c + 26, "70% σ ≥ 1e-2、30% 在 1e-5 附近（材料数）", MUTED, 10)
for k, (nm, v, col) in enumerate([("NS5 5 步", 0.117, ORANGE), ("DSV4 hybrid", 0.186, BLUE), ("M4 表 3", 0.2, GREEN)]):
    bx = RX3 + 20 + k * 92
    hb = v / 0.22 * 140
    f.rect(bx, c + 200 - hb, 52, hb, col, "none", 0, 3, op=0.85)
    f.text(bx + 26, c + 220 - hb, f"{v:g}", 11, "middle", "bold", "#FFFFFF", halo=False)
    N(bx + 26, c + 216, nm, INK, 10, "middle")
f.line(RX3 + 10, c + 200 - 0.2 / 0.22 * 140, RX3 + 290, c + 200 - 0.2 / 0.22 * 140, GREEN, 1, dash=True)
N(RX3 + 290, c + 200 - 0.2 / 0.22 * 140 - 6, "目标 0.2", GREEN, 10, "end")
N(RX3, c + 254, "RMS 0.117 = 学习率被悄悄打 6 折", RED, 10.5, weight="bold")

# d. 按形状缩放
r2 = c + 296
hsep(r2 - 10)
H(60, r2 + 8, "d. 同一组形状、三种缩放的 update RMS（满秩 msign 的 RMS = 1/√max(m,n)，算得）")
shapes = [(256, 256), (1024, 256), (256, 1024), (4096, 1024)]
sc = [("只取 UVᵀ", lambda m, n: 1 / math.sqrt(max(m, n)), GRAY), ("Jordan ×√max(1,m/n)", lambda m, n: math.sqrt(max(1, m / n)) / math.sqrt(max(m, n)), ORANGE),
      ("Moonlight ×0.2√max(m,n)", lambda m, n: 0.2, GREEN)]
ax3 = Ax(100, r2 + 30, 420, 150, (0, 4), (0, 0.24))
ax3.frame([], [(0, "0"), (0.1, "0.1"), (0.2, "0.2")], "", "update RMS")
for i, (m, n) in enumerate(shapes):
    for j, (nm, fn, col) in enumerate(sc):
        v = fn(m, n)
        bx = ax3.X(i) + 14 + j * 26
        f.rect(bx, ax3.Y(v), 22, ax3.Y(0) - ax3.Y(v), col, "none", 0, 2, op=0.85)
        N(bx + 11, ax3.Y(v) - 4, f"{v:.3f}".rstrip("0") if v < 0.2 else "0.2", col, 8.5 if v < 0.2 else 9, "middle", "bold")
    N(ax3.X(i + 0.5), ax3.Y(0) + 14, f"{m}×{n}", INK, 10, "middle")
f.line(ax3.x, ax3.Y(0.2), ax3.x + ax3.w, ax3.Y(0.2), GREEN, 1, dash=True)
for j, (nm, fn, col) in enumerate(sc):
    f.rect(100 + j * 150, r2 + 204, 12, 10, col, "none", 0, 2)
    N(116 + j * 150, r2 + 213, nm, col, 10, weight="bold")
N(100, r2 + 234, "AdamW 实测 update RMS ≈ 0.2：对齐后学习率与 wd 直接复用 AdamW 设置", GREEN, 10.5, weight="bold")

# e. fc1 拆块
FX = 620
vsep(FX - 30, r2 - 4, r2 + 300)
H(FX, r2 + 8, "e. fc1 = [gate; up] 1376×256：整块正交化 vs 按语义块（算得）")
rng = np.random.default_rng(1)


def block(m, n, scale, decay):
    U_, _ = np.linalg.qr(rng.normal(size=(m, n)))
    V_, _ = np.linalg.qr(rng.normal(size=(n, n)))
    return (U_ * (scale * np.exp(-np.arange(n) * decay))) @ V_.T


def msign(X):
    u_, _, v_ = np.linalg.svd(X, full_matrices=False)
    return u_ @ v_


gate, up = block(688, 256, 1.0, 0.02), block(688, 256, 0.15, 0.02)
whole = msign(np.vstack([gate, up])) * 0.2 * math.sqrt(1376)
rms = lambda X: float(np.sqrt(np.mean(X ** 2)))  # noqa: E731
rw = [rms(whole[:688]), rms(whole[688:])]
rs = [rms(msign(gate) * 0.2 * math.sqrt(688)), rms(msign(up) * 0.2 * math.sqrt(688))]
cv = lambda a: np.std(a) / np.mean(a)  # noqa: E731
for k, (nm, vals, col) in enumerate([("整块 msign × 0.2√1376", rw, RED), ("拆块各自 × 0.2√688 = 5.25", rs, GREEN)]):
    yy = r2 + 32 + k * 86
    H(FX, yy + 12, nm, col, 11)
    for j, (bn, v) in enumerate(zip(["gate", "up"], vals)):
        f.rect(FX + 40, yy + 22 + j * 24, v / 0.32 * 260, 18, col, "none", 0, 3, op=0.85 if j == 0 else 0.5)
        N(FX + 34, yy + 35 + j * 24, bn, INK, 10, "end")
        N(FX + 46 + v / 0.32 * 260, yy + 35 + j * 24, f"RMS {v:.3f}", col, 10, weight="bold")
    N(FX + 340, yy + 46, f"块间变异系数 {cv(vals):.2f}", col, 10.5, weight="bold")
N(FX, r2 + 212, "示意：gate 梯度比 up 大 6.7 倍；整块时 256 个方向几乎全给了 gate", MUTED, 10)
N(FX, r2 + 228, "QKV 按 head、MTP 融合投影按列、MSA2 index-query 按 head 同理", MUTED, 10)
N(FX, r2 + 244, "Gram 按小维建 256²；反了 1376² 慢约 28 倍", MUTED, 10)
N(60, r2 + 262, "谁走 Muon（M4）：", INK, 11, weight="bold")
f.chain(170, r2 + 250, ["隐藏层 2D 矩阵 → Muon"], GREEN, 12, 10.5)
f.chain(60, r2 + 276, ["Embedding · LM head · 1D · ViT → AdamW"], GRAY, 12, 10.5)
N(60, r2 + 318, "Embedding 查表只动几行；LM head 对尺度敏感", MUTED, 10)
N(330, r2 + 318, "ViT 已用 AdamW 预训练，中途换 Muon 表示漂移；大规模必须加 wd", MUTED, 10)
y = y0 + H4 + 20

# ================= ⑤ Muon 配套 =================
H5 = 380
y0 = y
c = f.section(y, H5, "⑤ Muon 的配套：logit 要封顶、整矩阵要先 gather、后训练把动量从 0.95 降到 0.80",
              "PT.2.10 · PT.2.11 · PT.2.12")
H(60, c + 8, "a. 同一次训练的 max attention logit（形状示意）")
ax = Ax(90, c + 30, 330, 170, (0, 60), (0, 160))
ax.frame([(0, "0"), (30, "步数 →"), (60, "")], [(0, "0"), (50, "50"), (100, "100"), (150, "150")], "", "max logit")
st_ = np.arange(61)
raw = 20 + 0.035 * st_ ** 2
ax.plot(st_, np.minimum(raw, 160), RED, 1.8)
clip = []
cur = 20.0
for s_ in st_:
    cur = cur + 0.07 * s_ + 0.6
    if cur > 100:
        cur = 100 * 0.93
    clip.append(cur)
ax.plot(st_, clip, ORANGE, 1.8)
ax.plot(st_, 20 + 28 * (1 - np.exp(-st_ / 12)), GREEN, 2)
f.line(ax.x, ax.Y(100), ax.x + ax.w, ax.Y(100), RED, 1, dash=True)
N(ax.X(1), ax.Y(100) + 14, "τ = 100", RED, 10, weight="bold")
N(ax.X(30), ax.Y(140), "无约束：破百 → softmax 饱和", RED, 10, weight="bold")
N(ax.X(30), ax.Y(112), "QK-Clip（K2）：到 τ 就缩回", ORANGE, 10, "end", "bold")
N(ax.X(44), ax.Y(30), "QK-Norm（M4）", GREEN, 10, "middle", "bold")
N(60, c + 236, "QK-Clip：超阈值的 head 把 W_{q}、W_{k} 各乘 √(τ/S_{max})", ORANGE, 10.5, weight="bold")
N(60, c + 254, "→ K2 15.5T token 零 loss spike；MLA 压缩 K/V 加不了 Norm 时用它", ORANGE, 10)
N(60, c + 272, "QK-Norm：per-head 结构性封顶，无需每步监控改权重", GREEN, 10.5, weight="bold")

DX = 480
vsep(DX - 20, c + 4, c + 310)
H(DX, c + 8, "b. ZeRO-1 下的 Muon：先 gather 再正交化")
for k in range(4):
    f.rect(DX + 10, c + 28 + k * 24, 46, 20, *(KIND["ffn"] if k == 1 else KIND["gray"]), 1, 2)
    N(DX + 33, c + 42 + k * 24, f"rank{k}", BLUE if k == 1 else MUTED, 9.5, "middle", "bold" if k == 1 else "normal")
f.arrow(DX + 60, c + 74, DX + 104, c + 74, INK, 1.2, "gather", 10)
f.rect(DX + 108, c + 28, 44, 92, *KIND["ffn"], 1.4, 2)
N(DX + 130, c + 136, "整矩阵", BLUE, 10, "middle")
f.arrow(DX + 156, c + 74, DX + 196, c + 74, INK, 1.2, "NS", 10)
f.rect(DX + 200, c + 52, 44, 20, *KIND["ffn"], 1.4, 2)
N(DX + 222, c + 90, "只留本片", BLUE, 10, "middle", "bold")
N(DX, c + 166, "NS 每步 3 次矩阵乘，10 步 = 30 次", INK, 10.5)
f.verdict(DX, c + 190, True, "Moonlight 16B-A3B × 5.7T：≈ 2× AdamW", 10.5)
N(DX, c + 212, "Dion：低秩正交化，少传整矩阵", MUTED, 10)
f.verdict(DX, c + 238, False, "AdamW 预训练 → Muon 微调：失配削弱收益", 10.5)
N(DX, c + 258, "EPT 05 课：Qwen2.5-0.5B rsLoRA 四路真训对比", MUTED, 10)

MX = 820
vsep(MX - 20, c + 4, c + 310)
H(MX, c + 8, "c. 动量 β 决定相邻更新相关多久：β^{k}（算得）")
ax = Ax(MX + 20, c + 30, 290, 150, (0, 40), (0, 1))
ax.frame([(0, "0"), (10, "10"), (20, "20"), (40, "40 步")], [(0, "0"), (0.5, "0.5"), (1, "1")], "", "相关系数")
kk = np.arange(41)
for b, col in [(0.5, GRAY), (0.8, GREEN), (0.95, RED)]:
    ax.plot(kk, b ** kk, col, 2)
    f.dot(ax.X(1 / (1 - b)), ax.Y(b ** (1 / (1 - b))), 3, col, col)
    N(ax.X(22), ax.Y({0.5: 0.95, 0.8: 0.83, 0.95: 0.71}[b]), f"β = {b}：相关约 {1 / (1 - b):.0f} 步", col, 10, weight="bold")
N(MX, c + 216, "β = 0.95：弱偏差被长时间同向累积、被 NS 放大成漂移", RED, 10)
N(MX, c + 234, "β 0.95 → 0.80：100 步噪声位移比", INK, 10.5, weight="bold")
N(MX, c + 252, "预测 0.466×，64 个 router 层实测 0.464×", GREEN, 10.5, weight="bold")
N(MX, c + 270, "log-prob gap 稳态 −0.060 → −0.048；β = 0.5 无额外收益", GREEN, 10)
y = y0 + H5 + 20

# ================= ⑥ 调度与 batch =================
H6 = 780
y0 = y
c = f.section(y, H6, "⑥ 调度：Cosine 要预定总步数；WSD 稳定期偏高、短衰减追平且可分叉；batch 过噪声尺度就白花样本", "PT.3.1–PT.3.6")
T, Tw = 1000, 50


def cosf(t):
    return t / Tw if t < Tw else 0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * (t - Tw) / (T - Tw)))


def wsdf(Td, end=T, shape="sqrt"):
    def g(t):
        if t < Tw:
            return t / Tw
        if t < end - Td:
            return 1.0
        r = (t - (end - Td)) / Td
        return max(0.0, 1 - math.sqrt(r)) if shape == "sqrt" else max(0.0, 1 - r)
    return g


def constf(t):
    return t / Tw if t < Tw else 1.0


hh = np.logspace(-2.7, 0, 40)
SIG, ETA = 0.2, 0.5


def sim(lrf, steps, ema=0.0, state=None):
    e = np.ones_like(hh) if state is None else state[0].copy()
    xa = e.copy() if state is None else state[1].copy()
    aa = e.copy() if state is None else state[2].copy()
    L, La, S_ = [], [], []
    for t in range(*steps):
        lr = ETA * lrf(t)
        a = 1 - lr * hh
        e_new = a * a * e + lr * lr * SIG ** 2 * hh
        if ema:
            xa_p = a * xa
            aa = (1 - ema) ** 2 * aa + 2 * ema * (1 - ema) * xa_p + ema ** 2 * e_new
            xa = (1 - ema) * xa_p + ema * e_new
        e = e_new
        L.append(float(np.mean(hh * e / 2)))
        La.append(float(np.mean(hh * aa / 2)))
        S_.append((e.copy(), xa.copy(), aa.copy()))
    return np.array(L), np.array(La), S_


Lc, _, _ = sim(cosf, (0, T))
Lw, _, Sw = sim(wsdf(200), (0, T))
Ll, _, _ = sim(wsdf(100, shape="lin"), (0, T))
Lk, Lema, _ = sim(constf, (0, T), ema=0.01)
FK = 600
Lf, _, _ = sim(wsdf(100, end=FK + 100), (FK, FK + 100), state=Sw[FK - 1])
H(60, c + 8, "a. 同一预算 1,000 步的学习率")
ax = Ax(100, c + 30, 420, 150, (0, T), (0, 1.05))
ax.frame([(0, "0"), (500, "500"), (1000, "1000 步")], [(0, "0"), (1, "峰值")], "", "lr")
tt_ = np.arange(T)
ax.plot(tt_, [cosf(t) for t in tt_], BLUE, 2)
ax.plot(tt_, [wsdf(200)(t) for t in tt_], ORANGE, 2)
ax.plot(tt_, [wsdf(100, shape="lin")(t) for t in tt_], DARK, 1.4, dash=True)
ax.plot(range(FK, FK + 100), [wsdf(100, end=FK + 100)(t) for t in range(FK, FK + 100)], GREEN, 1.8, dash=True)
N(ax.X(300), ax.Y(0.68), "Cosine → 10%", BLUE, 10, "middle", "bold")
N(ax.X(620), ax.y - 6, "WSD 稳定期（Schedule-Free 不衰减）", ORANGE, 10, "middle", "bold")
N(ax.X(FK) - 6, ax.Y(0.12), "600 步分叉短退火 →", GREEN, 10, "end", "bold")
N(ax.X(812), ax.Y(0.5), "1−√ 20%", ORANGE, 10, "end", "bold")
N(ax.X(1000) + 4, ax.Y(0.2), "线性 10%", DARK, 10, "start")
N(100, c + 212, "warmup：Adam 早期 v̂ 不准时先小步（下 d）", MUTED, 10)

LX = 640
vsep(LX - 40, c + 4, c + 226)
H(LX, c + 8, "b. 同一噪声二次型上的期望 loss（40 维曲率 1e-2.7…1，算得）")
ax = Ax(LX + 30, c + 30, 330, 150, (0, T), (6e-5, 4e-3), ylog=True)
ax.frame([(0, "0"), (500, "500"), (1000, "1000")], [(1e-4, "1e-4"), (1e-3, "1e-3")], "", "loss（对数）")
for L_, col, dash in [(Lc, BLUE, False), (Lw, ORANGE, False), (Ll, DARK, True), (Lk, GRAY, False), (Lema, PURPLE, True)]:
    ax.plot(tt_[20:], L_[20:], col, 1.8, dash)
ax.plot(range(FK, FK + 100), Lf, GREEN, 1.8, dash=True)
lg = [("Cosine", BLUE, Lc[-1]), ("WSD 1−√ 20%", ORANGE, Lw[-1]), ("WSD 线性 10%", DARK, Ll[-1]), ("恒定 lr", GRAY, Lk[-1]),
      ("恒定 + EMA 平均", PURPLE, Lema[-1]), ("600 步分叉", GREEN, Lf[-1])]
for k, (nm, col, v) in enumerate(lg):
    N(LX + 372, c + 40 + k * 26, nm, col, 10.5, weight="bold")
    N(LX + 372, c + 52 + k * 26, f"终点 {v * 1e4:.2f}e-4", MUTED, 9.5)
N(LX + 30, c + 212, "稳定期 WSD 高于 Cosine；衰减把噪声项压下去就追平", ORANGE, 10.5, weight="bold")

r2 = c + 240
hsep(r2 - 6)
H(60, r2 + 12, "c. 同一 loss 目标：步数 S = S_{min}(1 + B_{n}/B)、样本 E = E_{min}(1 + B/B_{n})（McCandlish）")
ax = Ax(100, r2 + 34, 420, 150, (32, 32768), (1, 40), xlog=True, ylog=True)
ax.frame([(64, "64"), (256, "256"), (1024, "1K"), (4096, "4K"), (16384, "16K")], [(1, "1×"), (10, "10×")], "batch B（对数）", "相对最小值")
Bs = np.logspace(math.log10(32), math.log10(32768), 80)
for Bn, op_ in [(1024, False), (4096, True)]:
    ax.plot(Bs, 1 + Bn / Bs, BLUE, 2 if not op_ else 1.2, op_)
    ax.plot(Bs, 1 + Bs / Bn, ORANGE, 2 if not op_ else 1.2, op_)
    f.dot(ax.X(Bn), ax.Y(2), 4, PURPLE, PURPLE)
N(ax.X(1024), ax.Y(28), "● B = B_{n}：步数、样本各多 1 倍", PURPLE, 10, "middle", "bold")
N(ax.X(36), ax.Y(6), "步数 S", BLUE, 10.5, weight="bold")
N(ax.X(6000), ax.Y(20), "样本 E", ORANGE, 10.5, "end", "bold")
N(ax.x, ax.y + ax.h + 27, "实线 B_{n} = 1K，虚线 = 后期 B_{n} = 4K", MUTED, 9.5)
N(100, r2 + 230, "B_{n} ≈ tr(Σ)/|G|² 随 loss 下降变大 → batch ramp-up；critical batch 主要随数据量涨", MUTED, 10)

WX = 640
vsep(WX - 40, r2 + 2, r2 + 240)
H(WX, r2 + 12, "d. 前几步 v̂ 只靠几个梯度估：1/√v̂ 的相对波动（模拟 4,000 次）")
rng = np.random.default_rng(2)
gs = rng.normal(size=(4000, 300))
ax = Ax(WX + 30, r2 + 34, 330, 150, (1, 300), (0.03, 8), xlog=True, ylog=True)
ax.frame([(1, "1"), (10, "10"), (100, "100"), (300, "300 步")], [(0.1, "0.1"), (1, "1")], "", "std / mean（对数）")
for b2, col in [(0.95, ORANGE), (0.999, RED)]:
    v = np.zeros(4000)
    out = []
    for t in range(1, 301):
        v = b2 * v + (1 - b2) * gs[:, t - 1] ** 2
        q = 1 / np.sqrt(v / (1 - b2 ** t))
        q = q[np.isfinite(q)]
        out.append(float(np.std(np.minimum(q, 1e3)) / np.mean(np.minimum(q, 1e3))))
    ax.plot(range(1, 301), out, col, 2)
    N(ax.X(300) - 4, ax.Y(out[-1]) - 8, f"β₂={b2}：{out[-1]:.2f}", col, 10, "end", "bold")
    if b2 < 0.99:
        w1, w10 = out[0], out[9]
f.rect(ax.X(1), ax.y, ax.X(30) - ax.X(1), ax.h, GREEN, "none", 0, 0, op=0.10)
N(ax.X(5.5), ax.y + ax.h - 8, "warmup 区", GREEN, 10, "middle", "bold")
f.dot(ax.X(1), ax.Y(w1), 3.5, RED, RED)
N(ax.X(1) + 8, ax.Y(w1) + 4, f"第 1 步 {w1:.1f}", RED, 10, weight="bold")
N(ax.X(10) + 6, ax.Y(w10) - 6, f"第 10 步 {w10:.2f}", RED, 10, weight="bold")
N(WX + 372, r2 + 60, "前几步步长", RED, 10.5, weight="bold")
N(WX + 372, r2 + 76, "忽大忽小", RED, 10.5, weight="bold")
N(WX + 372, r2 + 100, "→ 先小 lr 盖住", GREEN, 10)
N(WX + 372, r2 + 116, "RAdam 改用", MUTED, 10)
N(WX + 372, r2 + 132, "方差修正", MUTED, 10)
N(WX + 30, r2 + 230, "Post-LN 对 warmup 极敏感，Pre-LN 可缩短甚至去掉", MUTED, 10)

ry = r2 + 254
hsep(ry - 6)
H(60, ry + 12, "e. 每一步改了前者的哪个弱点")
imp_rows(60, ry + 22, [
    ("Warmup 2017", "开训就用峰值 lr 发散 → 线性升温（GPT-3 375M token、Llama 2 2,000 步）", "大 batch 稳定训练", GREEN),
    ("Cosine 周期 2022", "周期随手设 → 与训练长度对齐（长 25% 以上明显变差）", "修正 compute-optimal", BLUE),
    ("WSD 2024", "Cosine 定死总步数 → 稳定期随时分叉，衰减 10–20%（MiniCPM / 1−sqrt）", "同预算追平余弦", ORANGE),
    ("退火 soup / 稳定期接 RL", "单次退火压太死、RL 学不动 → OLMo 2 多次退火平均；从稳定期取 ckpt", "最终模型再提升", PURPLE),
    ("Schedule-Free 2024", "必须预定衰减 → 插值 + 迭代平均（SWA / LAWA / EMA）", "AlgoPerf 2024 自调参冠军", PURPLE),
    ("大 batch 规则", "线性放大 lr → Adam 用平方根缩放；梯度累积 8 步 loss 要 ÷ 8", "不偷偷放大 lr 8 倍", RED),
], w_name=160, gap=23)
N(60, ry + 178, "M4：WSD 峰值 2×10⁻⁵、wd 0.1（nano 模型不能照搬）；minimind 5e-4（5e-3 发散，5e-5 极慢）", DARK, 10.5, weight="bold")
N(60, ry + 198, "比较 WSD 类调度只看衰减后的终点 loss（单种子误差带 0.02）", RED, 10.5, weight="bold")
y = y0 + H6 + 20

y = lineage_panel(f, y, "PT1", "⑦")
finish(f, y, "PT1", "账本：ln 6400 = 8.76 · −ln p：0.5 → 0.69，0.01 → 4.61 · MLM 遮 15% · LLaDA 8B 训 2.3T · "
       "NS5 ∏a ≈ 485，1e-5 → 0.005 · DSV4 → 0.69 · M4 10 步表 → 0.997 · 课程 RMS 0.117 / 0.186 / 0.2 · 0.2√688 = 5.25 · "
       "K2 τ = 100，15.5T 零 spike · β 0.95 → 0.80：位移比 0.466× / 0.464× · M4 WSD 峰值 2e-5、wd 0.1 · 横评 1.2B 约 1.1 倍 · "
       "例句、相似度矩阵、logit 曲线、gate 与 up 梯度比为示意；轨迹、谱、尖峰、调度 loss、v̂ 波动为算得或模拟")

"""A8 低精度：FP4/FP8 QAT 到 FP4 RL（第 08、18、26 课配图）。
数字来源：§2.4.2、§6.2.2、Forge V2 博客、课 08/18/26 的小算例；玩具块的量化误差由本脚本现算。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

FP4, FP8, BF = "purple", "ffn", "gray"
G = np.array([0, 0.5, 1, 1.5, 2, 3, 4, 6])


def e2m1(u):
    a = np.minimum(np.abs(u), 6)
    return np.sign(u) * G[np.abs(a[:, None] - G[None, :]).argmin(1)]


def e4m3(v):
    e = max(math.floor(math.log2(abs(v))), -6)
    st = 2 ** (e - 3)
    return round(v / st) * st


def qblock(x, n):
    return np.concatenate([e2m1(x[i:i + n] / (s := e4m3(np.abs(x[i:i + n]).max() / 6))) * s for i in range(0, len(x), n)])


def hadamard(n, rng):
    H = np.array([[1.0]])
    while H.shape[0] < n:
        H = np.block([[H, H], [H, -H]])
    return H / math.sqrt(n) @ np.diag(rng.choice([-1, 1], n))


rng = np.random.default_rng(3)
X = np.round(rng.normal(0, 0.06, 32), 3)
X[5] = 1.80
s_pt = e4m3(np.abs(X).max() / 6)
Q_PT = e2m1(X / s_pt) * s_pt
s_mx = 2.0 ** (math.floor(math.log2(np.abs(X).max())) - 2)
Q_MX = e2m1(X / s_mx) * s_mx
Q_B16 = qblock(X, 16)
R = hadamard(32, rng)
Q_HD = R.T @ qblock(R @ X, 16)
s_b2 = e4m3(np.abs(X[16:]).max() / 6)


def mse(q):
    return float(((q - X) ** 2).mean())


def zeros(q):
    return int(((q == 0) & (X != 0)).sum())


EXP_P = 3 * 7168 * 5120
f = Fig(1200, 3200, "M4 的低精度：哪些算子用 FP4、哪些用 FP8，RL 为什么在 FP4 下起步慢",
        "例子：一层 MoE（hidden 7,168，384 个专家选 4）里的一行权重；RL 里一个权重 0.9、块缩放 0.25")


def chip(x, y, w, h, kind, name, sub="", size=12):
    f.box(x, y, w, h, kind, 6)
    f.text(x + w / 2, y + h / 2 + (0 if sub else 4), name, size, "middle", "bold")
    if sub:
        f.text(x + w / 2, y + h / 2 + 16, sub, 10, "middle", color=MUTED)


# ---------------- ① 怎么做：一层里谁是 FP4、谁是 FP8 ----------------
y = f.section(96, 500, "① 怎么做：每次前向把 FP32 主权重量化后再乘；专家走 FP4，注意力投影与共享专家走 FP8", "QAT-02 · QAT-03 · QAT-06 · QAT-07")
yc = y + 100
f.rect(56, yc - 70, 16, 140, *KIND["emb"], 1.4)
f.text(64, yc - 78, "x", 13, "middle", "bold")
f.text(64, yc + 86, "[7,168]", 9.5, "middle", color=MUTED)
f.arrow(72, yc - 20, 100, yc - 20)
chip(100, yc - 55, 90, 70, FP8, "W_{q}, W_{kv}", "FP8 投影")
f.arrow(190, yc - 20, 212, yc - 20)
for k, nm in enumerate("qkv"):
    f.rect(214 + k * 14, yc - 50, 10, 60, *KIND[FP8], 1.2)
    f.text(219 + k * 14, yc - 56, nm, 10.5, "middle", "bold")
f.text(235, yc + 26, "E4M3，无块缩放", 10, "middle", "bold", BLUE)
f.arrow(258, yc - 20, 282, yc - 20)
chip(284, yc - 55, 108, 70, BF, "MSA2 注意力", "只读选中 2,048 token")
f.path(f"M72 {yc + 50} H 92 V {yc + 82} H 100", "#4B5563", 1.4)
chip(100, yc + 58, 90, 48, FP4, "q^{I}, k^{I}", "FP4 块缩放")
f.arrow(190, yc + 82, 230, yc + 82, PURPLE, 1.4)
f.text(210, yc + 76, "反量化", 10, "middle", "bold", PURPLE)
f.text(100, yc + 126, "训练时选块就带着 FP4 误差，不等部署才换", 10.5, "start", "bold", PURPLE)
f.text(350, yc + 70, "qkv 不缩放也够：QK-Norm 后 |u| ≈ 1", 10, "start", color=BLUE)
f.text(350, yc + 86, "E4M3 在 [2^{-6}, 448] 内相对误差 ≤ 6.25%", 10, "start", color=BLUE)
chip(232, yc + 58, 96, 48, BF, "BF16 打分", "→ TopK 选块")
f.arrow(328, yc + 70, 338, yc + 17, "#4B5563", 1.4)
f.arrow(392, yc - 20, 414, yc - 20)
chip(416, yc - 55, 56, 70, FP8, "W_{o}", "FP8")
f.plus(502, yc - 20)
f.arrow(472, yc - 20, 490, yc - 20)
f.path(f"M64 {yc - 70} V {yc - 92} H 502 V {yc - 32}", "#9AA3B2", 1.2)
f.text(290, yc - 98, "残差", 10, "middle", color=MUTED)
f.arrow(514, yc - 20, 528, yc - 20)
f.rect(530, yc - 70, 16, 140, *KIND["emb"], 1.4)
f.text(538, yc - 78, "h", 13, "middle", "bold")
f.arrow(546, yc - 20, 566, yc - 20)
chip(568, yc - 42, 48, 44, BF, "路由")
GX, GY = 652, yc - 96
for k in range(384):
    r_, c_ = divmod(k, 24)
    hot = k in (37, 150, 233, 318)
    f.rect(GX + c_ * 7, GY + r_ * 7, 6, 6, PURPLE if hot else KIND[FP4][0], PURPLE, 0.4)
f.text(GX + 84, GY - 8, "384 个 routed expert，本 token 选 4 个", 10.5, "middle", "bold", PURPLE)
f.text(GX + 84, GY + 128, "FP4 · 一维块缩放 · 不做 Hadamard", 10.5, "middle", "bold", PURPLE)
f.arrow(616, yc - 24, 648, yc - 40, PURPLE, 1.3)
chip(652, yc + 46, 168, 34, FP8, "共享专家 · FP8", size=11.5)
f.path(f"M538 {yc + 70} V {yc + 63} H 648", "#4B5563", 1.4)
f.arrow(640, yc + 63, 650, yc + 63, "#4B5563", 1.4)
f.plus(862, yc - 20)
f.arrow(822, yc - 40, 850, yc - 26)
f.arrow(822, yc + 63, 852, yc - 10)
f.arrow(874, yc - 20, 894, yc - 20)
f.rect(896, yc - 70, 16, 140, *KIND["emb"], 1.4)
f.text(904, yc - 78, "y", 13, "middle", "bold")
LX = 950
for k, (kind, nm, sub) in enumerate([(FP4, "FP4 E2M1 + 块 scale", "专家、indexer q/k"), (FP8, "FP8", "投影、共享专家、注意力 qkv"),
                                     (BF, "BF16", "打分、注意力本体、路由")]):
    f.box(LX, yc - 78 + k * 50, 22, 22, kind, 4)
    f.text(LX + 32, yc - 62 + k * 50, nm, 11.5, "start", "bold")
    f.text(LX + 32, yc - 46 + k * 50, sub, 10, "start", color=MUTED)
f.text(LX, yc + 92, f"一个专家 {EXP_P / 1e6:.0f}M 参数（估算）：", 10.5, "start", "bold")
f.text(LX, yc + 110, f"FP8 {EXP_P / 1e6:.0f} MB → FP4 {EXP_P * (0.5 + 1 / 16) / 1e6:.0f} MB", 11, "start", "bold", PURPLE)

y2 = y + 262
f.line(50, y2 - 16, 1150, y2 - 16, "#D5DAE1", 1, dash=True)
f.text(50, y2 + 4, "谁动谁不动：可训练的只有 FP32 主权重；FP4 码每步现算、只读", 12.5, "start", "bold")
cy = y2 + 64
chip(60, cy - 26, 130, 52, "idx", "FP32 主权重", "可训练（绿）")
f.arrow(190, cy, 232, cy, PURPLE, 1.4, "每 16 个")
chip(234, cy - 26, 120, 52, FP4, "scale = max/6", "E4M3 存")
f.arrow(354, cy, 384, cy, PURPLE, 1.4)
for k in range(16):
    f.rect(388 + k * 9, cy - 10, 8, 20, KIND[FP4][0], PURPLE, 0.6)
f.text(460, cy - 18, "16 个 4 bit 码", 10.5, "middle", "bold", PURPLE)
f.arrow(534, cy, 566, cy)
chip(568, cy - 26, 120, 52, FP4, "FP4 GEMM", "前向")
f.path(f"M628 {cy + 26} V {cy + 58} H 125 V {cy + 30}", GREEN, 1.6)
f.out[-1] = f.out[-1].replace("/>", ' stroke-dasharray="6 4"/>')
f.arrow(125, cy + 40, 125, cy + 28, GREEN, 1.6)
f.text(376, cy + 52, "反向：BF16 GEMM 的梯度只更新 FP32 主权重（码不求梯度）", 11, "middle", "bold", GREEN)

CX = 740
f.line(CX - 18, y2 - 6, CX - 18, y2 + 150, "#D5DAE1", 1, dash=True)
f.text(CX, y2 + 4, "同一层、同一个 token，前人怎么分精度", 12.5, "start", "bold")
cols = ["投影", "qkv", "indexer", "专家", "共享"]
rows = [("BF16 训练", [BF] * 5, ""), ("DeepSeek-V3 2024", [FP8, BF, None, FP8, FP8], "细粒度块缩放"), ("M4", [FP8, FP8, FP4, FP4, FP8], "专家降到 FP4")]
for j, c in enumerate(cols):
    f.text(CX + 150 + j * 46, y2 + 30, c, 10, "middle", color=MUTED)
for i, (nm, ks, note) in enumerate(rows):
    yy = y2 + 40 + i * 36
    f.text(CX, yy + 18, nm, 11.5, "start", "bold", PURPLE if nm == "M4" else "#1F2937")
    for j, k in enumerate(ks):
        if k is None:
            f.box(CX + 130 + j * 46, yy + 2, 40, 24, "gray", 4, dash=True, sw=1)
            f.text(CX + 150 + j * 46, yy + 19, "无", 10, "middle", color=MUTED)
        else:
            f.box(CX + 130 + j * 46, yy + 2, 40, 24, k, 4)
f.text(CX, y2 + 160, "DeepSeek-V3：线性层细粒度块缩放 FP8，注意力本体 BF16，无 indexer", 9.5, "start", color=MUTED)

# ---------------- ② 块缩放 ----------------
y = f.section(616, 620, "② 一维块缩放：每 16 个数配一把自己的尺子，离群值只拖累它那一块", "QAT-02 · 对照 MXFP4 / NVFP4 / QuaRot")
f.text(48, y + 4, "E2M1 只有 8 个非负刻度（× scale）：", 12, "start", "bold")
NX, NW = 300, 600
f.line(NX, y + 2, NX + NW, y + 2, "#8A94A6")
for g in G:
    xt = NX + NW * g / 6
    f.line(xt, y - 5, xt, y + 9, PURPLE, 1.4)
    f.text(xt, y + 22, f"{g:g}", 10, "middle", "bold", PURPLE)
f.text(NX + NW + 14, y + 6, "4 和 6 之间空一大段：离群值决定 scale", 11, "start", color=MUTED)

SX, EW, SC, CL = 250, 21, 170, 0.25
rows = [("原始一行（32 个数）", X, None, "", ""),
        ("整行一把尺", Q_PT, RED, f"scale {s_pt:g}", "per-tensor"),
        ("MXFP4：32 个一把", Q_MX, RED, f"scale {s_mx:g}（2 的幂）", "OCP MX 2023"),
        ("QuaRot：先旋转再量化", Q_HD, ORANGE, "离群值摊到 32 个", "Ashkboos 2024"),
        ("M4：16 个一把", Q_B16, GREEN, f"后一块 scale {s_b2:.4f}", "一维块缩放")]
RY0 = y + 64
for i, (nm, q, col, note, src) in enumerate(rows):
    yb = RY0 + i * 92 + 46
    f.text(48, yb - 6, nm, 12.5, "start", "bold", col or "#1F2937")
    f.text(48, yb + 12, src, 10, "start", color=MUTED)
    f.line(SX - 6, yb, SX + 32 * EW, yb, "#C3C9D3", 0.8)
    f.line(SX + 16 * EW - 1, yb - 44, SX + 16 * EW - 1, yb + 44, "#C3C9D3", 1, dash=True)
    for k in range(32):
        xk = SX + k * EW + 3
        h0 = max(min(X[k], CL), -CL) * SC
        f.rect(xk, yb - max(h0, 0), EW - 6, abs(h0), "#FFFFFF", "#8A94A6", 0.8)
        if q is not None and col:
            h1 = max(min(q[k], CL), -CL) * SC
            if q[k] == 0 and X[k] != 0:
                f.text(xk + (EW - 6) / 2, yb + 4, "×", 11, "middle", "bold", RED, halo=False)
            else:
                f.rect(xk + 3, yb - max(h1, 0), EW - 12, abs(h1), col, "none", 0, 0, 0.85)
    f.text(SX + 6 * EW + 2, yb - 32, "1.80↑", 9.5, "start", "bold", MUTED)
    if q is not None and col:
        f.text(SX + 32 * EW + 16, yb - 10, note, 10.5, "start", color=MUTED)
        f.text(SX + 32 * EW + 16, yb + 10, f"MSE {mse(q) * 1e4:.1f}e-4 · 清零 {zeros(q)} 个", 11.5, "start", "bold", col)
f.text(SX + 8 * EW, RY0 - 4, "第 1 块（含离群值 1.80）", 10.5, "middle", color=MUTED)
f.text(SX + 24 * EW, RY0 - 4, "第 2 块（全是小数）", 10.5, "middle", color=MUTED)
f.text(48, RY0 + 478, "空心 = 原值，实心 = 存下的值，红 × = 被舍成 0；柱高截在 ±0.25", 10.5, color=MUTED)
f.text(48, RY0 + 496, "玩具数据由本脚本生成（示意），scale 按 E4M3 舍入", 10.5, color=MUTED)

# ---------------- ③ QAT 时间线 ----------------
y = f.section(1256, 330, "③ QAT 从 1M mid-training 开到 RL：训练前向、rollout、部署是同一套刻度", "QAT-01 · RL-03")
stages = [("预训练 24K", 1.0, BF, "BF16"), ("S1 192K", 0.2 / 3, BF, ""), ("S2 1M", 0.2 / 3, FP4, ""), ("S3 SFT", 0.2 / 3, FP4, ""),
          ("RL（28 个专家）", 0.21, FP4, "FP4 rollout + FP4 训练")]
TX, TWID = 60, 820
tot = sum(s[1] for s in stages)
x = TX
by = y + 40
for nm, v, kind, sub in stages:
    w = TWID * v / tot
    f.box(x, by, w, 40, kind, 3, sw=1.2)
    if w > 100:
        f.text(x + w / 2, by + 18, nm, 12, "middle", "bold")
        f.text(x + w / 2, by + 33, sub, 10, "middle", color=MUTED)
    x += w
xs = TX + TWID * 1.0 / tot
for k, nm in enumerate(["S1 192K", "S2 1M", "S3 SFT"]):
    cx_ = xs + TWID * (0.2 / 3) * (k + 0.5) / tot
    f.line(cx_, by, cx_, by - 10 - 14 * (2 - k), "#8A94A6", 0.8)
    f.text(cx_, by - 14 - 14 * (2 - k), nm, 10, "middle", "bold")
f.text(TX + TWID + 20, by + 26, "→ 部署 FP4/FP8", 12, "start", "bold", PURPLE)
qa = xs + TWID * (0.2 / 3) / tot
f.path(f"M{qa} {by + 50} V {by + 58} H {TX + TWID} V {by + 50}", PURPLE, 1.4)
f.text((qa + TX + TWID) / 2, by + 76, "QAT 覆盖 (0.2×2/3 + 0.21) / 1.41 ≈ 24% 的总算力", 11.5, "middle", "bold", PURPLE)
f.text(TX, by + 76, "宽度 ∝ 算力（mid 三段均分为假设）", 10, "start", color=MUTED)
qy = by + 110
f.text(60, qy, "同一套刻度用三次", 12.5, "start", "bold")
for k, nm in enumerate(["训练前向", "RL rollout", "线上部署"]):
    bx_ = 60 + k * 170
    f.box(bx_, qy + 12, 130, 60, FP4, 6)
    f.text(bx_ + 65, qy + 32, nm, 11.5, "middle", "bold")
    for j in range(8):
        f.line(bx_ + 18 + j * 13, qy + 44, bx_ + 18 + j * 13, qy + 58 - (6 if j % 4 == 0 else 0), PURPLE, 1.2)
    if k < 2:
        f.text(bx_ + 150, qy + 48, "=", 18, "middle", "bold", GREEN)
f.verdict(60, qy + 98, True, "训推 KL = 0：RL 训的就是线上跑的模型", 11.5)
f.text(600, qy, "PTQ 对照：BF16 训完再量化", 12.5, "start", "bold")
f.box(600, qy + 12, 110, 60, BF, 6)
f.text(655, qy + 46, "训练 BF16", 11.5, "middle", "bold")
f.text(730, qy + 48, "≠", 18, "middle", "bold", RED)
f.box(750, qy + 12, 110, 60, FP4, 6)
f.text(805, qy + 46, "部署 FP4", 11.5, "middle", "bold")
f.verdict(600, qy + 98, False, "rollout 与训练算 log π 的不是同一个函数", 11.5)
f.text(905, qy, "QAT 覆盖的算力（课 08 对照组）", 11.5, "start", "bold")
for k, (nm, v) in enumerate([("PTQ", 0), ("只在 RL", 15), ("M4", 24), ("更早", 50), ("从头", 100)]):
    yy = qy + 14 + k * 20
    f.text(965, yy + 12, nm, 10.5, "end", "bold", PURPLE if nm == "M4" else "#1F2937")
    f.rect(972, yy + 2, max(1.5, 1.5 * v), 13, PURPLE if nm == "M4" else "#C9BDF0", "none", 0, 2)
    f.text(978 + 1.5 * v, yy + 12, f"{v}%", 10, "start", "bold", PURPLE if nm == "M4" else MUTED)

# ---------------- ④ 前后向一致 ----------------
y = f.section(1606, 560, "④ 反向用的就是前向乘过的数：线性层用反量化值，注意力回放前向的舍入", "QAT-04 · QAT-05 · QAT-08")
f.text(48, y + 4, "(a) 线性层：x = 1.3、W = 0.27，前向乘的是 Q(x)·Q(W)", 12.5, "start", "bold")
ay = y + 36
f.vec(70, ay, [1.3], kind="emb", cell=34)
f.text(87, ay - 8, "x", 11.5, "middle", "bold")
f.arrow(106, ay + 17, 230, ay + 17, PURPLE, 1.3, "÷0.5 → 2.6 → 码 3")
f.vec(234, ay, [1.5], kind=FP4, cell=34)
f.text(251, ay - 8, "Q(x)", 11.5, "middle", "bold", PURPLE)
f.vec(70, ay + 56, [0.27], kind="emb", cell=34)
f.text(87, ay + 104, "W", 11.5, "middle", "bold")
f.arrow(106, ay + 73, 230, ay + 73, PURPLE, 1.3, "÷0.1 → 2.7 → 码 3")
f.vec(234, ay + 56, [0.30], kind=FP4, cell=34, fmt="{:.2f}")
f.text(251, ay + 104, "Q(W)", 11.5, "middle", "bold", PURPLE)
f.arrow(270, ay + 17, 310, ay + 40)
f.arrow(270, ay + 73, 310, ay + 50)
chip(312, ay + 22, 84, 46, FP4, "FP4 GEMM", "y = 0.45")
f.text(48, ay + 140, "反向（g = 1）：BF16 GEMM 的另一个操作数取什么？", 11.5, "start", "bold")
for k, (nm, dw, dx, ok) in enumerate([("M4：反量化值", 1.5, 0.30, True), ("直通但用原值", 1.3, 0.27, False)]):
    yy = ay + 160 + k * 56
    f.text(60, yy + 22, nm, 11.5, "start", "bold", GREEN if ok else RED)
    f.text(190, yy + 22, "∂L/∂W", 11, "end", color=MUTED)
    f.vec(196, yy + 4, [dw], kind="idx" if ok else "attn", cell=30, fmt="{:.2f}")
    f.text(280, yy + 22, "∂L/∂x", 11, "end", color=MUTED)
    f.vec(286, yy + 4, [dx], kind="idx" if ok else "attn", cell=30, fmt="{:.2f}")
    f.verdict(330, yy + 24, ok, "就是前向函数的导数" if ok else "偏 13% / 10%", 11)
f.text(60, ay + 290, "STE（Bengio 2013 / Jacob 2018）只说“量化器导数当 1”，没规定用哪个值", 10, "start", color=MUTED)

PX = 600
f.line(PX - 20, y - 6, PX - 20, y + 330, "#D5DAE1", 1, dash=True)
f.text(PX, y + 4, "(b) 注意力 dV：分数 S = [2, 0 | 3, 1]，每块 2 个 key", 12.5, "start", "bold")
for k, s in enumerate([2, 0, 3, 1]):
    f.vec(PX + 20 + k * 36 + (14 if k > 1 else 0), ay, [s], kind="attn", cell=32)
f.text(PX + 52, ay + 50, "块 1：m_{1} = 2", 10.5, "middle", "bold", DARK)
f.text(PX + 138, ay + 50, "块 2：m_{2} = 3", 10.5, "middle", "bold", DARK)
f.text(PX + 190, ay + 22, "前向：按当时的运行最大值 m_{j} 算 e^{S−m}，再舍入 FP8", 10.5, "start", color=MUTED)
chain_y = ay + 66
f.chain(PX + 20, chain_y, ["e^{0−2} = 0.1353", "E4M3 → 0.1406", "× e^{2−3} → 0.0517"], ORANGE, 22, 10.5)
NLX, NLW, lo, hi = PX + 40, 480, 0.0490, 0.0525
nly = ay + 160
f.line(NLX, nly, NLX + NLW, nly, "#8A94A6")
for t in np.arange(0.049, 0.0526, 0.001):
    xt = NLX + NLW * (t - lo) / (hi - lo)
    f.line(xt, nly - 5, xt, nly + 5, "#8A94A6")
    f.text(xt, nly + 18, f"{t:.3f}", 9, "middle", color=MUTED)
marks = [(0.0498, RED, "高精度重算 e^{0−3} =", False, -1), (0.0508, RED, "用最终 m_{N} 再舍入 =", False, 1), (0.0517, GREEN, "回放 m_{j} 与舍入 =", True, -1)]
for v, col, lab, ok, side in marks:
    xv = NLX + NLW * (v - lo) / (hi - lo)
    f.dot(xv, nly, 5, col, col)
    f.line(xv, nly - 6, xv, nly - 22 if side < 0 else nly - 50, col, 1)
    f.text(xv, nly - 27 if side < 0 else nly - 55, f"{'✓' if ok else '✗'} {lab} {v:.4f}", 10.5, "middle", "bold", col)
f.text(PX, nly + 46, "前向实际乘到 V 上的是 0.0517：只有回放缩放统计 m_{j}、复现 FP8 舍入，dV 才与前向一致", 10.5, "start", "bold", GREEN)
f.text(PX, nly + 66, "（Attn-QAT 的前后向精度匹配；算例照抄课 08）", 10, "start", color=MUTED)

cy0 = y + 350
f.line(50, cy0 - 10, 1150, cy0 - 10, "#D5DAE1", 1, dash=True)
f.text(48, cy0 + 12, "(c) per-token scale 与 FP4 打包融合：少一次中间张量往返（FC1 输入 7,168 维，每 token）", 12.5, "start", "bold")
BX, BS = 210, 700 / 47044
for k, (nm, parts, tot_) in enumerate([
        ("分两步", [(14336, "#8A94A6", "读 BF16 14,336"), (14336, RED, "写中间 14,336"), (14336, RED, "再读 14,336"), (4036, PURPLE, "写 4,036")], 47044),
        ("融合（M4）", [(14336, "#8A94A6", "读 BF16 14,336"), (4036, PURPLE, "写 4,036")], 18372)]):
    yy = cy0 + 36 + k * 52
    f.text(BX - 12, yy + 21, nm, 12, "end", "bold", GREEN if k else RED)
    x = BX
    for v, col, lab in parts:
        w = v * BS
        f.rect(x, yy, w - 2, 30, col, "none", 0, 3, 0.85)
        f.text(x + w / 2, yy + 20, lab, 10, "middle", "bold", "#fff", halo=False)
        x += w
    f.text(x + 10, yy + 20, f"{tot_:,} B", 12, "start", "bold", GREEN if k else RED)
f.text(BX + 720, cy0 + 112, "× 2.56", 16, "start", "bold", DARK)
f.text(BX, cy0 + 136, "输出 4,036 B = 3,584 码 + 448 块 scale + 4 token scale；融合时全程 FP32 只舍入一次", 10.5, "start", color=MUTED)

# ---------------- ⑤ FP4 RL 主权重 ----------------
y = f.section(2186, 470, "⑤ FP4 RL 冷启动慢：单步更新不到半格，rollout 拿到的码一千多步都不变", "RL-05 · FV2-06")
f.text(48, y + 4, "块缩放 0.25：码 3 = 0.75、码 4 = 1.00，中点 0.875 是翻码线；RL 每步更新 1e-4（课 26 算例）", 12, "start", "bold")
NX, NW, lo, hi = 70, 520, 0.70, 1.05


def px(v):
    return NX + NW * (v - lo) / (hi - lo)


rowsR = [("预量化冷启动", 1.000, RED, "从格点 1.0 出发：0.125 ÷ 1e-4 = 1,250 步才翻"),
         ("高精度 SFT master 初始化", 0.900, ORANGE, "从 0.9 出发：0.025 ÷ 1e-4 = 250 步就翻"),
         ("同步时随机舍入", 0.900, GREEN, "每步都按 60% / 40% 给码 4 / 码 3，期望 = 0.9")]
for i, (nm, start, col, note) in enumerate(rowsR):
    ly = y + 70 + i * 112
    f.text(NX - 20, ly - 30, nm, 12.5, "start", "bold", col)
    f.line(NX, ly, NX + NW, ly, "#8A94A6")
    for g, lab in [(0.75, "码 3 = 0.75"), (1.0, "码 4 = 1.00")]:
        f.line(px(g), ly - 8, px(g), ly + 8, PURPLE, 2)
        f.text(px(g), ly + 22, lab, 10, "middle", "bold", PURPLE)
    f.line(px(0.875), ly - 14, px(0.875), ly + 14, RED, 1.2, dash=True)
    f.text(px(0.875), ly + 22, "0.875", 9.5, "middle", color=RED)
    f.dot(px(start), ly, 5, "#fff", col, 2)
    if i < 2:
        f.arrow(px(start) - 6, ly - 10, px(0.876), ly - 10, col, 1.4)
        f.text((px(start) + px(0.875)) / 2, ly - 16, f"每步左移 1e-4", 9.5, "middle", color=col)
        f.dot(px(1.0), ly, 4, col, col)
        f.text(px(1.0) + 10, ly - 10, "rollout 码 4", 9.5, "start", "bold", col)
    else:
        f.curve(px(0.9), ly - 6, px(1.0), ly - 6, -16, GREEN, 1.2, "60%")
        f.curve(px(0.9), ly - 6, px(0.75), ly - 6, 16, GREEN, 1.2, "40%")
    f.text(NX, ly + 44, note, 10.5, "start", color=col)

PX0, PY0, PW, PH = 700, y + 40, 420, 270
f.text(PX0, PY0 - 10, "rollout 看到的这个权重 vs RL 步", 12, "start", "bold")
f.line(PX0, PY0 + PH, PX0 + PW, PY0 + PH, "#8A94A6")
f.line(PX0, PY0, PX0, PY0 + PH, "#8A94A6")


def P(t, v):
    return PX0 + PW * t / 1500, PY0 + PH - PH * (v - 0.7) / 0.35


for t in (0, 250, 500, 1000, 1250, 1500):
    xx, _ = P(t, 0.7)
    f.line(xx, PY0 + PH, xx, PY0 + PH + 5, "#8A94A6")
    f.text(xx, PY0 + PH + 18, str(t), 9.5, "middle", color=MUTED)
for v in (0.75, 0.875, 1.0):
    _, yy = P(0, v)
    f.line(PX0, yy, PX0 + PW, yy, "#E3E6EB", 1)
    f.text(PX0 - 6, yy + 4, f"{v:.3g}" if v != 1.0 else "1.00", 9.5, "end", color=MUTED)
for steps, col in [(1250, RED), (250, ORANGE)]:
    a, b = P(0, 1.0), P(steps, 1.0)
    c, d = P(steps, 0.75), P(1500, 0.75)
    f.path(f"M{a[0]} {a[1]} H {b[0]} V {c[1]} H {d[0]}", col, 2.2)
a, b = P(0, 0.9), P(1250, 0.775)
f.path(f"M{a[0]} {a[1]} L {b[0]} {b[1]}", GREEN, 2.2)
f.text(P(1250, 1.0)[0] - 4, P(1250, 1.0)[1] - 8, "冷启动：1,250 步一动不动", 10.5, "end", "bold", RED)
f.text(P(250, 0.75)[0] + 8, P(250, 0.75)[1] - 8, "SFT master：250 步翻码", 10.5, "start", "bold", DARK)
f.text(P(560, 0.80)[0], P(560, 0.80)[1], "随机舍入：期望值每步都动", 10.5, "start", "bold", GREEN)
f.text(PX0 + PW / 2, PY0 + PH + 36, "RL 步（每步 1e-4，示意）", 10, "middle", color=MUTED)
f.text(48, y + 380, "博客：单步更新 < 半个 NVFP4 格，384 个专家的 4 bit 码几乎不翻 → 两个修复按领域各自开关", 11.5, "start", "bold", DARK)
f.text(48, y + 402, "随机舍入（Gupta 2015）：按距离概率上 / 下舍，格内小更新在期望上无偏地传到 rollout", 10.5, "start", color=MUTED)

# ---------------- ⑥ 优化器分工与 ε ----------------
y = f.section(2676, 380, "⑥ RL 里 AdamW 的 ε 要卡在残差与信号之间：1e-15 会把 20 万行残差放大成满步长", "RL-04 · FV2-07")
f.text(48, y + 4, "参数分两组", 12.5, "start", "bold")
for k, (nm, kind, opt) in enumerate([("Embedding", "attn", "AdamW"), ("68 层二维矩阵", "ffn", "Muon"), ("Norm", "attn", "AdamW"), ("LM head", "attn", "AdamW")]):
    yy = y + 22 + k * 44
    w = 170 if k == 1 else 110
    f.box(60, yy, w, 34, kind, 6)
    f.text(60 + w / 2, yy + 22, nm, 11.5, "middle", "bold")
    f.text(60 + w + 10, yy + 22, opt, 11.5, "start", "bold", BLUE if opt == "Muon" else DARK)
f.text(60, y + 210, "蓝 = Muon（正交化更新），橙 = AdamW", 10, "start", color=MUTED)

HX = 330
f.text(HX, y + 4, "LM head 的 20 万行，一个位置只采样 1 个 token", 12.5, "start", "bold")
for k in range(48):
    hot = k == 17
    f.rect(HX + k * 9, y + 24, 8, 70, DARK if hot else "#FDEBD3", DARK if hot else ORANGE, 0.5)
f.text(HX + 17 * 9 + 4, y + 112, "采样行 |g| ≈ 1e-4", 10.5, "middle", "bold", DARK)
f.text(HX + 330, y + 112, "其余行：残差 |g| ≈ 1e-9", 10.5, "middle", "bold", ORANGE)
f.text(HX, y + 136, "g_{t,k} = −A_{t}(1[y_{t}=k] − π(k)) h_{t}：未采样行只剩 A_{t}π(k)h_{t}", 11, "start", color=MUTED)

AX, AW, ay = 330, 520, y + 216
f.text(AX, ay - 50, "AdamW 单步 ≈ η·|g| / (|g| + ε)，η = 3e-4（课 26 算例）", 12, "start", "bold")


def lx(e):
    return AX + AW * (e + 16) / 13


f.line(AX, ay, AX + AW, ay, "#8A94A6")
for e in range(-16, -2, 2):
    f.line(lx(e), ay - 4, lx(e), ay + 4, "#8A94A6")
    f.text(lx(e), ay + 18, f"1e{e}", 9.5, "middle", color=MUTED)
f.rect(lx(-10), ay - 16, lx(-8) - lx(-10), 12, "#FDEBD3", ORANGE, 0.8)
f.text((lx(-10) + lx(-8)) / 2, ay - 22, "残差", 10, "middle", "bold", ORANGE)
f.rect(lx(-5), ay - 16, lx(-3.6) - lx(-5), 12, "#DFF3E4", GREEN, 0.8)
f.text((lx(-5) + lx(-3.6)) / 2, ay - 22, "信号", 10, "middle", "bold", GREEN)
f.rect(lx(-8), ay + 28, lx(-5) - lx(-8), 10, "#DFF3E4", "none", 0, 3)
f.text((lx(-8) + lx(-5)) / 2, ay + 52, "ε 窗口", 10.5, "middle", "bold", GREEN)
for e, col, lab in [(-15, RED, "SFT 沿用 1e-15"), (-7, GREEN, "M4 1e-7")]:
    f.line(lx(e), ay - 8, lx(e), ay + 40, col, 2)
    f.text(lx(e), ay + 66, lab, 10.5, "middle", "bold", col)

BX0 = 900
f.text(BX0, y + 4, "未采样行每步走多远", 12.5, "start", "bold")
for k, (lab, v, col) in enumerate([("ε = 1e-15", 1.0, RED), ("ε = 1e-7", 0.0099, GREEN)]):
    yy = y + 28 + k * 64
    f.text(BX0, yy + 12, lab, 11.5, "start", "bold", col)
    f.rect(BX0, yy + 20, max(2, 220 * v), 18, col, "none", 0, 3, 0.85)
    f.text(BX0 + max(2, 220 * v) + 6, yy + 34, f"{3e-4 * v:.0e}", 10.5, "start", "bold", col)
f.text(BX0, y + 162, "采样行两种 ε 下都是满步长", 10.5, "start", color=GREEN)
f.chain(BX0, y + 210, ["ε 太小", "20 万行齐走"], RED, 14, 10)
f.chain(BX0, y + 246, ["词表 / Norm 漂移", "重复循环"], RED, 14, 10)

# ---------------- 账本 ----------------
y = 3076
f.box(30, y, 1140, 104, "gray", 10)
f.text(48, y + 28, "账本", 14, "start", "bold")
f.text(48, y + 52, "专家 FP4（E2M1 + 块 scale，不做 Hadamard）· 投影 / 共享专家 / 注意力 qkv FP8（qkv 无块缩放）· indexer q/k FP4 → BF16 打分", 11)
f.text(48, y + 72, "QAT 自 1M mid 起 ≈ 24% 总算力 · 融合省 2.56× 流量 · 冷启动 1,250 步 vs 250 步 · AdamW ε 1e-15 → 1e-7", 11)
f.text(48, y + 92, "估算 / 示意：专家参数按 SwiGLU 3 矩阵估；24% 按 mid 三段均分；玩具块与 1e-4 步长为示意；块长 16 + E4M3 为课 08 假设", 10, color=MUTED)

print(f.save(Path(__file__).with_name("m4-a8.svg")))

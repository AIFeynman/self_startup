"""L1 生命周期、算力账与长上下文扩展（第 00、10 课配图）。
数字来源：§1（20% / 21%）、§2.4.4、§4.2、§5.2；课 00 的 FLOPs 算例、课 10 的长度桶算例。
频率表按课 10 lib/longctx.py 的同一套公式现算（d_R = 64、24K，RoPE 底数 10000 为假设，α = 1、β = 32 沿用 YaRN 论文）。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

D_R, BASE, L0, L1, L2 = 64, 10000.0, 24 * 1024, 192 * 1024, 1024 * 1024
INV = BASE ** (-np.arange(0, D_R, 2) / D_R)
S2 = L2 / L0


def gamma(inv, L):
    return np.clip((L * inv / (2 * math.pi) - 1) / 31, 0, 1)


def yarn(inv, s, L):
    g = gamma(inv, L)
    return (1 - g) * inv / s + g * inv


TURNS = L0 * INV / (2 * math.pi)
REL = yarn(INV, S2, L0)
CMP = yarn(yarn(INV, L1 / L0, L0), L2 / L1, L1)
PI = INV / S2
NTK = (BASE * S2 ** (D_R / (D_R - 2))) ** (-np.arange(0, D_R, 2) / D_R)
MULT = REL / INV
RATIO = CMP / REL
ANG_DIFF = float((np.abs(CMP - REL) * L2).max())
TEMP = (0.1 * math.log(S2) + 1) ** 2
n_keep, n_ramp, n_full = int((TURNS > 32).sum()), int(((TURNS >= 1) & (TURNS <= 32)).sum()), int((TURNS < 1).sum())

f = Fig(1200, 2520, "从 24K 预训练到 1M：每段花多少算力，位置编码改了什么",
        "例子：一个头的 64 维 RoPE（32 对频率，底数 10000 为假设），24K → 192K（s = 8）→ 1M（s = 42.67）")

# ---------------- ① 怎么做 ----------------
y = f.section(96, 610, "① 怎么做：256 维里只有 64 维随位置转；扩到 1M 时，只把 24K 内转不满一圈的维放慢 42.67 倍", "PE-01 · PE-02")
f.text(48, y + 6, "一个 Main 头的 q / k（d_{h} = 256）", 12, "start", "bold")
QX, QW = 60, 640
f.rect(QX, y + 18, QW * 64 / 256, 26, ORANGE, "none", 0, 3, 0.85)
f.text(QX + QW * 32 / 256, y + 36, "64 维 RoPE（32 对）", 11, "middle", "bold", "#fff", halo=False)
f.rect(QX + QW * 64 / 256, y + 18, QW * 192 / 256, 26, KIND["attn"][0], ORANGE, 1, 3)
f.text(QX + QW * 160 / 256, y + 36, "192 维无位置：只管内容", 11, "middle", "bold")
f.text(QX, y + 62, "partial RoPE：位置只占 1/4 通道，外推出界的通道少", 10.5, "start", color=MUTED)
TX0 = 760
f.text(TX0, y + 6, "文本和图像 token 共用一条 1D 位置轴", 12, "start", "bold")
toks = [("文", "emb"), ("文", "emb"), ("图", "ffn"), ("图", "ffn"), ("图", "ffn"), ("图", "ffn"), ("文", "emb"), ("文", "emb")]
for k, (t, kind) in enumerate(toks):
    f.box(TX0 + k * 46, y + 18, 40, 26, kind, 4, sw=1)
    f.text(TX0 + k * 46 + 20, y + 36, t, 11, "middle", "bold")
    f.text(TX0 + k * 46 + 20, y + 60, str(100 + k), 10, "middle", color=MUTED)
f.text(TX0 + 380, y + 60, "位置", 10, "end", color=MUTED)

LY = y + 100
f.text(48, LY, f"32 对频率按 “24K 里转了几圈 r” 分三段（左高频 → 右低频）；柱 = YaRN 把这对频率乘了多少", 12, "start", "bold")
FX, FW = 110, 30
for i in range(32):
    r = TURNS[i]
    a = 0.12 + 0.88 * min(1, math.log10(max(r, 0.4) / 0.4) / math.log10(4000 / 0.4))
    col = GREEN if r > 32 else (ORANGE if r >= 1 else RED)
    f.rect(FX + i * FW, LY + 16, FW - 3, 24, f"rgba(63,134,204,{a:.2f})", "#3F86CC", 0.5, 2)
    if i in (0, 8, 16, 20, 24, 28, 31):
        f.text(FX + i * FW + 13, LY + 56, f"{r:,.0f}" if r >= 10 else f"{r:.1f}", 9, "middle", "bold", col)
    h = 110 * math.log(1 / MULT[i]) / math.log(S2)
    f.rect(FX + i * FW + 4, LY + 66, FW - 11, max(h, 1.5), col, "none", 0, 2, 0.85)
f.text(FX - 8, LY + 32, "θ_{i}", 11, "end", "bold", BLUE)
f.text(FX - 8, LY + 56, "圈数 r", 10, "end", color=MUTED)
f.text(FX - 8, LY + 72, "×1", 9.5, "end", color=MUTED)
f.text(FX - 8, LY + 178, "×1/42.67", 9.5, "end", color=MUTED)
f.line(FX, LY + 66, FX + 32 * FW, LY + 66, "#8A94A6", 0.8)
for a_, b_, col, lab in [(0, n_keep, GREEN, f"r > 32：不动（{n_keep} 对）"), (n_keep, n_keep + n_ramp, ORANGE, f"1–32 圈：线性过渡（{n_ramp} 对）"),
                         (n_keep + n_ramp, 32, RED, f"r < 1：全部 ÷ 42.67（{n_full} 对）")]:
    x1, x2 = FX + a_ * FW, FX + b_ * FW - 3
    f.path(f"M{x1} {LY + 196} V {LY + 202} H {x2} V {LY + 196}", col, 1.4)
    f.text((x1 + x2) / 2 if b_ - a_ > 5 else x2, LY + 220, lab, 11, "middle" if b_ - a_ > 5 else "end", "bold", col)

EY = LY + 260
f.line(50, EY - 18, 1150, EY - 18, "#D5DAE1", 1, dash=True)
f.text(48, EY, "最低频那对（i = 31，θ = 1.33e-4）：训练时只见过 0–3.28 弧度，1M 处要转 139.8 弧度", 12.5, "start", "bold")
AX, AW = 120, 900


def ax(v):
    return AX + AW * v / 145


f.line(AX, EY + 60, AX + AW, EY + 60, "#8A94A6")
for v in range(0, 145, 20):
    f.line(ax(v), EY + 55, ax(v), EY + 65, "#8A94A6")
    f.text(ax(v), EY + 80, f"{v}", 9.5, "middle", color=MUTED)
f.text(AX + AW + 10, EY + 64, "弧度", 10, "start", color=MUTED)
f.rect(ax(0), EY + 50, ax(INV[-1] * L0) - ax(0), 20, "#DFF3E4", GREEN, 1, 2)
f.text(ax(0), EY + 42, "24K 里见过的角度 0–3.28", 10.5, "start", "bold", GREEN)
f.dot(ax(INV[-1] * L2), EY + 60, 6, RED, RED)
f.text(ax(INV[-1] * L2), EY + 42, f"✗ 不缩放：1M 处 {INV[-1] * L2:.1f}（22 圈，从没见过）", 10.5, "end", "bold", RED)
f.dot(ax(REL[-1] * L2), EY + 60, 6, GREEN, GREEN)
f.curve(ax(INV[-1] * L2) - 8, EY + 88, ax(REL[-1] * L2) + 6, EY + 88, -24, GREEN, 1.4)
f.text(ax(70), EY + 126, f"✓ YaRN ÷ 42.67 → 1M 处 {REL[-1] * L2:.2f}，正好落回见过的范围", 11, "middle", "bold", GREEN)
f.text(48, EY + 156, "最高频那对（i = 0，θ = 1）在 24K 里已转 3,911 圈，所有角度都见过：不动，相邻 token 的分辨率不变", 10.5, "start", color=MUTED)

# ---------------- ② 算力条 ----------------
y = f.section(726, 380, "② 算力账：mid-training 只花预训练的 20%、RL 21%；能把 1M 训进 20% 的前提是稀疏注意力", "ARCH-02 · 对照 Kaplan 6ND")
f.text(48, y + 6, "各阶段算力（预训练 = 100%，§1 原文）", 12, "start", "bold")
BX, BW = 60, 900
parts = [(100, "#8A94A6", "预训练 24K · 100%"), (20, BLUE, "mid 20%"), (21, GREEN, "RL 21%")]
x = BX
for v, col, lab in parts:
    w = BW * v / 141
    f.rect(x, y + 20, w - 2, 34, col, "none", 0, 3, 0.9)
    f.text(x + w / 2, y + 42, lab, 11.5, "middle", "bold", "#fff", halo=False)
    x += w
f.text(BX + BW + 12, y + 42, "合计 141%", 12, "start", "bold")
f.text(BX, y + 74, "占全部算力：70.9% / 14.2% / 14.9%", 10.5, "start", color=MUTED)
for k, (nm, pts, col, note) in enumerate([("训练 loss", [(0, 0.2), (0.3, 0.55), (0.7, 0.72), (1, 0.8)], "#8A94A6", "无 loss spike"),
                                          ("RL 能力", [(0, 0.15), (0.4, 0.45), (0.8, 0.7), (1, 0.82)], GREEN, "RL 未饱和")]):
    cx0, cy0 = 640 + k * 210, y + 82
    f.line(cx0, cy0 + 50, cx0 + 160, cy0 + 50, "#C3C9D3")
    if k == 0:
        pts = [(t, 1 - v) for t, v in pts]
    f.out.append(f'<polyline points="{" ".join(f"{cx0 + 160 * t:.1f},{cy0 + 50 - 46 * v:.1f}" for t, v in pts)}" fill="none" stroke="{col}" stroke-width="2"/>')
    f.text(cx0 + 80, cy0 + 66, f"{nm}：{note}（示意）", 10, "middle", "bold", col)

CY = y + 170
f.line(50, CY - 16, 1150, CY - 16, "#D5DAE1", 1, dash=True)
f.text(48, CY + 4, "每 token 前向算力（课 00 算例：2N_{a} = 136.4 GFLOP + 注意力 + 索引器）", 12, "start", "bold")
rows = [("24K · MSA2", 153, BLUE), ("512K · MSA2", 189, BLUE), ("512K · 全注意力", 136.4 + 4089, RED)]
SC = 560 / 4300
for k, (nm, v, col) in enumerate(rows):
    yy = CY + 22 + k * 34
    f.text(200, yy + 17, nm, 11.5, "end", "bold", col)
    f.rect(210, yy + 2, max(v * SC, 2), 22, col, "none", 0, 3, 0.85)
    f.text(216 + v * SC, yy + 18, f"{v:,.0f} GFLOP", 11, "start", "bold", col)
f.text(216 + 189 * SC + 90, CY + 74, "只比 24K 多 23%", 10.5, "start", "bold", BLUE)
f.text(216 + 4225 * SC - 20, CY + 106, "注意力一项 4,089，是稀疏总量的 22 倍", 10.5, "end", "bold", "#fff", halo=False)
EX = 880
f.text(EX, CY + 30, "同样 20% 预算换来的 mid token", 11.5, "start", "bold")
for k, (nm, v, col) in enumerate([("MSA2", 0.17, BLUE), ("全注意力", 0.025, RED)]):
    yy = CY + 44 + k * 34
    f.text(EX + 60, yy + 17, nm, 11, "end", "bold", col)
    f.rect(EX + 66, yy + 2, 150 * v / 0.17, 22, col, "none", 0, 3, 0.85)
    f.text(EX + 72 + 150 * v / 0.17, yy + 18, f"{v}×", 11, "start", "bold", col)
f.text(EX, CY + 128, "（× 预训练 token；mid 三段均分为假设）", 9.5, "start", color=MUTED)
f.text(48, CY + 140, "C ≈ 6ND（Kaplan 2020）只数参数项；1M 长度下上下文项不能忽略，所以要加注意力与索引器两项再核对 20% / 21%", 10.5, "start", color=MUTED)

# ---------------- ③ 三阶段 mid-training ----------------
y = f.section(1126, 530, "③ mid-training 三段：长度 24K → 192K → 1M → SFT，每段开头清空优化器状态、重调长度桶", "MID-06 · MID-07")
cols = [("Stage 1", "192K", "s = 8", "长文 + 大规模轨迹", "自然数据仍占大头"), ("Stage 2", "1M", "s = 42.67", "配比同 Stage 1", "只重调长度分布"),
        ("Stage 3 · SFT", "1M", "同 Stage 2", "ChatML 轨迹主导", "冷启动 RL 策略")]
CX0, CWID = 200, 300
f.text(60, y + 28, "目标长度", 11.5, "start", "bold")
f.text(60, y + 92, "学习率", 11.5, "start", "bold")
f.text(60, y + 168, "数据", 11.5, "start", "bold")
f.text(60, y + 226, "YaRN 因子", 11.5, "start", "bold")
for k, (nm, L, s, d1, d2) in enumerate(cols):
    x0 = CX0 + k * CWID
    f.text(x0 + 140, y + 6, nm, 13, "middle", "bold", BLUE)
    lw = 260 * math.log2(int(L[:-1]) * (1024 if L.endswith("M") else 1) / 24) / math.log2(1024 / 24) if True else 0
    f.rect(x0 + 10, y + 16, lw, 20, KIND["ffn"][0], BLUE, 1, 3)
    f.text(x0 + 16 + lw, y + 31, L, 11, "start", "bold", BLUE)
    f.box(x0 + 10, y + 150, 260, 40, "idx" if k < 2 else "purple", 5, sw=1)
    f.text(x0 + 140, y + 167, d1, 11, "middle", "bold")
    f.text(x0 + 140, y + 183, d2, 10, "middle", color=MUTED)
    f.text(x0 + 140, y + 230, s, 12, "middle", "bold", PURPLE)
    f.line(x0, y + 0, x0, y + 250, "#D5DAE1", 1, dash=True)
    f.dot(x0, y + 104, 11, "#fff", RED, 1.6)
    f.text(x0, y + 108, "↺", 12, "middle", "bold", RED)
LRY, LRH = y + 120, 50


def lr_pt(k, t, v):
    return CX0 + k * CWID + 20 + 250 * t, LRY - LRH * v


p1 = [lr_pt(0, 0, 0.05), lr_pt(0, 0.12, 1), lr_pt(0, 1, 0.35)]
p2 = [lr_pt(1, 0, 0.35), lr_pt(1, 1, 0.35)]
p3 = [lr_pt(2, 0, 0.05), lr_pt(2, 0.06, 0.6)] + [lr_pt(2, 0.06 + 0.94 * t / 20, 0.6 * (0.5 + 0.5 * math.cos(math.pi * t / 20))) for t in range(1, 21)]
for pts, col in [(p1, BLUE), (p2, BLUE), (p3, PURPLE)]:
    f.out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{col}" stroke-width="2"/>')
f.text(CX0 + 140, LRY + 16, "warmup → 线性衰减", 10, "middle", color=MUTED)
f.text(CX0 + CWID + 140, LRY + 16, "保持 Stage 1 末值不变", 10, "middle", color=MUTED)
f.text(CX0 + 2 * CWID + 140, LRY + 16, "短 warmup → cosine", 10, "middle", color=MUTED)
f.text(CX0 + 3 * CWID - 6, y + 92, "↺ = 优化器", 10, "start", "bold", RED)
f.text(CX0 + 3 * CWID - 6, y + 108, "状态清零", 10, "start", "bold", RED)
f.text(CX0 + 3 * CWID - 6, y + 222, "都相对", 10, "start", "bold", PURPLE)
f.text(CX0 + 3 * CWID - 6, y + 238, "24K 算", 10, "start", "bold", PURPLE)

BY = y + 270
f.line(50, BY - 10, 1150, BY - 10, "#D5DAE1", 1, dash=True)
f.text(48, BY + 10, "按长度桶调采样比：长桶按条数只占 30%，按 token 却占 59%（课 10 nano 例）", 12, "start", "bold")
for k, (nm, ratios) in enumerate([("不调（多数是短样本）", [0.9, 0.07, 0.03]), ("调过（保证新长度够 token）", [0.45, 0.25, 0.30])]):
    lens = [576, 1536, 3072]
    tok = [r * l for r, l in zip(ratios, lens)]
    yy = BY + 30 + k * 76
    f.text(48, yy + 30, nm, 11.5, "start", "bold", GREEN if k else RED)
    for j, (lab, vals) in enumerate([("条数", ratios), ("token", [t / sum(tok) for t in tok])]):
        x = 300
        for c, v in zip(["#C9D8EE", "#7FA9DA", BLUE], vals):
            f.rect(x, yy + j * 28 + 6, 560 * v, 22, c, "#fff", 0.8, 2)
            if 560 * v > 38:
                f.text(x + 280 * v, yy + j * 28 + 21, f"{v:.0%}", 10, "middle", "bold", "#fff" if c == BLUE else "#1F2937", halo=False)
            x += 560 * v
        f.text(292, yy + j * 28 + 21, lab, 10, "end", color=MUTED)
    f.text(880, yy + 49, f"最长桶 token 占 {tok[2] / sum(tok):.0%}", 11.5, "start", "bold", GREEN if k else RED)
f.text(300, BY + 186, "浅 → 深：短 / 中 / 新解锁的长桶（均长 576 / 1,536 / 3,072 字节）；短样本留着防遗忘", 10, "start", color=MUTED)

# ---------------- ④ 位置编码对照 ----------------
y = f.section(1676, 740, "④ 位置编码：频率用 YaRN、温度去掉、Main 与 Index 共用一张表、每段相对 24K 算", "PE-01 · PE-02 · PE-03 · PE-04")
GX, GY, GW, GH = 110, y + 30, 480, 220
f.text(48, y + 6, "(a) 同样从 24K 扩到 1M，四种做法各把每对频率乘多少（对数轴）", 12, "start", "bold")
f.line(GX, GY + GH, GX + GW, GY + GH, "#8A94A6")
f.line(GX, GY, GX, GY + GH, "#8A94A6")


def gy(m):
    return GY + GH * math.log(1 / m) / math.log(S2 * 1.15)


for m, lab in [(1, "×1"), (0.1, "×0.1"), (1 / S2, "×1/42.67")]:
    f.line(GX, gy(m), GX + GW, gy(m), "#E3E6EB", 1)
    f.text(GX - 6, gy(m) + 4, lab, 9.5, "end", color=MUTED)
for i in (0, 8, 16, 24, 31):
    f.text(GX + GW * i / 31, GY + GH + 16, str(i), 9.5, "middle", color=MUTED)
f.text(GX + GW / 2, GY + GH + 32, "频率下标 i（左高频 → 右低频）", 10, "middle", color=MUTED)
for arr, col, sw, lab, li in [(np.ones(32), "#8A94A6", 1.4, "原始 RoPE", 4), (PI / INV, RED, 1.8, "PI：全体 ÷ s，高频也压坏", 12),
                              (NTK / INV, ORANGE, 1.8, "NTK：改底数，平滑过渡", 13), (MULT, GREEN, 2.6, "YaRN 频率（M4 用）", 17)]:
    pts = " ".join(f"{GX + GW * i / 31:.1f},{gy(arr[i]):.1f}" for i in range(32))
    f.out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{sw}"/>')
    off = {4: -8, 12: -8, 13: 18, 17: -10}[li]
    f.text(GX + GW * li / 31 + (-8 if li == 13 else 4), gy(arr[li]) + off, lab, 10.5, "end" if li == 13 else "start", "bold", col)

TX = 660
f.line(TX - 20, y + 0, TX - 20, y + 280, "#D5DAE1", 1, dash=True)
f.text(TX, y + 6, "(b) 温度为什么去掉：MSA2 每个 query 只看 2,048 个 token", 12, "start", "bold")
f.text(TX, y + 30, "softmax 熵的上界 ln n（nats）", 11, "start", color=MUTED)
for k, (nm, v, col) in enumerate([("全注意力 24K", math.log(L0), "#8A94A6"), ("全注意力 1M", math.log(L2), RED),
                                  ("MSA2 24K", math.log(2048), GREEN), ("MSA2 1M", math.log(2048), GREEN)]):
    yy = y + 44 + k * 30
    f.text(TX + 110, yy + 16, nm, 11, "end", "bold", col)
    f.rect(TX + 118, yy + 2, 22 * v, 20, col, "none", 0, 3, 0.85)
    f.text(TX + 124 + 22 * v, yy + 16, f"{v:.2f}", 11, "start", "bold", col)
f.text(TX, y + 182, f"YaRN 温度在 s = 42.67 时把 logit 乘 {TEMP:.2f}，是为补“全注意力被摊薄”", 10.5, "start", "bold", RED)
f.text(TX, y + 202, "MSA2 的熵上界不随长度涨 → 没有被摊薄 → M4 温度 = 1", 10.5, "start", "bold", GREEN)
f.text(TX, y + 222, "温度乘正数不改 TopK 排序，只会让 Main 的分布变尖（没见过）", 10, "start", color=MUTED)

SY = y + 320
f.line(50, SY - 22, 1150, SY - 22, "#D5DAE1", 1, dash=True)
f.text(48, SY, "(c) Main 与 Index 读同一张缩放后的频率表", 12, "start", "bold")
f.box(60, SY + 20, 150, 46, "attn", 6)
f.text(135, SY + 40, "Main q / k", 11.5, "middle", "bold")
f.text(135, SY + 57, "256 维，64 维 RoPE", 9.5, "middle", color=MUTED)
f.box(60, SY + 90, 150, 46, "idx", 6)
f.text(135, SY + 110, "Index q^{I} / k^{I}", 11.5, "middle", "bold")
f.text(135, SY + 127, "128 维，64 维 RoPE", 9.5, "middle", color=MUTED)
for k in range(32):
    f.rect(290 + k * 6, SY + 64, 5, 26, GREEN, "none", 0, 1, 0.2 + 0.8 * (1 - math.log(1 / MULT[k]) / math.log(S2)))
f.text(386, SY + 56, "一张表：32 个 θ'_{i}", 10.5, "middle", "bold", GREEN)
f.arrow(212, SY + 43, 286, SY + 70, GREEN, 1.4)
f.arrow(212, SY + 113, 286, SY + 84, GREEN, 1.4)
f.verdict(60, SY + 166, True, "选块与主注意力看到同一套“远近”", 11)
f.text(60, SY + 190, f"✗ 只缩放 Main：Index 最低频在 1M 处转 {INV[-1] * L2:.0f} 弧度，见过的只有 3.3", 10.5, "start", "bold", RED)
f.text(60, SY + 210, "→ indexer 选块按没见过的角度打分，Main 再准也拿不到对的块", 10.5, "start", color=RED)

RX = 560
f.line(RX - 20, SY - 10, RX - 20, SY + 360, "#D5DAE1", 1, dash=True)
f.text(RX, SY, "(d) 第二次扩长：相对 24K 一步算（M4） vs 在 192K 基础上再叠乘", 12, "start", "bold")
xe = f.pill(RX, SY + 16, "相对（M4）：YaRN(θ, 42.67, 24K)", GREEN, 10.5)
f.text(xe + 14, SY + 32, "vs", 11, "middle", "bold")
f.pill(xe + 28, SY + 16, "叠乘：YaRN(YaRN(θ, 8, 24K), 5.33, 192K)", RED, 10.5)
PX0, PY0, PW, PH = RX + 50, SY + 70, 520, 200
f.line(PX0, PY0 + PH, PX0 + PW, PY0 + PH, "#8A94A6")
f.line(PX0, PY0, PX0, PY0 + PH, "#8A94A6")


def ry(v):
    return PY0 + PH - PH * (v - 0.5) / 0.75


for v in (0.6, 0.8, 1.0, 1.2):
    f.line(PX0, ry(v), PX0 + PW, ry(v), "#E3E6EB", 1)
    f.text(PX0 - 6, ry(v) + 4, f"{v:.1f}", 9.5, "end", color=MUTED)
for i in range(32):
    x = PX0 + PW * i / 31
    col = RED if abs(RATIO[i] - 1) > 0.005 else "#8A94A6"
    f.line(x, ry(1.0), x, ry(RATIO[i]), col, 3)
    f.dot(x, ry(RATIO[i]), 2.5, col, col)
for i in (0, 8, 16, 24, 31):
    f.text(PX0 + PW * i / 31, PY0 + PH + 16, str(i), 9.5, "middle", color=MUTED)
f.text(PX0 + PW / 2, PY0 + PH + 32, "频率下标 i", 10, "middle", color=MUTED)
f.text(PX0 - 40, PY0 - 10, "叠乘 θ'' ÷ 相对 θ'", 10.5, "start", "bold")
imax, imin = int(RATIO.argmax()), int(RATIO.argmin())
f.text(PX0 + PW * imax / 31 - 6, ry(RATIO[imax]) - 8, f"+{(RATIO[imax] - 1) * 100:.0f}%", 10.5, "end", "bold", RED)
f.text(PX0 + PW * imin / 31 + 8, ry(RATIO[imin]) + 4, f"{(RATIO[imin] - 1) * 100:.0f}%", 10.5, "start", "bold", RED)
f.text(PX0 + 10, ry(1.0) - 16, "高频、低频两端两种做法一样", 10, "start", color=MUTED)
f.text(RX, PY0 + PH + 58, f"只有中频（第一次落在过渡段的维）不一样；1M 处最大角度差 {ANG_DIFF:.0f} 弧度", 11, "start", "bold", RED)
f.text(RX, PY0 + PH + 78, "YaRN 按圈数分段，不满足结合律；PI、NTK 叠乘与一步算等价", 10.5, "start", color=MUTED)

# ---------------- 账本 ----------------
y = 2436
f.box(30, y, 1140, 76, "gray", 10)
f.text(48, y + 28, "账本", 14, "start", "bold")
f.text(48, y + 52, "算力 100 : 20 : 21 · 24K → 192K（s = 8）→ 1M（s = 42.67）· 64/256 维 RoPE · YaRN 去温度（本会 ×1.89）· 熵上界 ln 2048 = 7.62", 11)
f.text(48, y + 68, "估算 / 示意：底数 10000、α = 1、β = 32 为假设；频率表本脚本现算；loss / RL 曲线与 lr 形状为示意；长度桶为课 10 nano 例", 10, color=MUTED)

print(f.save(Path(__file__).with_name("m4-l1.svg")))

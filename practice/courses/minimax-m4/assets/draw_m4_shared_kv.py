"""画 Shared-KV MQA 图（第 01 课用）：KV 账本演进、c_j 一身两用与 VO-RoPE 对照、算术强度、QK-Norm 顺序。
数字来自课文“论文数字 vs 本课结果”表与 spec/points.json（MSA2-02/03/04）。运行后用 rsvg-convert -z 1.5 转 PNG。"""
import math

import m4_draw_kit as K
from m4_draw_kit import *  # noqa: F403

W, H = 1200, 2030
ORANGE, DARK, RED, PURPLE = "#E0893A", "#B45309", "#D92D20", "#7C5CC4"


def rect(x, y, w, h, fill, stroke="none", sw=1.0, r=0, op=1.0, dash=False):
    d = ' stroke-dasharray="4 3"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" '
               f'stroke-width="{sw}" fill-opacity="{op}"{d}/>')


def line(x1, y1, x2, y2, color="#9AA3B2", sw=1.0, dash=False):
    d = ' stroke-dasharray="4 3"' if dash else ""
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{d}/>')


def dot(x, y, r=5, fill="#FFFFFF", stroke=ORANGE):
    out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')


def section(y, h, title, ids):
    box(30, y, W - 60, h, "gray", 12, dash=True, sw=1.2)
    text(48, y + 28, title, 17, "start", "bold")
    text(W - 48, y + 28, ids, 11.5, "end", color=MUTED)


text(W / 2, 44, "Shared-KV MQA：128 个 query 头只缓存一个 256 维向量", 26, "middle", "bold")
text(W / 2, 72, "每 token 每层只存 c_{j} ∈ ℝ^{256}：前 64 维加 RoPE 只当 key，后 192 维不旋转、既当 key 又当 value", 13, "middle", color=MUTED)

# ---------------- ① KV 账本 ----------------
Y1 = 96
section(Y1, 680, "① KV 账本：一个 token、一层，要缓存多少个数？", "MSA2-02")
text(48, Y1 + 52, "同一把尺子：都按 128 个 query 头、头维 256、FP8（1 B/元素）、68 层、1M = 2^{20} 上下文算；MLA 用 DeepSeek-V2 的 512 + 64；GQA 取 8 组（灰色为假设）。", 12, color=MUTED)
cols = [
    ("MHA", "Vaswani 2017", "mha", 65536, "2 × 128 × 256", "每个头一份 K、一份 V", None),
    ("GQA", "Ainslie 2023", "gqa", 4096, "2 × 8 × 256", "16 个头共用一组 K、V", "8 组为假设"),
    ("MQA", "Shazeer 2019", "mqa", 512, "2 × 256", "所有头共用一组 K、V", None),
    ("MLA", "DeepSeek-V2 2024", "mla", 576, "512 + 64", "存潜向量，用时上投影", None),
    ("MSA2（M4）", "MiniMax 2026", "m4", 256, "1 × 256", "K 和 V 是同一个向量", None),
]
CX0, CWD = 60, 216
BASE = Y1 + 600
for i, (name, who, kind, n, formula, how, note) in enumerate(cols):
    x = CX0 + i * CWD
    cx = x + CWD / 2 - 8
    if kind == "m4":
        rect(x - 6, Y1 + 70, CWD - 10, 600, "#FFF7ED", ORANGE, 1.8, 10)
    text(cx, Y1 + 92, name, 16, "middle", "bold")
    text(cx, Y1 + 110, who, 11, "middle", color=MUTED)
    qy, ky = Y1 + 134, Y1 + 186
    qs = [cx - 70 + j * 20 for j in range(8)]
    for q in qs:
        dot(q, qy)
    if kind == "mha":
        for q in qs:
            line(q, qy + 5, q, ky, ORANGE, 1)
            rect(q - 4, ky, 8, 14, "#DCEBFA", "#3F86CC", 0.9)
    elif kind == "gqa":
        for g in range(2):
            gx = cx - 40 + g * 80
            for q in qs[g * 4:(g + 1) * 4]:
                line(q, qy + 5, gx, ky, ORANGE, 1)
            rect(gx - 7, ky, 14, 14, "#DCEBFA", "#3F86CC", 1)
    elif kind == "mqa":
        for q in qs:
            line(q, qy + 5, cx, ky, ORANGE, 1)
        rect(cx - 8, ky, 16, 14, "#DCEBFA", "#3F86CC", 1)
    elif kind == "mla":
        for q in qs:
            line(q, qy + 5, q, ky - 10, PURPLE, 0.9, dash=True)
            rect(q - 3, ky - 12, 6, 8, "#EEE8FB", PURPLE, 0.6)
            line(q, ky - 4, cx, ky + 14, PURPLE, 0.7)
        rect(cx - 14, ky + 14, 28, 12, "#E6DDFA", PURPLE, 1.1)
        text(cx + 22, ky + 24, "c^{KV}", 10.5, "start", color=PURPLE)
    else:
        for q in qs:
            line(q, qy + 5, cx, ky, ORANGE, 1)
        rect(cx - 16, ky, 8, 14, ORANGE, DARK, 0.9)
        rect(cx - 8, ky, 24, 14, "#FDEBD3", DARK, 0.9)
        text(cx + 22, ky + 12, "c_{j}", 11, "start", "bold")
    text(cx, ky + 44, how, 11.5, "middle")
    h = 22 * math.log2(n / 64)
    color = ORANGE if kind == "m4" else ("#C9B8F0" if kind == "mla" else "#A9C8EA")
    rect(cx - 30, BASE - h - 40, 60, h, color, "#4B5563", 0.8, 3)
    text(cx, BASE - h - 66, f"{n:,} 个数", 15, "middle", "bold", color=DARK if kind == "m4" else "#1F2937")
    text(cx, BASE - h - 48, formula, 11.5, "middle", color=MUTED)
    gib = n * 68 / 1024
    text(cx, BASE - 18, f"1M 上下文 {gib:,.0f} GiB" if gib >= 100 else f"1M 上下文 {gib:.1f} GiB", 12.5, "middle", "bold")
    if note:
        text(cx, BASE + 2, note, 10.5, "middle", color="#8A94A6")
text(CX0 + 2 * CWD + CWD / 2 - 8, BASE + 22, "柱高按个数的对数比例", 10.5, "middle", color=MUTED)
text(CX0 + 4 * CWD + CWD / 2 - 8, BASE + 2, "比 MSA（1,024）再降 4×", 11, "middle", "bold", color=DARK)

# ---------------- ② c_j 一身两用 ----------------
Y2 = Y1 + 700
section(Y2, 470, "② c_{j} 一身两用：只转 64 维，value 不带位置", "MSA2-03")
U = 2.6
bx0, by0 = 70, Y2 + 70
text(bx0, by0 - 6, "缓存的 c_{j}（256 维）", 13, "start", "bold")
rect(bx0, by0 + 4, 64 * U, 24, ORANGE, DARK, 1)
rect(bx0 + 64 * U, by0 + 4, 192 * U, 24, "#FDEBD3", DARK, 1)
text(bx0 + 32 * U, by0 + 21, "c^{R}：64", 12, "middle", "bold")
text(bx0 + 160 * U, by0 + 21, "c^{N}：192，不旋转", 12, "middle", "bold")
ky2 = by0 + 76
text(bx0, ky2 - 6, "用作 key：k_{j} = [ R_{j} c^{R} ; c^{N} ]（256 维，前 64 维按位置 j 旋转）", 12.5, "start", "bold")
rect(bx0, ky2 + 4, 64 * U, 24, ORANGE, DARK, 1)
rect(bx0 + 64 * U, ky2 + 4, 192 * U, 24, "#FDEBD3", DARK, 1)
text(bx0 + 32 * U, ky2 + 21, "R_{j}·c^{R}", 12, "middle", "bold")
text(bx0 + 160 * U, ky2 + 21, "c^{N}", 12, "middle", "bold")
vy = ky2 + 76
text(bx0, vy - 6, "用作 value：v_{j} = c^{N}（只取 192 个不旋转的维度）", 12.5, "start", "bold")
rect(bx0 + 64 * U, vy + 4, 192 * U, 24, "#FDEBD3", DARK, 1)
rect(bx0, vy + 4, 64 * U, 24, "#FFFFFF", "#C3C9D3", 1, dash=True)
text(bx0 + 32 * U, vy + 21, "不用", 11.5, "middle", color=MUTED)
text(bx0 + 160 * U, vy + 21, "c^{N}", 12, "middle", "bold")
path(f"M{bx0 + 64 * U + 4} {by0 + 30} L{bx0 + 64 * U + 4} {ky2 + 2}", "#9AA3B2", 1.1)
path(f"M{bx0 + 200 * U} {ky2 + 30} L{bx0 + 200 * U} {vy + 2}", "#9AA3B2", 1.1)
qy2 = vy + 80
text(bx0, qy2 - 6, "query 头 h：q_{h,i} = [ R_{i} q^{R} ; q^{N} ]，打分 = 位置项 + 内容项", 12.5, "start", "bold")
text(bx0, qy2 + 18, "q_{h,i}·k_{j} = (R_{i}q^{R})·(R_{j}c^{R})  +  q^{N}·c^{N}", 15)
text(bx0, qy2 + 42, "                 ↑ 只依赖 i − j（相对位置）          ↑ 只看内容", 12, color=MUTED)
text(bx0, qy2 + 74, "输出 o_{h,i} = Σ p_{ij} c^{N}_{j} 只混合内容，不带绝对位置；", 12.5)
text(bx0, qy2 + 94, "128 头 × 192 = 24,576 维拼起来经 W_{O} 投回 d = 7,168。", 12.5)

RX = 760
text(RX, by0 - 6, "对照：value 也复用旋转后的 k（VO-RoPE）", 13, "start", "bold")
text(RX, by0 + 14, "输出带上了绝对位置，要再乘 R^{-1}_{i} 转回来。", 12)
text(RX, by0 + 32, "精确算术下抵消干净；但中间结果按 BF16 / FP8 存时，", 12)
text(RX, by0 + 50, "旋转对里的大值（outlier）通道舍入后转不回去，", 12)
text(RX, by0 + 68, "误差集中在 j = i（自己看自己）这个位置。", 12)
text(RX, by0 + 104, "j = i 处相对误差（第 01 课，outlier 幅度 A = 100）", 12, "start", "bold")
bars = [("BF16", 7.6e-2, 1.4e-3), ("FP8", 0.97, 2.2e-2)]
gy = by0 + 300
for k, (fmt, vo, free) in enumerate(bars):
    gx = RX + 30 + k * 190
    for m, (v, c, lab) in enumerate([(vo, "#F4A3A0", "VO-RoPE"), (free, ORANGE, "M4")]):
        hh = 42 * (math.log10(v) + 3.3)
        rect(gx + m * 62, gy - hh, 48, hh, c, "#4B5563", 0.8, 3)
        text(gx + m * 62 + 24, gy - hh - 8, f"{v:.1e}" if v < 0.5 else f"{v:.2f}", 11.5, "middle", "bold")
        text(gx + m * 62 + 24, gy + 16, lab, 11, "middle")
    text(gx + 55, gy + 36, fmt + " 存储", 12.5, "middle", "bold")
line(RX + 10, gy, RX + 400, gy, "#4B5563", 1)
text(RX, gy + 64, "rotary-free value 的误差 ≈ 存储格式自身的舍入；", 12, color=MUTED)
text(RX, gy + 82, "代价：value 少 64 维，但 key 仍是完整 256 维、KV 不变。", 12, color=MUTED)

# ---------------- ③ 算术强度 ----------------
Y3 = Y2 + 490
section(Y3, 380, "③ 为什么 128 个头共用一份 KV 反而更快：每读 1 字节做的计算多了", "MSA2-02")
ax0, ay0, aw, ah = 110, Y3 + 300, 470, 220
line(ax0, ay0, ax0 + aw, ay0, "#4B5563", 1.2)
line(ax0, ay0, ax0, ay0 - ah, "#4B5563", 1.2)
text(ax0 + aw / 2, ay0 + 34, "算术强度（FLOP / 读 1 字节 KV，对数轴）", 12, "middle")
text(ax0 - 22, ay0 - ah / 2, "可达吞吐", 12, "middle", rotate=-90)


def lx(v):
    return ax0 + aw * math.log10(v) / math.log10(1000)


ridge = 120
path(f"M{lx(1)} {ay0 - 8} L{lx(ridge)} {ay0 - ah + 20} L{ax0 + aw} {ay0 - ah + 20}", "#3F86CC", 2.2, end=False)
text(lx(1.6), ay0 - 36, "带宽受限：读多少算多少", 11.5, "start", color="#3F86CC", rotate=-30)
text(lx(ridge) + 10, ay0 - ah + 12, "算力受限（平顶）", 11.5, "start", color="#3F86CC")
for v, lab, c in [(14, "G = 8（常见 GQA）：14", "#8A94A6"), (224, "G = 128（M4）：224", ORANGE)]:
    yv = ay0 - 8 - (ah - 28) * min(1, math.log10(v) / math.log10(ridge))
    dot(lx(v), yv, 7, c, "#4B5563")
    text(lx(v) + (0 if v > 100 else 16), yv + (26 if v > 100 else 6), lab, 12, "middle" if v > 100 else "start", "bold", color=DARK if v > 100 else "#4B5563")
for v in (1, 10, 100, 1000):
    text(lx(v), ay0 + 16, str(v), 10.5, "middle", color=MUTED)
text(ax0, Y3 + 62, "示意：拐点位置因 GPU 而异，这里只看相对位置。", 11, color=MUTED)
FX = 640
text(FX, Y3 + 70, "强度 ≈ 2G(d_{k} + d_{v}) / s_{KV}", 15, "start", "bold")
text(FX, Y3 + 96, "G = 一份 KV 被多少个 query 头共用；d_{k} = 256，d_{v} = 192；", 12.5)
text(FX, Y3 + 116, "s_{KV} = 每个 token 的 KV 字节（BF16 共享向量 512 B）。", 12.5)
text(FX, Y3 + 150, "G 从 8 到 128：14 → 224 FLOP/B，16 倍（论文：一个数量级以上）", 13, "start", "bold", color=DARK)
text(FX, Y3 + 184, "直觉：128 个读者共看一本笔记。", 13, "start", "bold")
text(FX, Y3 + 206, "笔记（c_{j}）从显存搬一次，128 个头各自拿去算；", 12.5)
text(FX, Y3 + 226, "decode 从“等搬运”变成“在计算”。", 12.5)
text(FX, Y3 + 260, "代价：KV 只有一份，容量靠 d_{h} = 256 补回来；", 12.5)
text(FX, Y3 + 280, "G < 16 时矩阵单元的行要补零，小 G 拿不到这份好处。", 12.5)
text(FX, Y3 + 300, "MQA 掉点多因 KV 容量不足——M4 用宽头 + 128 头弥补。", 12.5)

# ---------------- ④ QK-Norm ----------------
Y4 = Y3 + 400
section(Y4, 240, "④ query 先做 per-head 归一化，再做 partial RoPE", "MSA2-04")
px0, py0 = 70, Y4 + 70
steps = [("q_{h,i}", "attn"), ("RMSNorm（逐头，γ 可学）", "norm"), ("partial RoPE（前 64 维）", "attn"), ("和 k_{j} 打分", "gray")]
x = px0
for k, (s, kind) in enumerate(steps):
    w = 70 if k == 0 else 196
    label_box(x + w / 2, py0, w, 34, kind, s, 12.5)
    if k < 3:
        arrow(x + w + 2, py0 + 17, x + w + 26, py0 + 17)
    x += w + 30
text(px0, py0 + 64, "为什么要 norm：未归一化时 logit 随训练漂大，softmax 变尖、出现 loss 尖峰；norm 后初始上界 √d_{h} = 16，只能经 γ 慢慢变大。", 12.5)
text(px0, py0 + 86, "为什么先 norm 后 RoPE：逐通道 γ 和旋转不交换，顺序反了会破坏“只依赖 i − j”的相对位置性质。", 12.5)
text(px0, py0 + 118, "第 01 课冒烟（大学习率、200 步）：max logit 开 11.5 / 关 47.4；val bpb 开 0.305 / 关 0.384。论文没给数字，只比方向。", 12.5, color=MUTED)
text(px0, py0 + 146, "对照：Gemma 2 等用 logit soft-capping 截顶；M4 用 per-head QK-Norm，并对 QK-Norm 参数加 weight decay（见 A7）。", 12.5, color=MUTED)

# ---------------- 账本 ----------------
LY = Y4 + 260
out.append(f'<rect x="30" y="{LY}" width="{W - 60}" height="92" rx="10" fill="#FFFFFF" stroke="#9AA3B2" stroke-width="1.4"/>')
text(48, LY + 26, "账本", 14, "start", "bold")
text(48, LY + 50, "H_{q} = 128 · H_{kv} = 1 · d_{h} = 256 = d_{R} 64 + 192 · W_{KV}：[7,168 × 256] ≈ 1.8M / 层 · 每 token 每层 256 个数（FP8 256 B）", 12.5)
text(48, LY + 72, "1M 上下文：MHA 4,352 GiB → MSA 68 GiB → MSA2 17.0 GiB（加索引 19.1 GiB）· 强度 G=8 → 128：14 → 224 FLOP/B", 12.5)

save("m4-shared-kv.svg", W, H)

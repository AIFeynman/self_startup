"""画 MSA2 选块图（第 02 课用）：双分支、块打分、索引器训练、选块粒度、与前人做法的可见 token 对比。
数字来自课文与 spec/points.json（MSA2-01/05/08/09、PT-04）。运行后用 rsvg-convert -z 1.5 转 PNG。"""
import random

import m4_draw_kit as K
from m4_draw_kit import *  # noqa: F403

W, H = 1200, 3146
X0, CW, NB = 250, 28, 32
GREEN, ORANGE, RED, DARK = "#3E9A5C", "#E0893A", "#D92D20", "#B45309"


def rect(x, y, w, h, fill, stroke="none", sw=1.0, r=0, op=1.0):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" '
               f'stroke-width="{sw}" fill-opacity="{op}"/>')


def line(x1, y1, x2, y2, color="#9AA3B2", sw=1.0):
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"/>')


def section(y, h, title, ids, kind="gray"):
    box(30, y, W - 60, h, kind, 12, dash=True, sw=1.2)
    text(48, y + 28, title, 17, "start", "bold")
    text(W - 48, y + 28, ids, 11.5, "end", color=MUTED)


def bx(b):
    return X0 + b * CW


def green(v):
    a = max(0.08, min(1.0, v / 2.6))
    return f'rgba(62,154,92,{a:.2f})'


text(W / 2, 44, "MSA2 稀疏注意力：生成一个 token 时，到底读了哪些历史、花了多少", 26, "middle", "bold")
text(W / 2, 72, "Index Branch 按块打分挑块 → Main Branch 只在选中 token 上做精确 softmax · 128 个 query 头共用一次选块和一次读取", 13, "middle", color=MUTED)

# ---------------- ① 场景：选哪些块 ----------------
Y1 = 96
section(Y1, 370, "① 一个例子：上下文已有 1,048,576 个 token，模型正在写 “cfg = parse_config(”", "MSA2-01 · PT-04")
BX, BW = 90, 1020
BY = Y1 + 150


def pos(t):
    return BX + BW * t / 1_048_576


regions = [(0, 6_000, "#FBDDE6", "系统提示"), (6_000, 900_000, "#E8EEF6", "代码仓库（几千个文件）"),
           (900_000, 1_000_000, "#EEF7F0", "对话与工具输出"), (1_000_000, 1_048_576, "#FFF4C2", "最近几轮")]
for a, b, c, name in regions:
    rect(pos(a), BY, pos(b) - pos(a), 34, c, "#8A94A6", 0.8)
    if b - a > 400_000:
        text((pos(a) + pos(b)) / 2, BY + 22, name, 12, "middle", color=MUTED)
text(pos(950_000), BY + 22, "对话/工具", 11, "middle", color=MUTED)
rng = random.Random(7)
picks = sorted(rng.sample(range(0, 65_536), 116))
key = [(0, "sink：系统提示开头", "#1F6B3A"), (7_520, "def parse_config(path):", DARK),
       (32_000, "config.yaml: db_host: 10.0.0.5", DARK), (61_900, "Traceback … KeyError: 'db_host'", DARK),
       (65_535, "local：当前所在块", "#1F6B3A")]
for b in picks:
    rect(pos(b * 16), BY - 10, 1.4, 54, "#F59E42")
SY = BY - 22
pts = []
for k in range(0, 1021, 3):
    t = k / 1020 * 1_048_576
    v = 0.25 + 0.2 * math.sin(k * 0.7) ** 2
    for kb, *_ in key[1:4]:
        v += 2.6 * math.exp(-((t - kb * 16) / 6000) ** 2)
    pts.append(f"{BX + k},{SY - 18 * v}")
out.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{GREEN}" stroke-width="1.6"/>')
text(BX, SY - 66, "Index Branch 给 65,536 个块打的分（绿线）", 12, "start", "bold", color=GREEN)
for i, (b, label, c) in enumerate(key):
    x = pos(b * 16)
    rect(x - 1.5, BY - 12, 3.5, 58, c)
    row = 0 if 0 < i < 4 else 1
    ly_ = BY + 96 + row * 46
    w = 13 * len(label) * (0.56 if label.isascii() else 0.9) + 24
    bx_ = min(max(x - w / 2, BX), BX + BW - w)
    line(x, BY + 46, x, ly_ - 18, c, 1.2)
    rect(bx_, ly_ - 18, w, 26, "#FFFFFF", c, 1.3, 5)
    text(bx_ + w / 2, ly_ - 1, label, 12, "middle", "bold", color=c)
text(BX + BW / 2, Y1 + 346, "橙色细线 = 被选中的 128 个块（每块 16 token）：一共 2,048 个 token，只占上下文的 0.2%；首块（sink）和当前块（local）必选", 12.5, "middle", "bold")

# ---------------- ② GPU 里的四步 ----------------
Y2a = Y1 + 390
section(Y2a, 530, "② 在 GPU 里：这一层这一步只读 32 MiB 索引 + 0.5 MiB KV，全注意力要读 256 MiB", "MSA2-01")
HX, HY, HW, HH = 60, Y2a + 60, 520, 450
box(HX, HY, HW, HH, "gray", 10)
text(HX + 16, HY + 26, "HBM（显存）", 15, "start", "bold")
text(HX + 16, HY + 46, "这一层缓存的全部历史", 11.5, color=MUTED)
text(HX + 16, HY + 86, "Index key cache：每 16 token 4 个压缩 key × 128 维", 12.5, "start", "bold", color=GREEN)
for k in range(64):
    rect(HX + 16 + k * 7.6, HY + 96, 6.4, 18, "#B7E1C2", GREEN, 0.5)
text(HX + 16, HY + 132, "1M × 32 B = 32 MiB / 层", 12, color=GREEN)
text(HX + 16, HY + 186, "Main KV cache c_{j}：每 token 256 B（FP8）", 12.5, "start", "bold", color=DARK)
selb = {3, 11, 12, 20, 29, 35, 44, 51, 58, 63, 70, 77, 89, 95}
for k in range(96):
    r, c = divmod(k, 32)
    fill = "#F59E42" if k in selb else "#FDEBD3"
    rect(HX + 16 + c * 15.2, HY + 196 + r * 22, 13.4, 19, fill, ORANGE, 0.6)
text(HX + 16, HY + 280, "1M × 256 B = 256 MiB / 层（× 68 层 = 17 GiB）", 12, color=DARK)
text(HX + 16, HY + 300, "每格 = 1 块 = 16 × 256 B = 4 KiB；深橙 = 被选中的块", 11, color=MUTED)
text(HX + 16, HY + 350, "全注意力：每生成 1 个 token，每层要把这 256 MiB 全读一遍。", 12.5, "start", "bold", color=RED)
text(HX + 16, HY + 372, "MSA2：只读 32 MiB 索引 + 512 KiB 选中块。", 12.5, "start", "bold", color=GREEN)

GX, GW = 700, 440
box(GX, HY, GW, HH, "ffn", 10)
text(GX + 16, HY + 26, "SM（计算单元）", 15, "start", "bold")
text(GX + 16, HY + 46, "片上 SRAM + Tensor Core", 11.5, color=MUTED)
def mm(x, y, w, h, kind, name, rl, cl):
    grid(x, y, w, h, kind, 3, 3)
    text(x + w / 2, y + h / 2 + 4, name, 10.5, "middle", "bold")
    text(x - 4, y + h / 2, rl, 8.5, "middle", color=MUTED, rotate=-90)
    text(x + w / 2, y + h + 10, cl, 8.5, "middle", color=MUTED)


def op(x, y, s_):
    text(x, y, s_, 13, "middle", "bold")


SX = GX + 30
for y, name, right in [(HY + 70, "❶ 打分", "1.07 GFLOP"), (HY + 165, "❷ TopK", "256 B 的块 ID"),
                       (HY + 260, "❸ gather", "只读 512 KiB"), (HY + 355, "❹ 精确注意力", "235 MFLOP")]:
    rect(GX + 16, y, GW - 32, 78, "#FFFFFF", "#3F86CC", 1.2, 8)
    text(GX + 28, y + 17, name, 12.5, "start", "bold")
    text(GX + GW - 28, y + 17, right, 12, "end", "bold", color=DARK)
y = HY + 70
mm(SX, y + 34, 24, 12, "idx", "", "16", "128")
text(SX + 12, y + 30, "q^{I}", 10, "middle", "bold")
op(SX + 36, y + 44, "·")
mm(SX + 48, y + 28, 112, 24, "idx", "k^{c} ᵀ", "128", "262,144 个压缩 key")
op(SX + 172, y + 44, "=")
mm(SX + 184, y + 34, 112, 12, "idx", "", "16", "16 头 × 262,144 分")
arrow(SX + 300, y + 40, SX + 322, y + 40, "#4B5563", 1.1)
text(SX + 311, y + 33, "max", 9, "middle", color=MUTED)
for k in range(12):
    rect(SX + 326 + k * 5, y + 35, 4.4, 10, green(0.4 + 2.0 * (k in (3, 8))), GREEN, 0.3)
text(SX + 356, y + 58, "65,536 块分", 9, "middle", color=MUTED)
y = HY + 165
rr = random.Random(3)
for k in range(64):
    hot = k in (5, 22, 37, 51)
    rect(SX + k * 5.2, y + 30, 4.6, 14, "#F59E42" if hot else green(rr.random() * 0.9), "#C2410C" if hot else GREEN, 0.3)
text(SX + 166, y + 58, "65,536 个块分（画 64 个）→ 选最高的 128 个 + sink + local", 9.5, "middle", color=MUTED)
arrow(SX + 338, y + 37, SX + 356, y + 37, "#4B5563", 1.1)
text(SX + 380, y + 41, "ID", 11, "middle", "bold", color=DARK)
y = HY + 260
for k in range(128):
    r_, c_ = divmod(k, 32)
    rect(SX + c_ * 6.4, y + 28 + r_ * 6.4, 5.4, 5.4, "#F59E42", "#C2410C", 0.3)
text(SX + 102, y + 66, "128 块，每块 16 token × 256 B = 4 KiB", 9.5, "middle", color=MUTED)
arrow(SX + 214, y + 40, SX + 240, y + 40, "#4B5563", 1.1)
rect(SX + 246, y + 26, 130, 30, "#DCEBFA", "#3F86CC", 1, 4)
text(SX + 311, y + 45, "SRAM：2,048 个 c_{j}", 10.5, "middle", "bold")
text(SX + 311, y + 68, "128 个头都读这一份", 9.5, "middle", color=MUTED)
y = HY + 355
mm(SX, y + 32, 24, 18, "attn", "q", "128", "256")
op(SX + 34, y + 46, "·")
mm(SX + 44, y + 30, 70, 22, "attn", "Kᵀ", "256", "2,048")
arrow(SX + 116, y + 41, SX + 131, y + 41, "#4B5563", 1.1)
mm(SX + 142, y + 32, 66, 18, "attn", "S", "128", "2,048")
text(SX + 173, y + 28, "softmax", 9, "middle", color=MUTED)
op(SX + 218, y + 46, "·")
mm(SX + 230, y + 26, 22, 34, "attn", "V", "2,048", "192")
op(SX + 264, y + 46, "=")
mm(SX + 278, y + 32, 22, 18, "attn", "O", "128", "192")
text(SX + 340, y + 46, "精确 softmax", 10, "middle", color=MUTED)
for y0, y1 in ((HY + 148, HY + 165), (HY + 243, HY + 260), (HY + 338, HY + 355)):
    arrow(GX + GW / 2, y0, GX + GW / 2, y1 - 1)
path(f"M{HX + HW} {HY + 105} C {HX + HW + 60} {HY + 105}, {GX - 60} {HY + 100}, {GX + 14} {HY + 100}", GREEN, 2.6)
text((HX + HW + GX) / 2, HY + 92, "读 32 MiB", 12.5, "middle", "bold", color=GREEN)
path(f"M{GX + 14} {HY + 210} C {GX - 50} {HY + 210}, {HX + HW + 40} {HY + 230}, {HX + HW - 20} {HY + 232}", "#4B5563", 1.4)
text((HX + HW + GX) / 2, HY + 206, "块 ID（256 B）", 12, "middle", color=MUTED)
path(f"M{HX + HW} {HY + 250} C {HX + HW + 60} {HY + 250}, {GX - 60} {HY + 295}, {GX + 14} {HY + 295}", ORANGE, 1.6)
text((HX + HW + GX) / 2, HY + 300, "只读 512 KiB", 12.5, "middle", "bold", color=DARK)

# ---------------- ③ 时间账 ----------------
Y3a = Y2a + 550
section(Y3a, 380, "③ 时间账：主 KV 少读 512 倍，时间大头从注意力变成了索引器", "MSA2-01")
text(48, Y3a + 52, "按 H100 SXM 估的理想下限（HBM 3.35 TB/s，BF16 989 TFLOPS；batch 1、一层、带宽和算力都打满）。只比相对大小，不是 M4 实测。", 11.5, color=MUTED)
TX, TW = 250, 860


def tx(us, scale=125):
    return TX + TW * us / scale


tr = Y3a + 80
for us in range(0, 126, 25):
    line(tx(us), tr, tx(us), tr + 120, "#E3E6EB", 1)
    text(tx(us), tr + 136, f"{us} µs", 10.5, "middle", color=MUTED)
text(48, tr + 30, "全注意力", 13.5, "start", "bold")
rect(tx(0), tr + 12, tx(80.1) - TX, 18, "#F4A3A0", RED, 0.8)
text(tx(80.1) + 6, tr + 26, "读 256 MiB：80 µs", 11.5, "start", "bold", color=RED)
rect(tx(0), tr + 34, tx(121.6) - TX, 18, "#FCD9B6", ORANGE, 0.8)
text(tx(121.6) - 6, tr + 48, "算 120 GFLOP：122 µs", 11.5, "end", "bold", color=DARK)
text(48, tr + 92, "MSA2", 13.5, "start", "bold")
segs = [(10.0, "#B7E1C2", GREEN), (1.1, "#7CC68F", GREEN), (0.16, "#F59E42", ORANGE), (0.24, "#E0893A", DARK)]
x = TX
for v, f, s in segs:
    rect(x, tr + 80, TW * v / 125, 18, f, s, 0.8)
    x += TW * v / 125
text(x + 8, tr + 94, "≈ 11.5 µs（约快 10 倍）", 12, "start", "bold")
ZX, ZY, ZW = 250, tr + 168, 860
text(48, ZY + 16, "放大 MSA2", 12.5, "start", "bold")
text(48, ZY + 34, "（0–12 µs）", 11, color=MUTED)
x = ZX
for (v, f, s), lab in zip(segs, ["❶ 读索引 32 MiB：10.0 µs", "❶ 打分 1.1 µs", "", ""]):
    w = ZW * v / 12
    rect(x, ZY, w, 28, f, s, 0.8)
    if w > 120:
        text(x + w / 2, ZY + 19, lab, 12, "middle", "bold")
    elif lab:
        text(x + w / 2, ZY + 46, lab, 11.5, "middle", "bold")
    x += w
text(x, ZY - 8, "❸ gather 0.16 µs · ❹ 注意力 0.24 µs", 11.5, "end", "bold", color=DARK)
text(ZX, ZY + 92, "索引器占约 96% →", 12.5, "start", "bold", color=GREEN)
chain = ["key 压缩 4×", "索引用 FP4", "提前两层算", "SSD 上靠它预取"]
cx_ = ZX + 150
for c in chain:
    w = 13 * len(c) + 24
    label_box(cx_ + w / 2, ZY + 74, w, 28, "idx", c, 12)
    cx_ += w + 22
    if c != chain[-1]:
        arrow(cx_ - 20, ZY + 88, cx_ - 4, ZY + 88)

# ---------------- ④ 块打分 ----------------
Y2 = Y3a + 400
section(Y2, 330, "④ 块打分为什么取 max：定义所在的块只有一处强命中", "MSA2-08")
heat = {
    "parse_config 定义块": [[2.6 if (h, w) == (5, 2) else 0.2 + 0.2 * ((h + w) % 3) / 2 for w in range(4)] for h in range(16)],
    "普通代码块": [[0.9 + 0.25 * ((h * 7 + w * 3) % 5) / 4 for w in range(4)] for h in range(16)],
    "无关日志块": [[0.15 + 0.25 * ((h * 3 + w) % 4) / 3 for w in range(4)] for h in range(16)],
}
hx = 90
res = []
for name, g in heat.items():
    hy = Y2 + 64
    text(hx + 86, hy - 8, name, 12.5, "middle", "bold")
    for h in range(16):
        for w in range(4):
            rect(hx + w * 15, hy + h * 11, 14, 10, green(g[h][w]), GREEN, 0.4)
    text(hx - 6, hy + 88, "16 个 index 头", 10.5, "middle", color=MUTED, rotate=-90)
    text(hx + 30, hy + 192, "块内 4 个压缩 key", 10.5, "middle", color=MUTED)
    rowmax = [max(r) for r in g]
    arrow(hx + 64, hy + 88, hx + 88, hy + 88, "#4B5563", 1.2)
    text(hx + 76, hy + 80, "max", 10, "middle", color=MUTED)
    for h in range(16):
        rect(hx + 92, hy + h * 11, 14, 10, green(rowmax[h]), GREEN, 0.4)
    arrow(hx + 110, hy + 88, hx + 134, hy + 88, "#4B5563", 1.2)
    text(hx + 122, hy + 80, "max", 10, "middle", color=MUTED)
    mval, mean = max(rowmax), sum(sum(r) for r in g) / 64
    res.append((name, mval, mean))
    rect(hx + 138, hy + 74, 34, 28, green(mval), GREEN, 1.2, 3)
    text(hx + 155, hy + 93, f"{mval:.1f}", 12, "middle", "bold")
    hx += 195
RX2 = 690
text(RX2, Y2 + 64, "只剩 1 个名额时，两种打分各选谁：", 13, "start", "bold")
for col, (title, idx) in enumerate([("max（M4）", 1), ("mean", 2)]):
    cx0 = RX2 + col * 240
    text(cx0, Y2 + 92, title, 13, "start", "bold", color=GREEN if idx == 1 else RED)
    for r, (name, mv, me) in enumerate(sorted(res, key=lambda t: -t[idx])):
        v = (mv, me)[idx - 1]
        win = r == 0
        text(cx0, Y2 + 114 + r * 44, f"{name} {v:.1f}", 11.5, "start", "bold" if win else "normal")
        rect(cx0, Y2 + 120 + r * 44, 12 + 70 * v, 16, green(v * 1.3), GREEN, 1.4 if win else 0.6, 3)
    ok = sorted(res, key=lambda t: -t[idx])[0][0].startswith("parse")
    text(cx0, Y2 + 240, "✓ 选中定义" if ok else "✗ 选了普通代码", 13, "start", "bold", color=GREEN if ok else RED)
text(RX2, Y2 + 276, "推理时只做 matmul + max，不算 exp（logsumexp 要算）", 12, color=MUTED)
text(RX2, Y2 + 296, "score(i,b) = max_{h} max_{W⊂B_b} ⟨q^{I}_{h,i}, k^{c}_{W}⟩ / √d_{I}", 12.5)

# ---------------- ③ 索引器训练 ----------------
Y3 = Y2 + 350
section(Y3, 300, "⑤ 索引器怎么学：主干 detach，KL 对齐组内 8 个 query 头", "MSA2-09")
ax, ay = 60, Y3 + 60
box(ax, ay, 470, 220, "attn", 10)
text(ax + 14, ay + 22, "Main Branch 的注意力（老师）", 13, "start", "bold")
text(ax + 14, ay + 40, "128 个 query 头分 16 组，每组 128/16 = 8 头对应 1 个 index 头", 11.5, color=MUTED)
for r in range(8):
    for c in range(24):
        v = 2.4 if c in (6, 7) and r % 3 != 2 else (1.4 if c in (15,) else 0.25 + 0.15 * ((r + c) % 3))
        rect(ax + 30 + c * 11, ay + 56 + r * 10, 10, 9, f'rgba(224,137,58,{min(1, v / 2.4):.2f})', ORANGE, 0.3)
text(ax + 20, ay + 96, "8 头", 10.5, "middle", color=MUTED, rotate=-90)
text(ax + 162, ay + 150, "选中 token 上的注意力 p（每行一个头）", 10.5, "middle", color=MUTED)
arrow(ax + 300, ay + 96, ax + 330, ay + 96)
text(ax + 315, ay + 88, "平均", 10, "middle", color=MUTED)
for c in range(6):
    v = [0.4, 2.4, 0.3, 1.0, 0.3, 0.4][c]
    rect(ax + 336 + c * 20, ay + 86, 19, 20, f'rgba(224,137,58,{v / 2.4:.2f})', ORANGE, 0.6)
text(ax + 396, ay + 124, "按压缩窗口求和 → P_{h}", 11, "middle")
text(ax + 396, ay + 142, "（目标分布）", 10.5, "middle", color=MUTED)
out.append(f'<line x1="{ax + 300}" y1="{ay + 178}" x2="{ax + 455}" y2="{ay + 178}" stroke="{RED}" stroke-width="2" stroke-dasharray="5 3"/>')
text(ax + 378, ay + 198, "✕ stop-gradient：梯度不回主干", 12, "middle", "bold", color=RED)

bxx = 640
box(bxx, ay, 500, 220, "idx", 10)
text(bxx + 14, ay + 22, "Index Branch（学生）", 13, "start", "bold")
for c in range(6):
    v = [0.5, 2.0, 0.4, 1.2, 0.5, 0.3][c]
    rect(bxx + 30 + c * 20, ay + 86, 19, 20, green(v), GREEN, 0.6)
text(bxx + 90, ay + 124, "Q_{h} = softmax_{W}(⟨q^{I}_{h}, k^{c}_{W}⟩/√d_{I})", 11.5, "middle")
text(bxx + 90, ay + 142, "（只在选中集合内）", 10.5, "middle", color=MUTED)
path(f"M{ax + 460} {ay + 96} C {ax + 540} {ay + 40}, {bxx - 60} {ay + 40}, {bxx + 26} {ay + 90}", GREEN, 1.6)
text(bxx - 30, ay + 44, "L_{I} = Σ_{h} KL( P_{h} ‖ Q_{h} )", 14, "middle", "bold")
RX = bxx + 235
TP, ST, MIX = [0.4, 2.4, 0.3, 1.0, 0.3, 0.4], [0.5, 2.0, 0.4, 1.2, 0.5, 0.3], [0.6, 1.3, 0.6, 1.0, 0.6, 0.5]
text(RX - 10, ay + 52, "为什么 detach：训练后老师 P 的形状（示意）", 11.5, "start", "bold")
for row, (lab, vals, col, note) in enumerate([("断开", TP, DARK, "不变，尖峰还在"),
                                              ("不断开", MIX, RED, "被拉平，迁就学生")]):
    yy = ay + 64 + row * 34
    text(RX + 30, yy + 15, lab, 11, "end", "bold", color=col)
    for c, v in enumerate(vals):
        rect(RX + 38 + c * 15, yy + 3, 14, 16, f'rgba(224,137,58,{v / 2.4:.2f})', ORANGE, 0.5)
    text(RX + 132, yy + 15, note, 10.5, color=col)
text(RX - 10, ay + 146, "盲区：梯度只流到被选中的块", 11.5, "start", "bold")
for c in range(16):
    sel = c in (0, 3, 9, 15)
    rect(RX + c * 16, ay + 158, 14, 14, "#F59E42" if sel else "#E5E7EB", "#C2410C" if sel else "#9CA3AF", 0.5)
    if sel:
        arrow(RX + c * 16 + 7, ay + 190, RX + c * 16 + 7, ay + 175, GREEN, 1.2)
text(RX + 130, ay + 204, "绿箭 = 有梯度；灰块没梯度，靠必选块 + 预热", 9.5, "middle", color=MUTED)

# ---------------- ④ 粒度 ----------------
Y4 = Y3 + 320
section(Y4, 410, "⑥ 选块粒度：同样的预算，块越小越能盖住分散的相关 token", "MSA2-05")
text(48, Y4 + 54, "小算例（第 02 课）：4,096 个 token、预算 512、4 根针散在相距几百 token 的 4 个块里，query 在末尾。", 12.5)
LX0, LW_ = 250, 880
needles = [700, 1500, 2300, 3100]


rng = random.Random(4)
DSA_PICKS = sorted(set(rng.randrange(0, 4096) for _ in range(300)) | set(rng.randrange(3600, 4096) for _ in range(260)))[:508]


def tok(t):
    return LX0 + LW_ * t / 4096


rows = [
    ("MSA v1  B_k=128", "4 块：sink + local + 2 个自由名额", [(0, 128), (3968, 4096), (640, 768), (2176, 2304)], "最多拿到 2 / 4 根针 → 必错"),
    ("MSA2  B_k=16", "32 块：sink + local + 30 个自由名额", [(0, 16), (4080, 4096), (688, 704), (1488, 1504), (2288, 2304), (3088, 3104)]
     + [(s, s + 16) for s in range(3840, 4080, 16)][:12] + [(s, s + 16) for s in (1024, 1760, 2560, 2816, 3360, 3520, 3600, 3680, 3760, 1200, 1900, 400, 2048, 3200)], "4 / 4，还剩名额给附近上下文"),
    ("DSA  B_k=1", "512 个单 token", [(t, t + 1) for t in needles + DSA_PICKS], "4 / 4，但读出来是几百段碎片"),
]
yy = Y4 + 84
for name, sub, segs, res in rows:
    text(48, yy + 14, name, 13, "start", "bold")
    text(48, yy + 32, sub, 11, color=MUTED)
    rect(LX0, yy, LW_, 26, "#FFFFFF", "#8A94A6", 1)
    for a, b in segs:
        rect(tok(a), yy + 1, max(0.6, tok(b) - tok(a)), 24, "#F59E42", "none")
    for t in needles:
        hit = any(a <= t < b for a, b in segs)
        out.append(f'<line x1="{tok(t)}" y1="{yy - 4}" x2="{tok(t)}" y2="{yy + 30}" stroke="{RED}" stroke-width="2.4"/>')
        text(tok(t), yy + 44, "✓" if hit else "✗", 12, "middle", "bold", color=GREEN if hit else RED)
    text(LX0 + LW_ + 8, yy + 18, "", 1)
    text(LX0 + LW_, yy - 8, res, 11.5, "end", "bold", color="#B45309")
    yy += 70
text(LX0, yy - 12, "红线 = 针（相关 token）；橙色 = 被选中的 token", 11, color=MUTED)
# 表
TY = yy + 2
cols = [("B_k", 48), ("1M 上下文时 k", 170), ("候选块数", 330), ("块 ID 位宽", 480), ("每块连续字节（FP8 c_j）", 620), ("一次 SSD 4 KiB 读", 860)]
data = [("1（DSA）", "2,048", "1,048,576", "20 bit", "256 B", "只用到 1/16"),
        ("16（MSA2）", "128", "65,536", "16 bit", "4 KiB", "正好一页"),
        ("128（MSA v1）", "16", "8,192", "13 bit", "32 KiB", "8 页，粗")]
rect(40, TY, W - 80, 24, "#F6F7F9", "#E3E6EB")
for (c, x) in cols:
    text(x, TY + 17, c, 12, "start", "bold")
for i, row in enumerate(data):
    y = TY + 24 + i * 24
    rect(40, y, W - 80, 24, "#FDEBD3" if i == 1 else "#FFFFFF", "#E3E6EB")
    for (c, x), v in zip(cols, row):
        text(x, y + 17, v, 12, "start", "bold" if i == 1 else "normal")

# ---------------- ⑤ 对比 ----------------
Y5 = Y4 + 430
section(Y5, 486, "⑦ 和前人比：query i 能看到哪些 token（每行预算相同：64 格里看 16 格，全注意力除外）", "MSA2-01 · MSA2-05")
N, CWX = 64, 7.6
SX = 290
lines = [
    ("全注意力", "Vaswani 2017", set(range(N)), "全看：1M 时每个 query 做 100 万次点积", None),
    ("滑动窗口", "Longformer 2020 / Mistral 2023", set(range(48, 64)), "远处全丢，只能靠逐层接力传", None),
    ("Sink + 窗口", "StreamingLLM 2023", {0, 1} | set(range(50, 64)), "开头 token 吸注意力 → M4 的 sink 块", None),
    ("NSA 三分支", "DeepSeek 2025", {0, 1, 2, 3} | set(range(24, 28)) | set(range(56, 64)), "三分支门控相加；M4 只留“选块 + 精确算”", "cmp"),
    ("DSA token 级", "DeepSeek-V3.2 2025", {3, 9, 14, 20, 21, 27, 33, 38, 41, 47, 52, 58, 60, 61, 62, 63}, "逐 token 选：准，但 20 bit 索引、读取碎", None),
    ("MSA v1 大块", "MiniMax，B_k=128", set(range(16, 24)) | set(range(56, 64)), "大块保算术强度，分散目标盖不住", None),
    ("MSA2（M4）", "B_k=16，k=128", {0, 1, 10, 11, 20, 21, 26, 27, 36, 37, 44, 45, 52, 53, 62, 63}, "小块 + sink + local，128 头共享选块", "m4"),
]
yy = Y5 + 56
for name, who, vis, note, tag in lines:
    bold = tag == "m4"
    if bold:
        rect(40, yy - 8, W - 80, 50, "#FFF7ED", ORANGE, 1.6, 8)
    text(48, yy + 12, name, 13.5, "start", "bold")
    text(48, yy + 30, who, 11, color=MUTED)
    for c in range(N):
        if tag == "cmp" and c not in vis:
            fill = "#FCE3C8"
        else:
            fill = "#F59E42" if c in vis else "#FFFFFF"
        rect(SX + c * CWX, yy, CWX - 1.5, 22, fill, "#C3C9D3", 0.5)
    if tag == "m4":
        for c in (0, 1, 62, 63):
            rect(SX + c * CWX, yy, CWX - 1.5, 22, "none", "#1F6B3A", 2.2)
    text(SX + N * CWX + 14, yy + 16, note, 12, "start", "bold" if bold else "normal")
    yy += 58
text(SX, yy - 2, "NSA 行的浅橙 = 压缩分支：全部历史都以压缩形式参与输出；M4 的压缩 key 只用来打分，不进输出。深绿框 = 必选块。", 11, color=MUTED)

# ---------------- 账本 ----------------
LY = Y5 + 506
out.append(f'<rect x="30" y="{LY}" width="{W - 60}" height="92" rx="10" fill="#FFFFFF" stroke="#9AA3B2" stroke-width="1.4"/>')
text(48, LY + 26, "账本", 14, "start", "bold")
text(48, LY + 50, "B_{k} = 16 · k = 128 · 每 query 2,048 token（24K 时 8.3%，1M 时 0.2%）· 1M 上下文 65,536 个候选块 = 16 bit 块 ID · 每块 16 × 256 B = 4 KiB", 12.5)
text(48, LY + 72, "Index Branch：H_{I} = 16 头 × d_{I} = 128，每块 4 个压缩 key · 1 个 index 头对齐 128 / 16 = 8 个 query 头 · 打分只用 matmul + max", 12.5)

save("m4-msa2-select.svg", W, H)

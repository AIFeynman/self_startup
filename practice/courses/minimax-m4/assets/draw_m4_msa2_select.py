"""画 MSA2 选块图（第 02 课用）：双分支、块打分、索引器训练、选块粒度、与前人做法的可见 token 对比。
数字来自课文与 spec/points.json（MSA2-01/05/08/09、PT-04）。运行后用 rsvg-convert -z 1.5 转 PNG。"""
import random

import m4_draw_kit as K
from m4_draw_kit import *  # noqa: F403

W, H = 1200, 2512
X0, CW, NB = 250, 28, 32
GREEN, ORANGE, RED = "#3E9A5C", "#E0893A", "#D92D20"


def rect(x, y, w, h, fill, stroke="none", sw=1.0, r=0, op=1.0):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" '
               f'stroke-width="{sw}" fill-opacity="{op}"/>')


def section(y, h, title, ids, kind="gray"):
    box(30, y, W - 60, h, kind, 12, dash=True, sw=1.2)
    text(48, y + 28, title, 17, "start", "bold")
    text(W - 48, y + 28, ids, 11.5, "end", color=MUTED)


def bx(b):
    return X0 + b * CW


def green(v):
    a = max(0.08, min(1.0, v / 2.6))
    return f'rgba(62,154,92,{a:.2f})'


text(W / 2, 44, "MSA2 稀疏注意力：每个 query 只看 2,048 个 token，看哪些？", 26, "middle", "bold")
text(W / 2, 72, "Index Branch 按块打分挑块 → Main Branch 只在选中 token 上做精确 softmax · 128 个 query 头共用一次选块和一次读取", 13, "middle", color=MUTED)

# ---------------- ① 双分支 ----------------
Y1 = 96
section(Y1, 680, "① 双分支：先挑块，再精确算", "MSA2-01 · PT-04")
SEL = {4, 9, 12, 17, 22, 26}
FORCE = {0, NB - 1}
score = [0.6, 0.3, 0.5, 0.4, 2.1, 0.2, 0.6, 0.3, 0.4, 1.9, 0.5, 0.3, 2.4, 0.6, 0.2, 0.4,
         0.5, 1.7, 0.3, 0.2, 0.6, 0.4, 1.8, 0.5, 0.3, 0.6, 2.0, 0.4, 0.3, 0.5, 0.7, 0.9]

ry = Y1 + 70
text(48, ry + 17, "因果上下文", 14, "start", "bold")
text(48, ry + 35, "每格 = 1 块 = 16 token", 11.5, color=MUTED)
for b in range(NB):
    rect(bx(b), ry, CW - 3, 26, "#FFFFFF", "#8A94A6", 1.1, 2)
    for t in range(1, 4):
        out.append(f'<line x1="{bx(b) + t * (CW - 3) / 4}" y1="{ry + 18}" x2="{bx(b) + t * (CW - 3) / 4}" y2="{ry + 26}" stroke="#C3C9D3" stroke-width="0.8"/>')
text(bx(0) + 12, ry - 6, "块 0", 10.5, "middle", color=MUTED)
text(bx(NB - 1) + 12, ry - 6, "query i 所在块", 10.5, "middle", color=MUTED)
text(bx(16), ry - 6, "1M 上下文共 65,536 块，这里画 32 块", 10.5, "middle", color=MUTED)

# Index Branch band
IB = ry + 44
box(40, IB, W - 80, 226, "idx", 10)
text(56, IB + 24, "Index Branch", 15, "start", "bold")
text(56, IB + 44, "只打分、不做注意力", 11.5, color=MUTED)
text(56, IB + 76, "压缩 index key k^{c}", 12.5, "start", "bold")
text(56, IB + 93, "每块 4 个 × d_{I}=128", 11, color=MUTED)
for b in range(NB):
    for w in range(4):
        rect(bx(b) + 1 + w * 6, IB + 70, 5, 14, "#B7E1C2", GREEN, 0.7)
text(56, IB + 126, "块分数 score(i, b)", 12.5, "start", "bold")
text(56, IB + 143, "q^{I}_{i}：16 头 × 128，见 ②", 11, color=MUTED)
for b in range(NB):
    rect(bx(b), IB + 112, CW - 3, 26, green(score[b]), GREEN, 0.8, 2)
    text(bx(b) + 12.5, IB + 129, f"{score[b]:.1f}", 9.5, "middle")
text(56, IB + 176, "TopK 选 k 块", 12.5, "start", "bold")
text(56, IB + 192, "+ 两个必选块", 11, color=MUTED)
for b in range(NB):
    if b in SEL:
        rect(bx(b), IB + 160, CW - 3, 26, "#F59E42", "#C2410C", 1.2, 3)
    elif b in FORCE:
        rect(bx(b), IB + 160, CW - 3, 26, "#F59E42", "#1F6B3A", 3.0, 3)
    else:
        rect(bx(b), IB + 160, CW - 3, 26, "#FFFFFF", "#C3C9D3", 0.8, 3)
for b in range(NB):
    arrow(bx(b) + 12.5, IB + 140, bx(b) + 12.5, IB + 158, "#9AA3B2", 0.8) if b in SEL else None
text(bx(0) + 12, IB + 212, "sink", 11, "middle", "bold", color="#1F6B3A")
text(bx(NB - 1) + 12, IB + 212, "local", 11, "middle", "bold", color="#1F6B3A")
text(bx(14), IB + 212, "橙 = 选中；深绿粗框 = 必选（首块 sink + query 所在的 local 块）；M4：k = 128 块 × 16 = 2,048 token", 11.5, "middle")

# gather
GY = IB + 246
rect(X0, GY, NB * CW - 3, 30, "#FFFFFF", ORANGE, 1.4, 6)
text(X0 + (NB * CW) / 2, GY + 20, "gather：按块 ID 取出选中 token 的 c_{j}（FP8，每 token 256 B，每块正好 4 KiB）—— 一次读取，128 个头共用", 12.5, "middle")
for b in sorted(SEL | FORCE):
    arrow(bx(b) + 12.5, IB + 188, bx(b) + 12.5, GY - 2, ORANGE, 1.1)

# Main Branch band
MB = GY + 46
box(40, MB, W - 80, 268, "attn", 10)
text(56, MB + 24, "Main Branch", 15, "start", "bold")
text(56, MB + 44, "标准注意力，只是 key 变少", 11.5, color=MUTED)
K.S = 14
mx, my = 300, MB + 70
w1, h1 = matrix(mx, my, 128, 256, "attn", "q", "H_{q}=128", "256")
text(mx + w1 + 14, my + h1 / 2 + 5, "×", 18, "middle")
w2, h2 = matrix(mx + w1 + 32, my, 256, 2048, "attn", "K^{T}", "256", "2,048")
text(mx + w1 + 32 + w2 + 22, my + h2 / 2 + 5, "→", 18, "middle")
x3 = mx + w1 + w2 + 84
w3, h3 = matrix(x3, my, 128, 2048, "attn", "S", "128", "2,048")
text(x3 + w3 / 2, my - 10, "softmax(·/√256)", 11.5, "middle", color=MUTED)
text(x3 + w3 + 14, my + h3 / 2 + 5, "×", 18, "middle")
x4 = x3 + w3 + 32
w4, h4 = matrix(x4, my, 2048, 192, "attn", "V", "2,048", "192")
text(x4 + w4 + 14, my + h4 / 2 + 5, "=", 18, "middle")
x5 = x4 + w4 + 32
w5, h5 = matrix(x5, my, 128, 192, "attn", "O", "128", "192")
K.S = 8
text(x5 + w5 + 20, my + 14, "K、V 都来自同一个 c_{j}（见 A2）", 12, color=MUTED)
text(x5 + w5 + 20, my + 34, "V 只取 192 个不旋转的维度", 12, color=MUTED)
text(270, MB + 206, "o_{h,i} = Σ_{j∈S_i} softmax_{j}( q_{h,i}·k_{j} / √d_{h} ) v_{j}，  S_{i} = 选中块里 j ≤ i 的 token", 14)
text(270, MB + 232, "选中 token 上是精确 softmax：误差只来自“漏选”，不来自近似。", 13, "start", "bold", color="#B45309")
text(270, MB + 254, "从 24K 预训练第一步就这样训（PT-04）：24K 时看 8.3% 的 token，1M 时只看 0.2%。", 12.5, color=MUTED)

# ---------------- ② 块打分 ----------------
Y2 = Y1 + 700
section(Y2, 330, "② 块打分：两层 max（推理只做 matmul 和 max，不算 exp）", "MSA2-08")
heat = {
    "块 4：处处中等": [[0.9 + 0.25 * ((h * 7 + w * 3) % 5) / 4 for w in range(4)] for h in range(16)],
    "块 12：一处强命中": [[2.6 if (h, w) == (5, 2) else 0.2 + 0.2 * ((h + w) % 3) / 2 for w in range(4)] for h in range(16)],
    "块 20：都很弱": [[0.15 + 0.25 * ((h * 3 + w) % 4) / 3 for w in range(4)] for h in range(16)],
}
hx = 60
for name, g in heat.items():
    hy = Y2 + 64
    text(hx + 30, hy - 8, name, 12.5, "middle", "bold")
    for h in range(16):
        for w in range(4):
            rect(hx + w * 15, hy + h * 11, 14, 10, green(g[h][w]), GREEN, 0.4)
    text(hx - 6, hy + 88, "16 个 index 头", 10.5, "middle", color=MUTED, rotate=-90)
    text(hx + 30, hy + 192, "4 个压缩 key", 10.5, "middle", color=MUTED)
    rowmax = [max(r) for r in g]
    arrow(hx + 64, hy + 88, hx + 88, hy + 88, "#4B5563", 1.2)
    text(hx + 76, hy + 80, "max", 10, "middle", color=MUTED)
    for h in range(16):
        rect(hx + 92, hy + h * 11, 14, 10, green(rowmax[h]), GREEN, 0.4)
    arrow(hx + 110, hy + 88, hx + 134, hy + 88, "#4B5563", 1.2)
    text(hx + 122, hy + 80, "max", 10, "middle", color=MUTED)
    mval = max(rowmax)
    mean = sum(sum(r) for r in g) / 64
    rect(hx + 138, hy + 74, 34, 28, green(mval), GREEN, 1.2, 3)
    text(hx + 155, hy + 93, f"{mval:.1f}", 12, "middle", "bold")
    text(hx + 155, hy + 122, f"mean {mean:.1f}", 10.5, "middle", color=MUTED)
    hx += 215
FX = 700
text(FX, Y2 + 70, "score(i,b) = max_{h≤16} max_{W⊂B_b} ⟨q^{I}_{h,i}, k^{c}_{W}⟩ / √d_{I}", 14.5)
text(FX, Y2 + 96, "A_{i} = TopK_{b}( score(i,b), k = 128 ) ∪ { sink 块, local 块 }", 14.5)
text(FX, Y2 + 136, "为什么用 max 不用 mean？", 13, "start", "bold")
text(FX, Y2 + 158, "按 max，块 12 得分最高（2.6）；按 mean，它只有 0.3，远远排在块 4（1.0）后面——", 12.5)
text(FX, Y2 + 178, "一根“针”被 63 个普通格子平均掉了。检索要的正是稀有的强信号。", 12.5)
text(FX, Y2 + 210, "为什么不用 logsumexp？", 13, "start", "bold")
text(FX, Y2 + 232, "训练时和 max 差不多，但推理要算 exp，长上下文里很贵。", 12.5)
text(FX, Y2 + 264, "为什么要必选块？", 13, "start", "bold")
text(FX, Y2 + 286, "sink 承接“无处可去”的注意力；local 保住语法和短程依赖，", 12.5)
text(FX, Y2 + 306, "索引器只需专心找远处的东西。", 12.5)

# ---------------- ③ 索引器训练 ----------------
Y3 = Y2 + 350
section(Y3, 300, "③ 索引器怎么学：主干 detach，KL 对齐组内 8 个 query 头", "MSA2-09")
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
text(ax + 396, ay + 124, "按压缩窗口求和 → p̄_{h}", 11, "middle")
text(ax + 396, ay + 142, "（目标分布）", 10.5, "middle", color=MUTED)
out.append(f'<line x1="{ax + 300}" y1="{ay + 178}" x2="{ax + 455}" y2="{ay + 178}" stroke="{RED}" stroke-width="2" stroke-dasharray="5 3"/>')
text(ax + 378, ay + 198, "✕ stop-gradient：梯度不回主干", 12, "middle", "bold", color=RED)

bxx = 640
box(bxx, ay, 500, 220, "idx", 10)
text(bxx + 14, ay + 22, "Index Branch（学生）", 13, "start", "bold")
for c in range(6):
    v = [0.5, 2.0, 0.4, 1.2, 0.5, 0.3][c]
    rect(bxx + 30 + c * 20, ay + 86, 19, 20, green(v), GREEN, 0.6)
text(bxx + 90, ay + 124, "softmax_{W}(⟨q^{I}_{h}, k^{c}_{W}⟩/√d_{I})", 11.5, "middle")
text(bxx + 90, ay + 142, "（只在选中集合内）", 10.5, "middle", color=MUTED)
path(f"M{ax + 460} {ay + 96} C {ax + 540} {ay + 40}, {bxx - 60} {ay + 40}, {bxx + 26} {ay + 90}", GREEN, 1.6)
text(bxx - 30, ay + 44, "L_{I} = Σ_{h} KL( p̄_{h} ‖ q_{h} )", 14, "middle", "bold")
text(bxx + 190, ay + 70, "为什么 detach：", 12.5, "start", "bold")
text(bxx + 190, ay + 90, "不断开时，主干会为了“好被预测”", 12)
text(bxx + 190, ay + 108, "改变自己的注意力——老师向学生妥协。", 12)
text(bxx + 190, ay + 140, "盲区：", 12.5, "start", "bold")
text(bxx + 190, ay + 160, "KL 只在选中集合内算，从没被选中的", 12)
text(bxx + 190, ay + 178, "块拿不到梯度；初期靠必选块和全注意", 12)
text(bxx + 190, ay + 196, "力预热让它见到更多块。", 12)

# ---------------- ④ 粒度 ----------------
Y4 = Y3 + 320
section(Y4, 410, "④ 选块粒度：同样的预算，块越小越能盖住分散的相关 token", "MSA2-05")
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
section(Y5, 486, "⑤ 和前人比：query i 能看到哪些 token（每行预算相同：64 格里看 16 格，全注意力除外）", "MSA2-01 · MSA2-05")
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

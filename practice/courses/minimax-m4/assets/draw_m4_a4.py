"""A4 压缩索引器与 2 层前瞻（第 03 课）：索引器怎么算、形状多大、key 怎么压 4×、第 n 层的选块怎么在第 n−2 层算好。
数字来自 spec/points.json（MSA2-06/07/10、MFK-04/05/09）与第 03 课课文；时间线里的 ms 是课文小算例的假设值。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, INK, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

D, HQ, DH, HI, DI, DR = 7168, 128, 256, 16, 128, 64
N, BK, K = 1_048_576, 16, 128
w_iq, w_ik = D * HI * DI, D * DI
w_q, w_kv, w_o = D * HQ * DH, D * DH, HQ * DH * D
idx_p = w_iq + w_ik
score_nopool = 2 * HI * DI * N
score_pool = score_nopool / 4
main_flop = 0.235e9

kk = [(0.2, 0.1), (0.1, 0.3), (1.8, 1.2), (0.0, 0.2)]
qhat, qi = (2.0, 1.0), (1.0, 1.0)
sc = [(qhat[0] * a + qhat[1] * b) / math.sqrt(2) for a, b in kk]
ex = [math.exp(s) for s in sc]
wj = [e / sum(ex) for e in ex]
kbar = tuple(sum(w * k[d] for w, k in zip(wj, kk)) for d in range(2))
kmean = tuple(sum(k[d] for k in kk) / 4 for d in range(2))


def dotq(k):
    return (qi[0] * k[0] + qi[1] * k[1]) / math.sqrt(2)


s_needle, s_learn, s_mean = dotq(kk[2]), dotq(kbar), dotq(kmean)

W_, H_ = 1200, 3190
f = Fig(W_, H_, "压缩索引器与 2 层前瞻：索引分支怎么便宜，又怎么提前两层报出要读的块",
        "例子：M4 第 30 层，上下文 1M token，d = 7,168 · 16 个 index 头 × 128 维 · 4 key → 1 · 前瞻 m = 2")


def lbl(x, y, s, size=11, anchor="middle", weight="normal", color=MUTED):
    f.text(x, y, s, size, anchor, weight, color)


def dashed(d, color, sw=1.6):
    f.out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-dasharray="6 4"/>')


def green(v, vmax=1.0):
    return f"rgba(62,154,92,{max(0.08, min(1.0, v / vmax)):.2f})"


# ---------------- ① 怎么做 ----------------
Y = 96
y = f.section(Y, 720, "① 怎么做：第 28 层的残差进第 30 层自己的索引器，16 头打分、取 128 块，块 ID 提前两层送到", "MSA2-06 · MSA2-07 · MSA2-10")

# 层时间条
SY = y + 6
strip = [("第 28 层 Attn", "attn", 150), ("第 28 层 MoE", "ffn", 210), ("第 29 层 Attn", "attn", 150), ("第 29 层 MoE", "ffn", 210), ("第 30 层 Attn", "attn", 150)]
sx = 150
pos = {}
for name, kind, w in strip:
    f.box(sx, SY, w - 8, 34, kind, 6)
    f.text(sx + (w - 8) / 2, SY + 22, name, 12, "middle", "bold")
    pos[name] = (sx, sx + w - 8)
    sx += w
f.text(60, SY + 22, "主干", 13, "start", "bold")
tap = pos["第 28 层 Attn"][1] + 4
f.dot(tap, SY + 17, 5, RED, RED)
lbl(tap, SY - 6, "x'_{28}", 11.5, "middle", "bold", RED)
win0, win1 = pos["第 28 层 MoE"][0], pos["第 29 层 MoE"][1]
f.rect(win0, SY + 44, win1 - win0, 18, "#DFF3E4", GREEN, 1.2, 4)
f.text((win0 + win1) / 2, SY + 57, "调度窗口 = 2 个 MoE + 1 个 Attn：索引器打分 + 从 host/SSD 取块都藏在这里", 11.5, "middle", "bold", GREEN)
a30 = pos["第 30 层 Attn"]
f.text(a30[1] + 8, SY + 22, "← 块 ID 已到", 11, "start", "bold", DARK)
f.text(a30[1] + 8, SY + 38, "KV 已在 HBM", 11, "start", "bold", DARK)

# 主流程
cu, cl = y + 170, y + 330
f.path(f"M{tap} {SY + 22} V {y + 96} H 71 V {y + 160}", RED, 1.4)
f.out[-1] = f.out[-1].replace("/>", ' stroke-dasharray="5 3"/>')
f.text(tap + 8, y + 92, "✕ detach：梯度不回主干", 11, "start", "bold", RED)
f.rect(62, y + 180, 18, 140, *KIND["emb"], 1.4)
lbl(71, y + 174, "x'_{28}", 12.5, "middle", "bold", INK)
lbl(71, y + 336, "[7,168]", 10)
f.arrow(80, y + 250, 98, y + 250)
f.rect(100, y + 180, 26, 140, *KIND["norm"], 1.4)
f.text(113, y + 250, "RMSNorm_{30}", 11, "middle", "bold", rotate=-90)
f.arrow(126, y + 230, 158, cu)
f.arrow(126, y + 270, 158, cl)
f.trap(160, cu, 110, 110, 70, "idx", "W_{IQ}")
lbl(215, cu + 70, "7,168 → 16 × 128", 10.5)
f.arrow(272, cu, 292, cu)
hue = ["#3E9A5C", "#3F86CC", "#E0893A", "#7C5CC4", "#CC5B83", "#C9A227", "#0E7490", "#B45309"] * 2
for h in range(16):
    f.rect(296, cu - 35 + h * 4.4, 64, 4.0, hue[h], "#fff", 0.4)
lbl(328, cu - 42, "16 个 q^{I}_{h}", 11, "middle", "bold", INK)
lbl(328, cu + 50, "每头 128 维", 10)
f.arrow(362, cu, 382, cu)
f.trap(160, cl, 110, 110, 16, "idx", "")
f.text(205, cl + 5, "W_{IK}", 14, "middle", "bold")
lbl(230, cl - 64, "7,168 → 128（只 1 个头）", 10.5)
f.arrow(272, cl, 292, cl)
f.rect(296, cl - 4, 64, 8, "#B7E1C2", GREEN, 1)
lbl(328, cl - 12, "k^{I}_{j}", 11.5, "middle", "bold", INK)
lbl(328, cl + 22, "128 维", 10)
f.arrow(362, cl, 382, cl)
for cy_ in (cu, cl):
    f.rect(384, cy_ - 22, 62, 44, *KIND["norm"], 1.2, 4)
    f.text(415, cy_ - 4, "Norm", 11, "middle", "bold")
    f.text(415, cy_ + 12, "RoPE 64 维", 10, "middle")
f.arrow(448, cu, 478, cu)
f.grid(480, cu - 35, 64, 70, "idx", 4, 2, 32, 64)
lbl(512, cu - 42, "q^{I}：16 × 128", 11, "middle", "bold", INK)
lbl(512, cu + 50, "深色 = 转了的 64 维", 10)
f.arrow(448, cl, 478, cl)

# key cache & 池化
KX = 480
f.text(KX, cl - 48, "追加进 index key cache，按 4 个一窗池化", 11.5, "start", "bold", GREEN)
for t in range(16):
    v = 1.0 if t == 10 else 0.25 + 0.12 * ((t * 5) % 3)
    f.rect(KX + t * 15 + (t // 4) * 6, cl - 30, 13, 22, green(v), GREEN, 0.6)
lbl(KX + 128, cl + 4, "一个 16-token 块：16 个 k^{I}", 10)
for wdw in range(4):
    x0 = KX + wdw * 66
    f.line(x0 + 30, cl + 10, x0 + 30, cl + 30, GREEN, 1)
    f.rect(x0 + 20, cl + 32, 20, 22, green(0.9 if wdw == 2 else 0.4), GREEN, 1.2)
lbl(KX + 128, cl + 68, "4 个压缩 k^{c}（w_{j} = softmax(q_{p}ᵀk_{j}/√d_{I})）", 10.5, "middle", "normal", INK)
f.text(KX + 270, cl + 47, "q_{p}", 13, "start", "bold", PURPLE)
f.rect(KX + 284, cl + 36, 8, 16, "#ECE6FA", PURPLE, 1)

# 打分
RX = 800
f.line(RX - 18, y + 100, RX - 18, y + 470, "#D5DAE1", 1, dash=True)
f.text(RX, y + 112, "打分与选块（每个 query 一次）", 12.5, "start", "bold")
f.grid(RX, y + 132, 26, 30, "idx", 4, 1)
lbl(RX + 13, y + 176, "q^{I}", 10.5, "middle", "bold", INK)
f.text(RX + 38, y + 152, "·", 16, "middle", "bold")
f.grid(RX + 50, y + 136, 190, 22, "idx", 1, 8)
lbl(RX + 145, y + 176, "k^{c}ᵀ：262,144 个压缩 key", 10.5)
f.text(RX + 252, y + 152, "=", 14, "middle", "bold")
f.text(RX + 272, y + 145, "1.07", 12, "start", "bold", DARK)
f.text(RX + 272, y + 161, "GFLOP", 10.5, "start", "normal", DARK)
f.text(RX, y + 210, "对 16 头、块内 4 个 k^{c} 取 max → 65,536 个块分", 11, "start")
import random
rr = random.Random(5)
bs = [rr.random() * 0.5 for _ in range(48)]
hot = {4, 11, 19, 30, 41, 46}
for i in hot:
    bs[i] = 0.9 + rr.random() * 0.1
f.cells(RX, y + 220, bs, cw=6.4, ch=16, color=(62, 154, 92), hot=hot, gap=1)
f.arrow(RX + 150, y + 250, RX + 150, y + 268)
f.text(RX, y + 290, "TopK 128 + 首块 + 当前块", 11.5, "start", "bold", DARK)
for i in range(16):
    f.rect(RX + i * 10, y + 300, 8, 12, "#F59E42", "#C2410C", 0.5)
f.text(RX, y + 330, "128 × 16 bit = 256 B 块 ID", 11, "start", "bold", DARK)
f.path(f"M{RX + 160} {y + 306} H {RX + 330} V {SY + 46} H {(a30[0] + a30[1]) / 2} V {SY + 38}", DARK, 1.4)
f.arrow((a30[0] + a30[1]) / 2, SY + 44, (a30[0] + a30[1]) / 2, SY + 36, DARK, 1.4)
f.text(RX + 324, y + 210, "送到第 30 层", 11, "end", "bold", DARK)

# 反向
gy = y + 412
dashed(f"M{RX + 80} {y + 318} V {gy} H 215", GREEN)
f.arrow(215, gy, 215, cl + 50, GREEN, 1.4)
f.arrow(215, gy, 215, gy, GREEN, 1.0)
f.arrow(KX + 288, gy, KX + 288, cl + 56, GREEN, 1.4)
dashed(f"M 215 {gy} H 146 V {cu + 30}", GREEN)
f.arrow(146, cu + 30, 168, cu + 30, GREEN, 1.4)
f.text(RX + 340, gy + 20, "反向：KL（老师 = 第 30 层 Main Branch 组内 8 头的注意力）", 11.5, "end", "bold", GREEN)
f.text(240, gy + 40, "可训练：第 30 层自己的 W_{IQ}、W_{IK}、Norm、q_{p}（Main Branch 仍用 x_{30}）", 11.5, "start", "bold", GREEN)

# 数值例子
ty = y + 490
f.line(50, ty - 14, 1150, ty - 14, "#D5DAE1", 1, dash=True)
f.text(50, ty + 4, "数值例子（d_{I} = 2）：一个 4-key 窗口，第 3 个是要找的“针”", 12.5, "start", "bold")
vy = ty + 36
for j, k in enumerate(kk):
    xx = 70 + j * 74
    f.vec(xx, vy, list(k), kind="idx", cell=30, hot={0, 1} if j == 2 else ())
    lbl(xx + 30, vy - 6, f"k_{{{j + 1}}}", 11, "middle", "bold", INK)
lbl(220, vy + 48, "q_{p} = (2, 1)，每层一个、可学", 10.5, "middle", "normal", PURPLE)
f.arrow(370, vy + 15, 400, vy + 15, PURPLE, 1.3)
f.cells(404, vy, [w * 100 for w in wj], cw=40, ch=30, color=(124, 92, 196), vmax=100, gap=2, hot={2})
for j, w in enumerate(wj):
    f.text(424 + j * 42, vy + 20, f"{w:.2f}", 10.5, "middle", "bold", INK)
lbl(487, vy - 6, "w_{j}", 11, "middle", "bold", INK)
f.arrow(576, vy + 15, 600, vy + 15, PURPLE, 1.3)
f.vec(604, vy, [round(v, 2) for v in kbar], kind="idx", cell=34, hot={0, 1})
lbl(638, vy - 6, "k^{c}（M4）", 11, "middle", "bold", GREEN)
f.vec(604, vy + 46, [round(v, 2) for v in kmean], kind="gray", cell=34)
lbl(586, vy + 68, "均值", 11, "end", "bold", RED)
RX2 = 730
f.text(RX2, vy - 2, "index query q = (1, 1) 打分 q·k/√2：", 11.5, "start", "bold")
for r, (name, v, col) in enumerate([("针本身", s_needle, INK), ("k^{c}（M4）", s_learn, GREEN), ("均值", s_mean, RED)]):
    yy = vy + 12 + r * 26
    f.text(RX2 + 70, yy + 13, name, 11, "end", "bold", col)
    f.rect(RX2 + 78, yy, 120 * v, 18, col if col != INK else "#8A94A6", "none", 0, 3)
    f.text(RX2 + 84 + 120 * v, yy + 13, f"{v:.2f}（{v / s_needle * 100:.0f}%）", 11, "start", "bold", col)
f.text(50, vy + 112, f"q_{{p}} 和针对得上 → 针拿到 {wj[2]:.0%} 的权重，压缩后分数保住 {s_learn / s_needle:.0%}；均值把针稀释成 1/4，只剩 {s_mean / s_needle:.0%}", 11.5, "start", "bold", DARK)

# ---------------- ② 形状 ----------------
Y2 = Y + 740
y = f.section(Y2, 490, "② 形状：索引器参数只有主干注意力的 3%，但长上下文下它的打分是主干的 4.6 倍", "MSA2-06")
f.S = 9
mx = 70
items = [(D, HQ * DH, "attn", "W_{Q}", "7,168 → 128 × 256"), (D, DH, "attn", "W_{KV}", "7,168 → 256"),
         (D, HI * DI, "idx", "W_{IQ}", "7,168 → 16 × 128"), (D, DI, "idx", "W_{IK}", "7,168 → 128")]
for rows, cols, kind, name, sub in items:
    w, h = f.matrix(mx, y + 30, rows, cols, kind, name, left="7,168", bottom=f"{cols:,}")
    lbl(mx + w / 2, y + 30 + h + 30, sub, 10.5)
    mx += w + 46
lbl(70, y + 160, "矩阵块按维度对数比例画；橙 = 主干，绿 = 索引器", 10.5, "start")
PX = 500
f.text(PX, y + 20, "每层参数（线性刻度）", 12.5, "start", "bold")
prow = [("W_{Q}", w_q, ORANGE), ("W_{O}", w_o, ORANGE), ("W_{KV}", w_kv, ORANGE), ("索引器 W_{IQ}+W_{IK}", idx_p, GREEN)]
for r, (name, v, col) in enumerate(prow):
    yy = y + 32 + r * 26
    f.text(PX + 150, yy + 14, name, 11.5, "end", "bold", col if col == GREEN else INK)
    f.rect(PX + 158, yy, max(2, 430 * v / w_q), 18, col, "none", 0, 3)
    f.text(PX + 164 + 430 * v / w_q, yy + 14, f"{v / 1e6:.1f}M", 11, "start", "bold", col)
f.text(PX, y + 154, f"索引器 {idx_p / 1e6:.1f}M = 注意力层权重的 {idx_p / (w_q + w_o + w_kv + idx_p):.1%}", 11.5, "start", "bold", GREEN)

# 头的对应
f.text(PX, y + 184, "1M 上下文每个 query：", 11.5, "start", "bold")
for r, (name, v, col) in enumerate([("索引打分（已压缩）", 1.07, GREEN), ("Main 注意力 2,048 token", 0.235, ORANGE)]):
    yy = y + 194 + r * 24
    f.rect(PX + 158, yy, 300 * v / 1.07, 16, col, "none", 0, 3)
    f.text(PX + 150, yy + 12, name, 11, "end", "bold")
    f.text(PX + 164 + 300 * v / 1.07, yy + 12, f"{v} GFLOP", 11, "start", "bold", col)
HY = y + 280
f.text(70, HY, "16 个 index 头各管一组 8 个 query 头；1 个 index key 头被 16 个 index 头共用", 12.5, "start", "bold")
for g in range(16):
    for t in range(8):
        f.dot(80 + (g * 8 + t) * 6.4, HY + 24, 2.6, hue[g], hue[g], 0.5)
    cx = 80 + g * 8 * 6.4 + 3.5 * 6.4
    f.line(80 + g * 8 * 6.4 - 1, HY + 32, cx, HY + 62, hue[g], 0.9)
    f.line(80 + (g * 8 + 7) * 6.4 + 1, HY + 32, cx, HY + 62, hue[g], 0.9)
    f.dot(cx, HY + 68, 5.5, hue[g], hue[g])
    f.line(cx, HY + 74, 80 + 64 * 6.4, HY + 112, hue[g], 0.8)
f.rect(80 + 64 * 6.4 - 16, HY + 110, 32, 12, "#B7E1C2", GREEN, 1.2)
lbl(80 + 128 * 6.4 + 14, HY + 28, "128 个 Main query 头", 11, "start", "bold", INK)
lbl(80 + 128 * 6.4 + 14, HY + 72, "16 个 index 头", 11, "start", "bold", INK)
lbl(80 + 128 * 6.4 + 14, HY + 88, "各自 KL 对齐组内 8 头的平均", 10.5, "start")
lbl(80 + 64 * 6.4 + 26, HY + 120, "1 个 index key 头（每 token 只存这一份 128 维）", 10.5, "start")
f.text(80 + 128 * 6.4 + 14, HY + 116, "128 头共用一个块集合：", 11, "start", "bold", DARK)
f.text(80 + 128 * 6.4 + 14, HY + 132, "任一 index 头看重的块都能靠 max 入选", 11, "start", "bold", DARK)


# ---------------- ③ key 压缩 ----------------
Y3 = Y2 + 510
y = f.section(Y3, 530, "③ key 压缩：4 个 key 池化成 1 个，打分和 index cache 都降 4×，Main Branch 仍读原始 KV", "MSA2-07 · MFK-09")
f.text(60, y + 14, "同一个 16-token 块，三种做法下 index cache 里存什么（格子深浅 = 与针的相似度）", 12.5, "start", "bold")
rows3 = [("不压缩", "16 个 key", [0.25, 0.35, 0.2, 0.3, 0.3, 0.2, 0.35, 0.25, 0.3, 0.2, 1.0, 0.25, 0.3, 0.35, 0.2, 0.25], 16, None),
         ("均值池化（NSA 式）", "4 个 key，针被冲淡", [0.28, 0.28, 0.44, 0.28], 4, RED),
         ("q_{p} softmax 池化（M4）", "4 个 key，针保住", [0.28, 0.28, 0.9, 0.28], 4, GREEN)]
for r, (name, sub, vals, n, col) in enumerate(rows3):
    yy = y + 34 + r * 54
    f.text(60, yy + 16, name, 12.5, "start", "bold", col or INK)
    lbl(60, yy + 33, sub, 10.5, "start")
    if n == 16:
        for t, v in enumerate(vals):
            f.rect(240 + t * 24, yy, 22, 26, green(v), RED if t == 10 else GREEN, 1.6 if t == 10 else 0.6)
    else:
        for t, v in enumerate(vals):
            f.rect(240 + t * 96, yy, 92, 26, green(v), GREEN, 0.8)
            if t == 2:
                f.text(240 + t * 96 + 46, yy + 18, "针所在窗口", 10.5, "middle", "bold", col)
lbl(240 + 10 * 24 + 11, y + 26, "针", 11, "middle", "bold", RED)

LX = 680
f.text(LX, y + 14, "1M 上下文、一层、一个 query 的账", 12.5, "start", "bold")
ledger = [("index key 数", 1_048_576, 262_144, "{:,.0f}"), ("打分 GFLOP", score_nopool / 1e9, score_pool / 1e9, "{:.2f}")]
for r, (name, a, b, fmt) in enumerate(ledger):
    yy = y + 34 + r * 48
    f.text(LX + 96, yy + 14, name, 11.5, "end", "bold")
    f.rect(LX + 104, yy, 300, 16, "#C3C9D3", "none", 0, 3)
    f.text(LX + 410, yy + 12, fmt.format(a), 10.5, "start", "bold", MUTED)
    f.rect(LX + 104, yy + 19, 75, 16, GREEN, "none", 0, 3)
    f.text(LX + 185, yy + 31, fmt.format(b) + "（÷4）", 10.5, "start", "bold", GREEN)
yy = y + 34 + 2 * 48
f.text(LX + 96, yy + 14, "B/token/层", 11.5, "end", "bold")
for k, (lab, v, col) in enumerate([("FP16", 256, "#C3C9D3"), ("FP4", 72, BLUE), ("FP4 + 池化", 18, GREEN)]):
    f.rect(LX + 104, yy + k * 19, 300 * v / 256, 16, col, "none", 0, 3)
    f.text(LX + 110 + 300 * v / 256, yy + k * 19 + 12, f"{lab} {v} B", 10.5, "start", "bold", col if col != "#C3C9D3" else MUTED)
f.text(LX, yy + 80, "1M 时每层 index cache：256 MiB → 18 MiB，常驻 HBM", 11.5, "start", "bold", GREEN)
f.text(LX, yy + 98, "TopK 仍在 65,536 个原始块上选：候选数不变", 11, "start", "normal", MUTED)
f.text(LX, yy + 116, f"对照：Main Branch 只看 2,048 token ≈ 0.235 GFLOP，不压缩的索引是它的 {score_nopool / main_flop:.0f} 倍", 11, "start", "normal", MUTED)

# 跨文档反例
CY = y + 272
f.line(50, CY - 12, 1150, CY - 12, "#D5DAE1", 1, dash=True)
f.text(60, CY + 8, "池化窗口不跨文档：文档 B 从块内第 3 个 token 开始，第 1 根针就是它的开头", 12.5, "start", "bold")
docA, docB = "#E8EEF6", "#FBDDE6"
for r, (name, ok) in enumerate([("跨文档池化（反例）", False), ("文档内池化（M4）", True)]):
    yy = CY + 30 + r * 92
    f.text(60, yy + 30, name, 12.5, "start", "bold", GREEN if ok else RED)
    for t in range(8):
        isB = t >= 3
        f.rect(240 + t * 40, yy + 10, 36, 30, docB if isB else docA, "#8A94A6", 0.8)
        f.text(258 + t * 40, yy + 30, ("B" if isB else "A") + str(t if not isB else t - 3), 10.5, "middle", "bold")
    f.line(240 + 3 * 40 - 2, yy + 2, 240 + 3 * 40 - 2, yy + 48, RED, 2)
    f.rect(240, yy + 6, 158, 38, "none", PURPLE, 1.4, 6)
    f.rect(402, yy + 6, 158, 38, "none", PURPLE, 1.4, 6)
    if ok:
        f.rect(360, yy + 4, 40, 42, "none", GREEN, 2.2, 6)
        lbl(318, yy + 62, "窗口 1 只在 B 的 token 上做 softmax", 10.5, "middle", "normal", GREEN)
        ws = [0, 0, 0, 1.0]
    else:
        lbl(318, yy + 62, "窗口 1 = A 的 3 个 + B 的开头", 10.5, "middle", "normal", RED)
        ws = [0.25, 0.25, 0.25, 0.25]
    f.arrow(600, yy + 25, 640, yy + 25)
    f.cells(650, yy + 10, [w * 100 for w in ws], cw=44, ch=30, color=(124, 92, 196), vmax=100, gap=2, hot={3})
    for j, w in enumerate(ws):
        f.text(672 + j * 46, yy + 30, f"{w:.2f}", 10.5, "middle", "bold")
    lbl(742, yy + 56, "窗口 1 的权重（q_{p} 对 4 个打分相近时）", 10)
    f.verdict(850, yy + 30, ok, "代表 key 100% 来自文档 B" if ok else "代表 key 75% 来自文档 A，B 的标题被冲到 1/4", 12)

# ---------------- ④ 前瞻时间线 ----------------
Y4 = Y3 + 550
y = f.section(Y4, 640, "④ 前瞻：第 n 层的选块在第 n−2 层就开始算，取块藏进 2 个 MoE + 1 个 Attn 的时间里", "MSA2-10 · MFK-05")
LX0 = 60
f.text(LX0, y + 10, "68 层竖排（画出 0–5 层与最后 2 层）", 12.5, "start", "bold")
layers = [0, 1, 2, 3, 4, 5, None, 66, 67]
RH = 50
ly = {}
for r, n in enumerate(layers):
    yy = y + 26 + r * RH
    if n is None:
        f.text(LX0 + 150, yy + 22, "⋮  第 6–65 层同理", 12, "middle", "bold", MUTED)
        continue
    ly[n] = yy
    f.text(LX0 + 26, yy + 22, f"第 {n} 层", 11.5, "end", "bold")
    f.box(LX0 + 34, yy + 4, 70, 26, "attn", 5)
    f.text(LX0 + 69, yy + 22, "Attn", 11, "middle", "bold")
    f.box(LX0 + 120, yy + 4, 90, 26, "ffn", 5)
    f.text(LX0 + 165, yy + 22, "MoE", 11, "middle", "bold")
    f.dot(LX0 + 112, yy + 17, 3.5, RED, RED)
for n in (0, 1):
    f.text(LX0 + 290, ly[n] + 22, "不前瞻：用本层输入，在关键路径上", 11, "start", "bold", RED)
for n in (2, 3, 4, 5, 66, 67):
    src = n - 2
    lane = LX0 + 232 + (n % 2) * 18
    yo, yi = ly.get(src, 0) + 38 + (n % 2) * 4, ly[n] - 6 - (n % 2) * 4
    xd = LX0 + 112
    if src in ly:
        f.path(f"M{xd} {ly[src] + 21} V {yo} H {lane} V {yi} H {LX0 + 69} V {ly[n] + 2}", GREEN, 1.3)
    else:
        f.path(f"M{lane} {ly[66] - 44} V {yi} H {LX0 + 69} V {ly[n] + 2}", GREEN, 1.3)
    f.arrow(LX0 + 69, ly[n] - 2, LX0 + 69, ly[n] + 4, GREEN, 1.3)
f.text(LX0 + 290, ly[3] + 6, "绿线：x'_{n−2}（第 n−2 层 Attn 后）", 11, "start", "bold", GREEN)
f.text(LX0 + 290, ly[3] + 24, "→ RMSNorm_{n} + 第 n 层自己的索引器", 11, "start", "bold", GREEN)
f.text(LX0 + 290, ly[4] + 18, "红点 = Attn 后、MoE 前取出 x'", 11, "start", "normal", MUTED)
f.text(LX0 + 290, ly[66] + 6, "66 / 68 层前瞻；Main 仍用 x_{n}", 11, "start", "bold", INK)
f.text(LX0 + 290, ly[66] + 24, "专用索引 GPU：rank0 管全部 68 层索引", 11, "start", "normal", MUTED)

# 甘特
GX = 640
f.line(GX - 20, y + 10, GX - 20, y + 560, "#D5DAE1", 1, dash=True)
f.text(GX, y + 10, "每层时间（课文小算例的假设值）：Attn 0.3 ms · MoE 0.5 ms · 选块 + 取块 1.0 ms", 11.5, "start", "bold")
sc_ = 150
gt = y + 40
cases = []
for m in range(4):
    window = [0, 0.5, 0.5 + 0.3 + 0.5, 0.5 + 0.3 + 0.5 + 0.3 + 0.5][m]
    exposed = max(0.0, 1.0 - window)
    cases.append((m, window, exposed))
for m, window, exposed in cases:
    yy = gt + m * 128
    f.text(GX, yy + 14, f"m = {m}" + ("（M4）" if m == 2 else ""), 13, "start", "bold", GREEN if m == 2 else INK)
    seq = [("MoE", 0.5, "ffn"), ("Attn", 0.3, "attn"), ("MoE", 0.5, "ffn")][-(0 if m == 0 else (1 if m == 1 else 3)):] if m in (1, 2) else []
    if m == 3:
        seq = [("Attn", 0.3, "attn"), ("MoE", 0.5, "ffn"), ("Attn", 0.3, "attn"), ("MoE", 0.5, "ffn")]
    x = GX + 70
    span = sum(s[1] for s in seq)
    t0 = x
    for name, dur, kind in seq:
        f.box(x, yy + 24, dur * sc_ - 2, 22, kind, 3, sw=1)
        f.text(x + dur * sc_ / 2, yy + 39, name, 10, "middle", "bold")
        x += dur * sc_
    if exposed > 0:
        f.rect(x, yy + 24, exposed * sc_ - 2, 22, "#F4A3A0", RED, 1, 3)
        f.text(x + exposed * sc_ / 2, yy + 39, f"等 {exposed:g}", 10, "middle", "bold", RED)
        x += exposed * sc_
    f.box(x, yy + 24, 0.3 * sc_ - 2, 22, "attn", 3, sw=1.8)
    f.text(x + 0.15 * sc_, yy + 39, "Attn_n", 10, "middle", "bold")
    istart = t0 if m > 0 else t0
    f.rect(istart, yy + 52, 1.0 * sc_ - 2, 16, "#B7E1C2", GREEN, 1, 3)
    f.text(istart + 4, yy + 64, "选块 + 取块 1.0", 10, "start", "bold", "#1F6B3A")
    per = 0.3 + 0.5 + exposed
    f.text(GX + 500, yy + 39, f"每层 {per:g} ms", 12, "end", "bold", RED if exposed > 0 else GREEN)
    lab = {0: "全部暴露：要等选块和取块", 1: "窗口 0.5 ms，还暴露 0.5 ms", 2: "窗口 1.3 ms ≥ 1.0，全部藏住",
           3: "窗口更长，但已无可藏；只多了选块漂移"}[m]
    f.text(GX + 70, yy + 90, lab, 11, "start", "bold" if m == 2 else "normal", GREEN if m == 2 else MUTED)
f.text(GX, gt + 4 * 128 + 4, f"68 层：m = 0 每步 {68 * 1.8:.0f} ms → m = 2 每步 {68 * 0.8:.0f} ms（假设值）", 12.5, "start", "bold", DARK)

# ---------------- ⑤ 和前人比 ----------------
Y5 = Y4 + 660
y = f.section(Y5, 470, "⑤ 和前人比：同一个“针在窗口第 3 位”的例子，各家怎么压、怎么提前选", "MSA2-07 · MSA2-10 · MFK-04")
cmp = [
    ("NSA 压缩分支", "DeepSeek 2025", "相邻 key 均值 + MLP", [0.25, 0.25, 0.25, 0.25], "压缩 key 还进输出；针被冲淡"),
    ("Set Transformer PMA / Perceiver", "Lee 2019 / Jaegle 2021", "多个可学 latent 对整个集合做交叉注意力", None, "摘要整段；M4 取它的极简版"),
    ("M4 softmax 池化", "MSA2", "每层 1 个 q_{p}，只在 4 个 key 内、文档内", [round(w, 2) for w in wj], "k^{c} 只用来打分，可缓存复用"),
]
for r, (name, who, how, ws, note) in enumerate(cmp):
    yy = y + 10 + r * 70
    m4 = r == 2
    if m4:
        f.rect(40, yy - 8, W_ - 80, 62, "#FFF7ED", ORANGE, 1.4, 8)
    f.text(60, yy + 12, name, 13, "start", "bold")
    lbl(60, yy + 30, who, 10.5, "start")
    lbl(300, yy + 12, how, 11, "start", "normal", INK)
    if ws is not None:
        for j in range(4):
            f.rect(300 + j * 34, yy + 20, 30, 22, green(0.9 if j == 2 else 0.3), RED if j == 2 else GREEN, 1.4 if j == 2 else 0.6)
        f.arrow(440, yy + 31, 470, yy + 31)
        f.cells(476, yy + 20, [w * 100 for w in ws], cw=40, ch=22, color=(124, 92, 196), vmax=100, gap=2, hot={2})
        for j, w in enumerate(ws):
            f.text(496 + j * 42, yy + 36, f"{w:.2f}", 10, "middle", "bold")
    else:
        for j in range(12):
            f.rect(300 + j * 14, yy + 26, 12, 16, green(0.9 if j == 6 else 0.3), RED if j == 6 else GREEN, 0.6)
        for lt in range(3):
            f.dot(500 + lt * 18, yy + 30, 6, "#ECE6FA", PURPLE)
            for j in range(0, 12, 2):
                f.line(494 + lt * 18, yy + 30, 312 + j * 14, yy + 42, PURPLE, 0.4)
        lbl(560, yy + 36, "3 个 latent 看全部", 10, "start")
    f.text(700, yy + 30, note, 11.5, "start", "bold" if m4 else "normal", GREEN if m4 else INK)

JY = y + 228
f.line(50, JY - 14, 1150, JY - 14, "#D5DAE1", 1, dash=True)
f.text(60, JY + 6, "提前选块：不训练的早选（Janus 式） vs 训练出来的前瞻（M4）", 12.5, "start", "bold")
f.text(60, JY + 36, "Janus 式：拿更早层的隐状态喂原索引器", 12, "start", "bold", RED)
for k, (lab, miss) in enumerate([("ℓ−1 层 Attn 前", 12.4), ("ℓ−2 层 MoE 前", 16.0), ("ℓ−2 层 Attn 前", 18.0)]):
    yy = JY + 50 + k * 26
    f.text(220, yy + 13, lab, 11, "end")
    f.rect(228, yy, 220 * miss / 20, 18, "#F4A3A0", RED, 0.8, 3)
    f.text(234 + 220 * miss / 20, yy + 13, f"漏掉 {miss}% 真实选块", 11, "start", "bold", RED)
f.text(60, JY + 150, "典型层；最差层漏约一半（47%–54%）", 10.5, "start", "normal", MUTED)
BX = 560
f.text(BX, JY + 36, "RULER-32K 多 key 检索：不纠正直接用早选块", 12, "start", "bold")
f.bars(BX + 10, JY + 50, [81.8, 74.8, 70.2, 70.0], labels=["本层自选", "ℓ−1 A", "ℓ−2 M", "ℓ−2 A"], bw=44, gap=22,
       hmax=80, color="#8A94A6", vmax=90, fmt="{:.1f}", hot={1, 2, 3})
f.text(BX + 300, JY + 70, "M4 / MFlashKV：训练第 n 层索引器", 12, "start", "bold", GREEN)
f.text(BX + 300, JY + 88, "直接读 x'_{n−2}（stop-gradient + 本层 RMSNorm）", 11, "start", "normal", GREEN)
f.text(BX + 300, JY + 112, "注意力直接用这组块，不再二次选择", 11, "start", "bold", GREEN)
f.text(BX + 300, JY + 130, "→ 预取的就是用到的，关键路径上没有纠正读", 11, "start", "bold", GREEN)
f.text(BX + 10, JY + 166, "数字为 MFlashKV 论文在 M4 上测得（MFK-04）", 10.5, "start", "normal", MUTED)

# ---------------- 账本 ----------------
LY = Y5 + 490
f.box(30, LY, W_ - 60, 124, "gray", 10)
f.out[-1] = f.out[-1].replace('fill="#F6F7F9"', 'fill="#FFFFFF"')
f.text(48, LY + 28, "账本", 14, "start", "bold")
f.text(48, LY + 54, f"H_{{I}} = 16 · d_{{I}} = 128（RoPE 64 维）· 1 个 index key 头 · 索引器 {idx_p / 1e6:.1f}M/层 · 1 个 index 头对 8 个 query 头", 12)
f.text(48, LY + 78, "每 4 个 key 池化成 1 个 → 每 16-token 块 4 个 k^{c} · 1M 时打分 4.29 → 1.07 GFLOP · index cache 256 → 72 → 18 B/token/层", 12)
f.text(48, LY + 102, "前瞻 m = 2，前 2 层不前瞻 · ④ 的 ms 为课文假设值 · ⑤ 的 Janus 对照数字来自 MFlashKV 论文（MFK-04）", 12, color=MUTED)

f.save(Path(__file__).with_name("m4-a4.svg"))

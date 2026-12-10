"""INF3 解码加速与推理时计算：结构化输出、投机解码、多想一会儿（INF.7–INF.9）。
数字照抄 map.json；玩具 logits、草稿逐位接受率、草稿成本、屋脊时间模型（读权重 25 ms、拐点 200 token）、
推理时计算的题目难度分布（Beta(1.2, 2.2)）与验证器噪声为示意，曲线用 numpy 现算，图上标“示意 / 本例算得”。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, W, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

FID = "INF3"
GRAY = "#8A94A6"
GRAYF, GRAYS = KIND["gray"]
f, y = start(FID, "贯穿例子：推理模型回答“北京明天多少度”，要输出 {\"temp\": 23.5}——每步怎么挑词、怎么一次猜几个、难题怎么多想")

y = graph_panel(
    f, y, FID, "① 图谱：挑词决定目标分布 p，投机解码在 p 不变的前提下一次出多个 token，推理时计算再拿算力换准确率",
    lanes=[("每步挑词", 0, 1), ("一次出多个 token：草稿 → 验证", 1, 4), ("多想一会儿", 4, 5)],
    pos={"INF.7.1": (0, 0), "INF.7.2": (0, 1),
         "INF.8.1": (1, 0), "INF.8.2": (1, 1), "INF.8.3": (2, 0), "INF.8.4": (2, 1), "INF.8.5": (3, 0), "INF.8.6": (3, 1),
         "INF.9.1": (4, 0), "INF.9.2": (4, 1), "INF.9.3": (4, 2)},
    edges=[("INF.7.2", "INF.7.1", "代替调高重复惩罚", "solve"), ("INF.8.1", "INF.7.1", "测 EAL 先统一采样", "use"),
           ("INF.8.2", "INF.8.1", "同一套无损验证", "use"), ("INF.8.3", "INF.8.1", "草稿更准 → α↑", "solve"),
           ("INF.8.4", "INF.8.3", "都读主干隐状态", "pair"), ("INF.8.4", "INF.8.2", "串行 → 块扩散", "evo"),
           ("INF.8.3", "INF.8.5", "块内展开", "evo"), ("INF.8.4", "INF.8.5", "M4 用 DSpark 换 MTP", "evo"),
           ("INF.8.5", "INF.8.6", "stop-grad + RL 跟练", "use"), ("INF.9.1", "INF.9.2", "独立采样 → 步骤搜索", "evo"),
           ("INF.9.2", "INF.9.3", "按难度分配算力", "evo")],
    cols=5, rows=3, card_w=178, row_gap=60, ids="INF.7–INF.9 · 11 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def axes(x0, y0, w, h):
    f.line(x0, y0 + h, x0 + w, y0 + h, GRAY)
    f.line(x0, y0, x0, y0 + h, GRAY)


def improve(yy, items):
    f.line(48, yy - 14, 1152, yy - 14, "#D5DAE1", 1, dash=True)
    H(60, yy + 4, items[0])
    for k, (nm, what, eff, col_) in enumerate(items[1:]):
        by_ = yy + 18 + k * 30
        f.rect(60, by_, 168, 22, col_, "none", 0, 11, op=0.14)
        N(70, by_ + 15, nm, col_, 10.5, weight="bold")
        N(240, by_ + 15, what, INK, 10.5)
        N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
    return yy + 18 + (len(items) - 1) * 30


def softmax(z):
    e = np.exp(z - z.max())
    return e / e.sum()


# ================= ② 挑词 =================
H2 = 920
y0 = y
c = f.section(y, H2, "② 挑词：同一把尺子量三种截断——top-p 在确定时放进长尾、top-k 在犹豫时砍掉好词，min-p 随 p_{max} 自动伸缩",
              "INF.7.1 · INF.7.2")
NR = 20
conf = np.r_[0.78, 0.08, 0.05, np.full(NR - 3, 0.09 / (NR - 3))]
unc = softmax(-0.22 * np.arange(NR) + np.r_[0.3, 0.2, 0.1, np.zeros(NR - 3)])


def cuts(p):
    k_top = 5
    k_p = int(np.searchsorted(np.cumsum(p), 0.95 - 1e-9) + 1)
    k_min = int((p >= 0.05 * p.max()).sum())
    return k_top, k_p, k_min


H(60, c + 8, "a. 同一坐标：两个位置的下一词分布，三种截断各留几个（概率为示意，留几个本例算得）")
for j, (p, nm, col) in enumerate([(conf, "确定位置：{\"temp\": ▮（p_{max} = 0.78）", GREEN), (unc, "犹豫位置：开放回答的下一个词", ORANGE)]):
    X0 = 90 + j * 540
    PY0, PY1 = c + 50, c + 180
    W_ = 400
    bw = W_ / NR
    sq = lambda v: PY1 - math.sqrt(v) * (PY1 - PY0) / math.sqrt(0.8)  # noqa: E731
    axes(X0, PY0, W_, PY1 - PY0)
    H(X0, c + 36, nm, col, 11.5)
    k_top, k_p, k_min = cuts(p)
    for i, v in enumerate(p):
        f.rect(X0 + i * bw + 2, sq(v), bw - 4, PY1 - sq(v), col if i < k_min else "#C3C9D3", "none", 0, 1, op=0.85)
    thr = 0.05 * p.max()
    f.line(X0, sq(thr), X0 + W_, sq(thr), GREEN, 1.4, dash=True)
    N(X0 + W_ + 4, sq(thr) + 4, "min-p", GREEN, 10, weight="bold")
    for kk, lab, cc, dy in [(k_top, "top-k=5", BLUE, 0), (k_p, "top-p 0.95", RED, 14)]:
        xx = X0 + kk * bw
        f.line(xx, PY0 - 4, xx, PY1, cc, 1.6)
        N(xx + 3, PY0 + 6 + dy, lab, cc, 10, weight="bold")
    for v in [0.01, 0.1, 0.5]:
        N(X0 - 4, sq(v) + 4, f"{v:g}", MUTED, 9, "end")
    N(X0 + W_ / 2, PY1 + 14, "按概率排名的候选词（柱高 ∝ √p）", MUTED, 9.5, "middle")
    for r, (lab, kk, cc) in enumerate([("top-k = 5", k_top, BLUE), ("top-p 0.95", k_p, RED), ("min-p 0.05", k_min, GREEN)]):
        N(X0 + r * 140, PY1 + 34, f"{lab}：留 {kk} 个", cc, 10.5, weight="bold")
    if j == 0:
        N(X0, PY1 + 52, f"top-p 要凑够 95%，把 {k_p - 3} 个各 0.5% 的长尾垃圾也放进来", RED, 10.5)
    else:
        N(X0, PY1 + 52, f"top-k 固定 5 个，砍掉第 6–{k_min} 名合理候选（共 {p[5:k_min].sum():.0%}）", BLUE, 10.5)
N(60, c + 256, "min-p：只留 p ≥ 0.05 × p_{max}，确定时阈值高、犹豫时阈值低，比 top-p 稳健", INK, 10.5, weight="bold")
N(640, c + 256, "推理模型默认 top_p 0.90–0.95、min_p 0.05", MUTED, 10.5)

# b. 温度
ty0 = c + 292
f.line(48, ty0 - 16, 1152, ty0 - 16, "#D5DAE1", 1, dash=True)
H(60, ty0, "b. 温度：同一组 logits ÷ T 再 softmax（logits 示意，熵算得）")
z = np.array([4.0, 3.2, 2.9, 2.0, 1.6, 1.2, 0.9, 0.5, 0.2, 0.0])
TX0, TX1, TY0, TY1 = 100, 330, ty0 + 24, ty0 + 144
txx = lambda i: TX0 + i / (len(z) - 1) * (TX1 - TX0)  # noqa: E731
tyy = lambda v: TY1 - v * (TY1 - TY0)  # noqa: E731
axes(TX0, TY0, TX1 - TX0, TY1 - TY0)
temps = [(0.3, PURPLE, True), (0.6, GREEN, False), (1.0, BLUE, True), (1.3, RED, True)]
for T, col, dash in temps:
    p = softmax(z / T)
    ent = -(p * np.log(p)).sum()
    poly([(txx(i), tyy(v)) for i, v in enumerate(p)], col, 2.2 if T == 0.6 else 1.6, dash)
    N(TX1 + 10, tyy(p[0]) + 4 if T != 1.3 else tyy(p[0]) + 16, f"T = {T}：p_{{1}} {p[0]:.2f}，熵 {ent:.2f}", col, 10, weight="bold")
for v in [0, 0.5, 1.0]:
    N(TX0 - 4, tyy(v) + 4, f"{v:g}", MUTED, 9, "end")
N((TX0 + TX1) / 2, TY1 + 14, "候选词排名", MUTED, 9.5, "middle")
f.verdict(60, ty0 + 178, True, "推理模型默认 T ≈ 0.6–0.7", 11)
f.verdict(300, ty0 + 178, False, "T > 1.1：语义发散", 11)
f.verdict(60, ty0 + 200, False, "T = 0（Greedy）：长 CoT 掉进复读，Qwen3 / R1 官方禁用", 11)
seq = ["等等，", "我再检查一下", "等等，", "我再检查一下", "…"]
xq = 60
for s_ in seq:
    w = 14 + len(s_) * 11
    f.rect(xq, ty0 + 210, w, 20, "#FDE2E1", RED, 1, 3)
    N(xq + w / 2, ty0 + 224, s_, RED, 9.5, "middle", "bold")
    xq += w + 3
N(xq + 4, ty0 + 224, "打满 max_tokens", RED, 10, weight="bold")

# c. 重复惩罚 vs DRY
RX = 640
f.line(RX - 22, ty0 - 6, RX - 22, ty0 + 236, "#D5DAE1", 1, dash=True)
H(RX, ty0, "c. 重复惩罚误伤合法重复：第二次写字段名 \"temp\"")
zl = np.array([4.0, 2.5, 2.0, 1.0])
names = ["\"temp", "\"tmp", "\"t", "其它"]
p0 = softmax(zl)
zr = zl.copy()
zr[0] = zl[0] / 1.2
p12 = softmax(zr)
zr5 = zl.copy()
zr5[0] = zl[0] / 1.05
p105 = softmax(zr5)
for k, (lab, pp, col) in enumerate([("不惩罚", p0, GRAY), ("重复惩罚 1.05", p105, GREEN), ("重复惩罚 1.2", p12, RED)]):
    xx = RX + 10 + k * 168
    for i, v in enumerate(pp):
        hb = v * 70
        f.rect(xx + i * 34, ty0 + 104 - hb, 26, hb, col if i == 0 else "#C3C9D3", "none", 0, 2)
        N(xx + i * 34 + 13, ty0 + 118, names[i], MUTED, 9, "middle")
    N(xx + 13, ty0 + 100 - pp[0] * 70, f"{pp[0]:.2f}", col, 10, "middle", "bold")
    N(xx + 64, ty0 + 136, lab, col, 10.5, "middle", "bold")
N(RX, ty0 + 166, f"1.2：\"temp {p0[0]:.2f} → {p12[0]:.2f}，字段名可能被写成 \"tmp，JSON 坏掉", RED, 10.5, weight="bold")
N(RX, ty0 + 186, "结构化保持 1.0–1.05；防复读改用 DRY：只罚序列级重复片段", INK, 10.5)
N(RX, ty0 + 206, "调对 T + top_p / min_p 常涨 3–5 点；评测要记录采样参数", GREEN, 10.5, weight="bold")
N(RX, ty0 + 224, "logit 为示意，概率本例算得", MUTED, 9.5)

# d. 约束解码
dy0 = ty0 + 262
f.line(48, dy0 - 16, 1152, dy0 - 16, "#D5DAE1", 1, dash=True)
H(60, dy0, "d. 约束解码：Schema 编译成下推自动机，当前状态只放行合法 token，其它 logit 打成 −∞")
states = [("{", False), ("\"temp\"", False), (":", False), ("数字", True), ("}", False)]
x = 60
for i, (s_, cur) in enumerate(states):
    w = 30 + len(s_) * 7
    f.rect(x, dy0 + 16, w, 24, "#FDEBD3" if cur else "#FFFFFF", ORANGE if cur else GRAYS, 1.8 if cur else 1, 12)
    N(x + w / 2, dy0 + 32, s_, DARK if cur else MUTED, 10.5, "middle", "bold")
    if i < len(states) - 1:
        f.arrow(x + w + 2, dy0 + 28, x + w + 16, dy0 + 28, "#4B5563", 1.2)
    x += w + 18
cands = [("23", 2.1, True), ("22", 1.4, True), ("\"二十三\"", 1.0, False), ("Sure", 0.8, False), ("null", 0.5, False)]
for i, (t, lg, ok) in enumerate(cands):
    cx_ = 60 + i * 84
    f.rect(cx_, dy0 + 52, 78, 22, KIND["idx"][0] if ok else "#FDE2E1", GREEN if ok else RED, 1, 4)
    N(cx_ + 39, dy0 + 67, t, GREEN if ok else RED, 10, "middle", "bold")
    N(cx_ + 39, dy0 + 88, f"{lg:g}" if ok else f"{lg:g} → −∞", INK if ok else RED, 9.5, "middle", "bold")
CX = 520
N(CX, dy0 + 32, "15 万词表：大部分掩码与上下文无关、预先算好，只剩少量现算", MUTED, 10)
f.stacked(CX, dy0 + 42, 380, 16, [(97, "#7FB3E0", "预计算静态掩码（比例示意）"), (3, ORANGE, "")], show_pct=False)
N(CX + 388, dy0 + 55, "每步 < 0.1 ms", GREEN, 10.5, weight="bold")
for k, (nm, v, col) in enumerate([("只靠 prompt 约束", 98, RED), ("XGrammar", 100, GREEN)]):
    yy = dy0 + 70 + k * 20
    N(CX + 110, yy + 11, nm, INK, 10, "end")
    f.rect(CX + 118, yy, (v - 90) * 22, 13, col, "none", 0, 2)
    N(CX + 124 + (v - 90) * 22, yy + 11, f"{v}% 合法", col, 10, weight="bold")
N(CX + 380, dy0 + 82, "（轴从 90% 起）", MUTED, 9.5)
f.verdict(60, dy0 + 118, False, "保语法不保语义：588.5 被抽成 58.5 仍合法 → 少量 SFT 保语义 + XGrammar 保语法", 10.5)
f.verdict(640, dy0 + 118, False, "约束过紧：被迫在不想结束处闭合括号", 10.5)
improve(dy0 + 158, ["e. 之后的改进",
                    ("Top-p 2019", "固定 k 不适应分布形状 → 按累计概率截断", "最常用的截断", BLUE),
                    ("Min-p 2024", "top-p 在高温下仍放进长尾 → 相对 p_{max} 的动态阈值", "高温下仍连贯", GREEN),
                    ("DRY 2024–2025", "重复惩罚误伤字段名 → 只罚序列级重复片段", "保住结构化输出", ORANGE),
                    ("XGrammar 2024", "FSM 管不了嵌套 → 下推自动机 + 上下文无关掩码预计算", "每步 < 0.1 ms", PURPLE)])
y = y0 + H2 + 20

# ================= ③ 投机解码原理 =================
H3 = 806
y0 = y
c = f.section(y, H3, "③ 投机解码：草稿猜 k 个、主模型一次前向全验，按 min(1, p/q) 接受保分布不变；只在访存受限时才快",
              "INF.8.1")
H(60, c + 8, "a. 一轮怎么验：草稿接在 {\"temp\": 后猜 4 个（p = 主模型、q = 草稿，示意）")
DR = [("23", 0.6, 0.7, 0.0), (".", 0.8, 0.6, 0.4), ("5", 0.5, 0.2, 0.7), ("}", 0.9, 0.9, None)]
x0 = 150
for i, (t, q, p, u) in enumerate(DR):
    xx = x0 + i * 120
    acc = min(1, p / q)
    status = "acc" if (u is not None and u <= acc) else ("rej" if u is not None else "skip")
    col = {"acc": GREEN, "rej": RED, "skip": "#9AA3B2"}[status]
    f.rect(xx, c + 24, 104, 28, {"acc": KIND["idx"][0], "rej": "#FDE2E1", "skip": GRAYF}[status], col, 1.6, 6)
    N(xx + 52, c + 44, t, col, 13, "middle", "bold")
    N(xx + 52, c + 70, f"q = {q}  p = {p}", INK, 10, "middle")
    N(xx + 52, c + 86, f"min(1, p/q) = {acc:.2f}", col, 10, "middle", "bold")
    N(xx + 52, c + 102, f"u = {u} → " + ("接受" if status == "acc" else "拒绝") if u is not None else "拒绝点后全丢", col, 10, "middle",
      "bold")
N(140, c + 44, "草稿", PURPLE, 11, "end", "bold")
N(140, c + 86, "验证", BLUE, 11, "end", "bold")
f.curve(x0 + 2 * 120 + 52, c + 108, x0 + 2 * 120 + 52, c + 146, bend=-26, color=RED, sw=1.4)
f.rect(x0 + 2 * 120, c + 146, 104, 26, "#FFF4C2", "#C9A227", 1.6, 6)
N(x0 + 2 * 120 + 52, c + 165, "8", DARK, 13, "middle", "bold")
N(x0 + 2 * 120 + 112, c + 164, "从残差 (p − q)₊ 重采样", DARK, 10.5, weight="bold")
N(60, c + 196, "一次前向产出 23 . 8 共 3 个（全接受时 4 + 1 个 bonus = 5 个）；输出分布与主模型严格一致（无损）", INK, 10.5, weight="bold")
N(60, c + 214, "贪心时改比 argmax，接受率不同；Qwen 默认 top-k / top-p / 重复惩罚要关，否则目标分布不是 p", MUTED, 10)

RX = 720
f.line(RX - 22, c + 4, RX - 22, c + 230, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "b. 为什么能快：decode 访存受限")
N(RX, c + 40, "逐个生成", MUTED, 10.5, weight="bold")
for i in range(3):
    f.rect(RX + 70 + i * 62, c + 28, 58, 18, "#DCEBFA", BLUE, 1, 3)
N(RX + 70 + 3 * 62 + 4, c + 42, "3 次大前向", RED, 10.5, weight="bold")
N(RX, c + 70, "投机", GREEN, 10.5, weight="bold")
for i in range(4):
    f.rect(RX + 70 + i * 14, c + 58, 12, 18, "#ECE6FA", PURPLE, 1, 2)
f.rect(RX + 70 + 4 * 14 + 4, c + 58, 62, 18, "#DCEBFA", BLUE, 1, 3)
N(RX + 70 + 4 * 14 + 72, c + 72, "4 次小 + 1 次大", GREEN, 10.5, weight="bold")
N(RX, c + 104, "验 k + 1 个位置和算 1 个位置读的权重一样多：", INK, 10.5)
N(RX, c + 122, "只要还在屋脊拐点左边，多验几个几乎白给", INK, 10.5)
N(RX, c + 152, "EAL（含 bonus）= (1 − α^{k+1}) / (1 − α)", PURPLE, 11.5, weight="bold")
N(RX, c + 172, "加速 ≈ EAL × T(1) / (T(k+1) + 草稿成本)", PURPLE, 11.5, weight="bold")
N(RX, c + 196, "EAL 口径：含 bonus 每轮最多 n + 1，不含的小 1", RED, 10.5, weight="bold")

# c. 同一坐标：α 和 batch
cy0 = c + 260
f.line(48, cy0 - 16, 1152, cy0 - 16, "#D5DAE1", 1, dash=True)
H(60, cy0, "c. 同一坐标看两件事：草稿要多准（α）才值，batch 多大就不值了（草稿每步成本 0.05、屋脊模型均为示意）")
AX0, AX1, AY0, AY1 = 100, 520, cy0 + 30, cy0 + 220
ax_ = lambda a: AX0 + (a - 0.3) / 0.65 * (AX1 - AX0)  # noqa: E731
ay_ = lambda s: AY1 - (s - 0.5) / 4.5 * (AY1 - AY0)  # noqa: E731
axes(AX0, AY0, AX1 - AX0, AY1 - AY0)
C_D = 0.05


def eal(a, k):
    return (1 - a ** (k + 1)) / (1 - a)


f.line(AX0, ay_(1), AX1, ay_(1), RED, 1, dash=True)
N(AX0 + 4, ay_(1) + 14, "1×：不加速", RED, 9.5, weight="bold")
al = np.linspace(0.3, 0.95, 40)
for k, col in [(2, BLUE), (4, GREEN), (8, PURPLE)]:
    sp = [eal(a, k) / (1 + k * C_D) for a in al]
    poly([(ax_(a), ay_(s)) for a, s in zip(al, sp)], col, 2.2 if k == 4 else 1.6, k == 8)
    N(ax_(0.95) + 4, ay_(sp[-1]) + 4, f"k = {k}", col, 10, weight="bold")
f.dot(ax_(0.8), ay_(eal(0.8, 4) / 1.2), 4.5, GREEN, GREEN)
N(ax_(0.8) - 6, ay_(eal(0.8, 4) / 1.2) - 8, f"α 0.8、k 4：{eal(0.8, 4) / 1.2:.1f}×", GREEN, 10, "end", "bold")
N(ax_(0.36), ay_(1.25) - 26, "α 低时 k 越大越亏：猜得多、错得早", BLUE, 10, weight="bold")
for a in [0.3, 0.5, 0.7, 0.9]:
    N(ax_(a), AY1 + 14, f"{a}", MUTED, 9.5, "middle")
for s in [1, 2, 3, 4, 5]:
    N(AX0 - 6, ay_(s) + 4, f"{s}×", MUTED, 9.5, "end")
N((AX0 + AX1) / 2, AY1 + 30, "单步接受率 α（batch 1）", MUTED, 10, "middle")

BX0, BX1 = 640, 1060
bx_ = lambda b: BX0 + math.log2(b) / 8 * (BX1 - BX0)  # noqa: E731
axes(BX0, AY0, BX1 - BX0, AY1 - AY0)
W_MS, TT = 25.0, 25.0 / 200


def t_fwd(tok):
    return max(W_MS, tok * TT)


bs = np.array([1, 2, 4, 8, 16, 32, 64, 128, 256])
f.line(BX0, ay_(1), BX1, ay_(1), RED, 1, dash=True)
for a, k, col in [(0.8, 4, GREEN), (0.6, 4, ORANGE)]:
    sp = [eal(a, k) * t_fwd(b) / (t_fwd(b * (k + 1)) + k * C_D * t_fwd(b)) for b in bs]
    poly([(bx_(b), ay_(s)) for b, s in zip(bs, sp)], col, 2.2 if a == 0.8 else 1.6, a != 0.8)
    for b, s in zip(bs, sp):
        f.dot(bx_(b), ay_(s), 3, col, col)
    N(bx_(1) + 6, ay_(sp[0]) - 8, f"α = {a}：{sp[0]:.1f}×", col, 10, weight="bold")
    if a == 0.8:
        N(bx_(128) + 6, ay_(sp[7]) - 10, f"batch 128：{sp[7]:.2f}×", RED, 10, "middle", "bold")
f.rect(bx_(1), AY0, bx_(8) - bx_(1), AY1 - AY0, KIND["idx"][0], "none", 0, 0, op=0.4)
N(bx_(1) + 4, AY0 + 14, "低并发 1–8：访存受限", GREEN, 10, weight="bold")
for b in [1, 4, 16, 64, 256]:
    N(bx_(b), AY1 + 14, f"{b}", MUTED, 9.5, "middle")
N((BX0 + BX1) / 2, AY1 + 30, "batch size（对数轴），k = 4", MUTED, 10, "middle")
N(BX0, AY1 + 50, "验证 b·(k+1) 个 token 越过拐点 200 后变计算受限，验证不再免费", MUTED, 10)
N(100, AY1 + 50, "加速 = EAL / (1 + k × 0.05)，本例算得", MUTED, 10)
f.verdict(BX0, AY1 + 72, True, "EPT-16：低并发 2.5–3.5×；batch 128 可能负优化 → 按 batch 阈值自动关", 10.5)
improve(cy0 + 340, ["d. 之后的改进",
                    ("Blockwise 2018", "逐个生成太慢 → 并行预测多个 token，主模型验最长正确前缀", "贪心下无损加速", BLUE),
                    ("拒绝采样 2023", "只能贪心 → min(1, p/q) 接受 + 残差重采样，严格等于目标分布", "T5-XXL 2–3×", GREEN),
                    ("树形验证 2023–24", "一条链错一个就断 → token 树 + 树注意力一次验多分支", "一次接受更多 token", PURPLE),
                    ("长上下文投机 2024", "大 batch 下验证变计算受限 → 长上下文 KV 读主导，草稿用稀疏 KV", "长上下文 + 大 batch 仍加速", ORANGE)])
y = y0 + H3 + 20

# ================= ④ 草稿家族 =================
H4 = 866
y0 = y
c = f.section(y, H4, "④ 草稿从哪来：抄、挂头、特征自回归、MTP、块级——同一坐标看“猜得多准 × 猜一次多贵”",
              "INF.8.2 · INF.8.3 · INF.8.4 · INF.8.5")
H(60, c + 8, "a. 各家草稿读什么、怎么出 k 个")
TX, TY0 = 70, c + 30
N(TX + 40, TY0 - 4, "主模型 68 层", INK, 10.5, "middle", "bold")
for i in range(17):
    hot = i in (3, 8, 15)
    f.rect(TX, TY0 + 6 + i * 13, 80, 10, "#7FB3E0" if hot else "#E5E7EB", BLUE if hot else GRAY, 0.6, 2)
for lab, i in [("低", 3), ("中", 8), ("高", 15)]:
    N(TX + 86, TY0 + 15 + i * 13, lab, BLUE, 9.5, weight="bold")
N(TX + 40, TY0 + 6 + 17 * 13 + 14, "最后隐状态 h", BLUE, 10, "middle", "bold")
rows = [
    ("Prompt Lookup", "从输入里找末尾 n-gram，把后面一段抄来", "0 参数、0 成本；改代码 / RAG 命中高", GREEN, "lookup"),
    ("Lookahead", "Jacobi 迭代自猜，攒 n-gram 池再验", "不用草稿模型", GREEN, "jacobi"),
    ("Medusa", "h 上并排挂 K 个头，各猜 +1…+K", "头互不知道前面猜了啥，越远越不准", ORANGE, "heads"),
    ("EAGLE-1/2/3", "特征层自回归：h_{t} + 已采样 token → h_{t+1}", "EAGLE-3 融合低 / 中 / 高层 + TTT", ORANGE, "feat"),
    ("MTP", "顺序模块，共享 embedding 与输出头，训练时就带着", "部署最简，但深度 1 只猜 1 个", PURPLE, "mtp"),
    ("DSpark（M4）", "5 层 dense 读主干隐状态，从锚点块内展开", "5/68 层便宜，5/24 偏贵", PURPLE, "dspark"),
    ("块扩散 DFlash", "少量去噪步一次出整块 k 个", "草稿成本 k·c → 约 1·c", BLUE, "diff")]
RX0 = 230
for k, (nm, how, num, col, kind) in enumerate(rows):
    yy = c + 30 + k * 32
    N(RX0, yy + 15, nm, col, 11, weight="bold")
    gx = RX0 + 118
    if kind == "lookup":
        for i in range(8):
            hit = i in (2, 3, 4)
            f.rect(gx + i * 11, yy + 4, 9, 14, KIND["idx"][0] if hit else GRAYF, GREEN if hit else GRAYS, 0.8, 2)
        f.arrow(gx + 92, yy + 11, gx + 104, yy + 11, GREEN, 1)
        for i in range(3):
            f.rect(gx + 108 + i * 11, yy + 4, 9, 14, KIND["idx"][0], GREEN, 0.8, 2)
    elif kind == "jacobi":
        for r in range(2):
            for i in range(4):
                f.rect(gx + i * 13 + r * 66, yy + 4, 11, 14, "#E8F5EC", GREEN, 0.8, 2)
        f.arrow(gx + 53, yy + 11, gx + 64, yy + 11, GREEN, 1)
    elif kind == "heads":
        f.rect(gx, yy + 4, 20, 14, "#DCEBFA", BLUE, 1, 3)
        N(gx + 10, yy + 15, "h", BLUE, 9.5, "middle", "bold")
        for i in range(4):
            f.rect(gx + 26 + i * 30, yy + 4, 26, 14, KIND["attn"][0], ORANGE, 1, 3)
            N(gx + 39 + i * 30, yy + 15, f"+{i + 1}", DARK, 9, "middle", "bold")
    elif kind == "feat":
        for i in range(4):
            f.rect(gx + i * 36, yy + 4, 24, 14, "#DCEBFA", BLUE, 1, 3)
            N(gx + 12 + i * 36, yy + 15, f"h{i}" if i else "h", BLUE, 9, "middle", "bold")
            if i < 3:
                f.arrow(gx + 25 + i * 36, yy + 11, gx + 35 + i * 36, yy + 11, ORANGE, 1)
    elif kind == "mtp":
        f.rect(gx, yy + 4, 52, 14, "#ECE6FA", PURPLE, 1, 3)
        N(gx + 26, yy + 15, "深度 1", PURPLE, 9, "middle", "bold")
        f.arrow(gx + 54, yy + 11, gx + 66, yy + 11, PURPLE, 1)
        f.rect(gx + 70, yy + 4, 11, 14, KIND["idx"][0], GREEN, 0.8, 2)
    elif kind == "dspark":
        for i in range(5):
            f.rect(gx + i * 12, yy + 2, 10, 18, "#ECE6FA", PURPLE, 1, 2)
        f.arrow(gx + 62, yy + 11, gx + 76, yy + 11, PURPLE, 1)
        for i in range(5):
            f.rect(gx + 80 + i * 11, yy + 4, 9, 14, KIND["idx"][0], GREEN, 0.8, 2)
    else:
        for i in range(5):
            f.rect(gx + i * 11, yy + 4, 9, 14, "#E5E7EB", GRAYS, 0.8, 2)
        f.arrow(gx + 58, yy + 11, gx + 72, yy + 11, BLUE, 1)
        for i in range(5):
            f.rect(gx + 76 + i * 11, yy + 4, 9, 14, KIND["idx"][0], GREEN, 0.8, 2)
    N(RX0 + 270, yy + 11, how, INK, 10)
    N(RX0 + 270, yy + 25, num, col, 10, weight="bold")
for k in (2, 3, 4, 5):
    f.line(TX + 80, TY0 + 6 + 17 * 13 - 4, RX0 - 6, c + 42 + k * 32, "#C3C9D3", 0.7)

# b. 同一坐标：逐位接受率
ACC = {"Medusa": ([0.75, 0.6, 0.45, 0.35, 0.25], ORANGE, True, 0.02),
       "EAGLE-1": ([0.8, 0.75, 0.7, 0.65, 0.6], "#C2410C", False, 0.04),
       "EAGLE-3": ([0.9, 0.88, 0.86, 0.84, 0.82, 0.8, 0.78], RED, False, 0.04),
       "MTP 深度 1": ([0.875], PURPLE, False, 0.03),
       "DSpark": ([0.92, 0.89, 0.87, 0.85, 0.83], DARK, False, 0.074),
       "Lookup·改代码": ([0.6, 0.92, 0.92, 0.92, 0.92], GREEN, True, 0.0),
       "Lookup·自由写": ([0.1, 0.5, 0.5, 0.5, 0.5], "#86C79A", True, 0.0)}


by0 = c + 296
f.line(48, by0 - 16, 1152, by0 - 16, "#D5DAE1", 1, dash=True)
H(60, by0, "b. 同一坐标：草稿第 i 个 token 在前面都对的条件下被接受的概率（逐位接受率为示意，MTP 取 85–90% 中值）")
PX0, PX1, PY0, PY1 = 100, 520, by0 + 30, by0 + 220
px_ = lambda i: PX0 + (i - 1) / 6 * (PX1 - PX0)  # noqa: E731
py_ = lambda a: PY1 - a * (PY1 - PY0)  # noqa: E731
axes(PX0, PY0, PX1 - PX0, PY1 - PY0)
lab_y = {}
for nm, (a, col, dash, _) in ACC.items():
    pts = [(px_(i + 1), py_(v)) for i, v in enumerate(a)]
    if len(pts) > 1:
        poly(pts, col, 2 if not dash else 1.5, dash)
    for p_ in pts:
        f.dot(*p_, 3, col, col)
    lab_y[nm] = pts[-1]
offs = {"Medusa": (6, 4), "EAGLE-1": (6, 4), "EAGLE-3": (6, 4), "MTP 深度 1": (8, -6), "DSpark": (6, 4),
        "Lookup·改代码": (6, -6), "Lookup·自由写": (6, 4)}
for nm, (xx, yy) in lab_y.items():
    dx, dy = offs[nm]
    N(xx + dx, yy + dy, nm, ACC[nm][1], 10, weight="bold")
for i in range(1, 8):
    N(px_(i), PY1 + 14, f"{i}", MUTED, 9.5, "middle")
for a in [0, 0.5, 1.0]:
    N(PX0 - 6, py_(a) + 4, f"{a:g}", MUTED, 9.5, "end")
N((PX0 + PX1) / 2, PY1 + 30, "草稿第 i 个 token", MUTED, 10, "middle")
N(PX0, PY1 + 50, "Medusa 各头独立：越远越不准；EAGLE 特征自回归：衰减慢", ORANGE, 10, weight="bold")
N(PX0, PY1 + 68, "Lookup 要么整段抄中、要么第一个就错：命中率看场景", GREEN, 10, weight="bold")

# c. 同一坐标：成本 × EAL
QX0, QX1 = 660, 1100
qx_ = lambda cst: QX0 + cst / 0.42 * (QX1 - QX0)  # noqa: E731
qy_ = lambda e: PY1 - (e - 1) / 5 * (PY1 - PY0)  # noqa: E731
H(QX0 - 30, by0 + 22, "c. 同一坐标：一轮草稿成本 × EAL，虚线 = 等加速线", INK, 11.5)
axes(QX0, PY0 + 10, QX1 - QX0, PY1 - PY0 - 10)
for s in [1.5, 2, 3, 4, 5]:
    pts = [(qx_(cst), qy_(s * (1 + cst))) for cst in np.linspace(0, 0.42, 20) if s * (1 + cst) <= 6]
    poly(pts, "#C3C9D3", 1, True)
    if s * 1.42 <= 6:
        N(pts[-1][0] + 4, pts[-1][1] + 4, f"{s}×", MUTED, 9.5)
    else:
        N(pts[-1][0] + 4, pts[-1][1] + 12, f"{s}×", MUTED, 9.5)
pts_c = {}
for nm, (a, col, dash, cst) in ACC.items():
    e = 1 + float(np.cumprod(a).sum())
    cost = cst * len(a)
    pts_c[nm] = (cost, e, col)
pts_c["DFlash（块扩散）"] = (0.074, pts_c["DSpark"][1], BLUE)
off2 = {"Medusa": (8, 4, "start"), "EAGLE-1": (8, 4, "start"), "EAGLE-3": (8, 4, "start"), "MTP 深度 1": (8, 4, "start"),
        "DSpark": (-8, 4, "end"), "Lookup·改代码": (8, 4, "start"), "Lookup·自由写": (10, -6, "start"),
        "DFlash（块扩散）": (-6, -10, "middle")}
for nm, (cost, e, col) in pts_c.items():
    f.dot(qx_(cost), qy_(e), 5, col, col)
    dx, dy, anc = off2[nm]
    N(qx_(cost) + dx, qy_(e) + dy, f"{nm.split('（')[0]} {e / (1 + cost):.1f}×", col, 10, anc, "bold")
f.arrow(qx_(pts_c["DSpark"][0]) - 6, qy_(pts_c["DSpark"][1]), qx_(0.074) + 8, qy_(pts_c["DSpark"][1]), BLUE, 1.4)
N((qx_(pts_c["DSpark"][0]) + qx_(0.074)) / 2, qy_(pts_c["DSpark"][1]) + 16, "串行 k·c → 一步 1·c", BLUE, 9.5, "middle", "bold")
for cst in [0, 0.1, 0.2, 0.3, 0.4]:
    N(qx_(cst), PY1 + 14, f"{cst:g}", MUTED, 9.5, "middle")
for e in [1, 2, 3, 4, 5, 6]:
    N(QX0 - 6, qy_(e) + 4, f"{e}", MUTED, 9.5, "end")
N((QX0 + QX1) / 2, PY1 + 30, "一轮草稿成本（× 一次主模型前向）", MUTED, 10, "middle")
N(QX0 + 6, PY0 + 16, "EAL", MUTED, 9.5)
N(QX0 - 30, PY1 + 50, "成本 = 每步成本 × k（MTP 0.03、EAGLE 0.04、DSpark 5/68）；EAL 由 b 的曲线连乘算得", MUTED, 9.5)
N(QX0 - 30, PY1 + 68, "论文：Medusa 2.2–3.6×、EAGLE-3 ≤ 6.5×（树形）、V3 MTP 1.8×", INK, 10, weight="bold")
improve(by0 + 330, ["d. 关系：谁改了谁的哪个弱点",
                    ("Medusa 2024", "独立小草稿要同词表、对齐差 → 挂在主干 h 上，单模型部署", "2.2–3.6×", ORANGE),
                    ("EAGLE-1/2 2024", "Medusa 各头不知前面猜了啥 → 特征层自回归 + 采样 token 消不确定；动态树", "接受率显著高于 Medusa", RED),
                    ("EAGLE-3 2025", "特征回归损失限制扩展 → 去掉回归、融合多层特征、训练时模拟多步", "最高约 6.5×", RED),
                    ("MTP 2024", "外挂草稿要单独训 → 训练时就带多预测头，推理兼作草稿", "V3 第 2 token 85–90%、1.8×", PURPLE),
                    ("DSpark / DFlash 2026", "1 层 MTP 表达力有限、草稿串行 k 步 → 5 层块级草稿；块扩散一步出整块", "EAL 4.4–4.6；k·c → 1·c", DARK)])
y = y0 + H4 + 20

# ================= ⑤ 草稿联合训练 =================
H5 = 420
y0 = y
c = f.section(y, H5, "⑤ 草稿跟着主模型训：损失对主干 stop-gradient；RL 让策略漂移，只有按真实拒绝点采样监督才保住 EAL",
              "INF.8.6")
H(60, c + 8, "a. 梯度只进草稿")
f.rect(70, c + 30, 120, 40, "#E5E7EB", GRAY, 1.2, 6)
N(130, c + 55, "主干（含共享头）", INK, 10.5, "middle", "bold")
f.rect(260, c + 30, 100, 40, "#ECE6FA", PURPLE, 1.4, 6)
N(310, c + 55, "DSpark 草稿", PURPLE, 10.5, "middle", "bold")
f.arrow(190, c + 42, 258, c + 42, "#4B5563", 1.4)
N(224, c + 36, "隐状态", MUTED, 9.5, "middle")
f.line(258, c + 62, 192, c + 62, RED, 1.4, dash=True)
N(225, c + 67, "✕", RED, 14, "middle", "bold")
N(70, c + 92, "embedding 与输出头也要 detach；梯度裁剪按参数组分别做", RED, 10.5, weight="bold")
N(70, c + 112, "MTP 回传梯度到主干、专用草稿不回传：两者目标不同", MUTED, 10)
N(70, c + 132, "回传组 EAL 更高别误读：主干被改成“好猜”= 分布更平、信息更少", MUTED, 10)
EX, EY = 560, c
H(EX, EY + 8, "b. 同一坐标：RL 中三种草稿的 EAL（含 bonus；端点取论文，中间形状示意）")
ex = lambda s: EX + 40 + s * 17  # noqa: E731
ey = lambda v: EY + 160 - (v - 4.1) * 240  # noqa: E731
axes(EX + 40, EY + 30, 20 * 17, 130)
for v in (4.2, 4.4, 4.6):
    N(EX + 34, ey(v) + 4, f"{v}", MUTED, 9.5, "end")
N(EX + 210, EY + 176, "RL step →", MUTED, 10, "middle")
lines = [("冻结草稿", [4.42 - 0.19 * s / 20 for s in range(21)], RED, "4.42 → 4.23"),
         ("联合训练（均匀锚点）", [4.42 - 0.16 * s / 20 for s in range(21)], ORANGE, "几乎贴着冻结"),
         ("联合 + RAR", [4.42 + 0.08 * (1 - math.exp(-s / 3)) + 0.04 * math.sin(s / 2.5) for s in range(21)], GREEN, "稳在 4.4–4.6")]
for nm, vals, col, lab in lines:
    poly([(ex(s), ey(v)) for s, v in enumerate(vals)], col, 1.8)
for k, (nm, vals, col, lab) in enumerate(lines):
    N(ex(20) + 8, [ey(4.23) + 12, ey(4.26) - 2, ey(4.5) + 4][k], f"{nm}：{lab}", col, 10.5, weight="bold")
ay = c + 214
f.line(48, ay - 16, 1152, ay - 16, "#D5DAE1", 1, dash=True)
H(60, ay, "c. RAR：草稿多在高熵位置被拒，下一块也从这里起 → 只从真实锚点采监督（熵为示意，比例本例算得）")
ent = np.array([0.1, 0.1, 0.8, 0.2, 0.1, 0.9, 0.1, 0.1, 0.2, 0.85, 0.1, 0.1, 0.1, 0.7, 0.2, 0.1, 0.1, 0.95, 0.1, 0.1, 0.2, 0.1, 0.75, 0.1])
anchors = {2, 5, 9, 13, 17, 22}
rng = np.random.default_rng(3)
uni = set(rng.choice(len(ent), 6, replace=False).tolist())
for r, (nm, sel, col) in enumerate([("均匀采 6 个锚点", uni, ORANGE), ("RAR 采 6 个锚点", anchors, GREEN)]):
    yy = ay + 22 + r * 34
    N(200, yy + 14, nm, col, 10.5, "end", "bold")
    f.cells(210, yy, ent.tolist(), cw=18, ch=18, hot=sel)
    hi = sum(1 for i in sel if ent[i] > 0.5)
    N(210 + 24 * 19 + 10, yy + 14, f"落在高熵位 {hi}/6", col, 10.5, weight="bold")
N(210, ay + 104, "深 = 高熵；红框 = 被选作监督的锚点；均匀采样把监督浪费在已高接受的低熵位", MUTED, 10)
N(760, ay + 36, "RL 闭环：rollout 产锚点 → 训练消费", DARK, 10.5, weight="bold")
N(760, ay + 56, "→ 权重同步把新草稿送回 rollout", DARK, 10.5, weight="bold")
N(760, ay + 80, "EAL 噪声大：看前后若干步平均", MUTED, 10)
N(760, ay + 98, "预算大时 RAR 与均匀差异变小", MUTED, 10)
y = y0 + H5 + 20

# ================= ⑥ 推理时计算 =================
H6 = 724
y0 = y
c = f.section(y, H6, "⑥ 多想一会儿：多采样的覆盖率一路涨，但挑不准就白采；PRM 搜索按步剪枝，路由把思考预算留给难题",
              "INF.9.1 · INF.9.2 · INF.9.3")
rng = np.random.default_rng(0)
Q = 3000
pq = rng.beta(1.2, 2.2, Q)
Ns = [1, 2, 4, 8, 16, 32, 64]
res = {"cov": [], "maj": [], "raw": [], "ver": []}
for N_ in Ns:
    res["cov"].append(float(np.mean(1 - (1 - pq) ** N_)))
    maj = raw = ver = 0.0
    for q in range(Q):
        w = rng.dirichlet([1, 1, 1]) * (1 - pq[q])
        s = rng.choice(4, N_, p=np.r_[pq[q], w])
        cnt = np.bincount(s, minlength=4)
        top = cnt.max()
        if cnt[0] == top:
            maj += 1 / (cnt == top).sum()
        form = rng.integers(0, 2, N_)
        c_split = np.r_[np.sum((s == 0) & (form == 0)), np.sum((s == 0) & (form == 1)), cnt[1:]]
        top2 = c_split.max()
        if c_split[:2].max() == top2:
            raw += (c_split[:2] == top2).sum() / (c_split == top2).sum()
        sc = rng.normal(0, 1, N_) + (s == 0) * 1.0
        ver += float(s[sc.argmax()] == 0)
    res["maj"].append(maj / Q)
    res["raw"].append(raw / Q)
    res["ver"].append(ver / Q)
H(60, c + 8, "a. 同一坐标：同一批题、N 条答案的四种挑法（题目难度与验证器噪声为示意）")
GX0, GX1, GY0, GY1 = 100, 560, c + 34, c + 234
gx = lambda n: GX0 + math.log2(n) / 6 * (GX1 - GX0)  # noqa: E731
gy = lambda v: GY1 - v * (GY1 - GY0)  # noqa: E731
axes(GX0, GY0, GX1 - GX0, GY1 - GY0)
curves = [("cov", "覆盖率（N 条里至少一条对）", GREEN, False), ("ver", "验证器 / 执行器挑（噪声 d′ = 1）", BLUE, False),
          ("maj", "多数投票（答案已归一化）", ORANGE, False), ("raw", "多数投票（23.5 与 23.50 没归一化）", RED, True)]
for key, lab, col, dash in curves:
    poly([(gx(n), gy(v)) for n, v in zip(Ns, res[key])], col, 2.2, dash)
    for n, v in zip(Ns, res[key]):
        f.dot(gx(n), gy(v), 3, col, col)
    N(gx(64) + 6, gy(res[key][-1]) + 4, f"{res[key][-1]:.0%}", col, 10.5, weight="bold")
for k, (key, lab, col, dash) in enumerate(curves):
    lx, ly = GX0 + 14 + (k % 2) * 226, GY1 - 34 + (k // 2) * 18
    f.line(lx, ly, lx + 18, ly, col, 2, dash)
    N(lx + 22, ly + 4, lab, col, 9.5, weight="bold")
for n in Ns:
    N(gx(n), GY1 + 14, f"{n}", MUTED, 9.5, "middle")
for v in [0, 0.5, 1.0]:
    N(GX0 - 6, gy(v) + 4, f"{v:.0%}", MUTED, 9.5, "end")
N((GX0 + GX1) / 2, GY1 + 30, "样本数 N（对数轴）", MUTED, 10, "middle")
f.rect(gx(4), gy(res["cov"][2]), 4, gy(res["ver"][2]) - gy(res["cov"][2]), RED, "none", 0, 0, op=0.4)
N(gx(4) + 8, (gy(res["cov"][2]) + gy(res["ver"][2])) / 2 + 4, "选择瓶颈", RED, 10, weight="bold")
N(60, GY1 + 52, f"覆盖率对数线性涨到 {res['cov'][-1]:.0%}；多数投票在“错答案扎堆”的题上越投越稳地错，停在 {res['maj'][-1]:.0%}", INK, 10.5, weight="bold")
N(60, GY1 + 70, "有确定执行器（单测 / SQL）最划算：4 × 400 并行 + Best-of-4 常胜 1 × 1,600 单条，且时延 ≈ 400", GREEN, 10.5, weight="bold")
# PRM 树
TX = 640
f.line(TX - 22, c + 4, TX - 22, c + 330, "#D5DAE1", 1, dash=True)
H(TX, c + 8, "b. PRM 给每一步打分，beam = 2：每层只留最高的 2 支")
levels = [[0.9], [0.8, 0.4, 0.7], [0.85, 0.3, 0.75, 0.6], [0.9, 0.5]]
pos = {}
par = {1: [0, 0, 0], 2: [0, 0, 2, 2], 3: [0, 2]}
keep = {0: {0}, 1: {0, 2}, 2: {0, 2}, 3: {0}}
for L, vals in enumerate(levels):
    n = len(vals)
    for i, v in enumerate(vals):
        px = TX + 30 + L * 130
        py = c + 50 + (i + 0.5) * 140 / n
        pos[(L, i)] = (px, py)
        if L:
            ppx, ppy = pos[(L - 1, par[L][i])]
            f.line(ppx + 18, ppy, px - 18, py, GREEN if i in keep[L] else "#E3B5B0", 1.3, dash=i not in keep[L])
for (L, i), (px, py) in pos.items():
    v = levels[L][i]
    kp = i in keep[L]
    f.rect(px - 18, py - 11, 36, 22, KIND["idx"][0] if kp else "#FDE2E1", GREEN if kp else RED, 1.2, 11)
    N(px, py + 4, f"{v}", GREEN if kp else RED, 10, "middle", "bold")
for L, nm in enumerate(["题目", "步骤 1", "步骤 2", "答案"]):
    N(TX + 30 + L * 130, c + 206, nm, MUTED, 10, "middle")
N(TX, c + 230, "步骤分：人工标（PRM800K）或 MC rollout 自动标（Math-Shepherd）", MUTED, 10)
f.verdict(TX, c + 252, False, "搜索越强越会找到“PRM 高分但实际错”的路径", 10.5)
N(TX, c + 274, "按难度分配：简单题顺序修订、难题并行 / 搜索", GREEN, 10.5, weight="bold")
N(TX, c + 292, "→ 同算力胜过 14× 大模型（Snell 2024）", GREEN, 10.5, weight="bold")
N(TX, c + 312, "o1 / R1 之后搜索多被“内化”进单条长 CoT", MUTED, 10)
# 路由
RY = c + 362
f.line(48, RY - 18, 1152, RY - 18, "#D5DAE1", 1, dash=True)
H(60, RY, "c. 快慢路由：线上约 75% 简单题、25% 难题（每题 token 为示意）")
EASY, HARD = 75, 25
plans = [("全开 /think", EASY * 800 + HARD * 3000, "难题对，简单题狂吐 800 token", RED),
         ("全关", EASY * 100 + HARD * 100, "便宜，但难题答错", RED),
         ("按难度路由", EASY * 100 + HARD * 3000, "接近全 think 的准确率", GREEN)]
mx = max(p[1] for p in plans)
for k, (nm, tok, note, col) in enumerate(plans):
    yy = RY + 16 + k * 26
    N(150, yy + 13, nm, col, 10.5, "end", "bold")
    f.rect(158, yy + 2, max(tok / mx * 220, 2), 16, col, "none", 0, 3)
    N(164 + tok / mx * 220, yy + 14, f"{tok / 1000:.1f}K token / 百题 · {note}", col, 10, weight="bold")
BX = 640
H(BX, RY, "d. 思考预算：别用 max_tokens 硬截（会连答案一起截）")
f.rect(BX, RY + 18, 200, 20, "#ECE6FA", PURPLE, 1, 3)
N(BX + 100, RY + 32, "<think> … 预算内", PURPLE, 10, "middle", "bold")
f.rect(BX + 202, RY + 18, 70, 20, "#FFF4C2", "#C9A227", 1, 3)
N(BX + 237, RY + 32, "追加 Wait", DARK, 9.5, "middle", "bold")
f.rect(BX + 274, RY + 18, 64, 20, "#DFF3E4", GREEN, 1, 3)
N(BX + 306, RY + 32, "</think>", GREEN, 9.5, "middle", "bold")
f.rect(BX + 340, RY + 18, 90, 20, "#DFF3E4", GREEN, 1.4, 3)
N(BX + 385, RY + 32, "留给作答", GREEN, 9.5, "middle", "bold")
N(BX, RY + 58, "s1 budget forcing：不够追加 Wait 延长，超了强制插结束标记", INK, 10)
N(BX, RY + 76, "训练期配 Long2Short；Qwen3 单模型 think / no_think 切换", MUTED, 10)
improve(RY + 124, ["e. 之后的改进",
                   ("验证器重排 2021", "大模型也会算错 → 训练验证器给 N 个候选打分", "GSM8K 上优于加大模型", BLUE),
                   ("Self-Consistency 2022", "单次采样易错 → 多条 CoT 对最终答案多数投票", "无需额外模型", ORANGE),
                   ("PRM / 计算最优 2023–24", "ORM 只看结果 → 步骤级奖励引导搜索，按难度分配算力", "同算力胜 14× 大模型", GREEN),
                   ("DeepConf 2025", "固定 N 浪费 → 按 token 置信度过滤、早停低质轨迹", "同准确率 token 大降", PURPLE),
                   ("RouteLLM / s1 2024–25", "全开思考烧钱 → 难度路由 + budget forcing 控思考长度", "同质量成本大降", RED)])
y = y0 + H6 + 20

y = lineage_panel(f, y, FID, "⑦")
ledger_lines = [
    f"账本：min-p 阈值 0.05 × p_max · 确定位置 top-p 留 {cuts(conf)[1]} 个、min-p 留 {cuts(conf)[2]} 个（示意分布）",
    f"重复惩罚 1.2 把 \"temp {p0[0]:.2f} → {p12[0]:.2f} · XGrammar < 0.1 ms、只靠 prompt 98% → 100%",
    f"α 0.8、k 4 → {eal(0.8, 4) / 1.2:.1f}×，batch 128 ≈ 1×（屋脊示意）· Medusa 2.2–3.6×、EAGLE-3 ≤ 6.5×",
    "V3 MTP 1.8× · DSpark EAL 4.4–4.6（冻结草稿 4.42 → 4.23）· 逐位接受率为示意",
    f"覆盖率 {res['cov'][-1]:.0%} vs 多数投票 {res['maj'][-1]:.0%}（N = 64，模拟）· PRM 计算最优胜 14× · 路由 token 为示意",
]
f.rect(30, y, W - 60, 30 + 20 * len(ledger_lines), "#F6F7F9", "#8A94A6", 1.2, 10)
for i, s in enumerate(ledger_lines):
    f.text(50, y + 26 + i * 20, s, 12, "start", "normal", INK)
finish(f, y + 50 + 20 * len(ledger_lines), FID)

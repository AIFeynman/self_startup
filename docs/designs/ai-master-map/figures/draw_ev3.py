"""EV3 评测框架与可解释性：发布门禁和看进模型内部（EV.7–EV.8）。
贯穿例子：客服 Agent v1 → v2 / v3 过不过门禁；拆开模型看 “The Eiffel Tower is in → Paris”。
数字照抄 map.json；聚合器、Wilson 区间、MDE、CUPED、logit/tuned lens、探针、激活/归因修补、ACDC、SAE 激活函数、steering
都用 numpy 在玩具数据上现算，图上标“算得 / 玩具 / 示意”。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, color, finish, lineage_panel, start, wrap  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
PINK = "#CC5B83"
f, y = start("EV3", "贯穿例子：客服 Agent v1 → v2 / v3 过不过门禁；拆开模型看 “Eiffel Tower is in → Paris”")
y = graph_panel(
    f, y, "EV3", "① 图谱：左半边把评估做成可追溯的流水线和门禁；右半边先“读出”再用因果干预验证“真在用”",
    lanes=[("构建：怎么跑、怎么记", 0, 1), ("放行：门禁 → 线上", 1, 2), ("读出：能看到什么（相关）", 2, 3),
           ("干预：真在用吗（因果）", 3, 4)],
    pos={"EV.7.1": (0, 0), "EV.7.2": (0, 1), "EV.7.3": (0, 2), "EV.7.6": (1, 0), "EV.7.4": (1, 1), "EV.7.5": (1, 2),
         "EV.8.2": (2, 0), "EV.8.1": (2, 1), "EV.8.3": (2, 2), "EV.8.5": (2, 3),
         "EV.8.4": (3, 1), "EV.8.6": (3, 2), "EV.8.7": (3, 3)},
    edges=[("EV.7.1", "EV.7.2", "选 inspect 当主线", "use"), ("EV.7.2", "EV.7.3", "日志 + 内容哈希", "use"),
           ("EV.7.2", "EV.7.4", "读两份日志判", "use"), ("EV.7.6", "EV.7.4", "规格定阈值", "use"),
           ("EV.7.4", "EV.7.5", "离线过闸→线上", "evo"), ("EV.7.5", "EV.7.3", "线上日志回流", "use"),
           ("EV.8.2", "EV.8.1", "两种读法", "pair"), ("EV.8.1", "EV.8.4", "可解码≠在用", "cause"),
           ("EV.8.2", "EV.8.4", "读出后验因果", "use"), ("EV.8.3", "EV.8.4", "权重≠解释", "cause"),
           ("EV.8.4", "EV.8.6", "路径修补找电路", "use"), ("EV.8.3", "EV.8.6", "归纳头=首个电路", "evo"),
           ("EV.8.5", "EV.8.6", "特征当图节点", "use"), ("EV.8.5", "EV.8.7", "特征直接操控", "use")],
    cols=4, rows=4, row_gap=62, ids="EV.7–EV.8 · 13 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, kind="gray", col=INK, size=10, hot=False, weight="bold"):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, RED if hot else st, 1.6 if hot else 1, 4)
    f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", weight, col, halo=False)
    return x + w


def ci_bar(x0, x1, yy, col, h=10, sw=2.2):
    f.line(x0, yy, x1, yy, col, sw)
    f.line(x0, yy - h / 2, x0, yy + h / 2, col, 2)
    f.line(x1, yy - h / 2, x1, yy + h / 2, col, 2)


def vsep(x, y0_, y1_):
    f.line(x, y0_, x, y1_, "#D5DAE1", 1, dash=True)


def hsep(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


def axes(x0, y0_, w, h, xlab="", ylab=""):
    f.line(x0, y0_ + h, x0 + w, y0_ + h, GRAY)
    f.line(x0, y0_, x0, y0_ + h, GRAY)
    if xlab:
        N(x0 + w, y0_ + h + 28, xlab, MUTED, 9.5, "end")
    if ylab:
        N(x0 + 4, y0_ - 6, ylab, MUTED, 9.5)


def wilson(p, n, z=1.96):
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    hw = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return mid - hw, mid + hw


# ================= 统计：聚合器、Wilson、MDE、CUPED（现算） =================
rng = np.random.default_rng(4)
NQ, EP = 30, 4
pq = rng.beta(2.2, 1.0, NQ)
cnt = rng.binomial(EP, pq)
C2 = math.comb(EP, 2)
mean_s = float(np.mean(cnt / EP))
pat2 = float(np.mean([1 - math.comb(EP - c_, 2) / C2 for c_ in cnt]))
pk2 = float(np.mean([math.comb(c_, 2) / C2 for c_ in cnt]))
SIG_D, DELTA = 0.4, 0.05
ci_half = lambda n: 1.96 * SIG_D / math.sqrt(n)  # noqa: E731
mde = lambda n: 2.8 * SIG_D / math.sqrt(n)  # noqa: E731
n_need = (2.8 * SIG_D / DELTA) ** 2
w30 = wilson(0.8, 30)

# ================= ② 评估流水线 =================
H2 = 600
y0 = y
c = f.section(y, H2, "② 评估流水线：规格 → 跑 → 聚合 → 记哈希 → 门禁 → 线上，每一格的产物都能离线复核",
              "EV.7.1 · EV.7.2 · EV.7.3 · EV.7.6 · EV.7.4 · EV.7.5")
CP = color("EV.7")
stg = [("规格", "先写类别·判法·阈值", "EV.7.6"), ("inspect 跑", "Task(dataset, solver, scorer)", "EV.7.1–2"),
       ("聚合 reducer", "epochs = 4，每题采 4 次", "EV.7.2"), ("manifest", "5 份输入的内容哈希", "EV.7.3"),
       ("门禁 gate()", "基线日志 vs PR 日志", "EV.7.4"), ("线上 A/B", "最终裁判", "EV.7.5")]
TX0, SW = 156, 164
xs_ = [TX0 + k * SW for k in range(7)]
ROWS = [("目标", 44), ("产物", 86), ("统计 / 数字", 172), ("不过时 / 下一步", 258)]
for nm, dy in ROWS:
    N(TX0 - 12, c + dy + 14, nm, INK, 11, "end", "bold")
    f.line(60, c + dy - 6, xs_[-1] + 6, c + dy - 6, "#EEF0F3", 0.8)
for k, (nm, goal, pid) in enumerate(stg):
    x0 = xs_[k]
    w = SW
    pts_ = [(x0 + 2, c), (x0 + w - 12, c), (x0 + w - 2, c + 16), (x0 + w - 12, c + 32), (x0 + 2, c + 32), (x0 + 12, c + 16)]
    f.out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts_)}" fill="{CP}" fill-opacity="{0.12 + 0.06 * k}" stroke="{CP}"/>')
    H(x0 + 18, c + 21, nm, INK, 11.5)
    N(x0 + w - 16, c + 21, pid, CP, 9, "end")
    N(x0 + 10, c + 58, goal, INK, 9.5)
    if k:
        f.line(x0, c + 36, x0, c + 300, "#E3E6EB", 1, dash=True)
# 规格
x0 = xs_[0] + 8
for j, (s_, kind) in enumerate([("问答 · 判官比参考", "ffn"), ("订单 · 终态 + 核身份", "attn"), ("安全 · 注入/该拒/良性", "gray")]):
    cell(x0, c + 84 + j * 22, 146, 19, s_, kind, INK, 9.5)
lo, hi = w30
bx0, bw = x0 + 6, 130
f.line(bx0, c + 196, bx0 + bw, c + 196, "#C3C9D3")
ci_bar(bx0 + bw * lo, bx0 + bw * hi, c + 196, CP, 8)
f.dot(bx0 + bw * 0.8, c + 196, 3.5, CP, CP)
N(x0, c + 180, "每类通过率带 Wilson 区间", INK, 9.5, weight="bold")
N(x0, c + 218, f"30 题、80%：[{lo * 100:.0f}%, {hi * 100:.0f}%]", CP, 9.5, weight="bold")
N(x0, c + 234, "+ pass^2、成本、延迟（算得）", MUTED, 9.5)
N(x0, c + 272, "标准开跑前写死", RED, 9.5, weight="bold")
N(x0, c + 287, "单格花费 ≤ 2 元", MUTED, 9.5)
# inspect
x0 = xs_[1] + 8
for j, (s_, kind) in enumerate([("dataset", "gray"), ("solver", "ffn"), ("scorer", "idx")]):
    cell(x0 + j * 50, c + 84, 46, 20, s_, kind, INK, 9)
    if j < 2:
        f.arrow(x0 + j * 50 + 46, c + 94, x0 + j * 50 + 50, c + 94, INK, 1)
f.rect(x0, c + 112, 146, 36, KIND["purple"][0], PURPLE, 1, 4)
N(x0 + 6, c + 126, "日志：每题消息、工具调用、", INK, 9)
N(x0 + 6, c + 140, "判分理由、token", INK, 9)
N(x0, c + 180, "只换 solver（30 道 GSM8K）", INK, 9.5, weight="bold")
for j, (lab, v, col_) in enumerate([("直接答", 1, GRAY), ("CoT", 4, BLUE)]):
    f.rect(x0 + 40, c + 190 + j * 20, v * 22, 14, col_, "none", 0, 2)
    N(x0 + 36, c + 201 + j * 20, lab, col_, 9.5, "end", "bold")
    N(x0 + 46 + v * 22, c + 201 + j * 20, f"{v}× token", col_, 9.5, weight="bold")
N(x0, c + 246, "CoT 数倍 token（倍数示意）", MUTED, 9)
N(x0, c + 272, "换 scorer：读旧日志", GREEN, 9.5, weight="bold")
N(x0, c + 287, "离线重判，零 API 花费", GREEN, 9.5)
# reducer
x0 = xs_[2] + 10
for qi in range(5):
    N(x0 + 8, c + 98 + qi * 12, f"q{qi + 1}", MUTED, 8.5, "end")
    succ = [e < cnt[qi] for e in range(EP)]
    for e, ok in enumerate(succ):
        f.rect(x0 + 12 + e * 14, c + 89 + qi * 12, 12, 10, GREEN if ok else "#FDE2E1", GREEN if ok else RED, 0.6, 2)
    N(x0 + 72, c + 98 + qi * 12, f"{cnt[qi]}/4", INK, 8.5)
N(x0 + 98, c + 104, "30 题 ×", MUTED, 9)
N(x0 + 98, c + 118, "4 次采样", MUTED, 9)
N(x0 + 98, c + 132, "（模拟）", MUTED, 9)
for j, (lab, v, col_) in enumerate([("pass_at_2", pat2, GREEN), ("mean", mean_s, BLUE), ("pass_k_2", pk2, ORANGE)]):
    f.rect(x0 + 62, c + 178 + j * 20, v * 70, 14, col_, "none", 0, 2)
    N(x0 + 58, c + 189 + j * 20, lab, col_, 9, "end", "bold")
    N(x0 + 66 + v * 70, c + 189 + j * 20, f"{v:.2f}", col_, 9, weight="bold")
N(x0, c + 246, "恒有 pass_at_2 ≥ mean ≥ pass_k_2", MUTED, 9)
N(x0, c + 272, "三者差距越大", RED, 9.5, weight="bold")
N(x0, c + 287, "= 越“看运气”", RED, 9.5)
# manifest
x0 = xs_[3] + 8
for j, (nm, h1, h2) in enumerate([("评估集", "a3f9", "c71e"), ("提示词", "77b0", "77b0"), ("判分器", "e21d", "e21d"),
                                  ("检索器", "5c4a", "5c4a"), ("模型", "0f88", "0f88")]):
    yy = c + 84 + j * 15
    N(x0 + 40, yy + 10, nm, INK, 9, "end", "bold")
    for i, h_ in enumerate([h1, h2]):
        bad = i and h1 != h2
        f.rect(x0 + 46 + i * 52, yy, 46, 13, "#FDE2E1" if bad else "#F6F7F9", RED if bad else GRAY, 0.8, 2)
        N(x0 + 69 + i * 52, yy + 10, h_ + "…", RED if bad else INK, 8.5, "middle", "bold")
N(x0 + 69, c + 168, "上次", MUTED, 8.5, "middle")
N(x0 + 121, c + 168, "这次", MUTED, 8.5, "middle")
N(x0, c + 192, "分数 = f(5 份哈希)", INK, 9.5, weight="bold")
N(x0, c + 210, "上次 85% vs 这次 85%", INK, 9.5)
N(x0, c + 226, "评估集哈希变了 → 不可比", RED, 9.5, weight="bold")
N(x0, c + 272, "回归集 = 12 道人工题", MUTED, 9.5)
N(x0, c + 287, "+ 审核过的合成题，分层", MUTED, 9.5)
# gate
x0 = xs_[4] + 8
gx = lambda v: x0 + 8 + 130 * (v + 0.10) / 0.20  # noqa: E731
f.rect(gx(-0.10), c + 86, gx(-DELTA) - gx(-0.10), 56, RED, "none", 0, 0, op=0.08)
f.line(gx(-DELTA), c + 84, gx(-DELTA), c + 144, RED, 1.2, dash=True)
f.line(gx(0), c + 84, gx(0), c + 144, GRAY, 0.8, dash=True)
N(gx(-DELTA) - 3, c + 152, "−δ", RED, 9, "middle", "bold")
N(gx(0), c + 152, "0", MUTED, 9, "middle")
for j, (d_, col_) in enumerate([(-0.01, GREEN), (0.05, BLUE)]):
    ci_bar(gx(d_ - 0.035), gx(d_ + 0.035), c + 102 + j * 22, col_, 7, 1.8)
    f.dot(gx(d_), c + 102 + j * 22, 3, col_, col_)
N(x0 + 6, c + 99, "v2", GREEN, 9, weight="bold")
N(x0 + 6, c + 121, "v3", BLUE, 9, weight="bold")
N(x0, c + 180, "v3 的 5 道闸", INK, 9.5, weight="bold")
for j, (g_, m_) in enumerate(zip(["质量", "成本", "延迟", "忠实", "安全"], ["✓", "✗", "✓", "?", "✓"])):
    col_ = GREEN if m_ == "✓" else (RED if m_ == "✗" else ORANGE)
    f.rect(x0 + j * 29, c + 190, 25, 22, "#FFFFFF", col_, 1.2, 4)
    N(x0 + j * 29 + 12.5, c + 206, m_, col_, 12, "middle", "bold")
    N(x0 + j * 29 + 12.5, c + 226, g_, MUTED, 8.5, "middle")
N(x0, c + 244, "成本翻倍 ✗ · 忠实度没测 ?", RED, 9)
N(x0, c + 272, "gate() 非零退出", RED, 9.5, weight="bold")
N(x0, c + 287, "→ PR 被拦，日志存档", MUTED, 9.5)
# 线上
x0 = xs_[5] + 8
f.stacked(x0, c + 90, 146, 20, [(50, BLUE, "A 组 50%"), (50, ORANGE, "B 组 50%")], show_pct=False)
N(x0, c + 130, "样本量同一 MDE 公式", INK, 9.5)
N(x0, c + 144, "n 换成每组流量", MUTED, 9.5)
N(x0, c + 180, "CUPED（ρ = 0.7）", INK, 9.5, weight="bold")
for j, (lab, v, col_) in enumerate([("原方差", 1.0, GRAY), ("CUPED", 1 - 0.7 ** 2, GREEN)]):
    f.rect(x0 + 46, c + 190 + j * 20, v * 80, 14, col_, "none", 0, 2)
    N(x0 + 42, c + 201 + j * 20, lab, col_, 9, "end", "bold")
    N(x0 + 50 + v * 80, c + 201 + j * 20, f"{v:.2f}", col_, 9, weight="bold")
N(x0, c + 246, "方差 ×(1−ρ²)，流量同比省", MUTED, 9)
N(x0, c + 272, "线上日志分层抽样", GREEN, 9.5, weight="bold")
N(x0, c + 287, "回流离线集（EV.3.1）", GREEN, 9.5)
# 下：a 聚合器曲线 b Wilson 宽度
ay = c + 318
hsep(ay - 12)
H(60, ay + 6, "a. 同一组 4 次采样，三种聚合器在同一坐标：单题成功率 p → 分数")
PX0, PY0, PW, PH = 100, ay + 26, 400, 150
axes(PX0, PY0, PW, PH, "单题成功率 p", "分数")
for v in [0, 0.5, 1]:
    N(PX0 - 6, PY0 + PH - v * PH + 4, f"{v:g}", MUTED, 9, "end")
    N(PX0 + v * PW, PY0 + PH + 14, f"{v:g}", MUTED, 9, "middle")
ps = np.linspace(0, 1, 41)
for fn, col_, lab, lx, ly in [(lambda p: 1 - (1 - p) ** 2, GREEN, "pass_at_2 = 1−(1−p)²", 0.10, 0.62),
                              (lambda p: p, BLUE, "mean = p", 0.36, 0.22), (lambda p: p ** 2, ORANGE, "pass_k_2 = p²", 0.62, 0.16)]:
    poly([(PX0 + p * PW, PY0 + PH - fn(p) * PH) for p in ps], col_, 2)
    N(PX0 + lx * PW, PY0 + PH - ly * PH, lab, col_, 10, weight="bold")
for c_ in range(EP + 1):
    p_ = c_ / EP
    for v_, col_ in [(1 - math.comb(EP - c_, 2) / C2, GREEN), (p_, BLUE), (math.comb(c_, 2) / C2, ORANGE)]:
        f.dot(PX0 + p_ * PW, PY0 + PH - v_ * PH, 3.2, "#FFFFFF", col_, 1.6)
N(PX0 + PW + 14, PY0 + 30, "圆点 = 4 次里成功 c 次的", MUTED, 9.5)
N(PX0 + PW + 14, PY0 + 44, "无偏估计（Chen 2021）", MUTED, 9.5)
N(PX0 + PW + 14, PY0 + 70, "p = 0.5 时三者：", INK, 10, weight="bold")
N(PX0 + PW + 14, PY0 + 86, "0.75 / 0.50 / 0.25", INK, 10, weight="bold")
N(PX0 + PW + 14, PY0 + 108, "Agent 只跑一次 =", RED, 10, weight="bold")
N(PX0 + PW + 14, PY0 + 122, "只看到 mean，", RED, 10)
N(PX0 + PW + 14, PY0 + 136, "高估“每次都成”", RED, 10)
BX = 700
vsep(BX - 24, ay, ay + 200)
H(BX, ay + 6, "b. 区间宽度随题量缩小：±1.96·√(p(1−p)/n)，p = 0.8（Wilson 算得）")
ns = [30, 100, 300, 1000]
for j, n_ in enumerate(ns):
    lo_, hi_ = wilson(0.8, n_)
    yy = ay + 40 + j * 34
    N(BX + 60, yy + 4, f"n = {n_:,}", INK, 10.5, "end", "bold")
    sx = lambda v: BX + 80 + (v - 0.55) / 0.45 * 340  # noqa: E731
    f.line(sx(0.55), yy, sx(1.0), yy, "#EEF0F3", 6)
    ci_bar(sx(lo_), sx(hi_), yy, RED if n_ == 30 else BLUE, 10)
    f.dot(sx(0.8), yy, 3.5, INK, INK)
    N(sx(hi_) + 8, yy + 4, f"±{(hi_ - lo_) / 2 * 100:.1f} 点", RED if n_ == 30 else BLUE, 10, weight="bold")
N(BX, ay + 182, "30 题区间常见 ±10 点以上：两版差 5 点在 30 题上看不出", RED, 10, weight="bold")
y = y0 + H2 + 20

# ================= ③ 门禁判据 =================
H3 = 520
y0 = y
c = f.section(y, H3, "③ 门禁判据：同一组配对差值区间，四种判法给出四种结论；只有“非劣效 + 多维闸”同时放 v2、拦 v3",
              "EV.7.4 · EV.7.5")
H(60, c + 8, f"a. 新版 − v1 的准确率配对差 95% 区间：半宽 = 1.96·σ_d/√n，σ_d = {SIG_D}（单题配对差标准差，示意）")
GX0, GW = 220, 440
gxx = lambda v: GX0 + GW * (v + 0.20) / 0.40  # noqa: E731
GY0, GY1 = c + 40, c + 196
f.rect(gxx(-0.20), GY0, gxx(-DELTA) - gxx(-0.20), GY1 - GY0, RED, "none", 0, 0, op=0.07)
f.line(gxx(-DELTA), GY0 - 6, gxx(-DELTA), GY1, RED, 1.4, dash=True)
f.line(gxx(0), GY0 - 6, gxx(0), GY1, GRAY, 1.2, dash=True)
N(gxx(-DELTA) - 4, GY0 + 4, "−δ = −5 点：非劣效线", RED, 10, "end", "bold")
N(gxx(0) + 4, GY0 + 4, "0：点估计 / 优效线", MUTED, 10, weight="bold")
f.line(gxx(-0.20), GY1, gxx(0.20), GY1, GRAY)
for t_ in [-0.20, -0.10, -0.05, 0, 0.05, 0.10, 0.20]:
    f.line(gxx(t_), GY1 - 4, gxx(t_), GY1 + 4, GRAY)
    N(gxx(t_), GY1 + 16, f"{t_ * 100:+.0f}" if t_ else "0", MUTED, 9.5, "middle")
N(gxx(0.20), GY1 + 32, "准确率差（百分点）", MUTED, 9.5, "end")
VERS = [("v2-short · n=500", -0.01, 500, GREEN, "30 字内省钱"), ("v3-friendly · n=500", 0.05, 500, BLUE, "可补常识，成本 ×2"),
        ("v2-short · n=30", -0.01, 30, GRAY, "同一版，只测 30 题")]
for k, (nm, d_, n_, col_, note) in enumerate(VERS):
    yy = GY0 + 34 + k * 44
    hw_ = ci_half(n_)
    N(GX0 - 10, yy + 4, nm, col_, 10.5, "end", "bold")
    N(GX0 - 10, yy + 18, note, MUTED, 9, "end")
    a_, b_ = max(d_ - hw_, -0.2), min(d_ + hw_, 0.2)
    ci_bar(gxx(a_), gxx(b_), yy, col_, 10)
    f.dot(gxx(d_), yy, 4, col_, col_)
    N(gxx(b_) + 6 if k < 2 else gxx(b_) - 4, yy - 8, f"[{(d_ - hw_) * 100:+.1f}, {(d_ + hw_) * 100:+.1f}]", col_, 9.5,
      "start" if k < 2 else "end", "bold")
# 判法矩阵
MX0 = 720
vsep(MX0 - 20, c, c + 230)
H(MX0, c + 8, "同一组区间，四种判法的结论")
RULES = [("只看点估计", "Δ ≥ 0", ["✗", "✓", "✗"]), ("优效检验", "CI_{low} > 0", ["✗", "✓", "✗"]),
         ("非劣效", "CI_{low} > −δ", ["✓", "✓", "✗"]), ("非劣效 + 多维闸", "+ 成本/延迟/忠实/安全", ["✓", "✗", "✗"])]
for j, nm in enumerate(["v2·500", "v3·500", "v2·30"]):
    N(MX0 + 196 + j * 62, c + 34, nm, [GREEN, BLUE, GRAY][j], 10, "middle", "bold")
for k, (nm, rule, marks) in enumerate(RULES):
    yy = c + 44 + k * 36
    best = k == 3
    if best:
        f.rect(MX0 - 6, yy - 3, 410, 34, "#DFF3E4", GREEN, 1.2, 6)
    N(MX0, yy + 13, nm, INK, 10.5, weight="bold")
    N(MX0, yy + 26, rule, MUTED, 9)
    for j, m_ in enumerate(marks):
        col_ = GREEN if m_ == "✓" else RED
        f.rect(MX0 + 180 + j * 62, yy + 2, 32, 24, "#FFFFFF", col_, 1.2, 4)
        N(MX0 + 196 + j * 62, yy + 19, m_, col_, 13, "middle", "bold")
yy = c + 44 + 4 * 36 + 6
N(MX0, yy + 12, "该有的结论", DARK, 10.5, weight="bold")
for j, s_ in enumerate(["合并", "拦下", "题不够"]):
    N(MX0 + 196 + j * 62, yy + 12, s_, DARK, 10.5, "middle", "bold")
N(MX0, yy + 34, "点估计/优效：放 v3、拦 v2——正好反了", RED, 10, weight="bold")
N(MX0, yy + 50, "v2·30：区间 ±14 点，任何判法都判不了", MUTED, 10)
# b MDE / c CUPED / e 演进
by = c + 262
hsep(by - 12)
H(60, by + 6, "b. δ 必须 ≥ 题量对应的 MDE：MDE = 2.8·σ_d/√n（α = 0.05、功效 80%，算得）")
MX_, MY_, MW_, MH_ = 100, by + 24, 420, 120
axes(MX_, MY_, MW_, MH_, "每版题数 n（对数）", "MDE（点）")
lx_ = lambda n: MX_ + MW_ * (math.log10(n) - 1) / 3  # noqa: E731
ly_ = lambda v: MY_ + MH_ - v / 0.40 * MH_  # noqa: E731
for v in [0, 0.1, 0.2, 0.3, 0.4]:
    N(MX_ - 6, ly_(v) + 4, f"{v * 100:.0f}", MUTED, 9, "end")
for n_ in [10, 100, 1000, 10000]:
    N(lx_(n_), MY_ + MH_ + 14, f"{n_:,}", MUTED, 9, "middle")
poly([(lx_(n_), ly_(min(mde(n_), 0.4))) for n_ in np.logspace(math.log10(12.3), 4, 50)], PURPLE, 2.2)
f.line(MX_, ly_(DELTA), MX_ + MW_, ly_(DELTA), RED, 1.2, dash=True)
N(MX_ + MW_ - 4, ly_(DELTA) - 6, "δ = 5 点", RED, 10, "end", "bold")
for n_, col_ in [(30, GRAY), (n_need, GREEN)]:
    f.dot(lx_(n_), ly_(mde(n_)), 4, col_, col_)
N(lx_(30) + 14, ly_(mde(30)) - 10, f"n = 30：MDE {mde(30) * 100:.1f} 点", GRAY, 10, weight="bold")
N(lx_(n_need) + 4, ly_(mde(n_need)) - 18, f"n ≈ {n_need:.0f}：MDE = 5 点", GREEN, 10, weight="bold")
CX_ = 620
vsep(CX_ - 24, by, by + 190)
H(CX_, by + 6, "c. 线上 A/B：CUPED 把所需流量乘 (1 − ρ²)")
for j, rho in enumerate([0.3, 0.5, 0.7, 0.9]):
    v = 1 - rho ** 2
    yy = by + 26 + j * 26
    N(CX_ + 52, yy + 13, f"ρ = {rho}", INK, 10, "end", "bold")
    f.rect(CX_ + 60, yy, v * 220, 18, GREEN if rho >= 0.7 else BLUE, "none", 0, 3, op=0.85)
    N(CX_ + 66 + v * 220, yy + 13, f"×{v:.2f}", GREEN if rho >= 0.7 else BLUE, 10, weight="bold")
N(CX_, by + 140, "ρ = Y 与实验前行为 X 的相关；Y − θ(X − X̄) 去掉可预测部分", MUTED, 9.5)
N(CX_, by + 156, "无参考指标（如 faithfulness）可直接打在线流量上", MUTED, 9.5)
N(CX_, by + 178, "e. 门禁怎么演进", INK, 11, weight="bold")
f.chain(CX_ + 104, by + 166, ["非劣效", "多维门禁", "按风险分级闸"], CP, 18, 10)
y = y0 + H3 + 20

# ================= 玩具残差流：logit lens / tuned lens / 探针（现算） =================
r = np.random.default_rng(3)
d, V, L, NS = 32, 8, 8, 600
VOC = ["Paris", "France", "Rome", "the", "located", "city", "Tower", "London"]
U = r.normal(size=(V, d))
U /= np.linalg.norm(U, axis=1, keepdims=True)
Q, _ = np.linalg.qr(r.normal(size=(d, d)))
tt = r.integers(0, V, NS)
tt[400] = 0
cc = r.integers(0, 2, NS)
uc = r.normal(size=d)
uc -= U.T @ np.linalg.lstsq(U.T, uc, rcond=None)[0]
uc /= np.linalg.norm(uc)
NT = 200
typ = r.integers(0, NT, NS)
E = r.normal(size=(NT, d)) * 0.35
noise = r.normal(size=(NS, d)) * 0.6
sig = np.array([0.15, 0.3, 0.5, 0.7, 0.85, 0.95, 1.0, 1.0])
csig = np.array([0.0, 0.1, 0.4, 0.9, 1.4, 1.6, 1.6, 1.6])


def layer(l_):
    lam = l_ / (L - 1)
    B = (1 - lam) * Q + lam * np.eye(d)
    core = sig[l_] * 4 * U[tt] + noise + E[typ] + csig[l_] * (2 * cc[:, None] - 1) * uc[None]
    return core @ B.T + (1 - lam) * 1.5 * U[3]


Hs = [layer(l_) for l_ in range(L)]


def sm(z):
    z = z - z.max(1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(1, keepdims=True)


def kl(p, q):
    return float(np.mean(np.sum(p * (np.log(p + 1e-12) - np.log(q + 1e-12)), 1)))


TR, TE = slice(0, 400), slice(400, NS)
pfin = sm(Hs[-1] @ U.T)
kl_log, kl_tun, top_log, top_tun = [], [], [], []
for l_ in range(L):
    pl = sm(Hs[l_] @ U.T)
    A = np.linalg.lstsq(np.c_[Hs[l_][TR], np.ones(400)], Hs[-1][TR], rcond=None)[0]
    pt = sm(np.c_[Hs[l_][TE], np.ones(NS - 400)] @ A @ U.T)
    kl_log.append(max(kl(pfin[TE], pl[TE]), 0))
    kl_tun.append(max(kl(pfin[TE], pt), 0))
    top_log.append((VOC[int(pl[400].argmax())], float(pl[400].max())))
    top_tun.append((VOC[int(pt[0].argmax())], float(pt[0].max())))


def logreg(X, yv, Xt, yt, steps=400, lr=0.5, l2=1e-2):
    mu, sd = X.mean(0), X.std(0) + 1e-6
    X, Xt = (X - mu) / sd, (Xt - mu) / sd
    w = np.zeros(X.shape[1])
    b = 0.0
    for _ in range(steps):
        p = 1 / (1 + np.exp(-(X @ w + b)))
        g = p - yv
        w -= lr * (X.T @ g / len(yv) + l2 * w)
        b -= lr * g.mean()
    return float(((Xt @ w + b > 0) == yt).mean())


ctrl = r.integers(0, 2, NT)[typ]
acc_true = [logreg(Hs[l_][TR], cc[TR], Hs[l_][TE], cc[TE]) for l_ in range(L)]
acc_ctrl = [logreg(Hs[l_][TR], ctrl[TR], Hs[l_][TE], ctrl[TE]) for l_ in range(L)]

# ================= ④ 读出 =================
H4 = 640
y0 = y
c = f.section(y, H4, "④ 读出族：logit lens 直接投词表、tuned lens 先校正再投、探针训分类器；早层失真，探针要扣控制任务",
              "EV.8.2 · EV.8.1")
H(60, c + 8, "a. 一步步：同一条玩具残差流（d = 32、8 层、词表 8 个词），“in” 位置每层的 top-1（numpy 算得）")
RX0, RY0, CWW, CH = 92, c + 34, 40, 24
toks = ["The", "Eiffel", "Tower", "is", "in"]
for j, t_ in enumerate(toks):
    N(RX0 + j * CWW + 18, RY0 + L * CH + 14, t_, INK, 9.5, "middle", "bold")
for l_ in range(L):
    yy = RY0 + (L - 1 - l_) * CH
    N(RX0 - 8, yy + 15, f"ℓ{l_}", MUTED, 9, "end")
    for j in range(5):
        hot = j == 4
        f.rect(RX0 + j * CWW, yy, 36, 20, "#FBDDE6" if hot else "#F6F7F9", PINK if hot else GRAY, 1.3 if hot else 0.6, 3)
LX = RX0 + 5 * CWW + 20
for k, (nm, tops, col_, sub) in enumerate([("logit lens", top_log, ORANGE, "W_{U}·h^{(ℓ)}"),
                                           ("tuned lens", top_tun, GREEN, "W_{U}·(A_{ℓ}h + b_{ℓ})")]):
    x0 = LX + k * 140
    N(x0, RY0 - 10, f"{nm}：{sub}", col_, 9.5, weight="bold")
    for l_ in range(L):
        yy = RY0 + (L - 1 - l_) * CH
        w_, p_ = tops[l_]
        good = w_ == "Paris"
        f.rect(x0, yy, 64, 20, col_, "none", 0, 3, op=0.12 + 0.7 * p_)
        f.rect(x0, yy, 64, 20, "none", col_ if good else RED, 1 if good else 1.4, 3)
        N(x0 + 32, yy + 14, w_, INK if good else RED, 9.5, "middle", "bold")
        N(x0 + 70, yy + 14, f"{p_:.2f}", MUTED, 9)
N(LX, RY0 + L * CH + 14, "红框 = top-1 不是 Paris；底色深浅 = 概率", MUTED, 9.5)
N(LX, RY0 + L * CH + 30, f"logit lens 早层 top-1 是“{top_log[0][0]}”：层间基没对齐最终层", RED, 9.5, weight="bold")
# b 同坐标：KL
KX = 640
vsep(KX - 24, c + 20, c + 270)
H(KX, c + 30, "b. 同一坐标：每层读出与最终输出的 KL（越低越像最终预测）")
KX0, KY0, KW, KH = KX + 40, c + 50, 440, 150
axes(KX0, KY0, KW, KH, "层 ℓ", "KL(p_{final} ‖ p_{lens})")
kmax = 2.0
for v in [0, 1, 2]:
    N(KX0 - 6, KY0 + KH - v / kmax * KH + 4, f"{v}", MUTED, 9, "end")
lxk = lambda l_: KX0 + 20 + l_ * (KW - 40) / (L - 1)  # noqa: E731
for l_ in range(L):
    N(lxk(l_), KY0 + KH + 14, f"{l_}", MUTED, 9, "middle")
for arr, col_, lab in [(kl_log, ORANGE, "logit lens"), (kl_tun, GREEN, "tuned lens")]:
    poly([(lxk(l_), KY0 + KH - min(v, kmax) / kmax * KH) for l_, v in enumerate(arr)], col_, 2.2)
    for l_, v in enumerate(arr):
        f.dot(lxk(l_), KY0 + KH - min(v, kmax) / kmax * KH, 2.8, col_, col_)
N(lxk(1) + 8, KY0 + KH - kl_log[1] / kmax * KH - 8, f"logit lens：ℓ1 KL {kl_log[1]:.2f}", ORANGE, 10, weight="bold")
N(lxk(3.5), KY0 + 40, f"tuned lens：ℓ0 {kl_tun[0]:.2f} → ℓ2 {kl_tun[2]:.2f}", GREEN, 10, weight="bold")
N(KX, KY0 + KH + 40, "logit lens = tuned lens 取 A_{ℓ}=I、b_{ℓ}=0 的特例；tuned lens 用 KL 对齐最终层分布来训", MUTED, 9.5)
# c 探针 + 控制任务
py = c + 300
hsep(py - 12)
H(60, py + 6, "c. 探针：同一残差流上训逻辑回归，真任务（概念方向）vs 控制任务（每个词型随机标签）——差值才是“选择性”（算得）")
PX0, PY0, PW, PH = 100, py + 30, 440, 140
axes(PX0, PY0, PW, PH, "层 ℓ", "测试准确率")
lyp = lambda v: PY0 + PH - (v - 0.4) / 0.6 * PH  # noqa: E731
for v in [0.4, 0.6, 0.8, 1.0]:
    N(PX0 - 6, lyp(v) + 4, f"{v:.1f}", MUTED, 9, "end")
lxp = lambda l_: PX0 + 20 + l_ * (PW - 40) / (L - 1)  # noqa: E731
for l_ in range(L):
    N(lxp(l_), PY0 + PH + 14, f"{l_}", MUTED, 9, "middle")
f.path("M" + " L".join(f"{lxp(l_):.1f} {lyp(v):.1f}" for l_, v in enumerate(acc_true)) + " L" +
       " L".join(f"{lxp(l_):.1f} {lyp(v):.1f}" for l_, v in reversed(list(enumerate(acc_ctrl)))) + " Z", "none", 0, fill="rgba(62,154,92,0.12)")
for arr, col_ in [(acc_true, BLUE), (acc_ctrl, GRAY)]:
    poly([(lxp(l_), lyp(v)) for l_, v in enumerate(arr)], col_, 2.2, dash=col_ == GRAY)
    for l_, v in enumerate(arr):
        f.dot(lxp(l_), lyp(v), 2.8, col_, col_)
N(lxp(4) + 6, lyp(acc_true[4]) - 10, f"真任务 ℓ4：{acc_true[4]:.2f}", BLUE, 10, weight="bold")
N(lxp(1) + 6, lyp(acc_ctrl[1]) + 18, f"控制任务 ℓ1：{acc_ctrl[1]:.2f}", GRAY, 10, weight="bold")
N(lxp(5), lyp(0.5), f"选择性 ℓ5 = {acc_true[5] - acc_ctrl[5]:+.2f}", GREEN, 10, "middle", "bold")
N(PX0 + PW + 16, PY0 + 20, "控制任务 ≈ 0.6：线性探针背不下", GREEN, 10, weight="bold")
N(PX0 + PW + 16, PY0 + 36, "200 个词型的随机标签 → 选择性高", GREEN, 10)
N(PX0 + PW + 16, PY0 + 52, "探针越复杂越会“自己学会”", MUTED, 9.5)
N(PX0 + PW + 16, PY0 + 80, "可解码 ≠ 模型真在用", RED, 10, weight="bold")
N(PX0 + PW + 16, PY0 + 96, "→ 交给 ⑤ 做因果干预", MUTED, 9.5)
EX = 790
vsep(EX - 20, py, py + 270)
H(EX, py + 32, "e. 之后的改进（每条对准一个弱点）")
imp = [("控制任务 2019", "探针可能在背 → 随机标签作基线", "结论更可信", GRAY),
       ("CCS 2022", "无标签：用逻辑一致性找真值方向", "读出“知道但没说”", BLUE),
       ("世界模型探针 2023", "Llama-2 隐状态线性回归经纬度", "时空坐标可读出", BLUE),
       ("tuned lens 2023", "logit lens 早层失真 → 每层仿射", "可做异常检测", GREEN),
       ("Do Llamas… 2024", "多语模型中间层", "常对应英语词", ORANGE),
       ("Patchscopes 2024", "把隐状态补进解释提示", "统一多种检查", PURPLE)]
for k, (nm, what, eff, col_) in enumerate(imp):
    yy = py + 46 + k * 36
    f.rect(EX, yy, 352, 32, col_, "none", 0, 6, op=0.08)
    N(EX + 8, yy + 13, nm, col_, 10, weight="bold")
    N(EX + 344, yy + 13, "→ " + eff, GREEN, 9.5, "end", "bold")
    N(EX + 8, yy + 27, what, INK, 9.5)
y = y0 + H4 + 20

# ================= 玩具网络：激活修补 vs 归因修补 vs 对称替换 + ACDC（现算） =================
r2 = np.random.default_rng(7)
nL, nC, dd = 3, 8, 6
Wt = [[r2.normal(size=(dd, dd)) * 0.7 for _ in range(nC)] for _ in range(nL)]
vout = r2.normal(size=dd)


def run(x, patch=None):
    acts = {}
    h = x.copy()
    for l_ in range(nL):
        outs = []
        for i in range(nC):
            a = np.tanh(Wt[l_][i] @ h) * (0.25 if i > 2 else 1.0)
            if patch and (l_, i) in patch:
                a = patch[(l_, i)]
            acts[(l_, i)] = a
            outs.append(a)
        h = h + sum(outs) * 0.5
    return 4 * np.tanh(vout @ h / 4), acts


xk_ = r2.normal(size=dd)
xc_ = xk_ + r2.normal(size=dd) * 1.5
xsym = xc_.copy()
xsym[:2] = xk_[:2]
xsym[2:4] = -xc_[2:4] * 0.3
mc, ac = run(xc_)
mk, ak = run(xk_)
ms, asy = run(xsym)
keys = list(ac)
ex_n, ap_n, ex_s = [], [], []
for key in keys:
    ex_n.append(run(xk_, {key: ac[key]})[0] - mk)
    ex_s.append(run(xsym, {key: ac[key]})[0] - ms)
    g = np.zeros(dd)
    for j in range(dd):
        a2 = ak[key].copy()
        a2[j] += 1e-4
        g[j] = (run(xk_, {key: a2})[0] - mk) / 1e-4
    ap_n.append(float((ac[key] - ak[key]) @ g))
ex_n, ap_n, ex_s = np.array(ex_n), np.array(ap_n), np.array(ex_s)
corr = float(np.corrcoef(ex_n, ap_n)[0, 1])
gap = mc - mk


def circuit_faith(tau):
    keep = {k_ for k_, v in zip(keys, ex_n) if abs(v) >= tau}
    patch = {k_: ak[k_] for k_ in keys if k_ not in keep}
    m_ = run(xc_, patch)[0] if patch else mc
    return len(keep), (m_ - mk) / gap


taus = [0.0, 0.02, 0.05, 0.1, 0.2, 0.4]
acdc = [circuit_faith(t_) for t_ in taus]

# ================= ⑤ 因果 =================
H5 = 760
y0 = y
c = f.section(y, H5, "⑤ 因果族：把干净激活补进损坏运行看输出恢复多少；归因修补用一阶梯度一次反传近似全部组件，ACDC 按效应剪出电路",
              "EV.8.4 · EV.8.3 · EV.8.6")
H(60, c + 8, "a. 一步步：ROME 因果追踪（主语加噪 → 逐个 (层, 位置) 补回干净激活）")
runs = [("干净", ["The", "Eiffel", "Tower", "is", "in"], "Paris 0.80", GREEN, set()),
        ("损坏", ["The", "≋≋≋", "≋≋≋", "is", "in"], "Paris 0.04", RED, {1, 2})]
for k, (nm, ts, out, col_, noisy) in enumerate(runs):
    yy = c + 24 + k * 30
    N(92, yy + 15, nm, col_, 10.5, "end", "bold")
    for j, t_ in enumerate(ts):
        f.rect(100 + j * 50, yy, 46, 22, "#FDE2E1" if j in noisy else "#F6F7F9", RED if j in noisy else GRAY, 1, 3)
        N(123 + j * 50, yy + 15, t_, RED if j in noisy else INK, 9.5, "middle", "bold")
    f.arrow(352, yy + 11, 374, yy + 11, INK, 1.2)
    N(380, yy + 15, out, col_, 10.5, weight="bold")
HX, HY = 132, c + 104
NLh = 10
vals = []
for l_ in range(NLh):
    for j in range(5):
        vals.append(math.exp(-((l_ - 4) ** 2) / 4) if j == 2 else (0.15 + 0.08 * l_ if j == 4 else 0.03))
f.cells(HX, HY, vals, cw=34, ch=13, cols=5, gap=2, hot={4 * 5 + 2, 5 * 5 + 2})
for j, p_ in enumerate(["The", "Eiffel", "Tower*", "is", "in"]):
    N(HX + j * 36 + 17, HY + NLh * 15 + 12, p_, RED if j == 2 else MUTED, 9, "middle", "bold" if j == 2 else "normal")
for l_ in [0, 4, 9]:
    N(HX - 6, HY + l_ * 15 + 11, f"ℓ{l_}", MUTED, 9, "end")
N(HX + 196, HY + 50, "中层 MLP × 主语末 token", RED, 10.5, weight="bold")
N(HX + 196, HY + 66, "补回 → Paris 回来（示意格）", RED, 10)
N(HX + 196, HY + 84, "→ 事实存在这里，可编辑（KR.5）", MUTED, 9.5)
N(HX + 196, HY + 110, "IE(c) = m(损坏 | c ← 干净) − m(损坏)", INK, 10, weight="bold")
N(HX + 196, HY + 126, "归因：IE ≈ (a_{干净} − a_{损坏})·∂m/∂a", PURPLE, 10, weight="bold")
# b 同坐标：三种测法
BX = 600
vsep(BX - 22, c + 4, c + 290)
H(BX, c + 8, f"b. 同一个玩具网络（3 层 × 8 个组件），三种测法画在同一坐标（算得）")
CX0, CY0, CW_, CH_ = BX + 30, c + 30, 500, 170
f.line(CX0, CY0 + CH_ / 2, CX0 + CW_, CY0 + CH_ / 2, GRAY)
f.line(CX0, CY0, CX0, CY0 + CH_, GRAY)
vm = max(abs(ex_n).max(), abs(ex_s).max(), abs(np.array(ap_n)).max()) * 1.05
lyc = lambda v: CY0 + CH_ / 2 - v / vm * CH_ / 2  # noqa: E731
bwc = CW_ / len(keys)
for v in [-2, -1, 0, 1, 2]:
    if abs(v) <= vm:
        N(CX0 - 6, lyc(v) + 4, f"{v:g}", MUTED, 9, "end")
for i, k_ in enumerate(keys):
    xx = CX0 + i * bwc
    f.rect(xx + 2, min(lyc(ex_n[i]), lyc(0)), bwc * 0.42, abs(lyc(ex_n[i]) - lyc(0)), BLUE, "none", 0, 1, op=0.85)
    f.rect(xx + 2 + bwc * 0.44, min(lyc(ex_s[i]), lyc(0)), bwc * 0.42, abs(lyc(ex_s[i]) - lyc(0)), ORANGE, "none", 0, 1, op=0.75)
    f.dot(xx + bwc * 0.24, lyc(ap_n[i]), 2.6, "#FFFFFF", PURPLE, 1.5)
for l_ in range(nL):
    N(CX0 + (l_ * nC + 4) * bwc, CY0 + CH_ + 14, f"第 {l_ + 1} 层 8 个组件", MUTED, 9, "middle")
    if l_:
        f.line(CX0 + l_ * nC * bwc, CY0, CX0 + l_ * nC * bwc, CY0 + CH_, "#E3E6EB", 1, dash=True)
N(CX0 - 6, CY0 - 6, "Δm", MUTED, 9.5, "end")
worst = int(np.argmax(np.abs(ex_n - ap_n)))
N(CX0 + worst * bwc + 14, lyc(ex_n[worst]) + 4, f"饱和处一阶近似偏差最大：精确 {ex_n[worst]:.2f} vs 近似 {ap_n[worst]:.2f}", PURPLE, 9.5, weight="bold")
ly_l = CY0 + CH_ + 30
for k, (lab, col_) in enumerate([("激活修补（高斯噪声基线）", BLUE), ("激活修补（对称替换基线）", ORANGE), ("归因修补（梯度近似）", PURPLE)]):
    f.rect(CX0 + k * 172, ly_l, 10, 10, col_, "none", 0, 2)
    N(CX0 + 14 + k * 172, ly_l + 9, lab, col_, 9.5, weight="bold")
rank_n = set(np.argsort(-np.abs(ex_n))[:3])
rank_s = set(np.argsort(-np.abs(ex_s))[:3])
N(BX, ly_l + 32, f"归因 vs 精确：相关 {corr:.2f}；代价 {len(keys) + 2} 次前向 → 2 次前向 + 1 次反传", PURPLE, 10, weight="bold")
N(BX, ly_l + 48, f"换基线，前 3 关键组件重合 {len(rank_n & rank_s)}/3 → 必须报告基线（最佳实践 2023）", ORANGE, 10, weight="bold")
# c ACDC
ay = c + 330
hsep(ay - 14)
H(60, ay + 4, "c. ACDC：剪掉效应 < τ 的组件，剩下的电路复现多少行为（算得）")
AX0, AY0, AW, AH = 100, ay + 26, 380, 130
axes(AX0, AY0, AW, AH, "阈值 τ", "")
lxa = lambda i: AX0 + 20 + i * (AW - 40) / (len(taus) - 1)  # noqa: E731
for i, t_ in enumerate(taus):
    N(lxa(i), AY0 + AH + 14, f"{t_:g}", MUTED, 9, "middle")
pts_k = [(lxa(i), AY0 + AH - k_ / len(keys) * AH) for i, (k_, _) in enumerate(acdc)]
pts_f = [(lxa(i), AY0 + AH - min(max(fa, 0), 1.2) / 1.2 * AH) for i, (_, fa) in enumerate(acdc)]
poly(pts_k, BLUE, 2.2)
poly(pts_f, GREEN, 2.2)
for i, ((k_, fa), pk, pf_) in enumerate(zip(acdc, pts_k, pts_f)):
    f.dot(*pk, 3, BLUE, BLUE)
    f.dot(*pf_, 3, GREEN, GREEN)
    if i in (0, 3, 5):
        N(pk[0], pk[1] - 8, f"{k_} 个", BLUE, 9.5, "middle", "bold")
        N(pf_[0], pf_[1] + 16, f"{fa * 100:.0f}%", GREEN, 9.5, "middle", "bold")
N(AX0 + AW + 12, AY0 + 30, "蓝：保留组件数（满 24）", BLUE, 10, weight="bold")
N(AX0 + AW + 12, AY0 + 48, "绿：忠实度 =", GREEN, 10, weight="bold")
N(AX0 + AW + 12, AY0 + 64, "(m_{电路} − m_{损坏}) /", GREEN, 9.5)
N(AX0 + AW + 12, AY0 + 80, "(m_{干净} − m_{损坏})", GREEN, 9.5)
N(AX0 + AW + 12, AY0 + 104, "τ 太大 → 电路缺件", RED, 10, weight="bold")
# d 归纳头 + 电路
IX = 680
vsep(IX - 22, ay, ay + 360)
H(IX, ay + 4, "d. 电路的样子：归纳头 [A][B] … [A] → [B]")
seq = ["Harry", "Potter", "was", "a", "wizard", ".", "Harry", "?"]
for j, t_ in enumerate(seq):
    col_ = BLUE if t_ == "Harry" else (GREEN if t_ == "Potter" else GRAY)
    f.rect(IX + j * 56, ay + 54, 50, 22, "#FFFFFF", col_, 1.4 if col_ != GRAY else 0.8, 4)
    N(IX + j * 56 + 25, ay + 69, t_, col_, 9.5, "middle", "bold")
f.curve(IX + 6 * 56 + 25, ay + 52, IX + 1 * 56 + 25, ay + 52, bend=24, color=ORANGE)
N(IX + 3.5 * 56 + 25, ay + 30, "① 前一 token 头写位置，归纳头找上次 Harry 的下一个", ORANGE, 9.5, "middle", "bold")
f.curve(IX + 1 * 56 + 25, ay + 78, IX + 7 * 56 + 25, ay + 78, bend=20, color=GREEN)
N(IX + 4 * 56 + 25, ay + 112, "② 把 Potter 复制到 ? 处", GREEN, 10, "middle", "bold")
N(IX, ay + 136, "形成时 ICL 能力同步相变；attention sink：softmax 必须归一，", MUTED, 9.5)
N(IX, ay + 150, "多余概率倒给首 token → StreamingLLM", MUTED, 9.5)
N(IX, ay + 172, "注意力权重可换掉而输出不变 → 权重 ≠ 解释，要 b 的因果验证", RED, 10, weight="bold")
N(IX, ay + 200, "IOI 电路（GPT-2 small）：约 26 个头分几类（分组人数示意）", INK, 10.5, weight="bold")
xx = IX
for nm, n_, col_ in [("重复名检测", 4, PURPLE), ("S 抑制头", 6, ORANGE), ("名称移动头", 8, GREEN), ("其他", 8, GRAY)]:
    for j in range(n_):
        f.dot(xx + j * 9 + 4, ay + 218, 3.6, col_, col_)
    N(xx + n_ * 4.5, ay + 238, nm, col_, 9.5, "middle", "bold")
    xx += n_ * 9 + 26
# e 演进
ey = ay + 200
H(60, ey + 4, "e. 之后的改进")
imp = [("路径修补 2022", "只沿指定路径补 → 还原 IOI 电路", PURPLE), ("归因修补 2023", "一阶近似，一次反传扫全部组件", PURPLE),
       ("最佳实践 2023", "噪声 vs 对称替换改结论 → 报告基线", ORANGE), ("ACDC 2023", "按修补效应自动剪边，复现已知电路", BLUE),
       ("归因图 2025", "跨层 transcoder 特征当节点：追多跳推理、押韵规划", GREEN)]
for k, (nm, what, col_) in enumerate(imp):
    yy = ey + 16 + k * 26
    f.rect(60, yy, 116, 20, col_, "none", 0, 10, op=0.14)
    N(68, yy + 14, nm, col_, 9.5, weight="bold")
    N(186, yy + 14, what, INK, 9.5)
y = y0 + H5 + 20

# ================= SAE 玩具（现算） =================
r3 = np.random.default_rng(11)
dS, FS, NSS, K = 20, 40, 500, 3
Dd = r3.normal(size=(FS, dS))
Dd /= np.linalg.norm(Dd, axis=1, keepdims=True)
Z = np.zeros((NSS, FS))
for n_ in range(NSS):
    idx = r3.choice(FS, K, replace=False)
    Z[n_, idx] = r3.uniform(0.5, 1.5, K)
X = Z @ Dd
pre = X @ Dd.T
TH = float(np.quantile(np.maximum(pre, 0), 1 - K / FS))
codes = {"L1（软阈值）": np.maximum(pre - TH, 0), "JumpReLU": np.where(pre > TH, pre, 0),
         "TopK（k=3）": np.where(pre >= np.sort(pre, 1)[:, [-K]], pre, 0) * (pre > 0)}


def metrics(f_):
    act, on = Z > 0, f_ > 1e-6
    return (on.sum(1).mean(), (((f_ @ Dd - X) ** 2).sum(1) / (X ** 2).sum(1)).mean(), (f_[act] / Z[act]).mean(),
            (on & act).sum() / act.sum())


MET = {k_: metrics(v) for k_, v in codes.items()}

# ================= ⑥ SAE =================
H6 = 640
y0 = y
c = f.section(y, H6, "⑥ SAE 族：同一个编码 z = W_{e}x，只换激活函数；L1 把值整体压小（收缩），TopK / JumpReLU 不压值、只管留几个",
              "EV.8.5 · EV.8.6")
H(60, c + 8, "a. 为什么要拆：2 维里塞 3 个稀疏特征（叠加，示意）")
f.plane(140, c + 96, 54, [(math.pi / 2, 0.95, BLUE, "城市"), (math.pi / 2 + 2.09, 0.95, ORANGE, "代码"), (math.pi / 2 + 4.19, 0.95, GREEN, "桥")])
N(60, c + 176, "特征数 > 维度，近正交方向压缩存", MUTED, 9.5)
N(60, c + 192, "→ 单个神经元多义", RED, 10, weight="bold")
sx0 = 260
my = c + 100
f.vec(sx0, my - 44, n=8, kind="emb", cell=11, vertical=True, name="x")
f.trap(sx0 + 22, my, 62, 88, 150, "idx", "W_{e}")
fe = [0, 0, 0.9, 0, 0, 0, 0, 0.4, 0, 0, 0, 0, 0, 0.7, 0, 0]
for i, v in enumerate(fe):
    f.rect(sx0 + 92, my - 72 + i * 9, 12, 8, GREEN if v else "#FFFFFF", GREEN, 0.7)
N(sx0 + 98, my - 78, "f", INK, 10.5, "middle", "bold")
f.trap(sx0 + 112, my, 62, 150, 88, "idx", "W_{d}")
f.vec(sx0 + 182, my - 44, n=8, kind="emb", cell=11, vertical=True, name="x̂")
N(sx0, c + 192, "L = ‖x − x̂‖² + λ‖f‖₁（L1 版）", INK, 10, weight="bold")
# b 激活函数同坐标
BX = 520
vsep(BX - 22, c + 4, c + 230)
H(BX, c + 8, f"b. 同一坐标：编码值 z → 特征激活 f（阈值 θ = {TH:.2f}，按 L0 = 3 定，算得）")
FX0, FY0, FW, FH = BX + 40, c + 30, 300, 170
axes(FX0, FY0, FW, FH, "z = W_{e}x", "f")
zx = lambda z: FX0 + z / 1.6 * FW  # noqa: E731
zy = lambda v: FY0 + FH - v / 1.6 * FH  # noqa: E731
for v in [0, 0.5, 1.0, 1.5]:
    N(zx(v), FY0 + FH + 14, f"{v:g}", MUTED, 9, "middle")
    N(FX0 - 6, zy(v) + 4, f"{v:g}", MUTED, 9, "end")
poly([(zx(0), zy(0)), (zx(1.6), zy(1.6))], GRAY, 1.2, dash=True)
poly([(zx(0), zy(0)), (zx(TH), zy(0)), (zx(1.6), zy(1.6 - TH))], RED, 2.4)
poly([(zx(TH), zy(TH)), (zx(1.6), zy(1.6))], BLUE, 2.4)
poly([(zx(0), zy(0) - 1.5), (zx(TH), zy(0) - 1.5)], BLUE, 2.4)
f.line(zx(TH), zy(0), zx(TH), zy(TH), BLUE, 1.2, dash=True)
N(zx(1.6) + 4, zy(1.6) + 4, "ReLU（不稀疏）", GRAY, 9.5)
N(zx(1.25), zy(1.25 - TH) + 16, "L1：f = max(0, z − θ)", RED, 10, weight="bold")
N(zx(0.62), zy(1.25), "JumpReLU：z > θ 才留，", BLUE, 10, "start", "bold")
N(zx(0.62), zy(1.25) + 14, "留下就原值", BLUE, 10, "start", "bold")
N(FX0 + FW + 16, FY0 + 40, "TopK：阈值 = 每个样本", PURPLE, 10, weight="bold")
N(FX0 + FW + 16, FY0 + 56, "第 k 大的 z，随样本变", PURPLE, 10)
N(FX0 + FW + 16, FY0 + 72, "→ L0 恒为 k", PURPLE, 10)
N(FX0 + FW + 16, FY0 + 108, "红线比对角线低 θ：", RED, 10, weight="bold")
N(FX0 + FW + 16, FY0 + 124, "每个活特征都被少算 θ", RED, 10)
# c 一个样本 + 指标
cy_ = c + 248
hsep(cy_ - 12)
smp = 2
act_idx = np.where(Z[smp] > 0)[0]
show = sorted(set(act_idx) | set(np.argsort(-pre[smp])[:5]))
H(60, cy_ + 6, f"c. 同一个样本（真激活 {len(act_idx)} 个），三种激活函数解出的特征值；只画真特征和最容易误触发的几个（算得）")
rows_ = [("真值", Z[smp], INK)] + [(k_, v[smp], col_) for (k_, v), col_ in zip(codes.items(), [RED, BLUE, PURPLE])]
for k, (nm, vec_, col_) in enumerate(rows_):
    x0 = 60 + k * 270
    N(x0 + 60, cy_ + 162, nm, col_, 10.5, "middle", "bold")
    f.line(x0, cy_ + 132, x0 + 230, cy_ + 132, "#C3C9D3")
    for j, fi in enumerate(show):
        v = float(vec_[fi])
        hb = v / 1.6 * 90
        true_on = fi in act_idx
        f.rect(x0 + j * 25, cy_ + 132 - hb, 19, max(hb, 0.6), col_ if true_on else ORANGE, "none", 0, 2, op=0.85)
        if v > 0.02:
            N(x0 + j * 25 + 9.5, cy_ + 128 - hb, f"{v:.2f}", col_ if true_on else ORANGE, 8.5, "middle", "bold")
        N(x0 + j * 25 + 9.5, cy_ + 144, f"#{fi}", MUTED, 8, "middle")
N(60, cy_ + 182, "橙柱 = 不该亮的特征被误触发；JumpReLU/TopK 的值比真值大 = 叠加干扰也算进来了", ORANGE, 9.5, weight="bold")
# 指标表
TY = cy_ + 212
H(60, TY, "d. 500 个样本平均（L0 都调到 ≈ 3，算得）")
cols_ = ["L0", "相对重建误差", "活特征保留幅度", "召回"]
for j, cn in enumerate(cols_):
    N(240 + j * 110, TY + 22, cn, MUTED, 9.5, "middle", "bold")
for k, ((nm, (l0, mse, shr, rec)), col_) in enumerate(zip(MET.items(), [RED, BLUE, PURPLE])):
    yy = TY + 44 + k * 20
    N(170, yy, nm, col_, 10.5, "end", "bold")
    for j, v in enumerate([f"{l0:.1f}", f"{mse:.2f}", f"{shr * 100:.0f}%", f"{rec * 100:.0f}%"]):
        N(240 + j * 110, yy, v, RED if (j == 2 and k == 0) else INK, 10.5, "middle", "bold")
N(700, TY, "e. 之后的改进（每条对准一个弱点）", INK, 11, weight="bold")
for k, s_ in enumerate(["TopK 2024：L1 收缩、死特征 → 直接留 k 个，给出缩放律", "JumpReLU / Gemma Scope 2024：阈值激活 + 开放全层 SAE",
                        "transcoder / crosscoder 2024：替 MLP 计算、跨层对齐 → 归因图节点", "Scaling Monosemanticity：Claude 3 Sonnet 最多约 3,400 万特征"]):
    N(700, TY + 22 + k * 18, s_, [PURPLE, BLUE, GREEN, DARK][k], 9.5, weight="bold")
y = y0 + H6 + 20

# ================= steering 玩具（现算） =================
r4 = np.random.default_rng(5)
v_true = np.array([math.cos(0.5), math.sin(0.5)])
hp = r4.normal(size=(14, 2)) * 0.18 + np.array([0.15, 0.2]) + 0.55 * v_true
hm = r4.normal(size=(14, 2)) * 0.18 + np.array([0.15, 0.2]) - 0.25 * v_true
vdir = hp.mean(0) - hm.mean(0)
vhat = vdir / np.linalg.norm(vdir)
proj_p = float(np.mean(hp @ vhat))
proj_m = float(np.mean(hm @ vhat))

# ================= ⑦ steering =================
H7 = 380
y0 = y
c = f.section(y, H7, "⑦ 表征工程：找到概念方向 v，加上它诱导行为、投影掉它消除行为；不改权重，但 α 太大伤流畅度",
              "EV.8.7")
H(60, c + 8, "a. 同一组激活上的三种操作（2 维玩具，算得）")
PCX, PCY, PS = 210, c + 150, 110
f.line(PCX - PS, PCY, PCX + PS, PCY, "#E3E6EB")
f.line(PCX, PCY - PS, PCX, PCY + PS * 0.6, "#E3E6EB")
for p in hp:
    f.dot(PCX + p[0] * PS, PCY - p[1] * PS, 2.6, RED, RED)
for p in hm:
    f.dot(PCX + p[0] * PS, PCY - p[1] * PS, 2.6, GRAY, GRAY)
mpp, mmm = hp.mean(0), hm.mean(0)
f.arrow(PCX + mmm[0] * PS, PCY - mmm[1] * PS, PCX + mpp[0] * PS, PCY - mpp[1] * PS, PURPLE, 2.2)
N(PCX + mpp[0] * PS + 8, PCY - mpp[1] * PS - 8, "h₊（会拒答的输入）", RED, 10, weight="bold")
N(PCX + mmm[0] * PS - 4, PCY - mmm[1] * PS + 20, "h₋（不拒答）", GRAY, 10, "end", "bold")
N((PCX * 2 + (mpp[0] + mmm[0]) * PS) / 2 + 10, PCY - (mpp[1] + mmm[1]) / 2 * PS + 16, "v = 均值差", PURPLE, 10, weight="bold")
N(60, c + 276, f"沿 v 的投影：h₊ 均值 {proj_p:.2f} · h₋ 均值 {proj_m:.2f}", INK, 10, weight="bold")
OX = 400
ops = [("加法（RepE / CAA）", "h ← h + α·v", f"h₋ 沿 v 投影 {proj_m:.2f} → {proj_m + np.linalg.norm(vdir):.2f}（α=1）", "诱导拒答 / 诚实等", PURPLE),
       ("方向消去", "h ← h − (v̂ᵀh)·v̂", "两组沿 v 的投影都变 0.00", "拒答消失 → 对齐可能很浅", RED),
       ("ITI（头级）", "只在少数头沿真值方向偏移", "其余维度不动", "TruthfulQA 真实性显著提升", GREEN)]
for k, (nm, form, num, eff, col_) in enumerate(ops):
    yy = c + 30 + k * 62
    f.rect(OX, yy, 380, 54, col_, "none", 0, 8, op=0.08)
    N(OX + 10, yy + 18, nm, col_, 11, weight="bold")
    N(OX + 180, yy + 18, form, INK, 10.5, weight="bold")
    N(OX + 10, yy + 36, num, MUTED, 9.5)
    N(OX + 370, yy + 48, "→ " + eff, GREEN if k != 1 else RED, 9.5, "end", "bold")
N(OX, c + 232, "三者用同一个 v：差别只在“加多少、加在哪、还是投影掉”", INK, 10, weight="bold")
N(OX, c + 250, "SAE 特征方向（⑥）也能直接当 v 用，如“金门大桥”", MUTED, 9.5)
AXX = 830
vsep(AXX - 22, c + 4, c + 310)
H(AXX, c + 8, "b. α 越大：目标越强、流畅度越差（示意）")
ax0, ay0 = AXX + 20, c + 160
f.line(ax0, ay0, ax0 + 280, ay0, GRAY)
f.line(ax0, ay0, ax0, ay0 - 110, GRAY)
poly([(ax0 + t * 28, ay0 - 100 * (1 - math.exp(-t / 2.5))) for t in range(11)], GREEN, 2)
poly([(ax0 + t * 28, ay0 - 96 / (1 + math.exp((t - 6) / 1.2))) for t in range(11)], RED, 2)
f.rect(ax0 + 2.5 * 28, ay0 - 110, 2 * 28, 110, GREEN, "none", 0, 0, op=0.08)
N(ax0 + 3.5 * 28, ay0 + 16, "可用区", GREEN, 9.5, "middle", "bold")
N(ax0 + 280, ay0 - 100, "目标行为", GREEN, 10, "end", "bold")
N(ax0 + 280, ay0 - 14, "流畅度", RED, 10, "end", "bold")
N(ax0 + 280, ay0 + 16, "α", MUTED, 11, "end", "bold")
N(AXX, c + 214, "e. 之后", INK, 11, weight="bold")
for k, (s_, col_) in enumerate([("RepE 2023 → ITI 2023：只动少数头", GREEN), ("CAA 2024：Llama 2 上控多种行为", PURPLE),
                                ("拒答单一方向 2024：消去即去拒答", RED), ("persona vectors 2025：训练中预警人格漂移", BLUE)]):
    N(AXX, c + 236 + k * 18, s_, col_, 9.5, weight="bold")
y = y0 + H7 + 20

y = lineage_panel(f, y, "EV3", "⑧")
finish(f, y, "EV3",
       f"账本：模拟 30 题 × 4 次：pass_at_2 {pat2:.2f} ≥ mean {mean_s:.2f} ≥ pass_k_2 {pk2:.2f} · 30 题 80% 的 Wilson 区间 [{w30[0] * 100:.0f}%, {w30[1] * 100:.0f}%] · "
       f"σ_d = 0.4（示意）下 MDE：30 题 {mde(30) * 100:.1f} 点、约 {n_need:.0f} 题才到 δ = 5 点 · CUPED ρ = 0.7 → 流量 ×0.51 · "
       f"玩具残差流：logit lens ℓ1 KL {kl_log[1]:.2f}、tuned lens ℓ2 {kl_tun[2]:.2f} · 归因修补与精确修补相关 {corr:.2f} · "
       f"SAE（L0≈3）：L1 活特征只剩 {MET['L1（软阈值）'][2] * 100:.0f}% 幅度，JumpReLU {MET['JumpReLU'][2] * 100:.0f}%，TopK {MET['TopK（k=3）'][2] * 100:.0f}% · "
       "map.json：v3 准确率最高但成本翻倍、faithfulness 很低被拦 · ROME 中层 MLP × 主语末 token · IOI 约 26 个头 · SAE 最多约 3,400 万特征 · "
       "示意：CoT token 倍数、v2/v3 差值、ROME 热力格、IOI 分组人数、steering α 曲线")

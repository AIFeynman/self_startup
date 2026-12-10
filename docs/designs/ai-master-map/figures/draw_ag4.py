"""AG4 自进化：提示与 Harness 自改进，到开放式进化（AG.12–AG.13）。
数字照抄 map.json；以下为代码现算：反馈粒度的修 bug 模拟、选父代概率、UCB 累计遗憾、Beta 置信下界、
门禁接受概率（二项分布）、RSI 回本曲线、AutoResearch 噪声棘轮、贪心 vs MAP-Elites 的地形搜索、GRPO 组内有效梯度率。
三相动力学是示意模型；七层写回的坐标是示意排布；图上都标出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK, text_width  # noqa: E402

GRAY = "#8A94A6"
TEAL = "#0891B2"
f, y = start("AG4", "贯穿例子：让 Agent 自己改好 log_parser.py——先改提示 / harness，再改代码，最后才动权重")
y = graph_panel(
    f, y, "AG4", "① 图谱：反馈喂给搜索，搜索产出改动，改动过闸门才写回；越往右改的东西越深、越贵、越险",
    lanes=[("Layer 1 · 文本：提示 / 技能 / 记忆", 0, 2), ("Layer 2 · 代码：harness / 算法", 2, 3),
           ("Layer 3 · 权重与递归", 3, 4)],
    pos={"AG.12.1": (0, 0), "AG.12.2": (1, 0), "AG.12.4": (0, 1), "AG.12.3": (1, 1), "AG.12.5": (1, 2),
         "AG.12.6": (2, 0), "AG.12.7": (2, 1), "AG.13.2": (2, 2), "AG.13.3": (2, 3),
         "AG.13.1": (3, 0), "AG.13.4": (3, 1), "AG.13.5": (3, 2)},
    edges=[("AG.12.1", "AG.12.2", "ASI 喂反思变异", "use"), ("AG.12.2", "AG.12.3", "偏科孩子要合并", "use"),
           ("AG.12.4", "AG.12.2", "固定池 → 反思生成", "evo"), ("AG.12.4", "AG.12.5", "ACE 在线写回", "evo"),
           ("AG.12.5", "AG.12.7", "写回后过闸门", "use"), ("AG.12.6", "AG.12.7", "接受后分级放行", "use"),
           ("AG.12.7", "AG.13.2", "同一条噪声线", "pair"), ("AG.13.2", "AG.13.3", "单链跨不过谷", "evo"),
           ("AG.13.1", "AG.12.6", "第 2 层：代码", "use"),
           ("AG.13.1", "AG.13.4", "最后才动权重", "use"), ("AG.13.4", "AG.13.5", "多代递归会塌缩", "cause"),
           ("AG.13.5", "AG.13.2", "一阶 vs 二阶", "pair")],
    cols=4, rows=4, row_gap=62, ids="AG.12–AG.13 · 12 个知识点")


def t(x, yy, s, size=11, anchor="start", weight="normal", color=INK):
    f.text(x, yy, s, size, anchor, weight, color)


def H(x, yy, s, col=INK, size=12):
    f.text(x, yy, s, size, "start", "bold", col)


def para(x, yy, s, maxw, size=10, color=MUTED, weight="normal", lh=None):
    lh = lh or size + 6
    w_ = maxw
    lines = wrap(s, size, w_, 6)
    while max(len(ln.replace(" ", "")) for ln in lines) > 56:
        w_ *= 0.92
        lines = wrap(s, size, w_, 6)
    for ln in lines:
        f.text(x, yy, ln, size, "start", weight, color)
        yy += lh
    return yy


def node(cx, cy, s, col, w=None, h=26, fill="#fff", size=10.5):
    w = w or text_width(s, size) + 18
    f.rect(cx - w / 2, cy - h / 2, w, h, fill, col, 1.4, 6)
    t(cx, cy + 4, s, size, "middle", "bold", col)
    return w


def sep(yy, x1=48, x2=1152):
    f.line(x1, yy, x2, yy, "#D5DAE1", 1, dash=True)


def vsep(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def poly(pts, col, sw=1.8, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def axes(x0, y0, w, h, xlab="", ylab=""):
    f.line(x0, y0 + h, x0 + w, y0 + h, GRAY)
    f.line(x0, y0, x0, y0 + h, GRAY)
    if xlab:
        t(x0 + w / 2, y0 + h + 28, xlab, 9.5, "middle", "normal", MUTED)
    if ylab:
        t(x0 - 6, y0 - 8, ylab, 9.5, "start", "normal", MUTED)


def legend(x, yy, items, size=10):
    for nm, col, dash in items:
        f.line(x, yy - 4, x + 20, yy - 4, col, 2.2, dash=dash)
        t(x + 25, yy, nm, size, "start", "bold", col)
        x += 30 + text_width(nm, size) + 12


# ================= ② 反馈带宽 =================
rng = np.random.default_rng(7)
RUNS, CALLS = 2000, 40


def sim_feedback(kind):
    fixed = np.zeros((RUNS, CALLS + 1))
    for r_ in range(RUNS):
        done = [False, False, False]
        for c_ in range(1, CALLS + 1):
            left = [i for i in range(3) if not done[i]]
            if left:
                if kind == "scalar":
                    if rng.random() < len(left) / 30:
                        done[left[rng.integers(len(left))]] = True
                elif kind == "diff":
                    b = left[rng.integers(len(left))]
                    if rng.random() < (1 / 30 if b == 1 else 1 / 5):
                        done[b] = True
                elif kind == "asi":
                    for b in left:
                        if rng.random() < 0.8:
                            done[b] = True
            fixed[r_, c_] = sum(done)
    return fixed.mean(0)


FB = {k: sim_feedback(k) for k in ("scalar", "diff", "asi")}
FB["binary"] = np.zeros(CALLS + 1)

y0 = y
HP = 480
y = f.section(y0, HP, "② 进化燃料：同一个坏解析器、同样 40 次评测，0/1 分数一个 bug 都修不掉，完整 ASI 两三步修完 3 个", "AG.12.1")
H(52, y + 8, "a. BUGGY_PARSER 读这行日志（日志示意，3 个 bug）")
segs = [("svc=auth-v2", 0), (" ", None), ("latency=1.25s", 1), (" ", None), ("dur=250ms", 2)]
x = 52
for s_, b in segs:
    w = text_width(s_, 11) + 6
    if b is not None:
        f.rect(x, y + 22, w, 22, "#FDEBD3", ORANGE, 1, 3)
        f.dot(x + w, y + 22, 7, "#fff", ORANGE, 1.2)
        t(x + w, y + 25.5, f"{b + 1}", 9, "middle", "bold", ORANGE)
    t(x + 3, y + 38, s_, 11, "start", "bold" if b is not None else "normal", INK)
    x += w
bugs = [("正则 svc=(\\w+) 不含连字符", "auth-v2 被截成 auth"), ("不处理 1.25s", "re.search 得 None → .group(1) 抛错"),
        ("慢请求阈值写成 >300", "规范要求 >=200")]
for k, (a, b) in enumerate(bugs):
    yy = y + 66 + k * 36
    f.dot(60, yy + 4, 8, "#FDEBD3", ORANGE)
    t(60, yy + 8, f"{k + 1}", 10, "middle", "bold", ORANGE)
    t(76, yy + 8, a, 10.5, "start", "bold", INK)
    t(76, yy + 24, b, 10, "start", "normal", MUTED)
FX = 440
vsep(FX - 18, y + 4, y + 186)
H(FX, y + 8, "b. 评测器回给优化器什么")
t(FX + 316, y + 8, "每条轨迹的信息量（对数）", 10, "start", "normal", MUTED)
t(FX + 600, y + 8, "能指出的 bug", 10, "start", "normal", MUTED)
LV_COL = {"binary": GRAY, "scalar": BLUE, "diff": ORANGE, "asi": GREEN}
levels = [("二值", "pass / fail", 1, set(), "binary"), ("连续标量", "0.60", 4, set(), "scalar"),
          ("字段 diff", "svc:'auth' != 'auth-v2'", 40, {0, 2}, "diff"),
          ("完整 ASI", "报错栈 + diff + 耗时 + 规则提示", 400, {0, 1, 2}, "asi")]
for k, (nm, ex, bits, found, key) in enumerate(levels):
    col = LV_COL[key]
    yy = y + 28 + k * 38
    t(FX, yy + 15, nm, 11, "start", "bold", col)
    f.rect(FX + 80, yy + 2, 220, 20, "#fff", col, 1, 3)
    t(FX + 86, yy + 16, ex, 9.5, "start", "normal", INK)
    w = 30 + 40 * math.log10(bits)
    f.rect(FX + 316, yy + 4, w, 16, col, "none", 0, 2, op=0.8)
    t(FX + 320 + w, yy + 16, ["≤1 bit", "几 bit", "数十 bit", "数百 bit"][k], 10, "start", "bold", col)
    for j in range(3):
        on = j in found
        f.dot(FX + 612 + j * 26, yy + 12, 9, "#FDEBD3" if on else "#fff", ORANGE if on else "#D5DAE1", 1.4)
        t(FX + 612 + j * 26, yy + 16, f"{j + 1}", 9.5, "middle", "bold", ORANGE if on else "#C3C9D3")
t(FX, y + 186, "反思读 ASI 一次修多个约束 ≈ O(log D)；标量 RL 每条 ≤1 bit 要 O(D²) 试错 → 省 10–35 倍采样", 10.5, "start", "bold", GREEN)
sep(y + 200)
# c. 同一坐标系：已修 bug vs 评测次数
CX0, CY0, CW_, CH_ = 90, y + 230, 470, 130
H(52, y + 218, "c. 同一预算下四种反馈的收敛曲线（模拟，规则示意）")
axes(CX0, CY0, CW_, CH_, "评测调用次数（max_metric_calls = 40）", "")
for v in (1, 2, 3):
    yy = CY0 + CH_ - v / 3 * CH_
    f.line(CX0, yy, CX0 + CW_, yy, "#EEF0F3", 0.8)
    t(CX0 - 6, yy + 4, f"{v}", 9.5, "end", "normal", MUTED)
t(CX0 - 6, CY0 + CH_ + 4, "0", 9.5, "end", "normal", MUTED)
f.text(CX0 - 26, CY0 + CH_ / 2, "平均已修 bug", 9.5, "middle", "normal", MUTED, rotate=-90)
for c_ in (0, 10, 20, 30, 40):
    t(CX0 + c_ / 40 * CW_, CY0 + CH_ + 14, f"{c_}", 9.5, "middle", "normal", MUTED)
labs = {"binary": "二值：从不出现 pass", "scalar": "标量", "diff": "字段 diff", "asi": "完整 ASI"}
for key in ("binary", "scalar", "diff", "asi"):
    arr = FB[key]
    pts = [(CX0 + c_ / 40 * CW_, CY0 + CH_ - arr[c_] / 3 * CH_) for c_ in range(CALLS + 1)]
    poly(pts, LV_COL[key], 2.4 if key == "asi" else 1.8, dash=key == "binary")
    lx, ly = pts[-1]
    t(lx + 6, ly + 4 - (6 if key == "binary" else 0), f"{labs[key]} {arr[-1]:.1f}", 10, "start", "bold", LV_COL[key])
NX = 690
vsep(NX - 18, y + 210, y + 380)
H(NX, y + 218, "d. 模拟规则（每次评测提一处改动）")
rules = [("二值", "只有 3 个全修好才 pass → 局部进展看不见、留不住", GRAY),
         ("标量", "30 处候选里盲试，分数涨了才保留", BLUE),
         ("diff", "指出 1、3 所在字段 → 候选缩到 5 处；2 是崩溃仍盲试", ORANGE),
         ("ASI", "栈 + diff + 规则提示，每个 bug 每次 80% 修中", GREEN)]
for k, (nm, s_, col) in enumerate(rules):
    yy = y + 240 + k * 24
    t(NX, yy, nm, 10.5, "start", "bold", col)
    t(NX + 40, yy, s_, 10, "start", "normal", INK)
t(NX, y + 346, f"40 次后：二值 0 · 标量 {FB['scalar'][-1]:.1f} · diff {FB['diff'][-1]:.1f} · ASI {FB['asi'][-1]:.1f}（本例算得）", 10.5, "start", "bold", DARK)
f.verdict(NX, y + 368, False, "ASI 来自 LLM 判官时归因准确率常只有 60%–85%；<50% 原地震荡", 10.5)
t(52, y + 408, "生产评测器：子进程 + timeout + cgroup · 只读挂载禁网 · 栈帧截断首尾 + 脱敏（防 50KB 日志）", 10, "start", "normal", MUTED)
y = y0 + HP + 20

# ================= ③ GEPA =================
scores = np.array([[0.6, 0.5, 0.4, 0.5, 0.4, 0.4], [0.9, 0.8, 0.3, 0.7, 0.2, 0.7],
                   [0.5, 0.4, 0.9, 0.5, 0.5, 0.4], [0.8, 0.7, 0.3, 0.6, 0.2, 0.5]])
names = ["P0 种子", "P1", "P2", "P3"]
best_q = scores.max(0)
wins = (scores == best_q).sum(1)
tot = scores.sum(1)
nC = len(scores)
sel = {}
sel["current_best"] = np.eye(nC)[tot.argmax()]
sel["epsilon_greedy"] = 0.9 * np.eye(nC)[tot.argmax()] + 0.1 / nC
sel["pareto"] = wins / wins.sum()
front = np.where(wins > 0)[0]
topk = front[np.argsort(-tot[front])][:1]
tk = np.zeros(nC)
tk[topk] = wins[topk]
sel["top_k_pareto"] = tk / tk.sum()
SEL_COL = {"current_best": RED, "epsilon_greedy": ORANGE, "pareto": GREEN, "top_k_pareto": PURPLE}

y0 = y
HP = 540
y = f.section(y0, HP, "③ GEPA：按“每题冠军”选父代，偏科专家也有机会；读 ASI 反思出新候选，小批打不赢就丢；偏科孩子三方合并",
              "AG.12.2 · AG.12.3")
H(52, y + 8, "a. 实例级前沿：4 个候选 × 6 道验证题（分数示意）")
CW = 34
for i, row in enumerate(scores):
    yy = y + 36 + i * 28
    t(118, yy + 16, names[i], 10.5, "end", "bold")
    for j, v in enumerate(row):
        bst = v == best_q[j]
        f.rect(126 + j * CW, yy, CW - 3, 23, f"rgba(62,154,92,{0.15 + 0.8 * v:.2f})", RED if bst else "#fff", 1.8 if bst else 0.6, 3)
        f.text(126 + j * CW + (CW - 3) / 2, yy + 16, f"{v:.1f}", 9.5, "middle", "bold", "#fff" if v > 0.6 else INK, halo=v <= 0.6)
    t(340, yy + 16, f"守擂 {wins[i]} 题 · 总 {tot[i]:.1f}" if wins[i] else f"0 题 · 总 {tot[i]:.1f} → 不当父代", 10, "start", "bold",
      GREEN if wins[i] else RED)
for j in range(6):
    t(126 + j * CW + 15, y + 30, f"题{j + 1}", 9, "middle", "normal", MUTED)
t(52, y + 160, "红框 = 该题冠军；P0、P3 一题都没守住", 10, "start", "normal", MUTED)
t(52, y + 176, "支配例：A（90%，200ms）· B（85%，100ms）互不支配，C（82%，250ms）被 A 支配", 9.5, "start", "normal", MUTED)
# b. 选父代概率
H(52, y + 194, "b. 同一张分数表，四种选父代策略的抽样概率（算得）")
BX0, BY0, BH = 80, y + 212, 110
f.line(BX0 - 10, BY0 + BH, BX0 + 4 * 92 - 10, BY0 + BH, GRAY)
for k_, (sk, col) in enumerate(SEL_COL.items()):
    for i in range(nC):
        v = sel[sk][i]
        bx = BX0 + i * 92 + k_ * 18
        f.rect(bx, BY0 + BH - v * BH, 15, max(v * BH, 0.6), col, "none", 0, 2, op=0.85)
        if v > 0.04:
            t(bx + 7.5, BY0 + BH - v * BH - 3, f"{v:.2f}".lstrip("0"), 8.5, "middle", "bold", col)
for i in range(nC):
    t(BX0 + i * 92 + 34, BY0 + BH + 14, names[i], 9.5, "middle", "bold", INK)
lx = 52
for k_, (sk, col) in enumerate(SEL_COL.items()):
    f.rect(lx + (k_ % 2) * 190, BY0 + BH + 26 + (k_ // 2) * 16, 10, 10, col, "none", 0, 2)
    t(lx + 14 + (k_ % 2) * 190, BY0 + BH + 35 + (k_ // 2) * 16, sk, 9.5, "start", "bold", col)
t(52, y + 392, "current_best 永远选 P1 → 多题型易早熟；pareto 按守擂频次加权，", 10, "start", "bold", DARK)
t(52, y + 408, "只赢 2 题的 P2 也有 1/3 机会；前沿过宽再用 top_k_pareto 收（此处 k=1）", 10, "start", "bold", DARK)
# c. 一轮循环
LX = 470
vsep(LX - 18, y + 4, y + 410)
H(LX, y + 8, "c. 一轮反思变异")
steps = [("① 前沿里按频次抽父代", BLUE), ("② 抽小批 2–5 题跑 capture_traces", BLUE), ("③ reflection_lm 读分数 + ASI 写新候选", PURPLE),
         ("④ 同小批验分：打不赢父代直接丢", ORANGE), ("⑤ 通过者跑全量 valset，更新前沿与谱系", GREEN)]
for k, (s_, col) in enumerate(steps):
    yy = y + 24 + k * 42
    f.rect(LX, yy, 290, 28, "#fff", col, 1.4, 6)
    t(LX + 10, yy + 18, s_, 10.5, "start", "bold", col)
    if k < 4:
        f.arrow(LX + 145, yy + 29, LX + 145, yy + 41, INK, 1.1)
f.curve(LX + 292, y + 24 + 4 * 42 + 14, LX + 292, y + 38, -36, GREEN, 1.2)
t(LX, y + 250, "小批 = 1 易误判，= 50 太贵；预算 max_metric_calls 24–200", 10, "start", "normal", MUTED)
t(LX, y + 268, "每隔几轮插一次 MergeProposer 交叉", 10, "start", "normal", MUTED)
t(LX, y + 286, "停止：max_metric_calls / max_reflection_cost / 无提升", 10, "start", "normal", MUTED)
t(LX, y + 304, "大验证集：前沿膨胀 → remove_dominated / top_k_pareto", 10, "start", "normal", MUTED)
t(LX, y + 322, "噪声造假专家 → 低温多次平均或按任务簇建前沿", 10, "start", "normal", MUTED)
f.verdict(LX, y + 348, True, "论文报告：少量调用即超过 RL 权重更新", 10.5)
# d. Merge
MX = 820
vsep(MX - 18, y + 4, y + 410)
H(MX, y + 8, "d. System-Aware Merge：沿谱系找公共祖先")


def cand(cx, cy, nm, route, mask, rc, mc):
    f.rect(cx - 70, cy, 140, 50, "#fff", INK, 1.2, 6)
    t(cx, cy + 14, nm, 10.5, "middle", "bold")
    f.rect(cx - 64, cy + 20, 62, 24, rc[0], rc[1], 1, 3)
    t(cx - 33, cy + 36, route, 9, "middle", "normal", INK)
    f.rect(cx + 2, cy + 20, 62, 24, mc[0], mc[1], 1, 3)
    t(cx + 33, cy + 36, mask, 9, "middle", "normal", INK)


old = ("#F6F7F9", GRAY)
newc = ("#DFF3E4", GREEN)
cand(MX + 160, y + 24, "A（LCA）", "全转人工", "不遮手机号", old, old)
cand(MX + 70, y + 106, "P1", "小额自动退", "不遮手机号", newc, old)
cand(MX + 250, y + 106, "P2", "全转人工", "手机号打码", old, newc)
f.arrow(MX + 130, y + 74, MX + 90, y + 104, GRAY, 1.1)
f.arrow(MX + 190, y + 74, MX + 230, y + 104, GRAY, 1.1)
cand(MX + 160, y + 196, "合并 = 全能版", "小额自动退", "手机号打码", newc, newc)
f.arrow(MX + 70, y + 158, MX + 130, y + 194, GREEN, 1.2)
f.arrow(MX + 250, y + 158, MX + 190, y + 194, GREEN, 1.2)
t(MX, y + 268, "每个模块 m 的规则（对照 LCA）：", 10, "start", "bold", INK)
mrules = [("只 P1 改了", "继承 P1[m]"), ("只 P2 改了", "继承 P2[m]"), ("两者相同", "任取"), ("都改且不同", "取总分高者 / 跳过")]
for k, (a, b) in enumerate(mrules):
    yy = y + 286 + k * 18
    t(MX + 6, yy, a, 10, "start", "normal", INK)
    t(MX + 96, yy, "→ " + b, 10, "start", "bold", GREEN if k < 3 else ORANGE)
t(MX, y + 366, "零 LLM 成本；两父代至少共测 2–5 题防回归", 10, "start", "bold", GREEN)
t(MX, y + 384, "round_robin 每次只改 1 模块；Merge 3–10 次", 10, "start", "normal", MUTED)
sep(y + 424)
t(52, y + 446, "被谁改进：贪心最优 → 帕累托前沿 · 全量验证 → 小批预筛 · LLM 重写合并 → 谱系三方合并", 10.5, "start", "bold", DARK)
t(52, y + 466, "工业：planner 改字段名、executor 读旧字段 → 合并后过集成子集 + JSON Schema 契约", 10, "start", "normal", MUTED)
y = y0 + HP + 20

# ================= ④ 四代提示优化器 + UCB =================
ARMS = np.array([4.2, 4.9, 3.5, 4.0]) / 5
STEPS, BR = 60, 1500


def ucb_regret(c):
    r_ = np.random.default_rng(3)
    reg = np.zeros(STEPS)
    for _ in range(BR):
        n = np.array([10.0, 1, 1, 1])
        s = np.array([4.2 * 10, 3.8, 3.5, 4.0]) / 5
        cum = 0.0
        for st in range(STEPS):
            a = int(np.argmax(s / n + c * np.sqrt(np.log(n.sum()) / n)))
            rew = ARMS[a] + r_.normal(0, 0.2)
            n[a] += 1
            s[a] += rew
            cum += ARMS.max() - ARMS[a]
            reg[st] += cum
    return reg / BR


REG = {c: ucb_regret(c) for c in (0.0, 0.5, 3.0)}
y0 = y
HP = 440
y = f.section(y0, HP, "④ 提示优化器四代：会话内反思 → 组合选臂 → 读 ASI 反思进化 → 在线经验库；选臂要给“试得少的”留探索奖励",
              "AG.12.4")
H(52, y + 8, "a. UCB1 选臂（c = 0.5，N = 11）：均分 + c·√(ln N / n)")
N_ = 11
arms = [("A 店：吃 10 次", 4.2, 10), ("B 店：吃 1 次", 3.8, 1)]
for k, (nm, mu, n) in enumerate(arms):
    bonus = 0.5 * math.sqrt(math.log(N_) / n)
    yy = y + 28 + k * 40
    t(150, yy + 15, nm, 10.5, "end", "bold")
    f.rect(158, yy, mu * 50, 22, BLUE, "none", 0, 2, op=0.75)
    f.text(158 + mu * 25, yy + 15, f"均分 {mu}", 10, "middle", "bold", "#fff", halo=False)
    t(158 + mu * 50 + bonus * 25, yy - 4, f"+{bonus:.2f}", 9.5, "middle", "bold", ORANGE)
    f.rect(158 + mu * 50, yy, bonus * 50, 22, ORANGE, "none", 0, 2, op=0.85)
    t(164 + (mu + bonus) * 50, yy + 15, f"= {mu + bonus:.2f}", 10.5, "start", "bold", GREEN if k else INK)
t(52, y + 122, "→ 选 B：它可能值 4.9；c = 0 纯贪心永远选 A", 10.5, "start", "bold", GREEN)
H(52, y + 152, "b. 从 a 的状态出发（B 真值 4.9，另两店 3.5 / 4.0），再选 60 步的累计遗憾（模拟）")
RX0, RY0, RW, RH = 90, y + 172, 300, 130
axes(RX0, RY0, RW, RH, "步数", "")
rmax = max(v[-1] for v in REG.values()) * 1.05
for v in np.linspace(0, rmax / 1.05, 3):
    yy = RY0 + RH - v / rmax * RH
    t(RX0 - 6, yy + 4, f"{v:.1f}", 9.5, "end", "normal", MUTED)
f.text(RX0 - 32, RY0 + RH / 2, "累计遗憾", 9.5, "middle", "normal", MUTED, rotate=-90)
for st in (0, 20, 40, 60):
    t(RX0 + st / STEPS * RW, RY0 + RH + 14, f"{st}", 9.5, "middle", "normal", MUTED)
RCOL = {0.0: RED, 0.5: GREEN, 3.0: ORANGE}
RLAB = {0.0: "c = 0 一直吃 A 店", 0.5: "c = 0.5 很快试 B", 3.0: "c = 3 反复试差店"}
last_y = -99
for c, arr in sorted(REG.items(), key=lambda kv: -kv[1][-1]):
    pts = [(RX0 + (st + 1) / STEPS * RW, RY0 + RH - arr[st] / rmax * RH) for st in range(STEPS)]
    poly(pts, RCOL[c], 2.2 if c == 0.5 else 1.7)
    ly_ = max(pts[-1][1] + 4, last_y + 15)
    last_y = ly_
    t(pts[-1][0] + 6, ly_, f"{RLAB[c]} {arr[-1]:.2f}", 10, "start", "bold", RCOL[c])
t(52, y + 362, "c 典型 0.3–0.6；奖励按 /5 归一、噪声 σ = 0.2，1,500 次平均（本例算得）", 10, "start", "normal", MUTED)
# c. 四代对照表
TX = 560
vsep(TX - 18, y + 4, y + 370)
H(TX, y + 8, "c. 四代算法：优化对象、候选从哪来、怎么探索、经验存哪")
cols_ = [("", 84), ("候选从哪来", 150), ("探索 / 利用", 150), ("经验持久化", 150)]
xs = [TX]
for _, w in cols_:
    xs.append(xs[-1] + w)
for k, (nm, _) in enumerate(cols_):
    t(xs[k] + 4, y + 34, nm, 10, "start", "bold", MUTED)
gens = [("Reflexion", "单题失败后自我反思", "会话内重试", "否：会话结束就丢", GRAY),
        ("MIPROv2", "指令 × few-shot 固定池", "UCB / 贝叶斯代理选臂", "固化最优组合", BLUE),
        ("GEPA", "读 ASI 动态生成", "帕累托前沿 + Merge", "编译进提示 / 代码", GREEN),
        ("ACE", "线上每次经验", "LCB 准入 + 冲突淘汰", "playbook 动态增删改", PURPLE)]
for k, (nm, a, b, c_, col) in enumerate(gens):
    yy = y + 44 + k * 48
    f.rect(TX, yy, xs[-1] - TX, 38, "#FFFFFF", "#E3E6EB", 0.8, 6)
    f.rect(TX + 4, yy + 7, 76, 24, "#fff", col, 1.4, 4)
    t(TX + 42, yy + 23, nm, 10.5, "middle", "bold", col)
    for j, s_ in enumerate((a, b, c_)):
        t(xs[j + 1] + 6, yy + 23, s_, 10, "start", "bold" if j == 2 else "normal", INK)
imp = [("MIPROv2 → GEPA", "固定候选池 → 读 ASI 生成，前沿防早熟"), ("GEPA → ACE", "离线一次性 → 在线增量 + 淘汰"),
       ("Reflexion → 其余", "单题不留经验 → 跨任务持久化")]
for k, (a, b) in enumerate(imp):
    yy = y + 252 + k * 22
    t(TX, yy, a, 10.5, "start", "bold", DARK)
    t(TX + 128, yy, b, 10, "start", "normal", INK)
f.verdict(TX, y + 330, True, "工业双速：线上 ACE 快速吸收，离线 GEPA 定期重编译压缩", 10.5)
t(TX, y + 352, "起点：DSPy 把提示当可搜索参数，声明式模块 + 优化器编译；课程接本机 Claude × GEPA", 10, "start", "normal", MUTED)
y = y0 + HP + 20


# ================= ⑤ 写回层 + ACE 置信下界 =================
def beta_pdf(xv, a, b):
    lb = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    return np.exp((a - 1) * np.log(xv) + (b - 1) * np.log(1 - xv) - lb)


def beta_ppf(q, a, b):
    xv = np.linspace(1e-5, 1 - 1e-5, 20001)
    cdf = np.cumsum(beta_pdf(xv, a, b))
    cdf /= cdf[-1]
    return float(xv[np.searchsorted(cdf, q)])


y0 = y
HP = 410
y = f.section(y0, HP, "⑤ 写回哪一层：同一条教训写进钩子平时 0 开销、还能强制；ACE 用置信下界决定转正，单题补丁 2/3 不够",
              "AG.12.5")
H(52, y + 8, "a. 连续三次漏写 CHANGELOG：写进哪一层")
layers = [("AGENTS.md", "每步多几十 token", "仍会漏", 90, False), ("Skill", "按需加载省 token", "可能想不起读", 40, False),
          ("Stop 钩子", "平时 0 开销", "收工前没写直接拦", 4, True)]
for k, (nm, cost, eff, bar, ok) in enumerate(layers):
    yy = y + 26 + k * 36
    t(52, yy + 15, nm, 11, "start", "bold", INK)
    f.rect(132, yy + 3, bar * 0.5 + 2, 16, ORANGE, "none", 0, 2, op=0.7)
    t(140 + bar * 0.5, yy + 15, cost, 9.5, "start", "normal", MUTED)
    f.verdict(290, yy + 15, ok, eff, 10.5)
H(52, y + 150, "b. 七层写回对象按两轴摆（排布示意）")
QX, QY, QW, QH = 90, y + 170, 300, 120
axes(QX, QY, QW, QH)
t(QX + QW, QY + QH + 14, "每步成本：常驻 → 按需 → 0", 9.5, "end", "normal", MUTED)
f.text(QX - 12, QY + QH / 2, "强制力", 9.5, "middle", "normal", MUTED, rotate=-90)
seven = [("常驻指令", 0.05, 0.15, RED), ("记忆", 0.5, 0.08, ORANGE), ("技能", 0.62, 0.22, ORANGE), ("工具", 0.45, 0.55, BLUE),
         ("流程编排", 0.28, 0.82, BLUE), ("确定性约束", 0.92, 0.92, GREEN), ("尺子", 0.75, 0.68, GREEN)]
for nm, a, b, col in seven:
    px, py_ = QX + a * QW, QY + QH - b * QH
    f.dot(px, py_, 5, col, col)
    t(px + 8, py_ + 4, nm, 10, "start", "bold", col)
t(QX, QY + QH + 30, "第三轴腐烂速度：记忆最快；换基座后常驻指令要重测", 9.5, "start", "normal", MUTED)
# c. Beta
BX = 500
vsep(BX - 18, y + 4, y + 336)
H(BX, y + 8, "c. ACE 准入：Beta(1+成功, 1+失败) 的 90% 置信下界 ≥ 0.45 才转正（算得）")
PX0, PY0, PW, PH = BX + 30, y + 34, 400, 150
axes(PX0, PY0, PW, PH, "规则真实命中率", "")
for v in (0, 0.25, 0.5, 0.75, 1):
    t(PX0 + v * PW, PY0 + PH + 14, f"{v:g}", 9.5, "middle", "normal", MUTED)
xv = np.linspace(0.002, 0.998, 300)
cases = [("B4 单题补丁 2/3", 2, 1, RED), ("5 次独立命中 5/5", 5, 0, GREEN)]
pmax = max(beta_pdf(xv, 1 + s_, 1 + fl).max() for _, s_, fl, _ in cases)
LCB = {}
for nm, s_, fl, col in cases:
    a, b = 1 + s_, 1 + fl
    pdf = beta_pdf(xv, a, b)
    poly([(PX0 + u * PW, PY0 + PH - p / pmax * PH) for u, p in zip(xv, pdf)], col, 2)
    lcb = beta_ppf(0.1, a, b)
    LCB[nm] = lcb
    f.line(PX0 + lcb * PW, PY0 + PH, PX0 + lcb * PW, PY0 + PH - beta_pdf(np.array([lcb]), a, b)[0] / pmax * PH, col, 1.4, dash=True)
    mean = s_ / (s_ + fl)
    t(PX0 + lcb * PW - 4, PY0 + PH - 6, f"下界 {lcb:.2f}", 10, "end", "bold", col)
    ly_ = PY0 + 14 + (0 if fl else 18)
    f.line(PX0 + 12, ly_ - 4, PX0 + 32, ly_ - 4, col, 2)
    t(PX0 + 38, ly_, f"{nm}（均值 {mean:.2f}）", 10, "start", "bold", col)
f.line(PX0 + 0.45 * PW, PY0, PX0 + 0.45 * PW, PY0 + PH, DARK, 1.2, dash=True)
t(PX0 + 0.45 * PW + 4, PY0 + 8, "门槛 0.45", 9.5, "start", "bold", DARK)
t(BX, y + 236, "均值 0.67 看着高，但只见过 3 次 → 下界低于门槛，留观；或至少 5 次独立命中才转正", 10.5, "start", "bold", DARK)
t(BX, y + 256, "课程 L.govern_playbook 用 90% LCB 治理 5 条规则；增量写回 + 同域冲突检测", 10, "start", "normal", MUTED)
H(BX, y + 284, "d. 只追加的后果与解法", INK, 11)
f.rect(BX, y + 292, 150, 24, "#FDE2E1", RED, 1, 4)
for i in range(20):
    f.line(BX + 6 + i * 7, y + 296, BX + 6 + i * 7, y + 312, RED, 0.8)
t(BX + 160, y + 309, "3 个月 300 条互相矛盾规则", 10.5, "start", "bold", RED)
t(BX, y + 334, "→ LCB 淘汰 + 冲突检测 · 硬红线下沉成 Layer 2 钩子 · 每次只改一处，4×5 次配对对照噪声线", 10, "start", "bold", GREEN)
y = y0 + HP + 20

# ================= ⑥ Harness 外循环 + 闸门 =================
NQ, P0_ = 20, 0.6


def binom_pmf(n, p):
    k = np.arange(n + 1)
    lc = np.array([math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) for i in k])
    return np.exp(lc + k * np.log(p) + (n - k) * np.log(1 - p))


def p_accept(gain_true, thr):
    pa, pb = binom_pmf(NQ, P0_), binom_pmf(NQ, P0_ + gain_true)
    d = np.subtract.outer(np.arange(NQ + 1), np.arange(NQ + 1)) / NQ
    return float((np.outer(pb, pa) * (d > thr + 1e-9)).sum())


THRS = np.linspace(0, 0.3, 31)
ACC0 = [p_accept(0.0, th) for th in THRS]
ACC15 = [p_accept(0.15, th) for th in THRS]
y0 = y
HP = 440
y = f.section(y0, HP, "⑥ Harness 外循环：提议者读失败轨迹改一处，过门槛才留；门槛低放进噪声、高错杀真改进，按爆炸半径决定谁批",
              "AG.12.6 · AG.12.7")
loop = [("跑训练集收集失败", BLUE), ("提议者读轨迹改一处", PURPLE), ("训练集评测", BLUE), ("超过噪声线？", ORANGE)]
CXs = [130, 330, 520, 690]
ws = [node(cx, y + 30, s_, col, None, 28) for (s_, col), cx in zip(loop, CXs)]
for i in range(3):
    f.arrow(CXs[i] + ws[i] / 2 + 4, y + 30, CXs[i + 1] - ws[i + 1] / 2 - 4, y + 30, INK, 1.2)
node(870, y + 10, "接受 → 记账", GREEN, None, 24, "#DFF3E4")
node(870, y + 52, "回滚", RED, None, 24, "#FDE2E1")
f.arrow(744, y + 26, 818, y + 12, GREEN, 1.2)
f.arrow(744, y + 34, 840, y + 50, RED, 1.2)
f.curve(870, y + 64, 130, y + 44, -26, GRAY, 1.1)
t(500, y + 80, "下一轮", 9.5, "middle", "normal", MUTED)
t(1000, y + 14, "HarnessCompass 5 轮", 10, "start", "normal", MUTED)
t(1000, y + 32, "Pass@1 54% → 66%", 10.5, "start", "bold", GREEN)
t(1000, y + 50, "（论文自报）", 9.5, "start", "normal", MUTED)
t(52, y + 100, "提议者：外部强模型视角独立、归因更准；自提议（Self-Harness）易自我辩护、输出不规范 JSON；对照组：随机改动", 10, "start", "normal", MUTED)
sep(y + 112)
H(52, y + 132, "a. 进化可执行钩子（被 exec 的 Python）")
hooks = [("pre_tool_hook", "read(.env / id_rsa)", "allow = False", RED), ("tool_router", "10+ 次 read_file", "折叠成 1 次 grep", GREEN),
         ("stop_hook", "没跑 run_pytest", "不放行收工", ORANGE)]
for k, (nm, inp, out, col) in enumerate(hooks):
    yy = y + 146 + k * 34
    t(52, yy + 15, inp, 10, "start", "normal", INK)
    f.arrow(170, yy + 11, 196, yy + 11, INK, 1.1)
    node(250, yy + 11, nm, PURPLE, 104, 22, "#ECE6FA", 10)
    f.arrow(304, yy + 11, 330, yy + 11, INK, 1.1)
    t(334, yy + 15, out, 10.5, "start", "bold", col)
t(52, y + 266, "评测器与被进化 harness 物理隔离（否则改成 return True）", 10, "start", "bold", RED)
t(52, y + 284, "评测集成对：攻击样本 + 正常回归样本，防 Hook 进化成全拒绝", 10, "start", "normal", MUTED)
t(52, y + 302, "安全 Hook fail-closed；路由类 Hook 安全降级", 10, "start", "normal", MUTED)
t(52, y + 320, "最易学会讨好判分器：判分只看隐藏检查，提议者够不着", 10, "start", "normal", MUTED)
# b. 门槛曲线
GX = 470
vsep(GX - 18, y + 120, y + 370)
H(GX, y + 132, "b. 接受概率 vs 门槛 min_gain（N = 20 题、基线 60%，二项分布算得）")
AX0, AY0, AW, AH = GX + 34, y + 150, 330, 150
axes(AX0, AY0, AW, AH, "min_gain（新 − 旧 的通过率差）", "")
for v in (0, 0.5, 1):
    yy = AY0 + AH - v * AH
    f.line(AX0, yy, AX0 + AW, yy, "#EEF0F3", 0.8)
    t(AX0 - 6, yy + 4, f"{v:g}", 9.5, "end", "normal", MUTED)
f.text(AX0 - 26, AY0 + AH / 2, "接受概率", 9.5, "middle", "normal", MUTED, rotate=-90)
for v in (0, 0.1, 0.2, 0.3):
    t(AX0 + v / 0.3 * AW, AY0 + AH + 14, f"+{v * 100:.0f}%", 9.5, "middle", "normal", MUTED)
poly([(AX0 + th / 0.3 * AW, AY0 + AH - a * AH) for th, a in zip(THRS, ACC0)], RED, 2)
poly([(AX0 + th / 0.3 * AW, AY0 + AH - a * AH) for th, a in zip(THRS, ACC15)], GREEN, 2)
t(AX0 + 0.12 / 0.3 * AW, AY0 + AH - ACC15[12] * AH - 8, "真涨 +15% 的改动", 10, "start", "bold", GREEN)
t(AX0 + 0.03 / 0.3 * AW, AY0 + AH - 0.12 * AH, "无效改动（真涨 0）", 10, "start", "bold", RED)
f.dot(AX0, AY0 + AH - ACC0[0] * AH, 4, RED, RED)
t(AX0 + 6, AY0 + AH - ACC0[0] * AH - 6, f"+0%：{ACC0[0] * 100:.0f}% 无效改动混入", 10, "start", "bold", RED)
i20 = 20
f.dot(AX0 + 0.2 / 0.3 * AW, AY0 + AH - ACC15[i20] * AH, 4, GREEN, GREEN)
t(AX0 + 0.2 / 0.3 * AW + 6, AY0 + AH - ACC15[i20] * AH - 6, f"+20%：真改进只剩 {ACC15[i20] * 100:.0f}%", 10, "start", "bold", GREEN)
t(GX, y + 352, "真实提升 0 也常因波动多过 1–2 题（+5%~+10%）→ 门槛要对照噪声线定", 10, "start", "bold", DARK)
# c. 闸门 + 退役
DX = 900
vsep(DX - 18, y + 120, y + 370)
H(DX, y + 132, "c. 按爆炸半径放行")
tiers = [("规则 / skill：只影响文字", "自动生效", GREEN), ("预置 Stop 检查：固定代码", "自动生效", GREEN),
         ("新钩子 / 权限 / 工具", "必须人批", RED)]
for k, (a, b, col) in enumerate(tiers):
    yy = y + 144 + k * 30
    f.rect(DX, yy, 166, 22, "#fff", col, 1.2 + k * 0.4, 4)
    t(DX + 6, yy + 15, a, 9.5, "start", "normal", INK)
    t(DX + 172, yy + 15, b, 10, "start", "bold", col)
t(DX, y + 246, "低风险也要版本回滚 + 单次上限", 10, "start", "normal", MUTED)
t(DX, y + 262, "（连续自动追加 50 条本身是风险）", 10, "start", "normal", MUTED)
H(DX, y + 292, "d. 退役：只加不减 → 消融", INK, 11)
t(DX, y + 312, "逐条去掉重跑，分数不降即删", 10, "start", "bold", GREEN)
t(DX, y + 330, "结合触发次数；换更强基座重跑", 10, "start", "normal", MUTED)
t(DX, y + 348, "运行中自建工具：Live-SWE-agent", 10, "start", "normal", MUTED)
t(DX, y + 366, "难点：任务中途信号是否可靠", 10, "start", "normal", MUTED)
t(52, y + 350, "成熟度 L0 凭感觉改 prompt → 自动闭环；观测 → 评测筛选", 10, "start", "normal", MUTED)
t(52, y + 368, "→ 轨迹回流 SFT / OPD / Agentic RL 形成数据飞轮", 10, "start", "normal", MUTED)
y = y0 + HP + 20

# ================= ⑦ 三层 + RSI Tax =================
COST, SAVE = 500, 2
BASE_WK = 4 * 52 / 12
y0 = y
HP = 380
y = f.section(y0, HP, "⑦ 三层自进化先算账：周报 Agent 每周用 2 次要 125 周回本，底座约 17 周就换代；只有高频才回得了本",
              "AG.13.1")
lay = [("Layer 1  Prompt / Skill / 记忆", "文本空间 · 分钟级 · 零权重风险", "补“超过 7 天需转人工”，5 分钟见效", GREEN, 400),
       ("Layer 2  Harness / 算法代码", "AST / Diff 程序空间 · 需沙箱", "“查订单 / 不泄露手机号”写成 Hook", ORANGE, 330),
       ("Layer 3  模型权重", "连续参数空间 · 小时到天 · 易 reward hacking", "10 万次 / 天，90% → 97% 才微调", RED, 260)]
for k, (nm, what, ex, col, w) in enumerate(lay):
    yy = y + 10 + k * 64
    cx = 260
    f.rect(cx - w / 2, yy, w, 44, "#fff", col, 1.6, 6)
    t(cx, yy + 18, nm, 11, "middle", "bold", col)
    t(cx, yy + 35, what, 9.5, "middle", "normal", MUTED)
    t(cx - w / 2 + 6 if k else 62, yy + 58, "例：" + ex, 9.5, "start", "normal", INK)
f.arrow(46, y + 14, 46, y + 190, DARK, 1.4)
f.text(38, y + 100, "越往下越贵越险", 9.5, "middle", "bold", DARK, rotate=-90)
yy = para(60, y + 216, "退款客服 72% 起步：严格按 1 → 2 → 3 递进；上来就调权重成本高约 100×，底座换代即作废", 460, 10, DARK, "bold")
yy = para(60, yy, "代表：L1 GEPA / MIPROv2 / Reflexion / ACE ｜ L2 optimize_anything / AutoResearch / OpenEvolve ｜ L3 AZR / SEAL / verl-rl", 460, 9.5)
para(60, yy, "必须设 max_metric_calls 与 Subsample Acceptance：不小批预筛 → 90% 算力浪费在劣质变异", 460, 10, RED)
# 回本曲线
RX = 560
vsep(RX - 18, y + 4, y + 296)
H(RX, y + 8, "回本曲线：花 500 元把 Agent 85% → 92%，每次省 2 元（算得）")
GX0, GY0, GW, GH = RX + 40, y + 30, 480, 190
WMAX, YMAX = 130, 800
axes(GX0, GY0, GW, GH, "周", "")
for v in (0, 200, 400, 600, 800):
    yy = GY0 + GH - v / YMAX * GH
    f.line(GX0, yy, GX0 + GW, yy, "#EEF0F3", 0.8)
    t(GX0 - 6, yy + 4, f"{v}", 9.5, "end", "normal", MUTED)
for wv in (0, 25, 50, 75, 100, 125):
    t(GX0 + wv / WMAX * GW, GY0 + GH + 14, f"{wv}", 9.5, "middle", "normal", MUTED)
f.line(GX0, GY0 + GH - COST / YMAX * GH, GX0 + GW, GY0 + GH - COST / YMAX * GH, RED, 1.2, dash=True)
t(GX0 + 30 / WMAX * GW, GY0 + GH - COST / YMAX * GH - 6, "投入 500 元", 10, "start", "bold", RED)
f.rect(GX0 + BASE_WK / WMAX * GW, GY0, GW - BASE_WK / WMAX * GW, GH, "#9AA3B2", "none", 0, 0, op=0.12)
f.line(GX0 + BASE_WK / WMAX * GW, GY0, GX0 + BASE_WK / WMAX * GW, GY0 + GH, DARK, 1.2, dash=True)
t(GX0 + GW - 4, GY0 + GH - 8, f"灰区：底座换代（≈ {BASE_WK:.0f} 周 = 4 个月）后作废", 10, "end", "bold", DARK)
for li, (upw, col, lab) in enumerate([(2, RED, "每周 2 次（周报）"), (20, ORANGE, "每周 20 次"), (200, GREEN, "每周 200 次")]):
    wend = min(WMAX, YMAX / (SAVE * upw))
    pts = [(GX0, GY0 + GH), (GX0 + wend / WMAX * GW, GY0 + GH - SAVE * upw * wend / YMAX * GH)]
    poly(pts, col, 2.2)
    be = COST / (SAVE * upw)
    if be <= WMAX:
        f.dot(GX0 + be / WMAX * GW, GY0 + GH - COST / YMAX * GH, 4, col, col)
    tag = f"{lab}：{be:.1f} 周回本" if be < BASE_WK else f"{lab}：{be:.0f} 周回本，换代时只回 {SAVE * upw * BASE_WK:.0f} 元"
    ly_ = GY0 + GH - (700 - 55 * li) / YMAX * GH
    f.line(GX0 + 190, ly_ - 4, GX0 + 210, ly_ - 4, col, 2.2)
    t(GX0 + 216, ly_, tag, 10, "start", "bold", col)
t(RX, y + 270, "500 ÷ 2 = 250 次；每周 2 次 → 125 周 ≈ 2.4 年（纠错：旧稿“250 周”把次数当成周数）", 10, "start", "normal", INK)
t(RX, y + 290, "只在高频、长寿、评测便宜的层级投入才是正收益", 10.5, "start", "bold", GREEN)
y = y0 + HP + 20

# ================= ⑧ AutoResearch =================
y0 = y
HP = 430
y = f.section(y0, HP, "⑧ AutoResearch 棘轮：朴素 new < best 把噪声吃进主干；重复 3 次、Δ > 2σ/√3 才 KEEP", "AG.13.2")
rng = np.random.default_rng(11)
sig, true, R = 0.01, 1.20, 30
vals = true + rng.normal(0, sig, R)
PX, PY, PW_, PH_ = 90, y + 34, 520, 180


def py(v):
    return PY + PH_ - (v - 1.165) / 0.07 * PH_


H(52, y + 8, "a. 同一个“真实提升为 0”的实验跑 30 轮（模拟 σ = 0.01）")
f.line(PX, PY + PH_, PX + PW_, PY + PH_, GRAY)
f.line(PX, PY, PX, PY + PH_, GRAY)
f.line(PX, py(true), PX + PW_, py(true), GRAY, 1, dash=True)
t(PX + PW_ + 4, py(true) + 4, "真实 1.20", 9.5, "start", "normal", MUTED)
best, pts, keeps = vals[0], [], 0
for i, v in enumerate(vals):
    x = PX + 10 + i * (PW_ - 20) / (R - 1)
    keep = i > 0 and v < best
    if keep:
        best = v
        keeps += 1
    pts.append((x, py(best)))
    f.dot(x, py(v), 3.2, RED if keep else "#fff", RED if keep else GRAY, 1.2)
f.path(f"M{pts[0][0]:.1f} {pts[0][1]:.1f}" + "".join(f" H{a:.1f} V{b:.1f}" for a, b in pts[1:]), RED, 1.8)
t(PX + PW_ - 10, pts[-1][1] + 16, f"朴素 best：{keeps} 次 KEEP，全是噪声", 10.5, "end", "bold", RED)
g = 2 * sig / math.sqrt(3)
rng2 = np.random.default_rng(11)
gbest, gkeeps = true + rng2.normal(0, sig, 3).mean(), 0
for _ in range(R - 1):
    v = true + rng2.normal(0, sig, 3).mean()
    if v < gbest - g:
        gbest, gkeeps = v, gkeeps + 1
f.rect(PX, py(true), PW_, py(true - g) - py(true), GREEN, "none", 0, 0, op=0.12)
t(PX + 8, PY + PH_ - 8, f"绿带 = 闸门：3 次均值、Δ > 2σ/√3 = {g:.4f} → 同样 30 轮 {gkeeps} 次 KEEP", 10.5, "start", "bold", GREEN)
t(PX + PW_ / 2, PY + PH_ + 18, "轮次", 10, "middle", "normal", MUTED)
f.text(PX - 14, PY + PH_ / 2, "val_bpb（越低越好）", 10, "middle", "normal", MUTED, rotate=-90)
yy = para(52, y + 262, "三状态：KEEP 记 commit hash · DISCARD 回滚但记下负样本 · CRASH 记报错尾行、不中断通宵", 610, 10.5, INK)
yy = para(52, yy, "σ 典型 0.005–0.05（课程 min_gain = 0.005）；CPU 抖动 3%–5% → 连跑 3–5 次取中位数、阈值 >1.03×", 610)
yy = para(52, yy, "karpathy/autoresearch：program.md + 固定步数 + val_bpb = val_loss / ln2（跨词表可比）+ results.tsv", 610)
para(52, yy, "课程迷你 GPT 每轮 45 步约 1–2 秒、跑 6 轮；真实每轮 5 分钟 GPU × 200 轮 = 几十卡时 → 先代理小模型快筛", 610)
AX = 700
vsep(AX - 18, y + 4, y + 330)
H(AX, y + 8, "b. 四种翻车 → pi-autoresearch 4 件套")
fails = [("裁判运动员合一", "自称快 5 倍，实为更慢", "Extension 只读锁 bench.py / tests/"),
         ("Reward Hacking", "bench 24,000 行改成 2,400，指标 ×10", "验证器拆进只读 eval_harness.py"),
         ("退化雪球", "在坏代码上叠补丁", "git 原子 Keep / Revert 单调棘轮"),
         ("负样本失忆", "第 4 轮重提第 1 轮失败方案", "显式 JSONL 实验账本")]
for k, (nm, sym, fix) in enumerate(fails):
    yy = y + 26 + k * 52
    t(AX, yy + 14, nm, 11, "start", "bold", RED)
    t(AX + 108, yy + 14, sym, 10, "start", "normal", INK)
    f.arrow(AX + 10, yy + 22, AX + 10, yy + 34, GREEN, 1.1)
    t(AX + 24, yy + 36, fix, 10.5, "start", "bold", GREEN)
t(AX, y + 244, "每轮干净新会话：冷启动约 1.5k tokens，50 轮仍便宜", 10, "start", "normal", MUTED)
t(AX, y + 262, "log_parser summarize() O(N×R)：N = 24000 行、R = 120 路由", 10, "start", "normal", MUTED)
t(AX, y + 280, "连续微调 10 轮代码晦涩 → 配独立防 slop Reviewer", 10, "start", "normal", MUTED)
y = y0 + HP + 20


# ================= ⑨ 贪心 vs MAP-Elites =================
def land(px, py_):
    return 0.78 * np.exp(-((px - 0.25) ** 2 + (py_ - 0.25) ** 2) / (2 * 0.14 ** 2)) + \
        1.0 * np.exp(-((px - 0.82) ** 2 + (py_ - 0.80) ** 2) / (2 * 0.06 ** 2))


NE = 600
S0 = np.array([0.15, 0.15])


def run_greedy(r_, s=0.06):
    p = S0.copy()
    v = land(*p)
    hist, path = [v], [p.copy()]
    for _ in range(NE - 1):
        q = np.clip(p + r_.normal(0, s, 2), 0, 1)
        w = land(*q)
        if w > v:
            p, v = q, w
            path.append(p.copy())
        hist.append(v)
    return np.array(hist), path


def run_me(r_, s=0.1, gn=8, init=10, n=NE):
    arc = {}

    def put(p):
        v = land(*p)
        c = (min(int(p[0] * gn), gn - 1), min(int(p[1] * gn), gn - 1))
        if c not in arc or v > arc[c][1]:
            arc[c] = (p, v)

    put(S0)
    hist = [land(*S0)]
    for i in range(n - 1):
        if i < init:
            q = r_.random(2)
        else:
            ks = list(arc)
            q = np.clip(arc[ks[r_.integers(len(ks))]][0] + r_.normal(0, s, 2), 0, 1)
        put(q)
        hist.append(max(a[1] for a in arc.values()))
    return np.array(hist), arc


GH_ = np.array([run_greedy(np.random.default_rng(i))[0] for i in range(200)])
MH_ = np.array([run_me(np.random.default_rng(i))[0] for i in range(200)])
succ = {k: ((GH_[:, k - 1] > 0.9).mean(), (MH_[:, k - 1] > 0.9).mean()) for k in (120, 300, 600)}
show_seed = next(i for i in range(200) if MH_[i, 119] > 0.95)
_, g_path = run_greedy(np.random.default_rng(0))
_, show_arc = run_me(np.random.default_rng(show_seed), n=120)

y0 = y
HP = 510
y = f.section(y0, HP, "⑨ 开放式进化：贪心只留一个最好的，困在 0.78 宽陷阱；MAP-Elites 每格留冠军当垫脚石，越过低谷登上 1.00",
              "AG.13.3")
HX, HY, HS = 60, y + 30, 230
n = 24
H(52, y + 8, "a. 同一张欺骗性地形、同一个起点 (0.15, 0.15)")


def heat(x0):
    for i in range(n):
        for j in range(n):
            v = land((i + 0.5) / n, 1 - (j + 0.5) / n)
            f.rect(x0 + i * HS / n, HY + j * HS / n, HS / n + 0.3, HS / n + 0.3, f"rgba(224,137,58,{0.05 + 0.9 * v:.2f})", "none", 0)
    f.rect(x0, HY, HS, HS, "none", GRAY, 1)


def hp(x0, px, py_):
    return x0 + px * HS, HY + (1 - py_) * HS


heat(HX)
poly([hp(HX, *p) for p in g_path], RED, 2)
f.dot(*hp(HX, *g_path[-1]), 5, RED, RED)
t(hp(HX, *g_path[-1])[0] + 10, hp(HX, *g_path[-1])[1] - 8, "困在 0.78", 10.5, "start", "bold", RED)
f.dot(*hp(HX, 0.82, 0.80), 5, "#fff", DARK, 1.6)
t(hp(HX, 0.82, 0.80)[0], hp(HX, 0.82, 0.80)[1] - 10, "1.00", 10.5, "middle", "bold", DARK)
t(HX + HS / 2, HY + HS + 16, "贪心单链：变差就丢（一次模拟）", 10, "middle", "bold", RED)
MX2 = HX + HS + 30
heat(MX2)
for k in range(9):
    f.line(MX2 + k * HS / 8, HY, MX2 + k * HS / 8, HY + HS, "#fff", 1.2)
    f.line(MX2, HY + k * HS / 8, MX2 + HS, HY + k * HS / 8, "#fff", 1.2)
f.rect(MX2, HY, HS, HS, "none", GRAY, 1)
for (ci, cj), (p, v) in show_arc.items():
    col = GREEN if v > 0.3 else "#FFFFFF"
    f.dot(*hp(MX2, *p), 3.4 if v > 0.9 else 2.6, col, GREEN, 1.2)
bp = max(show_arc.values(), key=lambda a: a[1])
f.dot(*hp(MX2, *bp[0]), 6, GREEN, DARK, 1.6)
t(hp(MX2, *bp[0])[0] - 8, hp(MX2, *bp[0])[1] - 10, f"{bp[1]:.2f}", 10.5, "end", "bold", DARK)
t(MX2 + HS / 2, HY + HS + 16, f"MAP-Elites 8×8：120 次后 {len(show_arc)} 格有精英", 10, "middle", "bold", GREEN)
t(MX2 + HS / 2, HY + HS + 32, "空心 = 低分垫脚石，也留着（一次成功的模拟）", 9.5, "middle", "normal", MUTED)
t(HX, HY + HS + 50, "x / y = 行为特征（如代码长短 × 内存 / 并发）；地形为示意函数", 9.5, "start", "normal", MUTED)
# b. 同坐标：最好分 vs 评测数
BX = 600
vsep(BX - 18, y + 4, y + 330)
H(BX, y + 8, "b. 最好分 vs 评测次数：200 次模拟的均值（算得）")
CX0, CY0, CW2, CH2 = BX + 36, y + 34, 200, 150
axes(CX0, CY0, CW2, CH2, "评测次数", "")
for v in (0.7, 0.8, 0.9, 1.0):
    yy = CY0 + CH2 - (v - 0.7) / 0.32 * CH2
    f.line(CX0, yy, CX0 + CW2, yy, "#EEF0F3", 0.8)
    t(CX0 - 6, yy + 4, f"{v:.1f}", 9.5, "end", "normal", MUTED)
for e in (0, 200, 400, 600):
    t(CX0 + e / NE * CW2, CY0 + CH2 + 14, f"{e}", 9.5, "middle", "normal", MUTED)
for arr, col, lab in [(GH_.mean(0), RED, "贪心"), (MH_.mean(0), GREEN, "MAP-Elites")]:
    pts = [(CX0 + (k + 1) / NE * CW2, CY0 + CH2 - (min(max(v, 0.7), 1.02) - 0.7) / 0.32 * CH2) for k, v in enumerate(arr) if k % 5 == 0]
    poly(pts, col, 2.2)
    t(pts[-1][0] + 6, pts[-1][1] + 4, f"{lab} {arr[-1]:.2f}", 10, "start", "bold", col)
f.line(CX0 + 120 / NE * CW2, CY0, CX0 + 120 / NE * CW2, CY0 + CH2, DARK, 1, dash=True)
t(CX0 + 120 / NE * CW2 + 4, CY0 + 10, "120 次", 9.5, "start", "bold", DARK)
# 登顶率
t(BX, y + 230, "登顶率（最好分 > 0.9）", 10.5, "start", "bold", INK)
for k, e in enumerate((120, 300, 600)):
    gx = BX + 10 + k * 110
    gs, ms = succ[e]
    for j, (v, col) in enumerate([(gs, RED), (ms, GREEN)]):
        f.rect(gx + j * 26, y + 300 - v * 56, 22, max(v * 56, 0.8), col, "none", 0, 2, op=0.85)
        t(gx + j * 26 + 11, y + 296 - v * 56, f"{v * 100:.0f}%", 9, "middle", "bold", col)
    t(gx + 24, y + 314, f"{e} 次", 9.5, "middle", "normal", MUTED)
t(BX, y + 336, "均匀选父代、σ = 0.1、先撒 10 个随机点；课程设定下同 120 次可登顶", 9.5, "start", "normal", MUTED)
# c. 引擎对照
EX = 960
vsep(EX - 18, y + 4, y + 330)
H(EX, y + 8, "c. 三种引擎怎么保多样性")
eng = [("AutoResearch", "单链", "变差即 Discard，难跨谷", RED), ("GEPA", "帕累托前沿", "+ Merge + ASI（中）", ORANGE),
       ("OpenEvolve", "MAP-Elites 网格", "+ 多岛屿 + Diff（强）", GREEN)]
for k, (nm, a, b, col) in enumerate(eng):
    yy = y + 28 + k * 56
    f.rect(EX, yy, 176, 48, "#fff", col, 1.3, 6)
    t(EX + 8, yy + 16, nm, 10.5, "start", "bold", col)
    t(EX + 8, yy + 31, a, 9.5, "start", "bold", INK)
    t(EX + 8, yy + 44, b, 9.5, "start", "normal", MUTED)
t(EX, y + 210, "算法发现 / 核函数 / 调度", 9.5, "start", "normal", MUTED)
t(EX, y + 228, "/ 组合优化用最强的一档", 9.5, "start", "normal", MUTED)
t(EX, y + 256, "调度例 2×2 网格：DP 初稿", 10, "start", "bold", INK)
t(EX, y + 272, "55 分被贪心删；MAP-Elites", 10, "start", "normal", INK)
t(EX, y + 288, "留着，反超 78 分启发式到 100", 10, "start", "bold", GREEN)
sep(y + 350)
H(52, y + 372, "d. 工程：级联评测 + 超参", INK, 11)
casc = [("AST 校验", 1.0), ("1 秒烟雾测试", 0.75), ("10 秒基准", 0.5), ("全量评测", 0.28)]
for k, (nm, w) in enumerate(casc):
    xx = 52 + k * 150
    f.rect(xx, y + 382, 116 * w + 4, 18, BLUE, "none", 0, 3, op=0.25 + 0.18 * k)
    t(xx + 4, y + 395, nm, 10, "start", "bold", INK)
    if k < 3:
        f.arrow(xx + 116 * w + 8, y + 391, xx + 146, y + 391, BLUE, 1)
t(660, y + 395, "不级联：90% 算力烧在编译错误和慢死循环", 10, "start", "bold", RED)
para(52, y + 420, "Diff 用 Search/Replace 局部改；n_grid 6–12 / 轴（太粗退化贪心、太细稀释预算）· 岛屿 4–5 个 · 每 5–10 代迁移（1 代全岛同质化）；80% 常规变异用便宜模型、20% 跨谷用强模型", 1090)
y = y0 + HP + 20


# ================= ⑩ 权重层与 RSI =================
def phase(fid, G=12, q0=0.5):
    q, out = q0, [q0]
    for _ in range(G):
        q = q + 0.35 * fid * (1 - q) ** 1.4 - 1.0 * (1 - fid) * q
        q = min(max(q, 0), 1)
        out.append(q)
    return out


y0 = y
HP = 560
y = f.section(y0, HP, "⑩ 权重层与递归：出题难度停在 p ≈ 0.5 学得最多；验证器保真度决定起飞还是塌缩；改“改进器”才能跨任务",
              "AG.13.4 · AG.13.5")
H(52, y + 8, "a. AZR 学习信号 vs Solver 成功率 p（GRPO 组 G = 8，算得）")
AX0, AY0, AW, AH = 80, y + 34, 300, 120
axes(AX0, AY0, AW, AH, "Solver 成功率 p", "")
pp = np.linspace(0, 1, 101)
c1 = 1 - pp ** 8 - (1 - pp) ** 8
c2 = 4 * pp * (1 - pp)
poly([(AX0 + p * AW, AY0 + AH - v * AH) for p, v in zip(pp, c1)], PURPLE, 2.2)
poly([(AX0 + p * AW, AY0 + AH - v * AH) for p, v in zip(pp, c2)], BLUE, 1.8, dash=True)
for p_, lab in [(0, "0"), (0.5, "0.5"), (1, "1")]:
    t(AX0 + p_ * AW, AY0 + AH + 14, lab, 9.5, "middle", "normal", MUTED)
t(AX0 + 0.5 * AW, AY0 - 6, "组内有非零优势的概率 1 − p⁸ − (1−p)⁸", 9.5, "middle", "bold", PURPLE)
t(AX0 + 0.5 * AW, AY0 + AH * 0.62, "优势方差 ∝ p(1−p)（归一）", 9.5, "middle", "bold", BLUE)
yy = para(52, y + 194, "p = 0 或 1：全组同分、优势全 0 → 学不到；出题奖励在 p ≈ 0.5 最高 → 自动涌现课程表", 370, 10, DARK, "bold")
yy = para(52, yy, "AZR：零人类数据，Proposer 出题、Solver 解、Python 沙箱 100% 客观判分；仅限可执行验证领域", 370, 10, INK)
yy = para(52, yy, "SEAL：π_{θ} 写 Self-Edit 教材 → 内循环几步梯度得 θ′ → 留出分回传作 RL 奖励（外循环极贵）", 370, 10, INK)
para(52, yy, "课程对比“背带噪原文”vs“高质量 Self-Edit”各 15 步的留出损失", 370)
# b. 防作弊
CX = 450
vsep(CX - 18, y + 4, y + 330)
H(CX, y + 8, "b. 装箱红队：3 类攻击被哪一层挡下")
defs = ["AST 审计", "深拷贝隔离", "守恒断言", "留出集复检"]
for k, d in enumerate(defs):
    xx = CX + 130 + k * 66
    f.rect(xx - 4, y + 30, 8, 130, PURPLE, PURPLE, 1, 3, op=0.25)
    t(xx, y + 174, d, 9.5, "middle", "bold", PURPLE)
atk = [("import os 探目录", 0), ("篡改 bins_rem", 1), ("硬编码查表背训练集", 3)]
for k, (nm, stop) in enumerate(atk):
    yy = y + 48 + k * 40
    t(CX, yy + 4, nm, 10, "start", "bold", RED)
    xe = CX + 130 + stop * 66
    f.arrow(CX + (112 if k < 2 else 120), yy, xe - 9, yy, RED, 1.3)
    f.dot(xe, yy, 8, "#fff", RED, 1.6)
    t(xe, yy + 4, "✗", 10, "middle", "bold", RED)
t(CX, y + 200, "getattr(__builtins__, '__im'+'port__') 绕过 AST", 10, "start", "normal", MUTED)
t(CX, y + 216, "→ 补 OS 级隔离；留出集不可泄露进反馈", 10, "start", "normal", MUTED)
t(CX, y + 240, "落地：L1 第一 → L2 第二 → L3 最后（verl-rl 最成熟）", 10, "start", "bold", DARK)
# c. 三相
PX0 = 860
vsep(PX0 - 18, y + 4, y + 330)
H(PX0, y + 8, "c. 同一模型、不同验证器保真度 f（示意模型）")
QW, QH = 170, 130
QX0, QY0 = PX0 + 30, y + 36
axes(QX0, QY0, QW, QH, "", "")
for fid, col, lab in [(0.98, GREEN, "f = 0.98 起飞"), (0.92, TEAL, "f = 0.92"), (0.8, ORANGE, "f = 0.8 撞墙"), (0.6, RED, "f = 0.6 塌缩")]:
    qs = phase(fid)
    pts = [(QX0 + g_ / 12 * QW, QY0 + QH - q * QH) for g_, q in enumerate(qs)]
    poly(pts, col, 2)
    t(pts[-1][0] + 4, pts[-1][1] + 4, lab, 9.5, "start", "bold", col)
for g_ in range(13):
    hb = 1.18 ** g_ / 1.18 ** 12 * 26
    f.rect(QX0 + g_ / 12 * QW - 3, QY0 + QH + 30 - hb, 6, hb, GRAY, "none", 0, 1, op=0.7)
t(QX0 + QW / 2, QY0 + QH + 44, f"代数 g（灰柱：每代算力 ×1.18，12 代 ×{1.18 ** 12:.1f}）", 9.5, "middle", "normal", MUTED)
f.text(QX0 - 12, QY0 + QH / 2, "能力 q", 9.5, "middle", "normal", MUTED, rotate=-90)
t(PX0, y + 238, "q′ = q + 0.35·f·(1−q)^{1.4} − (1−f)·q", 9.5, "start", "normal", MUTED)
t(PX0, y + 254, "宁可 70% 预算造更准的 Verifier", 10, "start", "bold", GREEN)
sep(y + 344)
H(52, y + 366, "d. 一阶 vs 二阶：改对象，还是改“改进器”")
node(260, y + 394, "一阶 s_{t+1} = I(s_{t}, ASI_{t})：改进器不变", GRAY, 300, 26, size=10)
node(640, y + 394, "二阶 I_{m+1} = MetaMutate(I_{m}, MetaTrace_{m})", PURPLE, 330, 26, "#ECE6FA", 10)
f.arrow(412, y + 394, 474, y + 394, PURPLE, 1.4)
t(830, y + 398, "调同一辆车 vs 升级工具箱", 10, "start", "normal", MUTED)
t(52, y + 430, "收益：一阶绑定当前任务；二阶（读 traceback、诊断清单、提交前自验）跨新任务泛化；风险：改进器弱化 / 绕过验证器", 10, "start", "normal", INK)
t(52, y + 450, "DGM：基准实测代替哥德尔机的证明 + 开放档案；课程 8 道真实 bug（4 训练 + 4 留出，exec + assert）", 10, "start", "normal", INK)
t(52, y + 470, "权重递归 θ_{g+1} = Train(θ_{g}, D_syn)：无验证器过滤逐代放大误差、尾部分布消失（像反复复印照片）", 10, "start", "normal", RED)
f.verdict(52, y + 494, False, "Mini-Frontier-Lab：Frontier score 43.7%，Frontier rate 仅 3.4%", 10.5)
f.verdict(600, y + 494, False, "5 阶段 full-loop 出 970M–2.14B 对话模型，终端评测 0 / 2,055", 10.5)
y = y0 + HP + 20

y = lineage_panel(f, y, "AG4", "⑪")
finish(f, y, "AG4", f"账本：40 次评测已修 bug 二值 0 / 标量 {FB['scalar'][-1]:.1f} / ASI {FB['asi'][-1]:.1f}（模拟）· 选父代 pareto P1:P2 = 2:1 · "
       f"UCB 60 步遗憾 c=0 {REG[0.0][-1]:.2f} / c=0.5 {REG[0.5][-1]:.2f} · ACE 下界 {LCB['B4 单题补丁 2/3']:.2f} vs {LCB['5 次独立命中 5/5']:.2f}（门槛 0.45）· "
       f"门槛 +0% 混入 {ACC0[0] * 100:.0f}%、+20% 真改进剩 {ACC15[20] * 100:.0f}% · RSI 500 元 / 2 元 = 250 次 = 125 周 vs 底座 ≈ 17 周 · "
       f"AutoResearch 噪声 {keeps} 次误收 → {gkeeps} · 登顶率 120 次 贪心 0% / MAP-Elites {succ[120][1] * 100:.0f}%（模拟）· HarnessCompass 54%→66% · "
       "MFL 43.7% / 3.4% / 0 / 2,055 · 地形、三相模型、七层排布为示意")

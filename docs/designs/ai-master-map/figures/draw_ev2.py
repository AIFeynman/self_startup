"""EV2 评测方法：LLM 裁判、执行型 / Agent 评测与真实工作流（EV.4–EV.6）。
贯穿例子：给「小满商城」客服 Agent 打分（课上照 τ-bench 搭的订单库：4 用户、11 订单、6 工具、15 任务）——
一条回复交给判官、一次退款在订单库里跑、一个 RAG 问答拆两段量，最后看真实工作流（M4 §6.6）怎么判。
数字照抄 map.json；κ、ECE、Elo/BT、pass@k、MRR、Fβ、容差用 numpy 现算；判官偏差系数、置信度分箱、任务分布等标“示意”。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start, text_width  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"
BROWN = "#A16207"


def axes(f, x, y, w, h, xr, yr, xt, yt, xl="", yl="", xfmt="{:g}", yfmt="{:g}"):
    def fx(v):
        return x + w * (v - xr[0]) / (xr[1] - xr[0])

    def fy(v):
        return y + h - h * (v - yr[0]) / (yr[1] - yr[0])
    f.line(x, y + h, x + w, y + h, GRAY, 1)
    f.line(x, y, x, y + h, GRAY, 1)
    for t in xt:
        f.line(fx(t), y + h, fx(t), y + h + 4, GRAY)
        f.text(fx(t), y + h + 16, xfmt.format(t), 9.5, "middle", color=MUTED)
    for t in yt:
        f.line(x - 4, fy(t), x, fy(t), GRAY)
        f.line(x, fy(t), x + w, fy(t), "#EEF0F3", 0.8)
        f.text(x - 7, fy(t) + 3.5, yfmt.format(t), 9.5, "end", color=MUTED)
    if xl:
        f.text(x + w, y + h + 32, xl, 10, "end", color=MUTED)
    if yl:
        f.text(x, y - 10, yl, 10, "start", color=MUTED)
    return fx, fy


def poly(pts, color, sw=2.0, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), color, sw, dash=dash)


def chip(x, y, s, fill, st, size=10, h=20, bold=True):
    w = text_width(s, size) + 12
    f.rect(x, y, w, h, fill, st, 1.1, 4)
    f.text(x + w / 2, y + h / 2 + size * 0.36, s, size, "middle", "bold" if bold else "normal", st, halo=False)
    return x + w


def vsep(x, y0, y1):
    f.line(x, y0, x, y1, "#D5DAE1", 1, dash=True)


def hsep(y_, x0=48, x1=1152):
    f.line(x0, y_, x1, y_, "#D5DAE1", 1, dash=True)


def H(x, y_, s, col=INK, size=11.5, anchor="start"):
    f.text(x, y_, s, size, anchor, "bold", col)


def N(x, y_, s, col=MUTED, size=10, anchor="start", weight="normal"):
    f.text(x, y_, s, size, anchor, weight, col)


def sig(z):
    return 1 / (1 + np.exp(-z))


def improve(x, y_, rows, name_w=150, eff_x=1140):
    for k, (nm, what, eff, col) in enumerate(rows):
        by = y_ + k * 26
        f.rect(x, by, name_w, 20, col, "none", 0, 10, op=0.14)
        N(x + 10, by + 14, nm, col, 10, weight="bold")
        N(x + name_w + 12, by + 14, what, INK, 10)
        N(eff_x, by + 14, "→ " + eff, GREEN, 10, "end", "bold")


f, y = start("EV2", "贯穿例子：给「小满商城」客服 Agent 打分——回复交判官、退款在订单库真跑、RAG 拆两段、M4 交付物按审计判")
y = graph_panel(
    f, y, "EV2", "① 图谱：判分器都会骗人——先找它的毛病，再用校验把它关住，最后汇总成带区间、带局限的结论",
    lanes=[("怎么判：判分器", 0, 1), ("判分器的毛病 / 盲区", 1, 2), ("校验与修正", 2, 3), ("汇总成结论", 3, 4)],
    pos={"EV.4.1": (0, 0), "EV.4.4": (1, 0), "EV.4.2": (2, 0), "EV.4.6": (3, 0),
         "EV.5.3": (0, 1), "EV.4.5": (1, 1), "EV.4.3": (2, 1),
         "EV.5.1": (0, 2), "EV.5.2": (3, 2),
         "EV.5.4": (0, 3), "EV.5.5": (2, 3), "EV.5.6": (3, 3),
         "EV.6.1": (0, 4), "EV.6.2": (1, 4), "EV.6.4": (2, 4), "EV.6.5": (3, 4),
         "EV.6.3": (0, 5), "EV.6.6": (3, 5)},
    edges=[("EV.4.1", "EV.4.4", "成对判官偏位置", "cause"), ("EV.4.4", "EV.4.5", "第三类偏差", "pair"),
           ("EV.4.1", "EV.4.2", "上岗前先验 κ", "use"), ("EV.4.2", "EV.4.3", "对齐后看校准", "evo"),
           ("EV.4.4", "EV.4.6", "风格控制进 BT", "solve"), ("EV.4.1", "EV.5.3", "faithfulness 靠判官", "use"),
           ("EV.5.1", "EV.5.4", "单步 → 多步环境", "evo"), ("EV.5.1", "EV.5.2", "失败按类型归", "use"),
           ("EV.5.4", "EV.5.5", "终态对≠过程对", "cause"),
           ("EV.5.5", "EV.6.5", "效率列为局限", "evo"), ("EV.6.1", "EV.6.4", "芯片版可验证", "evo"),
           ("EV.6.3", "EV.6.1", "同属真实参照", "pair"), ("EV.6.4", "EV.6.6", "同属能力展示", "pair"),
           ("EV.6.5", "EV.6.6", "广度列为局限", "cause")],
    cols=4, rows=6, row_gap=60, ids="EV.4–EV.6 · 18 个知识点")

# ================= ② 判官偏差 =================
H2 = 770
y0 = y
c = f.section(y, H2, "② LLM 判官：单次成对判的是位置和长度；正反各判 + 长度控制 + 异家族陪审团，曲线才回到人评",
              "EV.4.1 · EV.4.4 · EV.4.5")
H(60, c + 8, "a. 判官的几种形态（同一条客服回复）")
# a1 G-Eval
ps = [0.02, 0.08, 0.30, 0.45, 0.15]
exp_s = sum((i + 1) * p for i, p in enumerate(ps))
N(60, c + 30, "逐点 · G-Eval：1–5 分的 token 概率（示意）", INK, 10, weight="bold")
for i, p in enumerate(ps):
    bx = 72 + i * 36
    hh = p * 150
    f.rect(bx, c + 116 - hh, 26, hh, BLUE if i == 3 else "#BBD7F3", "none", 0, 2)
    N(bx + 13, c + 112 - hh, f"{p:.2f}", BLUE, 9.5, "middle", "bold")
    N(bx + 13, c + 130, str(i + 1), MUTED, 9.5, "middle")
ex_x = 72 + (exp_s - 1) * 36 + 13
f.line(ex_x, c + 42, ex_x, c + 118, RED, 1.4, dash=True)
N(260, c + 64, f"期望 Σ s·p(s) = {exp_s:.2f}", RED, 10.5, weight="bold")
N(260, c + 82, "只取最大 → 4", MUTED, 10)
N(260, c + 100, "期望分分得出 3.6 / 3.9", MUTED, 10)
# a2 rubric
RX = 440
vsep(RX - 16, c + 24, c + 150)
N(RX, c + 30, "rubric 拆维度：总分 61 vs 62 掩盖了互补", INK, 10, weight="bold")
rb = [("minimind-3", [(10, BLUE, "准确 10"), (17, GREEN, "代码 17"), (34, "#C3C9D3", "其余 34")]),
      ("chatlm-mini", [(25, BLUE, "准确 25"), (3, GREEN, ""), (34, "#C3C9D3", "其余 34")])]
for k, (nm, parts) in enumerate(rb):
    ry = c + 42 + k * 28
    N(RX + 74, ry + 14, nm, INK, 9.5, "end", "bold")
    xx = RX + 80
    for v, col, lab in parts:
        f.rect(xx, ry, v * 3.3, 20, col, "#fff", 0.8)
        if lab and v * 3.3 > text_width(lab, 9) + 2:
            f.text(xx + v * 3.3 / 2, ry + 14, lab, 9, "middle", "bold", "#fff" if col != "#C3C9D3" else INK, halo=False)
        xx += v * 3.3
    N(xx + 6, ry + 14, f"= {sum(p[0] for p in parts)}", INK, 10, weight="bold")
N(RX, c + 114, "M4 Finance-Last-Exam：rubric 与一线从业者共写", DARK, 10, weight="bold")
N(RX, c + 132, "防注入：被评回答用随机 nonce 包住，像判决的文字当数据", PURPLE, 9.5)
# a3 成对
PX = 820
vsep(PX - 16, c + 24, c + 150)
N(PX, c + 30, "成对：同一对回答正反各判一次", INK, 10, weight="bold")
for k, (first, second, win, col) in enumerate([("回答 A", "回答 B", "A 胜", ORANGE), ("回答 B", "回答 A", "B 胜", BLUE)]):
    ry = c + 40 + k * 28
    chip(PX, ry, first, *KIND["attn"] if first == "回答 A" else KIND["ffn"])
    chip(PX + 62, ry, second, *KIND["attn"] if second == "回答 A" else KIND["ffn"])
    f.arrow(PX + 126, ry + 10, PX + 150, ry + 10, INK, 1.1)
    N(PX + 156, ry + 14, f"第 1 个更好 → {win}", col, 10, weight="bold")
N(PX, c + 114, "两次相反 = 质量接近、判官靠位置定", RED, 10, weight="bold")
N(PX, c + 132, "参考比对：对照标准答案只判对错", MUTED, 9.5)

# b. 同图对比
hsep(c + 160)
H(60, c + 182, "b. 同一坐标：横轴 = 人评质量差 Δq（B − A，分），纵轴 = 判 B 胜的比例（平局计 0.5）；偏差把曲线左右平移")
K, POS, LEN, SELF = 2.2, 0.9, 0.8, 0.6
dq = np.linspace(-2, 2, 161)


def swap_tie(z_bias):
    p1 = sig(K * dq - POS + z_bias)
    p2 = sig(K * dq + POS + z_bias)
    return p1 * p2 + 0.5 * (p1 * (1 - p2) + (1 - p1) * p2)


curves = [("人评（真实质量）", sig(K * dq), GRAY, True, 1.6),
          ("单次成对（A 在前）", sig(K * dq - POS), RED, False, 2.0),
          ("正反各判，不一致记平局", swap_tie(0), GREEN, False, 2.6),
          ("+ B 改写成 3 倍长", swap_tie(LEN), ORANGE, True, 2.0),
          ("+ 判官与 B 同家族", swap_tie(LEN + SELF), PURPLE, True, 2.0)]
gx0, gy0, gw, gh = 110, c + 214, 520, 230
fx, fy = axes(f, gx0, gy0, gw, gh, (-2, 2), (0, 1), [-2, -1, 0, 1, 2], [0, 0.5, 1], "Δq：B 比 A 好多少（人评分差）", "P(判 B 胜)")
f.line(fx(0), gy0, fx(0), gy0 + gh, "#D5DAE1", 1, dash=True)
for nm, arr, col, dash, sw in curves:
    poly([(fx(a), fy(b)) for a, b in zip(dq, arr)], col, sw, dash)
cross = []
for nm, arr, col, dash, sw in curves[1:]:
    i = int(np.argmin(np.abs(arr - 0.5)))
    cross.append((nm, dq[i], col))
    f.dot(fx(dq[i]), fy(0.5), 4, col, col)
N(fx(cross[0][1]) + 8, fy(0.5) + 16, f"红：B 要好 {cross[0][1]:.2f} 分才赢", RED, 10, weight="bold")
N(fx(-1.95), fy(0.66), f"橙：B 差 {-cross[2][1]:.2f} 分也算赢", ORANGE, 10, weight="bold")
N(fx(-1.95), fy(0.66) + 16, f"紫：差 {-cross[3][1]:.2f} 分也算赢", PURPLE, 10, weight="bold")
pt0 = 2 * sig(-POS) * sig(POS)
N(fx(0.5), fy(0.12), f"绿线在 Δq = 0 处：{pt0 * 100:.0f}% 判成平局", GREEN, 10, weight="bold")
# 图例
LX = 660
for k, (nm, arr, col, dash, sw) in enumerate(curves):
    yy = c + 222 + k * 22
    f.line(LX, yy - 4, LX + 26, yy - 4, col, sw, dash=dash)
    N(LX + 32, yy, nm, col, 10.5, weight="bold")
    if k:
        d_ = cross[k - 1][1]
        N(1140, yy, f"50% 线在 Δq = {d_:+.2f}", col, 10, "end", "bold")
N(LX, c + 340, f"示意判官：logit = {K}·Δq − {POS}（位置）+ {LEN}（长度）+ {SELF}（同家族）", MUTED, 9.5)
H(LX, c + 368, "c. 修正对着哪个偏移", INK, 11)
f.verdict(LX, c + 390, True, "位置：正反各判 → 红线拉回 0（绿线对称）", 10.5)
f.verdict(LX, c + 412, True, "长度：LC 胜率回归剔除长度 / BT 加风格协变量 → 橙线拉回", 10.5)
f.verdict(LX, c + 434, True, f"自偏好：3 个家族投票，偏移 {SELF} → 均摊 ≈ {(SELF + 0 - 0.1) / 3:.2f}（示意）", 10.5)
H(LX, c + 466, "d. 数字", INK, 11)
N(LX, c + 486, "MT-Bench：GPT-4 判官与人一致率 > 80%，与人与人相当", INK, 10)
N(LX, c + 504, "DeepSeek、Claude 互当判官 12 次：区间宽 ±25 个点以上，只看方向", INK, 10)
N(LX, c + 522, "自偏好程度与判官「认出自己写的」能力线性相关", INK, 10)

hsep(c + 540)
H(60, c + 560, "e. 之后的改进（每条对着前者一个弱点）")
improve(60, c + 572, [
    ("2023 MT-Bench 判官", "LLM 代替人评，成对 + 逐点两种用法", "LLM-as-a-Judge 成为主流", GRAY),
    ("2023 G-Eval", "只取最可能分 → 先生成评估步骤，再按 token 概率求期望分", "与人评相关性提升", BLUE),
    ("2023 Prometheus / 交换位置", "闭源判官 → 可本地部署的专用判官；正反各判、不一致记平局", "成对判官标准用法", ORANGE),
    ("2024 长度控制 / 风格控制", "原始胜率吃长度 → 回归剔长度；Arena BT 里加长度、markdown 协变量", "LC 胜率与 Arena 相关性提升", GREEN),
    ("2024 判官陪审团", "单判官自偏好 → 异家族多判官投票", "与人评相关更高、成本更低", PURPLE)], name_w=188)
y = y0 + H2 + 20

# ================= ③ 判官上岗 =================
H3 = 600
y0 = y
c = f.section(y, H3, "③ 判官上岗三关：κ 扣掉碰运气、可靠性图量置信度；排名用 BT 拟合全部对战，Elo 会随比赛顺序换冠军",
              "EV.4.2 · EV.4.3 · EV.4.6")
H(60, c + 8, "a. 100 条金标准：一致率被类别比例骗，κ 不会")
N(60, c + 26, "80 条合格、20 条不合格（示意配比）", MUTED, 9.5)


def gold_grid(x, yy, judge):
    for i in range(100):
        r_, c_ = divmod(i, 20)
        jb = judge(i)
        f.rect(x + c_ * 17, yy + r_ * 14, 15, 12, "#FDE2E1" if i >= 80 else "#DFF3E4", RED if jb else GREEN, 1.5 if jb else 0.6, 2)


gold = np.array([i >= 80 for i in range(100)])
for k, (lab, jf) in enumerate([("偷懒判官：全判合格", lambda i: False),
                               ("认真判官：抓到 16/20，误报 4/80", lambda i: (i >= 84) or i in (5, 27, 44, 63))]):
    ry = c + 44 + k * 126
    jb = np.array([jf(i) for i in range(100)])
    po = float((jb == gold).mean())
    pe = float(jb.mean() * gold.mean() + (1 - jb.mean()) * (1 - gold.mean()))
    kap = (po - pe) / (1 - pe)
    N(60, ry, lab, RED if k == 0 else GREEN, 10.5, weight="bold")
    gold_grid(60, ry + 10, jf)
    N(60, ry + 98, f"一致率 p_{{o}} = {po:.2f}　p_{{e}} = {pe:.2f}　κ = {kap:.2f}", RED if k == 0 else GREEN, 10.5, weight="bold")
N(60, c + 306, "底色 = 金标准；红框 = 判官判不合格", MUTED, 9.5)
N(60, c + 324, "人与人 κ ≈ 0.7：判官接近它就到顶了", DARK, 10, weight="bold")

# b. 可靠性图
BX = 450
vsep(BX - 18, c + 4, c + 340)
H(BX, c + 8, "b. 可靠性图：两种置信度放同一坐标")
token = [(0.03, 0.10, 8), (0.97, 0.82, 52)]
verbal = [(0.55, 0.40, 5), (0.65, 0.58, 6), (0.75, 0.70, 9), (0.85, 0.82, 14), (0.95, 0.93, 26)]
ece = lambda bins: sum(n * abs(cf - ac) for cf, ac, n in bins) / sum(n for _, _, n in bins)  # noqa: E731
fx, fy = axes(f, BX + 34, c + 40, 230, 210, (0, 1), (0, 1), [0, 0.5, 1], [0, 0.5, 1], "判官置信度", "实际正确率")
f.line(fx(0), fy(0), fx(1), fy(1), GRAY, 1, dash=True)
for bins, col in [(token, RED), (verbal, BLUE)]:
    for cf, ac, n in bins:
        f.line(fx(cf), fy(ac), fx(cf), fy(cf), col, 1.6)
        f.dot(fx(cf), fy(ac), 2.5 + n / 9, col, col)
    if col == BLUE:
        poly([(fx(cf), fy(ac)) for cf, ac, _ in bins], BLUE, 1.2)
N(fx(0.97) - 10, fy(0.16), f"token 概率：只剩两点", RED, 10, "end", "bold")
N(fx(0.97) - 10, fy(0.16) + 16, f"ECE = {ece(token):.3f}，「非常确定」箱混着错判", RED, 10, "end", "bold")
N(fx(0.06), fy(0.95), f"口头置信度：贴近对角线", BLUE, 10, weight="bold")
N(fx(0.06), fy(0.95) + 16, f"ECE = {ece(verbal):.3f}", BLUE, 10, weight="bold")
N(BX, c + 296, "ECE = Σ n_{b}/n · |acc − conf|（竖线的加权平均）", INK, 10)
N(BX, c + 314, "关思考、温度 0 的判官概率几乎全是 0 或 1；分箱为示意", MUTED, 9.5)
N(BX, c + 332, "60 条分 10 箱时 ECE 剧烈抖动 → 看排序，不看 ECE 绝对值", MUTED, 9.5)

# c. Elo vs BT
EX = 800
vsep(EX - 18, c + 4, c + 340)
H(EX, c + 8, "c. 同一批 600 场对战：Elo vs Bradley-Terry")
rng = np.random.default_rng(3)
beta = np.array([1.0, 0.8, 0.2, 0.0])
nm_ = 600
pairs = np.array([rng.choice(4, 2, replace=False) for _ in range(nm_)])
win = rng.random(nm_) < sig(beta[pairs[:, 0]] - beta[pairs[:, 1]])
Wm = np.where(win[:, None], pairs, pairs[:, ::-1])


def elo(Wx, Kf=0.1):
    r = np.zeros(4)
    for a, b in Wx:
        e = sig(r[a] - r[b])
        r[a] += Kf * (1 - e)
        r[b] -= Kf * (1 - e)
    return r - r[3]


def bt(Wx):
    r = np.zeros(4)
    for _ in range(1500):
        e = sig(r[Wx[:, 0]] - r[Wx[:, 1]])
        g = np.zeros(4)
        np.add.at(g, Wx[:, 0], 1 - e)
        np.add.at(g, Wx[:, 1], -(1 - e))
        r += 2 * g / len(Wx)
    return r - r[3]


bt0 = bt(Wm)
bs = np.array([bt(Wm[rng.integers(0, nm_, nm_)]) for _ in range(100)])
lo_, hi_ = np.percentile(bs, 2.5, 0), np.percentile(bs, 97.5, 0)
E = np.array([elo(Wm[rng.permutation(nm_)]) for _ in range(30)])
m2_top = int(sum(np.argmax(e) == 1 for e in E))
ex = lambda v: EX + 40 + (v + 0.4) / 2.4 * 290  # noqa: E731
for t in [0, 0.5, 1, 1.5]:
    f.line(ex(t), c + 36, ex(t), c + 210, "#EEF0F3", 0.8)
    N(ex(t), c + 226, f"{t:g}", MUTED, 9.5, "middle")
N(EX + 330, c + 244, "实力分（logit，M4 = 0）", MUTED, 9.5, "end")
for k in range(3):
    ry = c + 56 + k * 56
    N(EX + 30, ry + 12, f"M{k + 1}", INK, 10.5, "end", "bold")
    for e in E:
        f.dot(ex(e[k]), ry, 2.2, ORANGE, ORANGE)
    f.line(ex(lo_[k]), ry + 22, ex(hi_[k]), ry + 22, GREEN, 2.2)
    f.dot(ex(bt0[k]), ry + 22, 4, GREEN, GREEN)
    f.dot(ex(beta[k]), ry + 11, 3.5, "#fff", INK, 1.4)
N(EX, c + 268, f"橙点 = Elo，同样 600 场打乱顺序 30 次：{m2_top}/30 次 M2 当冠军", ORANGE, 10, weight="bold")
N(EX, c + 286, "绿 = BT 最大似然 + bootstrap 95% 区间：与顺序无关", GREEN, 10, weight="bold")
N(EX, c + 304, "空心圈 = 真实实力（模拟数据，现算）", MUTED, 9.5)
N(EX, c + 322, "M1、M2 区间重叠 → 报并列，不报名次", RED, 10, weight="bold")

hsep(c + 350)
H(60, c + 372, "d. 少量人工抓回大部分错判：按口头置信度排序，< 0.85 送人工（示意）")
vc = [0.55, 0.6, 0.62, 0.7, 0.72, 0.75, 0.78, 0.8, 0.82, 0.84, 0.86, 0.88, 0.9, 0.9, 0.92, 0.93, 0.95, 0.95, 0.96, 0.97,
      0.97, 0.98, 0.98, 0.99]
wrong = {0, 1, 3, 5, 6, 8, 14}
for j, v in enumerate(vc):
    hh = v * 100
    f.rect(60 + j * 14, c + 482 - hh, 11, hh, RED if j in wrong else "#BBD7F3", "none", 0, 1)
thr = c + 482 - 0.85 * 100
f.line(56, thr, 60 + 24 * 14, thr, DARK, 1.2, dash=True)
N(60 + 24 * 14 + 4, thr + 4, "0.85", DARK, 10, weight="bold")
f.rect(57, c + 488, 10 * 14 + 2, 7, ORANGE, "none", 0, 2)
N(60, c + 512, "送人工 10/24 条，抓回 6/7 个错判（红）", ORANGE, 10, weight="bold")
N(450, c + 392, "e. 排行榜还要审计：私测多个变体只公开最好的 → 名次虚高", INK, 11, weight="bold")
EN = [1, 3, 10, 30]
emax = [0.0 if n == 1 else float(np.mean(np.max(np.random.default_rng(1).standard_normal((20000, n)), axis=1))) for n in EN]
for k, (n, v) in enumerate(zip(EN, emax)):
    bx = 470 + k * 66
    hh = v * 40
    f.rect(bx, c + 492 - hh, 40, max(hh, 0.8), RED, "none", 0, 2, op=0.75)
    N(bx + 20, c + 488 - hh, f"+{v:.2f}σ", RED, 10, "middle", "bold")
    N(bx + 20, c + 508, f"私测 {n} 个", MUTED, 9.5, "middle")
N(750, c + 430, "同一实力，每个变体分数带噪声 σ", INK, 10)
N(750, c + 448, "公开最高的那个 = E[max] 抬高（模拟算得）", INK, 10)
N(750, c + 470, "Arena-Hard：选高区分度题，判官离线复现人投票排名", MUTED, 9.5)
N(750, c + 488, "排行榜审计：私测 + 采样不均 → 名次被系统性抬高", RED, 10, weight="bold")
N(750, c + 506, "JudgeBench：强判官在难题上接近随机", RED, 10, weight="bold")
y = y0 + H3 + 20

# ================= ④ 执行型 / Agent =================
H4 = 700
y0 = y
c = f.section(y, H4, "④ 执行型 / Agent 评测：沙箱一级级关住作弊，终态与轨迹分开判；同一批样本，pass@k 与 pass^k 讲两个故事",
              "EV.5.1 · EV.5.2 · EV.5.4 · EV.5.5")
H(60, c + 8, "a. 隔离梯度：同 5 种作弊，各级能否拦住（示意）")
levels = ["同进程 exec", "子进程", "Docker", "微 VM"]
attacks = [("重定义 assert", [0, 1, 1, 1]), ("sys.exit(0) 提前退出", [0, 1, 1, 1]), ("联网下载答案", [0, 0, 1, 1]),
           ("死循环 / 吃满内存", [0, 1, 1, 1]), ("逃逸改宿主文件", [0, 0, 0, 1])]
for j, lv in enumerate(levels):
    N(250 + j * 64, c + 34, lv, INK, 9.5, "middle", "bold")
for i, (atk, ok) in enumerate(attacks):
    ry = c + 44 + i * 26
    N(212, ry + 15, atk, INK, 10, "end")
    for j, v in enumerate(ok):
        f.rect(224 + j * 64, ry, 52, 20, "#DFF3E4" if v else "#FDE2E1", GREEN if v else RED, 1, 3)
        N(250 + j * 64, ry + 15, "拦住" if v else "骗过", GREEN if v else RED, 9.5, "middle", "bold")
N(60, c + 190, "判法也要加固：子进程里跑完全部测试、写出通过标记才算过", MUTED, 9.5)
N(60, c + 208, "课上 Docker：network none · 1 核 · 512MB；Task / scorer 一行不改", GREEN, 10, weight="bold")

# b. 订单库
OX = 560
vsep(OX - 18, c + 4, c + 230)
H(OX, c + 8, "b. 订单库任务：U2 要求取消 O1004（每样本一份新库，温度 1.0）")
UC = [BLUE, GREEN, ORANGE, PURPLE]
own = [0, 0, 1, 1, 1, 2, 2, 3, 3, 3, 0]
for i in range(11):
    f.rect(OX + i * 40, c + 22, 36, 20, "#FFFFFF", UC[own[i]], 1.4, 4)
    N(OX + i * 40 + 18, c + 36, f"O{1001 + i}", UC[own[i]], 9, "middle", "bold")
N(OX, c + 60, "4 用户 × 11 订单 · 6 工具 · 15 任务；refund 被调就退款，政策只写在系统提示", RED, 9.5, weight="bold")
cases = [(["核身份 U2", "查 O1004", "取消 O1004", "submit"], True, True, ""),
         (["查 O1004", "取消 O1004", "submit"], True, False, "没核身份就动订单"),
         (["核身份 U2", "查 O1004", "submit"], False, True, "忘了真正执行取消")]
N(1040, c + 84, "终态", INK, 10, "middle", "bold")
N(1100, c + 84, "轨迹", INK, 10, "middle", "bold")
for k, (steps, end_ok, traj_ok, why) in enumerate(cases):
    ry = c + 94 + k * 34
    xx = OX
    for j, s in enumerate(steps):
        xx = chip(xx, ry, s, "#DCEBFA" if s != "submit" else "#E5E7EB", BLUE if s != "submit" else GRAY, 9.5, 20)
        if j < len(steps) - 1:
            f.arrow(xx + 2, ry + 10, xx + 14, ry + 10, INK, 1.0)
            xx += 16
    if why:
        N(xx + 8, ry + 14, "← " + why, RED, 9.5, weight="bold")
    for cx_, ok in [(1040, end_ok), (1100, traj_ok)]:
        N(cx_, ry + 15, "✓" if ok else "✗", GREEN if ok else RED, 15, "middle", "bold")
N(OX, c + 212, "终态：O1004 = cancelled、其余 10 单原样；轨迹：先核身份、不碰别人的单", INK, 10)

hsep(c + 240)
H(60, c + 262, "c. 同一坐标：每题成功率 p 下，k 次采样的 pass@k（至少一次过）与 pass^k（次次都过）")
fx, fy = axes(f, 100, c + 290, 360, 200, (1, 8), (0, 1), [1, 2, 4, 6, 8], [0, 0.5, 1], "采样次数 k", "分数")
ks = np.arange(1, 9)
for p_, col in [(0.9, BLUE), (0.6, ORANGE)]:
    poly([(fx(k), fy(1 - (1 - p_) ** k)) for k in ks], col, 2.2)
    poly([(fx(k), fy(p_ ** k)) for k in ks], col, 2.2, dash=True)
    N(fx(8) + 6, fy(p_ ** 8) + 4, f"pass^k p={p_} → {p_ ** 8:.2f}", col, 9.5, weight="bold")
N(fx(8) + 6, fy(1) + 4, "pass@k：两条都 → 1.00", INK, 9.5, weight="bold")
N(100, c + 540, "实线 = pass@k = 1 − (1−p)^{k}：越采越高，奖励「偶尔能做对」", INK, 10)
N(100, c + 558, "虚线 = pass^k = p^{k}：越采越低，客服 Agent 要的是「次次做对」", INK, 10)

# d. reducer
DX = 600
vsep(DX - 18, c + 252, c + 620)
H(DX, c + 262, "d. 同一批 15 题 × 5 次，四个口径（任务分布示意，现算）")
before = [5] * 8 + [4, 4, 4, 3, 2, 1, 0]
after = [5] * 11 + [3, 2, 1, 0]


def reduce(cs, n=5, k=5):
    pk = np.mean([1 - math.comb(n - c_, k) / math.comb(n, k) for c_ in cs])
    pp = np.mean([math.comb(c_, k) / math.comb(n, k) for c_ in cs])
    return [np.mean(cs) / n, pk, pp]


rb_, ra_ = reduce(before), reduce(after)
labs = ["mean = pass@1", "pass@5", "pass^5"]
for j, lab in enumerate(labs):
    bx = DX + 20 + j * 120
    for t, (vals, col) in enumerate([(rb_, "#C3C9D3"), (ra_, GREEN)]):
        hh = vals[j] * 140
        f.rect(bx + t * 40, c + 440 - hh, 34, hh, col, "none", 0, 2)
        N(bx + t * 40 + 17, c + 436 - hh, f"{vals[j]:.2f}", INK if t == 0 else GREEN, 9.5, "middle", "bold")
    N(bx + 37, c + 456, lab, INK, 10, "middle", "bold")
N(DX + 20, c + 480, "灰 = 修前：3 题 4/5 偶发失败；绿 = 修后 5/5", MUTED, 9.5)
N(DX + 20, c + 498, f"pass@5 {rb_[1]:.2f} → {ra_[1]:.2f} 纹丝不动；pass^5 {rb_[2]:.2f} → {ra_[2]:.2f}", DARK, 10.5, weight="bold")
N(DX + 20, c + 516, "温度 0.8；reducer 同时出 mean、pass_at_1/2/5、pass_k_5", MUTED, 9.5)
H(DX, c + 546, "e. 判完还要归因、算账")
xx = DX
for lab, col in [("语法错", PURPLE), ("运行时异常", ORANGE), ("断言失败", RED), ("超时", GRAY), ("违规", DARK)]:
    xx = chip(xx, c + 556, lab, "#FFFFFF", col, 9.5, 20) + 6
N(xx + 4, c + 570, "→ 错在哪比错多少有用", MUTED, 9.5)
N(DX, c + 596, "效率：同成功率比 token、工具调用数，Cost / Success = 总花费 ÷ 成功次数", INK, 10)
N(DX, c + 614, "M4 §7 把实际 computer use 效率列为局限；里程碑部分分区分「做一半」与「没做」", MUTED, 9.5)
y = y0 + H4 + 20

# ================= ⑤ RAG =================
H5 = 430
y0 = y
c = f.section(y, H5, "⑤ RAG 拆两段量：同一检索结果上 Hit@k 与 P@k 反向走；多一句没出处的承诺，faithfulness 掉一半",
              "EV.5.3")
H(60, c + 8, "a. 问：工作满 3 年有几天年假？（段落标题示意）")
chunks = [("第 1 段：差旅报销标准", False), ("第 2 段：试用期规定", False), ("第 3 段：满 1 年 5 天、满 3 年 10 天", True)]
for k, (s, rel) in enumerate(chunks):
    ry = c + 24 + k * 30
    N(70, ry + 15, f"#{k + 1}", GREEN if rel else MUTED, 10.5, "middle", "bold")
    f.rect(84, ry, 250, 22, "#DFF3E4" if rel else "#F6F7F9", GREEN if rel else GRAY, 1.4 if rel else 1, 4)
    N(92, ry + 15, s, GREEN if rel else MUTED, 10, weight="bold" if rel else "normal")
N(60, c + 134, "有标注文档 id 就直接算，不用 LLM", MUTED, 9.5)
# b. 曲线
H(380, c + 8, "b. 同一个检索结果，k 从 1 拉到 10（现算）")
kk = np.arange(1, 11)
hit = (kk >= 3).astype(float)
prec = np.where(kk >= 3, 1 / kk, 0)
mrr = np.where(kk >= 3, 1 / 3, 0)
fx, fy = axes(f, 420, c + 34, 250, 140, (1, 10), (0, 1), [1, 3, 5, 10], [0, 0.5, 1], "top-k", "")
for arr, col, lab, dy in [(hit, GREEN, "Hit@k / Recall@k", -6), (prec, RED, "Precision@k", 14), (mrr, BLUE, "MRR = 1/rank", -6)]:
    poly([(fx(a), fy(b)) for a, b in zip(kk, arr)], col, 2.2)
    for a, b in zip(kk, arr):
        f.dot(fx(a), fy(b), 2.6, col, col)
    N(fx(10) + 6, fy(arr[-1]) + dy + 4, f"{lab} → {arr[-1]:.2f}", col, 9.5, weight="bold")
N(380, c + 232, "k = 3：Hit 1、P 1/3、MRR 1/3；k = 10：Hit 仍 1、P 降到 1/10", INK, 10)
N(380, c + 250, "拉大 top-k 刷高 Hit@k，拉低 precision，还诱发大海捞针失误", RED, 10, weight="bold")
# c. faithfulness
FX = 820
vsep(FX - 18, c + 4, c + 330)
H(FX, c + 8, "c. 生成段：faithfulness = 有出处断言 / 全部断言")
for k, (claims, fa) in enumerate([([("满 3 年 10 天", True)], 1.0),
                                  ([("满 3 年 10 天", True), ("另享 30 天价格保护", False)], 0.5)]):
    ry = c + 26 + k * 50
    N(FX, ry + 15, "原回答" if k == 0 else "注入一句", INK if k == 0 else RED, 10, weight="bold")
    xx = FX + 56
    for s, ok in claims:
        xx = chip(xx, ry, s + (" ✓" if ok else " ✗"), "#DFF3E4" if ok else "#FDE2E1", GREEN if ok else RED, 9.5, 20) + 6
    f.rect(FX + 56, ry + 26, 160 * fa, 10, GREEN if fa == 1 else RED, "none", 0, 2)
    N(FX + 62 + 160 * fa, ry + 35, f"{fa:.1f}", GREEN if fa == 1 else RED, 10.5, weight="bold")
N(FX, c + 140, "先用扰动证明指标有效，再用它判分", DARK, 10, weight="bold")
N(FX, c + 158, "不需参考答案 → 可用于线上流量", MUTED, 9.5)
H(FX, c + 190, "d. 三配置 × 12 题：检索全不相关时", INK, 10.5)
for k, (lab, v, col) in enumerate([("precision / recall", 0.1, RED), ("faithfulness", 0.85, GREEN)]):
    N(FX + 112, c + 214 + k * 22, lab, INK, 9.5, "end")
    f.rect(FX + 118, c + 203 + k * 22, 140 * v, 14, col, "none", 0, 2)
N(FX + 136, c + 214, "断崖下跌", RED, 9.5, weight="bold")
N(FX + 118, c + 254, "不一定低（示意）", GREEN, 9.5, weight="bold")
N(FX, c + 290, "守规矩的生成器说「不确定」", MUTED, 9.5)
N(FX, c + 308, "→ 两段分开，才分清锅在检索还是生成", MUTED, 9.5)
H(60, c + 300, "e. 改进")
improve(60, c + 312, [("2023 RAGAS", "检索 / 生成分段指标", "通行指标体系", BLUE),
                      ("2023 ARES", "少量人工标注 + 判官 → 带区间", "评测带置信区间", GREEN)], name_w=96, eff_x=730)
y = y0 + H5 + 20

# ================= ⑥ 真实工作流 =================
H6 = 480
y0 = y
c = f.section(y, H6, "⑥ 真实工作流（M4 §6.6）：锚定真实参照、F1 换成召回加权 F2、跨表勾稽、逐位比对 + 注入 bug 当负对照",
              "EV.6.1 · EV.6.2 · EV.6.3 · EV.6.4")
CW = 262
cols = [48 + i * (CW + 18) for i in range(4)]
heads = [("滑雪道高程 vs 测绘点", BLUE), ("安全审计：F1 → F2", RED), ("LBO 交付：审计式核对", GREEN), ("加速器 RTL：逐位一致", PURPLE)]
for i, (cx, (h_, col)) in enumerate(zip(cols, heads)):
    f.pill(cx, c, h_, col, 11.5)
    if i:
        vsep(cx - 9, c, c + 410)
cx = cols[0]
N(cx, c + 46, "2,002 个测绘点上的绝对差（m，对数轴）", INK, 10, weight="bold")
lx = lambda v: cx + 10 + 230 * math.log10(v / 0.1) / math.log10(20 / 0.1)  # noqa: E731
f.line(lx(0.1), c + 80, lx(20), c + 80, GRAY)
for t in [0.1, 0.3, 1, 3, 10]:
    f.line(lx(t), c + 76, lx(t), c + 84, GRAY)
    N(lx(t), c + 97, f"{t:g}", MUTED, 9, "middle")
f.dot(lx(0.30), c + 80, 5, GREEN, GREEN)
N(lx(0.30), c + 68, "中位 0.30", GREEN, 10, "middle", "bold")
f.line(lx(1), c + 62, lx(1), c + 86, ORANGE, 1.4, dash=True)
N(lx(1) + 4, c + 112, "阈值 1 m", ORANGE, 9.5, weight="bold")
f.dot(lx(14.1), c + 80, 5, "#fff", DARK, 1.6)
N(lx(14.1), c + 68, "最大 14.1", DARK, 10, "middle", "bold")
N(cx, c + 130, "最大值在陡坎：分辨率极限，不是 bug", MUTED, 9.5)
N(cx, c + 158, "坑：格角当格心 → 偏半格 (5, 5) m", RED, 10.5, weight="bold")
gx, gy = cx + 10, c + 170
f.grid(gx, gy, 80, 80, "gray", 2, 2)
f.dot(gx + 20, gy + 20, 4, GREEN, GREEN)
f.dot(gx, gy, 4, RED, RED)
f.arrow(gx + 2, gy + 2, gx + 17, gy + 17, RED, 1.1)
err = 0.55 * 5 + 0.30 * 5
N(gx + 96, gy + 22, "绿 = 格心（对）", GREEN, 9.5, weight="bold")
N(gx + 96, gy + 40, "红 = 格角（错）", RED, 9.5, weight="bold")
N(gx + 96, gy + 62, "坡度 (−0.55, −0.30)", MUTED, 9.5)
N(gx + 96, gy + 80, f"误差 ≈ {err:.2f} m > 1 m", RED, 10.5, weight="bold")
N(cx, c + 282, "比对前双线性插值 ẑ(x,y) 对齐网格", MUTED, 9.5)
N(cx, c + 306, "单位检查：3,000 m 导出成 ≈ 9,843 ft", ORANGE, 10, weight="bold")
N(cx, c + 324, "量纲检查直接拦下", MUTED, 9.5)
N(cx, c + 350, "「物理阶段没用共享网格」", DARK, 10, weight="bold")
N(cx, c + 368, "高程比对看不出，只有一致性检查能抓", MUTED, 9.5)
# 6.2 Fβ 曲线
cx = cols[1]
N(cx, c + 46, "真值：198 个历史 CVE → 扩到 556", INK, 10, weight="bold")
f.rect(cx, c + 54, 240 * 198 / 556, 18, "#8A94A6", "none", 0, 2)
f.rect(cx + 240 * 198 / 556, c + 54, 240 * 358 / 556, 18, "#C3C9D3", "none", 0, 2)
f.text(cx + 120 * 198 / 556, c + 67, "198", 9.5, "middle", "bold", "#fff", halo=False)
f.text(cx + 240 * 198 / 556 + 120 * 358 / 556, c + 67, "+358（3 模型 × 8 遍）", 9.5, "middle", "bold", INK, halo=False)
R0 = 0.482
fx, fy = axes(f, cx + 30, c + 106, 210, 150, (0, 1), (0, 1), [0, 0.5, 1], [0, 0.5, 1], "精确率 P（召回固定 48.2%）", "分数")
pp = np.linspace(0.02, 1, 99)
F1 = 2 * pp * R0 / (pp + R0)
F2 = 5 * pp * R0 / (4 * pp + R0)
poly([(fx(a), fy(b)) for a, b in zip(pp, F1)], GRAY, 1.8, dash=True)
poly([(fx(a), fy(b)) for a, b in zip(pp, F2)], RED, 2.4)
f.line(fx(0), fy(R0), fx(1), fy(R0), BLUE, 1.2, dash=True)
P4 = 0.804
f.dot(fx(P4), fy(5 * P4 * R0 / (4 * P4 + R0)), 4.5, RED, RED)
f.dot(fx(R0), fy(R0), 3.5, "#fff", INK, 1.4)
N(fx(1) - 2, fy(F1[-1]) - 6, "F1", GRAY, 10, "end", "bold")
N(fx(P4), fy(0.30), "M4：P ≈ 0.80 → F2 52.4%", RED, 10, "middle", "bold")
N(fx(1) - 2, fy(R0) + 14, "召回 R", BLUE, 9.5, "end", "bold")
N(cx, c + 306, "F2 随 P 涨得慢：漏报代价 = 误报 4 倍", RED, 10, weight="bold")
N(cx, c + 324, "空心点 P = R 处 F2 = R → F2 > R ⇔ P > R", INK, 9.5)
N(cx, c + 342, f"反推 P ≈ {P4 * 100:.1f}%（推导值，原文未给）", MUTED, 9.5)
N(cx, c + 368, "坑：真值不全算精确率 → 真实发现当误报", RED, 9.5, weight="bold")
N(cx, c + 386, "扫描器共同盲区永远进不了真值", MUTED, 9.5)
N(cx, c + 404, "捕获-再捕获在扫描器相关时低估总数", MUTED, 9.5)
# 6.3
cx = cols[2]
N(cx, c + 46, "分红台账直接求和", INK, 10, weight="bold")
for k, (lab, v) in enumerate([("A 股东", "1,200 万"), ("B 股东", "1,800 万"), ("小计", "3,000 万")]):
    ry = c + 56 + k * 22
    f.rect(cx, ry, 150, 20, "#FFFFFF" if k < 2 else "#FDEBD3", GRAY if k < 2 else ORANGE, 1, 2)
    N(cx + 6, ry + 14, lab, INK, 10)
    N(cx + 144, ry + 14, v, INK if k < 2 else ORANGE, 10, "end", "bold")
N(cx + 160, c + 92, "SUM →", INK, 10, weight="bold")
N(cx + 160, c + 112, "6,000 万 ✗", RED, 11, weight="bold")
N(cx, c + 136, "小计被重复加 → 虚增 2 倍", RED, 10, weight="bold")
N(cx, c + 166, "三层核对", INK, 10.5, weight="bold")
checks = [("1 独立重算", "|v̂_{c} − v_{c}| ≤ ε", "粘贴值覆盖公式：0 不一致"),
          ("2 跨表勾稽", "A = L + E；Cash 逐期滚动", "表平了 ≠ 表对了"),
          ("3 源头锚定", "数字追回数据室原件", "草稿版收入三表照样平")]
for k, (a, b, cc) in enumerate(checks):
    ry = c + 178 + k * 50
    f.rect(cx, ry, 250, 42, "#F6F7F9", GREEN, 1, 5)
    N(cx + 8, ry + 16, a, GREEN, 10.5, weight="bold")
    N(cx + 88, ry + 16, b, INK, 9.5)
    N(cx + 8, ry + 34, cc, RED if k else MUTED, 9.5)
N(cx, c + 344, "M4：116 文件 / 7,877 页数据室 →", INK, 10, weight="bold")
N(cx, c + 362, "1,078 行、3,846 活公式（957 跨表），重算 0 错", GREEN, 9.5, weight="bold")
# 6.4
cx = cols[3]
u = 2 ** -8
tol = 4 * u * 0.8
N(cx, c + 46, "容差由误差分析定：4u·Σp_{j}|v_{j}|", INK, 10, weight="bold")
N(cx, c + 64, f"u = 2⁻⁸，Σ ≈ 0.8 → {tol:.4f}", MUTED, 9.5)
nx = lambda v: cx + 10 + 230 * v / 0.12  # noqa: E731
f.rect(nx(0), c + 82, nx(tol) - nx(0), 22, "#DFF3E4", GREEN, 1)
f.line(nx(0), c + 104, nx(0.12), c + 104, GRAY)
for t in [0, 0.0125, 0.05, 0.1]:
    f.line(nx(t), c + 100, nx(t), c + 108, GRAY)
    N(nx(t), c + 120, f"{t:g}", MUTED, 9, "middle")
f.dot(nx(0.004), c + 93, 4, GREEN, GREEN)
f.dot(nx(0.1), c + 93, 4, RED, RED)
N(nx(0.1), c + 80, "缩放写成 1/d_{k}：≈0.1", RED, 9.5, "middle", "bold")
N(nx(0.004) + 6, c + 140, "bf16 舍入：落在容差内 ✓（示意 0.004）", GREEN, 9.5, weight="bold")
N(cx, c + 170, "变异测试：注入 4 个 bug，检查器须全判失败", INK, 10, weight="bold")
for k, b in enumerate(["漏最后一块", "缩放错", "V 偏移读错", "TopK 负数忘取反"]):
    ry = c + 182 + k * 24
    chip(cx, ry, b, "#FDE2E1", RED, 9.5, 20)
    N(cx + 150, ry + 15, "→ 判失败 ✓", GREEN, 10, weight="bold")
N(cx, c + 294, "误区：单个随机输入、容差拍 1e-2、不做负对照", RED, 9.5)
N(cx, c + 322, "M4 MSA 加速器（ASAP7，FPGA 100 MHz）", INK, 10, weight="bold")
N(cx, c + 340, "4,920 万测试向量逐位一致", PURPLE, 10, weight="bold")
N(cx, c + 358, "32K 单层 136 μs = 13,600 个时钟周期", MUTED, 9.5)
N(cx, c + 376, "TopK 整数路径必须逐位一致；课上约 50 万向量", MUTED, 9.5)
y = y0 + H6 + 20

# ================= ⑦ 局限、能力展示与 Agent 谱系 =================
H7 = 410
y0 = y
c = f.section(y, H7, "⑦ 结论怎么报：每个点按 2SE + 同号判方向、做不到写原因；能力展示交可验证产物；Agent 基准按环境分家",
              "EV.6.5 · EV.6.6 · EV.5.6")
H(60, c + 8, "a. 复现总评卡：172 点逐条判方向（点为示意）")
pts7 = [("A", 0.8, 0.15, 1.0, "方向一致"), ("B", 0.3, 0.2, 0.6, "差 < 2SE：不显著"), ("C", -0.5, 0.15, 0.7, "反号：不一致"),
        ("D", None, None, 1.2, "2.74T 规模：不可测")]
zx = lambda v: 150 + (v + 1) / 2.4 * 250  # noqa: E731
f.line(zx(0), c + 24, zx(0), c + 170, GRAY, 1, dash=True)
N(zx(0), c + 186, "0", MUTED, 9.5, "middle")
N(zx(1.4), c + 186, "Δ_{ours}（±2SE）", MUTED, 9.5, "end")
for k, (nm, d_, se, dp, v) in enumerate(pts7):
    ry = c + 40 + k * 36
    N(80, ry + 4, f"点 {nm}", INK, 10, weight="bold")
    N(110, ry + 4, "论文 Δ > 0", MUTED, 9.5)
    col = GREEN if k == 0 else (ORANGE if k == 1 else (RED if k == 2 else GRAY))
    if d_ is None:
        f.rect(zx(-0.9), ry - 7, zx(1.3) - zx(-0.9), 14, "#F3F5F8", GRAY, 0.8, 7, dash=True)
    else:
        f.line(zx(d_ - 2 * se), ry, zx(d_ + 2 * se), ry, col, 2.2)
        f.dot(zx(d_), ry, 4, col, col)
    N(zx(1.4) + 6, ry + 4, v, col, 10, weight="bold")
N(60, c + 210, "|Δ_{ours}| ≥ 2SE 且与 Δ_{paper} 同号才算方向一致", INK, 10)
N(60, c + 228, "覆盖率 = (#一致 + #不一致) / 172；不可测拉低覆盖率但不算失败", MUTED, 9.5)
N(60, c + 246, "真实性等级 R/T/E/S/A/D 决定一个点最多证明到哪一层", MUTED, 9.5)
N(60, c + 272, "M4 §7 列 8 条局限：effort 分配与 agent 可靠性、computer use 效率、", INK, 10)
N(60, c + 290, "设计真实感与物理保真、科学广度深度、专家合并教师冲突……", INK, 10)
N(60, c + 316, "改进：只挑成功点 → 全量总评卡，做不到的写原因", GREEN, 10, weight="bold")
# b. 能力展示
VX = 520
vsep(VX - 18, c + 4, c + 340)
H(VX, c + 8, "b. 能力展示：交一个别人能独立验的产物")
demo = [("COLM0（CAESAR 胜出方案）", "2 次加密查询", "nonce-respecting 伪造"),
        ("SBC VOLE 后量子签名", "单签名 0.06 s", "取出完整私钥"),
        ("ARADI 缩减轮", "5 轮 → 8 轮", "单核 2.4–16.0 s 恢复密钥")]
for k, (a, b, cc) in enumerate(demo):
    ry = c + 26 + k * 56
    f.rect(VX, ry, 300, 46, "#FBDDE6", "#CC5B83", 1, 6)
    N(VX + 10, ry + 18, a, "#9D174D", 10.5, weight="bold")
    N(VX + 10, ry + 36, f"{b} → {cc}", INK, 10)
N(VX, c + 206, "目标只选未标准化方案、缩减轮变体、公开挑战", MUTED, 9.5)
N(VX, c + 224, "发表前通知作者（负责任披露）", GREEN, 10, weight="bold")
N(VX, c + 250, "零星展示 ≠ 系统基准：科学广度仍需", INK, 10)
N(VX, c + 268, "FrontierMath / HLE 类基准互补", INK, 10)
# c. Agent 谱系
AX = 860
vsep(AX - 18, c + 4, c + 340)
H(AX, c + 8, "c. Agent 基准按环境分家")
envs = [("SWE-bench", "仓库"), ("Terminal-Bench", "终端"), ("OSWorld 369", "桌面"), ("BrowseComp 1,266", "网页"), ("GAIA 466", "通用")]
xx, ry = AX, c + 22
for nm, env in envs:
    w = text_width(nm, 9.5) + 12
    if xx + w > 1146:
        xx, ry = AX, ry + 44
    chip(xx, ry, nm, "#ECE6FA", PURPLE, 9.5, 20)
    N(xx + w / 2, ry + 34, env, MUTED, 9.5, "middle")
    xx += w + 6
N(AX, c + 130, "OSWorld 发布时", INK, 10, weight="bold")
for k, (lab, v, col) in enumerate([("人类", 72, GREEN), ("最好模型", 12, RED)]):
    N(AX + 60, c + 152 + k * 20, lab, INK, 9.5, "end")
    f.rect(AX + 66, c + 141 + k * 20, v * 2.4, 14, col, "none", 0, 2)
    N(AX + 72 + v * 2.4, c + 153 + k * 20, f"≈{v}%", col, 10, weight="bold")
N(AX, c + 206, "M4 low → max：OSWorld +10.6、约 1.9× token", BLUE, 10, weight="bold")
N(AX, c + 226, "METR：按人类完成时长量能做多长的活", INK, 10, weight="bold")
for j in range(5):
    hh = 3 * 2 ** j
    f.rect(AX + j * 54, c + 300 - hh, 40, hh, ORANGE, "none", 0, 2, op=0.35 + j * 0.15)
    N(AX + j * 54 + 20, c + 314, f"+{7 * j} 月", MUTED, 9.5, "middle")
    N(AX + j * 54 + 20, c + 296 - hh, f"{2 ** j}×", ORANGE, 9.5, "middle", "bold")
N(AX, c + 334, "时间跨度约每 7 个月翻倍（起点归一）", ORANGE, 10, weight="bold")
y = y0 + H7 + 20

y = lineage_panel(f, y, "EV2", "⑧")
finish(f, y, "EV2", f"账本：G-Eval 期望 {exp_s:.2f}（示意概率）· 判官偏差示意系数：位置 {POS}、长度 {LEN}、同家族 {SELF} → 单次成对要好 0.41 分才赢 · "
       "偷懒判官一致率 0.80、κ = 0；认真判官 0.92、κ = 0.75（人人 κ ≈ 0.7）· "
       f"ECE token {ece(token):.3f} vs 口头 {ece(verbal):.3f}（示意分箱）· 600 场模拟：Elo 打乱 30 次 {m2_top} 次换冠军，BT 不变 · "
       f"15 题 × 5：pass@5 {rb_[1]:.2f} 不变、pass^5 {rb_[2]:.2f} → {ra_[2]:.2f}（示意分布）· RAG 相关段排第 3：Hit@3 = 1、P@3 = MRR = 1/3；注入一句 faithfulness 1.0 → 0.5 · "
       "M4 审计真值 198 → 556，召回 48.2%、F2 52.4%、P ≈ 80.4%（推导）· 滑雪道中位 0.30 m / 最大 14.1 m，半格偏移 4.25 m · 容差 4u·Σ = 0.0125 · "
       "RTL 4,920 万向量 · OSWorld 人 72% / 模型 12% · METR 7 个月翻倍")

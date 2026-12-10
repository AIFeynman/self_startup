"""EV1 评测基础：基准分类、统计严谨性与污染检测。
贯穿例子：模型 A、B 做同一批 100 道题，A 61%、B 69%（EV.2.2 材料原例：60 道都对、30 道都错、10 道分歧 B 9 : A 1）。
数字照抄 map.json；区间、p 值、MDE、pass@k 曲线用 Python 现算；标“示意”的是为画机制编的玩具数值。"""
import math
import random
import sys
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
import numpy as np  # noqa: E402

GRAY = "#8A94A6"
Z = 1.96


def wald(k, n):
    p = k / n
    h = Z * math.sqrt(p * (1 - p) / n)
    return max(0, p - h), p + h


def wilson(k, n):
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return max(0, c - h), c + h


def axes(f, x, y, w, h, xr, yr, xt, yt, xl="", yl="", logx=False, xfmt="{:g}", yfmt="{:g}"):
    def fx(v):
        if logx:
            return x + w * (math.log10(v) - math.log10(xr[0])) / (math.log10(xr[1]) - math.log10(xr[0]))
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
        f.text(x + w, y + h + 32, xl, 10.5, "end", color=MUTED)
    if yl:
        f.text(x, y - 10, yl, 10.5, "start", color=MUTED)
    return fx, fy


def polyline(f, pts, color, sw=2.0, dash=False):
    d = "M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts)
    f.path(d, color, sw, dash=dash)


def ci_bar(f, x0, x1, y, color, h=10):
    f.line(x0, y, x1, y, color, 2.2)
    f.line(x0, y - h / 2, x0, y + h / 2, color, 2)
    f.line(x1, y - h / 2, x1, y + h / 2, color, 2)


f, y = start("EV1", "贯穿例子：模型 A、B 做同一批 100 道题，A 对 61、B 对 69——B 真的更强吗？")
y = graph_panel(
    f, y, "EV1", "① 图谱：题从哪来 → 用什么基准、怎么判分 → 分数怎么读；污染与饱和让基准失效、被替换",
    lanes=[("题从哪来 · 会不会失效", 0, 1), ("考什么 · 怎么判分", 1, 3), ("分数怎么读 · 统计", 3, 5)],
    pos={"EV.3.2": (0, 0), "EV.3.6": (0, 1), "EV.3.4": (0, 2), "EV.3.5": (0, 3), "EV.3.3": (0, 4), "EV.3.1": (0, 5),
         "EV.1.4": (1, 0), "EV.1.2": (1, 1), "EV.1.1": (1, 2), "EV.1.6": (1, 3), "EV.1.8": (1, 4),
         "EV.1.5": (2, 0), "EV.1.3": (2, 1), "EV.1.7": (2, 3),
         "EV.2.5": (3, 0), "EV.2.7": (3, 1), "EV.2.6": (3, 2), "EV.2.1": (3, 3), "EV.2.4": (3, 4),
         "EV.2.3": (4, 2), "EV.2.2": (4, 4)},
    edges=[("EV.1.4", "EV.3.2", "饱和后按通过率分层", "cause"), ("EV.1.2", "EV.3.6", "MMLU 饱和被换", "cause"),
           ("EV.3.4", "EV.3.6", "泄题致基准失效", "cause"), ("EV.3.4", "EV.3.5", "无语料改黑盒", "evo"),
           ("EV.3.3", "EV.3.5", "来源主导 Min-K%", "cause"), ("EV.3.1", "EV.3.3", "长尾靠合成补", "solve"),
           ("EV.1.1", "EV.1.2", "十选项压随机基线", "use"), ("EV.1.1", "EV.2.6", "考法要写死", "use"),
           ("EV.1.5", "EV.2.5", "要无偏 pass@k", "use"), ("EV.1.3", "EV.2.7", "分数随 effort 变", "use"),
           ("EV.2.1", "EV.2.2", "配对更灵敏", "evo"), ("EV.2.1", "EV.2.4", "区间反推题量", "use"),
           ("EV.2.2", "EV.2.4", "ρ 降所需题量", "solve"), ("EV.2.1", "EV.2.3", "成簇要聚类 SE", "evo")],
    cols=5, rows=6, card_w=178, row_gap=60, ids="EV.1–EV.3 · 21 个知识点")

# ================= ② 四种判分 =================
y0 = y
H2 = 500
y = f.section(y0, H2, "② 同一道题有四种判法：比选项概率、抽最终答案、跑隐藏测试、程序查格式——换判法分数就变",
              "EV.1.1 · EV.1.2 · EV.1.4 · EV.1.5 · EV.1.7")
CW = 262
cols = [48 + i * (CW + 18) for i in range(4)]
heads = [("比概率 loglikelihood", BLUE, "MMLU / ARC / C-Eval：每个选项一次请求"),
         ("抽答案 generate_until", ORANGE, "GSM8K / MATH / AIME：生成到 Question: 截止"),
         ("跑测试 执行判分", GREEN, "HumanEval 164 · MBPP ~1,000 · SWE-bench"),
         ("程序查指令 IFEval", PURPLE, "~500 条 prompt · 25 类可验证指令")]
for cx, (h, c, s) in zip(cols, heads):
    f.pill(cx, y, h, c, 12)
    f.text(cx, y + 42, s, 10, "start", color=MUTED)
    f.line(cx + CW + 9, y, cx + CW + 9, y + 330, "#D5DAE1", 1, dash=True)

# --- col1: 选项 log p，acc vs acc_norm
cx = cols[0]
yy = y + 64
f.text(cx, yy, "问：铁轨为什么留缝？（示意数值）", 11, "start", "bold")
opts = [("A", "生锈", [-1.1, -1.0]), ("B", "热胀冷缩留余量", [-0.6, -0.3, -0.4, -0.3, -0.4, -0.4]),
        ("C", "省钢材", [-1.2, -0.9, -1.0]), ("D", "好看", [-1.3, -1.3])]
sums = [sum(v) for _, _, v in opts]
norms = [s / len(t) for s, (_, t, _) in zip(sums, opts)]
f.text(cx + 178, yy + 18, "Σlog p", 9.5, "middle", "bold", MUTED)
f.text(cx + 228, yy + 18, "÷字数", 9.5, "middle", "bold", MUTED)
for i, (lab, txt, lp) in enumerate(opts):
    ry = yy + 26 + i * 27
    f.text(cx + 8, ry + 14, lab, 11, "middle", "bold", GREEN if lab == "B" else INK)
    f.cells(cx + 18, ry + 2, [-v for v in lp], cw=20, ch=18, color=(63, 134, 204), vmax=1.4, gap=1)
    for j, v in enumerate(lp):
        f.text(cx + 28 + j * 21, ry + 15, f"{-v:g}", 8.5, "middle", color=INK, halo=False)
    best_s = sums[i] == max(sums)
    best_n = norms[i] == max(norms)
    f.text(cx + 178, ry + 15, f"{sums[i]:.1f}", 10.5, "middle", "bold", RED if best_s else MUTED)
    f.text(cx + 228, ry + 15, f"{norms[i]:.2f}", 10.5, "middle", "bold", GREEN if best_n else MUTED)
    if best_s:
        f.rect(cx + 160, ry, 36, 20, "none", RED, 1.3, 4)
    if best_n:
        f.rect(cx + 207, ry, 42, 20, "none", GREEN, 1.3, 4)
f.text(cx, yy + 142, "格子 = 每 token 的 −log p，越深越不像", 9.5, "start", color=MUTED)
f.verdict(cx, yy + 162, False, "acc 选 A：长选项多乘几个 <1", 10.5)
f.verdict(cx, yy + 180, True, "acc_norm 选 B：按字数归一", 10.5)
f.text(cx, yy + 204, "随机基线（看选项数）", 10.5, "start", "bold")
f.text(cx + 120, yy + 204, "红虚线 = minimind-3 C-Eval 24.89", 9.5, "start", "bold", RED)
for i, (lab, v) in enumerate([("二选一 PIQA", 50), ("四选一 MMLU", 25), ("十选一 Pro", 10)]):
    bx = cx + i * 86
    f.rect(bx + 20, yy + 226 + (50 - v) * 0.8, 30, v * 0.8, "#BBD7F3" if i < 2 else BLUE, "none", 0, 2)
    f.text(bx + 35, yy + 222 + (50 - v) * 0.8, f"{v}%", 10, "middle", "bold", BLUE)
    f.text(bx + 35, yy + 280, lab, 9.5, "middle", color=MUTED)
f.line(cx + 96, yy + 226 + 25 * 0.8 + 0.4, cx + 164, yy + 226 + 25 * 0.8 + 0.4, RED, 1.2, dash=True)


# --- col2: 抽答案
cx = cols[1]
yy = y + 64
f.text(cx, yy, "GSM8K 5-shot 贪心，两份输出：", 11, "start", "bold")
outs = [("…一共 18 个。#### 18", True, True), ("…所以答案是 18 个。", False, True)]
f.text(cx + 178, yy + 18, "strict", 9.5, "middle", "bold", MUTED)
f.text(cx + 228, yy + 18, "flexible", 9.5, "middle", "bold", MUTED)
for i, (s, st, fl) in enumerate(outs):
    ry = yy + 26 + i * 30
    f.rect(cx, ry, 156, 22, *KIND["attn"], 1, 4)
    f.text(cx + 6, ry + 15, s, 10, "start", "normal", INK)
    for k, ok in enumerate([st, fl]):
        f.text(cx + 178 + 50 * k, ry + 16, "✓" if ok else "✗", 14, "middle", "bold", GREEN if ok else RED)
f.text(cx, yy + 102, "strict 只认 '#### 数字'；flexible 取最后一个数", 9.5, "start", color=MUTED)
f.text(cx, yy + 118, "两者分差测的是格式遵循，不是数学", 10.5, "start", "bold", RED)
f.text(cx, yy + 152, "AIME 每年只 30 题 → 每题采 16–64 次", 10.5, "start", "bold")
samp = [1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 0, 1, 0]
for j, v in enumerate(samp):
    f.rect(cx + j * 15, yy + 162, 13, 18, "#B7E1C2" if v else "#FDE2E1", GREEN if v else RED, 0.8, 2)
f.text(cx, yy + 198, f"一道题 16 次对 {sum(samp)} 次 → avg@16 = {sum(samp) / 16:.3f}（示意）", 10, "start", "bold", ORANGE)
f.text(cx, yy + 216, "再在题间平均；MATH 要做 LaTeX 等价判定", 9.5, "start", color=MUTED)
f.text(cx, yy + 248, "生成式 + 判官抽取：推理模型时代主流口径", 10, "start", "bold", DARK)
f.text(cx, yy + 266, "代价：抽取规则本身也要验证", 9.5, "start", color=MUTED)

# --- col3: 执行判分
cx = cols[2]
yy = y + 64
f.rect(cx, yy, 120, 44, *KIND["ffn"], 1.2, 4)
f.text(cx + 6, yy + 16, "模型代码", 10, "start", "bold", BLUE)
f.text(cx + 6, yy + 34, "def add(a, b): …", 10, "start", color=INK)
f.rect(cx, yy + 50, 120, 44, *KIND["gray"], 1.2, 4)
f.text(cx + 6, yy + 66, "隐藏测试", 10, "start", "bold", GRAY)
f.text(cx + 6, yy + 84, "assert add(2,3)==5", 10, "start", color=INK)
f.arrow(cx + 124, yy + 46, cx + 150, yy + 46, INK, 1.4)
f.hw(cx + 154, yy - 6, 106, 108, "cpu", "沙箱", "")
f.text(cx + 207, yy + 46, "拼成一个程序", 9.5, "middle", color=MUTED)
f.text(cx + 207, yy + 66, "跑一遍", 9.5, "middle", color=MUTED)
f.text(cx + 207, yy + 88, "exit 0 → ✓", 11, "middle", "bold", GREEN)
f.text(cx, yy + 126, "SWE-bench：真实 GitHub issue，整仓依赖", 10.5, "start", "bold")
f.rect(cx, yy + 136, 240, 16, "#E5E7EB", GRAY, 1, 2)
f.rect(cx, yy + 136, 240 * 500 / 2294, 16, GREEN, "none", 0, 2)
f.text(cx + 4, yy + 148, "500", 9.5, "start", "bold", "#fff", halo=False)
f.text(cx + 236, yy + 148, "2,294", 9.5, "end", "bold", MUTED)
f.text(cx, yy + 168, "Verified：人工筛出可解、测试合理的 500 个", 9.5, "start", color=GREEN)
f.text(cx, yy + 184, "每题一个镜像，动辄数 GB", 9.5, "start", color=MUTED)
f.text(cx, yy + 204, "M4 Code++ 分档：low → max", 10.5, "start", "bold")
for k, (lab, v) in enumerate([("low", 32.0), ("max", 50.3)]):
    f.text(cx + 30, yy + 226 + k * 20, lab, 10, "end", color=MUTED)
    f.rect(cx + 36, yy + 214 + k * 20, v * 3.6, 15, GREEN if k else "#B7E1C2", "none", 0, 2)
    f.text(cx + 40 + v * 3.6, yy + 226 + k * 20, f"{v}", 10, "start", "bold", GREEN)
f.text(cx, yy + 266, "+18.3 分，约 1.5× 输出 token", 10, "start", "bold", ORANGE)

# --- col4: IFEval
cx = cols[3]
yy = y + 64
f.rect(cx, yy, 250, 22, *KIND["purple"], 1, 4)
f.text(cx + 6, yy + 15, "指令：写 3 段、≤100 字、含“退货”", 10.5, "start", "bold", PURPLE)
f.text(cx, yy + 44, "回答：", 10, "start", "bold")
for k, w in enumerate([150, 120]):
    f.rect(cx + 36, yy + 32 + k * 16, w, 11, "#E5E7EB", GRAY, 0.8, 2)
f.text(cx + 200, yy + 52, "2 段 · 86 字", 9.5, "start", color=MUTED)
checks = [("段数 = 3？", "实际 2", False), ("字数 ≤ 100？", "86", True), ("含“退货”？", "命中", True)]
for k, (q, a, ok) in enumerate(checks):
    ry = yy + 76 + k * 24
    f.rect(cx, ry, 96, 18, "#FFFFFF", PURPLE, 1, 3)
    f.text(cx + 48, ry + 13, q, 9.5, "middle", "bold", PURPLE)
    f.arrow(cx + 100, ry + 9, cx + 124, ry + 9, PURPLE, 1.1)
    f.text(cx + 130, ry + 13, a, 10, "start", color=INK)
    f.text(cx + 180, ry + 14, "✓" if ok else "✗", 14, "middle", "bold", GREEN if ok else RED)
f.text(cx, yy + 164, "instruction 级 2/3 = 0.67", 11, "start", "bold", GREEN)
f.text(cx, yy + 182, "prompt 级（全对才算）= 0", 11, "start", "bold", RED)
f.text(cx, yy + 200, "再乘 strict / loose → 四个分数", 9.5, "start", color=MUTED)
f.text(cx, yy + 232, "替代 MT-Bench 判官 1–10 打分", 10.5, "start", "bold", DARK)
f.text(cx, yy + 250, "MT-Bench：80 道两轮题，8 类", 9.5, "start", color=MUTED)
f.text(cx, yy + 266, "程序判分 → 没有判官偏差", 9.5, "start", color=MUTED)

# 底部：格式敏感
by = y + 362
f.line(48, by - 12, 1152, by - 12, "#D5DAE1", 1, dash=True)
f.text(48, by + 8, "判法之外，换 prompt 外壳也会动分（同一 0.5B 模型、同一批题）", 11.5, "start", "bold")
items = [("只换选项格式（字母 / 倒序字母 / 全文等 5 种）", 10, ORANGE), ("0.5B → 1.5B 的尺寸差", 10, BLUE)]
for k, (lab, v, c) in enumerate(items):
    ry = by + 22 + k * 24
    f.text(400, ry + 13, lab, 10.5, "end")
    f.rect(410, ry, v * 22, 16, c, "none", 0, 3)
    f.text(416 + v * 22, ry + 13, "≈10 个点" if k == 0 else "同一量级", 10.5, "start", "bold", c)
f.text(760, by + 34, "套不套对话模板、0-shot vs 5-shot 也改分", 10.5, "start", color=MUTED)
f.text(760, by + 54, "5-shot 上下文长数倍 → 固定预算下：多 shot 还是多题？", 10.5, "start", color=MUTED)
f.text(760, by + 74, "→ 报告必须写明判法、抽取方式、模板", 10.5, "start", "bold", RED)
y = y0 + H2 + 20


def H(x, yy, s, col=INK, size=12, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=10.5, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def improve_rows(x, yy, rows, w=1092):
    for k, (nm, what, eff, col_) in enumerate(rows):
        by_ = yy + k * 27
        f.rect(x, by_, 176, 21, col_, "none", 0, 10, op=0.14)
        N(x + 10, by_ + 15, nm, col_, 10.5, weight="bold")
        N(x + 188, by_ + 15, what, INK, 10.5)
        N(x + w, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
    return yy + len(rows) * 27


rng = np.random.default_rng(0)
# 逐题数据：60 都对、30 都错、9 只有 B 对、1 只有 A 对
qa = np.array([1] * 60 + [0] * 30 + [0] * 9 + [1] * 1)
qb = np.array([1] * 60 + [0] * 30 + [1] * 9 + [0] * 1)

# ================= ③ 区间与检验 =================
y0 = y
H3 = 730
c = f.section(y0, H3, "③ 区间与检验：同一组 100 题，不配对的区间跨 0、配对只看 10 道分歧题就显著；0/20 时只有 Wilson 不塌",
              "EV.2.1 · EV.2.2")
H(60, c + 8, "a. 原理一步步：100 题逐题看（一格 = 一题），比较只看两人不一致的题")
GX, GY, CS = 60, c + 22, 19
order = list(range(100))
random.Random(3).shuffle(order)
col_of = {"both": ("#B7E1C2", GREEN), "none": ("#E5E7EB", GRAY), "b": (BLUE, BLUE), "a": (ORANGE, ORANGE)}
kinds = ["both"] * 60 + ["none"] * 30 + ["b"] * 9 + ["a"]
for p_, idx in enumerate(order):
    r_, c_ = divmod(p_, 10)
    kind = kinds[idx]
    fill, st = col_of[kind]
    hot = kind in ("a", "b")
    f.rect(GX + c_ * CS, GY + r_ * CS, CS - 3, CS - 3, fill, RED if hot else st, 1.6 if hot else 0.6, 2)
LGX = GX + 206
for k, (kind, lab) in enumerate([("both", "两个都对 60"), ("none", "两个都错 30"), ("b", "只有 B 对 9"), ("a", "只有 A 对 1")]):
    fill, st = col_of[kind]
    f.rect(LGX, GY + 4 + k * 22, 14, 14, fill, st, 1, 2)
    N(LGX + 20, GY + 16 + k * 22, lab, st if kind in "ab" else INK, 10.5, weight="bold" if kind in "ab" else "normal")
N(LGX, GY + 112, "A = 60 + 1 = 61 · B = 60 + 9 = 69", INK, 10.5)
N(LGX, GY + 130, "90 道同对同错：对“谁更强”没有信息", MUTED, 10.5)
f.arrow(LGX, GY + 150, LGX + 40, GY + 150, RED, 1.3)
N(LGX + 46, GY + 154, "McNemar 只看 10 道分歧", RED, 10.5, weight="bold")
for j in range(10):
    f.rect(LGX + j * 20, GY + 164, 17, 17, BLUE if j < 9 else ORANGE, RED, 1.2, 2)
N(LGX + 206, GY + 178, "9 : 1", INK, 13, weight="bold")
p_mc = 2 * sum(comb(10, i) for i in range(2)) / 1024
N(GX, GY + 214, f"零假设：两模型一样强 → 分歧题各半，像掷 10 次硬币；出现 9 : 1 或更偏的精确 p = {p_mc:.3f}", GREEN, 10.5, weight="bold")

# b. 为什么
H(60, c + 270, "b. 为什么配对能压方差：两模型逐题同对同错 → 协方差大，差值里互相抵掉")
va, vb = qa.var(), qb.var()
cov = float(np.mean(qa * qb) - qa.mean() * qb.mean())
vd = va + vb - 2 * cov
bxs = 120
SCL = 720
for k, (lab, parts) in enumerate([("不配对 Var a + Var b", [(va, ORANGE, f"Var a {va:.3f}"), (vb, BLUE, f"Var b {vb:.3f}")]),
                                  ("配对 再减 2Cov", [(vd, GREEN, "")])]):
    yy = c + 288 + k * 30
    N(bxs + 76, yy + 14, lab, INK, 10.5, "end")
    x = bxs + 84
    for v, col_, l_ in parts:
        f.rect(x, yy, v * SCL, 20, col_, "none", 0, 3, op=0.85)
        if l_:
            f.text(x + v * SCL / 2, yy + 14, l_, 10, "middle", "bold", "#FFFFFF", halo=False)
        x += v * SCL
    N(x + 6, yy + 14, f"{sum(p[0] for p in parts):.3f}", col_, 10.5, weight="bold")
N(bxs + 84 + vd * SCL + 50, c + 332, f"2Cov = 2 × {cov:.3f} = {2 * cov:.3f} 被抵掉", GREEN, 10.5, weight="bold")
se_u = math.sqrt((va + vb) / 100)
se_p = math.sqrt(vd / 100)
N(60, c + 366, f"差值 SE = √(Var/n)：不配对 {se_u * 100:.1f} 点 → 配对 {se_p * 100:.1f} 点（逐题数据算得）；相邻 checkpoint 逐题相关 ≈ 1，最该配对", MUTED, 10.5)

# c1. 差值区间：5 种算法同一坐标
RX = 640
f.line(RX - 24, c + 4, RX - 24, c + 380, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "c. 同一组数据，差值 B − A 的 95% 区间：四种算法放同一根轴")
B = 4000
ia = rng.integers(0, 100, (B, 100))
ib = rng.integers(0, 100, (B, 100))
d_un = qb[ib].mean(1) - qa[ia].mean(1)
d_pr = qb[ia].mean(1) - qa[ia].mean(1)
rows_ci = [("Wald 不配对", 0.08 - Z * se_u, 0.08 + Z * se_u, RED),
           ("bootstrap 不配对", *np.percentile(d_un, [2.5, 97.5]), ORANGE),
           ("Wald 配对", 0.08 - Z * se_p, 0.08 + Z * se_p, GREEN),
           ("配对 bootstrap", *np.percentile(d_pr, [2.5, 97.5]), DARK)]
gx = lambda v: RX + 120 + 290 * (v + 0.10) / 0.35  # noqa: E731
axy = c + 162
f.line(gx(-0.10), axy, gx(0.25), axy, GRAY)
for t in [-0.10, -0.05, 0, 0.05, 0.10, 0.15, 0.20, 0.25]:
    f.line(gx(t), axy - 4, gx(t), axy + 4, GRAY)
    N(gx(t), axy + 17, f"{t * 100:+.0f}" if abs(t) > 1e-9 else "0", MUTED, 9.5, "middle")
N(gx(0.25), axy + 32, "差值（百分点）", MUTED, 9.5, "end")
f.line(gx(0), c + 24, gx(0), axy, RED, 1.2, dash=True)
for k, (nm, lo, hi, col_) in enumerate(rows_ci):
    ry = c + 36 + k * 30
    N(RX + 112, ry + 4, nm, col_, 10.5, "end", "bold")
    ci_bar(f, gx(lo), gx(hi), ry, col_)
    f.dot(gx(0.08), ry, 3.5, col_, col_)
    ok = lo > 0
    N(gx(hi) + 6, ry + 4, f"[{lo * 100:+.1f}, {hi * 100:+.1f}] {'不含 0 ✓' if ok else '跨 0 ✗'}", col_, 10, weight="bold")
N(RX, axy + 50, f"McNemar 精确检验（不给区间）：p = {p_mc:.3f} < 0.05 ✓，结论与配对区间一致", DARK, 10.5, weight="bold")
N(RX, axy + 68, "差别不在“用不用 bootstrap”，在“配不配对”：重采样单位必须是题（两模型一起抽）", MUTED, 10)

# c2. 单比例区间 Wald / Wilson / bootstrap
H(RX, c + 262, "同一坐标看单个分数的区间：n = 20 题，答对 k 题")
n20 = 20
ks = np.arange(0, 21)
wl = [wald(k, n20) if 0 < k < n20 else (k / n20, k / n20) for k in ks]
wi = [wilson(k, n20) for k in ks]
bs = [tuple(np.percentile(rng.binomial(n20, k / n20, 4000) / n20, [2.5, 97.5])) for k in ks]
fx, fy = axes(f, RX + 40, c + 282, 300, 126, (0, 20), (0, 1), [0, 5, 10, 15, 20], [0, 0.5, 1], "答对题数 k", "", yfmt="{:.0%}")
for arr, col_, dash, nm in [(wl, RED, True, "Wald"), (bs, ORANGE, True, "bootstrap"), (wi, GREEN, False, "Wilson")]:
    for j in (0, 1):
        polyline(f, [(fx(k), fy(min(1, max(0, arr[k][j])))) for k in ks], col_, 2.2 if nm == "Wilson" else 1.6, dash)
LX2 = RX + 360
f.line(LX2, c + 292, LX2 + 22, c + 292, GREEN, 2.2)
N(LX2 + 28, c + 296, f"Wilson：0/20 上界 {wi[0][1] * 100:.1f}%", GREEN, 10.5, weight="bold")
f.line(LX2, c + 314, LX2 + 22, c + 314, RED, 1.6, dash=True)
N(LX2 + 28, c + 318, "Wald：0/20 = [0, 0]", RED, 10.5, weight="bold")
f.line(LX2, c + 336, LX2 + 22, c + 336, ORANGE, 1.6, dash=True)
N(LX2 + 28, c + 340, "bootstrap：也是 [0, 0]", ORANGE, 10.5, weight="bold")
N(LX2, c + 364, "k 在两端时只有 Wilson 还有宽度", INK, 10.5, weight="bold")
N(LX2, c + 382, f"0/9 → Wilson 上界 {wilson(0, 9)[1] * 100:.1f}%", MUTED, 10)
N(LX2, c + 398, "攻击 0/20 ≠ “完全防住”", RED, 10)

# d. 数字 + e. 改进
dy = c + 472
f.line(48, dy - 18, 1152, dy - 18, "#D5DAE1", 1, dash=True)
H(60, dy, f"d. 关键数：100 题、p = 0.5 时单分数半宽 ±{Z * math.sqrt(0.25 / 100) * 100:.1f} 点 · 题量 ×4 误差才减半")
N(60, dy + 20, "差值 SE 约为单项的 √2 倍，差值要超过约 2 倍差值 SE 才算分得开 · 1 万题报 71.43%，第二位小数无意义", INK, 10.5)
H(60, dy + 50, "e. 之后的改进（每条对准前一种做法的弱点）")
improve_rows(60, dy + 62, [
    ("Wilson 区间 1927", "Wald 在 p 靠近 0/1、n 小时塌缩 → 用得分检验反解区间", f"0/20 上界 {wi[0][1] * 100:.1f}%", BLUE),
    ("bootstrap 1979", "公式只管准确率 → 重采样题目，任意指标（F1、BLEU、胜率）都能给区间", "任意指标有区间", ORANGE),
    ("McNemar / 配对 bootstrap", "不配对把同对同错的 90 题也算进方差 → 只看分歧题", "[+2.0, +14.0] 显著", GREEN),
    ("评测误差棒规范 2024", "报告只写点估计 → 每个分数带区间，比较时报配对差值", "很多差距落回噪声", PURPLE),
])
y = y0 + H3 + 20

# ================= ④ 题量与聚类 =================
y0 = y
H4 = 440
c = f.section(y0, H4, "④ 题量与聚类：100 题只看得清约 20 个点的差；题成簇时 naive SE 低估，有效样本远少于题数",
              "EV.2.3 · EV.2.4 · EV.3.2")
H(60, c + 8, "MDE = 2.8·√(2p(1−p)(1−ρ)/n)，p = 0.5；ρ = 两模型逐题相关")
ns = [10 ** (1.5 + i * 0.05) for i in range(51)]
fx, fy = axes(f, 100, c + 36, 440, 210, (30, 10000), (0, 40), [30, 100, 300, 1000, 3000, 10000], [0, 10, 20, 30, 40],
              "每个模型的题数 n（对数轴）", "MDE（百分点）", logx=True)


def mde(n, rho):
    return 100 * 2.8 * math.sqrt(2 * 0.25 * (1 - rho) / n)


for rho, col_, lab, xl in [(0, RED, "不配对 ρ = 0", 300), (0.5, ORANGE, "ρ = 0.5", 900), (0.8, GREEN, "配对 ρ = 0.8（假设）", 150)]:
    polyline(f, [(fx(n), fy(min(mde(n, rho), 40))) for n in ns if mde(n, rho) <= 40.5], col_)
    li = [0, 0.5, 0.8].index(rho)
    f.line(fx(1500), fy(37 - li * 4.5), fx(2200), fy(37 - li * 4.5), col_, 2)
    N(fx(2300), fy(37 - li * 4.5) + 4, lab, col_, 10.5, weight="bold")
for n, rho, col_ in [(100, 0, RED), (100, 0.8, GREEN)]:
    v = mde(n, rho)
    f.dot(fx(n), fy(v), 4, col_, col_)
    N(fx(n) - 8, fy(v) + 4, f"{v:.1f}", col_, 10.5, "end", "bold")
f.line(fx(30), fy(10), fx(10000), fy(10), PURPLE, 1, dash=True)
N(fx(10000), fy(10) - 5, "几十题门禁：只能拦 ~10 点的大回归", PURPLE, 10, "end", "bold")
N(100, c + 300, "分清 1 个点：配对也要上万题；100 题验证 +2% 无意义", INK, 10.5, weight="bold")
N(100, c + 318, "提效：按通过率分层只留“不稳 + 稳挂”题（⑦）、IRT 选约百题近似全集", DARK, 10.5)
N(100, c + 336, "线上 A/B 同一公式，n 换成每组流量", MUTED, 10)

# 右：聚类 SE 模拟
RX = 640
f.line(RX - 24, c + 4, RX - 24, c + 350, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "50 篇 × 每篇 8 题，重复 400 次：naive SE 低估多少（模拟）")
G, M = 50, 8
iccs = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
true_r, rob_r = [], []
for icc in iccs:
    if icc == 0:
        pc = np.full((400, G), 0.6)
    else:
        s_ = 1 / icc - 1
        pc = rng.beta(0.6 * s_, 0.4 * s_, (400, G))
    xs_ = rng.random((400, G, M)) < pc[:, :, None]
    means = xs_.mean((1, 2))
    naive = math.sqrt(0.6 * 0.4 / (G * M))
    true_r.append(means.std() / naive)
    rob = xs_.mean(2).std(1, ddof=1) / math.sqrt(G)
    rob_r.append(rob.mean() / naive)
fx, fy = axes(f, RX + 40, c + 36, 300, 200, (0, 0.5), (0.8, 2.4), iccs, [1.0, 1.5, 2.0], "簇内相关 ICC", "SE ÷ naive SE")
icl = np.linspace(0, 0.5, 30)
polyline(f, [(fx(v), fy(math.sqrt(1 + (M - 1) * v))) for v in icl], PURPLE, 1.6, True)
f.line(fx(0), fy(1), fx(0.5), fy(1), RED, 2)
for v, t_, r_ in zip(iccs, true_r, rob_r):
    f.dot(fx(v), fy(t_), 4.5, INK, INK)
    f.dot(fx(v), fy(r_), 3, GREEN, GREEN)
LX3 = RX + 360
f.line(LX3, c + 52, LX3 + 20, c + 52, RED, 2)
N(LX3 + 26, c + 56, "naive：当 400 道独立", RED, 10.5, weight="bold")
f.dot(LX3 + 10, c + 76, 4.5, INK, INK)
N(LX3 + 26, c + 80, "真实 SE（400 次重复）", INK, 10.5, weight="bold")
f.dot(LX3 + 10, c + 100, 3, GREEN, GREEN)
N(LX3 + 26, c + 104, "按篇聚类 SE", GREEN, 10.5, weight="bold")
f.line(LX3, c + 124, LX3 + 20, c + 124, PURPLE, 1.6, dash=True)
N(LX3 + 26, c + 128, "√(1 + (m−1)·ICC)", PURPLE, 10.5, weight="bold")
neff = G * M / (1 + (M - 1) * 0.3)
N(LX3, c + 160, f"ICC 0.3：有效样本 ≈ {neff:.0f}", RED, 10.5, weight="bold")
N(LX3, c + 178, f"naive 低估 {true_r[3]:.2f} 倍（模拟）", RED, 10.5)
N(RX, c + 290, "多 epoch 同理：同一题多采几次 = 一簇 → 先按题平均，再在题间算误差", INK, 10.5, weight="bold")
for k, (lab, se, col_, ok) in enumerate([("冒烟 4 题 × 2 次", 20, RED, False), ("正式 32 题 × 4 次", 7, GREEN, True)]):
    f.verdict(RX, c + 314 + k * 22, ok, f"M4 复现卡 {lab}：按题聚类 SE ≈ {se} 点，Δ = +25 {'< 2SE 不能判方向' if not ok else '可判'}", 10.5)
N(RX, c + 362, "客服 300 条 = 60 会话 × 5 轮 → 簇按会话定义", MUTED, 10)
y = y0 + H4 + 20

# ================= ⑤ pass@k 族 =================
y0 = y
H5 = 700
c = f.section(y0, H5, "⑤ 多次采样怎么记分：pass@k 越跑越高、pass^k 越跑越低；题目难度不均时两条都向均值收拢",
              "EV.2.5 · EV.2.7 · EV.1.4")
H(60, c + 8, "a. 原理一步步：一道题采 n = 10 次、对 c = 3 次，估 k = 3")
for j in range(10):
    ok = j in (1, 4, 8)
    f.dot(76 + j * 26, c + 34, 9, "#B7E1C2" if ok else "#FDE2E1", GREEN if ok else RED, 1.4)
    N(76 + j * 26, c + 38, "✓" if ok else "✗", GREEN if ok else RED, 10, "middle", "bold")
N(340, c + 38, "均值 avg@10 = c/n = 0.3", ORANGE, 10.5, weight="bold")
ub_at = 1 - comb(7, 3) / comb(10, 3)
nv_at = 1 - 0.7 ** 3
ub_hat = comb(3, 3) / comb(10, 3)
nv_hat = 0.3 ** 3
tbl = [("", "无偏（从 10 次里不放回取 3 次）", "朴素（把 c/n 当真 p）"),
       ("pass@3 至少一次对", f"1 − C(7,3)/C(10,3) = {ub_at:.3f}", f"1 − 0.7³ = {nv_at:.3f}"),
       ("pass^3 三次全对", f"C(3,3)/C(10,3) = {ub_hat:.3f}", f"0.3³ = {nv_hat:.3f}")]
for r_, row in enumerate(tbl):
    for k, s_ in enumerate(row):
        xx = [60, 190, 420][k]
        N(xx, c + 72 + r_ * 22, s_, [INK, GREEN, RED][k] if r_ else MUTED, 10.5, weight="bold" if r_ else "normal")
# b. 为什么朴素有偏
H(60, c + 158, "b. 为什么朴素估计偏低：f(p) = 1 − (1 − p)³ 是凹函数，ĉ/n 的抖动被压扁")
fx, fy = axes(f, 100, c + 178, 250, 130, (0, 1), (0, 1), [0, 0.3, 0.5, 1], [0, 0.5, 1], "ĉ / n", "")
pl = np.linspace(0, 1, 40)
polyline(f, [(fx(v), fy(1 - (1 - v) ** 3)) for v in pl], BLUE, 2)
pmf = [comb(10, i) * 0.3 ** i * 0.7 ** (10 - i) for i in range(11)]
for i, pm in enumerate(pmf):
    if pm > 0.01:
        f.dot(fx(i / 10), fy(1 - (1 - i / 10) ** 3), 2 + 14 * pm, ORANGE, ORANGE)
ef = sum(pm * (1 - (1 - i / 10) ** 3) for i, pm in enumerate(pmf))
f.line(fx(0), fy(0.657), fx(1), fy(0.657), GREEN, 1, dash=True)
f.line(fx(0), fy(ef), fx(1), fy(ef), RED, 1, dash=True)
N(380, c + 200, f"真 p = 0.3：pass@3 = {0.657:.3f}", GREEN, 10.5, weight="bold")
N(380, c + 220, f"朴素估计的期望 = {ef:.3f}（算得）", RED, 10.5, weight="bold")
N(380, c + 240, "橙点 = ĉ/n 的二项分布（点越大越常见）", MUTED, 10)
N(380, c + 262, "k 越大、p 越小，偏得越多", MUTED, 10)
N(380, c + 282, "无偏式要求每题 n ≥ k", MUTED, 10)

# c. 同一坐标：pass@k / mean / pass^k，独立 vs 难度不均
RX = 640
f.line(RX - 24, c + 4, RX - 24, c + 340, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "c. 同一批题、同一坐标：五条口径随 k 怎么走（Beta 难度拟合 M4 两个点，示意）")
m4 = 0.482


def at3(s_):
    a_, b_ = m4 * s_, (1 - m4) * s_
    return 1 - b_ * (b_ + 1) * (b_ + 2) / (s_ * (s_ + 1) * (s_ + 2))


lo_, hi_ = 0.01, 100.0
for _ in range(60):
    mid = math.sqrt(lo_ * hi_)
    lo_, hi_ = (mid, hi_) if at3(mid) < 0.709 else (lo_, mid)
sB = math.sqrt(lo_ * hi_)
pq = rng.beta(m4 * sB, (1 - m4) * sB, 20000)
kk = np.arange(1, 11)
cur = {"indep_at": [1 - (1 - m4) ** k for k in kk], "het_at": [float(np.mean(1 - (1 - pq) ** k)) for k in kk],
       "mean": [m4] * 10, "het_hat": [float(np.mean(pq ** k)) for k in kk], "indep_hat": [m4 ** k for k in kk]}
cn = rng.binomial(10, pq[:4000])
cur["naive_at"] = [float(np.mean(1 - (1 - cn / 10) ** k)) for k in kk]
fx, fy = axes(f, RX + 40, c + 40, 330, 230, (1, 10), (0, 1), list(kk), [0, 0.25, 0.5, 0.75, 1], "k（采样次数）", "", yfmt="{:.0%}")
styles = [("indep_at", GREEN, True, "pass@k 独立假设"), ("het_at", GREEN, False, "pass@k 难度不均"),
          ("naive_at", GRAY, True, "朴素估计（n = 10）"), ("mean", ORANGE, False, "avg@k = 均值"),
          ("het_hat", RED, False, "pass^k 难度不均"), ("indep_hat", RED, True, "pass^k 独立假设")]
for key, col_, dash, nm in styles:
    polyline(f, [(fx(k), fy(v)) for k, v in zip(kk, cur[key])], col_, 2.2 if not dash else 1.5, dash)
f.dot(fx(1), fy(0.482), 4.5, INK, INK)
f.dot(fx(3), fy(0.709), 4.5, INK, INK)
f.dot(fx(3), fy(0.861), 4, "#FFFFFF", GREEN, 1.6)
N(fx(3) + 8, fy(0.709) + 14, "M4 实测 70.9%", INK, 10, weight="bold")
N(fx(3) + 8, fy(0.861) + 4, "独立假设 86.1%", GREEN, 10, weight="bold")
N(fx(1) + 8, fy(0.482) - 6, "Pass@1 48.2%", INK, 10, weight="bold")
LX4 = RX + 390
for k, (key, col_, dash, nm) in enumerate(styles):
    f.line(LX4, c + 52 + k * 20, LX4 + 22, c + 52 + k * 20, col_, 2.2 if not dash else 1.5, dash=dash)
    N(LX4 + 28, c + 56 + k * 20, nm, col_, 10, weight="bold")
N(LX4, c + 192, "本质差异：", INK, 10.5, weight="bold")
N(LX4, c + 210, "pass@k 只要一次对，", MUTED, 10)
N(LX4, c + 226, "pass^k 要次次对；", MUTED, 10)
N(LX4, c + 242, "难题永远不对、易题", MUTED, 10)
N(LX4, c + 258, "永远对 → 多跑没用", MUTED, 10)
N(RX, c + 324, "恒有 pass@k ≥ 均值 ≥ pass^k；每题全过或全挂时三者相等，pass@k 的增量只来自 0 < c < n 的题", INK, 10.5, weight="bold")
N(RX, c + 342, f"拟合 Beta 难度 a + b = {sB:.2f}：用独立假设外推 Pass@3 会高估 {86.1 - 70.9:.1f} 点", MUTED, 10)

# d. 关键数 + effort
dy = c + 380
f.line(48, dy - 16, 1152, dy - 16, "#D5DAE1", 1, dash=True)
H(60, dy, "d. 关键数：p = 0.8 时 pass@5 = 1 − 0.2⁵ = 99.97%、pass^5 = 0.8⁵ ≈ 33%")
N(560, dy, "τ-bench 强模型 pass^1 约六成 → pass^8 两成多 · AIME 每题采 16–64 次", INK, 10.5)
H(60, dy + 30, "多花 token 换分：M4 五档 effort，low → max 的增量与 token 倍数", INK, 11.5)
fx, fy = axes(f, 100, dy + 54, 300, 150, (1, 6), (0, 20), [1, 2, 3, 4, 5, 6], [0, 10, 20], "输出 token 倍数（low = 1）", "Δ 分")
for nm, tx, dv, col_ in [("Code++", 1.5, 18.3, GREEN), ("OSWorld", 1.9, 10.6, BLUE), ("Frontier Finance", 5.7, 7.4, RED)]:
    f.line(fx(1), fy(0), fx(tx), fy(dv), col_, 2)
    f.dot(fx(tx), fy(dv), 4.5, col_, col_)
    N(fx(tx) + (8 if tx < 5 else -6), fy(dv) - 8, f"{nm} +{dv}（{tx}×）", col_, 10.5, "start" if tx < 5 else "end", "bold")
f.dot(fx(1), fy(0), 4.5, INK, INK)
N(430, dy + 70, "斜率 = 每多 1 倍 token 换几分：", INK, 10.5, weight="bold")
N(430, dy + 90, "Code++ ≈ 36.6 点 / 倍（推算）", GREEN, 10.5, weight="bold")
N(430, dy + 110, "Finance 默认开 max：成本 5.7×，只换 +7.4", RED, 10.5, weight="bold")
N(430, dy + 130, "5 档分数、token 都单调增 = 5 点全在 Pareto 前沿", MUTED, 10)
N(430, dy + 150, "低档多跑几次（pass@k）也能补回一部分", MUTED, 10)
H(760, dy + 30, "e. 之后的改进", INK, 11.5)
imp5 = [("2021 无偏 pass@k", "朴素式偏低 → 不放回组合估计", BLUE), ("2024 pass^k", "pass@k 掩盖不稳 → 次次都对", RED),
        ("2024 inspect reducer", "一次评测同出三条曲线", PURPLE), ("2026 M4 Pass@3", "70.9% < 86.1%：运行相关", INK),
        ("2024 成本归一排行榜", "只看分 → 分数 × 花费", ORANGE), ("2025 自适应 effort", "平均 token 降、分基本保持", GREEN)]
for k, (nm, what, col_) in enumerate(imp5):
    by_ = dy + 44 + k * 24
    f.rect(760, by_, 140, 19, col_, "none", 0, 9, op=0.14)
    N(768, by_ + 14, nm, col_, 10, weight="bold")
    N(908, by_ + 14, what, INK, 10)
y = y0 + H5 + 20

# ================= ⑥ 污染检测族 =================
y0 = y
H6 = 850
c = f.section(y0, H6, "⑥ 污染检测：13-gram 只抓原文；黑盒看最难 token 有多不难，Min-K%++ 再按位置难度归一",
              "EV.3.4 · EV.3.5 · EV.3.3")
H(60, c + 8, "a. 白盒一步步：评测题与训练语料比连续 13 个 token")
cx = 60
for k, (lab, hl, colh) in enumerate([("评测题", range(3, 16), RED), ("语料原文", range(3, 16), RED),
                                     ("语料改写", [3, 4, 7, 8, 9, 12, 13], ORANGE)]):
    yy = c + 24 + k * 36
    N(cx, yy + 13, lab, INK, 10, weight="bold")
    for j in range(18):
        hot = j in hl
        f.rect(cx + 58 + j * 17, yy, 15, 17, ("#FDE2E1" if colh == RED else "#FDEBD3") if hot else "#F3F4F6",
               colh if hot else "#C3C9D3", 1.2 if hot else 0.6, 2)
N(cx + 58 + 18 * 17 + 8, c + 46, "最长连续重合 13 → 标记", RED, 10, weight="bold")
N(cx + 58 + 18 * 17 + 8, c + 114, "最长 3 → 漏检", ORANGE, 10, weight="bold")
N(cx, c + 148, "改写过的泄露 n-gram 几乎抓不到，模型照样记住了题意与答案", MUTED, 10)

# b. n 的取舍：同一组文本、不同 n
H(cx, c + 180, "b. 为什么没有完美的 n：三类文本的最长连续重合 vs 阈值 n（玩具）")
texts = [("原文泄露", 18, True), ("改写泄露", 3, True), ("无关但含 ‘How many … in total’", 4, False)]
nset = [3, 5, 8, 13]
for j, n_ in enumerate(nset):
    N(cx + 290 + j * 62, c + 202, f"n = {n_}", MUTED, 10, "middle", "bold")
for r_, (nm, run, leak) in enumerate(texts):
    yy = c + 212 + r_ * 26
    N(cx, yy + 14, f"{nm}（最长 {run}）", INK, 10)
    for j, n_ in enumerate(nset):
        flag = run >= n_
        good = flag == leak
        f.rect(cx + 266 + j * 62, yy, 48, 20, "#DFF3E4" if good else "#FDE2E1", GREEN if good else RED, 1, 4)
        N(cx + 290 + j * 62, yy + 14, ("标记" if flag else "放过"), GREEN if good else RED, 10, "middle", "bold")
N(cx, c + 306, "n ≤ 3 才抓得到改写，却会误报无关文本 → 换语义级（嵌入 / 改写检测）去污染", RED, 10.5, weight="bold")

# c1. 同一输入：三种黑盒分数
RX = 640
f.line(RX - 24, c + 4, RX - 24, c + 320, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "c. 同一句、同一组 token：三种黑盒打分（数值示意）")
mu = np.array([-1.0, -1.2, -0.9, -5.0, -1.1, -0.8, -4.6, -1.0, -0.9, -1.3])
sg = np.array([1.0, 1.0, 1.0, 2.4, 1.0, 1.0, 2.2, 1.0, 1.0, 1.0])
zs = {"见过": np.array([0.3, 0.2, 0.4, 1.6, 0.2, 0.3, 1.5, 0.3, 0.2, 0.3]),
      "没见过": np.array([0.2, 0.1, 0.3, -0.3, 0.1, 0.2, -0.2, 0.2, 0.1, 0.2])}
for k, (nm, z_) in enumerate(zs.items()):
    lp = mu + sg * z_
    col_ = GREEN if k == 0 else RED
    by = c + 30 + k * 104
    N(RX, by + 12, nm, col_, 11, weight="bold")
    low = np.argsort(lp)[:2]
    zz = (lp - mu) / sg
    lowz = np.argsort(zz)[:2]
    for i, v in enumerate(lp):
        hh = -v * 11
        f.rect(RX + 50 + i * 20, by + 4, 15, hh, RED if i in low else "#C3C9D3", "none", 0, 2, op=0.9)
        f.dot(RX + 50 + i * 20 + 7.5, by + 4 - mu[i] * 11, 2.2, PURPLE, PURPLE)
    sc = [("Loss = 均值 log p", lp.mean()), ("Min-K% (20%)", lp[low].mean()), ("Min-K%++ (20%)", zz[lowz].mean())]
    for j, (sn, sv) in enumerate(sc):
        N(RX + 270, by + 14 + j * 20, f"{sn} = {sv:+.2f}", [MUTED, RED, PURPLE][j], 10.5, weight="bold")
N(RX, c + 246, "柱 = −log p（越长越意外），红柱 = 最低 20%；紫点 = 该位置词表分布的期望 μ", MUTED, 10)
N(RX, c + 264, "Min-K%：罕见词也被给高概率 → 像见过；Min-K%++ 用 (log p − μ)/σ 消掉“这个位置本来就难”", MUTED, 10)
N(RX, c + 290, "扰动：改数字 / 换实体后显著掉分 → 记忆而非能力", DARK, 10.5, weight="bold")

# c2. ROC 同一坐标
ry0 = c + 340
f.line(48, ry0 - 14, 1152, ry0 - 14, "#D5DAE1", 1, dash=True)
H(60, ry0, "同一批 300 条见过 + 300 条没见过的文本（模拟），四种检测在同一 ROC 坐标")
T = 40


def sim(nt, member, shift=0.0):
    rare = rng.random((nt, T)) < 0.2
    mu_ = np.where(rare, -5.0, -1.0) + rng.normal(0, 0.8, (nt, 1)) + shift
    sg_ = np.where(rare, 2.4, 1.0)
    boost = 0.25 if member else 0.0
    z_ = rng.normal(0, 0.6, (nt, T)) + rng.normal(0, 0.2, (nt, 1)) + boost
    return mu_ + sg_ * z_, (sg_ * z_) / sg_


def scores(lp, zz):
    kq = int(T * 0.2)
    return {"loss": lp.mean(1), "mink": np.sort(lp, 1)[:, :kq].mean(1), "minkpp": np.sort(zz, 1)[:, :kq].mean(1)}


def auc_roc(sp, sn):
    thr = np.sort(np.concatenate([sp, sn]))[::-1]
    tpr = [(sp >= t).mean() for t in thr]
    fpr = [(sn >= t).mean() for t in thr]
    allv = np.concatenate([sp, sn])
    rk = allv.argsort().argsort() + 1
    auc = (rk[:len(sp)].sum() - len(sp) * (len(sp) + 1) / 2) / (len(sp) * len(sn))
    return [0] + fpr, [0] + tpr, auc


sm, sn_ = scores(*sim(300, True)), scores(*sim(300, False))
sr = scores(*sim(300, False, shift=1.2))
curves = [("loss", sm["loss"], sn_["loss"], GRAY, True, "Loss / 困惑度"), ("mink", sm["mink"], sn_["mink"], RED, False, "Min-K%"),
          ("minkpp", sm["minkpp"], sn_["minkpp"], PURPLE, False, "Min-K%++"),
          ("rew", sm["mink"], sr["mink"], ORANGE, True, "Min-K%，没见过 = 改写文本")]
fx, fy = axes(f, 100, ry0 + 30, 200, 200, (0, 1), (0, 1), [0, 0.5, 1], [0, 0.5, 1], "误报率 FPR", "检出率 TPR")
f.line(fx(0), fy(0), fx(1), fy(1), "#C3C9D3", 1, dash=True)
aucs = {}
for key, sp, sn2, col_, dash, nm in curves:
    fp_, tp_, au = auc_roc(sp, sn2)
    aucs[key] = au
    step = max(1, len(fp_) // 120)
    polyline(f, [(fx(a), fy(b)) for a, b in list(zip(fp_, tp_))[::step] + [(1, 1)]], col_, 2.2 if not dash else 1.6, dash)
LX5 = 340
for k, (key, sp, sn2, col_, dash, nm) in enumerate(curves):
    f.line(LX5, ry0 + 46 + k * 24, LX5 + 22, ry0 + 46 + k * 24, col_, 2.2 if not dash else 1.6, dash=dash)
    N(LX5 + 28, ry0 + 50 + k * 24, f"{nm}：AUC {aucs[key]:.2f}", col_, 10.5, weight="bold")
N(LX5, ry0 + 160, "模拟设定：每条 40 token，20% 是罕见词；见过 → 每个 token", MUTED, 10)
N(LX5, ry0 + 176, "比期望高 0.25σ；每条文本另有整体难易偏移（来源 / 领域）", MUTED, 10)
N(LX5, ry0 + 196, "Loss、Min-K% 都被整体偏移拖累 → Min-K%++ 消掉位置难度后明显更好", INK, 10.5, weight="bold")
N(LX5, ry0 + 214, "改写文本更规整（偏移 +1.2）→ 没见过的反而分高，AUC < 0.5：课上实测同款", ORANGE, 10.5, weight="bold")
EX = 800
H(EX, ry0 + 30, "d. 关键数", INK, 11.5)
for k, s_ in enumerate(["GPT-3 去污染用 13-gram", "minimind-3 在与 ceval 有交集的数据上微调 ≈ 97%（无参考意义）",
                        "只做格式对齐 LoRA（无交集）平均 +2.9 点", "GSM1k 换同分布新题：部分模型最多 −13 点",
                        "LLM 上的成员推断常接近随机（SAF.4.1）"]):
    for j, ln in enumerate(wrap(s_, 10.5, 340, 2)):
        N(EX, ry0 + 52 + k * 36 + j * 15, ln, INK if j == 0 else MUTED, 10.5)
y_e = ry0 + 290
H(60, y_e, "e. 之后的改进")
improve_rows(60, y_e + 12, [
    ("Llama 2 污染报告 2023", "13-gram 只在内部用 → 污染分析成技术报告常规章节，按污染程度分桶报分", "可对外核查", BLUE),
    ("语义级去污染 2023", "改写泄露 n-gram 抓不到 → 嵌入检索 + LLM 判断是否同题", "揭示大量漏检", GREEN),
    ("Min-K% → Min-K%++ 2024", "拿不到语料 → 看最难 token；再按词表分布归一", "黑盒检测提升", PURPLE),
    ("可交换性检验 2023", "分数只是启发式 → 打乱题序看 log p 是否偏好原序", "可证明性检测", DARK),
    ("课程实测 AUC<0.5 2026", "检测器被文本来源主导 → 必须同源对照（同为原文或同为改写）", "坑写进流程", ORANGE),
])
y = y0 + H6 + 20

# ================= ⑦ 题从哪来：流程 =================
y0 = y
H7 = 450
c = f.section(y0, H7, "⑦ 题从哪来：线上分层抽 → 合成补长尾 → 三道审核 → 按通过率分层 → 写死协议，每步都在防一种偏差",
              "EV.3.1 · EV.3.3 · EV.3.2 · EV.2.6")
CP = color("EV.3")
stg = ["线上日志", "分层抽样", "合成补长尾", "三道审核", "难度分层", "写死协议"]
X0, CWs = 140, 168
ROWS7 = [("做什么", 44), ("图元", 84), ("数字", 214), ("防什么", 268)]
for nm, dy in ROWS7:
    N(X0 - 12, c + dy + 12, nm, INK, 11, "end", "bold")
    f.line(60, c + dy - 6, X0 + 6 * CWs, c + dy - 6, "#EEF0F3", 0.8)
for k, nm in enumerate(stg):
    x0 = X0 + k * CWs
    pts_ = [(x0 + 2, c), (x0 + CWs - 12, c), (x0 + CWs - 2, c + 16), (x0 + CWs - 12, c + 32), (x0 + 2, c + 32), (x0 + 12, c + 16)]
    f.out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts_)}" fill="{CP}" fill-opacity="{0.12 + 0.06 * k}" stroke="{CP}"/>')
    H(x0 + 18, c + 21, nm, INK, 11.5)
    if k:
        f.line(x0, c + 36, x0, c + 330, "#D5DAE1", 1, dash=True)
what = ["2,000 条日志看意图分布", "每意图 ≥ 2 条，余量按流量", "每条规则让 LLM 出 2 题",
        "可回答 / 与规则一致 / 去重", "多次运行通过率分三层", "采样参数、harness、判分方式全写死"]
num = [["投诉 + 超范围 < 1%", "退货 / 退款 / 物流占一半"], [f"随机 60 条全无投诉 ≈ {0.99 ** 60 * 100:.0f}%", "（按 1% 估，0.99⁶⁰）"],
       ["每规则 2 题", "措辞比线上更规整"], ["三道自动审核", "再人工抽检"], ["稳过 22 · 不稳 10 · 稳挂 8", "（40 道 GSM8K，示意）"],
       ["温度 1.0 · top-p 0.95", "单格 > 2 元 / 整门 > 60 元停"]]
guard = [["随机抽漏掉高风险少数类", ""], ["汇总不加权 → 高估长尾", "S = Σ (N_{h}/N)·S_{h}"], ["线上没出现但必然会遇到", ""],
         ["合成题错题、重复进回归集", "来源偏差 → ⑥ AUC<0.5"], ["稳过题对强模型无区分度", "同题量 MDE 更小"],
         ["inspect 九成 vs lm-eval 个位数", "模型、shot、抽取、CoT 不同"]]
for k in range(6):
    x0 = X0 + k * CWs + 10
    for j, ln in enumerate(wrap(what[k], 10.5, CWs - 20, 2)):
        N(x0, c + 56 + j * 15, ln, INK, 10.5)
    for j, ln in enumerate(num[k]):
        N(x0, c + 226 + j * 16, ln, [DARK, MUTED][j], 10.5 if j == 0 else 10, weight="bold" if j == 0 else "normal")
    for j, ln in enumerate(guard[k]):
        if ln:
            N(x0, c + 280 + j * 16, ln, [RED, MUTED][j], 10, weight="bold" if j == 0 else "normal")
gy = c + 90
# 1 日志分布
x0 = X0 + 10
f.stacked(x0, gy + 20, 146, 22, [(50, "#3F86CC", "退货/物流"), (49.2, "#BBD7F3", ""), (0.8, RED, "")], show_pct=False)
f.arrow(x0 + 140, gy + 70, x0 + 145, gy + 45, RED, 1.2)
N(x0 + 136, gy + 84, "投诉 0.8%", RED, 10, "end", "bold")
# 2 随机 vs 分层
x0 = X0 + CWs + 10
N(x0, gy + 8, "随机", MUTED, 9.5)
for j in range(60):
    r_, c_ = divmod(j, 20)
    f.rect(x0 + c_ * 7, gy + 14 + r_ * 8, 5.5, 6, "#3F86CC" if j % 2 == 0 else "#BBD7F3", "none")
N(x0, gy + 60, "分层", GREEN, 9.5, weight="bold")
for j in range(60):
    r_, c_ = divmod(j, 20)
    f.rect(x0 + c_ * 7, gy + 66 + r_ * 8, 5.5, 6, RED if j >= 56 else ("#3F86CC" if j % 2 == 0 else "#BBD7F3"), "none")
# 3 合成
x0 = X0 + 2 * CWs + 10
for r_ in range(3):
    f.rect(x0, gy + 8 + r_ * 34, 58, 24, *KIND["norm"], 1, 4)
    N(x0 + 29, gy + 24 + r_ * 34, f"规则 {r_ + 1}", INK, 9.5, "middle")
    for j in range(2):
        f.arrow(x0 + 60, gy + 20 + r_ * 34, x0 + 96, gy + 12 + r_ * 34 + j * 16, CP, 1)
        f.rect(x0 + 98, gy + 6 + r_ * 34 + j * 14, 42, 12, KIND["idx"][0], CP, 0.8, 3)
        N(x0 + 119, gy + 16 + r_ * 34 + j * 14, "题", INK, 9, "middle")
# 4 三道审核 漏斗
x0 = X0 + 3 * CWs + 10
for j, (lab, w_) in enumerate([("可回答性", 146), ("与规则一致", 122), ("去重", 98), ("人工抽检", 74)]):
    f.rect(x0 + (146 - w_) / 2, gy + 4 + j * 27, w_, 22, "#F0FAF8" if j < 3 else KIND["attn"][0], CP if j < 3 else ORANGE, 1, 4)
    N(x0 + 73, gy + 19 + j * 27, lab, INK, 10, "middle", "bold")
# 5 难度分层
x0 = X0 + 4 * CWs + 10
rates = [1.0] * 22 + [0.75, 0.5, 0.5, 0.25, 0.75, 0.5, 0.25, 0.5, 0.75, 0.25] + [0.0] * 8
for j, v in enumerate(rates):
    r_, c_ = divmod(j, 10)
    col_ = GREEN if v == 1 else (RED if v == 0 else ORANGE)
    f.rect(x0 + c_ * 14.5, gy + 8 + r_ * 20, 12, 16, col_, "none", 0, 2, op=0.3 + 0.7 * (v if v else 1))
N(x0, gy + 100, "绿 稳过 · 橙 不稳 · 红 稳挂", MUTED, 9.5)
N(x0, gy + 114, "回归集核心留橙 + 红", DARK, 9.5, weight="bold")
# 6 协议
x0 = X0 + 5 * CWs + 10
for j, (k_, v_) in enumerate([("temperature", "1.0"), ("top-p", "0.95"), ("harness", "逐基准记录"), ("判分", "规则 / 判官")]):
    f.rect(x0, gy + 4 + j * 22, 70, 20, "#F3F4F6", "#C3C9D3", 0.8, 3)
    N(x0 + 35, gy + 18 + j * 22, k_, INK, 9.5, "middle")
    f.rect(x0 + 72, gy + 4 + j * 22, 74, 20, KIND["idx"][0], CP, 0.8, 3)
    N(x0 + 109, gy + 18 + j * 22, v_, INK, 9.5, "middle", "bold")
N(x0, gy + 108, "S_{b} = 题 × 次双重平均", DARK, 9.5, weight="bold")
N(60, c + 350, "M4 §6.5 统一温度 1.0、top-p 0.95；附录 B 逐基准写明 harness、判分方式、分数来源", INK, 10.5, weight="bold")
N(60, c + 370, "合成补齐线上没出现但必然会遇到的情况；分层抽样用于发现问题，汇总时按线上流量加权回去，否则扭曲整体估计", MUTED, 10.5)
y = y0 + H7 + 20

# ================= ⑦ 经典基准 vs 新基准 =================
y0 = y
H7 = 460
y = f.section(y0, H7, "⑧ 经典基准为什么被换掉：随机基线太高、被见过、被刷满——新基准各补一刀",
              "EV.1.2 · EV.1.3 · EV.1.4 · EV.1.5 · EV.1.6 · EV.3.6")
rows_y = [y + i * 64 for i in range(6)]
LBL = 230
for i, ry in enumerate(rows_y):
    if i:
        f.line(48, ry - 8, 1152, ry - 8, "#E3E6EB", 1)
# 1 MMLU → MMLU-Pro
ry = rows_y[0]
f.text(48, ry + 16, "MMLU 四选 → MMLU-Pro 十选", 11.5, "start", "bold")
f.text(48, ry + 34, "57 学科；Redux 复核出错题", 9.5, "start", color=MUTED)
for k, (n, v, c) in enumerate([(4, 25, "#BBD7F3"), (10, 10, BLUE)]):
    bx = 300 + k * 290
    for j in range(n):
        f.rect(bx + j * 22, ry + 4, 19, 19, "#FFFFFF", c if j else GREEN, 1.4 if not j else 1, 3)
    f.text(bx, ry + 42, f"随机猜中 {v}%", 10.5, "start", "bold", c if k else MUTED)
f.arrow(400, ry + 14, 580, ry + 14, INK, 1.3)
f.verdict(880, ry + 20, True, "随机基线 25% → 10%，前沿重新拉开", 11)
# 2 GSM8K → GSM1k
ry = rows_y[1]
f.text(48, ry + 16, "GSM8K → GSM1k 同分布新题", 11.5, "start", "bold")
f.text(48, ry + 34, "8.5K 小学题；开 CoT 强模型 > 90%", 9.5, "start", color=MUTED)
f.rect(300, ry + 6, 90 * 3.5, 14, "#FBD3A8", "none", 0, 2)
f.text(300 + 90 * 3.5 + 6, ry + 18, "> 90%：接近饱和", 10, "start", "bold", ORANGE)
f.rect(300, ry + 26, 77 * 3.5, 14, ORANGE, "none", 0, 2)
f.rect(300 + 77 * 3.5, ry + 26, 13 * 3.5, 14, "#FDE2E1", RED, 1, 2, dash=True)
f.text(300 + 90 * 3.5 + 6, ry + 38, "换新题最多 −13 点（示意基线 90）", 10, "start", "bold", RED)
f.verdict(880, ry + 20, False, "分数里混着记忆 / 过拟合", 11)
# 3 HumanEval → LiveCodeBench
ry = rows_y[2]
f.text(48, ry + 16, "HumanEval → LiveCodeBench", 11.5, "start", "bold")
f.text(48, ry + 34, "164 题公开多年；EvalPlus 加测试掉分", 9.5, "start", color=MUTED)
f.line(300, ry + 18, 840, ry + 18, GRAY, 1.2)
for j in range(24):
    xx = 306 + j * 22
    after = xx > 620
    f.dot(xx, ry + 18, 5, GREEN if after else "#E5E7EB", GREEN if after else GRAY, 1.2)
f.line(620, ry + 2, 620, ry + 34, RED, 1.6, dash=True)
f.text(616, ry + 44, "模型训练截止日", 10, "end", "bold", RED)
f.text(630, ry + 44, "只用截止后发布的新题", 10, "start", "bold", GREEN)
f.verdict(880, ry + 20, True, "按发布日期切分，天然防污染", 11)
# 4 NIAH → RULER / 选块召回
ry = rows_y[3]
f.text(48, ry + 16, "NIAH 单针 → RULER 13 类", 11.5, "start", "bold")
f.text(48, ry + 34, "多针 / 多值 / 变量追踪 / 聚合 / 问答", 9.5, "start", color=MUTED)
f.cells(300, ry + 2, [1] * 24, cw=8, ch=8, color=(62, 154, 92), cols=8, gap=1)
f.text(375, ry + 16, "深度 × 长度全绿：单针被刷满", 10, "start", "bold", GREEN)
blocks = [0, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0]
sel = {4, 8, 11, 2}
for j, nd in enumerate(blocks):
    st = RED if (nd and j not in sel) else (GREEN if j in sel else GRAY)
    f.rect(560 + j * 20, ry + 4, 17, 17, "#FDEBD3" if nd else "#F6F7F9", st, 1.6 if (nd or j in sel) else 0.8, 2)
    if nd:
        f.text(568.5 + j * 20, ry + 17, "针", 9, "middle", "bold", ORANGE)
f.text(560, ry + 40, "4 根针选中 3 块：召回 3/4 → 那个 key 答不出", 10, "start", "bold", RED)
f.verdict(880, ry + 20, True, "标称 128K，有效长度明显更短", 11)
f.text(880, ry + 40, "稀疏注意力看选块召回，不看 ppl", 9.5, "start", color=MUTED)
# 5 GPQA / HLE / FrontierMath
ry = rows_y[4]
f.text(48, ry + 16, "搜不到答案的前沿题", 11.5, "start", "bold")
f.text(48, ry + 34, "GPQA Diamond 198 题 · HLE ~2,500 题", 9.5, "start", color=MUTED)
for k, (lab, v, c) in enumerate([("专家", 65, GREEN), ("非专家 + 搜索", 34, ORANGE)]):
    f.text(390, ry + 14 + k * 20, lab, 10, "end", color=MUTED)
    f.rect(396, ry + 3 + k * 20, v * 2.4, 14, c, "none", 0, 2)
    f.text(400 + v * 2.4, ry + 14 + k * 20, f"{v}%", 10, "start", "bold", c)
f.text(600, ry + 14, "FrontierMath 发布时前沿模型", 10, "start", color=MUTED)
f.rect(600, ry + 22, 200, 12, "#F6F7F9", GRAY, 1, 2)
f.rect(600, ry + 22, 4, 12, RED, "none")
f.text(806, ry + 33, "< 2%", 10.5, "start", "bold", RED)
f.verdict(880, ry + 20, True, "Google-proof，延缓饱和", 11)
f.text(880, ry + 40, "HLE 入选条件 = 当时前沿模型答不对", 9.5, "start", color=MUTED)
# 6 Leaderboard v1 → v2
ry = rows_y[5]
f.text(48, ry + 16, "Open LLM Leaderboard v1 → v2", 11.5, "start", "bold")
f.text(48, ry + 34, "饱和 + 污染 → 整体换题", 9.5, "start", color=MUTED)
f.chain(300, ry + 4, ["MMLU 换成 MMLU-Pro", "+ GPQA", "+ IFEval", "+ MATH Lvl5"], DARK, gap=22, size=10.5)
f.verdict(880, ry + 20, True, "重新拉开开源模型差距", 11)
f.text(880, ry + 40, "私有留出集：防刷榜，但外部不可复核", 9.5, "start", color=MUTED)
y = y0 + H7 + 20

y = lineage_panel(f, y, "EV1", "⑨")
finish(f, y, "EV1", "账本：100 题 A 61% vs B 69%；10 道分歧 9 : 1，McNemar p = 0.021 · 配对差值区间 [+2.0, +14.0] · "
       "Wilson 0/20 上界 16.1%，Wald 与 bootstrap 塌成 [0, 0] · 100 题 MDE ≈ 19.8 点，配对 ρ = 0.8 ≈ 8.9 · "
       f"ICC 0.3 时 naive SE 低估 {true_r[3]:.2f} 倍（模拟）· p = 0.8 时 pass^5 只有 33% · "
       "M4 Pass@3 实测 70.9%，独立假设 86.1% · Finance 多花 5.7 倍 token 只换 +7.4 · "
       f"黑盒 AUC（模拟）：Loss {aucs['loss']:.2f}、Min-K% {aucs['mink']:.2f}、Min-K%++ {aucs['minkpp']:.2f}、改写对照 {aucs['rew']:.2f} · "
       "示意：选项 log p、avg@16、GSM1k 基线 90、单句柱高、40 题通过率、Beta 难度")

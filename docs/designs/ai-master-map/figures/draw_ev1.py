"""EV1 评测基础：基准分类、统计严谨性与污染检测。
贯穿例子：模型 A、B 做同一批 100 道题，A 61%、B 69%（EV.2.2 材料原例：60 道都对、30 道都错、10 道分歧 B 9 : A 1）。
数字照抄 map.json；区间、p 值、MDE、pass@k 曲线用 Python 现算；标“示意”的是为画机制编的玩具数值。"""
import math
import sys
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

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
y = system_panel(f, y, "EV1")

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

# ================= ③ 区间与配对 =================
y0 = y
H3 = 450
y = f.section(y0, H3, "③ 61% vs 69%：各算各的区间重叠分不出；逐题配对只看 10 道分歧题，差 8 个点显著",
              "EV.2.1 · EV.2.2")
a_lo, a_hi = wald(61, 100)
b_lo, b_hi = wald(69, 100)
LX, LW = 120, 440
f.text(48, y + 8, "单个分数 = 一次抽样：p ± 1.96·√(p(1−p)/n)", 11.5, "start", "bold")
fx = lambda v: LX + LW * (v - 0.4) / 0.5  # noqa: E731
f.line(LX, y + 100, LX + LW, y + 100, GRAY)
for t in [0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
    f.line(fx(t), y + 96, fx(t), y + 104, GRAY)
    f.text(fx(t), y + 117, f"{t * 100:.0f}%", 9.5, "middle", color=MUTED)
for k, (nm, p, lo, hi, c) in enumerate([("A", 0.61, a_lo, a_hi, ORANGE), ("B", 0.69, b_lo, b_hi, BLUE)]):
    ry = y + 38 + k * 26
    f.text(LX - 12, ry + 4, f"{nm} {p * 100:.0f}%", 11, "end", "bold", c)
    ci_bar(f, fx(lo), fx(hi), ry, c)
    f.dot(fx(p), ry, 4, c, c)
    f.text(fx(hi) + 8, ry + 4, f"[{lo * 100:.1f}, {hi * 100:.1f}]", 10, "start", "bold", c)
f.rect(fx(b_lo), y + 28, fx(a_hi) - fx(b_lo), 46, RED, "none", 0, 0, op=0.10)
f.text((fx(b_lo) + fx(a_hi)) / 2, y + 88, "重叠", 10, "middle", "bold", RED)
f.text(48, y + 142, "半宽 ≈ ±9–10 个点：题量翻 4 倍误差才减半；1 万题报 71.43% 第二位无意义", 10.5, "start", color=MUTED)

# 差值区间：不配对 vs 配对
se_u = math.sqrt(0.61 * 0.39 / 100 + 0.69 * 0.31 / 100)
se_p = math.sqrt(0.10 - 0.08 ** 2) / 10
dy = y + 176
f.text(48, dy, "差值 B − A = +8 个点，它的 95% 区间：", 11.5, "start", "bold")
gx = lambda v: LX + LW * (v + 0.1) / 0.35  # noqa: E731
f.line(LX, dy + 82, LX + LW, dy + 82, GRAY)
for t in [-0.1, -0.05, 0, 0.05, 0.1, 0.15, 0.2, 0.25]:
    f.line(gx(t), dy + 78, gx(t), dy + 86, GRAY)
    f.text(gx(t), dy + 99, f"{t * 100:+.0f}" if t else "0", 9.5, "middle", color=MUTED)
f.line(gx(0), dy + 14, gx(0), dy + 82, RED, 1.2, dash=True)
for k, (nm, se, c, ok) in enumerate([("不配对", se_u, RED, False), ("配对", se_p, GREEN, True)]):
    ry = dy + 28 + k * 28
    lo, hi = 0.08 - Z * se, 0.08 + Z * se
    f.text(LX - 12, ry + 4, nm, 11, "end", "bold", c)
    ci_bar(f, gx(lo), gx(hi), ry, c)
    f.dot(gx(0.08), ry, 4, c, c)
    f.text(gx(hi) + 8, ry + 4, f"[{lo * 100:+.1f}, {hi * 100:+.1f}]  {'不含 0 ✓' if ok else '跨 0 ✗'}", 10.5, "start", "bold", c)
f.text(48, dy + 122, f"差值 SE：不配对 √(σ²_{{A}} + σ²_{{B}}) = {se_u * 100:.1f} 点 → 配对 {se_p * 100:.1f} 点（逐题相关抵掉方差）", 10.5, "start", color=MUTED)

# Wilson
wy = dy + 150
w0 = wilson(0, 20)
w9 = wilson(0, 9)
f.text(48, wy, "0 次成功也有上限：", 11.5, "start", "bold")
hx = lambda v: 210 + 350 * v / 0.35  # noqa: E731
f.line(210, wy + 6, 560, wy + 6, GRAY)
for t in [0, 0.1, 0.2, 0.3]:
    f.line(hx(t), wy + 2, hx(t), wy + 10, GRAY)
    f.text(hx(t), wy + 22, f"{t * 100:.0f}%", 9, "middle", color=MUTED)
f.text(48, wy + 44, "Wald 0/20 = [0, 0] → 像“完全防住” ✗", 10.5, "start", "bold", RED)
f.text(300, wy + 44, f"Wilson：0/20 上界 {w0[1] * 100:.1f}%（深绿），0/9 上界 {w9[1] * 100:.1f}%（浅绿）", 10.5, "start", "bold", GREEN)
f.rect(hx(0), wy - 3, hx(w9[1]) - hx(0), 7, "#B7E1C2", "none", 0, 2)
f.rect(hx(0), wy - 3, hx(w0[1]) - hx(0), 7, GREEN, "none", 0, 2)
f.dot(hx(0), wy + 6, 4, RED, RED)

# 右：100 题格子
GX, GY, CS = 640, y + 20, 21
cats = [("both", 60), ("none", 30), ("b", 9), ("a", 1)]
grid = []
for c_, n in cats:
    grid += [c_] * n
order = list(range(100))
import random  # noqa: E402
random.Random(3).shuffle(order)
col_of = {"both": ("#B7E1C2", GREEN), "none": ("#E5E7EB", GRAY), "b": (BLUE, BLUE), "a": (ORANGE, ORANGE)}
f.text(GX, GY - 2, "同一批 100 题逐题看（一格 = 一题）", 11.5, "start", "bold")
for pos, idx in enumerate(order):
    r_, c_ = divmod(pos, 10)
    kind = grid[idx]
    fill, st = col_of[kind]
    hot = kind in ("a", "b")
    f.rect(GX + c_ * CS, GY + 10 + r_ * CS, CS - 3, CS - 3, fill, RED if hot else st, 1.6 if hot else 0.6, 2)
LGX = GX + 222
for k, (kind, lab) in enumerate([("both", "两个都对 60"), ("none", "两个都错 30"), ("b", "只有 B 对 9"), ("a", "只有 A 对 1")]):
    fill, st = col_of[kind]
    f.rect(LGX, GY + 16 + k * 22, 14, 14, fill, st, 1, 2)
    f.text(LGX + 20, GY + 28 + k * 22, lab, 10.5, "start", "bold" if kind in ("a", "b") else "normal", st if kind in "ab" else INK)
f.text(LGX, GY + 118, "A = 60 + 1 = 61", 10.5, "start", color=ORANGE)
f.text(LGX, GY + 136, "B = 60 + 9 = 69", 10.5, "start", color=BLUE)
f.text(LGX, GY + 160, "90 道同对同错：", 10.5, "start", "bold")
f.text(LGX, GY + 176, "对比较没有信息", 10.5, "start", color=MUTED)
f.arrow(GX + 105, GY + 226, GX + 105, GY + 252, RED, 1.4)
f.text(GX + 112, GY + 244, "McNemar：只看描红的 10 道", 10.5, "start", "bold", RED)
for j in range(10):
    c = BLUE if j < 9 else ORANGE
    f.rect(GX + j * 22, GY + 262, 19, 19, c, RED, 1.2, 2)
f.text(GX + 228, GY + 276, "9 : 1", 13, "start", "bold", INK)
p_mc = 2 * sum(comb(10, i) for i in range(2)) / 1024
f.text(GX, GY + 304, f"若两模型一样强，10 道分歧应各半；9 : 1 的精确 p = {p_mc:.3f}", 10.5, "start", "bold", GREEN)
f.text(GX, GY + 322, "Var(b̄−ā) = [Var a + Var b − 2Cov(a,b)] / n", 10.5, "start", color=INK)
f.text(GX, GY + 340, "相邻 checkpoint 逐题相关 ≈ 1 → 最该配对", 10.5, "start", color=MUTED)
y = y0 + H3 + 20

# ================= ④ 题量与聚类 =================
y0 = y
H4 = 380
y = f.section(y0, H4, "④ 题量决定分辨率：100 题只看得清约 20 个点的差；同一题多采几次不等于多几道题",
              "EV.2.3 · EV.2.4")
f.text(48, y + 8, "最小可检测差异 MDE = 2.8·√(2p(1−p)(1−ρ)/n)，p = 0.5", 11.5, "start", "bold")
ns = [10 ** (1.5 + i * 0.05) for i in range(51)]
fx, fy = axes(f, 100, y + 36, 470, 220, (30, 10000), (0, 40), [30, 100, 300, 1000, 3000, 10000], [0, 10, 20, 30, 40],
              "每个模型的题数 n（对数轴）", "MDE（百分点）", logx=True)


def mde(n, rho):
    return 100 * 2.8 * math.sqrt(2 * 0.25 * (1 - rho) / n)


for rho, c, lab in [(0, RED, "不配对 ρ = 0"), (0.8, GREEN, "配对 ρ = 0.8（假设）")]:
    polyline(f, [(fx(n), fy(min(mde(n, rho), 40))) for n in ns if mde(n, rho) <= 40.5], c)
f.text(fx(400) + 6, fy(mde(400, 0)) - 8, "不配对 ρ = 0", 10.5, "start", "bold", RED)
f.text(fx(220), fy(mde(220, 0.8)) + 22, "配对 ρ = 0.8（假设）", 10.5, "start", "bold", GREEN)
for n, rho, c in [(100, 0, RED), (100, 0.8, GREEN), (10000, 0.8, GREEN)]:
    v = mde(n, rho)
    f.dot(fx(n), fy(v), 4, c, c)
    f.text(fx(n) + (8 if n < 5000 else -8), fy(v) + (16 if (rho and n < 5000) else -8), f"{v:.1f}", 10.5, "start" if n < 5000 else "end", "bold", c)
f.line(fx(30), fy(10), fx(10000), fy(10), ORANGE, 1, dash=True)
f.text(fx(10000), fy(10) - 5, "几十题门禁：只能拦 ~10 点的大回归", 10, "end", "bold", ORANGE)
f.text(fx(10000), fy(6), "分清 1 个点：配对也要上万题 ↘", 10, "end", "bold", GREEN)

# 右：聚类
RX = 640
f.text(RX, y + 8, "多 epoch / 成簇题：先按题平均，再按题算误差", 11.5, "start", "bold")
f.text(RX, y + 34, "冒烟：4 题 × 2 次 = 8 个结果，有效样本只有 4", 10.5, "start", color=MUTED)
pts = [[1, 1], [0, 1], [1, 0], [0, 0]]
for q, rr in enumerate(pts):
    bx = RX + q * 70
    f.ellipse(bx + 28, y + 62, 30, 15, "#F6F7F9", GRAY, 1)
    for j, v in enumerate(rr):
        f.dot(bx + 18 + j * 20, y + 62, 6, GREEN if v else "#fff", GREEN if v else RED, 1.4)
    f.text(bx + 28, y + 92, f"题 {q + 1}", 9.5, "middle", color=MUTED)
f.text(RX + 290, y + 66, "同一题两次高度相关", 10, "start", color=MUTED)
# SE bars
ex = lambda v: RX + 40 + 420 * (v + 20) / 90  # noqa: E731
ey = y + 150
f.line(ex(-20), ey + 64, ex(70), ey + 64, GRAY)
for t in [-20, -10, 0, 10, 20, 30, 40, 50, 60, 70]:
    f.line(ex(t), ey + 60, ex(t), ey + 68, GRAY)
    f.text(ex(t), ey + 81, f"{t:+d}" if t else "0", 9, "middle", color=MUTED)
f.line(ex(0), ey - 6, ex(0), ey + 64, RED, 1.2, dash=True)
f.text(ex(70), ey + 98, "M4 复现卡 low → max 的 Δ（点）", 10, "end", color=MUTED)
for k, (lab, se, c, ok) in enumerate([("冒烟 4×2", 20, RED, False), ("正式 32×4", 7, GREEN, True)]):
    ry = ey + 12 + k * 30
    f.text(RX + 34, ry + 4, lab, 10.5, "end", "bold", c)
    ci_bar(f, ex(25 - 2 * se), ex(min(70, 25 + 2 * se)), ry, c)
    f.dot(ex(25), ry, 4, c, c)
    f.text(ex(25) + 6, ry - 7, f"SE ≈ {se}", 10, "start", "bold", c)
f.text(RX, ey + 124, "冒烟 Δ = +25 但 |Δ| < 2SE → 不能判方向 ✗", 10.5, "start", "bold", RED)
f.text(RX, ey + 142, "正式 32 题 × 4 次 SE ≈ 7：Δ 仍为 +25 时可判（示意）", 10.5, "start", "bold", GREEN)
f.text(RX, ey + 160, "客服 300 条 = 60 会话 × 5 轮 → 簇按会话定义", 10, "start", color=MUTED)
y = y0 + H4 + 20

# ================= ⑤ pass@k / pass^k / effort =================
y0 = y
H5 = 370
y = f.section(y0, H5, "⑤ 跑多次：pass@k 越跑越高、pass^k 越跑越低；多花 token 换分，要看每档的斜率",
              "EV.2.5 · EV.2.7")
f.text(48, y + 8, "单次成功率 p = 0.8，跑 k 次", 11.5, "start", "bold")
fx, fy = axes(f, 100, y + 36, 330, 210, (1, 8), (0, 100), range(1, 9), [0, 25, 50, 75, 100], "k", "成功率 %")
ks = range(1, 9)
polyline(f, [(fx(k), fy(100 * (1 - 0.2 ** k))) for k in ks], GREEN)
polyline(f, [(fx(k), fy(100 * 0.8 ** k)) for k in ks], RED)
for k in ks:
    f.dot(fx(k), fy(100 * (1 - 0.2 ** k)), 3, GREEN, GREEN)
    f.dot(fx(k), fy(100 * 0.8 ** k), 3, RED, RED)
f.text(fx(5), fy(100) - 8, f"pass@5 = 1 − 0.2⁵ = {100 * (1 - 0.2 ** 5):.2f}%", 10.5, "middle", "bold", GREEN)
f.text(fx(5) + 6, fy(100 * 0.8 ** 5) - 10, f"pass^5 = 0.8⁵ = {100 * 0.8 ** 5:.0f}%", 10.5, "start", "bold", RED)
f.text(100, y + 290, "pass@k：k 次里有一次过（代码题）", 10.5, "start", "bold", GREEN)
f.text(100, y + 308, "pass^k：k 次全过（客服 Agent 要的稳定）", 10.5, "start", "bold", RED)

# 中：M4 安全审计
MX = 470
f.text(MX, y + 8, "M4 安全审计：各次运行不独立", 11.5, "start", "bold")
bars = [("Pass@1", 48.2, "#BBD7F3"), ("Pass@3 独立假设", 86.1, "#E5E7EB"), ("Pass@3 实测", 70.9, BLUE)]
for k, (lab, v, c) in enumerate(bars):
    ry = y + 36 + k * 34
    f.text(MX, ry - 2, lab, 10, "start", color=MUTED)
    f.rect(MX, ry + 2, v * 2.2, 16, c, GRAY if k == 1 else "none", 1, 2, dash=k == 1)
    f.text(MX + v * 2.2 + 5, ry + 15, f"{v}%", 10.5, "start", "bold", BLUE if k != 1 else MUTED)
f.text(MX, y + 152, "1 − 0.518³ = 86.1% > 70.9%", 10.5, "start", "bold", RED)
f.text(MX, y + 170, "→ 漏洞难度不均、各次运行相关", 10, "start", color=MUTED)
f.text(MX, y + 202, "τ-bench 强模型：", 10.5, "start", "bold")
f.text(MX, y + 220, "pass^1 约六成 → pass^8 两成多", 10.5, "start", "bold", RED)
f.text(MX, y + 252, "无偏估计：每题采 n ≥ k 次", 10.5, "start", "bold")
f.text(MX, y + 270, "1 − C(n−c, k) / C(n, k)", 10.5, "start", color=INK)
f.text(MX, y + 288, "朴素 1 − (1 − c/n)^k 有偏", 10, "start", color=MUTED)

# 右：effort Pareto
PX = 790
f.text(PX, y + 8, "M4 五档 effort：low → max 的增量", 11.5, "start", "bold")
fx, fy = axes(f, PX + 30, y + 36, 320, 210, (1, 6), (0, 20), [1, 2, 3, 4, 5, 6], [0, 5, 10, 15, 20],
              "输出 token 倍数（low 档 = 1）", "Δ 分")
for nm, tx, dv, c in [("Code++", 1.5, 18.3, GREEN), ("OSWorld", 1.9, 10.6, BLUE), ("Frontier Finance", 5.7, 7.4, RED)]:
    f.line(fx(1), fy(0), fx(tx), fy(dv), c, 2)
    f.dot(fx(tx), fy(dv), 4.5, c, c)
    f.text(fx(tx) + (8 if tx < 5 else -6), fy(dv) - 8, f"{nm} +{dv}（{tx}×）", 10.5, "start" if tx < 5 else "end", "bold", c)
f.dot(fx(1), fy(0), 4.5, INK, INK)
f.text(PX, y + 290, "Code++ 每多 1 倍 token ≈ +36.6 点（推算）", 10.5, "start", "bold", GREEN)
f.text(PX, y + 308, "Finance 默认开 max：成本 5.7×，只换 +7.4", 10.5, "start", "bold", RED)
y = y0 + H5 + 20

# ================= ⑥ 题从哪来、有没有被见过 =================
y0 = y
H6 = 420
y = f.section(y0, H6, "⑥ 题从哪来、是否被见过：分层抽样保住长尾，按通过率分层，n-gram 抓原文泄露，Min-K% 黑盒猜记忆",
              "EV.3.1 · EV.3.2 · EV.3.4 · EV.3.5")
# col1：分层抽样
cx = 48
f.text(cx, y + 8, "2,000 条客服日志的意图分布", 11.5, "start", "bold")
f.stacked(cx, y + 20, 330, 26, [(50, "#3F86CC", "退货/退款/物流"), (49.2, "#BBD7F3", "其他意图"), (0.8, RED, "")], show_pct=False)
f.text(cx + 330, y + 62, "投诉 + 超出范围 < 1%", 10, "end", "bold", RED)
f.line(cx + 327, y + 47, cx + 318, y + 52, RED, 1)
f.text(cx, y + 90, "随机抽 60 条：", 10.5, "start", "bold")
for j in range(60):
    r_, c_ = divmod(j, 30)
    f.rect(cx + 90 + c_ * 8, y + 80 + r_ * 9, 6, 7, "#3F86CC" if j % 2 == 0 else "#BBD7F3", "none")
f.text(cx, y + 116, f"一条投诉都没有的概率 ≈ 0.99⁶⁰ = {0.99 ** 60 * 100:.0f}%（按 1% 估）", 10, "start", "bold", RED)
f.text(cx, y + 146, "分层抽：每个意图 ≥ 2 条，余量按流量", 10.5, "start", "bold", GREEN)
for j in range(30):
    f.rect(cx + 90 + j * 8, y + 156, 6, 7, "#3F86CC" if j < 14 else "#BBD7F3", "none")
for j in range(4):
    f.rect(cx + 90 + 30 * 8 + j * 8, y + 156, 6, 7, RED, "none")
f.text(cx, y + 186, "汇总按流量加权回去：S = Σ (N_{h}/N)·S_{h}", 10.5, "start", color=INK)
f.text(cx, y + 202, "不加权 → 高估长尾类的权重", 10, "start", color=MUTED)
# 难度分层
f.text(cx, y + 238, "40 道 GSM8K 多次运行通过率 → 三层（示意）", 11, "start", "bold")
rates = [1.0] * 22 + [0.75, 0.5, 0.5, 0.25, 0.75, 0.5, 0.25, 0.5, 0.75, 0.25] + [0.0] * 8
for j, v in enumerate(rates):
    c = GREEN if v == 1 else (RED if v == 0 else ORANGE)
    f.rect(cx + j * 8.2, y + 250, 7, 22, c, "none", 0, 1, op=0.25 + 0.75 * (v if v else 1))
f.text(cx + 22 * 8.2 / 2, y + 288, "稳过", 10, "middle", "bold", GREEN)
f.text(cx + 22 * 8.2 + 5 * 8.2, y + 288, "不稳", 10, "middle", "bold", ORANGE)
f.text(cx + 32 * 8.2 + 4 * 8.2, y + 288, "稳挂", 10, "middle", "bold", RED)
f.text(cx, y + 312, "两个强模型在稳过层几乎无区分度", 10, "start", color=MUTED)
f.text(cx, y + 330, "→ 回归集核心留“不稳 + 稳挂”，同题量 MDE 更小", 10.5, "start", "bold", DARK)

# col2：13-gram
cx = 430
f.line(cx - 14, y, cx - 14, y + 340, "#D5DAE1", 1, dash=True)
f.text(cx, y + 8, "白盒：评测题与训练语料比 13-gram", 11.5, "start", "bold")
q_tok = 18
f.text(cx, y + 36, "评测题", 10, "start", "bold")
f.vec(cx + 48, y + 24, n=q_tok, kind="gray", cell=17)
f.text(cx, y + 74, "语料原文", 10, "start", "bold")
f.vec(cx + 48, y + 62, n=q_tok, kind="gray", cell=17)
for j in range(3, 16):
    f.rect(cx + 48 + j * 17, y + 24, 17, 17, "#FDE2E1", RED, 1.3)
    f.rect(cx + 48 + j * 17, y + 62, 17, 17, "#FDE2E1", RED, 1.3)
f.text(cx + 48 + 9.5 * 17, y + 56, "连续 13 个 token 相同 → 标记污染", 10, "middle", "bold", RED)
f.text(cx, y + 112, "语料改写", 10, "start", "bold")
f.vec(cx + 48, y + 100, n=q_tok, kind="gray", cell=17)
for j in [3, 4, 7, 8, 9, 12, 13]:
    f.rect(cx + 48 + j * 17, y + 100, 17, 17, "#FDEBD3", ORANGE, 1)
f.text(cx + 48, y + 136, "最长连续重合 3 < 13 → 漏检，模型照样记住了题意", 10, "start", "bold", ORANGE)
f.text(cx, y + 170, "n 的取舍", 10.5, "start", "bold")
f.text(cx, y + 188, "n 小：'How many'、'in total' 到处命中 → 误报", 10, "start", color=MUTED)
f.text(cx, y + 204, "n 大：改写泄露抓不到 → 漏报", 10, "start", color=MUTED)
f.text(cx, y + 238, "minimind-3 在与 ceval 有交集的数据上微调", 10.5, "start", "bold")
f.rect(cx, y + 250, 97 * 3.4, 16, RED, "none", 0, 2)
f.text(cx + 97 * 3.4 + 4, y + 263, "≈97%", 10.5, "start", "bold", RED)
f.text(cx, y + 282, "无参考意义；只做格式对齐 LoRA（无交集）", 10, "start", color=MUTED)
f.text(cx, y + 298, "平均只 +2.9 个点", 10.5, "start", "bold", GREEN)

# col3：Min-K%
cx = 830
f.line(cx - 14, y, cx - 14, y + 340, "#D5DAE1", 1, dash=True)
f.text(cx, y + 8, "黑盒：最难的 k% token 平均 log p", 11.5, "start", "bold")
seen = [-0.4, -1.1, -0.3, -2.0, -0.6, -0.2, -1.6, -0.5, -0.3, -0.8]
unseen = [-0.5, -1.3, -0.4, -6.2, -0.9, -0.3, -5.1, -0.7, -0.4, -1.0]
for k, (lab, vals, c) in enumerate([("见过", seen, GREEN), ("没见过", unseen, RED)]):
    ry = y + 34 + k * 70
    f.text(cx, ry + 6, lab, 10.5, "start", "bold", c)
    low = sorted(range(10), key=lambda i: vals[i])[:2]
    f.line(cx + 46, ry + 2, cx + 294, ry + 2, GRAY, 1)
    for i, v in enumerate(vals):
        h = -v * 12
        f.rect(cx + 50 + i * 24, ry + 2, 18, h, RED if i in low else "#C3C9D3", "none", 0, 2, op=0.9 if i in low else 0.7)
    mk = sum(vals[i] for i in low) / 2
    f.text(cx + 50, ry + 20 - min(vals) * 12, f"最低 20% 平均 = {mk:.2f}", 10.5, "start", "bold", c)
f.text(cx, y + 268, "柱长 = −log p；罕见词也被给高概率 → 像见过", 10, "start", color=MUTED)
f.text(cx, y + 292, "坑：课上原文分反而更低（AUC < 0.5）", 10.5, "start", "bold", RED)
f.text(cx, y + 310, "改写文本更规整 → 来源主导分数，须同源对照", 10, "start", color=MUTED)
f.text(cx, y + 330, "扰动：改数字 / 换实体后掉分 → 记忆", 10.5, "start", "bold", DARK)
y = y0 + H6 + 20

# ================= ⑦ 经典基准 vs 新基准 =================
y0 = y
H7 = 400
y = f.section(y0, H7, "⑦ 经典基准为什么被换掉：随机基线太高、被见过、被刷满——新基准各补一刀",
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

y = lineage_panel(f, y, "EV1", "⑧")
finish(f, y, "EV1", "账本：100 题 A 61% [51.4, 70.6] vs B 69% [59.9, 78.1]；配对 10 道分歧 9 : 1，p = 0.021，差值区间 [+2.0, +14.0]（不配对 [−5.2, +21.2]）· "
       "100 题 MDE ≈ 19.8 点（配对 ρ = 0.8 假设 ≈ 8.9）· Wilson 0/20 上界 16.1% · p = 0.8：pass@5 99.97%、pass^5 33% · "
       "M4 effort：Code++ +18.3 / 1.5×、Finance +7.4 / 5.7× · "
       "示意：选项 log p、avg@16 样本、GSM1k 基线 90、Min-K% 柱高、40 题通过率分布")

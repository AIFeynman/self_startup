"""EV3 评测框架与可解释性：发布门禁和看进模型内部。
贯穿例子：客服 Agent 从 v1 改到 v2/v3——用 inspect 跑评估、按 manifest 追溯、过非劣效门禁才能合并；
再把模型拆开，看 “The Eiffel Tower is in → Paris” 这句话在内部一层层怎么算出来（ROME 因果追踪的经典例句）。
数字照抄 map.json；标“示意”的是为画机制编的玩具数值（层号、概率、置信区间）。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"


def chip(f, x, y, s, fill, st, size=10, h=20, bold=True):
    w = text_width(s, size) + 12
    f.rect(x, y, w, h, fill, st, 1.1, 4)
    f.text(x + w / 2, y + h / 2 + size * 0.36, s, size, "middle", "bold" if bold else "normal", st)
    return x + w


def vsep(f, x, y0, y1):
    f.line(x, y0, x, y1, "#D5DAE1", 1, dash=True)


def ci_bar(f, x0, x1, y, color, h=10):
    f.line(x0, y, x1, y, color, 2.2)
    f.line(x0, y - h / 2, x0, y + h / 2, color, 2)
    f.line(x1, y - h / 2, x1, y + h / 2, color, 2)


f, y = start("EV3", "贯穿例子：客服 Agent v1 → v2 / v3 过不过门禁；拆开模型看 “Eiffel Tower is in → Paris”")
y = system_panel(f, y, "EV3")

# ================= ② inspect 流水线 =================
y0 = y
H2 = 460
y = f.section(y0, H2, "② 一次评估 = 数据 → 求解 → 判分 → 聚合 → 日志；每份输入记内容哈希，换判分器只需离线重判日志",
              "EV.7.1 · EV.7.2 · EV.7.3 · EV.7.6")
# 流水线
stages = [("dataset", "规格先行的样本", KIND["gray"], ["规则问答 · 判官比参考", "订单操作 · 终态 + 核身份", "安全 · 注入 / 该拒 / 良性"]),
          ("solver", "怎么答", KIND["ffn"], ["直接答 / CoT", "ReAct + 工具 + 沙箱"]),
          ("scorer", "怎么判", KIND["idx"], ["精确匹配 / 判官", "终态比对"]),
          ("reducer", "多次怎么并", KIND["attn"], ["mean ≈ pass@1", "pass_at_2 / pass_k_2"]),
          ("log", "结构化日志", KIND["purple"], ["每条输入输出", "+ 分数 + token"])]
SX = [48, 270, 460, 650, 860]
SW = [200, 170, 170, 190, 150]
for (nm, sub, (fill, st), items), x, w in zip(stages, SX, SW):
    f.rect(x, y + 4, w, 124, fill, st, 1.4, 8)
    f.text(x + 10, y + 24, nm, 13, "start", "bold", st)
    f.text(x + w - 10, y + 24, sub, 10, "end", color=MUTED)
    for j, it in enumerate(items):
        f.rect(x + 8, y + 36 + j * 28, w - 16, 22, "#FFFFFF", st, 0.8, 4)
        f.text(x + 16, y + 51 + j * 28, it, 10, "start", color=INK)
for i in range(4):
    f.arrow(SX[i] + SW[i] + 2, y + 66, SX[i + 1] - 2, y + 66, INK, 1.5)
# 离线复判
lx = SX[4] + 75
f.curve(lx, y + 130, SX[2] + 85, y + 132, bend=-24, color=GREEN)
f.text((lx + SX[2] + 85) / 2, y + 170, "换 scorer：读旧日志离线重判，零 API 花费", 11, "middle", "bold", GREEN)
f.text(1030, y + 34, "Task(dataset,", 11, "start", "bold", INK)
f.text(1030, y + 50, "solver, scorer)", 11, "start", "bold", INK)
f.text(1030, y + 72, "一套抽象覆盖", 10, "start", color=MUTED)
f.text(1030, y + 88, "一问一答与多步", 10, "start", color=MUTED)
f.text(1030, y + 104, "Agent", 10, "start", color=MUTED)

# 下排：五层 / manifest / 实测
by = y + 206
f.line(48, by - 14, 1152, by - 14, "#D5DAE1", 1, dash=True)
f.text(48, by + 4, "评估五层 → 按层选框架", 11.5, "start", "bold")
layers = [("线上", "A/B · 日志回流", ORANGE), ("Agent", "inspect_ai", PURPLE), ("判官", "inspect / G-Eval", BLUE),
          ("应用指标", "ragas · deepeval", GREEN), ("基准", "lm-eval · HELM", GRAY)]
for k, (nm, fw, c) in enumerate(layers):
    ry = by + 16 + k * 30
    w = 120 + k * 22
    f.rect(48 + (230 - w) / 2, ry, w, 26, c, "none", 0, 4, op=0.18)
    f.text(48 + 115, ry + 17, nm, 11, "middle", "bold", c)
    f.text(290, ry + 17, fw, 10, "start", color=MUTED)
f.text(48, by + 184, "inspect_ai 覆盖下四层：UK AISI、METR 在用", 10, "start", "bold", PURPLE)

vsep(f, 420, by - 6, by + 196)
mx = 440
f.text(mx, by + 4, "manifest：分数 = 这 5 份输入的函数", 11.5, "start", "bold")
items = [("评估集", "a3f9…", "c71e…"), ("提示词", "77b0…", "77b0…"), ("判分器", "e21d…", "e21d…"),
         ("检索器", "5c4a…", "5c4a…"), ("模型", "0f88…", "0f88…")]
f.text(mx + 150, by + 26, "上次", 10, "middle", "bold", MUTED)
f.text(mx + 240, by + 26, "这次", 10, "middle", "bold", MUTED)
for k, (nm, h1, h2) in enumerate(items):
    ry = by + 34 + k * 24
    f.text(mx, ry + 14, nm, 10.5, "start", "bold")
    for j, h in enumerate([h1, h2]):
        diff = h1 != h2
        f.rect(mx + 115 + j * 90, ry, 72, 19, "#FDE2E1" if (diff and j) else "#F6F7F9", RED if (diff and j) else GRAY, 1, 3)
        f.text(mx + 151 + j * 90, ry + 14, h, 10, "middle", "bold", RED if (diff and j) else INK)
f.text(mx, by + 172, "同一个“准确率 85%”：评估集哈希变了 → 不可比 ✗", 10.5, "start", "bold", RED)
f.text(mx, by + 190, "回归集 = 12 道人工题 + 审核过的合成题，按来源分层", 10, "start", color=MUTED)

vsep(f, 800, by - 6, by + 196)
cx = 820
f.text(cx, by + 4, "实测：只换 solver 提示词（30 道 GSM8K）", 11.5, "start", "bold")
for k, (lab, tok, acc, c) in enumerate([("直接答", 1, 0.70, GRAY), ("CoT", 4, 0.83, BLUE)]):
    ry = by + 22 + k * 30
    f.text(cx + 48, ry + 13, lab, 10.5, "end", "bold", c)
    f.rect(cx + 54, ry, tok * 30, 16, c, "none", 0, 2, op=0.8)
    f.text(cx + 60 + tok * 30, ry + 13, f"{tok}× 输出 token" if k else "1×", 10, "start", "bold", c)
f.text(cx, by + 96, "CoT 多花数倍 token（倍数示意）", 9.5, "start", color=MUTED)
f.text(cx, by + 120, "30 题区间常见 ±10 个点：", 10.5, "start", "bold")
ax = lambda v: cx + 20 + 280 * (v - 0.5) / 0.5  # noqa: E731
for k, (p, c) in enumerate([(0.70, GRAY), (0.83, BLUE)]):
    ci_bar(f, ax(p - 0.1), ax(min(1, p + 0.1)), by + 140 + k * 16, c)
    f.dot(ax(p), by + 140 + k * 16, 3.5, c, c)
f.text(cx, by + 186, "epochs = 4：pass_at_2 ≥ mean ≥ pass_k_2", 10, "start", "bold", DARK)
y = y0 + H2 + 20

# ================= ③ 门禁 =================
y0 = y
H3 = 430
y = f.section(y0, H3, "③ 回归门禁：质量用非劣效（区间下界 > −δ），成本、延迟、忠实度、安全各一道闸，一项不过就拦",
              "EV.7.4 · EV.7.5")
f.text(48, y + 8, "三版提示词对 v1 基线的配对差值 95% 区间（示意数值）", 11.5, "start", "bold")
gx = lambda v: 200 + 420 * (v + 0.15) / 0.30  # noqa: E731
f.line(gx(-0.15), y + 140, gx(0.15), y + 140, GRAY)
for t in [-0.15, -0.1, -0.05, 0, 0.05, 0.1, 0.15]:
    f.line(gx(t), y + 136, gx(t), y + 144, GRAY)
    f.text(gx(t), y + 158, f"{t * 100:+.0f}" if t else "0", 9.5, "middle", color=MUTED)
f.text(gx(0.15), y + 174, "准确率差值（百分点）", 10, "end", color=MUTED)
DELTA = -0.05
f.rect(gx(-0.15), y + 24, gx(DELTA) - gx(-0.15), 110, RED, "none", 0, 0, op=0.08)
f.line(gx(DELTA), y + 24, gx(DELTA), y + 140, RED, 1.4, dash=True)
f.text(gx(DELTA) - 4, y + 34, "−δ 容忍边界", 10, "end", "bold", RED)
f.line(gx(0), y + 24, gx(0), y + 140, GRAY, 1, dash=True)
vers = [("v2-short（30 字内）", -0.02, 0.035, GREEN), ("v3-friendly（可补常识）", 0.05, 0.035, BLUE)]
for k, (nm, d, h, c) in enumerate(vers):
    ry = y + 62 + k * 40
    f.text(gx(-0.15) - 8, ry + 4, nm, 10.5, "end", "bold", c)
    ci_bar(f, gx(d - h), gx(d + h), ry, c)
    f.dot(gx(d), ry, 4, c, c)
f.text(gx(-0.02 + 0.035) + 8, y + 66, "下界 > −δ ✓", 10, "start", "bold", GREEN)
f.text(gx(0.05 + 0.035) + 8, y + 106, "质量最高", 10, "start", "bold", BLUE)
f.text(48, y + 200, "通过 ⇔ CI_{low}(新版 − v1) > −δ；δ 必须 ≥ 样本量对应的 MDE", 10.5, "start", color=INK)

# 闸门矩阵
GX0 = 680
gates = ["质量", "成本", "延迟", "忠实度", "安全"]
f.text(GX0, y + 8, "多维门禁：每一列一道闸", 11.5, "start", "bold")
for j, g in enumerate(gates):
    f.text(GX0 + 120 + j * 64, y + 36, g, 10.5, "middle", "bold")
res = [("v2-short", ["✓", "✓", "✓", "✓", "✓"], "合并"), ("v3-friendly", ["✓", "✗", "✓", "?", "✓"], "拦下")]
for k, (nm, marks, out) in enumerate(res):
    ry = y + 50 + k * 40
    f.text(GX0 + 70, ry + 20, nm, 10.5, "end", "bold")
    for j, m in enumerate(marks):
        col = GREEN if m == "✓" else (RED if m == "✗" else ORANGE)
        f.rect(GX0 + 96 + j * 64, ry, 48, 30, "#FFFFFF", col, 1.4, 5)
        f.text(GX0 + 120 + j * 64, ry + 21, m, 15, "middle", "bold", col)
    f.text(GX0 + 420, ry + 20, out, 11, "start", "bold", GREEN if k == 0 else RED)
f.text(GX0 + 184, y + 152, "↑ 成本翻倍", 10, "middle", "bold", RED)
f.text(GX0 + 312, y + 152, "↑ 门禁没测", 10, "middle", "bold", ORANGE)
f.text(GX0, y + 178, "第 6 课早测出 v3 的 faithfulness 很低", 10.5, "start", "bold", RED)
f.text(GX0, y + 196, "→ 所有不可接受的退化都要写进检查项", 10, "start", color=MUTED)

# 下排：CI 触发 + CUPED
by = y + 230
f.line(48, by - 10, 1152, by - 10, "#D5DAE1", 1, dash=True)
f.text(48, by + 8, "什么时候跑", 11.5, "start", "bold")
f.chain(48, by + 20, ["改提示词 / 检索 / Agent / 评估集", "CI 跑 inspect", "gate(基线日志, PR 日志)", "非零退出 = 拦"], DARK, gap=22, size=10)
f.text(48, by + 66, "日志作为构建产物保存；安全红队结果也是一道闸", 10, "start", color=MUTED)
f.text(48, by + 96, "离线过闸后，线上 A/B 才是最终裁判：样本量按同一 MDE 公式，n 换成每组流量", 10.5, "start", "bold", DARK)
cx = 820
f.text(cx, by + 8, "CUPED：减去实验前行为能解释的部分", 11, "start", "bold")
import random  # noqa: E402
rng = random.Random(1)
for i in range(26):
    xv = rng.gauss(0, 1)
    yv = 0.85 * xv + rng.gauss(0, 0.35)
    f.dot(cx + 70 + xv * 26, by + 70 - yv * 18, 2.2, BLUE, BLUE, 0.5)
    f.dot(cx + 230, by + 70 - (yv - 0.85 * xv) * 18, 2.2, GREEN, GREEN, 0.5)
f.text(cx + 70, by + 128, "Y 随实验前 X 大幅波动", 9.5, "middle", color=BLUE)
f.text(cx + 230, by + 128, "Y − θ(X − X̄)：方差小", 9.5, "middle", color=GREEN)
f.arrow(cx + 150, by + 70, cx + 210, by + 70, INK, 1.3)
y = y0 + H3 + 20

# ================= ④ 读出：探针与 logit lens =================
y0 = y
H4 = 390
y = f.section(y0, H4, "④ 读残差流：线性探针问“这层里有没有这个信息”，logit lens 问“这层已经想说哪个词”",
              "EV.8.1 · EV.8.2")
toks = ["The", "Eiffel", "Tower", "is", "in"]
L = 8
f.text(48, y + 8, "残差流：每个 token × 每层一个 h^{(ℓ)}（层数示意）", 11.5, "start", "bold")
RX0, RY0, CWW, CH = 80, y + 50, 44, 26
for j, t in enumerate(toks):
    f.text(RX0 + j * CWW + 20, RY0 + L * CH + 18, t, 10.5, "middle", "bold")
for l_ in range(L):
    f.text(RX0 - 8, RY0 + (L - 1 - l_) * CH + 17, f"ℓ{l_}", 9.5, "end", color=MUTED)
    for j in range(len(toks)):
        hot = j == 4
        f.rect(RX0 + j * CWW, RY0 + (L - 1 - l_) * CH, 40, 22, "#FBDDE6" if hot else "#F6F7F9", "#CC5B83" if hot else GRAY, 1.3 if hot else 0.6, 3)
# 探针
px = RX0 + 5 * CWW + 24
f.text(px, y + 30, "线性探针：在冻结的 h 上训 σ(wᵀh + b)", 10.5, "start", "bold", BLUE)
probe = [0.52, 0.55, 0.63, 0.74, 0.86, 0.91, 0.92, 0.9]
ctrl = [0.50, 0.52, 0.55, 0.57, 0.58, 0.58, 0.59, 0.58]
for l_ in range(L):
    ry = RY0 + (L - 1 - l_) * CH
    f.rect(px, ry + 3, probe[l_] * 150, 8, BLUE, "none", 0, 2)
    f.rect(px, ry + 12, ctrl[l_] * 150, 8, "#C3C9D3", "none", 0, 2)
    f.text(px + probe[l_] * 150 + 4, ry + 11, f"{probe[l_]:.2f}", 9, "start", "bold", BLUE)
f.text(px, RY0 + L * CH + 18, "蓝 = 真任务准确率；灰 = 随机标签控制任务（示意）", 9.5, "start", color=MUTED)
f.text(px, RY0 + L * CH + 36, "差值 = 选择性；可解码 ≠ 模型真在用它", 10, "start", "bold", RED)
# logit lens
lx0 = 760
vsep(f, lx0 - 16, y, y + 320)
f.text(lx0, y + 30, "logit lens：W_{U}·LN(h^{(ℓ)}) 直接投到词表", 10.5, "start", "bold", ORANGE)
top = [("the", 0.03), ("located", 0.05), ("Paris", 0.08), ("France", 0.15), ("Paris", 0.31), ("Paris", 0.55), ("Paris", 0.71), ("Paris", 0.80)]
for l_ in range(L):
    ry = RY0 + (L - 1 - l_) * CH
    w, p = top[l_]
    f.rect(lx0, ry, 82, 22, "rgba(224,137,58,%.2f)" % (0.12 + 0.8 * p), ORANGE, 0.8, 3)
    f.text(lx0 + 41, ry + 15, w, 10, "middle", "bold", INK, halo=False)
    f.text(lx0 + 90, ry + 15, f"{p:.2f}", 9.5, "start", color=MUTED)
f.text(lx0 + 128, RY0 + 5 * CH + 15, "← 中层已成形", 10, "start", "bold", ORANGE)
f.text(lx0 + 128, RY0 + 7 * CH + 15, "← 早层常失真", 10, "start", "bold", RED)
f.text(lx0, RY0 + L * CH + 18, "“in” 位置每层的 top-1 词与概率（示意）", 9.5, "start", color=MUTED)
f.text(lx0, RY0 + L * CH + 36, "tuned lens：每层先学仿射 A_{ℓ}h + b_{ℓ} 再投", 10, "start", "bold", GREEN)
f.text(48, y + 318, "例：Llama-2 隐状态能线性回归出城市经纬度；多语模型中间层常对应英语词", 10.5, "start", "bold", DARK)
y = y0 + H4 + 20

# ================= ⑤ 因果：修补 + 归纳头 + 电路 =================
y0 = y
H5 = 440
y = f.section(y0, H5, "⑤ 看相关不够要做因果：把干净运行的激活补回损坏运行，输出恢复多少 = 这个组件有多关键",
              "EV.8.3 · EV.8.4 · EV.8.6")
f.text(48, y + 8, "激活修补（ROME 因果追踪）", 11.5, "start", "bold")
runs = [("干净", ["The", "Eiffel", "Tower", "is", "in"], "Paris 0.80", GREEN, set()),
        ("损坏", ["The", "≋≋≋", "≋≋≋", "is", "in"], "Paris 0.04", RED, {1, 2})]
for k, (nm, ts, out, c, noisy) in enumerate(runs):
    ry = y + 24 + k * 34
    f.text(84, ry + 15, nm, 10.5, "end", "bold", c)
    for j, t in enumerate(ts):
        f.rect(92 + j * 54, ry, 50, 22, "#FDE2E1" if j in noisy else "#F6F7F9", RED if j in noisy else GRAY, 1, 3)
        f.text(117 + j * 54, ry + 15, t, 10, "middle", "bold", RED if j in noisy else INK)
    f.arrow(366, ry + 11, 392, ry + 11, INK, 1.2)
    f.text(398, ry + 15, out, 10.5, "start", "bold", c)
f.text(48, y + 104, "逐个 (层, 位置) 把干净 h 补回损坏运行，记 Paris 概率恢复了多少（示意）", 10, "start", color=MUTED)
# 热力格
HX, HY = 140, y + 118
pos = ["The", "Eiffel", "Tower*", "is", "in"]
NL = 10
vals = []
for l_ in range(NL):
    for j in range(5):
        if j == 2:
            v = math.exp(-((l_ - 4) ** 2) / 4)
        elif j == 4:
            v = 0.15 + 0.08 * l_
        else:
            v = 0.03
        vals.append(v)
f.cells(HX, HY, vals, cw=26, ch=16, cols=5, gap=2, hot={4 * 5 + 2, 5 * 5 + 2})
for j, p_ in enumerate(pos):
    f.text(HX + j * 28 + 13, HY + NL * 18 + 12, p_, 9, "middle", "bold" if j == 2 else "normal", RED if j == 2 else MUTED)
for l_ in [0, 4, 9]:
    f.text(HX - 6, HY + l_ * 18 + 12, f"ℓ{l_}", 9, "end", color=MUTED)
f.text(HX + 150, HY + 80, "中层 MLP × 主语末 token", 10.5, "start", "bold", RED)
f.text(HX + 150, HY + 98, "补回它 → Paris 回来了", 10.5, "start", "bold", RED)
f.text(HX + 150, HY + 120, "→ 事实存在这里（可据此编辑）", 10, "start", color=MUTED)
f.text(48, y + 340, "IE(c) = m(损坏 | c ← 干净) − m(损坏)", 10.5, "start", color=INK)
f.text(48, y + 358, "噪声 vs 对称替换会改结论 → 报告基线", 10, "start", color=MUTED)

# 归纳头
cx = 520
vsep(f, cx - 16, y, y + 350)
f.text(cx, y + 8, "注意力头的功能：归纳头 [A][B] … [A] → [B]", 11.5, "start", "bold")
seq = ["Harry", "Potter", "was", "a", "wizard", ".", "Harry", "?"]
for j, t in enumerate(seq):
    c = BLUE if t == "Harry" else (GREEN if t == "Potter" else GRAY)
    f.rect(cx + j * 50, y + 60, 46, 24, "#FFFFFF", c, 1.4 if c != GRAY else 0.8, 4)
    f.text(cx + j * 50 + 23, y + 76, t, 10, "middle", "bold", c)
f.curve(cx + 6 * 50 + 23, y + 58, cx + 1 * 50 + 23, y + 58, bend=34, color=ORANGE, label="① 注意上次 Harry 的下一个 token")
f.curve(cx + 1 * 50 + 23, y + 86, cx + 7 * 50 + 23, y + 86, bend=26, color=GREEN)
f.text(cx + 4 * 50 + 23, y + 128, "② 把 Potter 复制到 ? 处", 10.5, "middle", "bold", GREEN)
f.text(cx, y + 154, "前一 token 头 + 归纳头组合；形成时 ICL 能力同步相变", 10, "start", color=MUTED)
f.text(cx, y + 176, "坑：注意力权重 ≠ 解释", 10.5, "start", "bold", RED)
f.text(cx, y + 194, "权重可换掉而输出不变 → 要因果验证", 10, "start", color=MUTED)
f.text(cx, y + 212, "attention sink：首 token 吸走大量注意力", 10, "start", color=MUTED)
# 电路
f.text(cx, y + 246, "电路：实现一个行为的最小子图（IOI，GPT-2 small）", 11, "start", "bold")
groups = [("重复名检测", 4, PURPLE), ("S 抑制头", 6, ORANGE), ("名称移动头", 8, GREEN), ("其他", 8, GRAY)]
xx = cx
for nm, n, c in groups:
    for j in range(n):
        f.dot(xx + j * 10 + 4, y + 266, 4, c, c)
    f.text(xx + n * 5, y + 288, nm, 9.5, "middle", "bold", c)
    xx += n * 10 + 26
f.text(cx, y + 312, "约 26 个头分几类；分组人数为示意", 10, "start", color=MUTED)
f.text(cx, y + 330, "ACDC 按修补效应自动剪边；2025 归因图追多跳推理、押韵规划", 10, "start", color=MUTED)
y = y0 + H5 + 20

# ================= ⑥ SAE + steering =================
y0 = y
H6 = 400
y = f.section(y0, H6, "⑥ 一个神经元管好几个概念（叠加）：SAE 把激活拆成稀疏的单义特征；找到方向后加减它就能改行为",
              "EV.8.5 · EV.8.7")
f.text(48, y + 8, "叠加：2 维里塞 3 个稀疏特征（示意）", 11.5, "start", "bold")
f.plane(130, y + 100, 60, [(math.pi / 2, 0.95, BLUE, "城市"), (math.pi / 2 + 2.09, 0.95, ORANGE, "代码"), (math.pi / 2 + 4.19, 0.95, GREEN, "桥")])
f.text(48, y + 186, "特征数 > 维度，靠近正交方向压缩存", 10, "start", color=MUTED)
f.text(48, y + 204, "→ 单个神经元多义", 10, "start", "bold", RED)

cx = 300
f.text(cx, y + 8, "SAE：重建激活 + 让特征稀疏", 11.5, "start", "bold")
my = y + 124
f.vec(cx, my - 44, n=8, kind="emb", cell=11, vertical=True, name="x")
f.trap(cx + 24, my, 80, 88, 160, "idx", "W_{e}")
fe = [0, 0, 0.9, 0, 0, 0, 0, 0.4, 0, 0, 0, 0, 0, 0.7, 0, 0, 0, 0]
for i, v in enumerate(fe):
    f.rect(cx + 112, my - 80 + i * 8.9, 12, 8, "#3E9A5C" if v else "#FFFFFF", "#3E9A5C", 0.7)
f.text(cx + 118, my - 86, "f(x)", 11, "middle", "bold")
f.text(cx + 118, my + 96, "3 / 18 亮", 9.5, "middle", "bold", GREEN)
f.trap(cx + 132, my, 80, 160, 88, "idx", "W_{d}")
f.vec(cx + 220, my - 44, n=8, kind="emb", cell=11, vertical=True, name="x'")
f.text(cx + 250, my - 20, "L = ‖x − x'‖²", 10.5, "start", "bold")
f.text(cx + 250, my - 2, "  + λ‖f‖₁", 10.5, "start", "bold", GREEN)
f.text(cx + 250, my + 22, "过完备：特征数 ≫ d", 10, "start", color=MUTED)
f.text(cx + 250, my + 40, "TopK SAE：直接留 k 个", 10, "start", color=MUTED)
f.text(cx, y + 252, "Claude 3 Sonnet 上最多约 3,400 万特征（如“金门大桥”）", 10.5, "start", "bold", DARK)
f.text(cx, y + 272, "评估：重建 MSE · CE loss recovered · L0 · 死特征比例 · 自动可解释性", 10, "start", color=MUTED)

cx = 760
vsep(f, cx - 16, y, y + 320)
f.text(cx, y + 8, "steering：v = 均值(h₊) − 均值(h₋)，推理时 h ← h + αv", 11.5, "start", "bold")
hp = (0.9 * math.cos(0.35), 0.9 * math.sin(0.35))
hm = (0.8 * math.cos(1.4), 0.8 * math.sin(1.4))
dv = (hp[0] - hm[0], hp[1] - hm[1])
f.plane(cx + 70, y + 100, 56, [(0.35, 0.9, RED, "h₊"), (1.4, 0.8, GRAY, "h₋"), (math.atan2(dv[1], dv[0]), math.hypot(*dv), PURPLE, "v")])
f.text(cx + 150, y + 64, "h₊ = 会拒答的输入；拒答 = 单一方向", 10.5, "start", "bold", RED)
f.text(cx + 150, y + 84, "消去它 → 不再拒答", 10, "start", color=INK)
f.text(cx + 150, y + 102, "加上它 → 诱导拒答", 10, "start", color=INK)
f.text(cx + 150, y + 120, "（对齐的脆弱性，见 SAF）", 9.5, "start", color=MUTED)
f.text(cx, y + 190, "α 越大：目标行为越强，流畅度越差（示意）", 10.5, "start", "bold")
ax0, ay0 = cx + 20, y + 280
f.line(ax0, ay0, ax0 + 300, ay0, GRAY)
f.line(ax0, ay0, ax0, ay0 - 70, GRAY)
polyline_pts = [(ax0 + t * 30, ay0 - 70 * (1 - math.exp(-t / 2.5))) for t in range(11)]
f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in polyline_pts), GREEN, 2)
pts2 = [(ax0 + t * 30, ay0 - 66 / (1 + math.exp((t - 6) / 1.2))) for t in range(11)]
f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts2), RED, 2)
f.text(ax0 + 300, ay0 - 60, "目标行为", 10, "end", "bold", GREEN)
f.text(ax0 + 300, ay0 - 8, "流畅度", 10, "end", "bold", RED)
f.text(ax0 + 300, ay0 + 16, "α", 11, "end", "bold", MUTED)
f.text(cx, y + 316, "ITI：只在少数头上沿真值方向偏移 → TruthfulQA 显著提升", 10, "start", color=MUTED)
y = y0 + H6 + 20

# ================= ⑦ 对比 =================
y0 = y
H7 = 300
y = f.section(y0, H7, "⑦ 老办法 → 新办法：每一步都在补“看到的不一定是模型真在用的”",
              "EV.8.2 · EV.8.3 · EV.8.4 · EV.8.5 · EV.7.4")
rows = [("logit lens", "tuned lens", "每层学仿射校正，早层预测更可靠，可做异常检测", True),
        ("看注意力权重", "激活修补（因果）", "权重可换而输出不变；修补直接量输出恢复多少", True),
        ("逐组件激活修补", "attribution patching", "修补成本随组件数线性涨 → 一次反传近似全部组件", True),
        ("看单个神经元", "SAE 特征", "神经元多义 → 拆出单义特征，可用于操控", True),
        ("只看准确率的门禁", "多维门禁", "v3 准确率最高，但成本翻倍、忠实度很低", True)]
for k, (old, new, eff, ok) in enumerate(rows):
    ry = y + 4 + k * 42
    chip(f, 48, ry, old, "#F6F7F9", GRAY, 10.5, 26)
    f.arrow(200, ry + 13, 236, ry + 13, INK, 1.3)
    chip(f, 240, ry, new, "#DFF3E4", GREEN, 10.5, 26)
    f.verdict(450, ry + 18, ok, eff, 11)
y = y0 + H7 + 20

y = lineage_panel(f, y, "EV3", "⑧")
finish(f, y, "EV3", "账本：30 道 GSM8K 区间常见 ±10 点 · epochs = 4 时 pass_at_2 ≥ mean ≥ pass_k_2 · v3 准确率最高但成本翻倍、faithfulness 很低被拦 · "
       "回归集 = 12 道人工题 + 合成题 · ROME：中层 MLP × 主语末 token · IOI 约 26 个头 · SAE 最多约 3,400 万特征 · "
       "示意：门禁区间与 δ、探针准确率、logit lens 概率、修补热力格、CUPED 散点、steering 曲线、CoT token 倍数")

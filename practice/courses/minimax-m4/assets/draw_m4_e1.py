"""E1 · 评测、案例与局限（第 25 课）：评测协议与 5 档力度、四个真实案例、F2、§7 局限、与经典评测对比。
数字来自课文 25、lib/evalkit.py 的 PAPER_FIG28（原文图 28 数据标签）与 spec/points.json（EVAL-01、CASE-01…04、LIM-01）；标“示意”的为本图构造。"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, INK, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

W = 1200
f = Fig(W, 3000, "M4 怎么评、在哪些真实任务上展示、自己承认哪些不足",
        "贯穿例子：Code++（50 题 × 每题 8 次）从 low 到 max 五档力度；四个交付型案例都先写检查器、再打分")
GRAYC = "#8A94A6"
FIG28 = {"Code++": ([32.0, 40.0, 47.0, 49.0, 50.3], 1.5, BLUE), "OSWorld v2.1": ([69.4, 74.6, 75.0, 78.4, 80.0], 1.9, PURPLE),
         "Frontier Finance": ([56.7, 59.9, 61.5, 62.6, 64.1], 5.7, ORANGE)}
TIERS = ["low", "medium", "high", "xhigh", "max"]


def polyline(pts, color, sw=2.0, dash=False):
    d = ' stroke-dasharray="6 4"' if dash else ""
    f.out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{color}" stroke-width="{sw}"{d}/>')


def comb(n, k):
    return math.comb(n, k)


# ================= ① 评测怎么做 =================
Y1 = 96
y = f.section(Y1, 530, "① 怎么评：协议写死，再把 5 档推理力度的分数和输出 token 画在一起", "EVAL-01")
f.chain(60, y + 4, ["任务集", "harness（附录 B 逐项记录）", "T = 1.0 · top-p 0.95", "5 档力度", "每题跑 n 次", "平均通过率 + 输出 token"], BLUE, gap=24, size=11.5)
f.text(60, y + 56, "附录 B 例：Code++ 用 Claude Code、50 题 × 8 次；Frontier Finance 由 M3.1-Flash 判 3 次多数票；OSWorld 用 Full Set（对手的 Offline Set 不可直接比）", 10.5, "start", color=MUTED)
# 分数折线
PX0, PY0, PW, PH = 110, y + 100, 520, 300


def px(i):
    return PX0 + 30 + i * (PW - 60) / 4


def py(v):
    return PY0 + PH - PH * (v - 28) / (84 - 28)


f.text(PX0 - 50, y + 90, "分数随力度单调升（原文图 28 数据标签）", 12.5, "start", "bold")
f.line(PX0, PY0 + PH, PX0 + PW, PY0 + PH, GRAYC)
f.line(PX0, PY0 + 10, PX0, PY0 + PH, GRAYC)
for v in (30, 40, 50, 60, 70, 80):
    f.line(PX0, py(v), PX0 + PW, py(v), "#EEF0F3", 0.8)
    f.text(PX0 - 6, py(v) + 4, str(v), 9.5, "end", color=MUTED)
for i, t in enumerate(TIERS):
    f.text(px(i), PY0 + PH + 18, t, 11, "middle", "bold")
for nm, (sc, tx, col) in FIG28.items():
    pts = [(px(i), py(v)) for i, v in enumerate(sc)]
    polyline(pts, col, 2.4)
    for i, (a, b) in enumerate(pts):
        f.dot(a, b, 4, col, col)
        f.text(a, b - 9, f"{sc[i]:g}", 9.5, "middle", "bold", col)
    f.text(px(4) + 14, py(sc[4]) + 4, nm, 11, "start", "bold", col)
f.text(px(2) + 30, py(48) + 30, "Code++ high → xhigh 只 +2.0：落在噪声里", 10.5, "start", "bold", RED)
f.text(PX0 + PW / 2, PY0 + PH + 40, "原文只给 low 与 max 的 token 倍数，中间档 token 不画", 10, "middle", color=MUTED)
# token 账
TX = 720
f.text(TX, y + 90, "low → max：多花的 token 换来多少分", 12.5, "start", "bold")
for k, (nm, (sc, tx, col)) in enumerate(FIG28.items()):
    yy = y + 116 + k * 76
    gain = sc[4] - sc[0]
    f.text(TX, yy + 14, nm, 12, "start", "bold", col)
    f.rect(TX, yy + 22, 40, 16, col, "none", 0, 2, op=0.35)
    f.rect(TX, yy + 42, 40 * tx, 16, col, "none", 0, 2, op=0.85)
    f.text(TX + 44, yy + 35, "low 1×", 9.5, "start", color=MUTED)
    f.text(TX + 40 * tx + 6, yy + 55, f"max {tx:g}×", 10.5, "start", "bold", col)
    f.text(TX + 310, yy + 36, f"+{gain:.1f} 分", 13, "start", "bold", col)
    f.text(TX + 310, yy + 56, f"≈ +{gain / (tx - 1):.1f} 分 / 每多 1 倍", 10.5, "start", "bold", DARK)
f.text(TX, y + 352, "误差（Code++ 某档通过率 50%）：", 11.5, "start", "bold")
f.text(TX, y + 372, "400 次相互独立：标准误 √(0.25/400) = 2.5 分", 10.5, "start", color=MUTED)
f.text(TX, y + 390, "同题 8 次高度相关、有效样本只剩 50：≈ 7 分", 10.5, "start", "bold", RED)
f.text(TX, y + 416, "→ 结论是 5 点整体单调，不是相邻两档显著", 11, "start", "bold", GREEN)
f.text(TX, y + 450, "只给标签不给预算（课文对照组）：曲线是平的", 10.5, "start", color=MUTED)

# ================= ② 四个案例 =================
Y2 = Y1 + 550
y = f.section(Y2, 760, "② 四个交付型案例：先定义“怎么检查”，分数才有意义", "CASE-01 · CASE-02 · CASE-03 · CASE-04")
CW_, CH_ = 535, 330
boxes = [(60, y), (605, y), (60, y + CH_ + 20), (605, y + CH_ + 20)]
for bx, by in boxes:
    f.rect(bx, by, CW_, CH_, "#FFFFFF", "#C3C9D3", 1.2, 10)
# --- CASE-01
bx, by = boxes[0]
f.text(bx + 14, by + 24, "设计类：以真实参照为锚（滑雪模拟器 · Vallée Blanche）", 12.5, "start", "bold", BLUE)
f.text(bx + 14, by + 44, "游戏 10 m 网格导出高程 vs IGN 4 m 测绘网格，沿路线 2,002 点逐点比", 10.5, "start", color=MUTED)
gx0, gy0, gw, gh = bx + 40, by + 58, 460, 90
ref, game = [], []
for i in range(101):
    t = i / 100
    z = 3800 - 1400 * t + 60 * math.sin(t * 14) + 25 * math.sin(t * 41)
    zg = 3800 - 1400 * t + 60 * math.sin(t * 14) + 25 * math.sin(round(t * 41 / 1.2) * 1.2) * (0.6 if 0.62 < t < 0.68 else 1)
    ref.append((gx0 + gw * t, gy0 + gh - gh * (z - 2300) / 1600))
    game.append((gx0 + gw * t, gy0 + gh - gh * (zg - 2300) / 1600))
polyline(ref, GRAYC, 3)
polyline(game, BLUE, 1.4, dash=True)
f.text(gx0 + gw, gy0 + 12, "灰 = 4 m 参照 · 蓝虚 = 游戏导出", 10, "end", color=MUTED)
f.text(gx0 + 4, gy0 + gh + 14, "沿线距离 →（剖面示意）", 9.5, "start", color=MUTED)
hb = by + 250
f.text(bx + 14, hb - 50, "2,002 点的 |Δz|", 10.5, "start", "bold")
f.text(bx + 14, hb - 34, "从小到大排（示意）", 9.5, "start", color=MUTED)
import random
rng = random.Random(3)
errs = sorted([abs(rng.gauss(0, 0.45)) for _ in range(59)])
SC = 30
for k, e in enumerate(errs):
    f.rect(bx + 120 + k * 5.4, hb - min(e, 2) * SC, 3.8, max(min(e, 2) * SC, 0.6), BLUE, "none", 0, 1, op=0.7)
f.rect(bx + 120 + 59 * 5.4, hb - 64, 3.8, 64, RED, "none", 0, 1)
f.line(bx + 120 + 59 * 5.4 - 3, hb - 44, bx + 120 + 59 * 5.4 + 7, hb - 50, "#FFFFFF", 2.4)
f.line(bx + 118, hb - 0.30 * SC, bx + 120 + 60 * 5.4, hb - 0.30 * SC, GREEN, 1.4, dash=True)
f.line(bx + 118, hb, bx + 120 + 60 * 5.4, hb, GRAYC, 1)
f.text(bx + 120 + 60 * 5.4 + 8, hb - 52, "最大 14.1 m", 11, "start", "bold", RED)
f.text(bx + 120 + 60 * 5.4 + 8, hb - 36, "陡坎处，粗网格", 9.5, "start", color=MUTED)
f.text(bx + 120 + 60 * 5.4 + 8, hb - 22, "分辨不了（截断画）", 9.5, "start", color=MUTED)
f.text(bx + 120 + 60 * 5.4 + 8, hb - 2, "中位 0.30 m", 11, "start", "bold", GREEN)
f.text(bx + 14, hb + 22, "中位反映整体保真、最大值暴露分辨率极限；阈值 1 m 为课文设定", 10.5, "start", color=MUTED)
f.text(bx + 14, hb + 48, "复合任务：同一次仿真既驱动 Blender 动画又给位移曲线，慢放时两者必须对同一时刻", 10.5, "start", color=MUTED)
f.text(bx + 14, hb + 68, "常见失误（课文）：格角当格心偏半格 → 误差约 4.25 m，远超 1 m 阈值", 10.5, "start", "bold", RED)
# --- CASE-02
bx, by = boxes[1]
f.text(bx + 14, by + 24, "仓库审计：风险收敛，主指标 F2（召回权重 = 精确率 2 倍）", 12.5, "start", "bold", RED)
f.text(bx + 14, by + 44, "10 个生产仓库 · 6 个语言生态 · 3 个模型各扫 8 遍 = 24 遍，人工分诊", 10.5, "start", color=MUTED)
sx, sy = bx + 30, by + 62
for k in range(56):
    r_, c_ = divmod(k, 28)
    col = DARK if k < 20 else "#F4A3A0"
    f.rect(sx + c_ * 17, sy + r_ * 17, 14, 14, col, "none", 0, 2, op=0.9)
f.text(sx, sy + 52, "每格 ≈ 10 个漏洞：深 = 198 个历史 CVE，浅 = 分诊新增 358 个 → 真值 556 个", 10.5, "start", "bold")
f.text(sx, sy + 72, "只拿 198 个当真值：零误报的完美模型精确率也只能算到 198/556 = 35.6%", 10.5, "start", color=RED)
mx0 = bx + 30
for k, (lab, v, col) in enumerate([("Pass@1", 48.2, DARK), ("F2", 52.4, RED), ("Pass@3", 70.9, GREEN), ("独立假设的 Pass@3", 86.1, GRAYC)]):
    yy = sy + 92 + k * 28
    f.text(mx0 + 130, yy + 14, lab, 11, "end", "bold", col)
    f.rect(mx0 + 138, yy, 3.2 * v, 18, col, "none", 0, 3, op=0.85 if k < 3 else 0.4)
    f.text(mx0 + 144 + 3.2 * v, yy + 14, f"{v}%", 11, "start", "bold", col)
f.text(bx + 14, by + 310, "F2 > 召回 ⇔ 精确率 > 召回（反推约 80.4%，原文未给）；70.9% < 1 − 0.518³ = 86.1%：难的漏洞每次都漏", 9.8, "start", color=MUTED)
# --- CASE-03
bx, by = boxes[2]
f.text(bx + 14, by + 24, "Finance-Last-Exam：脏数据室 → 带活公式的交付物 → 独立重算", 12.5, "start", "bold", ORANGE)
steps = [("数据室", "116 文件 · 7,877 页", "版本冲突 / 口径不一", "gray"), ("LBO 工作簿", "1,078 行 · 3,846 公式", "957 个跨表链接", "attn"),
         ("独立重算 + 勾稽", "3,846 个公式 0 错误", "10 项完整性检查全过", "idx")]
for k, (t1, t2, t3, kd) in enumerate(steps):
    xx = bx + 14 + k * 176
    f.box(xx, by + 40, 156, 74, kd, 8)
    f.text(xx + 78, by + 62, t1, 12, "middle", "bold")
    f.text(xx + 78, by + 82, t2, 10.5, "middle", "bold", DARK)
    f.text(xx + 78, by + 100, t3, 10, "middle", color=MUTED)
    if k < 2:
        f.arrow(xx + 158, by + 77, xx + 174, by + 77, INK, 1.4)
f.text(bx + 14, by + 140, "精算任务：剔除 244,805 条诱饵行，对 49,559 条分期保费去重", 11, "start", "bold")
f.text(bx + 14, by + 160, "已赚保费与 4.307 亿加元差在 0.05% 内，避免了 3.9 倍虚增", 11, "start", "bold", GREEN)
f.text(bx + 14, by + 192, "同类错误的小算例（课文分红台账）：", 11, "start", "bold")
segs = [(1200, "#F7C98B", "1,200"), (1800, "#F7C98B", "1,800"), (3000, "#F4A3A0", "小计 3,000")]
xx = bx + 14
for v, col, lab in segs:
    w_ = v * 0.05
    f.rect(xx, by + 204, w_, 26, col, ORANGE if col != "#F4A3A0" else RED, 1, 3)
    f.text(xx + w_ / 2, by + 222, lab, 10.5, "middle", "bold")
    xx += w_ + 2
f.text(xx + 8, by + 222, "= 6,000 万：虚增 2 倍", 11.5, "start", "bold", RED)
f.text(bx + 14, by + 254, "正确：明细 1,200 + 1,800 = 3,000 万，剔除小计行与重复导出行", 10.5, "start", "bold", GREEN)
f.text(bx + 14, by + 280, "三层各抓一类错：重算抓公式与缓存不一致 · 勾稽抓表不平 · 锚定抓草稿版数字", 10.5, "start", color=MUTED)
f.text(bx + 14, by + 300, "表平不等于对：用错版本的收入，三张表照样平", 10.5, "start", "bold", RED)
# --- CASE-04
bx, by = boxes[3]
f.text(bx + 14, by + 24, "能力展示：密码分析 + 芯片设计（逐位对黄金参考）", 12.5, "start", "bold", PURPLE)
crypto = [("COLM0（CAESAR 胜出方案）", "2 次加密查询", "做出 nonce-respecting 伪造"), ("SBC VOLE 后量子签名", "单个签名 0.06 s", "取出完整私钥"),
          ("ARADI", "5 → 8 轮", "单核实用密钥恢复 2.4–16.0 s")]
for k, (a, b, c) in enumerate(crypto):
    yy = by + 42 + k * 30
    f.text(bx + 14, yy + 14, a, 10.5, "start", "bold")
    f.pill(bx + 200, yy, b, PURPLE, 10)
    f.text(bx + 310, yy + 14, c, 10, "start", color=MUTED)
f.text(bx + 14, by + 146, "均为未标准化方案 / 缩减轮数变体 / 公开挑战，发表前已通知作者", 10, "start", color=MUTED)
f.text(bx + 14, by + 174, "MSA 专用加速器：论文 + 架构规格 → RTL → 逐位验证 → ASAP7 → FPGA", 11, "start", "bold")
cx0, cy0 = bx + 14, by + 186
for k in range(40):
    f.rect(cx0 + k * 12.6, cy0, 10, 14, "#DFF3E4", GREEN, 0.6, 2)
f.text(cx0, cy0 + 32, "4,920 万个测试向量与黄金参考模型逐位一致（每格示意 ≈ 123 万个）", 10.5, "start", "bold", GREEN)
f.text(cx0, cy0 + 56, "FPGA 100 MHz · 32K 上下文单层注意力 136 µs", 11, "start", "bold", DARK)
f.text(cx0, cy0 + 76, "= 136 × 10⁻⁶ × 10⁸ = 13,600 个时钟周期", 10.5, "start", color=MUTED)
f.text(cx0, cy0 + 100, "另：Aether / ALPS 把 200 个开源模拟电路拓扑迁移成可自动验证的原理图", 10.5, "start", color=MUTED)
f.text(cx0, cy0 + 120, "可迁移：第 4 课 Triton MSA2 kernel 对 PyTorch 参考逐向量比", 10.5, "start", "bold", GREEN)

# ================= ③ 为什么 F2 =================
Y3 = Y2 + 780
y = f.section(Y3, 300, "③ 为什么审计用 F2：漏报比误报贵，同样两台扫描器，换成 F2 排名就反过来", "CASE-02")


def fb(p, r, b):
    return (1 + b * b) * p * r / (b * b * p + r)


scs = [("谨慎扫描器", 1.0, 0.4, GRAYC), ("多报扫描器", 0.4, 0.8, RED)]
f.text(60, y + 6, "F_{β} = (1+β²)·P·R / (β²·P + R)；示意：两台扫描器的精确率 P、召回 R", 12, "start", "bold")
for k, (nm, p, r, col) in enumerate(scs):
    xx = 80 + k * 290
    f.text(xx, y + 40, nm, 12.5, "start", "bold", col)
    for j in range(10):
        hit = j < round(r * 10)
        f.rect(xx + j * 22, y + 54, 18, 18, GREEN if hit else "#FFFFFF", GREEN if hit else RED, 1.4, 3)
    f.text(xx, y + 92, f"10 个真漏洞找到 {round(r * 10)} 个（R = {r}）", 10.5, "start", color=MUTED)
    nfp = round(r * 10 * (1 - p) / p)
    for j in range(nfp):
        f.rect(xx + j * 22, y + 102, 18, 18, "#FDE2E1", RED, 1, 3)
        f.text(xx + j * 22 + 9, y + 115, "✗", 10, "middle", "bold", RED)
    f.text(xx, y + 140 if nfp else y + 116, f"误报 {nfp} 个（P = {p}）", 10.5, "start", color=MUTED)
BX = 700
f.text(BX, y + 40, "同样两台，两种指标", 12.5, "start", "bold")
for row, b in enumerate([1, 2]):
    yy = y + 62 + row * 90
    f.text(BX, yy + 16, f"F{b}", 13, "start", "bold", RED if b == 2 else MUTED)
    for k, (nm, p, r, col) in enumerate(scs):
        v = fb(p, r, b)
        f.rect(BX + 40, yy + k * 26, 300 * v, 20, col, "none", 0, 3, op=0.85)
        f.text(BX + 46 + 300 * v, yy + 15 + k * 26, f"{nm} {v:.2f}", 10.5, "start", "bold", col)
f.text(BX, y + 236, "F1 下谨慎的赢，F2 下多报的赢：β 决定“多报”值不值", 11, "start", "bold", DARK)

# ================= ④ 局限 =================
Y4 = Y3 + 320
y = f.section(Y4, 350, "④ 报告 §7 自己列的 8 条局限：落在训练流程的哪一段", "LIM-01")
stages = ["预训练", "mid-training", "28 个 RL 专家", "MOPD 合并", "推理 / agent", "应用交付"]
SW = (W - 140) / len(stages)
for k, s_ in enumerate(stages):
    xx = 70 + k * SW
    f.box(xx, y + 6, SW - 24, 36, "ffn", 8)
    f.text(xx + (SW - 24) / 2, y + 29, s_, 12, "middle", "bold")
    if k < len(stages) - 1:
        f.arrow(xx + SW - 22, y + 24, xx + SW - 2, y + 24, INK, 1.4)
lims = [(0, "预训练规模", "与领域覆盖"), (1, "数据规模", "与阶段评估"), (3, "教师冲突；合并后", "未总达专家最好效率"),
        (4, "effort 分配与", "agent 可靠性"), (4, "实际 computer use", "的效率"), (5, "代码驱动设计的", "真实感与物理保真"), (5, "科学能力的", "广度与深度")]
cnt = {}
for st, t1, t2 in lims:
    j = cnt.get(st, 0)
    cnt[st] = j + 1
    xx = 70 + st * SW
    yy = y + 58 + j * 56
    f.rect(xx, yy, SW - 24, 48, "#FFFFFF", RED, 1.3, 6)
    f.text(xx + 8, yy + 20, "⚠ " + t1, 10.5, "start", "bold", RED)
    f.text(xx + 22, yy + 38, t2, 10.5, "start", "bold", RED)
f.rect(70, y + 180, W - 140 - 24, 40, "#FFFFFF", RED, 1.3, 6)
f.text(84, y + 205, "⚠ 横跨全流程：与闭源前沿模型仍有差距", 11, "start", "bold", RED)
f.text(70, y + 248, "对照本课程的小规模复现：只能说明方向与机制（预算越大分越高、真值不全会低估精确率、检查器能抓哪类错）；", 11, "start", color=MUTED)
f.text(70, y + 268, "18.3 分、52.4%、556 个漏洞、4,920 万向量这些绝对数字一律“本规模不可测”，并写明原因", 11, "start", "bold", DARK)

# ================= ⑤ 对比 =================
Y5 = Y4 + 370
y = f.section(Y5, 330, "⑤ 和经典评测比：同样 8 次运行怎么算 Pass@3；固定测试集 vs 交付型评测", "EVAL-01 · CASE-02")
f.text(60, y + 6, "Pass@k 无偏估计（Chen 2021）：某题 n = 8 次里对 c = 2 次", 12, "start", "bold")
orders = [[0, 0, 0, 1, 0, 1, 0, 0], [1, 0, 0, 0, 0, 0, 1, 0]]
for r, od in enumerate(orders):
    yy = y + 30 + r * 44
    for k, v in enumerate(od):
        f.dot(90 + k * 30, yy + 12, 10, GREEN if v else "#FFFFFF", GREEN if v else GRAYC, 1.6)
    f.rect(76, yy - 2, 3 * 30 - 2, 28, "none", RED, 1.4, 6, dash=True)
    fk = 1 if any(od[:3]) else 0
    f.text(340, yy + 17, f"只看前 3 次：{fk}", 11.5, "start", "bold", RED)
pk = 1 - comb(6, 3) / comb(8, 3)
f.text(80, y + 128, f"无偏：1 − C(6,3)/C(8,3) = 1 − 20/56 = {pk:.3f}，与顺序无关", 12, "start", "bold", GREEN)
f.text(80, y + 150, "同一组结果，“前 k 次”随顺序在 0 和 1 之间跳", 10.5, "start", color=MUTED)
CXX = 640
f.text(CXX, y + 6, "评测对象", 12, "start", "bold")
for k, (nm, items, col) in enumerate([("SWE-bench Verified 等", ["固定测试集", "一题一个 bug", "过 / 不过"], GRAYC),
                                      ("M4 交付型评测", ["整个仓库 / 数据室", "扩充真值后算 F2", "重算 + 勾稽 + 逐位"], GREEN)]):
    yy = y + 30 + k * 90
    f.text(CXX, yy + 16, nm, 12, "start", "bold", col)
    xx = CXX
    for it in items:
        xx = f.pill(xx, yy + 28, it, col, 10.5) + 10
f.text(CXX, y + 230, "补充而不是替代：固定集可比，交付型评测看“能不能用”", 11, "start", "bold", DARK)
f.text(80, y + 200, "课 25 实现无偏 Pass@k；n 越大估计越稳，k ≤ n", 10.5, "start", color=MUTED)

# ================= 账本 =================
LY = Y5 + 350
f.box(30, LY, W - 60, 82, "gray", 10)
f.text(48, LY + 26, "账本", 14, "start", "bold")
f.text(48, LY + 50, "T = 1.0 · top-p 0.95 · low→max：Code++ +18.3（1.5× token）、OSWorld +10.6（1.9×）、Finance +7.4（5.7×）· 滑雪 2,002 点中位 0.30 m / 最大 14.1 m", 11.5)
f.text(48, LY + 70, "198 + 358 = 556 · Pass@1 48.2% · F2 52.4% · Pass@3 70.9% · 3,846 公式 0 错 · 4,920 万向量 · 136 µs @ 100 MHz · 扫描器 P/R 与误差柱为示意", 11.5, color=MUTED)
f.h = LY + 100
print(f.save(Path(__file__).with_name("m4-e1.svg")))

"""D2 专项与合成数据（D.5–D.8）。数字照抄 map.json；w^k、坍缩模拟、MinHash 候选概率、p^T、effort 分档、IPF 用 numpy 现算，
图上标“算得 / 模拟”；数学召回中间轮次、长度桶分布、可信度点数、思考 token 分布、IPF 组样本数为示意，图上标出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, color, finish, lineage_panel, start, wrap  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
LINE = "#D5DAE1"
f, y = start("D2", "贯穿例子：给一个要会写代码、做数学、看图、读长文、当 agent 的模型备数据——找、造、清洗轨迹、管住来源")
y = graph_panel(
    f, y, "D2", "① 图谱：真数据靠「找」，不够就「造」；造出来的轨迹要过五关、配平份额；全程留溯源和消融",
    lanes=[("找 · 真实专项数据", 0, 1), ("造 · 合成数据与可执行环境", 1, 3), ("进训练前 · 清洗与配平", 3, 4),
           ("全程 · 治理与评估", 4, 5)],
    pos={"D.5.3": (0, 0), "D.5.2": (0, 1), "D.5.4": (0, 2), "D.5.1": (0, 3), "D.5.5": (0, 4),
         "D.6.1": (1, 0), "D.6.2": (1, 1), "D.6.3": (1, 2), "D.6.4": (1, 3), "D.6.5": (1, 4),
         "D.6.6": (2, 2), "D.7.3": (2, 3), "D.7.4": (2, 4),
         "D.7.6": (3, 1), "D.7.1": (3, 2), "D.7.2": (3, 3), "D.7.5": (3, 4),
         "D.8.1": (4, 0), "D.8.2": (4, 1), "D.8.3": (4, 2), "D.8.4": (4, 3), "D.8.5": (4, 4)},
    edges=[("D.5.1", "D.5.5", "仓库拼成长文", "use"), ("D.5.5", "D.6.5", "自然问答只读一段", "cause"),
           ("D.6.1", "D.6.2", "改写 → 从零写", "evo"), ("D.6.2", "D.6.3", "种子控多样性", "evo"),
           ("D.6.3", "D.6.4", "有答案就验证", "evo"), ("D.6.4", "D.6.5", "程序算答案", "evo"),
           ("D.6.2", "D.6.6", "合成占比过高", "cause"), ("D.6.4", "D.6.6", "验证器防坍缩", "solve"),
           ("D.7.4", "D.7.3", "深度 / 广度", "pair"), ("D.7.3", "D.7.1", "采到的轨迹", "use"),
           ("D.7.1", "D.7.2", "第④关精修", "use"), ("D.7.1", "D.7.6", "第⑤关配平", "evo"),
           ("D.7.2", "D.7.5", "重写矫正偏差", "use"),
           ("D.8.1", "D.8.2", "溯源是审计前提", "use"), ("D.8.2", "D.8.3", "写进 Datasheet", "use"),
           ("D.8.3", "D.8.4", "可复现靠工具链", "use")],
    cols=5, rows=5, card_w=178, row_gap=62, ids="D.5–D.8 · 22 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, kind="gray", col=INK, size=10.5, hot=False, weight="bold"):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, RED if hot else st, 1.6 if hot else 1, 4)
    f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", weight, col, halo=False)
    return x + w


def axes(x0, y0, x1, y1, col=GRAY):
    f.line(x0, y1, x1, y1, col)
    f.line(x0, y0, x0, y1, col)


def vsep(x, y_top, y_bot):
    f.line(x, y_top, x, y_bot, LINE, 1, dash=True)


def hsep(yy):
    f.line(48, yy, 1152, yy, LINE, 1, dash=True)


def chevrons(c, x0, w, items, col):
    for k, (nm, sub) in enumerate(items):
        x = x0 + k * w
        pts_ = [(x + 2, c), (x + w - 12, c), (x + w - 2, c + 17), (x + w - 12, c + 34), (x + 2, c + 34), (x + 12, c + 17)]
        f.out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts_)}" fill="{col}" '
                     f'fill-opacity="{0.12 + 0.07 * k:.2f}" stroke="{col}"/>')
        H(x + 18, c + 15, nm, INK, 11.5)
        N(x + 18, c + 29, sub, MUTED, 9.5)


# ================= ② 找 =================
H2 = 730
y0 = y
c = f.section(y, H2, "② 专项数据靠「找」：数学种子迭代召回 ×8，代码按依赖拼仓库，多语言逐语言审计，长文按桶上采样",
              "D.5.1 · D.5.2 · D.5.3 · D.5.4 · D.5.5")
H(60, c + 8, "a. 数学：OpenWebMath 当种子 → fastText → 回 CC 召回，4 轮")
rounds = [14.7, 40, 75, 100, 120]
for k, v in enumerate(rounds):
    bx = 80 + k * 90
    hh = v / 120 * 140
    f.rect(bx, c + 180 - hh, 54, hh, GREEN if k in (0, 4) else "#B7E1C2", "none", 0, 3)
    if k in (0, 4):
        N(bx + 27, c + 174 - hh, f"{v:g}B", GREEN, 11, "middle", "bold")
    N(bx + 27, c + 196, "种子" if k == 0 else f"第 {k} 轮", MUTED, 10.5, "middle")
    if k < 4:
        f.arrow(bx + 58, c + 186 - hh / 2 - 18, bx + 86, c + 186 - hh / 2 - 28, GREEN, 1.1)
N(60, c + 218, "保住 LaTeX 的抽取 14.7B → 召回 ≈ 120B（×8）", DARK, 11, weight="bold")
N(60, c + 236, "DeepSeekMath 7B：MATH 51.7%（配 GRPO）；中间 3 轮量为示意", MUTED, 10.5)
CX = 580
vsep(CX - 20, c + 4, c + 250)
H(CX, c + 8, "b. 代码：同仓库文件按 import 依赖排序，拼成一条长序列")
for k, nm in enumerate(["utils.py", "models.py", "train.py"]):
    cell(CX + 10, c + 30 + k * 36, 100, 26, nm, "ffn", BLUE)
f.curve(CX + 112, c + 79, CX + 112, c + 43, bend=-26, color=BLUE, sw=1.1)
f.curve(CX + 112, c + 115, CX + 112, c + 79, bend=-26, color=BLUE, sw=1.1)
N(CX + 146, c + 64, "import", BLUE, 10)
xx = CX + 200
for nm, w in [("utils", 90), ("models", 120), ("train", 100)]:
    cell(xx, c + 70, w, 24, nm, "ffn", BLUE, 10)
    xx += w
N(CX + 200, c + 112, "→ 跨文件补全 + 天然长上下文（DeepSeek-Coder）", GREEN, 10.5, weight="bold")
N(CX, c + 150, "The Stack v1 ≈ 3TB / 30 种语言 → v2 600+ 种（Software Heritage）", INK, 11)
N(CX, c + 170, "StarCoder2 训 3.3–4.3T token；只留宽松许可 + opt-out", INK, 11)
N(CX, c + 190, "fork、vendored 依赖多：近重复去重对代码的收益远大于网页", MUTED, 10.5)

hsep(c + 258)
ly = c + 280
H(60, ly, "c. 多语言：覆盖语言数（对数轴）——低资源子集「不是少，是错」")
langs = [("ROOTS（BLOOM）", 46), ("mC4", 101), ("CulturaX 6.3T", 167), ("MADLAD-400 审计", 419), ("FineWeb-2", 1000)]
for k, (nm, n_) in enumerate(langs):
    yy = ly + 14 + k * 22
    N(200, yy + 13, nm, INK, 11, "end")
    w = 260 * math.log10(n_) / 3
    f.rect(210, yy + 2, w, 15, BLUE if k < 4 else GREEN, "none", 0, 3, op=0.8)
    N(216 + w, yy + 14, f"{n_:,}" + ("+" if n_ >= 1000 else ""), BLUE if k < 4 else GREEN, 10.5, weight="bold")
f.verdict(60, ly + 140, False, "MADLAD-400 人工审计：大量子集是错语言 / 垃圾页", 10.5)
f.verdict(60, ly + 162, True, "FineWeb-2：按语言自动定阈值 + 逐语言消融", 10.5)
N(60, ly + 182, "机器翻译补高质量英文 → 有「翻译腔」与文化偏差", MUTED, 10.5)
# 长度桶
LX = 580
vsep(LX - 20, ly - 12, ly + 190)
H(LX, ly, "d. 长文：三种长度配比放在同一组长度桶上（token 份额，示意）")
buckets = ["≤4K", "4–32K", "32–128K", "128–512K", "512K–1M"]
series = [("自然分布", [55, 28, 12, 4, 1], "#C3C9D3"), ("按桶上采样", [40, 24, 16, 11, 9], GREEN),
          ("只训长数据", [0, 0, 20, 40, 40], RED)]
for k, b in enumerate(buckets):
    bx = LX + 10 + k * 108
    for j, (_, vals, col) in enumerate(series):
        hh = vals[k] * 1.9
        f.rect(bx + j * 26, ly + 130 - hh, 22, max(hh, 0.6), col, "none", 0, 2, op=0.9)
        N(bx + j * 26 + 11, ly + 125 - hh, f"{vals[k]}", MUTED if j == 0 else col, 9, "middle", "bold")
    N(bx + 36, ly + 146, b, MUTED, 10, "middle")
for j, (nm, _, col) in enumerate(series):
    f.rect(LX + 10 + j * 120, ly + 158, 10, 10, col, "none", 0, 2)
    N(LX + 24 + j * 120, ly + 167, nm, col if j else MUTED, 10.5, weight="bold")
f.verdict(LX, ly + 186, True, "ProLong：代码仓库、书最有效；短数据必须留在混合里", 10.5)

hsep(c + 486)
my = c + 506
H(60, my, "e. 多模态：同一张图配七种「要模型做什么」（M4 七类任务 / 领域视觉数据）")
f.rect(70, my + 22, 104, 104, "#F3EEE7", "#8B6F47", 1.4, 6)
f.rect(84, my + 36, 52, 34, "#DCEBFA", BLUE, 1, 3)
f.rect(96, my + 84, 66, 26, "#FDEBD3", ORANGE, 1, 3)
N(122, my + 144, "<|image|> 占位", INK, 10.5, "middle", "bold")
outs = [("alt-text", "一句短描述"), ("captioning", "稠密长描述"), ("grounding", "[86,56,146,96]"),
        ("OCR", "逐字转写"), ("视频理解", "文本 + 时间戳"), ("GUI 交互", "click(130, 125)"), ("visual coding", "<div>…</div>")]
for k, (nm, o) in enumerate(outs):
    yy = my + 20 + k * 19
    f.line(176, my + 74, 220, yy + 6, "#C3C9D3", 0.8)
    N(226, yy + 10, nm, PURPLE, 10.5, weight="bold")
    N(330, yy + 10, o, INK, 10)
N(580, my + 30, "图文对（2021）：规模大，描述短、噪声多", MUTED, 10.5)
N(580, my + 52, "交错文档 OBELICS：141M 网页 / 353M 图", DARK, 11, weight="bold")
N(580, my + 74, "MINT-1T：1T token 交错数据，含 PDF、ArXiv", DARK, 11, weight="bold")
N(580, my + 96, "稠密重写 caption：信息量大增，细粒度理解提升", MUTED, 10.5)
N(580, my + 118, "坐标按宽高归一化到 0–1000 是课程设定，M4 未公开格式", MUTED, 10.5)
N(580, my + 140, "变的不是图，是输出结构：文本 / 框 / 转写 / 动作 / HTML", GREEN, 11, weight="bold")
y = y0 + H2 + 20

# ================= ③ 合成方法族 =================
H3 = 580
y0 = y
c = f.section(y, H3, "③ 合成五条路的本质差异：事实和答案由谁定——原网页、LLM 自己、验证器、还是程序",
              "D.6.1 · D.6.2 · D.6.3 · D.6.4 · D.6.5")
CW3, X3 = 194, 172
meth = [("改写", "WRAP · Nemotron-CC", ORANGE), ("教科书", "phi-1 · Cosmopedia", BLUE),
        ("自举指令", "Self-Instruct → Magpie", PURPLE), ("蒸馏 + 拒绝采样", "STaR · R1", GREEN),
        ("程序化可验证", "RULER → M4", DARK)]
chevrons(c, X3, CW3, [(m[0], m[1]) for m in meth], color("D.6"))
ROW3 = [("输入 → 产出", 50), ("LLM 负责", 150), ("事实 / 答案来自", 192), ("可信度（示意）", 236),
        ("多样性靠", 268), ("效果", 318), ("不这么做的坑", 382)]
for nm, dy in ROW3:
    N(X3 - 12, c + dy + 14, nm, INK, 11, "end", "bold")
    f.line(60, c + dy - 6, X3 + 5 * CW3, c + dy - 6, "#EEF0F3", 0.8)
for k in range(1, 5):
    f.line(X3 + k * CW3, c + 40, X3 + k * CW3, c + 430, "#E3E7ED", 1, dash=True)
# 输入图元
gy = c + 52
x = X3 + 8
f.rect(x, gy, 54, 66, "#FFFFFF", GRAY, 1, 4)
for k in range(5):
    f.rect(x + 6, gy + 8 + k * 11, 42 * (0.5 + 0.1 * ((k * 3) % 5)), 5, "#C3C9D3", "none", 0, 2)
for k, (lab, kd) in enumerate([("维基风格", "ffn"), ("问答风格", "idx")]):
    f.arrow(x + 56, gy + 33, x + 92, gy + 16 + k * 36, ORANGE, 1.1)
    cell(x + 94, gy + 4 + k * 36, 80, 26, lab, kd, INK, 10)
N(x + 27, gy + 82, "杂乱网页", MUTED, 9.5, "middle")
x = X3 + CW3 + 8
for k, s_ in enumerate(["主题：勾股定理", "受众：初中生", "风格：教科书"]):
    cell(x, gy + 2 + k * 24, 98, 20, s_, "ffn", BLUE, 9.5)
f.arrow(x + 100, gy + 36, x + 122, gy + 36, BLUE, 1.2)
f.rect(x + 126, gy + 10, 48, 54, KIND["ffn"][0], BLUE, 1.2, 3)
f.line(x + 150, gy + 10, x + 150, gy + 64, BLUE, 1)
N(x + 150, gy + 82, "一章 + 练习", BLUE, 9.5, "middle", "bold")
x = X3 + 2 * CW3 + 8
for k in range(7):
    f.rect(x + k * 6, gy + 6, 5, 18, PURPLE, "none", 0, 1)
N(x + 48, gy + 20, "175 条种子", PURPLE, 10, weight="bold")
f.arrow(x + 20, gy + 28, x + 20, gy + 44, PURPLE, 1.1)
f.rect(x, gy + 46, 176, 18, PURPLE, "none", 0, 2, op=0.75)
f.text(x + 88, gy + 59, "≈ 52K 条（×297）", 10, "middle", "bold", "#fff", halo=False)
N(x, gy + 82, "只有指令和回答，没有标准答案", MUTED, 9.5)
x = X3 + 3 * CW3 + 8
okv = [1, 0, 1, 1, 0, 0, 1, 0]
N(x, gy + 10, "1 道题 → 教师采 8 条", INK, 10, weight="bold")
for k, v in enumerate(okv):
    fill, st = KIND["idx"] if v else ("#FDE2E1", RED)
    f.rect(x + k * 22, gy + 18, 19, 30, fill, st, 1.1, 3)
    f.text(x + k * 22 + 9.5, gy + 38, "✓" if v else "✗", 12, "middle", "bold", GREEN if v else RED, halo=False)
N(x, gy + 66, "验证器判对的 4 条留下", GREEN, 10, weight="bold")
N(x, gy + 82, "错的推理链不进训练集", MUTED, 9.5)
x = X3 + 4 * CW3 + 8
cell(x, gy + 2, 80, 24, "程序", "gray", INK, 10)
f.arrow(x + 82, gy + 14, x + 110, gy + 14, DARK, 1.2)
cell(x + 112, gy + 2, 62, 24, "答案 7", "idx", GREEN, 10)
cell(x, gy + 40, 80, 24, "LLM", "attn", INK, 10)
f.arrow(x + 82, gy + 52, x + 110, gy + 52, DARK, 1.2)
cell(x + 112, gy + 40, 62, 24, "题面", "attn", INK, 10)
N(x, gy + 82, "LLM 只改写，不算答案", MUTED, 9.5)
cols3 = [
    ["把网页改成维基 / 问答风格", "原网页（只改风格）", 4, "多风格 + 混原数据",
     ["WRAP 提速 ≈ 3×", "Pile 困惑度改善 > 10%", "Nemotron-CC 6.3T 含 1.9T 合成"], ["只用合成：多样性掉"]],
    ["按主题写教科书和练习", "LLM 自己", 2, "主题 × 受众 × 风格",
     ["phi-1 1.3B HumanEval 50.6%", "6B 筛选网页 + 1B 合成", "Cosmopedia 25B / 3000 万+ 篇"], ["不控种子：大量雷同", "隐性污染质疑"]],
    ["自举指令和回答", "LLM 自己", 1, "Evol 加难 · Magpie 模板前缀",
     ["175 → 52K（Alpaca 照做）", "Persona Hub ≈ 10 亿 persona", "minimind：10 万条 tool call"], ["受生成模型条款约束"]],
    ["教师每题采多条推理链", "验证器筛过的样本", 4, "每题多采、只留对的",
     ["R1 蒸馏数据 ≈ 80 万条", "60 万推理 + 20 万非推理", "蒸馏小模型 > 小模型直接 RL"], ["无验证：错误推理链被学进"]],
    ["只把程序结果写成题面", "程序计算", 5, "原子操作组合 · 锚点唯一",
     ["合成难题不带错误标签", "弱解题器验难度（④）", ""], ["LLM 自己出题给答案会数错"]],
]
for k, (llm, src, rel, div, eff, bad) in enumerate(cols3):
    x = X3 + k * CW3 + 8
    N(x, c + 164, llm, INK, 10.5)
    cell(x, c + 192, 150, 22, src, ["attn", "gray", "gray", "idx", "idx"][k], [ORANGE, RED, RED, GREEN, GREEN][k], 10)
    for d in range(5):
        f.dot(x + 8 + d * 18, c + 248, 5.5, ([ORANGE, RED, RED, GREEN, GREEN][k] if d < rel else "#FFFFFF"),
              [ORANGE, RED, RED, GREEN, GREEN][k], 1.2)
    for j, ln in enumerate(wrap(div, 10.5, CW3 - 16, 2)):
        N(x, c + 282 + j * 14, ln, INK, 10.5)
    for j, ln in enumerate(eff):
        if ln:
            N(x, c + 332 + j * 15, ln, GREEN if j == 0 else MUTED, 10.5 if j == 0 else 10, weight="bold" if j == 0 else "normal")
    for j, ln in enumerate(bad):
        f.verdict(x, c + 396 + j * 16, False, ln, 10)
hsep(c + 440)
H(60, c + 462, "关系：每一步都在补前一步的弱点")
f.chain(60, c + 474, ["改写：事实来自原文", "从零写：要靠种子保多样", "自举：没有标准答案",
                      "拒绝采样：答案要验证", "程序：标签从源头正确"], color("D.6"), 20, 10)
N(60, c + 494 + 16, "共同规矩：都要混真实数据、都要验证；只靠合成 + 替换旧数据 → 坍缩（见 ④）", RED, 10.5, weight="bold")
y = y0 + H3 + 20

# ================= ④ 可验证合成 + 坍缩 =================
H4 = 625
y0 = y
c = f.section(y, H4, "④ 可验证合成：弱解题器做对概率 w^{k}，做不出才收；合成只能「累积」在真数据上，替换会塌",
              "D.6.5 · D.6.6")
H(60, c + 8, "a. M4 长上下文合成 loop（每轮挂一跳）")
steps = [("上一轮答案", "gray"), ("+ 原子操作", "purple"), ("程序算答案", "idx"), ("LLM 写成题面", "attn"), ("弱解题器试做", "ffn")]
for k, (nm, kd) in enumerate(steps):
    bx = 60 + k * 116
    cell(bx, c + 24, 100, 32, nm, kd, INK, 10.5)
    if k < 4:
        f.arrow(bx + 102, c + 40, bx + 114, c + 40, INK, 1.2)
f.curve(574, c + 58, 110, c + 58, bend=-26, color=GREEN, sw=1.3)
N(342, c + 90, "做对了 → 再加一跳", GREEN, 10.5, "middle", "bold")
f.arrow(642, c + 40, 690, c + 40, RED, 1.3)
N(696, c + 45, "做不出 → 收下", RED, 11, weight="bold")
N(820, c + 22, "三类原子能力（锚点必须唯一）", INK, 10.5, weight="bold")
N(820, c + 40, "检索：证据 1 篇", MUTED, 10)
N(820, c + 56, "聚合：数满足条件的全部文档，一篇不能漏", MUTED, 10)
N(820, c + 72, "推理：两篇文档的事实做计算", MUTED, 10)

# b. w^k
PX0, PX1, PY0, PY1 = 110, 520, c + 150, c + 330
H(60, c + 124, "b. 弱解题器只读前 w 比例文档：做对 ≈ w^{k}（k = 证据篇数，算得）")
axes(PX0, PY0, PX1, PY1)
wx = lambda w: PX0 + (PX1 - PX0) * w  # noqa: E731
wy = lambda p: PY1 - (PY1 - PY0) * p  # noqa: E731
for t in (0, 0.25, 0.5, 0.75, 1):
    N(wx(t), PY1 + 14, f"{t:g}", MUTED, 9.5, "middle")
    N(PX0 - 6, wy(t) + 4, f"{t:g}", MUTED, 9.5, "end")
N(PX1, PY1 + 30, "w（probe_frac）", MUTED, 10, "end")
N(PX0 - 6, PY0 - 10, "做对概率", MUTED, 10, "end")
ws = np.linspace(0, 1, 60)
kcols = [(1, GRAY, "k=1"), (2, BLUE, "k=2"), (3, ORANGE, "k=3"), (5, RED, "k=5")]
for kk, col, lab in kcols:
    poly([(wx(w), wy(w ** kk)) for w in ws], col, 2.2 if kk in (1, 5) else 1.6)
for wv, lab in [(0.5, "w = 0.5"), (0.9, "w = 0.9")]:
    f.line(wx(wv), PY0, wx(wv), PY1, DARK, 1, dash=True)
    N(wx(wv), PY0 - 4, lab, DARK, 10, "middle", "bold")
for kk, col, lab in kcols:
    p = 0.5 ** kk
    f.dot(wx(0.5), wy(p), 3.5, col, col)
    N(wx(0.5) - 8, wy(p) + 4, f"{p:.2f}", col, 10, "end", "bold")
for kk, col, lab in kcols:
    N(wx(0.62) + 6, wy(0.62 ** kk) + 14, lab, col, 10, weight="bold")
N(PX0 + 4, wy(0.98), "w = 1 全部可解 → 题一定可验证", GREEN, 10, weight="bold")
N(60, PY1 + 52, "k=1 检索（大海捞针）w = 0.5 就一半做对 → 很快饱和；k=2 两篇推理；k=5 组合", MUTED, 10)
N(60, PY1 + 70, f"probe_frac 0.5 → 0.9：k=3 的通过率 {0.5 ** 3:.2f} → {0.9 ** 3:.2f}，loop 更常走满 3 跳", DARK, 10.5, weight="bold")

# c. 坍缩模拟
rng = np.random.default_rng(0)
NS, G, R = 20, 60, 300


def collapse(mode):
    out = np.zeros((R, G + 1))
    for r_ in range(R):
        data = rng.normal(0, 1, NS)
        mu, sd = data.mean(), data.std()
        out[r_, 0] = sd
        for g in range(1, G + 1):
            syn = rng.normal(mu, sd, NS)
            if mode == "rep":
                data = syn
            elif mode == "acc":
                data = np.concatenate([data, syn])
            else:
                data = np.concatenate([syn[:16], rng.normal(0, 1, 4)])
            mu, sd = data.mean(), data.std()
            out[r_, g] = sd
    return np.median(out, 0)


sig = {m: collapse(m) for m in ("rep", "acc", "fresh")}
tail = {m: 2 * (1 - 0.5 * (1 + math.erf(2 / (s[-1] * math.sqrt(2))))) for m, s in sig.items()}
t10 = 2 * (1 - 0.5 * (1 + math.erf(2 / (sig["rep"][10] * math.sqrt(2)))))
tail0 = 2 * (1 - 0.5 * (1 + math.erf(2 / math.sqrt(2))))
QX0, QX1 = 660, 1080
vsep(QX0 - 60, c + 116, c + 410)
H(QX0 - 40, c + 124, "c. 递归吃自己的数据：同一个高斯，三种喂法（模拟）")
axes(QX0, PY0, QX1, PY1)
gx = lambda g: QX0 + (QX1 - QX0) * g / G  # noqa: E731
gy_ = lambda s: PY1 - (PY1 - PY0) * s / 1.05  # noqa: E731
for t in (0, 20, 40, 60):
    N(gx(t), PY1 + 14, f"{t}", MUTED, 9.5, "middle")
for t in (0, 0.5, 1):
    N(QX0 - 6, gy_(t) + 4, f"{t:g}", MUTED, 9.5, "end")
N(QX1, PY1 + 30, "代数", MUTED, 10, "end")
N(QX0 - 6, PY0 - 10, "拟合 σ（中位）", MUTED, 10, "end")
for m, col, lab, yo in [("rep", RED, "替换：只用上一代生成", -10), ("acc", GREEN, "累积：真数据 + 历代合成", -8),
                        ("fresh", BLUE, "替换 + 每代 20% 新鲜真数据", 16)]:
    poly([(gx(g), gy_(v)) for g, v in enumerate(sig[m])], col, 2.2 if m != "fresh" else 1.6, dash=m == "fresh")
    N(gx(G) - 4, gy_(sig[m][-1]) + yo if m != "rep" else gy_(0.3), f"{lab}  σ = {sig[m][-1]:.2f}", col, 10, "end", "bold")
N(QX0 - 40, PY1 + 52, f"P(|x| > 2)：真分布 {tail0:.3f} → 替换第 10 代 {t10:.1e} → 60 代 ≈ 0，尾部先丢", RED, 10.5, weight="bold")
N(QX0 - 40, PY1 + 70, f"累积 {tail['acc']:.3f}、补新鲜数据 {tail['fresh']:.3f}：误差有上界（每代 20 个样本）", GREEN, 10.5, weight="bold")

hsep(c + 420)
H(60, c + 444, "d. 坍缩认识的演进：从「必然」到「看喂法」")
lin = [("MAD 2023", "缺新鲜真数据 → 质量或多样性下降", GRAY),
       ("Model Collapse 2024", "Nature：尾部先丢、方差收缩", RED),
       ("累积而非替换 2024", "Gerstgrasser：测试误差有上界", GREEN),
       ("带验证器的合成 2024", "可避免坍缩甚至超越生成器（D.6.4、D.6.5）", GREEN)]
for k, (nm, s_, col) in enumerate(lin):
    yy = c + 458 + k * 24
    f.rect(60, yy, 170, 20, col, "none", 0, 10, op=0.14)
    N(70, yy + 14, nm, col, 10.5, weight="bold")
    N(244, yy + 14, s_, INK, 10.5)
N(700, c + 472, "工程含义：", INK, 10.5, weight="bold")
N(700, c + 492, "持续注入真实数据、保留历史数据", MUTED, 10.5)
N(700, c + 512, "监控 n-gram 熵、嵌入覆盖度等多样性指标", MUTED, 10.5)
N(700, c + 532, "自进化里权重自训练的主要风险（AG.13.5）", MUTED, 10.5)
y = y0 + H4 + 20

# ================= ⑤ 轨迹五关 =================
H5 = 860
y0 = y
c = f.section(y, H5, "⑤ 轨迹进训练前过五关：前三关是现成算法，M4 的立场在第④关——缺陷轮 mask 掉，不丢整条",
              "D.7.1 · D.7.2")
CW5, X5 = 194, 172
chevrons(c, X5, CW5, [("① 过滤", "敏感 / 有毒 / 低质"), ("② 去重", "精确 + MinHash-LSH"), ("③ 去污染", "对评测集"),
                      ("④ 精修", "M4 立场"), ("⑤ 重平衡", "份额监控（⑥ d）")], color("D.7"))
ROW5 = [("判据", 48), ("参数", 104), ("一条轨迹会怎样", 156), ("课程实测", 232)]
for nm, dy in ROW5:
    N(X5 - 12, c + dy + 14, nm, INK, 11, "end", "bold")
    f.line(60, c + dy - 6, X5 + 5 * CW5, c + dy - 6, "#EEF0F3", 0.8)
for k in range(1, 5):
    f.line(X5 + k * CW5, c + 40, X5 + k * CW5, c + 290, "#E3E7ED", 1, dash=True)
crit = [["密钥 / 私钥：整条丢", "邮箱 → <EMAIL>", "死循环、无动作、< 2 轮"],
        ["只对 agent 文本建", "5-gram shingle"],
        ["SWE-bench Lite 题面", "+ 答案 patch 建索引"],
        ["缺陷只看可验证信号：", "语法错被拒、命令不存在"],
        ["按 domain、harness、", "query 类型监控份额"]]
par = [["≥ 50% 动作与上一步相同", "= 死循环"], ["K = 128，b = 32 × r = 4", "Jaccard θ = 0.6"],
       ["13-gram，单题覆盖率 ≥ 0.2", "判污染；64 位哈希"], ["缺陷轮 m_{u} = 0", "无解释的轮补写理由"],
       ["π_{g} ∝ n_{g}^{α}，α = 0.5", "单样本权重 ≤ 10×"]]
for k in range(5):
    x = X5 + k * CW5 + 8
    for j, s_ in enumerate(crit[k]):
        N(x, c + 60 + j * 14, s_, INK, 10)
    for j, s_ in enumerate(par[k]):
        N(x, c + 116 + j * 15, s_, DARK if j == 0 else MUTED, 10.5 if j == 0 else 10, weight="bold" if j == 0 else "normal")
# 图元：一条轨迹会怎样
ty = c + 160
x = X5 + 8
for i in range(7):
    cell(x + i * 25, ty, 22, 18, "v", "gray", RED if i >= 2 else MUTED, 9, hot=i >= 2)
N(x, ty + 34, "反复 view 同一目录 → 整条过滤", RED, 9.5, weight="bold")
x = X5 + CW5 + 8
for r_ in range(2):
    for i in range(7):
        f.rect(x + i * 20, ty + r_ * 14, 18, 11, KIND["ffn"][0], BLUE, 0.8, 2)
f.line(x - 2, ty + 20, x + 142, ty + 20, RED, 1.2)
N(x + 150, ty + 16, "近重复", RED, 9.5, weight="bold")
N(x, ty + 46, "fork / 同题多采：留一条", MUTED, 9.5)
x = X5 + 2 * CW5 + 8
for i in range(9):
    hot = 3 <= i <= 5
    f.rect(x + i * 18, ty, 16, 18, "#FDE2E1" if hot else KIND["gray"][0], RED if hot else GRAY, 1, 2)
N(x, ty + 34, "命中评测题 13-gram → 剔除", RED, 9.5, weight="bold")
x = X5 + 3 * CW5 + 8
for i, (kd, bad) in enumerate([("gray", 0), ("ffn", 0), ("gray", 0), ("ffn", 1), ("gray", 0), ("ffn", 0)]):
    fill, st = ("#FDE2E1", RED) if bad else KIND[kd]
    f.rect(x + i * 28, ty, 25, 18, fill, st, 1.1, 2)
    if kd == "ffn":
        N(x + i * 28 + 12.5, ty + 32, "0" if bad else "1", RED if bad else GREEN, 9.5, "middle", "bold")
N(x, ty + 48, "缺陷轮 m = 0，仍留在上下文", GREEN, 9.5, weight="bold")
x = X5 + 4 * CW5 + 8
for i, (a, b) in enumerate([(60, 42), (25, 30), (15, 28)]):
    f.rect(x + i * 54, ty + 36 - a * 0.55, 20, a * 0.55, GRAY, "none", 0, 2)
    f.rect(x + i * 54 + 22, ty + 36 - b * 0.55, 20, b * 0.55, GREEN, "none", 0, 2)
N(x, ty + 50, "灰 = 原份额，绿 = 配平后（示意）", MUTED, 9.5)
real = [["死循环是被过滤的主体", "邮箱多来自 git log"], ["OpenHands：gpt-4o、", "maxiter = 30 采集"],
        ["报告本身没给阈值", "以上参数为课程设定"], ["只扣约两成监督 token", "纠错轮全保留"], ["配比目标未公开", "α = 0.5 是课程假设"]]
for k in range(5):
    for j, s_ in enumerate(real[k]):
        N(X5 + k * CW5 + 8, c + 246 + j * 14, s_, GREEN if (k == 3 and j == 0) else MUTED, 10,
          weight="bold" if (k == 3 and j == 0) else "normal")

hsep(c + 296)
# b. 三种处理同一条轨迹
H(60, c + 318, "b. 同一条 SWE 轨迹三种处理（灰 = 观测，蓝 = assistant，红 = 缺陷轮，紫 = 补写理由）")
turns = [("obs", 0, 0), ("act", 0, 1), ("obs", 0, 0), ("act", 1, 0), ("obs", 0, 0), ("act", 0, 1), ("obs", 0, 0), ("act", 0, 0)]
names = ["题面", "view src/", "目录", "edit 语法错", "SyntaxError", "改正 edit", "测试通过", "submit"]
TW = 70
for row, (nm, mode) in enumerate([("整条丢弃", "drop"), ("轮次 mask", "mask"), ("mask + 重写", "rew")]):
    yy = c + 336 + row * 58
    H(146, yy + 20, nm, RED if mode == "drop" else (GREEN if mode == "mask" else PURPLE), 11.5, "end")
    for k, ((kind, bad, noexp), lab) in enumerate(zip(turns, names)):
        bx = 156 + k * (TW + 4)
        fill, st = KIND["gray"] if kind == "obs" else KIND["ffn"]
        if mode == "drop":
            fill, st = "#F6F7F9", "#C3C9D3"
        elif bad:
            fill, st = "#FDE2E1", RED
        f.rect(bx, yy, TW, 30, fill, st, 1.2, 4)
        f.text(bx + TW / 2, yy + 19, lab, 9.5, "middle", "bold", MUTED if mode == "drop" else (RED if bad else INK), halo=False)
        if kind == "act" and mode != "drop":
            N(bx + TW / 2, yy + 43, "m = 0" if bad else ("+理由" if (mode == "rew" and noexp) else "算 loss"), RED if bad else (
                PURPLE if (mode == "rew" and noexp) else GREEN), 9, "middle", "bold")
        if mode == "rew" and noexp:
            f.rect(bx + 2, yy + 2, TW - 4, 5, PURPLE, "none", 0, 2)
    if mode == "drop":
        f.line(156, yy + 15, 156 + 8 * (TW + 4) - 4, yy + 15, RED, 1.4)
# 右：同坐标对比
BX = 790
vsep(BX - 20, c + 330, c + 520)
H(BX, c + 336, "同一批轨迹的保留量（材料数字换算）", INK, 11.5)
metrics = [("监督 token", [25, 80, 80]), ("纠错轮", [0, 100, 100]), ("动作有理由", [25, 80, 100])]
scol = [RED, GREEN, PURPLE]
for m_, (nm, vals) in enumerate(metrics):
    yy = c + 356 + m_ * 54
    N(BX, yy + 12, nm, INK, 10.5, weight="bold")
    for j, v in enumerate(vals):
        f.rect(BX + 90, yy + j * 14, max(2, 2.3 * v), 11, scol[j], "none", 0, 2, op=0.85)
        N(BX + 96 + max(2, 2.3 * v), yy + j * 14 + 10, f"{v}%" if not (m_ == 2) else ("示意" if j == 2 else f"{v}%"), scol[j], 9, weight="bold")
N(BX, c + 522, "25% = 「只剩约四分之一」；80% = 「只扣约两成」", MUTED, 9.5)
N(60, c + 532, "L = −Σ_{t} m_{u(t)}·log p(x_{t}|x_{<t}) / Σ_{t} m_{u(t)}：m = 0 的轮仍在 x_{<t} 里", DARK, 11, weight="bold")
f.verdict(60, c + 554, False, "harness 不回显错误（静默失败）时 mask 救不了纠错信号 → 改重写或补观测", 10.5)

hsep(c + 572)
# c. MinHash S 曲线
H(60, c + 596, "c. 去重的 LSH 怎么选 b × r：同样 128 个哈希，候选概率 P = 1 − (1 − s^{r})^{b}（算得）")
MX0, MX1, MY0, MY1 = 110, 560, c + 620, c + 760
axes(MX0, MY0, MX1, MY1)
sx_ = lambda s: MX0 + (MX1 - MX0) * s  # noqa: E731
sy_ = lambda p: MY1 - (MY1 - MY0) * p  # noqa: E731
for t in (0, 0.2, 0.4, 0.6, 0.8, 1):
    N(sx_(t), MY1 + 14, f"{t:g}", MUTED, 9.5, "middle")
for t in (0, 0.5, 1):
    N(MX0 - 6, sy_(t) + 4, f"{t:g}", MUTED, 9.5, "end")
N(MX1, MY1 + 30, "两条轨迹的 Jaccard 相似度 s", MUTED, 10, "end")
ss = np.linspace(0, 1, 80)
lsh = [(64, 2, GRAY, "b=64 r=2：太松"), (32, 4, GREEN, "b=32 r=4（M4 课程）"), (16, 8, ORANGE, "b=16 r=8：太严")]
for b, r_, col, lab in lsh:
    poly([(sx_(s), sy_(1 - (1 - s ** r_) ** b)) for s in ss], col, 2.4 if b == 32 else 1.6)
f.line(sx_(0.6), MY0, sx_(0.6), MY1, RED, 1, dash=True)
N(sx_(0.6) + 4, MY0 + 10, "θ = 0.6", RED, 10, weight="bold")
for k, (b, r_, col, lab) in enumerate(lsh):
    p3, p6 = 1 - (1 - 0.3 ** r_) ** b, 1 - (1 - 0.6 ** r_) ** b
    N(620, c + 640 + k * 34, lab, col, 10.5, weight="bold")
    N(620, c + 656 + k * 34, f"s = 0.3 误报 {p3:.2f} · s = 0.6 漏召 {1 - p6:.3f}", MUTED, 10)
N(620, c + 752, f"拐点 ≈ (1/b)^{{1/r}}：32×4 → {(1 / 32) ** 0.25:.2f}，低于 θ 再精确核验", DARK, 10.5, weight="bold")
y = y0 + H5 + 20

# ================= ⑥ 环境、长程、harness、配平 =================
H6 = 796
y0 = y
c = f.section(y, H6, "⑥ 三轴环境给广度、专家长轨迹抬每步可靠度 p；effort 按 harness 内部分档；份额用 IPF 多维配平",
              "D.7.3 · D.7.4 · D.7.5 · D.7.6")
# a. 三轴
H(60, c + 8, "a. N = |T|·|F|·|O| = 3×3×3 = 27")
for i in range(3):
    for j in range(3):
        for k in range(3):
            ox, oy = 92 + i * 26 + k * 12, c + 104 - j * 26 - k * 12
            f.rect(ox, oy, 24, 24, ["#DCEBFA", "#DFF3E4", "#FDEBD3"][i], ["#3F86CC", "#3E9A5C", "#E0893A"][k], 1, 2)
N(130, c + 150, "任务 × 文件系统 × OS", MUTED, 10.5, "middle")
for k in range(9):
    f.rect(240 + k * 14, c + 50, 12, 12, "#DCEBFA", BLUE, 0.8, 2)
N(240, c + 42, "SWE-Gym / SWE-smith：只沿 task 一个轴加", MUTED, 10)
N(240, c + 80, "单轴：加 1 种只多 1 个环境", MUTED, 10)
N(240, c + 96, "三轴：每轴 3 种 → 相乘得 27 种", GREEN, 10.5, weight="bold")
N(60, c + 174, "OS 轴要同步换包管理器、shell 方言，否则轨迹里仍全是 bash + apt", RED, 10)
N(60, c + 192, "退出码即 reward；六垂直 Coding · Cowork · CUA · Design · RSI · Cyber", MUTED, 10)
N(60, c + 210, "课程只落盘 Dockerfile 与验证命令，未真启动容器", MUTED, 10)
# b. p^T
PX0, PX1, PY0, PY1 = 640, 1090, c + 34, c + 190
vsep(560, c + 4, c + 260)
H(580, c + 8, "b. 每步可靠度 p 决定 RL 组内（G = 16）有没有正样本：1 − (1 − p^{T})^{16}（算得）")
axes(PX0, PY0, PX1, PY1)
tx = lambda t: PX0 + (PX1 - PX0) * t / 400  # noqa: E731
ty_ = lambda p: PY1 - (PY1 - PY0) * p  # noqa: E731
f.rect(tx(0), PY0, tx(50) - tx(0), PY1 - PY0, "#EEF1F5", "none", 0, 0)
N(tx(25), PY1 - 6, "公开轨迹多 < 50 轮", MUTED, 9, "middle")
for t in (0, 100, 200, 300, 400):
    N(tx(t), PY1 + 14, f"{t}", MUTED, 9.5, "middle")
for t in (0, 0.5, 1):
    N(PX0 - 6, ty_(t) + 4, f"{t:g}", MUTED, 9.5, "end")
N(PX1, PY1 + 28, "轨迹步数 T", MUTED, 10, "end")
Ts = np.arange(0, 401, 5)
pcols = [(0.95, RED), (0.98, ORANGE), (0.99, GREEN), (0.995, BLUE)]
for p, col in pcols:
    poly([(tx(t), ty_(1 - (1 - p ** t) ** 16)) for t in Ts], col, 2.2 if p in (0.95, 0.99) else 1.6)
f.line(tx(300), PY0, tx(300), PY1, DARK, 1, dash=True)
lab_y = {0.95: 0.07, 0.98: 0.18, 0.99: 0.62, 0.995: 0.8}
for p, col in pcols:
    q = p ** 300
    P = 1 - (1 - q) ** 16
    f.dot(tx(300), ty_(P), 3.5, col, col)
    N(tx(306), ty_(lab_y[p]) + 4, f"p = {p}：q = {q:.2g} → {P:.2g}", col, 9.5, weight="bold")
N(580, c + 236, "专家长轨迹抬的是 p，不是步数：p 0.95 → 0.99，T = 300 从「学不动」到约一半题有信号", DARK, 10.5, weight="bold")
N(580, c + 254, "公开轨迹轮数很多的 resolved 率反而为 0（原地打转）", MUTED, 10)

hsep(c + 272)
# c. effort
EY = c + 296
H(60, EY, "c. effort 5 档：全局切 vs harness 内切（思考 token 分布示意，分档算得）")
rng2 = np.random.default_rng(1)
oh = rng2.lognormal(math.log(30), 0.45, 3000)
sw = rng2.lognormal(math.log(70), 0.4, 3000)
allv = np.concatenate([oh, sw])
gq = np.quantile(allv, [0.2, 0.4, 0.6, 0.8])
EX0, EX1, EY0, EY1 = 90, 520, EY + 24, EY + 120
lx_ = lambda v: EX0 + (EX1 - EX0) * (math.log10(v) - 1) / (math.log10(300) - 1)  # noqa: E731
axes(EX0, EY0, EX1, EY1)
bins = np.logspace(1, math.log10(300), 40)
for arr, col in [(oh, BLUE), (sw, ORANGE)]:
    hcount, _ = np.histogram(arr, bins)
    hm = hcount.max()
    poly([(lx_(math.sqrt(bins[i] * bins[i + 1])), EY1 - (EY1 - EY0 - 6) * hcount[i] / hm) for i in range(len(hcount))], col, 1.8)
for q in gq:
    f.line(lx_(q), EY0, lx_(q), EY1, INK, 1, dash=True)
for t in (10, 30, 100, 300):
    N(lx_(t), EY1 + 14, f"{t}", MUTED, 9.5, "middle")
N(EX1, EY1 + 28, "每轮平均思考 token（对数）", MUTED, 10, "end")
N(lx_(30), EY0 + 2, "OpenHands", BLUE, 10, "middle", "bold")
N(lx_(90), EY0 + 2, "SWE-agent", ORANGE, 10, "middle", "bold")
N(EX0 + 4, EY1 + 42, "虚线 = 全局分位切点", INK, 9.5)
tcol = ["#8FB0DA", "#6A97D0", "#4A7FC0", "#2F5FA0", "#1F3F80"]
tiers = ["low", "medium", "high", "xhigh", "max"]
RX6 = 600
vsep(RX6 - 20, EY - 12, EY + 170)
rows6 = []
for nm, arr in [("全局切 · OpenHands", oh), ("全局切 · SWE-agent", sw)]:
    idx = np.searchsorted(gq, arr)
    rows6.append((nm, np.bincount(idx, minlength=5) / len(arr)))
rows6.append(("harness 内切 · 各家", np.full(5, 0.2)))
for k, (nm, sh) in enumerate(rows6):
    yy = EY + 30 + k * 34
    N(RX6 + 140, yy + 14, nm, INK, 10.5, "end", weight="bold")
    f.stacked(RX6 + 150, yy, 340, 20, [(v, tcol[i], f"{v * 100:.0f}%" if v > 0.08 else "") for i, v in enumerate(sh)], show_pct=False)
for i, t in enumerate(tiers):
    f.rect(RX6 + 150 + i * 68, EY + 10, 10, 10, tcol[i], "none", 0, 2)
    N(RX6 + 164 + i * 68, EY + 19, t, MUTED, 9.5)
f.verdict(RX6, EY + 140, False, "全局切：标签退化成「哪个 harness」", 10.5)
f.verdict(RX6, EY + 160, True, "harness 内切：每档各家比例与总体一致", 10.5)
N(60, EY + 184, "代理特征用每轮平均，用总思考 token 会退化成步数控制", RED, 10)
N(60, EY + 202, "规范动作 τ → 渲染成 SWE-agent 行号编辑 / Claude Code Edit / Codex", MUTED, 10)

hsep(c + 514)
# d. IPF
IY = c + 536
H(60, IY, "d. 配平：最小组份额随 α 变化（组样本 600/250/100/40/10，示意；份额算得）")
ng = np.array([600, 250, 100, 40, 10], float)
NT = ng.sum()


def small_share(a, cap):
    pi = ng ** a / (ng ** a).sum()
    w = pi * NT / ng
    if cap:
        w = np.minimum(w, 10)
    return (w * ng / (w * ng).sum())[-1]


AX0, AX1, AY0, AY1 = 110, 520, IY + 20, IY + 140
axes(AX0, AY0, AX1, AY1)
al_ = np.linspace(0, 1, 50)
ax_ = lambda a: AX1 - (AX1 - AX0) * a  # noqa: E731
ay_ = lambda s: AY1 - (AY1 - AY0) * s / 0.22  # noqa: E731
poly([(ax_(a), ay_(small_share(a, False))) for a in al_], GRAY, 1.6, dash=True)
poly([(ax_(a), ay_(small_share(a, True))) for a in al_], GREEN, 2.2)
for a in (1, 0.5, 0):
    N(ax_(a), AY1 + 14, f"α = {a:g}", MUTED, 9.5, "middle")
for s in (0, 0.1, 0.2):
    N(AX0 - 6, ay_(s) + 4, f"{s:g}", MUTED, 9.5, "end")
N(AX1, AY1 + 28, "α：1 不动 → 0 均分", MUTED, 10, "end")
s0n, s0c, s5 = small_share(0, False), small_share(0, True), small_share(0.5, True)
N(ax_(0) - 4, ay_(s0n) + 12, f"无截断 {s0n:.2f}", GRAY, 10, "end", "bold")
N(ax_(0) - 4, ay_(s0c) - 6, f"10× 截断 {s0c:.2f}", GREEN, 10, "end", "bold")
N(ax_(0.5), ay_(s5) - 16, f"α = 0.5：{s5:.3f}", GREEN, 10, "middle", "bold")
N(60, AY1 + 46, "无截断：10 条样本各被重复 30+ 次；截断 = 多样性与过拟合的显式取舍（≈ UniMax epoch 上限）", MUTED, 10)
# IPF 2D
tab = np.array([[300, 100], [60, 140], [20, 10]], float)
tr, th_ = tab.sum(1) ** 0.5, tab.sum(0) ** 0.5
tr, th_ = tr / tr.sum(), th_ / th_.sum()
TT = tab.sum()
ind = tab * (tr * TT / tab.sum(1))[:, None] * (th_ * TT / tab.sum(0))[None, :]
ind /= ind.sum()
err_ind = max(np.abs(ind.sum(1) - tr).max(), np.abs(ind.sum(0) - th_).max()) * 100
m_ = tab.copy()
errs = []
for _ in range(4):
    m_ = m_ * (tr * TT / m_.sum(1))[:, None]
    m_ = m_ * (th_ * TT / m_.sum(0))[None, :]
    mm = m_ / m_.sum()
    errs.append(max(np.abs(mm.sum(1) - tr).max(), np.abs(mm.sum(0) - th_).max()) * 100)
vsep(RX6 - 20, IY - 12, IY + 170)
H(RX6, IY, "两维（repo × harness）同时配平：边际最大误差（百分点）", INK, 11.5)
N(RX6, IY + 18, "3 repo × 2 harness 计数 300/100 · 60/140 · 20/10（示意，算得）", MUTED, 9.5)
bars_ = [("各维独立再连乘", err_ind, RED)] + [(f"IPF 第 {i + 1} 轮", e, GREEN) for i, e in enumerate(errs)]
for k, (nm, v, col) in enumerate(bars_):
    yy = IY + 30 + k * 22
    N(RX6 + 120, yy + 13, nm, INK, 10.5, "end")
    w = max(2, 300 * v / err_ind)
    f.rect(RX6 + 128, yy + 2, w, 14, col, "none", 0, 3, op=0.85)
    N(RX6 + 134 + w, yy + 14, f"{v:.3f}", col, 10, weight="bold")
N(RX6, IY + 158, "IPF 轮流按每一维缩放到目标；维度嵌套时目标可能互相矛盾", MUTED, 10)
y = y0 + H6 + 20

# ================= ⑦ 治理 =================
H7 = 240
y0 = y
c = f.section(y, H7, "⑦ 治理：许可标注一半是错的、网页同意在收紧，所以每条数据要能追到来源、每个决策要有消融",
              "D.8.1 · D.8.2 · D.8.3 · D.8.4 · D.8.5")
gov = [("微调数据集许可遗漏（1800+ 个）", 70, RED, ">"), ("许可错误标注", 50, RED, ">"),
       ("C4 token 已限制 AI 爬虫", 5, ORANGE, "≈ "), ("最关键高质量来源被限制", 25, ORANGE, ">")]
for k, (nm, v, col, pre) in enumerate(gov):
    yy = c + 6 + k * 28
    N(270, yy + 14, nm, INK, 11, "end")
    f.rect(280, yy + 2, v * 3.6, 16, col, "none", 0, 3, op=0.8)
    N(286 + v * 3.6, yy + 15, f"{pre}{v}%", col, 11, weight="bold")
N(60, c + 132, "溯源字段（URL、快照 ID、处理版本）是去污染审计、版权响应、删除请求的前提", MUTED, 10.5)
N(60, c + 152, "The Stack：「Am I in The Stack」查询 + opt-out；minimind：CC-BY-NC 不可商用", MUTED, 10.5)
TX = 700
vsep(TX - 20, c + 4, c + 170)
H(TX, c + 12, "消融口径与工具")
N(TX, c + 34, "FineWeb：1.8B × 28B token，挑信号单调、方差低的任务", INK, 10.5)
N(TX, c + 54, "DCLM：400M-1x → 7B-2x 赛道，验证排序可外推", INK, 10.5)
N(TX, c + 74, "单种子差异常在 0.5 点内 → 多种子", RED, 10.5, weight="bold")
N(TX, c + 94, "Datasheet ≈ 50 个问题；Dolma / FineWeb / DCLM 公开管线 + 消融", INK, 10.5)
N(TX, c + 114, "datatrove（CPU/Slurm）· NeMo-Curator（GPU）", MUTED, 10)
N(TX, c + 130, "Dolma（Rust）· Data-Juicer（算子库）", MUTED, 10)
N(TX, c + 152, "拿训练文本算 PPL 会高估效果", RED, 10.5, weight="bold")
y = y0 + H7 + 20

y = lineage_panel(f, y, "D2", "⑧")
finish(f, y, "D2", "账本：数学语料 14.7B → 120B，MATH 51.7% · 代码 3.3–4.3T · WRAP 提速 ≈ 3× · Nemotron-CC 1.9T 合成 / 6.3T · "
       "phi-1 HumanEval 50.6% · 175 → 52K 指令 · R1 80 万条 · w^{k}：0.5 / 0.25 / 0.03 · "
       f"坍缩 σ 替换 60 代 {sig['rep'][-1]:.2f} / 累积 {sig['acc'][-1]:.2f}（模拟）· MinHash 32×4、θ 0.6 · "
       "p^{300}：0.99 → 0.049，G=16 → 0.55 · 许可遗漏 > 70% · 长度桶、思考 token 分布、IPF 组样本数、召回中间轮为示意")

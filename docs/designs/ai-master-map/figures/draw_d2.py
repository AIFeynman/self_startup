"""D2 专项与合成数据。数字照抄 map.json（D.5–D.8）；w^k、p^T、IPF 截断份额用 Python 算；
数学召回中间轮次、长度桶分布、IPF 组样本数（600/250/100/40/10）、坍缩分布形状为示意，图上标出。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"
f, y = start("D2", "贯穿例子：给一个要会写代码、做数学、看图、读长文、当 agent 的模型备数据——找、造、清洗轨迹、管住来源")
y = system_panel(f, y, "D2")


def sep(yy):
    f.line(50, yy, 1150, yy, "#D5DAE1", 1, dash=True)


# ---------------- ② 专项数据 ----------------
H2 = 500
y0 = y
y = f.section(y, H2, "② 专项数据靠「找」：数学从种子迭代召回 ×8，代码按仓库依赖拼长序列，多语言逐语言定阈值", "D.5.1 · D.5.2 · D.5.3")
# 数学召回
f.text(60, y + 8, "数学：OpenWebMath 当种子 → fastText → 回 CC 召回，4 轮", 12.5, "start", "bold")
rounds = [14.7, 40, 75, 100, 120]
for k, v in enumerate(rounds):
    bx = 80 + k * 90
    h = v / 120 * 150
    f.rect(bx, y + 190 - h, 54, h, GREEN if k in (0, 4) else "#B7E1C2", "none", 0, 3)
    f.text(bx + 27, y + 184 - h, f"{v:g}B" if k in (0, 4) else "", 11, "middle", "bold", GREEN)
    f.text(bx + 27, y + 206, "种子" if k == 0 else f"第 {k} 轮", 10.5, "middle", color=MUTED)
    if k < 4:
        f.arrow(bx + 58, y + 196 - h / 2 - 20, bx + 86, y + 196 - h / 2 - 30, GREEN, 1.1)
f.text(60, y + 228, "保住 LaTeX 的抽取（14.7B）→ 召回 ≈ 120B；DeepSeekMath 7B MATH 51.7%（配 GRPO）", 11, "start", "bold", DARK)
f.text(60, y + 246, "中间 3 轮的量为示意；FineMath、MegaMath 继续「找 + 造」", 10.5, color=MUTED)
# 代码
CX = 560
f.line(CX - 20, y + 4, CX - 20, y + 250, "#D5DAE1", 1, dash=True)
f.text(CX, y + 8, "代码：同仓库文件按 import 依赖排序拼成一条", 12.5, "start", "bold")
files = [("utils.py", 0), ("models.py", 1), ("train.py", 2)]
for k, (nm, lvl) in enumerate(files):
    f.rect(CX + 10, y + 30 + k * 36, 100, 26, *KIND["ffn"], 1.2, 4)
    f.text(CX + 60, y + 47 + k * 36, nm, 10.5, "middle", "bold", BLUE)
f.curve(CX + 112, y + 79, CX + 112, y + 43, bend=-26, color=BLUE, sw=1.1)
f.curve(CX + 112, y + 115, CX + 112, y + 79, bend=-26, color=BLUE, sw=1.1)
f.text(CX + 150, y + 64, "import", 10, "start", color=BLUE)
xx = CX + 200
for k, (nm, w) in enumerate([("utils", 90), ("models", 120), ("train", 100)]):
    f.rect(xx, y + 70, w, 24, *KIND["ffn"], 1, 2)
    f.text(xx + w / 2, y + 86, nm, 10, "middle", "bold", BLUE)
    xx += w
f.text(CX + 200, y + 112, "→ 跨文件补全 + 天然长上下文（DeepSeek-Coder）", 10.5, "start", "bold", GREEN)
f.text(CX, y + 150, "The Stack v1 ≈ 3TB / 30 种语言 → v2 600+ 种（Software Heritage）", 11)
f.text(CX, y + 170, "StarCoder2 训 3.3–4.3T token；只留宽松许可 + opt-out", 11)
f.text(CX, y + 190, "fork、vendored 依赖多：近重复去重对代码的收益远大于网页", 10.5, color=MUTED)
# 多语言
sep(y + 262)
ly = y + 282
f.text(60, ly, "多语言：覆盖语言数（对数轴）", 12.5, "start", "bold")
langs = [("ROOTS（BLOOM）", 46), ("mC4", 101), ("CulturaX 6.3T", 167), ("MADLAD-400 审计", 419), ("FineWeb-2", 1000), ("GlotLID", 1600)]
for k, (nm, n) in enumerate(langs):
    yy = ly + 14 + k * 22
    f.text(200, yy + 13, nm, 11, "end")
    w = 300 * math.log10(n) / math.log10(1600)
    f.rect(210, yy + 2, w, 15, BLUE if k < 4 else GREEN, "none", 0, 3, op=0.8)
    f.text(216 + w, yy + 14, f"{n:,}" + ("+" if n >= 1000 else ""), 10.5, "start", "bold", BLUE if k < 4 else GREEN)
f.text(620, ly + 30, "MADLAD-400 人工审计：低资源子集「不是少，是错」", 11.5, "start", "bold", RED)
f.text(620, ly + 50, "错语言 + 伪语言垃圾页；马来语 / 印尼语互相误判", 10.5, color=MUTED)
f.text(620, ly + 80, "FineWeb-2：按语言自动定阈值 + 逐语言消融", 11.5, "start", "bold", GREEN)
f.text(620, ly + 110, "机器翻译补高质量英文 → 有「翻译腔」", 11, "start", color=MUTED)
y = y0 + H2 + 20

# ---------------- ③ 多模态与长文 ----------------
H3 = 370
y0 = y
y = f.section(y, H3, "③ 同一张图做七件事；长上下文按长度桶上采样，但短数据不能撤", "D.5.4 · D.5.5")
f.text(60, y + 8, "M4 七类任务 / 领域视觉数据：图不变，变的是要模型输出什么", 12.5, "start", "bold")
f.rect(70, y + 40, 120, 120, "#F3EEE7", "#8B6F47", 1.4, 6)
f.rect(86, y + 56, 60, 40, "#DCEBFA", BLUE, 1, 3)
f.rect(100, y + 110, 76, 30, "#FDEBD3", ORANGE, 1, 3)
f.text(130, y + 178, "<|image|> 占位", 10.5, "middle", "bold")
outs = [("alt-text", "一句短描述"), ("captioning", "稠密长描述"), ("grounding", "[86,56,146,96]（0–1000）"),
        ("OCR", "逐字转写"), ("视频理解", "文本 + 时间戳"), ("GUI 交互", "click(130, 125)"), ("visual coding", "<div>…</div> HTML")]
for k, (nm, o) in enumerate(outs):
    yy = y + 32 + k * 22
    f.line(192, y + 100, 300, yy + 8, "#C3C9D3", 0.8)
    f.text(306, yy + 12, nm, 11, "start", "bold", PURPLE)
    f.text(410, yy + 12, o, 10.5, "start", color=INK)
f.text(60, y + 200, "交错文档：OBELICS 141M 网页 / 353M 图；MINT-1T 1T token（含 PDF、ArXiv）", 11, "start", "bold", DARK)
f.text(60, y + 220, "坐标 0–1000 归一化是课程设定，M4 未公开格式", 10.5, color=MUTED)
# 长度桶
LX = 640
f.line(LX - 20, y + 4, LX - 20, y + 300, "#D5DAE1", 1, dash=True)
f.text(LX, y + 8, "长度桶上的 token 份额（示意）", 12.5, "start", "bold")
buckets = ["≤4K", "4–32K", "32–128K", "128–512K", "512K–1M"]
nat = [55, 28, 12, 4, 1]
up = [40, 24, 16, 11, 9]
for k, b in enumerate(buckets):
    bx = LX + 10 + k * 96
    for j, (vals, col) in enumerate([(nat, "#C3C9D3"), (up, GREEN)]):
        h = vals[k] * 2.6
        f.rect(bx + j * 30, y + 200 - h, 26, h, col, "none", 0, 2, op=0.9)
        f.text(bx + j * 30 + 13, y + 194 - h, f"{vals[k]}", 9.5, "middle", "bold", col if j else MUTED)
    f.text(bx + 28, y + 216, b, 10, "middle", color=MUTED)
f.text(LX + 10, y + 28, "灰 = 自然分布，绿 = 上采样后", 10.5, "start", color=MUTED)
f.text(LX, y + 242, "最有效的长数据：代码仓库、书（ProLong）", 11, "start", "bold", GREEN)
f.text(LX, y + 262, "只训长数据伤短上下文 → 短的必须留在混合里", 11, "start", "bold", RED)
f.text(LX, y + 282, "M4 Stage2 重调长度分布，让 1M 区间有足够 token", 10.5, color=MUTED)
f.line(50, y + 238, 600, y + 238, "#D5DAE1", 1, dash=True)
f.text(60, y + 262, "随手出的长文问答多数只读一小段 = 在长窗口里训短能力 → 要合成「必须读全」的题（见 ⑤）", 11, "start", "bold", RED)
f.text(60, y + 284, "minimind：少量长样本增量训练 + 推理时 YaRN；M4 每阶段重置优化器，YaRN 因子相对 24K 设定", 10.5, color=MUTED)
y = y0 + H3 + 20

# ---------------- ④ 合成：改写、教科书、指令、蒸馏 ----------------
H4 = 350
y0 = y
y = f.section(y, H4, "④ 合成数据四条路：改写真网页、写教科书、自举指令、拒绝采样；都要混真数据、都要验证", "D.6.1 · D.6.2 · D.6.3 · D.6.4")
cols = [("改写 Rephrasing", ORANGE), ("教科书式", BLUE), ("Self-Instruct 类", PURPLE), ("蒸馏 + 拒绝采样", GREEN)]
CW = 275
for c, (nm, col) in enumerate(cols):
    f.text(60 + c * CW, y + 8, nm, 12.5, "start", "bold", col)
    if c:
        f.line(60 + c * CW - 14, y, 60 + c * CW - 14, y + 280, "#D5DAE1", 1, dash=True)
# 改写
x = 60
f.rect(x, y + 24, 70, 70, "#FFFFFF", GRAY, 1, 4)
for k in range(5):
    f.rect(x + 6, y + 32 + k * 12, 58 * (0.5 + 0.1 * ((k * 3) % 5)), 5, "#C3C9D3", "none", 0, 2)
f.text(x + 35, y + 110, "杂乱网页", 10, "middle", color=MUTED)
for k, (lab, col) in enumerate([("维基风格", BLUE), ("问答风格", GREEN)]):
    f.arrow(x + 74, y + 59, x + 140, y + 36 + k * 44, col, 1.2)
    f.rect(x + 144, y + 24 + k * 44, 96, 30, *(KIND["ffn"] if k == 0 else KIND["idx"]), 1.2, 4)
    f.text(x + 192, y + 44 + k * 44, lab, 10.5, "middle", "bold", col)
f.text(x, y + 140, "WRAP：+ 原数据混合", 11, "start", "bold")
f.text(x, y + 160, "预训练提速 ≈ 3×", 13, "start", "bold", GREEN)
f.text(x, y + 180, "Pile 子集困惑度改善 > 10%", 10.5, color=MUTED)
f.text(x, y + 204, "Nemotron-CC：低档改写回收", 11, "start", "bold")
f.stacked(x, y + 214, 230, 18, [(4.4, "#C3C9D3", "真 4.4T"), (1.9, ORANGE, "合成 1.9T")], show_pct=False)
f.verdict(x, y + 252, False, "只用合成：多样性掉", 11)
f.text(x, y + 272, "改风格不改事实", 10.5, color=MUTED)
# 教科书
x = 60 + CW
f.text(x, y + 40, "phi-1 的训练数据", 11, "start", "bold")
f.stacked(x, y + 50, 200, 22, [(6, "#C3C9D3", "筛过的网页代码 6B"), (1, BLUE, "")], show_pct=False)
f.text(x + 206, y + 66, "合成 1B", 10.5, "start", "bold", BLUE)
f.text(x, y + 100, "1.3B 模型 HumanEval", 11, "start")
f.text(x, y + 124, "50.6%", 22, "start", "bold", GREEN)
f.text(x, y + 160, "Cosmopedia：Mixtral 写 ≈ 25B token", 11, "start", "bold")
f.text(x, y + 180, "3,000 万+ 篇教科书 / 博客 / 故事", 10.5, color=MUTED)
f.text(x, y + 204, "多样性靠种子组合：", 11, "start", "bold")
f.chain(x, y + 214, ["主题", "受众", "风格"], BLUE, 18, 10.5)
f.verdict(x, y + 266, False, "不控种子 → 大量雷同", 11)
# 指令
x = 60 + 2 * CW
f.text(x, y + 40, "175 条人工种子 → ≈ 52K 指令", 11, "start", "bold")
for k in range(175 // 25):
    f.rect(x + k * 6, y + 52, 5, 18, PURPLE, "none", 0, 1)
f.text(x + 46, y + 66, "175", 10, "start", "bold", PURPLE)
f.rect(x, y + 80, 230, 18, PURPLE, "none", 0, 2, op=0.75)
f.text(x + 115, y + 93, "52,000（×297）", 10.5, "middle", "bold", "#fff", halo=False)
f.text(x, y + 124, "Alpaca：text-davinci-003 照做 52K 条", 10.5, color=MUTED)
for k, (nm, s_) in enumerate([("Evol-Instruct", "深度 / 广度进化加难"), ("Magpie", "只给模板前缀，无种子"), ("Persona Hub", "≈ 10 亿 persona 做多样性")]):
    f.text(x, y + 152 + k * 22, nm, 11, "start", "bold", PURPLE)
    f.text(x + 96, y + 152 + k * 22, s_, 10.5)
f.verdict(x, y + 232, False, "受生成模型条款约束", 11)
f.text(x, y + 252, "minimind：qwen3-4b 合成 ≈ 10 万条 tool call", 10.5, color=MUTED)
# 蒸馏
x = 60 + 3 * CW
f.text(x, y + 40, "每题采 8 条，只留验证通过的", 11, "start", "bold")
ok = [1, 0, 1, 1, 0, 0, 1, 0]
for k, v in enumerate(ok):
    f.rect(x + k * 28, y + 52, 24, 40, *(KIND["idx"] if v else ("#FDE2E1", RED)), 1.2, 3)
    f.text(x + k * 28 + 12, y + 77, "✓" if v else "✗", 13, "middle", "bold", GREEN if v else RED)
f.text(x, y + 112, "STaR 自举；Llama 3 后训练大规模用", 10.5, color=MUTED)
f.text(x, y + 140, "DeepSeek-R1 蒸馏数据 ≈ 80 万条", 11, "start", "bold")
f.stacked(x, y + 150, 170, 20, [(60, GREEN, "推理 60 万"), (20, "#C3C9D3", "")], show_pct=False)
f.text(x + 176, y + 165, "非推理 20 万", 10, "start", color=MUTED)
f.text(x, y + 196, "蒸馏小模型 > 小模型直接 RL", 11, "start", "bold", GREEN)
f.verdict(x, y + 222, False, "无验证：错误推理链被当真学", 11)
f.text(x, y + 242, "可验证用程序判，开放任务用 rubric", 10.5, color=MUTED)
y = y0 + H4 + 20

# ---------------- ⑤ 可验证合成 + 坍缩 ----------------
H5 = 380
y0 = y
y = f.section(y, H5, "⑤ 程序算答案、LLM 只写题面、弱解题器做不出才收；合成要累积真数据，否则尾部先丢", "D.6.5 · D.6.6")
f.text(60, y + 8, "M4 长上下文合成 loop（每轮挂一跳）", 12.5, "start", "bold")
steps = [("上一轮答案", "gray"), ("+ 原子操作", "purple"), ("程序算答案", "idx"), ("LLM 写成题面", "attn"), ("弱解题器试做", "ffn")]
for k, (nm, kd) in enumerate(steps):
    bx = 60 + k * 120
    f.rect(bx, y + 26, 104, 34, *KIND[kd], 1.3, 6)
    f.text(bx + 52, y + 48, nm, 11, "middle", "bold")
    if k < 4:
        f.arrow(bx + 106, y + 43, bx + 118, y + 43, INK, 1.2)
f.curve(600 + 4, y + 62, 60 + 52, y + 62, bend=-30, color=GREEN, sw=1.3)
f.text(352, y + 94, "做对了 → 再加一跳", 11, "middle", "bold", GREEN)
f.arrow(648, y + 43, 700, y + 43, RED, 1.3)
f.text(706, y + 48, "做不出 → 收下", 11.5, "start", "bold", RED)
f.text(60, y + 126, "三类原子：检索（证据 1 篇）· 聚合（数满足条件的全部文档）· 推理（2 篇事实做计算）；锚点必须唯一", 10.5, color=MUTED)
f.text(60, y + 146, "弱解题器只读前 w 比例文档，做对概率 ≈ w^{k}（k = 证据篇数）", 12, "start", "bold")
for k, (nm, kk) in enumerate([("检索 k = 1", 1), ("两篇推理 k = 2", 2), ("5 篇组合 k = 5", 5)]):
    yy = y + 160 + k * 26
    p = 0.5 ** kk
    f.text(170, yy + 14, nm, 11, "end")
    f.rect(180, yy + 2, 360 * p, 16, ORANGE, "none", 0, 3, op=0.85)
    f.text(186 + 360 * p, yy + 15, f"w = 0.5 → {p:.2f}", 11, "start", "bold", ORANGE)
f.text(60, y + 254, "w = 1 时全部可解 → 题目一定可验证；probe_frac 0.5 → 0.9 = 难度旋钮", 10.5, color=MUTED)
f.verdict(60, y + 278, False, "让 LLM 同时出题和给答案：多跳计数自己就数错，错标签被训进去", 11.5)
# 坍缩
RX = 760
f.line(RX - 20, y + 130, RX - 20, y + 300, "#D5DAE1", 1, dash=True)
f.text(RX, y + 146, "递归吃自己生成的数据（形状示意）", 12, "start", "bold")
for row, (nm, col, widths) in enumerate([("替换", RED, [60, 40, 24, 12]), ("累积", GREEN, [60, 56, 54, 54])]):
    yy = y + 196 + row * 70
    f.text(RX - 6, yy, nm, 11.5, "end", "bold", col)
    for g, w_ in enumerate(widths):
        cx = RX + 40 + g * 96
        d = " ".join(f"{'M' if i == 0 else 'L'}{cx + (i - 20) * 3:.1f} {yy + 14 - 40 * math.exp(-((i - 20) * 3 / (w_ / 2.2)) ** 2):.1f}" for i in range(41))
        f.path(d, col, 1.6)
        f.text(cx, yy + 28, f"第 {g} 代", 9.5, "middle", color=MUTED)
f.text(RX, y + 318, "Nature 2024：尾部先丢，方差收缩；累积真数据则误差有上界", 10.5, "start", color=MUTED)
y = y0 + H5 + 20

# ---------------- ⑥ 轨迹清洗 ----------------
H6 = 345
y0 = y
y = f.section(y, H6, "⑥ Agent 轨迹过五关；有缺陷的轮次不丢整条，只把那一轮的 loss 置 0、留在上下文里学纠错", "D.7.1 · D.7.2")
f.chain(60, y + 4, ["① 过滤：密钥整条丢 / 邮箱→<EMAIL> / 死循环", "② 精确 + MinHash 去重", "③ 13-gram 去污染", "④ 精修", "⑤ 重平衡"], BLUE, 18, 11)
f.text(60, y + 52, "一条 SWE 轨迹的 8 轮（灰 = 环境观测，蓝 = assistant；红 = 缺陷轮）", 12, "start", "bold")
turns = [("obs", 0), ("act", 0), ("obs", 0), ("act", 1), ("obs", 0), ("act", 0), ("obs", 0), ("act", 0)]
names = ["题面", "view src/", "目录", "edit：语法错", "SyntaxError", "改正 edit", "测试通过", "submit"]
for row, (nm, mode) in enumerate([("整条丢弃", "drop"), ("轮次 mask", "mask")]):
    yy = y + 76 + row * 70
    f.text(140, yy + 22, nm, 12, "end", "bold", RED if mode == "drop" else GREEN)
    for k, ((kind, bad), lab) in enumerate(zip(turns, names)):
        bx = 150 + k * 92
        if kind == "obs":
            fill, st = KIND["gray"]
        else:
            fill, st = KIND["ffn"]
        if mode == "drop":
            fill, st = "#F6F7F9", "#C3C9D3"
        if mode == "mask" and bad:
            fill, st = "#FDE2E1", RED
        f.rect(bx, yy, 86, 34, fill, st, 1.2, 4)
        f.text(bx + 43, yy + 22, lab, 10, "middle", "bold", MUTED if mode == "drop" else (RED if bad else INK))
        if kind == "act" and mode == "mask":
            f.text(bx + 43, yy + 50, "m = 0" if bad else "算 loss", 9.5, "middle", "bold", RED if bad else GREEN)
    if mode == "drop":
        f.line(150, yy + 17, 150 + 8 * 92 - 6, yy + 17, RED, 1.4)
f.text(900, y + 96, "整条丢：轨迹只剩 ≈ 1/4，纠错轮清零", 11, "start", "bold", RED)
f.text(900, y + 166, "mask：只扣 ≈ 2 成监督 token", 11, "start", "bold", GREEN)
f.text(900, y + 184, "纠错轮全保留", 11, "start", "bold", GREEN)
f.text(60, y + 236, "L = −Σ_{t} m_{u(t)}·log p(x_{t}|x_{<t}) / Σ_{t} m_{u(t)}：m = 0 的轮仍在 x_{<t} 里", 12, "start", "bold", DARK)
f.text(60, y + 258, "缺陷只看可验证信号：语法错被拒、命令不存在、无动作、与上一步相同（OpenHands 反复 view 同一目录）", 10.5, color=MUTED)
f.text(60, y + 278, "轨迹级重写：gpt-4o 常只调工具不写理由 → 只补写解释，动作原样保留；harness 不回显错误时 mask 救不了", 10.5, color=MUTED)
y = y0 + H6 + 20

# ---------------- ⑦ 环境、长程、harness、重平衡 ----------------
H7 = 370
y0 = y
y = f.section(y, H7, "⑦ 环境按三轴相乘、每步可靠度决定 RL 能否采到正样本、轨迹渲染成多种 harness、份额按 n^{α} 配平", "D.7.3 · D.7.4 · D.7.5 · D.7.6")
# 三轴
f.text(60, y + 8, "N = |T|·|F|·|O| = 3×3×3 = 27", 12, "start", "bold")
for i in range(3):
    for j in range(3):
        for k in range(3):
            ox, oy = 90 + i * 26 + k * 12, y + 110 - j * 26 - k * 12
            f.rect(ox, oy, 24, 24, ["#DCEBFA", "#DFF3E4", "#FDEBD3"][i], ["#3F86CC", "#3E9A5C", "#E0893A"][k], 1, 2)
f.text(130, y + 160, "任务 × 文件系统 × OS", 10.5, "middle", color=MUTED)
f.text(60, y + 182, "OS 轴要同步换包管理器、shell 方言", 10.5, "start", color=RED)
f.text(60, y + 200, "六垂直：Coding · Cowork · CUA", 10.5, color=MUTED)
f.text(60, y + 216, "Design · RSI · Cyber", 10.5, color=MUTED)
# 长程
LX = 300
f.line(LX - 16, y + 4, LX - 16, y + 230, "#D5DAE1", 1, dash=True)
f.text(LX, y + 8, "T = 300 步，G = 16 条 rollout", 12, "start", "bold")
for k, (p, col) in enumerate([(0.95, RED), (0.99, GREEN)]):
    q = p ** 300
    P = 1 - (1 - q) ** 16
    yy = y + 34 + k * 80
    f.text(LX, yy + 12, f"每步 p = {p}", 11.5, "start", "bold", col)
    for s_ in range(30):
        alive = p ** (s_ * 10)
        f.rect(LX + s_ * 9, yy + 20, 8, 18, col, "none", 0, 1, op=max(0.05, alive))
    f.text(LX, yy + 54, f"整条成功 q = {q:.2g}，组内有正样本 {P:.2g}", 10.5, "start", "bold", col)
f.text(LX, y + 200, "公开轨迹多 < 50 轮；轮数多的 resolved 率反而 0", 10.5, color=MUTED)
f.text(LX, y + 218, "专家长轨迹抬的是 p，不是步数", 10.5, "start", "bold", DARK)
# harness
HX = 600
f.line(HX - 16, y + 4, HX - 16, y + 230, "#D5DAE1", 1, dash=True)
f.text(HX, y + 8, "一条规范动作 → 多种 harness 协议", 12, "start", "bold")
f.rect(HX, y + 26, 160, 30, *KIND["purple"], 1.2, 4)
f.line(HX + 6, y + 56, HX + 6, y + 146, PURPLE, 0.9)
f.text(HX + 80, y + 46, "(thought, tool, args, obs)", 10, "middle", "bold", PURPLE)
for k, (nm, s_) in enumerate([("SWE-agent", "edit 12:14 按行号"), ("Claude Code", "Edit(old_string=…)"), ("Codex", "apply_patch")]):
    yy = y + 76 + k * 30
    f.line(HX + 6, yy + 10, HX + 16, yy + 10, PURPLE, 0.9)
    f.text(HX + 20, yy + 14, nm, 10.5, "start", "bold")
    f.text(HX + 104, yy + 14, s_, 10, "start", color=MUTED)
f.text(HX, y + 182, "effort 5 档在 harness 内部分位切", 10.5, "start", "bold", GREEN)
f.text(HX, y + 200, "全局切：OpenHands 全落 low、SWE-agent 全落 max", 10, "start", color=RED)
f.text(HX, y + 218, "代理特征用每轮平均思考 token", 10, "start", color=MUTED)
# IPF
IX = 900
f.line(IX - 16, y + 4, IX - 16, y + 230, "#D5DAE1", 1, dash=True)
f.text(IX, y + 8, "π_{g} ∝ n_{g}^{α}，权重 ≤ 10×", 12, "start", "bold")
n = [600, 250, 100, 40, 10]
N = sum(n)
cols5 = ["#8A94A6", BLUE, ORANGE, PURPLE, RED]
for r_, a in enumerate((1, 0.5, 0)):
    t = sum(x ** a for x in n)
    pi = [x ** a / t for x in n]
    w = [min(10, p * N / x) for p, x in zip(pi, n)]
    tot = sum(wi * x for wi, x in zip(w, n))
    sh = [wi * x / tot for wi, x in zip(w, n)]
    yy = y + 30 + r_ * 40
    f.text(IX, yy + 12, f"α = {a:g}" + ("（不动）" if a == 1 else ("（均分）" if a == 0 else "")), 10.5, "start", "bold")
    f.stacked(IX, yy + 16, 240, 14, [(v, c, "") for v, c in zip(sh, cols5)], show_pct=False)
    f.text(IX + 244, yy + 28, f"{sh[-1]:.2f}", 9.5, "start", "bold", RED)
f.text(IX, y + 160, "α = 0 时最小组撞 10× 截断", 10.5, "start", "bold", RED)
f.text(IX, y + 178, "份额只到 0.11（目标 0.2）", 10.5, "start", color=MUTED)
f.text(IX, y + 200, "多维用 IPF 轮流缩放各维", 10.5, "start", color=MUTED)
f.text(IX, y + 218, "组样本数 600/250/100/40/10 为示意", 9.5, "start", color=MUTED)
sep(y + 244)
f.text(60, y + 268, "M4 原文只说按 domain、harness、query 分布监控并重平衡；α = 0.5 是课程假设", 10.5, color=MUTED)
f.text(60, y + 290, "MID-04：T = 300 时 p 从 0.95 到 0.99，任务从「学不动」变成约一半题有学习信号", 11.5, "start", "bold", GREEN)
y = y0 + H7 + 20

# ---------------- ⑧ 治理 ----------------
H8 = 220
y0 = y
y = f.section(y, H8, "⑧ 治理：许可标注一半是错的，网页在收紧，所以每条数据要能追到来源、每个决策要有消融", "D.8.1 · D.8.2 · D.8.3 · D.8.4 · D.8.5")
gov = [("微调数据集许可遗漏（1800+ 个）", 70, RED), ("许可错误标注", 50, RED), ("C4 token 已限制 AI 爬虫", 5, ORANGE), ("最关键高质量来源被限制", 25, ORANGE)]
for k, (nm, v, col) in enumerate(gov):
    yy = y + 6 + k * 28
    f.text(270, yy + 14, nm, 11, "end")
    f.rect(280, yy + 2, v * 3.6, 16, col, "none", 0, 3, op=0.8)
    f.text(286 + v * 3.6, yy + 15, f"{'>' if k in (0, 1, 3) else '≈ '}{v}%", 11, "start", "bold", col)
f.text(60, y + 132, "溯源字段（URL、快照 ID、处理版本）= 去污染审计、版权响应、删除请求的前提；The Stack 提供 opt-out", 10.5, color=MUTED)
TX = 760
f.text(TX, y + 14, "消融口径", 12, "start", "bold")
f.text(TX, y + 36, "FineWeb：1.8B × 28B token", 11)
f.text(TX, y + 56, "DCLM：400M-1x → 7B-2x 赛道", 11)
f.text(TX, y + 76, "单种子差异常在 0.5 点内 → 多种子", 11, "start", "bold", RED)
f.text(TX, y + 104, "Datasheet ≈ 50 个问题", 11)
f.text(TX, y + 124, "工具：datatrove · NeMo-Curator（GPU）· Dolma · Data-Juicer", 10, color=MUTED)
f.text(60, y + 156, "minimind：CC-BY-NC 不可商用，发布前逐来源核对；拿训练文本算 PPL 会高估效果", 10.5, color=MUTED)
y = y0 + H8 + 20

# ---------------- ⑨ 对比 ----------------
rows9 = [("预训练达同等效果的速度", "只用原始网页", 1, "WRAP 改写 + 原数据", 3, "{:g}×"),
         ("轨迹保留的监督 token", "有缺陷整条丢", 25, "轮次 mask", 80, "{:g}%"),
         ("T = 300 组内有正样本概率", "p = 0.95", 3.3e-6, "专家轨迹 p = 0.99", 0.55, "{:.2g}"),
         ("数学网页语料（token）", "OpenWebMath 种子", 14.7, "迭代召回 4 轮", 120, "{:g}B"),
         ("有统一管线的语言数", "mC4", 101, "FineWeb-2", 1000, "{:g}")]
H9 = 92 + len(rows9) * 44
y0 = y
y = f.section(y, H9, "⑨ 经典 vs 新做法：同一指标一行（红 = 旧，绿 = 新；条长按行内最大值）", "D.6.1 · D.7.2 · D.7.4 · D.5.2 · D.5.3")
lab9 = {(4, 1): "1000+"}
for k_, (topic, a, va, b, vb, fmt) in enumerate(rows9):
    yy = y + 6 + k_ * 44
    f.text(60, yy + 26, topic, 11.5, "start", "bold")
    mx = max(va, vb)
    for j, (nm, v, c) in enumerate([(a, va, RED), (b, vb, GREEN)]):
        bx = 340 + j * 410
        f.text(bx, yy + 12, nm, 11, "start", "bold", c)
        f.rect(bx, yy + 18, max(2, 260 * v / mx), 14, c, "none", 0, 3, op=0.8)
        f.text(bx + max(2, 260 * v / mx) + 6, yy + 30, lab9.get((k_, j), fmt.format(v)), 11.5, "start", "bold", c)
f.text(60, y + 14 + len(rows9) * 44, "25% / 80% 由「只剩约四分之一」「只扣约两成」换算；3.3e-6 = 16 × 0.95^{300}；其余照抄材料", 10, color=MUTED)
y = y0 + H9 + 20

y = lineage_panel(f, y, "D2", "⑩")
finish(f, y, "D2", "账本：OpenWebMath 14.7B → 120B，MATH 51.7% · StarCoder2 3.3–4.3T · WRAP 提速 ≈ 3× · Nemotron-CC 1.9T 合成 / 6.3T · phi-1 HumanEval 50.6% · 52K 指令 · R1 80 万条 · w^{k}：0.5 / 0.25 / 0.03 · p^{300}：0.99 → 0.049 · 许可遗漏 > 70% · 长度桶、IPF 样本数、召回中间轮为示意")

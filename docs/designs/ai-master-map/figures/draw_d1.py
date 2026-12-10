"""D1 预训练数据管线（D.1–D.4）。数字照抄 map.json；LSH 候选概率、温度采样份额、DoReMi 乘性更新用 Python 现算；
各关相对成本、4 篇文档的打分、5 对文档的去重判定、领域自然 token 量与超额损失、RegMix 散点、示例页面元素为示意，图上标出。"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from mapgraph import graph_panel  # noqa: E402
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"
f, y = start("D1", "贯穿例子：一个 Common Crawl 网页从 WARC 走到训练窗口——每关砍掉什么、留下多少、按什么比例喂")
y = graph_panel(
    f, y, "D1", "① 图谱：数据从左往右流——先用便宜的闸按源和语言砍，再用贵的闸按质量和重复砍，最后定配比、拼窗口",
    lanes=[("采集 · 抽取", 0, 1), ("便宜的闸：源 · 语言 · 规则", 1, 2), ("贵的闸：质量打分", 2, 3), ("去重 · 去污染", 3, 4), ("配比 · 成窗", 4, 5)],
    pos={"D.1.1": (0, 0), "D.1.2": (0, 1), "D.1.3": (0, 2), "D.1.7": (0, 3),
         "D.1.5": (1, 0), "D.1.4": (1, 1), "D.2.1": (1, 2), "D.2.5": (1, 3),
         "D.2.2": (2, 1), "D.2.3": (2, 2), "D.2.4": (2, 3),
         "D.3.1": (3, 0), "D.3.2": (3, 1), "D.3.3": (3, 2), "D.3.4": (3, 3), "D.3.5": (3, 4),
         "D.4.1": (4, 0), "D.4.2": (4, 1), "D.4.3": (4, 2), "D.4.4": (4, 3), "D.4.5": (4, 4), "D.1.6": (4, 5)},
    edges=[("D.1.1", "D.1.2", "从 WARC 重抽", "use"), ("D.1.2", "D.1.3", "PDF 要版面与 OCR", "evo"),
           ("D.1.3", "D.1.7", "PDF 图文也清洗", "use"), ("D.1.1", "D.1.5", "先按源砍", "use"),
           ("D.1.4", "D.2.2", "分语言后算 PPL", "use"), ("D.1.4", "D.2.1", "阈值按语言定", "use"),
           ("D.2.1", "D.2.3", "补内容空洞", "solve"), ("D.2.2", "D.2.3", "生成式 → 判别式", "evo"),
           ("D.2.3", "D.2.4", "多维 / 目标导向", "evo"), ("D.3.1", "D.3.2", "补近重复漏报", "solve"),
           ("D.3.2", "D.3.3", "改写靠语义", "evo"), ("D.3.3", "D.2.4", "多样性选择", "use"),
           ("D.3.4", "D.4.4", "好数据回采样", "use"), ("D.4.1", "D.4.2", "代理模型自动学", "evo"),
           ("D.4.2", "D.4.3", "回归外推", "evo")],
    cols=5, rows=6, card_w=178, row_gap=58, ids="D.1–D.4 · 22 个知识点")


def N(x, yy, s, col=MUTED, size=10.5, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def hsep(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


def page(x, y_, w=92, h=104, nav=True, ad=True, body=6, dim=False, mark=None):
    f.rect(x, y_, w, h, "#FFFFFF", "#8A94A6", 1.1, 4)
    if nav:
        f.rect(x + 4, y_ + 4, w - 8, 10, "#C3C9D3", "none", 0, 2)
    if ad:
        f.rect(x + w - 30, y_ + 20, 26, 30, "#FDE2E1", RED, 0.8, 2)
    for k in range(body):
        lw = (w - 40 if ad and k < 3 else w - 12) * (0.75 if k == body - 1 else 1)
        f.rect(x + 6, y_ + 22 + k * 11, lw, 5, BLUE if not dim else "#C3C9D3", "none", 0, 2, op=0.7)
    if nav:
        f.rect(x + 4, y_ + h - 12, w - 8, 7, "#C3C9D3", "none", 0, 2)
    if mark:
        f.text(x + w / 2, y_ + h / 2 + 10, mark, 34, "middle", "bold", RED)


# ---------------- ② 管线：阶段列 × 属性行 ----------------
H2 = 665
y0 = y
y = f.section(y, H2, "② 一个网页过 8 关：先砍便宜的（源、语言、规则），再砍贵的（去重、分类器）；每关只管一类坏样本",
              "D.1.1–D.1.5 · D.2.1 · D.2.3 · D.2.5 · D.3.2")
X0, CW = 160, 124
stages = ["采集", "URL 过滤", "正文抽取", "语言识别", "启发式规则", "模糊去重", "质量分类器", "毒性 / PII"]
CP = color("D.1")
for i, nm in enumerate(stages):
    x0 = X0 + i * CW
    pts_ = [(x0 + 2, y), (x0 + CW - 10, y), (x0 + CW, y + 14), (x0 + CW - 10, y + 28), (x0 + 2, y + 28), (x0 + 12, y + 14)]
    f.out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts_)}" fill="{CP}" fill-opacity="{0.10 + 0.05 * i:.2f}" stroke="{CP}"/>')
    f.text(x0 + CW / 2 + 4, y + 19, nm, 11, "middle", "bold")
ROWS = [("图元", 40), ("砍掉什么", 170), ("单篇成本（示意）", 206), ("关键参数", 252), ("代表与数字", 286), ("坑", 320)]
for nm, dy in ROWS:
    N(X0 - 12, y + dy + 14, nm, INK, 11, "end", "bold")
    f.line(60, y + dy - 6, X0 + 8 * CW, y + dy - 6, "#EEF0F3", 0.8)
oy = y + 44
# 采集
x = X0 + 4
page(x + 12, oy, h=110)
# URL
x = X0 + CW + 4
for k, (dom, ok) in enumerate([("wikipedia.org", True), ("arxiv.org", True), ("casino-xx.biz", False), ("题库站点", False)]):
    yy = oy + 6 + k * 26
    f.rect(x + 2, yy, 112, 20, *(KIND["idx"] if ok else ("#FDE2E1", RED)), 1, 10)
    f.text(x + 58, yy + 14, ("↑ " if ok else "✗ ") + dom, 10, "middle", "bold", GREEN if ok else RED)
# 抽取
x = X0 + 2 * CW + 4
page(x + 2, oy, w=52, h=110, body=6)
f.arrow(x + 56, oy + 55, x + 66, oy + 55, INK, 1)
page(x + 68, oy, w=46, h=110, nav=False, ad=False, body=6)
# LID
x = X0 + 3 * CW + 4
for k, (lab, v, ok) in enumerate([("en", 0.92, True), ("混杂", 0.41, False)]):
    yy = oy + 14 + k * 40
    f.text(x, yy + 12, lab, 10.5, "start", "bold")
    f.rect(x + 28, yy, 84 * v, 18, GREEN if ok else RED, "none", 0, 3, op=0.85)
    f.text(x + 32 + 84 * v, yy + 32, f"{v}", 10, "end", "bold", GREEN if ok else RED)
f.line(x + 28 + 84 * 0.65, oy + 4, x + 28 + 84 * 0.65, oy + 100, RED, 1.2, dash=True)
f.text(x + 28 + 84 * 0.65, oy + 112, "阈值 0.65", 10, "middle", "bold", RED)
# 规则
x = X0 + 4 * CW + 4
for k, (lab, ok) in enumerate([("词数 50–10 万", True), ("符号/词 < 0.1", True), ("≥ 2 个停用词", True), ("90% 行是项目符号", False)]):
    f.text(x, oy + 20 + k * 26, ("✓ " if ok else "✗ ") + lab, 10, "start", "bold", GREEN if ok else RED)
# 去重
x = X0 + 5 * CW + 4
page(x + 4, oy + 4, w=70, h=84, body=5)
page(x + 34, oy + 18, w=70, h=84, body=5, dim=True, mark="✗")
# 分类器
x = X0 + 6 * CW + 4
for k in range(6):
    xx = x + 4 + k * 18
    f.rect(xx, oy + 30, 16, 40, *(KIND["idx"] if k >= 3 else ("#FDE2E1", RED)), 1, 2)
    f.text(xx + 8, oy + 56, str(k), 11, "middle", "bold", GREEN if k >= 3 else RED)
f.text(x + 58, oy + 20, "教育价值 0–5", 10, "middle", color=MUTED)
f.text(x + 58, oy + 90, "≥ 3 留下", 10.5, "middle", "bold", GREEN)
# PII
x = X0 + 7 * CW + 4
f.text(x, oy + 20, "a.li@mail.com", 10, "start", "bold", RED)
f.text(x, oy + 38, "→ <EMAIL>", 10.5, "start", "bold", GREEN)
f.text(x, oy + 64, "sk-…私钥", 10, "start", "bold", RED)
f.text(x, oy + 82, "→ 整条丢", 10.5, "start", "bold", RED)
for i in range(7):
    f.arrow(X0 + i * CW + CW - 6, oy + 55, X0 + (i + 1) * CW + 2, oy + 55, INK, 1)
cut = ["—（只决定来源）", "成人 / 赌博 / 垃圾站", "菜单 / 广告 / 模板", "错语言 / 多语混杂", "太短 / 符号多 / 模板页", "跨快照转载", "格式正常但空洞", "密钥 / 邮箱 / 毒性"]
cost = [0, 1, 3, 2, 2, 4, 5, 3]
par = ["WARC / WAT / WET", "UT1 ≈ 460 万域名", "WARC 重抽 > WET", "lid ≥ 0.65", "Gopher + C4 规则", "5-gram · 14×8", "分数 ≥ 3", "正则 + 分类器"]
rep = ["CC 每月一快照", "好域名 2–3 epoch", "trafilatura", "fastText lid.176", "每条 1.8B 消融", "MinHash-LSH", "FineWeb-Edu", "Jigsaw fastText"]
pit = ["单快照多样性差", "误杀医学、性教育", "公式 / 代码丢结构", "低资源要逐语言定", "花括号误杀代码", "跨 96 快照去重更差", "只取高分主题塌缩", "过度删伤毒性识别"]
for i in range(8):
    x = X0 + i * CW + 6
    N(x, y + 170 + 14, cut[i], RED if i else MUTED, 10, weight="bold")
    if cost[i]:
        f.rect(x, y + 206 + 2, 15 * cost[i], 14, ORANGE, "none", 0, 3, op=0.25 + 0.12 * cost[i])
    N(x + 15 * cost[i] + 4 if cost[i] else x, y + 206 + 14, ["", "很低", "低", "中", "高", "最高"][cost[i]] or "—", ORANGE, 9.5)
    N(x, y + 252 + 14, par[i], DARK, 10, weight="bold")
    N(x, y + 286 + 14, rep[i], INK, 10, weight="bold")
    N(x, y + 320 + 14, pit[i], RED, 9.5)
N(X0 + 6, y + 356, "成本 = 每篇的计算量：看 URL → fastText → 112 个哈希 → 嵌入分类器，越贵越往后放", MUTED, 10)
N(X0 + 6, y + 372, "PDF 另走抽取：Nougat / olmOCR / MinerU；M4 让所有文本管线都过图像四步（D.1.7）", MUTED, 10)
# 漏斗
fy = y + 400
hsep(fy - 12)
f.text(60, fy + 8, "最后剩多少（条长 = token 量，线性）", 12.5, "start", "bold")
funnel = [("DCLM-Pool", 240, "DCLM-Baseline（分类器前 ≈10%）", 4, "7B × 2.6T token → MMLU ≈ 64%"),
          ("FineWeb（96 快照）", 15, "FineWeb-Edu（分 ≥ 3）", 1.3, "MMLU / ARC 显著优于 FineWeb"),
          ("Nemotron-CC", 6.3, "其中合成改写回收", 1.9, "3 分类器分 20 档，低档改写不丢")]
for k, (a, va, b, vb, note) in enumerate(funnel):
    yy = fy + 24 + k * 56
    sc = 640 / 240 if k == 0 else 640 / 15
    f.text(60, yy + 13, a, 11.5, "start", "bold")
    f.rect(220, yy, va * sc, 16, "#C3C9D3", "none", 0, 3)
    f.text(226 + va * sc, yy + 13, f"{va:g}T", 11, "start", "bold", MUTED)
    f.rect(220, yy + 20, max(2, vb * sc), 16, GREEN, "none", 0, 3)
    f.text(226 + max(2, vb * sc), yy + 33, f"{vb:g}T  {b}", 11, "start", "bold", GREEN)
    f.text(1150, yy + 33, note, 10.5, "end", color=MUTED)
f.text(60, fy + 196, "第 1 行按 240T 缩放，第 2、3 行按 15T 缩放", 10, color=MUTED)
y = y0 + H2 + 20

# ---------------- ③ 质量打分 ----------------
H3 = 520
y0 = y
y = f.section(y, H3, "③ 同 4 篇文档、4 种打分：规则只抓格式，困惑度只问像不像维基，分类器问有没有用，DSIR 问像不像目标",
              "D.2.1 · D.2.2 · D.2.3 · D.2.4")
f.text(60, y + 8, "a. 每格 = 该方法给的分 + 留 / 删；红框 = 和「该不该留」不一致（4 篇文档与分数为示意）", 12, "start", "bold")
docs = [("维基式百科段", True, BLUE), ("论坛长讨论（有干货）", True, ORANGE), ("广告堆砌页", False, RED), ("口语问答（有干货）", True, PURPLE)]
meths = [("启发式规则", "符号/词 < 0.1 留", [0.02, 0.04, 0.18, 0.05], lambda v: v < 0.1, 0.25, "{:.2f}"),
         ("KenLM 困惑度", "PPL < 400 留", [120, 610, 380, 820], lambda v: v < 400, 900, "{:g}"),
         ("教育价值分类器", "分 ≥ 3 留", [4.1, 3.2, 0.6, 3.6], lambda v: v >= 3, 5, "{:g}"),
         ("DSIR 重要性权重", "w = p̂_{目标}/p̂_{原始}，按 w 抽", [2.4, 0.9, 0.2, 0.7], lambda v: v >= 0.5, 3, "{:g}")]
MX0, MCW = 330, 205
N(60, y + 44, "文档", INK, 11, weight="bold")
N(250, y + 44, "该不该留", INK, 11, "middle", "bold")
for j, (nm, rule, vals, keep, vmax, fmt) in enumerate(meths):
    x = MX0 + j * MCW
    N(x, y + 36, nm, INK, 11, weight="bold")
    N(x, y + 52, rule, MUTED, 9.5)
wrong = [0] * 4
for i, (dn, truth, col) in enumerate(docs):
    yy = y + 66 + i * 40
    N(60, yy + 20, dn, col, 10.5, weight="bold")
    N(250, yy + 20, "留" if truth else "删", GREEN if truth else RED, 11, "middle", "bold")
    for j, (nm, rule, vals, keep, vmax, fmt) in enumerate(meths):
        x = MX0 + j * MCW
        k_ = keep(vals[i])
        bad = k_ != truth
        wrong[j] += bad
        f.rect(x - 4, yy + 2, MCW - 14, 30, "#FFFFFF", RED if bad else "#E3E7ED", 2 if bad else 0.8, 5)
        f.rect(x + 2, yy + 9, 110 * min(vals[i] / vmax, 1), 16, GREEN if k_ else RED, "none", 0, 3, op=0.7)
        N(x + 118, yy + 22, fmt.format(vals[i]) + ("  留" if k_ else "  删"), GREEN if k_ else RED, 10.5, weight="bold")
for j in range(4):
    N(MX0 + j * MCW, y + 66 + 4 * 40 + 18, f"错 {wrong[j]} / 4", RED if wrong[j] else GREEN, 11, weight="bold")
N(60, y + 66 + 4 * 40 + 18, "DSIR 实际按 w 重采样，这里按 w ≥ 0.5 近似", MUTED, 9.5)
by = y + 270
hsep(by - 10)
f.text(60, by + 8, "b. 一步步改的是前者哪个弱点", 12, "start", "bold")
imp = [("规则 → 困惑度", "规则管不了「格式正常但内容空洞」→ 维基上训的 KenLM 打 PPL，CCNet 切 head / middle / tail", "代价：论坛、口语被删，文风变窄", ORANGE),
       ("困惑度 → 分类器", "只问像不像维基 → Llama-3-70B 标 45 万篇 0–5 分，蒸馏成小分类器跑全量", "FineWeb-Edu 1.3T，MMLU / ARC 显著优于 FineWeb", GREEN),
       ("分类器 → 正例选择", "DCLM：正例 = OpenHermes-2.5 + ELI5 高赞，fastText 二分类，留前约 10%", "4T；7B × 2.6T token MMLU ≈ 64%", GREEN),
       ("只取高分 → 分档回收", "只留高分会主题塌缩 → Nemotron-CC 3 个分类器分 20 档，低档合成改写", "6.3T（其中 1.9T 合成）", GREEN),
       ("阈值 → 目标导向", "DSIR 按 hashed n-gram 重要性重采样；QuRating 两两比 4 维；MATES 按对当前模型的影响", "价值取决于目标与训练阶段", PURPLE)]
for k, (nm, what, eff, col) in enumerate(imp):
    yy = by + 22 + k * 30
    f.rect(60, yy, 160, 22, col, "none", 0, 11, op=0.14)
    N(70, yy + 15, nm, col, 10.5, weight="bold")
    N(232, yy + 15, what, INK, 10.5)
    N(1140, yy + 15, eff, GREEN if col != ORANGE else RED, 10, "end", "bold")
y = y0 + H3 + 20

# ---------------- ④ 去重 ----------------
H4 = 690
y0 = y
y = f.section(y, H4, "④ 去重：同 5 对文档、4 种去重——哈希只抓逐字，MinHash 抓近重复，子串抓样板句，语义抓改写；都可能删过头",
              "D.3.1 · D.3.2 · D.3.3 · D.3.4 · D.1.7")
f.text(60, y + 8, "a. MinHash：两篇近重复网页 → 5-gram shingle 集合 → 签名", 12, "start", "bold")
f.text(60, y + 40, "A 的 shingle", 10.5, "start", "bold")
f.text(60, y + 66, "B 的 shingle", 10.5, "start", "bold")
for k in range(12):
    f.rect(140 + k * 22, y + 26, 20, 18, *(KIND["ffn"] if k != 6 else ("#FDE2E1", RED)), 1, 2)
    f.rect(140 + k * 22, y + 52, 20, 18, *(KIND["ffn"] if k != 10 else ("#FDE2E1", RED)), 1, 2)
f.text(140 + 12 * 22 + 10, y + 52, "J = 11/13 ≈ 0.85", 11.5, "start", "bold", BLUE)
f.text(60, y + 96, "Pr[min h(A) = min h(B)] = J；K = 112 个哈希，标准差 √(J(1−J)/K)", 10.5, color=MUTED)
f.text(60, y + 124, "签名 112 格 → 14 段 × 8 行：任一段 8 行全等 → 候选对", 11.5, "start", "bold")
for bnd in range(14):
    for r_ in range(8):
        same = bnd in (0, 3, 4, 7, 9, 12) or r_ != 3
        f.rect(60 + bnd * 30, y + 136 + r_ * 9, 26, 8, BLUE if same else RED, "none", 0, 1, op=0.75 if same else 0.9)
    if bnd in (0, 3, 4, 7, 9, 12):
        f.rect(59 + bnd * 30, y + 135, 28, 74, "none", GREEN, 1.6, 2)
f.text(60, y + 228, "绿框 = 8 行全等的段（命中一段就进候选），红 = 有一行不同", 10.5, color=MUTED)
SX, SY, SW, SH = 640, y + 20, 360, 200
f.text(SX - 30, y + 8, "b. 同一坐标系：三组 (b, r) 的候选概率曲线", 12, "start", "bold")
f.rect(SX, SY + 14, SW, SH - 14, "#FFFFFF", "#C3C9D3", 1)
for v_ in (0, 0.5, 1):
    f.text(SX - 6, SY + 14 + (SH - 14) * (1 - v_) + 4, f"{v_:g}", 9.5, "end", color=MUTED)
    f.text(SX + SW * v_, SY + SH + 14, f"{v_:g}", 9.5, "middle", color=MUTED)
f.text(SX + SW / 2, SY + SH + 30, "两篇的 Jaccard s；纵轴 = 成为候选的概率 1−(1−s^{r})^{b}", 10, "middle", color=MUTED)
for (b, r, col, lab) in [(14, 8, BLUE, "FineWeb 14×8"), (32, 4, GREEN, "32×4"), (16, 8, RED, "16×8")]:
    d = " ".join(f"{'M' if i == 0 else 'L'}{SX + SW * i / 100:.1f} {SY + 14 + (SH - 14) * (1 - (1 - (1 - (i / 100) ** r) ** b)):.1f}" for i in range(101))
    f.path(d, col, 2)
    knee = (1 / b) ** (1 / r)
    if b == 32:
        f.text(SX + SW * 0.06, SY + 40, f"{lab} 拐点 {knee:.2f}", 10.5, "start", "bold", col)
    else:
        f.text(SX + SW - 6, SY + SH * (0.72 if b == 14 else 0.84), f"{lab} 拐点 {knee:.2f}", 10.5, "end", "bold", col)
f.line(SX + SW * 0.6, SY + 14, SX + SW * 0.6, SY + SH, ORANGE, 1, dash=True)
f.text(SX + SW * 0.6 + 4, SY + SH - 8, "阈值 0.6", 10, "start", "bold", ORANGE)
p32 = 1 - (1 - 0.6 ** 4) ** 32
p16 = 1 - (1 - 0.6 ** 8) ** 16
f.text(SX + SW + 10, SY + 34, "J = 0.6 时：", 11, "start", "bold")
f.text(SX + SW + 10, SY + 54, f"32×4 → {p32:.2f}", 11, "start", "bold", GREEN)
f.text(SX + SW + 10, SY + 74, f"16×8 → {p16:.2f}", 11, "start", "bold", RED)
f.text(SX + SW + 10, SY + 94, "（轨迹去重）", 10, "start", color=MUTED)
# c. 同 5 对文档
cy = y + 272
hsep(cy - 10)
f.text(60, cy + 8, "c. 同 5 对文档 × 4 种去重（示意）：✓ 抓到该删的 · – 漏掉 · ✗ 删了不该删的", 12, "start", "bold")
pairs = [("整页转载（逐字相同）", "该删"), ("换了导航 / 时间戳的近重复，J ≈ 0.85", "该删"),
         ("两篇不同文章共享一句 61 词样板", "只删样板句"), ("改写 / 翻译副本，J ≈ 0.05、余弦 0.93", "该删"),
         ("同一题的两种解法，题面占 shingle 大半", "都该留")]
dm = [("文档哈希", "✓––––"), ("MinHash-LSH", "✓✓–– ✗"), ("后缀数组子串 ≥ 50 token", "✓✓✓––"), ("SemDeDup 余弦 ≥ 阈值", "✓✓–✓✗")]
dm = [(n, s_.replace(" ", "")) for n, s_ in dm]
DX0, DCW = 470, 170
for j, (nm, _) in enumerate(dm):
    N(DX0 + j * DCW + 60, cy + 32, nm, INK, 10.5, "middle", "bold")
for i, (pn, truth) in enumerate(pairs):
    yy = cy + 42 + i * 28
    N(60, yy + 16, pn, INK, 10.5)
    N(400, yy + 16, truth, GREEN if "留" in truth else DARK, 10, "middle", "bold")
    for j, (nm, marks) in enumerate(dm):
        m = marks[i]
        colm = {"✓": GREEN, "–": GRAY, "✗": RED}[m]
        f.rect(DX0 + j * DCW + 20, yy + 2, 80, 22, colm, "none", 0, 4, op=0.15)
        N(DX0 + j * DCW + 60, yy + 18, m, colm, 13, "middle", "bold")
N(60, cy + 42 + 5 * 28 + 14, "第 3 行子串去重删的是那句样板而不是整篇；第 5 行的解法：shingle 只取解答部分，不把题面算进去（M4 轨迹去重）", MUTED, 10)
# d. 数字
ny = cy + 220
hsep(ny - 10)
f.text(60, ny + 8, "d. 每种的效果数字", 12, "start", "bold")
items = [("后缀数组子串", "C4 一句 61 词重复 6 万+ 次；去重后逐字背诵降到 ≈ 1/10", BLUE),
         ("SemDeDup / D4", "LAION 删 ≈ 50%，几乎不掉点、训练快 ≈ 2×；D4 在 OPT 规模再 +20% 效率", PURPLE),
         ("图片 pHash（M4）", "32×32 DCT → 64 位，汉明 ≤ 12 判重；MD5 查全 10/30 ≈ 0.33，d_{max} 改 6 掉到 ≈ 0.5", ORANGE)]
for k, (a, b, col) in enumerate(items):
    yy = ny + 30 + k * 22
    f.text(60, yy, a, 11, "start", "bold", col)
    f.text(200, yy, b, 10.5)
RX0 = 800
f.text(RX0, ny + 8, "e. 去重别过头：同一份好数据重复几轮还值多少", 11.5, "start", "bold")
for k in range(1, 21):
    v = 1.0 if k <= 4 else max(0.02, 1 - math.log(k / 4) / math.log(4))
    xx = RX0 + (k - 1) * 16
    f.rect(xx, ny + 76 - 50 * v, 12, 50 * v, GREEN if k <= 4 else (ORANGE if k < 16 else RED), "none", 0, 2, op=0.8)
    if k in (1, 4, 16, 20):
        f.text(xx + 6, ny + 90, f"{k}", 9.5, "middle", color=MUTED)
f.text(RX0, ny + 106, "≤ 4 轮 ≈ 新数据，≥ 16 轮几乎没价值（形状示意）", 10, color=MUTED)
f.text(RX0, ny + 122, "FineWeb：逐快照去重 > 跨 96 快照全局去重", 10, "start", "bold", DARK)
y = y0 + H4 + 20

# ---------------- ⑤ 去污染 ----------------
H5 = 250
y0 = y
y = f.section(y, H5, "⑤ 去污染：「命中任意 1 个 13-gram」会被样板行误报；改成「覆盖题目 ≥ 20% 的 13-gram」并对题面和答案都建索引", "D.3.5")
f.text(60, y + 8, "一道 SWE-bench Lite 题的 13-gram（20 个格子）被三条训练样本命中多少", 12.5, "start", "bold")
cases = [("真实轨迹（含 Traceback 样板）", {3}, "命中 1 个 = 5%", "GPT-3 口径：判污染 ✗ 误报", "覆盖率口径：放行 ✓"),
         ("注入：题面泄漏", set(range(20)), "覆盖 1.0", "两种口径都抓到", ""),
         ("注入：答案 patch 泄漏", set(), "题面索引 0%", "只查题面 → 漏检", "答案索引覆盖 1.0 ✓")]
for k, (nm, hit, a, b, c) in enumerate(cases):
    yy = y + 30 + k * 40
    f.text(270, yy + 14, nm, 11, "end", "bold")
    for j in range(20):
        f.rect(280 + j * 16, yy, 14, 18, RED if j in hit else "#FFFFFF", "#C3C9D3", 0.8, 2, op=0.8)
    f.text(610, yy + 14, a, 11, "start", "bold", RED if hit else MUTED)
    f.text(720, yy + 14, b, 11, "start", "bold", RED if "✗" in b or "漏" in b else GREEN)
    if c:
        f.text(960, yy + 14, c, 11, "start", "bold", GREEN)
f.text(60, y + 156, "cov(x, q) = |G_{13}(x) ∩ G_{13}(q)| / |G_{13}(q)|，≥ 0.2 判污染", 11.5, "start", "bold", DARK)
f.text(620, y + 156, "n-gram 用 64 位哈希：32 位会撞出上百个假命中", 10.5, "start", color=MUTED)
f.text(60, y + 178, "改写 / 翻译泄漏 n-gram 抓不到：13B 能虚高到接近 GPT-4 → 嵌入 + LLM 判别；再加 canary 与时间切分", 10.5, color=MUTED)
y = y0 + H5 + 20


# ---------------- ⑥ 配比 ----------------
H6 = 830
y0 = y
y = f.section(y, H6, "⑥ 配比：同 6 个领域，人工定、温度采样、DoReMi、退火换料给出的权重放在一起比；先拼窗口，再定比例",
              "D.1.6 · D.4.1–D.4.5")
f.text(60, y + 8, "a. 格式化：3 篇文档进 2,048 窗口（示意长度）", 12, "start", "bold")
sc = 0.2
docsp = [("A", 900, KIND["ffn"]), ("B", 700, KIND["attn"]), ("C", 448, KIND["idx"])]
for k, (nm, n, kd) in enumerate(docsp):
    yy = y + 22 + k * 20
    f.rect(60, yy, n * sc, 16, *kd, 1, 2)
    f.rect(60 + n * sc, yy, (2048 - n) * sc, 16, "#F1F2F4", "#C3C9D3", 0.6, 2)
    f.text(64, yy + 12, nm, 10, "start", "bold")
f.text(60 + 2048 * sc + 6, y + 50, f"padding：浪费 {3 * 2048 - 2048:,} 格", 10.5, "start", "bold", RED)
yy = y + 90
x = 60
for nm, n, kd in docsp:
    f.rect(x, yy, n * sc, 16, *kd, 1, 2)
    f.text(x + 4, yy + 12, nm, 10, "start", "bold")
    x += n * sc
    f.rect(x - 4, yy, 4, 16, RED, "none")
f.text(60 + 2048 * sc + 6, yy + 12, "packing：0 浪费，红 = EOS", 10.5, "start", "bold", GREEN)
MX, MYY, MS = 60 + 2048 * sc + 200, y + 18, 90
f.rect(MX, MYY, MS, MS, "#FFFFFF", "#8A94A6", 1)
acc = 0
for nm, n, kd in docsp:
    a0, a1 = acc / 2048 * MS, (acc + n) / 2048 * MS
    f.path(f"M{MX + a0:.1f} {MYY + a0:.1f} L{MX + a0:.1f} {MYY + a1:.1f} L{MX + a1:.1f} {MYY + a1:.1f} Z", kd[1], 0.6, kd[1])
    acc += n
f.text(MX + MS + 8, MYY + 40, "文档内掩码", 10.5, "start", "bold")
f.text(MX + MS + 8, MYY + 56, "不跨文档串味（Llama 3）", 10, "start", color=MUTED)
f.text(MX + MS + 8, MYY + 72, "max_seq_len 128 截断飙升，1024 padding 多", 10, "start", color=MUTED)

# b. 同一坐标系：领域权重
wy = y + 136
hsep(wy - 10)
f.text(60, wy + 8, "b. 同 6 个领域的权重：每种方法一行（自然量、超额损失、退火配比为示意；温度、DoReMi 按公式现算）", 12, "start", "bold")
DOM = ["网页", "代码", "书", "维基", "论文", "问答"]
DCOL = ["#8A94A6", BLUE, PURPLE, ORANGE, RED, GREEN]
nat = [85, 7, 3, 1, 2, 2]
llama = [82, 4.5, 4.5, 4.5, 2.5, 2]
tot = sum(v ** 0.3 for v in nat)
temp = [v ** 0.3 / tot * 100 for v in nat]
ex = [0.05, 0.30, 0.12, 0.03, 0.25, 0.10]
w = [v / 100 for v in nat]
for _ in range(3):
    w = [a * math.exp(2 * e) for a, e in zip(w, ex)]
    s_ = sum(w)
    w = [a / s_ for a in w]
dore = [a * 100 for a in w]
anneal = [40, 25, 5, 5, 20, 5]
rows_w = [("自然 token 量", nat, "网页占绝对大头"), ("Llama 1 人工", llama, "CC 67% + C4 15% 并入网页"),
          ("温度 α = 0.3", temp, "p ∝ n^{α}：小领域被抬高"), ("DoReMi 3 步", dore, "α ← α·exp(η·超额损失)，η = 2"),
          ("退火期换料", anneal, "代码 / 数学上采样")]
for k, (nm, vals, note) in enumerate(rows_w):
    yy = wy + 26 + k * 32
    f.text(170, yy + 16, nm, 11, "end", "bold")
    tot_ = sum(vals)
    f.stacked(180, yy + 2, 600, 22, [(v / tot_, c, f"{v / tot_ * 100:.0f}%" if v / tot_ > 0.05 else "") for v, c in zip(vals, DCOL)], show_pct=False)
    f.text(796, yy + 18, note, 10, "start", "normal", MUTED)
for j, (dn, c) in enumerate(zip(DOM, DCOL)):
    f.rect(180 + j * 70, wy + 196, 12, 12, c, "none", 0, 2)
    f.text(196 + j * 70, wy + 206, dn, 10, "start", "bold", c)
f.text(620, wy + 206, "DoReMi 超额损失（示意）：网页 0.05、代码 0.30、论文 0.25", 10, "start", "normal", MUTED)

# c. 温度曲线 + d. 自动配比
cy = wy + 232
hsep(cy - 10)
f.text(60, cy + 8, "c. 多语言温度采样 p_{l} ∝ n_{l}^{α}：α 从 1 降到 0.1，四种语言份额怎么变（语言量示意，现算）", 12, "start", "bold")
langs = {"en": 1000, "zh": 200, "ja": 50, "sw": 2}
LX0, LX1, LY0, LY1 = 110, 560, cy + 30, cy + 190
f.rect(LX0, LY0, LX1 - LX0, LY1 - LY0, "#FFFFFF", "#C3C9D3", 1)
al_ = [1 - 0.9 * i / 45 for i in range(46)]
lxa = lambda a: LX0 + (1 - a) / 0.9 * (LX1 - LX0)  # noqa: E731
lya = lambda p: LY1 - p * (LY1 - LY0)  # noqa: E731
for v in (0, 0.25, 0.5, 0.75, 1):
    f.text(LX0 - 6, lya(v) + 4, f"{v * 100:.0f}%", 9.5, "end", "normal", MUTED)
for a in (1, 0.5, 0.3, 0.1):
    f.text(lxa(a), LY1 + 14, f"α = {a:g}", 9.5, "middle", "normal", MUTED)
for a, lab in ((0.3, "mT5"), (0.5, "M4 轨迹重平衡")):
    f.line(lxa(a), LY0, lxa(a), LY1, DARK, 1, dash=True)
    f.text(lxa(a) + 4, LY0 + 12, lab, 9.5, "start", "bold", DARK)
for (ln, n), c in zip(langs.items(), ["#8A94A6", BLUE, ORANGE, RED]):
    pts = []
    for a in al_:
        t_ = sum(v ** a for v in langs.values())
        pts.append((lxa(a), lya(n ** a / t_)))
    f.path("M" + " L".join(f"{p:.1f} {q:.1f}" for p, q in pts), c, 2)
    t3 = sum(v ** 0.3 for v in langs.values())
    t1 = sum(langs.values())
    lab_y = {"en": 0.36, "zh": 0.27, "ja": 0.18, "sw": 0.09}[ln]
    f.text(LX1 + 6, lya(lab_y) + 4, f"{ln} {n / t1 * 100:.1f}% → {n ** 0.3 / t3 * 100:.1f}%（α 0.3）", 9.5, "start", "bold", c)
f.text(60, LY1 + 34, "UniMax：均匀分预算再给每种语言封 epoch 上限（umT5 上优于温度采样）；语言太多会「多语言诅咒」", 10, "start", "normal", MUTED)
random.seed(1)
SX, SY = 900, cy + 40
f.text(800, cy + 8 + 26, "d. RegMix：512 个 1M 小模型 × 1B token", 10.5, "start", "bold")
f.rect(SX, SY + 20, 220, 100, "#FFFFFF", "#C3C9D3", 1)
for _ in range(60):
    r_ = random.random()
    l_ = 0.3 + 1.2 * (r_ - 0.62) ** 2 + random.uniform(-0.05, 0.05)
    f.dot(SX + 10 + r_ * 200, SY + 120 - l_ * 120 + 20, 2, "#C3C9D3", "#8A94A6", 0.6)
f.path(" ".join(f"{'M' if i == 0 else 'L'}{SX + 10 + i * 2:.1f} {SY + 140 - (0.3 + 1.2 * (i / 100 - 0.62) ** 2) * 120:.1f}" for i in range(101)), GREEN, 1.8)
f.text(SX + 10 + 0.62 * 200, SY + 140 - 0.3 * 120 - 8, "★ 预测最优", 10, "middle", "bold", GREEN)
f.text(SX + 110, SY + 134, "CC 占比 → 验证 loss（散点示意）", 9.5, "middle", color=MUTED)
f.text(800, SY + 150, "回归 → 1B × 25B 胜人工与 DoReMi", 10, "start", "bold", GREEN)
f.text(800, SY + 166, "CC 比例与下游相关性高于 Wikipedia", 10, "start", color=MUTED)

# e. 改进链
ey = cy + 262
hsep(ey - 10)
f.text(60, ey + 8, "e. 配比方法一步步改了什么", 12, "start", "bold")
imp = [("人工 + 小模型消融", "Llama 1 定比例；FineWeb 每改一次用 1.8B × 28B token 消融", "规模太小可能在噪声内", RED),
       ("→ DoReMi", "280M 代理模型盯「超额损失最大」的领域加权，权重给 8B 用", "few-shot +6.5 点，步数少 2.6×", BLUE),
       ("→ RegMix / Mixing Laws", "大量小实验拟合「配比 → loss」再外推", "≈ 默认配比多训 48% 步", GREEN),
       ("→ 阶段式退火", "稳定期广撒网，末期上采样代码 / 数学（WSD 降 lr 段）", "Llama 3 8B GSM8K +24.0%、MATH +6.4%", GREEN)]
for k, (nm, what, eff, col) in enumerate(imp):
    yy = ey + 22 + k * 30
    f.rect(60, yy, 180, 22, col, "none", 0, 11, op=0.14)
    N(70, yy + 15, nm, col, 10.5, weight="bold")
    N(252, yy + 15, what, INK, 10.5)
    N(1140, yy + 15, eff, GREEN if col != RED else RED, 10, "end", "bold")
y = y0 + H6 + 20

y = lineage_panel(f, y, "D1", "⑦")
finish(f, y, "D1", "账本：FineWeb 96 快照约 15T → Edu 1.3T · DCLM-Pool 240T → Baseline 4T · Nemotron-CC 6.3T（1.9T 合成）· LID 阈值 0.65 · "
       "UT1 约 460 万域名 · MinHash 112 = 14 × 8，拐点 0.72；J = 0.6 时 0.99 对 0.24 · 去污染覆盖率 ≥ 0.2 · Llama 1 CC 67% · mT5 α = 0.3 · "
       "DoReMi +6.5 点、2.6 倍 · 退火 GSM8K +24.0% · 示意：各关成本、4 篇文档分数、5 对文档判定、领域自然量与超额损失、语言量、散点")

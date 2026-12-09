"""D1 预训练数据管线。数字照抄 map.json（D.1–D.4）；LSH 候选概率、温度采样份额用 Python 算；
语言 token 量（1000B/200B/50B/2B）、RegMix 散点、示例页面元素为示意，图上标出。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"
f, y = start("D1", "贯穿例子：一个 Common Crawl 网页从 WARC 走到训练窗口——每关砍掉什么、留下多少、按什么比例喂")
y = system_panel(f, y, "D1")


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


# ---------------- ② 管线 ----------------
H2 = 480
y0 = y
y = f.section(y, H2, "② 一个网页过 8 关：先砍便宜的（URL、语言），再砍贵的（去重、分类器）", "D.1.1 · D.1.2 · D.1.3 · D.1.4 · D.1.5 · D.2.1 · D.2.3 · D.2.5 · D.3.2")
CW = 137
stages = ["① 采集 WARC", "② URL 过滤", "③ 正文抽取", "④ 语言识别", "⑤ 启发式规则", "⑥ 模糊去重", "⑦ 质量分类器", "⑧ 毒性 / PII"]
for i, nm in enumerate(stages):
    x = 56 + i * CW
    f.text(x + 58, y + 10, nm, 12, "middle", "bold")
    if i < 7:
        f.arrow(x + 118, y + 80, x + CW - 4, y + 80, INK, 1.2)
oy = y + 24
# 1 采集
x = 56
page(x + 12, oy)
f.text(x + 58, oy + 124, "CC 每月一快照", 10.5, "middle", "bold")
f.text(x + 58, oy + 140, "WARC 原始 HTML", 10, "middle", color=MUTED)
f.text(x + 58, oy + 154, "WAT 元数据 · WET 纯文本", 10, "middle", color=MUTED)
# 2 URL
x = 56 + CW
for k, (dom, ok) in enumerate([("wikipedia.org", True), ("arxiv.org", True), ("casino-xx.biz", False), ("题库站点", False)]):
    yy = oy + 6 + k * 26
    f.rect(x + 4, yy, 112, 20, *(KIND["idx"] if ok else ("#FDE2E1", RED)), 1, 10)
    f.text(x + 60, yy + 14, ("↑ " if ok else "✗ ") + dom, 10, "middle", "bold", GREEN if ok else RED)
f.text(x + 58, oy + 124, "UT1 黑名单 ≈ 460 万域名", 10.5, "middle", "bold")
f.text(x + 58, oy + 140, "好域名上采样 2–3 epoch", 10, "middle", color=MUTED)
f.text(x + 58, oy + 154, "评测题库域名先屏蔽", 10, "middle", color=MUTED)
# 3 抽取
x = 56 + 2 * CW
page(x + 12, oy, nav=False, ad=False)
f.text(x + 58, oy + 124, "trafilatura / resiliparse", 10.5, "middle", "bold")
f.text(x + 58, oy + 140, "从 WARC 重抽 > 直接用 WET", 10, "middle", color=GREEN)
f.text(x + 58, oy + 154, "PDF：Nougat / MinerU", 10, "middle", color=MUTED)
# 4 LID
x = 56 + 3 * CW
for k, (lab, v, ok) in enumerate([("en", 0.92, True), ("混杂", 0.41, False)]):
    yy = oy + 14 + k * 40
    f.text(x + 4, yy + 12, lab, 10.5, "start", "bold")
    f.rect(x + 30, yy, 86 * v, 18, GREEN if ok else RED, "none", 0, 3, op=0.85)
    f.text(x + 34 + 86 * v, yy + 32, f"{v}", 10, "end", "bold", GREEN if ok else RED)
f.line(x + 30 + 86 * 0.65, oy + 4, x + 30 + 86 * 0.65, oy + 100, RED, 1.2, dash=True)
f.text(x + 30 + 86 * 0.65, oy + 112, "阈值 0.65", 10, "middle", "bold", RED)
f.text(x + 58, oy + 124, "fastText lid.176", 10.5, "middle", "bold")
f.text(x + 58, oy + 140, "GlotLID 1600+ 语言", 10, "middle", color=MUTED)
f.text(x + 58, oy + 154, "低资源逐语言定阈值", 10, "middle", color=MUTED)
# 5 规则
x = 56 + 4 * CW
for k, (lab, ok) in enumerate([("词数 50–100,000", True), ("符号/词 < 0.1", True), ("≥ 2 个停用词", True), ("90% 行是项目符号", False)]):
    yy = oy + 6 + k * 26
    f.text(x + 4, yy + 14, ("✓ " if ok else "✗ ") + lab, 10, "start", "bold", GREEN if ok else RED)
f.text(x + 58, oy + 124, "Gopher + C4 规则", 10.5, "middle", "bold")
f.text(x + 58, oy + 140, "FineWeb 每条用 1.8B 消融", 10, "middle", color=MUTED)
f.text(x + 58, oy + 154, "C4 花括号规则误杀代码", 10, "middle", color=RED)
# 6 去重
x = 56 + 5 * CW
page(x + 8, oy + 4, w=70, h=80, body=5)
page(x + 30, oy + 16, w=70, h=80, body=5, dim=True, mark="✗")
f.text(x + 58, oy + 124, "MinHash-LSH 近重复", 10.5, "middle", "bold")
f.text(x + 58, oy + 140, "5-gram · 112 哈希 = 14×8", 10, "middle", color=MUTED)
f.text(x + 58, oy + 154, "逐快照去重（不跨 96 快照）", 10, "middle", color=MUTED)
# 7 分类器
x = 56 + 6 * CW
for k in range(6):
    xx = x + 6 + k * 18
    f.rect(xx, oy + 30, 16, 40, *(KIND["idx"] if k >= 3 else ("#FDE2E1", RED)), 1, 2)
    f.text(xx + 8, oy + 56, str(k), 11, "middle", "bold", GREEN if k >= 3 else RED)
f.text(x + 58, oy + 20, "教育价值 0–5", 10, "middle", color=MUTED)
f.text(x + 58, oy + 90, "≥ 3 留下", 10.5, "middle", "bold", GREEN)
f.text(x + 58, oy + 124, "FineWeb-Edu / DCLM", 10.5, "middle", "bold")
f.text(x + 58, oy + 140, "LLM 标 45 万篇 → 蒸馏", 10, "middle", color=MUTED)
f.text(x + 58, oy + 154, "成小分类器跑全量", 10, "middle", color=MUTED)
# 8 PII
x = 56 + 7 * CW
f.text(x + 2, oy + 20, "a.li@mail.com", 10, "start", "bold", RED)
f.text(x + 2, oy + 38, "→ <EMAIL>", 10.5, "start", "bold", GREEN)
f.text(x + 2, oy + 64, "sk-…私钥", 10, "start", "bold", RED)
f.text(x + 2, oy + 82, "→ 整条丢", 10.5, "start", "bold", RED)
f.text(x + 58, oy + 124, "Jigsaw 毒性分类器", 10.5, "middle", "bold")
f.text(x + 58, oy + 140, "删 → 占位替换", 10, "middle", color=MUTED)
f.text(x + 58, oy + 154, "过度删伤毒性识别", 10, "middle", color=RED)
# 漏斗
fy = oy + 186
f.line(50, fy - 12, 1150, fy - 12, "#D5DAE1", 1, dash=True)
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
H3 = 370
y0 = y
y = f.section(y, H3, "③ 质量打分：困惑度只问「像不像维基」，分类器问「有没有教育价值」，DSIR 问「像不像目标分布」", "D.2.2 · D.2.3 · D.2.4")
docs = [("维基式百科段", 120, 4.1, BLUE), ("论坛长讨论", 610, 3.2, ORANGE), ("广告堆砌页", 380, 0.6, RED), ("口语问答", 820, 3.6, PURPLE)]
f.text(60, y + 8, "同 4 篇文档两种打分（示意数）", 12.5, "start", "bold")
f.text(60, y + 32, "KenLM 困惑度（低 = 留）", 11.5, "start", "bold", MUTED)
f.text(620, y + 32, "教育价值分类器（≥ 3 = 留）", 11.5, "start", "bold", MUTED)
for k, (nm, ppl, sc_, col) in enumerate(docs):
    yy = y + 46 + k * 34
    keep_p = ppl < 400
    keep_c = sc_ >= 3
    f.text(170, yy + 14, nm, 11, "end", "bold", col)
    f.rect(180, yy + 2, ppl * 0.38, 16, GREEN if keep_p else RED, "none", 0, 3, op=0.75)
    f.text(186 + ppl * 0.38, yy + 15, f"{ppl}" + ("" if keep_p else "  ✗"), 10.5, "start", "bold", GREEN if keep_p else RED)
    f.rect(740, yy + 2, sc_ * 60, 16, GREEN if keep_c else RED, "none", 0, 3, op=0.75)
    f.text(746 + sc_ * 60, yy + 15, f"{sc_}" + ("" if keep_c else "  ✗"), 10.5, "start", "bold", GREEN if keep_c else RED)
f.line(180 + 400 * 0.38, y + 40, 180 + 400 * 0.38, y + 184, RED, 1, dash=True)
f.line(740 + 180, y + 40, 740 + 180, y + 184, RED, 1, dash=True)
f.text(180 + 400 * 0.38, y + 196, "阈值 400", 10, "middle", "bold", RED)
f.text(920, y + 196, "阈值 3", 10, "middle", "bold", RED)
f.verdict(60, y + 220, False, "困惑度把论坛、口语都删了：文风变窄（CCNet 按 PPL 切 head / middle / tail）", 11.5)
f.verdict(620, y + 220, True, "分类器留下论坛与问答，只删广告", 11.5)
f.chain(60, y + 236, ["Llama-3-70B 标 45 万篇 0–5 分", "嵌入 + 回归头", "全量打分", "≥ 3 → 1.3T"], GREEN, 22, 11)
f.text(60, y + 276, "DCLM：正例 = OpenHermes-2.5 + ELI5 高赞，fastText 二分类 → 正例选择 > 模型复杂度", 11, "start", "bold", DARK)
f.text(60, y + 292, "DSIR：w(x) = p̂_{target}/p̂_{raw}，按 hashed n-gram 重要性重采样", 10.5, color=MUTED)
f.text(620, y + 292, "QuRating 两两比 4 维；MATES 按对当前模型的影响挑", 10.5, color=MUTED)
y = y0 + H3 + 20

# ---------------- ④ 去重 ----------------
H4 = 505
y0 = y
y = f.section(y, H4, "④ MinHash-LSH：K 个最小哈希估 Jaccard，切 b 段 × r 行分桶；(b, r) 决定拐点，配错就漏掉一大半", "D.3.1 · D.3.2 · D.3.3 · D.3.4 · D.1.7")
f.text(60, y + 8, "两篇近重复网页 → 5-gram shingle 集合 → 签名", 12.5, "start", "bold")
A = [1, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1]
f.text(60, y + 40, "A 的 shingle", 10.5, "start", "bold")
f.text(60, y + 66, "B 的 shingle", 10.5, "start", "bold")
for k in range(12):
    f.rect(140 + k * 22, y + 26, 20, 18, *(KIND["ffn"] if k != 6 else ("#FDE2E1", RED)), 1, 2)
    f.rect(140 + k * 22, y + 52, 20, 18, *(KIND["ffn"] if k != 10 else ("#FDE2E1", RED)), 1, 2)
f.text(140 + 12 * 22 + 10, y + 52, "J = 11/13 ≈ 0.85", 11.5, "start", "bold", BLUE)
f.text(60, y + 96, "Pr[min h(A) = min h(B)] = J；K = 112 个哈希，标准差 √(J(1−J)/K)", 10.5, color=MUTED)
sig = [7, 3, 9, 2, 5, 5, 8, 1]
f.text(60, y + 124, "签名 112 格 → 14 段 × 8 行：任一段 8 行全等 → 候选对", 11.5, "start", "bold")
for bnd in range(14):
    for r_ in range(8):
        same = bnd in (0, 3, 4, 7, 9, 12) or r_ != 3
        f.rect(60 + bnd * 30 + 0, y + 136 + r_ * 9, 26, 8, BLUE if same else RED, "none", 0, 1, op=0.75 if same else 0.9)
    if bnd in (0, 3, 4, 7, 9, 12):
        f.rect(59 + bnd * 30, y + 135, 28, 74, "none", GREEN, 1.6, 2)
f.text(60, y + 228, "绿框 = 8 行全等的段（命中一段就进候选），红 = 有一行不同", 10.5, color=MUTED)
# S 曲线
SX, SY, SW, SH = 640, y + 20, 360, 200
f.rect(SX, SY, SW, SH, "#FFFFFF", "#C3C9D3", 1)
for v_ in (0, 0.5, 1):
    f.text(SX - 6, SY + SH * (1 - v_) + 4, f"{v_:g}", 9.5, "end", color=MUTED)
    f.text(SX + SW * v_, SY + SH + 14, f"{v_:g}", 9.5, "middle", color=MUTED)
f.text(SX + SW / 2, SY + SH + 30, "两篇的 Jaccard s", 10.5, "middle", color=MUTED)
f.text(SX - 6, SY - 8, "成为候选的概率 1−(1−s^{r})^{b}", 10.5, "start", "bold")
for (b, r, col, lab) in [(14, 8, BLUE, "FineWeb 14×8"), (32, 4, GREEN, "32×4"), (16, 8, RED, "16×8")]:
    d = " ".join(f"{'M' if i == 0 else 'L'}{SX + SW * i / 100:.1f} {SY + SH * (1 - (1 - (1 - (i / 100) ** r) ** b)):.1f}" for i in range(101))
    f.path(d, col, 2)
    knee = (1 / b) ** (1 / r)
    if b == 32:
        f.text(SX + SW * 0.08, SY + SH * 0.12, f"{lab} 拐点 {knee:.2f}", 10.5, "start", "bold", col)
    else:
        f.text(SX + SW - 6, SY + SH * (0.72 if b == 14 else 0.84), f"{lab} 拐点 {knee:.2f}", 10.5, "end", "bold", col)
f.line(SX + SW * 0.6, SY, SX + SW * 0.6, SY + SH, ORANGE, 1, dash=True)
f.text(SX + SW * 0.6 + 4, SY + SH - 8, "阈值 0.6", 10, "start", "bold", ORANGE)
f.text(SX + SW + 10, SY + 20, "J = 0.6 时：", 11, "start", "bold")
f.text(SX + SW + 10, SY + 40, "32×4 → 0.99", 11, "start", "bold", GREEN)
f.text(SX + SW + 10, SY + 60, "16×8 → 0.24", 11, "start", "bold", RED)
f.text(SX + SW + 10, SY + 80, "（轨迹去重）", 10, "start", color=MUTED)
# 下排：其他去重
dy = y + 270
f.line(50, dy - 8, 1150, dy - 8, "#D5DAE1", 1, dash=True)
items = [("精确子串（后缀数组 ≥ 50 token）", "C4 一句 61 词重复 6 万+ 次；去重后逐字背诵降到 ≈ 1/10", BLUE),
         ("语义去重 SemDeDup", "嵌入聚类，LAION 删 ≈ 50%，几乎不掉点、训练快 ≈ 2×；D4 再 +20% 效率", PURPLE),
         ("图片 pHash（M4 图像感知管线）", "32×32 DCT → 64 位，汉明 ≤ 12 判重；MD5 查全 10/30 ≈ 0.33", ORANGE)]
for k, (a, b, col) in enumerate(items):
    yy = dy + 14 + k * 26
    f.text(60, yy, a, 11.5, "start", "bold", col)
    f.text(330, yy, b, 11)
# 重复 epoch 曲线
RX0, RY0 = 60, dy + 136
f.text(RX0, RY0, "去重别过头：同一份好数据重复几轮还值多少（Muennighoff 2023）", 11.5, "start", "bold")
for k in range(1, 21):
    v = 1.0 if k <= 4 else max(0.02, 1 - math.log(k / 4) / math.log(4))
    xx = 520 + k * 26
    f.rect(xx, RY0 - 4 - 40 * v, 20, 40 * v, GREEN if k <= 4 else (ORANGE if k < 16 else RED), "none", 0, 2, op=0.8)
    if k in (1, 4, 16, 20):
        f.text(xx + 10, RY0 + 10, f"{k}", 9.5, "middle", color=MUTED)
f.text(RX0, RY0 + 22, "≤ 4 轮 ≈ 新数据，≥ 16 轮追加算力几乎没价值（形状示意）；被多处转载的页往往是好页", 10.5, color=MUTED)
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
H6 = 535
y0 = y
y = f.section(y, H6, "⑥ 配比：先拼成定长窗口，再决定每类占多少——人工定、代理模型学、回归外推、按阶段切换", "D.1.6 · D.4.1 · D.4.2 · D.4.3 · D.4.4 · D.4.5")
# packing
f.text(60, y + 8, "格式化：3 篇文档进 2,048 窗口（示意长度）", 12, "start", "bold")
sc = 0.2
docsp = [("A", 900, KIND["ffn"]), ("B", 700, KIND["attn"]), ("C", 448, KIND["idx"])]
for k, (nm, n, kd) in enumerate(docsp):
    yy = y + 22 + k * 20
    f.rect(60, yy, n * sc, 16, *kd, 1, 2)
    f.rect(60 + n * sc, yy, (2048 - n) * sc, 16, "#F1F2F4", "#C3C9D3", 0.6, 2)
    f.text(64, yy + 12, nm, 10, "start", "bold")
f.text(60 + 2048 * sc + 6, y + 50, "padding：浪费 3,196 格", 10.5, "start", "bold", RED)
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
# Llama1 + 温度
ly = y + 136
f.line(50, ly - 10, 1150, ly - 10, "#D5DAE1", 1, dash=True)
f.text(60, ly + 8, "人工配比（Llama 1，1.4T token）", 12, "start", "bold")
mix = [(67, "#8A94A6", "CC 67%"), (15, BLUE, "C4 15%"), (4.5, GREEN, "GitHub"), (4.5, ORANGE, "Wiki"), (4.5, PURPLE, "Books"), (2.5, RED, ""), (2, DARK, "")]
f.stacked(60, ly + 20, 520, 24, mix, show_pct=False)
f.text(60, ly + 60, "GitHub / Wiki / Books 各 4.5%，ArXiv 2.5%，StackExchange 2%", 10.5, color=MUTED)
f.text(60, ly + 78, "改配比靠小模型消融：FineWeb 用 1.8B × 28B token", 10.5, color=MUTED)
f.text(640, ly + 8, "多语言温度采样 p_{l} ∝ n_{l}^{α}（语言量示意）", 12, "start", "bold")
langs = {"en": 1000, "zh": 200, "ja": 50, "sw": 2}
for j, a in enumerate((1.0, 0.3)):
    tot = sum(v ** a for v in langs.values())
    f.text(690, ly + 34 + j * 26, "按量" if a == 1 else "α = 0.3", 11, "end", "bold", MUTED if a == 1 else GREEN)
    f.stacked(700, ly + 20 + j * 26, 440, 20, [(v ** a / tot, c, f"{k_} {v ** a / tot * 100:.0f}%") for (k_, v), c in zip(langs.items(), ["#8A94A6", BLUE, ORANGE, RED])], show_pct=False)
f.text(640, ly + 86, "sw 0.2% → 7%；UniMax 再给每种语言封 epoch 上限", 10.5, "start", "bold", GREEN)
# 自动配比
ay = ly + 116
f.line(50, ay - 8, 1150, ay - 8, "#D5DAE1", 1, dash=True)
f.text(60, ay + 10, "自动配比", 12, "start", "bold")
f.chain(60, ay + 22, ["参考模型", "280M 代理：盯超额损失最大的领域", "领域权重 α_{i}", "训 8B"], BLUE, 20, 11)
f.text(60, ay + 66, "DoReMi：α_{i} ← α_{i}·exp(η·超额损失_{i})，The Pile 上 few-shot +6.5 点、步数少 2.6×", 11, "start", "bold", BLUE)
import random
random.seed(1)
SX, SY = 820, ay + 8
f.rect(SX, SY, 220, 100, "#FFFFFF", "#C3C9D3", 1)
for _ in range(60):
    r_ = random.random()
    l_ = 0.3 + 1.2 * (r_ - 0.62) ** 2 + random.uniform(-0.05, 0.05)
    f.dot(SX + 10 + r_ * 200, SY + 100 - l_ * 120 + 20, 2, "#C3C9D3", "#8A94A6", 0.6)
f.path(" ".join(f"{'M' if i == 0 else 'L'}{SX + 10 + i * 2:.1f} {SY + 120 - (0.3 + 1.2 * (i / 100 - 0.62) ** 2) * 120:.1f}" for i in range(101)), GREEN, 1.8)
f.text(SX + 10 + 0.62 * 200, SY + 120 - 0.3 * 120 - 8, "★ 预测最优", 10, "middle", "bold", GREEN)
f.text(SX + 110, SY + 114, "CC 占比 → 验证 loss（散点示意）", 9.5, "middle", color=MUTED)
f.text(SX - 10, SY + 10, "RegMix：512 个 1M 小模型 × 1B token", 10.5, "end", "bold")
f.text(SX - 10, SY + 28, "回归 → 1B × 25B 胜人工与 DoReMi", 10.5, "end", color=MUTED)
f.text(SX - 10, SY + 46, "Mixing Laws ≈ 默认配比多训 48% 步", 10.5, "end", color=MUTED)
# 阶段
sy = ay + 134
f.line(50, sy - 8, 1150, sy - 8, "#D5DAE1", 1, dash=True)
f.text(60, sy + 10, "阶段式：稳定期广撒网，退火期换高质量", 12, "start", "bold")
f.rect(60, sy + 24, 600, 26, "#C3C9D3", "none", 0, 3, op=0.7)
f.text(360, sy + 41, "稳定期：大规模多样网页", 11, "middle", "bold", INK)
f.rect(660, sy + 24, 150, 26, GREEN, "none", 0, 3, op=0.8)
f.text(735, sy + 41, "退火：代码/数学上采样", 10.5, "middle", "bold", "#fff", halo=False)
f.path(f"M60 {sy + 60} L 660 {sy + 60} L 810 {sy + 80}", ORANGE, 1.8)
f.text(820, sy + 82, "lr（WSD）", 10, "start", "bold", ORANGE)
f.text(880, sy + 30, "Llama 3 8B：GSM8K +24.0%、MATH +6.4%", 11, "start", "bold", GREEN)
f.text(880, sy + 48, "405B 上不明显；样本级难度排序收益不稳", 10.5, "start", color=MUTED)
y = y0 + H6 + 20

# ---------------- ⑦ 对比 ----------------
rows7 = [("LSH 参数（J = 0.6 成候选概率）", "16 段 × 8 行", 0.24, "32 段 × 4 行", 0.99, "{:.2f}"),
         ("逐字背诵训练数据（相对）", "不去重", 1.0, "后缀数组去子串", 0.1, "{:g}"),
         ("训练用的数据量（LAION）", "全量", 100, "SemDeDup", 50, "{:g}%"),
         ("达到基线准确率的步数（相对）", "Pile 默认配比", 2.6, "DoReMi 配比", 1.0, "{:g}"),
         ("同等效果需训练步数（RedPajama 1B）", "默认配比", 1.48, "Mixing Laws 配比", 1.0, "{:g}×"),
         ("8B GSM8K 相对提升", "不退火上采样", 0.0, "退火上采样代码/数学", 24.0, "+{:g}%")]
H7 = 92 + len(rows7) * 44
y0 = y
y = f.section(y, H7, "⑦ 经典 vs 新做法：同一指标一行（红 = 旧，绿 = 新；条长按行内最大值）", "D.3.1 · D.3.2 · D.3.3 · D.4.2 · D.4.3 · D.4.4")
for k_, (topic, a, va, b, vb, fmt) in enumerate(rows7):
    yy = y + 6 + k_ * 44
    f.text(60, yy + 26, topic, 11.5, "start", "bold")
    mx = max(va, vb)
    for j, (nm, v, c) in enumerate([(a, va, RED), (b, vb, GREEN)]):
        bx = 340 + j * 410
        f.text(bx, yy + 12, nm, 11, "start", "bold", c)
        f.rect(bx, yy + 18, max(2, 260 * v / mx), 14, c, "none", 0, 3, op=0.8)
        f.text(bx + max(2, 260 * v / mx) + 6, yy + 30, fmt.format(v), 11.5, "start", "bold", c)
f.text(60, y + 14 + len(rows7) * 44, "数字均为原文 / 课程实测，各行不是同一实验", 10, color=MUTED)
y = y0 + H7 + 20

y = lineage_panel(f, y, "D1", "⑧")
finish(f, y, "D1", "账本：FineWeb 96 快照 ≈ 15T → Edu 1.3T · DCLM-Pool 240T → Baseline 4T · Nemotron-CC 6.3T（1.9T 合成）· LID ≥ 0.65 · UT1 ≈ 460 万域名 · MinHash 112 = 14×8，拐点 0.72；J = 0.6：0.99 vs 0.24 · 去污染覆盖率 ≥ 0.2 · Llama 1 CC 67% · mT5 α = 0.3 · DoReMi +6.5 点 / 2.6× · 退火 GSM8K +24.0%；文档分数、语言量、散点为示意")

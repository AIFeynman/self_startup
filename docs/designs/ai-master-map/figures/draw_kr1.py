"""KR1 检索与 RAG：检索模型、索引分块、RAG 管线与多模态文档。
数字照抄 map.json（KR.1–KR.4）；BM25 的语料统计、玩具向量、相似度矩阵、名次、图边、PQ 配置为示意，用代码算出分数；
ANN 对比在 8,000 个 32 维玩具向量上用 numpy 现跑（IVF / IVF-PQ / kNN 图搜索）。"""
import heapq
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403
from mapfig import INK, MUTED, start, lineage_panel, finish
from mapgraph import graph_panel
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK

GRAY = "#8A94A6"
f, y = start("KR1", "贯穿例子：客服库里问“X100 退货期限几天？”——答案在 X100 手册第 3 页“45 天”，干扰是只差型号的 X400 手册")
y = graph_panel(
    f, y, "KR1", "① 图谱：离线把文档编码入库，在线改写后多路召回，融合重排组装成上下文，再选一种 RAG 形态生成并分段归因",
    lanes=[("离线：训练与入库", 0, 1), ("在线：改写与多路召回", 1, 2), ("融合 · 精排 · 组装", 2, 3), ("生成：RAG 形态", 3, 4), ("评测与归因", 4, 5)],
    pos={"KR.1.3": (0, 0), "KR.2.2": (0, 1), "KR.2.1": (0, 2), "KR.4.2": (0, 3),
         "KR.2.3": (1, 0), "KR.1.2": (1, 1), "KR.1.1": (1, 2), "KR.1.4": (1, 3), "KR.4.3": (1, 4), "KR.4.1": (1, 5),
         "KR.1.6": (2, 1), "KR.1.5": (2, 2), "KR.2.4": (2, 3), "KR.4.4": (2, 4),
         "KR.3.6": (3, 1), "KR.3.1": (3, 2), "KR.3.3": (3, 3), "KR.3.5": (3, 4), "KR.3.4": (3, 5),
         "KR.1.7": (4, 1), "KR.3.2": (4, 2)},
    edges=[("KR.1.3", "KR.1.2", "训出向量模型", "use"), ("KR.2.2", "KR.1.2", "ANN 撑规模", "use"), ("KR.2.3", "KR.1.2", "改写后再搜", "use"),
           ("KR.4.2", "KR.1.1", "转写后走 BM25", "use"),
           ("KR.1.2", "KR.1.6", "稠密一路", "use"), ("KR.1.1", "KR.1.6", "稀疏一路", "use"), ("KR.1.6", "KR.1.5", "融合后精排", "use"),
           ("KR.1.5", "KR.2.4", "排好再组装", "use"), ("KR.1.4", "KR.4.3", "晚交互用到图像", "evo"), ("KR.4.1", "KR.4.3", "单向量丢小字", "solve"),
           ("KR.4.3", "KR.4.4", "页图交给 VLM", "use"), ("KR.2.4", "KR.3.1", "拼进生成", "use"), ("KR.3.1", "KR.3.6", "塞全文 vs 检索", "pair"),
           ("KR.3.1", "KR.3.3", "固定 → 按需检索", "evo"), ("KR.3.3", "KR.3.5", "变成工具调用", "evo"), ("KR.3.5", "KR.3.4", "多跳两条路", "pair"),
           ("KR.1.7", "KR.3.2", "先看检索指标", "use")],
    cols=5, rows=6, card_w=178, row_gap=60, ids="KR.1–KR.4 · 21 个知识点")


def sub(x, yy, s, col=INK, size=12.5):
    f.text(x, yy, s, size, "start", "bold", col)


def note(x, yy, s, col=MUTED, size=10.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "normal", col)


def vline(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def imp_rows(x, yy, rows, w=1080):
    for k, (nm, what, eff, col) in enumerate(rows):
        by = yy + k * 28
        f.rect(x, by, 176, 21, col, "none", 0, 10, op=0.14)
        f.text(x + 10, by + 15, nm, 10.5, "start", "bold", col)
        f.text(x + 188, by + 15, what, 10.5, "start", "normal", INK)
        f.text(x + w, by + 15, "→ " + eff, 10.5, "end", "bold", GREEN)


def tok(x, yy, s, kind="gray", w=None, bold=False, col=INK):
    w = w or text_width(s, 10.5) + 12
    fill, st = KIND[kind]
    f.rect(x, yy, w, 20, fill, st, 1, 4)
    f.text(x + w / 2, yy + 14, s, 10.5, "middle", "bold" if bold else "normal", col)
    return x + w


# ================= ② 三种打分 =================
H2 = 600
c = f.section(y, H2, "② 检索打分：BM25 认得出型号，单向量把 X100 / X400 压成几乎同一点，ColBERT 每个词各找最像的一块",
              "KR.1.1 · KR.1.2 · KR.1.4 · KR.1.5")
q = ["X100", "退货", "期限"]
docA = ["X100", "退货", "期限", "45", "天"]
docB = ["X400", "退货", "期限", "30", "天"]
sub(60, c + 8, "查询")
x = 100
for t in q:
    x = tok(x, c - 6, t, "emb", bold=True) + 4
sub(300, c + 8, "文档 A")
x = 356
for t in docA:
    x = tok(x, c - 6, t, "idx") + 4
sub(600, c + 8, "文档 B")
x = 656
for t in docB:
    x = tok(x, c - 6, t, "gray") + 4
note(880, c + 8, "A = 答案所在；B = 只差型号的干扰", MUTED, 10.5)

# BM25
N, avgdl, k1, b = 1000, 60, 1.2, 0.75
df = {"X100": 3, "退货": 120, "期限": 200}
idf = {t: math.log((N - n + 0.5) / (n + 0.5) + 1) for t, n in df.items()}


def bm25(tf, dl):
    return {t: idf[t] * tf.get(t, 0) * (k1 + 1) / (tf.get(t, 0) + k1 * (1 - b + b * dl / avgdl)) for t in q}


sA = bm25({"X100": 2, "退货": 1, "期限": 1}, 50)
sB = bm25({"退货": 1, "期限": 1}, 40)
BX = 60
sub(BX, c + 50, "BM25：罕见词 IDF 高、词频会饱和、长文打折")
for t, col in zip(q, [RED, BLUE, GREEN]):
    pass
tcol = {"X100": RED, "退货": BLUE, "期限": GREEN}
for k, (nm, sc) in enumerate([("A", sA), ("B", sB)]):
    yy = c + 66 + k * 32
    f.text(BX + 16, yy + 15, nm, 12, "end", "bold")
    xx = BX + 24
    for t in q:
        w_ = sc[t] * 24
        if w_ > 0:
            f.rect(xx, yy, w_, 20, tcol[t], "none", 0, 2)
            if w_ > 34:
                f.text(xx + w_ / 2, yy + 14, f"{sc[t]:.2f}", 9.5, "middle", "bold", "#fff", halo=False)
            xx += w_
    f.text(xx + 6, yy + 15, f"{sum(sc.values()):.2f}", 11.5, "start", "bold", INK)
for k, t in enumerate(q):
    f.rect(BX + 24 + k * 108, c + 140, 10, 10, tcol[t])
    note(BX + 38 + k * 108, c + 149, f"{t} IDF {idf[t]:.2f}", tcol[t], 10)
note(BX, c + 168, f"示意语料 N = {N:,}，df(X100) = 3；k_{{1}} = {k1}、b = {b}", MUTED, 10)
f.verdict(BX, c + 188, True, f"A 比 B 高 {sum(sA.values()) - sum(sB.values()):.2f}：型号精确匹配是稀疏的强项", 11)
vline(420, c + 40, c + 216)

# Dense
DX = 440
sub(DX, c + 50, "双塔：每段文本 → 1 个向量，点积打分")
vq = [0.62, 0.55, 0.41, 0.38]
vA = [0.60, 0.57, 0.44, 0.35]
vB = [0.58, 0.58, 0.45, 0.35]


def cos(a, bb):
    return sum(i * j for i, j in zip(a, bb)) / math.sqrt(sum(i * i for i in a) * sum(j * j for j in bb))


for k, (nm, v, kd) in enumerate([("q", vq, "emb"), ("A", vA, "idx"), ("B", vB, "gray")]):
    yy = c + 66 + k * 30
    f.text(DX + 16, yy + 15, nm, 12, "end", "bold")
    f.vec(DX + 24, yy, v, kind=kd, cell=36, fmt="{:.2f}")
cA, cB = cos(vq, vA), cos(vq, vB)
f.text(DX + 180, c + 112, f"cos(q, A) = {cA:.3f}", 11.5, "start", "bold", GREEN)
f.text(DX + 180, c + 142, f"cos(q, B) = {cB:.3f}", 11.5, "start", "bold", RED)
f.text(DX, c + 176, f"差 {cA - cB:.3f}：整句压成一点，型号这一个词被平均掉", 11, "start", "bold", RED)
note(DX, c + 194, "向量为 4 维示意；文档可离线编码，在线只编码查询", MUTED, 10)
vline(780, c + 40, c + 216)

# ColBERT
CX = 800
sub(CX, c + 50, "ColBERT：每个查询词在文档里取 max，再求和")
simA = [[0.95, 0.20, 0.10, 0.10, 0.10], [0.20, 0.92, 0.40, 0.10, 0.20], [0.10, 0.40, 0.90, 0.30, 0.50]]
simB = [[0.55, 0.20, 0.10, 0.10, 0.10], [0.20, 0.92, 0.40, 0.10, 0.20], [0.10, 0.40, 0.90, 0.30, 0.50]]
for k, (nm, sim, dt) in enumerate([("A", simA, docA), ("B", simB, docB)]):
    gx = CX + 40 + k * 170
    gy = c + 82
    f.text(gx + 55, gy - 8, f"文档 {nm}", 11, "middle", "bold")
    flat = [v for row in sim for v in row]
    hot = {r * 5 + max(range(5), key=lambda j: sim[r][j]) for r in range(3)}
    f.cells(gx, gy, flat, cw=21, ch=21, color=(63, 134, 204), vmax=1.0, hot=hot, cols=5)
    for j, t in enumerate(dt):
        f.text(gx + j * 22 + 10.5, gy + 78, t, 8.5, "middle", color=MUTED)
    tot = sum(max(r) for r in sim)
    f.text(gx + 55, gy + 98, f"Σ max = {tot:.2f}", 11.5, "middle", "bold", GREEN if k == 0 else RED)
for r, t in enumerate(q):
    f.text(CX + 34, c + 82 + r * 22 + 15, t, 9.5, "end", "bold")
note(CX, c + 202, "相似度示意；红框 = 每行的 max", MUTED, 10)

# 精度-成本阶梯
LY = c + 236
f.line(48, LY - 14, 1152, LY - 14, "#D5DAE1", 1, dash=True)
sub(60, LY + 6, "精度与成本依次上升：同一查询，候选 1,000 篇要做多少次编码器前向")
ladder = [("双塔", "1 次（只编码查询）", 1, BLUE, "1 对 1 向量"), ("晚交互 ColBERT", "1 次 + 存每个 token 向量", 1, GREEN, "多对多取 max"),
          ("交叉编码器重排", "1,000 次（每对拼起来过一遍）", 1000, ORANGE, "拼接后全注意力")]
for k, (nm, lab, v, col, how) in enumerate(ladder):
    yy = LY + 22 + k * 30
    f.text(220, yy + 15, nm, 11.5, "end", "bold", col)
    wbar = 18 + 100 * math.log10(v) if v > 1 else 18
    f.rect(228, yy + 2, wbar, 18, col, "none", 0, 3)
    f.text(236 + wbar, yy + 15, lab, 10.5, "start", "bold", col)
    note(740, yy + 15, how, MUTED, 10.5)
note(228, LY + 118, "（条长按 log 刻度）", MUTED, 9.5)
f.text(860, LY + 36, "两阶段：先粗召回 50–200 条", 11, "start", "bold", INK)
f.text(860, LY + 54, "再交叉编码 / LLM 精排前几名", 11, "start", "bold", INK)
note(860, LY + 72, "RankGPT：窗口 w、步长 s 从尾往前滑", MUTED, 10)
note(860, LY + 88, "把相关文档“冒泡”到前面；可蒸馏到小模型", MUTED, 10)
f.line(48, LY + 134, 1152, LY + 134, "#D5DAE1", 1, dash=True)
sub(60, LY + 156, "e. 之后的改进：每条对准前者的一个弱点", size=12)
imp_rows(60, LY + 168, [
    ("docT5query / SPLADE", "BM25 只认原词（弱点：问法与文档用词不同）→ 离线扩展 / MLM 学稀疏权重", "召回显著提升，仍走倒排", RED),
    ("DPR 2020", "BM25 不懂同义 → BERT 双塔 + 批内负例 + BM25 难负例", "top-20 召回 +9–19 点", BLUE),
    ("ColBERTv2 / PLAID", "ColBERT 存全精度 token 向量太大 → 质心 + 残差压缩、剪枝", "存储降约 6–10 倍", GREEN),
    ("RankGPT 2023", "交叉编码器要标注训练 → LLM 零样本列表式重排 + 滑动窗口", "零样本超过有监督重排器", ORANGE),
    ("BGE-M3 2024", "多种表示要多个模型 → 一个模型同出稠密 / 稀疏 / 多向量", "混合检索一次编码", PURPLE)])
y = y + H2 + 20

# ================= ③ InfoNCE 训练 =================
H3 = 380
c = f.section(y, H3, "③ 训练 embedding：InfoNCE 让正例在一批候选里分数最高；τ 越小越盯住难负例 X400", "KR.1.3 · KR.1.2")
sub(60, c + 8, "批内负例：B 对 → B² 个分数")
S4 = [[0.82, 0.78, 0.30, 0.25], [0.35, 0.80, 0.22, 0.31], [0.28, 0.20, 0.85, 0.40], [0.33, 0.26, 0.37, 0.79]]
f.cells(110, c + 34, [v for r in S4 for v in r], cw=34, ch=28, color=(62, 154, 92), vmax=1.0, hot={0, 5, 10, 15}, cols=4)
for i in range(4):
    for j in range(4):
        f.text(110 + j * 35 + 17, c + 34 + i * 29 + 18, f"{S4[i][j]:.2f}", 9.5, "middle", "bold", INK)
    f.text(104, c + 34 + i * 29 + 18, f"q_{{{i + 1}}}", 10, "end", "bold")
    f.text(110 + i * 35 + 17, c + 28, f"d_{{{i + 1}}}", 10, "middle", "bold")
f.text(110 + 35 + 17, c + 166, "↑ d_{2} 是 BM25 捞来的难负例（X400）", 10.5, "middle", "bold", RED)
note(60, c + 186, "对角线 = 正例（红框），其余都当负例", MUTED, 10)
row = S4[0]
TX = 330
sub(TX, c + 8, "第 1 行 softmax 后正例概率")
for k, tau in enumerate([1.0, 0.05]):
    e = [math.exp(v / tau) for v in row]
    p = [v / sum(e) for v in e]
    yy = c + 30 + k * 76
    f.text(TX, yy + 12, f"τ = {tau:g}", 11.5, "start", "bold", ORANGE if k else GRAY)
    f.bars(TX + 60, yy - 8, p, labels=["d_{1}", "d_{2}", "d_{3}", "d_{4}"], bw=30, hmax=44, color=GREEN, vmax=1.0, fmt="{:.2f}", gap=10, hot={1})
    f.text(TX + 240, yy + 26, f"loss = −log {p[0]:.2f} = {-math.log(p[0]):.2f}", 11, "start", "bold", ORANGE if k else GRAY)
note(TX, c + 186, "红柱 = 难负例：τ 小时它分走的概率被放大 → 梯度集中在它身上（τ 常取 0.01–0.05）", MUTED, 10)
vline(780, c + 2, c + H3 - 70)
MX = 800
sub(MX, c + 8, "Matryoshka：前 d 维嵌套可用")
for k, (dd, col) in enumerate([(1024, GRAY), (256, BLUE), (64, GREEN)]):
    yy = c + 30 + k * 34
    f.rect(MX, yy, dd * 0.2, 20, col, "none", 0, 3)
    f.text(MX + dd * 0.2 + 8, yy + 15, f"{dd} 维 · {dd * 4:,} B", 11, "start", "bold", col)
note(MX, c + 148, "截到 64–256 维按需降存储（FP32 计）", MUTED, 10)
note(MX, c + 168, "E5：约 2.7 亿弱监督文本对预训练", DARK, 10.5)
note(MX, c + 186, "LLM 底座（E5-Mistral、NV-Embed）刷 MTEB，成本更高", MUTED, 10)
f.line(48, c + 206, 1152, c + 206, "#D5DAE1", 1, dash=True)
imp_rows(60, c + 218, [
    ("ANCE 2020", "批内负例太容易 → 异步刷新 ANN 索引，从全库取难负例（防假负例）", "接近交叉编码器级召回", BLUE),
    ("Contriever 2021", "要人工标注 → 同一文档随机裁两段当正例做对比预训练", "无标注也强，零样本更好", GREEN),
    ("E5-Mistral / NV-Embed", "BERT 底座容量小 → LLM 底座 + 合成数据 + 去因果掩码 / 潜在注意力池化", "刷新 MTEB，成本更高", PURPLE)])
y = y + H3 + 20

# ================= ④ 分块与索引 =================
H4 = 700
c = f.section(y, H4, "④ 入库：切块决定检索单位；ANN 三族在同一张召回-计算量图上——图走得最省，IVF 靠多扫桶，PQ 换内存封顶召回", "KR.2.1 · KR.2.2")
L, CS, OV = 2000, 512, 0.15
stride = int(CS * (1 - OV))
starts = list(range(0, L - CS, stride)) + [L - CS]
sub(60, c + 8, f"X100 手册 {L:,} token → 块 {CS} + 重叠 {OV:.0%}（步长 {stride}）→ {len(starts)} 块")
sc = 470 / L
f.rect(60, c + 22, L * sc, 18, "#F6F7F9", GRAY, 1, 3)
f.rect(60 + 1250 * sc, c + 22, 250 * sc, 18, "#FFF4C2", "#C9A227", 1, 2)
f.text(60 + 1375 * sc, c + 35, "表格", 9.5, "middle", "bold", DARK)
f.line(60 + 1382 * sc, c + 16, 60 + 1382 * sc, c + 76, RED, 1.4, dash=True)
f.text(60 + 1382 * sc + 4, c + 86, "✂ 第 3 块在表中间截断", 9.5, "start", "bold", RED)
for k, s0 in enumerate(starts):
    yy = c + 48 + (k % 2) * 14
    f.rect(60 + s0 * sc, yy, CS * sc, 10, ["#BBD7F3", "#B7E1C2"][k % 2], [BLUE, GREEN][k % 2], 1, 2)
note(60, c + 92, "常见 256–1024 token + 10–20% 重叠", MUTED, 10)
f.text(60, c + 116, "✗ 表格被切开：后半块丢了列名 → 命中也答不出", 11, "start", "bold", RED)
f.text(60, c + 138, "上下文化：每块前加 LLM 写的一句“本块来自 X100 手册·退货章节”", 11, "start", "bold", GREEN)
for k, (nm, v, col) in enumerate([("普通分块", 1.0, GRAY), ("+ 上下文前缀", 0.51, GREEN), ("+ BM25 + 重排", 0.33, GREEN)]):
    yy = c + 154 + k * 26
    f.text(170, yy + 14, nm, 11, "end", "bold")
    f.rect(178, yy + 2, 300 * v, 16, col, "none", 0, 3)
    f.text(184 + 300 * v, yy + 14, "失败率 1.00（基准）" if k == 0 else f"{v:.2f}（−{(1 - v) * 100:.0f}%）", 10.5, "start", "bold", col)
note(60, c + 248, "late chunking：先整篇编码再按块池化，保留跨块指代", MUTED, 10)
note(60, c + 266, "RAPTOR：块 → 层次摘要树，覆盖部分全局问题", MUTED, 10)
vline(560, c + 2, c + 310)

# HNSW
HX = 580
sub(HX, c + 8, "HNSW：从顶层贪心下降，底层用 efSearch 候选队列")
layers = [(c + 50, [(40, 0), (230, 0)]), (c + 120, [(10, 0), (80, 0), (170, 0), (250, 0)]),
          (c + 190, [(0, 0), (40, 0), (80, 0), (120, 0), (160, 0), (200, 0), (240, 0), (275, 0)])]
for li, (ly, nodes) in enumerate(layers):
    f.path(f"M{HX} {ly - 10} L{HX + 300} {ly - 10} L{HX + 280} {ly + 14} L{HX - 20} {ly + 14} Z", "#C3C9D3", 1, "#F6F7F9")
    f.text(HX - 26, ly + 6, f"L{2 - li}", 10, "end", "bold", MUTED)
    for nx, _ in nodes:
        f.dot(HX + nx, ly + 2, 4, "#fff", GRAY, 1.2)
pathpts = [(HX + 40, c + 52), (HX + 230, c + 52), (HX + 250, c + 122), (HX + 170, c + 122), (HX + 160, c + 192), (HX + 200, c + 192)]
for (x1, y1), (x2, y2) in zip(pathpts, pathpts[1:]):
    f.arrow(x1, y1, x2, y2, ORANGE, 1.4)
f.dot(HX + 200, c + 192, 6, GREEN, GREEN)
f.text(HX + 206, c + 214, "最近邻", 10, "start", "bold", GREEN)
note(HX, c + 234, "每点连 M 个邻居；M、efSearch 调召回-延迟，内存占用高", MUTED, 10)
note(HX, c + 252, "DiskANN 把图放 SSD：单机十亿级", MUTED, 10)
# PQ
PX = 920
sub(PX, c + 8, "IVF-PQ：切 m 段，每段存码字编号")
d, m, K = 768, 96, 256
full_b = d * 4
pq_b = m * math.log2(K) / 8
f.rect(PX, c + 26, 220, 18, "#DCEBFA", BLUE, 1, 2)
f.text(PX + 110, c + 39, f"{d} 维 × FP32 = {full_b:,} B", 10.5, "middle", "bold", BLUE)
for i in range(12):
    f.rect(PX + i * 18.3, c + 60, 17, 18, "#DFF3E4", GREEN, 1, 2)
    f.text(PX + i * 18.3 + 8.5, c + 73, str((i * 37) % 256), 8.5, "middle", "bold", GREEN)
f.text(PX, c + 96, f"m = {m} 段 × log₂{K} = 8 bit → {pq_b:.0f} B", 10.5, "start", "bold", GREEN)
f.text(PX, c + 116, f"压缩 {full_b / pq_b:.0f}×", 13, "start", "bold", GREEN)
n = 1_000_000
f.text(PX, c + 146, f"100 万向量：{n * full_b / 1e9:.2f} GB → {n * pq_b / 1e6:.0f} MB", 11, "start", "bold", INK)
note(PX, c + 164, "距离用查表近似；IVF 只搜最近 nprobe 个桶", MUTED, 10)
note(PX, c + 182, "配置示意（d、m、K）", MUTED, 9.5)
f.text(PX, c + 214, "✗ 换 embedding 模型 → 全量重建", 10.5, "start", "bold", RED)
f.text(PX, c + 232, "✗ 元数据过滤可能让图断连", 10.5, "start", "bold", RED)
note(HX, c + 290, "召回评估：以暴力检索为真值，报 Recall@k 与 QPS / 延迟（FAISS GPU 是事实标准库）", MUTED, 10)

# --- ANN 同一坐标系（numpy 现跑） ---
arng = np.random.default_rng(0)
NV, DV, NQ = 8000, 32, 100
cent = arng.normal(0, 0.6, (80, DV))
XV = (cent[arng.integers(0, 80, NV)] + arng.normal(0, 1.0, (NV, DV))).astype(np.float32)
QV = (cent[arng.integers(0, 80, NQ)] + arng.normal(0, 1.0, (NQ, DV))).astype(np.float32)


def d2(a, b_):
    return (a * a).sum(1)[:, None] + (b_ * b_).sum(1)[None] - 2 * a @ b_.T


GT = np.argsort(d2(QV, XV), 1)[:, :10]


def recall(res):
    return float(np.mean([len(set(r[:10]) & set(g)) / 10 for r, g in zip(res, GT)]))


def kmeans(A, k, it=12):
    Cn = A[arng.choice(len(A), k, replace=False)]
    for _ in range(it):
        lab_ = np.argmin(d2(A, Cn), 1)
        Cn = np.stack([A[lab_ == j].mean(0) if (lab_ == j).any() else Cn[j] for j in range(k)])
    return Cn, np.argmin(d2(A, Cn), 1)


NL, MS, KS = 64, 8, 256
CEN, LAB = kmeans(XV, NL)
LISTS = [np.where(LAB == j)[0] for j in range(NL)]
SUBD = DV // MS
RES = XV - CEN[LAB]
BOOKS, CODES = [], np.zeros((NV, MS), np.int64)
for s_ in range(MS):
    B_, cd = kmeans(RES[:, s_ * SUBD:(s_ + 1) * SUBD], KS, 8)
    BOOKS.append(B_)
    CODES[:, s_] = cd
ivf_c, pq_c = [], []
for npb in [1, 2, 4, 8, 16, 32]:
    rf, rp, cnt = [], [], 0
    for qv in QV:
        pr = np.argsort(((CEN - qv) ** 2).sum(1))[:npb]
        ids = np.concatenate([LISTS[j] for j in pr])
        cnt += len(ids)
        rf.append(ids[np.argsort(((XV[ids] - qv) ** 2).sum(1))[:10]])
        dp = np.zeros(len(ids))
        for j in pr:
            sel = LAB[ids] == j
            rq = qv - CEN[j]
            tabs = [((BOOKS[s_] - rq[s_ * SUBD:(s_ + 1) * SUBD]) ** 2).sum(1) for s_ in range(MS)]
            dp[sel] = sum(tabs[s_][CODES[ids[sel], s_]] for s_ in range(MS))
        rp.append(ids[np.argsort(dp)[:10]])
    ivf_c.append((cnt / NQ, recall(rf), npb))
    pq_c.append((cnt / NQ, recall(rp), npb))
MG = 16
NBR = np.zeros((NV, MG), np.int64)
for i0 in range(0, NV, 1000):
    Dm = d2(XV[i0:i0 + 1000], XV)
    Dm[np.arange(Dm.shape[0]), i0 + np.arange(Dm.shape[0])] = np.inf
    NBR[i0:i0 + 1000] = np.argpartition(Dm, MG, 1)[:, :MG]
ADJ = [set(NBR[i]) for i in range(NV)]
for i in range(NV):
    for j in NBR[i]:
        ADJ[j].add(i)
ADJ = [np.array(sorted(a)) for a in ADJ]
TOP = np.arange(0, NV, NV // 64)
graph_c = []
for ef in [4, 8, 16, 32, 64, 128]:
    res_, cnt = [], 0
    for qv in QV:
        dt = ((XV[TOP] - qv) ** 2).sum(1)
        cnt += len(TOP)
        ep = int(TOP[np.argmin(dt)])
        visited, cand, best = {ep}, [(float(dt.min()), ep)], [(-float(dt.min()), ep)]
        while cand:
            dc, cu = heapq.heappop(cand)
            if len(best) >= ef and dc > -best[0][0]:
                break
            nb = [j for j in ADJ[cu] if j not in visited]
            if not nb:
                continue
            visited.update(nb)
            dd = ((XV[nb] - qv) ** 2).sum(1)
            cnt += len(nb)
            for dj, j in zip(dd, nb):
                if len(best) < ef or dj < -best[0][0]:
                    heapq.heappush(cand, (float(dj), j))
                    heapq.heappush(best, (-float(dj), j))
                    if len(best) > ef:
                        heapq.heappop(best)
        res_.append([j for _, j in sorted((-a, b_) for a, b_ in best)])
    graph_c.append((cnt / NQ, recall(res_), ef))

AY = c + 330
f.line(48, AY - 14, 1152, AY - 14, "#D5DAE1", 1, dash=True)
sub(60, AY + 6, f"c. 三族 ANN 同一坐标系：{NV:,} 个 {DV} 维向量、{NQ} 个查询，暴力 top-10 为真值（numpy 现跑）")
GX0, GY0, GW, GH = 110, AY + 28, 520, 220
gxl = lambda v: GX0 + (math.log10(v) - 1.5) / (math.log10(NV) - 1.5) * GW  # noqa: E731
gyl = lambda v: GY0 + GH - v * GH  # noqa: E731
f.rect(GX0, GY0, GW, GH, "#FFFFFF", "#C3C9D3", 1)
for v in (0.25, 0.5, 0.75, 1.0):
    f.line(GX0, gyl(v), GX0 + GW, gyl(v), "#EEF0F3", 0.8)
    note(GX0 - 6, gyl(v) + 4, f"{v:g}", MUTED, 9.5, "end")
for v in (100, 300, 1000, 3000, NV):
    f.line(gxl(v), GY0, gxl(v), GY0 + GH, "#EEF0F3", 0.8)
    note(gxl(v), GY0 + GH + 14, f"{v:,}", MUTED, 9.5, "middle")
note(GX0 + GW / 2, GY0 + GH + 30, "每个查询要算的距离次数（对数；暴力 = 8,000）", MUTED, 10, "middle")
f.text(GX0 - 36, GY0 + GH / 2, "Recall@10", 10, "middle", color=MUTED, rotate=-90)
f.dot(gxl(NV), gyl(1.0), 5, INK, INK)
note(gxl(NV) - 8, gyl(1.0) + 16, "暴力", INK, 10, "end")
for curve, col, nm, par in [(graph_c, ORANGE, "kNN 图（HNSW 底层）", "ef"), (ivf_c, BLUE, "IVF-Flat", "nprobe"), (pq_c, GREEN, "IVF-PQ（m = 8）", "nprobe")]:
    pts_ = [(gxl(max(a, 32)), gyl(r_)) for a, r_, _ in curve]
    f.path("M" + " L".join(f"{u:.1f} {v:.1f}" for u, v in pts_), col, 2.2)
    for (u, v), (_, _, pv) in zip(pts_, curve):
        f.dot(u, v, 3.5, col, col)
    for (u, v), (_, _, pv) in list(zip(pts_, curve))[::2]:
        note(u + 5, v - 6 if col != GREEN else v + 14, f"{par} {pv}", col, 9)
LX2 = 670
g80 = next(a for a, r_, _ in graph_c if r_ >= 0.8)
i80 = next((a for a, r_, _ in ivf_c if r_ >= 0.8), None)
sub(LX2, AY + 40, "读图：同样到 Recall 0.8", size=11.5)
f.text(LX2, AY + 62, f"图搜索约 {g80:,.0f} 次距离（{g80 / NV:.0%} 的库）", 11, "start", "bold", ORANGE)
f.text(LX2, AY + 82, f"IVF 要扫约 {i80:,.0f} 个向量（{i80 / NV:.0%}）", 11, "start", "bold", BLUE)
f.text(LX2, AY + 102, f"PQ 再多扫也停在 {max(r_ for _, r_, _ in pq_c):.2f}：码本量化误差封顶", 11, "start", "bold", GREEN)
sub(LX2, AY + 138, "每个向量占多少内存（本例 32 维 FP32）", size=11.5)
mem = [("原向量", DV * 4, BLUE), ("+ 图邻居 ~2M 个 id", DV * 4 + 2 * MG * 4, ORANGE), ("PQ 码", MS, GREEN)]
for k, (nm, bts, col) in enumerate(mem):
    yy = AY + 152 + k * 24
    f.text(LX2 + 130, yy + 13, nm, 10.5, "end", "bold", col)
    f.rect(LX2 + 136, yy + 2, bts * 0.9, 15, col, "none", 0, 3)
    f.text(LX2 + 142 + bts * 0.9, yy + 13, f"{bts} B", 10.5, "start", "bold", col)
note(LX2, AY + 236, "本质差异：图 = 沿邻居贪心走、内存最大；IVF = 先粗分桶再精扫；", INK, 10.5)
note(LX2, AY + 252, "PQ = 有损压缩换内存（查表算距离，每次更便宜）。DiskANN 把图放 SSD", INK, 10.5)
note(LX2, AY + 268, "ScaNN 各向异性量化：更重视与查询平行方向的误差，内积召回更好", MUTED, 10)
note(GX0, GY0 + GH + 48, "图：每点连 16 个近邻（双向补边），从 64 个入口里挑最近的起步（代替 HNSW 上层）；IVF 64 桶；PQ 8 段 × 256 码字", MUTED, 9.5)
y = y + H4 + 20

# ================= ⑤ 查询改写、融合、组装 =================
H5 = 360
c = f.section(y, H5, "⑤ 查询侧：改写补问法，RRF 只按名次融合两路，再决定送几段、怎么摆；用 MRR / nDCG 量排序好坏",
              "KR.2.3 · KR.1.6 · KR.2.4 · KR.1.7")
sub(60, c + 8, "HyDE：先写一段假答案，用它的向量去找")
PC = (170, c + 110)
f.plane(PC[0], PC[1], 70, [(math.radians(80), 0.9, RED, "q"), (math.radians(35), 0.95, ORANGE, ""),
                          (math.radians(22), 0.9, GREEN, "")])
f.text(PC[0] + 62, PC[1] - 52, "假答案", 11, "start", "bold", ORANGE)
f.text(PC[0] + 74, PC[1] - 18, "真文档", 11, "start", "bold", GREEN)
note(60, c + 208, "问句和陈述句差得远；假答案和真文档“形状”像", MUTED, 10)
note(60, c + 226, "假答案里的错事实不要紧：事实来自真文档", MUTED, 10)
note(60, c + 244, "对话：先把多轮历史改写成自包含查询；型号、日期原样保留", MUTED, 10)
vline(400, c + 2, c + H5 - 70)
RX = 420
sub(RX, c + 8, "RRF(d) = Σ 1 / (60 + 名次)：不必把余弦和 BM25 分对齐")
ranks = {"A（X100 第 3 页）": (1, 2), "B（X400）": (4, 1), "C（保修条款）": (2, 4), "D（发票说明）": (None, 3), "E（FAQ）": (3, None)}
rrf = {k: sum(1 / (60 + r) for r in v if r) for k, v in ranks.items()}
order = sorted(rrf, key=lambda k: -rrf[k])
f.text(RX + 200, c + 32, "BM25", 10.5, "middle", "bold", RED)
f.text(RX + 250, c + 32, "稠密", 10.5, "middle", "bold", BLUE)
f.text(RX + 330, c + 32, "RRF × 1000", 10.5, "middle", "bold", GREEN)
for k, dname in enumerate(order):
    yy = c + 42 + k * 26
    r1, r2 = ranks[dname]
    f.text(RX + 150, yy + 15, dname, 10.5, "end", "bold", GREEN if k == 0 else INK)
    f.text(RX + 200, yy + 15, str(r1) if r1 else "—", 11, "middle", "bold", RED)
    f.text(RX + 250, yy + 15, str(r2) if r2 else "—", 11, "middle", "bold", BLUE)
    w_ = rrf[dname] * 1000 * 2.4
    f.rect(RX + 290, yy + 3, w_, 16, GREEN if k == 0 else "#B7E1C2", "none", 0, 3)
    f.text(RX + 296 + w_, yy + 15, f"{rrf[dname] * 1000:.1f}", 10.5, "start", "bold", GREEN)
note(RX, c + 186, "名次示意；k = 60 是原论文经验值", MUTED, 10)
note(RX, c + 204, "两路错误不重合才值得融；两路都弱时可能不如最强单路", MUTED, 10)
mrr_ranks = [1, 2, 1, 4]
mrr = sum(1 / r for r in mrr_ranks) / len(mrr_ranks)
f.text(RX, c + 232, f"MRR：4 个问题第一个对的排在 {mrr_ranks} → ({' + '.join(f'1/{r}' for r in mrr_ranks)})/4 = {mrr:.3f}", 10.5, "start", "bold", INK)
note(RX, c + 250, "Hit@k 看前 k 有没有；nDCG 按位置 log 折扣；只标一个相关文档时指标偏低", MUTED, 10)
vline(860, c + 2, c + H5 - 70)
UX = 880
sub(UX, c + 8, "送 5 段：最相关放两端")
pos = [0.75, 0.6, 0.52, 0.58, 0.72]
f.bars(UX + 10, c + 30, pos, labels=["1", "2", "3", "4", "5"], bw=34, hmax=90, color=BLUE, vmax=0.8, fmt="{:.2f}", gap=12)
note(UX + 10, c + 150, "位置 → 利用率（Lost in the Middle U 形，示意）", MUTED, 9.5)
f.text(UX, c + 178, "第 1 名放首位、第 2 名放末位", 11, "start", "bold", GREEN)
f.text(UX, c + 200, "✗ 拉大 top-k 刷高 Hit@k，", 10.5, "start", "bold", RED)
f.text(UX, c + 216, "  却拉低 context precision", 10.5, "start", "bold", RED)
note(UX, c + 236, "权限过滤必须在检索层做", MUTED, 10)
note(UX, c + 254, "LongLLMLingua / RECOMP 压缩上下文", MUTED, 10)
y = y + H5 + 20

# ================= ⑥ 推理时管线流程 =================
H6F = 510
y0 = y
c = f.section(y, H6F, "⑥ 推理时管线：候选从几百条收窄到 5 段，每级各有失败点与指标；自适应 RAG 在上面加回路",
              "KR.2.3 · KR.1.6 · KR.1.5 · KR.2.4 · KR.3.2 · KR.3.3")
stg = [("改写", "HyDE / 多查询"), ("多路召回", "BM25 + 稠密 + 视觉"), ("RRF 融合", "只看名次 k = 60"), ("重排", "交叉编码器 / LLM"),
       ("组装", "top-k · 摆放 · 压缩"), ("生成", "LLM / VLM"), ("评测", "分段归因")]
FX0, FW = 168, 138
cand_n = [3, 600, 100, 20, 5, 1, None]
cand_l = ["3 条查询", "3 × 2 路 × 100", "top 100", "top 20", "5 段", "1 个答案", ""]
lat = [400, 40, 1, 150, 20, 1500, None]
fail = ["改写跑偏、型号被改", "没召回到", "两路都弱反而更差", "长文被截断", "中间丢失、越权", "编造 / 没用上", "只看最终正确率"]
metr = ["保留原查询并行", "Hit@k · Recall@k", "先看两路失败重叠", "MRR · nDCG", "context precision", "faithfulness", "RAGAS 四指标"]
ROWS6 = [("阶段", 0), ("候选数（对数）", 50), ("单次耗时（示意）", 136), ("典型失败", 206), ("看哪个指标", 252)]
for nm, dy in ROWS6:
    f.text(FX0 - 12, c + dy + 18, nm, 11, "end", "bold", INK)
    if dy:
        f.line(60, c + dy - 4, FX0 + 7 * FW, c + dy - 4, "#EEF0F3", 0.8)
CPK = "#2F6FB0"
for k, (nm, how) in enumerate(stg):
    x0 = FX0 + k * FW
    pts_ = [(x0 + 2, c), (x0 + FW - 12, c), (x0 + FW - 2, c + 18), (x0 + FW - 12, c + 36), (x0 + 2, c + 36), (x0 + 12, c + 18)]
    f.out.append(f'<polygon points="{" ".join(f"{a:.1f},{b_:.1f}" for a, b_ in pts_)}" fill="{CPK}" fill-opacity="{0.12 + 0.05 * k}" stroke="{CPK}"/>')
    f.text(x0 + FW / 2 + 4, c + 16, nm, 11.5, "middle", "bold", INK)
    f.text(x0 + FW / 2 + 4, c + 30, how, 9, "middle", "normal", MUTED)
    if cand_n[k]:
        hh = 6 + 18 * math.log10(cand_n[k])
        f.rect(x0 + 24, c + 116 - hh, FW - 48, hh, KIND["ffn"][0], BLUE, 1, 3)
        f.text(x0 + FW / 2, c + 112 - hh, cand_l[k], 10, "middle", "bold", BLUE)
    if lat[k]:
        w_ = 8 + 30 * math.log10(lat[k] + 1)
        f.rect(x0 + 14, c + 150, w_, 14, ORANGE, "none", 0, 3)
        f.text(x0 + 18 + w_, c + 162, f"{lat[k]:,} ms", 9.5, "start", "bold", DARK)
    for j, ln in enumerate(wrap(fail[k], 10, FW - 20, 2)):
        f.text(x0 + 10, c + 220 + j * 13, ln, 10, "start", "bold", RED)
    for j, ln in enumerate(wrap(metr[k], 10, FW - 20, 2)):
        f.text(x0 + 10, c + 266 + j * 13, ln, 10, "start", "bold", GREEN)
note(FX0, c + 186, "耗时按单机常见量级估（LLM 调用数百 ms 到秒级），只比相对大小", MUTED, 9.5)
# 回路
LY6 = c + 318
f.line(48, LY6 - 10, 1152, LY6 - 10, "#D5DAE1", 1, dash=True)
loops = [("Self-RAG", "生成时输出反思 token：要不要检索、相关吗、有支持吗", 5, 1, PURPLE),
         ("CRAG", "评估器给召回打三档：错 → 改走网页搜索", 3, 1, ORANGE),
         ("FLARE", "草稿里出现低置信 token → 用预测句再检索", 5, 1, BLUE),
         ("Agentic / Search-R1", "模型自己决定再改写、再搜，多轮直到答出", 5, 0, GREEN)]
for k, (nm, what, a_, b_, col) in enumerate(loops):
    yy = LY6 + 14 + k * 32
    xa, xb = FX0 + a_ * FW + FW / 2, FX0 + b_ * FW + FW / 2
    f.line(xa, yy, xa, yy + 12, col, 1.4)
    f.line(xb, yy + 12, xa, yy + 12, col, 1.4)
    f.arrow(xb, yy + 12, xb, yy, col, 1.4)
    f.text(min(xa, xb) + 12, yy + 8, f"{nm}：{what}", 10, "start", "bold", col)
y = y0 + H6F + 20

# ================= ⑦ RAG 形态与归因 =================
H6 = 420
c = f.section(y, H6, "⑦ 生成侧：经典 RAG 对检索概率边缘化；答错先查“检索到了没”，再查“用好了没”；Search-R1 用 RL 学何时搜",
              "KR.3.1 · KR.3.2 · KR.3.3 · KR.3.5")
sub(60, c + 8, "经典 RAG：对 top-k 文档按检索概率加权求和")
pz = [0.6, 0.3, 0.1]
py = [0.9, 0.4, 0.05]
for k, (a, bb, nm) in enumerate(zip(pz, py, ["A", "B", "C"])):
    yy = c + 26 + k * 32
    f.text(76, yy + 15, nm, 12, "end", "bold")
    f.rect(84, yy + 2, a * 140, 18, BLUE, "none", 0, 3)
    f.text(90 + a * 140, yy + 15, f"p(z|x) {a}", 10, "start", "bold", BLUE)
    f.rect(260, yy + 2, bb * 100, 18, GREEN, "none", 0, 3)
    f.text(266 + bb * 100, yy + 15, f"p(y|x,z) {bb}", 10, "start", "bold", GREEN)
tot = sum(a * bb for a, bb in zip(pz, py))
f.text(60, c + 136, f"p(“45 天”|x) = {' + '.join(f'{a}×{bb}' for a, bb in zip(pz, py))} = {tot:.3f}", 11, "start", "bold", INK)
note(60, c + 154, "概率示意；RAG-Token 在每个 token 上各自边缘化", MUTED, 10)
note(60, c + 172, "RETRO：2T token 检索库，7.5B ≈ 25 倍参数模型", DARK, 10.5)
note(60, c + 190, "FiD：编码器分开读、解码器融合，能用 100 段证据", DARK, 10.5)
vline(440, c + 2, c + 200)
AX = 460
sub(AX, c + 8, "失败归因：先检索指标，再生成指标")
f.box(AX, c + 24, 160, 28, "ffn", 6, sw=1.2)
f.text(AX + 80, c + 43, "Hit@k / context recall", 10.5, "middle", "bold")
f.arrow(AX + 162, c + 38, AX + 196, c + 38, RED, 1.3, "低")
f.rect(AX + 200, c + 24, 160, 28, "#FDE2E1", RED, 1.2, 6)
f.text(AX + 280, c + 43, "检索的锅：没捞到 / 排太后", 10.5, "middle", "bold", RED)
f.arrow(AX + 80, c + 54, AX + 80, c + 80, GREEN, 1.3)
f.text(AX + 88, c + 72, "高", 10.5, "start", "bold", GREEN)
f.box(AX, c + 82, 160, 28, "idx", 6, sw=1.2)
f.text(AX + 80, c + 101, "faithfulness", 10.5, "middle", "bold")
f.arrow(AX + 162, c + 96, AX + 196, c + 96, RED, 1.3, "低")
f.rect(AX + 200, c + 82, 160, 28, "#FDE2E1", RED, 1.2, 6)
f.text(AX + 280, c + 101, "生成的锅：编造 / 没用上", 10.5, "middle", "bold", RED)
note(AX, c + 132, "RAGAS 四指标 + Barnett 2024 七类失败点做检查清单", MUTED, 10)
note(AX, c + 150, "课程：14 篇规则 + 12 道题；“热情可补充常识”的提示词拉低忠实度", MUTED, 10)
note(AX, c + 168, "检索不相关时守规矩的生成器说“不确定”，faithfulness 不一定低", MUTED, 10)
vline(860, c + 2, c + 200)
CX2 = 880
sub(CX2, c + 8, "CRAG：评估器给检索打三档")
f.box(CX2, c + 24, 90, 28, "purple", 6, sw=1.2)
f.text(CX2 + 45, c + 43, "评估器", 11, "middle", "bold", PURPLE)
for k, (lab, act, col) in enumerate([("正确", "用内部文档", GREEN), ("模糊", "内部 + 网页", ORANGE), ("错误", "改走网页搜索", RED)]):
    yy = c + 66 + k * 30
    f.arrow(CX2 + 45, c + 52, CX2 + 110, yy + 9, col, 1.2)
    f.text(CX2 + 114, yy + 13, f"{lab} → {act}", 10.5, "start", "bold", col)
note(CX2, c + 172, "Self-RAG：生成时输出反思 token", MUTED, 10)
note(CX2, c + 190, "FLARE：草稿里有低概率词才去检索", MUTED, 10)
f.line(48, c + 210, 1152, c + 210, "#D5DAE1", 1, dash=True)
sub(60, c + 234, "Search-R1：推理中插入 <search>；检索返回的 token 不求梯度，奖励只看最终答案")
seq = [("想：先查政策", "idx", True), ("<search> X100 退货", "idx", True), ("返回：…X100 退货期限 45 天…", "gray", False),
       ("想：找到了", "idx", True), ("<answer> 45 天", "idx", True)]
x = 60
for s, kd, grad in seq:
    w = text_width(s, 10.5) + 20
    f.box(x, c + 250, w, 26, kd, 4, sw=1.2)
    f.text(x + w / 2, c + 267, s, 10.5, "middle", "bold", INK if grad else MUTED)
    if not grad:
        f.text(x + w / 2, c + 294, "✗ mask：不算策略梯度", 10, "middle", "bold", RED)
    x += w + 8
f.text(x + 10, c + 267, "奖励 = EM（答案精确匹配）", 11, "start", "bold", GREEN)
note(60, c + 316, "不 mask 会奖励模型“背诵”检索结果；还要罚重复搜索、过早停止", MUTED, 10)
note(600, c + 316, "Deep Research：规划 → 多轮搜索 → 带引用长报告（BrowseComp 评）", MUTED, 10)
y = y + H6 + 20

# ================= ⑦ 图 RAG 与长上下文 =================
H7 = 370
c = f.section(y, H7, "⑧ 多跳和全局问题：从问题里的实体出发在图上随机游走；全文塞进长窗口更准但贵，Self-Route 只放少数查询过去",
              "KR.3.4 · KR.3.6")
nodes = ["X100", "退货政策", "45 天", "X400", "30 天"]
pos_ = [(120, c + 50), (270, c + 110), (420, c + 50), (120, c + 170), (420, c + 170)]
edges = [(0, 2), (0, 1), (1, 2), (1, 4), (3, 1), (3, 4)]
nn = len(nodes)
adj = [[0] * nn for _ in range(nn)]
for a, bb in edges:
    adj[a][bb] = adj[bb][a] = 1
P = [[adj[i][j] / sum(adj[i]) for j in range(nn)] for i in range(nn)]
alpha = 0.15
s = [0.5, 0.5, 0, 0, 0]
pi = [1 / nn] * nn
for _ in range(200):
    pi = [(1 - alpha) * sum(pi[i] * P[i][j] for i in range(nn)) + alpha * s[j] for j in range(nn)]
for a, bb in edges:
    f.line(*pos_[a], *pos_[bb], "#9AA3B2", 1.2)
pmax = max(pi)
for k, (nm, (px, py_)) in enumerate(zip(nodes, pos_)):
    r = 12 + 22 * pi[k] / pmax
    f.dot(px, py_, r, "#FBDDE6" if s[k] else "#DCEBFA", "#CC5B83" if s[k] else BLUE, 1.6)
    f.text(px, py_ + 4, nm, 10.5, "middle", "bold")
    f.text(px, py_ + r + 14, f"π = {pi[k]:.2f}", 10, "middle", "bold", BLUE)
note(60, c + 246, f"HippoRAG：种子 = 问题实体 X100、退货政策（粉），π = (1−α)πP + αs，α = {alpha}（图示意，π 迭代算出）", MUTED, 10)
note(60, c + 264, "GraphRAG：抽实体关系 → Leiden 社区 → 社区摘要 map-reduce 答全局问题", MUTED, 10)
note(60, c + 300, "建图成本是普通入库的数倍以上", RED, 10)
note(60, c + 282, "LightRAG：图 + 向量双层、增量合并，降建图成本；先看全局 / 多跳问题占比再决定要不要建图", MUTED, 10)
vline(640, c + 2, c + H7 - 70)
SX = 660
sub(SX, c + 8, "Self-Route：先让 RAG 判断“能不能答”（比例示意）")
f.rect(SX, c + 30, 60, 40, "#FBDDE6", "#CC5B83", 1.2, 6)
f.text(SX + 30, c + 55, "100 问", 11, "middle", "bold")
f.pipe(SX + 66, c + 40, 150, 16, GREEN, "能答 → RAG")
f.pipe(SX + 66, c + 72, 150, 6, ORANGE, "")
f.text(SX + 140, c + 92, "不能答 → 全文长上下文", 10.5, "middle", "bold", ORANGE)
f.text(SX + 232, c + 44, "便宜：只送几段", 11, "start", "bold", GREEN)
f.text(SX + 232, c + 78, "贵：KV 和预填充随长度涨", 11, "start", "bold", ORANGE)
f.verdict(SX, c + 128, True, "成本大幅下降，效果接近长上下文", 11.5)
note(SX, c + 152, "检索段塞太多：效果先升后降（难负例干扰）", MUTED, 10)
note(SX, c + 170, "RULER：有效长度显著短于标称", MUTED, 10)
note(SX, c + 188, "同一文档反复问：长上下文 + 前缀缓存可能更省", MUTED, 10)
note(SX, c + 206, "M4：稀疏注意力内化检索，边界变模糊", MUTED, 10)
y = y + H7 + 20

# ================= ⑧ 多模态文档 =================
H8 = 460
c = f.section(y, H8, "⑨ 文档页：同一页“X100 退货 45 days”三条路——单向量糊掉小字，转写丢图表，ColPali 每个 patch 留一个向量",
              "KR.4.1 · KR.4.2 · KR.4.3 · KR.4.4")
PGX, PGY = 70, c + 20


def page(x, yy, hl=None):
    f.rect(x, yy, 120, 156, "#FFFFFF", GRAY, 1.2, 3)
    f.rect(x + 10, yy + 10, 100, 12, "#C3C9D3", "none", 0, 2)
    for i in range(5):
        f.rect(x + 10, yy + 32 + i * 10, 100 - (i % 3) * 14, 4, "#E3E6EB", "none", 0, 1)
    for i, hh in enumerate([30, 22, 12, 26]):
        f.rect(x + 16 + i * 22, yy + 130 - hh, 14, hh, "#BBD7F3", "none")
    f.text(x + 60, yy + 98, "X100 退货 45 days", 8.5, "middle", "bold", INK)
    if hl:
        f.rect(x + 22, yy + 89, 76, 12, "none", hl, 1.6)


page(PGX, PGY)
note(PGX + 60, PGY + 172, "第 3 页（小字 + 柱状图）", MUTED, 10, "middle")
rows8 = [("A 单向量（CLIP / SigLIP 2）", BLUE), ("B VLM 转写 → BM25", ORANGE), ("C ColPali 晚交互", GREEN)]
RX0 = 260
for k, (nm, col) in enumerate(rows8):
    yy = c + 14 + k * 92
    f.arrow(PGX + 124, PGY + 78, RX0 - 6, yy + 30, col, 1.3)
    sub(RX0, yy + 12, nm, col, 12)
# A
yy = c + 14
f.trap(RX0, yy + 46, 70, 40, 10, "ffn")
f.vec(RX0 + 76, yy + 40, n=6, kind="ffn", cell=12)
f.text(RX0 + 160, yy + 50, "整页池化成 1 个点 → 小字被平均掉", 11, "start", "bold", BLUE)
note(RX0 + 160, yy + 68, "CLIP 几乎不认字；SigLIP 2 能分清大字号近似页，真实扫描件会断崖", MUTED, 10)
# B
yy = c + 106
f.box(RX0, yy + 28, 140, 30, "attn", 5, sw=1.2)
f.text(RX0 + 70, yy + 47, "“X100 退货 45 days”", 10, "middle", "bold")
f.text(RX0 + 160, yy + 42, "细粒度文字检索强；每页入库跑 1 次 VLM", 11, "start", "bold", ORANGE)
f.text(RX0 + 160, yy + 60, "✗ 柱状图“Q3 矮一截”转成文本后柱高全丢", 10.5, "start", "bold", RED)
# C
yy = c + 198
f.cells(RX0, yy + 26, [0.1, 0.2, 0.1, 0.15, 0.1, 0.2, 0.9, 0.3, 0.1, 0.1, 0.2, 0.1, 0.15, 0.1, 0.2, 0.1], cw=14, ch=14,
        color=(62, 154, 92), vmax=1.0, hot={6}, cols=8)
pb = 1030 * 128 * 2
f.text(RX0 + 160, yy + 34, "查询词“45 days”在 1,030 个 patch 里取 max → 定位到那一小块", 11, "start", "bold", GREEN)
f.text(RX0 + 160, yy + 52, f"存储：1,030 × 128 维 × 2 B = {pb / 1024:.0f} KiB / 页（按 BF16 估）", 10.5, "start", "bold", DARK)
note(RX0 + 160, yy + 70, "ViDoRe 上显著优于 OCR+BM25 与单向量；token pooling 合并 patch 降存储", MUTED, 10)
f.line(48, c + 290, 1152, c + 290, "#D5DAE1", 1, dash=True)
sub(60, c + 314, "生成：把页面图交给 VLM，要求写出证据页码")
for k, (lab, ok) in enumerate([("Top-1 = 近似页（X400 第 3 页）", False), ("Top-3 + “依据第 X 页”", True)]):
    xx = 60 + k * 540
    f.verdict(xx, c + 344, ok, lab, 11.5)
    note(xx + 18, c + 362, "VLM 在错页上一本正经作答“30 天”" if not ok else "错页胡说能被人核对；视觉 token 随页数线性涨", RED if not ok else GREEN, 10.5)
note(60, c + 382, "照片类查询走视觉向量，文字密集页走转写或 ColPali，再 RRF 融合", MUTED, 10)
note(600, c + 382, "M3DocRAG / VisRAG 全程保留视觉信息；允许答“页面里没有”", MUTED, 10)
y = y + H8 + 20

y = lineage_panel(f, y, "KR1", "⑩")
finish(f, y, "KR1", f"账本：BM25 k1 = 1.2、b = 0.75 · RRF k = 60 · 块 256–1024 + 10–20% 重叠 · 上下文化失败率 −49% / −67% · DPR top-20 +9–19 点 · "
       f"ColBERTv2 存储 ÷6–10 · ColPali 1,030 × 128 维 ≈ {pb / 1024:.0f} KiB/页（BF16 估）· PQ 768 维 3,072 B → 96 B（配置示意）· RETRO 7.5B ≈ 25× · "
       "E5 约 2.7 亿文本对 · 示意：语料统计、玩具向量、相似度、名次、检索概率、Self-Route 比例、U 形曲线")

"""REC 推荐系统：工业链路、序列 / 图推荐到生成式推荐。
数字照抄 map.json（REC.1–REC.3）；FM / DIN / 损失梯度 / RQ 量化 / MMR / DPP / LightGCN 的玩具数值用 numpy 现算，
每级预算、嵌入 ID 数、评测分数、scaling 曲线形状为示意或估算，图上都写明。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
PINK = "#CC5B83"
f, y = start("REC", "贯穿例子：短视频 App 里一个爱看篮球的用户刷新一次——从 1 亿条视频里挑出 10 条，候选里有一条新上架的“球鞋测评”")
y = graph_panel(
    f, y, "REC", "① 图谱：级联四级各有专门模型；序列建模把“行为”变成主角；生成式与 LLM 从召回、排序两头吃掉级联",
    lanes=[("级联 · 召回与工程", 0, 1), ("级联 · 排序与重排", 1, 2), ("序列 / 图建模", 2, 3),
           ("生成式：一个模型替级联", 3, 4), ("LLM 进推荐", 4, 5)],
    pos={"REC.1.1": (0, 0), "REC.1.2": (0, 1), "REC.2.4": (0, 2), "REC.1.7": (0, 3),
         "REC.1.3": (1, 0), "REC.1.4": (1, 1), "REC.1.5": (1, 2), "REC.1.6": (1, 3),
         "REC.2.1": (2, 0), "REC.2.2": (2, 1), "REC.2.3": (2, 2), "REC.2.5": (2, 3),
         "REC.3.1": (3, 0), "REC.3.2": (3, 1), "REC.3.3": (3, 2), "REC.3.4": (3, 3),
         "REC.3.6": (4, 0), "REC.3.5": (4, 1), "REC.3.7": (4, 2)},
    edges=[("REC.1.1", "REC.1.2", "第一级：召回", "use"), ("REC.1.1", "REC.1.3", "精排用交叉模型", "use"),
           ("REC.2.4", "REC.1.2", "图嵌入当召回向量", "use"), ("REC.1.3", "REC.1.4", "再加行为序列", "evo"),
           ("REC.1.5", "REC.1.3", "塔底是交叉网络", "use"), ("REC.1.6", "REC.2.5", "多样性难离线评", "cause"),
           ("REC.1.4", "REC.2.2", "同建模行为序列", "pair"), ("REC.2.1", "REC.2.2", "自注意力替 RNN", "evo"),
           ("REC.2.2", "REC.2.3", "单向 → 双向", "evo"), ("REC.2.3", "REC.2.5", "增益来自损失", "cause"),
           ("REC.3.1", "REC.3.2", "物品写成码", "use"), ("REC.3.2", "REC.3.4", "统一召回排序", "evo"),
           ("REC.2.2", "REC.3.3", "推到超长序列", "evo"), 
           ("REC.3.5", "REC.3.6", "落地多只做特征", "evo"), ("REC.3.7", "REC.3.5", "LLM 当推荐器", "use")],
    cols=5, rows=4, card_w=178, row_gap=62, ids="REC.1–REC.3 · 19 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=10.5, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, kind="gray", col=INK, size=10.5, hot=False, weight="bold"):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, RED if hot else st, 1.6 if hot else 1, 4)
    f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", weight, col, halo=False)
    return x + w


def vline(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def hline(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


def sig(z):
    return 1 / (1 + np.exp(-z))


# ================= ② 级联流程 =================
H2 = 590
y0 = y
c = f.section(y, H2, "② 级联流程：每级候选少 10 倍、每条能花的时间多 10 倍，模型从“不交叉”一路加到“看整张列表”",
              "REC.1.1 · REC.1.2 · REC.1.6 · REC.3.4")
stg = [("召回", 1e8, 1e4, BLUE), ("粗排", 1e4, 1e3, GREEN), ("精排", 1e3, 1e2, ORANGE), ("重排", 1e2, 1e1, PURPLE)]
CX0, CW = 170, 240
cx = [CX0 + k * CW for k in range(4)]
rows2 = [("候选数", 40), ("每条预算", 112), ("模型", 186), ("用户×物品交叉", 262), ("学什么", 330), ("坑", 368)]
for nm, dy in rows2:
    H(60, c + dy + 4, nm, INK, 11.5)
    f.line(60, c + dy - 18, CX0 + 4 * CW - 10, c + dy - 18, "#EEF0F3", 0.8)
for k, (nm, a, b, col) in enumerate(stg):
    x0 = cx[k]
    f.rect(x0 + 4, c - 6, CW - 18, 22, col, "none", 0, 11, op=0.9)
    f.text(x0 + (CW - 10) / 2, c + 9, f"{nm}：{a:,.0f} → {b:,.0f}", 11, "middle", "bold", "#FFFFFF", halo=False)
# 候选数：对数漏斗
fy = c + 58
hh = lambda n: 5 * math.log10(n)  # noqa: E731
pts_top = [(cx[k], fy - hh(stg[k][1])) for k in range(4)] + [(cx[3] + CW - 14, fy - hh(10))]
pts_bot = [(xx, fy + (fy - yy)) for xx, yy in pts_top]
f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts_top + pts_bot[::-1]) + " Z", BLUE, 1, fill="#DCEBFA")
for k, n in enumerate([1e8, 1e4, 1e3, 1e2, 1e1]):
    xx = cx[k] if k < 4 else cx[3] + CW - 14
    N(xx + (4 if k < 4 else -4), fy + 4, f"1e{int(math.log10(n))}", DARK, 10, "start" if k < 4 else "end", "bold")
# 每条预算：估算 10 ms / 输入数
bud = [10e-3 / 1e8, 10e-3 / 1e4, 10e-3 / 1e3, 10e-3 / 1e2]
by0 = c + 122
for k, t in enumerate(bud):
    ww = 18 * (math.log10(t) + 11)
    f.rect(cx[k] + 4, by0 - 10, ww, 14, stg[k][3], "none", 0, 3, op=0.75)
    lab = f"{t * 1e9:.1f} ns" if t < 1e-6 else f"{t * 1e6:.0f} µs"
    N(cx[k] + 8 + ww, by0 + 1, lab, stg[k][3], 10.5, weight="bold")
N(cx[0] + 4, by0 + 22, "暴力全算只有 0.1 ns/条 → 只能 ANN 近邻检索", RED, 10)
N(cx[1] + 4, by0 + 22, "估算：每级约 10 ms ÷ 输入候选数", MUTED, 10)
# 模型 glyph
my = c + 186
# 召回：双塔
f.trap(cx[0] + 8, my - 8, 44, 30, 10, "emb")
f.trap(cx[0] + 8, my + 26, 44, 30, 10, "ffn")
f.line(cx[0] + 54, my - 8, cx[0] + 78, my + 9, GRAY, 1)
f.line(cx[0] + 54, my + 26, cx[0] + 78, my + 9, GRAY, 1)
f.dot(cx[0] + 82, my + 9, 5, "#fff", INK)
N(cx[0] + 94, my + 4, "双塔 + ANN", INK, 10.5, weight="bold")
N(cx[0] + 94, my + 20, "ItemCF / MF 多路合并", MUTED, 10)
# 粗排：双塔 + 浅交叉
f.trap(cx[1] + 8, my - 8, 44, 30, 10, "emb")
f.trap(cx[1] + 8, my + 26, 44, 30, 10, "ffn")
f.rect(cx[1] + 58, my - 4, 22, 26, "#FDEBD3", ORANGE, 1, 3)
N(cx[1] + 92, my + 4, "双塔 / COLD", INK, 10.5, weight="bold")
N(cx[1] + 92, my + 20, "轻量交叉 + 特征裁剪", MUTED, 10)
# 精排：交叉网络 + 多塔
for i in range(3):
    for j in range(3):
        f.rect(cx[2] + 8 + j * 14, my - 12 + i * 14, 12, 12, ORANGE, "none", 0, 1, op=0.35 + 0.2 * ((i + j) % 3))
for t in range(2):
    f.rect(cx[2] + 62 + t * 18, my - 12, 14, 40, "#DCEBFA", BLUE, 1, 3)
N(cx[2] + 106, my + 4, "DeepFM / DCN / DIN", INK, 10.5, weight="bold")
N(cx[2] + 106, my + 20, "+ MMoE 多目标塔", MUTED, 10)
# 重排：列表 + 互相看
for i in range(5):
    f.rect(cx[3] + 8 + i * 18, my + 4, 14, 18, "#ECE6FA", PURPLE, 1, 3)
for i in range(4):
    f.path(f"M{cx[3] + 15 + i * 18} {my + 4} Q {cx[3] + 24 + i * 18} {my - 14} {cx[3] + 33 + i * 18} {my + 4}", PURPLE, 1)
N(cx[3] + 104, my + 4, "MMR / DPP / PRM", INK, 10.5, weight="bold")
N(cx[3] + 104, my + 20, "看整张列表", MUTED, 10)
# 交叉程度：用户特征 × 物品特征 小矩阵
gy = c + 246
fill_pat = [np.zeros((3, 3)), np.array([[1, 0, 0], [0, 1, 0], [0, 0, 0]]), np.ones((3, 3)), np.ones((3, 3))]
cross_txt = ["0：两塔只在最后点积", "少量：COLD 挑重要交叉", "全部：显式 + 隐式高阶", "物品 × 物品：列表上下文"]
for k in range(4):
    for i in range(3):
        for j in range(3):
            on = fill_pat[k][i, j]
            f.rect(cx[k] + 8 + j * 12, gy + i * 12, 10, 10, stg[k][3] if on else "#F1F3F6", "none", 0, 1, op=0.8 if on else 1)
    N(cx[k] + 50, gy + 22, cross_txt[k], stg[k][3], 10, weight="bold")
goals = ["别漏：Recall，多路兜底", "向精排看齐：排序一致", "pCTR × pCVR × 时长", "整屏收益 + 多样性"]
for k, s in enumerate(goals):
    N(cx[k] + 8, c + 334, s, INK, 10.5)
for k in range(3):
    xx = cx[k + 1] - 8
    f.arrow(xx - 30, c + 372, xx + 30, c + 372, RED, 1.2)
N(cx[0] + 8, c + 376, "后级只见过前级放行的样本", RED, 10, weight="bold")
N(cx[1] + 30, c + 376, "→ 样本选择偏差 SSB", RED, 10, weight="bold")
N(cx[2] + 30, c + 376, "→ 各级目标不一致", RED, 10, weight="bold")
N(cx[3] + 30, c + 376, "→ 误差逐级累积", RED, 10, weight="bold")
hline(c + 400)
# 下：召回 logQ + OneRec 替代
H(60, c + 424, "召回细节：in-batch 负例按流行度出现 → 打分减 log p_{i}", INK, 11.5)
for k, (nm, p, col) in enumerate([("热门 p = 0.1", 0.1, ORANGE), ("冷门 p = 0.001", 0.001, BLUE)]):
    yy = c + 438 + k * 24
    N(150, yy + 13, nm, col, 10.5, "end", "bold")
    f.rect(156, yy + 1, 40 * -math.log(p) + 2, 15, col, "none", 0, 2, op=0.8)
    N(162 + 40 * -math.log(p), yy + 13, f"−log p = {-math.log(p):.2f}", col, 10, weight="bold")
N(60, c + 504, "s(u,i) = ⟨e_{u}, e_{i}⟩ − log p_{i}：热门少扣、冷门多补，YouTube 上线后成为标准做法", MUTED, 10)
vline(590, c + 410, c + H2 - 72)
OX = 610
H(OX, c + 424, "OneRec：一个 encoder-decoder 替掉上面四列", PURPLE, 11.5)
f.rect(OX, c + 436, 530, 26, "#ECE6FA", PURPLE, 1.4, 6)
N(OX + 265, c + 454, "用户历史 → MoE 解码器 → 直接生成一屏（会话级）→ 奖励模型 + 迭代 DPO", PURPLE, 10.5, "middle", "bold")
f.verdict(OX, c + 486, True, "快手线上观看时长约 +1.6%", 11)
f.stacked(OX + 230, c + 474, 200, 16, [(10.6, GREEN, ""), (89.4, "#E3E6EB", "")], show_pct=False)
N(OX + 438, c + 487, "成本 ≈ 级联 10.6%", GREEN, 10.5, weight="bold")
N(OX, c + 508, "目标统一、无级联 SSB；代价：生成要逐 token 解码", MUTED, 10)
y = y0 + H2 + 20

# ================= ③ CTR 交叉族 =================
H3 = 700
y0 = y
c = f.section(y, H3, "③ CTR 交叉族：同一对“篮球迷 × 新视频球鞋测评”——LR 不交叉、Wide 只记见过的对、FM 用隐向量泛化、DCN 加阶",
              "REC.1.3 · REC.1.4")
fld = ["用户", "视频", "时段", "类目"]
fval = ["篮球迷", "球鞋测评", "晚上", "体育"]
V = np.array([[0.9, 0.3], [0.8, 0.5], [0.1, 0.7], [0.7, 0.1]])
w0, w1 = -3.0, np.array([0.3, 0.4, 0.1, 0.2])
P = V @ V.T
H(60, c + 8, "a. 同一条样本 4 个特征（隐向量 k = 2，示意）；格子 = 模型给这一对特征的交叉项，红框 = 训练里从没一起出现过的“用户 × 视频”")
for k, (a, b) in enumerate(zip(fld, fval)):
    N(60 + k * 270, c + 30, f"{a} = {b}  v = ({V[k, 0]:.1f}, {V[k, 1]:.1f})", INK, 10.5, weight="bold")
models = [("LR", "只有一阶 w_{i}", "gray"), ("Wide&Deep", "宽侧手工交叉 + 深侧", "attn"),
          ("FM / DeepFM", "全部 ⟨v_{i}, v_{j}⟩", "ffn"), ("DCN", "x_{l+1} = x_{0}x_{l}^{T}w + b + x_{l}", "purple")]
wide = {(0, 3): 0.5}
GX0, GC = 96, 26
for m, (nm, how, kind) in enumerate(models):
    gx = GX0 + m * 268
    gy0 = c + 70
    H(gx - 36, gy0 - 8, nm, INK, 12)
    N(gx + 60, gy0 - 8, how, MUTED, 10)
    for i in range(4):
        N(gx - 4, gy0 + 22 + i * GC, fld[i], MUTED, 9.5, "end")
        N(gx + i * GC + GC / 2, gy0 + 4 + 4 * GC + 12, fld[i], MUTED, 9.5, "middle")
        for j in range(4):
            xx, yy = gx + j * GC, gy0 + 6 + i * GC
            hot = {i, j} == {0, 1}
            if i == j:
                fill, s = KIND["gray"][0], f"{w1[i]:.1f}"
            elif m == 0:
                fill, s = "#FFFFFF", ""
            elif m == 1:
                v_ = wide.get((min(i, j), max(i, j)))
                fill, s = (KIND["attn"][0], f"{v_:.1f}") if v_ else ("#FFFFFF", "0" if hot else "")
            elif m == 2:
                fill, s = KIND["ffn"][0], f"{P[i, j]:.2f}"
            else:
                fill, s = KIND["purple"][0], "✓"
            f.rect(xx, yy, GC - 2, GC - 2, fill, RED if hot else "#C3C9D3", 1.6 if hot else 0.6, 2)
            if s:
                f.text(xx + (GC - 2) / 2, yy + 16, s, 9 if len(s) > 3 else 9.5, "middle", "bold", RED if (hot and m < 2) else INK, halo=False)
    tx = gx + 4 * GC + 8
    if m == 0:
        N(tx, gy0 + 30, "对角 = 一阶权重", MUTED, 10)
        N(tx, gy0 + 46, "没有任何交叉", RED, 10, weight="bold")
    elif m == 1:
        N(tx, gy0 + 30, "用户×类目 见过", ORANGE, 10, weight="bold")
        N(tx, gy0 + 46, "→ 记住 0.5", ORANGE, 10)
        N(tx, gy0 + 62, "用户×视频 没见过", RED, 10, weight="bold")
        N(tx, gy0 + 78, "→ 只能是 0", RED, 10)
    elif m == 2:
        N(tx, gy0 + 30, "没见过也能算：", BLUE, 10, weight="bold")
        N(tx, gy0 + 46, f"⟨v_{{用户}}, v_{{视频}}⟩ = {P[0, 1]:.2f}", BLUE, 10, weight="bold")
        N(tx, gy0 + 62, "O(kn) 算完全部对", MUTED, 10)
    else:
        for l_ in range(3):
            f.rect(tx, gy0 + 20 + l_ * 22, 22 + l_ * 18, 16, PURPLE, "none", 0, 3, op=0.35 + 0.2 * l_)
            N(tx + 28 + l_ * 18, gy0 + 32 + l_ * 22, f"第 {l_ + 1} 层 → {l_ + 2} 阶", PURPLE, 10, weight="bold")
# b. 同一坐标：这一对的贡献与 pCTR
lin = w0 + w1.sum()
pair_c = [0.0, 0.0, P[0, 1], P[0, 1]]
other = [0.0, 0.5 + 0.3, P[np.triu_indices(4, 1)].sum() - P[0, 1], P[np.triu_indices(4, 1)].sum() - P[0, 1] + 0.3]
logits = [lin + a + b for a, b in zip(pair_c, other)]
pct = sig(np.array(logits))
by = c + 230
hline(by - 14)
H(60, by + 6, "b. 同一坐标比四个模型：“用户 × 视频”这一对贡献的 logit（左）和最终 pCTR（右）")
labs = ["LR", "Wide&Deep", "FM", "DeepFM"]
cols_ = [GRAY, ORANGE, BLUE, GREEN]
BX, BW_, BH = 90, 70, 110
f.line(BX - 10, by + 26 + BH, BX + 4 * 92, by + 26 + BH, GRAY, 1)
for k in range(4):
    hgt = BH * pair_c[k] / 1.0
    f.rect(BX + k * 92, by + 26 + BH - hgt, BW_, max(hgt, 1.5), cols_[k], "none", 0, 3, op=0.85)
    N(BX + k * 92 + BW_ / 2, by + 20 + BH - hgt, f"{pair_c[k]:.2f}", cols_[k], 10.5, "middle", "bold")
    N(BX + k * 92 + BW_ / 2, by + 42 + BH, labs[k], INK, 10, "middle", "bold")
N(BX, by + 182, "LR / Wide 对新视频给 0：记忆派泛化不到没见过的对", RED, 10.5, weight="bold")
PX = 540
f.line(PX - 10, by + 26 + BH, PX + 4 * 92, by + 26 + BH, GRAY, 1)
for k in range(4):
    hgt = BH * pct[k] / 0.8
    f.rect(PX + k * 92, by + 26 + BH - hgt, BW_, hgt, cols_[k], "none", 0, 3, op=0.85)
    N(PX + k * 92 + BW_ / 2, by + 20 + BH - hgt, f"{pct[k]:.3f}", cols_[k], 10.5, "middle", "bold")
    N(PX + k * 92 + BW_ / 2, by + 42 + BH, labs[k], INK, 10, "middle", "bold")
N(PX, by + 182, f"logit = {w0} + Σw_{{i}}x_{{i}} + 交叉项（+ 深侧 0.3，示意）→ σ(·)", MUTED, 10)
RX = 940
vline(RX - 16, by, by + 190)
H(RX, by + 6, "c. 谁改了谁的弱点", INK, 11.5)
imp = [("Wide&Deep 2016", "补 LR 无交叉：手工交叉", "Google Play 上线"),
       ("FM 2010 / FFM", "补手工：隐向量泛化", "O(kn) 全部二阶"),
       ("DeepFM 2017", "补 Wide 手工：共享嵌入", "端到端免特征工程"),
       ("DCN-V2 2021", "补 FM 只二阶：矩阵 W", "Google 多系统采用")]
for k, (a, b, e) in enumerate(imp):
    yy = by + 24 + k * 40
    N(RX, yy + 4, a, PURPLE, 10.5, weight="bold")
    N(RX, yy + 18, b, INK, 10)
    N(RX, yy + 32, "→ " + e, GREEN, 10, weight="bold")
N(RX, by + 190, "线上 0.1% AUC 即显著收益", DARK, 10, weight="bold")
# d. DIN
dy = c + 440
hline(dy - 14)
H(60, dy + 6, "d. 兴趣建模：候选“球鞋测评”去问同一段 5 条历史，三种加权法（2 维嵌入：运动, 生活，示意）")
hist = ["篮球集锦", "猫咪", "球鞋开箱", "做饭", "NBA 新闻"]
HV = np.array([[0.8, 0.1], [0.0, 0.9], [0.95, 0.2], [0.1, 0.8], [0.7, 0.0]])
vA = np.array([0.9, 0.15])
din = HV @ vA
soft = np.exp(din) / np.exp(din).sum()
avg = np.full(5, 0.2)
GX = 90
for k, (lab, col) in enumerate([("平均池化", GRAY), ("softmax 注意力", BLUE), ("DIN 不归一化", ORANGE)]):
    f.rect(GX + k * 130, dy + 22, 10, 10, col, "none", 0, 2)
    N(GX + 14 + k * 130, dy + 31, lab, col, 10, weight="bold")
f.line(GX - 6, dy + 116, GX + 5 * 100, dy + 116, GRAY, 1)
for k in range(5):
    for t, (arr, col) in enumerate([(avg, GRAY), (soft, BLUE), (din, ORANGE)]):
        hgt = 80 * arr[k]
        f.rect(GX + k * 100 + t * 24, dy + 116 - hgt, 20, hgt, col, "none", 0, 2, op=0.85)
        N(GX + k * 100 + t * 24 + 10, dy + 112 - hgt, f"{arr[k]:.2f}", col, 8.5, "middle", "bold")
    N(GX + k * 100 + 34, dy + 132, hist[k], INK, 10, "middle", "bold")
vecs = [("平均", avg @ HV, GRAY), ("softmax", soft @ HV, BLUE), ("DIN", din @ HV, ORANGE)]
for k, (nm, vv, col) in enumerate(vecs):
    N(GX + k * 180, dy + 156, f"{nm}：v_{{U}} = ({vv[0]:.2f}, {vv[1]:.2f})", col, 10, weight="bold")
N(GX, dy + 174, "DIN 不做 softmax：相关历史越多 v_{U} 越大，保留兴趣强度；softmax 在小 logit 下几乎等于平均", MUTED, 10)
SX = 640
vline(SX - 16, dy, dy + 180)
H(SX, dy + 30, "上万条终身行为：先检索再注意力", INK, 11.5)
f.chain(SX, dy + 42, ["1 万条历史", "GSU 类目 / 向量检索", "top-K", "ESU 目标注意力"], GREEN, 16, 10.5)
f.chain(SX, dy + 78, ["DIN 目标注意力", "DIEN：GRU + AUGRU 演化", "SIM 检索", "ETA 端到端检索"], PURPLE, 14, 10)
f.verdict(SX, dy + 130, True, "DIN：阿里展示广告 CTR 提升约 10%", 11)
f.verdict(SX, dy + 152, False, "DIEN 串行 RNN 推理延迟 → 工业上改注意力或截断", 11)
f.verdict(SX, dy + 174, True, "SIM：终身行为序列进入线上 CTR 模型", 11)
y = y0 + H3 + 20

# ================= ④ 序列推荐 =================
H4 = 580
y0 = y
c = f.section(y, H4, "④ 序列推荐：三种模型在同一段序列上“谁能看见谁”不同；真正拉开差距的是损失——全量 softmax 把梯度给难负例",
              "REC.2.1 · REC.2.2 · REC.2.3")
seq = ["集锦", "球鞋", "NBA", "开箱", "湖人", "下一个"]
NS = 6
CS = 22
H(60, c + 8, "a. 同一段 6 步序列：行 = 第 i 步的输出，列 = 它用得上的第 j 步输入；深浅 = 信息还剩多少（GRU 按 0.6^{i−j} 衰减，示意）")
grids = [("GRU4Rec：逐步压进隐状态", BLUE, "gru"), ("SASRec：因果 mask", ORANGE, "causal"), ("BERT4Rec：双向 + [mask]", GREEN, "bi")]
for g, (nm, col, kind) in enumerate(grids):
    gx = 112 + g * 280
    gy = c + 50
    H(gx - 52, gy - 6, nm, col, 11.5)
    rgb = tuple(int(col[i:i + 2], 16) for i in (1, 3, 5))
    for i in range(NS):
        lab = seq[i] if not (kind == "bi" and i in (2, 5)) else "[mask]"
        N(gx - 4, gy + 16 + i * CS, lab, RED if lab == "[mask]" else MUTED, 9.5, "end", "bold" if lab == "[mask]" else "normal")
        for j in range(NS):
            if kind == "gru":
                a = 0.6 ** (i - j) if j <= i else 0
            elif kind == "causal":
                a = 1.0 if j <= i else 0
            else:
                a = 0.15 if j in (2, 5) else 1.0
            fill = f"rgba{(*rgb, round(max(a, 0) * 0.85, 2))}" if a > 0 else "#F1F3F6"
            f.rect(gx + j * CS, gy + 4 + i * CS, CS - 2, CS - 2, fill, "none", 0, 2)
    for j in range(NS):
        N(gx + j * CS + CS / 2 - 1, gy - 2 + NS * CS + 22, str(j + 1), MUTED, 9, "middle")
    sx = gx + NS * CS + 8
    if kind == "gru":
        N(sx, gy + 20, "串行：第 6 步要等", BLUE, 10, weight="bold")
        N(sx, gy + 36, "前 5 步算完", BLUE, 10)
        N(sx, gy + 60, "远处信息变淡", MUTED, 10)
    elif kind == "causal":
        N(sx, gy + 20, "并行算全部位置", ORANGE, 10, weight="bold")
        N(sx, gy + 36, "每步预测下一个", ORANGE, 10)
        N(sx, gy + 60, "监督信号 5 个", ORANGE, 10, weight="bold")
    else:
        N(sx, gy + 20, "训练：随机遮中间", GREEN, 10, weight="bold")
        N(sx, gy + 36, "推理：遮末位", RED, 10, weight="bold")
        N(sx, gy + 60, "监督信号 ≈ 掩码数", GREEN, 10, weight="bold")
        N(sx, gy + 76, "训练/推理分布不同", RED, 10)
# b. 损失：同一坐标看梯度给了谁
by = c + 236
hline(by - 14)
H(60, by + 6, "b. 同一个打分分布（1,000 个物品，按当前分数排序，示意），一步训练里每个负例被往下压的力度")
Ni = 1000
rank = np.arange(1, Ni + 1)
s = 6.0 - 1.4 * np.log(rank)
s_pos = 4.0
ex = np.exp(np.concatenate([[s_pos], s]))
g_ce = ex[1:] / ex.sum()
g_b1 = sig(s) / Ni
g_b256 = 256 * sig(s) / Ni
PX0, PX1, PY0, PY1 = 110, 640, by + 26, by + 196
lx = lambda r: PX0 + math.log10(r) / 3 * (PX1 - PX0)  # noqa: E731
ly = lambda v: PY0 + (-(math.log10(max(v, 1e-7))) - 0) / 7 * (PY1 - PY0)  # noqa: E731
for v in [1, 1e-2, 1e-4, 1e-6]:
    f.line(PX0, ly(v), PX1, ly(v), "#EEF0F3", 0.8)
    N(PX0 - 6, ly(v) + 4, f"{v:g}", MUTED, 9.5, "end")
for r in [1, 10, 100, 1000]:
    N(lx(r), PY1 + 14, f"第 {r}", MUTED, 9.5, "middle")
f.rect(PX0, PY0, lx(10) - PX0, PY1 - PY0, "#FDE2E1", "none", 0, 0, op=0.5)
N(PX0 + 4, PY1 - 6, "难负例", RED, 9.5, weight="bold")
idx = np.unique(np.round(np.logspace(0, 3, 60)).astype(int)) - 1
for arr, col, lab, dash in [(g_ce, GREEN, "全量 softmax CE", False), (g_b256, PURPLE, "BCE 256 负例", True), (g_b1, GRAY, "BCE 1 负例", True)]:
    poly([(lx(rank[i]), ly(arr[i])) for i in idx], col, 2.4 if not dash else 1.8, dash)
for k, (lab, col, dash) in enumerate([("全量 softmax CE：梯度 = softmax 概率，压前几名", GREEN, False), ("BCE 256 负例：σ(s)·256/N 均匀摊", PURPLE, True),
                                     ("BCE 1 负例：期望只剩 σ(s)/N", GRAY, True)]):
    lx0 = PX0 + [0, 300, 530][k]
    f.line(lx0, PY1 + 34, lx0 + 22, PY1 + 34, col, 2, dash=dash)
    N(lx0 + 28, PY1 + 38, lab, col, 10, weight="bold")
N(PX0 + 4, PY0 + 12, "期望梯度（对数）", MUTED, 9.5)
top_ce, top_b1 = g_ce[:10].sum() / g_ce.sum(), g_b1[:10].sum() / g_b1.sum()
RX = 680
vline(RX - 16, by, by + 225)
H(RX, by + 30, "前 10 名难负例拿到的梯度份额（本例算得）", INK, 11.5)
for k, (nm, v, col) in enumerate([("全量 softmax CE", top_ce, GREEN), ("BCE 随机负例", top_b1, GRAY)]):
    yy = by + 44 + k * 28
    N(RX + 110, yy + 13, nm, col, 10.5, "end", "bold")
    f.rect(RX + 116, yy + 1, 240 * v + 2, 16, col, "none", 0, 3, op=0.85)
    N(RX + 122 + 240 * v, yy + 13, f"{v * 100:.0f}%", col, 10.5, weight="bold")
N(RX, by + 120, "BCE 把力气花在早就排在后面的简单负例上 → 头部物品分不开", MUTED, 10)
f.verdict(RX, by + 146, True, "SASRec 改 CE：效果超 BERT4Rec，训练也更快", 11)
f.verdict(RX, by + 170, False, "BERT4Rec 的领先：主要来自 softmax 损失 + 更长训练", 11)
f.verdict(RX, by + 194, True, "GRU4Rec：会话推荐显著超过 ItemKNN；BPR-max 后 Recall@20 显著提升", 10.5)
f.chain(60, by + 252, ["FPMC：只看上一步", "GRU4Rec", "SASRec 自注意力", "BERT4Rec 双向", "SASRec + CE 反超（2023）"], PURPLE, 14, 10)
y = y0 + H4 + 20

# ================= ⑤ 生成式召回 =================
H5 = 740
y0 = y
c = f.section(y, H5, "⑤ 生成式召回：同一批物品，双塔按点积查向量库；TIGER 把物品写成语义码逐位生成，参数与物品数脱钩",
              "REC.1.2 · REC.3.1 · REC.3.2 · REC.3.3 · REC.1.7")
items = np.array([[0.9, 0.8], [1.1, 0.6], [0.8, 0.5], [1.2, 0.9],
                  [-0.7, 0.9], [-0.9, 0.6], [-0.5, 0.7],
                  [0.1, -0.9], [0.3, -0.7], [-0.1, -1.1], [0.0, -0.6], [1.0, -0.2]])
inames = ["球鞋A", "球鞋B", "开箱", "球鞋C", "猫1", "猫2", "狗", "做饭1", "做饭2", "烘焙", "甜点", "NBA"]
q = np.array([0.8, 0.55])
score = items @ q
top3 = list(np.argsort(-score)[:3])
# RQ：两层 k-means（numpy）


def kmeans(X, init, it=10):
    C = X[init].copy()
    for _ in range(it):
        a = np.argmin(((X[:, None] - C[None]) ** 2).sum(-1), 1)
        for k in range(len(C)):
            if (a == k).any():
                C[k] = X[a == k].mean(0)
    return C, np.argmin(((X[:, None] - C[None]) ** 2).sum(-1), 1)


C1, a1 = kmeans(items, [0, 4, 7])
R1 = items - C1[a1]
C2, a2 = kmeans(R1, [int(np.argmax(R1[:, 0])), int(np.argmin(R1[:, 0])), int(np.argmax(R1[:, 1])), int(np.argmin(R1[:, 1]))])
R2 = R1 - C2[a2]
codes = list(zip(a1.tolist(), a2.tolist()))
ccol = [ORANGE, BLUE, GREEN]
H(60, c + 8, "a. 双塔 + ANN：用户向量 q 与每个物品点积，取前 3（2 维示意，numpy 算）")
H(620, c + 8, "b. RQ 语义码：第 1 层 k-means 定大类，残差再量化一层（numpy 算）")


def scatter(ox, oy, sc=95):
    f.line(ox - 1.4 * sc, oy, ox + 1.4 * sc, oy, "#E3E6EB")
    f.line(ox, oy - 1.2 * sc, ox, oy + 1.2 * sc, "#E3E6EB")
    return lambda p: (ox + p[0] * sc, oy - p[1] * sc)


O1 = (300, c + 160)
T = scatter(*O1)
thr = score[top3[-1]]
d = np.array([-q[1], q[0]]) / np.linalg.norm(q)
base = q / (q @ q) * thr
p1, p2 = T(base + 0.9 * d), T(base - 1.0 * d)
f.line(*p1, *p2, RED, 1.2, dash=True)
N(p2[0] + 4, p2[1] + 4, f"q·x = {thr:.2f}", RED, 9.5, weight="bold")
f.arrow(*T((0, 0)), *T(q), PINK, 2.2)
N(T(q)[0] - 30, T(q)[1] - 8, "q 用户", PINK, 10.5, "middle", "bold")
for i, p in enumerate(items):
    xx, yy = T(p)
    on = i in top3
    f.dot(xx, yy, 6 if on else 4.5, GREEN if on else "#FFFFFF", GREEN if on else GRAY, 1.6 if on else 1)
    N(xx + 8, yy + 4, inames[i], GREEN if on else MUTED, 9.5, weight="bold" if on else "normal")
N(80, c + 290, f"前 3：{'、'.join(inames[i] for i in top3)}（点积 {', '.join(f'{score[i]:.2f}' for i in top3)}）", GREEN, 10.5, weight="bold")
N(80, c + 308, "每个物品一行嵌入，必须存表 + 建 HNSW / IVF-PQ 索引", MUTED, 10)
O2 = (850, c + 160)
T2 = scatter(*O2)
for i, p in enumerate(items):
    xx, yy = T2(p)
    f.dot(xx, yy, 5, ccol[a1[i]], ccol[a1[i]], 1)
    N(xx + 8, yy + 4, f"{inames[i]} ({a1[i]},{a2[i]})", ccol[a1[i]], 9.5, weight="bold")
for k, cc in enumerate(C1):
    xx, yy = T2(cc)
    f.ellipse(xx, yy, 9, 9, "none", ccol[k], 1.6, dash=True)
dup = {cd for cd in codes if codes.count(cd) > 1}
N(640, c + 290, f"残差范数：第 1 层后 {np.linalg.norm(R1, axis=1).mean():.2f} → 第 2 层后 {np.linalg.norm(R2, axis=1).mean():.2f}（平均）",
  PURPLE, 10.5, weight="bold")
N(640, c + 308, f"撞码 {len(dup)} 组 → 末尾加 1 位去冲突码；相似物品共享前缀（虚线圈 = 第 1 层码字）", MUTED, 10)
# c. 前缀树生成
ty = c + 340
hline(ty - 14)
H(60, ty + 6, "c. TIGER 生成：P(物品 | 历史) = P(c_{1}) · P(c_{2} | c_{1})，beam = 2，前缀树挡掉不存在的码（概率示意）")
pc1 = [0.7, 0.1, 0.2]
root = (90, ty + 98)
f.dot(*root, 7, "#fff", GRAY)
used = sorted(set(codes))
nodes1 = {k: (230, ty + 46 + k * 52) for k in range(3)}
for k, (xx, yy) in nodes1.items():
    on = k in (0, 2)
    f.line(root[0] + 7, root[1], xx - 14, yy, GREEN if on else GRAY, 2 if on else 1)
    f.dot(xx, yy, 13, KIND["purple"][0], ccol[k], 1.6)
    N(xx, yy + 4, str(k), ccol[k], 11, "middle", "bold")
    N((root[0] + xx) / 2 + 4, (root[1] + yy) / 2 - 4, f"{pc1[k]}", GREEN if on else MUTED, 9.5, "middle", "bold")
x2 = 400
pc2 = {(0, 0): 0.4, (0, 1): 0.25, (0, 2): 0.15, (0, 3): 0.2, (2, 0): 0.5, (2, 1): 0.2, (2, 2): 0.2, (2, 3): 0.1}
row = 0
best = sorted([(pc1[a] * pc2.get((a, b), 0), a, b) for a, b in pc2], reverse=True)[:2]
for a in (0, 2):
    for b in range(4):
        yy = ty + 22 + row * 20
        row += 1
        ok = (a, b) in used
        sel = any(a == ba and b == bb for _, ba, bb in best) and ok
        f.line(nodes1[a][0] + 13, nodes1[a][1], x2 - 10, yy, GREEN if sel else (GRAY if ok else RED), 1.6 if sel else 0.8, dash=not ok)
        f.dot(x2, yy, 8, KIND["purple"][0] if ok else "#FFFFFF", PURPLE if ok else RED, 1.2)
        nm = "、".join(inames[i] for i, cd in enumerate(codes) if cd == (a, b))
        txt = f"({a},{b}) {nm}  p = {pc1[a] * pc2[(a, b)]:.2f}" if ok else f"({a},{b}) 不存在 → 屏蔽"
        N(x2 + 14, yy + 4, txt, GREEN if sel else (INK if ok else RED), 9.5, weight="bold" if sel or not ok else "normal")
N(60, ty + 196, "beam 数 = 一次召回的候选数", MUTED, 10)
N(260, ty + 196, "TIGER：Amazon 三个数据集 Recall@5、NDCG@5 超 SASRec", DARK, 10.5, weight="bold")
N(60, ty + 216, "生成式检索源头：DSI 可微搜索索引（2022）；冷启动物品按内容编码即可被生成", MUTED, 10)
# d. 参数量
MX = 690
vline(MX - 16, ty, ty + 220)
H(MX, ty + 30, "d. 存物品要多少参数（d = 64、FP32，估算）", INK, 11.5)
tab = 1e8 * 64 * 4
cbk = 3 * 256 * 64 * 4
for k, (nm, v, col) in enumerate([("ID 嵌入表 1 亿行", tab, RED), ("3 层 × 256 码本", cbk, GREEN)]):
    yy = ty + 44 + k * 30
    N(MX + 120, yy + 13, nm, col, 10.5, "end", "bold")
    ww = 30 * math.log10(v) - 120
    f.rect(MX + 126, yy + 1, ww, 16, col, "none", 0, 3, op=0.8)
    N(MX + 132 + ww, yy + 13, f"{v / 1e9:.1f} GB" if v > 1e9 else f"{v / 1e3:.0f} KB", col, 10.5, weight="bold")
N(MX, ty + 124, f"码本与物品数无关；256³ = {256 ** 3:,} 个码位", PURPLE, 10.5, weight="bold")
N(MX, ty + 142, "坑：码本坍塌、ID 冲突；协同信号要另外融进码", MUTED, 10)
N(MX, ty + 160, "RQ-VAE → RQ-Kmeans（OneRec）：码本利用率更好", MUTED, 10)
# e. HSTU scaling + 之后的改进
ey = c + 600
hline(ey - 14)
H(60, ey + 6, "e. 之后的改进（每条对着前者一个弱点）")
imp = [("HSTU 2024", "DLRM 加算力很快饱和 → 生成式序列转导、无 softmax 的逐点注意力", "1.5 万亿参数上线 Meta，+12.4%；8192 长度快 5.3–15.2×", BLUE),
       ("OneRec 2025", "TIGER 只做召回 → 会话级生成 + 偏好对齐，召回排序合一", "观看时长 +1.6%，成本 ≈ 10.6%", PURPLE)]
for k, (nm, what, eff, col_) in enumerate(imp):
    by_ = ey + 18 + k * 28
    f.rect(60, by_, 110, 22, col_, "none", 0, 11, op=0.14)
    N(70, by_ + 15, nm, col_, 10.5, weight="bold")
    N(180, by_ + 15, what, INK, 10.5)
    N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
y = y0 + H5 + 20

# ================= ⑥ 多目标 + 重排 =================
H6 = 470
y0 = y
c = f.section(y, H6, "⑥ 排完以后：ESMM 在全部曝光上学 CTR × CVR；同一批 6 个候选，Top-k 扎堆球鞋，MMR / DPP 用相似度把它们拆开",
              "REC.1.5 · REC.1.6")
H(60, c + 8, "a. 样本空间：CVR 只在点击里有标签（样本数示意）")
f.rect(60, c + 26, 220, 140, "#F6F7F9", GRAY, 1.2, 6)
N(70, c + 44, "曝光 1,000（线上推理在这里）", GRAY, 10.5, weight="bold")
f.rect(100, c + 60, 140, 90, "#DCEBFA", BLUE, 1.2, 6)
N(110, c + 78, "点击 50", BLUE, 10.5, weight="bold")
f.rect(140, c + 96, 60, 40, "#DFF3E4", GREEN, 1.2, 6)
N(170, c + 121, "转化 5", GREEN, 10.5, "middle", "bold")
ctr, cvr = 50 / 1000, 5 / 50
f.verdict(60, c + 190, False, "朴素 CVR：只在 50 个点击上训，推理却对 1,000 个曝光打分", 10.5)
f.verdict(60, c + 212, True, f"ESMM：pCTCVR = pCTR × pCVR = {ctr} × {cvr} = {ctr * cvr:.3f}", 10.5)
N(60, c + 232, "两塔都在全曝光上有监督；CVR 塔靠 CTCVR 间接学", MUTED, 10)
MX = 330
H(60, c + 260, "MMoE：每个目标一个门控选专家（线宽 = 门控，示意）", INK, 11)
for e in range(3):
    f.rect(MX - 270 + e * 60, c + 350, 48, 26, "#DCEBFA", BLUE, 1.2, 5)
    N(MX - 246 + e * 60, c + 368, f"专家 {e + 1}", BLUE, 10, "middle", "bold")
for g, (nm, ws_, col) in enumerate([("点击", [0.6, 0.3, 0.1], ORANGE), ("时长", [0.1, 0.3, 0.6], GREEN)]):
    tx = MX - 250 + g * 120
    f.rect(tx, c + 276, 60, 24, "#FFFFFF", col, 1.4, 12)
    N(tx + 30, c + 293, nm, col, 10.5, "middle", "bold")
    for e, wv in enumerate(ws_):
        f.line(tx + 30, c + 300, MX - 246 + e * 60, c + 350, col, 0.5 + wv * 5)
N(MX - 270, c + 398, "PLE：共享 + 任务专属专家，缓解跷跷板；融合 ∏ p_{k}^{w}", MUTED, 10)
vline(370, c + 2, c + H6 - 72)
# 重排对比
RX = 390
H(RX, c + 8, "b. 同一批候选（3 维嵌入：球鞋, 比赛, 宠物；相关度 r 示意），三种方法挑 3 条（numpy 算）")
cn = ["球鞋测评①", "球鞋测评②", "球鞋开箱", "湖人比赛", "NBA 新闻", "搞笑猫"]
r = np.array([0.95, 0.92, 0.90, 0.80, 0.75, 0.50])
E = np.array([[1, 0.1, 0], [1, 0.15, 0], [0.95, 0.25, 0], [0.2, 1, 0], [0.3, 0.95, 0.05], [0, 0.05, 1]], float)
E /= np.linalg.norm(E, axis=1, keepdims=True)
S = E @ E.T
for i in range(6):
    N(RX + 74, c + 46 + i * 22, cn[i], INK, 10, "end")
    N(RX + 80 + i * 22 + 10, c + 32, str(i + 1), MUTED, 9, "middle")
    N(RX + 80 + 6 * 22 + 8, c + 46 + i * 22, f"r = {r[i]:.2f}", MUTED, 9.5)
f.cells(RX + 80, c + 32 + 1, [float(v) for v in S.flatten()], cw=20, ch=20, gap=2, cols=6, color=(124, 92, 196), vmax=1)
N(RX + 80, c + 182, "相似度矩阵 S = cos（越深越像）", MUTED, 9.5)


def topk():
    return list(np.argsort(-r)[:3])


def mmr(lam=0.6):
    sel = [int(np.argmax(r))]
    while len(sel) < 3:
        rest = [i for i in range(6) if i not in sel]
        sel.append(max(rest, key=lambda i: lam * r[i] - (1 - lam) * max(S[i, j] for j in sel)))
    return sel


L = np.diag(r) @ S @ np.diag(r)


def dpp():
    sel = []
    while len(sel) < 3:
        rest = [i for i in range(6) if i not in sel]
        sel.append(max(rest, key=lambda i: np.linalg.det(L[np.ix_(sel + [i], sel + [i])])))
    return sel


meths = [("Top-k 按 r", topk(), GRAY), ("MMR λ = 0.6", mmr(), BLUE), ("DPP 贪心", dpp(), GREEN)]
MX2 = 700
for k, (nm, sel, col) in enumerate(meths):
    yy = c + 36 + k * 50
    H(MX2, yy + 14, nm, col, 11)
    for j, i in enumerate(sel):
        cell(MX2 + 90 + j * 86, yy, 82, 22, cn[i], "gray" if col == GRAY else ("ffn" if col == BLUE else "idx"), INK, 9.5)
    ss = [S[a, b] for a in sel for b in sel if a < b]
    det = np.linalg.det(L[np.ix_(sel, sel)])
    N(MX2 + 90, yy + 38, f"Σr = {r[sel].sum():.2f} · 平均相似度 {np.mean(ss):.2f} · det(L_{{Y}}) = {det:.3f}", col, 9.5, weight="bold")
N(MX2, c + 194, "MMR：λ·r − (1−λ)·与已选最大相似度，逐个挑", MUTED, 10)
N(MX2, c + 212, "DPP：det(L_{Y}) = 平行体体积²，又相关又不像才大", MUTED, 10)
N(MX2, c + 230, "Top-k 三条几乎共线 → det ≈ 0；本例 MMR 与 DPP 挑出同一组", PURPLE, 10, weight="bold")
hline(c + 246)
H(RX, c + 266, "c. 谁改了谁的弱点", INK, 11.5)
imp = [("MMR 1998", "精排逐条打分会扎堆 → 贪心扣掉与已选的相似度", "简单有效，至今常用"),
       ("快速贪心 DPP 2018", "MMR 只看最像的一个 → 行列式看整个集合", "可线上实时；YouTube DPP 上线"),
       ("PRM 2019", "DPP 只用两两相似 → Transformer 看整张列表上下文", "淘宝推荐上线，列表级重排成主流"),
       ("生成-评估式重排", "单个列表 → 生成多个候选列表再由评估器挑", "把重排变成列表生成")]
for k, (a, b, e) in enumerate(imp):
    yy = c + 284 + k * 26
    f.rect(RX, yy, 130, 20, PURPLE, "none", 0, 10, op=0.12)
    N(RX + 8, yy + 14, a, PURPLE, 10, weight="bold")
    N(RX + 140, yy + 14, b, INK, 10)
    N(1140, yy + 14, "→ " + e, GREEN, 10, "end", "bold")
y = y0 + H6 + 20

# ================= ⑦ 图推荐 + 评测 + 嵌入工程 =================
H7 = 450
y0 = y
c = f.section(y, H7, "⑦ 图推荐与评测：LightGCN 只做“按度归一化的邻居求和”再把各层平均；离线评测要全量排序、按时间切分",
              "REC.2.4 · REC.2.5 · REC.1.7")
users = {"u1": (190, c + 60), "u2": (190, c + 150)}
gitems = {"i1 集锦": (360, c + 40), "i2 球鞋": (360, c + 105), "i3 猫": (360, c + 170)}
EG = [("u1", "i1 集锦"), ("u1", "i2 球鞋"), ("u2", "i2 球鞋"), ("u2", "i3 猫")]
deg = {}
for a, b in EG:
    deg[a] = deg.get(a, 0) + 1
    deg[b] = deg.get(b, 0) + 1
e0 = {"u1": 0.2, "u2": -0.4, "i1 集锦": 1.0, "i2 球鞋": 0.6, "i3 猫": -1.0}
nb = {k: [] for k in e0}
for a, b in EG:
    nb[a].append(b)
    nb[b].append(a)
e1 = {k: sum(e0[j] / math.sqrt(deg[k] * deg[j]) for j in nb[k]) for k in e0}
e2 = {k: sum(e1[j] / math.sqrt(deg[k] * deg[j]) for j in nb[k]) for k in e0}
efin = {k: (e0[k] + e1[k] + e2[k]) / 3 for k in e0}
for a, b in EG:
    f.line(*users[a], *gitems[b], "#9AA3B2", 1.2)
for k, (px, py) in {**users, **gitems}.items():
    isu = k in users
    f.dot(px, py, 16, "#FBDDE6" if isu else "#DCEBFA", PINK if isu else BLUE, 1.4)
    f.text(px, py + 4, k.split()[0], 10.5, "middle", "bold")
    if not isu:
        N(px + 22, py + 4, k.split()[1], BLUE, 10.5, weight="bold")
for k, (px, py) in users.items():
    N(px - 22, py - 2, f"e⁰ {e0[k]:+.1f}", MUTED, 10, "end", "bold")
    N(px - 22, py + 12, f"e¹ {e1[k]:+.2f}", BLUE, 10, "end", "bold")
    N(px - 22, py + 26, f"终 {efin[k]:+.2f}", GREEN, 10, "end", "bold")
N(60, c + 208, "e_{u}^{(k+1)} = Σ e_{i}^{(k)} / √(|N_{u}||N_{i}|)；终 = (e⁰ + e¹ + e²) / 3（1 维示意）", INK, 10.5)
N(60, c + 226, "NGCF 每层有变换矩阵 + 激活；LightGCN 全删 → Recall@20 约 +16%、训练更快", GREEN, 10.5, weight="bold")
N(60, c + 244, "PinSage：随机游走选重要邻居，30 亿节点上线；SGL / SimGCL 加噪对比学习", MUTED, 10)
vline(520, c + 2, c + 260)
EX = 540
H(EX, c + 8, "同两个模型，换评测方式结论会翻（分数示意）", INK, 12)
for k, (nm, a, b) in enumerate([("采样 100 负例 HR@10", 0.62, 0.58), ("全量排序 HR@10", 0.11, 0.14)]):
    yy = c + 30 + k * 60
    N(EX + 140, yy + 14, nm, INK, 11, "end", "bold")
    for j, (v, col, lab) in enumerate([(a, ORANGE, "新模型"), (b, BLUE, "调好的基线")]):
        f.rect(EX + 148, yy + j * 20, v * 300, 16, col, "none", 0, 3)
        N(EX + 154 + v * 300, yy + j * 20 + 13, f"{lab} {v}", col, 10, weight="bold")
f.verdict(EX, c + 160, False, "采样指标是有偏估计，偏差随模型变 → 排序会翻（Krichene 2020）", 11)
N(EX, c + 178, "Dacrema 2019：多数神经方法没稳定超过调好的简单基线", MUTED, 10)
H(EX, c + 206, "切分：", INK, 11.5)
f.rect(EX + 50, c + 194, 260, 16, "#DCEBFA", BLUE, 1, 3)
f.rect(EX + 310, c + 194, 60, 16, "#FDEBD3", ORANGE, 1, 3)
N(EX + 180, c + 207, "训练（早）", BLUE, 10, "middle", "bold")
N(EX + 340, c + 207, "测试（晚）", ORANGE, 10, "middle", "bold")
f.verdict(EX + 380, c + 207, True, "按时间切；随机切会用未来预测过去", 10.5)
rk = 3
N(EX, c + 244, f"NDCG@10：唯一相关物品排第 {rk} → 1 / log₂({rk + 1}) = {1 / math.log2(rk + 1):.2f}；离线只评曝光过的，以 A/B 为准", INK, 10.5)
hline(c + 266)
H(60, c + 290, "嵌入表是参数大头：M = Σ N_{f}·d·b（d = 64、FP32，ID 数示意）", INK, 11.5)
embs = [("用户 ID", 1e9, BLUE), ("视频 ID", 1e8, ORANGE), ("作者 ID", 1e7, GREEN)]
tot = sum(n * 64 * 4 / 1e9 for _, n, _ in embs)
x = 60
for k, (nm, n, col) in enumerate(embs):
    gb = n * 64 * 4 / 1e9
    w = max(30, gb * 1.6)
    f.rect(x, c + 302, w, 22, col, "none", 0, 3)
    if w > 110:
        f.text(x + w / 2, c + 317, f"{nm} {gb:g} GB", 10.5, "middle", "bold", "#fff", halo=False)
    x += w + 2
N(x + 8, c + 318, f"视频 25.6 GB · 作者 2.56 GB → 共 {tot:.1f} GB，加交叉特征到 TB 级", INK, 10.5, weight="bold")
N(60, c + 344, "DLRM：嵌入表分片做模型并行、MLP 数据并行，前后向各一次 all-to-all（开源标准结构、MLPerf 推荐基准）", MUTED, 10)
N(60, c + 362, "压缩：QR 组合嵌入大幅减内存；TT-Rec 张量分解数量级压缩", MUTED, 10)
N(600, c + 362, "Monolith：无冲突哈希 + 分钟级实时训练（字节系上线）", MUTED, 10)
f.verdict(60, c + 384, False, "训练-服务特征不一致：常见线上掉点原因", 10.5)
y = y0 + H7 + 20

# ================= ⑧ LLM 进推荐 =================
H8 = 260
y0 = y
c = f.section(y, H8, "⑧ LLM 进推荐：直接排序要打乱候选投票防位置偏差；当特征生成器可离线缓存，线上链路不动", "REC.3.5 · REC.3.6 · REC.3.7")
H(60, c + 8, "零样本排序：同一组候选打乱 3 次投票（示意）")
orders = [["球鞋", "湖人", "猫"], ["猫", "球鞋", "湖人"], ["湖人", "猫", "球鞋"]]
picks = ["球鞋", "球鞋", "湖人"]
for k, (od, pk) in enumerate(zip(orders, picks)):
    yy = c + 26 + k * 30
    for j, it in enumerate(od):
        f.rect(60 + j * 64, yy, 58, 22, "#DFF3E4" if it == pk else "#F6F7F9", GREEN if it == pk else GRAY, 1.2, 4)
        f.text(89 + j * 64, yy + 15, it, 10.5, "middle", "bold", GREEN if it == pk else INK)
    N(260, yy + 15, f"→ 选 {pk}" + ("（排第 1 被偏爱）" if od[0] == pk else ""), RED if od[0] == pk else GREEN, 10.5, weight="bold")
N(60, c + 128, "投票：球鞋 2 票 → 推荐球鞋", GREEN, 11, weight="bold")
N(60, c + 146, "提示里写明“最近看过”强调顺序；热门物品也被偏爱", MUTED, 10)
N(60, c + 164, "P5 统一成文本到文本；TALLRec LoRA 少于 100 样本即有效", MUTED, 10)
vline(500, c + 2, c + H8 - 70)
KX = 520
H(KX, c + 8, "KAR：LLM 离线写知识 → 适配器 → 增强向量", INK, 12)
f.chain(KX, c + 24, ["LLM：用户偏好推理 / 物品事实", "编码 + 适配器", "缓存向量"], ORANGE, 16, 10.5)
f.chain(KX, c + 60, ["线上 CTR 模型", "查缓存拼特征"], BLUE, 16, 10.5)
f.verdict(KX, c + 112, True, "多个 CTR 模型一致提升，华为应用上线；推理延迟几乎不增", 11)
N(KX, c + 132, "LLM 嵌入作物品内容表征 → 新物品冷启动；LLMRec 生成交互边与画像", MUTED, 10)
N(KX, c + 150, "Agent：InteRecAgent 把召回 / 排序当工具；Agent4Rec 扮用户翻页、点击、退出做仿真", MUTED, 10)
N(KX, c + 168, "ReDial：对话里问清偏好再推荐（CRS）", MUTED, 10)
y = y0 + H8 + 20

y = lineage_panel(f, y, "REC", "⑨")
finish(f, y, "REC", f"账本：漏斗 1e8 → 1e4 → 1e3 → 1e2 → 1e1 · DIN CTR 约 +10% · LightGCN Recall@20 约 +16% · Semantic ID 256³ = {256 ** 3:,} · "
       f"HSTU 1.5 万亿参数 +12.4%、快 5.3–15.2× · OneRec +1.6%、成本 ≈ 10.6% · PinSage 30 亿节点 · TALLRec < 100 样本 · "
       f"本例算得：FM ⟨v_用户, v_视频⟩ = {P[0, 1]:.2f}、CE 前 10 难负例梯度 {top_ce * 100:.0f}% vs BCE {top_b1 * 100:.0f}% · "
       "估算：每级 10 ms 预算、嵌入表 25.6 GB vs 码本 197 KB · 示意：隐向量、历史嵌入、打分分布、码字概率、相关度、样本数、门控、评测分数")

"""REC 推荐系统：工业链路、序列 / 图推荐到生成式推荐。
数字照抄 map.json（REC.1–REC.3）；FM / DIN / DPP / LightGCN / RQ 的玩具向量、漏斗每条算力、样本数、评测分数为示意，分数用代码算。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403
from mapfig import INK, MUTED, start, system_panel, lineage_panel, finish
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK

GRAY = "#8A94A6"
f, y = start("REC", "贯穿例子：短视频 App 里一个爱看篮球的用户刷新一次——从 1 亿条视频里挑出 10 条，候选里有一条“球鞋测评”")
y = system_panel(f, y, "REC")


def sub(x, yy, s, col=INK, size=12.5):
    f.text(x, yy, s, size, "start", "bold", col)


def note(x, yy, s, col=MUTED, size=10.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "normal", col)


def vline(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def sigmoid(z):
    return 1 / (1 + math.exp(-z))


# ================= ② 漏斗 + 召回 =================
H2 = 340
c = f.section(y, H2, "② 漏斗：1 亿 → 1 万 → 1 千 → 1 百 → 10，越往后候选越少、每条能花的算力越多", "REC.1.1 · REC.1.2")
stages = [("全库", 1e8, GRAY, ""), ("召回", 1e4, BLUE, "多路：协同 / 向量 / 热门"), ("粗排", 1e3, GREEN, "双塔或 COLD 轻量交叉"),
          ("精排", 1e2, ORANGE, "CTR / CVR 大模型"), ("重排", 1e1, PURPLE, "看整张列表")]
FX0, FY0 = 60, c + 20
for k, (nm, n, col, how) in enumerate(stages):
    yy = FY0 + k * 46
    w = 40 + 50 * math.log10(n)
    f.rect(290 - w / 2, yy, w, 34, col, "none", 0, 4, op=0.85)
    f.text(290, yy + 22, f"{nm} {n:,.0f}", 12, "middle", "bold", "#fff", halo=False)
    if how:
        note(290 + w / 2 + 10, yy + 22, how, col, 10.5)
note(FX0, c + 256, "每级延迟预算十毫秒级；宽度按 log 刻度", MUTED, 10)
f.text(FX0, c + 274, "✗ 级联不一致：后级只见过前级放行的样本 → 样本选择偏差（SSB）", 11, "start", "bold", RED)
vline(680, c + 2, c + H2 - 70)
# 召回：双塔 + logQ
RX = 700
sub(RX, c + 8, "召回双塔：s(u, i) = ⟨e_{u}, e_{i}⟩ − log p_{i}")
f.trap(RX + 10, c + 70, 70, 50, 14, "emb", "")
f.text(RX + 45, c + 112, "用户塔", 10.5, "middle", "bold")
f.trap(RX + 10, c + 150, 70, 50, 14, "ffn", "")
f.text(RX + 45, c + 192, "物品塔", 10.5, "middle", "bold")
f.vec(RX + 86, c + 63, [0.8, 0.6], kind="emb", cell=22)
f.vec(RX + 86, c + 143, [0.9, 0.3], kind="ffn", cell=22)
f.text(RX + 150, c + 112, "⟨·,·⟩ = 0.90", 11, "start", "bold", INK)
note(RX + 150, c + 130, "物品向量离线算好，ANN 近邻检索", MUTED, 10)
sub(RX, c + 214, "in-batch 负例出现频率 ∝ 流行度 p → logQ 校正", size=11.5)
for k, (nm, p, col) in enumerate([("热门视频 p = 0.1", 0.1, ORANGE), ("冷门视频 p = 0.001", 0.001, BLUE)]):
    yy = c + 226 + k * 24
    f.text(RX + 120, yy + 13, nm, 10.5, "end", "bold", col)
    f.rect(RX + 126, yy + 1, 150 * p / 0.1 + 2, 15, col, "none", 0, 2)
    f.text(RX + 132 + 150 * p / 0.1 + 2, yy + 13, f"−log p = {-math.log(p):.2f}", 10, "start", "bold", col)
y = y + H2 + 20

# ================= ③ 精排：FM + DIN =================
H3 = 430
c = f.section(y, H3, "③ 精排：FM 把两两特征交叉压成隐向量内积，DIN 拿候选“球鞋测评”去问历史，只放大相关的那几条",
              "REC.1.3 · REC.1.4")
sub(60, c + 8, "FM：ŷ = w_{0} + Σ w_{i}x_{i} + Σ ⟨v_{i}, v_{j}⟩x_{i}x_{j}")
feats = [("用户：篮球迷", [0.9, 0.2]), ("视频：球鞋测评", [0.8, 0.4]), ("时段：晚上", [0.1, 0.7])]
for k, (nm, v) in enumerate(feats):
    yy = c + 26 + k * 34
    f.text(176, yy + 15, nm, 11, "end", "bold")
    f.vec(184, yy, v, kind="emb", cell=30)
pairs = []
for i in range(3):
    for j in range(i + 1, 3):
        pairs.append((i, j, sum(a * b for a, b in zip(feats[i][1], feats[j][1]))))
for k, (i, j, v) in enumerate(pairs):
    yy = c + 26 + k * 34
    f.text(270, yy + 15, f"⟨v_{{{i + 1}}}, v_{{{j + 1}}}⟩ = {v:.2f}", 11, "start", "bold", RED if v > 0.5 else INK)
w0, ws = -3.0, [0.3, 0.4, 0.1]
logit = w0 + sum(ws) + sum(p[2] for p in pairs)
f.text(60, c + 144, f"logit = {w0} + {sum(ws):.1f} + {sum(p[2] for p in pairs):.2f} = {logit:.2f} → pCTR = {sigmoid(logit):.3f}", 11.5, "start", "bold", INK)
note(60, c + 162, "向量与权重示意；O(kn) 算完全部二阶交叉", MUTED, 10)
note(60, c + 180, "“篮球迷 × 球鞋”从没同时出现过也能估（隐向量共享）", MUTED, 10)
f.chain(60, c + 196, ["Wide&Deep：记忆 + 泛化", "DeepFM 共享嵌入", "DCN-V2 显式交叉"], ORANGE, 18, 10.5)
note(60, c + 240, "评估 AUC / GAUC / LogLoss：线上 0.1% AUC 即有显著收益", DARK, 10.5)
vline(470, c + 2, c + H3 - 70)
DX = 490
sub(DX, c + 8, "DIN：a(e_{j}, v_{A}) 给每条历史打分（不做 softmax）")
hist = ["篮球集锦", "猫咪", "球鞋开箱", "做饭", "NBA 新闻"]
att = [0.8, 0.05, 1.2, 0.1, 0.6]
HV = [[0.7, 0.2], [0.0, 0.9], [0.9, 0.3], [0.1, 0.6], [0.8, 0.1]]
f.rect(DX + 470, c + 30, 120, 28, "#FBDDE6", "#CC5B83", 1.4, 6)
f.text(DX + 530, c + 49, "候选：球鞋测评", 11, "middle", "bold")
for k, (h, a) in enumerate(zip(hist, att)):
    x = DX + k * 90
    f.rect(x, c + 90, 80, 26, "#F6F7F9", GRAY, 1, 5)
    f.text(x + 40, c + 108, h, 10.5, "middle", "bold")
    f.rect(x + 20, c + 170 - a * 34, 40, a * 34, ORANGE, "none", 0, 2)
    f.text(x + 40, c + 166 - a * 34, f"{a:g}", 10.5, "middle", "bold", ORANGE)
    f.line(DX + 530, c + 58, x + 40, c + 90, "#CC5B83", 0.4 + a * 1.4)
f.line(DX, c + 170, DX + 450, c + 170, GRAY, 1)
vu = [sum(a * v[d] for a, v in zip(att, HV)) for d in range(2)]
avg = [sum(v[d] for v in HV) / 5 for d in range(2)]
f.text(DX, c + 204, "v_{U} = Σ a_{j}e_{j} =", 11, "start", "bold")
f.vec(DX + 130, c + 184, [round(v, 2) for v in vu], kind="emb", cell=30)
f.text(DX + 230, c + 204, "平均池化 =", 11, "start", "bold", MUTED)
f.vec(DX + 310, c + 184, [round(v, 2) for v in avg], kind="gray", cell=30)
note(DX, c + 232, "兴趣向量第 1 维（篮球 / 球鞋）被放大，猫和做饭几乎不进来；分数示意", MUTED, 10)
f.verdict(DX, c + 252, True, "阿里展示广告 CTR 提升约 10%", 11)
f.line(DX, c + 266, 1152, c + 266, "#D5DAE1", 1, dash=True)
sub(DX, c + 290, "上万条终身行为：SIM 先检索再注意力", size=11.5)
f.chain(DX, c + 302, ["1 万条历史", "GSU：同类目 / 向量检索", "top-K", "ESU 目标注意力"], GREEN, 16, 10.5)
note(DX, c + 346, "DIEN：GRU 兴趣抽取 + 辅助损失 + AUGRU 演化；串行 RNN 推理慢", MUTED, 10)
y = y + H3 + 20

# ================= ④ 多目标 + 重排 + 嵌入表 =================
H4 = 420
c = f.section(y, H4, "④ 排完以后：ESMM 在全部曝光上学 CTR × CVR，MMoE 每个目标自配专家；DPP 用行列式同时要“相关”和“不像”",
              "REC.1.5 · REC.1.6 · REC.1.7")
sub(60, c + 8, "样本空间：CVR 只在点击里有标签")
f.rect(60, c + 26, 220, 140, "#F6F7F9", GRAY, 1.2, 6)
f.text(70, c + 44, "曝光 1,000", 11, "start", "bold", GRAY)
f.rect(100, c + 60, 140, 90, "#DCEBFA", BLUE, 1.2, 6)
f.text(110, c + 78, "点击 50", 11, "start", "bold", BLUE)
f.rect(140, c + 96, 60, 40, "#DFF3E4", GREEN, 1.2, 6)
f.text(170, c + 121, "转化 5", 10.5, "middle", "bold", GREEN)
ctr, cvr = 50 / 1000, 5 / 50
f.text(60, c + 190, f"pCTCVR = {ctr} × {cvr} = {ctr * cvr:.3f}", 11, "start", "bold", INK)
note(60, c + 208, "CVR 塔靠 CTCVR 间接学（样本数示意）", MUTED, 10)
f.text(60, c + 226, "✗ 只在点击里训 CVR：选择偏差 + 稀疏", 10.5, "start", "bold", RED)
# MMoE
MX = 330
sub(MX, c + 8, "MMoE：门控 softmax(W_{k}x) 选专家")
for e in range(3):
    f.rect(MX + 20 + e * 60, c + 120, 48, 30, "#DCEBFA", BLUE, 1.2, 5)
    f.text(MX + 44 + e * 60, c + 140, f"专家 {e + 1}", 10, "middle", "bold", BLUE)
gates = [("点击", [0.6, 0.3, 0.1], ORANGE), ("时长", [0.1, 0.3, 0.6], GREEN)]
for g, (nm, ws_, col) in enumerate(gates):
    tx = MX + 20 + g * 130
    f.rect(tx, c + 34, 60, 26, "#FFFFFF", col, 1.4, 13)
    f.text(tx + 30, c + 52, nm, 10.5, "middle", "bold", col)
    for e, wv in enumerate(ws_):
        f.line(tx + 30, c + 60, MX + 44 + e * 60, c + 120, col, 0.5 + wv * 5)
        if wv >= 0.6:
            f.text((tx + 30 + MX + 44 + e * 60) / 2 + (8 if g else -8), c + 92, f"{wv}", 10, "end" if not g else "start", "bold", col)
note(MX, c + 172, "线宽 = 门控权重（示意）", MUTED, 10)
note(MX, c + 190, "PLE：共享 + 任务专属专家，缓解跷跷板", MUTED, 10)
note(MX, c + 208, "多目标融合 ∏ p_{k}^{w}，权重靠线上实验调", MUTED, 10)
vline(600, c + 2, c + 240)
# DPP
PX = 620
sub(PX, c + 8, "DPP：det(L_{Y}) = r_{a}²r_{b}²(1 − s²)，挑一对")
cand = {"A 球鞋测评①": 0.9, "B 球鞋测评②": 0.85, "C 湖人比赛": 0.7}
sims = {("A", "B"): 0.9, ("A", "C"): 0.2}
for k, ((nm, r), col) in enumerate(zip(cand.items(), [ORANGE, ORANGE, BLUE])):
    f.rect(PX, c + 26 + k * 30, 110, 24, "#FFFFFF", col, 1.3, 5)
    f.text(PX + 55, c + 42 + k * 30, nm, 10.5, "middle", "bold", col)
    f.text(PX + 118, c + 42 + k * 30, f"r = {r}", 10.5, "start", "bold", INK)
ra, rb, rc = 0.9, 0.85, 0.7
d_ab = ra ** 2 * rb ** 2 * (1 - 0.9 ** 2)
d_ac = ra ** 2 * rc ** 2 * (1 - 0.2 ** 2)
for k, (nm, ang, dv, ok, rr) in enumerate([("{A, B}  s = 0.9", math.acos(0.9), d_ab, False, (ra, rb)), ("{A, C}  s = 0.2", math.acos(0.2), d_ac, True, (ra, rc))]):
    ox, oy = PX + 210 + k * 150, c + 150
    L1, L2 = 70 * rr[0], 70 * rr[1]
    x1, y1 = ox + L1, oy
    x2, y2 = ox + L2 * math.cos(ang), oy - L2 * math.sin(ang)
    col = GREEN if ok else RED
    f.path(f"M{ox} {oy} L{x1:.1f} {y1:.1f} L{x1 + x2 - ox:.1f} {y2:.1f} L{x2:.1f} {y2:.1f} Z", col, 1.2, "#DFF3E4" if ok else "#FDE2E1")
    f.line(ox, oy, x1, y1, ORANGE, 2.2)
    f.line(ox, oy, x2, y2, ORANGE if not ok else BLUE, 2.2)
    f.text(ox, oy + 20, nm, 10.5, "start", "bold", col)
    f.text(ox, oy + 36, f"det = {dv:.3f}", 11, "start", "bold", col)
f.verdict(PX + 210, c + 214, True, "面积（体积）大 = 相关又不扎堆 → 选 {A, C}", 11)
note(PX, c + 232, "MMR：λ·rel − (1−λ)·max sim；PRM 用 Transformer 看整张列表", MUTED, 10)
f.line(48, c + 248, 1152, c + 248, "#D5DAE1", 1, dash=True)
sub(60, c + 272, "嵌入表是参数大头：M = Σ N_{f}·d·b（d = 64、FP32，ID 数示意）")
embs = [("用户 ID", 1e9), ("视频 ID", 1e8), ("作者 ID", 1e7)]
tot = 0
x = 60
for nm, n in embs:
    gb = n * 64 * 4 / 1e9
    tot += gb
    w = max(40, gb * 2.2)
    col = [BLUE, ORANGE, GREEN][embs.index((nm, n))]
    f.rect(x, c + 284, w, 24, col, "none", 0, 3)
    if w > 110:
        f.text(x + w / 2, c + 300, f"{nm} {gb:g} GB", 10.5, "middle", "bold", "#fff", halo=False)
    else:
        f.text(x + w / 2, c + 324 + 14 * (embs.index((nm, n)) - 1), f"{nm} {gb:g} GB", 10, "middle" if embs.index((nm, n)) == 1 else "start", "bold", col)
    x += w + 2
f.text(x + 10, c + 301, f"= {tot:.1f} GB，再加交叉特征 → TB 级", 11, "start", "bold", INK)
note(60, c + 330, "DLRM：嵌入表分片做模型并行，MLP 数据并行，前后向各一次 all-to-all", MUTED, 10)
note(60, c + 348, "Monolith：无冲突哈希 + 分钟级实时训练；QR / TT-Rec 压缩嵌入", MUTED, 10)
y = y + H4 + 20

# ================= ⑤ 序列推荐 =================
H5 = 340
c = f.section(y, H5, "⑤ 序列推荐：GRU4Rec 逐步读、SASRec 只看过去、BERT4Rec 双向填空；差距多半来自损失",
              "REC.2.1 · REC.2.2 · REC.2.3")
seq = ["集锦", "球鞋", "NBA", "开箱", "湖人"]
N = len(seq)
cs = 24


def mask(x0, y0, kind, title, col):
    sub(x0, y0 - 10, title, col, 12)
    for i in range(N):
        for j in range(N):
            vis = (kind == "causal" and j <= i) or kind == "bi"
            hot = kind == "bi" and j == 3
            f.rect(x0 + 50 + j * cs, y0 + 20 + i * cs, cs - 2, cs - 2, (col if vis else "#F1F3F6"), "none", 0, 2, op=0.75 if vis else 1)
            if hot and i == 0:
                pass
        f.text(x0 + 44, y0 + 20 + i * cs + 16, seq[i] if not (kind == "bi" and i == 3) else "[mask]", 9.5, "end", "bold", RED if (kind == "bi" and i == 3) else MUTED)
    for j in range(N):
        f.text(x0 + 50 + j * cs + 11, y0 + 14, str(j + 1), 9.5, "middle", color=MUTED)


# GRU
GX = 60
sub(GX, c + 8, "GRU4Rec：隐状态逐个往后传", BLUE, 12)
for i, s_ in enumerate(seq):
    x = GX + i * 62
    f.rect(x, c + 60, 50, 24, "#DCEBFA", BLUE, 1.2, 5)
    f.text(x + 25, c + 77, s_, 10.5, "middle", "bold")
    f.dot(x + 25, c + 40, 8, "#fff", BLUE, 1.4)
    f.arrow(x + 25, c + 58, x + 25, c + 50, BLUE, 1)
    if i < N - 1:
        f.arrow(x + 34, c + 40, x + 78, c + 40, BLUE, 1.2)
f.text(GX + 4 * 62 + 46, c + 44, "→ 下一个？", 10.5, "start", "bold", BLUE)
note(GX, c + 110, "会话并行 mini-batch：会话结束就换新会话、重置隐状态", MUTED, 10)
note(GX, c + 128, "负例 = 同 batch 其他会话的目标（天然按流行度）", MUTED, 10)
note(GX, c + 146, "BPR-max：负例多时 TOP1 / BPR 梯度趋零，改 softmax 加权", MUTED, 10)
mask(390, c + 18, "causal", "SASRec：因果 mask", ORANGE)
mask(620, c + 18, "bi", "BERT4Rec：双向 + 掩码", GREEN)
note(390, c + 186, "行 = 位置，列 = 能看见的位置", MUTED, 10)
note(620, c + 186, "训练随机掩中间，推理在末尾加 [mask] → 分布不一致", RED, 10)
LX = 900
sub(LX, c + 8, "损失：每步怎么算", size=12)
f.text(LX, c + 40, "BCE：1 正 + 1 随机负", 11, "start", "bold", GRAY)
note(LX, c + 58, "高频物品概率估太高（过度自信）", RED, 10)
f.text(LX, c + 90, "全量 softmax 交叉熵", 11, "start", "bold", GREEN)
note(LX, c + 108, "对全部物品归一化", MUTED, 10)
f.verdict(LX, c + 140, True, "SASRec + CE 反超 BERT4Rec", 11)
note(LX, c + 158, "训练也更快；gSASRec 用 gBCE + 多负例", MUTED, 10)
f.line(48, c + 210, 1152, c + 210, "#D5DAE1", 1, dash=True)
f.chain(60, c + 224, ["FPMC：只看上一步", "GRU4Rec 显著超 ItemKNN", "SASRec 自注意力", "BERT4Rec 报告更好", "复现：需更长训练，公平调参后 SASRec-CE 反超"], PURPLE, 16, 10.5)
y = y + H5 + 20

# ================= ⑥ 图推荐 + 评测 =================
H6 = 340
c = f.section(y, H6, "⑥ 图推荐与评测：LightGCN 只做“按度归一化的邻居求和”再把各层平均；离线评测要全量排序、按时间切分",
              "REC.2.4 · REC.2.5")
users = {"u1": (190, c + 60), "u2": (190, c + 150)}
items = {"i1 集锦": (360, c + 40), "i2 球鞋": (360, c + 105), "i3 猫": (360, c + 170)}
E = [("u1", "i1 集锦"), ("u1", "i2 球鞋"), ("u2", "i2 球鞋"), ("u2", "i3 猫")]
deg = {}
for a, b in E:
    deg[a] = deg.get(a, 0) + 1
    deg[b] = deg.get(b, 0) + 1
e0 = {"u1": 0.2, "u2": -0.4, "i1 集锦": 1.0, "i2 球鞋": 0.6, "i3 猫": -1.0}
nb = {k: [] for k in e0}
for a, b in E:
    nb[a].append(b)
    nb[b].append(a)
e1 = {k: sum(e0[j] / math.sqrt(deg[k] * deg[j]) for j in nb[k]) for k in e0}
e2 = {k: sum(e1[j] / math.sqrt(deg[k] * deg[j]) for j in nb[k]) for k in e0}
efin = {k: (e0[k] + e1[k] + e2[k]) / 3 for k in e0}
for a, b in E:
    f.line(*users[a], *items[b], "#9AA3B2", 1.2)
for k, (px, py) in {**users, **items}.items():
    isu = k in users
    f.dot(px, py, 16, "#FBDDE6" if isu else "#DCEBFA", "#CC5B83" if isu else BLUE, 1.4)
    f.text(px, py + 4, k.split()[0], 10.5, "middle", "bold")
    if not isu:
        f.text(px + 22, py + 4, k.split()[1], 10.5, "start", "bold", BLUE)
for k, (px, py) in users.items():
    f.text(px - 22, py - 2, f"e⁰ {e0[k]:+.1f}", 10, "end", "bold", MUTED)
    f.text(px - 22, py + 12, f"e¹ {e1[k]:+.2f}", 10, "end", "bold", BLUE)
    f.text(px - 22, py + 26, f"终 {efin[k]:+.2f}", 10, "end", "bold", GREEN)
note(60, c + 208, "e_{u}^{(k+1)} = Σ e_{i}^{(k)} / √(|N_{u}||N_{i}|)；终 = (e⁰ + e¹ + e²) / 3（1 维示意）", INK, 10.5)
note(60, c + 226, "只有 e⁰ 是参数；无权重矩阵、无激活 → 比 NGCF Recall@20 高约 16%", GREEN, 10.5)
note(60, c + 244, "PinSage：随机游走选重要邻居，30 亿节点上线；SGL / SimGCL 加噪对比学习", MUTED, 10)
vline(520, c + 2, c + H6 - 70)
EX = 540
sub(EX, c + 8, "同两个模型，换评测方式结论会翻（分数示意）")
for k, (nm, a, b) in enumerate([("采样 100 负例 HR@10", 0.62, 0.58), ("全量排序 HR@10", 0.11, 0.14)]):
    yy = c + 30 + k * 60
    f.text(EX + 140, yy + 14, nm, 11, "end", "bold")
    for j, (v, col, lab) in enumerate([(a, ORANGE, "新模型"), (b, BLUE, "调好的基线")]):
        f.rect(EX + 148, yy + j * 20, v * 300, 16, col, "none", 0, 3)
        f.text(EX + 154 + v * 300, yy + j * 20 + 13, f"{lab} {v}", 10, "start", "bold", col)
f.text(EX, c + 160, "✗ 采样指标是有偏估计，偏差随模型变 → 排序会翻", 11, "start", "bold", RED)
note(EX, c + 178, "Dacrema 2019：多数神经方法没稳定超过调好的简单基线", MUTED, 10)
sub(EX, c + 206, "切分：", size=11.5)
f.rect(EX + 50, c + 194, 260, 16, "#DCEBFA", BLUE, 1, 3)
f.rect(EX + 310, c + 194, 60, 16, "#FDEBD3", ORANGE, 1, 3)
f.text(EX + 180, c + 207, "训练（早）", 10, "middle", "bold", BLUE)
f.text(EX + 340, c + 207, "测试（晚）", 10, "middle", "bold", ORANGE)
f.text(EX + 380, c + 207, "✓ 按时间切；随机切会用未来预测过去", 10.5, "start", "bold", GREEN)
rank = 3
f.text(EX, c + 244, f"NDCG@10：唯一相关物品排第 {rank} → 1 / log₂({rank + 1}) = {1 / math.log2(rank + 1):.2f}；离线只评曝光过的，以 A/B 为准", 10.5, "start", "normal", INK)
y = y + H6 + 20

# ================= ⑦ 生成式推荐 =================
H7 = 440
c = f.section(y, H7, "⑦ 生成式推荐：物品写成 3 位语义码，模型逐位生成、前缀树挡掉不存在的码；OneRec 一个模型替掉整条级联",
              "REC.3.1 · REC.3.2 · REC.3.3 · REC.3.4")
sub(60, c + 8, "RQ 量化：每层选最近码字，残差交给下一层（2 维示意）")
cb = [[(1.0, 0.0), (0.0, 1.0), (0.7, 0.7), (-1.0, 0.0)],
      [(0.2, 0.0), (0.0, 0.2), (-0.2, 0.0), (0.0, -0.2)],
      [(0.1, 0.0), (0.0, 0.1), (-0.1, 0.0), (0.0, -0.1)]]
r = (0.9, 0.55)
x = 60
f.vec(x, c + 26, list(r), kind="emb", cell=40, fmt="{:.2f}")
f.text(x + 40, c + 82, "r₀ 球鞋测评", 10.5, "middle", "bold")
x += 90
codes = []
for li, book in enumerate(cb):
    ci = min(range(4), key=lambda k: (r[0] - book[k][0]) ** 2 + (r[1] - book[k][1]) ** 2)
    codes.append(ci)
    r = (r[0] - book[ci][0], r[1] - book[ci][1])
    f.arrow(x, c + 46, x + 30, c + 46, INK, 1.2)
    f.rect(x + 34, c + 30, 44, 32, "#ECE6FA", PURPLE, 1.4, 5)
    f.text(x + 56, c + 51, f"c_{{{li + 1}}}={ci}", 10.5, "middle", "bold", PURPLE)
    f.arrow(x + 80, c + 46, x + 100, c + 46, INK, 1.2)
    f.vec(x + 104, c + 26, [round(r[0], 2), round(r[1], 2)], kind="gray", cell=40, fmt="{:.2f}")
    f.text(x + 144, c + 82, f"r_{{{li + 1}}}  ‖r‖ = {math.hypot(*r):.3f}", 10, "middle", "bold", MUTED)
    x += 200
f.text(x + 10, c + 51, f"语义 ID = ({', '.join(map(str, codes))})", 12, "start", "bold", PURPLE)
f.text(60, c + 118, f"真实：3 层 × 256 码字 = 256³ = {256 ** 3:,} 个组合，冲突再加 1 位；相似物品共享前缀，冷启动物品也能生成", 11, "start", "bold", INK)
note(60, c + 136, "✗ 码本坍塌：k-means 初始化 / 码字重置；OneRec 改用 RQ-Kmeans", MUTED, 10)
note(600, c + 136, "LC-Rec / LETTER：往码里注入协同信号", MUTED, 10)
f.line(48, c + 150, 1152, c + 150, "#D5DAE1", 1, dash=True)
# trie
TX = 60
sub(TX, c + 174, "TIGER 约束解码：P(i|H) = Π P(c_{l}|c_{<l}, H)")
root = (TX + 20, c + 250)
lv1 = {"2": (TX + 120, c + 210), "0": (TX + 120, c + 290)}
lv2 = {("2", "1"): (TX + 220, c + 194), ("2", "3"): (TX + 220, c + 232), ("0", "1"): (TX + 220, c + 290)}
f.dot(*root, 8, "#fff", GRAY)
for k_, p_ in lv1.items():
    f.line(root[0] + 8, root[1], p_[0] - 12, p_[1], GRAY, 1.2)
    f.dot(*p_, 12, "#ECE6FA", PURPLE)
    f.text(p_[0], p_[1] + 4, k_, 11, "middle", "bold", PURPLE)
for (a_, b_), p_ in lv2.items():
    f.line(lv1[a_][0] + 12, lv1[a_][1], p_[0] - 12, p_[1], GRAY, 1.2)
    f.dot(*p_, 12, "#ECE6FA", PURPLE)
    f.text(p_[0], p_[1] + 4, b_, 11, "middle", "bold", PURPLE)
    f.text(p_[0] + 18, p_[1] + 4, f"→ 物品 ({a_},{b_},·)", 10, "start", "normal", MUTED)
f.line(lv1["2"][0] + 12, lv1["2"][1], TX + 220, c + 266, RED, 1.2, dash=True)
f.text(TX + 214, c + 270, "✗ (2,0) 不存在", 10.5, "start", "bold", RED)
note(TX, c + 330, "beam 数 = 一次召回的候选数；同前缀易同质 → 要多样化", MUTED, 10)
note(TX, c + 348, "Amazon Beauty / Sports / Toys 上 Recall@5、NDCG@5 超 SASRec", DARK, 10.5)
vline(420, c + 160, c + H7 - 70)
# HSTU scaling
SX = 440
sub(SX, c + 174, "HSTU：推荐也有 scaling（形状示意）")
GX, GY, GW, GH = SX + 20, c + 190, 260, 130
f.line(GX, GY + GH, GX + GW, GY + GH, GRAY, 1)
f.line(GX, GY, GX, GY + GH, GRAY, 1)
f.path(f"M{GX} {GY + GH - 20} L{GX + GW} {GY + 10}", GREEN, 2.2)
f.path(f"M{GX} {GY + GH - 26} Q {GX + 80} {GY + 50} {GX + GW} {GY + 58}", GRAY, 2.2)
f.text(GX + GW - 4, GY + 4, "HSTU 幂律", 10.5, "end", "bold", GREEN)
f.text(GX + GW - 4, GY + 76, "DLRM 很快饱和", 10.5, "end", "bold", GRAY)
note(GX + GW / 2, GY + GH + 14, "训练算力（log，跨 3 个数量级）", MUTED, 9.5, "middle")
f.text(SX, c + 350, "1.5 万亿参数上线 Meta：线上 +12.4%", 10.5, "start", "bold", DARK)
f.text(SX, c + 368, "8192 长序列比 FA2 Transformer 快 5.3–15.2×", 10.5, "start", "bold", DARK)
vline(760, c + 160, c + H7 - 70)
OX = 780
sub(OX, c + 174, "OneRec：会话级生成 + 偏好对齐")
f.chain(OX, c + 190, ["用户历史", "MoE 解码器", "一次生成一屏"], PURPLE, 16, 10.5)
f.chain(OX, c + 226, ["奖励模型打分", "最好 / 最差成对", "DPO × 多轮（IPA）"], GREEN, 16, 10.5)
f.text(OX, c + 284, "快手观看时长 +1.6%", 12, "start", "bold", GREEN)
f.stacked(OX, c + 296, 300, 20, [(10.6, GREEN, ""), (89.4, "#E3E6EB", "")], show_pct=False)
f.text(OX, c + 336, "运营成本 ≈ 级联的 10.6%（MFU 高）", 11, "start", "bold", GREEN)
note(OX, c + 354, "M-FALCON：候选并入一次前向、互相 mask", MUTED, 10)
y = y + H7 + 20

# ================= ⑧ LLM 进推荐 =================
H8 = 260
c = f.section(y, H8, "⑧ LLM 进推荐：直接排序要打乱候选投票防位置偏差；当特征生成器可离线缓存，线上链路不动", "REC.3.5 · REC.3.6 · REC.3.7")
sub(60, c + 8, "零样本排序：同一组候选打乱 3 次投票（示意）")
orders = [["球鞋", "湖人", "猫"], ["猫", "球鞋", "湖人"], ["湖人", "猫", "球鞋"]]
picks = ["球鞋", "球鞋", "湖人"]
for k, (od, pk) in enumerate(zip(orders, picks)):
    yy = c + 26 + k * 30
    for j, it in enumerate(od):
        f.rect(60 + j * 64, yy, 58, 22, "#DFF3E4" if it == pk else "#F6F7F9", GREEN if it == pk else GRAY, 1.2, 4)
        f.text(89 + j * 64, yy + 15, it, 10.5, "middle", "bold", GREEN if it == pk else INK)
    f.text(260, yy + 15, f"→ 选 {pk}" + ("（排第 1 被偏爱）" if od[0] == pk else ""), 10.5, "start", "bold", RED if od[0] == pk else GREEN)
f.text(60, c + 128, "投票：球鞋 2 票 → 推荐球鞋", 11, "start", "bold", GREEN)
note(60, c + 146, "提示里写明“最近看过”强调顺序；热门物品也被偏爱", MUTED, 10)
note(60, c + 164, "P5 统一成文本到文本；TALLRec LoRA 少于 100 样本即有效", MUTED, 10)
vline(500, c + 2, c + H8 - 70)
KX = 520
sub(KX, c + 8, "KAR：LLM 离线写知识 → 适配器 → 增强向量")
f.chain(KX, c + 24, ["LLM：用户偏好推理 / 物品事实", "编码 + 适配器", "缓存向量"], ORANGE, 16, 10.5)
f.chain(KX, c + 60, ["线上 CTR 模型", "查缓存拼特征"], BLUE, 16, 10.5)
f.verdict(KX, c + 112, True, "多个 CTR 模型一致提升，华为应用上线；推理延迟几乎不增", 11)
note(KX, c + 132, "LLM 嵌入作物品内容表征 → 新物品冷启动；LLMRec 生成交互边与画像", MUTED, 10)
note(KX, c + 150, "Agent：InteRecAgent 把召回 / 排序当工具；Agent4Rec 扮用户翻页、点击、退出做仿真", MUTED, 10)
note(KX, c + 168, "ReDial：对话里问清偏好再推荐（CRS）", MUTED, 10)
y = y + H8 + 20

# ================= ⑨ 经典 vs 新 =================
rows9 = [
    ("链路", "召回 + 粗 / 精 / 重排级联", "OneRec 端到端生成一屏", "观看时长 +1.6%，成本 ≈ 10.6%", "REC.1.1"),
    ("排序模型", "DLRM：加算力很快饱和", "HSTU 生成式训练", "幂律提升，线上 +12.4%", "REC.3.3"),
    ("兴趣表示", "历史行为平均池化", "DIN 目标注意力", "CTR 约 +10%", "REC.1.4"),
    ("图推荐", "NGCF：变换矩阵 + 激活", "LightGCN：只留邻居求和", "Recall@20 约 +16%", "REC.2.4"),
    ("序列损失", "BCE 1 正 1 负", "全量 softmax 交叉熵", "SASRec 反超 BERT4Rec", "REC.2.2"),
    ("离线评测", "采样 100 负例 HR@10", "全量排序", "与全量结论一致", "REC.2.5"),
    ("粗排", "双塔：无用户-物品交叉", "COLD 轻量交叉 + 特征裁剪", "精度向精排靠拢", "REC.1.1"),
]
RH = 42
H9 = 70 + RH * len(rows9)
c = f.section(y, H9, "⑨ 经典 vs 新做法：同一个推荐任务，换做法后改变的那一个数", "REC.1.1 · REC.3.3 · REC.1.4 · REC.2.4 · REC.2.2 · REC.2.5")
f.text(315, c + 4, "经典做法", 11.5, "middle", "bold", GRAY)
f.text(690, c + 4, "新做法", 11.5, "middle", "bold", GREEN)
for k, (qn, old, new, why, pid) in enumerate(rows9):
    yy = c + 14 + k * RH
    f.text(60, yy + 22, qn, 12, "start", "bold")
    f.rect(170, yy + 4, 290, 26, "#F6F7F9", GRAY, 1, 6)
    f.text(315, yy + 22, old, 10.5, "middle", "bold", INK)
    f.arrow(464, yy + 17, 500, yy + 17, INK, 1.3)
    f.rect(504, yy + 4, 372, 26, "#DFF3E4", GREEN, 1.2, 6)
    f.text(690, yy + 22, new, 10.5, "middle", "bold", GREEN)
    f.verdict(890, yy + 22, True, why, 10.5)
    note(1140, yy + 22, pid, MUTED, 9.5, "end")
y = y + H9 + 20

y = lineage_panel(f, y, "REC", "⑩")
finish(f, y, "REC", f"账本：漏斗 1e8 → 1e4 → 1e3 → 1e2 → 1e1 · DIN CTR 约 +10% · LightGCN Recall@20 约 +16% · Semantic ID 256³ = {256 ** 3:,} · "
       f"HSTU 1.5 万亿参数 +12.4%、快 5.3–15.2× · OneRec +1.6%、成本 ≈ 10.6% · PinSage 30 亿节点 · TALLRec < 100 样本 · "
       "示意：FM / DIN / DPP / LightGCN / RQ 玩具数值、样本数、门控权重、嵌入 ID 数、评测分数、scaling 曲线形状")

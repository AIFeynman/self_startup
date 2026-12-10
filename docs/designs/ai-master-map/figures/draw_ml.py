"""ML：经典机器学习（ML.1 CV、ML.2 NLP 编码器、ML.3 图学习、ML.4 深度强化学习）。
数字照抄 map.json；NMS / 匈牙利匹配、Focal 份额、CRF 维特比、GNN 聚合权重与过平滑、DQN 高估曲线、KL 最优策略、PUCT 用 numpy 现算（玩具数，图上标出）。"""
import itertools
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
f, y = start("ML", "贯穿例子：224×224 街景（车 + 行人）、句子 “the river bank was muddy”、6 节点小图、3 动作决策点")
y = graph_panel(
    f, y, "ML", "① 图谱：视觉、文本、图、决策走同一条路——先把对象变向量，再从局部编码走到全局可学习，最后统一任务头、规模化",
    lanes=[("起点 · 把对象变成向量", 0, 1), ("第一代 · 局部 / 逐步 / 固定规则", 1, 2), ("第二代 · 全局 / 可学习 / 更稳", 2, 3),
           ("任务头与训练目标", 3, 4), ("规模化 · 落地 · 评测", 4, 5)],
    pos={"ML.1.1": (1, 0), "ML.1.2": (2, 0), "ML.1.3": (3, 0), "ML.1.7": (4, 0),
         "ML.1.4": (2, 1), "ML.1.5": (3, 1), "ML.1.6": (4, 1),
         "ML.2.1": (0, 2), "ML.2.2": (1, 2), "ML.2.4": (2, 2), "ML.2.6": (3, 2), "ML.2.7": (4, 2),
         "ML.3.1": (0, 3), "ML.2.3": (1, 3), "ML.2.5": (2, 3),
         "ML.3.7": (0, 4), "ML.3.2": (1, 4), "ML.3.4": (2, 4), "ML.3.3": (3, 4), "ML.3.8": (4, 4),
         "ML.3.5": (1, 5), "ML.3.6": (2, 5),
         "ML.4.1": (1, 6), "ML.4.2": (2, 6), "ML.4.3": (3, 6), "ML.4.4": (4, 6)},
    edges=[("ML.1.1", "ML.1.2", "图块当词替代卷积", "evo"), ("ML.1.3", "ML.1.4", "去 anchor 与 NMS", "evo"),
           ("ML.1.4", "ML.1.6", "DINO 上开放词汇", "evo"), ("ML.1.5", "ML.1.6", "Grounded-SAM", "pair"),
           ("ML.1.7", "ML.1.3", "跟踪靠检测器", "use"),
           ("ML.2.1", "ML.2.2", "输入层词向量", "use"), ("ML.2.2", "ML.2.4", "BERT 替 BiLSTM", "evo"),
           ("ML.2.4", "ML.2.6", "句向量 SBERT", "use"), ("ML.2.3", "ML.2.5", "编解码器预训练", "evo"),
           ("ML.2.1", "ML.3.1", "skip-gram 搬上图", "use"), ("ML.3.1", "ML.3.2", "转向 GNN", "evo"),
           ("ML.3.2", "ML.3.4", "学权替固定权", "evo"), ("ML.3.2", "ML.3.3", "采样解决大图", "solve"),
           ("ML.3.2", "ML.3.5", "过平滑 / 表达力", "cause"), ("ML.3.5", "ML.3.6", "绕开 1-WL 局限", "solve"),
           ("ML.4.1", "ML.4.2", "连续动作", "evo"), ("ML.4.1", "ML.4.3", "离线 Q 高估", "cause")],
    cols=5, rows=7, card_w=178, row_gap=58, ids="ML.1–ML.4 · 26 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, kind="gray", col=INK, size=11, hot=False, weight="bold", stroke=None):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, stroke or (RED if hot else st), 1.6 if (hot or stroke) else 1, 4)
    f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", weight, col, halo=False)
    return x + w


def improve(yy, title, rows, name_w=214):
    f.line(48, yy - 14, 1152, yy - 14, "#D5DAE1", 1, dash=True)
    H(60, yy + 4, title)
    for k, (nm, what, eff, col_) in enumerate(rows):
        by_ = yy + 18 + k * 28
        f.rect(60, by_, name_w, 22, col_, "none", 0, 11, op=0.14)
        N(70, by_ + 15, nm, col_, 10.5, weight="bold")
        N(72 + name_w, by_ + 15, what, INK, 10.5)
        N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
    return yy + 18 + len(rows) * 28


def axes(x0, y0, x1, y1, xt=(), yt=(), xl="", yl=""):
    for v, lab, py in yt:
        f.line(x0, py, x1, py, "#EEF0F3", 0.8)
        N(x0 - 6, py + 4, lab, MUTED, 9.5, "end")
    f.line(x0, y1, x1, y1, GRAY)
    f.line(x0, y0, x0, y1, GRAY)
    for v, lab, px in xt:
        f.line(px, y1, px, y1 + 4, GRAY)
        N(px, y1 + 15, lab, MUTED, 9.5, "middle")
    if xl:
        N(x1, y1 + 30, xl, MUTED, 9.5, "end")
    if yl:
        N(x0 - 6, y0 - 8, yl, MUTED, 9.5, "start")


def T(x, y_, s, size=11, anchor="start", weight="normal", color=INK):
    f.text(x, y_, s, size, anchor, weight, color, halo=color != "#FFFFFF")


def dashed_h(y_, x0=48, x1=1152):
    f.line(x0, y_, x1, y_, "#D5DAE1", 1, dash=True)


def scene(x, y_, w, h, grid=0):
    f.rect(x, y_, w, h, "#EEF4FB", "#8A94A6", 1)
    f.rect(x, y_ + h * 0.72, w, h * 0.28, "#E5E7EB", "none")
    f.rect(x + w * 0.12, y_ + h * 0.5, w * 0.42, h * 0.22, "#F4A3A0", RED, 1.2, 4)
    f.dot(x + w * 0.2, y_ + h * 0.74, w * 0.04, "#4B5563", "#4B5563")
    f.dot(x + w * 0.46, y_ + h * 0.74, w * 0.04, "#4B5563", "#4B5563")
    f.dot(x + w * 0.74, y_ + h * 0.32, w * 0.05, "#B7E1C2", GREEN, 1.2)
    f.rect(x + w * 0.70, y_ + h * 0.38, w * 0.08, h * 0.3, "#B7E1C2", GREEN, 1.2, 3)
    for i in range(1, grid):
        f.line(x + w * i / grid, y_, x + w * i / grid, y_ + h, "#FFFFFF", 0.8)
        f.line(x, y_ + h * i / grid, x + w, y_ + h * i / grid, "#FFFFFF", 0.8)


# ================= ② 分类主干 =================
H_ = 300
y0 = y
y = f.section(y, H_, "② 分类主干：ResNet 只学“改动量” F(x)，百层也能训；ViT 把图切成 196 个 patch 当词",
              "ML.1.1 · ML.1.2")
scene(60, y + 20, 120, 120)
T(120, y + 156, "224 × 224 × 3", 10, "middle", color=MUTED)
f.arrow(184, y + 80, 214, y + 80)
rx = 220
T(rx, y + 6, "ResNet 残差块（瓶颈 1×1 → 3×3 → 1×1）", 12, weight="bold")
f.rect(rx, y + 50, 16, 60, *KIND["emb"], 1.2)
T(rx + 8, y + 44, "x", 12, "middle", "bold")
for k, (nm, hh) in enumerate([("1×1", 30), ("3×3", 30), ("1×1", 60)]):
    xx = rx + 40 + k * 56
    f.rect(xx, y + 80 - hh / 2, 40, hh, *KIND["ffn"], 1.2, 4)
    T(xx + 20, y + 84, nm, 10, "middle", "bold")
    f.arrow(xx - 22 if k == 0 else xx - 14, y + 80, xx - 2, y + 80, INK, 1)
f.plus(rx + 230, y + 80)
f.arrow(rx + 196, y + 80, rx + 218, y + 80)
f.path(f"M{rx + 8} {y + 50} V {y + 30} H {rx + 230} V {y + 68}", GREEN, 1.6)
T(rx + 120, y + 24, "恒等捷径 +x", 10.5, "middle", "bold", GREEN)
T(rx + 116, y + 128, "F(x)：只学改动量", 10.5, "middle", "bold", BLUE)
f.arrow(rx + 242, y + 80, rx + 262, y + 80)
f.rect(rx + 264, y + 50, 16, 60, *KIND["emb"], 1.2)
T(rx + 272, y + 44, "y", 12, "middle", "bold")
T(rx, y + 160, "数值：x = (1, 2)，F(x) = (0.1, −0.2) → y = (1.1, 1.8)；F = 0 时就是恒等", 10.5, color=DARK)
T(rx, y + 180, "ResNet-50：25.6M 参数、ImageNet top-1 约 76%；152 层赢 ILSVRC 2015", 10.5, color=MUTED)
f.verdict(rx, y + 204, False, "VGG 堆深 → 退化（训练误差反而升）", 10.5)
f.verdict(rx, y + 222, True, "加 +x → 深度可以继续涨", 10.5)
vx = 640
T(vx, y + 6, "ViT：切 patch → 线性投影成 token → Transformer", 12, weight="bold")
scene(vx, y + 20, 112, 112, grid=7)
T(vx + 56, y + 148, "224 / 16 = 14 → 14×14 = 196 块（画 7×7）", 9.5, "middle", color=MUTED)
f.arrow(vx + 116, y + 76, vx + 146, y + 76)
for i in range(10):
    f.rect(vx + 150 + i * 18, y + 66, 15, 22, "#DCEBFA" if i else "#FDEBD3", BLUE if i else ORANGE, 1, 2)
T(vx + 157, y + 104, "CLS", 9, "middle", "bold", ORANGE)
T(vx + 250, y + 104, "196 个 patch token", 9.5, "middle", color=MUTED)
f.arrow(vx + 334, y + 76, vx + 360, y + 76)
f.rect(vx + 362, y + 52, 110, 48, *KIND["attn"], 1.2, 6)
T(vx + 417, y + 81, "Transformer", 11, "middle", "bold")
T(vx, y + 172, "缺卷积的局部先验：要 JFT-300M 级数据才超 CNN", 10.5, "start", "bold", RED)
T(vx, y + 192, "DeiT：加蒸馏 token 向 CNN 老师学，ImageNet-1k 就够", 10.5, color=GREEN)
T(vx, y + 212, "Swin：窗口内注意力（线性复杂度）+ 移位窗口跨窗交互", 10.5, color=GREEN)
T(vx, y + 232, "M4 视觉塔：ViT-H 约 631M、14×14 patch、无 class token", 10.5, color=DARK)
y = y0 + H_ + 20

# ================= ③ 检测 =================
H3 = 908
y0 = y
c = f.section(y, H3, "③ 检测：同一批 6 个框，NMS 靠 IoU 删重复；DETR 训练时一对一配好，推理就不用 NMS",
              "ML.1.3 · ML.1.4 · ML.1.5 · ML.1.6 · ML.1.7")
GT = [("车", (28, 100, 124, 52)), ("人", (168, 52, 30, 96))]
P = [("P1", "车", (30, 97, 122, 56), 0.92, RED), ("P2", "车", (18, 108, 112, 50), 0.81, ORANGE),
     ("P3", "车", (48, 88, 120, 64), 0.67, PURPLE), ("P4", "人", (167, 50, 31, 98), 0.88, GREEN),
     ("P5", "人", (156, 64, 42, 84), 0.58, BLUE), ("P6", "车", (92, 14, 58, 44), 0.30, GRAY)]


def iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    inter = max(0, min(ax + aw, bx + bw) - max(ax, bx)) * max(0, min(ay + ah, by + bh) - max(ay, by))
    return inter / (aw * ah + bw * bh - inter)


IX, IY = 60, c + 34
H(60, c + 8, "a. 同一批 6 个预测框（玩具坐标）")
f.rect(IX, IY, 240, 180, "#EEF4FB", GRAY, 1)
f.rect(IX, IY + 150, 240, 30, "#E5E7EB", "none")
gx_, gy_, gw_, gh_ = GT[0][1]
f.rect(IX + gx_ + 4, IY + gy_ + 20, gw_ - 8, gh_ - 30, "#F4A3A0", RED, 1, 5)
f.rect(IX + gx_ + 30, IY + gy_ + 4, gw_ - 60, 18, "#F4A3A0", RED, 1, 5)
for wx in (gx_ + 26, gx_ + gw_ - 26):
    f.dot(IX + wx, IY + gy_ + gh_ - 8, 8, "#4B5563", "#4B5563")
px_, py_, pw_, ph_ = GT[1][1]
f.dot(IX + px_ + pw_ / 2, IY + py_ + 11, 9, "#B7E1C2", GREEN, 1.2)
f.rect(IX + px_ + 6, IY + py_ + 22, pw_ - 12, ph_ - 24, "#B7E1C2", GREEN, 1.2, 3)
f.dot(IX + 121, IY + 36, 16, "#D1E7C8", "#9AA3B2", 1)
f.rect(IX + 118, IY + 50, 6, 26, "#C9B79C", "none")
for nm, cl, (bx_, by_, bw_, bh_), s, col in P:
    f.rect(IX + bx_, IY + by_, bw_, bh_, "none", col, 1.6, 0, dash=nm == "P6")
N(IX, IY + 196, "实线框 = 预测；颜色与右表对应；P6 把树当成车", MUTED, 9.5)

# b. NMS
NX = 318
H(NX, c + 8, "b. NMS：丢低分，再按分数删 IoU > 0.5 的同类框")
kept = []
log = []
for nm, cl, bb, s, col in sorted(P, key=lambda p: -p[3]):
    if s < 0.5:
        log.append((nm, cl, s, col, f"分数 {s:.2f} < 0.5 → 删", False))
        continue
    clash = [(k, iou(bb, kb)) for k, kc, kb in kept if kc == cl and iou(bb, kb) > 0.5]
    if clash:
        log.append((nm, cl, s, col, f"与 {clash[0][0]} 的 IoU = {clash[0][1]:.2f} > 0.5 → 删", False))
    else:
        kept.append((nm, cl, bb))
        log.append((nm, cl, s, col, "该类剩下的最高分 → 保留", True))
for k, (nm, cl, s, col, msg, ok) in enumerate(log):
    yy = c + 34 + k * 30
    f.rect(NX, yy, 14, 14, "none", col, 2, 0, dash=nm == "P6")
    N(NX + 22, yy + 12, f"{nm} {cl} {s:.2f}", INK, 11, weight="bold")
    f.verdict(NX + 104, yy + 12, ok, msg, 10.5)
N(NX, c + 226, f"结果：留 {' 、'.join(k[0] for k in kept)}（{len(kept)} 个框对 2 个物体）", GREEN, 10.5, weight="bold")
f.verdict(NX, c + 246, False, "两人并排（IoU > 0.5）会误删一个；0.5 是手调阈值", 10.5)

# c. DETR 匈牙利
DX = 760
f.line(DX - 18, c + 4, DX - 18, c + 262, "#D5DAE1", 1, dash=True)
H(DX, c + 8, "c. DETR：把 6 个框当 6 个查询，和 2 个真框一对一配")
N(DX, c + 26, "代价 = −p(真类) + 2·(1 − IoU)，匈牙利求总代价最小（本例算得）", MUTED, 10)
cost = np.array([[-(s if cl == g else 0.02) + 2 * (1 - iou(bb, gb)) for g, gb in GT] for _, cl, bb, s, _ in P])
match = min(itertools.permutations(range(6), 2), key=lambda pr: cost[pr[0], 0] + cost[pr[1], 1])
CX0 = DX + 64
for j, (g, _) in enumerate(GT):
    N(CX0 + j * 74 + 35, c + 48, f"真·{g}", INK, 10.5, "middle", "bold")
for i, (nm, cl, bb, s, col) in enumerate(P):
    yy = c + 54 + i * 26
    N(CX0 - 8, yy + 15, f"q{i + 1} = {nm}", col, 10.5, "end", "bold")
    for j in range(2):
        hit = match[j] == i
        cell(CX0 + j * 74, yy, 70, 22, f"{cost[i, j]:.2f}", "idx" if hit else "gray", GREEN if hit else MUTED, 10,
             stroke=GREEN if hit else None)
    tgt = f"→ {GT[match.index(i)][0]}" if i in match else "→ ∅ 无物体"
    N(CX0 + 156, yy + 15, tgt, GREEN if i in match else RED, 10.5, weight="bold")
N(DX, c + 226, "其余 4 个的训练目标 = ∅：重复框在训练时就被罚成低分", DARK, 10.5, weight="bold")
N(DX, c + 246, "SORT 跟踪用同一个匈牙利：上一帧卡尔曼预测框 ↔ 本帧检测框", MUTED, 10)

# d. 候选框数
nret = sum(math.ceil(800 / s) * math.ceil(1333 / s) * 9 for s in (8, 16, 32, 64, 128))
dy = c + 296
f.line(48, dy - 22, 1152, dy - 22, "#D5DAE1", 1, dash=True)
H(60, dy, "d. 每张图要打分的候选框（对数轴）")
items = [("R-CNN", 2000, RED, "选择性搜索 2,000 框，每框过一次 CNN"), ("Faster R-CNN", 300, RED, "RPN 共享特征提 300 框"),
         ("YOLOv1", 98, ORANGE, "7×7 格 × 2 框，一次前向"), ("RetinaNet", nret, ORANGE, f"约 {nret / 1e3:.0f}K anchor（估算：800 px、5 层 × 9）"),
         ("DETR", 100, GREEN, "100 个查询，一对一不重复")]
for k, (nm, v, col, note) in enumerate(items):
    yy = dy + 16 + k * 26
    N(140, yy + 13, nm, col, 10.5, "end", "bold")
    w = 170 * math.log10(v) / math.log10(3e5)
    f.rect(148, yy, w, 17, col, "none", 0, 3, op=0.85)
    N(154 + w, yy + 13, f"{v:,}", col, 10.5, weight="bold")
    N(380, yy + 13, note, MUTED, 10)

# e. Focal
FX0, FX1, FY0, FY1 = 720, 960, dy + 24, dy + 160
fx = lambda p: FX0 + (p - 0.0) * (FX1 - FX0)  # noqa: E731
fy = lambda v: FY1 - min(v, 3) / 3 * (FY1 - FY0)  # noqa: E731
f.rect(fx(0.6), FY0, fx(1) - fx(0.6), FY1 - FY0, "#F1F5F9", "none")
N(fx(0.8), FY0 + 14, "简单样本区", MUTED, 9.5, "middle")
axes(FX0, FY0, FX1, FY1, xt=[(v, f"{v:g}", fx(v)) for v in (0, 0.5, 1)], yt=[(v, f"{v:g}", fy(v)) for v in (0, 1, 2, 3)],
     xl="p_{t}（对正确类的概率）")
N(FX0 - 30, FY0 - 8, "loss", MUTED, 9.5)
gam = [(0, GRAY, "γ = 0（CE）"), (0.5, BLUE, "γ = 0.5"), (1, PURPLE, "γ = 1"), (2, ORANGE, "γ = 2（默认）"), (5, RED, "γ = 5")]
pp = np.linspace(0.02, 1, 60)
for g, col, lab in gam:
    poly([(fx(p), fy((1 - p) ** g * -math.log(p))) for p in pp], col, 2.2 if g == 2 else 1.6, dash=g == 0)
for k, (g, col, lab) in enumerate(gam):
    f.line(980, FY0 + 6 + k * 18, 1000, FY0 + 6 + k * 18, col, 2)
    N(1006, FY0 + 10 + k * 18, lab, col, 10, weight="bold")
N(980, FY0 + 108, "p_{t} = 0.9 时：", INK, 10, weight="bold")
N(980, FY0 + 124, f"CE {-math.log(0.9):.3f} → FL {0.01 * -math.log(0.9):.4f}", ORANGE, 10, weight="bold")
N(980, FY0 + 140, "乘 (1−0.9)^{2} = 0.01", MUTED, 10)
H(660, dy, "e. Focal：loss 乘 (1−p_{t})^{γ}，γ 越大简单样本压得越狠")
# 份额
sy_ = dy + 160
ne, nh = 100000, 100
for k, (nm, g) in enumerate([("CE", 0), ("Focal γ=2", 2)]):
    le = ne * (0.1 ** g) * -math.log(0.9)
    lh = nh * (0.9 ** g) * -math.log(0.1)
    yy = sy_ + 10 + k * 26
    N(156, yy + 14, nm, INK, 10.5, "end", "bold")
    f.stacked(164, yy, 300, 19, [(le, "#9AA3B2", f"简单负例 {le / (le + lh) * 100:.0f}%"), (lh, RED, f"难例 {lh / (le + lh) * 100:.0f}%")],
              show_pct=False)
    N(472, yy + 14, f"难例占总 loss {lh / (le + lh) * 100:.0f}%", RED if g == 0 else GREEN, 10.5, weight="bold")
N(60, sy_ + 72, "示意：10 万个简单负例（p_{t} = 0.9）+ 100 个难例（p_{t} = 0.1）；CE 下梯度几乎全被背景吃掉", MUTED, 10)

ry = improve(sy_ + 112, "f. 每一步改的是前者的哪个弱点", [
    ("R-CNN 2014", "每个候选框各过一次 CNN", "精度大幅跃升，但每张图很慢", GRAY),
    ("Faster R-CNN 2015", "RPN 和检测头共享特征来提框 → 修“提框太慢”", "两阶段接近实时", RED),
    ("YOLO 2016", "整图一次前向、每格直接出框 → 修“两次前向”", "YOLOv1 45 fps", ORANGE),
    ("FPN / Focal 2017", "多尺度金字塔 + (1−p_{t})^{γ} → 修“单阶段被背景淹没”", "单阶段精度首次超两阶段", ORANGE),
    ("DETR 2020", "集合预测 + 匈牙利一对一 → 去掉 anchor 与 NMS", "端到端，但 500 epoch、小目标弱", GREEN),
    ("Deformable / DINO 21–22", "只看参考点附近几个采样点 + 去噪查询 → 修“收敛慢”", "收敛快 10×；COCO 63.3 AP", GREEN),
    ("RT-DETR / YOLO 2024", "实时版集合预测、NMS-free 训练", "无 NMS，速度精度超同级 YOLO", GREEN),
    ("Grounding DINO 2023", "类别换成文本：框特征 × 文本特征打分 → 修“类别表写死”", "COCO 零样本 52.5 AP", PURPLE),
    ("SAM 2023 / SAM 2", "点一下 → 整块掩码；SA-1B 1,100 万图、11 亿掩码", "零样本分割任意物体", PURPLE)])
y = y0 + H3 + 20

# ================= ④ NLP =================
H4 = 888
y0 = y
c = f.section(y, H4, "④ 文本：静态词向量一词一个；上下文编码器看得见哪些邻居，bank 就靠它们分出词义",
              "ML.2.1–ML.2.7")
S1 = ["the", "river", "bank", "was", "muddy"]
H(60, c + 8, "a. 同一个 bank：S1 河岸 vs S2 银行，上色 = bank 的向量用到了这个词")
N(60, c + 28, "S1 “the river bank was muddy” · S2 “the savings bank was closed”", MUTED, 10)
vis = [("word2vec / GloVe", "查表，一词一向量", [None, None, "self", None, None], False, "两句 bank 向量完全相同（cos = 1）：多义分不开"),
       ("ELMo", "前向 + 后向 LSTM 拼接", [ORANGE, ORANGE, "self", BLUE, BLUE], True, "river 走前向、muddy 走后向，两路各算各的，顶层才拼"),
       ("GPT（单向）", "因果注意力，只看左边", [PURPLE, PURPLE, "self", None, None], True, "靠 river 能分开；右边的 muddy 用不上"),
       ("BERT（双向）", "每层每个词同时看两边", [RED, RED, "self", RED, RED], True, "river + muddy 每层联合定义 bank：理解任务最强")]
TX0, TW = 250, 62
for k, (nm, desc, cols_, ok, note) in enumerate(vis):
    yy = c + 42 + k * 34
    N(60, yy + 11, nm, INK, 11, weight="bold")
    N(60, yy + 25, desc, MUTED, 9.5)
    for i, (w_, col) in enumerate(zip(S1, cols_)):
        x = TX0 + i * TW
        if col == "self":
            f.rect(x, yy + 2, TW - 6, 24, "#FFF4C2", DARK, 1.6, 4)
            N(x + (TW - 6) / 2, yy + 18, w_, DARK, 10.5, "middle", "bold")
        elif col:
            f.rect(x, yy + 2, TW - 6, 24, col, "none", 0, 4, op=0.22)
            f.rect(x, yy + 2, TW - 6, 24, "none", col, 1.2, 4)
            N(x + (TW - 6) / 2, yy + 18, w_, col, 10.5, "middle", "bold")
        else:
            f.rect(x, yy + 2, TW - 6, 24, "#F6F7F9", "#E3E7ED", 0.8, 4)
            N(x + (TW - 6) / 2, yy + 18, w_, "#B6BDC8", 10.5, "middle")
    f.verdict(TX0 + 5 * TW + 12, yy + 18, ok, note, 10.5)
N(60, c + 186, "word2vec：中心词预测 ±2 窗口词、负采样；king − man + woman ≈ queen；SGNS ≈ 隐式分解 PMI",
  MUTED, 10)

# b. 出题方式
by = c + 222
f.line(48, by - 16, 1152, by - 16, "#D5DAE1", 1, dash=True)
H(60, by, "b. 预训练怎么出题：同一句话，红框 = 这一位置产生 loss")
objs = [("GPT 下一词", ["the", "river", "bank", "was", "muddy"], {0, 1, 2, 3, 4}, {}, "每个位置都预测下一个词", 100),
        ("BERT 遮词猜词", ["the", "river", "[M]", "was", "muddy"], {2}, {2: RED}, "猜 bank；掩 15%：80% [M] / 10% 随机 / 10% 不变", 15),
        ("T5 span 去噪", ["the", "<X>", "was", "muddy"], {1}, {1: ORANGE}, "输出 “<X> river bank”；平均 span 长 3", 15),
        ("ELECTRA 替换检测", ["the", "river", "bank", "was", "dry"], {0, 1, 2, 3, 4}, {4: RED}, "判每个词是否被换过（muddy → dry）", 100)]
for k, (nm, toks, hot, colr, note, pct) in enumerate(objs):
    yy = by + 16 + k * 30
    N(TX0 - 10, yy + 16, nm, INK, 11, "end", "bold")
    for i, t_ in enumerate(toks):
        x = TX0 + i * TW
        col = colr.get(i)
        f.rect(x, yy, TW - 6, 22, "#FDE2E1" if col else "#FFFFFF", RED if i in hot else "#C3C9D3", 1.5 if i in hot else 0.8, 4)
        N(x + (TW - 6) / 2, yy + 15, t_, col or INK, 10, "middle", "bold")
    N(TX0 + 5 * TW + 12, yy + 15, note, MUTED, 10)
BX = 930
N(BX, by + 6, "有 loss 的位置占比", INK, 10.5, weight="bold")
f.bars(BX + 6, by + 26, [o[5] for o in objs], labels=["GPT", "BERT", "T5", "ELECTRA"], bw=34, gap=18, hmax=68,
       color=BLUE, fmt="{:.0f}%", hot={1, 2})
N(BX, by + 130, "ELECTRA：同算力效果更好，小模型尤其明显", GREEN, 10, weight="bold")

# c. CRF 维特比
cy = by + 166
f.line(48, cy - 16, 1152, cy - 16, "#D5DAE1", 1, dash=True)
H(60, cy, "c. NER：逐词取最高分会拼出非法 O → I-PER；CRF 加转移分数，维特比找整句最优")
toks = ["Barack", "Obama", "visited", "Paris"]
tags = ["O", "B-PER", "I-PER", "B-LOC"]
E = np.array([[1.2, 1.0, 0.1, 0.2], [0.3, 0.6, 1.3, 0.2], [2.0, 0.1, 0.1, 0.1], [0.4, 0.3, 0.1, 1.5]])
NEG = -1e9
Tr = np.zeros((4, 4))
Tr[0, 2] = Tr[3, 2] = NEG
Tr[1, 2], Tr[2, 2] = 0.8, 0.3
st = np.array([0, 0, NEG, 0])
dp, bp = st + E[0], []
for t in range(1, 4):
    sc = dp[:, None] + Tr + E[t][None, :]
    bp.append(sc.argmax(0))
    dp = sc.max(0)
path = [int(dp.argmax())]
for b_ in reversed(bp):
    path.append(int(b_[path[-1]]))
path = path[::-1]
greedy = [int(r.argmax()) for r in E]
vit_score = float(dp.max())
emi = sum(E[t, path[t]] for t in range(4))
CW_, CX_ = 78, 130
for i, t_ in enumerate(toks):
    N(CX_ + i * CW_ + 36, cy + 26, t_, INK, 10.5, "middle", "bold")
for r_, tg in enumerate(tags):
    yy = cy + 34 + r_ * 24
    N(CX_ - 8, yy + 15, tg, MUTED, 10.5, "end", "bold")
    for i in range(4):
        on_v, on_g = path[i] == r_, greedy[i] == r_
        stroke = GREEN if on_v else (RED if on_g else None)
        cell(CX_ + i * CW_, yy, 72, 20, f"{E[i, r_]:.1f}", "idx" if on_v else "gray", INK, 10, stroke=stroke)
N(CX_, cy + 146, "数字 = BiLSTM 给每个词每个标签的发射分（示意）；红框 = 逐词贪心，绿 = 维特比", MUTED, 10)
f.verdict(CX_ + 340, cy + 50, False, "贪心：" + " ".join(tags[g] for g in greedy), 10.5)
N(CX_ + 356, cy + 66, "O → I-PER 转移 = −∞，非法", RED, 10)
f.verdict(CX_ + 340, cy + 92, True, "维特比：" + " ".join(tags[p] for p in path), 10.5)
N(CX_ + 356, cy + 108, f"发射 {emi:.1f} + 转移 B-PER → I-PER {Tr[1, 2]:+.1f} = {vit_score:.1f}", GREEN, 10)

# d. 句向量
SX = 770
f.line(SX - 18, cy - 4, SX - 18, cy + 156, "#D5DAE1", 1, dash=True)
H(SX, cy, "d. 句向量：1 万个句子两两比相似度")
n_ = 10000
N(SX, cy + 22, f"交叉编码器：每对拼起来过一次 BERT = {n_ * (n_ - 1) // 2:,} 次", RED, 10.5, weight="bold")
N(SX, cy + 40, f"双塔 SBERT：每句编码 1 次 = {n_:,} 次，再算余弦", GREEN, 10.5, weight="bold")
for k, (nm, v, col, lab_) in enumerate([("交叉编码器", 65 * 3600, RED, "65 小时"), ("双塔", 5, GREEN, "5 秒")]):
    yy = cy + 54 + k * 26
    N(SX + 68, yy + 13, nm, col, 10.5, "end", "bold")
    w = 6 + 200 * math.log10(v) / math.log10(65 * 3600)
    f.rect(SX + 76, yy, w, 17, col, "none", 0, 3)
    N(SX + 82 + w, yy + 13, lab_, col, 10.5, weight="bold")
N(SX, cy + 124, "对数轴；双塔召回、交叉编码器精排", MUTED, 10)
N(SX, cy + 142, "SimCSE：同一句过两次 dropout 当正样本对", MUTED, 10)

ry = improve(cy + 186, "e. 每一步改的是前者的哪个弱点", [
    ("word2vec → FastText 13–17", "窗口预测 + 全局共现（GloVe）+ 子词 n-gram → 修“未登录词无向量”", "词类比出现；OOV 也有向量", GRAY),
    ("Seq2Seq → 注意力 14–15", "解码每步回看源句 c_{i} = Σ α_{ij} h_{j} → 修“一个向量装不下长句”", "长句翻译显著改善", ORANGE),
    ("Transformer 2017", "只靠注意力、可并行；BPE 子词 + 回译沿用至今 → 修“RNN 逐步慢”", "BLEU 27.3 / 28.4", ORANGE),
    ("ELMo → BERT 2018", "双向 LSTM 拼接 → 每层双向注意力 → 修“一词一向量”", "各下游任务大幅提升", RED),
    ("RoBERTa / ELECTRA 19–20", "改配方去 NSP、全位置判别 → 修“只有 15% 位置有信号”", "同算力更好", RED),
    ("DeBERTa / ModernBERT", "内容与位置解耦注意力；8,192 上下文 + RoPE", "SuperGLUE 超人类基线", RED),
    ("T5 / BART 2020", "所有任务写成 text-to-text，span 去噪预训练编解码器", "多项 SOTA，C4 成常用语料", PURPLE),
    ("GLUE → SuperGLUE 18–19", "伪迹分析：NLI 只看假设也能猜 → 换更难基准", "约两年后再被超越", GRAY)])
y = y0 + H4 + 20

# ================= ⑤ 图学习 =================
H5 = 900
y0 = y
c = f.section(y, H5, "⑤ 图神经网络：同一节点同一组邻居，GCN 按度定权、GAT 学权、GIN 求和；层一多全图趋同",
              "ML.3.1–ML.3.8")
gpos = {0: (150, 104), 1: (90, 52), 2: (210, 52), 3: (150, 172), 4: (240, 192), 5: (310, 150)}
gedges = [(0, 1), (0, 2), (0, 3), (1, 2), (3, 4), (4, 5)]
hval = np.array([1.0, 0, 2, 4, 0, 0])
A = np.zeros((6, 6))
for a_, b_ in gedges:
    A[a_, b_] = A[b_, a_] = 1
Ah = A + np.eye(6)
deg = Ah.sum(1)
GX, GY = 20, c + 10
H(60, c + 8, "a. 6 节点小图，标量特征 h（玩具数）")
for a_, b_ in gedges:
    f.line(GX + gpos[a_][0], GY + gpos[a_][1], GX + gpos[b_][0], GY + gpos[b_][1], GRAY, 1.4)
for i, (px_, py_) in gpos.items():
    f.dot(GX + px_, GY + py_, 17, "#FDEBD3" if i == 0 else "#DCEBFA", ORANGE if i == 0 else BLUE, 1.6)
    N(GX + px_, GY + py_ + 4, f"h={hval[i]:g}", INK, 9.5, "middle", "bold")
    N(GX + px_ + 19, GY + py_ - 13, f"{i}", MUTED, 9.5)
N(60, c + 236, "节点 0 的邻居 = {1, 2, 3}，度（含自环）= 4", MUTED, 10)

nb = [0, 1, 2, 3]
w_gcn = np.array([1 / math.sqrt(deg[0] * deg[j]) for j in nb])
e_gat = np.array([0.3 * hval[0] + 0.6 * hval[j] for j in nb])
e_gat = np.where(e_gat > 0, e_gat, 0.2 * e_gat)
w_gat = np.exp(e_gat) / np.exp(e_gat).sum()
w_sage = np.array([1.0, 1 / 3, 1 / 3, 1 / 3])
w_gin = np.array([1.0, 1, 1, 1])
meth = [("GCN", w_gcn, BLUE), ("GAT", w_gat, GREEN), ("SAGE-mean", w_sage, ORANGE), ("GIN（全 1）", w_gin, PURPLE)]
PX0, PY0, PY1 = 420, c + 40, c + 180
H(390, c + 8, "b. 节点 0 的一层更新：每个方法给“自己 + 3 个邻居”的权重（同一坐标）")
py = lambda v: PY1 - v * (PY1 - PY0)  # noqa: E731
axes(PX0, PY0, PX0 + 470, PY1, yt=[(v, f"{v:g}", py(v)) for v in (0, 0.5, 1)])
for g, j in enumerate(nb):
    gx0 = PX0 + 16 + g * 116
    for m, (nm, ws, col) in enumerate(meth):
        x = gx0 + m * 24
        f.rect(x, py(ws[g]), 21, PY1 - py(ws[g]), col, "none", 0, 2, op=0.85)
        if m != 3:
            N(x + 10.5, py(ws[g]) - 4, f"{ws[g]:.2f}", col, 8.5, "middle", "bold")
    N(gx0 + 46, PY1 + 15, "自己 h=1" if j == 0 else f"节点 {j} h={hval[j]:g}", MUTED, 9.5, "middle")
for m, (nm, ws, col) in enumerate(meth):
    f.rect(PX0 + 10 + m * 96, PY1 + 26, 11, 11, col, "none", 0, 2)
    N(PX0 + 26 + m * 96, PY1 + 36, nm, col, 10, weight="bold")
OX = 916
H(OX, c + 36, "节点 0 输出", INK, 11.5)
outs = [("GCN", f"Σ h_{{j}}/√(d_{{i}}d_{{j}}) = {w_gcn @ hval[nb]:.2f}", BLUE, "权重由度数定死"),
        ("GAT", f"Σ α_{{j}} h_{{j}} = {w_gat @ hval[nb]:.2f}", GREEN, f"节点 3 拿走 {w_gat[3] * 100:.0f}%"),
        ("SAGE", f"W·[h_{{0}} ‖ 均值 {hval[1:4].mean():.1f}]", ORANGE, "自己与邻居分开拼接"),
        ("GIN", f"MLP(h_{{0}} + Σ h_{{j}}) = MLP({hval[nb].sum():g})", PURPLE, "求和保留邻居个数")]
for k, (nm, fm, col, note) in enumerate(outs):
    yy = c + 58 + k * 38
    N(OX, yy, nm, col, 10.5, weight="bold")
    N(OX + 40, yy, fm, INK, 10.5)
    N(OX + 40, yy + 15, note, MUTED, 9.5)
N(PX0 - 30, c + 236, "GAT 分数 = LeakyReLU(0.3h_{i} + 0.6h_{j})，再 softmax（示意参数）", MUTED, 10)

# c. 表达力
ey = c + 270
f.line(48, ey - 16, 1152, ey - 16, "#D5DAE1", 1, dash=True)
H(60, ey, "c. 表达力：两组不同的邻居，聚合后还分得开吗")
pairs = [([1, 1], [1]), ([1, 2], [1, 1, 2, 2]), ([1, 1, 2], [1, 2, 2])]
aggs = [("mean", np.mean), ("max", np.max), ("sum", np.sum)]
for j, (an, _) in enumerate(aggs):
    N(250 + j * 104 + 48, ey + 24, an + ("（GCN / SAGE）" if an == "mean" else "（GIN）" if an == "sum" else "（池化）"),
      INK, 10, "middle", "bold")
for i, (a_, b_) in enumerate(pairs):
    yy = ey + 32 + i * 28
    N(236, yy + 15, "{" + ", ".join(map(str, a_)) + "} vs {" + ", ".join(map(str, b_)) + "}", INK, 10.5, "end", "bold")
    for j, (an, fn) in enumerate(aggs):
        va, vb = fn(a_), fn(b_)
        ok = abs(va - vb) > 1e-9
        cell(250 + j * 104, yy, 96, 22, f"{va:.3g} vs {vb:.3g} " + ("✓" if ok else "✗"), "idx" if ok else "gray",
             GREEN if ok else RED, 10)
f.verdict(60, ey + 134, True, "只有 sum 三组都分得开 → GIN（sum + MLP）达到 1-WL 测试上限", 10.5)
N(60, ey + 152, "再往上要高阶 / 子图 GNN，表达力更强但代价指数增长", MUTED, 10)

# d. 过平滑
OX0, OX1, OY0, OY1 = 660, 1000, ey + 30, ey + 150
H(620, ey, "d. 过平滑：同一张图反复做邻居平均，6 个节点的值挤到一起")
P_ = Ah / deg[:, None]
hs = [hval.copy()]
for _ in range(12):
    hs.append(P_ @ hs[-1])
hs = np.array(hs)
ox = lambda k: OX0 + k / 12 * (OX1 - OX0)  # noqa: E731
oy = lambda v: OY1 - v / 4 * (OY1 - OY0)  # noqa: E731
axes(OX0, OY0, OX1, OY1, xt=[(k, f"{k}", ox(k)) for k in (0, 2, 4, 8, 12)], yt=[(v, f"{v:g}", oy(v)) for v in (0, 2, 4)],
     xl="层数 k")
ncol = [ORANGE, BLUE, BLUE, RED, PURPLE, GREEN]
for i in range(6):
    poly([(ox(k), oy(hs[k, i])) for k in range(13)], ncol[i], 1.6)
f.rect(ox(2) - 3, OY0, 6, OY1 - OY0, GREEN, "none", 0, 0, op=0.15)
for k in (0, 2, 8):
    N(1010, OY0 + 12 + [0, 2, 8].index(k) * 18, f"k={k}：std {hs[k].std():.2f}", INK if k else MUTED, 10, weight="bold")
N(1010, OY0 + 74, "所以 GNN 通常", GREEN, 10, weight="bold")
N(1010, OY0 + 90, "只用 2–3 层", GREEN, 10, weight="bold")
N(OX0, OY1 + 44, "h ← D^{−1}(A + I) h（随机游走归一化，GCN 对称归一化同理）", MUTED, 9.5)

# e. 大图 + 知识图谱
sy = ey + 214
f.line(48, sy - 16, 1152, sy - 16, "#D5DAE1", 1, dash=True)
H(60, sy, "e. 大图怎么训：两跳全邻居 vs GraphSAGE 每层只采 25 / 10 个")
for k, (nm, v, col, lab_) in enumerate([("全邻居两跳（度 100，示意）", 10000, RED, "10,000 个节点"), ("GraphSAGE 采 25 / 10", 250, GREEN, "250 个节点")]):
    yy = sy + 16 + k * 26
    N(246, yy + 13, nm, col, 10.5, "end", "bold")
    w = 260 * math.log10(v) / 4
    f.rect(254, yy, w, 17, col, "none", 0, 3)
    N(260 + w, yy + 13, lab_, col, 10.5, weight="bold")
N(60, sy + 84, "可归纳到没见过的新节点；PinSage 是它在推荐里的工业版", MUTED, 10)
KX = 660
H(KX, sy, "f. 知识图谱嵌入：TransE 要求 h + r ≈ t（2 维示意）")
kx = lambda v: KX + 60 + v * 70  # noqa: E731
ky = lambda v: sy + 100 - v * 34  # noqa: E731
hv, rv = np.array([0.4, 0.3]), np.array([2.0, 1.4])
tv = np.array([2.5, 1.6])
f.arrow(kx(0), ky(0), kx(hv[0]), ky(hv[1]), BLUE, 1.4)
f.arrow(kx(hv[0]), ky(hv[1]), kx(hv[0] + rv[0]), ky(hv[1] + rv[1]), ORANGE, 1.6)
f.dot(kx(tv[0]), ky(tv[1]), 4, GREEN, GREEN)
N(kx(hv[0]) - 6, ky(hv[1]) + 14, "h = Paris", BLUE, 10, weight="bold")
N(kx(1.5) + 4, ky(0.95) + 14, "+ r = capital_of", ORANGE, 10, weight="bold")
N(kx(tv[0]) - 8, ky(tv[1]) - 8, "t = France", GREEN, 10, weight="bold")
N(KX + 330, sy + 40, f"‖h + r − t‖ = {np.linalg.norm(hv + rv - tv):.2f} → 真三元组", GREEN, 10.5, weight="bold")
N(KX + 330, sy + 60, "RotatE：r 改成复平面旋转 e^{iθ}", INK, 10.5)
N(KX + 330, sy + 76, "θ = π 能表示对称关系，TransE 不能", MUTED, 10)

ry = improve(sy + 132, "g. 每一步改的是前者的哪个弱点", [
    ("DeepWalk → node2vec 14–16", "随机游走当句子跑 skip-gram；LINE 百万节点；回头 1/p、远走 1/q", "同质性与结构等价可调", GRAY),
    ("谱 GNN → GCN → SGC", "特征分解 → ChebNet → 一阶近似 → 修“昂贵且非局部”；SGC 再去非线性", "Cora 81.5%；SGC 快数十倍", BLUE),
    ("GraphSAGE / PinSage", "采样固定个数邻居 + 学聚合 → 修“全图训练、不能归纳”", "Pinterest 30 亿节点上线", ORANGE),
    ("GAT → GATv2 2018–22", "注意力学邻居权重 → 修“静态注意力”", "Cora 83.0%；表达力严格更强", GREEN),
    ("MPNN / GIN 2017–19", "统一成发消息-聚合-更新；sum 达 1-WL 上限", "QM9 化学精度；确立表达力理论", PURPLE),
    ("Graphormer / GPS 21–22", "全局注意力 + 最短路偏置 b_{φ(i,j)} → 修“过压缩、1-WL”", "OGB-LSC PCQM4M 夺冠", PURPLE),
    ("等变 GNN / 天气 GNN", "分子力场按旋转等变；GraphCast 全球网格图", "单卡 1 分钟出 10 天预报，超 ECMWF HRES", GREEN)])
y = y0 + H5 + 20

# ================= ⑥ 深度强化学习 =================
H6 = 850
y0 = y
c = f.section(y, H6, "⑥ 深度 RL：同一组带噪 Q 值，DQN 的 max 越估越高，Double DQN 归零，两 Q 取小略低估",
              "ML.4.1 · ML.4.2 · ML.4.3 · ML.4.4")
H(60, c + 8, "a. DQN 目标：y = r + γ · max_{a'} Q_{target}(s', a')（r = 1、γ = 0.9）")
qn = [2.0, 3.0, 1.5]
for i, v in enumerate(qn):
    cell(80 + i * 56, c + 24, 50, 24, f"{v:g}", "attn" if v == max(qn) else "gray", INK, 11, hot=v == max(qn))
N(256, c + 41, f"→ y = 1 + 0.9 × 3 = {1 + 0.9 * 3:.1f}", DARK, 12, weight="bold")
N(80, c + 66, "经验回放打破样本相关、目标网络每 C 步同步；49 个 Atari 游戏达人类水平", MUTED, 10)
rs = np.random.default_rng(7)
q1, q2 = rs.normal(0, 1, 4), rs.normal(0, 1, 4)
a_star = int(q1.argmax())
H(60, c + 98, "一次抽样：4 个动作真值都是 0，两份独立估计各带 N(0, 1) 噪声", INK, 11.5)
for r_, (nm, qq, col) in enumerate([("Q_{1}（在线网）", q1, RED), ("Q_{2}（目标网）", q2, GREEN)]):
    yy = c + 110 + r_ * 30
    N(186, yy + 16, nm, col, 10.5, "end", "bold")
    for i, v in enumerate(qq):
        cell(196 + i * 58, yy, 52, 24, f"{v:+.2f}", "idx" if (i == a_star and r_ == 1) else "gray", INK, 10, hot=i == a_star and r_ == 0,
             stroke=GREEN if (i == a_star and r_ == 1) else None)
N(196, c + 182, f"DQN：max Q_{{1}} = {q1.max():+.2f}（专挑噪声最大的）", RED, 10.5, weight="bold")
N(196, c + 200, f"Double：Q_{{1}} 选 a{a_star + 1}，Q_{{2}} 评 = {q2[a_star]:+.2f}", GREEN, 10.5, weight="bold")
N(196, c + 218, f"取小（TD3 式）：min = {min(q1[a_star], q2[a_star]):+.2f}", BLUE, 10.5, weight="bold")

rng = np.random.default_rng(0)
ns = [1, 2, 4, 8, 16, 32]
cur = {"dqn": [], "dbl": [], "min": []}
for n in ns:
    a1, a2 = rng.normal(0, 1, (100000, n)), rng.normal(0, 1, (100000, n))
    s = a1.argmax(1)
    I = np.arange(100000)
    cur["dqn"].append(a1.max(1).mean())
    cur["dbl"].append(a2[I, s].mean())
    cur["min"].append(np.minimum(a1[I, s], a2[I, s]).mean())
VX0, VX1, VY0, VY1 = 660, 1000, c + 36, c + 196
H(620, c + 8, "b. 偏差 = E[估计] − 真值，随动作数变化（各 10 万次模拟）")
vx = lambda n: VX0 + math.log2(n) / 5 * (VX1 - VX0)  # noqa: E731
vy = lambda v: VY1 - (v + 0.8) / 3 * (VY1 - VY0)  # noqa: E731
axes(VX0, VY0, VX1, VY1, xt=[(n, f"{n}", vx(n)) for n in ns], yt=[(v, f"{v:+g}" if v else "0", vy(v)) for v in (-0.5, 0, 1, 2)],
     xl="动作数（对数）")
f.line(VX0, vy(0), VX1, vy(0), DARK, 1, dash=True)
for key, col, lab in [("dqn", RED, "DQN：max 同一份估计"), ("dbl", GREEN, "Double DQN：选与评拆开"), ("min", BLUE, "两 Q 取小（TD3 式）")]:
    poly([(vx(n), vy(v)) for n, v in zip(ns, cur[key])], col, 2.2)
    for n, v in zip(ns, cur[key]):
        f.dot(vx(n), vy(v), 3, col, col)
for k, (col, lab) in enumerate([(RED, "DQN：同一份估计 max"), (GREEN, "Double：选与评拆开"), (BLUE, "两 Q 取小（TD3 式）")]):
    f.line(1012, VY0 + 10 + k * 18, 1030, VY0 + 10 + k * 18, col, 2.2)
    N(1034, VY0 + 14 + k * 18, lab, col, 9.5, weight="bold")
N(vx(4) + 6, vy(cur["dqn"][2]) + 16, f"4 个动作：+{cur['dqn'][2]:.2f}", RED, 10, weight="bold")
N(vx(1) + 10, vy(cur["min"][0]) - 8, f"{cur['min'][0]:+.2f}", BLUE, 10, weight="bold")
N(1012, VY0 + 80, "高估会沿 bootstrap", MUTED, 9.5)
N(1012, VY0 + 94, "一步步传上去；", MUTED, 9.5)
N(1012, VY0 + 108, "连续动作 TD3 宁可", MUTED, 9.5)
N(1012, VY0 + 122, "略低估", MUTED, 9.5)

# c. KL 正则
ky0 = c + 270
f.line(48, ky0 - 18, 1152, ky0 - 18, "#D5DAE1", 1, dash=True)
H(60, ky0, "c. KL 正则的最优策略 π* ∝ π_{ref} · e^{r/β}：同一个 3 动作点，β 从大到小")
pr = np.array([0.5, 0.3, 0.2])
rr = np.array([1.0, 0, 2.0])
N(60, ky0 + 20, "π_{ref} = (0.5, 0.3, 0.2)，奖励 r = (1, 0, 2)", MUTED, 10)
acol = [BLUE, GRAY, ORANGE]
rows_ = [("π_{ref}（β → ∞）", pr)]
for b in (4, 1, 0.5, 0.1):
    p_ = pr * np.exp(rr / b)
    rows_.append((f"β = {b:g}", p_ / p_.sum()))
rows_.append(("argmax r（β → 0）", np.array([0, 0, 1.0])))
for k, (nm, dist) in enumerate(rows_):
    yy = ky0 + 30 + k * 24
    N(196, yy + 14, nm, INK, 10.5, "end", "bold")
    f.stacked(204, yy, 300, 18, [(v, acol[i], f"{v:.2f}") for i, v in enumerate(dist) if v > 0], show_pct=False)
for i, nm in enumerate(["a1 r=1", "a2 r=0", "a3 r=2"]):
    f.rect(520, ky0 + 40 + i * 18, 11, 11, acol[i], "none", 0, 2)
    N(536, ky0 + 50 + i * 18, nm, acol[i], 10, weight="bold")
N(520, ky0 + 116, "β 小 → 只追奖励", RED, 10, weight="bold")
N(520, ky0 + 132, "（奖励被钻空子）", RED, 10)
N(520, ky0 + 152, "β 大 → 贴住参考", BLUE, 10, weight="bold")
RX2 = 690
f.line(RX2 - 18, ky0 - 4, RX2 - 18, ky0 + 186, "#D5DAE1", 1, dash=True)
H(RX2, ky0, "同一个式子串起三条线")
f.verdict(RX2, ky0 + 26, True, "SAC：J = E[Σ r + α H(π)]，参考 = 均匀分布，α 自动调", 10.5)
f.verdict(RX2, ky0 + 48, True, "RLHF：max E[r] − β·KL(π ‖ π_{ref})，最优解就是左图", 10.5)
f.verdict(RX2, ky0 + 70, True, "DPO：反解 r = β log π/π_{ref}，偏好优化无需 RL 循环", 10.5)
H(RX2, ky0 + 104, "离线 RL：数据外动作的 Q 没人纠正，会被 max 挑中", RED, 11)
f.chain(RX2, ky0 + 116, ["BCQ / CQL 压低数据外 Q", "IQL 只在数据内学", "DT 按目标回报生成"], ORANGE, 14, 10)
N(RX2, ky0 + 164, "DPO 可看作离线偏好优化：同样受分布偏移困扰", MUTED, 10)

# d. PUCT
my = ky0 + 214
f.line(48, my - 18, 1152, my - 18, "#D5DAE1", 1, dash=True)
H(60, my, "d. AlphaZero 的 PUCT：Q + c · P · √N(s) / (1 + N(s,a))，c = 1.5、N(s) = 10（玩具数）")
acts = [(0.6, 0.2, 6), (0.4, 0.7, 3), (0.0, 0.1, 0)]
sc = [q + 1.5 * p * math.sqrt(10) / (1 + n) for q, p, n in acts]
for i, ((q, p, n), s_) in enumerate(zip(acts, sc)):
    xx = 80 + i * 250
    best = s_ == max(sc)
    N(xx, my + 26, f"a{i + 1}: Q={q:g} P={p:g} N={n}", INK, 10.5, weight="bold")
    f.rect(xx, my + 34, s_ / max(sc) * 140, 14, GREEN if best else GRAY, "none", 0, 3)
    N(xx + s_ / max(sc) * 140 + 6, my + 46, f"{s_:.2f}" + (" ← 选它" if best else ""), GREEN if best else MUTED, 10.5, weight="bold")
N(830, my + 26, "先验高、访问少的动作得到探索", MUTED, 10)
N(830, my + 44, "搜索结果再当训练目标 → 自博弈越来越强", DARK, 10)

ry = improve(my + 82, "e. 每一步改的是前者的哪个弱点", [
    ("Q-learning → DQN", "经验回放 + 目标网络 → 修“神经网络拟合 Q 不稳”", "49 个 Atari 达人类水平", GRAY),
    ("Double DQN / PER 2016", "在线网选、目标网评 → 修“max 高估”（见 b）", "分数与样本效率提升", GREEN),
    ("Distributional / Rainbow", "学回报分布；叠 6 项改进", "显著超过单项", GREEN),
    ("DDPG → TD3 → SAC", "双 Q 取小 + 延迟更新；再加熵、α 自动调 → 修“超参敏感”", "SAC 成连续控制默认", BLUE),
    ("BCQ → CQL → IQL / DT", "压低数据外 Q / 只在数据内学 / 按回报条件生成", "CQL 强基线；IQL 稳定易调", ORANGE),
    ("CFR → AlphaGo 2016", "策略网 + 价值网指导 MCTS；扑克靠反事实遗憾", "4:1 击败李世石", PURPLE),
    ("AlphaGo Zero → MuZero", "纯自博弈；MuZero 自己学环境模型，无需规则", "40 天超越所有版本；Atari 与棋类统一", PURPLE)])
y = y0 + H6 + 20

y = lineage_panel(f, y, "ML", "⑦")
finish(f, y, "ML",
       f"账本：ResNet-50 25.6M、top-1 约 76% · ViT 224/16 = 196 patch · NMS 留 {len(kept)} 框、匈牙利配 q{match[0] + 1}/q{match[1] + 1}（本例算得）· "
       f"RetinaNet 约 {nret / 1e3:.0f}K anchor（估算）· Focal γ=2：p_t=0.9 权重 0.01 · DETR 500 epoch，可变形 10×，DINO 63.3 AP · "
       f"BERT 掩 15% · BLEU 27.3 / 28.4 · SBERT 65 小时 → 5 秒 · GCN 81.5% / GAT 83.0% · SAGE 25/10 · "
       f"DQN 4 动作高估 +{cur['dqn'][2]:.2f}、Double {cur['dbl'][2]:+.2f}、取小 {cur['min'][0]:+.2f}（1 动作，模拟）· PUCT 选 a2 {max(sc):.2f}；CRF 发射分、GAT 参数、图特征为示意")

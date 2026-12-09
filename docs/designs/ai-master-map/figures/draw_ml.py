"""ML：经典机器学习（ML.1 CV、ML.2 NLP 编码器、ML.3 图学习、ML.4 深度强化学习）。
数字照抄 map.json；Focal 权重、GCN 归一化、DQN 高估、KL 最优策略、PUCT 打分用 numpy 现算（玩具数，图上标出）。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("ML", "贯穿例子：224×224 街景（车 + 行人）、句子 “the cat sat on the mat”、6 节点小图、3 动作决策点")
y = system_panel(f, y, "ML")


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

# ================= ③ 检测 / 分割 / 开放词汇 =================
H_ = 630
y0 = y
y = f.section(y, H_, "③ 检测：同一张图，两阶段先提框、单阶段密集预测再 NMS、DETR 一个查询一个框不用 NMS",
              "ML.1.3 · ML.1.4 · ML.1.5 · ML.1.6 · ML.1.7")
cols = [("两阶段 Faster R-CNN", RED), ("单阶段 YOLO / RetinaNet", ORANGE), ("DETR 集合预测", GREEN)]
for k, (nm, col) in enumerate(cols):
    sx = 70 + k * 370
    T(sx + 100, y + 6, nm, 12, "middle", "bold", col)
    scene(sx, y + 20, 200, 160, grid=8 if k == 1 else 0)
    car = (sx + 22, y + 96, 88, 40)
    ped = (sx + 136, y + 64, 26, 70)
    if k == 0:
        for dx, dy, w, h in [(-6, -8, 96, 50), (4, 6, 80, 34), (-12, 0, 70, 44), (10, -14, 92, 56), (-4, 4, 30, 80), (6, -6, 34, 74)]:
            bx_, by_, bw_, bh_ = (car if w > 50 else ped)
            f.rect(bx_ + dx, by_ + dy, w, h, "none", GRAY, 0.8, dash=True)
        T(sx + 230, y + 70, "① RPN 提约 300", 10, "start", "bold", RED)
        T(sx + 230, y + 86, "个候选框", 10, "start", "bold", RED)
        T(sx + 230, y + 110, "② 每个框 RoI", 10, color=MUTED)
        T(sx + 230, y + 126, "分类 + 回归", 10, color=MUTED)
    elif k == 1:
        for dx in (-4, 0, 5):
            f.rect(car[0] + dx, car[1] + dx, car[2], car[3], "none", ORANGE, 1)
        f.rect(ped[0], ped[1], ped[2], ped[3], "none", ORANGE, 1)
        f.rect(ped[0] + 3, ped[1] - 4, ped[2], ped[3], "none", ORANGE, 1)
        T(sx + 230, y + 70, "每格都出框", 10, "start", "bold", ORANGE)
        T(sx + 230, y + 86, "→ 重复框", 10, "start", "bold", ORANGE)
        T(sx + 230, y + 110, "NMS 去重", 10, color=MUTED)
        T(sx + 230, y + 126, "YOLOv1 45 fps", 10, color=MUTED)
    else:
        f.rect(*car, "none", GREEN, 1.8)
        f.rect(*ped, "none", GREEN, 1.8)
        qx = sx + 222
        for i in range(6):
            matched = i in (1, 4)
            f.rect(qx, y + 30 + i * 22, 22, 16, "#DFF3E4" if matched else "#F3F4F6", GREEN if matched else "#C3C9D3", 1, 3)
            T(qx + 11, y + 42 + i * 22, f"q{i}", 8.5, "middle", "bold", GREEN if matched else MUTED)
            T(qx + 28, y + 42 + i * 22, ("→ 车" if i == 1 else "→ 人") if matched else "→ ∅", 9.5, "start", "bold" if matched else "normal",
              GREEN if matched else MUTED)
        T(qx, y + 172, "匈牙利一对一匹配", 9.5, "start", "bold", GREEN)
f.verdict(70, y + 204, False, "两次前向、慢", 10.5)
f.verdict(440, y + 204, False, "依赖 anchor + NMS 后处理", 10.5)
f.verdict(810, y + 204, True, "端到端无 NMS；原版要 500 epoch", 10.5)
T(810, y + 222, "可变形注意力收敛快 10×；DINO 63.3 AP", 10, color=MUTED)
# Focal loss
fy = y + 244
dashed_h(fy - 6)
T(60, fy + 12, "单阶段的坑：上万个背景框都是“简单负例”；Focal Loss 乘 (1−p_{t})^{γ}，γ = 2", 12, weight="bold")
for k, (nm, pt, col) in enumerate([("简单背景 p_{t} = 0.9", 0.9, GRAY), ("难例 p_{t} = 0.1", 0.1, RED)]):
    yy = fy + 30 + k * 30
    ce = -math.log(pt)
    fl = (1 - pt) ** 2 * ce
    T(200, yy + 13, nm, 10.5, "end", "bold", col)
    f.rect(208, yy, ce / 2.31 * 200, 9, "#C3C9D3", "none", 0, 2)
    f.rect(208, yy + 10, max(fl / 2.31 * 200, 1.5), 9, col, "none", 0, 2)
    T(416, yy + 14, f"CE {ce:.3f} → FL {fl:.4f}（× {(1 - pt) ** 2:.2f}）", 10.5, "start", "bold", col)
T(60, fy + 100, "→ 相对权重差 81×，梯度留给难例（灰 = CE，彩 = Focal）", 10.5, "start", "bold", DARK)
# 分割 / 开放词汇 / 其他
sy = fy + 124
dashed_h(sy - 8, 48, 640)
T(60, sy + 10, "分割：每个像素一个类", 11.5, weight="bold")
mask = [[0] * 12 for _ in range(8)]
for r in range(4, 7):
    for c in range(1, 7):
        mask[r][c] = 1
for r in range(2, 7):
    mask[r][9] = 2
for r in range(8):
    for c in range(12):
        v = mask[r][c]
        f.rect(60 + c * 14, sy + 22 + r * 14, 13, 13, ["#EEF4FB", "#F4A3A0", "#B7E1C2"][v], "#FFFFFF", 0.5)
f.dot(60 + 3 * 14 + 6, sy + 22 + 5 * 14 + 6, 4, "#FFFFFF", RED, 2)
T(240, sy + 44, "SAM：点一下（白点）", 10.5, "start", "bold", RED)
T(240, sy + 62, "→ 整块掩码", 10.5, "start", "bold", RED)
T(240, sy + 84, "SA-1B：1,100 万图、11 亿掩码", 10, color=MUTED)
T(240, sy + 102, "IoU = TP / (TP + FP + FN)", 10, color=MUTED)
T(240, sy + 120, "FCN / U-Net → Mask R-CNN → SAM 2 视频", 10, color=MUTED)
ox = 680
T(ox, sy - 6, "开放词汇：框特征 O × 文本特征 Pᵀ = 打分 S", 11.5, weight="bold")
S = [[0.9, 0.1, 0.2], [0.1, 0.8, 0.1], [0.2, 0.1, 0.3]]
phr = ["red car", "person", "dog"]
for j, p_ in enumerate(phr):
    T(ox + 120 + j * 64, sy + 12, p_, 10, "middle", "bold", BLUE)
for i, b_ in enumerate(["框 1", "框 2", "框 3"]):
    T(ox + 78, sy + 34 + i * 26, b_, 10, "end", "bold")
    for j in range(3):
        v = S[i][j]
        f.rect(ox + 90 + j * 64, sy + 20 + i * 26, 60, 22, f"rgba(63,134,204,{0.1 + v * 0.8:.2f})", RED if v > 0.5 else "#FFFFFF", 1.4 if v > 0.5 else 0.5, 3)
        T(ox + 120 + j * 64, sy + 35 + i * 26, f"{v:g}", 10, "middle", "bold", "#FFFFFF" if v > 0.5 else INK)
T(ox, sy + 110, "类别 = 任意文字；Grounding DINO 零样本 COCO 52.5 AP", 10, color=MUTED)
T(ox, sy + 134, "OCR 的 CTC：每帧出字符，合并重复、删空白", 10.5, "start", "bold")
frames = list("hh-e-ll-loo")
for i, c in enumerate(frames):
    f.rect(ox + i * 22, sy + 144, 20, 20, "#FDEBD3" if c != "-" else "#F3F4F6", ORANGE if c != "-" else "#C3C9D3", 0.8, 3)
    T(ox + i * 22 + 10, sy + 158, c, 10, "middle", "bold")
T(ox + 252, sy + 158, "→ hello", 12, "start", "bold", GREEN)
T(ox, sy + 184, "跟踪：卡尔曼预测 + 匈牙利关联（SORT）；深度：6,200 万张伪标签", 10, color=MUTED)
y = y0 + H_ + 20

# ================= ④ NLP 编码器 =================
H_ = 560
y0 = y
y = f.section(y, H_, "④ NLP 编码器时代：词向量 → BiLSTM-CRF → 注意力翻译 → BERT 遮词猜词；双塔把匹配从 65 小时压到 5 秒",
              "ML.2.1–ML.2.7")
words = ["the", "cat", "sat", "on", "the", "mat"]
T(60, y + 6, "word2vec skip-gram：中心词预测窗口内的词", 12, weight="bold")
for i, w_ in enumerate(words):
    col = ORANGE if i == 2 else (BLUE if i in (0, 1, 3, 4) else GRAY)
    f.rect(60 + i * 56, y + 50, 50, 24, "#FFFFFF", col, 1.4 if i == 2 else 1, 4)
    T(85 + i * 56, y + 67, w_, 11, "middle", "bold", col)
    if i in (0, 1, 3, 4):
        f.curve(85 + 2 * 56, y + 48, 85 + i * 56, y + 48, bend=(10 + 8 * abs(i - 2)) * (1 if i < 2 else -1), color=BLUE, sw=1.2)
        f.dot(85 + i * 56, y + 47, 2.5, BLUE, BLUE)
T(60, y + 92, "窗口 ±2，负采样把随机词的分数压低", 10, color=MUTED)
ax, ay = 460, y + 92
T(ax - 40, y + 6, "向量算术（2 维示意）", 11.5, weight="bold")
f.line(ax - 30, ay, ax + 150, ay, GRAY)
f.line(ax - 30, ay, ax - 30, ay - 80, GRAY)
vecs = {"man": (0.6, 0.1), "woman": (0.3, 0.25), "king": (0.8, 0.6), "queen": (0.48, 0.78)}
for nm, (a_, b_) in vecs.items():
    px_, py_ = ax - 30 + a_ * 170, ay - b_ * 95
    f.arrow(ax - 30, ay, px_, py_, BLUE if nm in ("man", "king") else PURPLE, 1.2)
    T(px_ + 4, py_ - 3, nm, 10, "start", "bold", BLUE if nm in ("man", "king") else PURPLE)
T(ax + 160, ay - 40, "king − man + woman", 10.5, "start", "bold", GREEN)
T(ax + 160, ay - 22, "= (0.5, 0.75) ≈ queen", 10.5, "start", "bold", GREEN)
T(ax + 160, ay - 4, "✗ 一词一向量，分不清多义", 10, "start", "bold", RED)
T(ax + 160, ay + 12, "FastText 子词 n-gram 补未登录词", 10, color=MUTED)
# CRF
cy = y + 120
dashed_h(cy - 6)
T(60, cy + 12, "BiLSTM-CRF 做 NER：CRF 的转移矩阵禁掉非法标签", 12, weight="bold")
toks = ["Barack", "Obama", "visited", "Paris"]
tags = [("B-PER", RED), ("I-PER", RED), ("O", GRAY), ("B-LOC", BLUE)]
for i, (t_, (tg, col)) in enumerate(zip(toks, tags)):
    f.rect(60 + i * 84, cy + 26, 78, 22, "#FFFFFF", GRAY, 1, 4)
    T(99 + i * 84, cy + 41, t_, 10.5, "middle", "bold")
    f.arrow(99 + i * 84, cy + 50, 99 + i * 84, cy + 62, GRAY, 1)
    f.rect(60 + i * 84, cy + 64, 78, 22, "#FFFFFF", col, 1.3, 11)
    T(99 + i * 84, cy + 79, tg, 10.5, "middle", "bold", col)
lab = ["O", "B-PER", "I-PER"]
mx0 = 440
T(mx0 + 40, cy + 30, "转移分数 A（行 → 列）", 10, "middle", color=MUTED)
for i, a_ in enumerate(lab):
    T(mx0 - 4, cy + 54 + i * 18, a_, 9, "end", color=MUTED)
    T(mx0 + 18 + i * 34, cy + 42, a_, 9, "middle", color=MUTED)
    for j in range(3):
        bad = a_ == "O" and lab[j] == "I-PER"
        f.rect(mx0 + 2 + j * 34, cy + 44 + i * 18, 32, 16, "#FDE2E1" if bad else "#DFF3E4", RED if bad else GREEN, 0.8, 2)
        T(mx0 + 18 + j * 34, cy + 56 + i * 18, "−∞" if bad else "✓", 9, "middle", "bold", RED if bad else GREEN)
T(mx0 + 120, cy + 70, "O → I-PER 不合法", 10, "start", "bold", RED)
T(mx0 + 120, cy + 86, "维特比解码整句最优", 10, color=MUTED)
# NMT
nx = 760
T(nx, cy + 12, "翻译：解码每一步对源句做注意力", 12, weight="bold")
src = ["the", "cat", "sat"]
tgt = ["le", "chat", "assis"]
att = [[0.8, 0.15, 0.05], [0.1, 0.85, 0.05], [0.05, 0.15, 0.8]]
for j, s_ in enumerate(src):
    T(nx + 80 + j * 40, cy + 36, s_, 10, "middle", "bold", BLUE)
for i, t_ in enumerate(tgt):
    T(nx + 54, cy + 54 + i * 22, t_, 10, "end", "bold", ORANGE)
f.cells(nx + 60, cy + 42, [v for r in att for v in r], cw=38, ch=20, cols=3, color=(224, 137, 58), vmax=1, gap=2)
T(nx + 200, cy + 56, "c_{i} = Σ α_{ij} h_{j}", 10.5, "start", "bold", DARK)
T(nx + 200, cy + 74, "Transformer WMT14", 10, color=MUTED)
T(nx + 200, cy + 90, "En-De BLEU 27.3 / 28.4", 10, color=MUTED)
T(nx + 200, cy + 106, "BPE、回译沿用至今", 10, color=MUTED)
# BERT / T5
by = cy + 134
dashed_h(by - 6)
T(60, by + 12, "预训练目标：同一句话，三种“出题”方式", 12, weight="bold")
rows = [("BERT MLM（双向编码器）", ["the", "[M]", "sat", "on", "the", "[M]"], {1, 5}, "猜 cat、mat；掩 15%：80% [M] / 10% 随机 / 10% 不变", RED),
        ("T5 span corruption", ["the", "cat", "<X>", "the", "mat", ""], {2}, "输出 “<X> sat on”；平均 span 长 3，C4 750GB", ORANGE),
        ("ELECTRA 替换检测", ["the", "dog", "sat", "on", "the", "mat"], {1}, "判断每个词是不是被换过：每个位置都有信号", GREEN)]
for k, (nm, toks_, hot, note, col) in enumerate(rows):
    yy = by + 28 + k * 30
    T(250, yy + 15, nm, 10.5, "end", "bold", col)
    for i, t_ in enumerate(toks_):
        if not t_:
            continue
        f.rect(260 + i * 54, yy, 50, 22, "#FDE2E1" if i in hot else "#FFFFFF", RED if i in hot else GRAY, 1.2 if i in hot else 0.8, 4)
        T(285 + i * 54, yy + 15, t_, 10, "middle", "bold", RED if i in hot else INK)
    T(590, yy + 15, note, 10, color=MUTED)
T(60, by + 126, "BERT-base 110M / large 340M；RoBERTa 去 NSP、动态掩码", 10, color=DARK)
T(560, by + 126, "DeBERTa 解耦注意力；ModernBERT 8,192 上下文 + RoPE", 10, color=DARK)
# 双塔
sy = by + 144
dashed_h(sy - 6)
T(60, sy + 12, "句向量：1 万个句子两两比较", 12, weight="bold")
for k, (nm, v, col, lab_) in enumerate([("交叉编码器（每对过一次 BERT）", 65 * 3600, RED, "65 小时"), ("双塔 Sentence-BERT（每句编码一次，比余弦）", 5, GREEN, "5 秒")]):
    yy = sy + 26 + k * 24
    T(380, yy + 13, nm, 10.5, "end", "bold", col)
    w = 8 + 360 * math.log10(v) / math.log10(65 * 3600)
    f.rect(388, yy, w, 16, col, "none", 0, 3)
    T(394 + w, yy + 13, lab_, 10.5, "start", "bold", col)
T(820, sy + 30, "对数轴；双塔召回、交叉编码器精排", 10, color=MUTED)
T(820, sy + 48, "SimCSE 用 dropout 做正样本对比", 10, color=MUTED)
T(820, sy + 66, "GLUE 9 任务很快饱和；NLI 只看假设就能猜", 10, color=MUTED)
y = y0 + H_ + 20

# ================= ⑤ 图学习 =================
H_ = 470
y0 = y
y = f.section(y, H_, "⑤ 图神经网络：每层把邻居特征加权求和；GCN 按度数定权重、GAT 学权重，GIN 用求和才分得清邻居",
              "ML.3.1–ML.3.8")
pos = {0: (150, 120), 1: (90, 60), 2: (210, 60), 3: (150, 200), 4: (240, 220), 5: (320, 190)}
edges = [(0, 1), (0, 2), (0, 3), (1, 2), (3, 4), (4, 5)]
hval = [1, 0, 2, 4, 0, 0]
gx0, gy0 = 30, y - 20
for a_, b_ in edges:
    f.line(gx0 + pos[a_][0], gy0 + pos[a_][1], gx0 + pos[b_][0], gy0 + pos[b_][1], GRAY, 1.4)
deg = {i: 1 + sum(1 for e in edges if i in e) for i in pos}
for i, (px_, py_) in pos.items():
    f.dot(gx0 + px_, gy0 + py_, 17, "#FDEBD3" if i == 0 else "#DCEBFA", ORANGE if i == 0 else BLUE, 1.6)
    T(gx0 + px_, gy0 + py_ + 4, f"h={hval[i]}", 9.5, "middle", "bold")
    T(gx0 + px_ + 20, gy0 + py_ - 14, f"{i}", 9, "start", color=MUTED)
T(60, y + 6, "6 节点小图，标量特征 h（玩具数）", 12, weight="bold")
gx = 400
T(gx, y + 6, "节点 0 的一层更新：h₀' = Σ 权重 × h_{j}（自己 + 邻居 1、2、3）", 12, weight="bold")
nb = [0, 1, 2, 3]
gcn_w = [1 / math.sqrt(deg[0] * deg[j]) for j in nb]
gat_w = [0.15, 0.05, 0.2, 0.6]
for k, (nm, ws, col, note) in enumerate([("GCN：1/√(d_{i} d_{j})，度含自环", gcn_w, BLUE, "按度数固定"), ("GAT：softmax 学出来（示意）", gat_w, GREEN, "节点 3 更重要就多给")]):
    yy = y + 30 + k * 62
    T(gx, yy + 14, nm, 11, "start", "bold", col)
    for i, (j, w_) in enumerate(zip(nb, ws)):
        xx = gx + 190 + i * 70
        f.rect(xx, yy, 64, 24, "#FFFFFF", col, 1, 4)
        T(xx + 32, yy + 16, f"{w_:.2f} × {hval[j]}", 10, "middle", "bold")
        T(xx + 32, yy + 36, f"节点 {j}", 9, "middle", color=MUTED)
    out = sum(w_ * hval[j] for j, w_ in zip(nb, ws))
    T(gx + 480, yy + 16, f"= {out:.2f}", 12, "start", "bold", col)
    T(gx + 560, yy + 16, note, 10, color=MUTED)
T(gx, y + 150, "Cora 半监督分类：GCN 81.5%，GAT 83.0%；GATv2 指出原 GAT 是静态注意力", 10.5, color=DARK)
# 表达力
ey = y + 176
dashed_h(ey - 6, 380, 1152)
T(gx, ey + 12, "mean 聚合分不清这两种邻居，sum（GIN）可以", 11.5, weight="bold")
for k, (nb_, nm) in enumerate([([1, 1], "邻居 {1, 1}"), ([1], "邻居 {1}")]):
    xx = gx + k * 200
    f.dot(xx + 40, ey + 56, 12, "#FDEBD3", ORANGE)
    for i, v in enumerate(nb_):
        f.dot(xx + 100 + i * 34, ey + 40 + i * 30, 10, "#DCEBFA", BLUE)
        T(xx + 100 + i * 34, ey + 44 + i * 30, f"{v}", 9, "middle", "bold")
        f.line(xx + 52, ey + 56, xx + 90 + i * 34, ey + 40 + i * 30, GRAY, 1)
    T(xx + 40, ey + 88, f"mean {sum(nb_) / len(nb_):g} · sum {sum(nb_)}", 10, "start", "bold", INK)
f.verdict(gx + 420, ey + 40, False, "mean：都是 1 → 一样", 10.5)
f.verdict(gx + 420, ey + 60, True, "sum：2 vs 1 → 达到 1-WL 上限", 10.5)
T(gx + 420, ey + 82, "过平滑：层数一多所有节点趋同", 10, color=MUTED)
# 采样 + 嵌入 + 其他
sy = ey + 112
dashed_h(sy - 6)
T(60, sy + 12, "大图怎么训", 11.5, weight="bold")
for k, (nm, v, col, lab_) in enumerate([("全邻居两跳（度 100，示意）", 10000, RED, "10,000 个节点"), ("GraphSAGE 采 25 / 10", 250, GREEN, "250 个节点")]):
    yy = sy + 26 + k * 24
    T(250, yy + 13, nm, 10.5, "end", "bold", col)
    w = 300 * math.log10(v) / 4
    f.rect(258, yy, w, 16, col, "none", 0, 3)
    T(264 + w, yy + 13, lab_, 10.5, "start", "bold", col)
T(60, sy + 90, "可归纳到新节点；PinSage 是它在推荐里的工业版", 10, color=MUTED)
wx = 640
T(wx, sy + 12, "不训 GNN 的做法与新方向", 11.5, weight="bold")
T(wx, sy + 32, "DeepWalk / node2vec：随机游走当句子跑 word2vec，回头 1/p、远走 1/q", 10, color=DARK)
T(wx, sy + 50, "图 Transformer：全局注意力 + 最短路偏置 b_{φ(i,j)}（Graphormer、GPS）", 10, color=DARK)
T(wx, sy + 68, "知识图谱：TransE h + r ≈ t；RotatE 复数旋转；GraphRAG 让 LLM 建图", 10, color=DARK)
T(wx, sy + 86, "落地：分子（等变 GNN）、GraphCast 10 天天气超 ECMWF HRES、风控团伙", 10, color=DARK)
y = y0 + H_ + 20

# ================= ⑥ 深度强化学习 =================
H_ = 520
y0 = y
y = f.section(y, H_, "⑥ 深度 RL：DQN 的 max 会高估 1.03，Double DQN 拆开选和评；KL 正则的最优策略 π* ∝ π_ref · e^{r/β}",
              "ML.4.1 · ML.4.2 · ML.4.3 · ML.4.4")
T(60, y + 6, "DQN 目标：y = r + γ · max Q_{target}(s', a')（r = 1、γ = 0.9，玩具数）", 12, weight="bold")
qn = [2.0, 3.0, 1.5]
for i, v in enumerate(qn):
    f.rect(80 + i * 56, y + 24, 50, 26, "#FDEBD3" if v == max(qn) else "#FFFFFF", RED if v == max(qn) else GRAY, 1.3, 4)
    T(105 + i * 56, y + 42, f"{v:g}", 11, "middle", "bold")
T(330, y + 42, f"→ y = 1 + 0.9 × 3 = {1 + 0.9 * 3:.1f}", 12, "start", "bold", DARK)
T(80, y + 66, "经验回放打破相关、目标网络每 C 步同步；49 个 Atari 游戏达人类水平（2015）", 10, color=MUTED)
rng = np.random.default_rng(0)
est = rng.normal(0, 1, (200000, 4))
e2 = rng.normal(0, 1, (200000, 4))
over = float(est.max(1).mean())
dbl = float(e2[np.arange(200000), est.argmax(1)].mean())
T(60, y + 96, "4 个动作真值都是 0，估计各带 N(0, 1) 噪声（20 万次模拟）", 11.5, weight="bold")
for k, (nm, v, col, ok, note) in enumerate([("DQN：同一网络选并评", over, RED, False, "max 专挑噪声大的"),
                                            ("Double DQN：在线网选、目标网评", dbl, GREEN, True, "两份噪声独立 → 无偏")]):
    yy = y + 112 + k * 28
    T(300, yy + 14, nm, 10.5, "end", "bold", col)
    f.rect(308, yy, max(abs(v) * 200, 2), 18, col, "none", 0, 3)
    T(314 + max(abs(v) * 200, 2), yy + 14, f"E[估计] = {v:+.2f}", 11, "start", "bold", col)
    f.verdict(640, yy + 14, ok, note, 10.5)
T(60, y + 184, "Rainbow 叠 6 项改进超过单项；LLM 动作 = 词表约 10⁵，基本不用纯值方法", 10, color=MUTED)
# SAC / KL
ky = y + 208
dashed_h(ky - 6)
T(60, ky + 12, "最大熵 / KL 正则：同一个 3 动作决策点（β = 1）", 12, weight="bold")
pr = np.array([0.5, 0.3, 0.2])
rr = np.array([1, 0, 2.0])
ps = pr * np.exp(rr)
ps /= ps.sum()
greedy = np.array([0, 0, 1.0])
for k, (nm, dist, col) in enumerate([("参考策略 π_{ref}", pr, GRAY), ("只看奖励 argmax r", greedy, RED), ("π* ∝ π_{ref} · e^{r/β}", ps, GREEN)]):
    xx = 80 + k * 190
    T(xx + 60, ky + 34, nm, 10.5, "middle", "bold", col)
    f.bars(xx + 10, ky + 62, list(dist), labels=["a1", "a2", "a3"], bw=26, hmax=60, color=col, vmax=1, fmt="{:.2f}", gap=10)
T(80, ky + 156, "奖励 r = (1, 0, 2)", 10, color=MUTED)
T(640, ky + 34, "SAC：J = E[Σ r + α H(π)]，α 自动调到目标熵", 10.5, "start", "bold", DARK)
T(640, ky + 52, "TD3：双 Q 取小 + 延迟更新 + 目标平滑，修高估", 10, color=MUTED)
T(640, ky + 70, "RLHF 带 KL 目标的最优解就是右边这个分布", 10, "start", "bold", GREEN)
T(640, ky + 92, "离线 RL：数据外动作的 Q 没人纠正会被高估", 10.5, "start", "bold", RED)
T(640, ky + 110, "CQL 压低数据外 Q；IQL 只在数据内学；DT 按目标回报条件生成", 10, color=MUTED)
T(640, ky + 128, "DPO 可看作离线偏好优化的特例", 10, color=MUTED)
# MCTS
my = ky + 178
dashed_h(my - 6)
T(60, my + 12, "AlphaZero 的 PUCT：Q + c · P · √N(s) / (1 + N(s,a))，c = 1.5、N(s) = 10（玩具数）", 12, weight="bold")
acts = [(0.6, 0.2, 6), (0.4, 0.7, 3), (0.0, 0.1, 0)]
sc = [q + 1.5 * p * math.sqrt(10) / (1 + n) for q, p, n in acts]
for i, ((q, p, n), s_) in enumerate(zip(acts, sc)):
    xx = 80 + i * 250
    best = s_ == max(sc)
    T(xx, my + 40, f"a{i + 1}: Q={q:g} P={p:g} N={n}", 10.5, "start", "bold")
    f.rect(xx, my + 48, s_ / max(sc) * 140, 14, GREEN if best else GRAY, "none", 0, 3)
    T(xx + s_ / max(sc) * 140 + 6, my + 60, f"{s_:.2f}" + (" ← 选它" if best else ""), 10.5, "start", "bold", GREEN if best else MUTED)
T(830, my + 40, "先验高、访问少的动作得到探索", 10, color=MUTED)
T(830, my + 58, "AlphaGo Zero 纯自博弈 40 天超越所有版本", 10, color=DARK)
y = y0 + H_ + 20

y = lineage_panel(f, y, "ML", "⑦")
finish(f, y, "ML",
       f"账本：ResNet-50 25.6M、top-1 约 76% · ViT 224/16 = 196 patch，M4 ViT-H 631M · Focal γ=2 权重 0.01 vs 0.81（81×）· DETR 500 epoch，可变形 10× · "
       f"BERT 掩 15%（80/10/10）· BLEU 27.3 / 28.4 · SBERT 65 小时 → 5 秒 · GCN 81.5% / GAT 83.0% · SAGE 25/10 · "
       f"DQN 高估 +{over:.2f}、Double {dbl:+.2f}（模拟）· π* = ({ps[0]:.2f}, {ps[1]:.2f}, {ps[2]:.2f}) · PUCT 选 a2 {max(sc):.2f}")

"""D1 预训练与 mid-training 数据（第 11 课）：图片跟着文本一起洗；agent 轨迹修坏轮、不扔整条。
贯穿例子：第 11 课冒烟规模实测（COCO 2017 val 200 张 + 注入坏样本；SWE-agent / OpenHands 公开轨迹 400 条）。
实测数字出自 spec/logs/11.log 与课文；标“示意”的是为画图假设的取值，依据写在旁边。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import Fig, KIND, GREEN, ORANGE, BLUE, RED, DARK, PURPLE, MUTED, INK  # noqa: E402

W, H = 1200, 3700
f = Fig(W, H, "图文数据怎么筛？agent 轨迹为什么修坏轮、不扔整条？",
        "例子（第 11 课实测）：COCO val 200 张图 + 注入坏样本；SWE-agent / OpenHands 公开轨迹 400 条")
GRAY = "#8A94A6"
LIGHT = "#E5E7EB"


def ck(x, y, ok=True, size=14):
    f.text(x, y, "✓" if ok else "✗", size, "middle", "bold", GREEN if ok else RED)


def thumb(x, y, w, h, kind):
    """小缩略图：good 风景 / pixel 1×1 / dup 重压缩副本 / bus 另一张图 / mosaic 马赛克。"""
    if kind == "pixel":
        f.rect(x, y, w, h, "#fff", "#C3C9D3", 1, 3, dash=True)
        f.rect(x + w / 2 - 1.5, y + h / 2 - 1.5, 3, 3, INK)
        return
    if kind == "mosaic":
        cols = ["#9CC7E8", "#B7D9A8", "#E8C77A", "#8FB98A", "#A9CDE8", "#C6A96F"]
        n, m = 6, 4
        for i in range(n):
            for j in range(m):
                f.rect(x + i * w / n, y + j * h / m, w / n + 0.3, h / m + 0.3, cols[(i * 3 + j * 5) % 6])
        f.rect(x, y, w, h, "none", "#8A94A6", 1, 3)
        return
    if kind == "bus":
        f.rect(x, y, w, h, "#DDE6EE", "#8A94A6", 1, 3)
        f.rect(x + 6, y + h * 0.3, w - 12, h * 0.48, "#E0893A", "#B45309", 1, 3)
        for k in range(4):
            f.rect(x + 10 + k * (w - 20) / 4, y + h * 0.36, (w - 20) / 4 - 3, h * 0.16, "#fff")
        f.dot(x + 16, y + h * 0.8, 3.5, INK, INK)
        f.dot(x + w - 16, y + h * 0.8, 3.5, INK, INK)
        return
    f.rect(x, y, w, h, "#CFE6F7", "#8A94A6", 1, 3)
    f.path(f"M{x} {y + h} L{x + w * 0.35} {y + h * 0.45} L{x + w * 0.6} {y + h * 0.75} L{x + w * 0.8} {y + h * 0.5} L{x + w} {y + h} Z",
           "#3E9A5C", 1, "#9CD3A9")
    f.dot(x + w * 0.78, y + h * 0.25, 4, "#F6C344", "#E0893A", 1)
    if kind == "dup":
        for k in range(14):
            f.rect(x + (k * 37 % 97) / 97 * w, y + (k * 53 % 89) / 89 * h, 2.5, 2.5, "#5B6474", op=0.5)


def bitgrid(x, y, bits, ref=None, c=4.2):
    for k, b in enumerate(bits):
        i, j = divmod(k, 8)
        diff = ref is not None and ref[k] != b
        f.rect(x + j * c, y + i * c, c - 0.4, c - 0.4, (RED if diff else INK) if b else ("#F4A3A0" if diff else "#fff"),
               "#C3C9D3", 0.3)


def mini_axis(x, y, w, lo, hi, val, thr, ok):
    f.line(x, y, x + w, y, GRAY)
    xt = x + w * (thr - lo) / (hi - lo)
    f.line(xt, y - 6, xt, y + 6, GREEN, 1.4)
    xv = x + w * (val - lo) / (hi - lo)
    f.dot(xv, y, 4, GREEN if ok else RED, GREEN if ok else RED)


# ================= ① 图像感知文本管线 =================
Y = 96
y = f.section(Y, 640, "① 怎么做：网页里的每张图过四道关，5 张图只留 1 张“图对得上文、图本身也好”的", "PT-01")
heads = [("① 启发式过滤", "只看像素统计"), ("② 图像去重", "pHash 64 位 + 汉明距离"),
         ("③ 图文相关性", "CLIP 余弦 ≥ 0.22"), ("④ 模型质量分", "P(Good photo) ≥ 0.3")]
CX = [370, 530, 690, 850]
f.text(60, y + 14, "一篇网页正文里夹的 5 张图", 12.5, "start", "bold")
for k, (a, b) in enumerate(heads):
    f.rect(CX[k] - 72, y, 144, 40, "#fff", BLUE, 1.2, 8)
    f.text(CX[k], y + 17, a, 12.5, "middle", "bold", BLUE)
    f.text(CX[k], y + 33, b, 10, "middle", color=MUTED)
f.rect(944, y, 210, 40, "#fff", ORANGE, 1.2, 8)
f.text(1049, y + 17, "进预训练的交错序列", 12.5, "middle", "bold", DARK)
f.text(1049, y + 33, "文本 + <|image|> + 文本", 10, "middle", color=MUTED)

rng = np.random.default_rng(3)
hA = list(rng.integers(0, 2, 64))
hC = hA.copy()
for k in rng.choice(64, 7, replace=False):
    hC[k] = 1 - hC[k]
rows = [("A", "good", "配文：长颈鹿在吃树叶", [("短边 480", 1), ("代表图", 1), (0.31, 1), (0.86, 1)]),
        ("B", "pixel", "1×1 跟踪像素", [("短边 1 px", 0)]),
        ("C", "dup", "A 缩 0.6 倍 + JPEG 35 重压", [("短边 288", 1), ("dup", 0)]),
        ("D", "bus", "配文：长颈鹿…（图是公交车）", [("短边 480", 1), ("d ≥ 16", 1), (0.14, 0)]),
        ("E", "mosaic", "糊成马赛克，配文正确", [("短边 480", 1), ("d ≥ 16", 1), (0.28, 1), (0.09, 0)])]
RY0, RH = y + 58, 74
for r, (lab, kind, cap, cells) in enumerate(rows):
    ry = RY0 + r * RH
    mid = ry + 24
    f.text(58, mid + 5, lab, 15, "start", "bold")
    thumb(78, ry + 4, 66, 42, kind)
    f.text(152, mid + 4, cap, 10.5, "start")
    last = len(cells) - 1
    alive = cells[-1][1] == 1
    xend = 940 if alive else CX[last] - 48
    f.line(296, mid, xend, mid, GREEN if alive else "#C3C9D3", 1.6 if alive else 1.2)
    for k, (val, ok) in enumerate(cells):
        cx = CX[k]
        f.rect(cx - 70, ry, 140, 50, "#fff" if ok else "#FEF3F2", GREEN if ok else RED, 1, 6)
        if k == 2:
            mini_axis(cx - 60, mid + 8, 90, 0, 0.45, val, 0.22, ok)
            f.text(cx - 15, ry + 16, f"cos {val:.2f}", 11, "middle", "bold", GREEN if ok else RED)
            ck(cx + 52, mid + 6, ok)
        elif k == 3:
            f.rect(cx - 60, mid, 90, 10, "#F4A3A0")
            f.rect(cx - 60, mid, 90 * val, 10, GREEN)
            f.text(cx - 15, ry + 16, f"Good {val:.2f}", 11, "middle", "bold", GREEN if ok else RED)
            ck(cx + 52, mid + 6, ok)
        elif k == 1 and val == "dup":
            bitgrid(cx - 66, ry + 9, hA, c=3.8)
            bitgrid(cx - 33, ry + 9, hC, hA, c=3.8)
            f.text(cx + 34, ry + 20, "d = 7 ≤ 12", 11, "middle", "bold", RED)
            f.text(cx + 34, ry + 36, "MD5 却不同", 10, "middle", color=MUTED)
        elif k == 1 and val == "代表图":
            bitgrid(cx - 64, ry + 8, hA)
            f.text(cx + 14, mid + 5, "簇里留它", 11, "middle", "bold", GREEN)
        else:
            f.text(cx - 6, mid + 5, val, 11.5, "middle", "bold", GREEN if ok else RED)
            ck(cx + 52, mid + 6, ok)
    if alive:
        f.rect(944, ry + 6, 210, 38, "#FFF7ED", ORANGE, 1.4, 6)
        for k, (w_, c_) in enumerate([(34, "#E5E7EB"), (70, ORANGE), (34, "#E5E7EB"), (40, "#E5E7EB")]):
            xx = 952 + sum(a for a, _ in [(34, 0), (70, 0), (34, 0), (40, 0)][:k]) + 6 * k
            f.rect(xx, ry + 14, w_, 22, c_, "#8A94A6", 0.6, 3)
        f.text(1005, ry + 29, "图 A", 10.5, "middle", "bold", "#fff", halo=False)
        f.text(1049, ry + 62, "1,024 个视觉 token", 10.5, "middle", "bold", DARK)
reasons = {1: "跟踪像素、logo、横幅", 2: "重压缩副本", 3: "错配：配文属于另一张图", 4: "低质：配文对但图坏"}
for r, k in [(1, 0), (2, 1), (3, 2), (4, 3)]:
    f.text(CX[k], RY0 + r * RH + 64, reasons[r], 10, "middle", color=RED)

cy = RY0 + 5 * RH + 10
f.line(48, cy - 6, W - 48, cy - 6, "#D0D5DD", 1, dash=True)
f.text(60, cy + 16, "同一篇网页，对照前人（灰块 = 文字 token，色块 = 一张图的视觉 token）：", 12.5, "start", "bold")
f.text(60, cy + 40, "FineWeb / DCLM 式（2024）", 12, "start", "bold")
f.text(60, cy + 56, "只给文字打质量分", 10.5, "start", color=MUTED)
f.text(60, cy + 92, "M4：全部文本管线加图像感知", 12, "start", "bold", DARK)
f.text(60, cy + 108, "网页、书、论文、PDF 都过上面四关", 10.5, "start", color=MUTED)


def seq(x, yy, imgs):
    xx = x
    for k, (lab, bad) in enumerate(imgs):
        f.rect(xx, yy, 26, 22, "#E5E7EB", GRAY, 0.6, 3)
        xx += 30
        f.rect(xx, yy, 64, 22, RED if bad else ORANGE, "none", 0, 3)
        f.text(xx + 32, yy + 15, lab, 10, "middle", "bold", "#fff", halo=False)
        xx += 68
    return xx


f.text(290, cy + 52, "文字分 0.92 → 整页保留", 11, "start", "bold", MUTED)
xe = seq(440, cy + 38, [("A", 0), ("B 像素", 1), ("C 副本", 1), ("D 错配", 1), ("E 马赛克", 1)])
f.text(xe + 8, cy + 46, "5,120 视觉 token", 11.5, "start", "bold", RED)
f.text(xe + 8, cy + 62, "其中 4,096 是噪声", 10.5, "start", color=RED)
f.text(290, cy + 104, "文字照样过，图逐张过关", 11, "start", "bold", MUTED)
xe = seq(440, cy + 90, [("A", 0)])
f.text(xe + 8, cy + 98, "1,024 视觉 token", 11.5, "start", "bold", GREEN)
f.text(xe + 8, cy + 114, "一张 448² 图 ≈ 1,024 patch，比 200 词的正文还长", 10.5, "start", color=MUTED)
f.text(W - 48, cy + 16, "5 张图的分数、短边为示意；阈值与“448² ≈ 1,024 patch”取自课文", 10.5, "end", color=MUTED)

# ================= ② 七类视觉数据 =================
Y = 96 + 640 + 20
y = f.section(Y, 250, "② 同一张图，七种“要模型做什么”：输出从一个词一路走到可执行代码", "PT-02")
cards = [("alt-text", "img", "alt=\"长颈鹿\""), ("captioning", "img", "一只长颈鹿在吃树叶。"),
         ("grounding", "box", "<box>212,96,604,880</box>"), ("OCR", "doc", "TOTAL  $42.00"),
         ("视频理解", "video", "00:03–00:07 推门进来"), ("GUI 交互", "gui", "click(812, 64)"),
         ("visual coding", "web", "<nav>…<main>…")]
CW = 150
for k, (name, kind, out) in enumerate(cards):
    x = 52 + k * (CW + 8)
    f.rect(x, y, CW, 172, "#fff", "#C3C9D3", 1, 8)
    f.text(x + CW / 2, y + 20, name, 13, "middle", "bold")
    ix, iy, iw, ih = x + 30, y + 32, 96, 58
    if kind in ("img", "box"):
        thumb(ix, iy, iw, ih, "good")
        if kind == "box":
            f.rect(ix + 20, iy + 6, 40, 48, "none", RED, 1.8)
    elif kind == "doc":
        f.rect(ix + 18, iy, 60, ih, "#fff", GRAY, 1, 2)
        for j in range(5):
            f.line(ix + 24, iy + 10 + j * 9, ix + 72 - (j % 2) * 14, iy + 10 + j * 9, INK if j == 4 else GRAY, 2 if j == 4 else 1.2)
    elif kind == "video":
        for j in range(4):
            thumb(ix - 6 + j * 28, iy + 10, 24, 36, "good")
        f.text(ix + 48, iy + 58, "t = 0 · 3 · 7 · 10 s", 9, "middle", color=MUTED)
    elif kind == "gui":
        f.rect(ix, iy, iw, ih, "#F6F7F9", GRAY, 1, 4)
        f.rect(ix, iy, iw, 12, "#DCEBFA", BLUE, 0.8)
        f.rect(ix + 62, iy + 2, 28, 8, BLUE, "none", 0, 2)
        f.path(f"M{ix + 74} {iy + 6} l0 14 l4 -4 l5 7 l2 -1 l-5 -7 l6 0 Z", INK, 0.8, "#fff")
    else:
        f.rect(ix, iy, iw, ih, "#fff", GRAY, 1, 4)
        f.rect(ix + 4, iy + 4, iw - 8, 9, "#ECE6FA", PURPLE, 0.6)
        f.rect(ix + 4, iy + 17, 30, 36, "#F6F7F9", GRAY, 0.6)
        f.rect(ix + 38, iy + 17, iw - 42, 36, "#F6F7F9", GRAY, 0.6)
    f.arrow(x + CW / 2, y + 96, x + CW / 2, y + 116, GRAY, 1.3)
    f.rect(x + 8, y + 120, CW - 16, 28, "#FFF7ED", ORANGE, 1, 5)
    f.text(x + CW / 2, y + 139, out, 9.5, "middle", "bold", DARK)
    f.text(x + CW / 2, y + 164, ["一个词", "一句话", "坐标框", "逐字转写", "带时间段", "点击动作", "整页代码"][k], 10, "middle", color=MUTED)
f.text(W - 48, Y + 50, "输入都是 <|image|> + 一句指令，差别全在输出；坐标归一到 0–1000 是课程约定（示意）", 10.5, "end", color=MUTED)

# ================= ③ 阈值要在自己的语料上量 =================
Y = Y + 250 + 20
y = f.section(Y, 330, "③ 阈值要在自己的语料上量：pHash 抓住 MD5 漏掉的副本，余弦卡 0.22 而不是 LAION 的 0.3", "PT-01")
ax0, aw, ay = 70, 460, y + 120
f.text(ax0, y + 14, "去重：两张图的 pHash 汉明距离（64 位）", 12.5, "start", "bold")
f.line(ax0, ay, ax0 + aw, ay, GRAY)
for t in range(0, 65, 8):
    xt = ax0 + aw * t / 64
    f.line(xt, ay, xt, ay + 5, GRAY)
    f.text(xt, ay + 18, str(t), 9.5, "middle", color=MUTED)
q = np.linspace(0.04, 0.96, 18)
for k, v in enumerate(np.clip(6 + 3.2 * np.tan((q - 0.5) * 2.2), 0, 12)):
    f.dot(ax0 + aw * v / 64, ay - 10 - (k % 4) * 9, 3.4, GREEN, GREEN)
for k, v in enumerate(np.clip(32 + 5.5 * np.tan((q - 0.5) * 2.4), 17, 50)):
    f.dot(ax0 + aw * v / 64, ay - 10 - (k % 4) * 9, 3.4, "#C3C9D3", GRAY)
xt = ax0 + aw * 12 / 64
f.line(xt, ay - 56, xt, ay + 4, RED, 1.4, dash=True)
f.text(xt, ay - 62, "d ≤ 12 判重", 11, "middle", "bold", RED)
f.text(ax0 + aw * 6 / 64, ay + 36, "同源对：原图 vs 副本", 10.5, "middle", "bold", GREEN)
f.text(ax0 + aw * 33 / 64, ay + 36, "异源对：不同图，期望约 32", 10.5, "middle", "bold", MUTED)
bx, by = ax0 + 10, ay + 62
f.text(bx, by, "近重复查全率", 11.5, "start", "bold")
for k, (lab, v, col) in enumerate([("MD5 精确去重", 0.33, RED), ("pHash d≤12", 0.97, GREEN)]):
    yy = by + 12 + k * 26
    f.text(bx + 100, yy + 13, lab, 11, "end")
    f.rect(bx + 108, yy, 300 * v, 18, col, "none", 0, 3)
    f.text(bx + 114 + 300 * v, yy + 13, f"{v:.2f}", 11, "start", "bold", col)
f.text(bx + 108, by + 76, "MD5 只认逐字节拷贝；pHash 误并异源图 0 张", 10.5, "start", color=MUTED)

ax1, aw1 = 640, 500
f.text(ax1, y + 14, "相关性：图文余弦（CLIP ViT-B/32）", 12.5, "start", "bold")
lo, hi = 0.0, 0.45
f.line(ax1, ay, ax1 + aw1, ay, GRAY)
for t in np.arange(0, 0.451, 0.05):
    xt = ax1 + aw1 * (t - lo) / (hi - lo)
    f.line(xt, ay, xt, ay + 5, GRAY)
    f.text(xt, ay + 18, f"{t:.2f}", 9.5, "middle", color=MUTED)
from statistics import NormalDist  # noqa: E402
good, bad = NormalDist(0.304, 0.0386), NormalDist(0.15, 0.038)
qs = (np.arange(24) + 0.5) / 24
for k, p in enumerate(qs):
    f.dot(ax1 + aw1 * good.inv_cdf(p) / hi, ay - 10 - (k % 4) * 9, 3.2, ORANGE, ORANGE)
    f.dot(ax1 + aw1 * bad.inv_cdf(p) / hi, ay - 10 - (k % 4) * 9, 3.2, "#fff", RED)
f.text(ax1 + aw1 * 0.15 / hi, ay + 36, "错配图文 ≈ 0.15", 10.5, "middle", "bold", RED)
f.text(ax1 + aw1 * 0.31 / hi, ay + 36, "正确图文 ≈ 0.30", 10.5, "middle", "bold", DARK)
for thr, col, lab in [(0.22, GREEN, "0.22（本课实测选定）"), (0.30, RED, "0.30（LAION 的值）")]:
    xt = ax1 + aw1 * thr / hi
    f.line(xt, ay - 56, xt, ay + 4, col, 1.5, dash=True)
    f.text(xt + (-4 if thr < 0.25 else 4), ay - 62, lab, 10.5, "end" if thr < 0.25 else "start", "bold", col)
bx = ax1 + 10
f.text(bx, by, "卡在哪条线，保留多少", 11.5, "start", "bold")
for k, (lab, v, col, s) in enumerate([("0.22：原图保留", 0.985, GREEN, "98.5%"), ("0.22：错配拦下", 0.967, GREEN, "96.7%"),
                                      ("0.30：原图保留", 0.54, RED, "54%")]):
    yy = by + 12 + k * 22
    f.text(bx + 104, yy + 12, lab, 10.5, "end")
    f.rect(bx + 112, yy, 300 * v, 16, col, "none", 0, 3)
    f.text(bx + 118 + 300 * v, yy + 12, s, 11, "start", "bold", col)
f.text(W - 48, Y + 50, "点 = 按实测保留率反推的分布（示意）；保留率、查全率为实测", 10.5, "end", color=MUTED)

# ================= ④ 轨迹管线 =================
Y = Y + 330 + 20
y = f.section(Y, 320, "④ 轨迹五步管线：400 条进，281 条出；第 ④ 步只改不删，第 ⑤ 步只改权重", "MID-01")
steps = [("原始", 400), ("① 过滤", 295), ("② 去重", 281), ("③ 去污染", 281), ("④ 精修", 281), ("⑤ 重平衡", 281)]
SX, SW = 60, 186
for k, (n, c) in enumerate(steps):
    x = SX + k * SW
    bw = 150 * c / 400
    f.rect(x + 75 - bw / 2, y + 22, bw, 26, ORANGE if k else GRAY, "none", 0, 4)
    f.text(x + 75, y + 40, f"{c}", 12, "middle", "bold", "#fff", halo=False)
    f.text(x + 75, y + 12, n, 12.5, "middle", "bold")
    if k:
        f.arrow(x - 30, y + 35, x - 6, y + 35, GRAY, 1.3)
notes = ["SWE-agent + OpenHands", "死循环 105 条", "−14 条近重复", "+2 注入泄漏，−2", "mask / 重写，0 删", "权重 IPF，0 删"]
for k, s in enumerate(notes):
    f.text(SX + k * SW + 75, y + 66, s, 10.5, "middle", color=RED if k in (1, 2) else MUTED)
gy = y + 92
# 过滤
x = SX + SW
f.text(x - 10, gy, "低质：≥ 50% 动作与上一步相同", 10.5, "start", "bold")
for j in range(8):
    f.rect(x - 10 + j * 19, gy + 10, 17, 20, "#FEF3F2" if j > 1 else "#DFF3E4", RED if j > 1 else GREEN, 0.8, 2)
f.text(x - 10, gy + 48, "ls, ls, view ×6：OpenHands 反复看同一目录", 10, "start", color=MUTED)
f.text(x - 10, gy + 72, "敏感：密钥 → 整条丢", 10.5, "start", "bold", RED)
f.text(x - 10, gy + 92, "邮箱 → <EMAIL>，不丢", 10.5, "start", "bold", GREEN)
# 去重：S 曲线
x = SX + 2 * SW + 4
f.text(x, gy, "MinHash-LSH：成为候选对的概率", 10.5, "start", "bold")
px0, py0, pw, ph = x + 6, gy + 110, 160, 92
f.line(px0, py0, px0 + pw, py0, GRAY)
f.line(px0, py0, px0, py0 - ph, GRAY)
for b, r, col in [(32, 4, GREEN), (16, 8, RED)]:
    pts = [(px0 + pw * s / 50, py0 - ph * (1 - (1 - (s / 50) ** r) ** b)) for s in range(51)]
    f.path("M" + " L".join(f"{u:.1f} {v:.1f}" for u, v in pts), col, 1.8)
xs = px0 + pw * 0.6
f.line(xs, py0, xs, py0 - ph, INK, 0.8, dash=True)
p1, p2 = 1 - (1 - 0.6 ** 4) ** 32, 1 - (1 - 0.6 ** 8) ** 16
f.dot(xs, py0 - ph * p1, 3.5, GREEN, GREEN)
f.dot(xs, py0 - ph * p2, 3.5, RED, RED)
f.text(xs + 6, py0 - ph * p1 + 12, f"b=32 r=4：{p1:.2f}", 10, "start", "bold", GREEN)
f.text(xs + 6, py0 - ph * p2 + 4, f"b=16 r=8：{p2:.2f}", 10, "start", "bold", RED)
f.text(xs, py0 + 14, "J = 0.6", 9.5, "middle", color=MUTED)
f.text(px0 + pw, py0 + 14, "Jaccard 1", 9.5, "end", color=MUTED)
f.text(x, py0 + 34, "只算 agent 文本，不算题面", 10, "start", color=MUTED)
# 去污染
x = SX + 3 * SW + 8
f.text(x, gy, "13-gram 覆盖 ≥ 20% 判污染", 10.5, "start", "bold")
for j, (lab, a, b) in enumerate([("只索引题面", 1, 0), ("题面 + 答案", 1, 1)]):
    yy = gy + 16 + j * 52
    f.text(x, yy + 14, lab, 10.5, "start", "bold", GREEN if j else RED)
    for i, (leak, hit) in enumerate([("题面泄漏", a), ("答案泄漏", b)]):
        xx = x + i * 84
        f.rect(xx, yy + 20, 78, 22, "#DFF3E4" if hit else "#FEF3F2", GREEN if hit else RED, 1, 4)
        f.text(xx + 39, yy + 35, leak + (" 抓到" if hit else " 漏"), 9.5, "middle", "bold", GREEN if hit else RED)
f.text(x, gy + 134, "GPT-3 口径“撞 1 个就算”：", 10, "start", color=MUTED)
f.text(x, gy + 150, "命中的全是 Traceback 样板行", 10, "start", color=MUTED)
# 精修
x = SX + 4 * SW + 10
f.text(x, gy, "缺陷轮 mask，纠错轮照训", 10.5, "start", "bold")
for j in range(8):
    bad = j == 3
    f.rect(x + j * 19, gy + 10, 17, 20, "#FEF3F2" if bad else "#DFF3E4", RED if bad else GREEN, 1.2 if bad or j == 4 else 0.6, 2)
    f.text(x + 8.5 + j * 19, gy + 24, "0" if bad else "1", 9, "middle", "bold", RED if bad else GREEN)
f.text(x, gy + 46, "m_{u}：0 = 不进 loss，仍在上下文", 10, "start", color=MUTED)
f.text(x, gy + 70, "低质片段：补写动机", 10.5, "start", "bold")
f.text(x, gy + 88, "OpenHands 65% 的轮只有动作", 10, "start", color=MUTED)
f.text(x, gy + 104, "动作原样保留", 10, "start", color=MUTED)
# 重平衡
x = SX + 5 * SW + 8
f.text(x, gy, "π_{g} ∝ n_{g}^{0.5}，IPF 配平", 10.5, "start", "bold")
grp = [("bug", 160), ("新功能", 70), ("其他", 45), ("文档", 6)]
tot = sum(v for _, v in grp)
tgt = [v ** 0.5 for _, v in grp]
tt = sum(tgt)
for k, (g, v) in enumerate(grp):
    yy = gy + 14 + k * 26
    f.text(x + 36, yy + 12, g, 10, "end")
    f.rect(x + 42, yy, 110 * v / tot, 9, GRAY)
    f.rect(x + 42, yy + 10, 110 * tgt[k] / tt, 9, ORANGE)
f.text(x, gy + 124, "灰 = 原份额，橙 = 目标（组大小示意）", 9.5, "start", color=MUTED)
f.text(x, gy + 140, "三维：领域 · harness · query", 10, "start", color=MUTED)
f.text(W - 48, Y + 50, "条数为实测；−14 由 295 → 281 推得", 10.5, "end", color=MUTED)

# ================= ⑤ 丢弃 vs mask =================
Y = Y + 320 + 20
y = f.section(Y, 520, "⑤ 不丢弃不完美样本：50 轮里 3 轮出错，扔整条丢 47 轮好示范；mask 3 轮，纠错过程也留下", "MID-01")
N, cw = 50, 16.4
X0 = 250
flaws = {16, 30, 43}
f.text(60, y + 28, "拒绝采样 / RFT", 12.5, "start", "bold")
f.text(60, y + 44, "只留无瑕或成功的轨迹", 10.5, "start", color=MUTED)
f.text(60, y + 94, "M4：轮次级精修", 12.5, "start", "bold", DARK)
f.text(60, y + 110, "缺陷轮 m_{u} = 0，其余照训", 10.5, "start", color=MUTED)
for k in range(N):
    x = X0 + k * cw
    f.rect(x, y + 20, cw - 2, 26, "#F3F4F6", "#D0D5DD", 0.6, 2)
    bad = k in flaws
    fix = (k - 1) in flaws
    f.rect(x, y + 86, cw - 2, 26, "#FEF3F2" if bad else ("#9CD3A9" if fix else "#DFF3E4"), RED if bad else GREEN, 1.6 if bad or fix else 0.6, 2)
    if bad:
        f.text(x + cw / 2 - 1, y + 104, "✗", 11, "middle", "bold", RED)
        f.rect(x, y + 20, cw - 2, 26, "#FEF3F2", RED, 1, 2)
f.line(X0 - 4, y + 33, X0 + N * cw, y + 33, RED, 2)
f.text(X0 + N * cw + 8, y + 30, "整条丢", 11.5, "start", "bold", RED)
f.text(X0 + N * cw + 8, y + 46, "监督 0 轮", 10.5, "start", color=RED)
f.text(X0 + N * cw + 8, y + 96, "监督 47 轮", 11.5, "start", "bold", GREEN)
f.text(X0 + N * cw + 8, y + 112, "含 3 次纠错", 10.5, "start", color=GREEN)
for k in (0, 9, 19, 29, 39, 49):
    f.text(X0 + k * cw + cw / 2 - 1, y + 126, str(k + 1), 9, "middle", color=MUTED)
f.text(X0, y + 10, "一条 50 轮的轨迹（示意，出错轮位置随便取）", 10.5, "start", color=MUTED)

zy = y + 160
f.text(60, zy + 6, "放大第 16–19 轮（SWE-agent 真实形态）", 12, "start", "bold")
turns = [("第 16 轮", "open parse.py", "显示第 1–100 行", None, 1),
         ("第 17 轮", "edit 23:26 …", "被拒：引入语法错误", "缺陷 m = 0", 0),
         ("第 18 轮", "edit 23:26（修缩进）", "File updated", "纠错 m = 1", 2),
         ("第 19 轮", "pytest -q", "3 passed", None, 1)]
TW = 250
for k, (t, act, obs, tag, st) in enumerate(turns):
    x = 60 + k * (TW + 22)
    col = RED if st == 0 else GREEN
    f.rect(x, zy + 20, TW, 44, "#FEF3F2" if st == 0 else ("#9CD3A9" if st == 2 else "#DFF3E4"), col, 1.4, 6)
    f.text(x + 10, zy + 38, t + " · assistant", 10, "start", color=MUTED)
    f.text(x + 10, zy + 56, act, 12, "start", "bold")
    f.rect(x, zy + 72, TW, 32, "#F6F7F9", GRAY, 1, 6)
    f.text(x + 10, zy + 93, "环境：" + obs, 11, "start", "bold", RED if st == 0 else INK)
    if tag:
        f.text(x + TW - 8, zy + 38, tag, 11, "end", "bold", col)
    if k < 3:
        f.arrow(x + TW + 2, zy + 60, x + TW + 20, zy + 60, GRAY, 1.3)
f.curve(60 + TW / 2 + TW + 22, zy + 106, 60 + 2 * (TW + 22) + TW / 2, zy + 106, bend=22, color=DARK)
f.text(60 + 1.5 * (TW + 22) + TW / 2, zy + 146, "第 17 轮仍在 x_{<t} 里：第 18 轮看得见报错，才学会改", 11.5, "middle", "bold", DARK)
f.text(60, zy + 168, "loss 只对 m_{u} = 1 的 assistant token 求平均：模型不学“写出坏编辑”，但学“看到报错 → 改对”", 11.5, "start", "bold", DARK)

by = zy + 196
f.text(60, by + 6, "实测 281 条轨迹：两种做法各留下多少", 12, "start", "bold")
bars = [("保留轨迹", 72 / 281, "72 / 281", 1.0, "281 / 281"),
        ("监督 token", 0.25, "两成多", 0.80, "80%"),
        ("纠错轮", 0.0, "0", 1.0, "342 轮")]
for k, (lab, a, sa, b, sb) in enumerate(bars):
    x = 60 + k * 370
    f.text(x, by + 34, lab, 11.5, "start", "bold")
    for j, (v, s, col, who) in enumerate([(a, sa, RED, "丢弃整条"), (b, sb, GREEN, "mask 坏轮")]):
        yy = by + 44 + j * 24
        f.text(x + 62, yy + 13, who, 10, "end", color=MUTED)
        f.rect(x + 68, yy, max(220 * v, 1.5), 18, col, "none", 0, 3)
        f.text(x + 74 + 220 * v, yy + 13, s, 11, "start", "bold", col)
f.text(W - 48, Y + 50, "下方为第 11 课冒烟规模实测", 10.5, "end", color=MUTED)

# ================= ⑥ 能力构造 =================
Y = Y + 520 + 20
y = f.section(Y, 400, "⑥ 能力怎么造：原子能力拼成长上下文题，三轴参数化环境铺广度，专家共建数百轮练深度", "MID-02 · MID-03 · MID-04")
# 长上下文
x = 52
f.text(x, y + 6, "长上下文：先原子能力，再迭代拼题", 12.5, "start", "bold")
D = 24
dw = 10.5
rows_lc = [("检索", {13}, "找 1 篇"), ("聚合", {2, 7, 11, 17, 21}, "数同 repo 5 篇"), ("推理", {5, 18}, "两篇连起来")]
for j, (lab, hot, how) in enumerate(rows_lc):
    yy = y + 26 + j * 34
    f.text(x, yy + 14, lab, 11, "start", "bold")
    for k in range(D):
        f.rect(x + 34 + k * dw, yy, dw - 2, 20, ORANGE if k in hot else "#F3F4F6", DARK if k in hot else "#D0D5DD", 0.6, 2)
    f.text(x + 34 + D * dw + 4, yy + 14, how, 10, "start", color=MUTED)
yy = y + 132
f.text(x, yy + 14, "组合", 11, "start", "bold", DARK)
for k in range(D):
    hot = k in {5, 13, 18, 2, 7, 11, 17, 21}
    f.rect(x + 34 + k * dw, yy, dw - 2, 20, PURPLE if hot else "#F3F4F6", PURPLE if hot else "#D0D5DD", 0.6, 2)
f.text(x + 34 + D * dw + 4, yy + 14, "迭代拼题", 10, "start", "bold", PURPLE)
f.line(x + 34 + 12 * dw, yy - 2, x + 34 + 12 * dw, yy + 24, RED, 1.4, dash=True)
f.text(x + 34 + 12 * dw, yy + 36, "弱解题器只看前一半", 9.5, "middle", "bold", RED)
by = y + 196
f.text(x, by, "半窗口正确率（全窗口全是 1.0）", 11, "start", "bold")
for k, (lab, v) in enumerate([("检索", 0.57), ("聚合", 0.0), ("组合", 0.29)]):
    yy = by + 12 + k * 24
    f.text(x + 34, yy + 13, lab, 10.5, "end")
    f.rect(x + 40, yy, 220, 18, "#F3F4F6", "none", 0, 3)
    f.rect(x + 40, yy, max(220 * v, 1.5), 18, ORANGE if lab != "组合" else PURPLE, "none", 0, 3)
    f.text(x + 46 + 220 * v, yy + 13, f"{v:.2f}", 11, "start", "bold")
f.text(x, by + 100, "组合题由 agentic loop 迭代拼出；证据越分散，", 10.5, "start", color=MUTED)
f.text(x, by + 116, "只读一段越答不出：练的才是长上下文", 10.5, "start", color=MUTED)
# 三轴
x = 446
f.text(x, y + 6, "广覆盖：环境按三轴参数化 3 × 3 × 3 = 27", 12.5, "start", "bold")
axes = [("task", ["fix-bug", "add-feature", "data-report"]), ("文件系统", ["flat", "src-layout", "monorepo"]),
        ("OS", ["ubuntu bash", "alpine ash", "macOS zsh"])]
for j, (a, vals) in enumerate(axes):
    yy = y + 28 + j * 32
    f.text(x + 56, yy + 14, a, 11, "end", "bold")
    for k, v in enumerate(vals):
        pick = (j, k) in {(0, 0), (1, 2), (2, 1)}
        pick2 = (j, k) in {(0, 2), (1, 1), (2, 2)}
        col = ORANGE if pick else (BLUE if pick2 else GRAY)
        f.rect(x + 62 + k * 90, yy, 85, 22, "#FFF7ED" if pick else ("#DCEBFA" if pick2 else "#fff"), col, 1.2 if pick or pick2 else 0.8, 11)
        f.text(x + 104.5 + k * 90, yy + 15, v, 10, "middle", "bold" if pick or pick2 else "normal", col if pick or pick2 else INK)
f.text(x, y + 136, "橙 = 环境 1：修 bug · monorepo · Alpine", 10.5, "start", "bold", DARK)
f.text(x, y + 152, "蓝 = 环境 2：写报表 · src-layout · macOS", 10.5, "start", "bold", BLUE)
f.text(x, y + 172, "同一个 sed -i，在 macOS 要写 sed -i ''", 10.5, "start", color=MUTED)
f.text(x, y + 202, "六大垂直", 11.5, "start", "bold")
f.chain(x, y + 212, ["Coding", "Cowork", "CUA"], ORANGE, gap=10, size=10.5)
f.chain(x, y + 240, ["Design", "RSI", "Cyber"], ORANGE, gap=10, size=10.5)
f.text(x, y + 284, "基础能力另有：指令遵循 · 多模态感知 ·", 10.5, "start", color=MUTED)
f.text(x, y + 300, "通用推理 · 安全对齐", 10.5, "start", color=MUTED)
f.text(x, y + 330, "前序 SWE-Gym / SWE-smith：只沿 task 一轴扩", 10.5, "start", "bold", RED)
# 长程
x = 812
f.text(x, y + 6, "前沿深度：每步可靠度 p，T 步全对 = p^{T}", 12.5, "start", "bold")
gx, gy0, gw, gh = x + 40, y + 200, 290, 160
f.line(gx, gy0, gx + gw, gy0, GRAY)
f.line(gx, gy0, gx, gy0 - gh, GRAY)
Tmax = 500
for p, col in [(0.95, RED), (0.99, ORANGE), (0.999, GREEN)]:
    pts = []
    for T in range(1, Tmax + 1, 5):
        v = max(math.log10(p ** T), -8)
        pts.append((gx + gw * T / Tmax, gy0 - gh * (1 + v / 8)))
    f.path("M" + " L".join(f"{u:.1f} {v:.1f}" for u, v in pts), col, 1.8)
    f.text(gx + gw - 2, (pts[-1][1] - 6) if p > 0.95 else gy0 - 6, f"p={p}", 10, "end", "bold", col)
for e in (0, -4, -8):
    yy = gy0 - gh * (1 + e / 8)
    f.text(gx - 6, yy + 4, f"10^{{{e}}}" if e else "1", 9.5, "end", color=MUTED)
f.rect(gx + gw * 100 / Tmax, gy0 - gh, gw * 400 / Tmax, gh, "#ECE6FA", op=0.45)
f.text(gx + gw * 200 / Tmax, gy0 - gh + 28, "M4：数百轮", 11, "middle", "bold", PURPLE)
for T, lab in [(12, "公开 p50 12"), (40, "p90 40")]:
    xt = gx + gw * T / Tmax
    f.line(xt, gy0, xt, gy0 + 8, INK, 1.2)
f.text(gx, gy0 + 22, "公开轨迹 p50 = 12、p90 = 40 轮", 10, "start", "bold", INK)
xt = gx + gw * 300 / Tmax
f.line(xt, gy0 - gh, xt, gy0, INK, 0.8, dash=True)
f.text(xt, gy0 + 22, "T = 300", 9.5, "middle", color=MUTED)
f.text(gx + gw, gy0 + 22, "T", 10, "end", color=MUTED)
ry = gy0 + 44
f.text(x, ry, "T = 300、RL 每题 16 条 rollout，组内至少 1 条成功：", 10.5, "start", "bold")
for k, (p, col) in enumerate([(0.95, RED), (0.99, ORANGE)]):
    qv = p ** 300
    pv = 1 - (1 - qv) ** 16
    yy = ry + 12 + k * 24
    f.text(x + 50, yy + 13, f"p={p}", 10.5, "end", "bold", col)
    f.rect(x + 56, yy, max(280 * pv, 1.5), 18, col, "none", 0, 3)
    f.text(x + 62 + 280 * pv, yy + 13, f"{pv:.2f}" + ("  梯度为 0" if pv < 0.01 else ""), 11, "start", "bold", col)
f.text(x, ry + 76, "专家级长轨迹把 p 抬上去 = 给后训练的探索先验", 10.5, "start", "bold", PURPLE)
f.text(W - 48, Y + 50, "G = 16 为课程假设", 10.5, "end", color=MUTED)

# ================= ⑦ 跨 harness × effort =================
Y = Y + 400 + 20
y = f.section(Y, 430, "⑦ 部署泛化：同一条轨迹渲染成几十种 harness 协议，再在 harness 内部切 5 档推理力度", "MID-05")
x = 52
f.text(x, y + 6, "M4：行 = harness，列 = 推理力度", 12.5, "start", "bold")
effs = ["low", "medium", "high", "xhigh", "max"]
hs = ["Claude Code", "Codex", "OpenCode", "Pi", "WorkBuddy", "…几十种", "MiniMax Code"]
cx0, cww, chh = x + 96, 44, 24
for k, e in enumerate(effs):
    f.text(cx0 + k * cww + cww / 2, y + 30, e, 9.5, "middle", "bold", MUTED)
for j, h in enumerate(hs):
    yy = y + 38 + j * (chh + 3)
    own = h == "MiniMax Code"
    f.text(cx0 - 6, yy + 16, h, 10.5, "end", "bold" if own else "normal", DARK if own else INK)
    for k in range(5):
        f.rect(cx0 + k * cww, yy, cww - 3, chh, f"rgba(224,137,58,{0.25 + 0.15 * k:.2f})", DARK if own else "none", 1.4 if own else 0, 3)
f.text(x, y + 252, "MiniMax Code（自家）另做定向优化", 10.5, "start", "bold", DARK)
f.text(x, y + 282, "对照 SWE-agent / OpenHands 轨迹", 11.5, "start", "bold")
f.text(x, y + 298, "只有 1 种 harness、没有显式档位", 10.5, "start", color=MUTED)
for k in range(5):
    f.rect(cx0 + k * cww, y + 312, cww - 3, chh, "#9CD3A9" if k == 2 else "#F3F4F6", "none", 0, 3)
f.text(cx0 - 6, y + 328, "SWE-agent", 10.5, "end")
f.text(cx0 + 2 * cww + 20, y + 352, "只有一个隐式档", 10, "middle", color=MUTED)
# 协议渲染
x = 400
f.text(x, y + 6, "同一个动作“把第 24 行改掉”，三种协议", 12.5, "start", "bold")
f.rect(x, y + 22, 340, 32, "#ECE6FA", PURPLE, 1.2, 6)
f.text(x + 170, y + 43, "规范动作：(thought, edit, parse.py:24, obs)", 11, "middle", "bold", PURPLE)
protos = [("Claude Code", "tool_use  Edit", "{old_string, new_string}"),
          ("Codex", "function_call  apply_patch", "*** Begin Patch … @@"),
          ("SWE-agent", "纯文本命令", "edit 24:24 … end_of_edit")]
for j, (h, a, b) in enumerate(protos):
    yy = y + 78 + j * 64
    f.arrow(x + 16, y + 56 if j == 0 else yy - 16, x + 16, yy, PURPLE, 1.1)
    f.rect(x, yy, 340, 48, "#fff", GRAY, 1, 6)
    f.text(x + 34, yy + 20, h, 11.5, "start", "bold")
    f.text(x + 160, yy + 20, a, 10.5, "start", color=BLUE)
    f.text(x + 34, yy + 38, b, 10.5, "start", "bold", DARK)
f.text(x, y + 290, "只见过一种协议：换 harness 就写错参数名和补丁格式", 10.5, "start", "bold", RED)
f.text(x, y + 308, "行号编辑要还原成 old_string，还原不了就退回 Bash", 10.5, "start", color=MUTED)
# effort 分档
x = 790
f.text(x, y + 6, "effort 标签：按每轮思考 token 排名切 5 档", 12.5, "start", "bold")
mix_global = [0.9, 0.7, 0.45, 0.25, 0.1]
for j, (lab, mix, ok) in enumerate([("全体一起切", mix_global, False), ("每个 harness 内部切", [0.5] * 5, True)]):
    yy = y + 34 + j * 150
    f.text(x, yy + 10, lab, 11.5, "start", "bold", GREEN if ok else RED)
    for k in range(5):
        bx = x + 30 + k * 62
        hh = 90
        f.rect(bx, yy + 20, 40, hh * mix[k], BLUE, "none", 0, 2)
        f.rect(bx, yy + 20 + hh * mix[k], 40, hh * (1 - mix[k]), ORANGE, "none", 0, 2)
        f.text(bx + 20, yy + 124, effs[k], 9.5, "middle", color=MUTED)
    f.verdict(x + 30, yy + 140, ok, "档位只表示想得多少" if ok else "low ≈ OpenHands、max ≈ SWE-agent：档位成了 harness 标签", 10.5)
f.rect(x + 200, y + 16, 10, 10, BLUE)
f.text(x + 214, y + 25, "OpenHands（思考中位数几十）", 9.5, "start", color=MUTED)
f.rect(x + 200, y + 30, 10, 10, ORANGE)
f.text(x + 214, y + 39, "SWE-agent（≈ 70）", 9.5, "start", color=MUTED)
f.text(W - 48, Y + 418, "档位构成为示意；5 档名称与 harness 名单照抄原文", 10.5, "end", color=MUTED)

# ================= 账本 =================
Y = Y + 430 + 20
led = ["图像：MD5 查全 0.33 → pHash d≤12 查全 0.97、误并 0",
       "相关性 cos≥0.22：原图保留 98.5%、错配拦 96.7%；卡 0.30 原图只剩 54%",
       "轨迹：400 → 295（死循环 105）→ 281；丢弃整条 72/281、纠错轮 0",
       "mask 坏轮：281/281 条、监督 token 80%、纠错轮 342",
       "长上下文半窗口：检索 0.57 / 聚合 0 / 组合 0.29；三轴 3×3×3 = 27",
       "公开轨迹 p50 12、p90 40 轮 vs 数百轮；5 档 effort；几十种 harness"]
f.rect(30, Y, W - 60, 150, "#fff", "#8A94A6", 1.4, 10)
f.text(52, Y + 28, "账本", 15, "start", "bold")
for k, s_ in enumerate(led):
    f.text(52 + (k % 2) * 560, Y + 56 + (k // 2) * 22, s_, 11.5)
f.text(52, Y + 132, "示意：50 轮例子、组大小、档位构成、分布点、pHash 位图；G = 16 为课程假设", 11, color=MUTED)
f.h = Y + 170
f.save(Path(__file__).with_name("m4-d1.svg"))

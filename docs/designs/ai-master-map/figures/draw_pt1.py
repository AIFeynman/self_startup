"""PT1 预训练算法：目标、优化器、学习率与 batch。数字照抄 map.json（PT.1–PT.3）；
NS5 / DSV4 hybrid 复合多项式、2D 二次碗上的 SGD / 动量 / Adam 轨迹、0.2√688 用 Python 算；
例句、ln V、学习率 / loss 曲线形状、logit 曲线形状为示意（图上标出）。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"
f, y = start("PT1", "贯穿例子：一句「猫 坐 在 垫 子 上」→ 用什么目标算 loss → 梯度怎么变成一步更新 → 学习率与 batch")
y = system_panel(f, y, "PT1")


def sep(yy, x0=50, x1=1150):
    f.line(x0, yy, x1, yy, "#D5DAE1", 1, dash=True)


# ---------------- ② 训练目标 ----------------
H2 = 520
y0 = y
y = f.section(y, H2, "② 一句 6 个 token：自回归监督 5 个，MLM 只 15%，ELECTRA 全部，MTP 每位 2 个", "PT.1.1–PT.1.6")
toks = ["猫", "坐", "在", "垫", "子", "上"]
TX, CWd = 220, 58
rows = [
    ("自回归 CLM", "attn", [(t, i < 5) for i, t in enumerate(toks)], "→ 下一个", "−ln p：p = 0.5 → 0.69，p = 0.01 → 4.61"),
    ("MLM（BERT）", "ffn", [("猫", False), ("[M]", True), ("在", False), ("垫", False), ("子", False), ("上", False)], "补被遮的", "15% 位置：80% [MASK]、10% 随机、10% 不变"),
    ("ELECTRA", "idx", [("猫", True), ("站", True), ("在", True), ("垫", True), ("子", True), ("上", True)], "每格：换过吗", "全位置监督，同算力 GLUE 显著优于 BERT"),
    ("Span / FIM", "purple", [("猫", False), ("<X>", True), ("垫", False), ("子", False), ("上", False), ("", False)], "生成被遮片段", "T5 遮 15%、平均 span 3；FIM 50% 改 PSM/SPM，左到右几乎零损失"),
    ("掩码扩散", "emb", [("[M]", True), ("坐", False), ("[M]", True), ("垫", False), ("[M]", True), ("上", False)], "按比例 t 去噪", "MDLM = 不同遮盖率 MLM 加权；LLaDA 8B × 2.3T ≈ Llama 3 8B"),
    ("MTP", "attn", [(t, i < 4) for i, t in enumerate(toks)], "→ 下一个 + 再下一个", "DSV3 权重 0.3 → 0.1；n = 4 时 13B HumanEval +12%"),
]
for r, (nm, kind, cells, act, note) in enumerate(rows):
    yy = y + 6 + r * 50
    f.text(TX - 12, yy + 20, nm, 12, "end", "bold")
    fill, st = KIND[kind]
    for i, (t, sup) in enumerate(cells):
        if not t:
            continue
        f.rect(TX + i * CWd, yy, CWd - 6, 28, fill if sup else "#FFFFFF", st if sup else "#C3C9D3", 1.6 if sup else 0.8, 4)
        f.text(TX + i * CWd + (CWd - 6) / 2, yy + 19, t, 11.5, "middle", "bold", INK if sup else MUTED)
        if r in (0, 5) and sup:
            f.curve(TX + i * CWd + 40, yy + 2, TX + (i + 1) * CWd + 12, yy + 2, bend=-8, color=st, sw=1)
        if r == 5 and i < 4:
            f.curve(TX + i * CWd + 30, yy + 28, TX + (i + 2) * CWd + 20, yy + 30, bend=10, color=GREEN, sw=0.9)
    nsup = sum(1 for t, s in cells if s)
    f.text(TX + 6 * CWd + 8, yy + 19, act, 11, "start", "bold", st)
    f.text(TX + 6 * CWd + 150, yy + 19, note, 10.5, "start", color=INK)
f.text(TX + 6 * CWd + 8, y + 6 + 5 * 50 + 44, "绿弧 = MTP 模块额外预测 t + 2", 10, "start", "bold", GREEN)
f.text(TX - 12, y + 6 + 5 * 50 + 44, "有色格 = 算 loss 的位置", 10, "end", color=MUTED)
sep(y + 318)
# 初始 loss + 对比学习
f.text(60, y + 342, "开训检查：随机模型对 V 个 token 均匀猜，loss ≈ ln V", 12, "start", "bold")
V = 6400
f.numberline(80, y + 396, 460, 0, 20, 2, [], "", INK)
f.dot(80 + 460 * math.log(V) / 20, y + 396, 6, GREEN, GREEN)
f.text(80 + 460 * math.log(V) / 20, y + 380, f"minimind V = 6,400 → {math.log(V):.2f} ✓", 11, "middle", "bold", GREEN)
f.dot(80 + 460, y + 396, 6, RED, RED)
f.text(80 + 460, y + 380, "初始 20 → logits 尺度错 ✗", 11, "end", "bold", RED)
f.text(60, y + 436, "跨分词器比较用 bits-per-byte；ppl = e^{loss}；z-loss 加 log²Z 防 logit 漂移", 10.5, color=MUTED)
CX = 660
f.text(CX, y + 342, "对比学习 InfoNCE：一个 batch 的相似度矩阵，对角线是正例", 12, "start", "bold")
sim = [0.9, 0.2, 0.1, 0.15, 0.1, 0.85, 0.2, 0.05, 0.2, 0.1, 0.8, 0.15, 0.1, 0.2, 0.1, 0.9]
f.cells(CX + 10, y + 356, sim, cw=22, ch=22, cols=4, color=(63, 134, 204), hot={0, 5, 10, 15})
f.text(CX + 110, y + 372, "−log e^{s(q,k⁺)/τ} / Σ e^{s(q,k)/τ}", 11, "start", "bold", BLUE)
f.text(CX + 110, y + 394, "CLIP：32K batch、可学习 τ；SigLIP 改 sigmoid", 10.5, "start")
f.text(CX + 110, y + 414, "M4 ViT：CoCa 预训练，学习率为 LLM 的 1/10", 10.5, "start", color=MUTED)
f.text(CX + 110, y + 434, "PT.1.4 · 嵌入模型 E5/GTE、LLM2Vec", 10, "start", color=MUTED)
y = y0 + H2 + 20

# ---------------- ③ 一阶优化器 ----------------
H3 = 450
y0 = y
y = f.section(y, H3, "③ 同一个狭长碗：SGD 在陡方向来回弹，动量把来回抵消，Adam 按坐标除以 √v 把两方向步长拉平", "PT.2.1 · PT.2.2 · PT.2.3 · PT.2.4 · PT.2.5")


def run(kind, steps=30):
    x, yv = -0.3, 0.9
    m = [0, 0]
    v = [0, 0]
    pts = [(x, yv)]
    for t in range(1, steps + 1):
        g = [10 * x, 1 * yv]
        if kind == "sgd":
            x -= 0.19 * g[0]
            yv -= 0.19 * g[1]
        elif kind == "mom":
            m = [0.8 * m[0] + g[0], 0.8 * m[1] + g[1]]
            x -= 0.04 * m[0]
            yv -= 0.04 * m[1]
        else:
            m = [0.9 * m[0] + 0.1 * g[0], 0.9 * m[1] + 0.1 * g[1]]
            v = [0.95 * v[0] + 0.05 * g[0] ** 2, 0.95 * v[1] + 0.05 * g[1] ** 2]
            mh = [mi / (1 - 0.9 ** t) for mi in m]
            vh = [vi / (1 - 0.95 ** t) for vi in v]
            x -= 0.08 * mh[0] / (math.sqrt(vh[0]) + 1e-8)
            yv -= 0.08 * mh[1] / (math.sqrt(vh[1]) + 1e-8)
        pts.append((x, yv))
    return pts


PW, PH = 220, 170
for k, (nm, kind, col, note) in enumerate([("SGD（η = 0.19）", "sgd", RED, "陡方向来回弹"), ("动量 μ = 0.8", "mom", ORANGE, "来回被抵消"), ("Adam（β₂ = 0.95）", "adam", GREEN, "两方向步长一样")]):
    ox, oy = 70 + k * 250, y + 20
    f.rect(ox, oy, PW, PH, "#FFFFFF", "#C3C9D3", 1, 4)
    cx, cy = ox + PW / 2, oy + PH / 2
    for lv in (0.02, 0.1, 0.25, 0.45):
        f.ellipse(cx, cy, math.sqrt(2 * lv / 10) * 300, math.sqrt(2 * lv) * 75, "none", "#D5DAE1", 0.9)
    pts = run(kind)
    d = " ".join(f"{'M' if i == 0 else 'L'}{cx + px * 300:.1f} {cy - py * 75:.1f}" for i, (px, py) in enumerate(pts) if abs(px) < 0.36 and abs(py) < 1.1)
    f.path(d, col, 1.6)
    f.dot(cx - 90, cy - 0.9 * 75, 3.5, col, col)
    f.dot(cx, cy, 3, "#fff", INK, 1.2)
    f.text(ox, oy - 6, nm, 11.5, "start", "bold", col)
    f.text(ox + PW / 2, oy + PH + 16, note, 10.5, "middle", "bold", col)
f.text(70, y + 228, "f = ½(10x² + y²)，从 (−0.3, 0.9) 走 30 步，轨迹为真实迭代；Transformer 块间曲率差更大", 10.5, color=MUTED)
# 右：状态字节
RX = 830
f.line(RX - 18, y + 4, RX - 18, y + 240, "#D5DAE1", 1, dash=True)
f.text(RX, y + 10, "每个参数额外存多少优化器状态", 12, "start", "bold")
st = [("SGD", 0, GRAY), ("动量 / Lion", 4, ORANGE), ("Adam m + v", 8, RED), ("8-bit Adam", 2, GREEN), ("Adam-mini", 4.4, GREEN), ("Adafactor", 0.3, GREEN)]
for k, (nm, b, col) in enumerate(st):
    yy = y + 26 + k * 26
    f.text(RX + 86, yy + 13, nm, 10.5, "end")
    f.rect(RX + 92, yy + 2, max(2, b * 22), 15, col, "none", 0, 3, op=0.8)
    f.text(RX + 98 + b * 22, yy + 14, f"{b:g} B", 10.5, "start", "bold", col)
f.text(RX, y + 194, "FP32 字节为估算：8-bit 降 75%、Adam-mini 降 45–50%", 9.5, color=MUTED)
f.text(RX, y + 212, "Adafactor 行列分解 O(m+n)；GaLore：24GB 卡训 7B", 9.5, color=MUTED)
sep(y + 252)
f.text(60, y + 276, "AdamW：w ← w − η(m̂/(√v̂ + ε) + λw)，衰减不被 √v 缩放", 12, "start", "bold", DARK)
f.text(60, y + 298, "配置红线：", 11.5, "start", "bold", RED)
f.chain(140, y + 284, ["1D / Embedding：wd = 0", "β₂ = 0.95（0.999 记 1000 步）", "梯度裁剪 1.0", "update RMS ≈ 0.2"], RED, 14, 10.5)
f.text(60, y + 336, "Lion：u = sign(β₁m + (1−β₁)g)，只存 1 份动量；lr 小 3–10×、wd 大 3–10×；大 batch 才赢", 11, "start", "bold", ORANGE)
f.text(60, y + 358, "Sophia：对角 Hessian + 裁剪，GPT-2 规模步数 ≈ AdamW 一半（独立横评优势缩小）", 10.5, color=MUTED)
f.text(60, y + 380, "Shampoo：W ← W − η L^{−1/4} G R^{−1/4}，AlgoPerf 墙钟快 ≈ 28%", 10.5, color=MUTED)
f.text(560, y + 380, "SOAP 在其特征基里跑 Adam：迭代 −40%、墙钟 −35%", 10.5, color=MUTED)
y = y0 + H3 + 20

# ---------------- ④ Muon ----------------
H4 = 565
y0 = y
y = f.section(y, H4, "④ Muon：把动量矩阵的奇异值全推到 1（UVᵀ）；NS5 推不动 1e-5，M4 换 10 步系数表推到 0.997", "PT.2.6 · PT.2.7 · PT.2.8 · PT.2.9")
f.text(60, y + 8, "X₀ = M/‖M‖_{F} 的奇异值（对数轴，示意矩阵）", 12, "start", "bold")
svals = [0.9, 0.3, 0.1, 0.03, 1e-3, 1e-5]
a5, b5, c5 = 3.4445, -4.7750, 2.0315


def comp(s, steps):
    for A, B, C in steps:
        s = A * s + B * s ** 3 + C * s ** 5
    return s


NS5 = [(a5, b5, c5)] * 5
HYB = [(a5, b5, c5)] * 8 + [(2, -1.5, 0.5)] * 2
outs = [comp(v, NS5) for v in svals]
BX, BY, BH = 80, y + 30, 120


def lbar(x, v, col, lab=True):
    h = BH * (math.log10(max(v, 1e-6)) + 6) / 7
    f.rect(x, BY + BH - h, 20, h, col, "none", 0, 2, op=0.85)
    if lab:
        f.text(x + 10, BY + BH - h - 4, f"{v:.2g}", 9.5, "middle", "bold", col)


for i, v in enumerate(svals):
    lbar(BX + i * 30, v, BLUE)
f.text(BX + 85, BY + BH + 16, "M：被前 2 个方向垄断", 10.5, "middle", "bold", BLUE)
f.arrow(BX + 186, BY + 70, BX + 236, BY + 70, INK, 1.4, "NS5 ×5")
for i, v in enumerate(outs):
    lbar(BX + 250 + i * 30, v, ORANGE)
f.text(BX + 335, BY + BH + 16, "≈ UVᵀ：大的到 0.7–1.2，1e-3 → 0.47，1e-5 → 0.005", 10.5, "middle", "bold", ORANGE)
f.text(60, BY + BH + 40, "每步 X ← aX + b(XXᵀ)X + c(XXᵀ)²X：只改奇异值 σ ← aσ + bσ³ + cσ⁵，U、V 不动", 10.5, color=MUTED)
# 曲线
GX, GY, GW, GH = 640, y + 24, 340, 170
f.rect(GX, GY, GW, GH, "#FFFFFF", "#C3C9D3", 1)
f.text(GX, GY - 8, "输入 σ（对数轴）→ 迭代后 F(σ)", 11, "start", "bold")
for e in range(-6, 1):
    xx = GX + GW * (e + 6) / 6
    f.line(xx, GY, xx, GY + GH, "#EEF0F3", 0.8)
    f.text(xx, GY + GH + 13, f"1e{e}" if e else "1", 9.5, "middle", color=MUTED)
for v_ in (0, 0.5, 1):
    f.text(GX - 5, GY + GH * (1 - v_ / 1.2) + 4, f"{v_:g}", 9.5, "end", color=MUTED)
for steps, col, lab in [(NS5, ORANGE, "NS5（∏a ≈ 485）"), (HYB, BLUE, "DSV4 8+2 步（∏a ≈ 7.9×10⁴）")]:
    d = " ".join(f"{'M' if i == 0 else 'L'}{GX + GW * i / 120:.1f} {GY + GH * (1 - min(1.2, comp(10 ** (-6 + 6 * i / 120), steps)) / 1.2):.1f}" for i in range(121))
    f.path(d, col, 2)
xe = GX + GW * 1 / 6
f.dot(xe, GY + GH * (1 - 0.997 / 1.2), 5, GREEN, GREEN)
f.dot(xe, GY + GH * (1 - comp(1e-5, HYB) / 1.2), 4, BLUE, BLUE)
f.dot(xe, GY + GH * (1 - comp(1e-5, NS5) / 1.2), 4, ORANGE, ORANGE)
f.line(xe, GY, xe, GY + GH, RED, 1, dash=True)
f.text(GX + GW + 8, GY + 20, "σ = 1e-5 处：", 11, "start", "bold", RED)
f.text(GX + GW + 8, GY + 40, "M4 表 3 → 0.997", 11, "start", "bold", GREEN)
f.text(GX + GW + 8, GY + 58, "∏a ≈ 1.94×10⁵", 10, "start", color=GREEN)
f.text(GX + GW + 8, GY + 80, f"DSV4 → {comp(1e-5, HYB):.2f}", 11, "start", "bold", BLUE)
f.text(GX + GW + 8, GY + 100, f"NS5 → {comp(1e-5, NS5):.3f}", 11, "start", "bold", ORANGE)
f.text(GX + GW + 8, GY + 126, "M4 第 1 步 a = 4.7325", 10, "start", color=MUTED)
f.text(GX + GW + 8, GY + 142, "末步 (2, −1.5, 0.5)", 10, "start", color=MUTED)
f.text(GX + GW + 8, GY + 158, "锁 f(1)=1、f′(1)=0", 10, "start", color=MUTED)
f.text(GX + GW - 6, GY + GH - 40, "橙 NS5（0.7–1.2 振荡）", 10.5, "end", "bold", ORANGE)
f.text(GX + GW - 6, GY + GH - 24, "蓝 DSV4 hybrid", 10.5, "end", "bold", BLUE)
f.text(GX + GW - 6, GY + GH - 8, "● M4（只有原文点）", 10.5, "end", "bold", GREEN)
sep(y + 238)
# 缩放与分组
f.text(60, y + 262, "缩放：msign 的 RMS = 1/√max(m,n)，乘 0.2√max(m,n) → RMS = 0.2，对齐 AdamW", 12, "start", "bold", DARK)
f.text(60, y + 290, "谁走 Muon（M4）", 12, "start", "bold")
parts = [("Embedding", "AdamW", "查表，每次只动几行"), ("QKV（按 head 拆）", "Muon", ""), ("MLP fc1 = [gate; up]", "Muon", ""), ("MLP fc2", "Muon", ""), ("RMSNorm γ / bias", "AdamW", "1D"), ("ViT（AdamW 预训练过）", "AdamW", "中途换 Muon 表示漂移"), ("LM head", "AdamW", "logit 对尺度敏感")]
for k, (nm, opt, why) in enumerate(parts):
    yy = y + 302 + k * 26
    ok = opt == "Muon"
    f.rect(60, yy, 200, 22, *(KIND["idx"] if ok else KIND["gray"]), 1.2, 4)
    f.text(160, yy + 15, nm, 10.5, "middle", "bold", GREEN if ok else INK)
    f.text(270, yy + 15, opt, 10.5, "start", "bold", GREEN if ok else MUTED)
    if why:
        f.text(330, yy + 15, why, 10, "start", color=MUTED)
# fc1 拆块
FX = 640
f.text(FX, y + 290, "语义块各自正交化：fc1 1376×256 按行切", 12, "start", "bold")
f.rect(FX, y + 304, 60, 150, *KIND["ffn"], 1.4, 2)
f.text(FX + 30, y + 384, "整块", 10.5, "middle", "bold", BLUE)
f.text(FX + 30, y + 470, "1376×256", 10, "middle", color=MUTED)
f.arrow(FX + 70, y + 380, FX + 110, y + 380, INK, 1.3)
for k, nm in enumerate(["gate", "up"]):
    f.rect(FX + 120, y + 304 + k * 78, 60, 72, *(KIND["attn"] if k == 0 else KIND["idx"]), 1.4, 2)
    f.text(FX + 150, y + 344 + k * 78, nm, 11, "middle", "bold")
    f.text(FX + 190, y + 344 + k * 78, f"688×256 → 各乘 0.2√688 = {0.2 * math.sqrt(688):.2f}", 10.5, "start", "bold", ORANGE if k == 0 else GREEN)
f.text(FX + 120, y + 470, "不拆：两块奇异值混在一起，块间 RMS 不均", 10.5, "start", color=RED)
f.text(FX + 120, y + 488, "Gram 按小维建（256²），反了慢约 28 倍", 10, "start", color=MUTED)
y = y0 + H4 + 20

# ---------------- ⑤ Muon 稳定与工程 ----------------
H5 = 290
y0 = y
y = f.section(y, H5, "⑤ Muon 的配套：logit 要封顶、分片要先 gather、后训练动量要降、横评要同等调参", "PT.2.10 · PT.2.11 · PT.2.12 · PT.2.13")
LX, LY, LW, LH = 80, y + 24, 300, 130
f.rect(LX, LY, LW, LH, "#FFFFFF", "#C3C9D3", 1)
f.text(LX, LY - 8, "max attention logit 随训练（形状示意）", 11, "start", "bold")
d1 = " ".join(f"{'M' if i == 0 else 'L'}{LX + LW * i / 60:.1f} {LY + LH - min(LH - 4, 12 + 1.9 * i + (40 if 40 < i < 44 else 0)):.1f}" for i in range(61))
d2 = " ".join(f"{'M' if i == 0 else 'L'}{LX + LW * i / 60:.1f} {LY + LH - (12 + 50 * (1 - math.exp(-i / 12))):.1f}" for i in range(61))
f.path(d1, RED, 1.8)
f.path(d2, GREEN, 1.8)
f.line(LX, LY + LH - 100, LX + LW, LY + LH - 100, ORANGE, 1, dash=True)
f.text(LX + 110, LY + LH - 86, "τ = 100（K2 QK-Clip 阈值）", 10, "start", "bold", ORANGE)
f.text(LX + 6, LY + 16, "无 QK-Norm：破百 → softmax 饱和", 10.5, "start", "bold", RED)
f.text(LX + LW - 4, LY + LH - 20, "M4：per-head QK-Norm", 10.5, "end", "bold", GREEN)
f.text(60, y + 182, "QK-Clip：超阈值的 head 把 W_{q}、W_{k} 各乘 √(τ/S_{max})；K2 15.5T 零 loss spike", 10.5, "start", "bold", ORANGE)
f.text(60, y + 202, "MLA 缓存压缩 K/V 加不了 QK-Norm → 用 QK-Clip", 10.5, color=MUTED)
# 分布式
DX = 450
f.line(DX - 18, y + 4, DX - 18, y + 230, "#D5DAE1", 1, dash=True)
f.text(DX, y + 10, "ZeRO-1 下的 Muon", 12, "start", "bold")
for k in range(4):
    f.rect(DX + 10, y + 26 + k * 22, 40, 18, *(KIND["ffn"] if k == 1 else KIND["gray"]), 1, 2)
    f.text(DX + 30, y + 39 + k * 22, f"rank{k}", 9.5, "middle", "bold" if k == 1 else "normal", BLUE if k == 1 else MUTED)
f.arrow(DX + 56, y + 70, DX + 96, y + 70, INK, 1.2, "gather")
f.rect(DX + 100, y + 26, 40, 84, *KIND["ffn"], 1.4, 2)
f.arrow(DX + 146, y + 70, DX + 186, y + 70, INK, 1.2, "NS")
f.rect(DX + 190, y + 48, 40, 18, *KIND["ffn"], 1.4, 2)
f.text(DX + 210, y + 84, "只留本片", 10, "middle", "bold", BLUE)
f.text(DX, y + 132, "每步 3 次矩阵乘，10 步 = 30 次", 10.5)
f.text(DX, y + 152, "Moonlight 16B-A3B × 5.7T：≈ 2× AdamW 效率", 10.5, "start", "bold", GREEN)
f.text(DX, y + 172, "Dion：低秩近似，少传整矩阵", 10, color=MUTED)
# 动量
MX = 770
f.line(MX - 18, y + 4, MX - 18, y + 230, "#D5DAE1", 1, dash=True)
f.text(MX, y + 10, "后训练降 Muon 动量（M4 MOPD）", 12, "start", "bold")
for k, (nm, v, col) in enumerate([("β = 0.95", 0.060, RED), ("β = 0.80", 0.048, GREEN)]):
    yy = y + 30 + k * 28
    f.text(MX + 64, yy + 14, nm, 11, "end", "bold", col)
    f.rect(MX + 70, yy + 2, v * 3000, 16, col, "none", 0, 3, op=0.8)
    f.text(MX + 76 + v * 3000, yy + 15, f"−{v:.3f}", 11, "start", "bold", col)
f.text(MX, y + 102, "稳态 log-prob gap（越短越好）；β = 0.5 无额外收益", 10, color=MUTED)
f.text(MX, y + 126, "100 步噪声位移比：预测 0.466×，实测 0.464×", 10.5, "start", "bold", DARK)
f.text(MX, y + 146, "（64 个 router 层）β 大 → 弱偏差被 NS 放大成漂移", 10, color=MUTED)
f.text(MX, y + 172, "严格横评：宣称加速被高估，1.2B 上 ≈ 1.1×", 10.5, "start", "bold", RED)
f.text(MX, y + 192, "比 WSD 类必须用衰减后的终点 loss", 10, color=MUTED)
f.text(MX, y + 212, "AdamW↔Muon 预训练 / 微调失配会削弱收益", 10, color=MUTED)
y = y0 + H5 + 20

# ---------------- ⑥ 学习率与 batch ----------------
H6 = 500
y0 = y
y = f.section(y, H6, "⑥ Cosine 要先定总步数；WSD 稳定期可分叉、短衰减追平；batch 过了噪声尺度就递减", "PT.3.1–PT.3.6")
GX, GY, GW, GH = 80, y + 30, 480, 170
f.rect(GX, GY, GW, GH, "#FFFFFF", "#C3C9D3", 1)
f.text(GX, GY - 10, "学习率（同一预算 T，形状示意）", 11.5, "start", "bold")
Tw, T = 0.05, 1.0


def lr_cos(t):
    return t / Tw if t < Tw else 0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * (t - Tw) / (T - Tw)))


def lr_wsd(t, Td=0.2, end=1.0):
    if t < Tw:
        return t / Tw
    if t < end - Td:
        return 1.0
    return max(0.0, 1 - math.sqrt((t - (end - Td)) / Td))


for fn, col in [(lr_cos, BLUE), (lr_wsd, ORANGE)]:
    d = " ".join(f"{'M' if i == 0 else 'L'}{GX + GW * i / 200:.1f} {GY + GH - 10 - (GH - 20) * fn(i / 200):.1f}" for i in range(201))
    f.path(d, col, 2)
d = " ".join(f"{'M' if i == 96 else 'L'}{GX + GW * i / 200:.1f} {GY + GH - 10 - (GH - 20) * lr_wsd(i / 200, 0.12, 0.6):.1f}" for i in range(96, 121))
f.path(d, GREEN, 1.8, dash=True)
f.text(GX + GW * 0.6 + 6, GY + GH - 40, "← 分叉：稳定期 ckpt 短退火", 10, "start", "bold", GREEN)
f.text(GX + 6, GY + GH - 24, "← warmup", 10, "start", "bold", MUTED)
f.text(GX + GW * 0.42, GY + 46, "Cosine", 11, "middle", "bold", BLUE)
f.text(GX + GW * 0.60, GY + 32, "WSD 稳定期", 11, "middle", "bold", ORANGE)
f.text(GX + GW * 0.9, GY + 70, "1−√ 衰减 20%", 10.5, "middle", "bold", ORANGE)
# loss
LX, LY = 640, y + 30
f.rect(LX, LY, 300, GH, "#FFFFFF", "#C3C9D3", 1)
f.text(LX, LY - 10, "验证 loss（形状示意）", 11.5, "start", "bold")


def loss_curve(fn):
    pts, acc = [], 0
    for i in range(201):
        t = i / 200
        acc += 0.02
        base = 2.2 + 3.0 * math.exp(-6 * t)
        pts.append(base + 0.35 * fn(t))
    return pts


for fn, col in [(lr_cos, BLUE), (lr_wsd, ORANGE)]:
    pts = loss_curve(fn)
    d = " ".join(f"{'M' if i == 0 else 'L'}{LX + 300 * i / 200:.1f} {LY + 10 + (GH - 20) * (5.4 - v) / 3.4:.1f}" for i, v in enumerate(pts))
    f.path(d, col, 2)
f.text(LX + 170, LY + 40, "稳定期 WSD 高于 Cosine", 10.5, "middle", "bold", ORANGE)
f.text(LX + 296, LY + GH - 30, "衰减后追平", 10.5, "end", "bold", GREEN)
f.text(LX + 310, LY + 20, "比较只看衰减后", 10.5, "start", "bold", RED)
f.text(LX + 310, LY + 38, "终点 loss（误差带 0.02）", 10, "start", color=MUTED)
f.text(LX + 310, LY + 70, "MiniCPM：≈ 10% 衰减", 10.5)
f.text(LX + 310, LY + 88, "追平余弦", 10.5)
f.text(LX + 310, LY + 116, "M4：WSD 峰值 2×10⁻⁵", 10.5, "start", "bold", DARK)
f.text(LX + 310, LY + 134, "weight decay 0.1", 10.5, "start", color=DARK)
sep(y + 226)
f.text(60, y + 250, "数字：", 12, "start", "bold")
f.chain(110, y + 236, ["warmup：GPT-3 375M token / Llama 2 2,000 步", "Cosine 周期比训练长 > 25% 明显变差", "minimind 5e-4（5e-3 发散，5e-5 极慢）"], BLUE, 14, 10.5)
f.text(60, y + 290, "可塑性陷阱：退火压太死，后续 RL 学不动 → 从 WSD 稳定期取 checkpoint；OLMo 2 对多次退火做 soup", 11, "start", "bold", RED)
f.text(60, y + 312, "Schedule-Free AdamW：x ← (1−c)x + cz，c = 1/(t+1)；AlgoPerf 2024 冠军", 10.5, color=MUTED)
f.text(700, y + 312, "EMA / LAWA 权重平均 ≈ 免费退火", 10.5, color=MUTED)
# batch
BX0, BY0 = 80, y + 336
f.text(60, BY0, "batch：达到同一 loss 所需步数 S = S_{min}(1 + B_{noise}/B)（形状示意，B_{noise} ≈ tr(Σ)/|G|²）", 11.5, "start", "bold")
for k, B in enumerate([64, 128, 256, 512, 1024, 2048, 4096, 8192]):
    Bn = 1024
    S = 1 + Bn / B
    E = S * B / (1 + Bn)
    bx = BX0 + k * 62
    f.rect(bx, BY0 + 80 - S * 4, 22, S * 4, BLUE, "none", 0, 2, op=0.8)
    f.rect(bx + 24, BY0 + 80 - E * 8, 22, E * 8, ORANGE, "none", 0, 2, op=0.8)
    f.text(bx + 23, BY0 + 94, f"{B}", 9.5, "middle", color=MUTED)
f.text(BX0 + 8 * 62 + 10, BY0 + 40, "蓝 = 步数，橙 = 总样本", 10.5, "start", "bold")
f.text(BX0 + 8 * 62 + 10, BY0 + 60, "B < B_{noise} 近线性加速，过了就白花样本", 10.5, "start", color=MUTED)
f.text(BX0 + 8 * 62 + 10, BY0 + 80, "critical batch 主要随数据量涨；梯度累积 8 步要 loss ÷ 8", 10.5, "start", color=MUTED)
y = y0 + H6 + 20

# ---------------- ⑦ 对比 ----------------
rows7 = [("σ = 1e-5 处 NS 输出", "NS5 5 步", 0.005, "M4 10 步表", 0.997, "{:g}"),
         ("课程算例 update RMS（目标 0.2）", "NS5", 0.117, "M4 表 3", 0.2, "{:g}"),
         ("计算效率（Moonlight 16B-A3B）", "AdamW", 1, "Muon", 2, "{:g}×"),
         ("优化器状态显存", "32-bit Adam", 100, "8-bit Adam", 25, "{:g}%"),
         ("迭代数（360M/660M）", "AdamW", 100, "SOAP", 60, "{:g}%"),
         ("在线蒸馏稳态 gap（绝对值）", "Muon β = 0.95", 0.060, "β = 0.80", 0.048, "{:g}")]
H7 = 92 + len(rows7) * 44
y0 = y
y = f.section(y, H7, "⑦ 经典 vs 新做法：同一指标一行（红 = 旧，绿 = 新；条长按行内最大值）", "PT.2.3 · PT.2.5 · PT.2.6 · PT.2.9 · PT.2.12")
for k_, (topic, a, va, b, vb, fmt) in enumerate(rows7):
    yy = y + 6 + k_ * 44
    f.text(60, yy + 26, topic, 11.5, "start", "bold")
    mx = max(va, vb)
    for j, (nm, v, c) in enumerate([(a, va, RED), (b, vb, GREEN)]):
        bx = 340 + j * 410
        f.text(bx, yy + 12, nm, 11, "start", "bold", c)
        f.rect(bx, yy + 18, max(2, 260 * v / mx), 14, c, "none", 0, 3, op=0.8)
        f.text(bx + max(2, 260 * v / mx) + 6, yy + 30, fmt.format(v), 11.5, "start", "bold", c)
f.text(60, y + 14 + len(rows7) * 44, "8-bit 的 25% 由「显存约降 75%」换算、SOAP 的 60% 由「迭代少约 40%」换算；其余照抄材料", 10, color=MUTED)
y = y0 + H7 + 20

y = lineage_panel(f, y, "PT1", "⑧")
finish(f, y, "PT1", "账本：ln 6400 = 8.76 · NS5 (3.4445, −4.7750, 2.0315) ∏a ≈ 485，1e-5 → 0.005；DSV4 → 0.69；M4 → 0.997 · update RMS 0.2，fc1 块 0.2√688 = 5.25 · K2 τ = 100 · β 0.95 → 0.80：gap −0.060 → −0.048 · M4 WSD 峰值 2e-5、wd 0.1 · 例句、碗形轨迹参数、lr / loss / logit 曲线与 batch 曲线为示意")

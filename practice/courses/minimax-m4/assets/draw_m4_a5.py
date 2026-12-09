"""A5 原生多模态视觉通路（第 05 课）：一张图 / 一段视频怎么变成 LM 序列里的 token，每一步压缩多少。
数字来自 spec/points.json（MM-01~08、PT-03）与第 05 课课文；照片的像素预算 1,200 token 为假设值（用来得到 intuition 里的 1,120×840 算例）。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, INK, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

D_VIT, D_FF, L_VIT, D_LM, P, F = 1280, 5120, 32, 7168, 14, 28


def resize(h, w, budget):
    beta = math.sqrt(h * w / budget)
    if beta <= 1:
        return F * round(h / F), F * round(w / F)
    return F * math.floor(h / beta / F), F * math.floor(w / beta / F)


ph, pw = resize(3000, 4000, 1200 * F * F)
sh, sw = resize(1080, 1920, 896 * 896)
n_patch, n_tok = ph * pw // (P * P), ph * pw // (F * F)
s_tok = sh * sw // (F * F)
attn_p = 4 * D_VIT * D_VIT + 4 * D_VIT
ffn_p = 2 * D_VIT * D_FF + D_FF + D_VIT
ln_p = 4 * D_VIT
layer_p = attn_p + ffn_p + ln_p
patch_p = 2 * P * P * 3 * D_VIT
vit_total = L_VIT * layer_p + patch_p + 2 * D_VIT
theta = [10000 ** (-2 * j / 26) for j in range(13)]
mrope = [10000 ** (-2 * j / 78) for j in range(39)]


def distortion(a, b):
    return abs(a - b) / a


W_, H_ = 1200, 3410
f = Fig(W_, H_, "原生多模态视觉通路：一张图、一段视频怎么变成和文字同一条序列里的 token",
        f"例子：一张 4,000×3,000 照片 → {pw:,}×{ph} → {n_patch:,} 个 patch → {n_tok:,} 个 token · 一段 8 帧 448×448 视频 → 1,024 个 token")


def text_w(s, size=12.5):
    from figkit import text_width
    return text_width(s, size)


def lbl(x, y, s, size=11, anchor="middle", weight="normal", color=MUTED):
    f.text(x, y, s, size, anchor, weight, color)


def dashed(d, color, sw=1.6):
    f.out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-dasharray="6 4"/>')


WIN = ["#3F86CC", "#E0893A", "#3E9A5C", "#7C5CC4"]

# ---------------- ① 怎么做 ----------------
Y = 96
y = f.section(Y, 600, "① 怎么做：缩放对齐 → 两帧一对切 2×14×14 体素 → ViT → 2×2 合并成 LM 宽度 → 插进文字序列", "MM-01 · MM-06 · MM-07 · MM-08")
cy = y + 90
# 原图
f.rect(50, cy - 60, 120, 90, "#E8EEF6", "#8A94A6", 1.2)
f.text(110, cy - 10, "照片", 13, "middle", "bold")
lbl(110, cy + 46, "4,000 × 3,000", 10.5)
lbl(110, cy + 60, "1,200 万像素", 10.5)
f.arrow(172, cy - 15, 200, cy - 15, label="")
lbl(186, cy - 26, "缩放", 10)
# 对齐后
x0, w0, h0 = 204, 100, 75
f.rect(x0, cy - 52, w0, h0, "#FBDDE6", "#CC5B83", 1.2)
for i in range(1, 40):
    f.line(x0 + w0 * i / 40, cy - 52, x0 + w0 * i / 40, cy - 52 + h0, "#E8A6BC", 0.3)
for i in range(1, 30):
    f.line(x0, cy - 52 + h0 * i / 30, x0 + w0, cy - 52 + h0 * i / 30, "#E8A6BC", 0.3)
lbl(x0 + w0 / 2, cy + 40, f"{pw:,} × {ph}", 10.5, "middle", "bold", INK)
lbl(x0 + w0 / 2, cy + 54, "= 40 × 30 个 28 格", 10)
f.arrow(306, cy - 15, 330, cy - 15)
lbl(318, cy - 26, "复制", 10)
# 帧对
for k in range(2):
    f.rect(338 + k * 10, cy - 60 + k * 10, 60, 45, "#FBDDE6", "#CC5B83", 1.2)
lbl(373, cy + 12, "一对：t = 0", 10.5, "middle", "bold", INK)
f.rect(348, cy - 50, 9, 9, "none", RED, 1.6)
lbl(373, cy + 28, "体素 2×14×14×3", 10)
lbl(373, cy + 42, "= 1,176 个数", 10)
f.arrow(412, cy - 15, 432, cy - 15)
f.trap(434, cy - 15, 60, 50, 36, "gray", "")
f.text(464, cy - 11, "W_{p}", 12, "middle", "bold")
lbl(464, cy + 24, "1,176→1,280", 10)
lbl(464, cy + 38, "无 bias", 10)
f.arrow(496, cy - 15, 514, cy - 15)
# ViT
f.box(518, cy - 75, 96, 120, "attn", 8)
for k in range(5):
    f.rect(526, cy - 64 + k * 20, 80, 14, "#FFFFFF", ORANGE, 0.8, 3)
f.text(566, cy - 54, "ViT × 32 层", 11, "middle", "bold")
f.text(566, cy - 14, "3D RoPE", 10.5, "middle")
f.text(566, cy + 6, "段内双向", 10.5, "middle")
lbl(566, cy + 62, f"{n_patch:,} × 1,280", 10.5, "middle", "bold", INK)
f.arrow(616, cy - 15, 634, cy - 15)
# proj
f.trap(638, cy - 15, 56, 30, 60, "idx", "")
f.text(666, cy - 11, "proj", 11, "middle", "bold")
lbl(666, cy + 30, "每个 →7,168", 10)
f.arrow(696, cy - 15, 714, cy - 15)
for k in range(4):
    f.rect(718, cy - 55 + k * 20, 14, 18, "#DFF3E4", WIN[k], 1.4)
lbl(725, cy + 30, "拼 4 个", 10)
f.arrow(734, cy - 15, 750, cy - 15)
f.trap(754, cy - 15, 56, 80, 30, "idx", "")
f.text(782, cy - 11, "merge", 11, "middle", "bold")
lbl(782, cy + 30, "28,672→7,168", 10)
f.arrow(812, cy - 15, 830, cy - 15)
# LM 序列
SX = 836
seq = [("text", 4), ("bos", 1), ("vis", 12), ("eos", 1), ("text", 5)]
xx = SX
for kind, n in seq:
    for _ in range(n):
        col = {"text": ("#F6F7F9", "#8A94A6"), "bos": ("#1F2937", "#1F2937"), "eos": ("#1F2937", "#1F2937"),
               "vis": ("#DFF3E4", GREEN)}[kind]
        f.rect(xx, cy - 24, 12, 18, col[0], col[1], 0.8)
        xx += 13
lbl(SX + 4 * 13 + 6, cy - 32, "<img>", 10, "middle", "bold", INK)
lbl(SX + 17 * 13 + 6, cy - 32, "</img>", 10, "middle", "bold", INK)
lbl(SX + 11 * 13, cy + 8, f"{n_tok:,} 个视觉 token", 10.5, "middle", "bold", GREEN)
lbl(SX + 20, cy + 24, "文字", 10)
f.text(SX + 150, cy + 46, "→ LM 解码器（共享主干，标准因果注意力）", 11, "middle", "bold", INK)

# 数量条
NY = y + 214
f.text(50, NY, "数量怎么变（对数刻度，同一张照片）", 12.5, "start", "bold")
stages = [("原图像素", 12_000_000, "#8A94A6"), ("缩放后像素", ph * pw, "#CC5B83"), ("ViT patch（时间对压 2×）", n_patch, ORANGE),
          ("LM token（空间压 4×）", n_tok, GREEN)]
for k, (name, v, col) in enumerate(stages):
    yy = NY + 14 + k * 24
    wv = 50 * math.log10(v)
    f.text(250, yy + 13, name, 11.5, "end", "bold")
    f.rect(258, yy, wv, 18, col, "none", 0, 3)
    f.text(264 + wv, yy + 13, f"{v:,}", 11, "start", "bold", col)
f.text(50, NY + 124, f"{ph * pw:,} 像素 ÷ 14² = {n_patch:,} patch ÷ 4 = {n_tok:,} token：每个 token 管 28×28 = 784 像素", 11.5, "start", "bold", DARK)

# 谁动谁不动
TX = 740
f.line(TX - 20, NY - 10, TX - 20, NY + 140, "#D5DAE1", 1, dash=True)
f.text(TX, NY, "谁在训练（M4 预训练第一步起）", 12.5, "start", "bold")
rows = [("ViT 631M", "从 CoCa 迁移，lr = LLM 的 1/10", "#B7E1C2", 0.1),
        ("proj + merge", "从零初始化", GREEN, 1.0), ("LLM 主干", "和文字、视频一起训", ORANGE, 1.0)]
for k, (name, sub, col, lr) in enumerate(rows):
    yy = NY + 14 + k * 34
    f.text(TX, yy + 14, name, 12, "start", "bold")
    f.rect(TX + 100, yy + 2, 200 * lr, 16, col, "none", 0, 3)
    f.text(TX + 106 + 200 * lr, yy + 14, f"lr × {lr:g}", 11, "start", "bold", col if col != "#B7E1C2" else GREEN)
    lbl(TX + 100, yy + 30, sub, 10.5, "start")
dashed(f"M{SX + 150} {cy + 54} V {cy + 70} H 566 V {cy + 66}", GREEN)
f.arrow(566, cy + 72, 566, cy + 66, GREEN, 1.4)
f.text(1140, cy + 88, "反向：LM 的下一个 token 损失一路回传到 merge、proj、ViT", 11, "end", "bold", GREEN)

# 数值例子：序列化顺序
ty = y + 374
f.line(50, ty - 14, 1150, ty - 14, "#D5DAE1", 1, dash=True)
f.text(50, ty + 4, "数值例子：56×56 小图 = 4×4 个 patch，按 (t, h_{blk}, w_{blk}, h_{m}, w_{m}) 排，2×2 窗口的 4 个 patch 正好相邻", 12.5, "start", "bold")
gx, gy, c = 70, ty + 26, 28
order = []
for hb in range(2):
    for wb in range(2):
        for hm in range(2):
            for wm in range(2):
                order.append((2 * hb + hm) * 4 + (2 * wb + wm))
for r in range(4):
    for cc in range(4):
        win = (r // 2) * 2 + cc // 2
        f.rect(gx + cc * c, gy + r * c, c - 2, c - 2, "#FFFFFF", WIN[win], 1.8)
        f.text(gx + cc * c + 13, gy + r * c + 18, str(r * 4 + cc), 11, "middle", "bold", WIN[win])
lbl(gx + 56, gy + 128, "行优先编号", 10.5)
f.arrow(200, gy + 56, 240, gy + 56)
lbl(220, gy + 46, "重排", 10)
ox = 250
f.text(ox, gy + 6, "ViT 的输入顺序（双向注意力，坐标靠 3D RoPE，顺序随便排）：", 11, "start")
for k, pidx in enumerate(order):
    win = k // 4
    f.rect(ox + k * 30 + win * 6, gy + 18, 28, 26, "#FFFFFF", WIN[win], 1.8)
    f.text(ox + k * 30 + win * 6 + 14, gy + 36, str(pidx), 11, "middle", "bold", WIN[win])
for w_ in range(4):
    xm = ox + w_ * 126 + 60
    f.line(xm, gy + 46, xm, gy + 64, WIN[w_], 1.2)
    f.rect(xm - 14, gy + 66, 28, 26, "#DFF3E4", WIN[w_], 1.8)
    f.text(xm, gy + 84, f"e_{{{w_}}}", 11, "middle", "bold")
f.text(ox + 260, gy + 116, "reshape(4, 4×7,168) 就拿到每个窗口：16 个 patch → 4 个 token", 11.5, "middle", "bold", DARK)
f.text(820, gy + 36, "行优先时 0、1、4、5 不相邻，", 11, "start", "normal", RED)
f.text(820, gy + 54, "合并前得先 gather", 11, "start", "normal", RED)

# ---------------- ② 动态分辨率 ----------------
Y2 = Y + 620
y = f.section(Y2, 364, "② 动态分辨率：保长宽比缩到预算内、对齐 28，token 花在内容上而不是拉伸或黑边", "MM-02")
f.text(50, y + 14, "缩放公式：β = √(hw / P_{max})，长宽各取 ⌊·/β/28⌋×28；28 = 14 像素 patch × 2×2 合并", 12, "start", "bold")
# 28 cell
cx0 = 60
f.rect(cx0, y + 30, 56, 56, "#FFFFFF", GREEN, 2)
for i in range(2):
    for j in range(2):
        f.rect(cx0 + 2 + j * 26, y + 32 + i * 26, 25, 25, "#FBDDE6", "#CC5B83", 0.8)
lbl(cx0 + 28, y + 100, "28 像素 = 1 token", 10.5, "middle", "bold", GREEN)
lbl(cx0 + 28, y + 114, "4 个 14 像素 patch", 10)

SC = 0.13


def img(x, yb, wpx, hpx, fill, stroke, grid=True):
    w, h = wpx * SC, hpx * SC
    f.rect(x, yb - h, w, h, fill, stroke, 1.4)
    if grid:
        for i in range(1, int(wpx // F)):
            if i % 4 == 0:
                f.line(x + i * F * SC, yb - h, x + i * F * SC, yb, stroke, 0.3)
        for i in range(1, int(hpx // F)):
            if i % 4 == 0:
                f.line(x, yb - h + i * F * SC, x + w, yb - h + i * F * SC, stroke, 0.3)
    return w, h


BY = y + 200
cases = [("照片 4,000×3,000", (ph, pw), 3000, 4000, "预算 1,200 token（假设）"),
         ("截图 1,920×1,080", (sh, sw), 1080, 1920, "预算 896² 像素（课文）")]
xc = 200


def ellipse(cx_, cy_, rx, ry, col):
    f.out.append(f'<ellipse cx="{cx_:.1f}" cy="{cy_:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="none" stroke="{col}" stroke-width="2"/>')


for name, (hh, ww), h0, w0_, bud in cases:
    f.text(xc, y + 44, name, 12.5, "start", "bold")
    lbl(xc + text_w(name) + 10, y + 44, bud, 10.5, "start")
    w, h = img(xc, BY, ww, hh, "#FBDDE6", "#CC5B83")
    ellipse(xc + w / 2, BY - h / 2, 30, 30, DARK)
    tok = hh * ww // (F * F)
    f.text(xc + w / 2, BY + 18, f"M4：{ww:,}×{hh}", 11.5, "middle", "bold", GREEN)
    f.text(xc + w / 2, BY + 34, f"{tok:,} token · 失真 {distortion(w0_ / h0, ww / hh):.1%}", 10.5, "middle", "bold", GREEN)
    xs = xc + 190
    ws, hs = img(xs, BY, 896, 896, "#F6F7F9", "#8A94A6")
    ellipse(xs + ws / 2, BY - hs / 2, 30 / (w0_ / h0), 30, RED)
    f.text(xs + ws / 2, BY + 18, "固定 896×896", 11.5, "middle", "bold", RED)
    f.text(xs + ws / 2, BY + 34, f"1,024 token · 失真 {distortion(w0_ / h0, 1):.1%}", 10.5, "middle", "bold", RED)
    xc = xs + 200
lbl(1120, BY - 60, "圆 = 图里的一个圆形物体", 10.5, "end", "bold", DARK)
lbl(1120, BY - 44, "拉成方形后被压扁", 10.5, "end", "normal", RED)
f.text(50, BY + 70, "ViT 原版（Dosovitskiy 2021）：固定分辨率、方形 patch 网格 + 学出来的位置表 → 非方形图只能拉伸或补黑边", 11.5, "start", "bold", RED)
f.text(50, BY + 90, "M4：每个数据源一个像素上限（文档 / 图表 / 视频帧各设各的），小图不放大，同一 batch 长短不一", 11.5, "start", "bold", GREEN)

# ---------------- ③ ViT 本体与预训练 ----------------
Y3 = Y2 + 384
y = f.section(Y3, 430, "③ ViT 本体与预训练：ViT-H 尺寸 32 层 ≈ 631M，先 CoCa 预训练，再换 3D RoPE，最后只把 ViT 迁进 M4", "MM-03 · PT-03")
# 阶段条（左）
f.text(50, y + 14, "三个阶段", 12.5, "start", "bold")
stg = [("1  CoCa 预训练", "内部图文 · 对比 + 描述", "绝对位置表 · 分辨率逐步升高", "attn"),
       ("2  接进一个 VLM", "多模态继续训", "绝对位置 → 3D RoPE", "norm"),
       ("3  迁进 M4", "只带走 ViT 权重；projector 从零", "ViT lr = LLM 的 1/10 · 上下文 24K", "idx")]
for k, (t1, t2, t3, kind) in enumerate(stg):
    yy = y + 28 + k * 96
    f.box(50, yy, 250, 78, kind, 8)
    f.text(62, yy + 22, t1, 12.5, "start", "bold")
    f.text(62, yy + 44, t2, 11, "start")
    f.text(62, yy + 64, t3, 11, "start", "bold", DARK)
    if k < 2:
        f.arrow(175, yy + 80, 175, yy + 94)
# 渐进分辨率小格
for k, s_ in enumerate([10, 14, 18]):
    f.rect(240 + k * 20 - s_ / 2 + 4, y + 56 - s_ / 2 + 4, s_, s_, "#FFFFFF", ORANGE, 1)
# ViT block（中）
BX = 340
f.text(BX, y + 14, "一层（× 32）：pre-LN、带 bias、GELU、无 CLS、无绝对位置", 12.5, "start", "bold")
by = y + 40
f.text(BX + 8, by + 135, "x", 13, "middle", "bold")
f.arrow(BX + 15, by + 130, BX + 29, by + 130)
blocks = [("LN", "norm", 40), ("Attn 16 头 × 80", "attn", 112), ("⊕", None, 0), ("LN", "norm", 40), ("FFN 1,280→5,120→1,280", "ffn", 160), ("⊕", None, 0)]
xx = BX + 30
mid = by + 130
for name, kind, w in blocks:
    if kind is None:
        f.plus(xx + 10, mid)
        xx += 34
        continue
    f.box(xx, mid - 22, w, 44, kind, 6)
    f.text(xx + w / 2, mid + 5, name, 11, "middle", "bold")
    f.arrow(xx + w + 1, mid, xx + w + 10, mid)
    xx += w + 14
f.path(f"M{BX + 22} {mid} V {mid - 60} H {BX + 30 + 40 + 14 + 112 + 14 + 10} V {mid - 11}", "#9AA3B2", 1.2)
f.path(f"M{BX + 30 + 40 + 14 + 112 + 14 + 10} {mid} V {mid + 60} H {xx - 24} V {mid + 11}", "#9AA3B2", 1.2)
lbl(BX + 160, mid - 66, "残差", 10)
lbl(BX + 30 + 54 + 56, mid + 38, "QKV、O 带 bias；3D RoPE", 10)
lbl(BX + 30 + 54 + 126 + 34 + 54 + 80, mid + 38, "GELU，两层都带 bias", 10)
lbl(BX + 120, mid + 80, "✗ CLS token", 11, "middle", "bold", RED)
lbl(BX + 240, mid + 80, "✗ 绝对位置表", 11, "middle", "bold", RED)
lbl(BX + 390, mid + 80, "✓ 位置全靠 3D RoPE 坐标", 11, "middle", "bold", GREEN)
# 参数
PY = by + 230
f.text(BX, PY, f"参数：每层 {layer_p:,} × 32 + patch 投影 {patch_p:,} + 末端 LN = {vit_total / 1e6:.2f}M", 11.5, "start", "bold")
f.stacked(BX, PY + 10, 520, 24, [(L_VIT * ffn_p, BLUE, "FFN"), (L_VIT * attn_p, ORANGE, "Attn"), (patch_p + L_VIT * ln_p + 2 * D_VIT, "#8A94A6", "")])
f.text(BX + 528, PY + 27, "≈ 631M", 13, "start", "bold", DARK)
f.text(BX, PY + 54, "原版 ViT-H/14 写 632M：多了 CLS、257 个位置向量、patch bias，patch 输入只有 588 维（单帧）", 11, "start", "normal", MUTED)
# CoCa（右）
CX = 960
f.line(CX - 14, y + 4, CX - 14, y + 350, "#D5DAE1", 1, dash=True)
f.text(CX, y + 14, "CoCa（Yu 2022）的两个目标", 12.5, "start", "bold")
f.box(CX, y + 34, 60, 50, "attn", 6)
f.text(CX + 30, y + 64, "ViT", 12, "middle", "bold")
f.box(CX + 110, y + 34, 76, 50, "gray", 6)
f.text(CX + 148, y + 56, "文本", 11, "middle", "bold")
f.text(CX + 148, y + 72, "解码器", 11, "middle", "bold")
f.curve(CX + 62, y + 50, CX + 108, y + 50, bend=-14, color=ORANGE, sw=1.4)
lbl(CX + 85, y + 28, "交叉注意", 10)
f.arrow(CX + 30, y + 86, CX + 30, y + 112, ORANGE, 1.3)
f.arrow(CX + 148, y + 86, CX + 148, y + 112, "#8A94A6", 1.3)
f.rect(CX, y + 114, 186, 26, "#FDEBD3", ORANGE, 1.2, 5)
f.text(CX + 93, y + 132, "对比：图文配对拉近", 11, "middle", "bold")
f.rect(CX, y + 148, 186, 26, "#ECE6FA", PURPLE, 1.2, 5)
f.text(CX + 93, y + 166, "描述：逐字写 caption", 11, "middle", "bold")
f.text(CX, y + 198, "L = 1 · L_{con} + 2 · L_{cap}", 12, "start", "bold")
lbl(CX, y + 216, "对比管全局语义，描述管细节", 10.5, "start")
f.text(CX, y + 250, "迁进 M4 时的学习率", 12, "start", "bold")
for k, (name, v, col) in enumerate([("LLM", 1.0, ORANGE), ("ViT", 0.1, GREEN)]):
    yy = y + 262 + k * 24
    f.text(CX + 36, yy + 13, name, 11, "end", "bold")
    f.rect(CX + 42, yy, 120 * v, 16, col, "none", 0, 3)
    f.text(CX + 48 + 120 * v, yy + 13, f"× {v:g}", 11, "start", "bold", col)
lbl(CX, y + 330, "projector 随机初始化时梯度大，", 10.5, "start", "normal", INK)
lbl(CX, y + 346, "1/10 防止把预训练特征冲坏", 10.5, "start", "normal", INK)

# ---------------- ④ 时间压缩与 3D RoPE ----------------
Y4 = Y3 + 450
y = f.section(Y4, 480, "④ 两帧合一 + 3D RoPE：时间维压 2×；80 维 head 切 26 / 26 / 26 + 2，三个轴用同一套频率", "MM-06 · MM-05")
f.text(50, y + 14, "7 帧视频（448×252）怎么成对", 12.5, "start", "bold")
fx = 60
for k in range(8):
    pad = k == 7
    xk = fx + k * 44
    f.rect(xk, y + 30, 38, 24, "#FFFFFF" if pad else "#FBDDE6", RED if pad else "#CC5B83", 1.2, 3, dash=pad)
    f.text(xk + 19, y + 47, "f6" if pad else f"f{k}", 10.5, "middle", "bold", RED if pad else INK)
for p_ in range(4):
    xk = fx + p_ * 88
    f.path(f"M{xk + 4} {y + 58} V {y + 66} H {xk + 78} V {y + 58}", "#4B5563", 1)
    f.rect(xk + 18, y + 72, 46, 26, "#FDEBD3", ORANGE, 1.4, 3)
    f.text(xk + 41, y + 90, f"t = {p_}", 10.5, "middle", "bold")
lbl(fx + 8 * 44 + 4, y + 47, "← 奇数帧：复制最后一帧", 10.5, "start", "bold", RED)
lbl(fx + 8 * 44 + 4, y + 90, "4 个压缩帧", 10.5, "start", "bold", ORANGE)
f.text(50, y + 128, "静态图：自己复制成一对 → 1 个压缩帧，t = 0（和视频走同一条路）", 11, "start", "normal", INK)
# 体素
vx, vy = 60, y + 150
for k in range(2):
    f.rect(vx + k * 8, vy + k * 8, 46, 46, "#FBDDE6", "#CC5B83", 1.2)
lbl(vx + 30, vy + 74, "2×14×14×3", 10.5, "middle", "bold", INK)
f.arrow(122, vy + 30, 146, vy + 30)
f.vec(150, vy + 22, n=14, kind="emb", cell=8)
lbl(206, vy + 14, "展平 1,176 维", 10.5, "middle", "bold", INK)
f.arrow(266, vy + 26, 290, vy + 26)
f.grid(294, vy + 4, 44, 44, "gray", 3, 3)
f.text(316, vy + 31, "W", 12, "middle", "bold")
lbl(316, vy + 64, "1,176×1,280", 10)
f.arrow(342, vy + 26, 366, vy + 26)
f.vec(370, vy + 22, n=8, kind="attn", cell=8)
lbl(402, vy + 14, "1 个 patch", 10.5, "middle", "bold", INK)
f.text(60, vy + 100, "无 bias 线性层 ≡ Conv3d(kernel = stride = 2×14×14)：块不重叠，每块乘同一个矩阵", 11, "start", "bold", DARK)
# token 账
f.text(60, vy + 130, "7 帧 448×252 的 token 账", 12, "start", "bold")
for k, (name, v, col) in enumerate([("逐帧逐 patch", 4032, "#8A94A6"), ("帧对后 ViT patch", 2304, ORANGE), ("2×2 合并后 LM token", 576, GREEN)]):
    yy = vy + 140 + k * 24
    f.text(210, yy + 13, name, 11, "end", "bold")
    f.rect(218, yy, 220 * v / 4032, 18, col, "none", 0, 3)
    f.text(224 + 220 * v / 4032, yy + 13, f"{v:,}", 11, "start", "bold", col)
lbl(60, vy + 228, "压 7×（不是 8×：补的那一帧白算）", 10.5, "start", "bold", DARK)

# 3D RoPE（右）
RX = 560
f.line(RX - 16, y + 4, RX - 16, y + 412, "#D5DAE1", 1, dash=True)
f.text(RX, y + 14, "一个 80 维 head 怎么分", 12.5, "start", "bold")
segs = [("t：26 维", 26, ORANGE), ("h：26 维", 26, BLUE), ("w：26 维", 26, GREEN), ("", 2, "#C3C9D3")]
xx = RX
for name, n, col in segs:
    f.rect(xx, y + 28, n * 6.6, 26, col, "#fff", 1)
    if name:
        f.text(xx + n * 3.3, y + 46, name, 11, "middle", "bold", "#fff", halo=False)
    xx += n * 6.6
lbl(xx + 6, y + 46, "← 2 维不转", 10.5, "start", "bold", INK)
lbl(RX, y + 74, "patch 坐标 (t, h, w)：h、w = 14 像素网格行列号，t = 段内压缩帧序号（每段从 0 数）", 10.5, "start", "normal", INK)
f.text(RX, y + 104, "每个轴拿到的角频率（rad/格，对数刻度）：M4 三轴同一套 θ_{j} = 10000^{−2j/26}", 11.5, "start", "bold")


def fx_(v):
    return RX + 70 + (math.log10(v) + 4) / 4 * 420


for t in (1, 0.1, 0.01, 0.001, 0.0001):
    xt = fx_(t)
    f.line(xt, y + 116, xt, y + 290, "#E3E6EB", 1)
    lbl(xt, y + 304, f"{t:g}", 10)
rowsF = [("M4  t", theta, ORANGE), ("M4  h", theta, BLUE), ("M4  w", theta, GREEN),
         ("M-RoPE t", mrope[:13], ORANGE), ("M-RoPE h", mrope[13:26], BLUE), ("M-RoPE w", mrope[26:], GREEN)]
for k, (name, th, col) in enumerate(rowsF):
    yy = y + 124 + k * 27 + (10 if k >= 3 else 0)
    f.text(RX + 62, yy + 9, name, 11, "end", "bold", col)
    f.line(fx_(1e-4), yy + 5, fx_(1), yy + 5, "#E3E6EB", 1)
    for v in th:
        f.dot(fx_(v), yy + 5, 3.4, col, col, 1)
    f.text(fx_(1) + 10, yy + 9, f"最高 {max(th):.3g}", 10.5, "start", "bold", RED if max(th) < 0.5 else col)
f.line(RX, y + 202, RX + 620, y + 202, "#D5DAE1", 1, dash=True)
lbl(RX, y + 326, "M-RoPE（Qwen2-VL）把一条 78 维频率表切三段：w 轴最高只有 10000^{−52/78} = 0.0022 rad/格", 10.5, "start", "bold", RED)
lbl(RX, y + 342, "→ 64 格内最多转 0.14 rad，几乎分不清左右相邻 patch", 10.5, "start", "normal", RED)
lbl(RX, y + 366, "M4：每轴都从 θ_{0} = 1 rad/格 起，相邻 patch 就转 1 rad；最低 θ_{12} = 2.0×10^{−4}，波长约 31,000 格", 10.5, "start", "bold", GREEN)
lbl(RX, y + 382, "位置只看 (Δt, Δh, Δw)：任意分辨率、长宽比都不用插值位置表", 10.5, "start", "bold", GREEN)

# ---------------- ⑤ 段内注意力 ----------------
Y5 = Y4 + 500
y = f.section(Y5, 430, "⑤ 段内双向注意力 + varlen 打包：一图一段，视频 4 个压缩帧一段，段与段互不看", "MM-04")
segs5 = [("图 A", 5, "#CC5B83"), ("缩略图 B", 3, BLUE), ("视频段 1", 6, ORANGE), ("视频段 2", 6, "#B45309"), ("图标 C", 2, PURPLE)]
NN = sum(s[1] for s in segs5)
mx, my, cs = 70, y + 32, 11
f.text(50, y + 14, "一个 batch 打成一条：每格 = 一组 patch（示意），深色 = 允许注意", 12, "start", "bold")
starts = []
acc = 0
for name, n, col in segs5:
    starts.append(acc)
    acc += n
for i in range(NN):
    si = max(k for k, s0 in enumerate(starts) if s0 <= i)
    for j in range(NN):
        sj = max(k for k, s0 in enumerate(starts) if s0 <= j)
        col = segs5[si][2] if si == sj else "#FFFFFF"
        f.rect(mx + j * cs, my + i * cs, cs - 1, cs - 1, col, "#E3E6EB", 0.4, op=0.75 if si == sj else 1)
for k, (name, n, col) in enumerate(segs5):
    f.text(mx + NN * cs + 8, my + (starts[k] + n / 2) * cs + 4, name, 11, "start", "bold", col)
lbl(mx + NN * cs / 2, my + NN * cs + 16, "块对角：段内（跨空间、跨时间）双向，段间为 0", 10.5, "middle", "bold", INK)
lbl(mx + NN * cs / 2, my + NN * cs + 32, "16 帧视频 → 8 个压缩帧 → 按 F_{max} = 4 切两段，各自 t 从 0 数", 10.5, "middle", "normal", ORANGE)
# 代价
CX5 = 560
f.line(CX5 - 16, y + 4, CX5 - 16, y + 360, "#D5DAE1", 1, dash=True)
f.text(CX5, y + 14, "三段 patch 长 4,096 / 1,024 / 256：要算多少个 (q, k) 对", 12, "start", "bold")
segL = [4096, 1024, 256]
pad_ = 3 * 4096 ** 2
dense = sum(segL) ** 2
var = sum(v * v for v in segL)
for k, (name, v, col, note) in enumerate([("补零到最长", pad_, RED, "S · L_{max}^{2}"), ("拼一条全 mask", dense, ORANGE, "N^{2}，其中 11M 白算还串段"),
                                          ("varlen（M4 / NaViT）", var, GREEN, "Σ L_{s}^{2}")]):
    yy = y + 32 + k * 40
    f.text(CX5 + 150, yy + 15, name, 11.5, "end", "bold")
    f.rect(CX5 + 158, yy, 300 * v / pad_, 20, col, "none", 0, 3)
    f.text(CX5 + 164 + 300 * v / pad_, yy + 15, f"{v / 1e6:.1f}M", 11.5, "start", "bold", col)
    lbl(CX5 + 158, yy + 34, note, 10, "start")
f.text(CX5, y + 166, f"varlen 比补零省 {pad_ / var:.1f}×；段越不均匀越省", 11.5, "start", "bold", GREEN)
f.text(CX5, y + 200, "NaViT（Dehghani 2023）的打包 vs M4 的段", 12, "start", "bold")
cmpR = [("NaViT", "一图一段；只有图像", [("图", 5, "#CC5B83"), ("图", 3, BLUE), ("图", 2, PURPLE)]),
        ("M4", "图像一段；视频每 4 个压缩帧一段", [("图", 5, "#CC5B83"), ("视频 t0–3", 6, ORANGE), ("t0–3", 6, "#B45309")]),
        ("错：视频不切", "8 个压缩帧一段，t 到 7", [("图", 5, "#CC5B83"), ("视频 t0–7", 12, RED)])]
for k, (name, sub, parts) in enumerate(cmpR):
    yy = y + 214 + k * 42
    f.text(CX5, yy + 16, name, 12, "start", "bold", RED if k == 2 else (GREEN if k == 1 else INK))
    lbl(CX5, yy + 32, sub, 10, "start")
    xx = CX5 + 210
    for lab_, n, col in parts:
        f.rect(xx, yy + 2, n * 18 - 3, 22, col, "none", 0, 3)
        f.text(xx + n * 9, yy + 17, lab_, 10, "middle", "bold", "#fff", halo=False)
        xx += n * 18
f.text(CX5, y + 350, "段长与注意力代价按平方涨：F_{max} 管住一段视频的上限 F_{max}·(H/14)(W/14) 个 patch", 10.5, "start", "bold", DARK)

# ---------------- ⑥ 空间合并 ----------------
Y6 = Y5 + 450
y = f.section(Y6, 310, "⑥ 空间合并：4 个相邻输出先各自投到 7,168 维，再拼起来过第二个 MLP → 图 4×、视频 8×", "MM-07")
rowsM = [("M4（式 8）", True), ("Qwen2-VL patch merger", False)]
for k, (name, m4) in enumerate(rowsM):
    yy = y + 20 + k * 120
    if m4:
        f.rect(40, yy - 10, 760, 108, "#FFF7ED", ORANGE, 1.4, 8)
    f.text(56, yy + 14, name, 13, "start", "bold", GREEN if m4 else INK)
    for q in range(4):
        f.rect(60 + q * 22, yy + 30, 18, 46, "#FDEBD3", WIN[q], 1.6)
    lbl(102, yy + 92, "4 × 1,280（ViT 输出）", 10)
    if m4:
        f.arrow(150, yy + 53, 172, yy + 53)
        for q in range(4):
            f.trap(176, yy + 34 + q * 13, 50, 8, 12, "idx", "")
        lbl(201, yy + 92, "MLP_{proj} × 4", 10, "middle", "bold", GREEN)
        f.arrow(232, yy + 53, 252, yy + 53)
        for q in range(4):
            f.rect(256 + q * 34, yy + 40, 32, 26, "#DFF3E4", WIN[q], 1.4)
        lbl(324, yy + 92, "拼 4 × 7,168 = 28,672", 10)
        f.arrow(396, yy + 53, 416, yy + 53)
        f.trap(420, yy + 53, 70, 40, 22, "idx", "")
        lbl(455, yy + 92, "MLP_{merge}", 10, "middle", "bold", GREEN)
        f.arrow(492, yy + 53, 512, yy + 53)
        f.rect(516, yy + 42, 40, 22, "#DFF3E4", GREEN, 1.6)
        lbl(536, yy + 82, "7,168", 10)
        f.text(580, yy + 46, "每个 patch 先单独对齐到 LM 空间，", 11, "start", "bold", GREEN)
        f.text(580, yy + 64, "merge 看到的是 4 个“LM 语义”的向量", 11, "start", "bold", GREEN)
    else:
        f.arrow(150, yy + 53, 172, yy + 53)
        for q in range(4):
            f.rect(176 + q * 16, yy + 42, 14, 22, "#FDEBD3", WIN[q], 1.2)
        lbl(206, yy + 92, "LN 后拼 5,120", 10)
        f.arrow(242, yy + 53, 262, yy + 53)
        f.trap(266, yy + 53, 70, 26, 22, "gray", "")
        lbl(301, yy + 92, "一个 MLP", 10)
        f.arrow(338, yy + 53, 358, yy + 53)
        f.rect(362, yy + 42, 40, 22, "#F6F7F9", "#8A94A6", 1.6)
        lbl(382, yy + 82, "7,168", 10)
        f.text(430, yy + 56, "先拼后投：省 proj 的 4 倍算力，但 MLP 直接面对原始 ViT 特征", 11, "start", "normal", INK)
# 压缩倍数
QX = 840
f.text(QX, y + 14, "进 LM 的 token 数（灰 = 每 14×14 一个，绿 = 进 LM）", 11.5, "start", "bold")
for k, (name, a_, b_, ratio, note) in enumerate([("本例照片", n_patch, n_tok, "4×", "空间 2×2 合并"),
                                                 ("8 帧 448² 视频", 8192, 1024, "8×", "时间 2× × 空间 4×；加 8 个边界 token 共 1,032")]):
    yy = y + 34 + k * 100
    f.text(QX, yy + 12, name, 12, "start", "bold")
    f.rect(QX, yy + 22, 250, 18, "#C3C9D3", "none", 0, 3)
    f.text(QX + 256, yy + 36, f"{a_:,}", 10.5, "start", "bold", MUTED)
    f.rect(QX, yy + 44, 250 * b_ / a_, 18, GREEN, "none", 0, 3)
    f.text(QX + 250 * b_ / a_ + 8, yy + 58, f"{b_:,}（{ratio}）", 11, "start", "bold", GREEN)
    lbl(QX, yy + 80, note, 10, "start")

# ---------------- ⑦ 进入解码器 ----------------
Y7 = Y6 + 330
y = f.section(Y7, 400, "⑦ 进解码器：边界 token 包住每张图 / 每个压缩帧，整条序列 1D 位置 + 因果注意力，从第一步就联合训练", "MM-01 · MM-08")
seq7 = [("T", "看"), ("T", "这"), ("T", "图"), ("B", "<img>"), ("V", ""), ("V", ""), ("V", ""), ("V", ""), ("E", "</img>"),
        ("T", "再"), ("T", "看"), ("T", "视"), ("B", "<img>"), ("V", ""), ("V", ""), ("E", "</img>"), ("B", "<img>"), ("V", ""), ("V", ""), ("E", "</img>"), ("T", "答")]
SX7, cw7 = 60, 40
for k, (kind, s) in enumerate(seq7):
    fill, st = {"T": ("#F6F7F9", "#8A94A6"), "B": ("#1F2937", "#1F2937"), "E": ("#1F2937", "#1F2937"), "V": ("#DFF3E4", GREEN)}[kind]
    if kind == "V" and k >= 13:
        fill, st = ("#FDEBD3", ORANGE)
    f.rect(SX7 + k * cw7, y + 20, cw7 - 4, 30, fill, st, 1)
    if s:
        f.text(SX7 + k * cw7 + 18, y + 40, s, 9.5 if kind != "T" else 12, "middle", "bold", "#fff" if kind in "BE" else INK, halo=kind == "T")
    f.text(SX7 + k * cw7 + 18, y + 66, str(k), 10.5, "middle", "normal", MUTED)
lbl(SX7 - 8, y + 66, "pos", 10, "end", "bold", INK)
lbl(SX7 + 6 * cw7, y + 14, f"图：{n_tok:,} 个（画 4 个）", 10.5, "middle", "bold", GREEN)
lbl(SX7 + 16 * cw7, y + 14, "视频：每个压缩帧 256 个，各自包边界（画 2 帧）", 10.5, "middle", "bold", ORANGE)
lbl(SX7, y + 86, "M4：视觉 token 和文字一样占连续 1D 位置，用标准 RoPE；预训练不插“第 3 秒”这类文字时间戳", 11, "start", "bold", GREEN)
# 因果三角
TX7, TY7, tc = 60, y + 110, 8
f.text(TX7, TY7 + 4, "解码器的注意力（21 × 21）", 11.5, "start", "bold")
for i in range(21):
    for j in range(21):
        if j <= i:
            kind = seq7[j][0]
            col = (ORANGE if j >= 13 else GREEN) if kind == "V" else ("#1F2937" if kind in "BE" else "#8A94A6")
            f.rect(TX7 + j * tc, TY7 + 14 + i * tc, tc - 1, tc - 1, col, "none", op=0.7)
lbl(TX7 + 84, TY7 + 14 + 21 * tc + 16, "整条因果：视觉 token 之间也只看前面", 10.5)
# Qwen2-VL M-RoPE 对比
QX7 = 300
f.text(QX7, TY7 + 4, "和前人比：LM 里 pos 4–9（图的 4 个 token、</img>、“再”）的位置 id", 11.5, "start", "bold")
f.text(QX7, TY7 + 30, "Qwen2-VL M-RoPE", 11, "start", "bold")
for k, s in enumerate(["(4,4,4)", "(4,4,5)", "(4,5,4)", "(4,5,5)", "(6,6,6)", "(7,7,7)"]):
    f.rect(QX7 + 110 + k * 56, TY7 + 16, 52, 20, "#ECE6FA", PURPLE, 0.8, 3)
    f.text(QX7 + 136 + k * 56, TY7 + 30, s, 9.5, "middle", "bold")
f.text(QX7, TY7 + 60, "M4（1D）", 11, "start", "bold", GREEN)
for k, s in enumerate(["4", "5", "6", "7", "8", "9"]):
    f.rect(QX7 + 110 + k * 56, TY7 + 46, 52, 20, "#DFF3E4", GREEN, 0.8, 3)
    f.text(QX7 + 136 + k * 56, TY7 + 60, s, 10, "middle", "bold")
lbl(QX7, TY7 + 84, "M4 的 (t, h, w) 只在 ViT 内用（3D RoPE）；进 LM 后统一 1D，和长上下文扩展共用一套频率", 10.5, "start", "normal", INK)
# LLaVA vs 原生
f.text(QX7, TY7 + 120, "和前人比：什么时候开始见图", 11.5, "start", "bold")
tl = [("LLaVA 式（2023）晚融合", [("LLM 纯文本预训练", 300, "#C3C9D3"), ("冻 LLM 训投影", 120, "#FDEBD3"), ("图文微调", 120, "#FDEBD3")], RED,
       "LLM 表示已定型；接视觉后文本能力易退化"),
      ("M4 原生", [("文本 + 图像 + 视频 交错，从第 1 步起联合训练", 540, "#DFF3E4")], GREEN, "视觉从一开始参与塑造主干的表示")]
for k, (name, parts, col, note) in enumerate(tl):
    yy = TY7 + 134 + k * 48
    f.text(QX7, yy + 15, name, 11, "start", "bold", col)
    xx = QX7 + 170
    for lab_, w, fc in parts:
        f.rect(xx, yy, w - 3, 22, fc, "#8A94A6", 0.8, 3)
        f.text(xx + w / 2, yy + 15, lab_, 10.5, "middle", "bold")
        xx += w
    lbl(QX7 + 170, yy + 38, note, 10, "start", "normal", col)

# ---------------- 账本 ----------------
LY = Y7 + 420
f.box(30, LY, W_ - 60, 124, "gray", 10)
f.out[-1] = f.out[-1].replace('fill="#F6F7F9"', 'fill="#FFFFFF"')
f.text(48, LY + 28, "账本", 14, "start", "bold")
f.text(48, LY + 54, f"ViT：32 层 · 宽 1,280 · FFN 5,120 · 16 头 × 80 · {vit_total / 1e6:.2f}M · patch 2×14×14 → 1,176 维无 bias 投影 · 对齐 28", 12)
f.text(48, LY + 78, "3D RoPE 26/26/26 + 2，θ_{j} = 10000^{−2j/26} · F_{max} = 4 · 图 4×、视频 8× · ViT lr = LLM 的 1/10 · 预训练上下文 24K", 12)
f.text(48, LY + 102, "照片的 1,200 token 预算为假设值；截图例与 7 帧视频例、varlen 三段例的数字来自第 05 课课文；M-RoPE 频率按同为 78 维切分计算", 11.5, color=MUTED)

f.save(Path(__file__).with_name("m4-a5.svg"))

"""MM3 生成：图像、视频、3D 与世界模型。
数字照抄 map.json（MM.8 / MM.10）；ā_t、latent 尺寸、视频 token 数、NeRF 光线权重用 numpy 现算；
8×8 去噪格子、2D 流路径、CFG 的 ε 取值为示意，图上标出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import MUTED, INK, finish, lineage_panel, start, system_panel
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED

GRAYL = "#C3C9D3"
f, y = start("MM3", "贯穿例子：生成一张 512² 的「戴红围巾的柴犬」，再把它做成 5 秒 720p 视频、一个 3D 资产、一个能按键操作的世界")
y = system_panel(f, y, "MM3")
rng = np.random.default_rng(0)
beta = np.linspace(1e-4, 0.02, 1000)
abar = np.cumprod(1 - beta)
yy_, xx_ = np.mgrid[0:8, 0:8]
X0 = np.where((yy_ - 3.5) ** 2 + (xx_ - 3.5) ** 2 < 7, 1.4, -1.0) + np.where((yy_ == 5) & (xx_ > 1) & (xx_ < 6), 0.8, 0)
EPS = rng.standard_normal((8, 8))


def heat(x, y_, arr, cw=9, color=(224, 137, 58)):
    v = np.clip((arr + 2.5) / 5, 0.02, 1).ravel().tolist()
    f.cells(x, y_, v, cw=cw, ch=cw, color=color, vmax=1, cols=8, gap=0)


def dog(x, y_, s):
    """示意柴犬：橙色头 + 两只耳朵 + 红围巾。"""
    f.dot(x + s / 2, y_ + s * 0.5, s * 0.3, "#F2B36B", "#E0893A", 1)
    f.path(f"M{x + s * 0.25} {y_ + s * 0.35} L{x + s * 0.3} {y_ + s * 0.12} L{x + s * 0.42} {y_ + s * 0.25} Z", "#E0893A", 1, "#F2B36B")
    f.path(f"M{x + s * 0.75} {y_ + s * 0.35} L{x + s * 0.7} {y_ + s * 0.12} L{x + s * 0.58} {y_ + s * 0.25} Z", "#E0893A", 1, "#F2B36B")
    f.rect(x + s * 0.27, y_ + s * 0.74, s * 0.46, s * 0.1, "#E5484D", "none", 0, 2)


# ================= ② 扩散怎么做 =================
y0 = y
H2 = 520
y = f.section(y0, H2, "② 怎么做：VAE 把 512² 压成 64×64×4（少 48 倍），在 latent 上加噪、训练网络猜噪声，采样时一步步减掉",
              "MM.8.3 · MM.8.2 · MM.8.4 · MM.8.1")
f.text(60, y + 8, "512×512×3", 11.5, "start", "bold")
f.rect(60, y + 20, 90, 90, "#F6F7F9", "#8A94A6", 1, 2)
dog(60, y + 20, 90)
f.trap(160, y + 65, 60, 90, 44, "ffn", "E")
f.text(190, y + 124, "VAE 8×", 10, "middle", color=MUTED)
f.text(232, y + 8, "z_{0}：64×64×4", 11.5, "start", "bold", BLUE)
heat(232, y + 30, X0, cw=7, color=(63, 134, 204))
f.text(262, y + 104, "16,384 个数", 10, "middle", "bold", BLUE)
f.text(105, y + 124, "786,432 个数", 10, "middle", color=MUTED)
f.text(60, y + 150, "SD3 / FLUX：通道 4 → 16（细节、文字更好）；DC-AE 压到 32×", 10, color=MUTED)
# 前向加噪
FX = 340
f.text(FX, y + 8, "前向加噪：z_{t} = √ā_{t}·z_{0} + √(1−ā_{t})·ε（1000 步，β 线性 1e-4 → 0.02）", 11.5, "start", "bold")
ts = [0, 250, 500, 750, 999]
for k, t in enumerate(ts):
    xk = FX + k * 120
    zt = math.sqrt(abar[t]) * X0 + math.sqrt(1 - abar[t]) * EPS
    heat(xk, y + 30, zt, cw=8)
    f.text(xk + 32, y + 104, f"t = {t}", 10.5, "middle", "bold")
    f.text(xk + 32, y + 120, f"√ā = {math.sqrt(abar[t]):.2f}", 10, "middle", color=MUTED)
    if k < 4:
        f.arrow(xk + 68, y + 62, xk + 114, y + 62, "#9AA3B2", 1.2, "+噪")
# 训练
ty = y + 150
f.line(48, ty + 14, 1152, ty + 14, "#D5DAE1", 1, dash=True)
f.text(60, ty + 38, "训练一步（单个数的玩具）", 12, "start", "bold")
a5 = math.sqrt(abar[500]); s5 = math.sqrt(1 - abar[500])
z0v, ev = 0.8, -1.2
ztv = a5 * z0v + s5 * ev
f.chain(60, ty + 50, [f"z_{{0}} = {z0v}", f"抽 ε = {ev}、t = 500", f"z_{{t}} = {a5:.2f}×{z0v} + {s5:.2f}×({ev}) = {ztv:.2f}"], BLUE, size=10.5, gap=18)
f.chain(60, ty + 84, ["网络猜 ε_{θ} = −1.05", "loss = (ε − ε_{θ})² = 0.0225", "反传"], ORANGE, size=10.5, gap=18)
f.text(60, ty + 128, "参数化：猜 ε / 猜 z_{0} / 猜 v；v 在高噪声端更稳。网络输入 z_{t} 和 t，条件文本走交叉注意力", 10.5, color=MUTED)
# 采样步数
SX = 640
f.text(SX, ty + 38, "采样：从纯噪声往回走多少步", 12, "start", "bold")
for k, (nm, n, c) in enumerate([("DDPM", 1000, RED), ("DDIM（η = 0，可反演）", 50, ORANGE), ("DPM-Solver / EDM", 15, GREEN)]):
    yy = ty + 52 + k * 24
    f.text(SX + 150, yy + 13, nm, 10.5, "end", "bold")
    f.rect(SX + 158, yy + 2, 30 * math.log10(n) * 3, 16, c, "none", 0, 2, op=0.85)
    f.text(SX + 164 + 30 * math.log10(n) * 3, yy + 14, f"{n} 步" if n != 15 else "10–20 步", 10.5, "start", "bold", c)
f.text(SX, ty + 136, "条长 = log 步数；DDIM 50 步接近 DDPM 1000 步质量", 10, color=MUTED)
# DiT
dy = ty + 152
f.line(48, dy, 1152, dy, "#D5DAE1", 1, dash=True)
f.text(60, dy + 24, "去噪网络：U-Net → DiT → MMDiT", 12, "start", "bold")
heat(60, dy + 40, X0, cw=7)
for i in range(1, 4):
    f.line(60 + i * 14, dy + 40, 60 + i * 14, dy + 96, "#FFFFFF", 1.2)
    f.line(60, dy + 40 + i * 14, 116, dy + 40 + i * 14, "#FFFFFF", 1.2)
f.text(88, dy + 112, "patch 2 → 32×32", 10, "middle", color=MUTED)
f.text(88, dy + 126, "= 1,024 token", 10, "middle", "bold", ORANGE)
f.arrow(124, dy + 68, 160, dy + 68, INK, 1.3)
for k in range(10):
    f.rect(166 + k * 18, dy + 58, 16, 20, *KIND["attn"], 1, 2)
for k in range(5):
    f.rect(166 + k * 18, dy + 84, 16, 20, *KIND["ffn"], 1, 2)
f.text(166, dy + 120, "图像 token（橙）+ 文本 token（蓝）", 10, "start", color=MUTED)
f.text(380, dy + 52, "MMDiT（SD3）：两路各用自己的权重，", 10.5, "start", "bold", PURPLE)
f.text(380, dy + 70, "拼起来做一次联合自注意力；FLUX 混双流 + 单流", 10.5, "start", "bold", PURPLE)
f.text(380, dy + 96, "adaLN-Zero：h ← h + α(c)·f(γ(c)·LN(h) + β(c))", 10.5, "start", "bold")
f.text(380, dy + 114, "α 初始化 0 → 每块起步是恒等，t 和条件从 scale / shift 注入", 10.5, color=MUTED)
f.text(840, dy + 52, "DiT-XL/2：ImageNet 256² FID 2.27", 11, "start", "bold", GREEN)
f.text(840, dy + 70, "Gflops 越大 FID 越低（可扩展）", 10.5, color=GREEN)
f.text(840, dy + 96, "老零件仍在用：VAE 压缩器、GAN 判别器损失", 10.5, "start", "bold", DARK)
f.text(840, dy + 114, "VAE：z = μ + σ·ε 让采样可导", 10.5, color=MUTED)
y = y0 + H2 + 20

# ================= ③ Flow matching vs 扩散 + CFG =================
y0 = y
H3 = 330
y = f.section(y0, H3, "③ 对比：扩散走弯路，Rectified Flow 走直线、少步误差小；CFG 把条件差放大 w 倍",
              "MM.8.5 · MM.8.6 · MM.8.2")
PX, PY, PS = 70, y + 20, 220
f.rect(PX, PY, PS, PS * 0.8, "#FFFFFF", "#D5DAE1", 1, 4)
x0p = (PX + 40, PY + 140)
ep = (PX + 190, PY + 30)
f.dot(*x0p, 6, GREEN, GREEN)
f.text(x0p[0] - 10, x0p[1] + 4, "x_{0}", 11, "end", "bold", GREEN)
f.dot(*ep, 6, "#8A94A6", "#8A94A6")
f.text(ep[0] + 10, ep[1] + 4, "ε", 12, "start", "bold", MUTED)
f.path(f"M{ep[0]} {ep[1]} C {ep[0] + 5} {ep[1] + 130}, {x0p[0] + 70} {x0p[1] + 35}, {x0p[0]} {x0p[1]}", RED, 1.8)
f.line(ep[0], ep[1], x0p[0], x0p[1], GREEN, 1.8)
# 两步 Euler on curve: 示意偏离
f.arrow(ep[0], ep[1], ep[0] + 3, ep[1] + 70, ORANGE, 1.4)
f.arrow(ep[0] + 3, ep[1] + 70, ep[0] - 40, ep[1] + 135, ORANGE, 1.4)
f.dot(ep[0] - 40, ep[1] + 135, 4, "#fff", ORANGE)
f.text(PX + PS / 2, PY + PS * 0.8 + 18, "红 = 扩散 / 概率流 ODE 轨迹（弯）", 10.5, "middle", "bold", RED)
f.text(PX + PS / 2, PY + PS * 0.8 + 36, "绿 = Rectified Flow 直线，2 步 Euler 也落在 x_{0}", 10.5, "middle", "bold", GREEN)
f.text(ep[0] - 48, ep[1] + 140, "弯路走 2 步：停在这", 10, "end", "bold", ORANGE)
RX = 330
f.text(RX, y + 20, "训练目标", 12, "start", "bold")
f.text(RX, y + 42, "x_{t} = (1 − t)·x_{0} + t·ε", 11.5, "start", "bold", GREEN)
f.text(RX, y + 62, "loss = ‖v_{θ}(x_{t}, t) − (ε − x_{0})‖²", 11.5, "start", "bold", GREEN)
f.text(RX, y + 84, "SD3：t 用 logit-normal 采样，偏重中间", 10.5, color=MUTED)
f.chain(RX, y + 100, ["Reflow 再拉直", "InstaFlow 一步"], GREEN, size=10.5, gap=16)
f.text(RX, y + 146, "同一个目标被 π0 拿去当机器人动作头", 10.5, "start", "bold", PURPLE)
f.text(RX, y + 164, "（见 MM4：50 步动作块）", 10, color=MUTED)
# CFG
CX = 640
f.line(CX - 20, y + 6, CX - 20, y + H3 - 70, "#D5DAE1", 1, dash=True)
f.text(CX, y + 20, "CFG：同一网络跑两次，一次带 prompt、一次空 prompt", 12, "start", "bold")
eu, ec, w = 0.2, 0.5, 7.5
eg = eu + w * (ec - eu)
f.numberline(CX + 10, y + 90, 480, -0.5, 3.0, 0.5, [], "", INK)
for v, lab, c in [(eu, "ε(x_{t}, ∅) = 0.2", "#8A94A6"), (ec, "ε(x_{t}, c) = 0.5", BLUE), (eg, f"w = 7.5 → {eg:.2f}", RED)]:
    xv = CX + 10 + 480 * (v + 0.5) / 3.5
    f.dot(xv, y + 90, 5, c, c)
    f.text(xv, y + 74 - (14 if v == ec else 0), lab, 10.5, "middle", "bold", c)
f.text(CX, y + 140, "ε_{cfg} = ε_{∅} + w·(ε_{c} − ε_{∅})：差 0.3 放大成 2.25（示意数）", 11, "start", "bold", RED)
f.text(CX, y + 160, "训练：约 10% 样本丢掉条件，同一网络学会两种预测", 10.5, color=MUTED)
f.text(CX, y + 178, "SD 常用 w = 5–7.5；太大颜色过饱和（APG、限定区间引导改善）", 10.5, color=MUTED)
for k, (nm, n, c) in enumerate([("CFG：每步 2 次前向", 2, RED), ("guidance 蒸馏（FLUX-dev）", 1, GREEN)]):
    yy = y + 196 + k * 22
    f.text(CX + 170, yy + 13, nm, 10.5, "end", "bold", c)
    for i in range(n):
        f.rect(CX + 178 + i * 34, yy + 2, 30, 16, c, "none", 0, 2, op=0.8)
f.text(CX + 260, y + 222, "推理成本减半", 10.5, "start", "bold", GREEN)
f.text(CX, y + 256, "前身：classifier guidance 要另训带噪分类器，只适合类别条件", 10, color=MUTED)
y = y0 + H3 + 20

# ================= ④ 步数账：蒸馏 + 自回归 =================
y0 = y
H4 = 370
y = f.section(y0, H4, "④ 一张图跑几次网络：DDPM 1,000 → DDIM 50 → LCM 4 → Turbo 1；自回归 256、MaskGIT 8",
              "MM.8.7 · MM.8.9 · MM.8.2")
items = [("DDPM", 1000, RED), ("DDIM", 50, ORANGE), ("DPM-Solver", 15, ORANGE), ("渐进蒸馏", 6, BLUE), ("LCM", 4, GREEN),
         ("SDXL-Turbo（ADD）", 1, GREEN), ("DMD2", 1, GREEN), ("自回归 16×16 token", 256, PURPLE), ("MaskGIT", 8, PURPLE), ("VAR next-scale", 10, PURPLE)]
for k, (nm, n, c) in enumerate(items):
    yy = y + 6 + k * 24
    f.text(200, yy + 13, nm, 10.5, "end", "bold", c)
    wv = 4 + 100 * math.log10(n)
    f.rect(208, yy + 2, wv, 16, c, "none", 0, 2, op=0.8)
    lab = {15: "10–20", 6: "4–8"}.get(n, f"{n:,}")
    f.text(214 + wv, yy + 14, lab, 10.5, "start", "bold", c)
f.text(60, y + 256, "条长 = log 次数；扩散每次还要 ×2（CFG）", 10, color=MUTED)
# 一致性
KX = 560
f.text(KX, y + 8, "一致性：同一条 ODE 轨迹上任何一点都映射到同一个 x_{0}", 11.5, "start", "bold", GREEN)
pts = [(KX + 40 + i * 52, y + 40 + 12 * i - 1.2 * i * i) for i in range(6)]
f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), "#9AA3B2", 1.4)
tx0 = (KX + 30, y + 120)
f.dot(*tx0, 6, GREEN, GREEN)
f.text(tx0[0] + 12, tx0[1] + 4, "x_{0}", 11, "start", "bold", GREEN)
for i, (a, b) in enumerate(pts[1:]):
    f.dot(a, b, 3.5, "#fff", ORANGE)
    f.curve(a, b + 4, tx0[0] + 4, tx0[1] - 4, bend=-10 - 4 * i, color=GREEN, sw=0.9)
f.text(KX + 310, y + 44, "f(x_{t}, t) = f(x_{t'}, t')", 11, "start", "bold", GREEN)
f.text(KX + 310, y + 62, "→ 任一点一步跳到终点", 10.5, "start", color=GREEN)
f.text(KX + 310, y + 88, "LCM：latent 里蒸馏 SD，4 步", 10.5, "start", "bold")
f.text(KX + 310, y + 106, "LCM-LoRA 可插拔", 10, color=MUTED)
f.text(KX + 310, y + 124, "ADD / DMD2：加判别器或", 10.5, "start", "bold")
f.text(KX + 310, y + 140, "分布匹配，一步接近老师", 10.5, "start", "bold")
# MaskGIT / VAR
ay = y + 166
f.line(KX - 10, ay - 6, 1152, ay - 6, "#D5DAE1", 1, dash=True)
f.text(KX, ay + 12, "MaskGIT：每轮并行填一批", 11, "start", "bold", PURPLE)
order = rng.permutation(16)
for s_ in range(4):
    gx = KX + s_ * 62
    for k in range(16):
        a, b = divmod(k, 4)
        done = order[k] < (s_ + 1) * 4
        new = done and order[k] >= s_ * 4
        f.rect(gx + b * 12, ay + 22 + a * 12, 11, 11, PURPLE if done else "#F3F4F6", RED if new else "none", 1.2 if new else 0, 1, op=0.7 if done else 1)
f.text(KX + 120, ay + 88, "示意 4 轮，原文 8 步出图；红框 = 本轮新填", 10, "middle", color=MUTED)
VX = KX + 280
f.text(VX, ay + 12, "VAR：从 1×1 到 16×16 逐尺度预测", 11, "start", "bold", PURPLE)
xv = VX
for s_ in [1, 2, 3, 4, 6, 8]:
    cs = 40 / s_
    for a in range(s_):
        for b in range(s_):
            f.rect(xv + b * cs, ay + 22 + a * cs, cs - 0.6, cs - 0.6, PURPLE, "none", 0, 0, op=0.25 + 0.08 * s_)
    xv += 48
f.text(VX, ay + 88, "ImageNet 256 FID 1.73，首次自回归超过扩散", 10.5, "start", "bold", GREEN)
f.text(60, y + 276, "Parti 20B / LlamaGen 逐 token；MAR 连续 token + 扩散头（去掉码本）", 10.5, color=MUTED)
y = y0 + H4 + 20

# ================= ⑤ 可控生成 =================
y0 = y
H5 = 260
y = f.section(y0, H5, "⑤ 可控：原模型冻住，ControlNet 复制一份编码器吃边缘图、零卷积接回，起步不改输出；IP-Adapter 只加 22M",
              "MM.8.8")
f.rect(60, y + 20, 70, 70, "#FFFFFF", "#8A94A6", 1, 2)
f.ellipse(95, y + 58, 22, 20, "none", INK, 1.4)
f.path(f"M78 {y + 44} L82 {y + 28} L90 {y + 40} M112 {y + 44} L108 {y + 28} L100 {y + 40}", INK, 1.4)
f.text(95, y + 106, "边缘图条件", 10, "middle", color=MUTED)
f.arrow(134, y + 55, 170, y + 55, GREEN, 1.3)
f.rect(174, y + 30, 120, 50, *KIND["idx"], 1.4, 6)
f.text(234, y + 52, "编码器副本", 11, "middle", "bold")
f.text(234, y + 68, "训练", 10, "middle", "bold", GREEN)
f.rect(306, y + 40, 46, 30, "#FFFFFF", GREEN, 1.4, 4)
f.text(329, y + 60, "0-conv", 10, "middle", "bold", GREEN)
f.rect(174, y + 110, 120, 50, *KIND["gray"], 1.4, 6)
f.text(234, y + 132, "原 U-Net / DiT", 11, "middle", "bold")
f.text(234, y + 148, "❄ 冻结", 10, "middle", "bold", RED)
f.arrow(352, y + 55, 380, y + 120, GREEN, 1.3)
f.plus(390, y + 135)
f.arrow(296, y + 135, 378, y + 135, INK, 1.3)
f.arrow(402, y + 135, 440, y + 135, INK, 1.3)
dog(446, y + 100, 70)
f.text(400, y + 182, "零卷积权重 = 0：第 0 步副本输出 0，生成和原模型一样", 10.5, "middle", "bold", GREEN)
EX = 620
f.line(EX - 20, y + 6, EX - 20, y + H5 - 70, "#D5DAE1", 1, dash=True)
f.text(EX, y + 8, "其他控制与编辑方式", 12, "start", "bold")
for k, (items_, c) in enumerate([(["参考图", "解耦交叉注意力", "IP-Adapter 22M"], BLUE),
                                 (["3–5 张主体照", "DreamBooth / LoRA 微调", "定制主体"], ORANGE),
                                 (["原图加噪到 t", "再去噪", "SDEdit"], PURPLE),
                                 (["换 prompt 词", "改交叉注意力图", "Prompt-to-Prompt"], PURPLE),
                                 (["“给狗戴墨镜”", "指令编辑模型", "InstructPix2Pix"], GREEN)]):
    f.chain(EX, y + 22 + k * 32, items_, c, size=10, gap=14)
y = y0 + H5 + 20

# ================= ⑥ 视频 =================
y0 = y
H6 = 270
T_lat = 1 + 120 // 4
per = (720 // 8 // 2) * (1280 // 8 // 2)
y = f.section(y0, H6, f"⑥ 5 秒 720p 视频：3D VAE 压成 {T_lat} 个 latent 帧 × {per:,} = {T_lat * per:,} token，是单图的 109 倍",
              "MM.10.1")
f.text(60, y + 8, "121 帧 × 720×1280", 11.5, "start", "bold")
for k in range(10):
    f.rect(60 + k * 9, y + 20 + k * 4, 80, 45, "#F6F7F9", "#8A94A6", 0.8, 2)
dog(130, y + 52, 40)
f.trap(232, y + 70, 70, 80, 36, "ffn", "3D VAE")
f.text(267, y + 124, "4×8×8 压缩", 10, "middle", color=MUTED)
f.text(320, y + 8, f"{T_lat} × 90 × 160 latent", 11.5, "start", "bold", BLUE)
for k in range(5):
    f.rect(320 + k * 8, y + 30 + k * 6, 60, 34, *KIND["ffn"], 0.8, 2)
f.text(400, y + 100, "→ 切 1×2×2 时空 patch", 10.5, "start", "bold", ORANGE)
f.text(400, y + 118, f"每 latent 帧 45×80 = {per:,} token", 10.5, "start", color=MUTED)
for k, (nm, n, c) in enumerate([("512² 图（DiT）", 1024, "#8A94A6"), ("5 s 720p 视频", T_lat * per, RED)]):
    yy = y + 20 + k * 30
    f.text(760, yy + 13, nm, 10.5, "end", "bold")
    wv = 30 * math.log2(n / 256)
    f.rect(768, yy + 2, wv, 18, c, "none", 0, 2, op=0.8)
    f.text(774 + wv, yy + 15, f"{n:,} token", 10.5, "start", "bold", c)
f.text(620, y + 88, "条长 = log；全时空注意力成本 ∝ token²：约 1.2 万倍（计算）", 10.5, "start", "bold", RED)
f.chain(60, y + 150, ["2D U-Net + 时间层（AnimateDiff）", "全时空 DiT（Sora、HunyuanVideo 13B、Wan2.1 14B）", "Diffusion Forcing：每帧不同噪声，可续写"],
        BLUE, size=10.5, gap=18)
f.text(60, y + 196, "Sora 报告三件事：spacetime patch、原生分辨率 / 时长训练、重写 caption", 10.5, color=MUTED)
f.text(620, y + 116, "假设 patch 1×2×2、帧数按 1 + 120/4 计", 10, color=MUTED)
y = y0 + H6 + 20

# ================= ⑦ 3D + 世界模型 =================
y0 = y
H7 = 400
y = f.section(y0, H7, "⑦ 3D：NeRF 沿光线把颜色按透过率加权求和，3DGS 换成显式高斯直接光栅化；世界模型按“画面 + 动作”预测下一帧",
              "MM.10.2 · MM.10.3 · MM.10.4")
sig = np.array([0.0, 0.2, 3.0, 1.0])
col = np.array([0.1, 0.2, 0.9, 0.4])
d = 0.5
alpha = 1 - np.exp(-sig * d)
Tt = np.concatenate([[1], np.cumprod(1 - alpha)[:-1]])
wgt = Tt * alpha
C = float((wgt * col).sum())
f.text(60, y + 8, "一条光线 4 个采样点（δ = 0.5，示意数）", 11.5, "start", "bold")
f.dot(76, y + 60, 9, "#fff", INK, 1.4)
f.text(76, y + 88, "相机", 10, "middle", color=MUTED)
f.arrow(88, y + 60, 520, y + 60, "#9AA3B2", 1.2)
for i in range(4):
    xi = 160 + i * 90
    f.dot(xi, y + 60, 4 + 6 * min(1, sig[i] / 3), ORANGE if sig[i] > 0.5 else "#fff", ORANGE, 1.2)
    f.text(xi, y + 40, f"σ = {sig[i]:g}", 10, "middle", "bold")
    f.text(xi, y + 88, f"T = {Tt[i]:.2f}", 10, "middle", color=BLUE)
    f.text(xi, y + 104, f"w = {wgt[i]:.2f}", 10, "middle", "bold", RED if i == 2 else INK)
    f.text(xi, y + 120, f"c = {col[i]:g}", 10, "middle", color=MUTED)
f.text(540, y + 64, f"C = Σ w·c = {C:.2f}", 12, "start", "bold", RED)
f.text(60, y + 146, "w = T·(1 − e^{−σδ})：第 3 个点挡住 70% 的光，后面几乎看不见；整条可微 → 多视角光度误差反传 MLP", 10.5, color=MUTED)
f.text(60, y + 164, "位置要先做高频 Fourier 编码；Mip-NeRF 360 用锥体积分抗锯齿", 10.5, color=MUTED)
GX = 780
f.text(GX, y + 8, "训练 / 渲染耗时", 11.5, "start", "bold")
for k, (nm, lab, v, c) in enumerate([("NeRF 训练", "1–2 天", 5.0, RED), ("Instant-NGP", "秒到分钟", 2.0, GREEN),
                                     ("3DGS 渲染 1080p", "≥ 30 fps 实时", 1.0, GREEN)]):
    yy = y + 22 + k * 26
    f.text(GX + 110, yy + 13, nm, 10.5, "end", "bold")
    f.rect(GX + 118, yy + 2, v * 30, 16, c, "none", 0, 2, op=0.8)
    f.text(GX + 124 + v * 30, yy + 14, lab, 10.5, "start", "bold", c)
for k in range(9):
    cx, cy = GX + 30 + (k % 3) * 40, y + 120 + (k // 3) * 16
    f.ellipse(cx, cy, 14 - k % 2 * 5, 6 + k % 3 * 2, f"rgba(224,137,58,{0.3 + 0.07 * k:.2f})", ORANGE, 0.6)
f.text(GX + 150, y + 140, "各向异性高斯集合", 10.5, "start", "bold", ORANGE)
f.text(GX + 150, y + 156, "可微光栅化", 10, "start", color=MUTED)
# 3D 生成 + 世界模型
gy = y + 184
f.line(48, gy - 6, 1152, gy - 6, "#D5DAE1", 1, dash=True)
f.text(60, gy + 14, "文生 3D：没有 3D 数据，借 2D 扩散", 12, "start", "bold")
f.chain(60, gy + 26, ["渲染一张视图", "加噪给 2D 扩散", "(ε_{φ} − ε) 当梯度回传 3D"], RED, size=10.5, gap=16)
f.text(60, gy + 66, "DreamFusion SDS：慢，还会长出多张脸（Janus 问题）", 10.5, "start", "bold", RED)
f.chain(60, gy + 80, ["多视角扩散 Zero123 / MVDream", "LRM 单图 5 秒出 3D"], GREEN, size=10.5, gap=16)
f.text(60, gy + 120, "前馈大重建（LRM / TRELLIS）把分钟级优化变成一次前向", 10.5, color=GREEN)
WX = 640
f.line(WX - 20, gy, WX - 20, gy + 140, "#D5DAE1", 1, dash=True)
f.text(WX, gy + 14, "世界模型：s_{t+1} ~ p_{θ}(s_{t+1} | s_{≤t}, a_{t})", 12, "start", "bold")
for k in range(3):
    xk = WX + k * 140
    f.rect(xk, gy + 28, 70, 50, "#F6F7F9", "#8A94A6", 1, 3)
    dog(xk + 2 + k * 10, gy + 30, 46)
    f.text(xk + 35, gy + 92, ["s_{t-1}", "s_{t}", "s_{t+1}（预测）"][k], 10.5, "middle", "bold", GREEN if k == 2 else INK)
    if k < 2:
        f.arrow(xk + 74, gy + 53, xk + 136, gy + 53, PURPLE, 1.3, "→ 右" if k == 1 else "")
f.text(WX, gy + 112, "Genie：无标注游戏视频学 8 个离散隐动作，11B", 10.5, "start", "bold", PURPLE)
f.text(WX, gy + 130, "GameNGen：扩散实时模拟 DOOM 约 20 fps；Dreamer 在潜空间想象训练，V-JEPA 2 在表征空间预测", 10, color=MUTED)
y = y0 + H7 + 20

y = lineage_panel(f, y, "MM3", "⑧")
finish(f, y, "MM3", f"账本：512² → 64×64×4（÷48）· t = 500 时 √ā = {a5:.2f} · DDIM 50 · LCM 4 · Turbo 1 · DiT-XL/2 FID 2.27 · VAR 1.73 · "
       f"CFG w 5–7.5 · IP-Adapter 22M · 视频 {T_lat * per:,} token · 3DGS ≥30 fps · Genie 11B · GameNGen 20 fps · "
       "示意：去噪格子、流路径、ε 0.2 / 0.5、光线 σ 与颜色")

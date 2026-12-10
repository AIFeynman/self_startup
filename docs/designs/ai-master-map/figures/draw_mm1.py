"""MM1 视觉表征：图像怎么变 token，图文怎么对齐。
数字照抄 map.json（MM.1 / MM.2）；4×4 相似度矩阵、属性互换相似度、t = 50 / b = −13 的训练后取值为示意，图上标出；
VQ / FSQ / LFQ 码字利用率在 20,000 个 6 维玩具 latent 上用 numpy 现算，梯度矩阵由同一 4×4 相似度矩阵解析算出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403
from mapfig import MUTED, INK, finish, lineage_panel, start
from mapgraph import graph_panel
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width

GRAYL = "#C3C9D3"
f, y = start("MM1", "贯穿例子：一张 1920×1080 的照片「穿红衣的人拿着蓝包」，和它所在 batch 的 4 对图文")
y = graph_panel(
    f, y, "MM1", "① 图谱：图切块成连续 token 或量化成离散 id；视觉塔靠图文对比预训练，数据与盲区定上限",
    lanes=[("离散视觉 token", 0, 1), ("图 → 连续 token", 1, 2), ("图文对齐预训练", 2, 3), ("评测 · 盲区 · 数据 · 自监督", 3, 4)],
    pos={"MM.1.5": (0, 0), "MM.1.6": (0, 1),
         "MM.1.1": (1, 0), "MM.1.2": (1, 1), "MM.1.3": (1, 2), "MM.1.4": (1, 3),
         "MM.2.3": (2, 0), "MM.2.1": (2, 1), "MM.2.2": (2, 2), "MM.2.6": (2, 3),
         "MM.2.7": (3, 0), "MM.2.5": (3, 1), "MM.2.4": (3, 2)},
    edges=[("MM.1.1", "MM.1.2", "去掉绝对位置表", "evo"), ("MM.1.3", "MM.1.2", "任意分辨率逼出", "cause"),
           ("MM.1.3", "MM.1.4", "varlen 打包", "use"), ("MM.1.5", "MM.1.6", "离散 vs 连续", "pair"),
           ("MM.1.6", "MM.1.1", "理解走连续", "use"), ("MM.2.3", "MM.2.1", "对比部分即 InfoNCE", "use"),
           ("MM.2.3", "MM.1.1", "预训练视觉塔", "use"),
           ("MM.2.1", "MM.2.2", "sigmoid 替 softmax", "solve"), ("MM.2.2", "MM.1.3", "NaFlex 动态分辨率", "use"),
           ("MM.2.7", "MM.2.1", "无文字 · 互补", "pair"), ("MM.2.2", "MM.2.4", "零样本评测", "use"),
           ("MM.2.1", "MM.2.5", "近似词袋", "cause"), ("MM.2.4", "MM.2.5", "高分≠会组合", "pair"),
           ("MM.2.6", "MM.2.2", "数据决定效果", "use")],
    cols=4, rows=4, row_gap=60, ids="MM.1–MM.2 · 13 个知识点")


def imp_rows(x, yy, rows, w=1080):
    for k, (nm, what, eff, col) in enumerate(rows):
        by = yy + k * 28
        f.rect(x, by, 176, 21, col, "none", 0, 10, op=0.14)
        f.text(x + 10, by + 15, nm, 10.5, "start", "bold", col)
        f.text(x + 188, by + 15, what, 10.5, "start", "normal", INK)
        f.text(x + w, by + 15, "→ " + eff, 10.5, "end", "bold", GREEN)


def scene(x, y_, w, h, pad=None, frame=True):
    """示意照片：天空 + 地面 + 红衣人 + 蓝包。pad=(上下补边比例) 时画黑边。"""
    f.rect(x, y_, w, h, "#E8EEF6", "#8A94A6" if frame else "none", 1)
    f.rect(x, y_ + h * 0.62, w, h * 0.38, "#E9E3D6", "none")
    px, pw = x + w * 0.44, w * 0.08
    f.rect(px, y_ + h * 0.30, pw, h * 0.42, "#E5484D", "none", 0, 2)
    f.dot(px + pw / 2, y_ + h * 0.22, max(2.5, min(w, h) * 0.06), "#F2C9A0", "#F2C9A0", 0.5)
    f.rect(px + pw + w * 0.01, y_ + h * 0.50, w * 0.07, h * 0.14, "#3F86CC", "none", 0, 2)


# ================= ② 图 → token =================
y0 = y
H2 = 490
y = f.section(y0, H2, "② 1920×1080 变 1,008 个 LM token：缩放对齐 28 → 切 14×14 → 投影 → 32 层 ViT → 2×2 合并",
              "MM.1.1 · MM.1.3")
beta = math.sqrt(1920 * 1080 / 896 ** 2)
Wr, Hr = 28 * math.floor(1920 / (beta * 28)), 28 * math.floor(1080 / (beta * 28))
npatch = (Wr // 14) * (Hr // 14)
nlm = npatch // 4
f.text(60, y + 10, "原图 1920×1080", 12, "start", "bold")
scene(60, y + 22, 192, 108)
f.arrow(262, y + 76, 318, y + 76, INK, 1.5)
f.text(290, y + 66, f"β = {beta:.2f}", 10.5, "middle", "bold", DARK)
f.text(290, y + 96, "÷β 后", 10, "middle", color=MUTED)
f.text(290, y + 109, "向下对齐 28", 10, "middle", color=MUTED)
RX, RY, rs = 326, y + 22, 0.2
f.text(RX, y + 10, f"缩放后 {Wr}×{Hr}（像素预算 896²）", 12, "start", "bold")
scene(RX, RY, Wr * rs, Hr * rs)
for i in range(1, Wr // 28):
    f.line(RX + i * 28 * rs, RY, RX + i * 28 * rs, RY + Hr * rs, "#FFFFFF", 0.5)
for j in range(1, Hr // 28):
    f.line(RX, RY + j * 28 * rs, RX + Wr * rs, RY + j * 28 * rs, "#FFFFFF", 0.5)
hx, hy = RX + 20 * 28 * rs, RY + 9 * 28 * rs
f.rect(hx, hy, 28 * rs, 28 * rs, "none", RED, 1.6)
f.text(RX + Wr * rs / 2, RY + Hr * rs + 16, f"{Wr // 28} × {Hr // 28} 个 28×28 格 = {nlm:,} 个 LM token", 11, "middle", "bold", GREEN)
f.text(RX + Wr * rs / 2, RY + Hr * rs + 32, "长宽比 1.78 → 1.75，失真 ≤ 4%", 10.5, "middle", color=MUTED)
# 放大一格
ZX, ZY = 640, y + 22
f.line(hx + 28 * rs, hy, ZX, ZY, RED, 0.8, dash=True)
f.line(hx + 28 * rs, hy + 28 * rs, ZX, ZY + 92, RED, 0.8, dash=True)
f.text(ZX, y + 10, "放大 1 格 = 2×2 个 14×14 patch", 12, "start", "bold")
for a in range(2):
    for b in range(2):
        f.rect(ZX + b * 46, ZY + a * 46, 44, 44, "#F8E1E1" if (a, b) == (0, 0) else "#EEF2F7", RED if (a, b) == (0, 0) else "#8A94A6", 1.2)
        f.text(ZX + b * 46 + 22, ZY + a * 46 + 26, "14²", 10, "middle", color=MUTED)
# 展平
FX = 760
f.arrow(ZX + 96, ZY + 22, FX - 4, ZY + 22, INK, 1.3)
f.text(FX, ZY + 6, "展平：14×14×3 × 2 帧 = 1,176 维", 11, "start", "bold")
for k in range(24):
    f.rect(FX + k * 9, ZY + 14, 9, 16, "#F8E1E1" if k < 12 else "#ECE6FA", "#CC5B83" if k < 12 else PURPLE, 0.6)
f.text(FX + 54, ZY + 44, "帧 1：588", 10, "middle", color="#CC5B83")
f.text(FX + 162, ZY + 44, "帧 2：588（静态图复制）", 10, "middle", color=PURPLE)
f.text(FX, ZY + 74, "patchify = Conv2d(k = s = 14) = reshape + Linear", 10.5, "start", "bold", DARK)
f.text(FX, ZY + 90, "（课内在真实权重上验证数值等价）", 10, color=MUTED)

# 第二行：投影 → ViT → merge → LLM
R2 = y + 200
f.line(48, R2 - 14, 1152, R2 - 14, "#D5DAE1", 1, dash=True)
cy = R2 + 70
f.vec(60, cy - 50, n=8, kind="emb", cell=12.5, vertical=True)
f.text(66, cy - 58, "1,176", 10, "middle", "bold")
f.trap(84, cy, 86, 100, 110, "idx", "W")
f.text(127, cy + 72, "1176×1280 无 bias", 10, "middle", color=MUTED)
f.vec(176, cy - 55, n=9, kind="attn", cell=12.2, vertical=True)
f.text(196, cy - 62, "1 个 token：1,280", 10, "middle", "bold")
f.arrow(196, cy, 232, cy, INK, 1.4, f"×{npatch:,}")
# ViT 塔
TX = 238
for k in range(6):
    f.rect(TX + k * 6, cy - 56 + k * 2, 150, 108 - k * 4, "#FDEBD3" if k % 2 == 0 else "#DCEBFA", "#E0893A" if k % 2 == 0 else BLUE, 0.9, 4)
f.text(TX + 90, cy - 22, "MiniMax ViT", 13, "middle", "bold")
f.text(TX + 90, cy - 2, "32 层 · d 1280", 11, "middle")
f.text(TX + 90, cy + 16, "16 头 × 80 维", 11, "middle")
f.text(TX + 90, cy + 34, "无 CLS · 无位置表", 10.5, "middle", "bold", RED)
f.text(TX + 90, cy + 72, f"{npatch:,} × 1280 进 · 段内双向（见 ③）", 10, "middle", color=MUTED)
# 2×2 merge
MX = 450
f.arrow(TX + 186, cy, MX - 4, cy, INK, 1.4)
for a in range(2):
    for b in range(2):
        f.rect(MX + b * 22, cy - 22 + a * 22, 20, 20, *KIND["attn"], 1)
f.trap(MX + 50, cy, 60, 44, 20, "purple", "")
f.text(MX + 80, cy + 4, "MLP", 10, "middle", "bold", PURPLE)
f.text(MX + 52, cy + 44, "2×2 merge：4 个拼成 1", 10, "middle", color=MUTED)
f.rect(MX + 118, cy - 10, 20, 20, *KIND["purple"], 1.4)
f.arrow(MX + 142, cy, MX + 176, cy, INK, 1.4)
LX = MX + 182
f.text(LX, cy - 40, f"{nlm:,} 个视觉 token 与文字交错进 LLM", 12, "start", "bold", GREEN)
for k in range(30):
    kind = ("gray" if k < 4 else "purple" if k < 22 else "gray")
    f.rect(LX + k * 13, cy - 10, 12, 20, *KIND[kind], 0.8, 2)
f.text(LX + 26, cy + 30, "文字", 10, "middle", color=MUTED)
f.text(LX + 13 * 13, cy + 30, f"视觉 ×{nlm:,}（连续向量，不是 id）", 10, "middle", "bold", PURPLE)
f.text(LX + 26 * 13, cy + 30, "文字", 10, "middle", color=MUTED)
# 参数构成 + patch 成本
by = R2 + 160
attn_p, ffn_p, ln_p = 4 * 1280 ** 2 + 4 * 1280, 2 * 1280 * 4 * 1280 + 5 * 1280, 4 * 1280
layer_p = attn_p + ffn_p + ln_p
total = 32 * layer_p + 1176 * 1280 + 2560
f.text(60, by + 8, f"ViT 参数 {total / 1e6:.1f}M：每层 {layer_p:,} × 32 层 + patch 投影 1.5M", 11.5, "start", "bold")
f.stacked(60, by + 18, 520, 24, [(attn_p, ORANGE, "注意力 4d²"), (ffn_p, BLUE, "FFN 2·d·4d"), (ln_p, "#8A94A6", "")])
f.text(600, by + 8, "patch 尺寸是成本总开关（N = H/p · W/p）", 11.5, "start", "bold")
for k, (lab, n, a) in enumerate([("p = 32", "token ×1", "注意力 ×1"), ("p = 16", "token ×4", "注意力 ×16")]):
    yy = by + 18 + k * 22
    f.text(650, yy + 13, lab, 11, "end", "bold")
    f.rect(658, yy + 2, 4 ** k * 30, 16, BLUE, "none", 0, 2, op=0.8)
    f.rect(658 + 4 ** k * 30 + 4, yy + 2, 16 ** k * 2.3 + 2, 16, RED, "none", 0, 2, op=0.8)
    f.text(658 + 4 ** k * 30 + 16 ** k * 2.3 + 12, yy + 14, f"{n} · {a}", 10.5, "start", "bold", RED if k else MUTED)
y = y0 + H2 + 20

# ================= ③ 位置 + 段 =================
y0 = y
H3 = 360
y = f.section(y0, H3, "③ 位置和范围：每个 patch 按 (t, h, w) 各转 26 维，内积只看相对偏移；注意力只在本段内双向",
              "MM.1.2 · MM.1.4")
f.text(60, y + 8, "一个 80 维注意力头怎么分：80 = 26 + 26 + 26 + 2", 12, "start", "bold")
AX = {"t": (PURPLE, "#ECE6FA"), "h": (BLUE, "#DCEBFA"), "w": (ORANGE, "#FDEBD3"), "-": ("#8A94A6", "#F6F7F9")}
cw = 6.2
for i in range(80):
    ax = "t" if i < 26 else "h" if i < 52 else "w" if i < 78 else "-"
    st, fl = AX[ax]
    f.rect(60 + i * cw, y + 18, cw, 18, fl, st, 0.5)
for nm, a, b in [("t 轴 26 维", 0, 26), ("h 轴 26 维", 26, 52), ("w 轴 26 维", 52, 78)]:
    f.text(60 + (a + b) / 2 * cw, y + 52, nm, 10.5, "middle", "bold", AX[nm[0]][0])
f.text(60 + 79 * cw + 10, y + 32, "2 维不转", 10, "start", color=MUTED)
f.text(60, y + 72, "三轴共用 θ_{j} = 10000^{−2j/26}：1, 0.49, 0.24 … 0.0002（13 对）", 10.5, color=MUTED)
# 平面
f.text(60, y + 100, "q 在 (t, h, w) = (0, 3, 5)，k 在 (0, 4, 7)：第 0 对维度（θ_{0} = 1）的旋转角", 11, "start", "bold")
for k, (ax, aq, ak) in enumerate([("t", 0, 0), ("h", 3, 4), ("w", 5, 7)]):
    cx = 110 + k * 150
    col = AX[ax][0]
    f.plane(cx, y + 170, 42, [(aq, 0.95, col, "q"), (ak, 0.6, INK, "" if ak == aq else "k")])
    if ak == aq:
        f.text(cx, y + 150, "q、k 同角", 10, "middle", color=MUTED)
    f.text(cx, y + 236, f"{ax}：差 {ak - aq} rad", 10.5, "middle", "bold", col)
f.text(60, y + 262, "q·k 只依赖 (Δt, Δh, Δw) = (0, 1, 2)：换分辨率、换长宽比都不用插值", 11, "start", "bold", GREEN)
f.text(60, y + 280, "M4：3D 只在 ViT 内；进 LLM 后回到普通 1D RoPE", 10.5, color=MUTED)
# 段 mask
SX = 640
f.line(SX - 20, y + 4, SX - 20, y + H3 - 70, "#D5DAE1", 1, dash=True)
f.text(SX, y + 8, "一个 batch 打包 3 段：图 A、视频段、图 B（玩具长度 5 / 4 / 3）", 12, "start", "bold")
segs = [("A", 5, "#CC5B83"), ("V", 4, PURPLE), ("B", 3, GREEN)]
lab = [s for s, n, c in segs for _ in range(n)]
colr = {s: c for s, n, c in segs}
MX0, MY0, ms = SX + 30, y + 40, 15
for i in range(12):
    for j in range(12):
        same = lab[i] == lab[j]
        f.rect(MX0 + j * ms, MY0 + i * ms, ms - 1, ms - 1, colr[lab[i]] if same else "#F3F4F6", "none", 0, 1, op=0.75 if same else 1)
for i in range(12):
    f.text(MX0 - 6, MY0 + i * ms + 11, lab[i], 9.5, "end", "bold", colr[lab[i]])
f.text(MX0 + 90, MY0 + 12 * ms + 16, "块对角：同段全看，跨段 −∞", 10.5, "middle", "bold")
f.text(MX0 + 90, MY0 + 12 * ms + 32, "cu_seqlens = [0, 5, 9, 12]", 10.5, "middle", "bold", BLUE)
f.text(MX0 + 90, MY0 + 12 * ms + 48, "varlen kernel 按它切段，不建 mask", 10, "middle", color=MUTED)
# 视频切段
VX = 900
f.text(VX, y + 44, "视频：8 个输入帧 → 帧对 → 4 个压缩帧 = 1 段", 11, "start", "bold", PURPLE)
for k in range(8):
    f.rect(VX + k * 28, y + 58, 24, 18, "#ECE6FA", PURPLE, 0.8, 2)
    f.text(VX + k * 28 + 12, y + 71, str(k + 1), 9.5, "middle", color=PURPLE)
for k in range(4):
    x1 = VX + k * 56
    f.path(f"M{x1 + 2} {y + 80}V{y + 86}H{x1 + 50}V{y + 80}", PURPLE, 1)
    f.rect(x1 + 14, y + 92, 24, 18, PURPLE, "none", 0, 2, op=0.75)
f.text(VX + 112, y + 126, "F_{max} = 4 个压缩帧 / 段，段内跨帧双向", 10.5, "middle", "bold", PURPLE)
f.text(VX, y + 160, "段 id 必须按压缩帧算：", 11, "start", "bold", RED)
f.text(VX, y + 178, "算错 → 帧跨段泄漏，输出形状照样对", 10.5, color=RED)
f.text(VX, y + 196, "要靠扰动实验确认段间影响 = 0", 10.5, color=MUTED)
f.text(VX, y + 230, "段不跨文本 / 图像边界", 10.5, "start", "bold")
f.text(VX, y + 248, "varlen 收益在 4K 段长、真 GPU 上才明显", 10.5, color=MUTED)
y = y0 + H3 + 20

# ================= ④ 对比：经典 vs 新 =================
y0 = y
H4 = 330
y = f.section(y0, H4, "④ 同一张 1920×1080：固定方形要么变形要么白算，动态分辨率 1,008 个 token、失真 ≤ 4%",
              "MM.1.3 · MM.1.2 · MM.1.4")
rows = [("拉成方形（LLaVA 2023）", "stretch", "横向压扁 2.1 倍", False),
        ("等比补黑边", "pad", "43.75% 的 token 落在黑边", False),
        ("AnyRes 切子块 + 缩略图", "anyres", "跨块切断文字，token 按块数跳变", False),
        ("smart_resize 对齐 28（M4）", "dyn", f"{nlm:,} token，长宽比几乎不变", True)]
for k, (nm, mode, note, ok) in enumerate(rows):
    yy = y + 4 + k * 62
    f.text(60, yy + 30, nm, 11.5, "start", "bold", GREEN if ok else INK)
    x = 250
    if mode == "stretch":
        scene(x, yy, 54, 54)
    elif mode == "pad":
        f.rect(x, yy, 54, 54, "#1F2937", "none")
        scene(x, yy + 12, 54, 30.4, frame=False)
    elif mode == "anyres":
        for a in range(2):
            for b in range(2):
                scene(x + b * 30, yy + a * 28, 28, 26)
        f.rect(x + 66, yy + 14, 38, 22, "#fff", "#8A94A6", 1)
        scene(x + 66, yy + 14, 38, 22)
        f.line(x + 29, yy, x + 29, yy + 54, RED, 1.6)
    else:
        scene(x, yy + 6, 76, 43.4)
    f.verdict(400, yy + 32, ok, note, 11.5)
f.text(60, y + 262, "小图 64×64：放大到 448² 白算 1,024 token；动态分辨率小图不放大", 10.5, "start", "bold", DARK)
# 右：位置表插值 / padding
PX = 720
f.line(PX - 20, y + 4, PX - 20, y + H4 - 70, "#D5DAE1", 1, dash=True)
f.text(PX, y + 8, "位置：学习表 vs RoPE", 12, "start", "bold")
for a in range(4):
    for b in range(4):
        f.rect(PX + b * 13, y + 22 + a * 13, 12, 12, f"rgba(124,92,196,{0.2 + 0.05 * (a + b)})", PURPLE, 0.5)
f.arrow(PX + 58, y + 48, PX + 92, y + 48, RED, 1.3, "插值")
for a in range(8):
    for b in range(8):
        f.rect(PX + 96 + b * 6.5, y + 22 + a * 6.5, 6, 6, f"rgba(124,92,196,{0.2 + 0.025 * (a + b)})", "none")
f.verdict(PX + 160, y + 44, False, "SigLIP 64 个向量，换分辨率要插值、掉点", 10.5)
f.verdict(PX + 160, y + 66, True, "RoPE：按坐标旋转，免插值", 10.5)
f.text(PX, y + 120, "批内多段：padding vs 打包（玩具长度 5 / 4 / 3）", 12, "start", "bold")
for k, (nm, cells, note, ok) in enumerate([
        ("padding", [("A", 5), ("pad", 0), ("V", 4), ("pad", 1), ("B", 3), ("pad", 2)], "算 15 格，3 格是 pad", False),
        ("varlen 打包", [("A", 5), ("V", 4), ("B", 3)], "算 12 格，0 浪费", True)]):
    yy = y + 134 + k * 40
    f.text(PX + 80, yy + 15, nm, 11, "end", "bold")
    x = PX + 88
    if nm == "padding":
        for s, n in [("A", 5), ("V", 4), ("B", 3)]:
            for i in range(5):
                pad = i >= n
                f.rect(x, yy, 11, 20, "#F3F4F6" if pad else colr[s], RED if pad else "none", 0.8 if pad else 0, 1, op=1 if pad else 0.75)
                x += 12
            x += 5
    else:
        for s, n in cells:
            for i in range(n):
                f.rect(x, yy, 11, 20, colr[s], "none", 0, 1, op=0.75)
                x += 12
    f.verdict(PX + 290, yy + 15, ok, note, 10.5)
y = y0 + H4 + 20

# ================= ⑤ 离散 token =================
y0 = y
H5 = 720
y = f.section(y0, H5, "⑤ 离散 token：每个 latent 取最近码字、只存整数 id，梯度直通回编码器；理解任务仍走连续特征",
              "MM.1.5 · MM.1.6")
f.text(60, y + 8, "a. VQGAN：256² 图 → 16× 下采样 → 16×16 = 256 个位置", 12, "start", "bold")
scene(60, y + 30, 80, 80)
f.trap(150, y + 70, 50, 80, 40, "ffn", "E")
f.grid(210, y + 46, 48, 48, "ffn", 4, 4)
f.text(234, y + 112, "z_{e}：16×16 个向量", 10, "middle", color=MUTED)
f.rect(246, y + 46, 12, 12, "none", RED, 1.6)
# 码本平面
cbx, cby = 345, y + 82
code = [(-0.8, 0.6), (0.2, 0.9), (0.85, 0.35), (0.7, -0.6), (-0.1, -0.8), (-0.85, -0.3), (0.05, 0.1), (-0.4, 0.15)]
ze = (0.62, 0.18)
f.dot(cbx, cby, 56, "#fff", GRAYL, 1)
for i, (a, b) in enumerate(code):
    near = i == 2
    f.dot(cbx + a * 52, cby - b * 52, 4.5 if near else 3.5, GREEN if near else "#fff", GREEN if near else "#8A94A6", 1.2)
    f.text(cbx + a * 52 + 8, cby - b * 52 - 5, str(i), 9.5, "start", "bold", GREEN if near else MUTED)
f.dot(cbx + ze[0] * 52, cby - ze[1] * 52, 4, RED, RED)
f.line(cbx + ze[0] * 52, cby - ze[1] * 52, cbx + 0.85 * 52, cby - 0.35 * 52, RED, 1.2, dash=True)
f.text(cbx + ze[0] * 52 - 6, cby - ze[1] * 52 + 16, "z_{e}", 10, "end", "bold", RED)
f.text(cbx, cby + 74, "码本 K 个码字（示意 8 个）：取最近 → id 2", 10, "middle", "bold", GREEN)
f.line(258, y + 52, cbx - 50, cby - 20, RED, 0.8, dash=True)
# id 网格
ids = [[2, 7, 7, 1], [5, 2, 6, 1], [5, 5, 6, 0], [4, 3, 3, 0]]
IX = 450
f.arrow(cbx + 62, cby, IX - 6, cby, INK, 1.3)
for a in range(4):
    for b in range(4):
        f.rect(IX + b * 22, y + 38 + a * 22, 21, 21, "#DFF3E4", GREEN, 0.8)
        f.text(IX + b * 22 + 10.5, y + 53 + a * 22, str(ids[a][b]), 10.5, "middle", "bold")
f.text(IX + 44, y + 138, "256 个整数 id", 10.5, "middle", "bold", GREEN)
f.trap(IX + 100, y + 82, 50, 40, 80, "ffn", "D")
scene(IX + 160, y + 42, 80, 80)
f.text(IX + 200, y + 138, "重建", 10.5, "middle", color=MUTED)
# 直通
gy = y + 166
f.path(f"M{IX + 44} {y + 128} V{gy} H{174}", GREEN, 1.4, dash=True)
f.arrow(174, gy, 174, y + 112, GREEN, 1.4)
f.text(330, gy + 16, "直通估计器：量化不可导，反向把梯度原样抄给编码器", 10.5, "middle", "bold", GREEN)
f.text(60, y + 208, "L = 重建 + ‖sg[z_{e}] − e‖² + β‖z_{e} − sg[e]‖²，β ≈ 0.25；码本 1,024–16,384", 10.5, color=MUTED)
f.text(60, y + 228, "大码本易坍塌（只用到少数码字）→ EMA 更新、低维 + L2 归一化查表", 10.5, "start", "bold", RED)
f.numberline(80, y + 280, 260, -1, 1, 0.5, [(0.37, 0.5)], "FSQ：逐维取整到几个固定值，无码本、无坍塌", PURPLE)
f.text(360, y + 284, "LFQ 取符号 → 2^{18} 大词表（MAGVIT-v2）", 10.5, "start", "bold", PURPLE)
f.text(360, y + 304, "RQ-VAE：多级码本逐级量化残差，同 token 数更保真", 10.5, color=MUTED)
# 右：连续 vs 离散 + 路线
RX = 750
f.line(RX - 20, y + 4, RX - 20, y + 300, "#D5DAE1", 1, dash=True)
f.text(RX, y + 8, "b. 同一张 256² 图存多少（计算）", 12, "start", "bold")
cont = 256 * 768 * 2
disc = 256 * 14 / 8
for k, (nm, v, c, labt) in enumerate([("连续 256×768 BF16", cont, BLUE, f"{cont / 1024:.0f} KB"),
                                      ("离散 256 × 14 bit", disc, GREEN, f"{disc:.0f} B")]):
    yy = y + 22 + k * 26
    f.text(RX + 120, yy + 13, nm, 10.5, "end")
    wv = 6 + 2.5 * math.log2(v / 64) * 4
    f.rect(RX + 126, yy + 2, wv, 16, c, "none", 0, 2, op=0.85)
    f.text(RX + 132 + wv, yy + 14, labt, 10.5, "start", "bold", c)
f.text(RX, y + 86, "长度为 log 比例；离散省 ~900×，但量化误差限制理解精度", 10, color=MUTED)
f.text(RX, y + 118, "统一理解 + 生成的三条路（同一张图怎么进模型）", 12, "start", "bold")
for k, (items, col, verdict_) in enumerate([
        (["全离散 id", "同一个交叉熵"], "#8A94A6", "Chameleon / Emu3"),
        (["SigLIP 理解", "VQ 生成"], BLUE, "Janus 双编码器"),
        (["连续 token", "扩散损失头"], ORANGE, "MAR / Transfusion"),
        (["连续 embedding", "只做理解"], GREEN, "M4")]):
    yy = y + 132 + k * 32
    xe = f.chain(RX, yy, items, col, size=10.5)
    f.text(xe - 10, yy + 15, verdict_, 10.5, "start", "bold", col)
rq = np.random.default_rng(3)
QD, QK, QN = 6, 64, 20000
cent_ = rq.normal(size=(24, QD)) * 0.8
ZL = (cent_[rq.integers(0, 24, QN)] + 0.35 * rq.normal(size=(QN, QD))) * 0.5 + 0.3


def q_assign(C):
    d = ((ZL[:, None, :] - C[None]) ** 2).sum(-1)
    return d.argmin(1)


def q_stats(idx):
    cnt = np.bincount(idx, minlength=QK)
    p = cnt[cnt > 0] / cnt.sum()
    return float((cnt > 0).mean()), float(np.exp(-(p * np.log(p)).sum()))


def q_vq(reset):
    C = rq.normal(size=(QK, QD)) * 1.5
    for _ in range(30):
        a = q_assign(C)
        cnt = np.bincount(a, minlength=QK)
        for k in range(QK):
            if cnt[k]:
                C[k] = 0.7 * C[k] + 0.3 * ZL[a == k].mean(0)
            elif reset:
                C[k] = ZL[rq.integers(QN)]
    return q_stats(q_assign(C))


ZC = ZL - ZL.mean(0)
HQ = ZC @ np.linalg.svd(ZC, full_matrices=False)[2][:3].T
HQ = HQ / HQ.std(0)
FQ = np.clip(np.round((np.tanh(HQ) + 1) / 2 * 3), 0, 3).astype(int)
QRES = [("VQ（码本随机初始化）", q_vq(False), RED, "只更新被选中的码字 → 远处的码字永远选不上"),
        ("VQ + EMA + 死码重置", q_vq(True), ORANGE, "没被选中的码字重置到随机 latent"),
        ("FSQ（3 维 × 4 档）", q_stats(FQ[:, 0] * 16 + FQ[:, 1] * 4 + FQ[:, 2]), PURPLE, "tanh 压到 [−1, 1] 再四舍五入，无码本可学"),
        ("LFQ（6 维取符号）", q_stats(((ZC > 0) * (2 ** np.arange(QD))).sum(1)), BLUE, "每维 ±1，id = 二进制拼接，零维度查表")]
cy = y + 330
f.line(48, cy - 14, 1152, cy - 14, "#D5DAE1", 1, dash=True)
f.text(60, cy + 8, f"c. 同一批 {QN:,} 个 6 维 latent、同样 64 个 id，四种量化：码字用上了多少（numpy 现算，玩具分布）", 12, "start", "bold")
f.text(470, cy + 32, "码字利用率", 10, "middle", "bold", MUTED)
f.text(760, cy + 32, "困惑度（越接近 64 越均匀）", 10, "middle", "bold", MUTED)
for k, (nm, (use, ppl), col, why) in enumerate(QRES):
    yy = cy + 42 + k * 30
    f.text(250, yy + 14, nm, 10.5, "end", "bold", col)
    f.rect(260, yy + 2, 360, 16, "#F3F4F6", "none", 0, 2)
    f.rect(260, yy + 2, 360 * use, 16, col, "none", 0, 2, op=0.85)
    f.text(266 + 360 * use if use < 0.8 else 254 + 360 * use, yy + 15, f"{use:.0%}", 10.5, "start" if use < 0.8 else "end", "bold", col if use < 0.8 else "#fff", halo=use < 0.8)
    f.rect(650, yy + 2, 220 * ppl / QK, 16, col, "none", 0, 2, op=0.5)
    f.text(656 + 220 * ppl / QK, yy + 15, f"{ppl:.1f}", 10.5, "start", "bold", col)
    f.text(920, yy + 15, why, 9.5, "start", "normal", MUTED)
f.text(60, cy + 168, "坍塌不是码本太大，而是“没被选中的码字拿不到梯度”；FSQ / LFQ 没有可学码本，天生不会坍塌，代价是每维只有几档", 10.5, "start", "bold", INK)
f.text(60, cy + 196, "e. 之后的改进（各治一个弱点）", 12, "start", "bold")
imp_rows(60, cy + 208, [
    ("VQGAN 2021", "治 VQ-VAE 重建糊：加感知损失 + 对抗损失", "16× 下采样仍清晰", ORANGE),
    ("RQ-VAE 2022", "治单码本保真不够：多级码本逐级量化残差", "同 token 数更保真", DARK),
    ("FSQ 2023", "治码本坍塌：逐维取整到固定档位，去掉码本与辅助损失", "本例利用率 100%", PURPLE),
    ("LFQ / MAGVIT-v2 2023", "治大码本查表贵：取符号即 id，词表 2^{18}", "视频生成超过扩散基线", BLUE)])
y = y0 + H5 + 20

# ================= ⑥ InfoNCE vs SigLIP =================
y0 = y
H6 = 795
y = f.section(y0, H6, "⑥ 对比学习：4 对图文的相似度矩阵，InfoNCE 每行做 4 选 1，SigLIP 每格独立判“是不是一对”",
              "MM.2.1 · MM.2.2 · MM.2.4")
S = np.array([[.35, .20, .22, .18], [.21, .32, .19, .24], [.17, .23, .30, .20], [.19, .18, .25, .33]])
L = S * 50
P = np.exp(L - L.max(1, keepdims=True))
P /= P.sum(1, keepdims=True)
SG = 1 / (1 + np.exp(-(50 * S - 13)))
texts = ["红衣人拿蓝包", "猫趴在键盘上", "雪山下的湖", "一碗拉面"]
icol = ["#E5484D", "#E0893A", "#3F86CC", "#C9A227"]
f.text(60, y + 8, "a. 余弦 S_{ij}（示意）", 12, "start", "bold")
GX, GY, gc = 150, y + 34, 40
for j, t in enumerate(texts):
    f.text(GX + j * gc + gc / 2, GY - 6, f"T{j + 1}", 10.5, "middle", "bold")
for i in range(4):
    f.rect(GX - 34, GY + i * gc + 6, 26, 26, icol[i], "none", 0, 4, op=0.8)
    f.text(GX - 21, GY + i * gc + 24, f"I{i + 1}", 10, "middle", "bold", "#fff", halo=False)
    for j in range(4):
        d = i == j
        f.rect(GX + j * gc, GY + i * gc, gc - 2, gc - 2, f"rgba(63,134,204,{(S[i, j] - 0.1) * 3:.2f})", RED if d else "none", 1.8 if d else 0, 3)
        f.text(GX + j * gc + gc / 2 - 1, GY + i * gc + 24, f"{S[i, j]:.2f}", 10, "middle", "bold")
for j in range(2):
    f.text(60, GY + 4 * gc + 18 + j * 16, f"T{2 * j + 1} {texts[2 * j]} · T{2 * j + 2} {texts[2 * j + 1]}", 10, "start", color=MUTED)
f.text(60, GY + 4 * gc + 54, "红框 = 正对；其余 12 格是负对", 10.5, "start", "bold", RED)
# InfoNCE
IX = 380
f.text(IX, y + 8, "b. InfoNCE（CLIP）：除以 τ 再按行 softmax", 12, "start", "bold", BLUE)
f.text(IX, y + 26, "τ = 0.02 即 ×50：0.35 → 17.5，0.20 → 10.0", 10.5, color=MUTED)
for i in range(4):
    for j in range(4):
        d = i == j
        f.rect(IX + j * 44, GY + 10 + i * 32, 42, 28, f"rgba(63,134,204,{max(0.05, P[i, j]):.2f})", RED if d else "#C3C9D3", 1.6 if d else 0.5, 3)
        f.text(IX + j * 44 + 21, GY + 29 + i * 32, f"{P[i, j]:.3f}", 9.5, "middle", "bold", "#fff" if P[i, j] > 0.5 else INK, halo=False)
    f.text(IX + 182, GY + 29 + i * 32, "行和 = 1", 10, "start", color=BLUE)
f.text(IX, GY + 160, "相对概率：只说“这一行里谁最像”", 10.5, "start", "bold", BLUE)
f.text(IX, GY + 178, "负样本 = batch − 1 → 依赖 32k 大 batch + 全局 all-gather", 10.5, color=RED)
# SigLIP
SX2 = 690
f.text(SX2, y + 8, "b. SigLIP：σ(t·S + b)，对角 z = +1，其余 −1", 12, "start", "bold", GREEN)
f.text(SX2, y + 26, "t = 50、b = −13 时（示意训练后）", 10.5, color=MUTED)
for i in range(4):
    for j in range(4):
        d = i == j
        f.rect(SX2 + j * 44, GY + 10 + i * 32, 42, 28, f"rgba(62,154,92,{max(0.05, SG[i, j]):.2f})", RED if d else "#C3C9D3", 1.6 if d else 0.5, 3)
        f.text(SX2 + j * 44 + 21, GY + 29 + i * 32, f"{SG[i, j]:.2f}", 9.5, "middle", "bold", "#fff" if SG[i, j] > 0.5 else INK, halo=False)
f.text(SX2 + 182, GY + 29, "每格独立", 10, "start", color=GREEN)
f.text(SX2 + 182, GY + 45, "0–1 绝对概率", 10, "start", color=GREEN)
f.text(SX2, GY + 160, "初始化 t = 10、b = −10：σ(10×0.35 − 10) = 0.0015", 10.5, "start", "bold", DARK)
f.text(SX2, GY + 178, "→ 先默认“不是一对”（N 正 vs N² − N 负），否则训练初期停滞", 10.5, color=MUTED)
# 底：通信 + 零样本
by = GY + 228
f.line(48, by - 10, 1152, by - 10, "#D5DAE1", 1, dash=True)
f.text(60, by + 8, "跨卡：", 11.5, "start", "bold")
f.chain(110, by - 6, ["InfoNCE：all-gather 全部特征再算整行"], BLUE, size=10.5)
f.chain(110, by + 22, ["SigLIP：只轮流交换文本块（chunked）"], GREEN, size=10.5)
f.verdict(430, by + 36, True, "batch 变小时 sigmoid 退化更少（课内实验）", 10.5)
ZX = 760
f.text(ZX, by + 8, "零样本分类：类名写成句子比相似度", 11.5, "start", "bold")
for k, (c, v) in enumerate([("a photo of a cat", 0.29), ("a photo of a dog", 0.22), ("a photo of a car", 0.12)]):
    yy = by + 18 + k * 18
    f.text(ZX + 120, yy + 12, c, 10, "end", color=MUTED)
    f.rect(ZX + 126, yy + 2, v * 600, 13, GREEN if k == 0 else GRAYL, "none", 0, 2)
    f.text(ZX + 132 + v * 600, yy + 13, f"{v:.2f}" + ("  ← argmax" if k == 0 else ""), 10, "start", "bold", GREEN if k == 0 else MUTED)
f.text(ZX, by + 84, "CLIP ViT-L/14@336：ImageNet 零样本 76.2%；多模板集成约 +5%", 10.5, "start", "bold", DARK)
PC = np.exp(L - L.max(0, keepdims=True))
PC /= PC.sum(0, keepdims=True)
EYE = np.eye(4)
G_nce = (P + PC - 2 * EYE) / 8
G_sig = (SG - EYE) / 4
gy0 = y + 380
f.line(48, gy0 - 14, 1152, gy0 - 14, "#D5DAE1", 1, dash=True)
f.text(60, gy0 + 8, "c. 同一个 4×4 矩阵，两种损失对每格 logit 的梯度 ∂L/∂l_{ij}（红 = 往上拉，蓝 = 往下压）", 12, "start", "bold")
gmax = float(np.abs(np.concatenate([G_nce.ravel(), G_sig.ravel()])).max())
for k, (nm, G, col, fm) in enumerate([("InfoNCE：(P^{行} + P^{列} − 2δ) / 2N", G_nce, BLUE, "每行每列梯度和 = 0：拉正对多少，就从负对压多少"),
                                      ("SigLIP：(σ(l) − z) / N", G_sig, GREEN, "每格独立：已判对的负对梯度 ≈ 0，不跟别的格分账")]):
    x0 = 60 + k * 560
    f.text(x0, gy0 + 34, nm, 11, "start", "bold", col)
    for i in range(4):
        for j in range(4):
            g = G[i, j]
            a = min(1.0, abs(g) / gmax)
            f.rect(x0 + j * 58, gy0 + 46 + i * 28, 56, 26, f"rgba({'217,45,32' if g < 0 else '63,134,204'},{max(0.06, a * 0.85):.2f})",
                   RED if i == j else "#C3C9D3", 1.6 if i == j else 0.5, 3)
            f.text(x0 + j * 58 + 28, gy0 + 64 + i * 28, f"{g:+.4f}", 9.5, "middle", "bold", "#fff" if a > 0.55 else INK, halo=False)
    neg = float(np.abs(G[~EYE.astype(bool)]).sum())
    pos = float(np.abs(np.diag(G)).sum())
    f.text(x0 + 246, gy0 + 66, f"正对 |∂| 合计 {pos:.3f}", 10.5, "start", "bold", RED)
    f.text(x0 + 246, gy0 + 86, f"负对 |∂| 合计 {neg:.3f}", 10.5, "start", "bold", BLUE)
    f.text(x0 + 246, gy0 + 106, f"最大负对格 {float(np.abs(G[~EYE.astype(bool)]).max()):.3f}", 10.5, "start", "normal", INK)
    f.text(x0, gy0 + 176, fm, 10.5, "start", "bold", col)
f.text(60, gy0 + 200, "InfoNCE 负对梯度由同行正对“出钱”，要大 batch 才有难负例；SigLIP 每格自己算账", 10.5, "start", "normal", MUTED)
f.text(60, gy0 + 226, "e. 之后的改进（各治一个弱点）", 12, "start", "bold")
imp_rows(60, gy0 + 238, [
    ("OpenCLIP / DataComp", "治 CLIP 数据不公开：开源数据与训练，固定模型只比数据", "数据过滤成为主要变量", ORANGE),
    ("SigLIP 2023", "治 softmax 需全局归一化：每格 sigmoid 二分类，chunked 通信", "小 batch 退化更少", GREEN),
    ("CoCa 2022", "治对比只学全局：同一塔再加描述解码器", "兼得对齐与细粒度", PURPLE),
    ("SigLIP 2 2025", "治单语言与固定分辨率：多语言 + 描述 / 自蒸馏损失 + NaFlex", "原生长宽比 · 多语言", BLUE)])
y = y0 + H6 + 20

# ================= ⑦ 视觉塔的四种训练目标 + M4 迁移 =================
y0 = y
H7 = 390
y = f.section(y0, H7, "⑦ 同 16 个 patch，四种练法：对比管全局，描述管细节，掩码和自蒸馏不要文字；M4 用 CoCa 再小学习率联训",
              "MM.2.3 · MM.2.7 · MM.2.1")


def patches(x, y_, mask=(), crop=None, s=15):
    for a in range(4):
        for b in range(4):
            k = a * 4 + b
            m = k in mask
            inc = crop is None or (crop[0] <= a < crop[1] and crop[2] <= b < crop[3])
            f.rect(x + b * (s + 1), y_ + a * (s + 1), s, s, "#E5E7EB" if m else ("#F8E1E1" if inc else "#F3F4F6"),
                   "#9AA3B2" if m else ("#CC5B83" if inc else "#D5DAE1"), 0.7)


cols = [("对比（CLIP）", "全局向量 ↔ 文本向量"), ("描述（CapPa / CoCa）", "解码器逐词写出描述"),
        ("掩码重建（MAE）", "掩 75%，只编码可见 4 块"), ("自蒸馏（DINO）", "学生模仿 EMA 老师")]
for c, (nm, sub) in enumerate(cols):
    x = 70 + c * 272
    f.text(x, y + 8, nm, 12, "start", "bold")
    f.text(x, y + 26, sub, 10.5, color=MUTED)
    if c == 0:
        patches(x, y + 40)
        f.arrow(x + 66, y + 72, x + 92, y + 72, INK, 1.2)
        f.vec(x + 96, y + 64, n=5, kind="emb", cell=12)
        f.text(x + 126, y + 96, "图 →", 10, "middle", color=MUTED)
        f.line(x + 126, y + 78, x + 126, y + 104, GREEN, 1.2)
        f.vec(x + 96, y + 108, n=5, kind="ffn", cell=12)
        f.text(x + 126, y + 136, "← 文字", 10, "middle", color=MUTED)
        f.text(x, y + 160, "4 亿图文对 · batch 32k", 10.5, "start", "bold", DARK)
    elif c == 1:
        patches(x, y + 40)
        f.arrow(x + 66, y + 72, x + 92, y + 72, INK, 1.2)
        for k, w_ in enumerate(["穿", "红", "衣", "的", "人"]):
            f.rect(x + 96 + k * 26, y + 62, 24, 20, *KIND["ffn"], 0.8, 3)
            f.text(x + 108 + k * 26, y + 76, w_, 10.5, "middle", "bold")
        for k in range(4):
            f.curve(x + 108 + k * 26, y + 84, x + 108 + (k + 1) * 26, y + 84, bend=10, color=BLUE, sw=0.9)
        f.text(x, y + 160, "CoCa = 前半对比 + 后半描述", 10.5, "start", "bold", DARK)
    elif c == 2:
        mask = {0, 1, 2, 3, 4, 6, 7, 8, 9, 11, 13, 14, 15} - {15}
        mask = set(range(16)) - {5, 10, 12, 15}
        patches(x, y + 40, mask=mask)
        f.arrow(x + 66, y + 72, x + 92, y + 72, INK, 1.2)
        patches(x + 96, y + 40)
        for k in mask:
            a, b = divmod(k, 4)
            f.rect(x + 96 + b * 16, y + 40 + a * 16, 15, 15, "none", RED, 0.9)
        f.text(x + 128, y + 120, "重建 12 块像素", 10, "middle", "bold", RED)
        f.text(x, y + 160, "非对称：编码器只看 25%", 10.5, "start", "bold", DARK)
    else:
        patches(x, y + 40, crop=(0, 4, 0, 4), s=13)
        patches(x, y + 108, crop=(1, 3, 1, 3), s=13)
        f.text(x + 30, y + 103, "全图 → 老师", 9.5, "middle", color=MUTED)
        f.text(x + 30, y + 172, "小裁剪 → 学生", 9.5, "middle", color=MUTED)
        f.curve(x + 62, y + 66, x + 62, y + 134, bend=-40, color=PURPLE, sw=1.3, label="")
        f.text(x + 110, y + 104, "输出分布对齐", 10.5, "start", "bold", PURPLE)
        f.text(x + 110, y + 122, "DINOv2：1.42 亿图", 10.5, "start", "bold", DARK)
        f.text(x + 110, y + 140, "冻结特征可做分割/深度", 10, "start", color=MUTED)
f.text(70, y + 186, "双视觉塔：SigLIP（语义）+ DINOv2（空间）拼接，Cambrian-1、OpenVLA 都这样做", 10.5, "start", "bold", PURPLE)
# M4 迁移
my = y + 210
f.line(48, my - 6, 1152, my - 6, "#D5DAE1", 1, dash=True)
f.text(60, my + 14, "M4 视觉塔的来路", 12, "start", "bold")
f.chain(60, my + 26, ["CoCa 预训练 + 渐进提分辨率", "位置表换成 3D RoPE（CKA 0.999）", "只迁 ViT 权重，projector 从零", "与 LLM 联训，ViT lr = 1/10"],
        GREEN, size=10.5, gap=22)
f.text(60, my + 78, "为什么不冻结：冻住学不会时间维和新位置编码；为什么 1/10：限制漂移", 10.5, color=MUTED)
for k, (nm, v, c) in enumerate([("ViT lr = LLM/10", 0.011, GREEN), ("ViT lr = LLM", 0.137, RED)]):
    yy = my + 70 + k * 22
    f.text(820, yy + 13, nm, 10.5, "end", "bold", c)
    f.rect(828, yy + 2, v * 1700, 15, c, "none", 0, 2, op=0.85)
    f.text(834 + v * 1700, yy + 14, f"漂移 {v}", 10.5, "start", "bold", c)
f.text(60, my + 98, "预训练上下文 24K；漂移为课内冒烟数字", 10.5, "start", "bold", DARK)
y = y0 + H7 + 20

# ================= ⑧ 盲区 + 数据 =================
y0 = y
H8 = 280
y = f.section(y0, H8, "⑧ 对比模型近似词袋：红蓝互换相似度几乎不变；效果主要由数据决定：抓 alt-text → 过滤 → 去重 → 重写",
              "MM.2.5 · MM.2.6")
scene(60, y + 20, 110, 70)
f.text(115, y + 108, "图：红衣人拿蓝包", 10.5, "middle", color=MUTED)
for k, (t, v, ok) in enumerate([("穿红衣的人拿着蓝包", 0.31, True), ("穿蓝衣的人拿着红包", 0.30, False)]):
    yy = y + 22 + k * 40
    f.text(196, yy + 14, t, 11, "start", "bold", GREEN if ok else RED)
    f.rect(340, yy + 2, v * 600, 16, GREEN if ok else RED, "none", 0, 2, op=0.75)
    f.text(346 + v * 600, yy + 15, f"{v:.2f}（示意）", 10.5, "start", "bold", GREEN if ok else RED)
f.text(196, y + 112, "两句的词袋完全一样：", 10.5, "start", "bold")
xb = 320
for w_ in ["人", "拿", "红", "蓝", "衣", "包"]:
    xb = f.pill(xb, y + 98, w_, "#8A94A6", 10) + 4
f.text(60, y + 140, "随机负样本几乎不会只差属性归属 → 模型没动力学绑定；Winoground 上多数 CLIP 类接近随机", 10.5, color=RED)
f.chain(60, y + 152, ["NegCLIP：换词序造难负样本", "对比召回 + VLM 重排（工业主流）"], GREEN, size=10.5)
# 漏斗
FX = 680
f.line(FX - 20, y + 4, FX - 20, y + H8 - 70, "#D5DAE1", 1, dash=True)
f.text(FX, y + 8, "图文数据怎么来（规模，对数宽度）", 12, "start", "bold")
items = [("DataComp CommonPool", 12.8e9, "128 亿", "#8A94A6"), ("LAION-5B（CLIP 余弦 > 0.28）", 5.85e9, "58.5 亿", BLUE),
         ("ALIGN 未清洗 alt-text", 1.8e9, "18 亿", ORANGE), ("CLIP 原始 WIT", 4e8, "4 亿", GREEN)]
for k, (nm, v, lab_, c) in enumerate(items):
    yy = y + 24 + k * 30
    wv = 40 * math.log10(v / 1e7)
    f.rect(FX + 200 - wv / 2, yy, wv, 22, c, "none", 0, 3, op=0.8)
    f.text(FX + 200, yy + 15, lab_, 10.5, "middle", "bold", "#fff", halo=False)
    f.text(FX + 200 + 66, yy + 15, nm, 10.5, "start", "bold", c)
f.chain(FX, y + 152, ["去重", "图文相关性打分", "VLM 重写 caption"], PURPLE, size=10.5)
f.text(FX, y + 196, "DataComp：固定模型只比数据；DFN 用专门的过滤网络", 10.5, color=MUTED)
f.text(60, y + 196, "M4：图像启发式过滤 + 去重 + 图文相关性 + 模型打分质量，另建 OCR / GUI / grounding 专项数据", 10.5, "start", "bold", DARK)
y = y0 + H8 + 20

y = lineage_panel(f, y, "MM1", "⑨")
LEDGER = (f"账本：1920×1080 → β {beta:.2f} → {Wr}×{Hr} · {npatch:,} patch → {nlm:,} token · ViT {total / 1e6:.1f}M · 80 = 26×3 + 2 · "
       "F_max = 4 · 补边 43.75% · τ = 0.02 · b 初值 −10 · CLIP 4 亿对 / 76.2% · LAION 58.5 亿 · MAE 75% · 漂移 0.011 vs 0.137 · "
       "示意：相似度矩阵、t = 50 / b = −13、红蓝互换 0.31 / 0.30；存储按 768 维 BF16 与 14 bit id 计算 · "
          f"现算：VQ 码字利用率 {QRES[0][1][0]:.0%}，死码重置 / FSQ / LFQ {QRES[1][1][0]:.0%} / {QRES[2][1][0]:.0%} / {QRES[3][1][0]:.0%}").split(" · ")
finish(f, y, "MM1", [" · ".join(LEDGER[i:i + 3]) for i in range(0, len(LEDGER), 3)])

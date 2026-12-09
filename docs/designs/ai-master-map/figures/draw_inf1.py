"""INF1：模型压缩（INF.1 PTQ、INF.2 QAT、INF.3 剪枝）。
数字照抄 map.json；离群向量、GPTQ 三列、双重舍入、Wanda 一行都是玩具数，用 numpy 现算，图上标“玩具数”。"""
import math
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("INF1", "贯穿例子：down_proj 一行激活 x = (0.4, −0.6, 0.2, 8.0) 带一个离群维；部署端是 M4 的 2.74T MoE")
y = system_panel(f, y, "INF1")


def T(x, y_, s, size=11, anchor="start", weight="normal", color=INK):
    f.text(x, y_, s, size, anchor, weight, color, halo=color != "#FFFFFF")


def dashed_h(y_, x0=48, x1=1152):
    f.line(x0, y_, x1, y_, "#D5DAE1", 1, dash=True)


def qsym(v, bits):
    m = 2 ** (bits - 1) - 1
    s = np.abs(v).max() / m
    return np.round(v / s) * s


def rowcells(x, y_, vals, kind, w=52, h=28, fmt_="{:g}"):
    fill, st = KIND[kind]
    for i, v in enumerate(vals):
        f.rect(x + i * w, y_, w, h, fill, st, 1)
        T(x + i * w + w / 2, y_ + h / 2 + 4, fmt_.format(v), 10.5, "middle", "bold")


def fmt(v):
    return [float(f"{a:.2f}") for a in v]


# ================= ② 离群值与三种修法 =================
H_ = 478
y0 = y
y = f.section(y, H_, "② 一个 8.0 撑大整个 scale，INT4 下 0.4、0.2 全变 0；拆出去、搬给权重或旋转摊平",
              "INF.1.1 · INF.1.3 · INF.1.5")
x = np.array([0.4, -0.6, 0.2, 8.0])
T(60, y + 6, "per-tensor 对称 INT4：scale = max|x| / 7（玩具数）", 12, weight="bold")
qx = qsym(x, 4)
T(170, y + 40, "原始 x", 11.5, "end", "bold")
f.vec(180, y + 24, list(x), kind="emb", cell=34, hot={3})
T(330, y + 40, "→ INT4 →", 11, "start", "bold", MUTED)
f.vec(400, y + 24, fmt(qx), kind="gray", cell=34, hot={0, 2})
mse0 = float(np.mean((qx - x) ** 2))
T(550, y + 40, f"scale = 8/7 = 1.14：0.4、0.2 → 0，MSE {mse0:.3f}", 11.5, "start", "bold", RED)
f.numberline(180, y + 108, 520, -2, 9, 8 / 7, [], "", RED, False)
for v in (0.4, 0.2, -0.6):
    f.dot(180 + 520 * (v + 2) / 11, y + 108, 4, "#FFFFFF", RED)
for v in (0.0, -8 / 7):
    f.dot(180 + 520 * (v + 2) / 11, y + 108, 4.5, RED, RED)
f.dot(180 + 520 * 10 / 11, y + 108, 4.5, RED, RED)
T(180 + 520 * 2 / 11, y + 96, "0.4、0.2 → 0", 10, "middle", "bold", RED)
T(180 + 520 * 10 / 11, y + 96, "8 → 8", 10, "middle", "bold", RED)
T(180, y + 132, "刻度间距 1.14：小值全落进 0 的格子（6.7B 以上的模型激活里系统性出现这种维度）", 10, color=MUTED)
rx = 820
T(rx, y + 30, "LLM.int8()：幅值 > 6 的维度走 FP16", 11, "start", "bold", BLUE)
f.vec(rx, y + 42, [0.4, -0.6, 0.2], kind="ffn", cell=28)
T(rx + 42, y + 84, "INT8 向量级", 9.5, "middle", color=MUTED)
f.vec(rx + 110, y + 42, [8.0], kind="attn", cell=28)
T(rx + 124, y + 84, "FP16", 9.5, "middle", color=MUTED)
f.verdict(rx, y + 108, True, "约 0.1% 维度走 FP16 即零掉点", 10.5)
f.verdict(rx, y + 126, False, "kernel 不规则、速度慢", 10.5)
# 三种修法
by = y + 152
dashed_h(by - 4)
T(60, by + 16, "用等价变换把离群值消掉，保住规则的低比特 GEMM：xWᵀ 不变", 12, weight="bold")
s_ = np.array([1, 1, 1, 4.0])
xs = x / s_
Hm = np.array([[1, 1, 1, 1], [1, -1, 1, -1], [1, 1, -1, -1], [1, -1, -1, 1]]) / 2
xr = Hm @ x
rows = [("SmoothQuant：x ÷ s、W × s（s₄ = 4，示意）", xs, "幅度搬给权重（W 第 4 列 ×4 变难量化）；s 离线并进 LayerNorm", GREEN),
        ("Hadamard 旋转：x·R、W·R（R = H/2）", xr, "离群值被摊到 4 维；QuaRot 随机 Hadamard，SpinQuant 学 R", GREEN)]
for k, (nm, v, note, col) in enumerate(rows):
    yy = by + 36 + k * 92
    T(60, yy + 12, nm, 11.5, "start", "bold", col)
    f.vec(80, yy + 22, fmt(v), kind="idx", cell=38)
    q = qsym(v, 4)
    T(250, yy + 46, "→ INT4 →", 10.5, "start", "bold", MUTED)
    f.vec(316, yy + 22, fmt(q), kind="gray", cell=38)
    if k == 0:
        err = float(np.mean((q * s_ - x) ** 2))
        back = q * s_
    else:
        err = float(np.mean((Hm.T @ q - x) ** 2))
        back = Hm.T @ q
    T(480, yy + 46, "还原 →", 10.5, "start", "bold", MUTED)
    f.vec(530, yy + 22, fmt(back), kind="emb", cell=38)
    T(700, yy + 38, f"MSE {mse0:.3f} → {err:.3f}", 12, "start", "bold", col)
    T(700, yy + 56, note, 10, color=MUTED)
T(60, by + 230, "W8A8 SmoothQuant（α ≈ 0.5）近无损、吞吐约 1.5×；W4A4 要旋转 + 在线激活量化；新卡多直接 FP8", 10.5, color=DARK)
T(60, by + 250, "坑：M4 的 1D-16 小块下 Hadamard 边际收益很小——旋转组 64 比块 16 大，一个离群值被摊进 4 个块反而抬高 scale", 10.5, color=RED)
y = y0 + H_ + 20

# ================= ③ 只量化权重 / KV / 码本 =================
H_ = 440
y0 = y
y = f.section(y, H_, "③ 权重 4-bit：GPTQ 把每列的舍入误差推给后面的列，输出误差降 11×；KV 的 Key 要按通道量化",
              "INF.1.4 · INF.1.6 · INF.1.2")
Hh = np.array([[1, .9, .8], [.9, 1, .9], [.8, .9, 1.]])
w0 = np.array([0.62, 0.31, -0.45])
st = 0.25
qf = lambda v: np.round(v / st) * st
rtn = qf(w0)
e_rtn = float((w0 - rtn) @ Hh @ (w0 - rtn))
w = w0.copy()
qg = np.zeros(3)
hist = [w.copy()]
for j in range(3):
    Hi = np.linalg.inv(Hh[j:, j:])
    qg[j] = qf(w[j])
    err = (w[j] - qg[j]) / Hi[0, 0]
    w[j + 1:] -= err * Hi[0, 1:]
    hist.append(w.copy())
e_g = float((w0 - qg) @ Hh @ (w0 - qg))
T(60, y + 6, "一行 3 个权重，输入通道高度相关（H = 2XXᵀ 归一化后相关 0.8–0.9），量化格点 0.25（玩具数）", 12, weight="bold")
T(150, y + 44, "逐个四舍五入", 11, "end", "bold", RED)
f.vec(160, y + 28, list(w0), kind="ffn", cell=44)
T(300, y + 50, "→", 14, "middle", "bold")
f.vec(320, y + 28, list(rtn), kind="gray", cell=44, hot={1})
T(470, y + 50, f"输出误差 eᵀHe = {e_rtn:.4f}", 11.5, "start", "bold", RED)
gy = y + 86
T(150, gy + 16, "GPTQ 逐列", 11, "end", "bold", GREEN)
for k in range(3):
    xx = 160 + k * 190
    vals = fmt(hist[k])
    for c in range(3):
        frozen = c < k
        hot_ = k > 0 and c >= k
        f.rect(xx + c * 44, gy, 44, 44, "#E5E7EB" if frozen else KIND["ffn"][0], RED if hot_ else (GRAY if frozen else KIND["ffn"][1]),
               1.6 if hot_ else 1)
        T(xx + c * 44 + 22, gy + 26, f"{qg[c]:g}" if frozen else f"{vals[c]:g}", 10.5, "middle", "bold", MUTED if frozen else INK)
    if k < 2:
        f.arrow(xx + 136, gy + 22, xx + 186, gy + 22, GREEN, 1.2)
        T(xx + 161, gy + 14, f"量化第 {k + 1} 列", 9, "middle", color=GREEN)
        T(xx + 161, gy + 40, "误差推给后面", 9, "middle", color=GREEN)
f.arrow(722, gy + 22, 742, gy + 22, GREEN, 1.2)
f.vec(746, gy, list(qg), kind="gray", cell=44)
T(890, gy + 18, f"eᵀHe = {e_g:.4f}", 11.5, "start", "bold", GREEN)
T(890, gy + 36, f"降 {e_rtn / e_g:.0f}×（第 2 列故意向上取）", 10.5, "start", "bold", GREEN)
T(160, gy + 64, "灰格 = 已量化冻结；红框 = 被更新的未量化列；175B 模型约 4 GPU 小时", 10, color=MUTED)
T(60, gy + 92, "AWQ：不求逆，找激活最大的约 1% 通道乘 s 再量化（Q(w·s)·x/s），免反传、对校准集不敏感", 10.5, "start", "bold", BLUE)
# KV
ky = gy + 116
dashed_h(ky - 6)
T(60, ky + 14, "KV cache：Key 有固定的离群通道（列），Value 没有", 12, weight="bold")
rng = np.random.default_rng(1)
K = np.abs(rng.normal(0.3, 0.15, (6, 10)))
K[:, 3] = 3.0
for k, (nm, axis, col, verdict_s, ok) in enumerate([("per-token（按行一个 scale）", 1, RED, "每行都被第 3 列撑大", False),
                                                     ("per-channel（按列一个 scale，KIVI）", 0, GREEN, "离群列单独一个 scale", True)]):
    kx = 60 + k * 330
    T(kx, ky + 38, nm, 11, "start", "bold", col)
    f.cells(kx, ky + 46, list(K.flatten()), cw=18, ch=12, cols=10, color=(224, 137, 58), vmax=3.0)
    if axis == 1:
        for r in range(6):
            f.rect(kx - 2, ky + 46 + r * 13 - 1, 10 * 19 + 2, 13, "none", col, 0.9)
    else:
        for c in range(10):
            f.rect(kx + c * 19 - 1, ky + 45, 19, 6 * 13 + 1, "none", col, 0.9)
    f.verdict(kx, ky + 144, ok, verdict_s, 10.5)
T(60 + 10 * 19 + 8, ky + 90, "行 = token", 9, color=MUTED)
T(720, ky + 38, "数字", 11, "start", "bold")
T(720, ky + 58, "KIVI 2-bit 近乎无损，峰值显存 ↓ 约 2.6×", 10.5, color=DARK)
T(720, ky + 76, "H100/H200 上线：1×128 块 FP8 + FP8 KV", 10.5, color=DARK)
T(720, ky + 94, "M4 训练期 qkv 就是 FP8 E4M3，推理零额外损失", 10.5, color=DARK)
T(720, ky + 112, "KV 块 16 × 256 × int8 = 4 KiB", 10.5, color=DARK)
T(720, ky + 136, "✗ 短任务看不出，长文多针检索才暴露", 10.5, "start", "bold", RED)
y = y0 + H_ + 20

# ================= ④ 码本与 FP4 块缩放 =================
H_ = 516
y0 = y
y = f.section(y, H_, "④ 格式决定误差：2 bit 用码本贴着数据放点；M4 98% 参数用 1D-16 块 FP4，敏感模块保 FP8",
              "INF.1.2 · INF.2.2 · INF.2.3 · INF.1.8")
T(60, y + 6, "2-bit 每维 4 个格点：两两成对编码（同样 16 个点）", 12, weight="bold")
rng = np.random.default_rng(3)
pts = rng.normal(0, 1, (120, 2)) @ np.array([[1, 0.85], [0, 0.45]])
for k, nm in enumerate(["标量格点：4 × 4 方阵", "向量码本（AQLM / QuIP# E8）"]):
    cx, cy0 = 150 + k * 250, y + 120
    T(cx, y + 30, nm, 11, "middle", "bold", RED if k == 0 else GREEN)
    f.rect(cx - 90, cy0 - 80, 180, 160, "#FFFFFF", "#E3E6EB", 0.8)
    for p in pts:
        f.dot(cx + p[0] * 32, cy0 - p[1] * 32, 1.6, "#C3C9D3", "#C3C9D3", 0)
    if k == 0:
        for a in (-1.5, -0.5, 0.5, 1.5):
            for b in (-1.5, -0.5, 0.5, 1.5):
                f.dot(cx + a * 36, cy0 - b * 36, 3.5, RED, RED)
    else:
        for t in np.linspace(-2.2, 2.2, 8):
            for o in (-0.35, 0.35):
                px_, py_ = t, t * 0.85 + o * 1.1
                f.dot(cx + px_ * 32, cy0 - py_ * 32, 3.5, GREEN, GREEN)
T(150, y + 222, "一半格点落在没数据的角上", 10, "middle", "bold", RED)
T(400, y + 222, "点沿数据分布放，误差小", 10, "middle", "bold", GREEN)
T(275, y + 242, "代价：解码查表，GPU 上不如规则 INT4 快；三值 BitNet b1.58 则从头训", 10, "middle", color=MUTED)
# FP4 块
fx = 600
T(fx, y + 6, "FP4（E2M1）只有 8 个正值，靠每块一个 scale 平移", 12, weight="bold")
grid = [0, 0.5, 1, 1.5, 2, 3, 4, 6]
f.line(fx + 10, y + 60, fx + 530, y + 60, GRAY)
for g in grid:
    xx = fx + 10 + g / 6 * 520
    f.line(xx, y + 54, xx, y + 66, GRAY)
    T(xx, y + 82, f"{g:g}", 10, "middle", color=MUTED)
T(fx + 10, y + 44, "刻度越往大越稀", 10, color=MUTED)
blk = [0.2, 0.5, 0.3, 0.9, 0.1, 0.4, 0.6, 0.2, 0.3, 0.8, 0.1, 0.5, 0.4, 0.2, 0.7, 3.0]
T(fx, y + 110, "一块 16 个权重（1D-16，同一输出通道）", 11, weight="bold")
f.cells(fx, y + 118, blk, cw=26, ch=20, color=(62, 154, 92), hot={15})
T(fx + 16 * 27 + 8, y + 133, "scale = 3.0/6 = 0.5", 10.5, "start", "bold", DARK)
T(fx, y + 156, "NVFP4：16 元素块 + E4M3 scale；MXFP4：32 元素块 + 2 的幂 scale（更粗）", 10, color=MUTED)
T(fx, y + 176, "误差排序：1D-16 < 2D 16×16 < 1D-32 < MXFP4（方块混进不同输出通道）", 10.5, "start", "bold", BLUE)
# M4 精度分区
my = y + 268
dashed_h(my - 8)
T(60, my + 12, "M4 2.74T 参数按模块分精度（字节为估算，未计 scale 开销）", 12, weight="bold")
P = 2.74
ex_b = P * 0.98 * 0.5
ot_b = P * 0.02 * 1
f.stacked(60, my + 26, 520, 24, [(98, ORANGE, "routed expert FP4 98%"), (2, BLUE, "")], show_pct=False)
T(588, my + 43, "attn / shared FP8 2%", 10, "start", "bold", BLUE)
for k, (nm, v, col) in enumerate([("全 FP8", P, RED), ("按模块混精度", ex_b + ot_b, GREEN)]):
    T(180, my + 82 + k * 24, nm, 10.5, "end", "bold")
    f.rect(188, my + 70 + k * 24, v / P * 300, 16, col, "none", 0, 3)
    T(194 + v / P * 300, my + 83 + k * 24, f"{v:.2f} TB 权重", 10.5, "start", "bold", col)
T(60, my + 140, "1D 块已吸收大部分离群值 → 专家不用随机 Hadamard", 10.5, color=DARK)
T(60, my + 158, "落盘：compressed-tensors（vLLM）/ ModelOpt NVFP4 / GGUF（漏 stop 词会停不下）", 10, color=MUTED)
# 融合 kernel 与双重舍入
kx = 720
T(kx, my + 12, "FP4 量化融进一个 kernel：流量约 ↓ 2.56×，还少一次舍入", 11.5, weight="bold")
xv = 2.5009765625


def bf16(v):
    b = struct.unpack(">I", struct.pack(">f", v))[0]
    b = (b + 0x7FFF + ((b >> 16) & 1)) & 0xFFFF0000
    return struct.unpack(">f", struct.pack(">I", b))[0]


def fp4(v):
    c = sorted(grid, key=lambda g: (abs(g - v), [0, 1, 0, 1, 0, 1, 0, 1][grid.index(g)]))
    return c[0]


b1 = bf16(xv)
r_two, r_one = fp4(b1), fp4(xv)
T(kx, my + 38, f"x/scale = {xv}（FP32，示意数）", 10.5, "start", "bold")
f.numberline(kx + 10, my + 96, 400, 1.75, 3.25, 0.5, [], "", INK, True)
for v, col, lab, dy in ((xv, INK, "原值", -16), (b1, RED, f"先舍成 BF16 = {b1:g}", -30)):
    xx = kx + 10 + (v - 1.75) / 1.5 * 400
    f.dot(xx, my + 96, 4, "#FFFFFF", col)
for v, col, lab in ((r_two, RED, f"两步：BF16 {b1:g} 平局 → 偶数码 {r_two:g}"), (r_one, GREEN, f"融合：FP32 一次舍入 → {r_one:g}")):
    xx = kx + 10 + (v - 1.75) / 1.5 * 400
    f.dot(xx, my + 96, 5, col, col)
T(kx, my + 136, f"✗ 两步：BF16 舍成 {b1:g} 落在中点 → 偶数码 {r_two:g}", 10.5, "start", "bold", RED)
T(kx, my + 154, f"✓ 融合：FP32 只舍一次 → {r_one:g}", 10.5, "start", "bold", GREEN)
T(kx, my + 174, "反向用 BF16 GEMM + 前向反量化值，所以前向可选 1D 块", 10, color=MUTED)
y = y0 + H_ + 20

# ================= ⑤ QAT =================
H_ = 462
y0 = y
y = f.section(y, H_, "⑤ QAT：前向看量化值、反向 STE 直通；M4 从 1M mid-training 起贯穿到部署，约 24% 算力换训推一致",
              "INF.2.1 · INF.2.4 · INF.2.5 · INF.1.7")
T(60, y + 6, "前向 / 反向", 12, weight="bold")
ox, oy = 90, y + 30
f.rect(ox, oy + 30, 22, 70, *KIND["ffn"], 1.2)
T(ox + 11, oy + 22, "w", 12, "middle", "bold")
f.arrow(ox + 24, oy + 65, ox + 70, oy + 65)
f.rect(ox + 72, oy + 40, 90, 50, "#FFFFFF", ORANGE, 1.4, 6)
for i in range(5):
    f.path(f"M{ox + 82 + i * 14} {oy + 80 - i * 7} h14 v-7", ORANGE, 1.4)
T(ox + 117, oy + 104, "量化 → 反量化", 9.5, "middle", color=MUTED)
f.arrow(ox + 164, oy + 65, ox + 200, oy + 65)
f.rect(ox + 202, oy + 30, 22, 70, *KIND["attn"], 1.2)
T(ox + 213, oy + 22, "ŵ", 12, "middle", "bold")
f.arrow(ox + 226, oy + 65, ox + 262, oy + 65)
T(ox + 284, oy + 70, "loss", 12, "middle", "bold")
f.path(f"M{ox + 284} {oy + 80} V {oy + 130} H {ox + 11} V {oy + 104}", GREEN, 1.5, dash=True)
f.arrow(ox + 11, oy + 108, ox + 11, oy + 102, GREEN, 1.5)
T(ox + 150, oy + 146, "STE：∂L/∂w ≈ ∂L/∂ŵ（台阶处导数当 1）", 10.5, "middle", "bold", GREEN)
T(ox + 150, oy + 164, "M4 对反量化值求导，梯度对应真实量化前向", 10, "middle", color=MUTED)
# 起点时间轴
tx = 520
T(tx, y + 6, "从哪一步开始 QAT（M4 §1 算力比例换算）", 12, weight="bold")
stages = [("预训练", 76, "#E5E7EB", GRAY), ("1M mid-training", 3, "#FDEBD3", ORANGE), ("SFT", 0.0, "#FDEBD3", ORANGE),
          ("RL", 21, "#FDEBD3", ORANGE)]
xx = tx
for nm, v, fill, stc in stages:
    ww = max(v, 2) / 100 * 600
    f.rect(xx, y + 30, ww, 26, fill, stc, 1)
    if ww > 40:
        T(xx + ww / 2, y + 48, nm, 10.5, "middle", "bold", stc)
    xx += ww
f.rect(xx + 6, y + 30, 26, 26, "#DFF3E4", GREEN, 1)
T(xx + 19, y + 48, "部署", 9, "middle", "bold", GREEN)
T(tx + 0.76 * 600, y + 74, "↑ M4 QAT 起点：覆盖约 24%", 10.5, "start", "bold", ORANGE)
for k, (nm, at, col, note) in enumerate([("PTQ", 1.0, RED, "部署时才第一次见量化"), ("晚 QAT（末期短训）", 0.95, ORANGE, "LLM-QAT、EfficientQAT"),
                                         ("M4：mid-training 起", 0.76, GREEN, "训练 / rollout / 部署同方案"), ("从头 QAT / 三值", 0.0, PURPLE, "代价最高")]):
    yy = y + 92 + k * 22
    T(tx + 150, yy + 12, nm, 10.5, "end", "bold", col)
    f.rect(tx + 158 + at * 300, yy + 2, (1 - at) * 300 + 2, 12, col, "none", 0, 2, op=0.85)
    T(tx + 470, yy + 12, note, 9.5, color=MUTED)
# 注意力 QAT
ay = y + 208
dashed_h(ay - 6)
T(60, ay + 12, "注意力也按部署精度训：风险不在 GEMM，而在 softmax 概率和选块", 12, weight="bold")
f.chain(60, ay + 24, ["qkv FP8 E4M3（无块缩放，靠 QK-Norm 限幅）", "indexer q/k 块缩放 FP4 → 反量化 → BF16 打分",
                      "dV 反向复现前向 P 的缩放与 FP8 舍入"], PURPLE, gap=18, size=10.5)
# 评测与救场
vy = ay + 70
T(60, vy + 12, "放行别看 PPL：同一个 4-bit 推理模型（示意形状，数字为材料）", 12, weight="bold")
for k, (nm, v, col, lab) in enumerate([("WikiText PPL", 0.08, GREEN, "+0.08，看着无损"), ("数学/代码 Pass@1", 10, RED, "−10 分")]):
    yy = vy + 26 + k * 26
    T(200, yy + 13, nm, 10.5, "end", "bold")
    f.rect(208, yy, max(v / 10 * 260, 3), 16, col, "none", 0, 3)
    T(214 + max(v / 10 * 260, 3), yy + 13, lab, 10.5, "start", "bold", col)
T(60, vy + 96, "长 CoT 误差雪崩：每步 0.5% logits 误差在上千 token 里级联；校准集换成同分布 CoT", 10.5, color=DARK)
qx_ = 640
T(qx_, vy + 12, "掉点 > 2 分 → QAT-OPD 救场", 11.5, "start", "bold", GREEN)
f.chain(qx_, vy + 24, ["BF16 原模型当老师", "量化模型自己生成 CoT", "Reverse-KL 50–300 步"], GREEN, gap=14, size=10)
T(qx_, vy + 70, "D_{KL}(p_{quant} ‖ p_{fp})：捞回 80%–95% 掉点", 11, "start", "bold", GREEN)
T(qx_, vy + 88, "课内：Qwen2.5-0.5B MXFP4 跑 8 步（LoRA r=16）就回升", 10, color=MUTED)
T(qx_, vy + 104, "✗ 不要用静态 CE 硬训量化权重", 10, "start", "bold", RED)
y = y0 + H_ + 20

# ================= ⑥ 剪枝 =================
H_ = 440
y0 = y
y = f.section(y, H_, "⑥ 剪枝：Wanda 用 |W|·‖X‖ 选，同样剪一半丢的输出少 55%；只有 2:4 和结构化剪枝真能变快",
              "INF.3.1 · INF.3.2 · INF.3.3 · INF.3.4 · INF.3.5")
Wr = np.array([0.9, -0.2, 0.5, 0.1, -0.7, 0.3, 0.05, -0.4])
Xn = np.array([0.5, 8.0, 1.0, 7.0, 0.4, 1.0, 12.0, 1.0])
score = np.abs(Wr) * Xn
keep_mag = set(np.argsort(-np.abs(Wr))[:4].tolist())
keep_w = set(np.argsort(-score)[:4].tolist())
lost = lambda keep: float(sum(abs(Wr[j]) * Xn[j] for j in range(8) if j not in keep))
T(60, y + 6, "一行 8 个权重剪 50%（玩具数；‖X_{j}‖ = 该输入通道的激活范数）", 12, weight="bold")
CX, cw = 200, 52
T(CX - 10, y + 46, "W", 11.5, "end", "bold")
rowcells(CX, y + 28, list(Wr), "ffn", cw)
T(CX - 10, y + 80, "‖X‖", 11.5, "end", "bold")
rowcells(CX, y + 62, list(Xn), "emb", cw)
for k, (nm, keep, col, ok) in enumerate([("按 |W| 剪", keep_mag, RED, False), ("Wanda |W|·‖X‖", keep_w, GREEN, True)]):
    yy = y + 104 + k * 40
    T(CX - 10, yy + 20, nm, 11, "end", "bold", col)
    for j in range(8):
        kept = j in keep
        f.rect(CX + j * cw, yy + 2, cw, 30, "#DFF3E4" if kept else "#F3F4F6", col if kept else "#C3C9D3", 1.2 if kept else 0.6)
        T(CX + j * cw + cw / 2, yy + 22, f"{Wr[j]:g}" if kept else "✗", 10.5, "middle", "bold", INK if kept else "#9AA3B2")
    T(CX + 8 * cw + 12, yy + 22, f"丢掉的 Σ|w·x| = {lost(keep):.2f}", 11, "start", "bold", col)
T(CX + 8 * cw + 12, y + 74, "Wanda 分数", 10, "start", "bold", GREEN)
T(CX + 8 * cw + 12, y + 90, " ".join(f"{v:.2f}" for v in score[:4]), 9.5, "start", color=MUTED)
T(CX + 8 * cw + 12, y + 102, " ".join(f"{v:.2f}" for v in score[4:]), 9.5, "start", color=MUTED)
T(60, y + 196, "SparseGPT 还用二阶信息重建剩余权重（175B 单卡数小时剪到 50%）；Wanda 不更新权重、快数百倍", 10.5, color=DARK)
# 2:4 与速度
sy = y + 220
dashed_h(sy - 6)
T(60, sy + 12, "同一行做 2:4：每 4 个里留 2 个 + 2 bit 位置元数据", 12, weight="bold")
keep24 = set()
for g in range(2):
    idx = list(range(g * 4, g * 4 + 4))
    keep24 |= set(sorted(idx, key=lambda j: -score[j])[:2])
for j in range(8):
    kept = j in keep24
    f.rect(CX + j * cw + (10 if j >= 4 else 0), sy + 26, cw, 28, "#DCEBFA" if kept else "#F3F4F6", BLUE if kept else "#C3C9D3", 1.2 if kept else 0.6)
    T(CX + j * cw + (10 if j >= 4 else 0) + cw / 2, sy + 45, f"{Wr[j]:g}" if kept else "0", 10.5, "middle", "bold", INK if kept else "#9AA3B2")
T(CX + 8 * cw + 22, sy + 45, f"丢 {lost(keep24):.2f}（比任意 50% 多一点约束）", 10.5, "start", "bold", BLUE)
for k, (nm, v, col, note) in enumerate([("非结构化 50%", 1.0, RED, "GPU 几乎不加速：剪一半 ≠ 快一倍"), ("2:4 半结构化", 2.0, BLUE, "Sparse Tensor Core 理论 ≤ 2×，端到端常更低"),
                                        ("结构化（删头 / 通道 / 专家）", 2.0, GREEN, "任何引擎都快；掉点大，要蒸馏补")]):
    yy = sy + 70 + k * 24
    T(260, yy + 13, nm, 10.5, "end", "bold", col)
    f.rect(268, yy, v / 2 * 160, 16, col, "none", 0, 3, op=0.85)
    T(274 + v / 2 * 160, yy + 13, f"GEMM ≤ {v:g}×" if k else "≈ 1×", 10.5, "start", "bold", col)
    T(520, yy + 13, note, 10, color=MUTED)
rx = 860
T(rx, sy + 74, "Minitron 宽度剪枝 + logit 蒸馏", 10.5, "start", "bold", GREEN)
T(rx, sy + 92, "8B → 4B，token 比从头训少约 40×", 10.5, color=GREEN)
T(rx, sy + 116, "不删参数的两条路：", 10.5, "start", "bold")
T(rx, sy + 134, "激活稀疏：热神经元放 GPU、冷的放 CPU", 10, color=MUTED)
T(rx, sy + 150, "低秩：W ≈ UV，按激活统计截奇异值", 10, color=MUTED)
y = y0 + H_ + 20

y = lineage_panel(f, y, "INF1", "⑦")
finish(f, y, "INF1",
       f"账本：x = (0.4, −0.6, 0.2, 8.0) 的 INT4 MSE {mse0:.3f} → 旋转后 0.04 · GPTQ 玩具 eᵀHe {e_rtn:.4f} → {e_g:.4f} · KIVI 2-bit 显存 ↓ 2.6× · "
       f"M4 2.74T 参数 98% FP4，权重约 {P:.2f} → {ex_b + ot_b:.2f} TB（估算）· 融合 FP4 流量 ↓ 2.56× · QAT 覆盖约 24% 算力 · "
       "PPL +0.08 vs Pass@1 −10 · QAT-OPD 50–300 步捞回 80%–95% · Wanda 玩具丢失 3.20 → 1.43 · 2:4 ≤ 2× · Minitron 少 40× token")

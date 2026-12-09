"""PT2 预训练工程：低精度、稳定性、Mid-training 与持续学习（PT.4–PT.7）。
数字来自 map.json；FP8 / FP4 / 累加误差 / 随机舍入的玩具数值用 ml_dtypes / numpy 现算，图上标“本例算得 / 模拟 / 示意”。"""
import math
import sys
from pathlib import Path

import ml_dtypes as md
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, Fig, finish, lineage_panel, start, system_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
f, y = start("PT2", "贯穿例子：一个 7B 模型从 24K 预训练走到 1M mid-training 再做垂直续训，盯住其中一个权重 w = 1.0 和一块激活")
y = system_panel(f, y, "PT2")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, kind="gray", col=INK, size=11, hot=False, weight="bold"):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, RED if hot else st, 1.6 if hot else 1, 4)
    f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", weight, col, halo=False)
    return x + w


# ================= ② 16 位训练 =================
H2 = 530
y0 = y
c = f.section(y, H2, "② 16 位训练：BF16 指数和 FP32 一样宽、免缩放；但 1.0 附近一格 2^{-7}，小更新要靠 FP32 主权重",
              "PT.4.1 · PT.4.2 · PT.4.5")
H(60, c + 8, "三种格式的位：指数位定范围，尾数位定步长")
fmts = [("FP32", 8, 23, "范围 1e-38 ~ 3e38 · 一格 2^{-23}"), ("FP16", 5, 10, "最小 6e-8 · 最大 65,504 · 一格 2^{-10}"),
        ("BF16", 8, 7, "范围同 FP32 · 1.0 附近一格 2^{-7}")]
for k, (nm, e, m, note) in enumerate(fmts):
    yy = c + 26 + k * 30
    H(98, yy + 13, nm, INK, 12, "end")
    x = 106
    for b in range(1 + e + m):
        col = "#4B5563" if b == 0 else (ORANGE if b <= e else BLUE)
        f.rect(x, yy, 7, 18, col, "#FFFFFF", 0.6, 0, op=0.85 if b else 1)
        x += 7
    N(x + 8, yy + 13, note, INK if nm == "BF16" else MUTED, 10.5, weight="bold" if nm == "BF16" else "normal")
for k, (lab, col) in enumerate([("符号", "#4B5563"), ("指数", ORANGE), ("尾数", BLUE)]):
    f.rect(106 + k * 70, c + 122, 12, 10, col, "none", 0, 2)
    N(122 + k * 70, c + 131, lab, col, 10.5)

H(60, c + 170, "FP16 要损失缩放：梯度 1e-8 比 FP16 最小值还小")
ry = c + 184
cell(60, ry, 92, 26, "g = 1e-8", "emb")
f.arrow(154, ry + 13, 214, ry + 13, RED, 1.3, "存成 FP16", 10)
cell(218, ry, 46, 26, "0", "gray", RED, hot=True)
f.verdict(274, ry + 18, False, "下溢：梯度消失，这一步白算", 11)
ry2 = ry + 44
cell(60, ry2, 92, 26, "loss × S", "attn")
f.arrow(154, ry2 + 13, 214, ry2 + 13, INK, 1.3, "反向", 10)
cell(218, ry2, 104, 26, "S·g = 6.55e-4", "attn")
f.arrow(324, ry2 + 13, 392, ry2 + 13, GREEN, 1.3, "FP32 里 ÷S", 10)
cell(396, ry2, 66, 26, "1e-8", "idx", GREEN)
f.verdict(472, ry2 + 18, True, "保住", 11)
N(60, ry2 + 46, "S = 2^{16} = 65,536（示意）；动态调 S：出现 inf → 减半并跳过这步，长期无溢出 → 加倍", MUTED, 10.5)
f.verdict(60, ry2 + 70, True, "BF16 最小 1e-38，1e-8 直接存得下 → 不用缩放，成为 LLM 默认格式", 11)

H(60, c + 350, "每参数 16 字节：7B 模型 → 112 GB（不含激活）")
parts = [(2, "#8A94A6", "权重 2"), (2, ORANGE, "梯度 2"), (4, PURPLE, "FP32 主权重 4"), (8, RED, "Adam m、v 8")]
f.stacked(60, c + 364, 480, 30, parts, show_pct=False)
N(60, c + 414, "BF16 权重 + BF16 梯度 + FP32 主权重 + FP32 Adam 两动量", MUTED, 10.5)

# 右：w = 1.0 的一步更新
RX = 610
f.line(RX - 22, c + 4, RX - 22, H2 + y0 - 16, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "盯住 w = 1.0：一步更新 Δ = lr·g = 2e-6 × 0.05 = 1e-7（DPO/RL 常见）")
NL, NW, lo, hi = c + 62, 520, 0.9921875, 1.015625
xs = lambda v: RX + 10 + NW * (v - lo) / (hi - lo)  # noqa: E731
f.rect(xs(1.0), NL - 12, xs(1.0 + 2 ** -8) - xs(1.0), 24, "#FDE2E1", "none", 0, 0)
f.line(RX + 10, NL, RX + 10 + NW, NL, GRAY)
for t in [0.9921875, 0.99609375, 1.0, 1.0078125, 1.015625]:
    f.line(xs(t), NL - 6, xs(t), NL + 6, GRAY)
    N(xs(t), NL + 20, f"{t:.4f}".rstrip("0").rstrip("."), MUTED, 9.5, "middle")
f.dot(xs(1.0), NL, 4.5, INK, INK)
N(xs(1.0) + 4, NL - 18, "半格 0.0039 内都舍回 1.0", RED, 10.5, weight="bold")
N(xs(1.0078125) + 6, NL - 18, "下一格 1.0078", MUTED, 10.5)
N(RX + 10, NL + 40, "Δ = 1e-7 只有半格的 1/39,000 → 在这把尺子上看不见", RED, 11, weight="bold")

rows = [("纯 BF16 原地更新", "gray", ["1.0", "+1e-7", "1.0"], False, "100% 被舍成 0：loss 纹丝不动、不报错"),
        ("FP32 主权重", "purple", ["1.0", "+1e-7", "1.0000001"], True, "更新全保住，代价每参数多 4 字节"),
        ("BF16 + 随机舍入", "idx", ["1.0", "以 0.0013% 概率", "1.0078"], True, "期望无偏，不存 FP32 副本，单步噪声大")]
for k, (nm, kind, seq, ok, v) in enumerate(rows):
    yy = c + 130 + k * 56
    H(RX, yy + 4, nm, INK, 12)
    x = RX
    cell(x, yy + 12, 44, 24, seq[0], "gray")
    f.arrow(x + 46, yy + 24, x + 132, yy + 24, GREEN if ok else RED, 1.3, seq[1], 10)
    cell(x + 136, yy + 12, 80 if k != 0 else 44, 24, seq[2], kind, RED if not ok else INK, hot=not ok)
    f.verdict(RX + 232, yy + 29, ok, v, 11)
sr_p = 1e-7 / 2 ** -7
jumps = 4096 * 200 * sr_p
N(RX, c + 310, f"随机舍入 4,096 个参数 × 200 步：约 {jumps:.0f} 个参数各跳一格 → 平均 +{jumps * 2 ** -7 / 4096:.1e} = 200 × 1e-7（期望算得）",
  GREEN, 10.5, weight="bold")

H(RX, c + 350, "优化器内部也怕低精度：Adam 的 ε 吃掉小梯度")
gs = [1e-4, 1e-7, 1e-8, 1e-9]
ratio = [g / (g + 1e-8) for g in gs]
f.bars(RX + 8, c + 366, ratio, labels=["g=1e-4", "1e-7", "1e-8", "1e-9"], bw=34, gap=16, hmax=62, color=BLUE,
       fmt="{:.2f}", hot={2, 3})
N(RX, c + 456, "m/(√v+ε) 相对应有步长（稳态 m=g、v=g²，ε=1e-8，算得）", MUTED, 10)
VX = RX + 230
f.verdict(VX, c + 380, True, "Adam-atan2：atan2(m, √v) 去掉 ε", 11)
f.verdict(VX, c + 404, True, "Muon NS：BF16 误差 ×2×10^{5} → 改 TF32", 11)
f.verdict(VX, c + 428, True, "状态存 FP32 或按块量化（8-bit Adam 省约 75%）", 11)
y = y0 + H2 + 20

# ================= ③ FP8 / FP4 =================
H3 = 575
y0 = y
c = f.section(y, H3, "③ FP8 / FP4：缩放因子按小块算，一个离群值只毁掉自己那一块；累加每 128 个交给 FP32", "PT.4.3 · PT.4.4")
e4 = md.float8_e4m3fn
b1 = np.array([0.012, -0.034, 0.021, 0.047, -0.008, 0.029, -0.015, 0.038])
b2 = np.array([0.9, -1.4, 0.6, 2000.0, -0.7, 1.1, 0.3, -0.5])
xv = np.concatenate([b1, b2])


def q8(v, s):
    return (v / s).astype(e4).astype(np.float64) * s


qt = q8(xv, np.abs(xv).max() / 448)
qb = np.concatenate([q8(b1, np.abs(b1).max() / 448), q8(b2, np.abs(b2).max() / 448)])
ret, reb = np.abs(qt[:8] - b1) / np.abs(b1), np.abs(qb[:8] - b1) / np.abs(b1)


def fmt8(v):
    return f"{v:,.0f}" if abs(v) >= 100 else (f"{v:.3f}" if abs(v) >= 0.1 else f"{v:.4f}")


CX, CW = 176, 52
H(60, c + 8, "一块激活 16 个值（每 8 个代表一个 1×128 tile），E4M3 最大 448：s = 块内最大值 / 448")
f.rect(CX - 2, c + 20, 8 * CW + 2, 14, KIND["idx"][0], "none", 0, 3)
N(CX + 4 * CW, c + 31, "块 1：都是小值", GREEN, 10.5, "middle", "bold")
f.rect(CX + 8 * CW, c + 20, 8 * CW, 14, KIND["attn"][0], "none", 0, 3)
N(CX + 12 * CW, c + 31, "块 2：含离群值 2,000（massive activation）", ORANGE, 10.5, "middle", "bold")
rws = [("原值", xv, set(), ""), ("整张量一个 s = 4.46", qt, {i for i in range(8) if ret[i] > 0.08}, f"块 1 误差 {ret.mean() * 100:.1f}%"),
       ("每块一个 s", qb, {i for i in range(8) if reb[i] > 0.08}, f"块 1 误差 {reb.mean() * 100:.1f}%")]
for k, (nm, vals, hot, note) in enumerate(rws):
    yy = c + 40 + k * 34
    H(CX - 8, yy + 17, nm, INK if k != 1 else RED, 11.5, "end")
    for i, v in enumerate(vals):
        kind = "emb" if k == 0 else ("gray" if k == 1 else "idx")
        cell(CX + i * CW, yy, CW - 3, 24, fmt8(v), kind, RED if i in hot else INK, 9.5, hot=i in hot)
    if note:
        N(CX + 16 * CW + 6, yy + 17, note, RED if k == 1 else GREEN, 11, weight="bold")
N(CX, c + 158, "红框 = 相对误差 > 8%：s 被 2,000 撑大，小值掉进次正规区只剩 1–2 位有效数（ml_dtypes 算得）", MUTED, 10.5)

# 累加
ay = c + 200
f.line(48, ay - 18, 1152, ay - 18, "#D5DAE1", 1, dash=True)
H(60, ay, "累加：FP8 Tensor Core 累加器只有约 14 位，K = 4,096 的点积每 128 个提升一次")
for i in range(32):
    f.rect(60 + i * 15, ay + 16, 13, 22, KIND["ffn"][0], BLUE, 0.8, 2)
N(548, ay + 31, "32 段 × 128", BLUE, 10.5)
N(548, ay + 83, "每段先在 TC 内累加", BLUE, 10)
for i in range(0, 32, 4):
    f.line(66 + i * 15, ay + 40, 300, ay + 70, BLUE, 0.6)
f.rect(60, ay + 70, 480, 18, KIND["purple"][0], PURPLE, 1.2, 3)
N(300, ay + 83, "FP32 累加器（CUDA core）", PURPLE, 10.5, "middle", "bold")


def rnd(x, bits):
    m, e = np.frexp(x)
    return np.ldexp(np.round(m * 2 ** bits) / 2 ** bits, e)


rng = np.random.default_rng(0)
e_full, e_chunk = [], []
for _ in range(30):
    a = rng.uniform(0.5, 1.5, 4096)
    ex, acc = a.sum(), 0.0
    for v in a:
        acc = rnd(acc + v, 13)
    e_full.append(abs(acc - ex) / ex)
    tot = 0.0
    for ci in range(32):
        acc = 0.0
        for v in a[ci * 128:(ci + 1) * 128]:
            acc = rnd(acc + v, 13)
        tot += acc
    e_chunk.append(abs(tot - ex) / ex)
ef, ec = float(np.mean(e_full)) * 100, float(np.mean(e_chunk)) * 100
for k, (nm, v, col) in enumerate([("一直 14 位累加", ef, RED), ("每 128 个提升 FP32", ec, GREEN)]):
    yy = ay + 104 + k * 26
    N(196, yy + 13, nm, INK, 11, "end")
    f.rect(204, yy, max(v / ef * 260, 2), 18, col, "none", 0, 3)
    N(210 + max(v / ef * 260, 2), yy + 13, f"相对误差 {v:.4f}%", col, 11, weight="bold")
N(60, ay + 174, "模拟：4,096 个正数相加，累加器保留 14 位有效位", MUTED, 10)
f.verdict(60, ay + 198, True, "DeepSeek-V3：全 E4M3 + 1×128/128×128 块缩放 + 提升累加 → loss 误差 < 0.25%", 11)
f.chain(60, ay + 214, ["延迟缩放用历史 amax", "spike 时 s 滞后 → 溢出", "改当前 / 块缩放"], RED, 22, 10.5)
f.chain(60, ay + 246, ["FP8 约 200B token 后", "SwiGLU 离群值放大发散", "Smooth-SwiGLU"], DARK, 22, 10.5)
N(60, ay + 298, "格式：前向 E4M3（最大 448），梯度 E5M2（最大 57,344）；FP8 all-gather / dispatch 再省通信", MUTED, 10.5)

# FP4
FX = 640
f.line(FX - 24, ay - 6, FX - 24, y0 + H3 - 16, "#D5DAE1", 1, dash=True)
H(FX, ay, "FP4（E2M1）只有 8 个非负值，必须两级缩放")
gl, gw = FX + 10, 480
f.line(gl, ay + 34, gl + gw, ay + 34, GRAY)
for g in [0, 0.5, 1, 1.5, 2, 3, 4, 6]:
    gx = gl + gw * g / 6
    f.dot(gx, ay + 34, 4, BLUE, BLUE)
    N(gx, ay + 52, f"{g:g}", MUTED, 9.5, "middle")
blocks = [("MXFP4", 32, "E8M0（只能 2^{k}）", 4 + 8 / 32), ("NVFP4", 16, "E4M3 + 张量级 FP32", 4 + 8 / 16)]
for k, (nm, n, sc, bits) in enumerate(blocks):
    yy = ay + 72 + k * 40
    H(FX + 50, yy + 15, nm, INK, 12, "end")
    for i in range(n):
        f.rect(FX + 58 + i * 7, yy + 2, 6, 18, KIND["ffn"][0], BLUE, 0.6, 1)
    sx = FX + 58 + n * 7 + 6
    cell(sx, yy, 118 if k else 100, 22, sc, "attn", INK, 9.5)
    N(sx + (124 if k else 106), yy + 15, f"每 {n} 个 → {bits:g} 位/元素", MUTED, 10)
grid = np.array([0, 0.5, 1, 1.5, 2, 3, 4, 6])


def e2m1(v):
    a = np.abs(v)
    return np.sign(v) * grid[np.abs(a[:, None] - grid[None, :]).argmin(1)]


v16 = np.array([3.27, -4.09, 0.67, -0.91, -0.72, -0.34, -3.23, -0.37, -1.38, 5.32, 0.36, -0.56, -0.45, -1.07, -1.69, -0.63])
amax = np.abs(v16).max()
smx = 2.0 ** (np.floor(np.log2(amax)) - 2)
snv = float(np.array(amax / 6).astype(md.float8_e4m3fn))
rm = lambda q: np.sqrt(np.mean((q - v16) ** 2)) / np.sqrt(np.mean(v16 ** 2)) * 100  # noqa: E731
emx, env = rm(e2m1(np.clip(v16 / smx, -6, 6)) * smx), rm(e2m1(np.clip(v16 / snv, -6, 6)) * snv)
N(FX, ay + 168, f"同一块 16 个值（最大 {amax:g}）：MX 只能取 s = {smx:g}，误差 {emx:.1f}%；NV 取 s = {snv:g}，误差 {env:.1f}%（算得）",
  INK, 10.5, weight="bold")
f.chain(FX, ay + 184, ["随机 Hadamard 打散离群值", "梯度随机舍入", "少数层留 BF16"], GREEN, 20, 10.5)
f.verdict(FX, ay + 232, True, "NVIDIA NVFP4：12B 模型 10T token，loss 接近 FP8 基线", 11)
f.verdict(FX, ay + 256, True, "M4：routed expert FP4 QAT，1M 阶段起，一维块、不用 Hadamard", 11)
N(FX, ay + 280, "attention 投影与 shared expert 用 FP8；反向用反量化后的操作数做 BF16 GEMM", MUTED, 10.5)
y = y0 + H3 + 20

# ================= ④ 稳定性 =================
H4 = 520
y0 = y
c = f.section(y, H4, "④ 稳定性：探针先报警，spike 来了回滚 + 跳 batch；裁剪、残差缩放初始化、wd 是预防", "PT.5.1 · PT.5.2 · PT.5.3 · PT.5.4")
LX0, LW = 100, 500
sx = lambda s: LX0 + LW * s / 1000  # noqa: E731
H(60, c + 8, "一次 loss spike 的前后（示意曲线）")
ly0, lh = c + 26, 120
f.line(LX0, ly0 + lh, LX0 + LW, ly0 + lh, GRAY)
f.line(LX0, ly0, LX0, ly0 + lh, GRAY)
N(LX0 - 6, ly0 + 12, "loss", INK, 11, "end", "bold")
ys = lambda v: ly0 + lh - (v - 1.8) / 4.2 * lh  # noqa: E731
pts = []
for s in range(0, 1001, 10):
    v = 3.6 * math.exp(-s / 260) + 2.0
    if 700 <= s <= 760:
        v += 2.2 * math.exp(-((s - 720) / 14) ** 2)
    pts.append((sx(s), ys(v)))
poly(pts, INK, 1.6)
rp = [(sx(s), ys(3.6 * math.exp(-s / 260) + 1.97)) for s in range(600, 1001, 10)]
poly(rp, GREEN, 1.6, dash=True)
f.curve(sx(720), ys(4.2), sx(610), ys(2.25), bend=40, color=RED, sw=1.4)
N(sx(668), ys(4.6), "回滚约 100 步", RED, 10.5, "middle", "bold")
N(sx(920), ys(2.3) - 8, "跳过数据后平稳", GREEN, 10.5, "middle", "bold")
# max logit
gy0, gh = ly0 + lh + 26, 80
f.line(LX0, gy0 + gh, LX0 + LW, gy0 + gh, GRAY)
f.line(LX0, gy0, LX0, gy0 + gh, GRAY)
N(LX0 - 6, gy0 + 12, "max logit", ORANGE, 11, "end", "bold")
lg = lambda v: gy0 + gh - v / 160 * gh  # noqa: E731
lp = [(sx(s), lg(30 + 75 * (s / 700) ** 3 if s <= 720 else 110 - (s - 720) * 0.05)) for s in range(0, 761, 10)]
poly(lp, ORANGE, 1.6)
f.line(LX0, lg(100), LX0 + LW, lg(100), RED, 1, dash=True)
N(LX0 + LW + 4, lg(100) + 4, "100", RED, 10)
cross = next(s for s in range(0, 761, 10) if 30 + 75 * (s / 700) ** 3 >= 100)
f.line(sx(cross), gy0, sx(cross), ly0 + lh, RED, 0.8, dash=True)
N(sx(cross) - 6, gy0 + 14, "破百 = 最早先兆", RED, 10.5, "end", "bold")
# batch strip
by = gy0 + gh + 14
for i in range(40):
    s0 = i * 25
    bad = 620 <= s0 < 760
    f.rect(sx(s0), by, LW / 40 - 1, 12, "#FDE2E1" if bad else "#EEF1F5", RED if bad else "#C3C9D3", 0.6)
N(sx(690), by + 28, "重启后跳过约 200–500 个 batch（PaLM）", RED, 10.5, "middle", "bold")
N(LX0, by + 48, "spike 消失 → 是“这批数据 × 这时的参数”的交互；OPT-175B 日志里有数十次回滚", MUTED, 10.5)
f.verdict(60, by + 74, False, "续训只加载权重、不恢复优化器状态和 lr 步数 → 立刻尖锐 spike", 11)
f.verdict(60, by + 98, True, "预防派：QK-Norm + z-loss + MuonClip → Kimi K2 15.5T token 零 spike", 11)

RX = 660
f.line(RX - 22, c + 4, RX - 22, y0 + H4 - 16, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "全局范数裁剪 c = 1.0：‖g‖ = 4 → 整体 ×0.25")
f.vec(RX + 40, c + 22, [2.4, -3.2], kind="attn", cell=40, name="g")
f.arrow(RX + 126, c + 42, RX + 206, c + 42, GREEN, 1.4, "×min(1, c/‖g‖)", 10)
f.vec(RX + 212, c + 22, [0.6, -0.8], kind="idx", cell=40)
N(RX + 302, c + 38, "方向不变只缩长度", GREEN, 10.5, weight="bold")
N(RX + 302, c + 56, "RL 长 CoT 压到 0.5", MUTED, 10.5)

H(RX, c + 100, "初始化：残差输出投影 std 再 ÷√(2L)，L = 32")
cell(RX, c + 112, 92, 24, "std 0.02", "gray")
f.arrow(RX + 94, c + 124, RX + 154, c + 124, INK, 1.3, "÷√64", 10)
cell(RX + 158, c + 112, 92, 24, "0.0025", "idx", GREEN)
for k, (nm, v, col) in enumerate([("不缩放", 1 + 64, RED), ("缩放后", 1 + 1, GREEN)]):
    yy = c + 150 + k * 24
    N(RX + 312, yy + 13, nm, INK, 10.5, "end")
    f.rect(RX + 318, yy, v / 65 * 140, 16, col, "none", 0, 3)
    N(RX + 324 + v / 65 * 140, yy + 13, f"{v}", col, 10.5, weight="bold")
N(RX + 270, c + 128, "64 个分支累加后残差流方差", MUTED, 10)
N(RX + 270, c + 214, "（示意：每个分支按 1 份方差计）", MUTED, 10)
f.verdict(RX, c + 230, True, "新 token 用旧 embedding 均值初始化，免前 50 步梯度爆炸", 10.5)

H(RX, c + 264, "逐层 update RMS 探针：目标 0.2 ± 0.02（M4 判据，数值示意）")
rms = [0.13, 0.16] + [0.2 + 0.015 * math.sin(i * 1.7) for i in range(28)] + [0.15, 0.12]
for i, v in enumerate(rms):
    bad = abs(v - 0.2) > 0.02
    hgt = v / 0.24 * 50
    f.rect(RX + i * 14, c + 330 - hgt, 11, hgt, RED if bad else BLUE, "none", 0, 1)
f.line(RX - 2, c + 330 - 0.2 / 0.24 * 50, RX + 32 * 14, c + 330 - 0.2 / 0.24 * 50, GREEN, 1, dash=True)
N(RX, c + 346, "首尾层偏低（红）→ 定位到具体层，不只看 loss", RED, 10.5, weight="bold")
H(RX, c + 380, "其他探针与预防")
f.verdict(RX, c + 404, True, "wd 0.1 只加 2D 矩阵；1D Norm/bias/emb 设 0", 11)
f.verdict(RX, c + 428, True, "裁剪触发率持续升高 = 快发散了", 11)
f.verdict(RX, c + 452, True, "少数维度激活比中位数大 4–5 个数量级（Sun 2024）", 11)
y = y0 + H4 + 20

# ================= ⑤ Mid-training =================
H5 = 545
y0 = y
c = f.section(y, H5, "⑤ Mid-training：24K 预训练后分三段扩到 1M、同时引入轨迹；每段重置优化器，缩放比总相对 24K",
              "PT.6.1 · PT.6.2 · PT.6.3 · PT.6.4")
stages = [("预训练", 24, 150, "24K"), ("Stage 1", 192, 270, "192K"), ("Stage 2", 1024, 240, "1M"), ("Stage 3", 1024, 240, "1M")]
TX0 = 150
xs_ = [TX0]
for _, _, w, _ in stages:
    xs_.append(xs_[-1] + w)
N(TX0 - 10, c + 62, "上下文", INK, 11, "end", "bold")
N(TX0 - 10, c + 112, "学习率", INK, 11, "end", "bold")
N(TX0 - 10, c + 160, "数据（示意）", INK, 11, "end", "bold")
for k, (nm, L, w, lab) in enumerate(stages):
    x0 = xs_[k]
    H(x0 + w / 2, c + 6, nm, color("PT.6"), 12, "middle")
    hh = 9 * math.log2(L / 4) if L else 0
    f.rect(x0 + 20, c + 76 - hh * 0.55, w - 40, hh * 0.55, KIND["attn"][0], ORANGE, 1, 3)
    N(x0 + w / 2, c + 70 - hh * 0.55, lab, ORANGE, 10.5, "middle", "bold")
    if k:
        f.line(x0, c + 14, x0, c + 186, "#C3C9D3", 1, dash=True)
        N(x0 + 4, c + 92, "↺ 重置优化器", RED, 10, weight="bold")
    if k in (1, 2, 3):
        N(x0 + w - 6, c + 92, f"YaRN s = {L / 24:.2f}".replace(".00", ""), DARK, 10, "end", "bold")
lr0, lrh = c + 130, 32
lyv = lambda v: lr0 - v * lrh  # noqa: E731
p0 = [(xs_[0], lyv(0.9)), (xs_[1] - 30, lyv(0.9)), (xs_[1], lyv(0.25))]
p1 = [(xs_[1], lyv(0.25)), (xs_[1] + 30, lyv(0.8)), (xs_[2], lyv(0.35))]
p2 = [(xs_[2], lyv(0.35)), (xs_[3], lyv(0.35))]
p3 = [(xs_[3], lyv(0.0)), (xs_[3] + 16, lyv(0.6))] + [(xs_[3] + 16 + t * (224), lyv(0.6 * (0.5 + 0.5 * math.cos(math.pi * t)))) for t in np.linspace(0, 1, 20)]
for p in (p0, p1, p2, p3):
    poly(p, BLUE, 1.6)
N(xs_[1] + 140, lyv(0.8) - 2, "warmup → 线性衰减", BLUE, 10, "middle")
N(xs_[2] + 120, lyv(0.35) - 6, "恒定 = Stage 1 末值", BLUE, 10, "middle")
N(xs_[3] + 130, lyv(0.6) - 6, "短 warmup + cosine", BLUE, 10, "middle")
mixes = [[(100, "#9AA3B2", "自然数据")], [(70, "#9AA3B2", "自然（大头）"), (30, GREEN, "轨迹")],
         [(70, "#9AA3B2", "同配比"), (30, GREEN, "轨迹")], [(20, "#9AA3B2", ""), (80, GREEN, "ChatML 轨迹")]]
for k, mx in enumerate(mixes):
    f.stacked(xs_[k] + 14, c + 146, stages[k][2] - 28, 22, mx, show_pct=False)
N(xs_[2] + 120, c + 186, "只重调长度分布", MUTED, 10, "middle")
f.text(xs_[4] + 10, c + 160, "→ SFT / RL", 11.5, "start", "bold", MUTED)

# Llama 3 对照
ly = c + 214
H(60, ly + 14, "对照 Llama 3", INK, 11.5)
x = 150
for k, L in enumerate([8, 16, 32, 64, 96, 128]):
    w = 70
    hh = 9 * math.log2(L / 4) * 0.62
    f.rect(x + k * (w + 4), ly + 20 - hh, w, hh, KIND["ffn"][0], BLUE, 1, 2)
    N(x + k * (w + 4) + w / 2, ly + 16 - hh, f"{L}K", BLUE, 9.5, "middle")
N(x + 6 * 74 + 8, ly + 16, "8K → 128K 分 6 段、约 800B token，每段等短任务恢复、needle 满分再扩", BLUE, 10.5, weight="bold")
N(x + 6 * 74 + 8, ly + 34, "M4：3 段、跨度 42.7 倍，并把轨迹学习前移进扩长", DARK, 10.5, weight="bold")

# YaRN
yy = ly + 62
f.line(48, yy - 12, 1152, yy - 12, "#D5DAE1", 1, dash=True)
H(60, yy + 8, "YaRN 缩放：每段都从原始频率按总倍数缩一次")
ex_ = f.chain(60, yy + 22, ["24K", "× 42.67", "1M"], GREEN, 18, 11)
f.verdict(ex_ - 8, yy + 39, True, "s = 1M / 24K", 11)
ex_ = f.chain(60, yy + 58, ["24K", "× 8", "192K", "× 5.33", "1M"], RED, 18, 11)
f.verdict(ex_ - 8, yy + 75, False, "叠乘", 11)
N(60, yy + 96, "ramp 不满足结合律", RED, 10.5)
N(60, yy + 116, "叠乘在中频产生误差，课程算例最大相对误差约 10%", RED, 10.5, weight="bold")

# 长度桶
BX = 470
H(BX, yy + 8, "长度桶重采样：新解锁的长区间要拿到 token（示意）")
nb = np.array([1_000_000, 20_000, 500])
lb = np.array([8e3, 80e3, 400e3])
w_ = np.array([1, 2, 10])
nat, res = nb * lb / (nb * lb).sum(), w_ * nb * lb / (w_ * nb * lb).sum()
bcols = ["#9AA3B2", BLUE, ORANGE]
blab = ["≤24K", "24K–192K", "192K–1M"]
for k, (nm, sh) in enumerate([("自然分布", nat), ("桶权重 1 : 2 : 10", res)]):
    yb = yy + 24 + k * 32
    N(BX + 110, yb + 15, nm, INK, 10.5, "end")
    f.stacked(BX + 116, yb, 300, 22, [(float(s) * 100, bcols[i], f"{s * 100:.0f}%") for i, s in enumerate(sh)], show_pct=False)
for i, lab in enumerate(blab):
    f.rect(BX + 116 + i * 96, yy + 96, 10, 10, bcols[i], "none", 0, 2)
    N(BX + 130 + i * 96, yy + 105, lab, MUTED, 10)
N(BX, yy + 128, "share_b ∝ w_b · n_b · 平均长度_b；短桶仍保留，防短任务退化", MUTED, 10)

# 退火评估
AX = 930
H(AX, yy + 8, "退火实验估数据价值（Llama 3）")
f.bars(AX + 10, yy + 40, [24.0, 6.4], labels=["8B GSM8K", "8B MATH"], bw=44, gap=24, hmax=58, color=GREEN, fmt="+{:.1f}%")
f.line(AX + 146, yy + 98, AX + 190, yy + 98, GREEN, 1.6)
N(AX + 168, yy + 92, "≈ 0", GREEN, 9.5, "middle", "bold")
N(AX + 168, yy + 111, "405B", MUTED, 9.5, "middle")
N(AX + 10, yy + 128, "收益随规模递减；要对照“未退火 + 同 token 续训”", MUTED, 10)

dy = yy + 150
H(60, dy + 14, "M4 轨迹入混", INK, 11.5)
f.chain(150, dy, ["过滤 敏感/有毒/低质", "精确 + 模糊去重", "评测去污染", "轨迹/轮次精修（坏轮次 mask）", "按领域/harness 重平衡"],
        color("PT.6"), 18, 10.5)
y = y0 + H5 + 20

# ================= ⑥ 持续预训练 =================
H6 = 410
y0 = y
c = f.section(y, H6, "⑥ 持续预训练：学习率再升温再衰减 + 回放旧数据；扩语言先扩词表，新词向量取子词均值", "PT.7.1 · PT.7.4 · PT.7.5 · PT.7.6")
H(60, c + 8, "从已退火 checkpoint 续训，学习率怎么走")
lrs = [("小 lr 直接续训", [(0, 0.95), (0.45, 0.08), (1, 0.08)], False, "退火后 lr≈0，学不动新数据"),
       ("再升温 + 再衰减", [(0, 0.95), (0.45, 0.08), (0.55, 0.8), (1, 0.1)], True, "loss 先升，长期更好"),
       ("从 WSD 稳定期分叉", [(0, 0.95), (0.45, 0.95), (1, 0.1)], True, "免再升温，退火只做一次")]
for k, (nm, pts_, ok, v) in enumerate(lrs):
    yy = c + 24 + k * 50
    N(60, yy + 26, nm, INK, 11, weight="bold")
    gx, gw, gh = 180, 130, 34
    f.line(gx, yy + gh, gx + gw, yy + gh, "#C3C9D3")
    f.line(gx + gw * 0.45, yy, gx + gw * 0.45, yy + gh, "#C3C9D3", 0.8, dash=True)
    poly([(gx + gw * a, yy + gh - b * gh) for a, b in pts_], BLUE if ok else RED, 1.6)
    f.verdict(gx + gw + 10, yy + 24, ok, v, 10.5)
N(180, c + 186, "虚线 = 续训起点（示意）", MUTED, 10)
H(60, c + 214, "回放比例跟分布偏移走（Ibrahim 2024）")
for k, (nm, r) in enumerate([("弱偏移", 5), ("英 → 德", 25)]):
    yy = c + 228 + k * 28
    N(116, yy + 14, nm, INK, 10.5, "end")
    f.stacked(122, yy, 260, 20, [(100 - r, BLUE, f"新数据 {100 - r}%"), (r, GRAY, f"旧 {r}%")], show_pct=False)
f.verdict(60, c + 302, True, "405M、10B 上接近全量重训", 11)
f.chain(60, c + 316, ["warm-start 学不动", "θ←λθ+σε 缩小加噪", "找回可塑性"], PURPLE, 16, 10)

MX = 520
f.line(MX - 20, c + 4, MX - 20, y0 + H6 - 16, "#D5DAE1", 1, dash=True)
H(MX, c + 8, "领域 CPT：通用底座 + 大量领域语料")
models = [(MX, c + 30, "Llama 2", "gray"), (MX + 160, c + 30, "Code Llama", "ffn"), (MX + 160, c + 96, "Llemma", "purple"),
          (MX, c + 170, "DS-Coder-Base", "ffn"), (MX + 160, c + 170, "DeepSeekMath", "idx")]
for x, yy, nm, kind in models:
    cell(x, yy, 118, 28, nm, kind, INK, 11)
f.pipe(MX + 120, c + 44, 40, 6 + 2 * math.log2(500 / 50), BLUE)
N(MX + 60, c + 74, "+500B 代码", BLUE, 10, "middle", "bold")
f.arrow(MX + 219, c + 60, MX + 219, c + 94, PURPLE, 1.4)
N(MX + 226, c + 82, "Proof-Pile-2 55B", PURPLE, 10, weight="bold")
f.pipe(MX + 120, c + 184, 40, 6 + 2 * math.log2(500 / 50), GREEN)
N(MX + 140, c + 164, "+500B", GREEN, 10, "middle", "bold")
f.stacked(MX, c + 214, 278, 18, [(56, GREEN, "数学 56%"), (44, "#9AA3B2", "其他 44%")], show_pct=False)
f.verdict(MX, c + 254, True, "代码底座更利于数学（DeepSeekMath 7B）", 11)
f.verdict(MX, c + 278, True, "DAPT/TAPT：4 个领域 8 个任务全提升", 11)
N(MX, c + 302, "比从头训领域模型便宜，还留着通用能力", MUTED, 10.5)

VX = 850
f.line(VX - 20, c + 4, VX - 20, y0 + H6 - 16, "#D5DAE1", 1, dash=True)
H(VX, c + 8, "扩语言：LLaMA 词表 + 约 2 万中文 token")
emb = [[0.2, -0.4, 0.6, 0.0], [0.4, 0.0, 0.2, -0.2], [0.3, -0.2, 0.4, 0.2]]
N(VX, c + 32, "新词被旧词表切成 3 个子词（数值示意）", MUTED, 10.5)
for k, e in enumerate(emb):
    f.vec(VX + 40, c + 42 + k * 26, e, kind="gray", cell=26, name=f"e_{{{k + 1}}}")
mean = np.mean(emb, axis=0)
f.arrow(VX + 150, c + 80, VX + 186, c + 80, GREEN, 1.4, "均值", 10)
f.vec(VX + 190, c + 68, [round(float(v), 2) for v in mean], kind="idx", cell=26, vertical=False)
N(VX + 242, c + 110, "e_{new}", GREEN, 11, "middle", "bold")
f.verdict(VX, c + 148, False, "随机初始化：前 50 步梯度爆炸", 11)
f.verdict(VX, c + 172, True, "均值初始化：扩词表训练稳定", 11)
f.verdict(VX, c + 206, True, "中文序列明显变短，推理更快", 11)
N(VX, c + 236, "强语言偏移回放要更高（英→德约 25%）", MUTED, 10.5)
f.verdict(VX, c + 270, False, "LoRA 扩词表漏了 embed_tokens / lm_head", 11)
N(VX + 14, c + 290, "放进 modules_to_save，否则吐不出新 token", RED, 10.5)
y = y0 + H6 + 20

# ================= ⑦ 遗忘 =================
H7 = 410
y0 = y
c = f.section(y, H7, "⑦ 灾难性遗忘：SFT 给小概率词的梯度乘 1/p；回放 + KL 锚定防住，训坏了 OPD 几百步救回", "PT.7.2 · PT.7.3")
H(60, c + 8, "同一个 prompt 的下一词分布（垂直数据 < 5k 条，数值示意）")
cands = ["好的", "根据", "{", "我", "首先", "抱歉"]
dists = [("原 Instruct", [0.30, 0.22, 0.05, 0.18, 0.15, 0.10], GRAY),
         ("0% 回放 × 5 epoch", [0.02, 0.02, 0.92, 0.01, 0.02, 0.01], RED),
         ("25% 回放 + KL", [0.22, 0.20, 0.30, 0.12, 0.10, 0.06], GREEN)]
for k, (nm, d, col) in enumerate(dists):
    bx = 60 + k * 140
    N(bx + 60, c + 124, nm, col, 10.5, "middle", "bold")
    for i, p in enumerate(d):
        hh = p * 80
        f.rect(bx + i * 20, c + 108 - hh, 16, hh, col, "none", 0, 2)
    for i, t in enumerate(cands):
        if k == 0:
            pass
    f.line(bx - 2, c + 108, bx + 120, c + 108, "#C3C9D3")
N(60, c + 144, "候选：好的 / 根据 / { / 我 / 首先 / 抱歉 —— 只会吐 JSON 就是概率全挤到“{”", MUTED, 10.5)

H(60, c + 184, "为什么 SFT 忘得狠：梯度权重 = 1/p")
f.bars(70, c + 214, [math.log10(2), math.log10(20), math.log10(500)], labels=["p = 0.5", "p = 0.05", "p = 0.002"], bw=52, gap=34,
       hmax=70, color=RED, fmt="", hot=())
for k, v in enumerate([2, 20, 500]):
    N(70 + k * 86 + 26, c + 284 - math.log10(v) / math.log10(500) * 70 - 6, f"×{v}", RED, 11, "middle", "bold")
N(330, c + 244, "罕见 token 的梯度被放大 500 倍", RED, 11, weight="bold")
N(330, c + 264, "→ 撕碎通用表征（DFT 视角）", RED, 11)
N(330, c + 284, "−∇ln p = −(1/p)·∇p（柱高为对数）", MUTED, 10.5)

RX = 640
f.line(RX - 22, c + 4, RX - 22, y0 + H7 - 16, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "护栏集训前训后对比：业务涨、护栏掉 = 遗忘")
recipes = [(False, "0% 回放、5 epoch：训完只会吐 JSON"),
           (True, "20–30% 通用回放 + KL Anchor：业务涨，护栏基本不掉"),
           (True, "已训坏 → Reverse-KL OPD 约 300 步救回（不重训）"),
           (True, "二阶段退火：广度混训 → 黄金集 cooldown 占 10–20%"),
           (True, "LoRA 学得少也忘得少；on-policy RL 遗忘更少"),
           (False, "几十条样本微调就能显著削弱安全拒答")]
for k, (ok, s) in enumerate(recipes):
    f.verdict(RX, c + 36 + k * 26, ok, s, 11)
H(RX, c + 214, "OPD 急救怎么做")
f.chain(RX, c + 226, ["老师 = 原版 Instruct", "200–1000 条无标注 prompt", "学生自己采样"], BLUE, 16, 10.5)
f.chain(RX, c + 262, ["逐 token 反向 KL", "几百步", "通用能力回来、垂直涨点留住"], GREEN, 16, 10.5)
N(RX, c + 316, "L = L_{SFT} + β·KL(π_{θ} ‖ π_{ref})：学业务的同时别离原模型太远", MUTED, 10.5)
N(RX, c + 336, "Luo 2023：1B–7B 指令微调遗忘普遍，且随模型增大而加重", MUTED, 10.5)
y = y0 + H7 + 20

y = lineage_panel(f, y, "PT2", "⑧")
finish(f, y, "PT2", "账本：BF16 一格 2⁻⁷（1.0 附近）· Δ=1e-7 是半格的 1/39,000 · 每参数 16 B（7B→112 GB）· E4M3 最大 448 / E5M2 57,344 · "
       f"FP8 小值块误差 {ret.mean() * 100:.1f}% → {reb.mean() * 100:.1f}%（本例算得）· 累加误差 {ef:.3f}% → {ec:.4f}%（模拟）· MXFP4 4.25 / NVFP4 4.5 位 · "
       "24K→192K→1M，YaRN s=8 / 42.67 · Llama 3 6 段 800B · 退火 8B GSM8K +24.0% · 回放 5% / 25% · 1/p：p=0.002 → ×500；曲线、分布、长度桶为示意")

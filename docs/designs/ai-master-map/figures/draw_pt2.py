"""PT2 预训练工程：低精度、稳定性、Mid-training 与持续学习（PT.4–PT.7）。
数字来自 map.json；FP8 / FP4 / 累加误差 / 随机舍入的玩具数值用 ml_dtypes / numpy 现算，图上标“本例算得 / 模拟 / 示意”。"""
import math
import sys
from pathlib import Path

import ml_dtypes as md
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, Fig, finish, lineage_panel, start, wrap  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
f, y = start("PT2", "贯穿例子：一个 7B 模型从 24K 预训练走到 1M mid-training 再做垂直续训，盯住其中一个权重 w = 1.0 和一块激活")
y = graph_panel(
    f, y, "PT2", "① 图谱：数值精度出问题会变成稳定性问题；扩长与续训又各自引出 spike 与遗忘",
    lanes=[("预训练全程 · 数值精度", 0, 1), ("预训练全程 · 稳定性", 1, 2), ("预训练之后 · Mid-training", 2, 3),
           ("上线之后 · 持续学习", 3, 5)],
    pos={"PT.4.1": (0, 0), "PT.4.2": (0, 1), "PT.4.5": (0, 2), "PT.4.3": (0, 3), "PT.4.4": (0, 4),
         "PT.5.2": (1, 1), "PT.5.1": (1, 2), "PT.5.4": (1, 3), "PT.5.3": (1, 4),
         "PT.6.4": (2, 0), "PT.6.1": (2, 1), "PT.6.2": (2, 2), "PT.6.3": (2, 3),
         "PT.7.1": (3, 0), "PT.7.2": (3, 1), "PT.7.3": (3, 2), "PT.7.4": (4, 0), "PT.7.5": (4, 1), "PT.7.6": (4, 2)},
    edges=[("PT.4.1", "PT.4.2", "BF16 免缩放，小更新被吞", "cause"), ("PT.4.2", "PT.4.5", "优化器状态也要高精度", "evo"),
           ("PT.4.3", "PT.4.4", "8 位 → 4 位", "evo"), ("PT.4.3", "PT.5.4", "低精度放大离群值", "cause"),
           ("PT.5.4", "PT.5.1", "探针提前预警", "solve"), ("PT.5.3", "PT.5.4", "裁剪率当探针", "use"),
           ("PT.6.1", "PT.6.2", "主任务：扩长", "use"), ("PT.6.2", "PT.6.3", "换阶段怎么切", "use"),
           ("PT.6.4", "PT.6.1", "通用退火 → 定向", "evo"), ("PT.6.3", "PT.5.1", "不恢复优化器 → spike", "cause"),
           ("PT.6.2", "PT.7.2", "长文回放防遗忘", "solve"), ("PT.7.1", "PT.7.2", "续训带来遗忘", "cause"),
           ("PT.7.2", "PT.7.3", "回放 / KL / OPD", "solve"), ("PT.7.2", "PT.7.6", "持续学习两面", "pair"),
           ("PT.7.1", "PT.7.4", "领域续训", "use"), ("PT.7.1", "PT.7.5", "语言扩展", "use")],
    cols=5, rows=5, card_w=178, row_gap=66, ids="PT.4–PT.7 · 19 个知识点")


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

# ================= ⑤ Mid-training 训练流程 =================
H5 = 812
y0 = y
c = f.section(y, H5, "⑤ Mid-training 流程：24K 预训练后分三段扩到 1M，轨迹一路带进 SFT；每段重置优化器、重配长度桶",
              "PT.6.1 · PT.6.2 · PT.6.3")
CP = color("PT.6")
stg = [("预训练", "学知识", 24, 150), ("Stage 1", "扩到 192K + 大规模引入轨迹", 192, 250),
       ("Stage 2", "扩到 1M", 1024, 225), ("Stage 3", "ChatML 轨迹主导，过渡到 SFT", 1024, 250)]
TX0 = 172
xs_ = [TX0]
for s_ in stg:
    xs_.append(xs_[-1] + s_[3])
ROWS = [("目标", 34), ("上下文长度", 80), ("RoPE 缩放", 166), ("学习率", 222), ("数据配比（示意）", 296),
        ("长度桶采样（示意）", 346), ("优化器状态", 438), ("接下来", 476)]
for nm, dy in ROWS:
    N(TX0 - 12, c + dy + 14, nm, INK, 11, "end", "bold")
    f.line(60, c + dy - 6, xs_[-1] + 70, c + dy - 6, "#EEF0F3", 0.8)
for k, (nm, goal, L, w) in enumerate(stg):
    x0 = xs_[k]
    pts_ = [(x0 + 2, c), (x0 + w - 12, c), (x0 + w - 2, c + 16), (x0 + w - 12, c + 32), (x0 + 2, c + 32), (x0 + 12, c + 16)]
    f.out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts_)}" fill="{CP}" fill-opacity="{0.35 if k == 0 else 0.15 + 0.12 * k}" stroke="{CP}"/>')
    H(x0 + 18, c + 21, nm, INK, 11.5)
    for j, s_ in enumerate(wrap(goal, 10, w - 30, 2)):
        N(x0 + 14, c + 48 + j * 13, s_, INK, 10)
    # 上下文
    hh = 6 + 7.5 * math.log2(L / 24 * 8)
    f.rect(x0 + 16, c + 150 - hh, w - 34, hh, KIND["attn"][0], ORANGE, 1, 3)
    N(x0 + w / 2, c + 146 - hh, {24: "24K", 192: "192K", 1024: "1M（1,048,576）"}[L], ORANGE, 10.5, "middle", "bold")
    # RoPE
    if k == 0:
        N(x0 + 14, c + 182, "原始频率 θ_{i}", MUTED, 10)
    else:
        s_val = {192: 8, 1024: 1048576 / 24576}[L]
        N(x0 + 14, c + 180, f"YaRN s = {L if L < 1000 else '1M'}/24K = {s_val:.2f}".replace(".00", ""), DARK, 10.5, weight="bold")
        N(x0 + 14, c + 196, "从原始频率一次缩到位" if k < 3 else "沿用 Stage 2 的频率表", MUTED, 10)
    if k:
        f.line(x0, c - 2, x0, c + 520, "#C3C9D3", 1, dash=True)
        f.rect(x0 - 40, c + 432, 80, 20, "#FDE2E1", RED, 1, 10)
        N(x0, c + 446, "↺ 重置 m、v", RED, 10, "middle", "bold")
# 学习率曲线
lr0, lrh = c + 278, 44
lyv = lambda v: lr0 - v * lrh  # noqa: E731
segs = [[(xs_[0] + 4, lyv(0.9)), (xs_[1] - 34, lyv(0.9)), (xs_[1] - 4, lyv(0.2))],
        [(xs_[1] + 4, lyv(0.0)), (xs_[1] + 30, lyv(0.8)), (xs_[2] - 4, lyv(0.35))],
        [(xs_[2] + 4, lyv(0.35)), (xs_[3] - 4, lyv(0.35))],
        [(xs_[3] + 4, lyv(0.0)), (xs_[3] + 22, lyv(0.6))] + [(xs_[3] + 22 + t * (stg[3][3] - 28), lyv(0.6 * (0.5 + 0.5 * math.cos(math.pi * t)))) for t in np.linspace(0, 1, 24)]]
for p in segs:
    poly(p, BLUE, 1.8)
N(xs_[0] + 75, lyv(0.9) - 6, "WSD 末段退火", BLUE, 10, "middle")
N(xs_[1] + 130, lyv(0.8) - 4, "warmup → 线性衰减", BLUE, 10, "middle")
N(xs_[2] + 112, lyv(0.35) - 6, "恒定 = Stage 1 末值", BLUE, 10, "middle")
N(xs_[3] + 140, lyv(0.6) - 6, "短 warmup + cosine", BLUE, 10, "middle")
# 数据配比
mixes = [[(100, "#9AA3B2", "自然数据")], [(70, "#9AA3B2", "自然长文（大头）"), (30, GREEN, "轨迹")],
         [(70, "#9AA3B2", "配比不变"), (30, GREEN, "轨迹")], [(20, "#9AA3B2", ""), (80, GREEN, "ChatML 轨迹")]]
for k, mx in enumerate(mixes):
    f.stacked(xs_[k] + 14, c + 298, stg[k][3] - 30, 22, mx, show_pct=False)
# 长度桶：每段三个桶的 token 份额（示意，share ∝ w·n·ℓ）
nb = np.array([1_000_000, 20_000, 500])
lb = np.array([8e3, 80e3, 400e3])
wts = [None, np.array([1, 2, 0]), np.array([1, 2, 10]), np.array([1, 2, 10])]
bcols = ["#9AA3B2", BLUE, ORANGE]
for k, w_ in enumerate(wts):
    x0 = xs_[k] + 22
    sh = np.array([1.0, 0, 0]) if w_ is None else w_ * nb * lb / (w_ * nb * lb).sum()
    for i, v in enumerate(sh):
        hb = 56 * v
        f.rect(x0 + i * 38, c + 408 - hb, 28, max(hb, 0.6), bcols[i], "none", 0, 2)
        N(x0 + i * 38 + 14, c + 404 - hb, f"{v * 100:.0f}%", INK, 9.5, "middle", "bold")
        N(x0 + i * 38 + 14, c + 421, ["短", "中", "长"][i], MUTED, 9.5, "middle")
N(xs_[2] + 140, c + 364, "长桶权重 ×10：", ORANGE, 10, weight="bold")
N(xs_[2] + 140, c + 378, "自然分布里只占 3%", ORANGE, 10)
N(xs_[1] + 140, c + 364, "短 ≤24K · 中 24K–192K", MUTED, 9.5)
N(xs_[1] + 140, c + 378, "长 192K–1M", MUTED, 9.5)
# 优化器 / 接下来
N(xs_[0] + 10, c + 456, "——", "#C3C9D3", 10)
N(xs_[-1] + 10, c + 444, "为什么重置：", INK, 10, weight="bold")
N(xs_[-1] + 10, c + 458, "m、v 是短序列的统计量", MUTED, 9.5)
N(xs_[-1] + 10, c + 470, "同阶段断点续训则必须恢复", MUTED, 9.5)
N(xs_[-1] + 10, c + 482, "否则 spike（PT.5.1）", MUTED, 9.5)
for k, s_ in enumerate(["——", "自然长文同时做回放，防遗忘（PT.7.2）", "只重调长度分布", "后训练只需管轨迹质量与覆盖"]):
    for j, ln in enumerate(wrap(s_, 10, stg[k][3] - 24, 2)):
        N(xs_[k] + 12, c + 492 + j * 13, ln, MUTED if k else "#C3C9D3", 10)
f.arrow(xs_[-1] + 4, c + 16, xs_[-1] + 64, c + 16, CP, 1.8)
H(xs_[-1] + 10, c + 46, "SFT / RL", CP, 11.5)
for j, ln in enumerate(["轨迹的格式、交互结构", "已在 mid-training 学会"]):
    N(xs_[-1] + 10, c + 62 + j * 13, ln, MUTED, 9.5)

# 下方三个对照
yy = c + 540
f.line(48, yy - 10, 1152, yy - 10, "#D5DAE1", 1, dash=True)
H(60, yy + 10, "同一件事别人怎么做：Llama 3 扩长更慢、更稳", INK, 12)
x = 60
for k, L in enumerate([8, 16, 32, 64, 96, 128]):
    hh = 7 * math.log2(L / 4)
    f.rect(x + k * 58, yy + 68 - hh, 52, hh, KIND["ffn"][0], BLUE, 1, 2)
    N(x + k * 58 + 26, yy + 64 - hh, f"{L}K", BLUE, 9.5, "middle", "bold")
N(60, yy + 88, "8K → 128K 分 6 段、共约 800B token", BLUE, 10.5, weight="bold")
N(60, yy + 104, "每段要等短任务指标恢复、needle 满分才扩下一段", MUTED, 10)
N(60, yy + 120, "M4：3 段、跨度 42.7 倍，轨迹学习前移进扩长", DARK, 10.5, weight="bold")
N(60, yy + 136, "ProLong：代码仓库 + 书籍最好，混高质量短数据", MUTED, 10)
N(60, yy + 150, "Fu 2024：1–5B token 长度上采样就能把 7B 扩到 128K", MUTED, 10)
AX = 470
H(AX, yy + 10, "轨迹入混前要过 5 道工序（M4 §5.1）", INK, 12)
steps_ = ["过滤敏感 / 有毒 / 低质", "精确 + 模糊去重", "对评测集去污染", "轨迹级 / 轮次级精修", "按领域 / harness 重平衡"]
for k, s_ in enumerate(steps_):
    by_ = yy + 24 + k * 25
    f.rect(AX, by_, 210, 20, "#F0FAF8", CP, 1, 4)
    N(AX + 8, by_ + 14, f"{k + 1}. {s_}", INK, 10, weight="bold")
    if k < 4:
        f.arrow(AX + 105, by_ + 20, AX + 105, by_ + 25, CP, 1)
N(AX + 220, yy + 38, "坏轮次不删整条", MUTED, 10)
N(AX + 220, yy + 52, "而是从 loss 里 mask 掉", MUTED, 10)
N(AX + 220, yy + 90, "6 大垂直 · 数十个 harness", MUTED, 10)
N(AX + 220, yy + 104, "5 档推理力度 low→max", MUTED, 10)
N(AX + 220, yy + 118, "（数据细节见 D2 · D.7）", CP, 10)
BX = 860
H(BX, yy + 10, "退火实验：用小成本估数据价值", INK, 12)
N(BX, yy + 28, "8B 在 50% 进度处分叉，各退火一份候选数据", MUTED, 10)
f.bars(BX + 10, yy + 46, [24.0, 6.4], labels=["8B GSM8K", "8B MATH"], bw=44, gap=26, hmax=54, color=GREEN, fmt="+{:.1f}%")
f.line(BX + 160, yy + 100, BX + 206, yy + 100, GREEN, 1.6)
N(BX + 183, yy + 94, "≈ 0", GREEN, 9.5, "middle", "bold")
N(BX + 183, yy + 113, "405B", MUTED, 9.5, "middle")
N(BX, yy + 136, "对照组：未退火 + 同 token 稳定续训", MUTED, 10)
N(BX, yy + 150, "否则 lr 下降本身的收益被算进来", RED, 10)
y = y0 + H5 + 20

# ================= ⑥ YaRN =================
H6Y = 740
y0 = y
c = f.section(y, H6Y, "⑥ YaRN 原理：按每对维度在 24K 里转了几圈分三段缩放，再给 logit 乘温度",
              "PT.6.2 · A.5.4 · A.5.5（详见 A3）")
d, th, L0, S = 128, 10000, 24576, 1048576 / 24576
ii = np.arange(d // 2)
lam = 2 * np.pi * th ** (2 * ii / d)
r = L0 / lam
al, be = 1, 32
gam = np.clip((r - al) / (be - al), 0, 1)
f_pi = np.full_like(r, 1 / S)
f_ntk = S ** (-2 * ii / (d - 2))
f_yarn = (1 - gam) / S + gam
reg_col = np.where(r > be, BLUE, np.where(r < al, RED, ORANGE))
H(60, c + 8, "a. 每对维度 i 的转速：旋转角 = 位置 × θ_{i}，24K 里转的圈数 r_{i} = 24K / 波长 λ_{i}（d = 128、θ = 10000，示意）")
PX0, PX1, PY0, PY1 = 110, 640, c + 40, c + 200
lg = lambda v: PY1 - (math.log10(v) + 1) / 5 * (PY1 - PY0)  # noqa: E731
for v in [0.1, 1, 10, 100, 1000, 10000]:
    f.line(PX0, lg(v), PX1, lg(v), "#EEF0F3", 0.8)
    N(PX0 - 6, lg(v) + 4, f"{v:g}", MUTED, 9.5, "end")
bw_ = (PX1 - PX0) / 64
for k in range(64):
    f.rect(PX0 + k * bw_, lg(r[k]), bw_ - 1.5, PY1 - lg(r[k]), reg_col[k], "none", 0, 1, op=0.8)
for v, lab in [(be, "β = 32 圈"), (al, "α = 1 圈")]:
    f.line(PX0, lg(v), PX1 + 6, lg(v), DARK, 1.2, dash=True)
    N(PX1 + 10, lg(v) + 4, lab, DARK, 10, weight="bold")
N(PX0 - 6, PY0 - 8, "圈数（对数）", MUTED, 9.5, "end")
for k in (0, 32, 63):
    N(PX0 + k * bw_ + bw_ / 2, PY1 + 14, f"i={k}", MUTED, 9.5, "middle")
N(PX0 + 2, PY1 + 30, f"i=0：波长 {lam[0]:.1f} token，转 {r[0]:,.0f} 圈", BLUE, 10, weight="bold")
N(PX0 + 250, PY1 + 30, f"i=63：波长 {lam[63]:,.0f} token，只转 {r[63]:.2f} 圈", RED, 10, weight="bold")
nb_, nr_, nm_ = int((r > be).sum()), int(((r >= al) & (r <= be)).sum()), int((r < al).sum())
N(PX0 + 2, PY1 + 46, f"高频 {nb_} 对 · 过渡 {nr_} 对 · 低频 {nm_} 对", MUTED, 10)
# 角度圈
CX, CY, RR = 840, c + 120, 62
H(720, c + 30, "b. 低频维度为什么必须压缩（i = 63）", INK, 11.5)
deg = 360 * r[63]
f.ellipse(CX, CY, RR, RR, "none", "#E5E7EB", 6)
a1 = math.radians(deg)
f.path(f"M{CX + RR:.1f} {CY:.1f} A{RR} {RR} 0 0 0 {CX + RR * math.cos(a1):.1f} {CY - RR * math.sin(a1):.1f}", GREEN, 6)
f.path(f"M{CX + RR * math.cos(a1):.1f} {CY - RR * math.sin(a1):.1f} A{RR} {RR} 0 1 0 {CX + RR:.1f} {CY + 0.1:.1f}", RED, 2.2, dash=True)
N(CX, CY - 4, f"训练见过 0°–{deg:.0f}°", GREEN, 10, "middle", "bold")
N(CX, CY + 12, f"1M 直接外推：转 {r[63] * S:.1f} 圈", RED, 10, "middle", "bold")
N(CX, CY + 26, "大半角度没见过", RED, 9.5, "middle")
N(930, c + 70, f"× 1/s（s = {S:.2f}）", DARK, 11, weight="bold")
N(930, c + 88, f"1M 处的角度压回 {deg:.0f}° 以内", DARK, 10)
N(930, c + 104, "= 位置插值 PI，模型只见熟角度", MUTED, 10)
N(930, c + 140, "高频维度（i=0）反过来：", BLUE, 10, weight="bold")
N(930, c + 156, "相邻 token 差 1 rad，靠它分清近邻", BLUE, 10)
N(930, c + 172, f"也压 {S:.0f} 倍 → 只差 {1 / S:.3f} rad", RED, 10, weight="bold")
N(930, c + 188, "近处分不清 = PI 的硬伤", RED, 10)
# 三种缩放曲线
QY0, QY1 = c + 300, c + 470
H(60, c + 270, "c. 每对维度的频率乘子：PI 一刀切、NTK 平滑压、YaRN 按圈数分三段（s = 42.67，1M / 24K）")
lq = lambda v: QY0 + (-math.log10(v)) / math.log10(S) * (QY1 - QY0)  # noqa: E731
for v, lab in [(1, "1（不动）"), (1 / S, "1/s")]:
    f.line(PX0, lq(v), PX1, lq(v), "#EEF0F3", 0.8)
    N(PX0 - 6, lq(v) + 4, lab, MUTED, 9.5, "end")
for k in range(64):
    f.rect(PX0 + k * bw_, QY1 + 6, bw_ - 1.5, 5, reg_col[k], "none", 0, 0, op=0.8)
for arr, col_, lab, dash in [(f_pi, RED, "PI", True), (f_ntk, PURPLE, "NTK-aware", True), (f_yarn, GREEN, "YaRN", False)]:
    poly([(PX0 + k * bw_ + bw_ / 2, lq(v)) for k, v in enumerate(arr)], col_, 2.4 if lab == "YaRN" else 1.8, dash)
N(PX0 + 8, lq(1 / S) - 6, "PI：全部 × 1/s", RED, 10, weight="bold")
N(PX0 + 150, lq(f_ntk[20]) + 2, "NTK：基频 θ × s^{d/(d−2)}，越低频压越多", PURPLE, 10, weight="bold")
N(PX0 + 8, lq(1) - 6, "YaRN：r > 32 圈不动", GREEN, 10, weight="bold")
N(PX0 + 300, lq(f_yarn[36]) - 8, "1–32 圈线性过渡", GREEN, 10, weight="bold")
N(PX0 + 410, lq(1 / S) + 16, "r < 1 圈 = PI", GREEN, 10, weight="bold")
N(PX0, QY1 + 28, "底色 = a 里的分区：蓝 高频 · 橙 过渡 · 红 低频", MUTED, 9.5)
# 温度
TX = 720
H(TX, c + 270, "d. 温度：扩长后 softmax 分摊到更多 token、熵变大", INK, 11.5)
N(TX, c + 290, "√(1/t) = 0.1·ln s + 1，logit 整体乘 1/t 拉尖", DARK, 10.5, weight="bold")
for k, (s_, lab) in enumerate([(8, "192K"), (16, "课程"), (S, "1M")]):
    m = (0.1 * math.log(s_) + 1) ** 2
    bx_ = TX + 10 + k * 82
    hb = 70 * (m - 1) / 1
    f.rect(bx_, c + 390 - hb, 46, hb, ORANGE, "none", 0, 2, op=0.8)
    N(bx_ + 23, c + 386 - hb, f"×{m:.2f}", ORANGE, 10.5, "middle", "bold")
    N(bx_ + 23, c + 404, f"s={s_:.4g}", MUTED, 9.5, "middle")
    N(bx_ + 23, c + 417, lab, MUTED, 9.5, "middle")
N(TX + 260, c + 330, "YaRN 原文：", INK, 10, weight="bold")
N(TX + 260, c + 345, "只用 0.1% 预训练", MUTED, 10)
N(TX + 260, c + 360, "数据微调", MUTED, 10)
N(TX + 260, c + 375, "Llama 2 扩到 128K", GREEN, 10, weight="bold")
# 改进
ry = c + 520
f.line(48, ry - 14, 1152, ry - 14, "#D5DAE1", 1, dash=True)
H(60, ry + 4, "e. 之后的改进（每条都对着 YaRN 的一个弱点）")
imp = [("LongRoPE 2024", "手工 α/β → 进化搜索每对维度的缩放 + 渐进扩展", "扩到 2048K", PURPLE),
       ("Llama 3.1 2024", "同一思路写成配置：factor 8、low / high freq factor 1/4", "128K 成标配", BLUE),
       ("M4 去温度 2026", "MSA2 每个 query 只在 2,048 个选中 token 上 softmax，熵上界 ln 2048 = 7.6 不随长度涨", "温度对长文 loss 无益，删掉", RED),
       ("M4 相对原始长度 2026", "每段 s 都按 L_{k}/24K 算：24K × 42.67 ✓；24K × 8 × 5.33 ✗（ramp 不可结合）", "叠乘中频误差约 10%", RED),
       ("M4 双分支共享频率 2026", "Main 与 Index 分支用同一张缩放后频率表；Index 是 top-k 硬选择，1M 时 65,536 块", "共享 ≥ 只缩 Main", RED)]
for k, (nm, what, eff, col_) in enumerate(imp):
    by_ = ry + 18 + k * 30
    f.rect(60, by_, 168, 22, col_, "none", 0, 11, op=0.14)
    N(70, by_ + 15, nm, col_, 10.5, weight="bold")
    N(240, by_ + 15, what, INK, 10.5)
    N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
y = y0 + H6Y + 20

# ================= ⑥ 持续预训练 =================
H6 = 410
y0 = y
c = f.section(y, H6, "⑦ 持续预训练：学习率再升温再衰减 + 回放旧数据；扩语言先扩词表，新词向量取子词均值", "PT.7.1 · PT.7.4 · PT.7.5 · PT.7.6")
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
c = f.section(y, H7, "⑧ 灾难性遗忘：SFT 给小概率词的梯度乘 1/p；回放 + KL 锚定防住，训坏了 OPD 几百步救回", "PT.7.2 · PT.7.3")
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

y = lineage_panel(f, y, "PT2", "⑨")
finish(f, y, "PT2", "账本：BF16 一格 2⁻⁷（1.0 附近）· Δ=1e-7 是半格的 1/39,000 · 每参数 16 B（7B→112 GB）· E4M3 最大 448 / E5M2 57,344 · "
       f"FP8 小值块误差 {ret.mean() * 100:.1f}% → {reb.mean() * 100:.1f}%（本例算得）· 累加误差 {ef:.3f}% → {ec:.4f}%（模拟）· MXFP4 4.25 / NVFP4 4.5 位 · "
       "24K→192K→1M，YaRN s=8 / 42.67 · Llama 3 6 段 800B · 退火 8B GSM8K +24.0% · 回放 5% / 25% · 1/p：p=0.002 → ×500；曲线、分布、长度桶为示意")

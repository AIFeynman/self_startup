"""A3 位置编码与 MoE（A.5.1–A.5.5、A.6.1–A.6.7）。数字照抄 map.json；
RoPE 圈数、PI / NTK / Dynamic NTK / YaRN / Llama 3.1 逐维缩放与出界统计、温度乘子、路由矩阵上的 top-k / 容量 / aux 梯度 / 偏置 / EC、
偏置步长计数器、组合数都用 numpy 现算（d_h = 128、θ = 10⁴、L = 4,096、s = 8；8×4 路由分数为示意）。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from mapgraph import graph_panel  # noqa: E402
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"
f, y = start("A3", "贯穿例子：同一个 token 的 q 向量——先带上位置（RoPE，4K 训 → 32K 用），再路由到专家（M4：384 选 4 + 1 共享）")
y = graph_panel(
    f, y, "A3", "① 图谱：位置编码一路在「怎么转、转多少」上做文章；MoE 一路在「谁选谁、怎么不挤爆」上做文章",
    lanes=[("位置：怎么给", 0, 1), ("外推：训 4K 用 32K", 1, 2), ("路由：谁选谁", 2, 3), ("均衡：别挤爆一个专家", 3, 4)],
    pos={"A.5.1": (0, 0), "A.5.2": (0, 1), "A.5.3": (0, 2),
         "A.5.4": (1, 1), "A.5.5": (1, 2),
         "A.6.1": (2, 0), "A.6.5": (2, 1), "A.6.3": (2, 2), "A.6.4": (2, 3),
         "A.6.2": (3, 0), "A.6.6": (3, 1), "A.6.7": (3, 2)},
    edges=[("A.5.1", "A.5.2", "加性 → 乘性旋转", "evo"), ("A.5.2", "A.5.3", "只转部分通道", "evo"),
           ("A.5.2", "A.5.4", "低频转不满一圈", "cause"), ("A.5.4", "A.5.5", "按圈数分三段", "evo"),
           ("A.5.3", "A.5.5", "两分支共享频率", "use"),
           ("A.6.1", "A.6.2", "热门专家挤爆", "cause"), ("A.6.1", "A.6.5", "切细 + 共享", "evo"),
           ("A.6.5", "A.6.3", "形状固定要容量", "use"), ("A.6.3", "A.6.4", "专家按容量挑", "evo"),
           ("A.6.2", "A.6.6", "去掉干扰梯度", "evo"), ("A.6.6", "A.6.7", "只用文本统计", "use"),
           ("A.6.4", "A.6.7", "视觉块内 EC", "use")],
    cols=4, rows=4, row_gap=60, ids="A.5–A.6 · 12 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=10.5, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.8, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def hsep(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


# ---------------- ② RoPE 怎么做 ----------------
H2 = 630
y0 = y
y = f.section(y, H2, "② RoPE：每两维按位置转 m·ω_{i}，点积只剩距离；低频维在 4K 内转不满一圈，外推就见到没见过的角度", "A.5.1 · A.5.2 · A.5.3")
# 行 1：d=8 的 q，4 对各转多少
f.text(60, y + 8, "q（d = 8 → 4 对，θ = 10⁴）放在位置 m = 3：第 i 对转 m·ω_{i}，ω_{i} = θ^{−2i/d}", 12.5, "start", "bold")
base = 0.5
for i in range(4):
    w = 1e4 ** (-2 * i / 8)
    cx = 110 + i * 132
    cy = y + 92
    ang = base + 3 * w
    f.plane(cx, cy, 42, [(base, 0.9, GRAY, ""), (ang, 0.9, ORANGE, "")])
    f.text(cx, cy + 62, f"第 {i} 对 ω = {w:g}", 11, "middle", "bold", ORANGE if i == 0 else INK)
    f.text(cx, cy + 77, f"转 {3 * w:g} rad", 10.5, "middle", color=MUTED)
f.text(60, y + 196, "灰 = 原向量，橙 = 转后；前面的维转得快（高频），后面的几乎不动（低频）", 11, color=MUTED)
# 相对位置
RX = 640
f.line(RX - 22, y + 4, RX - 22, y + 200, "#D5DAE1", 1, dash=True)
f.text(RX, y + 8, "点积只看 m − n：两组位置，夹角一样", 12.5, "start", "bold")
for j, (m, n) in enumerate([(3, 1), (12, 10)]):
    cx, cy = RX + 80 + j * 230, y + 92
    f.plane(cx, cy, 42, [(m % (2 * math.pi), 0.9, ORANGE, "q"), (n % (2 * math.pi), 0.9, BLUE, "k")])
    f.text(cx, cy + 62, f"q 在 m = {m}，k 在 n = {n}", 11, "middle", "bold")
    f.text(cx, cy + 77, "夹角 = 2ω", 10.5, "middle", color=MUTED)
f.verdict(RX, y + 196, True, "(R_{m}q)ᵀ(R_{n}k) = qᵀR_{n−m}k：相对位置写进注意力，V 不受影响", 11.5)

# 行 2：64 对转几圈
d, th, L = 128, 1e4, 4096
turns = [L * th ** (-2 * i / d) / (2 * math.pi) for i in range(64)]
unseen = {i for i, t in enumerate(turns) if t < 1}
ry = y + 234
f.line(50, ry - 14, 1150, ry - 14, "#D5DAE1", 1, dash=True)
f.text(60, ry + 6, f"训练长度 L = 4,096 内，d_{{h}} = 128 的 64 对各转几圈（深浅 = log 圈数）", 12.5, "start", "bold")
vals = [math.log10(t) + 1.2 for t in turns]
f.cells(60, ry + 24, vals, cw=13, ch=26, color=(224, 137, 58), vmax=max(vals), hot=unseen)
f.text(60, ry + 66, f"第 0 对：{turns[0]:.0f} 圈", 10.5, "start", "bold", ORANGE)
f.text(60 + 64 * 14, ry + 66, f"第 63 对：{turns[-1]:.3f} 圈", 10.5, "end", "bold", RED)
f.text(60 + 46 * 14, ry + 84, f"红框 {len(unseen)} 对转不满 1 圈", 11, "start", "bold", RED)
f.text(60, ry + 84, "外推到 32K：这些维出现训练没见过的角度 → 崩", 11, "start", "bold", RED)
f.text(60, ry + 104, "θ 调大（ABF：10⁴ → 5×10⁵–10⁶）= 低频维转得更慢；改 θ 后要继续训练", 10.5, color=MUTED)
f.text(60, ry + 122, "minimind：θ = 10⁶、32,768 个位置", 10.5, color=MUTED)

# 行 2 右：ALiBi / NoPE 掩码
AX = 990
f.text(AX - 20, ry + 6, "另两种给法（8 个 token）", 12, "start", "bold")
for j, (nm, kind) in enumerate([("ALiBi：−m·|i−j|", "alibi"), ("NoPE：只有因果掩码", "nope")]):
    gx, gy = AX - 20 + j * 92, ry + 24
    for i in range(8):
        for k in range(8):
            if k > i:
                continue
            a = 1 - 0.11 * (i - k) if kind == "alibi" else 0.55
            f.rect(gx + k * 9, gy + i * 9, 8, 8, BLUE, "none", 0, 0, op=max(0.08, a))
    f.text(gx + 36, gy + 88, nm.split("：")[0], 10.5, "middle", "bold", BLUE)
f.text(AX - 20, ry + 130, "ALiBi：logit 减 m·|i−j|", 10, "start", color=MUTED)
f.text(AX - 20, ry + 150, "ALiBi 训 1K 测 2K 困惑度不升", 10.5, "start", "bold", GREEN)

# 行 3：Partial RoPE + Rotary-Free V
py = y + 410
f.line(50, py - 12, 1150, py - 12, "#D5DAE1", 1, dash=True)
f.text(60, py + 8, "M4 Partial RoPE：每头 256 维里只转 64 维（32 对频率），V 只取不转的 192 维", 12.5, "start", "bold")
sc = 2.4
for k_, (nm, n_r, n_n) in enumerate([("k_{j}", 64, 192), ("v_{j}", 0, 192)]):
    yy = py + 26 + k_ * 40
    f.text(92, yy + 17, nm, 13, "end", "bold")
    x = 100
    if n_r:
        f.rect(x, yy, n_r * sc, 24, ORANGE, ORANGE, 1, 0, op=0.75)
        f.text(x + n_r * sc / 2, yy + 16, "R_{j}c^{R} 64 维", 10.5, "middle", "bold", "#fff", halo=False)
        x += n_r * sc
    else:
        x += 64 * sc
        f.rect(100, yy, 64 * sc, 24, "#FFFFFF", "#C3C9D3", 1, 0, dash=True)
        f.text(100 + 32 * sc, yy + 16, "不要旋转的部分", 10, "middle", color=MUTED)
    f.rect(x, yy, n_n * sc, 24, *KIND["ffn"], 1.2)
    f.text(x + n_n * sc / 2, yy + 16, "c^{N} 192 维：无位置，只做内容匹配", 10.5, "middle", "bold", BLUE)
TX = 760
f.text(TX, py + 36, "V 带旋转时要 VO-RoPE 在输出端反旋转", 11.5, "start", "bold")
f.text(TX, py + 54, "BF16 下 j = i 配对通道误差：", 11, color=MUTED)
for k_, (nm, v, c) in enumerate([("VO-RoPE", 7.6e-2, RED), ("rotary-free", 1.4e-3, GREEN)]):
    yy = py + 64 + k_ * 24
    f.text(TX + 90, yy + 13, nm, 11, "end")
    w_ = 30 * (math.log10(v) + 4)
    f.rect(TX + 96, yy + 2, w_, 14, c, "none", 0, 3)
    f.text(TX + 102 + w_, yy + 14, f"{v:.1e}", 11, "start", "bold", c)
f.text(TX, py + 126, "（对数轴；FP8 下 0.97 vs 2.2e-2）", 10, color=MUTED)
f.text(60, py + 126, "出界的只有低频旋转通道，192 个无位置通道不受影响 → partial（8/32 对）直接外推 ppl 比 full 低", 10.5, color=MUTED)
f.text(60, py + 146, "文本与视觉共用一条 1D 位置轴；不增加 KV", 10.5, color=MUTED)
y = y0 + H2 + 20

# ---------------- ③ 外推：PI / NTK / Dynamic NTK / YaRN / Llama 3.1 ----------------
H3 = 945
y0 = y
c = f.section(y, H3, "③ 4K 训、32K 用（s = 8）：PI 一刀切压 8 倍、NTK 越低频压越多、YaRN 按圈数分三段——差别只在「每对维度压多少」",
              "A.5.4 · A.5.5")
s = 8
ii = np.arange(d // 2)
lam = 2 * np.pi * th ** (2 * ii / d)
r = L / lam
al, be = 1, 32


def ramp(a_, b_):
    g = np.clip((r - a_) / (b_ - a_), 0, 1)
    return (1 - g) / s + g


meth = {"PI": np.full_like(r, 1 / s), "NTK-aware": s ** (-2 * ii / (d - 2)), "Dynamic NTK（当前 16K）": 4.0 ** (-2 * ii / (d - 2)),
        "YaRN": ramp(al, be), "Llama 3.1": ramp(1, 4)}
reg_col = np.where(r > be, BLUE, np.where(r < al, RED, ORANGE))
H(60, c + 8, "a. 每对维度在训练长度 4K 里转几圈：r_{i} = L / λ_{i}，λ_{i} = 2π·θ^{2i/d}（按 d_{h} = 128、θ = 10⁴ 算）")
PX0, PX1, PY0, PY1 = 110, 640, c + 40, c + 190
lg = lambda v: PY1 - (math.log10(v) + 1.3) / 4.3 * (PY1 - PY0)  # noqa: E731
for v in [0.1, 1, 10, 100, 1000]:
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
nb_, nr_, nm_ = int((r > be).sum()), int(((r >= al) & (r <= be)).sum()), int((r < al).sum())
N(PX0 + 2, PY1 + 30, f"i=0：波长 {lam[0]:.1f} token，转 {r[0]:,.0f} 圈", BLUE, 10, weight="bold")
N(PX0 + 250, PY1 + 30, f"i=63：波长 {lam[63]:,.0f} token，只转 {r[63]:.3f} 圈", RED, 10, weight="bold")
N(PX0 + 2, PY1 + 46, f"蓝 高频 {nb_} 对（> 32 圈）· 橙 过渡 {nr_} 对 · 红 低频 {nm_} 对（< 1 圈，32K 时会见到新角度）", MUTED, 10)
# b. 角度圈
CX, CY, RR = 790, c + 106, 50
H(720, c + 30, "b. 为什么低频必须压、高频不能压", INK, 11.5)
deg = 360 * r[63]
f.ellipse(CX, CY, RR, RR, "none", "#E5E7EB", 6)
a1 = math.radians(deg)
a2 = math.radians(deg * s)
f.path(f"M{CX + RR:.1f} {CY:.1f} A{RR} {RR} 0 0 0 {CX + RR * math.cos(a1):.1f} {CY - RR * math.sin(a1):.1f}", GREEN, 6)
f.path(f"M{CX + RR * math.cos(a1):.1f} {CY - RR * math.sin(a1):.1f} A{RR} {RR} 0 0 0 {CX + RR * math.cos(a2):.1f} {CY - RR * math.sin(a2):.1f}", RED, 2.4, dash=True)
N(CX, CY + RR + 20, f"i=63：4K 训练只见过 0°–{deg:.0f}°（绿）", GREEN, 10, "middle", "bold")
N(CX, CY + RR + 36, f"32K 直接用转到 {deg * s:.0f}°（红虚线 = 没见过）", RED, 10, "middle", "bold")
N(925, c + 70, f"× 1/s = × 1/{s}：", DARK, 11, weight="bold")
N(925, c + 88, f"32K 处压回 {deg:.0f}° 以内（PI）", DARK, 10)
N(925, c + 124, "高频 i=0 反过来：", BLUE, 10, weight="bold")
N(925, c + 140, "相邻 token 差 1 rad，靠它分清近邻", BLUE, 10)
N(925, c + 156, f"也压 8 倍 → 只差 {1 / s:.3f} rad", RED, 10, weight="bold")
N(925, c + 172, "近处分不清 = PI 的硬伤", RED, 10)
N(925, c + 188, "→ 只压低频、不动高频", GREEN, 10, weight="bold")

# c. 五条缩放曲线
QY0, QY1 = c + 300, c + 480
H(60, c + 268, "c. 同一坐标系：每对维度的频率乘子 ω′/ω（横轴同 a，纵轴对数）——五种方法的本质差异就是曲线形状")
lq = lambda v: QY0 + (-math.log2(v)) / 3 * (QY1 - QY0)  # noqa: E731
for v, lab in [(1, "×1 不动"), (0.5, "×1/2"), (0.25, "×1/4"), (1 / s, "×1/8")]:
    f.line(PX0, lq(v), PX1, lq(v), "#EEF0F3", 0.8)
    N(PX0 - 6, lq(v) + 4, lab, MUTED, 9.5, "end")
for k in range(64):
    f.rect(PX0 + k * bw_, QY1 + 6, bw_ - 1.5, 5, reg_col[k], "none", 0, 0, op=0.8)
sty = {"PI": (RED, True, 1.8), "NTK-aware": (PURPLE, False, 1.8), "Dynamic NTK（当前 16K）": ("#B9A6E6", True, 1.6),
       "YaRN": (GREEN, False, 2.8), "Llama 3.1": (BLUE, True, 2.0)}
for nm, arr in meth.items():
    col_, dash, sw = sty[nm]
    poly([(PX0 + k * bw_ + bw_ / 2, lq(v)) for k, v in enumerate(arr)], col_, sw, dash)
N(PX0 + 8, lq(1 / s) - 6, "PI：m → m/8，64 对全部 ×1/8", RED, 10, weight="bold")
N(PX0 + 14, lq(0.36), "NTK：θ′ = θ·s^{d/(d−2)}，平滑压", PURPLE, 10, weight="bold")
N(PX0 + 8, lq(1) - 6, "YaRN：> 32 圈不动", GREEN, 10, weight="bold")
N(PX0 + 14, lq(0.17), "YaRN：1–32 圈之间线性过渡（i = 21–45）", GREEN, 10, weight="bold")
N(PX0 + 37 * bw_ + 6, lq(0.85), "Llama 3.1：> 4 圈不动", BLUE, 10, weight="bold")
N(PX1, lq(0.45), "Dynamic NTK：16K 时 s = 4", "#8E79CC", 10, "end", "bold")
N(PX0, QY1 + 28, "底色同 a：蓝 高频 · 橙 过渡 · 红 低频", MUTED, 9.5)

# d. 算出来的代价表
TX = 690
H(TX, c + 268, "d. 同一个 32K 输入算四个数（按 c 的曲线现算）", INK, 11.5)
heads = [("低频出界对数", 822), ("最大出界角", 914), ("近邻分辨率", 1006), ("被压缩的对数", 1098)]
for nm, xx in heads:
    N(xx, c + 292, nm, INK, 9.5, "middle", "bold")
low = r < al
rows_m = []
for nm, arr in meth.items():
    over = s * arr
    if nm.startswith("Dynamic"):
        over = 4 * arr
    rows_m.append((nm, int((over[low] > 1.001).sum()), float(over[low].max()), float(arr[0]), int((arr < 0.99).sum())))
for k, (nm, n_out, mx, res, ncomp) in enumerate(rows_m):
    yy = c + 312 + k * 30
    col_ = sty[nm][0]
    N(TX, yy + 4, nm.replace("Dynamic NTK（当前 16K）", "Dyn. NTK@16K"), col_, 10, weight="bold")
    for j, (val, txt, good) in enumerate([(n_out / 18, f"{n_out}/18", n_out == 0), (min(mx / 2, 1), f"×{mx:.2f}", mx <= 1.001),
                                          (res, f"{res:.3f} rad", res > 0.9), (ncomp / 64, f"{ncomp}/64", ncomp < 40)]):
        xx = heads[j][1] - 42
        cc = GREEN if good else RED
        f.rect(xx, yy - 8, 80 * max(val, 0.02), 14, cc, "none", 0, 3, op=0.25)
        N(xx + 42, yy + 4, txt, cc, 10, "middle", "bold")
N(TX, c + 470, "出界 = 32K 时角度超过 4K 训练见过的范围（只看 < 1 圈的 18 对）", MUTED, 9.5)
N(TX, c + 486, "近邻分辨率 = i=0 上相邻 token 的夹角，原始 1 rad", MUTED, 9.5)
N(TX, c + 502, "PI 不出界但近邻糊；NTK 保近邻但低频仍出界 ×1.75；YaRN 两头都保住", DARK, 10, weight="bold")

# e. 温度
ey = c + 540
hsep(ey - 12)
H(60, ey + 8, "e. 关键超参：YaRN 再给 logit 乘温度 1/t = (0.1·ln s + 1)²，补扩长后的熵稀释", INK, 11.5)
for k, (s_, lab) in enumerate([(8, "本图 4K→32K"), (16, "课程"), (1048576 / 24576, "M4 24K→1M")]):
    m = (0.1 * math.log(s_) + 1) ** 2
    bx_ = 90 + k * 120
    hb = 90 * (m - 1)
    f.rect(bx_, ey + 120 - hb, 60, hb, ORANGE, "none", 0, 2, op=0.8)
    N(bx_ + 30, ey + 116 - hb, f"×{m:.2f}", ORANGE, 10.5, "middle", "bold")
    N(bx_ + 30, ey + 136, f"s = {s_:.4g}", MUTED, 9.5, "middle")
    N(bx_ + 30, ey + 150, lab, MUTED, 9.5, "middle")
N(470, ey + 40, "ramp 阈值 α = 1 圈、β = 32 圈（YaRN 原设定）", DARK, 10.5, weight="bold")
N(470, ey + 58, "PI、NTK 的缩放满足结合律：s 可以分段叠乘", MUTED, 10)
N(470, ey + 76, "YaRN 的 ramp 不满足：每段 s 必须相对原始长度重算", RED, 10, weight="bold")
N(470, ey + 94, "YaRN 原文：只用 0.1% 预训练数据微调，Llama 2 扩到 128K", GREEN, 10, weight="bold")
N(470, ey + 112, "PI：1,000 步微调把 LLaMA 扩到 32K；NTK-aware：免训练扩 2–4×", MUTED, 10)
N(470, ey + 130, "ABF 另一条路：θ 从 10⁴ 提到 5×10⁵–10⁶，然后在长序列上继续训", MUTED, 10)
# f. 之后的改进
ry = ey + 178
hsep(ry - 12)
H(60, ry + 6, "f. 之后的改进（每条都对着前者的一个弱点）", INK, 11.5)
imp = [("LongRoPE 2024", "YaRN 的 α/β 是手工定的 → 进化搜索每对维度的缩放 + 渐进扩展；LongRoPE2 补短文本", "扩到 2048K", PURPLE),
       ("Llama 3.1 2024", "同一分段思路写成配置：factor 8、low / high freq factor 1 / 4（c 里的蓝虚线）", "128K 成标配", BLUE),
       ("M4 去温度 2026", "MSA2 每个 query 只在选中的 2,048 token 上 softmax，熵上界 ln k 不随长度涨", "温度对长文 loss 无益，删掉", RED),
       ("M4 双分支共享 2026", "Main 与 Index 分支用同一张缩放频率表；indexer 是 top-k 硬选，1M 时 65,536 块", "共享 ≥ 只缩 Main", RED),
       ("M4 Partial RoPE 2026", "只有 64/256 维旋转 → 出界的低频通道本来就少，192 维无位置通道兜住内容匹配", "partial 外推 ppl 低于 full", RED)]
for k, (nm, what, eff, col_) in enumerate(imp):
    by_ = ry + 20 + k * 30
    f.rect(60, by_, 172, 22, col_, "none", 0, 11, op=0.14)
    N(70, by_ + 15, nm, col_, 10.5, weight="bold")
    N(244, by_ + 15, what, INK, 10.5)
    N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
y = y0 + H3 + 20

# ---------------- ④ MoE 路由：同一个分数矩阵上的五种做法 ----------------
H4 = 965
y0 = y
c = f.section(y, H4, "④ 路由算法放在同一张 8 token × 4 专家分数矩阵上：谁选谁、怎么均衡，差别一眼看出",
              "A.6.1 · A.6.2 · A.6.3 · A.6.4 · A.6.6")
SC = np.array([[0.82, 0.40, 0.31, 0.22], [0.77, 0.71, 0.20, 0.35], [0.35, 0.80, 0.28, 0.18], [0.74, 0.30, 0.66, 0.64],
               [0.69, 0.25, 0.33, 0.62], [0.30, 0.75, 0.42, 0.27], [0.71, 0.38, 0.22, 0.55], [0.26, 0.33, 0.79, 0.21]])
NT_, NE = SC.shape
CAP = int(1.0 * 1 * NT_ / NE)
tc = SC.argmax(1)
load_tc = np.bincount(tc, minlength=NE)
kept, used = [], np.zeros(NE, int)
for t in range(NT_):
    ok = used[tc[t]] < CAP
    used[tc[t]] += ok
    kept.append(ok)
lgt = np.log(SC / (1 - SC))


def aux_state(lg_):
    p_ = np.exp(lg_)
    p_ /= p_.sum(1, keepdims=True)
    f_ = np.bincount(lg_.argmax(1), minlength=NE) / NT_
    return p_, f_, NE * (f_ * p_.mean(0)).sum()


p0, f0, L0 = aux_state(lgt)
grad = (NE / NT_) * p0 * (f0[None, :] - (p0 * f0[None, :]).sum(1, keepdims=True))
p1, f1, L1 = aux_state(lgt - 4 * grad)
load_aux = (f1 * NT_).round().astype(int)
bias = np.zeros(NE)
for _ in range(12):
    bias += 0.02 * np.sign(NT_ / NE - np.bincount((SC + bias).argmax(1), minlength=NE))
bsel = (SC + bias).argmax(1)
load_b = np.bincount(bsel, minlength=NE)
ec = np.zeros_like(SC, bool)
for e in range(NE):
    ec[np.argsort(-SC[:, e])[:CAP], e] = True
load_ec = ec.sum(0)
per_tok = ec.sum(1)


def maxvio(ld):
    return ld.max() / ld.mean() - 1


H(60, c + 8, f"a. 同一组 sigmoid 亲和度 s（示意数），k = 1，公平份额 = 8/4 = 2，容量 C = 1.0 × k × T / E = {CAP}")
CW, CH = 30, 19
BLK = [("Token-choice top-1", "每行挑最大", RED), (f"+ 容量 C = {CAP}（Switch）", "超出的 token 被丢", ORANGE),
       ("+ aux loss（一步，lr 示意）", "格内 = ∂L_{aux}/∂ℓ ×100", BLUE), ("Aux-loss-free 偏置", "按 s + b 选，门控仍用 s", GREEN),
       (f"Expert-choice c = {CAP}", "每列挑最大的 2 个", PURPLE)]
MY = c + 70
for bi, (nm, sub, col) in enumerate(BLK):
    ox = 70 + bi * 218
    H(ox, c + 40, nm, col, 11)
    N(ox, c + 56, sub, MUTED, 9.5)
    mx = ox + 26
    for e in range(NE):
        N(mx + e * CW + CW / 2, MY + 8, f"E{e}", MUTED, 9, "middle")
    if bi == 3:
        for e in range(NE):
            N(mx + e * CW + CW / 2, MY + 8 + 196, f"{bias[e]:+.2f}", GREEN, 9, "middle", "bold")
    for t in range(NT_):
        yy = MY + 14 + t * CH
        N(ox + 18, yy + 13, f"t{t + 1}", MUTED, 9, "end")
        for e in range(NE):
            xx = mx + e * CW
            if bi == 2:
                gv = grad[t, e]
                fc = RED if gv > 0 else BLUE
                f.rect(xx, yy, CW - 2, CH - 2, fc, "none", 0, 2, op=min(0.85, abs(gv) * 12 + 0.05))
                txt = f"{gv * 100:+.1f}"
            else:
                f.rect(xx, yy, CW - 2, CH - 2, ORANGE, "none", 0, 2, op=0.12 + 0.5 * SC[t, e])
                txt = f"{SC[t, e]:.2f}"
            sel = {0: tc[t] == e, 1: tc[t] == e, 2: False, 3: bsel[t] == e, 4: ec[t, e]}[bi]
            if sel:
                drop = bi == 1 and not kept[t]
                f.rect(xx, yy, CW - 2, CH - 2, "none", RED if drop else col, 2, 2)
                if drop:
                    f.line(xx + 2, yy + 2, xx + CW - 4, yy + CH - 4, RED, 1.4)
            N(xx + CW / 2 - 1, yy + 12.5, txt, INK, 8.5, "middle")
        if bi == 4:
            N(mx + NE * CW + 4, yy + 13, f"{per_tok[t]}", RED if per_tok[t] != 1 else MUTED, 9, "start", "bold")
    loads = [load_tc, used, load_aux, load_b, load_ec][bi]
    LB = MY + 300
    for e in range(NE):
        hb = loads[e] * 14
        f.rect(mx + e * CW + 4, LB - hb, CW - 10, max(hb, 1), col, "none", 0, 2, op=0.75)
        N(mx + e * CW + CW / 2 - 1, LB - hb - 4, str(loads[e]), col, 9.5, "middle", "bold")
    f.line(mx - 4, LB - 2 * 14, mx + NE * CW, LB - 2 * 14, DARK, 1, dash=True)
    N(mx + NE * CW + 4, LB - 2 * 14 + 4, "公平 2", DARK, 9)
    N(ox, LB + 18, f"MaxVio = {maxvio(loads):.2f}" if bi != 1 else f"MaxVio = {maxvio(used):.2f}，丢 {NT_ - sum(kept)} 个", col, 10, "start", "bold")
N(70 + 4 * 218 + 26 + NE * CW + 4, MY + 8, "选中数", MUTED, 9)
N(70 + 3 * 218, MY + 8 + 196 + 16, "↑ 偏置 b（u = 0.02 × 12 步）", GREEN, 9)
f.text(70 + 2 * 218, MY + 8 + 196 + 2, f"L_{{aux}} {L0:.3f} → {L1:.3f}", 9.5, "start", "bold", BLUE)
f.text(70 + 2 * 218, MY + 8 + 196 + 18, "红 = 该 logit 被压低", 9, "start", "normal", MUTED)

# b. 谁改了谁
ry = c + 420
hsep(ry - 12)
H(60, ry + 6, "b. 每一步改的是前者哪个弱点（材料实测数字）", INK, 11.5)
rel = [("TC → +容量", ORANGE, "E0 收 5 个 = 公平份额的 2.5 倍，EP 要等最慢那张卡 → 容量封顶，张量形状固定",
        "代价：超出的 token 只走残差；cf 常取 1.0–1.25，MegaBlocks 块稀疏免丢且快 40%"),
       ("+容量 → aux loss", BLUE, "丢 token 是事后补救 → L_{aux} = α·E·Σf_{i}P_{i}，梯度把热门列 logit 压低（a 里红格）",
        "均衡 1.0、全塌约 3.6；代价：梯度和 LM 目标抢，α 大了伤 loss（Switch α = 1e-2）"),
       ("aux → 偏置", GREEN, "aux 梯度干扰 LM → 偏置 b 只加在选专家的分数上、不进反向，按负载过载减欠载增",
        "冒烟 MaxVio：不均衡 1.765 → aux 0.209 → 偏置 0.124；loss 也最低 0.2945"),
       ("TC → Expert-choice", PURPLE, "反过来每个专家挑 top-c 个 token：负载天然 = c，训练收敛快 2× 以上",
        "代价：t7 没专家要、t4 被两个专家要；E3 选 t4 要先看 t5–t8 的分数 → 因果文本偷看未来")]
for k, (nm, col, a_, b_) in enumerate(rel):
    yy = ry + 22 + k * 44
    f.rect(60, yy, 150, 36, col, "none", 0, 8, op=0.14)
    N(70, yy + 23, nm, col, 10.5, weight="bold")
    N(222, yy + 14, a_, INK, 10.5)
    N(222, yy + 31, b_, MUTED, 10)
N(222, ry + 22 + 4 * 44 + 8, "EC 泄漏实测：整序列 57%、跨块 15% 的位置受未来影响；块级 EC |Δlogit| = 0 → 只用在双向块内（⑤）", RED, 10, weight="bold")

# c. 门控细节 + d. 偏置步长
gy = ry + 230
hsep(gy - 12)
H(60, gy + 6, "c. 门控只用原分数：8 专家 top-2（示意数）", INK, 11.5)
sv = [0.675, 0.66, 0.35, 0.575, 0.2, 0.45, 0.3, 0.15]
bv = [0, -0.1, 0, 0, 0.05, 0, 0, 0]
sb = [round(a + b, 3) for a, b in zip(sv, bv)]
top_nb = sorted(range(8), key=lambda i: -sv[i])[:2]
top = sorted(range(8), key=lambda i: -sb[i])[:2]
for r_, (nm, vals_, kind, hot) in enumerate([("s = σ(ℓ)", sv, "attn", set(top_nb)), ("偏置 b", bv, "purple", set()), ("s + b", sb, "attn", set(top))]):
    yy = gy + 22 + r_ * 34
    N(124, yy + 15, nm, INK, 10.5, "end", "bold")
    f.vec(130, yy, vals_, kind=kind, cell=36, hot=hot, fmt="{:g}")
gs = [sv[i] / sum(sv[j] for j in top) for i in top]
N(430, gy + 37, "无偏置 top-2：E0、E1", MUTED, 10)
N(430, gy + 71, "E1 过载 → b_{1} = −0.1", PURPLE, 10, weight="bold")
N(430, gy + 105, "加偏置后 top-2：E0、E3", RED, 10, weight="bold")
N(60, gy + 140, f"g_{{0}} = {sv[0]}/({sv[0]}+{sv[3]}) = {gs[0]:.3f}，g_{{3}} = {gs[1]:.3f}：只用 s 在选中专家上重归一化", GREEN, 10.5, weight="bold")
f.verdict(60, gy + 162, False, "偏置漏进门控是最常见的实现错误（b 只管选谁）", 10.5)
# d. 计数器
DX0, DX1, DY0, DY1 = 720, 1120, gy + 36, gy + 150
H(640, gy + 6, "d. 偏置步长：M4 有界计数器 vs 固定步长（u = 0.001，按规则算）", INK, 11.5)
steps = 12
sgn = [1] * 8 + [-1] * 4
fx, cn, lgt8 = [0.0], [0.0], [0.0]
cnt = 0
for t in range(steps):
    fx.append(fx[-1] + 0.001 * sgn[t])
    lgt8.append(lgt8[-1] + 0.008 * sgn[t])
    if t > 0 and sgn[t] != sgn[t - 1]:
        cn.append(cn[-1] + 0.001 * sgn[t])
        cnt = 0
    else:
        cnt += 1
        cn.append(cn[-1] + 0.001 * min(cnt, 4) * sgn[t])
dx = lambda t: DX0 + t / steps * (DX1 - DX0)  # noqa: E731
dy = lambda v: DY1 - v / 0.07 * (DY1 - DY0)  # noqa: E731
f.rect(DX0, DY0, DX1 - DX0, DY1 - DY0, "none", "#C3C9D3", 1)
for v in (0, 0.02, 0.04, 0.06):
    N(DX0 - 6, dy(v) + 4, f"{v:g}", MUTED, 9, "end")
f.line(dx(8), DY0, dx(8), DY1, DARK, 1, dash=True)
N(dx(8) + 4, DY0 + 12, "第 9 步负载反向", DARK, 9)
for arr, col, lab in [(fx, GRAY, "固定小步 u"), (lgt8, RED, "固定大步 8u"), (cn, GREEN, "计数器：步长 u·min(n, 4)")]:
    poly([(dx(t), dy(v)) for t, v in enumerate(arr)], col, 2.2 if col == GREEN else 1.6)
N(dx(6) - 6, dy(cn[6]) - 10, f"6 步同向：{cn[6]:.3f}", GREEN, 9.5, "end", "bold")
N(dx(6) + 4, dy(fx[6]) - 5, f"{fx[6]:.3f}", GRAY, 9.5, "start", "bold")
N(dx(5) - 4, dy(lgt8[5]) - 2, "8u 过冲、来回抖", RED, 9.5, "end", "bold")
N(DX0, DY1 + 16, "步数 →；纵轴 = 偏置累计移动", MUTED, 9)
N(640, DY1 + 38, "反转时只做一次 u 的纠正并清零（不清零就退化成动量，平稳期越抖越大）", MUTED, 9.5)
N(640, DY1 + 56, "突变后恢复：计数器 61 步 · 固定大步 64 步 · 固定小步 > 100 步", GREEN, 10, weight="bold")
N(640, DY1 + 72, "DeepSeek-V3 固定 u = 0.001；计数器公式与 cap 原文未给，cap = 4 为课程取值", MUTED, 9.5)
y = y0 + H4 + 20

# ---------------- ⑤ 规模与模态 ----------------
H5 = 640
y0 = y
c = f.section(y, H5, "⑤ 专家切细只涨总参不涨激活；视觉 token 太像会一起挤爆专家，M4 让视觉块改用专家选 token、均衡只看文本",
              "A.6.3 · A.6.4 · A.6.5 · A.6.7")
H(60, c + 8, "a. 细粒度：宽 ÷ m、个数和 k 各 × m，激活参数不变，组合数暴增（m = 4，按 C(E, k) 算）")
for k, (E_, k_, w_, col) in enumerate([(16, 2, 4, GRAY), (64, 8, 1, BLUE)]):
    yy = c + 30 + k * 56
    N(60, yy + 16, f"E = {E_}，top-{k_}", col, 10.5, weight="bold")
    for e in range(E_):
        lit = e in ((3, 9) if E_ == 16 else (2, 7, 15, 22, 31, 40, 51, 60))
        f.rect(170 + e * (30 if w_ > 1 else 7.5), yy + 4, 24 if w_ > 1 else 6, 18, col if lit else "#E5E7EB", "none", 0, 1)
    N(660, yy + 16, f"组合数 C({E_},{k_}) = {math.comb(E_, k_):,}", col, 10.5, weight="bold")
N(170, c + 142, "两行亮的格子总宽相同 = 激活参数相同；DeepSeekMoE 再加 1 个共享专家放通识（Qwen3-MoE 去掉了共享）", MUTED, 10)
MX = 880
pe = 3 * 7168 * 5120
H(MX, c + 8, "b. M4 每层 384 路由 + 1 共享")
for k_ in range(385):
    r_, c_ = divmod(k_, 35)
    lit = k_ in (3, 77, 190, 301)
    f.rect(MX + c_ * 7.5, c + 24 + r_ * 7.5, 6.5, 6.5, GREEN if k_ == 384 else (BLUE if lit else "#E5E7EB"), "none", 0, 1)
N(MX, c + 120, "蓝 = 选中 4 个，绿 = 共享", MUTED, 9.5)
N(MX, c + 136, f"每专家 3×7,168×5,120 ≈ {pe / 1e6:.0f}M（估算）", INK, 9.5)
N(MX, c + 152, f"总 {385 * pe / 1e9:.1f}B · 激活 {5 * pe / 1e9:.2f}B（5/385）", BLUE, 10, weight="bold")
N(MX, c + 168, "热点上限 E/k：M4 = 96，课程 = 8", MUTED, 9.5)
N(MX, c + 184, "DeepSeek-V3：1 共享 + 256 路由 top-8", MUTED, 9.5)
N(MX, c + 200, "minimind-3-moe：4 专家 top-1，198M / 64M", MUTED, 9.5)

vy = c + 222
hsep(vy - 8)
H(60, vy + 10, "c. M4 视觉块：同图 token 隐藏状态余弦约 0.997，token-choice 会一起挤进同一个专家")
seq = ["t", "t", "v", "v", "v", "v", "v", "v", "t", "t"]
for side, (nm, col) in enumerate([("token-choice", RED), ("块级 Expert-Choice", GREEN)]):
    ox = 70 + side * 560
    sy_, ey_ = vy + 46, vy + 140
    f.text(ox, vy + 36, nm, 11.5, "start", "bold", col)
    for k_, tk in enumerate(seq):
        f.rect(ox + k_ * 26, sy_, 22, 20, *(KIND["purple"] if tk == "v" else KIND["emb"]), 1, 3)
        f.text(ox + k_ * 26 + 11, sy_ + 14, "图" if tk == "v" else "文", 9.5, "middle", "bold")
    for e in range(4):
        f.rect(ox + 20 + e * 62, ey_, 44, 22, *KIND["ffn"], 1.2, 3)
        f.text(ox + 42 + e * 62, ey_ + 15, f"E{e}", 10, "middle", "bold", BLUE)
    for k_, tk in enumerate(seq):
        if tk == "v":
            tgt = 0 if side == 0 else (k_ - 2) % 4
            f.line(ox + k_ * 26 + 11, sy_ + 20, ox + 42 + tgt * 62, ey_, col, 1)
    f.text(ox + 290, sy_ + 14, "视觉最大负载 3.64–3.99×（上限 4）" if side == 0 else "视觉最大负载 = 1.0×，热点率 0", 11, "start", "bold", col)
    f.text(ox + 290, sy_ + 34, "热点率 22–24%（k/E = 25%）" if side == 0 else "块内本就双向：无因果泄漏", 10.5, "start", color=MUTED)
    f.text(ox + 290, sy_ + 54, "序列 MaxVio 0.54–0.84" if side == 0 else "c_{B} = min(⌈k|B|/E⌉, |B|)，序列 MaxVio 0.21", 10.5, "start", color=MUTED)
    f.text(ox + 290, sy_ + 74, "块长 8 → 64：热点率 21.7% → 25.0%" if side == 0 else "先 ceil 再取 min，floor 会让小块分不到专家", 10.5, "start", color=MUTED)

ay = vy + 210
hsep(ay - 8)
H(60, ay + 10, "d. 均衡统计只算文本 token；再留小 α 的文本 aux 兜底（val 文本 MaxVio / val loss）")
for k, (nm, a_, b_) in enumerate([("块级 EC 下", 0.538, 0.145), ("token-choice 下", 0.448, 0.109)]):
    yy = ay + 30 + k * 34
    N(60, yy + 13, nm, INK, 10.5, weight="bold")
    for j, (lab, v, col) in enumerate([("含视觉", a_, RED), ("只算文本", b_, GREEN)]):
        f.rect(170, yy + j * 14, 300 * v, 12, col, "none", 0, 2, op=0.8)
        N(176 + 300 * v, yy + 10 + j * 14, f"{lab} {v}", col, 9.5, "start", "bold")
AX0, AX1, AY0, AY1 = 700, 1100, ay + 30, ay + 110
alphas = ["0", "1e-4", "1e-3", "1e-2"]
mv = [0.099, 0.145, 0.124, 0.107]
vl = [0.455, 0.449, 0.454, 0.489]
f.rect(AX0, AY0, AX1 - AX0, AY1 - AY0, "none", "#C3C9D3", 1)
ax_ = lambda j: AX0 + 40 + j * (AX1 - AX0 - 80) / 3  # noqa: E731
poly([(ax_(j), AY1 - (v - 0.09) / 0.07 * (AY1 - AY0)) for j, v in enumerate(mv)], BLUE, 2)
poly([(ax_(j), AY1 - (v - 0.44) / 0.06 * (AY1 - AY0)) for j, v in enumerate(vl)], RED, 2)
for j, a_ in enumerate(alphas):
    N(ax_(j), AY1 + 14, f"α = {a_}", MUTED, 9.5, "middle")
    N(ax_(j) - 6, AY1 - (mv[j] - 0.09) / 0.07 * (AY1 - AY0) + 4, f"{mv[j]}", BLUE, 9, "end", "bold")
    N(ax_(j) + 4, AY1 - (vl[j] - 0.44) / 0.06 * (AY1 - AY0) - 5, f"{vl[j]}", RED, 9, "start", "bold")
N(AX0 + 6, AY0 + 14, "蓝 = 文本 MaxVio · 红 = val loss", MUTED, 9)
N(AX0 + 6, AY0 + 30, "α 大了伤 loss", RED, 9.5, "start", "bold")
N(60, ay + 110, "原因：视觉分布一变就把文本路由的偏置推偏；EP 等的是最慢那张卡，所以盯每条序列的最大负载而不是 batch 平均", MUTED, 10)
y = y0 + H5 + 20

y = lineage_panel(f, y, "A3", "⑥")
finish(f, y, "A3", "账本：d_{h} 128、θ 10⁴、L 4K 时 18/64 对转不满 1 圈（算出）· s = 8，YaRN α 1、β 32，Llama 3.1 是 1 / 4 · "
       "温度 ×1.46 / ×1.63 / ×1.89 · M4 只转 64/256 维，V 用 192 维，误差 7.6e-2 → 1.4e-3 · 每层专家约 42.4B、激活约 0.55B（估算）· "
       "8×4 路由分数、aux 一步的 lr、偏置 u = 0.02 为示意，结果按规则现算 · MaxVio 1.765 / 0.209 / 0.124 · 视觉负载 3.99 倍 → 1.0 倍")

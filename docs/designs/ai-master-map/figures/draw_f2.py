"""F2 Scaling Law 与数值格式。数字照抄 map.json（F.3 / F.4）；曲线形状、玩具权重块等标“示意”，量化结果用代码算。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("F2", "贯穿例子：约 6×10²³ FLOPs 造多大模型、训多少 token；再把一个权重块（最大 2.4、含 30× 离群值）存成 INT4 / FP8 / FP4")
y = system_panel(f, y, "F2")


def cell(x, yy, w, h, s, fill, st, size=10.5, col=INK, sw=1.0):
    f.rect(x, yy, w, h, fill, st, sw, 3)
    if s != "":
        f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", "bold", col, halo=False)


def polyline(pts, col, sw=2, dash=False):
    d = ' stroke-dasharray="6 4"' if dash else ""
    f.out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{col}" stroke-width="{sw}"{d}/>')


# ================= ② N–D 平面 =================
H2 = 490
y0 = y
y = f.section(y, H2, "② 同为 ~6×10²³ FLOPs：Chinchilla 选 70B × 1.4T，Llama 3 选 8B × 15T，推理便宜 9 倍", "F.3.1 · F.3.2 · F.3.5")
PX0, PY0, PW, PH = 110, y + 20, 520, 330
nlo, nhi, dlo, dhi = 9, 12, 11, 13.5


def nx(n):
    return PX0 + PW * (math.log10(n) - nlo) / (nhi - nlo)


def dy_(d):
    return PY0 + PH - PH * (math.log10(d) - dlo) / (dhi - dlo)


f.rect(PX0, PY0, PW, PH, "#FFFFFF", "#C3C9D3", 1)
for e in (9, 10, 11, 12):
    f.text(nx(10 ** e), PY0 + PH + 15, ["1B", "10B", "100B", "1T"][e - 9], 10, "middle", "normal", MUTED)
for e in (11, 12, 13):
    f.text(PX0 - 6, dy_(10 ** e) + 4, ["100B", "1T", "10T"][e - 11], 10, "end", "normal", MUTED)
f.text(PX0 + PW / 2, PY0 + PH + 32, "参数 N（对数）", 10.5, "middle", "bold", MUTED)
f.text(PX0 - 44, PY0 + PH / 2, "训练 token D（对数）", 10.5, "middle", "bold", MUTED, rotate=-90)
for ratio, col, lab in [(20, GREEN, "D = 20N（Chinchilla 最优）"), (1875, PURPLE, "1,875 token/参数")]:
    pts = [(nx(n), dy_(ratio * n)) for n in [10 ** (nlo + i * 0.05) for i in range(61)] if 10 ** dlo <= ratio * n <= 10 ** dhi]
    polyline(pts, col, 1.4, dash=True)
    lx_, ly_ = pts[-1] if ratio == 20 else pts[0]
    f.text(lx_ - 6 if ratio == 20 else lx_ + 8, ly_ + (14 if ratio == 20 else 4), lab, 10, "end" if ratio == 20 else "start", "bold", col)
C0 = 5.88e23
iso = [(nx(n), dy_(C0 / 6 / n)) for n in [10 ** (nlo + i * 0.05) for i in range(61)] if 10 ** dlo <= C0 / 6 / n <= 10 ** dhi]
polyline(iso, ORANGE, 1.6)
f.text(iso[-1][0] - 4, iso[-1][1] - 8, "等算力线 6ND = 5.9×10²³", 10, "end", "bold", ORANGE)
pts_ = [("Chinchilla 70B / 1.4T", 70e9, 1.4e12, GREEN, 10, -8, "start"),
        ("Gopher 280B", 280e9, C0 / 6 / 280e9, RED, 10, -8, "start"),
        ("Llama 3 8B / 15T", 8e9, 15e12, PURPLE, 10, 4, "start"),
        ("LLaMA-7B / 1T（143 token/参数）", 7e9, 1e12, BLUE, 10, 4, "start")]
for nm, n, d, c, dx, ddy, anc in pts_:
    f.dot(nx(n), dy_(d), 6, c, c)
    f.text(nx(n) + dx, dy_(d) + ddy, nm, 10.5, anc, "bold", c)
bx, by_ = nx(1.3e9), dy_(1.4e11)
f.arrow(bx, by_, bx + PW / 3 * 0.73, by_ - PH / 2.5 * 0.27, RED, 1.6)
f.arrow(bx, by_, bx + PW / 3 * 0.5, by_ - PH / 2.5 * 0.5, GREEN, 1.6)
f.dot(bx, by_, 3.5, INK, INK)
f.text(bx + PW / 3 * 0.73 + 4, by_ - PH / 2.5 * 0.27 + 12, "Kaplan：算力 ×10 → N ×5.4、D ×1.9", 10, "start", "bold", RED)
f.text(bx + PW / 3 * 0.5 + 4, by_ - PH / 2.5 * 0.5 - 4, "Chinchilla：N、D 各 ×3.2", 10, "start", "bold", GREEN)

RX = 680
f.line(RX - 14, y - 4, RX - 14, y0 + H2 - 14, "#D5DAE1", 1, dash=True)
f.text(RX, y + 6, "同算力的两种选法，推理每 token 2N", 12, "start", "bold")
for k, (nm, n, d, c) in enumerate([("Chinchilla 70B", 70e9, 1.4e12, GREEN), ("Llama 3 8B", 8e9, 15e12, PURPLE)]):
    yy = y + 24 + k * 50
    f.text(RX, yy + 12, f"{nm}：训练 {6 * n * d:.1e} FLOPs".replace("e+23", "×10²³"), 10.5, "start", "bold", c)
    f.rect(RX, yy + 20, 2 * n / 1e9 * 2.2, 16, c, "none", 0, 3)
    f.text(RX + 2 * n / 1e9 * 2.2 + 6, yy + 33, f"推理 {2 * n / 1e9:.0f} GFLOP/token", 10.5, "start", "bold", c)
f.text(RX, y + 132, "推理请求 ≳10^{9} 次时，最优点明显往小模型、多 token 移", 10.5, "start", "normal", MUTED)
f.text(RX, y + 150, "过训练区仍可外推：Llama 3 8B 训到 15T loss 还在降", 10.5, "start", "normal", MUTED)

dy0 = y + 182
f.line(RX - 6, dy0 - 10, 1152, dy0 - 10, "#D5DAE1", 1, dash=True)
f.text(RX, dy0 + 6, "数据不够时重复训：第 k 遍数据还值几成新数据（示意）", 12, "start", "bold")
ep = [1, 2, 3, 4, 6, 8, 12, 16, 24, 32]
val = [1, 1, 0.98, 0.95, 0.75, 0.55, 0.3, 0.12, 0.04, 0.02]
for i, (e, v) in enumerate(zip(ep, val)):
    bx2 = RX + 6 + i * 44
    col = GREEN if e <= 4 else (ORANGE if e <= 12 else RED)
    f.rect(bx2, dy0 + 120 - v * 90, 30, v * 90, col, "none", 0, 2, op=0.85)
    f.text(bx2 + 15, dy0 + 136, f"{e}", 10, "middle", "normal", MUTED)
f.text(RX + 6, dy0 + 152, "第 k 遍（epoch）", 10, "start", "normal", MUTED)
f.text(RX + 6, dy0 + 172, "≤4 遍 ≈ 新数据", 11, "start", "bold", GREEN)
f.text(RX + 130, dy0 + 172, "≥16 遍价值趋零", 11, "start", "bold", RED)
f.text(RX + 6, dy0 + 192, "破墙：合成数据、混代码、放宽过滤阈值；D 换成有效量 D′", 10.5, "start", "normal", MUTED)
f.text(60, y0 + H2 - 16, "L(N,D) = E + A/N^{α} + B/D^{β}；Kaplan 偏向 N，因为没按 token 数调 LR 衰减长度", 10.5, "start", "normal", MUTED)
y = y0 + H2 + 20

# ================= ③ 超参迁移 =================
H3 = 400
y0 = y
y = f.section(y, H3, "③ 超参从小模型搬到大模型：µP 让最优 LR 不随宽度漂；或把最优 LR、batch 拟合成算力的幂律", "F.3.3 · F.3.4")
GX, GY, GW, GH = 80, y + 34, 240, 150


def lrcurve(x0, title, shift, ok):
    f.text(x0, GY - 14, title, 11.5, "start", "bold", GREEN if ok else RED)
    f.rect(x0, GY, GW, GH, "#FFFFFF", "#C3C9D3", 1)
    for k, (w, c) in enumerate([("宽 256", "#9DC3E6"), ("宽 1,024", BLUE), ("宽 4,096", "#1F4E79")]):
        opt = 0.5 - (k * shift)
        base = GY + GH - 50 + k * 16
        pts = [(x0 + GW * t, base - 110 * (t - opt) ** 2 * 3.2) for t in [i / 40 for i in range(41)]]
        pts = [(a, max(b, GY + 2)) for a, b in pts]
        polyline(pts, c, 1.8)
        mx_ = x0 + GW * opt
        f.dot(mx_, base, 3.5, c, c)
        f.text(x0 + GW + 6, GY + GH - 46 + k * 16, w, 9.5, "start", "bold", c)
    f.text(x0 + GW / 2, GY + GH + 14, "学习率（对数）", 10, "middle", "normal", MUTED)
    f.text(x0 - 6, GY + GH / 2, "loss", 10, "end", "normal", MUTED)


lrcurve(GX, "标准参数化 SP：越宽最优 LR 越小，要重调", 0.16, False)
lrcurve(GX + 330, "µP：三条曲线最低点对齐，直接搬", 0.0, True)
f.line(GX + 330 + GW * 0.5, GY, GX + 330 + GW * 0.5, GY + GH, GREEN, 1, dash=True)
f.text(GX, GY + GH + 40, "µP 三件套：隐藏层 Adam LR ∝ 1/width · 输出 logits × 1/width · 注意力用 1/d 不用 1/√d（曲线示意）", 10.5, "start", "bold")
f.chain(GX, GY + GH + 54, ["40M 代理模型搜参", "零调参搬到 GPT-3 6.7B", "只花预训练算力 7%", "比原超参更好"], GREEN, size=10.5)
f.text(GX, GY + GH + 104, "深度方向：Depth-µP 残差分支 × 1/√L", 10.5, "start", "normal", MUTED)
f.text(GX, GY + GH + 122, "Muon：更新乘 0.2·√max(A,B)（7,168×5,120 → 16.9）对齐 AdamW 的 RMS → 复用 Adam 超参", 10.5, "start", "normal", MUTED)

SX = 760
f.line(SX - 14, y - 4, SX - 14, y0 + H3 - 14, "#D5DAE1", 1, dash=True)
f.text(SX, y + 6, "DeepSeek LLM 拟合：η = 0.3118·C^{−0.125}，B = 0.2920·C^{0.3271}", 11, "start", "bold")
rows = [(1e20, "10^{20}"), (1e22, "10^{22}"), (1e24, "10^{24}")]
for k, (C, lab) in enumerate(rows):
    eta, B = 0.3118 * C ** -0.125, 0.2920 * C ** 0.3271
    yy = y + 26 + k * 40
    f.text(SX + 50, yy + 16, f"C = {lab}", 10.5, "end", "bold")
    f.rect(SX + 58, yy + 2, eta / 1e-3 * 120, 14, ORANGE, "none", 0, 2)
    f.text(SX + 62 + eta / 1e-3 * 120, yy + 13, f"η {eta:.1e}".replace("e-0", "e−"), 9.5, "start", "bold", ORANGE)
    f.rect(SX + 58, yy + 18, B / 2.1e7 * 200, 12, BLUE, "none", 0, 2)
    f.text(SX + 62 + B / 2.1e7 * 200, yy + 28, f"B {B / 1e6:.1f}M token", 9.5, "start", "bold", BLUE)
f.text(SX, y + 152, "算力越大：最优 LR 越小、batch 越大（7B / 67B 验证）", 10.5, "start", "bold", DARK)

cy0 = y + 176
f.text(SX, cy0, "临界 batch B_{crit} ≈ tr(Σ) / |G|^{2}（示意）", 11.5, "start", "bold")
for k, (nm, g, B) in enumerate([("训练早期", 50, "≈100"), ("后期 loss 更低", 12, "≈2,500")]):
    cx = SX + 60 + k * 190
    cyy = cy0 + 70
    import random
    random.seed(3 + k)
    for _ in range(26):
        f.dot(cx + random.gauss(0, 14), cyy + random.gauss(0, 14), 2, "#C3C9D3", GRAY, 0.6)
    f.arrow(cx, cyy, cx + g, cyy - g * 0.4, RED, 2)
    f.text(cx, cyy + 48, nm, 10.5, "middle", "bold")
    f.text(cx, cyy + 64, f"|G| {'大' if k == 0 else '小'} → B_{{crit}} {B}", 10, "middle", "bold", RED if k == 0 else GREEN)
f.text(SX, cy0 + 150, "灰点 = 单样本梯度噪声；所以早期小 batch、后期 ramp up", 10, "start", "normal", MUTED)
y = y0 + H3 + 20

# ================= ④ 涌现 / MoE / 测试时 =================
H4 = 380
y0 = y
y = f.section(y, H4, "④ 涌现多是度量造成的阶跃；MoE 把专家切细、只激活 2.4%；算力继续流向 RL 和推理时思考", "F.3.6 · F.3.7 · F.3.8")
EX, EY, EW, EH = 80, y + 30, 340, 170
f.text(EX - 20, y + 6, "同一模型族：每 token 对的概率 p 平滑上升（示意）", 11.5, "start", "bold")
f.rect(EX, EY, EW, EH, "#FFFFFF", "#C3C9D3", 1)


def sig(t):
    return 1 / (1 + math.exp(-t))


ps = [(i / 60, sig((i / 60 - 0.45) * 9)) for i in range(61)]
polyline([(EX + EW * t, EY + EH - EH * p) for t, p in ps], BLUE, 2)
polyline([(EX + EW * t, EY + EH - EH * p ** 10) for t, p in ps], RED, 2.2)
f.rect(EX + EW * 0.55, EY, EW * 0.2, EH, RED, "none", 0, 0, op=0.08)
f.text(EX + EW * 0.65, EY + EH + 14, "10^{22}–10^{23} FLOPs", 9.5, "middle", "bold", RED)
f.text(EX + 8, EY + EH + 30, "训练算力（对数）→", 10, "start", "normal", MUTED)
f.text(EX + EW * 0.35, EY + EH * 0.42, "对数似然 / 每 token 正确率 p", 10, "end", "bold", BLUE)
f.text(EX + EW * 0.92, EY + EH * 0.25, "精确匹配 p^{10}", 10, "end", "bold", RED)
f.text(EX - 20, EY + EH + 52, "答案 10 个 token 全对才算对 = p^{10}", 10.5, "start", "normal", MUTED)
f.text(EX - 20, EY + EH + 70, "p 从 0.7 到 0.9：精确匹配 0.03 → 0.35，像突然会了", 10.5, "start", "bold", RED)
f.text(EX - 20, EY + EH + 90, "Wei 2022 列 137 个涌现能力；换连续度量多数变平滑", 10.5, "start", "normal", MUTED)
f.text(EX - 20, EY + EH + 108, "预测下游两步：算力 → loss → 准确率 sigmoid", 10.5, "start", "bold", DARK)

MX = 500
f.line(MX - 14, y - 4, MX - 14, y0 + H4 - 14, "#D5DAE1", 1, dash=True)
f.text(MX, y + 6, "M4：384 个 routed 专家选 4 个 + 1 个 shared", 11.5, "start", "bold")
for i in range(384):
    r_, c_ = divmod(i, 32)
    hot = i in (37, 118, 205, 330)
    f.rect(MX + c_ * 10, y + 22 + r_ * 10, 8, 8, ORANGE if hot else "#E7EAEF", RED if hot else "#D5DAE1", 1.2 if hot else 0.5, 1)
f.rect(MX + 330, y + 22, 26, 116, KIND["ffn"][0], BLUE, 1.4, 3)
f.text(MX + 343, y + 84, "S", 11, "middle", "bold", BLUE)
f.text(MX, y + 160, "激活 / 总参 ≈ 66B / 2.74T ≈ 2.4%", 11, "start", "bold", ORANGE)
f.text(MX, y + 180, "细粒度：同宽度切成 G 份小专家，最优 G 随算力变大（常见 ≥8）", 10, "start", "normal", MUTED)
f.text(MX, y + 198, "专家数收益对数线性，模型越大越递减", 10, "start", "normal", MUTED)
for k, (g, n) in enumerate([(1, 1), (8, 8)]):
    yy = y + 216 + k * 30
    f.text(MX, yy + 14, f"G={g}", 10.5, "start", "bold", GREEN if k else GRAY)
    for j in range(n):
        w = 160 / n
        f.rect(MX + 40 + j * w, yy, w - 2, 18, KIND["ffn"][0] if k else "#E7EAEF", BLUE if k else GRAY, 1, 2)
    f.text(MX + 210, yy + 14, "1 个大专家" if not k else "8 个小专家，组合多 8 倍", 10, "start", "normal", MUTED)

TX = 900
f.line(TX - 14, y - 4, TX - 14, y0 + H4 - 14, "#D5DAE1", 1, dash=True)
f.text(TX, y + 6, "测试时算力：按难度分配", 11.5, "start", "bold")
for k, (nm, v, c) in enumerate([("best-of-N", 4, GRAY), ("自适应分配", 1, GREEN)]):
    yy = y + 24 + k * 34
    f.text(TX, yy + 14, nm, 10.5, "start", "bold", c)
    f.rect(TX + 76, yy + 2, v * 40, 16, c, "none", 0, 3)
    f.text(TX + 80 + v * 40, yy + 15, f"{v}×", 10.5, "start", "bold", c)
f.text(TX, y + 106, "同准确率省约 4×；部分题", 10.5, "start", "normal", MUTED)
f.text(TX, y + 122, "等价 14× 更大的模型", 10.5, "start", "bold", GREEN)
f.text(TX, y + 160, "后训练算力（占预训练）", 11.5, "start", "bold")
f.stacked(TX, y + 172, 230, 22, [(100, "#C3C9D3", "预训练"), (20, ORANGE, "mid"), (21, RED, "RL")], show_pct=False)
f.text(TX, y + 214, "M4：mid 20% + RL 21%，RL 未饱和", 10.5, "start", "bold", RED)
f.text(TX, y + 232, "RL 算力与思维长度一起涨，", 10.5, "start", "normal", MUTED)
f.text(TX, y + 248, "准确率对数线性上升（R1）", 10.5, "start", "normal", MUTED)
y = y0 + H4 + 20

# ================= ⑤ 低比特怎么存 =================
H5 = 590
y0 = y
y = f.section(y, H5, "⑤ 低比特怎么存：q = round(x/s)；scale 粒度越细越准，FP4 只有 8 个非负码，必须小块配 scale", "F.4.1 · F.4.2 · F.4.3")
row = [0.08, -0.12, 0.05, 0.10, -0.07, 3.0, 0.11, -0.09]
f.text(60, y + 6, "INT4 对称量化（玩具 8 个权重，第 6 个是 30× 离群值）", 12, "start", "bold")
QX = 200


def qrow(yy, label, vals, hot=(), kind="gray", col=INK, fmt="{:g}"):
    f.text(QX - 10, yy + 16, label, 10.5, "end", "bold", col)
    for i, v in enumerate(vals):
        cell(QX + i * 50, yy, 46, 24, fmt.format(v) if not isinstance(v, str) else v, KIND[kind][0], RED if i in hot else KIND[kind][1], 10)


qrow(y + 20, "原值 x", row, hot={5}, kind="emb")
s_t = 3.0 / 7
qt = [round(x / s_t) for x in row]
qrow(y + 52, "整张量 s=3/7：q", qt, hot={i for i in range(8) if i != 5}, kind="gray", col=RED)
g1 = row[:4]
s1 = max(map(abs, g1)) / 7
qg = [round(x / s1) for x in g1] + [round(x / s_t) for x in row[4:]]
qrow(y + 84, "分组 g=4：q", qg, hot={4, 6, 7}, kind="idx", col=GREEN)
f.text(QX + 410, y + 68, "7 个正常值全变 0", 10.5, "start", "bold", RED)
f.text(QX + 410, y + 92, f"组 1：s={s1:.4f}，4 个值保住", 10.5, "start", "bold", GREEN)
f.text(QX + 410, y + 108, "组 2 仍被离群值拖累", 10, "start", "normal", RED)
f.text(60, y + 132, "s = max|x| / (2^{b−1}−1)，还原 x ≈ s·q；实际 g = 128，每组 1 个 FP16 scale → 4.125 bit", 10.5, "start", "normal", MUTED)

fy = y + 164
f.line(48, fy - 12, 1152, fy - 12, "#D5DAE1", 1, dash=True)
f.text(60, fy + 6, "FP8 两种编码：[1, 2) 里的格点间距", 12, "start", "bold")
f.numberline(80, fy + 56, 460, 1.0, 2.0, 0.125, [(1.34, 1.375)], "E4M3：间距 0.125，最大相对误差 6.25%，最大值 448 → 前向权重 / 激活", BLUE, tick_labels=False)
f.numberline(80, fy + 118, 460, 1.0, 2.0, 0.25, [(1.34, 1.25)], "E5M2：间距 0.25，最大相对误差 12.5%，最大值 57,344 → 反向梯度", PURPLE, tick_labels=True)
f.text(600, fy + 6, "动态范围（log₂ 轴）", 12, "start", "bold")
lx0, lw = 620, 480


def l2(v):
    return lx0 + lw * (math.log2(v) + 17) / 34


for nm, lo, hi, c, yy in [("E4M3", 2 ** -9, 448, BLUE, fy + 30), ("E5M2", 2 ** -16, 57344, PURPLE, fy + 62)]:
    f.rect(l2(lo), yy, l2(hi) - l2(lo), 18, c, "none", 0, 3, op=0.75)
    f.text(l2(lo) - 6, yy + 14, nm, 10.5, "end", "bold", c)
    f.text(l2(hi) + 6, yy + 14, f"{hi:,}", 10, "start", "bold", c)
for e in (-16, -9, 0, 9, 16):
    f.text(l2(2 ** e), fy + 100, f"2^{{{e}}}", 9.5, "middle", "normal", MUTED)
f.text(600, fy + 128, "E4M3fn 没有 inf：不缩放超过 448 直接 NaN", 10.5, "start", "bold", RED)
f.text(600, fy + 146, "FP8 tensor core 峰值是 BF16 的 2 倍", 10.5, "start", "normal", MUTED)

py = fy + 186
f.line(48, py - 12, 1152, py - 12, "#D5DAE1", 1, dash=True)
f.text(60, py + 6, "FP4 E2M1 的 8 个非负码（另有对应负码）：块内先除 scale，再落到最近的码", 12, "start", "bold")
codes = [0, 0.5, 1, 1.5, 2, 3, 4, 6]
cx0, cw = 80, 70
f.line(cx0, py + 46, cx0 + 6 * cw, py + 46, GRAY, 1.2)
for c in codes:
    f.dot(cx0 + c * cw, py + 46, 5, ORANGE, ORANGE)
    f.text(cx0 + c * cw, py + 66, f"{c:g}", 10.5, "middle", "bold", ORANGE)
f.text(cx0 + 3 * cw, py + 84, "越往大越稀：4 和 6 之间没有码", 10, "middle", "normal", MUTED)
blk = [0.3, -0.9, 2.4, 1.1, -0.5, 0.7, -1.6, 0.15]


def fp4(v):
    return math.copysign(min(codes, key=lambda c: abs(c - abs(v))), v)


def e4m3(v):
    e = math.floor(math.log2(v))
    return round(v / 2 ** e * 8) / 8 * 2 ** e


s_mx = 2 ** math.ceil(math.log2(2.4 / 6))
s_nv = e4m3(2.4 / 6)
q_mx = [fp4(x / s_mx) * s_mx for x in blk]
q_nv = [fp4(x / s_nv) * s_nv for x in blk]
err = lambda q: math.sqrt(sum((a - b) ** 2 for a, b in zip(blk, q)) / sum(a * a for a in blk))
BX = 640
f.text(BX, py + 6, "同一块 8 个数（块最大 2.4），两种 FP4", 11, "start", "bold")
for r_, (nm, vals, col, kind) in enumerate([("原值", blk, INK, "emb"), (f"MXFP4 s=2^{{{int(math.log2(s_mx))}}}", q_mx, RED, "gray"),
                                            (f"NVFP4 s={s_nv:g}", q_nv, GREEN, "idx")]):
    yy = py + 18 + r_ * 30
    f.text(BX + 104, yy + 16, nm, 10, "end", "bold", col)
    for i, v in enumerate(vals):
        cell(BX + 110 + i * 50, yy, 46, 24, "2.4375" if v == 2.4375 else f"{v:.3g}", KIND[kind][0], RED if (i == 2 and r_ == 1) else KIND[kind][1], 9.5)
f.text(BX, py + 122, f"MXFP4：每 32 个 1 个 E8M0（2 的幂）：2.4/0.5=4.8 → 码 4 → 2.0（−17%）", 10, "start", "bold", RED)
f.text(BX, py + 138, f"块相对误差 {err(q_mx) * 100:.1f}%", 10, "start", "normal", RED)
f.text(BX, py + 160, f"NVFP4：每 16 个 1 个 E4M3（0.4 → {s_nv:g}）+ FP32 张量级 → 2.4375", 10, "start", "bold", GREEN)
f.text(BX, py + 176, f"块相对误差 {err(q_nv) * 100:.1f}%（玩具块，代码算）", 10, "start", "normal", GREEN)
f.text(60, py + 116, "每权重比特：INT4 g128 = 4.125 · MXFP4 = 4 + 8/32 = 4.25 · NVFP4 = 4 + 8/16 = 4.5", 10.5, "start", "bold", DARK)
f.text(60, py + 136, "M4：routed 专家用一维块 FP4、不加 Hadamard；部署时 lm_head、router、首尾层留高精度", 10.5, "start", "normal", MUTED)
y = y0 + H5 + 20

# ================= ⑥ 对比 =================
H6 = 420
y0 = y
y = f.section(y, H6, "⑥ 经典 vs 新做法：同一个输入，一个数字", "F.3.1 · F.3.3 · F.4.1 · F.4.2 · F.4.3")
L, R_ = 250, 700
f.text(L, y + 4, "经典做法", 12, "start", "bold", RED)
f.text(R_, y + 4, "新做法", 12, "start", "bold", GREEN)


def crow(yy, label, ids, draw_l, draw_r, lt, rt):
    f.text(60, yy + 16, label, 12, "start", "bold")
    f.text(60, yy + 34, ids, 9.5, "start", "normal", MUTED)
    draw_l(L, yy)
    draw_r(R_, yy)
    f.verdict(L, yy + 50, False, lt, 10.5)
    f.verdict(R_, yy + 50, True, rt, 10.5)


def modelbar(n, d, c):
    def g(x, yy):
        f.rect(x, yy + 8, n / 280e9 * 200, 12, c, "none", 0, 2)
        f.text(x + n / 280e9 * 200 + 6, yy + 18, f"N {n / 1e9:.0f}B", 10, "start", "bold", c)
        f.rect(x, yy + 22, d / 1.4e12 * 200, 12, c, "none", 0, 2, op=0.45)
        f.text(x + d / 1.4e12 * 200 + 6, yy + 32, f"D {d / 1e12:.2f}T" if d < 1e12 else f"D {d / 1e12:.1f}T", 10, "start", "bold", c)
    return g


crow(y + 16, "同算力造多大", "F.3.1", modelbar(280e9, C0 / 6 / 280e9, RED), modelbar(70e9, 1.4e12, GREEN),
     "Kaplan 偏 N：Gopher 280B 欠训练（D 按同算力推算）", "Chinchilla 70B：每参数 20 token，反超 Gopher")


def sp(x, yy):
    f.chain(x, yy + 6, ["每个规模重搜 LR"], RED, size=10.5)


def mup(x, yy):
    f.chain(x, yy + 6, ["40M 上搜一次", "6.7B 直接用"], GREEN, size=10.5)


crow(y + 86, "大模型调参", "F.3.3", sp, mup, "SP：最优 LR 随宽度漂，大模型调不起", "µTransfer：只花 7% 算力，还优于原超参")


def tens(ok):
    def g(x, yy):
        vals = [0, 0, 0, 0, 0, 7, 0, 0] if not ok else [5, -7, 3, 6, 0, 7, 0, 0]
        for i, v in enumerate(vals):
            cell(x + i * 34, yy + 6, 30, 22, f"{v}", KIND["idx"][0] if ok and i < 4 else "#F6F7F9", GREEN if ok and i < 4 else (RED if v == 0 else GRAY), 9.5)
    return g


crow(y + 156, "INT4 遇 30× 离群值", "F.4.1", tens(False), tens(True), "整张量 1 个 scale：7 个正常值全变 0", "分组 scale：离群值只拖累自己那一组")


def fp8(ok):
    def g(x, yy):
        if ok:
            for i in range(8):
                f.rect(x + i * 30, yy + 8, 26, 20, KIND["ffn"][0], BLUE, 1, 2)
            f.text(x + 250, yy + 22, "激活 1×128、权重 128×128 各一个 scale", 10, "start", "bold", BLUE)
        else:
            f.rect(x, yy + 8, 236, 20, "#F6F7F9", GRAY, 1, 2)
            f.rect(x + 150, yy + 8, 12, 20, RED, "none", 0, 0, op=0.7)
            f.text(x + 250, yy + 22, "1 列大 8× → 所有 token 少 3 位尾数", 10, "start", "bold", RED)
    return g


crow(y + 226, "FP8 训练", "F.4.2", fp8(False), fp8(True), "per-tensor + E5M2 梯度：长 CoT 模型掉点", "DeepSeek-V3 块缩放，梯度也用 E4M3：近乎无损、吞吐近 2×")


def blk4(ok):
    def g(x, yy):
        v = 2.4375 if ok else 2.0
        f.line(x, yy + 18, x + 300, yy + 18, GRAY, 1)
        for t in (2.0, 2.5, 3.0):
            f.text(x + (t - 1.8) / 1.4 * 300, yy + 34, f"{t:g}", 9, "middle", "normal", MUTED)
        f.dot(x + (2.4 - 1.8) / 1.4 * 300, yy + 18, 4.5, "#fff", INK)
        f.dot(x + (v - 1.8) / 1.4 * 300, yy + 18, 5, GREEN if ok else RED, GREEN if ok else RED)
        f.text(x + 310, yy + 22, f"2.4 → {v:.5g}" if ok else "2.4 → 2.0", 10.5, "start", "bold", GREEN if ok else RED)
    return g


crow(y + 296, "FP4 存块最大 2.4", "F.4.3", blk4(False), blk4(True), "MXFP4：2 的幂 scale，−17%", "NVFP4：E4M3 scale + 块长 16，+1.6%")
y = y0 + H6 + 20

y = lineage_panel(f, y, "F2", "⑦")
finish(f, y, "F2", "账本：Chinchilla 70B×1.4T=5.9×10^23 FLOPs ≈ Llama 3 8B×15T=7.2×10^23，推理 140 vs 16 GFLOP/token · Kaplan N∝C^0.73 vs Chinchilla C^0.5 · ≤4 epoch≈新数据、≥16 趋零 · "
       "µTransfer 40M→6.7B 花 7% · η=0.3118C^−0.125、B=0.2920C^0.3271 · 137 个涌现能力、p^10 阶跃为示意 · M4 激活 2.4% · 测试时省 4×、等价 14× · "
       "INT4 g128=4.125 bit · E4M3 6.25% / E5M2 12.5%，448 / 57,344 · FP4 块最大 2.4：MXFP4 2.0 vs NVFP4 2.4375（玩具块为示意，量化结果代码算）")

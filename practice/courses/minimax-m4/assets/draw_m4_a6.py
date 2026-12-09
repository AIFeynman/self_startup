"""A6 MoE 路由与模态分离均衡（第 07 课）：文本偏置路由、有界计数器、视觉块级 Expert-Choice、只用文本统计。
数字来自 M4 §2.4.1 / §4.2、spec/points.json（MOE-01~05）与第 07 课“论文数字 vs 本课结果”表；玩具数值标“示意”。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

E, K, D, F_ = 384, 4, 7168, 5120
TE, TK, SEED = 8, 2, 18
W = 1200
f = Fig(W, 2400, "MoE 负载均衡：384 个专家每 token 选 4 个，文本靠偏置、图片靠块内 Expert-Choice",
        "例子：“画出这张图里的猫：”+ 12 个视觉 token；玩具 E = 8、k = 2（M4：E = 384、k = 4 + 共享 1）")


def dashed(i=-1):
    f.out[i] = f.out[i].replace("/>", ' stroke-dasharray="6 4"/>')


def ellipse_mark(cx, cy, rx, ry, color):
    f.out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="{color}" stroke-width="1.6"/>')


# ================= ① 文本路由 =================
Y = 96
y = f.section(Y, 600, "① 文本路由：偏置 b_{e} 只决定“选谁”，门控权重仍用不加偏置的分数 s", "MOE-01")
cy = y + 120
f.rect(60, cy - 70, 16, 140, *KIND["emb"], 1.4)
f.text(68, cy - 78, "h_{i}", 13, "middle", "bold")
f.text(68, cy + 86, "[7,168]", 10, "middle", color=MUTED)
f.arrow(78, cy, 118, cy)
f.S = 12
mw, mh = f.matrix(130, cy - 52, D, E, "gray", "W_{r}", size=(56, 104))
f.text(158, cy + 80, "router 7,168 × 384", 10, "middle", color=MUTED)
f.text(158, cy + 94, f"= {D * E / 1e6:.2f}M 参数", 10, "middle", "bold", DARK)
f.arrow(190, cy, 232, cy, label="σ(·)")
rng = np.random.default_rng(3)
s384 = rng.beta(2, 5, 48)
top4 = {7, 19, 30, 41}
s384[[7, 19, 30, 41]] += 0.35
s384[[11, 26]] += 0.5
XS = 240
f.text(XS, cy - 66, "s_{i,e} = σ(ℓ_{i,e})：384 个专家各自打分（每格画 8 个）", 11.5, "start", "bold")
f.cells(XS, cy - 54, list(s384), cw=6, ch=16, gap=1, color=(63, 134, 204))
f.text(XS, cy - 18, "+ b_{e}（不求梯度，按负载每步调）", 11, "start", color=MUTED)
bias = np.zeros(48)
bias[[11, 26]] = -0.6
f.cells(XS, cy - 10, list(np.abs(bias) + 0.02), cw=6, ch=10, gap=1, color=(138, 148, 166), vmax=0.6)
for j in (11, 26):
    f.text(XS + j * 7 + 3, cy + 14, "−", 12, "middle", "bold", RED)
f.text(XS, cy + 34, "s + b 选 Top-4（红框）：过载的 2 个专家被偏置压下去", 11, "start", "bold", RED)
f.cells(XS, cy + 42, list(s384 + bias), cw=6, ch=16, gap=1, color=(63, 134, 204), hot=top4, vmax=float(s384.max()))
f.text(XS, cy + 80, "门控只取这 4 个的 s：g = γ·s / Σ s", 11, "start", "bold", GREEN)
EX = 616
gs = [0.31, 0.27, 0.23, 0.19]
for n, gv in enumerate(gs):
    yy = cy - 92 + n * 40
    f.box(EX, yy, 128, 30, "ffn", 6)
    f.text(EX + 8, yy + 20, f"#{[56, 152, 240, 328][n]}", 11.5, "start", "bold")
    f.text(EX + 120, yy + 20, f"× g = {gv}", 11, "end", "bold", GREEN)
f.arrow(XS + 340, cy + 50, EX - 4, cy + 46, GREEN, 1.4)
f.box(EX, cy + 72, 128, 30, "purple", 6)
f.text(EX + 64, cy + 92, "共享专家 × 1", 11.5, "middle", "bold")
f.text(EX + 64, cy + 118, "每专家 FFN 7,168→5,120→7,168", 10, "middle", color=MUTED)
f.plus(800, cy)
for n in range(4):
    f.line(EX + 128, cy - 77 + n * 40, 789, cy - 4, "#9AA3B2", 1)
f.line(EX + 128, cy + 87, 789, cy + 6, "#9AA3B2", 1)
f.arrow(811, cy, 838, cy)
f.rect(842, cy - 70, 16, 140, *KIND["emb"], 1.4)
f.text(850, cy - 78, "y_{i}", 13, "middle", "bold")
gy = cy + 150
f.path(f"M850 {cy + 72} V {gy} H 158 V {cy + 102}", GREEN, 1.5)
dashed()
f.arrow(158, cy + 112, 158, cy + 102, GREEN, 1.5)
f.text(480, gy - 7, "反向：梯度经 g 里的 s 流回 W_{r}；b_{e} 不在计算图里，不扭曲梯度", 11.5, "middle", "bold", GREEN)

RX = 892
f.line(RX - 14, y + 4, RX - 14, y + 300, "#D5DAE1", 1, dash=True)
f.text(RX, y + 14, "b_{e} 的生命周期", 12.5, "start", "bold")
f.chain(RX, y + 26, ["数本步文本负载", "过载 −、欠载 +"], ORANGE, gap=22, size=11)
f.text(RX, y + 70, "不经反向传播；推理时冻结，只参与 TopK", 10.5, color=MUTED)
f.text(RX, y + 108, "对照：均衡信号走哪条路", 12.5, "start", "bold")
for k_, (lab, aux) in enumerate([("Switch / GShard", True), ("M4（Wang 2024）", False)]):
    bx = RX + k_ * 136
    f.grid(bx + 30, y + 150, 46, 46, "gray", 3, 3)
    f.text(bx + 53, y + 178, "W_{r}", 11.5, "middle", "bold")
    f.text(bx + 53, y + 138, lab, 10.5, "middle", "bold")
    f.arrow(bx + 18, y + 228, bx + 40, y + 200, GREEN, 1.4)
    f.text(bx + 14, y + 242, "LM 梯度", 10, "middle", color=GREEN)
    if aux:
        f.arrow(bx + 92, y + 228, bx + 68, y + 200, RED, 1.4)
        f.text(bx + 96, y + 242, "aux 梯度", 10, "middle", color=RED)
        f.text(bx + 53, y + 268, "✗ 两股梯度抢 W_{r}", 10.5, "middle", "bold", RED)
    else:
        f.rect(bx + 84, y + 158, 26, 30, *KIND["gray"], 1.2)
        f.text(bx + 97, y + 178, "b", 11, "middle", "bold")
        f.text(bx + 53, y + 268, "✓ 均衡走 b_{e}", 10.5, "middle", "bold", GREEN)
f.text(RX, y + 292, "M4 仍留一个小 aux loss（见 ④）", 10.5, color=MUTED)

ty = y + 334
f.line(50, ty - 16, 1150, ty - 16, "#D5DAE1", 1, dash=True)
f.text(50, ty, "数值例子（示意，E = 8、k = 2）：专家 0、1 前几步过载，偏置已被压低", 12.5, "start", "bold")
s = np.array([0.82, 0.79, 0.35, 0.74, 0.20, 0.51, 0.66, 0.28])
b = np.array([-0.10, -0.12, 0.02, 0.03, 0.05, 0.04, 0.00, 0.06])
sb = s + b
sel = sorted(np.argsort(-sb)[:TK], key=lambda e: -s[e])
sel0 = list(np.argsort(-s)[:TK])
VX, C = 150, 40
rows = [("s = σ(ℓ)", s, "ffn", set(sel0), "不加偏置会选 #0、#1"),
        ("b_{e}", b, "gray", set(), ""),
        ("s + b", sb, "idx", set(sel), f"加偏置后选 #{sel[0]}、#{sel[1]}")]
for r_, (lab, v, kind, hot, note) in enumerate(rows):
    yy = ty + 20 + r_ * 44
    f.vec(VX, yy, [round(x, 2) for x in v], kind=kind, cell=C, name=lab, fmt="{:+.2f}" if kind == "gray" else "{:.2f}", hot=hot)
    if note:
        f.text(VX + 8 * C + 14, yy + 26, note, 11.5, "start", "bold", RED if r_ == 2 else MUTED)
for e_ in range(8):
    f.text(VX + e_ * C + C / 2, ty + 160, f"#{e_}", 10, "middle", color=MUTED)
gx = 760
g_ok = s[sel] / s[sel].sum()
g_bad = sb[sel] / sb[sel].sum()
f.text(gx, ty + 20, f"✓ 门控用 s 归一化（#{sel[0]} {s[sel[0]]:.2f}、#{sel[1]} {s[sel[1]]:.2f}）", 12, "start", "bold", GREEN)
f.vec(gx + 60, ty + 30, [round(x, 3) for x in g_ok], kind="idx", cell=56, fmt="{:.3f}")
f.text(gx + 52, ty + 64, "g", 12, "end", "bold")
f.text(gx + 190, ty + 64, f"#{sel[0]} 仍是主力 ✓", 11.5, "start", "bold", GREEN)
f.text(gx, ty + 116, "✗ 若把偏置漏进门控：用 s + b 归一化", 12, "start", "bold", RED)
f.vec(gx + 60, ty + 126, [round(x, 3) for x in g_bad], kind="emb", cell=56, fmt="{:.3f}", hot={0, 1})
f.text(gx + 52, ty + 160, "g", 12, "end", "bold")
f.text(gx + 190, ty + 160, "主次颠倒", 11.5, "start", "bold", RED)
for k_, e_ in enumerate(sel):
    f.text(gx + 88 + k_ * 56, ty + 96, f"#{e_}", 10, "middle", color=MUTED)
    f.text(gx + 88 + k_ * 56, ty + 192, f"#{e_}", 10, "middle", color=MUTED)
f.text(VX, ty + 196, "γ 未公布（DeepSeek-V3 开源配置 2.5）；本例取 γ = 1", 10.5, color=MUTED)

# ================= ② 有界计数器 =================
Y = 716
y = f.section(Y, 430, "② 偏置怎么调：同向连续不均衡步长阶梯上升，方向一反转就纠正一次并清零", "MOE-02")
u, cap = 1e-3, 4
dirs = [-1] * 6 + [1, -1, 1, -1, 1, -1, 1, -1]
cnt, bc, bf, steps, cnts, bcs, bfs = 0, 0.0, 0.0, [], [], [], []
for d in dirs:
    same = cnt == 0 or (d > 0) == (cnt > 0)
    if same:
        cnt = max(-cap, min(cap, cnt + d))
        st = u * abs(cnt) * d
    else:
        cnt, st = 0, u * d
    bc += st
    bf += u * d
    steps.append(st), cnts.append(cnt), bcs.append(bc), bfs.append(bf)
N = len(dirs)
LX, CWD = 190, 34
f.text(48, y + 10, "u = 10^{-3}、上限 C = 4（第 07 课逐步算例）；专家 0 前 6 步过载，第 7 步起过载/欠载交替", 11.5, color=MUTED)
r1, r2, r3 = y + 34, y + 80, y + 236
f.text(LX - 10, r1 + 18, "本步负载", 11.5, "end", "bold")
f.text(LX - 10, r2 + 40, "计数器 n_{e}", 11.5, "end", "bold")
f.text(LX - 10, r3 + 30, "本步步长 ×10^{-3}", 11.5, "end", "bold")
for t, d in enumerate(dirs):
    x = LX + t * CWD
    over = d < 0
    f.rect(x, r1, CWD - 4, 26, "#FCD5D3" if over else "#DCEBFA", RED if over else BLUE, 1, 4)
    f.text(x + CWD / 2 - 2, r1 + 18, "过载" if over else "欠载", 10, "middle", "bold", RED if over else BLUE)
    f.text(x + CWD / 2 - 2, r1 - 4, f"{t + 1}", 9.5, "middle", color=MUTED)
    c = cnts[t]
    mid = r2 + 44
    f.rect(x + 6, mid - (max(c, 0)) * 11 if c > 0 else mid, CWD - 16, max(abs(c) * 11, 1.5), ORANGE if c else "#C3C9D3")
    f.text(x + CWD / 2 - 2, mid + (c * -11) + (-4 if c > 0 else 12) if c else mid - 4, f"{c:+d}" if c else "0", 10, "middle", "bold",
           RED if (t > 0 and c == 0) else DARK)
    sv = abs(steps[t]) / u
    f.rect(x + 6, r3 + 46 - sv * 10, CWD - 16, sv * 10, GREEN if t < 6 else "#9CD3A9")
    f.text(x + CWD / 2 - 2, r3 + 42 - sv * 10, f"{sv:g}", 10, "middle", "bold")
f.line(LX, r2 + 44, LX + N * CWD, r2 + 44, "#8A94A6", 1)
f.text(LX + 6 * CWD + 14, r2 + 124, "↑ 第 7 步反转：纠正 1 次、清零", 10.5, "start", "bold", RED)
f.text(LX + 4.5 * CWD, r2 + 124, "触到上限 C = 4 不再加", 10.5, "middle", color=MUTED)
f.text(LX + 3 * CWD, r3 + 66, "6 步共挪 0.018（固定步长 0.006）", 11, "middle", "bold", GREEN)
f.text(LX + 10 * CWD, r3 + 66, "交替期步长 = u，抖动和固定小步长一样", 11, "middle", "bold", GREEN)
PX, PW, PY, PH = 720, 420, y + 30, 230
f.text(PX, PY - 4, "分布突变后：b_{e} 要挪到 −0.0195 才均衡（示意）", 12, "start", "bold")
f.rect(PX, PY + 6, PW, PH - 30, "#FFFFFF", "#D5DAE1", 1)
target = -0.0195


def sim(mode, uu, n=34):
    b_, c_, out = 0.0, 0, [0.0]
    for _ in range(n):
        d = 1 if b_ < target else -1
        if mode == "fixed":
            b_ += uu * d
        else:
            same = c_ == 0 or (d > 0) == (c_ > 0)
            if same:
                c_ = max(-cap, min(cap, c_ + d))
                b_ += uu * abs(c_) * d
            else:
                c_, b_ = 0, b_ + uu * d
        out.append(b_)
    return out


curves = [("固定 u", sim("fixed", u), "#8A94A6"), ("固定 4u", sim("fixed", 4 * u), RED), ("M4 计数器 u、C = 4", sim("cnt", u), GREEN)]
lo_, hi_ = -0.03, 0.002
px_ = lambda t: PX + 10 + t * (PW - 20) / 34
py_ = lambda v: PY + 10 + (hi_ - v) / (hi_ - lo_) * (PH - 40)
f.line(PX, py_(target), PX + PW, py_(target), DARK, 1, dash=True)
f.text(PX + PW - 4, py_(target) - 5, "均衡点", 10, "end", "bold", DARK)
for nm, cv, col in curves:
    d_ = "M" + " L".join(f"{px_(t):.1f} {py_(v):.1f}" for t, v in enumerate(cv))
    f.path(d_, col, 2.0)
for k_, (nm, cv, col) in enumerate(curves):
    lx = PX + k_ * 140
    f.line(lx, PY + PH + 2, lx + 22, PY + PH + 2, col, 2.4)
    f.text(lx + 28, PY + PH + 6, nm, 10.5, "start", "bold", col)
f.text(px_(6), py_(-0.003), "计数器 7 步到", 10.5, "start", "bold", GREEN)
f.text(px_(21), py_(-0.0105), "固定 u：20 步才到", 10.5, "start", "bold", "#6B7280")
f.text(px_(10), py_(-0.0275), "固定 4u 一直 ±4×10^{-3} 抖；计数器只抖 ±10^{-3}", 10.5, "start", "bold", RED)
f.text(PX + PW, PY + PH - 12, "横轴 0–34 步；纵轴 b_{e}", 10, "end", color=MUTED)
f.text(PX, PY + PH + 34, "第 07 课实测（冻结模型回放）：cap 1 → 4，恢复 27 → 12 步", 11.5, "start", "bold", GREEN)
f.text(PX, PY + PH + 54, "代价：平稳期振荡 2.8×10^{-3} → 5.3×10^{-3}", 11.5, "start", "bold", RED)
f.text(PX, PY + PH + 74, "前人：Wang 2024 / DeepSeek-V3 固定步长 u·sign(c̄ − c_{e})", 10.5, color=MUTED)
f.text(48, Y + 414, "像恒温器：一直偏热就越调越快，一旦过冲就立刻回拨；M4 没公布 u、C 与纠正量，本图按第 07 课的字面实现。", 11, color=MUTED)

# ================= ③ 视觉块级 Expert-Choice =================
Y = 1166
y = f.section(Y, 690, "③ 视觉 token 太像，会挤进同 2 个专家；块内改由每个专家各挑 c_{B} 个", "MOE-03")
txt1 = list("画出这张图里的猫：")
txt2 = list("是只橘猫")
nv = 12
SX, TW = 70, 34
seq = [("t", c) for c in txt1] + [("v", f"v{i + 1}") for i in range(nv)] + [("t", c) for c in txt2]
for i, (kind, lab) in enumerate(seq):
    x = SX + i * TW
    f.box(x, y + 20, TW - 4, 28, "purple" if kind == "v" else "emb", 4, sw=1.2)
    f.text(x + TW / 2 - 2, y + 39, lab, 11 if kind == "t" else 10, "middle", "bold")
vx0, vx1 = SX + len(txt1) * TW, SX + (len(txt1) + nv) * TW - 4
f.path(f"M{vx0} {y + 14} V {y + 6} H {vx1} V {y + 14}", PURPLE, 1.4)
f.text((vx0 + vx1) / 2, y + 2, "视觉块 B：最大连续视觉段，|B| = 12，块内双向注意力", 11, "middle", "bold", PURPLE)
for i in range(3):
    x = SX + i * TW + TW / 2
    f.curve(x + TW * 2, y + 52, x, y + 52, bend=-12, color="#CC5B83", sw=1)
f.text(SX + 2 * TW, y + 82, "文本因果：只看左边", 10.5, "middle", "bold", "#CC5B83")
nx = SX + len(seq) * TW + 20
f.text(nx, y + 30, "c_{B} = min(⌈k|B|/E⌉, |B|)", 12, "start", "bold")
f.text(nx, y + 50, f"= min(⌈2·12/8⌉, 12) = 3", 12, "start", "bold", DARK)

rng = np.random.default_rng(SEED)
base = np.array([0.30, 0.42, 0.86, 0.35, 0.25, 0.80, 0.38, 0.28])
S_ = np.clip(base[:, None] + rng.normal(0, 0.04, (TE, nv)) + rng.normal(0, 0.08, nv)[None, :], 0.02, 0.99)
tc = np.zeros_like(S_, dtype=bool)
for j in range(nv):
    tc[np.argsort(-S_[:, j])[:TK], j] = True
cB = min(math.ceil(TK * nv / TE), nv)
ec = np.zeros_like(tc)
for e_ in range(TE):
    ec[e_, np.argsort(-S_[e_])[:cB]] = True
MY = y + 130
CW2, CH2 = 24, 22
for p_, (name, M, sub, col) in enumerate([("token-choice：每列（token）挑 2 个专家", tc, "常规 MoE（Switch、DeepSeek-V3）；M4 文本仍用", RED),
                                          ("块级 Expert-Choice：每行（专家）挑 c_{B} = 3 个 token", ec, "M4：只在视觉块内用", GREEN)]):
    mx = 110 + p_ * 560
    f.text(mx - 40, MY - 18, name, 12.5, "start", "bold", col)
    f.text(mx - 40, MY - 2, sub, 10.5, "start", color=MUTED)
    vals = list(S_.flatten())
    hot = {int(i) for i in np.flatnonzero(M.flatten())}
    f.cells(mx, MY + 8, vals, cw=CW2, ch=CH2, gap=2, cols=nv, color=(124, 92, 196), hot=hot, vmax=1.0)
    for e_ in range(TE):
        f.text(mx - 6, MY + 8 + e_ * (CH2 + 2) + 15, f"#{e_}", 10, "end", color=MUTED)
    for j in range(nv):
        f.text(mx + j * (CW2 + 2) + CW2 / 2, MY + 8 + TE * (CH2 + 2) + 12, f"v{j + 1}", 9, "middle", color=MUTED)
    loads = M.sum(1)
    bx = mx + nv * (CW2 + 2) + 14
    f.text(bx, MY + 2, "专家负载", 10.5, "start", "bold")
    for e_ in range(TE):
        yy = MY + 8 + e_ * (CH2 + 2) + 3
        f.rect(bx, yy, loads[e_] * 7, CH2 - 6, RED if loads[e_] > cB else (GREEN if p_ else "#9AA3B2"))
        f.text(bx + loads[e_] * 7 + 4, yy + 13, f"{int(loads[e_])}", 10, "start", "bold")
    f.line(bx + cB * 7, MY + 6, bx + cB * 7, MY + 8 + TE * (CH2 + 2), DARK, 1, dash=True)
    cov = M.sum(0)
    ry_ = MY + 8 + TE * (CH2 + 2) + 22
    f.text(mx - 6, ry_ + 12, "被选次数", 10, "end", color=MUTED)
    for j in range(nv):
        c_ = int(cov[j])
        f.rect(mx + j * (CW2 + 2), ry_, CW2, 16, "#FFFFFF" if c_ == 0 else "#ECE6FA", RED if c_ == 0 else PURPLE, 1.2 if c_ == 0 else 0.6, 3)
        f.text(mx + j * (CW2 + 2) + CW2 / 2, ry_ + 12, str(c_), 10, "middle", "bold", RED if c_ == 0 else PURPLE)
    if p_ == 0:
        f.verdict(mx - 40, ry_ + 44, False, f"#2、#5 各收 {int(loads.max())} 个 = 公平份额 3 的 4 倍（上限 E/k）", 11.5)
    else:
        nz = int((cov == 0).sum())
        f.verdict(mx - 40, ry_ + 44, True, "每个专家恰好 3 个：负载上界由构造保证", 11.5)
        f.text(mx - 22, ry_ + 64, f"代价：{nz} 个 token 没被任何专家选中 → g = 0，只走共享专家与残差", 10.5, "start", color=RED)
my2 = MY + 8 + TE * (CH2 + 2) + 120
f.text(48, my2, "放到 M4 实际尺寸（示意：一张图 |B| = 1,024 个视觉 token）", 12.5, "start", "bold")
cBm = min(math.ceil(K * 1024 / E), 1024)
fair = K * 1024 / E
f.chain(60, my2 + 12, [f"公平份额 4·1,024/384 = {fair:.1f}", f"token-choice 最坏：1 个专家收 1,024 = {1024 / fair:.0f}×", f"块级 EC：每专家 ≤ c_{{B}} = {cBm}"], PURPLE, gap=24, size=11.5)
ly = my2 + 60
f.text(48, ly, "为什么只在视觉块内用：Expert-Choice 要先看完一组 token 才排名，组跨进文本就偷看了未来", 12.5, "start", "bold")
scopes = [("整条序列一组（Zhou 2022 原版）", 0, len(seq), "57% 被检位置泄漏", RED),
          ("跨块合并成一组", 0, len(seq) - 2, "15% 泄漏", RED),
          ("M4：每个视觉块单独一组", len(txt1), len(txt1) + nv, "泄漏 0（块内本就双向）", GREEN)]
for r_, (nm, a, b_, res, col) in enumerate(scopes):
    yy = ly + 16 + r_ * 30
    f.text(300, yy + 15, nm, 11, "end", "bold")
    for i, (kind, _) in enumerate(seq):
        x = 312 + i * 18
        inside = a <= i < b_ and (r_ != 1 or True)
        f.rect(x, yy + 3, 15, 14, KIND["purple" if kind == "v" else "emb"][0], KIND["purple" if kind == "v" else "emb"][1], 0.6, 2)
    x0, x1 = 312 + a * 18 - 2, 312 + b_ * 18 - 1
    f.rect(x0, yy, x1 - x0, 20, "none", col, 1.8, 4)
    f.text(312 + len(seq) * 18 + 12, yy + 15, res, 11.5, "start", "bold", col)
f.text(312, ly + 118, "粉 = 文本、紫 = 视觉，框 = 一起排名的组；泄漏率为第 07 课本机预跑（不该看到的位置 |Δlogit| > 0 的比例）", 10.5, color=MUTED)

# ================= ④ 只用文本统计 =================
Y = 1876
y = f.section(Y, 400, "④ 驱动 b_{e} 和 aux loss 的负载只数文本：视觉的扎堆不会把文本路由带偏", "MOE-04 · MOE-05")
txtl = np.array([6, 7, 6, 5, 6, 7, 5, 6])
visl = np.array([0, 0, 12, 0, 0, 12, 0, 0])
nxt_bad = np.array([7, 8, 2, 6, 7, 2, 8, 8])
nxt_ok = np.array([6, 6, 6, 6, 6, 6, 6, 6]) + np.array([0, 1, 0, -1, 0, 0, -1, 1])
HX = 70


def hist(x, y0, a, bb=None, title="", col=BLUE, sub="", hot=()):
    f.text(x, y0, title, 12, "start", "bold")
    base_ = y0 + 110
    for e_ in range(8):
        bx = x + e_ * 26
        h1 = a[e_] * 4.5
        f.rect(bx, base_ - h1, 20, h1, RED if e_ in hot else col)
        if bb is not None and bb[e_]:
            h2 = bb[e_] * 4.5
            f.rect(bx, base_ - h1 - h2, 20, h2, "#B9A5E8", PURPLE, 0.8)
        f.text(bx + 10, base_ + 12, f"#{e_}", 9, "middle", color=MUTED)
    f.line(x - 4, base_, x + 8 * 26, base_, "#8A94A6", 1)
    if sub:
        f.text(x, base_ + 30, sub, 11, "start", "bold", col if col != BLUE else GREEN)


hist(HX, y + 10, txtl, visl, "✗ 统计含视觉：本步负载", BLUE)
f.text(HX + 216, y + 50, "紫 = 视觉的 TopK(s+b) 计数", 10, "start", color=PURPLE)
f.arrow(HX + 216, y + 76, HX + 274, y + 76, RED, 1.4, "压低 #2、#5")
hist(HX + 300, y + 10, nxt_bad, None, "下一步文本负载（示意）", BLUE, "", hot={2, 5})
f.text(HX + 300, y + 150, "文本 MaxVio：0.538（第 07 课冒烟）", 11.5, "start", "bold", RED)
hist(HX, y + 184, txtl, None, "✓ 只数文本：本步负载", BLUE)
f.arrow(HX + 216, y + 250, HX + 274, y + 250, GREEN, 1.4, "b_{e} 只按文本调")
hist(HX + 300, y + 184, nxt_ok, None, "下一步文本负载（示意）", GREEN)
f.text(HX + 300, y + 324, "文本 MaxVio：0.145（第 07 课冒烟）", 11.5, "start", "bold", GREEN)
AX = 700
f.line(AX - 20, y + 4, AX - 20, y + 260, "#D5DAE1", 1, dash=True)
f.text(AX, y + 10, "仍留一个小 aux loss（也只数文本）：α 大了伤 loss", 12, "start", "bold")
alphas = ["0", "1e-4", "1e-3", "1e-2"]
loss = [0.455, 0.449, 0.454, 0.489]
mv = [0.099, 0.145, 0.124, 0.107]
f.text(AX, y + 40, "val loss", 11, "start", "bold")
f.bars(AX, y + 50, [v - 0.44 for v in loss], labels=alphas, bw=34, hmax=80, color="#9AA3B2", vmax=0.05, fmt="", gap=20, hot={3})
for k_, v in enumerate(loss):
    f.text(AX + k_ * 54 + 17, y + 130 - (v - 0.44) / 0.05 * 80 - 4, f"{v:.3f}", 9.5, "middle", "bold")
f.text(AX + 230, y + 40, "文本 MaxVio", 11, "start", "bold")
f.bars(AX + 230, y + 50, mv, labels=alphas, bw=34, hmax=80, color=BLUE, vmax=0.16, fmt="{:.3f}", gap=20)
f.text(AX, y + 164, "第 07 课冒烟扫 α（loss 轴从 0.44 起）；M4 未公布 α", 10.5, color=MUTED)
f.text(AX, y + 192, "对照 Switch / GShard：aux loss 是主力，α 大才压得住", 11, "start", "bold", RED)
f.text(AX, y + 212, "DeepSeek-V3 / M4：偏置是主力，aux 只防极端", 11, "start", "bold", GREEN)

# ================= 账本 =================
LY = 2296
f.box(30, LY, W - 60, 80, "gray", 10)
f.text(48, LY + 26, "账本", 14, "start", "bold")
f.text(48, LY + 50, f"E = 384 · k = 4 + 1 共享 · 专家 FFN 7,168→5,120 · router 7,168×384 = {D * E / 1e6:.2f}M", 12)
f.text(530, LY + 50, "文本 g = γ·s/Σs，b_{e} 只进 TopK · 视觉 c_{B} = min(⌈k|B|/E⌉, |B|)", 12)
f.text(48, LY + 70, "计数器 u、C、γ、α 均未公布；②④ 的负载与 b_{e} 轨迹为示意，实测数字来自第 07 课冒烟（8 专家 top-2）", 11, color=MUTED)

print(f.save(Path(__file__).with_name("m4-a6.svg")))

"""A7 Muon 优化器与训练配方（第 06 课）：正交化怎么做、10 步 NS 新系数、RMS 对齐、参数分组、语义切块、Norm 与 WSD。
数字来自 M4 §2.3 / §4.2 / 附录 C 表 3、spec/points.json（MUON-01~05、TRAIN-01/02）与 lib/optim.py 的系数出处；
σ 映射、RMS 均为本脚本用 numpy 按标量多项式 / SVD 算出；标“示意”的是自造的谱或曲线形状。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

NS5 = [(3.4445, -4.7750, 2.0315)] * 5
DSV4 = [(3.4445, -4.7750, 2.0315)] * 8 + [(2.0, -1.5, 0.5)] * 2
M4 = [(4.732508849, -12.335020239, 8.796253262), (4.471004450, -7.504230597, 3.612792015),
      (3.545602705, -4.209203492, 1.447531864)] + [(3.640357367, -4.583299393, 1.733817117)] * 4 + \
     [(3.087466682, -3.887196433, 1.470488208), (2.379997469, -2.344821481, 0.926746169), (2.0, -1.5, 0.5)]
SCHED = [("Jordan NS5（5 步）", NS5, "#8A94A6"), ("DeepSeek-V4 hybrid（8+2 步）", DSV4, BLUE), ("M4 表 3（10 步）", M4, ORANGE)]


def ns(c, s):
    s = np.asarray(s, dtype=np.float64)
    for a, b, cc in c:
        s = a * s + b * s ** 3 + cc * s ** 5
    return s


def traj(c, s):
    out = [s]
    for a, b, cc in c:
        s = a * s + b * s ** 3 + cc * s ** 5
        out.append(s)
    return out


m_, n_ = 5120, 7168
W = 1200
f = Fig(W, 2630, "Muon：把更新矩阵的每个方向都拉成一样长，M4 改了哪几处",
        "例子：一个专家的 gate 投影 W ∈ ℝ^{5,120×7,168}（hidden 7,168、FFN 5,120）走一次 Muon 更新")


def ellipse(cx, cy, rx, ry, color, fill="none", sw=1.8):
    f.out.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{max(rx, 1.2):.1f}" ry="{max(ry, 1.2):.1f}" fill="{fill}" '
                 f'stroke="{color}" stroke-width="{sw}"/>')


def dashed(i=-1):
    f.out[i] = f.out[i].replace("/>", ' stroke-dasharray="5 3"/>')


# ================= ① 怎么做 =================
Y = 96
y = f.section(Y, 590, "① 怎么做：动量 → 缩到 σ < 1 → 10 步 Newton–Schulz 把奇异值推到 1 → 乘 0.2·√max(m,n)", "MUON-05 · MUON-01")
f.S = 10
cy = y + 90
mats = [(60, "G", "梯度", "gray"), (196, "M", "动量", "ffn"), (332, "X_{0}", "σ ≤ 1", "ffn")]
for x, nm, sub, kind in mats:
    w_, h_ = f.matrix(x, cy - 45, m_, n_, kind, nm, size=(90, 84), left=None if nm == "G" else "")
    f.text(x + 45, cy + 66, sub, 10.5, "middle", "bold", DARK if nm == "X_{0}" else MUTED)
f.arrow(152, cy, 192, cy, label="μM + G")
f.text(172, cy + 18, "Nesterov", 9.5, "middle", color=MUTED)
f.arrow(288, cy, 328, cy, label="÷‖M‖_{F}")
NX = 462
f.box(NX, cy - 70, 296, 160, "sram", 10)
f.text(NX + 12, cy - 50, "Newton–Schulz × 10 步（TF32）", 12.5, "start", "bold")
f.grid(NX + 14, cy - 34, 62, 62, "idx", 4, 4)
f.text(NX + 45, cy + 2, "XX^{⊤}", 12, "middle", "bold")
f.text(NX + 45, cy + 44, "5,120 × 5,120", 9.5, "middle", color=MUTED)
f.text(NX + 45, cy + 58, "按较小维构 Gram", 9.5, "middle", "bold", DARK)
f.text(NX + 92, cy - 14, "X ← a_{k}X + b_{k}(XX^{⊤})X", 12, "start", "bold")
f.text(NX + 140, cy + 8, "+ c_{k}(XX^{⊤})^{2}X", 12, "start", "bold")
f.text(NX + 92, cy + 34, "每步 3 次矩阵乘，只改 σ 不改 U、V", 10.5, color=MUTED)
f.text(NX + 92, cy + 52, "行多于列先转置，算完转回", 10.5, color=MUTED)
f.curve(NX + 280, cy - 70, NX + 200, cy - 70, bend=-18, color=BLUE)
f.arrow(290 + 132, cy, NX - 4, cy)
f.arrow(NX + 298, cy, NX + 330, cy)
f.matrix(NX + 334, cy - 45, m_, n_, "idx", "O", size=(90, 84), left="")
f.text(NX + 379, cy + 66, "≈ UV^{⊤}，σ 全 ≈ 1", 10.5, "middle", "bold", GREEN)
f.arrow(NX + 426, cy, NX + 480, cy, GREEN, label=f"× {0.2 * math.sqrt(max(m_, n_)):.1f}")
f.text(NX + 453, cy + 18, "0.2√7,168", 9.5, "middle", color=MUTED)
f.matrix(NX + 484, cy - 45, m_, n_, "emb", "ΔW", size=(90, 84), left="")
f.text(NX + 529, cy + 66, "RMS = 0.2", 10.5, "middle", "bold", DARK)
f.text(W / 2, cy + 108, "W ← W − η·(ΔW + 0.1·W)：η 是 WSD 学习率（峰值 2×10^{-5}），0.1 是 weight decay（见 ⑥）", 11.5, "middle", "bold")

ty = y + 230
f.line(50, ty - 12, 1150, ty - 12, "#D5DAE1", 1, dash=True)
f.text(50, ty + 6, "玩具例子：2 维动量矩阵的奇异值 (1, 10^{-5}) — 一个大方向、一个几乎被饿死的小方向", 12.5, "start", "bold")
R = 62
ecx, ecy = 130, ty + 104
ellipse(ecx, ecy, R, R * 1e-5, "#4B5563", "#F6F7F9", 2.2)
f.line(ecx, ecy - R - 6, ecx, ecy + R + 6, "#E3E6EB")
f.text(ecx, ecy - 26, "X_{0}：σ = (1, 10^{-5})", 11.5, "middle", "bold")
f.text(ecx, ecy + 24, "椭圆压成一条线", 10.5, "middle", color=MUTED)
f.vec(ecx - 50, ecy + 74, [1, 1e-5], kind="gray", cell=50, fmt="{:g}")
f.arrow(ecx + R + 14, ecy, ecx + R + 64, ecy, label="NS")
for k, (nm, c, col) in enumerate(SCHED):
    cx_ = 360 + k * 270
    o = ns(c, [1.0, 1e-5])
    ellipse(cx_, ecy, R * o[0], R * o[1], col, "#FFFFFF", 2.2)
    f.line(cx_, ecy - R - 6, cx_, ecy + R + 6, "#E3E6EB")
    f.text(cx_, ecy - R - 14, nm, 11.5, "middle", "bold", col if col != "#8A94A6" else "#4B5563")
    f.vec(cx_ - 50, ecy + 74, [round(float(o[0]), 3), round(float(o[1]), 3)], kind="idx" if k == 2 else ("ffn" if k == 1 else "gray"),
          cell=50, fmt="{:g}", hot={1})
    verdict = [("小方向只到 0.005", False), ("小方向只到 0.69", False), ("两个方向都 ≈ 1", True)][k]
    f.verdict(cx_ - 64, ecy + 146, verdict[1], verdict[0], 11.5)
f.text(50, ty + 290, "直观：SGD 沿小方向的步长只有大方向的 10^{-5}；Muon 让两者一样长，小方向不再被饿死", 11, color=MUTED)

# ================= ② σ 映射 =================
Y = 706
y = f.section(Y, 420, "② 10 步新系数：前 3 步 a_{k} 放大到 4.5–4.7，把小到 10^{-5} 的 σ 也映射到 ≈ 1", "MUON-05")
CX, CY, CWd, CHt = 110, y + 26, 560, 270
f.rect(CX, CY, CWd, CHt, "#FFFFFF", "#D5DAE1", 1)
lx = lambda v: CX + (math.log10(v) + 7) / 7 * CWd
ly = lambda v: CY + CHt - v / 1.2 * CHt
for e_ in range(-7, 1):
    f.line(lx(10.0 ** e_), CY, lx(10.0 ** e_), CY + CHt, "#EEF0F3", 1)
    f.text(lx(10.0 ** e_), CY + CHt + 16, f"10^{{{e_}}}" if e_ else "1", 10, "middle", color=MUTED)
for v in (0, 0.5, 1.0):
    f.text(CX - 8, ly(v) + 4, f"{v:g}", 10, "end", color=MUTED)
f.line(CX, ly(1), CX + CWd, ly(1), DARK, 1, dash=True)
f.text(CX + CWd / 2, CY + CHt + 36, "输入：归一化奇异值 σ（对数轴）", 11, "middle", "bold")
f.text(CX - 8, CY - 6, "输出 σ", 11, "end", "bold")
xs = np.logspace(-7, 0, 300)
for nm, c, col in SCHED:
    ys = np.clip(ns(c, xs), 0, 1.2)
    f.path("M" + " L".join(f"{lx(a):.1f} {ly(b):.1f}" for a, b in zip(xs, ys)), col, 2.4)
f.line(lx(1e-5), CY, lx(1e-5), CY + CHt, RED, 1.2, dash=True)
for nm, c, col in SCHED:
    v = float(ns(c, 1e-5))
    f.dot(lx(1e-5), ly(v), 4.5, col, col)
    f.text(lx(1e-5) + 8, ly(v) - (10 if v < 0.1 else -4), f"{v:.3f}", 11, "start", "bold", col if col != "#8A94A6" else "#4B5563")
f.text(lx(1e-5) - 6, CY + 16, "σ = 10^{-5}", 10.5, "end", "bold", RED)
LGX, LGY = lx(10 ** -2.9), ly(0.5)
for k, (nm, c, col) in enumerate(SCHED):
    f.line(LGX, LGY + k * 20, LGX + 24, LGY + k * 20, col, 2.6)
    f.text(LGX + 30, LGY + 4 + k * 20, nm, 10.5, "start", "bold")
f.text(LGX, LGY + 62, "Polar Express：系数未取回，不画（缺失）", 10, "start", color=RED)
f.text(lx(10 ** -1.3), ly(0.6), "NS5：σ ≥ 10^{-2} 后在 0.7–1.2 来回", 10.5, "middle", "bold", "#4B5563")
f.text(CX + 8, ly(1) - 6, "目标 = 1", 10, "start", "bold", DARK)

BX = 730
f.text(BX, y + 30, "每步的线性系数 a_{k}（σ 很小时 p(σ) ≈ a_{k}·σ）", 12, "start", "bold")
base_y = y + 190
for k in range(10):
    for j, (nm, c, col) in enumerate(SCHED):
        if k < len(c):
            h = c[k][0] * 30
            f.rect(BX + 10 + k * 40 + j * 11, base_y - h, 10, h, col)
    f.text(BX + 26 + k * 40, base_y + 14, str(k + 1), 10, "middle", color=MUTED)
f.line(BX, base_y, BX + 410, base_y, "#8A94A6", 1)
f.text(BX + 12, base_y - M4[0][0] * 30 - 6, "4.73", 10.5, "start", "bold", DARK)
f.text(BX + 372, base_y - 2 * 30 - 6, "2", 10.5, "start", "bold", DARK)
f.text(BX + 205, base_y + 30, "第 k 步（灰 NS5 · 蓝 DSV4 hybrid · 橙 M4 表 3）", 10.5, "middle", color=MUTED)
f.text(BX, base_y + 62, "10^{-5} 要放大约 10^{5} 倍才到 1：", 12, "start", "bold")
for j, (nm, c, col) in enumerate(SCHED):
    pa = float(np.prod([a for a, _, _ in c]))
    yy = base_y + 80 + j * 22
    f.rect(BX, yy, 70 * math.log10(pa) / 5.3, 14, col)
    f.text(BX + 70 * math.log10(pa) / 5.3 + 8, yy + 12, f"∏a_{{k}} = {pa:,.0f}", 11, "start", "bold")
f.text(BX + 220, base_y + 102, "末步 (2, −1.5, 0.5)：f(1) = 1 锁定", 10.5, "start", color=MUTED)

# ================= ③ RMS 对齐 =================
Y = 1146
y = f.section(Y, 330, "③ 更新尺度对齐：UV^{⊤} 的 RMS 只有 1/√max(m,n)，乘 0.2√max(m,n) 后每个矩阵都 ≈ 0.2", "MUON-01 · MUON-05")
shapes = [("专家 gate 5,120×7,168", 5120, 7168), ("W_{O} 7,168×24,576", 7168, 24576), ("nano 128×256", 128, 256)]
f.text(60, y + 14, "同一个“全 1 奇异值”的更新，形状不同 RMS 就不同（对数高度）", 12, "start", "bold")
hb = y + 190
lh = lambda v: (math.log10(v) + 2.6) / 2.6 * 140
for k, (nm, m, n) in enumerate(shapes):
    x = 80 + k * 170
    r0 = 1 / math.sqrt(max(m, n))
    f.rect(x, hb - lh(r0), 40, lh(r0), "#9AA3B2")
    f.text(x + 20, hb - lh(r0) - 6, f"{r0:.4f}", 10.5, "middle", "bold")
    f.rect(x + 52, hb - lh(0.2), 40, lh(0.2), GREEN)
    f.text(x + 72, hb - lh(0.2) - 6, "0.2", 10.5, "middle", "bold", GREEN)
    f.text(x + 46, hb + 16, nm, 10.5, "middle", "bold")
    f.text(x + 46, hb + 32, f"缩放 ×{0.2 * math.sqrt(max(m, n)):.1f}", 10, "middle", color=MUTED)
f.line(70, hb - lh(0.2), 580, hb - lh(0.2), ORANGE, 1.4, dash=True)
f.text(586, hb - lh(0.2) + 4, "AdamW ≈ 0.2", 10.5, "start", "bold", ORANGE)
f.line(70, hb, 580, hb, "#8A94A6", 1)
f.rect(70, y + 32, 10, 10, "#9AA3B2")
f.text(86, y + 42, "UV^{⊤} 原始", 10.5)
f.rect(170, y + 32, 10, 10, GREEN)
f.text(186, y + 42, "× 0.2√max(m,n)（Moonlight，Liu 2025）", 10.5)
f.text(60, hb + 56, "→ 和 AdamW 参数同一个 0.2，学习率、wd 可以共用一套", 11.5, "start", "bold", GREEN)

PX, PW, PY, PH = 700, 440, y + 30, 170
f.text(PX, y + 14, "各层 update RMS（68 层；曲线形状示意）", 12, "start", "bold")
f.rect(PX, PY, PW, PH, "#FFFFFF", "#D5DAE1", 1)
ry = lambda v: PY + PH - v / 0.26 * PH
rxL = lambda L: PX + 10 + (L - 1) / 67 * (PW - 20)
f.line(PX, ry(0.2), PX + PW, ry(0.2), ORANGE, 1.4, dash=True)
f.text(PX - 6, ry(0.2) + 4, "0.2", 10, "end", color=MUTED)
f.text(PX - 6, ry(0.1) + 4, "0.1", 10, "end", color=MUTED)
pe = [0.2 - (0.08 if L in (1, 2, 67, 68) else 0.05 if L in (3, 66) else 0.0) for L in range(1, 69)]
f.path("M" + " L".join(f"{rxL(L):.1f} {ry(v):.1f}" for L, v in zip(range(1, 69), pe)), BLUE, 2)
f.path(f"M{rxL(1):.1f} {ry(0.197):.1f} L{rxL(68):.1f} {ry(0.197):.1f}", GREEN, 2.4)
f.text(rxL(6), ry(0.115), "Polar Express 10 步、TF32：首尾几层远低于 0.2", 10.5, "start", "bold", BLUE)
f.text(rxL(34), ry(0.235), "M4 表 3：所有 Muon 参数 ≈ 0.2", 10.5, "middle", "bold", GREEN)
f.text(rxL(1), PY + PH + 14, "第 1 层", 9.5, "middle", color=MUTED)
f.text(rxL(68), PY + PH + 14, "68", 9.5, "middle", color=MUTED)
sp = np.logspace(0, -6, 256)
rr = [0.2 * float(np.sqrt(np.mean(ns(c, sp) ** 2))) for _, c, _ in SCHED]
f.text(PX, PY + PH + 38, f"示意谱（σ 在 10^{{-6}}–1 对数均匀 256 个）算出的 RMS：", 10.5, "start", "bold")
f.text(PX, PY + PH + 56, f"NS5 {rr[0]:.3f} · DSV4 hybrid {rr[1]:.3f} · M4 表 3 {rr[2]:.3f}", 10.5, "start", "bold", DARK)

# ================= ④ 参数分组 =================
Y = 1496
y = f.section(Y, 270, "④ 谁走 Muon：主干里的二维矩阵；embedding、LM head、ViT 和所有非矩阵参数走 AdamW", "MUON-03")
MU, AD = ("#DFF3E4", GREEN), ("#FDEBD3", ORANGE)


def part(x, yy, w, h, lab, which, size=11):
    f.rect(x, yy, w, h, *which, 1.6, 6)
    f.text(x + w / 2, yy + h / 2 + 4, lab, size, "middle", "bold")


ry0 = y + 4
part(60, ry0 + 20, 120, 120, "ViT", AD, 14)
f.text(120, ry0 + 104, "AdamW 预训练", 10, "middle", color=DARK)
f.text(120, ry0 + 120, "lr = LLM 的 1/10", 10, "middle", color=MUTED)
f.arrow(182, ry0 + 80, 214, ry0 + 80)
part(216, ry0 + 20, 70, 120, "embed", AD)
f.arrow(288, ry0 + 80, 318, ry0 + 80)
f.rect(320, ry0, 560, 160, "#F6F7F9", "#8A94A6", 1.2, 10)
f.text(332, ry0 + 18, "× 68 层（前 4 层 dense）", 11, "start", "bold")
row = [("RMSNorm γ", AD, 74), ("W_{Q} 按头", MU, 70), ("W_{KV}", MU, 52), ("index-q", MU, 62), ("W_{O}", MU, 50),
       ("QK-Norm γ", AD, 74), ("RMSNorm γ", AD, 74), ("router", MU, 54)]
xx = 332
for lab, which, w in row:
    part(xx, ry0 + 30, w, 44, lab, which, 10)
    xx += w + 4
ex = [("384 专家 gate/up/down", MU, 190), ("共享专家", MU, 90), ("bias（若有）", AD, 90)]
xx = 332
for lab, which, w in ex:
    part(xx, ry0 + 86, w, 44, lab, which, 10.5)
    xx += w + 6
f.text(332 + 400, ry0 + 114, "参数量的绝大部分", 10.5, "start", "bold", GREEN)
f.arrow(882, ry0 + 80, 912, ry0 + 80)
part(914, ry0 + 20, 76, 120, "LM head", AD)
f.rect(1010, ry0 + 10, 14, 14, *MU, 1.4, 3)
f.text(1030, ry0 + 22, "Muon", 11.5, "start", "bold", GREEN)
f.rect(1010, ry0 + 34, 14, 14, *AD, 1.4, 3)
f.text(1030, ry0 + 46, "AdamW", 11.5, "start", "bold", ORANGE)
f.text(1010, ry0 + 76, "router 按规则推断", 9.5, "start", color=MUTED)
f.verdict(60, ry0 + 184, False, "ViT 换成 Muon：下游表现变差（报告结论，未给数字）→ 继续用 AdamW", 11.5)
f.verdict(640, ry0 + 184, True, "embedding / head 是查表与分类，不按矩阵整体更新", 11.5)

# ================= ⑤ 语义切块 =================
Y = 1786
y = f.section(Y, 340, "⑤ 融合矩阵按语义切开再各自正交化：每个头、每个投影都拿到 0.2，不被大块抢走", "MUON-04")
rng = np.random.default_rng(0)
scs, mm, nn = [1.0, 0.3, 0.1, 0.03], 32, 48
G = np.concatenate([s * rng.normal(0, 1, (mm, nn)) for s in scs], 1)
U, S_, Vt = np.linalg.svd(G, full_matrices=False)
Ow = U @ Vt * 0.2 * math.sqrt(max(G.shape))
whole = [float(np.sqrt((Ow[:, i * nn:(i + 1) * nn] ** 2).mean())) for i in range(4)]
split = []
for i in range(4):
    B = G[:, i * nn:(i + 1) * nn]
    u_, _, v_ = np.linalg.svd(B, full_matrices=False)
    split.append(float(np.sqrt((((u_ @ v_) * 0.2 * math.sqrt(max(B.shape))) ** 2).mean())))
f.text(60, y + 12, f"玩具融合 QKV：{mm}×{4 * nn}，4 个头各 {nn} 列，梯度幅度 1 : 0.3 : 0.1 : 0.03（numpy SVD 实算）", 12, "start", "bold")
hc = [(224, 137, 58), (63, 134, 204), (62, 154, 92), (124, 92, 196)]
for i in range(4):
    blk = np.abs(G[:8, i * nn:i * nn + 12]).flatten()
    f.cells(70 + i * 112, y + 30, list(blk), cw=8, ch=8, gap=1, cols=12, color=hc[i], vmax=2.0)
    f.text(70 + i * 112 + 54, y + 118, f"头 {i + 1}（×{scs[i]}）", 10.5, "middle", "bold")
f.text(70, y + 134, "格子深浅 = 梯度幅度（每头只画 8×12 角落）", 10, color=MUTED)
for r_, (lab, vals, col, ok) in enumerate([("整块正交化", whole, RED, False), ("按头切开（M4）", split, GREEN, True)]):
    by = y + 150 + r_ * 64
    f.text(60, by + 20, lab, 12, "start", "bold", col)
    for i, v in enumerate(vals):
        bw = v / 0.4 * 64
        f.rect(170 + i * 112, by + 6, bw, 20, f"rgb{hc[i]}")
        f.text(170 + i * 112 + bw + 4, by + 21, f"{v:.3f}", 10.5, "start", "bold")
    f.verdict(170, by + 44, ok, "头 1 拿 0.36、头 4 只剩 0.02" if not ok else "4 个头都是 0.200", 11)
RX = 640
f.line(RX - 20, y + 4, RX - 20, y + 260, "#D5DAE1", 1, dash=True)
f.text(RX, y + 12, "M4 的四处切口（红虚线 = 独立正交化的边界）", 12, "start", "bold")


def cut(x, yy, w, h, parts, title, kind="ffn"):
    f.text(x, yy - 6, title, 11, "start", "bold")
    f.rect(x, yy, w, h, *KIND[kind], 1.4)
    acc = 0
    for frac, lab in parts:
        f.text(x + (acc + frac / 2) * w, yy + h / 2 + 4, lab, 10, "middle", "bold")
        acc += frac
        if acc < 0.999:
            f.line(x + acc * w, yy - 3, x + acc * w, yy + h + 3, RED, 1.6, dash=True)


cut(RX, y + 40, 230, 36, [(1 / 3, "Q 头…"), (1 / 3, "K"), (1 / 3, "V")], "QKV 投影 → 按头", "attn")
cut(RX + 260, y + 40, 230, 36, [(0.5, "gate"), (0.5, "up")], "MLP fc1 → gate / up")
cut(RX, y + 120, 230, 36, [(0.5, "emb 投影"), (0.5, "hidden 投影")], "MTP 融合投影 → 两块", "purple")
cut(RX + 260, y + 120, 230, 36, [(1 / 16, "") for _ in range(16)], "MSA2 index-query → 16 头", "idx")
f.text(RX, y + 196, "每块用自己的 (m, n)：先正交化，再乘 0.2√max(m,n)，最后拼回原矩阵", 11, "start", "bold", DARK)
f.text(RX, y + 220, "直观：融合在一起正交化，头之间会“均摊”步长；切开后每个头各自正交", 10.5, color=MUTED)

# ================= ⑥ Norm 与 WSD =================
Y = 2146
y = f.section(Y, 370, "⑥ 配方：zero-centered RMSNorm + QK-Norm 也加 wd；学习率 WSD，峰值 2×10^{-5}、wd 0.1", "MUON-02 · TRAIN-01 · TRAIN-02")
f.text(60, y + 12, "RMSNorm 的 γ 加 weight decay，会被拉向哪？", 12, "start", "bold")
for r_, (lab, init, eff, col, ok, s_) in enumerate([("标准：y = (x / rms)·γ，γ 初始 1", 1.0, "缩放 → 0，层被关掉", RED, False, "γ"),
                                                    ("zero-centered：y = (x / rms)·(1+γ)，γ 初始 0", 0.0, "缩放 → 1，恰好是初值", GREEN, True, "γ")]):
    ly0 = y + 64 + r_ * 84
    f.text(60, ly0 - 34, lab, 11.5, "start", "bold", col)
    f.numberline(60, ly0, 420, -0.2, 1.4, 0.2, (), "", col)
    x_init, x0 = 60 + 420 * (init + 0.2) / 1.6, 60 + 420 * 0.2 / 1.6
    f.dot(x_init, ly0, 5, col, col)
    if init > 0:
        f.arrow(x_init - 6, ly0 - 10, x0 + 6, ly0 - 10, col, 1.4, "wd 拉向 0")
    else:
        f.text(x0, ly0 - 12, "wd 拉向 0 = 原地", 10.5, "middle", "bold", col)
    f.verdict(500, ly0 + 4, ok, eff, 11.5)
QX = 60
qy = y + 226
f.text(QX, qy, "QK-Norm（每头）+ Muon：归一化后 |q| = γ_{q}√d_{h}，logit 上界跟着 γ 走", 12, "start", "bold")
for k_, (lab, g, col) in enumerate([("γ 无 wd，涨到 3（示意）", 3.0, RED), ("γ 有 wd，留在 1 附近", 1.0, GREEN)]):
    bound = g * g * 16
    bx = QX + k_ * 260
    f.rect(bx, qy + 16, bound / 144 * 200, 18, col)
    f.text(bx, qy + 52, f"{lab}：上界 γ^{{2}}·√256 = {bound:.0f}", 10.5, "start", "bold", col)
f.text(QX, qy + 74, "d_{h} = 256；第 01 课冒烟：关 norm max logit 47.4，开 norm 11.5", 10.5, color=MUTED)

WX, WW, WY, WH = 640, 500, y + 20, 220
f.text(WX, y + 12, "WSD：稳定段可以从任意点分叉衰减（形状示意）", 12, "start", "bold")
f.rect(WX, WY + 10, WW, WH, "#FFFFFF", "#D5DAE1", 1)
T = 100
wx = lambda t: WX + 10 + t / T * (WW - 20)
wy = lambda v: WY + 10 + WH - 20 - v / 2.2e-5 * (WH - 40)


def wsd(t, dec_at=80, warm=5):
    if t < warm:
        return 2e-5 * t / warm
    if t < dec_at:
        return 2e-5
    return 2e-5 * max(0.0, 1 - (t - dec_at) / (T - dec_at)) * 0.95 + 2e-5 * 0.05 * (1 if t < T else 1)


ts = np.linspace(0, T, 201)
f.path("M" + " L".join(f"{wx(t):.1f} {wy(2e-5 * 0.5 * (1 + math.cos(math.pi * t / T)) if t >= 5 else 2e-5 * t / 5):.1f}" for t in ts), "#9AA3B2", 1.6)
dashed()
f.path("M" + " L".join(f"{wx(t):.1f} {wy(wsd(t)):.1f}" for t in ts), ORANGE, 2.6)
for da in (40, 60):
    tt = [t for t in ts if t >= da]
    f.path("M" + " L".join(f"{wx(t):.1f} {wy(2e-5 * max(0.05, 1 - (t - da) / 20)):.1f}" for t in tt if t <= da + 20), ORANGE, 1.4)
    dashed()
    f.dot(wx(da), wy(2e-5), 3.5, ORANGE, ORANGE)
f.text(wx(2), wy(2e-5) - 8, "warmup", 10, "start", "bold", DARK)
f.text(wx(28), wy(2e-5) - 8, "stable：2×10^{-5}", 11, "middle", "bold", DARK)
f.text(wx(90), wy(1.25e-5), "decay", 10.5, "middle", "bold", DARK)
f.text(wx(5), wy(0.2e-5), "橙虚线：从中途分叉衰减，拿到中间检查点", 10, "start", "bold", ORANGE)
f.text(wx(5), wy(0.55e-5), "灰虚线 = 余弦（总步数要先定死）", 10, "start", color="#6B7280")
f.text(WX + WW, WY + WH + 26, "横轴：训练 token（示意）；wd = 0.1 全程", 10, "end", color=MUTED)

# ================= 账本 =================
LY = 2536
f.box(30, LY, W - 60, 80, "gray", 10)
f.text(48, LY + 26, "账本", 14, "start", "bold")
f.text(48, LY + 50, "缩放 0.2√max(m,n)（×16.9）· 表 3 a_{1} = 4.73 … a_{10} = 2 · 10^{-5} → 0.997（DSV4 0.686、NS5 0.005）", 12)
f.text(48, LY + 70, "AdamW 管 embedding / head / ViT / 非矩阵 · WSD 峰值 2×10^{-5}、wd 0.1 · Polar Express 系数缺失", 11, color=MUTED)

print(f.save(Path(__file__).with_name("m4-a7.svg")))

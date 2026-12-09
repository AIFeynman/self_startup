"""A1 Transformer 主干与注意力头。数字照抄 map.json（A.1 / A.2）；注意力热力、深度曲线等标“示意”，玩具数值用代码算。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("A1", "贯穿例子：minimind-3 的一个块（d = 768、8 个 Q 头 / 4 组 KV、d_{h} = 96、FFN 2,048），再放大到 M4 的 128 头 × 256 维")
y = system_panel(f, y, "A1")


def cell(x, yy, w, h, s, fill, st, size=10.5, col=INK, sw=1.0):
    f.rect(x, yy, w, h, fill, st, sw, 3)
    if s != "":
        f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", "bold", col, halo=False)


def polyline(pts, col, sw=2, dash=False):
    d = ' stroke-dasharray="6 4"' if dash else ""
    f.out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{col}" stroke-width="{sw}"{d}/>')


def softmax(z):
    m = max(z)
    e = [math.exp(v - m) for v in z]
    return [v / sum(e) for v in e]


HEADC = ["#E0893A", "#F2B47A", "#3F86CC", "#8DB8E3", "#3E9A5C", "#8CCB9D", "#7C5CC4", "#B7A3E3"]
KVC = ["#E0893A", "#3F86CC", "#3E9A5C", "#7C5CC4"]

# ================= ② 一个块 =================
H2 = 560
y0 = y
y = f.section(y, H2, "② 一个块 = 两次“读残差流 → 算增量 → 加回去”：注意力跨 token 搬信息，SwiGLU 逐 token 加工", "A.1.1 · A.1.3 · A.1.4 · A.2.1 · A.2.2")
YR = y + 318
f.rect(48, YR - 7, 1100, 14, KIND["emb"][0], KIND["emb"][1], 1.4, 7)
f.text(60, YR + 30, "残差流 x_{l}：[5 token × 768]", 11.5, "start", "bold", KIND["emb"][1])
f.text(1140, YR + 30, "x_{l+1} = x_{l} + Attn(Norm(x_{l})) + FFN(Norm(·))", 11.5, "end", "bold", KIND["emb"][1])
# --- attention branch
f.arrow(80, YR - 8, 80, y + 196, INK, 1.3)
f.rect(66, y + 136, 28, 58, *KIND["norm"], 1.4, 4)
f.text(80, y + 168, "RMS", 9.5, "middle", "bold")
f.text(80, y + 126, "Norm", 10, "middle", "bold", DARK)
for k, (nm, cy, hout, cols, colors, lab) in enumerate([("W_{Q}", y + 70, 56, 8, HEADC, "Q：8 头 × 96"),
                                                         ("W_{K}", y + 165, 28, 4, KVC, "K：4 组 × 96"),
                                                         ("W_{V}", y + 240, 28, 4, KVC, "V：4 组 × 96")]):
    f.path(f"M94 {y + 165} C 110 {y + 165} 110 {cy} 120 {cy}", INK, 1.1)
    f.trap(122, cy, 48, 56, hout, "attn", "")
    f.text(146, cy + 4, nm, 10, "middle", "bold")
    gw = 8 * cols
    for c in range(cols):
        f.rect(180 + c * 8 * (8 / cols) / 1, cy - 20, 8 * 8 / cols - 1, 40, colors[c], "#FFFFFF", 0.5, 0, op=0.85)
    f.text(212, cy + 34, lab, 9.5, "middle", "normal", MUTED)
f.text(212, y + 18, "768 → 768 / 384 / 384", 10, "middle", "normal", MUTED)
for cy in (y + 70, y + 165):
    f.arrow(246, cy, 262, cy, INK, 1.1)
    f.rect(264, cy - 14, 40, 28, *KIND["norm"], 1.3, 4)
    f.text(284, cy + 4, "QKNorm", 8.5, "middle", "bold")
    f.arrow(304, cy, 318, cy, INK, 1.1)
    f.dot(332, cy, 13, "#fff", PURPLE, 1.4)
    f.text(332, cy + 4, "RoPE", 8.5, "middle", "bold", PURPLE)
f.text(298, y + 112, "先 norm 后 RoPE", 9.5, "middle", "bold", RED)
# scores heat
HX, HY, CS = 384, y + 40, 15
toks = ["猫", "坐", "在", "垫", "上"]
import random
random.seed(7)
W = []
for i in range(5):
    raw = [random.gauss(0, 1.2) for _ in range(i + 1)]
    p = softmax(raw)
    W.append(p + [0] * (4 - i))
for i in range(5):
    f.text(HX - 6, HY + i * CS + 11, toks[i], 9.5, "end", "bold")
    f.text(HX + i * CS + 7, HY - 5, toks[i], 9.5, "middle", "bold")
    for j in range(5):
        if j > i:
            f.rect(HX + j * CS, HY + i * CS, CS - 1, CS - 1, "#F3F4F6", "#E5E7EB", 0.4)
        else:
            f.rect(HX + j * CS, HY + i * CS, CS - 1, CS - 1, f"rgba(224,137,58,{max(0.1, W[i][j]):.2f})", ORANGE, 0.4)
f.path(f"M346 {y + 70} C 356 {y + 70} 358 {HY + 30} {HX - 24} {HY + 34}", INK, 1.1)
f.path(f"M346 {y + 165} C 356 {y + 165} 358 {HY + 50} {HX - 24} {HY + 46}", INK, 1.1)
f.text(HX + 37, HY + 92, "softmax(QKᵀ/√96 + 因果 mask)", 9.5, "middle", "bold", ORANGE)
f.text(HX + 37, HY + 106, "头 1 的 5×5 权重（示意）", 9.5, "middle", "normal", MUTED)
f.text(HX + 37, HY + 124, "灰 = 未来 token，看不到", 9.5, "middle", "normal", MUTED)
f.arrow(260, y + 240, HX + 30, y + 240, INK, 1.1)
f.text(HX - 40, y + 234, "× V", 10.5, "middle", "bold")
f.rect(HX + 34, y + 220, 64, 40, KIND["attn"][0], ORANGE, 1.2, 2)
for c in range(1, 8):
    f.line(HX + 34 + c * 8, y + 220, HX + 34 + c * 8, y + 260, ORANGE, 0.5)
f.text(HX + 66, y + 274, "8 头输出拼回 768", 9.5, "middle", "normal", MUTED)
f.trap(HX + 108, y + 240, 40, 40, 40, "attn", "")
f.text(HX + 128, y + 244, "W_{O}", 9.5, "middle", "bold")
f.plus(560, YR)
f.path(f"M{HX + 150} {y + 240} H 560 V {YR - 12}", INK, 1.3)
f.out.append(f'<polygon points="556,{YR - 20} 564,{YR - 20} 560,{YR - 12}" fill="#4B5563"/>')
# GQA mapping
GX0 = 470
f.text(GX0, y + 12, "GQA 2:1：每 2 个 Q 头共用 1 组 K/V", 10.5, "start", "bold")
for h in range(8):
    f.dot(GX0 + 8 + h * 14, y + 34, 4.5, HEADC[h], HEADC[h])
for g in range(4):
    kx = GX0 + 8 + g * 28 + 7
    f.rect(kx - 6, y + 64, 12, 10, KVC[g], "none", 0, 1)
    for h in (2 * g, 2 * g + 1):
        f.line(GX0 + 8 + h * 14, y + 38, kx, y + 64, KVC[g], 1)
f.text(GX0 + 130, y + 54, "KV 减半", 10, "start", "bold", GREEN)
f.text(GX0 + 130, y + 70, "32K：384 → 192 MB", 9.5, "start", "normal", MUTED)
# --- FFN branch
FX = 640
f.arrow(FX, YR - 8, FX, y + 196, INK, 1.3)
f.rect(FX - 14, y + 136, 28, 58, *KIND["norm"], 1.4, 4)
f.text(FX, y + 168, "RMS", 9.5, "middle", "bold")
f.text(FX, y + 126, "Norm", 10, "middle", "bold", DARK)
for nm, cy, lab in [("W_{gate}", y + 90, "SiLU(x W_{gate})：开关"), ("W_{up}", y + 230, "x W_{up}：内容")]:
    f.path(f"M{FX + 14} {y + 165} C {FX + 30} {y + 165} {FX + 30} {cy} {FX + 40} {cy}", INK, 1.1)
    f.trap(FX + 42, cy, 70, 30, 76, "ffn", "")
    f.text(FX + 77, cy + 4, nm, 10, "middle", "bold")
    for i in range(12):
        f.rect(FX + 122, cy - 38 + i * 6.4, 14, 6, BLUE if nm == "W_{up}" else ("#3E9A5C" if i % 3 else "#E7EAEF"), "#FFFFFF", 0.4)
    f.text(FX + 129, cy + 54, "2,048", 9.5, "middle", "normal", MUTED)
    f.text(FX + 146, cy - 40 if nm == "W_{gate}" else cy + 44, lab, 9.5, "start", "bold", GREEN if nm == "W_{gate}" else BLUE)
f.dot(FX + 180, y + 160, 11, "#fff", INK, 1.4)
f.text(FX + 180, y + 165, "⊙", 13, "middle", "bold")
f.arrow(FX + 138, y + 90, FX + 172, y + 152, INK, 1.1)
f.arrow(FX + 138, y + 230, FX + 172, y + 168, INK, 1.1)
f.arrow(FX + 192, y + 160, FX + 210, y + 160, INK, 1.1)
f.trap(FX + 212, y + 160, 70, 76, 30, "ffn", "")
f.text(FX + 247, y + 164, "W_{down}", 9.5, "middle", "bold")
f.text(FX + 247, y + 212, "2,048 → 768", 9.5, "middle", "normal", MUTED)
f.plus(1000, YR)
f.path(f"M{FX + 284} {y + 160} H 1000 V {YR - 12}", INK, 1.3)
f.out.append(f'<polygon points="996,{YR - 20} 1004,{YR - 20} 1000,{YR - 12}" fill="#4B5563"/>')
f.text(FX + 300, y + 40, "参数 3·d·I = 3×768×2,048", 10.5, "start", "bold", BLUE)
f.text(FX + 300, y + 58, f"= {3 * 768 * 2048 / 1e6:.2f}M，约占层参数 70%", 10.5, "start", "normal", MUTED)
f.text(FX + 300, y + 76, "I ≈ 8d/3 对齐两层 MLP（minimind 取 768×π）", 10, "start", "normal", MUTED)
f.text(FX + 100, y + 22, "绿 = 门开，灰 = 门关（示意）", 9.5, "start", "normal", MUTED)

# numeric row
ny = YR + 52
f.line(48, ny - 10, 1152, ny - 10, "#D5DAE1", 1, dash=True)
f.text(60, ny + 8, "数值例子（4 维玩具）", 12, "start", "bold")
x4 = [2, -1, 3, 0.5]
rms = math.sqrt(sum(v * v for v in x4) / 4)
f.vec(60, ny + 26, x4, kind="emb", cell=30)
f.arrow(184, ny + 41, 222, ny + 41, INK, 1.2, f"÷ rms {rms:.2f}")
f.vec(226, ny + 26, [round(v / rms, 2) for v in x4], kind="norm", cell=34)
f.text(60, ny + 80, "RMSNorm：只除均方根，不减均值、无偏置；再乘 (1+γ)", 10, "start", "normal", MUTED)
raw = [12.0, 4.0, -6.0, 9.0]
p0, p1 = softmax(raw), softmax([v / 8 for v in raw])
SX = 420
f.text(SX, ny + 8, "√d 缩放：d = 64 时点积标准差约 8", 10.5, "start", "bold")
f.text(SX, ny + 44, "不缩放", 10, "start", "bold", RED)
f.cells(SX + 50, ny + 30, p0, cw=40, ch=20, hot={0}, vmax=1)
for i, v in enumerate(p0):
    f.text(SX + 50 + i * 41 + 20, ny + 44, f"{v:.2f}", 9.5, "middle", "bold", INK)
f.text(SX + 220, ny + 44, "≈ one-hot", 10, "start", "bold", RED)
f.text(SX, ny + 70, "÷√64", 10, "start", "bold", GREEN)
f.cells(SX + 50, ny + 56, p1, cw=40, ch=20, vmax=1)
for i, v in enumerate(p1):
    f.text(SX + 50 + i * 41 + 20, ny + 70, f"{v:.2f}", 9.5, "middle", "bold", INK)
f.text(SX + 220, ny + 70, "梯度还流得动", 10, "start", "bold", GREEN)
f.text(SX, ny + 96, "logit (12, 4, −6, 9) 的 softmax", 9.5, "start", "normal", MUTED)
GX = 820
f.text(GX, ny + 8, "SwiGLU 门控：内容 × 开关", 10.5, "start", "bold")
cont, gate = [2.0, -1.5, 3.0, 0.8], [0.9, 0.01, 0.8, 0.0]
f.vec(GX, ny + 24, cont, kind="ffn", cell=30)
f.text(GX + 128, ny + 44, "⊙", 13, "middle", "bold")
f.vec(GX + 140, ny + 24, gate, kind="idx", cell=34)
f.vec(GX + 40, ny + 62, [round(a * b, 3) for a, b in zip(cont, gate)], kind="ffn", cell=34, hot={1, 3})
f.text(GX + 22, ny + 84, "=", 13, "middle", "bold")
f.text(GX, ny + 112, "门把第 2、4 维几乎关掉；乘积也会冒出 100× 离群值", 10, "start", "normal", MUTED)
y = y0 + H2 + 20

# ================= ③ 稳定性 =================
H3 = 520
y0 = y
y = f.section(y, H3, "③ 残差流和 logit 不能失控：norm 放哪、增益怎么参数化、logit 怎么限幅，以及深宽怎么配", "A.1.2 · A.1.3 · A.1.5 · A.1.6")
f.text(60, y + 6, "Norm 放在哪（一层）", 12, "start", "bold")
for k, (nm, pre, col, note) in enumerate([("Post-LN（2017）", False, RED, "深层要 warmup，否则发散"), ("Pre-LN（2020 起默认）", True, GREEN, "梯度直通，可去 warmup")]):
    bx, by = 60 + k * 210, y + 24
    f.text(bx, by + 10, nm, 10.5, "start", "bold", col)
    f.line(bx + 20, by + 24, bx + 20, by + 140, KIND["emb"][1], 3)
    f.rect(bx + 50, by + 60, 60, 24, KIND["attn"][0], ORANGE, 1.2, 3)
    f.text(bx + 80, by + 76, "Attn", 10, "middle", "bold")
    f.path(f"M{bx + 20} {by + 40} H {bx + 80} V {by + 60}", INK, 1)
    f.path(f"M{bx + 80} {by + 84} V {by + 100} H {bx + 20}", INK, 1)
    f.plus(bx + 20, by + 100, 7)
    if pre:
        f.rect(bx + 66, by + 42, 28, 14, *KIND["norm"], 1.2, 3)
        f.text(bx + 80, by + 53, "N", 9, "middle", "bold")
    else:
        f.rect(bx + 6, by + 112, 28, 14, *KIND["norm"], 1.2, 3)
        f.text(bx + 20, by + 123, "N", 9, "middle", "bold")
    f.text(bx, by + 160, note, 10, "start", "bold", col)
f.text(60, y + 204, "Pre-LN 代价：残差流范数随层数涨（massive activations）", 10, "start", "normal", MUTED)
f.text(60, y + 220, "→ Peri-LN / 输出侧 norm 折中；DeepNorm 残差×α 训到 1,000 层", 10, "start", "normal", MUTED)

GX2 = 480
f.line(GX2 - 14, y - 4, GX2 - 14, y + 236, "#D5DAE1", 1, dash=True)
f.text(GX2, y + 6, "增益加 weight decay 会被拉向哪（M4：zero-centered）", 12, "start", "bold")
f.numberline(GX2 + 10, y + 60, 300, 0, 1.2, 0.2, [(1.0, 0.2)], "标准 γ（初值 1）+ WD → 拉向 0，等于关掉 norm", RED)
f.numberline(GX2 + 10, y + 130, 300, 0, 1.2, 0.2, [(1.15, 1.0)], "1 + γ（γ 初值 0）+ WD → 拉向 1，恒等", GREEN)
f.text(GX2, y + 168, "M4 对 QK-Norm 参数也加 WD：qk_drift 小于不加", 10, "start", "bold", GREEN)
f.text(GX2, y + 186, "RMSNorm 比 LayerNorm 少一次均值，快 7%–64%", 10, "start", "normal", MUTED)

LX = 860
f.line(LX - 14, y - 4, LX - 14, y + 236, "#D5DAE1", 1, dash=True)
f.text(LX, y + 6, "输出 / 注意力 logit 限幅", 12, "start", "bold")
PX, PY, PW_, PH_ = LX + 20, y + 26, 240, 120
f.rect(PX, PY, PW_, PH_, "#FFFFFF", "#C3C9D3", 1)
for c, col, lab in [(50, ORANGE, "c=50 注意力"), (30, BLUE, "c=30 输出")]:
    pts = [(PX + PW_ * t / 100, PY + PH_ - PH_ * (c * math.tanh(t / c)) / 100) for t in range(0, 101, 2)]
    polyline(pts, col, 2)
    f.text(PX + PW_ - 4, PY + PH_ - PH_ * (c * math.tanh(1 / c * 100)) / 100 + (14 if c == 30 else -6), lab, 9.5, "end", "bold", col)
polyline([(PX, PY + PH_), (PX + PW_, PY)], GRAY, 1, dash=True)
f.text(PX + PW_ / 2, PY + PH_ + 14, "原 logit 0 → 100（Gemma 2：c·tanh(x/c)）", 9.5, "middle", "normal", MUTED)
f.text(LX, y + 186, "z-loss：10^{−4}·log²Z 把 log Z 拉向 0", 10, "start", "bold", DARK)
f.text(LX, y + 204, "Kimi K2：QK-Clip 超阈值按比例缩 W_{q}/W_{k}", 10, "start", "normal", MUTED)

ry = y + 252
f.line(48, ry - 8, 1152, ry - 8, "#D5DAE1", 1, dash=True)
f.text(60, ry + 10, "残差扩成 n = 4 条流：Hyper-Connections 层间用矩阵混合；mHC 用 Sinkhorn 投到双随机", 12, "start", "bold")
import random as _r
_r.seed(1)
M = [[_r.uniform(0.2, 1.6) for _ in range(4)] for _ in range(4)]
for k, (nm, mat, col) in enumerate([("HC：无约束", M, RED), ("mHC：行、列和都 = 1", None, GREEN)]):
    m = [r[:] for r in M]
    if mat is None:
        for _ in range(30):
            m = [[v / sum(r) for v in r] for r in m]
            cs = [sum(m[i][j] for i in range(4)) for j in range(4)]
            m = [[m[i][j] / cs[j] for j in range(4)] for i in range(4)]
    mx0 = 60 + k * 300
    f.text(mx0, ry + 36, nm, 10.5, "start", "bold", col)
    for i in range(4):
        for j in range(4):
            v = m[i][j]
            cell(mx0 + j * 40, ry + 46 + i * 22, 38, 20, f"{v:.2f}", f"rgba(63,134,204,{min(0.9, v / 1.6):.2f})", "#FFFFFF", 9, INK)
        f.text(mx0 + 166, ry + 60 + i * 22, f"Σ {sum(m[i]):.2f}", 9.5, "start", "bold", col)
    gain = max(sum(r) for r in m)
    f.text(mx0, ry + 152, "行和 > 1：层层相乘，信号被放大" if k == 0 else "乘积仍双随机，信号范数守恒", 10, "start", "bold", col)
f.text(60, ry + 170, "AttnRes（Kimi 2026）：每层对之前各层输出做注意力加权，替代等权累加", 10, "start", "normal", MUTED)
SX2 = 700
f.text(SX2, ry + 36, "同参数怎么分深宽", 11, "start", "bold")
for k, (nm, L_, wd, col, note) in enumerate([("768 宽 · 8 层", 8, 60, BLUE, "minimind：串行少，训练快"),
                                              ("512 宽 · 24 层", 24, 40, PURPLE, "参数接近，每步更慢")]):
    bx = SX2 + k * 200
    for l in range(L_):
        f.rect(bx, ry + 50 + l * (110 / L_), wd, 110 / L_ - 1, KIND["ffn"][0] if k == 0 else KIND["purple"][0], col, 0.6)
    f.text(bx + wd + 8, ry + 80, nm, 10, "start", "bold", col)
    f.text(bx, ry + 176, note, 9.5, "start", "normal", MUTED)
f.text(SX2, ry + 194, "MobileLLM：125M 时 30–42 层优于 12 层；M4 前 4 层 dense、64 层 MoE", 9.5, "start", "bold", DARK)
y = y0 + H3 + 20

# ================= ④ KV 压缩 =================
H4 = 520
y0 = y
y = f.section(y, H4, "④ KV 怎么压小：同为 H_{q}=128、d_{h}=256，每 token 每层存的元素从 65,536 压到 256", "A.2.1 · A.2.2 · A.2.3 · A.2.4 · A.2.5")
rows = [("MHA", 65536, "每头独立 K、V", "mha", 1), ("GQA-8", 4096, "8 组，每组 16 头共用", "gqa", 16), ("MQA", 512, "全部头共用 1 组 K、V", "mqa", 128),
        ("MLA", 576, "存 512 latent + 64 RoPE", "mla", 128), ("Shared-KV（M4）", 256, "1 个向量同时当 K 和 V", "skv", 128)]
QX0 = 210
for k, (nm, e, how, kind, G) in enumerate(rows):
    yy = y + 14 + k * 62
    m4 = kind == "skv"
    if m4:
        f.rect(52, yy - 8, 1096, 60, "#FFF7ED", ORANGE, 1.4, 8)
    f.text(60, yy + 16, nm, 12.5, "start", "bold", DARK if m4 else INK)
    f.text(60, yy + 34, how, 9.5, "start", "normal", MUTED)
    qs = [QX0 + j * 15 for j in range(16)]
    for q in qs:
        f.dot(q, yy + 6, 4, "#fff", ORANGE, 1.2)
    ky = yy + 34
    if kind == "mha":
        for q in qs:
            f.line(q, yy + 10, q, ky, ORANGE, 0.8)
            f.rect(q - 3, ky, 3, 10, BLUE, "none")
            f.rect(q, ky, 3, 10, GREEN, "none")
    elif kind == "gqa":
        for g in range(2):
            gx = QX0 + 52 + g * 120
            for q in qs[g * 8:(g + 1) * 8]:
                f.line(q, yy + 10, gx, ky, ORANGE, 0.8)
            f.rect(gx - 7, ky, 7, 10, BLUE, "none")
            f.rect(gx, ky, 7, 10, GREEN, "none")
    elif kind == "mla":
        cx = QX0 + 112
        for q in qs:
            f.line(q, yy + 10, cx, ky, PURPLE, 0.6)
        f.rect(cx - 20, ky, 32, 10, PURPLE, "none", 0, 1)
        f.rect(cx + 12, ky, 6, 10, DARK, "none")
    else:
        cx = QX0 + 112
        for q in qs:
            f.line(q, yy + 10, cx, ky, ORANGE, 0.6)
        if m4:
            f.rect(cx - 8, ky, 4, 10, DARK, "none")
            f.rect(cx - 4, ky, 12, 10, ORANGE, "none")
        else:
            f.rect(cx - 8, ky, 8, 10, BLUE, "none")
            f.rect(cx, ky, 8, 10, GREEN, "none")
    w = 14 + 300 * math.log10(e / 128) / math.log10(65536 / 128)
    f.rect(470, yy + 4, w, 20, RED if e > 4000 else (ORANGE if m4 else BLUE), "none", 0, 3, op=0.85)
    f.text(476 + w, yy + 19, f"{e:,} 元素", 11.5, "start", "bold", DARK if m4 else INK)
    f.text(870, yy + 12, f"G = {G}", 11, "start", "bold", GREEN if G >= 128 else (ORANGE if G > 1 else RED))
    f.text(870, yy + 30, {"mha": "强度 ≈1 FLOP/B", "gqa": "常见 G 8–16", "mqa": "K、V 仍分存两份", "mla": "吸收后 = 128 头 MQA", "skv": "强度 224（G=8 时 14）"}[kind], 9.5, "start", "normal", MUTED)
f.text(QX0 - 4, y + 4, "16 个 query 头（共 128，示意）→ 缓存", 9.5, "start", "normal", MUTED)
f.text(470, y + 4, "每 token 每层元素（对数）", 9.5, "start", "normal", MUTED)
by_ = y + 330
f.line(48, by_ - 8, 1152, by_ - 8, "#D5DAE1", 1, dash=True)
f.text(60, by_ + 10, "MLA 推理时“吸收”：不还原 K、V，把上投影并进 Q、O", 12, "start", "bold", PURPLE)
f.chain(60, by_ + 24, ["c = W^{D}h（存 512 维）", "W^{UK} 并进 W_{Q}", "W^{UV} 并进 W_{O}", "RoPE 走独立 64 维"], PURPLE, size=10)
f.text(60, by_ + 72, "DeepSeek-V2：相对 DeepSeek 67B KV −93.3%、吞吐 5.76×；训练/prefill 仍要解压 → 两套 kernel", 10, "start", "normal", MUTED)
f.text(60, by_ + 90, "Kimi K2 把头数 128 → 64：128K 下 128 头推理 FLOPs 多约 83%", 10, "start", "normal", MUTED)
CX = 700
f.text(CX, by_ + 10, "M4 的 c_{j}（256 维，FP8 每 token 每层 256 B）", 12, "start", "bold", DARK)
f.rect(CX, by_ + 26, 64, 22, DARK, "none", 0, 2, op=0.85)
f.rect(CX + 64, by_ + 26, 192, 22, ORANGE, "none", 0, 2, op=0.55)
f.text(CX + 32, by_ + 41, "64 RoPE", 9.5, "middle", "bold", "#FFFFFF", halo=False)
f.text(CX + 160, by_ + 41, "192 不旋转", 9.5, "middle", "bold", INK, halo=False)
f.path(f"M{CX} {by_ + 54}V{by_ + 60}H{CX + 256}V{by_ + 54}", BLUE, 1.2)
f.text(CX + 128, by_ + 72, "key 用全部 256", 10, "middle", "bold", BLUE)
f.path(f"M{CX + 64} {by_ + 78}V{by_ + 84}H{CX + 256}V{by_ + 78}", GREEN, 1.2)
f.text(CX + 160, by_ + 96, "value 只取 192", 10, "middle", "bold", GREEN)
f.text(CX + 270, by_ + 41, "68 层 17 KiB/token", 10, "start", "bold", DARK)
f.text(CX + 270, by_ + 60, "24 GB 放约 138 万 token", 10, "start", "normal", MUTED)
f.text(CX + 270, by_ + 76, "（MHA BF16 约 2,700）", 10, "start", "normal", MUTED)
f.text(CX, by_ + 118, "跨层再压：CLA 每 2 层共 1 份 KV（再 ÷2）；YOCO 只存 1 份全局 KV；M4 每层已只 256，未采用", 10, "start", "normal", MUTED)
y = y0 + H4 + 20

# ================= ⑤ 对比 =================
H5 = 420
y0 = y
y = f.section(y, H5, "⑤ 经典 vs 新做法：同一个输入，一个数字", "A.1.3 · A.2.2 · A.2.3 · A.2.4")
L, R_ = 250, 720
f.text(L, y + 4, "经典做法", 12, "start", "bold", RED)
f.text(R_, y + 4, "新做法", 12, "start", "bold", GREEN)


def crow(yy, label, ids, dl, dr, lt, rt):
    f.text(60, yy + 16, label, 12, "start", "bold")
    f.text(60, yy + 34, ids, 9.5, "start", "normal", MUTED)
    dl(L, yy)
    dr(R_, yy)
    f.verdict(L, yy + 50, False, lt, 10.5)
    f.verdict(R_, yy + 50, True, rt, 10.5)


def bar(v, vmax, col, lab, w0=240):
    def g(x, yy):
        f.rect(x, yy + 8, w0 * v / vmax, 20, col, "none", 0, 3, op=0.85)
        f.text(x + w0 * v / vmax + 6, yy + 23, lab, 10.5, "start", "bold", col)
    return g


crow(y + 16, "nanolm 高 LR 冒烟", "A.1.3", bar(47.4, 47.4, RED, "max logit 47.4 · bpb 0.384"), bar(11.5, 47.4, GREEN, "max logit 11.5 · bpb 0.305"),
     "不加 QK-Norm：logit 无上界、softmax 饱和", "per-head QK-Norm（先于 RoPE）：上界只看 γ")
crow(y + 86, "Llama 2 70B 每 token KV", "A.2.2", bar(2.5 * 1024, 2.5 * 1024, RED, "2.5 MiB（若用 MHA 64 头）"), bar(320, 2.5 * 1024, GREEN, "320 KiB（GQA-8）"),
     "MHA：KV 随头数线性涨", "GQA-8：KV 少 8×，可从 MHA 均值池化 + 5% 算力 uptrain")
crow(y + 156, "MQA 的 1 个 KV 头", "A.2.2 · A.2.4", bar(64, 256, RED, "d_{h} 64–128：窄而共享"), bar(256, 256, GREEN, "d_{h} 256 + 128 个 Q 头"),
     "经典 MQA：KV 容量不够，工业界退回 GQA-8", "M4：宽而共享，容量从 query 侧补")
crow(y + 226, "每个 score 的矩阵运算", "A.2.3 · A.2.4", bar(2 * 1088, 2 * 1088, RED, "2·1,088（MLA 吸收，576 维 K）"), bar(2 * 448, 2 * 1088, GREEN, "2·448（256 K + 192 V）"),
     "MLA：KV 576，训练 / 推理两套形态", "Shared-KV：KV 256，同一形态、无需上投影")
crow(y + 296, "FP8 下自己看自己的误差", "A.2.4", bar(0.97, 0.97, RED, "≈ 0.97（VO-RoPE 转回）"), bar(0.022, 0.97, GREEN, "≈ 2.2e−2（value 不旋转）"),
     "VO-RoPE：低精度下“旋转再转回”不可逆", "Rotary-free value：代价是 value 少 64 维、不带位置")
y = y0 + H5 + 20

y = lineage_panel(f, y, "A1", "⑥")
finish(f, y, "A1", "账本：minimind d=768、8Q/4KV、d_h=96、I=2,048，FFN 3dI=4.72M · RMSNorm 快 7%–64% · QK-Norm max logit 47.4→11.5、bpb 0.384→0.305 · soft-cap 50/30、z-loss 10^−4 · "
       "KV 元素/token/层（H_q=128、d_h=256）：MHA 65,536 / GQA-8 4,096 / MQA 512 / MLA 576 / M4 256 · Llama 2 70B 320 KiB vs 2.5 MiB · G 8→128 强度 14→224 · "
       "M4 FP8 每词 17 KiB，24 GB 约 138 万 token · 注意力热力、HC 矩阵、深度条为示意，玩具数值代码算")

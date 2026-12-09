"""画 MiniMax-M4 单层结构与矩阵形状图（00-map-and-lab 课用）。数字全部来自课文 §配置验算。
运行：python draw_m4_layer.py → 同目录生成 m4-layer-structure-shapes.svg，再用 rsvg-convert 转 PNG。
矩阵块的长宽按维度的对数比例画：px = S·log2(n/16)，真实比例差上千倍，线性画看不出来。"""
from __future__ import annotations

import math
import re
from pathlib import Path

W, H = 1180, 2000
S = 8
FONT = "PingFang SC, Helvetica, sans-serif"
C = {"attn": ("#FDEBD3", "#E0893A"), "ffn": ("#DCEBFA", "#3F86CC"), "norm": ("#FFF4C2", "#C9A227"),
     "idx": ("#DFF3E4", "#3E9A5C"), "emb": ("#FBDDE6", "#CC5B83"), "gray": ("#F6F7F9", "#8A94A6")}
INK, MUTED = "#1F2937", "#5B6474"
out: list[str] = []


def px(n: int) -> float:
    return S * math.log2(n / 16)


def rich(s: str, size: float) -> str:
    """a_{b} 下标、a^{b} 上标 → tspan。"""
    parts, pos = [], 0
    for m in re.finditer(r"([_^])\{([^}]*)\}", s):
        parts.append(("n", s[pos:m.start()]))
        parts.append(("sub" if m[1] == "_" else "sup", m[2]))
        pos = m.end()
    parts.append(("n", s[pos:]))
    res, shift = [], 0.0
    for kind, txt in parts:
        if not txt:
            continue
        target = {"n": 0.0, "sub": size * 0.28, "sup": -size * 0.38}[kind]
        fs = size if kind == "n" else size * 0.68
        txt = txt.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        res.append(f'<tspan dy="{target - shift:.1f}" font-size="{fs:.1f}">{txt}</tspan>')
        shift = target
    return "".join(res)


def text(x, y, s, size=14, anchor="start", weight="normal", color=INK, rotate=None):
    rot = f' transform="rotate({rotate} {x} {y})"' if rotate else ""
    out.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" text-anchor="{anchor}" '
               f'font-weight="{weight}" fill="{color}" stroke="#fff" stroke-width="3" stroke-linejoin="round" paint-order="stroke"{rot}>{rich(s, size)}</text>')


def box(x, y, w, h, kind, r=8, dash=False, sw=1.6):
    fill, stroke = C[kind]
    d = ' stroke-dasharray="6 4"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def label_box(cx, y, w, h, kind, s, size=14, weight="normal"):
    box(cx - w / 2, y, w, h, kind)
    text(cx, y + h / 2 + size * 0.36, s, size, "middle", weight)


def grid(x, y, w, h, kind, rows=0, cols=0, dark_cols=0):
    fill, stroke = C[kind]
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
    if dark_cols and cols:
        out.append(f'<rect x="{x}" y="{y}" width="{w * dark_cols / cols}" height="{h}" fill="{stroke}" opacity="0.55"/>')
    for i in range(1, rows):
        out.append(f'<line x1="{x}" y1="{y + h * i / rows}" x2="{x + w}" y2="{y + h * i / rows}" stroke="{stroke}" stroke-width="0.6" opacity="0.6"/>')
    for j in range(1, cols):
        out.append(f'<line x1="{x + w * j / cols}" y1="{y}" x2="{x + w * j / cols}" y2="{y + h}" stroke="{stroke}" stroke-width="0.6" opacity="0.6"/>')


def matrix(x, y, rows, cols, kind, name, left, bottom):
    """权重矩阵块：高 = 行数，宽 = 列数（对数比例）；左边标行维，下边标列维。返回 (宽, 高)。"""
    w, h = px(cols), px(rows)
    grid(x, y, w, h, kind, 4, 4)
    text(x + w / 2, y + h / 2 + 5, name, 14, "middle", "bold")
    text(x - 6, y + h / 2, left, 11, "middle", color=MUTED, rotate=-90)
    text(x + w / 2, y + h + 15, bottom, 11, "middle", color=MUTED)
    return w, h


def arrow(x1, y1, x2, y2, color="#4B5563", sw=1.6):
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}" marker-end="url(#ah)"/>')


def path(d, color="#4B5563", sw=1.6, end=True):
    m = ' marker-end="url(#ah)"' if end else ""
    out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{m}/>')


def plus(cx, cy):
    out.append(f'<circle cx="{cx}" cy="{cy}" r="11" fill="#fff" stroke="#4B5563" stroke-width="1.6"/>')
    out.append(f'<path d="M{cx - 6} {cy}H{cx + 6}M{cx} {cy - 6}V{cy + 6}" stroke="#4B5563" stroke-width="1.6"/>')


SPINE = 330  # 主干 x

# ---------- 标题 ----------
text(W / 2, 44, "MiniMax-M4 单层结构与矩阵形状", 28, "middle", "bold")
text(W / 2, 72, "d = 7,168 · 68 层（前 4 层 Dense FFN + 后 64 层 MoE）· 每层都是 MSA2 稀疏注意力 · 矩阵块长宽按维度的对数比例画", 13, "middle", color=MUTED)

# ---------- 顶部：输出 ----------
text(SPINE, 104, "下一个 token 的概率 ∈ ℝ^{200,064}", 14, "middle")
arrow(SPINE, 140, SPINE, 112)
label_box(SPINE, 140, 130, 32, "gray", "Softmax")
arrow(SPINE, 196, SPINE, 174)
box(SPINE - 210, 196, 420, 96, "emb")
text(SPINE - 195, 250, "LM Head", 16, "start", "bold")
mw, mh = matrix(SPINE - 90, 205, 7168, 200064, "emb", "W_{head}", "d", "V = 200,064")
text(SPINE + 30, 232, "[d × V] = [7,168 × 200,064]", 12)
text(SPINE + 30, 250, "≈ 1.43B（V 为假设值）", 12, color=MUTED)
arrow(SPINE, 330, SPINE, 294)
label_box(SPINE, 330, 130, 30, "norm", "RMSNorm")
arrow(SPINE, 380, SPINE, 362)

# ---------- 第 ℓ 层大框 ----------
LX, LY, LW, LH = 60, 380, 1090, 1350
out.append(f'<rect x="{LX}" y="{LY}" width="{LW}" height="{LH}" rx="14" fill="#FAFBFC" stroke="#9AA3B2" stroke-width="1.8"/>')
text(LX + 16, LY + 30, "第 ℓ 层", 18, "start", "bold")
text(28, LY + LH / 2, "× 68 层", 20, "middle", "bold", rotate=-90)

# ---------- 子层 2：FFN / MoE ----------
FY = 420
box(80, FY, 1050, 430, "gray", 12, dash=True, sw=1.2)
text(96, FY + 24, "子层 2：FFN（第 5–68 层为 MoE；第 1–4 层换成 Dense SwiGLU，f_{d} = 25,600（假设值），3·d·f_{d} ≈ 550.5M）", 13, "start", "bold")
plus(SPINE, FY + 52)
arrow(SPINE, FY + 41, SPINE, 392)
# 汇总
label_box(SPINE, FY + 82, 400, 34, "ffn", "MoE(x) = Shared(x) + Σ_{i∈Top-4} g_{i}(x) · Expert_{i}(x)", 14)
arrow(SPINE, FY + 82, SPINE, FY + 64)
# 专家行
EY = FY + 150
text(SPINE - 175, EY - 12, "384 个 Routed Experts（每层）", 13, "start", color=MUTED)
hot = {2, 7, 15, 19}
xs = [SPINE - 175 + i * 17 for i in range(12)] + [SPINE + 60 + i * 17 for i in range(8)]
for i, x in enumerate(xs):
    fill, stroke = ("#F59E42", "#C2410C") if i in hot else ("#FFFFFF", "#3F86CC")
    out.append(f'<rect x="{x}" y="{EY}" width="13" height="18" rx="2" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')
text(SPINE + 40, EY + 14, "…", 16, "middle")
text(SPINE - 175, EY + 36, "橙色 = 本 token 选中的 4 个专家（Top-4）", 12, color="#C2410C")
out.append(f'<rect x="{SPINE + 215}" y="{EY - 2}" width="18" height="22" rx="3" fill="#2563EB" stroke="#1E40AF" stroke-width="1.4"/>')
text(SPINE + 224, EY - 10, "Shared Expert", 12, "middle")
text(SPINE + 224, EY + 36, "×1，始终激活", 12, "middle", color=MUTED)
for x in [xs[i] + 6 for i in sorted(hot)] + [SPINE + 224]:
    path(f"M{x} {EY}L{SPINE} {FY + 118}", "#9CA3AF", 1, end=False)
# Router
RY = FY + 230
text(SPINE - 175, RY - 10, "路由分数 g ∈ ℝ^{384}，选 Top-4（k = 4）", 12, color=MUTED)
for i in range(24):
    on = i in {3, 9, 14, 20}
    out.append(f'<rect x="{SPINE - 175 + i * 9}" y="{RY}" width="9" height="12" fill="{"#F59E42" if on else "#FFFFFF"}" stroke="#3F86CC" stroke-width="0.8"/>')
arrow(SPINE, RY - 2, SPINE, EY + 46)
box(SPINE - 175, RY + 30, 350, 100, "ffn")
text(SPINE - 160, RY + 82, "Router", 16, "start", "bold")
matrix(SPINE - 70, RY + 40, 7168, 384, "ffn", "W_{r}", "d", "E = 384")
text(SPINE + 0, RY + 66, "[d × E] = [7,168 × 384]", 12)
text(SPINE + 0, RY + 84, "≈ 2.75M", 12, color=MUTED)
arrow(SPINE, RY + 30, SPINE, RY + 16)
label_box(SPINE, FY + 380, 130, 30, "norm", "RMSNorm")
arrow(SPINE, FY + 380, SPINE, RY + 132)
# 放大一个专家
ZX, ZY = 600, FY + 50
box(ZX, ZY, 510, 330, "ffn", 12, dash=True, sw=1.2)
path(f"M{xs[19] + 13} {EY + 9}L{ZX} {ZY + 165}", "#3F86CC", 1, end=False)
text(ZX + 16, ZY + 26, "放大一个专家（SwiGLU，每个 Routed / Shared 专家都一样）", 13, "start", "bold")
gx = ZX + 40
w1, _ = matrix(gx, ZY + 50, 7168, 5120, "ffn", "W_{gate}", "d = 7,168", "f = 5,120")
matrix(gx + w1 + 50, ZY + 50, 7168, 5120, "ffn", "W_{up}", "d", "f = 5,120")
matrix(gx + 2 * w1 + 100, ZY + 50, 5120, 7168, "ffn", "W_{down}", "f", "d = 7,168")
text(gx, ZY + 165, "[d × f]", 12, color=MUTED)
text(gx + w1 + 50, ZY + 165, "[d × f]", 12, color=MUTED)
text(gx + 2 * w1 + 100, ZY + 165, "[f × d]", 12, color=MUTED)
text(ZX + 20, ZY + 205, "Expert(x) = W_{down}( SiLU(W_{gate} x) ⊙ W_{up} x )", 15)
text(ZX + 20, ZY + 235, "参数 = 3·d·f = 3 × 7,168 × 5,120 ≈ 110.1M / 专家", 14)
text(ZX + 20, ZY + 262, "每层激活 4 + 1 = 5 个专家：5 × 110.1M ≈ 0.55B", 13, color=MUTED)
text(ZX + 20, ZY + 286, "每层共 384 + 1 = 385 个专家：≈ 42.4B（只占显存，不占算力）", 13, color=MUTED)
text(ZX + 20, ZY + 310, "64 个 MoE 层的 routed experts 合计 ≈ 2,705.8B，占总参 98.8%", 13, color=MUTED)

# 子层 2 的残差
path(f"M{SPINE} {FY + 448}H{115}V{FY + 52}H{SPINE - 12}")
arrow(SPINE, FY + 470, SPINE, FY + 412)

# ---------- 子层 1：MSA2 ----------
AY = 880
box(80, AY, 1050, 830, "gray", 12, dash=True, sw=1.2)
text(96, AY + 24, "子层 1：MSA2 稀疏注意力（68 层都有）    合计 ≈ 428.5M / 层 = 234.9 + 1.8 + 176.2 + 15.6（M）", 13, "start", "bold")
plus(SPINE, AY + 52)
arrow(SPINE, AY + 41, SPINE, FY + 472)
# Main Branch 框
MX, MY, MW, MH = 130, AY + 70, 470, 690
box(MX, MY, MW, MH, "attn", 12, sw=1.4)
text(MX + 14, MY + 24, "Main Branch（主分支）", 15, "start", "bold")
# W_O
OY = MY + 40
arrow(SPINE, OY, SPINE, AY + 64)
mw, mh = matrix(SPINE - 120, OY, 24576, 7168, "attn", "W_{O}", "H_{q}·d_{v}", "d = 7,168")
text(SPINE - 120 + mw + 14, OY + 26, "[H_{q}·d_{v} × d] = [128×192 × 7,168]", 12)
text(SPINE - 120 + mw + 14, OY + 44, "= [24,576 × 7,168] ≈ 176.2M", 12)
text(SPINE - 120 + mw + 14, OY + 62, "把 128 个头的 192 维输出拼起来投回 d", 12, color=MUTED)
# 注意力计算
QY = OY + 125
box(MX + 15, QY, MW - 30, 150, "attn", 8, sw=1.0)
arrow(SPINE, QY, SPINE, OY + mh + 22)
text(MX + 28, QY + 22, "注意力（每个头 h；K、V 只取选中的 128 块 × 16 = 2,048 个 token）", 12, "start", "bold")
def tensor(x, y, rows, cols, name, shape, dark=0):
    w, h = px(cols), px(rows)
    grid(x, y, w, h, "attn", 3, 4, dark)
    text(x + w / 2, y - 5, name, 13, "middle", "bold")
    text(x + w / 2, y + h + 14, shape, 10.5, "middle", color=MUTED)
    return x + w
x = MX + 30
x = tensor(x, QY + 46, 128, 256, "q", "128 × 256", 1) + 12; text(x, QY + 64, "×", 15); x += 16
x = tensor(x, QY + 46, 256, 2048, "K^{T}", "256 × 2,048") + 12; text(x, QY + 64, "→", 15); x += 20
x = tensor(x, QY + 46, 128, 2048, "S（softmax 后）", "128 × 2,048") + 12; text(x, QY + 64, "×", 15); x += 16
x = tensor(x, QY + 46, 2048, 192, "V", "2,048 × 192") + 12; text(x, QY + 64, "=", 15); x += 16
tensor(x, QY + 46, 128, 192, "O", "128 × 192")
text(SPINE + 10, QY + 140, "o_{h} = softmax( q_{h} K^{T} / √d_{h} ) V，  d_{h} = 256", 14, "middle")
# q 与 c_j
TY = QY + 205
qx = MX + 40
grid(qx, TY, 120, 60, "attn", 8, 16, 4)
text(qx + 60, TY - 8, "q：[H_{q} × d_{h}] = [128 × 256]", 12, "middle", "bold")
text(qx + 60, TY + 76, "深色 = 前 64 维加 RoPE", 11, "middle", color=MUTED)
arrow(qx + 60, TY, qx + 60, QY + 152)
cx0 = MX + 230
grid(cx0, TY + 20, 192, 16, "attn", 1, 16, 4)
text(cx0, TY - 10, "c_{j} ∈ ℝ^{256}：KV cache", 12, "start", "bold")
text(cx0, TY + 8, "每 token 每层只存这 256 个数（FP8）", 12, "start", color=MUTED)
text(cx0 + 24, TY + 52, "c^{R}：64 维", 11, "middle", color="#B45309")
text(cx0 + 120, TY + 52, "c^{N}：192 维，不旋转", 11, "middle", color=MUTED)
text(cx0, TY + 74, "k_{j} = [ R_{j} c^{R}_{j} ; c^{N}_{j} ] ∈ ℝ^{256}", 13)
text(cx0, TY + 94, "v_{j} = c^{N}_{j} ∈ ℝ^{192}（key 和 value 共用 c_{j}）", 13)
arrow(cx0 + 96, TY + 20, cx0 + 96, QY + 152)
# Norm / RoPE
NY = TY + 110
label_box(qx + 60, NY + 4, 170, 26, "attn", "Partial RoPE（前 64 维）", 12)
arrow(qx + 60, NY + 4, qx + 60, TY + 82)
label_box(qx + 60, NY + 40, 170, 26, "norm", "per-head QK-Norm", 12)
arrow(qx + 60, NY + 40, qx + 60, NY + 32)
label_box(cx0 + 96, NY + 40, 250, 26, "norm", "Norm（作用在 c_{j} 上，先 Norm 后 RoPE）", 11.5)
path(f"M{cx0 + 96} {NY + 40}V{NY + 6}H{cx0 + 210}V{TY + 102}", end=False)
arrow(cx0 + 210, TY + 102, cx0 + 194, TY + 36)
# W_Q / W_KV
WY = NY + 90
mw, mh = matrix(MX + 25, WY, 7168, 32768, "attn", "W_{Q}", "d = 7,168", "H_{q}·d_{h} = 128 × 256 = 32,768")
arrow(qx + 60, WY, qx + 60, NY + 68)
text(MX + 25, WY + mh + 34, "[d × H_{q}d_{h}] ≈ 234.9M", 12)
kw, kh = matrix(cx0 + 80, WY, 7168, 256, "attn", "", "d", "d_{h} = 256")
text(cx0 + 80 + kw / 2, WY + kh / 2 - 4, "W", 14, "middle", "bold")
text(cx0 + 80 + kw / 2, WY + kh / 2 + 12, "KV", 9, "middle", "bold")
arrow(cx0 + 96, WY, cx0 + 96, NY + 68)
text(cx0 + 80 + kw + 10, WY + 30, "[d × d_{h}] = [7,168 × 256]", 12)
text(cx0 + 80 + kw + 10, WY + 48, "≈ 1.8M（1 个 KV 头，128 个 q 头共享）", 12, color=MUTED)
# 输入 RMSNorm
NY2 = AY + 775
label_box(SPINE, NY2, 130, 30, "norm", "RMSNorm")
path(f"M{SPINE} {NY2}V{MY + MH + 6}H{qx + 60}V{WY + 72}")
path(f"M{SPINE} {MY + MH + 6}H{cx0 + 96}V{WY + 72}")
# Index Branch
IX, IY, IW, IH = 630, AY + 70, 480, 560
box(IX, IY, IW, IH, "idx", 12, sw=1.4)
text(IX + 14, IY + 24, "Index Branch（索引器）", 15, "start", "bold")
text(IX + 14, IY + 44, "参数 ≈ 15.6M / 层；给全部历史按块打分，只挑块，不算注意力", 12, color=MUTED)
icx = IX + IW / 2
label_box(icx, IY + 66, 400, 46, "idx", "", 13)
text(icx, IY + 85, "选 Top-128 块（每块 16 个 token）", 13, "middle", "bold")
text(icx, IY + 104, "另加两个必选块：序列首块（sink）+ 本地块", 12, "middle")
path(f"M{icx - 200} {IY + 89}H{MX + MW + 6}V{QY + 75}H{MX + MW - 15}")
text(MX + MW + 10, QY + 68, "块索引", 12, "start", color="#2F7A49")
label_box(icx, IY + 150, 400, 46, "idx", "", 13)
text(icx, IY + 169, "块打分：先在块内 4 个压缩 key 上取 max，再对 16 个头取 max", 12, "middle")
text(icx, IY + 188, "推理时只用 matmul + max，不算 exp", 12, "middle", color=MUTED)
arrow(icx, IY + 150, icx, IY + 114)
label_box(icx, IY + 234, 400, 46, "idx", "", 13)
text(icx, IY + 253, "压缩 key：每 4 个 token 池化成 1 个（每块 16 token → 4 个 key）", 12, "middle")
text(icx, IY + 272, "池化不跨文档；折合每 token 32 个元素的 cache", 12, "middle", color=MUTED)
arrow(icx, IY + 234, icx, IY + 198)
qix, kix = IX + 70, IX + 300
label_box(qix + 60, IY + 316, 180, 26, "norm", "Norm + RoPE（64 维）", 12)
label_box(kix + 60, IY + 316, 180, 26, "norm", "Norm + RoPE（64 维）", 12)
arrow(qix + 60, IY + 316, icx - 40, IY + 282)
arrow(kix + 60, IY + 316, icx + 40, IY + 282)
text(qix + 66, IY + 362, "q^{I}：H_{I} = 16 头 × d_{I} = 128", 12, "start")
text(kix + 66, IY + 362, "k^{I}：1 头 × 128", 12, "start")
mw, mh = matrix(qix + 30, IY + 380, 7168, 2048, "idx", "W_{IQ}", "d", "H_{I}d_{I} = 2,048")
arrow(qix + 60, IY + 380, qix + 60, IY + 344)
text(qix + 30 + mw + 10, IY + 405, "[d × 16·128]", 12)
text(qix + 30 + mw + 10, IY + 423, "≈ 14.7M", 12, color=MUTED)
mw2, _ = matrix(kix + 48, IY + 380, 7168, 128, "idx", "", "d", "d_{I} = 128")
text(kix + 48 + mw2 / 2, IY + 412, "W", 13, "middle", "bold")
text(kix + 48 + mw2 / 2, IY + 426, "IK", 8, "middle", "bold")
arrow(kix + 60, IY + 380, kix + 60, IY + 344)
text(kix + 48 + mw2 + 10, IY + 405, "[d × 128]", 12)
text(kix + 48 + mw2 + 10, IY + 423, "≈ 0.9M", 12, color=MUTED)
text(icx, IY + 500, "输入 x^{I} = RMSNorm( 第 ℓ−2 层注意力之后的中间激活 )", 12.5, "middle", "bold")
text(icx, IY + 520, "2 层前瞻：提前两层就知道要哪些块，可以提前把 KV 从内存 / SSD 取回", 12, "middle", color=MUTED)
text(icx, IY + 540, "第 1、2 层没有前两层，用本层输入", 12, "middle", color=MUTED)
path(f"M{icx} {IY + 486}V{IY + 470}H{qix + 60}V{IY + 474}", end=False)
path(f"M{qix + 60} {IY + 470}V{IY + 465}", end=False)
path(f"M{icx} {IY + 470}H{kix + 60}V{IY + 474}", end=False)
# 子层 1 的残差
path(f"M{SPINE} {NY2 + 48}H{115}V{AY + 52}H{SPINE - 12}")
arrow(SPINE, LY + LH + 30, SPINE, NY2 + 32)

# ---------- 底部：Embedding ----------
BY = LY + LH + 30
text(SPINE + 10, BY + 14, "x ∈ ℝ^{7,168}", 13)
box(SPINE - 210, BY + 30, 420, 130, "emb")
text(SPINE - 195, BY + 100, "Embedding", 16, "start", "bold")
mw, mh = matrix(SPINE - 70, BY + 38, 200064, 7168, "emb", "E", "V = 200,064", "d = 7,168")
text(SPINE + 20, BY + 80, "[V × d] = [200,064 × 7,168]", 12)
text(SPINE + 20, BY + 98, "≈ 1.43B（V 为假设值）", 12, color=MUTED)
text(SPINE + 20, BY + 116, "按 token id 查表取一行", 12, color=MUTED)
arrow(SPINE, BY + 30, SPINE, BY + 22)
text(SPINE, BY + 192, "输入 tokens", 14, "middle")
arrow(SPINE, BY + 176, SPINE, BY + 162)

# ---------- 右下：参数记账 ----------
PX, PY = 600, BY + 18
out.append(f'<rect x="{PX}" y="{PY}" width="550" height="178" rx="10" fill="#FFFFFF" stroke="#9AA3B2" stroke-width="1.4"/>')
text(PX + 16, PY + 26, "参数记账（L = 68，L_{d} = 4，L_{m} = 64，E = 384，k = 4，f = 5,120）", 13, "start", "bold")
text(PX + 16, PY + 52, "N_{total} = 2Vd + L·N_{attn} + L_{d}·3df_{d} + L_{m}[(E+1)·3df + dE]", 13)
text(PX + 36, PY + 72, "≈ 2.747T（本课验算） vs 论文 2.74T", 12, color=MUTED)
text(PX + 16, PY + 98, "N_{active} = Vd + L·N_{attn} + L_{d}·3df_{d} + L_{m}[(k+1)·3df + dE]", 13)
text(PX + 36, PY + 118, "≈ 68.2B（含 LM head） vs 论文 66B；注意力约占激活的 43%", 12, color=MUTED)
text(PX + 16, PY + 144, "KV：256 元素 / token / 层 × 68 层；1M（2^{20}）上下文 ≈ 17.0 GiB（FP8）", 12.5)
text(PX + 16, PY + 164, "加上索引器的压缩 key ≈ 19.1 GiB", 12, color=MUTED)

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
       '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
       '<path d="M0 0L10 5L0 10z" fill="#4B5563"/></marker></defs>'
       f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>' + "".join(sorted(out, key=lambda e: e.startswith("<text"))) + "</svg>")
Path(__file__).with_name("m4-layer-structure-shapes.svg").write_text(svg, encoding="utf-8")

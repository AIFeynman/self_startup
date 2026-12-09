"""画 Shared-KV MQA 图（第 01 课用）：显存装不装得下、每步搬运与计算、RoPE 只转 64 维、VO-RoPE 舍入、QK-Norm。
每个面板用一个算得出的例子：KV 字节、H100 上的微秒、旋转后的向量取值、BF16 舍入后的数。
数字来自课文“论文数字 vs 本课结果”表与 spec/points.json（MSA2-02/03/04）。运行后用 rsvg-convert -z 1.5 转 PNG。"""
import math

import torch

from m4_draw_kit import *  # noqa: F403

W, H = 1200, 2351
ORANGE, DARK, RED, GREEN, BLUE, PURPLE = "#E0893A", "#B45309", "#D92D20", "#3E9A5C", "#3F86CC", "#7C5CC4"
HBM_BW, TFLOPS = 3.35e12, 989e12


def rect(x, y, w, h, fill, stroke="none", sw=1.0, r=0, dash=False):
    d = ' stroke-dasharray="4 3"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def line(x1, y1, x2, y2, color="#9AA3B2", sw=1.0, dash=False):
    d = ' stroke-dasharray="4 3"' if dash else ""
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{d}/>')


def dot(x, y, r=5, fill="#FFFFFF", stroke=ORANGE):
    out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')


def section(y, h, title, ids):
    box(30, y, W - 60, h, "gray", 12, dash=True, sw=1.2)
    text(48, y + 28, title, 17, "start", "bold")
    text(W - 48, y + 28, ids, 11.5, "end", color=MUTED)


def vec(cx, cy, ang, ln, color, label="", sw=2.4):
    x2, y2 = cx + ln * math.cos(ang), cy - ln * math.sin(ang)
    out.append(f'<line x1="{cx}" y1="{cy}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}" marker-end="url(#ah)"/>')
    if label:
        text(x2 + 8 * math.cos(ang), y2 - 8 * math.sin(ang) + 4, label, 12, "middle", "bold", color=color)


def plane(cx, cy, r):
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#FFFFFF" stroke="#C3C9D3" stroke-width="1"/>')
    line(cx - r - 6, cy, cx + r + 6, cy, "#E3E6EB")
    line(cx, cy - r - 6, cx, cy + r + 6, "#E3E6EB")


text(W / 2, 44, "Shared-KV MQA：128 个 query 头共用一份 256 维的 KV", 26, "middle", "bold")
text(W / 2, 72, "M4 每 token 每层只缓存 c_{j} ∈ ℝ^{256}：前 64 维加 RoPE 只当 key，后 192 维不旋转、既当 key 又当 value", 13, "middle", color=MUTED)

# ---------------- ① 装不装得下 ----------------
Y1 = 96
section(Y1, 350, "① 1M 上下文的 KV，一张卡装得下吗？（单个请求，68 层，FP8）", "MSA2-02")
CARD_GIB = 288e9 / 2**30
cols = [("MHA", "Vaswani 2017", "mha", 65536, "每头一份 K、V"),
        ("GQA（8 组）", "Ainslie 2023", "gqa", 4096, "16 头共用一组"),
        ("MQA", "Shazeer 2019", "mqa", 512, "全部头共用一组"),
        ("MLA", "DeepSeek-V2 2024", "mla", 576, "存 512+64 潜向量"),
        ("MSA2（M4）", "MiniMax 2026", "m4", 256, "K、V 是同一个向量")]
CX0, CWD = 52, 222
for i, (name, who, kind, n, how) in enumerate(cols):
    x = CX0 + i * CWD
    cx = x + CWD / 2 - 6
    if kind == "m4":
        rect(x, Y1 + 44, CWD - 12, 296, "#FFF7ED", ORANGE, 1.8, 10)
    text(cx, Y1 + 66, name, 15, "middle", "bold")
    text(cx, Y1 + 83, who, 10.5, "middle", color=MUTED)
    qy, ky = Y1 + 100, Y1 + 140
    qs = [cx - 63 + j * 18 for j in range(8)]
    for q in qs:
        dot(q, qy, 4.5)
    if kind == "mha":
        for q in qs:
            line(q, qy + 5, q, ky, ORANGE)
            rect(q - 4, ky, 8, 12, "#DCEBFA", BLUE, 0.9)
    elif kind == "gqa":
        for g in range(2):
            gx = cx - 36 + g * 72
            for q in qs[g * 4:(g + 1) * 4]:
                line(q, qy + 5, gx, ky, ORANGE)
            rect(gx - 7, ky, 14, 12, "#DCEBFA", BLUE, 1)
    elif kind == "mla":
        for q in qs:
            line(q, qy + 5, q, ky - 8, PURPLE, 0.9, dash=True)
            line(q, ky - 8, cx, ky + 2, PURPLE, 0.7)
        rect(cx - 14, ky + 2, 28, 11, "#E6DDFA", PURPLE, 1.1)
    else:
        for q in qs:
            line(q, qy + 5, cx, ky, ORANGE)
        if kind == "m4":
            rect(cx - 14, ky, 7, 12, ORANGE, DARK, 0.9)
            rect(cx - 7, ky, 21, 12, "#FDEBD3", DARK, 0.9)
        else:
            rect(cx - 8, ky, 16, 12, "#DCEBFA", BLUE, 1)
    text(cx, ky + 32, how, 11.5, "middle")
    gib = n * 68 / 1024
    cards = gib / CARD_GIB
    gy0 = Y1 + 196
    full, frac = int(cards), cards - int(cards)
    tot = full + (1 if frac > 0.005 else 0)
    for k in range(tot):
        r_, c_ = divmod(k, 6)
        x0, y0 = cx - 78 + c_ * 27, gy0 + r_ * 38
        rect(x0, y0, 22, 32, "#FFFFFF", "#4B5563", 1, 3)
        f = 1 if k < full else frac
        rect(x0 + 2, y0 + 30 - 28 * f, 18, 28 * f, ORANGE if kind == "m4" else "#F4A3A0", "none")
    lab = f"{gib:,.0f} GiB" if gib >= 100 else f"{gib:.1f} GiB"
    text(cx, Y1 + 318, lab, 15, "middle", "bold", color=DARK if kind == "m4" else ("#B42318" if cards > 1 else "#1F2937"))
    text(cx, Y1 + 334, f"≈ {cards:.1f} 张卡" if cards >= 1 else f"占一张卡的 {cards * 100:.0f}%", 11.5, "middle", color=MUTED)
text(W - 140, Y1 + 28, "每个方块 = 一张 GB300 的 288 GB HBM，涂色 = KV 占用", 11, "end", color=MUTED)

# ---------------- ② 搬运 vs 计算 ----------------
Y2 = Y1 + 370
section(Y2, 520, "② decode 一步、一层、读 2,048 个选中 token：时间花在搬运还是计算？", "MSA2-02")
text(48, Y2 + 52, "BF16；按 H100 SXM 估（HBM 3.35 TB/s，989 TFLOPS），只比相对大小。计算量 = 128 头 × 2,048 token × 2(d_{k}+d_{v})。", 11.5, color=MUTED)
rows = [("MHA", 2 * 128 * 256 * 2, 128 * 2048 * 2 * 512, 128, "每个头搬自己的 K、V"),
        ("GQA（8 组）", 2 * 8 * 256 * 2, 128 * 2048 * 2 * 512, 8, "8 份 K、V，各被 16 头复用"),
        ("MSA2（M4）", 256 * 2, 128 * 2048 * 2 * 448, 1, "1 份 c_{j}，被 128 头复用")]
ry = Y2 + 92
for name, per_tok, flops, nkv, how in rows:
    m4 = name.startswith("MSA2")
    if m4:
        rect(40, ry - 14, W - 80, 128, "#FFF7ED", ORANGE, 1.6, 8)
    byts = per_tok * 2048
    t_rd, t_cp = byts / HBM_BW * 1e6, flops / TFLOPS * 1e6
    text(52, ry + 20, name, 14, "start", "bold")
    text(52, ry + 40, how, 11, color=MUTED)
    rect(230, ry + 4, 90, 60, "#F6F7F9", "#8A94A6", 1.2, 6)
    text(275, ry + 24, "HBM", 12, "middle", "bold")
    mib = byts / 2**20
    text(275, ry + 44, f"{mib:,.0f} MiB" if mib >= 1 else f"{byts / 1024:.0f} KiB", 12, "middle", "bold", color=RED if mib > 10 else DARK)
    pw = max(3, 3 * math.log2(byts / 2**19))
    pc = RED if mib > 10 else ORANGE
    rect(322, ry + 34 - pw / 2, 64, pw, pc, "none")
    out.append(f'<polygon points="386,{ry + 34 - pw / 2 - 5} 404,{ry + 34} 386,{ry + 34 + pw / 2 + 5}" fill="{pc}"/>')
    SX0, SW0 = 408, 340
    rect(SX0, ry - 4, SW0, 112, "#DCEBFA", BLUE, 1.2, 6)
    text(SX0 + 8, ry + 9, "SRAM：一个 token 的 KV", 10.5, "start", "bold")
    text(SX0 + SW0 - 8, ry + 9, "128 个 query 头：同色 = 读同一份", 10.5, "end", "bold")
    DX, DY = SX0 + 178, ry + 18
    groups = {128: 128, 8: 8, 1: 1}[nkv]
    col = (lambda k: f"hsl({k * 360 / 128:.0f},70%,55%)") if nkv == 128 else ((lambda k: f"hsl({(k // 16) * 45:.0f},65%,50%)") if nkv == 8 else (lambda k: ORANGE))
    for k in range(128):
        r_, c_ = divmod(k, 16)
        dot(DX + c_ * 9.6, DY + r_ * 7.6, 2.6, col(k), "none")
    KX = SX0 + 10
    if nkv == 128:
        for k in range(128):
            r_, c_ = divmod(k, 16)
            rect(KX + c_ * 8.6, DY - 3 + r_ * 7.6, 3.6, 5.6, col(k))
            rect(KX + c_ * 8.6 + 3.8, DY - 3 + r_ * 7.6, 3.6, 5.6, col(k))
        lab = "128 份（每份左 K 右 V）× 512 × 2 B = 128 KiB"
    elif nkv == 8:
        for g in range(8):
            c = f"hsl({g * 45:.0f},65%,50%)"
            rect(KX + 40, DY - 3 + g * 7.6, 50, 5.6, c)
            rect(KX + 92, DY - 3 + g * 7.6, 50, 5.6, c)
            line(KX + 144, DY + g * 7.6, DX - 5, DY + g * 7.6, c, 1)
        lab = "8 份（左 K 右 V）× 512 × 2 B = 8 KiB"
    else:
        rect(KX + 40, DY - 3, 22, 59, ORANGE, DARK, 0.8)
        rect(KX + 62, DY - 3, 66, 59, "#FDEBD3", DARK, 0.8)
        text(KX + 51, DY + 30, "64", 10, "middle", "bold", rotate=-90)
        text(KX + 95, DY + 30, "c^{N} 192", 10.5, "middle", "bold")
        for g in range(8):
            line(KX + 130, DY + 26, DX - 5, DY + g * 7.6, ORANGE, 0.9)
        lab = "1 份 c_{j}（64 转 + 192 不转）× 2 B = 512 B"
    text(SX0 + 8, ry + 100, lab, 10.5, "start", "bold", color=RED if nkv > 1 else DARK)
    text(SX0 + SW0 - 8, ry + 100, f"每份被 {128 // nkv} 个头复用", 11, "end", "bold", color=DARK if nkv == 1 else "#1F2937")
    BXX, BWW = 775, 250
    tot = t_rd + t_cp
    wr = BWW * t_rd / tot
    rect(BXX, ry + 14, wr, 30, "#F4A3A0", RED, 0.8)
    rect(BXX + wr, ry + 14, BWW - wr, 30, "#9CD3A9", GREEN, 0.8)
    pr, pcp = t_rd / tot * 100, t_cp / tot * 100
    fmt = lambda v_: f"{v_:.1f}%" if v_ < 1 or v_ > 99 else f"{v_:.0f}%"
    text(BXX, ry + 8, f"等搬运 {t_rd:.2f} µs（{fmt(pr)}）", 11.5, "start", "bold", color=RED)
    text(BXX + BWW, ry + 62, f"在计算 {t_cp:.2f} µs（{fmt(pcp)}）", 11.5, "end", "bold", color=GREEN)
    inten = flops / byts
    text(BXX + BWW + 20, ry + 30, f"{inten:,.0f}", 20, "start", "bold", color=DARK if m4 else "#1F2937")
    text(BXX + BWW + 20, ry + 48, "FLOP / 字节", 11, "start", color=MUTED)
    ry += 140
text(BXX + BWW + 20, Y2 + 62, "算术强度", 12, "start", "bold")

# ---------------- ③ RoPE 只转 64 维 ----------------
Y3 = Y2 + 540
section(Y3, 360, "③ c_{j} 一身两用：前 64 维随位置旋转（只管远近），后 192 维不转（只管内容）", "MSA2-03")
U = 1.9
bx0, by0 = 64, Y3 + 64
rect(bx0, by0, 64 * U, 22, ORANGE, DARK, 1)
rect(bx0 + 64 * U, by0, 192 * U, 22, "#FDEBD3", DARK, 1)
text(bx0 + 32 * U, by0 + 16, "c^{R}：64 维", 11.5, "middle", "bold")
text(bx0 + 160 * U, by0 + 16, "c^{N}：192 维", 11.5, "middle", "bold")
text(bx0 + 256 * U + 10, by0 + 16, "缓存的 c_{j}", 12, "start", "bold")
text(bx0, by0 + 48, "当 key：c^{R} 按位置 j 旋转", 12, "start", "bold", color=DARK)
text(bx0 + 64 * U + 140, by0 + 48, "当 value：只取 c^{N}，不旋转", 12, "start", "bold", color=DARK)
TH = 0.3
cases = [(8, 5), (108, 105)]
for n_, (i, j) in enumerate(cases):
    pcx, pcy = 120 + n_ * 220, Y3 + 220
    plane(pcx, pcy, 62)
    ai, aj = (i * TH) % (2 * math.pi), (j * TH) % (2 * math.pi)
    vec(pcx, pcy, aj, 56, BLUE, "k")
    vec(pcx, pcy, ai, 56, ORANGE, "q")
    text(pcx, pcy - 82, f"query 在 {i}，key 在 {j}", 12, "middle", "bold")
    text(pcx, pcy + 84, f"夹角 = ({i}−{j})·θ = 0.9 rad", 11.5, "middle")
    text(pcx, pcy + 102, f"位置项 = cos 0.9 = {math.cos(0.9):.2f}", 12, "middle", "bold", color=GREEN)
text(230, Y3 + 340, "两个位置都转了，但夹角只看距离 3：同样的分数", 12, "middle", "bold", color=GREEN)
vx = 590
text(vx, Y3 + 120, "value 不带位置：", 13, "start", "bold")
for k, (pos_, ycell) in enumerate([(5, Y3 + 140), (105, Y3 + 186)]):
    text(vx, ycell + 16, f"位置 {pos_} 的 v", 11.5, "start")
    rect(vx + 90, ycell, 192 * 1.2, 22, "#FDEBD3", DARK, 1)
    text(vx + 90 + 96 * 1.2, ycell + 16, "c^{N}：同一段内容，同样的数", 11.5, "middle")
CA = 0.64
for k, (lab, angs, col, verdict) in enumerate([("不转", (CA, CA), GREEN, "✓ 同方向"),
                                               ("若转", (CA + 5 * TH, CA + 105 * TH), RED, "✗ 随位置乱转")]):
    bx_ = vx + k * 275
    text(bx_, Y3 + 252, lab, 12, "start", "bold", color=col)
    for m, (pp, ang) in enumerate(zip((5, 105), angs)):
        cx_ = bx_ + 60 + m * 58
        plane(cx_, Y3 + 248, 18)
        line(cx_, Y3 + 248, cx_ + 17 * math.cos(ang), Y3 + 248 - 17 * math.sin(ang), col, 2.2)
        dot(cx_ + 17 * math.cos(ang), Y3 + 248 - 17 * math.sin(ang), 3, col, col)
        text(cx_, Y3 + 280, f"位置 {pp}", 9.5, "middle", color=MUTED)
    text(bx_ + 150, Y3 + 252, verdict, 11.5, "start", "bold", color=col)
text(vx, Y3 + 308, "128 头 × 192 = 24,576 维 → W_{O} → d = 7,168", 12.5, "start", "bold")
text(vx, Y3 + 330, "代价：value 少 64 维；key 仍是完整 256 维，KV 不增加", 11.5, color=MUTED)

# ---------------- ④ VO-RoPE 舍入 ----------------
Y4 = Y3 + 380
section(Y4, 345, "④ 对照 VO-RoPE：value 也旋转，存一次 BF16 再转回来，小通道就坏了", "MSA2-03")
v = torch.tensor([100.0, 0.3])
a = 0.7
R = torch.tensor([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
rot = R @ v
rb = rot.to(torch.bfloat16).float()
back = R.T @ rb
free = v.to(torch.bfloat16).float()
stages = [("v 的一对旋转通道", v, "#FDEBD3"), ("× R(0.7)，旋转", rot, "#FDEBD3"),
          ("存成 BF16（8 位尾数）", rb, "#FCE3C8"), ("× R(−0.7)，转回来", back, "#FCD5D3")]
sx, sy = 64, Y4 + 70
text(sx, sy - 10, "VO-RoPE", 13, "start", "bold", color=RED)
for k, (lab, t, c) in enumerate(stages):
    x = sx + k * 230
    rect(x, sy, 190, 64, c, "#8A94A6", 1, 6)
    text(x + 95, sy + 20, lab, 11.5, "middle", color=MUTED)
    bad = k == 3
    text(x + 95, sy + 48, f"({t[0]:.2f}, {t[1]:.2f})", 17, "middle", "bold", color=RED if bad else "#1F2937")
    if k < 3:
        arrow(x + 192, sy + 32, x + 228, sy + 32)
text(sx + 3 * 230 + 95, sy + 86, f"小通道 0.30 → {back[1]:.2f}（{(back[1] / 0.3 - 1) * 100:.0f}%）", 12.5, "middle", "bold", color=RED)
sy2 = sy + 120
text(sx, sy2 - 10, "M4：value 不旋转", 13, "start", "bold", color=GREEN)
for k, (lab, t, c) in enumerate([("v 的同一对通道", v, "#FDEBD3"), ("存成 BF16", free, "#DFF3E4")]):
    x = sx + k * 230
    rect(x, sy2, 190, 64, c, "#8A94A6", 1, 6)
    text(x + 95, sy2 + 20, lab, 11.5, "middle", color=MUTED)
    text(x + 95, sy2 + 48, f"({t[0]:.2f}, {t[1]:.4f})", 17, "middle", "bold", color=GREEN if k else "#1F2937")
arrow(sx + 192, sy2 + 32, sx + 228, sy2 + 32)
text(sx + 230 + 95, sy2 + 86, f"小通道 0.30 → {free[1]:.4f}（+{(free[1] / 0.3 - 1) * 100:.1f}%）", 12.5, "middle", "bold", color=GREEN)
NX, NW = sx + 480, 560
for k, (lab, lo, hi, step, pt, snap, col) in enumerate([
        ("旋转后 64.65 附近：BF16 刻度 0.5", 63.5, 65.5, 0.5, 64.65, 64.5, RED),
        ("不转，0.3 附近：刻度 0.002", 0.294, 0.306, 0.001953125, 0.3, 0.30078, GREEN)]):
    yy = sy2 + 4 + k * 56
    text(NX, yy + 4, lab, 11.5, "start", "bold", color=col)
    line(NX, yy + 24, NX + NW, yy + 24, "#8A94A6", 1)
    t_ = lo - (lo % step)
    while t_ <= hi + 1e-9:
        if t_ >= lo - 1e-9:
            xt = NX + NW * (t_ - lo) / (hi - lo)
            line(xt, yy + 18, xt, yy + 30, "#8A94A6", 1)
            if k == 0:
                text(xt, yy + 42, f"{t_:g}", 9.5, "middle", color=MUTED)
        t_ += step
    xp, xs = NX + NW * (pt - lo) / (hi - lo), NX + NW * (snap - lo) / (hi - lo)
    dot(xp, yy + 24, 4, "#FFFFFF", col)
    dot(xs, yy + 24, 4, col, col)
    text((xp + xs) / 2, yy + 14, f"{pt:g} → {snap:g}，差 {abs(pt - snap):.3g}", 10.5, "middle", "bold", color=col)
text(NX, sy2 + 116, "空心 = 原值，实心 = 存下的值；差 0.15 转回后落进 0.3 的小通道 → 0.05", 10.5, color=MUTED)
text(NX, sy2 + 134, "第 01 课实测 j = i 处误差：BF16 7.6e-2 vs 1.4e-3；FP8 0.97 vs 2.2e-2", 10.5, "start", "bold")

# ---------------- ⑤ QK-Norm ----------------
Y5 = Y4 + 365
section(Y5, 470, "⑤ query 先 per-head 归一化、再做 partial RoPE：管住 logit，也不破坏相对位置", "MSA2-04")
base = torch.tensor([1.0, 0.82, 0.7, 0.55, 0.4, 0.3, 0.15, 0.0])
qx = 64
text(qx, Y5 + 62, "(a) 不归一化，训练中 |q| 越长越大，softmax 变成独热", 13, "start", "bold")
for k, (scale, lab, col, title) in enumerate([(47.4, "关 norm：max logit 47.4", RED, "第 01 课冒烟，200 步"),
                                              (11.5, "开 norm：max logit 11.5", GREEN, "|q| ≤ √256 = 16（再乘 γ）")]):
    gx0 = qx + k * 300
    p = torch.softmax(base * scale, 0)
    text(gx0, Y5 + 90, lab, 12.5, "start", "bold", color=col)
    text(gx0, Y5 + 108, title, 11, color=MUTED)
    for m in range(8):
        hgt = 110 * p[m].item()
        rect(gx0 + m * 30, Y5 + 240 - hgt, 22, hgt, col if m == 0 else ("#F4A3A0" if col == RED else "#9CD3A9"), "none")
        text(gx0 + m * 30 + 11, Y5 + 256, f"k{m + 1}", 10, "middle", color=MUTED)
    text(gx0 + 116, Y5 + 278, f"最大概率 {p[0].item():.2f}，其余 7 个合计 {1 - p[0].item():.2f}", 11.5, "middle", "bold", color=col)
text(qx, Y5 + 302, "同一组相对分数（示意），只是尺度不同：尺度越大，梯度只流向一个 key，训练易出尖峰。", 11.5, color=MUTED)

ox = 680
g = torch.tensor([2.0, 0.5])


def Rm(p_):
    a_ = p_ * 0.5
    return torch.tensor([[math.cos(a_), -math.sin(a_)], [math.sin(a_), math.cos(a_)]])


e1 = torch.tensor([1.0, 0.0])
pairs = [(1, 0), (3, 2), (6, 5)]
good = [((Rm(i) @ (g * e1)) @ (Rm(j) @ (g * e1))).item() for i, j in pairs]
badv = [((g * (Rm(i) @ e1)) @ (g * (Rm(j) @ e1))).item() for i, j in pairs]
text(ox, Y5 + 62, "(b) 顺序：逐通道 γ =(2, 0.5) 与旋转不交换", 13, "start", "bold")
text(ox, Y5 + 82, "同样相距 1 个位置的三对 (i, j)，分数应该相同", 11.5, color=MUTED)
for k, (vals, lab, col) in enumerate([(good, "先 norm 再 RoPE（M4）", GREEN), (badv, "先 RoPE 再 norm", RED)]):
    gx0 = ox + k * 240
    text(gx0, Y5 + 112, lab, 12.5, "start", "bold", color=col)
    for m, v_ in enumerate(vals):
        hgt = 34 * v_
        rect(gx0 + m * 62, Y5 + 250 - hgt, 40, hgt, col if k == 0 else "#F4A3A0", "#4B5563", 0.6, 3)
        text(gx0 + m * 62 + 20, Y5 + 244 - hgt, f"{v_:.2f}", 12, "middle", "bold")
        text(gx0 + m * 62 + 20, Y5 + 268, f"({pairs[m][0]},{pairs[m][1]})", 10.5, "middle", color=MUTED)
    text(gx0 + 82, Y5 + 290, "只看距离 ✓" if k == 0 else "随绝对位置乱变 ✗", 12.5, "middle", "bold", color=col)
pcx, pcy = 800, Y5 + 392
plane(pcx, pcy, 50)
out.append(f'<ellipse cx="{pcx}" cy="{pcy}" rx="100" ry="25" fill="none" stroke="{RED}" stroke-width="1.4" stroke-dasharray="5 3"/>')
text(pcx + 116, pcy - 30, "先旋转再乘 γ：圆被压扁，", 12, "start", "bold", color=RED)
text(pcx + 116, pcy - 12, "转同样 1 步，量出的长度随角度变", 12, "start")
text(pcx + 116, pcy + 18, "先乘 γ 再旋转：", 12, "start", "bold", color=GREEN)
text(pcx + 116, pcy + 36, "q·k 只看角度差", 12, "start")
text(qx, Y5 + 340, "M4 的顺序", 13, "start", "bold")
for k, (s_, kind) in enumerate([("q_{h,i}", "attn"), ("per-head RMSNorm（γ）", "norm"), ("partial RoPE 前 64 维", "attn"), ("与 k_{j} 打分", "gray")]):
    w = 74 if k == 0 else 160
    xx = qx + [0, 100, 286, 472][k]
    label_box(xx + w / 2, Y5 + 356, w, 30, kind, s_, 12)
    if k < 3:
        arrow(xx + w + 2, Y5 + 371, [100, 286, 472][k] + qx - 2, Y5 + 371)
text(qx, Y5 + 420, "对照：Gemma 2 用 logit soft-capping 截顶；M4 用 per-head QK-Norm，并给 QK-Norm 的 γ 加 weight decay（A7）。", 11.5, color=MUTED)

# ---------------- 账本 ----------------
LY = Y5 + 490
out.append(f'<rect x="30" y="{LY}" width="{W - 60}" height="92" rx="10" fill="#FFFFFF" stroke="#9AA3B2" stroke-width="1.4"/>')
text(48, LY + 26, "账本", 14, "start", "bold")
text(48, LY + 50, "H_{q} = 128 · H_{kv} = 1 · d_{h} = 256 = d_{R} 64 + 192 · W_{KV}：[7,168 × 256] ≈ 1.8M / 层 · 每 token 每层 256 个数（FP8 256 B，BF16 512 B）", 12.5)
text(48, LY + 72, "1M 上下文：MHA 4,352 GiB → MSA 68 GiB → MSA2 17.0 GiB（加索引 19.1 GiB）· 相对 MSA KV 降 4× · 算术强度提升一个数量级以上", 12.5)

save("m4-shared-kv.svg", W, H)

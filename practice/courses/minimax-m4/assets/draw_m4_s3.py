"""S3 · MSA2 kernel 工程（第 04 课）：G=128 打包、Roofline、d=256 与指数瓶颈、反向遍历与原子合并、块 = 页、打包 TopK 与推测 softmax、吞吐结果。
数字来自 spec/points.json（SYS-01..07、INF-01、FV2-12）、论文 §3.1/§3.3.1 与第 04 课课文；估算项在图中标“估算 / 示意”。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

HQ, DK, DV, BK, KSEL = 128, 256, 192, 16, 128
T = KSEL * BK
SQ, SO, SKV = 2 * DK, 2 * DV, 2 * DK


def intensity(G, dk=DK, dv=DV, sq=SQ, so=SO, skv=SKV):
    F = 2 * G * T * (dk + dv)
    IO = G * (sq + so) + T * skv
    return F, IO, F / IO


def enc16(x):
    b = int(np.array(x, dtype=np.float16).view(np.uint16))
    return (b | 0x8000) if not (b & 0x8000) else (~b) & 0xFFFF


W, H = 1200, 3418
f = Fig(W, H, "MSA2 kernel：G=128、d=256、B_k=16 为什么是按 GPU 和 SSD 选的",
        "例子：1M 上下文 decode 一步 · 128 个 query 头共用 1 个 KV 头 · 选 128 块 × 16 = 2,048 token")
dash = ' stroke-dasharray="6 4"/>'


def dashed(color, d, sw=1.5):
    f.path(d, color, sw)
    f.out[-1] = f.out[-1].replace("/>", dash)


# ================= ① 怎么做 =================
Y0 = 96
y = f.section(Y0, 600, "① 怎么做：128 个头沿 score 矩阵的行排成一个 tile，选中的 KV 只搬一次，喂 8 次满行 MMA", "SYS-01")
HX, HY, HWd, HHt = 50, y + 6, 300, 300
f.hw(HX, HY, HWd, HHt, "hbm", "HBM（显存）", "这一层的全部历史")
f.text(HX + 16, HY + 78, "Main KV cache：65,536 块", 12, "start", "bold", DARK)
sel = {3, 9, 10, 17, 26, 31, 38, 44}
for k in range(48):
    r_, c_ = divmod(k, 12)
    f.rect(HX + 16 + c_ * 22, HY + 88 + r_ * 22, 19, 19, "#F59E42" if k in sel else "#FDEBD3", ORANGE, 0.6)
f.text(HX + 16, HY + 196, "深橙 = 选中的 128 块（画 48 个里的 8 个）", 10.5, color=MUTED)
f.text(HX + 16, HY + 232, "Q：128 头 × 256 维", 12, "start", "bold", BLUE)
for k in range(8):
    f.rect(HX + 16 + k * 33, HY + 242, 30, 18, "#DCEBFA", BLUE, 0.8)
    f.text(HX + 31 + k * 33, HY + 255, f"{k * 16}+", 8.5, "middle", color=MUTED)
f.text(HX + 16, HY + 282, "每格 = 16 个头（MMA 一次的行数）", 10.5, color=MUTED)

SX, SY, SWd, SHt = 440, y + 6, 710, 300
f.hw(SX, SY, SWd, SHt, "sram", "SM：片上 SRAM + Tensor Core", "一个 workgroup 处理这个 query 位置的全部 128 个头")
f.curve(HX + HWd, HY + 120, SX + 2, SY + 120, bend=-24, color=ORANGE, sw=2.2)
f.text((HX + HWd + SX) / 2, HY + 84, "gather 1 次", 11, "middle", "bold", DARK)
f.text((HX + HWd + SX) / 2, HY + 100, "2,048 × 512 B = 1 MiB", 10, "middle", "bold", DARK)
f.curve(HX + HWd, HY + 250, SX + 2, SY + 220, bend=18, color=BLUE, sw=1.6)
f.text((HX + HWd + SX) / 2, HY + 262, "Q 128 × 512 B", 10, "middle", "bold", BLUE)
mx, my = SX + 30, SY + 80
f.S = 9
f.grid(mx, my, 40, 128, "attn", 8, 2)
f.text(mx + 20, my - 8, "Q", 13, "middle", "bold")
f.text(mx - 6, my + 64, "128 头", 10, "middle", color=MUTED, rotate=-90)
f.text(mx + 20, my + 142, "256", 10, "middle", color=MUTED)
f.text(mx + 56, my + 70, "·", 18, "middle", "bold")
kx = mx + 72
f.rect(kx, my + 24, 150, 40, "#FDEBD3", ORANGE, 1.4)
for k in range(1, 16):
    f.line(kx + k * 10, my + 24, kx + k * 10, my + 64, ORANGE, 0.5)
f.text(kx + 75, my + 18, "Kᵀ（gather 来的 128 块并排）", 10.5, "middle", "bold", DARK)
f.text(kx - 6, my + 44, "256", 9, "middle", color=MUTED, rotate=-90)
f.text(kx + 75, my + 78, "2,048 token", 9.5, "middle", color=MUTED)
f.text(kx + 166, my + 70, "=", 16, "middle", "bold")
sx_ = kx + 182
f.grid(sx_, my, 150, 128, "attn", 8, 15)
f.text(sx_ + 75, my - 8, "S：128 × 2,048", 11, "middle", "bold")
for r_ in range(8):
    f.line(sx_ - 4, my + r_ * 16, sx_ - 4, my + r_ * 16 + 14, BLUE, 2)
f.text(sx_ + 75, my + 146, "134 MFLOP", 10.5, "middle", "bold", DARK)
f.arrow(sx_ + 154, my + 64, sx_ + 196, my + 64, PURPLE, 1.6)
f.text(sx_ + 175, my + 54, "exp", 10.5, "middle", "bold", PURPLE)
f.text(sx_ + 175, my + 86, "SFU", 9.5, "middle", color=PURPLE)
px_ = sx_ + 200
f.grid(px_, my, 60, 128, "purple", 8, 6)
f.text(px_ + 30, my - 8, "P", 12, "middle", "bold")
f.text(px_ + 30, my + 146, "262,144 次 exp", 10, "middle", "bold", PURPLE)
f.text(px_ + 70, my + 70, "·V =", 13, "start", "bold")
ox_ = px_ + 104
f.grid(ox_, my, 30, 128, "attn", 8, 2)
f.text(ox_ + 15, my - 8, "O", 12, "middle", "bold")
f.text(ox_ + 15, my + 142, "192", 9.5, "middle", color=MUTED)
f.text(SX + 20, SY + 276, "P·V：2 × 128 × 2,048 × 192 = 101 MFLOP · 合计 235 MFLOP，全部在 1 MiB 的 KV 上做完", 11.5, "start", "bold", DARK)

ty = y + 326
f.line(50, ty - 10, 1150, ty - 10, "#D5DAE1", 1, dash=True)
f.text(50, ty + 8, "玩具对照：MMA 一次至少 16 行。一个 KV 头配几个 query 头，就有几行是真数据", 12.5, "start", "bold")
cases = [("G = 1（MHA）", 1, "1 / 16 行有用，补零 15 行", RED, "1.75"),
         ("G = 8", 8, "8 / 16 行有用", ORANGE, "13.9"),
         ("G = 128（M4）", 128, "8 个 tile 全满", GREEN, "202")]
for i, (name, g, note, col, inten) in enumerate(cases):
    cx0 = 60 + i * 370
    cy0 = ty + 34
    f.text(cx0, cy0 + 12, name, 12.5, "start", "bold", col)
    f.rect(cx0, cy0 + 26, 70, 18, "#F59E42", ORANGE, 1)
    f.text(cx0 + 35, cy0 + 39, "1 份 KV", 9.5, "middle", "bold", "#fff", halo=False)
    ntile = max(1, g // 16)
    for t_ in range(min(ntile, 8)):
        gx = cx0 + 110 + t_ * 26
        for r_ in range(16):
            real = (t_ * 16 + r_) < g
            f.rect(gx, cy0 + 4 + r_ * 6.5, 22, 5.5, "#7FB2E5" if real else "#E5E7EB", BLUE if real else "#9CA3AF", 0.5)
            if real and t_ == 0 and r_ < 4:
                f.line(cx0 + 70, cy0 + 35, gx, cy0 + 7 + r_ * 6.5, ORANGE, 0.6)
        if not real and t_ == 0:
            pass
    f.text(cx0 + 110, cy0 + 126, note, 11, "start", "bold", col)
    f.text(cx0 + 110, cy0 + 144, f"每读 1 B 做 {inten} FLOP", 11, "start", color=col)
f.text(1150, ty + 8, "灰 = 补零行（白算）", 10.5, "end", color=MUTED)

# ================= ② Roofline =================
Y0 = 716
y = f.section(Y0, 430, "② Roofline：同样读 1 MiB 的 KV，G 从 1 到 128，FLOPs 涨 128 倍、字节只涨 11%，点从斜坡走到屋顶", "SYS-01 · 对照 FlashMLA")
f.text(48, y + 4, "按 A100 标称 312 TFLOP/s、1,555 GB/s 估，屋脊 ≈ 201；点按式 (11)(12) 代入", 11, color=MUTED)
RX0, RY0, RW, RH = 120, y + 40, 560, 290
lx = lambda v: RX0 + RW * math.log2(v) / 10
ly = lambda v: RY0 + RH - RH * math.log2(v) / 9
f.rect(RX0, RY0, RW, RH, "#FFFFFF", "#C3C9D3", 1)
for e in range(0, 11, 2):
    f.line(lx(2 ** e), RY0, lx(2 ** e), RY0 + RH, "#EEF0F3")
    f.text(lx(2 ** e), RY0 + RH + 15, f"{2 ** e:g}", 9.5, "middle", color=MUTED)
for e in range(0, 10, 2):
    f.line(RX0, ly(2 ** e), RX0 + RW, ly(2 ** e), "#EEF0F3")
    f.text(RX0 - 6, ly(2 ** e) + 3, f"{2 ** e:g}", 9.5, "end", color=MUTED)
f.text(RX0 + RW / 2, RY0 + RH + 32, "算术强度 FLOP / 字节（对数轴）", 11, "middle", color=MUTED)
f.text(RX0 - 34, RY0 + RH / 2, "可达 TFLOP/s（对数轴）", 11, "middle", color=MUTED, rotate=-90)
P, BW = 312, 1.555
ridge = P / BW
f.path(f"M{lx(1)} {ly(BW)} L{lx(ridge)} {ly(P)} L{lx(1024)} {ly(P)}", "#4B5563", 2.2)
f.text(lx(600), ly(P) - 8, "算力顶 312", 10.5, "middle", "bold")
f.text(lx(8), ly(8 * BW) - 14, "带宽斜坡 1.555 TB/s", 10.5, "middle", "bold", color=MUTED, rotate=-33)
pts = [("G=1 MHA", 1, RED, 10, 16, "start"), ("G=8", 8, ORANGE, 10, 16, "start"), ("G=16 GQA", 16, ORANGE, 10, 16, "start"),
       ("G=64", 64, DARK, -10, -4, "end"), ("G=128 M4", 128, GREEN, -6, -14, "end")]
for lab, g, col, dx, dy, anc in pts:
    Fv, IOv, Iv = intensity(g)
    att = min(P, BW * Iv)
    f.dot(lx(Iv), ly(att), 6, col, "#fff", 1.4)
    f.text(lx(Iv) + dx, ly(att) + dy, f"{lab}：{Iv:.3g} → {att:.3g}", 10.5, anc, "bold", col)
_, _, Imla = intensity(128, 576, 512, 1152, 1024, 1152)
f.dot(lx(Imla), ly(P) + 30, 5, "#fff", PURPLE, 1.8)
f.line(lx(Imla), ly(P) + 25, lx(Imla), ly(P) + 3, PURPLE, 0.8, dash=True)
f.line(lx(Imla), ly(P) + 35, lx(Imla), ly(P) + 70, PURPLE, 0.8, dash=True)
f.text(RX0 + RW - 6, ly(P) + 84, f"FlashMLA：128 头共享 576 维潜向量 ≈ {Imla:.0f}（估算）", 10, "end", "bold", PURPLE)
_, _, I8 = intensity(128, skv=256)
f.dot(lx(I8), ly(P), 5, "#fff", GREEN, 1.8)
f.text(lx(I8) + 4, ly(P) + 20, f"FP8 KV：{I8:.0f}", 10, "start", "bold", GREEN)
f.text(RX0 + 14, RY0 + 20, "F_{MMA} = 2H_{q}NkB_{k}(d_{k}+d_{v})", 11, "start", "bold")
f.text(RX0 + 14, RY0 + 38, "IO = H_{q}N(s_{Q}+s_{O}) + H_{kv}NkB_{k}s_{KV}", 11, "start", "bold")

BX = 740
f.text(BX, y + 46, "同一个 query 位置：字节几乎不动，FLOPs 跟着 G 走", 12.5, "start", "bold")
F1, IO1, _ = intensity(1)
F128, IO128, _ = intensity(128)
for k, (lab, Fv, IOv, col) in enumerate([("G = 1", F1, IO1, RED), ("G = 128", F128, IO128, GREEN)]):
    yy = y + 70 + k * 108
    f.text(BX, yy + 12, lab, 12.5, "start", "bold", col)
    qo = IOv - T * SKV
    wb = 260 * IOv / IO128
    f.stacked(BX + 70, yy, wb, 22, [(T * SKV, "#E0893A", "KV"), (max(qo, 1), BLUE, "Q,O")], show_pct=False)
    f.text(BX + 76 + wb, yy + 16, f"读写 {IOv / 2 ** 20:.2f} MiB", 10.5, "start", "bold")
    wf = max(2, 260 * Fv / F128)
    f.rect(BX + 70, yy + 34, wf, 22, "#7CC68F" if k else "#F4A3A0", "none", 0, 3)
    f.text(BX + 76 + wf, yy + 50, f"{Fv / 1e6:.1f} MFLOP", 10.5, "start", "bold", col)
f.text(BX, y + 300, "F / IO ≈ 2G(d_{k}+d_{v}) / s_{KV}", 14, "start", "bold")
f.text(BX, y + 322, "= 2 × 128 × 448 / 512 = 224（KV 读主导时的近似）", 11.5, color=MUTED)
f.text(BX, y + 344, "FlashMLA 同样靠“多头共享一份 KV”抬强度；M4 用在稀疏 gather 上", 11, color=PURPLE)

# ================= ③ d=256 =================
Y0 = 1166
y = f.section(Y0, 400, "③ d=256：指数次数只看 score 个数，矩阵活随 d 涨；d 大到 512 反向的片上 buffer 又装不下", "SYS-02")
f.text(48, y + 4, "(a) 代际：Tensor Core 涨得比 SFU 快（相对 V100）", 12, "start", "bold")
gens = [("V100", 125, 80, 1.53), ("A100", 312, 108, 1.41), ("H100", 989, 132, 1.98)]
e0 = 16 * 80 * 1.53e9
for k, (g, tc, sm, clk) in enumerate(gens):
    ex = 16 * sm * clk * 1e9
    bx = 70 + k * 110
    hT, hE = 150 * (tc / 125) / 8, 150 * (ex / e0) / 8
    base = y + 210
    f.rect(bx, base - hT, 30, hT, BLUE, "none", 0, 2)
    f.rect(bx + 36, base - hE, 30, max(hE, 1), PURPLE, "none", 0, 2)
    f.text(bx + 15, base - hT - 4, f"×{tc / 125:.1f}", 9.5, "middle", "bold", BLUE)
    f.text(bx + 51, base - hE - 4, f"×{ex / e0:.1f}", 9.5, "middle", "bold", PURPLE)
    f.text(bx + 33, base + 14, g, 11, "middle", "bold")
    f.text(bx + 33, base + 30, f"{tc / (ex / 1e12):.0f} FLOP/exp", 9.5, "middle", color=MUTED)
f.rect(70, y + 262, 12, 10, BLUE)
f.text(86, y + 271, "Tensor Core BF16", 10, color=MUTED)
f.rect(200, y + 262, 12, 10, PURPLE)
f.text(216, y + 271, "SFU exp2", 10, color=MUTED)
f.text(48, y + 296, "估算：exp 吞吐 = 每 SM 每时钟 16 次 × SM 数 × 频率", 10, color=MUTED)
f.text(48, y + 312, "（CUDA 编程指南吞吐表）；TC 为标称稠密峰值", 10, color=MUTED)

AX = 430
f.text(AX, y + 4, "(b) 每次 exp 配多少矩阵 FLOP：2(d_{k}+d_{v})，d_{v} = 3d/4", 12, "start", "bold")
lines = [(128, "A100 BF16 128", MUTED), (237, "H100 BF16 237", BLUE), (473, "H100 FP8 473", RED)]
base, hs = y + 250, 200 / 1800
for k, d in enumerate([64, 128, 256, 512]):
    v = 2 * (d + 3 * d // 4)
    bx = AX + 30 + k * 80
    col = GREEN if v > 473 else (ORANGE if v > 237 else RED)
    f.rect(bx, base - v * hs, 44, v * hs, col, "none", 0, 3, op=0.85)
    f.text(bx + 22, base - v * hs - 5, f"{v:,}", 10.5, "middle", "bold", col)
    f.text(bx + 22, base + 15, f"d={d}" + ("（M4）" if d == 256 else ""), 10.5, "middle", "bold" if d == 256 else "normal")
for v, lab, col in lines:
    f.line(AX + 20, base - v * hs, AX + 350, base - v * hs, col, 1.2, dash=True)
    f.text(AX + 354, base - v * hs + 4, lab, 9.5, "start", "bold", col)
f.text(AX, y + 290, "柱低于虚线 = 那张卡上指数比矩阵慢", 11, "start", "bold", RED)
f.text(AX, y + 308, "H100 FP8：d=128 的 448 < 473 被指数卡住；d=256 的 896 还有富余", 10.5, color=MUTED)
f.text(AX, y + 326, "N_{exp} = H_{q}·N·k·B_{k}，与 d 无关", 10.5, color=MUTED)

CX = 880
f.text(CX, y + 4, "(c) 反向片上字节（示意）", 12, "start", "bold")
f.text(CX, y + 22, "按 64 头 × 64 token 的 tile 估", 10, color=MUTED)
cap = 228
for k, d in enumerate([128, 256, 512]):
    parts = [(64 * d * 2 / 1024, BLUE, "Q"), (64 * 3 * d // 4 * 2 / 1024, "#7FB2E5", "dO"),
             (64 * d * 4 / 1024, GREEN, "dQ"), (64 * d * 2 / 1024, ORANGE, "KV"), (16, PURPLE, "S")]
    tot = sum(p[0] for p in parts)
    yy = y + 50 + k * 64
    f.text(CX, yy + 14, f"d={d}", 11, "start", "bold")
    f.stacked(CX + 48, yy, 200 * tot / 330, 20, parts, show_pct=False)
    f.text(CX + 48 + 200 * tot / 330 + 4, yy + 15, f"{tot:.0f} KB", 10, "start", "bold", RED if tot > cap else GREEN)
xc = CX + 48 + 200 * cap / 330
f.line(xc, y + 40, xc, y + 234, RED, 1.3, dash=True)
f.text(xc, y + 250, "H100 每 SM 228 KB", 10, "middle", "bold", RED)
f.text(CX, y + 290, "d=512 装不下 → tile 减半", 11, "start", "bold", RED)
f.text(CX, y + 308, "→ 复用变少、MMA 变小", 10.5, color=MUTED)
f.text(CX, y + 326, "Q / dO / dQ 累加 / KV / S", 10, color=MUTED)

# ================= ④ 反向遍历 =================
Y0 = 1586
y = f.section(Y0, 560, "④ 反向：按 query 走少读 G/B_{k} = 8 倍；共享 KV 片上合并 dK、dV 后原子，流量 ×0.571", "SYS-03 · SYS-04")
NQ, NB, CS = 8, 16, 18
rng = np.random.default_rng(5)
picks = [sorted(rng.choice(NB, 4, replace=False)) for _ in range(NQ)]
for side, (gx, title, col) in enumerate([(70, "Q-outer / KV-inner（M4）", GREEN), (640, "KV-outer / Q-inner（FlashAttention-2 反向）", RED)]):
    f.text(gx, y + 8, title, 13, "start", "bold", col)
    gy = y + 46
    for q in range(NQ):
        for b in range(NB):
            on = b in picks[q]
            hl = (side == 0 and q == 2) or (side == 1 and b == 6)
            fill = "#F59E42" if on else "#FFFFFF"
            f.rect(gx + 40 + b * CS, gy + q * CS, CS - 2, CS - 2, fill, "#C3C9D3" if not hl else (GREEN if side == 0 else RED), 1.6 if hl else 0.5)
    f.text(gx + 30, gy + NQ * CS / 2, "query 位置", 10, "middle", color=MUTED, rotate=-90)
    f.text(gx + 40 + NB * CS / 2, gy - 8, "KV 块（16 token 一块）", 10, "middle", color=MUTED)
    if side == 0:
        f.arrow(gx + 40, gy + 2 * CS + 8, gx + 40 + NB * CS, gy + 2 * CS + 8, GREEN, 1.6)
        f.text(gx + 40 + NB * CS + 8, gy + 2 * CS + 12, "一个 workgroup 沿行走", 10.5, "start", "bold", GREEN)
        f.text(gx + 40 + NB * CS + 8, gy + 2 * CS + 28, "Q、dO 留在片上，dQ 片上累加", 10, "start", color=GREEN)
        for b in picks[2]:
            f.arrow(gx + 49 + b * CS, gy + 3 * CS, gx + 49 + b * CS, gy + NQ * CS + 28, RED, 1.1)
        f.rect(gx + 40, gy + NQ * CS + 30, NB * CS, 14, "#FDE2E1", RED, 1)
        f.text(gx + 40 + NB * CS + 8, gy + NQ * CS + 42, "dK、dV：全局原子累加", 10.5, "start", "bold", RED)
    else:
        f.arrow(gx + 49 + 6 * CS, gy - 2, gx + 49 + 6 * CS, gy + NQ * CS + 4, RED, 1.6)
        f.text(gx + 40 + NB * CS + 8, gy + 20, "一个 workgroup 守一列", 10.5, "start", "bold", RED)
        f.text(gx + 40 + NB * CS + 8, gy + 36, "每遇到一个 query 都重读 Q、dO", 10, "start", color=RED)
        f.text(gx + 40 + NB * CS + 8, gy + 52, "dK、dV 片上归约", 10, "start", color=GREEN)
        f.rect(gx + 40 + NB * CS + 4, gy, 10, NQ * CS, "#FDE2E1", RED, 1)
        for q in range(NQ):
            if 6 in picks[q]:
                f.arrow(gx + 40 + 7 * CS, gy + q * CS + 8, gx + 40 + NB * CS + 3, gy + q * CS + 8, RED, 0.9)
        f.text(gx + 40 + NB * CS + 8, gy + NQ * CS + 42, "dQ：跨块全局原子累加", 10.5, "start", "bold", RED)

by = y + 250
f.line(50, by - 14, 1150, by - 14, "#D5DAE1", 1, dash=True)
f.text(50, by + 4, "一个 query 位置的字节（H_{kv}=1、T = 2,048、式 14/15）", 12.5, "start", "bold")
rows = [("内循环读", 2 * 2048 * 448, "读 K,V", 2 * 128 * 448 * 128, "读 Q,dO × T/B_{k}"),
        ("全局原子", 8 * 2048 * 448, "dK,dV", 8 * 128 * 256 * 128, "dQ")]
sc = 520 / (2 * 128 * 448 * 128 + 8 * 128 * 256 * 128) * 1.6
for k, (lab, a, an, b, bn) in enumerate(rows):
    yy = by + 22 + k * 62
    f.text(60, yy + 14, lab, 12, "start", "bold")
    f.rect(150, yy, a * sc, 18, GREEN, "none", 0, 3, op=0.8)
    f.text(156 + a * sc, yy + 14, f"Q-outer {an} {a / 1e6:.2f} MB", 10.5, "start", "bold", GREEN)
    f.rect(150, yy + 22, min(b * sc, 440), 18, RED, "none", 0, 3, op=0.7)
    f.text(156 + min(b * sc, 440), yy + 36, f"KV-outer {bn} {b / 1e6:.2f} MB" + ("（截断）" if b * sc > 440 else ""), 10.5, "start", "bold", RED)
f.text(60, by + 150, "读：14.68 / 1.84 = 8 = G / B_{k} = 128 / 16 → 块越小、G 越大，Q-outer 越划算", 11.5, "start", "bold", DARK)

MX = 760
f.text(MX, by + 4, "共享 KV：片上合并 → 1 次原子（玩具 d=4、d_{v}=2）", 12.5, "start", "bold")
f.vec(MX + 60, by + 26, [0.2, -0.1, 0.3, 0.5], kind="attn", cell=26, name="dK")
f.vec(MX + 60 + 52, by + 62, [0.4, -0.2], kind="ffn", cell=26, name="dV")
f.text(MX + 60 + 52, by + 104, "V = c 的后 2 维", 9.5, "start", color=MUTED)
f.text(MX + 196, by + 66, "⊕ 片上", 11, "start", "bold", GREEN)
f.arrow(MX + 196, by + 74, MX + 244, by + 74, GREEN, 1.4)
f.vec(MX + 250, by + 61, [0.2, -0.1, 0.7, 0.3], kind="idx", cell=26, hot={2, 3})
f.text(MX + 302, by + 52, "dc：1 次原子", 11, "middle", "bold", GREEN)
f.text(MX, by + 132, "分开：6 个 FP32 原子；共享：4 个（真实 256 / 448）", 10.5, "start", "bold")
f.stacked(MX, by + 146, 300, 18, [(256, "#8FBF9F", "dK 256"), (192, "#F4A3A0", "dV 192")], show_pct=False)
f.text(MX + 306, by + 160, "7.34 MB", 10.5, "start", "bold", RED)
f.stacked(MX, by + 172, 300 * 256 / 448, 18, [(256, GREEN, "dc 256")], show_pct=False)
f.text(MX + 300 * 256 / 448 + 6, by + 186, "4.19 MB（×0.571）", 10.5, "start", "bold", GREEN)
f.text(MX, by + 214, "8H_{kv}NT(d_{k}+d_{v}) → 8H_{kv}NTd_{k}（式 17）", 11, "start", "bold", GREEN)
f.text(MX, by + 234, "示意：旋转的前 64 维先乘 Rᵀ 转回 c 的坐标", 10, color=MUTED)
f.text(60, by + 176, "原子 = FP32 读改写 8 B / 元素，是内循环 K,V 读量的 4 倍", 10.5, color=MUTED)
f.text(60, by + 196, "Q-outer 还能把多个 16-token 块 gather 成一个大 tile（见 ⑤）", 10.5, color=MUTED)

# ================= ⑤ 块 = 页 =================
Y0 = 2166
y = f.section(Y0, 330, "⑤ 块 = 页：16 token × 256 维 × 1 B = 4 KiB，正好一个 SSD 页；选块用 16，计算 tile 照样大", "SYS-05 · 对照 FlashAttention")
f.text(60, y + 6, "一次 SSD 读 = 4 KiB 页（16 格，每格 = 1 个 token 的 256 B FP8 KV）", 12, "start", "bold")
cases = [("B_{k}=1（DSA 式）", 1, 1, "读 4 KiB 只用 256 B → 读放大 16×", RED, "1,048,576 候选 · 20 bit ID"),
         ("B_{k}=16（M4）", 16, 1, "整页都是要的 → 读放大 1×", GREEN, "65,536 候选 · 16 bit ID"),
         ("B_{k}=128（MSA v1）", 128, 8, "8 页都有用，但选块粒度粗 8 倍", ORANGE, "8,192 候选 · 13 bit ID")]
for k, (lab, bk, npg, note, col, cand) in enumerate(cases):
    yy = y + 26 + k * 56
    f.text(60, yy + 18, lab, 12, "start", "bold", col)
    for p_ in range(npg):
        for c_ in range(16):
            used = (p_ * 16 + c_) < bk
            f.rect(200 + p_ * 62 + c_ * 3.6, yy + 4, 3.2, 22, "#F59E42" if used else "#F3EEE7", "#8B6F47", 0.3)
        f.rect(200 + p_ * 62, yy + 4, 57.6, 22, "none", "#8B6F47", 1.2)
    f.text(200, yy + 44, note, 10.5, "start", "bold", col)
    f.text(460, yy + 44, cand, 10.5, "start", color=MUTED)
f.text(60, y + 200, "TopK 仍在原序列的块上选：index key 压缩 4× 只省索引缓存和打分，候选数不变", 11, color=MUTED)

TX = 760
f.text(TX, y + 6, "逻辑块 vs 计算 tile（同一个 query 选中的 4 块）", 12, "start", "bold")
f.text(TX, y + 30, "FlashAttention：tile = 连续 64 token", 11, "start", "bold", MUTED)
f.rect(TX, y + 40, 380, 16, "#F6F7F9", "#C3C9D3", 0.8)
f.rect(TX + 300, y + 40, 64, 16, "#DCEBFA", BLUE, 1.2)
f.text(TX, y + 82, "MSA2：4 个散开的 16-token 块 → gather 成 1 个 64 列的 tile", 11, "start", "bold", GREEN)
f.rect(TX, y + 92, 380, 16, "#F6F7F9", "#C3C9D3", 0.8)
blk = [24, 120, 210, 330]
for i, bx_ in enumerate(blk):
    f.rect(TX + bx_, y + 92, 16, 16, "#F59E42", "#C2410C", 1)
    f.arrow(TX + bx_ + 8, y + 110, TX + 130 + i * 30, y + 150, ORANGE, 1)
for i in range(4):
    f.rect(TX + 115 + i * 30, y + 152, 30, 40, "#F59E42", "#C2410C", 1)
f.text(TX + 175, y + 210, "一个 128 头 × 64 token 的 MMA tile", 10.5, "middle", "bold", DARK)
f.text(TX, y + 236, "选块细（16）、tile 大（64+），两者解耦", 11, "start", "bold", GREEN)
f.text(TX, y + 256, "MSA v1 把 tile 绑在 128 token 的块上，块小了 MMA 就填不满", 10.5, color=MUTED)

# ================= ⑥ TopK + 推测 softmax =================
Y0 = 2516
y = f.section(Y0, 460, "⑥ TopK 把分数和块 ID 拼成一个 32 位整数；按分数降序访问块，最大值先到，online softmax 几乎不用重缩放", "SYS-06 · INF-01 · 对照 radix select")
f.text(60, y + 6, "32 位 key = 高 16 位（FP16 分数的保序编码）+ 低 16 位（块 ID）", 12, "start", "bold")
for row, (score, bid) in enumerate([(1.375, 4242), (-0.25, 7)]):
    yy = y + 26 + row * 60
    e = enc16(score)
    key = (e << 16) | bid
    f.text(60, yy + 16, f"{score:g}, 块 {bid}", 11.5, "start", "bold")
    bits = f"{key:032b}"
    for i, b in enumerate(bits):
        hi = i < 16
        f.rect(170 + i * 11, yy + 4, 10, 18, ("#E0893A" if hi else GREEN) if b == "1" else ("#FDEBD3" if hi else "#DFF3E4"), "#9AA3B2", 0.3)
    f.text(170 + 88, yy + 38, f"enc = 0x{e:04X}", 10, "middle", "bold", DARK)
    f.text(170 + 264, yy + 38, f"ID = 0x{bid:04X}", 10, "middle", "bold", GREEN)
    f.text(530, yy + 18, f"0x{key:08X}", 11.5, "start", "bold")
f.text(60, y + 156, "保序：正数 OR 0x8000，负数按位取反 → 当无符号整数比大小 = 按分数比", 10.5, color=MUTED)
nl_y = y + 196
f.line(80, nl_y, 600, nl_y, "#8A94A6")
for v, lab, col in [(0x4BFF, "−0.25", RED), (0x8000, "0", MUTED), (0xBD80, "1.375", DARK)]:
    xx = 80 + 520 * v / 0xFFFF
    f.dot(xx, nl_y, 5, col, col)
    f.text(xx, nl_y - 10, lab, 10.5, "middle", "bold", col)
    f.text(xx, nl_y + 18, f"0x{v:04X}", 9.5, "middle", color=MUTED)
f.text(80, nl_y + 46, "常规 torch.topk：FP32 值 4 B + int64 下标 8 B = 12 B / 结果，两套数组", 11, "start", "bold", RED)
f.text(80, nl_y + 66, "M4：1 个 4 B 整数，一次 32 位比较 + subgroup 归约同时拿到分数和 ID", 11, "start", "bold", GREEN)
f.chain(80, nl_y + 84, ["radix 第 1 趟 bit31–24", "第 2 趟", "第 3 趟", "第 4 趟 → 第 k 名"], BLUE, gap=20, size=10.5)
f.text(80, nl_y + 134, "ID 唯一 → key 不会并列，radix select 的并列问题自动消失", 10.5, color=MUTED)

SPX = 680
f.text(SPX, y + 6, "推测式 online softmax：8 个块各自的最大 logit", 12, "start", "bold")
orders = [("按 indexer 降序（M4）", [9.1, 8.7, 8.2, 7.9, 7.5, 7.0, 6.8, 6.1], GREEN),
          ("随机顺序", [6.8, 7.9, 6.1, 9.1, 7.0, 8.2, 7.5, 8.7], RED)]
for r_, (lab, vals, col) in enumerate(orders):
    yy = y + 40 + r_ * 150
    f.text(SPX, yy, lab, 12, "start", "bold", col)
    m, viol = vals[0], 0
    for i, v in enumerate(vals):
        bx = SPX + 10 + i * 52
        h_ = (v - 5) * 18
        bad = v > m
        f.rect(bx, yy + 100 - h_, 34, h_, "#F59E42" if not bad else RED, "none", 0, 2, op=0.85)
        f.text(bx + 17, yy + 100 - h_ - 4, f"{v:g}", 9.5, "middle", "bold")
        f.text(bx + 17, yy + 116, "✓" if not bad or i == 0 else "↻", 12, "middle", "bold", GREEN if not bad or i == 0 else RED)
        if bad and i > 0:
            viol += 1
            m = v
    mline = yy + 100 - (vals[0] - 5) * 18
    f.line(SPX + 4, mline, SPX + 424, mline, DARK, 1.2, dash=True)
    f.text(SPX + 428, mline + 4, f"m={vals[0]:g}", 10, "start", "bold", DARK)
    f.text(SPX + 200, yy, f"→ 回退 {viol} 次", 12, "start", "bold", col)
f.text(SPX, y + 336, "↻ = 块里出现比 m 大的分 → 回退完整 online softmax：重算 max、α 重缩放 acc", 10.5, color=MUTED)
f.text(SPX, y + 356, "每次重缩放 64 × 256 = 16,384 次 FP32 乘（第 04 课 tile），走 CUDA core", 10.5, color=MUTED)
f.text(SPX, y + 380, "m 取谁结果都一样（分子分母同一个 m）→ 推测错只慢、不错；论文：kernel 快约 10%", 11.5, "start", "bold", GREEN)

# ================= ⑦ 吞吐 =================
Y0 = 2996
y = f.section(Y0, 320, "⑦ 结果：只计 attention kernel，相对 MSA，MSA2 四种负载都最高；FP8 decode 8.00×", "SYS-07 · FV2-12")
fig6 = {"BF16 前向": [0.23, 2.32, 3.57, 1, 3.98], "BF16 反向": [0.09, 0.83, 0.96, 1, 1.54],
        "FP8 prefill": [0.96, 2.41, 3.26, 1, 4.48], "FP8 decode": [0.70, 3.88, 6.30, 1, 8.00]}
meths = [("QSA", "#C3C9D3"), ("GLM DSA", "#9AA3B2"), ("V4-Pro CSA", "#7FB2E5"), ("MSA", "#5B6474"), ("MSA2", ORANGE)]
base, hs = y + 180, 160 / 8
for g, (name, vals) in enumerate(fig6.items()):
    gx = 70 + g * 170
    for k, v in enumerate(vals):
        bx = gx + k * 26
        f.rect(bx, base - v * hs, 22, max(v * hs, 1), meths[k][1], "none", 0, 2)
        if k == 4 or k == 3:
            f.text(bx + 11, base - v * hs - 4, f"{v:.2f}×" if k == 4 else "1×", 9.5, "middle", "bold", DARK if k == 4 else MUTED)
    f.text(gx + 62, base + 16, name, 11, "middle", "bold")
f.line(66, base - hs, 740, base - hs, MUTED, 0.8, dash=True)
for k, (n_, c_) in enumerate(meths):
    f.rect(70 + k * 120, base + 34, 12, 10, c_)
    f.text(86 + k * 120, base + 43, n_, 10, color=MUTED)
f.text(70, base + 66, "柱高读自论文图 6；只计注意力 kernel（不含 indexer、TopK），反向含概率重算", 10, color=MUTED)
OX = 790
f.text(OX, y + 6, "开源：github.com/MiniMax-AI/MSA（MIT）", 12.5, "start", "bold", BLUE)
f.text(OX, y + 26, "fmha_sm100 · 需 NVIDIA SM100、CUDA ≥ 12", 10.5, color=MUTED)
for i, (s_, c_) in enumerate([("proxy Q 稠密 pass → 每块最大分", GREEN), ("sparse_topk_select 选块", BLUE), ("只在选中块上稀疏注意力", ORANGE)]):
    yy = y + 46 + i * 50
    f.pill(OX, yy, s_, c_, 11)
    if i < 2:
        f.arrow(OX + 20, yy + 24, OX + 20, yy + 48, c_, 1.2)
f.text(OX, y + 200, "示例 page_size=128、topk=16；BF16 / FP8 / NVFP4 / FP4", 10.5, color=MUTED)
f.text(OX, y + 218, "csrc JIT 栈 + CuTe-DSL 栈；HF：get_kernel(\"MiniMaxAI/msa\")", 10.5, color=MUTED)
f.text(OX, y + 242, "前向 3.98× ≈ 强度 + 满 tile；反向 1.54× 仍被原子拖住", 10.5, "start", "bold", DARK)

# ================= 账本 =================
y = 3336
f.box(30, y, 1140, 62, "gray", 10)
f.text(48, y + 24, "账本", 13, "start", "bold")
f.text(110, y + 24, "G = 128 · d_{k}/d_{v} = 256/192 · B_{k} = 16 · k = 128 · 235 MFLOP / 1 MiB KV → 强度 202", 11.5)
f.text(760, y + 24, "F/N_{exp} = 896 · 反向读 8× = G/B_{k}", 11.5)
f.text(110, y + 46, "原子 ×0.571 · 4 KiB = 1 页 · 65,536 候选 = 16 bit · 推测 softmax ≈10%", 11.5)
f.text(760, y + 46, "相对 MSA：3.98 / 1.54 / 4.48 / 8.00×", 11.5)

f.save(Path(__file__).with_name("m4-s3.svg"))

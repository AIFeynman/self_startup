"""I1 · 推理部署：Attention–FFN 分离（第 15 课）：AFD 拓扑与微批流水、饱和不对称、共享专家融合 / INT8 combine / 两级均衡 / EP16、indexer 独立放置与 TP 融合。
数字来自 spec/points.json（INF-02/03/07..13）、论文 §3.3.1/§3.3.3（式 19/20、图 12）与第 15 课课文；β4、s、链路带宽、算力等取第 15 课的假设值，图中标“假设 / 估算 / 示意”。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

h, F_, E, K, S = 7168, 5120, 384, 4, 8
B4 = 4.25 / 8
C = B4 * h + 2 * B4 * F_ + 2 * h
WB = 3 * B4 * h * F_
N12, IMAX = WB / C, 6 * h * F_ / C
BW, LINK, PEAK = 1555e9, 25e9, 4 * 312e12
T_W, T_ACT, T_CMB, T_CMP = WB / BW, C / BW, (h + 4) / LINK, 6 * h * F_ / PEAK
NSTAR = T_W / (T_CMB - T_ACT)
NROOF = T_W / (T_CMP - T_ACT)


def n_co(D, B):
    return S * K * D * B / E


def n_afd(b, ra_per_g):
    return S * K * b * ra_per_g / E


def t_ffn(x, D):
    return max((E / D) * T_W + T_ACT * x, T_CMP * x)


W, H = 1200, 3200
f = Fig(W, H, "AFD：为什么把注意力和 MoE 拆到两组卡上，FFN 组为什么是 EP16",
        "例子：M4 解码 · 专家 h=7168、f=5120 · 384 选 4 · 每请求每步 s=8 个 token（推测解码）· 专家权重 FP4")


def gantt_box(x, y, w, hh, col, lab=""):
    f.rect(x, y, w, hh, col, "#FFFFFF", 0.8, 2)
    if lab and w > 16:
        f.text(x + w / 2, y + hh / 2 + 4, lab, 9.5, "middle", "bold", "#fff", halo=False)


# ================= ① 怎么做 =================
Y0 = 96
y = f.section(Y0, 905, "① 怎么做：attention 池攒小批 → 固定 16 卡的 FFN 组 → INT8 combine 送回；稳态看最慢一段", "INF-09 · INF-11 · 对照 DP+EP 共置")
f.text(60, y + 6, "DP-attention + EP-MoE 共置（DeepSeek-V3 推理）：每卡既跑注意力又放 24 个专家", 12.5, "start", "bold", RED)
for i in range(16):
    gx = 60 + i * 68
    f.rect(gx, y + 20, 60, 56, "#FFFFFF", "#8A94A6", 1, 6)
    f.rect(gx + 4, y + 24, 52, 20, *KIND["attn"], 1)
    f.text(gx + 30, y + 38, "B=32", 9.5, "middle", "bold")
    f.rect(gx + 4, y + 50, 52, 20, *KIND["ffn"], 1)
    f.text(gx + 30, y + 64, "24 专家", 9.5, "middle", "bold")
f.text(60, y + 96, f"每专家 n_{{e}}^{{co}} = sKDB_{{co}}/E = 8×4×16×32/384 = {n_co(16, 32):.1f} 个 token：权重读一遍只喂 43 个 token", 11.5, "start", "bold", RED)

ay = y + 132
f.line(50, ay - 12, 1150, ay - 12, "#D5DAE1", 1, dash=True)
f.text(60, ay + 6, "AFD（M4）：192 个 attention rank → 1 个 EP16 FFN 组（R_{A}/g = 192，第 15 课取值）", 12.5, "start", "bold", GREEN)
f.hw(60, ay + 20, 330, 250, "hbm", "attention 池", "小 batch 调优的 MSA2 kernel + 本地共享专家")
for i in range(24):
    r_, c_ = divmod(i, 6)
    f.rect(80 + c_ * 50, ay + 80 + r_ * 40, 42, 30, *KIND["attn"], 1, 4)
    f.text(101 + c_ * 50, ay + 100 + r_ * 40, "b=16", 9.5, "middle", "bold")
f.text(225, ay + 252, "画 24 个代表 192 个 rank · 每 rank 16 请求 × s=8", 10, "middle", color=MUTED)
f.hw(800, ay + 20, 350, 250, "net", "FFN 组：EP16", "16 卡 × 24 个路由专家 = 384")
for i in range(16):
    r_, c_ = divmod(i, 4)
    f.rect(820 + c_ * 80, ay + 80 + r_ * 42, 70, 32, *KIND["ffn"], 1, 4)
    f.text(855 + c_ * 80, ay + 101 + r_ * 42, f"卡{i}", 9.5, "middle", "bold")
f.text(975, ay + 262, f"每专家 n_{{e}}^{{AFD}} = bR_{{A}}/(12g) = 16×192/12 = {n_afd(16, 192):.0f}", 10.5, "middle", "bold", GREEN)
f.pipe(400, ay + 110, 390, 18, ORANGE, "dispatch：每 token 发给 4 个专家（BF16）")
f.rect(430, ay + 185, 360, 10, PURPLE, op=0.85)
f.out.append(f'<polygon points="400,{ay + 190} 430,{ay + 178} 430,{ay + 202}" fill="{PURPLE}" fill-opacity="0.85"/>')
f.text(595, ay + 174, "combine：4 个专家输出加权求和送回（INT8）", 11, "middle", "bold", PURPLE)
f.text(595, ay + 228, "GPU-direct：通信 kernel 与本地 kernel 抢 SM 和 HBM 带宽", 10.5, "middle", color=MUTED)

ty = ay + 290
f.line(50, ty - 8, 1150, ty - 8, "#D5DAE1", 1, dash=True)
f.text(60, ty + 10, "一个 token 走一遍（玩具）：路由 → 4 个专家 → INT8 combine", 12.5, "start", "bold")
f.vec(60, ty + 30, n=6, kind="emb", cell=16)
f.text(60, ty + 64, "token（h=7168）", 10, color=MUTED)
f.arrow(160, ty + 38, 196, ty + 38)
f.text(178, ty + 30, "top-4", 9.5, "middle", color=MUTED)
for k, (e_, g_) in enumerate([(17, 0.4), (95, 0.3), (203, 0.2), (350, 0.1)]):
    yy = ty + 22 + k * 22
    f.rect(200, yy, 120, 18, *KIND["ffn"], 1, 3)
    f.text(260, yy + 13, f"专家 {e_} → 卡 {e_ // 24}", 9.5, "middle", "bold")
    f.text(328, yy + 13, f"g={g_}", 9.5, "start", "bold", BLUE)
f.arrow(370, ty + 60, 408, ty + 60, PURPLE, 1.3)
yv = [0.813, -1.27, 0.047, 0.402]
sc = max(abs(v) for v in yv) / 127
q = [round(v / sc) for v in yv]
dq = [round(v * sc, 2) for v in q]
f.vec(470, ty + 30, yv, kind="purple", cell=40, fmt="{:.3f}", name="Σg·o")
f.text(552, ty + 86, "BF16：2 B × 7,168", 10, "middle", color=MUTED)
f.arrow(640, ty + 50, 680, ty + 50, PURPLE, 1.3)
f.text(660, ty + 42, "÷0.01", 9.5, "middle", color=MUTED)
f.vec(684, ty + 30, q, kind="purple", cell=40, fmt="{:d}")
f.text(764, ty + 86, "INT8 码 + 1 个 FP32 缩放", 10, "middle", color=MUTED)
f.arrow(852, ty + 50, 892, ty + 50, PURPLE, 1.3)
f.vec(896, ty + 30, dq, kind="purple", cell=40, fmt="{:g}", hot={0})
f.text(976, ty + 86, "反量化，误差 ≤ 0.005", 10, "middle", color=MUTED)
f.text(470, ty + 112, f"字节 (h+4)/(2h) = 7,172 / 14,336 = {(h + 4) / (2 * h):.4f} → combine 流量减半", 11.5, "start", "bold", GREEN)

gy = ty + 140
f.line(50, gy - 8, 1150, gy - 8, "#D5DAE1", 1, dash=True)
f.text(60, gy + 10, "微批流水（示意：T_{A}=1、T_{D}=T_{C}=0.5、T_{F}=3 ms）", 12.5, "start", "bold")
TA, TD, TF, TC = 1.0, 0.5, 3.0, 0.5
cols = {"A": ORANGE, "D": "#A08ADB", "F": BLUE, "C": PURPLE}


def sim(m, layers=3):
    free = {"A": 0.0, "D": 0.0, "F": 0.0, "C": 0.0}
    done = [0.0] * m
    ev = []
    for l in range(layers):
        for i in range(m):
            for st, res, dur in (("A", "A", TA), ("D", "D", TD), ("F", "F", TF), ("C", "C", TC)):
                t0 = max(done[i], free[res])
                ev.append((st, res, i, t0, dur))
                free[res] = done[i] = t0 + dur
    return ev, max(done)


lanes = {"A": 0, "N": 1, "F": 2}
GX0 = 250
PXMS = 880 / max(sim(m)[1] for m in (1, 3))
for r_, m in enumerate([1, 3]):
    ev, tot = sim(m)
    by = gy + 30 + r_ * 110
    f.text(60, by + 14, f"{m} 个微批在飞", 12, "start", "bold", RED if m == 1 else GREEN)
    f.text(60, by + 32, f"3 层用时 {tot:g} ms", 10.5, color=MUTED)
    f.text(60, by + 50, f"每层每微批 {tot / 3 / m:.2f} ms", 10.5, "start", "bold", RED if m == 1 else GREEN)
    for nm, ln in lanes.items():
        f.text(GX0 - 6, by + ln * 26 + 14, {"A": "attention", "N": "网络", "F": "FFN"}[nm], 10, "end", color=MUTED)
        f.rect(GX0, by + ln * 26, 880, 20, "#F6F7F9", "#E3E6EB", 0.6)
    for st, res, i, t0, dur in ev:
        gantt_box(GX0 + t0 * PXMS, by + lanes["N" if res in "DC" else res] * 26, dur * PXMS, 20, cols[st], f"{st}{i + 1}" if m > 1 else st)
f.text(GX0 + 880, gy + 254, "3 个微批时 FFN 一直忙：间隔 = max(T_{A}, T_{F}, T_{C}) = T_{F}", 11.5, "end", "bold", GREEN)
f.text(GX0 + 880, gy + 272, "attention 闲 2/3 → 第一级均衡：给 FFN 组多挂 attention rank", 10.5, "end", color=MUTED)

# ================= ② 饱和不对称 =================
Y0 = 96 + 905 + 20
y = f.section(Y0, 470, "② 饱和不对称：FFN 要每专家几百上千 token 才吃饱，attention 小批就饱；拆开才能各自停在舒服点", "INF-07 · INF-08 · 对照 MegaScale-Infer / Step-3")
f.text(60, y + 6, "式 (19)：I_{FFN}(n_{e}) = I_{max}·n_{e} / (n_{e} + n_{1/2})", 12.5, "start", "bold")
f.text(60, y + 24, f"c = β_{{4}}h+2β_{{4}}f+2h = {C:,.0f} B/token · n_{{1/2}} = 3β_{{4}}hf/c ≈ {N12:,.0f}", 10.5, color=MUTED)
f.text(470, y + 24, f"I_{{max}} = 6hf/c ≈ {IMAX:,.0f}（β_{{4}}=4.25/8 为假设）", 10.5, color=MUTED)
CX0, CY0, CWd, CHt = 90, y + 50, 520, 200
lx = lambda n: CX0 + CWd * math.log2(n) / 16
ly = lambda v: CY0 + CHt - CHt * v
f.rect(CX0, CY0, CWd, CHt, "#FFFFFF", "#C3C9D3", 1)
for e in range(0, 17, 2):
    f.line(lx(2 ** e), CY0, lx(2 ** e), CY0 + CHt, "#EEF0F3")
    f.text(lx(2 ** e), CY0 + CHt + 14, f"{2 ** e:,}", 9, "middle", color=MUTED)
for v in (0, 0.5, 1):
    f.text(CX0 - 6, ly(v) + 3, f"{v:g}", 9.5, "end", color=MUTED)
f.text(CX0 + CWd / 2, CY0 + CHt + 30, "每专家 token 数 n_{e}（对数轴）", 10.5, "middle", color=MUTED)
f.text(CX0 - 30, CY0 + CHt / 2, "I / I_{max}", 10.5, "middle", color=MUTED, rotate=-90)
pts = " ".join(f"{lx(2 ** (k / 8)):.1f},{ly(2 ** (k / 8) / (2 ** (k / 8) + N12)):.1f}" for k in range(0, 129))
f.out.append(f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-width="2.2"/>')
f.line(lx(N12), CY0, lx(N12), CY0 + CHt, BLUE, 1, dash=True)
f.text(lx(N12) + 4, CY0 + 14, f"n_{{1/2}} ≈ {N12:,.0f}", 10.5, "start", "bold", BLUE)
for n, lab, col, dy in [(n_co(16, 32), "共置 42.7 → 1.7%", RED, -16), (n_afd(16, 192), "AFD 256 → 9.4%", GREEN, -30)]:
    v = n / (n + N12)
    f.dot(lx(n), ly(v), 6, col, "#fff", 1.4)
    f.text(lx(n), ly(v) + dy, lab, 10.5, "middle", "bold", col)
f.rect(lx(1), CY0 + 1, lx(400) - lx(1), CHt - 2, GREEN, op=0.06)
f.text(lx(20), CY0 + 30, "平坦区：权重读主导，多加 token 几乎不加时间", 10, "middle", "bold", GREEN)
by = CY0 + CHt + 46
f.text(60, by + 12, "FFN 一层字节", 11, "start", "bold")
for k, (n, col) in enumerate([(16, "#8FBF9F"), (256, GREEN)]):
    yy = by + 22 + k * 24
    tot = WB + C * n
    f.stacked(160, yy, 380 * tot / (WB + C * 256), 18, [(WB, "#8A94A6", "权重 58.5 MB"), (C * n, col, "")], show_pct=False)
    f.text(166 + 380 * tot / (WB + C * 256), yy + 14, f"n_{{e}}={n}：{tot / 1e6:.2f} MB", 10.5, "start", "bold")
f.text(160, by + 84, "token × 16、FLOPs × 16，字节只 +9.6%", 11, "start", "bold", GREEN)

RX = 680
f.text(RX, y + 54, "共置想把 n_{e} 从 42.7 抬高，三条路：", 12.5, "start", "bold")
routes = [("加 B_{co}（每卡请求数）", "attention 批变大 → 撞时延 SLO", RED, "✗"),
          ("加 D（EP 宽度）", "跨节点扇出变大 → dispatch/combine 成瓶颈", RED, "✗"),
          ("AFD：多个 attention rank 聚到一组", "attention 批不变，FFN 批变大", GREEN, "✓")]
for k, (a, b, col, mk) in enumerate(routes):
    yy = y + 74 + k * 54
    f.rect(RX, yy, 460, 44, "#FFFFFF", col, 1.2, 6)
    f.text(RX + 14, yy + 18, f"{mk} {a}", 11.5, "start", "bold", col)
    f.text(RX + 30, yy + 36, b, 10.5, color=MUTED)
f.text(RX, y + 244, "attention 侧要读多少（每请求每层，FP8 KV）", 12, "start", "bold")
ctxs = [32768, 131072, 524288, 1048576]
for k, ctx in enumerate(ctxs):
    full = ctx * 256 / 2 ** 20
    msa = (ctx * 32 + 2048 * 256) / 2 ** 20
    yy = y + 254 + k * 34
    f.text(RX + 50, yy + 22, f"{ctx // 1024}K", 10.5, "end", "bold")
    f.rect(RX + 58, yy + 6, max(1.5, 280 * full / 256), 11, RED, op=0.7)
    f.text(RX + 62 + 280 * full / 256, yy + 15, f"全注意力 {full:g} MiB", 9.5, "start", "bold", RED)
    f.rect(RX + 58, yy + 19, max(1.5, 280 * msa / 256), 11, GREEN, op=0.85)
    f.text(RX + 62 + 280 * msa / 256, yy + 28, f"MSA2 {msa:.1f} MiB", 9.5, "start", "bold", GREEN)
f.text(RX, y + 404, "MegaScale-Infer / Step-3 按“全注意力访存随上下文线性涨”设计", 10.5, color=MUTED)

# ================= ③ EP16 =================
Y0 = Y0 + 470 + 20
y = f.section(Y0, 625, "③ EP16：combine 先于 FFN 算力撞墙，交叉负载与 EP 宽度无关；EP8 时延翻倍、EP32 逼小 attention 批", "INF-10 · INF-12 · INF-13 · INF-11")
f.text(60, y + 6, "估算：1,555 GB/s、FP4 算力 4×312 TFLOP/s、链路 25 GB/s（第 15 课假设），同图 12 为解析模型", 10.5, color=MUTED)
PX0, PY0, PW, PH = 100, y + 40, 470, 230
xmax = 2.2 * NSTAR * 48
tmax = t_ffn(xmax, 8) * 1.05
pxx = lambda x: PX0 + PW * x / xmax
pyy = lambda t: PY0 + PH - PH * t / tmax
f.text(PX0, PY0 - 8, "(a) 每卡时间 vs 每卡 token-路由数", 12, "start", "bold")
f.rect(PX0, PY0, PW, PH, "#FFFFFF", "#C3C9D3", 1)
for D, col in [(8, RED), (16, GREEN), (32, BLUE)]:
    ptsf = " ".join(f"{pxx(x):.1f},{pyy(t_ffn(x, D)):.1f}" for x in [xmax * k / 60 for k in range(61)])
    f.out.append(f'<polyline points="{ptsf}" fill="none" stroke="{col}" stroke-width="2"/>')
    xs = NSTAR * E / D
    ts = (E / D) * (T_W + T_ACT * NSTAR)
    f.dot(pxx(xs), pyy(ts), 5, col, "#fff", 1.2)
    f.text(pxx(xs) + (8 if D != 8 else -8), pyy(ts) + (16 if D != 8 else -8), f"EP{D}：{ts * 1e3:.2f} ms", 10.5, "start" if D != 8 else "end", "bold", col)
    f.text(PX0 + 6, pyy((E / D) * T_W) - 4, f"FFN EP{D}（{E // D} 个本地专家）", 9.5, "start", "bold", col)
xe = tmax / T_CMB
f.line(pxx(0), pyy(0), pxx(xe), pyy(tmax), PURPLE, 2, dash=True)
f.text(pxx(xe) - 6, pyy(tmax) + 14, "INT8 combine（三种 EP 同一条）", 10.5, "end", "bold", PURPLE)
f.text(PX0 + PW / 2, PY0 + PH + 16, "每卡 token-路由数 x（线性轴，0–14.6K）", 10, "middle", color=MUTED)
f.text(PX0 - 14, PY0 + PH / 2, "阶段时间", 10, "middle", color=MUTED, rotate=-90)

QX0 = 660
qmax = 400
qx = lambda n: QX0 + PW * n / qmax
tq = lambda n: max(T_W + T_ACT * n, T_CMP * n)
qtm = tq(qmax) * 1.05
qy = lambda t: PY0 + PH - PH * t / qtm
f.text(QX0, PY0 - 8, "(b) 换成每专家：三条 FFN 线叠成一条", 12, "start", "bold")
f.rect(QX0, PY0, PW, PH, "#FFFFFF", "#C3C9D3", 1)
f.rect(qx(8), PY0 + 1, qx(120) - qx(8), PH - 2, GREEN, op=0.08)
f.text(qx(64), PY0 + 18, "第二级均衡：在这段平坦区调微批数与大小", 9.5, "middle", "bold", GREEN)
ptsq = " ".join(f"{qx(n):.1f},{qy(tq(n)):.1f}" for n in range(0, qmax + 1, 5))
f.out.append(f'<polyline points="{ptsq}" fill="none" stroke="{BLUE}" stroke-width="2.2"/>')
qe = min(qmax, qtm / T_CMB)
f.line(qx(0), qy(0), qx(qe), qy(T_CMB * qe), PURPLE, 2, dash=True)
f.dot(qx(NSTAR), qy(T_W + T_ACT * NSTAR), 6, PURPLE, "#fff", 1.4)
f.text(qx(NSTAR) - 8, qy(T_W + T_ACT * NSTAR) - 12, f"combine 交叉 n_{{e}}* ≈ {NSTAR:.0f}（EP8/16/32 同一个）", 10.5, "end", "bold", PURPLE)
f.dot(qx(NROOF), qy(T_CMP * NROOF), 6, BLUE, "#fff", 1.4)
f.text(qx(NROOF) + 8, qy(T_CMP * NROOF) + 18, f"FFN 算力拐点 ≈ {NROOF:.0f}", 10.5, "start", "bold", BLUE)
f.text(QX0 + PW / 2, PY0 + PH + 16, "每专家 token 数 n_{e}", 10, "middle", color=MUTED)
f.text(QX0 + PW, PY0 + PH + 34, f"138 < 233：combine 先撞墙，有用负载上限 = 138", 11, "end", "bold", RED)

ey = PY0 + PH + 56
f.line(50, ey - 6, 1150, ey - 6, "#D5DAE1", 1, dash=True)
for k, (D, col, a, b, ok) in enumerate([
        (8, RED, "权重读时间 × 2", "48 个本地专家，单层时延 1.91 ms", False),
        (16, GREEN, "FFN 时延够低，attention 批够大", "24 个本地专家，0.95 ms", True),
        (32, BLUE, "T_{F} 减半，T_{A} 也得减半", "attention 微批砍半 → 掉出高效区", False)]):
    cx0 = 60 + k * 370
    f.text(cx0, ey + 18, f"EP{D}", 15, "start", "bold", col)
    for j in range(E // D // 4):
        f.rect(cx0 + 60 + (j % 12) * 13, ey + 6 + (j // 12) * 13, 11, 11, *KIND["ffn"], 0.8)
    f.text(cx0, ey + 46, a, 11, "start", "bold", col)
    f.text(cx0, ey + 62, b, 10.5, color=MUTED)
    tf = (E / D) * (T_W + T_ACT * NSTAR) * 1e3
    f.rect(cx0, ey + 72, 160 * tf / 1.91, 12, col, op=0.8)
    f.text(cx0 + 160 * tf / 1.91 + 6, ey + 82, f"T_{{F}} {tf:.2f} ms", 10, "start", "bold", col)
    bb = {8: 2.0, 16: 1.0, 32: 0.5}[D]
    f.rect(cx0, ey + 90, 80 * bb, 12, ORANGE, op=0.8)
    f.text(cx0 + 80 * bb + 6, ey + 100, f"配得上的 attention 批 ×{bb:g}（示意）", 10, "start", "bold", DARK)
    f.verdict(cx0 + 250, ey + 18, ok, "选它" if ok else "不选", 12)
f.text(60, ey + 120, "每格 = 4 个本地专家 · T_{F} 取 combine 交叉点的阶段时间", 10, color=MUTED)

sy = ey + 138
f.line(50, sy - 6, 1150, sy - 6, "#D5DAE1", 1, dash=True)
f.text(60, sy + 12, "共享专家跨微批融合：它的输出要等 combine 回来才用，不如 4 个微批拼成 1 个 GEMM", 12, "start", "bold")
for k in range(4):
    f.rect(60 + k * 92, sy + 26, 80, 22, "#8A94A6", op=0.85)
    f.text(100 + k * 92, sy + 41, "读 110 MB", 9.5, "middle", "bold", "#fff", halo=False)
    f.rect(60 + k * 92, sy + 50, 80, 8, ORANGE)
f.text(60, sy + 74, "分开：4 次权重读 ≈ 0.29 ms", 10.5, "start", "bold", RED)
f.arrow(440, sy + 40, 490, sy + 40, GREEN, 1.4)
f.rect(500, sy + 26, 80, 22, "#8A94A6", op=0.85)
f.text(540, sy + 41, "读 110 MB", 9.5, "middle", "bold", "#fff", halo=False)
for k in range(4):
    f.rect(500 + k * 20, sy + 50, 19, 8, ORANGE, "#fff", 0.6)
f.text(500, sy + 74, "拼接：1 次 ≈ 0.07 ms，256 token 仍在平坦区", 10.5, "start", "bold", GREEN)
f.text(860, sy + 40, "第 15 课取值：4 微批 × 64 token", 10, "start", color=MUTED)
f.text(860, sy + 56, "A100 1.5 TB/s 估，省约 0.22 ms", 10, "start", color=MUTED)

# ================= ④ indexer & TP =================
Y0 = Y0 + 625 + 20
y = f.section(Y0, 445, "④ 超节点上：indexer 拆到独立设备组（时延 −10%）、QK/O GEMM 把后处理和通信融进一个 kernel（−8%）", "INF-02 · INF-03 · 对照 Megatron TP")
f.text(60, y + 6, "2 层前瞻 indexer：同设备串行 vs 独立设备组（示意：T_{I}/T_{L} = 0.11，6 层）", 12, "start", "bold")
TL, TI, U = 1.0, 0.11, 70
for r_, (lab, col) in enumerate([("同设备串行", RED), ("独立设备组", GREEN)]):
    by = y + 28 + r_ * 70
    f.text(60, by + 15, lab, 11.5, "start", "bold", col)
    x = 170
    if r_ == 0:
        for l in range(6):
            gantt_box(x, by, TI * U, 20, "#3E9A5C")
            gantt_box(x + TI * U, by, TL * U, 20, ORANGE, f"层{l + 1}")
            x += (TI + TL) * U
        f.text(x + 6, by + 15, f"{6 * (TI + TL):.2f}", 10.5, "start", "bold", RED)
    else:
        for l in range(6):
            gantt_box(x + l * TL * U, by, TL * U, 20, ORANGE, f"层{l + 1}")
            if l >= 2:
                gantt_box(x + (l - 1) * TL * U, by + 26, TI * U, 14, "#3E9A5C")
        f.text(x + 6 * U + 6, by + 15, f"{6 * TL:.2f}", 10.5, "start", "bold", GREEN)
        f.text(x, by + 56, "绿 = 第 l 层的 indexer：第 l−2 层一算完就在另一组卡上开算", 10, color=MUTED)
f.text(720, y + 44, "论文：端到端时延 −10%，吞吐损失 < 2%", 12, "start", "bold", GREEN)
f.text(720, y + 64, "超节点通信已很快 → 原本“重叠通信”的收益小", 10.5, color=MUTED)
f.text(720, y + 82, "indexer 反成关键路径上的串行步", 10.5, color=MUTED)
f.text(720, y + 108, "第 15 课仿真：主干 8 卡配 1 卡 indexer、68 层", 10.5, color=MUTED)
f.text(720, y + 126, "→ 时延 −8.7%、吞吐 −1.3%（前两层仍要等）", 10.5, "start", "bold", DARK)

ty = y + 170
f.line(50, ty - 8, 1150, ty - 8, "#D5DAE1", 1, dash=True)
f.text(60, ty + 10, "TP：QK GEMM 沿输出维切（列）、O GEMM 沿输入维切（行）——Megatron 2019 的切法", 12, "start", "bold")
f.grid(70, ty + 30, 120, 90, "gray", 1, 8)
for k in range(8):
    f.rect(70 + k * 15, ty + 30, 15, 90, ["#FDEBD3", "#DCEBFA"][k % 2], "#8A94A6", 0.5)
f.text(130, ty + 136, "W_{QK} 按列分给 8 个 rank", 10, "middle", color=MUTED)
f.text(130, ty + 152, "每 rank 17 头 × 256 = 4,352 列", 10, "middle", "bold")
for k in range(4):
    f.rect(240, ty + 30 + k * 22.5, 100, 22.5, ["#FDEBD3", "#DCEBFA"][k % 2], "#8A94A6", 0.5)
f.text(290, ty + 136, "W_{O} 按行切 → 部分和", 10, "middle", color=MUTED)
f.text(290, ty + 152, "+ reduce-scatter（融合）", 10, "middle", "bold", GREEN)

KX = 400
f.text(KX, ty + 36, "分开做", 12, "start", "bold", RED)
steps = ["QK GEMM", "RMSNorm", "RoPE", "FP8 量化", "写 KV"]
for k, s_ in enumerate(steps):
    xx = KX + 60 + k * 120
    f.rect(xx, ty + 22, 92, 22, "#FFFFFF", RED, 1.2, 4)
    f.text(xx + 46, ty + 37, s_, 10.5, "middle", "bold")
    if k < 4:
        f.curve(xx + 92, ty + 40, xx + 120, ty + 40, bend=18, color=RED, sw=1.1)
f.text(KX + 60, ty + 70, "5 次 kernel 启动、中间结果 4 次写回 HBM 再读出", 10.5, "start", "bold", RED)
f.text(KX, ty + 104, "融合", 12, "start", "bold", GREEN)
f.rect(KX + 60, ty + 90, 572, 24, "#DFF3E4", GREEN, 1.4, 4)
for k, s_ in enumerate(steps):
    f.text(KX + 60 + 57 + k * 114, ty + 106, s_, 10.5, "middle", "bold")
    if k < 4:
        f.text(KX + 60 + 114 + k * 114, ty + 106, "→", 10.5, "middle", "bold", GREEN)
f.text(KX + 60, ty + 134, "一个 256 维头的列散在多个 rank / tile：等全部 tile 写完，再读对端列做 per-head RMSNorm", 10.5, color=MUTED)
f.text(KX + 60, ty + 152, "M=64 token：权重 62.4 MB，中间结果只多 3.1 MB（66.7 vs 63.6 MB）→ 收益主要在少启动", 10.5, color=MUTED)
f.text(KX + 60, ty + 172, "论文：端到端时延约 −8%", 12, "start", "bold", GREEN)
f.text(KX + 60, ty + 190, "DP→TP 前先做 token 布局变换 + 输入量化，与卡间通信重叠", 10.5, color=MUTED)

# ================= 账本 =================
y = Y0 + 445 + 20
f.box(30, y, 1140, 62, "gray", 10)
f.text(48, y + 24, "账本", 13, "start", "bold")
f.text(110, y + 24, f"n_{{1/2}} ≈ {N12:,.0f} · 共置 n_{{e}} = 42.7 → AFD 256 · combine 交叉 n_{{e}}* ≈ {NSTAR:.0f} < 算力拐点 {NROOF:.0f}", 11.5)
f.text(760, y + 24, "INT8 combine 字节 × 0.5003", 11.5)
f.text(110, y + 46, "EP8 / 16 / 32 交叉时间 1.91 / 0.95 / 0.48 ms（估算）· indexer 独立 −10% 时延", 11.5)
f.text(760, y + 46, "TP 融合 −8% · 吞吐损失 < 2%", 11.5)
f.h = y + 82

f.save(Path(__file__).with_name("m4-i1.svg"))

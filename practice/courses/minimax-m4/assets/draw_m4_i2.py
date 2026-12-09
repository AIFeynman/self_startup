"""I2 功耗墙与 Fast MegaEngine（第 16 课）：功耗外部性、κ、以能耗为中心调 kernel、ABBA、持久化 kernel 链、TP 折叠、专用 indexer rank。
论文数字来自 spec/points.json（INF-14~21）与 M4 报告 §3.3.4–3.3.5；频率 / 功耗曲线用第 16 课 DVFS 模拟器的同一组假设参数重算（标“示意”）。"""
import math
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig, text_width  # noqa: E402


# ---------------- 第 16 课的 DVFS 模拟器（参数全是课里的假设值，不是论文数字） ----------------
class Sim:
    def __init__(s, limit=72.0, idle=18.0, dyn=100.0, kappa=2.6, fmax=2040.0, fmin=900.0, fast_tau=1e-3, win=0.05,
                 nwin=4, hi=0.9, lo=0.85, step=5.0, T0=40.0, rth=0.5, tau_th=5.0, leak=0.02):
        s.limit, s.idle, s.dyn, s.kappa, s.fmax, s.fmin = limit, idle, dyn, kappa, fmax, fmin
        s.fast_tau, s.win, s.nwin, s.hi, s.lo, s.step = fast_tau, win, nwin, hi, lo, step
        s.T0, s.rth, s.tau_th, s.leak = T0, rth, tau_th, leak
        s.f = s.cap = fmax
        s.acc_e = s.acc_t = 0.0
        s.windows, s.caps, s.temp = [], [], T0

    def p0(s):
        return s.idle * (1 + s.leak * (s.temp - s.T0))

    def power(s, a, f):
        return s.p0() + a * s.dyn * (f / s.fmax) ** s.kappa

    def fsafe(s, a):
        if a <= 0 or s.power(a, s.fmax) <= s.limit:
            return s.fmax
        return max(s.fmin, s.fmax * ((s.limit - s.p0()) / (a * s.dyn)) ** (1 / s.kappa))

    def tick(s, a, dt):
        t = min(s.cap, s.fsafe(a))
        r = min(1.0, dt / s.fast_tau)
        s.f += (t - s.f) * (r if t < s.f else r * 0.2)
        p = s.power(a, s.f)
        s.temp += (s.T0 + s.rth * p - s.temp) * min(1.0, dt / s.tau_th)
        s.acc_e, s.acc_t = s.acc_e + p * dt, s.acc_t + dt
        if s.acc_t >= s.win:
            s.windows = (s.windows + [s.acc_e / s.acc_t])[-s.nwin:]
            avg = sum(s.windows) / len(s.windows)
            if avg > s.hi * s.limit:
                s.cap = max(s.fmin, s.cap - s.step)
            elif avg < s.lo * s.limit:
                s.cap = min(s.fmax, s.cap + s.step)
            s.caps.append((s.acc_e / s.acc_t, s.cap))
            s.acc_e = s.acc_t = 0.0


KER = {"proj": (1.0, 0.05, 1.0), "attn": (0.35, 0.15, 0.55), "moe": (0.30, 0.10, 0.60)}


def run(seq, seconds=2.0, dt=1e-4, trace_layers=()):
    s, t, layer, recs, traces = Sim(), 0.0, 0, [], {}
    while t < seconds:
        for name, (c, m, a) in seq:
            prog, t0, fs = 0.0, t, []
            while prog < 1.0:
                inc = dt * 1e3 / (c * s.fmax / s.f + m)
                h = dt if prog + inc < 1.0 else dt * (1.0 - prog) / inc
                prog = prog + inc if h == dt else 1.0
                s.tick(a, h)
                fs.append(s.f)
                t += h
                if layer in trace_layers:
                    traces.setdefault(layer, []).append((name, t, s.f))
            recs.append((name, layer, (t - t0) * 1e3, sum(fs) / len(fs)))
        layer += 1
    return recs, traces, s


DOWN = [("attn", KER["attn"]), ("moe", KER["moe"])]
LATE = 600
r_proj, tr_proj, s_proj = run([("proj", KER["proj"])] + DOWN, trace_layers=(0, LATE))
PROJ_MS = st.median(x[2] for x in r_proj if x[0] == "proj")
r_ph, _, _ = run([("ph", (0.0, PROJ_MS, 0.3))] + DOWN)
r_skip, _, _ = run(DOWN)


def down_ms(recs):
    L = max(x[1] for x in recs)
    return st.median(sum(x[2] for x in recs if x[1] == l and x[0] != "proj" and x[0] != "ph") for l in range(L))


def attn_f(recs, n=800):
    L = min(n, max(x[1] for x in recs))
    return [st.mean(x[3] for x in recs if x[1] == l and x[0] == "attn") for l in range(L)]


DOWN_MS = {"投影": down_ms(r_proj), "等时占位": down_ms(r_ph), "跳过": down_ms(r_skip)}
AF = {"投影": attn_f(r_proj), "等时占位": attn_f(r_ph), "跳过": attn_f(r_skip)}
late = {k: st.mean(x[2] for x in r_proj if x[1] == LATE and x[0] == k) for k in ("proj", "attn", "moe")}
S0 = Sim()
FSAFE = {k: S0.fsafe(v[2]) for k, v in KER.items()}
PFMAX = {k: S0.power(v[2], S0.fmax) for k, v in KER.items()}


def tile_traffic(n, BM, BN, gm, nprog, elem=2):
    nm, nn = n // BM, n // BN
    order = []
    for t in range(nm * nn):
        if gm == 1:
            order.append((t // nn, t % nn))
        else:
            g = t // (gm * nn)
            first = g * gm
            gs = min(nm - first, gm)
            order.append((first + t % gs, (t % (gm * nn)) // gs))
    tot = 0.0
    for w in range(0, len(order), nprog):
        wave = order[w:w + nprog]
        tot += (len({m for m, _ in wave}) * BM + len({q for _, q in wave}) * BN) * n * elem
    return tot / 2 ** 20, order


TRAF = {k: tile_traffic(4096, b, b, g, 58)[0] for k, b, g in (("r64", 64, 1), ("r128", 128, 1), ("g128", 128, 8))}

f = Fig(1200, 3720, "功耗墙与 Fast MegaEngine：prefill 先撞功耗墙，decode 一步 136 个 kernel 要压掉启动开销",
        "例子：L4 卡（72 W 上限）连续跑多层 prefill（第 16 课模拟器）· M4 68 层、8 路 TP 的一步 decode")


def poly(pts, color, sw=1.6, dash=False):
    d = ' stroke-dasharray="5 3"' if dash else ""
    f.out.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{color}" stroke-width="{sw}"{d}/>')


def kblock(x, y, w, h, kind, name, sub="", size=12):
    f.box(x, y, w, h, kind, 4, sw=1.3)
    f.text(x + w / 2, y + h / 2 + (0 if sub else 4), name, size, "middle", "bold")
    if sub:
        f.text(x + w / 2, y + h / 2 + 15, sub, 10, "middle", color=MUTED)


# ================= ① 怎么做：频率是共享状态 =================
Y = 96
y = f.section(Y, 600, "① 怎么做：投影把全卡频率压下去，后面的注意力、MoE 只能继承这个低频", "INF-14 · INF-15")
TX, SC = 120, 230
f.text(60, y + 6, f"第 {LATE} 层（已连续跑约 1.4 s）的三个 kernel：上面是满频时要的功耗，下面是实际频率", 12.5, "start", "bold")
spans, x = {}, TX
kinds = {"proj": ("ffn", "QKV/输出投影"), "attn": ("attn", "MSA2 注意力"), "moe": ("purple", "MoE 分组 GEMM")}
for k in ("proj", "attn", "moe"):
    w = late[k] * SC
    spans[k] = (x, x + w)
    x += w + 4
PB, PH = y + 96, 64
f.line(TX - 10, PB, x, PB, "#8A94A6")
yc = PB - PH * 72 / 120
f.line(TX - 10, yc, x + 10, yc, RED, 1.4, dash=True)
f.text(spans["attn"][0] - 12, yc - 6, "上限 72 W", 11, "end", "bold", RED)
f.text(TX - 16, PB - 30, "满频功耗", 10.5, "middle", color=MUTED, rotate=-90)
for k, (a, b) in spans.items():
    p = PFMAX[k]
    h = PH * p / 120
    cx = (a + b) / 2
    f.rect(cx - 18, PB - h, 36, h, "#F4A3A0" if p > 72 else "#B7E1C2", RED if p > 72 else GREEN, 1)
    f.text(cx + 24, PB - h + 10, f"{p:.0f} W", 11, "start", "bold", RED)
LY = PB + 10
for k, (a, b) in spans.items():
    kblock(a, LY, b - a, 36, kinds[k][0], kinds[k][1], f"{late[k]:.2f} ms")
FY0, FH = LY + 62, 150
fy = lambda mhz: FY0 + FH * (2100 - mhz) / (2100 - 1500)
for mhz in (1500, 1600, 1700, 1800, 1900, 2000, 2100):
    f.line(TX, fy(mhz), x, fy(mhz), "#E3E6EB")
    f.text(TX - 6, fy(mhz) + 4, f"{mhz:,}", 9.5, "end", color=MUTED)
f.text(TX - 50, FY0 + FH / 2, "SM 频率 MHz", 10.5, "middle", color=MUTED, rotate=-90)
for k, (a, b) in spans.items():
    f.line(a, fy(FSAFE[k]), b, fy(FSAFE[k]), GREEN, 1.6, dash=True)
for L_, col, sw in ((0, "#9AA3B2", 1.4), (LATE, RED, 2.0)):
    tr = tr_proj[L_]
    pts = []
    for k in ("proj", "attn", "moe"):
        seg = [(t, fr) for n, t, fr in tr if n == k]
        t0, t1 = seg[0][0], seg[-1][0]
        a, b = spans[k]
        pts += [(a + (b - a) * (t - t0) / max(t1 - t0, 1e-9), fy(fr)) for t, fr in seg[::4]]
    poly(pts, col, sw)
a, b = spans["proj"]
f.text(a + 6, fy(2060), "第 0 层：从 2,040 起步", 10.5, "start", "bold", "#6B7280")
f.text((a + b) / 2, fy(1560), f"快保护往 {FSAFE['proj']:,.0f} 钳（时间常数 1 ms）", 11, "middle", "bold", RED)
a, b = spans["attn"]
f.text((a + b) / 2, fy(FSAFE["attn"]) - 8, f"自己单跑能到 {FSAFE['attn']:,.0f}", 10.5, "middle", "bold", GREEN)
f.text((a + b) / 2 + 20, fy(late_f := st.mean(fr for n, t, fr in tr_proj[LATE] if n == "attn")) + 18,
       f"第 {LATE} 层只拿到 {late_f:,.0f}", 11, "middle", "bold", RED)
f.text(TX, FY0 + FH + 22, "绿虚线 = 这个 kernel 单独跑时功耗墙允许的频率；红线 = 实际频率（继承了投影留下的状态）", 11, color=MUTED)

RX = 760
f.line(RX - 18, y + 4, RX - 18, y + 400, "#D5DAE1", 1, dash=True)
f.text(RX, y + 6, "两个时间尺度的功耗管理", 12.5, "start", "bold")
f.text(RX, y + 30, "快保护（毫秒级，看瞬时功耗）", 11.5, "start", "bold", RED)
f.chain(RX, y + 40, ["瞬时 118 W > 72 W", "约 1 ms", f"钳到 {FSAFE['proj']:,.0f} MHz"], RED, gap=22, size=10.5)
f.text(RX, y + 96, "慢自适应（每 50 ms 一窗，看最近 4 窗均值）", 11.5, "start", "bold", DARK)
caps = s_proj.caps[:28]
cw = 10
for i, (pw, cap) in enumerate(caps):
    a_ = max(0.1, min(1, (pw - 55) / 20))
    f.rect(RX + i * cw, y + 108, cw - 1, 14, f"rgba(217,45,32,{a_:.2f})", "#fff", 0.3)
f.text(RX + len(caps) * cw + 6, y + 120, "← 每格一窗", 10, "start", color=MUTED)
cy0 = y + 136
cpts = [(RX + i * cw, cy0 + (2040 - cap) * 0.5) for i, (pw, cap) in enumerate(caps)]
poly([p for pt in cpts for p in (pt, (pt[0] + cw, pt[1]))], DARK, 1.6)
f.text(RX, cy0 + 84, f"均值 > 0.9 × 72 = 64.8 W → 上限 −5 MHz：{2040:,} → {caps[-1][1]:,.0f}（1.4 s）", 10.5, "start", "bold", DARK)
f.text(RX, cy0 + 102, f"上限管长期（2 s 后 ≈ {s_proj.cap:,.0f}）；短期：升频比降频慢 5 倍，0.6 ms 爬不回来", 10.5, "start", color=MUTED)
f.text(RX, y + 262, "同一例子：经典 DVFS 视角 vs M4 视角", 12, "start", "bold")
for row, (lab, vals, col) in enumerate([("每个 kernel 各自调频", [FSAFE["proj"], FSAFE["attn"], FSAFE["moe"]], GREEN),
                                        ("频率是共享状态（M4）", [late_f - 30, late_f, late_f - 10], RED)]):
    yy = y + 280 + row * 58
    f.text(RX, yy + 12, lab, 11, "start", "bold", col)
    for j, (v, nm) in enumerate(zip(vals, ("投影", "注意力", "MoE"))):
        bh = (v - 1400) / 700 * 34
        bx = RX + 150 + j * 64
        f.rect(bx, yy + 40 - bh, 40, bh, col, "none", 0, 2)
        f.text(bx + 20, yy + 52, nm, 9.5, "middle", color=MUTED)
        f.text(bx + 20, yy + 36 - bh, f"{v:,.0f}", 9.5, "middle", "bold", col)
f.verdict(RX, y + 410, False, "单算子基准各测各的，加起来预测不了端到端", 11)

ty = y + 440
f.line(50, ty - 14, 1150, ty - 14, "#D5DAE1", 1, dash=True)
f.text(50, ty + 4, "数值例子：f_{safe} = f_{max}·((72 − P_{0}) / (a·C))^{1/κ}（课内假设 P_{0} 18 W、C 100 W、κ 2.6）", 12, "start", "bold")
for j, k in enumerate(("proj", "attn", "moe")):
    bx = 60 + j * 370
    f.text(bx, ty + 38, kinds[k][1], 12, "start", "bold")
    cells = [(f"a = {KER[k][2]:g}", "活动因子"), (f"{PFMAX[k]:.0f} W", "满频功耗"), (f"{FSAFE[k]:,.0f}", "单跑可到 MHz")]
    for i, (v, lab) in enumerate(cells):
        cx = bx + 110 + i * 84
        hot = i == 1 and PFMAX[k] > 72
        f.rect(cx, ty + 22, 70, 26, KIND[kinds[k][0]][0], RED if hot else KIND[kinds[k][0]][1], 1.6 if hot else 1)
        f.text(cx + 35, ty + 40, v, 11, "middle", "bold", RED if hot else "#1F2937")
        f.text(cx + 35, ty + 64, lab, 9.5, "middle", color=MUTED)
        if i < 2:
            f.arrow(cx + 70, ty + 35, cx + 84, ty + 35, "#4B5563", 1.1)

# ================= ② 三组消融 =================
Y = 96 + 600 + 20
y = f.section(Y, 360, "② 消融：把投影换成等时低功耗占位，下游反而比直接删掉投影更快", "INF-14")
f.text(60, y + 6, "同一个多层 prefill，只换每层的第一段（模拟器跑 2 s，取中位数；示意）", 12, "start", "bold")
SC2 = 200
rows = [("投影", "ffn", PROJ_MS, "a = 1.0"), ("等时占位", "gray", PROJ_MS, "时长相同，a = 0.3"), ("跳过", None, 0, "第一段不跑")]
for i, (g, kind, ms, sub) in enumerate(rows):
    yy = y + 34 + i * 62
    f.text(60, yy + 22, g, 13, "start", "bold")
    f.text(60, yy + 40, sub, 10, "start", color=MUTED)
    x0 = 170
    if kind:
        f.box(x0, yy + 6, ms * SC2, 30, kind, 4, dash=(g == "等时占位"), sw=1.3)
        f.text(x0 + ms * SC2 / 2, yy + 26, f"{ms:.2f} ms", 10.5, "middle", "bold")
        x0 += ms * SC2 + 4
    dm = DOWN_MS[g]
    f.box(x0, yy + 6, dm * SC2, 30, "attn", 4, sw=1.3)
    f.text(x0 + dm * SC2 / 2, yy + 26, f"下游 {dm:.3f} ms", 10.5, "middle", "bold")
    rel = (dm / DOWN_MS["投影"] - 1) * 100
    f.text(x0 + dm * SC2 + 8, yy + 26, "基线" if i == 0 else f"{rel:+.1f}%", 12, "start", "bold", MUTED if i == 0 else GREEN)
f.text(170, y + 236, "论文：占位组让一行没改的下游快约 10%，超过跳过组", 12, "start", "bold", DARK)
f.text(170, y + 256, "为什么跳过不如占位：下游背靠背跑，窗均功耗仍高，慢控制照样压频；占位低功耗占住时间，稀释了窗均功耗", 10.5, color=MUTED)
f.verdict(170, y + 284, True, "一个 kernel 的代价 = 自身时间 + 通过频率状态留给后继的“功耗外部性”", 12)
GX, GY, GW, GH = 720, y + 30, 400, 200
f.rect(GX, GY, GW, GH, "#FFFFFF", "#D5DAE1", 1)
gy_ = lambda mhz: GY + GH * (2060 - mhz) / (2060 - 1580)
for mhz in (1600, 1800, 2000):
    f.line(GX, gy_(mhz), GX + GW, gy_(mhz), "#EEF0F3")
    f.text(GX - 4, gy_(mhz) + 4, f"{mhz:,}", 9.5, "end", color=MUTED)
for g, col in (("投影", RED), ("等时占位", GREEN), ("跳过", BLUE)):
    ser = AF[g]
    pts = [(GX + GW * l / 800, gy_(v)) for l, v in enumerate(ser[:800]) if l % 4 == 0]
    poly(pts, col, 1.8)
    f.text(GX + GW - 4, gy_(ser[-1]) - 6, f"{g} {ser[-1]:,.0f}", 10.5, "end", "bold", col)
f.text(GX + GW / 2, GY + GH + 16, "层号 0 → 800（约 2 s）", 10, "middle", color=MUTED)
f.text(GX, GY - 8, "注意力 kernel 的平均 SM 频率（MHz），逐层", 11, "start", "bold")
f.text(GX, GY + GH + 40, "中等强度 kernel 起步接近 boost，随层数被慢控制一路压低", 10.5, "start", color=MUTED)

# ================= ③ κ：接受降频 =================
Y = Y + 360 + 20
y = f.section(Y, 320, "③ 接受降频，不要躲：κ > 2 时降一点频省一大截电，限 SM 换同样的电要丢更多吞吐", "INF-15")
CX, CY, CWd, CHd = 110, y + 14, 360, 200
f.rect(CX, CY, CWd, CHd, "#FFFFFF", "#D5DAE1", 1)
px_ = lambda t: CX + CWd * (t - 0.6) / 0.4
py_ = lambda p: CY + CHd * (1.0 - p) / 0.75
for t in (0.6, 0.7, 0.8, 0.9, 1.0):
    f.text(px_(t), CY + CHd + 14, f"{t:.1f}", 9.5, "middle", color=MUTED)
for p in (0.25, 0.5, 0.75, 1.0):
    f.text(CX - 4, py_(p) + 4, f"{p:.2f}", 9.5, "end", color=MUTED)
f.text(CX + CWd / 2, CY + CHd + 30, "吞吐（相对满频满 SM）", 10.5, "middle", color=MUTED)
f.text(CX - 38, CY + CHd / 2, "动态功耗（相对）", 10.5, "middle", color=MUTED, rotate=-90)
poly([(px_(t / 100), py_((t / 100) ** 2.6)) for t in range(60, 101)], GREEN, 2.2)
poly([(px_(t / 100), py_(t / 100)) for t in range(60, 101)], RED, 2.2)
f.text(px_(0.8) + 8, py_(0.8 ** 2.6) + 16, "降频：P ∝ f^{2.6}", 11, "start", "bold", GREEN)
f.text(px_(0.62), py_(0.62) - 26, "限 SM：P ∝ k", 11, "start", "bold", RED)
pt = 0.9 ** 2.6
f.line(CX, py_(pt), CX + CWd, py_(pt), "#9AA3B2", 1, dash=True)
f.dot(px_(0.9), py_(pt), 5, GREEN, GREEN)
f.dot(px_(pt), py_(pt), 5, RED, RED)
f.text(CX + CWd - 4, py_(pt) - 6, f"同样省到 {pt:.2f}", 10.5, "end", "bold")
f.line(px_(0.9), py_(pt), px_(0.9), CY + CHd, GREEN, 1, dash=True)
f.line(px_(pt), py_(pt), px_(pt), CY + CHd, RED, 1, dash=True)
f.text(px_(0.9) + 4, CY + CHd - 8, "吞吐 0.90", 10.5, "start", "bold", GREEN)
f.text(px_(pt) - 4, CY + CHd - 8, f"吞吐 {pt:.2f}", 10.5, "end", "bold", RED)
RX3 = 560
f.text(RX3, y + 20, "公式：P_{dyn} ∝ f_{clk}^{κ}（κ > 2）→ 每次运算的能耗 E_{op} ∝ f_{clk}^{κ−1}", 12, "start", "bold")
f.text(RX3, y + 46, "降频 10%（κ = 2.6，示意）：", 11.5, "start", "bold")
for i, (lab, v, col) in enumerate([("频率", 0.90, BLUE), ("动态功耗", 0.9 ** 2.6, GREEN), ("每运算能耗", 0.9 ** 1.6, GREEN)]):
    yy = y + 58 + i * 26
    f.text(RX3 + 80, yy + 14, lab, 11, "end")
    f.rect(RX3 + 88, yy, 300 * v, 18, col, "none", 0, 3)
    f.text(RX3 + 94 + 300 * v, yy + 14, f"{v:.3f}", 11, "start", "bold", col)
f.text(RX3, y + 158, "论文实测：限活跃资源 / 串行化流水，受约束 kernel 自身时延 +60–150%", 11.5, "start", "bold", RED)
f.rect(RX3 + 88, y + 172, 120, 18, BLUE, "none", 0, 3)
f.text(RX3 + 80, y + 186, "放任降频", 11, "end")
f.text(RX3 + 214, y + 186, "1.0×", 11, "start", "bold", BLUE)
f.rect(RX3 + 88, y + 198, 120 * 1.6, 18, "#F4A3A0", "none", 0, 3)
f.rect(RX3 + 88 + 120 * 1.6, y + 198, 120 * 0.9, 18, "#FBD5D3", RED, 0.8, 3, dash=True)
f.text(RX3 + 80, y + 212, "限资源", 11, "end")
f.text(RX3 + 94 + 120 * 2.5, y + 212, "1.6–2.5×", 11, "start", "bold", RED)
f.verdict(RX3, y + 236, True, "让硬件降频去削功耗，最省电也最保吞吐；替代方案全是严格退步", 11.5)

# ================= ④ 以能耗为中心调 kernel =================
Y = Y + 320 + 20
y = f.section(Y, 460, "④ 以能耗为中心调 kernel：同样算量少搬数据，省下的功耗让下游提频，prefill −近 6%", "INF-16 · INF-17")
f.text(60, y + 6, "投影 GEMM：4,096³，输出切成 32 × 32 个 128×128 tile，58 个程序同时跑一“波”（L4 58 个 SM）", 12, "start", "bold")
_, ord_r = tile_traffic(4096, 128, 128, 1, 58)
_, ord_g = tile_traffic(4096, 128, 128, 8, 58)
CS = 5.2
for j, (name, order, mb, col) in enumerate([("行优先", ord_r, TRAF["r128"], RED), ("GROUP_M = 8 分组", ord_g, TRAF["g128"], GREEN)]):
    gx, gy = 90 + j * 290, y + 50
    wave = set(order[:58])
    rows_, cols_ = {m for m, _ in wave}, {q for _, q in wave}
    for m in range(32):
        for q in range(32):
            f.rect(gx + q * CS, gy + m * CS, CS - 0.6, CS - 0.6, "#F59E42" if (m, q) in wave else "#FFFFFF", "#E3E6EB", 0.3)
    for m in rows_:
        f.rect(gx - 9, gy + m * CS, 6, CS - 0.6, KIND["ffn"][1])
    for q in cols_:
        f.rect(gx + q * CS, gy - 9, CS - 0.6, 6, KIND["idx"][1])
    f.text(gx + 83, gy - 16, f"{name}：读 {len(rows_)} 个 A 块 + {len(cols_)} 个 B 块", 11, "middle", "bold", col)
    f.text(gx + 83, gy + 32 * CS + 18, f"整个 GEMM 片外流量 ≈ {mb:,.0f} MB", 11.5, "middle", "bold", col)
f.text(90, y + 258, "橙 = 第一波 58 个 tile；左边蓝条 = 要读的 A 行块，上边绿条 = 要读的 B 列块（流量模型：一波内复用、波间不复用）", 10.5, color=MUTED)
BX4 = 690
f.text(BX4, y + 46, "三种配置的片外流量（算量都是 2n³）", 11.5, "start", "bold")
f.bars(BX4 + 10, y + 64, [TRAF["r64"], TRAF["r128"], TRAF["g128"]], ["64×64 行优先", "128 行优先", "128 + GROUP_M=8"],
       bw=60, gap=60, hmax=100, color="#F4A3A0", fmt="{:,.0f} MB", hot={0})
f.text(BX4, y + 200, f"流量 {TRAF['r64'] / TRAF['g128']:.1f}× 差距 → J/GEMM 下降 → 功耗预算留给下游", 11, "start", "bold", GREEN)
cy4 = y + 290
f.chain(60, cy4, ["tile 顺序 + 数据布局 + 协作复用", "少读显存、少访 cache", "投影 E_{op} 降", "省出功耗预算", "硬件换成更高频率", "MSA2 / MoE 提频"], GREEN, gap=16, size=10.5)
f.text(60, cy4 + 52, "多层 prefill 时延", 11.5, "start", "bold")
f.rect(200, cy4 + 38, 800, 20, "#D5DAE1")
f.text(1008, cy4 + 53, "100%", 10.5, "start", color=MUTED)
f.rect(200, cy4 + 64, 800 * 0.94, 20, "#B7E1C2")
f.rect(200 + 800 * 0.94, cy4 + 64, 800 * 0.06 * 0.45, 20, BLUE)
f.rect(200 + 800 * 0.94 + 800 * 0.06 * 0.45, cy4 + 64, 800 * 0.06 * 0.55, 20, ORANGE)
f.text(200 + 800 * 0.94 - 6, cy4 + 79, "≈ 94%（论文：−近 6%）", 11, "end", "bold", GREEN)
f.text(60, cy4 + 104, "省下的 6%：蓝 = 投影自身变快，橙 = 下游提频（论文：一半以上来自下游；图中 45/55 为示意）", 10.5, "start", color=MUTED)

# ================= ⑤ ABBA 与流水级功耗预算 =================
Y = Y + 460 + 20
y = f.section(Y, 330, "⑤ 评测也要改：按 ABBA 交错消掉热漂移，通信在关键路径时主动让出功耗", "INF-17")
f.text(60, y + 6, "A/A 检验：A、B 是同一个 kernel，真差 0；从冷卡起每块时延 +0.5%（示意）", 12, "start", "bold")
BX5, BW5 = 140, 52
for i in range(8):
    f.text(BX5 + i * BW5 + BW5 / 2, y + 26, f"块 {i}", 10, "middle", color=MUTED)
for r_, (name, seq) in enumerate([("AB 顺序", "ABABABAB"), ("ABBA 顺序", "ABBAABBA")]):
    yy = y + 40 + r_ * 92
    f.text(60, yy + 22, name, 12.5, "start", "bold")
    for i, c in enumerate(seq):
        h = 16 + i * 4
        f.rect(BX5 + i * BW5 + 6, yy + 40 - h, BW5 - 12, h, BLUE if c == "A" else ORANGE, "none", 0, 2)
        f.text(BX5 + i * BW5 + BW5 / 2, yy + 54, c, 11, "middle", "bold", BLUE if c == "A" else ORANGE)
    ma = st.mean(i for i, c in enumerate(seq) if c == "A")
    mb = st.mean(i for i, c in enumerate(seq) if c == "B")
    bias = (mb - ma) * 0.5
    f.text(BX5 + 8 * BW5 + 14, yy + 20, f"A 平均在第 {ma:g} 块，B 在第 {mb:g} 块", 11, "start")
    f.text(BX5 + 8 * BW5 + 14, yy + 40, f"测出 B 比 A 慢 {bias:.1f}%" if bias else "测出差 0.0%：线性漂移抵消", 12, "start", "bold",
           RED if bias else GREEN)
f.text(60, y + 226, "柱高 = 测到的时延（随热和频率历史漂移上升）", 10.5, color=MUTED)
RX5 = 790
f.line(RX5 - 18, y + 4, RX5 - 18, y + 236, "#D5DAE1", 1, dash=True)
f.text(RX5, y + 6, "多流重叠：通信在关键路径上时", 12, "start", "bold")
for r_, (lab, util, col) in enumerate([("计算流照常跑满", 1.0, RED), ("计算流主动降利用率", 0.45, GREEN)]):
    yy = y + 30 + r_ * 92
    f.text(RX5, yy + 12, lab, 11, "start", "bold", col)
    f.rect(RX5, yy + 20, 300, 14, "#DCEBFA", BLUE, 0.8, 3)
    f.text(RX5 + 150, yy + 31, "通信（关键路径）", 9.5, "middle", "bold")
    f.rect(RX5, yy + 38, 300, 18 * util, "#FDEBD3", ORANGE, 0.8, 3)
    f.text(RX5 + 306, yy + 50, f"计算流 {util:.0%}", 9.5, "start", color=MUTED)
    f.text(RX5, yy + 76, "关键路径频率被拖低" if r_ == 0 else "保住频率余量给关键路径（示意）", 10.5, "start", "bold", col)
f.verdict(60, y + 258, True, "采用标准：整段或端到端评测、对照实测频率；局部持平或略慢，只要下游提频补回来就采用", 11.5)

# ================= ⑥ Fast MegaEngine =================
Y = Y + 330 + 20
y = f.section(Y, 500, "⑥ Fast MegaEngine：8 路 TP 分摊权重读，每层 2 个常驻 kernel，all-reduce 折进 kernel", "INF-18 · INF-19")
f.text(60, y + 6, "小 batch decode：每个 token 都要把激活权重读一遍，8 张卡各读 1/8", 12, "start", "bold")
for r in range(8):
    gx = 60 + r * 132
    f.hw(gx, y + 20, 120, 64, "hbm", f"GPU {r}", "")
    f.rect(gx + 12, y + 56, 96, 12, "#E5E7EB", "#9AA3B2", 0.6)
    f.rect(gx + 12 + r * 12, y + 56, 12, 12, BLUE)
    f.text(gx + 60, y + 80, "读 1/8 权重", 9.5, "middle", color=MUTED)
f.text(60, y + 110, "一层 = 每张卡 2 个常驻 kernel（attention 侧、MoE 侧）；grid = 每个 CU 一个 workgroup", 12, "start", "bold")
KX, KY = 60, y + 124
for j, (nm, kind) in enumerate([("attention 侧 kernel", "attn"), ("MoE 侧 kernel", "purple")]):
    kx = KX + j * 270
    f.box(kx, KY, 250, 70, kind, 6)
    f.text(kx + 10, KY + 18, nm, 11.5, "start", "bold")
    for c in range(16):
        f.rect(kx + 10 + c * 14.5, KY + 30, 12, 28, "#FFFFFF", KIND[kind][1], 0.8, 2)
    f.text(kx + 125, KY + 84, "16 格 = 每 CU 一个 workgroup（示意）", 9.5, "middle", color=MUTED)
    if j == 0:
        f.arrow(kx + 252, KY + 35, kx + 268, KY + 35)
f.rect(KX + 10, KY + 30, 12, 28, "#F59E42", "#C2410C", 1.4, 2)
WX, WY = 60, y + 236
f.text(WX, WY, "放大一个 workgroup：搬运和计算分给两类线程组", 11.5, "start", "bold")
f.hw(WX, WY + 12, 130, 120, "hbm", "HBM", "权重页 · KV 行")
f.box(WX + 200, WY + 12, 330, 120, "ffn", 8)
f.text(WX + 214, WY + 32, "workgroup（片上）", 11.5, "start", "bold")
f.rect(WX + 214, WY + 44, 92, 34, "#FFFFFF", GREEN, 1.2, 4)
f.text(WX + 260, WY + 60, "producer", 10.5, "middle", "bold", GREEN)
f.text(WX + 260, WY + 73, "bulk-copy 引擎", 9, "middle", color=MUTED)
for s_ in range(4):
    f.rect(WX + 330 + s_ * 26, WY + 50, 22, 22, "#B7E1C2" if s_ < 3 else "#FFFFFF", GREEN, 1, 3)
f.text(WX + 382, WY + 88, "barrier ring", 9.5, "middle", color=MUTED)
f.rect(WX + 444, WY + 44, 76, 34, "#FFFFFF", BLUE, 1.2, 4)
f.text(WX + 482, WY + 60, "consumer", 10.5, "middle", "bold", BLUE)
f.text(WX + 482, WY + 73, "驱动 MMA", 9, "middle", color=MUTED)
f.arrow(WX + 306, WY + 61, WX + 328, WY + 61, GREEN, 1.3)
f.arrow(WX + 434, WY + 61, WX + 442, WY + 61, BLUE, 1.3)
f.pipe(WX + 132, WY + 61, 80, 10, GREEN)
f.text(WX + 365, WY + 118, "边搬下一页边算这一页；producer 也负责收发跨 rank 记录", 10, "middle", color=MUTED)

RX6 = 640
f.line(RX6 - 16, y + 104, RX6 - 16, y + 420, "#D5DAE1", 1, dash=True)
f.text(RX6, y + 110, "TP 折进 kernel：all-reduce = reduce-scatter + all-gather", 12, "start", "bold")
f.text(RX6, y + 128, "玩具：4 个 rank、向量 4 维，rank s 拥有第 s 片", 11, "start", color=MUTED)
P = [[1, 2, 0, 1], [0, 1, 1, 0], [2, 0, 0, 1], [1, 1, 1, 1]]
Ysum = [sum(p[i] for p in P) for i in range(4)]
for r in range(4):
    yy = y + 146 + r * 30
    f.text(RX6 + 40, yy + 17, f"rank {r} 部分和", 10.5, "end", "bold")
    f.vec(RX6 + 48, yy, P[r], kind="gray", cell=24, hot={2})
f.text(RX6 + 96, y + 274, "红框第 2 片 → 推给 rank 2", 10, "middle", "bold", RED)
AX = RX6 + 200
f.text(AX, y + 150, "rank 2 的 arena（映射到所有 GPU 地址空间）", 11, "start", "bold")
f.text(AX, y + 166, "每条 16 B 记录 = 数据 + epoch 标签，一次原子读", 10, "start", color=MUTED)
for r in range(4):
    yy = y + 178 + r * 26
    f.text(AX + 192, yy + 15, f"来自 rank {r}", 10, "start", color=MUTED)
    f.rect(AX + 120, yy, 66, 22, "#F3F4F6", "#9AA3B2", 0.8, 3)
    f.text(AX + 153, yy + 15, f"e6 | {(r + 2) % 3}", 10, "middle", color="#9AA3B2")
    f.rect(AX + 46, yy, 66, 22, "#DFF3E4", GREEN, 1.2, 3)
    f.text(AX + 79, yy + 15, f"e7 | {P[r][2]}", 10, "middle", "bold", GREEN)
    f.arrow(RX6 + 48 + 4 * 24 + 2, y + 146 + r * 30 + 12, AX + 44, yy + 11, "#C2410C", 0.9)
f.text(AX + 153, y + 296, "旧 e6：忽略", 10, "middle", "bold", "#9AA3B2")
f.text(AX + 79, y + 296, "本步 e7 ✓", 10, "middle", "bold", GREEN)
f.text(AX + 79, y + 318, f"Σ = 0+1+0+1 = {Ysum[2]}", 13, "start", "bold", GREEN)
f.text(RX6, y + 336, "all-gather：rank 2 把 y[2] = 2 再推给其余 rank → 每卡都有", 11, "start")
f.vec(RX6 + 40, y + 348, Ysum, kind="emb", cell=26, hot={2})
f.text(RX6 + 160, y + 366, "= y，下一层 norm 直接从这些记录重建输入", 10.5, "start", color=MUTED)
f.chain(RX6, y + 396, ["无 grid barrier", "无集合通信库", "不与 host 同步", "arena 从不清零"], GREEN, gap=14, size=10.5)
f.text(RX6, y + 440, "为什么要 epoch：arena 跨步复用，没有标签就得每步清零，清零又要一次同步", 10.5, "start", color=MUTED)

# ================= ⑦ 启动时间线与前人对比 =================
Y = Y + 500 + 20
y = f.section(Y, 570, "⑦ 一步 136 个 kernel 连成链：先做完的 workgroup 直接把 CU 交给下一个 kernel", "INF-20 · INF-18")
f.text(60, y + 6, "M4 一步 decode：68 层 × 2 = 136 个 kernel（indexer rank 137 个）", 12, "start", "bold")
for i in range(137):
    kind = "attn" if i % 2 == 0 else "purple"
    if i == 136:
        kind = "idx"
    f.rect(60 + i * 7.6, y + 18, 6.4, 16, KIND[kind][1] if i < 136 else GREEN, "none")
f.text(60 + 136 * 7.6 + 12, y + 32, "+1", 10.5, "start", "bold", GREEN)
f.text(60, y + 50, "橙 = attention 侧，紫 = MoE 侧，绿 = indexer rank 多 1 个；下面放大前 3 个，每条横线 = 1 个 CU", 10, "start", color=MUTED)
dur = [[1.0, 0.8, 1.2, 0.9], [0.9, 1.1, 0.7, 1.0], [1.0, 0.9, 1.1, 0.8]]
U = 70
methods = [("逐 kernel 启动", "eager", "launch"), ("CUDA Graph", "NVIDIA：捕获回放", "graph"),
           ("Megakernel", "Mirage / Hazy 2025", "mega"), ("early dependent launch", "PDL 思路 → M4", "pdl")]
LX = 230
for r_, (name, who, mode) in enumerate(methods):
    yy = y + 70 + r_ * 84
    hl = mode == "pdl"
    if hl:
        f.rect(40, yy - 8, 1120, 80, "#FFF7ED", ORANGE, 1.4, 8)
    f.text(56, yy + 18, name, 12.5, "start", "bold")
    f.text(56, yy + 36, who, 10, "start", color=MUTED)
    start = [0.0] * 4
    t = 0.0
    end_all = 0.0
    host = []
    for k in range(3):
        if mode == "launch" or (mode in ("graph",) and k == 0) or (mode in ("mega", "pdl") and k == 0):
            host.append(t)
            t += 0.35
        if mode in ("launch", "graph"):
            start = [t] * 4
        elif mode == "mega" and k > 0:
            start = [e + 0.05 for e in start]
        elif k == 0:
            start = [t] * 4
        ends = []
        for c in range(4):
            s0 = start[c]
            e = s0 + dur[k][c]
            col = [KIND["attn"], KIND["purple"], KIND["attn"]][k]
            f.rect(LX + s0 * U, yy + c * 14, dur[k][c] * U - 1, 12, col[0], col[1], 0.8, 2)
            if mode == "pdl" and k > 0:
                f.rect(LX + s0 * U - 1, yy + c * 14 - 1, 3, 14, RED)
            ends.append(e)
        if mode != "mega":
            f.rect(LX + min(start) * U - 3, yy - 4, (max(ends) - min(start)) * U + 5, 62, "none", "#4B5563", 0.9, 4, dash=True)
        if mode in ("launch", "graph"):
            t = max(ends) + (0.12 if mode == "graph" else 0.12)
        else:
            start = ends
            t = max(ends)
        end_all = max(ends)
    if mode == "mega":
        f.rect(LX + 0.35 * U - 3, yy - 4, (end_all - 0.35) * U + 5, 62, "none", "#4B5563", 0.9, 4, dash=True)
    for h in host:
        f.rect(LX + h * U, yy + 56, 0.32 * U, 8, "#9AA3B2", "none", 0, 2)
    tot = end_all
    launches = {"launch": "3 次 host 启动 + 2 次排空", "graph": "1 次启动，kernel 边界仍要排空",
                "mega": "1 个 kernel 跑全模型，靠计数器", "pdl": "临触发后继前才等，CU 不空转"}[mode]
    f.text(LX + 5.3 * U + 20, yy + 22, f"{tot:.2f} 单位", 12, "start", "bold", GREEN if hl else "#1F2937")
    f.text(LX + 5.3 * U + 20, yy + 42, launches, 11, "start", color=GREEN if hl else MUTED)
f.text(LX, y + 414, "灰条 = host 启动；虚线框 = 一个 kernel；空白 = CU 在等前驱排空；红竖线 = 临用前才等前驱（示意单位）", 10.5, color=MUTED)
f.text(56, y + 440, "M4：两个捕获的执行图回放一步，中间没有 host 工作", 11, "start", "bold", DARK)
f.text(56, y + 460, "下一层 norm 的 workgroup 从 all-gather 记录重建输入，不等前驱 grid", 10.5, "start", color=MUTED)
f.text(60, y + 490, "估算：若每个 kernel 边界的启动 + 排空合计 4 µs（假设值），136 个就是 544 µs / token，和读权重同一量级", 11, "start", "bold", RED)

# ================= ⑧ 专用 indexer rank =================
Y = Y + 570 + 20
y = f.section(Y, 430, "⑧ 专用 indexer rank：rank0 提前一层选块，从第 2 层起选块和主分支注意力重叠", "INF-21")
f.text(60, y + 6, "rank0 持有 68 层 index 投影与压缩 index cache；rank1–7 分担 128 个 query 头", 12, "start", "bold")
LX8, LU = 170, 128
for n in range(7):
    f.text(LX8 + n * LU + LU / 2, y + 32, f"第 {n} 层", 10.5, "middle", color=MUTED)
f.text(60, y + 62, "rank1–7 主分支", 11.5, "start", "bold")
f.text(60, y + 122, "rank0 indexer", 11.5, "start", "bold", GREEN)
for n in range(7):
    x0 = LX8 + n * LU
    if n < 2:
        f.rect(x0 + 2, y + 46, 34, 26, "#F4A3A0", RED, 1, 3)
        f.text(x0 + 19, y + 64, "自选", 9.5, "middle", "bold", RED)
        f.box(x0 + 38, y + 46, LU - 42, 26, "attn", 3, sw=1)
        f.text(x0 + 38 + (LU - 42) / 2, y + 64, "注意力+MoE", 9.5, "middle")
    else:
        f.box(x0 + 2, y + 46, LU - 6, 26, "attn", 3, sw=1)
        f.text(x0 + LU / 2, y + 64, "注意力+MoE", 9.5, "middle")
    if 1 <= n <= 5:
        f.box(x0 + 2, y + 106, LU - 6, 26, "idx", 3, sw=1)
        f.text(x0 + LU / 2, y + 124, f"算第 {n + 1} 层索引", 9.5, "middle", "bold")
        f.curve(x0 + LU - 10, y + 104, x0 + LU + 20, y + 76, bend=-12, color=GREEN, sw=1.2)
f.text(LX8 + 1 * LU + 6, y + 150, "输入 x'_{n−1}：第 n−1 层 MoE 一结束就定了（2 层 lookahead 带来的松弛）", 10.5, "start", color=GREEN)
f.text(LX8, y + 172, "红 = 第 0、1 层在关键路径上从自己的输入选块；绿弯箭头 = 块 ID 作为记录推进下一层 attention rank 的 arena", 10.5, color=MUTED)
RY = y + 196
f.text(60, RY + 8, "三槽残差环", 12, "start", "bold")
for s_, (lab, who, col) in enumerate([("x'_{n−1}", "indexer 在读", GREEN), ("x'_{n}", "主分支在写", ORANGE), ("空槽", "留给下一层", "#9AA3B2")]):
    cx = 110 + s_ * 120
    f.dot(cx, RY + 56, 30, "#FFFFFF", col, 2)
    f.text(cx, RY + 61, lab, 12, "middle", "bold", col)
    f.text(cx, RY + 104, who, 10, "middle", color=MUTED)
    if s_ < 2:
        f.arrow(cx + 32, RY + 56, cx + 86, RY + 56, "#9AA3B2", 1.2)
f.curve(350, RY + 118, 110, RY + 118, bend=-14, color="#9AA3B2", sw=1.2)
f.text(230, RY + 152, "每过一层三槽轮转一格", 10, "middle", color=MUTED)
f.text(420, RY + 8, "第 n+1 层要读的块怎么来", 12, "start", "bold")
f.chain(420, RY + 22, ["norm + 投影 + 量化 + 追加 index key", "精确 top-128（无 routed 专家的 MoE workgroup）", "块 ID 记录"], GREEN, gap=18, size=10)
f.chain(420, RY + 62, ["attention producer 见到块 ID", "等前驱 MoE 排空", "预取恰好 2,048 个 token"], ORANGE, gap=18, size=10)
ser, ovl = 68 * 1.1, 68 * 1.0 + 0.2
f.text(420, RY + 106, "时延（假设 t^{idx} = 0.1 t^{main}，示意）", 11, "start", "bold")
f.rect(420, RY + 116, ser * 6, 14, "#F4A3A0", "none", 0, 2)
f.text(420 + ser * 6 + 6, RY + 128, f"串行 {ser:.1f}", 10.5, "start", "bold", RED)
f.rect(420, RY + 134, ovl * 6, 14, "#B7E1C2", "none", 0, 2)
f.text(420 + ovl * 6 + 6, RY + 146, f"重叠 {ovl:.1f}（−{(1 - ovl / ser) * 100:.1f}%）", 10.5, "start", "bold", GREEN)

# ================= 账本 =================
Y = Y + 430 + 20
f.box(30, Y, 1140, 140, "gray", 10)
f.text(48, Y + 28, "账本", 14, "start", "bold")
f.text(48, Y + 52, "论文 prefill：占位 → 下游快约 10% · P_{dyn} ∝ f^{κ}, κ > 2 · 限资源 +60–150% · 能耗调优 −近 6%（一半以上来自下游）", 11.5)
f.text(48, Y + 74, "论文 decode：8 路 TP · 每层 2 个常驻 kernel · 136 kernel / 步（indexer rank 137）· 2 个执行图 · top-128 → 2,048 token", 11.5)
f.text(48, Y + 96, "示意：频率 / 功耗来自第 16 课模拟器（72 W、P_{0} 18 W、C 100 W、κ 2.6）；流量模型 n = 4,096、58 程序", 11, color=MUTED)
f.text(48, Y + 116, "假设值：6% 的 45/55 拆分、每边界 4 µs 启动 + 排空、t^{idx} = 0.1 t^{main}；时间线单位为示意", 11, color=MUTED)
f.h = Y + 160
print(f.save(Path(__file__).with_name("m4-i2.svg")))
print({k: round(v, 3) for k, v in DOWN_MS.items()}, {k: round(v) for k, v in FSAFE.items()}, {k: round(v) for k, v in TRAF.items()}, round(late_f))

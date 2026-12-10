"""SYS1：GPU、Kernel 与注意力 Kernel（SYS.1–SYS.3）。
数字照抄 map.json；SFU 吞吐（每 SM 每周期 16 次、1.98 GHz）、在线 softmax 玩具数、时间线长度为估算 / 示意，图上标出。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from mapgraph import graph_panel  # noqa: E402
import random  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("SYS1", "贯穿例子：H100 上 4,096 token 的一层注意力 + 一次 loss（词表 151,936）；稀疏部分用 M4 的 1M 上下文")
y = graph_panel(
    f, y, "SYS1", "① 图谱：硬件层次决定瓶颈（带宽 / exp / 发射 / 功耗），编程层逐级封装，注意力 kernel 把这些约束一次用满",
    lanes=[("硬件：瓶颈在哪", 0, 1), ("编程：怎么写 kernel", 1, 3), ("注意力 kernel：稠密", 3, 4), ("注意力 kernel：稀疏", 4, 5)],
    pos={"SYS.1.1": (0, 0), "SYS.1.2": (0, 1), "SYS.1.3": (0, 2), "SYS.1.4": (0, 3), "SYS.1.5": (0, 4),
         "SYS.2.1": (1, 0), "SYS.2.2": (1, 1), "SYS.2.5": (1, 2), "SYS.2.6": (1, 3),
         "SYS.2.3": (2, 0), "SYS.2.4": (2, 1), "SYS.2.7": (2, 3),
         "SYS.3.1": (3, 0), "SYS.3.2": (3, 1), "SYS.3.8": (3, 2),
         "SYS.3.3": (4, 0), "SYS.3.4": (4, 1), "SYS.3.5": (4, 2), "SYS.3.6": (4, 3), "SYS.3.7": (4, 4)},
    edges=[("SYS.1.1", "SYS.2.1", "直接编程这套层次", "use"), ("SYS.2.1", "SYS.2.2", "线程映射交编译器", "evo"),
           ("SYS.2.2", "SYS.2.5", "Liger 用 Triton", "use"), ("SYS.2.2", "SYS.2.3", "极限性能用 CuTe", "evo"),
           ("SYS.2.3", "SYS.2.4", "其他 tile DSL", "evo"), ("SYS.2.6", "SYS.2.7", "更激进去发射", "evo"),
           ("SYS.1.3", "SYS.2.6", "launch-bound 药方", "solve"), ("SYS.1.4", "SYS.1.5", "接受降频后的配套", "solve"),
           ("SYS.1.1", "SYS.1.2", "算力 vs exp", "pair"), ("SYS.3.1", "SYS.3.2", "追新硬件", "evo"),
           ("SYS.3.2", "SYS.3.8", "split-KV 解码", "evo"), ("SYS.3.3", "SYS.3.4", "G=128 凑形状", "solve"),
           ("SYS.3.4", "SYS.3.5", "反向也看 G", "use"), ("SYS.3.5", "SYS.3.6", "同一套选块", "pair"),
           ("SYS.3.6", "SYS.3.7", "四负载横评", "use"), ("SYS.2.3", "SYS.3.2", "FA3 用 CuTe 写", "use")],
    cols=5, rows=5, card_w=178, row_gap=60, ids="SYS.1–SYS.3 · 20 个知识点")


def T(x, y_, s, size=11, anchor="start", weight="normal", color=INK):
    f.text(x, y_, s, size, anchor, weight, color)


def dashed_v(x, y0, y1):
    f.line(x, y0, x, y1, "#D5DAE1", 1, dash=True)


def dashed_h(y_, x0=48, x1=1152):
    f.line(x0, y_, x1, y_, "#D5DAE1", 1, dash=True)


# ================= ② 存储层次 + 屋顶线 + exp 瓶颈 =================
H2 = 545
y0 = y
y = f.section(y, H2, "② 数据要从 HBM 搬进 SM 才能算：每搬 1 字节做够多少次运算（强度），决定吃不吃得满 989 TFLOPS",
              "SYS.1.1 · SYS.1.2 · SYS.3.4")
# 左：存储层次
T(60, y + 6, "H100 SXM：越靠近 Tensor Core 越快、越小", 12.5, weight="bold")
levels = [("HBM3 80 GB", "3.35 TB/s", 330, "hbm"), ("L2 50 MB", "全卡共享", 250, "cpu"),
          ("SMEM 228 KB / SM", "片上，快 10× 以上", 170, "sram"), ("寄存器", "每线程私有", 100, "sram")]
ly = y + 22
for k, (nm, sub, w, kd) in enumerate(levels):
    xx = 60 + (330 - w) / 2
    f.box(xx, ly + k * 44, w, 34, kd, 6)
    T(xx + w / 2, ly + k * 44 + 15, nm, 11.5, "middle", "bold")
    T(xx + w / 2, ly + k * 44 + 29, sub, 9.5, "middle", color=MUTED)
    if k:
        f.arrow(225, ly + k * 44 - 10, 225, ly + k * 44 - 1, BLUE, 1.2)
T(400, ly + 22, "↑ 容量大", 10.5, color=MUTED)
T(400, ly + 160, "↓ 带宽高", 10.5, color=MUTED)
# SM 阵列
sy = ly + 190
T(60, sy, "132 个 SM（每格 1 个），每个 SM：", 11.5, weight="bold")
for i in range(132):
    r_, c_ = divmod(i, 22)
    f.rect(60 + c_ * 8.6, sy + 10 + r_ * 8.6, 7, 7, "#DCEBFA" if i else BLUE, BLUE, 0.5)
ex, ey = 270, sy + 6
f.rect(ex, ey, 160, 66, "#FFFFFF", BLUE, 1.2, 6)
f.line(60 + 7, sy + 10, ex, ey, BLUE, 0.6)
f.rect(ex + 8, ey + 8, 66, 22, *KIND["attn"], 1, 3)
T(ex + 41, ey + 23, "Tensor Core", 9.5, "middle", "bold")
f.rect(ex + 82, ey + 8, 70, 22, *KIND["emb"], 1, 3)
T(ex + 117, ey + 23, "SFU（exp）", 9.5, "middle", "bold")
for t in range(32):
    f.rect(ex + 8 + t * 4.5, ey + 40, 3.6, 12, "#DFF3E4", GREEN, 0.4)
T(ex + 80, ey + 64, "warp = 32 线程同一条指令", 9, "middle", color=MUTED)
T(60, sy + 88, "分支发散：同一 warp 走两条路 → 两条路串行跑", 10.5, color=RED)

# 右：屋顶线
RX0, RY0, RWd, RHt = 560, y + 26, 560, 250
xl = lambda v: RX0 + RWd * math.log2(v) / 12  # 1 .. 4096 FLOP/B
yl = lambda v: RY0 + RHt - RHt * math.log10(v / 5) / math.log10(4000 / 5)  # 5 .. 4000 TFLOPS
f.rect(RX0, RY0, RWd, RHt, "#FFFFFF", "#C3C9D3", 1)
for v in (1, 4, 16, 64, 256, 1024, 4096):
    f.line(xl(v), RY0, xl(v), RY0 + RHt, "#EEF0F3", 0.8)
    T(xl(v), RY0 + RHt + 13, f"{v}", 9.5, "middle", color=MUTED)
for v in (10, 100, 1000):
    f.line(RX0, yl(v), RX0 + RWd, yl(v), "#EEF0F3", 0.8)
    T(RX0 - 4, yl(v) + 3, f"{v}", 9.5, "end", color=MUTED)
T(RX0 + RWd / 2, RY0 + RHt + 28, "算术强度：每读 1 字节做多少 FLOP（对数轴）", 10.5, "middle", color=MUTED)
T(RX0, RY0 - 8, "可达 TFLOPS（对数轴）", 10.5, color=MUTED)
BW = 3.35
for peak, col, nm in ((989, BLUE, "BF16 989"), (1979, PURPLE, "FP8 1,979")):
    ridge = peak / BW
    f.line(xl(5 / BW), yl(5), xl(ridge), yl(peak), GRAY, 1.6)
    f.line(xl(ridge), yl(peak), RX0 + RWd, yl(peak), col, 2)
    T(RX0 + RWd - 4, yl(peak) - 5, f"{nm} TFLOPS", 10, "end", "bold", col)
T(xl(20), yl(9), "斜线 = HBM 3.35 TB/s 喂不饱", 10, "start", "bold", GRAY)
r_bf = 989 / BW
f.line(xl(r_bf), yl(989), xl(r_bf), RY0 + RHt, BLUE, 0.8, dash=True)
T(xl(r_bf) + 4, RY0 + RHt - 6, f"屋脊 {r_bf:.0f}", 9.5, "start", "bold", BLUE)
d_kv, s_kv = 256 + 256, 256 * 2
pts = [(8, "GQA G=8", RED), (128, "MSA2 G=128", GREEN)]
for G, nm, col in pts:
    I = 2 * G * d_kv / s_kv
    perf = min(989, I * BW)
    f.dot(xl(I), yl(perf), 6, col, col)
    T(xl(I) + (10 if G == 8 else -10), yl(perf) + (16 if G == 8 else 18), f"{nm}：{I:.0f} FLOP/B → {perf:.0f} TF", 10.5,
      "start" if G == 8 else "end", "bold", col)
T(RX0 + 10, RY0 + 18, "F/IO ≈ 2G(d_{k}+d_{v}) / s_{KV}", 11.5, weight="bold", color=DARK)
T(RX0 + 10, RY0 + 34, "d = 256、K=V 共享 512 B/token：一份 KV 被 G 行 query 复用", 9.5, color=MUTED)

# 底：exp 瓶颈
by = y + 330
dashed_h(by - 14)
T(60, by + 6, "每个 score 1 次 exp（SFU），配 2(d_{k}+d_{v}) 次 MMA FLOP：精度降一半，矩阵乘快一倍，exp 不变", 12.5, weight="bold")
sfu = 132 * 16 * 1.98e9
exp_ps = 1e12 / sfu
rows = [("d=128 · BF16", 256, 989), ("d=128 · FP8", 256, 1979), ("d=256 · FP8（M4）", 512, 1979)]
sc = 330
for k, (nm, dd, peak) in enumerate(rows):
    yy = by + 22 + k * 38
    mma_ps = 2 * dd / (peak * 1e12) * 1e12
    T(220, yy + 13, nm, 11.5, "end", "bold")
    f.rect(230, yy, mma_ps * sc, 14, BLUE, "none", 0, 2)
    f.rect(230, yy + 16, exp_ps * sc, 12, "#CC5B83", "none", 0, 2)
    T(236 + mma_ps * sc, yy + 11, f"MMA {mma_ps:.2f} ps", 10, "start", "bold", BLUE)
    T(236 + exp_ps * sc, yy + 26, f"exp {exp_ps:.2f} ps", 10, "start", "bold", "#CC5B83")
    ratio = exp_ps / mma_ps
    T(640, yy + 20, f"exp / MMA = {ratio * 100:.0f}%", 12, "start", "bold", RED if ratio > 0.8 else GREEN)
T(820, by + 40, "FP8 下 exp 和矩阵乘一样慢", 11.5, "start", "bold", RED)
T(820, by + 60, "→ FA3 把 exp 与 MMA 乒乓重叠", 11, color=MUTED)
T(820, by + 78, "→ FA4 用 FMA 多项式近似 exp", 11, color=MUTED)
T(820, by + 96, "→ M4 把 head_dim 加到 256 摊薄", 11, color=MUTED)
T(820, by + 114, "（再大反向片上 buffer 放不下）", 10.5, color=MUTED)
T(60, by + 152, "估算：SFU 按每 SM 每周期 16 次 × 132 SM × 1.98 GHz ≈ 4.2 T exp/s；MMA 用稠密峰值。只比相对大小", 10, color=MUTED)
y = y0 + H2 + 20

# ================= ③ FlashAttention =================
H3 = 784
y0 = y
y = f.section(y, H3, "③ FlashAttention：分数只在片上存一小块，HBM 流量 132 → 4 MiB；之后每代都在让 Tensor Core 少等",
              "SYS.3.1 · SYS.3.2 · SYS.3.8")
N, d = 4096, 128
MiB = 2 ** 20
s_bytes = N * N * 2
qkvo = 4 * N * d * 2
naive = 4 * s_bytes + qkvo
T(60, y + 6, f"一个头：N = {N:,}、d = {d}、BF16", 12.5, weight="bold")
# 朴素
T(60, y + 30, "朴素：S、P 整块写回 HBM 再读回", 12, weight="bold", color=RED)
f.hw(60, y + 42, 500, 190, "hbm", "HBM", "")
f.matrix(150, y + 88, N, d, "attn", "Q", size=(16, 110))
f.grid(196, y + 88, 110, 110, "attn", 8, 8)
T(251, y + 148, "S = QKᵀ", 12, "middle", "bold")
T(251, y + 212, f"{N:,} × {N:,} = {s_bytes / MiB:.0f} MiB", 10, "middle", color=MUTED)
f.grid(330, y + 88, 110, 110, "emb", 8, 8)
T(385, y + 148, "P = softmax", 12, "middle", "bold")
T(385, y + 212, f"又 {s_bytes / MiB:.0f} MiB", 10, "middle", color=MUTED)
f.matrix(470, y + 88, N, d, "attn", "O", left="", size=(16, 110))
f.arrow(168, y + 143, 194, y + 143)
f.arrow(308, y + 143, 328, y + 143)
f.arrow(442, y + 143, 468, y + 143)
T(310, y + 80, "S 写 + 读、P 写 + 读 = 4 × 32 MiB", 10.5, "middle", "bold", RED)
# FA
FX = 600
T(FX, y + 30, "FlashAttention：Q 块常驻 SRAM，K/V 一块块流过", 12, weight="bold", color=GREEN)
f.hw(FX, y + 42, 548, 190, "sram", "SRAM（一个 SM）", "")
f.rect(FX + 40, y + 80, 20, 40, *KIND["attn"], 1.2)
T(FX + 50, y + 135, "Q_{i}", 10.5, "middle", "bold")
T(FX + 50, y + 148, "128 行", 9, "middle", color=MUTED)
for j in range(6):
    xx = FX + 92 + j * 26
    f.rect(xx, y + 80, 20, 18, *KIND["ffn"], 1)
    f.rect(xx, y + 102, 20, 18, *KIND["norm"], 1)
T(FX + 92 + 3 * 26, y + 136, "K_{j}、V_{j}：32 块依次流入", 10, "middle", color=MUTED)
f.grid(FX + 260, y + 76, 40, 40, "attn", 4, 4)
T(FX + 280, y + 130, "S_{ij} 32 KiB", 9.5, "middle", "bold")
T(FX + 280, y + 143, "用完即丢", 9, "middle", color=GREEN)
f.arrow(FX + 248, y + 96, FX + 258, y + 96)
f.arrow(FX + 302, y + 96, FX + 340, y + 96)
f.rect(FX + 344, y + 76, 20, 40, *KIND["emb"], 1.2)
T(FX + 354, y + 130, "O_{i}", 10.5, "middle", "bold")
for k, nm in enumerate(["m（行最大值）", "ℓ（归一化和）"]):
    f.rect(FX + 380, y + 76 + k * 24, 12, 18, *KIND["idx"], 1)
    T(FX + 398, y + 89 + k * 24, nm, 10, "start", "bold", GREEN)
T(FX + 274, y + 175, "HBM 只读 Q、K、V 一次、写 O 一次", 10.5, "middle", "bold", GREEN)
T(FX + 274, y + 193, "反向不存 P：用存下的 m、ℓ 重算", 10, "middle", color=MUTED)
# 流量柱
gy = y + 248
T(60, gy + 4, "一个头的 HBM 流量", 11.5, weight="bold")
for k, (nm, v, col) in enumerate([("朴素", naive / MiB, RED), ("FlashAttention", qkvo / MiB, GREEN)]):
    T(250, gy + 26 + k * 24, nm, 11, "end", "bold")
    f.rect(258, gy + 14 + k * 24, v / (naive / MiB) * 380, 16, col, "none", 0, 3)
    T(264 + v / (naive / MiB) * 380, gy + 27 + k * 24, f"{v:.0f} MiB", 11, "start", "bold", col)
T(720, gy + 26, f"省的是 IO 不是 FLOP：{naive / qkvo:.0f}× 少搬", 12, "start", "bold", GREEN)
T(720, gy + 46, "显存 O(N²) → O(N)；GPT-2 端到端约 3×", 11, "start", color=MUTED)
# 在线 softmax 玩具
ty = gy + 84
dashed_h(ty - 12)
T(60, ty + 6, "在线 softmax（一行 query，两块 key，每块 3 个分数；V 取 1、2、3 | 4、5、6；玩具数）", 12.5, weight="bold")
s1, s2 = [1, 3, 2], [5, 0, 4]
v1, v2 = [1, 2, 3], [4, 5, 6]
m1 = max(s1)
l1 = sum(math.exp(s - m1) for s in s1)
o1 = sum(math.exp(s - m1) * v for s, v in zip(s1, v1))
m2 = max(m1, max(s2))
sc_ = math.exp(m1 - m2)
l2 = l1 * sc_ + sum(math.exp(s - m2) for s in s2)
o2 = o1 * sc_ + sum(math.exp(s - m2) * v for s, v in zip(s2, v2))
final = o2 / l2
ry = ty + 26
T(170, ry + 15, "按位置顺序", 11.5, "end", "bold", RED)
f.vec(180, ry, s1, kind="ffn", cell=24)
T(260, ry + 15, f"m={m1} ℓ={l1:.2f}", 10.5, "start", "bold")
f.vec(360, ry, s2, kind="ffn", cell=24, hot={0})
T(440, ry + 15, f"m: {m1} → {m2}", 10.5, "start", "bold", RED)
T(530, ry + 15, f"旧 ℓ、O 全乘 e^{{{m1}-{m2}}} = {sc_:.3f}", 11, "start", "bold", RED)
T(760, ry + 15, f"→ O = {final:.3f}", 12, "start", "bold")
ry2 = ry + 40
m0 = max(s2)
ls = sum(math.exp(s - m0) for s in s2 + s1)
os_ = sum(math.exp(s - m0) * v for s, v in zip(s2 + s1, v2 + v1))
T(170, ry2 + 15, "推测式（TopK 降序）", 11.5, "end", "bold", GREEN)
f.vec(180, ry2, s2, kind="ffn", cell=24, hot={0})
T(260, ry2 + 15, f"m₀={m0}", 10.5, "start", "bold", GREEN)
f.vec(360, ry2, s1, kind="ffn", cell=24)
T(440, ry2 + 15, "都 < m₀", 10.5, "start", "bold", GREEN)
T(530, ry2 + 15, "不更新 m、不 rescale，直接累加", 11, "start", "bold", GREEN)
T(760, ry2 + 15, f"→ O = {os_ / ls:.3f}（相同）", 12, "start", "bold", GREEN)
T(930, ry + 15, "softmax 对参考值 m 不变", 10.5, color=MUTED)
T(930, ry2 + 15, "decode 约 +10%；违例就回退", 10.5, "start", "bold", GREEN)
# FA 代际：同一时间轴
cy = ry2 + 44
dashed_h(cy - 8)
T(60, cy + 10, "FA1 → FA4 同一时间轴：同样处理 3 个 K/V 块，各单元什么时候在忙（单位时间为示意）", 12, weight="bold")
LANES = [("搬运", "#9AA3B2"), ("Tensor Core", BLUE), ("SFU exp", ORANGE), ("FMA 多项式", PURPLE)]


def sched(g, e, serial, split=False, orew=False):
    ops = []
    for j in range(3):
        ops.append((f"L{j}", 0, 1.0, ()))
    order = []
    for j in range(3):
        order += [f"S{j}", f"E{j}", f"P{j}"]
        if orew:
            order.append(f"W{j}")
    if not serial:
        order = ["S0", "S1", "E0", "P0", "S2", "E1", "P1", "E2", "P2"]
    spec = {}
    for j in range(3):
        spec[f"L{j}"] = (0, 1.0, ())
        spec[f"S{j}"] = (1, g, (f"L{j}",))
        spec[f"E{j}"] = (2, e / 2 if split else e, (f"S{j}",))
        spec[f"P{j}"] = (1, g, (f"E{j}",) + ((f"F{j}",) if split else ()))
        spec[f"F{j}"] = (3, e / 2, (f"S{j}",))
        spec[f"W{j}"] = (0, 1.0, (f"P{j}",))
    if split:
        order = [o for x in order for o in ([x, "F" + x[1]] if x[0] == "E" else [x])]
    if serial:
        seq = []
        for j in range(3):
            seq += [f"L{j}", f"S{j}", f"E{j}", f"P{j}"] + ([f"W{j}"] if orew else [])
        order = seq
    else:
        order = ["L0", "L1", "L2"] + order
    lane_free, fin, out, prev = [0.0] * 4, {}, [], 0.0
    for o in order:
        ln, d, deps = spec[o]
        st = max([lane_free[ln]] + [fin[x] for x in deps if x in fin] + ([prev] if serial else []))
        fin[o] = st + d
        lane_free[ln] = st + d
        prev = st + d
        out.append((ln, st, d, o[0]))
    span = max(fin.values())
    tc = sum(d for ln, _, d, _ in out if ln == 1)
    return out, span, tc / span


rows_fa = [("FA1", "外循环 KV，O 每轮写回 HBM", sched(2, 1.5, True, orew=True), "GPT-2 端到端约 3×"),
           ("FA2", "外循环改 Q 块，少非矩阵运算", sched(2, 1.2, True), "A100 50–73% 峰值，约 2×"),
           ("FA3 BF16", "生产者 warp TMA + 两组乒乓", sched(2, 1.5, False), "H100 约 740 TFLOPS（75%）"),
           ("FA3 FP8", "GEMM 快一倍，exp 不变", sched(1, 1.5, False), "约 1.2 PFLOPS，但 exp 成瓶颈"),
           ("FA4", "exp 一半交给 FMA 多项式", sched(1, 1.5, False, split=True), "TMEM + 2-CTA，跟上 Blackwell")]
UX, US = 330, 24.0
for k, (nm, why, (ops, span, util), eff) in enumerate(rows_fa):
    ry_ = cy + 26 + k * 44
    T(60, ry_ + 14, nm, 11.5, weight="bold", color=[GRAY, BLUE, GREEN, ORANGE, PURPLE][k])
    T(60, ry_ + 30, why, 9.5, color=MUTED)
    nl = 4 if k == 4 else 3
    for li in range(nl):
        f.rect(UX, ry_ + li * 10, span * US, 9, "#F6F7F9", "none", 0, 0)
    for ln, st, d, kind in ops:
        if ln >= nl:
            continue
        col = "#C3C9D3" if kind == "L" else (RED if kind == "W" else LANES[ln][1])
        f.rect(UX + st * US + 0.5, ry_ + ln * 10, d * US - 1, 9, col, "none", 0, 1, op=0.9)
    T(UX + span * US + 8, ry_ + 14, f"{span:.1f} 单位 · TC 泳道占用 {util * 100:.0f}%", 10.5, "start", "bold", INK)
    T(UX + span * US + 8, ry_ + 30, eff, 10, color=GREEN if k != 3 else RED)
lx = UX
for li, (nm, col) in enumerate(LANES + [("O 写回 HBM", RED)]):
    f.rect(lx, cy + 250, 12, 9, col if li else "#C3C9D3", "none", 0, 1)
    T(lx + 16, cy + 259, nm, 10, color=MUTED)
    lx += 110
T(60, cy + 259, "每行 3–4 条泳道：", 10, color=MUTED)
T(60, cy + 280, "占用率为示意排程（不含同步开销），绿字为实测；FP8 后 exp 泳道排满，FA4 分给 FMA 追回", 10, color=MUTED)
y = y0 + H3 + 20

# ================= ④ 融合与发射 =================
H4 = 495
y0 = y
y = f.section(y, H4, "④ 融合：中间张量不落 HBM（融合 CE 4.98 GB → 0.62 GB），kernel 之间不留缝（136 个 kernel 一条链）",
              "SYS.2.5 · SYS.2.6 · SYS.2.7 · SYS.1.3")
V, Ntok = 151_936, 4096
GB = 1e9
full = Ntok * V * 4 * 2 / GB
chunk = 512
part = chunk * V * 4 * 2 / GB
T(60, y + 6, f"lm_head + 交叉熵：{Ntok:,} token × 词表 {V:,}，FP32 logits 与它的梯度", 12.5, weight="bold")
T(60, y + 28, "未融合", 11.5, weight="bold", color=RED)
f.rect(60, y + 36, 64, 22, *KIND["ffn"], 1.2)
T(92, y + 51, "h", 11, "middle", "bold")
f.arrow(126, y + 47, 150, y + 47)
f.rect(152, y + 36, 360, 22, "#FDE2E1", RED, 1.2)
T(332, y + 51, f"logits + grad：{Ntok:,} × {V:,} × 4 B × 2 = {full:.2f} GB", 10.5, "middle", "bold", RED)
f.arrow(514, y + 47, 536, y + 47)
T(540, y + 51, "loss", 11, weight="bold")
T(60, y + 86, f"Chunked / Fused Linear CE（示意 chunk = {chunk}）", 11.5, weight="bold", color=GREEN)
for c in range(8):
    alive = c == 2
    f.rect(152 + c * 45, y + 94, 42, 22, "#DFF3E4" if alive else "#F6F7F9", GREEN if alive else "#C3C9D3", 1.2 if alive else 0.8,
           dash=not alive and c > 2)
    T(152 + c * 45 + 21, y + 109, "算→丢" if alive else ("已丢" if c < 2 else "待算"), 9.5, "middle", "bold" if alive else "normal",
      GREEN if alive else MUTED)
f.rect(60, y + 94, 64, 22, *KIND["ffn"], 1.2)
T(92, y + 109, "h", 11, "middle", "bold")
f.arrow(126, y + 105, 150, y + 105, GREEN)
T(520, y + 109, f"同时只活 1 块：{part:.2f} GB", 11, "start", "bold", GREEN)
T(60, y + 140, "Cut CE：只在 SRAM 里算正确 token 的 logit 与 log-sum-exp → 内存近乎常数", 11, color=MUTED)
for k, (nm, v, col) in enumerate([("未融合", full, RED), ("Chunked", part, GREEN), ("Cut CE", 0.02, GREEN)]):
    T(800, y + 26 + k * 26, nm, 11, "end", "bold")
    f.rect(808, y + 14 + k * 26, max(v / full * 260, 2), 16, col, "none", 0, 3)
    T(814 + max(v / full * 260, 2), y + 27 + k * 26, f"{v:.2f} GB" if k < 2 else "≈ 常数", 10.5, "start", "bold", col)
T(808, y + 104, "Liger 实测：课内 1,024 token 峰值 ↓ 8×，loss 误差 1e-6", 10.5, color=DARK)
T(808, y + 122, "生产 8K 上下文省近 18 GB，吞吐约 +20%", 10.5, color=DARK)
# 时间线
ty = y + 168
dashed_h(ty - 10)
T(60, ty + 8, "解码一步的 profiler 时间线（示意长度）：灰 = CPU 发射，彩色 = GPU kernel，红色竖条 = 空隙", 12.5, weight="bold")
TX0 = 230
lanes = [("eager 逐算子", "每个 kernel 都等 CPU 发射：等宽空隙 = launch-bound", RED),
         ("CUDA Graph", "一次发射整图回放；kernel 边界仍有小气泡", ORANGE),
         ("持久化 megakernel", "每层 attention / MoE 两个常驻 kernel，PDL 让下一个提前启动", GREEN)]
kcols = [ORANGE, BLUE, GREEN, PURPLE]
totals = []
for li, (nm, note, col) in enumerate(lanes):
    yy = ty + 30 + li * 72
    T(TX0 - 10, yy + 22, nm, 11.5, "end", "bold", col)
    f.rect(TX0, yy, 700, 14, "#F6F7F9", "#E3E6EB", 0.6)
    f.rect(TX0, yy + 18, 700, 16, "#FFFFFF", "#E3E6EB", 0.6)
    T(TX0 - 10, yy + 10, "CPU", 9, "end", color=MUTED)
    x = TX0
    if li == 0:
        for k in range(10):
            f.rect(x, yy + 2, 30, 10, GRAY, "none", 0, 2)
            f.rect(x + 30, yy + 20, 28, 12, kcols[k % 4], "none", 0, 2, op=0.85)
            f.rect(x + 58, yy + 20, 10, 12, "#FDE2E1", RED, 0.6)
            x += 68
    elif li == 1:
        f.rect(x, yy + 2, 30, 10, GRAY, "none", 0, 2)
        x += 30
        for k in range(10):
            f.rect(x, yy + 20, 28, 12, kcols[k % 4], "none", 0, 2, op=0.85)
            f.rect(x + 28, yy + 20, 4, 12, "#FDE2E1", RED, 0.6)
            x += 32
    else:
        f.rect(x, yy + 2, 30, 10, GRAY, "none", 0, 2)
        x += 30
        for k in range(10):
            f.rect(x - (3 if k else 0), yy + 20 + (k % 2) * 0, 29, 12, kcols[k % 4], "#FFFFFF", 0.6, 2, op=0.85)
            x += 26
    T(TX0 + 4, yy + 50, note, 10.5, color=col)
    totals.append(x - TX0)
T(950, ty + 50, "同样 10 个 kernel", 11, "start", "bold")
T(950, ty + 68, f"eager {totals[0]:.0f} → Graph {totals[1]:.0f} → {totals[2]:.0f}", 11, "start", "bold", GREEN)
T(950, ty + 86, "（示意宽度）", 10, color=MUTED)
T(950, ty + 120, "M4 Fast MegaEngine：", 11, "start", "bold", DARK)
T(950, ty + 138, "68 层 × 2 = 136 个 kernel 成链", 10.5, color=DARK)
T(950, ty + 156, "一步回放 2 张执行图，无 host 工作", 10.5, color=DARK)
T(950, ty + 174, "DSpark EAL=5：单请求 >835 tok/s", 10.5, color=DARK)
T(950, ty + 192, "32 并发 4,550 tok/s，长尾 −60%", 10.5, color=DARK)
T(60, ty + 252, "torch.compile 自动做前两步：", 11.5, weight="bold")
f.chain(250, ty + 238, ["Dynamo 抓图", "AOTAutograd 前反向", "Inductor 融合出 Triton", "CUDA Graph 回放"], BLUE, gap=18, size=10.5)
T(1012, ty + 252, "✗ graph break 把图切碎", 10.5, "start", "bold", RED)
y = y0 + H4 + 20

# ================= ⑤ CUDA 编程要点与 DSL =================
H5 = 455
y0 = y
y = f.section(y, H5, "⑤ 写 kernel：warp 读连续 128 B 才是 1 次事务，32 个 bank 错开才不串行；DSL 把这些细节按 tile 封装",
              "SYS.2.1 · SYS.2.2 · SYS.2.3 · SYS.2.4")
# 合并访存
T(60, y + 6, "合并访存：一个 warp 的 32 线程各读 4 B", 12, weight="bold")
for row, (nm, stride, col, n) in enumerate([("连续", 1, GREEN, 1), ("跨步 32", 32, RED, 32)]):
    yy = y + 24 + row * 82
    T(60, yy + 12, nm, 11, "start", "bold", col)
    for t in range(32):
        f.rect(120 + t * 9, yy, 7, 10, "#DFF3E4", GREEN, 0.4)
        if stride == 1:
            f.line(120 + t * 9 + 3.5, yy + 10, 120 + t * 9 + 3.5, yy + 34, col, 0.5)
        else:
            f.line(120 + t * 9 + 3.5, yy + 10, 120 + t * 9 + 3.5, yy + 34, col, 0.5)
            f.rect(120 + t * 9, yy + 34, 7, 12, "#FDE2E1", RED, 0.8)
    if stride == 1:
        f.rect(120, yy + 34, 288, 12, "#B7E1C2", GREEN, 1.2)
        T(264, yy + 58, "地址连续：32 × 4 B = 1 段 128 B", 10, "middle", color=MUTED)
    else:
        T(264, yy + 58, "地址隔 128 B：每个线程落在不同的 128 B 段", 10, "middle", color=MUTED)
    T(420, yy + 30, f"{n} 次内存事务", 12, "start", "bold", col)
# bank conflict
BX0 = 560
T(BX0, y + 6, "共享内存 32 个 bank：读 32×32 FP32 块的一列", 12, weight="bold")
for row, (nm, pad, col) in enumerate([("行宽 32", 0, RED), ("行宽 33（padding +1）", 1, GREEN)]):
    yy = y + 24 + row * 82
    T(BX0, yy + 12, nm, 11, "start", "bold", col)
    for b in range(32):
        f.rect(BX0 + b * 9, yy + 20, 8, 22, "#F6F7F9", "#C3C9D3", 0.4)
    for t in range(32):
        bank = (t * (32 + pad)) % 32
        f.rect(BX0 + bank * 9, yy + 20 + (t * 0.68 if pad == 0 else 0), 8, 22 if pad else 1.5, col, "none", 0, 0, op=0.6 if pad else 0.9)
    if pad == 0:
        T(BX0 + 14, yy + 56, "↑ 32 个线程都排在 bank 0", 10, "start", "bold", RED)
    T(BX0 + 300, yy + 36, "32 路冲突：串行 32 次" if pad == 0 else "32 个 bank 各 1 次", 11.5, "start", "bold", col)
T(BX0, y + 182, "列元素 i 落在 bank (i × 行宽) mod 32", 10, color=MUTED)
# shuffle
T(60, y + 200, "warp shuffle 归约：8 个 lane 求和（示意），3 步 xor 4/2/1，不用共享内存与 __syncthreads", 11.5, weight="bold")
vals = [3, 1, 4, 1, 5, 9, 2, 6]
cur = vals[:]
for step, off in enumerate([4, 2, 1]):
    xx = 60 + step * 150
    f.vec(xx, y + 216, cur, kind="idx", cell=16)
    cur = [cur[i] + cur[i ^ off] for i in range(8)]
    f.arrow(xx + 130, y + 224, xx + 146, y + 224, GREEN, 1.1)
    T(xx + 64, y + 248, f"xor {off}", 9.5, "middle", color=MUTED)
f.vec(510, y + 216, cur, kind="idx", cell=16, hot=set(range(8)))
T(650, y + 229, f"每个 lane 都拿到总和 {cur[0]}", 10.5, "start", "bold", GREEN)
# DSL 光谱
dy = y + 272
dashed_h(dy - 8)
T(60, dy + 12, "同一个 tile 用哪层抽象写：越往右越贴硬件、代码越多", 12, weight="bold")
f.line(80, dy + 50, 930, dy + 50, GRAY, 1.4)
f.arrow(920, dy + 50, 950, dy + 50, GRAY, 1.4)
stops = [(130, "CUDA C", "为每个线程写", "#64748B"), (330, "Triton", "每个 program 一个 tile + autotune BLOCK", BLUE),
         (590, "ThunderKittens / TileLang", "16×16 tile 原语、几十行近 FA3", GREEN),
         (820, "CUTLASS / CuTe-DSL", "Layout = (Shape, Stride) 代数", PURPLE)]
for x, nm, sub, col in stops:
    f.dot(x, dy + 50, 6, col, col)
    T(x, dy + 38, nm, 11.5, "middle", "bold", col)
    T(x, dy + 70, sub, 10, "middle", color=MUTED)
lx = 990
for i in range(4):
    for j in range(8):
        f.rect(lx + j * 18, dy + 30 + i * 14, 17, 13, "#ECE6FA", PURPLE, 0.4)
        T(lx + j * 18 + 8.5, dy + 40 + i * 14, f"{8 * i + j}", 8.5, "middle", color=PURPLE)
T(lx + 72, dy + 102, "(4,8):(8,1)：(i, j) → 8i + j", 10, "middle", "bold", PURPLE)
T(330, dy + 88, "Liger / Unsloth / Inductor 都产 Triton", 9.5, "middle", color=MUTED)
T(590, dy + 88, "FlashMLA 有 TileLang 版", 9.5, "middle", color=MUTED)
T(820, dy + 88, "FA3、MSA 开源内核（SM100）", 9.5, "middle", color=MUTED)
y = y0 + H5 + 20

# ================= ⑥ 块稀疏注意力 kernel =================
H6 = 820
y0 = y
y = f.section(y, H6, "⑥ 稀疏注意力：65,536 块里挑 TopK，128 个头共用一份块拼成大 tile；反向选 Q-outer 少读 8×",
              "SYS.3.3 · SYS.3.4 · SYS.3.5 · SYS.3.6 · SYS.3.7")
T(60, y + 6, "1M 上下文 ÷ B_{k} = 16 token = 65,536 个候选块（画 48 个）", 12, weight="bold")
import random
rng = random.Random(4)
sc_v = [rng.random() * 0.8 for _ in range(48)]
hot = {5, 17, 30, 41}
for h_ in hot:
    sc_v[h_] = 1.6 + rng.random() * 0.3
f.cells(60, y + 18, sc_v, cw=10, ch=18, color=(62, 154, 92), hot=hot)
T(60, y + 52, "索引器分数 → 选 Top-k（示意 4 块）", 10, color=MUTED)
# 32 位 key
kx = 620
T(kx, y + 6, "打包 key：一次 32 位整数比较同时带出分数和块 ID", 12, weight="bold")
f.rect(kx, y + 18, 220, 24, "#FDEBD3", ORANGE, 1.2)
T(kx + 110, y + 35, "16 位保序分数（FP16 位变换）", 10.5, "middle", "bold", DARK)
f.rect(kx + 220, y + 18, 220, 24, "#DCEBFA", BLUE, 1.2)
T(kx + 330, y + 35, "16 位块 ID：0 … 65,535", 10.5, "middle", "bold", BLUE)
T(kx, y + 58, "65,536 = 2¹⁶，ID 正好 16 位；subgroup 归约选 TopK", 10, color=MUTED)
# 打包 + gather
gy = y + 80
dashed_h(gy - 6)
T(60, gy + 12, "前向：G = 128 个 query 头当作 128 行，同一批选中块 gather 成一个大 tile，一次 MMA", 12, weight="bold")
f.matrix(110, gy + 34, 128, 256, "attn", "Q", left="128 头", bottom="", size=(60, 96))
T(140, gy + 22, "d = 256", 9.5, "middle", color=MUTED)
T(190, gy + 86, "×", 16, "middle", "bold")
for k, h_ in enumerate(sorted(hot)):
    f.rect(212 + k * 34, gy + 34, 30, 96, "#FDEBD3", ORANGE, 1.2)
    T(212 + k * 34 + 15, gy + 86, f"#{h_}", 9.5, "middle", "bold", DARK)
T(278, gy + 146, "4 块 × 16 token = 64 列 Kᵀ（逻辑块小，计算 tile 大）", 10, "middle", color=MUTED)
T(360, gy + 86, "=", 16, "middle", "bold")
f.grid(380, gy + 34, 96, 96, "attn", 8, 4)
T(428, gy + 86, "S 128×64", 10.5, "middle", "bold")
T(500, gy + 62, "一份 KV 被 128 行复用", 11, "start", "bold", GREEN)
T(500, gy + 80, "GQA G=8 只够 8 行，凑不满", 10.5, color=RED)
T(500, gy + 96, "MMA 最小 M = 64", 10.5, color=RED)
# 页对齐
px = 780
T(px, gy + 40, "一块 KV：16 token × 256 维 × 1 B", 11, weight="bold")
for i in range(16):
    f.rect(px + i * 16, gy + 50, 14, 22, "#FDEBD3", ORANGE, 0.5)
T(px + 128, gy + 88, "= 4 KiB = 恰好 1 个 SSD 页", 11.5, "middle", "bold", GREEN)
T(px + 128, gy + 106, "KV 下沉 SSD 时零读放大", 10, "middle", color=MUTED)
# 反向
by = gy + 168
dashed_h(by - 6)
T(60, by + 12, "反向：要同时得到 dQ、dK、dV，外循环放谁？", 12, weight="bold")
G_, Bk = 128, 16
for k, (nm, v, col, note) in enumerate([("KV-outer（FA2 稠密做法）", G_ / Bk, RED, "每个 KV 块去找所有选中它的 query，Q 侧被重复读"),
                                        ("Q-outer（M4）", 1, GREEN, "Q、dO 常驻，dQ 片上累加；只重复读 KV")]):
    yy = by + 26 + k * 30
    T(280, yy + 13, nm, 11, "end", "bold", col)
    f.rect(290, yy, v / 8 * 220, 18, col, "none", 0, 3)
    T(296 + v / 8 * 220, yy + 13, f"读量 {v:g}×", 11, "start", "bold", col)
    T(580, yy + 13, note, 10, color=MUTED)
T(60, by + 100, f"读放大比 = G / B_{{k}} = {G_} / {Bk} = {G_ // Bk}", 11.5, "start", "bold", DARK)
ax = 420
T(ax, by + 100, "原子写：K = V 共用一份张量，dK、dV 先片上合并", 11.5, "start", "bold")
f.rect(ax, by + 110, 120, 14, "#FDE2E1", RED, 1)
f.rect(ax + 120, by + 110, 120, 14, "#FDE2E1", RED, 1)
T(ax + 250, by + 121, "dK + dV 各原子写 (d_{k}+d_{v})", 10, "start", color=RED)
f.rect(ax, by + 130, 120, 14, "#DFF3E4", GREEN, 1)
T(ax + 250, by + 141, "合并后只写 d_{k}：原子流量 ×1/2", 10, "start", "bold", GREEN)
# 四负载
qy = by + 158
dashed_h(qy - 6)
T(60, qy + 12, "MSA2 相对 MSA 的四种负载吞吐：瓶颈各不同", 12, weight="bold")
wl = [("BF16 前向", 3.98, "算力"), ("BF16 反向", 1.54, "原子 + 分散写"), ("FP8 prefill", 4.48, "低精度 MMA"), ("FP8 decode", 8.00, "带宽")]
base = qy + 100
for k, (nm, v, bn) in enumerate(wl):
    xx = 120 + k * 260
    col = GREEN if v > 2 else ORANGE
    f.rect(xx, base - v * 9, 44, v * 9, col, "none", 0, 3)
    T(xx + 22, base - v * 9 - 5, f"{v:.2f}×", 11.5, "middle", "bold", col)
    T(xx + 56, base - 26, nm, 11.5, "start", "bold")
    T(xx + 56, base - 10, f"瓶颈：{bn}", 10, color=MUTED)
f.line(100, base, 1120, base, GRAY, 0.8)
# 四种选块方式：同一串 KV 块
sy = base + 40
dashed_h(sy - 14)
T(60, sy + 4, "同一串 16 个 KV 块、同一批 16 个 query 头：四种稀疏方案各读哪些块（选块示意）", 12, weight="bold")
rng2 = random.Random(9)
schemes = [("MoBA 每头路由", "每头各选 4 块", [sorted(rng2.sample(range(16), 4)) for _ in range(16)], 1, RED),
           ("NSA 组内共享", "GQA 8 头一组共选", [[1, 5, 9, 12]] * 8 + [[3, 5, 10, 14]] * 8, 8, ORANGE),
           ("DSA token 级", "indexer 挑散 token", None, 1, PURPLE),
           ("MSA2 G=128", "128 头共用一批块", [[2, 6, 11, 13]] * 16, 128, GREEN)]
SX, CWb = 330, 26
for k, (nm, how, sel, reuse, col) in enumerate(schemes):
    yy = sy + 20 + k * 40
    T(60, yy + 14, nm, 11.5, weight="bold", color=col)
    T(60, yy + 29, how, 9.5, color=MUTED)
    cnt = [0] * 16
    if sel:
        for s_ in sel:
            for b in s_:
                cnt[b] += 1
    for b in range(16):
        f.rect(SX + b * CWb, yy + 4, CWb - 3, 24, "#F6F7F9", "#D5DAE1", 0.6, 2)
        if sel and cnt[b]:
            f.rect(SX + b * CWb, yy + 4, CWb - 3, 24, col, "none", 0, 2, op=0.25 + 0.75 * cnt[b] / 16)
    if sel is None:
        for t in rng2.sample(range(16 * 16), 40):
            xx = SX + (t // 16) * CWb + (t % 16) * (CWb - 3) / 16
            f.line(xx, yy + 6, xx, yy + 26, col, 1.2)
    uniq = sum(1 for c in cnt if c) if sel else 16
    T(SX + 16 * CWb + 12, yy + 14, f"触到 {uniq} 块" if sel else "40 个散 token：头间共享，但逐 token gather", 10.5, weight="bold", color=col)
    T(SX + 16 * CWb + 12, yy + 29, f"每块被 {reuse} 行复用 → MMA M = {reuse}" if reuse > 1 else
      ("访存不规则，块级 tile 难对齐" if sel is None else "每头单独读，M 太小凑不满 MMA（Hopper M ≥ 64）"),
      10, color=GREEN if reuse >= 64 else (ORANGE if sel is None else RED))
T(SX, sy + 186, "色深 = 读这个块的头数；强度 F/IO ≈ 2G(d_{k}+d_{v})/s_{KV}：复用行数 G 越大越靠近算力屋顶", 10, color=MUTED)
y = y0 + H6 + 20

# ================= ⑦ 功耗墙 =================
H7 = 432
y0 = y
y = f.section(y, H7, "⑦ 功耗墙：投影 GEMM 先把全卡频率拉低，下游 MSA2 / MoE 跟着慢；接受降频、省能耗，比锁频划算",
              "SYS.1.4 · SYS.1.5")
T(60, y + 6, "prefill 三层，每层 投影 GEMM → MSA2 → MoE（长度示意）；细线 = 全卡共享的频率", 12, weight="bold")
TX0 = 240
base_len = [62, 41.4, 45]
rows = [("原始", [62, 46, 50], 0.9, RED, "GEMM 撞功耗墙 → 频率被拉低，下游也在低频跑", False),
        ("投影换等时低功耗占位", [62, 41.4, 45], 1.0, GREEN, "未改动的下游快约 10%（证明是功耗外部性）", True),
        ("锁频 / 限 SM 躲降频", [124, 41.4, 45], 1.0, RED, "受约束 kernel 自身慢 60–150%（示意 +100%），得不偿失", False),
        ("降 E_op 调优（M4）", [58.5, 43.2, 46.8], 0.96, GREEN, "多层 prefill 时延近 −6%，一半以上来自下游", False)]
ref = 3 * sum(rows[0][1])
for r, (nm, lens, fq, col, note, ph_) in enumerate(rows):
    yy = y + 26 + r * 56
    T(TX0 - 10, yy + 20, nm, 11.5, "end", "bold", col)
    x = TX0
    fpts = [(x, yy + 2)]
    for L in range(3):
        for kk, (ln, kc) in enumerate(zip(lens, (ORANGE, BLUE, GREEN))):
            ww = ln * 0.62
            f.rect(x, yy + 10, ww, 16, "#E5E7EB" if (ph_ and kk == 0) else kc, "#FFFFFF", 0.8, 2, op=0.85)
            if ph_ and kk == 0:
                T(x + ww / 2, yy + 22, "占位", 9, "middle", color=MUTED)
            x += ww
            fy = yy + 2 + (1 - fq) * 60 if (L or kk) else yy + 2
            if r == 2:
                fy = yy + 2
            fpts.append((x, fy))
    f.path("M" + " L".join(f"{a_:.1f} {b_:.1f}" for a_, b_ in fpts), PURPLE, 1.2)
    tot = x - TX0
    pct = (3 * sum(lens) / ref - 1) * 100
    T(x + 8, yy + 22, "基准" if r == 0 else f"{pct:+.0f}%", 11, "start", "bold", col)
    T(TX0, yy + 42, note, 10, color=col)
for kk, (nm, kc) in enumerate((("投影 GEMM", ORANGE), ("MSA2", BLUE), ("MoE", GREEN))):
    f.rect(TX0 + 380 + kk * 100, y - 2, 12, 10, kc, "none", 0, 2)
    T(TX0 + 396 + kk * 100, y + 7, nm, 10)
f.line(TX0 + 680, y + 3, TX0 + 700, y + 3, PURPLE, 1.4)
T(TX0 + 706, y + 7, "频率", 10, color=PURPLE)
# 右：能耗曲线 + ABBA
ex0, ey0 = 880, y + 26
T(ex0, ey0, "P_{dyn} ∝ f^{κ} → E_{op} ∝ f^{κ−1}", 11.5, weight="bold", color=DARK)
kap = 2.5
pw, ph = 230, 110
f.line(ex0, ey0 + 20 + ph, ex0 + pw, ey0 + 20 + ph, GRAY)
f.line(ex0, ey0 + 20, ex0, ey0 + 20 + ph, GRAY)
pts = []
for i in range(41):
    fr = 0.6 + 0.4 * i / 40
    e = fr ** (kap - 1)
    pts.append(f"{ex0 + pw * (fr - 0.6) / 0.4:.1f},{ey0 + 20 + ph - ph * (e - 0.4) / 0.6:.1f}")
f.path("M" + " L".join(pts), ORANGE, 2)
for fr in (0.8, 1.0):
    e = fr ** (kap - 1)
    xx, yy = ex0 + pw * (fr - 0.6) / 0.4, ey0 + 20 + ph - ph * (e - 0.4) / 0.6
    f.dot(xx, yy, 4, ORANGE, ORANGE)
    T(xx - 6, yy - 8, f"f = {fr:g}：E_{{op}} = {e:.2f}", 10, "end", "bold", DARK)
T(ex0 + pw / 2, ey0 + ph + 36, "频率 f（相对）；κ = 2.5 示意（材料：κ > 2）", 9.5, "middle", color=MUTED)
T(ex0, ey0 + ph + 58, "降频 20% → 每次运算省 28% 能量", 11, "start", "bold", GREEN)
ab = y + 262
dashed_h(ab - 10, 48, 1152)
T(60, ab + 8, "评测怎么比：热与频率历史会漂移，AB 顺序把漂移算进差值，ABBA 交错抵掉", 12, weight="bold")
for r, (nm, seq, col, res) in enumerate([("AB", "AAAABBBB", RED, "B 都在后半段、卡更热 → 偏差大"), ("ABBA", "ABBAABBA", GREEN, "漂移两边各占一半 → A/A 偏差小")]):
    yy = ab + 22 + r * 30
    T(110, yy + 15, nm, 11.5, "end", "bold", col)
    for i, c in enumerate(seq):
        f.rect(120 + i * 36, yy + 2, 32, 16, "#FDEBD3" if c == "A" else "#DCEBFA", ORANGE if c == "A" else BLUE, 1, 3)
        T(136 + i * 36, yy + 14, c, 10.5, "middle", "bold")
    T(420, yy + 15, res, 11, "start", "bold", col)
for i in range(8):
    f.rect(120 + i * 36, ab + 86, 32, 6, f"rgba(217,45,32,{0.1 + i * 0.1:.2f})", "none")
T(410, ab + 93, "温度 / 频率历史随时间漂移 →", 9.5, "start", color=RED)
T(700, ab + 38, "整阶段 / 端到端评测，同时记录实测频率；", 11, color=MUTED)
T(700, ab + 56, "局部持平或略慢、但能让下游提频 → 采用", 11, "start", "bold", GREEN)
T(700, ab + 74, "通信在关键路径时主动降并发计算流利用率保频", 10.5, color=MUTED)
y = y0 + H7 + 20

y = lineage_panel(f, y, "SYS1", "⑧")
finish(f, y, "SYS1",
       "账本：H100 SXM 132 SM · HBM3 3.35 TB/s · L2 50 MB · SMEM 228 KB/SM · 算力 BF16 989、FP8 1,979 TFLOPS · 屋脊每字节 295 次运算 · "
       "G=8 → 16 FLOP/B，G=128 → 256 FLOP/B · SFU 4.2 T exp/s（估算）· 一头 N=4,096 朴素 132 MiB vs FA 4 MiB · "
       "CE 4.98 GB → 0.62 GB（chunk 512 示意）· 136 kernel/步 · 835 / 4,550 tok/s · 65,536 块、32 位 key、4 KiB 页 · "
       "FA 代际泳道为示意（FA2 50–73%、FA3 740 TFLOPS / FP8 1.2 PFLOPS 为实测）· 读放大 G/B_k = 8 · 3.98× / 1.54× / 4.48× / 8.00× · 占位下游 −10% · 锁频 +60–150% · E_op 调优 −6% · κ=2.5 示意")

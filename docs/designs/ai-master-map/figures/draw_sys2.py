"""SYS2：分布式训练（SYS.4–SYS.7）。
数字照抄 map.json；Ring 通信时间、ZeRO 每参数字节、CP 通信量按材料公式现算（带宽取理想值，标估算）；
PP 四种调度、因果 CP 负载、EP 复制、ViT LPT、ETTR 曲线都用 numpy / 小仿真器现算，图上标“本例算得 / 模拟 / 估算”。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
PAL = [BLUE, ORANGE, GREEN, PURPLE]
LIGHT = ["#DCEBFA", "#FDEBD3", "#DFF3E4", "#ECE6FA"]
f, y = start("SYS2", "贯穿例子：7B 模型（Ψ = 7B）在 2 节点 × 8 张 H100 上训练；流水、均衡、显存、容错用 M4 课程小算例的实测数")

y = graph_panel(
    f, y, "SYS2", "① 图谱：通信底座决定每种并行放哪；切完要切匀、省显存，万卡规模下再按 ETTR 分段压故障损失",
    lanes=[("通信底座", 0, 1), ("切模型：五种并行", 1, 2), ("切均匀：负载均衡", 2, 3), ("省显存 · 存状态", 3, 4),
           ("扛故障：压 ETTR 四段", 4, 5)],
    pos={"SYS.4.2": (0, 0), "SYS.4.1": (0, 1), "SYS.4.9": (0, 2), "SYS.4.10": (0, 4),
         "SYS.4.4": (1, 0), "SYS.4.3": (1, 1), "SYS.4.5": (1, 2), "SYS.4.7": (1, 3), "SYS.4.8": (1, 4), "SYS.4.6": (1, 5),
         "SYS.5.5": (2, 1), "SYS.5.1": (2, 2), "SYS.5.2": (2, 3), "SYS.5.4": (2, 4), "SYS.5.3": (2, 5),
         "SYS.6.1": (3, 0), "SYS.6.2": (3, 1), "SYS.7.6": (3, 2), "SYS.7.7": (3, 3), "SYS.7.8": (3, 4),
         "SYS.7.1": (4, 0), "SYS.7.2": (4, 1), "SYS.7.3": (4, 2), "SYS.7.4": (4, 3), "SYS.7.5": (4, 4)},
    edges=[("SYS.4.2", "SYS.4.4", "TP 放节点内", "use"), ("SYS.4.1", "SYS.4.3", "RS + AG 拆开用", "use"),
           ("SYS.4.1", "SYS.4.9", "融进 kernel", "evo"), ("SYS.4.5", "SYS.4.7", "掩盖 EP 通信", "use"),
           ("SYS.4.7", "SYS.4.8", "实时冗余专家", "solve"), ("SYS.5.4", "SYS.4.8", "按历史 → 按当下", "evo"),
           ("SYS.4.6", "SYS.5.3", "按计算量切", "evo"), ("SYS.4.5", "SYS.5.1", "ViT 撑大气泡", "cause"),
           ("SYS.5.1", "SYS.5.2", "ViT 三级均衡", "solve"), ("SYS.5.2", "SYS.5.5", "都按平方代价", "pair"),
           ("SYS.4.4", "SYS.6.1", "选择性重算", "use"), ("SYS.6.1", "SYS.6.2", "显存两面", "pair"),
           ("SYS.6.2", "SYS.7.6", "改走 /dev/shm", "cause"), ("SYS.7.1", "SYS.7.2", "压发现", "solve"),
           ("SYS.7.3", "SYS.7.4", "确定性佐证", "use"), ("SYS.7.2", "SYS.7.3", "遥测给证据", "use"),
           ("SYS.7.5", "SYS.7.8", "热备节点", "evo")],
    cols=5, rows=6, card_w=178, row_gap=62, ids="SYS.4–SYS.7 · 25 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col, halo=col != "#FFFFFF")


def poly(pts, col, sw=1.8, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def dashed_h(y_, x0=48, x1=1152):
    f.line(x0, y_, x1, y_, "#D5DAE1", 1, dash=True)


def dashed_v(x_, y0_, y1_):
    f.line(x_, y0_, x_, y1_, "#D5DAE1", 1, dash=True)


def hbar(x, y_, v, vmax, w, col, label, h=16):
    ww = max(v / vmax * w, 2)
    f.rect(x, y_, ww, h, col, "none", 0, 3)
    N(x + ww + 6, y_ + h - 3, label, col, 10.5, weight="bold")


def frame(x0, y0_, w, h):
    f.line(x0, y0_ + h, x0 + w, y0_ + h, GRAY)
    f.line(x0, y0_, x0, y0_ + h, GRAY)


# ================= ② 集合通信 + 拓扑 =================
H2 = 470
y0 = y
c = f.section(y, H2, "② 通信 = 四种原语：AllReduce = RS + AG；同样 24.5 GB，节点内 27 ms、跨节点 490 ms", "SYS.4.1 · SYS.4.2")
H(60, c + 6, "a. 4 张卡，每张卡的梯度切 4 段（颜色 = 段号，字母 = 来自哪张卡）")


def cardgrid(x, y_, cells, title, sub="", col=INK):
    H(x + 70, y_ - 6, title, col, 11.5, "middle")
    for g in range(4):
        N(x - 6, y_ + 16 + g * 24, f"卡{g}", MUTED, 9.5, "end")
        for cc in range(4):
            lab, k = cells[g][cc]
            if lab is None:
                f.rect(x + cc * 36, y_ + 4 + g * 24, 32, 18, "#FFFFFF", "#E3E6EB", 0.6, 3, dash=True)
                continue
            f.rect(x + cc * 36, y_ + 4 + g * 24, 32, 18, LIGHT[k], PAL[k], 1.2 if lab.startswith("Σ") else 0.8, 3)
            N(x + cc * 36 + 16, y_ + 17 + g * 24, lab, PAL[k], 10, "middle", "bold")
    if sub:
        N(x + 70, y_ + 118, sub, MUTED, 10, "middle")


gy = c + 40
names = "abcd"
before = [[(names[g] + str(k), k) for k in range(4)] for g in range(4)]
rs = [[("Σ" + str(k), k) if k == g else (None, k) for k in range(4)] for g in range(4)]
ag = [[("Σ" + str(k), k) for k in range(4)] for g in range(4)]
a2a = [[(names[k] + str(g), g) for k in range(4)] for g in range(4)]
cardgrid(80, gy, before, "原始：各卡各一份")
f.arrow(226, gy + 54, 258, gy + 54, INK, 1.4, "RS")
cardgrid(290, gy, rs, "ReduceScatter", "卡 g 只拿第 g 段的和")
f.arrow(436, gy + 54, 468, gy + 54, INK, 1.4, "AG")
cardgrid(500, gy, ag, "AllGather", "每卡都有完整的和")
N(360, gy + 140, "两步合起来 = AllReduce（DP 梯度同步）；ZeRO/FSDP 拆开用：AG 取参数、RS 分梯度", BLUE, 10.5, "middle", "bold")
dashed_v(680, gy - 20, gy + 150)
cardgrid(720, gy, before, "原始")
f.arrow(866, gy + 54, 898, gy + 54, INK, 1.4, "A2A")
cardgrid(930, gy, a2a, "All-to-All（EP）", "卡 g 收齐所有卡的第 g 段")
N(1000, gy + 140, "= 矩阵转置：token 发往专家所在卡", ORANGE, 10.5, "middle", "bold")
ty = gy + 166
dashed_h(ty - 6)
H(60, ty + 14, "b. Ring AllReduce 每卡发 2(p−1)/p · M：p = 8、M = 14 GB（7B BF16 梯度）→ 24.5 GB")
for n in range(2):
    nx = 70 + n * 330
    f.hw(nx, ty + 30, 280, 150, "hbm", f"节点 {n}", "")
    f.rect(nx + 20, ty + 66, 240, 20, "#ECE6FA", PURPLE, 1.2, 4)
    N(nx + 140, ty + 80, "NVSwitch：900 GB/s 全互联", PURPLE, 10, "middle", "bold")
    for g in range(8):
        f.rect(nx + 20 + g * 30, ty + 100, 26, 22, "#DCEBFA", BLUE, 1, 3)
        N(nx + 33 + g * 30, ty + 115, f"{g}", BLUE, 9.5, "middle", "bold")
        f.line(nx + 33 + g * 30, ty + 86, nx + 33 + g * 30, ty + 100, PURPLE, 0.8)
    N(nx + 140, ty + 146, "TP（每层都要通信）放这里", GREEN, 10, "middle", "bold")
    N(nx + 140, ty + 162, "同号卡接同一叶交换机（rail）", MUTED, 9.5, "middle")
f.pipe(352, ty + 112, 46, 6, GRAY)
N(375, ty + 100, "IB", GRAY, 10, "middle", "bold")
N(375, ty + 196, "IB 400 Gb/s ≈ 50 GB/s / 卡", GRAY, 10.5, "middle", "bold")
p_, M = 8, 14
vol = 2 * (p_ - 1) / p_ * M
TX = 860
H(TX - 120, ty + 50, "同步一次 7B 梯度（估算：理想带宽，不计延迟）", INK, 11)
for k, (nm, bw, col) in enumerate([("NVLink 900 GB/s", 900, GREEN), ("H800 NVLink 400", 400, ORANGE), ("IB 50 GB/s", 50, RED)]):
    t_ms = vol / bw * 1000
    N(TX, ty + 78 + k * 30, nm, INK, 10.5, "end", "bold")
    hbar(TX + 8, ty + 66 + k * 30, t_ms, 490, 230, col, f"{t_ms:.0f} ms")
N(TX - 120, ty + 172, "→ TP 放节点内；EP / PP / DP 跨节点；DeepSeek-V3 每 token 最多路由 4 个节点", MUTED, 10)
y = y0 + H2 + 20

# ================= ③ ZeRO 家族 + TP =================
H3 = 610
y0 = y
c = f.section(y, H3, "③ 切状态：ZeRO 每卡字节的地板 4 → 2 → 0 B，只有 ZeRO-3 通信 ×1.5；TP 切矩阵只放节点内",
              "SYS.4.3 · SYS.4.4 · SYS.4.9 · SYS.4.10")
H(60, c + 8, "a. 混合精度 Adam 每参数 16 B：参数 2 + 梯度 2 + 主权重与两动量 12；7B、N_{d} = 8 卡")
Psi, Nd = 7, 8
stages = [("DP（每卡全量）", 2 * Psi, 2 * Psi, 12 * Psi, DARK), ("ZeRO-1 切优化器", 2 * Psi, 2 * Psi, 12 * Psi / Nd, ORANGE),
          ("ZeRO-2 + 切梯度", 2 * Psi, 2 * Psi / Nd, 12 * Psi / Nd, GREEN), ("ZeRO-3 / FSDP + 切参数", 2 * Psi / Nd, 2 * Psi / Nd, 12 * Psi / Nd, BLUE)]
SX, SCL = 210, 2.6
for k, (nm, a, b, cc, col) in enumerate(stages):
    yy = c + 26 + k * 30
    N(SX - 8, yy + 14, nm, col, 11, "end", "bold")
    x = SX
    for v, cl in ((a, "#8A94A6"), (b, ORANGE), (cc, RED)):
        f.rect(x, yy, v * SCL, 18, cl, "#FFFFFF", 0.6, 2)
        x += v * SCL
    tot = a + b + cc
    N(x + 6, yy + 14, f"{tot:.1f} GB", RED if tot > 80 else GREEN, 11, weight="bold")
f.line(SX + 80 * SCL, c + 20, SX + 80 * SCL, c + 144, RED, 1.2, dash=True)
N(SX + 80 * SCL + 4, c + 22, "一张卡 80 GB", RED, 10, "start", "bold")
for k, (nm, col) in enumerate((("参数", "#8A94A6"), ("梯度", ORANGE), ("Adam 状态", RED))):
    f.rect(SX + k * 80, c + 148, 12, 10, col, "none", 0, 2)
    N(SX + 16 + k * 80, c + 157, nm, INK, 10)
H(60, c + 190, "b. 通信量（每步，单位 Ψ）：ZeRO-1/2 仍是 RS + AG，ZeRO-3 前向多一次 AG 取参数")
for k, (nm, v, col) in enumerate([("DP AllReduce", 2, DARK), ("ZeRO-1 / ZeRO-2", 2, GREEN), ("ZeRO-3 / FSDP", 3, BLUE)]):
    yy = c + 204 + k * 24
    N(SX - 8, yy + 13, nm, col, 10.5, "end", "bold")
    hbar(SX, yy, v, 3, 220, col, f"{v}Ψ" + ("（×1.5）" if v == 3 else ""))

# c. 每参数每卡字节 vs N_d（同一坐标）
PX0, PW, PY0, PH = 690, 400, c + 40, 210
H(640, c + 8, "c. 每参数每卡字节 vs 卡数：曲线的「地板」就是各家的本质差异")
lx = lambda n: PX0 + PW * math.log2(n) / 6  # noqa: E731
ly = lambda b: PY0 + PH - PH * (math.log2(b) + 2) / 6  # noqa: E731
frame(PX0, PY0, PW, PH)
for b in [0.25, 1, 2, 4, 16]:
    f.line(PX0, ly(b), PX0 + PW, ly(b), "#EEF0F3", 0.8)
    N(PX0 - 6, ly(b) + 4, f"{b:g} B", MUTED, 9.5, "end")
for n in [1, 2, 4, 8, 16, 32, 64]:
    N(lx(n), PY0 + PH + 14, f"{n}", MUTED, 9.5, "middle")
N(PX0 + PW, PY0 + PH + 30, "N_{d}（对数）", MUTED, 9.5, "end")
ns = np.logspace(0, 6, 60, base=2)
curves = [("DP", lambda n: 16 + 0 * n, DARK), ("ZeRO-1", lambda n: 4 + 12 / n, ORANGE), ("ZeRO-2", lambda n: 2 + 14 / n, GREEN),
          ("ZeRO-3", lambda n: 16 / n, BLUE)]
for nm, fn, col in curves:
    poly([(lx(n), ly(fn(n))) for n in ns], col, 2.4 if nm == "ZeRO-3" else 1.8)
N(PX0 + PW - 4, ly(16) - 6, "DP：恒 16 B", DARK, 10, "end", "bold")
N(PX0 + PW - 4, ly(4 + 12 / 64) - 6, "ZeRO-1 → 地板 4 B", ORANGE, 10, "end", "bold")
N(PX0 + PW - 4, ly(2 + 14 / 64) + 14, "ZeRO-2 → 地板 2 B", GREEN, 10, "end", "bold")
N(lx(2.2), ly(1.3), "ZeRO-3 = 16/N_{d} → 0", BLUE, 10, "start", "bold")
for b, lab in [(80 / 70, "70B 放进 80 GB 的线 1.14 B"), (80 / 7, "7B 放进 80 GB 的线 11.4 B")]:
    f.line(PX0, ly(b), PX0 + PW, ly(b), RED, 1, dash=True)
    N(PX0 + PW - 4, ly(b) + 13, lab, RED, 9.5, "end", "bold")
f.dot(lx(14), ly(16 / 14), 4, BLUE, BLUE)
N(lx(14) - 6, ly(1) + 16, "70B 只有 ZeRO-3 能进：N_{d} ≥ 14", BLUE, 10, "end", "bold")
N(640, PY0 + PH + 52, "地板 = 不切的那部分：ZeRO-1 留参数 + 梯度 4 B，ZeRO-2 留参数 2 B（不计激活）", MUTED, 10)

# TP + 改进
ty = c + 330
dashed_h(ty - 8)
H(60, ty + 12, "d. TP：MLP 的 A 按列切、B 按行切（2 卡），中间不通信")
mx, my = 80, ty + 26
f.rect(mx, my + 20, 34, 60, *KIND["emb"], 1.2)
H(mx + 17, my + 54, "X", INK, 12, "middle")
for r in range(2):
    f.rect(mx + 54, my + r * 56, 26, 50, LIGHT[r], PAL[r], 1.2)
    N(mx + 67, my + 30 + r * 56, f"A{r + 1}", PAL[r], 10.5, "middle", "bold")
    f.arrow(mx + 82, my + 25 + r * 56, mx + 100, my + 25 + r * 56, INK, 1)
    N(mx + 124, my + 29 + r * 56, "GeLU", MUTED, 9.5, "middle")
    f.rect(mx + 148, my + 12 + r * 56, 50, 26, LIGHT[r], PAL[r], 1.2)
    N(mx + 173, my + 29 + r * 56, f"B{r + 1}", PAL[r], 10.5, "middle", "bold")
    f.arrow(mx + 200, my + 25 + r * 56, mx + 246, my + 50, INK, 1)
f.plus(mx + 258, my + 52)
N(mx + 258, my + 80, "AllReduce", RED, 10, "middle", "bold")
f.arrow(mx + 270, my + 52, mx + 300, my + 52)
f.rect(mx + 302, my + 22, 30, 60, *KIND["emb"], 1.2)
H(mx + 317, my + 56, "Z", INK, 12, "middle")
N(60, my + 136, "每层前向 2 次 AllReduce，在关键路径上 → 只放节点内（≤ 8 卡）", RED, 10.5, weight="bold")
N(60, my + 154, "框架：Megatron-Core 五维并行 · DeepSpeed ZeRO + Ulysses", MUTED, 10)
N(60, my + 170, "TorchTitan FSDP2 + Float8 + compile · nanotron 教学 3D 并行", MUTED, 10)
EX = 520
H(EX, ty + 12, "e. 之后的改进（每条对着前者的一个弱点）")
imp = [("ZeRO++ / HSDP", "跨节点流量大 → 节点内分片、节点间复制 + 量化通信", "跨节点流量显著下降", PURPLE),
       ("FSDP2", "扁平化分片难组合 → 按参数 DTensor 分片", "TorchTitan 4D 并行", PURPLE),
       ("Sequence Parallel", "TP 外的 Norm/Dropout 激活没切 → 沿序列切，AR 拆 RS + AG", "激活再降 TP 倍", BLUE),
       ("Async TP", "RS/AG 串在 GEMM 前后 → 拆块与 GEMM 流水", "通信被计算掩盖", BLUE),
       ("M4 epilogue 融合", "RMSNorm/RoPE/FP8/KV 写入各一个 kernel → 融进 QK GEMM 尾部", "端到端 −8%", RED),
       ("M4 indexer 独立", "超节点通信已快，indexer 成串行步骤 → 挪到独立设备组", "−10%，吞吐损 <2%", RED),
       ("M4 kernel 内对等写", "NCCL all-reduce 要同步 → 16 B 带 epoch 标签记录直推", "megakernel 无 barrier", RED)]
for k, (nm, what, eff, col_) in enumerate(imp):
    by_ = ty + 26 + k * 26
    f.rect(EX, by_, 134, 20, col_, "none", 0, 10, op=0.14)
    N(EX + 8, by_ + 14, nm, col_, 10, weight="bold")
    N(EX + 142, by_ + 14, what, INK, 10)
    N(1140, by_ + 14, "→ " + eff, GREEN, 10, "end", "bold")
y = y0 + H3 + 20


# ================= ④ PP 调度 =================
def run_orders(p, V, orders, dur):
    def deps(o):
        s, op, i = o
        if op == "F":
            return [(s - 1, "F", i)] if s else []
        if op == "B":
            return [(s, "F", i)] + ([(s + 1, "B", i)] if s < V - 1 else [])
        return [(s, "B", i)]
    done, free, ptr = {}, [0.0] * p, [0] * p
    sched = [[] for _ in range(p)]
    prog = True
    while prog:
        prog = False
        for d in range(p):
            while ptr[d] < len(orders[d]):
                o = orders[d][ptr[d]]
                ds = deps(o)
                if not all(x in done for x in ds):
                    break
                st = max([free[d]] + [done[x] for x in ds])
                done[o] = st + dur[o[1]]
                free[d] = done[o]
                sched[d].append((o, st, dur[o[1]]))
                ptr[d] += 1
                prog = True
    return sched, max(free)


def one_f_one_b(fw, bw, warm):
    o = fw[:warm]
    fi, bi = warm, 0
    while bi < len(bw):
        if fi < len(fw):
            o.append(fw[fi])
            fi += 1
        o.append(bw[bi])
        bi += 1
    return o


def schedule(kind, p=4, m=8, v=2):
    if kind == "gpipe":
        orders = [[(d, "F", i) for i in range(m)] + [(d, "B", i) for i in range(m)] for d in range(p)]
        return run_orders(p, p, orders, {"F": 1, "B": 2})
    if kind == "1f1b":
        orders = [one_f_one_b([(d, "F", i) for i in range(m)], [(d, "B", i) for i in range(m)], min(p - 1 - d, m)) for d in range(p)]
        return run_orders(p, p, orders, {"F": 1, "B": 2})
    if kind == "inter":
        orders = []
        for d in range(p):
            fw, bw = [], []
            for g in range(m // p):
                for cc in range(v):
                    fw += [(cc * p + d, "F", g * p + i) for i in range(p)]
                for cc in reversed(range(v)):
                    bw += [(cc * p + d, "B", g * p + i) for i in range(p)]
            orders.append(one_f_one_b(fw, bw, min((p - d - 1) * 2 + (v - 1) * p, len(fw))))
        return run_orders(p, p * v, orders, {"F": 1 / v, "B": 2 / v})
    orders = []
    for d in range(p):
        base = one_f_one_b([(d, "F", i) for i in range(m)], [(d, "B", i) for i in range(m)], min(p - 1 - d, m))
        o, lagW = [], []
        for op in base:
            o.append(op)
            if op[1] == "B":
                lagW.append((d, "W", op[2]))
                if len(lagW) > d:
                    o.append(lagW.pop(0))
        orders.append(o + lagW)
    return run_orders(p, p, orders, {"F": 1, "B": 1, "W": 1})


def peak_act(sched_d, v=1):
    ev = sorted([(st, 1) for o, st, d in sched_d if o[1] == "F"] + [(st + d, -1) for o, st, d in sched_d if o[1] == "B"])
    cur = mx_ = 0
    for _, dv in ev:
        cur += dv
        mx_ = max(mx_, cur)
    return mx_ / v


H4 = 640
y0 = y
c = f.section(y, H4, "④ 流水线：同样 p = 4、m = 8，GPipe 与 1F1B 气泡都是 27.3%；交错段降到 15.8%，B/W 拆开降到 11.1%",
              "SYS.4.5")
H(60, c + 8, "a. 四种调度放在同一时间轴上（仿真：F = 1、B = 2 单位；交错每段一半；ZB 把 B 拆成 B 1 + W 1）")
U = 13.6
GX = 160
sch = {}
rows_ = [("gpipe", "GPipe", RED, 1), ("1f1b", "1F1B", ORANGE, 1), ("inter", "交错 1F1B（v = 2）", BLUE, 2), ("zb", "Zero-Bubble H1", GREEN, 1)]
for k, (kind, nm, col, v) in enumerate(rows_):
    s, tot = schedule(kind)
    sch[kind] = (s, tot)
    gy = c + 30 + k * 90
    N(GX - 10, gy + 14, nm, col, 11, "end", "bold")
    busy = 24
    N(GX - 10, gy + 30, f"气泡 {(tot - busy) / tot * 100:.1f}%", col, 10.5, "end", "bold")
    N(GX - 10, gy + 46, f"段 0 激活 {peak_act(s[0], v):g} 份", MUTED, 10, "end")
    for d in range(4):
        yy = gy + d * 17
        f.rect(GX, yy, 33 * U, 15, "#FDE2E1", "none", 0, 0)
        for o, st, du in s[d]:
            vs, op, i = o
            fill = {"F": LIGHT[0], "B": LIGHT[2], "W": "#ECE6FA"}[op]
            stc = {"F": BLUE, "B": GREEN, "W": PURPLE}[op]
            if kind == "inter" and vs >= 4:
                fill = {"F": "#BBD7F3", "B": "#B7E1C2"}[op]
            f.rect(GX + st * U, yy, du * U, 15, fill, stc, 0.7)
            if du * U >= 12:
                N(GX + st * U + du * U / 2, yy + 11.5, f"{i}", stc, 8.5, "middle", "bold")
    f.line(GX + tot * U, gy - 4, GX + tot * U, gy + 70, col, 1.2, dash=True)
    N(GX + tot * U + 4, gy + 8, f"{tot:g}", col, 10, weight="bold")
for k, (lab, fill, stc) in enumerate([("前向 F", LIGHT[0], BLUE), ("反向 B（交错：深色 = 第 2 个虚拟段）", LIGHT[2], GREEN),
                                      ("W：权重梯度，拿来填缝", "#ECE6FA", PURPLE), ("粉底 = 空闲气泡", "#FDE2E1", "#FDE2E1")]):
    xx = [GX, GX + 70, GX + 300, GX + 450][k]
    f.rect(xx, c + 392, 14, 11, fill, stc, 0.8, 2)
    N(xx + 18, c + 402, lab, INK, 10)
# c. 气泡 vs m
PX0, PW, PY0, PH = 700, 400, c + 44, 200
H(660, c + 8, "c. 气泡比 vs micro-batch 数 m（p = 4）：同一坐标")
frame(PX0, PY0, PW, PH)
bx_ = lambda m: PX0 + PW * (m - 2) / 30  # noqa: E731
by_ = lambda b: PY0 + PH - PH * b / 0.6  # noqa: E731
for b in [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6]:
    f.line(PX0, by_(b), PX0 + PW, by_(b), "#EEF0F3", 0.8)
    N(PX0 - 6, by_(b) + 4, f"{b * 100:.0f}%", MUTED, 9.5, "end")
for m in [2, 4, 8, 16, 32]:
    N(bx_(m), PY0 + PH + 14, f"{m}", MUTED, 9.5, "middle")
N(PX0 + PW, PY0 + PH + 30, "m", MUTED, 10, "end")
ms = np.arange(2, 32.1, 0.5)
forms = [("GPipe / 1F1B：(p−1)/(m+p−1)", lambda m: 3 / (m + 3), RED, False), ("交错 v=2：(p−1)/(vm+p−1)", lambda m: 3 / (2 * m + 3), BLUE, False),
         ("ZB-H1：(p−1)/(3m+p−1)", lambda m: 3 / (3 * m + 3), GREEN, False), ("ZB-V / DualPipe：≈ 0", lambda m: 0.004 + 0 * m, PURPLE, True)]
for k, (nm, fn, col, dash) in enumerate(forms):
    poly([(bx_(m), by_(fn(m))) for m in ms], col, 2.2, dash)
    N(PX0 + PW + 8 - 160, PY0 + 16 + k * 16, nm, col, 10, weight="bold")
for kind, col in [("1f1b", RED), ("inter", BLUE), ("zb", GREEN)]:
    tot = sch[kind][1]
    f.dot(bx_(8), by_((tot - 24) / tot), 4.5, "#FFFFFF", col, 2)
f.line(bx_(8), PY0, bx_(8), PY0 + PH, GRAY, 0.8, dash=True)
N(bx_(8) + 4, PY0 + PH - 6, "m = 8：圆点 = 左边仿真", MUTED, 9.5)
N(660, PY0 + PH + 52, "本质：GPipe/1F1B 的气泡一样大，1F1B 只把激活从 m 份压到 p 份；", INK, 10.5, weight="bold")
N(660, PY0 + PH + 70, "交错把每段切细（v 倍），ZB 用不依赖下游的 W 填缝", INK, 10.5, weight="bold")
N(660, PY0 + PH + 92, "课程冒烟：GPipe/1F1B 27.3%、交错 16.0%（理论 27.3% / 15.8%）", MUTED, 10)
ey = c + 430
dashed_h(ey - 10)
H(60, ey + 8, "e. 之后的改进")
imp = [("1F1B 2019", "GPipe 激活驻留 m 份 → 前反向交替", "驻留 m → p", ORANGE),
       ("交错 1F1B 2021", "气泡占 (p−1) 个整段 → 每卡 v 个虚拟段", "气泡降 v 倍，通信增多", BLUE),
       ("Zero-Bubble 2024", "B 里权重梯度 W 不被下游等待 → 拆出来填气泡", "理论上接近零气泡", GREEN),
       ("DualPipe 2024", "EP All-to-All 暴露 → 双向流水 + chunk 内计算通信重叠", "掩盖 EP 通信", PURPLE)]
for k, (nm, what, eff, col_) in enumerate(imp):
    by2 = ey + 22 + k * 26
    f.rect(60, by2, 130, 20, col_, "none", 0, 10, op=0.14)
    N(68, by2 + 14, nm, col_, 10, weight="bold")
    N(200, by2 + 14, what, INK, 10)
    N(640, by2 + 14, "→ " + eff, GREEN, 10, "end", "bold")
CX = 680
H(CX, ey + 8, "M4 combined-1F1B（PP=4、VPP=2、8 mb）：A 的 F 与 B 的反向双流重叠", INK, 11)
for k, (nm, v, col) in enumerate([("串行 F 再 B", 5.311, RED), ("F&B 双流重叠", 3.128, GREEN)]):
    N(CX + 92, ey + 40 + k * 26, nm, INK, 10.5, "end", "bold")
    hbar(CX + 100, ey + 28 + k * 26, v, 5.311, 280, col, f"{v} ms / 层")
N(CX, ey + 96, "EP All-to-All 藏进另一条流的计算；rank 0 warm-up 11 个前向", MUTED, 10)
N(CX, ey + 112, "rank 3 为 5 个，与 M4 图 7(a) 一致（课程仿真器）", MUTED, 10)
y = y0 + H4 + 20

# ================= ⑤ CP + EP =================
H5 = 630
y0 = y
c = f.section(y, H5, "⑤ 切序列、切专家：Ring 传 K/V 与卡数无关，Ulysses 改切头 ∝ 1/p；EP 热点要按当下复制",
              "SYS.4.6 · SYS.5.3 · SYS.4.7 · SYS.4.8 · SYS.5.4")
H(60, c + 8, "a. 因果 mask 下等长切分不均：8 块 × 8 块注意力，行 = query 块，颜色 = 哪张卡算")
for k, (nm, own) in enumerate([("等长切 4 段", [0, 0, 1, 1, 2, 2, 3, 3]), ("zigzag：一头一尾", [0, 1, 2, 3, 3, 2, 1, 0])]):
    mx0 = 80 + k * 250
    H(mx0 + 64, c + 32, nm, INK, 11, "middle")
    for r in range(8):
        for cc in range(r + 1):
            f.rect(mx0 + cc * 16, c + 40 + r * 16, 15, 15, LIGHT[own[r]], PAL[own[r]], 0.6)
    work = [sum(r + 1 for r in range(8) if own[r] == g) for g in range(4)]
    for g in range(4):
        hb = work[g] * 3.4
        f.rect(mx0 + 140 + g * 20, c + 172 - hb, 15, hb, PAL[g], "none", 0, 2, op=0.85)
        N(mx0 + 147 + g * 20, c + 168 - hb, f"{work[g]}", PAL[g], 9.5, "middle", "bold")
    N(mx0 + 178, c + 188, f"max/mean {max(work) / np.mean(work):.2f}", RED if k == 0 else GREEN, 10.5, "middle", "bold")
N(60, c + 212, "等长切：卡 3 要算 15 块、卡 0 只算 3 块（本例算得）；变长 / 稀疏 mask 更难 →", INK, 10.5)
N(60, c + 228, "MagiSparse 按真实计算量切：T=512、4 rank 下 1.208 → 1.051（课程）", GREEN, 10.5, weight="bold")
# c. 通信 vs p
PX0, PW, PY0, PH = 640, 330, c + 40, 180
H(600, c + 8, "c. 每卡每层通信量 vs CP 度 p（S = 128K，d_{h} = 128，BF16，估算）")
S_, dh = 131072, 128
ring = lambda p, hkv: 2 * S_ * hkv * dh * 2 * (p - 1) / p / 2 ** 20  # noqa: E731
uly = lambda p, h, hkv: (S_ / p) * (2 * h + 2 * hkv) * dh * 2 * (p - 1) / p / 2 ** 20  # noqa: E731
frame(PX0, PY0, PW, PH)
cx_ = lambda p: PX0 + PW * math.log2(p / 2) / 3  # noqa: E731
cy_ = lambda mb: PY0 + PH - PH * (math.log2(mb) - 6) / 6  # noqa: E731
for mb in [64, 256, 1024, 4096]:
    f.line(PX0, cy_(mb), PX0 + PW, cy_(mb), "#EEF0F3", 0.8)
    N(PX0 - 6, cy_(mb) + 4, f"{mb:g} MiB" if mb < 1024 else f"{mb // 1024} GiB", MUTED, 9.5, "end")
for p in [2, 4, 8, 16]:
    N(cx_(p), PY0 + PH + 14, f"p={p}", MUTED, 9.5, "middle")
ps = [2, 4, 8, 16]
poly([(cx_(p), cy_(ring(p, 4))) for p in ps], BLUE, 2.4)
poly([(cx_(p), cy_(uly(p, 32, 4))) for p in ps[:2]], ORANGE, 2.4)
poly([(cx_(p), cy_(uly(p, 32, 4))) for p in ps[1:]], ORANGE, 1.4, True)
poly([(cx_(p), cy_(ring(p, 32))) for p in ps], BLUE, 1.4, True)
poly([(cx_(p), cy_(uly(p, 32, 32))) for p in ps], ORANGE, 1.4, True)
for p in ps:
    f.dot(cx_(p), cy_(ring(p, 4)), 3.5, BLUE, BLUE)
for p in ps[:2]:
    f.dot(cx_(p), cy_(uly(p, 32, 4)), 3.5, ORANGE, ORANGE)
hyb = (S_ / 16) * (2 * 32 + 2 * 4) * dh * 2 * 0.75 / 2 ** 20 + 2 * (S_ / 4) * 1 * dh * 2 * 3 / 2 ** 20
f.dot(cx_(16), cy_(hyb), 5, GREEN, GREEN)
N(cx_(16) - 8, cy_(hyb) + 16, f"混合 U4×R4 {hyb:.0f} MiB", GREEN, 10, "end", "bold")
N(cx_(2) + 4, cy_(ring(2, 4)) + 15, f"Ring GQA（h_{{kv}}=4）{ring(2, 4):.0f}→{ring(16, 4):.0f} MiB 几乎平", BLUE, 10, weight="bold")
N(cx_(2) + 10, cy_(300), f"Ulysses GQA {uly(2, 32, 4):.0f} MiB ∝ 1/p", ORANGE, 10, weight="bold")
for p in ps[2:]:
    N(cx_(p), cy_(uly(p, 32, 4)) + 4, "✗", RED, 11, "middle", "bold")
N(PX0, c + 252, "虚线 = MHA（h_{kv} = 32）：Ring 涨到 GiB 级，Ulysses 在大 p 反超；红 ✗ = kv 头不够分", MUTED, 9.5)
RX = 990
N(RX, c + 46, "Ring：Q 不动，K/V 绕环", BLUE, 10.5, weight="bold")
N(RX, c + 62, "传 p−1 步，与计算重叠", BLUE, 10)
N(RX, c + 78, "128K 以上可 100% 掩盖", BLUE, 10)
N(RX, c + 108, "Ulysses：A2A 把切序列", ORANGE, 10.5, weight="bold")
N(RX, c + 124, "换成切头，每卡全序列", ORANGE, 10)
N(RX, c + 140, "h_{kv}=4 时 p ≤ 4", ORANGE, 10)
N(RX, c + 170, "混合 CP：Ulysses 4", GREEN, 10.5, weight="bold")
N(RX, c + 186, "× Ring 4 突破头数限制", GREEN, 10)
N(RX, c + 212, "公式：Ring 2·S·h_{kv}·d_{h}·2B", MUTED, 9.5)
N(RX, c + 226, "Ulysses (S/p)(2h+2h_{kv})d_{h}·2B", MUTED, 9.5)
# EP
ey = c + 272
dashed_h(ey - 8)
rng = np.random.default_rng(3)
pop = np.array([2.2, 0.8, 0.9, 0.7, 1.0, 0.8, 1.6, 0.6])
pop = pop / pop.sum() * 8
owner = np.array([0, 0, 1, 1, 2, 2, 3, 3])


def ep_loads(cv, copy=None):
    L = np.zeros(4)
    for e in range(8):
        if copy and copy[0] == e:
            L[owner[e]] += cv[e] / 2
            L[copy[1]] += cv[e] / 2
        else:
            L[owner[e]] += cv[e]
    return L


mmr = lambda L: L.max() / L.mean()  # noqa: E731
res = {"none": [], "eplb": [], "ultra": []}
example = None
for t in range(300):
    cv = pop * rng.lognormal(0, 0.45, 8)
    cv = cv / cv.sum() * 8
    hl = ep_loads(pop)
    e_h = int(np.argmax(pop))
    tgt = [k for k in np.argsort(hl) if k != owner[e_h]][0]
    best = min((mmr(ep_loads(cv, (e, k))), e, k) for e in range(8) for k in range(4) if k != owner[e])
    res["none"].append(mmr(ep_loads(cv)))
    res["eplb"].append(mmr(ep_loads(cv, (e_h, tgt))))
    res["ultra"].append(best[0])
    if t == 5:
        example = (cv, (e_h, int(tgt)), (best[1], best[2]))
avg = {k: float(np.mean(v)) for k, v in res.items()}
cv, c_e, c_u = example
H(60, ey + 8, "d. EP 热点：同一个 micro-batch（8 专家、4 rank、1 个冗余槽；负载 = 历史热度 × 本批随机波动，模拟）")
ecol = ["#D92D20", "#E0893A", "#3F86CC", "#5B9BD5", "#3E9A5C", "#7CC68F", "#7C5CC4", "#A78BDB"]


def ep_panel(x, y_, copy, title, col):
    H(x + 110, y_, title, col, 11, "middle")
    parts = [[] for _ in range(4)]
    for e in range(8):
        if copy and copy[0] == e:
            parts[owner[e]].append((e, cv[e] / 2, False))
            parts[copy[1]].append((e, cv[e] / 2, True))
        else:
            parts[owner[e]].append((e, cv[e], False))
    sc = 34
    L = ep_loads(cv, copy)
    for r in range(4):
        h0 = 0
        for e, v, rep in parts[r]:
            f.rect(x + r * 56, y_ + 140 - (h0 + v) * sc, 40, v * sc, ecol[e], "#FFFFFF", 0.8, op=0.55 if rep else 1)
            if v * sc >= 13:
                N(x + r * 56 + 20, y_ + 140 - (h0 + v / 2) * sc + 4, f"E{e}" + ("′" if rep else ""), "#FFFFFF", 8.5, "middle", "bold")
            h0 += v
        N(x + r * 56 + 20, y_ + 134 - h0 * sc, f"{h0:.2f}", INK, 9.5, "middle", "bold")
        N(x + r * 56 + 20, y_ + 154, f"rank{r}", MUTED, 9, "middle")
    f.line(x - 4, y_ + 140 - 2 * sc, x + 220, y_ + 140 - 2 * sc, GRAY, 0.8, dash=True)
    N(x + 110, y_ + 172, f"max/mean {mmr(L):.2f}", col, 11, "middle", "bold")


ep_panel(80, ey + 40, None, "不复制", RED)
ep_panel(360, ey + 40, c_e, f"EPLB 按历史：复制 E{c_e[0]} → rank{c_e[1]}", ORANGE)
ep_panel(640, ey + 40, c_u, f"UltraEP 按当下：复制 E{c_u[0]} → rank{c_u[1]}", GREEN)
N(370, ey + 230, f"这一批热的是 E{c_u[0]}，历史最热的 E{c_e[0]} 复制了也没用 → 单批热点仍在", RED, 10.5, weight="bold")
RX = 900
H(RX, ey + 40, "max/mean", INK, 11)
for k, (nm, v1, v2, col) in enumerate([("不复制", avg["none"], 1.48, RED), ("EPLB", avg["eplb"], 1.33, ORANGE), ("UltraEP", avg["ultra"], 1.18, GREEN)]):
    yy = ey + 56 + k * 42
    N(RX + 56, yy + 13, nm, col, 10.5, "end", "bold")
    hbar(RX + 62, yy, v1 - 1, 0.6, 120, col, f"{v1:.2f} 模拟", 14)
    hbar(RX + 62, yy + 17, v2 - 1, 0.6, 120, col, f"{v2:.2f} 课程", 14)
N(RX, ey + 190, "模拟 = 300 批平均", MUTED, 9.5)
N(RX, ey + 206, "副本权重在 attention 前向时异步发", MUTED, 9.5)
N(RX, ey + 220, "梯度用 DMA copy engine 归约，不占 SM", MUTED, 9.5)
f.chain(60, ey + 240, ["aux loss 平均均衡", "dropless 不丢 token", "aux-free bias", "EPLB 按历史复制", "UltraEP 按当下",
                       "RL 按 rollout 预测：训练 +15%"], DARK, 16, 10)
N(60, ey + 282, "DeepEP：NVLink+RDMA 高吞吐 / 纯 RDMA 低延迟两套 kernel，FP8 dispatch", MUTED, 10)
y = y0 + H5 + 20

# ================= ⑥ ViT / 样本均衡 =================
H6 = 500
y0 = y
c = f.section(y, H6, "⑥ 按计算量均衡，不按 token 数：同一批 48 张图，按位置 → DP 级 → LPT 线性 → LPT 二次，max/mean 逐级降",
              "SYS.5.1 · SYS.5.2 · SYS.5.5")
rng = np.random.default_rng(2)
srcs = [("COCO", 16, 600, 150), ("视频帧", 12, 900, 200), ("ChartQA", 10, 1600, 400), ("DocVQA", 10, 3000, 900)]
imgs = []
for _, n_, mu, sd in srcs:
    imgs += [max(64, int(rng.normal(mu, sd))) for _ in range(n_)]
imgs = np.array(imgs)
true = imgs + imgs ** 2 / 1024
R_ = 8
n_img = len(imgs)


def assign_loads(a):
    L = np.zeros(R_)
    for i, r in enumerate(a):
        L[r] += true[i]
    return L


pos_a = [i * R_ // n_img for i in range(n_img)]
dp_a, Ld = [0] * n_img, np.zeros(R_)
for s0 in range(0, n_img, 2):
    r = int(np.argmin(Ld))
    for i in range(s0, min(s0 + 2, n_img)):
        dp_a[i] = r
    Ld[r] += imgs[s0:s0 + 2].sum()


def lpt(cost):
    L, a = np.zeros(R_), [0] * n_img
    for i in np.argsort(-cost):
        r = int(np.argmin(L))
        a[i] = r
        L[r] += cost[i]
    return a


methods = [("按位置（按到达顺序切）", pos_a, RED, 2.26), ("DP 级：整条样本按 Σp 贪心分", dp_a, ORANGE, 1.775),
           ("图像级 LPT：代价 = p", lpt(imgs.astype(float)), BLUE, 1.518), ("图像级 LPT：代价 = p + p²/1024", lpt(true), GREEN, 1.466)]
H(60, c + 8, "a. 每张卡的 ViT 代价，同一纵轴（代价 = patch 数 p + p²/1024；尺寸按四个数据集抽样，模拟）")
Lmax = max(assign_loads(a).max() for _, a, _, _ in methods)
src_col = []
for k, (_, n_, _, _) in enumerate(srcs):
    src_col += [k] * n_
SC_COL = [GRAY, BLUE, ORANGE, RED]
for k, (nm, a, col, course) in enumerate(methods):
    x0 = 70 + k * 272
    H(x0 + 120, c + 36, nm, col, 10.5, "middle")
    for r in range(R_):
        h0 = 0
        for i in [i for i in range(n_img) if a[i] == r]:
            hh = true[i] / Lmax * 170
            f.rect(x0 + r * 30, c + 220 - h0 - hh, 24, hh, SC_COL[src_col[i]], "#FFFFFF", 0.6, op=0.8)
            h0 += hh
    L = assign_loads(a)
    f.line(x0 - 4, c + 220 - L.mean() / Lmax * 170, x0 + 240, c + 220 - L.mean() / Lmax * 170, INK, 0.8, dash=True)
    f.line(x0 - 4, c + 220, x0 + 240, c + 220, GRAY)
    N(x0 + 120, c + 240, f"max/mean {L.max() / L.mean():.2f}（本例）", col, 11, "middle", "bold")
    N(x0 + 120, c + 256, f"课程 8 rank × 20 步：{course:g}", MUTED, 10, "middle")
for k, (nm, *_rest) in enumerate(srcs):
    f.rect(70 + k * 110, c + 270, 12, 10, SC_COL[k], "none", 0, 2, op=0.8)
    N(86 + k * 110, c + 279, nm, INK, 10)
N(520, c + 279, "虚线 = 平均；按位置时 DocVQA 大图挤到最后两张卡", MUTED, 10)
by = c + 302
dashed_h(by - 8)
H(60, by + 10, "b. ViT 放进 PP 第 0 段 vs 拆出来（粉 = 气泡）")
for k, (nm, tot, bub, col) in enumerate([("耦合（ViT 在 stage 0）", 427.65, 58.0, RED), ("解耦（先算全部视觉前向）", 227.08, 16.1, GREEN)]):
    yy = by + 26 + k * 30
    N(220, yy + 14, nm, col, 10.5, "end", "bold")
    w = tot / 427.65 * 200
    f.rect(228, yy, w * (1 - bub / 100), 20, col, "none", 0, 3, op=0.85)
    f.rect(228 + w * (1 - bub / 100), yy, w * bub / 100, 20, "#FDE2E1", RED, 0.8, 3)
    N(234 + w, yy + 15, f"{tot} ms · 气泡 {bub}%", col, 10.5, weight="bold")
N(60, by + 104, "ViT 全 rank 复制，与参数 AG / 梯度 RS 重叠，AG/RS 暴露 0；token 级虚拟 ViT-CP 只在尾部严重时开", MUTED, 10)
N(60, by + 120, "CP 复制权重的梯度要按 CP 度缩放：缩放后 |Δgrad| ≈ 3e-17，不缩放 ≈ 3e-2", RED, 10, weight="bold")
VX = 680
dashed_v(VX - 20, by - 4, by + 130)
H(VX, by + 10, "c. 文本侧同理：同样 8,192 token，注意力 ∝ 长度²")
for k, (nm, segs, col) in enumerate([("1 条 8,192", [8192], RED), ("8 条 1,024", [1024] * 8, GREEN)]):
    yy = by + 26 + k * 30
    N(VX + 76, yy + 15, nm, col, 10.5, "end", "bold")
    x = VX + 84
    for s_ in segs:
        f.rect(x, yy, s_ / 8192 * 220, 20, LIGHT[0], BLUE, 0.8, 2)
        x += s_ / 8192 * 220
    N(VX + 312, yy + 15, f"Σs² = {sum(s_ ** 2 for s_ in segs) / 1024 ** 2:g}M", col, 11, weight="bold")
N(VX, by + 104, "按 Σs 分卡看着一样，按 Σs² 差 8×；packing + varlen 去 padding", DARK, 10)
N(VX, by + 120, "8 卡 MFU < 25% 常因没开 packing；loss 归一化口径要与算法对齐", MUTED, 10)
y = y0 + H6 + 20

# ================= ⑦ 显存 =================
H7 = 272
y0 = y
c = f.section(y, H7, "⑦ 显存：M4 选重算不选 offload（offload 抢 MoE 的 RDMA 带宽）；张量用完即放，峰值 6.4 → 4.1 MiB",
              "SYS.6.1 · SYS.6.2")
H(60, c + 6, "反向要用的激活（课程冒烟）")
for k, (nm, v, col, note) in enumerate([("全量保存", 4.9, RED, "计算 6N"), ("选择性重算", 1.7, ORANGE, "只重算注意力核心"),
                                        ("全量重算", 0.3, GREEN, "计算 6N → 8N")]):
    yy = c + 22 + k * 26
    N(150, yy + 13, nm, INK, 10.5, "end", "bold")
    hbar(158, yy, v, 4.9, 200, col, f"{v} MiB")
    N(430, yy + 13, note, MUTED, 10)
N(60, c + 118, "激活 offload：PCIe host↔device 搬运", RED, 10.5, weight="bold")
f.pipe(60, c + 140, 160, 8, RED, "")
f.pipe(260, c + 140, 160, 8, ORANGE, "")
N(140, c + 162, "激活 offload", RED, 10, "middle")
N(340, c + 162, "MoE dispatch/combine RDMA", ORANGE, 10, "middle")
N(240, c + 186, "抢同一份互联与内存带宽 → 选重算", RED, 10.5, "middle", "bold")
mx = 640
H(mx, c + 6, "手写 MoE MLP 的显存时间线（示意形状，峰值为实测）")
for k, (nm, peak, col, rel) in enumerate([("留到 step 结束才释放", 6.4, RED, False), ("最后一次使用后立即释放", 4.1, GREEN, True)]):
    yy = c + 30 + k * 66
    N(mx, yy + 8, nm, col, 10.5, weight="bold")
    pts = []
    for i in range(41):
        t = i / 40
        v = peak * (math.sin(t * math.pi) ** (0.6 if not rel else 1.4)) * (0.92 + 0.08 * ((i * 37) % 11) / 10)
        pts.append((mx + i * 7, yy + 56 - v * 7))
    poly(pts, col, 1.6)
    f.line(mx, yy + 56, mx + 280, yy + 56, GRAY, 0.8)
    N(mx + 290, yy + 56 - peak * 7 + 4, f"峰值 {peak} MiB", col, 11, weight="bold")
N(mx, c + 176, "冷却阶段限制 host 提交前瞻：上限 1 时挂起 buffer 1 个，不限 11 个", MUTED, 10)
N(mx, c + 192, "expandable segments 降碎片，但跨进程共享代价变高（→ ckpt 走 /dev/shm）", MUTED, 10)
y = y0 + H7 + 20

# ================= ⑧ 容错 ETTR =================
H8 = 600
y0 = y
c = f.section(y, H8, "⑧ 容错：故障损失 = 发现 + 诊断 + 重启 + 重载，每个手段只压一段；单项都到不了 0.9，三项叠加 0.70 → 0.92",
              "SYS.7.1–SYS.7.8")
H(60, c + 8, "Llama 3：16,384 张 H100、54 天中断 466 次（419 次意外）≈ 0.32 次/小时，平均 3 小时停一次", RED)
lam = 0.32 / 60


def ettr(F, s_min, d=None):
    d = d or math.sqrt(2 * s_min / lam)
    return d, (d / (d + s_min) - lam * d / 2) / (1 + lam * F)


segs = [("发现", PURPLE), ("诊断", RED), ("重启", ORANGE), ("重载", BLUE)]
cases = [("基线（分钟数为假设）", [5, 30, 15, 5], 60, GRAY), ("+ Agent 诊断", [1, 5, 15, 5], 60, RED),
         ("+ 快速重启", [5, 30, 3, 1], 60, ORANGE), ("+ 异步内存 ckpt", [5, 30, 15, 5], 5, BLUE), ("三项叠加", [1, 5, 3, 1], 5, GREEN)]
H(60, c + 36, "a. 每次故障损失 F（分钟）与保存停顿 s → 最优间隔 Δ* ≈ √(2s/λ) 与 ETTR（公式算得）")
fx, fs = 230, 5.0
for k, (nm, parts, stall, col) in enumerate(cases):
    yy = c + 52 + k * 30
    N(fx - 8, yy + 14, nm, col if col != GRAY else INK, 10.5, "end", "bold")
    x = fx
    for (lab, cl), v in zip(segs, parts):
        f.rect(x, yy, v * fs, 20, cl, "#FFFFFF", 0.8, 2, op=0.85)
        if v * fs > 30:
            N(x + v * fs / 2, yy + 14, f"{lab} {v}", "#FFFFFF", 9.5, "middle", "bold")
        x += v * fs
    d, e = ettr(sum(parts), stall / 60)
    N(fx + 55 * fs + 10, yy + 14, f"s {stall} s → Δ* {d:.1f} · ETTR {e:.2f}", col if col != GRAY else INK, 10.5,
      weight="bold")
N(60, c + 216, "ETTR ≈ (Δ/(Δ+s) − λΔ/2) / (1 + λF)：λF 吃掉分母，s 与 Δ 吃掉分子", DARK, 10.5)
N(60, c + 234, "误区：异步保存降了 s 却不缩短 Δ（仍 19.4 分钟）→ ETTR 只有 0.73，收益基本拿不到", RED, 10.5, weight="bold")
# 曲线
PX0, PW, PY0, PH = 800, 320, c + 50, 190
H(760, c + 36, "c. ETTR vs checkpoint 间隔 Δ：同一坐标")
frame(PX0, PY0, PW, PH)
ex_ = lambda d: PX0 + PW * math.log(d / 1) / math.log(120)  # noqa: E731
ey_ = lambda e: PY0 + PH - PH * (e - 0.5) / 0.5  # noqa: E731
for e in [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]:
    f.line(PX0, ey_(e), PX0 + PW, ey_(e), RED if e == 0.9 else "#EEF0F3", 1 if e == 0.9 else 0.8, dash=e == 0.9)
    N(PX0 - 6, ey_(e) + 4, f"{e:.1f}", MUTED, 9.5, "end")
for d in [1, 2, 5, 10, 20, 60, 120]:
    N(ex_(d), PY0 + PH + 14, f"{d}", MUTED, 9.5, "middle")
N(PX0 + PW, PY0 + PH + 30, "Δ（分钟，对数）", MUTED, 9.5, "end")
ds = np.logspace(0, math.log10(120), 80)
for nm, parts, stall, col in cases:
    F_, s_ = sum(parts), stall / 60
    pts = [(ex_(d), ey_(max(0.5, ettr(F_, s_, d)[1]))) for d in ds]
    poly(pts, col, 2.4 if col == GREEN else 1.6)
    d0, e0 = ettr(F_, s_)
    f.dot(ex_(d0), ey_(e0), 4, col, col)
N(ex_(5.59) + 6, ey_(0.921) - 6, "三项叠加 0.92", GREEN, 10, weight="bold")
N(ex_(19.4) + 6, ey_(0.695) + 14, "基线 0.70", INK, 10, weight="bold")
N(PX0 + PW - 4, ey_(0.9) - 5, "0.9", RED, 9.5, "end", "bold")
N(760, PY0 + PH + 46, "点 = 各自最优 Δ*：s 变小曲线顶点左移变高；F 变小整条曲线上抬", MUTED, 10)
ty = c + 316
dashed_h(ty - 6)
H(60, ty + 14, "d. 谁压哪一段")
tools = [("三层遥测", "硬件 / 通信中间件 / 应用全局时钟", 0), ("Agent + 专家 skills", "查指标、读日志、跨层交叉验证", 1),
         ("MGraph 依赖图", "关键路径找根因，what-if 估收益", 1), ("快速重启", "预编译镜像、共享 Triton 缓存、page cache 预取", 2),
         ("两阶段 checkpoint", "先拷 pinned /dev/shm 再后台写盘", 3)]
for k, (nm, sub, seg) in enumerate(tools):
    yy = ty + 28 + k * 30
    lab, col = segs[seg]
    f.rect(60, yy, 150, 22, "#FFFFFF", col, 1.2, 11)
    N(135, yy + 15, nm, col, 10.5, "middle", "bold")
    N(220, yy + 15, sub, MUTED, 10)
    f.arrow(470, yy + 11, 500, yy + 11, col, 1.2)
    f.rect(504, yy + 2, 48, 18, col, "none", 0, 3, op=0.85)
    N(528, yy + 15, lab, "#FFFFFF", 10, "middle", "bold")
N(60, ty + 192, "弹性训练：TorchElastic 重组 → TorchFT 按 HSDP 副本组容错不停训；SDC 用梯度范数校验", MUTED, 10)
N(60, ty + 210, "DCP / dist-ckpt 带元数据，换并行度自动重分片；ByteCheckpoint 跨框架", MUTED, 10)
gx, gy = 640, ty + 14
H(gx, gy, "MGraph：等待最久的 rank 往往是受害者", INK, 11)
for r in range(4):
    yy = gy + 18 + r * 26
    N(gx + 40, yy + 13, f"rank{r}", MUTED, 9.5, "end")
    comp = 60 if r != 2 else 150
    f.rect(gx + 46, yy, comp, 18, BLUE if r != 2 else RED, "none", 0, 3, op=0.8)
    wait = 150 - comp
    if wait:
        f.rect(gx + 46 + comp, yy, wait, 18, "#F3F4F6", "#C3C9D3", 0.6, 3, dash=True)
        N(gx + 46 + comp + wait / 2, yy + 13, "等", MUTED, 9, "middle")
    f.rect(gx + 200, yy, 40, 18, PURPLE, "none", 0, 3, op=0.7)
f.line(gx + 198, gy + 14, gx + 198, gy + 122, RED, 1.2, dash=True)
N(gx + 220, gy + 136, "AllReduce", PURPLE, 9.5, "middle")
N(gx + 256, gy + 46, "rank2 是根因（慢卡）", RED, 10.5, weight="bold")
N(gx + 256, gy + 64, "其余 3 个在等：受害者", MUTED, 10.5)
N(gx + 256, gy + 88, "what-if：把 rank2 时延重置为", MUTED, 10)
N(gx + 256, gy + 104, "健康基线 → step 可省多少", MUTED, 10)
N(gx, gy + 160, "续训排雷：合并 FSDP 权重 → 5 秒健康门禁（拦约 90%）", GREEN, 10.5, weight="bold")
N(gx, gy + 178, "→ 恢复优化器 / RNG / 数据游标（RNG 未恢复会重抽数据）", GREEN, 10.5)
y = y0 + H8 + 20

y = lineage_panel(f, y, "SYS2", "⑨")
tot_g, tot_i, tot_z = sch["gpipe"][1], sch["inter"][1], sch["zb"][1]
finish(f, y, "SYS2",
       f"账本：Ring 2(p−1)/p·M = 24.5 GB · NVLink 27 ms / IB 490 ms（估算）· 16 B/参数，ZeRO-1/2/3 地板 4 / 2 / 0 B，通信 ×1.5 · "
       f"PP 仿真 p=4、m=8：{(tot_g - 24) / tot_g * 100:.1f}% / {(tot_i - 24) / tot_i * 100:.1f}% / {(tot_z - 24) / tot_z * 100:.1f}% · "
       f"双流 3.128 vs 5.311 ms · CP 等长 1.75 → zigzag 1.00（本例），MagiSparse 1.208 → 1.051 · "
       f"EP 模拟 {avg['none']:.2f} / {avg['eplb']:.2f} / {avg['ultra']:.2f}，课程 1.48 / 1.33 / 1.18 · ViT 58.0% → 16.1%，课程 2.26 → 1.466 · "
       "激活 4.9 / 1.7 / 0.3 MiB · 峰值 6.4 → 4.1 MiB · λ = 0.32/h，ETTR 0.70 → 0.92 · −8% / −10%")

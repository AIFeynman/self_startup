"""SYS2：分布式训练（SYS.4–SYS.7）。
数字照抄 map.json；7B 模型通信时间、ZeRO 显存按材料公式计算（带宽为理想值，标估算）；PP 甘特图按 F=1、B=2 单位时间模拟。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
PAL = [BLUE, ORANGE, GREEN, PURPLE]
LIGHT = ["#DCEBFA", "#FDEBD3", "#DFF3E4", "#ECE6FA"]
f, y = start("SYS2", "贯穿例子：7B 模型（Ψ = 7B）在 2 节点 × 8 张 H100 上训练；流水、均衡、显存、容错用 M4 课程小算例的实测数")
y = system_panel(f, y, "SYS2")


def T(x, y_, s, size=11, anchor="start", weight="normal", color=INK):
    f.text(x, y_, s, size, anchor, weight, color, halo=color != "#FFFFFF")


def dashed_h(y_, x0=48, x1=1152):
    f.line(x0, y_, x1, y_, "#D5DAE1", 1, dash=True)


def hbar(x, y_, v, vmax, w, col, label, h=16):
    ww = max(v / vmax * w, 2)
    f.rect(x, y_, ww, h, col, "none", 0, 3)
    T(x + ww + 6, y_ + h - 3, label, 10.5, "start", "bold", col)


# ================= ② 集合通信 + 拓扑 =================
H = 470
y0 = y
y = f.section(y, H, "② 通信 = 四种原语：AllReduce = RS + AG；同样 24.5 GB，节点内 27 ms、跨节点 490 ms",
              "SYS.4.1 · SYS.4.2")
T(60, y + 6, "4 张卡，每张卡的梯度切 4 段（颜色 = 段号，字母 = 来自哪张卡）", 12, weight="bold")


def cardgrid(x, y_, cells, title, sub="", col=INK):
    T(x + 70, y_ - 6, title, 11.5, "middle", "bold", col)
    for g in range(4):
        T(x - 6, y_ + 16 + g * 24, f"卡{g}", 9.5, "end", color=MUTED)
        for c in range(4):
            lab, k = cells[g][c]
            if lab is None:
                f.rect(x + c * 36, y_ + 4 + g * 24, 32, 18, "#FFFFFF", "#E3E6EB", 0.6, 3, dash=True)
                continue
            f.rect(x + c * 36, y_ + 4 + g * 24, 32, 18, LIGHT[k], PAL[k], 1.2 if lab.startswith("Σ") else 0.8, 3)
            T(x + c * 36 + 16, y_ + 17 + g * 24, lab, 10, "middle", "bold", PAL[k])
    if sub:
        T(x + 70, y_ + 118, sub, 10, "middle", color=MUTED)


gy = y + 40
names = "abcd"
before = [[(names[g] + str(c), c) for c in range(4)] for g in range(4)]
rs = [[("Σ" + str(c), c) if c == g else (None, c) for c in range(4)] for g in range(4)]
ag = [[("Σ" + str(c), c) for c in range(4)] for g in range(4)]
a2a = [[(names[c] + str(g), g) for c in range(4)] for g in range(4)]
cardgrid(80, gy, before, "原始：各卡各一份")
f.arrow(226, gy + 54, 258, gy + 54, INK, 1.4, "RS")
cardgrid(290, gy, rs, "ReduceScatter", "卡 g 只拿第 g 段的和")
f.arrow(436, gy + 54, 468, gy + 54, INK, 1.4, "AG")
cardgrid(500, gy, ag, "AllGather", "每卡都有完整的和")
T(360, gy + 140, "两步合起来 = AllReduce（DP 梯度同步）；ZeRO/FSDP 拆开用：AG 取参数、RS 分梯度", 10.5, "middle", "bold", BLUE)
f.line(680, gy - 20, 680, gy + 150, "#D5DAE1", 1, dash=True)
cardgrid(720, gy, before, "原始")
f.arrow(866, gy + 54, 898, gy + 54, INK, 1.4, "A2A")
cardgrid(930, gy, a2a, "All-to-All（EP）", "卡 g 收齐所有卡的第 g 段")
T(1000, gy + 140, "= 矩阵转置：token 发往专家所在卡", 10.5, "middle", "bold", ORANGE)
# 拓扑 + 时间
ty = gy + 166
dashed_h(ty - 6)
T(60, ty + 14, "Ring AllReduce 每卡发 2(p−1)/p · M：p = 8、M = 14 GB（7B BF16 梯度）→ 24.5 GB", 12, weight="bold")
for n in range(2):
    nx = 70 + n * 330
    f.hw(nx, ty + 30, 280, 150, "hbm", f"节点 {n}", "")
    f.rect(nx + 20, ty + 66, 240, 20, "#ECE6FA", PURPLE, 1.2, 4)
    T(nx + 140, ty + 80, "NVSwitch：900 GB/s 全互联", 10, "middle", "bold", PURPLE)
    for g in range(8):
        f.rect(nx + 20 + g * 30, ty + 100, 26, 22, "#DCEBFA", BLUE, 1, 3)
        T(nx + 33 + g * 30, ty + 115, f"{g}", 9.5, "middle", "bold", BLUE)
        f.line(nx + 33 + g * 30, ty + 86, nx + 33 + g * 30, ty + 100, PURPLE, 0.8)
    T(nx + 140, ty + 146, "TP（每层都要通信）放这里", 10, "middle", "bold", GREEN)
    T(nx + 140, ty + 162, "同号卡接同一叶交换机（rail）", 9.5, "middle", color=MUTED)
f.pipe(352, ty + 112, 46, 6, GRAY)
T(375, ty + 100, "IB", 10, "middle", "bold", GRAY)
T(375, ty + 196, "IB 400 Gb/s ≈ 50 GB/s / 卡", 10.5, "middle", "bold", GRAY)
p_, M = 8, 14
vol = 2 * (p_ - 1) / p_ * M
TX = 860
T(TX - 120, ty + 50, "同步一次 7B 梯度（估算：理想带宽，不计延迟）", 11, weight="bold")
for k, (nm, bw, col) in enumerate([("NVLink 900 GB/s", 900, GREEN), ("H800 NVLink 400", 400, ORANGE), ("IB 50 GB/s", 50, RED)]):
    t_ms = vol / bw * 1000
    T(TX, ty + 78 + k * 30, nm, 10.5, "end", "bold")
    hbar(TX + 8, ty + 66 + k * 30, t_ms, 490, 230, col, f"{t_ms:.0f} ms")
T(TX - 120, ty + 172, "→ TP 放节点内；EP / PP / DP 跨节点；DeepSeek-V3 每 token 最多路由 4 个节点", 10, color=MUTED)
y = y0 + H + 20

# ================= ③ ZeRO + TP/SP =================
H = 430
y0 = y
y = f.section(y, H, "③ 切模型：ZeRO-3 每卡 112 → 14 GB（通信 1.5×）；TP 切矩阵，每层前向 2 次 AllReduce",
              "SYS.4.3 · SYS.4.4 · SYS.4.9 · SYS.4.10")
T(60, y + 6, "混合精度 Adam：每参数 16 B = 参数 2 + 梯度 2 + FP32 主权重 4 + 两个动量 8；N_{d} = 8 卡", 12, weight="bold")
Psi, Nd = 7, 8
stages = [("DP（每卡全量）", 2 * Psi, 2 * Psi, 12 * Psi),
          ("ZeRO-1 切优化器", 2 * Psi, 2 * Psi, 12 * Psi / Nd),
          ("ZeRO-2 + 切梯度", 2 * Psi, 2 * Psi / Nd, 12 * Psi / Nd),
          ("ZeRO-3 / FSDP + 切参数", 2 * Psi / Nd, 2 * Psi / Nd, 12 * Psi / Nd)]
SX, SCL = 230, 3.2
for k, (nm, a, b, c) in enumerate(stages):
    yy = y + 22 + k * 30
    T(SX - 8, yy + 14, nm, 11, "end", "bold")
    x = SX
    for v, col in ((a, "#8A94A6"), (b, ORANGE), (c, RED)):
        f.rect(x, yy, v * SCL, 18, col, "#FFFFFF", 0.6, 2)
        x += v * SCL
    tot = a + b + c
    T(x + 6, yy + 14, f"{tot:.1f} GB", 11, "start", "bold", RED if tot > 80 else GREEN)
f.line(SX + 80 * SCL, y + 16, SX + 80 * SCL, y + 140, RED, 1.2, dash=True)
T(SX + 80 * SCL + 4, y + 150, "一张卡 80 GB", 10, "start", "bold", RED)
for k, (nm, col) in enumerate((("参数", "#8A94A6"), ("梯度", ORANGE), ("Adam 状态", RED))):
    f.rect(SX + k * 90, y + 146, 12, 10, col, "none", 0, 2)
    T(SX + 16 + k * 90, y + 155, nm, 10)
T(SX, y + 180, "代价：ZeRO-3 前向多一次 AllGather 取参数 → 通信是 DP 的 1.5×", 10.5, "start", "bold", DARK)
T(SX, y + 198, "FSDP2 按参数 DTensor 分片；ZeRO++ / HSDP 节点内分片、节点间复制", 10, "start", color=MUTED)
# TP 矩阵切分
tx = 790
T(tx, y + 6, "TP：MLP 的 A 按列切、B 按行切（2 卡）", 12, weight="bold")
my = y + 30
f.rect(tx, my + 20, 34, 60, *KIND["emb"], 1.2)
T(tx + 17, my + 54, "X", 12, "middle", "bold")
for r in range(2):
    f.rect(tx + 54, my + r * 56, 26, 50, LIGHT[r], PAL[r], 1.2)
    T(tx + 67, my + 30 + r * 56, f"A{r + 1}", 10.5, "middle", "bold", PAL[r])
    f.arrow(tx + 82, my + 25 + r * 56, tx + 100, my + 25 + r * 56, INK, 1)
    T(tx + 124, my + 29 + r * 56, "GeLU", 9.5, "middle", color=MUTED)
    f.rect(tx + 148, my + 12 + r * 56, 50, 26, LIGHT[r], PAL[r], 1.2)
    T(tx + 173, my + 29 + r * 56, f"B{r + 1}", 10.5, "middle", "bold", PAL[r])
    f.arrow(tx + 200, my + 25 + r * 56, tx + 246, my + 50, INK, 1)
f.plus(tx + 258, my + 52)
T(tx + 258, my + 80, "AllReduce", 10, "middle", "bold", RED)
f.arrow(tx + 270, my + 52, tx + 300, my + 52)
f.rect(tx + 302, my + 22, 30, 60, *KIND["emb"], 1.2)
T(tx + 317, my + 56, "Z", 12, "middle", "bold")
T(tx + 100, my + 130, "中间不通信，只在 B 之后求和一次", 10, "middle", color=MUTED)
T(tx, my + 160, "SP：LayerNorm / Dropout 段沿序列切，AllReduce 拆成", 10.5, color=DARK)
T(tx, my + 176, "RS + AG，激活再降 TP 倍；Async TP 把它与 GEMM 分块重叠", 10.5, color=DARK)
# M4 推理侧 TP 融合
fy = y + 222
dashed_h(fy - 8)
T(60, fy + 12, "超节点上通信已经很快，剩下的串行步骤才是关键路径（M4 推理；灰 = 原时延）", 12, weight="bold")
items = [("QK GEMM epilogue 融合 RMSNorm / RoPE / FP8 / KV 写入", "端到端 −8%", 8, GREEN),
         ("2 层前瞻 indexer 挪到独立设备组", "时延 −10%，吞吐损失 <2%", 10, GREEN),
         ("all-reduce → 16 B 带 epoch 标签记录直推对端", "megakernel 内无 barrier、无 NCCL", 0, BLUE)]
for k, (nm, eff, pct, col) in enumerate(items):
    yy = fy + 26 + k * 26
    T(470, yy + 13, nm, 10.5, "end", "bold")
    if pct:
        f.rect(480, yy, 200, 16, "#E5E7EB", "none", 0, 3)
        f.rect(480, yy, 200 * (1 - pct / 100), 16, col, "none", 0, 3, op=0.85)
    T(690 if pct else 480, yy + 13, eff, 10.5, "start", "bold", col)
fw = fy + 112
T(60, fw + 12, "框架：", 11.5, weight="bold")
f.chain(110, fw, ["Megatron-Core：TP/SP/PP/CP/EP 五维", "DeepSpeed：ZeRO 家族 + Ulysses", "TorchTitan：FSDP2 + compile + Float8",
                  "nanotron：教学 3D 并行"], GRAY, gap=14, size=10.5)
y = y0 + H + 20

# ================= ④ CP + EP =================
H = 462
y0 = y
y = f.section(y, H, "④ 切序列和专家：Ring 传 KV、Ulysses 换成切头；EP 的热点专家实时复制，max/mean 1.48 → 1.18",
              "SYS.4.6 · SYS.4.7 · SYS.4.8 · SYS.5.3 · SYS.5.4")
T(60, y + 6, "一条长序列切成 4 段放 4 张卡（颜色 = 段）", 12, weight="bold")
cy = y + 30
for g in range(4):
    cx = 90 + g * 70
    f.rect(cx, cy + 20, 50, 20, LIGHT[g], PAL[g], 1.2, 3)
    T(cx + 25, cy + 34, f"Q{g}", 10, "middle", "bold", PAL[g])
    f.rect(cx, cy + 44, 50, 20, LIGHT[(g + 1) % 4], PAL[(g + 1) % 4], 1.2, 3, dash=True)
    T(cx + 25, cy + 58, f"KV{(g + 1) % 4}", 10, "middle", "bold", PAL[(g + 1) % 4])
    T(cx + 25, cy + 12, f"卡{g}", 9.5, "middle", color=MUTED)
f.curve(330, cy + 54, 100, cy + 70, bend=-30, color=GRAY, sw=1.2)
for g in range(3):
    f.arrow(90 + g * 70 + 52, cy + 54, 90 + (g + 1) * 70 - 2, cy + 54, GRAY, 1)
T(210, cy + 110, "Ring：Q 不动，KV 每步往左传一格，4 步看全；传输与计算重叠", 10.5, "middle", "bold", BLUE)
T(210, cy + 126, "GQA 只传压缩 K/V，128K 以上通信可 100% 被掩盖", 10, "middle", color=MUTED)
ux = 440
T(ux, cy + 4, "Ulysses：All-to-All 把“切序列”换成“切头”", 11, weight="bold")
for g in range(4):
    for h_ in range(4):
        f.rect(ux + h_ * 14, cy + 16 + g * 14, 12, 12, LIGHT[g], PAL[g], 0.6)
        f.rect(ux + 110 + g * 14, cy + 16 + h_ * 14, 12, 12, LIGHT[g], PAL[g], 0.6)
f.arrow(ux + 62, cy + 44, ux + 104, cy + 44, ORANGE, 1.2, "A2A")
T(ux + 28, cy + 84, "行 = 卡，列 = 头", 9.5, "middle", color=MUTED)
T(ux + 138, cy + 84, "每卡全序列 × 1 头", 9.5, "middle", color=MUTED)
T(ux, cy + 110, "要求头数 ÷ CP 度：kv_heads = 4 时 16 卡不行", 10.5, "start", "bold", RED)
T(ux, cy + 126, "→ 混合 CP：Ulysses 4 × Ring 4", 10.5, "start", "bold", GREEN)
zx = 820
T(zx, cy + 4, "因果 mask 下等长切分不均", 11, weight="bold")
for g in range(8):
    hgt = (g + 1) * 9
    owner = [0, 1, 2, 3, 3, 2, 1, 0][g]
    f.rect(zx + g * 22, cy + 96 - hgt, 18, hgt, LIGHT[owner], PAL[owner], 0.8)
T(zx + 88, cy + 110, "zigzag：每卡拿一头一尾（颜色 = 卡）", 10, "middle", color=MUTED)
T(zx, cy + 128, "MagiSparse 按真实计算量切：", 10.5, "start", "bold")
T(zx + 170, cy + 128, "1.208 → 1.051", 10.5, "start", "bold", GREEN)
# EP
ey = y + 192
dashed_h(ey - 6)
T(60, ey + 12, "EP：token 经 All-to-All 发到专家卡，算完 combine 回来；单个 micro-batch 的热点 = 尾延迟", 12, weight="bold")
loads = [9, 3, 4, 2, 3, 2, 5, 4]
mean_r = sum(loads) / 4
ranks = [[0, 1], [2, 3], [4, 5], [6, 7]]
ecol = ["#D92D20", "#E0893A", "#3F86CC", "#5B9BD5", "#3E9A5C", "#7CC68F", "#7C5CC4", "#A78BDB"]


def rank_bars(x, y_, layout, title, col):
    T(x + 110, y_, title, 11, "middle", "bold", col)
    mx = 0
    for r, parts in enumerate(layout):
        h0 = 0
        for e, v in parts:
            f.rect(x + r * 56, y_ + 110 - (h0 + v) * 7, 40, v * 7, ecol[e], "#FFFFFF", 0.8)
            if v >= 2:
                T(x + r * 56 + 20, y_ + 110 - (h0 + v / 2) * 7 + 4, f"E{e}", 8.5, "middle", "bold", "#FFFFFF")
            h0 += v
        mx = max(mx, h0)
        T(x + r * 56 + 20, y_ + 104 - h0 * 7, f"{h0:g}", 10, "middle", "bold")
        T(x + r * 56 + 20, y_ + 124, f"rank{r}", 9, "middle", color=MUTED)
    f.line(x - 4, y_ + 110 - mean_r * 7, x + 220, y_ + 110 - mean_r * 7, GRAY, 0.8, dash=True)
    return mx


base = [[(e, loads[e]) for e in rk] for rk in ranks]
m0 = rank_bars(90, ey + 32, base, "不复制（示意负载）", RED)
ultra = [[(0, 4.5), (1, 3)], [(2, 4), (3, 2), (0, 2.25)], [(4, 3), (5, 2), (0, 2.25)], [(6, 5), (7, 4)]]
m1 = rank_bars(400, ey + 32, ultra, "UltraEP：E0 当场复制 2 份", GREEN)
T(330, ey + 130, "→", 20, "middle", "bold")
rx = 720
T(rx, ey + 36, "max/mean（M4 课冒烟：8 专家、4 rank、1 冗余槽）", 11, weight="bold")
for k, (nm, v, col) in enumerate([("不复制", 1.48, RED), ("EPLB 按历史", 1.33, ORANGE), ("UltraEP 按当下", 1.18, GREEN)]):
    T(rx + 96, ey + 64 + k * 26, nm, 10.5, "end", "bold")
    hbar(rx + 104, ey + 51 + k * 26, v - 1, 0.5, 200, col, f"{v:.2f}")
T(rx, ey + 150, "权重在 attention 前向期间异步发，expert GEMM 前才等", 10, color=MUTED)
T(rx, ey + 166, "副本梯度用 DMA copy engine 归约，不占 SM", 10, color=MUTED)
T(rx, ey + 182, "DeepEP：NVLink+RDMA 吞吐 kernel / 纯 RDMA 低延迟 kernel", 10, color=MUTED)
T(rx, ey + 198, "算法 bias 只管平均；容量因子截断会丢 token", 10, color=MUTED)
y = y0 + H + 20

# ================= ⑤ PP 调度 =================
H = 470
y0 = y
y = f.section(y, H, "⑤ 流水线：p = 4、m = 8 时 GPipe 与 1F1B 气泡都是 27.3%，但 1F1B 只压 4 份激活",
              "SYS.4.5")


def simulate(p, m, kind):
    order = []
    for s in range(p):
        if kind == "gpipe":
            ops = [("F", i) for i in range(m)] + [("B", i) for i in range(m)]
        else:
            w = min(p - 1 - s, m)
            ops = [("F", i) for i in range(w)]
            fi, bi = w, 0
            while bi < m:
                if fi < m:
                    ops.append(("F", fi))
                    fi += 1
                ops.append(("B", bi))
                bi += 1
        order.append(ops)
    done, free, sched = {}, [0] * p, [[] for _ in range(p)]
    ptr = [0] * p
    progress = True
    while progress:
        progress = False
        for s in range(p):
            while ptr[s] < len(order[s]):
                op, i = order[s][ptr[s]]
                deps = [(s - 1, "F", i)] if op == "F" and s else []
                if op == "B":
                    deps = [(s, "F", i)] + ([(s + 1, "B", i)] if s < p - 1 else [])
                if not all(d in done for d in deps):
                    break
                st = max([free[s]] + [done[d] for d in deps])
                dur = 1 if op == "F" else 2
                done[(s, op, i)] = st + dur
                sched[s].append((op, i, st, dur))
                free[s] = st + dur
                ptr[s] += 1
                progress = True
    return sched, max(free)


def inflight(sched_s):
    ev = sorted([(st, 1) for op, i, st, d in sched_s if op == "F"] + [(st + d, -1) for op, i, st, d in sched_s if op == "B"])
    c = mx = 0
    for _, dv in ev:
        c += dv
        mx = max(mx, c)
    return mx


p_, m_ = 4, 8
for k, (kind, nm) in enumerate([("gpipe", "GPipe：先全前向再全反向"), ("1f1b", "1F1B：warm-up 后前反向交替")]):
    sched, tot = simulate(p_, m_, kind)
    gx, gy, u = 110 + k * 560, y + 8, 13
    T(gx, gy, nm, 12, weight="bold", color=RED if k == 0 else GREEN)
    for s in range(p_):
        T(gx - 6, gy + 26 + s * 22, f"段{s}", 9.5, "end", color=MUTED)
        f.rect(gx, gy + 12 + s * 22, tot * u, 18, "#FDE2E1", "none", 0, 0)
        for op, i, st, d in sched[s]:
            col = BLUE if op == "F" else GREEN
            f.rect(gx + st * u, gy + 12 + s * 22, d * u, 18, LIGHT[0] if op == "F" else LIGHT[2], col, 0.8)
            T(gx + st * u + d * u / 2, gy + 25 + s * 22, f"{i}", 9, "middle", "bold", col)
    busy = m_ * 3
    T(gx, gy + 118, f"总 {tot} 单位，每段忙 {busy}：气泡 {(tot - busy) / tot * 100:.1f}%", 11, "start", "bold", RED)
    T(gx, gy + 136, f"段 0 同时压着 {inflight(sched[0])} 份激活", 11, "start", "bold", RED if k == 0 else GREEN)
T(110, y + 182, "蓝 = 前向 F（1 单位），绿 = 反向 B（2 单位），粉底 = 空闲气泡；数字 = micro-batch 编号", 10, color=MUTED)
by = y + 200
dashed_h(by - 6)
T(60, by + 12, "气泡比 = (p−1)/(m+p−1)；后续调度继续压气泡、并用计算掩盖 EP 通信", 12, weight="bold")
rows = [("GPipe / 1F1B", 27.3, RED, "理论 27.3%，课程冒烟 27.3%"), ("Interleaved（每卡 2 个虚拟段）", 15.8, ORANGE, "理论 15.8%，冒烟 16.0%"),
        ("Zero-Bubble（B 拆 B + W 填缝）", 1.5, GREEN, "理论上接近零（示意）")]
for k, (nm, v, col, note) in enumerate(rows):
    yy = by + 28 + k * 26
    T(330, yy + 13, nm, 10.5, "end", "bold")
    hbar(338, yy, v, 30, 260, col, f"{v:g}%")
    T(680, yy + 13, note, 10, color=MUTED)
cy = by + 112
T(60, cy + 12, "M4 combined-1F1B（PP=4、VPP=2、8 micro-batch）：A 的前向与 B 的反向双流重叠", 11, weight="bold")
for k, (nm, v, col) in enumerate([("串行 F 再 B", 5.311, RED), ("F&B 双流重叠", 3.128, GREEN)]):
    T(240, cy + 40 + k * 24, nm, 10.5, "end", "bold")
    hbar(248, cy + 28 + k * 24, v, 5.311, 380, col, f"{v} ms / 层")
T(780, cy + 52, "EP All-to-All 藏进另一条流的计算里", 10.5, "start", "bold", GREEN)
y = y0 + H + 20

# ================= ⑥ 负载均衡 =================
H = 400
y0 = y
y = f.section(y, H, "⑥ 按计算量均衡，不按 token 数：ViT 拆出后气泡 58% → 16%，max/mean 2.26 → 1.47",
              "SYS.5.1 · SYS.5.2 · SYS.5.5")
T(60, y + 6, "同样 8,192 token，注意力代价 ∝ 长度²", 12, weight="bold")
for k, (nm, segs, col) in enumerate([("1 条 8,192", [8192], RED), ("8 条 1,024", [1024] * 8, GREEN)]):
    yy = y + 24 + k * 40
    T(140, yy + 15, nm, 10.5, "end", "bold", col)
    x = 150
    for s_ in segs:
        f.rect(x, yy, s_ / 8192 * 300, 20, LIGHT[0], BLUE, 0.8, 2)
        x += s_ / 8192 * 300
    cost = sum(s_ ** 2 for s_ in segs) / 1024 ** 2
    T(460, yy + 15, f"Σs² = {cost:g}M", 11, "start", "bold", col)
T(150, y + 104, "按 Σs 分卡看起来一样，按 Σs² 差 8×：分卡要估 Σ(a·s + b·s²)", 10.5, "start", "bold", DARK)
T(150, y + 122, "packing + varlen（cu_seqlens）去掉 padding；8 卡 MFU < 25% 常因没开", 10, color=MUTED)
vx = 640
T(vx, y + 6, "ViT 负载随图片大小剧变：放进 PP 第 0 段 vs 拆出来（粉 = 气泡）", 12, weight="bold")
for k, (nm, tot, bub, col) in enumerate([("耦合（ViT 在 stage 0）", 427.65, 58.0, RED), ("解耦（先算全部视觉前向）", 227.08, 16.1, GREEN)]):
    yy = y + 30 + k * 40
    T(vx + 160, yy + 14, nm, 10.5, "end", "bold", col)
    w = tot / 427.65 * 190
    f.rect(vx + 168, yy, w * (1 - bub / 100), 20, col, "none", 0, 3, op=0.85)
    f.rect(vx + 168 + w * (1 - bub / 100), yy, w * bub / 100, 20, "#FDE2E1", RED, 0.8, 3)
    T(vx + 174 + w, yy + 15, f"{tot} ms · 气泡 {bub}%", 10.5, "start", "bold", col)
T(vx, y + 122, "ViT 计算与参数 AG / 梯度 RS 重叠，AG/RS 暴露 0", 10, color=MUTED)
ly = y + 150
dashed_h(ly - 6)
T(60, ly + 12, "ViT 三级均衡（8 rank、20 步真实尺寸）：每一级都可单独开关", 12, weight="bold")
lv = [("按位置", 2.26, RED, "大样本 95% 落 rank 0"), ("① DP 级：按估计代价预分配", 1.775, ORANGE, "只交换元数据；按 step 轮换后 15%"),
      ("② 图像级 LPT（代价线性 p）", 1.518, BLUE, "最小堆：最重的图搬到最轻的卡"),
      ("② 图像级 LPT（代价 p + αp²）", 1.466, GREEN, "二次项反映注意力开销"), ("③ token 级虚拟 ViT-CP", 0, PURPLE, "尾部严重度超阈值才开，兜极端尾巴")]
for k, (nm, v, col, note) in enumerate(lv):
    yy = ly + 28 + k * 28
    T(330, yy + 13, nm, 10.5, "end", "bold", col)
    if v:
        hbar(338, yy, v - 1, 1.26, 300, col, f"{v:g}")
    T(700, yy + 13, note, 10, color=MUTED)
T(700, ly + 178, "CP 复制权重的梯度要按 CP 度缩放：不缩放误差 3e-2", 10, "start", "bold", RED)
y = y0 + H + 20

# ================= ⑦ 显存 =================
H = 272
y0 = y
y = f.section(y, H, "⑦ 显存：M4 选重算不选 offload（offload 抢 MoE 的 RDMA 带宽）；张量用完即放，峰值 6.4 → 4.1 MiB",
              "SYS.6.1 · SYS.6.2")
T(60, y + 6, "反向要用的激活（课程冒烟）", 12, weight="bold")
for k, (nm, v, col, note) in enumerate([("全量保存", 4.9, RED, "计算 6N"), ("选择性重算", 1.7, ORANGE, "只重算注意力核心"),
                                        ("全量重算", 0.3, GREEN, "计算 6N → 8N")]):
    yy = y + 22 + k * 26
    T(150, yy + 13, nm, 10.5, "end", "bold")
    hbar(158, yy, v, 4.9, 200, col, f"{v} MiB")
    T(430, yy + 13, note, 10, color=MUTED)
T(60, y + 118, "激活 offload：PCIe host↔device 搬运", 10.5, "start", "bold", RED)
f.pipe(60, y + 140, 160, 8, RED, "")
f.pipe(260, y + 140, 160, 8, ORANGE, "")
T(140, y + 162, "激活 offload", 10, "middle", color=RED)
T(340, y + 162, "MoE dispatch/combine RDMA", 10, "middle", color=ORANGE)
T(240, y + 186, "抢同一份互联与内存带宽 → 选重算", 10.5, "middle", "bold", RED)
mx = 640
T(mx, y + 6, "手写 MoE MLP 的显存时间线（示意形状，峰值为实测）", 12, weight="bold")
import random
rng = random.Random(2)
for k, (nm, peak, col, rel) in enumerate([("留到 step 结束才释放", 6.4, RED, False), ("最后一次使用后立即释放", 4.1, GREEN, True)]):
    yy = y + 30 + k * 66
    T(mx, yy + 8, nm, 10.5, "start", "bold", col)
    pts = []
    for i in range(41):
        t = i / 40
        v = peak * (math.sin(t * math.pi) ** (0.6 if not rel else 1.4)) * (0.92 + 0.08 * rng.random())
        pts.append(f"{mx + i * 7:.1f},{yy + 56 - v * 7:.1f}")
    f.path("M" + " L".join(pts), col, 1.6)
    f.line(mx, yy + 56, mx + 280, yy + 56, GRAY, 0.8)
    T(mx + 290, yy + 56 - peak * 7 + 4, f"峰值 {peak} MiB", 11, "start", "bold", col)
T(mx, y + 176, "冷却阶段限制 host 提交前瞻：上限 1 时挂起 buffer 1 个，不限 11 个", 10, color=MUTED)
T(mx, y + 192, "expandable segments 降碎片，但跨进程共享代价变高（→ ckpt 走 /dev/shm）", 10, color=MUTED)
y = y0 + H + 20

# ================= ⑧ 容错 =================
H = 452
y0 = y
y = f.section(y, H, "⑧ 容错：每次故障损失 = 发现 + 诊断 + 重启 + 重载，每个手段只压一段；三项叠加 ETTR 0.70 → 0.92",
              "SYS.7.1–SYS.7.8")
T(60, y + 6, "Llama 3：16,384 张 H100、54 天中断 466 次（419 次意外）≈ 0.32 次/小时，平均 3 小时停一次", 12, weight="bold", color=RED)
lam = 0.32 / 60


def ettr(F, s_min):
    d = math.sqrt(2 * s_min / lam)
    return d, (d / (d + s_min) - lam * d / 2) / (1 + lam * F)


segs = [("发现", PURPLE), ("诊断", RED), ("重启", ORANGE), ("重载", BLUE)]
cases = [("基线（假设分钟数）", [5, 30, 15, 5], 60), ("三项改进叠加", [1, 5, 3, 1], 5)]
fx, fs = 230, 9.5
for k, (nm, parts, stall) in enumerate(cases):
    yy = y + 28 + k * 44
    T(fx - 8, yy + 14, nm, 11, "end", "bold", RED if k == 0 else GREEN)
    x = fx
    for (lab, col), v in zip(segs, parts):
        f.rect(x, yy, v * fs, 20, col, "#FFFFFF", 0.8, 2, op=0.85)
        if v * fs > 34:
            T(x + v * fs / 2, yy + 14, f"{lab} {v}", 9.5, "middle", "bold", "#FFFFFF")
        x += v * fs
    d, e = ettr(sum(parts), stall / 60)
    T(x + 8, yy + 14, f"F = {sum(parts)} 分钟，保存停顿 {stall} s → Δ* = {d:.1f} 分钟，ETTR = {e:.2f}", 10.5, "start", "bold",
      RED if k == 0 else GREEN)
T(fx, y + 112, "ETTR ≈ (Δ/(Δ+s) − λΔ/2) / (1 + λF)，Δ* ≈ √(2s/λ)；单独任一项到不了 0.9", 10.5, color=DARK)
ty = y + 132
dashed_h(ty - 4)
T(60, ty + 16, "谁压哪一段", 12, weight="bold")
tools = [("三层遥测", "硬件 / 通信中间件 / 应用全局时钟", 0), ("Agent + 专家 skills", "查指标、读日志、跨层交叉验证", 1),
         ("MGraph 依赖图", "关键路径找根因，what-if 估收益", 1), ("快速重启", "预编译镜像、共享 Triton 缓存、page cache 预取", 2),
         ("两阶段 checkpoint", "先拷 pinned /dev/shm 再后台写盘", 3)]
for k, (nm, sub, seg) in enumerate(tools):
    yy = ty + 30 + k * 30
    lab, col = segs[seg]
    f.rect(60, yy, 150, 22, "#FFFFFF", col, 1.2, 11)
    T(135, yy + 15, nm, 10.5, "middle", "bold", col)
    T(220, yy + 15, sub, 10, color=MUTED)
    f.arrow(470, yy + 11, 500, yy + 11, col, 1.2)
    f.rect(504, yy + 2, 48, 18, col, "none", 0, 3, op=0.85)
    T(528, yy + 15, lab, 10, "middle", "bold", "#FFFFFF")
T(60, ty + 194, "误区：异步保存只降 s、不缩短 Δ，收益基本拿不到", 10, "start", "bold", RED)
# MGraph 小图
gx, gy = 640, ty + 20
T(gx, gy, "MGraph：等待最久的 rank 往往是受害者", 11, weight="bold")
for r in range(4):
    yy = gy + 18 + r * 26
    T(gx + 40, yy + 13, f"rank{r}", 9.5, "end", color=MUTED)
    comp = 60 if r != 2 else 150
    f.rect(gx + 46, yy, comp, 18, BLUE if r != 2 else RED, "none", 0, 3, op=0.8)
    wait = 150 - comp
    if wait:
        f.rect(gx + 46 + comp, yy, wait, 18, "#F3F4F6", "#C3C9D3", 0.6, 3, dash=True)
        T(gx + 46 + comp + wait / 2, yy + 13, "等", 9, "middle", color=MUTED)
    f.rect(gx + 200, yy, 40, 18, PURPLE, "none", 0, 3, op=0.7)
f.line(gx + 198, gy + 14, gx + 198, gy + 122, RED, 1.2, dash=True)
T(gx + 200, gy + 136, "AllReduce", 9.5, "middle", color=PURPLE)
T(gx + 250, gy + 46, "rank2 是根因（慢卡）", 10.5, "start", "bold", RED)
T(gx + 250, gy + 64, "其余 3 个在等：受害者", 10.5, "start", color=MUTED)
T(gx + 250, gy + 88, "what-if：把 rank2 时延重置为", 10, "start", color=MUTED)
T(gx + 250, gy + 104, "健康基线 → step 可省多少", 10, "start", color=MUTED)
ky = ty + 196
T(640, ky, "续训排雷", 11, weight="bold")
f.chain(640, ky + 10, ["合并 FSDP 权重", "5 秒健康门禁（拦约 90%）", "恢复优化器 / RNG / 数据游标"], GREEN, gap=14, size=10)
T(640, ky + 56, "DCP / dist-ckpt 带元数据，可换并行度重分片；弹性训练重组并行组，SDC 查梯度范数", 10, color=MUTED)
y = y0 + H + 20

y = lineage_panel(f, y, "SYS2", "⑨")
finish(f, y, "SYS2",
       "账本：Ring 2(p−1)/p·M = 24.5 GB · NVLink 27 ms / IB 490 ms（估算）· 16 B/参数，7B DP 112 GB → ZeRO-3 14 GB · 气泡 27.3% / 15.8% · "
       "F&B 3.128 vs 5.311 ms · EP 1.48 → 1.33 → 1.18 · CP 1.208 → 1.051 · ViT 58.0% → 16.1%、2.26 → 1.466 · 激活 4.9 / 1.7 / 0.3 MiB · "
       "峰值 6.4 → 4.1 MiB · λ = 0.32/h，Δ* 19.4 → 5.6 分钟，ETTR 0.70 → 0.92 · −8% / −10%")

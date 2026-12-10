"""INF2 推理服务：引擎调度、KV Cache 管理与 PD 分离（INF.4–INF.6）。
数字照抄 map.json；屋脊时间模型（读权重 25 ms、每 token 算 0.0244 ms）、槽位排程、前缀会话、注意力分布、SSD 带宽 7 GB/s、
combine 斜率等为示意，图上标“示意 / 估算 / 本例算得”。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

FID = "INF2"
GRAY = "#8A94A6"
GRAYF, GRAYS = KIND["gray"]
f, y = start(FID, "贯穿例子：8 卡集群接多轮 Agent 请求（4K 入、256 出、QPS 12），30 人 decode 时插进一个 8K prompt")

y = graph_panel(
    f, y, FID, "① 图谱：调度管“这一步谁上车”，KV 管“显存放谁”；单机撑不住就把 KV 沉到 SSD、把 P/D 与 A/F 拆到不同机器",
    lanes=[("集群 · 拆分部署", 0, 1), ("单机 · 调度", 1, 2), ("引擎与接口", 2, 3), ("单机 · KV 显存", 3, 4),
           ("KV 驱逐与下沉 SSD", 4, 5)],
    pos={"INF.6.1": (0, 0), "INF.6.2": (0, 1), "INF.6.3": (0, 2), "INF.6.4": (0, 3),
         "INF.4.5": (1, 0), "INF.4.3": (1, 1), "INF.4.2": (1, 2), "INF.4.4": (1, 3),
         "INF.4.7": (2, 0), "INF.4.1": (2, 1), "INF.4.6": (2, 3),
         "INF.5.1": (3, 0), "INF.5.2": (3, 1), "INF.5.3": (3, 2), "INF.5.4": (3, 3),
         "INF.5.7": (4, 1), "INF.5.5": (4, 2), "INF.5.6": (4, 3)},
    edges=[("INF.6.1", "INF.4.5", "以 goodput 为目标", "use"), ("INF.4.3", "INF.6.1", "高并发 → 物理拆开", "evo"),
           ("INF.4.3", "INF.4.2", "切片混批防卡顿", "solve"), ("INF.4.4", "INF.4.2", "同 batch 混多 LoRA", "use"),
           ("INF.4.1", "INF.4.2", "vLLM 默认调度", "use"), ("INF.4.1", "INF.4.7", "统一出口", "pair"),
           ("INF.4.1", "INF.5.2", "vLLM 的核心", "use"), ("INF.4.1", "INF.5.3", "SGLang 的核心", "use"),
           ("INF.5.2", "INF.5.1", "消除碎片", "solve"), ("INF.5.3", "INF.5.2", "块哈希复用", "use"),
           ("INF.5.3", "INF.5.4", "扩到集群 KV 池", "evo"), ("INF.5.4", "INF.5.5", "整段 → 只读选中块", "evo"),
           ("INF.5.7", "INF.5.5", "驱逐不可逆 → 留 SSD", "evo"), ("INF.5.6", "INF.5.5", "藏 SSD 延迟", "solve"),
           ("INF.6.1", "INF.6.2", "decode 内再拆 A/F", "evo"), ("INF.6.2", "INF.6.3", "流水与均衡", "use"),
           ("INF.6.3", "INF.6.4", "EP 宽度定瓶颈", "use")],
    cols=5, rows=4, card_w=178, row_gap=62, ids="INF.4–INF.6 · 18 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def axes(x0, y0, w, h):
    f.line(x0, y0 + h, x0 + w, y0 + h, GRAY)
    f.line(x0, y0, x0, y0 + h, GRAY)


def improve(yy, items):
    f.line(48, yy - 14, 1152, yy - 14, "#D5DAE1", 1, dash=True)
    H(60, yy + 4, items[0])
    for k, (nm, what, eff, col_) in enumerate(items[1:]):
        by_ = yy + 18 + k * 30
        f.rect(60, by_, 168, 22, col_, "none", 0, 11, op=0.14)
        N(70, by_ + 15, nm, col_, 10.5, weight="bold")
        N(240, by_ + 15, what, INK, 10.5)
        N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
    return yy + 18 + (len(items) - 1) * 30


# ================= ② 调度 =================
T_W, T_TOK, T_CH = 25.0, 200.0 / 8192, 1.5


def step_ms(n, chunked=False):
    return max(T_W, n * T_TOK) + (T_CH if chunked else 0)


H2 = 1058
y0 = y
c = f.section(y, H2, "② 调度：decode 步本来就“读权重”封顶，塞一片 512 几乎白算；一口吞 8K 才让 30 个用户卡 200 ms",
              "INF.4.2 · INF.4.3 · INF.6.1 · INF.4.5")
REQ = [("A", 3), ("B", 8), ("C", 4), ("D", 6), ("E", 5), ("F", 2), ("G", 7), ("H", 4), ("I", 6), ("J", 3), ("K", 5), ("L", 4)]
PAL = ["#F4A261", "#7FB3E0", "#8CCB9B", "#C9A7E8", "#F2C14E", "#E98FA8", "#6FC2C0", "#B7B7B7", "#E9A06B", "#9DB4F0", "#A7D58C", "#E6A3D3"]
NS, NT, CW, CH = 4, 16, 24, 18


def slots_static():
    grid = [[None] * NT for _ in range(NS)]
    t, i = 0, 0
    while i < len(REQ) and t < NT:
        batch = REQ[i:i + NS]
        dur = max(n for _, n in batch)
        for s, (nm, n) in enumerate(batch):
            for k in range(dur):
                if t + k < NT:
                    grid[s][t + k] = (i + s, k < n)
        t += dur
        i += NS
    return grid


def slots_cont():
    grid = [[None] * NT for _ in range(NS)]
    free = [0] * NS
    for i, (nm, n) in enumerate(REQ):
        s = min(range(NS), key=lambda q: free[q])
        if free[s] >= NT:
            break
        for k in range(n):
            if free[s] + k < NT:
                grid[s][free[s] + k] = (i, True)
        free[s] += n
    return grid


def draw_slots(x0, yy0, grid, title, col):
    H(x0 - 40, yy0 - 8, title, col, 11.5)
    done = idle = 0
    for s in range(NS):
        N(x0 - 6, yy0 + s * (CH + 3) + 13, f"槽{s + 1}", MUTED, 9.5, "end")
        for t in range(NT):
            cc = grid[s][t]
            xx, yy = x0 + t * CW, yy0 + s * (CH + 3)
            if cc is None:
                f.rect(xx, yy, CW - 2, CH, "#FFFFFF", "#D5D9E0", 0.6, 3)
            elif cc[1]:
                f.rect(xx, yy, CW - 2, CH, PAL[cc[0]], "#FFFFFF", 0.6, 3)
                if t == 0 or grid[s][t - 1] is None or grid[s][t - 1][0] != cc[0]:
                    f.text(xx + (CW - 2) / 2, yy + 13, REQ[cc[0]][0], 10, "middle", "bold", "#fff", halo=False)
                end = t == NT - 1 or grid[s][t + 1] is None or grid[s][t + 1][0] != cc[0] or not grid[s][t + 1][1]
                if end and sum(1 for q in grid[s][:t + 1] if q and q[0] == cc[0] and q[1]) == REQ[cc[0]][1]:
                    done += 1
            else:
                idle += 1
                f.rect(xx, yy, CW - 2, CH, "#FDE2E1", RED, 0.8, 3)
                f.line(xx + 3, yy + CH - 3, xx + CW - 5, yy + 3, RED, 0.7)
    return done, idle


X0 = 100
H(60, c + 8, "a. 迭代级调度：每个 decode 步重组 batch（12 个请求，格 = 一步一个 token，示意）")
ds, is_ = draw_slots(X0, c + 44, slots_static(), "静态 batch：4 个一组，等最长的 B 跑完才换人", RED)
dc, ic = draw_slots(X0, c + 160, slots_cont(), "迭代级：谁跑完谁退出，下一步就有新请求补位", GREEN)
for t in range(0, NT + 1, 4):
    N(X0 + t * CW, c + 262, f"{t}", MUTED, 9.5, "middle")
N(X0 + NT * CW / 2, c + 278, "decode 步 →", MUTED, 10, "middle")
H(X0 + NT * CW + 10, c + 66, f"{ds} 个完成", RED, 12)
N(X0 + NT * CW + 10, c + 84, f"空等 {is_} 格", RED, 11, weight="bold")
H(X0 + NT * CW + 10, c + 182, f"{dc} 个完成", GREEN, 12)
N(X0 + NT * CW + 10, c + 200, f"空等 {ic} 格", GREEN, 11, weight="bold")
N(60, c + 300, "线性层把所有请求的 token 拼成一个大 GEMM，注意力按请求分开（Orca 选择性批处理）", MUTED, 10.5)
f.chain(60, c + 312, ["KV 显存不足", "按优先级抢占", "swap 到 CPU / 丢 KV 重算"], DARK, 22, 10.5)

# b. 屋脊
RX = 640
f.line(RX - 22, c + 4, RX - 22, c + 340, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "b. 为什么：一步的时间 = max(读一遍权重, 算这一步的 token)")
BX0, BX1, BY0, BY1 = RX + 46, RX + 470, c + 40, c + 230
lx = lambda n: BX0 + (math.log2(n) - 4) / 10 * (BX1 - BX0)  # noqa: E731
ly = lambda ms: BY1 - ms / 240 * (BY1 - BY0)  # noqa: E731
axes(BX0, BY0, BX1 - BX0, BY1 - BY0)
for n in [16, 64, 256, 1024, 4096, 16384]:
    N(lx(n), BY1 + 14, f"{n:,}", MUTED, 9.5, "middle")
for ms in [0, 50, 100, 150, 200]:
    N(BX0 - 6, ly(ms) + 4, f"{ms}", MUTED, 9.5, "end")
N(BX0 - 6, BY0 - 8, "ms / 步", MUTED, 9.5, "end")
N((BX0 + BX1) / 2, BY1 + 30, "这一步要算的 token 数（对数轴）", MUTED, 10, "middle")
knee = T_W / T_TOK
f.rect(BX0, BY0, lx(knee) - BX0, BY1 - BY0, KIND["idx"][0], "none", 0, 0, op=0.5)
poly([(lx(n), ly(step_ms(n))) for n in np.geomspace(16, 9800, 80)], BLUE, 2.2)
f.line(lx(knee), BY0, lx(knee), BY1, GREEN, 1, dash=True)
N(lx(knee) + 4, BY0 + 14, f"拐点 ≈ {knee:,.0f} token", GREEN, 10, weight="bold")
N(BX0 + 8, ly(T_W) - 34, "读权重封顶 25 ms：", GREEN, 10, weight="bold")
N(BX0 + 8, ly(T_W) - 20, "这里多塞 token 白算", GREEN, 10, weight="bold")
for n, lab, col, dx, dy in [(30, "30 个 decode", BLUE, 6, 18), (542, "+ 一片 512", GREEN, 6, -26),
                            (8222, "+ 整段 8K", RED, -8, 4)]:
    f.dot(lx(n), ly(step_ms(n)), 4.5, col, col)
    N(lx(n) + dx, ly(step_ms(n)) + dy, f"{lab}：{step_ms(n):.0f} ms", col, 10.5, "end" if dx < 0 else "start", "bold")
N(RX, c + 290, "decode 每步只算 1 个 token / 用户 → 访存受限；prefill 一次算几千 → 计算受限", INK, 10.5, weight="bold")
N(RX, c + 308, "示意：读权重 25 ms、每 token 0.0244 ms（8K = 200 ms），切片每片另加 1.5 ms 重读前缀 KV", MUTED, 10)

# c. 同一坐标：TTFT × TPOT
cy0 = c + 372
f.line(48, cy0 - 20, 1152, cy0 - 20, "#D5DAE1", 1, dash=True)
H(60, cy0, "c. 同一个 8K prompt 的几种排法，画在同一坐标：新请求等多久（TTFT）× 老用户卡多久（最差 TPOT）")
SX0, SX1, SY0, SY1 = 110, 560, cy0 + 30, cy0 + 230
sx = lambda ms: SX0 + ms / 1000 * (SX1 - SX0)  # noqa: E731
sy = lambda ms: SY1 - math.log10(ms / 15) / math.log10(300 / 15) * (SY1 - SY0)  # noqa: E731
axes(SX0, SY0, SX1 - SX0, SY1 - SY0)
f.rect(sx(0), sy(50), sx(500) - sx(0), sy(15) - sy(50), KIND["idx"][0], GREEN, 1, 0, op=0.6, dash=True)
N(sx(500) + 6, sy(50) + 4, "SLO（示意）：TTFT ≤ 500、TPOT ≤ 50", GREEN, 9.5, "start", "bold")
for ms in [0, 250, 500, 750, 1000]:
    N(sx(ms), SY1 + 14, f"{ms}", MUTED, 9.5, "middle")
for ms in [15, 25, 50, 100, 200]:
    f.line(SX0, sy(ms), SX1, sy(ms), "#EEF0F3", 0.8)
    N(SX0 - 6, sy(ms) + 4, f"{ms}", MUTED, 9.5, "end")
N((SX0 + SX1) / 2, SY1 + 30, "新请求 TTFT（ms）", MUTED, 10, "middle")
N(SX0 + 4, SY0 - 6, "最差 TPOT（ms，对数轴）", MUTED, 9.5)
sched = []
for ck in [8192, 2048, 1024, 512, 256]:
    st = step_ms(30 + ck, ck < 8192)
    sched.append((ck, 8192 / ck * st, st))
poly([(sx(a), sy(b)) for _, a, b in sched], ORANGE, 1.4, dash=True)
labs = {8192: ("prefill 优先（一口吞）：TPOT 201", 10, 4, "start"), 2048: ("chunk 2048：TPOT 52", 10, 4, "start"),
        1024: ("chunk 1024 ≈ 拐点", 10, -12, "start"), 512: ("chunk 512：TTFT 424", 8, -10, "start"),
        256: ("chunk 256：TTFT 848", 0, -12, "middle")}
for ck, a, b in sched:
    col = RED if b > 50 else (GREEN if a <= 500 else ORANGE)
    f.dot(sx(a), sy(b), 5, col, col)
    lab, dx, dy, anc = labs[ck]
    N(sx(a) + dx, sy(b) + dy, f"{lab}", col, 10, anc, "bold")
PD_KV = 20.0
pd = (8192 * T_TOK + PD_KV, T_W)
f.dot(sx(pd[0]), sy(pd[1]), 6, PURPLE, PURPLE)
N(sx(pd[0]) + 10, sy(pd[1]) + 16, "PD 分离：TTFT 220、TPOT 25（另需 P 卡）", PURPLE, 10, "start", "bold")
N(SX0, SY1 + 48, "算法：T_{步} = max(25, n × 0.0244) + 1.5·[有切片]；TTFT = 片数 × T_{步}（本例算得）", MUTED, 10)
CXR = 600
H(CXR, cy0 + 32, "本质差异", INK, 11.5)
for k, (nm, s_, col) in enumerate([
        ("prefill 优先", "一步塞 8K：新人最快，30 个老用户同时卡 201 ms", RED),
        ("chunked 512", "每步只塞一片，落在拐点左边几乎免费；新人慢 2×", GREEN),
        ("chunk 太小", "片数翻倍、每片重读前缀，TTFT 再翻倍", ORANGE),
        ("PD 分离", "prefill 换到别的卡：两头都好，代价是多卡 + 传 KV", PURPLE)]):
    yy = cy0 + 54 + k * 40
    f.rect(CXR, yy, 98, 22, col, "none", 0, 11, op=0.14)
    N(CXR + 49, yy + 15, nm, col, 10.5, "middle", "bold")
    N(CXR + 108, yy + 15, s_, INK, 10.5)
f.verdict(CXR, cy0 + 222, True, "1–4 卡用 chunked prefill；高并发上 PD 分离", 11)

# d. PD 配比
dy0 = cy0 + 300
f.line(48, dy0 - 18, 1152, dy0 - 18, "#D5DAE1", 1, dash=True)
H(60, dy0, "d. PD 怎么配：8 卡、QPS 12、Prefill 4K / Decode 256（EPT-17）")
cfgs = [(2, "TTFT 爆", False, True), (3, "双双达标", True, True), (4, "TPOT 涨", True, False)]
for k, (p, lab, ttft_ok, tpot_ok) in enumerate(cfgs):
    yy = dy0 + 14 + k * 34
    ok = ttft_ok and tpot_ok
    H(60, yy + 18, f"{p}P{8 - p}D", GREEN if ok else RED, 13)
    for g in range(8):
        col = ORANGE if g < p else BLUE
        f.rect(118 + g * 28, yy + 4, 24, 20, KIND["attn"][0] if g < p else KIND["ffn"][0], col, 1.2, 4)
        N(130 + g * 28, yy + 18, "P" if g < p else "D", col, 10, "middle", "bold")
    f.verdict(352, yy + 18, ttft_ok, "TTFT", 10.5)
    f.verdict(412, yy + 18, tpot_ok, "TPOT", 10.5)
    N(478, yy + 18, lab, GREEN if ok else RED, 11, weight="bold")
N(640, dy0 + 32, "T_{e2e} = TTFT + (n_{out} − 1) × TPOT：两个 SLO 分开管", INK, 10.5, weight="bold")
N(640, dy0 + 52, "goodput = 只数 TTFT、TPOT 都达标的请求率（DistServe 的优化目标）", INK, 10.5)
N(640, dy0 + 72, "长输入短输出（RAG 16K 入 128 出）→ 上调 P 的比例", DARK, 10.5, weight="bold")
N(640, dy0 + 92, "线上判失败：TTFT 飙到 3 秒、TPOT 卡顿、JSON 2% 解析失败", RED, 10.5)
improve(dy0 + 150, ["e. 之后的改进（每条都对着前一种排法的一个弱点）",
                    ("Orca 2022", "静态 batch 等最长请求 → 每个迭代重组 batch，选择性批处理", "吞吐数量级提升", BLUE),
                    ("Sarathi 2024", "prefill 优先打断 decode → 切片 + decode 优先，按 token budget 定每步时长", "TPOT 平稳", GREEN),
                    ("DistServe 2024", "混部互相干扰 → P、D 分到不同实例，按 goodput 各搜并行配置", "同 SLO 请求率显著提升", PURPLE),
                    ("VTC / Llumnix 2024", "FCFS 不公平、单实例碎片 → 虚拟 token 计数公平调度、跨实例迁移请求与 KV", "尾延迟与碎片显著下降", DARK),
                    ("RL rollout 2026", "固定 P/D 配比跟不上负载 → 预测未来负载，5–10 s 原地热切换角色", "有效吞吐 +51%", RED)])
y = y0 + H2 + 20

# ================= ③ KV 显存 =================
H3 = 760
y0 = y
c = f.section(y, H3, "③ KV 显存：连续预留浪费 72%，分页 16 只剩 1.5%；多轮 Agent 第 8 轮只算新增 400 token",
              "INF.5.1 · INF.5.2 · INF.5.3 · INF.4.4 · INF.4.1")
H(60, c + 8, "a. 为什么要缓存、代价多大")
for k, (nm, v, col) in enumerate([("不缓存 1+2+…+100", 5050, RED), ("缓存 K/V", 100, GREEN)]):
    N(196, c + 36 + k * 24, nm, INK, 10.5, "end")
    f.rect(204, c + 24 + k * 24, max(v / 5050 * 200, 2), 16, col, "none", 0, 3)
    N(210 + v / 5050 * 200, c + 37 + k * 24, f"{v:,} 次前向", col, 10.5, weight="bold")
x = f.chain(60, c + 84, ["68 层", "× 1M token", "× 256 元素", "× 1 B"], PURPLE, 16, 10.5)
H(x - 4, c + 101, "= 17 GiB / 会话", RED, 12)
N(60, c + 130, "M_{KV} = 层数 × 长度 × 每层元素 × 字节；GQA / MLA / 稀疏都在压“每层元素”", MUTED, 10)

# b. 分页：同三个请求，块大小扫描
REQS = [600, 250, 900]
MAXLEN = 2048
waste_cont = 1 - sum(REQS) / (MAXLEN * len(REQS))


def waste_paged(b):
    alloc = sum(math.ceil(r / b) * b for r in REQS)
    return 1 - sum(REQS) / alloc


H(60, c + 168, f"b. 同三个请求（600 / 250 / 900 token，最大长度 2,048）：连续预留 vs 分页")
BLK = 16
for k, (nm, used, col) in enumerate(zip("ABC", REQS, PAL)):
    xs_ = 130 + k * 130
    f.rect(xs_, c + 180, 124, 18, "#FDE2E1", RED, 0.8, 2)
    f.rect(xs_, c + 180, used / MAXLEN * 124, 18, col, "none", 0, 2)
    N(xs_ + 4, c + 193, nm, "#fff", 10, weight="bold")
N(60, c + 193, "连续预留", RED, 10.5, weight="bold")
N(530, c + 193, f"浪费 {waste_cont * 100:.0f}%", RED, 11, weight="bold")
need = {k_: math.ceil(r / BLK) for k_, r in zip("ABC", REQS)}
order, ia = [], {k_: 0 for k_ in need}
while any(ia[k_] < need[k_] for k_ in need):
    for k_ in "ABC":
        if ia[k_] < need[k_]:
            order.append(k_)
            ia[k_] += 1
pw = 3.3
cmap = dict(zip("ABC", PAL))
N(60, c + 225, "分页 16", GREEN, 10.5, weight="bold")
for i, k_ in enumerate(order):
    f.rect(130 + i * pw, c + 212, pw - 0.6, 18, cmap[k_], "none", 0, 0)
N(130 + len(order) * pw + 6, c + 225, f"浪费 {waste_paged(16) * 100:.1f}%", GREEN, 11, weight="bold")
for j in range(4):
    tgt = [i for i, k_ in enumerate(order) if k_ == "A"][j]
    f.rect(130 + j * 30, c + 248, 28, 16, KIND["emb"][0], KIND["emb"][1], 0.8, 2)
    N(144 + j * 30, c + 260, f"A{j}", INK, 9.5, "middle", "bold")
    f.line(144 + j * 30, c + 248, 130 + tgt * pw + pw / 2, c + 231, PAL[0], 1)
N(260, c + 260, "块表：逻辑块 → 物理块，块内连续、块间离散", MUTED, 10)
# 块大小扫描
PX0, PX1, PY0, PY1 = 110, 540, c + 296, c + 420
bs_ = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512]
px_ = lambda b: PX0 + math.log2(b) / 9 * (PX1 - PX0)  # noqa: E731
py_ = lambda w: PY1 - w / 0.8 * (PY1 - PY0)  # noqa: E731
axes(PX0, PY0, PX1 - PX0, PY1 - PY0)
f.line(PX0, py_(waste_cont), PX1, py_(waste_cont), RED, 1.8, dash=True)
N(PX1 - 4, py_(waste_cont) - 6, "连续预留（与块大小无关）", RED, 10, "end", "bold")
poly([(px_(b), py_(waste_paged(b))) for b in bs_], GREEN, 2.2)
for b in bs_:
    f.dot(px_(b), py_(waste_paged(b)), 3, GREEN, GREEN)
    N(px_(b), PY1 + 14, f"{b}", MUTED, 9.5, "middle")
f.dot(px_(16), py_(waste_paged(16)), 5.5, "none", DARK, 1.8)
N(px_(16), py_(waste_paged(16)) - 12, "vLLM 默认 16", DARK, 10, "middle", "bold")
N(px_(512) - 4, py_(waste_paged(512)) - 10, f"512：{waste_paged(512) * 100:.0f}%", GREEN, 10, "end", "bold")
for w in [0, 0.4, 0.8]:
    N(PX0 - 6, py_(w) + 4, f"{w:.0%}", MUTED, 9.5, "end")
N((PX0 + PX1) / 2, PY1 + 30, "块大小（token，对数轴）：越大尾块越空，越小 kernel 越低效", MUTED, 10, "middle")
N(60, PY1 + 50, "本例算得；论文口径：此前系统 KV 浪费 60–80% → 分页后 < 4%，吞吐 2–4×", INK, 10.5, weight="bold")

# c. 前缀缓存：同一会话 8 轮
RX = 640
f.line(RX - 22, c + 4, RX - 22, c + 520, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "c. 同一个 Agent 会话 8 轮：每轮 prefill 要真算多少 token")
SYS, STEP_IN, NEW = 3500, 600, 400
turns = np.arange(1, 9)
inp = SYS + STEP_IN * (turns - 1)
cached = np.where(turns > 1, inp - NEW, 0)
nocache = inp
apc = inp - (cached // 16) * 16
radix = inp - cached
stamp = inp
QX0, QX1, QY0, QY1 = RX + 40, RX + 470, c + 40, c + 200
qx = lambda t: QX0 + (t - 1) / 7 * (QX1 - QX0)  # noqa: E731
qy = lambda v: QY1 - v / 8000 * (QY1 - QY0)  # noqa: E731
axes(QX0, QY0, QX1 - QX0, QY1 - QY0)
for v in [0, 4000, 8000]:
    N(QX0 - 6, qy(v) + 4, f"{v // 1000}K", MUTED, 9.5, "end")
for t in turns:
    N(qx(t), QY1 + 14, f"{t}", MUTED, 9.5, "middle")
N((QX0 + QX1) / 2, QY1 + 30, "第几轮（每轮 +200 输出 +400 工具结果）", MUTED, 10, "middle")
poly([(qx(t), qy(v)) for t, v in zip(turns, nocache)], RED, 2.2)
poly([(qx(t), qy(v) - 3) for t, v in zip(turns, stamp)], ORANGE, 1.6, dash=True)
poly([(qx(t), qy(v)) for t, v in zip(turns, apc)], BLUE, 2.2)
poly([(qx(t), qy(v) + 2) for t, v in zip(turns, radix)], GREEN, 1.8, dash=True)
N(qx(8) - 4, qy(nocache[-1]) - 10, f"无缓存：{nocache[-1]:,}", RED, 10, "end", "bold")
N(qx(5), qy(inp[4]) + 18, "开头放秒级时间戳 = 无缓存", ORANGE, 10, "start", "bold")
N(qx(8) - 4, qy(apc[-1]) - 12, f"APC {apc[-1]} · Radix {radix[-1]}", BLUE, 10, "end", "bold")
tot = (nocache.sum(), apc.sum(), radix.sum())
N(RX, c + 254, f"8 轮累计 prefill：{tot[0]:,} → APC {tot[1]:,} / Radix {tot[2]:,}（省 {1 - tot[2] / tot[0]:.0%}，本例算得）", INK, 10.5,
  weight="bold")
N(RX, c + 272, "多轮与 Agent 请求 80% 以上的输入 token 是重复前缀", MUTED, 10)
H(RX, c + 304, "两种前缀缓存的本质差异：匹配粒度", INK, 11.5)
toks = 40
for i in range(toks):
    xx = RX + 60 + i * 9
    hit = i < 37
    f.rect(xx, c + 318, 8, 16, KIND["idx"][0] if hit else "#FBD3A8", GREEN if hit else ORANGE, 0.5, 1)
    apc_hit = i < 32
    f.rect(xx, c + 344, 8, 16, KIND["ffn"][0] if apc_hit else "#FBD3A8", BLUE if apc_hit else ORANGE, 0.5, 1)
for b in range(0, 48, 16):
    if b > toks:
        break
    f.line(RX + 60 + b * 9 - 0.5, c + 340, RX + 60 + b * 9 - 0.5, c + 364, BLUE, 1.4)
N(RX + 54, c + 331, "Radix", GREEN, 10, "end", "bold")
N(RX + 54, c + 357, "APC", BLUE, 10, "end", "bold")
N(RX + 60 + toks * 9 + 6, c + 331, "37 个全中", GREEN, 10, weight="bold")
N(RX + 60 + toks * 9 + 6, c + 357, "整块 32 个", BLUE, 10, weight="bold")
N(RX, c + 384, "APC：16 token 一块做内容哈希链，不满一块的尾巴不命中", MUTED, 10)
N(RX, c + 400, "Radix：基数树 token 级精确匹配 + 叶子 LRU + 优先调度命中多的请求", MUTED, 10)
nodes = {"r": (RX + 60, c + 450, "系统+工具"), "a": (RX + 200, c + 428, "会话 1"), "b": (RX + 200, c + 472, "会话 2"),
         "a1": (RX + 330, c + 418, "第 3 轮"), "a2": (RX + 330, c + 446, "Best-of-N 支"), "b1": (RX + 330, c + 482, "few-shot")}
for a_, b_ in [("r", "a"), ("r", "b"), ("a", "a1"), ("a", "a2"), ("b", "b1")]:
    xa_, ya_ = nodes[a_][0] + 44, nodes[a_][1]
    xb_, yb_ = nodes[b_][0] - 50, nodes[b_][1]
    f.path(f"M{xa_} {ya_} C {xa_ + 30} {ya_} {xb_ - 30} {yb_} {xb_} {yb_}", "#4B5563", 1.1)
for k_, (xx, yy, nm) in nodes.items():
    fl, st = ("#E5E7EB", "#6B7280") if k_ == "r" else (KIND["idx"] if k_ in "ab" else KIND["attn"])
    w_ = 88 if k_ == "r" else 100
    f.rect(xx - w_ / 2, yy - 11, w_, 22, fl, st, 1.2, 11)
    N(xx, yy + 4, nm, INK, 9.5, "middle", "bold")
N(RX + 390, c + 452, "叶子先被 LRU 删", MUTED, 9.5)
N(RX, c + 512, "选型：通用高并发 → vLLM；多轮 / Agent / RL rollout → SGLang；峰值吞吐 → TRT-LLM", DARK, 10, weight="bold")

# d. Multi-LoRA
ly0 = c + 548
f.line(48, ly0 - 16, 1152, ly0 - 16, "#D5DAE1", 1, dash=True)
H(60, ly0, "d. 多租户：每租户一份 7B vs 共享底座 + LoRA（同一坐标，显存估算）")
MX0, MX1, MY0, MY1 = 110, 540, ly0 + 22, ly0 + 140
ten = np.array([1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000])
mx_ = lambda n: MX0 + math.log10(n) / math.log10(2000) * (MX1 - MX0)  # noqa: E731
my_ = lambda g: MY1 - math.log10(g) / 4.5 * (MY1 - MY0)  # noqa: E731
axes(MX0, MY0, MX1 - MX0, MY1 - MY0)
full = 14.0 * ten
lora = 14.0 + 0.04 * ten
f.line(MX0, my_(80), MX1, my_(80), DARK, 1, dash=True)
N(MX1 - 4, my_(80) - 5, "一张 80 GB 卡", DARK, 9.5, "end", "bold")
poly([(mx_(n), my_(g)) for n, g in zip(ten, full)], RED, 2)
poly([(mx_(n), my_(g)) for n, g in zip(ten, lora)], GREEN, 2.2)
N(mx_(50) + 6, my_(full[5]) + 4, "每租户一份：14 GB × N", RED, 10, weight="bold")
N(mx_(100), my_(lora[6]) + 18, "共享底座：14 GB + 40 MB × N", GREEN, 10, "middle", "bold")
for g in [1, 10, 100, 1000, 10000]:
    N(MX0 - 6, my_(g) + 4, f"{g:g}", MUTED, 9.5, "end")
for n in [1, 10, 100, 1000]:
    N(mx_(n), MY1 + 14, f"{n:,}", MUTED, 9.5, "middle")
N(MX0 - 6, MY0 - 6, "GB", MUTED, 9.5, "end")
N((MX0 + MX1) / 2, MY1 + 28, "租户数（对数轴）", MUTED, 9.5, "middle")
LX = 600
N(LX, ly0 + 32, "估算：7B BF16 = 14 GB；LoRA r = 16 每适配器约 40 MB", MUTED, 10)
N(LX, ly0 + 52, "同一 batch 里不同请求走不同 LoRA：SGMV 分段 GEMM（Punica）", INK, 10.5, weight="bold")
N(LX, ly0 + 72, "S-LoRA：LoRA 权重与 KV 进同一个分页池，异构秩一起批", INK, 10.5)
f.verdict(LX, ly0 + 98, True, "EPT-17 口径显存省约 10×，单卡数千适配器", 11)
f.verdict(LX, ly0 + 122, True, "vLLM / SGLang 内置 Multi-LoRA，动态加载 / 卸载", 11)
y = y0 + H3 + 20

# ================= ④ 分层 =================
H4 = 880
y0 = y
c = f.section(y, H4, "④ KV 下沉 SSD：整段读回每步要读 17 GiB，稀疏选块只读 34 MiB；驱逐省显存却找不回，选页才跟得上 query",
              "INF.5.4 · INF.5.5 · INF.5.6 · INF.5.7")
idx = 68 * 2 ** 18 * 128 / 2 ** 30
sink = 2 * 68 * 4 / 2 ** 20
cache = 68 / 1024
mf = idx + sink + cache
full_hbm = 17 + idx
H(60, c + 8, "a. 分层：HBM 只放三样，完整历史在 SSD")
f.hw(56, c + 22, 300, 196, "hbm", "HBM（显存）", "每会话只放三样")
rows = [("压缩索引 2.125 GiB", idx, PURPLE, "常驻：每步给全部历史打分"), ("sink + local 544 KiB", sink, GREEN, "钉住：每步必选"),
        ("缓存的历史块 68 MiB", cache, BLUE, "按选块读入")]
for k, (nm, v, col, why) in enumerate(rows):
    yy = c + 86 + k * 40
    N(72, yy - 4, nm, col, 10.5, weight="bold")
    f.rect(72, yy, max(v / idx * 200, 3), 12, col, "none", 0, 3)
    N(72, yy + 24, why, MUTED, 9.5)
H(72, c + 210, f"合计 ≈ {mf:.2f} GiB / 会话", GREEN, 11.5)
f.arrow(206, c + 252, 206, c + 222, BLUE, 2.0)
N(214, c + 244, "只读选中块", BLUE, 10.5, weight="bold")
f.hw(56, c + 256, 300, 150, "ssd", "SSD（本地 / 远端）", "完整历史 KV 17 GiB，一块 = 一页")
for r in range(4):
    for cc in range(16):
        f.rect(72 + cc * 8, c + 320 + r * 8, 7, 7, "#E9DCC9", "#8B6F47", 0.4, 1)
N(136, c + 368, "16 token × 256 维 × int8", INK, 9.5, "middle", "bold")
H(220, c + 330, "= 4 KiB 一页", DARK, 11)
N(220, c + 348, "读放大 1.0", GREEN, 10.5, weight="bold")
N(220, c + 366, "加 64 B 块头：2.0", RED, 10.5, weight="bold")
N(72, c + 394, "O_DIRECT：偏移、长度、缓冲区都 4 KiB 对齐", MUTED, 9.5)
N(380, c + 40, "每会话占 HBM", INK, 11, weight="bold")
for k, (nm, v, col) in enumerate([("全放 HBM", full_hbm, RED), ("MFlashKV", mf, GREEN)]):
    N(380, c + 62 + k * 38, nm, INK, 10)
    f.rect(380, c + 68 + k * 38, v / full_hbm * 160, 14, col, "none", 0, 3)
    N(386 + v / full_hbm * 160, c + 80 + k * 38, f"{v:.1f} GiB", col, 10.5, weight="bold")
N(380, c + 148, f"约 1/{full_hbm / mf:.1f}", DARK, 11, weight="bold")
N(380, c + 166, "上限从“KV 多大”", DARK, 10)
N(380, c + 182, "变成“索引多大”", DARK, 10)
N(380, c + 210, "16 GiB 可并发会话", INK, 10)
H(380, c + 232, "240 → 3,256", GREEN, 14)

# b. 同一坐标：每步读多少字节
RX = 600
f.line(RX - 22, c + 4, RX - 22, c + 410, "#D5DAE1", 1, dash=True)
H(RX, c + 8, "b. 同一坐标：每个 decode 步要从下层读多少 KV（68 层）")
KX0, KX1, KY0, KY1 = RX + 56, RX + 500, c + 36, c + 236
Ls = np.geomspace(4096, 2 ** 20, 40)
kx = lambda L: KX0 + (math.log2(L) - 12) / 8 * (KX1 - KX0)  # noqa: E731
ky = lambda b: KY1 - (math.log2(b) - 20) / 16 * (KY1 - KY0)  # noqa: E731
axes(KX0, KY0, KX1 - KX0, KY1 - KY0)
per_tok = 68 * 256
full_b = Ls * per_tok
sel_b = np.full_like(Ls, 128 * 4096 * 68.0)
miss_b = sel_b * (1 - 0.45)
budget = 7e9 * 0.05
f.rect(KX0, KY0, KX1 - KX0, ky(budget) - KY0, "#FDE2E1", "none", 0, 0, op=0.5)
f.line(KX0, ky(budget), KX1, ky(budget), RED, 1.2, dash=True)
N(KX1 - 4, ky(budget) + 14, "SSD 7 GB/s × 50 ms 一步 ≈ 350 MB（示意）", RED, 9.5, "end", "bold")
poly([(kx(L), ky(b)) for L, b in zip(Ls, full_b)], RED, 2.2)
poly([(kx(L), ky(b)) for L, b in zip(Ls, sel_b)], GREEN, 2.2)
poly([(kx(L), ky(b)) for L, b in zip(Ls, miss_b)], GREEN, 1.4, dash=True)
cross = budget / per_tok
f.dot(kx(cross), ky(budget), 4.5, RED, RED)
N(kx(cross) - 8, ky(budget) - 8, f"≈ {cross / 1000:.0f}K token 就撑不住", RED, 10, "end", "bold")
N(kx(2 ** 18), ky(full_b[-1]) + 4, "整段读回：1M 时 17 GiB / 步", RED, 10, "end", "bold")
N(kx(2 ** 20) - 4, ky(miss_b[-1]) + 16, "稀疏选块 128 × 4 KiB = 34 MiB，HBM 命中 0.45 后真读 ≈ 19 MiB", GREEN, 10, "end", "bold")
N(kx(2 ** 20) - 4, ky(miss_b[-1]) + 32, "与上下文长度无关", GREEN, 10, "end", "bold")
for L in [4096, 16384, 65536, 262144, 1048576]:
    N(kx(L), KY1 + 14, f"{L // 1024}K", MUTED, 9.5, "middle")
for b, lab in [(2 ** 20, "1 MiB"), (2 ** 26, "64 MiB"), (2 ** 30, "1 GiB"), (2 ** 34, "16 GiB")]:
    N(KX0 - 6, ky(b) + 4, lab, MUTED, 9.5, "end")
N((KX0 + KX1) / 2, KY1 + 30, "上下文长度（对数轴）", MUTED, 10, "middle")
N(RX, c + 290, "算法：整段 = 长度 × 68 层 × 256 B；选块 = 128 块 × 4 KiB × 68 层（本例算得）", MUTED, 10)
H(RX, c + 318, "前瞻 2 层：第 l−2 层 indexer 已给出第 l 层的真实选块", INK, 11.5)
lay = [("l−2", "#E5E7EB"), ("l−1", "#E5E7EB"), ("l：注意力用块", "#FDEBD3")]
for k, (nm, col) in enumerate(lay):
    f.rect(RX + 60 + k * 150, c + 332, 146, 22, col, GRAY, 1, 3)
    N(RX + 133 + k * 150, c + 347, f"第 {nm}" if k < 2 else f"第 {nm}", INK, 10, "middle", "bold")
N(RX, c + 347, "计算", INK, 10, weight="bold")
N(RX, c + 381, "I/O", INK, 10, weight="bold")
for nm, x_, w_, col in [("规划", 60, 60, PURPLE), ("提交 kernel", 124, 86, BLUE), ("SSD 读（藏在计算后）", 214, 150, "#8B6F47"),
                        ("完成 kernel", 368, 88, GREEN)]:
    f.rect(RX + x_, c + 366, w_ - 2, 22, "#FFFFFF", col, 1.4, 3)
    N(RX + x_ + w_ / 2, c + 381, nm, col, 9.5, "middle", "bold")
N(RX, c + 408, "去重 → 查命中 → 预留槽 → 保护到末次使用；prefill 读量降 1.4×，decode 命中 0.40 → 0.45", INK, 10)

# c. 同一输入：驱逐 vs 选页
dy0 = c + 444
f.line(48, dy0 - 18, 1152, dy0 - 18, "#D5DAE1", 1, dash=True)
H(60, dy0, "c. 同一段 48 个历史 token、同样只读 16 个：第 3 步的 query 要找第 21 个 token，谁还拿得到（注意力为示意）")
NT2, BUD = 48, 16
pos_ = np.arange(NT2)


def attn(center, sharp=2.0):
    a = 0.04 * np.exp(-(NT2 - 1 - pos_) / 6) + np.exp(-((pos_ - center) / sharp) ** 2)
    a[:2] += 0.25
    return a / a.sum()


A = [attn(9), attn(36), attn(21)]
keep_s = set(range(4)) | set(range(NT2 - (BUD - 4), NT2))
acc = A[0] + A[1]
heavy = set(np.argsort(-acc[:NT2 - 6])[:BUD - 6].tolist()) | set(range(NT2 - 6, NT2))


def topk_pages(a, k_pages, page=4):
    sc = a.reshape(-1, page).max(1)
    pg = np.argsort(-sc)[:k_pages]
    return {int(p * page + j) for p in pg for j in range(page)}


quest = topk_pages(A[2], BUD // 4)
m4 = topk_pages(A[2], BUD // 4 - 1) | {0, 1, 2, 3}
meth = [("StreamingLLM", keep_s, None, "sink 4 + 最近 12：第 21 个早被丢"),
        ("H2O", heavy, None, "按前两步累计注意力留：21 当时不重要，已驱逐"),
        ("Quest", set(range(NT2)), quest, "全留，按本步 query 上界选 4 页"),
        ("M4 MFlashKV", set(range(NT2)), m4, "全留 SSD，sink 钉住 + indexer 选块")]
GX0, CWW = 160, 9.5
for i in range(NT2):
    hgt = A[2][i] / A[2].max() * 34
    f.rect(GX0 + i * CWW, dy0 + 56 - hgt, CWW - 1.5, hgt, ORANGE, "none", 0, 1, op=0.85)
N(GX0 - 8, dy0 + 50, "第 3 步注意力", ORANGE, 10, "end", "bold")
N(GX0 + 21 * CWW + 4, dy0 + 18, "← 第 21 个", ORANGE, 10, weight="bold")
for k, (nm, keep, read, note) in enumerate(meth):
    yy = dy0 + 66 + k * 30
    N(GX0 - 8, yy + 14, nm, INK, 10.5, "end", "bold")
    for t in range(NT2):
        xx = GX0 + t * CWW
        if t not in keep:
            f.rect(xx, yy, CWW - 1.5, 18, "#FFFFFF", "#D5D9E0", 0.5, 1)
            f.line(xx + 2, yy + 16, xx + CWW - 3, yy + 2, "#C3C9D3", 0.6)
        elif read is not None and t not in read:
            f.rect(xx, yy, CWW - 1.5, 18, "#F3EEE7", "#8B6F47", 0.5, 1)
        else:
            f.rect(xx, yy, CWW - 1.5, 18, BLUE if read is None else GREEN, "none", 0, 1)
    got = keep if read is None else read
    mass = sum(A[2][t] for t in got)
    ok = 21 in got
    N(GX0 + NT2 * CWW + 10, yy + 14, f"拿到 {mass:.0%}", GREEN if ok else RED, 10.5, weight="bold")
    N(GX0 + NT2 * CWW + 80, yy + 14, note, INK if ok else RED, 10)
lg = dy0 + 192
for k, (fl, st, nm) in enumerate([(BLUE, "none", "留在 HBM（驱逐派）"), ("#FFFFFF", "#C3C9D3", "已驱逐，不可逆"),
                                  ("#F3EEE7", "#8B6F47", "保留但本步不读"), (GREEN, "none", "本步按 query 读")]):
    f.rect(GX0 + k * 160, lg, 12, 12, fl, st, 0.8, 1)
    N(GX0 + 16 + k * 160, lg + 10, nm, MUTED, 9.5)
N(GX0 + 650, lg + 10, "“拿到” = 读到的注意力质量（本例算得）", MUTED, 9.5)
improve(dy0 + 232, ["d. 之后的改进",
                    ("FlexGen 2023", "HBM 放不下 → 线性规划摆放权重 / KV / 激活到 GPU、CPU、磁盘", "单卡跑超大模型", BLUE),
                    ("H2O / SnapKV", "sink + 窗口丢远处 → 按累计注意力或观察窗逐头留 KV", "20% 预算近全 KV", ORANGE),
                    ("Quest 2024", "驱逐不可逆 → 全留，每步按 query 上界选 top-k 页", "32K 自注意力约 7×", GREEN),
                    ("MFlashKV 2026", "整段读回撑不住 → 只读稀疏选块，4 KiB 页对齐 + 前瞻 2 层 + GPU 直发 I/O", "每会话 HBM 约 1/8.7", PURPLE)])
y = y0 + H4 + 20

# ================= ⑤ AFD =================
H5 = 790
y0 = y
c = f.section(y, H5, "⑤ AF 分离：FFN 平坦区多吃 token 几乎不加时；汇聚 192 路 attention，每专家 43 → 256 token",
              "INF.6.2 · INF.6.3 · INF.6.4")
NH = 2480
H(60, c + 8, "a. 饱和曲线：I_{FFN}(n_{e}) = I_{max} · n_{e} / (n_{e} + n_{1/2})，n_{1/2} ≈ 2,480（β₄ = 4.25/8 为课中假设）")
CX0, CY0, CWD, CHT = 100, c + 34, 440, 170
lx2 = lambda n: CX0 + CWD * math.log10(n) / 4  # noqa: E731
ly2 = lambda r: CY0 + CHT - r * CHT  # noqa: E731
axes(CX0, CY0, CWD, CHT)
for e in range(5):
    N(lx2(10 ** e), CY0 + CHT + 14, f"{10 ** e:,}", MUTED, 9.5, "middle")
for r in (0.25, 0.5, 0.75, 1.0):
    N(CX0 - 6, ly2(r) + 4, f"{r:.0%}", MUTED, 9.5, "end")
N(CX0 + CWD / 2, CY0 + CHT + 30, "每专家 token 数 n_{e}（对数轴）", MUTED, 10, "middle")
f.rect(CX0, CY0, lx2(NH) - CX0, CHT, KIND["idx"][0], "none", 0, 0, op=0.45)
poly([(lx2(n), ly2(n / (n + NH))) for n in np.geomspace(1, 10000, 80)], PURPLE, 2.2)
N(CX0 + 8, CY0 + 16, "平坦区：时间 ≈ 读权重时间", GREEN, 10.5, weight="bold")
f.line(lx2(NH), CY0, lx2(NH), CY0 + CHT, PURPLE, 0.8, dash=True)
N(lx2(NH) + 4, CY0 + 16, "n_{1/2}", PURPLE, 10.5, weight="bold")
for n, lab, col, dy in [(42.7, "共置 42.7 → 1.7%", RED, -30), (256, "AFD 256 → 9.4%", GREEN, -60)]:
    r = n / (n + NH)
    f.dot(lx2(n), ly2(r), 5, col, col)
    f.line(lx2(n), ly2(r), lx2(n), ly2(r) + dy, col, 0.8)
    N(lx2(n), ly2(r) + dy - 4, lab, col, 10.5, "middle", "bold")
N(60, c + 252, "n_{e} 16 → 256：FLOPs ×16，读的字节只从 58.87 MB 涨到 64.53 MB（+9.6%）", DARK, 10.5, weight="bold")
N(60, c + 272, "共置要加 n_{e}：加 batch（超 SLO）或加 EP 宽度（通信扇出）；AFD：n_{e} ≈ b·R_{A} / (12g)", MUTED, 10)
AX, AY = 60, c + 292
N(AX, AY + 10, "每个 attention rank 仍只有 b = 16 个请求，192 个 rank 的 token 汇到一个 FFN 组", INK, 10.5, weight="bold")
for k in range(12):
    f.rect(AX + k * 30, AY + 24, 24, 18, KIND["attn"][0], ORANGE, 1, 3)
    f.line(AX + k * 30 + 12, AY + 42, AX + 200, AY + 78, "#C3C9D3", 0.7)
N(AX + 12 * 30 + 4, AY + 37, "… ×192", ORANGE, 10.5, weight="bold")
f.rect(AX + 90, AY + 78, 220, 24, KIND["ffn"][0], BLUE, 1.4, 4)
N(AX + 200, AY + 95, "FFN 组（EP16）：每专家 256 token", BLUE, 10.5, "middle", "bold")

# b. EP 宽度：同一坐标
EX = 620
f.line(EX - 22, c + 4, EX - 22, c + 410, "#D5DAE1", 1, dash=True)
H(EX, c + 8, "b. 同一坐标：EP8 / EP16 / EP32 的 FFN 时间 vs combine 时间")
EX0, EX1, EY0, EY1 = EX + 44, EX + 500, c + 36, c + 236
ex_ = lambda n: EX0 + n / 320 * (EX1 - EX0)  # noqa: E731
ey_ = lambda ms: EY1 - ms / 2.4 * (EY1 - EY0)  # noqa: E731
axes(EX0, EY0, EX1 - EX0, EY1 - EY0)
NSTAR, NKNEE = 138, 233
slope = 0.95 / NSTAR
ns = np.linspace(0, 320, 81)
poly([(ex_(n), ey_(n * slope)) for n in ns if n * slope <= 2.4], GRAY, 2.2)
N(ex_(20), ey_(20 * slope) + 4, "combine ∝ n_{e}（斜线）", "#4B5563", 10, "start", "bold")
for nm, tf, col in [("EP8", 1.9, RED), ("EP16", 0.95, GREEN), ("EP32", 0.48, ORANGE)]:
    poly([(ex_(0), ey_(tf)), (ex_(NKNEE), ey_(tf))], col, 2.4 if nm == "EP16" else 1.8)
    tail = [(ex_(n), ey_(tf * n / NKNEE)) for n in ns if n >= NKNEE and tf * n / NKNEE <= 2.4]
    poly([(ex_(NKNEE), ey_(tf))] + tail, col, 1.2, dash=True)
    nx = tf / slope
    past = nx > NKNEE
    f.dot(ex_(nx), ey_(tf), 5, "#FFFFFF" if past else col, col, 1.8)
    lab = f"{nm}：T* = {tf} ms" + ("（交叉已过拐点）" if past else "")
    N(ex_(nx) + (-8 if past else 8), ey_(tf) - 8, lab, col, 10.5, "end" if past else "start", "bold")
f.line(ex_(NKNEE), EY0, ex_(NKNEE), EY1, BLUE, 0.9, dash=True)
N(ex_(NKNEE) + 4, EY0 + 12, "FFN 算力拐点 ≈ 233", BLUE, 9.5, weight="bold")
for n in [0, 80, 160, 240, 320]:
    N(ex_(n), EY1 + 14, f"{n}", MUTED, 9.5, "middle")
for ms in [0, 1, 2]:
    N(EX0 - 6, ey_(ms) + 4, f"{ms}", MUTED, 9.5, "end")
N(EX0 - 6, EY0 - 6, "ms", MUTED, 9.5, "end")
N((EX0 + EX1) / 2, EY1 + 30, "每专家 token n_{e}；横线 = 读专家权重的平坦时间，斜线 = combine", MUTED, 10, "middle")
N(EX, c + 290, "EP8：每卡专家翻倍，权重读 ×2，交叉点被推到算力拐点之外", RED, 10.5, weight="bold")
N(EX, c + 310, "EP32：交叉时间减半，attention 侧只能用更小 micro-batch → 掉利用率", ORANGE, 10.5, weight="bold")
N(EX, c + 330, "EP16：交叉点 n_{e}* ≈ 138，先于算力拐点 233，平坦区用足", GREEN, 10.5, weight="bold")
N(EX, c + 350, "课中小算例：β₄ = 0.53125、HBM 1,555 GB/s、链路 25 GB/s 为假设；combine 斜率按 T* 标定（示意）", MUTED, 9.5)
f.verdict(EX, c + 378, True, "M4 用解析模型找交叉点：EP16", 11)

# c. 流水 + 融合
PY3 = c + 444
f.line(48, PY3 - 18, 1152, PY3 - 18, "#D5DAE1", 1, dash=True)
H(60, PY3, "c. 流水：3 个 micro-batch，稳态吞吐 = 1 / max(T_{A}, T_{C}, T_{F})（时长示意）")
stg = [("A", 60, ORANGE), ("C", 40, PURPLE), ("F", 50, BLUE)]
for m in range(3):
    ta = m * 60
    for s, (nm, d, col), t in zip(range(3), stg, (ta, ta + 60, ta + 100)):
        f.rect(140 + t * 1.6, PY3 + 16 + s * 26, d * 1.6 - 2, 20, ["#FDEBD3", "#ECE6FA", "#DCEBFA"][s], col, 1, 3)
        N(140 + t * 1.6 + d * 0.8, PY3 + 30 + s * 26, f"{nm}{m + 1}", col, 9.5, "middle", "bold")
for s, nm in enumerate(["attention", "通信", "FFN"]):
    N(132, PY3 + 30 + s * 26, nm, MUTED, 9.5, "end")
N(60, PY3 + 108, "T_{A} 最慢，整条流水被它卡住；GPU 直发 dispatch / combine 和本地 kernel 抢算力与带宽", MUTED, 10)
FX = 640
for k, (nm, a, b, lab) in enumerate([("combine BF16 → INT8（n_{e} = 64）", 22.0, 11.0, "22.0 → 11.0 MB，0.88 → 0.44 ms"),
                                      ("共享专家：4 微批分开 → 拼一个 GEMM", 440, 110, "权重读 4 遍 → 1 遍，省约 0.22 ms")]):
    yy = PY3 + 24 + k * 52
    N(FX, yy, nm, INK, 10.5, weight="bold")
    f.rect(FX, yy + 8, 180, 12, "#9AA3B2", "none", 0, 2)
    f.rect(FX, yy + 22, 180 * b / a, 12, GREEN, "none", 0, 2)
    N(FX + 190, yy + 28, lab, GREEN, 10.5, weight="bold")
N(FX, PY3 + 132, "两级均衡：粗配比匹配 A / F 能力 + 运行时在平坦区调微批数 m 与大小 b", DARK, 10.5, weight="bold")
improve(PY3 + 176, ["d. 之后的改进",
                    ("DeepSeek EP320 2024", "decode 超大 EP，每卡少量专家 → 权重读极小，但通信扇出巨大", "依赖高效 all-to-all", BLUE),
                    ("AF 分离 2025", "decode 内 attention 与 FFN 共置 → 拆出 FFN 池汇聚多路 token，ping-pong 流水", "大 MoE decode 吞吐显著提升", GREEN),
                    ("M4 饱和曲线 2026", "配比凭经验 → 用 n_{1/2} 解析定 AF 配比与 EP 宽度", "非超节点也提吞吐", PURPLE)])
y = y0 + H5 + 20

y = lineage_panel(f, y, FID, "⑥")
finish(f, y, FID, f"账本：读权重 25 ms 封顶，拐点 ≈ {knee:,.0f} token · 8K 一口吞 TPOT {step_ms(8222):.0f} ms；chunk 512 → TPOT {step_ms(542, True):.1f}、TTFT "
       f"{8192 / 512 * step_ms(542, True):.0f} ms（示意模型算得）· 3P5D 双达标 · 连续预留浪费 {waste_cont:.0%} → 分页 16 {waste_paged(16):.1%}（本例） · "
       f"8 轮前缀省 {1 - tot[2] / tot[0]:.0%} · KV 68 层 × 1M × 256 B = 17 GiB · MFlashKV {mf:.2f} GiB（约 1/{full_hbm / mf:.1f}）· 整段读回 ≈ {cross / 1000:.0f}K token 撑不住"
       "（SSD 7 GB/s × 50 ms 示意）· n_{1/2} ≈ 2,480，n_e 42.7 → 256 · EP16 T* 0.95 ms · INT8 combine 22 → 11 MB")

"""INF2 推理服务：引擎调度、KV Cache 管理与 PD 分离。
数字照抄 map.json（INF.4–INF.6）；decode 步长 25 ms、槽位排程、端侧带宽 100 GB/s 等为示意，图上标出。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403
from mapfig import INK, MUTED, Fig, finish, lineage_panel, start, system_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

FID = "INF2"
GRAYF, GRAYS = KIND["gray"]
PCOL, DCOL = ORANGE, BLUE

f, y = start(FID, "贯穿例子：8 卡集群接多轮 Agent 请求（4K 入、256 出、QPS 12），中途插进一个 8K prompt")
y = system_panel(f, y, FID)

# ================= ② 调度 =================
Y = y
H = 470
y = f.section(Y, H, "② 调度：每步重组 batch；8K prompt 切 16 片 512 混进 decode，30 个用户不再卡 200 ms",
              "INF.4.2 · INF.4.3")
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


def draw_slots(x0, y0, grid, title):
    f.text(x0, y0 - 8, title, 12, "start", "bold")
    done = 0
    idle = 0
    for s in range(NS):
        f.text(x0 - 6, y0 + s * (CH + 3) + 13, f"槽{s + 1}", 9.5, "end", color=MUTED)
        for t in range(NT):
            c = grid[s][t]
            xx, yy = x0 + t * CW, y0 + s * (CH + 3)
            if c is None:
                f.rect(xx, yy, CW - 2, CH, "#FFFFFF", "#D5D9E0", 0.6, 3)
            elif c[1]:
                f.rect(xx, yy, CW - 2, CH, PAL[c[0]], "#FFFFFF", 0.6, 3)
                if t == 0 or grid[s][t - 1] is None or grid[s][t - 1][0] != c[0]:
                    f.text(xx + (CW - 2) / 2, yy + 13, REQ[c[0]][0], 10, "middle", "bold", "#fff", halo=False)
                end = t == NT - 1 or grid[s][t + 1] is None or grid[s][t + 1][0] != c[0] or not grid[s][t + 1][1]
                if end and sum(1 for q in grid[s][:t + 1] if q and q[0] == c[0] and q[1]) == REQ[c[0]][1]:
                    done += 1
            else:
                idle += 1
                f.rect(xx, yy, CW - 2, CH, "#FDE2E1", RED, 0.8, 3)
                f.line(xx + 3, yy + CH - 3, xx + CW - 5, yy + 3, RED, 0.7)
    return done, idle


gs, gc = slots_static(), slots_cont()
X0 = 92
ds, is_ = draw_slots(X0, y + 22, gs, "静态 batch：4 个一组，等最长的 B 跑完才换人")
dc, ic = draw_slots(X0, y + 152, gc, "迭代级调度：谁跑完谁退出，下一步就有新请求补位")
for t in range(0, NT + 1, 4):
    f.text(X0 + t * CW, y + 266, f"{t}", 9.5, "middle", color=MUTED)
f.text(X0 + NT * CW / 2, y + 282, "decode 步 →", 10, "middle", color=MUTED)
f.text(X0 + NT * CW + 10, y + 50, f"{ds} 个完成", 12, "start", "bold", RED)
f.text(X0 + NT * CW + 10, y + 68, f"空等 {is_} 格", 11, "start", "bold", RED)
f.text(X0 + NT * CW + 10, y + 180, f"{dc} 个完成", 12, "start", "bold", GREEN)
f.text(X0 + NT * CW + 10, y + 198, f"空等 {ic} 格", 11, "start", "bold", GREEN)
f.text(60, y + 306, "示意：12 个请求，格子 = 一步一个 token，字母 = 请求；红斜线 = 已生成完仍占着位置", 10.5, color=MUTED)
f.text(60, y + 326, "线性层把所有请求的 token 拼成一个大矩阵乘，注意力按请求分开算（Orca 选择性批处理）", 10.5, color=MUTED)
f.chain(60, y + 346, ["显存不足", "按优先级抢占", "swap 到 CPU / 丢 KV 重算"], DARK, 22, 10.5)

# 右：prefill 优先 vs chunked
RX = 600
STEP = 25.0
PREF = 200.0
NCH = 8192 // 512
MIX = STEP + PREF / NCH
SC = 0.8
f.line(RX - 18, y + 4, RX - 18, y + 400, "#D5D9E0", 1, dash=True)
f.text(RX, y + 14, "8K prompt 在第 3 步到达，同卡 30 个用户正在 decode", 12, "start", "bold")


def tline(yy, steps, label, col):
    f.text(RX, yy - 8, label, 11.5, "start", "bold", col)
    x = RX
    for kind, ms in steps:
        w = ms * SC
        if kind == "d":
            f.rect(x, yy, w - 1.5, 26, KIND["ffn"][0], BLUE, 0.9, 3)
        elif kind == "p":
            f.rect(x, yy, w - 1.5, 26, "#FBD3A8", ORANGE, 1.2, 3)
            f.text(x + w / 2, yy + 17, "8K prefill 一口气算完", 10.5, "middle", "bold", DARK)
        else:
            f.rect(x, yy, w - 1.5, 26, KIND["ffn"][0], BLUE, 0.9, 3)
            f.rect(x, yy + 26 * STEP / MIX, w - 1.5, 26 * (1 - STEP / MIX), "#FBD3A8", ORANGE, 0.6, 0)
        x += w
    return x


steps_a = [("d", STEP)] * 2 + [("p", PREF)] + [("d", STEP)] * 8
xa = tline(y + 48, steps_a, "prefill 优先（2023 vLLM 早期）", RED)
steps_b = [("d", STEP)] * 2 + [("m", MIX)] * NCH
xb = tline(y + 112, steps_b, f"chunked prefill：每步 = 30 个 decode token + 1 片 512", GREEN)
# TPOT 曲线
TY = y + 196
f.text(RX, TY - 6, "30 个 decode 用户看到的每 token 间隔（TPOT）", 11.5, "start", "bold")
f.line(RX, TY + 70, RX + 540, TY + 70, "#8A94A6")
ys = lambda ms: TY + 70 - ms * 0.28
x = RX
pa = []
for kind, ms in steps_a:
    pa.append((x + ms * SC / 2, ms + (STEP if kind == "p" else 0)))
    x += ms * SC
f.path("M" + " L".join(f"{u:.1f} {ys(v):.1f}" for u, v in pa), RED, 1.6)
x = RX
pb = []
for kind, ms in steps_b:
    pb.append((x + ms * SC / 2, ms))
    x += ms * SC
f.path("M" + " L".join(f"{u:.1f} {ys(v):.1f}" for u, v in pb), GREEN, 1.6)
pk = max(pa, key=lambda p: p[1])
f.text(pk[0] + 14, ys(pk[1]) + 4, f"尖峰 {pk[1]:.0f} ms：集体卡顿约 200 ms", 11, "start", "bold", RED)
f.text(pb[-1][0] - 4, ys(MIX) - 8, f"平稳 {MIX:.1f} ms", 11, "end", "bold", GREEN)
f.text(RX - 4, ys(STEP) + 4, "25", 9.5, "end", color=MUTED)
# TTFT
TT = y + 296
f.text(RX, TT, "新请求的首 token 时延（TTFT）", 11.5, "start", "bold")
for k, (nm, v, col) in enumerate([("prefill 优先", PREF, RED), ("chunked 512", MIX * NCH, GREEN)]):
    f.text(RX + 92, TT + 24 + k * 24, nm, 11, "end")
    f.rect(RX + 100, TT + 12 + k * 24, v * 0.55, 16, col, "none", 0, 3)
    f.text(RX + 106 + v * 0.55, TT + 25 + k * 24, f"{v:.0f} ms", 11, "start", "bold", col)
f.text(RX, TT + 82, "chunk 越小 TPOT 越稳，TTFT 越长、prefill 越碎（每片要重读前面的 KV）", 10.5, color=MUTED)
f.text(RX, TT + 100, f"示意：decode 步按 25 ms 假设，200 ms prefill 均摊到 {NCH} 片", 10, color=MUTED)
f.verdict(60, y + 396, True, "1–4 卡标配 chunked prefill；高并发下仍互相干扰 → 物理拆开做 PD 分离（⑤）", 11.5)
y = Y + H + 20

# ================= ③ KV 显存 =================
Y = y
H = 460
y = f.section(Y, H, "③ KV 显存：缓存省重算、随长度线性涨；分页浪费 60–80% → <4%；相同前缀只算一次",
              "INF.5.1 · INF.5.2 · INF.5.3 · INF.4.1")
# KV 账
f.text(60, y + 10, "为什么要缓存：写 100 个字要做几次 token 前向", 12, "start", "bold")
for k, (nm, v, col) in enumerate([("不缓存 1+2+…+100", 5050, RED), ("缓存 K/V", 100, GREEN)]):
    f.text(190, y + 36 + k * 26, nm, 11, "end")
    f.rect(198, y + 23 + k * 26, max(v / 5050 * 250, 2), 18, col, "none", 0, 3)
    f.text(204 + v / 5050 * 250, y + 37 + k * 26, f"{v:,} 次", 11, "start", "bold", col)
f.text(60, y + 100, "代价：每会话独占一份 KV，随长度线性涨", 12, "start", "bold")
x = f.chain(60, y + 112, ["68 层", "× 1M token", "× 256 元素", "× 1 B"], PURPLE, 18, 11)
f.text(x - 6, y + 129, "= 17 GiB / 会话", 13, "start", "bold", RED)
f.text(60, y + 158, "M_{KV} = 层数 × 长度 × 每层元素 × 字节；GQA / MLA 压的就是“每层元素”", 10.5, color=MUTED)

# 连续预留 vs 分页
PY = y + 192
f.text(60, PY, "同一块显存，三个请求（实际 600 / 250 / 900 token，最大长度 2,048）", 12, "start", "bold")
BLK = 16
cells = 64
cw = 8.0
f.text(60, PY + 30, "连续预留", 11, "start", "bold", RED)
x0 = 130
for k, (nm, used, col) in enumerate([("A", 600, PAL[0]), ("B", 250, PAL[1]), ("C", 900, PAL[2])]):
    resv = 2048 / 128 / BLK * 0 + 2048 // 128
    xs = x0 + k * (resv * cw * 1.0 + 4) * 1.0
    xs = x0 + k * 140
    f.rect(xs, PY + 18, 2048 / 2048 * 134, 20, "#FDE2E1", RED, 0.8, 2)
    f.rect(xs, PY + 18, used / 2048 * 134, 20, col, "none", 0, 2)
    f.text(xs + 4, PY + 32, nm, 10, "start", "bold", "#fff", halo=False)
f.text(x0 + 3 * 140 + 2, PY + 33, "浪费 " + f"{(1 - 1750 / 6144) * 100:.0f}%", 11.5, "start", "bold", RED)
f.text(60, PY + 64, "分页（vLLM）", 11, "start", "bold", GREEN)
# 物理块
need = {"A": math.ceil(600 / BLK), "B": math.ceil(250 / BLK), "C": math.ceil(900 / BLK)}
f.text(140, PY + 64, f"每块 16 token；A 用 {need['A']} 块、B 用 {need['B']} 块、C 用 {need['C']} 块，交错放在空闲块里", 10.5, color=MUTED)
order = []
ia = {k: 0 for k in need}
while any(ia[k] < need[k] for k in need):
    for k in "ABC":
        if ia[k] < need[k]:
            order.append(k)
            ia[k] += 1
phys_y = PY + 76
pw = 3.3
colmap = {"A": PAL[0], "B": PAL[1], "C": PAL[2]}
for i, k in enumerate(order):
    f.rect(130 + i * pw, phys_y, pw - 0.6, 20, colmap[k], "none", 0, 0)
used_tok = 1750
tot_tok = sum(need.values()) * BLK
f.text(130 + len(order) * pw + 8, phys_y + 15, f"只浪费 {(1 - used_tok / tot_tok) * 100:.1f}%", 11.5, "start", "bold", GREEN)
# 块表
BT = phys_y + 36
f.text(60, BT + 12, "块表", 11, "start", "bold")
for j in range(4):
    f.rect(130 + j * 30, BT, 28, 18, KIND["emb"][0], KIND["emb"][1], 0.8, 2)
    f.text(144 + j * 30, BT + 13, f"A{j}", 9.5, "middle", "bold")
    tgt = [i for i, k in enumerate(order) if k == "A"][j]
    f.curve(144 + j * 30, BT, 130 + tgt * pw + pw / 2, phys_y + 21, bend=-6, color=PAL[0], sw=1.0)
f.text(260, BT + 13, "逻辑块 → 物理块：块内连续、块间离散；每个请求只有最后一块没填满", 10.5, color=MUTED)
f.text(60, BT + 44, "并行采样 / beam search 的公共前缀只存一份，分叉时写时复制；论文：吞吐 2–4×", 10.5, "start", "bold", DARK)

# 前缀缓存
CX = 640
f.line(CX - 20, y + 4, CX - 20, y + 390, "#D5D9E0", 1, dash=True)
f.text(CX, y + 10, "多轮 Agent：80% 以上输入 token 是重复前缀 → 存下 KV，下一请求跳过 prefill", 12, "start", "bold")
seg = [("系统提示", 40, "#E5E7EB", "#6B7280"), ("工具 schema", 52, "#FDEBD3", ORANGE), ("第 1 轮", 30, "#DCEBFA", BLUE), ("第 2 轮", 26, "#DFF3E4", GREEN)]


def prefix_row(yy, label, upto_px, hit_lab, col, nseg=4, ts=False):
    f.text(CX, yy + 15, label, 11, "start", "bold", col)
    x = CX + 92
    for k, (nm, w, fl, st) in enumerate(seg[:nseg]):
        f.rect(x, yy, w * 2.2, 22, fl, st, 1, 2)
        if k == 0 and ts:
            f.rect(x, yy, 16, 22, "#FDE2E1", RED, 1.2, 2)
            f.text(x + 8, yy + 15, "⏱", 10, "middle", "bold", RED)
        f.text(x + w * 1.1 + (8 if k == 0 and ts else 0), yy + 15, nm, 9.5, "middle", "bold", st)
        x += w * 2.2
    f.rect(x, yy, 30, 22, "#FBD3A8", ORANGE, 1, 2)
    f.text(x + 15, yy + 15, "新", 9.5, "middle", "bold", DARK)
    if upto_px > 0:
        f.rect(CX + 92, yy + 25, upto_px, 4, GREEN, "none", 0, 1)
    f.text(x + 38, yy + 15, hit_lab, 11, "start", "bold", col)


full = sum(w * 2.2 for _, w, _, _ in seg)
blk_px = full / (148 * 16 / 16)
f.text(CX, y + 40, "第 3 轮请求 = 系统提示 + 工具 + 前 2 轮 + 新输入；绿线 = 命中缓存、跳过 prefill 的部分", 10.5, color=MUTED)
apc_px = math.floor(full / 16) * 16 - 10
prefix_row(y + 54, "vLLM APC", apc_px, "块对齐命中", BLUE)
prefix_row(y + 94, "SGLang Radix", full, "按 token 全中", GREEN)
prefix_row(y + 134, "开头放时间戳", 0, "命中归零", RED, ts=True)
f.text(CX, y + 176, "APC：按 16 token 一块做内容哈希链，最后不满一块的尾巴不命中", 10.5, color=MUTED)
f.text(CX, y + 194, "动态内容（秒级时间戳）放末尾；放开头会让后面全部重算", 10.5, "start", "bold", RED)
# radix tree
RT = y + 220
f.text(CX, RT + 4, "Radix 树：请求共享的前缀是同一条边，叶子按 LRU 驱逐", 11.5, "start", "bold")
nodes = {"r": (CX + 40, RT + 70, "系统+工具"), "a": (CX + 200, RT + 34, "会话 1 历史"), "b": (CX + 200, RT + 106, "会话 2 历史"),
         "a1": (CX + 360, RT + 18, "第 3 轮"), "a2": (CX + 360, RT + 54, "Best-of-N 分支"), "b1": (CX + 360, RT + 106, "few-shot")}
for a, b in [("r", "a"), ("r", "b"), ("a", "a1"), ("a", "a2"), ("b", "b1")]:
    xa_, ya_ = nodes[a][0] + 50, nodes[a][1]
    xb_, yb_ = nodes[b][0] - 50, nodes[b][1]
    f.path(f"M{xa_} {ya_} C {xa_ + 30} {ya_} {xb_ - 30} {yb_} {xb_} {yb_}", "#4B5563", 1.1)
for k, (xx, yy, nm) in nodes.items():
    fl, st = ("#E5E7EB", "#6B7280") if k == "r" else (KIND["idx"] if k in "ab" else KIND["attn"])
    f.rect(xx - 50, yy - 12, 100, 24, fl, st, 1.2, 12)
    f.text(xx, yy + 4, nm, 10, "middle", "bold")
f.text(CX + 420, RT + 92, "LRU 先删叶子", 10, "start", color=MUTED)
f.text(CX, RT + 150, "选型：通用高并发 → vLLM；多轮 / Agent / RL rollout → SGLang", 10.5, "start", "bold", DARK)
f.text(CX, RT + 168, "峰值吞吐 → TensorRT-LLM（编译构建贵，权重每步更新的 RL 不适用）", 10.5, color=MUTED)
y = Y + H + 20

# ================= ④ 分层 =================
Y = y
H = 540
y = f.section(Y, H, "④ HBM 放不下就分层：完整 KV 17 GiB 下沉 SSD，HBM 只留 2.2 GiB；提前 2 层知道读哪些 4 KiB 块",
              "INF.5.4 · INF.5.5 · INF.5.6 · INF.5.7")
GiB = 1.0
idx = 68 * 2 ** 18 * 128 / 2 ** 30
sink = 2 * 68 * 4 / 2 ** 20
cache = 68 / 1024
mf = idx + sink + cache
full_hbm = 17 + idx
f.hw(50, y + 4, 330, 236, "hbm", "HBM（显存）", "每会话只放三样")
rows = [("压缩索引 2.125 GiB", idx, "#7C5CC4", "常驻：每步要给全部历史打分"), ("sink + local 544 KiB", sink, "#3E9A5C", "钉住：每步必选"),
        ("缓存的历史块 68 MiB", cache, "#3F86CC", "按选块读入")]
for k, (nm, v, col, why) in enumerate(rows):
    yy = y + 78 + k * 52
    f.rect(66, yy, max(v / idx * 220, 3), 18, col, "none", 0, 3)
    f.text(66, yy - 4, nm, 11, "start", "bold", col)
    f.text(66, yy + 31, why, 10, "start", color=MUTED)
f.text(66, y + 226, f"合计 ≈ {mf:.2f} GiB / 会话", 12.5, "start", "bold", GREEN)
f.hw(50, y + 268, 330, 180, "ssd", "SSD（本地 / 远端）", "完整历史 KV 17 GiB，一块 = 一页")
# 4 KiB 页
PX, PY2 = 66, y + 330
for r in range(4):
    for c in range(16):
        f.rect(PX + c * 9, PY2 + r * 9, 8, 8, "#E9DCC9", "#8B6F47", 0.4, 1)
f.text(PX + 72, PY2 + 50, "16 token × 256 维 × int8", 10, "middle", "bold")
f.text(PX + 160, PY2 + 16, "= 4,096 B = 4 KiB", 12, "start", "bold", DARK)
f.text(PX + 160, PY2 + 34, "恰好一页：读放大 1.0", 11, "start", "bold", GREEN)
f.text(PX + 160, PY2 + 52, "加 64 B 块头：读放大 2.0", 11, "start", "bold", RED)
f.text(66, y + 432, "O_DIRECT 要求偏移、长度、缓冲区都 4 KiB 对齐", 10, "start", color=MUTED)
f.arrow(215, y + 266, 215, y + 244, BLUE, 2.0)
f.text(225, y + 260, "只读选中块", 11, "start", "bold", BLUE)
# 每会话 HBM 对比
f.text(410, y + 10, "每会话占 HBM", 12, "start", "bold")
for k, (nm, v, col) in enumerate([("全放 HBM（KV + 索引）", full_hbm, RED), ("MFlashKV", mf, GREEN)]):
    f.text(410, y + 34 + k * 40, nm, 10.5, "start")
    f.rect(410, y + 40 + k * 40, v / full_hbm * 150, 16, col, "none", 0, 3)
    f.text(416 + v / full_hbm * 150, y + 53 + k * 40, f"{v:.1f} GiB", 11, "start", "bold", col)
f.text(410, y + 120, f"约 1/{full_hbm / mf:.1f}；并发上限从“KV 多大”", 10.5, "start", "bold", DARK)
f.text(410, y + 136, "变成“压缩索引多大”（1M 时索引占 97%）", 10.5, "start", "bold", DARK)
f.text(410, y + 160, "课中 16 GiB 预算：可并发会话", 10.5, "start")
f.text(410, y + 180, "240 → 3,256", 15, "start", "bold", GREEN)

# lookahead 时间线
LX = 650
f.line(LX - 18, y + 4, LX - 18, y + 470, "#D5D9E0", 1, dash=True)
f.text(LX, y + 10, "前瞻：第 l−2 层的 indexer 已给出第 l 层的真实选块", 12, "start", "bold")
lay = [("l−2", "#E5E7EB"), ("l−1", "#E5E7EB"), ("l", "#FDEBD3")]
gy = y + 50
f.text(LX, gy + 16, "GPU 计算", 10.5, "start", "bold")
for k, (nm, col) in enumerate(lay):
    f.rect(LX + 70 + k * 140, gy, 136, 24, col, "#8A94A6", 1, 3)
    f.text(LX + 138 + k * 140, gy + 16, f"第 {nm} 层" + ("：注意力用块" if nm == "l" else ""), 10.5, "middle", "bold")
iy = gy + 48
f.text(LX, iy + 16, "I/O", 10.5, "start", "bold")
ios = [("规划", 70, 56, PURPLE), ("提交 kernel", 128, 70, BLUE), ("SSD 读（与计算重叠）", 200, 140, "#8B6F47"), ("完成 kernel", 344, 66, GREEN)]
for nm, x_, w_, col in ios:
    f.rect(LX + x_ + 60, iy, w_ - 2, 24, "#FFFFFF", col, 1.4, 3)
    f.text(LX + x_ + 60 + w_ / 2, iy + 16, nm, 9.5, "middle", "bold", col)
f.arrow(LX + 130, gy + 26, LX + 150, iy - 2, PURPLE, 1.2)
f.arrow(LX + 470, iy, LX + 470, gy + 26, GREEN, 1.2)
f.text(LX + 70, iy + 46, "规划：跨 query 去重 → 查命中 → 给缺的块预留槽 → 保护到最后一次使用", 10.5, color=INK)
f.text(LX + 70, iy + 64, "提交即返回、无常驻轮询 kernel；全程没有逐 I/O 的 CPU 处理", 10.5, color=INK)
for k, (nm, a, b, unit) in enumerate([("prefill 读量（去重）", 1.4, 1.0, "×"), ("decode 命中率（预热）", 0.40, 0.45, "")]):
    yy = iy + 92 + k * 26
    f.text(LX + 70, yy + 12, nm, 10.5, "start")
    lab = "降约 1.4×" if k == 0 else "0.40 → 0.45"
    f.text(LX + 230, yy + 12, lab, 11, "start", "bold", GREEN)
f.text(LX + 70, iy + 158, "块晚到就等，绝不临时改选择：改了约一半选块会变 → 训推不一致", 10.5, "start", "bold", RED)

# 掩码对比：驱逐 vs 选页 vs M4
MY = y + 300
f.text(LX, MY, "32 个历史 token，各方法留什么 / 读什么（示意）", 12, "start", "bold")
NTOK = 32
cw2 = 9
methods = [
    ("StreamingLLM", set(range(4)) | set(range(24, 32)), set(), "远处信息全丢"),
    ("H2O", {0, 1, 5, 9, 14, 18} | set(range(28, 32)), set(), "20% 预算近全 KV"),
    ("Quest", set(range(32)), {8, 9, 10, 11, 20, 21, 22, 23, 28, 29, 30, 31}, "32K 约 7× 加速"),
    ("M4 MFlashKV", set(range(32)), {0, 1, 2, 3, 12, 13, 14, 15, 28, 29, 30, 31}, "历史不丢、训推一致"),
]
for k, (nm, keep, read, note) in enumerate(methods):
    yy = MY + 16 + k * 30
    f.text(LX + 92, yy + 13, nm, 10.5, "end", "bold")
    for t in range(NTOK):
        xx = LX + 100 + t * cw2
        if t not in keep:
            f.rect(xx, yy, cw2 - 1.5, 18, "#FFFFFF", "#D5D9E0", 0.5, 1)
            f.line(xx + 2, yy + 16, xx + cw2 - 3, yy + 2, "#C3C9D3", 0.6)
        elif read and t not in read:
            f.rect(xx, yy, cw2 - 1.5, 18, "#F3EEE7", "#8B6F47", 0.5, 1)
        else:
            f.rect(xx, yy, cw2 - 1.5, 18, ORANGE if not read else GREEN, "none", 0, 1)
    f.text(LX + 100 + NTOK * cw2 + 6, yy + 13, note, 10, "start", "bold", RED if k == 0 else (DARK if k < 3 else GREEN))
lg = MY + 140
for k, (fl, st, nm) in enumerate([(ORANGE, "none", "留在 HBM"), ("#FFFFFF", "#C3C9D3", "已驱逐（不可逆）"), ("#F3EEE7", "#8B6F47", "保留但本步不读"), (GREEN, "none", "本步按 query 读")]):
    f.rect(LX + 10 + k * 116, lg, 12, 12, fl, st, 0.8, 1)
    f.text(LX + 26 + k * 116, lg + 10, nm, 9.5, "start", color=MUTED)
f.verdict(60, y + 476, False, "整段读回：1M 上下文每步读全部历史，SSD 带宽撑不住（FlexGen / LMCache 式）", 11.5)
f.verdict(650, y + 476, True, "稀疏选块：SSD 读量只与选块数有关，与长度解耦", 11.5)
y = Y + H + 20

# ================= ⑤ PD 分离 =================
Y = y
H = 350
y = f.section(Y, H, "⑤ PD 分离：prefill 吃算力、decode 吃带宽；8 卡按 3P5D 配，TTFT 与 TPOT 才同时达标",
              "INF.6.1 · INF.4.5")
f.text(60, y + 10, "8 卡、QPS = 12、Prefill 4K、Decode 256：三种配比", 12, "start", "bold")
cfgs = [(2, "TTFT 爆", False, True), (3, "双双达标", True, True), (4, "TPOT 涨", True, False)]
for k, (p, lab, ttft_ok, tpot_ok) in enumerate(cfgs):
    yy = y + 30 + k * 58
    f.text(60, yy + 20, f"{p}P{8 - p}D", 14, "start", "bold", GREEN if ttft_ok and tpot_ok else RED)
    for g in range(8):
        col = PCOL if g < p else DCOL
        f.rect(124 + g * 34, yy + 4, 30, 26, KIND["attn"][0] if g < p else KIND["ffn"][0], col, 1.4, 4)
        f.text(139 + g * 34, yy + 22, "P" if g < p else "D", 11, "middle", "bold", col)
    f.text(410, yy + 15, "TTFT", 10.5, "start", color=MUTED)
    f.verdict(446, yy + 15, ttft_ok, "", 11)
    f.text(410, yy + 33, "TPOT", 10.5, "start", color=MUTED)
    f.verdict(446, yy + 33, tpot_ok, "", 11)
    f.text(470, yy + 24, lab, 11.5, "start", "bold", GREEN if ttft_ok and tpot_ok else RED)
f.curve(124 + 2 * 34 + 15, y + 30 + 58 + 4, 124 + 4 * 34 + 15, y + 30 + 58 + 4, bend=-14, color=PURPLE, sw=1.4, label="传 KV", lsize=10)
f.text(60, y + 218, "P 算完把 prompt 的 KV 经 RDMA / NVLink 传给 D：KV 越紧凑（GQA / MLA），拆开越划算", 10.5, color=MUTED)
f.text(60, y + 238, "长输入短输出（RAG 16K 入 128 出）→ 上调 P 的比例", 10.5, "start", "bold", DARK)
f.text(60, y + 258, "RL rollout 预测未来负载，5–10 s 原地热切换 P/D：有效吞吐比固定 P/D 高 51%", 10.5, "start", "bold", GREEN)
# SLA 账本
SX = 640
f.line(SX - 20, y + 4, SX - 20, y + 310, "#D5D9E0", 1, dash=True)
f.text(SX, y + 10, "一次请求的时延账：T_{e2e} = TTFT + (n_{out} − 1) × TPOT", 12, "start", "bold")
segs = [("排队", 30, "#E5E7EB", "#6B7280"), ("prefill", 70, "#FBD3A8", ORANGE)]
x = SX
for nm, w, fl, st in segs:
    f.rect(x, y + 28, w, 24, fl, st, 1, 3)
    f.text(x + w / 2, y + 44, nm, 10, "middle", "bold", st)
    x += w
f.text(SX + 50, y + 70, "TTFT", 11, "middle", "bold", DARK)
f.line(SX, y + 58, SX + 100, y + 58, DARK, 1.2)
for k in range(14):
    f.rect(x + k * 26, y + 28, 24, 24, KIND["ffn"][0], BLUE, 0.9, 3)
f.text(x + 7 * 26, y + 70, "每个输出 token 一个 TPOT", 11, "middle", "bold", BLUE)
f.text(SX, y + 104, "goodput = 只数 TTFT 和 TPOT 都达标的请求（虚线框内）", 12, "start", "bold")
GX, GY = SX + 50, y + 118
f.line(GX, GY + 150, GX + 260, GY + 150, "#8A94A6")
f.line(GX, GY + 150, GX, GY, "#8A94A6")
f.text(GX + 130, GY + 168, "TTFT →", 10, "middle", color=MUTED)
f.text(GX - 12, GY + 75, "TPOT", 10, "middle", color=MUTED, rotate=-90)
f.rect(GX, GY + 60, 150, 90, "#DFF3E4", GREEN, 1.2, 0, dash=True)
f.text(GX + 154, GY + 72, "SLO", 10, "start", "bold", GREEN)
pts = [(30, 120), (60, 100), (90, 130), (120, 80), (140, 110), (40, 40), (180, 120), (210, 95), (100, 30), (240, 60), (70, 70)]
ok = 0
for px_, py_ in pts:
    inside = px_ < 150 and py_ > 60
    ok += inside
    f.dot(GX + px_, GY + py_, 4.5, GREEN if inside else "#FFFFFF", GREEN if inside else RED, 1.4)
f.text(GX + 280, GY + 60, f"原始吞吐 {len(pts)} 个", 11.5, "start", "bold", MUTED)
f.text(GX + 280, GY + 82, f"goodput {ok} 个", 12.5, "start", "bold", GREEN)
f.text(GX + 280, GY + 104, "示意点", 10, "start", color=MUTED)
f.text(SX, GY + 186, "线上判失败的常见原因：TTFT 飙到 3 秒、TPOT 卡顿、JSON 2% 解析失败", 10.5, "start", "bold", RED)
y = Y + H + 20

# ================= ⑥ AFD =================
Y = y
H = 500
y = f.section(Y, H, "⑥ AF 分离：FFN 在平坦区多吃 token 几乎不加时；汇聚多路 attention，每专家 token 43 → 256",
              "INF.6.2 · INF.6.3 · INF.6.4")
# 饱和曲线
NH = 2480
CX0, CY0, CWD, CHT = 90, y + 36, 420, 170
f.text(60, y + 14, "I_{FFN}(n_{e}) = I_{max} · n_{e} / (n_{e} + n_{1/2})，n_{1/2} ≈ 2,480（β₄ = 4.25/8 为课中假设）", 11.5, "start", "bold")
lx = lambda n: CX0 + CWD * (math.log10(n) - 0) / 4
ly = lambda r: CY0 + CHT - r * CHT
f.line(CX0, CY0 + CHT, CX0 + CWD, CY0 + CHT, "#8A94A6")
f.line(CX0, CY0, CX0, CY0 + CHT, "#8A94A6")
for e in range(5):
    f.text(lx(10 ** e), CY0 + CHT + 14, f"{10 ** e:,}", 9.5, "middle", color=MUTED)
for r in (0.25, 0.5, 0.75, 1.0):
    f.text(CX0 - 6, ly(r) + 4, f"{r:.0%}", 9.5, "end", color=MUTED)
f.text(CX0 + CWD / 2, CY0 + CHT + 30, "每专家 token 数 n_{e}（对数轴）", 10.5, "middle", color=MUTED)
pts = [(10 ** (e / 20), (10 ** (e / 20)) / (10 ** (e / 20) + NH)) for e in range(0, 81)]
f.path("M" + " L".join(f"{lx(n):.1f} {ly(r):.1f}" for n, r in pts), PURPLE, 2)
f.rect(CX0, CY0, lx(NH) - CX0, CHT, "#DFF3E4", "none", 0, 0, op=0.35)
f.text(CX0 + 8, CY0 + 16, "平坦区：时间 ≈ 读权重时间", 10.5, "start", "bold", GREEN)
f.line(lx(NH), CY0, lx(NH), CY0 + CHT, PURPLE, 0.8, dash=True)
f.text(lx(NH) + 4, CY0 + 16, "n_{1/2}", 10.5, "start", "bold", PURPLE)
for n, lab, col, dy in [(42.7, "共置 42.7 → 1.7%", RED, -26), (256, "AFD 256 → 9.4%", GREEN, -52)]:
    r = n / (n + NH)
    f.dot(lx(n), ly(r), 5, col, col)
    f.line(lx(n), ly(r), lx(n), ly(r) + dy, col, 0.8)
    f.text(lx(n), ly(r) + dy - 4, lab, 11, "middle", "bold", col)
f.text(60, y + 262, "n_{e} 从 16 加到 256：FLOPs ×16，读的字节只从 58.87 MB 涨到 64.53 MB（+9.6%）", 11, "start", "bold", DARK)
f.text(60, y + 282, "共置要加 n_{e} 只能加 batch（超 SLO）或加 EP 宽度（通信扇出）；AFD：n_{e} ≈ b·R_{A} / (12g)", 10.5, color=MUTED)
# 汇聚图
AX = 60
AY = y + 300
f.text(AX, AY + 10, "AFD：每个 attention rank 仍只有 b = 16 个请求，192 个 rank 的 token 汇到一个 FFN 组", 11, "start", "bold")
for k in range(12):
    f.rect(AX + k * 30, AY + 26, 24, 20, KIND["attn"][0], ORANGE, 1, 3)
f.text(AX + 12 * 30 + 4, AY + 40, "… ×192", 10.5, "start", "bold", ORANGE)
f.rect(AX + 100, AY + 86, 200, 26, KIND["ffn"][0], BLUE, 1.4, 4)
f.text(AX + 200, AY + 104, "FFN 组（EP16）：每专家 256 token", 10.5, "middle", "bold", BLUE)
for k in range(12):
    f.line(AX + k * 30 + 12, AY + 46, AX + 200, AY + 86, "#C3C9D3", 0.7)
# 右：EP 宽度 + 流水
EX = 640
f.line(EX - 20, y + 4, EX - 20, y + 430, "#D5D9E0", 1, dash=True)
f.text(EX, y + 14, "FFN 组选多宽：EP8 / EP16 / EP32 的 FFN–combine 交叉时间 T*", 12, "start", "bold")
for k, (nm, v, col, note) in enumerate([("EP8", 1.9, RED, "每卡专家翻倍，权重读 ×2"), ("EP16", 0.95, GREEN, "✓ M4 选它"),
                                         ("EP32", 0.48, RED, "交叉时间减半，attention 微批被迫变小")]):
    yy = y + 34 + k * 30
    f.text(EX + 40, yy + 14, nm, 11.5, "end", "bold", col)
    f.rect(EX + 48, yy + 2, v / 1.9 * 150, 18, col, "none", 0, 3)
    f.text(EX + 54 + v / 1.9 * 150, yy + 15, f"{v} ms", 11, "start", "bold", col)
    f.text(EX + 260, yy + 15, note, 10.5, "start", "bold" if k == 1 else "normal", col if k == 1 else INK)
f.text(EX, y + 140, "课中小算例：交叉点 n_{e}* ≈ 138 先于 FFN 算力拐点 ≈ 233，combine 先撞墙", 10, color=MUTED)
# 流水
PY3 = y + 170
f.text(EX, PY3, "3 个 micro-batch 流水：稳态吞吐 = 1 / max(T_{A}, T_{C}, T_{F})", 12, "start", "bold")
stg = [("A", 60, ORANGE), ("C", 40, PURPLE), ("F", 50, BLUE)]
for m in range(3):
    t0 = m * 60
    for s, (nm, d, col) in enumerate(stg):
        st = t0 + sum(stg[q][1] for q in range(s)) if m == 0 else None
    # 简单 ping-pong：A 级按 60 一个，C、F 紧随
for m in range(3):
    ta = m * 60
    tc = ta + 60
    tf = tc + 40
    for s, (nm, d, col), t in zip(range(3), stg, (ta, tc, tf)):
        f.rect(EX + 40 + t * 1.6, PY3 + 16 + s * 26, d * 1.6 - 2, 20, ["#FDEBD3", "#ECE6FA", "#DCEBFA"][s], col, 1, 3)
        f.text(EX + 40 + t * 1.6 + d * 0.8, PY3 + 30 + s * 26, f"{nm}{m + 1}", 9.5, "middle", "bold", col)
for s, nm in enumerate(["attention", "通信", "FFN"]):
    f.text(EX + 36, PY3 + 30 + s * 26, nm, 9.5, "end", color=MUTED)
f.text(EX, PY3 + 108, "示意：T_{A} 最慢，整条流水被它卡住；通信要和本地 kernel 抢带宽", 10, color=MUTED)
for k, (nm, a, b, lab) in enumerate([("combine BF16 → INT8", 22.0, 11.0, "22.0 → 11.0 MB，0.88 → 0.44 ms"),
                                      ("共享专家：4 微批分开 → 拼一个 GEMM", 440, 110, "权重读 4 遍 → 1 遍，省约 0.22 ms")]):
    yy = PY3 + 128 + k * 54
    f.text(EX, yy, nm, 11, "start", "bold")
    f.rect(EX, yy + 8, 180, 12, "#9AA3B2", "none", 0, 2)
    f.rect(EX, yy + 22, 180 * b / a, 12, GREEN, "none", 0, 2)
    f.text(EX + 190, yy + 28, lab, 11, "start", "bold", GREEN)
f.text(EX, PY3 + 246, "两级均衡：粗配比匹配 A/F 能力 + 运行时在平坦区调微批数 m 与大小 b", 10.5, "start", "bold", DARK)
y = Y + H + 20

# ================= ⑦ 对比 =================
Y = y
rows = [
    ("INF.4.1", "HF generate 静态 batch", "vLLM 分页 + 迭代级调度", 1, 3, "吞吐 2–4×", "×"),
    ("INF.5.2", "按最大长度连续预留", "16 token 分页 + 块表", 70, 4, "KV 浪费 60–80% → <4%", "%"),
    ("INF.4.4", "每个租户一份完整模型", "共享底座 + SGMV 分段 GEMM", 10, 1, "显存省约 10×，单卡数千适配器", "×"),
    ("INF.5.5", "整段卸载、按需读回", "索引常驻 + 只读选中 4 KiB 块", full_hbm, mf, "每会话 19.1 → 2.2 GiB", "GiB"),
    ("INF.4.6", "端侧 Q8（7B ≈ 7 GB）", "端侧 Q4（≈ 3.5 GB）", 14, 28, "速度 ≈ 带宽 ÷ 字节：快约一倍", "tok/s"),
    ("INF.6.1", "固定 P/D 配比", "预测负载、热切换 P/D", 100, 151, "RL rollout 有效吞吐 +51%", "%"),
    ("INF.4.7", "自定义类 + trust_remote_code", "换壳 Qwen3ForCausalLM", 0, 4, "vLLM / SGLang / llama.cpp / lm_eval 零改动接入", ""),
]
H = 90 + len(rows) * 40
y = f.section(Y, H, "⑦ 经典 vs 新做法：同一个集群，每换掉一样东西赚多少", " · ".join(r[0] for r in rows))
f.text(250, y + 4, "经典做法", 11, "middle", "bold", MUTED)
f.text(560, y + 4, "新做法", 11, "middle", "bold", GREEN)
for k, (pid, old, new, a, b, lab, unit) in enumerate(rows):
    yy = y + 20 + k * 40
    f.text(60, yy + 18, pid, 10, "start", color=MUTED)
    f.rect(120, yy + 2, 260, 26, GRAYF, GRAYS, 1, 13)
    f.text(250, yy + 19, old, 11, "middle", "bold", MUTED)
    f.arrow(384, yy + 15, 424, yy + 15, GREEN, 1.4)
    f.rect(428, yy + 2, 264, 26, KIND["idx"][0], GREEN, 1.2, 13)
    f.text(560, yy + 19, new, 11, "middle", "bold", GREEN)
    if a and b:
        m = max(a, b)
        bad_big = pid in ("INF.5.2", "INF.4.4", "INF.5.5")
        f.rect(710, yy + 3, a / m * 120, 10, "#9AA3B2", "none", 0, 2)
        f.rect(710, yy + 15, b / m * 120, 10, GREEN, "none", 0, 2)
    f.verdict(850, yy + 20, True, lab, 11)
f.text(710, y + 20 + len(rows) * 40 + 4, "灰 = 经典、绿 = 新做法（同一单位；端侧按 100 GB/s 带宽估算）", 9.5, color=MUTED)
y = Y + H + 20

y = lineage_panel(f, y, FID, "⑧")
finish(f, y, FID, f"账本：8K prefill 切 512 → {NCH} 片 · 同卡 30 用户卡顿约 200 ms · KV 68 层 × 1M × 256 B = 17 GiB · 分页浪费 60–80% → <4%、吞吐 2–4× · "
       f"MFlashKV 每会话 {mf:.2f} GiB（全放 HBM {full_hbm:.1f} GiB，约 1/{full_hbm / mf:.1f}）· 4 KiB = 16 × 256 × 1 B · 3P5D 双达标 · "
       "n_{1/2} ≈ 2,480，n_e 42.7 → 256 · EP16 T* 0.95 ms · INT8 combine 22 → 11 MB · 示意 / 估算：decode 步 25 ms、槽位排程、端侧 100 GB/s、goodput 散点")

"""S2 训练稳定性与故障恢复（第 13 课，M4 §3.2.4）：T_lost 四段分解、三层遥测 + Agent、MGraph、快速重启与异步 checkpoint。
ETTR、Young 间隔与 MGraph 依赖图仿真都调用第 13 课 lib/stability.py 现算；各段分钟数是第 13 课的假设值（原文未给）。"""
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "skills/explain-figure/scripts"))
sys.path.insert(0, str(HERE.parent / "lib"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402
import stability as st  # noqa: E402

W, H = 1200, 2666
GRAYC = "#8A94A6"
LAM = 0.32
SEG = [("T_detect", "发现", "#E0893A"), ("T_diagnose", "诊断", "#D92D20"), ("T_restart", "重启", "#7C5CC4"), ("T_load", "读 ckpt", "#3F86CC")]


def tint(hexc, a):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgb({round(255 - (255 - r) * a)},{round(255 - (255 - g) * a)},{round(255 - (255 - b) * a)})"


cfgs = dict(st.configs())
BASE, M4 = cfgs["基线（人工排障 + 同步保存）"], cfgs["M4 全部组合"]
dB, dM = st.young_interval(BASE, LAM), st.young_interval(M4, LAM)
eB, eM = st.ettr(BASE, LAM, dB), st.ettr(M4, LAM, dM)

f = Fig(W, H, "一次故障损失多少时间，从哪几段抠回来？",
        f"贯穿例子：每小时 λ = {LAM} 次故障（Llama 3 的实测频率）；各段分钟数是第 13 课的假设值（原文只给了分解式，没给耗时）")

# =============================================================== ① 分解
Y = 96
y = f.section(Y, 620, f"① 一次故障 = 发现 + 诊断 + 重启 + 重载（含丢掉的进度）：{st.t_lost(BASE, dB):.1f} 分 → {st.t_lost(M4, dM):.1f} 分，ETTR {eB:.2f} → {eM:.2f}", "STAB-01")
f.text(48, y + 14, "T_{lost} = T_{detect} + T_{diagnose} + T_{restart} + T_{reload}，T_{reload} = 读 checkpoint + 平均丢 Δ/2 的进度", 13, "start", "bold")
PX = 13.0
X0 = 170
fixes = ["三层遥测 + 看门狗", "Agent + skills + MGraph", "预编译 / JIT 缓存 / warm-up", "page cache 预取", "异步 ckpt：Δ 变短"]
for row, (name, p, d) in enumerate([("基线", BASE, dB), ("M4", M4, dM)]):
    yy = y + 42 + row * 112
    f.text(X0 - 10, yy + 20, name, 14, "end", "bold", RED if row == 0 else GREEN)
    x = X0
    parts = [(p[k], lab, c) for k, lab, c in SEG] + [(d / 2, "丢进度 Δ/2", "#8B6F47")]
    for i, (v, lab, c) in enumerate(parts):
        w = v * PX
        f.rect(x, yy, w, 28, c, "#FFFFFF", 1, 2)
        if w > 60:
            f.text(x + w / 2, yy + 19, f"{lab} {v:g} 分" if i < 4 else f"{lab} {v:.1f} 分", 11, "middle", "bold", "#FFFFFF", halo=False)
        elif row == 1:
            f.text(x + w / 2, yy + 44, f"{v:.1f}" if i == 4 else f"{v:g}", 10.5, "middle", "bold", c)
        if row == 0:
            f.line(x + w / 2, yy + 30, x + w / 2, yy + 50, c, 1.2)
        x += w
    f.text(x + 10, yy + 20, f"= {st.t_lost(p, d):.1f} 分", 14, "start", "bold", RED if row == 0 else GREEN)
x = X0
pill_y = y + 92
for i, (v, lab, c) in enumerate([(BASE[k], lab, c) for k, lab, c in SEG] + [(dB / 2, "", "#8B6F47")]):
    w = v * PX
    cx = x + w / 2
    tw = len(fixes[i]) * 10.5 * 0.8 + 20
    px = min(max(cx - tw / 2, 60), 1140 - tw)
    if i == 0:
        px = X0 - 10
    f.pill(px, pill_y + (14 if i % 2 else 0), fixes[i], c, 10)
    x += w
f.text(X0, y + 214, "同一刻度：1 分钟 = 13 px；M4 那条只剩基线的 1/5", 10.5, color=MUTED)

sy = y + 240
f.line(50, sy - 8, 1150, sy - 8, "#D5DAE1", 1, dash=True)
f.text(48, sy + 10, "放到 12 小时墙钟上（每 1/λ ≈ 3.1 小时坏一次）：绿 = 有效训练，红 = 要重算的进度，灰 = 停机处理，竖线 = 保存", 12.5, "start", "bold")
WX, WP = 170, 900 / 720


def wall(p, d, yy):
    fail_every = 60 / LAM
    t, saved = 0.0, 0.0
    nxt = fail_every
    s = p["stall_s"] / 60
    down = sum(p[k] for k, _, _ in SEG)
    f.rect(WX, yy, 720 * WP, 22, "#FFFFFF", "#C3C9D3", 0.8)
    while t < 720:
        seg_end = min(nxt, 720)
        f.rect(WX + t * WP, yy + 2, (seg_end - t) * WP, 18, tint(GREEN, 0.75), "none")
        tt = t
        while tt + d < seg_end:
            tt += d
            f.rect(WX + tt * WP, yy, max(s * WP, 0.8), 22, "#1F2937", "none")
        if seg_end >= 720:
            break
        last = t + ((seg_end - t) // d) * d
        f.rect(WX + last * WP, yy + 2, (seg_end - last) * WP, 18, RED, "none")
        f.rect(WX + seg_end * WP, yy + 2, min(down, 720 - seg_end) * WP, 18, GRAYC, "none")
        t = seg_end + down
        nxt = t + fail_every
    return yy


for row, (name, p, d, e) in enumerate([("基线", BASE, dB, eB), ("M4", M4, dM, eM)]):
    yy = sy + 30 + row * 44
    f.text(WX - 10, yy + 16, name, 13, "end", "bold", RED if row == 0 else GREEN)
    wall(p, d, yy)
    f.text(WX + 900 + 10, yy + 16, f"ETTR {e:.2f}", 13, "start", "bold", RED if row == 0 else GREEN)
for h in range(0, 13, 3):
    f.text(WX + h * 60 * WP, sy + 132, f"{h} h", 10, "middle", color=MUTED)
f.text(WX, sy + 150, f"保存间隔取 Young 最优 Δ* = √(2s/λ)：基线 s = 60 s → Δ* = {dB:.1f} 分；M4 s = 5 s → Δ* = {dM:.1f} 分（竖线变密）", 10.5, color=MUTED)

by = sy + 172
f.line(50, by - 6, 1150, by - 6, "#D5DAE1", 1, dash=True)
f.text(48, by + 12, "单做一项够不够：各自取最优间隔后的 ETTR", 12.5, "start", "bold")
rows = st.ettr_table(LAM)
lab_map = ["基线", "只做 Agent 诊断", "只做快速恢复", "只做异步 ckpt", "M4 全上"]
for k, r in enumerate(rows):
    yy = by + 26 + k * 22
    e = r["ETTR(Δ*)"]
    col = RED if k == 0 else (GREEN if k == 4 else BLUE)
    f.text(190, yy + 12, lab_map[k], 11, "end", "bold", col)
    f.rect(200, yy + 1, (e - 0.6) * 1200, 14, col, "none", 0, 2)
    f.text(204 + (e - 0.6) * 1200, yy + 12, f"{e:.3f}", 10.5, "start", "bold", col)
f.text(200, by + 142, "横轴从 0.6 起；任何一项单做都到不了 0.9", 10, color=MUTED)

LX = 760
f.text(LX, by + 12, "λ 从哪来：Llama 3（2024）54 天预训练", 12.5, "start", "bold")
L3 = st.LLAMA3
rng = random.Random(3)
f.rect(LX, by + 26, 380, 26, "#FFFFFF", "#C3C9D3", 0.8)
for _ in range(L3["unexpected"]):
    xx = LX + rng.random() * 380
    f.rect(xx, by + 27, 0.9, 24, RED, "none")
for dday in range(0, 55, 9):
    f.text(LX + dday / 54 * 380, by + 66, f"{dday} 天", 9.5, "middle", color=MUTED)
f.text(LX, by + 90, f"{L3['gpus']:,} 张 H100 · 中断 {L3['interruptions']} 次，其中意外 {L3['unexpected']} 次（红线）", 11, "start", "bold")
f.text(LX, by + 108, f"→ λ = {L3['unexpected']} / ({L3['days']} × 24 h) = {L3['unexpected'] / L3['days'] / 24:.2f} 次/小时，约 3 小时一次", 11, "start", "bold", RED)
f.text(LX, by + 126, "M4 沿用这种按段拆损失的思路，每段配一个手段", 10.5, color=MUTED)

# =============================================================== ② 遥测 + Agent
Y = 736
y = f.section(Y, 520, "② 三层遥测把证据先留好，Agent 按 skills 跨层对证：不会把“最先报 NaN 的受害者”当根因", "STAB-02 · STAB-03")
layers = [("硬件层", "hw", ["故障巡检", "网络诊断", "高精度节点监控（fail-slow）"], "hbm"),
          ("中间件层", "mid", ["通信 / EP 巡检", "py-spy 栈", "kernel 调试器", "Flight Recorder"], "net"),
          ("应用层", "app", ["结构化日志", "全局对齐时钟：每 rank 每 op 计时"], "sram")]
for k, (name, _, items, hk) in enumerate(layers):
    yy = y + 6 + k * 66
    f.hw(60, yy, 470, 56, hk, name, "")
    px = 150
    for it in items:
        px = f.pill(px, yy + 16, it, "#4B5563", 10) + 8
    f.arrow(530, yy + 28, 586, y + 104, "#4B5563", 1.3)
AX = 590
f.box(AX, y + 30, 230, 150, "purple", 10)
f.text(AX + 115, y + 52, "LLM Agent", 14, "middle", "bold")
f.text(AX + 14, y + 76, "skills（专家流程）：", 10.5, "start", "bold", PURPLE)
f.text(AX + 14, y + 94, "step 变慢 · NaN · hang", 10.5)
f.text(AX + 14, y + 118, "工具：", 10.5, "start", "bold", PURPLE)
f.text(AX + 14, y + 136, "overview · breakdown · hw", 10.5)
f.text(AX + 14, y + 154, "flight · stack · nan_timeline", 10.5)
f.arrow(AX + 230, y + 104, AX + 262, y + 104, "#4B5563", 1.4)
f.box(AX + 266, y + 80, 280, 48, "idx", 8)
f.text(AX + 406, y + 100, "跨层一致才下结论", 12, "middle", "bold", GREEN)
f.text(AX + 406, y + 118, "只读不改；处置另走流程", 10, "middle", color=MUTED)
f.text(60, y + 214, "hang 现场：心跳停 3 s（hb_timeout）→ 看门狗约 3.1 s 判定 → 自动 dump py-spy 栈 + flight recorder（第 13 课）", 11, "start", "bold", DARK)

ny = y + 240
f.line(50, ny - 6, 1150, ny - 6, "#D5DAE1", 1, dash=True)
f.text(48, ny + 12, "NaN 案例（第 13 课仿真）：根因 rank 3 在 5,000 ms 的 local_grad 先出 NaN，allreduce 后其他 rank 5,014–5,020 ms 才见到", 12, "start", "bold")
true_t = [5016, 5018, 5014, 5000, 5020, 5015, 5017, 5019]
skew = [-30, 12, -8, 22, 5, -26, 18, -3]
T0, T1 = 4965, 5045
blocks = [("各 rank 本地时钟（偏差 ±30 ms）", [a + b for a, b in zip(true_t, skew)], 150, RED),
          ("全局对齐时钟（应用层遥测）", true_t, 690, GREEN)]
for lab, vals, bx0, col in blocks:
    NW = 400

    def nx(t):
        return bx0 + NW * (t - T0) / (T1 - T0)

    f.text(bx0, ny + 34, lab, 11.5, "start", "bold", col)
    for r in range(8):
        ry_ = ny + 46 + r * 11
        f.text(bx0 - 6, ry_ + 4, f"r{r}", 8.5, "end", color=RED if r == 3 else MUTED)
        f.line(bx0, ry_, bx0 + NW, ry_, "#EEF0F3")
    ay = ny + 46 + 8 * 11
    f.line(bx0, ay, bx0 + NW, ay, "#8A94A6")
    for t in range(4970, T1 + 1, 10):
        f.line(nx(t), ay - 3, nx(t), ay + 3, "#8A94A6")
        f.text(nx(t), ay + 15, f"{t}", 9, "middle", color=MUTED)
    first = min(range(8), key=lambda r: vals[r])
    f.line(nx(vals[first]), ny + 40, nx(vals[first]), ay, col, 1.2, dash=True)
    for r, v in enumerate(vals):
        root = r == 3
        f.dot(nx(v), ny + 46 + r * 11, 5 if root else 4, RED if root else "#FFFFFF", RED if root else GRAYC, 1.6)
    ok = first == 3
    f.verdict(bx0, ay + 36, ok, f"“谁先报 NaN” → rank {first}" + ("：根因" if ok else "：受害者"), 11.5)
f.text(150, ny + 196, "实心红 = 根因 rank 3（local_grad 就有 NaN）；空心 = allreduce 后才见到 NaN 的受害者；ms", 10, color=MUTED)
f.text(690, ny + 196, "Agent：nan_timeline → 只有 rank 3 是 local_grad；hw → rank 3 有 Xid 63 / DBE ECC ✓", 10.5, "start", "bold", GREEN)
f.text(690, ny + 214, "干扰项：rank 5 温度偏高，但无 NaN、无 ECC → 排除", 10, color=MUTED)

# =============================================================== ③ MGraph
Y = 1276
y = f.section(Y, 520, "③ MGraph：最慢的 rank 是在等人的受害者；沿关键路径做 what-if，把 rank 6 的计算改回健康值 → 省 117 ms", "STAB-04")
topo = st.Topo(pp=2, dp=4, mb=4)
rng = random.Random(0)
clean = st.healthy_durations(topo, rng, jitter=0.0)
D = st.inject(topo, clean, "gpu", 6, 2.0)
tt = st.simulate(topo, D)
tc = st.simulate(topo, clean)
obs = st.observe(topo, tt, 0.0, rng)
g = st.mgraph(topo, obs)
naive = st.naive_slowest(obs)
path = set(st.critical_path(topo, tt))
TPL = st.templates(topo)
MX, MS = 200, 820 / 320
f.text(48, y + 12, "2 级流水 × 4 路数据并行、每步 4 个 micro-batch；rank 6（stage 1）的 GPU 慢 2 倍（fail-slow）", 12.5, "start", "bold")
for r in range(8):
    yy = y + 30 + r * 24 + (8 if r >= 4 else 0)
    f.text(MX - 8, yy + 13, f"rank {r}" + ("（stage 1）" if r == 4 else ("（stage 0）" if r == 0 else "")), 10.5, "end", "bold", RED if r == 6 else "#1F2937")
    for i, (a, b) in enumerate(tt[r]):
        o = TPL[topo.stage(r)][i]
        k = o["kind"]
        col = {"compute": BLUE, "recv": "#E5E7EB", "send": "#E5E7EB", "coll": PURPLE}[k]
        if k == "compute" and r == 6:
            col = RED
        x0, w = MX + a * MS, (b - a) * MS
        if w < 0.5:
            continue
        on = (r, i) in path
        f.rect(x0, yy, w, 18, tint(col, 0.35) if k == "coll" else col, "#1F2937" if on else "#FFFFFF", 2.0 if on else 0.5, 2)
        if k == "compute" and w > 20 and o["name"][0] in "FB":
            f.text(x0 + w / 2, yy + 13, o["name"], 9, "middle", "bold", "#FFFFFF", halo=False)
        if o["name"] == "dp_allreduce" and w > 60:
            f.text(x0 + w / 2, yy + 13, "DP allreduce：等", 9.5, "middle", "bold", PURPLE, halo=False)
for t in range(0, 321, 50):
    f.text(MX + t * MS, y + 254, f"{t} ms", 9.5, "middle", color=MUTED)
f.text(MX, y + 272, "蓝 = 计算 · 灰 = 等上下游 recv · 紫 = DP allreduce（含等待）· 黑框 = 关键路径 · 红 = 慢卡的计算", 10.5, color=MUTED)

ry = y + 296
f.line(50, ry - 6, 1150, ry - 6, "#D5DAE1", 1, dash=True)
rows4 = st.timeline_rows(topo, obs, [naive, 6])
nr = rows4[0]
f.text(48, ry + 14, "朴素法：看板上“单个 op 最长”的 rank", 12.5, "start", "bold", RED)
f.text(48, ry + 34, f"→ rank {naive}：{nr['最长 op']} {nr['最长 op ms']} ms", 12, "start", "bold", RED)
f.text(48, ry + 52, f"rank 6 自己最长的 op 只是 {rows4[1]['最长 op']} {rows4[1]['最长 op ms']} ms", 11, "start", color=MUTED)
f.verdict(48, ry + 76, False, "选中受害者：它慢在等 rank 6", 12)
f.text(470, ry + 14, "MGraph：依赖图 + 关键路径 + what-if 回放", 12.5, "start", "bold", GREEN)
f.text(470, ry + 34, f"关键路径经过 rank {', '.join(map(str, g['path_ranks']))} → 只回放 {g['n_replays']} 次（不是 2 × 8 = 16 次）", 11, "start")
base_t, fix_t = st.step_time(tt), st.step_time(tt) - g["root"]["可恢复 ms"]
for k, (lab, v, col) in enumerate([("现在", base_t, RED), ("rank 6 计算改回伙伴中位数", fix_t, GREEN)]):
    yy = ry + 46 + k * 22
    f.text(640, yy + 12, lab, 10.5, "end", "bold")
    f.rect(648, yy + 1, v * 0.8, 14, col, "none", 0, 2)
    f.text(652 + v * 0.8, yy + 12, f"{v:.1f} ms", 10.5, "start", "bold", col)
f.verdict(470, ry + 112, True, f"根因 rank {g['root']['rank']}（GPU），可恢复 {g['root']['可恢复 ms']:.1f} ms；真实 {base_t - st.step_time(tc):.1f} ms", 12)
TX = 1000
f.text(TX, ry + 14, "共享图模板", 12.5, "start", "bold")
for r in range(32):
    s_ = r // 8
    f.rect(TX + (r % 8) * 17, ry + 24 + s_ * 17, 14, 14, [KIND["attn"], KIND["ffn"], KIND["idx"], KIND["purple"]][s_][0],
           [KIND["attn"], KIND["ffn"], KIND["idx"], KIND["purple"]][s_][1], 1)
f.text(TX, ry + 112, "32 rank = 4 stage × 8 DP", 10.5, "start", "bold")
f.text(TX, ry + 130, "同色同模板：只需 4 个", 10.5, "start", color=MUTED)
f.text(48, ry + 150, "第 13 课：时钟对齐时朴素法命中率接近 0%，MGraph 接近 100%；时钟偏差 50 ms 时 what-if 误差明显变大 → 遥测必须全局对齐时钟", 11, "start", "bold", DARK)

# =============================================================== ④ 重启与 checkpoint
Y = 1816
y = f.section(Y, 740, "④ 恢复：一次性工作全缓存、读盘与初始化重叠；保存只停在“拷进 pinned /dev/shm”，写盘交给后台进程", "STAB-05 · STAB-06")
f.text(48, y + 12, "重启（T_{restart} + T_{load}：20 → 4 分，第 13 课假设；各段长度示意）", 12.5, "start", "bold")
RX, RS_ = 200, 42
cold = [("编译 C++ 扩展", 3, GRAYC), ("Triton 编译 + autotune", 4, ORANGE), ("8× 读索引", 2, BLUE), ("初始化 + 通信", 4, PURPLE),
        ("读 checkpoint", 5, "#8B6F47"), ("首批迭代慢", 2, RED)]
for row, (name, items, col) in enumerate([("冷启动", cold, RED), ("M4", None, GREEN)]):
    yy = y + 28 + row * 50
    f.text(RX - 10, yy + 18, name, 13, "end", "bold", col)
    if items:
        x = RX
        for lab, v, c in items:
            f.rect(x, yy, v * RS_, 26, tint(c, 0.75), c, 1, 3)
            f.text(x + v * RS_ / 2, yy + 17, lab, 10, "middle", "bold", "#1F2937", halo=False)
            x += v * RS_
        f.text(x + 8, yy + 18, "20 分", 12.5, "start", "bold", RED)
    else:
        x = RX
        for lab, v, c in [("镜像自带", 0.4, GRAYC), ("读共享缓存", 0.6, ORANGE), ("每节点读 1 次", 0.4, BLUE)]:
            f.rect(x, yy, v * RS_, 26, tint(c, 0.75), c, 1, 3)
            x += v * RS_
        f.rect(x, yy, 2.2 * RS_, 26, tint(PURPLE, 0.75), PURPLE, 1, 3)
        f.text(x + 1.1 * RS_, yy + 17, "初始化", 10, "middle", "bold", "#1F2937", halo=False)
        f.rect(x, yy + 28, 1.6 * RS_, 8, "#8B6F47", "none", 0, 2)
        f.text(x + 0.8 * RS_, yy + 46, "同时预取 ckpt 进 page cache", 9.5, "middle", "bold", "#8B6F47")
        x += 2.2 * RS_
        f.rect(x, yy, 0.4 * RS_, 26, tint(GREEN, 0.75), GREEN, 1, 3)
        x += 0.4 * RS_
        f.text(x + 8, yy + 18, "4 分", 12.5, "start", "bold", GREEN)
f.text(RX + 230, y + 100, "预编译进镜像 · Triton/autotune 共享缓存 · 每节点只取一次索引 · warm-up 预热通信与 JIT", 10.5, color=GREEN)

hy = y + 136
f.line(50, hy - 8, 1150, hy - 8, "#D5DAE1", 1, dash=True)
f.text(48, hy + 10, "保存一次 checkpoint：数据走哪、训练停多久（状态约 1 GB，第 13 课正式规模；带宽为课文估算）", 12.5, "start", "bold")
f.hw(60, hy + 26, 170, 88, "hbm", "GPU HBM", "参数 + 优化器状态")
f.hw(420, hy + 26, 230, 88, "cpu", "/dev/shm（pinned）", "节点内存 checkpoint 层")
f.hw(860, hy + 26, 200, 88, "ssd", "持久存储", "")
f.pipe(232, hy + 70, 186, 18, RED, "D2H ≥ 10 GB/s ≈ 0.1 s")
f.text(325, hy + 100, "训练只停这一段", 11, "middle", "bold", RED)
f.pipe(652, hy + 70, 206, 8, GREEN, "后台进程写盘 ~5 s")
f.text(755, hy + 100, "训练不等", 11, "middle", "bold", GREEN)
f.text(535, hy + 132, "进程间只传 buffer 路径，不跨进程共享显存（expandable segments 下很贵）", 10, "middle", color=MUTED)
f.text(960, hy + 132, "同步 torch.save：~200 MB/s → 停 ~5 s", 10.5, "middle", "bold", RED)

ty = hy + 150
f.line(50, ty - 6, 1150, ty - 6, "#D5DAE1", 1, dash=True)
f.text(48, ty + 12, "训练时间线（1 格 = 1 步，示意；第 13 步后保存）", 12.5, "start", "bold")
TX0, SU = 250, 22
rows = [("同步 torch.save", "基线", [("stall", 5.0)], None, RED),
        ("CheckFreq 两阶段", "Mohan 2021：线程 snapshot 到普通内存", [("overlap", 1.0)], 4.0, ORANGE),
        ("M4：pinned /dev/shm", "Gemini（Wang 2023）式内存层 + 后台进程", [("stall", 0.1)], 5.0, GREEN)]
for k, (name, who, ev, bg, col) in enumerate(rows):
    yy = ty + 30 + k * 46
    f.text(TX0 - 10, yy + 12, name, 11.5, "end", "bold", col)
    f.text(TX0 - 10, yy + 28, who, 9.5, "end", color=MUTED)
    x = TX0
    stall = ev[0][1] if ev[0][0] == "stall" else 0
    for s_ in range(26):
        if s_ == 13:
            if stall:
                w = max(stall * SU, 3)
                f.rect(x, yy, w, 20, RED, "none", 0, 2)
                if stall >= 1:
                    f.text(x + w / 2, yy + 14, f"停 {stall:g} 步写盘", 10, "middle", "bold", "#FFFFFF", halo=False)
                x += w
            if bg:
                f.rect(x, yy + 22, bg * SU, 6, col if k == 2 else ORANGE, "none", 0, 2)
                f.text(x + bg * SU + 4, yy + 30, "后台写盘" if k == 2 else "snapshot 与前反向重叠，下次 optimizer.step 前要等", 9.5, "start", "bold", col)
        f.rect(x + 1, yy, SU - 2, 20, tint(BLUE, 0.45), "none", 0, 2)
        x += SU
    if k == 2:
        f.text(TX0 + 13 * SU + 4, yy - 4, "0.1 步", 9.5, "start", "bold", RED)
f.verdict(TX0, ty + 186, False, "错误做法：拷贝没完成就继续 optimizer.step → 读回的是新旧参数混合版（第 13 课 unsafe 组）", 11)

gy = ty + 206
f.line(50, gy - 2, 1150, gy - 2, "#D5DAE1", 1, dash=True)
f.text(48, gy + 16, "停顿 s 变小 → 可以存得更勤（Young 1974：Δ* = √(2s/λ)）", 12.5, "start", "bold")
CX, CW, CH = 120, 560, 110
cy0 = gy + 30
f.rect(CX, cy0, CW, CH, "#FFFFFF", "#C3C9D3", 0.8)
grid = [2, 5, 10, 20, 40, 80, 160]


def cxp(d):
    return CX + CW * (math.log(d) - math.log(2)) / (math.log(160) - math.log(2))


def cyp(e):
    return cy0 + CH - CH * (e - 0.6) / 0.25


for d in grid:
    f.line(cxp(d), cy0, cxp(d), cy0 + CH, "#EEF0F3")
    f.text(cxp(d), cy0 + CH + 14, f"{d}", 9.5, "middle", color=MUTED)
for e in (0.6, 0.7, 0.8):
    f.text(CX - 6, cyp(e) + 4, f"{e:.1f}", 9.5, "end", color=MUTED)
f.text(CX + CW / 2, cy0 + CH + 30, "保存间隔 Δ（分钟，对数轴）", 10, "middle", color=MUTED)
f.text(CX - 34, cy0 + CH / 2, "ETTR", 10, "middle", color=MUTED, rotate=-90)
ONLY = cfgs["仅 异步 checkpoint"]
for p, col, lab in [(BASE, RED, "同步 s = 60 s"), (ONLY, GREEN, "异步 s = 5 s")]:
    pts = []
    for i in range(80):
        d = 2 * (80 ** (i / 79))
        e_ = st.ettr(p, LAM, d)
        if e_ >= 0.6:
            pts.append(f"{cxp(d):.1f},{cyp(e_):.1f}")
    f.path("M" + " L".join(pts), col, 2)
    dd = st.young_interval(p, LAM)
    ee = st.ettr(p, LAM, dd)
    f.dot(cxp(dd), cyp(ee), 5, col, col)
    f.text(cxp(dd), cyp(ee) + (22 if p is BASE else -10), f"{lab}：Δ* = {dd:.1f} 分，ETTR {ee:.3f}", 10.5, "middle", "bold", col)
f.text(740, cy0 + 20, "同样的故障处理时间（基线 55 分）下：", 11, "start", "bold")
f.text(740, cy0 + 42, f"只把保存停顿 60 s → 5 s，最优间隔 {dB:.1f} → {st.young_interval(ONLY, LAM):.1f} 分", 11, "start")
f.text(740, cy0 + 62, f"平均丢进度 Δ/2：{dB / 2:.1f} → {st.young_interval(ONLY, LAM) / 2:.1f} 分", 11, "start", "bold", GREEN)
f.text(740, cy0 + 86, "坑：s 变小却不缩短 Δ，收益几乎拿不到", 11, "start", "bold", RED)

# =============================================================== 账本
LY = 2576
f.box(30, LY, W - 60, 70, "gray", 10)
f.text(48, LY + 26, "账本", 14, "start", "bold")
f.text(48, LY + 50, f"λ = {LAM}/h（Llama 3：54 天 419 次）· 基线 5/30/15/5 分 + 停 60 s → M4 1/5/3/1 分 + 停 5 s（假设）· Δ* {dB:.1f} → {dM:.1f} 分 · ETTR {eB:.2f} → {eM:.2f} · MGraph 可恢复 {g['root']['可恢复 ms']:.0f} ms", 11.5)

f.save(HERE / "m4-s2.svg")

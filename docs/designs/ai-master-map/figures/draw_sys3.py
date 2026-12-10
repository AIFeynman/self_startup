"""SYS3：RL 训练引擎与训推一致（SYS.8–SYS.9）。
贯穿例子：一次 RL 迭代——64 条 agent 轨迹（单条 3 s 到 120 s 的长尾）落在一池 8 台机器上（机器数与各段时长为示意）。
数字来源 map.json；利用率 vs 长尾方差、陈旧度分布、float32 归约顺序、Tree-MSA 打包、两级 EPLB 都用 numpy 小仿真现算，
图上标“模拟 / 本例算得 / 示意”。"""
import itertools
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from mapfig import INK, MUTED, finish, lineage_panel, start, text_width  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
ROLE = {"P": ("#BBD7F3", BLUE, "Prefill"), "D": ("#FBD3A8", ORANGE, "Decode"), "R": ("#DCEBFA", BLUE, "rollout"),
        "F": ("#D9CCF5", PURPLE, "Fast MegaEngine"), "T": ("#B7E1C2", GREEN, "Trainer"), "S": ("#4B5563", "#4B5563", "权重同步"),
        "I": ("#FFFFFF", "#C3C9D3", "空等"), "W": ("#FFF4C2", "#C9A227", "切换")}

f, y = start("SYS3", "贯穿例子：一次 RL 迭代——64 条 agent 轨迹（单条 3 s 到 120 s 长尾）落在一池 8 台机器上（机器数与时长为示意）")
y = graph_panel(
    f, y, "SYS3", "① 图谱：长尾逼出三种摆法，Forge 共享池兼得；调度、快车道、搬权重撑住它，训推一致是底线",
    lanes=[("编排：卡怎么分", 0, 1), ("rollout 内：调度与陈旧度", 1, 2), ("搬状态：权重 · 专家 · 容错", 2, 3), ("训推一致与复用", 3, 4)],
    pos={"SYS.8.1": (0, 0), "SYS.8.2": (0, 1), "SYS.8.3": (0, 2),
         "SYS.8.5": (1, 1), "SYS.8.4": (1, 2), "SYS.8.9": (1, 3),
         "SYS.8.8": (2, 1), "SYS.8.6": (2, 2), "SYS.8.7": (2, 3),
         "SYS.9.1": (3, 0), "SYS.9.5": (3, 1), "SYS.9.2": (3, 2), "SYS.9.3": (3, 3), "SYS.9.4": (3, 4)},
    edges=[("SYS.8.1", "SYS.8.2", "共置 vs 分离", "pair"), ("SYS.8.2", "SYS.8.3", "第三条路", "solve"),
           ("SYS.8.2", "SYS.8.5", "长尾送快车道", "solve"), ("SYS.8.3", "SYS.8.4", "预测切 P/D", "use"),
           ("SYS.8.9", "SYS.8.4", "会话表 + 预测", "use"), ("SYS.8.6", "SYS.8.8", "内存平面容错", "use"),
           ("SYS.8.6", "SYS.8.7", "Delta 热切换", "use"), ("SYS.9.5", "SYS.9.1", "逐位对齐是前提", "use"),
           ("SYS.9.2", "SYS.9.3", "树 mask 约束", "use"), ("SYS.9.3", "SYS.9.4", "按真实负载切", "pair")],
    cols=4, rows=5, row_gap=60, ids="SYS.8–SYS.9 · 14 个知识点")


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


def frame(x0, y0_, w, h):
    f.line(x0, y0_ + h, x0 + w, y0_ + h, GRAY)
    f.line(x0, y0_, x0, y0_ + h, GRAY)


def gantt(x0, y0_, rows, sc, rh=11):
    for i, segs in enumerate(rows):
        yy = y0_ + i * (rh + 3)
        for t0, t1, r in segs:
            fill, st, _ = ROLE[r]
            f.rect(x0 + t0 * sc, yy, (t1 - t0) * sc, rh, fill, st, 0.8, 2, dash=r == "I")
    return y0_ + len(rows) * (rh + 3)


# ================= ② 三种摆法 =================
H2 = 560
y0 = y
c = f.section(y0, H2, "② 同一批长尾轨迹：同步共置全池干等，分池异步数据变旧，Forge 让每台机器随阶段换角色", "SYS.8.1 · SYS.8.2 · SYS.8.3")
H(60, c + 8, "a. 一次迭代的 8 台机器（时长示意）")
GX, SC = 200, 2.45
fin = [32, 38, 35, 41, 36, 120, 39, 34]
sync_rows = [[(0, t, "R"), (t, 120, "I"), (120, 150, "T"), (150, 158, "S")] if t < 120 else [(0, 120, "R"), (120, 150, "T"), (150, 158, "S")]
             for t in fin]
idle = sum(120 - t for t in fin) / (8 * 120)
sep_rows = [[(0, 200, "R")] for _ in range(6)] + [[(0, 40, "I")] + [s for k in range(4) for s in ((40 + k * 40, 70 + k * 40, "T"), (70 + k * 40, 74 + k * 40, "S"))]] * 2
forge_rows = []
for i in range(8):
    segs = [(0, 10, "P")]
    segs.append((10, 40, "P") if i < 3 else ((10, 40, "D") if i < 6 else (10, 22, "D")))
    if i >= 6:
        segs.append((22, 40, "F"))
    segs += [(40, 46, "W"), (46, 76, "T")] if i < 6 else [(40, 76, "F")]
    segs += [(76, 84, "S"), (84, 94, "P")]
    forge_rows.append(segs)
blocks = [("verl：同步共置", sync_rows, f"rollout 段空等 {idle * 100:.0f}%", RED, 158),
          ("slime：6 生成 + 2 训练", sep_rows, "都在忙，样本旧 1–2 步", ORANGE, None),
          ("Forge：共享池 + 动态角色", forge_rows, "84 s 一轮（示意）", GREEN, 84)]
yy = c + 30
for nm, rows, note, col, end in blocks:
    N(GX - 10, yy + 12, nm, col, 11, "end", "bold")
    N(GX - 10, yy + 28, "8 台机器", MUTED, 9.5, "end")
    N(GX - 10, yy + 60, note, col, 10, "end", "bold")
    ye = gantt(GX, yy, rows, SC)
    if end:
        f.line(GX + end * SC, yy - 4, GX + end * SC, ye + 2, col, 1.2, dash=True)
        N(GX + end * SC + 4, yy + 6, f"{end} s", col, 10, weight="bold")
    yy = ye + 18
N(GX + 120 * SC - 4, c + 26, "1 条 120 s 长尾拖住全池", RED, 10, "end", "bold")
fy = c + 30 + 2 * (8 * 14 + 18)
N(GX + 23 * SC, fy - 4, "预测的长尾 → 快车道", PURPLE, 9.5, weight="bold")
N(GX + 47 * SC, fy + 8 * 14 + 12, "凑满 batch → 主池切 Trainer", GREEN, 9.5, weight="bold")
lx = 60
ly = c + 30 + 3 * (8 * 14 + 18) + 18
for r in ["P", "D", "R", "F", "T", "S", "W", "I"]:
    fill, st, nm = ROLE[r]
    f.rect(lx, ly, 14, 11, fill, st, 0.8, 2, dash=r == "I")
    N(lx + 18, ly + 10, nm, INK, 10)
    lx += 28 + text_width(nm, 10)

# c. 利用率 vs σ
rng = np.random.default_rng(0)


def durs(sig, n=64):
    d = rng.lognormal(0, sig, n)
    return np.clip(d / d.mean() * 20, 3, 120)


def fill_time(sig):
    d = list(durs(sig, 160))
    slots = sorted(d[:64])
    nxt, done_t = 64, []
    while len(done_t) < 64:
        t = slots.pop(0)
        done_t.append(t)
        slots.append(t + d[nxt])
        nxt += 1
        slots.sort()
    return done_t[-1]


sigs = np.linspace(0, 1.5, 13)
U = {"sync": [], "async": [], "forge": []}
for sg in sigs:
    a_, b_, c_ = [], [], []
    for _ in range(120):
        d = durs(sg)
        W_r, W_t = d.sum() / 8, 80.0
        a_.append((W_r + W_t) / (8 * (d.max() + 10)))
        b_.append((W_r + W_t) / (8 * max(W_r / 6, W_t / 2)))
        tf = fill_time(sg)
        c_.append((8 * tf + W_t + 2 * (8 + W_t / 6)) / (8 * (tf + 8 + W_t / 6)))
    U["sync"].append(np.mean(a_))
    U["async"].append(np.mean(b_))
    U["forge"].append(np.mean(c_))
PX0, PW, PY0, PH = 720, 380, c + 52, 200
H(680, c + 8, "c. 集群利用率 vs 长尾方差 σ（同一坐标，模拟）")
N(680, c + 26, "64 条轨迹均值 20 s、对数正态 σ；训练 80 机器·秒；切换 8 s", MUTED, 9.5)
frame(PX0, PY0, PW, PH)
ux = lambda s_: PX0 + PW * s_ / 1.5  # noqa: E731
uy = lambda u: PY0 + PH - PH * u  # noqa: E731
for u in [0, 0.2, 0.4, 0.6, 0.8, 1.0]:
    f.line(PX0, uy(u), PX0 + PW, uy(u), "#EEF0F3", 0.8)
    N(PX0 - 6, uy(u) + 4, f"{u * 100:.0f}%", MUTED, 9.5, "end")
for s_ in [0, 0.5, 1.0, 1.5]:
    N(ux(s_), PY0 + PH + 14, f"{s_:g}", MUTED, 9.5, "middle")
N(PX0 + PW, PY0 + PH + 30, "σ（长尾越重 →）", MUTED, 9.5, "end")
for k, col, nm in [("sync", RED, "同步共置"), ("async", ORANGE, "6 + 2 分池异步"), ("forge", GREEN, "共享池 + 动态角色（简化）")]:
    poly([(ux(s_), uy(u)) for s_, u in zip(sigs, U[k])], col, 2.4)
N(ux(0.05), uy(U["sync"][0]) + 16, "短而齐：共置 100%", RED, 10, weight="bold")
N(ux(1.5) - 4, uy(U["sync"][-1]) - 8, f"同步共置 {U['sync'][-1] * 100:.0f}%", RED, 10, "end", "bold")
N(ux(1.5) - 4, uy(U["async"][-1]) + 16, f"分池 {U['async'][-1] * 100:.0f}%：训练池卡脖子", ORANGE, 10, "end", "bold")
N(ux(1.5) - 4, uy(U["forge"][-1]) - 8, f"Forge {U['forge'][-1] * 100:.0f}%", GREEN, 10, "end", "bold")
N(680, PY0 + PH + 50, "材料：长尾 3–120 s 时同步共置利用率 < 40%、bubble > 50%；", INK, 10.5, weight="bold")
N(680, PY0 + PH + 66, "短而齐的数学题上物理分池反而损失单阶段峰值算力", INK, 10.5, weight="bold")
N(680, PY0 + PH + 86, "M4：训练 batch 固定时加训练节点收益递减 → 少量算力专门清长尾", MUTED, 10)
N(60, ly + 36, "同步共置严格 on-policy（staleness = 0）；分池异步要配 SAPO / CISPO + TIS", MUTED, 10)
f.chain(60, ly + 46, ["DeepSpeed-Chat 一体", "OpenRLHF Ray 分组", "verl 单控制器 + 共置", "slime / AReaL 异步", "Forge 动态角色"], DARK, 16, 10)
y = y0 + H2 + 20

# ================= ③ 预测式 P/D =================
H3 = 330
y0 = y
c = f.section(y0, H3, "③ rollout 能预测：提前调 P/D 配比、5–10 s 原地热切换，吞吐 +51%（vs 固定）/ +13%（vs 反应式）", "SYS.8.4")
H(60, c + 8, "a. 一次迭代里 prefill 需求的变化与三种 P/D 划分（同一坐标，示意）")
QX0, QW, QY0, QH = 110, 520, c + 30, 170
frame(QX0, QY0, QW, QH)
ts = np.linspace(0, 100, 201)
demand = 0.85 * np.exp(-ts / 12) + 0.25 + 0.18 * np.exp(-((ts - 62) / 9) ** 2)
qx = lambda t: QX0 + QW * t / 100  # noqa: E731
qy = lambda v: QY0 + QH - QH * v  # noqa: E731
f.path("M" + " L".join(f"{qx(t):.1f} {qy(v):.1f}" for t, v in zip(ts, demand)) + f" L{qx(100):.1f} {qy(0):.1f} L{qx(0):.1f} {qy(0):.1f} Z",
       "none", 0, "#DCEBFA")
poly([(qx(t), qy(v)) for t, v in zip(ts, demand)], BLUE, 2)
fixed = np.full_like(ts, 0.45)
react = np.empty_like(ts)
cur = 0.45
for i, t in enumerate(ts):
    lag = demand[max(0, i - 16)]
    if abs(lag - cur) > 0.08:
        cur = lag
    react[i] = cur
pred = np.empty_like(ts)
for i in range(len(ts)):
    pred[i] = np.round(demand[min(len(ts) - 1, i + 4)] * 8) / 8
poly([(qx(t), qy(v)) for t, v in zip(ts, fixed)], GRAY, 1.8, True)
poly([(qx(t), qy(v)) for t, v in zip(ts, react)], ORANGE, 1.8)
poly([(qx(t), qy(v)) for t, v in zip(ts, pred)], GREEN, 2.2)
mis = {k: float(np.mean(np.abs(v - demand))) for k, v in [("fixed", fixed), ("react", react), ("pred", pred)]}
for v, lab in [(0, "0"), (0.5, "50%"), (1.0, "100%")]:
    N(QX0 - 6, qy(v) + 4, lab, MUTED, 9.5, "end")
N(QX0 - 6, QY0 - 6, "prefill 份额", MUTED, 9.5, "end")
N(QX0 + QW, QY0 + QH + 14, "迭代内时间 →", MUTED, 9.5, "end")
N(qx(2), qy(0.98), "新权重让旧 KV 全失效：开头全员 prefill", BLUE, 9.5, weight="bold")
N(qx(52), qy(0.62), "工具返回 → 再 prefill", BLUE, 9.5, weight="bold")
for k, (nm, col, key) in enumerate([("固定比例", GRAY, "fixed"), ("反应式：看队列，滞后且抖", ORANGE, "react"), ("预测式：每 5 s 预测剩余负载", GREEN, "pred")]):
    yy = QY0 + QH + 30 + k * 18
    f.line(QX0, yy - 4, QX0 + 22, yy - 4, col, 2, dash=key == "fixed")
    N(QX0 + 28, yy, f"{nm}    失配 {mis[key] * 100:.0f}%（示意）", col, 10, weight="bold")
RX = 690
dashed_v(RX - 20, c + 4, y0 + H3 - 16)
H(RX, c + 8, "b. 为什么能预测：rollout 是封闭系统")
for k, s_ in enumerate(["并发与进出受框架约束", "每会话状态集中在 AFlow 会话表", "工具调用结束必进下一轮或终止", "模拟用户瞬时响应"]):
    f.rect(RX, c + 22 + k * 22, 8, 8, GREEN, "none", 0, 2)
    N(RX + 14, c + 31 + k * 22, s_, INK, 10.5)
N(RX, c + 126, "预测器输出：剩余工具耗时、工具输出 token、剩余轮数与生成 token", MUTED, 10)
N(RX, c + 142, "代价模型含 HBM KV 容量约束与切换成本；净收益过阈值才切", MUTED, 10)
H(RX, c + 172, "c. 原地热切换 5–10 s")
f.rect(RX, c + 186, 210, 26, "#F6F7F9", GRAY, 1, 4)
f.rect(RX + 2, c + 188, 100, 22, ROLE["P"][0], BLUE, 0.8, 3)
N(RX + 52, c + 203, "Prefill 图", BLUE, 9.5, "middle", "bold")
f.rect(RX + 106, c + 188, 102, 22, "#FFFFFF", ORANGE, 0.8, 3, dash=True)
N(RX + 157, c + 203, "Decode 图（预留）", ORANGE, 9.5, "middle", "bold")
N(RX + 220, c + 203, "启动时两套都预捕获在预留虚拟地址", INK, 10)
N(RX, c + 232, "切换时只把物理显存映射给当前角色；在途请求带已生成前缀续跑", INK, 10)
N(RX, c + 248, "除权重通信与重分片外几乎零额外开销（同 SYS.6.2 的 VMM 技巧）", MUTED, 10)
y = y0 + H3 + 20

# ================= ④ 陈旧度 =================
H4 = 350
y0 = y
c = f.section(y0, H4, "④ Windowed FIFO 限住陈旧度；卡在窗口头的长尾优先送快车道迁 KV，P90 / P99 陈旧度 −37% / −68%", "SYS.8.5")
H(60, c + 8, "a. prompt 组按进入顺序排开，窗口从「最老未完成组」起")
groups = ["done", "done", "tail", "done", "run", "done", "run", "new", "wait"]
for i, g in enumerate(groups):
    x = 60 + i * 62
    fill, st, lab = {"done": ("#DFF3E4", GREEN, "已完成"), "tail": ("#FDE2E1", RED, "长尾卡住"), "run": ("#FDEBD3", ORANGE, "在跑"),
                     "new": ("#DCEBFA", BLUE, "新放入"), "wait": ("#F3F4F6", GRAY, "等窗口")}[g]
    f.rect(x, c + 26, 56, 34, fill, st, 1.4 if g == "tail" else 1, 5, dash=g == "wait")
    N(x + 28, c + 42, f"g{i + 1}", st, 10.5, "middle", "bold")
    N(x + 28, c + 55, lab, st, 9, "middle")
f.rect(60 + 2 * 62 - 4, c + 20, 6 * 62 + 2, 46, "none", PURPLE, 1.6, 8, dash=True)
N(60 + 2 * 62, c + 82, "窗口 W = 6：g3 不完成，g9 进不来", PURPLE, 10.5, weight="bold")
N(60, c + 82, "只消费已完成组", GREEN, 10.5, weight="bold")
f.curve(60 + 2 * 62 + 28, c + 62, 60 + 2 * 62 + 28, c + 116, 40, PURPLE, 1.4)
f.rect(60 + 2 * 62 - 20, c + 118, 110, 26, "#D9CCF5", PURPLE, 1.4, 6)
N(60 + 2 * 62 + 35, c + 136, "Fast MegaEngine", PURPLE, 10.5, "middle", "bold")
N(60 + 2 * 62 + 100, c + 128, "直接迁 KV，免重 prefill", INK, 10)
N(60 + 2 * 62 + 100, c + 144, "按片段记策略版本 + 行为 logprob", INK, 10)
N(60, c + 176, "路由优先级 = 预测剩余（轮数、输出长度、工具耗时）× 阻塞程度", INK, 10.5, weight="bold")
N(60, c + 194, "卡在窗口头、组里最后一条未完成的最优先", MUTED, 10)
N(60, c + 216, "OPD：学生切 Trainer 后，空闲专家节点热切成 Fast MegaEngine", MUTED, 10)
N(60, c + 232, "纯 RL：共置池留一小部分节点跑 Fast MegaEngine，其余切 Trainer", MUTED, 10)
N(60, c + 254, "演进：partial rollout 分段续写 → 有界异步 + IS 校正 → 窗口 + 快车道", DARK, 10)


def stale(fast, N_=20000, T=15, sig=1.2):
    st = rng.uniform(0, 4000, N_)
    d = rng.lognormal(0, sig, N_)
    d = np.clip(d / d.mean() * 20, 3, 600)
    if fast:
        pr = d * rng.lognormal(0, 0.3, N_)
        m = pr > np.quantile(pr, 0.9)
        d = np.where(m & (d > 10), 10 + (d - 10) / 2.5, d)
    return np.floor((st + d) / T) - np.floor(st / T)


s0, s1 = stale(False), stale(True)
SX0, SW, SY0, SH = 690, 420, c + 40, 180
H(650, c + 8, "b. 每条轨迹的陈旧度分布（同一坐标，模拟）")
N(650, c + 26, "每 15 s 一步更新；预测 top-10% 长尾 10 s 后迁快车道，提速 2.5×", MUTED, 9.5)
frame(SX0, SY0, SW, SH)
bins = np.arange(0, 13)
h0 = np.array([(s0 >= b).mean() for b in bins])
h1 = np.array([(s1 >= b).mean() for b in bins])
sx_ = lambda b: SX0 + 10 + b * (SW - 20) / 12  # noqa: E731
sy_ = lambda p: SY0 + SH - SH * (math.log10(max(p, 1e-4)) + 4) / 4  # noqa: E731
for p in [1, 0.1, 0.01, 0.001, 0.0001]:
    f.line(SX0, sy_(p), SX0 + SW, sy_(p), "#EEF0F3", 0.8)
    N(SX0 - 6, sy_(p) + 4, f"{p * 100:g}%", MUTED, 9.5, "end")
for b in range(0, 13, 2):
    N(sx_(b), SY0 + SH + 14, f"≥{b}", MUTED, 9.5, "middle")
N(SX0 + SW, SY0 + SH + 30, "陈旧度（策略落后几步）", MUTED, 9.5, "end")
poly([(sx_(b), sy_(p)) for b, p in zip(bins, h0)], RED, 2.2)
poly([(sx_(b), sy_(p)) for b, p in zip(bins, h1)], GREEN, 2.2)
p0, p1 = np.percentile(s0, [90, 99]), np.percentile(s1, [90, 99])
N(sx_(7), sy_(h0[7]) - 8, f"无快车道：P90 {p0[0]:g} 步、P99 {p0[1]:g} 步", RED, 10, weight="bold")
N(sx_(3.6), sy_(h1[6]) + 4, f"快车道：P90 {p1[0]:g}、P99 {p1[1]:g}", GREEN, 10, weight="bold")
N(650, SY0 + SH + 50, f"模拟：P90 −{(1 - p1[0] / p0[0]) * 100:.0f}%、P99 −{(1 - p1[1] / p0[1]) * 100:.0f}%；材料：−37% / −68%，吞吐不降",
  GREEN, 10.5, weight="bold")
N(650, SY0 + SH + 68, "纵轴 = 陈旧度 ≥ x 的轨迹占比（对数）：尾巴被整段砍短", MUTED, 10)
y = y0 + H4 + 20

# ================= ⑤ 搬权重 =================
H5 = 400
y0 = y
c = f.section(y0, H5, "⑤ 搬权重：3T 模型 < 10 s 切换；40+ 专家只传 1%–10% 的差值；坏一台 1 分钟内恢复", "SYS.8.6 · SYS.8.7 · SYS.8.8")
H(60, c + 8, "a. 3T 模型训练 → rollout 权重切换，三代做法")
for k, (nm, v, col, lab) in enumerate([("落盘再加载（共享文件系统）", 100, RED, "> 100 s"), ("NCCL 广播 / 进程内 reshard", 0, BLUE, "共置下秒级（无 3T 实测）"),
                                       ("Checkpoint Service：池中预载 + RDMA 拉分片", 10, GREEN, "< 10 s")]):
    yy = c + 24 + k * 26
    N(330, yy + 14, nm, INK, 10.5, "end", "bold")
    if v:
        f.rect(338, yy + 2, v * 3.2, 18, col, "none", 0, 3)
    N(344 + v * 3.2, yy + 15, lab, col, 10.5, weight="bold")
f.chain(60, c + 108, ["共享文件系统", "DRAM / SSD 存储池", "HBM"], BLUE, 18, 10.5)
N(420, c + 124, "一个平面：权重同步、P/D 热切换、专家时分复用，跨布局重分片", MUTED, 10)
N(60, c + 150, "FP4 rollout 同步用随机舍入，防格内小更新丢失（见 RL2）", MUTED, 10)
DY = c + 176
dashed_h(DY - 10)
H(60, DY + 8, "b. MOPD：40+ 冻结专家轮流上卡打分（条宽与 base 同比例）")
f.rect(60, DY + 22, 260, 26, "#E5E7EB", GRAY, 1, 4)
N(190, DY + 40, "共享 base（常驻）= 100%", INK, 10.5, "middle", "bold")
for k, (nm, lo, hi) in enumerate([("压缩 ΔW 区间", 0.01, 0.10)]):
    yy = DY + 56
    f.rect(60, yy, 260 * hi, 18, "#DFF3E4", GREEN, 1, 3, dash=True)
    f.rect(60, yy, 260 * lo, 18, GREEN, "none", 0, 2)
    N(60 + 260 * hi + 8, yy + 13, "ΔW 1%–10%（材料）", GREEN, 10.5, weight="bold")
N(60, DY + 96, "W_{expert} = W_{base} + decompress(ΔW)，加速器上解压", INK, 10.5, weight="bold")
N(60, DY + 114, "专家都从共享 base 微调 → 差值小、可压缩（BitDelta 压到 1 bit）", MUTED, 10)
N(60, DY + 134, "切换：候选队列深度明显超过当前专家才换；", INK, 10)
N(60, DY + 150, "阻塞模式：下一 batch 只差少量样本，抢占切到卡住窗口头的专家", INK, 10)
FX = 640
dashed_v(FX - 20, DY - 4, y0 + H5 - 16)
H(FX, DY + 8, "c. 一台机器的进程崩了（时间轴示意）")
tl = [(0, 2, RED, "崩"), (2, 7, BLUE, "认领 ≈ 7 s"), (9, 5, GREEN, "续跑")]
for t0, d, col, lab in tl:
    f.rect(FX + t0 * 22, DY + 24, d * 22, 20, col, "none", 0, 3, op=0.85)
    N(FX + t0 * 22 + d * 11, DY + 38, lab, "#FFFFFF", 9.5, "middle", "bold")
N(FX + 14 * 22 + 8, DY + 38, "端到端 < 1 分钟", BLUE, 10.5, weight="bold")
layers = [("① 每迭代异步快照", "最多丢 1 次迭代；host 副本释放后挂进 KV 缓存池"), ("② HBM 常驻", "holder 守护进程持有权重句柄，崩溃权重仍活着"),
          ("③ 分级处理", "瞬时就地重启；ECC / NIC 换备机，不重启作业"), ("④ 可抢占备机池", "平时跑低优 rollout、贡献 DRAM / SSD")]
for k, (a, b) in enumerate(layers):
    N(FX, DY + 70 + k * 20, a, INK, 10.5, weight="bold")
    N(FX + 120, DY + 70 + k * 20, b, MUTED, 10)
N(FX, DY + 156, "对照：整作业重启 → 在途轨迹全丢、从 checkpoint 重来", RED, 10, weight="bold")
y = y0 + H5 + 20

# ================= ⑥ AFlow =================
H6 = 272
y0 = y
c = f.section(y0, H6, "⑥ 任何 agent 外壳只改 base_url 就能进 RL：网关记下 token 与行为 logprob，并给每次调用定 mask", "SYS.8.9")
hs = [("Claude Code", BLUE), ("Codex", GREEN), ("OpenCode", ORANGE), ("MiniMax Code", PURPLE)]
for k, (nm, col) in enumerate(hs):
    f.rect(60, c + 14 + k * 34, 130, 26, "#FFFFFF", col, 1.4, 13)
    N(125, c + 32 + k * 34, nm, col, 10.5, "middle", "bold")
    f.arrow(192, c + 27 + k * 34, 268, c + 80, col, 1)
N(60, c + 162, "黑盒 / 白盒都行，40+ harness × 任务、数百万沙箱", MUTED, 10)
f.box(272, c + 20, 200, 120, "idx", 10)
H(372, c + 42, "AFlow 网关", INK, 13, "middle")
N(372, c + 62, "/s/{会话 ID}/v1/…", MUTED, 10, "middle")
N(372, c + 84, "注入：训练 T = 1，评测贪心", INK, 10, "middle")
N(372, c + 102, "预算取最小、轨迹 ID", INK, 10, "middle")
N(372, c + 122, "记 requested + applied 两份", MUTED, 10, "middle")
f.arrow(474, c + 80, 540, c + 80, INK, 1.4)
f.box(544, c + 50, 120, 60, "ffn", 8)
H(604, c + 76, "推理引擎", INK, 12, "middle")
N(604, c + 94, "rollout", MUTED, 10, "middle")
H(700, c + 14, "落盘每次调用 → 分类 → mask", INK, 12)
calls = [("主对话轮", "1", GREEN), ("上下文压缩", "0", GRAY), ("辅助：标题 / sidecar 摘要", "0", GRAY), ("被截断的轨迹", "奖励 0", RED)]
for k, (nm, m, col) in enumerate(calls):
    yy = c + 28 + k * 30
    f.rect(700, yy, 210, 24, "#FFFFFF", col, 1.1, 4)
    N(710, yy + 16, nm, col, 10.5, weight="bold")
    f.rect(920, yy, 70, 24, "#DFF3E4" if m == "1" else ("#FDE2E1" if col == RED else "#F3F4F6"), col, 1.1, 4)
    N(955, yy + 16, f"mask {m}" if m in "01" else m, col, 10.5, "middle", "bold")
f.arrow(666, c + 66, 696, c + 42, INK, 1.1)
N(700, c + 160, "存 completion_ids + 采样时 logprob，不重分词、不事后重算 → IS 比率正确", DARK, 10.5, weight="bold")
N(700, c + 180, "通用签名会漏掉 harness 特有提示 → 逐 harness 写 recipe", MUTED, 10)
f.chain(60, c + 190, ["任务表示：Harbor / Uni-Agent / AFlow", "Agent + Service 原语", "运行时：数千有状态会话"], MUTED, 16, 10)
y = y0 + H6 + 20

# ================= ⑦ 训推逐位一致 + Tree-MSA =================
H7 = 670
y0 = y
c = f.section(y0, H7, "⑦ 训推逐位一致：归约顺序一变，logprob 末位就变；共享前缀合成树只算一次，打包时主路径优先", "SYS.9.1 · SYS.9.2 · SYS.9.3")
rng2 = np.random.default_rng(1)
hv = rng2.normal(0, 1, 4096).astype(np.float32)
Wv = rng2.normal(0, 0.02, (8, 4096)).astype(np.float32)


def logp(split):
    z = []
    for v in range(8):
        prod = (hv * Wv[v]).astype(np.float32)
        acc = np.float32(0)
        for part in np.array_split(prod, split):
            acc = np.float32(acc + np.cumsum(part, dtype=np.float32)[-1])
        z.append(acc)
    z = np.array(z, np.float32)
    m = z.max()
    return z - np.float32(m + np.log(np.sum(np.exp(z - m), dtype=np.float32)))


lp1, lp4, lp16 = logp(1), logp(4), logp(16)
H(60, c + 8, "a. 同一个隐藏向量（d = 4096）× 同一行权重，只改 K 维累加的切法（float32，本例算得）")
rows_ = [("训练侧：split-k = 1", lp1, None), ("推理 batch 1：split-k = 4", lp4, lp1), ("推理 batch 8：split-k = 16", lp16, lp1)]
for k, (nm, v, ref) in enumerate(rows_):
    yy = c + 28 + k * 30
    N(250, yy + 15, nm, INK, 11, "end", "bold")
    for j in range(3):
        s_ = f"{v[j]:.7f}"
        diff = ref is not None and v[j] != ref[j]
        f.rect(262 + j * 112, yy, 104, 22, "#FDE2E1" if diff else "#F6F7F9", RED if diff else GRAY, 1, 4)
        N(314 + j * 112, yy + 15, s_, RED if diff else INK, 10.5, "middle", "bold")
    if ref is not None:
        dmax = float(np.abs(v - ref).max())
        N(606, yy + 15, f"最大差 {dmax:.1e} → 比率 e^Δ ≠ 1", RED, 10.5, weight="bold")
N(262, c + 20, "token 0、1、2 的 logprob", MUTED, 9.5)
f.verdict(60, c + 136, True, "batch invariance：split-k = 1、固定归约树 → 任何 batch 下 Δ ≡ 0、比率 ≡ 1", 11)
N(60, c + 156, "逐模块对齐：同一量化器与字节布局；router / indexer 打分与 top-k 选块两侧同 kernel；", INK, 10.5)
N(60, c + 172, "先保 rollout：MoE 训练侧调推理 MegaMoE，RMSNorm 推理侧镜像训练；全开后效率比 95.64%", MUTED, 10)
f.chain(60, c + 182, ["容忍 mismatch + TIS", "batch-invariant kernel", "逐模块向瓶颈侧对齐"], DARK, 16, 10)
N(560, c + 196, "对齐后 RL.3.6 的 mismatch 补偿可大幅简化", MUTED, 10)
# Tree-MSA
TY = c + 214
dashed_h(TY - 8)
H(60, TY + 8, "b. 一条轨迹 3 次调用共享系统提示（沿 KV 块边界切）")
SC2 = 0.95
calls_ = [("A", [(160, "#E5E7EB"), (64, "#FDEBD3"), (6, "#FBD3A8")]), ("B", [(160, "#E5E7EB"), (64, "#FDEBD3"), (56, "#BBD7F3")]),
          ("C", [(160, "#E5E7EB"), (90, "#DFF3E4")])]
for k, (nm, parts) in enumerate(calls_):
    yy = TY + 22 + k * 26
    H(76, yy + 14, nm, INK, 12, "end")
    x = 84
    for n_, cl in parts:
        f.rect(x, yy, n_ * SC2, 20, cl, "#9AA3B2", 0.8)
        x += n_ * SC2
    N(x + 6, yy + 14, f"{sum(p[0] for p in parts)}", INK, 10.5, weight="bold")
indep = sum(sum(p[0] for p in parts) for _, parts in calls_)
tree_tok = 160 + 64 + 6 + 56 + 90
N(84, TY + 116, f"独立训练 230 + 280 + 250 = {indep} token", RED, 11, weight="bold")
f.arrow(400, TY + 60, 440, TY + 60, INK, 1.6, "合并")
tx = 452
f.rect(tx, TY + 50, 160 * SC2, 20, "#E5E7EB", "#9AA3B2", 0.8)
N(tx + 76, TY + 64, "系统提示 160", INK, 10, "middle", "bold")
bx = tx + 160 * SC2


def node(x0, y0_, x1, y1, n_, cl, lab, out=False):
    f.path(f"M{x0} {y0_} C {x0 + 10} {y0_}, {x1 - 10} {y1 + 10}, {x1} {y1 + 10}", "#4B5563", 1)
    f.rect(x1, y1, n_ * SC2, 20, cl, "#9AA3B2", 0.8)
    N(x1 + n_ * SC2 + 4 if out else x1 + n_ * SC2 / 2, y1 + 14, lab, INK, 9.5, "start" if out else "middle", "bold")


node(bx, TY + 60, bx + 14, TY + 34, 64, "#FDEBD3", "共享 64")
qx_ = bx + 14 + 64 * SC2
node(qx_, TY + 44, qx_ + 14, TY + 14, 6, "#FBD3A8", "A 尾 6", True)
node(qx_, TY + 44, qx_ + 14, TY + 40, 56, "#BBD7F3", "B 尾 56")
node(bx, TY + 60, bx + 14, TY + 80, 90, "#DFF3E4", "C 尾 90")
N(tx, TY + 116, f"树 160 + 64 + 6 + 56 + 90 = {tree_tok} token（−{(1 - tree_tok / indep) * 100:.1f}%）", GREEN, 11, weight="bold")
N(tx, TY + 134, "树 mask：每个 token 只看祖先；loss 按位置拆回，梯度精确等价", MUTED, 10)
IX = 900
dashed_v(IX - 16, TY - 4, TY + 140)
H(IX, TY + 8, "c. 树里稀疏选块也守 mask", INK, 11.5)
for i, (lab, vis) in enumerate([("sys", 1), ("共享", 1), ("A 尾", 0), ("B 尾", 1)]):
    xx = IX + i * 54
    f.rect(xx, TY + 22, 48, 24, "#DFF3E4" if vis else "#FDE2E1", GREEN if vis else RED, 1.2, 3)
    N(xx + 24, TY + 38, lab, GREEN if vis else RED, 9.5, "middle", "bold")
N(IX, TY + 64, "B 尾的 query：兄弟 A 尾永不进候选", RED, 10.5, weight="bold")
N(IX, TY + 82, "CP 按祖先路径长度（真实扫描量）切", INK, 10)
N(IX, TY + 98, "课程：物理因果 mask 有违规选块，", MUTED, 10)
N(IX, TY + 114, "树感知后违规 0", MUTED, 10)
# 打包
PY = TY + 156
dashed_h(PY - 8)
H(60, PY + 8, "d. 树超出行容量 M = 1,600 时怎么拆行：同一棵 agent 轨迹树，两种打包（本例算得）")
nodes = {"S": (None, 300, "系统 + 任务"), "T1": ("S", 200, "轮 1"), "T2": ("T1", 250, "轮 2"), "T3": ("T2", 300, "轮 3"),
         "T4": ("T3", 250, "轮 4"), "C1": ("T3", 120, "压缩"), "G1": ("T1", 180, "子 agent"), "G2": ("G1", 200, "子 agent 2"),
         "X": ("S", 40, "标题"), "Y": ("S", 80, "摘要")}
NC = {"S": "#E5E7EB", "T1": "#DCEBFA", "T2": "#BBD7F3", "T3": "#9CC3EC", "T4": "#7DB0E6", "C1": "#FDEBD3", "G1": "#DFF3E4",
      "G2": "#B7E1C2", "X": "#ECE6FA", "Y": "#D9CCF5"}


def path_of(n):
    out = []
    while n:
        out.append(n)
        n = nodes[n][0]
    return out[::-1]


def pack(order, M=1600):
    rows = []
    for leaf in order:
        need = path_of(leaf)
        for r in rows:
            add = [n for n in need if n not in r]
            if sum(nodes[n][1] for n in r) + sum(nodes[n][1] for n in add) <= M:
                r.extend(add)
                break
        else:
            rows.append(list(need))
    return rows


ins = pack(["X", "G2", "C1", "Y", "T4"])
mpf = pack(["T4", "C1", "G2", "X", "Y"])
tree_total = sum(v[1] for v in nodes.values())
indep2 = sum(sum(nodes[n][1] for n in path_of(l)) for l in ["T4", "C1", "G2", "X", "Y"])
for k, (nm, rows, col) in enumerate([("按调用到达顺序", ins, RED), ("main-path-first", mpf, GREEN)]):
    by_ = PY + 30 + k * 76
    N(180, by_ + 14, nm, col, 11, "end", "bold")
    seen = set()
    tot = 0
    for ri, r in enumerate(rows):
        x = 190
        yy = by_ + ri * 26
        for n in r:
            w_ = nodes[n][1] * 0.42
            dup = n in seen
            f.rect(x, yy, w_, 20, NC[n], RED if dup else "#9AA3B2", 1.6 if dup else 0.8, 2)
            if w_ > 26:
                N(x + w_ / 2, yy + 14, n, RED if dup else INK, 9, "middle", "bold")
            x += w_
            tot += nodes[n][1]
        seen.update(r)
        f.line(190 + 1600 * 0.42, yy - 2, 190 + 1600 * 0.42, yy + 22, GRAY, 1, dash=True)
    N(190 + 1600 * 0.42 + 10, by_ + 14, f"{len(rows)} 行 · 共 {tot:,} token", col, 10.5, weight="bold")
    N(190 + 1600 * 0.42 + 10, by_ + 32, f"重复前缀 {tot - tree_total:,}", col, 10.5, weight="bold")
N(60, PY + 186, f"红框 = 为了让分支看到祖先而重复放的前缀。树本身 {tree_total:,} token；5 次调用独立训练 {indep2:,} token", MUTED, 10)
N(60, PY + 202, "M4：heavy-path-first 展平，可见祖先聚成少数连续 span；mask 预编译成跨层执行计划", GREEN, 10, weight="bold")
N(60, PY + 218, "后期每 step 训练 1.77×（AutomationBench）；0.5B 验证 loss / 梯度差在 fp32 舍入量级", GREEN, 10, weight="bold")
y = y0 + H7 + 20

# ================= ⑧ 两级 EPLB + 视觉复用 =================
H8 = 290
y0 = y
c = f.section(y0, H8, "⑧ rollout 记下了路由：下一步训练照着摆专家（跨节点换 + 节点内复制）；视觉特征只算一次", "SYS.9.4 · SYS.9.5")
rng3 = np.random.default_rng(1)
E = 8
base = np.array([2.0, 1.4, 1.0, 0.9, 0.8, 0.7, 0.6, 0.6])
loads, cur = [], base.copy()
for t in range(120):
    cur = cur * rng3.lognormal(0, 0.15, E)
    cur = cur / cur.sum() * 8
    loads.append(cur.copy())
loads = np.array(loads)
assigns = [p for p in itertools.permutations(range(E)) if all(p[2 * g] < p[2 * g + 1] for g in range(4))]


def gpu_l(perm, lv):
    return np.array([lv[perm[2 * g]] + lv[perm[2 * g + 1]] for g in range(4)])


def best(pred):
    return min(assigns, key=lambda p: gpu_l(p, pred).max())


def dup(perm, lv):
    G = gpu_l(perm, lv)
    out = G.copy()
    for n in range(2):
        hi, lo = (2 * n, 2 * n + 1) if G[2 * n] >= G[2 * n + 1] else (2 * n + 1, 2 * n)
        hot = max(lv[perm[2 * hi]], lv[perm[2 * hi + 1]])
        mv = min(hot / 2, (G[hi] - G[lo]) / 2)
        out[hi] -= mv
        out[lo] += mv
    return out


res = {k: [] for k in ["static", "hist", "roll", "dup"]}
mmr = lambda G: G.max() / G.mean()  # noqa: E731
for t in range(20, 120):
    lv = loads[t]
    pr = best(lv * rng3.lognormal(0, 0.05, E))
    res["static"].append(mmr(gpu_l(tuple(range(E)), lv)))
    res["hist"].append(mmr(gpu_l(best(loads[t - 20:t].mean(0)), lv)))
    res["roll"].append(mmr(gpu_l(pr, lv)))
    res["dup"].append(mmr(dup(pr, lv)))
avg = {k: float(np.mean(v)) for k, v in res.items()}
H(60, c + 8, "a. 每卡专家负载 max/mean（8 专家、2 节点 × 2 卡；负载逐步漂移，100 步平均，模拟）")
items = [("不调整", avg["static"], GRAY, "固定放置"), ("历史外推 EPLB", avg["hist"], ORANGE, "按过去 20 步平均摆"),
         ("rollout 预测 shuffle", avg["roll"], BLUE, "按本步路由统计跨节点换专家"), ("+ 节点内 duplication", avg["dup"], GREEN, "热专家流到同节点另一卡，只活一层")]
for k, (nm, v, col, note) in enumerate(items):
    yy = c + 28 + k * 30
    N(200, yy + 14, nm, col if col != GRAY else INK, 10.5, "end", "bold")
    f.rect(208, yy + 2, (v - 1) / 1.6 * 240, 18, col, "none", 0, 3)
    N(214 + (v - 1) / 1.6 * 240, yy + 15, f"{v:.2f}", col if col != GRAY else INK, 10.5, weight="bold")
    N(500, yy + 15, note, MUTED, 10)
N(60, c + 158, "为什么分两级：训练侧有优化器状态、跨节点带宽受限 → 跨节点只在 step 前 shuffle（连优化器状态一起搬）；", INK, 10)
N(60, c + 174, "每层执行时才在节点内复制，buffer 只活一层、不增常驻显存；rollout 侧无优化器状态，权重同步时自由调", INK, 10)
N(60, c + 196, "材料：训练 +15%、Decode +18%（半异步滞后有界，统计时效有保证）", GREEN, 10.5, weight="bold")
N(60, c + 214, "关键是「哪一步的统计」：rollout 统计 ≈ 下一训练步的负载，比历史外推更准；单靠摆放压不住单个热专家", MUTED, 10)
VX = 820
dashed_v(VX - 20, c + 4, y0 + H8 - 16)
H(VX, c + 8, "b. 视觉：ViT 冻结 + 预处理逐位一致")
f.rect(VX, c + 26, 100, 30, "#FDEBD3", ORANGE, 1.2, 6)
N(VX + 50, c + 46, "Vision Encoder", INK, 10, "middle", "bold")
f.arrow(VX + 102, c + 41, VX + 134, c + 41, INK, 1.2)
f.rect(VX + 138, c + 26, 110, 30, "#F3EEE7", "#8B6F47", 1.2, 6)
N(VX + 193, c + 46, "全局存储池", INK, 10.5, "middle", "bold")
f.arrow(VX + 193, c + 58, VX + 193, c + 82, INK, 1.2)
f.rect(VX + 138, c + 84, 110, 28, *KIND["idx"], 1.2, 6)
N(VX + 193, c + 103, "Trainer 直接读", INK, 10.5, "middle", "bold")
N(VX, c + 136, "训练零视觉重算，HBM 不放原图与 ViT 激活", INK, 10)
N(VX, c + 152, "异构 ViT 不再扰乱 PP 均衡（对比 SYS2 ⑥）", INK, 10)
N(VX, c + 170, "未命中：编码池当 stage 0 之前的远程阶段", MUTED, 10)
N(VX, c + 194, "多模态 RL 吞吐 +4.6%（报告）", GREEN, 10.5, weight="bold")
N(VX, c + 210, "+5%–10%（博客，随视觉负载变化）", GREEN, 10.5, weight="bold")
y = y0 + H8 + 20

y = lineage_panel(f, y, "SYS3", "⑨")
finish(f, y, "SYS3", "账本：长尾 3–120 s，同步共置 bubble > 50%、利用率 < 40%；"
       f"利用率模拟 σ=1.5：共置 {U['sync'][-1] * 100:.0f}% / 分池 {U['async'][-1] * 100:.0f}% / 动态角色 {U['forge'][-1] * 100:.0f}%；"
       "预测式 P/D 吞吐 +51% / +13%，热切换 5–10 s；"
       f"陈旧度模拟 P90 {p0[0]:g}→{p1[0]:g}、P99 {p0[1]:g}→{p1[1]:g} 步，材料 −37% / −68%；3T 权重切换 < 10 s（文件系统 > 100 s）；Delta 1%–10%；"
       f"认领约 7 秒，恢复不到 1 分钟；切法不同 logprob 差约百万分之一，效率比 95.64%；树合并 {indep} → {tree_tok}，每步 1.77 倍；"
       f"EPLB 模拟 {avg['static']:.2f} → {avg['dup']:.2f}，材料训练 +15% / Decode +18%；视觉 +4.6% / +5%–10%。"
       "示意：8 台机器与各段时长、P/D 需求曲线")

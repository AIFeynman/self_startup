"""F1 Forge：RL 调度与 P/D 角色切换（第 23、26 课配图）。
数字：原文 §6.4.1 与 Forge V2 博客（+51% / +13%、5–10 s、P90 −37% / P99 −68%、<10 s vs >100 s、40+ 专家）；
节点数、会话数、吞吐、时间轴为第 23 课仿真里的假设值，图上标“示意 / 假设”。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

ROLE = {"P": ("#FBD3A8", "#E0893A", "Prefill"), "D": ("#BBD7F3", "#3F86CC", "Decode"),
        "F": ("#D9CCF5", "#7C5CC4", "Fast MegaEngine"), "T": ("#B7E1C2", "#3E9A5C", "Trainer"),
        "S": ("#DADFE6", "#8A94A6", "权重广播"), "X": ("#4B5563", "#4B5563", "切换"),
        "E": ("#F7C6D6", "#CC5B83", "专家打分"), "I": ("#FFFFFF", "#C3C9D3", "空闲"), "W": ("#FDE2E1", RED, "空等")}

N_SESS, CTX, NODES, THETA_P = 256, 10_000, 16, 6000
REPREFILL = N_SESS * CTX
T_ALL_P = REPREFILL / (NODES * THETA_P)
T_FIX_P = REPREFILL / (4 * THETA_P)
SW = 8

W, H = 1200, 3310
f = Fig(W, H, "Forge：同一批卡怎么在 Prefill、Decode、训练之间切换，长尾怎么不拖整轮",
        f"例子：一次 agentic RL 迭代 · {NODES} 节点共置池 · {N_SESS} 条在途会话、平均上下文 1 万 token（规模为第 23 课的假设值）")


def lane(x0, y, h, segs, sc, labels=True, size=10):
    for t0, t1, r in segs:
        fill, st, name = ROLE[r]
        f.rect(x0 + t0 * sc, y, (t1 - t0) * sc, h, fill, st, 0.6, 0, dash=(r == "I"))
        short = {"P": "P", "D": "D", "F": "Fast", "T": "Trainer", "S": "", "X": "", "E": "打分", "I": "", "W": "空等"}[r]
        if labels and short and (t1 - t0) * sc > len(short) * size * 0.6 + 6:
            f.text(x0 + (t0 + t1) / 2 * sc, y + h / 2 + size * 0.36, short, size, "middle", "bold", st, halo=False)


def sbar(x, y, items, scale, h=16, label_w=96, unit="s"):
    for k, (name, v, col, note) in enumerate(items):
        yy = y + k * (h + 12)
        f.text(x + label_w - 8, yy + h - 3, name, 11.5, "end")
        f.rect(x + label_w, yy, max(v * scale, 1.5), h, col, "none", 0, 3)
        f.text(x + label_w + v * scale + 6, yy + h - 3, note, 11, "start", "bold", col)


def legend(x, y, keys, size=11):
    for k in keys:
        fill, st, name = ROLE[k]
        f.rect(x, y - 10, 16, 12, fill, st, 0.8)
        f.text(x + 22, y, name, size)
        x += 22 + len(name.encode("gbk")) * size * 0.5 + 18
    return x


# ================= ① 怎么做 =================
Y1 = 96
y = f.section(Y1, 720, "① 怎么做：新权重让旧 KV 全失效 → 全员 Prefill → 按预测调 P/D → 凑满 batch 主池训练、快车道收尾",
              "FORGE-01 · FORGE-02")
f.chain(60, y - 4, ["AFlow：会话表 + 轨迹预测器", "每 5 s 上报", "RL Scheduler：前瞻代价模型", "切节点角色 / 送快车道"], PURPLE)
legend(60, y + 44, ["P", "D", "F", "T", "S", "X"])
f.text(1150, y + 44, "时间轴为示意（假设值），只看先后与占比", 11, "end", color=MUTED)
f.text(60, y + 76, "池子里还有：", 11.5, "start", "bold")
px_ = 140
for s_, col in [("EPD 解耦：Vision Encoder 节点推理与训练共享", "#CC5B83"),
                ("OPD：独立 Expert Node 池，Expert Scheduler 换权重", "#CC5B83"),
                ("Checkpoint Service 统一权重平面", "#6B7280")]:
    px_ = f.pill(px_, y + 62, s_, col, 10.5) + 12

GX, GW, TMAX = 150, 980, 450
sc = GW / TMAX
dy = y + 92
# 需求曲线
f.text(60, dy + 22, "Prefill 需求", 11.5, "start", "bold", DARK)
f.text(60, dy + 38, "（示意）", 10.5, color=MUTED)


def demand(t):
    if t < T_ALL_P:
        return 1.0
    if t < 300:
        base = 0.22 + 0.04 * math.sin(t / 9)
        return base + 0.22 * math.exp(-((t - 185) / 28) ** 2)
    if t < 410:
        return 0.0
    return 1.0 if t >= 420 else 0.0


pts = [f"{GX + t * sc:.1f},{dy + 50 - 44 * demand(t):.1f}" for t in [i * 0.5 for i in range(int(TMAX * 2) + 1)]]
f.out.append(f'<polyline points="{GX},{dy + 50} {" ".join(pts)} {GX + GW},{dy + 50}" fill="#FDEBD3" stroke="{ORANGE}" stroke-width="1.3"/>')
f.text(GX + 4 + T_ALL_P * sc, dy + 10, "开局重 prefill 浪潮", 10.5, "start", "bold", DARK)
f.text(GX + 185 * sc, dy + 22, "一批工具同时返回（预测到）", 10.5, "middle", "bold", DARK)

# 甘特图：16 个节点
gy, RH = dy + 66, 13
P0 = T_ALL_P
plan = []
for n in range(NODES):
    s = [(0, P0, "P")]
    if n < 4:
        if n == 3:
            s += [(P0, 240, "P"), (240, 240 + SW, "X"), (240 + SW, 300, "D")]
        else:
            s += [(P0, 300, "P")]
    elif n < 14:
        s += [(P0, P0 + SW, "X")]
        if n in (4, 5):
            s += [(P0 + SW, 150, "D"), (150, 150 + SW, "X"), (150 + SW, 220, "P"), (220, 220 + SW, "X"), (220 + SW, 300, "D")]
        else:
            s += [(P0 + SW, 300, "D")]
    else:
        s += [(P0, P0 + SW, "X"), (P0 + SW, 60, "D"), (60, 60 + SW, "X"), (60 + SW, 300, "F")]
    if n < 14:
        s += [(300, 300 + SW, "X"), (300 + SW, 410, "T")]
    else:
        s += [(300, 395, "F"), (395, 410, "I")]
    s += [(410, 420, "S"), (420, TMAX, "P")]
    plan.append(s)
for n, s in enumerate(plan):
    lane(GX, gy + n * RH, RH - 2, s, sc, labels=False)
for n in (0, 4, 14):
    f.text(GX - 8, gy + n * RH + 9, f"节点 {n + 1}", 10, "end", color=MUTED)
f.text(GX - 8, gy + 15 * RH + 9, "节点 16", 10, "end", color=MUTED)
for grp, (a, b, s_) in enumerate([(0, 4, "P 主力"), (4, 14, "D 主力"), (14, 16, "快车道")]):
    pass
# 角色文字标注（写在色块中央）
def rlab(t, row, s_, col, size=11):
    from figkit import text_width
    tw = text_width(s_, size) + 12
    f.rect(GX + t * sc - tw / 2, gy + row * RH - 1, tw, RH + 1, "#FFFFFF", col, 0.8, 6, op=0.92)
    f.text(GX + t * sc, gy + row * RH + 9.5, s_, size, "middle", "bold", col)


rlab(P0 / 2, 8, "全员 P", DARK)
rlab(100, 1, "4 个 P", DARK)
rlab(100, 9, "10 个 D", BLUE)
rlab(189, 4, "预测到 → D→P 2 个", DARK, 10.5)
rlab(180, 14, "预测长尾提前进 Fast MegaEngine", PURPLE, 10.5)
rlab(355, 7, "14 个 Trainer", GREEN, 11.5)
rlab(350, 14, "快车道收尾长尾", PURPLE, 10.5)
rlab(435, 8, "全员 P", DARK)
# 时间轴
ay = gy + NODES * RH + 6
f.line(GX, ay, GX + GW, ay, "#8A94A6")
for t in range(0, TMAX + 1, 50):
    f.line(GX + t * sc, ay, GX + t * sc, ay + 5, "#8A94A6")
    f.text(GX + t * sc, ay + 17, f"{t} s", 9.5, "middle", color=MUTED)
# 阶段括号
ph = [(0, P0, "❶ 重 prefill"), (P0, 300, "❷ 稳态：按预测调 P/D，top-K 长尾提前送快车道"),
      (300, 410, "❸ 凑满 batch → 半异步"), (410, 450, "❹ 广播→全员 P")]
by = ay + 34
for a, b, s_ in ph:
    x1, x2 = GX + a * sc + 2, GX + b * sc - 2
    f.path(f"M{x1} {by - 6}V{by}H{x2}V{by - 6}", "#4B5563", 1.1)
    f.text((x1 + x2) / 2, by + 16, s_, 11, "middle", "bold")
f.text(GX + 300 * sc, gy - 4, "batch 凑满", 10.5, "middle", "bold", GREEN)
f.line(GX + 300 * sc, gy, GX + 300 * sc, ay, GREEN, 1.2, dash=True)
f.text(GX + 415 * sc, gy - 4, "Checkpoint Service", 10.5, "middle", "bold", MUTED)

# 底部左：旧 KV 失效 → 全部重 prefill
ky = by + 46
f.line(48, ky - 14, 1152, ky - 14, "#D5D9E0", 1, dash=True)
f.text(60, ky + 8, "为什么开局全员 Prefill：一条会话的 1 万 token 上下文", 12.5, "start", "bold")
bx0, bw = 60, 46
f.text(bx0, ky + 36, "θ_{v} 算的 KV", 11, "start", color=MUTED)
for i in range(10):
    f.rect(bx0 + 96 + i * bw, ky + 24, bw - 4, 18, "#FDEBD3", ORANGE, 0.8)
    f.line(bx0 + 98 + i * bw, ky + 26, bx0 + 92 + (i + 1) * bw, ky + 40, RED, 1.4)
f.text(bx0 + 96 + 5 * bw, ky + 58, "θ_{v+1} 到了：每块 KV 都是旧权重算的 → 全部作废（✗）", 11, "middle", "bold", RED)
f.text(bx0, ky + 86, "θ_{v+1} 重算", 11, "start", color=MUTED)
for i in range(10):
    f.rect(bx0 + 96 + i * bw, ky + 74, bw - 4, 18, "#F59E42", "#C2410C", 0.8)
f.text(bx0 + 96 + 5 * bw, ky + 108, "1 万 token × 256 条 = 256 万 token 要重 prefill", 11, "middle", "bold", DARK)
tb = ky + 126
sbar(60, tb, [("全员 16 个 P", T_ALL_P, GREEN, f"{T_ALL_P:.0f} s"),
              ("固定 4 个 P", T_FIX_P, RED, f"{T_FIX_P:.0f} s，其余 12 个 D 空等")], 2.4)
f.text(60, tb + 62, "256 万 ÷ (节点数 × 6,000 token/s)；6,000 为第 23 课假设", 10.5, color=MUTED)

# 底部右：OPD 版本
ox, oy, ow = 640, ky, 510
f.text(ox, oy + 8, "OPD 版本：专家节点与 rollout 并行打分，训练窗口里改跑快车道", 12.5, "start", "bold")
osc = (ow - 70) / TMAX
orows = [("学生 1–6", [(0, P0, "P"), (P0, 300, "D"), (300, 300 + SW, "X"), (300 + SW, 410, "T"), (410, 420, "S"), (420, 450, "P")]),
         ("", [(0, P0, "P"), (P0, 300, "P"), (300, 300 + SW, "X"), (300 + SW, 410, "T"), (410, 420, "S"), (420, 450, "P")]),
         ("专家 A", [(0, 40, "I"), (40, 340, "E"), (340, 410, "I"), (410, 450, "I")]),
         ("专家 B", [(0, 40, "I"), (40, 300, "E"), (300, 300 + SW, "X"), (300 + SW, 395, "F"), (395, 450, "I")]),
         ("专家 C", [(0, 40, "I"), (40, 300, "E"), (300, 300 + SW, "X"), (300 + SW, 395, "F"), (395, 450, "I")])]
for k, (lab, segs) in enumerate(orows):
    yy = oy + 26 + k * 22
    lane(ox + 70, yy, 18, segs, osc, size=10)
    if lab:
        f.text(ox + 64, yy + 13 if k else yy + 24, lab, 10.5, "end", color=MUTED)
f.text(ox + 70 + 170 * osc, oy + 26 + 5 * 22 + 14, "打分藏在生成后面", 10.5, "middle", "bold", "#CC5B83")
f.text(ox + 70 + 352 * osc, oy + 26 + 5 * 22 + 14, "空闲专家节点 → Fast", 10.5, "middle", "bold", PURPLE)
f.text(ox + 70 + 352 * osc, oy + 26 + 5 * 22 + 30, "学生长尾迁过去", 10.5, "middle", "bold", PURPLE)
f.text(ox, oy + 196, "学生节点全部进训练；专家只要部分算力就能打完剩余分", 11, color=MUTED)

# ================= ② 预测式调度 + 热切换 =================
Y2 = Y1 + 740
y = f.section(Y2, 600, "② 预测式调度：提前算出下一段要几个 P，净收益够才切；原地切一次 5–10 s，只花在权重重分片上",
              "FORGE-03 · FORGE-04")
f.chain(60, y - 4, ["并发与进出由框架限定", "每会话状态集中追踪", "工具调用结束 → 下一轮或终止", "模拟用户瞬时"], BLUE)
f.text(1000, y + 10, "→ 封闭系统，能预测", 12.5, "start", "bold", GREEN)

CX, CY, CWD, CHT = 110, y + 60, 520, 150
T2 = 120
s2 = CWD / T2


def need(t):
    return 2 + 3.0 * math.exp(-((t - 60) / 14) ** 2)


f.text(CX - 50, CY - 6, "P 节点数", 11, "start", "bold")
for v in range(0, 7, 2):
    yv = CY + CHT - v * CHT / 6
    f.line(CX, yv, CX + CWD, yv, "#EEF0F3")
    f.text(CX - 8, yv + 4, f"{v}", 9.5, "end", color=MUTED)
for t in range(0, T2 + 1, 20):
    f.text(CX + t * s2, CY + CHT + 16, f"{t} s", 9.5, "middle", color=MUTED)
f.line(CX, CY + CHT, CX + CWD, CY + CHT, "#8A94A6")


def yv(v):
    return CY + CHT - v * CHT / 6


pn = [f"{CX + t * s2:.1f},{yv(need(t)):.1f}" for t in range(0, T2 + 1)]
f.out.append(f'<polyline points="{CX},{yv(0)} {" ".join(pn)} {CX + CWD},{yv(0)}" fill="#FDEBD3" stroke="{ORANGE}" stroke-width="1.4"/>')
f.text(CX + 60 * s2, yv(5.1) - 6, "实际需要（工具返回潮）", 10.5, "middle", "bold", DARK)


def step(vals, col, dash=False, sw=2.0):
    d = f"M{CX} {yv(vals[0][1])}"
    for t, v in vals[1:]:
        d += f"H{CX + t * s2:.1f}V{yv(v):.1f}"
    d += f"H{CX + CWD}"
    f.out.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{sw}"' + (' stroke-dasharray="6 4"' if dash else "") + "/>")


step([(0, 3)], "#8A94A6")
step([(0, 2), (68, 5), (98, 2)], RED, dash=True)
step([(0, 2), (40, 4), (48, 5), (76, 4), (82, 2)], GREEN, sw=2.4)
lx = CX + CWD + 12
f.text(lx, yv(3) + 4, "固定 3 个 P", 11, "start", "bold", "#6B7280")
f.text(CX + 38 * s2, yv(4) - 8, "预测式：潮来前切", 11, "end", "bold", GREEN)
f.text(CX + 100 * s2, yv(5) + 16, "反应式：晚 20 s 才追，", 11, "start", "bold", RED)
f.text(CX + 100 * s2, yv(5) + 32, "潮退了还多占", 11, "start", "bold", RED)
f.text(CX, CY + CHT + 36, "反应式看过去 30 s 的流量：潮来了才加 P，潮退了还多留着（示意）", 10.5, color=MUTED)

BXR = 820
f.text(BXR, CY - 6, "完成轨迹 / 单位时间（以固定配比 = 1）", 12, "start", "bold")
f.bars(BXR + 30, CY + 18, [1.0, 1.51 / 1.13, 1.51], labels=["固定 P/D", "反应式", "预测式"], bw=64, hmax=110,
       color="#9AA3B2", vmax=1.6, fmt="{:.2f}", gap=36, hot=())
f.rect(BXR + 30 + 2 * 100, CY + 18 + 110 - 110 * 1.51 / 1.6, 64, 110 * 1.51 / 1.6, GREEN, "none", 0, 2)
f.text(BXR + 262, CY + 18 + 110 - 110 * 1.51 / 1.6 - 18, "+51% / +13%", 12, "middle", "bold", GREEN)
f.text(BXR, CY + CHT + 36, "1.34 = 1.51 / 1.13，由原文两个比值反推", 10.5, color=MUTED)

# 决策小算例
dy2 = CY + CHT + 64
f.line(48, dy2 - 10, 1152, dy2 - 10, "#D5D9E0", 1, dash=True)
f.text(60, dy2 + 12, "前瞻代价：下一段 30 s 要 prefill 9 万 token、decode 2 万 token，5 个节点怎么分？", 12.5, "start", "bold")
sc3 = 16
rows3 = [("保持 1P + 4D", [("prefill 9 万", 15.0, "#F8C99A"), ("", 0, "#fff")], [("decode 2 万", 13.0, "#BBD7F3")], 15.0),
         ("切到 2P + 3D", [("prefill", 7.5, "#F8C99A")], [("decode", 14.6, "#BBD7F3"), ("切换摊销", 1.6, "#4B5563")], 16.2)]
for k, (lab, pp, dd, tot) in enumerate(rows3):
    yy = dy2 + 30 + k * 56
    f.text(186, yy + 26, lab, 12, "end", "bold")
    x = 200
    for nm, v, c in pp:
        if v:
            f.rect(x, yy + 4, v * sc3, 16, c, ORANGE, 0.6)
            f.text(x + v * sc3 / 2, yy + 16, f"{nm} {v:g} s", 10, "middle", "bold", DARK, halo=False)
    x = 200
    for nm, v, c in dd:
        f.rect(x, yy + 24, v * sc3, 16, c, BLUE if c != "#4B5563" else c, 0.6)
        if c == "#4B5563":
            f.text(x + v * sc3 + 4, yy + 36, f"+{v:g} s 切换", 10, "start", "bold", "#4B5563")
        else:
            f.text(x + v * sc3 / 2, yy + 36, f"{nm} {v:g} s", 10, "middle", "bold", BLUE, halo=False)
        x += v * sc3
    f.text(520, yy + 28, f"= {tot:g} s", 13, "start", "bold", GREEN if k == 0 else RED)
f.verdict(200, dy2 + 156, True, "16.2 s > 15 s：净收益为负 → 不切，让队列吸收这段尖峰", 11.5)
f.text(200, dy2 + 176, "取值为第 23 课小算例的假设（切换 8 s 摊到 5 个调度周期 = 1.6 s）", 10.5, color=MUTED)

# 热切换：虚拟地址预留 + 按需映射
hx, hy = 660, dy2 + 26
f.text(hx, hy + 6, "预留虚拟地址（启动时两种角色都捕获好）", 11.5, "start", "bold")
f.rect(hx, hy + 14, 230, 28, "#FBD3A8", ORANGE, 1, 3, dash=True)
f.text(hx + 115, hy + 33, "P：执行图 · 元数据 · 状态", 10.5, "middle", "bold", DARK)
f.rect(hx + 240, hy + 14, 240, 28, "#BBD7F3", BLUE, 1.4, 3)
f.text(hx + 360, hy + 33, "D：执行图 · 元数据 · KV 池", 10.5, "middle", "bold", BLUE)
for i in range(10):
    px_ = hx + 20 + i * 46
    f.rect(px_, hy + 86, 38, 18, "#DCEBFA", BLUE, 0.8)
    f.line(hx + 260 + i * 20, hy + 42, px_ + 19, hy + 86, BLUE, 0.8)
f.text(hx + 240, hy + 122, "物理 HBM 页只映射给当前角色（D）；P 那段只占地址不占显存", 10.5, "middle", color=MUTED)
f.text(hx, hy + 152, "一次切换", 11.5, "start", "bold")
f.stacked(hx + 70, hy + 140, 330, 18, [(97, "#7C5CC4", "权重通信 + 重分片"), (3, "#D92D20", "")], show_pct=False)
f.text(hx + 408, hy + 153, "5–10 s", 12, "start", "bold", PURPLE)
f.text(hx + 70, hy + 174, "其余（重建图、分配显存）≈ 0，比例示意", 10.5, color=MUTED)
f.text(hx, hy + 210, "在途请求", 11.5, "start", "bold")
toks = ["def", "parse", "(", "path", ")", ":"]
for i, t_ in enumerate(toks):
    f.rect(hx + 70 + i * 34, hy + 196, 32, 20, "#BBD7F3", BLUE, 0.8, 2)
    f.text(hx + 86 + i * 34, hy + 210, t_, 9.5, "middle", "bold", BLUE, halo=False)
f.rect(hx + 70 + 6 * 34 + 2, hy + 192, 6, 28, "#4B5563")
for i, t_ in enumerate(["ret", "urn", "cfg"]):
    f.rect(hx + 290 + i * 34, hy + 196, 32, 20, "#9FC6EE", BLUE, 1.2, 2)
    f.text(hx + 306 + i * 34, hy + 210, t_, 9.5, "middle", "bold", BLUE, halo=False)
f.text(hx + 70, hy + 236, "已生成的前缀原样保留，换角色后接着往下生成", 10.5, color=BLUE)

# ================= ③ Windowed FIFO + 快车道 =================
Y3 = Y2 + 620
y = f.section(Y3, 520, "③ Windowed FIFO + 快车道：卡住窗口头的长尾优先进快车道，P90 / P99 staleness 降 37% / 68%",
              "FORGE-05 · FORGE-06 · FV2-04")
f.text(60, y + 8, "每列 = 一个 prompt 组（G = 4 条采样）；窗口 W = 6 组，从最老未完成组 h 起算（示意）", 11.5, "start", "bold")
gx0, gy0, cw, ch = 70, y + 40, 40, 18
status = {0: "cccc", 1: "cccc", 2: "cccc", 3: "dddL", 4: "dddd", 5: "dddd", 6: "dddd", 7: "drdd", 8: "rrdr", 9: "wwww",
          10: "wwww", 11: "wwww"}
colmap = {"c": ("#E5E7EB", "#9AA3B2"), "d": ("#B7E1C2", GREEN), "r": ("#FDEBD3", ORANGE), "L": ("#F4A3A0", RED),
          "w": ("#FFFFFF", "#C3C9D3")}
for g in range(12):
    gxx = gx0 + g * (cw + 8)
    for k, s_ in enumerate(status[g]):
        fill, st = colmap[s_]
        f.rect(gxx, gy0 + k * (ch + 3), cw, ch, fill, st, 1.4 if s_ == "L" else 0.8, 2, dash=(s_ == "w"))
    f.text(gxx + cw / 2, gy0 + 4 * (ch + 3) + 14, f"g{g}", 10.5, "middle", color=MUTED)
wx0, wx1 = gx0 + 3 * (cw + 8) - 4, gx0 + 9 * (cw + 8) - 4
f.rect(wx0, gy0 - 8, wx1 - wx0, 4 * (ch + 3) + 34, "none", PURPLE, 1.8, 6)
f.text((wx0 + wx1) / 2, gy0 - 14, "窗口 W = 6：只在这里放新 prompt", 11, "middle", "bold", PURPLE)
f.text(gx0 + 1.5 * (cw + 8) - 4, gy0 + 4 * (ch + 3) + 34, "已消费 → 训练 batch", 10.5, "middle", color=MUTED)
f.text(gx0 + 10.5 * (cw + 8) - 4, gy0 + 4 * (ch + 3) + 34, "补不进来", 10.5, "middle", "bold", RED)
f.arrow(gx0 + 3 * (cw + 8) + cw / 2, gy0 + 4 * (ch + 3) + 50, gx0 + 3 * (cw + 8) + cw / 2, gy0 + 3 * (ch + 3) + ch + 2, RED, 1.4)
f.text(gx0 + 3 * (cw + 8) + cw / 2 + 6, gy0 + 4 * (ch + 3) + 62, "窗口头 h = g3 的长尾不结束 → h 不动 → 窗口不前进", 11, "start", "bold", RED)
lgx = gx0
for s_, nm in [("d", "已完成"), ("r", "生成中"), ("L", "长尾"), ("w", "等待准入")]:
    fill, st = colmap[s_]
    f.rect(lgx, gy0 + 152, 14, 11, fill, st, 0.8, 2, dash=(s_ == "w"))
    f.text(lgx + 20, gy0 + 162, nm, 10.5)
    lgx += 86

# 路由优先级
px0 = 700
f.text(px0, y + 8, "先送谁进快车道：预测剩余 × 阻塞度", 12.5, "start", "bold")
f.text(px0, y + 30, "A、B 预测都还剩 2 万 token（第 26 课小算例，权重为假设）", 10.5, color=MUTED)
for k, (nm, why, mult, val) in enumerate([("A", "组里还有 3 条没完成", "× 1", 2), ("B", "g3 最后一条，身后 3 个完成组", "× (1 + 2 + 1×3)", 12)]):
    yy = y + 52 + k * 62
    f.text(px0, yy + 14, nm, 15, "start", "bold", RED if k else MUTED)
    f.text(px0 + 22, yy + 14, why, 11)
    f.rect(px0 + 22, yy + 24, val * 20, 18, RED if k else "#C3C9D3", "none", 0, 3)
    f.text(px0 + 28 + val * 20, yy + 38, f"2 万 {mult} = {val} 万", 11.5, "start", "bold", RED if k else MUTED)
f.verdict(px0, y + 186, True, "B 先走：它一完成，窗口一次推进 4 个组", 11.5)
f.text(px0, y + 206, "浪潮过后才开始路由，否则快车道被 prefill 挤满", 10.5, color=MUTED)

# 长尾跨越几个版本
ty0 = y + 236
f.line(48, ty0 - 8, 1152, ty0 - 8, "#D5D9E0", 1, dash=True)
f.text(60, ty0 + 14, "窗口头那条长尾还剩 6,000 token：它跨过几次策略更新？", 12.5, "start", "bold")
TX0, tsc = 200, 2.9
vcol = ["#FDEBD3", "#F8C99A", "#F59E42"]
for k, (a, b) in enumerate([(0, 80), (80, 160), (160, 230)]):
    f.rect(TX0 + a * tsc, ty0 + 28, (b - a) * tsc, 120, vcol[k], "none", 0, 0, op=0.35)
    f.text(TX0 + (a + b) / 2 * tsc, ty0 + 42, f"策略 θ_{{v+{k}}}" if k else "策略 θ_{v}", 10.5, "middle", "bold", DARK)
    if k:
        f.line(TX0 + a * tsc, ty0 + 28, TX0 + a * tsc, ty0 + 148, DARK, 1, dash=True)
        f.text(TX0 + a * tsc, ty0 + 160, "训练一步", 10, "middle", color=DARK)


def segbar(yy, total, label, col):
    x = 0
    for k, (a, b) in enumerate([(0, 80), (80, 160), (160, 230)]):
        e = min(b, total)
        if e > x:
            f.rect(TX0 + x * tsc, yy, (e - x) * tsc, 22, vcol[k], col, 1)
            lab = (f"θ_{{v+{k}}}" if k else "θ_{v}")
            lab = lab if (e - x) * tsc < 90 else "片段记 " + lab + "·μ"
            f.text(TX0 + (x + e) / 2 * tsc, yy + 15, lab, 9.5, "middle", "bold", INKC, halo=False)
            x = e
    f.text(TX0 - 8, yy + 15, label, 11.5, "end", "bold", col)


INKC = "#1F2937"
segbar(ty0 + 60, 207, "常规 Decode", RED)
f.text(TX0 + 207 * tsc + 8, ty0 + 76, "29 tok/s → 207 s，跨 3 个版本", 11, "start", "bold", RED)
segbar(ty0 + 104, 97, "快车道", PURPLE)
f.text(TX0 + 97 * tsc + 8, ty0 + 120, "62 tok/s → 97 s，跨 2 个版本", 11, "start", "bold", PURPLE)
f.text(TX0 + 97 * tsc + 8, ty0 + 138, "迁移时直接带走 KV，不重 prefill", 10.5, "start", color=PURPLE)
f.text(60, ty0 + 186, "μ = 行为 logprob：每个片段记下生成它的版本，off-policy 校正的分母才对", 10.5, color=MUTED)
f.text(60, ty0 + 204, "速度为第 23 课假设（满批 Regular 每条 29 tok/s、快车道 4 并发 62 tok/s）", 10.5, color=MUTED)
# staleness 柱
sx0 = 1010
f.text(sx0 - 10, ty0 + 40, "off-policy staleness", 11.5, "start", "bold")
f.text(sx0 - 10, ty0 + 56, "（无快车道 = 1）", 10.5, color=MUTED)
for k, (nm, v) in enumerate([("P90", 0.63), ("P99", 0.32)]):
    bx = sx0 + k * 92
    f.rect(bx, ty0 + 70, 28, 100, "#C3C9D3", "none", 0, 2)
    f.rect(bx + 32, ty0 + 70 + 100 * (1 - v), 28, 100 * v, PURPLE, "none", 0, 2)
    f.text(bx + 46, ty0 + 64 + 100 * (1 - v), f"−{round((1 - v) * 100)}%", 11, "middle", "bold", PURPLE)
    f.text(bx + 30, ty0 + 186, nm, 11, "middle", "bold")
f.text(sx0 + 76, ty0 + 204, "吞吐不降", 11, "middle", "bold", GREEN)

# ================= ④ Checkpoint Service + Expert Scheduler =================
Y4 = Y3 + 540
y = f.section(Y4, 640, "④ 权重预载进存储池：3T 换权重 <10 s（文件系统 >100 s），40+ 专家可时分复用",
              "FORGE-07 · FORGE-08 · FORGE-24")
f.hw(60, y + 10, 200, 200, "ssd", "共享文件系统", "所有 checkpoint")
for i in range(4):
    f.rect(80 + i * 6, y + 70 + i * 26, 130, 22, "#FFFFFF", "#8B6F47", 1, 3)
    f.text(145 + i * 6, y + 85 + i * 26, ["policy v", "专家 #1", "专家 #2", "… 40+ 个"][i], 10.5, "middle", "bold", "#8B6F47", halo=False)
f.hw(330, y + 10, 470, 200, "cpu", "分布式 Storage Pool", "活跃节点 + 备机的 host DRAM 与 SSD")
for k, (nm, kind) in enumerate([("专家权重 / 压缩 Δ", "purple"), ("全局前缀 KV", "attn"), ("视觉 embedding", "emb"), ("Checkpoint 状态", "gray")]):
    f.box(346 + (k % 2) * 225, y + 62 + (k // 2) * 38, 210, 28, kind, 5)
    f.text(346 + (k % 2) * 225 + 105, y + 81 + (k // 2) * 38, nm, 11.5, "middle", "bold")
for i in range(6):
    sb = i >= 4
    f.rect(346 + i * 40, y + 148, 32, 22, "#FFFFFF" if sb else "#E2E8F0", "#64748B", 1, 3, dash=sb)
    f.text(362 + i * 40, y + 163, "备" if sb else "活", 10, "middle", "bold", "#64748B", halo=False)
f.text(590, y + 158, "← 每个节点贡献 DRAM + SSD", 10.5, "start", color=MUTED)
f.text(590, y + 174, "备机平时跑低优先级 rollout", 10.5, "start", "bold", "#64748B")
f.text(565, y + 200, "跨阶段复用：P/D 切换、专家切换、故障恢复都从这里取", 10.5, "middle", color=MUTED)
f.hw(870, y + 10, 270, 200, "hbm", "目标实例 HBM", "rollout / 专家 / P↔D")
for i in range(8):
    f.rect(890 + i * 30, y + 80, 24, 70, "#DCEBFA", BLUE, 0.8)
f.text(1005, y + 180, "按分片拉取，格式转换后就位", 10.5, "middle", color=MUTED)
f.pipe(262, y + 60, 66, 10, "#8B6F47", "预载一次")
f.pipe(802, y + 110, 66, 16, GREEN, "RDMA")
f.curve(160, y + 212, 1000, y + 212, bend=30, color=RED, sw=1.4)
f.text(580, y + 260, "不经存储池：每次切换都从文件系统读", 11, "middle", "bold", RED)
sbar(60, y + 276, [("文件系统直读", 100, RED, "> 100 s（3T 模型，每次）"), ("存储池 + RDMA", 10, GREEN, "< 10 s")], 3.2, label_w=120)

ey = y + 350
f.line(48, ey - 10, 1152, ey - 10, "#D5D9E0", 1, dash=True)
f.text(60, ey + 12, "一个 MOPD 实验同时跑 40+ 个领域专家，流量偏斜（示意分布）", 12.5, "start", "bold")
traffic = [1.0 / (k + 1) ** 1.1 for k in range(40)]
tsum = sum(traffic)
traffic = [t / tsum * 1.5 for t in traffic]
for k, v in enumerate(traffic):
    h = 110 * v / 0.5
    f.rect(70 + k * 13, ey + 150 - h, 10, max(h, 0.8), "#CC5B83" if k < 3 else "#F2B8CB", "none", 0, 1)
f.line(70, ey + 150 - 110, 70 + 40 * 13, ey + 150 - 110, "#8A94A6", 1, dash=True)
f.text(70 + 40 * 13, ey + 150 - 116, "1 个实例打满 = 0.5 条/s", 10, "end", color=MUTED)
f.text(70, ey + 168, "专家 1 … 40（每秒共 1.5 条轨迹要打分）", 10.5, color=MUTED)
f.text(70, ey + 196, "独占：40 个实例，平均利用率 7.5%", 11.5, "start", "bold", RED)
f.text(70, ey + 216, "共享 5 个实例：利用率上限 60%（第 23 课假设值）", 11.5, "start", "bold", GREEN)

qx = 690
f.text(qx, ey + 12, "Expert Scheduler 什么时候切", 12.5, "start", "bold")
for k, (mode, act, cand, note, col) in enumerate([
        ("正常模式", 3, 25, "候选队列 25 ≫ 当前 3 → 切", BLUE),
        ("阻塞模式", 18, 2, "下个 batch 只差专家 #17 的 2 条 → 抢占切", RED)]):
    yy = ey + 40 + k * 92
    f.text(qx, yy + 12, mode, 11.5, "start", "bold", col)
    for j, (nm, n, c) in enumerate([("当前专家", act, "#9AA3B2"), ("候选专家" if k == 0 else "专家 #17", cand, col)]):
        f.text(qx + 130, yy + 12 + j * 22, nm, 10.5, "end", color=MUTED)
        for i in range(n):
            f.rect(qx + 138 + i * 11, yy + 2 + j * 22, 9, 13, c, "none", 0, 1, op=0.85)
    f.text(qx + 138, yy + 62, note, 11, "start", "bold", col)

# ================= ⑤ 和前人比 =================
Y5 = Y4 + 660
y = f.section(Y5, 500, "⑤ 和前人比：同一次迭代，6 个节点的角色随时间怎么排（示意）", "对比 DistServe · AReaL · veRL")
CMX, CMW = 250, 560
csc = CMW / TMAX
L5 = [
    ("DistServe / Splitwise", "2024 · P/D 静态配比", [
        [(0, 450, "P")], [(0, 450, "D")], [(0, 450, "D")], [(0, 450, "D")],
        [(0, 300, "I"), (300, 410, "T"), (410, 450, "I")], [(0, 300, "I"), (300, 410, "T"), (410, 450, "I")]],
     "P/D 比一直不变；训练池在 rollout 时空着"),
    ("veRL / OpenRLHF", "训推共置，同步", [
        *[[(0, 300, "D"), (300, 395, "W"), (395, 450, "T")] for _ in range(5)],
        [(0, 395, "D"), (395, 450, "T")]],
     "全池等最后一条长尾才开训"),
    ("AReaL", "2025 · 全异步 + staleness 上限 η", [
        *[[(0, 450, "D")] for _ in range(4)],
        *[[(0, 40, "I"), (40, 140, "T"), (140, 160, "I"), (160, 260, "T"), (260, 300, "I"), (300, 400, "T"), (400, 450, "I")] for _ in range(2)]],
     "算力划分锁死；用 η 限版本差"),
    ("M4 Forge", "同一批卡按阶段切角色", [
        [(0, 27, "P"), (27, 300, "P"), (300, 308, "X"), (308, 410, "T"), (410, 420, "S"), (420, 450, "P")],
        [(0, 27, "P"), (27, 35, "X"), (35, 150, "D"), (150, 158, "X"), (158, 220, "P"), (220, 228, "X"), (228, 300, "D"), (300, 308, "X"), (308, 410, "T"), (410, 420, "S"), (420, 450, "P")],
        *[[(0, 27, "P"), (27, 35, "X"), (35, 300, "D"), (300, 308, "X"), (308, 410, "T"), (410, 420, "S"), (420, 450, "P")] for _ in range(3)],
        [(0, 27, "P"), (27, 35, "X"), (35, 60, "D"), (60, 68, "X"), (68, 395, "F"), (395, 410, "I"), (410, 420, "S"), (420, 450, "P")]],
     "比固定 P/D +51%；快车道 + 窗口限旧"),
]
for k, (nm, sub, rows, note) in enumerate(L5):
    yy = y + 6 + k * 100
    hl = k == 3
    if hl:
        f.rect(42, yy - 8, 1116, 94, "#FFF9F0", ORANGE, 1.4, 8)
    f.text(60, yy + 30, nm, 13, "start", "bold")
    f.text(60, yy + 48, sub, 10.5, "start", color=MUTED)
    for j, segs in enumerate(rows):
        lane(CMX, yy + j * 13, 11, segs, csc, labels=False)
    f.text(CMX + CMW + 16, yy + 40, note, 11.5, "start", "bold", ORANGE if hl else "#374151")
f.text(CMX, y + 432, "颜色同 ①；红色 = 等长尾的空泡。只比形状，不比具体秒数", 10.5, color=MUTED)
legend(CMX, y + 412, ["P", "D", "F", "T", "W", "I"], 10.5)

# ================= 账本 =================
Y6 = Y5 + 520
f.rect(30, Y6, W - 60, 112, "#F6F7F9", "#8A94A6", 1.2, 12)
f.text(48, Y6 + 26, "账本", 14, "start", "bold")
f.text(48, Y6 + 50, "原文：预测式比固定 +51%、比反应式 +13% · P↔D 原地切换 5–10 s · AFlow 每 5 s 上报", 11.5)
f.text(48, Y6 + 72, "原文：P90/P99 staleness −37%/−68% · 3T 换权重 <10 s（文件系统 >100 s）· 40+ 专家", 11.5)
f.text(48, Y6 + 94, "假设（第 23/26 课）：16 节点、256 会话 × 1 万 token、6,000 token/s、29/62 tok/s", 11.5, color=MUTED)

f.save(Path(__file__).with_name("m4-f1.svg"))

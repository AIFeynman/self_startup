"""AG1 Agent 核心：循环、规划反思、工具协议与上下文工程（AG.1–AG.4）。
数字照抄 map.json；15 步任务的每步 token 增量、首步上下文税取中值 15K、每文件 2K、每个工具 schema 200–330 token、
压缩后重读 6K 等为示意 / 估算，图上标“示意 / 估算 / 本例算得”。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, W, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

FID = "AG1"
GRAY = "#8A94A6"
GRAYF, GRAYS = KIND["gray"]
YEL, YELS = "#FFF4C2", "#C9A227"
HIT, MISS = 0.014, 0.44
f, y = start(FID, "贯穿例子：coding agent 给 CLI 加 freq 子命令、补单测、写 CHANGELOG（15 步）：每步看见什么、谁来拦")

y = graph_panel(
    f, y, FID, "① 图谱：循环是骨架，规划与反思管“往哪走、何时停”，工具协议管“能做什么”，上下文工程管“每步看见什么、花多少钱”",
    lanes=[("循环与外壳", 0, 1), ("规划与反思", 1, 2), ("工具协议", 2, 4), ("上下文工程", 4, 6)],
    pos={"AG.1.1": (0, 1), "AG.1.3": (0, 0), "AG.1.2": (0, 2), "AG.1.4": (0, 3),
         "AG.2.1": (1, 0), "AG.2.2": (1, 1), "AG.2.3": (1, 2),
         "AG.3.1": (2, 0), "AG.3.2": (2, 1), "AG.3.3": (2, 2), "AG.3.4": (2, 3),
         "AG.3.5": (3, 1), "AG.3.6": (3, 2), "AG.3.7": (3, 3),
         "AG.4.1": (4, 0), "AG.4.2": (4, 1), "AG.4.7": (4, 2), "AG.4.6": (4, 3),
         "AG.4.3": (5, 0), "AG.4.4": (5, 1), "AG.4.5": (5, 2)},
    edges=[("AG.1.1", "AG.1.3", "插话挂 step 边界", "use"), ("AG.2.3", "AG.1.1", "Stop 闸门判收工", "solve"),
           ("AG.1.2", "AG.1.4", "两条外壳路线", "evo"), ("AG.2.1", "AG.2.2", "单链 → 先出计划", "evo"),
           ("AG.2.2", "AG.2.3", "达标交外部判定", "use"), ("AG.3.1", "AG.3.2", "schema 定选择", "use"),
           ("AG.3.1", "AG.3.3", "失败包装回填", "use"), ("AG.3.2", "AG.3.5", "工具多了就爆", "cause"),
           ("AG.3.6", "AG.3.5", "接 MCP 工具暴涨", "cause"), ("AG.3.6", "AG.3.7", "纵向 vs 横向", "pair"),
           ("AG.3.4", "AG.3.5", "都在省 token", "pair"), ("AG.3.5", "AG.4.1", "增删工具断缓存", "cause"),
           ("AG.4.1", "AG.4.2", "常驻层吃缓存", "use"), ("AG.4.2", "AG.4.7", "不常驻就按需", "evo"),
           ("AG.4.6", "AG.4.1", "粘滞保缓存", "use"), ("AG.4.3", "AG.4.4", "推迟压缩", "solve"),
           ("AG.4.4", "AG.4.1", "改写历史断缓存", "cause"), ("AG.4.4", "AG.4.5", "非破坏可回溯", "evo")],
    cols=6, rows=4, card_w=160, row_gap=58, ids="AG.1–AG.4 · 21 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def axes(x0, y0, w, h):
    f.line(x0, y0 + h, x0 + w, y0 + h, GRAY)
    f.line(x0, y0, x0, y0 + h, GRAY)


def vsep(x, y0, y1):
    f.line(x, y0, x, y1, "#D5DAE1", 1, dash=True)


def hsep(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


def improve(yy, items):
    hsep(yy - 14)
    H(60, yy + 4, items[0])
    for k, (nm, what, eff, col_) in enumerate(items[1:]):
        by_ = yy + 18 + k * 30
        f.rect(60, by_, 168, 22, col_, "none", 0, 11, op=0.14)
        N(70, by_ + 15, nm, col_, 10.5, weight="bold")
        N(240, by_ + 15, what, INK, 10.5)
        N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
    return yy + 18 + (len(items) - 1) * 30


def cost_run(prefix, incs, hit_of):
    tot, prev, pts = 0.0, prefix, [(0, 0.0)]
    for s, inc in enumerate(incs, 1):
        cached = hit_of(prev)
        tot += (cached * HIT + (prev - cached) * MISS + inc * MISS) / 1000
        prev += inc
        pts.append((s, tot))
    return pts


# ================= ② 核心循环 =================
STEPS = [("read", "cli.py", 2.0), ("grep", "3 处调用", 0.6), ("read", "test_cli", 1.8), ("edit", "+freq", 1.0),
         ("edit", "+--lower", 0.6), ("bash", "ImportError", 1.5), ("edit", "修 import", 0.5), ("bash", "160KB 日志", 0.9),
         ("grep", "日志 Top 行", 0.8), ("edit", "修参数", 0.6), ("write", "+test_freq", 1.2), ("bash", "5 passed", 0.5),
         ("文本", "“完成了”", 0.3), ("edit", "CHANGELOG", 0.5), ("文本", "“完成了”", 0.3)]
TCOL = {"read": BLUE, "grep": BLUE, "edit": ORANGE, "write": ORANGE, "bash": GREEN, "文本": PURPLE}
PREFIX = 12.0
H2 = 840
y0 = y
c = f.section(y, H2, "② 核心循环：模型只出调用意图，执行器执行并回填；插话、转存、Stop 钩子都只在 step 边界动手",
              "AG.1.1 · AG.1.2 · AG.1.3 · AG.1.4")
H(60, c + 8, "a. 一个 turn 拆成 15 个 step：每步模型出什么、执行器回什么、上下文涨多少、谁在边界插手（每步增量为示意）")
SX, SW = 176, 64
sx = lambda i: SX + i * SW  # noqa: E731
rows_y = {"out": c + 46, "res": c + 80, "ctx": c + 104, "ctl": c + 184, "turn": c + 222}
for lab, key, dy in [("模型输出", "out", 16), ("执行结果", "res", 4), ("上下文 K", "ctx", 46), ("边界插手", "ctl", 16),
                     ("turn 状态", "turn", 13)]:
    N(60, rows_y[key] + dy, lab, INK, 10.5, weight="bold")
for i, (tool, res, inc) in enumerate(STEPS):
    x = sx(i)
    N(x + SW / 2, c + 34, f"{i + 1}", MUTED, 9.5, "middle")
    col = TCOL[tool]
    f.rect(x + 6, rows_y["out"], SW - 12, 22, "#FFFFFF", col, 1.2, 11)
    N(x + SW / 2, rows_y["out"] + 15, tool, col, 10, "middle", "bold")
    bad = res in ("ImportError", "160KB 日志")
    N(x + SW / 2, rows_y["res"] + 4, res, RED if bad else INK, 9, "middle", "bold" if bad else "normal")
ctx = PREFIX
CB = rows_y["ctx"] + 62
for i, (_, _, inc) in enumerate(STEPS):
    ctx += inc
    h = ctx * 2.2
    x = sx(i)
    f.rect(x + 14, CB - h, SW - 28, h, "#DCEBFA", BLUE, 0.8, 2)
    f.rect(x + 14, CB - h, SW - 28, inc * 2.2, ORANGE, "none", 0, 1)
    if i in (0, 14):
        N(x + SW / 2, CB - h - 4, f"{ctx:.1f}", BLUE, 9, "middle", "bold")
h8 = (PREFIX + sum(st[2] for st in STEPS[:8])) * 2.2
f.rect(sx(7) + 14, rows_y["ctx"] - 6, SW - 28, CB - h8 - 2 - rows_y["ctx"] + 6, "#FFFFFF", RED, 1, 2, dash=True)
N(sx(7) + SW / 2, rows_y["ctx"] + 8, "↑", RED, 11, "middle", "bold")
N(sx(8) + 2, rows_y["ctx"] + 4, "不转存：这一步 +40K（160KB ÷ 4 B/token 估）", RED, 9.5, weight="bold")
N(sx(1) + 4, rows_y["ctx"] + 4, "蓝 = 累计，橙 = 本步新增；起点前缀 12K", MUTED, 9.5)
ctl = [(4, "插话：顺便加 --lower", YELS, DARK), (7.5, "执行器转存 spill", GREEN, GREEN), (12.5, "Stop 钩子 block", PURPLE, PURPLE),
       (14.5, "Stop 放行", GREEN, GREEN)]
for pos, s, stc, col in ctl:
    w = text_width(s, 9.5) + 16
    cx = SX + pos * SW
    f.rect(cx - w / 2, rows_y["ctl"], w, 22, YEL if stc == YELS else "#FFFFFF", stc, 1.2, 11)
    N(cx, rows_y["ctl"] + 15, s, col, 9.5, "middle", "bold")
f.arrow(SX + 4 * SW, rows_y["ctl"] - 2, SX + 4 * SW, rows_y["out"] + 24, YELS, 1.2)
f.rect(SX, rows_y["turn"], 15 * SW, 18, "#EEF4FB", BLUE, 1, 9)
N(SX + 10, rows_y["turn"] + 13, "turn 1：用户一句话 → 交还控制权；每个 step = 1 次模型请求 + 工具执行", BLUE, 9.5, weight="bold")
N(SX + 15 * SW - 10, rows_y["turn"] + 13, "reason = completed", GREEN, 9.5, "end", "bold")
f.rect(sx(12) + 8, rows_y["turn"] - 3, SW - 16, 24, "#FFFFFF", RED, 1.2, 4, dash=True)
N(sx(12) + SW / 2, rows_y["turn"] + 13, "想收工", RED, 9, "middle", "bold")
N(60, c + 266, "第 13 步没有 tool_use = 想收工；completed ≠ 做对：Stop 钩子查出 CHANGELOG 没写，强制再跑 2 步", DARK, 10.5, weight="bold")
N(60, c + 284, "插话第 4 步执行中到达、第 5 步开头拼入，不拆散 tool_call ↔ tool_result", MUTED, 10)
N(640, c + 284, "最小实现 30 行：while → llm → 无 tool_use 就 break", MUTED, 10)

BY = c + 316
hsep(BY - 14)
H(60, BY + 4, "b. 同一坐标：同一 15 步，厚外壳 vs 极简内核的累计输入费（美元，本例算得）")
incs = [s[2] for s in STEPS]
CX0, CX1, CY0, CY1 = 110, 470, BY + 30, BY + 180
runs2 = [("厚外壳 15K，无缓存", 15.0, lambda p: 0.0, RED, True), ("Pi 1.5K，无缓存", 1.5, lambda p: 0.0, ORANGE, True),
         ("厚外壳 15K，命中 95%", 15.0, lambda p: 0.95 * p, RED, False), ("Pi 1.5K，命中 95%", 1.5, lambda p: 0.95 * p, ORANGE, False)]
res2 = {nm: cost_run(pre, incs, hf) for nm, pre, hf, _, _ in runs2}
ymax = 0.16
bx = lambda s: CX0 + s / 15 * (CX1 - CX0)  # noqa: E731
byy = lambda v: CY1 - v / ymax * (CY1 - CY0)  # noqa: E731
axes(CX0, CY0, CX1 - CX0, CY1 - CY0)
endy = []
for nm, pre, hf, col, dash in runs2:
    pts = res2[nm]
    poly([(bx(s), byy(v)) for s, v in pts], col, 2.0 if not dash else 1.6, dash)
    endy.append([byy(pts[-1][1]), nm, col, pts[-1][1]])
endy.sort()
for k in range(1, len(endy)):
    endy[k][0] = max(endy[k][0], endy[k - 1][0] + 14)
for yy, nm, col, v in endy:
    N(CX1 + 6, yy + 4, f"{nm}：${v:.3f}", col, 9.5, weight="bold")
for s in (0, 5, 10, 15):
    N(bx(s), CY1 + 14, f"{s}", MUTED, 9.5, "middle")
for v in (0, 0.05, 0.1, 0.15):
    N(CX0 - 6, byy(v) + 4, f"{v:g}", MUTED, 9.5, "end")
N((CX0 + CX1) / 2, CY1 + 28, "step", MUTED, 10, "middle")
thick0, pi0, thick95 = res2["厚外壳 15K，无缓存"][-1][1], res2["Pi 1.5K，无缓存"][-1][1], res2["厚外壳 15K，命中 95%"][-1][1]
N(60, CY1 + 50, f"首步税 12k–18k（取 15K）vs Pi 约 1.5k：无缓存差 {thick0 / pi0:.1f}×；吃上缓存后厚外壳只要 ${thick95:.3f}", DARK, 10.5, weight="bold")
N(60, CY1 + 68, "缓存省的是钱，瘦身省的是窗口与注意力：35 个工具 + 8000 字规则仍占着每一步", MUTED, 10)

RX = 640
vsep(RX - 22, BY, BY + 250)
H(RX, BY + 4, "c. 运行中控制：三种原语生效时机不同（step = 模型 + 工具，原子）")
for k in range(5):
    x = RX + k * 92
    f.rect(x, BY + 46, 36, 22, KIND["ffn"][0], BLUE, 1, 3)
    f.rect(x + 36, BY + 46, 36, 22, KIND["idx"][0], GREEN, 1, 3)
    N(x + 18, BY + 61, "模型", BLUE, 9, "middle", "bold")
    N(x + 54, BY + 61, "工具", GREEN, 9, "middle", "bold")
    if k < 4:
        f.line(x + 72, BY + 57, x + 92, BY + 57, GRAY, 1)
f.dot(RX + 92 + 54, BY + 40, 4, YEL, YELS)
f.arrow(RX + 92 + 58, BY + 36, RX + 182, BY + 44, YELS, 1.3)
N(RX + 92 + 40, BY + 32, "steering 到达", DARK, 9.5, "end", "bold")
N(RX + 186, BY + 32, "工具结果落盘后立刻生效", BLUE, 9.5, weight="bold")
f.line(RX + 3 * 92 + 54, BY + 42, RX + 3 * 92 + 54, BY + 72, RED, 2)
N(RX + 3 * 92 + 54, BY + 86, "abort：唯一能打断工具", RED, 9.5, "middle", "bold")
f.arrow(RX + 4 * 92 + 76, BY + 57, RX + 4 * 92 + 96, BY + 57, GREEN, 1.3)
N(RX + 4 * 92 + 92, BY + 32, "follow-up：本轮收敛后", GREEN, 9.5, "end", "bold")
H(RX, BY + 116, "turn/end 的 reason 决定上层动作", INK, 11)
REAS = [("completed", GREEN, "→ 交验收（Stop 钩子 / 外部验证器）"), ("over-budget", RED, "→ 保留现场，禁止盲目重试"),
        ("aborted / error", ORANGE, "→ 诊断后再决定是否重试"), ("max-steps", MUTED, "→ 只是防死循环的兜底，不是终止判断")]
for k, (r, col, act) in enumerate(REAS):
    yy = BY + 128 + k * 28
    x2 = f.pill(RX, yy, r, col, 9.5)
    N(x2 + 8, yy + 15, act, INK, 10)
N(RX, BY + 258, "steering 救不了卡 10 分钟的 bash：工具要配 timeout；按阶段换模型 3–5× 划算，每步换会打穿缓存", RED, 9.5, weight="bold")

improve(c + 600, ["d. 之后的改进",
                       ("ReAct 2023", "纯 CoT 不接触环境会幻觉 → Thought / Action / Observation 交替", "所有工具循环的模板", BLUE),
                       ("StateGraph 2024", "循环难续跑 → 图化循环，每超步快照", "续跑、中断、分叉", GREEN),
                       ("事件化 step 2025", "扩展点无边界 → turn / step 事件流，钩子挂在原子 step 边界", "插话不破坏配对", ORANGE),
                       ("双队列 Pi 2026", "单队列分不清急缓 → steering / follow-up 两种时机", "运行中可纠偏", PURPLE),
                       ("微内核 2026", "功能堆叠、上下文税 → 4 个正交工具 + 外部扩展", "首步约 1.5k tokens", RED)])
y = y0 + H2 + 20

# ================= ③ 规划与反思 =================
H3 = 776
y0 = y
c = f.section(y, H3, "③ 同一任务四种跑法：直接做忘 CHANGELOG；/plan 先对齐，/goal 多轮判达标，Ralph 每轮清空上下文",
              "AG.2.1 · AG.2.2 · AG.2.3")
ACT = {"r": ("#E5E7EB", "#6B7280", "读", 2.0), "i": ("#DCEBFA", BLUE, "写", 1.2), "x": ("#FDE2E1", RED, "修", 1.5),
       "t": ("#DFF3E4", GREEN, "测", 1.0), "c": ("#ECE6FA", PURPLE, "记", 0.5), "g": (YEL, YELS, "审", 0.6)}
RUNS = [("直接做", "rriixxxxxxxxxxt", "收尾项被报错日志挤掉，宣布完成", RED),
        ("/plan", "rrgiiixxxttc", "只读调研 → 人审批 → 执行", BLUE),
        ("/goal", "riixxxxxtt|riitc", "判定没达标就再来一轮；同上下文易自我说服", ORANGE),
        ("Ralph", "rriixx|rrrxtt|rrrc", "每轮全新子 Agent，读进度文件接力", PURPLE)]
H(60, c + 8, "a. 同一任务的动作序列（格 = 一次模型调用；竖虚线 = 新一轮；格下灰条越深 = 上下文越满）")
for k, (nm, seq, note, col) in enumerate(RUNS):
    yy = c + 26 + k * 44
    N(60, yy + 17, nm, col, 12, weight="bold")
    x, ctx_ = 140, 0
    for ch in seq:
        if ch == "|":
            f.line(x + 2, yy - 4, x + 2, yy + 34, "#4B5563", 1.2, dash=True)
            if nm == "Ralph":
                ctx_ = 0
            x += 8
            continue
        fl, stc, lab, _ = ACT[ch]
        f.rect(x, yy, 26, 24, fl, stc, 1, 3)
        N(x + 13, yy + 16, lab, stc, 10, "middle", "bold")
        ctx_ += 1
        f.rect(x, yy + 27, 26, 5, "#4B5563", "none", 0, 1, op=min(1, 0.08 + ctx_ * 0.06))
        x += 28
    if nm == "直接做":
        f.rect(x + 4, yy, 26, 24, "#FFFFFF", RED, 1.4, 3, dash=True)
        N(x + 17, yy + 16, "记", RED, 10, "middle", "bold")
        N(x + 36, yy + 16, "✗ 忘了 CHANGELOG", RED, 10.5, weight="bold")
    N(730, yy + 16, note, RED if nm == "直接做" else INK, 10.5, weight="bold" if nm == "直接做" else "normal")
for k, ch in enumerate("rixtcg"):
    fl, stc, lab, tok = ACT[ch]
    nm = {"r": "读代码", "i": "实现", "x": "修报错", "t": "跑测试", "c": "写 CHANGELOG", "g": "人审计划"}[ch]
    f.rect(140 + k * 140, c + 206, 14, 14, fl, stc, 1, 2)
    N(158 + k * 140, c + 217, f"{nm} +{tok:g}K", MUTED, 9.5)
N(1000, c + 217, "每格 token 增量为示意", MUTED, 9.5)

BY = c + 258
hsep(BY - 14)
H(60, BY + 4, "b. 同一坐标：上下文随调用怎么涨（前缀 12K；Ralph 每轮从 12K + 进度文件 1K 重来，本例算得）")
PX0, PX1, PY0, PY1 = 100, 470, BY + 28, BY + 178
curves3 = {}
for nm, seq, _, col in RUNS:
    ctx_, pts, tot, n = PREFIX, [], 0.0, 0
    for ch in seq:
        if ch == "|":
            if nm == "Ralph":
                ctx_ = PREFIX + 1.0
            else:
                ctx_ += 0.8
            continue
        tot += ctx_
        ctx_ += ACT[ch][3]
        n += 1
        pts.append((n, ctx_))
    curves3[nm] = (pts, tot, col, max(v for _, v in pts))
pxx = lambda n: PX0 + n / 18 * (PX1 - PX0)  # noqa: E731
pyy = lambda v: PY1 - (v - 10) / 30 * (PY1 - PY0)  # noqa: E731
axes(PX0, PY0, PX1 - PX0, PY1 - PY0)
lab3 = []
for nm, (pts, tot, col, peak) in curves3.items():
    poly([(pxx(n), pyy(v)) for n, v in pts], col, 2)
    f.dot(pxx(pts[-1][0]), pyy(pts[-1][1]), 3.5, col, col)
    lab3.append([pyy(pts[-1][1]), nm, col, peak, tot, len(pts)])
lab3.sort()
for k in range(1, len(lab3)):
    lab3[k][0] = max(lab3[k][0], lab3[k - 1][0] + 15)
for yy, nm, col, peak, tot, n in lab3:
    N(PX1 + 8, yy + 4, f"{nm}：{n} 次调用，峰值 {peak:.1f}K，累计读 {tot:.0f}K", col, 9.5, weight="bold")
for n in (0, 6, 12, 18):
    N(pxx(n), PY1 + 14, f"{n}", MUTED, 9.5, "middle")
for v in (10, 25, 40):
    N(PX0 - 6, pyy(v) + 4, f"{v}K", MUTED, 9.5, "end")
N((PX0 + PX1) / 2, PY1 + 28, "第几次模型调用", MUTED, 10, "middle")
rt, dt = curves3["Ralph"][1], curves3["直接做"][1]
N(60, PY1 + 50, f"Ralph 峰值最低，不被前序报错带偏；本例累计 {rt:.0f}K 反而低于直接做 {dt:.0f}K", DARK, 10.5, weight="bold")
N(60, PY1 + 68, "代价是每轮冷启动重读 3 次代码、要维护进度文件；直接做被 10 次修报错占满，收尾项最先被挤掉", MUTED, 10)

RX = 760
vsep(RX - 22, BY, BY + 250)
H(RX, BY + 4, "c. 谁来判“做完了”：输入信号决定反思有没有用")
REF = [("同会话自评", "“你确定对了吗”", "> 90% 直接 LGTM", RED),
       ("Reflexion", "只有 0 / 1 结果", "写反思再重试，近乎盲猜", ORANGE),
       ("测试 + 报错栈", "外部确定性信号", "一次定位多个 bug", GREEN),
       ("Stop 钩子", "harness 强制跑测试", "不过 → block，不许停", PURPLE)]
N(RX, BY + 28, "做法", MUTED, 9.5, weight="bold")
N(RX + 104, BY + 28, "喂进去的信号", MUTED, 9.5, weight="bold")
N(RX + 232, BY + 28, "结果", MUTED, 9.5, weight="bold")
for k, (nm, sig, out, col) in enumerate(REF):
    yy = BY + 38 + k * 30
    f.rect(RX, yy, 96, 22, col, "none", 0, 11, op=0.14)
    N(RX + 48, yy + 15, nm, col, 10, "middle", "bold")
    N(RX + 104, yy + 15, sig, INK, 10)
    f.arrow(RX + 212, yy + 11, RX + 226, yy + 11, col, 1.2)
    N(RX + 232, yy + 15, out, col, 10, weight="bold")
H(RX, BY + 176, "ICL 旋钮：采样条数随推理形式倍增", INK, 11)
for px_, nm, n, col in [(0, "CoT", "1 条链", BLUE), (70, "Self-Consistency", "N 条链投票", GREEN), (222, "ToT", "b^{d} 个节点回溯", ORANGE)]:
    x2 = f.pill(RX + px_, BY + 188, nm, col, 9.5)
    N((RX + px_ + x2) / 2, BY + 226, n, col, 9.5, "middle")
N(RX, BY + 248, "few-shot 示例的选择、顺序都敏感 → DSPy / MIPROv2 自动搜索", MUTED, 9.5)

improve(c + 536, ["d. 之后的改进",
                  ("Plan-and-Solve 2023", "ReAct 边想边做易走偏 → 先生成完整计划再执行", "减少往返", BLUE),
                  ("Reflexion 2023", "Self-Refine 只管单轮 → 失败反思写进情节记忆，同题重试", "跨尝试积累教训", ORANGE),
                  ("外部反馈 2023", "自评偏宽 → 以测试 / 报错为反思输入，或换独立评审", "反思真有提升", GREEN),
                  ("人审计划门 2025", "一上来就动手方向错 → 执行前人驳回或修改计划", "无副作用时对齐", YELS),
                  ("Ralph 2025", "长会话被前序错误带偏 → 每轮新 Agent 只读磁盘进度文件", "上下文永远干净", PURPLE)])
y = y0 + H3 + 20

# ================= ④ 工具层 =================
H4 = 796
y0 = y
c = f.section(y, H4, "④ 工具层：schema 每步重复付费，超过 5 个就该按需检索；15 个文件交给一段脚本，16 次调用压成 2 次",
              "AG.3.1–AG.3.7")
H(60, c + 8, "a. 同一坐标：工具数 × 每步 schema token（每个 200–330，由 60 个 → 12k–20k 反推）")
TX0, TX1, TY0, TY1 = 100, 500, c + 34, c + 214
tx = lambda n: TX0 + n / 100 * (TX1 - TX0)  # noqa: E731
ty = lambda v: TY1 - v / 34 * (TY1 - TY0)  # noqa: E731
f.rect(tx(50), TY0, tx(100) - tx(50), TY1 - TY0, "#FDE2E1", "none", 0, 0, op=0.5)
N(tx(75), TY0 + 14, "接 3–5 个 MCP 服务：50–100 个", RED, 9.5, "middle", "bold")
axes(TX0, TY0, TX1 - TX0, TY1 - TY0)
band = [(tx(n), ty(n * 0.2)) for n in range(0, 101, 5)] + [(tx(n), ty(n * 0.333)) for n in range(100, -1, -5)]
f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in band) + " Z", RED, 0.8, fill="#F8C9C6")
f.rect(tx(0), ty(1.2), tx(100) - tx(0), ty(0.4) - ty(1.2), "#BFE3C9", GREEN, 0.8)
f.dot(tx(60), ty(16), 4, RED, RED)
f.line(tx(60), ty(12), tx(60), ty(20), RED, 2)
N(tx(60) - 6, ty(20) - 6, "60 个全量：12k–20k", RED, 10, "end", "bold")
N(tx(100) - 4, ty(1.2) - 6, "核心 6 个 + tool_search：0.4k–1.2k", GREEN, 10, "end", "bold")
f.line(tx(5), TY0 + 30, tx(5), TY1, GREEN, 1, dash=True)
N(tx(5) + 4, TY0 + 44, "≤ 5 个：直接注入更省", GREEN, 9.5, weight="bold")
for n in (0, 25, 50, 75, 100):
    N(tx(n), TY1 + 14, f"{n}", MUTED, 9.5, "middle")
for v in (0, 10, 20, 30):
    N(TX0 - 6, ty(v) + 4, f"{v}k", MUTED, 9.5, "end")
N((TX0 + TX1) / 2, TY1 + 28, "工具数", MUTED, 10, "middle")
N(60, TY1 + 50, "按需检索省 > 85%，代价：首次用新工具多 1 轮；tools 数组顺序要固定，动态增删会击穿前缀缓存", DARK, 10.5, weight="bold")
N(60, TY1 + 68, "6 个 search_* 并存 → 参数常填混：工具数、语义重叠、描述措辞一起决定选择准确率", MUTED, 10)

RX = 640
vsep(RX - 22, c, c + 290)
H(RX, c + 8, "b. 同一输入：读 15 个文件求错误率 Top3（前缀 8K、每文件 2K 为示意）")
QX0, QX1, QY0, QY1 = 680, 1000, c + 34, c + 214
FILE, PRE = 2.0, 8.0
seqs = {"原生串行": [PRE + FILE * k for k in range(16)], "并行调用": [PRE, PRE + 15 * FILE], "code mode": [PRE, PRE + 0.3]}
qx = lambda n: QX0 + (n - 1) / 15 * (QX1 - QX0)  # noqa: E731
qy = lambda v: QY1 - v / 400 * (QY1 - QY0)  # noqa: E731
axes(QX0, QY0, QX1 - QX0, QY1 - QY0)
tot4 = {}
for nm, col in (("原生串行", RED), ("并行调用", ORANGE), ("code mode", GREEN)):
    acc, pts = 0.0, []
    for k, v in enumerate(seqs[nm], 1):
        acc += v
        pts.append((qx(k), qy(acc)))
    tot4[nm] = acc
    poly(pts, col, 2)
    for p in pts:
        f.dot(p[0], p[1], 2.5, col, col)
N(qx(16) + 6, qy(tot4["原生串行"]) + 4, f"原生串行：16 次、{tot4['原生串行']:.0f}K", RED, 9.5, weight="bold")
f.line(qx(2) + 4, qy(tot4["并行调用"]), qx(7) - 4, qy(70) + 4, ORANGE, 0.8)
N(qx(7), qy(70) + 8, f"并行：2 次、{tot4['并行调用']:.0f}K（15 个结果全进窗口）", ORANGE, 9.5, weight="bold")
f.line(qx(2) + 4, qy(tot4["code mode"]), qx(7) - 4, qy(30) + 4, GREEN, 0.8)
N(qx(7), qy(30) + 8, f"code mode：2 次、{tot4['code mode']:.1f}K", GREEN, 9.5, weight="bold")
for n in (1, 6, 11, 16):
    N(qx(n), QY1 + 14, f"{n}", MUTED, 9.5, "middle")
for v in (0, 200, 400):
    N(QX0 - 6, qy(v) + 4, f"{v}K", MUTED, 9.5, "end")
N((QX0 + QX1) / 2, QY1 + 28, "第几次模型调用（纵轴 = 累计读入 token）", MUTED, 10, "middle")
N(RX, QY1 + 50, "code mode：模型只见 run_code + SDK 说明，中间结果留在脚本内存", GREEN, 10.5, weight="bold")
N(RX, QY1 + 68, "受限解释器（无 OS / FS / Net）只调白名单 tools.*；1–2 步交互仍用原生", MUTED, 10)

EY = c + 308
hsep(EY - 14)
H(60, EY + 4, "c. 工具报错分三层处理，绝不混用（执行器：校验 → 执行 → 包装错误 → 回填）")
EC = [("层", 60, 70), ("识别信号", 132, 150), ("动作", 290, 196), ("上限", 494, 80)]
for nm, x, w in EC:
    N(x + 4, EY + 28, nm, MUTED, 9.5, weight="bold")
ER = [("网络层", "429 / 超时 / 断连", "令牌桶 + 指数退避重试", "RetryPolicy", BLUE),
      ("任务层", "参数错 / 越权 / 测试不过", "带具体诊断返工", "≤ 3 次 → failed", GREEN),
      ("调度层", "同一错误反复出现", "熔断：下游 blocked，转人工", "死循环识别", PURPLE)]
for k, (lv, sig, act, cap, col) in enumerate(ER):
    yy = EY + 36 + k * 30
    f.rect(60, yy, 66, 22, col, "none", 0, 11, op=0.14)
    N(93, yy + 15, lv, col, 10, "middle", "bold")
    N(136, yy + 15, sig, INK, 10)
    f.arrow(272, yy + 11, 288, yy + 11, col, 1.2)
    N(294, yy + 15, act, col, 10, weight="bold")
    N(498, yy + 15, cap, MUTED, 10)
N(60, EY + 148, "同一个任务卡住时的尝试次数", INK, 10.5, weight="bold")
f.rect(60, EY + 158, 330, 14, RED, "none", 0, 2)
N(396, EY + 170, "裸重试：40 × 外层 retry 5 = 200 次", RED, 9.5, weight="bold")
f.rect(60, EY + 180, 330 * 3 / 200, 14, GREEN, "none", 0, 2)
N(72, EY + 192, "分层：最多 3 次返工后转人工", GREEN, 9.5, weight="bold")
N(60, EY + 216, "外部副作用步骤带 idempotency key：崩溃续办不重复执行", MUTED, 10)

RX = 640
vsep(RX - 22, EY, EY + 220)
H(RX, EY + 4, "d. MCP 纵向接工具，A2A 横向委托 Agent")
f.rect(RX, EY + 20, 86, 120, KIND["ffn"][0], BLUE, 1.2, 6)
N(RX + 43, EY + 38, "harness", BLUE, 10.5, "middle", "bold")
f.rect(RX + 300, EY + 20, 86, 120, KIND["idx"][0], GREEN, 1.2, 6)
N(RX + 343, EY + 38, "MCP 服务", GREEN, 10.5, "middle", "bold")
for k, (m, right) in enumerate([("initialize：协商能力", True), ("tools/list：工具 + schema", True), ("tools/call", True), ("结果", False)]):
    yy = EY + 62 + k * 22
    if right:
        f.arrow(RX + 88, yy, RX + 298, yy, "#4B5563", 1.1)
    else:
        f.arrow(RX + 298, yy, RX + 88, yy, GREEN, 1.1)
    N(RX + 193, yy - 4, m, INK if right else GREEN, 9.5, "middle", "bold")
N(RX + 396, EY + 70, "本机 stdio", MUTED, 9.5)
N(RX + 396, EY + 88, "远程 Streamable", MUTED, 9.5)
N(RX + 396, EY + 104, "HTTP + OAuth", MUTED, 9.5)
f.rect(RX, EY + 156, 104, 22, YEL, YELS, 1.2, 4)
N(RX + 52, EY + 171, "Agent Card 自述", DARK, 9.5, "middle", "bold")
x = RX + 116
for k, (s, col) in enumerate([("working", BLUE), ("input-required", ORANGE), ("completed", GREEN)]):
    x2 = f.pill(x, EY + 156, s, col, 9.5)
    if k < 2:
        f.arrow(x2 + 2, EY + 167, x2 + 14, EY + 167, col, 1.1)
    x = x2 + 16
N(RX, EY + 200, "MCP = 拿起工具、调用即返回；A2A = 找隔壁部门委托有状态任务", DARK, 10, weight="bold")
N(RX, EY + 218, "Card 是自述不是证明：上线前用己方用例拨测", RED, 9.5, weight="bold")

improve(c + 556, ["e. 之后的改进",
                  ("Toolformer 2023", "工具调用靠手写规则 → 模型自标注调用位置再微调", "自主调用工具", BLUE),
                  ("ACI 2024", "通用 shell 难用 → 为 Agent 定制查看 / 编辑 / 搜索接口", "SWE-bench 显著提升", GREEN),
                  ("CodeAct 2024", "JSON 单步调用 → Python 代码作统一动作空间", "可组合、可循环", PURPLE),
                  ("MCP 2024–25", "每框架写胶水 → 统一协议，远程 Streamable HTTP + OAuth", "一次实现到处接入", ORANGE),
                  ("Tool Search 2025", "全量注入 → 元工具检索 + 按需展开 schema", "schema 开销变常数", RED)])
y = y0 + H4 + 20

# ================= ⑤ 上下文工程 =================
H5 = 1084
y0 = y
c = f.section(y, H5, "⑤ 上下文工程：稳定的放前面吃缓存（命中价约 3%）；大输出不进窗口，压缩阈值别压太低，约束要锚住",
              "AG.4.1–AG.4.7")
H(60, c + 8, "a. 四层按变化频率排：工具 + 系统提示 → AGENTS.md / Skill 目录 → 只追加的历史 → 本步增量")
LAY = [("系统提示 4K", 4, "#E5E7EB", "#6B7280"), ("工具 8K", 8, "#FDEBD3", ORANGE), ("AGENTS.md", 1, "#ECE6FA", PURPLE),
       ("历史 6K", 6, "#DCEBFA", BLUE), ("本步", 1.5, "#FBD3A8", ORANGE)]
SC = 26


def layer_row(yy, label, break_at, col, ts=False):
    N(60, yy + 15, label, col, 10.5, weight="bold")
    x = 210
    for nm, kt, fl, st in LAY:
        w = kt * SC
        f.rect(x, yy, w - 2, 22, fl, st, 1, 3)
        if w > 50:
            N(x + w / 2, yy + 15, nm, st, 9.5, "middle", "bold")
        if ts and nm.startswith("AGENTS"):
            N(x + w / 2, yy + 15, "⏱", RED, 10, "middle", "bold")
        x += w
    f.rect(210, yy + 25, break_at * SC, 4, GREEN, "none", 0, 1)
    f.rect(210 + break_at * SC, yy + 25, x - 210 - break_at * SC, 4, RED, "none", 0, 1)
    return x


xe = layer_row(c + 24, "正确顺序", 19, GREEN)
N(xe + 10, c + 39, "前 19K 都命中（绿条），只有本步新增按未命中价", GREEN, 10.5, weight="bold")
layer_row(c + 62, "AGENTS.md 插时间戳", 12, RED, ts=True)
N(xe + 10, c + 77, "第 12K 处断开，后面全按 30 倍价重算", RED, 10.5, weight="bold")

BY = c + 128
H(60, BY + 4, "a′. 同一坐标：前缀 12K、每轮 +1.5K，20 步累计输入费（美元，本例算得）")
AX0, AX1, AY0, AY1 = 110, 430, BY + 30, BY + 190
strat = [("命中 95%", lambda p: 0.95 * p, GREEN), ("时间戳插在 12K 处", lambda p: 12.0, ORANGE), ("命中 0%", lambda p: 0.0, RED)]
res5 = {nm: cost_run(12.0, [1.5] * 20, hf) for nm, hf, _ in strat}
amax = res5["命中 0%"][-1][1] * 1.08
ax_ = lambda s: AX0 + s / 20 * (AX1 - AX0)  # noqa: E731
ay_ = lambda v: AY1 - v / amax * (AY1 - AY0)  # noqa: E731
axes(AX0, AY0, AX1 - AX0, AY1 - AY0)
for nm, hf, col in strat:
    pts = res5[nm]
    poly([(ax_(s), ay_(v)) for s, v in pts], col, 2)
    N(ax_(20) + 6, ay_(pts[-1][1]) + 4, f"{nm}：${pts[-1][1]:.3f}", col, 9.5, weight="bold")
for s in (0, 10, 20):
    N(ax_(s), AY1 + 14, f"{s}", MUTED, 9.5, "middle")
for v in (0, 0.1, 0.2):
    N(AX0 - 6, ay_(v) + 4, f"{v:g}", MUTED, 9.5, "end")
N((AX0 + AX1) / 2, AY1 + 28, "步数", MUTED, 10, "middle")
r95, r0 = res5["命中 95%"][-1][1], res5["命中 0%"][-1][1]
N(60, AY1 + 50, f"差 {r0 / r95:.1f} 倍；击穿元凶：动态前缀、工具顺序抖动、模型横跳、频繁压缩", RED, 10.5, weight="bold")
N(60, AY1 + 68, "多模型路由要粘滞：continuation 留在上次模型，只在 user 轮或 retry 时切", BLUE, 10)

RX = 640
vsep(RX - 22, BY - 8, BY + 270)
H(RX, BY + 4, "b. 同一坐标：压缩阈值扫一遍（30 步、窗口 128K、每步 +3.5K、retain 12K）")
HIT_K, MISS_K = HIT / 1000, MISS / 1000


def sim_compact(T, spill, R=6.0, P=12.0, inc=3.5, ret=12.0, S=2.0, Wn=128.0):
    cx, cached, cost, n, over = P, P, 0.0, 0, False
    for s in range(1, 31):
        cx += inc + ((0.6 if spill else 40.0) if s in (6, 18) else 0.0)
        over = over or cx > Wn
        cost += cached * HIT_K + (cx - cached) * MISS_K
        cached = cx
        if cx >= T:
            cost += cx * HIT_K
            n += 1
            cx, cached = P + S + ret + R, P
    return cost, n, over


BX0, BX1, BY0, BY1 = 690, 1010, BY + 30, BY + 190
Ts = list(range(30, 121, 2))
bxx = lambda t: BX0 + (t - 30) / 90 * (BX1 - BX0)  # noqa: E731
byv = lambda v: BY1 - v / 0.32 * (BY1 - BY0)  # noqa: E731
axes(BX0, BY0, BX1 - BX0, BY1 - BY0)
for spill, col, nm in ((False, RED, "日志全量回填"), (True, GREEN, "大输出转存 spill")):
    pts, overs = [], []
    for t in Ts:
        cst, n, ov = sim_compact(t, spill)
        pts.append((bxx(t), byv(cst)))
        if ov:
            overs.append(t)
    poly(pts, col, 2)
    for t in (40, 60, 100):
        cst, n, ov = sim_compact(t, spill)
        f.dot(bxx(t), byv(cst), 3.5, col, col)
        N(bxx(t), byv(cst) - 8, f"压 {n} 次", col, 9, "middle", "bold")
    N(BX1 + 6, pts[-1][1] + 4, nm, col, 9.5, weight="bold")
    if overs:
        f.rect(bxx(overs[0]) - 1, BY0, BX1 - bxx(overs[0]) + 1, BY1 - BY0, "#FDE2E1", "none", 0, 0, op=0.6)
        N(BX1 - 2, BY0 + 12, "超窗口", RED, 9, "end", "bold")
for t in (30, 60, 90, 120):
    N(bxx(t), BY1 + 14, f"{t}K", MUTED, 9.5, "middle")
for v in (0, 0.1, 0.2, 0.3):
    N(BX0 - 6, byv(v) + 4, f"{v:g}", MUTED, 9.5, "end")
N((BX0 + BX1) / 2, BY1 + 28, "压缩阈值（纵轴 = 30 步总输入费，美元）", MUTED, 10, "middle")
N(RX, BY1 + 50, "阈值太低压得太勤：每压一次前缀重建 + 重读文件 6K（估）；转存后整段 30 步只压 1 次", DARK, 10, weight="bold")
N(RX, BY1 + 68, "阈值 = floor(min(W × r, W − O − headroom))，W 窗口、O 输出预留", MUTED, 10)

GY = c + 428
hsep(GY - 14)
H(60, GY + 4, "c. 同一段历史压缩后，模型还看得到什么（第 2 步用户口头说“别改 public API”；判断为示意）")
COLS = ["截断 trim_messages", "通用递归摘要", "锚定摘要", "非破坏节点 + 锚定", "会话树 + 分支摘要"]
ROWS = [("用户禁令“别改 public API”", "✗~✓✓✓"), ("正在改的文件 cli.py", "✗~✓✓✓"), ("最近失败的测试命令", "✗✗✓✓✓"),
        ("160KB 日志正文（已转存）", "✗~~↺↺"), ("早期读过的文件原文", "✗✗✗↺↺"), ("最近 12K 原文", "✓✓✓✓✓"),
        ("废弃支线的教训", "✗~~~✓")]
GX, GW = 330, 162
SYM = {"✓": (GREEN, "#DFF3E4", "看得到"), "✗": (RED, "#FDE2E1", "丢了"), "~": (ORANGE, "#FDEBD3", "可能丢"),
       "↺": (BLUE, "#DCEBFA", "盘上可取回")}
for j, nm in enumerate(COLS):
    N(GX + j * GW + GW / 2, GY + 30, nm, INK, 10, "middle", "bold")
for i, (item, vals) in enumerate(ROWS):
    yy = GY + 40 + i * 26
    N(60, yy + 16, item, INK, 10)
    for j, ch in enumerate(vals):
        col, fl, lab = SYM[ch]
        f.rect(GX + j * GW + 6, yy + 2, GW - 12, 20, fl, col, 0.8, 4)
        N(GX + j * GW + GW / 2, yy + 16, f"{ch} {lab}", col, 9.5, "middle", "bold")
N(60, GY + 238, "锚定 = 压缩前钩子把约束、文件清单、失败命令写进 ## Critical Context", DARK, 10, weight="bold")
N(640, GY + 238, "非破坏 = 追加 compaction 节点，原文留盘可回溯", DARK, 10, weight="bold")

DY = GY + 274
hsep(DY - 14)
H(60, DY + 4, "d. 不常驻的三种载体，平时各占多少 token（示意）")
CAR = [("AGENTS.md", "每步常驻：≤ 80 行，只放不写就会错的硬规矩", 140, PURPLE), ("Skill", "平时一行目录，触发才加载正文", 14, GREEN),
       ("Extension / 钩子", "平时 0，确定性代码硬执行", 1, BLUE)]
for k, (nm, note, w, col) in enumerate(CAR):
    yy = DY + 18 + k * 26
    N(176, yy + 13, nm, col, 10.5, "end", "bold")
    f.rect(184, yy + 2, max(w, 2), 16, col, "none", 0, 2)
    N(190 + w, yy + 14, note, INK, 10)
N(60, DY + 112, "提醒能解决写 Skill；必须 100% 执行或硬拦截写 Extension", DARK, 10.5, weight="bold")
RX = 640
vsep(RX - 22, DY - 4, DY + 120)
H(RX, DY + 4, "context-mode：45–100KB 输出先进 FTS5 索引")
f.rect(RX, DY + 18, 200, 22, "#FDE2E1", RED, 1, 3)
N(RX + 100, DY + 33, "kubectl logs 全文回填", RED, 9.5, "middle", "bold")
N(RX + 208, DY + 33, "3 次查询吃 40% 窗口", RED, 10, weight="bold")
f.rect(RX, DY + 48, 200, 22, KIND["idx"][0], GREEN, 1, 3)
N(RX + 100, DY + 63, "“共 600 行，已建索引”", GREEN, 9.5, "middle", "bold")
N(RX + 208, DY + 63, "再用 ERROR OR 502 取 Top-K 行", GREEN, 10, weight="bold")
N(RX, DY + 92, "pruner：旧结果剪成头 4096 字 + 尾 1024 字；约 8KB 以下要通读的短文件别拦", MUTED, 10)

improve(c + 844, ["e. 之后的改进",
                  ("前缀缓存 2024", "每次全量重算 → 服务端缓存前缀，按约 1/10–1/30 价收费", "稳定前缀几乎免费", BLUE),
                  ("落盘取件单 2025", "截断丢中间 → 存文件按需再读，上下文只留取件单", "大输出不占窗口", GREEN),
                  ("锚定压缩 2026", "通用摘要丢约束 → 压缩前钩子强制保留约束与工作状态", "压缩不失忆", PURPLE),
                  ("会话树 2026", "线性历史 → 指针回溯分叉 + 分支摘要", "废支线移出、教训留下", ORANGE),
                  ("粘滞路由 2026", "多模型横跳打穿缓存 → continuation 粘滞、失败降级", "保缓存又容灾", RED)])
y = y0 + H5 + 20

y = lineage_panel(f, y, FID, "⑥")
c95, c12, c0 = res5["命中 95%"][-1][1], res5["时间戳插在 12K 处"][-1][1], res5["命中 0%"][-1][1]
ledger_lines = [
    "账本：命中 0.014 vs 未命中 0.44 美元/百万 token（约 30×）",
    f"20 步累计：命中 95% ${c95:.3f}、时间戳断在 12K ${c12:.3f}、命中 0% ${c0:.3f}",
    f"首步税 12k–18k（取 15K）vs Pi 1.5k：15 步无缓存 ${thick0:.3f} vs ${pi0:.3f}（每步增量为示意）",
    "工具 60 个全量 12k–20k → 核心 + tool_search 0.4k–1.2k",
    f"15 个文件累计读入：{tot4['原生串行']:.0f}K → code mode {tot4['code mode']:.1f}K（每文件 2K 为示意）",
    f"四种跑法累计读入：直接做 {curves3['直接做'][1]:.0f}K、/plan {curves3['/plan'][1]:.0f}K、/goal {curves3['/goal'][1]:.0f}K、Ralph {curves3['Ralph'][1]:.0f}K（示意）",
    "裸重试 40 × 5 = 200 次 → 返工 ≤ 3 次 · 自评 > 90% LGTM · 压缩重读 6K 与保留判断为示意",
]
f.rect(30, y, W - 60, 30 + 20 * len(ledger_lines), "#F6F7F9", "#8A94A6", 1.2, 10)
for i, s in enumerate(ledger_lines):
    f.text(50, y + 26 + i * 20, s, 12, "start", "normal", INK)
finish(f, y + 50 + 20 * len(ledger_lines), FID)

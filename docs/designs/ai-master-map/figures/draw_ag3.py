"""AG3 多 Agent 与可观测：怎么分工协作、怎么评估归因（AG.10–AG.11）。
数字照抄 map.json；token 账、加速比模型、投票 / 证据聚合拦截率、工单板调度、赢家诅咒用 numpy 现算，图上标“算得 / 模拟 / 示意”。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start, text_width  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("AG3", "贯穿例子：24 张客服工单（分类 + 找重复）交给 1 个或多个 Agent 做；再用 5 道题的尺子判断“改了一处”是不是真变好")
y = graph_panel(
    f, y, "AG3", "① 图谱：先算账决定拆不拆，再选组织方式和裁决方式；出了错靠观测定位，改了以后靠尺子判真假",
    lanes=[("拆不拆 · 算账", 0, 1), ("怎么分工", 1, 2), ("谁说了算", 2, 3), ("出错了 · 定位", 3, 4), ("改了 · 真变好吗", 4, 5)],
    pos={"AG.10.1": (0, 0), "AG.10.2": (0, 1), "AG.11.2": (0, 2),
         "AG.10.3": (1, 0), "AG.10.5": (1, 1), "AG.10.4": (1, 2),
         "AG.10.6": (2, 0), "AG.10.7": (2, 1), "AG.10.9": (2, 2),
         "AG.11.1": (3, 0), "AG.11.4": (3, 1), "AG.10.8": (3, 2),
         "AG.11.3": (4, 0), "AG.11.5": (4, 1)},
    edges=[("AG.10.1", "AG.10.2", "扇出开销的细账", "use"), ("AG.10.2", "AG.11.2", "子会话 usage 并账", "use"),
           ("AG.10.1", "AG.10.3", "可并行用中心协调", "solve"),
           ("AG.10.3", "AG.10.5", "派工落到工单板", "evo"), ("AG.10.5", "AG.10.6", "验收门改状态", "use"),
           ("AG.10.5", "AG.10.4", "中心 vs 去中心", "pair"),
           ("AG.10.7", "AG.10.6", "Judge 由局外人", "use"), ("AG.10.7", "AG.10.9", "投票 → 证据", "evo"),
           ("AG.10.8", "AG.10.9", "诊断 → 干预", "evo"), ("AG.10.8", "AG.11.4", "多 / 单 Agent 归因", "pair"),
           ("AG.11.1", "AG.11.4", "失败轨迹是原料", "use"), ("AG.11.4", "AG.11.3", "改完要量", "use"),
           ("AG.11.3", "AG.11.5", "小样本 → 赢家诅咒", "cause")],
    cols=5, rows=3, card_w=178, row_gap=62, ids="AG.10–AG.11 · 14 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def node(cx, cy, s, col, w=None, h=26, fill="#fff", size=10.5):
    w = w or text_width(s, size) + 18
    f.rect(cx - w / 2, cy - h / 2, w, h, fill, col, 1.4, 6)
    f.text(cx, cy + size * 0.36, s, size, "middle", "bold", col)
    return w


def sep(yy, x1=48, x2=1152):
    f.line(x1, yy, x2, yy, "#D5DAE1", 1, dash=True)


def vsep(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def improvements(yy, title, rows):
    sep(yy - 14)
    H(60, yy + 4, title)
    for k, (nm, what, eff, col_) in enumerate(rows):
        by_ = yy + 18 + k * 28
        f.rect(60, by_, 196, 22, col_, "none", 0, 11, op=0.14)
        N(70, by_ + 15, nm, col_, 10.5, weight="bold")
        N(268, by_ + 15, what, INK, 10.5)
        N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
    return yy + 18 + len(rows) * 28


# ================= ② 拆不拆 =================
H2 = 666
y0 = y
c = f.section(y, H2, "② 拆不拆：多 Agent 拿协调成本换并行，可并行比例 p 高、耦合 c 低才回本；子 Agent 真正的价值是替主 Agent 读完",
              "AG.10.1 · AG.10.2 · AG.11.2")
# a. token 账（算得）
H(60, c + 8, "a. 24 张工单的 token 账：每个 worker 重读 500 规则，合并再花 800（按材料拆账，算得）")
RULE, TICK, MERGE = 500, 2500, 800
ks = [1, 2, 3, 4, 8]
tots = [RULE * k + TICK + (MERGE if k > 1 else 0) for k in ks]
SC = 300 / max(tots)
for j, (k, tot) in enumerate(zip(ks, tots)):
    yy = c + 26 + j * 30
    H(96, yy + 15, f"k={k}", INK if k != 3 else RED, 11, "end")
    x = 104
    for v, col, lab in [(RULE * k, "#F2B8B5", "规则 ×k"), (TICK, "#BBD7F3", "工单 2,500"), (MERGE if k > 1 else 0, "#FBD3A8", "合并")]:
        if v:
            f.rect(x, yy, v * SC, 20, col, "#fff", 0.8, 2)
            if v * SC > text_width(lab, 9.5) + 6:
                N(x + v * SC / 2, yy + 14, lab, INK, 9.5, "middle")
            x += v * SC
    N(x + 6, yy + 15, f"{tot:,}（{(tot / tots[0] - 1) * 100:+.0f}%）" if k > 1 else f"{tot:,}（基线）",
      RED if k in (3, 8) else INK, 10.5, weight="bold")
N(60, c + 186, "k=3 算出 +60%，正好是实测“总 token 涨 60%、只快 1.8×”", RED, 10.5, weight="bold")
N(60, c + 204, "k=8 每人只分 3 张工单（约 312 tok），规则 500 tok 反而更多", MUTED, 10.5)

# b. 同一坐标系：加速比 vs k
PX0, PX1, PY0, PY1 = 640, 1000, c + 30, c + 200
vsep(600, c + 4, c + 230)
H(620, c + 8, "b. 三类任务的加速比画在同一坐标系（模型示意，按两个实测点标定）")
lo, hi = math.log(0.25), math.log(8)
sy = lambda v: PY1 - (math.log(v) - lo) / (hi - lo) * (PY1 - PY0)  # noqa: E731
sx = lambda k: PX0 + (k - 1) / 7 * (PX1 - PX0)  # noqa: E731
for v in [0.25, 0.5, 1, 2, 4, 8]:
    f.line(PX0, sy(v), PX1, sy(v), "#EEF0F3", 0.8)
    N(PX0 - 6, sy(v) + 4, f"{v:g}×", MUTED, 9.5, "end")
for k in range(1, 9):
    N(sx(k), PY1 + 14, f"{k}", MUTED, 9.5, "middle")
N(PX1 + 6, PY1 + 14, "= k", MUTED, 9.5)
f.line(PX0, sy(1), PX1, sy(1), RED, 1.1, dash=True)
N(PX1 - 4, sy(1) - 6, "盈亏线 1×", RED, 9.5, "end", "bold")
kk = np.arange(1, 9)


def speed(p, cc):
    return 1 / ((1 - p) + p / kk + cc * (kk - 1))


c_tk = (1 / 1.8 - 0.1 - 0.9 / 3) / 2
c_bug = (3 - 0.95 - 0.05 / 3) / 2
tasks = [("巡检 20 个服务日志 p=1.0、c=0.02", 1.0, 0.02, GREEN), (f"24 张工单 p=0.9、c={c_tk:.3f}", 0.9, c_tk, BLUE),
         (f"修日期 bug p=0.05、c={c_bug:.2f}", 0.05, c_bug, RED)]
poly([(sx(k), sy(k)) for k in kk], "#C3C9D3", 1.2, True)
N(sx(7.2), sy(7.2) - 6, "理想 k×", GRAY, 9.5, "end")
for nm, p, cc, col in tasks:
    s_ = speed(p, cc)
    poly([(sx(k), sy(max(v, 0.26))) for k, v in zip(kk, s_)], col, 2.2)
f.dot(sx(3), sy(1.8), 4.5, BLUE, BLUE)
N(sx(3) + 8, sy(1.8) + 16, "实测 1.8×", BLUE, 10, weight="bold")
f.dot(sx(3), sy(1 / 3), 4.5, RED, RED)
N(sx(3) + 10, sy(1 / 3) - 8, "实测慢 3 倍", RED, 10, weight="bold")
for j, (nm, p, cc, col) in enumerate(tasks):
    f.rect(1014, c + 52 + j * 40, 14, 4, col, "none", 0, 1)
    for i, ln in enumerate([nm.split(" p=")[0], "p=" + nm.split(" p=")[1]]):
        N(1034, c + 58 + j * 40 + i * 14, ln, col if i == 0 else MUTED, 9.5, weight="bold" if i == 0 else "normal")
N(1014, c + 186, "T_{k} = (1−p) + p/k", DARK, 10, weight="bold")
N(1014, c + 202, "      + c·(k−1)", DARK, 10, weight="bold")
N(620, c + 236, "p = 可并行比例，c = 每多一人付的同步成本；巡检曲线贴着理想线，工单在 k≈3 见顶，修 bug 一拆就跌到盈亏线下", MUTED, 10)

# c. 为什么：上下文隔离 + 跨分片
ry = c + 268
sep(ry - 14)
H(60, ry + 4, "c. 子 Agent = 上下文隔离：Scout 在自己的上下文读完，只把结论交回")
f.rect(60, ry + 20, 470, 22, "#DCEBFA", BLUE, 1, 3)
N(295, ry + 35, "Scout 上下文：翻 30 个文件 = 40,000 tok（--tools read，只读）", INK, 10, "middle")
f.rect(60, ry + 70, 150, 22, "#F6F7F9", GRAY, 1, 3)
N(135, ry + 85, "主上下文", INK, 10, "middle")
f.rect(212, ry + 70, 14, 22, "#DFF3E4", GREEN, 1.4, 3)
f.curve(470, ry + 44, 220, ry + 70, -24, GREEN, 1.4)
N(236, ry + 86, "只多 200 字结论 / Artifact 路径", GREEN, 10.5, weight="bold")
N(60, ry + 116, "账本：子会话 token 记在子会话上，只看主会话 usage 会严重低估 → run.sub_usage 并账", ORANGE, 10.5, weight="bold")
N(60, ry + 134, "代价：看不到主方信息、结论丢细节；2 步能干完的活别派；两个可写子 Agent 不共享 cwd", MUTED, 10.5)
DX = 580
vsep(DX - 20, ry - 4, ry + 150)
H(DX, ry + 4, "找重复：跨分片的一对没人看得到")
dup = {4, 17}
for s_ in range(4):
    yy = ry + 22 + s_ * 28
    N(DX + 50, yy + 13, f"worker {s_ + 1}", MUTED, 10, "end")
    for j in range(6):
        i = s_ * 6 + j
        f.rect(DX + 58 + j * 22, yy, 18, 18, "#FDE2E1" if i in dup else "#DCEBFA", RED if i in dup else BLUE, 1.4 if i in dup else 0.8, 3)
        N(DX + 67 + j * 22, yy + 13, f"{i + 1}", INK, 8.5, "middle")
f.curve(DX + 67 + 4 * 22 + 9, ry + 31, DX + 67 + 5 * 22 + 9, ry + 22 + 2 * 28 + 9, -30, RED, 1.3)
N(DX + 196, ry + 50, "#5 ≈ #18", RED, 10.5, weight="bold")
N(DX + 196, ry + 66, "分在两人手里", RED, 10)
N(DX, ry + 140, "分类可并行；找重复要看全部 → 协调者摘要补回", ORANGE, 10, weight="bold")
EX = 870
vsep(EX - 18, ry - 4, ry + 150)
H(EX, ry + 4, "d. 协调方式决定放大倍数")
for k, (nm, v, col, lab) in enumerate([("普通对话", 1, GRAY, "1×"), ("单 Agent", 4, BLUE, "约 4× tok"),
                                       ("多 Agent 研究", 15, RED, "约 15× tok"),
                                       ("中心化团队", 4, GREEN, "错误 ×4"), ("无协调者团队", 17, RED, "错误 ×17")]):
    yy = ry + 20 + k * 22 + (8 if k >= 3 else 0)
    N(EX + 76, yy + 12, nm, INK, 10, "end")
    f.rect(EX + 82, yy + 2, v * 6.5, 13, col, "none", 0, 2, op=0.8)
    N(EX + 88 + v * 6.5, yy + 13, lab, col, 10, weight="bold")
N(EX, ry + 148, "上 3 行 Anthropic；下 2 行 Google 180 种配置", MUTED, 9.5)
improvements(c + 438, "e. 之后的改进（每条对着前一种做法的一个弱点）", [
    ("2024 先单 Agent 基线", "默认就拆 → 先测单 Agent + 好工具；修日期 bug 三 Agent 光同步就 15,000 tok、慢 3 倍", "2,000 tok / 30 s 就够", RED),
    ("2025 量化扩展规律", "凭经验选型 → 按任务可分解性预测架构；顺序依赖规划任务所有多 Agent 都更差", "180 种配置实测", BLUE),
    ("2025 代码写死 workflow", "模型临场拆分会漏项 → 程序决定扇出（dsh workflow），subagent_fork 隔离最差", "扇出不再漏项", PURPLE),
    ("2025 分片 + 协调者", "纯分片丢跨分片信息 → 协调者汇总摘要补全；Send 并发写同名字段要声明 reducer", "跨分片重复找回", ORANGE),
    ("2026 worktree + 只读侦察", "两个可写子 Agent 共享 cwd 会冲突 → 每写手独立 worktree、侦察只读", "多只读 + 单可写", GREEN)])
y = y0 + H2 + 20

# ================= ③ 三种组织 =================
H3 = 745
y0 = y
c = f.section(y, H3, "③ 三种组织：Supervisor 控制权回 Lead；Swarm 跟着对话走、交接关系 O(n²)；工单板按依赖派",
              "AG.10.3 · AG.10.4 · AG.10.5")
H(60, c + 8, "a. 同一位用户“账单扣了两次 + App 闪退”，三种组织怎么接")
H(60, c + 32, "Supervisor（orchestrator-worker）", BLUE, 11.5)
node(210, c + 66, "Lead：拆 · 派 · 汇总", BLUE, 170)
N(300, c + 70, "✗ read_file", RED, 10, weight="bold")
for k, nm in enumerate(["billing 专家", "技术专家"]):
    cx = 130 + k * 160
    node(cx, c + 150, nm, GREEN, 104, fill="#DFF3E4")
    f.arrow(190 + (k - 0.5) * 40, c + 80, cx, c + 136, BLUE, 1.1)
    f.arrow(cx + 16, c + 136, 206 + (k - 0.5) * 40, c + 80, GREEN, 1.1)
N(96, c + 110, "隔离子任务", BLUE, 9.5, "middle")
N(330, c + 112, "Schema 汇报", GREEN, 9.5, "middle", "bold")
N(60, c + 188, "子方只看自己的子任务；汇报回 Lead", MUTED, 10)
N(60, c + 206, "覆盖检查：{退款, 闪退} − 已派 = ∅ ✓", ORANGE, 10, weight="bold")
N(60, c + 224, "给 Lead read_file → 自己读完一切，退化成更贵的单 Agent", RED, 10)
SX = 420
vsep(SX - 18, c + 24, c + 236)
H(SX, c + 32, "Swarm / Handoff（无中心）", PURPLE, 11.5)
node(SX + 60, c + 66, "triage", PURPLE)
node(SX + 60, c + 150, "技术", PURPLE)
node(SX + 230, c + 150, "billing", PURPLE)
f.arrow(SX + 60, c + 80, SX + 60, c + 136, PURPLE, 1.2)
for k in range(3):
    yy = c + 142 + k * 8 - 8
    if k % 2 == 0:
        f.arrow(SX + 82, yy, SX + 200, yy, RED, 1.0)
    else:
        f.arrow(SX + 200, yy, SX + 82, yy, RED, 1.0)
N(SX + 145, c + 118, "职责写糊 → 互相转接 1→2→3", RED, 10, "middle", "bold")
f.arrow(SX + 230, c + 164, SX + 230, c + 186, RED, 1.2)
node(SX + 230, c + 198, "handoff_count = 3 → 转人工", RED, 196, 22)
N(SX, c + 226, "子方看完整共享历史、不回来；下一轮从 active_agent 开始", MUTED, 10)
# 工单板调度模拟
BX = 790
vsep(BX - 18, c + 24, c + 236)
H(BX, c + 32, "工单板：6 个有依赖的函数、cap = 2（调度模拟）", DARK, 11.5)
deps = {"f1": [], "f2": [], "f3": ["f1"], "f4": ["f2"], "f5": ["f3", "f4"], "f6": ["f5"]}
state = {k: "todo" for k in deps}
tries = {k: 0 for k in deps}
sched = []
while any(v == "todo" for v in state.values()):
    ready = [k for k in deps if state[k] == "todo" and all(state[d] == "done" for d in deps[k])][:2]
    if not ready:
        break
    step = []
    for k in ready:
        tries[k] += 1
        if k == "f5":
            state[k] = "failed" if tries[k] >= 3 else "todo"
            step.append((k, f"✗ 第 {tries[k]} 次", RED))
        else:
            state[k] = "done"
            step.append((k, "done", GREEN))
    for k in deps:
        if state[k] == "todo" and any(state[d] in ("failed", "blocked") for d in deps[k]):
            state[k] = "blocked"
    sched.append(step)
GW = 58
for j, step in enumerate(sched):
    gx = BX + 48 + j * GW
    N(gx + GW / 2 - 4, c + 56, f"超步 {j + 1}", MUTED, 9.5, "middle")
    for s in range(2):
        f.rect(gx, c + 64 + s * 40, GW - 8, 34, "#F6F7F9", "#E3E6EB", 0.8, 4)
    for s, (k, lab, col) in enumerate(step):
        f.rect(gx, c + 64 + s * 40, GW - 8, 34, "#fff", col, 1.5, 4)
        N(gx + (GW - 8) / 2, c + 78 + s * 40, k, col, 10.5, "middle", "bold")
        N(gx + (GW - 8) / 2, c + 92 + s * 40, lab, col, 9, "middle")
for s in range(2):
    N(BX + 40, c + 86 + s * 40, f"槽 {s + 1}", MUTED, 9.5, "end")
node(BX + 48 + len(sched) * GW + 14, c + 84, "f6", GRAY, 36, 30)
N(BX + 48 + len(sched) * GW + 14, c + 116, "blocked", GRAY, 9.5, "middle", "bold")
N(BX, c + 162, "f3 等 f1、f4 等 f2、f5 等 f3+f4：依赖满足才派", INK, 10)
N(BX, c + 180, "f5 约束写不出 → 3 次不过转 failed → f6 由调度器改 blocked", RED, 10, weight="bold")
N(BX, c + 198, "done 由验收门改；worker 只回自己那张的增量", INK, 10)
N(BX, c + 216, "每超步一张 checkpoint：崩溃续办，已 done 不重做", GREEN, 10, weight="bold")

# b. 同一坐标系：边数 vs n；上下文 vs 轮数
ry = c + 262
sep(ry - 14)
H(60, ry + 4, "b. 专员数 n 增加时要维护的交接关系（算得）")
QX0, QX1, QY0, QY1 = 100, 520, ry + 24, ry + 180
nn = np.arange(2, 11)
lines_ = [("Swarm：任意两人可交接 n(n−1)/2", nn * (nn - 1) / 2, PURPLE), ("Supervisor：Lead ↔ 每人 n", nn * 1.0, BLUE),
          ("工单板：每人只 ↔ 看板 n", nn * 1.0 + 0.0, DARK)]
qy = lambda v: QY1 - v / 45 * (QY1 - QY0)  # noqa: E731
qx = lambda n: QX0 + (n - 2) / 8 * (QX1 - QX0)  # noqa: E731
f.rect(qx(5), QY0, qx(6) - qx(5), QY1 - QY0, "#FDEBD3", "none", 0, 0, op=0.7)
N(qx(5.5), QY0 + 12, "5–6 人", DARK, 9.5, "middle", "bold")
for v in [0, 15, 30, 45]:
    f.line(QX0, qy(v), QX1, qy(v), "#EEF0F3", 0.8)
    N(QX0 - 6, qy(v) + 4, f"{v}", MUTED, 9.5, "end")
for n in nn:
    N(qx(n), QY1 + 14, f"{n}", MUTED, 9.5, "middle")
N(QX1 + 8, QY1 + 14, "= n", MUTED, 9.5)
for j, (nm, arr, col) in enumerate(lines_[:2]):
    poly([(qx(n), qy(v)) for n, v in zip(nn, arr)], col, 2.2, j == 1)
N(qx(8.7), qy(38), "Swarm n(n−1)/2：10 人 45 对", PURPLE, 10, "end", "bold")
N(qx(10) - 4, qy(10) - 8, "Supervisor / 工单板：n", BLUE, 10, "end", "bold")
N(60, ry + 222, "超过 5–6 个专员，Swarm 交接关系 ≥ 15 对、职责更易写糊 → 改回分层 Supervisor", ORANGE, 10.5, weight="bold")
CX0 = 640
vsep(CX0 - 30, ry - 4, ry + 230)
H(CX0, ry + 4, "接手者要读的上下文 vs 对话轮数（示意：每轮 400 tok，子任务 300 tok）")
RX0, RX1, RY0, RY1 = 690, 960, ry + 24, ry + 180
tt = np.arange(1, 11)
ctx = [("Swarm 传完整历史", 400 * tt, PURPLE, False), ("Swarm + 交接前摘要 / 结构化槽位", np.full(10, 600.0), GREEN, False),
       ("Supervisor 子方只看子任务", np.full(10, 300.0), BLUE, True)]
cy_ = lambda v: RY1 - v / 4000 * (RY1 - RY0)  # noqa: E731
cx_ = lambda t: RX0 + (t - 1) / 9 * (RX1 - RX0)  # noqa: E731
for v in [0, 1000, 2000, 3000, 4000]:
    f.line(RX0, cy_(v), RX1, cy_(v), "#EEF0F3", 0.8)
    N(RX0 - 6, cy_(v) + 4, f"{v:,}", MUTED, 9.5, "end")
for t in tt:
    N(cx_(t), RY1 + 14, f"{t}", MUTED, 9.5, "middle")
N(RX1 + 8, RY1 + 14, "轮", MUTED, 9.5)
for nm, arr, col, dash in ctx:
    poly([(cx_(t), cy_(v)) for t, v in zip(tt, arr)], col, 2.2, dash)
for j, (lab, sub, col) in enumerate([("Swarm 传完整历史", "每轮 +400，线性涨", PURPLE), ("Swarm + 交接前摘要", "只传结构化槽位 ≈ 600", GREEN),
                                     ("Supervisor 子方", "只看子任务 ≈ 300", BLUE)]):
    f.rect(990, ry + 40 + j * 44, 14, 4, col, "none", 0, 1)
    N(1010, ry + 46 + j * 44, lab, col, 10, weight="bold")
    N(1010, ry + 61 + j * 44, sub, MUTED, 9.5)
N(CX0, ry + 222, "Swarm 的好处（不丢上下文）就是它的代价：长会话交接前要压缩", MUTED, 10.5)
improvements(c + 510, "c. 之后的改进", [
    ("2023 中心化编排", "对话式群聊谁也不管谁 → Lead 拆解派工；minishop 上质量持平、token 约 2×", "Lead 不碰源码", BLUE),
    ("2024 结构化 Schema", "子方自由文本汇报，汇总丢字段 / 重复计数 → response_format 强制格式", "汇总可校验", GREEN),
    ("2025 差集覆盖校验", "信任 Lead 的拆解会漏 → 目标工单集 − 已派集，确定性查漏", "拆漏立刻补派", ORANGE),
    ("2025 handoff 计数降级", "只靠 recursion_limit=12 硬抛异常 → 超 3 次转人工 + 兜底话术 + 工单号", "不把栈抛给前端", PURPLE),
    ("2025 返工硬上限", "无限返工 → 3 次不过转 failed、下游 blocked；扣款类工单带幂等键", "崩溃续办不重做", DARK)])
y = y0 + H3 + 20

# ================= ④ 裁决 =================
H4 = 680
y0 = y
c = f.section(y, H4, "④ 谁说了算：测试在先、独立评审补盲；投票要多数人看见 bug 才拦得住，证据聚合 1 个目击者就够",
              "AG.10.6 · AG.10.7 · AG.10.9")
H(60, c + 8, "a. 验收流水线（6 个带隐藏测试的函数）")
f.chain(60, c + 22, ["generate", "test_gate 隐藏测试", "review 记意见", "人批"], GREEN, 12, 10)
f.curve(191, c + 46, 92, c + 46, -12, RED, 1.2)
N(60, c + 76, "测试失败 → 具体断言回给生成者，最多 3 次", RED, 10.5, weight="bold")
N(60, c + 94, "3 次不过 → 多半约束写不出（如“函数体 ≤ 4 行”写中文数字转换）", MUTED, 10)
N(60, c + 112, "review 只在测试通过后做、只记意见不推翻测试", MUTED, 10)
N(60, c + 130, "builder 禁改 tests/ 与 CI；改评估器本身要人批", DARK, 10.5, weight="bold")
# b. 错放 / 错杀平面
PX0, PX1, PY0, PY1 = 470, 740, c + 30, c + 186
vsep(420, c + 4, c + 236)
H(440, c + 8, "b. 同一批提交：各裁决方式落在“错杀 × 错放”平面（示意）")
ex = lambda v: PX0 + v / 0.4 * (PX1 - PX0)  # noqa: E731
ey = lambda v: PY1 - v / 0.45 * (PY1 - PY0)  # noqa: E731
f.line(PX0, PY1, PX1, PY1, GRAY)
f.line(PX0, PY0, PX0, PY1, GRAY)
for v in [0, 0.1, 0.2, 0.3, 0.4]:
    N(ex(v), PY1 + 13, f"{v * 100:.0f}%", MUTED, 9, "middle")
for v in [0, 0.2, 0.4]:
    N(PX0 - 4, ey(v) + 4, f"{v * 100:.0f}%", MUTED, 9, "end")
N(PX1, PY1 + 27, "错杀率（好的被拒）", MUTED, 9.5, "end")
N(PX0 - 4, PY0 - 6, "错放率", RED, 9.5, "end", "bold")
pts = [("生成者自评", 0.03, 0.40, RED), ("独立评审·宽", 0.08, 0.22, ORANGE), ("独立评审·严", 0.26, 0.09, ORANGE),
       ("确定性测试", 0.02, 0.16, BLUE), ("测试 + 评审补盲", 0.05, 0.06, GREEN)]
for nm, a, b, col in pts:
    f.dot(ex(a), ey(b), 5, col, col)
    N(ex(a) + 8, ey(b) + 4, nm, col, 10, weight="bold")
f.arrow(ex(0.08) + 6, ey(0.22) + 5, ex(0.26) - 6, ey(0.09) - 5, ORANGE, 1.1)
N(ex(0.19), ey(0.17) - 4, "设严：错放↓ 错杀↑", ORANGE, 9.5, weight="bold")
N(PX0, c + 236, "关键指标是错放率：测试只覆盖写了的用例 → 评审补盲区", DARK, 10, weight="bold")
# c. 投票 vs 证据聚合（算得）
VX = 790
vsep(770, c + 4, c + 236)
H(VX, c + 8, "c. 3 个审查员各看一片：拦下高危 SQL 的概率（算得）")
q = 0.9
ms = [1, 2, 3]
maj = [sum(math.comb(m, j) * q ** j * (1 - q) ** (m - j) for j in range(2, m + 1)) for m in ms]
evi = [1 - (1 - q) ** m for m in ms]
BY0, BH = c + 40, 130
for j, m in enumerate(ms):
    gx = VX + 30 + j * 110
    for i, (v, col) in enumerate([(maj[j], RED), (evi[j], GREEN)]):
        hb = BH * v
        f.rect(gx + i * 36, BY0 + BH - hb, 30, max(hb, 1), col, "none", 0, 2, op=0.85)
        N(gx + i * 36 + 15, BY0 + BH - hb - 4, f"{v * 100:.0f}%", col, 9.5, "middle", "bold")
    N(gx + 33, BY0 + BH + 14, f"{m} 人看见 bug", MUTED, 9.5, "middle")
f.line(VX + 20, BY0 + BH, VX + 350, BY0 + BH, GRAY)
f.rect(VX + 30, c + 206, 12, 10, RED, "none", 0, 2)
N(VX + 46, c + 215, "多数投票（≥2 票 fail）", RED, 10, weight="bold")
f.rect(VX + 196, c + 206, 12, 10, GREEN, "none", 0, 2)
N(VX + 212, c + 215, "证据 + Meta-Judge", GREEN, 10, weight="bold")
N(VX, c + 236, "看见的人各 90% 能指出（示意）；1 人看见时投票 2:1 放行、conf 0.95", RED, 10, weight="bold")

# d. 群体思维 + 重组
ry = c + 268
sep(ry - 14)
H(60, ry + 4, "d. 同模型越互看错得越齐（MathArena 8 Agent）")
for k, (nm, a, b, col) in enumerate([("成对一致答对", 28, 44, GREEN), ("成对一致答错", 11, 33, RED)]):
    yy = ry + 22 + k * 46
    N(152, yy + 12, nm, col, 10.5, "end", "bold")
    f.rect(160, yy, a * 4, 14, col, "none", 0, 2, op=0.35)
    N(164 + a * 4, yy + 11, f"{a}% 少互看", col, 9.5)
    f.rect(160, yy + 17, b * 4, 14, col, "none", 0, 2, op=0.85)
    N(164 + b * 4, yy + 28, f"{b}% 多互看" + ("（3×）" if k else ""), col, 9.5, weight="bold")
N(60, ry + 126, "创意故事：互看评分 +5%、点子多样性 −12.5%", MUTED, 10)
N(60, ry + 144, "同一批模型只换组织方式：35% ↔ 78%（ASRI · AMS）", PURPLE, 10.5, weight="bold")
GX = 460
vsep(GX - 20, ry - 4, ry + 160)
H(GX, ry + 4, "按阶段重组：每阶段谁能看见谁（ArXivMath 难题 35% → 78%）")
phases = [("Explore", "独立并行 · 不看草稿", "iso"), ("Prove", "小组耦合 · 只公布结论", "grp"),
          ("Judge", "未参与者重跑检查", "judge"), ("Backtrack", "被拒 → 从 Archive 抽分支", "arch")]
for j, (nm, sub, kind) in enumerate(phases):
    px = GX + j * 172
    f.rect(px, ry + 18, 160, 100, "#FAFAFB", "#E3E6EB", 0.8, 6)
    H(px + 8, ry + 34, nm, PURPLE, 11)
    pos4 = [(px + 30, ry + 58), (px + 70, ry + 58), (px + 30, ry + 96), (px + 70, ry + 96)]
    if kind == "grp":
        for a_, b_ in [(0, 1), (0, 2), (1, 3), (2, 3), (0, 3), (1, 2)]:
            f.line(*pos4[a_], *pos4[b_], PURPLE, 1)
    for i, (ax_, ay_) in enumerate(pos4):
        col = GRAY if kind in ("judge", "arch") else PURPLE
        f.dot(ax_, ay_, 8, "#fff", col, 1.4)
    if kind == "iso":
        for ax_, ay_ in pos4:
            f.ellipse(ax_, ay_, 14, 14, "none", "#C3C9D3", 0.8, True)
    if kind == "judge":
        f.dot(px + 128, ry + 77, 9, "#DFF3E4", GREEN, 1.6)
        f.arrow(px + 88, ry + 77, px + 116, ry + 77, GREEN, 1.2)
    if kind == "arch":
        f.rect(px + 104, ry + 56, 42, 46, "#ECE6FA", PURPLE, 1, 3)
        N(px + 125, ry + 82, "Archive", PURPLE, 8.5, "middle", "bold")
        f.curve(px + 104, ry + 70, px + 80, ry + 58, -10, PURPLE, 1.1)
    N(px + 80, ry + 134, sub, INK, 9.5, "middle")
N(GX, ry + 156, "权变：修 bug 扁平迭代 常规 100% / 边界 0%；Design→Build→Test 流水线两类都 67%", DARK, 10, weight="bold")
improvements(c + 456, "e. 之后的改进", [
    ("2023 LLM-as-judge 校准", "判官本身有偏 → 统计判官与金标准一致率、错放率", "先量判官再用", BLUE),
    ("2025 自评 → 独立评审", "生成者已说服过自己一次，偏宽 → 换会话 / 换模型、只看规格 + 代码", "错放 ↓（设严时错杀 ↑）", ORANGE),
    ("2025 确定性测试在先", "模型评审抓不到运行时错 → 测试门禁优先，评审只补盲区", "两种模型裁决都不如真跑", GREEN),
    ("2026 探索期隔离 + 分阶段重组", "全程互看意见坍缩 → Explore/Prove/Judge/Backtrack + 魔鬼代言人", "35% → 78%", PURPLE),
    ("2026 投票 → 证据聚合", "2:1 放行 SQL 漏洞 → 交文件 / 代码行 / 反例，Meta-Judge 集中裁决", "1 人看见即拦（算得 90%）", RED)])
y = y0 + H4 + 20

# ================= ⑤ 观测与归因 =================
H5 = 510
y0 = y
c = f.section(y, H5, "⑤ 先定位再开药：span 树 + 分角色账本，MAST 归因、症状分桶；能从分叉点重放就不从头跑",
              "AG.10.8 · AG.11.1 · AG.11.2 · AG.11.4 · AG.10.9")
H(60, c + 8, "a. 一次失败的 span 树（示意）")
spans = [(0, 0, 330, "agent: Lead", BLUE), (1, 8, 80, "generation", GRAY), (1, 94, 140, "handoff → builder", PURPLE),
         (2, 100, 50, "edit", GRAY), (2, 156, 78, "guardrail ✗", RED), (1, 240, 82, "pytest", GRAY)]
for lvl, a, w, nm, col in spans:
    f.rect(70 + a, c + 24 + lvl * 26, w, 20, "#fff", col, 1.4, 3)
    N(74 + a, c + 38 + lvl * 26, nm, col, 9.5, weight="bold")
N(60, c + 120, "OTel GenAI 语义约定透传 trace_id；PII / 密钥脱敏", MUTED, 10)
H(60, c + 146, "账本：只看主会话 usage 会严重低估", INK, 11.5)
f.rect(60, c + 156, 60, 16, BLUE, "none", 0, 2, op=0.8)
N(126, c + 168, "主会话", BLUE, 10)
f.rect(60, c + 178, 60, 16, BLUE, "none", 0, 2, op=0.8)
f.rect(120, c + 178, 200, 16, ORANGE, "none", 0, 2, op=0.8)
N(326, c + 190, "+ sub_usage", ORANGE, 10, weight="bold")
N(60, c + 212, "命中 / 未命中 / 输出 × 每个 Agent 分拆；看 P95 成本", MUTED, 10)
N(60, c + 230, "通过率 60%→70% 但花费翻倍，未必值得晋升", RED, 10, weight="bold")
N(60, c + 256, "会话库：日志 zstd JSONL → FTS5 派生索引", INK, 10.5, weight="bold")
N(60, c + 274, "用户反馈另存为事件，绝不进模型历史", GREEN, 10.5, weight="bold")
N(60, c + 292, "写归因脚本前先亲手看 5–10 条 trace", MUTED, 10)
MX = 420
vsep(MX - 18, c + 4, c + 400)
H(MX, c + 8, "b. MAST 14 类 → 3 大类（三支写坏的团队）")
cats = [("规格 / 设计", ["FM-1.2 违反角色", "FM-1.3 步骤重复", "FM-1.4 丢历史"], BLUE),
        ("Agent 间不一致", ["FM-2.4 信息隐瞒"], PURPLE),
        ("验证与终止", ["FM-3.1 过早终止", "FM-3.2 无验证", "FM-3.3 验证错误"], RED)]
for k, (nm, codes, col) in enumerate(cats):
    cx = MX + k * 118
    f.rect(cx, c + 22, 110, 92, "#fff", col, 1.4, 6)
    N(cx + 55, c + 38, nm, col, 10.5, "middle", "bold")
    for j, cd in enumerate(codes):
        N(cx + 6, c + 58 + j * 18, cd, INK, 9.5)
for tx, ty, team, col in [(MX, 132, "踢皮球转接 → 1.2→1.3", BLUE), (MX + 118, 132, "交接丢信息 → 1.4 / 2.4", PURPLE),
                          (MX + 236, 132, "橡皮图章 → 3.2 / 3.3", RED), (MX + 236, 148, "急着收工 → 3.1", RED)]:
    N(tx, c + ty, team, col, 9.5, weight="bold")
N(MX, c + 168, "↑ 只对失败 / 超时 / 高成本 / 点踩轨迹抽样归因", MUTED, 10)
H(MX, c + 198, "c. 同一个“count-words 失败”，四种病四种药")
dis = [("pytest 不存在没人提示", "工具说明 / 环境", BLUE), ("没读 CONTRIBUTING.md", "AGENTS.md / Skill", GREEN),
       ("第 12 步压缩后忘了禁令", "常驻规则或钩子", PURPLE), ("读全了仍写错算法", "不改 harness：拆任务/换模型", RED)]
for k, (sym, fix, col) in enumerate(dis):
    yy = c + 212 + k * 26
    f.rect(MX, yy, 150, 20, "#fff", col, 1.2, 3)
    N(MX + 75, yy + 14, sym, INK, 9.5, "middle")
    f.arrow(MX + 154, yy + 10, MX + 184, yy + 10, col, 1.1)
    N(MX + 188, yy + 14, fix, col, 10, weight="bold")
N(MX, c + 330, "一律改 prompt = 四分之三开错药", RED, 10.5, weight="bold")
N(MX, c + 348, "诊断者 ≠ 被评 Agent；人工抽查准确率 <80% 不自动改", DARK, 10.5, weight="bold")
N(MX, c + 366, "HarnessFix：先诊断再定向修 +6.3%–18.4%（论文自报）", MUTED, 10)
FX = 800
vsep(FX - 18, c + 4, c + 400)
H(FX, c + 8, "d. 时光回溯：从 plan 分叉，只重跑后两步")
for k, (lab, col) in enumerate([("plan", ORANGE), ("implement", GRAY), ("verify", GRAY)]):
    node(FX + 45 + k * 110, c + 46, lab, col, 90, 24, size=10)
    if k:
        f.arrow(FX + k * 110 - 10, c + 46, FX + k * 110, c + 46, GRAY, 1.1)
N(FX, c + 76, "Original：plan 写错“先加税再打折”", RED, 10, weight="bold")
f.curve(FX + 45, c + 60, FX + 45, c + 112, -26, PURPLE, 1.3)
for k, (lab, col) in enumerate([("plan′", GREEN), ("implement", GREEN), ("verify", GREEN)]):
    node(FX + 45 + k * 110, c + 124, lab, col, 90, 24, "#DFF3E4", 10)
    if k:
        f.arrow(FX + k * 110 - 10, c + 124, FX + k * 110, c + 124, GREEN, 1.1)
N(FX + 80, c + 102, "update_state(as_node=\"plan\")", PURPLE, 9.5)
N(FX, c + 156, "共享前缀，Original 与 Revised 严格对照", MUTED, 10)
H(FX, c + 186, "Shepherd（论文自报）", INK, 11.5)
for k, (nm, a, b) in enumerate([("CooperBench 结对编程", 28.8, 54.7), ("Terminal-Bench 2.0 墙钟", 100, 42)]):
    yy = c + 200 + k * 40
    N(FX, yy + 12, nm, INK, 10)
    f.rect(FX + 150, yy + 2, a * 1.2, 12, GRAY, "none", 0, 2, op=0.6)
    f.rect(FX + 150, yy + 16, b * 1.2, 12, GREEN, "none", 0, 2, op=0.85)
    N(FX + 156 + a * 1.2, yy + 12, f"{a:g}%" if k == 0 else "从头跑 100%", MUTED, 9.5)
    N(FX + 156 + b * 1.2, yy + 26, f"{b:g}%" if k == 0 else "分叉重放 −58%", GREEN, 9.5, weight="bold")
N(FX, c + 296, "反事实回放超 MetaHarness +12.8%；回退比 docker commit 快 5 倍", GREEN, 10, weight="bold")
N(FX, c + 314, "rollout 分叉做信用分配：GRPO 收益翻倍", MUTED, 10)
N(FX, c + 332, "回滚要连同 worktree 与沙箱进程", MUTED, 10)
N(FX, c + 350, "Kill Switch / 预算熔断归独立控制平面", MUTED, 10)
N(60, c + 412, "改进线：事后看日志 → 结构化 span（2024）→ MAST 失败分类学（2025）→ 分叉重放修复（2026）", DARK, 10.5, weight="bold")
N(60, c + 432, "日志 → 可检索会话库 + 反馈离线消费；总 token → 分项分角色账本 → P95 告警", DARK, 10.5, weight="bold")
y = y0 + H5 + 20

# ================= ⑥ 尺子 =================
H6 = 662
y0 = y
c = f.section(y, H6, "⑥ 尺子：5 题 3/5→4/5 落在 ±43pp 噪声带里；从一堆改动里挑“最好的”，训练集上的提升大半是运气",
              "AG.11.3 · AG.11.5")
H(60, c + 8, "a. p₀ = 60% 时 95% 置信带（半宽 = 1.96√(p(1−p)/n)，算得）")
AX, AW = 120, 300
ax = lambda v: AX + AW * v  # noqa: E731
for k, n in enumerate([5, 20, 100]):
    hw = 1.96 * math.sqrt(0.24 / n)
    yy = c + 44 + k * 34
    N(AX - 8, yy + 4, f"n = {n}", INK, 10.5, "end", "bold")
    f.rect(ax(max(0, 0.6 - hw)), yy - 7, ax(min(1, 0.6 + hw)) - ax(max(0, 0.6 - hw)), 14, "#ECE6FA", PURPLE, 1, 3)
    f.dot(ax(0.6), yy, 3.5, PURPLE, PURPLE)
    N(ax(min(1, 0.6 + hw)) + 6, yy + 4, f"±{hw * 100:.1f}pp", PURPLE, 10, weight="bold")
for v in (0, 0.2, 0.4, 0.6, 0.8, 1.0):
    f.line(ax(v), c + 150, ax(v), c + 156, GRAY)
    N(ax(v), c + 168, f"{v * 100:.0f}%", MUTED, 9.5, "middle")
f.line(AX, c + 153, AX + AW, c + 153, GRAY)
f.line(ax(0.8), c + 34, ax(0.8), c + 150, RED, 1.2, dash=True)
N(ax(0.8) + 4, c + 30, "4/5 = 80%", RED, 10, weight="bold")
N(60, c + 194, "改一句提示 +20pp，旧配置原样重跑也会从 3/5 晃到 4/5", RED, 10.5, weight="bold")
N(60, c + 212, "每题跑 3 遍量噪声线（最高 − 最低，约 15 次一块多钱）", INK, 10.5)
N(60, c + 230, "3 次里有过有不过的不稳定题最易制造假提升", MUTED, 10)

# b. 赢家诅咒模拟
rng = np.random.default_rng(7)
T, K, NTR = 4000, 10, 15
true_d = np.clip(rng.normal(0, 0.03, (T, K)), -0.2, 0.2)
base = rng.binomial(NTR, 0.6, T) / NTR
obs = rng.binomial(NTR, 0.6 + true_d) / NTR - base[:, None]
sel = obs.argmax(1)
o_sel, t_sel = obs[np.arange(T), sel] * 100, true_d[np.arange(T), sel] * 100
WX = 500
vsep(WX - 20, c + 4, c + 240)
H(WX, c + 8, "b. 10 个改写、训练集 5 题 × 3 遍，挑训练集最好的那个：它的提升分布（模拟）")
GX0, GX1, GY0, GY1 = WX + 20, WX + 420, c + 30, c + 170
bins = (np.arange(-3, 11) - 0.5) * 100 / 15
h1, _ = np.histogram(o_sel, bins)
h2, _ = np.histogram(t_sel, bins)
hm = max(h1.max(), h2.max())
gx = lambda v: GX0 + (v - bins[0]) / (bins[-1] - bins[0]) * (GX1 - GX0)  # noqa: E731
bw = (GX1 - GX0) / (len(bins) - 1)
for i in range(len(bins) - 1):
    hb = (GY1 - GY0) * h1[i] / hm
    f.rect(gx(bins[i]) + 1, GY1 - hb, bw - 2, max(hb, 0.5), ORANGE, "none", 0, 1, op=0.55)
    hb2 = (GY1 - GY0) * h2[i] / hm
    f.rect(gx(bins[i]) + bw * 0.3, GY1 - hb2, bw * 0.4, max(hb2, 0.5), GREEN, "none", 0, 1, op=0.9)
f.line(GX0, GY1, GX1, GY1, GRAY)
for v in [-20, 0, 20, 40, 60]:
    N(gx(v), GY1 + 14, f"{v:+d}pp" if v else "0", MUTED, 9.5, "middle")
f.line(gx(0), GY0, gx(0), GY1, INK, 0.8, dash=True)
mo, mt = o_sel.mean(), t_sel.mean()
f.line(gx(mo), GY0 - 4, gx(mo), GY1, ORANGE, 1.6)
f.line(gx(mt), GY0 + 20, gx(mt), GY1, GREEN, 1.6)
N(WX, c + 206, "真实效应 ~ N(0, 3pp)（示意）；15 次运行一格 6.7pp；挑最大值就把运气选了进来", MUTED, 10)
N(WX, c + 224, "ASRI 实测：只有 22% 保住 >1 SE 优势，71% 在噪声区，7% 更差", RED, 10.5, weight="bold")
LX = WX + 440
f.rect(LX, c + 40, 12, 10, ORANGE, "none", 0, 2, op=0.55)
N(LX + 18, c + 49, "被选中者在训练集的提升", ORANGE, 10, weight="bold")
N(LX + 18, c + 65, f"均值 +{mo:.0f}pp（实线）", ORANGE, 10)
f.rect(LX, c + 84, 12, 10, GREEN, "none", 0, 2)
N(LX + 18, c + 93, "它的真实效应", GREEN, 10, weight="bold")
N(LX + 18, c + 109, f"均值 {mt:+.1f}pp（实线）", GREEN, 10)
N(LX, c + 140, f"差的 {mo - mt:.0f}pp 全是运气", RED, 10.5, weight="bold")
N(LX, c + 158, "留出集一复测就缩回去", RED, 10)

# c. 反事实
ry = c + 262
sep(ry - 14)
H(60, ry + 4, "c. 为什么普通复验也会被骗：收据里会员恰好都满 100 元")
CX = 60
for k, amt in enumerate([120, 150, 108, 200, 130]):
    cx = CX + k * 56
    f.rect(cx, ry + 20, 50, 40, "#DCEBFA", BLUE, 1, 4)
    N(cx + 25, ry + 36, "会员", BLUE, 9.5, "middle", "bold")
    N(cx + 25, ry + 52, f"{amt} 元", INK, 9.5, "middle")
N(CX + 290, ry + 36, "H1 按会员打折：5/5 ✓", ORANGE, 10.5, weight="bold")
N(CX + 290, ry + 54, "H2 按满百打折：5/5 ✓", ORANGE, 10.5, weight="bold")
N(CX, ry + 80, "再抽普通收据：仍是“会员且满 100” → 两个假说永远打平", MUTED, 10)
f.rect(CX, ry + 92, 50, 40, "#FDEBD3", RED, 1.6, 4)
N(CX + 25, ry + 108, "会员", RED, 9.5, "middle", "bold")
N(CX + 25, ry + 124, "40 元", RED, 9.5, "middle", "bold")
f.arrow(CX + 54, ry + 112, CX + 84, ry + 112, RED, 1.2)
N(CX + 90, ry + 108, "Test Agent 只翻转一个特征，查真值", RED, 10, weight="bold")
N(CX + 90, ry + 126, "→ 两个假说分家", GREEN, 10, weight="bold")
VX = 560
vsep(VX - 20, ry - 4, ry + 140)
H(VX, ry + 4, "d. 同一批错误改动，三种验收各漏掉多少")
for k, (nm, v, col, note) in enumerate([("只看训练集分数", 100, GRAY, "示意：全部放行"),
                                        ("普通抽样复验", 52.5, RED, "52.5%"), ("单特征反事实检验", 27.5, GREEN, "27.5%")]):
    yy = ry + 22 + k * 30
    N(VX + 120, yy + 13, nm, INK, 10.5, "end")
    f.rect(VX + 128, yy + 2, v * 3.2, 16, col, "none", 0, 2, op=0.8 if k else 0.35)
    N(VX + 134 + v * 3.2, yy + 14, note, col, 10.5, weight="bold")
N(VX, ry + 120, "门禁：留出集复测 >1 SE + 针对性反事实回归用例，双门禁", DARK, 10.5, weight="bold")
improvements(c + 432, "e. 之后的改进", [
    ("2025 重复跑 + 噪声线", "单次对比看不出采样波动 → 基线每题跑 3 遍，最高 − 最低 = 噪声线", "n=5 噪声 ±43pp 先摆出来", BLUE),
    ("2025 配对比较", "两组均值相减混进题目难度 → 同题 A/B 配对", "差值方差更小", BLUE),
    ("2026 留出集 + 同预算基线", "进化 harness 只报训练集分数 → 基线给同样预算、在留出集评", "防把训练集刷满", PURPLE),
    ("2025 留出集 >1 SE 复测", "小样本挑最优 = 赢家诅咒 → 独立留出集复测，优势要 >1 SE", "只有 22% 真保住", ORANGE),
    ("2026 反事实检验", "相关样本骗过复验 → 只翻转一个特征的用例区分假说", "漏检 52.5% → 27.5%", GREEN)])
y = y0 + H6 + 20

y = lineage_panel(f, y, "AG3", "⑦")
finish(f, y, "AG3", f"账本：24 张工单 k=3 token 3,000 → 4,800（+60%，算得）· 实测快 1.8× / 修 bug 三 Agent 慢 3 倍（15,000 vs 2,000 tok）· "
       f"Scout 40,000 tok → 回 200 字 · 错误放大 17× vs 4× · Swarm 10 人 45 对交接（算得）· 1 人看见 bug：投票 0% / 证据 {evi[0] * 100:.0f}%（q=0.9 示意）· "
       f"互看后一致答错 11%→33% · 重组 35%→78% · Shepherd 28.8%→54.7%、墙钟 −58% · n=5 噪声 ±43pp · "
       f"挑最优训练集 +{mo:.0f}pp vs 真实 {mt:+.1f}pp（模拟）· 真优势 22% · 反事实 52.5%→27.5% · 加速比曲线、错放平面、span 树为示意")

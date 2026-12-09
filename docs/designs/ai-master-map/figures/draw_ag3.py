"""AG3 多 Agent 与可观测：怎么分工协作、怎么评估归因。
数字照抄 map.json（AG.10–AG.11）；Map-Reduce 各 k 的 token 由材料反推（标“估算”），工单 DAG、span 树、账本比例为示意。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"
f, y = start("AG3", "贯穿例子：24 张客服工单（分类 + 找重复）交给 1 个或多个 Agent 做；再用 5 道题的尺子判断“改了一处”是不是真变好")
y = system_panel(f, y, "AG3")


def t(x, yy, s, size=11, anchor="start", weight="normal", color=INK):
    f.text(x, yy, s, size, anchor, weight, color)


def node(cx, cy, s, col, w=None, h=26, fill="#fff", size=10.5):
    w = w or text_width(s, size) + 18
    f.rect(cx - w / 2, cy - h / 2, w, h, fill, col, 1.4, 6)
    t(cx, cy + 4, s, size, "middle", "bold", col)
    return w


def sep(yy, x1=48, x2=1152):
    f.line(x1, yy, x2, yy, "#D5DAE1", 1, dash=True)


def vsep(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


# ================= ② 盈亏线 =================
y0 = y
y = f.section(y0, 480, "② 拆不拆先算账：固定提示 × 人数 + 合并开销，宽而浅才回本；子 Agent 真正的价值是替主 Agent 读完",
              "AG.10.1 · AG.10.2")
# 左：修 bug
t(52, y + 8, "顺序强依赖：修 200 行脚本的日期 bug", 12, "start", "bold")
for k, (nm, tok, sec, col) in enumerate([("单 Agent", 2000, 30, GREEN), ("产品+开发+测试", 15000, 90, RED)]):
    yy = y + 28 + k * 46
    t(140, yy + 13, nm, 10.5, "end", "bold", col)
    f.rect(148, yy, tok / 15000 * 200, 16, col, "none", 0, 2, op=0.8)
    t(152 + tok / 15000 * 200, yy + 13, f"{tok:,} tok", 10.5, "start", "bold", col)
    f.rect(148, yy + 19, sec / 90 * 200, 8, col, "none", 0, 2, op=0.35)
    t(152 + sec / 90 * 200, yy + 27, f"{sec} s", 9.5, "start", "normal", col)
t(52, y + 140, "→ 光互写文档同步就 15,000 tok、慢 3 倍", 10.5, "start", "bold", RED)
t(52, y + 160, "可并行（巡检 20 个微服务日志）才划算", 10.5, "start", "normal", GREEN)
# 中：Map-Reduce 堆叠
MX = 400
vsep(MX - 18, y + 4, y + 250)
t(MX, y + 8, "24 张工单 Map-Reduce：k 个 worker 的 token（估算）", 12, "start", "bold")
SC = 290 / 7300
for k, kk in enumerate([1, 2, 4, 8]):
    yy = y + 28 + k * 34
    t(MX + 30, yy + 15, f"k={kk}", 11, "end", "bold")
    x = MX + 38
    parts = [(500 * kk, "#F2B8B5", "规则"), (2500, "#BBD7F3", "工单"), (800 if kk > 1 else 0, "#FBD3A8", "合并")]
    for v, col, lab in parts:
        if v:
            f.rect(x, yy, v * SC, 20, col, "#fff", 0.8, 2)
            if v * SC > 30:
                t(x + v * SC / 2, yy + 14, lab, 9.5, "middle", "normal", INK)
            x += v * SC
    tot = 500 * kk + 2500 + (800 if kk > 1 else 0)
    t(x + 6, yy + 15, f"{tot:,}", 10.5, "start", "bold", RED if kk == 8 else INK)
t(MX, y + 176, "每个 worker 重读 ~500 tok 规则；合并 ~3 s、800 tok", 10.5, "start", "normal", MUTED)
t(MX, y + 196, "实测：往往只快 1.8×，总 token +60%", 10.5, "start", "bold", RED)
t(MX, y + 216, "k=8：每人 3 张，规则 500 > 工单 ~312（估算）", 10.5, "start", "bold", RED)
# 右：跨分片重复
RX = 800
vsep(RX - 18, y + 4, y + 250)
t(RX, y + 8, "找重复：跨分片的一对没人看得到", 12, "start", "bold")
dup = {4, 17}
for s_ in range(4):
    yy = y + 30 + s_ * 30
    t(RX + 50, yy + 13, f"worker {s_ + 1}", 10, "end", "normal", MUTED)
    for j in range(6):
        i = s_ * 6 + j
        f.rect(RX + 58 + j * 22, yy, 18, 18, "#FDE2E1" if i in dup else "#DCEBFA", RED if i in dup else BLUE, 1.4 if i in dup else 0.8, 3)
        t(RX + 67 + j * 22, yy + 13, f"{i + 1}", 8.5, "middle", "normal", INK)
x5, y5 = RX + 67 + 4 * 22, y + 39
x18, y18 = RX + 67 + 5 * 22, y + 30 + 2 * 30 + 9
f.curve(x5 + 9, y5, x18 + 9, y18, -30, RED, 1.3)
t(RX + 210, y + 70, "#5 ≈ #18", 10.5, "start", "bold", RED)
t(RX + 210, y + 88, "分在两人手里", 10.5, "start", "normal", RED)
t(RX, y + 170, "分类只看单张 → 可并行 ✓", 10.5, "start", "bold", GREEN)
t(RX, y + 190, "找重复要看全部 → 加协调者用摘要补回", 10.5, "start", "bold", ORANGE)
t(RX, y + 210, "并发写同名字段要声明 reducer", 10.5, "start", "normal", MUTED)
# 下：上下文隔离 + 错误放大
sep(y + 262)
t(52, y + 286, "子 Agent = 上下文隔离：Scout 在自己的上下文读完，只把结论交回", 12, "start", "bold")
f.rect(52, y + 302, 520, 22, "#DCEBFA", BLUE, 1, 3)
t(312, y + 317, "Scout 上下文：翻 30 个文件 = 40,000 tok（--tools read，只读）", 10, "middle", "normal", INK)
f.rect(52, y + 352, 150, 22, "#F6F7F9", GRAY, 1, 3)
t(127, y + 367, "主上下文", 10, "middle", "normal", INK)
f.rect(204, y + 352, 14, 22, "#DFF3E4", GREEN, 1.4, 3)
f.curve(520, y + 326, 212, y + 352, -24, GREEN, 1.4)
t(232, y + 368, "只多 200 字结论 / Artifact 路径", 10.5, "start", "bold", GREEN)
t(52, y + 400, "代价：看不到主方信息、结论丢细节；2 步能干完的活别派；两个可写子 Agent 不共享 cwd", 10.5, "start", "normal", MUTED)
EX = 640
vsep(EX - 18, y + 280, y + 410)
t(EX, y + 286, "协调方式决定放大倍数", 12, "start", "bold")
for k, (nm, v, col, lab) in enumerate([("普通对话", 1, GRAY, "1×"), ("单 Agent", 4, BLUE, "约 4× token"),
                                       ("多 Agent 研究系统", 15, RED, "约 15× token"),
                                       ("中心化团队", 4, GREEN, "错误放大约 4×"), ("无协调者独立团队", 17, RED, "错误放大约 17×")]):
    yy = y + 300 + k * 21 + (8 if k >= 3 else 0)
    t(EX + 120, yy + 12, nm, 10, "end", "normal", INK)
    f.rect(EX + 128, yy + 2, v * 9, 13, col, "none", 0, 2, op=0.8)
    t(EX + 134 + v * 9, yy + 13, lab, 10, "start", "bold", col)
t(1150, y + 334, "Anthropic", 9.5, "end", "normal", MUTED)
t(1150, y + 397, "Google 180 种配置", 9.5, "end", "normal", MUTED)
y = y0 + 480 + 20

# ================= ③ 三种组织 =================
y0 = y
y = f.section(y0, 430, "③ 三种组织：Supervisor 控制权回到 Lead；Swarm 控制权跟着对话走；工单板只派依赖满足的、最多 cap 张",
              "AG.10.3 · AG.10.4 · AG.10.5")
t(52, y + 8, "Supervisor（orchestrator-worker）", 12, "start", "bold", BLUE)
node(190, y + 46, "Lead：拆 · 派 · 汇总", BLUE, 170)
t(290, y + 50, "✗ read_file", 10, "start", "bold", RED)
for k, nm in enumerate(["模块 A 专家", "模块 B 专家", "模块 C 专家"]):
    cx = 100 + k * 116
    node(cx, y + 130, nm, GREEN, 96, fill="#DFF3E4")
    f.arrow(170 + (k - 1) * 30, y + 60, cx, y + 116, BLUE, 1.1)
    f.arrow(cx + 14, y + 116, 182 + (k - 1) * 30 + 14, y + 60, GREEN, 1.1)
t(96, y + 92, "工单", 9.5, "middle", "normal", BLUE)
t(300, y + 96, "Schema 汇报", 9.5, "middle", "bold", GREEN)
t(52, y + 172, "覆盖检查：目标 {A,B,C,D} − 已派 {A,B,C}", 10.5, "start", "bold")
t(52, y + 190, "= {D} → 补派（确定性差集）", 10.5, "start", "bold", ORANGE)
t(52, y + 214, "给 Lead read_file → 自己读完一切，退化成更贵的单 Agent", 10, "start", "normal", RED)
t(52, y + 232, "minishop：质量持平、token 约 2×", 10, "start", "normal", MUTED)
# Swarm
SX = 420
vsep(SX - 18, y + 4, y + 284)
t(SX, y + 8, "Swarm / Handoff（无中心）", 12, "start", "bold", PURPLE)
node(SX + 60, y + 46, "triage", PURPLE)
node(SX + 60, y + 130, "技术", PURPLE)
node(SX + 230, y + 130, "billing", PURPLE)
f.arrow(SX + 60, y + 60, SX + 60, y + 116, PURPLE, 1.2)
for k in range(3):
    yy = y + 122 + k * 8 - 8
    if k % 2 == 0:
        f.arrow(SX + 82, yy, SX + 200, yy, RED, 1.0)
    else:
        f.arrow(SX + 200, yy, SX + 82, yy, RED, 1.0)
t(SX + 145, y + 98, "互相转接 1 → 2 → 3", 10, "middle", "bold", RED)
f.arrow(SX + 230, y + 144, SX + 230, y + 180, RED, 1.2)
node(SX + 230, y + 194, "handoff_count = 3 → 转人工", RED, 200)
t(SX, y + 232, "控制权跟着对话走，下一轮从 active_agent 开始", 10, "start", "normal", MUTED)
t(SX, y + 250, "兜底：捕获 GraphRecursionError → 话术 + 工单号", 10, "start", "normal", MUTED)
t(SX, y + 268, "边数 O(n²)：超过 5–6 个专员改回分层 Supervisor", 10, "start", "bold", ORANGE)
# 工单板
BX = 790
vsep(BX - 18, y + 4, y + 284)
t(BX, y + 8, "工单板：6 个有依赖的函数，cap = 2（示意）", 12, "start", "bold", DARK)
pos = {"f1": (0, 0), "f2": (0, 1), "f3": (1, 0), "f4": (1, 1), "f5": (2, 0), "f6": (3, 0)}
st = {"f1": ("done", GREEN), "f2": ("done", GREEN), "f3": ("done", GREEN), "f4": ("done", GREEN), "f5": ("failed ×3", RED), "f6": ("blocked", GRAY)}
P = {}
for nm, (c, r) in pos.items():
    cx, cy = BX + 30 + c * 92, y + 60 + r * 64 + (32 if c >= 2 else 0)
    P[nm] = (cx, cy)
    lab, col = st[nm]
    f.rect(cx - 30, cy - 18, 60, 36, "#fff", col, 1.6, 6)
    t(cx, cy - 2, nm, 11, "middle", "bold", col)
    t(cx, cy + 12, lab, 9, "middle", "normal", col)
for a, b in [("f1", "f3"), ("f2", "f4"), ("f3", "f5"), ("f4", "f5"), ("f5", "f6")]:
    (xa, ya), (xb, yb) = P[a], P[b]
    f.arrow(xa + 31, ya, xb - 31, yb, GRAY, 1.1)
for c in range(4):
    t(BX + 30 + c * 92, y + 190, f"超步 {c + 1}", 9.5, "middle", "normal", MUTED)
t(BX, y + 216, "route 只挑依赖满足的 todo，每超步 ≤ cap 张", 10, "start", "normal", INK)
t(BX, y + 234, "done 由验收门改，不由 builder 改；修 bug 最多 3 次", 10, "start", "normal", INK)
t(BX, y + 252, "worker 只回自己那张的增量，reducer 按工单号合并", 10, "start", "normal", INK)
t(BX, y + 270, "崩溃续办：每超步一张 checkpoint，已 done 不重做", 10, "start", "bold", GREEN)
sep(y + 292)
t(52, y + 318, "怎么选：", 11.5, "start", "bold")
xx = 120
for s_ in ["可并行的独立子任务 → Supervisor", "多专员轮流接待 → Swarm", "长时、有依赖 → 工单板"]:
    xx = f.pill(xx, y + 304, s_, DARK, 10.5) + 24
t(52, y + 352, "三原则：谁干活谁不裁决 · 没有工单不干活 · 协调有成本", 10.5, "start", "bold", DARK)
y = y0 + 430 + 20

# ================= ④ 裁决 =================
y0 = y
y = f.section(y0, 420, "④ 谁说了算：测试在先、评审补盲；同模型互看越多错得越齐；多数投票会淹没唯一的目击者",
              "AG.10.6 · AG.10.7 · AG.10.9")
t(52, y + 8, "验收流水线（6 个带隐藏测试的函数）", 12, "start", "bold")
x = f.chain(52, y + 22, ["generate", "test_gate 隐藏测试", "review 记意见", "人批"], GREEN, 12, 10)
f.curve(183, y + 46, 84, y + 46, -12, RED, 1.2)
t(52, y + 76, "测试失败 → 具体断言回给生成者，最多 3 次", 10.5, "start", "bold", RED)
t(52, y + 94, "3 次不过 → 多半是约束本身写不出，转人工改约束", 10.5, "start", "normal", MUTED)
for k, (nm, a, b, col) in enumerate([("生成者自评", "错放多", "已说服过自己一次", RED),
                                    ("独立评审（设严）", "错放↓ 错杀↑", "抓不到运行时错", ORANGE),
                                    ("确定性测试", "≈0 成本", "只覆盖写了的用例", GREEN)]):
    yy = y + 118 + k * 30
    node(110, yy, nm, col, 120, 24, size=10)
    t(180, yy + 4, a, 10.5, "start", "bold", col)
    t(270, yy + 4, b, 10, "start", "normal", MUTED)
t(52, y + 220, "关键指标是错放率，不是错杀率；builder 禁改 tests/ 与 CI", 10.5, "start", "bold", DARK)
# 群体思维
GX = 430
vsep(GX - 18, y + 4, y + 280)
t(GX, y + 8, "MathArena 8 Agent：提高互看频率", 12, "start", "bold")
for k, (nm, a, b, col) in enumerate([("成对一致答对", 28, 44, GREEN), ("成对一致答错", 11, 33, RED)]):
    yy = y + 30 + k * 50
    t(GX + 92, yy + 12, nm, 10.5, "end", "bold", col)
    f.rect(GX + 100, yy, a * 4, 14, col, "none", 0, 2, op=0.35)
    t(GX + 104 + a * 4, yy + 11, f"{a}%", 10, "start", "normal", col)
    f.rect(GX + 100, yy + 17, b * 4, 14, col, "none", 0, 2, op=0.85)
    t(GX + 104 + b * 4, yy + 28, f"{b}%" + ("（3×）" if k else ""), 10, "start", "bold", col)
t(GX, y + 140, "淡 = 少互看，深 = 多互看；创意题评分 +5%、多样性 −12.5%", 10, "start", "normal", MUTED)
t(GX, y + 168, "按阶段重组（ArXivMath 难题 35% → 78%）", 11.5, "start", "bold")
f.chain(GX, y + 180, ["Explore 隔离", "Prove 小组", "Judge 局外人", "Backtrack"], PURPLE, 12, 10)
t(GX, y + 222, "同一批模型只换组织方式：35% ↔ 78%", 10.5, "start", "bold", PURPLE)
t(GX, y + 240, "1×10 扁平 vs 2×5 分组：+13.1 到 −6.5", 10, "start", "normal", MUTED)
# 证据 vs 投票
VX = 800
vsep(VX - 18, y + 4, y + 280)
t(VX, y + 8, "高危 SQL 漏洞：3 个审查员各看一片", 12, "start", "bold")
for k, (who, saw, vote, col) in enumerate([("审查员 1", "看到 db.py:42 拼接 SQL", "fail", RED),
                                          ("审查员 2", "只看前端", "pass", GREEN), ("审查员 3", "只看配置", "pass", GREEN)]):
    yy = y + 30 + k * 28
    t(VX, yy + 13, who, 10.5, "start", "bold")
    t(VX + 60, yy + 13, saw, 10, "start", "normal", MUTED)
    node(VX + 310, yy + 9, vote, col, 46, 20, size=10)
t(VX, y + 136, "多数投票 2:1 → 放行，confidence = 0.95", 10.5, "start", "bold", RED)
f.verdict(VX, y + 156, False, "没看到现场的人淹没唯一目击者", 10.5)
t(VX, y + 186, "证据聚合：交文件 / 代码行 / 反例", 10.5, "start", "bold", GREEN)
node(VX + 110, y + 214, "Meta-Judge 集中裁决 → fail", GREEN, 210, 24, "#DFF3E4", 10.5)
f.verdict(VX, y + 248, True, "可证伪证据 > 票数", 10.5)
sep(y + 296)
t(52, y + 320, "层次：C6 自检便宜但不下结论 · E 裁决独立于生成者 · C7 把错放边界写成新测试；改评估器本身要人批", 10.5, "start", "normal", MUTED)
t(52, y + 342, "生产：探索期物理隔离上下文 + 异构模型混编；按“耦合度 × 边界风险”小规模 A/B，不一套模板套全公司", 10.5, "start", "normal", MUTED)
y = y0 + 420 + 20

# ================= ⑤ 观测与归因 =================
y0 = y
y = f.section(y0, 440, "⑤ 先定位再开药：span 树 + 分角色账本，MAST 归因、症状分桶，能分叉就不从头跑",
              "AG.10.8 · AG.11.1 · AG.11.2 · AG.11.4 · AG.10.9")
t(52, y + 8, "一次失败的 span 树（示意）", 12, "start", "bold")
spans = [(0, 0, 330, "agent: Lead", BLUE), (1, 8, 80, "generation", GRAY), (1, 94, 140, "handoff → builder", PURPLE),
         (2, 100, 50, "edit", GRAY), (2, 156, 78, "guardrail ✗", RED), (1, 240, 82, "pytest", GRAY)]
for lvl, a, w, nm, col in spans:
    yy = y + 24 + lvl * 26 + (26 if nm.startswith("function: pytest") else 0) * 0
    f.rect(70 + a, y + 24 + lvl * 26, w, 20, "#fff", col, 1.4, 3)
    t(74 + a, y + 38 + lvl * 26, nm, 9.5, "start", "bold", col)
t(52, y + 120, "OTel GenAI 语义约定透传 trace_id；PII / 密钥脱敏", 10, "start", "normal", MUTED)
t(52, y + 146, "账本：只看主会话 usage 会严重低估", 11.5, "start", "bold")
f.rect(52, y + 156, 60, 16, BLUE, "none", 0, 2, op=0.8)
t(118, y + 168, "主会话", 10, "start", "normal", BLUE)
f.rect(52, y + 178, 60, 16, BLUE, "none", 0, 2, op=0.8)
f.rect(112, y + 178, 220, 16, ORANGE, "none", 0, 2, op=0.8)
t(338, y + 190, "+ sub_usage", 10, "start", "bold", ORANGE)
t(52, y + 212, "命中 / 未命中 / 输出 × 每个 Agent 分拆；看 P95 成本", 10, "start", "normal", MUTED)
t(52, y + 230, "通过率 60%→70% 但花费翻倍，未必值得晋升", 10, "start", "bold", RED)
t(52, y + 256, "会话库：日志 zstd JSONL → FTS5 派生索引", 10.5, "start", "bold")
t(52, y + 274, "用户反馈另存为事件，绝不进模型历史", 10.5, "start", "bold", GREEN)
t(52, y + 292, "写归因脚本前先亲手看 5–10 条 trace", 10, "start", "normal", MUTED)
# MAST + 症状
MX = 420
vsep(MX - 18, y + 4, y + 370)
t(MX, y + 8, "MAST 14 类 → 3 大类（三支写坏的团队）", 12, "start", "bold")
cats = [("规格 / 设计", ["FM-1.2 违反角色", "FM-1.3 步骤重复", "FM-1.4 丢历史"], BLUE),
        ("Agent 间不一致", ["FM-2.4 信息隐瞒"], PURPLE),
        ("验证与终止", ["FM-3.1 过早终止", "FM-3.2 无验证", "FM-3.3 验证错误"], RED)]
for k, (nm, codes, col) in enumerate(cats):
    cx = MX + k * 118
    f.rect(cx, y + 22, 110, 92, "#fff", col, 1.4, 6)
    t(cx + 55, y + 38, nm, 10.5, "middle", "bold", col)
    for j, c in enumerate(codes):
        t(cx + 6, y + 58 + j * 18, c, 9.5, "start", "normal", INK)
for tx, ty, team, col in [(MX, 132, "踢皮球转接 → 1.2→1.3", BLUE), (MX + 118, 132, "交接丢信息 → 1.4 / 2.4", PURPLE),
                          (MX + 236, 132, "橡皮图章 → 3.2 / 3.3", RED), (MX + 236, 148, "急着收工 → 3.1", RED)]:
    t(tx, y + ty, team, 9.5, "start", "bold", col)
t(MX, y + 168, "↑ 只对失败 / 超时 / 高成本 / 点踩轨迹抽样归因", 10, "start", "normal", MUTED)
t(MX, y + 198, "同一个“count-words 失败”，四种病四种药", 12, "start", "bold")
dis = [("pytest 不存在没人提示", "工具说明 / 环境", BLUE), ("没读 CONTRIBUTING.md", "AGENTS.md / Skill", GREEN),
       ("第 12 步压缩后忘了禁令", "常驻规则或钩子", PURPLE), ("读全了仍写错算法", "不改 harness：拆任务/换模型", RED)]
for k, (sym, fix, col) in enumerate(dis):
    yy = y + 212 + k * 26
    f.rect(MX, yy, 150, 20, "#fff", col, 1.2, 3)
    t(MX + 75, yy + 14, sym, 9.5, "middle", "normal", INK)
    f.arrow(MX + 154, yy + 10, MX + 184, yy + 10, col, 1.1)
    t(MX + 188, yy + 14, fix, 10, "start", "bold", col)
t(MX, y + 330, "一律改 prompt = 四分之三开错药", 10.5, "start", "bold", RED)
t(MX, y + 348, "诊断者 ≠ 被评 Agent；人工抽查准确率 <80% 不自动改", 10.5, "start", "bold", DARK)
t(MX, y + 366, "HarnessFix：先诊断再定向修 +6.3%–18.4%（论文自报）", 10, "start", "normal", MUTED)
# 分叉重放
FX = 800
vsep(FX - 18, y + 4, y + 370)
t(FX, y + 8, "时光回溯：从 plan 分叉，只重跑后两步", 12, "start", "bold")
for k, (lab, col) in enumerate([("plan", ORANGE), ("implement", GRAY), ("verify", GRAY)]):
    node(FX + 45 + k * 110, y + 46, lab, col, 90, 24, size=10)
    if k:
        f.arrow(FX + k * 110 - 10, y + 46, FX + k * 110, y + 46, GRAY, 1.1)
t(FX, y + 76, "Original：plan 写错“先加税再打折”", 10, "start", "bold", RED)
f.curve(FX + 45, y + 60, FX + 45, y + 112, -26, PURPLE, 1.3)
for k, (lab, col) in enumerate([("plan′", GREEN), ("implement", GREEN), ("verify", GREEN)]):
    node(FX + 45 + k * 110, y + 124, lab, col, 90, 24, "#DFF3E4", 10)
    if k:
        f.arrow(FX + k * 110 - 10, y + 124, FX + k * 110, y + 124, GREEN, 1.1)
t(FX + 80, y + 102, "update_state(as_node=\"plan\")", 9.5, "start", "normal", PURPLE)
t(FX, y + 156, "共享前缀，Original 与 Revised 严格对照", 10, "start", "normal", MUTED)
t(FX, y + 186, "Shepherd（论文自报）", 11.5, "start", "bold")
for k, (nm, a, b, unit) in enumerate([("CooperBench 结对编程", 28.8, 54.7, "%"), ("回退 vs docker commit", 1, 5, "× 快")]):
    yy = y + 200 + k * 40
    t(FX, yy + 12, nm, 10, "start", "normal", INK)
    f.rect(FX + 130, yy + 2, a * 3.4 if unit == "%" else 30, 12, GRAY, "none", 0, 2, op=0.6)
    f.rect(FX + 130, yy + 16, b * 3.4 if unit == "%" else 150, 12, GREEN, "none", 0, 2, op=0.85)
    t(FX + 136 + (a * 3.4 if unit == "%" else 30), yy + 12, f"{a:g}{'%' if unit == '%' else ''}", 9.5, "start", "normal", MUTED)
    t(FX + 136 + (b * 3.4 if unit == "%" else 150), yy + 26, f"{b:g}{unit}", 9.5, "start", "bold", GREEN)
t(FX, y + 296, "Terminal-Bench 2.0 反事实回放：+12.8%，墙钟 −58%", 10, "start", "bold", GREEN)
t(FX, y + 314, "回滚要连同 worktree 与沙箱进程", 10, "start", "normal", MUTED)
t(FX, y + 332, "Kill Switch / 预算熔断归独立控制平面", 10, "start", "normal", MUTED)
y = y0 + 440 + 20

# ================= ⑥ 尺子 =================
y0 = y
y = f.section(y0, 340, "⑥ 尺子：5 题 3/5→4/5 落在 ±43pp 噪声带里；小样本挑出的“最优改动”只有 22% 是真的，要用反事实戳破",
              "AG.11.3 · AG.11.5")
t(52, y + 8, "p₀ = 60% 时 95% 置信带（半宽 = 1.96√(p(1−p)/n)）", 12, "start", "bold")
AX, AW = 120, 300


def ax(v):
    return AX + AW * v


for k, n in enumerate([5, 20, 100]):
    hw = 1.96 * math.sqrt(0.24 / n)
    yy = y + 44 + k * 34
    t(AX - 8, yy + 4, f"n = {n}", 10.5, "end", "bold")
    f.rect(ax(max(0, 0.6 - hw)), yy - 7, ax(min(1, 0.6 + hw)) - ax(max(0, 0.6 - hw)), 14, "#ECE6FA", PURPLE, 1, 3)
    f.dot(ax(0.6), yy, 3.5, PURPLE, PURPLE)
    t(ax(min(1, 0.6 + hw)) + 6, yy + 4, f"±{hw * 100:.1f}pp", 10, "start", "bold", PURPLE)
for v in (0, 0.2, 0.4, 0.6, 0.8, 1.0):
    f.line(ax(v), y + 150, ax(v), y + 156, GRAY)
    t(ax(v), y + 168, f"{v * 100:.0f}%", 9.5, "middle", "normal", MUTED)
f.line(AX, y + 153, AX + AW, y + 153, GRAY)
f.line(ax(0.8), y + 34, ax(0.8), y + 150, RED, 1.2, dash=True)
t(ax(0.8) + 4, y + 30, "4/5 = 80%", 10, "start", "bold", RED)
t(52, y + 194, "改一句提示 +20pp，旧配置原样重跑也会从 3/5 晃到 4/5", 10.5, "start", "bold", RED)
t(52, y + 214, "做法：每题跑 3 遍量噪声线（最高 − 最低，~15 次一块多钱）", 10.5, "start", "normal", INK)
t(52, y + 232, "同题 A/B 配对比较；训练 / 留出切分；评测目录放 Agent 改不到处", 10.5, "start", "normal", INK)
t(52, y + 250, "比较进化 harness：基线给同样预算，在留出集评（2026）", 10.5, "start", "normal", MUTED)
# 赢家诅咒
WX = 520
vsep(WX - 18, y + 4, y + 260)
t(WX, y + 8, "赢家诅咒：小样本选出的“最优改动”", 12, "start", "bold")
f.stacked(WX, y + 26, 250, 26, [(22, GREEN, "真优势"), (71, GRAY, "噪声区"), (7, RED, "")])
t(WX + 250, y + 68, "7% 比改之前更差", 10, "end", "bold", RED)
t(WX, y + 68, "22% 真优势", 10, "start", "bold", GREEN)
t(WX, y + 88, "真优势 = 保住 >1 个标准误", 10, "start", "normal", MUTED)
t(WX, y + 124, "反事实检验：未检出的错误改动", 11.5, "start", "bold")
for k, (nm, v, col) in enumerate([("普通抽样复验", 52.5, RED), ("单特征翻转", 27.5, GREEN)]):
    yy = y + 138 + k * 26
    t(WX + 88, yy + 13, nm, 10.5, "end", "normal", INK)
    f.rect(WX + 96, yy + 2, v * 2.6, 14, col, "none", 0, 2, op=0.8)
    t(WX + 100 + v * 2.6, yy + 13, f"{v}%", 10.5, "start", "bold", col)
t(WX, y + 214, "门禁：留出集复测 >1 SE + 针对性反事实用例", 10.5, "start", "bold", DARK)
# 收据例子
CX = 860
vsep(CX - 18, y + 4, y + 260)
t(CX, y + 8, "收据：会员恰好都满 100 元", 12, "start", "bold")
recs = [(True, 120), (True, 150), (True, 108), (True, 200), (True, 130)]
for k, (mem, amt) in enumerate(recs):
    cx = CX + k * 56
    f.rect(cx, y + 24, 50, 40, "#DCEBFA", BLUE, 1, 4)
    t(cx + 25, y + 40, "会员", 9.5, "middle", "bold", BLUE)
    t(cx + 25, y + 56, f"{amt} 元", 9.5, "middle", "normal", INK)
t(CX, y + 86, "H1 按会员打折：5/5 ✓", 10.5, "start", "bold", ORANGE)
t(CX, y + 104, "H2 按满百打折：5/5 ✓", 10.5, "start", "bold", ORANGE)
t(CX, y + 122, "再抽普通收据：仍是“会员且满 100”", 10, "start", "normal", MUTED)
f.rect(CX, y + 138, 50, 40, "#FDEBD3", RED, 1.6, 4)
t(CX + 25, y + 154, "会员", 9.5, "middle", "bold", RED)
t(CX + 25, y + 170, "40 元", 9.5, "middle", "bold", RED)
f.arrow(CX + 54, y + 158, CX + 84, y + 158, RED, 1.2)
t(CX + 90, y + 154, "Test Agent 只翻转一个特征", 10, "start", "bold", RED)
t(CX + 90, y + 172, "查真值 → 两个假说分家", 10, "start", "bold", GREEN)
y = y0 + 340 + 20

# ================= ⑦ 对比 =================
y0 = y
y = f.section(y0, 340, "⑦ 新旧做法同题对比：先量再拆、证据代替票数、先隔离再汇总、先量噪声再报提升",
              "AG.10.1 · AG.10.9 · AG.10.7 · AG.11.3 · AG.11.5 · AG.10.2")
rows = [("修日期 bug", "默认拆 3 个 Agent", 15000, " tok", "先测单 Agent 基线", 2000, " tok", False),
        ("SQL 漏洞审查", "3 人投票 2:1", None, "放行（conf 0.95）", "证据 + Meta-Judge", None, "判 fail", None),
        ("ArXivMath 难题", "静态拓扑全程互看", 35, "% 成功率", "分阶段隔离再重组", 78, "% 成功率", None),
        ("改一句提示 3/5→4/5", "单次对比", 20, "pp，噪声 ±43pp", "重复跑 + 留出集", None, "差值须超噪声线", None),
        ("“最优改写”验收", "普通抽样复验", 52.5, "% 错改漏检", "单特征反事实", 27.5, "% 错改漏检", None)]
t(260, y + 6, "经典做法", 11.5, "middle", "bold", RED)
t(830, y + 6, "新做法", 11.5, "middle", "bold", GREEN)
for k, (inp, old, ov, ou, new, nv, nu, _) in enumerate(rows):
    yy = y + 20 + k * 50
    f.rect(48, yy, 1104, 42, "#FFFFFF", "#E3E6EB", 0.8, 6)
    t(60, yy + 26, inp, 11, "start", "bold", INK)
    f.rect(190, yy + 7, 140, 28, *KIND["emb"], 1, 4)
    t(260, yy + 26, old, 10, "middle", "bold", INK)
    f.verdict(340, yy + 26, False, (f"{ov:,}" if isinstance(ov, int) and ov > 100 else (f"{ov:g}" if ov is not None else "")) + ou, 10.5)
    f.arrow(700, yy + 21, 726, yy + 21, INK, 1.2)
    f.rect(740, yy + 7, 150, 28, *KIND["idx"], 1, 4)
    t(815, yy + 26, new, 10, "middle", "bold", INK)
    f.verdict(900, yy + 26, True, (f"{nv:,}" if isinstance(nv, int) and nv > 100 else (f"{nv:g}" if nv is not None else "")) + nu, 10.5)
y = y0 + 340 + 20

y = lineage_panel(f, y, "AG3", "⑧")
finish(f, y, "AG3", "账本：修 bug 单 Agent 2,000 tok / 30 s vs 三 Agent 15,000 tok · Map-Reduce 快 1.8×、token +60%（k 扫描为估算） · "
       "Scout 40,000 tok → 回 200 字 · 错误放大 17× vs 4× · 互看后一致答错 11%→33% · 重组 35%→78% · Shepherd 28.8%→54.7% · "
       "n=5 噪声 ±43pp · 真优势 22% · 反事实 52.5%→27.5% · span 树与账本比例为示意")

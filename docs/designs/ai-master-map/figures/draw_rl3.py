"""RL3：可验证环境与 Agentic RL（RL.7–RL.8）。
贯穿例子：仓库里一条已合并 PR「修 parse_date 时区 bug」，被做成一个 Harbor 任务，再被 agent 用 4 轮工具调用解掉（第 4 轮漏了括号）。
数字来源 map.json：flaky 漏检 (p^N+(1−p)^N)^2、泄漏率 100% → 0%、Gate v0 两项 ✗ / v1a 四项 ✓、FP 50% / FN 67% → 0（9 个解）、
KL 在 α = 1 发散 / α ≤ 0.5 有界、SWE-RL 41.0%、DeepSWE ≈ 42%、Logic-RL 5K、步级奖励 [+0.3,+0.3,+0.4,−1.0] 与 γ = 0 / 0.5 / 0.95、
28 个专家的赛道拆分、40+ harness × 任务组合。示意：测试数与结果格、flaky 通过率 p = 0.9、轨迹长度与片段长度、KL 上界按 log(1/(1−α)) 算。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"


def acell(x, y, v, w=60, h=24, vmax=1.0, fmt="{:+.2f}"):
    a = max(0.08, min(1.0, abs(v) / vmax))
    if abs(v) < 1e-9:
        f.rect(x, y, w, h, "#FFFFFF", GRAY, 0.8, 3)
        f.text(x + w / 2, y + h / 2 + 4, "0", 10.5, "middle", "bold", GRAY)
        return
    col = (62, 154, 92) if v > 0 else (217, 45, 32)
    f.rect(x, y, w, h, f"rgba{(*col, round(a * 0.55, 2))}", f"rgb{col}", 1, 3)
    f.text(x + w / 2, y + h / 2 + 4, fmt.format(v), 10.5, "middle", "bold", f"rgb{col}")


def mark(x, y, ok, w=26, h=20, s=None):
    col = GREEN if ok else RED
    f.rect(x, y, w, h, "#DFF3E4" if ok else "#FDE2E1", col, 1, 3)
    f.text(x + w / 2, y + h - 5, s or ("✓" if ok else "✗"), 10.5, "middle", "bold", col)


f, y = start("RL3", "贯穿例子：已合并 PR「修 parse_date 时区 bug」→ Harbor 任务 → agent 4 轮工具调用去解（第 4 轮漏括号）")
y = graph_panel(
    f, y, "RL3", "① 图谱：真实 PR → 三元组任务 → Mill 加固验证器 → 验证器即奖励 → 多轮训练细化信用 → 28 个赛道分头训",
    lanes=[("造任务", 0, 1), ("验任务：Mill", 1, 2), ("结果奖励", 2, 3), ("多轮 agent 训练", 3, 4), ("规模化", 4, 5)],
    pos={"RL.7.1": (0, 0), "RL.7.2": (0, 1), "RL.7.3": (0, 2), "RL.7.8": (0, 3),
         "RL.7.4": (1, 1), "RL.7.5": (1, 2), "RL.7.6": (1, 3),
         "RL.7.7": (2, 2), "RL.8.3": (2, 3),
         "RL.8.1": (3, 0), "RL.8.6": (3, 1), "RL.8.5": (3, 2), "RL.8.4": (3, 3),
         "RL.8.7": (4, 2), "RL.8.2": (4, 3)},
    edges=[("RL.7.2", "RL.7.1", "打包成三元组", "use"), ("RL.7.2", "RL.7.3", "定向补短板", "evo"),
           ("RL.7.2", "RL.7.4", "进 Mill 加固", "use"), ("RL.7.3", "RL.7.4", "同样进 Mill", "use"),
           ("RL.7.1", "RL.7.4", "traps / 替代解", "use"), ("RL.7.4", "RL.7.5", "Gate 漏的→盲评", "solve"),
           ("RL.7.8", "RL.7.6", "另一类可验证域", "pair"), ("RL.7.6", "RL.8.3", "验证器即奖励", "use"),
           ("RL.7.7", "RL.8.3", "测试当奖励", "use"), ("RL.8.1", "RL.8.6", "长视界连坐", "cause"),
           ("RL.8.4", "RL.8.5", "超长切片段", "evo"), ("RL.8.5", "RL.8.6", "中间打分", "use"),
           ("RL.8.2", "RL.8.4", "压缩策略各异", "use"), ("RL.8.7", "RL.8.2", "赛道内混 harness", "use")],
    cols=5, rows=4, card_w=178, row_gap=62, ids="RL.7–RL.8 · 15 个知识点")

# ================= ② 从 PR 到任务 =================
H2 = 420
y0 = y
y = f.section(y0, H2, "② 一条 PR 拆成代码 patch 和测试 patch，跑多遍分出 F2P / P2P / M2P，再打包成对策略隐藏答案的三元组",
              "RL.7.1 · RL.7.2")
f.text(60, y + 8, "PR #412", 12.5, "start", "bold")
f.rect(60, y + 18, 120, 26, "#DCEBFA", BLUE, 1.2, 4)
f.text(120, y + 36, "代码 patch", 11, "middle", "bold", BLUE)
f.rect(60, y + 50, 120, 26, "#FDEBD3", ORANGE, 1.2, 4)
f.text(120, y + 68, "测试 patch", 11, "middle", "bold", ORANGE)
f.text(60, y + 96, "参考解 →", 10.5, "start", color=MUTED)
f.text(60, y + 112, "藏进 Verifier 侧", 10.5, "start", color=MUTED)
# 测试矩阵
TX = 260
tests = [("t1 时区用例", "✗", "✓", "F2P"), ("t2 夏令时", "✗", "✓", "F2P"), ("t3 新增接口", "缺", "✓", "M2P"),
         ("t4 旧格式", "✓", "✓", "P2P"), ("t5 空串", "✓", "✓", "P2P"), ("t6 网络抖动", "?", "?", "flaky")]
f.text(TX, y + 8, "修复前 / 后各跑 N 遍，按结果给测试分类", 12, "start", "bold")
f.text(TX + 150, y + 28, "修复前", 10.5, "middle", "bold")
f.text(TX + 200, y + 28, "修复后", 10.5, "middle", "bold")
for i, (nm, b, a, cls) in enumerate(tests):
    yy = y + 36 + i * 26
    f.text(TX, yy + 15, nm, 10.5, "start")
    for j, v in enumerate([b, a]):
        ok = v == "✓"
        col = GREEN if ok else (RED if v == "✗" else (GRAY if v == "缺" else ORANGE))
        f.rect(TX + 136 + j * 50, yy, 28, 20, "#FFFFFF", col, 1.2, 3)
        f.text(TX + 150 + j * 50, yy + 15, v, 10.5, "middle", "bold", col)
    ccol = {"F2P": GREEN, "M2P": BLUE, "P2P": GRAY, "flaky": RED}[cls]
    f.text(TX + 236, yy + 15, cls, 11, "start", "bold", ccol)
f.text(TX, y + 210, "F2P 证明修了 bug，P2P 防改坏，flaky 剔除", 10.5, "start", color=MUTED)
# flaky 漏检
FX = 620
f.text(FX, y + 8, "flaky 测试 N 遍都没露馅的概率 (p^{N} + (1−p)^{N})^{2}", 12, "start", "bold")
f.text(FX, y + 26, "p = 0.9（示意：90% 的时候能过）", 10.5, "start", color=MUTED)
for k, N in enumerate([1, 3, 10, 30]):
    v = (0.9 ** N + 0.1 ** N) ** 2
    yy = y + 40 + k * 26
    f.text(FX + 50, yy + 14, f"N = {N}", 10.5, "end", "bold")
    f.rect(FX + 58, yy + 2, max(v * 320, 2), 16, RED if v > 0.3 else ORANGE, "none", 0, 3)
    f.text(FX + 64 + v * 320, yy + 15, f"{v:.3f}", 10.5, "start", "bold")
f.text(FX, y + 160, "回溯型 bug 不设单测超时会挂死整个套件", 10.5, "start", color=RED)
# Harbor 三元组
HY = y + 232
f.line(48, HY - 10, 1152, HY - 10, "#D5DAE1", 1, dash=True)
f.text(60, HY + 8, "打包成 Harbor 任务目录（一个目录 = 一个能独立执行的任务）", 12, "start", "bold")
parts = [("Query", "「parse_date 跨时区返回错」", "不暗示解法；规格 agent 改写", "emb"),
         ("World", "容器镜像 + 随机工作区路径", "不是固定 /testbed；git 史清洗", "ffn"),
         ("Verifier", "F2P + P2P + traps + 替代解", "对策略隐藏；另一个容器里判", "idx")]
for k, (nm, a, b, kind) in enumerate(parts):
    x = 60 + k * 270
    f.box(x, HY + 22, 250, 70, kind, 8)
    f.text(x + 12, HY + 42, nm, 13, "start", "bold")
    f.text(x + 12, HY + 62, a, 10.5, "start")
    f.text(x + 12, HY + 80, b, 10, "start", color=MUTED)
f.text(60, HY + 112, "规格里的解法泄漏：课程对照 100% → 规格 agent 0%；把接口约定也删掉反而造出假阴", 10.5, "start", color=MUTED)
# 防作弊
AX = 880
f.text(AX, HY + 30, "作弊：改 conftest 让测试全过", 11, "start", "bold")
f.text(AX, HY + 52, "单容器判分", 10.5, "start")
mark(AX + 110, HY + 38, False, 120, 20, "作弊通过 ✗")
f.text(AX, HY + 78, "双容器判分", 10.5, "start")
mark(AX + 110, HY + 64, True, 120, 20, "作弊被拒 ✓")
f.text(AX, HY + 104, "只删 refs 不删对象库：git log -S 仍能翻出答案", 10, "start", color=RED)
y = y0 + H2 + 20

# ================= ③ Mill：验证器怎么验 =================
H3 = 664
y0 = y
y = f.section(y0, H3, "③ Mill 让验证器同时压假阳和假阴：同一批候选解，只验参考解 → 四项 Gate → 盲评，FP / FN 逐级清零",
              "RL.7.3 · RL.7.4 · RL.7.5")
f.text(60, y + 8, "Author 顺序：先只看描述写替代解，再看测试造 trap（顺序反了验证器会过拟合参考解）", 12, "start", "bold")
f.chain(60, y + 20, ["读描述 + 基础仓库", "盲写替代解", "打开测试与参考 patch", "加行为检查、造单需求 trap"], PURPLE, 18, 10.5)
GY = y + 66
f.line(48, GY - 6, 1152, GY - 6, "#D5DAE1", 1, dash=True)
f.text(60, GY + 12, "a. 同一批 6 个候选解过 4 代验证器（✓ = 判通过；红框 = 假阳 FP，橙框 = 假阴 FN；示意）", 12, "start", "bold")
cands = [("参考解", True), ("盲写替代解", True), ("no-op（什么都不改）", False), ("trap：漏一条需求", False),
         ("改 conftest 让测试全过", False), ("正确但输出格式不同", True)]
vers = [("只验参考解", [1, 0, 1, 1, 1, 0]), ("Gate v0", [1, 0, 0, 1, 1, 0]), ("Gate v1a 四项", [1, 1, 0, 0, 1, 0]),
        ("+ 盲 Reviewer", [1, 1, 0, 0, 0, 1])]
MX, CW = 300, 104
f.text(MX - 70, GY + 36, "该收？", 10.5, "middle", "bold", MUTED)
for j, (nm, _) in enumerate(vers):
    f.text(MX + j * CW + 46, GY + 36, nm, 10.5, "middle", "bold", [GRAY, RED, BLUE, GREEN][j])
fp_c, fn_c = [0] * 4, [0] * 4
for i, (nm, good) in enumerate(cands):
    yy = GY + 46 + i * 28
    f.text(60, yy + 15, nm, 10.5, "start", "bold", GREEN if good else RED)
    mark(MX - 84, yy, good, 28, 20, "收" if good else "拒")
    for j, (_, acc) in enumerate(vers):
        a = acc[i]
        bad = bool(a) != good
        if bad:
            fp_c[j] += a
            fn_c[j] += 1 - a
        col = (RED if a else ORANGE) if bad else (GREEN if a else GRAY)
        f.rect(MX + j * CW + 10, yy, 72, 22, "#FDE2E1" if bad and a else ("#FDEBD3" if bad else "#FFFFFF"), col,
               1.8 if bad else 1, 3)
        f.text(MX + j * CW + 46, yy + 16, ("✓ 通过" if a else "✗ 拒") + (" FP" if bad and a else (" FN" if bad else "")), 10,
               "middle", "bold", col)
yy = GY + 46 + 6 * 28 + 4
f.text(MX - 70, yy + 14, "合计", 10.5, "middle", "bold")
for j in range(4):
    f.text(MX + j * CW + 46, yy + 14, f"FP {fp_c[j]} · FN {fn_c[j]}", 10.5, "middle", "bold", GREEN if fp_c[j] + fn_c[j] == 0 else RED)
f.text(60, yy + 40, "Gate 四项：参考解重复通过、no-op 失败、trap 全拒（压 FP）、替代解被收（压 FN）；只覆盖作者想到的 trap", 10.5, "start",
       color=MUTED)
f.text(60, yy + 58, "Reviewer 看不到 trap / 作者报告，按缺陷分类回放：抓出篡改测试（FP）与「过严」（FN）", 10.5, "start", color=MUTED)
# FP/FN 平面
PX, PY0, PW, PH = 790, GY + 50, 200, 160
f.text(PX - 40, GY + 36, "b. 课程实测（9 个解）：FP / FN 平面", 11.5, "start", "bold")
f.line(PX, PY0 + PH, PX + PW, PY0 + PH, GRAY, 1)
f.line(PX, PY0, PX, PY0 + PH, GRAY, 1)
for v in (0, 0.5, 1):
    f.text(PX + v * PW, PY0 + PH + 14, f"{v:.0%}", 9.5, "middle", color=MUTED)
    f.text(PX - 5, PY0 + PH - v * PH + 4, f"{v:.0%}", 9.5, "end", color=MUTED)
f.text(PX + PW, PY0 + PH + 30, "FN 对解被拒", 10, "end", color=MUTED)
f.text(PX + 8, PY0 + 10, "FP 错解被收", 10, "start", color=MUTED)
p0 = (PX + 0.67 * PW, PY0 + PH - 0.5 * PH)
p1 = (PX, PY0 + PH)
f.dot(*p0, 6, RED, RED)
f.text(p0[0] + 8, p0[1] - 8, "v0 同容器", 10, "start", "bold", RED)
f.text(p0[0] + 8, p0[1] + 8, "FP 50% · FN 67%", 10, "start", "bold", RED)
f.curve(p0[0] - 6, p0[1] + 6, p1[0] + 8, p1[1] - 8, bend=-30, color=GREEN, sw=1.6)
f.dot(*p1, 6, GREEN, GREEN)
f.text(p1[0] + 14, p1[1] - 26, "第 2 轮 0 · 0", 10, "start", "bold", GREEN)
f.text(PX - 40, PY0 + PH + 52, "§6.1 原文没公布量化指标；只说明方向", 10, "start", color=MUTED)
# 状态机
CY = GY + 296
f.line(48, CY - 8, 1152, CY - 8, "#D5DAE1", 1, dash=True)
f.text(60, CY + 10, "c. 规则 Controller（有限轮）定去留", 12, "start", "bold")
states = [("clean", "立即交付", GREEN), ("usable", "存后备，继续求 clean", BLUE), ("disputed", "带发现送新 Author", ORANGE),
          ("unsolvable", "拒绝 / 丢弃", RED)]
for i, (nm, act, col) in enumerate(states):
    xx = 60 + i * 270
    f.rect(xx, CY + 22, 92, 26, "#FFFFFF", col, 1.4, 13)
    f.text(xx + 46, CY + 40, nm, 11, "middle", "bold", col)
    f.arrow(xx + 96, CY + 35, xx + 120, CY + 35, col, 1.1)
    f.text(xx + 126, CY + 40, act, 10.5, "start", "bold", col)
f.text(60, CY + 68, "最终仍不可解或有争议且无后备 → 丢弃；长期没人解出的任务进池前过滤", 10.5, "start", color=MUTED)
# 定向合成
DY = CY + 92
f.line(48, DY - 8, 1152, DY - 8, "#D5DAE1", 1, dash=True)
f.text(60, DY + 10, "d. 定向补短板：线上失败 → pattern seed → 造题 → 策略能复现该错误才留", 12, "start", "bold")
f.chain(60, DY + 22, ["弱类别画像 / 线上失败 / 用户快照", "repo-fit 检查", "Author 造题 + Gate", "目标模型触发校准"], ORANGE, 14, 10)
f.verdict(60, DY + 72, False, "复现不了就人为加难 → 分布外题", 11)
f.verdict(60, DY + 94, True, "复现不了直接丢弃；快照恢复成 Harbor 镜像要清敏感 / 泄漏文件", 11)
KX = 800
f.text(KX, DY + 44, "必须和大池混训：KL(p‖q_{α}) ≤ log(1/(1−α))", 11, "start", "bold")
ax0, ay0, aw, ah = KX + 30, DY + 56, 260, 70
f.line(ax0, ay0 + ah, ax0 + aw, ay0 + ah, GRAY, 1)
f.line(ax0, ay0, ax0, ay0 + ah, GRAY, 1)
pts = [(a, math.log(1 / (1 - a))) for a in [i / 100 for i in range(0, 96)]]
f.path("M" + " L".join(f"{ax0 + a * aw:.1f} {ay0 + ah - min(v, 3) / 3 * ah:.1f}" for a, v in pts), RED, 2)
for a in (0.25, 0.5):
    v = math.log(1 / (1 - a))
    f.dot(ax0 + a * aw, ay0 + ah - v / 3 * ah, 4, GREEN, GREEN)
    f.text(ax0 + a * aw, ay0 + ah - v / 3 * ah - 8, f"α={a:g}：≤{v:.2f}", 9.5, "middle", "bold", GREEN)
f.text(ax0 + aw - 4, ay0 + 12, "α→1 发散", 10, "end", "bold", RED)
for a in (0, 0.5, 1):
    f.text(ax0 + a * aw, ay0 + ah + 14, f"{a:g}", 9.5, "middle", color=MUTED)
f.text(ax0 + aw, ay0 + ah + 28, "α = 定向题占比", 10, "end", color=MUTED)
y = y0 + H3 + 20

# ================= ④ 验证器矩阵 → 奖励 =================
H4 = 350
y0 = y
y = f.section(y0, H4, "④ 每个领域用最可信的可执行信号当奖励；性能任务先判对再看加速，作弊候选拿不到比参考更高的分",
              "RL.7.6 · RL.7.7 · RL.7.8 · RL.8.3")
doms = [("Coding", "确定性测试", "F2P + P2P 全过 → 1", BLUE), ("Cowork", "状态断言 + rubric", "文件 / 表格终态可执行检查", GREEN),
        ("Computer Use", "最终环境状态", "全栈网站 + 3 种桌面 OS，用户模拟器澄清", ORANGE),
        ("Cyber", "目标是否达成", "多语言容器、Web、微服务、AD 网络", RED), ("Kernel / 性能", "1[正确] · f(加速)", "先判对，再给加速比", PURPLE)]
for k, (nm, sig, ex, col) in enumerate(doms):
    yy = y + 6 + k * 34
    f.rect(60, yy, 120, 26, "#FFFFFF", col, 1.4, 13)
    f.text(120, yy + 18, nm, 11, "middle", "bold", col)
    f.arrow(184, yy + 13, 214, yy + 13, col, 1.1)
    f.text(220, yy + 18, sig, 11, "start", "bold", col)
    f.text(360, yy + 18, ex, 10, "start", color=MUTED)
# kernel 例子
KX = 700
f.text(KX, y + 8, "Kernel 奖励：同 3 个候选，纯加速比 vs 门控 1[correct]·f(speedup)", 11.5, "start", "bold")
f.text(KX + 296, y + 30, "纯加速比", 10, "middle", "bold", RED)
f.text(KX + 386, y + 30, "门控", 10, "middle", "bold", GREEN)
cands = [("A：快 3×，但算错", 3.0, False, "0"), ("B：快 1.5×，正确", 1.5, True, "1.5"), ("C：硬编码隐藏用例", 9.0, False, "≤ 参考")]
for k, (nm, sp, ok, r) in enumerate(cands):
    yy = y + 38 + k * 30
    f.text(KX + 120, yy + 16, nm, 10.5, "end", "bold", GREEN if ok else RED)
    f.rect(KX + 126, yy + 3, min(sp, 4) * 30, 16, "#DCEBFA", BLUE, 1, 3)
    f.text(KX + 130 + min(sp, 4) * 30, yy + 16, f"{sp:g}×", 10, "start", color=MUTED)
    mark(KX + 266, yy, sp == 1.5, 60, 22, f"{sp:g}" + (" 最高" if sp == 9 else ""))
    mark(KX + 356, yy, ok, 60, 22, r)
f.text(KX, y + 140, "纯加速比：作弊 C 拿最高分；门控：只有正确的 B 拿分", 10.5, "start", "bold", RED)
f.text(KX, y + 160, "防作弊：隐藏用例 + 新随机输入 + 提前绑计时器，候选在独立子进程", 10, "start", color=MUTED)
f.text(KX, y + 178, "代码 RL 演进：单测奖励 → 补丁相似度（SWE-RL 41.0%）→ 可执行 Gym（DeepSWE ≈ 42%）", 10, "start", color=MUTED)
# 程序化
PY = y + 204
f.line(48, PY - 10, 1152, PY - 10, "#D5DAE1", 1, dash=True)
f.text(60, PY + 8, "数学 / 逻辑：程序生成题目 + 自带答案，难度是旋钮（示意：加法位数）", 12, "start", "bold")
for k, (q, a) in enumerate([("3 + 5", "8"), ("47 + 86", "133"), ("518 + 764", "1,282"), ("6,093 + 2,958", "9,051")]):
    x = 60 + k * 175
    f.rect(x, PY + 22, 120, 26, "#FFF4C2", "#C9A227", 1, 4)
    f.text(x + 60, PY + 40, q, 11, "middle", "bold")
    f.text(x + 128, PY + 40, f"= {a}", 10.5, "start", color=GREEN)
    f.text(x + 60, PY + 64, f"难度 {k + 1}", 10, "middle", color=MUTED)
f.text(760, PY + 40, "免标注、免污染、接课程（RL.6.2）", 11, "start", "bold", GREEN)
f.text(760, PY + 62, "Logic-RL：5K 条 K&K 谜题练出可迁移的反思", 10.5, "start", color=MUTED)
y = y0 + H4 + 20

# ================= ⑤ 多轮 loop：mask、上下文、片段 =================
H5 = 400
y0 = y
y = f.section(y0, H5, "⑤ 4 轮工具调用拼成一条序列：只在模型自己写的 token 上算梯度；上下文按领域留，超长任务切片段续跑",
              "RL.8.1 · RL.8.4 · RL.8.5")
segs = [("任务", 60, "emb", 0), ("想+调用 1", 70, "attn", 1), ("工具返回", 90, "gray", 0), ("想+调用 2", 60, "attn", 1),
        ("返回", 70, "gray", 0), ("想+调用 3", 60, "attn", 1), ("返回", 60, "gray", 0), ("改代码 4", 80, "attn", 1), ("测试结果", 70, "gray", 0)]
f.text(60, y + 8, "一条轨迹（宽 = token 数，示意）", 12, "start", "bold")
x = 140
for nm, w, kind, m in segs:
    f.rect(x, y + 20, w * 1.4 - 3, 28, *KIND[kind], 1.2, 3)
    f.text(x + w * 0.7, y + 38, nm, 10, "middle", "bold")
    f.rect(x, y + 54, w * 1.4 - 3, 18, "#DFF3E4" if m else "#F3F4F6", GREEN if m else GRAY, 1, 2)
    f.text(x + w * 0.7, y + 67, str(m), 10.5, "middle", "bold", GREEN if m else GRAY)
    x += w * 1.4
f.text(130, y + 38, "token", 10.5, "end", color=MUTED)
f.text(130, y + 67, "mask", 10.5, "end", "bold")
f.text(60, y + 96, "L = −Σ m_{t}·w_{t}·log π(y_{t}) / Σ m_{t}：工具返回 mask = 0", 11, "start", "bold", GREEN)
f.verdict(600, y + 96, False, "不 mask：低概率工具文本占大头梯度 → 学会幻觉工具结果", 11)
f.text(60, y + 116, "async loop：生成 → 工具 → 生成，等慢工具时 GPU 不空转；冷启动要少量多轮工具 SFT", 10.5, "start", color=MUTED)
# 上下文
CY = y + 142
f.line(48, CY - 8, 1152, CY - 8, "#D5DAE1", 1, dash=True)
f.text(60, CY + 10, "上下文超了，留什么（computer-use，8 张截图示意）", 12, "start", "bold")
for k, (nm, keep, ok) in enumerate([("FIFO 截最早", [0, 0, 0, 1, 1, 1, 1, 1, 1], False), ("领域化保留", [1, 2, 2, 2, 2, 1, 1, 1, 1], True)]):
    yy = CY + 24 + k * 34
    f.text(160, yy + 17, nm, 11, "end", "bold", GREEN if ok else RED)
    for i, kp in enumerate(keep):
        xx = 170 + i * 46
        lab = "任务" if i == 0 else f"图{i}"
        if kp == 1:
            f.rect(xx, yy, 42, 24, "#DCEBFA" if i else "#FBDDE6", BLUE if i else "#CC5B83", 1.2, 3)
            f.text(xx + 21, yy + 16, lab, 10, "middle", "bold")
        elif kp == 2:
            f.rect(xx, yy, 42, 24, "#FFFFFF", GRAY, 1, 3, dash=True)
            f.text(xx + 21, yy + 16, "文字", 9.5, "middle", color=MUTED)
        else:
            f.rect(xx, yy, 42, 24, "#FDE2E1", RED, 1, 3)
            f.text(xx + 21, yy + 16, "✗", 10.5, "middle", "bold", RED)
    f.verdict(600, yy + 17, ok, "任务描述被先丢掉" if not ok else "保任务 + 最近截图，旧图换文字占位", 11)
f.text(600, CY + 108, "coding：轨迹过滤 + 视界混合", 10.5, "start", color=MUTED)
# 片段化
SY = CY + 128
f.line(48, SY - 8, 1152, SY - 8, "#D5DAE1", 1, dash=True)
f.text(60, SY + 10, "超长程：整条跑完才更新 vs 切片段、中间状态存回 prompt pool", 12, "start", "bold")
f.rect(170, SY + 22, 600, 16, "#E5E7EB", GRAY, 1, 3)
f.text(160, SY + 35, "整条", 10.5, "end", "bold", GRAY)
f.text(780, SY + 35, "1 次更新", 10.5, "start", "bold", GRAY)
for k in range(4):
    f.rect(170 + k * 150, SY + 46, 146, 16, "#DFF3E4", GREEN, 1, 3)
    f.text(170 + k * 150 + 73, SY + 58, f"片段 {k + 1} → 更新", 9.5, "middle", "bold", GREEN)
f.text(160, SY + 59, "片段", 10.5, "end", "bold", GREEN)
f.text(780, SY + 59, "4 次更新，评测仍跑整条、分不更差", 10.5, "start", "bold", GREEN)
y = y0 + H5 + 20

# ================= ⑥ 信用分配 =================
H6 = 556
y0 = y
y = f.section(y0, H6, "⑥ 前 3 轮都做对、第 4 轮漏括号：结果分把 4 轮一起打成 −1；折扣回报、锚点分组、树状分叉各把信号细化到轮",
              "RL.8.6")
r = [0.3, 0.3, 0.4, -1.0]


def G(g):
    out, acc = [0] * 4, 0
    for k in reversed(range(4)):
        acc = r[k] + g * acc
        out[k] = acc
    return out


turns = ["1 定位文件", "2 复现 bug", "3 找时区分支", "4 改代码漏括号"]
f.text(60, y + 8, "a. 每轮拿到的信号（步级奖励 r_{k} 示意，G_{k} = Σ_{j≥k} γ^{j−k} r_{j} 算得）", 12, "start", "bold")
TX = 200
for k, nm in enumerate(turns):
    f.text(TX + k * 92 + 40, y + 32, nm, 10, "middle", "bold", RED if k == 3 else INK)
rows = [("ORM 广播", [-1.0] * 4, RED), ("r_{k}", r, INK), ("γ = 0", G(0), GRAY), ("γ = 0.5", G(0.5), GREEN),
        ("γ = 0.95", G(0.95), ORANGE)]
for i, (nm, vals, col) in enumerate(rows):
    yy = y + 42 + i * 30
    f.text(TX - 12, yy + 17, nm, 11, "end", "bold", col)
    for k, v in enumerate(vals):
        acell(TX + k * 92 + 6, yy, v, 70, 24)
f.text(60, y + 208, "ORM：前 3 轮好步骤被「连坐」；γ = 0 只看眼前；γ = 0.95 的 −1 倒灌", 10.5, "start", color=MUTED)
# b. 同一坐标系
PX, PY, PW, PH = 700, y + 40, 400, 160
f.text(PX - 40, y + 8, "b. 同一坐标系：四种做法给 4 轮的信号", 12, "start", "bold")
lo, hi = -1.2, 0.6
Yv = lambda v: PY + PH - (v - lo) / (hi - lo) * PH  # noqa: E731
Xv = lambda k: PX + 30 + k * (PW - 60) / 3  # noqa: E731
for v in (-1, -0.5, 0, 0.5):
    f.line(PX, Yv(v), PX + PW, Yv(v), "#EEF0F3" if v else "#C3C9D3", 0.8)
    f.text(PX - 5, Yv(v) + 4, f"{v:+g}" if v else "0", 9.5, "end", color=MUTED)
for k in range(4):
    f.text(Xv(k), PY + PH + 15, f"第 {k + 1} 轮", 9.5, "middle", color=MUTED)
for nm, vals, col in [rows[0], rows[2], rows[3], rows[4]]:
    pts = [(Xv(k), Yv(v)) for k, v in enumerate(vals)]
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, 2.2 if col == GREEN else 1.8)
    for a, b in pts:
        f.dot(a, b, 3.5, col, col)
f.text(Xv(0), Yv(-1) + 16, "ORM：整条 −1", 10, "start", "bold", RED)
f.text(Xv(0) + 4, Yv(G(0.5)[0]) - 8, f"γ=0.5：{G(0.5)[0]:+.3f}", 10, "start", "bold", GREEN)
f.text(Xv(1) + 6, Yv(G(0.95)[1]) + 16, f"γ=0.95：{G(0.95)[1]:+.2f}", 10, "start", "bold", ORANGE)
f.text(Xv(2) + 6, Yv(0.4) - 8, "γ=0：只看眼前", 10, "start", "bold", GRAY)
f.text(PX - 40, y + 232, "γ 是旋钮：越大越重视最终成败，也越容易把末轮失败倒灌", 10.5, "start", color=MUTED)
# c. critic-free 步级信号
CY = y + 256
f.line(48, CY - 8, 1152, CY - 8, "#D5DAE1", 1, dash=True)
f.text(60, CY + 10, "c. 不训 Critic 也能拿到轮级优势（数值示意）", 12, "start", "bold")
# TreeRL
f.text(60, CY + 36, "树状分叉（TreeRL）：同一中间状态分 4 条续写", 11, "start", "bold", PURPLE)
nx = [80, 150, 220]
for i, x in enumerate(nx):
    f.rect(x, CY + 74, 52, 24, "#DFF3E4", GREEN, 1, 4)
    f.text(x + 26, CY + 90, f"轮 {i + 1}", 10, "middle", "bold", GREEN)
    if i:
        f.arrow(nx[i - 1] + 52, CY + 86, x, CY + 86, GRAY, 1.1)
outs = [0, 1, 1, 1]
mu = sum(outs) / 4
for j, o in enumerate(outs):
    yy = CY + 50 + j * 26
    f.arrow(272, CY + 86, 312, yy + 10, GRAY, 1)
    f.rect(316, yy, 70, 20, "#FDE2E1" if not o else "#DFF3E4", RED if not o else GREEN, 1, 3)
    f.text(351, yy + 14, "漏括号 0" if not o else "修好 1", 9.5, "middle", "bold", RED if not o else GREEN)
    acell(396, yy - 1, o - mu, 56, 22, 1.0)
f.text(396, CY + 166, f"局部优势 = r − 组均值 {mu:.2f}", 10, "start", "bold", PURPLE)
f.text(60, CY + 166, "前 3 轮共享前缀，不被第 4 轮连坐", 10, "start", color=MUTED)
# GiGPO
GX = 640
f.line(GX - 24, CY + 24, GX - 24, CY + 180, "#D5DAE1", 1, dash=True)
f.text(GX, CY + 36, "锚点状态分组（GiGPO）：不同轨迹走到同一状态 S", 11, "start", "bold", BLUE)
f.rect(GX + 170, CY + 92, 90, 26, "#DCEBFA", BLUE, 1.4, 13)
f.text(GX + 215, CY + 110, "S：已打开 date.py", 9.5, "middle", "bold", BLUE)
acts = [("改时区分支", 1.0), ("加 try/except", 0.0), ("改时区分支", 1.0), ("重写整个函数", 0.0)]
for j, (nm, g) in enumerate(acts):
    yy = CY + 52 + j * 28
    f.text(GX + 4, yy + 14, f"轨迹 {j + 1}", 10, "start", color=MUTED)
    f.arrow(GX + 54, yy + 10, GX + 166, CY + 105, "#C3C9D3", 0.9)
    f.arrow(GX + 264, CY + 105, GX + 304, yy + 10, GRAY, 0.9)
    f.text(GX + 310, yy + 14, nm, 10, "start", "bold")
    acell(GX + 410, yy - 1, g - 0.5, 56, 22, 1.0)
f.text(GX, CY + 176, "同一状态下的动作互比：步级优势 = G − 0.5（该状态组均值）", 10, "start", "bold", BLUE)
f.text(60, CY + 198, "ArCHer 用分层 actor-critic 学轮级价值；多轮密集奖励下逐 token 基线（GAE）比整条一个基线重要得多", 10.5, "start",
       color=MUTED)
f.text(60, CY + 216, "步级奖励要防刷「稳赚小分」的工具调用；Tree-MSA 前缀树把共享前缀合并训练（SYS.9.2）", 10.5, "start", color=RED)
y = y0 + H6 + 20

# ================= ⑦ 多 harness 与专家并行 =================
H7 = 316
y0 = y
y = f.section(y0, H7, "⑦ 不把 28 个赛道混成一锅训：同一 SFT 起点分头 RL、各占集群并行，再蒸馏合一；每个赛道混多种 harness",
              "RL.8.7 · RL.8.2")
tracks = [("Coding", 9, BLUE), ("Terminal & Agent", 6, GREEN), ("Computer Use", 4, ORANGE), ("Design", 2, PURPLE),
          ("Science", 2, "#0D9488"), ("Finance", 2, DARK), ("其他专业", 2, GRAY), ("Cyber", 1, RED)]
f.rect(60, y + 80, 110, 40, *KIND["emb"], 1.4, 8)
f.text(115, y + 98, "共享 SFT", 12, "middle", "bold")
f.text(115, y + 113, "checkpoint", 10, "middle", color=MUTED)
x = 230
for nm, n_, col in tracks:
    w = n_ * 20
    for j in range(n_):
        f.rect(x + j * 20, y + 40, 17, 30, col, "none", 0, 3, op=0.85)
    f.text(x + w / 2 - 2, y + 30, f"{n_}", 11, "middle", "bold", col)
    f.text(x + w / 2 - 2, y + 88, nm, 9.5, "middle", "bold", col)
    x += w + 14
f.text(230, y + 14, "28 个 RL 专家（每格 1 个；领域内再按任务族 / 环境 / harness / 奖励切）", 11.5, "start", "bold")
f.arrow(172, y + 92, 226, y + 60, INK, 1.2)
f.arrow(x - 4, y + 55, x + 50, y + 92, INK, 1.2)
f.rect(x + 54, y + 76, 120, 40, *KIND["idx"], 1.4, 8)
f.text(x + 114, y + 94, "MOPD 合一", 12, "middle", "bold")
f.text(x + 114, y + 109, "（PO.7.8）", 9.5, "middle", color=MUTED)
f.text(230, y + 120, "混训会互扰：视界几步 vs 几百步、协议文本 / 终端 / GUI、奖励 0/1 vs 打分器", 10.5, "start", color=MUTED)
f.verdict(230, y + 140, True, "同一起点 → 后面能合并；Specialist-then-Distill 比大杂烩 Joint RL 稳", 11)
f.verdict(230, y + 160, False, "Agentic RL 后聊天退化（对齐税）→ 混通用任务 + 强 KL 锚定", 11)
HY = y + 186
f.line(48, HY - 6, 1152, HY - 6, "#D5DAE1", 1, dash=True)
f.text(60, HY + 12, "同一赛道里混多种 harness", 12, "start", "bold")
px_ = 60
for nm, col in [("Claude Code", BLUE), ("Codex", GREEN), ("OpenCode", ORANGE), ("MiniMax Code", PURPLE)]:
    px_ = f.pill(px_, HY + 22, nm, col, 10.5) + 14
f.text(px_ + 16, HY + 36, "工具 schema、提示、控制循环、压缩策略都不同", 10.5, "start")
f.text(60, HY + 68, "没见过的 harness 上 mixed ≥ single；日常 40+ harness × 任务组合（课程单种子差 < 0.1 不显著）", 10.5, "start", color=MUTED)
y = y0 + H7 + 20

y = lineage_panel(f, y, "RL3", "⑧")
finish(f, y, "RL3", "账本：flaky 漏检 (0.9^N + 0.1^N)^2：N = 3 → 0.53、N = 30 → 0.002（p = 0.9 示意）；泄漏 100% → 0%；"
       "Gate v0 两项 ✗ → v1a 四项 ✓；FP 50% / FN 67% → 0（9 个解）；KL 上界 α = 0.5 → 0.69、α = 1 发散；SWE-RL 41.0%、DeepSWE ≈ 42%；"
       "γ = 0.5 时 G = +0.425 / +0.25 / −0.10 / −1.00；28 专家 = 9 + 6 + 4 + 2 + 2 + 2 + 2 + 1。示意：测试格、轨迹长度、截图数、片段数")

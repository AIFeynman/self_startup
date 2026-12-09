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
y = system_panel(f, y, "RL3")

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
H3 = 470
y0 = y
y = f.section(y0, H3, "③ Mill 让验证器同时压假阳和假阴：先盲写替代解、机械闸门四项、盲 Solver + 盲 Reviewer、规则状态机定去留",
              "RL.7.3 · RL.7.4 · RL.7.5")
f.text(60, y + 8, "Author 顺序：先只看描述写替代解，再看测试造 trap（顺序反了验证器会过拟合参考解）", 12, "start", "bold")
f.chain(60, y + 20, ["读描述 + 基础仓库", "盲写替代解", "打开测试与参考 patch", "加行为检查、造单需求 trap"], PURPLE, 18, 10.5)
GY = y + 72
f.text(60, GY + 6, "Mechanical Gate（无 agent）", 12, "start", "bold")
checks = [("参考解重复通过", "稳"), ("no-op 失败", "压假阳"), ("trap 全被拒", "压假阳"), ("替代解被接受", "压假阴")]
v0 = [True, True, False, False]
v1 = [True] * 4
f.text(260, GY + 30, "v0", 11, "middle", "bold", RED)
f.text(300, GY + 30, "v1a", 11, "middle", "bold", GREEN)
for i, (nm, why) in enumerate(checks):
    yy = GY + 38 + i * 26
    f.text(60, yy + 15, nm, 10.5, "start")
    f.text(170, yy + 15, why, 10, "start", color=MUTED)
    mark(247, yy, v0[i])
    mark(287, yy, v1[i])
f.text(60, GY + 156, "Gate 只覆盖作者想到的 trap → 还要盲评", 10.5, "start", color=RED)
# 盲 Solver + Reviewer
SX = 380
f.line(SX - 16, GY - 4, SX - 16, GY + 166, "#D5DAE1", 1, dash=True)
f.text(SX, GY + 6, "Solver 看不到验证器，独立跑 k 次", 12, "start", "bold")
outs = ["correct", "correct", "FP", "FN", "correct", "FP"]
for i, o in enumerate(outs):
    x = SX + i * 52
    col = {"correct": GREEN, "FP": RED, "FN": ORANGE}[o]
    f.rect(x, GY + 20, 46, 22, "#FFFFFF", col, 1.2, 4)
    f.text(x + 23, GY + 35, o, 10, "middle", "bold", col)
f.text(SX, GY + 62, "Reviewer 看不到 trap / 作者报告，按缺陷分类回放", 10.5, "start")
f.text(SX, GY + 80, "FP = 错解被收（测试弱、作弊）；FN = 对解被拒（太脆）", 10, "start", color=MUTED)
f.text(SX, GY + 106, "课程实测：同容器 v0 FP 50%、FN 67%", 10.5, "start", "bold", RED)
f.text(SX, GY + 124, "第 2 轮 FP 0、FN 0（候选池只 9 个解）", 10.5, "start", "bold", GREEN)
f.text(SX, GY + 142, "盲评抓出 Gate 漏掉的「过严」", 10.5, "start", color=MUTED)
# 状态机
CX = 760
f.line(CX - 16, GY - 4, CX - 16, GY + 166, "#D5DAE1", 1, dash=True)
f.text(CX, GY + 6, "规则 Controller（有限轮）", 12, "start", "bold")
states = [("clean", "立即交付", GREEN), ("usable", "存后备，继续求 clean", BLUE), ("disputed", "带发现送新 Author", ORANGE),
          ("unsolvable", "拒绝 / 丢弃", RED)]
for i, (nm, act, col) in enumerate(states):
    yy = GY + 22 + i * 34
    f.rect(CX, yy, 96, 26, "#FFFFFF", col, 1.4, 13)
    f.text(CX + 48, yy + 18, nm, 11, "middle", "bold", col)
    f.arrow(CX + 100, yy + 13, CX + 128, yy + 13, col, 1.1)
    f.text(CX + 134, yy + 18, act, 10.5, "start", "bold", col)
# 定向合成
DY = GY + 186
f.line(48, DY - 10, 1152, DY - 10, "#D5DAE1", 1, dash=True)
f.text(60, DY + 8, "定向补短板：线上失败 → pattern seed → 造题 → 策略能复现该错误才留", 12, "start", "bold")
f.chain(60, DY + 20, ["弱类别画像 / 线上失败 / 用户快照", "repo-fit 检查", "Author 造题 + Gate", "目标模型触发校准"], ORANGE, 18, 10.5)
f.verdict(60, DY + 70, False, "复现不了就人为加难 → 分布外题", 11)
f.verdict(60, DY + 90, True, "复现不了直接丢弃", 11)
KX = 680
f.text(KX, DY + 50, "必须和大池混训：KL(p‖q_{α}) 上界 log(1/(1−α))", 11.5, "start", "bold")
for k, (al, lab) in enumerate([(0.25, None), (0.5, None), (1.0, "∞ 发散")]):
    v = math.log(1 / (1 - al)) if al < 1 else None
    yy = DY + 62 + k * 22
    f.text(KX + 60, yy + 13, f"α = {al:g}", 10.5, "end", "bold")
    w = v * 200 if v is not None else 300
    f.rect(KX + 66, yy, w, 16, GREEN if v is not None else RED, "none", 0, 3, op=0.8)
    f.text(KX + 72 + w, yy + 13, f"≤ {v:.2f}" if v is not None else lab, 10.5, "start", "bold", GREEN if v is not None else RED)
f.text(KX, DY + 136, "α = 定向题占比；只训定向窄题会丢广谱能力", 10, "start", color=MUTED)
y = y0 + H3 + 20

# ================= ④ 验证器矩阵 → 奖励 =================
H4 = 330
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
f.text(KX, y + 8, "Kernel 奖励 R = 1[correct] · f(speedup)：三个候选", 12, "start", "bold")
cands = [("A：快 3×，但算错", 3.0, False, "0"), ("B：快 1.5×，正确", 1.5, True, "f(1.5)"), ("C：硬编码隐藏用例", 9.0, False, "≤ 参考")]
for k, (nm, sp, ok, r) in enumerate(cands):
    yy = y + 24 + k * 32
    f.text(KX + 150, yy + 16, nm, 10.5, "end", "bold", GREEN if ok else RED)
    f.rect(KX + 158, yy + 2, min(sp, 4) * 40, 18, "#DCEBFA", BLUE, 1, 3)
    f.text(KX + 162 + min(sp, 4) * 40, yy + 16, f"{sp:g}×", 10, "start", color=MUTED)
    mark(KX + 360, yy, ok, 70, 22, r)
f.text(KX, y + 132, "防作弊：隐藏用例 + 新随机输入 + 提前绑计时器，候选在独立子进程", 10, "start", color=MUTED)
f.text(KX, y + 150, "代码 RL 演进：单测奖励 → 补丁相似度（SWE-RL 41.0%）→ 可执行 Gym（DeepSWE ≈ 42%）", 10, "start", color=MUTED)
# 程序化
PY = y + 190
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

# ================= ⑥ 对比：信用分配 =================
H6 = 290
y0 = y
y = f.section(y0, H6, "⑥ 前 3 轮都做对、第 4 轮漏括号：结果奖励把 4 轮一起打成 −1；轮级折扣回报保住前面的好步骤",
              "RL.8.6")
r = [0.3, 0.3, 0.4, -1.0]


def G(g):
    out, acc = [0] * 4, 0
    for k in reversed(range(4)):
        acc = r[k] + g * acc
        out[k] = acc
    return out


turns = ["1 定位文件", "2 复现 bug", "3 找到时区分支", "4 改代码漏括号"]
TX = 300
for k, nm in enumerate(turns):
    f.text(TX + k * 120 + 50, y + 10, nm, 10.5, "middle", "bold", RED if k == 3 else INK)
rows = [("ORM：结果分广播", [-1.0] * 4, False), ("步级奖励 r_{k}", r, None), ("γ = 0", G(0), None), ("γ = 0.5", G(0.5), True),
        ("γ = 0.95", G(0.95), None)]
for i, (nm, vals, ok) in enumerate(rows):
    yy = y + 22 + i * 32
    f.text(TX - 12, yy + 17, nm, 11, "end", "bold", RED if ok is False else (GREEN if ok else INK))
    for k, v in enumerate(vals):
        acell(TX + k * 120 + 10, yy, v, 80, 24)
f.text(TX + 490, y + 39, "✗ 前 3 轮好步骤被「连坐」", 11, "start", "bold", RED)
f.text(TX + 490, y + 103, "只看眼前，不管最终成败", 10.5, "start", color=MUTED)
f.text(TX + 490, y + 135, "✓ 第 1、2 轮保持正向", 11, "start", "bold", GREEN)
f.text(TX + 490, y + 167, "−1 强烈倒灌回前面", 10.5, "start", color=ORANGE)
f.text(60, y + 196, "G_{k} = Σ_{j≥k} γ^{j−k} r_{j}", 11.5, "start", "bold")
f.text(300, y + 196, "Critic-free 也能拿步级信号：树状分叉同一中间状态算局部组内优势（TreeRL）、按相同状态分组（GiGPO）", 10.5, "start", color=MUTED)
f.text(300, y + 216, "步级奖励要防刷「稳赚小分」的工具调用", 10.5, "start", color=RED)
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

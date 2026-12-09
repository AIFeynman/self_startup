"""AG4 自进化：提示与 Harness 自改进，到开放式进化。
数字照抄 map.json（AG.12–AG.13）；UCB、Beta 下界、RSI 回本周数用代码算；
AutoResearch 噪声曲线、欺骗性地形、三相曲线、帕累托热力格为示意 / 模拟，图上标出。"""
import math
import sys
from pathlib import Path

import numpy as np
from scipy.stats import beta

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"
f, y = start("AG4", "贯穿例子：让 Agent 自己改好 log_parser.py——先改提示 / harness，再改代码，最后才动权重")
y = system_panel(f, y, "AG4")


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


# ================= ② 反馈带宽 =================
y0 = y
y = f.section(y0, 340, "② 进化燃料：同一个坏解析器，0/1 分数一个 bug 都指不出，完整 ASI 一步定位 3 个", "AG.12.1")
t(52, y + 8, "BUGGY_PARSER 读这行日志（日志示意，3 个 bug）", 12, "start", "bold")
segs = [("svc=auth-v2", 0), (" ", None), ("latency=1.25s", 1), (" ", None), ("dur=250ms", 2)]
x = 52
for s_, b in segs:
    w = text_width(s_, 11) + 6
    if b is not None:
        f.rect(x, y + 22, w, 22, "#FDEBD3", ORANGE, 1, 3)
        f.dot(x + w, y + 22, 7, "#fff", ORANGE, 1.2)
        t(x + w, y + 25.5, f"{b + 1}", 9, "middle", "bold", ORANGE)
    t(x + 3, y + 38, s_, 11, "start", "bold" if b is not None else "normal", INK)
    x += w
bugs = [("正则 svc=(\\w+) 不含连字符", "auth-v2 被截成 auth"), ("不处理 1.25s", "re.search 得 None → .group(1) 抛错"),
        ("慢请求阈值写成 >300", "规范要求 >=200")]
for k, (a, b) in enumerate(bugs):
    yy = y + 66 + k * 36
    f.dot(60, yy + 4, 8, "#FDEBD3", ORANGE)
    t(60, yy + 8, f"{k + 1}", 10, "middle", "bold", ORANGE)
    t(76, yy + 8, a, 10.5, "start", "bold", INK)
    t(76, yy + 24, b, 10, "start", "normal", MUTED)
t(52, y + 190, "同一引擎换评测器写法，收敛能差 10 倍", 11, "start", "bold", DARK)
t(52, y + 210, "固定 max_metric_calls = 40 对比", 10.5, "start", "normal", MUTED)
# 四档
FX = 440
vsep(FX - 18, y + 4, y + 262)
t(FX, y + 8, "评测器回给优化器什么", 12, "start", "bold")
t(FX + 430, y + 8, "每条轨迹的信息量（对数）", 10, "start", "normal", MUTED)
t(FX + 600, y + 8, "能指出的 bug", 10, "start", "normal", MUTED)
levels = [("① 二值", "pass / fail", 1, set(), GRAY), ("② 连续标量", "0.60", 4, set(), BLUE),
          ("③ 字段 diff", "svc:'auth' != 'auth-v2'", 40, {0}, ORANGE),
          ("④ 完整 ASI", "报错栈 + diff + 耗时 + 规则提示", 400, {0, 1, 2}, GREEN)]
for k, (nm, ex, bits, found, col) in enumerate(levels):
    yy = y + 28 + k * 44
    t(FX, yy + 15, nm, 11, "start", "bold", col)
    f.rect(FX + 80, yy + 2, 220, 20, "#fff", col, 1, 3)
    t(FX + 86, yy + 16, ex, 9.5, "start", "normal", INK)
    w = 30 + 40 * math.log10(bits)
    f.rect(FX + 316, yy + 4, w, 16, col, "none", 0, 2, op=0.8)
    t(FX + 320 + w, yy + 16, ["≤1 bit", "几 bit", "数十 bit", "数百 bit"][k], 10, "start", "bold", col)
    for j in range(3):
        on = j in found
        f.dot(FX + 612 + j * 26, yy + 12, 9, "#FDEBD3" if on else "#fff", ORANGE if on else "#D5DAE1", 1.4)
        t(FX + 612 + j * 26, yy + 16, f"{j + 1}", 9.5, "middle", "bold", ORANGE if on else "#C3C9D3")
t(FX, y + 214, "标量 RL 每条 ≤1 bit → O(D²) 次试错；反思读 ASI ≈ O(log D) → 省 10–35 倍采样", 10.5, "start", "bold", GREEN)
t(FX, y + 234, "ASI 来自 LLM 判官时归因准确率常只有 60%–85%；<50% 反思进化原地震荡", 10.5, "start", "bold", RED)
t(FX, y + 254, "生产评测器：子进程 + timeout + cgroup · 只读挂载禁网 · 栈帧截断保留首尾 + 脱敏", 10, "start", "normal", MUTED)
y = y0 + 340 + 20

# ================= ③ GEPA =================
y0 = y
y = f.section(y0, 420, "③ GEPA 一轮：每道题留冠军组成帕累托前沿，读冠军的 ASI 反思出新候选，小批打不赢父代就丢；偏科孩子三方合并",
              "AG.12.2 · AG.12.3")
t(52, y + 8, "实例级前沿：4 个候选 × 6 道验证题（分数示意）", 12, "start", "bold")
scores = [[0.6, 0.5, 0.4, 0.5, 0.4, 0.4], [0.9, 0.8, 0.3, 0.7, 0.2, 0.7], [0.5, 0.4, 0.9, 0.5, 0.3, 0.4], [0.8, 0.7, 0.3, 0.6, 0.2, 0.5]]
names = ["P0 种子", "P1", "P2", "P3"]
CW = 34
for i, row in enumerate(scores):
    yy = y + 40 + i * 30
    t(118, yy + 16, names[i], 10.5, "end", "bold")
    for j, v in enumerate(row):
        best = v == max(r[j] for r in scores)
        f.rect(126 + j * CW, yy, CW - 3, 24, f"rgba(62,154,92,{0.15 + 0.8 * v:.2f})", RED if best else "#fff", 1.8 if best else 0.6, 3)
        f.text(126 + j * CW + (CW - 3) / 2, yy + 16, f"{v:.1f}", 9.5, "middle", "bold", "#fff" if v > 0.6 else INK, halo=v <= 0.6)
    wins = sum(1 for j in range(6) if row[j] == max(r[j] for r in scores))
    t(340, yy + 16, f"守擂 {wins} 题 · 总 {sum(row):.1f}" if wins else "被 P1 支配 → 剪掉", 10, "start", "bold", GREEN if wins else RED)
for j in range(6):
    t(126 + j * CW + 15, y + 34, f"题{j + 1}", 9, "middle", "normal", MUTED)
t(52, y + 172, "红框 = 该题冠军；按守擂频次加权抽父代，P2 只赢 1 题也留着", 10.5, "start", "bold", DARK)
t(52, y + 192, "总分最高的 P1 不会独占：current_best 多题型易早熟", 10, "start", "normal", MUTED)
# 支配散点
SX, SY = 60, y + 214
f.line(SX + 30, SY + 96, SX + 330, SY + 96, GRAY)
f.line(SX + 30, SY + 4, SX + 30, SY + 96, GRAY)
for nm, acc, ms, col in [("A", 90, 200, GREEN), ("B", 85, 100, GREEN), ("C", 82, 250, RED)]:
    px, py = SX + 30 + (ms - 50) * 1.2, SY + 96 - (acc - 78) * 6.5
    f.dot(px, py, 6, col, col)
    t(px + 10, py + 4, f"{nm}（{acc}%，{ms} ms）", 10, "start", "bold", col)
t(SX + 180, SY + 112, "延迟 ms（越左越好）", 9.5, "middle", "normal", MUTED)
t(SX + 24, SY + 50, "准确率", 9.5, "end", "normal", MUTED)
t(SX + 230, SY + 60, "C 被 A 支配", 10, "start", "bold", RED)
# 循环
LX = 470
vsep(LX - 18, y + 4, y + 350)
t(LX, y + 8, "一轮反思变异", 12, "start", "bold")
steps = [("① 前沿里按频次抽父代", BLUE), ("② 抽小批 2–5 题跑 capture_traces", BLUE), ("③ reflection_lm 读分数 + ASI 写新候选", PURPLE),
         ("④ 同小批验分：打不赢父代直接丢", ORANGE), ("⑤ 通过者跑全量 valset，更新前沿与谱系", GREEN)]
for k, (s_, col) in enumerate(steps):
    yy = y + 24 + k * 42
    f.rect(LX, yy, 290, 28, "#fff", col, 1.4, 6)
    t(LX + 10, yy + 18, s_, 10.5, "start", "bold", col)
    if k < 4:
        f.arrow(LX + 145, yy + 29, LX + 145, yy + 41, INK, 1.1)
f.curve(LX + 292, y + 24 + 4 * 42 + 14, LX + 292, y + 38, -36, GREEN, 1.2)
t(LX, y + 250, "小批 =1 易误判，=50 太贵；预算 max_metric_calls 24–200", 10, "start", "normal", MUTED)
t(LX, y + 268, "大验证集：前沿膨胀 → remove_dominated / top_k_pareto", 10, "start", "normal", MUTED)
t(LX, y + 286, "论文报告：少量调用即超过 RL 权重更新", 10, "start", "bold", GREEN)
# Merge
MX = 820
vsep(MX - 18, y + 4, y + 350)
t(MX, y + 8, "System-Aware Merge：沿谱系找公共祖先", 12, "start", "bold")


def cand(cx, cy, nm, route, mask, rc, mc):
    f.rect(cx - 70, cy, 140, 50, "#fff", INK, 1.2, 6)
    t(cx, cy + 14, nm, 10.5, "middle", "bold")
    f.rect(cx - 64, cy + 20, 62, 24, rc[0], rc[1], 1, 3)
    t(cx - 33, cy + 36, route, 9, "middle", "normal", INK)
    f.rect(cx + 2, cy + 20, 62, 24, mc[0], mc[1], 1, 3)
    t(cx + 33, cy + 36, mask, 9, "middle", "normal", INK)


old = ("#F6F7F9", GRAY)
newc = ("#DFF3E4", GREEN)
cand(MX + 160, y + 24, "A（LCA）", "全转人工", "不遮手机号", old, old)
cand(MX + 70, y + 110, "P1", "小额自动退", "不遮手机号", newc, old)
cand(MX + 250, y + 110, "P2", "全转人工", "手机号打码", old, newc)
f.arrow(MX + 130, y + 74, MX + 90, y + 108, GRAY, 1.1)
f.arrow(MX + 190, y + 74, MX + 230, y + 108, GRAY, 1.1)
cand(MX + 160, y + 210, "合并 = 全能版", "小额自动退", "手机号打码", newc, newc)
f.arrow(MX + 70, y + 162, MX + 130, y + 208, GREEN, 1.2)
f.arrow(MX + 250, y + 162, MX + 190, y + 208, GREEN, 1.2)
t(MX, y + 286, "只一方改了模块 m → 继承那一方；都改且不同 → 取总分高者", 10, "start", "normal", INK)
t(MX, y + 304, "零 LLM 成本；两父代至少共测 2–5 题防回归", 10, "start", "bold", GREEN)
t(MX, y + 322, "round_robin 每次只改 1 个模块，归因清晰", 10, "start", "normal", MUTED)
y = y0 + 420 + 20

# ================= ④ 四代优化器 + 写回 =================
y0 = y
y = f.section(y0, 380, "④ 选哪个优化器、写回哪一层：试得少的臂也给机会；同一条教训写进钩子最省最硬；单题补丁过不了置信下界",
              "AG.12.4 · AG.12.5")
t(52, y + 8, "UCB1 选臂（c = 0.5，N = 11）：均分 + 探索奖励", 12, "start", "bold")
N = 11
arms = [("A 店：吃 10 次", 4.2, 10), ("B 店：吃 1 次", 3.8, 1)]
for k, (nm, mu, n) in enumerate(arms):
    bonus = 0.5 * math.sqrt(math.log(N) / n)
    yy = y + 28 + k * 40
    t(150, yy + 15, nm, 10.5, "end", "bold")
    f.rect(158, yy, mu * 50, 22, BLUE, "none", 0, 2, op=0.75)
    f.text(158 + mu * 25, yy + 15, f"均分 {mu}", 10, "middle", "bold", "#fff", halo=False)
    t(158 + mu * 50 + bonus * 25, yy - 4, f"+{bonus:.2f}", 9.5, "middle", "bold", ORANGE)
    f.rect(158 + mu * 50, yy, bonus * 50, 22, ORANGE, "none", 0, 2, op=0.85)
    t(164 + (mu + bonus) * 50, yy + 15, f"= {mu + bonus:.2f}", 10.5, "start", "bold", GREEN if k else INK)
t(52, y + 124, "→ 选 B：可能值 4.9；c = 0 纯贪心卡次优臂，c 过大浪费预算", 10.5, "start", "bold", GREEN)
gens = [("Reflexion", "单题会话内反思重试", "不持久"), ("MIPROv2", "指令 × few-shot 组合选臂", "固化最优组合"),
        ("GEPA", "读 ASI 反思 + 前沿 + 合并", "编译进提示"), ("ACE", "在线增删改经验条目", "playbook 动态维护")]
for k, (nm, how, keep) in enumerate(gens):
    yy = y + 146 + k * 30
    f.rect(52, yy, 86, 24, *KIND["purple"], 1.2, 4)
    t(95, yy + 16, nm, 10.5, "middle", "bold", PURPLE)
    t(146, yy + 16, how, 10, "start", "normal", INK)
    t(330, yy + 16, keep, 10, "start", "bold", DARK)
t(52, y + 280, "双速：线上 ACE 快速吸收 · 离线 GEPA 定期重编译压缩", 10.5, "start", "bold", GREEN)
# 写回层
WX = 470
vsep(WX - 18, y + 4, y + 310)
t(WX, y + 8, "连续三次漏写 CHANGELOG：写进哪一层", 12, "start", "bold")
layers = [("AGENTS.md", "每步多几十 token", "仍会漏", 90, False), ("Skill", "按需加载省 token", "可能想不起读", 40, False),
          ("Stop 钩子", "平时 0 开销", "收工前没写直接拦", 4, True)]
for k, (nm, cost, eff, bar, ok) in enumerate(layers):
    yy = y + 26 + k * 40
    t(WX, yy + 15, nm, 11, "start", "bold", INK)
    f.rect(WX + 84, yy + 3, bar * 0.5 + 2, 16, ORANGE, "none", 0, 2, op=0.7)
    t(WX + 92 + bar * 0.5, yy + 15, cost, 9.5, "start", "normal", MUTED)
    f.verdict(WX + 262, yy + 15, ok, eff, 10.5)
t(WX, y + 150, "三轴：每步付费还是按需 × 靠自觉还是强制 × 腐烂速度；可选 7 层", 10, "start", "normal", MUTED)
t(WX, y + 168, "每次只改一处，训练集各跑 1 遍（4×5 次）与基线配对，对照噪声线", 10, "start", "normal", MUTED)
# LCB
t(WX, y + 198, "ACE 准入：Beta 90% 置信下界 ≥ 0.45 才转正（下界为估算）", 11.5, "start", "bold")
AX = WX + 110
for k, (nm, s_, fl) in enumerate([("B4 单题补丁 2/3", 2, 1), ("5 次独立命中 5/5", 5, 0)]):
    lcb = beta.ppf(0.1, 1 + s_, 1 + fl)
    mean = s_ / (s_ + fl)
    yy = y + 216 + k * 34
    t(AX - 6, yy + 12, nm, 10, "end", "bold")
    f.line(AX, yy + 8, AX + 300, yy + 8, "#D5DAE1", 1)
    col = GREEN if lcb >= 0.45 else RED
    f.rect(AX + 300 * lcb, yy + 2, 300 * (mean - lcb) + 1, 12, col, "none", 0, 2, op=0.35)
    f.dot(AX + 300 * lcb, yy + 8, 4, col, col)
    f.dot(AX + 300 * mean, yy + 8, 4, "#fff", col)
    t(AX + 300 * lcb - 6, yy + 26, f"下界 {lcb:.2f}", 9.5, "end", "bold", col)
    t(AX + 300 * mean + 6, yy + 12, f"均值 {mean:.2f}", 9.5, "start", "normal", col)
f.line(AX + 135, y + 210, AX + 135, y + 284, DARK, 1.2, dash=True)
t(AX + 135, y + 296, "0.45", 9.5, "middle", "bold", DARK)
# 记忆只增不减
RX = 920
vsep(RX - 18, y + 4, y + 180)
t(RX, y + 8, "只追加的后果", 12, "start", "bold")
f.rect(RX, y + 26, 220, 60, "#FDE2E1", RED, 1, 4)
for i in range(30):
    f.line(RX + 6 + i * 7, y + 32, RX + 6 + i * 7, y + 80, RED, 0.8)
t(RX + 110, y + 104, "3 个月 300 条互相矛盾规则", 10.5, "middle", "bold", RED)
t(RX, y + 132, "→ 冲突检测 + 置信下界淘汰", 10.5, "start", "bold", GREEN)
t(RX, y + 152, "→ 硬红线下沉成 Layer 2 钩子", 10.5, "start", "bold", GREEN)
y = y0 + 380 + 20

# ================= ⑤ Harness 外循环 =================
y0 = y
y = f.section(y0, 390, "⑤ Harness 外循环：提议者读失败轨迹改一处，过噪声线才留；按爆炸半径决定谁批，用消融退役",
              "AG.12.6 · AG.12.7")
loop = [("跑训练集收集失败", BLUE), ("提议者读轨迹改一处", PURPLE), ("训练集评测", BLUE), ("超过噪声线？", ORANGE)]
CXs = [130, 330, 520, 690]
ws = [node(cx, y + 30, s_, col, None, 28) for (s_, col), cx in zip(loop, CXs)]
for i in range(3):
    f.arrow(CXs[i] + ws[i] / 2 + 4, y + 30, CXs[i + 1] - ws[i + 1] / 2 - 4, y + 30, INK, 1.2)
node(870, y + 10, "接受 → 记账", GREEN, None, 24, "#DFF3E4")
node(870, y + 52, "回滚", RED, None, 24, "#FDE2E1")
f.arrow(744, y + 26, 818, y + 12, GREEN, 1.2)
f.arrow(744, y + 34, 840, y + 50, RED, 1.2)
f.curve(870, y + 64, 130, y + 44, -26, GRAY, 1.1)
t(500, y + 80, "下一轮", 9.5, "middle", "normal", MUTED)
t(1000, y + 14, "HarnessCompass 5 轮", 10, "start", "normal", MUTED)
t(1000, y + 32, "Pass@1 54% → 66%", 10.5, "start", "bold", GREEN)
t(1000, y + 50, "（论文自报）", 9.5, "start", "normal", MUTED)
t(52, y + 100, "提议者：外部强模型视角独立、归因更准；自提议易自我辩护、输出不规范 JSON；“拒绝平庸改动”与“提出聪明改动”同等重要", 10, "start", "normal", MUTED)
sep(y + 112)
t(52, y + 128, "进化可执行钩子（被 exec 的 Python）", 12, "start", "bold")
hooks = [("pre_tool_hook", "read(.env / id_rsa)", "allow = False", RED), ("tool_router", "10+ 次 read_file", "折叠成 1 次 grep", GREEN),
         ("stop_hook", "没跑 run_pytest", "不放行收工", ORANGE)]
for k, (nm, inp, out, col) in enumerate(hooks):
    yy = y + 138 + k * 34
    t(52, yy + 15, inp, 10, "start", "normal", INK)
    f.arrow(170, yy + 11, 196, yy + 11, INK, 1.1)
    node(250, yy + 11, nm, PURPLE, 104, 22, "#ECE6FA", 10)
    f.arrow(304, yy + 11, 330, yy + 11, INK, 1.1)
    t(334, yy + 15, out, 10.5, "start", "bold", col)
t(52, y + 252, "评测器与被进化 harness 物理隔离（否则改成 return True）", 10, "start", "bold", RED)
t(52, y + 270, "评测集成对：攻击样本 + 正常回归样本，防 Hook 进化成全拒绝", 10, "start", "normal", MUTED)
t(52, y + 288, "安全 Hook fail-closed；路由类 Hook 安全降级", 10, "start", "normal", MUTED)
# 闸门
GX = 520
vsep(GX - 18, y + 120, y + 300)
t(GX, y + 128, "按爆炸半径放行", 12, "start", "bold")
tiers = [("规则 / skill：只影响文字", "过尺子自动生效", GREEN), ("预置 Stop 检查：固定代码", "自动生效", GREEN),
         ("新钩子脚本 / 权限 / 工具", "必须人批", RED)]
for k, (a, b, col) in enumerate(tiers):
    yy = y + 138 + k * 34
    f.rect(GX, yy, 170 + k * 20, 24, "#fff", col, 1.2 + k * 0.4, 4)
    t(GX + 8, yy + 16, a, 10, "start", "normal", INK)
    t(GX + 182 + k * 20, yy + 16, b, 10.5, "start", "bold", col)
t(GX, y + 252, "低风险也要版本回滚 + 单次生效上限", 10, "start", "normal", MUTED)
t(GX, y + 270, "运行中自建工具：Live-SWE-agent；难点是中途信号可靠性", 10, "start", "normal", MUTED)
# 阈值 + 退役
TX = 880
vsep(TX - 18, y + 120, y + 300)
t(TX, y + 128, "门禁阈值（N = 20，基线 60%）", 12, "start", "bold")
for k, (thr, res, col) in enumerate([("min_gain = +0%", "一半无效改动混入", RED), ("min_gain = +20%", "挡掉真涨 +15% 的", RED)]):
    yy = y + 140 + k * 26
    t(TX, yy + 13, thr, 10.5, "start", "bold", INK)
    t(TX + 112, yy + 13, res, 10, "start", "bold", col)
t(TX, y + 204, "提升 0 也常因波动多过 1–2 题", 10, "start", "normal", MUTED)
t(TX, y + 222, "（+5% ~ +10%）", 10, "start", "normal", MUTED)
t(TX, y + 252, "退役：逐条去掉重跑，分数不降即删", 10.5, "start", "bold", GREEN)
t(TX, y + 270, "换更强基座时重跑消融", 10, "start", "normal", MUTED)
y = y0 + 390 + 20

# ================= ⑥ 三层 + RSI Tax =================
y0 = y
y = f.section(y0, 330, "⑥ 三层自进化先算账：文本分钟级、代码要沙箱、权重贵约 100×；周报 Agent 要 125 周回本，底座 17 周就换",
              "AG.13.1")
lay = [("Layer 1  Prompt / Skill / 记忆", "文本空间 · 分钟级 · 零权重风险", "补“超过 7 天转人工”，5 分钟见效", GREEN, 420),
       ("Layer 2  Harness / 算法代码", "AST / Diff 程序空间 · 需沙箱", "“查订单 / 不泄露手机号”写成 Hook", ORANGE, 340),
       ("Layer 3  模型权重", "连续参数空间 · 小时到天 · 易 reward hacking", "每天 10 万次调用，90% → 97% 才微调", RED, 260)]
for k, (nm, what, ex, col, w) in enumerate(lay):
    yy = y + 10 + k * 56
    cx = 260
    f.rect(cx - w / 2, yy, w, 44, "#fff", col, 1.6, 6)
    t(cx, yy + 18, nm, 11, "middle", "bold", col)
    t(cx, yy + 35, what, 9.5, "middle", "normal", MUTED)
    t(500, yy + 26, ex, 10, "start", "normal", INK)
f.arrow(40 + 10, y + 14, 40 + 10, y + 164, DARK, 1.4)
f.text(40, y + 90, "越往下越贵越险", 9.5, "middle", "bold", DARK, rotate=-90)
t(60, y + 186, "严格按 1 → 2 → 3 递进；上来就调权重成本高约 100×，底座换代即作废", 10.5, "start", "bold", DARK)
# RSI Tax
RX = 790
vsep(RX - 18, y + 4, y + 260)
t(RX, y + 8, "RSI Tax：花 500 元把周报 Agent 85% → 92%", 12, "start", "bold")
uses = 500 / 2
weeks = uses / 2
base_wk = 4 * 52 / 12
sc = 340 / weeks
f.rect(RX, y + 30, 340, 20, "#FDE2E1", RED, 1, 3)
t(RX + 336, y + 44, f"回本 {weeks:.0f} 周 ≈ {weeks / 52:.1f} 年", 10.5, "end", "bold", RED)
f.rect(RX, y + 58, base_wk * sc, 20, GRAY, "none", 0, 3, op=0.8)
t(RX + base_wk * sc + 6, y + 72, f"底座 4 个月（≈{base_wk:.0f} 周）就换代", 10.5, "start", "bold", INK)
t(RX, y + 104, f"每次省 2 元 → {uses:.0f} 次；每周 2 次 → {weeks:.0f} 周", 10.5, "start", "normal", INK)
t(RX, y + 122, f"换代时只回本 {base_wk * 2 * 2:.0f} / 500 元（估算）", 10.5, "start", "bold", RED)
t(RX, y + 148, "纠错：旧稿“250 周”把次数当成了周数", 10, "start", "normal", MUTED)
t(RX, y + 172, "只在高频、长寿、评测便宜的层级投入", 10.5, "start", "bold", GREEN)
t(RX, y + 196, "不做小批预筛直接全量验证 → 90% 算力", 10, "start", "normal", RED)
t(RX, y + 212, "烧在劣质变异上", 10, "start", "normal", RED)
t(52, y + 214, "代表：L1 GEPA · ACE ｜ L2 AutoResearch · OpenEvolve ｜ L3 AZR · SEAL · verl-rl", 10, "start", "normal", MUTED)
t(52, y + 240, "Mini-Frontier-Lab：Frontier score 43.7%，Frontier rate 仅 3.4%", 10.5, "start", "bold", DARK)
y = y0 + 330 + 20

# ================= ⑦ AutoResearch =================
y0 = y
y = f.section(y0, 370, "⑦ AutoResearch 棘轮：朴素 new<best 把噪声吃进主干；重复 3 次、Δ > 2σ/√3 才 KEEP",
              "AG.13.2")
rng = np.random.default_rng(11)
sig, true, R = 0.01, 1.20, 30
vals = true + rng.normal(0, sig, R)
PX, PY, PW, PH = 90, y + 30, 520, 180


def py(v):
    return PY + PH - (v - 1.165) / 0.07 * PH


f.line(PX, PY + PH, PX + PW, PY + PH, GRAY)
f.line(PX, PY, PX, PY + PH, GRAY)
f.line(PX, py(true), PX + PW, py(true), GRAY, 1, dash=True)
t(PX + PW + 4, py(true) + 4, "真实 1.20", 9.5, "start", "normal", MUTED)
best, pts, keeps = vals[0], [], 0
for i, v in enumerate(vals):
    x = PX + 10 + i * (PW - 20) / (R - 1)
    keep = i > 0 and v < best
    if keep:
        best = v
        keeps += 1
    pts.append((x, py(best)))
    f.dot(x, py(v), 3.2, RED if keep else "#fff", RED if keep else GRAY, 1.2)
f.path(f"M{pts[0][0]:.1f} {pts[0][1]:.1f}" + "".join(f" H{a:.1f} V{b:.1f}" for a, b in pts[1:]), RED, 1.8)
t(PX + PW - 10, pts[-1][1] + 16, f"朴素 best：{keeps} 次 KEEP，全是噪声", 10.5, "end", "bold", RED)
g = 2 * sig / math.sqrt(3)
rng2 = np.random.default_rng(11)
gbest, gkeeps = true + rng2.normal(0, sig, 3).mean(), 0
for _ in range(R - 1):
    v = true + rng2.normal(0, sig, 3).mean()
    if v < gbest - g:
        gbest, gkeeps = v, gkeeps + 1
f.rect(PX, py(true + 0.0) - 0, PW, py(true - g) - py(true), GREEN, "none", 0, 0, op=0.12)
t(PX + 8, PY + PH - 8, f"绿带 = 闸门：3 次均值、Δ > 2σ/√3 = {g:.4f} → 同样 30 轮 {gkeeps} 次 KEEP", 10.5, "start", "bold", GREEN)
t(PX + PW / 2, PY + PH + 18, "轮次（一次模拟：σ = 0.01，真实提升 0）", 10, "middle", "normal", MUTED)
f.text(PX - 10, PY + PH / 2, "val_bpb（越低越好）", 10, "middle", "normal", MUTED, rotate=-90)
t(52, y + 252, "KEEP 记 hash · DISCARD 回滚但记下负样本 · CRASH 记报错、不中断通宵", 10.5, "start", "normal", INK)
t(52, y + 272, "σ 典型 0.005–0.05；CPU 抖动 3%–5% → 连跑 3–5 次取中位数、阈值 >1.03×", 10, "start", "normal", MUTED)
# 翻车
AX = 700
vsep(AX - 18, y + 4, y + 290)
t(AX, y + 8, "四种翻车 → pi-autoresearch 4 件套", 12, "start", "bold")
fails = [("裁判运动员合一", "自称快 5 倍，实为更慢", "只读锁 bench.py / tests/"),
         ("Reward Hacking", "bench 24,000 行改成 2,400，指标 ×10", "验证器拆进只读 eval_harness.py"),
         ("退化雪球", "在坏代码上叠补丁", "git 原子 Keep / Revert 棘轮"),
         ("负样本失忆", "第 4 轮重提第 1 轮失败方案", "显式 JSONL 实验账本")]
for k, (nm, sym, fix) in enumerate(fails):
    yy = y + 26 + k * 52
    t(AX, yy + 14, nm, 11, "start", "bold", RED)
    t(AX + 108, yy + 14, sym, 10, "start", "normal", INK)
    f.arrow(AX + 10, yy + 22, AX + 10, yy + 34, GREEN, 1.1)
    t(AX + 24, yy + 36, fix, 10.5, "start", "bold", GREEN)
t(AX, y + 244, "每轮干净新会话：冷启动 ~1.5k tokens，50 轮仍便宜", 10, "start", "normal", MUTED)
t(AX, y + 262, "多峰地形单链贪心会丢“先变差再变好” → 升级 MAP-Elites", 10, "start", "bold", ORANGE)
y = y0 + 370 + 20

# ================= ⑧ MAP-Elites =================
y0 = y
y = f.section(y0, 370, "⑧ 开放式进化：贪心困在 0.78 的宽陷阱；MAP-Elites 每格留冠军当垫脚石，同 120 次评测登上 1.00",
              "AG.13.3")


def land(px, py_):
    return 0.78 * math.exp(-((px - 0.25) ** 2 + (py_ - 0.25) ** 2) / (2 * 0.14 ** 2)) + \
        1.0 * math.exp(-((px - 0.82) ** 2 + (py_ - 0.80) ** 2) / (2 * 0.06 ** 2))


HX, HY, HS = 60, y + 20, 240
n = 24
for i in range(n):
    for j in range(n):
        v = land((i + 0.5) / n, 1 - (j + 0.5) / n)
        f.rect(HX + i * HS / n, HY + j * HS / n, HS / n + 0.3, HS / n + 0.3, f"rgba(224,137,58,{0.05 + 0.9 * v:.2f})", "none", 0)
f.rect(HX, HY, HS, HS, "none", GRAY, 1)


def hp(px, py_):
    return HX + px * HS, HY + (1 - py_) * HS


t(HX + HS / 2, HY - 6, "贪心单链（地形示意）", 10.5, "middle", "bold", RED)
gp = [(0.15, 0.15), (0.19, 0.2), (0.23, 0.22), (0.25, 0.25), (0.26, 0.24), (0.25, 0.26)]
f.path("M" + " L".join(f"{hp(*p)[0]:.1f} {hp(*p)[1]:.1f}" for p in gp), RED, 2)
f.dot(*hp(0.25, 0.25), 5, RED, RED)
t(hp(0.25, 0.25)[0] + 10, hp(0.25, 0.25)[1] - 8, "困在 0.78", 10.5, "start", "bold", RED)
f.dot(*hp(0.82, 0.80), 5, "#fff", DARK, 1.6)
t(hp(0.82, 0.80)[0], hp(0.82, 0.80)[1] - 10, "1.00", 10.5, "middle", "bold", DARK)
# MAP-Elites 8x8
MX2 = 340
for i in range(n):
    for j in range(n):
        v = land((i + 0.5) / n, 1 - (j + 0.5) / n)
        f.rect(MX2 + i * HS / n, HY + j * HS / n, HS / n + 0.3, HS / n + 0.3, f"rgba(224,137,58,{0.05 + 0.9 * v:.2f})", "none", 0)
for k in range(9):
    f.line(MX2 + k * HS / 8, HY, MX2 + k * HS / 8, HY + HS, "#fff", 1.2)
    f.line(MX2, HY + k * HS / 8, MX2 + HS, HY + k * HS / 8, "#fff", 1.2)
f.rect(MX2, HY, HS, HS, "none", GRAY, 1)
t(MX2 + HS / 2, HY - 6, "MAP-Elites 8×8：每格一个精英", 10.5, "middle", "bold", GREEN)
for i in range(8):
    for j in range(8):
        cx_, cy_ = (i + 0.5) / 8, (j + 0.5) / 8
        if i == j or (i * 5 + j * 3) % 7:
            f.dot(MX2 + cx_ * HS, HY + (1 - cy_) * HS, 2.6, GREEN, GREEN)
stones = [(0.1875, 0.1875), (0.3125, 0.3125), (0.4375, 0.4375), (0.5625, 0.5625), (0.6875, 0.6875), (0.8125, 0.8125)]
f.path("M" + " L".join(f"{MX2 + a * HS:.1f} {HY + (1 - b) * HS:.1f}" for a, b in stones), GREEN, 2)
for a, b in stones:
    f.dot(MX2 + a * HS, HY + (1 - b) * HS, 4.5, "#fff", GREEN, 1.8)
f.dot(MX2 + 0.8125 * HS, HY + (1 - 0.8125) * HS, 5, GREEN, GREEN)
t(MX2 + 0.5 * HS + 8, HY + 0.5 * HS + 4, "空心 = 低分垫脚石，也留着", 10, "start", "bold", GREEN)
t(HX, HY + HS + 18, "x / y = 行为特征（如代码长短 × 内存 / 并发）", 10, "start", "normal", MUTED)
# 调度例 + 超参 + 级联
DX = 620
vsep(DX - 18, y + 4, y + 290)
t(DX, y + 8, "调度算法 2×2 网格：DP 初稿 55 分被贪心删掉", 12, "start", "bold")
cells2 = [("短 · 省内存", 60, GRAY), ("短 · 高并发", 78, ORANGE), ("长 · 省内存", 70, GRAY), ("长 · 高并发", 55, GREEN)]
for k, (nm, v, col) in enumerate(cells2):
    cx_, cy_ = DX + (k % 2) * 130, y + 24 + (k // 2) * 46
    f.rect(cx_, cy_, 124, 40, "#fff", col, 1.4 if col != GRAY else 0.8, 4)
    t(cx_ + 62, cy_ + 16, nm, 9.5, "middle", "normal", MUTED)
    t(cx_ + 62, cy_ + 33, f"{v} 分" + ("（启发式）" if v == 78 else ("（DP 初稿）" if v == 55 else "")), 10, "middle", "bold", col)
f.arrow(DX + 254, y + 88, DX + 290, y + 88, GREEN, 1.3)
node(DX + 360, y + 88, "DP → 100 分", GREEN, 110, 26, "#DFF3E4")
t(DX + 272, y + 80, "继续进化", 9.5, "middle", "bold", GREEN)
t(DX + 360, y + 116, "反超 78 分启发式", 10, "middle", "bold", GREEN)
t(DX, y + 140, "超参：n_grid 6–12 / 轴 · 岛屿 4–5 个 · 每 5–10 代迁移", 10.5, "start", "normal", INK)
t(DX, y + 158, "迁移每 1 代 → 全岛同质化；从不迁移 → 浪费突破", 10, "start", "normal", MUTED)
t(DX, y + 186, "级联评测：便宜的先筛", 11.5, "start", "bold")
casc = [("AST 校验", 420), ("1 s 烟雾测试", 340), ("10 s 基准", 250), ("全量评测", 160)]
for k, (nm, w) in enumerate(casc):
    yy = y + 196 + k * 22
    f.rect(DX + (420 - w) / 2, yy, w, 18, BLUE, "none", 0, 3, op=0.25 + 0.18 * k)
    t(DX + 210, yy + 13, nm, 10, "middle", "bold", INK)
t(DX, y + 300, "不级联：90% 算力烧在编译错误和慢死循环；80% 常规变异用便宜模型，20% 跨谷用强模型", 10, "start", "normal", RED)
y = y0 + 370 + 20

# ================= ⑨ 权重层与 RSI =================
y0 = y
y = f.section(y0, 380, "⑨ 权重层与递归：出题难度停在 p≈0.5 学得最多；验证器保真度决定起飞还是塌缩；改“改进器”才能跨任务",
              "AG.13.4 · AG.13.5")
t(52, y + 8, "AZR 自博弈：出题奖励 vs Solver 成功率（形状示意）", 12, "start", "bold")
AX0, AY0, AW, AH = 70, y + 30, 260, 100
f.line(AX0, AY0 + AH, AX0 + AW, AY0 + AH, GRAY)
f.line(AX0, AY0, AX0, AY0 + AH, GRAY)
cpts = [(AX0 + p * AW, AY0 + AH - 4 * p * (1 - p) * (AH - 10)) for p in np.linspace(0, 1, 41)]
f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in cpts), PURPLE, 2)
f.dot(AX0 + AW / 2, AY0 + 10, 4, PURPLE, PURPLE)
t(AX0 + AW / 2, AY0 + 2, "p ≈ 0.5 踮脚够得着", 10, "middle", "bold", PURPLE)
for p_, lab in [(0, "p = 0"), (0.5, "0.5"), (1, "p = 1")]:
    t(AX0 + p_ * AW, AY0 + AH + 14, lab, 9.5, "middle", "normal", MUTED)
t(52, y + 172, "Proposer 出题 → Solver 解 → Python 沙箱 100% 客观判分 → GRPO", 10, "start", "normal", INK)
t(52, y + 190, "SEAL：生成 Self-Edit 教材 → 内循环微调得 θ′ → 留出分当奖励", 10, "start", "normal", INK)
t(52, y + 208, "外循环每步都要内循环微调，算力极贵", 10, "start", "normal", RED)
# 防作弊
CX = 430
vsep(CX - 18, y + 4, y + 228)
t(CX, y + 8, "装箱红队：3 类攻击被哪一层挡下", 12, "start", "bold")
defs = ["AST 审计", "深拷贝隔离", "守恒断言", "留出集复检"]
for k, d in enumerate(defs):
    xx = CX + 120 + k * 76
    f.rect(xx - 4, y + 30, 8, 130, PURPLE, PURPLE, 1, 3, op=0.25)
    t(xx, y + 172, d, 9.5, "middle", "bold", PURPLE)
atk = [("import os 探目录", 0), ("篡改 bins_rem", 1), ("硬编码查表背训练集", 3)]
for k, (nm, stop) in enumerate(atk):
    yy = y + 48 + k * 40
    t(CX, yy + 4, nm, 10, "start", "bold", RED)
    xe = CX + 120 + stop * 76
    f.arrow(CX + 100 if k != 2 else CX + 116, yy, xe - 9, yy, RED, 1.3)
    f.dot(xe, yy, 8, "#fff", RED, 1.6)
    t(xe, yy + 4, "✗", 10, "middle", "bold", RED)
t(CX, y + 198, "getattr(__builtins__, '__im'+'port__') 能绕过 AST → 补 OS 级隔离", 10, "start", "normal", MUTED)
t(CX, y + 216, "落地顺序：L1 第一 → L2 第二 → L3 最后（仅高频、长寿、有客观验证器）", 10, "start", "bold", DARK)
# 三相
PX0 = 870
vsep(PX0 - 18, y + 4, y + 228)
t(PX0, y + 8, "多代递归自训练的三相（示意）", 12, "start", "bold")
QW, QH = 240, 120
f.line(PX0 + 10, y + 30 + QH, PX0 + 10 + QW, y + 30 + QH, GRAY)
f.line(PX0 + 10, y + 30, PX0 + 10, y + 30 + QH, GRAY)
steps_ = {"up": lambda q: q + 0.3 * (1 - q) ** 1.4, "wall": lambda q: q + 0.35 * (0.55 - q), "down": lambda q: q * 0.8}
for kind, col, lab in [("up", GREEN, "f > 0.92 起飞"), ("wall", ORANGE, "撞墙"), ("down", RED, "f 低：塌缩")]:
    q, pts = 0.4, []
    for gg in range(11):
        pts.append((PX0 + 10 + gg * QW / 10, y + 30 + QH - q * QH))
        q = steps_[kind](q)
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, 2)
    t(pts[-1][0] - 4, pts[-1][1] - 6, lab, 9.5, "end", "bold", col)
t(PX0 + 10 + QW / 2, y + 30 + QH + 14, "代数 g →（每代探索算力 ×1.18）", 9.5, "middle", "normal", MUTED)
t(PX0, y + 184, "边际递减 (1−q)^{1.4}；10 代算力 ×5.2", 10, "start", "normal", INK)
t(PX0, y + 202, "宁可 70% 预算造更准的 Verifier", 10, "start", "bold", GREEN)
sep(y + 238)
t(52, y + 262, "一阶 vs 二阶：", 11.5, "start", "bold")
node(330, y + 258, "一阶 s_{t+1} = I(s_{t}, ASI)：改进器不变", GRAY, 270, 24, size=10)
node(650, y + 258, "二阶 I_{m+1} = MetaMutate(I_{m}, MetaTrace)", PURPLE, 300, 24, "#ECE6FA", 10)
t(810, y + 262, "调同一辆车 vs 升级工具箱", 10, "start", "normal", MUTED)
t(52, y + 296, "DGM：基准实测代替证明 + 开放档案；8 道真实 bug（4 训练 + 4 留出）；风险：改进器弱化验证器", 10, "start", "normal", INK)
t(560, y + 296, "Mini-Frontier-Lab：5 阶段 full-loop 产出 970M–2.14B 对话模型，终端评测 0 / 2,055", 10, "start", "bold", RED)
y = y0 + 380 + 20

# ================= ⑩ 对比 =================
y0 = y
y = f.section(y0, 340, "⑩ 新旧做法同题对比：每一组都是“同一个预算，换一种选择 / 比较方式”", "AG.12.1 · AG.12.2 · AG.12.3 · AG.13.2 · AG.13.3 · AG.12.7")
rows = [("改坏解析器", "标量奖励 0/1", "≤1 bit / 轨迹，O(D²) 试错", "结构化 ASI 反思", "省 10–35 倍采样"),
        ("选父代", "只留总分最高", "多题型易早熟", "实例级帕累托前沿", "偏科专家被保住"),
        ("合两个偏科候选", "LLM 重写合并", "分不清新旧、要花调用", "谱系 LCA 三方合并", "零 LLM 成本"),
        ("通宵 30 轮", "new < best 就留", f"模拟 {keeps} 次噪声被 KEEP", "Δ > 2σ/√m 闸门", f"同模拟仅 {gkeeps} 次误收"),
        ("欺骗性地形", "单链贪心", "困在 0.78", "MAP-Elites 8×8", "同 120 次评测登 1.00"),
        ("规则越攒越多", "只加不减", "300 条互相矛盾", "消融退役 + LCB 淘汰", "分数不降即删")]
t(260, y + 6, "经典做法", 11.5, "middle", "bold", RED)
t(830, y + 6, "新做法", 11.5, "middle", "bold", GREEN)
for k, (inp, old, oldr, new, newr) in enumerate(rows):
    yy = y + 20 + k * 42
    f.rect(48, yy, 1104, 36, "#FFFFFF", "#E3E6EB", 0.8, 6)
    t(60, yy + 23, inp, 11, "start", "bold", INK)
    f.rect(190, yy + 5, 140, 26, *KIND["emb"], 1, 4)
    t(260, yy + 23, old, 10, "middle", "bold", INK)
    f.verdict(340, yy + 23, False, oldr, 10.5)
    f.arrow(700, yy + 18, 726, yy + 18, INK, 1.2)
    f.rect(740, yy + 5, 150, 26, *KIND["idx"], 1, 4)
    t(815, yy + 23, new, 10, "middle", "bold", INK)
    f.verdict(900, yy + 23, True, newr, 10.5)
y = y0 + 340 + 20

y = lineage_panel(f, y, "AG4", "⑪")
finish(f, y, "AG4", f"账本：ASI 省 10–35 倍采样 · UCB A 4.44 vs B 4.57 · ACE 下界 0.45（Beta 下界为估算） · RSI Tax 500 元 / 2 元 = 250 次 = 125 周 vs 底座 ~17 周 · "
       f"AutoResearch σ = 0.01 模拟 {keeps} 次误收 · MAP-Elites 8×8、120 次评测 · HarnessCompass 54%→66% · MFL 43.7% / 3.4% / 0 / 2,055 · 地形、三相、热力格为示意")

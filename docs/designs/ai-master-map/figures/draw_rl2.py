"""RL2：RL 数值、奖励与推理 RL（RL.4–RL.6）。
贯穿例子：同一道题（标准答案 18），模型回答「…答案：18.00」，从判分、组合奖励、难度调度、效率惩罚一路走到 FP4 rollout 权重同步。
数字来源 map.json：strict / flexible、PRM800K 80 万、翻转 15%–35%、每 100 字 +0.3~0.8、Kappa ≥ 0.75、30% / 30% 难度、γ 1~2、
总 token −20%、约 80% 长度、C_max < 1、约 200,000 词表行、ε 1e-15 → 1e-7、BF16 7 位 / FP16 10 位尾数、lr 1e-5 / 1e-6、r 4~16 vs 32~256、
RL 用 21% 预训练算力。示意：RM 分数、PRM 步分、P(Yes)、组内奖励、轮数与每轮 token、k(b) 的 τ、各类梯度量级，图上标出。"""
import math
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"


def acell(x, y, v, w=56, h=24, vmax=2.0, fmt="{:+.2f}"):
    a = max(0.08, min(1.0, abs(v) / vmax))
    if abs(v) < 1e-9:
        f.rect(x, y, w, h, "#FFFFFF", GRAY, 0.8, 3)
        f.text(x + w / 2, y + h / 2 + 4, "0", 10.5, "middle", "bold", GRAY)
        return
    col = (62, 154, 92) if v > 0 else (217, 45, 32)
    f.rect(x, y, w, h, f"rgba{(*col, round(a * 0.55, 2))}", f"rgb{col}", 1, 3)
    f.text(x + w / 2, y + h / 2 + 4, fmt.format(v), 10.5, "middle", "bold", f"rgb{col}")


def zs(v):
    m, sd = sum(v) / len(v), st.stdev(v)
    return [(x - m) / sd if sd else 0.0 for x in v]


def score(x, y, v, ok=None, w=58):
    col = GREEN if ok else (RED if ok is False else DARK)
    f.rect(x, y, w, 26, "#FFFFFF", col, 1.6, 6)
    f.text(x + w / 2, y + 18, v, 12.5, "middle", "bold", col)


f, y = start("RL2", "贯穿例子：同一道题（标准答案 18），模型答「……答案：18.00」——判分、组合奖励、难度调度、效率惩罚、FP4 权重同步")
y = system_panel(f, y, "RL2")

# ================= ② 奖励从哪来：同一个回答过 5 种判分器 =================
H2 = 450
y0 = y
y = f.section(y0, H2, "② 同一个回答过 5 种判分器：规则看口径，RM 给相对分，PRM 逐步，GenRM 先想再判，Rubric 逐条",
              "RL.5.1 · RL.5.2 · RL.5.3 · RL.5.4 · RL.5.5")
f.rect(60, y + 20, 150, 120, *KIND["emb"], 1.4, 8)
f.text(135, y + 44, "回答 y", 13, "middle", "bold")
f.text(135, y + 70, "步 1：设鸡 x 只", 10.5, "middle")
f.text(135, y + 90, "步 2：2x + 4y = 56", 10.5, "middle")
f.text(135, y + 110, "步 3：答案：18.00", 10.5, "middle", "bold", RED)
f.text(135, y + 158, "标准答案 18", 11, "middle", "bold", GREEN)
JX, SX = 300, 1060
rows = [("规则 RLVR", 0), ("ORM（BT）", 1), ("PRM 过程", 2), ("GenRM 推理型", 3), ("Rubric + 红线", 4)]
RH = 74
for name, k in rows:
    ry = y + 6 + k * RH
    f.arrow(212, y + 80, JX - 6, ry + 20, "#C3C9D3", 0.9)
    f.text(JX, ry + 14, name, 12.5, "start", "bold", [BLUE, PURPLE, ORANGE, GREEN, RED][k])
    if k < 4:
        f.line(JX, ry + RH - 8, 1140, ry + RH - 8, "#E3E6EB", 0.8)
# 规则
ry = y + 6
for j, (nm, rule, v, ok) in enumerate([("strict", "只认「#### 18」", "0", False), ("flexible", "取最后一个数", "1", True),
                                       ("Math-Verify", "18.00 ≡ 18 符号等价", "1", True)]):
    xx = JX + 130 + j * 230
    f.text(xx, ry + 14, nm, 11, "start", "bold")
    f.text(xx, ry + 32, rule, 10, "start", color=MUTED)
    score(xx + 140, ry + 6, v, ok, 40)
f.text(JX, ry + 52, "strict：冷启动几乎全 0、防钻空子强；flexible：易误抓结尾闲话里的数字", 10, "start", color=MUTED)
# ORM
ry = y + 6 + RH
f.text(JX + 130, ry + 16, "偏好对训练：r(y_{w}) = 1.2，r(y_{l}) = 0.4", 11, "start")
f.text(JX + 130, ry + 36, f"loss = −log σ(1.2 − 0.4) = {-math.log(1 / (1 + math.exp(-0.8))):.2f}", 11, "start", "bold", PURPLE)
f.text(JX + 470, ry + 16, "只学到「谁比谁好」→ RL 里要归一化", 10.5, "start", color=MUTED)
f.text(JX + 470, ry + 36, "离训练分布越远越易被利用", 10.5, "start", color=RED)
score(SX, ry + 8, "0.73", None)
# PRM
ry = y + 6 + 2 * RH
for j, (s_, ok) in enumerate([(0.9, True), (0.8, True), (0.2, False)]):
    xx = JX + 130 + j * 90
    f.rect(xx, ry + 4, 80, 26, "#DFF3E4" if ok else "#FDE2E1", GREEN if ok else RED, 1.2, 4)
    f.text(xx + 40, ry + 22, f"步 {j + 1}：{s_}", 11, "middle", "bold", GREEN if ok else RED)
f.text(JX + 410, ry + 16, "人工 80 万步标 → MC 续写估计 → 隐式 PRM", 10.5, "start", color=MUTED)
f.text(JX + 410, ry + 36, "R1 弃用：步骤难切、易刷中间分、要重训", 10.5, "start", color=RED)
f.text(JX + 130, ry + 52, "全错题也能用步分 [0,1,1,2] 拉开组内方差", 10, "start", color=MUTED)
score(SX, ry + 8, "定位步 3", None, 74)
# GenRM
ry = y + 6 + 3 * RH
f.rect(JX + 130, ry + 4, 300, 26, "#F6F7F9", GRAY, 1, 4)
f.text(JX + 140, ry + 22, "<think> 18.00 与 18 数值相等… </think> Yes", 10.5, "start")
f.arrow(JX + 434, ry + 17, JX + 470, ry + 17, INK, 1.1)
f.text(JX + 476, ry + 22, "P(Yes) = 0.92，采 8 次投票 7/8", 11, "start", "bold", GREEN)
f.text(JX + 130, ry + 50, "代价：每次打分生成数百 token → 分位抽检或蒸馏轻量 RM", 10, "start", color=MUTED)
score(SX, ry + 8, "0.92", True)
# Rubric
ry = y + 6 + 4 * RH
f.text(JX + 130, ry + 14, "客服 SOP 回复（另一任务）：4 条 0/1 细则 + 硬红线", 10.5, "start", color=MUTED)
for j, (lab, ok) in enumerate([("致歉", 1), ("核实订单", 1), ("给时效", 1), ("礼貌", 1), ("红线：越权赔 200 元", 0)]):
    xx = JX + 130 + j * 92 if j < 4 else JX + 130 + 4 * 92
    w = 86 if j < 4 else 170
    f.rect(xx, ry + 22, w, 24, "#DFF3E4" if ok else "#FDE2E1", GREEN if ok else RED, 1.4 if not ok else 1, 4)
    f.text(xx + w / 2, ry + 38, ("✓ " if ok else "✗ ") + lab, 10.5, "middle", "bold", GREEN if ok else RED)
f.text(JX + 130, ry + 64, "对照：整体 1–10 分 Judge 会给 8 分（礼貌但越权）", 10, "start", "bold", GRAY)
score(SX, ry + 18, "0", False)
f.text(SX + 29, ry + 62, "红线一票否决", 10, "middle", "bold", RED)
f.text(60, y + 196, "Judge 校准", 12, "start", "bold")
f.text(60, y + 216, "换位置胜负翻转", 10.5, "start")
f.text(60, y + 232, "15%–35% → 双序", 10.5, "start", "bold", RED)
f.text(60, y + 256, "每多 100 字", 10.5, "start")
f.text(60, y + 272, "+0.3~0.8 分 → 分桶", 10.5, "start", "bold", RED)
f.text(60, y + 296, "上线前与人工", 10.5, "start")
f.text(60, y + 312, "Kappa ≥ 0.75", 10.5, "start", "bold", GREEN)
f.text(60, y + 336, "细则 4–6 条，", 10.5, "start")
f.text(60, y + 352, "塞 20 条区分度降", 10.5, "start", color=MUTED)
y = y0 + H2 + 20

# ================= ③ 多奖励组合 + 奖励欺骗 =================
H3 = 372
y0 = y
y = f.section(y0, H3, "③ 两路奖励先合再归一会撞分；GDPO 各自归一再加权分得开。分数越优化越高时，真实质量先升后降",
              "RL.5.6 · RL.5.7")
acc = [1, 0, 1, 0]
fmt = [0, 1, 1, 1]
tags = ["对·漏格式", "错·格式好", "对·格式好", "错·格式好"]
grpo = zs([a + b for a, b in zip(acc, fmt)])
za, zf = zs(acc), zs(fmt)
g11 = [a + b for a, b in zip(za, zf)]
g21 = [2 * a + b for a, b in zip(za, zf)]
f.text(60, y + 8, "一组 4 条回答，两路 0/1 奖励：正确率 acc、格式 fmt", 12, "start", "bold")
CX = 200
heads = [("acc", None), ("fmt", None), ("GRPO 先加后归一", grpo), ("GDPO 1:1", g11), ("GDPO acc×2", g21)]
for c, (nm, _) in enumerate(heads):
    xx = CX + c * 92
    f.text(xx + 40, y + 36, nm, 10.5 if c > 1 else 11.5, "middle", "bold", [INK, INK, GRAY, BLUE, GREEN][c])
for i in range(4):
    yy = y + 46 + i * 32
    f.text(CX - 10, yy + 17, f"R{i + 1} {tags[i]}", 11, "end", "bold", GREEN if acc[i] else RED)
    for c, v in enumerate([acc[i], fmt[i]]):
        f.rect(CX + c * 92 + 12, yy, 56, 24, "#DFF3E4" if v else "#FDE2E1", GREEN if v else RED, 1, 3)
        f.text(CX + c * 92 + 40, yy + 16, str(v), 11, "middle", "bold", GREEN if v else RED)
    for c, arr in enumerate([grpo, g11, g21]):
        acell(CX + (c + 2) * 92 + 6, yy, arr[i], 68, 24, 2.3)
f.rect(CX + 2 * 92 + 2, y + 44, 76, 32 * 4 + 2, "none", RED, 1.4, 4, dash=True)
f.text(CX + 2 * 92 + 40, y + 190, "R1 = R2 = R4 撞分", 10.5, "middle", "bold", RED)
f.text(CX + 3 * 92 + 40, y + 190, "R1 反低于 R2", 10.5, "middle", "bold", ORANGE)
f.text(CX + 4 * 92 + 40, y + 190, "R1 拉回正", 10.5, "middle", "bold", GREEN)
f.text(60, y + 220, "Ã_{i,k} = (r_{i,k} − μ_{k}) / σ_{k}，再按权重相加、白化；某路 std = 0（如格式全 1）时置 0", 10.5, "start", color=MUTED)
f.text(60, y + 240, "安全等底线不线性相加：不满足就总奖励置 0（乘法门槛）", 10.5, "start", "bold", RED)
f.text(60, y + 260, "M4：长度 / 轮数 / 行为惩罚共用 C_{max} < 1 预算 → 成功永远 > 失败（见 ⑤）", 10.5, "start", color=MUTED)
# hack 曲线
HX, HY, HW, HH = 720, y + 40, 360, 170
f.text(HX - 30, y + 8, "奖励过优化（示意）：横轴 = 离初始策略的 KL", 12, "start", "bold")
f.line(HX, HY + HH, HX + HW, HY + HH, INK, 1)
f.line(HX, HY, HX, HY + HH, INK, 1)
pts_p = [(i / 40, 1 - math.exp(-3 * i / 40)) for i in range(41)]
pts_t = [(i / 40, (i / 40) * math.exp(-2.2 * (i / 40)) / (0.4545 * math.exp(-1))) for i in range(41)]
for pts, col, dash in [(pts_p, ORANGE, False), (pts_t, GREEN, False)]:
    f.path("M" + " L".join(f"{HX + u * HW:.1f} {HY + HH - v * HH * 0.85:.1f}" for u, v in pts), col, 2, dash=dash)
peak = max(pts_t, key=lambda p: p[1])
f.line(HX + peak[0] * HW, HY, HX + peak[0] * HW, HY + HH, RED, 1, dash=True)
f.text(HX + HW - 4, HY + HH - pts_p[-1][1] * HH * 0.85 - 8, "代理奖励（RM / 判分器）", 10.5, "end", "bold", ORANGE)
f.text(HX + HW - 4, HY + HH - pts_t[-1][1] * HH * 0.85 + 18, "真实质量", 10.5, "end", "bold", GREEN)
f.text(HX + peak[0] * HW - 6, HY + HH - 10, "拐点：RM 越大越晚", 10.5, "end", "bold", RED)
f.text(HX + HW / 2, HY + HH + 16, "KL(π‖π_{0})", 10, "middle", color=MUTED)
f.text(HX - 30, y + 246, "三层护栏", 12, "start", "bold")
f.chain(HX - 30, y + 258, ["奖励：规则 / rubric / 隐藏测试", "环境：洗 git 史、双容器", "监控：读原文"], RED, 16, 10)
f.text(HX - 30, y + 310, "常见 hack：长度官腔、截断投机、改测试、硬编码答案、幻觉工具返回", 10.5, "start", color=MUTED)
y = y0 + H3 + 20

# ================= ④ 推理 RL：数据怎么调度 =================
H4 = 446
y0 = y
y = f.section(y0, H4, "④ 长思考靠可验证奖励 RL 练出来；均匀采题时 60% rollout 零梯度，按通过率调度、给难题注入提示",
              "RL.6.1 · RL.6.2 · RL.6.3")
f.text(60, y + 8, "R1 配方：从规则奖励里长出「wait」式反思", 12, "start", "bold")
f.chain(60, y + 20, ["冷启动长 CoT SFT（数千条）", "GRPO + 规则奖励", "拒绝采样 SFT", "全场景 RL"], BLUE, 18, 10.5)
f.text(60, y + 66, "R1-Zero（无 SFT）AIME24 pass@1 15.6% → 71.0%（未核）；M4 RL 用预训练 21% 算力", 10.5, "start", color=MUTED)
f.text(60, y + 84, "争议：大 k 时基座 pass@k 可追平 → RL 主要提采样效率；ProRL 加 KL + 重置参考，跑数千步", 10.5, "start", color=MUTED)
# 题池
PY = y + 118
f.line(48, PY - 12, 1152, PY - 12, "#D5DAE1", 1, dash=True)
f.text(60, PY + 6, "120 题、每题采 n = 8：哪些 rollout 白算了", 12, "start", "bold")
pool = [("简单 s≈1", 36, GREEN, 1.0), ("中等 s≈0.5", 48, ORANGE, 2 * 0.5 ** 8), ("超难 s≈0", 36, RED, 1.0)]
bx = 60
for nm, cnt, col, deg in pool:
    w = cnt * 4.2
    f.rect(bx, PY + 18, w, 26, col, "none", 0, 3, op=0.85)
    f.text(bx + w / 2, PY + 36, f"{nm} · {cnt} 题", 10.5, "middle", "bold", "#fff", halo=False)
    f.text(bx + w / 2, PY + 62, f"零梯度 {deg * 100:.1f}%" if deg < 1 else "零梯度 100%", 10.5, "middle", "bold", RED if deg == 1 else GREEN)
    bx += w + 4
zero = (36 + 36 + 48 * 2 * 0.5 ** 8) / 120
f.text(bx + 10, PY + 36, f"均匀采样：{zero * 100:.0f}% rollout 零梯度", 12, "start", "bold", RED)
f.text(60, PY + 84, "按难度三档 30% / 40% / 30%；中等题退化概率 2 × 0.5^{8}", 10, "start", color=MUTED)
# 调度方法
SY = PY + 110
f.text(60, SY + 4, "优先采样 p ∝ (1 − s)^{γ}，γ = 1.5", 11.5, "start", "bold")
ss = [0, 0.25, 0.5, 0.75, 1.0]
ws = [(1 - s_) ** 1.5 for s_ in ss]
tot = sum(ws)
f.bars(80, SY + 34, [w / tot for w in ws], labels=[f"s={s_:g}" for s_ in ss], bw=34, gap=14, hmax=70, color=BLUE, fmt="{:.2f}")
f.text(60, SY + 140, "γ 太大 → 扎堆极难题，零梯度又升", 10.5, "start", color=RED)
f.text(400, SY + 4, "动态过滤 / 课程", 11.5, "start", "bold")
f.text(400, SY + 26, "DAPO：丢 s ∈ {0, 1} 的组再补采", 10.5, "start")
f.text(400, SY + 46, "GLM-5：难度递增 + 过滤", 10.5, "start")
f.text(400, SY + 66, "EMA 维护通过率，定期回采冷题", 10.5, "start", color=MUTED)
f.text(400, SY + 86, "M4：按赛道进展周期性调配比", 10.5, "start", color=MUTED)
# 难题破局
DX = 700
f.line(DX - 20, SY - 6, DX - 20, SY + 130, "#D5DAE1", 1, dash=True)
f.text(DX, SY + 4, "全错难题（8/8 都 0 分）怎么拿到信号", 11.5, "start", "bold")
for i in range(8):
    f.rect(DX + i * 20, SY + 16, 16, 16, "#FDE2E1", RED, 1, 3)
f.text(DX + 170, SY + 29, "A 全 0", 10.5, "start", "bold", RED)
f.text(DX, SY + 54, "POPE：prompt 前塞 1–2 句提示，随步数退火", 10.5, "start", "bold", ORANGE)
for k, nh in enumerate([2, 1, 0]):
    xx = DX + k * 130
    for j in range(nh):
        f.rect(xx + j * 18, SY + 64, 14, 14, "#FDEBD3", ORANGE, 1, 2)
    f.text(xx + 40, SY + 76, f"阶段 {k + 1}：{nh} 句", 10, "start", color=MUTED)
f.text(DX, SY + 102, "SRPO：错的样本拼参考答案当 teacher 自蒸馏", 10.5, "start", "bold", GREEN)
f.text(DX, SY + 120, "→ 0 奖励变成每 token 稠密梯度；外部示范要 IS 修正", 10.5, "start", color=MUTED)
y = y0 + H4 + 20

# ================= ⑤ 对比：效率惩罚 =================
H5 = 520
y0 = y
y = f.section(y0, H5, "⑤ 只罚长度，agent 改成多调几轮工具；token + 轮数一起罚、按组内分位、上限 C_max < 1 才真省",
              "RL.6.4 · RL.6.5 · RL.6.6 · RL.6.7 · RL.6.8")
f.text(60, y + 8, "同一个 SWE 任务的轨迹：每块 = 一轮（宽 = 该轮 token），总量写在右边（轮数与每轮 token 为示意）", 12, "start", "bold")
trajs = [("不罚", [1000] * 8, GRAY, None), ("只罚 token 长度", [700] * 11, RED, False), ("token + 轮数联合", [1600] * 4, GREEN, True)]
base = 8000
for k, (nm, rounds, col, ok) in enumerate(trajs):
    yy = y + 30 + k * 42
    f.text(200, yy + 18, nm, 12, "end", "bold", col)
    x = 210
    for t in rounds:
        w = t * 0.075
        f.rect(x, yy, w - 3, 26, "#FFFFFF" if ok is None else ("#DFF3E4" if ok else "#FDE2E1"), col, 1.2, 3)
        x += w
    tot = sum(rounds)
    f.text(x + 10, yy + 18, f"{len(rounds)} 轮 × {rounds[0]:,} = {tot:,}", 11.5, "start", "bold", col)
    if ok is not None:
        f.verdict(x + 190, yy + 18, ok, (f"token 只省 {(1 - tot / base) * 100:.0f}%，轮数 8 → {len(rounds)}" if not ok else f"{(tot / base - 1) * 100:+.0f}%，轮数 8 → {len(rounds)}（M4 实测约 −20%）"), 11)
f.text(210, y + 162, "DeepSWE v1.1：联合惩罚后各档以约 80% 的输出长度拿到更高 pass；环境要允许一轮批量调用", 10.5, "start", color=MUTED)
# 公式与分位
QY = y + 190
f.line(48, QY - 10, 1152, QY - 10, "#D5DAE1", 1, dash=True)
f.text(60, QY + 8, "r_{eff} = −min(C_{max}, k(b)·([ℓ − q^{ℓ}]_{+}/L_{norm} + γ·[n − q^{n}]_{+}/N_{norm}))", 12, "start", "bold")
f.text(60, QY + 30, "同一 (题 x, 力度 b) 子组，5 条轨迹长度（k ≡ 1，L_{norm} = 10k，C_{max} = 0.6，示意）", 10.5, "start", color=MUTED)
lens = [2, 3, 4, 12, 30]
q = 3
Cm = 0.6
abs_p = [min(Cm, l / 10) for l in lens]
rel_p = [min(Cm, max(0, l - q) / 10) for l in lens]
for i, l in enumerate(lens):
    yy = QY + 44 + i * 24
    f.text(110, yy + 14, f"{l}k", 10.5, "end", "bold")
    f.rect(118, yy + 2, l * 9, 16, "#DCEBFA", BLUE, 0.8, 2)
f.line(118 + q * 9, QY + 40, 118 + q * 9, QY + 166, ORANGE, 1.2, dash=True)
f.text(118 + q * 9 + 4, QY + 176, "q = 子组低分位 3k", 10, "start", "bold", ORANGE)
for c, (nm, arr, col) in enumerate([("绝对惩罚", abs_p, GRAY), ("减分位后", rel_p, GREEN)]):
    xx = 440 + c * 90
    f.text(xx + 34, QY + 40, nm, 10.5, "middle", "bold", col)
    for i, v in enumerate(arr):
        yy = QY + 46 + i * 24
        f.rect(xx, yy, 68, 20, "#FFFFFF", col, 1, 3)
        f.text(xx + 34, yy + 15, f"−{v:.1f}" if v else "0", 10.5, "middle", "bold", RED if v >= Cm else col)
f.text(440, QY + 176, "绝对：12k、30k 都撞上限 → 压不动 P99", 10.5, "start", "bold", RED)
# C_max 排序
NX = 700
f.text(NX, QY + 40, "C_{max} < 1：塑形后成功仍 > 失败", 11.5, "start", "bold")
f.line(NX, QY + 90, NX + 400, QY + 90, INK, 1)
for v in [-0.6, 0, 0.4, 1]:
    xx = NX + (v + 0.7) / 1.8 * 400
    f.line(xx, QY + 84, xx, QY + 96, INK, 1)
    f.text(xx, QY + 110, f"{v:g}", 9.5, "middle", color=MUTED)
f.rect(NX + (-0.6 + 0.7) / 1.8 * 400, QY + 70, 0.6 / 1.8 * 400, 12, "#FDE2E1", RED, 1, 2)
f.rect(NX + (0.4 + 0.7) / 1.8 * 400, QY + 70, 0.6 / 1.8 * 400, 12, "#DFF3E4", GREEN, 1, 2)
f.text(NX + (-0.3 + 0.7) / 1.8 * 400, QY + 64, "失败 [−0.6, 0]", 10, "middle", "bold", RED)
f.text(NX + (0.7 + 0.7) / 1.8 * 400, QY + 64, "成功 [0.4, 1]", 10, "middle", "bold", GREEN)
f.text(NX, QY + 134, "力度 b 越高长度罚越轻：k(b) = k_{0}·exp(−(b − b_{min})/τ)", 10.5, "start", "bold")
kb = [math.exp(-(b - 1) / 1.5) for b in range(1, 6)]
for i, v in enumerate(kb):
    f.rect(NX + i * 46, QY + 176 - v * 30, 32, v * 30, PURPLE, "none", 0, 2, op=0.8)
    f.text(NX + i * 46 + 16, QY + 188, f"b{i + 1}", 9.5, "middle", color=MUTED)
f.text(NX + 240, QY + 162, "5 档力度，按 (x, b) 分组", 10.5, "start", color=PURPLE)
f.text(NX + 240, QY + 180, "τ = λΔb（示意 τ = 1.5）", 10, "start", color=MUTED)
# 阶段化
TY = QY + 210
f.line(48, TY - 8, 1152, TY - 8, "#D5DAE1", 1, dash=True)
f.text(60, TY + 10, "什么时候加", 11.5, "start", "bold")
f.rect(160, TY - 2, 300, 18, "#DCEBFA", BLUE, 1, 3)
f.text(310, TY + 11, "早期：只追 pass，不罚长度 / 轮数", 10, "middle", "bold", BLUE, halo=False)
f.rect(462, TY - 2, 300, 18, "#DFF3E4", GREEN, 1, 3)
f.text(612, TY + 11, "中后期（看 pass 曲线）：加长度 / 轮数罚", 10, "middle", "bold", GREEN, halo=False)
f.text(780, TY + 11, "全程：无效调用 / 重复 / 盲搜行为罚", 10.5, "start", "bold", RED)
f.text(160, TY + 36, "单轮推理压缩：Long2Short（融合、最短拒绝采样、DPO、只在答对样本里罚长）；推理期思考预算到点注入收束语", 10.5, "start", color=MUTED)
y = y0 + H5 + 20

# ================= ⑥ 数值：FP4 同步、ε、尾数、学习率 =================
H6 = 480
y0 = y
y = f.section(y0, H6, "⑥ RL 的更新很小：FP4 同步会把它舍掉、AdamW ε 太小会放大残差、7 位尾数会造出训推失配",
              "RL.4.1 · RL.4.2 · RL.4.3 · RL.4.4 · RL.4.5")
f.text(60, y + 8, "FP4（E2M1）在 1 附近的格点 0.5 间距：master 每步 +0.01，rollout 的 4-bit 权重变不变？", 12, "start", "bold")
NL0, NW = 110, 520


def nx(v):
    return NL0 + NW * (v - 0.5) / 1.5


for k, (lab, start_, col, note) in enumerate([("预量化起点 1.00 · 最近舍入", 1.00, RED, "1.01 → 1.0：永远回原位"),
                                              ("随机舍入", 1.00, ORANGE, "P(进到 1.5) = 0.01/0.5 = 2%，期望 1.01"),
                                              ("SFT 高精度 master 1.24", 1.24, GREEN, "1.25 越过中点 → 翻成 1.5")]):
    yy = y + 50 + k * 56
    f.text(NL0 - 10, yy - 12, lab, 10.5, "start", "bold", col)
    f.line(NL0, yy + 10, NL0 + NW, yy + 10, "#8A94A6", 1)
    for g in [0.5, 1.0, 1.5, 2.0]:
        f.line(nx(g), yy + 4, nx(g), yy + 16, "#8A94A6", 1.2)
        f.text(nx(g), yy + 30, f"{g:g}", 9.5, "middle", color=MUTED)
    f.line(nx(1.25), yy + 6, nx(1.25), yy + 14, "#C3C9D3", 1, dash=True)
    f.dot(nx(start_), yy + 10, 4, "#FFFFFF", col)
    end = 1.0 if k == 0 else (1.5 if k == 2 else 1.0)
    f.dot(nx(end), yy + 10, 5, col, col)
    if k == 1:
        f.dot(nx(1.5), yy + 10, 4, "#FDEBD3", ORANGE)
    f.text(NL0 + NW + 10, yy + 14, note, 10.5, "start", "bold", col)
f.text(60, y + 222, "M4 训练前向与 rollout 都在 FP4；预量化冷启动时 384 个 expert 码字几乎不翻", 10.5, "start", color=MUTED)
# ε
EY = y + 250
f.line(48, EY - 10, 1152, EY - 10, "#D5DAE1", 1, dash=True)
f.text(60, EY + 8, "AdamW 单步幅度 m/(√v + ε)：未采样词表行（约 200,000 行）只带残差", 12, "start", "bold")
cases = [("残差 g ≈ 1e-9，ε = 1e-15", 1e-9 / (1e-9 + 1e-15), RED), ("残差 g ≈ 1e-9，ε = 1e-7", 1e-9 / (1e-9 + 1e-7), GREEN),
         ("有信息 g ≈ 1e-4，ε = 1e-7", 1e-4 / (1e-4 + 1e-7), BLUE)]
for k, (nm, v, col) in enumerate(cases):
    yy = EY + 24 + k * 28
    f.text(250, yy + 14, nm, 10.5, "end", "bold")
    f.rect(258, yy, max(v * 300, 2), 18, col, "none", 0, 3)
    f.text(264 + v * 300, yy + 14, f"{v:.3f}", 10.5, "start", "bold", col)
f.text(60, EY + 120, "ε 夹在「残差之上、有信息梯度之下」：M4 1e-15 → 1e-7（梯度量级为示意）；Muon 管的矩阵不受影响", 10.5, "start", color=MUTED)
f.text(60, EY + 138, "ε 太小 → LM head / Norm 漂移、复读", 10.5, "start", "bold", RED)
# 尾数 + lr + LoRA
MX = 700
f.line(MX - 20, EY - 4, MX - 20, EY + 160, "#D5DAE1", 1, dash=True)
f.text(MX, EY + 8, "1 附近一格多宽：logprob 差直接进 IS 比率", 11.5, "start", "bold")
for k, (nm, bits, col) in enumerate([("BF16", 7, RED), ("FP16", 10, GREEN)]):
    yy = EY + 26 + k * 24
    sp = 2 ** -bits
    f.text(MX + 44, yy + 13, nm, 10.5, "end", "bold", col)
    f.rect(MX + 50, yy, sp * 30000, 16, col, "none", 0, 2)
    f.text(MX + 56 + sp * 30000, yy + 13, f"{bits} 位尾数，间距 {sp:.5f}", 10.5, "start", "bold", col)
f.text(MX, EY + 90, "MoE top-k 边界分差 < 精度误差 → 路由翻转", 10.5, "start", color=MUTED)
f.text(MX, EY + 116, "lr：1e-5 第 12 轮崩，1e-6 稳；工业 5e-7~1e-6", 10.5, "start", "bold", DARK)
f.text(MX, EY + 136, "LoRA 秩：RLVR r = 4~16 打平全量，SFT 要 32~256", 10.5, "start", "bold", GREEN)
f.text(MX, EY + 156, "RL 每条约 1 bit 信号；LoRA 要挂到 MLP", 10.5, "start", color=MUTED)
y = y0 + H6 + 20

y = lineage_panel(f, y, "RL2", "⑦")
finish(f, y, "RL2", "账本：strict 0 / flexible 1 / Math-Verify 1；BT loss 0.37；位置翻转 15%–35%，长度 +0.3~0.8 分/100 字，Kappa ≥ 0.75；"
       "均匀采样 60% rollout 零梯度（30/40/30 三档、n = 8）；联合惩罚总 token 约 −20%、约 80% 长度；C_max < 1；"
       "ε 1e-15 → 1e-7；BF16 间距 0.0078 vs FP16 0.00098；lr 5e-7~1e-6；RL 占预训练算力 21%。"
       "示意：RM 0.73、PRM 步分、P(Yes) 0.92、轮数与每轮 token、子组长度、τ、梯度量级")

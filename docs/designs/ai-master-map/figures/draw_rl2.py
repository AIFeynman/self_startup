"""RL2：RL 数值、奖励与推理 RL（RL.4–RL.6）。
贯穿例子：同一道题（标准答案 18），模型回答「…答案：18.00」，从判分、组合奖励、难度调度、效率惩罚一路走到 FP4 权重同步。
数字来自 map.json；GRPO/GDPO 坍缩率、零梯度比例、FP4 同步、ε 步长、训推 logprob 失配用 numpy / ml_dtypes 现算（图上标“算得 / 模拟”）；
RM 分数、PRM 步分、隐式 PRM 逐 token 分、P(Yes)、题池通过率分布、轨迹长度、k(b) 的 τ、RM 过优化曲线的 α/β 为示意。"""
import math
import sys
from pathlib import Path

import ml_dtypes as md
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
SEP = "#D5DAE1"
f, y = start("RL2", "贯穿例子：同一道题（标准答案 18），模型答「……答案：18.00」——判分、组合奖励、难度调度、效率惩罚、FP4 权重同步")
y = graph_panel(
    f, y, "RL2", "① 图谱：奖励从规则长到 rubric；R1 用规则奖励练出长思考，随之带来零梯度空转与过度思考，数值底座兜住小更新",
    lanes=[("奖励从哪来", 0, 1), ("合奖励 · 防欺骗", 1, 2), ("长思考怎么练", 2, 3), ("想多久：效率塑形", 3, 4),
           ("数值底座：小更新别丢", 4, 5)],
    pos={"RL.5.1": (0, 0), "RL.5.2": (0, 1), "RL.5.3": (0, 2), "RL.5.4": (0, 3), "RL.5.5": (0, 4),
         "RL.5.7": (1, 1), "RL.5.6": (1, 4),
         "RL.6.1": (2, 0), "RL.6.2": (2, 1), "RL.6.3": (2, 2),
         "RL.6.8": (3, 0), "RL.6.5": (3, 1), "RL.6.4": (3, 2), "RL.6.6": (3, 3), "RL.6.7": (3, 4),
         "RL.4.4": (4, 0), "RL.4.1": (4, 1), "RL.4.3": (4, 2), "RL.4.2": (4, 3), "RL.4.5": (4, 4)},
    edges=[("RL.5.2", "RL.5.3", "步级更密", "evo"), ("RL.5.3", "RL.5.4", "先推理再判", "evo"),
           ("RL.5.4", "RL.5.5", "逐条 0/1", "evo"), ("RL.5.1", "RL.6.1", "规则奖励撑起 R1", "use"),
           ("RL.5.2", "RL.5.7", "RM 被过优化", "cause"), ("RL.5.5", "RL.5.6", "多细则怎么合", "use"),
           ("RL.6.1", "RL.6.2", "60% 零梯度", "cause"), ("RL.6.2", "RL.6.3", "全错题破局", "solve"),
           ("RL.6.1", "RL.6.8", "副作用：想太久", "cause"), ("RL.6.8", "RL.6.5", "+ 罚轮数", "evo"),
           ("RL.6.4", "RL.6.5", "k(b) 系数", "use"), ("RL.6.4", "RL.6.6", "按 (x,b) 分组", "use"),
           ("RL.6.6", "RL.6.7", "共用 C_max", "use"), ("RL.5.6", "RL.6.6", "塑形保排序", "use"),
           ("RL.4.4", "RL.4.1", "训推同格式", "evo"), ("RL.4.1", "RL.4.3", "小更新被吃", "cause"),
           ("RL.4.3", "RL.4.2", "同源：更新太小", "pair"), ("RL.4.2", "RL.4.5", "小 lr + 监控", "pair")],
    cols=5, rows=5, card_w=178, row_gap=60, ids="RL.4–RL.6 · 20 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=10.5, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.8, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def axes(x0, y0, w, h, xr, yr, xt=(), yt=(), logx=False, xl="", yl="", fx="{:g}", fy="{:g}"):
    tx = (lambda v: math.log10(v)) if logx else (lambda v: v)
    X = lambda v: x0 + w * (tx(v) - tx(xr[0])) / (tx(xr[1]) - tx(xr[0]))  # noqa: E731
    Y = lambda v: y0 + h - h * (v - yr[0]) / (yr[1] - yr[0])  # noqa: E731
    for v in yt:
        f.line(x0, Y(v), x0 + w, Y(v), "#EEF0F3", 0.8)
        N(x0 - 5, Y(v) + 4, fy.format(v), MUTED, 9.5, "end")
    for v in xt:
        f.line(X(v), y0 + h, X(v), y0 + h + 4, GRAY, 1)
        N(X(v), y0 + h + 15, fx.format(v), MUTED, 9.5, "middle")
    f.line(x0, y0 + h, x0 + w, y0 + h, GRAY, 1)
    f.line(x0, y0, x0, y0 + h, GRAY, 1)
    if xl:
        N(x0 + w, y0 + h + 30, xl, MUTED, 10, "end")
    if yl:
        N(x0 + 4, y0 - 8, yl, MUTED, 10)
    return X, Y


def cell(x, yy, w, h, s, kind="gray", col=INK, size=10.5, hot=False):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, RED if hot else st, 1.6 if hot else 1, 4)
    f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", "bold", col, halo=False)


def zs(v):
    v = np.asarray(v, float)
    sd = v.std(ddof=1)
    return (v - v.mean()) / sd if sd > 0 else np.zeros_like(v)


def acell(x, yy, v, w=60, h=24, vmax=2.3):
    if abs(v) < 1e-9:
        f.rect(x, yy, w, h, "#FFFFFF", GRAY, 0.8, 3)
        f.text(x + w / 2, yy + h / 2 + 4, "0", 10.5, "middle", "bold", GRAY)
        return
    a = max(0.08, min(1.0, abs(v) / vmax))
    col = (62, 154, 92) if v > 0 else (217, 45, 32)
    f.rect(x, yy, w, h, f"rgba{(*col, round(a * 0.55, 2))}", f"rgb{col}", 1, 3)
    f.text(x + w / 2, yy + h / 2 + 4, f"{v:+.2f}", 10.5, "middle", "bold", f"rgb{col}")


# ================= ② 奖励从哪来 =================
H2 = 500
y0 = y
c = f.section(y, H2, "② 同一个回答过 6 种判分器：从「末尾一个分」到「每步 / 每 token 都有分」，再到先推理、逐条核验",
              "RL.5.1 · RL.5.2 · RL.5.3 · RL.5.4 · RL.5.5")
SX0, TW = 640, 21
H(60, c + 8, "同一个回答 y（12 个 token，3 步）")
f.rect(60, c + 24, 140, 106, *KIND["emb"], 1.4, 8)
for j, s in enumerate(["步 1：设鸡 x 只", "步 2：2x + 4y = 56", "步 3：答案：18.00"]):
    N(72, c + 50 + j * 24, s, RED if j == 2 else INK, 10.5, weight="bold" if j == 2 else "normal")
H(72, c + 148, "标准答案 18", GREEN, 11)
H(SX0, c + 8, "奖励落在哪些 token 上（共用横轴）", INK, 11.5)
for j, nm in enumerate(["步 1", "步 2", "步 3"]):
    x0 = SX0 + j * 4 * TW
    f.line(x0 + 2, c + 30, x0 + 4 * TW - 3, c + 30, DARK, 1.2)
    N(x0 + 2 * TW, c + 26, nm, DARK, 10, "middle", "bold")
N(926, c + 8, "分数", INK, 11, "middle", "bold")
N(966, c + 8, "弱点 → 下一行修", INK, 11, weight="bold")
rows = [
    ("规则 RLVR", "起点 · 无参数", BLUE, ["strict 只认 ####：0 · flexible：1", "Math-Verify 18.00≡18：1"],
     [0] * 11 + [1.0], "1", ["strict 冷启动几乎全 0", "flexible 易误抓闲话数字"]),
    ("ORM（BT）", "学出来的标量分", PURPLE, ["偏好对 r_{w}=1.2，r_{l}=0.4", f"loss=−log σ(0.8)={-math.log(1 / (1 + math.exp(-0.8))):.2f}"],
     [0] * 11 + [0.73], "0.73", ["只有相对分、要归一化", "离训练分布越远越易被刷"]),
    ("PRM 过程", "改 ORM：步级更密", ORANGE, ["PRM800K 人工标约 80 万步", "→ MC 续写估每步正确率"],
     [0, 0, 0, 0.9, 0, 0, 0, 0.8, 0, 0, 0, 0.2], "定位步 3", ["R1 弃用：步难切、易刷分", "还要持续重训"]),
    ("隐式 PRM", "改 PRM：免步标", "#B45309", ["只用结果标签训 ORM", "β·log π/π_{ref} = 每 token 分"],
     [0.05, 0.1, 0.02, 0.08, 0.06, 0.03, 0.1, 0.04, -0.05, -0.2, -0.15, -0.3], "逐 token", ["PRIME：随策略在线更新", "数学 RL 有效"]),
    ("GenRM / RM-R1", "改标量：先推理再判", GREEN, ["<think>18.00 与 18 相等</think> Yes", "P(Yes)=0.92，采 8 次投票 7/8"],
     [0] * 11 + [0.92], "0.92", ["每次打分生成数百 token", "→ 分位抽检 / 蒸馏轻量 RM"]),
    ("Rubric + 红线", "改整体分：逐条 0/1", RED, ["客服回复：致歉✓ 核实✓ 时效✓ 礼貌✓", "红线：越权赔 200 元 ✗ → 总分 0"],
     [0] * 11 + [-1.0], "0", ["1–10 分 Judge 给 8 分", "rubric 一票否决才抓住"]),
]
RH = 44
for k, (nm, sub, col, mech, strip, sc, weak) in enumerate(rows):
    ry = c + 40 + k * RH
    H(220, ry + 14, nm, col, 12)
    N(220, ry + 30, sub, PURPLE if k else MUTED, 10)
    for j, s in enumerate(mech):
        N(360, ry + 14 + j * 16, s, INK if j else MUTED, 10.5)
    base = ry + 34
    f.line(SX0, base, SX0 + 12 * TW, base, "#C3C9D3", 0.8)
    for i, v in enumerate(strip):
        f.rect(SX0 + i * TW + 2, base - 30 if v == 0 else base - 30, TW - 4, 30, "#F6F7F9", "none", 0, 2)
        if v:
            hh = 28 * min(abs(v), 1)
            fc = GREEN if v > 0.5 else (ORANGE if v > 0 else RED)
            f.rect(SX0 + i * TW + 3, base - hh, TW - 6, hh, fc, "none", 0, 2, op=0.85)
    f.rect(900, ry + 10, 52, 24, "#FFFFFF", col, 1.4, 6)
    N(926, ry + 27, sc, col, 10.5 if len(sc) > 4 else 12, "middle", "bold")
    for j, s in enumerate(weak):
        N(966, ry + 14 + j * 16, s, RED if k in (0, 1, 2, 4) and j == 0 else MUTED, 10)
    if k < 5:
        f.line(220, ry + RH - 3, 1140, ry + RH - 3, "#EEF0F3", 0.8)
N(SX0, c + 318, "柱高 = 该 token 拿到的奖励（绿 = 高、橙 = 低、红 = 负，数值示意）", MUTED, 10)
yy = c + 350
f.line(48, yy - 12, 1152, yy - 12, SEP, 1, dash=True)
H(60, yy + 4, "Judge 上线前的校准（开放任务）")
chips = [("位置偏置", "换序胜负翻转 15%–35% → 双序一致才计胜"), ("长度偏置", "每多 100 字 +0.3~0.8 分 → 分桶 / 回归"),
         ("一致性", "与人工黄金集 Kappa ≥ 0.75 才上线"), ("细则数", "4–6 条；塞 20 条区分度降、拖慢 RL")]
for k, (a, b) in enumerate(chips):
    x0 = 60 + (k % 2) * 540
    by = yy + 18 + (k // 2) * 28
    cell(x0, by, 74, 22, a, "attn", INK, 10)
    N(x0 + 84, by + 15, b, INK, 10.5)
N(60, yy + 88, "规则判分要点：verl 官方 PPO 前 30 步 1% → 46%，大头是格式对齐；组合分返回 {score, acc, format}", MUTED, 10.5)
y = y0 + H2 + 20

# ================= ③ 多奖励组合 + 奖励欺骗 =================
H3 = 460
y0 = y
c = f.section(y, H3, "③ 两路奖励先合再归一会撞分；GDPO 各自归一再加权分得开。代理分一路涨，真实质量先升后降",
              "RL.5.6 · RL.5.7")
acc = [1, 0, 1, 0]
fmt = [0, 1, 1, 1]
tags = ["对·漏格式", "错·格式好", "对·格式好", "错·格式好"]
grpo = zs(np.add(acc, fmt))
za, zf = zs(acc), zs(fmt)
g11, g21 = za + zf, 2 * za + zf
H(60, c + 8, "a. 一组 4 条回答、两路 0/1 奖励：acc（对错）、fmt（格式）")
CX = 196
heads = [("acc", INK), ("fmt", INK), ("GRPO 先加后归一", GRAY), ("GDPO 1:1", BLUE), ("GDPO acc×2", GREEN)]
for k, (nm, col) in enumerate(heads):
    N(CX + k * 86 + 34, c + 36, nm, col, 10 if k > 1 else 11, "middle", "bold")
for i in range(4):
    yy = c + 46 + i * 30
    N(CX - 10, yy + 16, f"R{i + 1} {tags[i]}", GREEN if acc[i] else RED, 10.5, "end", "bold")
    for k, v in enumerate([acc[i], fmt[i]]):
        cell(CX + k * 86 + 8, yy, 52, 24, str(v), "idx" if v else "gray", GREEN if v else RED, 11)
    for k, arr in enumerate([grpo, g11, g21]):
        acell(CX + (k + 2) * 86 + 4, yy, float(arr[i]), 62, 24)
f.rect(CX + 2 * 86, c + 43, 70, 30 * 4 + 2, "none", RED, 1.4, 4, dash=True)
N(CX + 2 * 86 + 35, c + 180, "R1=R2=R4 撞分", RED, 10, "middle", "bold")
N(CX + 3 * 86 + 35, c + 180, "R1 < R2", ORANGE, 10, "middle", "bold")
N(CX + 4 * 86 + 35, c + 180, "R1 拉回正", GREEN, 10, "middle", "bold")
N(60, c + 204, "Ã_{i,k} = (r_{i,k} − μ_{k}) / σ_{k}，按权重相加再白化；某路 std = 0 时置 0", MUTED, 10.5)
# 蒙特卡洛
rng = np.random.default_rng(7)
col_g = col_d = 0
inv_11 = inv_21 = n_inv = 0
for _ in range(200):
    a_ = rng.binomial(1, 0.5, 8)
    m_ = rng.binomial(1, 0.7, 8)
    combos = {}
    ag, a1, a2 = zs(a_ + m_), zs(a_) + zs(m_), 2 * zs(a_) + zs(m_)
    for i in range(8):
        combos.setdefault((a_[i], m_[i]), (round(ag[i], 6), round(a1[i], 6)))
    vals_g = [v[0] for v in combos.values()]
    vals_d = [v[1] for v in combos.values()]
    col_g += len(set(vals_g)) < len(vals_g)
    col_d += len(set(vals_d)) < len(vals_d)
    if (1, 0) in combos and (0, 1) in combos:
        n_inv += 1
        i10 = [i for i in range(8) if (a_[i], m_[i]) == (1, 0)][0]
        i01 = [i for i in range(8) if (a_[i], m_[i]) == (0, 1)][0]
        inv_11 += a1[i10] <= a1[i01]
        inv_21 += a2[i10] <= a2[i01]
H(60, c + 236, "b. 200 组 × 8 条随机模拟（acc 50%、fmt 70%，算得）")
mc = [("GRPO：不同组合撞成同一优势", col_g / 200, RED), ("GDPO 1:1：撞分", col_d / 200, GREEN),
      ("GDPO 1:1：对·漏格式 ≤ 错·格式好", inv_11 / max(n_inv, 1), ORANGE), ("GDPO acc×2：同上", inv_21 / max(n_inv, 1), GREEN)]
for k, (nm, v, col) in enumerate(mc):
    yy = c + 252 + k * 26
    N(330, yy + 13, nm, INK, 10.5, "end")
    f.rect(338, yy, max(v * 240, 2), 18, col, "none", 0, 3, op=0.85)
    N(344 + max(v * 240, 2), yy + 13, f"{v * 100:.0f}%", col, 10.5, weight="bold")
N(60, c + 370, f"后两行只统计同时出现两种组合的 {n_inv} 组；安全等底线不线性相加：不满足就总奖励置 0（乘法门槛）", MUTED, 10)
# 过优化
RX = 700
f.line(RX - 26, c + 4, RX - 26, y0 + H3 - 16, SEP, 1, dash=True)
H(RX, c + 8, "c. 奖励过优化：R_{gold}(d) = d(α − β ln d)，d = √KL(π‖π_{0})")
X, Y = axes(RX + 30, c + 40, 400, 170, (0, 10), (-1.5, 3.5), xt=range(0, 11, 2), yt=[0, 2], xl="d = √KL", yl="奖励")
ds = np.linspace(0.05, 10, 80)
poly([(X(d), Y(0.95 * d ** 0.62)) for d in ds], ORANGE, 2.2)
N(X(9.8), Y(0.95 * 9.8 ** 0.62) - 8, "代理奖励（RM 分）", ORANGE, 10, "end", "bold")
for (al, be, nm, col) in [(1.0, 0.5, "小 RM", RED), (1.0, 0.4, "中 RM", PURPLE), (1.0, 0.33, "大 RM", GREEN)]:
    pts = [(X(d), Y(d * (al - be * math.log(d)))) for d in ds if Y(d * (al - be * math.log(d))) <= c + 210]
    poly(pts, col, 1.8)
    dp = math.exp(al / be - 1)
    f.line(X(dp), Y(dp * (al - be * math.log(dp))), X(dp), c + 210, col, 0.9, dash=True)
    f.dot(X(dp), Y(dp * (al - be * math.log(dp))), 3.5, col, col)
    N(X(dp) + 4, Y(dp * (al - be * math.log(dp))) + (16 if nm == "小 RM" else -6), f"{nm} 拐点 d={dp:.1f}", col, 9.5, weight="bold")
N(RX + 30, c + 262, "真实质量（gold RM）先升后降；RM 越大拐点越晚（α、β 示意）", MUTED, 10)
H(RX, c + 290, "三层护栏", INK, 11.5)
f.chain(RX, c + 300, ["奖励：规则 / rubric / 隐藏测试", "环境：洗 git 史、双容器", "监控：读原文"], RED, 14, 10)
N(RX, c + 346, "早期信号：reward 涨而固定验证集不涨，长度 / KL 同涨", INK, 10.5)
N(RX, c + 364, "常见 hack：长度官腔、截断投机、改测试、硬编码、幻觉工具返回", MUTED, 10)
N(RX, c + 382, "CoT 监控能抓作弊，但强压会让模型藏意图（Baker 2025）", MUTED, 10)
y = y0 + H3 + 20

# ================= ④ 推理 RL：零梯度与调度 =================
H4 = 640
y0 = y
c = f.section(y, H4, "④ 长思考靠可验证奖励 RL 练出来；组内全对 / 全错没梯度——过滤、优先采样、提示、自蒸馏各从一头补",
              "RL.6.1 · RL.6.2 · RL.6.3")
H(60, c + 8, "R1 配方：从规则奖励里长出「wait」式反思")
f.chain(60, c + 20, ["冷启动长 CoT SFT（数千条）", "GRPO + 规则奖励", "拒绝采样 SFT", "全场景 RL"], BLUE, 18, 10.5)
N(60, c + 66, "R1-Zero（无 SFT）AIME24 pass@1 15.6% → 71.0%（未核原文）· M4 RL 用预训练 21% 算力", MUTED, 10)
N(620, c + 66, "o1：RL 训练算力与测试时思考算力都对数线性收益", MUTED, 10)
N(60, c + 84, "争议：大 k 时基座 pass@k 可追平 → RL 主要提采样效率；ProRL 用 KL + 参考重置跑数千步；SFT 太多会压低熵", MUTED, 10)
# a. 同一坐标：通过率 s
ay = c + 112
f.line(48, ay - 8, 1152, ay - 8, SEP, 1, dash=True)
H(60, ay + 8, "a. 横轴 = 题目通过率 s，n = 8：灰底 = 这组有梯度的概率；彩线 = 各方案给这道题的采样权重")
X, Y = axes(110, ay + 36, 460, 170, (0, 1), (0, 1.05), xt=[0, 0.25, 0.5, 0.75, 1], yt=[0, 0.5, 1], xl="通过率 s", fy="{:g}")
ss = np.linspace(0, 1, 101)
pg = 1 - ss ** 8 - (1 - ss) ** 8
f.path("M" + " L".join(f"{X(s):.1f} {Y(p):.1f}" for s, p in zip(ss, pg)) + f" L{X(1):.1f} {Y(0):.1f} L{X(0):.1f} {Y(0):.1f} Z",
       "none", 0, fill="#E5E7EB")
N(X(0.5), Y(0.86), "有梯度 = 1 − s^{8} − (1−s)^{8}", DARK, 10, "middle", "bold")
poly([(X(0), Y(0.62)), (X(1), Y(0.62))], GRAY, 1.6, True)
N(X(0.62), Y(0.62) - 6, "均匀", GRAY, 10, weight="bold")
for g, col in [(1, PURPLE), (2, RED)]:
    poly([(X(s), Y((1 - s) ** g)) for s in ss], col, 2)
N(X(0.24), Y(0.76) - 4, "优先 γ=1", PURPLE, 10, "start", "bold")
N(X(0.03), Y(0.98) - 6, "γ=2：挤向 s→0", RED, 10, "start", "bold")
f.dot(X(0), Y(0.62), 4, "#FFFFFF", BLUE, 1.6)
f.dot(X(1), Y(0.62), 4, "#FFFFFF", BLUE, 1.6)
N(X(1) - 6, Y(0.62) + 18, "动态过滤：s ∈ {0,1} 丢弃", BLUE, 10, "end", "bold")
f.arrow(X(0.01), Y(0.08), X(0.22), Y(0.08), ORANGE, 1.6)
N(X(0.06), Y(0.08) - 8, "POPE：注入 hint，s 0 → >0", ORANGE, 10, "start", "bold")
# b. 题池模拟
rng = np.random.default_rng(3)
pool = np.concatenate([np.ones(18), rng.uniform(0.85, 1, 18), rng.uniform(0.2, 0.8, 48), rng.uniform(0.02, 0.25, 18), np.zeros(18)])


def pgrad(p):
    return 1 - p ** 8 - (1 - p) ** 8


def useful(w, p):
    return float((w * pgrad(p)).sum() / w.sum())


gam = np.linspace(0, 4, 41)
live = pool[(pool > 0) & (pool < 1)]
uf = [useful((1 - pool) ** g, pool) for g in gam]
ul = [useful((1 - live) ** g, live) for g in gam]
gbest = gam[int(np.argmax(ul))]
pope_pool = np.where(pool < 0.3, pool + 0.25, pool)
u_pope = useful(np.ones_like(pool), pope_pool)
BX = 680
f.line(BX - 26, ay + 18, BX - 26, ay + 250, SEP, 1, dash=True)
H(BX, ay + 30, "b. 120 题池（含 18 道全对、18 道全错，示意）：有效 rollout 占比（算得）", INK, 11)
X2, Y2 = axes(BX + 40, ay + 54, 300, 150, (0, 4), (0.25, 0.85), xt=[0, 1, 2, 3, 4], yt=[0.3, 0.5, 0.7], xl="优先采样 γ",
              fy="{:.0%}")
f.rect(X2(1), ay + 54, X2(2) - X2(1), 150, PURPLE, "none", 0, 0, op=0.08)
N(X2(1.5), ay + 196, "Kimi γ∈[1,2]", PURPLE, 9.5, "middle", "bold")
poly([(X2(g), Y2(u)) for g, u in zip(gam, uf)], RED, 2)
poly([(X2(g), Y2(u)) for g, u in zip(gam, ul)], GREEN, 2.2)
f.dot(X2(0), Y2(uf[0]), 4, GRAY, GRAY)
N(X2(0) + 8, Y2(uf[0]) + 14, f"均匀 {uf[0] * 100:.0f}%", GRAY, 10, weight="bold")
N(X2(4) - 2, Y2(uf[-1]) - 8, f"仅优先：挤向死题 {uf[-1] * 100:.0f}%", RED, 10, "end", "bold")
f.dot(X2(gbest), Y2(max(ul)), 4, GREEN, GREEN)
N(X2(2.6), Y2(ul[26]) + 20, f"先剔除 0/1 题再优先：γ=1 {ul[10] * 100:.0f}%", GREEN, 10, "middle", "bold")
poly([(X2(0), Y2(u_pope)), (X2(4), Y2(u_pope))], ORANGE, 1.4, True)
N(X2(4) + 6, Y2(u_pope) + 4, f"均匀 + POPE {u_pope * 100:.0f}%", ORANGE, 10, weight="bold")
N(BX, ay + 252, f"动态过滤：训练 batch 100% 有梯度，但白算的 rollout 仍是 {(1 - uf[0]) * 100:.0f}%，靠补采凑满", BLUE, 10)
# c. 同一道全错题
cy = ay + 286
f.line(48, cy - 10, 1152, cy - 10, SEP, 1, dash=True)
H(60, cy + 6, "c. 同一道超难题（8 条全错），三种做法拿到的训练信号（数值示意）")
sig = [("纯 GRPO", "8 条 0 分 → 优势全 0", [0] * 8, "token", RED, "整组零梯度，GPU 白算"),
       ("POPE 提示退火", "prompt 前塞 1–2 句 hint", [1, 0, 0, 1, 0, 1, 0, 0], "rollout", ORANGE, "3/8 做对 → 优势有正有负；hint 2 句 → 1 句 → 0"),
       ("SRPO 自蒸馏", "错样本拼参考答案当 teacher", [0.4, 0.1, 0.6, 0.2, 0.8, 0.3, 0.5, 0.7], "token", GREEN, "0 奖励 → 每 token 稠密 KL 梯度")]
for k, (nm, how, vals, unit, col, eff) in enumerate(sig):
    ry = cy + 22 + k * 40
    H(60, ry + 16, nm, col, 11.5)
    N(180, ry + 16, how, INK, 10.5)
    if unit == "rollout":
        az = zs(vals)
        for i, v in enumerate(az):
            acell(400 + i * 50, ry + 2, float(v), 46, 22, 2.0)
    else:
        for i, v in enumerate(vals):
            if v == 0:
                acell(400 + i * 50, ry + 2, 0.0, 46, 22)
            else:
                f.rect(400 + i * 50, ry + 2, 46, 22, "#DFF3E4", GREEN, 1, 3, op=0.4 + 0.6 * v)
                f.text(400 + i * 50 + 23, ry + 17, f"{v:.1f}", 10, "middle", "bold", "#1F5E33", halo=False)
    N(810, ry + 16, eff, col, 10.5, weight="bold")
N(400, cy + 150, "格 = 8 条 rollout 的组相对优势（前两行）/ 一条轨迹 8 个 token 的蒸馏梯度强度（第三行）", MUTED, 10)
N(400, cy + 168, "POPE 无退火表 → 学成依赖提示；外部示范要 IS 修正（LUFFY）", RED, 10)
y = y0 + H4 + 20

# ================= ⑤ 效率惩罚 =================
H5 = 620
y0 = y
c = f.section(y, H5, "⑤ 只罚长度 agent 就多调几轮工具；token + 轮数联合罚、减子组分位、封顶 C_max < 1",
              "RL.6.4 · RL.6.5 · RL.6.6 · RL.6.7 · RL.6.8")
H(60, c + 8, "同一个 SWE 任务的轨迹：每块 = 一轮（宽 = 该轮 token；轮数与每轮 token 示意）")
trajs = [("不罚", [1000] * 8, GRAY, None), ("只罚 token 长度", [700] * 11, RED, False), ("token + 轮数联合", [1600] * 4, GREEN, True)]
for k, (nm, rounds, col, ok) in enumerate(trajs):
    yy = c + 26 + k * 36
    N(200, yy + 17, nm, col, 11.5, "end", "bold")
    x = 210
    for t in rounds:
        w = t * 0.072
        f.rect(x, yy, w - 3, 24, "#FFFFFF" if ok is None else ("#DFF3E4" if ok else "#FDE2E1"), col, 1.2, 3)
        x += w
    tot = sum(rounds)
    N(x + 8, yy + 17, f"{len(rounds)} 轮 × {rounds[0]:,} = {tot:,}", col, 11, weight="bold")
    if ok is not None:
        f.verdict(x + 170, yy + 17, ok, f"token 只省 {(1 - tot / 8000) * 100:.0f}%，轮数反增到 {len(rounds)}" if not ok
                  else f"{(tot / 8000 - 1) * 100:+.0f}%，轮数 8 → 4（M4 实测约 −20%）", 10.5)
N(210, c + 138, "DeepSWE v1.1：各档以约 80% 输出长度拿到更高 pass；环境要允许一轮批量调用，否则少轮数无处可去", MUTED, 10)
# 三个同轴小图
py = c + 166
f.line(48, py - 8, 1152, py - 8, SEP, 1, dash=True)
H(60, py + 8, "r_{eff} = −min(C_{max}, k(b)·([ℓ − q^{ℓ}]_{+}/L_{norm} + γ·[n − q^{n}]_{+}/N_{norm}))")
lens = np.array([20, 22, 25, 30, 60])
Ln, Cm = 40, 0.6
q = float(np.quantile(lens, 0.25))
pa = np.minimum(Cm, lens / Ln)
pr = np.minimum(Cm, np.maximum(0, lens - q) / Ln)
H(60, py + 34, "a. 一道难题的子组 5 条（20–60k）：绝对罚撞顶", INK, 11)
X, Y = axes(90, py + 54, 270, 140, (0, 64), (0, 0.8), xt=[0, 20, 40, 60], yt=[0, 0.3, 0.6], xl="ℓ（k token）", yl="惩罚")
ls = np.linspace(0, 64, 65)
poly([(X(v), Y(min(Cm, v / Ln))) for v in ls], GRAY, 2)
poly([(X(v), Y(min(Cm, max(0, v - q) / Ln))) for v in ls], GREEN, 2.2)
for v, a_, r_ in zip(lens, pa, pr):
    f.dot(X(v), Y(a_), 4, GRAY, GRAY)
    f.dot(X(v), Y(r_), 4, GREEN, GREEN)
N(X(2), Y(0.6) - 8, f"绝对：{', '.join(f'{v:.2f}' for v in pa)}", GRAY, 9.5, weight="bold")
N(X(30), Y(0.12) + 4, f"减 q={q:g}k：{', '.join(f'{v:.2f}' for v in pr)}", GREEN, 9.5, "middle", "bold")
N(90, py + 242, "25k / 30k / 60k 绝对罚全是 0.60 → P99 压不动", RED, 10, weight="bold")
N(90, py + 258, f"L_{{norm}} = {Ln}k、C_{{max}} = {Cm}、ρ = 25%（示意，原文未给数）", MUTED, 9.5)
# b. 排序保持
BX = 440
H(BX, py + 34, "b. 塑形后总奖励 R̃ = R + r_{eff}：成功 vs 失败", INK, 11)
X, Y = axes(BX + 30, py + 54, 270, 140, (0, 64), (-1.6, 1.1), xt=[0, 20, 40, 60], yt=[-1, 0, 1], xl="ℓ（k token）", yl="总奖励")
poly([(X(v), Y(1 - min(Cm, v / 10))) for v in ls], GREEN, 2.2)
poly([(X(v), Y(0 - min(Cm, v / 10))) for v in ls], RED, 2.2)
poly([(X(v), Y(1 - v / 25)) for v in ls if 1 - v / 25 >= -1.6], GREEN, 1.4, True)
poly([(X(v), Y(0 - v / 25)) for v in ls if -v / 25 >= -1.6], RED, 1.4, True)
xc = 25.0
f.dot(X(xc), Y(0), 5, "#FFFFFF", RED, 2)
N(X(xc) + 8, Y(0) - 8, "无上限：长成功 < 短失败", RED, 9.5, weight="bold")
N(X(64), Y(0.4) - 6, "C_{max}=0.6：成功 ≥ 0.4", GREEN, 9.5, "end", "bold")
N(X(64), Y(-0.6) + 16, "失败 ≤ 0", RED, 9.5, "end", "bold")
N(BX + 30, py + 242, "实线 = 封顶 C_{max} < 1；虚线 = 不封顶（示意斜率）", MUTED, 10)
N(BX + 30, py + 258, "Kimi 另一种保序：长度罚只在答对样本里算", MUTED, 9.5)
# c. k(b)
CX2 = 820
H(CX2, py + 34, "c. 力度 b 越高长度罚越轻：k(b) = k_{0}e^{−(b−b_{min})/τ}", INK, 11)
X, Y = axes(CX2 + 30, py + 54, 270, 140, (0, 64), (0, 0.8), xt=[0, 20, 40, 60], yt=[0, 0.3, 0.6], xl="ℓ（k token）", yl="惩罚")
for b in range(1, 6):
    kb = math.exp(-(b - 1) / 1.5)
    col = [RED, ORANGE, PURPLE, BLUE, GREEN][b - 1]
    poly([(X(v), Y(min(Cm, kb * v / Ln))) for v in ls], col, 1.8)
    if b == 1:
        N(X(14) - 4, Y(14 / Ln) - 4, "b1", col, 9.5, "end", "bold")
    else:
        N(X(64) + 4, Y(min(Cm, kb * 64 / Ln)) + 4, f"b{b}", col, 9.5, weight="bold")
N(CX2 + 30, py + 242, "5 档力度，按 (题 x, 力度 b) 子组算优势（τ = 1.5 示意）", PURPLE, 10)
N(CX2 + 30, py + 258, "按 x 混组：高档天然更准 → 优势符号学反", RED, 10)
# 阶段化 + Long2Short
ty = py + 292
f.line(48, ty - 8, 1152, ty - 8, SEP, 1, dash=True)
H(60, ty + 10, "什么时候加", INK, 11.5)
f.rect(160, ty - 2, 300, 18, "#DCEBFA", BLUE, 1, 3)
N(310, ty + 11, "早期：只追 pass，不罚长度 / 轮数", BLUE, 10, "middle", "bold")
f.rect(462, ty - 2, 310, 18, "#DFF3E4", GREEN, 1, 3)
N(617, ty + 11, "中后期（看 pass 曲线定）：加长度 / 轮数罚", GREEN, 10, "middle", "bold")
N(790, ty + 11, "全程：无效调用 / 重复 / 盲搜罚，设上限 C_{beh}", RED, 10.5, weight="bold")
H(60, ty + 44, "单轮压缩", INK, 11.5)
f.chain(160, ty + 32, ["① Long/Short 权重插值", "② 最短正确拒绝采样", "③ 最短 vs 最长 DPO", "④ 只在答对样本里罚长"], PURPLE, 14, 10)
N(160, ty + 72, "Kimi Long2Short 四板斧；对错样本都奖短 → 学会瞎猜交卷", MUTED, 10)
N(640, ty + 72, "推理期：Thinking Budget 到点注入收束语；s1 加 Wait 延长；L1 / LCPO 按目标长度", MUTED, 10)
y = y0 + H5 + 20

# ================= ⑥ 数值 =================
H6 = 560
y0 = y
c = f.section(y, H6, "⑥ RL 的更新很小：FP4 同步把它舍掉、ε 太小把残差放大成满幅、BF16 尾数短造出训推失配",
              "RL.4.1 · RL.4.2 · RL.4.3 · RL.4.4 · RL.4.5")
H(60, c + 8, "a. FP32 master 每步 +0.01，rollout 的 FP4 权重（E2M1，1 附近格距 0.5）什么时候变")
X, Y = axes(100, c + 36, 470, 170, (0, 40), (0.9, 1.6), xt=[0, 10, 20, 30, 40], yt=[1.0, 1.25, 1.5], xl="RL 步数", fy="{:g}")
f.line(100, Y(1.25), 570, Y(1.25), "#C3C9D3", 1, dash=True)
N(574, Y(1.25) + 4, "半格", MUTED, 9.5)
steps = np.arange(41)


def rtn(v):
    return np.where(v >= 1.25, 1.5, 1.0)


m_cold = 1.00 + 0.01 * steps
m_sft = 1.24 + 0.01 * steps
rng = np.random.default_rng(5)
sr = np.array([[1.5 if rng.random() < (m - 1) / 0.5 else 1.0 for m in m_cold] for _ in range(2000)])
poly([(X(s), Y(min(v, 1.6))) for s, v in zip(steps, m_cold)], GRAY, 1.2, True)
poly([(X(s), Y(v)) for s, v in zip(steps, rtn(m_cold))], RED, 2.2)
poly([(X(s), Y(v) - 3) for s, v in zip(steps, rtn(m_sft))], GREEN, 2.2)
poly([(X(s), Y(v)) for s, v in zip(steps, sr.mean(0))], ORANGE, 2.2)
N(X(1), Y(1.0) + 16, "预量化冷启动 + 最近舍入：25 步纹丝不动", RED, 10, weight="bold")
N(X(3), Y(1.5) - 10, "SFT master 1.24：第 1 步就跨格", GREEN, 10, weight="bold")
N(X(12), Y(1.12) - 4, "随机舍入：期望 = master（灰虚线）", ORANGE, 10, weight="bold")
N(100, c + 248, f"随机舍入 P(进位) = (x − ⌊x⌋)/Δ = 0.01/0.5 = 2%（2,000 条路径平均，模拟）", MUTED, 10)
N(100, c + 264, "M4：冷启动时 384 个 routed expert 的 4-bit 码字几乎不翻；两招按赛道独立开关", MUTED, 10)
# b. eps
EX = 660
f.line(EX - 26, c + 4, EX - 26, c + 270, SEP, 1, dash=True)
H(EX, c + 8, "b. AdamW 单步幅度 |m/(√v + ε)|（稳态 m = g、v = g²，算得）")
X, Y = axes(EX + 40, c + 36, 420, 170, (1e-16, 1e-2), (0, 1.1), xt=[1e-15, 1e-12, 1e-9, 1e-6, 1e-3], yt=[0, 0.5, 1],
            logx=True, xl="梯度量级 |g|", fx="{:.0e}")
for lo, hi, col, lab in [(3e-10, 3e-9, RED, "未采样行残差"), (3e-5, 3e-4, GREEN, "有信息梯度")]:
    f.rect(X(lo), c + 36, X(hi) - X(lo), 170, col, "none", 0, 0, op=0.1)
    N((X(lo) + X(hi)) / 2, Y(0.75), lab, col, 9.5, "middle", "bold")
gg = np.logspace(-16, -2, 141)
for eps, col, lab in [(1e-15, RED, "ε=1e-15"), (1e-8, GRAY, "ε=1e-8"), (1e-7, GREEN, "ε=1e-7")]:
    poly([(X(g), Y(g / (g + eps))) for g in gg], col, 2.2 if col != GRAY else 1.4, col == GRAY)
    xh = X(eps)
    N(xh + 4, Y(0.5) + (0 if col == RED else (18 if col == GRAY else 36)), lab, col, 10, weight="bold")
N(EX, c + 248, f"残差 1e-9：ε=1e-15 → 步幅 {1e-9 / (1e-9 + 1e-15):.3f}（满幅），ε=1e-7 → {1e-9 / (1e-9 + 1e-7):.3f}", RED, 10, weight="bold")
N(EX, c + 264, "约 200,000 行词表 + Norm 被推着漂 → 复读；M4 1e-15 → 1e-7，Muon 组不受影响", MUTED, 10)
# c. 训推失配
my = c + 300
f.line(48, my - 12, 1152, my - 12, SEP, 1, dash=True)
H(60, my + 4, "c. 同一批 logits，训练 kernel 与推理 kernel 累加顺序不同 → 存成各格式后 IS 比率偏离 1（模拟）")
rng = np.random.default_rng(11)
T, V, D = 64, 2048, 256
hdn = rng.normal(0, 1, (T, D)).astype(np.float32)
Wt = (rng.normal(0, 1, (V, D)) * 4 / math.sqrt(D)).astype(np.float32)
lg_a = hdn @ Wt.T
parts = [hdn[:, i * 64:(i + 1) * 64] @ Wt[:, i * 64:(i + 1) * 64].T for i in range(4)]
tok = np.array([rng.choice(V, p=np.exp(r - r.max()) / np.exp(r - r.max()).sum()) for r in lg_a.astype(np.float64)])


def lp(lgt):
    lgt = lgt.astype(np.float64)
    m = lgt.max(1, keepdims=True)
    return (lgt - m - np.log(np.exp(lgt - m).sum(1, keepdims=True)))[np.arange(T), tok]


mis = {}
for nm, dt in [("BF16", md.bfloat16), ("FP16", np.float16), ("FP8", md.float8_e4m3fn)]:
    a_ = lg_a.astype(dt)
    b_ = sum(p_.astype(dt).astype(np.float32) for p_ in parts).astype(dt)
    r_ = np.exp(lp(a_) - lp(b_))
    mis[nm] = float(np.mean(np.abs(r_ - 1)))
for k, (nm, bits) in enumerate([("BF16", 7), ("FP16", 10), ("FP8", 3)]):
    yy = my + 22 + k * 30
    v = mis[nm]
    N(150, yy + 14, f"{nm}（{bits} 位尾数）" if nm != "FP8" else "FP8 E4M3（3 位）", INK, 10.5, "end", "bold")
    wv = max(4, (math.log10(v) + 5) / 5 * 360) if v > 0 else 4
    col = [RED, GREEN, ORANGE][k]
    f.rect(158, yy, wv, 20, col, "none", 0, 3, op=0.85)
    N(164 + wv, yy + 14, f"平均 |ratio − 1| = {v:.1e}", col, 10.5, weight="bold")
N(158, my + 122, "条长为对数刻度；1 附近一格：BF16 2^{-7} = 0.0078，FP16 2^{-10} = 0.00098", MUTED, 10)
N(158, my + 138, "MoE top-k 边界分差 < 精度误差 → 路由翻转，失配远大于 Dense", MUTED, 10)
N(158, my + 154, "BF16 → FP16 缩小失配（要 loss scaling）；批不变 kernel 去 batch 依赖", INK, 10)
N(158, my + 170, "M4：训练与 rollout 同为 FP4，逐模块共用 kernel 与量化器 → 失配回到 BF16 量级以下", GREEN, 10, weight="bold")
# d. lr / LoRA 秩
LX = 760
f.line(LX - 26, my, LX - 26, y0 + H6 - 16, SEP, 1, dash=True)
H(LX, my + 4, "d. 学习率与 LoRA 秩（同一 log 轴）", INK, 11.5)
lx0, lw = LX + 50, 300
xl_ = lambda v: lx0 + lw * (math.log2(v)) / 8  # noqa: E731
f.line(lx0, my + 76, lx0 + lw, my + 76, GRAY, 1)
for r in [1, 4, 16, 64, 256]:
    f.line(xl_(r), my + 72, xl_(r), my + 80, GRAY, 1)
    N(xl_(r), my + 94, f"r={r}", MUTED, 9.5, "middle")
f.rect(xl_(4), my + 30, xl_(16) - xl_(4), 16, GREEN, "none", 0, 3, op=0.85)
N(xl_(4) - 6, my + 42, "RLVR 4–16 打平全量", GREEN, 10, "end", "bold")
f.rect(xl_(32), my + 52, xl_(256) - xl_(32), 16, BLUE, "none", 0, 3, op=0.85)
N(xl_(32) - 6, my + 64, "SFT 32–256", BLUE, 10, "end", "bold")
N(LX, my + 116, "RL 每条约 1 bit 信号；全线性层 rsLoRA（α/√r），必须挂 MLP", MUTED, 10)
N(LX, my + 134, "lr：1e-5 第 12 轮崩，1e-6 稳；工业 5e-7~1e-6", DARK, 10.5, weight="bold")
N(LX, my + 152, "grad_norm 突增先于崩溃，与 clipfrac、ppo_kl 一起看", MUTED, 10)
y = y0 + H6 + 20

y = lineage_panel(f, y, "RL2", "⑦")
finish(f, y, "RL2", "账本：strict 0 / flexible 1 / Math-Verify 1；BT loss 0.37；PRM800K 约 80 万步；位置翻转 15%–35%，长度 +0.3~0.8 分/100 字，"
       f"Kappa ≥ 0.75；GRPO 撞分 {col_g / 2:.0f}% vs GDPO {col_d / 2:.0f}%（200 组模拟）；均匀采样有效 rollout {uf[0] * 100:.0f}%、"
       f"剔除 0/1 题后优先 γ=1 为 {ul[10] * 100:.0f}%（示意题池算得）；联合惩罚总 token 约 −20%、约 80% 长度；C_max < 1；ε 1e-15 → 1e-7；"
       f"FP4 冷启动 25 步不翻格（示意 +0.01/步）；训推失配 BF16 约为 FP16 的 {mis['BF16'] / mis['FP16']:.0f} 倍（模拟）；lr 5e-7~1e-6；"
       "RLVR LoRA r 4–16；RL 占预训练算力 21%。示意：RM 0.73、PRM 步分、P(Yes) 0.92、轨迹轮数、子组长度、τ、α/β")

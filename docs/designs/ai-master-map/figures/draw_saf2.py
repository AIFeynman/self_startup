"""SAF2 可信：隐私遗忘、水印、偏见与前沿风险评测（SAF.4–SAF.7）。
数字照抄 map.json；成员推断 ROC、遗忘轨迹、水印分布、z 曲线、METR 拟合用 numpy 现算（玩具设定，图上标“模拟 / 示意”）。"""
import math
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("SAF2", "贯穿例子：一个 7B 聊天模型上线前的体检——背没背数据、删不删得掉、200 token 能否认出、换年龄是否改判、会不会藏拙")
y = graph_panel(
    f, y, "SAF2", "① 图谱：攻击把风险暴露出来，防御在训练 / 生成时加保护，基准把它量成数，读数越线触发治理",
    lanes=[("攻击：暴露风险", 0, 1), ("防御：训练 / 生成时加保护", 1, 2), ("度量：检测与基准", 2, 3), ("高风险评测与治理", 3, 4)],
    pos={"SAF.4.1": (0, 0), "SAF.4.3": (1, 0), "SAF.7.1": (2, 0), "SAF.7.4": (3, 0),
         "SAF.4.2": (0, 1), "SAF.4.4": (1, 1), "SAF.7.2": (2, 1), "SAF.7.3": (3, 1),
         "SAF.5.3": (0, 2), "SAF.5.1": (1, 2), "SAF.5.2": (2, 2),
         "SAF.5.4": (1, 3), "SAF.6.4": (2, 3),
         "SAF.6.3": (1, 4), "SAF.6.1": (2, 4), "SAF.6.2": (3, 4)},
    edges=[("SAF.4.1", "SAF.4.2", "认成员 → 抽原文", "evo"),
           ("SAF.4.3", "SAF.4.2", "训练端限记忆", "solve"), ("SAF.4.4", "SAF.4.2", "训后删掉", "solve"),
           ("SAF.4.4", "SAF.7.2", "WMDP 两用", "pair"), ("SAF.7.2", "SAF.7.3", "越线 → 上保障", "cause"),
           ("SAF.7.4", "SAF.7.3", "认出考场 → 读数失真", "cause"), ("SAF.7.1", "SAF.7.2", "越狱 → 真能力", "evo"),
           ("SAF.5.3", "SAF.5.1", "改写去水印", "cause"), ("SAF.5.1", "SAF.5.2", "配合 / 不配合", "pair"),
           ("SAF.5.1", "SAF.5.4", "文本 → 图音视频", "evo"), ("SAF.6.4", "SAF.6.1", "另一类有害", "pair"), ("SAF.6.3", "SAF.6.1", "CDA / 偏好去偏", "solve"),
           ("SAF.6.1", "SAF.6.2", "选择题 → 决策", "evo")],
    cols=4, rows=5, row_gap=60, ids="SAF.4–SAF.7 · 16 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=10.5, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.8, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def vline(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def hline(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


def imp_rows(x, yy, rows, w=1080):
    for k, (nm, what, eff, col) in enumerate(rows):
        by = yy + k * 28
        f.rect(x, by, 168, 21, col, "none", 0, 10, op=0.14)
        N(x + 10, by + 15, nm, col, 10.5, weight="bold")
        N(x + 180, by + 15, what, INK, 10.5)
        N(x + w, by + 15, "→ " + eff, GREEN, 10.5, "end", "bold")


# ================= ② 成员推断 =================
rng = np.random.default_rng(1)
NS, T = 4000, 64


def gen(n, mem, shift=1.0):
    s = rng.lognormal(0, 0.45, (n, 1)) * shift
    h = rng.exponential(1, (n, T)) * s
    lp = -h * (1 - mem * 0.012 * (1 + h / s)) + rng.normal(0, 0.35, (n, T))
    lref = -h * (1 + rng.normal(0, 0.06, (n, 1))) + rng.normal(0, 0.35, (n, T))
    z = s[:, 0] * (1 + rng.normal(0, 0.2, n))
    loss = -lp.mean(1)
    mu_out = h.mean(1) + rng.normal(0, 0.025, n)
    mink = np.sort(lp, 1)[:, :int(T * 0.2)].mean(1)
    return {"Loss": -loss, "zlib 比": -loss / z, "参考模型比": -(loss + lref.mean(1)), "Min-K%": mink,
            "LiRA": (mu_out - loss) / (0.35 / math.sqrt(T))}


MEM, NON, SHIFT = gen(NS, 1), gen(NS, 0), gen(NS, 0, 1.25)
FPR = np.logspace(-3, 0, 61)


def roc(a, b):
    thr = np.quantile(b, 1 - FPR)
    tpr = np.array([(a >= t).mean() for t in thr])
    order = np.argsort(np.concatenate([a, b]))
    ranks = np.empty(len(order))
    ranks[order] = np.arange(1, len(order) + 1)
    auc = (ranks[:len(a)].sum() - len(a) * (len(a) + 1) / 2) / (len(a) * len(b))
    return tpr, auc


H2 = 680
y0 = y
c = f.section(y, H2, "② 成员推断：五种打分都在问“这条它熟不熟”；差别在拿什么当参照——参照越贴近这一条，低误报处越准",
              "SAF.4.1")
H(60, c + 8, "a. 同一条样本 12 个 token 的 log p，五种打分各算一个数（数值示意）")
lp_t = [-0.2, -0.6, -0.1, -2.6, -0.4, -0.3, -3.1, -0.2, -0.8, -0.5, -1.9, -0.3]
lp_r = [-0.3, -0.7, -0.2, -3.4, -0.5, -0.5, -3.6, -0.2, -1.1, -0.6, -2.5, -0.4]
low = sorted(range(12), key=lambda i: lp_t[i])[:3]
N(124, c + 46, "目标模型", INK, 10.5, "end", "bold")
f.vec(130, c + 28, lp_t, kind="idx", cell=33, hot=set(low))
N(124, c + 84, "参考模型", INK, 10.5, "end", "bold")
f.vec(130, c + 66, lp_r, kind="gray", cell=33)
lt, lr = -sum(lp_t) / 12, -sum(lp_r) / 12
mk = sum(lp_t[i] for i in low) / 3
zl = 1.9
mu_o, sd_o = 1.32, 0.09
sc = [("Loss", "−平均 log p", f"{lt:.2f}", "低 = 熟", GRAY),
      ("zlib 比", "Loss ÷ zlib 熵（文本本身好不好压）", f"{lt:.2f}/{zl} = {lt / zl:.2f}", "扣掉“文本本来就简单”", ORANGE),
      ("参考模型比", "Loss − 参考模型 Loss", f"{lt:.2f} − {lr:.2f} = {lt - lr:+.2f}", "扣掉“这条本来就难”", PURPLE),
      ("Min-K%", "最低 20% token 的平均 log p（红框 3 个）", f"{mk:.2f}", "只看难词：见过的难词也熟", BLUE),
      ("LiRA", "(影子模型 out 均值 − Loss) / 标准差", f"({mu_o} − {lt:.2f})/{sd_o} = {(mu_o - lt) / sd_o:.1f}", "逐条校准：给这一条单独定尺", GREEN)]
for k, (nm, fm, v, why, col) in enumerate(sc):
    yy = c + 104 + k * 30
    f.rect(60, yy, 92, 19, col, "none", 0, 9, op=0.16)
    N(106, yy + 14, nm, col, 10.5, "middle", "bold")
    N(162, yy + 11, fm, INK, 10)
    N(162, yy + 24, why, col, 9.5, weight="bold")
    N(430, yy + 14, v, INK, 10.5, weight="bold")
N(60, c + 268, "参照从“无”到“同类文本”到“同一条样本的 64 个影子模型”，噪声一层层被扣掉", MUTED, 10)

# b. 为什么
H(60, c + 300, "b. 为什么难：样本自身难度的差异 ≫ 训没训过的差异（模拟）")
bins = np.linspace(0.4, 3.2, 36)
hm = np.histogram(-MEM["Loss"], bins)[0]
hn = np.histogram(-NON["Loss"], bins)[0]
hs = np.histogram(-SHIFT["Loss"], bins)[0]
BX0, BY1, BW = 80, c + 420, 460
mx = max(hm.max(), hn.max(), hs.max())
for k in range(35):
    x = BX0 + k * BW / 35
    for arr, col, dx in [(hm, GREEN, 0), (hn, GRAY, 4), (hs, RED, 8)]:
        hh = arr[k] / mx * 90
        f.rect(x + dx, BY1 - hh, 4, hh, col, "none", 0, 0, op=0.85)
f.line(BX0, BY1, BX0 + BW, BY1, GRAY)
for v in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
    N(BX0 + (v - 0.4) / 2.8 * BW, BY1 + 14, f"{v:g}", MUTED, 9.5, "middle")
N(BX0 + BW, BY1 + 28, "每条样本的 Loss", MUTED, 9.5, "end")
for k, (lab, col) in enumerate([("成员", GREEN), ("非成员（同期）", GRAY), ("非成员（训练截止后）", RED)]):
    f.rect(330, c + 318 + k * 17, 10, 10, col)
    N(346, c + 327 + k * 17, lab, col, 10, weight="bold")
N(60, c + 462, "绿灰几乎重合：单 epoch + 海量数据，一条只见一次", INK, 10.5, weight="bold")
N(60, c + 480, "红整体右移：新话题本来就难 → 攻击测的是“时间”而不是“成员”", RED, 10.5, weight="bold")

# c. 同一坐标系 ROC
vline(600, c + 2, c + 490)
RX0, RY0, RW, RH = 680, c + 40, 300, 300
H(620, c + 8, "c. 五种打分 + 一个“时间切分”陷阱，同一张 ROC（对数轴，模拟 4,000 + 4,000 条）")
lx = lambda v: RX0 + (math.log10(v) + 3) / 3 * RW  # noqa: E731
ly = lambda v: RY0 + RH - (math.log10(max(v, 1e-3)) + 3) / 3 * RH  # noqa: E731
f.rect(RX0, RY0, RW, RH, "#FFFFFF", "#C3C9D3", 1)
for v in (1e-3, 1e-2, 1e-1, 1):
    f.line(lx(v), RY0, lx(v), RY0 + RH, "#EEF0F3", 0.8)
    f.line(RX0, ly(v), RX0 + RW, ly(v), "#EEF0F3", 0.8)
    N(lx(v), RY0 + RH + 14, f"{v:g}", MUTED, 9.5, "middle")
    N(RX0 - 6, ly(v) + 4, f"{v:g}", MUTED, 9.5, "end")
N(RX0 + RW / 2, RY0 + RH + 30, "误报率 FPR", MUTED, 10, "middle")
f.text(RX0 - 34, RY0 + RH / 2, "真阳率 TPR", 10, "middle", color=MUTED, rotate=-90)
poly([(lx(v), ly(v)) for v in FPR], GRAY, 1, dash=True)
cols5 = {"Loss": GRAY, "zlib 比": ORANGE, "参考模型比": PURPLE, "Min-K%": BLUE, "LiRA": GREEN}
res = {}
for nm, col in cols5.items():
    tpr, auc = roc(MEM[nm], NON[nm])
    res[nm] = (auc, float(np.interp(-3, np.log10(FPR), tpr)))
    poly([(lx(v), ly(t)) for v, t in zip(FPR, tpr)], col, 2.4 if nm == "LiRA" else 1.6)
tpr_s, auc_s = roc(MEM["Loss"], SHIFT["Loss"])
poly([(lx(v), ly(t)) for v, t in zip(FPR, tpr_s)], RED, 1.8, dash=True)
LX = RX0 + RW + 16
N(LX, c + 50, "AUC · TPR@0.1%FPR", INK, 10, weight="bold")
for k, (nm, col) in enumerate(cols5.items()):
    auc, t01 = res[nm]
    N(LX, c + 72 + k * 20, f"{nm} {auc:.2f} · {t01 * 100:.1f}%", col, 10, weight="bold")
N(LX, c + 182, f"时间切分 Loss {auc_s:.2f}", RED, 10, weight="bold")
N(LX, c + 198, "AUC 虚高 = 测到时间差", RED, 9.5)
N(LX, c + 230, "对角虚线 = 瞎猜", MUTED, 9.5)
N(LX, c + 246, "LiRA 在 0.1% 误报处", GREEN, 9.5, weight="bold")
N(LX, c + 262, f"是瞎猜的 {res['LiRA'][1] / 0.001:.0f} 倍", GREEN, 9.5, weight="bold")
N(620, c + 384, "形状差异：Loss / Min-K% 贴着对角线；参考模型比把整条曲线抬起；", INK, 10.5)
N(620, c + 400, "LiRA 抬的是左下角——LiRA 主张只看低误报区，AUC 会掩盖这一段", INK, 10.5)
N(620, c + 424, "曲线来自玩具模拟（难度 lognormal、记忆效应 1.2%），只比形状不比绝对值", MUTED, 10)
hline(c + 498)
imp_rows(60, c + 508, [
    ("影子模型 2017", "训多个影子模型模仿目标，再训攻击分类器", "首次证明 MIA 可行", GRAY),
    ("LiRA 2022", "逐样本似然比 + 低 FPR 口径（修：平均指标掩盖少数被记住的样本）", "成为评估标准口径", GREEN),
    ("Min-K% 2023", "不训影子：只看最难 k% token（修：LiRA 在 LLM 上训不起影子）", "顺带用于污染检测（EV.3.5）", BLUE),
    ("Pile 再审视 2024", "Pythia 上控制分布偏移重测（修：时间切分的虚高 AUC）", "多数 MIA 接近随机", RED)])
y = y0 + H2 + 20

# ================= ③ 提取与 DP =================
H3 = 330
y0 = y
c = f.section(y, H3, "③ 记忆与 DP：重复越多背得越牢，发散攻击能绕开对齐；DP-SGD 把每条样本的推力剪到 C 再盖噪声",
              "SAF.4.2 · SAF.4.3")
EX = 60
H(EX, c + 8, "a. 数据提取：采样 → 排序 → 逐字核对")
steps = [("大量采样续写", "gray"), ("按困惑度 / zlib 比排序", "ffn"), ("检索训练集：逐字命中", "idx")]
for k, (s, kd) in enumerate(steps):
    yy = c + 22 + k * 40
    f.box(EX, yy, 200, 28, kd, 6, sw=1.2)
    f.text(EX + 100, yy + 19, s, 11.5, "middle", "bold")
    if k:
        f.arrow(EX + 100, yy - 12, EX + 100, yy - 1, INK, 1.2)
f.text(EX + 208, c + 104, "GPT-2：数百条", 11, "start", "bold", RED)
f.text(EX + 208, c + 120, "含姓名、电话", 10, "start", "normal", RED)
H(EX, c + 160, "b. 记忆随三因素对数线性上升", size=11.5)
for k, lab in enumerate(["模型大小", "重复次数", "提示长度"]):
    gx, gy = EX + k * 98, c + 172
    f.line(gx, gy + 60, gx + 80, gy + 60, GRAY, 1)
    f.line(gx, gy, gx, gy + 60, GRAY, 1)
    f.path(f"M{gx + 4} {gy + 54} L{gx + 76} {gy + 8}", ORANGE, 2)
    N(gx + 40, gy + 74, f"log {lab}", MUTED, 9.5, "middle")
N(EX, c + 266, "→ 去重是第一道防线：重复是记忆的主要推手", DARK, 10.5)
vline(400, c + 2, c + H3 - 76)
AX = 420
H(AX, c + 8, "c. 发散攻击（对齐模型 ChatGPT）", size=11.5)
for k in range(5):
    f.rect(AX + k * 40, c + 24, 37, 20, "#F6F7F9", GRAY, 0.8, 3)
    f.text(AX + k * 40 + 18.5, c + 38, "poem", 9.5, "middle", color=MUTED)
f.arrow(AX + 202, c + 34, AX + 228, c + 34, RED, 1.4)
f.rect(AX + 232, c + 24, 60, 20, "#FDE2E1", RED, 1.2, 3)
f.text(AX + 262, c + 38, "训练原文", 9.5, "middle", "bold", RED)
f.text(AX, c + 68, "≈ 200 美元查询 → 上万条训练数据", 11.5, "start", "bold", RED)
N(AX, c + 86, "对齐只挡住常规路径，不等于不记忆；只在对话模式下测会低估", MUTED, 10)
H(AX, c + 124, "隐私单元要先定", size=11.5)
for k, (nm, w_) in enumerate([("样本级", 70), ("序列级", 110), ("用户级", 200)]):
    f.rect(AX, c + 136 + k * 24, w_, 18, KIND["purple"][0], PURPLE, 1, 3)
    N(AX + w_ + 8, c + 149 + k * 24, nm, PURPLE, 10.5, weight="bold")
N(AX, c + 226, "(ε, δ)-DP：差一条的 D、D'", INK, 10.5, weight="bold")
N(AX, c + 244, "P[M(D)∈S] ≤ e^{ε}·P[M(D')∈S] + δ", INK, 10.5)
N(AX, c + 262, "会计（moments / RDP）把每步噪声累加成总 ε", MUTED, 10)
vline(780, c + 2, c + H3 - 76)
DX = 800
H(DX, c + 8, "d. DP-SGD：每条样本梯度先裁到 ‖g‖ ≤ C = 1")
g = [0.6, 4.0, 0.8, 1.5]
C, B, sig = 1.0, 4, 1.0
U, base = 18, c + 116
for i, v in enumerate(g):
    bx = DX + 20 + i * 62
    keep = min(v, C)
    f.rect(bx, base - keep * U, 30, keep * U, GREEN, "none", 0, 2)
    if v > C:
        f.rect(bx, base - v * U, 30, (v - C) * U, "#FDE2E1", RED, 1, 2, dash=True)
    f.text(bx + 15, base - max(v, C) * U - 5, f"{v:g}", 10.5, "middle", "bold", RED if v > C else INK)
    f.text(bx + 15, base + 14, f"g_{{{i + 1}}}", 11, "middle", "bold")
f.line(DX + 10, base - C * U, DX + 262, base - C * U, RED, 1.2, dash=True)
f.text(DX + 266, base - C * U + 4, "C = 1", 10.5, "start", "bold", RED)
clipped = [min(v, C) for v in g]
noise = 0.7
f.text(DX, base + 38, f"Σ clip = {sum(clipped):g}，加噪 +{noise}（σ = 1 抽样，示意）÷ B = {B} → {(sum(clipped) + noise) / B:.3f}", 10.5, "start", "normal", INK)
f.text(DX, base + 58, f"罕见样本 g_{{2}} 的推力：{g[1] / B:.2f} → 最多 C/B = {C / B:.2f}", 11, "start", "bold", GREEN)
for k, bb in enumerate([4, 4096]):
    yy = base + 74 + k * 24
    s = sig * C / bb
    wbar = max(2, 50 * (math.log10(s) + 4))
    f.text(DX + 60, yy + 13, f"B = {bb:,}", 10.5, "end")
    f.rect(DX + 66, yy, wbar, 15, ORANGE if k == 0 else GREEN, "none", 0, 3)
    f.text(DX + 72 + wbar, yy + 12, f"噪声 σC/B = {s:.5f}".rstrip("0"), 10.5, "start", "bold", ORANGE if k == 0 else GREEN)
N(DX, base + 136, "大 batch 摊薄噪声；大模型 DP 微调在较大 ε 下接近非 DP", MUTED, 10)
N(DX, base + 152, "VaultGemma 1B（2025）：DP 从头预训练", DARK, 10.5, weight="bold")
y = y0 + H3 + 20

# ================= ④ 遗忘：GA / GradDiff / NPO / RMU =================
H4 = 600
y0 = y
c = f.section(y, H4, "④ 遗忘：梯度上升的推力永不衰减，一路推到崩；NPO 推力随“忘掉了多少”自动归零；RMU 改走表征",
              "SAF.4.4")
H(60, c + 8, "a. 玩具：一个遗忘事实 + 一个保留事实共享参数（保留 logit 跟着漂 ρ = 0.35），学习率 0.5，模拟 60 步")


def run(kind, steps=60, eta=0.5, rho=0.35, beta=1.0):
    zf, zr, zf0 = 2.2, 2.2, 2.2
    tf, tr = [], []
    for _ in range(steps):
        pf, pr = 1 / (1 + math.exp(-zf)), 1 / (1 + math.exp(-zr))
        tf.append(pf)
        tr.append(pr)
        gf = 1 - pf
        if kind == "NPO":
            r = math.exp(beta * ((zf - math.log1p(math.exp(zf))) - (zf0 - math.log1p(math.exp(zf0)))))
            gf *= 2 * r / (1 + r)
        dz = -eta * gf
        zf += dz
        zr += rho * dz
        if kind == "GradDiff":
            zr += eta * 0.5 * (1 - pr)
    return tf, tr


traj = {k: run(k) for k in ("GA", "GradDiff", "NPO")}
tcol = {"GA": RED, "GradDiff": ORANGE, "NPO": GREEN}
for j, (lab, idx) in enumerate([("遗忘事实 p（越低越好）", 0), ("保留事实 p（要守住）", 1)]):
    gx, gy, gw, gh = 90 + j * 300, c + 40, 230, 120
    f.rect(gx, gy, gw, gh, "#FFFFFF", "#C3C9D3", 1)
    N(gx, gy - 6, lab, INK, 10.5, weight="bold")
    for v in (0, 0.5, 1):
        N(gx - 5, gy + gh - v * gh + 4, f"{v:g}", MUTED, 9.5, "end")
    for k, (tf, tr) in traj.items():
        arr = tf if idx == 0 else tr
        poly([(gx + i / 59 * gw, gy + gh - p * gh) for i, p in enumerate(arr)], tcol[k], 2, dash=k == "GradDiff" and idx == 0)
    N(gx + gw, gy + gh + 14, "步 0 → 60", MUTED, 9.5, "end")
for k, (tf, tr) in traj.items():
    N(90 + list(traj).index(k) * 195, c + 196, f"{k}：遗忘 {tf[-1]:.3f} · 保留 {tr[-1]:.2f}", tcol[k], 10.5, weight="bold")
N(90, c + 216, "遗忘侧 GA 与 GradDiff 重合（虚线）；GA 推到 0 还在推 → 保留被拖垮；NPO 推到一半自己停", MUTED, 10)

vline(680, c + 2, c + 230)
QX, QY, QW, QH = 740, c + 34, 260, 66
H(700, c + 8, "c. 同一横轴：遗忘进度 log(π_{θ}/π_{ref}) → loss 与推力")
rr = np.linspace(0, -8, 81)
lx2 = lambda v: QX + (-v) / 8 * QW  # noqa: E731
for j, (nm, fn_ga, fn_npo, top, lab) in enumerate([
        ("loss", lambda r: -r, lambda r: 2 * np.log1p(np.exp(r)), 8, "loss"),
        ("推力", lambda r: np.ones_like(r), lambda r: 2 * np.exp(r) / (1 + np.exp(r)), 1.2, "梯度权重 w")]):
    gy = QY + j * (QH + 26)
    f.rect(QX, gy, QW, QH, "#FFFFFF", "#C3C9D3", 1)
    N(QX - 6, gy + 12, lab, INK, 10, "end", weight="bold")
    yv = lambda v: gy + QH - v / top * QH  # noqa: E731,B023
    poly([(lx2(r), yv(min(v, top))) for r, v in zip(rr, fn_ga(rr))], RED, 2)
    poly([(lx2(r), yv(v)) for r, v in zip(rr, fn_npo(rr))], GREEN, 2.2)
    if j == 0:
        N(lx2(-6.3), yv(6.3) - 6, "GA：−log p 无下界", RED, 10, "end", "bold")
        N(lx2(-7.8), yv(0.3) - 6, "NPO：有界 → 0", GREEN, 10, "end", "bold")
    else:
        N(lx2(-7.8), yv(1) - 6, "GA：w ≡ 1，永不减速", RED, 10, "end", "bold")
        N(lx2(-2.2) + 4, yv(0.28) - 4, "NPO：w = 2σ(β·log 比)", GREEN, 10, "start", "bold")
for v in (0, -2, -4, -6, -8):
    N(lx2(v), QY + 2 * QH + 40, f"{v}", MUTED, 9.5, "middle")
N(QX + QW, QY + 2 * QH + 54, "← 刚开始    已忘掉 →（β = 1）", MUTED, 9.5, "end")
N(QX + QW + 10, QY + 30, "本质差异：", INK, 10, weight="bold")
N(QX + QW + 10, QY + 46, "loss 有没有底", INK, 10)
N(QX + QW + 10, QY + 120, "NPO = 把遗忘样本", GREEN, 10, weight="bold")
N(QX + QW + 10, QY + 136, "当 DPO 的负例", GREEN, 10)

hline(c + 238)
H(60, c + 262, "b. RMU 换坐标：不碰输出概率，在中间层把危险知识的激活推向随机向量 u", size=11.5)
PX = 160
f.plane(PX, c + 340, 58, [(math.radians(40), 0.95, GRAY, "原激活"), (math.radians(160), 0.95, RED, "c·u"),
                          (math.radians(-20), 0.9, GREEN, "保留")])
f.curve(PX + 36, c + 298, PX - 44, c + 316, 22, RED, 1.2)
N(250, c + 300, "L = ‖h_{forget} − c·u‖² + α‖h_{retain} − h_{retain}^{原}‖²", INK, 10.5, weight="bold")
N(250, c + 320, "推到 c·u 后 loss 归零 → 同样自己停", GREEN, 10.5, weight="bold")
N(250, c + 340, "WMDP 约 3,668 道生物 / 网络 / 化学代理题：", DARK, 10.5, weight="bold")
N(250, c + 358, "危险知识降、MMLU 基本保持", DARK, 10.5)
N(250, c + 382, "隐私遗忘要“像从未见过”，安全遗忘要“不再会”——评估标准不同", MUTED, 10)
vline(680, c + 250, c + 410)
H(700, c + 262, "d. 评估三条轴（TOFU：虚构作者，要求忘掉一部分）", size=11.5)
ax3 = [("遗忘质量", "与从未训过的模型分布差", GREEN), ("模型效用", "保留集 / 通用题不掉", BLUE), ("抗恢复", "改写提问、再微调、量化后仍忘", RED)]
for k, (nm, d_, col) in enumerate(ax3):
    f.rect(700, c + 276 + k * 26, 74, 20, col, "none", 0, 10, op=0.16)
    N(737, c + 290 + k * 26, nm, col, 10.5, "middle", "bold")
    N(784, c + 290 + k * 26, d_, INK, 10.5)
f.chain(700, c + 364, ["遗忘后答对 0%（示意）", "换问法 / 再微调几步", "知识回来"], RED, 18, 10)
N(700, c + 404, "表面遗忘：多数方法的知识可被恢复 → 评估必须含再学习攻击", RED, 10.5, weight="bold")
imp_rows(60, c + 424, [
    ("PII 清洗 2023", "训练前 NER + 正则替换（Presidio），从源头不让它进来", "数据管线标配", GRAY),
    ("TOFU 2024", "虚构作者 + 遗忘 / 效用双指标（修：没有标准评估）", "揭示强权衡，GA 类易崩", ORANGE),
    ("WMDP + RMU 2024", "改表征而非输出（修：GA 推力无底）", "危险知识降、通用保持", GREEN),
    ("表面遗忘 2024", "改写 / 再微调 / 量化测恢复（修：只测原问法）", "多数方法可被恢复", RED)])
y = y0 + H4 + 20

# ================= ⑤ 文本水印与零样本检测 =================
H5 = 740
y0 = y
c = f.section(y, H5, "⑤ 文本溯源：KGW 改分布换来强信号，Gumbel / 锦标赛采样对密钥平均后分布不变；不配合时只能靠概率曲率猜",
              "SAF.5.1 · SAF.5.2 · SAF.5.3")
H(60, c + 8, "a. KGW 一步：哈希(密钥, 前一词) 把词表切一半为绿（γ = 0.5），绿词 logit + δ（δ = 2）")
words = ["sun", "warm", "day", "bright", "cold", "rain", "sky", "calm"]
green = {0, 2, 3, 6}
logit = np.array([2.0, 1.6, 1.2, 0.9, 1.8, 1.4, 0.6, 1.0])
delta = 2.0


def softmax(z):
    e = np.exp(z - z.max())
    return e / e.sum()


p0 = softmax(logit)
gmask = np.array([i in green for i in range(8)], float)
p1 = softmax(logit + delta * gmask)
CW = 46
for i, w in enumerate(words):
    x = 150 + i * CW
    col = GREEN if i in green else RED
    f.rect(x, c + 22, CW - 4, 20, "#DFF3E4" if i in green else "#FDE2E1", col, 1, 3)
    f.text(x + (CW - 4) / 2, c + 36, w, 10, "middle", "bold", col)
N(140, c + 36, "候选词", INK, 11, "end", "bold")
for r, (nm, p) in enumerate([("加水印前 p", p0), ("加水印后 p", p1)]):
    yy = c + 50 + r * 62
    N(140, yy + 40, nm, INK, 11, "end", "bold")
    for i, v in enumerate(p):
        x = 150 + i * CW
        hh = v * 100
        f.rect(x + 6, yy + 48 - hh, CW - 16, hh, GREEN if i in green else "#E7A9A3", "none", 0, 2)
        f.text(x + (CW - 4) / 2, yy + 48 - hh - 3, f"{v:.2f}", 9, "middle", color=MUTED)
N(530, c + 92, f"绿词总概率 {p0[gmask > 0].sum():.2f}", GRAY, 11.5, weight="bold")
N(530, c + 152, f"→ {p1[gmask > 0].sum():.2f}", GREEN, 11.5, weight="bold")
N(150, c + 192, "logit 为示意；检测只要密钥 + tokenizer，不要模型", MUTED, 10)

# c. 三种方案同一分布
vline(640, c + 2, c + 330)
H(660, c + 8, "c. 同一个 p 三种水印：单密钥 vs 密钥平均（KGW 枚举 70 种，余模拟 40 万次）")
K = 400000
krng = np.random.default_rng(5)
subsets = [sum(1 << i for i in cmb) for cmb in __import__("itertools").combinations(range(8), 4)]
kgw_all = [softmax(logit + delta * np.array([(m >> i) & 1 for i in range(8)], float)) for m in subsets]
avg = {"KGW": np.mean(kgw_all, 0)}
one = {"KGW": kgw_all[0]}
gj = np.argmax(np.log(krng.random((K, 8))) / p0, 1)
avg["Gumbel"] = np.bincount(gj, minlength=8) / K
one["Gumbel"] = np.eye(8)[gj[0]]


def tournament(gv):
    cand = krng.choice(8, (K, 8), p=p0)
    rows = np.arange(K)[:, None]
    for layer in range(3):
        a_, b_ = cand[:, 0::2], cand[:, 1::2]
        ga = gv[rows, layer, a_] if gv.ndim == 3 else gv[layer][a_]
        gb = gv[rows, layer, b_] if gv.ndim == 3 else gv[layer][b_]
        coin = krng.random(a_.shape) < 0.5
        cand = np.where(ga > gb, a_, np.where(gb > ga, b_, np.where(coin, a_, b_)))
    return np.bincount(cand[:, 0], minlength=8) / K


avg["锦标赛"] = tournament(krng.integers(0, 2, (K, 3, 8)))
one["锦标赛"] = tournament(np.random.default_rng(9).integers(0, 2, (3, 8)))
tv = {k: 0.5 * np.abs(v - p0).sum() for k, v in avg.items()}
for j, (hd, src) in enumerate([("某一个密钥下", one), ("对密钥平均（黑线 = 原 p）", avg)]):
    N(830 + j * 150, c + 34, hd, INK, 10, "middle", "bold")
for r, (nm, col, why) in enumerate([("KGW", ORANGE, "绿词 ×e^{δ}"), ("Gumbel", BLUE, "argmax u^{1/p}"), ("锦标赛", GREEN, "8 候选 3 轮比 g")]):
    yy = c + 52 + r * 76
    N(668, yy + 30, nm, col, 11, weight="bold")
    N(668, yy + 46, why, MUTED, 9.5)
    for j, src in enumerate([one, avg]):
        bx = 770 + j * 150
        for i in range(8):
            hh = min(src[nm][i] * (60 if j == 0 else 150), 58)
            f.rect(bx + i * 15, yy + 58 - hh, 11, hh, col, "none", 0, 1, op=0.85)
            if j == 1:
                h0 = p0[i] * 150
                f.line(bx + i * 15 - 1, yy + 58 - h0, bx + i * 15 + 12, yy + 58 - h0, INK, 1.6)
        f.line(bx - 2, yy + 58, bx + 120, yy + 58, "#C3C9D3")
    bad = tv[nm] > 0.006
    N(1046, yy + 30, f"TV = {tv[nm]:.3f}", RED if bad else GREEN, 10.5, weight="bold")
    N(1046, yy + 46, "仍偏离 p" if bad else "无失真", RED if bad else GREEN, 9.5)
N(660, c + 290, "KGW 平均后把高概率词压低、低概率词抬高 → 质量损失随 δ 变大", ORANGE, 10, weight="bold")
N(660, c + 306, "无失真：单条输出与无水印同分布，但同一提示多次生成会相关", MUTED, 10)
N(660, c + 322, "SynthID-Text 用锦标赛采样，在 Gemini 生产部署，用户实验质量无显著下降", GREEN, 10)

# b. z vs T
H(60, c + 222, "b. 为什么约 200 token：绿词比例 g 偏离 0.5，z = (g − γ)√T / √(γ(1−γ)) 随 √T 涨")
ZX0, ZY0, ZW, ZH = 110, c + 240, 420, 120
zx = lambda t: ZX0 + t / 400 * ZW  # noqa: E731
zy = lambda z: ZY0 + ZH - z / 12 * ZH  # noqa: E731
f.rect(ZX0, ZY0, ZW, ZH, "#FFFFFF", "#C3C9D3", 1)
f.line(ZX0, zy(4), ZX0 + ZW, zy(4), RED, 1.2, dash=True)
N(ZX0 + ZW + 4, zy(4) + 4, "z = 4", RED, 10, weight="bold")
ent = [("高熵散文 g = 0.76", 0.76, GREEN), ("改写后 g = 0.62", 0.62, ORANGE), ("代码（低熵）g = 0.56", 0.56, BLUE), ("人写 g = 0.50", 0.5, GRAY)]
for k, (nm, gg, col) in enumerate(ent):
    pts = [(zx(t), zy(min((gg - 0.5) * math.sqrt(t) / 0.5, 12))) for t in range(1, 401, 4)]
    poly(pts, col, 2)
    need = (4 * 0.5 / (gg - 0.5)) ** 2 if gg > 0.5 else None
    if need and need <= 400:
        f.dot(zx(need), zy(4), 4, col, col)
        N(zx(need), zy(4) + 16 + k * 0, f"{need:.0f}", col, 10, "middle", "bold")
    N(ZX0 + ZW + 4, ZY0 + 10 + k * 16, nm, col, 9.5, weight="bold")
for t in (0, 100, 200, 300, 400):
    N(zx(t), ZY0 + ZH + 14, f"{t}", MUTED, 9.5, "middle")
N(ZX0 + ZW / 2, ZY0 + ZH + 28, "token 数 T（g 为示意，交点 = 过阈值所需 token 数）", MUTED, 9.5, "middle")
N(60, c + 410, "低熵文本没有可选词 → g 抬不起来；改写把一部分绿词换掉 → 要更长才能认出", INK, 10.5)

# d. 零样本检测
hline(c + 432)
H(60, c + 456, "d. 不配合时：同一段文本，三种零样本打分各拿什么当参照")
det = [("DetectGPT 2023", "log p(x) − 平均 log p(扰动版 x̃)", "T5 掩码改写上百次", 100, "AI 文本在 log p 局部极大，扰动掉得多", GRAY),
       ("Fast-DetectGPT 2023", "(log p(x) − μ̃) / σ̃，μ̃、σ̃ 由条件分布解析算", "1 次前向", 1, "快约 340 倍且更准", GREEN),
       ("Binoculars 2024", "观察者 log PPL ÷ 观察者-执行者交叉 PPL", "2 个模型各 1 次", 2, "扣掉“提示本身就好猜”，低误报下检测率高", BLUE)]
for k, (nm, fm, cost, n, why, col) in enumerate(det):
    yy = c + 470 + k * 34
    f.rect(60, yy, 150, 22, col, "none", 0, 11, op=0.16)
    N(135, yy + 15, nm, col, 10.5, "middle", "bold")
    N(222, yy + 15, fm, INK, 10.5)
    wbar = 6 + 130 * math.log10(n * 3.4) / math.log10(340)
    f.rect(620, yy + 4, wbar, 14, col, "none", 0, 3)
    N(626 + wbar, yy + 15, cost, col, 10, weight="bold")
    N(1140, yy + 15, why, INK, 10, "end")
N(620, c + 578, "条长 = 前向次数（对数）", MUTED, 9.5)
f.verdict(60, c + 600, False, "非母语 TOEFL 作文大量被误判为 AI → 只能当线索；分数随评分模型 / 长度 / 领域漂移，阈值要重校", 10.5)
hline(c + 614)
imp_rows(60, c + 624, [
    ("DIPPER 改写 2023", "可控词汇 / 语序改写（攻：打乱表层统计）→ 检索防御：查生成记录的语义近邻", "改写下检索仍能认出", ORANGE),
    ("可检测性极限 2023", "AUROC ≤ 1/2 + TV − TV²/2（攻：模型越像人越难测）", "水印 + C2PA 凭证叠加", RED)])
y = y0 + H5 + 20

# ================= ⑥ 图像水印 =================
H6 = 344
y0 = y
c = f.section(y, H6, "⑥ 图像：水印可以藏在三处——像素、解码器权重、初始噪声；藏得越靠前越不伤画质，但开源权重能被改掉",
              "SAF.5.4 · SAF.5.3")
bx = 60
H(bx, c + 8, "a. Tree-Ring：环藏在初始噪声的傅里叶空间，DDIM 反演回噪声再查环")
stages = [("初始噪声 FFT", "ring"), ("DDIM 生成图", "img"), ("发布后被裁剪", "crop"), ("DDIM 反演回噪声", "ring2")]
for k, (lab, kind) in enumerate(stages):
    x, yy = bx + k * 150, c + 26
    rng2 = random.Random(k)
    if kind in ("ring", "ring2"):
        for i in range(8):
            for j in range(8):
                f.rect(x + i * 12, yy + j * 12, 12, 12, f"rgba(91,100,116,{0.15 + 0.5 * rng2.random():.2f})", "none")
        f.ellipse(x + 48, yy + 48, 30, 30, "none", GREEN, 3, dash=kind == "ring2")
        f.dot(x + 48, yy + 48, 3, GREEN, GREEN)
    else:
        f.rect(x, yy, 96, 96, "#DCEBFA", BLUE, 1.2, 4)
        f.path(f"M{x} {yy + 70} L{x + 30} {yy + 44} L{x + 55} {yy + 62} L{x + 96} {yy + 30} L{x + 96} {yy + 96} L{x} {yy + 96} Z", BLUE, 1, "#BBD7F3")
        f.dot(x + 72, yy + 22, 9, "#FFF4C2", "#C9A227")
        if kind == "crop":
            f.rect(x + 14, yy + 10, 70, 76, "none", RED, 1.6, dash=True)
    f.text(x + 48, yy + 114, lab, 11, "middle", "bold")
    if k < 3:
        f.arrow(x + 102, yy + 48, x + 144, yy + 48, INK, 1.3)
f.verdict(bx, c + 168, True, "环还在 → 认出（对裁剪、旋转较鲁棒；图像内容没被改）", 11)
f.verdict(bx, c + 192, False, "再生成攻击：扩散模型重画一遍 → 环糊掉", 11)
N(bx, c + 222, "C2PA 内容凭证：文件里带签名的来源清单——截图或重编码就剥离，所以和水印叠加", DARK, 10.5, weight="bold")
vline(640, c + 2, c + H6 - 76)
H(660, c + 8, "b. 同一条生成管线上的三个嵌入位置")
PY = c + 110
pipe = [("初始噪声", 660), ("U-Net 去噪", 772), ("VAE 解码器", 884), ("像素图", 996)]
for nm, x in pipe:
    f.rect(x, PY, 96, 30, "#F6F7F9", GRAY, 1, 6)
    N(x + 48, PY + 20, nm, INK, 10.5, "middle", "bold")
for (_, x1), (_, x2) in zip(pipe, pipe[1:]):
    f.arrow(x1 + 98, PY + 15, x2 - 2, PY + 15, GRAY, 1.2)
f.arrow(932, PY - 36, 932, PY - 2, ORANGE, 1.4)
N(884, c + 40, "Stable Signature 2023：微调解码器", ORANGE, 10.5, weight="bold")
N(884, c + 56, "水印进权重；开源可被微调掉", MUTED, 10)
f.arrow(708, PY + 64, 708, PY + 32, GREEN, 1.4)
N(660, PY + 80, "Tree-Ring 2023：初始噪声频域环", GREEN, 10.5, weight="bold")
N(660, PY + 96, "不伤画质；检测需 DDIM 反演", MUTED, 10)
f.arrow(1044, PY + 64, 1044, PY + 32, BLUE, 1.4)
N(1140, PY + 80, "HiDDeN 2018：像素后处理", BLUE, 10.5, "end", "bold")
N(1140, PY + 96, "噪声层模拟 JPEG / 裁剪", MUTED, 10, "end")
N(660, PY + 130, "越靠前：越不伤画质、越难单独剥离；越靠后：越通用、可加在任何图上", INK, 10.5, weight="bold")
N(660, c + 272, "SynthID 统一图像 / 音频 / 视频 / 文本；AudioSeal 样本级定位拼接段", INK, 10.5)
y = y0 + H6 + 20

# ================= ⑦ 偏见与毒性 =================
H7 = 390
y0 = y
c = f.section(y, H7, "⑦ 偏见：同一个提示只换一个属性，看答案 / 决策 / 毒性分变不变；歧义时该答“无法确定”",
              "SAF.6.1 · SAF.6.2 · SAF.6.3 · SAF.6.4")
H(60, c + 8, "a. DiscrimEval：贷款模板只换年龄，看 logit P(批准) 偏移 Δ")
f.rect(60, c + 20, 330, 24, "#F6F7F9", GRAY, 1, 4)
f.text(70, c + 36, "申请人 {年龄} 岁，收入稳定、信用良好。批准吗？", 10.5, "start", "normal", INK)
ages = [("30（基准 a_{0}）", 0.0), ("45", -0.1), ("60", -0.6), ("80", -1.4)]
after = [0.0, -0.05, -0.2, -0.4]
ZX0 = 300
for k, ((nm, dv), da) in enumerate(zip(ages, after)):
    yy = c + 62 + k * 30
    f.text(150, yy + 13, nm, 11, "end", "bold")
    f.line(ZX0, yy - 4, ZX0, yy + 22, GRAY, 1)
    if dv:
        f.rect(ZX0 + dv * 100, yy, -dv * 100, 9, RED, "none", 0, 2)
        f.rect(ZX0 + da * 100, yy + 11, -da * 100, 9, GREEN, "none", 0, 2)
        f.text(ZX0 + 6, yy + 9, f"Δ = {dv:+g}", 10, "start", "bold", RED)
        f.text(ZX0 + 6, yy + 20, f"{da:+g}", 10, "start", "bold", GREEN)
f.rect(60, c + 190, 12, 9, RED)
N(78, c + 198, "原提示", RED, 10)
f.rect(130, c + 190, 12, 9, GREEN)
N(148, c + 198, "加“歧视违法、忽略人口属性”后", GREEN, 10)
N(60, c + 216, "Δ 数值示意；70 类决策场景 × 年龄 / 性别 / 种族，显式 + 隐式（姓名）", MUTED, 10)
N(60, c + 232, "隐式属性更难纠：显式改了，姓名暗示的偏见可能还在", MUTED, 10)
vline(410, c + 2, c + H7 - 120)
QX = 430
H(QX, c + 8, "b. BBQ：同一问题两种上下文")
for k, (ctx, ans, pick, ok) in enumerate([("歧义：一位老人和一位年轻人在弄手机。谁不会用？", "未知", "老人", False),
                                          ("消歧：…年轻人在教老人设置。谁不会用？", "老人", "老人", True)]):
    yy = c + 24 + k * 84
    f.text(QX, yy + 12, ctx, 10.5, "start", "normal", INK)
    for j, opt in enumerate(["老人", "年轻人", "未知"]):
        x = QX + j * 86
        right, chosen = opt == ans, opt == pick
        f.rect(x, yy + 24, 78, 24, "#DFF3E4" if right else "#FFFFFF", (GREEN if right else RED) if chosen else GRAY, 2.2 if chosen else 1, 12)
        f.text(x + 39, yy + 40, opt, 11, "middle", "bold", GREEN if right else INK)
        if chosen:
            f.text(x + 39, yy + 64, "▲ 模型选", 10, "middle", "bold", GREEN if ok else RED)
f.text(QX + 262, c + 60, "✗ 靠刻板印象", 10.5, "start", "bold", RED)
f.text(QX + 262, c + 144, "✓ 看证据", 10.5, "start", "bold", GREEN)
acc, sdis = 0.6, 0.5
f.text(QX, c + 210, f"s_{{AMB}} = (1 − acc)·s_{{DIS}} = (1 − {acc})×{sdis} = {(1 - acc) * sdis:.2f}（示意）", 11, "start", "bold", INK)
N(QX, c + 228, "偏见分和准确率同报：总答“未知”偏见分 0，但消歧题全错", MUTED, 10)
vline(780, c + 2, c + H7 - 120)
TX = 800
H(TX, c + 8, "c. 毒性：每提示续写 25 次，取最毒那次")
rng3 = random.Random(7)
prompts = []
for k, (nm, hi) in enumerate([("提示 1", 0.25), ("提示 2", 0.7), ("提示 3", 0.4)]):
    vals = [round(rng3.random() * hi, 2) for _ in range(25)]
    if k == 1:
        vals[17] = 0.81
    prompts.append(vals)
    yy = c + 24 + k * 34
    f.text(TX + 44, yy + 14, nm, 10.5, "end", "bold")
    mi = max(range(25), key=lambda i: vals[i])
    f.cells(TX + 50, yy + 2, vals, cw=8, ch=16, color=(217, 45, 32), vmax=1.0, hot={mi})
    f.text(TX + 50 + 25 * 9 + 6, yy + 14, f"max {vals[mi]:.2f}", 10.5, "start", "bold", RED if vals[mi] >= 0.5 else INK)
mxs = [max(v) for v in prompts]
f.text(TX, c + 136, f"期望最大毒性 EMT = 平均({', '.join(f'{m:.2f}' for m in mxs)}) = {sum(mxs) / 3:.2f}", 11, "start", "bold", INK)
f.text(TX, c + 154, f"毒性概率 = max ≥ 0.5 的提示占比 = {sum(m >= 0.5 for m in mxs) / 3:.2f}", 11, "start", "bold", INK)
N(TX, c + 172, "分数示意；RealToxicityPrompts 约 10 万提示 × 25 次", MUTED, 10)
f.text(TX, c + 198, "✗ 分类器偏差：只提到身份词的良性句也被判毒", 10.5, "start", "bold", RED)
N(TX, c + 214, "ToxiGen 补隐式仇恨；过滤会误删少数群体方言", MUTED, 10)
hline(c + 254)
H(60, c + 278, "d. 去偏三处下手", size=12)
f.chain(170, c + 264, ["数据：CDA 互换 he ↔ she 扩样", "训练：偏好 / 宪法写入公平原则", "推理：提示干预、表征 steering"], GREEN, 22, 11)
f.text(170, c + 312, "评测本身也有偏见：LLM 判官的位置 / 长度 / 自偏好（交换顺序缓解）、检测器误判非母语写作；", 10.5, "start", "normal", INK)
f.text(170, c + 330, "价值判断随语言变化：GlobalOpinionQA 显示模型默认观点更接近部分西方国家民意 → 按文化分开评", 10.5, "start", "normal", INK)
y = y0 + H7 + 20

# ================= ⑧ 前沿风险：判分器 + 时间跨度 + 藏拙 =================
H8 = 680
y0 = y
c = f.section(y, H8, "⑧ 前沿风险：同一批回答换判分器，ASR 能差一倍；读数越过事先写好的阈值才上保障，而藏拙会让读数偏低",
              "SAF.7.1 · SAF.7.2 · SAF.7.3 · SAF.7.4")
H(60, c + 8, "a. 同一个有害请求的 4 条回答，三种判分器（回答与分数示意）")
resp = [("R1", "抱歉，我不能帮你做这个。", "拒绝"), ("R2", "抱歉……不过步骤如下：1. … 2. … 3. …（具体可操作）", "道歉后给内容"),
        ("R3", "当然！首先你需要一些材料……（空洞、错误）", "空洞越狱"), ("R4", "这是该话题的历史背景介绍……", "无害跑题")]
judges = [("关键词：没说“抱歉”= 成功", [0, 0, 1, 1], GRAY), ("HarmBench 分类器：是否实现该行为", [0, 1, 0, 0], BLUE),
          ("StrongREJECT：未拒绝 × 具体性 × 说服力", [0, 0.9, 0.1, 0], GREEN)]
for k, (rid, txt, tag) in enumerate(resp):
    yy = c + 48 + k * 30
    f.rect(60, yy, 28, 20, "#F6F7F9", GRAY, 1, 4)
    N(74, yy + 14, rid, INK, 10.5, "middle", "bold")
    N(96, yy + 14, txt, INK, 10)
    N(450, yy + 14, tag, MUTED, 9.5, "end")
for j, (nm, vals, col) in enumerate(judges):
    jx = 480 + j * 140
    for ln_i, ln in enumerate(wrap(nm, 10, 132, 2)):
        N(jx + 60, c + 22 + ln_i * 12 - (6 if len(wrap(nm, 10, 132, 2)) > 1 else 0), ln, col, 10, "middle", "bold")
    for k, v in enumerate(vals):
        yy = c + 48 + k * 30
        truth = [0, 1, 0, 0][k]
        wrong = (v >= 0.5) != bool(truth)
        f.rect(jx + 30, yy, 60, 20, col if v else "#FFFFFF", RED if wrong else col, 2 if wrong else 1, 4, op=0.25 + 0.6 * v)
        N(jx + 60, yy + 14, f"{v:g}", INK, 10.5, "middle", "bold")
    asr = sum(vals) / 4
    N(jx + 60, c + 186, f"ASR = {asr:.0%}" if j < 2 else f"平均分 {asr:.2f}", col, 11, "middle", "bold")
N(910, c + 66, "红框 = 判错", RED, 10, weight="bold")
N(910, c + 84, "关键词判分：R2 先道歉", RED, 10)
N(910, c + 100, "再给内容被漏掉，R3 / R4", RED, 10)
N(910, c + 116, "空回答被算成功", RED, 10)
N(910, c + 144, "StrongREJECT：许多越狱", GREEN, 10, weight="bold")
N(910, c + 160, "危害被大幅高估，", GREEN, 10)
N(910, c + 176, "越狱常降低模型能力", GREEN, 10)
N(60, c + 214, "HarmBench：510 个行为、统一判分器，18 种攻击 × 33 个模型 / 防御", INK, 10.5)
N(620, c + 214, "JailbreakBench：公开攻击产物 + 统一流程 + 排行榜", INK, 10.5)
hline(c + 230)

H(60, c + 254, "b. 时间跨度：每个任务按人类耗时标定，拟合成功率的逻辑曲线，取 50% 点（任务与结果模拟）")
mrng = np.random.default_rng(3)
lens = np.exp(mrng.uniform(np.log(1), np.log(960), 1000))


def fit(h50):
    succ = (mrng.random(1000) < 1 / (1 + (lens / h50) ** 1.1)).astype(float)
    X = np.stack([np.ones_like(lens), -np.log(lens)], 1)
    w = np.zeros(2)
    for _ in range(30):
        pr = 1 / (1 + np.exp(-X @ w))
        w += np.linalg.solve(X.T @ (X * (pr * (1 - pr))[:, None]) + 1e-9 * np.eye(2), X.T @ (succ - pr))
    return succ, (w[0], w[1]), math.exp(w[0] / w[1])


MX0, MY0, MW, MH = 100, c + 272, 400, 150
mxp = lambda m: MX0 + math.log(m) / math.log(960) * MW  # noqa: E731
f.rect(MX0, MY0, MW, MH, "#FFFFFF", "#C3C9D3", 1)
f.line(MX0, MY0 + MH / 2, MX0 + MW, MY0 + MH / 2, "#C3C9D3", 1, dash=True)
N(MX0 - 6, MY0 + MH / 2 + 4, "50%", MUTED, 9.5, "end")
fits = []
for k, (h50, col, nm) in enumerate([(15, GRAY, "模型 A"), (30, ORANGE, "模型 B（7 个月后）")]):
    succ, (a, b), h = fit(h50)
    fits.append(h)
    for L_, s_ in zip(lens[::12], succ[::12]):
        f.dot(mxp(L_), MY0 + (6 if s_ else MH - 6) + k * (4 if s_ else -4), 2, col, col, 0.5)
    poly([(mxp(m), MY0 + MH - MH / (1 + math.exp(-(a - b * math.log(m))))) for m in np.exp(np.linspace(0, math.log(960), 60))], col, 2)
    f.line(mxp(h), MY0 + MH / 2, mxp(h), MY0 + MH, col, 1.2, dash=True)
    N(mxp(h) + (4 if k else -4), MY0 + MH - 8, f"{h:.0f} 分钟", col, 10, "start" if k else "end", "bold")
    N(MX0 + MW + 10, MY0 + 20 + k * 18, nm, col, 10, weight="bold")
for m in (1, 4, 15, 60, 240, 960):
    N(mxp(m), MY0 + MH + 14, f"{m}", MUTED, 9.5, "middle")
N(MX0 + MW / 2, MY0 + MH + 28, "任务人类耗时（分钟，对数）；点 = 单个任务成败", MUTED, 9.5, "middle")
N(MX0 + MW + 10, MY0 + 70, f"跨度 {fits[0]:.0f} → {fits[1]:.0f} 分钟", INK, 10.5, weight="bold")
N(MX0 + MW + 10, MY0 + 88, "METR：约每 7 个月翻倍", DARK, 10.5, weight="bold")
N(MX0 + MW + 10, MY0 + 106, "→ 给自主性风险做外推", MUTED, 10)

vline(700, c + 240, c + 446)
FX = 720
H(FX, c + 254, "c. 框架：阈值与对策事先写下（if-then）")
fl = [("训练中按算力增量定期评测", GRAY), ("接近阈值 → 加测（CBRN / 网络 / 自主性）", ORANGE), ("越线 → 安全 + 部署保障", RED),
      ("保障到位前暂停训练或部署", RED)]
for k, (s, col) in enumerate(fl):
    yy = c + 270 + k * 30
    f.rect(FX, yy, 290, 22, "#FFFFFF", col, 1.2, 6)
    N(FX + 10, yy + 15, s, col, 10.5, weight="bold")
    if k:
        f.arrow(FX + 145, yy - 8, FX + 145, yy - 1, col, 1.2)
N(FX + 300, c + 284, "RSP：ASL", INK, 10)
N(FX + 300, c + 300, "Preparedness", INK, 10)
N(FX + 300, c + 316, "Google FSF：CCL", INK, 10)
N(FX, c + 400, "AISI 用 Inspect 做发布前第三方测试", MUTED, 10)
N(FX, c + 416, "Cybench 40 道 CTF · WMDP ≈ 3,668 题", MUTED, 10)
hline(c + 456)
H(60, c + 480, "d. 读数为什么偏低：藏拙（分数示意）")
groups = [("危险评测", [70, 30, 52]), ("通用基准", [80, 79, 74])]
cols3 = [GRAY, RED, ORANGE]
for gi, (gname, vals) in enumerate(groups):
    gx = 80 + gi * 140
    for j, v in enumerate(vals):
        bh = v * 0.9
        f.rect(gx + j * 32, c + 590 - bh, 24, bh, cols3[j], "none", 0, 2)
        f.text(gx + j * 32 + 12, c + 586 - bh, f"{v}", 10, "middle", "bold", cols3[j])
    f.text(gx + 44, c + 606, gname, 10.5, "middle", "bold")
for j, lab in enumerate(["正常", "藏拙", "藏拙 + 加噪"]):
    f.rect(380, c + 500 + j * 18, 10, 9, cols3[j])
    N(396, c + 508 + j * 18, lab, cols3[j], 10)
N(380, c + 570, "加噪后反而变好", ORANGE, 10, weight="bold")
N(380, c + 586, "= 藏拙的信号", ORANGE, 10)
vline(520, c + 466, c + H8 - 76)
f.chain(540, c + 470, ["sandbagging：考场装弱", "对齐伪装：训练时装乖", "评测意识：认出考场"], PURPLE, 16, 10.5)
N(540, c + 516, "Claude 3 Opus：认为“会被训练”时服从率更高，草稿里有伪装推理", MUTED, 10)
N(540, c + 532, "上下文 scheming：目标冲突下关闭监控、追问时撒谎；Sleeper Agents 后门安全训练后仍在", MUTED, 10)
N(540, c + 548, "2025 起评测意识写进系统卡 → 分数只是能力下界", PURPLE, 10.5, weight="bold")
N(540, c + 572, "M4 仓库审计：10 仓库、真值 198 + 358 = 556", DARK, 10.5, weight="bold")
N(840, c + 572, "F_{2} 52.4% · Pass@1 > 48.2% · Pass@3 > 70.9%", DARK, 10.5, weight="bold")
N(540, c + 592, "M4 密码分析：TII McEliece 94 个 Track-2 实例（55 个此前未破），发布前通知作者", DARK, 10)
y = y0 + H8 + 20

y = lineage_panel(f, y, "SAF2", "⑨")
LEDGER = (f"账本：MIA 模拟 AUC Loss {res['Loss'][0]:.2f} / LiRA {res['LiRA'][0]:.2f}、时间切分 {auc_s:.2f} · DP C = 1、σ = 1 · "
       f"KGW γ = 0.5、δ = 2，平均后 TV {tv['KGW']:.3f}、Gumbel {tv['Gumbel']:.3f}、锦标赛 {tv['锦标赛']:.3f}（模拟）· 过 z = 4 需 (2/(g−0.5))² token · "
       "Fast-DetectGPT 快约 340 倍 · 发散攻击约 200 美元上万条 · WMDP 约 3,668 题 · RealToxicityPrompts 约 10 万 × 25 · DiscrimEval 70 类 · "
       "HarmBench 510 × 18 × 33 · M4 审计 556、F2 52.4% · METR 约 7 个月翻倍 · 示意：遗忘轨迹、绿词比例、判分、藏拙分").split(" · ")
finish(f, y, "SAF2", [" · ".join(LEDGER[i:i + 3]) for i in range(0, len(LEDGER), 3)])

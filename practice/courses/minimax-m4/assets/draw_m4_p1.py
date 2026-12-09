"""P1 RL 目标、推理力度与奖励塑形（第 18、19 课）。
数字来自 spec/points.json（RL-02/06/07/08/09/10/13/16）与课文算例；本课超参（c=1.28、k0=0.5、λ=2、C_{max}=0.6…）原文未给，图里标“本课取值”。"""
import math
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

W = 1200
C_CAP, EPS, EPS_HI = 1.28, 0.2, 0.28
f = Fig(W, 3600, "M4 的 RL：CISPO 只裁权重不裁梯度，力度档位靠子组内的 token+turn 惩罚来学",
        "例子：同一道题按 5 档力度各采几条回答；反思词 “Wait” 在 rollout 里 π_{roll} = 0.02，更新一次后 π_{θ} = 0.03")


def w_ppo(r, hi):
    return r if r <= hi else 0.0


def w_cispo(r):
    return min(r, C_CAP)


def dash_last():
    f.out[-1] = f.out[-1].replace("/>", ' stroke-dasharray="6 4"/>')


# ---------------- ① 怎么做 ----------------
Y = 96
y = f.section(Y, 660, "① 同一个 “Wait” token（r = 1.5，A = +1）：PPO 的梯度被清零，CISPO 只把权重截到 c，梯度还在", "RL-02")
f.box(60, y + 40, 150, 120, "gray", 8)
f.text(135, y + 64, "rollout 引擎", 12.5, "middle", "bold")
f.text(135, y + 84, "π_{roll}（FP4 推理）", 11, "middle", color=MUTED)
f.text(135, y + 106, "采样 y，记下概率", 10.5, "middle", color=MUTED)
f.text(135, y + 142, "✗ 不求导", 11, "middle", "bold", RED)
f.box(60, y + 200, 150, 120, "idx", 8)
f.text(135, y + 224, "训练中的策略", 12.5, "middle", "bold")
f.text(135, y + 244, "π_{θ}（可训练）", 11, "middle", color=MUTED)
f.text(135, y + 266, "同一 token 再算一次", 10.5, "middle", color=MUTED)
f.text(135, y + 302, "✓ 求梯度", 11, "middle", "bold", GREEN)
f.rect(250, y + 84, 82, 30, "#fff", "#8A94A6", 1.2, 15)
f.text(291, y + 104, "0.02", 13, "middle", "bold")
f.rect(250, y + 244, 82, 30, "#fff", GREEN, 1.2, 15)
f.text(291, y + 264, "0.03", 13, "middle", "bold", GREEN)
f.arrow(210, y + 99, 248, y + 99)
f.arrow(210, y + 259, 248, y + 259)
f.dot(400, y + 180, 26, "#FFF7ED", ORANGE, 1.6)
f.text(400, y + 176, "r", 13, "middle", "bold")
f.text(400, y + 194, "= 1.5", 11, "middle", "bold", DARK)
f.arrow(332, y + 104, 378, y + 166)
f.arrow(332, y + 254, 378, y + 194)
f.text(230, y + 352, "r = π_{θ} / π_{roll}：低概率词涨 1 个点就 1.5×", 10.5, "start", color=MUTED)

LANE_P, LANE_C = y + 70, y + 290
f.text(470, LANE_P - 40, "PPO / GRPO（ε = 0.2）", 13, "start", "bold", RED)
f.arrow(426, y + 170, 470, LANE_P + 14)
f.rect(474, LANE_P - 4, 150, 36, "#fff", RED, 1.2, 6)
f.text(549, LANE_P + 19, "clip(r, 0.8, 1.2) = 1.2", 11, "middle", "bold")
f.arrow(624, LANE_P + 14, 660, LANE_P + 14)
f.rect(664, LANE_P - 4, 200, 36, "#fff", RED, 1.2, 6)
f.text(764, LANE_P + 19, "min(1.5·A, 1.2·A) = 1.2", 11, "middle", "bold")
f.text(764, LANE_P + 52, "min 选中了与 θ 无关的常数项", 10.5, "middle", color=MUTED)
f.arrow(864, LANE_P + 14, 900, LANE_P + 14)
f.rect(904, LANE_P - 4, 220, 36, "#FEE2E2", RED, 1.6, 6)
f.text(1014, LANE_P + 19, "∇ = 0：这个 token 学不到", 12, "middle", "bold", RED)
f.text(1014, LANE_P + 52, "后续 minibatch 再也学不到“回头检查”", 10.5, "middle", color=RED)

f.text(470, LANE_C - 40, "CISPO（M4，c = 1.28 本课取值）", 13, "start", "bold", GREEN)
f.arrow(426, y + 190, 470, LANE_C + 14)
f.rect(474, LANE_C - 4, 150, 36, "#fff", GREEN, 1.2, 6)
f.text(549, LANE_C + 19, "min(r, c) = 1.28", 11, "middle", "bold")
f.arrow(624, LANE_C + 14, 660, LANE_C + 14)
f.rect(664, LANE_C - 4, 90, 36, "#fff", RED, 1.4, 6)
f.text(709, LANE_C + 19, "sg[ · ]", 12, "middle", "bold", RED)
f.text(709, LANE_C + 52, "权重不求导", 10.5, "middle", color=RED)
f.arrow(754, LANE_C + 14, 790, LANE_C + 14)
f.rect(794, LANE_C - 4, 120, 36, "#fff", GREEN, 1.2, 6)
f.text(854, LANE_C + 19, "× A × log π_{θ}", 11, "middle", "bold")
f.arrow(914, LANE_C + 14, 950, LANE_C + 14)
f.rect(954, LANE_C - 4, 170, 36, "#DFF3E4", GREEN, 1.6, 6)
f.text(1039, LANE_C + 19, "∇ = 1.28·A·∇log π_{θ}", 11.5, "middle", "bold", GREEN)
gy = LANE_C + 76
f.path(f"M1039 {LANE_C + 32} V {gy} H 135 V {y + 322}", GREEN, 1.6)
dash_last()
f.text(600, gy + 18, "反向：梯度只经 log π_{θ} 回到策略；r 被 sg 截断，大失配 token 不会被 log π·∇r 放大", 11, "middle", "bold", GREEN)
f.line(540, y + 168, 1120, y + 168, "#D5DAE1", 1, dash=True)
f.text(830, y + 188, "r ≤ c 时两者梯度完全相同（都是 r·A）；只在越界后不同", 11.5, "middle", "bold", DARK)

ty = y + 420
f.line(50, ty - 14, 1150, ty - 14, "#D5DAE1", 1, dash=True)
f.text(50, ty + 4, "数值例子：4 个 A = +1 的 token，每单位 A 的梯度权重（红框 = 被清零）", 12.5, "start", "bold")
toks = [("Wait", 0.02, 0.03), ("However", 0.05, 0.08), ("the", 0.6, 0.66), ("=", 0.9, 0.88)]
rs = [b / a for _, a, b in toks]
heads = [("π_{roll}→π_{θ}", None), ("r", None), ("PPO/GRPO 1.2", lambda r: w_ppo(r, 1 + EPS)),
         ("DAPO 1.28", lambda r: w_ppo(r, 1 + EPS_HI)), ("CISPO c=1.28", w_cispo)]
cx0, cw_, rh = 170, 110, 26
for j, (h, _) in enumerate(heads):
    f.text(cx0 + j * cw_ + cw_ / 2, ty + 30, h, 11, "middle", "bold")
for i, ((tk, a, b), r) in enumerate(zip(toks, rs)):
    yy = ty + 40 + i * (rh + 4)
    f.text(cx0 - 12, yy + 18, f"“{tk}”", 12, "end", "bold")
    f.rect(cx0 + 4, yy, cw_ - 8, rh, "#F6F7F9", "#C3C9D3", 0.8, 3)
    f.text(cx0 + cw_ / 2, yy + 18, f"{a:g} → {b:g}", 11, "middle")
    f.rect(cx0 + cw_ + 4, yy, cw_ - 8, rh, "#FFF7ED", ORANGE, 0.8, 3)
    f.text(cx0 + cw_ * 1.5, yy + 18, f"{r:.2f}", 11, "middle", "bold")
    for j in (2, 3, 4):
        v = heads[j][1](r)
        zero = v == 0
        col = "#FEE2E2" if zero else ("#DFF3E4" if j == 4 else "#DCEBFA")
        f.rect(cx0 + j * cw_ + 4, yy, cw_ - 8, rh, col, RED if zero else "#9AA3B2", 1.6 if zero else 0.6, 3)
        f.text(cx0 + j * cw_ + cw_ / 2, yy + 18, f"{v:.2f}", 11.5, "middle", "bold", RED if zero else "#1F2937")
NX = 760
f.text(NX, ty + 30, "归一化：同组两条都答对，50 与 450 token", 11.5, "start", "bold")
for k, (name, short_w, long_w, share) in enumerate([("GRPO 按条平均", 1 / 100, 1 / 900, 0.5), ("DAPO/CISPO 按总 token", 1 / 500, 1 / 500, 0.9)]):
    yy = ty + 46 + k * 56
    f.text(NX, yy + 10, name, 11, "start", "bold", RED if k == 0 else GREEN)
    f.rect(NX, yy + 16, 36, 20, "#8FB9E3", "none", 0, 2)
    f.rect(NX + 40, yy + 16, 324, 20, "#3F86CC" if k else "#C3D8EE", "none", 0, 2)
    f.text(NX + 18, yy + 30, f"{short_w:.4f}".rstrip("0"), 9, "middle", "bold", "#fff", halo=False)
    f.text(NX + 202, yy + 30, f"每 token {long_w:.4f}，长回答占 {share:.0%}", 10.5, "middle", "bold", "#1F2937" if k == 0 else "#fff", halo=k == 0)
f.text(NX, ty + 166, "按 token 等权：长轨迹里每个 token 都算数", 10.5, color=MUTED)

# ---------------- ② 损失家族 ----------------
Y = Y + 660 + 20
y = f.section(Y, 480, "② 损失家族：每一代只改一项，CISPO 改的是“越界后怎么处理”", "RL-02")
fam = [("REINFORCE", "1992", "R · log π", "回报加权", "方差大、须在策略", "#8A94A6"),
       ("PPO", "2017", "min(rA, clip(r)A)", "+ 比值 r、裁剪、GAE", "越界 token 梯度 = 0", RED),
       ("GRPO", "2024", "A = (R − 均值)/std", "去 critic，组内比", "按条平均，长回答被摊薄", ORANGE),
       ("DAPO", "2025", "clip 0.2 / 0.28", "非对称上界 + token 级", "仍清零，只是界放宽", ORANGE),
       ("CISPO", "M1 2025 · M4 采用", "sg(min(r,c))·A·log π", "裁权重、不裁梯度", "单侧上界，无下界", GREEN),
       ("GSPO", "2025 · 课 18 对照", "序列级比值 s_{i}", "整条一个比值", "粒度粗，非 M4 所用", PURPLE)]
CW = 180
for k, (name, yr, form, chg, cost, col) in enumerate(fam):
    x = 48 + k * (CW + 4)
    m4 = name == "CISPO"
    f.rect(x, y, CW, 130, "#FFF7ED" if m4 else "#fff", col, 2 if m4 else 1.2, 8)
    f.text(x + CW / 2, y + 22, name, 14, "middle", "bold", col)
    f.text(x + CW / 2, y + 40, yr, 10, "middle", color=MUTED)
    f.text(x + CW / 2, y + 66, form, 11, "middle", "bold")
    f.rect(x + 10, y + 78, CW - 20, 22, col, "none", 0, 11)
    f.text(x + CW / 2, y + 93, chg, 10.5, "middle", "bold", "#fff", halo=False)
    f.text(x + CW / 2, y + 120, cost, 10, "middle", color=RED if "0" in cost or "清零" in cost else MUTED)
    if k < 5:
        f.arrow(x + CW - 2, y + 66, x + CW + 6, y + 66, "#9AA3B2", 1.2)

px, py, pw, ph = 100, y + 176, 520, 220
f.text(60, y + 160, "越界之后：A > 0 时每单位 A 的梯度权重随 r 怎么变", 12.5, "start", "bold")
f.rect(px, py, pw, ph, "#fff", "#D5DAE1", 1)


def X(r):
    return px + pw * r / 2.5


def Yv(v):
    return py + ph - 14 - (ph - 28) * v / 2.0


for rr in (0.5, 1.0, 1.5, 2.0):
    f.line(X(rr), py, X(rr), py + ph, "#F0F2F5", 1)
    f.text(X(rr), py + ph + 14, f"{rr:g}", 10, "middle", color=MUTED)
f.text(X(2.12), py + ph + 14, "r = π_{θ}/π_{roll}", 10.5, "start", color=MUTED)
for vv in (0.5, 1.0, 1.5):
    f.text(px - 6, Yv(vv) + 4, f"{vv:g}", 10, "end", color=MUTED)
import random
rng = random.Random(3)
hist = [0] * 25
for _ in range(4000):
    r = math.exp(rng.gauss(0.02, 0.12)) if rng.random() < 0.9 else math.exp(rng.gauss(0.25, 0.35))
    i = int(r / 0.1)
    if i < 25:
        hist[i] += 1
for i, hc in enumerate(hist):
    hh = (ph - 30) * hc / max(hist) * 0.85
    f.rect(X(i * 0.1) + 1, py + ph - 14 - hh, pw / 25 - 2, hh, "#EEF0F3", "none")
f.text(X(1.0) + 8, py + 24, "灰柱：本批 token 的 r 分布（示意）", 10, "start", color=MUTED)
f.path(f"M{X(0)} {Yv(0)} L{X(1.2)} {Yv(1.2)} L{X(1.2)} {Yv(0) - 2} L{X(2.5)} {Yv(0) - 2}", RED, 2)
f.path(f"M{X(1.2)} {Yv(1.2)} L{X(1.28)} {Yv(1.28)} L{X(1.28)} {Yv(0) + 1} L{X(2.5)} {Yv(0) + 1}", ORANGE, 1.6)
dash_last()
f.path(f"M{X(1.28)} {Yv(1.28)} L{X(2.5)} {Yv(1.28)}", GREEN, 2.4)
f.dot(X(1.5), Yv(1.28), 5, GREEN, GREEN)
f.dot(X(1.5), Yv(0) - 2, 5, RED, RED)
f.text(X(1.5) + 8, Yv(1.28) - 8, "Wait：CISPO 1.28", 10.5, "start", "bold", GREEN)
f.text(X(1.5) + 8, Yv(0) - 10, "Wait：PPO 0", 10.5, "start", "bold", RED)
f.text(X(0.55), Yv(0.75) - 8, "r ≤ 1.2：三者重合", 10.5, "middle", "bold", DARK)
f.text(X(2.45), Yv(1.28) - 8, "CISPO 停在 c", 10.5, "end", "bold", GREEN)
f.text(X(2.45), Yv(0) - 10, "PPO / DAPO 掉到 0", 10.5, "end", "bold", RED)

rx = 680
f.text(rx, y + 160, "一批里被清零的是谁（第 18 课小算例，估算）", 12.5, "start", "bold")
f.stacked(rx, y + 176, 440, 26, [(15200, "#8FB9E3", "高概率 token 1.52 万"), (3800, ORANGE, "")], show_pct=False)
f.text(rx + 440, y + 216, "橙：π_{roll} < 0.1 的 3,800 个", 10.5, "end", "bold", ORANGE)
f.text(rx, y + 236, "128 条 × 平均 150 token ≈ 1.9 万个回答 token", 10.5, color=MUTED)
f.text(rx, y + 252, "第 8 次更新时低概率 token 里 5% 的 r > 1.2，其中 A > 0 的一半：", 11)
cells = [1] * 95
for i in range(95):
    r_, c_ = divmod(i, 19)
    f.rect(rx + c_ * 14, y + 266 + r_ * 14, 12, 12, "#FCA5A5", RED, 0.6)
f.text(rx + 19 * 14 + 10, y + 290, "≈ 95 个 token", 12, "start", "bold", RED)
f.text(rx + 19 * 14 + 10, y + 310, "PPO：梯度 0", 11, "start", "bold", RED)
f.text(rx + 19 * 14 + 10, y + 330, "CISPO：权重 1.28", 11, "start", "bold", GREEN)
f.text(rx, y + 356, "数量不多，但正是 “Wait / However / Recheck” 这类分叉点", 10.5, color=MUTED)
f.text(rx, y + 374, "M4 的 rollout 极贵、一批复用多次、FP4 推理 → 离策略更强 → 差别更大", 10.5, "start", "bold", DARK)

# ---------------- ③ 力度子组 ----------------
Y = Y + 480 + 20
y = f.section(Y, 400, "③ 力度子组：同一题、同一档的回答才互相比；档位越高 k(b) 越小，max 档每 token 代价只有 low 档的 13.5%", "RL-06 · RL-07")
f.text(60, y + 4, "同一题 low 档两条 R̃ = {0.55, 0.40}、max 档两条 {0.95, 0.90}：优势怎么算", 12.5, "start", "bold")
low, mx = [0.55, 0.40], [0.95, 0.90]


def adv(vals):
    m, s = st.mean(vals), st.stdev(vals)
    return [(v - m) / s for v in vals]


a_sub = adv(low) + adv(mx)
a_x = adv(low + mx)
vals = low + mx
names = ["low ①", "low ②", "max ①", "max ②"]
for row, (title, A, col) in enumerate([("按 (x, b) 分子组（M4）", a_sub, GREEN), ("按 x 混成一组", a_x, RED)]):
    yy = y + 30 + row * 150
    f.text(60, yy + 14, title, 12, "start", "bold", col)
    zx = 300
    f.line(zx, yy + 24, zx, yy + 128, "#9AA3B2", 1)
    f.text(zx, yy + 140, "优势 0", 9.5, "middle", color=MUTED)
    for i, (nm, a) in enumerate(zip(names, A)):
        by = yy + 28 + i * 24
        f.text(170, by + 13, f"{nm}  R̃={vals[i]:.2f}", 10.5, "end", "bold" if i == 1 else "normal")
        wbar = a * 70
        f.rect(min(zx, zx + wbar), by + 2, abs(wbar), 16, GREEN if a > 0 else RED, "none", 0, 2)
        f.text(zx + wbar + (6 if a > 0 else -6), by + 14, f"{a:+.2f}", 10, "start" if a > 0 else "end", "bold")
    if row == 0:
        f.text(430, yy + 66, "low 里更好的那条拿正优势", 10.5, "start", "bold", GREEN)
    else:
        f.text(430, yy + 66, "low 两条都是负：学成“low 本身就差”", 10.5, "start", "bold", RED)

kx, ky, kw, kh = 760, y + 30, 360, 200
f.text(kx - 40, y + 4, "k(b) = k_{0}·exp(−(b − b_{min})/τ)，τ = λΔb", 12.5, "start", "bold")
f.rect(kx, ky, kw, kh, "#fff", "#D5DAE1", 1)


def KX(b):
    return kx + 20 + (kw - 40) * b / 4


def KY(v):
    return ky + kh - 16 - (kh - 32) * v / 0.5


for lam, col, wdt in ((0.5, "#C3C9D3", 1.2), (8.0, "#C3C9D3", 1.2), (2.0, BLUE, 2.2)):
    pts = " ".join(f"{KX(b / 10):.1f},{KY(0.5 * math.exp(-(b / 10) / lam)):.1f}" for b in range(41))
    f.out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{wdt}"/>')
for b, lab in enumerate(["low", "medium", "high", "xhigh", "max"]):
    v = 0.5 * math.exp(-b / 2)
    f.dot(KX(b), KY(v), 4.5, BLUE, BLUE)
    f.text(KX(b) + (8 if b < 4 else -8), KY(v) - 8, f"{v:.3f}", 10, "start" if b < 4 else "end", "bold", BLUE)
    f.text(KX(b), ky + kh + 14, lab, 10, "middle", color=MUTED)
f.text(KX(4) - 4, KY(0.5 * math.exp(-4 / 8)) - 6, "λ = 8：各档接近", 10, "end", color=MUTED)
f.text(KX(1.1), KY(0.02) - 4, "λ = 0.5：高档几乎不罚", 10, "start", color=MUTED)
f.text(kx, ky + kh + 34, "本课取值 k_{0} = 0.5、λ = 2、Δb = 1（原文未给）", 10.5, color=MUTED)
f.text(kx, ky + kh + 52, "换档位集合要随 Δb 调 τ，λ 才有一致含义", 10.5, "start", "bold", DARK)

# ---------------- ④ token + turn 惩罚 ----------------
Y = Y + 400 + 20
y = f.section(Y, 520, "④ token + turn 一起罚、减子组内低分位基线：碎片化执行不再占便宜，长尾也不再饱和", "RL-08 · RL-09")
fx = 60
parts = [("r^{eff} = −min(", "#1F2937", None), ("C_{max}", RED, "扣分上限"), (", ", "#1F2937", None), ("k(b)", BLUE, "力度系数"),
         ("·(", "#1F2937", None), ("[ℓ − q^{ℓ}]_{+}/L", ORANGE, "超出组内分位的 token"), (" + ", "#1F2937", None),
         ("γ[n − q^{n}]_{+}/N", PURPLE, "超出分位的轮数（M4 新增）"), ("))", "#1F2937", None)]
from figkit import text_width  # noqa: E402
x = fx
for s, col, note in parts:
    wdt = text_width(s, 17)
    if note:
        f.rect(x - 3, y - 6, wdt + 6, 30, "#fff", col, 1.4, 5)
        f.text(x + wdt / 2, y + 44, note, 10.5, "middle", "bold", col)
    f.text(x, y + 15, s, 17, "start", "bold", col)
    x += wdt + 8

ay = y + 80
f.text(60, ay, "同一道题、两条都答对（max 档 k = 0.068，L = 120，N = 4，γ = 1）", 12.5, "start", "bold")
trajs = [("A 碎片：6 轮 × 30 token", 6, 30, ORANGE), ("B 批量：3 轮 × 70 token", 3, 70, BLUE)]
for i, (nm, n, per, col) in enumerate(trajs):
    yy = ay + 18 + i * 46
    f.text(60, yy + 15, nm, 11.5, "start", "bold")
    xx = 240
    for t in range(n):
        f.rect(xx, yy + 2, per * 1.2, 18, col, "none", 0, 3)
        xx += per * 1.2 + 4
        f.rect(xx, yy + 4, 8, 14, "#9AA3B2", "none", 0, 2)
        xx += 12
    f.text(xx + 4, yy + 15, f"{n * per} token", 10.5, "start", color=MUTED)
f.text(240, ay + 114, "彩条 = 一轮生成，灰块 = 一次工具执行（每轮多一次 prefill）", 10, color=MUTED)
k_max = 0.068
pen = {"只罚 token": [k_max * 180 / 120, k_max * 210 / 120], "token + turn": [k_max * (180 / 120 + 6 / 4), k_max * (210 / 120 + 3 / 4)]}
bx = 680
f.text(bx, ay, "扣分（越短越好）", 12, "start", "bold")
for g, (name, (pa, pb)) in enumerate(pen.items()):
    yy = ay + 14 + g * 70
    f.text(bx + 100, yy + 22, name, 11.5, "end", "bold")
    for j, (v, col, lab) in enumerate([(pa, ORANGE, "A"), (pb, BLUE, "B")]):
        f.rect(bx + 110, yy + j * 20, v * 1300, 16, col, "none", 0, 2)
        f.text(bx + 114 + v * 1300, yy + j * 20 + 13, f"{lab} {v:.3f}", 10.5, "start", "bold", col)
    win = "A" if pa < pb else "B"
    f.verdict(bx + 110, yy + 60, win == "B", f"{win} 罚得轻" + ("：奖励碎片化" if win == "A" else "：一次想清楚"), 11)

ry = ay + 172
f.text(60, ry, "论文图 16（从同一 checkpoint 出发，方向）：", 12.5, "start", "bold")
metrics = [("轮数", 1.0, 0.45, "骤降"), ("每轮 token", 1.0, 1.6, "上升"), ("总 token", 1.0, 0.8, "−约 20%"), ("pass 率", 1.0, 1.1, "各档更高")]
for i, (nm, a, b, note) in enumerate(metrics):
    x0 = 60 + i * 150
    f.text(x0 + 50, ry + 120, nm, 11, "middle", "bold")
    f.rect(x0 + 18, ry + 104 - 50 * a, 26, 50 * a, "#C3C9D3", "none", 0, 2)
    f.rect(x0 + 56, ry + 104 - 50 * b, 26, 50 * b, GREEN, "none", 0, 2)
    f.text(x0 + 69, ry + 104 - 50 * b - 6, note, 10.5, "middle", "bold", GREEN if nm != "轮数" else GREEN)
f.text(60, ry + 140, "灰 = 只罚 token，绿 = token + turn；柱高为示意，只有 −约 20% 与 “约 80% 长度” 是原文数字", 10, color=MUTED)

qx = 680
f.text(qx, ry, "分位基线：子组 ℓ = {100, 140, 300, 900}，ρ = 0.25 → q = 130", 12, "start", "bold")
gx0, gy0, gw, gh = qx + 20, ry + 14, 420, 130


def GX(l):
    return gx0 + gw * l / 1000


def GY(v):
    return gy0 + gh - gh * v / 0.7


k_h = 0.184
f.rect(gx0, gy0, gw, gh, "#fff", "#D5DAE1", 1)
f.line(gx0, GY(0.6), gx0 + gw, GY(0.6), RED, 1, dash=True)
f.text(gx0 + gw - 4, GY(0.6) - 4, "C_{max} = 0.6", 10, "end", "bold", RED)
for base, col, lab in ((0, "#9AA3B2", "绝对：ℓ ≥ 391 全撞上限"), (130, GREEN, "分位：门槛推迟到 ℓ = 521")):
    pts = " ".join(f"{GX(l):.1f},{GY(min(0.6, k_h * max(0, l - base) / 120)):.1f}" for l in range(0, 1001, 10))
    f.out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2"/>')
for l in (100, 140, 300, 900):
    for base, col in ((0, "#9AA3B2"), (130, GREEN)):
        v = min(0.6, k_h * max(0, l - base) / 120)
        f.dot(GX(l), GY(v), 4, col, col)
    f.text(GX(l), gy0 + gh + 14, str(l), 9.5, "middle", color=MUTED)
f.text(GX(300) + 6, GY(min(0.6, k_h * 300 / 120)) - 6, "0.46", 10, "start", "bold", MUTED)
f.text(GX(300) + 6, GY(k_h * 170 / 120) + 14, "0.26", 10, "start", "bold", GREEN)
f.text(gx0 + 4, gy0 + 14, "high 档 k = 0.184 的扣分随 ℓ", 10, "start", color=MUTED)
f.text(qx, gy0 + gh + 34, "灰 绝对：ℓ ≥ 391 全撞上限，300 与 900 一样", 10.5, "start", "bold", MUTED)
f.text(qx, gy0 + gh + 52, "绿 分位：门槛推迟到 ℓ = 521，上尾内部仍有差异", 10.5, "start", "bold", GREEN)

# ---------------- ⑤ 排序保持 ----------------
Y = Y + 520 + 20
y = f.section(Y, 320, "⑤ C_{max} < 1：成功轨迹 R = 1 再怎么扣也 > 0，失败轨迹 ≤ 0，效率惩罚只在类内排序", "RL-10")


def band(yy, cmax, label, ok):
    lo, hi = -1.3, 1.1
    x0, w = 220, 860

    def P(v):
        return x0 + w * (v - lo) / (hi - lo)
    f.text(200, yy + 4, label, 12.5, "end", "bold", GREEN if ok else RED)
    f.line(x0, yy, x0 + w, yy, "#8A94A6", 1)
    for t in [-1.2, -0.8, -0.4, 0, 0.4, 0.8, 1.0]:
        f.line(P(t), yy - 4, P(t), yy + 4, "#8A94A6", 1)
        f.text(P(t), yy + 18, f"{t:g}", 9.5, "middle", color=MUTED)
    f.rect(P(1 - cmax), yy - 22, P(1) - P(1 - cmax), 12, "#B7E1C2", GREEN, 1, 3)
    f.text(P(1) + 6, yy - 12, f"成功 [{1 - cmax:g}, 1]", 10.5, "start", "bold", GREEN)
    f.rect(P(-cmax), yy - 38, P(0) - P(-cmax), 12, "#FCA5A5", RED, 1, 3)
    f.text(P(-cmax) - 6, yy - 28, f"失败 [−{cmax:g}, 0]", 10.5, "end", "bold", RED)
    return P


P = band(y + 60, 0.6, "C_{max} = 0.6（本课）", True)
f.text(P(0.2), y + 92, "间隔 0.4：最差的成功 0.4 > 最好的失败 0", 11, "middle", "bold", GREEN)
P = band(y + 160, 1.2, "C_{max} = 1.2", False)
f.dot(P(-0.2), y + 160, 6, GREEN, GREEN)
f.dot(P(-0.05), y + 160, 6, RED, RED)
f.text(P(-0.2), y + 190, "撞上限的成功 −0.2", 10.5, "end", "bold", GREEN)
f.text(P(-0.05) + 4, y + 190, "只扣 0.05 的失败 −0.05 → 失败排到成功前", 10.5, "start", "bold", RED)
f.text(60, y + 222, "C_{max} = 1 也不行：成功最低恰好 0，与不扣分的失败打平（分位基线下很常见）", 11, color=MUTED)
f.text(60, y + 240, "对照 Kimi k1.5 长度奖励：答对取 λ ∈ [−0.5, 0.5]、答错 min(0, λ)，靠函数形式凑出排序；M4 写成显式约束", 11, color=MUTED)

# ---------------- ⑥ 行为惩罚与课程 ----------------
Y = Y + 320 + 20
y = f.section(Y, 340, "⑥ 行为惩罚补过程分、和效率惩罚共用 < 1 的预算；长度惩罚到中后期才加", "RL-13 · RL-16")
f.text(60, y + 4, "一条答对的 low 档轨迹（4 轮、150 token）：结果奖励看不见的浪费", 12.5, "start", "bold")
turns = [("search shop", "命中 9 个文件：大范围搜索", RED), ("read a/apple.txt", "路径不存在：无效调用", RED),
         ("read fruit/apple.txt", "单价 3", GREEN), ("calc 3*4 → <answer>", "答对", GREEN)]
for i, (cmd, note, col) in enumerate(turns):
    xx = 60 + i * 150
    f.rect(xx, y + 20, 140, 54, "#fff", col, 1.4, 6)
    f.text(xx + 70, y + 42, cmd, 10.5, "middle", "bold")
    f.text(xx + 70, y + 62, note, 9.5, "middle", color=col)
    if i < 3:
        f.arrow(xx + 140, y + 47, xx + 150, y + 47, "#9AA3B2", 1.1)
f.text(60, y + 98, "规则惩罚：无效调用、重复动作、不必要的大范围搜索（completion 或轨迹级）", 11, "start", "bold", DARK)
f.stacked(60, y + 112, 560, 28, [(0.2, GREEN, "R̃ = 0.2"), (0.6, ORANGE, "效率 −0.6"), (0.2, RED, "行为 −0.2")], show_pct=False)
f.text(60, y + 158, "R = 1：效率 min(0.6, 0.5×(150/120 + 4/4)) = 0.6，行为 min(0.3, 0.1×2) = 0.2", 10.5, color=MUTED)
f.stacked(60, y + 170, 560, 28, [(0.4, GREEN, "同题无违规 R̃ = 0.4"), (0.6, ORANGE, "效率 −0.6")], show_pct=False)
f.text(60, y + 216, "C_{max} + C_{beh} = 0.6 + 0.3 = 0.9 < 1：仍高于任何失败轨迹；组内优势把违规那条压下去", 11, "start", "bold", GREEN)
f.text(60, y + 236, "β = 0.1、C_{beh} = 0.3 为本课取值（原文未给）", 10, color=MUTED)

tx, ty_, tw, th = 700, y + 30, 420, 200
f.text(tx - 20, y + 4, "先性能、后效率（训练进度，示意）", 12.5, "start", "bold")
f.rect(tx, ty_, tw, th, "#fff", "#D5DAE1", 1)
t0 = tx + tw * 0.4
f.rect(t0, ty_, tx + tw - t0, th, "#FFF7ED", "none")
f.line(t0, ty_, t0, ty_ + th, ORANGE, 1.4, dash=True)
f.text(t0 + 6, ty_ + 16, "中后期：加领域专属长度/轮数惩罚", 10.5, "start", "bold", DARK)
f.text(tx + 6, ty_ + 16, "早期：只追性能", 10.5, "start", "bold")
passp = " ".join(f"{tx + tw * t / 100:.1f},{ty_ + th - 20 - (0.3 + 0.5 * (1 - math.exp(-t / 35))) * (th - 40):.1f}" for t in range(101))
lenp = " ".join(f"{tx + tw * t / 100:.1f},{ty_ + th - 20 - (0.25 + (0.012 * t if t <= 40 else 0.48 - 0.002 * (t - 40))) * (th - 40):.1f}" for t in range(101))
f.out.append(f'<polyline points="{passp}" fill="none" stroke="{GREEN}" stroke-width="2.2"/>')
f.out.append(f'<polyline points="{lenp}" fill="none" stroke="{RED}" stroke-width="2.2"/>')
f.text(tx + tw - 6, ty_ + 50, "pass 率继续涨", 10.5, "end", "bold", GREEN)
f.text(tx + tw - 6, ty_ + 104, "输出长度被压住", 10.5, "end", "bold", RED)
f.text(tx + 6, ty_ + th - 6, "SFT 后 pass 30%", 10, "start", color=MUTED)
f.text(tx, ty_ + th + 20, "一开始就罚：最便宜的提分是“少做事”，探索被压住", 10.5, "start", color=RED)
f.text(tx, ty_ + th + 38, "先涨到 ~60% 再罚：惩罚只在“已经会做”的轨迹之间比", 10.5, "start", color=GREEN)

# ---------------- 账本 ----------------
Y = Y + 340 + 20
f.box(30, Y, W - 60, 92, "gray", 10)
f.text(48, Y + 26, "账本", 14, "start", "bold")
f.text(48, Y + 50, "CISPO：sg(min(r, c))·A·log π，按 Σ|y_{i}| 归一化；r ≤ c 时与 PPO 同梯度 · PPO ε = 0.2、DAPO 0.2/0.28 · 本课 c = 1.28", 12)
f.text(48, Y + 72, "子组 G_{x,b} · k(b) = k_{0}e^{−(b−b_min)/τ} · token+turn 联合总 token −约 20% · 分位基线 ρ = 0.25 · C_{max} < 1（本课 0.6 + 行为 0.3）", 12)
f.h = Y + 112
print(f.save(Path(__file__).with_name("m4-p1.svg")))

"""PO3 蒸馏与模型合并（PO.7–PO.8）。
数字来自 map.json；温度 softmax、正 / 反向 KL / 广义 JSD 拟合、截断反向 KL、OPD / G-OPD / MOPD 逐 token 信号、Muon 动量权重、
Linear / TA / TIES / DARE / SLERP 合并玩具数值用 numpy 现算；logit、log 概率、领域份额、视界曲线形状为示意，图上标出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
f, y = start("PO3", "贯穿例子：把 32B 教师（或 28 个领域专家）搬进 4B 学生——盯住回答“签收 5 天，___”这一个位置的 6 个候选词")
y = graph_panel(
    f, y, "PO3", "① 图谱：蒸馏从“离线学教师的字”走到“在线让教师给学生逐字打分”，多专家时 MOPD 取代权重合并",
    lanes=[("离线蒸馏", 0, 1), ("在策略蒸馏 OPD", 1, 2), ("多专家合一 MOPD", 2, 3), ("权重合并（零训练）", 3, 4)],
    pos={"PO.7.1": (0, 0), "PO.7.2": (0, 1), "PO.7.3": (0, 2),
         "PO.7.4": (1, 0), "PO.7.5": (1, 1), "PO.7.7": (1, 2), "PO.7.6": (1, 3),
         "PO.7.10": (2, 0), "PO.7.8": (2, 1), "PO.7.9": (2, 2), "PO.7.11": (2, 3),
         "PO.8.1": (3, 0), "PO.8.2": (3, 1), "PO.8.3": (3, 2), "PO.8.4": (3, 3)},
    edges=[("PO.7.1", "PO.7.2", "整行分布 → 一句话", "evo"), ("PO.7.2", "PO.7.3", "长 CoT 下放", "use"),
           ("PO.7.1", "PO.7.4", "匹配分布选方向", "use"), ("PO.7.3", "PO.7.5", "离线后再 OPD", "evo"),
           ("PO.7.4", "PO.7.5", "反向 KL 落到采样", "solve"), ("PO.7.5", "PO.7.7", "优势 ×λ 外推", "evo"),
           ("PO.7.6", "PO.7.5", "教师 = 特权的自己", "use"), ("PO.7.5", "PO.7.8", "单教师 → 28 专家", "evo"),
           ("PO.7.10", "PO.7.8", "β 降到 0.80 稳住", "solve"), ("PO.7.8", "PO.7.9", "路由 + 入口权重", "use"),
           ("PO.7.9", "PO.7.11", "按有效 token 调权", "use"),
           ("PO.8.1", "PO.8.2", "同轨迹 → 跨任务", "evo"), ("PO.8.2", "PO.8.3", "消冲突、去冗余", "solve"),
           ("PO.8.3", "PO.8.4", "几何比较", "use"), ("PO.8.2", "PO.7.8", "RL 专家平均抵消", "cause")],
    cols=4, rows=4, row_gap=62, ids="PO.7–PO.8 · 15 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, kind="gray", col=INK, size=11, hot=False, weight="bold"):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, RED if hot else st, 1.6 if hot else 1, 4)
    f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", weight, col, halo=False)
    return x + w


def vsep(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def hsep(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


def axes(x, yy, w, h, xl="", yl=""):
    f.line(x, yy + h, x + w, yy + h, GRAY)
    f.line(x, yy, x, yy + h, GRAY)
    if xl:
        N(x + w, yy + h + 15, xl, MUTED, 10, "end")
    if yl:
        N(x + 4, yy + 4, yl, MUTED, 10)


def softmax(v, T=1.0):
    e = np.exp(np.array(v) / T)
    return e / e.sum()


def scell(x, yy, v, w=56, h=24, vmax=2.5, fmt="{:+.1f}", hot=False):
    if abs(v) < 0.05:
        f.rect(x, yy, w, h, "#FFFFFF", RED if hot else GRAY, 1.6 if hot else 0.8, 3)
        f.text(x + w / 2, yy + h / 2 + 4, "0", 10.5, "middle", "bold", GRAY, halo=False)
        return
    a = max(0.1, min(1.0, abs(v) / vmax))
    col = (62, 154, 92) if v > 0 else (217, 45, 32)
    f.rect(x, yy, w, h, f"rgba{(*col, round(a * 0.55, 2))}", RED if hot else f"rgb{col}", 1.8 if hot else 1, 3)
    f.text(x + w / 2, yy + h / 2 + 4, fmt.format(v), 10.5, "middle", "bold", f"rgb{col}", halo=False)


def improve(yy, rows, x0=60, nw=186):
    for k, (nm, what, eff, col_) in enumerate(rows):
        by_ = yy + k * 28
        f.rect(x0, by_, nw, 21, col_, "none", 0, 10, op=0.14)
        f.text(x0 + 10, by_ + 15, nm, 10.5, "start", "bold", col_, halo=False)
        N(x0 + nw + 12, by_ + 15, what, INK, 10.5)
        N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
    return yy + len(rows) * 28

# ================= ② 蒸馏信号 =================
H2 = 390
y0 = y
c = f.section(y, H2, "② 蒸馏信号从粗到细：黑盒只给 1 个词，白盒每个位置给整行分布；温度 T 把“犹豫”放大成暗知识", "PO.7.1 · PO.7.2 · PO.7.3")
toks = ["可以", "能", "支持", "不能", "的", "退"]
logits = [5.0, 3.6, 2.9, 0.5, -1.0, 1.2]
p1, p4 = softmax(logits, 1), softmax(logits, 4)
H(60, c + 8, "教师在这个位置的分布（logit 示意，softmax 算得）")
rows = [("真标签 one-hot", [1, 0, 0, 0, 0, 0], GRAY), ("教师 T = 1", p1, BLUE), ("教师 T = 4", p4, ORANGE)]
TX, TW = 190, 62
for i, t in enumerate(toks):
    N(TX + i * TW + 28, c + 30, t, INK, 11, "middle", "bold")
for r_, (nm, ps, col) in enumerate(rows):
    yy = c + 54 + r_ * 62
    H(TX - 10, yy + 36, nm, col, 11.5, "end")
    for i, p in enumerate(ps):
        hh = 48 * p
        f.rect(TX + i * TW + 10, yy + 50 - hh, 36, max(hh, 1), col, "none", 0, 2, op=0.85)
        N(TX + i * TW + 28, yy + 48 - hh - 3, f"{p:.2f}".rstrip("0").rstrip(".") if p else "0", col, 9.5, "middle", "bold")
    f.line(TX, yy + 50, TX + 6 * TW, yy + 50, "#C3C9D3")
N(TX + 6 * TW + 8, c + 162, "T = 4：“能 / 支持”", ORANGE, 10.5, weight="bold")
N(TX + 6 * TW + 8, c + 178, "也拿到 0.22 / 0.18", ORANGE, 10.5, weight="bold")
N(TX + 6 * TW + 8, c + 194, "= 标签里没有的暗知识", ORANGE, 10.5, weight="bold")
N(60, c + 252, "L = α·T²·KL(p_{T}‖p_{S}) + (1−α)·CE：T² 补回软标签变小的梯度；要求同词表、教师同时进显存", INK, 10.5, weight="bold")
f.verdict(60, c + 276, False, "学生没预训练 / SFT 就小 lr 白盒蒸馏 → 很难收敛", 10.5)
N(60, c + 298, "跨词表：ULD 用最优传输对齐；DistilBERT 小 40%、快 60%、保留约 97%", MUTED, 10.5)

RX = 720
vsep(RX - 20, c + 4, c + 316)
H(RX, c + 8, "每个位置给学生多少监督")
sig = [("黑盒 / 序列级", "只给教师写出的 1 个词", 1, GRAY), ("白盒 logit", "整行 |V| 个概率", 6, BLUE)]
for i, (nm, sub, n, col) in enumerate(sig):
    yy = c + 28 + i * 52
    H(RX, yy + 14, nm, col, 11.5)
    for j in range(6):
        on = j < n
        f.rect(RX + 120 + j * 22, yy, 18, 20, col if on else "#FFFFFF", col if on else "#C3C9D3", 0.8, 2, op=0.75 if on else 1)
    N(RX, yy + 36, sub, MUTED, 10.5)
f.verdict(RX, c + 148, True, "黑盒可用闭源 API：教师生成 → 学生 SFT", 10.5)
f.verdict(RX, c + 172, True, "先拒绝采样剔掉教师答错的，再蒸答案 + 理由", 10.5)
N(RX + 14, c + 192, "770M T5 用更少数据超过 540B PaLM few-shot", MUTED, 10)
H(RX, c + 226, "推理蒸馏：长 CoT 下放小模型", INK, 11.5)
for i, (nm, n, col) in enumerate([("R1-Distill", 800_000, BLUE), ("s1", 1000, GREEN), ("LIMO", 817, GREEN)]):
    yy = c + 238 + i * 22
    N(RX + 70, yy + 13, nm, INK, 10.5, "end")
    w = 30 * math.log10(n / 100)
    f.rect(RX + 76, yy + 2, w, 14, col, "none", 0, 2, op=0.85)
    N(RX + 82 + w, yy + 13, f"{n:,} 条" + ("（60 万推理 + 20 万非推理）" if n > 1000 else ""), col, 10, weight="bold")
N(RX, c + 316, "蒸馏版 32B 优于同底座直接 RL；代价：继承过度思考", MUTED, 10)

y = y0 + H2 + 20

# ================= ③ 散度族 =================
H3 = 694
y0 = y
c = f.section(y, H3, "③ 散度族同一个教师：正向 KL 摊开在谷里胡编，反向 KL 只抓主峰，GKD 插值在中间跳变，截断版防 log 比爆炸",
              "PO.7.4 · PO.7.5")
xg = np.linspace(0, 10, 501)
dx = xg[1] - xg[0]


def gau(m, s):
    g = np.exp(-(xg - m) ** 2 / (2 * s * s))
    return g / (g.sum() * dx)


def kl(a, b):
    return float((a * np.log((a + 1e-300) / (b + 1e-300))).sum() * dx)


def fit(obj):
    best = None
    for m in np.linspace(1, 9, 81):
        for s in np.linspace(0.3, 3, 28):
            q = gau(m, s)
            v = obj(q)
            if best is None or v < best[0]:
                best = (v, m, s)
    return best[1], best[2]


pT = 0.6 * gau(3, 0.7) + 0.4 * gau(7, 0.7)
mu = float((xg * pT).sum() * dx)
sd = float(math.sqrt(((xg - mu) ** 2 * pT).sum() * dx))


def jsd(b):
    return lambda q: b * kl(pT, b * pT + (1 - b) * q) + (1 - b) * kl(q, b * pT + (1 - b) * q)


studs = [("正向 KL(p‖q)", (mu, sd), RED, False), ("GKD 广义 JSD β=0.5", fit(jsd(0.5)), ORANGE, True),
         ("GKD 广义 JSD β=0.9", fit(jsd(0.9)), PURPLE, True), ("反向 KL(q‖p)", fit(lambda q: kl(q, pT)), GREEN, False)]
valley = (xg > 4.5) & (xg < 5.5)
minor = xg > 5.8
mass = lambda q, m_: float(q[m_].sum() * dx)  # noqa: E731
H(60, c + 8, "a. 同一个双峰教师（“可以退” 60% / “能退” 40%），学生只能是一个单峰高斯，按四种散度拟合（numpy 网格搜索）")
PX, PY, PW, PH = 90, c + 34, 560, 200
axes(PX, PY, PW, PH)
pk = max(pT.max(), max(gau(*s_[1]).max() for s_ in studs))
f.rect(PX + PW * 0.45, PY, PW * 0.1, PH, "#FDE2E1", "none", 0, 0, op=0.45)
N(PX + PW * 0.5, PY + 12, "谷", RED, 10, "middle", "bold")
tp = [(PX + PW * v / 10, PY + PH - PH * float(t) / pk) for v, t in zip(xg[::4], pT[::4])]
f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in tp) + f" L{PX + PW} {PY + PH} L{PX} {PY + PH} Z", "none", 0, KIND["gray"][0])
poly(tp, GRAY, 1.6)
for nm, (m_, s_), col_, dash in studs:
    q = gau(m_, s_)
    poly([(PX + PW * v / 10, PY + PH - PH * float(t) / pk) for v, t in zip(xg[::4], q[::4])], col_, 2.2, dash)
N(PX + PW * 0.3, PY + PH + 16, "教师主峰“可以退”", MUTED, 10, "middle")
N(PX + PW * 0.7, PY + PH + 16, "教师小峰“能退”", MUTED, 10, "middle")
TX = 690
H(TX, c + 40, "拟合结果", INK, 11.5)
N(TX + 196, c + 40, "谷里概率", RED, 10, "middle", "bold")
N(TX + 290, c + 40, "小峰概率", BLUE, 10, "middle", "bold")
N(TX + 196, c + 56, f"教师 {mass(pT, valley) * 100:.1f}%", MUTED, 9.5, "middle")
N(TX + 290, c + 56, f"教师 {mass(pT, minor) * 100:.0f}%", MUTED, 9.5, "middle")
for k, (nm, (m_, s_), col_, dash) in enumerate(studs):
    q = gau(m_, s_)
    yy = c + 66 + k * 34
    f.line(TX, yy + 12, TX + 22, yy + 12, col_, 2.4, dash=dash)
    N(TX + 28, yy + 16, nm, col_, 10.5, weight="bold")
    v1, v2 = mass(q, valley), mass(q, minor)
    for j, (v, cc) in enumerate([(v1, RED), (v2, BLUE)]):
        bx = TX + 170 + j * 94
        f.rect(bx, yy + 4, v * 140, 16, cc, "none", 0, 2, op=0.75)
        N(bx + v * 140 + 4, yy + 16, f"{v * 100:.1f}%", cc, 10, weight="bold")
N(TX, c + 214, f"正向：谷里 {mass(gau(mu, sd), valley) * 100:.1f}% ≫ 教师 {mass(pT, valley) * 100:.1f}% → 说两峰之间的胡话", RED, 10.5, weight="bold")
N(TX, c + 232, f"反向：只学主峰，丢掉教师 {mass(pT, minor) * 100:.0f}% 的“能退” → 精确但少样", GREEN, 10.5, weight="bold")
N(TX, c + 250, "GKD β 0.5 → 0.9：解从“覆盖”跳到“寻模”（β=0.9 与反向重合）", PURPLE, 10.5, weight="bold")

ty = c + 280
hsep(ty - 6)
H(60, ty + 14, "b. 为什么生产要截断：反向 KL 在学生采样的 token 上算 log q − log p，教师长尾概率极小时这一项爆炸（数值示意）")
toks = [("可以", 0.62, 0.55), ("退", 0.30, 0.35), ("哒哒", 1e-7, 0.004), ("的", 0.05, 0.04), ("<|im_end|>", 1e-5, 0.02), ("哦", 0.02, 0.03)]
TOPK = {"可以", "退", "的", "哦"}
BX0, BW_ = 210, 120
N(BX0 - 12, ty + 52, "教师 p / 学生 q", INK, 10.5, "end", "bold")
N(BX0 - 12, ty + 110, "log q − log p", INK, 10.5, "end", "bold")
N(BX0 - 12, ty + 162, "截断后", GREEN, 10.5, "end", "bold")
zero_y = ty + 122
for i, (t, p, q) in enumerate(toks):
    x = BX0 + i * BW_
    kept = t in TOPK
    cell(x, ty + 26, BW_ - 14, 22, t, "emb" if kept else "attn", INK if kept else RED, 10.5, hot=not kept)
    N(x + (BW_ - 14) / 2, ty + 62, f"p={p:.0e}" if p < 1e-3 else f"p={p:g}", MUTED, 9.5, "middle")
    N(x + (BW_ - 14) / 2, ty + 74, f"q={q:g}", MUTED, 9.5, "middle")
    v = math.log(q) - math.log(p)
    hh = min(abs(v), 12) * 2.6
    col_ = RED if v > 1.5 else (GREEN if v < 0 else BLUE)
    f.rect(x + 34, zero_y - hh if v > 0 else zero_y, BW_ - 82, max(hh, 1.2), col_, "none", 0, 2, op=0.85)
    N(x + (BW_ - 14) / 2, (zero_y - hh - 4) if v > 0 else zero_y + hh + 12, f"{v:+.1f}", col_, 10.5, "middle", "bold")
    scell(x + 20, ty + 148, v if kept else 0.0, w=BW_ - 54, h=22, vmax=3, hot=not kept)
f.line(BX0, zero_y, BX0 + 6 * BW_ - 14, zero_y, "#C3C9D3")
N(60, ty + 192, "“哒哒”教师几乎不会说（1e-7），学生偶然采到 → 一项 +10.6，压过整句其余 token；特殊 token 同理", RED, 10.5, weight="bold")
N(60, ty + 210, "截断反向 KL：只在教师 Top-K 支撑集内算，特殊 token 掩码（红框 = 被掩掉）→ OPD 生产稳定性显著提升", GREEN, 10.5, weight="bold")
ey = ty + 232
hsep(ey - 6)
H(60, ey + 12, "c. 之后的改进")
improve(ey + 26, [
    ("正向 → 反向 KL 2023", "MiniLLM：正向 KL 让小学生在低概率区放质量 → 在学生采样上用策略梯度优化反向 KL", "生成更精确、少胡编", GREEN),
    ("GKD / DistiLLM 2024", "纯正向、纯反向各有短板 → 广义 JSD(β) 插值；skew KL + 自适应 off-policy", "按任务选覆盖 / 寻模", PURPLE),
    ("截断 + Top-K 2025", "长尾 log 比爆炸训练翻车 → 只在 Top-K 支撑上算、屏蔽特殊 token（上图 b）", "OPD 生产稳定", ORANGE)])
y = y0 + H3 + 20

# ================= ④ 同一句话上的五种信号 =================
H4 = 776
y0 = y
c = f.section(y, H4, "④ 同一句学生采样、五种监督：RL 整句一起罚，OPD 只罚说错的“7”，MOPD 截断后交 CISPO",
              "PO.7.5 · PO.7.6 · PO.7.7 · PO.7.8")
st = ["亲", "签收", "7", "天", "可以", "退"]
lS = np.array([-0.9, -0.4, -1.1, -0.1, -0.5, -0.2])
lT = np.array([-2.3, -0.3, -4.0, -0.1, -0.4, -0.2])
lB = np.array([-1.5, -0.6, -1.0, -0.2, -0.9, -0.3])
lP = np.array([-1.0, -0.4, -3.5, -0.1, -0.5, -0.2])
A_opd = lT - lS
A_g = 1.5 * (lT - lB) + (lB - lS)
CM, CP = 1.0, 2.0
A_mopd = np.clip(A_opd, -CM, CP)
A_sd = lP - lS
A_rl = np.full(6, -0.5)
H(60, c + 8, "a. 学生自己采样一句（把“5 天”说成了“7 天”），各方法在同一前缀上给每个 token 的信号（log 概率示意，信号算得）")
OX, OW = 250, 84
for i, t in enumerate(st):
    cell(OX + i * OW, c + 24, OW - 8, 26, t, "emb", RED if t == "7" else INK, 12, hot=t == "7")
for r_, (nm, vals, kind) in enumerate([("学生 log π_{S}", lS, "gray"), ("教师 log π_{T}", lT, "ffn"), ("底座 log π_{base}", lB, "gray"),
                                       ("看到报错的自己 log π_{priv}", lP, "purple")]):
    yy = c + 58 + r_ * 26
    N(OX - 10, yy + 15, nm, INK, 10.5, "end", "bold")
    for i, v in enumerate(vals):
        cell(OX + i * OW, yy, OW - 8, 20, f"{v:g}", kind, INK, 10, weight="normal")
sy = c + 170
f.line(60, sy - 6, OX + 6 * OW, sy - 6, "#D5DAE1", 1, dash=True)
sig_rows = [("RL：结果 0 分 − 组均值", A_rl, RED, set()), ("OPD：log π_{T} − log π_{S}", A_opd, GREEN, set()),
            ("SDPO 自蒸馏：log π_{priv} − log π_{S}", A_sd, PURPLE, set()),
            ("G-OPD λ=1.5", A_g, BLUE, set()), ("MOPD：clip(Δ, −1, +2)", A_mopd, ORANGE, {i for i in range(6) if A_mopd[i] != A_opd[i]})]
for r_, (nm, vals, col_, hot) in enumerate(sig_rows):
    yy = sy + r_ * 32
    N(OX - 10, yy + 16, nm, col_, 10.5, "end", "bold")
    for i, v in enumerate(vals):
        scell(OX + i * OW, yy, float(v), w=OW - 8, h=24, vmax=3, fmt="{:+.2f}" if r_ == 3 else "{:+.1f}", hot=i in hot)
NX = OX + 6 * OW + 6
N(NX, sy + 16, "对的“签收 / 可以退”也被罚", RED, 10, weight="bold")
N(NX, sy + 48, "只罚“7”−2.9、口癖“亲”−1.4", GREEN, 10, weight="bold")
N(NX, sy + 80, "看到报错 → 同样定位“7”", PURPLE, 10, weight="bold")
N(NX, sy + 112, "沿“教师比底座好”多走半步", BLUE, 10, weight="bold")
N(NX, sy + 144, "“7”“亲”截到 −1（红框），防主导", ORANGE, 10, weight="bold")
N(60, sy + 178, "RL 的分数整句平摊（−0.5 示意）；OPD 类前缀是学生自己的 → 无暴露偏差、每 token 有信号", INK, 10, weight="bold")

by = sy + 200
hsep(by - 6)
H(60, by + 14, "b. 每个位置给学生多少监督（格子数示意：6 个 token、|V| 截成 6）")
for i, (nm, dens, col_, note) in enumerate([("RL", 1, RED, "整条回答 1 个分数"), ("序列级 KD", 6, GRAY, "教师写的 1 句，每 token 1 个目标词（离线）"),
                                             ("OPD / MOPD", 6, GREEN, "学生采样的每个 token 1 个 log 比（在线）"),
                                             ("白盒 KD", 36, BLUE, "每个 token 一整行分布，需同词表、教师同驻")]):
    yy = by + 28 + i * 26
    N(150, yy + 13, nm, col_, 10.5, "end", "bold")
    for j in range(36):
        on = j < dens
        f.rect(158 + j * 11, yy + 1, 9, 15, col_ if on else "#FFFFFF", col_ if on else "#E3E6EB", 0.6, 1, op=0.75 if on else 1)
    N(564, yy + 13, note, col_, 10.5, weight="bold")
ey = by + 140
hsep(ey - 6)
H(60, ey + 12, "c. 关键数字与之后的改进")
x = 60
for s_, col_ in [("OPD ≈ RL 1/10 算力", GREEN), ("训坏的模型约 300 步救回", GREEN), ("G-OPD λ 1.2–1.5，> 1.8 乱码", BLUE),
                 ("MOPD > 97% token 有效", ORANGE), ("770M T5 > 540B PaLM few-shot", GRAY)]:
    x = f.pill(x, ey + 22, s_, col_, 10) + 10
improve(ey + 56, [
    ("GKD 2024", "离线蒸馏有暴露偏差、学生自生成状态无监督 → 在学生采样上用教师分布监督", "摘要 / 翻译 / 推理优于离线 KD", PURPLE),
    ("Qwen3 strong-to-weak 2025", "小模型逐个 RL 太贵 → 旗舰当教师，off-policy + on-policy 蒸馏", "超过直接 RL，GPU 时约 1/10", GREEN),
    ("SDPO / SDFT 2026", "垂直场景缺强教师、RL 奖励稀疏 → 教师 = 看到参考解 / 报错的自己", "稀疏变稠密，遗忘更少", PURPLE),
    ("G-OPD / ExOPD 2026", "OPD 学生上限是教师 → 对“教师 − 底座”方向乘 λ > 1（同 ExPO 权重外推）", "尝试超越教师，稳定区窄", BLUE),
    ("MOPD 2026", "单教师 → 每样本路由到领域专家；Δ 截断当 CISPO 优势、不归一化", "28 个专家近零损失合一", ORANGE)])
y = y0 + H4 + 20

# ================= ⑤ MOPD 流程 =================
H5 = 620
y0 = y
c = f.section(y, H5, "⑤ MOPD 流程：28 个专家各自 RL → 学生先在截断前缀上蒸馏 → 按领域扩长 → 专家热替换进下一轮",
              "PO.7.8 · PO.7.9 · PO.7.10 · PO.7.11")
CPO = "#7C5CC4"
stg5 = [("专家 RL", "28 个赛道各训一个专家", 210), ("前缀蒸馏", "学生只在截断前缀上学", 240),
        ("按领域扩长", "收敛后按需扩到 64K/128K", 240), ("热替换 · 下一轮", "合一模型当更强底座", 240)]
TX0 = 200
xs5 = [TX0]
for s_ in stg5:
    xs5.append(xs5[-1] + s_[2])
R5 = [("目标", 34), ("视界长度", 74), ("谁采样 → 谁打分", 138), ("优势怎么算", 186), ("领域权重（示意）", 232),
      ("Muon 动量 β", 296), ("GPU 预算 → 效果", 336)]
for nm, dy in R5:
    N(TX0 - 12, c + dy + 14, nm, INK, 11, "end", "bold")
    f.line(60, c + dy - 6, xs5[-1], c + dy - 6, "#EEF0F3", 0.8)
for k, (nm, goal, w) in enumerate(stg5):
    x0 = xs5[k]
    pts_ = [(x0 + 2, c), (x0 + w - 12, c), (x0 + w - 2, c + 16), (x0 + w - 12, c + 32), (x0 + 2, c + 32), (x0 + 12, c + 16)]
    f.out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts_)}" fill="{CPO}" fill-opacity="{0.12 + 0.08 * k}" stroke="{CPO}"/>')
    f.text(x0 + 20, c + 21, nm, 11.5, "start", "bold", INK, halo=False)
    N(x0 + 14, c + 48, goal, INK, 10)
    if k:
        f.line(x0, c - 2, x0, c + 372, "#C3C9D3", 1, dash=True)
hl = [1.0, 0.22, 0.75, 0.75]
hlab = ["全长轨迹", "截断前缀", "64K / 128K（按领域）", "同上"]
for k, (v, lab) in enumerate(zip(hl, hlab)):
    x0 = xs5[k] + 14
    ww = (stg5[k][2] - 40) * v
    f.rect(x0, c + 76, ww, 16, KIND["attn"][0], ORANGE, 1, 3)
    N(x0, c + 108, lab, ORANGE, 10, weight="bold")
who = [("专家自己 rollout + 结果奖励", "attn"), ("学生采样 → 领域专家 prefill", "idx"), ("同左，rollout 与打分同截", "idx"), ("新专家热换入，只做前向", "purple")]
for k, (s_, kind) in enumerate(who):
    cell(xs5[k] + 10, c + 138, stg5[k][2] - 24, 24, s_, kind, INK, 9.5)
adv = ["CISPO（结果奖励）", "clip(Δ_{t}, −c₋, +c₊) → CISPO", "同左，不归一化", "同左"]
for k, s_ in enumerate(adv):
    N(xs5[k] + 12, c + 202, s_, DARK if k else MUTED, 10, weight="bold")
shares = [None, [(40, BLUE, ""), (30, ORANGE, ""), (30, PURPLE, "")], [(55, BLUE, ""), (30, ORANGE, ""), (15, PURPLE, "")], None]
for k, sh in enumerate(shares):
    x0 = xs5[k] + 14
    if sh is None:
        if k == 0:
            for j, (lab, cc) in enumerate([("蓝 Coding", BLUE), ("橙 Agent", ORANGE), ("紫 其他", PURPLE)]):
                N(x0 + j * 62, c + 250, lab, cc, 10, weight="bold")
        else:
            N(x0, c + 250, "按四信号重设", MUTED, 10)
        continue
    f.stacked(x0, c + 236, stg5[k][2] - 40, 14, sh, show_pct=False)
    N(x0, c + 268, "采样份额 40 / 30 / 30" if k == 1 else "进梯度 token 55 / 30 / 15", MUTED, 9.5)
for k, (s_, col_) in enumerate([("—（预训练 0.95）", MUTED), ("0.95 → 0.80", GREEN), ("0.80", GREEN), ("0.80", GREEN)]):
    N(xs5[k] + 12, c + 310, s_, col_, 10.5, weight="bold")
for k, (s_, col_) in enumerate([("各专家达标", MUTED), ("10–15% → 补齐 ≥ 80% gap", GREEN), ("累计约 40% → 接近 / 略超专家", GREEN),
                                 ("28 → 数百条赛道", BLUE)]):
    N(xs5[k] + 12, c + 352, s_, col_, 10.5, weight="bold")

ny = c + 390
hsep(ny - 8)
H(60, ny + 12, "a. 为什么 Δ 不做批内标准化：两个领域离专家的真实差距不同（示意）")
for i, (nm, v1, col_) in enumerate([("Coding（离专家远）", 0.8, BLUE), ("写作（快学会了）", 0.05, PURPLE)]):
    yy = ny + 30 + i * 28
    N(200, yy + 13, nm, col_, 10.5, "end", "bold")
    f.rect(208, yy + 1, v1 * 200, 15, col_, "none", 0, 2, op=0.85)
    N(214 + v1 * 200, yy + 13, f"Δ 均值 {v1:g}", col_, 10.5, weight="bold")
    f.rect(470, yy + 1, 100, 15, col_, "none", 0, 2, op=0.4)
N(208, ny + 104, "原始 Δ：差距保留 ✓", GREEN, 10.5, weight="bold")
N(470, ny + 104, "标准化后都拉到同尺度 ✗", RED, 10.5, weight="bold")
N(60, ny + 128, "课程 21 对照组：std（批内标准化）、noclip、fullkl（GKD 式全词表，每步更慢）", MUTED, 10)
N(60, ny + 146, "Forge V2：3T 规模只用采样 token 即达专家水平；top-k 匹配、优势归一化消融收益有限", MUTED, 10)
EX = 700
vsep(EX - 20, ny, y0 + H5 - 16)
H(EX, ny + 12, "b. 入口权重看四个信号；采样频率 ≠ 训练影响力")
f.chain(EX, ny + 26, ["本域提升", "OOD", "token 效率", "吸收所需梯度"], DARK, 12, 10)
N(EX, ny + 74, "失败、截断、过滤吃掉轨迹；长轨迹领域贡献更多 token", MUTED, 10)
f.verdict(EX, ny + 98, True, "不要专家 rollout、不要全词表 logits、不要结果奖励", 10.5)
f.verdict(EX, ny + 122, True, "专家只做前向 → 可中途热替换（Checkpoint Service）", 10.5)
f.verdict(EX, ny + 146, True, "阶段控制器：benchmark、gap、留存率、有效 token", 10.5)
y = y0 + H5 + 20

# ================= ⑥ 稳定性与视界 =================
H6 = 380
y0 = y
c = f.section(y, H6, "⑥ MOPD 怎么训稳：Muon 动量 0.95 → 0.80 让当前梯度占更大权重；先在截断前缀上蒸馏再扩长", "PO.7.10 · PO.7.11")
H(60, c + 8, "Nesterov 更新 u = (1−β²)·g + β²·m：当前梯度占多少（算得）")
for i, b in enumerate([0.95, 0.80, 0.50]):
    lin = 1 - b * b
    en = lin ** 2 / (lin ** 2 + b ** 4 * (1 - b) ** 2 / (1 - b * b))
    yy = c + 28 + i * 40
    N(110, yy + 14, f"β = {b:.2f}", RED if b == 0.95 else (GREEN if b == 0.8 else INK), 11, "end", "bold")
    f.stacked(118, yy, 260, 16, [(lin * 100, BLUE, ""), ((1 - lin) * 100, "#DCE3EC", "")], show_pct=False)
    N(384, yy + 13, f"线性权重 {lin * 100:.0f}%", BLUE, 10.5, weight="bold")
    f.stacked(118, yy + 18, 260, 10, [(en * 100, GREEN, ""), ((1 - en) * 100, "#E7F3EA", "")], show_pct=False)
    N(384, yy + 28, f"方差能量 {en * 100:.1f}%", GREEN, 10, weight="bold")
N(60, c + 152, "大 β 把各向同性噪声压太低 → 弱偏置被 Newton-Schulz 放大成相干漂移，异步滞后的过冲也更大", MUTED, 10)
for i, (b, v, col) in enumerate([("0.95", -0.060, RED), ("0.80", -0.048, GREEN), ("0.50", -0.048, GRAY)]):
    yy = c + 172 + i * 24
    N(110, yy + 13, f"β {b}", col, 10.5, "end", "bold")
    f.rect(118, yy, abs(v) * 3000, 16, col, "none", 0, 2, op=0.85)
    N(124 + abs(v) * 3000, yy + 13, f"gap 平台 {v:+.3f}" + ("（≈ 0.80）" if b == "0.50" else ""), col, 10.5, weight="bold")
N(60, c + 258, "100 步纯噪声位移比：预测 0.466×，64 个 router 层实测 0.464×", INK, 10.5, weight="bold")
f.verdict(60, c + 282, False, "降 β ≠ 降学习率；预训练仍用 0.95", 10.5)

RX = 600
vsep(RX - 20, c + 4, y0 + H6 - 16)
H(RX, c + 8, "分阶段视界：先截断前缀，再按领域扩长（形状示意）")
PX, PY, PW, PH = RX + 30, c + 30, 460, 170
axes(PX, PY, PW, PH, "GPU 时间（× 一份基准预算）", "")
N(PX - 6, PY + 8, "补齐的 gap", MUTED, 10, "end")
xs = lambda t: PX + PW * t / 2.8  # noqa: E731
ys = lambda v: PY + PH - PH * 0.85 * v  # noqa: E731
staged = [(t, 0.8 * (1 - math.exp(-t / 0.05)) / (1 - math.exp(-0.12 / 0.05))) for t in np.linspace(0, 0.12, 10)]
staged += [(t, 0.8 + 0.2 * (t - 0.12) / 0.28) for t in np.linspace(0.15, 0.4, 6)] + [(t, 1.0) for t in (0.6, 2.8)]
full = [(t, 0.9 * (1 - math.exp(-t / 0.7)) / (1 - math.exp(-2.5 / 0.7))) for t in np.linspace(0, 2.8, 30)]
poly([(xs(a), ys(min(b, 1.0))) for a, b in staged], GREEN, 2)
poly([(xs(a), ys(b)) for a, b in full], RED, 2)
f.line(PX, ys(1.0), PX + PW, ys(1.0), GRAY, 0.8, dash=True)
N(PX + PW, ys(1.0) - 6, "专家水平", MUTED, 10, "end")
f.dot(xs(0.12), ys(0.8), 3.5, GREEN, GREEN)
f.dot(xs(0.4), ys(1.0), 3.5, GREEN, GREEN)
f.line(xs(0.12), ys(0.8), xs(0.75), ys(0.3), GREEN, 0.8, dash=True)
N(xs(0.75) + 4, ys(0.3) + 12, "前缀阶段 10–15%：补齐 ≥ 80% gap", GREEN, 10, weight="bold")
N(xs(0.4) + 8, ys(1.0) - 6, "约 40% 预算：接近 / 略超专家", GREEN, 10, weight="bold")
f.line(xs(2.5), ys(0), xs(2.5), ys(0.9), RED, 0.8, dash=True)
f.dot(xs(2.5), ys(0.9), 3.5, RED, RED)
N(xs(2.5) - 6, ys(0.9) + 18, "一开始就全长：> 2.5×", RED, 10, "end", "bold")
N(xs(2.5) - 6, ys(0.9) + 32, "仍低于专家", RED, 10, "end", "bold")
N(RX, c + 236, "为什么先短：gap 集中在早期步骤；越往后学生漂出专家分布，尾部打分带系统偏差", MUTED, 10)
f.chain(RX, c + 250, ["阶段控制器：benchmark", "对专家 gap", "轨迹留存率", "各域有效 token"], DARK, 12, 10)
f.verdict(RX, c + 302, True, "专家只做前向，可中途热替换；截断要同时截 rollout 与打分", 10.5)
y = y0 + H6 + 20

# ================= ⑦ 合并族 =================
H7 = 800
y0 = y
c = f.section(y, H7, "⑦ 合并族同一组任务向量：平均只保留约 4 成，TIES 表决后约 7 成，DARE 要靠维数多才稳",
              "PO.8.1 · PO.8.2 · PO.8.3 · PO.8.4")
H(60, c + 8, "a. 尾部 checkpoint 平均（示意）")
PX, PY, PW, PH = 70, c + 26, 280, 110
axes(PX, PY, PW, PH, "step", "评测分")
rng = np.random.default_rng(1)
sc = [60 + 10 * (1 - math.exp(-i / 6)) + rng.normal(0, 0.8) for i in range(40)]
pts_ = [(PX + PW * i / 39, PY + PH - (v - 58) / 14 * PH) for i, v in enumerate(sc)]
poly(pts_, BLUE, 1.4)
for i in range(32, 40):
    f.dot(pts_[i][0], pts_[i][1], 3, ORANGE, ORANGE)
avg = float(np.mean(sc[32:])) + 1.0
f.line(PX + PW * 32 / 39, PY + PH - (avg - 58) / 14 * PH, PX + PW, PY + PH - (avg - 58) / 14 * PH, GREEN, 1.6, dash=True)
N(PX + PW + 6, PY + PH - (avg - 58) / 14 * PH + 4, "平均", GREEN, 10.5, weight="bold")
N(60, c + 160, "最后一步撞上抖动可白丢约 1.2 个点", INK, 10, weight="bold")
N(60, c + 176, "尾部多点平均稳涨 0.5–1.5；EMA / SWA / LAWA 同理", INK, 10, weight="bold")
f.verdict(60, c + 198, False, "跨大阶段（高 lr 早期 + 末期）硬平均", 10.5)

GX = 430
vsep(GX - 20, c + 4, c + 212)
H(GX, c + 8, "b. 几何：Linear 会缩短，SLERP 沿球面保模长")
cx_, cy_, R_ = GX + 80, c + 186, 130
f.path(f"M{cx_ + R_ * math.cos(math.radians(30)):.1f} {cy_ - R_ * math.sin(math.radians(30)):.1f} A {R_} {R_} 0 0 0 "
       f"{cx_ + R_ * math.cos(math.radians(110)):.1f} {cy_ - R_ * math.sin(math.radians(110)):.1f}", "#C3C9D3", 1, dash=True)
a1, a2 = math.radians(40), math.radians(100)
p1_ = (cx_ + R_ * math.cos(a1), cy_ - R_ * math.sin(a1))
p2_ = (cx_ + R_ * math.cos(a2), cy_ - R_ * math.sin(a2))
mid = ((p1_[0] + p2_[0]) / 2, (p1_[1] + p2_[1]) / 2)
am = (a1 + a2) / 2
ps_ = (cx_ + R_ * math.cos(am), cy_ - R_ * math.sin(am))
for (px_, py_), col in [(p1_, BLUE), (p2_, ORANGE), (ps_, GREEN), (mid, RED)]:
    f.arrow(cx_, cy_, px_, py_, col, 1.6)
f.line(p1_[0], p1_[1], p2_[0], p2_[1], RED, 0.8, dash=True)
N(p1_[0] + 6, p1_[1] + 12, "θ_{1}", BLUE, 11, weight="bold")
N(p2_[0] - 6, p2_[1], "θ_{2}", ORANGE, 11, "end", "bold")
N(ps_[0], ps_[1] - 8, "SLERP（模长 1）", GREEN, 10.5, "middle", "bold")
shrink = math.cos((a2 - a1) / 2)
N(mid[0] - 22, mid[1] + 26, f"Linear 模长 {shrink:.2f}", RED, 10.5, "end", "bold")
N(GX + 250, c + 60, "夹角 60°：", INK, 10.5, weight="bold")
N(GX + 250, c + 78, f"中点模长 cos30° = {shrink:.3f}", RED, 10.5)
N(GX + 250, c + 96, "→ 能力被稀释", RED, 10.5)
N(GX + 250, c + 124, "SLERP 只能两两合", MUTED, 10)
N(GX + 250, c + 140, "mergekit 逐层设 α", MUTED, 10)

BX = 820
vsep(BX - 20, c + 4, c + 212)
H(BX, c + 8, "c. 边界：合并 vs MOPD（课程 21）")
f.verdict(BX, c + 36, True, "同源小漂移、3–6 个业务：TIES / DARE-TIES", 10.5)
f.verdict(BX, c + 60, False, "RL 专家更新稀疏、方向各异：平均互相抵消", 10.5)
f.verdict(BX, c + 84, True, "28 个强异构 RL 专家：MOPD 近零损失合一", 10.5)
f.verdict(BX, c + 108, False, "扩了 special token：先对齐 embed / lm_head", 10.5)
N(BX, c + 136, "前提：线性模式连通——同底座分叉的", MUTED, 10)
N(BX, c + 152, "模型之间插值路径上 loss 不升", MUTED, 10)
N(BX, c + 176, "合并后接 100–300 步低 lr cooldown", MUTED, 10)

my = c + 230
hsep(my - 6)
H(60, my + 12, "d. 同一组 3 个任务向量 τ_{i} = θ_{i} − θ_{base}（8 维玩具），五种合并法逐维算出来（numpy）")
taus = np.array([[0.8, -0.1, 0.3, -0.6, 0.05, 0.4, -0.2, 0.3], [0.5, 0.2, -0.7, -0.4, 0.1, -0.05, 0.6, -0.35],
                 [-0.3, 0.05, 0.2, -0.5, 0.7, 0.1, -0.1, 0.05]])


def ties(t, keep=3):
    tr = np.zeros_like(t)
    for i, row in enumerate(t):
        idx = np.argsort(-np.abs(row))[:keep]
        tr[i, idx] = row[idx]
    g = np.sign(tr.sum(0))
    out = np.zeros(t.shape[1])
    for j in range(t.shape[1]):
        v = [tr[i, j] for i in range(len(t)) if tr[i, j] != 0 and np.sign(tr[i, j]) == g[j]]
        out[j] = float(np.mean(v)) if v else 0.0
    return out


def dare(t, p, seed=0):
    g = np.random.default_rng(seed)
    m = g.random(t.shape) > p
    return t * m / (1 - p)


lin = taus.mean(0)
ta = 0.5 * taus.sum(0)
tie = ties(taus)
dr = dare(taus, 0.5).mean(0)
drt = ties(dare(taus, 0.5))
meths = [("Linear 平均", lin, RED), ("Task Arith. λ=0.5", ta, ORANGE), ("TIES", tie, GREEN), ("DARE p=0.5 + 平均", dr, PURPLE),
         ("DARE-TIES", drt, BLUE)]


def keep_ratio(m):
    return [float(m @ t / (t @ t)) for t in taus]


CW_ = 44
MX0 = 230
for j in range(8):
    N(MX0 + j * CW_ + (CW_ - 4) / 2, my + 40, f"维 {j + 1}", MUTED, 9.5, "middle")
rows_m = [(f"τ_{{{i + 1}}}", taus[i], INK) for i in range(3)] + [(nm, v, col_) for nm, v, col_ in meths]
for r_, (nm, vals, col_) in enumerate(rows_m):
    yy = my + 48 + r_ * 26 + (8 if r_ >= 3 else 0)
    N(MX0 - 8, yy + 15, nm, col_, 10.5, "end", "bold")
    for j, v in enumerate(vals):
        hot = r_ >= 3 and j == 0
        scell(MX0 + j * CW_, yy, float(v), w=CW_ - 4, h=22, vmax=0.8, fmt="{:+.2f}", hot=hot)
f.line(60, my + 48 + 3 * 26 + 2, MX0 + 8 * CW_, my + 48 + 3 * 26 + 2, "#C3C9D3", 1, dash=True)
KX = MX0 + 8 * CW_ + 40
H(KX, my + 36, "各任务向量被保留多少：m·τ_{i} / ‖τ_{i}‖²（1 = 完整保留）", INK, 11)
for i in range(3):
    N(KX + 130 + i * 100, my + 48 + 2 * 26 + 18, f"保留 τ_{{{i + 1}}}", INK, 10, "middle", "bold")
for r_, (nm, v, col_) in enumerate(meths):
    yy = my + 48 + (r_ + 3) * 26 + 8
    kr = keep_ratio(v)
    N(KX + 100, yy + 15, nm, col_, 10, "end", "bold")
    for i, k_ in enumerate(kr):
        bx = KX + 110 + i * 100
        f.rect(bx, yy + 4, min(max(k_, 0), 1.5) * 40, 14, col_, "none", 0, 2, op=0.8)
        N(bx + min(max(k_, 0), 1.5) * 40 + 4, yy + 15, f"{k_:.2f}", col_, 9.5, weight="bold")
N(KX, my + 72, "红框 = 维 1：τ_{1} +0.8、τ_{2} +0.5、τ_{3} −0.3 冲突", RED, 10, weight="bold")
N(KX, my + 90, f"Linear 给 {lin[0]:+.2f}，TIES 否决负票后 {tie[0]:+.2f}", GREEN, 10, weight="bold")
mean_k = {nm: float(np.mean(keep_ratio(v))) for nm, v, _ in meths}
N(60, my + 290, f"三任务平均保留：Linear {mean_k['Linear 平均']:.2f} · TA {mean_k['Task Arith. λ=0.5']:.2f} · TIES {mean_k['TIES']:.2f} · DARE-TIES {mean_k['DARE-TIES']:.2f}", INK, 10.5, weight="bold")
N(60, my + 308, "TIES：每个 τ 只留幅值前 3（原配方 20%）→ 按和的符号表决 → 只平均同号", MUTED, 10)
N(620, my + 308, "DARE：随机丢 p、剩下 ×1/(1−p)；8 维只抽一次方差大，真实模型百万维才平均掉", MUTED, 10)
ey = my + 330
hsep(ey - 6)
H(60, ey + 12, "e. 之后的改进")
improve(ey + 26, [
    ("Fisher / RegMean 2021–22", "均匀平均忽略参数重要性 → 按 Fisher 信息或回归闭式解加权", "优于简单平均", BLUE),
    ("Model Soups 2022", "多组超参只挑一个、其余浪费 → 同底座微调结果 greedy 平均", "ViT-G ImageNet 约 90.9%，零推理成本", GREEN),
    ("任务向量 / TIES / DARE", "直接相加互相干扰 → 加减 τ；裁剪 + 符号表决；随机丢 90% 再放大", "多任务合并明显优于平均", ORANGE),
    ("进化搜索 / Model Stock 2024", "合并系数靠手调、要很多模型 → 进化算法搜配方；几何关系估中心", "跨语言合并；更省模型数", PURPLE),
    ("MOPD 2026", "强异构 RL 专家权重融合互相抵消 → 学生在线采样、专家逐 token 打分", "28 个专家近零损失合一", RED)])
y = y0 + H7 + 20

y = lineage_panel(f, y, "PO3", "⑧")
finish(f, y, "PO3", f"账本：T=4 时“能 / 支持”{p4[1]:.2f} / {p4[2]:.2f}（算得）· R1-Distill 80 万条 · s1 1,000 · LIMO 817 · DistilBERT 小 40% 快 60% 保 97% · "
       f"正向 KL 谷里 {mass(gau(mu, sd), valley) * 100:.0f}% vs 教师 {mass(pT, valley) * 100:.1f}%（玩具）· 截断前“哒哒”一项 +10.6 · OPD ≈ RL 1/10 算力 · 救回约 300 步 · "
       "G-OPD λ 1.2–1.5（> 1.8 乱码）· MOPD > 97% token 有效 · β 0.95/0.80/0.50 线性权重 10% / 36% / 75%、方差能量 31% / 74% / 96.4% · gap 平台 −0.060 → −0.048 · "
       f"位移 0.466× / 0.464× · 前缀 10–15% GPU 时补 ≥80% gap · 全长 2.5× 仍不及 · 尾部平均 +0.5–1.5 · 合并平均保留 Linear {mean_k['Linear 平均']:.2f} → TIES {mean_k['TIES']:.2f}（玩具）· "
       "SLERP 60° 中点模长 0.866；logit、log 概率、份额、曲线为示意")

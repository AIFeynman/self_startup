"""PO3 蒸馏与模型合并（PO.7–PO.8）。
数字来自 map.json；温度 softmax、正/反向 KL 拟合、OPD / G-OPD 优势、Muon 动量权重、TIES / DARE / SLERP 玩具数值用 numpy 现算；
logit、log 概率、领域有效 token、视界曲线形状为示意，图上标出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import INK, MUTED, finish, lineage_panel, start, system_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
f, y = start("PO3", "贯穿例子：把 32B 教师（或 28 个领域专家）搬进 4B 学生——盯住回答“签收 5 天，___”这一个位置的 6 个候选词")
y = system_panel(f, y, "PO3")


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


# ================= ② 蒸馏信号 =================
H2 = 530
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

by = c + 330
hsep(by - 6)
H(60, by + 16, "同一个任务，三种“把大模型搬进小模型”的信号密度")
for i, (nm, dens, col, note) in enumerate([("RL", 1, RED, "整条回答 1 个分数"), ("OPD", 6, GREEN, "学生采样的每个 token 1 个 log 比"),
                                            ("白盒 KD", 36, BLUE, "每个 token 一整行分布")]):
    yy = by + 30 + i * 30
    N(140, yy + 14, nm, col, 11, "end", "bold")
    for j in range(36):
        f.rect(150 + j * 12, yy + 2, 10, 16, col if j < dens else "#FFFFFF", col if j < dens else "#E3E6EB", 0.6, 1, op=0.75 if j < dens else 1)
    N(590, yy + 15, note, col, 10.5, weight="bold")
N(840, by + 60, "格子数为示意（6 个 token、|V| 截成 6）", MUTED, 10)
y = y0 + H2 + 20

# ================= ③ KL 方向 =================
H3 = 370
y0 = y
c = f.section(y, H3, "③ 散度方向决定学生学成什么样：正向 KL 摊开盖住两个峰（在谷里胡编），反向 KL 只抓一个峰", "PO.7.4")
xg = np.linspace(0, 10, 501)
dx = xg[1] - xg[0]


def gau(m, s):
    g = np.exp(-(xg - m) ** 2 / (2 * s * s))
    return g / (g.sum() * dx)


pT = 0.6 * gau(3, 0.7) + 0.4 * gau(7, 0.7)
mu = float((xg * pT).sum() * dx)
sd = float(math.sqrt(((xg - mu) ** 2 * pT).sum() * dx))
best = None
for m in np.linspace(1, 9, 81):
    for s in np.linspace(0.3, 3, 28):
        q = gau(m, s)
        kl = float((q * np.log((q + 1e-300) / (pT + 1e-300))).sum() * dx)
        if best is None or kl < best[0]:
            best = (kl, m, s)
qF, qR = gau(mu, sd), gau(best[1], best[2])
valley = (xg > 4.5) & (xg < 5.5)
mF, mR, mT = (float(q[valley].sum() * dx) for q in (qF, qR, pT))
for k, (nm, q, col, note) in enumerate([("正向 KL(p‖q)：覆盖均值", qF, RED, f"谷里（4.5–5.5）放了 {mF * 100:.0f}% 概率，教师只有 {mT * 100:.1f}%"),
                                         ("反向 KL(q‖p)：寻模", qR, GREEN, f"落在主峰 μ = {best[1]:g}，谷里只 {mR * 100:.1f}%")]):
    PX, PY, PW, PH = 70 + k * 540, c + 30, 460, 130
    H(PX, c + 8, nm, col, 12)
    axes(PX, PY, PW, PH)
    pk = max(pT.max(), qF.max(), qR.max())
    pts_ = [(PX + PW * v / 10, PY + PH - PH * float(t) / pk) for v, t in zip(xg[::5], pT[::5])]
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts_) + f" L{PX + PW} {PY + PH} L{PX} {PY + PH} Z", "none", 0, KIND["gray"][0])
    poly(pts_, GRAY, 1.6)
    poly([(PX + PW * v / 10, PY + PH - PH * float(t) / pk) for v, t in zip(xg[::5], q[::5])], col, 2.2)
    f.rect(PX + PW * 0.45, PY, PW * 0.1, PH, "#FDE2E1", "none", 0, 0, op=0.35)
    N(PX + 4, PY + PH + 18, "灰 = 教师（两个峰：“可以退” / “能退”）", MUTED, 10)
    N(PX + 4, PY + PH + 36, note, col, 10.5, weight="bold")
N(70, c + 236, "反向 KL = E_{y~学生}[log q − log p]：只在学生自己会说的话上向教师看齐（MiniLLM）", MUTED, 10.5)
f.chain(70, c + 252, ["正向 KL", "GKD / DistiLLM 插值", "反向 KL", "截断反向 KL + Top-K 支撑 + 特殊 token 掩码"], DARK, 16, 10.5)
N(70, c + 300, "左右两图为一维玩具分布（numpy 拟合高斯学生）；生产 OPD 用截断版防长尾 token 梯度尖峰", MUTED, 10)
y = y0 + H3 + 20

# ================= ④ OPD =================
H4 = 500
y0 = y
c = f.section(y, H4, "④ OPD：学生自己采样，教师逐 token 打分 log π_{T} − log π_{S}；约 1/10 RL 算力打平 RL", "PO.7.5 · PO.7.6 · PO.7.7")
st = ["亲", "签收", "7", "天", "可以", "退"]
lS = np.array([-0.9, -0.4, -1.1, -0.1, -0.5, -0.2])
lT = np.array([-2.3, -0.3, -4.0, -0.1, -0.4, -0.2])
lB = np.array([-1.5, -0.6, -1.0, -0.2, -0.9, -0.3])
A = lT - lS
H(60, c + 8, "学生采样一句（把“5 天”说成了“7 天”），教师在同一前缀上打分（log 概率示意）")
OX, OW = 190, 92
for i, t in enumerate(st):
    cell(OX + i * OW, c + 24, OW - 8, 26, t, "emb", RED if t == "7" else INK, 12, hot=t == "7")
for r_, (nm, vals, kind) in enumerate([("log π_{S}", lS, "gray"), ("log π_{T}", lT, "ffn")]):
    yy = c + 58 + r_ * 30
    H(OX - 10, yy + 17, nm, INK, 11, "end")
    for i, v in enumerate(vals):
        cell(OX + i * OW, yy, OW - 8, 24, f"{v:g}", kind, INK, 10.5, weight="normal")
yy = c + 124
H(OX - 10, yy + 20, "优势 A_{t}", GREEN, 11.5, "end")
for i, a in enumerate(A):
    col = GREEN if a > 0.05 else (RED if a < -0.05 else GRAY)
    hh = min(abs(a), 3) * 14
    base = yy + 18
    f.rect(OX + i * OW + 22, base - hh if a > 0 else base, OW - 52, max(hh, 1.5), col, "none", 0, 2, op=0.85)
    N(OX + i * OW + (OW - 8) / 2, (base - hh - 4) if a >= 0 else base + hh + 13, f"{a:+.1f}" if abs(a) > 0.05 else "0", col, 10.5, "middle", "bold")
f.line(OX, yy + 18, OX + 6 * OW, yy + 18, "#C3C9D3")
N(OX + 6 * OW + 4, c + 132, "“7”被狠罚 −2.9", RED, 10.5, weight="bold")
N(OX + 6 * OW + 4, c + 150, "“亲”−1.4：教师不爱这口癖", RED, 10.5)
N(OX + 6 * OW + 4, c + 168, "其余 ≈ 0：已学会", GRAY, 10.5)
N(60, c + 226, "前缀是学生自己的 → 消除暴露偏差；监督落到每个 token → 比 RL 的一个终局分稠密得多", INK, 10.5, weight="bold")
f.verdict(60, c + 250, True, "Qwen3 strong-to-weak：小模型效果超过直接 RL，GPU 时约 RL 的 1/10", 10.5)
f.verdict(60, c + 274, True, "训傻了的模型：原版 Instruct 当教师、200–1000 条 prompt、约 300 步救回", 10.5)
N(60, c + 296, "失效修复：Top-K 支撑 · 截断反向 KL · 特殊 token 掩码；GKDTrainer / 异步 Teacher Server", MUTED, 10)

sy = c + 320
hsep(sy - 8)
H(60, sy + 12, "自蒸馏：教师 = 看到单测报错的自己")
cell(60, sy + 26, 150, 26, "x + 特权上下文 c", "ffn", INK, 10.5)
f.arrow(212, sy + 39, 240, sy + 39, BLUE, 1.3)
cell(244, sy + 26, 106, 26, "sg π_{θ}(·|x, c)", "ffn", INK, 10.5)
cell(60, sy + 62, 150, 26, "x（看不到 c）", "gray", INK, 10.5)
f.arrow(212, sy + 75, 240, sy + 75, GREEN, 1.3)
cell(244, sy + 62, 106, 26, "π_{θ}(·|x)", "idx", INK, 10.5)
f.curve(352, sy + 39, 352, sy + 75, bend=-26, color=GREEN, sw=1.4)
N(390, sy + 60, "KL 拉齐", GREEN, 10.5, weight="bold")
N(60, sy + 108, "0/1 稀疏奖励 → 逐 token 稠密梯度；必须剥掉“根据参考答案”等泄露话术", MUTED, 10)

GX = 600
vsep(GX - 20, sy, y0 + H4 - 16)
H(GX, sy + 12, "G-OPD 外推：A^{λ} = λ(log π_{T} − log π_{base}) + (log π_{base} − log π_{S})")
for r_, lam in enumerate([1.0, 1.5]):
    Av = lam * (lT - lB) + (lB - lS)
    yy = sy + 28 + r_ * 30
    N(GX + 50, yy + 15, f"λ = {lam:g}", GREEN if lam == 1.5 else INK, 10.5, "end", "bold")
    for i, a in enumerate(Av):
        cell(GX + 58 + i * 58, yy, 54, 22, f"{a:+.2f}", "idx" if a > 0.05 else ("attn" if a < -0.05 else "gray"), INK, 10)
N(GX, sy + 106, "λ > 1：沿“教师比底座好”的方向多走一步；生产 1.2–1.5，> 1.8 放大噪声出乱码", MUTED, 10)
y = y0 + H4 + 20

# ================= ⑤ MOPD =================
H5 = 420
y0 = y
c = f.section(y, H5, "⑤ MOPD：28 个冻结专家只给学生采样的 token 打分，Δ_{t} 裁剪后当优势、不归一化，用 CISPO 更新", "PO.7.8 · PO.7.9")
H(60, c + 8, "一条学生轨迹按领域路由给对应专家（M4）")
cell(60, c + 30, 110, 60, "学生 rollout", "emb", INK, 11.5)
f.arrow(172, c + 60, 210, c + 60, INK, 1.4, "路由", 10)
dom_cols = [BLUE] * 9 + [ORANGE] * 6 + [PURPLE] * 13
for i in range(28):
    r_, cc = divmod(i, 7)
    hot = i == 3
    f.rect(214 + cc * 22, c + 24 + r_ * 18, 18, 14, dom_cols[i], RED if hot else "none", 1.6 if hot else 0, 2, op=1 if hot else 0.35)
N(214, c + 112, "28 个冻结专家：只做批量 prefill", MUTED, 10)
N(214, c + 126, "看到同一上下文", MUTED, 10)
f.arrow(370, c + 60, 404, c + 60, INK, 1.4)
dl = [0.9, 1.6, -0.3, 2.8, -2.5, 0.4]
cp, cm = 2.0, 1.0
N(410, c + 22, "Δ_{t} = log π_{E} − log π_{roll}（示意）", INK, 10.5, weight="bold")
for i, v in enumerate(dl):
    cl = max(-cm, min(cp, v))
    hot = cl != v
    cell(410 + i * 52, c + 30, 48, 24, f"{v:+.1f}", "gray", INK, 10.5)
    f.arrow(434 + i * 52, c + 56, 434 + i * 52, c + 70, GRAY, 1)
    cell(410 + i * 52, c + 72, 48, 24, f"{cl:+.1f}", "idx" if cl > 0 else "attn", RED if hot else INK, 10.5, hot=hot)
N(410, c + 112, f"不对称裁剪 [−{cm:g}, +{cp:g}]（界为示意），红框 = 被截", RED, 10, weight="bold")
f.arrow(726, c + 84, 760, c + 84, GREEN, 1.4)
cell(764, c + 70, 90, 28, "CISPO", "idx", GREEN, 12)
N(764, c + 118, "IS 权重单侧上界截断", MUTED, 10)
f.verdict(880, c + 40, True, "不要专家 rollout", 10.5)
f.verdict(880, c + 62, True, "不要全词表 logits", 10.5)
f.verdict(880, c + 84, True, "不要结果奖励", 10.5)
f.verdict(880, c + 106, True, "> 97% 生成 token 有效", 10.5)

ny = c + 156
hsep(ny - 8)
H(60, ny + 12, "为什么不归一化：两个领域离专家的差距本来就不一样（示意）")
for i, (nm, v1, v2, col) in enumerate([("Coding（离专家远）", 0.8, 1.0, BLUE), ("写作（快学会了）", 0.05, 1.0, PURPLE)]):
    yy = ny + 30 + i * 30
    N(200, yy + 14, nm, col, 10.5, "end", "bold")
    f.rect(208, yy + 2, v1 * 200, 16, col, "none", 0, 2, op=0.85)
    N(214 + v1 * 200, yy + 14, f"Δ 均值 {v1:g}", col, 10.5, weight="bold")
    f.rect(500, yy + 2, v2 * 100, 16, col, "none", 0, 2, op=0.4)
N(208, ny + 102, "原始 Δ：真实差距保留 ✓", GREEN, 10.5, weight="bold")
N(500, ny + 102, "批内标准化后：都被拉到同尺度 ✗", RED, 10.5, weight="bold")

EX = 690
vsep(EX - 20, ny, y0 + H5 - 16)
H(EX, ny + 12, "采样频率 ≠ 训练影响力（示意）")
for i, (nm, parts) in enumerate([("采样份额", [(40, BLUE, "Coding 40%"), (30, ORANGE, "Agent 30%"), (30, PURPLE, "其他 30%")]),
                                  ("进梯度的 token", [(55, BLUE, "55%"), (30, ORANGE, "30%"), (15, PURPLE, "15%")])]):
    yy = ny + 30 + i * 32
    N(EX + 96, yy + 15, nm, INK, 10.5, "end")
    f.stacked(EX + 102, yy, 340, 22, parts, show_pct=False)
N(EX, ny + 108, "失败、截断、过滤吃掉轨迹；长轨迹领域贡献更多 token", MUTED, 10)
H(EX, ny + 138, "入口权重看四个信号", INK, 11.5)
f.chain(EX, ny + 150, ["本域提升", "OOD", "token 效率", "吸收所需梯度预算"], DARK, 12, 10)
N(EX, ny + 200, "各领域推理力度比例单独配", MUTED, 10)
N(60, ny + 140, "Forge V2：3T 规模只用采样 token 监督即达专家水平；top-k 匹配、优势归一化等消融收益有限", MUTED, 10)
N(60, ny + 160, "课程 21 对照组：std（批内标准化）、noclip、fullkl（GKD 式全词表，每步更慢）", MUTED, 10)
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

# ================= ⑦ 合并 =================
H7 = 450
y0 = y
c = f.section(y, H7, "⑦ 模型合并：同底座小漂移零算力合并（平均 / 任务向量 / TIES / DARE / SLERP）；强异构 RL 专家要 MOPD",
              "PO.8.1 · PO.8.2 · PO.8.3 · PO.8.4")
H(60, c + 8, "尾部 checkpoint 平均（示意）")
PX, PY, PW, PH = 70, c + 26, 300, 110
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
N(60, c + 160, "最后一步撞上抖动可白丢约 1.2 个点；尾部多点平均稳涨 0.5–1.5", INK, 10, weight="bold")
f.verdict(60, c + 182, False, "跨大阶段（高 lr 早期 + 末期）硬平均", 10.5)
N(60, c + 202, "EMA 要多一份 FP32 权重；SWA 离线平均已存的点", MUTED, 10)

GX = 430
vsep(GX - 20, c + 4, c + 214)
H(GX, c + 8, "几何：Linear 会缩短，SLERP 沿球面保模长")
cx_, cy_, R_ = GX + 80, c + 180, 125
f.path(f"M{cx_ + R_ * math.cos(math.radians(30)):.1f} {cy_ - R_ * math.sin(math.radians(30)):.1f} A {R_} {R_} 0 0 0 "
       f"{cx_ + R_ * math.cos(math.radians(110)):.1f} {cy_ - R_ * math.sin(math.radians(110)):.1f}", "#C3C9D3", 1, dash=True)
a1, a2 = math.radians(40), math.radians(100)
p1_ = (cx_ + R_ * math.cos(a1), cy_ - R_ * math.sin(a1))
p2_ = (cx_ + R_ * math.cos(a2), cy_ - R_ * math.sin(a2))
mid = ((p1_[0] + p2_[0]) / 2, (p1_[1] + p2_[1]) / 2)
am = (a1 + a2) / 2
ps_ = (cx_ + R_ * math.cos(am), cy_ - R_ * math.sin(am))
for (px_, py_), col, lab in [(p1_, BLUE, "θ_{1}"), (p2_, ORANGE, "θ_{2}"), (ps_, GREEN, "SLERP"), (mid, RED, "Linear")]:
    f.arrow(cx_, cy_, px_, py_, col, 1.6)
f.line(p1_[0], p1_[1], p2_[0], p2_[1], RED, 0.8, dash=True)
N(p1_[0] + 6, p1_[1] + 12, "θ_{1}", BLUE, 11, weight="bold")
N(p2_[0] - 6, p2_[1], "θ_{2}", ORANGE, 11, "end", "bold")
N(ps_[0], ps_[1] - 8, "SLERP（模长 1）", GREEN, 10.5, "middle", "bold")
shrink = math.cos((a2 - a1) / 2)
N(mid[0] - 8, mid[1] + 20, f"Linear 模长 {shrink:.2f}", RED, 10.5, "end", "bold")
N(GX + 250, c + 60, "夹角 60°：", INK, 10.5, weight="bold")
N(GX + 250, c + 78, f"中点模长 cos30° = {shrink:.3f}", RED, 10.5)
N(GX + 250, c + 96, "→ 能力被稀释", RED, 10.5)
N(GX + 250, c + 124, "SLERP 只能两两合；", MUTED, 10)
N(GX + 250, c + 140, "Long2Short 网格搜", MUTED, 10)
N(GX + 250, c + 156, "α ∈ [0.2, 0.8]", MUTED, 10)

TX = 820
vsep(TX - 20, c + 4, c + 214)
H(TX, c + 8, "TIES：3 个任务向量 × 8 维（玩具）")
taus = np.array([[0.8, -0.1, 0.3, -0.6, 0.05, 0.4, -0.2, 0.02], [0.5, 0.2, -0.7, -0.4, 0.1, -0.05, 0.6, 0.03],
                 [-0.3, 0.05, 0.2, -0.5, 0.7, 0.1, -0.1, -0.02]])
keep = 3
tr = np.zeros_like(taus)
for i, t in enumerate(taus):
    idx = np.argsort(-np.abs(t))[:keep]
    tr[i, idx] = t[idx]
gam = np.sign(tr.sum(0))
ties = []
for j in range(8):
    v = [tr[i, j] for i in range(3) if tr[i, j] != 0 and np.sign(tr[i, j]) == gam[j]]
    ties.append(float(np.mean(v)) if v else 0.0)
lin = taus.mean(0)
CW_ = 36
for i in range(3):
    N(TX + 22, c + 40 + i * 24, f"τ_{{{i + 1}}}", INK, 10.5, "end", "bold")
    for j in range(8):
        v = tr[i, j]
        col = (62, 154, 92) if v > 0 else (217, 45, 32)
        f.rect(TX + 28 + j * CW_, c + 26 + i * 24, CW_ - 3, 20, f"rgba{(*col, round(min(1, abs(v)) * 0.8 + 0.1, 2))}" if v else "#FFFFFF",
               "#C3C9D3", 0.6, 2)
        if v:
            f.text(TX + 28 + j * CW_ + (CW_ - 3) / 2, c + 40 + i * 24, f"{v:+.1f}", 9, "middle", "bold", "#FFFFFF" if abs(v) > 0.45 else INK, halo=False)
N(TX, c + 112, "① 每个只留幅值前 3（原配方 20%）② 按和的符号表决", MUTED, 10)
N(TX, c + 126, "③ 只平均同号的", MUTED, 10)
for r_, (nm, vals, col) in enumerate([("Linear", lin, RED), ("TIES", ties, GREEN)]):
    yy = c + 138 + r_ * 26
    N(TX + 22, yy + 14, nm, col, 10, "end", "bold")
    for j, v in enumerate(vals):
        cell(TX + 28 + j * CW_, yy, CW_ - 3, 20, f"{v:+.2f}".replace("+0.00", "0"), "idx" if r_ else "attn", INK, 8.5, weight="normal")
N(TX, c + 204, f"第 1 维：Linear {lin[0]:+.2f} vs TIES {ties[0]:+.2f}（负号那票被否决）", GREEN, 10, weight="bold")

by = c + 236
hsep(by - 8)
H(60, by + 12, "DARE：随机丢 90% 增量，剩下 ×10 放大（density 别低于 0.2）")
rng2 = np.random.default_rng(7)
dvec = np.round(rng2.normal(0, 0.3, 20), 2)
mask = np.zeros(20, bool)
mask[[3, 14]] = True
for j in range(20):
    f.rect(60 + j * 24, by + 28, 21, 18, KIND["ffn"][0], BLUE, 0.6, 2)
    if mask[j]:
        f.rect(60 + j * 24, by + 56, 21, 18, BLUE, "none", 0, 2, op=0.85)
        f.text(60 + j * 24 + 10.5, by + 69, "×10", 8.5, "middle", "bold", "#FFFFFF", halo=False)
    else:
        f.rect(60 + j * 24, by + 56, 21, 18, "#FFFFFF", "#E3E6EB", 0.6, 2)
N(546, by + 41, "τ（20 维）", BLUE, 10.5, weight="bold")
N(546, by + 69, "τ′ = m ⊙ τ / (1 − p)，p = 0.9", BLUE, 10.5, weight="bold")
N(60, by + 96, "期望不变、冗余去掉；常组合成 DARE-TIES（mergekit）；合并后接 100–300 步低 lr cooldown", MUTED, 10)

MX = 820
vsep(MX - 20, by, y0 + H7 - 16)
H(MX, by + 12, "边界：合并 vs MOPD（M4 课 21）")
f.verdict(MX, by + 38, True, "同源小漂移、3–6 个业务：TIES / DARE-TIES", 10.5)
f.verdict(MX, by + 62, False, "RL 专家：更新稀疏、方向各异，平均互相抵消", 10.5)
f.verdict(MX, by + 86, True, "28 个强异构 RL 专家：MOPD 近零损失合一", 10.5)
f.verdict(MX, by + 110, False, "扩了 special token：先对齐 embed / lm_head", 10.5)
N(MX, by + 136, "任务向量 τ = θ_{ft} − θ_{base}；减 τ 可遗忘有害行为", MUTED, 10)
N(60, by + 120, "Model Soups：同底座多组超参微调直接平均，ViT-G 上 ImageNet top-1 约 90.9%、推理零额外成本", MUTED, 10)
N(60, by + 140, "前提：线性模式连通——同底座分叉的模型之间插值路径上 loss 不升", MUTED, 10)
y = y0 + H7 + 20

y = lineage_panel(f, y, "PO3", "⑧")
finish(f, y, "PO3", f"账本：T=4 时“能 / 支持”{p4[1]:.2f} / {p4[2]:.2f}（算得）· R1-Distill 80 万条 · s1 1,000 · LIMO 817 · DistilBERT 小 40% 快 60% 保 97% · "
       f"正向 KL 谷里 {mF * 100:.0f}% vs 教师 {mT * 100:.1f}%（玩具）· OPD ≈ RL 1/10 算力 · 救回约 300 步 · G-OPD λ 1.2–1.5（> 1.8 乱码）· "
       "MOPD > 97% token 有效 · β 0.95/0.80/0.50 线性权重 10% / 36% / 75%、方差能量 31% / 74% / 96.4% · gap 平台 −0.060 → −0.048 · 位移 0.466× / 0.464× · "
       "前缀 10–15% GPU 时补 ≥80% gap · 全长 2.5× 仍不及 · 尾部平均 +0.5–1.5 · DARE p=0.9 · SLERP 60° 中点模长 0.866；logit、log 概率、Δ、份额、曲线为示意")

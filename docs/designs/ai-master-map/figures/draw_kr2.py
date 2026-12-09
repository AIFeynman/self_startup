"""KR2 知识与事实性：知识编辑、幻觉、引用与校准。
数字照抄 map.json（KR.5–KR.7）；因果追踪热力、FFN/ROME 玩具矩阵、采样答案、训练曲线、logit、校准分箱为示意，分数用代码算。"""
import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403
from mapfig import INK, MUTED, start, system_panel, lineage_panel, finish
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK

GRAY = "#8A94A6"
f, y = start("KR2", "贯穿例子：一条事实“埃菲尔铁塔 → 位于 → 巴黎”——它存在哪、怎么改成罗马、不知道时会不会编、答案带不带出处和把握")
y = system_panel(f, y, "KR2")


def sub(x, yy, s, col=INK, size=12.5):
    f.text(x, yy, s, size, "start", "bold", col)


def note(x, yy, s, col=MUTED, size=10.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "normal", col)


def vline(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def softmax(z):
    m = max(z)
    e = [math.exp(v - m) for v in z]
    s = sum(e)
    return [v / s for v in e]


def mv(M, v):
    return [sum(a * b for a, b in zip(r, v)) for r in M]


VOC = ["巴黎", "罗马", "伦敦"]

# ================= ② 知识在哪、怎么改 =================
H2 = 420
c = f.section(y, H2, "② 事实存在中层 MLP：键匹配“铁塔”、值写出“巴黎”；ROME 只沿这把键的方向改一个秩一，别的键不受影响",
              "KR.5.1 · KR.5.2")
sub(60, c + 8, "因果追踪：主语加噪后，恢复哪格激活最能救回“巴黎”")
toks = ["The", "E", "iffel", "Tower", "is", "located", "in"]
NL = 12
vals = []
for li in range(NL):
    for ti in range(len(toks)):
        v = 0.04
        if ti == 3:
            v += 0.9 * math.exp(-((li - 4.5) / 2.0) ** 2)
        if ti == 6:
            v += 0.8 * (li / (NL - 1)) ** 2
        vals.append(v)
HX, HY = 110, c + 26
f.cells(HX, HY, vals, cw=30, ch=17, color=(217, 45, 32), vmax=1.0, cols=len(toks), hot={li * 7 + 3 for li in (4, 5)})
for ti, t in enumerate(toks):
    f.text(HX + ti * 31 + 15, HY + NL * 18 + 14, t, 9.5, "middle", "bold" if ti == 3 else "normal", RED if ti == 3 else MUTED)
for li in (0, 4, 8, 11):
    f.text(HX - 6, HY + li * 18 + 13, f"层 {li * 4}", 9.5, "end", color=MUTED)
f.text(HX + 3 * 31 + 15, HY + NL * 18 + 32, "↑ 主语末 token × 中层 MLP", 10.5, "middle", "bold", RED)
note(60, c + 300, "48 层示意；深色 = 恢复效果大", MUTED, 10)
note(60, c + 318, "知识神经元：积分梯度定位到单个神经元", MUTED, 10)
note(60, c + 336, "因果追踪定位到层 × 位置 → 告诉 ROME 改哪层", MUTED, 10)
vline(345, c + 2, c + H2 - 70)

# FFN = KV
FX = 365
sub(FX, c + 8, "FFN = 键值记忆：Σ f(k_{i}ᵀx)·v_{i}")
acts = [2.1, 0.0, 0.3, 0.0]
V = [[1.2, 0, 0], [0, 1, 0], [0.2, 0.1, 0.5], [0, 0, 1]]
out = [sum(acts[i] * V[i][j] for i in range(4)) for j in range(3)]
f.vec(FX + 10, c + 40, n=4, kind="emb", cell=22, vertical=True, name="x")
for i in range(4):
    yy = c + 30 + i * 46
    f.arrow(FX + 34, c + 84, FX + 76, yy + 12, GRAY, 1)
    f.rect(FX + 80, yy, 44, 24, "#FDEBD3", ORANGE, 1, 4)
    f.text(FX + 102, yy + 16, f"k_{{{i + 1}}}", 11, "middle", "bold")
    on = acts[i] > 0
    f.text(FX + 134, yy + 16, f"{acts[i]:g}", 11, "start", "bold", RED if acts[i] > 1 else (INK if on else MUTED))
    f.vec(FX + 162, yy + 2, V[i], kind="ffn" if on else "gray", cell=22, fmt="{:g}")
    if on:
        f.arrow(FX + 230, yy + 12, FX + 262, c + 102, BLUE, 1.1)
f.text(FX + 173, c + 22, "v_{i}：巴黎 罗马 伦敦", 9.5, "start", "bold", MUTED)
f.plus(FX + 274, c + 104)
f.vec(FX + 290, c + 92, [round(v, 2) for v in out], kind="ffn", cell=26, hot={0})
f.text(FX + 290, c + 136, "→ 巴黎", 12, "start", "bold", BLUE)
note(FX, c + 232, "键匹配“铁塔”模式 → 激活 2.1 → 把“巴黎”的值加进残差", INK, 10.5)
note(FX, c + 250, "浅层键 ≈ n-gram，深层键 ≈ 语义；数值示意", MUTED, 10)
vline(720, c + 2, c + H2 - 70)

# ROME
RX = 740
sub(RX, c + 8, "ROME：Ŵ = W + (v* − Wk*)(C⁻¹k*)ᵀ / ((C⁻¹k*)ᵀk*)")
W = [[1, 0.8, 0.5, 0.7], [0, 0, 0, 0.2], [0.2, 0.2, 0.2, 0.2]]
ks = [1, 0, 1, 0]
kn = [0, 1, 0, 1]
vstar = [0.0, 1.5, 0.4]
Wk = mv(W, ks)
r = [a - b for a, b in zip(vstar, Wk)]
nrm = sum(v * v for v in ks)
W2 = [[W[i][j] + r[i] * ks[j] / nrm for j in range(4)] for i in range(3)]
rows_ = [("k* 铁塔", ks, "emb"), ("k' 卢浮宫", kn, "gray")]
for k, (nm, kv, kd) in enumerate(rows_):
    yy = c + 34 + k * 116
    f.text(RX + 64, yy + 15, nm, 11, "end", "bold")
    f.vec(RX + 70, yy, kv, kind=kd, cell=20)
    before = mv(W, kv)
    after = mv(W2, kv)
    for j, (lab, vv, col) in enumerate([("改前 W·k", before, GRAY), ("改后 Ŵ·k", after, GREEN if k == 0 else BLUE)]):
        y2 = yy + 30 + j * 36
        f.text(RX + 64, y2 + 15, lab, 10, "end", "bold", col)
        hot = {max(range(3), key=lambda i: vv[i])}
        f.vec(RX + 70, y2, [round(v, 2) for v in vv], kind="ffn", cell=30, hot=hot)
        f.text(RX + 166, y2 + 15, VOC[max(range(3), key=lambda i: vv[i])], 11.5, "start", "bold", col)
f.text(RX + 230, c + 98, "→ 罗马", 13, "start", "bold", GREEN)
f.text(RX + 230, c + 214, "k*·k' = 0 → 不变", 11, "start", "bold", BLUE)
f.text(RX, c + 270, "ΔW = (v* − Wk*)k*ᵀ / ‖k*‖²：秩一更新，只动 k* 方向", 10.5, "start", "bold", INK)
note(RX, c + 288, "玩具里取 C = I；真实 C = KKᵀ 来自大量文本的键协方差", MUTED, 10)
note(RX, c + 306, "MEMIT：残差分摊到多层，一次 1 万条", DARK, 10.5)
note(RX, c + 324, "k* = 主语末 token 的 MLP 输入，v* 由梯度优化得到", MUTED, 10)
y = y + H2 + 20

# ================= ③ 编辑评测与连续编辑 =================
H3 = 400
c = f.section(y, H3, "③ 编辑评测：改对这一问不够——换问法要跟着变、邻居不能动、多跳推论也得变；连续改上千条，改原处的方法会崩",
              "KR.5.4 · KR.5.3 · KR.5.2")
sub(60, c + 8, "编辑“埃菲尔铁塔 → 罗马”后，四类探针")
probes = [("可靠性", "埃菲尔铁塔位于？", "罗马", True, "CounterFact / zsRE"),
          ("泛化", "埃菲尔铁塔所在的城市是？", "罗马", True, "改写问法"),
          ("局部性", "卢浮宫位于？", "巴黎", True, "邻近主语不能动"),
          ("多跳", "铁塔所在城市属于哪国？", "法国", False, "MQuAKE：应答意大利")]
for k, (nm, qq, ans, ok, why) in enumerate(probes):
    yy = c + 24 + k * 44
    f.text(130, yy + 18, nm, 11.5, "end", "bold", INK)
    f.rect(140, yy + 2, 200, 24, "#F6F7F9", GRAY, 1, 5)
    f.text(148, yy + 18, qq, 10.5, "start", "normal", INK)
    f.arrow(344, yy + 14, 370, yy + 14, INK, 1.2)
    f.rect(374, yy + 2, 50, 24, "#DFF3E4" if ok else "#FDE2E1", GREEN if ok else RED, 1.4, 5)
    f.text(399, yy + 18, ans, 11, "middle", "bold", GREEN if ok else RED)
    f.verdict(432, yy + 18, ok, why, 10.5)
note(60, c + 206, "RippleEdits：改了 A 的配偶，配偶的属性也要随之变（逻辑涟漪）", MUTED, 10)
f.text(60, c + 226, "✗ 只报可靠性会严重高估：局部性与多跳必须同时报", 11, "start", "bold", RED)
vline(610, c + 2, c + H3 - 70)
# 连续编辑曲线
GX, GY, GW, GH = 680, c + 40, 300, 170
sub(630, c + 8, "连续编辑 N 条后，通用能力还剩多少（曲线示意）")
f.line(GX, GY + GH, GX + GW, GY + GH, GRAY, 1)
f.line(GX, GY, GX, GY + GH, GRAY, 1)
for i, lab in enumerate(["1", "10", "100", "1k", "10k"]):
    xx = GX + i * GW / 4
    f.line(xx, GY + GH, xx, GY + GH + 4, GRAY, 1)
    note(xx, GY + GH + 16, lab, MUTED, 9.5, "middle")
note(GX + GW / 2, GY + GH + 32, "顺序编辑条数（log）", MUTED, 9.5, "middle")
f.text(GX - 8, GY + GH / 2, "通用能力", 9.5, "middle", color=MUTED, rotate=-90)
curves = [([(0, .95), (1, .93), (2, .8), (2.6, .4), (3, .1)], RED, "ROME / MEMIT：崩溃"),
          ([(0, .95), (1, .95), (2, .93), (3, .88), (4, .82)], GREEN, "AlphaEdit"),
          ([(0, .95), (1, .95), (2, .94), (3, .92), (3.6, .9)], BLUE, "GRACE / WISE")]
for k, (pts, col, lab) in enumerate(curves):
    d = "M" + " L".join(f"{GX + px * GW / 4:.1f} {GY + GH - py * GH:.1f}" for px, py in pts)
    f.path(d, col, 2)
    lx, ly = pts[-1]
    f.text(GX + lx * GW / 4 + 6, GY + GH - ly * GH + (4 if k != 2 else -6) + (12 if k == 1 else 0), lab, 10.5, "start", "bold", col)
sub(630, c + 262, "改在原处 vs 原处不动", size=11.5)
f.chain(630, c + 274, ["ROME / MEND：改 W", "泛化好", "易累积损伤"], RED, 18, 10.5)
f.chain(630, c + 304, ["SERAC / GRACE：路由到外挂记忆", "局部性好、可撤销"], GREEN, 18, 10.5)
y = y + H3 + 20

# ================= ④ 幻觉从哪来 =================
H4 = 350
c = f.section(y, H4, "④ 幻觉的两个推手：SFT 里塞进模型不知道的答案，学会后更爱编；二元判分下乱猜比说“不知道”得分高",
              "KR.5.5 · KR.6.1")
GX, GY, GW, GH = 100, c + 40, 330, 170
sub(60, c + 8, "SFT 拟合曲线（Gekhman 2024，形状示意）")
f.line(GX, GY + GH, GX + GW, GY + GH, GRAY, 1)
f.line(GX, GY, GX, GY + GH, GRAY, 1)
note(GX + GW, GY + GH + 14, "训练轮数 →", MUTED, 9.5, "end")
cv = [([(0, .1), (.15, .7), (.3, .95), (1, .98)], GREEN, "已知样本：很快拟合"),
      ([(0, .02), (.4, .15), (.7, .6), (1, .9)], ORANGE, "未知样本：学得慢"),
      ([(0, .3), (.3, .55), (.55, .52), (1, .38)], BLUE, "开发集准确率")]
for pts, col, lab in cv:
    d = "M" + " L".join(f"{GX + px * GW:.1f} {GY + GH - py * GH:.1f}" for px, py in pts)
    f.path(d, col, 2)
    f.text(GX + pts[-1][0] * GW + 6, GY + GH - pts[-1][1] * GH + 4, lab, 10.5, "start", "bold", col)
xs = GX + 0.32 * GW
f.line(xs, GY, xs, GY + GH, RED, 1.2, dash=True)
f.text(xs + 4, GY + GH - 8, "早停：未知样本拟合前", 10, "start", "bold", RED)
note(60, c + 250, "未知样本一旦学会，对已知知识的幻觉线性上升", INK, 10.5)
note(60, c + 268, "注入新知识：同一事实要多种改写；时效知识走 RAG 更便宜可撤销", MUTED, 10)
note(60, c + 286, "EntiGraph：从小语料抽实体，生成实体间关系的多样描述再续训", MUTED, 10)
vline(600, c + 2, c + H4 - 70)
# 判分激励
EX, EY, EW, EH = 680, c + 40, 260, 170
t = 0.75
pen = t / (1 - t)
sub(620, c + 8, f"期望得分 vs 把握 p：答错扣 t/(1−t) = {pen:g} 分（t = {t}）")
lo, hi = -3.0, 1.0
yv = lambda v: EY + EH - (v - lo) / (hi - lo) * EH  # noqa: E731
f.rect(EX, EY, EW, EH, "#FFFFFF", "#C3C9D3", 1)
f.line(EX, yv(0), EX + EW, yv(0), GRAY, 1, dash=True)
note(EX - 6, yv(0) + 4, "0", MUTED, 9.5, "end")
note(EX - 6, yv(1) + 8, "1", MUTED, 9.5, "end")
note(EX - 6, yv(-3), "−3", MUTED, 9.5, "end")
f.path(f"M{EX} {yv(0):.1f} L{EX + EW} {yv(1):.1f}", GRAY, 2)
f.path("M" + " L".join(f"{EX + p * EW:.1f} {yv(p - (1 - p) * pen):.1f}" for p in [i / 20 for i in range(21)]), GREEN, 2)
f.text(EX + EW + 6, yv(1) + 4, "二元判分", 10.5, "start", "bold", GRAY)
f.text(EX + EW * 0.8, yv(-0.7), "阈值判分", 10.5, "start", "bold", GREEN)
p0 = 0.4
f.dot(EX + p0 * EW, yv(p0), 5, GRAY, GRAY)
f.dot(EX + p0 * EW, yv(p0 - (1 - p0) * pen), 5, RED, RED)
f.text(EX + p0 * EW - 6, yv(p0) - 8, f"p = {p0}：猜得 +{p0}", 10, "end", "bold", GRAY)
f.text(EX + p0 * EW + 8, yv(p0 - (1 - p0) * pen) + 4, f"猜得 {p0 - (1 - p0) * pen:+.1f} → 该弃答（0 分）", 10, "start", "bold", RED)
f.line(EX + t * EW, EY, EX + t * EW, EY + EH, GREEN, 1, dash=True)
note(EX + t * EW, EY + EH + 14, f"p > {t} 才值得答", GREEN, 10, "middle")
note(620, c + 268, "Kalai 2025：只出现一次的任意事实（生日），即使数据全对，预训练也会有错误率", MUTED, 10)
note(620, c + 286, "事实性幻觉（违背世界）查外部知识；忠实性幻觉（违背输入）与上下文比对", MUTED, 10)
y = y + H4 + 20

# ================= ⑤ 检测 =================
H5 = 410
c = f.section(y, H5, "⑤ 检测：同一问采 10 次，按“意思”聚类算语义熵——意思越散越像在编；长文拆成原子事实逐条查证",
              "KR.6.3 · KR.6.2")
sub(60, c + 8, "语义熵 SE = −Σ p(c) log p(c)：先用 NLI 双向蕴含把答案聚簇")
cases = [("埃菲尔铁塔在哪？", ["巴黎"] * 7 + ["Paris", "在巴黎", "法国巴黎"], {"巴黎": 0, "Paris": 0, "在巴黎": 0, "法国巴黎": 0}),
         ("某冷门作者的生日？", ["3月2日", "5月9日", "3月2日", "1月1日", "5月9日", "7月7日", "3月2日", "5月9日", "1月1日", "9月9日"], None)]
PAL = [BLUE, ORANGE, GREEN, PURPLE, RED]
for k, (qq, samples, mp) in enumerate(cases):
    yy = c + 26 + k * 98
    f.text(60, yy + 15, qq, 11.5, "start", "bold")
    clus = [mp[s] if mp else sorted(set(samples), key=samples.index).index(s) for s in samples]
    for i, (s, cl) in enumerate(zip(samples, clus)):
        x = 200 + i * 52
        f.rect(x, yy, 48, 22, "#FFFFFF", PAL[cl % 5], 1.6, 4)
        f.text(x + 24, yy + 15, s, 9.5 if len(s) > 3 else 10.5, "middle", "bold", PAL[cl % 5])
    cnt = Counter(clus)
    ps = [v / len(samples) for v in cnt.values()]
    se = abs(-sum(p * math.log(p) for p in ps))
    lit = Counter(samples)
    tse = -sum(v / 10 * math.log(v / 10) for v in lit.values())
    f.text(200, yy + 44, f"按字面 {len(lit)} 种 → 熵 {tse:.2f}", 10.5, "start", "normal", MUTED)
    f.text(420, yy + 44, f"按意思 {len(cnt)} 簇 {sorted(cnt.values(), reverse=True)} → SE = {se:.2f}", 11.5, "start", "bold", GREEN if se < 0.5 else RED)
    f.text(760, yy + 44, "✓ 有把握" if se < 0.5 else "✗ 像在编（虚构）", 11.5, "start", "bold", GREEN if se < 0.5 else RED)
note(60, c + 226, "SelfCheckGPT：句子和其他样本不一致 → 可能是幻觉；✗ 模型稳定地给出同一个错答案时测不出；温度太低一致性虚高", MUTED, 10)
note(60, c + 244, "语义熵探针：从隐状态单次前向近似，省掉 10 次采样", MUTED, 10)
f.line(48, c + 258, 1152, c + 258, "#D5DAE1", 1, dash=True)
sub(60, c + 282, "FActScore：传记拆成原子事实，逐条用维基检索核")
facts = [("生于 1948 年", True), ("法国作家", True), ("获龚古尔奖", False), ("住在里昂", True), ("著有 3 部小说", False), ("2010 年去世", True)]
x = 60
for s_, ok in facts:
    w = text_width(s_, 10.5) + 30
    f.rect(x, c + 294, w, 24, "#DFF3E4" if ok else "#FDE2E1", GREEN if ok else RED, 1.2, 12)
    f.text(x + w / 2, c + 310, ("✓ " if ok else "✗ ") + s_, 10.5, "middle", "bold", GREEN if ok else RED)
    x += w + 8
fs = sum(ok for _, ok in facts) / len(facts)
f.text(x + 10, c + 311, f"= {sum(ok for _, ok in facts)}/6 = {fs:.2f}", 12, "start", "bold", INK)
note(60, c + 336, "知识源里没有的真事实会被判不支持 → 低估；SAFE / LongFact 用搜索自动核", MUTED, 10)
note(620, c + 336, "TruthfulQA 817 题 · 38 类常见误解 · HaluEval 测能否识别幻觉", MUTED, 10)
y = y + H5 + 20

# ================= ⑥ 缓解 =================
H6 = 420
c = f.section(y, H6, "⑥ 缓解：CoVe 独立验证每一条、DoLa 用后层减前层、VCD 用清晰图减模糊图——都在放大“真有证据”的那部分",
              "KR.6.4 · KR.6.5")
sub(60, c + 8, "CoVe：验证问题单独答，不带原回答")
names = ["A", "B", "C", "D", "E"]
wrong = {1, 3}
for i, nm in enumerate(names):
    yy = c + 26 + i * 30
    f.rect(60, yy, 70, 22, "#F6F7F9", GRAY, 1, 4)
    f.text(95, yy + 15, f"政治家 {nm}", 10, "middle", "bold")
    f.arrow(134, yy + 11, 154, yy + 11, GRAY, 1)
    f.rect(158, yy, 108, 22, "#ECE6FA", PURPLE, 1, 4)
    f.text(212, yy + 15, f"{nm} 生于哪？", 10, "middle", "bold", PURPLE)
    f.arrow(270, yy + 11, 290, yy + 11, GRAY, 1)
    ok = i not in wrong
    f.text(296, yy + 15, "纽约 ✓" if ok else "波士顿 ✗ 删", 10.5, "start", "bold", GREEN if ok else RED)
note(60, c + 186, "问“生于纽约的政治家”：5 条 → 3 条（示意）", INK, 10.5)
note(60, c + 204, "✗ 也可能修对为错 → 测修订前后净收益", RED, 10)
vline(400, c + 2, c + 240)
DX = 420
sub(DX, c + 8, "DoLa：log q_{最后层} − log q_{早层}")
tk = ["巴黎", "法国", "的", "罗马"]
qN = [0.50, 0.20, 0.20, 0.10]
qM = [0.10, 0.30, 0.50, 0.10]
con = softmax([math.log(a) - math.log(b) for a, b in zip(qN, qM)])
for k, (nm, pv, col) in enumerate([("最后层", qN, BLUE), ("早层", qM, GRAY), ("对比后", con, GREEN)]):
    yy = c + 30 + k * 62
    f.text(DX + 50, yy + 30, nm, 11, "end", "bold", col)
    f.bars(DX + 60, yy - 4, pv, labels=tk if k == 2 else (), bw=40, hmax=40, color=col, vmax=1.0, fmt="{:.2f}", gap=14)
note(DX, c + 236, "后层比前层更确定的词往往是事实；TruthfulQA +数个点，免训练", MUTED, 10)
vline(760, c + 2, c + 240)
VX = 780
sub(VX, c + 8, "VCD：(1+α)·logit(清晰图) − α·logit(加噪图)")
vt = ["狗", "飞盘", "草地"]
lc = [2.2, 1.9, 1.6]
ln = [1.0, 1.9, 0.8]
al = 1.0
lv = [(1 + al) * a - al * b for a, b in zip(lc, ln)]
for k, (nm, lg, col) in enumerate([("清晰图", lc, BLUE), ("加噪图（只剩先验）", ln, GRAY), ("VCD α = 1", lv, GREEN)]):
    yy = c + 30 + k * 40
    f.text(VX + 120, yy + 15, nm, 10.5, "end", "bold", col)
    f.vec(VX + 126, yy, [round(v, 2) for v in softmax(lg)], kind="ffn" if k != 1 else "gray", cell=40, fmt="{:.2f}", hot={1} if k else set())
for j, t_ in enumerate(vt):
    f.text(VX + 126 + j * 40 + 20, c + 26, t_, 10, "middle", "bold", RED if j == 1 else MUTED)
f.text(VX, c + 166, f"图里没有飞盘：p(飞盘) {softmax(lc)[1]:.2f} → {softmax(lv)[1]:.2f}", 11, "start", "bold", GREEN)
note(VX, c + 184, "logit 示意；OPERA 罚 beam 里过度聚集的摘要 token", MUTED, 10)
note(VX, c + 200, "RLHF-V 改参数：少量细粒度偏好显著降幻觉", MUTED, 10)
f.line(48, c + 250, 1152, c + 250, "#D5DAE1", 1, dash=True)
sub(60, c + 274, "多模态评测")
objs = [("狗", True), ("草地", True), ("飞盘", False), ("人", True), ("树", True)]
x = 160
for o, ok in objs:
    w = text_width(o, 10.5) + 22
    f.rect(x, c + 260, w, 22, "#DFF3E4" if ok else "#FDE2E1", GREEN if ok else RED, 1.2, 11)
    f.text(x + w / 2, c + 275, o, 10.5, "middle", "bold", GREEN if ok else RED)
    x += w + 6
f.text(x + 10, c + 276, "CHAIR_{i} = 不在标注里的物体 / 提到的物体 = 1/5 = 0.20", 11, "start", "bold", INK)
f.text(160, c + 310, "POPE 问“图里有没有 X”：负例按 random / popular / adversarial（常共现物体）越来越难", 10.5, "start", "normal", INK)
f.text(160, c + 330, "65M minimind-v 准确率约 0.6、yes 比例偏高", 10.5, "start", "bold", RED)
f.text(500, c + 330, "“不确定就答 no”对近满分的 Qwen3-VL 几乎无变化 → 评测集太易", 10.5, "start", "normal", INK)
y = y + H6 + 20

# ================= ⑦ 引用与校准 =================
H7 = 380
c = f.section(y, H7, "⑦ 出处与把握：每句的引用合起来要能推出这句话；说 90% 把握就该对 90%，不够就弃答或转人工",
              "KR.7.1 · KR.7.2 · KR.7.3 · KR.7.4")
sub(60, c + 8, "ALCE：NLI 查引用召回与精确率")
sents = [("s_{1} 铁塔建于 1889 年", ["1"], [True], True), ("s_{2} 高 330 米", ["1", "2"], [False, True], True),
         ("s_{3} 每年 1 亿游客", ["3"], [False], False)]
for k, (s_, cs, need, sup) in enumerate(sents):
    yy = c + 26 + k * 42
    f.rect(60, yy, 150, 26, "#DFF3E4" if sup else "#FDE2E1", GREEN if sup else RED, 1.2, 5)
    f.text(68, yy + 17, s_, 10.5, "start", "bold", INK)
    for j, (cc, nd) in enumerate(zip(cs, need)):
        x = 220 + j * 40
        f.rect(x, yy + 2, 32, 22, "#FFFFFF", GREEN if nd else RED, 1.4, 4)
        f.text(x + 16, yy + 17, f"[{cc}]", 10.5, "middle", "bold", GREEN if nd else RED)
rec = sum(s[3] for s in sents) / 3
prec_n = sum(sum(s[2]) for s in sents)
prec_d = sum(len(s[2]) for s in sents)
f.text(60, c + 160, f"引用召回 = 被支持的句 {sum(s[3] for s in sents)}/3 = {rec:.2f}", 11, "start", "bold", INK)
f.text(60, c + 180, f"引用精确率 = 必要的引用 {prec_n}/{prec_d} = {prec_n / prec_d:.2f}", 11, "start", "bold", INK)
note(60, c + 198, "s_{2} 去掉 [1] 仍被 [2] 支持 → [1] 不必要（示意）", MUTED, 10)
note(60, c + 216, "✗ 只查有没有 [n] 会严重高估；引用对 ≠ 答案对", RED, 10)
note(60, c + 234, "AttrScore：可归因 / 外推 / 矛盾", MUTED, 10)
vline(380, c + 2, c + H7 - 70)
# 可靠性图
CX0, CY0, CS = 440, c + 34, 180
sub(400, c + 8, "可靠性图：RLHF 后过度自信")
f.rect(CX0, CY0, CS, CS, "#FFFFFF", "#C3C9D3", 1)
f.line(CX0, CY0 + CS, CX0 + CS, CY0, GRAY, 1, dash=True)
confs = [0.55, 0.65, 0.75, 0.85, 0.95]
cnts = [10, 15, 20, 25, 30]
acc_r = [0.45, 0.50, 0.55, 0.62, 0.70]
acc_t = [0.52, 0.63, 0.72, 0.83, 0.91]
for accs, col in [(acc_r, RED), (acc_t, GREEN)]:
    for cf, a, n in zip(confs, accs, cnts):
        f.dot(CX0 + cf * CS, CY0 + CS - a * CS, 2 + n / 8, col, col)
n_tot = sum(cnts)
ece_r = sum(n / n_tot * abs(a - cf) for cf, a, n in zip(confs, acc_r, cnts))
ece_t = sum(n / n_tot * abs(a - cf) for cf, a, n in zip(confs, acc_t, cnts))
note(CX0 + CS / 2, CY0 + CS + 14, "置信度", MUTED, 9.5, "middle")
f.text(CX0 - 6, CY0 + CS / 2, "正确率", 9.5, "middle", color=MUTED, rotate=-90)
f.text(CX0 + CS + 8, CY0 + 120, f"RLHF 后 ECE {ece_r:.3f}", 10.5, "start", "bold", RED)
f.text(CX0 + CS + 8, CY0 + 30, f"温度缩放后 {ece_t:.3f}", 10.5, "start", "bold", GREEN)
note(400, c + 250, "点大小 = 该箱样本数（示意）；ECE = Σ |B_{b}|/n · |acc − conf|", MUTED, 10)
note(400, c + 268, "温度 0 判官：概率只剩 0 / 1 两点；口头置信度档位多但未必更准", MUTED, 10)
vline(780, c + 2, c + H7 - 70)
SX = 800
sub(SX, c + 8, "选择性预测：只答最有把握的前 c%")
pts = [(1.0, 0.30), (0.9, 0.24), (0.8, 0.17), (0.7, 0.11), (0.6, 0.07), (0.5, 0.05), (0.4, 0.04)]
GX2, GY2, GW2, GH2 = SX + 30, c + 34, 220, 120
f.rect(GX2, GY2, GW2, GH2, "#FFFFFF", "#C3C9D3", 1)
f.path("M" + " L".join(f"{GX2 + (cov - 0.4) / 0.6 * GW2:.1f} {GY2 + GH2 - r_ / 0.32 * GH2:.1f}" for cov, r_ in pts), ORANGE, 2)
cx = GX2 + (0.7 - 0.4) / 0.6 * GW2
f.dot(cx, GY2 + GH2 - 0.11 / 0.32 * GH2, 5, RED, RED)
f.text(cx + 6, GY2 + GH2 - 0.11 / 0.32 * GH2 - 8, "答 70%，错 11%", 10.5, "start", "bold", RED)
f.text(GX2 + GW2 - 6, GY2 + 62, "全答：错 30%", 10.5, "end", "bold", GRAY)
note(GX2 + GW2 / 2, GY2 + GH2 + 14, "← 覆盖率（示意）", MUTED, 9.5, "middle")
f.text(SX, c + 196, "低置信 30% → 转人工，抓回大部分错判", 10.5, "start", "bold", GREEN)
f.text(SX, c + 216, "保形预测：候选集 {巴黎, 里昂}，Pr[y ∈ C] ≥ 1 − α", 10.5, "start", "bold", PURPLE)
sub(SX, c + 246, "SimpleQA 三项分开报（比例示意）", size=11.5)
f.stacked(SX, c + 256, 320, 20, [(40, GREEN, "对 40"), (35, RED, "错 35"), (25, GRAY, "未答 25")], show_pct=False)
f.text(SX, c + 296, f"尝试题正确率 = 40/75 = {40 / 75:.2f}；总体只看 0.40", 10.5, "start", "bold", INK)
note(SX, c + 314, "4,326 题；✗ 过度弃答也是失败，回答率要同报", MUTED, 10)
y = y + H7 + 20

# ================= ⑧ 经典 vs 新 =================
rows8 = [
    ("批量编辑", "ROME：一次 1 条", "MEMIT：残差分摊多层", "一次 1 万条", "KR.5.2"),
    ("顺序编辑", "MEMIT 连续改：渐进 / 灾难遗忘", "AlphaEdit 即插即用", "稳定性显著提升", "KR.5.2"),
    ("编辑放哪", "ROME / MEND 改原参数", "SERAC 外挂记忆 + 范围分类器", "局部性与可撤销性大幅改善", "KR.5.3"),
    ("注入新知", "无监督微调灌进参数", "RAG 检索", "知识密集任务普遍更优", "KR.5.5"),
    ("无参考检测", "SelfCheckGPT 采 M 次比一致", "语义熵探针：隐状态单次前向", "成本大降", "KR.6.3"),
    ("事实性评测", "TruthfulQA 选择 / 生成", "SimpleQA 对 / 错 / 未答三项", "衡量“知道自己不知道”", "KR.6.2"),
    ("给把握", "RLHF 后的 logit", "口头置信度", "常比 logit 更校准", "KR.7.2"),
]
RH = 42
H8 = 70 + RH * len(rows8)
c = f.section(y, H8, "⑧ 经典 vs 新做法：同一个问题，换做法后改变的那一个数", "KR.5.2 · KR.5.3 · KR.5.5 · KR.6.3 · KR.6.2 · KR.7.2")
f.text(330, c + 4, "经典做法", 11.5, "middle", "bold", GRAY)
f.text(690, c + 4, "新做法", 11.5, "middle", "bold", GREEN)
for k, (qn, old, new, why, pid) in enumerate(rows8):
    yy = c + 14 + k * RH
    f.text(60, yy + 22, qn, 12, "start", "bold")
    f.rect(170, yy + 4, 290, 26, "#F6F7F9", GRAY, 1, 6)
    f.text(315, yy + 22, old, 10.5, "middle", "bold", INK)
    f.arrow(464, yy + 17, 500, yy + 17, INK, 1.3)
    f.rect(504, yy + 4, 372, 26, "#DFF3E4", GREEN, 1.2, 6)
    f.text(690, yy + 22, new, 10.5, "middle", "bold", GREEN)
    f.verdict(890, yy + 22, True, why, 10.5)
    note(1140, yy + 22, pid, MUTED, 9.5, "end")
y = y + H8 + 20

y = lineage_panel(f, y, "KR2", "⑨")
finish(f, y, "KR2", f"账本：MEMIT 一次 1 万条 · 阈值判分 t = {t} → 答错扣 {pen:g} 分 · SimpleQA 4,326 题 · TruthfulQA 817 题 38 类 · "
       f"FActScore 示例 {fs:.2f} · CHAIR_i 示例 0.20 · minimind-v POPE 准确率约 0.6 · ECE 示例 {ece_r:.3f} → {ece_t:.3f} · "
       "示意：因果追踪热力、FFN / ROME 玩具矩阵、采样答案、SFT 曲线、logit、校准分箱、覆盖率曲线")

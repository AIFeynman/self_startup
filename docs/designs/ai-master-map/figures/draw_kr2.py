"""KR2 知识与事实性：知识编辑、幻觉、引用与校准。
数字照抄 map.json（KR.5–KR.7）；因果追踪热力、FFN/ROME 玩具矩阵、采样答案、训练曲线、logit 为示意，分数用代码算；
连续编辑对比在 256 维键 / 64 维值的玩具线性层上用 numpy 现跑 200 条编辑；校准与选择性预测在 3,000 道模拟题上现算。"""
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403
from mapfig import INK, MUTED, start, lineage_panel, finish
from mapgraph import graph_panel
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK

GRAY = "#8A94A6"
f, y = start("KR2", "贯穿例子：一条事实“埃菲尔铁塔 → 位于 → 巴黎”——它存在哪、怎么改成罗马、不知道时会不会编、答案带不带出处和把握")
y = graph_panel(
    f, y, "KR2", "① 图谱：事实存在中层 MLP，可原处改或外挂改；SFT 灌入未知知识诱发幻觉，评测、检测、缓解一路接到校准与弃答",
    lanes=[("参数知识：定位 · 编辑", 0, 1), ("编辑评测 · 知识更新 · 幻觉成因", 1, 2), ("幻觉：评测 · 检测 · 缓解", 2, 3), ("把握：校准 · 引用 · 边界", 3, 4)],
    pos={"KR.5.1": (0, 0), "KR.5.2": (0, 1), "KR.5.3": (0, 2),
         "KR.5.4": (1, 1), "KR.5.5": (1, 2), "KR.6.1": (1, 3), "KR.6.5": (1, 4),
         "KR.6.2": (2, 2), "KR.6.3": (2, 3), "KR.6.4": (2, 4),
         "KR.7.2": (3, 1), "KR.7.3": (3, 2), "KR.7.4": (3, 3), "KR.7.1": (3, 4)},
    edges=[("KR.5.1", "KR.5.2", "定位决定改哪层", "use"), ("KR.5.2", "KR.5.4", "评测维度", "use"),
           ("KR.5.2", "KR.5.3", "原处 vs 外挂", "pair"),
           ("KR.5.4", "KR.5.5", "多跳靠检索更新", "solve"), ("KR.5.5", "KR.6.1", "新知诱发幻觉", "cause"),
           ("KR.6.1", "KR.6.2", "事实性基准", "use"), ("KR.6.2", "KR.6.3", "无参考检测", "evo"),
           ("KR.6.3", "KR.6.4", "检测后缓解", "solve"), ("KR.6.4", "KR.6.5", "对比解码迁移", "evo"),
           ("KR.6.4", "KR.7.1", "RAG 带引用", "use"), ("KR.6.3", "KR.7.3", "语义熵即 UQ", "pair"),
           ("KR.7.2", "KR.7.3", "置信度定阈值", "use"), ("KR.7.3", "KR.7.4", "弃答", "use"),
           ("KR.6.4", "KR.7.4", "拒答训练", "solve")],
    cols=4, rows=5, row_gap=60, ids="KR.5–KR.7 · 14 个知识点")


def sub(x, yy, s, col=INK, size=12.5):
    f.text(x, yy, s, size, "start", "bold", col)


def note(x, yy, s, col=MUTED, size=10.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "normal", col)


def vline(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def imp_rows(x, yy, rows, w=1080):
    for k, (nm, what, eff, col) in enumerate(rows):
        by = yy + k * 28
        f.rect(x, by, 176, 21, col, "none", 0, 10, op=0.14)
        f.text(x + 10, by + 15, nm, 10.5, "start", "bold", col)
        f.text(x + 188, by + 15, what, 10.5, "start", "normal", INK)
        f.text(x + w, by + 15, "→ " + eff, 10.5, "end", "bold", GREEN)


def polyline(pts, col, sw=2, dash=False):
    f.path("M" + " L".join(f"{px:.1f} {py:.1f}" for px, py in pts), col, sw, dash=dash)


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
sub(60, c + 8, "a. 因果追踪：恢复哪格最能救回“巴黎”")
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
sub(FX, c + 8, "b. FFN = 键值记忆：Σ f(k_{i}ᵀx)·v_{i}")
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
sub(RX, c + 8, "c. ROME：Ŵ = W + (v* − Wk*)(C⁻¹k*)ᵀ / ((C⁻¹k*)ᵀk*)")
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

# ================= ③ 四种编辑写法同图对比 =================
rng = np.random.default_rng(0)
DK, DV, RK, NE = 256, 64, 160, 200
Q = np.linalg.qr(rng.normal(size=(DK, DK)))[0]
SB, NB = Q[:, :RK], Q[:, RK:]
K0 = SB @ rng.normal(size=(RK, 6000)) + 0.03 * rng.normal(size=(DK, 6000))
W0 = rng.normal(size=(DV, DK)) / math.sqrt(DK)
KE = SB @ rng.normal(size=(RK, NE)) * 0.8 + NB @ rng.normal(size=(DK - RK, NE)) * 0.6
VE = rng.normal(size=(DV, NE)) * np.linalg.norm(W0 @ KE, axis=0).mean() / math.sqrt(DV)
DEL = rng.normal(size=(DK, 10))
DEL = DEL / np.linalg.norm(DEL, axis=0) * np.linalg.norm(KE, axis=0).mean() * np.linspace(0.02, 0.2, 10)
CK = K0 @ K0.T / K0.shape[1]
CI = np.linalg.inv(CK + 1e-3 * np.eye(DK))
ev_, U_ = np.linalg.eigh(CK)
PN = U_[:, ev_ < 1e-2] @ U_[:, ev_ < 1e-2].T
NULLD = int((ev_ < 1e-2).sum())
EPS = 0.12 * np.linalg.norm(KE, axis=0).mean()
base0 = np.linalg.norm(W0 @ K0)


def edit_run(name):
    W = W0.copy()
    old, ret, para10 = [], [], 0.0
    for i in range(NE):
        k, v = KE[:, i], VE[:, i]
        r = v - W @ k
        if name == "ft":
            W = W + np.outer(r, k) / (k @ k)
        elif name == "rome":
            u = CI @ k
            W = W + np.outer(r, u) / (u @ k)
        elif name == "alpha":
            Pk = PN @ KE[:, :i + 1]
            R = VE[:, :i + 1] - W @ KE[:, :i + 1]
            W = W + R @ Pk.T @ np.linalg.inv(Pk @ Pk.T + 1e-2 * PN + 1e-6 * np.eye(DK)) @ PN
        old.append(float(np.linalg.norm((W - W0) @ K0) / base0))
        if name == "grace":
            ret.append(1.0)
        else:
            e = np.linalg.norm(W @ KE[:, :i + 1] - VE[:, :i + 1], axis=0) / np.linalg.norm(VE[:, :i + 1], axis=0)
            ret.append(float((e < 0.3).mean()))
        if i == 9:
            if name == "grace":
                para10 = float((np.linalg.norm(DEL[:, :10], axis=0) < EPS).mean())
            else:
                e = np.linalg.norm(W @ (KE[:, :10] + DEL[:, :10]) - VE[:, :10], axis=0) / np.linalg.norm(VE[:, :10], axis=0)
                para10 = float((e < 0.5).mean())
    return old, ret, para10, float(np.linalg.norm(W - W0))


EDS = [("ft", "微调（只沿 k 改）", ORANGE, "ΔW = r·kᵀ / ‖k‖²", "r = v* − W·k：缺多少补多少", "✗ k 与旧键不正交 → 旧知识跟着偏", False),
       ("rome", "ROME / MEMIT", RED, "ΔW = r·(C⁻¹k)ᵀ / (kᵀC⁻¹k)", "C = 旧键协方差：避开常用方向", "✗ 不记得之前的编辑 → 后改覆盖前改", False),
       ("alpha", "AlphaEdit", GREEN, "ΔW = X·P，P 投到旧键零空间", "同时约束已做编辑：W·k_{j} = v_{j}", "✓ 旧知识不动、旧编辑不丢（直到零空间用完）", True),
       ("grace", "GRACE / WISE（外挂）", BLUE, "W 不动：码本 {k_{i} → v_{i}}", "‖h − k_{i}‖ < ε 才替换输出", "✓ 原处零改动；✗ 换问法超出 ε 就不触发", True)]
RES = {nm: edit_run(nm) for nm, *_ in EDS}
H3 = 740
c = f.section(y, H3, "③ 四种编辑写法连续改 200 条：微调伤旧知识，ROME 后改盖前改，AlphaEdit 两头都保",
              "KR.5.2 · KR.5.3")
sub(60, c + 8, f"a. 原理：同一层 W（{DK} 维键 → {DV} 维值），每条编辑给一对（k* 主语键，v* 目标值），r = v* − W·k* 是缺口")
for j, (nm, lab, col, fm, how, why, ok) in enumerate(EDS):
    x = 60 + j * 272
    f.rect(x, c + 22, 260, 100, "#FFFFFF", col, 1.4, 8)
    f.text(x + 12, c + 42, lab, 12, "start", "bold", col)
    f.text(x + 12, c + 62, fm, 10.5, "start", "bold", INK)
    note(x + 12, c + 80, how, MUTED, 10)
    f.text(x + 12, c + 100, "b. " + why, 10, "start", "bold", GREEN if ok else RED)
GX, GY, GW, GH = 110, c + 176, 430, 140
GX2 = 680
sub(60, c + 146, "c. 同一坐标系：横轴 = 已做编辑条数（同一串编辑依次写入）")
lx = 640
for nm, lab, col, *_ in EDS:
    f.line(lx, c + 142, lx + 22, c + 142, col, 2.4)
    f.text(lx + 26, c + 146, lab.split("（")[0], 10.5, "start", "bold", col)
    lx += 40 + text_width(lab.split("（")[0], 10.5)
for gx, ttl, vmax, ticks, key in [(GX, "旧知识输出偏移 ‖ΔW·K₀‖ / ‖W₀·K₀‖", 1.2, [0, 0.4, 0.8, 1.2], 0),
                                  (GX2, "已做编辑里仍生效的比例", 1.0, [0, 0.5, 1.0], 1)]:
    f.rect(gx, GY, GW, GH, "#FFFFFF", "#C3C9D3", 1)
    for tv in ticks:
        yy = GY + GH - tv / vmax * GH
        f.line(gx - 4, yy, gx, yy, GRAY, 1)
        note(gx - 7, yy + 4, f"{tv:g}", MUTED, 9.5, "end")
    for tx in (1, 50, 100, 150, 200):
        xx = gx + (tx - 1) / (NE - 1) * GW
        f.line(xx, GY + GH, xx, GY + GH + 4, GRAY, 1)
        note(xx, GY + GH + 16, str(tx), MUTED, 9.5, "middle")
    f.text(gx, GY - 8, ttl, 10.5, "start", "bold", INK)
    xn = gx + (NULLD - 1) / (NE - 1) * GW
    f.line(xn, GY, xn, GY + GH, GREEN, 1, dash=True)
    for nm, lab, col, *_ in EDS:
        vals = RES[nm][key]
        polyline([(gx + i / (NE - 1) * GW, GY + GH - min(v, vmax) / vmax * GH) for i, v in enumerate(vals)], col, 2, dash=(nm == "grace" and key == 1))
note(GX + GW / 2, GY + GH + 32, "已做编辑条数 →", MUTED, 9.5, "middle")
note(GX2 + GW / 2, GY + GH + 32, "已做编辑条数 →", MUTED, 9.5, "middle")
f.text(GX2 + (NULLD - 1) / (NE - 1) * GW + 6, GY + 56, f"零空间 {NULLD} 维用完", 10, "start", "bold", GREEN)
DY = c + 380
sub(60, DY, "d. 数字（numpy 现跑，玩具维度；真实模型键维数千，零空间远大于此）")
cols_ = [(250, "旧知识偏移 @200"), (400, "仍生效 @10"), (520, "仍生效 @50"), (640, "仍生效 @200"), (800, "换问法命中 @10"), (950, "‖ΔW‖ @200")]
for x, h in cols_:
    f.text(x, DY + 22, h, 10, "middle", "bold", MUTED)
for k, (nm, lab, col, *_) in enumerate(EDS):
    old, ret, p10, nw = RES[nm]
    yy = DY + 44 + k * 21
    f.text(60, yy, lab, 10.5, "start", "bold", col)
    for (x, _), s in zip(cols_, [f"{old[-1]:.3f}", f"{ret[9]:.0%}", f"{ret[49]:.0%}", f"{ret[-1]:.0%}", f"{p10:.0%}", f"{nw:.1f}"]):
        f.text(x, yy, s, 10.5, "middle", "bold", INK)
note(60, DY + 140, f"换问法 = 前 10 条的键各加 2%–20% 的扰动；外挂码本 ε = 0.12·‖k‖，超出就回落到原答案", MUTED, 10)
sub(60, DY + 162, "e. 之后的改进（各治一个弱点）")
imp_rows(60, DY + 174, [
    ("MEMIT 2022", "治 ROME 一次一条：残差分摊到多层，批量最小二乘", "一次改 1 万条", RED),
    ("MEND 2021", "治每条都要优化 v*：超网络把梯度压成低秩更新", "可扩到 10B 级（未核原文）", PURPLE),
    ("AlphaEdit 2024", "治顺序编辑崩溃：更新投到保留键零空间，可插进 MEMIT", "顺序编辑稳定性显著提升", GREEN),
    ("WISE 2024", "治外挂路由冲突：侧记忆分片 + 路由 + 合并", "终身编辑三项更均衡", BLUE)])
y = y + H3 + 20

# ================= ④ 编辑评测 =================
H4E = 290
c = f.section(y, H4E, "④ 编辑评测：改对这一问不够——换问法要跟着变、邻居不能动、多跳推论也得变；只报可靠性会高估",
              "KR.5.4 · KR.5.3")
sub(60, c + 8, "a. 编辑“埃菲尔铁塔 → 罗马”后，四类探针")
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
vline(610, c + 2, c + 220)
sub(630, c + 8, "b. 改在原处 vs 原处不动（同一条编辑）", size=12)
f.chain(630, c + 30, ["ROME / MEND：改 W", "泛化好", "易累积损伤"], RED, 18, 10.5)
f.chain(630, c + 64, ["SERAC / GRACE：路由到外挂记忆", "局部性好、可撤销"], GREEN, 18, 10.5)
note(630, c + 108, "评测基准：CounterFact 三指标 + 流畅度；zsRE 问答式", MUTED, 10)
note(630, c + 126, "MQuAKE：多跳里改一跳，主流方法大幅失败", MUTED, 10)
note(630, c + 144, "RippleEdits：别名、组合、遗忘等涟漪类型", MUTED, 10)
note(630, c + 162, "EasyEdit：ROME / MEMIT / MEND / SERAC / GRACE 统一评测", MUTED, 10)
y = y + H4E + 20

# ================= ⑤ 幻觉从哪来 =================
H4 = 350
c = f.section(y, H4, "⑤ 幻觉的两个推手：SFT 里塞进模型不知道的答案，学会后更爱编；二元判分下乱猜比说“不知道”得分高",
              "KR.5.5 · KR.6.1")
GX, GY, GW, GH = 100, c + 40, 330, 170
sub(60, c + 8, "a. SFT 拟合曲线（Gekhman 2024，形状示意）")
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
sub(620, c + 8, f"b. 期望得分 vs 把握 p：答错扣 t/(1−t) = {pen:g} 分（t = {t}）")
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

# ================= ⑥ 检测 =================
H5 = 560
c = f.section(y, H5, "⑥ 检测：同一问采 10 次，按“意思”聚类算语义熵——意思越散越像在编；长文拆成原子事实逐条查证",
              "KR.6.3 · KR.6.2")
sub(60, c + 8, "a. 同一组采样，字面熵 vs 语义熵： SE = −Σ p(c) log p(c)：先用 NLI 双向蕴含把答案聚簇")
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
sub(60, c + 282, "b. FActScore：传记拆成原子事实，逐条用维基检索核")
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
sub(60, c + 362, "e. 之后的改进（各治一个弱点）")
imp_rows(60, c + 374, [
    ("SelfCheckGPT 2023", "治要查外部知识：多次采样，句子与其他样本不一致即可疑", "零资源，优于概率基线", BLUE),
    ("语义熵 2024", "治字面不同意思相同：NLI 双向蕴含聚簇后求熵", "多领域检测虚构优于基线（Nature）", GREEN),
    ("语义熵探针 2024", "治采 10 次太贵：线性探针从隐状态预测语义熵", "单次前向，成本大降", PURPLE),
    ("SAFE / LongFact 2024", "治 FActScore 依赖维基：LLM 拆事实 + 搜索逐条核", "与人工一致性高", ORANGE)])
y = y + H5 + 20

# ================= ⑦ 缓解 =================
H6 = 560
c = f.section(y, H6, "⑦ 缓解：CoVe 独立验证每一条、DoLa 用后层减前层、VCD 用清晰图减模糊图——都在放大“真有证据”的那部分",
              "KR.6.4 · KR.6.5")
sub(60, c + 8, "a. CoVe：验证问题单独答，不带原回答")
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
sub(DX, c + 8, "b. DoLa：log q_{最后层} − log q_{早层}")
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
sub(VX, c + 8, "c. VCD：(1+α)·logit(清晰图) − α·logit(加噪图)")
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
sub(60, c + 274, "d. 多模态评测")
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
sub(60, c + 362, "e. 之后的改进（各治一个弱点）")
imp_rows(60, c + 374, [
    ("R-Tuning 2023", "治不会说不知道：按已知 / 未知拆数据，未知样本教弃答", "未知上弃答、已知准确率保持", PURPLE),
    ("FactTune 2023", "治长文编造：FActScore 或自身置信度排序构造偏好对做 DPO", "长文事实错误率显著下降", GREEN),
    ("OPERA 2024", "治 VLM 长描述后段漂移：beam 里罚注意力过度聚集并回滚", "长描述幻觉下降", BLUE),
    ("RLHF-V 2024", "治免训练方法加推理成本：人工逐段纠错做细粒度偏好", "少量数据显著降幻觉", ORANGE)])
y = y + H6 + 20

# ================= ⑧ 引用与校准 =================
rng2 = np.random.default_rng(7)
NQ = 3000
qt = rng2.beta(2.2, 1.3, NQ).clip(0.02, 0.98)
corr = rng2.random(NQ) < qt
sig = lambda z: 1 / (1 + np.exp(-z))  # noqa: E731
lgt = np.log(qt / (1 - qt))
conf_pre = np.clip(qt + rng2.normal(0, 0.05, NQ), 0.01, 0.99)
zr = 2.2 * lgt + 1.0
conf_rl = sig(zr)
Ts = np.arange(0.5, 6, 0.01)
nll = [-(np.log(np.where(corr, sig(zr / T), 1 - sig(zr / T)) + 1e-12)).mean() for T in Ts]
TFIT = float(Ts[int(np.argmin(nll))])
conf_ts = sig(zr / TFIT)
conf_vb = np.clip(np.round((qt + 0.12) * 10) / 10, 0.5, 1.0)


def ece_curve(cf):
    e, pts = 0.0, []
    for b in range(10):
        m = (cf >= b / 10) & (cf < (b + 1) / 10 + (1e-9 if b == 9 else 0))
        if m.sum():
            e += m.sum() / NQ * abs(corr[m].mean() - cf[m].mean())
            if m.sum() >= 40:
                pts.append((float(cf[m].mean()), float(corr[m].mean())))
    return e, pts


CAL = [("预训练 logit", conf_pre, GRAY), ("RLHF 后 logit", conf_rl, RED), (f"温度缩放 T = {TFIT:.2f}", conf_ts, GREEN), ("口头档位", conf_vb, PURPLE)]
CALR = [(nm, col) + ece_curve(cf) for nm, cf, col in CAL]
order = np.argsort(-conf_ts)
risk = {}
for cv in np.arange(0.3, 1.0001, 0.05):
    nk = int(round(cv * NQ))
    risk[round(float(cv), 2)] = float(1 - corr[order[:nk]].mean())
low30 = order[int(0.7 * NQ):]
catch = float((~corr[low30]).sum() / (~corr).sum())
H7 = 600
c = f.section(y, H7, "⑧ 出处与把握：引用要真能推出这句话；RLHF 后过度自信，温度缩放拉回，低把握就弃答",
              "KR.7.1 · KR.7.2 · KR.7.3 · KR.7.4")
sub(60, c + 8, "a. ALCE：NLI 查引用召回与精确率")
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
note(60, c + 252, "M4 Finance-Last-Exam：锚定一手文件 + 独立重算", MUTED, 10)
vline(380, c + 2, c + 340)
CX0, CY0, CS = 440, c + 36, 210
sub(400, c + 8, f"c. 同一批 {NQ:,} 题、四种置信度，同一张可靠性图")
f.rect(CX0, CY0, CS, CS, "#FFFFFF", "#C3C9D3", 1)
f.line(CX0, CY0 + CS, CX0 + CS, CY0, GRAY, 1, dash=True)
for tv in (0, 0.5, 1):
    note(CX0 - 6, CY0 + CS - tv * CS + 4, f"{tv:g}", MUTED, 9.5, "end")
    note(CX0 + tv * CS, CY0 + CS + 14, f"{tv:g}", MUTED, 9.5, "middle")
note(CX0 + CS / 2, CY0 + CS + 28, "平均置信度 →", MUTED, 9.5, "middle")
f.text(CX0 - 30, CY0 + CS / 2, "实际正确率", 9.5, "middle", color=MUTED, rotate=-90)
for nm, col, e, pts in CALR:
    polyline([(CX0 + a * CS, CY0 + CS - b * CS) for a, b in pts], col, 2)
    for a, b in pts:
        f.dot(CX0 + a * CS, CY0 + CS - b * CS, 3, col, col)
for k, (nm, col, e, pts) in enumerate(CALR):
    xx, yy = 400 + (k % 2) * 180, c + 300 + (k // 2) * 20
    f.line(xx, yy - 4, xx + 16, yy - 4, col, 2.4)
    f.text(xx + 20, yy, f"{nm}  ECE {e:.3f}", 10, "start", "bold", col)
note(400, c + 346, "对角线 = 完美校准；10 箱、样本 ≥ 40 的箱才画点（模拟数据）", MUTED, 9.5)
vline(770, c + 2, c + 340)
SX = 790
sub(SX, c + 8, "d. 选择性预测：按温度缩放后置信度只答前 c%")
GX2, GY2, GW2, GH2 = SX + 30, c + 34, 230, 120
rmax = max(risk.values()) * 1.15
f.rect(GX2, GY2, GW2, GH2, "#FFFFFF", "#C3C9D3", 1)
rx = lambda cv: GX2 + (cv - 0.3) / 0.7 * GW2  # noqa: E731
ry = lambda r_: GY2 + GH2 - r_ / rmax * GH2  # noqa: E731
polyline([(rx(cv), ry(r_)) for cv, r_ in sorted(risk.items())], ORANGE, 2)
f.dot(rx(0.7), ry(risk[0.7]), 5, RED, RED)
f.text(rx(0.7) - 6, ry(risk[0.7]) - 10, f"答 70%，错 {risk[0.7]:.0%}", 10.5, "end", "bold", RED)
f.dot(rx(1.0), ry(risk[1.0]), 4, GRAY, GRAY)
f.text(rx(1.0) - 4, ry(risk[1.0]) + 40, f"全答：错 {risk[1.0]:.0%}", 10.5, "end", "bold", GRAY)
note(GX2, GY2 + GH2 + 14, "30%", MUTED, 9.5, "middle")
note(GX2 + GW2, GY2 + GH2 + 14, "100%", MUTED, 9.5, "middle")
note(GX2 + GW2 / 2, GY2 + GH2 + 14, "覆盖率 →", MUTED, 9.5, "middle")
f.text(SX, c + 194, f"最低把握的 30% 转人工 → 抓回 {catch:.0%} 的错", 10.5, "start", "bold", GREEN)
f.text(SX, c + 214, "保形预测：候选集 {巴黎, 里昂}，Pr[y ∈ C] ≥ 1 − α", 10.5, "start", "bold", PURPLE)
sub(SX, c + 244, "SimpleQA 三项分开报（比例示意）", size=11.5)
f.stacked(SX, c + 254, 320, 20, [(40, GREEN, "对 40"), (35, RED, "错 35"), (25, GRAY, "未答 25")], show_pct=False)
f.text(SX, c + 294, f"尝试题正确率 = 40/75 = {40 / 75:.2f}；总体只看 0.40", 10.5, "start", "bold", INK)
note(SX, c + 312, "4,326 题；✗ 过度弃答也是失败，回答率要同报", MUTED, 10)
note(SX, c + 330, "判官温度 0：token 概率只剩 0 / 1 两点", MUTED, 10)
sub(60, c + 372, "e. 之后的改进（各治一个弱点）")
imp_rows(60, c + 384, [
    ("温度缩放 2017", "治 logit 过度自信：验证集上最小化 NLL 求一个 T", f"本例 ECE {CALR[1][2]:.3f} → {CALR[2][2]:.3f}", GREEN),
    ("P(True)/P(IK) 2022", "治不会自评：让模型判答案对否 / 作答前判知不知道", "大模型自评有一定能力", BLUE),
    ("口头置信度 2023", "治 RLHF 后 logit 失真：直接让模型说出概率或档位", "常比 logit 更校准", PURPLE),
    ("保形语言建模 2023", "治单答无保证：采样 + 拒绝 + 停止规则构造候选集", "以给定概率包含可接受答案", ORANGE),
    ("阈值判分 2025", "治二元判分奖励乱猜：错答扣 t/(1−t)，弃答 0 分", "弃答成为一等公民", RED)])
y = y + H7 + 20

y = lineage_panel(f, y, "KR2", "⑨")
finish(f, y, "KR2", f"账本：MEMIT 一次 1 万条 · 阈值判分 t = {t} → 答错扣 {pen:g} 分 · SimpleQA 4,326 题 · TruthfulQA 817 题 38 类 · "
       f"FActScore 示例 {fs:.2f} · CHAIR_i 示例 0.20 · minimind-v POPE 准确率约 0.6 · "
       f"现算：200 条连续编辑（{DK} 维玩具层，零空间 {NULLD} 维）· {NQ:,} 道模拟题的 ECE {CALR[1][2]:.3f} → {CALR[2][2]:.3f}（T = {TFIT:.2f}）· "
       "示意：因果追踪热力、FFN / ROME 玩具矩阵、采样答案、SFT 曲线、logit")

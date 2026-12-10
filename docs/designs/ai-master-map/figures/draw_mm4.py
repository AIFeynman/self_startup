"""MM4 语音与具身：听说一体与机器人（MM.9 / MM.11）。
数字照抄 map.json；CTC 前向概率、RVQ 残差、codec token 速率、生成步数、Moshi 帧延迟、RT-2 分箱 / FAST DCT 误差、
复合误差都用 numpy 现算；音频后验、LM 分、各段延迟拆分、轨迹、数据真实度为示意，图上标出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
LINE = "#D5DAE1"
f, y = start("MM4", "贯穿例子：你对机器人说「把桌上的红杯子递给我」——它要听懂、开口回答、伸手把杯子拿过来")
y = graph_panel(
    f, y, "MM4", "① 图谱：声音先变 token 才能接进 LLM 听和说；动作也一样要「变 token 或变连续块」，瓶颈落在数据",
    lanes=[("听 · 声音 → 文字", 0, 1), ("说 · 声音 ↔ token", 1, 2), ("听说一体 · 对话", 2, 3),
           ("动 · 数据与模仿", 3, 4), ("动 · 大模型出动作", 4, 5)],
    pos={"MM.9.1": (0, 0), "MM.9.4": (0, 1),
         "MM.9.2": (1, 0), "MM.9.7": (1, 1),
         "MM.9.3": (2, 0), "MM.9.5": (2, 1), "MM.9.6": (2, 2),
         "MM.11.4": (3, 0), "MM.11.2": (3, 1),
         "MM.11.1": (4, 1), "MM.11.3": (4, 2)},
    edges=[("MM.9.1", "MM.9.4", "编码器接 LLM", "evo"),
           ("MM.9.2", "MM.9.3", "codec token 当目标", "use"),
           ("MM.9.2", "MM.9.7", "MusicGen 用它", "use"),
           ("MM.9.3", "MM.9.5", "对话里的发声", "use"),
           ("MM.9.4", "MM.9.5", "级联 >1 s、丢语气", "cause"),
           ("MM.9.5", "MM.9.6", "边听边说", "evo"),
           ("MM.11.4", "MM.11.2", "遥操作示范", "use"),
           ("MM.11.4", "MM.11.1", "OXE 97 万轨迹", "use"),
           ("MM.11.2", "MM.11.1", "动作块 → 动作头", "evo"),
           ("MM.11.1", "MM.11.3", "快慢双系统", "pair"),
           ("MM.9.6", "MM.11.3", "慢想快出同构", "pair")],
    cols=5, rows=3, card_w=178, row_gap=62, ids="MM.9 · MM.11 · 11 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, kind="gray", col=INK, size=10, hot=False, weight="bold"):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, RED if hot else st, 1.6 if hot else 0.8, 3)
    if s != "":
        f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", weight, col, halo=False)


def axes(x0, y0, x1, y1):
    f.line(x0, y1, x1, y1, GRAY)
    f.line(x0, y0, x0, y1, GRAY)


def sep(yy):
    f.line(48, yy, 1152, yy, LINE, 1, dash=True)


def improve(ry, title, rows, x_what=250):
    H(60, ry + 4, title)
    for k, (nm, what, eff, col_) in enumerate(rows):
        by_ = ry + 16 + k * 27
        f.rect(60, by_, 178, 21, col_, "none", 0, 10, op=0.14)
        N(70, by_ + 15, nm, col_, 10.5, weight="bold")
        N(x_what, by_ + 15, what, INK, 10.5)
        N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
    return ry + 16 + len(rows) * 27


# ================= ② 听：ASR =================
H2 = 750
y0 = y
c = f.section(y, H2, "② 听：「红 / 洪」同音，CTC 逐帧独立分不清要靠外接 LM；RNN-T 带前文边听边出，Whisper 等整段再写",
              "MM.9.1 · MM.9.4")
f.chain(60, c - 2, ["16 kHz × 3 s = 48,000 个采样", "每 10 ms 一帧：300 帧 × 80 维 log-Mel", "Whisper 补齐 30 s = 3,000 帧"], DARK, 22, 10)
V = ["_", "红", "洪", "杯", "子"]
seq = ["_", "H", "H", "_", "杯", "杯", "_", "子", "子", "_"]
P = np.zeros((len(seq), len(V)))
for t, s in enumerate(seq):
    if s == "H":
        P[t] = [0.12, 0.40, 0.48, 0.0, 0.0]
    else:
        j = V.index(s)
        P[t] = 0.03
        P[t, j] = 0.88
    P[t] /= P[t].sum()


def ctc_prob(P, lab):
    ext = [0]
    for ch in lab:
        ext += [V.index(ch), 0]
    S, T = len(ext), P.shape[0]
    a = np.zeros((T, S))
    a[0, 0], a[0, 1] = P[0, ext[0]], P[0, ext[1]]
    for t in range(1, T):
        for s in range(S):
            v = a[t - 1, s] + (a[t - 1, s - 1] if s >= 1 else 0)
            if s >= 2 and ext[s] != 0 and ext[s] != ext[s - 2]:
                v += a[t - 1, s - 2]
            a[t, s] = v * P[t, ext[s]]
    return a[-1, -1] + a[-1, -2]


p_hong, p_red = ctc_prob(P, "洪杯子"), ctc_prob(P, "红杯子")
best = [V[i] for i in P.argmax(1)]
H(60, c + 40, "a. CTC 一步步：每帧一个分布（含空白 _），最优路径折叠；P(y|x) = 所有能折成 y 的路径之和")
GX, CW_, CH_ = 110, 36, 20
for j, v in enumerate(V):
    N(GX - 8, c + 62 + j * CH_ + 14, v, INK, 11, "end", "bold")
for t in range(len(seq)):
    for j in range(len(V)):
        p = P[t, j]
        hot = seq[t] == "H" and j in (1, 2)
        f.rect(GX + t * CW_, c + 62 + j * CH_, CW_ - 2, CH_ - 2, f"rgba(63,134,204,{max(0.06, p):.2f})", RED if hot else "#C3C9D3",
               1.4 if hot else 0.4, 2)
        f.text(GX + t * CW_ + CW_ / 2 - 1, c + 62 + j * CH_ + 13, f"{p:.2f}", 9, "middle", "normal", "#FFFFFF" if p > 0.6 else INK, halo=False)
    N(GX + t * CW_ + CW_ / 2, c + 58, f"t{t + 1}", MUTED, 9, "middle")
by = c + 62 + 5 * CH_ + 8
N(GX - 8, by + 14, "argmax", INK, 10, "end", "bold")
for t, s in enumerate(best):
    cell(GX + t * CW_, by, CW_ - 2, 20, s, "gray" if s == "_" else "attn", RED if s == "洪" else INK, 10.5, hot=s == "洪")
f.arrow(GX + 10 * CW_ + 4, by + 10, GX + 10 * CW_ + 40, by + 10, RED, 1.3)
N(GX + 10 * CW_ + 46, by + 15, "合并重复、删 _ → 「洪杯子」", RED, 11, weight="bold")
N(GX, by + 42, "红框：红、洪同为 hóng，声学上本来分不清；训练语料里「洪水」多，后验偏向洪（示意）", MUTED, 10)
N(GX, by + 60, f"前向算法求和（本例算得）：P(洪杯子|x) = {p_hong:.3f}，P(红杯子|x) = {p_red:.3f}", INK, 10.5, weight="bold")

BX = 700
f.line(BX - 20, c + 26, BX - 20, c + 270, LINE, 1, dash=True)
H(BX, c + 32, "b. 帧独立 → 只能靠外接语言模型重打分")
N(BX, c + 52, "得分 = log P_{CTC} + λ · log P_{LM}，λ = 0.5（LM 分为示意）", DARK, 10.5, weight="bold")
lm = {"洪杯子": -11.5, "红杯子": -6.2}
rows_b = [("洪杯子", math.log(p_hong), lm["洪杯子"]), ("红杯子", math.log(p_red), lm["红杯子"])]
for k, (nm, la, ll) in enumerate(rows_b):
    yy = c + 74 + k * 58
    tot = la + 0.5 * ll
    H(BX, yy + 14, nm, RED if k == 0 else GREEN, 12)
    for j, (lab, v, col_) in enumerate([("CTC", la, BLUE), ("0.5·LM", 0.5 * ll, PURPLE), ("合计", tot, RED if k == 0 else GREEN)]):
        w_ = abs(v) * 26
        f.rect(BX + 112, yy + j * 16, w_, 13, col_, "none", 0, 2, op=0.8)
        N(BX + 106, yy + j * 16 + 11, lab, MUTED, 9.5, "end")
        N(BX + 116 + w_, yy + j * 16 + 11, f"{v:.2f}", col_, 9.5, weight="bold")
f.verdict(BX, c + 206, True, "加 LM 后「红杯子」胜出（条越短越好）", 11)
N(BX, c + 228, "RNN-T 的预测网络把前文喂进每一步，", MUTED, 10.5)
N(BX, c + 244, "相当于把这个 LM 内置进模型", MUTED, 10.5)

# c. 同一句话的出字时间
cy = c + 290
sep(cy - 10)
H(60, cy + 8, "c. 同一句「把桌上的红杯子递给我」（10 字，3 s 说完）：四种解码什么时候吐出第 n 个字（时刻为示意）")
PX0, PX1, PY0, PY1 = 100, 600, cy + 30, cy + 200
TMAX = 4.0
tx = lambda t: PX0 + (PX1 - PX0) * t / TMAX  # noqa: E731
ty = lambda n: PY1 - (PY1 - PY0) * n / 10  # noqa: E731
axes(PX0, PY0, PX1, PY1)
for t in range(5):
    N(tx(t), PY1 + 14, f"{t} s", MUTED, 9.5, "middle")
for n in (0, 5, 10):
    N(PX0 - 6, ty(n) + 4, str(n), MUTED, 9.5, "end")
N(PX0 - 6, PY0 - 6, "已出字数", MUTED, 9.5, "end")
f.rect(tx(0.2), PY0, tx(2.8) - tx(0.2), PY1 - PY0, "#F3F5F8", "none", 0, 0)
N(tx(1.5), PY0 + 14, "用户在说话", MUTED, 9.5, "middle")
spoken = 0.2 + 0.26 * np.arange(1, 11)


def stairs(ts, col, dash=False, sw=2.0):
    pts = [(tx(ts[0]), ty(0))]
    for n, t in enumerate(ts):
        pts += [(tx(t), ty(n)), (tx(t), ty(n + 1))]
        if n + 1 < len(ts):
            pts.append((tx(ts[n + 1]), ty(n + 1)))
    poly(pts, col, sw, dash)


ts_rnnt = spoken + 0.12
ts_ctc = np.full(10, 3.05)
ts_wh = 3.05 + 0.15 + 0.04 * np.arange(10)
ts_llm = 3.05 + 0.25 + 0.07 * np.arange(10)
stairs(ts_rnnt, GREEN)
stairs(ts_ctc, ORANGE, sw=2.4)
stairs(ts_wh, BLUE)
stairs(ts_llm, PURPLE, dash=True)
f.line(tx(2.8), PY0, tx(2.8), PY1, RED, 1, dash=True)
N(tx(2.8) - 4, ty(2.6), "2.8 s 说完", RED, 9.5, "end", "bold")
N(tx(1.3), ty(7.2), "RNN-T：边听边出，落后约 0.1 s", GREEN, 10, "end", "bold")
N(tx(2.75), ty(4.6), "CTC 非自回归：", ORANGE, 10, "end", "bold")
N(tx(2.75), ty(3.8), "说完一次并行全出 →", ORANGE, 10, "end", "bold")
N(tx(2.75), ty(1.6), "Whisper：等整段，", BLUE, 10, "end", "bold")
N(tx(2.75), ty(0.8), "再逐 token 写 →", BLUE, 10, "end", "bold")
N(tx(3.75), ty(9.6), "LLM 解码", PURPLE, 10, "end", "bold")
TX = 640
cols_c = [("", 0), ("看前文", 108), ("流式", 168), ("外接 LM", 222), ("代表 / 数字", 290)]
for nm, dx in cols_c:
    N(TX + dx, cy + 40, nm, MUTED, 10, weight="bold")
tab = [("CTC 2006", ORANGE, [False, True, True], "帧独立；常配 Conformer 编码器"),
       ("RNN-T 2012", GREEN, [True, True, False], "预测网络接前文 → 端侧主流"),
       ("Whisper 2022", BLUE, [True, False, False], "68 万小时弱监督，任务写成 token"),
       ("LLM 解码 ASR", PURPLE, [True, False, False], "Qwen2-Audio、FireRedASR")]
for k, (nm, col_, flags, note) in enumerate(tab):
    yy = cy + 52 + k * 34
    f.rect(TX - 6, yy, 506, 28, KIND["gray"][0], "none", 0, 4)
    N(TX, yy + 18, nm, col_, 10.5, weight="bold")
    for j, fl in enumerate(flags):
        if j < 2:
            N(TX + cols_c[j + 1][1] + 14, yy + 18, "✓" if fl else "✗", GREEN if fl else RED, 12, "middle", "bold")
        else:
            N(TX + cols_c[j + 1][1] + 20, yy + 18, "要" if fl else "不要", RED if fl else GREEN, 10.5, "middle", "bold")
    N(TX + 290, yy + 18, note, INK, 10)
N(TX, cy + 200, "任务 token：<|transcribe|> 换成 <|translate|> 即翻译", MUTED, 10)

ry = cy + 232
sep(ry - 12)
improve(ry, "e. 之后的改进（每条对着前一步的一个弱点）", [
    ("RNN-T 2012", "CTC 帧独立 → 加预测网络把已出字喂回来，可流式", "端侧主流", GREEN),
    ("wav2vec 2.0 / Conformer 2020", "标注少 → 无标注音频自监督预训练（HuBERT 同类）", "低资源 ASR 大幅提升", BLUE),
    ("Whisper 2022", "换领域就掉点 → 68 万小时弱监督、log-Mel 80 维、30 s 窗口", "零样本鲁棒；长音频易幻觉重复", BLUE),
    ("SALMONN / Qwen-Audio 2023", "只会转写 → 编码器 + 适配器（Q-Former / 投影）接 LLM，输出文字", "30+ 任务、音频事件与音乐", PURPLE),
    ("Qwen2-Audio / LLM 解码 2024", "缺上下文 → 让 LLM 直接写转写稿，能用对话上下文", "复杂场景更准；指标 WER / CER", PURPLE),
])
y = y0 + H2 + 20

# ================= ③ 说：codec + TTS =================
H3 = 690
y0 = y
c = f.section(y, H3, "③ 说：RVQ 每层补上一层的残差，层越多越准但 token 越多；TTS 的差别就在「这张 层×帧 网格按什么顺序填」",
              "MM.9.2 · MM.9.3 · MM.9.7")
rng = np.random.default_rng(0)
DIM = 16
Xtr, Xte = rng.standard_normal((16000, DIM)), rng.standard_normal((4000, DIM))


def nearest(Rm, cb):
    return ((Rm ** 2).sum(1)[:, None] - 2 * Rm @ cb.T + (cb ** 2).sum(1)[None]).argmin(1)


Rtr, Rte, rel = Xtr.copy(), Xte.copy(), []
for layer in range(8):
    cb = Rtr[rng.choice(len(Rtr), 1024, replace=False)].copy()
    for _ in range(4):
        idx = nearest(Rtr, cb)
        cnt = np.bincount(idx, minlength=1024)
        sums = np.zeros_like(cb)
        np.add.at(sums, idx, Rtr)
        cb[cnt > 0] = sums[cnt > 0] / cnt[cnt > 0, None]
    Rtr = Rtr - cb[nearest(Rtr, cb)]
    Rte = Rte - cb[nearest(Rte, cb)]
    rel.append((Rte ** 2).sum() / (Xte ** 2).sum())
H(60, c + 8, "a. RVQ 一步步：每层 1,024 个码字（10 bit），量化上一层剩下的残差")
chx = 60
for k, s in enumerate(["帧向量 z", "码本 1 → q_{1}", "r_{1} = z − q_{1}", "码本 2 → q_{2}", "…  8 层"]):
    chx = f.pill(chx, c + 20, s, ORANGE if k % 2 else BLUE, 10) + 12
f.bars(80, c + 74, [v * 100 for v in rel], labels=[f"{k + 1} 层" for k in range(8)], bw=36, gap=18, hmax=90,
       color=BLUE, fmt="{:.0f}%")
N(80, c + 198, "剩余误差 ‖r‖²/‖z‖²（16 维高斯、k-means 码本、留出集，本例算得）", MUTED, 10)
N(80, c + 216, "EnCodec 75 Hz：码率 = 75 × 层数 × 10 bit → 2 层 1.5 kbps … 32 层 24 kbps", DARK, 10.5, weight="bold")
N(80, c + 234, "第 1 层管内容（Mimi 把 HuBERT 语义蒸馏进来），后几层补音色", MUTED, 10.5)

# b. codec 同一坐标
QX0, QX1, QY0, QY1 = 690, 1110, c + 34, c + 214
f.line(QX0 - 30, c + 4, QX0 - 30, c + 250, LINE, 1, dash=True)
H(QX0 - 10, c + 8, "b. 各 codec 放进同一坐标：每秒 token = 帧率 × 层数")
lx = lambda hz: QX0 + (QX1 - QX0) * (math.log10(hz) - math.log10(4)) / (math.log10(150) - math.log10(4))  # noqa: E731
ly = lambda n: QY1 - (QY1 - QY0) * math.log2(n) / 5  # noqa: E731
axes(QX0, QY0, QX1, QY1)
for hz in (5, 12.5, 25, 50, 75, 150):
    N(lx(hz), QY1 + 14, f"{hz:g}", MUTED, 9.5, "middle")
for n in (1, 2, 4, 8, 16, 32):
    N(QX0 - 6, ly(n) + 4, str(n), MUTED, 9.5, "end")
N(QX0, QY1 + 28, "帧率 Hz（对数）", MUTED, 9.5)
N(QX0 + 4, QY0 - 4, "每帧层数", MUTED, 9.5)
for tps in (12.5, 100, 600, 2400):
    pts = [(lx(hz), ly(tps / hz)) for hz in np.geomspace(4, 150, 30) if 1 <= tps / hz <= 32]
    poly(pts, "#C3C9D3", 1, True)
    if tps > 20:
        hz_lab = min(150, tps)
        N(lx(hz_lab) + 4, ly(tps / hz_lab) - 4, f"{tps:g}/s", GRAY, 9)
f.line(lx(75), ly(2), lx(75), ly(32), RED, 3)
f.dot(lx(75), ly(8), 5, RED, RED)
N(lx(75) - 8, ly(22) + 4, "EnCodec 75 Hz × 8 = 600/s", RED, 10, "end", "bold")
N(lx(75) + 8, ly(32) + 10, "2–32 层", RED, 9.5, weight="bold")
f.dot(lx(12.5), ly(8), 5, ORANGE, ORANGE)
N(lx(12.5) + 8, ly(8) + 4, "Mimi 12.5 Hz × 8 = 100/s", ORANGE, 10, weight="bold")
f.dot(lx(12.5), ly(1), 5, GREEN, GREEN)
N(lx(12.5) + 8, ly(1) - 6, "GLM-4-Voice 12.5 Hz × 1 = 12.5/s", GREEN, 10, weight="bold")
N(QX0 + 120, c + 242, "越往左下越像文本 LM（单码本 WavTokenizer / FSQ）", MUTED, 10)

# c. 生成顺序
gy = c + 278
sep(gy - 12)
H(60, gy + 6, "c. 同一张 4 层 × 8 帧 token 网格，四种 TTS / 音乐生成按什么顺序填（格内数字 = 第几步生成）")
T8, L4, G = 8, 4, 17


def grid(x, yy, steps, col):
    for lv in range(L4):
        for t in range(T8):
            s = steps(lv, t)
            f.rect(x + t * G, yy + lv * G, G - 1, G - 1, col, "none", 0, 2, op=0.25 + 0.6 * (1 - s / 32))
            f.text(x + t * G + (G - 1) / 2, yy + lv * G + 12, str(s), 8.5, "middle", "bold", "#FFFFFF", halo=False)


variants = [("逐个展平", lambda lv, t: t * L4 + lv + 1, GRAY, T8 * L4, "32 步：太慢"),
            ("VALL-E：第 1 层 AR + 其余 NAR", lambda lv, t: t + 1 if lv == 0 else T8 + lv, ORANGE, T8 + L4 - 1, "T + 层数 − 1"),
            ("MusicGen：codebook delay", lambda lv, t: t + lv + 1, PURPLE, T8 + L4 - 1, "第 k 层错后 k 帧"),
            ("F5-TTS：流匹配整块去噪", lambda lv, t: 1, GREEN, 32, "整块去噪（示意）")]
for k, (nm, fn, col_, n_steps, note) in enumerate(variants):
    x = 60 + k * 272
    H(x, gy + 30, nm, col_, 11)
    grid(x, gy + 40, fn, col_)
    N(x + T8 * G + 10, gy + 60, f"{n_steps} 步", col_, 12, weight="bold")
    N(x + T8 * G + 10, gy + 78, note, MUTED, 9.5)
T10 = 75 * 10
steps10 = [("展平", T10 * 8), ("VALL-E", T10 + 7), ("delay", T10 + 7), ("流匹配", 32)]
N(60, gy + 124, "10 s 语音（75 Hz × 8 层）要几步：" + " · ".join(f"{n} {v:,}" for n, v in steps10), DARK, 10.5, weight="bold")
N(640, gy + 124, "（流匹配按 32 步 ODE 示意，其余算得）", MUTED, 10)
ry = gy + 146
improve(ry, "e. TTS 与音乐生成的演进（每条对着前一步的一个弱点）", [
    ("Tacotron2 + 声码器 2018", "两段式：声学模型出 mel，WaveNet / HiFi-GAN 出波形", "接近真人；推理慢", GRAY),
    ("VITS 2021", "两段误差累积 → VAE + flow + 对抗端到端", "端到端高质量", BLUE),
    ("VALL-E 2023", "要大量目标说话人数据 → 把 TTS 当 codec 语言模型", "3 秒提示零样本克隆；漏字 / 重复", ORANGE),
    ("CosyVoice / Seed-TTS 2024", "AR 不稳 → LLM 只出语义 token 管内容，流匹配出 mel 管音色", "稳定，工业主流", GREEN),
    ("F5-TTS / E2-TTS 2024", "仍有 AR 一段 → 纯流匹配非自回归", "速度快、结构简单", GREEN),
    ("MusicGen / AudioLDM 2023", "delay 并行 4 码本；或在 CLAP 潜空间扩散；Stable Audio 2024 控时长", "文本到音乐 / 音效", PURPLE),
])
y = y0 + H3 + 20

# ================= ④ 对话 =================
H4 = 500
y0 = y
c = f.section(y, H4, "④ 对话：级联 >1 s 才出声还丢语气；Moshi 80 ms 一帧、双流并行，实测约 200 ms",
              "MM.9.5 · MM.9.6")
H(60, c + 8, "a. 同一条时间轴：用户说完（0 ms）到听见第一声回答（各段拆分为示意，> 1 s 与 Moshi 数字是材料）")
AX0, AX1 = 280, 1060
SC = (AX1 - AX0) / 1300
lat = [("级联 ASR → LLM → TTS", [("VAD 等静音", 300, GRAY), ("ASR", 250, ORANGE), ("LLM 首字", 300, BLUE), ("TTS 首包", 250, PURPLE)], RED),
       ("并行文本+语音头（Mini-Omni 等）", [("LLM 首字即出声", 420, BLUE)], DARK),
       ("Thinker-Talker（Qwen2.5-Omni）", [("Thinker", 220, BLUE), ("Talker", 160, PURPLE)], DARK),
       ("Moshi 双流（不等 VAD）", [("≈200", 200, GREEN)], GREEN)]
for k, (nm, parts, col_) in enumerate(lat):
    yy = c + 24 + k * 30
    N(AX0 - 8, yy + 15, nm, INK, 10.5, "end", "bold")
    x = AX0
    for lab, ms, cc in parts:
        f.rect(x, yy, ms * SC, 21, cc, "#FFFFFF", 1, 3, op=0.85)
        f.text(x + ms * SC / 2, yy + 15, lab, 9.5, "middle", "bold", "#FFFFFF", halo=False)
        x += ms * SC
    tot = sum(p[1] for p in parts)
    N(x + 6, yy + 15, f"{tot:,} ms" + ("" if k != 3 else "（理论 160）"), col_, 10, weight="bold")
for ms in range(0, 1301, 200):
    N(AX0 + ms * SC, c + 152, "1 s" if ms == 1000 else f"{ms} ms", RED if ms == 1000 else MUTED, 9.5, "middle", "bold" if ms == 1000 else "normal")
f.line(AX0, c + 140, AX1, c + 140, GRAY)
f.line(AX0 + 1000 * SC, c + 20, AX0 + 1000 * SC, c + 140, RED, 1, dash=True)
N(60, c + 172, "丢语气：用户拖长音、不耐烦地说「好啊——」，ASR 只剩两个字「好啊」，情绪在第一段就没了；端到端直接吃语音 token", RED, 10.5,
  weight="bold")

# b. Moshi 帧
by = c + 196
sep(by - 8)
H(60, by + 10, "b. Moshi 每帧 = 1/12.5 Hz = 80 ms，三条流同时预测")
FW = 62
streams = [("用户音频 8 层", BLUE, 8), ("内心独白文字", PURPLE, 1), ("模型音频 8 层", GREEN, 8)]
for k, (nm, col_, nl) in enumerate(streams):
    yy = by + 26 + k * 34
    N(166, yy + 17, nm, col_, 10.5, "end", "bold")
    for t in range(6):
        x = 174 + t * FW
        if nl == 8:
            for lv in range(8):
                f.rect(x, yy + lv * 3.3, FW - 4, 2.8, col_, "none", 0, 0, op=0.9 - lv * 0.08)
        else:
            cell(x, yy + 2, FW - 4, 22, ["好", "的", "我", "去", "拿", "…"][t], "purple", INK, 10)
for t in range(7):
    N(174 + t * FW - 2, by + 136, f"{t * 80}", MUTED, 9, "middle")
N(174 + 6 * FW + 10, by + 136, "ms", MUTED, 9)
f.rect(174 + 1 * FW - 2, by + 92, FW, 30, "none", RED, 1.4, 3, dash=True)
N(60, by + 160, "每帧 8 + 1 + 8 = 17 个 token；模型音频比文字晚 1 帧（声学延迟）", DARK, 10.5, weight="bold")
N(60, by + 178, "→ 理论延迟 = 1 帧 80 ms + 声学延迟 80 ms = 160 ms（算得），实测约 200 ms", GREEN, 10.5, weight="bold")
N(60, by + 196, "GLM-4-Voice 另一种：12.5 Hz 单码本，文字 token 与语音 token 交错输出", MUTED, 10)

# c. 全双工
DX = 620
f.line(DX - 20, by, DX - 20, by + 230, LINE, 1, dash=True)
H(DX, by + 10, "c. 半双工靠 VAD 切轮次；全双工模型说话时也在听")
for k, (nm, segs, col_) in enumerate([("用户", [(0, 9, "把红杯子递给我"), (20, 27, "等等，蓝的")], BLUE),
                                      ("全双工", [(10, 20, "好的，我去拿红…"), (27, 37, "好，改拿蓝杯子")], GREEN),
                                      ("半双工", [(10, 37, "好的，我去拿红杯子，马上…（没听见）")], RED)]):
    yy = by + 26 + k * 30
    N(DX + 44, yy + 15, nm, col_, 10.5, "end", "bold")
    f.line(DX + 50, yy + 11, DX + 50 + 38 * 12.5, yy + 11, "#E3E6EB", 1)
    for a, b, lab in segs:
        f.rect(DX + 50 + a * 12.5, yy, (b - a) * 12.5, 21, col_, "none", 0, 3, op=0.75)
        f.text(DX + 50 + (a + b) / 2 * 12.5, yy + 15, lab, 9.5, "middle", "bold", "#FFFFFF", halo=False)
f.line(DX + 50 + 20 * 12.5, by + 20, DX + 50 + 20 * 12.5, by + 112, RED, 1.2, dash=True)
N(DX + 50 + 20 * 12.5 + 4, by + 126, "插话：全双工立刻停下改口", RED, 10, weight="bold")
f.verdict(DX, by + 152, False, "半双工：VAD 误切停顿、打断处理差", 10.5)
f.verdict(DX, by + 174, True, "Moshi：用户流、模型流并行建模（多流 RQ-Transformer）", 10.5)
f.verdict(DX, by + 196, True, "Freeze-Omni / MinMo：LLM 内状态 token 时分复用听 / 说", 10.5)
N(DX, by + 218, "评测 Full-Duplex-Bench：打断、停顿处理、附和", MUTED, 10)
y = y0 + H4 + 20

# ================= ⑤ VLA =================
H5 = 560
y0 = y
c = f.section(y, H5, "⑤ 动：同一段 1 秒动作，RT-2 每步每维 1 个 token、FAST 先 DCT 只留少数系数、π0 直接用流匹配出连续动作块",
              "MM.11.1")
f.chain(60, c - 2, ["相机画面 + 「递红杯子」", "VLM 主干：OpenVLA 用 SigLIP + DINOv2 + Llama 2，π0 用 PaliGemma", "7 维动作 × 50 Hz"], DARK, 22, 10)
TT = 50
tt = np.linspace(0, 1, TT)
rng = np.random.default_rng(3)
trajs = []
for d_ in range(7):
    amp, ph = rng.uniform(0.2, 0.6), rng.uniform(0, 1)
    base = amp * (1 - np.cos(np.pi * np.clip(tt * 1.3 - ph * 0.2, 0, 1))) / 2
    wig = rng.uniform(0.01, 0.03) * np.sin(2 * np.pi * rng.uniform(4, 7) * tt) * (tt > 0.55)
    trajs.append(base + wig)
trajs = np.array(trajs)
a0 = trajs[0]
binned = np.floor((trajs + 1) / 2 * 256).clip(0, 255)
rec_bin = (binned + 0.5) / 256 * 2 - 1
err_bin = np.sqrt(((rec_bin - trajs) ** 2).mean())
same_adj = np.mean(np.abs(np.diff(binned, axis=1)) <= 1)
n_ = TT
Cd = np.array([[math.sqrt((1 if k == 0 else 2) / n_) * math.cos(math.pi * (2 * i + 1) * k / (2 * n_)) for i in range(n_)] for k in range(n_)])
GAM = 10
coef = trajs @ Cd.T
qc = np.round(coef * GAM)
rec_fast = (qc / GAM) @ Cd
err_fast = np.sqrt(((rec_fast - trajs) ** 2).mean())
nz = int((qc != 0).sum())
eps = np.convolve(rng.standard_normal(TT + 8), np.ones(9) / 3, "valid") * 0.12 + 0.25
H(60, c + 40, "a. 同一坐标：第 1 维 x 的 1 秒轨迹（50 步），三种做法各自怎么表示（轨迹为示意，误差本例算得）")
PX0, PX1, PY0, PY1 = 100, 620, c + 58, c + 250
yl = lambda v: PY1 - (PY1 - PY0) * (v + 0.15) / 0.85  # noqa: E731
xl = lambda t: PX0 + (PX1 - PX0) * t  # noqa: E731
axes(PX0, PY0, PX1, PY1)
for v in (0, 0.3, 0.6):
    f.line(PX0, yl(v), PX1, yl(v), "#EEF0F3", 0.8)
    N(PX0 - 6, yl(v) + 4, f"{v:g}", MUTED, 9.5, "end")
for t in (0, 0.5, 1):
    N(xl(t), PY1 + 14, f"{t:g} s", MUTED, 9.5, "middle")
for tau, op in [(0.0, 0.35), (0.5, 0.6)]:
    poly([(xl(t), yl((1 - tau) * eps[i] + tau * a0[i])) for i, t in enumerate(tt)], GRAY, 1.1, True)
N(xl(0.03), yl(eps[1]) - 10, "π0：噪声块 τ=0", GRAY, 9.5, weight="bold")
N(xl(0.15), yl(0.5 * eps[7] + 0.5 * a0[7]) + 22, "τ=0.5", GRAY, 9.5, weight="bold")
poly([(xl(t), yl(a0[i])) for i, t in enumerate(tt)], INK, 2.6)
K4 = Cd[:4]
rec4 = (coef[0, :4]) @ K4
poly([(xl(t), yl(rec4[i])) for i, t in enumerate(tt)], ORANGE, 1.6, True)
poly([(xl(t), yl(rec_fast[0, i])) for i, t in enumerate(tt)], BLUE, 1.8)
N(xl(0.42), yl(0.42), "真实轨迹 = π0 τ=1 终点", INK, 10, "end", "bold")
N(xl(0.98), yl(rec4[-1]) + 18, "只留前 4 个 DCT 系数：抹平抖动", ORANGE, 9.5, "end", "bold")
N(xl(0.98), yl(0.62), f"FAST γ=10 量化重建（蓝）", BLUE, 9.5, "end", "bold")
# RT-2 放大
ZX0, ZX1, ZY0, ZY1 = 660, 840, c + 76, c + 196
f.line(PX1 + 18, c + 46, PX1 + 18, c + 258, LINE, 1, dash=True)
H(ZX0 - 10, c + 56, "放大 0.6–0.9 s：RT-2 256 箱", ORANGE, 10.5)
i0, i1 = 30, 45
seg, segb = a0[i0:i1], rec_bin[0, i0:i1]
lo_, hi_ = min(seg.min(), segb.min()) - 0.004, max(seg.max(), segb.max()) + 0.004
zy = lambda v: ZY1 - (ZY1 - ZY0) * (v - lo_) / (hi_ - lo_)  # noqa: E731
zx = lambda i: ZX0 + 8 + (ZX1 - ZX0 - 16) * i / (i1 - i0 - 1)  # noqa: E731
f.rect(ZX0, ZY0 - 6, ZX1 - ZX0, ZY1 - ZY0 + 12, "#FBFBFC", "#E3E7ED", 0.8, 0)
pts = []
for i in range(i1 - i0):
    pts += [(zx(i) - 5, zy(segb[i])), (zx(i) + 5, zy(segb[i]))]
poly(pts, ORANGE, 2)
poly([(zx(i), zy(seg[i])) for i in range(i1 - i0)], INK, 1.4)
N(ZX0, ZY1 + 16, f"一箱 = 2/256 = {2 / 256:.4f}", ORANGE, 9.5, weight="bold")
N(ZX0, ZY1 + 32, f"相邻步同箱或差 1 箱：{same_adj * 100:.0f}%", RED, 9.5, weight="bold")
N(ZX0, ZY1 + 48, "→ 自回归只学会「抄上一个」", RED, 9.5)
# DCT 系数
DX0 = 880
H(DX0, c + 56, "FAST：第 1 维 DCT 系数 ×γ 取整", BLUE, 10.5)
cmax = np.abs(qc[0]).max()
for k in range(25):
    v = qc[0, k]
    hh = 46 * math.sqrt(abs(v) / cmax)
    f.rect(DX0 + k * 10, c + 126 - (hh if v > 0 else 0), 8, max(hh, 0.8), BLUE if v != 0 else "#C3C9D3", "none", 0, 1)
    if v != 0:
        f.text(DX0 + k * 10 + 4, c + 126 - hh - 4 if v > 0 else c + 126 + hh + 11, f"{v:g}", 8.5, "middle", "bold", BLUE)
f.line(DX0, c + 126, DX0 + 250, c + 126, GRAY, 0.8)
N(DX0, c + 236, "只画前 25 个，后面全是 0；高度取 √", MUTED, 9.5)
nz0 = int((qc[0] != 0).sum())
N(DX0, c + 186, f"第 1 维非零 {nz0} 个 / 50", BLUE, 10.5, weight="bold")
N(DX0, c + 204, "能量挤在低频，抖动落在几个中频系数", MUTED, 9.5)
N(DX0, c + 220, "再 BPE 压掉成片的 0", MUTED, 9.5)

# 对比表
ty_ = c + 282
sep(ty_ - 12)
H(60, ty_ + 4, "b. 同一段 1 秒 × 7 维动作：要几个 token、误差多少、谁改了谁（token 与误差本例算得）")
hdr = [("做法", 60), ("动作怎么表示", 230), ("1 s × 7 维", 520), ("重建误差 RMSE", 640), ("改了前者的什么 → 效果", 780)]
for nm, x in hdr:
    N(x, ty_ + 28, nm, MUTED, 10, weight="bold")
rows5 = [("RT-2 2023 / OpenVLA 2024", ORANGE, "每维切 256 箱，箱号当文字 token", f"{7 * TT} token", f"{err_bin:.4f}",
          "和网页数据共训 → 语义泛化；OpenVLA 7B > RT-2-X 55B"),
         ("π0-FAST 2025", BLUE, "DCT → ×γ 取整 → BPE，频域 token", f"{nz} 个非零系数", f"{err_fast:.4f}",
          "token 少且不相关 → 自回归也学得会高频灵巧动作"),
         ("π0 2024", GREEN, "流匹配动作专家，噪声块去噪成连续块", "0 token · 约 10 步去噪", "连续，无量化",
          "不离散 → 50 Hz 动作块，叠衣服等灵巧操作"),
         ("快慢双系统 2025", PURPLE, "慢 VLM 想「拿哪个」，快小网络高频出控制", "两种频率", "—",
          "VLM 太慢 → Helix、GR00T N1 人形实时全身控制")]
for k, (nm, col_, how, tok, err, eff) in enumerate(rows5):
    yy = ty_ + 38 + k * 34
    f.rect(54, yy, 1092, 28, KIND["gray"][0], "none", 0, 4)
    N(62, yy + 18, nm, col_, 10.5, weight="bold")
    N(230, yy + 18, how, INK, 10)
    N(520, yy + 18, tok, col_, 10.5, weight="bold")
    N(640, yy + 18, err, INK, 10.5, weight="bold")
    N(780, yy + 18, eff, GREEN, 10)
N(60, ty_ + 192, "数据：OpenVLA 在 Open X-Embodiment 97 万条轨迹上训；π0 去噪步数、双系统频率为示意（见 ⑧ 数据）", MUTED, 10)
N(60, ty_ + 210, "π0 损失与 MM3 的流匹配同形：‖v_{θ}(A^{τ}, o) − (A − ε)‖²，A^{τ} = τA + (1−τ)ε", DARK, 10.5, weight="bold")
y = y0 + H5 + 20

# ================= ⑥ 扩散策略 =================
H6 = 425
y0 = y
c = f.section(y, H6, "⑥ 模仿学习：示范一半绕左一半绕右，均方回归取平均直撞障碍；扩散策略采样落在某一条；动作块把决策次数砍到 1/8",
              "MM.11.2")
rng = np.random.default_rng(5)
s_ = np.linspace(0, 1, 30)
bump = np.sin(np.pi * s_)
demos = [side * rng.normal(60, 7) * bump for side in [1, 1, 1, -1, -1, -1]]
mean_ = np.mean(demos, axis=0)
samples = [side * rng.normal(60, 6) * bump for side in [1, -1, 1]]
for g, (nm, ok) in enumerate([("a. 均方回归（行为克隆）", False), ("扩散策略：按观测去噪出动作块", True)]):
    gx = 60 + g * 290
    H(gx, c + 8, nm, GREEN if ok else RED, 11.5)
    f.rect(gx, c + 20, 260, 170, "#FFFFFF", LINE, 1, 4)
    sx, sy0 = gx + 20, c + 105
    xs = sx + s_ * 220
    f.rect(gx + 115, c + 88, 30, 34, GRAY, "none", 0, 3)
    N(gx + 130, c + 136, "障碍", MUTED, 9.5, "middle")
    f.path(f"M{xs[-1] - 6} {sy0 - 10} L{xs[-1] - 2} {sy0 + 8} L{xs[-1] + 8} {sy0 + 8} L{xs[-1] + 12} {sy0 - 10} Z", RED, 1, RED)
    for d_ in demos:
        poly(list(zip(xs, sy0 - d_)), "#B8C0CC", 0.9, True)
    if not ok:
        poly(list(zip(xs, sy0 - mean_)), RED, 2.4)
        N(gx + 130, c + 182, f"✗ 平均后最大偏移 {np.abs(mean_).max():.0f} px：直撞上去", RED, 10.5, "middle", "bold")
    else:
        for sm in samples:
            poly(list(zip(xs, sy0 - sm)), GREEN, 1.8)
        N(gx + 130, c + 182, "✓ 3 次采样各落一个模式（多峰）", GREEN, 10.5, "middle", "bold")
N(60, c + 210, "虚线 = 6 条人类示范（本例生成）", MUTED, 10)
N(60, c + 230, "去噪一步：A^{k−1} = α(A^{k} − γ·ε_{θ}(O, A^{k}, k)) + 噪声", DARK, 10.5, weight="bold")
# 复合误差
CX0, CX1, CY0, CY1 = 670, 900, c + 30, c + 180
f.line(CX0 - 40, c + 4, CX0 - 40, c + 250, LINE, 1, dash=True)
H(CX0 - 20, c + 8, "b. 复合误差：同 64 步，按决策次数累积", INK, 11.5)
steps = np.arange(65)


def drift(every):
    e, out = 0.0, []
    for t in steps:
        if t % every == 0 and t > 0:
            e = e * 1.03 + 0.02
        out.append(e)
    return np.array(out)


d1, d8 = drift(1), drift(8)
emax = d1.max()
axes(CX0, CY0, CX1, CY1)
cy_ = lambda v: CY1 - (CY1 - CY0) * min(v, emax) / emax  # noqa: E731
poly([(CX0 + (CX1 - CX0) * t / 64, cy_(d1[t])) for t in steps], RED, 2)
poly([(CX0 + (CX1 - CX0) * t / 64, cy_(d8[t])) for t in steps], GREEN, 2)
N(CX0 + 70, CY0 + 20, "每步决策 64 次", RED, 10, weight="bold")
N(CX1, cy_(d8[-1]) - 8, "动作块：8 次", GREEN, 10, "end", "bold")
N(CX0, CY1 + 16, "0", MUTED, 9.5, "middle")
N(CX1, CY1 + 16, "64 步", MUTED, 9.5, "middle")
N(CX0 - 20, CY1 + 36, f"每次决策 e ← 1.03e + 0.02（示意）：{d1[-1]:.2f} vs {d8[-1]:.2f}", DARK, 10, weight="bold")
# 动作块时间线
TX = 940
H(TX, c + 8, "c. 预测 16 执行 8 再看", INK, 11.5)
for r_ in range(3):
    yy = c + 28 + r_ * 30
    st = r_ * 8
    for i in range(16):
        exe = i < 8
        f.rect(TX + (st + i) * 6.5, yy, 5.5, 18, GREEN if exe else "#DFF3E4", GREEN, 0.5, 1, op=0.85 if exe else 1)
N(TX, c + 132, "深绿 = 执行，浅绿 = 丢弃", MUTED, 9.5)
f.verdict(TX, c + 154, True, "多任务平均提升 46.9%", 10.5)
H(TX, c + 186, "ACT：时间集成", PURPLE, 11)
wts = np.exp(-0.5 * np.arange(4))
wts /= wts.sum()
for i, w_ in enumerate(wts):
    f.rect(TX + i * 44, c + 230 - w_ * 60, 34, w_ * 60, PURPLE, "none", 0, 2, op=0.7)
    N(TX + i * 44 + 17, c + 226 - w_ * 60, f"{w_:.2f}", PURPLE, 9, "middle", "bold")
N(TX, c + 246, "重叠块对同一时刻按 e^{−m·i} 加权平均", MUTED, 9.5)
ry = c + 262
improve(ry, "d. 演进", [
    ("ACT / ALOHA 2023", "复合误差 → CVAE + Transformer 出动作块 + 时间集成，低成本双臂", "精细操作成功率显著提升", PURPLE),
    ("Diffusion Policy 2023", "回归不能多峰 → 动作块当扩散对象，16 步执行 8 步", "平均提升 46.9%", GREEN),
    ("DP3 2024 → π0 2024", "换点云观测；再把流匹配动作头接进 VLA（见 ⑤）", "3D 泛化与数据效率提升", BLUE),
], x_what=250)
y = y0 + H6 + 20

# ================= ⑦ 驾驶 =================
H7 = 340
y0 = y
c = f.section(y, H7, "⑦ 驾驶：从「各模块各训」到「一条 query 链联合训」再到「VLM 慢想 + 规划器快出」；开环高分 ≠ 闭环能开",
              "MM.11.3")
stg = [("模块化流水线", GRAY), ("BEVFormer 2022", BLUE), ("UniAD / VAD 2023", GREEN), ("DriveVLM / EMMA 2024", PURPLE)]
SX0, SW = 170, 245
attrs = ["表示", "怎么训", "输出", "短板"]
for k, (nm, col_) in enumerate(stg):
    x0 = SX0 + k * SW
    f.rect(x0, c + 4, SW - 14, 24, col_, "none", 0, 4, op=0.85)
    f.text(x0 + (SW - 14) / 2, c + 21, nm, 11, "middle", "bold", "#FFFFFF", halo=False)
    if k < 3:
        f.arrow(x0 + SW - 13, c + 16, x0 + SW - 1, c + 16, INK, 1.2)
for j, a in enumerate(attrs):
    N(SX0 - 12, c + [80, 146, 194, 240][j], a, INK, 11, "end", "bold")
    f.line(60, c + [38, 118, 164, 214][j], 1140, c + [38, 118, 164, 214][j], "#EEF0F3", 0.8)


def bev(x, yy, gs=8, n=8):
    for a in range(n):
        for b in range(n):
            f.rect(x + b * gs, yy + a * gs, gs - 1, gs - 1, "#FFFFFF", "#E3E6EB", 0.5)
    f.rect(x + 3 * gs, yy + 5 * gs, gs * 2 - 1, gs * 2 - 1, BLUE, "none", 0, 1)
    f.rect(x + 5 * gs, yy + 1 * gs, gs * 2 - 1, gs - 1, ORANGE, "none", 0, 1)


r0 = c + 46
x = SX0
for i, s in enumerate(["检测框", "跟踪", "预测", "规划"]):
    cell(x + i * 56, r0 + 6, 50, 22, s, "gray", INK, 9.5)
N(x, r0 + 50, "各自的中间格式，信息层层丢", MUTED, 9.5)
bev(SX0 + SW, r0)
N(SX0 + SW + 74, r0 + 30, "俯视网格", BLUE, 10, weight="bold")
N(SX0 + SW + 74, r0 + 46, "时空注意力生成", MUTED, 9.5)
bev(SX0 + 2 * SW, r0)
f.chain(SX0 + 2 * SW + 70, r0 + 2, ["检测 q"], GREEN, 6, 9)
f.chain(SX0 + 2 * SW + 70, r0 + 28, ["规划 q"], GREEN, 6, 9)
bev(SX0 + 3 * SW, r0)
cell(SX0 + 3 * SW + 72, r0 + 4, 150, 22, "「前方施工，绕行」", "purple", INK, 9.5)
N(SX0 + 3 * SW + 72, r0 + 46, "文字推理 + 网格", PURPLE, 9.5)
r1 = c + 122
for k, (s, col_) in enumerate([("每个模块单独训、单独调", GRAY), ("感知端训，下游还是规则", BLUE),
                               ("query 串起感知→预测→规划，联合优化", GREEN), ("慢系统 VLM 处理长尾，快规划器出轨迹", PURPLE)]):
    for li, ln in enumerate(wrap(s, 10.5, SW - 24, 2)):
        N(SX0 + k * SW, r1 + 24 + li * 16, ln, col_, 10.5, weight="bold")
r2 = c + 164
for k in range(4):
    x = SX0 + k * SW
    poly([(x + 10, r2 + 44), (x + 40, r2 + 30), (x + 70, r2 + 12)], GREEN if k >= 2 else GRAY, 2.2)
    f.dot(x + 10, r2 + 44, 4, BLUE, BLUE)
    N(x + 84, r2 + 34, ["规则规划器出轨迹", "BEV 特征给下游", "端到端出轨迹", "轨迹 + 理由（EMMA 全文本化）"][k], INK, 10)
r3 = c + 210
for k, (ok, s) in enumerate([(False, "误差逐级累积"), (False, "规划不受益于感知梯度"), (False, "开环 nuScenes 高分、闭环失败"),
                             (False, "实时性、安全验证待解")]):
    f.verdict(SX0 + k * SW, r3 + 30, ok, s, 10.5)
N(60, c + 270, "2024 闭环反思：开环 nuScenes 排前的模型，换 CARLA / NAVSIM 闭环常反转 → 看闭环指标", RED, 10.5, weight="bold")
y = y0 + H7 + 20

# ================= ⑧ 数据 =================
H8 = 300
y0 = y
c = f.section(y, H8, "⑧ 具身数据：遥操作最真但最贵，跨本体汇聚到 100 万+，仿真和世界模型能无限造但真实性存疑——仍是 VLA 最大瓶颈",
              "MM.11.4")
dst = [("遥操作采集", "ALOHA · UMI", ORANGE), ("跨本体汇聚", "OXE · DROID", BLUE), ("仿真 + 域随机化", "Isaac · MuJoCo · ManiSkill", GREEN),
       ("生成式合成", "Cosmos 世界模型 · 人类视频隐动作", PURPLE)]
for k, (nm, sub, col_) in enumerate(dst):
    x0 = SX0 + k * SW
    f.rect(x0, c + 4, SW - 14, 24, col_, "none", 0, 4, op=0.85)
    f.text(x0 + (SW - 14) / 2, c + 21, nm, 11, "middle", "bold", "#FFFFFF", halo=False)
    N(x0, c + 46, sub, col_, 10, weight="bold")
    if k < 3:
        f.arrow(x0 + SW - 13, c + 16, x0 + SW - 1, c + 16, INK, 1.2)
for j, a in enumerate(["规模（条）", "真实度", "单条成本"]):
    N(SX0 - 12, c + 84 + j * 50, a, INK, 11, "end", "bold")
    f.line(60, c + 60 + j * 50, 1140, c + 60 + j * 50, "#EEF0F3", 0.8)
scale = [("单个实验室：数百–数千（示意）", 2.5e3, ORANGE), ("DROID 7.6 万 · 564 场景；OXE 100 万+ · 22 种机器人", 1e6, BLUE),
         ("可按需扩（示意）", 1e7, GREEN), ("可按需扩（示意）", 1e7, PURPLE)]
for k, (lab, v, col_) in enumerate(scale):
    x0 = SX0 + k * SW
    w_ = 30 * math.log10(v / 100)
    f.rect(x0, c + 70, w_, 12, col_, "none", 0, 2, op=0.8)
    for li, ln in enumerate(wrap(lab, 9.5, SW - 20, 2)):
        N(x0, c + 96 + li * 12, ln, col_, 9.5, weight="bold")
for k, (real, cost) in enumerate([(3, 3), (3, 2), (2, 1), (1, 1)]):
    x0 = SX0 + k * SW
    for i in range(3):
        f.dot(x0 + 8 + i * 18, c + 130, 6, (GREEN if i < real else "#FFFFFF"), GREEN)
        f.dot(x0 + 8 + i * 18, c + 180, 6, (RED if i < cost else "#FFFFFF"), RED)
    N(x0 + 64, c + 134, ["真机真场景", "真机、多本体", "sim-to-real 有差距", "真实性待验证"][k], MUTED, 9.5)
    N(x0 + 64, c + 184, ["人手一条条示范", "汇聚现成数据", "域随机化补差距", "生成新途径"][k], MUTED, 9.5)
N(60, c + 220, "用法：OXE 让跨本体训练成为可能（RT-X、OpenVLA）；DROID 提升野外泛化；ALOHA / UMI 让采集大众化", INK, 10.5, weight="bold")
N(60, c + 238, "实心点数为相对高低（示意）；规模条为对数长度", MUTED, 10)
y = y0 + H8 + 20

y = lineage_panel(f, y, "MM4", "⑨")
finish(f, y, "MM4",
       f"账本：Whisper 用 68 万小时、80 维 log-Mel、30 秒窗口（3,000 帧）· CTC 前向求和 P(洪杯子)={p_hong:.3f}、P(红杯子)={p_red:.3f}（后验示意）· "
       f"RVQ 从 1 层到 8 层误差 {rel[0] * 100:.0f}% 降到 {rel[-1] * 100:.0f}%（本例算得）· EnCodec 每秒 600 个、码率 1.5–24 kbps · "
       "Mimi 每秒 100 个 · GLM-4-Voice 每秒 12.5 个 · 级联超过 1 秒，Moshi 理论 160 毫秒、实测约 200 毫秒 · "
       f"RT-2 每秒 {7 * TT} 个 token，FAST 非零系数 {nz} 个（本例算得）· OpenVLA 7B 胜过 55B，用 97 万条轨迹 · π0 动作块 50 Hz · "
       "扩散策略预测 16 执行 8、平均提升 46.9% · OXE 100 万+ 条、22 种机器人 · DROID 7.6 万条、564 场景 · "
       "延迟拆分、LM 分、轨迹、复合误差系数、真实度为示意")

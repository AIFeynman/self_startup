"""F1 Tokenizer 与资源账本（F.1 / F.2）。数字照抄 map.json；BPE / WordPiece 打分、新 token 初始化、6ND 曲线、ZeRO 显存、KV 可行区用 numpy 现算，
玩具语料、Unigram 概率、BLT 熵值标“示意”。"""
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
f, y = start("F1", "贯穿例子：minimind-3（64M、词表 6,400）对照 M4（2.74T、68 层、1M 上下文）")
y = graph_panel(
    f, y, "F1", "① 图谱：分词器定下词表和序列长度，它们又进了训练账（参数、FLOPs、显存）和推理账（KV、带宽）",
    lanes=[("分词器：文本怎么切", 0, 1), ("词表落进模型", 1, 2), ("训练账本", 2, 3), ("推理账本", 3, 4)],
    pos={"F.1.1": (0, 0), "F.1.2": (0, 1), "F.1.6": (0, 2),
         "F.1.3": (1, 0), "F.1.4": (1, 1), "F.1.5": (1, 2),
         "F.2.1": (2, 0), "F.2.2": (2, 1), "F.2.3": (2, 2), "F.2.7": (2, 3),
         "F.2.6": (3, 0), "F.2.5": (3, 1), "F.2.4": (3, 2)},
    edges=[("F.1.1", "F.1.2", "字节兜底 / 按概率剪", "evo"), ("F.1.1", "F.1.3", "合并几次 = 词表多大", "use"),
           ("F.1.2", "F.1.6", "多语言膨胀", "cause"), ("F.1.3", "F.1.4", "加 token 再付 V·d", "use"),
           ("F.1.4", "F.1.5", "新特殊 token 要对齐", "use"), ("F.1.3", "F.2.1", "V·d 进参数账", "use"),
           ("F.2.1", "F.2.2", "N_{active} 进 6ND", "use"), ("F.2.6", "F.2.2", "块内 FLOPs 累加", "use"),
           ("F.2.2", "F.2.5", "MFU 低查 Roofline", "solve"), ("F.2.2", "F.2.3", "同一 N 算显存", "pair"),
           ("F.2.3", "F.2.4", "训练显存 ↔ 推理 KV", "pair"), ("F.2.4", "F.2.5", "KV 字节定强度", "cause"),
           ("F.2.3", "F.2.7", "按 FLOPs 分阶段", "use")],
    cols=4, rows=4, row_gap=62, ids="F.1–F.2 · 13 个知识点")


def H(x, yy, s, col=INK, size=12, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=10.5, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.8, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, fill, st, size=11, col=INK, sw=1.0, r=3):
    f.rect(x, yy, w, h, fill, st, sw, r)
    if s:
        f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", "bold", col, halo=False)


def kc(x, yy, w, h, s, kind="gray", col=INK, size=10.5, hot=False):
    fill, st = KIND[kind]
    cell(x, yy, w, h, s, fill, RED if hot else st, size, col, 1.6 if hot else 1)
    return x + w


def vsep(x, y0_, y1_):
    f.line(x, y0_, x, y1_, "#D5DAE1", 1, dash=True)


def hsep(yy, x0=48, x1=1152):
    f.line(x0, yy, x1, yy, "#D5DAE1", 1, dash=True)


def logax(x0, y0_, w, h, xlo, xhi, ylo, yhi):
    fx = lambda v: x0 + w * (math.log10(v) - xlo) / (xhi - xlo)  # noqa: E731
    fy = lambda v: y0_ + h - h * (math.log10(v) - ylo) / (yhi - ylo)  # noqa: E731
    f.line(x0, y0_ + h, x0 + w, y0_ + h, GRAY)
    f.line(x0, y0_, x0, y0_ + h, GRAY)
    return fx, fy


# ================= ② 分词算法族 =================
H2 = 852
y0 = y
c = f.section(y, H2, "② 分词算法族：BPE 按频次贪心合并，WordPiece 按似然打分，Unigram 按整体概率剪枝，BLT 干脆按熵切字节",
              "F.1.1 · F.1.2 · F.1.6")
words = [("人工智能", 5), ("智能体", 3), ("人工", 2), ("智慧", 1)]
seqs = [list(w) for w, _ in words]
MC = [ORANGE, BLUE, GREEN, PURPLE]
MK = {ORANGE: "attn", BLUE: "ffn", GREEN: "idx", PURPLE: "purple"}
color_of = {}
steps = [(None, None, sum(len(s) * n for s, (_, n) in zip(seqs, words)), [list(s) for s in seqs])]
merges = []


def pair_counts(ss):
    cnt = {}
    for s, (_, n) in zip(ss, words):
        for a, b in zip(s, s[1:]):
            cnt[(a, b)] = cnt.get((a, b), 0) + n
    return cnt


def unit_counts(ss):
    cnt = {}
    for s, (_, n) in zip(ss, words):
        for t in s:
            cnt[t] = cnt.get(t, 0) + n
    return cnt


pc0, uc0 = pair_counts(seqs), unit_counts(seqs)
for k in range(4):
    cnt = pair_counts(seqs)
    (a, b), n = max(cnt.items(), key=lambda kv: kv[1])
    merges.append((a, b, n))
    color_of[a + b] = MC[k]
    new = []
    for s in seqs:
        t, i = [], 0
        while i < len(s):
            if i + 1 < len(s) and s[i] == a and s[i + 1] == b:
                t.append(a + b)
                i += 2
            else:
                t.append(s[i])
                i += 1
        new.append(t)
    seqs = new
    steps.append((a + b, n, sum(len(s) * m for s, (_, m) in zip(seqs, words)), [list(s) for s in seqs]))

H(60, c + 8, "a. BPE 一步步：玩具语料 4 种词（示意），每步并全语料最高频的相邻对")
CW, RH = 22, 40
for r_, (tok, n, tot, ss) in enumerate(steps):
    yy = c + 22 + r_ * RH
    if tok is None:
        H(60, yy + 17, "初始：按字", INK, 11)
    else:
        H(60, yy + 12, f"第 {r_} 步", color_of[tok], 11)
        a, b, _ = merges[r_ - 1]
        N(60, yy + 28, f"{a}+{b}（{n} 次）", color_of[tok], 10)
    x = 156
    for s, (_, cnum) in zip(ss, words):
        for t in s:
            w = CW * len(t)
            colr = color_of.get(t)
            cell(x, yy, w - 2, 26, t, KIND[MK[colr]][0] if colr else "#FFFFFF", colr or GRAY, 11, INK, 2.0 if t == tok else 1.0)
            x += w
        N(x + 3, yy + 18, f"×{cnum}", MUTED, 10)
        x += 32
    bw = tot * 2.2
    f.rect(520, yy + 6, bw, 14, RED if r_ == 0 else (GREEN if r_ == 4 else "#C3C9D3"), "none", 0, 2)
    H(526 + bw, yy + 18, f"{tot}", RED if r_ == 0 else (GREEN if r_ == 4 else INK), 10.5)
N(520, c + 14, "token 总数", MUTED, 10, weight="bold")
my = c + 230
x = 60
N(60, my + 14, "merges 表 = 分词器的“权重”，按顺序重放：", INK, 10.5, weight="bold")
x = 330
for k, (a, b, n) in enumerate(merges):
    x = f.pill(x, my + 2, f"{k + 1}. {a}+{b}", MC[k], 10) + 6
N(60, my + 36, "只换 vocab 不换 merges → 切法变了、没有报错；minimind 6,400 词表训完即锁死", RED, 10.5, weight="bold")

# b. 同一语料，BPE vs WordPiece 选哪一对
RX = 680
vsep(RX - 18, c + 2, c + 270)
H(RX, c + 8, "b. 同一语料第 1 步：BPE 与 WordPiece 选的不是同一对（算得）")
pairs = sorted(pc0, key=lambda p: -pc0[p])
freq = np.array([pc0[p] for p in pairs], float)
wp = np.array([pc0[p] / (uc0[p[0]] * uc0[p[1]]) for p in pairs])
N(RX, c + 28, "BPE 分数 = 对的频次", ORANGE, 10, weight="bold")
N(RX + 236, c + 28, "WordPiece = 频次(ab) / 频次(a)·频次(b)", PURPLE, 10, weight="bold")
for i, p in enumerate(pairs):
    yy = c + 40 + i * 26
    N(RX + 40, yy + 14, p[0] + p[1], INK, 11, "end", "bold")
    w1 = freq[i] / freq.max() * 150
    f.rect(RX + 48, yy + 3, w1, 16, ORANGE, RED if i == int(freq.argmax()) else "none", 1.6, 2, op=1 if i == int(freq.argmax()) else 0.45)
    N(RX + 52 + w1, yy + 15, f"{freq[i]:.0f}", ORANGE, 10, weight="bold")
    w2 = wp[i] / wp.max() * 150
    f.rect(RX + 236, yy + 3, w2, 16, PURPLE, RED if i == int(wp.argmax()) else "none", 1.6, 2, op=1 if i == int(wp.argmax()) else 0.45)
    N(RX + 240 + w2, yy + 15, f"{freq[i]:.0f}/({uc0[p[0]]}·{uc0[p[1]]}) = {wp[i]:.3f}", PURPLE, 9.5, weight="bold")
bp, wpp = pairs[int(freq.argmax())], pairs[int(wp.argmax())]
f.verdict(RX, c + 184, True, f"BPE 并「{bp[0] + bp[1]}」：出现最多就并", 10.5)
f.verdict(RX, c + 204, True, f"WordPiece 并「{wpp[0] + wpp[1]}」：两字几乎只一起出现，信息量更大", 10.5)
N(RX, c + 226, "「智」也常跟「慧」走，所以「智能」的 PMI 被摊薄；BERT / GNMT 用 WordPiece", MUTED, 10)
N(RX, c + 244, "BPE-dropout：训练时随机跳过部分合并 → 同一词多种切法，推理仍确定", MUTED, 10)

# c. 同一串 5 种切法
cy = c + 296
hsep(cy - 18)
H(60, cy, "c. 同一串「人工智能体饕」：5 种分词器的切法与 token 数（「饕」不在词表里；UTF-8 一个汉字 3 字节）")
rows = [("字符级", ["人", "工", "智", "能", "体", "<unk>"], ["gray"] * 5 + ["red"], False, "不认识的字只能 <unk>"),
        ("BPE（a 的 4 条 merges）", ["人工智能", "体", "<unk>"], ["idx", "gray", "red"], False, "贪心按合并顺序：先吃掉人工智能"),
        ("Byte-level BPE", ["人工智能", "体", "E9", "A5", "95"], ["idx", "gray", "emb", "emb", "emb"], True, "256 个字节兜底：没有 <unk>，可无损还原"),
        ("Unigram（Viterbi）", ["人工", "智能体", "E9", "A5", "95"], ["attn", "purple", "emb", "emb", "emb"], True, "选 人工|智能体：0.08×0.06 > 0.10×0.03（示意）"),
        ("BLT 字节 + 熵切 patch", ["人工 ·6B", "智能体 ·9B", "饕 ·3B"], ["ffn", "ffn", "ffn"], True, "没有词表；高熵处开新 patch（熵值示意）")]
for k, (nm, toks, kinds, ok, why) in enumerate(rows):
    yy = cy + 16 + k * 34
    N(222, yy + 17, nm, INK, 11, "end", "bold")
    x = 232
    for t, kd in zip(toks, kinds):
        w = max(30, 15 * len(t) + 8) if not t.isascii() or t == "<unk>" else 30
        if kd == "red":
            cell(x, yy + 2, w, 24, t, "#FDE2E1", RED, 10.5, RED)
        else:
            kc(x, yy + 2, w, 24, t, kd, INK, 10.5)
        x += w + 4
    H(x + 6, yy + 19, f"{len(toks)} 个", GREEN if ok else RED, 11)
    f.verdict(610, yy + 19, ok, why, 10.5)
N(60, cy + 196, "Unigram 反着来：从超大候选表起，EM 估子词概率，每轮删掉似然损失最小的 10–20%", MUTED, 10.5)
N(640, cy + 196, "SentencePiece 把空格当 ▁、开 byte_fallback，适合中日文", MUTED, 10.5)

# d. 预分词与数字
dy = cy + 226
hsep(dy - 12)
H(60, dy + 6, "d. 合并之前先过预分词正则：合并不跨块，数字怎么分组也在这一步定")
blocks = ["I", "␣love", "␣dog", ".", "␣dog", "!"]
x = 60
for b in blocks:
    w = 14 + 8.5 * len(b)
    kc(x, dy + 18, w, 24, b, "ffn", INK, 10.5)
    x += w + 6
f.verdict(x + 8, dy + 35, False, "「dog.」这种跨标点 token 永远合不出", 10.5)
nums = [("左→右 3 位", ["123", "456", "7"], False, "和千分位错开，位值对不齐"),
        ("右→左 3 位", ["1", "234", "567"], True, "与千分位对齐，算术准确率更高（2024）"),
        ("单数字", ["1", "2", "3", "4", "5", "6", "7"], True, "PaLM / Llama：位值对齐，加法泛化好")]
for k, (nm, toks, ok, why) in enumerate(nums):
    yy = dy + 54 + k * 30
    N(140, yy + 16, f"1234567 {nm}", INK, 10.5, "end", "bold")
    x = 150
    for t in toks:
        w = 10 + 9 * len(t)
        kc(x, yy, w, 22, t, "idx" if ok else "gray", INK, 10.5, hot=not ok)
        x += w + 3
    f.verdict(x + 10, yy + 16, ok, why, 10.5)
N(640, dy + 70, "代码：连续空格 / 缩进合成多空格 token，Python 缩进不再浪费序列", MUTED, 10.5)
N(640, dy + 90, "多语言：同一内容 token 数可差 2–15 倍 → 上下文容量与计费都差这么多", MUTED, 10.5)
N(640, dy + 110, "Llama 3 额外加 28K 非英文 token 平衡词表", MUTED, 10.5)

# e. 改进
ey = dy + 156
hsep(ey - 12)
H(60, ey + 6, "e. 每一步对准前者一个弱点")
imp = [("WordPiece 2012/2016", "频次 → 似然增益选对，偏向更有信息量的子词", "GNMT、BERT 采用", PURPLE),
       ("Byte-level BPE 2019", "基础符号从字符换成 256 字节 + 预分词正则", "无 <unk>，词表 50,257", GREEN),
       ("ByT5 → MEGABYTE → BLT", "纯字节序列长 3–4 倍 → 固定 patch → 按下一字节熵动态切 patch", "BLT 8B 同 FLOPs 追平 BPE", BLUE)]
for k, (nm, what, eff, col_) in enumerate(imp):
    by_ = ey + 18 + k * 28
    f.rect(60, by_, 186, 22, col_, "none", 0, 11, op=0.14)
    N(70, by_ + 15, nm, col_, 10.5, weight="bold")
    N(258, by_ + 15, what, INK, 10.5)
    N(1140, by_ + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
y = y0 + H2 + 20

# ================= ③ 词表大小 + 新 token 初始化 =================
H3 = 576
y0 = y
c = f.section(y, H3, "③ 词表越大序列越短，但 V×d 线性变大：小模型被吃掉 66%；新 token 随机初始化会让它一出生就霸占 softmax",
              "F.1.3 · F.1.4")
H(60, c + 6, "主流词表（对数轴）")
LX0, LW = 60, 520
lo, hi = math.log10(4000), math.log10(260000)
lx = lambda v: LX0 + LW * (math.log10(v) - lo) / (hi - lo)  # noqa: E731
f.line(LX0, c + 60, LX0 + LW, c + 60, GRAY, 1.2)
for t in (10000, 100000):
    f.line(lx(t), c + 54, lx(t), c + 66, GRAY)
    N(lx(t), c + 80, f"{t:,}", MUTED, 9.5, "middle")
vocs = [("minimind", 6400, RED, -1, "middle"), ("Mistral", 32000, GRAY, -1, "middle"), ("Yi", 64000, GRAY, -1, "middle"),
        ("Llama 3", 128000, GRAY, 1, "end"), ("Qwen2", 151643, BLUE, 1, "start"), ("M4（假设）", 200064, ORANGE, -1, "end")]
for nm, v, col, side, anc in vocs:
    f.dot(lx(v), c + 60, 5, col, col)
    H(lx(v) + {"middle": 0, "end": 4, "start": -4}[anc], c + 48 if side < 0 else c + 96, f"{nm} {v:,}", col, 10, anc)
N(60, c + 120, "中文约 1.5–1.7 字符/token，英文 4–5 字符/token；跨分词器要比 bytes/token", MUTED, 10.5)
N(60, c + 138, "最优词表随算力增长：Llama2-70B 估计应 ≥216K（Tao 2024）", MUTED, 10.5)

PX = 640
vsep(PX - 18, c, c + 260)
H(PX, c + 6, "嵌入参数 = V × d：在整个模型里占多少")
cases = [("minimind 6,400 × 768（共享）", 6400 * 768, 64e6, GREEN),
         ("换 Qwen2 151,643 × 768（共享）", 151643 * 768, 176e6, RED),
         ("M4 200,064 × 7,168 × 2（不共享）", 200064 * 7168 * 2, 2.7473e12, ORANGE)]
for k, (nm, emb, tot, col) in enumerate(cases):
    yy = c + 28 + k * 62
    H(PX, yy + 10, nm, col, 11)
    share = emb / tot
    f.stacked(PX, yy + 18, 440, 22, [(share, col, "嵌入"), (1 - share, "#C3C9D3", "主干")], show_pct=False)
    lab = f"{emb / 1e6:.1f}M / {tot / 1e6:.0f}M" if tot < 1e9 else f"{emb / 1e9:.2f}B / 2.74T"
    H(PX + 446, yy + 34, f"{share * 100:.1f}%" if share > 0.01 else f"{share * 100:.2f}%", col, 12)
    N(PX + 440, yy + 10, lab, MUTED, 10, "end")
H(PX, c + 222, "minimind 换大词表：64M → ~176M，变成“大嵌入表 + 小主干”", RED, 11)
N(PX, c + 242, "tie：6,400×768 ≈ 492 万参数一张表两用；词表常 pad 到 64/128 的倍数", MUTED, 10.5)
f.S = 6.5
H(60, c + 172, "嵌入表的形状（行 = V，按对数画）")
for k, (nm, v, col) in enumerate([("6,400", 6400, GREEN), ("151,643", 151643, RED), ("200,064", 200064, ORANGE)]):
    bx = 80 + k * 170
    hh = f.px(v)
    wd = f.px(7168 if k == 2 else 768) / 2
    f.rect(bx, c + 186, wd, hh, KIND["emb"][0], col, 1.4)
    H(bx + wd + 8, c + 186 + hh / 2, f"V = {nm}", col, 10.5)
    N(bx + wd + 8, c + 186 + hh / 2 + 16, "d = 7,168" if k == 2 else "d = 768", MUTED, 10)

# 初始化对比
iy = c + 300
hsep(iy - 14)
H(60, iy + 4, "新增 1 个特殊 token：三种初始化放进同一个 softmax 比（numpy 算得）")
N(560, iy + 4, "d = 768、V = 6,400 + 1；旧嵌入 std 0.02，旧 logit std ≈ 1", MUTED, 10)
rng = np.random.default_rng(0)
d_, V_ = 768, 6400
E = rng.normal(0, 0.02, (V_, d_))
hvec = rng.normal(0, 1 / (0.02 * math.sqrt(d_)), d_)
old = E @ hvec
inits = [("随机 std = 0.5", rng.normal(0, 0.5, d_), RED, False),
         ("均值初始化（Hewitt 2021）", E.mean(0), GREEN, True),
         ("组成式：子词嵌入均值（FOCUS）", E[[101, 2024, 3333]].mean(0), BLUE, True)]
AX0, AW = 300, 520
ax = lambda v: AX0 + AW * (v + 4) / 34  # noqa: E731
for k, (nm, e, col, ok) in enumerate(inits):
    yy = iy + 40 + k * 46
    z = np.append(old, e @ hvec)
    p = np.exp(z - z.max())
    p /= p.sum()
    loss = float(-np.log(p[:V_]).mean())
    N(AX0 - 12, yy + 4, nm, col, 11, "end", "bold")
    f.line(AX0, yy, AX0 + AW, yy, "#C3C9D3")
    hist, edges = np.histogram(old, bins=24, range=(-4, 4))
    for hv, e0 in zip(hist, edges[:-1]):
        hh = hv / hist.max() * 16
        f.rect(ax(e0), yy - hh, AW * (8 / 24) / 34 - 0.6, hh, "#C3C9D3", "none", 0, 0)
    v = float(e @ hvec)
    f.dot(ax(v), yy, 5.5, col, col)
    N(ax(v) + (8 if v < 20 else -8), yy - 20 if v < 20 else yy - 6, f"新 logit {v:.2f}", col, 10, "start" if v < 20 else "end", "bold")
    f.verdict(AX0 + AW + 20, yy + 4, ok, f"p(新) = {p[-1]:.5f}" + ("，旧 token 平均 loss " + f"{loss:.1f}" if not ok else f"（1/V = {1 / V_:.5f}）"), 10.5)
for t in (0, 10, 20, 30):
    N(ax(t), iy + 160, f"{t}", MUTED, 9, "middle")
N(AX0, iy + 176, "灰色直方图 = 6,400 个旧 token 的 logit；随机初始化让新 token 一出生 p≈1 → 前约 50 步梯度爆炸", RED, 10.5, weight="bold")
N(AX0, iy + 194, "整体换分词器：零样本迁移（2024）后短程续训即可", MUTED, 10.5)
N(AX0 + 330, iy + 194, "LoRA 扩词表：embed_tokens / lm_head 放进 modules_to_save", RED, 10.5)
y = y0 + H3 + 20

# ================= ④ 模板逐位对齐 =================
H4 = 270
y0 = y
c = f.section(y, H4, "④ 训练与推理必须逐 token ID 一致：重复 BOS、标签拆成 3 段、padding 方向用反，都不报错", "F.1.5")
H(60, c + 6, "同一轮对话编码后逐位 diff（token ID 示意）")
tr = [("BOS", "1"), ("<|im_start|>", "5"), ("user", "882"), ("\\n", "198"), ("你好", "1442"), ("<|im_end|>", "6")]
inf = [("BOS", "1"), ("BOS", "1"), ("<|im_start|>", "5"), ("user", "882"), ("\\n", "198"), ("你好", "1442")]
for r_, (nm, seq, col) in enumerate([("训练样本", tr, GREEN), ("推理服务实际拼出", inf, RED)]):
    yy = c + 22 + r_ * 50
    H(166, yy + 22, nm, col, 11, "end")
    x = 176
    for i, (t, idv) in enumerate(seq):
        bad = r_ == 1 and i >= 1
        cell(x, yy, 70, 20, t, "#FFFFFF", RED if bad else GRAY, 9.5)
        cell(x, yy + 20, 70, 16, idv, "#FDE2E1" if bad else "#F6F7F9", RED if bad else GRAY, 9.5, RED if bad else MUTED)
        x += 74
H(176, c + 136, "模板已加 BOS，编码又 add_special_tokens=True → 从第 2 位起全错位", RED, 10.5)
N(176, c + 154, "防法：启动前两边编码逐位比对；模板随模型发布（ChatML / chat_template）", MUTED, 10.5)
N(176, c + 172, "Pre-Flight 五项 10 秒核验：模板一致、标签拆词、扩词表初始化、padding side、数值探针", MUTED, 10.5)
TX = 660
vsep(TX - 14, c - 4, y0 + H4 - 14)
H(TX, c + 6, "业务标签体检：encode 后长度必须 = 1")
cell(TX, c + 22, 120, 24, "<POS>", KIND["idx"][0], GREEN, 10.5)
f.verdict(TX + 130, c + 39, True, "1 个 token", 11)
x = TX
for t in ["[PO", "SIT", "IVE]"]:
    cell(x, c + 56, 40, 24, t, "#FDE2E1", RED, 10.5)
    x += 40
f.verdict(TX + 130, c + 73, False, "3 段：生成时可能半路拼错", 11)
H(TX, c + 112, "padding 方向：训练 right，批量生成 / RL rollout 必须 left")
for r_, (nm, seq, ok) in enumerate([("right", ["你", "好", "PAD", "PAD", "→ 新"], False), ("left", ["PAD", "PAD", "你", "好", "→ 新"], True)]):
    yy = c + 126 + r_ * 36
    H(TX + 34, yy + 17, nm, GREEN if ok else RED, 11, "end")
    x = TX + 42
    for t in seq:
        pad, new = t == "PAD", t.startswith("→")
        cell(x, yy, 48, 24, t, "#F3F4F6" if pad else (KIND["idx"][0] if new and ok else "#FDE2E1" if new else "#FFFFFF"),
             GRAY if pad else (GREEN if new and ok else RED if new else GRAY), 10)
        x += 52
    f.verdict(x + 6, yy + 17, ok, "紧接 prompt 生成" if ok else "接在 <pad> 后胡言乱语", 10.5)
y = y0 + H4 + 20

# ================= ⑤ 训练账 =================
H5 = 742
y0 = y
c = f.section(y, H5, "⑤ 训练账：6ND 只数 2N，1M 位置全注意力要再加 30 倍；显存 16 B/参数，ZeRO 切状态、重算切激活",
              "F.2.1 · F.2.2 · F.2.3 · F.2.7")
H(60, c + 6, "a. 参数逐项展开（M4：hidden 7,168、专家 FFN 5,120）")
h_, fe = 7168, 5120
exp1 = 3 * h_ * fe
routed = exp1 * 384 * 64
act_exp = 5 * exp1 * 64
attn = 428.5e6 * 68
f.matrix(70, c + 30, 7168, 5120, "ffn", "", size=(46, 52), left="7,168", bottom="5,120")
H(93, c + 60, "×3", BLUE, 12, "middle")
H(130, c + 50, f"一个 SwiGLU 专家 3hf = {exp1 / 1e6:.1f}M", BLUE, 11)
H(130, c + 70, f"× 384 专家 × 64 层 = {routed / 1e9:,.1f}B", BLUE, 11)
TOT = 2.74e12
brk = [("总参 2.74T", [(routed, BLUE, "routed 专家"), (TOT - routed, "#C3C9D3", "")], f"专家占 {routed / TOT * 100:.1f}%"),
       ("激活 66.75B", [(act_exp, BLUE, "专家 35.2B"), (attn, ORANGE, "注意力+索引 29.1B"), (66.75e9 - act_exp - attn, "#C3C9D3", "")],
        "注意力约占 43%")]
for k, (nm, parts, note) in enumerate(brk):
    yy = c + 110 + k * 46
    H(60, yy + 15, nm, INK, 11)
    f.stacked(150, yy, 300, 22, parts, show_pct=False)
    H(150, yy + 38, note, BLUE if k == 0 else ORANGE, 10.5)
f.verdict(60, c + 222, True, "与报告差 +0.26% / +1.1%：配置自洽（meta 设备逐项核对）", 10.5)
N(60, c + 242, "minimind-3 MoE：总 198M、激活 64M；未公布项（词表 200,064）标假设", MUTED, 10.5)

# b. FLOPs vs position
FX0 = 560
vsep(FX0 - 24, c, c + 330)
H(FX0, c + 6, "b. M4 每 token 前向 FLOPs vs 所在位置 T：三种记账放进同一坐标系（map 数字外推）")
PX0, PY0, PW_, PH_ = FX0 + 50, c + 30, 420, 210
fx, fy = logax(PX0, PY0, PW_, PH_, math.log10(4096), math.log10(2 ** 20), 2, math.log10(6000))
Ts = np.logspace(math.log10(4096), math.log10(2 ** 20), 40)
per_tok_full = 4089 / 524288
per_tok_idx = 36.5 / 524288
curves = [("6ND 只数 2N_{a} = 136.4（与位置无关）", np.full_like(Ts, 136.4), GRAY, True),
          ("全注意力：2N + 注意力项（随 T 线性涨）", 136.4 + per_tok_full * Ts, RED, False),
          ("M4 稀疏：2N + 主分支 16.0（恒定）+ 索引器", 136.4 + 16.0 + per_tok_idx * Ts, GREEN, False)]
for v in (100, 300, 1000, 3000):
    f.line(PX0, fy(v), PX0 + PW_, fy(v), "#EEF0F3", 0.8)
    N(PX0 - 6, fy(v) + 4, f"{v:,}", MUTED, 9.5, "end")
for t, lab in [(4096, "4K"), (24576, "24K"), (131072, "128K"), (524288, "512K"), (2 ** 20, "1M")]:
    f.line(fx(t), PY0 + PH_, fx(t), PY0 + PH_ + 4, GRAY)
    N(fx(t), PY0 + PH_ + 16, lab, MUTED, 9.5, "middle")
N(PX0 - 6, PY0 - 8, "GFLOP/token", MUTED, 9.5, "end")
for k, (nm, arr, col, dash) in enumerate(curves):
    poly([(fx(t), fy(v)) for t, v in zip(Ts, arr)], col, 2.2, dash)
    f.line(PX0 + 12, PY0 + 10 + k * 16, PX0 + 34, PY0 + 10 + k * 16, col, 2.2, dash)
    N(PX0 + 40, PY0 + 14 + k * 16, nm, col, 9.5, weight="bold")
for v, col, dy_ in [(136.4 + 4089, RED, -8), (189, GREEN, -8), (136.4, GRAY, 16)]:
    f.dot(fx(524288), fy(v), 4.5, col, col)
    H(fx(524288) - 8, fy(v) + dy_, f"{v:,.0f}" if v > 1000 else f"{v:g}", col, 10.5, "end")
f.dot(fx(24576), fy(153), 4.5, GREEN, GREEN)
H(fx(24576) + 4, fy(153) - 8, "24K：153", GREEN, 10)
N(PX0, PY0 + PH_ + 36, "512K：注意力项 4,089 是稀疏版 22 倍；稀疏版只比 24K 多 23%", RED, 10.5, weight="bold")
N(PX0, PY0 + PH_ + 54, "全注意力 1M 处注意力项是 2N 的 30 倍 → MoE 用 6·N_{active}·D 还得加这一项", MUTED, 10.5)
N(PX0, PY0 + PH_ + 72, "每 token 训练 = 前向 2N + 反向 4N；开检查点 8N（HFU 计，MFU 不计）", MUTED, 10.5)

# wall clock
N_, D_ = 64e6, 2.8e8
C_ = 6 * N_ * D_
wy = c + 270
H(60, wy, f"墙钟 t = 6ND ÷（峰值 × MFU 0.35）：minimind {C_ / 1e17:.2f}×10^{{17}} FLOPs（估算）", INK, 11)
for k, (nm, pk) in enumerate([("3090 70T", 70e12), ("A10 125T", 125e12), ("H100 990T", 990e12)]):
    t = C_ / (pk * 0.35)
    yy = wy + 12 + k * 24
    N(130, yy + 13, nm, INK, 10.5, "end")
    f.rect(136, yy + 2, t / 4400 * 200, 15, BLUE, "none", 0, 3)
    H(142 + t / 4400 * 200, yy + 14, f"{t / 60:.0f} 分钟", BLUE, 10.5)
N(60, wy + 98, "MFU 标杆：PaLM 46.2%，Llama 3 405B 38–43%", DARK, 10.5, weight="bold")
N(330, wy + 98, "8 卡 < 25% 先查 padding / packing / IO", MUTED, 10.5)

# c. 显存：同一 7B、8 卡，6 种方案
my = c + 404
hsep(my - 14)
H(60, my + 4, "c. 同一个 7B、8 卡数据并行、序列 4,096：每卡显存怎么被一步步切小（算得）")
N(640, my + 4, "h = 4,096、32 头、32 层、b = 1；GB = 10^{9} B", MUTED, 10)
P, G8 = 7e9, 8
Lact = (34 * 4096 * 4096 + 5 * 32 * 4096 * 4096) * 32 / 1e9
Lsel = 34 * 4096 * 4096 * 32 / 1e9
schemes = [("数据并行基线", 2, 2, 12, Lact, "每卡一整份 16 B/参数"),
           ("ZeRO-1：切优化器状态", 2, 2, 12 / G8, Lact, "12 B 状态 ÷ 8"),
           ("ZeRO-2：再切梯度", 2, 2 / G8, 12 / G8, Lact, "梯度也 ÷ 8"),
           ("ZeRO-3：再切权重", 2 / G8, 2 / G8, 12 / G8, Lact, "三样全 ÷ 8；激活成了大头"),
           ("+ 选择性重算 / FlashAttention", 2 / G8, 2 / G8, 12 / G8, Lsel, "去掉 5as/h 的 s² 项，额外计算 2–4%"),
           ("+ 8-bit Adam", 2 / G8, 2 / G8, (4 + 2) / G8, Lsel, "m、v 8 B → 2 B（状态省约 75%）")]
SX0, SW = 300, 560
sc = SW / 220
for k, (nm, w_, g_, o_, a_, note) in enumerate(schemes):
    yy = my + 20 + k * 34
    parts = [(w_ * P / 1e9, GRAY, "权重"), (g_ * P / 1e9, ORANGE, "梯度"), (o_ * P / 1e9, PURPLE, "优化器"), (a_, RED, "激活")]
    tot = sum(p[0] for p in parts)
    N(SX0 - 10, yy + 15, nm, INK, 10.5, "end", "bold")
    x = SX0
    for v, col, lab in parts:
        f.rect(x, yy + 2, v * sc, 18, col, "none", 0, 1, op=0.85)
        if v * sc > 70:
            f.text(x + v * sc / 2, yy + 15, f"{lab} {v:.1f}", 9.5, "middle", "bold", "#FFFFFF", halo=False)
        x += v * sc
    H(x + 6, yy + 15, f"{tot:.1f} GB", GREEN if tot < 80 else RED, 10.5)
    N(x + 70, yy + 15, note, MUTED, 9.5)
f.line(SX0 + 80 * sc, my + 16, SX0 + 80 * sc, my + 20 + 6 * 34, RED, 1.2, dash=True)
H(SX0 + 80 * sc + 4, my + 20 + 6 * 34 + 10, "H100 80 GB", RED, 10)
N(60, my + 20 + 6 * 34 + 10, "激活每层 s·b·h·(34 + 5as/h) 字节（Korthikanti）", MUTED, 10)
N(60, my + 20 + 6 * 34 + 28, "MoE 的状态按总参算：minimind-moe 198M → AdamW 状态 2.4 GB；按激活 64M 估会严重低估", RED, 10.5, weight="bold")
N(640, my + 20 + 6 * 34 + 28, "minimind MoE 激活同为 64M 却慢 40%：.item() 同步点 + 198M 全参更新", MUTED, 10.5)
y = y0 + H5 + 20

# ================= ⑥ 推理账 =================
H6 = 600
y0 = y
c = f.section(y, H6, "⑥ 推理账：KV 字节决定装几条请求，五种注意力上限差 256 倍；算术强度对比拐点 295 决定卡在哪",
              "F.2.4 · F.2.5 · F.2.6 · F.2.7")
H(60, c + 6, "a. 单请求 KV vs 上下文长度（68 层，统一按 FP8 1 B/元素；H_{q}=128、d_{h}=256 的同一模型）")
KX0, KY0, KW, KH = 110, c + 34, 470, 250
kx, ky = logax(KX0, KY0, KW, KH, 3, 6.3, -3, 4)
LGX, LGY = kx(7e4), ky(0.3)
kvs = [("MHA", 65536, RED), ("GQA-8", 4096, ORANGE), ("MQA（K、V 分存）", 512, BLUE), ("MLA 512+64", 576, PURPLE),
       ("M4 共享 c_{j}", 256, GREEN)]
for v, lab in [(0.001, "1 MB"), (0.01, "10 MB"), (0.1, "100 MB"), (1, "1 GB"), (10, "10 GB"), (100, "100 GB"), (1000, "1 TB"), (10000, "10 TB")]:
    f.line(KX0, ky(v), KX0 + KW, ky(v), "#EEF0F3", 0.8)
    N(KX0 - 6, ky(v) + 4, lab, MUTED, 9.5, "end")
for t, lab in [(1e3, "1K"), (1e4, "10K"), (1e5, "100K"), (1e6, "1M")]:
    N(kx(t), KY0 + KH + 16, lab, MUTED, 9.5, "middle")
N(KX0 + KW, KY0 + KH + 32, "上下文 token 数（对数）", MUTED, 9.5, "end")
f.line(KX0, ky(24), KX0 + KW, ky(24), DARK, 1.4, dash=True)
f.line(LGX, LGY + 80, LGX + 20, LGY + 80, DARK, 1.4, dash=True)
H(LGX + 26, LGY + 84, "24 GB 预算：交点 = 能放几 token", DARK, 9.5)
Tk = np.logspace(3, 6.3, 30)
lab_y = {}
for nm, e, col in kvs:
    gb = e * 68 * Tk / 1e9
    poly([(kx(t), ky(v)) for t, v in zip(Tk, gb) if 1e-3 <= v <= 1e4], col, 2.2 if "M4" in nm else 1.6)
    tmax = 24e9 / (e * 68)
    if tmax < 2e6:
        f.dot(kx(tmax), ky(24), 4.5, col, col)
for nm, e, col, dx, dy_, anc in [("MHA", 65536, RED, 6, -8, "start"), ("GQA-8", 4096, ORANGE, -6, -8, "end"),
                                 ("MLA", 576, PURPLE, -6, -8, "end"), ("MQA", 512, BLUE, -2, 18, "end"), ("M4", 256, GREEN, 8, 18, "start")]:
    tmax = 24e9 / (e * 68)
    H(kx(tmax) + dx, ky(24) + dy_, f"{nm} {tmax / 1e3:,.1f}K" if tmax < 1e6 else f"{nm} {tmax / 1e6:.2f}M", col, 9.5, anc)
for k, (nm, e, col) in enumerate(kvs):
    f.line(LGX, LGY + k * 16, LGX + 20, LGY + k * 16, col, 2.2)
    N(LGX + 26, LGY + 4 + k * 16, f"{nm}   e = {e:,}", col, 9.5, weight="bold")
N(60, KY0 + KH + 52, "1M（2^{20}）：MHA 4,352 GiB · GQA-8 272 · MLA 38.3 · M4 17.0（含索引器 19.1）", INK, 10.5, weight="bold")
N(60, KY0 + KH + 70, "并发 n = ((1−r)·G·M_{HBM} − W) / KV_{req}：权重约 1.48 TB 先占 HBM，r 预留 10%", MUTED, 10.5)
N(60, KY0 + KH + 88, "MHA 换 BF16 再减半：24 GB 只放约 2,700 token；KIVI 2-bit / SSD 卸载再扩并发", MUTED, 10.5)

RX0 = 700
vsep(RX0 - 40, c, c + 380)
H(RX0 - 20, c + 6, "b. Roofline（H100 SXM：989 TFLOPS、3.35 TB/s）")
RY0, RW, RH_ = c + 30, 400, 230
xlo, xhi, ylo, yhi = -0.3, 3.3, 0.0, 3.2
rx = lambda i: RX0 + RW * (math.log10(i) - xlo) / (xhi - xlo)  # noqa: E731
ry = lambda p: RY0 + RH_ - RH_ * (math.log10(p) - ylo) / (yhi - ylo)  # noqa: E731
f.line(RX0, RY0 + RH_, RX0 + RW, RY0 + RH_, GRAY)
f.line(RX0, RY0, RX0, RY0 + RH_, GRAY)
ridge = 989e12 / 3.35e12
poly([(rx(10 ** xlo), ry(3.35 * 10 ** xlo)), (rx(ridge), ry(989)), (rx(10 ** xhi), ry(989))], INK, 2)
f.line(rx(ridge), ry(989), rx(ridge), RY0 + RH_, RED, 1, dash=True)
H(rx(ridge) + 4, RY0 + RH_ - 8, f"拐点 {ridge:.0f}", RED, 10)
for v in (1, 10, 100, 1000):
    N(rx(v), RY0 + RH_ + 14, f"{v:g}", MUTED, 9.5, "middle")
for v in (10, 100, 1000):
    N(RX0 - 4, ry(v) + 4, f"{v:g}", MUTED, 9.5, "end")
N(RX0 + RW, RY0 + RH_ + 30, "算术强度 I（FLOP/Byte，对数）", MUTED, 9.5, "end")
N(RX0 - 4, RY0 - 6, "TFLOPS", MUTED, 9.5, "end")
for nm, i, col, dx, dy_, anc in [("decode GEMV b=1 → 3T", 1, RED, 10, 4, "start"), ("GQA G=8 注意力 → 47T", 14, ORANGE, 10, 12, "start"),
                                 ("decode b=64", 64, PURPLE, 10, 12, "start"), ("M4 G=128 BF16 → 750T", 224, GREEN, -10, -10, "end"),
                                 ("FP8 448", 448, DARK, 8, 16, "start")]:
    p = min(989, 3.35 * i)
    f.dot(rx(i), ry(p), 5, col, col)
    H(rx(i) + dx, ry(p) + dy_, nm, col, 9.5, anc)
N(RX0 + 10, RY0 + 14, "带宽斜线 P = 3.35·I", MUTED, 9.5)
N(RX0 - 20, c + 300, "decode 每读 1 字节权重只算 ≈1 次 → 只用到峰值 0.3%", MUTED, 10)
N(RX0 - 20, c + 318, "注意力 I ≈ 2G(d_{k}+d_{v})/s_{KV}：G 8 → 128，14 → 224（16×）", GREEN, 10, weight="bold")
N(RX0 - 20, c + 336, "高强度 ≠ 脱离带宽受限；Roofline 应按实测峰值画", MUTED, 10)

# c. 块内 FLOPs
by = c + 400
hsep(by - 12)
H(60, by + 4, "c. 一层每 token FLOPs：注意力 4HTd_{h} 随 T 涨，FFN 6DI 不变")
ffn = 6 * 768 * 2048
Tcross = ffn / (4 * 8 * 96)
for k, T in enumerate([512, 3072, 32768]):
    at = 4 * 8 * 96 * T
    yy = by + 22 + k * 30
    H(140, yy + 14, f"T = {T:,}", INK, 10.5, "end")
    scl = 360 / 101e6
    f.rect(150, yy + 2, max(2, at * scl), 11, ORANGE, "none", 0, 2)
    f.rect(150, yy + 14, ffn * scl, 11, BLUE, "none", 0, 2)
    H(156 + max(2, at * scl), yy + 12, f"注意力 {at / 1e6:.1f}M", ORANGE, 9.5)
    H(156 + ffn * scl, yy + 24, f"FFN {ffn / 1e6:.1f}M", BLUE, 9.5)
N(640, by + 4, "minimind D=768、H=8、d_{h}=96、I=2,048", MUTED, 10)
N(640, by + 30, f"两者相等：T = 6DI / 4Hd_{{h}} = {Tcross:,.0f}", INK, 11, weight="bold")
N(640, by + 50, "FlashAttention 去掉 T² 显存（计算仍 T²）；稀疏 / 线性注意力把 T² 降为 T·k", MUTED, 10.5)
N(640, by + 70, "全链路（F.2.7）：M4 mid 20%、RL 21%（占预训练算力）= 全部的 14.2% / 14.9%", DARK, 10.5, weight="bold")
N(640, by + 90, "同样 20% 算力：稀疏买到 0.17× 预训练 token，全注意力只有 0.025×", DARK, 10.5)
N(640, by + 110, "RL 每 token ≈ rollout 2N + 训练 6N = 训练的 4/3；别用 6ND 估 RL 墙钟", MUTED, 10.5)
y = y0 + H6 + 20

y = lineage_panel(f, y, "F1", "⑦")
finish(f, y, "F1", f"账本：BPE 玩具 4 步 35→12 token；第 1 步 BPE 选「{bp[0] + bp[1]}」、WordPiece 选「{wpp[0] + wpp[1]}」（算得）· UTF-8 汉字 3 字节 · "
       "minimind 6,400×768（tie）≈ 492 万 · Qwen2 词表嵌入 66% · M4 嵌入 0.10%（词表 200,064 假设）· 随机初始化新 token p≈1（算得）· "
       "M4 专家 98.8%、注意力占激活 43% · 512K 每 token 189 vs 4,225 GFLOP · 7B 8 卡：基线 → ZeRO-3 + 重算（算得）· "
       "1M KV：MHA 4,352 GiB vs M4 17.0 GiB · 24 GB 放 M4 1.38M token · H100 拐点 295 FLOP/B，G 8→128：14→224 · 注意力=FFN 于 T≈3,072；Unigram 概率与 BLT 熵为示意")

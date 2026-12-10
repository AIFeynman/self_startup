"""A2 稀疏注意力与线性 / SSM。数字照抄 map.json（A.3 / A.4）；位置分布、门值、玩具分数标“示意”，玩具数值用代码算。"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402
from mapgraph import graph_panel  # noqa: E402

GRAY = "#8A94A6"
LIGHT = "#E7EAEF"
f, y = start("A2", "贯穿例子：M4 在 1M（1,048,576）token 上下文里的一个 query，要读哪些历史 KV")
y = graph_panel(
    f, y, "A2", "① 图谱：长上下文两条路——稀疏注意力只读挑出的 KV，线性 / SSM 把历史压进固定状态",
    lanes=[("看哪里：固定模式", 0, 1), ("挑哪里：学出来的稀疏", 1, 2), ("M4 MSA2：挑与算分离", 2, 3), ("记什么：固定大小的状态", 3, 5)],
    pos={"A.3.1": (0, 0), "A.3.2": (0, 1),
         "A.3.3": (1, 0), "A.3.4": (1, 1), "A.3.11": (1, 2), "A.3.8": (1, 3),
         "A.3.5": (2, 0), "A.3.6": (2, 1), "A.3.7": (2, 2), "A.3.9": (2, 3), "A.3.10": (2, 4),
         "A.4.1": (3, 0), "A.4.4": (3, 1), "A.4.5": (3, 2), "A.4.7": (3, 4),
         "A.4.2": (4, 0), "A.4.3": (4, 1), "A.4.6": (4, 3)},
    edges=[("A.3.1", "A.3.2", "挤掉首 token 就崩", "cause"), ("A.3.1", "A.3.3", "滑窗成一条分支", "use"),
           ("A.3.3", "A.3.4", "块级 → token 级", "evo"),
           ("A.3.3", "A.3.5", "三分支 → 双分支", "evo"), ("A.3.4", "A.3.6", "token 级 I/O 碎", "evo"),
           ("A.3.4", "A.3.11", "先 dense 再切", "pair"), ("A.3.11", "A.3.8", "indexer 一起学", "use"),
           ("A.3.5", "A.3.6", "块多大", "use"), ("A.3.6", "A.3.7", "块内怎么打分", "use"),
           ("A.3.7", "A.3.9", "max 的两层", "use"), ("A.3.8", "A.3.9", "KL 训练索引头", "use"),
           ("A.3.9", "A.3.10", "输入提前 2 层", "use"),
           ("A.4.1", "A.4.4", "补上遗忘", "solve"), ("A.4.4", "A.4.5", "先擦后写", "evo"),
           ("A.4.2", "A.4.3", "扫描 → 矩阵乘", "evo"), ("A.4.3", "A.4.1", "统一成掩码注意力", "pair"),
           ("A.4.5", "A.4.7", "3:1 混合", "use"), ("A.4.6", "A.4.7", "7:1 混合", "use")],
    cols=5, rows=5, card_w=178, row_gap=62, ids="A.3–A.4 · 18 个知识点")


def cell(x, yy, w, h, s, fill, st, size=10, col=INK, sw=0.8):
    f.rect(x, yy, w, h, fill, st, sw, 2)
    if s != "":
        f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", "bold", col, halo=False)


def polyline(pts, col, sw=2, dash=False):
    d = ' stroke-dasharray="6 4"' if dash else ""
    f.out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{col}" stroke-width="{sw}"{d}/>')


def softmax(z):
    m = max(z)
    e = [math.exp(v - m) for v in z]
    return [v / sum(e) for v in e]


def sep(x, y1, y2):
    f.line(x, y1, x, y2, "#D5DAE1", 1, dash=True)


def hsep(yy):
    f.line(48, yy, 1152, yy, "#D5DAE1", 1, dash=True)


T = 1_048_576

# ================= ② 读哪些 KV =================
H2 = 560
y0 = y
y = f.section(y, H2, "② 同一个 1M 上下文的 query：全注意力读 104 万个 token，稀疏法只读几千，差别在针还在不在", "A.3.1 · A.3.2 · A.3.3 · A.3.4 · A.3.6")
SX, NC = 270, 64
CW = 8.4
NEEDLE = 23
f.text(SX, y + 4, "1M 历史切成 64 格（每格 16K token），最右是当前 query；红框 = 针（示意位置）", 9.5, "start", "normal", MUTED)
f.text(842, y + 4, "每 query 读的 token（对数）", 9.5, "start", "normal", MUTED)
f.text(1140, y + 4, "针", 9.5, "end", "bold", MUTED)
nsa = (T - 32) // 16 + 1 + 16 * 64 + 512
random.seed(3)
sel_msa = sorted(set(random.sample(range(2, 62), 10)) | {NEEDLE})
sel_dsa = sorted(set(random.sample(range(1, 63), 18)) | {NEEDLE})
sel_nsa = sorted(set(random.sample(range(1, 62), 6)) | {NEEDLE})
rows = [("全注意力", "每 query 读全部历史", T, True, ORANGE),
        ("SWA（Mistral）", "只读最近 w = 4,096", 4096, False, BLUE),
        ("Sink + 滑窗", "StreamingLLM：前 4 token + 窗口", 4 + 4096, False, BLUE),
        ("NSA", "压缩块 32/步长 16 + 选 16×64 + 窗口 512", nsa, True, PURPLE),
        ("DSA", "FP8 indexer 打分，token 级 top-2,048", 2048, True, GREEN),
        ("MSA2（M4）", "k = 128 块 × B_{k} = 16，首块 + 局部块必选", 2048, True, DARK)]
for k, (nm, how, n, hit, col) in enumerate(rows):
    yy = y + 22 + k * 50
    m4 = k == 5
    if m4:
        f.rect(52, yy - 6, 1096, 46, "#FFF7ED", ORANGE, 1.2, 8)
    f.text(60, yy + 12, nm, 12, "start", "bold", DARK if m4 else INK)
    f.text(60, yy + 29, how, 9.5, "start", "normal", MUTED)
    for c in range(NC):
        fill, op = LIGHT, 1.0
        if k == 0:
            fill = "#F6C79A"
        elif k == 3:
            fill = "#D9CFF0"
        cx = SX + c * CW
        f.rect(cx, yy, CW - 1, 22, fill, "none", 0, 1, op)
    if k in (1, 2, 3):
        f.rect(SX + 63 * CW, yy, CW - 1, 22, BLUE if k < 3 else PURPLE, "none", 0, 1)
    if k == 2:
        f.rect(SX, yy, 3, 22, RED, "none", 0, 0)
    if k == 3:
        for c in sel_nsa:
            f.rect(SX + c * CW + 1, yy, 4, 22, PURPLE, "none", 0, 0)
    if k == 4:
        for c in sel_dsa:
            f.rect(SX + c * CW + 3, yy + 3, 1.8, 16, GREEN, "none", 0, 0)
    if k == 5:
        for c in sel_msa:
            f.rect(SX + c * CW + 2, yy, 3.5, 22, ORANGE, "none", 0, 0)
        f.rect(SX, yy, 3.5, 22, RED, "none", 0, 0)
        f.rect(SX + 63 * CW + 2, yy, 5, 22, BLUE, "none", 0, 0)
    f.rect(SX + NEEDLE * CW - 1, yy - 2, CW + 1, 26, "none", RED, 1.6, 2)
    w = 10 + 150 * math.log(n / 2048) / math.log(T / 2048)
    f.rect(842, yy + 2, w, 18, col, "none", 0, 3, op=0.85)
    f.text(848 + w, yy + 16, f"{n:,}", 11, "start", "bold", DARK if m4 else INK)
    f.text(1140, yy + 16, "✓" if hit else "✗", 15, "end", "bold", GREEN if hit else RED)
f.text(SX, y + 326, "SWA 感受野 ≈ 层数 × w，但窗口外的针一律召回不到；红竖条 = sink 首 token", 9.5, "start", "normal", MUTED)
f.text(842, y + 326, "NSA 的 6.7 万主要是压缩 key（估算）", 9.5, "start", "normal", MUTED)

by = y + 352
hsep(by - 10)
f.text(60, by + 8, "局部 / 全局层交替：Gemma 2 → Gemma 3", 12, "start", "bold")
for k, (nm, pat, note) in enumerate([("Gemma 2 · 1:1", "LGLGLG", "窗口 4,096"), ("Gemma 3 · 5:1", "LLLLLG", "窗口 1,024，KV 大幅下降")]):
    yy = by + 24 + k * 36
    f.text(60, yy + 15, nm, 10.5, "start", "bold")
    for j, ch in enumerate(pat):
        g = ch == "G"
        cell(170 + j * 34, yy, 30, 22, "全" if g else "窗", "#F6C79A" if g else "#D6E6F5", ORANGE if g else BLUE, 10)
    f.text(380, yy + 15, note, 10, "start", "normal", MUTED)
f.text(60, by + 110, "远程依赖只靠全局层（橙）；窗口层的 KV 固定为 w 个", 10, "start", "bold", DARK)

SKX = 640
sep(SKX - 16, by - 4, by + 130)
f.text(SKX, by + 8, "为什么要留 sink：softmax 必须把概率分完", 12, "start", "bold")
sc = [4.0] + [0.0] * 8
p_all = softmax(sc)
p_cut = softmax(sc[1:])
f.text(SKX, by + 40, "有首 token", 10, "start", "bold", GREEN)
f.cells(SKX + 74, by + 26, p_all, cw=22, ch=20, vmax=1, hot={0})
f.text(SKX + 74 + 11, by + 60, f"{p_all[0]:.2f}", 9.5, "middle", "bold", RED)
f.text(SKX + 74 + 23 + 11, by + 60, f"{p_all[1]:.3f}", 9.5, "start", "normal", MUTED)
f.text(SKX, by + 90, "挤掉后", 10, "start", "bold", RED)
f.cells(SKX + 97, by + 76, p_cut, cw=22, ch=20, vmax=1)
f.text(SKX + 97 + 8 * 23 + 6, by + 90, f"每个 {p_cut[0]:.3f}，放大 {p_cut[0] / p_all[1]:.0f}×", 10, "start", "bold", RED)
f.text(SKX, by + 118, "首 token logit 4、其余 0（示意）；根治：可学习 sink logit 或输出门", 9.5, "start", "normal", MUTED)
y = y0 + H2 + 20

# ================= ③ MSA2 =================
H3 = 550
y0 = y
y = f.section(y, H3, "③ MSA2 把“挑”和“算”拆开：便宜的索引器挑 128 个小块，主分支只在 2,048 token 上做精确 softmax", "A.3.5 · A.3.6 · A.3.7 · A.3.8 · A.3.9 · A.3.10")
f.chain(60, y, ["x'_{n−2} 过本层 RMSNorm", "16 索引头 × 压缩 key", "两层 max 打分", "TopK 128 + 首块 + 局部块", "128 主头共享 A_{i}", "精确 softmax"], DARK, gap=20, size=10.5)
f.text(60, y + 42, "误差只来自漏选（全选时与 SDPA 差约 1e−6）；主分支固定 2,048 token", 10, "start", "normal", MUTED)

ay = y + 70
hsep(ay - 8)
f.text(60, ay + 10, "同样 2,048 token 预算，块切多大", 12, "start", "bold")
f.text(60, ay + 26, "64 格 = 1,024 token（每格 16）；绿点 = 真正相关的 token（示意）", 9.5, "start", "normal", MUTED)
rel = [5, 6, 27, 49]
for k, (bk, kk, nm, col) in enumerate([(1, 2048, "B_{k}=1（DSA）", GREEN), (16, 128, "B_{k}=16（MSA2）", ORANGE), (128, 16, "B_{k}=128（MSA v1）", PURPLE)]):
    yy = ay + 40 + k * 46
    f.text(60, yy + 14, nm, 10.5, "start", "bold", col)
    span_ = bk // 16 if bk >= 16 else 0
    picked = set()
    for r_ in rel:
        if bk == 128:
            picked |= set(range(r_ // 8 * 8, r_ // 8 * 8 + 8))
        else:
            picked.add(r_)
    for c in range(64):
        on = c in picked
        f.rect(190 + c * 5, yy, 4, 20, col if on else LIGHT, "none", 0, 0, 0.75 if on else 1)
    for r_ in rel:
        f.dot(190 + r_ * 5 + 2, yy + 10, 2.2 if bk == 1 else 2.5, GREEN if bk != 1 else "#fff", "#fff" if bk != 1 else GREEN, 0.8)
    cand = T // bk
    bits = int(math.log2(cand))
    blk = bk * 256
    f.text(520, yy + 9, f"k = {kk:,}，1M 候选 {cand:,}", 10, "start", "bold", INK)
    f.text(520, yy + 24, f"索引 {bits} bit，一块 {blk // 1024} KiB" if blk >= 1024 else f"索引 {bits} bit，一块 {blk} B：I/O 碎", 9.5, "start", "normal", RED if bk == 1 else MUTED)
f.text(60, ay + 188, "B_{k}=128：一个针拖进 127 个无关 token；B_{k}=16 粒度细 8×，块 = 16×256 B = 4 KiB SSD 页", 9.5, "start", "bold", DARK)

MX = 720
sep(MX - 16, ay - 4, ay + 196)
f.text(MX, ay + 10, "块分怎么聚合：16 索引头 × 4 压缩 key", 12, "start", "bold")
needle = [0.0] * 64
needle[37] = 8.0
noise = [0.5] * 64
for k, (nm, v, col) in enumerate([("含针块", needle, ORANGE), ("噪声块", noise, BLUE)]):
    yy = ay + 34 + k * 82
    f.text(MX, yy + 30, nm, 10.5, "start", "bold", col)
    f.cells(MX + 56, yy, v, cw=11, ch=11, vmax=8.0, cols=16, hot={37} if k == 0 else (), color=(224, 137, 58) if k == 0 else (63, 134, 204))
    f.text(MX + 256, yy + 16, f"max {max(v):.1f}", 10.5, "start", "bold", GREEN if k == 0 else MUTED)
    f.text(MX + 256, yy + 34, f"mean {sum(v) / 64:.3f}", 10.5, "start", "bold", RED if k == 1 else MUTED)
f.verdict(MX, ay + 182, True, "max 选针块（8.0 > 0.5）", 10.5)
f.verdict(MX + 200, ay + 182, False, "mean 选噪声（0.125 < 0.5）", 10.5)

cy_ = ay + 214
hsep(cy_ - 8)
f.text(60, cy_ + 10, "索引 key 4 合 1（文档内，不跨文档）", 12, "start", "bold")
ks = [0.2, 1.5, -0.3, 0.4]
wq = softmax([v / 1.0 for v in ks])
for j, wv in enumerate(wq):
    xx = 70 + j * 46
    f.rect(xx, cy_ + 30, 36, 22, KIND["idx"][0], KIND["idx"][1], 1, 2)
    f.text(xx + 18, cy_ + 45, f"k_{{{j + 1}}}", 10, "middle", "bold")
    hh = 50 * wv
    f.rect(xx + 8, cy_ + 112 - hh, 20, hh, PURPLE, "none", 0, 2, op=0.8)
    f.text(xx + 18, cy_ + 126, f"{wv:.2f}", 9.5, "middle", "bold", PURPLE)
    f.line(xx + 18, cy_ + 52, xx + 18, cy_ + 60, GRAY, 0.8)
f.arrow(260, cy_ + 86, 296, cy_ + 86, INK, 1.2)
f.rect(300, cy_ + 74, 40, 24, PURPLE, "none", 0, 3, op=0.85)
f.text(320, cy_ + 90, "代表", 10, "middle", "bold", "#FFFFFF", halo=False)
f.text(70, cy_ + 146, "每层一个可学习 query 打 softmax 权重（分数示意）", 9.5, "start", "normal", MUTED)
f.text(70, cy_ + 164, "1M 索引 4.29 → 1.07 GFLOP/query", 10.5, "start", "bold", GREEN)
f.text(70, cy_ + 182, "每 16-token 块剩 4 个 key；主分支仍读原 KV", 9.5, "start", "normal", MUTED)

KX = 420
sep(KX - 16, cy_ - 4, cy_ + 196)
f.text(KX, cy_ + 10, "索引头怎么训：detach + KL", 12, "start", "bold")
random.seed(11)
dists = []
for h in range(8):
    raw = [random.gauss(0, 1) + (2.0 if j == 2 else 0) for j in range(5)]
    dists.append(softmax(raw))
for h in range(8):
    f.cells(KX + (h % 4) * 62, cy_ + 26 + (h // 4) * 20, dists[h], cw=10, ch=14, vmax=1, gap=1)
f.text(KX + 252, cy_ + 44, "8 个主 query 头", 9.5, "start", "bold", MUTED)
avg = [sum(d[j] for d in dists) / 8 for j in range(5)]
f.arrow(KX + 100, cy_ + 72, KX + 100, cy_ + 88, INK, 1.1)
f.text(KX + 108, cy_ + 84, "求平均 p_{avg}", 9.5, "start", "bold", INK)
f.cells(KX + 40, cy_ + 94, avg, cw=24, ch=18, vmax=1)
f.text(KX + 40 + 5 * 25 + 8, cy_ + 108, "p_{avg}", 11, "start", "bold")
qd = softmax([math.log(v) * 0.6 for v in avg])
f.cells(KX + 40, cy_ + 134, qd, cw=24, ch=18, vmax=1, color=(124, 92, 196))
f.text(KX + 40 + 5 * 25 + 8, cy_ + 148, "q（1 个索引头）", 10, "start", "bold", PURPLE)
f.text(KX + 250, cy_ + 128, "KL(p_{avg} ‖ q)", 11, "start", "bold", PURPLE)
f.text(KX + 205, cy_ + 84, "sg：梯度不回主干", 9.5, "start", "bold", RED)
f.text(KX, cy_ + 176, "128/16 = 8 头一组；只在选中集合内算（分布示意）", 9.5, "start", "normal", MUTED)

LX = 830
sep(LX - 16, cy_ - 4, cy_ + 196)
f.text(LX, cy_ + 10, "Lookahead m = 2：提前两层选块", 12, "start", "bold")
lay = [("n−2", "Attn", 0), ("n−2", "MoE", 1), ("n−1", "Attn", 2), ("n−1", "MoE", 3), ("n", "Attn", 4)]
for lid, nm, i in lay:
    yy = cy_ + 150 - i * 26
    kind = "attn" if nm == "Attn" else "ffn"
    f.rect(LX + 40, yy, 78, 20, KIND[kind][0], KIND[kind][1], 1.1, 3)
    f.text(LX + 79, yy + 14, f"{nm} {lid}", 9.5, "middle", "bold")
f.rect(LX + 34, cy_ + 66, 90, 82, "none", ORANGE, 1.3, 4, dash=True)
f.text(LX + 30, cy_ + 112, "窗口", 9.5, "end", "bold", ORANGE)
f.rect(LX + 168, cy_ + 120, 66, 22, KIND["idx"][0], KIND["idx"][1], 1.2, 3)
f.text(LX + 201, cy_ + 135, "Indexer_{n}", 9.5, "middle", "bold")
f.dot(LX + 79, cy_ + 147, 3.5, ORANGE, ORANGE)
f.path(f"M{LX + 83} {cy_ + 147} H {LX + 128}", INK, 1.2)
f.path(f"M{LX + 128} {cy_ + 147} C {LX + 140} {cy_ + 147} {LX + 150} {cy_ + 131} {LX + 166} {cy_ + 131}", INK, 1.2)
f.path(f"M{LX + 201} {cy_ + 120} V {cy_ + 56} H {LX + 120}", ORANGE, 1.3)
f.out.append(f'<polygon points="{LX + 126},{cy_ + 52} {LX + 126},{cy_ + 60} {LX + 118},{cy_ + 56}" fill="{ORANGE}"/>')
f.text(LX + 208, cy_ + 92, "A_{i}", 10, "start", "bold", ORANGE)
f.text(LX + 136, cy_ + 166, "x'_{n−2}：Attn 后、MoE 前", 9.5, "start", "normal", MUTED)
f.text(LX, cy_ + 184, "2 MoE + 1 Attn 重叠 EP 通信与 KV 预取", 9.5, "start", "bold", DARK)
y = y0 + H3 + 20

# ================= ④ 线性 / SSM / 混合 =================
H4 = 610
y0 = y
y = f.section(y, H4, "④ 另一条路：把历史压进固定大小的状态，靠衰减、门控、先擦后写决定留什么", "A.4.1 · A.4.2 · A.4.3 · A.4.4 · A.4.5 · A.4.6 · A.4.7")
PX, PY, PW, PH = 80, y + 30, 260, 130
f.text(60, y + 6, "显存随长度：KV 线性涨，状态不变", 12, "start", "bold")
f.rect(PX, PY, PW, PH, "#FFFFFF", "#C3C9D3", 1)
polyline([(PX, PY + PH), (PX + PW, PY + 6)], ORANGE, 2.4)
polyline([(PX, PY + PH - 26), (PX + PW, PY + PH - 26)], GREEN, 2.4)
f.text(PX + 10, PY + 20, "softmax：KV ∝ T", 10, "start", "bold", ORANGE)
f.text(PX + PW - 6, PY + PH - 32, "线性：S ∈ d×d 固定", 10, "end", "bold", GREEN)
f.text(PX + PW / 2, PY + PH + 14, "上下文长度 T →（示意）", 9.5, "middle", "normal", MUTED)
d_ = 128
f.text(60, PY + PH + 38, "结合律换顺序：φ(Q)(φ(K)ᵀV)", 10.5, "start", "bold", DARK)
f.text(60, PY + PH + 56, f"1M、d = {d_}：T² = {T * T:.1e} → T·d² = {T * d_ * d_:.1e}", 10, "start", "normal", MUTED)

UX = 400
sep(UX - 16, y - 4, y + 232)
f.text(UX, y + 6, "同一串写入 (a,3) (b,7) (a,5)，再问 a：只有先擦后写答对", 12, "start", "bold")
seq = [("a", 3.0), ("b", 7.0), ("a", 5.0)]
rules = [("线性注意力", "S += k vᵀ", RED, "A.4.1"), ("RetNet γ = 0.9", "S = γS + k vᵀ", ORANGE, "A.4.4"),
         ("GLA 逐通道门", "S = G ⊙ S + k vᵀ", BLUE, "A.4.4"), ("DeltaNet β = 1", "先读 Sk，按误差改", GREEN, "A.4.5")]
gates = [None, None, [(1, 1), (1, 1), (0.1, 1)], None]
for k, (nm, rule, col, pid) in enumerate(rules):
    yy = y + 28 + k * 48
    f.text(UX, yy + 14, nm, 10.5, "start", "bold", col)
    f.text(UX, yy + 30, rule, 9.5, "start", "normal", MUTED)
    S = [0.0, 0.0]
    for t, (key, v) in enumerate(seq):
        i = 0 if key == "a" else 1
        if k == 0:
            S[i] += v
        elif k == 1:
            S = [0.9 * s for s in S]
            S[i] += v
        elif k == 2:
            g = gates[2][t]
            S = [S[0] * g[0], S[1] * g[1]]
            S[i] += v
        else:
            S[i] += v - S[i]
        xx = UX + 140 + t * 104
        for j in range(2):
            cell(xx + j * 42, yy + 4, 40, 22, f"{S[j]:g}" if abs(S[j] - round(S[j])) < 1e-9 else f"{S[j]:.2f}", KIND["mamba"][0] if "mamba" in KIND else "#EEF4FB", col, 9.5)
        if k == 0:
            f.text(xx + 41, yy - 4, f"写 ({key},{v:g})", 9.5, "middle", "bold", MUTED)
    ok = abs(S[0] - 5) < 1e-9
    f.text(UX + 460, yy + 20, f"读 a = {S[0]:g}" if ok or k == 0 else f"读 a = {S[0]:.2f}", 10.5, "start", "bold", GREEN if ok else RED)
    f.text(UX + 560, yy + 20, "✓" if ok else "✗", 14, "start", "bold", GREEN if ok else RED)
f.text(UX + 140, y + 226, "格子 = 状态的 a、b 两槽；GLA 门在第 3 步把 a 槽关到 0.1（示意）", 9.5, "start", "normal", MUTED)
f.text(UX + 640, y + 52, "线性：两次写叠成 8", 9.5, "start", "normal", MUTED)
f.text(UX + 640, y + 100, "衰减：b 也被抹 10%", 9.5, "start", "normal", MUTED)
f.text(UX + 640, y + 148, "门控：会忘，但不精确", 9.5, "start", "normal", MUTED)
f.text(UX + 640, y + 196, "Delta：读出旧值再改", 9.5, "start", "bold", GREEN)

ry = y + 250
hsep(ry - 8)
f.text(60, ry + 10, "Mamba：步长 Δ 随输入变", 12, "start", "bold")
toks = ["我", "的", "猫", "，", "它", "叫"]
deltas = [0.3, 0.05, 0.4, 3.0, 0.2, 0.1]
for j, (tk, dv) in enumerate(zip(toks, deltas)):
    xx = 70 + j * 46
    abar = math.exp(-dv)
    f.text(xx + 18, ry + 40, tk, 11, "middle", "bold")
    hh = 60 * dv / 3.0
    f.rect(xx + 8, ry + 112 - hh, 20, max(hh, 1), RED if dv > 1 else BLUE, "none", 0, 2, op=0.8)
    f.text(xx + 18, ry + 128, f"{abar:.2f}", 9.5, "middle", "bold", RED if dv > 1 else GREEN)
f.text(70, ry + 146, "柱 = Δ（示意），数 = Ā = e^{−Δ}（A = −1）", 9.5, "start", "normal", MUTED)
f.text(70, ry + 164, "Δ 大 → 忘旧写新；Δ 小 → 保持", 10, "start", "bold", DARK)
f.text(70, ry + 182, "推理约 5× 吞吐，3B ≈ 2 倍大 Transformer", 9.5, "start", "normal", MUTED)

SDX = 410
sep(SDX - 16, ry - 4, ry + 192)
f.text(SDX, ry + 10, "SSD：同一件事写成带衰减掩码的注意力", 12, "start", "bold")
a = [0.9, 0.9, 0.9, 0.05, 0.9, 0.9]
L = [[(math.prod(a[j + 1:i + 1]) if i >= j else 0.0) for j in range(6)] for i in range(6)]
for i in range(6):
    for j in range(6):
        v = L[i][j]
        cell(SDX + 10 + j * 26, ry + 28 + i * 22, 24, 20, f"{v:.2f}" if 0 < v < 1 else ("1" if v == 1 else ""), f"rgba(62,154,92,{max(0.06, v):.2f})" if i >= j else "#F3F4F6", "#FFFFFF", 8.5)
f.text(SDX + 180, ry + 46, "L_{ij} = Π a_{k}", 10.5, "start", "bold", GREEN)
f.text(SDX + 180, ry + 64, "Y = (L ⊙ CBᵀ) X", 10.5, "start", "bold", DARK)
f.text(SDX + 180, ry + 88, "第 4 个 a = 0.05：之前全被切断", 9.5, "start", "normal", MUTED)
f.text(SDX + 180, ry + 106, "a 值示意，掩码代码算", 9.5, "start", "normal", MUTED)
f.text(SDX + 180, ry + 136, "分块矩阵乘用上 Tensor Core", 10, "start", "bold", DARK)
f.text(SDX + 180, ry + 154, "训练比扫描快 2–8×", 10, "start", "bold", DARK)
f.text(SDX + 180, ry + 172, "状态维 16 → 64–256", 9.5, "start", "normal", MUTED)

LGX = 820
sep(LGX - 16, ry - 4, ry + 192)
f.text(LGX, ry + 10, "Lightning：块内算注意力，块间传状态", 12, "start", "bold")
for i in range(4):
    for j in range(4):
        if j > i:
            col_, st = "#F3F4F6", "#E5E7EB"
        elif i == j:
            col_, st = KIND["attn"][0], ORANGE
        else:
            col_, st = "#DFF3E4", GREEN
        f.rect(LGX + 10 + j * 34, ry + 28 + i * 34, 32, 32, col_, st, 1, 3)
for i in range(3):
    f.arrow(LGX + 10 + i * 34 + 16, ry + 28 + i * 34 + 32 + 2, LGX + 10 + i * 34 + 16, ry + 28 + (i + 1) * 34 + 14, GREEN, 1)
f.text(LGX + 160, ry + 46, "橙：块内常规注意力", 9.5, "start", "bold", ORANGE)
f.text(LGX + 160, ry + 64, "绿：块间走递归状态 S", 9.5, "start", "bold", GREEN)
f.text(LGX + 160, ry + 82, "去掉 cumsum 串行瓶颈", 9.5, "start", "normal", MUTED)
f.text(LGX, ry + 184, "各长度训练速度恒定（4×4 块示意）", 9.5, "start", "normal", MUTED)

hy = ry + 206
hsep(hy - 8)
f.text(60, hy + 10, "混合：多数层线性 / SSM，少数 softmax 层负责精确检索", 12, "start", "bold")
hyb = [("Jamba", "MAMMMMMM", "1:7 attn:Mamba，16 专家 top-2，52B，256K"),
       ("Qwen3-Next", "LLLALLLA", "3:1 Gated DeltaNet，80B / 约 3B 激活，512 专家"),
       ("Kimi Linear", "LLLALLLA", "3:1 KDA:MLA，1M KV 减 75%，解码最高 6×"),
       ("MiniMax-01", "LLLLLLLA", "7:1 lightning，456B / 45.9B，训 1M、推 4M")]
for k, (nm, pat, note) in enumerate(hyb):
    xx = 60 + (k % 2) * 560
    yy = hy + 26 + (k // 2) * 32
    f.text(xx, yy + 15, nm, 10.5, "start", "bold")
    for j, ch in enumerate(pat):
        att = ch == "A"
        f.rect(xx + 90 + j * 15, yy + 2, 13, 18, "#F6C79A" if att else "#DFF3E4", ORANGE if att else GREEN, 0.8, 2)
    f.text(xx + 220, yy + 15, note, 9.5, "start", "normal", MUTED)
y = y0 + H4 + 20

# ================= ⑤ 同一坐标系对比 =================
H5 = 955
y0 = y
y = f.section(y, H5, "⑤ 同一坐标系：稀疏法让精确读取封顶、打分仍 ∝ T；状态法连打分都省，差别变成怎么遗忘", "A.3.1–A.3.11 · A.4.1–A.4.5")
f.text(60, y + 6, "a. 上下文 T 从 1K 到 1M，每个 query 要读的 KV 向量数（实线 = 精确注意力读的，虚线 = 索引器打分扫的；估算）", 12, "start", "bold")
CX0, CX1, CY0, CY1 = 130, 700, y + 40, y + 330
Ts = [2 ** e for e in range(10, 21)]
lx = lambda t: CX0 + (math.log2(t) - 10) / 10 * (CX1 - CX0)  # noqa: E731
ly = lambda v: CY1 - (math.log2(max(v, 1)) - 6) / 15 * (CY1 - CY0)  # noqa: E731
for e in range(6, 22, 2):
    f.line(CX0, ly(2 ** e), CX1, ly(2 ** e), "#EEF0F3", 0.8)
    f.text(CX0 - 6, ly(2 ** e) + 4, f"{2 ** e:,}" if e < 20 else "1M", 9.5, "end", "normal", MUTED)
for t in Ts[::2]:
    f.text(lx(t), CY1 + 16, f"{t // 1024}K" if t < 2 ** 20 else "1M", 9.5, "middle", "normal", MUTED)
f.text((CX0 + CX1) / 2, CY1 + 34, "上下文长度 T（对数）", 10, "middle", "normal", MUTED)
f.rect(CX0, CY0, CX1 - CX0, CY1 - CY0, "none", "#C3C9D3", 1)
curves = [
    ("全注意力", lambda t: t, ORANGE, False, 2.4),
    ("SWA w=4,096", lambda t: min(t, 4096), BLUE, False, 1.8),
    ("NSA 压缩 T/16 + 选 16×64 + 窗 512", lambda t: min(t, t / 16 + min(t, 1024) + min(t, 512)), PURPLE, False, 1.8),
    ("DSA / MSA2 主分支 2,048", lambda t: min(t, 2048), GREEN, False, 2.6),
    ("DSA 索引器：全部 T 个 key", lambda t: t, "#6B9E5A", True, 1.6),
    ("MSA2 索引器：key 4 合 1 = T/4", lambda t: t / 4, GREEN, True, 1.6),
    ("线性 / SSM：d×d 状态 ≈ 128 个向量", lambda t: 128, RED, False, 2.2),
]
for nm, fn, col, dash, sw in curves:
    polyline([(lx(t), ly(fn(t))) for t in Ts], col, sw, dash)
T1 = 2 ** 20
f.text(CX1 + 8, ly(T1) + 4, "全注意力 1,048,576", 10, "start", "bold", ORANGE)
f.text(CX1 + 8, ly(T1 / 4) + 4, "MSA2 索引 262,144（虚）", 10, "start", "bold", GREEN)
f.text(CX1 + 8, ly(T1 / 16 + 1536) + 4, "NSA ≈ 6.7 万", 10, "start", "bold", PURPLE)
f.text(CX1 + 8, ly(4096) + 4, "SWA 4,096", 10, "start", "bold", BLUE)
f.text(CX1 + 8, ly(2048) + 4, "主分支 2,048", 10, "start", "bold", GREEN)
f.text(CX1 + 8, ly(128) + 4, "状态 128×128（不随 T）", 10, "start", "bold", RED)
f.text(lx(2 ** 14) + 6, ly(2 ** 14) - 22, "DSA 索引器也扫全部 T（虚，FP8 少头所以便宜）", 9.5, "start", "bold", "#6B9E5A")
f.text(CX0 + 8, CY0 + 16, "稀疏法：精确部分封顶，打分部分仍 ∝ T", 10, "start", "bold", DARK)
f.text(CX0 + 8, CY0 + 32, "MSA2 把打分的 T 再除 4：1M 索引 4.29 → 1.07 GFLOP/query", 10, "start", "normal", MUTED)
# 右：针召回对照
RX = 960
f.text(RX - 20, y + 40, "同一个 1M 外的针（距 query 50 万 token）", 11, "start", "bold")
rows_n = [("全注意力", "✓ 必读到", GREEN), ("SWA", "✗ 窗外读不到", RED), ("NSA", "✓ 选中块则读到", GREEN),
          ("DSA", "✓ token 级 top-2,048", GREEN), ("MSA2", "✓ 选中含针块即可", GREEN), ("线性 / SSM", "？ 看有没有被遗忘", ORANGE)]
for k, (nm, s_, col) in enumerate(rows_n):
    yy = y + 62 + k * 24
    f.text(RX - 20, yy + 4, nm, 10.5, "start", "bold")
    f.text(RX + 70, yy + 4, s_, 10.5, "start", "bold", col)
f.text(RX - 20, y + 220, "稀疏法：精确，但误差全来自「漏选」", 10, "start", "normal", MUTED)
f.text(RX - 20, y + 238, "状态法：常数显存，但召回取决于 b 图", 10, "start", "normal", MUTED)

# b. 遗忘曲线
by = y + 400
hsep(by - 14)
f.text(60, by + 6, "b. 同一个 token 在第 0 步写入状态后，第 t 步还剩多少权重——五种更新规则画在一起（门值、Δ 为示意，曲线按公式算）", 12, "start", "bold")
BX0, BX1, BY0, BY1 = 130, 700, by + 36, by + 250
NT = 40
bx = lambda t: BX0 + t / NT * (BX1 - BX0)  # noqa: E731
byv = lambda v: BY1 - v * (BY1 - BY0)  # noqa: E731
f.rect(BX0, BY0, BX1 - BX0, BY1 - BY0, "none", "#C3C9D3", 1)
for v in (0, 0.25, 0.5, 0.75, 1):
    f.line(BX0, byv(v), BX1, byv(v), "#EEF0F3", 0.8)
    f.text(BX0 - 6, byv(v) + 4, f"{v:g}", 9.5, "end", "normal", MUTED)
for t in range(0, NT + 1, 10):
    f.text(bx(t), BY1 + 15, str(t), 9.5, "middle", "normal", MUTED)
f.text((BX0 + BX1) / 2, BY1 + 32, "写入后经过的步数 t", 10, "middle", "normal", MUTED)
gla_g = [0.985] * NT
gla_g[14] = 0.15
mamba_d = [0.01] * NT
mamba_d[22] = 3.0
ret = {"linear": [1.0], "retnet": [1.0], "gla": [1.0], "mamba": [1.0], "delta": [1.0]}
for t in range(NT):
    ret["linear"].append(1.0)
    ret["retnet"].append(ret["retnet"][-1] * 0.9)
    ret["gla"].append(ret["gla"][-1] * gla_g[t])
    ret["mamba"].append(ret["mamba"][-1] * math.exp(-mamba_d[t]))
    ret["delta"].append(0.0 if t + 1 >= 30 else 1.0)
spec = [("linear", "线性注意力 S += kvᵀ：永不遗忘", "#6B7280", True), ("retnet", "RetNet γ = 0.9：固定指数衰减", ORANGE, False),
        ("gla", "GLA：数据相关门，第 15 步门 = 0.15", BLUE, False), ("mamba", "Mamba：Δ 随输入，第 23 步 Δ = 3（逗号）", PURPLE, False),
        ("delta", "DeltaNet β = 1：同一个 key 再写入时才精确擦掉", GREEN, False)]
for key, lab, col, dash in spec:
    polyline([(bx(t), byv(v)) for t, v in enumerate(ret[key])], col, 2.4 if key == "delta" else 1.9, dash)
f.text(bx(32), byv(1) - 6, "线性：不忘 → 状态被挤满", 9.5, "start", "bold", "#6B7280")
f.text(bx(4) + 4, byv(ret["retnet"][4]) - 6, f"RetNet 0.9^{{t}}：t=10 剩 {0.9 ** 10:.2f}", 9.5, "start", "bold", ORANGE)
f.text(bx(15) + 6, byv(0.55), f"GLA 门关：{ret['gla'][14]:.2f} → {ret['gla'][15]:.2f}", 9.5, "start", "bold", BLUE)
f.text(bx(22) - 8, byv(0.42), f"Mamba e^{{−Δ}}：{ret['mamba'][22]:.2f} → {ret['mamba'][23]:.3f}", 9.5, "end", "bold", PURPLE)
f.text(bx(30) + 4, byv(0.5), "DeltaNet：t = 30 同 key 覆盖", 9.5, "start", "bold", GREEN)
for k, (key, lab, col, dash) in enumerate(spec):
    yy = by + 46 + k * 22
    f.line(740, yy - 4, 766, yy - 4, col, 2.2)
    f.text(774, yy, lab, 10, "start", "bold", col)
f.text(740, by + 168, "本质差异只在「谁来决定忘」：", 10.5, "start", "bold", DARK)
f.text(740, by + 186, "不忘 → 时间（γ）→ 内容（门 / Δ）→ 同 key 冲突（delta）", 10, "start", "normal", INK)
f.text(740, by + 204, "Gated DeltaNet = 门控衰减 × delta 擦写；KDA 把门细到逐通道", 10, "start", "normal", MUTED)
f.text(740, by + 222, "④ 的 (a,3)(b,7)(a,5) 读 a：只有 delta 读出 5", 10, "start", "normal", MUTED)

# c. 改进链
cy_ = by + 300
hsep(cy_ - 12)
f.text(60, cy_ + 6, "c. 每一步改的是前者哪个弱点（数字照抄材料）", 12, "start", "bold")
imp = [("SWA → NSA", "窗外针读不到 → 压缩 + 选块 + 滑窗三分支，原生可训", "64K 解码最高 11.6×", PURPLE),
       ("NSA → DSA", "块级粗选 → FP8 indexer token 级 top-2,048", "成本降，质量≈V3.1", "#6B9E5A"),
       ("DSA → MSA2", "token 级 I/O 碎 + 1M 候选 20 bit → B_{k}=16、k=128", "65,536 候选 · 16 bit · 4 KiB 页", GREEN),
       ("mean → 两层 max", "块均值稀释单点信号 → index 头 × 压缩 key 两层 max，推理零 exp", "针块 8.0 vs 0.125", GREEN),
       ("先 dense 再切 → 从零稀疏", "DSA 要 dense warm-up indexer → M4 24K 起就稀疏", "24K 前向 FLOPs ≈ 0.66", GREEN),
       ("线性 → delta → 3:1 混合", "召回弱 → 先擦后写 → 少数 softmax / MLA 层兜底", "Kimi Linear KV −75%、解码 6×", RED)]
for k, (nm, what, eff, col) in enumerate(imp):
    yy = cy_ + 20 + k * 28
    f.rect(60, yy, 190, 22, col, "none", 0, 11, op=0.14)
    f.text(70, yy + 15, nm, 10.5, "start", "bold", col)
    f.text(262, yy + 15, what, 10.5, "start", "normal", INK)
    f.text(1140, yy + 15, "→ " + eff, 10.5, "end", "bold", GREEN)
y = y0 + H5 + 20

y = lineage_panel(f, y, "A2", "⑥")
finish(f, y, "A2", "账本：滑窗 Mistral 4,096 · Gemma 2 是 1:1 窗口 4,096，Gemma 3 是 5:1 窗口 1,024 · StreamingLLM 留 4 个 token 稳定生成 400 万 · "
       "NSA 压缩 32 步长 16、选 16 块 × 64、滑窗 512，64K 解码最高 11.6 倍 · DSA 选 2,048 个 token · "
       "MSA2 块 16 × 128 块，1M 候选 65,536 个、索引 16 位、一块 4 KiB · 针块 max 8.0 对 mean 0.125 · "
       "索引计算 4.29 → 1.07 GFLOP · 提前 2 层选块，时延降约 10%、吞吐降不到 2% · 24K 前向 FLOPs 约 0.66 · "
       "Mamba 吞吐 5 倍、SSD 训练快 2–8 倍、状态 16 → 64–256 · 混合比 Jamba 1:7、Qwen3-Next 3:1、Kimi Linear 3:1（KV 降 75%、解码 6 倍）、"
       "MiniMax-01 7:1（456B / 45.9B）· 估算：⑤a 读向量数（状态 d×d 折成 d 个向量）· 示意：⑤b 门值与 Δ、针位置、玩具分数")

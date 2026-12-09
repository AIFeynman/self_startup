"""F1 Tokenizer 与资源账本。数字照抄 map.json（F.1 / F.2）；玩具语料、熵值、旧嵌入 std 等标“示意 / 假设”。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
f, y = start("F1", "贯穿例子：minimind-3（64M、词表 6,400、768 维）对照 M4（2.74T、hidden 7,168、68 层、1M 上下文）")
y = system_panel(f, y, "F1")


def cell(x, yy, w, h, s, fill, st, size=11, col=INK, sw=1.0, r=3):
    f.rect(x, yy, w, h, fill, st, sw, r)
    if s:
        f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", "bold", col, halo=False)


# ================= ② BPE 怎么做 =================
H2 = 490
y0 = y
y = f.section(y, H2, "② BPE 怎么做：每步把全语料最高频的相邻对并成新 token；35 个 token 4 步压到 12 个", "F.1.1 · F.1.2")
words = [("人工智能", 5), ("智能体", 3), ("人工", 2), ("智慧", 1)]
seqs = [list(w) for w, _ in words]
MC = [ORANGE, BLUE, GREEN, PURPLE]
color_of = {}
steps = [(None, None, sum(len(s) * c for s, (_, c) in zip(seqs, words)), [list(s) for s in seqs])]
merges = []
for k in range(4):
    cnt = {}
    for s, (_, c) in zip(seqs, words):
        for a, b in zip(s, s[1:]):
            cnt[(a, b)] = cnt.get((a, b), 0) + c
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
    steps.append((a + b, n, sum(len(s) * c for s, (_, c) in zip(seqs, words)), [list(s) for s in seqs]))

f.text(60, y + 6, "玩具语料（示意）：4 种词及次数；同色 = 同一次合并出的 token", 12, "start", "bold")
CW, RH = 22, 44
for r_, (tok, n, tot, ss) in enumerate(steps):
    yy = y + 22 + r_ * RH
    if tok is None:
        f.text(60, yy + 17, "初始：按字", 11.5, "start", "bold")
    else:
        f.text(60, yy + 12, f"第 {r_} 步", 11.5, "start", "bold", color_of[tok])
        a, b, _ = merges[r_ - 1]
        f.text(60, yy + 28, f"{a}+{b}（{n} 次）", 10.5, "start", "normal", color_of[tok])
    x = 160
    for s, (_, c) in zip(ss, words):
        for t in s:
            w = CW * len(t)
            colr = color_of.get(t)
            fresh = t == tok
            cell(x, yy, w - 2, 26, t, "#FFFFFF" if not colr else KIND["attn"][0] if colr == ORANGE else
                 KIND["ffn"][0] if colr == BLUE else KIND["idx"][0] if colr == GREEN else KIND["purple"][0],
                 colr or GRAY, 11, INK, 2.0 if fresh else 1.0)
            x += w
        f.text(x + 3, yy + 18, f"×{c}", 10, "start", "normal", MUTED)
        x += 34
    bw = tot * 2.6
    f.rect(536, yy + 6, bw, 14, RED if r_ == 0 else (GREEN if r_ == 4 else "#C3C9D3"), "none", 0, 2)
    f.text(542 + bw, yy + 18, f"{tot}", 11, "start", "bold", RED if r_ == 0 else (GREEN if r_ == 4 else INK))
f.text(536, y + 14, "token 总数", 10.5, "start", "bold", MUTED)

my = y + 22 + 5 * RH + 10
f.line(48, my - 4, 640, my - 4, "#D5DAE1", 1, dash=True)
f.text(60, my + 14, "merges 表 = 分词器的“权重”：编码新文本就是按这 4 条的先后顺序重放", 12, "start", "bold")
x = 60
for k, (a, b, n) in enumerate(merges):
    x = f.pill(x, my + 26, f"{k + 1}. {a}+{b}", MC[k], 10.5) + 8
ey = my + 70
f.text(60, ey + 17, "编码「人工智能体」", 11, "start", "bold")
row = list("人工智能体")
x = 170
for t in row:
    cell(x, ey, 22, 26, t, "#FFFFFF", GRAY, 11)
    x += 22
f.arrow(x + 6, ey + 13, x + 66, ey + 13, INK, 1.3, "重放 1→4")
x += 72
for t in ["人工智能", "体"]:
    colr = color_of.get(t, GRAY)
    cell(x, ey, 22 * len(t) - 2, 26, t, KIND["idx"][0] if colr == GREEN else "#FFFFFF", colr, 11)
    x += 22 * len(t)
f.text(x + 10, ey + 17, "5 → 2 个 token", 10.5, "start", "bold", GREEN)
f.text(170, ey + 44, "第 4 条用不上：智能已先并进人工智能", 10.5, "start", "normal", MUTED)
f.text(60, ey + 70, "换一张 merges 表，同一句就切成别的样子 → vocab 与 merges 一起发布", 10.5, "start", "bold", RED)
f.text(60, ey + 88, "minimind 训出 6,400 词表后即锁死：预训练后再改词表或特殊 ID，权重作废", 10.5, "start", "normal", MUTED)

RX = 668
f.line(RX - 14, y - 4, RX - 14, y0 + H2 - 14, "#D5DAE1", 1, dash=True)
f.text(RX, y + 6, "合并之前：预分词正则先切块，合并不跨块", 12, "start", "bold")
blocks = ["I", "␣love", "␣dog", ".", "␣dog", "!"]
x = RX
for b in blocks:
    w = 14 + 8.5 * len(b)
    cell(x, y + 20, w, 24, b, "#FFFFFF", BLUE, 11)
    x += w + 8
f.text(RX, y + 62, "字母 / 空格 / 标点 / 数字各成一块", 10.5, "start", "normal", MUTED)
f.verdict(RX + 210, y + 62, False, "dog. 这种跨标点 token 永远合不出", 10.5)

by = y + 92
f.text(RX, by, "不要词表的路线：字节级模型按“下一字节熵”切 patch（BLT，熵值示意）", 12, "start", "bold")
bts = list("the␣cat␣sat")
ent = [3.1, 0.6, 0.4, 2.6, 2.9, 0.7, 0.5, 2.4, 2.8, 0.9, 0.3]
thr = 2.0
bx0, bw_ = RX + 10, 40
for i, (ch, e) in enumerate(zip(bts, ent)):
    h = e * 22
    f.rect(bx0 + i * bw_ + 4, by + 90 - h, bw_ - 8, h, ORANGE if e > thr else "#F4C795", "none", 0, 2)
    cell(bx0 + i * bw_ + 2, by + 96, bw_ - 4, 24, ch, KIND["emb"][0], KIND["emb"][1], 11)
f.line(bx0, by + 90 - thr * 22, bx0 + 11 * bw_, by + 90 - thr * 22, RED, 1.2, dash=True)
f.text(bx0 + 11 * bw_ + 4, by + 90 - thr * 22 + 4, "阈值", 10, "start", "bold", RED)
cuts = [i for i, e in enumerate(ent) if e > thr]
for k, c in enumerate(cuts):
    end = cuts[k + 1] if k + 1 < len(cuts) else len(ent)
    xa, xb = bx0 + c * bw_ + 2, bx0 + end * bw_ - 2
    f.path(f"M{xa} {by + 126}V{by + 132}H{xb}V{by + 126}", PURPLE, 1.4)
    f.text((xa + xb) / 2, by + 146, f"patch {k + 1}", 10, "middle", "bold", PURPLE)
f.text(RX, by + 170, f"高熵（难猜）处开新 patch，好猜的字节并进长 patch：11 字节 → {len(cuts)} 个 patch", 10.5, "start", "normal", MUTED)
f.text(RX, by + 190, "代价：字节序列比 BPE 长 3–4 倍；收益：BLT 在 8B 同 FLOPs 首次追平 Llama 3 分词器", 10.5, "start", "bold", DARK)
uy = by + 222
f.text(RX, uy, "Unigram 反着来：从超大候选表起步，每轮删掉似然损失最小的 10–20%", 12, "start", "bold")
sizes = [1.0, 0.85, 0.72, 0.61, 0.52]
for i, s_ in enumerate(sizes):
    f.rect(RX + i * 92, uy + 14 + (1 - s_) * 30, 80 * s_, 60 * s_, KIND["purple"][0], PURPLE, 1.2, 3)
    if i:
        f.arrow(RX + i * 92 - 22 + 80 * (sizes[i - 1] - 0.8) * 0, uy + 44, RX + i * 92 - 2, uy + 44, RED, 1.1)
f.text(RX, uy + 96, "每个箭头 = 删 10–20%（示意）；编码用 Viterbi 取子词概率乘积最大的切法", 10.5, "start", "normal", MUTED)
y = y0 + H2 + 20

# ================= ③ 词表大小 =================
H3 = 340
y0 = y
y = f.section(y, H3, "③ 词表越大序列越短，但嵌入表 V×d 线性变大：小模型被吃掉 66%，M4 只占 0.1%", "F.1.3")
f.text(60, y + 6, "主流词表（对数轴）", 12, "start", "bold")
LX0, LW = 60, 520
lo, hi = math.log10(4000), math.log10(260000)


def lx(v):
    return LX0 + LW * (math.log10(v) - lo) / (hi - lo)


f.line(LX0, y + 60, LX0 + LW, y + 60, GRAY, 1.2)
for t in (10000, 100000):
    f.line(lx(t), y + 54, lx(t), y + 66, GRAY)
    f.text(lx(t), y + 80, f"{t:,}", 9.5, "middle", "normal", MUTED)
vocs = [("minimind", 6400, RED, -1, "middle"), ("Mistral", 32000, GRAY, -1, "middle"), ("Yi", 64000, GRAY, -1, "middle"),
        ("Llama 3", 128000, GRAY, 1, "end"), ("Qwen2", 151643, BLUE, 1, "start"), ("M4（假设）", 200064, ORANGE, -1, "end")]
for nm, v, c, side, anc in vocs:
    f.dot(lx(v), y + 60, 5, c, c)
    f.text(lx(v) + {"middle": 0, "end": 4, "start": -4}[anc], y + 48 if side < 0 else y + 96, f"{nm} {v:,}", 10, anc, "bold", c)
f.text(60, y + 116, "同一段文字：中文约 1.5–1.7 字符/token，英文 4–5 字符/token", 10.5, "start", "normal", MUTED)
f.text(60, y + 134, "词表越大每 token 覆盖越多 → 序列越短、推理越快（跨分词器要比 bytes/token）", 10.5, "start", "normal", MUTED)

PX = 640
f.text(PX, y + 6, "嵌入参数 = V × d：在整个模型里占多少", 12, "start", "bold")
cases = [("minimind 6,400 × 768（共享）", 6400 * 768, 64e6, GREEN),
         ("换 Qwen2 151,643 × 768（共享）", 151643 * 768, 176e6, RED),
         ("M4 200,064 × 7,168 × 2（不共享）", 200064 * 7168 * 2, 2.7473e12, ORANGE)]
for k, (nm, emb, tot, c) in enumerate(cases):
    yy = y + 28 + k * 62
    f.text(PX, yy + 10, nm, 11, "start", "bold", c)
    share = emb / tot
    f.stacked(PX, yy + 18, 440, 22, [(share, c, "嵌入"), (1 - share, "#C3C9D3", "主干")], show_pct=False)
    lab = f"{emb / 1e6:.1f}M / {tot / 1e6:.0f}M = {share * 100:.1f}%" if tot < 1e9 else f"{emb / 1e9:.2f}B / 2.74T = {share * 100:.2f}%"
    f.text(PX + 446, yy + 34, f"{share * 100:.1f}%" if share > 0.01 else f"{share * 100:.2f}%", 12, "start", "bold", c)
    f.text(PX + 440, yy + 10, lab, 10, "end", "normal", MUTED)
f.text(PX, y + 226, "minimind 换大词表：64M → ~176M，变成“大嵌入表 + 小主干”", 11, "start", "bold", RED)
f.text(PX, y + 246, "小模型共享输入嵌入与 LM head（tie）：6,400×768 ≈ 492 万参数一张表两用", 10.5, "start", "normal", MUTED)
f.text(60, y + 172, "嵌入表的形状（行 = V，按对数画）", 12, "start", "bold")
f.S = 6.5
for k, (nm, v, c) in enumerate([("6,400", 6400, GREEN), ("151,643", 151643, RED), ("200,064", 200064, ORANGE)]):
    bx = 80 + k * 170
    h = f.px(v)
    f.rect(bx, y + 186, f.px(7168 if k == 2 else 768) / 2, h, KIND["emb"][0], c, 1.4)
    bx += f.px(7168 if k == 2 else 768) / 2 - 22
    f.text(bx + 30, y + 186 + h / 2, f"V = {nm}", 10.5, "start", "bold", c)
    f.text(bx + 30, y + 186 + h / 2 + 16, "d = 7,168" if k == 2 else "d = 768", 10, "start", "normal", MUTED)
y = y0 + H3 + 20

# ================= ④ 模板逐位对齐 =================
H4 = 270
y0 = y
y = f.section(y, H4, "④ 训练与推理必须逐 token ID 一致：重复 BOS、标签拆成 3 段、padding 方向用反，都不报错", "F.1.5")
f.text(60, y + 6, "同一轮对话编码后逐位 diff（token ID 示意）", 12, "start", "bold")
tr = [("BOS", "1"), ("<|im_start|>", "5"), ("user", "882"), ("\\n", "198"), ("你好", "1442"), ("<|im_end|>", "6")]
inf = [("BOS", "1"), ("BOS", "1"), ("<|im_start|>", "5"), ("user", "882"), ("\\n", "198"), ("你好", "1442")]
for r_, (nm, seq, c) in enumerate([("训练样本", tr, GREEN), ("推理服务实际拼出", inf, RED)]):
    yy = y + 22 + r_ * 50
    f.text(166, yy + 22, nm, 11, "end", "bold", c)
    x = 176
    for i, (t, idv) in enumerate(seq):
        bad = r_ == 1 and i >= 1
        w = 74
        cell(x, yy, w - 4, 20, t, "#FFFFFF", RED if bad else GRAY, 9.5)
        cell(x, yy + 20, w - 4, 16, idv, "#FDE2E1" if bad else "#F6F7F9", RED if bad else GRAY, 9.5, RED if bad else MUTED)
        x += w
f.text(176, y + 136, "模板已加 BOS，编码又 add_special_tokens=True → 从第 2 位起全错位", 10.5, "start", "bold", RED)
f.text(176, y + 154, "防法：启动前把两边编码逐位比对；模板随模型发布（ChatML / HF chat_template）", 10.5, "start", "normal", MUTED)

TX = 660
f.line(TX - 14, y - 4, TX - 14, y0 + H4 - 14, "#D5DAE1", 1, dash=True)
f.text(TX, y + 6, "业务标签体检：encode 后长度必须 = 1", 12, "start", "bold")
cell(TX, y + 22, 120, 24, "<POS>", KIND["idx"][0], GREEN, 10.5)
f.verdict(TX + 130, y + 39, True, "1 个 token", 11)
x = TX
for t in ["[PO", "SIT", "IVE]"]:
    cell(x, y + 56, 40, 24, t, "#FDE2E1", RED, 10.5)
    x += 40
f.verdict(TX + 130, y + 73, False, "3 段：生成时可能半路拼错", 11)
f.text(TX, y + 112, "padding 方向：训练 right，批量生成 / RL rollout 必须 left", 12, "start", "bold")
for r_, (nm, seq, ok) in enumerate([("right", ["你", "好", "PAD", "PAD", "→ 新"], False), ("left", ["PAD", "PAD", "你", "好", "→ 新"], True)]):
    yy = y + 126 + r_ * 36
    f.text(TX + 34, yy + 17, nm, 11, "end", "bold", GREEN if ok else RED)
    x = TX + 42
    for t in seq:
        pad = t == "PAD"
        new = t.startswith("→")
        cell(x, yy, 48, 24, t, "#F3F4F6" if pad else (KIND["idx"][0] if new and ok else "#FDE2E1" if new else "#FFFFFF"),
             GRAY if pad else (GREEN if new and ok else RED if new else GRAY), 10)
        x += 52
    f.verdict(x + 6, yy + 17, ok, "紧接 prompt 生成" if ok else "接在 <pad> 后胡言乱语", 10.5)
y = y0 + H4 + 20

# ================= ⑤ 训练账 =================
H5 = 470
y0 = y
y = f.section(y, H5, "⑤ 训练账：N 逐项展开验算 → 6ND 算力 → 墙钟；显存按 16 B/参数，MoE 按总参算", "F.2.1 · F.2.2 · F.2.3")
f.text(60, y + 6, "M4 参数逐项展开（hidden 7,168、专家 FFN 5,120）", 12, "start", "bold")
h_, fe = 7168, 5120
exp1 = 3 * h_ * fe
routed = exp1 * 384 * 64
act_exp = 5 * exp1 * 64
attn = 428.5e6 * 68
f.matrix(70, y + 30, 7168, 5120, "ffn", "", size=(46, 52), left="7,168", bottom="5,120")
f.text(93, y + 60, "×3", 12, "middle", "bold", BLUE)
f.text(130, y + 50, f"一个 SwiGLU 专家 3hf = {exp1 / 1e6:.1f}M", 11, "start", "bold", BLUE)
f.text(130, y + 70, f"× 384 专家 × 64 层 = {routed / 1e9:,.1f}B", 11, "start", "bold", BLUE)
TOT = 2.74e12
rows = [("总参 2.74T", [(routed, BLUE, "routed 专家"), (TOT - routed, "#C3C9D3", "")], f"专家占 {routed / TOT * 100:.1f}%"),
        ("激活 66.75B", [(act_exp, BLUE, "专家 35.2B"), (attn, ORANGE, "注意力+索引 29.1B"), (66.75e9 - act_exp - attn, "#C3C9D3", "")],
         "注意力约占 43%")]
for k, (nm, parts, note) in enumerate(rows):
    yy = y + 110 + k * 46
    f.text(60, yy + 15, nm, 11, "start", "bold")
    f.stacked(150, yy, 300, 22, parts, show_pct=False)
    f.text(150, yy + 38, note, 10.5, "start", "bold", BLUE if k == 0 else ORANGE)
f.text(60, y + 222, "query 宽 128×256 = 32,768，是 hidden 的 4.6 倍", 10.5, "start", "normal", MUTED)
f.verdict(60, y + 244, True, "与报告差 +0.26% / +1.1%：配置自洽", 11)
f.text(60, y + 264, "未公布项（词表 200,064 等）显式标假设", 10.5, "start", "normal", MUTED)

MX = 470
f.line(MX - 10, y - 4, MX - 10, y0 + H5 - 14, "#D5DAE1", 1, dash=True)
f.text(MX + 4, y + 6, "每 token 的 FLOPs：前向 2N + 反向 4N", 12, "start", "bold")
U = 44
for k, (lab, c, n) in enumerate([("前向 Y=XW", GREEN, 2), ("dX=dY·Wᵀ", ORANGE, 2), ("dW=Xᵀ·dY", ORANGE, 2), ("重算前向", GRAY, 2)]):
    x = MX + 6 + k * (U + 22)
    f.rect(x, y + 22, U + 18, 28, c, "none", 0, 3, op=0.85 if k < 3 else 0.35)
    f.text(x + (U + 18) / 2, y + 41, "2N", 12, "middle", "bold", "#FFFFFF", halo=False)
    f.text(x + (U + 18) / 2, y + 66, lab, 9.5, "middle", "normal", MUTED)
f.path(f"M{MX + 6} {y + 74}V{y + 80}H{MX + 6 + 3 * (U + 22) - 6}V{y + 74}", INK, 1)
f.text(MX + 6 + 1.5 * (U + 22), y + 94, "6N（MFU 只计这些）", 10.5, "middle", "bold")
f.text(MX + 6 + 3.5 * (U + 22), y + 94, "开检查点 8N（HFU 计）", 9.5, "middle", "normal", MUTED)
N_, D_ = 64e6, 2.8e8
C_ = 6 * N_ * D_
f.text(MX + 4, y + 126, f"minimind：6 × 64M × 2.8 亿 token = {C_ / 1e17:.2f}×10¹⁷ FLOPs", 11, "start", "bold")
f.text(MX + 4, y + 144, "t = C ÷ (峰值 × MFU 0.35)（理论峰值，估算）", 10.5, "start", "normal", MUTED)
gpus = [("3090 70T", 70e12), ("A10 125T", 125e12), ("H100 990T", 990e12)]
for k, (nm, p) in enumerate(gpus):
    t = C_ / (p * 0.35)
    yy = y + 158 + k * 26
    f.text(MX + 74, yy + 14, nm, 10.5, "end")
    f.rect(MX + 80, yy + 2, t / 4400 * 180, 16, BLUE, "none", 0, 3)
    f.text(MX + 86 + t / 4400 * 180, yy + 15, f"{t / 60:.0f} 分钟", 10.5, "start", "bold", BLUE)
f.text(MX + 4, y + 254, "MFU 常见 30–50%：PaLM 46.2%，Llama 3 405B 38–43%", 10.5, "start", "bold", DARK)
f.text(MX + 4, y + 274, "MoE 用 6·N_{active}·D；1M 长度还要加注意力项", 10.5, "start", "normal", MUTED)

SX = 830
f.line(SX - 10, y - 4, SX - 10, y0 + H5 - 14, "#D5DAE1", 1, dash=True)
f.text(SX + 4, y + 6, "显存：混合精度 AdamW 每参数 16 B", 12, "start", "bold")
f.stacked(SX + 4, y + 22, 300, 30, [(2, GRAY, "权重2"), (2, ORANGE, "梯度2"), (4, PURPLE, "主权重4"), (4, RED, "m 4"), (4, "#B42318", "v 4")], show_pct=False)
f.text(SX + 4, y + 70, "bf16 权重、bf16 梯度 + fp32 主权重 / m / v", 10, "start", "normal", MUTED)
for k, (nm, gb, c, note) in enumerate([("7B 模型", 112, RED, "> 一张 H100 80GB"), ("minimind-moe 198M 总参", 2.4, BLUE, "Adam 状态 12 B×198M"),
                                       ("按激活 64M 估", 0.8, GRAY, "严重低估")]):
    yy = y + 96 + k * 44
    f.text(SX + 4, yy + 10, nm, 10.5, "start", "bold")
    w = 8 + 280 * math.log10(gb * 10) / math.log10(1120)
    f.rect(SX + 4, yy + 16, w, 14, c, "none", 0, 3)
    f.text(SX + 10 + w, yy + 28, f"{gb:g} GB", 10.5, "start", "bold", c)
    f.text(SX + 300, yy + 10, note, 9.5, "end", "normal", MUTED)
f.text(SX + 4, y + 244, "（条长对数）", 9.5, "start", "normal", MUTED)
f.text(SX + 4, y + 264, "激活每层 ≈ s·b·h·(34 + 5as/h) 字节：", 10.5, "start", "bold")
f.text(SX + 4, y + 282, "s² 项是长序列主因，FlashAttention 去掉它", 10.5, "start", "normal", MUTED)

ly = y + 306
f.line(48, ly - 8, 1152, ly - 8, "#D5DAE1", 1, dash=True)
f.text(60, ly + 10, "MoE 账的坑：minimind MoE 激活同为 64M，却比 dense 慢约 40%", 12, "start", "bold", RED)
f.chain(60, ly + 24, ["按专家循环 → .item() 同步点", "198M 全参优化器更新", "6ND 看不见这两项"], RED, size=10.5)
f.text(60, ly + 76, "nvidia-smi 99% 只说明有 kernel 在跑，GPU 可能 70% 时间在等 HBM", 10.5, "start", "normal", MUTED)
f.text(60, ly + 94, "8 卡 MFU < 25%：先查 padding、packing、数据 IO", 10.5, "start", "normal", MUTED)
y = y0 + H5 + 20

# ================= ⑥ 推理账 =================
H6 = 560
y0 = y
y = f.section(y, H6, "⑥ 推理账：KV = e·b·L·T 决定装几条请求；算术强度对比拐点 295 FLOP/B 决定卡在带宽还是算力", "F.2.4 · F.2.5 · F.2.6")
f.text(60, y + 6, "1M（2^{20}）上下文、68 层、FP8：单请求 KV", 12, "start", "bold")
kvs = [("MHA", 65536, RED), ("GQA 8 组", 4096, ORANGE), ("MLA 512+64", 576, PURPLE), ("M4 共享 c_{j}", 256, GREEN)]
for k, (nm, e, c) in enumerate(kvs):
    gib = e * 68 * 2 ** 20 / 2 ** 30
    yy = y + 24 + k * 40
    f.text(150, yy + 15, nm, 11, "end", "bold", c)
    w = 20 + 250 * math.log10(gib) / math.log10(4352)
    f.rect(158, yy + 2, w, 18, c, "none", 0, 3, op=0.85)
    f.text(164 + w, yy + 15, f"{gib:,.0f} GiB" if gib >= 100 else f"{gib:.1f} GiB", 11, "start", "bold", c)
    f.text(158, yy + 32, f"e = {e:,} 元素/token/层", 9.5, "start", "normal", MUTED)
f.text(60, y + 196, "M4 加索引器缓存（+12.5%）= 19.1 GiB；条长对数", 10.5, "start", "bold", GREEN)
f.text(60, y + 216, "并发 n = ((1−r)·G·M_{HBM} − W) / KV_{req}", 11, "start", "bold")
f.text(60, y + 234, "权重 ≈1.48 TB 先占 HBM，r 预留 10%", 10.5, "start", "normal", MUTED)

RX0, RY0, RW, RH_ = 520, y + 20, 360, 220
f.text(RX0 - 20, y + 6, "Roofline（H100 SXM：989 TFLOPS，3.35 TB/s）", 12, "start", "bold")
xlo, xhi, ylo, yhi = -0.3, 3.3, 0.0, 3.2


def rx(i):
    return RX0 + RW * (math.log10(i) - xlo) / (xhi - xlo)


def ry(p):
    return RY0 + RH_ - RH_ * (math.log10(p) - ylo) / (yhi - ylo)


f.line(RX0, RY0 + RH_, RX0 + RW, RY0 + RH_, GRAY)
f.line(RX0, RY0, RX0, RY0 + RH_, GRAY)
ridge = 989e12 / 3.35e12
pts = [(10 ** xlo, 3.35 * 10 ** xlo), (ridge, 989), (10 ** xhi, 989)]
f.path("M" + " L".join(f"{rx(a):.1f} {ry(b):.1f}" for a, b in pts), INK, 2)
f.line(rx(ridge), ry(989), rx(ridge), RY0 + RH_, RED, 1, dash=True)
f.text(rx(ridge) + 4, RY0 + RH_ - 8, f"拐点 {ridge:.0f}", 10, "start", "bold", RED)
for v in (1, 10, 100, 1000):
    f.text(rx(v), RY0 + RH_ + 14, f"{v:g}", 9.5, "middle", "normal", MUTED)
for v in (10, 100, 1000):
    f.text(RX0 - 4, ry(v) + 4, f"{v:g}", 9.5, "end", "normal", MUTED)
f.text(RX0 + RW / 2, RY0 + RH_ + 30, "算术强度 I（FLOP/Byte，对数）", 10, "middle", "normal", MUTED)
f.text(RX0 - 30, RY0 + RH_ / 2, "TFLOPS", 10, "middle", "normal", MUTED, rotate=-90)
for nm, i, c, dx, dy, anc in [("decode GEMV batch=1", 1, RED, 12, 4, "start"), ("注意力 G=8", 14, ORANGE, 10, 14, "start"),
                              ("G=128（M4）", 224, GREEN, -10, -8, "end"), ("prefill 大 GEMM（示意）", 1000, BLUE, 0, -10, "middle")]:
    p = min(989, 3.35 * i)
    f.dot(rx(i), ry(p), 5, c, c)
    f.text(rx(i) + dx, ry(p) + dy, f"{nm} → {p:.0f}T" if i < 1000 else nm, 10, anc, "bold", c)
f.text(RX0 + 10, RY0 + 14, "带宽斜线 P = 3.35·I", 10, "start", "normal", MUTED)
f.text(RX0 - 20, y + 290, "decode 每读 1 字节权重只算 ≈1 次 → 只用到峰值 0.3%：靠加 batch、减 KV 读取", 10.5, "start", "normal", MUTED)
f.text(RX0 - 20, y + 308, "注意力 I ≈ 2G(d_{k}+d_{v})/s_{KV}：G 从 8 到 128，强度 14 → 224（16 倍）", 10.5, "start", "bold", GREEN)

AX = 920
f.line(AX - 14, y - 4, AX - 14, y0 + H6 - 14, "#D5DAE1", 1, dash=True)
f.text(AX, y + 6, "一层每 token FLOPs（minimind）", 12, "start", "bold")
ffn = 6 * 768 * 2048
for k, T in enumerate([512, 3072, 32768]):
    at = 4 * 8 * 96 * T
    yy = y + 30 + k * 62
    f.text(AX, yy + 10, f"T = {T:,}", 11, "start", "bold")
    sc = 150 / 101e6
    f.rect(AX, yy + 16, max(2, at * sc), 12, ORANGE, "none", 0, 2)
    f.rect(AX, yy + 30, ffn * sc, 12, BLUE, "none", 0, 2)
    f.text(AX + max(2, at * sc) + 5, yy + 27, f"注意力 {at / 1e6:.1f}M", 9.5, "start", "bold", ORANGE)
    f.text(AX + ffn * sc + 5, yy + 41, f"FFN {ffn / 1e6:.1f}M", 9.5, "start", "bold", BLUE)
f.text(AX, y + 222, "注意力 4HTd_{h} 随 T 涨", 10.5, "start", "bold", ORANGE)
f.text(AX, y + 240, "FFN 6DI 不变；T≈3,072 相等", 10.5, "start", "bold", BLUE)
f.text(AX, y + 258, "D=768、H=8、d_{h}=96、I=2,048", 9.5, "start", "normal", MUTED)

ky = y + 340
f.line(48, ky - 10, 1152, ky - 10, "#D5DAE1", 1, dash=True)
f.text(60, ky + 8, "为什么 G=128 强度高：同一份 KV 从 HBM 读一次，被 G 个 query 头复用", 12, "start", "bold")
for r_, (nm, G, c) in enumerate([("G=8：每 8 头 1 份", 8, ORANGE), ("G=128：全部共用 1 份", 128, GREEN)]):
    yy = ky + 30 + r_ * 62
    f.text(150, yy + 22, nm, 11, "end", "bold", c)
    nk = 32 // G if G < 32 else 1
    for j in range(32):
        f.dot(170 + j * 14, yy + 6, 4, c if True else "#fff", c)
    for g in range(min(nk, 16)):
        kx = 170 + (g + 0.5) * (32 * 14 / max(nk, 1)) - 6
        f.rect(kx, yy + 30, 12, 12, KIND["ffn"][0], BLUE, 1)
        for j in range(32):
            if j * nk // 32 == g:
                f.line(170 + j * 14, yy + 10, kx + 6, yy + 30, c, 0.5)
    f.text(640, yy + 22, f"每读 1 字节 KV 服务 {G} 个头 → I ≈ {14 if G == 8 else 224} FLOP/B", 11, "start", "bold", c)
f.text(640, ky + 150, "只画 32 个头示意；128 头时 G=8 要读 16 份 KV", 10, "start", "normal", MUTED)
y = y0 + H6 + 20

# ================= ⑦ 全链路 + 对比 =================
H7 = 510
y0 = y
y = f.section(y, H7, "⑦ 经典 vs 新做法：同一个输入，一个数字", "F.1.2 · F.1.4 · F.1.6 · F.2.2 · F.2.7")
CX1, CX2 = 250, 700


def crow(yy, label, ids, left, right, lnum, rnum):
    f.text(60, yy + 16, label, 12, "start", "bold")
    f.text(60, yy + 34, ids, 9.5, "start", "normal", MUTED)
    left(CX1, yy)
    right(CX2, yy)
    f.verdict(CX1, yy + 52, False, lnum, 10.5)
    f.verdict(CX2, yy + 52, True, rnum, 10.5)


f.text(CX1, y + 4, "经典做法", 12, "start", "bold", RED)
f.text(CX2, y + 4, "新做法", 12, "start", "bold", GREEN)


def tokrow(x, yy, toks, fill, st, w=46):
    for t in toks:
        cell(x, yy, w - 4, 24, t, fill, st, 10.5)
        x += w
    return x


crow(y + 16, "生词「饕」", "F.1.2", lambda x, yy: tokrow(x, yy + 8, ["<unk>"], "#FDE2E1", RED, 70),
     lambda x, yy: tokrow(x, yy + 8, ["E9", "A5", "95"], KIND["idx"][0], GREEN),
     "词级词表：吐 <unk>，信息丢了", "Byte-level BPE：3 个字节 token，可无损还原")
crow(y + 96, "数字 1234567", "F.1.6", lambda x, yy: tokrow(x, yy + 8, ["123", "456", "7"], "#FDE2E1", RED),
     lambda x, yy: tokrow(x, yy + 8, ["1", "234", "567"], KIND["idx"][0], GREEN),
     "左→右每 3 位：和位值错开", "右→左每 3 位：与千分位对齐，算术更准（2024）")


def initbars(ok):
    def g(x, yy):
        lo_, hi_, w = -2, 16, 400
        ax = lambda v: x + w * (v - lo_) / (hi_ - lo_)
        f.line(x, yy + 30, x + w, yy + 30, GRAY)
        for t in (0, 5, 10, 15):
            f.line(ax(t), yy + 26, ax(t), yy + 34, GRAY)
            f.text(ax(t) + 6, yy + 42, f"{t}", 9, "start", "normal", MUTED)
        for v in [0.19, -0.58, -0.19, -0.56, 0.31, 0.31]:
            f.dot(ax(v), yy + 30, 3.5, "#C3C9D3", GRAY, 1)
        nv = 0.001 if ok else 14.1
        f.dot(ax(nv), yy + 30, 5.5, GREEN if ok else RED, GREEN if ok else RED)
        f.text(ax(nv) + (10 if ok else -8), yy + 18, "新 token logit = 旧 logit 的均值 0.001" if ok else "新 token logit 14.1", 10,
               "start" if ok else "end", "bold", GREEN if ok else RED)
    return g


crow(y + 176, "新增特殊 token", "F.1.4", initbars(False), initbars(True),
     "std=0.5 随机初始化：前约 50 步梯度爆炸", "旧嵌入均值初始化：首步梯度与未扩词表同量级")
f.text(60, y + 176 + 52, "灰点 = 旧 token logit（±1 内）", 9.5, "start", "normal", MUTED)
f.text(60, y + 176 + 66, "设旧嵌入 std 0.02、d=768（假设）", 9.5, "start", "normal", MUTED)


def flops_bar(vals, ok):
    def g(x, yy):
        tot = 0
        for v, c, lab in vals:
            w = 300 * math.log10(1 + v) / math.log10(1 + 4300) if lab == "注意力 4,089" else v / 4300 * 300 * 6
            f.rect(x + tot, yy + 10, w, 20, c, "none", 0, 2, op=0.85)
            if w > 60:
                f.text(x + tot + w / 2, yy + 24, lab, 10, "middle", "bold", "#FFFFFF", halo=False)
            tot += w
    return g


SC7 = 400 / (136.4 + 4089)


def fullattn(x, yy):
    f.rect(x, yy + 10, 136.4 * SC7, 20, BLUE, "none", 0, 2, op=0.85)
    f.rect(x + 136.4 * SC7, yy + 10, 4089 * SC7, 20, RED, "none", 0, 2, op=0.85)
    f.text(x + 220, yy + 24, "2N 136 + 注意力项 4,089 GFLOP", 10, "middle", "bold", "#FFFFFF", halo=False)


def sparse(x, yy):
    for v, c in [(136.4, BLUE), (16.0, ORANGE), (36.5, GREEN)]:
        f.rect(x, yy + 10, v * SC7, 20, c, "none", 0, 1, op=0.85)
        x += v * SC7
    f.text(x + 6, yy + 24, "2N 136 + 主分支 16 + 索引器 36.5 = 189 GFLOP（同比例）", 10, "start", "bold", GREEN)


crow(y + 256, "512K 位置每 token 前向", "F.2.2", fullattn, sparse, "全注意力：注意力项是稀疏版的 22 倍", "M4 稀疏：189 GFLOP，只比 24K 处多 23%")


def tokbar(mult, ok):
    def g(x, yy):
        f.rect(x, yy + 10, 300, 10, "#C3C9D3", "none", 0, 2)
        f.text(x + 304, yy + 19, "预训练 = 1", 9.5, "start", "normal", MUTED)
        f.rect(x, yy + 24, 300 * mult, 10, GREEN if ok else RED, "none", 0, 2)
        f.text(x + 300 * mult + 6, yy + 33, f"mid-training {mult}×", 10, "start", "bold", GREEN if ok else RED)
    return g


crow(y + 336, "mid 花 20% 预训练算力", "F.2.7", tokbar(0.025, False), tokbar(0.17, True),
     "全注意力：只买到 0.025× token，覆盖不了 1M", "从预训练起稀疏：0.17× token（6.8 倍）")
f.text(60, y + 418, "M4 全链路：mid 20%、RL 21%（占预训练算力）= 全部算力的 14.2% / 14.9%", 10.5, "start", "bold", DARK)
f.text(60, y + 436, "RL 每 token ≈ rollout 2N + 训练 6N = 训练的 4/3；教师打分再加一次前向，系数 4 → 5；别用 6ND 估 RL 墙钟", 10.5, "start", "normal", MUTED)
y = y0 + H7 + 20

y = lineage_panel(f, y, "F1", "⑧")
finish(f, y, "F1", "账本：BPE 玩具 35→12 token（示意）· UTF-8 汉字 3 字节 · minimind 6,400×768（tie）≈ 492 万 · Qwen2 词表嵌入 66% · M4 嵌入 2.87B=0.10%（词表 200,064 假设）· "
       "M4 专家 110.1M×384×64=2,705.8B（98.8%），激活注意力 43% · 6ND：minimind 1.08×10^17 FLOPs，3090 约 73 分钟（MFU 0.35 估算）· 16 B/参数，7B=112GB · "
       "1M KV：MHA 4,352 GiB vs M4 17.0 GiB（含索引 19.1）· H100 拐点 295 FLOP/B，G=8→128：14→224 · 注意力=FFN 于 T≈3,072 · 512K 每 token 189 vs 4,089 GFLOP · mid 20% / RL 21%")

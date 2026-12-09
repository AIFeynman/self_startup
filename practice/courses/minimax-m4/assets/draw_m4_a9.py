"""A9 草稿模型：MTP → DSpark → RAR（第 09 课配图）。
数字来源：§2.4.3、§6.4.2（图 27：冻结 4.42→4.23，联合+RAR 稳在 4.4–4.6）、课 09 小算例；EAL 公式现算。"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402


def eal(a, g):
    return (1 - a ** (g + 1)) / (1 - a)


f = Fig(1200, 2356, "M4 的草稿模型：怎么训、为什么 RL 里变差、怎么在线补回来",
        "例子：写到 “def load(path):” 下一行，草稿一次猜 6 个 token，主模型一次前向验完（块长 6 为示意）")


def dashed(d, color):
    f.path(d, color, 1.6)
    f.out[-1] = f.out[-1].replace("/>", ' stroke-dasharray="6 4"/>')


def tok(x, y, s, kind="gray", w=None, hot=False, size=11):
    w = w or max(30, len(s) * 7.5 + 14)
    fill, stroke = KIND[kind]
    f.rect(x, y, w, 26, fill, RED if hot else stroke, 1.6 if hot else 1, 4)
    f.text(x + w / 2, y + 17, s, size, "middle", "bold")
    return w


# ---------------- ① 怎么做 ----------------
y = f.section(96, 590, "① 怎么做：草稿读主干的隐状态一次猜一块，主模型一次前向验完；草稿的梯度到隐状态就停", "DRAFT-03")
mid = y + 150
f.rect(56, mid - 70, 16, 140, *KIND["emb"], 1.4)
f.text(64, mid - 78, "x_{≤t}", 12, "middle", "bold")
f.arrow(72, mid, 98, mid)
f.box(100, mid - 90, 200, 180, "ffn", 8)
for k in range(6):
    f.rect(116, mid - 74 + k * 26, 168, 18, "#FFFFFF", BLUE, 0.8, 3)
f.text(200, mid - 74 + 6 * 26 + 6, "⋮", 12, "middle", "bold", BLUE)
f.text(200, mid - 100, "主干：68 层 MoE", 12.5, "middle", "bold", BLUE)
f.arrow(300, mid, 334, mid)
f.rect(336, mid - 70, 16, 140, *KIND["emb"], 1.4)
f.text(344, mid - 78, "h_{t}", 12, "middle", "bold")
f.text(344, mid + 86, "[7,168]", 9.5, "middle", color=MUTED)
f.arrow(352, mid - 40, 410, mid - 92)
f.box(412, mid - 118, 90, 46, "gray", 6)
f.text(457, mid - 90, "LM head", 11.5, "middle", "bold")
f.arrow(502, mid - 95, 540, mid - 95)
tok(542, mid - 108, "return")
f.text(612, mid - 90, "主 loss", 11, "start", "bold", BLUE)
f.path(f"M352 {mid + 40} H 384", "#4B5563", 1.6)
f.dot(398, mid + 40, 12, "#fff", RED, 1.6)
f.text(398, mid + 45, "sg", 10.5, "middle", "bold", RED)
f.arrow(410, mid + 40, 438, mid + 40)
f.box(440, mid - 10, 120, 110, "idx", 8)
for k in range(5):
    f.rect(452, mid + 2 + k * 18, 96, 13, "#FFFFFF", GREEN, 0.8, 3)
f.text(500, mid - 18, "DSpark：5 层 dense", 11.5, "middle", "bold", GREEN)
f.arrow(560, mid + 40, 590, mid + 40, GREEN, 1.4)
drafts = ["return", "yaml", ".", "safe_load", "(", "path"]
x = 592
DX = []
for s in drafts:
    DX.append(x)
    x += tok(x, mid + 27, s, "idx") + 4
f.text(592, mid + 18, "草稿一次猜 6 个", 11, "start", "bold", GREEN)
f.path(f"M{x - 20} {mid + 53} V {mid + 178} H 250 V {mid + 100}", "#4B5563", 1.4)
f.arrow(250, mid + 106, 250, mid + 91, "#4B5563", 1.4)
f.text(1000, mid + 170, "草稿拼回主模型：1 次前向同时给出 6 个位置的分布", 10.5, "middle", color=MUTED)

dashed(f"M620 {mid - 80} V {mid - 130} H 200 V {mid - 92}", BLUE)
f.arrow(200, mid - 100, 200, mid - 91, BLUE, 1.6)
f.text(410, mid - 138, "主 loss 的梯度回到主干", 11, "middle", "bold", BLUE)
dashed(f"M720 {mid + 55} V {mid + 128} H 520 V {mid + 102}", GREEN)
f.arrow(520, mid + 110, 520, mid + 101, GREEN, 1.6)
f.text(640, mid + 146, "草稿 loss 的梯度只更新 DSpark", 11, "middle", "bold", GREEN)
dashed(f"M440 {mid + 85} H 398 V {mid + 54}", RED)
f.text(398, mid + 120, "✗ 梯度到 h_{t} 为止", 11, "middle", "bold", RED)
f.text(398, mid + 138, "不改主干表示", 11, "middle", "bold", RED)

TY = y + 360
f.line(50, TY - 16, 1150, TY - 16, "#D5DAE1", 1, dash=True)
f.text(50, TY + 4, "验一块：主模型在 6 个位置各给一个 argmax，从左往右比，第一个不一致处停", 12.5, "start", "bold")
main_ = ["return", "yaml", ".", "safe_load", "(", "f"]
f.text(140, TY + 44, "草稿", 11.5, "end", "bold", GREEN)
f.text(140, TY + 84, "主模型", 11.5, "end", "bold", BLUE)
x = 150
for i, (d, m) in enumerate(zip(drafts, main_)):
    w = max(30, max(len(d), len(m)) * 7.5 + 14)
    ok = d == m
    tok(x, TY + 26, d, "idx", w, hot=not ok)
    tok(x, TY + 66, m, "ffn", w)
    f.text(x + w / 2, TY + 116, "✓" if ok else "✗", 14, "middle", "bold", GREEN if ok else RED)
    x += w + 6
f.text(x + 10, TY + 84, "← 第 6 位拒掉 path，用主模型的 f（bonus）", 11, "start", "bold", RED)
f.text(150, TY + 142, "这一块产出 5 + 1 = 6 个 token，只花 1 次主模型前向", 12, "start", "bold", DARK)
f.text(150, TY + 162, "被拒的位置（变量名该叫 f 还是 path）正是主模型拿不准的高熵位置，也是下一块的起点（锚点）", 10.5, "start", color=MUTED)
RX = 820
f.line(RX - 20, TY + 20, RX - 20, TY + 180, "#D5DAE1", 1, dash=True)
f.text(RX, TY + 40, "产出 6 个 token 要几次主模型前向", 11.5, "start", "bold")
for k, (nm, n, col) in enumerate([("普通解码", 6, RED), ("投机解码", 1, GREEN)]):
    yy = TY + 58 + k * 44
    f.text(RX, yy + 18, nm, 11, "start", "bold", col)
    for j in range(n):
        f.rect(RX + 70 + j * 34, yy + 2, 30, 24, KIND["ffn"][0], BLUE, 1, 3)
    if k:
        f.rect(RX + 104, yy + 6, 22, 16, KIND["idx"][0], GREEN, 1, 3)
        f.text(RX + 136, yy + 18, "+ 草稿", 10, "start", color=GREEN)
    f.text(RX + 280, yy + 18, f"{n} 次", 12, "start", "bold", col)
f.text(RX, TY + 162, "论文 RL 中平均接受长度（含 bonus）≈ 4.4", 10.5, "start", color=MUTED)

# ---------------- ② 阶段替换 ----------------
y = f.section(706, 400, "② 预训练挂 1 个 MTP 帮主干收敛；从 1M 阶段起换成 5 层 DSpark，一直联合训练到 RL", "DRAFT-01 · DRAFT-02")
stages = ["预训练 24K", "S1 192K", "S2 1M", "S3 SFT", "RL", "部署"]
SW, SX = 176, 60
for k, s in enumerate(stages):
    f.box(SX + k * SW, y + 4, SW - 6, 32, "gray", 4, sw=1)
    f.text(SX + k * SW + (SW - 6) / 2, y + 25, s, 11.5, "middle", "bold")
f.rect(SX, y + 48, 2 * SW - 6, 30, "#ECE6FA", PURPLE, 1.2, 5)
f.text(SX + SW - 3, y + 68, "MTP × 1（与主模型从零联合训练）", 11.5, "middle", "bold", PURPLE)
f.rect(SX + 2 * SW, y + 48, 4 * SW - 6, 30, KIND["idx"][0], GREEN, 1.2, 5)
f.text(SX + 4 * SW - 3, y + 68, "DSpark 5 层 dense（1M 阶段起联合训练，贯穿全部后训练）", 11.5, "middle", "bold", GREEN)
f.text(SX + 2 * SW - 3, y + 98, "↑ 换掉", 11, "middle", "bold", RED)

my = y + 130
f.text(60, my, "MTP：多一个 t+2 的监督，梯度回传主干（目的就是帮主干）", 12, "start", "bold", PURPLE)
f.box(60, my + 20, 120, 120, "ffn", 6)
f.text(120, my + 84, "主干", 12, "middle", "bold")
f.arrow(180, my + 50, 214, my + 50)
f.box(216, my + 34, 80, 32, "purple", 5)
f.text(256, my + 55, "MTP 块", 11, "middle", "bold")
f.arrow(296, my + 50, 324, my + 50, PURPLE)
tok(326, my + 37, "t+2")
tok(216, my + 104, "emb(t+1)", "emb")
f.arrow(256, my + 104, 256, my + 68, "#4B5563", 1.3)
dashed(f"M226 {my + 66} V {my + 84} H 150 V {my + 142}", GREEN)
f.text(330, my + 120, "✓ MTP 梯度回传主干", 11, "start", "bold", GREEN)
f.text(60, my + 164, "课 09 nano（长 512 × batch 16）：每步监督 8,192 → +8,176 个", 10.5, "start", color=MUTED)
f.text(60, my + 182, "代价：每步约多 20% FLOPs（1 个块 + 1 次输出头）", 10.5, "start", color=MUTED)

DX0 = 640
f.line(DX0 - 24, my - 14, DX0 - 24, my + 190, "#D5DAE1", 1, dash=True)
f.text(DX0, my, "DSpark：读隐状态起草一整块，梯度在边界截断", 12, "start", "bold", GREEN)
f.box(DX0, my + 20, 120, 120, "ffn", 6)
f.text(DX0 + 60, my + 84, "主干", 12, "middle", "bold")
f.arrow(DX0 + 120, my + 80, DX0 + 170, my + 80)
f.dot(DX0 + 146, my + 80, 9, "#fff", RED, 1.4)
f.text(DX0 + 146, my + 84, "sg", 9, "middle", "bold", RED)
f.box(DX0 + 172, my + 30, 100, 100, "idx", 6)
for k in range(5):
    f.rect(DX0 + 182, my + 40 + k * 17, 80, 12, "#FFFFFF", GREEN, 0.8, 3)
f.arrow(DX0 + 272, my + 80, DX0 + 296, my + 80, GREEN)
for k in range(6):
    f.rect(DX0 + 298 + k * 32, my + 68, 28, 24, KIND["idx"][0], GREEN, 1, 3)
f.text(DX0 + 394, my + 60, "一块 γ 个草稿", 10.5, "middle", color=GREEN)
f.text(DX0, my + 164, "M4 学 DeepSeek-V4.1-Flash：草稿独立优化，不扰动主模型学到的表示", 10.5, "start", color=MUTED)
f.text(DX0, my + 182, "课 09 nano：草稿 160 万参数 = 主模型的 15%", 10.5, "start", color=MUTED)

# ---------------- ③ 与前人对比 ----------------
y = f.section(1126, 460, "③ 同一段代码，各种草稿读什么、一次出几个：M4 的草稿读主干隐状态、按块出", "对照 Leviathan / Medusa / EAGLE / MTP / DSpark")
rows = [("投机解码", "Leviathan / Chen 2023", "tok", "small", "独立小模型，读 token，逐个猜", RED),
        ("Medusa", "Cai 2024", "h", "heads", "最后一层 h 上挂 k 个头，并行各猜一位", ORANGE),
        ("EAGLE", "Li 2024", "h", "one", "1 层读特征，自回归一个一个猜", ORANGE),
        ("MTP", "Gloeckle 2024 / DeepSeek-V3", "h", "mtp", "训练时多预测 t+2，M4 只在预训练用", PURPLE),
        ("DSpark（M4）", "Cheng 2026", "h", "dspark", "5 层读主干 h_{t}，按块展开 + RAR 在线训练", GREEN)]
for i, (nm, src, inp, kind, note, col) in enumerate(rows):
    yy = y + 6 + i * 78
    f.text(48, yy + 24, nm, 12.5, "start", "bold", col)
    f.text(48, yy + 42, src, 9.5, "start", color=MUTED)
    bx = 270
    if inp == "tok":
        for k in range(3):
            f.rect(bx + k * 20, yy + 16, 18, 22, *KIND["emb"], 1, 3)
        f.text(bx + 30, yy + 54, "token", 9.5, "middle", color=MUTED)
    else:
        f.box(bx, yy + 6, 60, 44, "ffn", 5)
        f.text(bx + 30, yy + 33, "主干", 10.5, "middle", "bold")
        f.text(bx + 30, yy + 62, "读 h", 9.5, "middle", color=MUTED)
    f.arrow(bx + 64, yy + 28, bx + 96, yy + 28, "#4B5563", 1.3)
    dx = bx + 100
    if kind == "small":
        f.box(dx, yy + 6, 70, 44, "gray", 5)
        f.text(dx + 35, yy + 33, "小模型", 10.5, "middle", "bold")
        outs, seq = 4, True
    elif kind == "heads":
        for k in range(4):
            f.rect(dx, yy + 2 + k * 13, 70, 10, KIND["attn"][0], ORANGE, 0.8, 2)
        outs, seq = 4, False
    elif kind == "one":
        f.box(dx, yy + 14, 70, 28, "attn", 5)
        f.text(dx + 35, yy + 33, "1 层", 10.5, "middle", "bold")
        outs, seq = 4, True
    elif kind == "mtp":
        f.box(dx, yy + 14, 70, 28, "purple", 5)
        f.text(dx + 35, yy + 33, "MTP 块", 10.5, "middle", "bold")
        outs, seq = 1, False
    else:
        f.box(dx, yy + 2, 70, 52, "idx", 5)
        for k in range(5):
            f.rect(dx + 8, yy + 7 + k * 9, 54, 7, "#FFFFFF", GREEN, 0.6, 2)
        outs, seq = 6, False
    f.arrow(dx + 74, yy + 28, dx + 100, yy + 28, "#4B5563", 1.3)
    ox = dx + 104
    for k in range(outs):
        f.rect(ox + k * 30, yy + 16, 26, 22, KIND["idx" if col == GREEN else "gray"][0], col, 1, 3)
        if seq and k < outs - 1:
            f.path(f"M{ox + k * 30 + 13} {yy + 40} Q {ox + k * 30 + 28} {yy + 54} {ox + k * 30 + 43} {yy + 40}", col, 1)
    f.text(ox + outs * 30 + 10, yy + 32, f"{outs} 个/轮" if kind != "mtp" else "1 个 t+2", 11, "start", "bold", col)
    f.text(760, yy + 32, note, 10.5, "start", color=col if col == GREEN else "#1F2937")
f.text(600, y + 398, "弧线 = 一个接一个地猜（每猜一个跑一次草稿）；无弧线 = 一次前向出多个", 10.5, "middle", color=MUTED)

# ---------------- ④ RL 中在线训练 + RAR ----------------
y = f.section(1606, 646, "④ RL 里策略在变，冻结的草稿越猜越差；在线联合训练 + 从真实锚点重放（RAR）才稳住", "FORGE-15 · FORGE-16")
CX0, CY0, CW, CH = 90, y + 40, 470, 250
f.text(CX0 - 30, CY0 - 14, "代码 RL 任务：每步 rollout 的期望接受长度 EAL（含 bonus，图 27）", 12, "start", "bold")


def py(v):
    return CY0 + CH - CH * (v - 4.0) / 0.8


def pxs(t):
    return CX0 + CW * t / 100


f.line(CX0, CY0 + CH, CX0 + CW, CY0 + CH, "#8A94A6")
f.line(CX0, CY0, CX0, CY0 + CH, "#8A94A6")
for v in (4.0, 4.2, 4.4, 4.6, 4.8):
    f.line(CX0, py(v), CX0 + CW, py(v), "#E3E6EB", 1)
    f.text(CX0 - 6, py(v) + 4, f"{v:.1f}", 9.5, "end", color=MUTED)
f.rect(CX0, py(4.6), CW, py(4.4) - py(4.6), "#DFF3E4", "none", 0, 0, 0.7)
rr = random.Random(5)
fro, uni, rar = [], [], []
for t in range(0, 101, 2):
    base = 4.42 - 0.19 * t / 100
    fro.append((pxs(t), py(base + rr.uniform(-0.03, 0.03))))
    uni.append((pxs(t), py(base + 0.01 + rr.uniform(-0.03, 0.03))))
    rar.append((pxs(t), py(4.5 + rr.uniform(-0.06, 0.06))))
for pts, col, sw in [(fro, RED, 2), (uni, ORANGE, 1.6), (rar, GREEN, 2.2)]:
    f.out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{col}" stroke-width="{sw}"/>')
f.text(pxs(4), py(4.12), "冻结：前 10 步均值 4.42 →", 10.5, "start", "bold", RED)
f.text(pxs(98), py(4.12), "后 10 步 4.23", 10.5, "end", "bold", RED)
f.text(pxs(55), py(4.31) - 14, "联合 + 均匀锚点 ≈ 冻结", 10.5, "start", "bold", DARK)
f.text(pxs(50), py(4.6) - 8, "联合 + RAR：稳在 4.4–4.6", 11, "middle", "bold", GREEN)
f.text(CX0 + CW / 2, CY0 + CH + 18, "RL 步 →（曲线形状示意，端点数字照抄论文）", 10, "middle", color=MUTED)
f.text(CX0 - 30, CY0 + CH + 50, "为什么掉 0.2 就要紧：EAL 对单 token 接受率 α 很敏感（γ = 6）", 11.5, "start", "bold")
f.chain(CX0 - 30, CY0 + CH + 62, [f"α 0.84 → EAL {eal(0.84, 6):.2f}", f"α 0.82 → EAL {eal(0.82, 6):.2f}", "只掉 2 个百分点，少 0.24"], RED, 18, 10.5)

LX = 640
f.line(LX - 20, y - 6, LX - 20, y + 340, "#D5DAE1", 1, dash=True)
f.text(LX, y + 26, "每一步的闭环（DSpark 不另跑主干）", 12, "start", "bold")
nodes = [(LX, y + 50, "rollout 引擎", "投机解码，记下锚点", "gray"), (LX + 270, y + 50, "训练：策略前向", "算 RL loss，得到 h", "ffn"),
         (LX + 270, y + 180, "DSpark 训练", "复用 h · 加权辅助 loss", "idx"), (LX, y + 180, "同步到推理引擎", "新策略 + 新草稿一起", "purple")]
for x_, y_, a, b, k in nodes:
    f.box(x_, y_, 210, 64, k, 8)
    f.text(x_ + 105, y_ + 27, a, 12, "middle", "bold")
    f.text(x_ + 105, y_ + 47, b, 10, "middle", color=MUTED)
f.arrow(LX + 210, y + 82, LX + 268, y + 82, "#4B5563", 1.4)
f.text(LX + 239, y + 102, "轨迹+锚点", 9.5, "middle", color=MUTED)
f.arrow(LX + 380, y + 114, LX + 380, y + 178, GREEN, 1.4)
f.text(LX + 388, y + 150, "sg(h)", 10.5, "start", "bold", GREEN)
f.arrow(LX + 268, y + 212, LX + 212, y + 212, "#4B5563", 1.4)
f.arrow(LX + 110, y + 178, LX + 110, y + 116, "#4B5563", 1.4)
f.text(LX + 118, y + 150, "每步", 10.5, "start", color=MUTED)
f.text(LX, y + 278, "复用策略前向的主干隐状态：草稿训练不多跑一遍 68 层", 10.5, "start", "bold", GREEN)
f.text(LX, y + 298, "不加 RAR 时监督按位置均匀采 → 曲线贴着冻结", 10.5, "start", color=MUTED)

AY = y + 420
f.line(50, AY - 20, 1150, AY - 20, "#D5DAE1", 1, dash=True)
f.text(50, AY, "一条 160 token 的 rollout（深 = 主模型熵高）：36 个块起点（锚点）里 8 成落在熵最高的 20% 位置", 12, "start", "bold")
rr = random.Random(11)
ent = [rr.random() ** 3 for _ in range(160)]
order = sorted(range(160), key=lambda i: -ent[i])
top = set(order[:32])
anchors = set(rr.sample(sorted(top), 29)) | set(rr.sample([i for i in range(160) if i not in top], 7))
CXs, CYs, cw = 60, AY + 20, 13.6
for i in range(160):
    r_, c_ = divmod(i, 80)
    a = 0.08 + 0.92 * ent[i]
    f.rect(CXs + c_ * cw, CYs + r_ * 50, cw - 1.5, 22, f"rgba(224,137,58,{a:.2f})", "#E0893A", 0.3)
    if i in anchors:
        f.path(f"M{CXs + c_ * cw + (cw - 1.5) / 2} {CYs + r_ * 50 + 23} l -4 7 h 8 z", "none", 0, DARK)
uni_p = [12, 52, 92, 132]
rar_p = sorted(rr.sample(sorted(anchors & top), 4))
for k, (pts, col, lab) in enumerate([(uni_p, BLUE, "均匀采 4 个"), (rar_p, GREEN, "RAR 采 4 个")]):
    for i in pts:
        r_, c_ = divmod(i, 80)
        cx_ = CXs + c_ * cw + (cw - 1.5) / 2
        f.dot(cx_, CYs + r_ * 50 - 6 - 8 * k, 4, col, col)
f.text(50, CYs + 106, "▲ = 真实锚点（上一块被拒处）", 10.5, "start", "bold", DARK)
f.dot(270, CYs + 102, 4, BLUE, BLUE)
f.text(280, CYs + 106, "均匀采 4 个：期望 0.8 个落在高熵", 10.5, "start", "bold", BLUE)
f.dot(560, CYs + 102, 4, GREEN, GREEN)
f.text(570, CYs + 106, "RAR 从锚点采 4 个：约 3.2 个落在高熵", 10.5, "start", "bold", GREEN)
f.text(880, CYs + 106, "同样预算，难点上的监督 × 4", 11, "start", "bold", DARK)
f.text(50, CYs + 128, "160 ÷ 4.4 ≈ 36 个块；“8 成在高熵 20%”为课 09 的假设（示意）；锚点与熵为随机生成", 10, "start", color=MUTED)

# ---------------- 账本 ----------------
y = 2272
f.box(30, y, 1140, 76, "gray", 10)
f.text(48, y + 28, "账本", 14, "start", "bold")
f.text(48, y + 52, "预训练 MTP × 1 → 1M 起 DSpark 5 层 dense · 草稿 loss stop-grad · 冻结 EAL 4.42 → 4.23 · 联合均匀 ≈ 冻结 · 联合 + RAR 4.4–4.6", 11)
f.text(48, y + 68, "示意：块长 6 与代码例子、曲线形状、锚点分布；EAL = (1 − α^{γ+1}) / (1 − α) 为独立接受假设", 10, color=MUTED)

print(f.save(Path(__file__).with_name("m4-a9.svg")))

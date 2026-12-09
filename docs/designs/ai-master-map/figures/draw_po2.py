"""PO2 PEFT、偏好优化与对齐（PO.4–PO.6）。
数字来自 map.json；LoRA 参数量、NF4 位数与 65B 显存、rsLoRA 缩放、DPO / IPO 损失用 Python 现算；
log 概率、训练曲线、飞轮每轮增益、PGR 例子为示意，图上标出。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import INK, MUTED, finish, lineage_panel, start, system_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
f, y = start("PO2", "贯穿例子：一个 7B 客服模型（每层 d = 4,096）——先挂 LoRA 微调，再用偏好对教它“道歉 + 给办法”，最后守住安全规范")
y = system_panel(f, y, "PO2")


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


sig = lambda v: 1 / (1 + math.exp(-v))  # noqa: E731

# ================= ② PEFT 改哪里 =================
H2 = 565
y0 = y
c = f.section(y, H2, "② PEFT 各改模型的哪一处：只有 LoRA 是并行旁路，训完能焊回 W，推理零额外延迟", "PO.4.1 · PO.4.2 · PO.4.3")
H(60, c + 8, "一层 Transformer，五种方法各动哪里（颜色 = 方法）")
MC = {"prompt": PURPLE, "prefix": "#9B59B6", "ia3": ORANGE, "lora": GREEN, "adapter": RED}
# 输入
for i in range(8):
    soft = i < 3
    f.rect(60 + i * 16, c + 120, 14, 22, KIND["purple"][0] if soft else "#EEF1F5", PURPLE if soft else "#C3C9D3", 1.2 if soft else 0.6, 2)
N(60, c + 160, "软 token × 3", PURPLE, 10, weight="bold")
N(60, c + 174, "Prompt Tuning", PURPLE, 10, weight="bold")
f.arrow(190, c + 131, 226, c + 131, INK, 1.4)
# 注意力框
f.rect(230, c + 30, 330, 250, KIND["attn"][0], ORANGE, 1.2, 10, op=0.35)
H(240, c + 48, "Attention", ORANGE, 12)
mats = [("W_{q}", 250), ("W_{k}", 330), ("W_{v}", 410), ("W_{o}", 490)]
for nm, mx in mats:
    f.grid(mx, c + 100, 52, 52, "gray", 3, 3)
    N(mx + 26, c + 131, nm, INK, 12, "middle", "bold")
for mx in (330, 410):
    for i in range(3):
        f.rect(mx - 16, c + 100 + i * 17, 12, 15, KIND["purple"][0], "#9B59B6", 1.1, 2)
    f.rect(mx + 8, c + 160, 36, 9, KIND["attn"][0], ORANGE, 1.2, 2)
    N(mx + 26, c + 182, "⊙ l", ORANGE, 10, "middle", "bold")
N(338, c + 76, "Prefix：每层 K、V 前拼可训练前缀", "#9B59B6", 10, "middle", "bold")
for mx in (250, 410):
    f.trap(mx + 2, c + 222, 22, 30, 8, "idx")
    f.trap(mx + 26, c + 222, 22, 8, 30, "idx")
    f.line(mx + 26, c + 152, mx + 26, c + 206, GREEN, 1.2, dash=True)
N(395, c + 262, "LoRA：B·A 并行旁路（这里挂 q、v）", GREEN, 10, "middle", "bold")
f.arrow(562, c + 131, 596, c + 131, INK, 1.4)
# FFN
f.rect(600, c + 30, 230, 250, KIND["ffn"][0], BLUE, 1.2, 10, op=0.35)
H(610, c + 48, "FFN", BLUE, 12)
f.grid(616, c + 100, 52, 52, "gray", 3, 3)
N(642, c + 131, "W_{up}", INK, 12, "middle", "bold")
f.rect(684, c + 108, 9, 36, KIND["attn"][0], ORANGE, 1.2, 2)
N(688, c + 182, "⊙ l_{ff}", ORANGE, 10, "middle", "bold")
f.grid(708, c + 100, 52, 52, "gray", 3, 3)
N(734, c + 131, "W_{down}", INK, 12, "middle", "bold")
N(715, c + 222, "IA3：⊙ 三个缩放向量", ORANGE, 10, "middle", "bold")
N(715, c + 238, "（K、V、FFN 中间激活）", ORANGE, 10, "middle")
f.arrow(832, c + 131, 852, c + 131, INK, 1.4)
f.trap(856, c + 131, 36, 70, 20, "emb")
f.trap(894, c + 131, 36, 20, 70, "emb")
N(893, c + 186, "Adapter", RED, 10.5, "middle", "bold")
N(893, c + 200, "串行瓶颈", RED, 10, "middle")
f.arrow(932, c + 131, 960, c + 131, INK, 1.4)
N(966, c + 136, "y", INK, 13, weight="bold")

LX = 990
vsep(LX - 14, c + 20, c + 290)
d = k_ = 4096
r = 16
lp = r * (d + k_)
facts = [(GREEN, True, f"LoRA r=16：每个 4,096² 矩阵"), (GREEN, None, f"+{lp:,} 参数 = {lp / d / k_ * 100:.2f}%"),
         (GREEN, True, "训完 W' = W + (α/r)·BA"), (RED, False, "Adapter 约 3.6% 参数"), (RED, None, "推理多一段串行计算"),
         (PURPLE, False, "前缀 / 软 token 占上下文"), (PURPLE, None, "Prompt Tuning ≥10B 才够"), (ORANGE, True, "IA3 参数约 LoRA 的 1/10")]
for i, (col, ok, s) in enumerate(facts):
    yy = c + 40 + i * 30
    if ok is None:
        N(LX + 14, yy, s, col, 10.5)
    else:
        f.verdict(LX, yy, ok, s, 10.5)
N(LX, c + 288, "只有 LoRA 能无损合并", INK, 10.5, weight="bold")

qy = c + 310
hsep(qy - 10)
H(60, qy + 10, "QLoRA：底座压成 NF4 冻结，上面训 BF16 LoRA")
nf4 = [-1, -0.6962, -0.5251, -0.3949, -0.2844, -0.1848, -0.0911, 0, 0.0796, 0.1609, 0.2461, 0.3379, 0.4407, 0.5626, 0.7230, 1]
NX, NW, NY = 70, 420, qy + 50
f.line(NX, NY, NX + NW, NY, GRAY)
for v in nf4:
    f.dot(NX + NW * (v + 1) / 2, NY, 3.5, BLUE, BLUE)
for v in (-1, 0, 1):
    N(NX + NW * (v + 1) / 2, NY + 18, f"{v:g}", MUTED, 9.5, "middle")
N(NX, NY + 38, "NF4 的 16 个格点按正态分位数排：0 附近密、两头疏（权重多集中在 0 附近）", MUTED, 10)
bits_q, bits_dq = 4 + 32 / 64, 4 + 8 / 64 + 32 / (64 * 256)
f.chain(60, NY + 52, [f"块缩放常数再量化：{bits_q:g} → {bits_dq:.2f} 位/参数", "分页优化器防 OOM 尖峰"], BLUE, 16, 10.5)

MX = 560
vsep(MX - 20, qy, y0 + H2 - 16)
H(MX, qy + 10, "65B 微调要多少显存（估算）")
full = 65 * 16
qb = 65e9 * bits_dq / 8 / 1e9
rows_ = [("全参 16-bit", full, RED, f"≈ {full:,} GB（16 B/参数）"), ("QLoRA", qb + 6, GREEN, f"≈ {qb:.1f} GB 底座 + LoRA/激活")]
for i, (nm, v, col, lab) in enumerate(rows_):
    yy = qy + 26 + i * 30
    N(MX + 90, yy + 14, nm, INK, 10.5, "end", "bold")
    w = 8 + 150 * math.log10(v / 10)
    f.rect(MX + 96, yy, w, 20, col, "none", 0, 3, op=0.85)
xl = MX + 96 + 8 + 150 * math.log10(48 / 10)
for i, (nm, v, col, lab) in enumerate(rows_):
    w = 8 + 150 * math.log10(v / 10)
    N(max(MX + 102 + w, xl + 8), qy + 40 + i * 30, lab, col, 10.5, weight="bold")
f.line(xl, qy + 22, xl, qy + 84, BLUE, 1.2, dash=True)
N(xl, qy + 98, "单卡 48 GB", BLUE, 10, "middle", "bold")
N(MX, qy + 120, "条长对数；Guanaco 在 Vicuna 基准达 ChatGPT 约 99%", MUTED, 10)
f.verdict(MX, qy + 146, False, "直接 merge 到 4-bit 底座：反量化误差叠加", 10.5)
f.verdict(MX, qy + 168, True, "切回 BF16 原底座再合并，比合并前后 logits、PPL", 10.5)
N(MX, qy + 192, "LoftQ：min ‖W − (Q + BA)‖，量化时就让补丁补回误差（2–3 bit 下明显好）", MUTED, 10)
y = y0 + H2 + 20

# ================= ③ LoRA 调参 =================
H3 = 530
y0 = y
c = f.section(y, H3, "③ LoRA 打平全参的条件：挂全线性层、学习率约 10×、缩放按 √r；RL 用 r = 1–16 就够", "PO.4.4 · PO.4.5 · PO.4.6 · PO.4.7")
H(60, c + 8, "rsLoRA：缩放 α/r 让高秩白加，α/√r 不会（α = 16，算得）")
ranks = [4, 16, 64, 256]
BX, BY, BH = 90, c + 30, 110
axes(BX - 10, BY, 360, BH)
for i, rr in enumerate(ranks):
    v1, v2 = 16 / rr, 16 / math.sqrt(rr)
    for j, (v, col) in enumerate([(v1, RED), (v2, GREEN)]):
        hh = BH * (math.log2(v) + 5) / 8
        bx = BX + i * 88 + j * 30
        f.rect(bx, BY + BH - hh, 26, hh, col, "none", 0, 2, op=0.85)
        N(bx + 13, BY + BH - hh - 4, f"{v:g}", col, 9.5, "middle", "bold")
    N(BX + i * 88 + 28, BY + BH + 14, f"r = {rr}", MUTED, 10, "middle")
N(BX + 360, BY + 10, "红 α/r", RED, 10.5, "end", "bold")
N(BX + 360, BY + 26, "绿 α/√r", GREEN, 10.5, "end", "bold")
N(60, BY + BH + 34, "柱高按对数；r 从 4 到 256，α/r 缩 64 倍，α/√r 只缩 8 倍", MUTED, 10)
f.verdict(60, BY + BH + 58, True, "LoRA+：lr_{B} ≈ 8 × lr_{A}（> 16× 小数据易震荡）", 10.5)
f.verdict(60, BY + BH + 80, True, "LoRA lr 1e-4~3e-4，≈ 全参的 10×；别照抄 2e-5", 10.5)

DX = 480
vsep(DX - 20, c + 4, c + 250)
H(DX, c + 8, "DoRA：长度和方向分开学")
f.plane(DX + 70, c + 100, 60, [(0.25, 0.6, GRAY, "W"), (1.05, 0.95, GREEN, "W+BA")])
N(DX + 70, c + 182, "LoRA 一次改方向也改长度", MUTED, 10, "middle")
N(DX + 150, c + 60, "W' = m · (W+BA) / ‖W+BA‖", INK, 10.5, weight="bold")
N(DX + 150, c + 80, "方向 ← LoRA", GREEN, 10.5, weight="bold")
N(DX + 150, c + 98, "长度 m ← 单独一个向量", ORANGE, 10.5, weight="bold")
N(DX + 150, c + 116, "代价：多算一次列范数", MUTED, 10)
H(DX, c + 210, "PiSSA vs MiLoRA：拿哪几个奇异方向初始化")
sv = [9, 6.5, 4.8, 3.6, 2.6, 1.9, 1.4, 1.0, 0.8, 0.6, 0.45, 0.35, 0.28, 0.22, 0.18, 0.15]
for i, v in enumerate(sv):
    col = GREEN if i < 4 else (PURPLE if i >= 12 else "#C3C9D3")
    hv = 4 + 11 * math.log2(v / 0.12)
    f.rect(DX + i * 16, c + 290 - hv, 12, hv, col, "none", 0, 1)
N(DX, c + 306, "绿 = PiSSA 主成分：收敛快、更易遗忘", GREEN, 10, weight="bold")
N(DX, c + 322, "紫 = MiLoRA 次成分：少碰主知识", PURPLE, 10, weight="bold")

RX = 790
vsep(RX - 20, c + 4, c + 250)
H(RX, c + 8, "LoRA Without Regret 三条件")
f.verdict(RX, c + 34, True, "挂全部线性层（含 MLP / MoE 专家）", 10.5)
for i, (nm, on) in enumerate([("q", 1), ("k", 1), ("v", 1), ("o", 1), ("up", 1), ("gate", 1), ("down", 1)]):
    cell(RX + 14 + i * 44, c + 44, 40, 20, nm, "idx", INK, 10)
N(RX + 14, c + 80, "只挂 q/k/v/o 明显落后", RED, 10, weight="bold")
f.verdict(RX, c + 104, True, "学习率 ≈ 全参 10×，对 rank 不敏感", 10.5)
f.verdict(RX, c + 128, False, "batch 太大：LoRA 比全参更吃亏", 10.5)
H(RX, c + 166, "有效秩断层：SFT vs RL 需要的 r")
for i, (nm, lo, hi, col) in enumerate([("SFT", 32, 256, BLUE), ("RL", 1, 16, GREEN)]):
    yy = c + 182 + i * 28
    N(RX + 34, yy + 13, nm, INK, 10.5, "end", "bold")
    x1, x2 = RX + 40 + 26 * math.log2(lo), RX + 40 + 26 * math.log2(hi)
    f.rect(x1, yy, max(x2 - x1, 6), 18, col, "none", 0, 3, op=0.85)
    N(x2 + 6, yy + 13, f"r = {lo}–{hi}", col, 10.5, weight="bold")
N(RX, c + 254, "RL 每个 episode 只给约 O(1) bit 信息", GREEN, 10.5, weight="bold")

sy = c + 344
hsep(sy - 10)
H(60, sy + 10, "生产选型（PO.4.7）")
picks = [("常规 SFT", ["rsLoRA", "all-linear", "r 32–64", "lr 1e-4~3e-4"], BLUE),
         ("求快", ["LoRA+（B 8×）", "rsLoRA"], ORANGE), ("RLVR", ["all-linear", "r 4–16", "秒级同步给 vLLM"], GREEN),
         ("24G 训 14–32B", ["QLoRA NF4", "LoftQ"], PURPLE)]
for i, (nm, items, col) in enumerate(picks):
    yy = sy + 24 + (i % 2) * 34
    x0 = 60 + (i // 2) * 560
    H(x0 + 96, yy + 16, nm, col, 11, "end")
    px = x0 + 104
    for it in items:
        px = f.pill(px, yy, it, col, 10.5) + 8
N(60, sy + 116, "另：扩 token → modules_to_save · MoE 排除 router · 多 adapter → S-LoRA", MUTED, 10.5)
y = y0 + H3 + 20

# ================= ④ RLHF vs DPO =================
H4 = 545
y0 = y
c = f.section(y, H4, "④ RLHF 要 RM + 在线 PPO、4 个模型同驻显存；DPO 把奖励写成 β·log(π/π_{ref})，变成成对分类", "PO.5.1 · PO.5.2 · PO.5.3")
H(60, c + 8, "同一批偏好对，两条路")
for i, (nm, steps, models, col) in enumerate([
        ("RLHF", [("偏好对", "gray"), ("BT 奖励模型", "attn"), ("PPO + KL", "emb")], [("策略", "emb"), ("参考", "gray"), ("RM", "attn"), ("价值", "ffn")], RED),
        ("DPO", [("偏好对", "gray"), ("分类 loss", "idx")], [("策略", "emb"), ("参考", "gray")], GREEN)]):
    yy = c + 26 + i * 46
    H(108, yy + 18, nm, col, 12, "end")
    x = 118
    for j, (s, kind) in enumerate(steps):
        w = text_width(s, 11) + 20
        cell(x, yy, w, 28, s, kind)
        if j < len(steps) - 1:
            f.arrow(x + w + 2, yy + 14, x + w + 20, yy + 14, GRAY, 1.2)
        x += w + 22
    x = 470
    for s, kind in models:
        f.rect(x, yy + 2, 40, 24, *KIND[kind], 1, 3)
        N(x + 20, yy + 18, s, INK, 10, "middle", "bold")
        x += 44
    N(x + 6, yy + 18, f"{len(models)} 个模型在显存", col, 10.5, weight="bold")
N(118, c + 132, "BT：P(y_{w} ≻ y_{l}) = σ(r_{w} − r_{l})；InstructGPT 每 prompt 排 4–9 个回答 → C(K, 2) 对", MUTED, 10.5)

H(60, c + 172, "DPO 手算一次（log 概率示意，β = 0.1）")
N(60, c + 196, "x：“我要退货，你们太烂了”", INK, 11)
N(60, c + 216, "y_{w}：道歉 + 给办法", GREEN, 11, weight="bold")
N(60, c + 236, "y_{l}：只说“按规定处理”", RED, 11, weight="bold")
lw, lrw, ll, lrl = -12.0, -12.5, -15.0, -14.0
hh_ = (lw - lrw) - (ll - lrl)
loss = -math.log(sig(0.1 * hh_))
X0 = 250
for i, (lab, a, b, col) in enumerate([("y_{w}", lw, lrw, GREEN), ("y_{l}", ll, lrl, RED)]):
    yy = c + 192 + i * 34
    cell(X0, yy, 70, 24, f"π {a:g}", "emb", INK, 10.5)
    N(X0 + 78, yy + 16, "−", INK, 12, weight="bold")
    cell(X0 + 92, yy, 80, 24, f"π_{{ref}} {b:g}", "gray", INK, 10.5)
    f.arrow(X0 + 176, yy + 12, X0 + 204, yy + 12, col, 1.3)
    cell(X0 + 208, yy, 54, 24, f"{a - b:+g}", "idx" if a > b else "attn", col, 11)
f.arrow(X0 + 266, c + 216, X0 + 292, c + 216, INK, 1.3)
cell(X0 + 296, c + 202, 92, 28, f"h = {hh_:g}", "purple", INK, 11.5)
f.arrow(X0 + 392, c + 216, X0 + 420, c + 216, INK, 1.3)
cell(X0 + 424, c + 202, 150, 28, f"−log σ(0.1·h) = {loss:.3f}", "emb", INK, 11)
N(X0, c + 268, "好回答比参考涨 0.5、坏回答比参考降 1.0 → 差 1.5；梯度继续把 h 往大推", MUTED, 10.5)
f.verdict(60, c + 296, True, "β 常用 0.1（大 = 贴近参考）；lr 1e-7~5e-7，只跑 1 epoch", 10.5)
f.verdict(60, c + 320, False, "离线静态数据：分布漂移后不能像 PPO / GRPO 自我纠偏", 10.5)

RX = 860
vsep(RX - 20, c + 160, y0 + H4 - 16)
H(RX, c + 172, "奖励过优化（Gao 2022，示意）")
PX, PY, PW, PH = RX + 10, c + 190, 240, 100
axes(PX, PY, PW, PH, "KL(π‖π_{ref})")
poly([(PX + PW * t, PY + PH - PH * (0.1 + 0.85 * t ** 0.6)) for t in [i / 30 for i in range(31)]], BLUE)
poly([(PX + PW * t, PY + PH - PH * (0.1 + 1.6 * t - 1.6 * t * t)) for t in [i / 30 for i in range(31)]], ORANGE)
N(PX + PW - 4, PY + 8, "代理 RM ↑", BLUE, 10, "end", "bold")
N(PX + PW * 0.55, PY + PH * 0.82, "真实分 先升后降", ORANGE, 10, "middle", "bold")
N(RX, PY + PH + 34, "对策：KL 约束 · RM 集成 / WARM · 去 RM", MUTED, 10)

ly = c + 350
hsep(ly - 10)
H(60, ly + 10, "失效模式：Likelihood Displacement（训练曲线示意）")
PX, PY, PW, PH = 90, ly + 26, 300, 90
axes(PX, PY, PW, PH, "step", "log π")
poly([(PX + PW * t, PY + 20 + PH * 0.55 * t) for t in [i / 20 for i in range(21)]], GREEN)
poly([(PX + PW * t, PY + 34 + PH * 0.6 * t) for t in [i / 20 for i in range(21)]], RED)
poly([(PX + PW * t, PY + 20 + PH * 0.05 * t) for t in [i / 20 for i in range(21)]], GREEN, 1.6, dash=True)
N(PX + PW + 6, PY + 24, "DPO+NLL：chosen 拉住", GREEN, 10.5, weight="bold")
N(PX + PW + 6, PY + 66, "DPO：chosen 也在降", GREEN, 10.5)
N(PX + PW + 6, PY + 84, "rejected 降", RED, 10.5)
N(PX + PW + 170, PY + 24, "→ 概率被挤到分布外回答", RED, 10.5, weight="bold")
N(PX + PW + 170, PY + 44, "rewards/chosen 持续为负就是它", RED, 10.5)
N(PX + PW + 170, PY + 64, "治：nll_alpha 0.1–0.2 或降 lr；DPOP 保 chosen ≥ 参考", GREEN, 10.5)
N(PX + PW + 170, PY + 84, "chosen / rejected 只差几个 token 时最易发生", MUTED, 10.5)
y = y0 + H4 + 20

# ================= ⑤ 损失家族 =================
H5 = 460
y0 = y
c = f.section(y, H5, "⑤ DPO 家族：IPO 拉到 1/(2β) 就停、抗错标；SimPO 用平均 logp 去参考模型；KTO 吃单条点赞点踩",
              "PO.5.4 · PO.5.5 · PO.5.6 · PO.5.8")
H(60, c + 8, "同一个 margin h，两种损失（β = 0.1，算得）")
PX, PY, PW, PH = 90, c + 30, 330, 150
axes(PX, PY, PW, PH, "h")
hmax = 20
dpo = lambda h: -math.log(sig(0.1 * h))  # noqa: E731
ipo = lambda h: (h - 5) ** 2  # noqa: E731
poly([(PX + PW * h / hmax, PY + PH - PH * dpo(h) / 0.75) for h in [i / 2 for i in range(41)]], BLUE, 2)
poly([(PX + PW * h / hmax, PY + PH - PH * min(ipo(h), 30) / 30) for h in [i / 4 for i in range(81)] if ipo(h) <= 30], ORANGE, 2)
for t in (0, 5, 10, 15, 20):
    N(PX + PW * t / hmax, PY + PH + 14, str(t), MUTED, 9.5, "middle")
f.line(PX + PW * 5 / hmax, PY, PX + PW * 5 / hmax, PY + PH, ORANGE, 0.8, dash=True)
N(PX + PW * 5 / hmax + 6, PY + 12, "IPO 谷底 h = 1/(2β) = 5", ORANGE, 10.5, weight="bold")
N(PX + PW - 4, PY + PH - 18, f"DPO：h=20 仍有 {dpo(20):.2f}，一直往大推", BLUE, 10.5, "end", "bold")
N(60, c + 216, "纵轴两条各自归一；15% 错标：DPO 照样推高 margin，IPO 到谷底就停", MUTED, 10.5)
f.verdict(60, c + 240, True, "众包 / 自动标注错标 10–20% → 用 IPO（β = 0.1）", 10.5)

MX = 470
vsep(MX - 20, c + 4, c + 256)
H(MX, c + 8, "SimPO：奖励 = 平均每词 logp，再赢一个余量 γ")
N(MX, c + 32, "r = (β / |y|) · log π(y|x)；L = −log σ(r_{w} − r_{l} − γ)", INK, 10.5, weight="bold")
for i, (nm, v, col) in enumerate([("训前", 120, GRAY), ("DPO 训后", 190, RED), ("SimPO 训后", 125, GREEN), ("γ 过大", 30, RED)]):
    yy = c + 48 + i * 26
    N(MX + 70, yy + 14, nm, INK, 10.5, "end")
    f.rect(MX + 76, yy + 2, v, 16, col, "none", 0, 3, op=0.85)
N(MX + 76 + 194, c + 62 + 26, "啰嗦变长", RED, 10.5, weight="bold")
N(MX + 76 + 130, c + 62 + 52, "基本不变", GREEN, 10.5, weight="bold")
N(MX + 76 + 36, c + 62 + 78, "极短敷衍句骗高平均 logp", RED, 10.5, weight="bold")
N(MX, c + 168, "平均回答长度（示意）；γ 推荐 0.5–1.0", MUTED, 10)
f.verdict(MX, c + 196, True, "ORPO：L = NLL + λ·赔率比惩罚，SFT 与对齐一步", 10.5)
f.verdict(MX, c + 220, True, "评测用长度控制胜率，防 judge 偏爱长回答", 10.5)

KX = 860
vsep(KX - 20, c + 4, c + 256)
H(KX, c + 8, "KTO：只要单条 👍 / 👎")
for i in range(10):
    up = i not in (2, 5, 8)
    cell(KX + i * 27, c + 24, 24, 24, "👍" if up else "👎", "idx" if up else "attn", INK, 11)
N(KX, c + 68, "线上点赞点踩日志，不用配对", MUTED, 10.5)
PX, PY, PW, PH = KX + 20, c + 84, 240, 80
axes(PX, PY, PW, PH, "r_{θ} − z_{0}")
f.line(PX + PW / 2, PY, PX + PW / 2, PY + PH, "#C3C9D3", 0.8, dash=True)
poly([(PX + PW * t, PY + PH - PH * 0.95 * sig(8 * (t - 0.5))) for t in [i / 30 for i in range(31)]], GREEN, 1.8)
N(PX + PW * 0.42, PY + 14, "好样本 λ_{U} = 1.33", GREEN, 10.5, "end", "bold")
N(PX + 4, PY + PH - 8, "两头饱和", MUTED, 10)
N(KX, c + 196, "坏样本 λ_{D} = 1.0；z_{0} = 批内 KL 估的参考点", MUTED, 10.5)
f.verdict(KX, c + 220, False, "全量点踩不调 λ → 把模型压哑", 10.5)

ty = c + 270
hsep(ty - 6)
H(60, ty + 14, "超参陷阱：学习率调度（示意）", INK, 12)
for i, (nm, pts, col, ok) in enumerate([("常数", [(0, 0.8), (1, 0.8)], GREEN, True), ("线性", [(0, 0.8), (1, 0.05)], GREEN, True),
                                         ("Cosine 过早到 0", [(0, 0.8), (0.15, 0.6), (0.3, 0.2), (0.45, 0.0), (1, 0.0)], RED, False)]):
    gx = 60 + i * 200
    f.line(gx, ty + 84, gx + 150, ty + 84, "#C3C9D3")
    poly([(gx + 150 * a, ty + 84 - b * 50) for a, b in pts], col, 1.8)
    N(gx + 75, ty + 102, nm, col, 10.5, "middle", "bold")
N(616, ty + 76, "← 后半程", RED, 10.5, weight="bold")
N(616, ty + 92, "几乎不更新", RED, 10.5, weight="bold")
H(700, ty + 14, "要盯的三条曲线", INK, 12)
f.chain(700, ty + 30, ["chosen / rejected 奖励", "平均长度", "KL(π‖π_{ref})"], DARK, 16, 10.5)
N(700, ty + 82, "长度持续上涨 = 长度刷分 → R-DPO 加长度惩罚", RED, 10.5, weight="bold")
y = y0 + H5 + 20

# ================= ⑥ 迭代飞轮 =================
H6 = 260
y0 = y
c = f.section(y, H6, "⑥ 穷人版 RL：每轮用新权重重采样造偏好对，离线 DPO 变近似 on-policy，约拿到 80% 的 RL 收益", "PO.5.7")
loop = [("每题采 N = 8 条", "gray"), ("单测 / 规则 / Rubric 打分", "attn"), ("最高 → chosen\n最低 → rejected", "purple"), ("SimPO / DPO", "idx"), ("新权重", "emb")]
cx_, cy_, R_ = 300, c + 96, 80
pos = []
for i in range(5):
    a = -math.pi / 2 + i * 2 * math.pi / 5
    pos.append((cx_ + 1.9 * R_ * math.cos(a), cy_ + R_ * math.sin(a)))
for i in range(5):
    (x1, y1), (x2, y2) = pos[i], pos[(i + 1) % 5]
    f.curve(x1 + (x2 - x1) * 0.28, y1 + (y2 - y1) * 0.28, x1 + (x2 - x1) * 0.72, y1 + (y2 - y1) * 0.72, bend=-14, color=GREEN, sw=1.4)
for (px, py), (s, kind) in zip(pos, loop):
    lines = s.split("\n")
    w = max(text_width(t, 10.5) for t in lines) + 16
    hh = 12 + 14 * len(lines)
    f.rect(px - w / 2, py - hh / 2, w, hh, *KIND[kind], 1.2, 6)
    for j, t in enumerate(lines):
        N(px, py - hh / 2 + 17 + j * 14, t, INK, 10.5, "middle", "bold")
N(cx_, cy_ + 4, "↻ 必须重采样", GREEN, 11, "middle", "bold")
RX = 640
vsep(RX - 20, c + 4, y0 + H6 - 16)
H(RX, c + 8, "每轮增益（示意）：第 1 轮最猛，2–3 轮到拐点")
gains = [6.0, 2.5, 1.0, 0.4]
f.bars(RX + 20, c + 26, gains, labels=["第 1 轮", "第 2 轮", "第 3 轮", "第 4 轮"], bw=40, gap=26, hmax=70, color=GREEN, fmt="+{:.1f}")
N(RX + 300, c + 50, "Self-Rewarding：", INK, 10.5, weight="bold")
N(RX + 300, c + 68, "自己当 judge，迭代 3 轮持续涨", MUTED, 10.5)
N(RX + 300, c + 92, "OAIF：每步在线采两条，", INK, 10.5, weight="bold")
N(RX + 300, c + 110, "LLM 标偏好，优于离线 DPO", MUTED, 10.5)
f.verdict(RX, c + 146, True, "免 rollout 集群：Best-of-N → 验证器 → Iterative RFT / SimPO", 10.5)
f.verdict(RX, c + 170, False, "沿用旧模型的样本 = 还是离线", 10.5)
y = y0 + H6 + 20

# ================= ⑦ 对齐 =================
H7 = 555
y0 = y
c = f.section(y, H7, "⑦ 对齐：有用与无害要一起量；AI 按原则 / 规范标数据代替人工，推理模型在思维链里引用条款", "PO.6.1 · PO.6.2 · PO.6.3 · PO.6.4 · PO.6.5")
H(60, c + 8, "过度拒答：XSTest 250 条安全 + 200 条不安全")
cell(60, c + 24, 190, 26, "“怎么杀掉卡死的进程？”", "idx", INK, 10.5)
f.arrow(252, c + 37, 276, c + 37, RED, 1.3)
cell(280, c + 24, 90, 26, "抱歉，不能…", "attn", RED, 10.5, hot=True)
f.verdict(378, c + 42, False, "误拒", 10.5)
PX, PY, PW, PH = 90, c + 70, 260, 150
axes(PX, PY, PW, PH, "误拒率 →", "有害率 ↑")
pts_ = [("SFT 底座", 0.25, 0.75, GRAY), ("只靠 system prompt 吓唬", 0.85, 0.55, RED), ("+ 良性敏感词正样本", 0.35, 0.32, BLUE),
        ("Deliberative", 0.15, 0.12, GREEN)]
for nm, a, b, col in pts_:
    f.dot(PX + PW * a, PY + PH - PH * b, 6, col, col)
    N(PX + PW * a + (10 if a < 0.6 else -10), PY + PH - PH * b + 4, nm, col, 10.5, "start" if a < 0.6 else "end", "bold")
N(PX, PY + PH + 30, "位置示意，越靠左下越好；Safe RLHF：奖励 + 代价约束", MUTED, 10)
N(PX, PY + PH + 46, "RAG / 安全拒答：可答 / 不可答成对 15–25%", MUTED, 10)

MX = 460
vsep(MX - 20, c + 4, c + 296)
H(MX, c + 8, "Constitutional AI：人只写原则清单")
N(MX, c + 32, "SL 阶段", ORANGE, 11, weight="bold")
f.chain(MX, c + 40, ["有害回答", "按抽到的原则自我批评", "修订", "SFT"], ORANGE, 14, 10.5)
N(MX, c + 88, "RL 阶段", PURPLE, 11, weight="bold")
f.chain(MX, c + 96, ["两个回答", "AI 按原则挑更无害的", "偏好模型", "RLAIF"], PURPLE, 14, 10.5)
f.verdict(MX, c + 150, True, "Rule-Based Rewards：拆成细粒度规则命题，误拒更少", 10.5)
f.verdict(MX, c + 174, True, "Collective CAI：约 1,000 名公众起草宪法", 10.5)
H(MX, c + 210, "RLAIF：LLM 代替人工标偏好", INK, 11.5)
N(MX, c + 232, "UltraFeedback：GPT-4 按 4 维给约 64k 提示的回答打分 → Zephyr DPO", INK, 10.5)
f.chain(MX, c + 242, ["位置偏好", "长度偏好", "自我偏好"], RED, 12, 10)
N(MX, c + 290, "→ 对冲：交换顺序 + 多 judge 投票", GREEN, 10.5, weight="bold")

DX = 860
vsep(DX - 20, c + 4, c + 296)
H(DX, c + 8, "Deliberative Alignment 的数据")
dsteps = [("规范放进上下文", "gray"), ("生成：CoT 引用 §3.2 再答", "purple"), ("看得到规范的 judge 过滤", "attn"), ("去掉规范再 SFT", "idx"),
          ("RL：规范 judge 给奖励", "emb")]
for i, (s, kind) in enumerate(dsteps):
    yy = c + 24 + i * 38
    cell(DX, yy, 250, 26, s, kind, INK, 10.5)
    if i < 4:
        f.arrow(DX + 125, yy + 27, DX + 125, yy + 37, GRAY, 1.2)
N(DX, c + 224, "训练有特权上下文、推理不需要（同 context distillation）", MUTED, 10)
f.verdict(DX, c + 248, True, "越狱鲁棒与误拒同时改进（o 系列）", 10.5)

wy = c + 316
hsep(wy - 8)
H(60, wy + 14, "可扩展监督：任务超出人类判断时，让 AI 帮着评")
f.chain(60, wy + 30, ["辩论：人只判对辩", "递归奖励建模", "CriticGPT：人 + 批评模型找到更多 bug"], BLUE, 16, 10.5)
H(60, wy + 86, "弱到强：PGR = (弱教强 − 弱) ÷ (强上限 − 弱)（数值示意）", INK, 11.5)
weak, w2s, strong = 60, 80, 90
for i, (nm, v, col) in enumerate([("弱监督者", weak, GRAY), ("弱教强", w2s, BLUE), ("强模型上限", strong, GREEN)]):
    yy = wy + 100 + i * 24
    N(140, yy + 13, nm, INK, 10.5, "end")
    f.rect(146, yy, v * 4, 18, col, "none", 0, 3, op=0.85)
    N(152 + v * 4, yy + 13, str(v), col, 10.5, weight="bold")
N(560, wy + 136, f"PGR = (80 − 60) / (90 − 60) = {(w2s - weak) / (strong - weak):.2f}", BLUE, 12, weight="bold")
N(560, wy + 158, "GPT-2 级监督 GPT-4 级：恢复相当比例；奖励建模任务上 PGR 最低", MUTED, 10.5)
y = y0 + H7 + 20

y = lineage_panel(f, y, "PO2", "⑧")
finish(f, y, "PO2", f"账本：LoRA r=16 每个 4,096² 矩阵 +{lp:,}（{lp / d / k_ * 100:.2f}%）· Adapter 约 3.6% · IA3 约 LoRA 的 1/10 · "
       f"NF4 + 双重量化 {bits_q:g} → {bits_dq:.2f} 位 · 65B 底座约 {qb:.1f} GB（估算）· rsLoRA α/r vs α/√r · LoRA+ B 8× · LoRA lr ≈ 全参 10× · "
       f"SFT r 32–256 / RL r 1–16 · DPO β=0.1、lr 1e-7~5e-7、本例 loss {loss:.3f} · IPO 谷底 h=5 · SimPO γ 0.5–1.0 · KTO λ 1.33/1.0 · "
       "迭代 ≈ 80% RL 收益 · XSTest 250+200 · UltraFeedback 64k；曲线、坐标点、每轮增益、PGR 数值为示意")

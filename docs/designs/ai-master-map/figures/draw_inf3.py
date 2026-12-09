"""INF3 解码加速与推理时计算：结构化输出、投机解码、多想一会儿。
数字照抄 map.json（INF.7–INF.9）；玩具概率分布、草稿的 p / q、路由的每题 token 数、覆盖率的 p = 0.3 为示意，图上标出。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import INK, MUTED, finish, lineage_panel, start, system_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

FID = "INF3"
GRAYF, GRAYS = KIND["gray"]
f, y = start(FID, "贯穿例子：推理模型回答“北京明天多少度”，要输出 {\"temp\": 23.5}——每步怎么挑词、怎么一次猜 4 个、难题怎么多想")
y = system_panel(f, y, FID)

# ================= ② 每步挑词 =================
Y = y
H = 520
y = f.section(Y, H, "② 每步挑词：min-p 按最高概率的 5% 截断，高确定时不放长尾；语法掩码把非法 token 打成 −∞",
              "INF.7.1 · INF.7.2")
TOP = [("23", 0.78), ("22", 0.08), ("24", 0.05)]
NTAIL, PT = 30, 0.09 / 30
probs = [p for _, p in TOP] + [PT] * NTAIL
cum, k_topp = 0.0, 0
for p in probs:
    cum += p
    k_topp += 1
    if cum >= 0.95 - 1e-9:
        break
thr = 0.05 * max(probs)
k_minp = sum(p >= thr for p in probs)
f.text(60, y + 10, "位置 {\"temp\": ▮ 的下一个 token（示意：p_{max} = 0.78，30 个长尾各 0.003；柱高 ∝ √p）", 12, "start", "bold")


def dist_row(yy, keep, label, col, note):
    f.text(60, yy + 30, label, 11.5, "start", "bold", col)
    bx = 170
    for i, p in enumerate(probs):
        w = 22 if i < 3 else 9
        h = max(2, math.sqrt(p) * 64)
        kept = i < keep
        f.rect(bx, yy + 44 - h, w - 2, h, (GREEN if kept else "#C3C9D3"), "none", 0, 1)
        if i < 3:
            f.text(bx + (w - 2) / 2, yy + 58, TOP[i][0], 9.5, "middle", "bold", MUTED)
        bx += w
    f.line(170, yy + 44, bx, yy + 44, "#8A94A6", 0.8)
    f.text(bx + 10, yy + 34, note, 11, "start", "bold", col)


dist_row(y + 22, k_topp, "top-p 0.95", RED, f"留 {k_topp} 个：凑够 95% 要放进 {k_topp - 3} 个长尾垃圾")
dist_row(y + 92, k_minp, "min-p 0.05", GREEN, f"阈值 0.05 × 0.78 = {thr:.3f}：只留 {k_minp} 个")
f.text(170, y + 172, "不确定的位置 p_{max} 小，阈值跟着变低、自动放宽；公式 p_{i} ≥ p_{min} · max_{j} p_{j}", 10.5, color=MUTED)
# 温度 / Greedy 复读
f.text(60, y + 204, "温度：推理模型 T ≈ 0.6–0.7；T = 0（Greedy）低熵长 CoT 掉进复读，T > 1.1 语义发散", 12, "start", "bold")
seq = ["设 x =", "等等，", "我再检查一下", "等等，", "我再检查一下", "等等，", "…"]
x = 60
for i, s in enumerate(seq):
    w = 16 + len(s) * 11
    loop = 1 <= i <= 5
    f.rect(x, y + 216, w, 22, "#FDE2E1" if loop else GRAYF, RED if loop else GRAYS, 1, 3)
    f.text(x + w / 2, y + 231, s, 10, "middle", "bold", RED if loop else MUTED)
    x += w + 3
f.text(x + 6, y + 231, "直到打满 max_tokens", 11, "start", "bold", RED)
f.text(60, y + 262, "Qwen3 / DeepSeek-R1 官方：T ≈ 0.6、top_p ≈ 0.95、禁用 Greedy；调对常涨 3–5 点", 10.5, "start", "bold", DARK)
f.text(60, y + 282, "重复惩罚 > 1.2：第二次写字段名 \"temp\" 被压低 → JSON 结构被破坏；结构化场景保持 1.0–1.05", 10.5, "start", "bold", RED)

# 右：约束解码
CX = 640
f.line(CX - 20, y + 192, CX - 20, y + 450, "#D5D9E0", 1, dash=True)
f.line(48, y + 192, CX - 30, y + 192, "#D5D9E0", 1, dash=True)
f.text(CX, y + 206, "约束解码：Schema 编译成下推自动机，当前状态只放行合法 token", 12, "start", "bold")
states = [("{", False), ("\"temp\"", False), (":", False), ("数字", True), ("}", False)]
x = CX
for i, (s, cur) in enumerate(states):
    w = 30 + len(s) * 7
    f.rect(x, y + 222, w, 26, "#FDEBD3" if cur else "#FFFFFF", ORANGE if cur else GRAYS, 1.8 if cur else 1, 13)
    f.text(x + w / 2, y + 239, s, 11, "middle", "bold", DARK if cur else MUTED)
    if i < len(states) - 1:
        f.arrow(x + w + 2, y + 235, x + w + 18, y + 235, "#4B5563", 1.2)
    x += w + 20
f.text(x + 4, y + 240, "← 现在在这", 10.5, "start", "bold", ORANGE)
cands = [("23", 2.1, True), ("22", 1.4, True), ("-", 0.2, True), ("\"二十三\"", 1.0, False), ("Sure", 0.8, False), ("null", 0.5, False)]
for i, (t, lg, ok) in enumerate(cands):
    cx_ = CX + i * 86
    f.rect(cx_, y + 266, 80, 24, KIND["idx"][0] if ok else "#FDE2E1", GREEN if ok else RED, 1, 4)
    f.text(cx_ + 40, y + 282, t, 10.5, "middle", "bold", GREEN if ok else RED)
    f.text(cx_ + 40, y + 306, f"{lg:g}" if ok else f"{lg:g} → −∞", 10, "middle", "bold", INK if ok else RED)
f.text(CX - 6, y + 306, "logit", 9.5, "end", color=MUTED)
f.text(CX, y + 330, "15 万词表：大部分掩码与上下文无关、提前算好，只剩少量现算", 10.5, color=MUTED)
f.stacked(CX, y + 340, 420, 18, [(97, "#7FB3E0", "预计算静态掩码"), (3, ORANGE, "")], show_pct=False)
f.text(CX + 428, y + 354, "每步 < 0.1 ms", 11, "start", "bold", GREEN)
f.text(CX, y + 380, "比例示意", 9.5, color=MUTED)
for k, (nm, v, col) in enumerate([("只靠 prompt 约束", 98, RED), ("XGrammar", 100, GREEN)]):
    yy = y + 396 + k * 22
    f.text(CX + 110, yy + 12, nm, 10.5, "end")
    f.rect(CX + 118, yy + 1, (v - 90) * 22, 14, col, "none", 0, 2)
    f.text(CX + 124 + (v - 90) * 22, yy + 13, f"{v}% 合法", 10.5, "start", "bold", col)
f.text(CX + 118, y + 452, "轴从 90% 起；剩下的 2% 就是线上告警源", 9.5, color=MUTED)
f.verdict(60, y + 316, False, "保语法不保语义：588.5 被抽成 58.5 仍合法 → 少量 SFT 保语义 + XGrammar 保语法", 11)
f.verdict(60, y + 340, False, "约束过紧：被迫在不想结束的地方闭合括号，质量下降，Schema 要留自由度", 11)
f.text(60, y + 380, "压缩 FSM：固定片段（如字段名 \"temp\"）一次跳过，不逐 token 解码", 10.5, "start", "bold", BLUE)
y = Y + H + 20

# ================= ③ 投机解码怎么验 =================
Y = y
H = 430
y = f.section(Y, H, "③ 投机解码：草稿一次猜 4 个，主模型一次前向全验；按 min(1, p/q) 接受，第一处拒绝就从 (p − q)₊ 重采样",
              "INF.8.1")
f.text(60, y + 10, "草稿接在 {\"temp\": 后面猜 4 个 token（p = 主模型概率、q = 草稿概率，示意）", 12, "start", "bold")
DR = [("23", 0.6, 0.7, 0.0), (".", 0.8, 0.6, 0.4), ("5", 0.5, 0.2, 0.7), ("}", 0.9, 0.9, None)]
x0 = 150
for i, (t, q, p, u) in enumerate(DR):
    xx = x0 + i * 130
    acc = min(1, p / q)
    status = "acc" if (u is not None and u <= acc) else ("rej" if u is not None else "skip")
    col = {"acc": GREEN, "rej": RED, "skip": "#9AA3B2"}[status]
    f.rect(xx, y + 26, 110, 30, {"acc": KIND["idx"][0], "rej": "#FDE2E1", "skip": GRAYF}[status], col, 1.6, 6)
    f.text(xx + 55, y + 47, t, 14, "middle", "bold", col)
    f.text(xx + 55, y + 76, f"q = {q}  p = {p}", 10.5, "middle", color=INK)
    f.text(xx + 55, y + 94, f"min(1, p/q) = {acc:.2f}", 10.5, "middle", "bold", col)
    if u is not None:
        f.text(xx + 55, y + 112, f"随机 u = {u} → " + ("接受" if status == "acc" else "拒绝"), 10.5, "middle", "bold", col)
    else:
        f.text(xx + 55, y + 112, "拒绝点之后全丢", 10.5, "middle", "bold", col)
f.text(140, y + 47, "草稿", 11, "end", "bold", PURPLE)
f.text(140, y + 94, "验证", 11, "end", "bold", BLUE)
f.curve(x0 + 2 * 130 + 55, y + 120, x0 + 2 * 130 + 55, y + 168, bend=-30, color=RED, sw=1.4, label="")
f.rect(x0 + 2 * 130, y + 168, 110, 30, "#FFF4C2", "#C9A227", 1.6, 6)
f.text(x0 + 2 * 130 + 55, y + 189, "8", 14, "middle", "bold", DARK)
f.text(x0 + 2 * 130 + 125, y + 182, "从残差 (p − q)₊ 重采样", 10.5, "start", "bold", DARK)
f.text(60, y + 230, "这一次前向产出：", 12, "start", "bold")
for i, t in enumerate(["23", ".", "8"]):
    f.rect(170 + i * 46, y + 214, 40, 26, KIND["idx"][0] if i < 2 else "#FFF4C2", GREEN if i < 2 else "#C9A227", 1.4, 4)
    f.text(190 + i * 46, y + 232, t, 12, "middle", "bold")
f.text(320, y + 232, "3 个 token（全接受时 4 + 1 个 bonus = 5 个）", 11.5, "start", "bold", GREEN)
f.text(60, y + 262, "输出分布与主模型严格一致（无损）；贪心时改为比 argmax，两种设置接受率不同，要记录", 10.5, color=MUTED)
f.text(60, y + 282, "EAL 口径：含 bonus 每轮 n + 1，不含的数字小 1，先对口径再比；Qwen 默认 top-k / top-p / 重复惩罚要关", 10.5, "start", "bold", RED)
# 右：时间与 batch
RX = 760
f.line(RX - 20, y + 4, RX - 20, y + 350, "#D5D9E0", 1, dash=True)
f.text(RX, y + 10, "为什么快：decode 访存受限，验 4 个和算 1 个差不多贵", 12, "start", "bold")
f.text(RX, y + 40, "逐个生成", 10.5, "start", "bold", MUTED)
for i in range(3):
    f.rect(RX + 70 + i * 62, y + 28, 58, 18, "#DCEBFA", BLUE, 1, 3)
f.text(RX + 70 + 3 * 62 + 4, y + 42, "3 次大前向", 10.5, "start", "bold", RED)
f.text(RX, y + 70, "投机", 10.5, "start", "bold", GREEN)
for i in range(4):
    f.rect(RX + 70 + i * 14, y + 58, 12, 18, "#ECE6FA", PURPLE, 1, 2)
f.rect(RX + 70 + 4 * 14 + 4, y + 58, 62, 18, "#DCEBFA", BLUE, 1, 3)
f.text(RX + 70 + 4 * 14 + 72, y + 72, "4 次小 + 1 次大", 10.5, "start", "bold", GREEN)
f.text(RX, y + 110, "加速比随 batch 缩水（EPT-16）", 12, "start", "bold")
for k, (nm, v, col, lab) in enumerate([("batch 1–8", 3.0, GREEN, "2.5–3.5×"), ("batch 128", 0.9, RED, "可能 < 1×（示意）")]):
    yy = y + 126 + k * 30
    f.text(RX + 70, yy + 14, nm, 11, "end")
    f.rect(RX + 78, yy + 2, v * 70, 18, col, "none", 0, 3)
    f.text(RX + 84 + v * 70, yy + 15, lab, 11, "start", "bold", col)
f.line(RX + 78 + 70, y + 120, RX + 78 + 70, y + 186, "#8A94A6", 0.8, dash=True)
f.text(RX + 78 + 70, y + 198, "1×", 9.5, "middle", color=MUTED)
f.text(RX, y + 226, "高并发时计算受限，验证不再免费", 10.5, color=MUTED)
f.verdict(RX, y + 250, True, "按 batch_size 阈值自动关掉投机", 11.5)
f.chain(60, y + 312, ["2018 并行预测 + 贪心验证", "2023 min(1,p/q) 无损", "2023–24 树形验证一次验多支", "2024 长上下文 + 大 batch 投机"], BLUE, 20, 10.5)
f.text(60, y + 360, "长上下文时 KV 读取主导：草稿用稀疏 KV，让验证重新变成访存受限", 10.5, color=MUTED)
y = Y + H + 20

# ================= ④ 草稿从哪来 =================
Y = y
H = 600
y = f.section(Y, H, "④ 草稿越来越准：抄 → 挂头 → 特征自回归 → MTP → 块级；RL 中在线跟练",
              "INF.8.2 · INF.8.3 · INF.8.4 · INF.8.5 · INF.8.6")
# 主干
TX, TY0 = 70, y + 30
f.text(TX + 40, TY0 - 8, "主模型 68 层", 11, "middle", "bold")
for i in range(17):
    f.rect(TX, TY0 + i * 14, 80, 11, "#E5E7EB", "#8A94A6", 0.6, 2)
for lab, i, col in [("低层", 3, "#7FB3E0"), ("中层", 8, "#7FB3E0"), ("高层", 15, "#7FB3E0")]:
    f.rect(TX, TY0 + i * 14, 80, 11, col, "#3F86CC", 0.8, 2)
f.text(TX + 40, TY0 + 17 * 14 + 14, "最后隐状态 h", 10.5, "middle", "bold", BLUE)
f.rect(TX + 10, TY0 + 17 * 14 + 22, 60, 16, "#DCEBFA", BLUE, 1.2, 3)
HX = TX + 70
HY = TY0 + 17 * 14 + 30
rows = [
    ("Prompt Lookup", "从输入里找末尾 n-gram，把后面一段抄来当草稿", "0 参数；改代码 / RAG 改写命中高", GREEN, "lookup"),
    ("Lookahead", "Jacobi 迭代自己并行猜，攒 n-gram 池再验", "不用草稿模型", GREEN, "jacobi"),
    ("Medusa", "h 上并排挂 K 个头，各猜 +1…+K", "2.2–3.6×，越远的头越不准", ORANGE, "heads"),
    ("EAGLE-1/2/3", "特征层自回归：h_{t} + 已采样 token → h_{t+1}", "EAGLE-3 融合低/中/高层，最高约 6.5×", ORANGE, "feat"),
    ("MTP", "顺序模块，共享 embedding 与输出头，训练时就带着", "DeepSeek-V3 第 2 token 接受 85–90%，1.8×", PURPLE, "mtp"),
    ("DSpark（M4）", "5 层 dense 读主干隐状态，按块出草稿", "EAL 4.4–4.6；5/68 便宜，5/24 偏贵", PURPLE, "dspark"),
    ("块扩散（DFlash）", "少量去噪步一次出整块", "草稿成本 k·c → 约 1·c", BLUE, "diff"),
]
RX0 = 250
for k, (nm, how, num, col, kind) in enumerate(rows):
    yy = y + 20 + k * 40
    f.text(RX0, yy + 18, nm, 11.5, "start", "bold", col)
    gx = RX0 + 128
    if kind == "lookup":
        for i in range(10):
            hit = i in (3, 4, 5)
            f.rect(gx + i * 12, yy + 6, 10, 16, KIND["idx"][0] if hit else GRAYF, GREEN if hit else GRAYS, 0.8, 2)
        f.curve(gx + 54, yy + 6, gx + 150, yy + 6, bend=-10, color=GREEN, sw=1.1)
        for i in range(3):
            f.rect(gx + 140 + i * 12, yy + 6, 10, 16, KIND["idx"][0], GREEN, 0.8, 2)
    elif kind == "jacobi":
        for r in range(2):
            for i in range(4):
                f.rect(gx + i * 14 + r * 70, yy + 6, 12, 16, "#E8F5EC", GREEN, 0.8, 2)
            if r == 0:
                f.arrow(gx + 58, yy + 14, gx + 68, yy + 14, GREEN, 1)
        f.text(gx + 150, yy + 18, "迭代", 9.5, "start", color=MUTED)
    elif kind == "heads":
        for i in range(4):
            f.rect(gx + 30 + i * 34, yy + 6, 28, 16, KIND["attn"][0], ORANGE, 1, 3)
            f.text(gx + 44 + i * 34, yy + 18, f"+{i + 1}", 9.5, "middle", "bold", DARK)
        f.rect(gx, yy + 6, 22, 16, "#DCEBFA", BLUE, 1, 3)
        f.text(gx + 11, yy + 18, "h", 10, "middle", "bold", BLUE)
    elif kind == "feat":
        for i in range(4):
            f.rect(gx + i * 40, yy + 6, 26, 16, "#DCEBFA", BLUE, 1, 3)
            f.text(gx + 13 + i * 40, yy + 18, f"h{i}" if i else "h", 9.5, "middle", "bold", BLUE)
            if i < 3:
                f.arrow(gx + 27 + i * 40, yy + 14, gx + 39 + i * 40, yy + 14, ORANGE, 1.1)
    elif kind == "mtp":
        for i in range(2):
            f.rect(gx + i * 60, yy + 6, 48, 16, "#ECE6FA", PURPLE, 1, 3)
            f.text(gx + 24 + i * 60, yy + 18, f"深度 {i + 1}", 9.5, "middle", "bold", PURPLE)
        f.arrow(gx + 49, yy + 14, gx + 59, yy + 14, PURPLE, 1)
    elif kind == "dspark":
        for i in range(5):
            f.rect(gx + i * 16, yy + 4, 13, 20, "#ECE6FA", PURPLE, 1, 2)
        f.arrow(gx + 84, yy + 14, gx + 100, yy + 14, PURPLE, 1)
        for i in range(5):
            f.rect(gx + 104 + i * 12, yy + 6, 10, 16, KIND["idx"][0], GREEN, 0.8, 2)
    else:
        for i in range(5):
            f.rect(gx + i * 12, yy + 6, 10, 16, "#E5E7EB", GRAYS, 0.8, 2)
        f.arrow(gx + 64, yy + 14, gx + 80, yy + 14, BLUE, 1)
        for i in range(5):
            f.rect(gx + 84 + i * 12, yy + 6, 10, 16, KIND["idx"][0], GREEN, 0.8, 2)
    f.text(RX0 + 318, yy + 12, how, 10.5, "start", color=INK)
    f.text(RX0 + 318, yy + 28, num, 10.5, "start", "bold", col)
for k in (2, 3, 4, 5):
    f.line(HX, HY, RX0 - 6, y + 34 + k * 40, "#C3C9D3", 0.7)
f.text(TX + 88, TY0 + 3 * 14 + 10, "低", 9.5, "start", "bold", BLUE)
f.text(TX + 88, TY0 + 8 * 14 + 10, "中", 9.5, "start", "bold", BLUE)
f.text(TX + 88, TY0 + 15 * 14 + 10, "高", 9.5, "start", "bold", BLUE)

# 训练纪律
BY = y + 330
f.line(48, BY - 10, 1152, BY - 10, "#D5D9E0", 1, dash=True)
f.text(60, BY + 10, "草稿和主模型一起训：草稿损失对主干 stop-gradient", 12, "start", "bold")
f.rect(70, BY + 30, 120, 40, "#E5E7EB", "#8A94A6", 1.2, 6)
f.text(130, BY + 55, "主干（含共享头）", 10.5, "middle", "bold")
f.rect(260, BY + 30, 100, 40, "#ECE6FA", PURPLE, 1.4, 6)
f.text(310, BY + 55, "DSpark 草稿", 10.5, "middle", "bold", PURPLE)
f.arrow(190, BY + 42, 258, BY + 42, "#4B5563", 1.4)
f.text(224, BY + 36, "隐状态", 9.5, "middle", color=MUTED)
f.line(258, BY + 62, 192, BY + 62, RED, 1.4, dash=True)
f.text(225, BY + 67, "✕", 14, "middle", "bold", RED)
f.text(70, BY + 92, "梯度不回主干：embedding 与输出头也要 detach", 10.5, "start", "bold", RED)
f.text(60, BY + 118, "回传的话主干被改成“更好猜”= 分布更平滑、信息更少；EAL 变高别误读", 10.5, color=MUTED)
f.text(60, BY + 138, "RL 闭环：rollout 产生锚点 → 训练消费锚点 → 权重同步把新草稿送回 rollout", 10.5, "start", "bold", DARK)
f.text(60, BY + 158, "梯度裁剪按参数组分别做；1M 长上下文阶段起由 1 层 MTP 换成 DSpark", 10.5, color=MUTED)
# EAL 曲线
EX, EY = 560, BY + 4
f.text(EX, EY + 6, "RL 中策略漂移，草稿 EAL（含 bonus）会掉（曲线形状示意，端点取论文）", 12, "start", "bold")
ex = lambda s: EX + 40 + s * 15
ey = lambda v: EY + 140 - (v - 4.1) * 240
f.line(EX + 40, EY + 140, EX + 40 + 20 * 15, EY + 140, "#8A94A6")
f.line(EX + 40, EY + 20, EX + 40, EY + 140, "#8A94A6")
for v in (4.2, 4.4, 4.6):
    f.text(EX + 34, ey(v) + 4, f"{v}", 9.5, "end", color=MUTED)
f.text(EX + 190, EY + 156, "RL step →", 10, "middle", color=MUTED)
lines = [("冻结草稿", [4.42 - 0.19 * s / 20 for s in range(21)], RED, "4.42 → 4.23"),
         ("联合训练（均匀锚点）", [4.42 - 0.16 * s / 20 for s in range(21)], ORANGE, "几乎贴着冻结"),
         ("联合 + RAR", [4.42 + 0.08 * (1 - math.exp(-s / 3)) + 0.04 * math.sin(s / 2.5) for s in range(21)], GREEN, "稳在 4.4–4.6")]
for nm, vals, col, lab in lines:
    f.path("M" + " L".join(f"{ex(s):.1f} {ey(v):.1f}" for s, v in enumerate(vals)), col, 1.8)
for k, (nm, vals, col, lab) in enumerate(lines):
    f.text(ex(20) + 8, [ey(4.23) + 14, ey(4.26) - 2, ey(4.5) + 4][k], f"{nm}：{lab}", 10.5, "start", "bold", col)
# RAR 锚点
AY = BY + 178
f.text(60, AY, "RAR：草稿多在高熵位置被拒，下一块也从这里起 → 只从真实拒绝点采监督", 11.5, "start", "bold")
ent = [0.1, 0.1, 0.8, 0.2, 0.1, 0.9, 0.1, 0.1, 0.2, 0.85, 0.1, 0.1, 0.1, 0.7, 0.2, 0.1, 0.1, 0.95, 0.1, 0.1, 0.2, 0.1, 0.75, 0.1]
f.cells(560, AY - 14, ent, cw=16, ch=16, hot={2, 5, 9, 13, 17, 22})
f.text(560 + 24 * 17 + 8, AY - 2, "深 = 高熵；红框 = RAR 锚点", 10, "start", color=MUTED)
y = Y + H + 20

# ================= ⑤ 推理时计算 =================
Y = y
H = 540
y = f.section(Y, H, "⑤ 多想一会儿：并行采 N 条靠“挑得准”，树搜索靠 PRM 剪枝，按难度分配思考预算",
              "INF.9.1 · INF.9.2 · INF.9.3")
# 覆盖率曲线
f.text(60, y + 10, "单条做对概率 p = 0.3（示意）：N 条里至少对一条 = 1 − (1 − p)^{N}", 12, "start", "bold")
GX, GY, GW, GH = 90, y + 30, 300, 140
f.line(GX, GY + GH, GX + GW, GY + GH, "#8A94A6")
f.line(GX, GY, GX, GY + GH, "#8A94A6")
Ns = [1, 2, 4, 8, 16, 32]
gx = lambda n: GX + GW * math.log2(n) / 5
gy = lambda v: GY + GH - v * GH
cov = [(n, 1 - 0.7 ** n) for n in Ns]
f.path("M" + " L".join(f"{gx(n):.1f} {gy(v):.1f}" for n, v in cov), GREEN, 2)
for n, v in cov:
    f.dot(gx(n), gy(v), 3.5, GREEN, GREEN)
    f.text(gx(n), GY + GH + 14, f"{n}", 9.5, "middle", color=MUTED)
    if n in (1, 4, 16):
        f.text(gx(n) + 4, gy(v) - 8, f"{v:.3g}", 10, "start", "bold", GREEN)
f.text(GX + GW / 2, GY + GH + 30, "样本数 N（对数轴）：覆盖率近似对数线性涨", 10, "middle", color=MUTED)
f.text(GX - 6, gy(1) + 4, "1", 9.5, "end", color=MUTED)
f.text(GX + GW + 8, gy(0.997) + 4, "上限：挑不准就白采", 10.5, "start", "bold", RED)
# 投票归一化
VY = y + 226
f.text(60, VY, "多数投票先归一化答案", 12, "start", "bold")
ans = [("23.5", GREEN), ("23.5", GREEN), ("二十三点五", ORANGE), ("23.50", ORANGE), ("24", RED)]
for i, (a, col) in enumerate(ans):
    f.rect(60 + i * 72, VY + 12, 66, 24, "#FFFFFF", col, 1.2, 4)
    f.text(93 + i * 72, VY + 29, a, 10.5, "middle", "bold", col)
f.text(60, VY + 56, "不归一化：23.5 得 2 票、其它各 1 票；归一化后 23.5 得 4 票", 10.5, "start", "bold", DARK)
f.text(60, VY + 82, "有执行器（单测 / SQL）最划算：同样 1,600 token", 12, "start", "bold")
for i in range(4):
    f.rect(60, VY + 94 + i * 12, 100, 9, "#DFF3E4", GREEN, 0.8, 2)
f.text(168, VY + 120, "4 × 400 并行 + 执行器挑：准确率常更高，时延 ≈ 400", 10.5, "start", "bold", GREEN)
f.rect(60, VY + 148, 400, 9, "#E5E7EB", GRAYS, 0.8, 2)
f.text(60, VY + 172, "1 × 1,600 单条长思考：时延 ≈ 1,600", 10.5, "start", "bold", MUTED)
# PRM 树
TX = 560
f.line(TX - 20, y + 4, TX - 20, y + 480, "#D5D9E0", 1, dash=True)
f.text(TX, y + 10, "PRM 给每一步打分，beam = 2：每层只留分最高的 2 支", 12, "start", "bold")
levels = [[0.9], [0.8, 0.4, 0.7], [0.85, 0.3, 0.75, 0.6], [0.9, 0.5]]
pos = {}
par = {1: [0, 0, 0], 2: [0, 0, 2, 2], 3: [0, 2]}
keep = {0: {0}, 1: {0, 2}, 2: {0, 2}, 3: {0}}
for L, vals in enumerate(levels):
    n = len(vals)
    for i, v in enumerate(vals):
        px = TX + 30 + L * 130
        py = y + 60 + (i + 0.5) * 140 / n
        pos[(L, i)] = (px, py)
        if L:
            ppx, ppy = pos[(L - 1, par[L][i])]
            f.line(ppx + 18, ppy, px - 18, py, GREEN if i in keep[L] else "#E3B5B0", 1.3, dash=i not in keep[L])
for (L, i), (px, py) in pos.items():
    v = levels[L][i]
    kp = i in keep[L]
    f.rect(px - 18, py - 11, 36, 22, KIND["idx"][0] if kp else "#FDE2E1", GREEN if kp else RED, 1.2, 11)
    f.text(px, py + 4, f"{v}", 10, "middle", "bold", GREEN if kp else RED)
for L, nm in enumerate(["题目", "步骤 1", "步骤 2", "答案"]):
    f.text(TX + 30 + L * 130, y + 216, nm, 10, "middle", color=MUTED)
f.text(TX, y + 240, "步骤分来源：人工标注（PRM800K）或蒙特卡洛 rollout 自动标（Math-Shepherd）", 10.5, color=MUTED)
f.verdict(TX, y + 262, False, "搜索越强越会找到“PRM 打高分但实际错”的路径", 11)
f.text(TX, y + 284, "按难度分配：简单题顺序修订、难题并行 / 搜索 → 同算力胜过 14× 大模型", 10.5, "start", "bold", GREEN)
# 快慢路由
RY = y + 310
f.text(TX, RY, "快慢路由：线上约 75% 简单题、25% 难题（每题 token 为示意）", 12, "start", "bold")
EASY, HARD = 75, 25
plans = [("全开 /think", EASY * 800 + HARD * 3000, "难题对、简单题狂吐 800 token", RED),
         ("全关", EASY * 100 + HARD * 100, "便宜，但难题答错", RED),
         ("按难度路由", EASY * 100 + HARD * 3000, "接近全 think 的准确率", GREEN)]
mx = max(p[1] for p in plans)
for k, (nm, tok, note, col) in enumerate(plans):
    yy = RY + 16 + k * 28
    f.text(TX + 84, yy + 13, nm, 10.5, "end", "bold", col)
    f.rect(TX + 92, yy + 2, max(tok / mx * 220, 2), 16, col, "none", 0, 3)
    f.text(TX + 98 + tok / mx * 220, yy + 14, f"{tok / 1000:.1f}K token · {note}", 10, "start", "bold", col)
BX = TX
BYY = RY + 112
f.text(BX, BYY, "思考预算：别用 max_tokens 硬截", 11.5, "start", "bold")
f.rect(BX, BYY + 10, 220, 18, "#ECE6FA", PURPLE, 1, 3)
f.text(BX + 110, BYY + 23, "<think> … 预算内", 10, "middle", "bold", PURPLE)
f.rect(BX + 222, BYY + 10, 70, 18, "#FFF4C2", "#C9A227", 1, 3)
f.text(BX + 257, BYY + 23, "追加 Wait", 9.5, "middle", "bold", DARK)
f.rect(BX + 294, BYY + 10, 64, 18, "#DFF3E4", GREEN, 1, 3)
f.text(BX + 326, BYY + 23, "</think>", 9.5, "middle", "bold", GREEN)
f.rect(BX + 360, BYY + 10, 90, 18, "#DFF3E4", GREEN, 1.4, 3)
f.text(BX + 405, BYY + 23, "留给作答", 9.5, "middle", "bold", GREEN)
f.text(BX, BYY + 46, "budget forcing：不够就追加 Wait 延长，超了强制结束；训练期再配 Long2Short 压长度", 10, color=MUTED)
y = Y + H + 20

# ================= ⑥ 对比 =================
Y = y
rows = [
    ("INF.7.1", "长 CoT 用 Greedy（T = 0）", "T ≈ 0.6 + top_p 0.95 / min-p", "复读打满 max_tokens → 正常收尾", None),
    ("INF.7.2", "只在 prompt 里要求 JSON", "XGrammar 下推自动机掩码", "合法率 98% → 100%，每步 < 0.1 ms", (98, 100)),
    ("INF.8.3", "Medusa 多头并猜", "EAGLE-3 特征级 + 多层融合", "2.2–3.6× → 最高约 6.5×", (3.6, 6.5)),
    ("INF.8.2", "自回归草稿串行 k 步", "块扩散一步出整块", "草稿成本 k·c → 约 1·c（k = 5 示意）", (5, 1)),
    ("INF.8.6", "冻结草稿", "联合训练 + RAR", "EAL 4.42 → 4.23 vs 稳在 4.4–4.6", (4.23, 4.5)),
    ("INF.8.4", "外挂独立草稿模型", "MTP 原生草稿（DeepSeek-V3）", "部署极简，第 2 token 接受 85–90%，1.8×", None),
    ("INF.9.2", "ORM 只看最终答案", "PRM 步骤分 + 按难度分配", "同算力胜过 14× 大模型", None),
    ("INF.9.3", "max_tokens 硬截思考", "budget forcing + 预留作答", "不再丢答案，长度可控", None),
]
H = 70 + len(rows) * 38
y = f.section(Y, H, "⑥ 经典 vs 新做法：同一个请求，每换一样省多少 / 准多少", "INF.7.1–7.2 · INF.8.2–8.4 · INF.8.6 · INF.9.2–9.3")
f.text(240, y + 4, "经典做法", 11, "middle", "bold", MUTED)
f.text(540, y + 4, "新做法", 11, "middle", "bold", GREEN)
for k, (pid, old, new, lab, nums) in enumerate(rows):
    yy = y + 18 + k * 38
    f.text(60, yy + 18, pid, 10, "start", color=MUTED)
    f.rect(120, yy + 2, 240, 26, GRAYF, GRAYS, 1, 13)
    f.text(240, yy + 19, old, 11, "middle", "bold", MUTED)
    f.arrow(364, yy + 15, 404, yy + 15, GREEN, 1.4)
    f.rect(408, yy + 2, 264, 26, KIND["idx"][0], GREEN, 1.2, 13)
    f.text(540, yy + 19, new, 11, "middle", "bold", GREEN)
    if nums:
        a, b = nums
        m = max(a, b)
        f.rect(688, yy + 3, a / m * 90, 10, "#9AA3B2", "none", 0, 2)
        f.rect(688, yy + 15, b / m * 90, 10, GREEN, "none", 0, 2)
    f.verdict(790, yy + 20, True, lab, 11)
y = Y + H + 20

y = lineage_panel(f, y, FID, "⑦")
finish(f, y, FID, f"账本：min-p 阈值 0.05 × p_max · top-p 0.95 在高确定位置放进 {k_topp - 3} 个长尾（示意分布）· XGrammar 每步 < 0.1 ms、合法率 98% → 100% · "
       "投机低并发 2.5–3.5×、batch 128 可能负优化 · Medusa 2.2–3.6×、EAGLE-3 最高约 6.5×、DeepSeek-V3 MTP 1.8× · DSpark EAL 4.4–4.6（冻结 4.42 → 4.23）· "
       "覆盖率 1 − 0.7^N（p = 0.3 示意）· PRM 计算最优胜 14× 大模型 · 路由每题 token（100 / 800 / 3,000）为示意")

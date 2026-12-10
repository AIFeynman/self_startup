"""PO1 后训练流程与 SFT（PO.1–PO.3）。
数字来自 map.json；回本周期、梯度余弦、数据池 24 条样本的打分、token 概率、think / 指令权重为示意 / 假设值，图上标出；
1/p、DFT、CADFT 门控曲线、各选择法的入选结果、梯度累积权重用 Python / numpy 现算。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import INK, MUTED, color, finish, lineage_panel, start, wrap  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
f, y = start("PO1", "贯穿例子：一条「电商退货客服」业务线——线上 badcase → 选手段 → 造一条带工具调用的 SFT 样本 → 训一个 4B 小模型")
y = graph_panel(
    f, y, "PO1", "① 图谱：先选手段和交付，再造数据、定模板，最后决定 loss 怎么加权——每一步都在补上一步的坑",
    lanes=[("决策 · 选手段与交付", 0, 1), ("数据 · 合成 → 清洗 → 选择", 1, 2), ("格式 · 模板与 mask", 2, 3),
           ("目标 · loss 怎么加权", 3, 4)],
    pos={"PO.1.1": (0, 0), "PO.1.2": (0, 1), "PO.1.3": (0, 2), "PO.1.4": (0, 3), "PO.2.6": (1, 4),
         "PO.2.3": (1, 0), "PO.2.5": (1, 1), "PO.2.4": (1, 2), "PO.2.7": (1, 3),
         "PO.2.1": (2, 0), "PO.2.2": (2, 1), "PO.3.5": (2, 2), "PO.3.6": (2, 3), "PO.3.7": (2, 4),
         "PO.3.1": (3, 0), "PO.3.2": (3, 1), "PO.3.3": (3, 2), "PO.3.4": (3, 3)},
    edges=[("PO.1.1", "PO.1.2", "选完算回本", "use"), ("PO.1.3", "PO.1.4", "专家合一再交付", "use"),
           ("PO.1.4", "PO.2.6", "混训前测冲突", "use"), ("PO.1.1", "PO.2.3", "格式病才造数据", "use"),
           ("PO.2.3", "PO.2.5", "合成后先清洗", "use"), ("PO.2.5", "PO.2.4", "清完再挑", "use"),
           ("PO.2.4", "PO.2.7", "专项另配", "evo"),
           ("PO.2.1", "PO.2.2", "+思考与工具", "evo"), ("PO.2.2", "PO.3.5", "轨迹分段 mask", "use"),
           ("PO.3.5", "PO.3.6", "mask 后按 token 归一", "use"), ("PO.3.7", "PO.3.6", "长度方差更大", "cause"),
           ("PO.2.1", "PO.3.1", "mask 后算 NLL", "use"), ("PO.3.1", "PO.3.2", "抵消 1/p", "solve"),
           ("PO.3.2", "PO.3.3", "+样本门控", "evo"), ("PO.3.3", "PO.3.4", "数据端替代", "pair")],
    cols=4, rows=5, row_gap=60, ids="PO.1–PO.3 · 18 个知识点")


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


# ================= ② 归因与成本 =================
H2 = 440
y0 = y
c = f.section(y, H2, "② 先把 badcase 归因到病种，再按成本阶梯选最便宜的手段：提示/RAG 能解的不进训练", "PO.1.1 · PO.1.2")
H(60, c + 8, "退货客服的 6 条线上 badcase → 病种 → 手段（判断顺序从上往下）")
TIER = {0: ("#DFF3E4", GREEN), 1: ("#DCEBFA", BLUE), 2: ("#ECE6FA", PURPLE), 3: ("#FDEBD3", ORANGE), 4: ("#FDE2E1", RED)}
routes = [("“JSON 少一个字段”", "提示能解？", "JSON mode / 约束解码", 0, ""),
          ("“不知道 11 月新退货政策”", "知识缺失", "RAG / CPT", 0, "✗ 50 条 QA 硬 SFT → 自信地编"),
          ("“回复不按工单格式”", "格式 / 分布", "SFT（LoRA 起步）", 1, ""),
          ("“语气太生硬”", "风格偏好", "SimPO / KTO", 2, ""),
          ("“多订单部分退款算错”", "多步逻辑可验证", "RFT / RLVR", 4, "✗ 静态 SFT 灌题 → 背答案"),
          ("“32B 好用但太贵”", "大 → 小下放", "OPD 在线蒸馏", 3, "")]
for k, (bad, kind_, fix, tier, warn) in enumerate(routes):
    yy = c + 24 + k * 40
    N(60, yy + 17, bad, INK, 11)
    f.arrow(222, yy + 13, 246, yy + 13, GRAY, 1.2)
    x2 = f.pill(250, yy + 1, kind_, "#4B5563", 10.5)
    f.arrow(x2 + 4, yy + 13, 392, yy + 13, GRAY, 1.2)
    fill, st = TIER[tier]
    w = text_width(fix, 11) + 18
    f.rect(396, yy, w, 24, fill, st, 1.3, 12)
    N(396 + w / 2, yy + 16, fix, st, 11, "middle", "bold")
    if warn:
        N(396 + w + 10, yy + 16, warn, RED, 10.5, weight="bold")
N(60, c + 272, "另两类：过度拒答 → 修对齐数据；工具 / 检索出错 → 先修工具，不进训练", MUTED, 10.5)
f.chain(60, c + 290, ["零训练?", "SFT?", "偏好?", "可验证能力 → RL"], "#4B5563", 18, 10.5)
N(60, c + 344, "颜色 = 成本档：绿 零训练 · 蓝 SFT · 紫 偏好 · 橙 蒸馏 · 红 在线 RL", MUTED, 10.5)

RX = 690
vsep(RX - 24, c + 4, y0 + H2 - 16)
H(RX, c + 8, "成本阶梯（相对高低，示意）")
steps = [("提示/RAG", "零训练", GREEN), ("LoRA SFT", "单卡小时级", BLUE), ("全参 SFT", "", BLUE), ("偏好优化", "+参考模型前向", PURPLE),
         ("OPD", "+教师前向", ORANGE), ("在线 RL", "rollout 占大头", RED)]
for k, (nm, sub, col) in enumerate(steps):
    hh = 14 + k * 16
    bx = RX + k * 76
    f.rect(bx, c + 120 - hh, 68, hh, col, "none", 0, 3, op=0.85)
    N(bx + 34, c + 136, nm, INK, 10.5, "middle", "bold")
    if sub:
        N(bx + 34, c + 150 + (k % 2) * 13, sub, col, 9.5, "middle")
H(RX, c + 196, "训不训看回本：T = C_{train} ÷ [Q·(c_{big} − c_{small})]")
N(RX, c + 216, "32B → 4B 下放；假设训练 2 万元、每次调用省 0.002 元", MUTED, 10.5)
for k, (q, lab) in enumerate([(1e4, "日调用 1 万"), (1e5, "10 万"), (1e6, "100 万")]):
    days = 20000 / (q * 0.002)
    yy = c + 232 + k * 28
    N(RX + 76, yy + 14, lab, INK, 10.5, "end")
    w = 40 + 90 * math.log10(days)
    col = RED if days > 365 else (ORANGE if days > 60 else GREEN)
    f.rect(RX + 84, yy, w, 18, col, "none", 0, 3)
    N(RX + 90 + w, yy + 14, f"{days:,.0f} 天回本", col, 11, weight="bold")
N(RX, c + 330, "条长按对数；调用量越大，小模型越快打平训练投入（假设值）", MUTED, 10)
y = y0 + H2 + 20

# ================= ③ 流水线四代同表 =================
BY3 = 412
H3 = BY3 + 296
y0 = y
c = f.section(y, H3, "③ 流水线四代同表：奖励从人标 RM 换成可验证规则，单模型 RL 换成 28 个专家并行再蒸馏合一",
              "PO.1.3 · PO.1.4 · PO.2.6")
CP = color("PO.1")
gens = [("2022 InstructGPT", "三段式"), ("2023–24 Llama 2/3", "迭代式"), ("2024 Tulu 3", "RM → 可验证奖励"),
        ("2026 MiniMax-M4", "专家并行 + 蒸馏合一")]
TX0, CWD = 196, 238
gx = [TX0 + k * CWD for k in range(5)]
ROWS3 = [("代际", 0), ("阶段", 46), ("数据从哪来", 96), ("奖励信号", 168), ("跑几轮", 226), ("改了前者的弱点", 284),
         ("效果", 340)]
for nm, dy in ROWS3:
    N(TX0 - 14, c + dy + 18, nm, INK, 11, "end", "bold")
    if dy:
        f.line(60, c + dy - 4, gx[-1], c + dy - 4, "#EEF0F3", 0.8)
for k, (nm, sub) in enumerate(gens):
    x0, w = gx[k], CWD
    pts_ = [(x0 + 2, c), (x0 + w - 14, c), (x0 + w - 2, c + 18), (x0 + w - 14, c + 36), (x0 + 2, c + 36), (x0 + 14, c + 18)]
    f.out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts_)}" fill="{CP}" fill-opacity="{0.12 + 0.1 * k}" stroke="{CP}"/>')
    H(x0 + 20, c + 16, nm, INK, 11.5)
    N(x0 + 20, c + 30, sub, CP, 10, weight="bold")
    if k:
        f.line(x0, c + 40, x0, c + 380, "#D5DAE1", 1, dash=True)


def stage_chain(x, yy, items):
    for j, (s, kind) in enumerate(items):
        w = text_width(s, 10.5) + 14
        cell(x, yy, w, 24, s, kind, INK, 10.5)
        if j < len(items) - 1:
            f.arrow(x + w + 1, yy + 12, x + w + 15, yy + 12, GRAY, 1.1)
        x += w + 16
    return x


# 阶段
ry = c + 50
stage_chain(gx[0] + 12, ry, [("SFT", "ffn"), ("RM", "attn"), ("PPO-ptx", "emb")])
xe = stage_chain(gx[1] + 12, ry, [("拒绝采样 SFT", "ffn"), ("DPO / PPO", "emb")])
f.curve(xe - 30, ry + 26, gx[1] + 60, ry + 26, bend=-10, color=CP, sw=1.2)
N(xe + 2, ry + 17, "↺", CP, 14, weight="bold")
stage_chain(gx[2] + 12, ry, [("SFT", "ffn"), ("DPO", "purple"), ("RLVR", "idx")])
stage_chain(gx[3] + 12, ry, [("共享 SFT", "ffn"), ("28×RL", "idx"), ("MOPD", "emb")])
# 数据
ry = c + 100
for j, (n, lab, col) in enumerate([(13, "SFT 13k", BLUE), (33, "RM 33k 对", ORANGE), (31, "PPO 31k", RED)]):
    hb = n * 0.9
    f.rect(gx[0] + 16 + j * 70, ry + 46 - hb, 40, hb, col, "none", 0, 2, op=0.75)
    N(gx[0] + 36 + j * 70, ry + 60, lab, col, 9.5, "middle", "bold")
N(gx[0] + 16, ry + 6, "人写 prompt / 人标排序", MUTED, 9.5)
for j in range(6):
    ok = j == 2
    f.dot(gx[1] + 26 + j * 22, ry + 26, 6, GREEN if ok else "#E5E7EB", GREEN if ok else GRAY)
f.arrow(gx[1] + 160, ry + 26, gx[1] + 186, ry + 26, GREEN, 1.2)
f.dot(gx[1] + 196, ry + 26, 6, GREEN, GREEN)
N(gx[1] + 16, ry + 52, "最新模型采 k 条，留 RM 最高分", MUTED, 9.5)
for j in range(4):
    f.dot(gx[2] + 30 + j * 46, ry + 16, 5.5, GREEN, GREEN)
    f.dot(gx[2] + 30 + j * 46, ry + 36, 5.5, "#FDE2E1", RED)
    f.line(gx[2] + 30 + j * 46, ry + 22, gx[2] + 30 + j * 46, ry + 30, GRAY, 0.8)
N(gx[2] + 186, ry + 20, "胜", GREEN, 9.5, weight="bold")
N(gx[2] + 186, ry + 40, "负", RED, 9.5, weight="bold")
N(gx[2] + 16, ry + 58, "on-policy 偏好对 + 带答案的题", MUTED, 9.5)
dom = [BLUE] * 9 + [ORANGE] * 6 + [PURPLE] * 13
for i in range(28):
    r_, cc = divmod(i, 14)
    f.rect(gx[3] + 16 + cc * 14, ry + 8 + r_ * 18, 11, 14, dom[i], "none", 0, 2, op=0.8)
N(gx[3] + 16, ry + 58, "28 条赛道：蓝 Coding 9 · 橙 Agent 6 · 紫 13", MUTED, 9.5)
# 奖励
ry = c + 172
for j, hgt in enumerate([30, 22, 14, 8]):
    f.rect(gx[0] + 16 + j * 16, ry + 34 - hgt, 12, hgt, ORANGE, "none", 0, 2, op=0.8)
f.arrow(gx[0] + 84, ry + 20, gx[0] + 110, ry + 20, ORANGE, 1.2)
cell(gx[0] + 114, ry + 8, 50, 24, "RM", "attn", INK, 10.5)
N(gx[0] + 16, ry + 50, "人排 4 个回答 → 训打分模型", MUTED, 9.5)
cell(gx[1] + 16, ry + 8, 112, 24, "RM（每轮重训）", "attn", INK, 10.5)
N(gx[1] + 16, ry + 50, "同一 RM 久了会被钻空子", RED, 9.5, weight="bold")
cell(gx[2] + 16, ry + 8, 150, 24, "✓ 答案比对 / 单测", "idx", GREEN, 10.5)
N(gx[2] + 16, ry + 50, "规则判分，钻不了空子", GREEN, 9.5, weight="bold")
cell(gx[3] + 16, ry + 8, 96, 24, "各领域验证器", "idx", GREEN, 10)
f.arrow(gx[3] + 114, ry + 20, gx[3] + 128, ry + 20, GRAY, 1.1)
cell(gx[3] + 130, ry + 8, 96, 24, "专家 logits", "emb", INK, 10)
N(gx[3] + 16, ry + 50, "RL 用验证器，合一用逐 token 教师", MUTED, 9.5)
# 跑几轮
ry = c + 238
f.dot(gx[0] + 30, ry + 12, 8, CP, CP)
N(gx[0] + 46, ry + 16, "1 遍", INK, 10.5, weight="bold")
for j in range(5):
    f.dot(gx[1] + 30 + j * 30, ry + 12, 8, CP, CP)
    if j < 4:
        f.arrow(gx[1] + 39 + j * 30, ry + 12, gx[1] + 51 + j * 30, ry + 12, CP, 1)
N(gx[1] + 180, ry + 16, "多轮（示意）", INK, 10.5, weight="bold")
f.dot(gx[2] + 30, ry + 12, 8, CP, CP)
N(gx[2] + 46, ry + 16, "1 遍，RLVR 收尾", INK, 10.5, weight="bold")
for j in range(7):
    f.line(gx[3] + 16, ry + j * 4, gx[3] + 130, ry + j * 4, dom[j * 4], 1.6)
    f.line(gx[3] + 130, ry + j * 4, gx[3] + 160, ry + 12, dom[j * 4], 1)
f.dot(gx[3] + 166, ry + 12, 7, GREEN, GREEN)
N(gx[3] + 180, ry + 16, "28 → 1", INK, 10.5, weight="bold")
# 弱点
wk = ["起点：SFT 只会模仿 → 人类偏好再拉一把；混预训练梯度降对齐税", "一次性数据会过时 → 每轮用最新模型重新采样",
      "RM 会被钻空子 → 能验证的任务换成规则奖励", "多领域一锅 RL 互相干扰 → 各训各的，再 MOPD 合一"]
for k, s in enumerate(wk):
    for j, ln in enumerate(wrap(s, 10, CWD - 28, 2)):
        N(gx[k] + 14, c + 298 + j * 14, ln, RED if k else MUTED, 10)
eff = ["1.3B 人评胜 175B GPT-3", "持续纠偏，闭源大厂标准做法", "推理靠 RL 显著提升，全开源可复现", "RL 总算力 = 预训练的 21%，基准仍在涨"]
for k, s in enumerate(eff):
    for j, ln in enumerate(wrap(s, 10.5, CWD - 28, 2)):
        N(gx[k] + 14, c + 356 + j * 14, ln, GREEN, 10.5, weight="bold")

by = c + BY3
hsep(by - 12)
H(60, by + 8, "多业务混训前先算梯度余弦（示意值）")
biz = ["退货", "物流", "营销", "通用"]
cos = [[1, 0.42, -0.31, 0.18], [0.42, 1, -0.05, 0.22], [-0.31, -0.05, 1, 0.10], [0.18, 0.22, 0.10, 1]]
GX, GY, GS = 120, by + 40, 44
for i in range(4):
    N(GX - 8, GY + i * GS + 27, biz[i], INK, 11, "end", "bold")
    N(GX + i * GS + GS / 2, GY - 6, biz[i], INK, 11, "middle", "bold")
    for j in range(4):
        v = cos[i][j]
        col = (62, 154, 92) if v >= 0 else (217, 45, 32)
        f.rect(GX + j * GS, GY + i * GS, GS - 2, GS - 2, f"rgba{(*col, round(min(1, abs(v)) * 0.75 + 0.08, 2))}",
               RED if v < 0 else "#C3C9D3", 1.6 if v < -0.2 else 0.6, 3)
        N(GX + j * GS + GS / 2 - 1, GY + i * GS + 26, f"{v:+.2f}" if i != j else "1", "#FFFFFF" if abs(v) > 0.6 else INK, 10, "middle", "bold")
cx_ = GX + 4 * GS + 20
N(cx_, GY + 20, "退货 × 营销 = −0.31：梯度反向，互相拖后腿", RED, 11, weight="bold")
f.chain(cx_, GY + 34, ["负余弦", "模式标签隔离", "或拆专家 → MOPD / 融合"], RED, 16, 10.5)
f.chain(cx_, GY + 74, ["正余弦", "混训 + 通用 Replay 7:3 / 8:2"], GREEN, 16, 10.5)
N(cx_, GY + 124, "训前 5 秒出矩阵；M4 直接 28 专家并行，彻底避开冲突", MUTED, 10.5)

DX = 760
vsep(DX - 22, by - 4, y0 + H3 - 16)
H(DX, by + 8, "交付：一份底座 + 每业务一个 LoRA，同批服务")
f.grid(DX, by + 26, 90, 90, "gray", 4, 4)
N(DX + 45, by + 76, "底座", INK, 12, "middle", "bold")
for k, (nm, col) in enumerate([("退货", BLUE), ("物流", GREEN), ("营销", ORANGE), ("…", GRAY)]):
    ax = DX + 120 + k * 50
    f.rect(ax, by + 36, 10, 52, col, "none", 0, 2, op=0.8)
    f.rect(ax + 14, by + 56, 26, 8, col, "none", 0, 2, op=0.8)
    N(ax + 20, by + 104, nm, col, 10, "middle", "bold")
    f.line(DX + 92, by + 70, ax, by + 62, "#C3C9D3", 0.6)
N(DX, by + 136, "单卡上千 adapter（S-LoRA / vLLM multi-LoRA）", MUTED, 10.5)
f.chain(DX, by + 150, ["底座版本", "数据哈希", "配置", "合并 YAML", "评测"], "#4B5563", 10, 10)
N(DX, by + 200, "上线三道门禁：业务集 + 通用护栏集 + 安全集", INK, 10.5, weight="bold")
f.verdict(DX, by + 222, False, "加了新 special token：先对齐 embed / lm_head", 10.5)
y = y0 + H3 + 20

# ================= ④ 一条样本：5 种 mask 同一条 token 流 =================
LY4 = 296
H4 = LY4 + 56 + 236
y0 = y
c = f.section(y, H4, "④ 同一条 64 token 的工具轨迹，5 种 mask 只差在“哪段算 loss、算多重”：错一段就学会伪造工具返回",
              "PO.2.1 · PO.2.2 · PO.3.5")
segs = [("system", 12, "gray"), ("user：能退货吗？", 9, "attn"), ("<think> 查日期", 8, "purple"),
        ("<tool_call>", 10, "idx"), ("<tool_response> 签收5天", 14, "ffn"), ("亲，签收 5 天，可以退", 11, "emb")]
SX, SC = 236, 11
H(60, c + 8, "a. token 流（宽度 ∝ token 数）；下面每行柱高 = 该段每个 token 的 loss 权重 w")
x = SX
seg_x = []
for nm, n, kind in segs:
    w = n * SC
    fill, st = KIND[kind]
    f.rect(x, c + 22, w - 2, 26, fill, st, 1.2, 4)
    N(x + (w - 2) / 2, c + 39, nm, st, 9.5 if len(nm) > 12 else 10, "middle", "bold")
    seg_x.append((x, w))
    x += w
X_END = x
strategies = [("全序列都算", "预训练式", [1, 1, 1, 1, 1, 1], False, "学会复述 user、伪造工具返回"),
              ("assistant-only", "2022 起点", [0, 0, 1, 1, 0, 1], True, "SFT 默认做法"),
              ("Instruction modelling", "2024 反思", [0, 0.3, 1, 1, 0, 1], True, "输出短、数据少时泛化更好"),
              ("分段加权", "2025 改进", [0, 0, 0.5, 1, 0, 1], True, "推理不主导梯度"),
              ("tool_response 也算", "常见 bug", [0, 0, 1, 1, 1, 1], False, "自己编 {签收 5 天}")]
RH, RY0 = 36, c + 62
for k, (nm, tag, ws, ok, note) in enumerate(strategies):
    yy = RY0 + k * RH
    H(SX - 12, yy + 14, nm, INK if ok else RED, 11, "end")
    N(SX - 12, yy + 28, tag, MUTED, 9.5, "end")
    f.line(SX, yy + RH - 4, X_END, yy + RH - 4, "#C3C9D3", 0.8)
    for (sx_, w), wt, (_, n, kind) in zip(seg_x, ws, segs):
        if wt:
            hh = (RH - 10) * wt
            bad = (not ok) and (kind in ("ffn", "attn", "gray"))
            f.rect(sx_, yy + RH - 4 - hh, w - 2, hh, RED if bad else KIND[kind][1], "none", 0, 2, op=0.75)
            if wt < 1:
                N(sx_ + (w - 2) / 2, yy + RH - 8 - hh, f"×{wt:g}", KIND[kind][1], 9.5, "middle", "bold")
    tot = sum(wt * n for wt, (_, n, _) in zip(ws, segs))
    N(X_END + 10, yy + 14, f"Σw = {tot:g}", INK, 10.5, weight="bold")
    f.verdict(X_END + 10, yy + 29, ok, note, 9.5)
N(SX, RY0 + 5 * RH + 14, "L = −Σ m_{t}·w_{s(t)}·log p(y_{t}) ÷ Σ m_{t}w_{s(t)}", INK, 10.5, weight="bold")
N(SX + 330, RY0 + 5 * RH + 14, "指令 ×0.3、think ×0.5 为示意值；红柱 = 不该学的段被学了", MUTED, 10.5)

ly = c + LY4
hsep(ly - 12)
H(60, ly + 8, "b. 最常见的 3 个坑")
f.verdict(60, ly + 34, False, "模板改了 <|im_start|>assistant\\n，mask 查找没改 → 全变 −100 → loss nan / 0", 11)
f.verdict(60, ly + 58, False, "tool_response 计了 loss → 模型学会自己伪造工具返回", 11)
f.verdict(60, ly + 82, False, "训练和推理模板差一个换行 → 推理时是分布外前缀", 11)
H(60, ly + 118, "padding：训练右填，生成 / rollout 左填", INK, 11.5)
for k, (nm, left) in enumerate([("训练", False), ("生成", True)]):
    yy = ly + 132 + k * 26
    N(96, yy + 13, nm, INK, 10.5, "end")
    for r_, n in enumerate([6, 4]):
        for t in range(8):
            real = (t < n) if not left else (t >= 8 - n)
            f.rect(104 + t * 13 + r_ * 116, yy, 11, 16, BLUE if real else "#FFFFFF", "#C3C9D3", 0.6, 2, op=0.7 if real else 1)
    N(340, yy + 13, "首 token 对齐在右边，下一个 token 才接得上" if left else "pad 在右，loss mask 掉", MUTED, 10)

RX = 640
vsep(RX - 22, ly - 4, y0 + H4 - 16)
H(RX, ly + 8, "同一模型两种开关：/think 与 /no_think")
for k, (sw, think) in enumerate([("/think", True), ("/no_think", False)]):
    yy = ly + 24 + k * 36
    cell(RX, yy, 80, 24, sw, "gray", INK, 10.5)
    f.arrow(RX + 82, yy + 12, RX + 108, yy + 12, GRAY, 1.2)
    if think:
        cell(RX + 112, yy, 150, 24, "<think> 查签收日 …", "purple", INK, 10.5)
        cell(RX + 266, yy, 110, 24, "回答", "emb", INK, 10.5)
    else:
        cell(RX + 112, yy, 110, 24, "<think></think>", "gray", MUTED, 9.5)
        cell(RX + 226, yy, 110, 24, "回答", "emb", INK, 10.5)
N(RX, ly + 104, "思考 / 非思考数据按比例混训 → 简单题不过度思考（Qwen3 enable_thinking）", MUTED, 10.5)
H(RX, ly + 140, "多轮工具轨迹：只训 tool_call → 回答闭环", INK, 11.5)
f.chain(RX, ly + 152, ["tool_call", "tool_response（mask）", "回答"], GREEN, 16, 10.5)
N(RX, ly + 200, "MiniMind 约 10 个模拟工具学格式；工业界上千种 API schema + Agentic RL", MUTED, 10.5)
N(RX, ly + 220, "LIMA：2,000 条就能教会对话格式；代码/推理/工具/多语言仍要百万级", MUTED, 10.5)
y = y0 + H4 + 20

# ================= ⑤ 数据：合成 → 清洗 → 选择 =================
SY5 = 742
H5 = SY5 + 56 + 196
y0 = y
c = f.section(y, H5, "⑤ 数据：合成法改的是“从哪来”，选择法改的是“按谁打分”——同一个池子，五种打分挑出五种子集",
              "PO.2.3 · PO.2.4 · PO.2.5 · PO.2.7")
H(60, c + 8, "a. 合成：同一个种子“能退货吗？”，五种方法各产出什么（例句示意）")
syn = [("Self-Instruct", "2022 起点", "175 条种子", "强模型仿写新指令，ROUGE-L < 0.7 去重", "52k 指令", "Alpaca 用它训 LLaMA-7B", BLUE),
       ("Evol-Instruct", "2023 改进", "能退货吗？", "深度进化：加约束 / 加推理 / 具体化", "两单 7 天内部分退款各退多少？", "复杂度逐轮升（WizardLM）", ORANGE),
       ("Orca", "2023 改进", "能退货吗？", "系统提示要求逐步解释", "先查签收日 → 比 7 天 → 可退", "小模型学过程，推理明显提升", PURPLE),
       ("指令回译", "2023 扩展", "真实客服回复", "反推“它在回答什么指令”", "（指令，真实回复）对", "来源贴近真实，多轮覆盖更广", DARK),
       ("Magpie", "2024 扩展", "只给 user 模板前缀", "对齐模型自己补全出指令再回答", "签收了没收到怎么办？", "多样性不再依赖人工种子", GREEN)]
for k, (nm, tag, inp, op, out, eff, col) in enumerate(syn):
    yy = c + 24 + k * 30
    H(150, yy + 15, nm, col, 11, "end")
    N(156, yy + 15, tag, MUTED, 9.5)
    cell(212, yy, 124, 22, inp, "gray", INK, 10)
    f.arrow(338, yy + 11, 358, yy + 11, col, 1.2)
    N(362, yy + 15, op, col, 10, weight="bold")
    f.arrow(588, yy + 11, 606, yy + 11, col, 1.2)
    cell(608, yy, 200, 22, out, "emb", INK, 10)
    N(820, yy + 15, "→ " + eff, GREEN, 10.5, weight="bold")
f.verdict(60, c + 192, False, "异构蒸馏坑：GPT/Claude 长 CoT 直接灌 4B → 掉点；先同源改写 / RFT，或用 CADFT 降权（见 ⑥）", 10.5)

# b. 清洗
hsep(c + 212)
H(60, c + 232, "b. 清洗顺序：先确定性规则，再去重，最后才用模型打分（高度 = 剩余样本，示意）")
fun = [("格式校验", 1.0, GRAY), ("MinHash 去重 J 0.7–0.8", 0.82, BLUE), ("语义去重 SemDeDup", 0.68, PURPLE),
       ("IFD / 质量打分", 0.5, ORANGE), ("k-means 按簇均匀采样", 0.34, GREEN)]
fx = 60
for k, (nm, w, col) in enumerate(fun):
    bw = 196
    hh = 56 * w
    f.rect(fx, c + 312 - hh, bw - 26, hh, col, "none", 0, 4, op=0.22)
    f.rect(fx, c + 312 - hh, bw - 26, hh, "none", col, 1.2, 4)
    N(fx + (bw - 26) / 2, c + 330, nm, col, 9.5 if len(nm) > 12 else 10.5, "middle", "bold")
    N(fx + (bw - 26) / 2, c + 312 - hh / 2 + 4, f"剩 {w * 100:.0f}%", col, 10.5, "middle", "bold")
    if k < 4:
        f.arrow(fx + bw - 24, c + 296, fx + bw - 4, c + 296, GRAY, 1.2)
    fx += bw
X1 = 60 + 5 * 196 - 26
N(60, c + 350, "1% 脏数据就是毒药：", RED, 10.5, weight="bold")
for i in range(100):
    f.rect(170 + i * 3, c + 340, 2.4, 13, RED if i == 47 else "#BBD7F3", "none", 0, 0)
N(480, c + 350, "混 1% 截断 JSON → 模型学会“半路停机”；格式校验必须在最前（2025 规则校验前置）", RED, 10.5)

# c. 选择：同一个 24 条池子
hsep(c + 372)
H(60, c + 392, "c. 选择：同一个 24 条池子（4 个任务簇 × 6 条，打分为示意），六种选法各挑哪几条")
clus = [0] * 6 + [1] * 6 + [2] * 6 + [3] * 6
CCOL = [BLUE, GREEN, ORANGE, GRAY]
CNM = ["退货（目标任务）", "物流", "营销", "闲聊"]
q = np.array([4.0, 3.5, 4.2, 3.0, 4.6, 3.8, 4.1, 3.2, 4.7, 2.5, 3.9, 4.0, 4.8, 3.6, 4.5, 2.8, 4.3, 3.4, 4.9, 4.8, 4.7, 4.6, 4.9, 2.0])
ifd = np.array([0.85, 0.9, 0.7, 1.3, 0.65, 0.95, 0.6, 0.8, 0.5, 1.2, 0.75, 0.3, 0.4, 0.7, 0.55, 1.4, 0.85, 0.2, 0.15, 0.2, 0.1, 0.25, 0.3, 0.35])
gcos = np.array([0.8, 0.7, 0.75, 0.6, 0.85, 0.5, 0.4, 0.35, 0.3, 0.2, 0.45, 0.25, -0.1, 0.0, 0.05, -0.2, -0.05, 0.1, 0.0, 0.05, -0.05, 0.0, 0.1, -0.1])
NS = len(q)
sel_all = set(range(NS))
sel_lima = {4, 8, 16, 21}
sel_gas = {i for i in range(NS) if q[i] >= 4.5}
sel_ifd = {i for i in range(NS) if 0.6 <= ifd[i] <= 1.0}
deita, cnt = set(), [0] * 4
for i in sorted(range(NS), key=lambda i: -(q[i] * min(ifd[i], 1.0) if ifd[i] <= 1 else 0)):
    if ifd[i] <= 1 and cnt[clus[i]] < 2 and len(deita) < 6:
        deita.add(i)
        cnt[clus[i]] += 1
sel_less = set(np.argsort(-gcos)[:4].tolist())
PX0, PCW = 236, 26
ty = c + 418
for i in range(NS):
    xx = PX0 + i * PCW
    f.rect(xx, ty, PCW - 4, 10, CCOL[clus[i]], "none", 0, 2, op=0.85)
    f.rect(xx, ty + 44 - 30 * (q[i] - 1) / 4, PCW - 4, 30 * (q[i] - 1) / 4, ORANGE, "none", 0, 1, op=0.6)
    hi = 26 * min(ifd[i], 1.5) / 1.5
    f.rect(xx, ty + 80 - hi, PCW - 4, hi, RED if ifd[i] > 1 else PURPLE, "none", 0, 1, op=0.6)
    hc = 13 * abs(gcos[i])
    f.rect(xx, ty + 102 - (hc if gcos[i] > 0 else 0), PCW - 4, max(hc, 0.6), BLUE if gcos[i] > 0 else GRAY, "none", 0, 1, op=0.7)
for k, nm in enumerate(CNM):
    N(PX0 + (k * 6 + 3) * PCW - 2, ty - 4, nm, CCOL[k], 9.5, "middle", "bold")
for lab, yy_, col in [("任务簇", ty + 9, INK), ("质量分 1–5", ty + 40, ORANGE), ("IFD（红 > 1）", ty + 76, PURPLE),
                      ("梯度余弦→目标", ty + 102, BLUE)]:
    N(PX0 - 10, yy_, lab, col, 10, "end", "bold")
f.line(PX0, ty + 102, PX0 + NS * PCW, ty + 102, "#C3C9D3", 0.6)
methods = [("全量（Alpaca）", "", sel_all, "52k 基线", GRAY),
           ("LIMA 人工精选", "2023", sel_lima, "1,000 条让 65B 接近商用", GREEN),
           ("AlpaGasus：LLM 打分", "2023", sel_gas, "52k → 9k 反超全量", ORANGE),
           ("IFD 甜点区 0.6–1.0", "2024", sel_ifd, "无需外部模型，剔 IFD > 1 噪声", PURPLE),
           ("Deita：质量×复杂度+多样性", "2024", deita, "6k 达大规模数据效果", DARK),
           ("LESS：梯度影响力", "2024", sel_less, "5% 数据超过全量", BLUE)]
my0 = ty + 122
for k, (nm, yr, sel, eff, col) in enumerate(methods):
    yy = my0 + k * 24
    N(PX0 - 10, yy + 13, (yr + " " if yr else "") + nm, col, 10.5, "end", "bold")
    f.rect(PX0 - 4, yy, NS * PCW + 4, 20, "#F7F8FA" if k % 2 else "#FFFFFF", "none", 0, 3)
    for i in range(NS):
        xx = PX0 + i * PCW + (PCW - 4) / 2
        if i in sel:
            f.dot(xx, yy + 10, 6, CCOL[clus[i]], INK, 0.8)
        else:
            f.dot(xx, yy + 10, 2, "#D5DAE1", "#D5DAE1", 0.5)
    cc = [sum(1 for i in sel if clus[i] == j) for j in range(4)]
    N(PX0 + NS * PCW + 10, yy + 14, f"{len(sel)} 条 · 簇 {'/'.join(map(str, cc))}", INK, 10, weight="bold")
    N(1140, yy + 14, eff, GREEN, 10, "end", "bold")
N(60, my0 + 6 * 24 + 14, "本质差异 = 按谁打分：人 / 外部 LLM / 学生自己的 PPL 比值 / 质量×复杂度再去近邻 / 目标任务梯度", INK, 10.5, weight="bold")
N(780, my0 + 6 * 24 + 14, f"本例 AlpaGasus 的 {len(sel_gas)} 条里 {sum(1 for i in sel_gas if clus[i] == 3)} 条是闲聊：高分 ≠ 有用", RED, 10.5, weight="bold")
N(60, my0 + 6 * 24 + 32, "IFD = PPL(回答|指令) ÷ PPL(回答)：接近 1 = 指令帮不上忙、样本难；> 1 = 指令与回答不匹配", MUTED, 10.5)
N(780, my0 + 6 * 24 + 32, "簇计数顺序：退货 / 物流 / 营销 / 闲聊", MUTED, 10.5)

sy = c + SY5
hsep(sy - 12)
H(60, sy + 8, "d. 业务专项 SFT 的固定配置（PO.2.7）")
specs = [("长上下文", ["ABF / YaRN", "短→长渐进", "混 30%+ 短样本", "测 RULER / NIAH"], BLUE),
         ("MoE 小数据", ["< 20k：冻结 Router", "> 100k：解冻 + aux 0.01 + z 1e-3", "LoRA 排除 gate"], ORANGE),
         ("RAG 拒答", ["15–25% 同文档可答/不可答成对", "加良性敏感词正样本防误拒"], PURPLE),
         ("退火", ["Stage 1 广度混训", "Stage 2 黄金集 cooldown 10–20%"], GREEN)]
for k, (nm, items, col) in enumerate(specs):
    yy = sy + 22 + k * 36
    H(140, yy + 17, nm, col, 11.5, "end")
    if nm in ("MoE 小数据", "RAG 拒答"):
        px = 150
        for it in items:
            px = f.pill(px, yy + 2, it, col, 10.5) + 12
    else:
        f.chain(150, yy + 2, items, col, 16, 10.5)
N(60, sy + 180, "长上下文小实验：1K token 就能看到 Linear PI 伤高频；评估别只看 PPL", MUTED, 10.5)
y = y0 + H5 + 20

# ================= ⑥ 目标函数 =================
H6 = 676
y0 = y
c = f.section(y, H6, "⑥ 目标函数：SFT 给小概率词 1/p 倍梯度，DFT 压平成 1，CADFT 再按整条样本降权",
              "PO.3.1 · PO.3.2 · PO.3.3 · PO.3.4")
toks = ["亲～", "签收", "5", "天", "可以", "退"]
ps = [0.002, 0.62, 0.30, 0.95, 0.05, 0.90]
H(60, c + 8, "a. 同一个回答的 6 个 token（p 为示意），四种目标给 ∇p_{t} 乘多大的权重")
PX0, PX1, PY0, PY1 = 120, 600, c + 40, c + 250
xp = lambda p: PX0 + (math.log10(p) + 3) / 3 * (PX1 - PX0)  # noqa: E731
yw = lambda w: PY1 - (math.log10(w) + 1) / 4 * (PY1 - PY0)  # noqa: E731
for w in [0.1, 1, 10, 100, 1000]:
    f.line(PX0, yw(w), PX1, yw(w), "#EEF0F3", 0.8)
    N(PX0 - 6, yw(w) + 4, f"{w:g}", MUTED, 9.5, "end")
for p in [0.001, 0.01, 0.1, 1]:
    f.line(xp(p), PY1, xp(p), PY1 + 4, GRAY)
    N(xp(p), PY1 + 16, f"{p:g}", MUTED, 9.5, "middle")
f.line(PX0, PY0, PX0, PY1, GRAY)
f.line(PX0, PY1, PX1, PY1, GRAY)
N(PX0 - 6, PY0 - 10, "权重（对数）", MUTED, 9.5, "end")
N(PX1, PY1 + 30, "token 概率 p_{t}（对数）", MUTED, 9.5, "end")
grid_p = np.logspace(-3, 0, 60)
poly([(xp(p), yw(1 / p)) for p in grid_p], RED, 2.2)
poly([(xp(p), yw(1)) for p in grid_p], GREEN, 2.4)
g_same = 1 / (1 + math.exp(-4 * (0.7 - 0.4)))
g_diff = 1 / (1 + math.exp(-4 * (0.2 - 0.4)))
poly([(xp(p), yw(g_same)) for p in grid_p], BLUE, 1.6, dash=True)
poly([(xp(p), yw(g_diff)) for p in grid_p], PURPLE, 1.6, dash=True)
for t, p in zip(toks, ps):
    f.dot(xp(p), yw(1 / p), 4.5, RED, RED)
    f.dot(xp(p), yw(1), 3.5, GREEN, GREEN)
    f.line(xp(p), yw(1 / p) + 5, xp(p), yw(1) - 4, "#E5A5A0", 0.8, dash=True)
    if p < 0.9:
        N(xp(p) + 7, yw(1 / p) - 4, f"{t} {1 / p:.3g}", RED, 9.5, weight="bold")
f.arrow(xp(0.002) - 10, yw(500) + 6, xp(0.002) - 10, yw(1) - 6, GREEN, 1.4)
N(xp(0.002) - 14, yw(22), "÷500", GREEN, 10, "end", "bold")
N(xp(0.03), yw(1000) + 4, "SFT：1/p（−∇log p = −∇p / p）", RED, 10.5, weight="bold")
N(xp(0.03), yw(1) - 8, "DFT：sg(p)·1/p = 1，全部拉平", GREEN, 10.5, weight="bold")
N(xp(0.03), yw(g_same) + 14, f"CADFT 同源样本 ×{g_same:.2f}", BLUE, 10, weight="bold")
N(xp(0.03), yw(g_diff) + 14, f"CADFT 异构 CoT 样本 ×{g_diff:.2f}", PURPLE, 10, weight="bold")
tot = sum(1 / p for p in ps)
N(PX0, PY1 + 50, f"SFT 下“亲～”一个词占全句 {1 / ps[0] / tot * 100:.0f}% 的梯度 → 死记数据集措辞；DFT 把 p < 0.05 词压到原来的 1–5%", RED, 10.5,
  weight="bold")
# b. 门控
GX0, GX1, GY0, GY1 = 700, 960, c + 50, c + 210
f.line(GX0, GY1, GX1, GY1, GRAY)
f.line(GX0, GY0, GX0, GY1, GRAY)
H(660, c + 34, "b. CADFT 门控 σ(4(p_{seq} − τ))：τ 越大曲线越右移", INK, 11.5)
for v in [0, 0.5, 1]:
    N(GX0 - 6, GY1 - (GY1 - GY0) * v + 4, f"{v:g}", MUTED, 9.5, "end")
    N(GX0 + (GX1 - GX0) * v, GY1 + 14, f"{v:g}", MUTED, 9.5, "middle")
N((GX0 + GX1) / 2, GY1 + 30, "p_{seq} = 整条样本的平均 token 概率", MUTED, 9.5, "middle")
for tau, col_, dash in [(0.2, "#9DB8D9", True), (0.4, BLUE, False), (0.6, "#1F4E8C", True)]:
    pts = [(GX0 + (GX1 - GX0) * t, GY1 - (GY1 - GY0) / (1 + math.exp(-4 * (t - tau)))) for t in np.linspace(0, 1, 41)]
    poly(pts, col_, 2 if tau == 0.4 else 1.4, dash)
    ly_ = {0.2: c + 120, 0.4: c + 138, 0.6: c + 156}[tau]
    f.line(GX1 + 14, ly_ - 4, GX1 + 36, ly_ - 4, col_, 2 if tau == 0.4 else 1.4, dash=dash)
    N(GX1 + 42, ly_, f"τ = {tau:g}" + ("（默认）" if tau == 0.4 else ""), col_, 10, weight="bold")
for pb, lab, col_ in [(0.7, "同源", GREEN), (0.2, "异构 CoT", RED)]:
    g = 1 / (1 + math.exp(-4 * (pb - 0.4)))
    gx_, gy_ = GX0 + (GX1 - GX0) * pb, GY1 - (GY1 - GY0) * g
    f.dot(gx_, gy_, 5, col_, col_)
    N(gx_ + 8, gy_ + 16, f"{lab} {g:.2f}", col_, 10.5, weight="bold")
N(660, c + 272, "门控只有 0.31–0.77 的差：它不删样本，只让异构样本的梯度少一半多", MUTED, 10)

# c. 关系矩阵
my = c + 330
hsep(my - 12)
H(60, my + 8, "c. 六种做法各改在哪一层、对准谁的弱点")
LAYERS = ["输入嵌入", "token 权重", "样本权重", "训练数据", "输出分布"]
LX0, LCW = 250, 64
for j, nm in enumerate(LAYERS):
    N(LX0 + j * LCW + LCW / 2, my + 30, nm, INK, 10, "middle", "bold")
N(590, my + 30, "对准的弱点 → 做法", INK, 10, weight="bold")
N(1140, my + 30, "效果（map 原数）", INK, 10, "end", "bold")
meth = [("标准 SFT", "", None, "基线：1/p 权重死记措辞；训练看真前缀、推理看自己 → 暴露偏差", "loss 降、OOD 变差", RED),
        ("NEFTune", "2023", 0, "过拟合模板措辞 → 嵌入加均匀噪声做正则", "AlpacaEval 约 30% → 65%", ORANGE),
        ("DFT", "2025", 1, "1/p 砸在生僻词 → 乘 sg(p_{t})，无额外超参", "数学/代码 Pass@1 +3~8", GREEN),
        ("CADFT", "2026", 2, "DFT 不看整条样本是否异构 → 乘样本门控", f"同源 ×{g_same:.2f} / 异构 ×{g_diff:.2f}", BLUE),
        ("RFT / ReST", "2023", 3, "暴露偏差 + 异构 → 只学自己答对且去重的路径", "收益随不同路径数增加", PURPLE),
        ("SFT + KL Anchor", "", 4, "小数据遗忘 → +λ·KL(π_{θ}‖π_{ref}) + 20–30% Replay", "遗忘最少，涨幅最保守", DARK)]
for k, (nm, yr, lay, weak, eff, col_) in enumerate(meth):
    yy = my + 40 + k * 26
    f.rect(56, yy, 1090, 22, "#F7F8FA" if k % 2 else "#FFFFFF", "none", 0, 3)
    N(240, yy + 15, (yr + " " if yr else "") + nm, col_, 11, "end", "bold")
    for j in range(5):
        cx_ = LX0 + j * LCW + LCW / 2
        if j == lay:
            f.dot(cx_, yy + 11, 7, col_, col_)
        else:
            f.dot(cx_, yy + 11, 2, "#D5DAE1", "#D5DAE1", 0.5)
    N(590, yy + 15, weak, INK, 10)
    N(1140, yy + 15, eff, GREEN if k else RED, 10.5, "end", "bold")
# d. RFT 示例
ry = my + 210
H(60, ry + 8, "d. RFT 一题：采 8 条，规则判对，再去掉同路径", INK, 11.5)
marks = [1, 1, 0, 1, 0, 0, 1, 0]
for i, ok in enumerate(marks):
    cell(60 + i * 34, ry + 20, 30, 24, "✓" if ok else "✗", "idx" if ok else "gray", GREEN if ok else RED, 12, hot=(i == 6))
f.arrow(60 + 8 * 34 + 2, ry + 32, 60 + 8 * 34 + 28, ry + 32, GREEN, 1.3)
cell(60 + 8 * 34 + 32, ry + 20, 118, 24, "去重后 3 条 → SFT", "idx", INK, 10)
N(60, ry + 62, "第 7 条（红框）与第 2 条路径相同 → 去重（示意）", MUTED, 10)
N(620, ry + 20, "课程 03 四路横评：Standard / DFT / CADFT / SFT+KL，真更新权重测 OOD 与护栏", INK, 10.5, weight="bold")
N(620, ry + 40, "定位：追求 OOD 泛化的推理/代码 SFT → DFT 默认首选；异构蒸馏 → CADFT 或先同源 RFT", MUTED, 10.5)
N(620, ry + 60, "SFT 记忆、RL 泛化（2025）：SFT 仍是 RL 前稳定格式的必要一步", MUTED, 10.5)
y = y0 + H6 + 20

# ================= ⑦ 训练工程 =================
H7 = 330
y0 = y
c = f.section(y, H7, "⑦ 训练工程：梯度累积要除全局 token 数；packing 要重置位置、按样本隔离注意力", "PO.3.6 · PO.3.7")
H(60, c + 8, "两个 micro-batch：A 长 1,000 token，B 短 10 token")
A_n, A_s, B_n, B_s = 1000, 500.0, 10, 20.0
f.rect(60, c + 26, 400, 22, KIND["ffn"][0], BLUE, 1, 3)
N(260, c + 41, "A：1,000 token，loss 和 500（均值 0.5）", BLUE, 10.5, "middle", "bold")
f.rect(60, c + 54, 400 * B_n / A_n * 3, 22, KIND["attn"][0], ORANGE, 1, 3)
N(84, c + 69, "B：10 token，loss 和 20（均值 2.0）", ORANGE, 10.5, "start", "bold")
wrong = (A_s / A_n + B_s / B_n) / 2
right = (A_s + B_s) / (A_n + B_n)
f.verdict(60, c + 106, False, f"均值的均值 (0.5 + 2.0) / 2 = {wrong:.2f}：B 每个 token 权重是 A 的 {A_n // B_n} 倍", 11)
f.verdict(60, c + 132, True, f"总 loss ÷ 总 token：520 / 1,010 = {right:.3f}，每个 token 一样重", 11)
N(60, c + 158, "2024-10 HF / Unsloth 修复（num_items_in_batch）；累积步数、长度方差越大偏差越大", MUTED, 10.5)
for k, (nm, sa, col) in enumerate([("错：两批各占", 0.5, RED), ("对：两批各占", A_n / (A_n + B_n), GREEN)]):
    yy = c + 182 + k * 30
    N(150, yy + 15, nm, col, 10.5, "end", "bold")
    f.stacked(158, yy, 420, 22, [(sa * 100, BLUE, f"A 1,000 token 共 {sa * 100:.0f}%"), ((1 - sa) * 100, ORANGE, f"B {(1 - sa) * 100:.0f}%")], show_pct=False)
    if k:
        N(584, yy + 15, f"B 10 token 共 {(1 - sa) * 100:.0f}%", ORANGE, 10, weight="bold")
N(60, c + 252, "RL 侧同一问题：序列级 vs token 级平均（Dr.GRPO / DAPO）", MUTED, 10.5)

RX = 650
vsep(RX - 22, c + 4, y0 + H7 - 16)
H(RX, c + 8, "packing：3 条样本（5 + 3 + 4 token）拼成一行")
lens = [5, 3, 4]
cols = [BLUE, ORANGE, GREEN]
PS = 22
x = RX + 90
k0 = 0
for s_, L in enumerate(lens):
    for t in range(L):
        f.rect(x + (k0 + t) * PS, c + 24, PS - 2, 20, cols[s_], "none", 0, 2, op=0.75)
        N(x + (k0 + t) * PS + PS / 2 - 1, c + 59, str(t), GREEN, 10, "middle", "bold")
        N(x + (k0 + t) * PS + PS / 2 - 1, c + 77, str(k0 + t), RED, 10, "middle")
    k0 += L
N(x - 8, c + 59, "position_ids ✓", GREEN, 10, "end", "bold")
N(x - 8, c + 77, "漏重置 ✗", RED, 10, "end", "bold")
MX, MY, MS = RX + 90, c + 96, 12 * 14
cs = 14
f.rect(MX, MY, MS, MS, "#FFFFFF", GRAY, 1)
starts = [0, 5, 8, 12]
for s_ in range(3):
    for i in range(starts[s_], starts[s_ + 1]):
        for j in range(starts[s_], i + 1):
            f.rect(MX + j * cs, MY + i * cs, cs - 1, cs - 1, cols[s_], "none", 0, 1, op=0.7)
f.rect(MX + 2 * cs, MY + 6 * cs, cs - 1, cs - 1, "#FDE2E1", RED, 1.4)
N(MX + MS + 10, MY + 6 * cs + 11, "← 不隔离：样本 2 看到样本 1（串台）", RED, 10.5, weight="bold")
N(MX + MS + 10, MY + 30, "块对角 causal mask", INK, 11, weight="bold")
N(MX + MS + 10, MY + 48, "cu_seqlens = [0, 5, 8, 12]", INK, 10.5)
N(MX + MS + 10, MY + 110, "FlashAttention varlen（padding_free）", GREEN, 10.5, weight="bold")
N(MX + MS + 10, MY + 128, "免 4D 掩码，省显存、提速 2×–4×", GREEN, 10.5, weight="bold")
N(MX + MS + 10, MY + 152, "packing + 累积 → 必须 token 级归一化", MUTED, 10.5)
y = y0 + H7 + 20

y = lineage_panel(f, y, "PO1", "⑧")
finish(f, y, "PO1", "账本：InstructGPT SFT 13k / RM 33k / PPO 31k，1.3B 胜 175B · M4 28 专家 RL + MOPD，RL 算力 = 预训练 21% · "
       "Self-Instruct 175 → 52k · LIMA 1k · AlpaGasus 52k → 9k · Deita 6k · LESS 5% · 1% 脏数据 → 半路停机 · MinHash Jaccard 0.7–0.8 · "
       f"RAG 负样本 15–25% · 1/p：p=0.002 → 500，占全句 {1 / ps[0] / tot * 100:.0f}% 梯度 · DFT Pass@1 +3~8 · NEFTune 30% → 65% · "
       f"CADFT τ=0.4：{g_same:.2f} / {g_diff:.2f} · 梯度累积 1.25 vs 0.515 · varlen 2–4×；回本天数、余弦、池子打分、token 概率、指令/think 权重为示意")

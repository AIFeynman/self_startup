"""PO1 后训练流程与 SFT（PO.1–PO.3）。
数字来自 map.json；回本周期、梯度余弦、IFD 四个点、token 概率、think 权重为示意 / 假设值，图上标出；1/p、DFT、CADFT 门控、梯度累积权重用 Python 现算。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import INK, MUTED, color, finish, lineage_panel, start, system_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED, text_width  # noqa: E402

GRAY = "#8A94A6"
f, y = start("PO1", "贯穿例子：一条「电商退货客服」业务线——线上 badcase → 选手段 → 造一条带工具调用的 SFT 样本 → 训一个 4B 小模型")
y = system_panel(f, y, "PO1")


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

# ================= ③ 流水线演进 + 多业务 =================
H3 = 515
y0 = y
c = f.section(y, H3, "③ 流水线：三段式 → 迭代 → 可验证奖励 → 28 个专家并行 RL 再蒸馏合一；多业务先测冲突", "PO.1.3 · PO.1.4 · PO.2.6")
rows = [("2022 InstructGPT", [("SFT 13k", "ffn"), ("RM 33k 对", "attn"), ("PPO 31k +ptx", "emb")], "1.3B 人评胜 175B GPT-3"),
        ("2023–24 Llama 2/3", [("拒绝采样 SFT", "ffn"), ("DPO / PPO", "emb"), ("↺ 用最新模型再来一轮", "gray")], "持续纠偏"),
        ("2024 Tulu 3", [("SFT", "ffn"), ("on-policy DPO", "purple"), ("RLVR", "idx")], "RM 换可验证奖励，全开源")]
for k, (nm, stg, note) in enumerate(rows):
    yy = c + 6 + k * 38
    H(186, yy + 17, nm, INK, 11.5, "end")
    x = 196
    for j, (s, kind) in enumerate(stg):
        w = text_width(s, 11) + 22
        cell(x, yy, w, 26, s, kind, INK, 11)
        if j < len(stg) - 1:
            f.arrow(x + w + 2, yy + 13, x + w + 22, yy + 13, GRAY, 1.2)
        x += w + 24
    N(x + 4, yy + 17, note, MUTED, 10.5)
yy = c + 128
H(186, yy + 30, "2026 MiniMax-M4", INK, 11.5, "end")
cell(196, yy + 16, 84, 26, "共享 SFT", "ffn")
dom = [BLUE] * 9 + [ORANGE] * 6 + [PURPLE] * 13
for i in range(28):
    r, cc = divmod(i, 14)
    bx, by = 320 + cc * 20, yy + 6 + r * 26
    f.rect(bx, by, 16, 20, dom[i], "none", 0, 3, op=0.8)
N(320, yy + 64, "28 个领域专家各自 RL（Scale-Out）：蓝 Coding 9 · 橙 Terminal&Agent 6 · 紫 其他 13", MUTED, 10)
for r in range(2):
    f.curve(282, yy + 29, 316, yy + 16 + r * 26, bend=0, color=GRAY, sw=1.1)
    f.curve(320 + 14 * 20 - 2, yy + 16 + r * 26, 640, yy + 29, bend=0, color=GRAY, sw=1.1)
cell(644, yy + 16, 76, 26, "MOPD", "idx", GREEN)
f.arrow(722, yy + 29, 750, yy + 29, GREEN, 1.4)
cell(754, yy + 16, 76, 26, "1 个学生", "emb")
N(842, yy + 26, "RL 总算力 = 预训练的 21%", GREEN, 11, weight="bold")
N(842, yy + 44, "核心 agentic 基准仍在涨", GREEN, 10.5)

by = c + 222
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

# ================= ④ 一条样本 =================
H4 = 455
y0 = y
c = f.section(y, H4, "④ 一条样本怎么喂：模板把多轮对话拼成 token 流，只在模型自己说的 token 上算 loss", "PO.2.1 · PO.2.2 · PO.3.5")
segs = [("system", 12, "gray", 0, None), ("user：能退货吗？", 9, "attn", 0, None),
        ("<think> 查日期", 8, "purple", 1, 0.5), ("<tool_call> get_order", 10, "idx", 1, 1.0),
        ("<tool_response> {签收 5 天}", 14, "ffn", 0, None), ("亲，签收 5 天，可以退", 11, "emb", 1, 1.0)]
SX, SC = 150, 14
H(60, c + 8, "token 流（64 个 token，宽度 ∝ token 数）")
N(SX - 10, c + 40, "token", INK, 11, "end", "bold")
N(SX - 10, c + 74, "m_{t}", INK, 11, "end", "bold")
N(SX - 10, c + 104, "权重 w", INK, 11, "end", "bold")
x = SX
for nm, n, kind, m, wgt in segs:
    w = n * SC
    fill, st = KIND[kind]
    f.rect(x, c + 22, w - 2, 28, fill, st, 1.2, 4)
    N(x + (w - 2) / 2, c + 40, nm, st, 10, "middle", "bold")
    for t in range(n):
        tx = x + t * SC
        if m:
            f.rect(tx, c + 60, SC - 2, 20, GREEN, "none", 0, 2, op=0.8)
        else:
            f.rect(tx, c + 60, SC - 2, 20, "#FFFFFF", "#C3C9D3", 0.6, 2)
    if not m:
        N(x + (w - 2) / 2, c + 74, "−100", MUTED, 10, "middle", "bold")
    if wgt is not None:
        f.rect(x, c + 90, (w - 2) * wgt, 18, PURPLE if wgt < 1 else GREEN, "none", 0, 3, op=0.7)
        N(x + (w - 2) * wgt + 6, c + 103, f"× {wgt:g}", PURPLE if wgt < 1 else GREEN, 10.5, "start", "bold")
    x += w
N(x + 8, c + 74, "29 / 64 计 loss", GREEN, 11, weight="bold")
N(SX, c + 130, "L = −Σ m_{t}·w_{s(t)}·log p(y_{t}) ÷ Σ m_{t}；think 权重低于动作和回答（0.5 为示意）", MUTED, 10.5)

ly = c + 160
hsep(ly - 12)
H(60, ly + 8, "最常见的 3 个坑")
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

# ================= ⑤ 数据 =================
H5 = 518
y0 = y
c = f.section(y, H5, "⑤ 数据：强模型合成扩量提难，再按“校验 → 去重 → IFD → 聚类”挑出少而精", "PO.2.3 · PO.2.4 · PO.2.5 · PO.2.7")
H(60, c + 8, "合成：从扩数量到提难度、要过程、去种子")
cell(60, c + 24, 92, 26, "175 条种子", "gray")
f.pipe(156, c + 37, 90, 6 + 2 * math.log2(52000 / 175) / 1.5, BLUE, "")
N(200, c + 26, "Self-Instruct", BLUE, 10, "middle", "bold")
cell(250, c + 20, 100, 34, "52k 指令", "ffn", INK, 12)
N(60, c + 72, "ROUGE-L < 0.7 去重；Alpaca 用它训 LLaMA-7B", MUTED, 10)
N(60, c + 100, "Evol-Instruct 逐轮加难（例句示意）：", INK, 11, weight="bold")
evo = ["能退货吗？", "+约束：7 天内且附订单号", "+推理：两单部分退款各退多少"]
f.chain(60, c + 110, evo, ORANGE, 18, 10.5)
f.chain(60, c + 146, ["Orca：要逐步解释", "小模型学过程"], PURPLE, 16, 10.5)
f.chain(60, c + 180, ["Magpie：只给模板前缀", "模型自己补出指令"], GREEN, 16, 10.5)
f.verdict(60, c + 230, False, "GPT/Claude 长 CoT 直接灌 4B → 掉点；先同源改写 / RFT，或 CADFT", 10.5)

FX = 530
vsep(FX - 20, c + 4, c + 246)
H(FX, c + 8, "清洗顺序（宽度示意）")
fun = [("格式校验", 1.0, GRAY), ("精确 + MinHash 去重（Jaccard 0.7–0.8）", 0.86, BLUE), ("IFD 甜点区", 0.6, ORANGE), ("k-means 按簇均匀采样", 0.42, GREEN)]
for k, (nm, w, col) in enumerate(fun):
    ww = 380 * w
    f.rect(FX + (380 - ww) / 2, c + 24 + k * 34, ww, 26, col, "none", 0, 4, op=0.25)
    f.rect(FX + (380 - ww) / 2, c + 24 + k * 34, ww, 26, "none", col, 1.2, 4)
    N(FX + 190, c + 41 + k * 34, nm, INK, 10.5, "middle", "bold")
H(FX, c + 176, "1% 脏数据就是毒药")
for i in range(100):
    f.rect(FX + i * 3.8, c + 188, 3, 14, RED if i == 47 else "#BBD7F3", "none", 0, 0)
N(FX, c + 220, "混 1% 截断 JSON → 模型学会“半路停机”", RED, 10.5, weight="bold")

IX = 940
vsep(IX - 20, c + 4, c + 246)
H(IX, c + 8, "IFD = PPL(y|x) ÷ PPL(y)")
NL, NW = c + 70, 200
xi = lambda v: IX + 4 + NW * v / 1.5  # noqa: E731
f.rect(xi(0.6), NL - 10, xi(1.0) - xi(0.6), 20, "#FDEBD3", "none", 0, 3)
f.line(IX + 4, NL, IX + 4 + NW, NL, GRAY)
for t in [0, 0.5, 1.0, 1.5]:
    f.line(xi(t), NL - 5, xi(t), NL + 5, GRAY)
    N(xi(t), NL + 18, f"{t:g}", MUTED, 9.5, "middle")
pts_ = [(2.0, 8.0, GRAY, "太简单"), (5.6, 8.0, ORANGE, ""), (7.2, 8.0, ORANGE, "甜点"), (10.4, 8.0, RED, "不匹配")]
for a, b, col, lab in pts_:
    v = a / b
    f.dot(xi(v), NL, 5, col, col)
    if lab:
        N(xi(v), NL - 16, lab, col, 10, "middle", "bold")
N(IX, NL + 40, "4 条样本 IFD 0.25 / 0.70 / 0.90 / 1.30", MUTED, 10)
N(IX, NL + 56, "（PPL 示意）；> 1 = 指令帮倒忙，剔除", MUTED, 10)
H(IX, c + 160, "少而精（样本数，对数）")
sel = [("Alpaca", 52000, GRAY), ("AlpaGasus", 9000, BLUE), ("Deita", 6000, BLUE), ("LIMA", 1000, GREEN)]
for k, (nm, n, col) in enumerate(sel):
    yy = c + 172 + k * 16
    N(IX + 60, yy + 11, nm, INK, 10, "end")
    w = 26 * math.log10(n / 100)
    f.rect(IX + 66, yy + 2, w, 11, col, "none", 0, 2)
    N(IX + 70 + w, yy + 11, f"{n / 1000:g}k", col, 10, weight="bold")

sy = c + 270
hsep(sy - 12)
H(60, sy + 8, "业务专项 SFT 的固定配置（PO.2.7）")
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
H6 = 450
y0 = y
c = f.section(y, H6, "⑥ 目标函数：SFT 给低概率词 1/p 的权重；DFT 乘 sg(p) 抵消，CADFT 再按整条样本兼容度降权",
              "PO.3.1 · PO.3.2 · PO.3.3 · PO.3.4")
H(60, c + 8, "回答 6 个 token 的概率 p（示意）与梯度权重")
toks = ["亲～", "签收", "5", "天", "可以", "退"]
ps = [0.002, 0.62, 0.30, 0.95, 0.05, 0.90]
sft = [1 / p for p in ps]
tot = sum(sft)
TX, TW = 150, 72
for i, (t, p) in enumerate(zip(toks, ps)):
    cell(TX + i * TW, c + 22, TW - 4, 26, t, "emb", INK, 12)
    N(TX + i * TW + (TW - 4) / 2, c + 64, f"p = {p:g}", RED if p < 0.06 else MUTED, 10.5, "middle", "bold" if p < 0.06 else "normal")
N(TX - 10, c + 40, "token", INK, 11, "end", "bold")
BY, BH = c + 92, 70
N(TX - 10, BY + 40, "SFT 1/p", RED, 11, "end", "bold")
N(TX - 10, BY + BH + 50, "DFT", GREEN, 11, "end", "bold")
for i, w in enumerate(sft):
    hh = BH * math.log10(w + 1) / math.log10(501)
    f.rect(TX + i * TW + 14, BY + BH - hh, TW - 32, hh, RED, "none", 0, 2, op=0.85)
    N(TX + i * TW + (TW - 4) / 2, BY + BH - hh - 4, f"{w:.3g}", RED, 10, "middle", "bold")
    f.rect(TX + i * TW + 14, BY + BH + 30, TW - 32, 24, GREEN, "none", 0, 2, op=0.85)
    N(TX + i * TW + (TW - 4) / 2, BY + BH + 26, "1", GREEN, 10, "middle", "bold")
f.line(TX, BY + BH, TX + 6 * TW, BY + BH, "#C3C9D3")
f.line(TX, BY + BH + 54, TX + 6 * TW, BY + BH + 54, "#C3C9D3")
N(TX + 6 * TW + 6, BY + 30, f"{sft[0] / tot * 100:.0f}% 的权重", RED, 11, weight="bold")
N(TX + 6 * TW + 6, BY + 46, "砸在“亲～”上", RED, 11, weight="bold")
N(TX + 6 * TW + 6, BY + BH + 46, "sg(p)·1/p = 1", GREEN, 11, weight="bold")
N(TX, BY + BH + 76, "柱高按对数；SFT 逼模型死记数据集特有措辞，DFT 把 p < 0.05 词的梯度压到 1–5%", MUTED, 10.5)
f.verdict(60, BY + BH + 102, True, "DFT：无额外超参，数学/代码 Pass@1 +3~8 分，保留后续 RL 可塑性", 11)
f.verdict(60, BY + BH + 126, True, "NEFTune 嵌入加噪：LLaMA-2-7B AlpacaEval 约 30% → 65%", 11)
f.verdict(60, BY + BH + 150, False, "暴露偏差：训练看真前缀，推理看自己的前缀 → 交给 OPD / RL", 11)

RX = 700
vsep(RX - 22, c + 4, y0 + H6 - 16)
H(RX, c + 8, "CADFT 样本门控 σ(4(p_{seq} − τ))，τ = 0.4")
PX, PY, PW, PH = RX + 30, c + 30, 200, 100
f.line(PX, PY + PH, PX + PW, PY + PH, GRAY)
f.line(PX, PY, PX, PY + PH, GRAY)
sig = lambda pb: 1 / (1 + math.exp(-4 * (pb - 0.4)))  # noqa: E731
poly([(PX + PW * t, PY + PH - PH * sig(t)) for t in [i / 40 for i in range(41)]], BLUE, 1.8)
for pb, lab, col in [(0.7, "同源", GREEN), (0.2, "异构 CoT", RED)]:
    gx, gy = PX + PW * pb, PY + PH - PH * sig(pb)
    f.dot(gx, gy, 5, col, col)
    N(gx + 8, gy + 16, f"{lab} {sig(pb):.2f}", col, 10.5, weight="bold")
N(PX + PW / 2, PY + PH + 16, "p_{seq} = 整条样本的平均 token 概率", MUTED, 10, "middle")
N(PX - 6, PY + 8, "1", MUTED, 9.5, "end")
N(PX + PW + 14, PY + 50, "调大 τ", INK, 10.5, weight="bold")
N(PX + PW + 14, PY + 66, "更狠地降权", INK, 10.5)
N(PX + PW + 14, PY + 82, "冲突样本", INK, 10.5)
N(RX, c + 172, "最终权重 w_{t} = sg(p_{t}) × 门控：词级把握度 × 样本兼容度", MUTED, 10.5)

H(RX, c + 208, "RFT：每题采 8 条，只留答对且去重的再 SFT")
marks = [1, 1, 0, 1, 0, 0, 1, 0]
for i, ok in enumerate(marks):
    cell(RX + i * 34, c + 222, 30, 24, "✓" if ok else "✗", "idx" if ok else "gray", GREEN if ok else RED, 12)
f.arrow(RX + 8 * 34 + 2, c + 234, RX + 8 * 34 + 30, c + 234, GREEN, 1.3)
cell(RX + 8 * 34 + 34, c + 222, 112, 24, "去重后 3 条 → SFT", "idx", INK, 10)
N(RX, c + 266, "第 2、7 条推理路径相同 → 去重（示意）；路径越多样收益越大", MUTED, 10.5)
H(RX, c + 302, "SFT + KL Anchor（< 5k 条垂直小数据）")
N(RX, c + 324, "L = NLL + λ·KL(π_{θ} ‖ π_{ref}) + 20–30% 通用 Replay", INK, 11, weight="bold")
f.verdict(RX, c + 348, True, "遗忘最少，但业务涨幅也最保守", 11)
N(RX, c + 372, "课程 03 四路横评：Standard / DFT / CADFT / SFT+KL", MUTED, 10.5)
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
finish(f, y, "PO1", "账本：InstructGPT SFT 13k / RM 33k / PPO 31k · M4 28 专家 RL + MOPD，RL 算力 = 预训练 21% · Self-Instruct 175 → 52k · "
       "AlpaGasus 52k → 9k · Deita 6k · LIMA 1k · LESS 5% · 1% 脏数据 → 半路停机 · MinHash Jaccard 0.7–0.8 · RAG 负样本 15–25% · "
       f"1/p：p=0.002 → 500，占 {sft[0] / tot * 100:.0f}% 权重 · CADFT τ=0.4：0.77 / 0.31 · 梯度累积 1.25 vs 0.515 · varlen 2–4×；回本天数、余弦、IFD 点、概率为示意")

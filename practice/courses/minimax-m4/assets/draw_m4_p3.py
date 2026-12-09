"""P3 · Scale-Out / Scale-In：28 个领域专家与 MOPD（第 21、22 课）。
数字来自课文 21/22、spec/points.json（RL-01、MOPD-01…08、FV2-08）；动量系数与随机游走位移用代码现算；标“示意”的曲线形状只有标注点是原文读数。"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, INK, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

W = 1200
f = Fig(W, 4000, "先训 28 个领域专家，再让它们逐 token 给一个学生打分：Scale-Out → Scale-In",
        "贯穿例子：学生写 JSON 时采到 3 个 token（\"unit\" / \"Sure\" / \"{\"），路由给 JSON 领域专家打分")
GRAYC = "#8A94A6"
DOMS = [("Coding", 9, "#3F86CC"), ("Terminal & Agent", 6, "#3E9A5C"), ("Computer Use", 4, "#7C5CC4"),
        ("Design & Artifacts", 2, "#E0893A"), ("Science", 2, "#C9A227"), ("Cybersecurity", 1, "#D92D20"),
        ("Finance", 2, "#B45309"), ("其他（法律、电路）", 2, "#64748B")]


def card(x, y, w, h, kind, title, size=12.5, sub="", sub_color=MUTED):
    f.box(x, y, w, h, kind, 7, sw=1.3)
    f.text(x + w / 2, y + (h / 2 + 5 if not sub else h / 2 - 2), title, size, "middle", "bold")
    if sub:
        f.text(x + w / 2, y + h / 2 + 15, sub, 10, "middle", color=sub_color)


def rowvals(x, y, vals, kind, cw, ch=30, fmt="{:g}", hot=()):
    fill, stroke = KIND[kind]
    for i, v in enumerate(vals):
        f.rect(x + i * cw, y, cw - 4, ch, fill, RED if i in hot else stroke, 1.8 if i in hot else 1, 4)
        f.text(x + i * cw + (cw - 4) / 2, y + ch / 2 + 5, fmt.format(v), 12, "middle", "bold")


def poly(pts, fill, stroke, op=0.35, sw=1.6):
    f.out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="{fill}" fill-opacity="{op}" '
                 f'stroke="{stroke}" stroke-width="{sw}"/>')


def polyline(pts, color, sw=2.0, dash=False):
    d = ' stroke-dasharray="6 4"' if dash else ""
    f.out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{color}" stroke-width="{sw}"{d}/>')


# ================= ① 怎么做 =================
Y1 = 96
y = f.section(Y1, 750, "① 怎么做：28 个专家各自 RL 后冻结；学生自己采样，专家只在同一上下文里给采到的 token 打分", "RL-01 · MOPD-01 · MOPD-02 · FV2-08")
card(70, y + 4, 300, 44, "gray", "共享 SFT 冷启动 checkpoint", 12.5)
f.text(220, y + 70, "Scale-Out：每个专家从同一起点独立 RL", 11, "middle", "bold", BLUE)
f.text(220, y + 86, "各自调超参、跨多集群并行", 10.5, "middle", color=MUTED)
ty = y + 104
k_all = 0
for d, n, col in DOMS:
    f.text(70, ty + 14, d, 11, "start", "bold", col)
    for j in range(n):
        f.rect(214 + j * 18, ty + 2, 14, 14, col, "none", 0, 2, op=0.85)
    f.text(214 + n * 18 + 4, ty + 14, str(n), 10.5, "start", "bold", col)
    ty += 24
    k_all += n
f.text(70, ty + 14, f"合计 {k_all} 个专家（表 1）· 每方块 = 1 个专家", 11, "start", "bold")
f.text(70, ty + 32, "领域内再按任务族 / 环境 / harness / 奖励切分", 10.5, "start", color=MUTED)
f.text(70, ty + 52, "RL 后全部冻结：✗ 不再更新，只做前向", 11, "start", "bold", RED)

# 右侧回路
SX, SY = 440, y + 20
card(SX, SY, 130, 70, "idx", "学生 π_{θ}", 13.5, "可训练 · 自己采样", GREEN)
f.arrow(SX + 130, SY + 35, SX + 166, SY + 35, INK, 1.5)
toks = [("\"unit\"", GREEN), ("\"Sure\"", RED), ("\"{\"", GRAYC)]
for k, (t, c) in enumerate(toks):
    f.rect(SX + 170 + k * 62, SY + 18, 58, 34, "#FFFFFF", c, 1.5, 4)
    f.text(SX + 199 + k * 62, SY + 40, t, 11.5, "middle", "bold", c)
f.text(SX + 262, SY + 70, "采到的 y_{t}；专家看同一上下文：", 10, "middle", color=MUTED)
f.text(SX + 262, SY + 84, "prompt、之前输出、工具返回、观测", 10, "middle", color=MUTED)
f.arrow(SX + 358, SY + 35, SX + 388, SY + 35, INK, 1.5)
card(SX + 392, SY + 8, 136, 54, "purple", "按领域路由", 12, "JSON 样本 → JSON 专家")
f.arrow(SX + 528, SY + 35, SX + 556, SY + 35, INK, 1.5)
f.box(SX + 560, SY - 6, 140, 82, "gray", 8)
f.text(SX + 630, SY + 18, "JSON 专家 π_{E}", 12.5, "middle", "bold")
f.text(SX + 630, SY + 38, "✗ 冻结 · 批量 prefill", 10.5, "middle", "bold", RED)
f.text(SX + 630, SY + 56, "不生成轨迹、不要环境", 10, "middle", color=MUTED)
f.text(SX + 630, SY + 70, "28 个里只激活 1 个", 10, "middle", color=MUTED)
# 下行：Δ → clip → CISPO
RY = SY + 140
f.arrow(SX + 630, SY + 76, SX + 630, RY - 4, INK, 1.5)
f.text(SX + 622, SY + 112, "每个 y_{t} 一个数 log π_{E}(y_{t})：4 字节", 10.5, "end", "bold", DARK)
card(SX + 540, RY, 180, 56, "attn", "Δ_{t} = log π_{E} − log π_{roll}", 11.5, "只算采样 token，不要全词表")
f.arrow(SX + 540, RY + 28, SX + 500, RY + 28, INK, 1.5)
card(SX + 360, RY, 140, 56, "attn", "A_{t} = clip(Δ_{t}, −c^{−}, c^{+})", 11, "不减均值、不除方差")
f.arrow(SX + 360, RY + 28, SX + 320, RY + 28, INK, 1.5)
card(SX + 120, RY, 200, 56, "idx", "CISPO：sg[min(r, 1.28)]·A·log π_{θ}", 10.5, "r = π_{θ} / π_{roll}，只截上界")
f.path(f"M{SX + 120} {RY + 28} C {SX + 40} {RY + 28}, {SX + 60} {SY + 120}, {SX + 75} {SY + 74}", GREEN, 1.8)
f.arrow(SX + 76, SY + 80, SX + 75, SY + 72, GREEN, 1.8)
f.line(SX + 30, RY - 20, SX + 30, RY + 2, "#FFFFFF", 0.1)
f.text(SX + 4, RY - 30, "反向：只更新学生", 11, "start", "bold", GREEN)
f.text(SX + 120, RY + 82, "不混结果奖励：专家的 log 概率已编码“怎样拿奖励”，再叠 0/1 奖励会变嘈杂", 10.5, "start", color=MUTED)
f.text(SX + 120, RY + 100, "轨迹不需要任务级奖励验证：无错误的轨迹直接进训练 → 超过 97% 的生成 token 成为有效梯度", 10.5, "start", "bold", GREEN)
f.stacked(SX + 120, RY + 110, 580, 18, [(97, GREEN, "有效梯度 token"), (3, "#C3C9D3", "")], show_pct=True)

# 数值例子
NY = y + 400
f.line(60, NY - 16, 1140, NY - 16, "#D5DAE1", 1, dash=True)
f.text(48, NY + 4, "数值例子（c^{−} = c^{+} = 1，课文取值；原文未给）：3 个采样 token 的蒸馏优势", 12.5, "start", "bold")
pe, ps = [0.9, 0.01, 0.99], [0.6, 0.30, 0.99]
dl = [math.log(a) - math.log(b) for a, b in zip(pe, ps)]
A = [max(-1, min(1, v)) for v in dl]
mu = sum(dl) / 3
cen = [v - mu for v in dl]
RX0, CW = 260, 92
for k, (t, c) in enumerate(toks):
    f.text(RX0 + k * CW + CW / 2, NY + 34, t, 12, "middle", "bold", c)
rows = [("专家 π_{E}(y_{t})", pe, "gray", "{:.2f}", set()), ("学生 π_{roll}(y_{t})", ps, "idx", "{:.2f}", set()),
        ("Δ_{t} = ln π_{E} − ln π_{S}", [round(v, 3) for v in dl], "attn", "{:+.3f}", {1}),
        ("A_{t} = clip(Δ_{t}, −1, 1)", [round(v, 3) for v in A], "attn", "{:+.3f}", {1})]
for r, (lab, vals, kd, fmt, hot) in enumerate(rows):
    yy = NY + 44 + r * 40
    f.text(RX0 - 12, yy + 22, lab, 11.5, "end", "bold")
    rowvals(RX0, yy + 4, vals, kd, CW, 30, fmt, hot)
yy = NY + 44 + 3 * 40
f.text(RX0 + 3 * CW + 14, NY + 106, "“Sure”：−3.40 被截到 −1，压低但不让它独占梯度", 11, "start", "bold", RED)
f.text(RX0 + 3 * CW + 14, NY + 66, "“unit”：专家更想要 → 提高", 11, "start", "bold", GREEN)
f.text(RX0 + 3 * CW + 14, NY + 86, "“{”：两边都 0.99 → Δ = 0，不动", 11, "start", "bold", MUTED)
yy = NY + 222
f.text(RX0 - 12, yy + 22, "✗ 若先减均值（−1.0）", 11.5, "end", "bold", RED)
rowvals(RX0, yy + 4, [round(v, 3) for v in cen], "emb", CW, 30, "{:+.2f}", {2})
f.text(RX0 + 3 * CW + 14, yy + 14, "“{” 和专家完全一致，却变成 +1.0 的“好 token”", 11, "start", "bold", RED)
f.text(RX0 + 3 * CW + 14, yy + 32, "E[Δ] = −KL(π_{roll}‖π_{E}) ≤ 0：均值本身就是“离专家多远”", 10.5, "start", color=MUTED)

# ================= ② 为什么分开训 =================
Y2 = Y1 + 770
y = f.section(Y2, 380, "② 为什么先分开练：混在一个策略里，梯度和超参都会互相拖后腿", "RL-01")
f.text(48, y + 6, "梯度：两域各占一半样本时，数学目标实际前进多少（课文算例）", 12.5, "start", "bold")
for k, (cosv, col, lab) in enumerate([(0.3, GREEN, "cos = +0.3：正迁移"), (-0.3, RED, "cos = −0.3：互相拖")]):
    ox, oy = 110 + k * 300, y + 200
    ang = math.acos(cosv)
    f.arrow(ox, oy, ox + 140, oy, BLUE, 2.2)
    f.text(ox + 70, oy + 18, "g_{数学}", 11, "middle", "bold", BLUE)
    f.arrow(ox, oy, ox + 140 * math.cos(ang), oy - 140 * math.sin(ang), ORANGE, 2.0)
    f.text(ox + 140 * math.cos(ang) + (12 if cosv > 0 else -12), oy - 140 * math.sin(ang) - 4, "g_{代码}", 11, "start" if cosv > 0 else "end", "bold", ORANGE)
    proj = 0.5 + 0.5 * cosv
    f.rect(ox, oy + 30, 200 * proj, 14, col, "none", 0, 3)
    f.rect(ox, oy + 30, 200, 14, "none", "#C3C9D3", 1, 3)
    f.text(ox + 205, oy + 42, f"{proj:.2f}", 12, "start", "bold", col)
    f.text(ox + 100, y + 44, lab, 12, "middle", "bold", col)
    f.text(ox, oy + 62, f"0.5 + 0.5 × ({cosv:+.1f}) = {proj:.2f} 个单位", 10.5, "start", color=MUTED)
f.text(110, y + 300, "判断冲突要和同域两批的余弦（0.1–0.3）比，不能和 1 比", 10.5, "start", color=MUTED)
HX = 700
f.text(HX, y + 6, "轨迹差异极大（原文给的理由）", 12.5, "start", "bold")
het = [("视界", ["几步", "几十轮", "几百轮"]), ("交互协议", ["纯文本", "终端", "GUI"]), ("奖励结构", ["0/1 测试", "打分器", "多维 rubric"])]
for r, (nm, opts) in enumerate(het):
    yy = y + 30 + r * 44
    f.text(HX, yy + 20, nm, 11.5, "start", "bold")
    for j, o in enumerate(opts):
        f.pill(HX + 80 + j * 118, yy + 4, o, [BLUE, GREEN, PURPLE][j], 10.5)
f.text(HX, y + 178, "超参也冲突（示意）：同一根“长度惩罚”旋钮", 12, "start", "bold")
NX, NW = HX + 20, 400
f.line(NX, y + 228, NX + NW, y + 228, GRAYC, 1.4)
for t, lab in [(0, "弱"), (0.5, ""), (1, "强")]:
    f.line(NX + NW * t, y + 222, NX + NW * t, y + 234, GRAYC)
    if lab:
        f.text(NX + NW * t, y + 250, lab, 10.5, "middle", color=MUTED)
f.dot(NX + 60, y + 228, 7, "#3F86CC", "#3F86CC")
f.text(NX + 60, y + 212, "长程 coding 要宽松", 10.5, "middle", "bold", BLUE)
f.dot(NX + 340, y + 228, 7, "#B45309", "#B45309")
f.text(NX + 340, y + 212, "短答 / 金融要收紧", 10.5, "middle", "bold", DARK)
f.dot(NX + 200, y + 228, 6, "#FFFFFF", RED, 2)
f.text(NX + 200, y + 274, "混训只能取一个折中值 → 两边都不满意", 11, "middle", "bold", RED)
f.text(NX + 200, y + 296, "分开练：每个专家用自己的超参", 11, "middle", "bold", GREEN)

# ================= ③ 采样 token 的账 =================
Y3 = Y2 + 400
y = f.section(Y3, 300, "③ 只用采样 token：每个 token 传 4 字节而不是 297 KB，专家只做一次 prefill 而不是逐 token 生成", "MOPD-02 · FV2-08")
f.text(48, y + 6, "每 token 要从专家传给训练端多少（对数轴）", 12.5, "start", "bold")
LX0, LW = 250, 560


def lx(b):
    return LX0 + LW * math.log10(b) / math.log10(4e9)


for b, lab in [(1, "1 B"), (1e3, "1 KB"), (1e6, "1 MB"), (1e9, "1 GB")]:
    f.line(lx(b), y + 22, lx(b), y + 170, "#E3E6EB", 1)
    f.text(lx(b), y + 184, lab, 10, "middle", color=MUTED)
V = 151_936
items = [("全词表 logits / token", V * 2, RED, f"{V:,} × 2 B ≈ 297 KB"), ("采样 token / token", 4, GREEN, "1 个 log 概率 = 4 B"),
         ("全词表 / 每步 7,200 token", V * 2 * 7200, RED, "≈ 2.0 GiB"), ("采样 token / 每步", 4 * 7200, GREEN, "≈ 28 KiB")]
for k, (nm, b, col, lab) in enumerate(items):
    yy = y + 30 + k * 34
    f.text(LX0 - 10, yy + 15, nm, 11.5, "end", "bold")
    f.rect(LX0, yy, max(lx(b) - LX0, 3), 20, col, "none", 0, 3, op=0.85)
    f.text(max(lx(b), LX0 + 3) + 8, yy + 15, lab, 11, "start", "bold", col)
f.text(LX0, y + 206, f"差 {V * 2 / 4:,.0f} ≈ 7.6 万倍；FV2：top-k logit 匹配、优势归一化等 OPD 技巧消融收益有限", 11, "start", "bold", DARK)
PX = 860
f.text(PX, y + 6, "专家打分的成本（课文：约 150 token × 48 条）", 12, "start", "bold")
f.text(PX, y + 40, "专家 rollout", 11.5, "start", "bold", RED)
for k in range(30):
    f.rect(PX + 90 + k * 6.6, y + 28, 5, 18, "#F4A3A0", RED, 0.4)
f.text(PX + 90, y + 64, "逐 token 解码约 200 步 + 工具执行与环境等待", 10, "start", color=MUTED)
f.text(PX, y + 98, "批量 prefill", 11.5, "start", "bold", GREEN)
f.rect(PX + 90, y + 86, 40, 18, "#B7E1C2", GREEN, 1, 3)
f.text(PX + 136, y + 100, "1 次前向", 11, "start", "bold", GREEN)
f.text(PX, y + 140, "不需要专家生成轨迹：", 11.5, "start", "bold")
f.text(PX, y + 158, "28 个专家不必各配一套沙箱 / 浏览器 / 终端", 10.5, "start", color=MUTED)
f.text(PX, y + 190, "CISPO 而不是 PPO 裁剪：", 11.5, "start", "bold")
f.text(PX, y + 208, "专家高、学生低的 token 最有价值，r 也最容易越界；", 10.5, "start", color=MUTED)
f.text(PX, y + 226, "PPO 越界清零梯度，CISPO 只把权重截到 1.28", 10.5, "start", "bold", GREEN)

# ================= ④ 路由与权重 =================
Y4 = Y3 + 320
y = f.section(Y4, 490, "④ 采样频率 ≠ 影响力：按有效 token 份额定预算，四个信号决定每个领域该拿多少", "MOPD-03 · MOPD-04")
f.text(48, y + 6, "路由：每条样本只给本域专家打分。三域都按 1/3 采样，进入梯度的 token 份额却是（课文算例）", 12, "start", "bold")
dm = [("数学", 0.7, 160, BLUE), ("JSON", 1.0, 40, ORANGE), ("代码", 0.9, 90, GREEN)]
tot = sum(r * L for _, r, L, _ in dm)
bx = 80
for nm, rho, L, col in dm:
    w_, h_ = 180 * rho, L * 0.8
    f.rect(bx, y + 190 - h_, 180, h_, "#FFFFFF", "#C3C9D3", 1, 2, dash=True)
    f.rect(bx, y + 190 - h_, w_, h_, col, "none", 0, 2, op=0.75)
    f.text(bx + 90, y + 206, f"{nm}：保留率 ρ = {rho:g} × 长度 {L}", 10.5, "middle", "bold", col)
    f.text(bx + w_ / 2, y + 186 - h_ / 2 + 10 if h_ > 30 else y + 180 - h_, f"{rho * L / 3:.1f}", 12, "middle", "bold", "#FFFFFF" if h_ > 30 else col, halo=h_ <= 30)
    bx += 200
f.text(80, y + 40, "面积 = 采样权重 1/3 × 保留率 × 平均有效 token（虚框 = 全部保留）", 10.5, "start", color=MUTED)
f.text(80, y + 236, "入口权重", 11, "start", "bold")
f.stacked(150, y + 224, 440, 18, [(1, BLUE, "1/3"), (1, ORANGE, "1/3"), (1, GREEN, "1/3")], show_pct=False)
f.text(80, y + 266, "实际份额", 11, "start", "bold")
f.stacked(150, y + 254, 440, 18, [(r * L, c, "") for _, r, L, c in dm], show_pct=False)
sh = [r * L / tot for _, r, L, _ in dm]
f.text(600, y + 266, " / ".join(f"{v:.2f}" for v in sh), 11, "start", "bold", RED)
f.text(80, y + 296, "JSON 少拿 16 个百分点：环境失败、打分失败、截断、过滤都会悄悄改份额", 11, "start", "bold", RED)
f.text(80, y + 316, "长轨迹领域在 token 级聚合下贡献更多 token；各域推理力度比例也单独配置", 10.5, "start", color=MUTED)
# 雷达
CX, CY, R = 870, y + 188, 100
axes = ["① 本域提升", "② OOD 系数", "③ token 效率", "④ 吸收难度"]
vals = {"代码专家": ([0.20, 1.0, 1.0, 0.8], GREEN), "JSON 专家": ([0.30, 1.0, 1.2, 0.25], ORANGE)}
mx = [0.30, 1.5, 1.41, 1.0]
for i, a in enumerate(axes):
    ang = math.pi / 2 - i * math.pi / 2
    f.line(CX, CY, CX + R * math.cos(ang), CY - R * math.sin(ang), "#C3C9D3", 1)
    tx, ty_ = CX + (R + 16) * math.cos(ang), CY - (R + 16) * math.sin(ang)
    f.text(tx, ty_ + 4, a, 11, "middle" if i in (0, 2) else ("start" if i == 1 else "end"), "bold")
for g in (0.5, 1.0):
    poly([(CX + R * g * math.cos(math.pi / 2 - i * math.pi / 2), CY - R * g * math.sin(math.pi / 2 - i * math.pi / 2)) for i in range(4)], "none", "#E3E6EB", 0, 1)
for nm, (v, col) in vals.items():
    pts = [(CX + R * v[i] / mx[i] * math.cos(math.pi / 2 - i * math.pi / 2), CY - R * v[i] / mx[i] * math.sin(math.pi / 2 - i * math.pi / 2)) for i in range(4)]
    poly(pts, col, col, 0.18, 2)
f.text(CX - 150, y + 30, "四个信号（课文算例，组合公式为课文自拟）", 12, "start", "bold")
f.text(CX - 150, y + 48, "绿 = 代码专家 · 橙 = JSON 专家（各轴按最大值归一）", 10.5, "start", color=MUTED)
f.text(CX + 70, y + 334, "代码：0.20 × 1.0 × 1.0 × 0.8 = 0.16", 11, "middle", "bold", GREEN)
f.text(CX + 70, y + 354, "JSON：0.30 × 1.0 × 1.2 × 0.25 = 0.09", 11, "middle", "bold", ORANGE)
f.text(CX + 70, y + 378, "目标份额 0.61 : 0.39（保底 f = 0.2）", 11.5, "middle", "bold")
f.text(CX + 70, y + 398, "代码每 prompt token 是 JSON 的 3 倍 → 采样权重 0.34 : 0.66", 11, "middle", "bold", RED)
f.text(CX + 70, y + 416, "JSON 提升更大但学生快学会了，预算让给难吸收的代码", 10.5, "middle", color=MUTED)

# ================= ⑤ Muon 动量 =================
Y5 = Y4 + 510
y = f.section(Y5, 570, "⑤ MOPD 里 Muon 动量 β 从 0.95 降到 0.80：当前梯度占 36%，噪声矩阵少漂一半", "MOPD-05 · MOPD-06")


def coefs(b, K=12):
    return [1 - b * b] + [(1 - b) * b ** (k + 1) for k in range(1, K)]


def var_share(b):
    c0 = (1 - b * b) ** 2
    return c0 / (c0 + b ** 4 * (1 - b) ** 2 / (1 - b * b))


def disp(b, N=100):
    m, tot_ = [0.0] * N, [0.0] * N
    for s in range(N):
        m = [b * v for v in m]
        m[s] += 1 - b
        u = [b * v for v in m]
        u[s] += 1 - b
        nrm = math.sqrt(sum(v * v for v in u))
        tot_ = [t + v / nrm for t, v in zip(tot_, u)]
    return math.sqrt(sum(v * v for v in tot_))


f.text(48, y + 6, "u_{s} = (1−β)g_{s} + βm_{s} = (1−β²)g_{s} + β²m_{s−1}：Nesterov 先展开再正交化，每个历史梯度的系数", 12, "start", "bold")
BX0 = 80
for r, (b, col) in enumerate([(0.95, RED), (0.80, GREEN), (0.50, BLUE)]):
    yy = y + 32 + r * 74
    c = coefs(b)
    f.text(BX0, yy + 30, f"β = {b:.2f}", 12.5, "start", "bold", col)
    for k, v in enumerate(c):
        h = 56 * v / 0.75
        f.rect(BX0 + 80 + k * 22, yy + 56 - h, 16, max(h, 0.8), col, "none", 0, 2, op=1 if k == 0 else 0.45)
    f.text(BX0 + 80 + 12 * 22 + 6, yy + 24, f"当前步线性权重 1−β² = {c[0] * 100:.1f}%", 11, "start", "bold", col)
    lag = sum(k * v for k, v in enumerate(coefs(b, 400)))
    f.text(BX0 + 80 + 12 * 22 + 6, yy + 42, f"方差能量 {var_share(b) * 100:.1f}% · 平均滞后 {lag:.1f} 步", 11, "start", color=MUTED)
f.text(BX0 + 80, y + 262, "← 当前步   更早的梯度 →（每根柱 = 一步）", 10, "start", color=MUTED)
f.text(BX0, y + 284, "同名义 β = 0.80 的 EMA 动量：当前梯度只占 20% 线性权重、36% 方差", 10.5, "start", color=MUTED)
f.text(BX0, y + 302, "0.50：96.4% 但无额外收益；0.80 已约 3 步记忆、仍平均约 5.7 个样本", 10.5, "start", color=MUTED)
# gap 曲线
GX0, GY0, GW, GH = 700, y + 40, 420, 200
f.text(GX0 - 20, y + 30, "gap 曲线（示意形状，平台值为原文图 18 读数）", 12, "start", "bold")
f.line(GX0, GY0 + 20, GX0, GY0 + GH, GRAYC)
f.line(GX0, GY0 + 20, GX0 + GW, GY0 + 20, GRAYC)


def gy(v):
    return GY0 + 20 + (-v) / 0.12 * (GH - 20)


for v in (0, -0.04, -0.08, -0.12):
    f.text(GX0 - 6, gy(v) + 4, f"{v:g}", 9.5, "end", color=MUTED)
    f.line(GX0, gy(v), GX0 + GW, gy(v), "#EEF0F3", 0.8)
c95 = [(GX0 + GW * t / 50, gy(-0.060 - 0.05 * math.exp(-((t - 6) / 4) ** 2) - 0.03 * math.exp(-t / 3))) for t in range(51)]
c80 = [(GX0 + GW * t / 50, gy(-0.048 - 0.04 * math.exp(-t / 6))) for t in range(51)]
c50 = [(GX0 + GW * t / 50, gy(-0.049 - 0.04 * math.exp(-t / 5.5))) for t in range(51)]
polyline(c95, RED, 2.2)
polyline(c80, GREEN, 2.2)
polyline(c50, BLUE, 1.6, dash=True)
f.text(GX0 + GW - 4, gy(-0.060) + 16, "β 0.95 → −0.060", 11, "end", "bold", RED)
f.text(GX0 + GW - 4, gy(-0.048) - 8, "β 0.80 → −0.048（0.50 ≈ 0.80）", 11, "end", "bold", GREEN)
f.text(GX0 + 70, gy(-0.11) + 4, "早期过冲：被惯性推离专家", 10.5, "start", "bold", RED)
f.text(GX0 + GW / 2, GY0 + GH + 16, "MOPD 步数 →（gap 越接近 0 越像专家）", 10, "middle", color=MUTED)
# 位移
DY = y + 330
f.line(60, DY - 8, 1140, DY - 8, "#D5DAE1", 1, dash=True)
f.text(48, DY + 12, "纯噪声随机游走 100 步（Muon 每步走满单位长度，位移只由相邻更新的相关性决定）", 12, "start", "bold")
ds = [(b, disp(b)) for b in (0.95, 0.80, 0.50, 0.0)]
for k, (b, d) in enumerate(ds):
    yy = DY + 30 + k * 30
    col = {0.95: RED, 0.80: GREEN, 0.50: BLUE, 0.0: GRAYC}[b]
    f.text(200, yy + 15, f"β = {b:.2f}" if b else "无动量", 11.5, "end", "bold", col)
    f.rect(210, yy, 8 * d, 20, col, "none", 0, 3, op=0.8)
    f.text(218 + 8 * d, yy + 15, f"{d:.2f}", 11, "start", "bold", col)
f.text(660, DY + 46, f"位移比 0.80 / 0.95 = {ds[1][1] / ds[0][1]:.3f}×（代码复算 = 原文预测）", 13, "start", "bold", GREEN)
f.text(660, DY + 70, "实测 64 个 router 层：0.464× → 这些层确实是噪声主导", 11.5, "start", "bold", DARK)
f.text(660, DY + 96, "梯度 g = μ_{signal} + μ_{bias} + ξ：β 大把噪声 ξ 平均得太干净，", 10.5, "start", color=MUTED)
f.text(660, DY + 114, "弱偏置 μ_{bias} 占比升高，NS 把它推到单位奇异值 → 中性方向相干漂移", 10.5, "start", color=MUTED)
f.text(660, DY + 136, "大动量还放大异步 rollout 滞后；on-policy 下冲过头没人纠正", 10.5, "start", "bold", RED)
f.text(660, DY + 154, "（专家只给学生新访问的状态打分）", 10.5, "start", color=MUTED)

# ================= ⑥ 视界 + 自适应 =================
Y6 = Y5 + 590
y = f.section(Y6, 600, "⑥ 先只训前缀：10–15% 的 GPU 时间补回 ≥80% 差距；整个合并是一个可中途换专家的多阶段流程", "MOPD-07 · MOPD-08")
f.text(48, y + 6, "为什么先短：学生上下文每轮漂一点，专家在尾部的打分系统性偏（课文算例 ε = 0.2）", 12, "start", "bold")
for k in range(7):
    p = 0.8 ** (k + 1)
    h = 90 * p
    f.rect(80 + k * 52, y + 120 - h, 40, h, GREEN if k < 2 else "#F4A3A0", "none", 0, 3)
    f.text(100 + k * 52, y + 116 - h, f"{p:.2f}", 10, "middle", "bold")
    f.text(100 + k * 52, y + 136, f"第{k + 1}轮", 10, "middle", color=MUTED)
f.text(80, y + 156, "上下文仍在专家分布内的概率 0.8^{k}", 10.5, "start", color=MUTED)
f.text(460, y + 46, "前 2 轮 120 token × 真实信号 0.5 = 60", 11.5, "start", "bold", GREEN)
f.text(460, y + 70, "后 5 轮 380 token × 系统偏差 0.3 = 114", 11.5, "start", "bold", RED)
f.stacked(460, y + 84, 300, 18, [(60, GREEN, "信号"), (114, RED, "偏差")])
f.text(460, y + 124, "噪声会平均掉（1/√380 ≈ 0.05），偏差不会：", 10.5, "start", color=MUTED)
f.text(460, y + 142, "token 级聚合下全长训练约 65% 优势来自不可靠的尾部", 10.5, "start", "bold", RED)
# 得分 vs GPU
CX0, CY0, CWW, CHH = 110, y + 196, 560, 250


def cx(t):
    return CX0 + CWW * t / 2.6


def cy(v):
    return CY0 + CHH - CHH * v / 1.1


f.text(48, y + 182, "补回的差距 vs GPU 时间（示意曲线；红点 / 绿点为原文图 19 读数）", 12, "start", "bold")
f.line(CX0, CY0 + CHH, CX0 + CWW, CY0 + CHH, GRAYC)
f.line(CX0, CY0, CX0, CY0 + CHH, GRAYC)
for t, lab in [(0.12, "10–15%"), (0.4, "40%"), (1, "100%"), (2.5, "250%")]:
    f.line(cx(t), CY0 + CHH, cx(t), CY0 + CHH + 5, GRAYC)
    f.text(cx(t), CY0 + CHH + 18, lab, 10, "middle", color=MUTED)
for v, lab in [(0, "0"), (0.8, "80%"), (1.0, "专家")]:
    f.text(CX0 - 6, cy(v) + 4, lab, 10, "end", color=MUTED)
    f.line(CX0, cy(v), CX0 + CWW, cy(v), "#EEF0F3" if v != 1 else "#9AA3B2", 0.8 if v != 1 else 1.2)
st = [(cx(t), cy(min(1.02, 0.8 * (1 - math.exp(-t / 0.05)) / (1 - math.exp(-0.12 / 0.05)) if t <= 0.12 else 0.8 + 0.22 * (1 - math.exp(-(t - 0.12) / 0.1))))) for t in [i / 200 * 1.0 for i in range(201)]]
polyline(st, GREEN, 2.4)
fl = [(cx(t), cy(0.88 * (1 - math.exp(-t / 0.55)))) for t in [i / 200 * 2.6 for i in range(201)]]
polyline(fl, RED, 2.2)
f.rect(cx(0), CY0 + 2, cx(0.12) - cx(0), CHH - 2, "#DFF3E4", "none", 0, 0, op=0.5)
f.text(cx(0.06), CY0 + 16, "前缀", 10, "middle", "bold", GREEN)
f.dot(cx(0.12), cy(0.8), 5, GREEN, GREEN)
f.text(cx(0.12) + 10, cy(0.8) + 18, "≥ 80% 差距", 11, "start", "bold", GREEN)
f.dot(cx(0.4), cy(1.0), 5, GREEN, GREEN)
f.text(cx(0.4) + 6, cy(1.0) - 10, "40% 预算接近 / 略超专家", 11, "start", "bold", GREEN)
f.text(cx(0.42), cy(1.0) + 22, "前缀收敛后按领域决定是否扩到全长", 10, "start", color=GREEN)
f.dot(cx(2.5), cy(0.88 * (1 - math.exp(-2.5 / 0.55))), 5, RED, RED)
f.text(cx(2.5) - 8, cy(0.88) + 30, "全长 2.5× 算力仍低于专家", 11, "end", "bold", RED)
f.text(CX0 + 8, CY0 + CHH + 38, "绿 = 先截断前缀（学生 rollout 与专家打分都截断）再扩展 · 红 = 一开始就全长", 10.5, "start", color=MUTED)
# 自适应工作流
AX, AY = 730, y + 196
f.text(AX, y + 182, "自适应工作流：每阶段选配置 → 训 → 看信号 → 切换", 12, "start", "bold")
steps = [("选：学生初始化 · 激活专家集 · 数据 · 视界 · 领域权重", "purple"), ("训：MOPD 若干步（专家只做前向打分）", "idx"),
         ("看：benchmark · 对专家 gap · 轨迹留存率 · 各域有效 token", "norm")]
for k, (nm, kd) in enumerate(steps):
    sy = AY + 14 + k * 64
    f.box(AX, sy, 360, 38, kd, 8)
    f.text(AX + 180, sy + 24, nm, 10.5, "middle", "bold")
    if k < 2:
        f.arrow(AX + 180, sy + 38, AX + 180, sy + 62, INK, 1.4)
f.path(f"M{AX + 360} {AY + 161} C {AX + 410} {AY + 161}, {AX + 410} {AY + 33}, {AX + 362} {AY + 33}", PURPLE, 1.6)
f.arrow(AX + 368, AY + 33, AX + 361, AY + 33, PURPLE, 1.6)
f.text(AX + 398, AY + 101, "切换", 11.5, "start", "bold", PURPLE)
f.text(AX, AY + 230, "切换 = 刷新数据配比 / 调采样权重 / 扩视界 / 细化优化设置", 10.5, "start", color=MUTED)
f.text(AX, AY + 256, "专家可热插拔：新训或升级的专家在阶段之间加入 / 替换，", 10.5, "start", "bold", GREEN)
f.text(AX, AY + 274, "学生与优化器状态不用从头来", 10.5, "start", "bold", GREEN)
for k in range(10):
    col = GRAYC if k < 5 else GREEN
    f.rect(AX + k * 30, AY + 290, 26, 16, col, "none", 0, 3, op=0.7)
f.line(AX + 5 * 30 - 2, AY + 284, AX + 5 * 30 - 2, AY + 312, RED, 1.8)
f.text(AX + 310, AY + 303, "第 6 步换入（课文）", 10, "start", color=MUTED)

# ================= ⑦ 对比 =================
Y7 = Y6 + 620
y = f.section(Y7, 420, "⑦ 和前人比：同样要把 3 个领域的本事合进一个学生", "RL-01 · MOPD-01")
CMP = [("多任务混合 RL", "一个策略、一套超参", "mix"), ("Model merging", "Task Arithmetic / TIES 2023：权重层面合并", "merge"),
       ("On-policy 蒸馏", "GKD 2024 / Thinking Machines 2025：学生采样、1 个老师逐 token 打分", "opd"),
       ("M4 MOPD", "28 个老师 + 路由 + 四信号权重 + 视界扩展", "mopd")]
for k, (nm, who, kind) in enumerate(CMP):
    yy = y + 6 + k * 82
    if kind == "mopd":
        f.rect(40, yy - 6, W - 80, 78, "#F0FAF2", GREEN, 1.6, 8)
    f.text(56, yy + 18, nm, 13, "start", "bold", GREEN if kind == "mopd" else INK)
    f.text(56, yy + 38, who, 10, "start", color=MUTED)
    gx = 470
    if kind == "mix":
        f.arrow(gx, yy + 50, gx + 90, yy + 50, BLUE, 2)
        f.arrow(gx, yy + 50, gx + 90 * math.cos(1.875), yy + 50 - 40 * math.sin(1.875), ORANGE, 2)
        f.text(gx + 110, yy + 30, "梯度夹角 > 90°（cos −0.3）：本域只前进 0.35", 11.5, "start", "bold", RED)
        f.text(gx + 110, yy + 50, "长度惩罚等超参只能取折中", 11, "start", color=MUTED)
    elif kind == "merge":
        for j, sg in enumerate(["+", "−", "+"]):
            f.rect(gx + j * 26, yy + 18, 22, 22, ["#DCEBFA", "#FDEBD3", "#DFF3E4"][j], [BLUE, ORANGE, GREEN][j], 1, 3)
            f.text(gx + 11 + j * 26, yy + 34, sg, 13, "middle", "bold")
        f.text(gx + 92, yy + 34, "→ 平均 ≈ +⅓", 11.5, "start", "bold", RED)
        f.text(gx + 200, yy + 26, "同一参数上三个任务向量符号打架，平均后被抵消；", 11, "start", color=MUTED)
        f.text(gx + 200, yy + 44, "不训练、不看学生会走到哪些状态", 11, "start", color=MUTED)
    elif kind == "opd":
        card(gx, yy + 10, 60, 34, "idx", "学生", 11)
        f.arrow(gx + 62, yy + 27, gx + 110, yy + 27, INK, 1.4)
        card(gx + 112, yy + 10, 60, 34, "gray", "老师", 11)
        f.text(gx + 190, yy + 24, "GKD：每个位置要整行 logits，297 KB / token", 11, "start", "bold", RED)
        f.text(gx + 190, yy + 44, "TM：采样 token，但只有 1 个老师、一套任务", 11, "start", color=MUTED)
    else:
        card(gx, yy + 10, 60, 34, "idx", "学生", 11)
        f.arrow(gx + 62, yy + 27, gx + 92, yy + 27, INK, 1.4)
        card(gx + 94, yy + 10, 50, 34, "purple", "路由", 11)
        xx = gx + 160
        for d, n, col in DOMS:
            for j in range(n):
                f.rect(xx, yy + 14, 7, 26, col, "none", 0, 1, op=0.85)
                xx += 9
        f.text(xx + 10, yy + 24, "4 B / token · 专家 prefill", 11, "start", "bold", GREEN)
        f.text(xx + 10, yy + 44, "> 97% token 有效 · 可热插拔", 11, "start", "bold", GREEN)
f.text(56, y + 346, "共同前提：所有专家从同一个 SFT 起点出发（MOPD 的学生与权重合并的任务向量都依赖它）", 11, "start", color=MUTED)

# ================= 账本 =================
LY = Y7 + 440
f.box(30, LY, W - 60, 82, "gray", 10)
f.text(48, LY + 26, "账本", 14, "start", "bold")
f.text(48, LY + 50, "28 专家 = 9 + 6 + 4 + 2 + 2 + 1 + 2 + 2 · Δ 只算采样 token（4 B vs 297 KB）· > 97% token 有效 · β 0.95 → 0.80：36% / 74%，位移 0.466×（实测 0.464×）", 11.5)
f.text(48, LY + 70, "gap 平台 −0.060 → −0.048 · 前缀 10–15% GPU 补 ≥ 80%，40% 接近专家，全长 2.5× 仍低于专家 · c^{±} = 1、四信号公式与小算例为课文取值", 11.5, color=MUTED)
f.h = LY + 100
print(f.save(Path(__file__).with_name("m4-p3.svg")))

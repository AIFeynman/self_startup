"""A3 位置编码与 MoE。数字照抄 map.json（A.5.1–A.5.5、A.6.1–A.6.7）；
RoPE 圈数、YaRN/NTK 逐维缩放、温度乘子、M4 每层专家参数用 Python 算（d_h = 128、θ = 10⁴、L = 4,096、s = 8 为示意取值）。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"
f, y = start("A3", "贯穿例子：同一个 token 的 q 向量——先带上位置（RoPE，4K 训 → 32K 用），再路由到专家（M4：384 选 4 + 1 共享）")
y = system_panel(f, y, "A3")

# ---------------- ② RoPE 怎么做 ----------------
H2 = 630
y0 = y
y = f.section(y, H2, "② RoPE：每两维按位置转 m·ω_{i}，点积只剩距离；低频维在 4K 内转不满一圈，外推就见到没见过的角度", "A.5.1 · A.5.2 · A.5.3")
# 行 1：d=8 的 q，4 对各转多少
f.text(60, y + 8, "q（d = 8 → 4 对，θ = 10⁴）放在位置 m = 3：第 i 对转 m·ω_{i}，ω_{i} = θ^{−2i/d}", 12.5, "start", "bold")
base = 0.5
for i in range(4):
    w = 1e4 ** (-2 * i / 8)
    cx = 110 + i * 132
    cy = y + 92
    ang = base + 3 * w
    f.plane(cx, cy, 42, [(base, 0.9, GRAY, ""), (ang, 0.9, ORANGE, "")])
    f.text(cx, cy + 62, f"第 {i} 对 ω = {w:g}", 11, "middle", "bold", ORANGE if i == 0 else INK)
    f.text(cx, cy + 77, f"转 {3 * w:g} rad", 10.5, "middle", color=MUTED)
f.text(60, y + 196, "灰 = 原向量，橙 = 转后；前面的维转得快（高频），后面的几乎不动（低频）", 11, color=MUTED)
# 相对位置
RX = 640
f.line(RX - 22, y + 4, RX - 22, y + 200, "#D5DAE1", 1, dash=True)
f.text(RX, y + 8, "点积只看 m − n：两组位置，夹角一样", 12.5, "start", "bold")
for j, (m, n) in enumerate([(3, 1), (12, 10)]):
    cx, cy = RX + 80 + j * 230, y + 92
    f.plane(cx, cy, 42, [(m % (2 * math.pi), 0.9, ORANGE, "q"), (n % (2 * math.pi), 0.9, BLUE, "k")])
    f.text(cx, cy + 62, f"q 在 m = {m}，k 在 n = {n}", 11, "middle", "bold")
    f.text(cx, cy + 77, "夹角 = 2ω", 10.5, "middle", color=MUTED)
f.verdict(RX, y + 196, True, "(R_{m}q)ᵀ(R_{n}k) = qᵀR_{n−m}k：相对位置写进注意力，V 不受影响", 11.5)

# 行 2：64 对转几圈
d, th, L = 128, 1e4, 4096
turns = [L * th ** (-2 * i / d) / (2 * math.pi) for i in range(64)]
unseen = {i for i, t in enumerate(turns) if t < 1}
ry = y + 234
f.line(50, ry - 14, 1150, ry - 14, "#D5DAE1", 1, dash=True)
f.text(60, ry + 6, f"训练长度 L = 4,096 内，d_{{h}} = 128 的 64 对各转几圈（深浅 = log 圈数）", 12.5, "start", "bold")
vals = [math.log10(t) + 1.2 for t in turns]
f.cells(60, ry + 24, vals, cw=13, ch=26, color=(224, 137, 58), vmax=max(vals), hot=unseen)
f.text(60, ry + 66, f"第 0 对：{turns[0]:.0f} 圈", 10.5, "start", "bold", ORANGE)
f.text(60 + 64 * 14, ry + 66, f"第 63 对：{turns[-1]:.3f} 圈", 10.5, "end", "bold", RED)
f.text(60 + 46 * 14, ry + 84, f"红框 {len(unseen)} 对转不满 1 圈", 11, "start", "bold", RED)
f.text(60, ry + 84, "外推到 32K：这些维出现训练没见过的角度 → 崩", 11, "start", "bold", RED)
f.text(60, ry + 104, "θ 调大（ABF：10⁴ → 5×10⁵–10⁶）= 低频维转得更慢；改 θ 后要继续训练", 10.5, color=MUTED)
f.text(60, ry + 122, "minimind：θ = 10⁶、32,768 个位置", 10.5, color=MUTED)

# 行 2 右：ALiBi / NoPE 掩码
AX = 990
f.text(AX - 20, ry + 6, "另两种给法（8 个 token）", 12, "start", "bold")
for j, (nm, kind) in enumerate([("ALiBi：−m·|i−j|", "alibi"), ("NoPE：只有因果掩码", "nope")]):
    gx, gy = AX - 20 + j * 92, ry + 24
    for i in range(8):
        for k in range(8):
            if k > i:
                continue
            a = 1 - 0.11 * (i - k) if kind == "alibi" else 0.55
            f.rect(gx + k * 9, gy + i * 9, 8, 8, BLUE, "none", 0, 0, op=max(0.08, a))
    f.text(gx + 36, gy + 88, nm.split("：")[0], 10.5, "middle", "bold", BLUE)
f.text(AX - 20, ry + 130, "ALiBi：logit 减 m·|i−j|", 10, "start", color=MUTED)
f.text(AX - 20, ry + 150, "ALiBi 训 1K 测 2K 困惑度不升", 10.5, "start", "bold", GREEN)

# 行 3：Partial RoPE + Rotary-Free V
py = y + 410
f.line(50, py - 12, 1150, py - 12, "#D5DAE1", 1, dash=True)
f.text(60, py + 8, "M4 Partial RoPE：每头 256 维里只转 64 维（32 对频率），V 只取不转的 192 维", 12.5, "start", "bold")
sc = 2.4
for k_, (nm, n_r, n_n) in enumerate([("k_{j}", 64, 192), ("v_{j}", 0, 192)]):
    yy = py + 26 + k_ * 40
    f.text(92, yy + 17, nm, 13, "end", "bold")
    x = 100
    if n_r:
        f.rect(x, yy, n_r * sc, 24, ORANGE, ORANGE, 1, 0, op=0.75)
        f.text(x + n_r * sc / 2, yy + 16, "R_{j}c^{R} 64 维", 10.5, "middle", "bold", "#fff", halo=False)
        x += n_r * sc
    else:
        x += 64 * sc
        f.rect(100, yy, 64 * sc, 24, "#FFFFFF", "#C3C9D3", 1, 0, dash=True)
        f.text(100 + 32 * sc, yy + 16, "不要旋转的部分", 10, "middle", color=MUTED)
    f.rect(x, yy, n_n * sc, 24, *KIND["ffn"], 1.2)
    f.text(x + n_n * sc / 2, yy + 16, "c^{N} 192 维：无位置，只做内容匹配", 10.5, "middle", "bold", BLUE)
TX = 760
f.text(TX, py + 36, "V 带旋转时要 VO-RoPE 在输出端反旋转", 11.5, "start", "bold")
f.text(TX, py + 54, "BF16 下 j = i 配对通道误差：", 11, color=MUTED)
for k_, (nm, v, c) in enumerate([("VO-RoPE", 7.6e-2, RED), ("rotary-free", 1.4e-3, GREEN)]):
    yy = py + 64 + k_ * 24
    f.text(TX + 90, yy + 13, nm, 11, "end")
    w_ = 30 * (math.log10(v) + 4)
    f.rect(TX + 96, yy + 2, w_, 14, c, "none", 0, 3)
    f.text(TX + 102 + w_, yy + 14, f"{v:.1e}", 11, "start", "bold", c)
f.text(TX, py + 126, "（对数轴；FP8 下 0.97 vs 2.2e-2）", 10, color=MUTED)
f.text(60, py + 126, "出界的只有低频旋转通道，192 个无位置通道不受影响 → partial（8/32 对）直接外推 ppl 比 full 低", 10.5, color=MUTED)
f.text(60, py + 146, "文本与视觉共用一条 1D 位置轴；不增加 KV", 10.5, color=MUTED)
y = y0 + H2 + 20

# ---------------- ③ 外推：PI / NTK / YaRN ----------------
H3 = 440
y0 = y
y = f.section(y, H3, "③ 4K 训、32K 用（s = 8）：PI 每维都压 8 倍，NTK 高频不压低频压，YaRN 按圈数分三段", "A.5.4 · A.5.5")
s = 8
CX, CY, CW, CH = 120, y + 30, 520, 210
f.rect(CX, CY, CW, CH, "#FFFFFF", "#C3C9D3", 1)
for v_ in [1, 0.5, 0.25, 0.125]:
    yy = CY + CH * (-math.log2(v_)) / 3
    f.line(CX, yy, CX + CW, yy, "#E3E6EB", 0.8)
    f.text(CX - 6, yy + 4, f"×{v_:g}" if v_ < 1 else "×1 不改", 10, "end", color=MUTED)
f.text(CX - 6, CY - 10, "频率缩放 ω′/ω", 10.5, "end", "bold")
f.text(CX + CW / 2, CY + CH + 30, "第 i 对（0 = 高频 → 63 = 低频）", 10.5, "middle", color=MUTED)
for i_ in [0, 16, 32, 48, 63]:
    f.text(CX + CW * i_ / 63, CY + CH + 14, str(i_), 9.5, "middle", color=MUTED)


def pts(fn):
    return " ".join(f"{'M' if i == 0 else 'L'}{CX + CW * i / 63:.1f} {CY + CH * (-math.log2(fn(i))) / 3:.1f}" for i in range(64))


ntk = lambda i: s ** (-2 * i / (d - 2))
alpha, beta = 1, 32


def yarn(i):
    r = turns[i]
    g = min(1, max(0, (r - alpha) / (beta - alpha)))
    return (1 - g) / s + g


f.path(pts(lambda i: 1 / s), RED, 2.2)
f.path(pts(ntk), BLUE, 2.2)
f.path(pts(yarn), GREEN, 2.6)
i32 = max(i for i in range(64) if turns[i] >= beta)
i1 = min(unseen)
for ii, lab in [(i32, "r = 32 圈"), (i1, "r = 1 圈")]:
    xx = CX + CW * ii / 63
    f.line(xx, CY, xx, CY + CH, GREEN, 1, dash=True)
    f.text(xx, CY - 6, lab, 10, "middle", "bold", GREEN)
f.text(CX + 8, CY + CH - 10, "PI：m → m·L/L′，全部 ×1/8", 11, "start", "bold", RED)
f.text(CX + CW * 0.62, CY + CH * 0.5, "NTK：θ′ = θ·s^{d/(d−2)}", 11, "start", "bold", BLUE)
f.text(CX + 8, CY + CH * 0.75, "YaRN（绿）：r > 32 不插，r < 1 全插", 11, "start", "bold", GREEN)
# 右侧：数字
RX = 700
f.text(RX, y + 30, "代价和收益（材料原数）", 12.5, "start", "bold")
rows3 = [("PI", "伤高频局部分辨率；1,000 步微调扩到 32K", RED),
         ("NTK-aware", "保高频，免训练扩 2–4×；Dynamic NTK 按 L_{cur}/L 定 s", BLUE),
         ("YaRN", "0.1% 预训练数据微调扩到 128K", GREEN),
         ("LongRoPE", "进化搜索逐维缩放，扩到 2048K", PURPLE),
         ("Llama 3.1", "分段 rope scaling，factor 8 → 128K", DARK)]
for k_, (nm, s_, c) in enumerate(rows3):
    yy = y + 54 + k_ * 24
    f.text(RX + 82, yy, nm, 11.5, "end", "bold", c)
    f.text(RX + 92, yy, s_, 11)
f.text(RX, y + 192, "YaRN 还给 logit 乘温度 1/t = (0.1·ln s + 1)²（补熵稀释）", 12, "start", "bold")
for k_, s_ in enumerate([8, 16, 43]):
    v = (0.1 * math.log(s_) + 1) ** 2
    yy = y + 206 + k_ * 24
    f.text(RX + 82, yy + 13, f"s = {s_}" + ("（1M）" if s_ == 43 else ""), 11, "end")
    f.rect(RX + 90, yy + 2, 120 * v, 15, GREEN, "none", 0, 3, op=0.8)
    f.text(RX + 96 + 120 * v, yy + 14, f"×{v:.2f}", 11, "start", "bold", GREEN)
f.text(RX, y + 296, "M4（MSA2 稀疏注意力）的两处改动：", 12, "start", "bold", DARK)
f.verdict(RX, y + 318, False, "删掉温度：top-k 预算固定，熵上界 ln(k) 不随长度涨", 11.5)
f.verdict(RX, y + 340, True, "Main 与 Index 两分支共享同一张缩放频率表", 11.5)
f.text(RX, y + 358, "1M 时 indexer 在 65,536 个候选块里硬选 top-k，分数一偏答案块就落选", 10.5, color=MUTED)
f.text(60, y + 290, "三种方法只差在「改哪些频率」：全改 / 平滑过渡 / 按圈数分段；PI、NTK 满足结合律，YaRN 的 ramp 不满足", 10.5, color=MUTED)
f.text(60, y + 310, "α = 1、β = 32 圈是 YaRN 原设定；曲线按本图 d_{h} = 128、θ = 10⁴、L = 4,096 算出", 10.5, color=MUTED)
y = y0 + H3 + 20

# ---------------- ④ MoE 路由 ----------------
H4 = 440
y0 = y
y = f.section(y, H4, "④ MoE 路由：sigmoid 打分 + 偏置挑专家，门控只用原分数；384 个专家只亮 4 个 + 1 个共享", "A.6.1 · A.6.5 · A.6.6")
f.text(60, y + 8, "一个 token、8 个专家、top-2（示意数）", 12.5, "start", "bold")
sv = [0.675, 0.66, 0.35, 0.575, 0.2, 0.45, 0.3, 0.15]
bv = [0, -0.1, 0, 0, 0.05, 0, 0, 0]
sb = [round(a + b, 3) for a, b in zip(sv, bv)]
top_nb = sorted(range(8), key=lambda i: -sv[i])[:2]
top = sorted(range(8), key=lambda i: -sb[i])[:2]
f.rect(62, y + 40, 16, 120, *KIND["emb"], 1.4)
f.text(70, y + 176, "x", 13, "middle", "bold")
f.trap(92, y + 100, 70, 110, 60, "gray", "W_{r}")
f.text(127, y + 172, "d × E", 10, "middle", color=MUTED)
LX = 300
labels = [("s = σ(W_{r}x)", sv, "attn", set(top_nb)), ("偏置 b", bv, "purple", set()), ("s + b", sb, "attn", set(top))]
for r_, (nm, vals_, kind, hot) in enumerate(labels):
    yy = y + 40 + r_ * 44
    f.text(LX - 8, yy + 18, nm, 11.5, "end", "bold")
    f.vec(LX, yy, vals_, kind=kind, cell=40, hot=hot, fmt="{:g}")
f.arrow(165, y + 100, 226, y + 62, INK, 1.3)
for e in range(8):
    f.text(LX + e * 40 + 20, y + 32, f"E{e}", 9.5, "middle", color=MUTED)
f.text(LX + 330, y + 62, "无偏置 top-2：E0、E1", 10.5, "start", color=MUTED)
f.text(LX + 330, y + 106, "E1 过载 → b_{1} = −0.1", 10.5, "start", "bold", PURPLE)
f.text(LX + 330, y + 150, "加偏置后 top-2：E0、E3", 10.5, "start", "bold", RED)
gs = [sv[i] / sum(sv[j] for j in top) for i in top]
gy = y + 196
f.text(60, gy + 4, "门控只用原分数 s 在选中专家上重归一化：", 12, "start", "bold")
f.text(60, gy + 26, f"g_{{0}} = {sv[0]}/({sv[0]}+{sv[3]}) = {gs[0]:.3f}　g_{{3}} = {gs[1]:.3f}", 12, "start", "bold", GREEN)
f.verdict(60, gy + 50, False, "偏置漏进门控是头号 bug（b 只管选谁）", 11.5)
f.text(60, gy + 70, "b 不经反向传播：按负载计数调，过载减、欠载增（DeepSeek-V3 固定步长 u = 0.001）", 10.5, color=MUTED)
# 专家与输出
EX = 420
for e in range(8):
    xx = EX + e * 30
    on = e in top
    f.rect(xx, gy + 98, 24, 40, *(KIND["ffn"] if on else KIND["gray"]), 1.6 if on else 0.8, 3)
    f.text(xx + 12, gy + 123, f"E{e}", 9.5, "middle", "bold" if on else "normal", BLUE if on else MUTED)
f.rect(EX + 8 * 30 + 14, gy + 98, 40, 40, *KIND["idx"], 1.6, 3)
f.text(EX + 8 * 30 + 34, gy + 123, "共享", 10, "middle", "bold", GREEN)
f.plus(EX + 8 * 30 + 90, gy + 118)
f.arrow(EX + 8 * 30 + 56, gy + 118, EX + 8 * 30 + 78, gy + 118, INK, 1.2)
f.arrow(EX + 8 * 30 + 102, gy + 118, EX + 8 * 30 + 128, gy + 118, INK, 1.2)
f.rect(EX + 8 * 30 + 130, gy + 98, 14, 40, *KIND["emb"], 1.4)
f.text(EX + 8 * 30 + 137, gy + 152, "y", 12, "middle", "bold")
f.text(60, gy + 124, "y = Σ g_{e}·FFN_{e}(x) + 共享(x)", 12, "start", "bold")
f.text(60, gy + 146, "共享专家每个 token 都过，放通识；Qwen3-MoE 去掉了它", 10.5, color=MUTED)
# 右：总参 vs 激活
MX = 820
f.line(MX - 20, y + 4, MX - 20, y + 370, "#D5DAE1", 1, dash=True)
f.text(MX, y + 8, "M4 每层 385 个专家（384 路由 + 1 共享）", 12, "start", "bold")
for k_ in range(385):
    r_, c_ = divmod(k_, 35)
    lit = k_ in (3, 77, 190, 301)
    sh = k_ == 384
    f.rect(MX + c_ * 9, y + 24 + r_ * 9, 8, 8, GREEN if sh else (BLUE if lit else "#E5E7EB"), "none", 0, 1)
f.text(MX, y + 140, "蓝 = 本 token 选中的 4 个，绿 = 共享", 10.5, color=MUTED)
pe = 3 * 7168 * 5120
f.text(MX, y + 164, f"每专家 3 × 7,168 × 5,120 ≈ {pe / 1e6:.0f}M 参数（SwiGLU 估算）", 10.5)
f.stacked(MX, y + 178, 315, 20, [(385 * pe, "#C3C9D3", f"总 {385 * pe / 1e9:.1f}B"), (0.001, BLUE, "")], show_pct=False)
f.rect(MX, y + 204, 315 * 5 / 385, 20, BLUE)
f.text(MX + 315 * 5 / 385 + 6, y + 219, f"激活 {5 * pe / 1e9:.2f}B（5/385）", 11, "start", "bold", BLUE)
f.text(MX, y + 250, "E 只涨总参，k 才涨激活", 12, "start", "bold", DARK)
f.text(MX, y + 272, "热点上限 E/k：M4 = 96，课程 = 8", 11)
f.text(MX, y + 292, "DeepSeek-V3：1 共享 + 256 路由 top-8", 11)
f.text(MX, y + 312, "minimind-3-moe：4 专家 top-1，198M / 64M", 11)
f.text(MX, y + 332, "细粒度：宽 ÷m、个数和 k 各 ×m，组合数暴增", 10.5, color=MUTED)
y = y0 + H4 + 20

# ---------------- ⑤ 负载均衡 ----------------
H5 = 560
y0 = y
y = f.section(y, H5, "⑤ 负载均衡：16 个 token 分给 4 个专家，丢 token、加损失、调偏置、专家挑 token 四种办法", "A.6.2 · A.6.3 · A.6.4 · A.6.6 · A.6.7")
cols5 = [("不均衡 token-choice", [10, 3, 2, 1], None, RED),
         ("固定容量 C = 1.0×1×16/4 = 4", [10, 3, 2, 1], 4, ORANGE),
         ("aux loss / 偏置", [5, 4, 4, 3], None, BLUE),
         ("Expert-Choice c = 4", [4, 4, 4, 4], None, GREEN)]
BW = 26
for c, (nm, loads, cap, col) in enumerate(cols5):
    bx = 70 + c * 270
    base_y = y + 200
    f.text(bx, y + 14, nm, 12, "start", "bold", col)
    for e, n in enumerate(loads):
        xx = bx + e * (BW + 14)
        for t in range(n):
            dropped = cap is not None and t >= cap
            ty = base_y - (t + 1) * 14
            f.rect(xx, ty, BW, 12, "#FFFFFF" if dropped else col, RED if dropped else "none", 1.2 if dropped else 0, 2, op=0.85)
            if dropped:
                f.line(xx + 3, ty + 2, xx + BW - 3, ty + 10, RED, 1)
        f.text(xx + BW / 2, base_y + 14, f"E{e}", 10, "middle", color=MUTED)
        f.text(xx + BW / 2, base_y - n * 14 - 5, str(n), 10, "middle", "bold", col)
    if cap:
        f.line(bx - 4, base_y - cap * 14, bx + 4 * (BW + 14), base_y - cap * 14, RED, 1.2, dash=True)
        f.text(bx + 4 * (BW + 14) - 10, base_y - cap * 14 - 6, "容量 4", 10, "end", "bold", RED)
tx_ = [("✗ E0 收 10 个，EP 等最慢那张卡", "MaxVio 1.765（冒烟 8 专家 top-2）"),
       ("✗ 6 个 token 被丢，只走残差", "cf 常取 1.0–1.25；MegaBlocks 免丢且快 40%"),
       ("L_{aux} = α·E·Σf_{i}P_{i}：均衡 1.0，全塌 3.6", "MaxVio：Switch aux 0.209，偏置 0.124"),
       ("✓ 每专家正好 4 个，不用 aux", "✗ 因果文本偷看未来：整序列 57%，跨块 15%")]
for c, (a, b) in enumerate(tx_):
    bx = 70 + c * 270
    f.text(bx - 6, y + 236, a, 10.5, "start", "bold", RED if a.startswith("✗") else (GREEN if a.startswith("✓") else BLUE))
    f.text(bx - 6, y + 254, b, 10, "start", color=RED if b.startswith("✗") else MUTED)
# 视觉 token 热点
vy = y + 282
f.line(50, vy - 10, 1150, vy - 10, "#D5DAE1", 1, dash=True)
f.text(60, vy + 10, "M4 视觉块：同图 token 余弦约 0.997，token-choice 会一起挤进同一个专家", 12.5, "start", "bold")
seq = ["t", "t", "v", "v", "v", "v", "v", "v", "t", "t"]
for side, (nm, col) in enumerate([("token-choice", RED), ("块级 Expert-Choice", GREEN)]):
    ox = 70 + side * 560
    sy_, ey_ = vy + 46, vy + 140
    f.text(ox, vy + 36, nm, 11.5, "start", "bold", col)
    for k_, tk in enumerate(seq):
        f.rect(ox + k_ * 26, sy_, 22, 20, *(KIND["purple"] if tk == "v" else KIND["emb"]), 1, 3)
        f.text(ox + k_ * 26 + 11, sy_ + 14, "图" if tk == "v" else "文", 9.5, "middle", "bold")
    for e in range(4):
        f.rect(ox + 20 + e * 62, ey_, 44, 22, *KIND["ffn"], 1.2, 3)
        f.text(ox + 42 + e * 62, ey_ + 15, f"E{e}", 10, "middle", "bold", BLUE)
    for k_, tk in enumerate(seq):
        if tk != "v":
            continue
        tgt = 0 if side == 0 else (k_ - 2) % 4
        f.line(ox + k_ * 26 + 11, sy_ + 20, ox + 42 + tgt * 62, ey_, col, 1)
    f.text(ox + 290, sy_ + 14, "视觉最大负载 3.64–3.99×（上限 4）" if side == 0 else "视觉最大负载 = 1.0×，热点率 0", 11, "start", "bold", col)
    f.text(ox + 290, sy_ + 34, "热点率 22–24%" if side == 0 else "块内本就双向：无因果泄漏", 10.5, "start", color=MUTED)
    f.text(ox + 290, sy_ + 54, "序列 MaxVio 0.54–0.84" if side == 0 else "c_{B} = min(⌈k|B|/E⌉, |B|)，序列 MaxVio 0.21", 10.5, "start", color=MUTED)
f.text(60, vy + 186, "只让文本 token 驱动偏置与 aux 统计：val 文本 MaxVio 0.145 vs 含视觉 0.538", 11, "start", "bold", DARK)
f.text(60, vy + 206, "再留小 α 的文本 aux 兜底；α 太大伤 loss（α = 1e-2 时 val loss 0.489，α = 1e-4 时 0.449）", 10.5, "start", color=MUTED)
y = y0 + H5 + 20

# ---------------- ⑥ 对比 ----------------
rows6 = [("V 的位置处理", "VO-RoPE 反旋转", 7.6e-2, "Rotary-Free V", 1.4e-3, "BF16 j = i 误差", True),
         ("视觉块路由", "token-choice", 3.99, "块级 EC", 1.0, "视觉最大负载 ×公平份额", False),
         ("负载均衡", "Switch aux loss", 0.209, "偏置法", 0.124, "冒烟 val 文本 MaxVio", False),
         ("均衡统计口径", "含视觉 token", 0.538, "只算文本", 0.145, "val 文本 MaxVio（块级 EC 下）", False),
         ("偏置步长", "固定小步长", 100, "有界计数器", 61, "分布突变后恢复步数（>100 vs 61）", False),
         ("EC 作用范围", "整序列 EC", 57, "双向块内 EC", 0.0, "偷看未来的位置 %", False)]
H6 = 92 + len(rows6) * 46
y0 = y
y = f.section(y, H6, "⑥ 经典 vs 新做法：同一指标，一行一个数（灰红 = 旧，绿 = 新；条长按行内最大值）", "A.5.3 · A.6.2 · A.6.4 · A.6.6 · A.6.7")
for k_, (topic, a, va, b, vb, metric, logs) in enumerate(rows6):
    yy = y + 6 + k_ * 46
    f.text(60, yy + 16, topic, 12, "start", "bold")
    f.text(60, yy + 34, metric, 10, "start", color=MUTED)
    mx = max(va, vb)
    for j, (nm, v, c) in enumerate([(a, va, RED), (b, vb, GREEN)]):
        frac = (math.log10(v) + 4) / (math.log10(mx) + 4) if logs else v / mx
        bx = 330 + j * 420
        f.text(bx, yy + 14, nm, 11, "start", "bold", c)
        f.rect(bx, yy + 20, max(2, 260 * frac), 14, c, "none", 0, 3, op=0.8)
        f.text(bx + max(2, 260 * frac) + 6, yy + 32, (">100" if v == 100 else f"{v:g}"), 11.5, "start", "bold", c)
f.text(60, y + 14 + len(rows6) * 46, "第一行为对数轴；其余线性。数字均为 M4 课程或原文实测，不是同一实验", 10, color=MUTED)
y = y0 + H6 + 20

y = lineage_panel(f, y, "A3", "⑦")
finish(f, y, "A3", "账本：d_{h} 128、θ 10⁴、L 4K 时 18/64 对转不满 1 圈（算出）· s = 8；YaRN α 1、β 32 · 温度 ×1.46/1.63/1.89 · M4 RoPE 64/256，V 192 维 · 误差 7.6e-2 → 1.4e-3 · 每层专家 42.4B、激活 0.55B（估算）· 门控与 16 token 负载为示意 · MaxVio 1.765/0.209/0.124 · 视觉负载 3.99× → 1.0×")

"""示例：LoRA 一张图（演示 figkit 的主要画法）。运行：python example_lora.py <输出目录>
数字：7B 模型 d = 4,096、32 层，每层 q/v 投影各加 r = 8 的 LoRA；显存按 BF16 权重 + FP32 Adam 估算（标“估算”）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, RED, Fig  # noqa: E402

d, r, L = 4096, 8, 32
full_p, lora_p = d * d, 2 * d * r
f = Fig(1200, 1310, "LoRA：冻住 W，只训练旁路的两个小矩阵 A、B", f"例子：7B 模型 d = {d:,}、{L} 层，在 q / v 投影上加 r = {r} 的 LoRA")

# ① 怎么做：前向数据流 + 梯度往哪流 + 数值例子
y = f.section(96, 540, "① 怎么做：W 冻住不动，旁边加一条 4,096 → 8 → 4,096 的小支路，两路输出相加", "LoRA-01")
cu, cl = y + 70, y + 240
f.rect(62, y + 85, 18, 140, *KIND["emb"], 1.4)
f.text(71, y + 76, "x", 14, "middle", "bold")
f.text(71, y + 242, "[4,096]", 10, "middle", color=MUTED)
f.arrow(80, y + 120, 148, cu)
f.arrow(80, y + 190, 148, cl)
f.grid(150, cu - 60, 120, 120, "gray", 4, 4)
f.text(210, cu - 4, "W", 16, "middle", "bold")
f.text(210, cu + 16, "4,096 × 4,096", 10.5, "middle", color=MUTED)
f.text(210, cu + 80, "✗ 冻结：不求梯度、不存 Adam", 11, "middle", "bold", RED)
f.trap(150, cl, 110, 120, 32, "idx", "A")
f.text(205, cl + 76, "A：4,096 → 8 压缩", 10.5, "middle", color=MUTED)
for i in range(8):
    f.rect(268, cl - 16 + i * 4, 18, 4, "#3E9A5C", "#FFFFFF", 0.6)
f.text(277, cl - 24, "h", 12, "middle", "bold")
f.text(277, cl + 32, "8 个数", 10, "middle", color=MUTED)
f.trap(294, cl, 110, 32, 120, "idx", "B")
f.text(349, cl + 76, "B：8 → 4,096 展开", 10.5, "middle", color=MUTED)
f.arrow(406, cl, 446, cl, GREEN, 1.4, "× α/r")
f.rect(450, cl - 60, 18, 120, *KIND["idx"], 1.4)
f.text(459, cl - 68, "BAx", 12, "middle", "bold")
f.arrow(272, cu, 446, cu)
f.rect(450, cu - 60, 18, 120, *KIND["gray"], 1.4)
f.text(459, cu - 68, "Wx", 12, "middle", "bold")
f.plus(530, (cu + cl) / 2)
f.arrow(470, cu, 520, (cu + cl) / 2 - 8)
f.arrow(470, cl, 520, (cu + cl) / 2 + 8)
f.arrow(542, (cu + cl) / 2, 578, (cu + cl) / 2)
f.rect(582, (cu + cl) / 2 - 60, 18, 120, *KIND["emb"], 1.4)
f.text(591, (cu + cl) / 2 - 68, "y", 14, "middle", "bold")
f.text(591, (cu + cl) / 2 + 76, "[4,096]", 10, "middle", color=MUTED)
gy = cl + 104
f.path(f"M591 {(cu + cl) / 2 + 84} V {gy} H 205", GREEN, 1.6)
f.out[-1] = f.out[-1].replace("/>", ' stroke-dasharray="6 4"/>')
f.arrow(349, gy, 349, cl + 84, GREEN, 1.6)
f.arrow(205, gy, 205, cl + 84, GREEN, 1.6)
f.text(470, gy - 8, "反向：梯度只流回 A、B", 11.5, "middle", "bold", GREEN)

RX = 680
f.line(RX - 20, y + 6, RX - 20, y + 330, "#D5DAE1", 1, dash=True)
f.text(RX, y + 12, "训练第 0 步：B 初始化为 0", 12.5, "start", "bold")
f.chain(RX, y + 24, ["B = 0", "BAx = 0", "y = Wx"], GREEN)
f.text(RX, y + 70, "→ 起点就是原模型，不会一上来就把模型带偏", 11, color=MUTED)
f.text(RX, y + 112, "训练中：只有 A、B 在变", 12.5, "start", "bold")
f.grid(RX, y + 126, 60, 60, "gray", 3, 3)
f.text(RX + 30, y + 202, "W 16.8M 冻结", 10.5, "middle", color=MUTED)
f.rect(RX + 100, y + 126, 8, 60, *KIND["idx"], 1.2)
f.rect(RX + 116, y + 152, 60, 8, *KIND["idx"], 1.2)
f.text(RX + 94, y + 160, "B", 10.5, "end", "bold")
f.text(RX + 146, y + 146, "A", 10.5, "middle", "bold")
f.text(RX + 200, y + 150, f"可训练 {lora_p:,}", 12, "start", "bold", GREEN)
f.text(RX + 200, y + 170, f"= {lora_p / full_p * 100:.2f}% 的 W", 11, "start", color=GREEN)
f.text(RX, y + 240, "推理：先合并，再部署", 12.5, "start", "bold")
for k, (lab, kind) in enumerate([("W", "gray"), ("BA", "idx"), ("W'", "emb")]):
    xx = RX + k * 110
    f.grid(xx, y + 254, 50, 50, kind, 3, 3)
    f.text(xx + 25, y + 284, lab, 12, "middle", "bold")
f.text(RX + 80, y + 284, "+", 18, "middle", "bold")
f.text(RX + 190, y + 284, "=", 18, "middle", "bold")
f.text(RX + 135, y + 320, "秩 8，形状同 W", 10, "middle", color=MUTED)
f.verdict(RX + 290, y + 284, True, "一次矩阵乘，零额外延迟", 11.5)

ty = y + 372
f.line(50, ty - 14, 1150, ty - 14, "#D5DAE1", 1, dash=True)
x_, A_, B_, Wx = [1, 2, 0, 1], [0.5, 0.5, 0, 0], [0.2, 0, -0.4, 0], [3, 1, 2, 0]
h_ = sum(a * b for a, b in zip(A_, x_))
BAx = [round(b * h_, 2) for b in B_]
yv = [round(a + b, 2) for a, b in zip(Wx, BAx)]
f.text(50, ty, "数值例子（d = 4、r = 1、α/r = 1）：一个输入走一遍", 12.5, "start", "bold")
cy_ = ty + 40
f.vec(80, cy_, x_, kind="emb", cell=28)
f.text(136, cy_ - 8, "x", 12, "middle", "bold")
f.arrow(196, cy_ + 14, 296, cy_ + 14, GREEN, 1.3)
f.text(246, cy_ + 44, "A = (0.5, 0.5, 0, 0)", 10, "middle", color=MUTED)
f.vec(300, cy_, [h_], kind="idx", cell=28)
f.text(314, cy_ - 8, "h", 12, "middle", "bold")
f.arrow(332, cy_ + 14, 436, cy_ + 14, GREEN, 1.3)
f.text(384, cy_ + 44, "B = (0.2, 0, −0.4, 0)ᵀ", 10, "middle", color=MUTED)
f.vec(440, cy_, BAx, kind="idx", cell=28, zero_blank=True)
f.text(496, cy_ - 8, "BAx", 12, "middle", "bold")
f.text(572, cy_ + 20, "+", 18, "middle", "bold")
f.vec(592, cy_, Wx, kind="gray", cell=28)
f.text(648, cy_ - 8, "Wx（W 不动）", 12, "middle", "bold")
f.text(724, cy_ + 20, "=", 18, "middle", "bold")
f.vec(744, cy_, yv, kind="emb", cell=28, hot={0, 2})
f.text(800, cy_ - 8, "y", 12, "middle", "bold")
f.text(880, cy_ + 12, f"只改了 2 维：3 → {yv[0]:g}，2 → {yv[2]:g}", 12, "start", "bold", RED)
f.text(880, cy_ + 32, "第 0 步 B = 0 时 BAx 全 0，y 就是 (3, 1, 2, 0)", 11, "start", color=MUTED)

# ② 显存账
y = f.section(656, 220, "② 显存账（估算）：省下的大头不是权重，是梯度和优化器状态", "LoRA-02")
GB = 7
rows = [("全量微调", [(2 * GB, "#8A94A6", "权重"), (2 * GB, ORANGE, "梯度"), (12 * GB, RED, "Adam")]),
        ("LoRA", [(2 * GB, "#8A94A6", "权重"), (0.1, ORANGE, "梯度"), (0.6, RED, "Adam")])]
for k, (name, parts) in enumerate(rows):
    tot = sum(p[0] for p in parts)
    yy = y + 10 + k * 64
    f.text(60, yy + 22, name, 14, "start", "bold")
    f.stacked(180, yy, 800 * tot / 112, 32, [(v, c, lab) for v, c, lab in parts])
    f.text(180 + 800 * tot / 112 + 10, yy + 22, f"≈ {tot:.1f} GB", 13, "start", "bold", RED if k == 0 else GREEN)
f.text(180, y + 146, "权重 BF16 2 B/参数；Adam 存 FP32 主权重 + m + v = 12 B/参数（只算可训练参数）", 11, color=MUTED)

# ③ 为什么低秩够用
y = f.section(896, 270, "③ 为什么 r = 8 就够：微调带来的 ΔW 能量集中在前几个方向（示意）", "LoRA-03")
sv = [9.0, 5.2, 3.1, 2.0, 1.4, 1.0, 0.8, 0.6] + [0.25] * 16
f.text(60, y + 24, "ΔW 的奇异值（从大到小）", 12, "start", "bold")
f.bars(60, y + 40, sv, labels=[str(i + 1) if i < 8 or i == 23 else "" for i in range(24)], bw=18, gap=6, hmax=120,
       color=BLUE, fmt="{:.1f}", hot=())
f.line(60 + 8 * 24 - 3, y + 36, 60 + 8 * 24 - 3, y + 175, RED, 1.4, dash=True)
f.text(60 + 8 * 24 + 4, y + 50, "r = 8 截在这里", 11, "start", "bold", RED)
f.text(720, y + 24, "精度：合并后存 BF16，小更新会被吃掉吗？", 12, "start", "bold")
f.numberline(720, y + 90, 400, 0.98, 1.02, 0.0078125, [(1.003, 1.0)], "W 在 1.0 附近：BF16 刻度 0.0078", RED, False)
f.numberline(720, y + 170, 400, 0.0, 0.006, 0.001, [(0.003, 0.003)], "单独存 BA：0.003 附近刻度很细", GREEN, False)
f.text(720, y + 205, "→ 训练时保持 W 与 BA 分开存，合并只在推理时做", 11.5, "start", "bold", DARK)

y = 1186
f.box(30, y, 1140, 100, "gray", 10)
f.text(48, y + 30, "账本", 14, "start", "bold")
f.text(48, y + 56, f"d = {d:,} · r = {r} · 每层每个投影 {lora_p:,} 参数（{lora_p / full_p * 100:.2f}%）· {L} 层 × q,v → {L * 2 * lora_p / 1e6:.1f}M 可训练参数", 12)
f.text(48, y + 80, "显存为估算：BF16 权重 2 B/参数，FP32 Adam 12 B/参数；奇异值谱为示意", 11.5, color=MUTED)

out = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
print(f.save(out / "example-lora.svg"))

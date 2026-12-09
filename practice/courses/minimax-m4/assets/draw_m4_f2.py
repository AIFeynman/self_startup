"""F2 Forge：训练侧效率（第 24、26 课配图）。
数字：原文 §6.4.1–6.4.2 与 Forge V2 博客（Tree-MSA 1.77×、训练 +~15% / Decode +18% / 小 EP Prefill +6%、视觉 +4.6% / +5%–10%、
Delta 1%–10%）；玩具尺寸（A/B/C 三次调用、M = 4096 打包、8 专家负载、κ = 0.77）取自第 24、26 课小算例，图上标出。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig, text_width  # noqa: E402

INK = "#1F2937"
W, H = 1200, 3170
f = Fig(W, H, "Forge 训练侧：前缀只算一次、专家按 rollout 负载摆、视觉特征复用、专家只传差值",
        "贯穿例子：一条 agent 轨迹的 3 次模型调用 A / B / C（第 24 课小算例，按 MSA2 的 16 token 块对齐）")

SEGC = {"sys": ("#E5E7EB", "#6B7280"), "q": ("#FDEBD3", ORANGE), "o": ("#FBD3A8", ORANGE), "obs": ("#DCEBFA", BLUE),
        "ob": ("#BBD7F3", BLUE), "sum": ("#DFF3E4", GREEN), "oc": ("#B7E1C2", GREEN)}
CALLC = {"A": ORANGE, "B": BLUE, "C": GREEN}


def seg(x, y, n, kind, sc, label="", h=22, dup=False):
    fill, st = SEGC[kind]
    f.rect(x, y, n * sc, h, fill, st, 1)
    if dup:
        for k in range(int(n * sc // 9)):
            f.line(x + k * 9 + 2, y + h - 1, x + k * 9 + 9, y + 1, RED, 0.7)
    if label and n * sc > text_width(label, 10) + 4:
        f.text(x + n * sc / 2, y + h / 2 + 4, label, 10, "middle", "bold", st)
    return x + n * sc


def cellrow(x, y, vals, w=62, h=24, kind="emb", hot=(), fmt="{:g}", col=INK):
    fill, st = KIND[kind]
    for i, v in enumerate(vals):
        f.rect(x + i * w, y, w - 3, h, fill, RED if i in hot else st, 1.6 if i in hot else 0.8, 3)
        f.text(x + i * w + (w - 3) / 2, y + h / 2 + 4, fmt.format(v) if not isinstance(v, str) else v, 10.5, "middle", "bold", col, halo=False)


# ================= ① Tree-MSA 怎么做 =================
Y1 = 96
y = f.section(Y1, 640, "① 怎么做：3 次调用合成一棵前缀树，共享前缀只存一次、算一次；树 mask 让每个 token 只看自己的祖先", "FORGE-10")
SC = 1.1
f.text(60, y + 8, "独立训练：每次调用是一条完整序列", 12.5, "start", "bold")
calls = [("A", [(160, "sys", "系统提示 160"), (40, "q", "问题 40"), (30, "o", "输出")]),
         ("B", [(160, "sys", "系统提示 160"), (40, "q", "问题 40"), (30, "o", "输出"), (20, "obs", "观测"), (30, "ob", "输出")]),
         ("C", [(160, "sys", "系统提示 160"), (60, "sum", "压缩摘要 60"), (30, "oc", "输出")])]
for k, (nm, parts) in enumerate(calls):
    yy = y + 24 + k * 34
    f.text(78, yy + 16, nm, 14, "end", "bold", CALLC[nm])
    x, pos = 88, 0
    for n, kd, lab in parts:
        dup = (nm == "B" and pos + n <= 224) or (nm == "C" and pos + n <= 160)
        x = seg(x, yy, n, kd, SC, lab, dup=dup)
        pos += n
    f.text(x + 8, yy + 16, f"{sum(p[0] for p in parts)}", 11, "start", "bold", CALLC[nm])
f.text(88, y + 134, "红斜线 = 与 A 重复：B 重复 224（14 块），C 重复 160（10 块）", 10.5, color=RED)
f.text(88, y + 152, "独立训练共 230 + 280 + 250 = 760 token", 11, "start", "bold")
f.arrow(420, y + 90, 470, y + 90, INK, 1.8, "合并")

# 前缀树
TX, TY = 490, y + 8
f.text(TX, TY, "前缀树（沿 16 token 块边界切开）", 12.5, "start", "bold")
tsc = 0.9
nodes = {"root": (TX, TY + 50, 160, "sys", "系统提示 160"), "a1": (TX + 160 * tsc + 24, TY + 26, 64, "q", "问题+输出 64"),
         "at": (TX + 160 * tsc + 64 * tsc + 48, TY + 8, 6, "o", ""), "bt": (TX + 160 * tsc + 64 * tsc + 48, TY + 44, 56, "ob", "B 尾 56"),
         "ct": (TX + 160 * tsc + 24, TY + 86, 90, "sum", "C 尾 90")}
for key, (x, yy, n, kd, lab) in nodes.items():
    seg(x, yy, n, kd, tsc, lab, h=20)
for a, b in [("root", "a1"), ("root", "ct"), ("a1", "at"), ("a1", "bt")]:
    xa, ya, na = nodes[a][0], nodes[a][1], nodes[a][2]
    xb, yb = nodes[b][0], nodes[b][1]
    f.path(f"M{xa + na * tsc} {ya + 10} C {xa + na * tsc + 14} {ya + 10}, {xb - 14} {yb + 10}, {xb} {yb + 10}", "#4B5563", 1.2)
f.text(nodes["at"][0] + 12, nodes["at"][1] + 15, "A 尾 6", 10, "start", "bold", ORANGE)
f.text(nodes["a1"][0] + 29, nodes["a1"][1] - 5, "问题+输出 64", 10, "middle", "bold", ORANGE)
# 展平
FX, FY = TX, TY + 156
f.text(FX, FY - 8, "展平成一行：160 + 64 + 6 + 56 + 90 = 376 token", 11.5, "start", "bold")
fsc = 1.45
flat = [(160, "sys", "sys 160", "共享"), (64, "q", "64", "A·B"), (6, "o", "", "A"), (56, "ob", "B 尾 56", "B"), (90, "sum", "C 尾 90", "C")]
x = FX
bounds = [0]
for n, kd, lab, who in flat:
    x = seg(x, FY, n, kd, fsc, lab, h=22)
    bounds.append(bounds[-1] + n)
f.text(x + 10, FY + 16, "−50.5%", 13, "start", "bold", GREEN)

# 树 mask
MX, MY, MS = 140, y + 250, 250
f.text(60, MY - 14, "树 mask（376 × 376，按段画）：行 = query，列 = key", 12, "start", "bold")
anc = {0: [], 1: [0], 2: [0, 1], 3: [0, 1], 4: [0]}
rowc = {0: "#9AA3B2", 1: "#9AA3B2", 2: ORANGE, 3: BLUE, 4: GREEN}
ms = MS / 376
f.rect(MX, MY, MS, MS, "#FFFFFF", "#8A94A6", 1)
for qi in range(5):
    q0, q1 = bounds[qi] * ms, bounds[qi + 1] * ms
    col = rowc[qi]
    for kj in anc[qi]:
        k0, k1 = bounds[kj] * ms, bounds[kj + 1] * ms
        f.rect(MX + k0, MY + q0, k1 - k0, q1 - q0, col, "none", 0, op=0.55)
    f.path(f"M{MX + q0:.1f} {MY + q0:.1f} L{MX + q0:.1f} {MY + q1:.1f} L{MX + q1:.1f} {MY + q1:.1f} Z", col, 0.5, col)
for b in bounds[1:-1]:
    f.line(MX + b * ms, MY, MX + b * ms, MY + MS, "#D5D9E0", 0.6)
    f.line(MX, MY + b * ms, MX + MS, MY + b * ms, "#D5D9E0", 0.6)
# 兄弟分支：B 尾 query 看 A 尾 key 的那块
q0, q1, k0, k1 = bounds[3] * ms, bounds[4] * ms, bounds[2] * ms, bounds[3] * ms
f.rect(MX + k0 - 1, MY + q0, k1 - k0 + 2, q1 - q0, "#FDE2E1", RED, 1.2)
f.text(MX + MS + 8, MY + (q0 + q1) / 2 - 4, "B 尾看不到 A 尾（兄弟分支）", 10.5, "start", "bold", RED)
f.line(MX + k1 + 1, MY + (q0 + q1) / 2, MX + MS + 6, MY + (q0 + q1) / 2 - 8, RED, 0.8)
q0, q1 = bounds[4] * ms, bounds[5] * ms
f.text(MX + MS + 8, MY + (q0 + q1) / 2 + 4, "C 尾只看系统提示 + 自己", 10.5, "start", "bold", GREEN)
for qi, lab in enumerate(["sys", "64", "A", "B", "C"]):
    f.text(MX - 6, MY + (bounds[qi] + bounds[qi + 1]) / 2 * ms + 4, lab, 9.5 if qi == 2 else 10, "end", color=rowc[qi])

# 可见对数与 loss 拆回
RX = 680
f.text(RX, MY - 14, "算多少：注意力要算的 (q, k) 对", 12, "start", "bold")
for k, (nm, v, c) in enumerate([("独立训练", 97_280, "#9AA3B2"), ("前缀树", 59_200, GREEN)]):
    f.text(RX + 70, MY + 18 + k * 30, nm, 11.5, "end")
    f.rect(RX + 78, MY + 5 + k * 30, v / 97_280 * 300, 18, c, "none", 0, 3)
    f.text(RX + 84 + v / 97_280 * 300, MY + 19 + k * 30, f"{v:,}" + ("（−39%）" if k else ""), 11, "start", "bold", c)
f.text(RX + 70, MY + 78, "token", 11.5, "end")
f.rect(RX + 78, MY + 65, 300, 9, "#9AA3B2", "none", 0, 2)
f.rect(RX + 78, MY + 76, 300 * 376 / 760, 9, GREEN, "none", 0, 2)
f.text(RX + 84 + 300 * 376 / 760, MY + 86, "760 → 376", 11, "start", "bold", GREEN)

LY = MY + 120
f.text(RX, LY, "前向后按位置拆回 3 次调用，各算各的 loss", 12, "start", "bold")
fx2, fs2 = RX, 1.15
x = fx2
for n, kd, lab, who in flat:
    x = seg(x, LY + 14, n, kd, fs2, "", h=16)
uses = {"A": [0, 1, 2], "B": [0, 1, 3], "C": [0, 4]}
for k, (nm, segs_) in enumerate(uses.items()):
    lx = fx2 + 40 + k * 140
    ly = LY + 84
    f.pill(lx, ly, f"loss_{{{nm}}}", CALLC[nm], 11)
    for si in segs_:
        sx = fx2 + (bounds[si] + bounds[si + 1]) / 2 * fs2
        f.line(sx, LY + 31, lx + 28, ly, CALLC[nm], 0.9)
f.verdict(RX, LY + 136, True, "loss 与梯度和独立训练精确等价：共享前缀的梯度 = 三次调用之和", 11.5)

# 实测
PY = MY + MS + 32
f.line(48, PY - 12, 1152, PY - 12, "#D5D9E0", 1, dash=True)
f.text(60, PY + 10, "AutomationBench 实测（基线已开 V1 前缀合并）", 12, "start", "bold")
f.text(60, PY + 30, "奖励曲线全程与基线重合；训练后期每 step 训练时间：", 11, color=MUTED)
for k, (nm, v, c, lab) in enumerate([("基线", 1.0, "#9AA3B2", "1.00"), ("Tree-MSA", 1 / 1.77, GREEN, "0.56 → 加速 1.77×")]):
    f.text(560, PY + 14 + k * 24, nm, 11.5, "end")
    f.rect(568, PY + 2 + k * 24, v * 300, 16, c, "none", 0, 3)
    f.text(574 + v * 300, PY + 15 + k * 24, lab, 11, "start", "bold", c)
f.text(920, PY + 26, "分支越密、轮数越多，收益越大", 11, "start", color=MUTED)

# ================= ② 打包与展平顺序 =================
Y2 = Y1 + 660
y = f.section(Y2, 470, "② 一行装不下时：主路径先装，跨行复制从 2,000 降到 200；heavy-path-first 展平让可见前缀连成一段",
              "FORGE-11 · FV2-05")
f.text(60, y + 8, "4,200 token 的树：主路径 3,000（主轮调用深 1k/2k/3k）+ 两条深 200 分叉的分支各 600；M = 4,096", 11, "start", "bold")
PX0, PW = 240, 760
ps = PW / 4096


def prow(yy, parts, label, note, col):
    f.text(PX0 - 10, yy + 15, label, 11.5, "end", "bold")
    f.rect(PX0, yy, PW, 22, "#FFFFFF", "#C3C9D3", 1, 2, dash=True)
    x = PX0
    for n, c, lab, dup in parts:
        fill, st = {"main": ("#BBD7F3", BLUE), "a": ("#FBD3A8", ORANGE), "b": ("#B7E1C2", GREEN)}[c]
        f.rect(x, yy, n * ps, 22, fill, st, 1)
        if dup:
            for k in range(int(n * ps // 9)):
                f.line(x + k * 9 + 2, yy + 21, x + k * 9 + 9, yy + 1, RED, 0.8)
        if lab:
            if dup:
                tw = text_width(lab, 10) + 14
                f.rect(x + n * ps / 2 - tw / 2, yy + 3, tw, 16, "#FFFFFF", RED, 0.8, 8)
            f.text(x + n * ps / 2, yy + 15, lab, 10, "middle", "bold", RED if dup else st, halo=False)
        x += n * ps
    f.text(PX0 + PW + 10, yy + 15, note, 11, "start", "bold", col)


f.text(60, y + 44, "插入序（按调用出现顺序）", 12, "start", "bold", RED)
prow(y + 56, [(2000, "main", "主路径 0–2k", False), (600, "a", "分支 A", False), (600, "b", "分支 B", False)], "第 1 行", "3,200", MUTED)
prow(y + 86, [(3000, "main", "主轮 3 要整条 0–3k：复制 2,000", True)], "第 2 行", "剩 1,096", RED)
f.text(60, y + 132, "main-path-first（主路径先装）", 12, "start", "bold", GREEN)
prow(y + 144, [(3000, "main", "主路径 0–3k（主轮 1/2/3 都是它的前缀）", False), (600, "a", "分支 A", False)], "第 1 行", "3,600", MUTED)
prow(y + 174, [(200, "main", "", True), (600, "b", "分支 B", False)], "第 2 行", "剩 3,296", GREEN)
f.text(PX0 + 200 * ps / 2, y + 214, "只复制 200", 10.5, "middle", "bold", RED)
f.text(PX0, y + 232, "复制 = 两行总长 − 树大小：3,200 + 3,000 − 4,200 = 2,000 vs 3,600 + 800 − 4,200 = 200", 10.5, color=MUTED)

# heavy-path-first
hy = y + 260
f.line(48, hy - 8, 1152, hy - 8, "#D5D9E0", 1, dash=True)
f.text(60, hy + 12, "展平顺序：A（1,000）先插入短支 C（100），后插入 B（800，挂 2,000 子树）；B 的 query 看到几段", 11, "start", "bold")
OX, osc = 240, 0.19


def order(yy, items, label, vis, note, col):
    f.text(OX - 10, yy + 15, label, 11.5, "end", "bold", col)
    x = OX
    for nm, n in items:
        v = nm in vis
        f.rect(x, yy, n * osc, 22, "#BBD7F3" if v else "#F3F4F6", BLUE if v else "#C3C9D3", 1.2 if v else 0.8)
        f.text(x + n * osc / 2, yy + 15, nm, 10, "middle", "bold", BLUE if v else MUTED, halo=False)
        x += n * osc
    f.text(x + 12, yy + 15, note, 11.5, "start", "bold", col)


order(hy + 30, [("A", 1000), ("C", 100), ("B", 800), ("B 的子树 2,000", 2000)], "DFS 插入序", {"A", "B"}, "B 看到 2 段（中间夹着 C）", RED)
order(hy + 66, [("A", 1000), ("B", 800), ("B 的子树 2,000", 2000), ("C", 100)], "heavy-path-first", {"A", "B"}, "B 看到 1 段，和因果序列一样", GREEN)
f.text(OX, hy + 106, "蓝 = B 的 query 可见；每个分叉先走最大子树 → 可见前缀聚成少数连续 span，mask 不碎", 10.5, color=MUTED)
f.chain(OX, hy + 122, ["树结构定了 mask 就定了", "预编译成可见块执行计划", "所有层复用", "效率 ≈ 普通因果序列"], PURPLE, size=10.5)

# ================= ③ 索引分支也受树 mask + CP =================
Y3 = Y2 + 490
y = f.section(Y3, 450, "③ 稀疏注意力也守树规矩：Index Branch 只在祖先块里挑 top-k；CP 按真实扫描量切，不按物理位置",
              "FORGE-12")
f.text(60, y + 8, "B 尾的一个 query 给 376 token 的 24 个块打分（每块 16 token，Top-4）", 12, "start", "bold")
blk_seg = [0] * 10 + [1] * 4 + [2] + [3] * 4 + [4] * 5
scores = [0.3, 0.5, 0.2, 0.4, 0.9, 0.3, 0.2, 0.6, 0.3, 0.4, 0.5, 1.6, 0.7, 1.0, 1.8, 1.2, 0.8, 1.4, 0.6, 1.9, 1.1, 0.5, 1.7, 0.3]
vis = [s_ in (0, 1, 3) for s_ in blk_seg]
order_ = sorted([i for i in range(24) if vis[i]], key=lambda i: -scores[i])[:4]
CX0, cw = 160, 30
for row, (title, mask_on) in enumerate([("只给主注意力加树 mask（稠密树注意力的做法），索引照常选", False), ("Tree-MSA：索引打分 + top-k 也套树 mask", True)]):
    yy = y + 40 + row * 96
    f.text(60, yy - 6, title, 11.5, "start", "bold", RED if row == 0 else GREEN)
    picks = sorted(range(24), key=lambda i: -scores[i])[:4] if not mask_on else order_
    for i in range(24):
        inv = not vis[i]
        a = scores[i] / 1.9
        fill = "#F3F4F6" if (inv and mask_on) else f"rgba(62,154,92,{max(0.08, a):.2f})"
        st = RED if i in picks else ("#C3C9D3" if (inv and mask_on) else GREEN)
        f.rect(CX0 + i * cw, yy + 4, cw - 3, 24, fill, st, 2 if i in picks else 0.5, 2)
        if inv and mask_on:
            f.text(CX0 + i * cw + (cw - 3) / 2, yy + 21, "✗", 11, "middle", "bold", "#9AA3B2", halo=False)
        if inv and not mask_on and i in picks:
            f.text(CX0 + i * cw + (cw - 3) / 2, yy + 44, "越界", 9.5, "middle", "bold", RED)
    bad = sum(1 for i in picks if not vis[i])
    f.text(CX0 + 24 * cw + 14, yy + 21, f"选中 4 块，{bad} 块在兄弟分支" if bad else "选中 4 块，全在祖先路径", 11.5, "start", "bold", RED if bad else GREEN)
segnames = [("sys 10 块", 0, 10), ("64", 10, 14), ("A", 14, 15), ("B 尾", 15, 19), ("C 尾", 19, 24)]
for nm, a, b in segnames:
    x1, x2 = CX0 + a * cw, CX0 + b * cw - 3
    f.path(f"M{x1} {y + 172}V{y + 178}H{x2}V{y + 172}", "#8A94A6", 1)
    f.text((x1 + x2) / 2, y + 192, nm, 10, "middle", color=MUTED)
f.text(60, y + 214, "深浅 = 块分，红框 = 选中；C 尾块分很高也不能选（它不在 B 的祖先路径上）", 10.5, color=MUTED)

cy = y + 236
f.line(48, cy - 8, 1152, cy - 8, "#D5D9E0", 1, dash=True)
f.text(60, cy + 12, "CP 两张卡怎么分：一行 = 主路径 3,000 + 深 200 分叉的分支 1,000（第 24 课小算例）", 11, "start", "bold")
f.text(60, cy + 30, "索引扫描量 ∝ 可见祖先长度 / 16（块数），不是物理位置 / 16", 10.5, color=MUTED)
bsc = 360 / 250_000
for k, (nm, r0, r1, col) in enumerate([("按物理位置估", 249_938, 249_938, "#9AA3B2"), ("zigzag 的真实负载", 74_938, 249_938, RED),
                                        ("按真实扫描量切", 162_438, 162_438, GREEN)]):
    yy = cy + 46 + k * 36
    f.text(250, yy + 14, nm, 11.5, "end", "bold", col)
    for j, v in enumerate([r0, r1]):
        f.rect(262, yy + j * 14, v * bsc, 12, col, "none", 0, 2, op=0.85)
        f.text(268 + v * bsc, yy + 10 + j * 14, f"rank {j}：{v / 1e4:.1f} 万块次", 10, "start", "bold", col)
f.text(820, cy + 74, "zigzag 看似 1 : 1，", 11.5, "start", "bold", RED)
f.text(820, cy + 94, "真实是 7.5 万 : 25 万（30%）", 11.5, "start", "bold", RED)
f.text(820, cy + 130, "按 W_{t} 前缀和切 → 各 16.2 万", 11.5, "start", "bold", GREEN)

# ================= ④ Rollout 驱动 EPLB =================
Y4 = Y3 + 470
y = f.section(Y4, 540, "④ Rollout 驱动 EPLB：rollout 的路由记录 = 下一步训练负载；两级均衡 max/mean 2.2 → 1.22",
              "FORGE-13 · FORGE-14")
loads = [30, 25, 10, 10, 8, 7, 5, 5]
ecol = ["#D92D20", "#E0893A", "#3F86CC", "#5B9BD5", "#3E9A5C", "#7CC68F", "#7C5CC4", "#A78BDB"]
f.text(60, y + 8, "下一步训练要用的负载从哪来（8 个专家，数值为第 24 课小算例）", 12, "start", "bold")
hist = [14, 12, 16, 11, 13, 12, 10, 12]
for k, (nm, vals, col) in enumerate([("预训练 EPLB：用历史 step 外推", hist, "#9AA3B2"), ("M4：rollout 时记下每 token 的专家", loads, ORANGE)]):
    bx = 60 + k * 300
    f.text(bx, y + 30, nm, 11, "start", "bold", col)
    for i, v in enumerate(vals):
        f.rect(bx + i * 26, y + 110 - v * 2.2, 20, v * 2.2, ecol[i] if k else "#C3C9D3", "none", 0, 2)
        f.text(bx + i * 26 + 10, y + 106 - v * 2.2, f"{v}", 9.5, "middle", "bold")
    for i, v in enumerate(loads):
        f.line(bx + i * 26, y + 110 - v * 2.2, bx + i * 26 + 20, y + 110 - v * 2.2, INK, 1.4)
f.text(60, y + 128, "黑线 = 下一步训练真实负载：历史外推偏差大（示意），rollout 记录几乎重合（半异步滞后有界）", 10.5, color=MUTED)

CY0 = y + 150
f.text(60, CY0 + 6, "训练侧两级均衡：2 个节点 × 2 张卡，平均每卡 25", 12, "start", "bold")
stages = [
    ("朴素放置", [[(0, 30), (1, 25)], [(2, 10), (3, 10)], [(4, 8), (5, 7)], [(6, 5), (7, 5)]], "max/mean 2.2", RED),
    ("❶ 跨节点 Shuffle", [[(0, 30), (6, 5)], [(2, 10), (7, 5)], [(1, 25), (5, 7)], [(3, 10), (4, 8)]], "1.4", ORANGE),
    ("❷ 节点内 Duplication", [[(0, 15), (6, 5)], [(0, 15), (2, 10), (7, 5)], [(1, 12.5), (5, 7)], [(1, 12.5), (3, 10), (4, 8)]], "1.22", GREEN),
]
for s_i, (nm, cards, mm, col) in enumerate(stages):
    sx = 90 + s_i * 360
    by = CY0 + 210
    f.text(sx + 120, CY0 + 34, nm, 12, "middle", "bold", col)
    for c_i, parts in enumerate(cards):
        cx = sx + c_i * 56 + (20 if c_i >= 2 else 0)
        h0 = 0
        for e, v in parts:
            hh = v * 2.6
            f.rect(cx, by - h0 - hh, 40, hh, ecol[e], "#FFFFFF", 0.8, 0, op=0.9 if v != 12.5 and v != 15 or s_i < 2 else 0.55)
            if hh > 14:
                f.text(cx + 20, by - h0 - hh / 2 + 4, f"{v:g}", 9.5, "middle", "bold", "#FFFFFF", halo=False)
            h0 += hh
        tot = sum(v for _, v in parts)
        f.text(cx + 20, by - h0 - 5, f"{tot:g}", 10.5, "middle", "bold")
        f.text(cx + 20, by + 14, f"卡{c_i % 2}", 9.5, "middle", color=MUTED)
    f.line(sx - 6, by - 25 * 2.6, sx + 236, by - 25 * 2.6, "#8A94A6", 0.8, dash=True)
    f.text(sx + 50, by + 30, "节点 0", 10, "middle", color=MUTED)
    f.text(sx + 186, by + 30, "节点 1", 10, "middle", color=MUTED)
    f.text(sx - 10, by - 25 * 2.6 + 4, "均值 25", 9.5, "end", color=MUTED)
    f.text(sx + 120, by + 50, f"max/mean = {mm}" if s_i else mm, 12, "middle", "bold", col)
f.text(90, CY0 + 284, "❶ 每 step 前：热专家与冷专家跨节点互换，参数 + 优化器状态一起搬，step 内固定", 10.5, color=MUTED)
f.text(90, CY0 + 304, "❷ 每层执行时：热专家权重流到同节点另一卡的临时 buffer，各分一半 token", 10.5, color=MUTED)
f.text(90, CY0 + 322, "　 buffer 只活一层、下一层复用，不加常驻参数与优化器显存；反向时归约梯度", 10.5, color=MUTED)
f.text(900, y + 30, "对比无 EPLB 基线（原文）", 11, "start", "bold")
for k, (nm, v, val) in enumerate([("训练效率", "+~15%", 15), ("Decode 吞吐", "+18%", 18), ("小 EP Prefill", "+6%", 6)]):
    f.text(990, y + 56 + k * 24, nm, 11, "end")
    f.rect(998, y + 44 + k * 24, val * 6, 16, GREEN, "none", 0, 3)
    f.text(1004 + val * 6, y + 57 + k * 24, v, 11, "start", "bold", GREEN)
f.text(900, y + 134, "rollout 侧无优化器状态：权重同步时按上一步", 10.5, color=MUTED)
f.text(900, y + 150, "统计更新常驻映射 + 冗余副本槽（Rollout EPLB）", 10.5, color=MUTED)

# ================= ⑤ 共享视觉编码 =================
Y5 = Y4 + 560
y = f.section(Y5, 420, "⑤ 共享视觉编码：rollout 算的 embedding 训练直接用，多模态 RL +4.6%（博客 +5%–10%）",
              "FORGE-17 · FV2-11")
VX = 60


def vit(x, yy, col="#CC5B83", lab="ViT"):
    f.trap(x, yy + 14, 44, 28, 14, "emb", "")
    f.text(x + 22, yy + 18, lab, 10, "middle", "bold", col)


f.text(VX, y + 8, "朴素 / 前人 EPD：编码、prefill、decode 分开，但训练再编一遍", 12, "start", "bold", RED)
steps = ["rollout 第 1 轮", "第 2 轮 prefill", "第 3 轮 prefill", "训练前向"]
for k, s_ in enumerate(steps):
    x = VX + 20 + k * 130
    f.rect(x, y + 30, 26, 26, "#FBDDE6", "#CC5B83", 1, 3)
    f.text(x + 13, y + 47, "图", 10, "middle", "bold", "#CC5B83", halo=False)
    f.arrow(x + 28, y + 43, x + 38, y + 43, "#CC5B83", 1)
    vit(x + 40, y + 29)
    f.text(x + 40, y + 78, s_, 10, "middle", color=MUTED)
f.text(VX + 560, y + 48, "同一张图过 ViT 1 + 3 次", 11.5, "start", "bold", RED)

f.text(VX, y + 112, "M4：Vision Encoder 节点池只编一次，embedding 写进全局存储池", 12, "start", "bold", GREEN)
x = VX + 20
f.rect(x, y + 136, 26, 26, "#FBDDE6", "#CC5B83", 1, 3)
f.text(x + 13, y + 153, "图", 10, "middle", "bold", "#CC5B83", halo=False)
f.arrow(x + 28, y + 149, x + 38, y + 149, "#CC5B83", 1)
vit(x + 40, y + 135)
f.arrow(x + 88, y + 149, x + 120, y + 149, "#CC5B83", 1.2)
f.box(x + 124, y + 128, 130, 42, "cpu", 6)
f.text(x + 189, y + 147, "Storage Pool", 11, "middle", "bold")
f.text(x + 189, y + 162, "embedding", 10, "middle", color=MUTED)
for k, s_ in enumerate(["第 2、3 轮 prefill", "Trainer（PP stage 0 前）"]):
    yy = y + 124 + k * 40
    f.arrow(x + 256, y + 149, x + 330, yy + 10, GREEN, 1.2)
    f.pill(x + 334, yy, s_, GREEN, 10.5)
f.text(x + 300, y + 220, "未命中时：共享 ViT 池当成 stage 0 前的远程阶段，按 micro-batch 流水编码、RDMA 推过去", 10.5, "middle", color=MUTED)
f.text(VX, y + 248, "trainer HBM 不再放原图与 ViT 激活；异构 ViT 计算不再打乱流水线并行的均衡", 10.5, color=MUTED)

# 逐位对齐前提
bx0 = 740
f.text(bx0, y + 8, "能复用的前提：两次前向逐位相同", 12, "start", "bold")
for k, (nm, vals, hot, ok, note) in enumerate([
        ("rollout", [0.1234, -0.5678, 0.9012], (), True, ""),
        ("训练·同预处理", [0.1234, -0.5678, 0.9012], (), True, "逐位相等 → 复用"),
        ("训练·插值不同", [0.1234, -0.5679, 0.9013], (1, 2), False, "差一位 → 不能复用")]):
    yy = y + 30 + k * 34
    f.text(bx0 + 112, yy + 17, nm, 10.5, "end")
    cellrow(bx0 + 120, yy, vals, w=58, kind="emb", hot=set(hot), fmt="{:.4f}")
    if note:
        f.text(bx0 + 120 + 3 * 58 + 6, yy + 16, note, 10.5, "start", "bold", GREEN if ok else RED)

gx, gy, gw, gh = 790, y + 170, 300, 150
f.text(gx - 50, gy - 12, "端到端收益 G vs 视觉 token 占比 φ（估算）", 11.5, "start", "bold")
s_, K, kap = 0.849, 4, 0.77
A = 3 / (1 - s_)


def G(p):
    return K * kap * p / (A + kap * p)


f.line(gx, gy + gh, gx + gw, gy + gh, "#8A94A6")
f.line(gx, gy, gx, gy + gh, "#8A94A6")
for v in (0, 5, 10):
    f.text(gx - 6, gy + gh - v / 12 * gh + 4, f"{v}%", 9.5, "end", color=MUTED)
for p in (0, 0.2, 0.4, 0.6):
    f.text(gx + p / 0.7 * gw, gy + gh + 14, f"{p:g}", 9.5, "middle", color=MUTED)
f.rect(gx, gy + gh - 10 / 12 * gh, gw, 5 / 12 * gh, "#DFF3E4", "none", 0, 0, op=0.8)
f.text(gx + 8, gy + gh - 10 / 12 * gh + 14, "博客 5%–10%", 10, "start", "bold", GREEN)
pts = " ".join(f"{gx + p / 0.7 * gw:.1f},{gy + gh - G(p) * 100 / 12 * gh:.1f}" for p in [i / 100 for i in range(71)])
f.out.append(f'<polyline points="{pts}" fill="none" stroke="#CC5B83" stroke-width="2"/>')
px_, py_ = gx + 0.3 / 0.7 * gw, gy + gh - G(0.3) * 100 / 12 * gh
f.dot(px_, py_, 4, "#CC5B83", "#CC5B83")
f.text(px_ + 8, py_ + 18, "φ = 0.3 → 4.6%（报告）", 10.5, "start", "bold", "#CC5B83")
f.text(gx + gw + 10, gy + gh + 4, "φ", 12, "start", "bold")
f.text(gx + gw / 2, gy + gh + 30, "G = 4κφ / (3/(1−s) + κφ)，s = 0.849、κ = 0.77（第 26 课反推，下界）", 9.5, "middle", color=MUTED)

# ================= ⑥ Delta 专家热切换 =================
Y6 = Y5 + 440
y = f.section(Y6, 300, "⑥ Delta 专家热切换：专家都从同一个 base 微调，只存压缩差值，体积只有完整 checkpoint 的 1%–10%", "FORGE-09")
DX = 60
f.text(DX, y + 8, "玩具例子：同一行 4 个权重", 12, "start", "bold")
base, expv = [0.50, -1.20, 0.80, 0.30], [0.501, -1.19, 0.799, 0.31]
delta = [round(e - b, 3) for e, b in zip(expv, base)]
alpha = sum(abs(d) for d in delta) / 4
rows_ = [("base W", base, "gray", (), "{:g}"), ("专家 #7", expv, "ffn", (1, 3), "{:g}"), ("Δ = 专家 − base", delta, "idx", (1, 3), "{:+g}"),
         ("稀疏：只留大的", [0, 0.01, 0, 0.01], "purple", (1, 3), "{:g}"), ("BitDelta：α·sign", [alpha, alpha, -alpha, alpha], "attn", (), "{:+.4f}")]
for k, (nm, vals, kind, hot, fm) in enumerate(rows_):
    yy = y + 26 + k * 30 + (8 if k >= 3 else 0)
    f.text(DX + 128, yy + 16, nm, 11, "end", "bold", ORANGE if k == 4 else (PURPLE if k == 3 else INK))
    cellrow(DX + 136, yy, vals, w=52, h=24, kind=kind, hot=set(hot), fmt=fm)
f.line(DX, y + 116, DX + 345, y + 116, "#D5D9E0", 1, dash=True)
f.text(DX, y + 198, "Δ 很小、大多接近 0 → 压缩后很小（M4 的压缩格式原文未细说，这里用稀疏示意）", 10.5, color=MUTED)
fx0 = 420
f.text(fx0, y + 8, "切换时只搬 Δ", 12, "start", "bold")
f.box(fx0, y + 28, 150, 60, "cpu", 6)
f.text(fx0 + 75, y + 52, "Storage Pool", 11, "middle", "bold")
f.text(fx0 + 75, y + 72, "压缩 Δ_{1} … Δ_{40}", 10.5, "middle", color=PURPLE)
f.pipe(fx0 + 154, y + 58, 80, 8, PURPLE, "RDMA 取 Δ")
f.box(fx0 + 240, y + 22, 200, 72, "hbm", 6)
f.text(fx0 + 340, y + 44, "加速器上", 11, "middle", "bold")
f.text(fx0 + 340, y + 64, "解压 Δ → base + Δ", 11, "middle", "bold", GREEN)
f.text(fx0 + 340, y + 82, "= 专家 #7", 10.5, "middle", color=MUTED)
f.text(fx0, y + 122, "同一个存储池能常驻多得多的专家；3T 专家切换 <10 s", 11, "start", "bold", GREEN)
bx = 900
f.text(bx - 40, y + 8, "每个专家占多大（完整 = 100%）", 11.5, "start", "bold")
items = [("完整 bf16", 100, "#9AA3B2", "100%"), ("BitDelta", 6.25, ORANGE, "6.25%"), ("M4 压缩 Δ", 10, PURPLE, "1%–10%")]
for k, (nm, v, c, lab) in enumerate(items):
    yy = y + 26 + k * 30
    f.text(bx + 20, yy + 13, nm, 10.5, "end")
    f.rect(bx + 26, yy, v * 2.0, 18, c, "none", 0, 3, op=0.9 if k != 2 else 0.35)
    if k == 2:
        f.rect(bx + 26, yy, 1 * 2.0, 18, c, "none", 0, 2)
    f.text(bx + 32 + v * 2.0, yy + 13, lab, 10.5, "start", "bold", c)
f.text(bx - 40, y + 130, "BitDelta（Liu 2024）：只存 Δ 的符号 1 bit + 一个缩放", 10.5, color=MUTED)
f.text(bx - 40, y + 148, "= bf16 的 1/16；M4 同思路，实测 1%–10%", 10.5, color=MUTED)
f.text(DX, y + 218, "0.5B 专家（第 24 课）：bf16 完整 ≈ 1.2 GB；BitDelta ≈ 79 MB（6.25%）；稀疏 2% ≈ 2.5%", 10.5, color=MUTED)

# ================= 账本 =================
Y7 = Y6 + 320
f.rect(30, Y7, W - 60, 112, "#F6F7F9", "#8A94A6", 1.2, 12)
f.text(48, Y7 + 26, "账本", 14, "start", "bold")
f.text(48, Y7 + 50, "原文：Tree-MSA 后期每 step 1.77× · EPLB 训练 +~15%、Decode +18%、小 EP Prefill +6%", 11.5)
f.text(48, Y7 + 72, "原文：共享视觉编码 +4.6%（报告）/ +5%–10%（博客）· Delta 压缩差值占完整 checkpoint 1%–10%", 11.5)
f.text(48, Y7 + 94, "课内算例：760→376 token · 97,280→59,200 对 · 复制 2,000→200 · max/mean 2.2→1.22", 11.5, color=MUTED)

f.save(Path(__file__).with_name("m4-f2.svg"))

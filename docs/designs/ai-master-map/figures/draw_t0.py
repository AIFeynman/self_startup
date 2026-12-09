"""T0 技术体系总图：15 个支柱在「数据 → 模型 → 产品」链路上的位置、子方向、去哪张图看，以及支柱之间关联有多强。"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import COLORS, FIG_OF_SUB, INK, MAP, MUTED, PILLAR, PLAN, POINT, Fig, finish, pillar_of, text_width, wrap  # noqa: E402
from figkit import RED, GREEN  # noqa: E402

f = Fig(1200, 100, PLAN["T0"]["title"], "15 支柱 · 112 子方向 · 655 知识点 · 2,494 个演进节点；每块右下角的编号 = 去看哪张子图")
y = 96


def figs_of(pid):
    return list(dict.fromkeys(FIG_OF_SUB[s["id"]] for s in PILLAR[pid]["subs"]))


def block_h(pid, w):
    n = sum(len(wrap(s["name"], 9.5, w - 34, 2)) for s in PILLAR[pid]["subs"])
    return 46 + 13 * n + 26


def block(pid, x, yy, w, h, tag=""):
    p = PILLAR[pid]
    c = COLORS[pid]
    f.rect(x, yy, w, h, "#FFFFFF", c, 1.8, 10)
    f.rect(x, yy, w, 40, c, c, 1, 10, op=0.13)
    f.text(x + 10, yy + 18, f"{pid} {p['name'].split('：')[0]}", 13, "start", "bold", c)
    npts = sum(len(s["points"]) for s in p["subs"])
    f.text(x + 10, yy + 33, f"{len(p['subs'])} 子方向 · {npts} 知识点{tag}", 10, "start", "normal", MUTED)
    ty = yy + 56
    for s in p["subs"]:
        lines = wrap(s["name"], 9.5, w - 34, 2)
        f.text(x + 10, ty, s["id"].split(".")[1], 9, "start", "bold", c)
        for ln in lines:
            f.text(x + 26, ty, ln, 9.5, "start", "normal", INK)
            ty += 13
    f.text(x + w - 10, yy + h - 9, "→ 图 " + " ".join(figs_of(pid)), 10.5, "end", "bold", c)


# ---------- ① 链路 ----------
FLOW = ["D", "PT", "PO", "RL", "INF", "AG"]
EDGE = ["语料 → token", "base 模型", "指令模型", "策略权重", "推理 API"]
SUPPORT = [("F", 0, 2), ("A", 2, 2), ("SYS", 4, 2)]
SIDE = [("KR", 0), ("MM", 1), ("REC", 2), ("ML", 3)]
X0, GAP = 46, 22
bw = (1200 - 2 * X0 - GAP * 5) / 6
gate_h = max(block_h("EV", 540), block_h("SAF", 540))
flow_h = max(block_h(p, bw) for p in FLOW)
sup_w = 2 * bw + GAP
sup_h = max(block_h(p, sup_w) for p, _, _ in SUPPORT)
side_w = (1200 - 2 * X0 - GAP * 3) / 4
side_h = max(block_h(p, side_w) for p, _ in SIDE)
H1 = 56 + 26 + gate_h + 46 + flow_h + 46 + sup_h + 50 + side_h + 26
f.section(y, H1, "① 体系：数据 → 预训练 → 后训练 → RL → 推理 → Agent 是主链，基础 / 架构 / 系统托底，评测与安全卡每一步")
yy = y + 66
f.text(X0, yy + 8, "每一步都要过的两道门（虚线 = 作用到主链各环节）", 11.5, "start", "bold", MUTED)
yy += 18
gw = (1200 - 2 * X0 - GAP) / 2
block("EV", X0, yy, gw, gate_h)
block("SAF", X0 + gw + GAP, yy, gw, gate_h)
gate_bottom = yy + gate_h
yy = gate_bottom + 46
flow_y = yy
for i, pid in enumerate(FLOW):
    x = X0 + i * (bw + GAP)
    block(pid, x, yy, bw, flow_h)
    f.line(x + bw / 2, gate_bottom + 2, x + bw / 2, yy - 2, "#B8BEC8", 1.0, dash=True)
    if i < 5:
        f.arrow(x + bw + 2, yy + 20, x + bw + GAP - 2, yy + 20, INK, 1.6)
f.text(X0 + 2.5 * (bw + GAP), gate_bottom + 17, "评测分数决定发不发、安全评测决定能不能放", 10.5, "middle", "normal", MUTED)
for i, s in enumerate(EDGE):
    x = X0 + (i + 1) * (bw + GAP) - GAP / 2
    f.text(x, flow_y - 8, s, 10, "middle", "bold", INK)
yy = flow_y + flow_h + 46
for pid, c0, span in SUPPORT:
    x = X0 + c0 * (bw + GAP)
    block(pid, x, yy, sup_w, sup_h)
    for k in range(span):
        cx = X0 + (c0 + k) * (bw + GAP) + bw / 2
        f.arrow(cx, yy - 2, cx, flow_y + flow_h + 4, COLORS[pid], 1.3)
f.text(X0 + bw + GAP / 2, yy - 16, "算多少、存多少", 10, "middle", "bold", COLORS["F"])
f.text(X0 + 3 * bw + 2.5 * GAP, yy - 16, "模型长什么样", 10, "middle", "bold", COLORS["A"])
f.text(X0 + 5 * bw + 4.5 * GAP, yy - 16, "在多少卡上、多快", 10, "middle", "bold", COLORS["SYS"])
yy += sup_h + 50
f.text(X0, yy - 16, "横向能力与相邻领域：检索给 Agent / 推理补知识，多模态沿用整条主链，推荐与经典 ML 是方法来源", 11.5, "start", "bold", MUTED)
for pid, c in SIDE:
    block(pid, X0 + c * (side_w + GAP), yy, side_w, side_h)
y += H1 + 20

# ---------- ② 关联强度 ----------
order = [p["id"] for p in MAP["pillars"]]
cnt = Counter()
for k in POINT.values():
    a = pillar_of(k["id"])
    for r in k.get("related", []):
        b = pillar_of(r["id"])
        if b in COLORS and a != b:
            cnt[tuple(sorted((a, b)))] += 1
inner = Counter(pillar_of(k["id"]) for k in POINT.values() for r in k.get("related", []) if pillar_of(r["id"]) == pillar_of(k["id"]))
CW, N = 38, len(order)
H2 = 56 + 30 + N * CW + 40
f.section(y, H2, "② 关系：支柱之间被「关联」连起来的次数——后训练↔RL、预训练↔后训练、评测↔检索最紧", "related 链接计数")
gx, gy = 120, y + 96
vmax = max(cnt.values())
for i, a in enumerate(order):
    f.text(gx - 8, gy + i * CW + CW / 2 + 4, a, 11, "end", "bold", COLORS[a])
    f.text(gx + i * CW + CW / 2, gy - 8, a, 10, "middle", "bold", COLORS[a])
    for j, b in enumerate(order):
        x, yy = gx + j * CW, gy + i * CW
        if a == b:
            f.rect(x, yy, CW - 2, CW - 2, "#F3F4F6", "#E5E7EB", 0.6, 3)
            f.text(x + CW / 2 - 1, yy + CW / 2 + 3, str(inner[a]), 9, "middle", "normal", MUTED)
            continue
        v = cnt[tuple(sorted((a, b)))]
        al = 0.05 + 0.95 * v / vmax
        f.rect(x, yy, CW - 2, CW - 2, f"rgba(217,45,32,{al:.2f})", "#E5E7EB", 0.5, 3)
        if v:
            f.text(x + CW / 2 - 1, yy + CW / 2 + 3, str(v), 9.5, "middle", "bold", "#fff" if al > 0.55 else INK, halo=al <= 0.55)
lx = gx + N * CW + 40
f.text(lx, gy + 8, "最紧的 8 对（同一机制在两边各有一面）", 12.5, "start", "bold", INK)
why = {("PO", "RL"): "偏好优化 / RLHF 同源", ("PO", "PT"): "SFT 接在预训练之后", ("EV", "KR"): "RAG 与事实性评测",
       ("A", "SYS"): "注意力 / MoE 要专用 kernel", ("INF", "SYS"): "推理引擎吃硬件特性", ("F", "INF"): "数值格式 → 量化",
       ("EV", "RL"): "可验证奖励 = 评测器", ("F", "PT"): "Scaling Law 定训练预算"}
for k, ((a, b), v) in enumerate(cnt.most_common(8)):
    yy = gy + 30 + k * 40
    w = 220 * v / vmax
    f.rect(lx, yy, w, 18, RED, "none", 0, 3, op=0.75)
    f.text(lx + w + 6, yy + 13, f"{a} ↔ {b}  {v}", 11, "start", "bold", INK)
    f.text(lx, yy + 32, why.get((a, b), ""), 10, "start", "normal", MUTED)
f.text(gx, gy + N * CW + 22, "格子里的数 = 两个支柱的知识点互相 related 的次数（对角线 = 支柱内部链接）", 10.5, "start", "normal", MUTED)
y += H2 + 20

# ---------- ③ 体量 ----------
H3 = 56 + 250
f.section(y, H3, "③ 体量：Agent、计算系统、多模态、RL 知识点最多；后训练与 RL 的演进节点最密", "points / timeline")
vals = [sum(len(s["points"]) for s in PILLAR[p]["subs"]) for p in order]
tls = [sum(len(k["timeline"]) for s in PILLAR[p]["subs"] for k in s["points"]) for p in order]
bx, by, bwid = 90, y + 80, 64
for i, p in enumerate(order):
    x = bx + i * bwid
    h1 = 150 * vals[i] / max(vals)
    h2 = 150 * tls[i] / max(tls)
    f.rect(x, by + 150 - h1, 24, h1, COLORS[p], "none", 0, 2)
    f.rect(x + 27, by + 150 - h2, 24, h2, COLORS[p], "none", 0, 2, op=0.35)
    f.text(x + 12, by + 150 - h1 - 4, str(vals[i]), 9.5, "middle", "bold", COLORS[p])
    f.text(x + 39, by + 150 - h2 - 4, str(tls[i]), 9, "middle", "normal", MUTED)
    f.text(x + 25, by + 168, p, 11, "middle", "bold", COLORS[p])
f.rect(bx, by + 186, 14, 12, INK, "none", 0, 2)
f.text(bx + 20, by + 196, "知识点数", 10.5, "start", "normal", INK)
f.rect(bx + 100, by + 186, 14, 12, INK, "none", 0, 2, op=0.35)
f.text(bx + 120, by + 196, "演进节点数（timeline 步数）", 10.5, "start", "normal", INK)
y += H3 + 20

finish(f, y, "T0", "账本：15 支柱 / 112 子方向 / 655 知识点 / 2,494 演进节点 / 2,069 篇引用文献 · 跨支柱关联最强：PO↔RL 38、PO↔PT 30、EV↔KR 30、A↔SYS 29、INF↔SYS 29 · 子图 38 张（编号见各块右下角）")

"""T1 技术脉络总图：每个支柱的关键转折（起点 / 替代）落在同一条年份轴上；演进在哪几年加速；被引最多的经典文献。"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import COLORS, INK, MAP, MUTED, PILLAR, PLAN, POINT, REL, Fig, finish, ref_short, text_width, wrap  # noqa: E402

f = Fig(1200, 100, PLAN["T1"]["title"], "每条泳道一个支柱；节点 = 该支柱演进链里的起点（灰）/ 替代（红），按被引次数挑出（每个支柱最多 9 个）")
y = 96
ORDER = [p["id"] for p in MAP["pillars"]]


def norm(r):
    return re.sub(r"\s*(Tech(nical)? Report|Blog)\b", "", r)


cite = Counter()
for k in POINT.values():
    for r in set(k.get("papers", [])) | {r for t in k["timeline"] for r in t["refs"]}:
        if "§" not in r and "课" not in r:
            cite[norm(r)] += 1

# ---------- 年份轴（近年加宽） ----------
SEG = [("≤2012", 1.4)] + [(str(y_), 0.75) for y_ in range(2013, 2020)] + [(str(y_), 1.25) for y_ in range(2020, 2023)] + \
      [(str(y_), 2.15) for y_ in range(2023, 2027)]
AX0, AX1 = 150, 1150
tot = sum(w for _, w in SEG)
xs, acc = {}, AX0
for lab, w in SEG:
    xs[lab] = (acc, acc + (AX1 - AX0) * w / tot)
    acc = xs[lab][1]


def xof(year):
    yv = int(year[:4]) if year[:4].isdigit() else 2026
    lab = "≤2012" if yv <= 2012 else str(yv)
    a, b = xs[lab]
    return (a + b) / 2


# ---------- 选里程碑 ----------
def pick(pid):
    cands = []
    for s in PILLAR[pid]["subs"]:
        for k in s["points"]:
            for t in k["timeline"]:
                if t["rel"] not in ("起点", "替代") or not t["year"][:4].isdigit():
                    continue
                sc = sum(cite[norm(r)] for r in t["refs"]) + (2 if t["rel"] == "替代" else 0)
                cands.append((sc, t, k["id"]))
    cands.sort(key=lambda c: -c[0])
    out, used = [], Counter()
    for sc, t, kid in cands:
        yr = "≤2012" if int(t["year"][:4]) <= 2012 else t["year"][:4]
        if used[yr] >= (2 if int(t["year"][:4]) >= 2023 else 1) or any(o[1]["title"] == t["title"] for o in out):
            continue
        used[yr] += 1
        out.append((sc, t, kid))
        if len(out) == 9:
            break
    return sorted(out, key=lambda c: c[1]["year"])


lanes = []
for pid in ORDER:
    rows = [[]]
    items = []
    for sc, t, kid in pick(pid):
        lab = wrap(re.sub(r"^\d{4}\s*", "", t["title"]), 9.5, 104, 2)
        w = max(text_width(s, 9.5) * 1.1 for s in lab) + 10
        cx = xof(t["year"])
        x = max(AX0 + 2, min(cx - w / 2, AX1 - w))
        r = next((i for i, row in enumerate(rows) if all(x > b + 4 or x + w < a - 4 for a, b in row)), None)
        if r is None:
            rows.append([])
            r = len(rows) - 1
        rows[r].append((x, x + w))
        items.append((r, x, w, cx, lab, t, kid))
    lanes.append((pid, len(rows), items))

RH = 36
H1 = 56 + 40 + sum(n * RH + 14 for _, n, _ in lanes) + 30
f.section(y, H1, "① 脉络：2017 Transformer 之后各支柱接连换代，2023–2026 是转折最密的四年（轴在近年加宽）", "timeline 起点 / 替代")
top = y + 76
for lab, (a, b) in xs.items():
    f.line(a, top, a, y + H1 - 26, "#E5E7EB", 0.6)
    f.text((a + b) / 2, top - 6, lab, 10, "middle", "bold", MUTED)
yy = top + 8
for pid, n, items in lanes:
    c = COLORS[pid]
    h = n * RH + 8
    f.rect(46, yy, AX1 - 46 + 4, h, c, "none", 0, 6, op=0.06)
    f.text(54, yy + 18, pid, 13, "start", "bold", c)
    for i, s in enumerate(wrap(PILLAR[pid]["name"].split("：")[0], 10, 86, 2)):
        f.text(54, yy + 33 + i * 13, s, 10, "start", "normal", c)
    for r, x, w, cx, lab, t, kid in items:
        fill, st = REL[t["rel"]]
        by = yy + 4 + r * RH
        f.rect(x, by, w, 30, fill, st, 1.1, 5)
        f.dot(cx, by + 30, 2.4, st, st, 1)
        for j, s in enumerate(lab):
            f.text(x + 5, by + 13 + j * 12, s, 9.5, "start", "bold", st)
    yy += h + 6
y += H1 + 20

# ---------- ② 每年演进步数 ----------
cnt = {}
for k in POINT.values():
    for t in k["timeline"]:
        yv = t["year"][:4]
        if not yv.isdigit():
            continue
        lab = "≤2012" if int(yv) <= 2012 else yv
        cnt.setdefault(lab, Counter())[t["rel"]] += 1
H2 = 56 + 260
f.section(y, H2, "② 加速：2,494 个演进节点里 2023–2026 占 74%，改进（绿）始终最多，2024 扩展（蓝）最密，2026 多是案例（粉）", "timeline 按年 × 关系")
labs = [lab for lab, _ in SEG]
vmax = max(sum(c.values()) for c in cnt.values())
bx, by, bw = 120, y + 76, 54
for i, lab in enumerate(labs):
    c = cnt.get(lab, Counter())
    x = bx + i * (bw + 15)
    acc = by + 160
    for rel in ["起点", "改进", "替代", "扩展", "工程化", "反思", "案例"]:
        v = c[rel]
        if not v:
            continue
        h = 160 * v / vmax
        acc -= h
        f.rect(x, acc, bw, h, REL[rel][1], "none", 0, 0, op=0.75)
    f.text(x + bw / 2, acc - 5, str(sum(c.values())), 10, "middle", "bold", INK)
    f.text(x + bw / 2, by + 176, lab, 10, "middle", "normal", MUTED)
lx = bx
for rel in ["起点", "改进", "替代", "扩展", "工程化", "反思", "案例"]:
    f.rect(lx, by + 192, 12, 12, REL[rel][1], "none", 0, 2, op=0.75)
    f.text(lx + 17, by + 202, rel, 10.5, "start", "normal", INK)
    lx += 70
recent = sum(sum(cnt[str(y_)].values()) for y_ in range(2023, 2027))
allc = sum(sum(c.values()) for c in cnt.values())
y += H2 + 20

# ---------- ③ 经典文献 ----------
top_refs = [(r, n) for r, n in cite.most_common(80) if "MiniMax-M4" not in r and "earendil" not in r][:36]
H3 = 56 + 18 * 22 + 40
f.section(y, H3, "③ 经典：被最多知识点引用的 36 篇文献——Transformer、InstructGPT、GRPO、FlashAttention 是全图的枢纽", "papers ∪ timeline refs 计数")
nmax = top_refs[0][1]
for i, (r, n) in enumerate(top_refs):
    col, row = divmod(i, 18)
    x = 60 + col * 570
    yy = y + 70 + row * 22
    name = r if text_width(r, 10.5) < 300 else r[:40] + "…"
    f.text(x + 300, yy + 12, name, 10.5, "end", "normal", INK)
    w = 200 * n / nmax
    f.rect(x + 308, yy + 2, w, 13, "#3F86CC", "none", 0, 2, op=0.7)
    f.text(x + 312 + w, yy + 13, str(n), 10, "start", "bold", "#3F86CC")
f.text(60, y + H3 - 14, "MiniMax-M4 技术报告被 123 个知识点引用（作为案例挂在机制上），未列入", 10.5, "start", "normal", MUTED)
y += H3 + 20

finish(f, y, "T1", f"账本：演进节点 {allc:,} 个，2023–2026 共 {recent:,} 个（{recent / allc:.0%}）· 被引最多：DeepSeek-V3 22、DeepSeek-R1 15、DeepSeekMath 11、Attention Is All You Need 9 · 泳道节点按「引用次数 + 替代加 2」每年最多 1–2 个")

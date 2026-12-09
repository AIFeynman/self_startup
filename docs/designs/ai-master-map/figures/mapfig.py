"""技术地图图解的公共部分：从 map.json 自动画「① 体系」和「脉络」两个面板，保证知识点、演进节点、引用文献全部上图。

用法（在 draw_<id>.py 里）：
    from mapfig import Fig, start, system_panel, lineage_panel, ledger, finish
    f, y = start("A1")                 # 标题 / 副标题来自 plan.json
    y = system_panel(f, y, "A1")       # ① 体系：子方向 → 知识点卡片 + 图内关联 + 跨图去向
    y = f.section(y, 420, "② ……") ...  # 手画的原理 / 对比面板
    y = lineage_panel(f, y, "A1")      # 脉络：每个知识点一条演进链（年份、关系、文献）
    finish(f, y, "A1", "账本：……")
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "skills/explain-figure/scripts"))
from figkit import MUTED, INK, Fig, text_width  # noqa: E402,F401

MAP = json.loads((HERE.parent / "map.json").read_text(encoding="utf-8"))
PLAN = {g["id"]: g for g in json.loads((HERE / "plan.json").read_text(encoding="utf-8"))}
COLORS = {"F": "#64748b", "A": "#2563eb", "D": "#059669", "PT": "#0d9488", "PO": "#7c3aed", "RL": "#c026d3",
          "SYS": "#d97706", "INF": "#ea580c", "AG": "#0891b2", "EV": "#db2777", "SAF": "#dc2626", "KR": "#4f46e5",
          "MM": "#16a34a", "REC": "#a16207", "ML": "#78716c"}
REL = {"起点": ("#E5E7EB", "#4B5563"), "改进": ("#DFF3E4", "#3E9A5C"), "替代": ("#FDE2E1", "#D92D20"),
       "扩展": ("#DCEBFA", "#3F86CC"), "工程化": ("#FDEBD3", "#B45309"), "反思": ("#ECE6FA", "#7C5CC4"),
       "案例": ("#FBDDE6", "#CC5B83")}
PILLAR = {p["id"]: p for p in MAP["pillars"]}
SUB = {s["id"]: s for p in MAP["pillars"] for s in p["subs"]}
POINT = {k["id"]: k for s in SUB.values() for k in s["points"]}
FIG_OF_SUB = {s: g["id"] for g in PLAN.values() for s in g["subs"]}
W = 1200


def pillar_of(pid: str) -> str:
    return pid.split(".")[0]


def color(pid: str) -> str:
    return COLORS[pillar_of(pid)]


def fig_of(point_id: str) -> str:
    return FIG_OF_SUB.get(".".join(point_id.split(".")[:2]), "")


def points_of(fig: str) -> list[dict]:
    return [k for s in PLAN[fig]["subs"] for k in SUB[s]["points"]]


def span(subs: list[str]) -> str:
    return subs[0] if len(subs) == 1 else f"{subs[0]}–{subs[-1]}"


def ref_short(r: str) -> str:
    """文献短名：取括号里的「作者 年份」，没有就取名字本身（截到 26 字）。"""
    m = re.search(r"\(([^()]*\d{4}[^()]*)\)\s*$", r)
    if not m:
        return r[:26]
    inner = m.group(1).strip()
    if re.search(r"[A-Za-z\u4e00-\u9fff]", re.sub(r"\d{4}[a-z]?", "", inner)):
        return inner
    return f"{r[:m.start()].strip()[:22]} {inner}"


def node_title(t: dict) -> str:
    return f"{t['year']} {t['title']}".strip()


def wrap(s: str, size: float, maxw: float, max_lines: int = 3) -> list[str]:
    """按宽度折行；英文单词、数字不从中间断开（单词本身超宽时才硬断）。"""
    toks = re.findall(r"[A-Za-z0-9_.+\-/'’]+|\s+|.", s)
    lines, cur = [], ""
    for tk in toks:
        if text_width(cur + tk, size) <= maxw:
            cur += tk
            continue
        if cur.strip():
            lines.append(cur.rstrip())
        cur = tk.lstrip()
        while text_width(cur, size) > maxw:
            cut = max(1, int(len(cur) * maxw / text_width(cur, size)))
            lines.append(cur[:cut])
            cur = cur[cut:]
    if cur.strip():
        lines.append(cur.rstrip())
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def start(fig: str, subtitle: str = "") -> tuple[Fig, int]:
    g = PLAN[fig]
    n = len(points_of(fig))
    sub = subtitle or f"{len(g['subs'])} 个子方向 · {n} 个知识点 · 卡片 / 节点上的编号对应技术地图知识点 ID"
    return Fig(W, 100, g["title"], sub), 96


# ---------------- ① 体系 ----------------
def system_panel(f: Fig, y: int, fig: str, title: str = "") -> int:
    subs = PLAN[fig]["subs"]
    mine = {k["id"] for k in points_of(fig)}
    ncol = len(subs)
    gap = 14
    colw = (W - 60 - 32 - gap * (ncol - 1)) / ncol
    x0 = 46
    top = y + 60
    cards, col_bottom = {}, []
    layout = []
    for c, sid in enumerate(subs):
        s = SUB[sid]
        x = x0 + c * (colw + gap)
        cy = top + 52
        items = []
        for k in s["points"]:
            name_l = wrap(f"{k['id']} {k['name']}", 12, colw - 16, 2)
            ess_l = wrap(k.get("essence") or k["core"][:40], 10.5, colw - 24, 3)
            outs = sorted({fig_of(r["id"]) for r in k.get("related", []) if r["id"] not in mine and fig_of(r["id"])} - {fig})
            out_l = wrap("↗ " + " ".join(outs), 9.5, colw - 16, 2) if outs else []
            h = 10 + 16 * len(name_l) + 14 * len(ess_l) + 13 * len(out_l) + 6
            items.append((k, name_l, ess_l, out_l, cy, h))
            cards[k["id"]] = (x, cy, colw, h)
            cy += h + 8
        layout.append((sid, x, items))
        col_bottom.append(cy)
    h_panel = max(col_bottom) - y + 14
    p = pillar_of(subs[0])
    f.section(y, h_panel, title or f"① 体系：{PILLAR[p]['name'].split('：')[0]}的 {ncol} 个子方向（卡片 = 知识点，连线 = 关联，↗ = 去哪张图）",
              span(subs))
    drawn = set()
    for k in points_of(fig):
        for r in k.get("related", []):
            a, b = k["id"], r["id"]
            if b not in cards or (b, a) in drawn or a == b:
                continue
            drawn.add((a, b))
            xa, ya, wa, ha = cards[a]
            xb, yb, wb, hb = cards[b]
            if abs(xa - xb) < 1:
                xs = xa + wa
                f.path(f"M{xs:.1f} {ya + ha / 2:.1f} C {xs + 12:.1f} {ya + ha / 2:.1f} {xs + 12:.1f} {yb + hb / 2:.1f} "
                       f"{xs:.1f} {yb + hb / 2:.1f}", color(a), 0.9)
            else:
                (x1, y1), (x2, y2) = ((xa + wa, ya + ha / 2), (xb, yb + hb / 2)) if xa < xb else ((xb + wb, yb + hb / 2), (xa, ya + ha / 2))
                mx = (x1 + x2) / 2
                f.path(f"M{x1:.1f} {y1:.1f} C {mx:.1f} {y1:.1f} {mx:.1f} {y2:.1f} {x2:.1f} {y2:.1f}", "#9AA3B2", 0.8)
    for sid, x, items in layout:
        s = SUB[sid]
        col = color(sid)
        f.rect(x, top, colw, 40, col, col, 1, 8, op=0.12)
        for i, ln in enumerate(wrap(f"{sid} {s['name']}", 12.5, colw - 14, 2)):
            f.text(x + 8, top + 17 + i * 16, ln, 12.5, "start", "bold", col)
        for k, name_l, ess_l, out_l, cy, h in items:
            f.rect(x, cy, colw, h, "#FFFFFF", col, 1.2, 7)
            ty = cy + 18
            for ln in name_l:
                f.text(x + 8, ty, ln, 12, "start", "bold", INK)
                ty += 16
            for ln in ess_l:
                f.text(x + 8, ty, ln, 10.5, "start", "normal", MUTED)
                ty += 14
            for ln in out_l:
                f.text(x + 8, ty, ln, 9.5, "start", "normal", col)
                ty += 13
    return y + h_panel + 20


# ---------------- 脉络 ----------------
def _node(t: dict) -> tuple[str, list[str], float]:
    title = node_title(t)
    refs = [ref_short(r) for r in t.get("refs", [])]
    ref_s = " · ".join(dict.fromkeys(refs))
    ref_l = wrap(ref_s, 8.5, 250, 2) if ref_s else []
    t_l = wrap(title, 10.5 * 1.1, 270, 2)
    w = max(max(text_width(l, 10.5) * 1.1 for l in t_l), max((text_width(l, 8.5) * 1.1 for l in ref_l), default=0)) + 16
    return t_l, ref_l, w


def lineage_panel(f: Fig, y: int, fig: str, num: str = "") -> int:
    LX, RX = 230, W - 44
    rows = []
    for sid in PLAN[fig]["subs"]:
        rows.append(("sub", sid))
        for k in SUB[sid]["points"]:
            tl = sorted(k.get("timeline", []), key=lambda t: t.get("year") or "9999")
            tr = {r for t in tl for r in t["refs"]}
            extra = [p for p in k.get("papers", []) if p not in tr]
            nodes = [(t["rel"], *_node(t)) for t in tl]
            if extra:
                ex = " · ".join(dict.fromkeys(ref_short(p) for p in extra))
                ex_l = wrap(ex, 8.5, 230, 3)
                nodes.append(("另见", ["另见文献"], ex_l, max(text_width(l, 8.5) * 1.1 for l in ex_l) + 16))
            lines, cur, x = [], [], LX
            for n in nodes:
                if cur and x + n[3] > RX:
                    lines.append(cur)
                    cur, x = [], LX
                cur.append((x, n))
                x += n[3] + 18
            if cur:
                lines.append(cur)
            lab = len(wrap(f"{k['id']} {k['name']}", 11, LX - 60, 3)) * 14 + 4
            for i, ln in enumerate(lines):
                hh = 8 + 14 * max(len(n[1]) for _, n in ln) + 11 * max((len(n[2]) for _, n in ln), default=0)
                rows.append(("pt", k, i, ln, max(hh, lab) if i == 0 else hh))
    h = 56 + 34 + sum(30 if r[0] == "sub" else r[4] + 10 for r in rows) + 10
    f.section(y, h, f"{num or '⑨'} 脉络：每个知识点从起点到现在（左→右按年份；颜色 = 和前一步的关系；小字 = 文献）",
              span(PLAN[fig]["subs"]))
    lx = 48
    yy = y + 56
    for rel, (fill, st) in list(REL.items()) + [("另见", ("#F6F7F9", "#8A94A6"))]:
        f.rect(lx, yy, 14, 12, fill, st, 1.2, 3)
        f.text(lx + 19, yy + 10, rel, 10.5, "start", "normal", st)
        lx += 70
    yy += 34
    for r in rows:
        if r[0] == "sub":
            f.text(48, yy + 16, f"{r[1]} {SUB[r[1]]['name']}", 13, "start", "bold", color(r[1]))
            f.line(48, yy + 24, W - 44, yy + 24, color(r[1]), 0.6)
            yy += 30
            continue
        _, k, i, ln, hh = r
        if i == 0:
            for j, s in enumerate(wrap(f"{k['id']} {k['name']}", 11, LX - 60, 3)):
                f.text(52, yy + 15 + j * 14, s, 11, "start", "bold", INK)
        prev = None
        for x, (rel, title, ref_l, w) in ln:
            fill, st = REL.get(rel, ("#F6F7F9", "#8A94A6"))
            f.rect(x, yy, w, hh, fill, st, 1.1, 6, dash=rel == "另见")
            for j, s in enumerate(title):
                f.text(x + 7, yy + 15 + j * 14, s, 10.5, "start", "bold", st)
            for j, s in enumerate(ref_l):
                f.text(x + 7, yy + 14 * len(title) + 14 + j * 11, s, 8.5, "start", "normal", MUTED)
            if prev is not None:
                f.arrow(prev + 2, yy + 11, x - 2, yy + 11, "#9AA3B2", 1.0)
            prev = x + w
        yy += hh + 10
    return y + h + 20


def finish(f: Fig, y: int, fig: str, ledger: str = "") -> Path:
    if ledger:
        lines = wrap(ledger, 12, 540, 8)
        h = 30 + 20 * len(lines)
        f.rect(30, y, W - 60, h, "#F6F7F9", "#8A94A6", 1.2, 10)
        for i, s in enumerate(lines):
            f.text(50, y + 26 + i * 20, s, 12, "start", "normal", INK)
        y += h + 20
    f.h = y + 10
    return f.save(HERE / PLAN[fig]["file"].replace(".png", ".svg"))


if __name__ == "__main__":
    fid = sys.argv[1] if len(sys.argv) > 1 else "A1"
    f, y = start(fid)
    y = system_panel(f, y, fid)
    y = lineage_panel(f, y, fid)
    finish(f, y, fid, "（自动面板预览）")

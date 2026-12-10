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
        return re.sub(r"\s*\([^)]*$", "", r[:40]).strip()
    inner = m.group(1).strip()
    if re.search(r"[A-Za-z\u4e00-\u9fff]", re.sub(r"\d{4}[a-z]?", "", inner)):
        return inner
    return f"{r[:m.start()].strip()[:22]} {inner}"


def node_title(t: dict) -> str:
    return f"{t['year']} {t['title']}".strip()


def wrap(s: str, size: float, maxw: float, max_lines: int = 3) -> list[str]:
    """按宽度折行；英文单词、数字不从中间断开（单词本身超宽时才硬断）。"""
    toks = re.findall(r"[A-Za-z0-9_.,+\-/'’]+|\s+|.", s)
    lines, cur = [], ""
    for tk in toks:
        if text_width(cur + tk, size) <= maxw or (cur and tk in "，。；：、）」』！？,.;:)"):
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
def _tl_card(t: dict, w: float) -> dict:
    title = wrap(t["title"], 11, w - 22, 4)
    chg = wrap(t.get("change") or "", 10, w - 22, 5)
    eff = wrap("✓ " + t["effect"], 10, w - 22, 3) if t.get("effect") else []
    refs = " · ".join(dict.fromkeys(ref_short(r) for r in t.get("refs", [])))
    ref_l = wrap(refs, 8.5, w - 22, 5) if refs else []
    h = 12 + 15 * len(title) + 4 + 13.5 * len(chg) + (4 + 13.5 * len(eff) if eff else 0) + (4 + 11 * len(ref_l) if ref_l else 0) + 10
    return {"t": t, "title": title, "chg": chg, "eff": eff, "ref": ref_l, "h": h}


def lineage_panel(f: Fig, y: int, fig: str, num: str = "") -> int:
    """时间线：每个知识点一条轨道，节点卡片写「年份 · 关系 → 这一步做了什么 → 效果 → 文献」。"""
    NC, GAP, L = 4, 20, 48
    cw = (W - 2 * L - GAP * (NC - 1)) / NC
    blocks = []
    for sid in PLAN[fig]["subs"]:
        blocks.append(("sub", sid))
        for k in SUB[sid]["points"]:
            tl = sorted(k.get("timeline", []), key=lambda t: t.get("year") or "9999")
            cards = [_tl_card(t, cw) for t in tl]
            tr = {r for t in tl for r in t["refs"]}
            extra = [p for p in k.get("papers", []) if p not in tr]
            if extra:
                ex_l = wrap(" · ".join(dict.fromkeys(ref_short(p) for p in extra)), 8.5, cw - 22, 12)
                cards.append({"t": None, "ref": ex_l, "h": 34 + 11 * len(ex_l) + 8})
            rows = [cards[i:i + NC] for i in range(0, len(cards), NC)]
            blocks.append(("pt", k, rows))
    h = 56 + 30
    for b in blocks:
        h += 34 if b[0] == "sub" else 30 + sum(26 + max(c["h"] for c in r) + 14 for r in b[2])
    h += 6
    f.section(y, h, f"{num or '⑨'} 脉络：每个知识点从起点到现在，每一步写清「做了什么 → 效果如何」（色条 = 和前一步的关系）",
              span(PLAN[fig]["subs"]))
    lx = 48
    yy = y + 52
    for rel, (fill, st) in REL.items():
        f.rect(lx, yy, 5, 14, st, "none", 0, 2)
        f.text(lx + 10, yy + 11, rel, 10.5, "start", "normal", st)
        lx += 66
    f.text(lx + 10, yy + 11, "✓ = 效果 · 小字 = 文献", 10.5, "start", "normal", MUTED)
    yy += 34
    for b in blocks:
        if b[0] == "sub":
            c = color(b[1])
            f.rect(L - 6, yy, W - 2 * L + 12, 26, c, "none", 0, 6, op=0.1)
            f.text(L + 4, yy + 18, f"{b[1]} {SUB[b[1]]['name']}", 13, "start", "bold", c)
            yy += 34
            continue
        _, k, rows = b
        c = color(k["id"])
        idw = text_width(k["id"], 11) + 16
        f.rect(L, yy + 2, idw, 20, c, "none", 0, 10)
        f.text(L + idw / 2, yy + 16, k["id"], 11, "middle", "bold", "#FFFFFF", halo=False)
        nm = k["name"] if len(k["name"]) <= 56 else k["name"][:55] + "…"
        f.text(L + idw + 8, yy + 17, nm, 12.5, "start", "bold", INK)
        nw = text_width(nm, 12.5) * 1.05
        ess = wrap("— " + (k.get("essence") or ""), 10.5, W - 2 * L - idw - nw - 24, 1)
        if ess and k.get("essence"):
            f.text(L + idw + nw + 18, yy + 17, ess[0], 10.5, "start", "normal", MUTED)
        yy += 30
        for ri, row in enumerate(rows):
            rail = yy + 10
            rh = max(cd["h"] for cd in row)
            xs = [L + i * (cw + GAP) for i in range(len(row))]
            x_end = xs[-1] + 26 if ri == len(rows) - 1 else W - L
            f.line(L + 8 if ri == 0 else L - 6, rail, x_end, rail, c, 2.0)
            if ri > 0:
                f.text(L - 10, rail + 4, "↳", 11, "end", "bold", c)
            for x, cd in zip(xs, row):
                t = cd["t"]
                if t is None:
                    f.dot(x + 14, rail, 4.5, "#FFFFFF", "#8A94A6", 1.6)
                    f.rect(x, yy + 22, cw, cd["h"], "#FAFBFC", "#B8BEC8", 1.0, 8, dash=True)
                    f.text(x + 12, yy + 22 + 18, "另见文献", 10.5, "start", "bold", MUTED)
                    for j, s_ in enumerate(cd["ref"]):
                        f.text(x + 12, yy + 22 + 34 + j * 11, s_, 8.5, "start", "normal", MUTED)
                    continue
                fill, st = REL.get(t["rel"], ("#F6F7F9", "#8A94A6"))
                f.dot(x + 14, rail, 6, fill, st, 2.2)
                rw = text_width(t["rel"], 10) + 12
                yw = text_width(t["year"] or "—", 12) * 1.05 + 10
                f.rect(x + 25, rail - 9, rw, 18, st, "none", 0, 9)
                f.text(x + 25 + rw / 2, rail + 4, t["rel"], 10, "middle", "bold", "#FFFFFF", halo=False)
                f.rect(x + 27 + rw, rail - 9, yw, 18, "#FFFFFF", "none", 0, 4)
                f.text(x + 32 + rw, rail + 4.5, t["year"], 12, "start", "bold", INK)
                cy = yy + 22
                f.rect(x, cy, cw, cd["h"], "#FFFFFF", fill if fill != "#E5E7EB" else "#D1D5DB", 1.2, 8)
                f.rect(x, cy, 4, cd["h"], st, "none", 0, 2)
                ty = cy + 18
                for s_ in cd["title"]:
                    f.text(x + 12, ty, s_, 11, "start", "bold", INK)
                    ty += 15
                ty += 4
                for s_ in cd["chg"]:
                    f.text(x + 12, ty, s_, 10, "start", "normal", "#374151")
                    ty += 13.5
                if cd["eff"]:
                    ty += 4
                    for s_ in cd["eff"]:
                        f.text(x + 12, ty, s_, 10, "start", "bold", "#3E9A5C")
                        ty += 13.5
                if cd["ref"]:
                    ty += 4
                    for s_ in cd["ref"]:
                        f.text(x + 12, ty, s_, 8.5, "start", "normal", MUTED)
                        ty += 11
            yy += 26 + rh + 14
    return y + h + 20


def finish(f: Fig, y: int, fig: str, ledger: str | list[str] = "") -> Path:
    if ledger:
        lines = [ln for part in ([ledger] if isinstance(ledger, str) else ledger) for ln in wrap(part, 12, 540, 8)]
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

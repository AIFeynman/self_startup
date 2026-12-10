"""开篇「图谱」面板：知识点按有含义的结构摆放（阶段 / 问题层级 / 数据流），边写清关系。

用法：
    from mapgraph import graph_panel
    y = graph_panel(f, y, "PT2",
        title="① 图谱：……（一句结论）",
        lanes=[("预训练中", 0, 2), ("扩长 mid-training", 2, 4)],   # 背景分区：(标签, 起列, 止列)，可省
        pos={"PT.4.1": (0, 0), "PT.4.2": (0, 1), ...},            # 每个知识点放在 (列, 行)，列 0..cols-1
        edges=[("PT.4.1", "PT.4.2", "FP32 主权重解决吞噬", "solve"), ...],
        cols=4, rows=6)
边类型 kind：solve（解决 / 修复，绿实线箭头）、cause（导致 / 暴露问题，红实线箭头）、evo（演进 / 替代，紫虚线箭头）、
use（依赖 / 用到，灰实线箭头）、pair（同一问题的两面，灰虚线无箭头）。
没写进 edges 的图内 related 关系不画；每张卡片底部自动列出它去别的图的关联（↗ 图号）。"""
from __future__ import annotations

import math

from mapfig import INK, MUTED, POINT, W, Fig, color, fig_of, points_of, text_width, wrap

KINDS = {"solve": ("#3E9A5C", False, True, "解决"), "cause": ("#D92D20", False, True, "导致"),
         "evo": ("#7C5CC4", True, True, "演进"), "use": ("#6B7280", False, True, "用到"),
         "pair": ("#9AA3B2", True, False, "两面")}


def _card(k, w):
    name = wrap(f"{k['id']} {k['name']}", 11.5, w - 26, 3)
    ess = wrap(k.get("essence") or k["core"][:40], 10, w - 26, 3)
    return name, ess


def graph_panel(f: Fig, y: int, fig: str, title: str, pos: dict, edges: list, cols: int, rows: int,
                lanes: list | None = None, card_w: int | None = None, row_gap: int = 46, ids: str = "") -> int:
    pts = {k["id"]: k for k in points_of(fig)}
    missing = set(pts) - set(pos)
    if missing:
        raise ValueError(f"graph_panel 缺位置：{sorted(missing)}")
    L, R = 56, W - 56
    colw = (R - L) / cols
    cw = card_w or min(240, colw - 34)
    mine = set(pts)
    lay = {}
    for kid, k in pts.items():
        name, ess = _card(k, cw)
        outs = sorted({fig_of(r["id"]) for r in k.get("related", []) if r["id"] not in mine and fig_of(r["id"])} - {fig})
        out_l = wrap("↗ " + " ".join(outs), 9, cw - 18, 2) if outs else []
        h = 12 + 15 * len(name) + 13 * len(ess) + 12 * len(out_l) + 6
        lay[kid] = (name, ess, out_l, h)
    row_h = [0] * rows
    for kid, (c, r) in pos.items():
        row_h[int(r)] = max(row_h[int(r)], lay[kid][3])
    top = y + 66 + (26 if lanes else 0)
    row_y, acc = [], top
    for hgt in row_h:
        row_y.append(acc)
        acc += hgt + row_gap
    h_panel = acc - y + 6
    f.section(y, h_panel, title, ids)
    if lanes:
        for i, (lab, c0, c1) in enumerate(lanes):
            x0, x1 = L + c0 * colw + 4, L + c1 * colw - 4
            f.rect(x0, top - 30, x1 - x0, acc - top + 20, "#F3F5F8" if i % 2 == 0 else "#FAFBFC", "#E3E7ED", 0.8, 10)
            f.text((x0 + x1) / 2, top - 12, lab, 12, "middle", "bold", MUTED)
    box = {}
    for kid, (c, r) in pos.items():
        cx = L + (c + 0.5) * colw
        h = lay[kid][3]
        bx, by = cx - cw / 2, row_y[int(r)] + (row_h[int(r)] - h) / 2
        box[kid] = (bx, by, cw, h)
    rowbot = {r: row_y[r] + row_h[r] for r in range(rows)}
    placed = []

    def bez(p0, p1, p2, p3, t):
        return tuple((1 - t) ** 3 * p0[i] + 3 * (1 - t) ** 2 * t * p1[i] + 3 * (1 - t) * t ** 2 * p2[i] + t ** 3 * p3[i] for i in (0, 1))

    def hits(rx, ry, rw, rh, rects):
        return sum(1 for (x, y_, w, h) in rects if rx < x + w and rx + rw > x and ry < y_ + h and ry + rh > y_)

    for a, b, lab, kind in edges:
        col, dash, head, _ = KINDS[kind]
        ax, ay, aw, ah = box[a]
        bx, by, bw, bh = box[b]
        (ca, ra), (cb, rb) = pos[a], pos[b]
        acx, bcx = ax + aw / 2, bx + bw / 2
        if ra == rb:
            base = rowbot[ra]
            sx, sy = (ax + aw * (0.75 if cb > ca else 0.25), ay + ah)
            ex, ey = (bx + bw * (0.25 if cb > ca else 0.75), by + bh)
            dip = base + row_gap * 0.85
            c1, c2 = (sx, dip), (ex, dip)
        elif ca == cb and abs(ra - rb) == 1:
            (sx, sy), (ex, ey) = ((acx, ay + ah), (bcx, by)) if rb > ra else ((acx, ay), (bcx, by + bh))
            c1, c2 = (sx, (sy + ey) / 2), (ex, (sy + ey) / 2)
        elif ca == cb:
            side = ax + aw
            sx, sy, ex, ey = side, ay + ah / 2, side, by + bh / 2
            bend = (colw - cw) / 2 + 6
            c1, c2 = (sx + bend * 1.3, sy), (ex + bend * 1.3, ey)
        else:
            (sx, sy), (ex, ey) = ((acx, ay + ah), (bcx, by)) if rb > ra else ((acx, ay), (bcx, by + bh))
            my = (sy + ey) / 2
            c1, c2 = (sx, my), (ex, my)
        f.path(f"M{sx:.1f} {sy:.1f} C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {ex:.1f} {ey:.1f}", col, 1.5, dash=dash)
        if head:
            ang = math.atan2(ey - c2[1], ex - c2[0])
            L9, W4 = 9, 4.5
            p = [(ex, ey), (ex - L9 * math.cos(ang) + W4 * math.sin(ang), ey - L9 * math.sin(ang) - W4 * math.cos(ang)),
                 (ex - L9 * math.cos(ang) - W4 * math.sin(ang), ey - L9 * math.sin(ang) + W4 * math.cos(ang))]
            f.out.append(f'<polygon points="{" ".join(f"{u:.1f},{v:.1f}" for u, v in p)}" fill="{col}"/>')
        if lab:
            lw = text_width(lab, 9.5) * 1.08 + 10
            best = None
            for i in range(4, 97):
                t = i / 100
                mx, my = bez((sx, sy), c1, c2, (ex, ey), t)
                r_ = (mx - lw / 2, my - 9, lw, 17)
                sc = hits(*r_, list(box.values())) * 1000 + hits(*r_, placed) * 900 + abs(t - 0.5) * 10
                if best is None or sc < best[0]:
                    best = (sc, mx, my)
            _, mx, my = best
            placed.append((mx - lw / 2, my - 9, lw, 17))
            f.rect(mx - lw / 2, my - 9, lw, 17, "#FFFFFF", col, 0.8, 8)
            f.text(mx, my + 3.5, lab, 9.5, "middle", "bold", col, halo=False)
    for kid, (bx, by, w, h) in box.items():
        name, ess, out_l, _ = lay[kid]
        c = color(kid)
        f.rect(bx, by, w, h, "#FFFFFF", c, 1.5, 8)
        f.rect(bx, by, 5, h, c, "none", 0, 2)
        ty = by + 18
        for ln in name:
            f.text(bx + 12, ty, ln, 11.5, "start", "bold", INK)
            ty += 15
        for ln in ess:
            f.text(bx + 12, ty, ln, 10, "start", "normal", MUTED)
            ty += 13
        for ln in out_l:
            f.text(bx + 12, ty, ln, 9, "start", "normal", c)
            ty += 12
    lx = R - 5 * 70
    for kind, (col, dash, head, lab) in KINDS.items():
        f.line(lx, y + 44, lx + 22, y + 44, col, 1.6, dash=dash)
        f.text(lx + 27, y + 48, lab, 10, "start", "normal", col)
        lx += 70
    return y + h_panel + 20


def related_edges(fig: str) -> list[tuple[str, str, str]]:
    """图内 related 关系（去重）和它们的原因，给画 edges 时挑用。"""
    mine = {k["id"] for k in points_of(fig)}
    seen, out = set(), []
    for k in points_of(fig):
        for r in k.get("related", []):
            key = tuple(sorted((k["id"], r["id"])))
            if r["id"] in mine and key not in seen and r["id"] != k["id"]:
                seen.add(key)
                out.append((k["id"], r["id"], r["why"]))
        for t in k.get("timeline", []):
            key = tuple(sorted((k["id"], t.get("link") or "")))
            if t.get("link") in mine and key not in seen and t["link"] != k["id"]:
                seen.add(key)
                out.append((k["id"], t["link"], "演进：" + t["title"]))
    return out

"""看图就懂的原理图：代码画 SVG 的工具包。

用法：
    import sys; sys.path.insert(0, "<skill>/scripts")
    from figkit import Fig
    f = Fig(1200, 900, "标题", "一句副标题")
    y = f.section(96, 360, "① 场景：……", "ID-01")
    ...
    f.save("out/xxx.svg")          # 同时出 PNG（rsvg-convert -z 1.5）并跑 check_svg 检查

坐标一律用 SVG 像素；文字自动加白描边并最后绘制（压在线和框上面）。
"""
from __future__ import annotations

import math
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

FONT = "PingFang SC, Helvetica, sans-serif"
INK, MUTED = "#1F2937", "#5B6474"
KIND = {"attn": ("#FDEBD3", "#E0893A"), "ffn": ("#DCEBFA", "#3F86CC"), "norm": ("#FFF4C2", "#C9A227"),
        "idx": ("#DFF3E4", "#3E9A5C"), "emb": ("#FBDDE6", "#CC5B83"), "gray": ("#F6F7F9", "#8A94A6"),
        "purple": ("#ECE6FA", "#7C5CC4")}
GREEN, ORANGE, BLUE, RED, DARK, PURPLE = "#3E9A5C", "#E0893A", "#3F86CC", "#D92D20", "#B45309", "#7C5CC4"
HW = {"cpu": ("#F1F5F9", "#64748B"), "hbm": ("#F6F7F9", "#8A94A6"), "sram": ("#DCEBFA", "#3F86CC"),
      "ssd": ("#F3EEE7", "#8B6F47"), "net": ("#ECE6FA", "#7C5CC4")}


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text_width(s: str, size: float) -> float:
    """估算宽度：中文 = 字号，西文 ≈ 0.55 字号（PingFang）。"""
    s = re.sub(r"[_^]\{([^}]*)\}", r"\1", s)
    return sum(size if unicodedata.east_asian_width(ch) in "WF" else size * 0.55 for ch in s)


def rich(s: str, size: float) -> str:
    """a_{b} 下标、a^{b} 上标 → tspan；不要嵌套。"""
    parts, pos = [], 0
    for m in re.finditer(r"([_^])\{([^}]*)\}", s):
        parts += [("n", s[pos:m.start()]), ("sub" if m[1] == "_" else "sup", m[2])]
        pos = m.end()
    parts.append(("n", s[pos:]))
    res, shift = [], 0.0
    for kind, txt in parts:
        if not txt:
            continue
        target = {"n": 0.0, "sub": size * 0.28, "sup": -size * 0.38}[kind]
        fs = size if kind == "n" else size * 0.68
        res.append(f'<tspan dy="{target - shift:.1f}" font-size="{fs:.1f}">{_esc(txt)}</tspan>')
        shift = target
    return "".join(res)


class Fig:
    def __init__(self, w: int, h: int, title: str = "", subtitle: str = ""):
        self.w, self.h, self.out = w, h, []
        self.S = 8
        if title:
            self.text(w / 2, 44, title, 26, "middle", "bold")
        if subtitle:
            self.text(w / 2, 72, subtitle, 13, "middle", color=MUTED)

    # ---------- 基本图元 ----------
    def text(self, x, y, s, size=13, anchor="start", weight="normal", color=INK, rotate=None, halo=True):
        """halo=False：写在深色块上的白字不要白描边。"""
        rot = f' transform="rotate({rotate} {x} {y})"' if rotate else ""
        h = ' stroke="#fff" stroke-width="3" stroke-linejoin="round" paint-order="stroke"' if halo else ""
        self.out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" text-anchor="{anchor}" '
                        f'font-weight="{weight}" fill="{color}"{h}{rot}>{rich(str(s), size)}</text>')

    def rect(self, x, y, w, h, fill="#fff", stroke="none", sw=1.0, r=0, op=1.0, dash=False):
        d = ' stroke-dasharray="6 4"' if dash else ""
        self.out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{fill}" '
                        f'stroke="{stroke}" stroke-width="{sw}" fill-opacity="{op}"{d}/>')

    def box(self, x, y, w, h, kind="gray", r=8, dash=False, sw=1.6):
        fill, stroke = KIND.get(kind) or HW[kind]
        self.rect(x, y, w, h, fill, stroke, sw, r, dash=dash)

    def line(self, x1, y1, x2, y2, color="#9AA3B2", sw=1.0, dash=False):
        d = ' stroke-dasharray="5 3"' if dash else ""
        self.out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{sw}"{d}/>')

    def arrow(self, x1, y1, x2, y2, color="#4B5563", sw=1.6, label="", lsize=11):
        """箭头头部固定大小（不随线宽变大）；粗管道用 pipe()。"""
        self.line(x1, y1, x2, y2, color, sw)
        a = math.atan2(y2 - y1, x2 - x1)
        L, Wd = 9, 4.5
        p = [(x2, y2), (x2 - L * math.cos(a) + Wd * math.sin(a), y2 - L * math.sin(a) - Wd * math.cos(a)),
             (x2 - L * math.cos(a) - Wd * math.sin(a), y2 - L * math.sin(a) + Wd * math.cos(a))]
        self.out.append(f'<polygon points="{" ".join(f"{u:.1f},{v:.1f}" for u, v in p)}" fill="{color}"/>')
        if label:
            self.text((x1 + x2) / 2, (y1 + y2) / 2 - 6, label, lsize, "middle", color=color)

    def curve(self, x1, y1, x2, y2, bend=-40, color="#4B5563", sw=1.6, label="", lsize=11.5):
        """二次贝塞尔弯箭头，bend 为中点法向偏移。"""
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy) or 1
        cx, cy = mx - dy / n * bend, my + dx / n * bend
        self.out.append(f'<path d="M{x1:.1f} {y1:.1f} Q {cx:.1f} {cy:.1f} {x2:.1f} {y2:.1f}" fill="none" stroke="{color}" stroke-width="{sw}"/>')
        tx, ty = x2 - (x2 - cx) * 0.01, y2 - (y2 - cy) * 0.01
        self.arrow(tx, ty, x2, y2, color, sw)
        if label:
            self.text(0.25 * x1 + 0.5 * cx + 0.25 * x2, 0.25 * y1 + 0.5 * cy + 0.25 * y2 - 6, label, lsize, "middle", "bold", color)

    def path(self, d, color="#4B5563", sw=1.6, fill="none", dash=False):
        da = ' stroke-dasharray="6 4"' if dash else ""
        self.out.append(f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="{sw}"{da}/>')

    def ellipse(self, cx, cy, rx, ry, fill="none", stroke=BLUE, sw=1.6, dash=False):
        da = ' stroke-dasharray="6 4"' if dash else ""
        self.out.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{da}/>')

    def dot(self, x, y, r=5, fill="#fff", stroke=ORANGE, sw=1.4):
        self.out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def plus(self, cx, cy, r=11):
        self.dot(cx, cy, r, "#fff", "#4B5563", 1.6)
        self.path(f"M{cx - 6} {cy}H{cx + 6}M{cx} {cy - 6}V{cy + 6}")

    # ---------- 版式 ----------
    def section(self, y, h, title, ids="", kind="gray"):
        """一个面板：灰色虚线框 + 一句结论式标题（标题写结论，不写“示意图”）。返回内容起始 y。"""
        self.box(30, y, self.w - 60, h, kind, 12, dash=True, sw=1.2)
        self.text(48, y + 28, title, 17, "start", "bold")
        if ids:
            self.text(self.w - 48, y + 28, ids, 11.5, "end", color=MUTED)
        return y + 56

    def pill(self, x, y, s, color=BLUE, size=11.5):
        w = text_width(s, size) + 20
        self.rect(x, y, w, size + 12, "#fff", color, 1.2, (size + 12) / 2)
        self.text(x + w / 2, y + size + 3, s, size, "middle", "bold", color)
        return x + w

    def chain(self, x, y, items, color=BLUE, gap=26, size=11.5):
        """因果链 / 做法链：A → B → C（每项一个短语）。"""
        for i, s in enumerate(items):
            x2 = self.pill(x, y, s, color, size)
            if i < len(items) - 1:
                self.arrow(x2 + 3, y + (size + 12) / 2, x2 + gap - 3, y + (size + 12) / 2, color, 1.3)
            x = x2 + gap
        return x

    # ---------- 张量 ----------
    def px(self, n):
        return self.S * math.log2(max(n, 2) / 16) if n >= 32 else 8

    def grid(self, x, y, w, h, kind="ffn", rows=4, cols=4, dark_cols=0, total_cols=0):
        fill, stroke = KIND[kind]
        self.rect(x, y, w, h, fill, stroke, 1.4)
        if dark_cols and total_cols:
            self.out.append(f'<rect x="{x}" y="{y}" width="{w * dark_cols / total_cols:.1f}" height="{h}" fill="{stroke}" opacity="0.55"/>')
        for i in range(1, rows):
            self.line(x, y + h * i / rows, x + w, y + h * i / rows, stroke, 0.6)
        for j in range(1, cols):
            self.line(x + w * j / cols, y, x + w * j / cols, y + h, stroke, 0.6)

    def matrix(self, x, y, rows, cols, kind, name, left=None, bottom=None, size=None, dark_cols=0):
        """矩阵块：高 = 行、宽 = 列（对数比例，self.S 控制缩放）；左标行维，下标列维。返回 (w, h)。"""
        w, h = size or (self.px(cols), self.px(rows))
        self.grid(x, y, w, h, kind, 4, 4, dark_cols, cols)
        self.text(x + w / 2, y + h / 2 + 5, name, 13, "middle", "bold")
        self.text(x - 5, y + h / 2, left if left is not None else f"{rows:,}", 10, "middle", color=MUTED, rotate=-90)
        self.text(x + w / 2, y + h + 13, bottom if bottom is not None else f"{cols:,}", 10, "middle", color=MUTED)
        return w, h

    def cells(self, x, y, values, cw=14, ch=14, color=(224, 137, 58), vmax=None, gap=1, hot=(), stroke=None, cols=None):
        """一行（或 cols 换行）带深浅的格子：值越大越深；hot 里的下标描红边。热力图、注意力权重、块分都用它。"""
        vmax = vmax or max(values) or 1
        for k, v in enumerate(values):
            r_, c_ = divmod(k, cols) if cols else (0, k)
            a = max(0.06, min(1.0, v / vmax))
            st = RED if k in hot else (stroke or f"rgb{color}")
            self.rect(x + c_ * (cw + gap), y + r_ * (ch + gap), cw, ch, f"rgba{(*color, round(a, 2))}", st, 1.4 if k in hot else 0.4)

    def bars(self, x, y, values, labels=(), bw=22, hmax=80, color=BLUE, vmax=None, fmt="{:.2f}", gap=8, hot=()):
        """柱状对比（底对齐在 y + hmax）；值写在柱顶。"""
        vmax = vmax or max(values) or 1
        for k, v in enumerate(values):
            h = hmax * v / vmax
            bx = x + k * (bw + gap)
            self.rect(bx, y + hmax - h, bw, max(h, 0.5), RED if k in hot else color, "none", 0, 2)
            self.text(bx + bw / 2, y + hmax - h - 4, fmt.format(v), 9.5, "middle", "bold")
            if k < len(labels):
                self.text(bx + bw / 2, y + hmax + 13, labels[k], 9.5, "middle", color=MUTED)

    def stacked(self, x, y, w, h, parts, show_pct=True):
        """100% 堆叠条：parts = [(值, 颜色, 标签)]。用于时间 / 字节 / 参数构成。"""
        tot = sum(p[0] for p in parts) or 1
        for v, col, lab in parts:
            ww = w * v / tot
            self.rect(x, y, ww, h, col)
            lab = f"{lab} {v / tot * 100:.1f}%" if show_pct else lab
            if ww > text_width(lab, 10.5) + 8:
                self.text(x + ww / 2, y + h / 2 + 4, lab, 10.5, "middle", "bold", "#fff", halo=False)
            x += ww

    def timebar(self, x, y, items, scale, h=18, label_w=150):
        """时间账：items = [(名字, 微秒, 颜色)]，scale = 每微秒像素；条后写数值。"""
        for k, (name, us, col) in enumerate(items):
            yy = y + k * (h + 10)
            self.text(x + label_w - 8, yy + h - 4, name, 11.5, "end")
            self.rect(x + label_w, yy, max(us * scale, 1.5), h, col, "none", 0, 3)
            self.text(x + label_w + us * scale + 6, yy + h - 4, f"{us:g} µs", 11, "start", "bold", col)

    def numberline(self, x, y, w, lo, hi, step, marks=(), label="", color=INK, tick_labels=True):
        """数轴：刻度 step；marks = [(原值, 存下/变换后的值)]：空心 = 原值，实心 = 结果。量化、舍入、阈值都用它。"""
        if label:
            self.text(x, y - 30, label, 11.5, "start", "bold", color)
        self.line(x, y, x + w, y, "#8A94A6")
        t = math.ceil(lo / step) * step
        while t <= hi + 1e-12:
            xt = x + w * (t - lo) / (hi - lo)
            self.line(xt, y - 6, xt, y + 6, "#8A94A6")
            if tick_labels:
                self.text(xt, y + 19, f"{t:g}", 9.5, "middle", color=MUTED)
            t += step
        for a, b in marks:
            xa, xb = x + w * (a - lo) / (hi - lo), x + w * (b - lo) / (hi - lo)
            self.dot(xa, y, 4, "#fff", color)
            self.dot(xb, y, 4, color, color)
            self.text((xa + xb) / 2, y - 9, f"{a:g} → {b:g}，差 {abs(a - b):.3g}", 10.5, "middle", "bold", color)

    def plane(self, cx, cy, r, vecs=()):
        """二维平面 + 向量：vecs = [(角度 rad, 长度比例 0–1, 颜色, 标签)]。旋转、角度、方向用它。"""
        self.dot(cx, cy, r, "#fff", "#C3C9D3", 1)
        self.line(cx - r - 5, cy, cx + r + 5, cy, "#E3E6EB")
        self.line(cx, cy - r - 5, cx, cy + r + 5, "#E3E6EB")
        for ang, ln, col, lab in vecs:
            x2, y2 = cx + r * ln * math.cos(ang), cy - r * ln * math.sin(ang)
            self.line(cx, cy, x2, y2, col, 2.2)
            self.dot(x2, y2, 3, col, col)
            if lab:
                self.text(x2 + 9 * math.cos(ang), y2 - 9 * math.sin(ang) + 4, lab, 11, "middle", "bold", col)

    def trap(self, x, cy, w, h_in, h_out, kind="idx", name="", sub=""):
        """投影梯形：左边高 h_in、右边高 h_out。降维（4096 → 8）画成收窄，升维画成张开；瓶颈、Adapter、编码器都用它。"""
        fill, stroke = KIND[kind]
        pts = [(x, cy - h_in / 2), (x + w, cy - h_out / 2), (x + w, cy + h_out / 2), (x, cy + h_in / 2)]
        self.out.append(f'<polygon points="{" ".join(f"{u:.1f},{v:.1f}" for u, v in pts)}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        if name:
            self.text(x + w / 2, cy + 5, name, 14, "middle", "bold")
        if sub:
            self.text(x + w / 2, cy + max(h_in, h_out) / 2 + 16, sub, 10.5, "middle", color=MUTED)

    def vec(self, x, y, values=None, n=None, kind="emb", cell=22, vertical=False, name="", fmt="{:g}", hot=(), zero_blank=False):
        """向量：values 给了就在每格写数值（数值例子用），否则画 n 格的条（形状示意）。返回 (w, h)。"""
        fill, stroke = KIND[kind]
        k = len(values) if values is not None else n
        for i in range(k):
            cx, cy = (x, y + i * cell) if vertical else (x + i * cell, y)
            v = None if values is None else values[i]
            blank = zero_blank and v == 0
            self.rect(cx, cy, cell, cell, "#FFFFFF" if blank else fill, RED if i in hot else stroke, 1.6 if i in hot else 1)
            if v is not None:
                self.text(cx + cell / 2, cy + cell / 2 + 4, fmt.format(v), 10.5 if cell >= 24 else 9.5, "middle", "bold")
        w, h = (cell, k * cell) if vertical else (k * cell, cell)
        if name:
            if vertical:
                self.text(x + w / 2, y - 8, name, 12, "middle", "bold")
            else:
                self.text(x - 8, y + cell / 2 + 4, name, 12, "end", "bold")
        return w, h

    def hw(self, x, y, w, h, kind, name, sub=""):
        """硬件框：cpu / hbm / sram / ssd / net。数据搬运用 curve(label="读 32 MiB") 连，耗时用 timebar。"""
        self.box(x, y, w, h, kind, 10, sw=1.8)
        self.text(x + 16, y + 26, name, 15, "start", "bold")
        if sub:
            self.text(x + 16, y + 46, sub, 11.5, color=MUTED)

    def pipe(self, x, y, length, width, color=BLUE, label=""):
        """粗管道箭头：宽度 ∝ 搬运量（建议用 log 字节）。"""
        head = min(width * 1.6, 30)
        self.rect(x, y - width / 2, length - head, width, color, op=0.85)
        self.out.append(f'<polygon points="{x + length - head},{y - width / 2 - 4} {x + length},{y} {x + length - head},{y + width / 2 + 4}" fill="{color}" fill-opacity="0.85"/>')
        if label:
            self.text(x + (length - head) / 2, y - width / 2 - 6, label, 11, "middle", "bold", color)

    def verdict(self, x, y, ok: bool, s, size=12):
        self.text(x, y, ("✓ " if ok else "✗ ") + s, size, "start", "bold", GREEN if ok else RED)

    # ---------- 输出 ----------
    def svg(self) -> str:
        body = "".join(sorted(self.out, key=lambda e: e.startswith("<text")))
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">'
                f'<rect width="{self.w}" height="{self.h}" fill="#FFFFFF"/>{body}</svg>')

    def save(self, path, png=True, check=True, zoom=1.5) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.svg(), encoding="utf-8")
        if png:
            subprocess.run(["rsvg-convert", "-z", str(zoom), "-f", "png", "-o", str(p.with_suffix(".png")), str(p)], check=True)
        if check:
            sys.path.insert(0, str(Path(__file__).parent))
            from check_svg import check
            for msg in check(p):
                print("⚠", msg)
        return p

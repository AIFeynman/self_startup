"""MiniMax-M4 课程结构图的共用画法：矩阵块按维度对数比例、文字带白描边且画在最上层。"""
from __future__ import annotations

import math
import re
from pathlib import Path

S = 8
FONT = "PingFang SC, Helvetica, sans-serif"
C = {"attn": ("#FDEBD3", "#E0893A"), "ffn": ("#DCEBFA", "#3F86CC"), "norm": ("#FFF4C2", "#C9A227"),
     "idx": ("#DFF3E4", "#3E9A5C"), "emb": ("#FBDDE6", "#CC5B83"), "gray": ("#F6F7F9", "#8A94A6")}
INK, MUTED = "#1F2937", "#5B6474"
out: list[str] = []


def px(n: int) -> float:
    return S * math.log2(n / 16)


def rich(s: str, size: float) -> str:
    """a_{b} 下标、a^{b} 上标 → tspan。"""
    parts, pos = [], 0
    for m in re.finditer(r"([_^])\{([^}]*)\}", s):
        parts.append(("n", s[pos:m.start()]))
        parts.append(("sub" if m[1] == "_" else "sup", m[2]))
        pos = m.end()
    parts.append(("n", s[pos:]))
    res, shift = [], 0.0
    for kind, txt in parts:
        if not txt:
            continue
        target = {"n": 0.0, "sub": size * 0.28, "sup": -size * 0.38}[kind]
        fs = size if kind == "n" else size * 0.68
        txt = txt.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        res.append(f'<tspan dy="{target - shift:.1f}" font-size="{fs:.1f}">{txt}</tspan>')
        shift = target
    return "".join(res)


def text(x, y, s, size=14, anchor="start", weight="normal", color=INK, rotate=None):
    rot = f' transform="rotate({rotate} {x} {y})"' if rotate else ""
    out.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" text-anchor="{anchor}" '
               f'font-weight="{weight}" fill="{color}" stroke="#fff" stroke-width="3" stroke-linejoin="round" paint-order="stroke"{rot}>{rich(s, size)}</text>')


def box(x, y, w, h, kind, r=8, dash=False, sw=1.6):
    fill, stroke = C[kind]
    d = ' stroke-dasharray="6 4"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def label_box(cx, y, w, h, kind, s, size=14, weight="normal"):
    box(cx - w / 2, y, w, h, kind)
    text(cx, y + h / 2 + size * 0.36, s, size, "middle", weight)


def grid(x, y, w, h, kind, rows=0, cols=0, dark_cols=0):
    fill, stroke = C[kind]
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
    if dark_cols and cols:
        out.append(f'<rect x="{x}" y="{y}" width="{w * dark_cols / cols}" height="{h}" fill="{stroke}" opacity="0.55"/>')
    for i in range(1, rows):
        out.append(f'<line x1="{x}" y1="{y + h * i / rows}" x2="{x + w}" y2="{y + h * i / rows}" stroke="{stroke}" stroke-width="0.6" opacity="0.6"/>')
    for j in range(1, cols):
        out.append(f'<line x1="{x + w * j / cols}" y1="{y}" x2="{x + w * j / cols}" y2="{y + h}" stroke="{stroke}" stroke-width="0.6" opacity="0.6"/>')


def matrix(x, y, rows, cols, kind, name, left, bottom):
    """权重矩阵块：高 = 行数，宽 = 列数（对数比例）；左边标行维，下边标列维。返回 (宽, 高)。"""
    w, h = px(cols), px(rows)
    grid(x, y, w, h, kind, 4, 4)
    text(x + w / 2, y + h / 2 + 5, name, 14, "middle", "bold")
    text(x - 6, y + h / 2, left, 11, "middle", color=MUTED, rotate=-90)
    text(x + w / 2, y + h + 15, bottom, 11, "middle", color=MUTED)
    return w, h


def arrow(x1, y1, x2, y2, color="#4B5563", sw=1.6):
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}" marker-end="url(#ah)"/>')


def path(d, color="#4B5563", sw=1.6, end=True):
    m = ' marker-end="url(#ah)"' if end else ""
    out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{m}/>')


def plus(cx, cy):
    out.append(f'<circle cx="{cx}" cy="{cy}" r="11" fill="#fff" stroke="#4B5563" stroke-width="1.6"/>')
    out.append(f'<path d="M{cx - 6} {cy}H{cx + 6}M{cx} {cy - 6}V{cy + 6}" stroke="#4B5563" stroke-width="1.6"/>')


def save(name: str, w: int, h: int) -> Path:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
           '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
           '<path d="M0 0L10 5L0 10z" fill="#4B5563"/></marker></defs>'
           f'<rect width="{w}" height="{h}" fill="#FFFFFF"/>' + "".join(sorted(out, key=lambda e: e.startswith("<text"))) + "</svg>")
    p = Path(__file__).with_name(name)
    p.write_text(svg, encoding="utf-8")
    return p


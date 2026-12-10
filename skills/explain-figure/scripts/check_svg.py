"""检查一张 SVG 原理图：文字出界、文字互相重叠、单行过长（说明段落的信号）、字号过小。
可选把 PNG 切成若干段，逐段放大看。

    python check_svg.py out/x.svg            # 只列问题
    python check_svg.py out/x.svg --crops /tmp/crops   # 另外按 700px 高切 PNG
宽度按字符估算（中文 = 字号，西文 ≈ 0.58 字号），只用来报可疑处，最终以放大看图为准。
"""
from __future__ import annotations

import html
import re
import sys
import unicodedata
from pathlib import Path

TEXT = re.compile(r'<text x="([\d.\-]+)" y="([\d.\-]+)"[^>]*font-size="([\d.]+)" text-anchor="(\w+)"([^>]*)>(.*?)</text>')
TSPAN = re.compile(r'<tspan[^>]*font-size="([\d.]+)"[^>]*>(.*?)</tspan>')
MAX_CHARS = 60


def _w(s: str, size: float) -> float:
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return sum(size if unicodedata.east_asian_width(ch) in "WF" else size * 0.55 for ch in s)


def boxes(svg: str):
    for m in TEXT.finditer(svg):
        x, y, size, anchor, attrs, inner = float(m[1]), float(m[2]), float(m[3]), m[4], m[5], m[6]
        spans = TSPAN.findall(inner) or [(size, inner)]
        raw = "".join(t for _, t in spans)
        w = sum(_w(t, float(fs)) for fs, t in spans)
        if "rotate(" in attrs:
            yield raw, (x - size / 2, y - w / 2, x + size / 2, y + w / 2), size
            continue
        x0 = {"start": x, "middle": x - w / 2, "end": x - w}[anchor]
        yield raw, (x0, y - size * 0.85, x0 + w, y + size * 0.2), size


def check(path) -> list[str]:
    svg = Path(path).read_text(encoding="utf-8")
    W, H = (float(v) for v in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups())
    bs = list(boxes(svg))
    msgs = []
    for t, (x0, y0, x1, y1), size in bs:
        if x0 < 2 or y0 < 2 or x1 > W - 2 or y1 > H - 2:
            msgs.append(f"出界：「{t[:30]}」 x={x0:.0f}–{x1:.0f} y={y0:.0f}")
        n = len(re.sub(r"\s", "", t))
        if n > MAX_CHARS:
            msgs.append(f"太长（{n} 字，像说明段落，考虑改成图）：「{t[:30]}…」")
        if size < 8:
            msgs.append(f"字太小（{size}px）：「{t[:20]}」")
    for i in range(len(bs)):
        for j in range(i + 1, len(bs)):
            a, b = bs[i][1], bs[j][1]
            ox, oy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            if ox > 6 and oy > 3:
                msgs.append(f"重叠：「{bs[i][0][:20]}」 与 「{bs[j][0][:20]}」 @ ({max(a[0], b[0]):.0f}, {max(a[1], b[1]):.0f})")
    return msgs


def crops(png: Path, outdir: Path, step=1050):
    from PIL import Image
    im = Image.open(png)
    outdir.mkdir(parents=True, exist_ok=True)
    for k, top in enumerate(range(0, im.height, step)):
        p = outdir / f"{png.stem}_{k:02d}.png"
        im.crop((0, top, im.width, min(im.height, top + step + 60))).save(p)
        print(p)


if __name__ == "__main__":
    p = Path(sys.argv[1])
    ms = check(p)
    print("\n".join(ms) if ms else "未发现出界 / 重叠 / 长段落")
    if "--crops" in sys.argv:
        crops(p.with_suffix(".png"), Path(sys.argv[sys.argv.index("--crops") + 1]))

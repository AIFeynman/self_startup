"""核对 207 个知识点是否都画进了图：每个 id 必须出现在其所属图的 SVG 文字里。
用法：python practice/courses/minimax-m4/assets/check_coverage.py"""
import json
import re
from pathlib import Path

ASSETS = Path(__file__).resolve().parent
SPEC = ASSETS.parent / "spec"
NAMES = {"A1": "m4-layer-structure-shapes.svg", "A2": "m4-shared-kv.svg", "A3": "m4-msa2-select.svg"}

points = {p["id"]: p for p in json.loads((SPEC / "points.json").read_text(encoding="utf-8"))}
seen, missing_fig, missing_id = set(), [], []
for d in json.loads((SPEC / "diagrams.json").read_text(encoding="utf-8")):
    svg = ASSETS / NAMES.get(d["id"], f"m4-{d['id'].lower()}.svg")
    ids = sorted({i for pn in d["panels"] for i in pn[3]})
    if not svg.is_file():
        missing_fig.append(d["id"])
        continue
    txt = re.sub(r"<[^>]+>", "", svg.read_text(encoding="utf-8"))
    for i in ids:
        (seen.add(i) if i in txt else missing_id.append(f"{d['id']}:{i}"))
print(f"已画进图的知识点 {len(seen)} / {len(points)}（改进 {sum(points[i]['kind'] == '改进' for i in seen)} / "
      f"{sum(p['kind'] == '改进' for p in points.values())}）")
print("还没出图：", " ".join(missing_fig) or "无")
print("图里缺 id：", " ".join(missing_id) or "无")

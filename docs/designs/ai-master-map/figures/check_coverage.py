"""核对技术地图的内容是否全部上图：知识点 ID、每个演进节点（年份 + 标题）、每条引用文献（短名）。
用法：python docs/designs/ai-master-map/figures/check_coverage.py [图 id ...]"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import HERE, PLAN, node_title, points_of, ref_short  # noqa: E402


def flat(s: str) -> str:
    return re.sub(r"\s+", "", s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def need(fig: str) -> dict[str, set[str]]:
    ids, nodes, refs = set(), set(), set()
    for k in points_of(fig):
        ids.add(k["id"])
        for t in k.get("timeline", []):
            nodes.add(node_title(t))
            refs.update(ref_short(r) for r in t.get("refs", []))
        refs.update(ref_short(p) for p in k.get("papers", []))
    return {"知识点": ids, "演进节点": nodes, "文献": refs}


figs = sys.argv[1:] or [g for g in PLAN if PLAN[g]["subs"]]
tot = {"知识点": [0, 0], "演进节点": [0, 0], "文献": [0, 0]}
missing_fig = []
for g in figs:
    svg = HERE / PLAN[g]["file"].replace(".png", ".svg")
    if not svg.is_file():
        missing_fig.append(g)
        continue
    txt = flat("".join(re.sub(r"<[^>]+>", "", t) for t in re.findall(r"<text[^>]*>(.*?)</text>", svg.read_text(encoding="utf-8"))))
    for kind, req in need(g).items():
        miss = sorted(r for r in req if flat(r) not in txt)
        tot[kind][0] += len(req) - len(miss)
        tot[kind][1] += len(req)
        if miss:
            print(f"{g} 缺{kind} {len(miss)}：", "；".join(miss[:8]))
print("；".join(f"{k} {a}/{b}" for k, (a, b) in tot.items()))
print("还没出图：", " ".join(missing_fig) or "无")

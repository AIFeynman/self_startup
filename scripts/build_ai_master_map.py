"""AI 技术总纲地图：按骨架组装、覆盖校验、渲染单文件 HTML、把论文 / 项目落位到知识点。

用法：
  python scripts/build_ai_master_map.py assemble docs/designs/ai-master-map/v3   # skeleton + v3 分片（缺的用 v2 合并顶上）→ map.json
  python scripts/build_ai_master_map.py build                    # 校验 + 生成 HTML
  python scripts/build_ai_master_map.py match "标题 摘要…" [--top 8]
"""
import glob
import html
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "docs/designs/ai-master-map"
MAP = DATA_DIR / "map.json"
V2 = DATA_DIR / "v2_map.json"
M4 = DATA_DIR / "m4_points.json"
V1 = DATA_DIR / "v1_details.json"
TAX = ROOT / "app/modules/paper_taxonomy.json"
HTML = ROOT / "docs/designs/2026-12-06-ai-master-map.html"
TEMPLATE = DATA_DIR / "template.html"
FIGS = DATA_DIR / "figures"

COLORS = {
    "F": "#64748b", "A": "#2563eb", "D": "#059669", "PT": "#0d9488", "PO": "#7c3aed",
    "RL": "#c026d3", "SYS": "#d97706", "INF": "#ea580c", "AG": "#0891b2", "EV": "#db2777",
    "SAF": "#dc2626", "KR": "#4f46e5", "MM": "#16a34a", "REC": "#a16207", "ML": "#78716c",
}
DIMS = {"算法", "架构", "工程", "数据", "评测", "产品"}
RELS = {"起点", "改进", "替代", "扩展", "工程化", "反思", "案例"}
PLAIN_LIMITS = {"essence": 40, "story": 350}
LISTS = ("details", "open", "m4", "courses", "papers", "oss", "kw", "v1")


def skeleton():
    spec = importlib.util.spec_from_file_location("skeleton", DATA_DIR / "skeleton.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def lessons():
    out = {}
    for f in sorted(glob.glob(str(ROOT / "practice/courses/*/[0-9]*.md"))):
        p = Path(f)
        num = p.name.split("-")[0].split(".")[0]
        lines = p.read_text(encoding="utf-8").splitlines()
        title = next((l.lstrip("# ").strip() for l in lines if l.startswith("#")), p.stem)
        out[f"{p.parent.name}/{num}"] = {"title": title, "file": str(p.relative_to(ROOT))}
    return out


def tax_codes():
    t = json.loads(TAX.read_text(encoding="utf-8"))
    return {c["code"]: {"name": c["name"], "domain": d["name"]} for d in t["domains"] for c in d["children"]}


def uniq(xs):
    return list(dict.fromkeys(json.dumps(x, ensure_ascii=False, sort_keys=True) if isinstance(x, dict) else x for x in xs))


def from_v2(new_id, olds, v2):
    pts = [v2[o] for o in olds]
    head = pts[0]
    merged = {
        "id": new_id, "name": head["name"], "from": olds, "deep": False,
        "dims": list(dict.fromkeys(d for p in pts for d in p.get("dims", [])))[:3],
        "core": " ".join(p["core"] for p in pts),
        "keypoints": [], "formulas": [], "cases": [], "quiz": [], "related": [],
        "timeline": [{"year": "", "title": i["name"], "rel": "改进", "problem": "", "change": i["gist"], "effect": "",
                      "refs": i.get("refs", []), "link": "", "case": ""} for p in pts for i in p.get("improvements", [])],
    }
    for k in LISTS:
        vals = [x for p in pts for x in p.get(k, [])]
        merged[k] = [{"tag": "", "text": x} for x in uniq(vals)] if k == "details" else uniq(vals)
    return merged


def assemble(v3_dir):
    sk = skeleton()
    v2_pillars = json.loads(V2.read_text(encoding="utf-8"))["pillars"]
    v2 = {t["id"]: t for p in v2_pillars for s in p["subs"] for t in s["points"]}
    v2_sub_tax = {t["id"]: s.get("tax", []) for p in v2_pillars for s in p["subs"] for t in s["points"]}
    frags = {}
    for f in glob.glob(str(Path(v3_dir) / "*.json")):
        for s in json.loads(Path(f).read_text(encoding="utf-8")):
            frags[s["id"]] = s
    pillars = []
    for pid, name, en, subs in sk.PILLARS:
        out_subs = []
        for sid, sname, groups in subs:
            olds = [g.split("+") for g in groups]
            if sid in frags:
                s = frags[sid]
                for t in s["points"]:
                    t["deep"] = True
                out_subs.append({**s, "id": sid, "name": sname})
                continue
            out_subs.append({
                "id": sid, "name": sname, "en": "", "summary": "", "lineage": "",
                "tax": list(dict.fromkeys(c for g in olds for o in g for c in v2_sub_tax[o])),
                "points": [from_v2(f"{sid}.{i}", g, v2) for i, g in enumerate(olds, 1)],
            })
        pillars.append({"id": pid, "name": name, "en": en, "subs": out_subs})
    MAP.write_text(json.dumps({"version": "v3", "rules": sk.RULES, "pillars": pillars}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"assembled {sum(len(p['subs']) for p in pillars)} subs ({len(frags)} deep) → {MAP.relative_to(ROOT)}")


def iter_points(pillars):
    for p in pillars:
        for s in p["subs"]:
            for pt in s["points"]:
                yield p, s, pt


def validate(pillars):
    errs, ids = [], set()
    global warns
    warns = []
    les, tax = lessons(), tax_codes()
    m4 = json.loads(M4.read_text(encoding="utf-8"))
    v1 = json.loads(V1.read_text(encoding="utf-8"))
    v2_ids = {t["id"] for p in json.loads(V2.read_text(encoding="utf-8"))["pillars"] for s in p["subs"] for t in s["points"]}
    seen = {"m4": set(), "courses": set(), "tax": set(), "v1": set(), "v2": set()}
    for p in pillars:
        for s in p["subs"]:
            for c in s.get("tax", []):
                (seen["tax"].add(c) if c in tax else errs.append(f"{s['id']} 未知 tax {c}"))
    all_ids = {pt["id"] for _, _, pt in iter_points(pillars)}
    for p, s, pt in iter_points(pillars):
        pid = pt["id"]
        if pid in ids:
            errs.append(f"重复 ID {pid}")
        ids.add(pid)
        if not pid.startswith(s["id"] + "."):
            errs.append(f"知识点 ID 不属于子方向: {pid}")
        errs += [f"{pid} 未知 dim {d}" for d in pt.get("dims", []) if d not in DIMS]
        errs += [f"{pid} 未知 rel {e.get('rel')}" for e in pt.get("timeline", []) if pt.get("deep") and e.get("rel") not in RELS]
        errs += [f"{pid} 关联到不存在的 {r['id']}" for r in pt.get("related", []) if r["id"] not in all_ids]
        errs += [f"{pid} 时间线链接到不存在的 {e['link']}" for e in pt.get("timeline", []) if e.get("link") and e["link"] not in all_ids]
        if pt.get("deep"):
            errs += [f"{pid} 缺首屏字段 {k}" for k in ("essence", "story", "remember") if not pt.get(k)]
            warns.extend(f"{pid} {k} 超 {n} 字" for k, n in PLAIN_LIMITS.items() if len(pt.get(k) or "") > n * 1.3)
        for o in pt.get("from", []):
            (seen["v2"].add(o) if o in v2_ids else errs.append(f"{pid} 未知来源 {o}"))
        for k in ("m4", "courses", "v1"):
            for x in pt.get(k, []):
                ok = x in {"m4": m4, "courses": les, "v1": v1}[k]
                (seen[k].add(x) if ok else errs.append(f"{pid} 未知 {k} 引用 {x}"))
    missing = {
        "v2": sorted(v2_ids - seen["v2"]),
        "m4": sorted(set(m4) - seen["m4"]),
        "courses": sorted(set(les) - seen["courses"]),
        "tax": sorted(set(tax) - seen["tax"] - {"other"}),
        "v1": sorted(set(v1) - seen["v1"]),
    }
    totals = {"v2": len(v2_ids), "m4": len(m4), "courses": len(les), "tax": len(tax) - 1, "v1": len(v1)}
    return errs, missing, totals, les, tax, m4


def stats(pillars):
    pts = [pt for _, _, pt in iter_points(pillars)]
    return {
        "pillars": len(pillars),
        "subs": sum(len(p["subs"]) for p in pillars),
        "points": len(pts),
        "deep": sum(1 for pt in pts if pt.get("deep")),
        "details": sum(len(pt.get("details", [])) for pt in pts),
        "timeline": sum(len(pt.get("timeline", [])) for pt in pts),
        "formulas": sum(len(pt.get("formulas", [])) for pt in pts),
        "papers": len({x for pt in pts for x in pt.get("papers", [])}),
    }


def fig_panels(file):
    svg = FIGS / file.replace(".png", ".svg")
    if not svg.is_file():
        return []
    return [[html.unescape(re.sub(r"<[^>]+>", "", t)).strip(), round(float(y))]
            for y, t in re.findall(r'<text x="48\.0" y="([\d.]+)"[^>]*font-size="17"[^>]*>(.*?)</text>', svg.read_text(encoding="utf-8"), re.S)]


def build():
    doc = json.loads(MAP.read_text(encoding="utf-8"))
    pillars = doc["pillars"]
    errs, missing, totals, les, tax, m4 = validate(pillars)
    for e in errs:
        print("ERR", e)
    for w in warns:
        print("WARN", w)
    for k, v in missing.items():
        print(f"覆盖 {k}: {totals[k] - len(v)}/{totals[k]}" + (f"  漏: {v}" if v else ""))
    st = stats(pillars)
    print("规模", st)
    for p in pillars:
        p["color"] = COLORS[p["id"]]
    payload = {
        "pillars": pillars, "rules": doc.get("rules", []), "stats": st, "lessons": les, "tax": tax,
        "m4": {k: {"sec": v["sec"], "title": v["title"]} for k, v in m4.items()},
        "coverage": {k: [totals[k] - len(v), totals[k]] for k, v in missing.items()},
        "figs": [{**g, "exists": (FIGS / g["file"]).is_file(), "panels": fig_panels(g["file"])}
                 for g in json.loads((FIGS / "plan.json").read_text(encoding="utf-8"))],
    }
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    HTML.write_text(TEMPLATE.read_text(encoding="utf-8").replace("/*__DATA__*/null", blob), encoding="utf-8")
    print(f"wrote {HTML.relative_to(ROOT)} ({HTML.stat().st_size // 1024} KB)")
    return 1 if errs or any(missing.values()) else 0


def tokens(text):
    return set(re.findall(r"[a-z0-9][a-z0-9\-\.\+]*", text.lower()))


def match(text, top=8):
    pillars = json.loads(MAP.read_text(encoding="utf-8"))["pillars"]
    low = text.lower()
    scored = []
    for p, s, pt in iter_points(pillars):
        score = sum(3 + len(kw) / 10 for kw in pt.get("kw", []) if kw.lower() in low)
        for ref in pt.get("papers", []) + pt.get("oss", []):
            head = re.split(r"[\s(（]", ref.strip())[0].lower()
            if len(head) > 2 and head in low:
                score += 2
        score += 0.5 * len({w for w in tokens(pt["name"]) if len(w) > 2} & tokens(text))
        if score > 0:
            scored.append((score, pt["id"], f"{p['name']} › {s['name']} › {pt['name']}"))
    for sc, pid, path in sorted(scored, reverse=True)[:top]:
        print(f"{sc:5.1f}  {pid:10s} {path}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "assemble":
        assemble(sys.argv[2])
    elif cmd == "build":
        sys.exit(build())
    elif cmd == "match":
        top = int(sys.argv[sys.argv.index("--top") + 1]) if "--top" in sys.argv else 8
        match(sys.argv[2], top)

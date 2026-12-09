"""把 M4 原理长图发布到深度学习「精读」（MiniMax-M4 技术报告）的图解里：复制 PNG + 写 figures.json。
用法：.venv/bin/python practice/courses/minimax-m4/assets/publish_figures.py [closeread_id]
图的清单来自 spec/diagrams.json；章节按 secs 字段里的 §编号 / Abstract 挂载；缺 PNG 的图跳过并列出。"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from app.modules import learn  # noqa: E402

ASSETS = Path(__file__).resolve().parent
SPEC = ASSETS.parent / "spec" / "diagrams.json"
NAMES = {"A1": "m4-layer-structure-shapes.png", "A2": "m4-shared-kv.png", "A3": "m4-msa2-select.png"}


def sec_keys(secs: str) -> list[str]:
    keys = ["Abstract"] if "Abstract" in secs else []
    report = ", ".join(x for x in secs.split(",") if "论文" not in x)
    for a, b in re.findall(r"§(\d+(?:\.\d+)*)(?:[–-](\d+(?:\.\d+)*))?", report):
        keys.append(a)
        if b:
            if "." in b:
                keys.append(b)
            else:
                head, last = a.rsplit(".", 1) if "." in a else ("", a)
                keys += [f"{head}.{n}" if head else str(n) for n in range(int(last) + 1, int(b) + 1)]
    return keys


def main(doc_id: int) -> None:
    out = learn._cr_dir(doc_id) / "figures"
    out.mkdir(parents=True, exist_ok=True)
    figs, missing = [], []
    for d in json.loads(SPEC.read_text(encoding="utf-8")):
        src = ASSETS / NAMES.get(d["id"], f"m4-{d['id'].lower()}.png")
        if not src.is_file():
            missing.append(d["id"])
            continue
        name = f"m4-{d['id'].lower()}.png"
        shutil.copy2(src, out / name)
        figs.append({"id": d["id"], "title": d["title"], "q": d["q"], "cards": d["cards"], "lane": d["lane"],
                     "secs": sec_keys(d["secs"]), "secs_label": d["secs"], "file": name})
    (out / "figures.json").write_text(json.dumps(figs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"发布 {len(figs)} 张 → {out}")
    if missing:
        print("缺图：", " ".join(missing))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)

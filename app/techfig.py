"""技术地图图解：框选定位 + 按讨论改图。

框选：批注 doc = techfig:<图号>，quote = 针对的面板标题，prefix = 框选区域 "x,y,w,h"（1200 宽原图坐标）。
定位：出图时每个图元带 data-l（画它的 draw_<图号>.py 行号，外层调用在前），框里的图元 → 行号 → 代码片段，问 Claude 只给这几段。
改图：Claude 仍然只读，回答末尾给 ```edits（JSON 逐字替换）；这里只把替换落到这张图自己的 draw 脚本，重跑出图、
做重叠和覆盖检查，留下改前 / 改后；人点「采用」才提交这一个文件，「撤销」恢复原样。同一张图同时只允许一处未定的修改。
"""
from __future__ import annotations

import difflib
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from . import db

router = APIRouter(prefix="/api/techfig", tags=["techfig"])
FIGDIR = db.ROOT / "docs/designs/ai-master-map/figures"
WORK = db.DATA_DIR / "techfig"
W = 1200
RUN_TIMEOUT = 300
MAX_SNIPPET_LINES = 220
_fig_locks: dict[str, threading.Lock] = {}

SCHEMA = """
CREATE TABLE IF NOT EXISTS techfig_edits (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    annotation_id INTEGER NOT NULL,
    msg_id        INTEGER,                    -- 给出这次修改的 Claude 回答
    fig           TEXT NOT NULL,
    region        TEXT DEFAULT '',
    status        TEXT DEFAULT 'running',     -- running / applied / failed / accepted / reverted
    summary       TEXT DEFAULT '',
    diff          TEXT DEFAULT '',
    log           TEXT DEFAULT '',            -- 重跑出图和检查的输出，失败原因
    commit_sha    TEXT DEFAULT '',
    created_at    TEXT,
    updated_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_techfig_edits_fig ON techfig_edits(fig);
"""

RULE = """
这是技术地图图解里的一张代码生成长图（SVG 渲染），材料是图上全部文字按绘制顺序抽出来的；用户的备注和讨论用来记录问题、后面修改。
- 讨论图对不对、讲没讲清：数字和 map.json / 论文对不上、算法本质差异没画出来、面板之间重复或缺环节，都直接指出。
- 给修改建议时写成能照着改的：哪个面板、改成什么、数字依据，必要时给图元草图（同一坐标画哪几条线）。
- 画图脚本和图片在 docs/designs/ai-master-map/figures/（draw_<图号小写>.py、fig-<图号小写>.png），需要时可以读；你不能改文件。
- 用户框选了一块时，材料里有框选区域的截图路径（可以用 Read 看图）、框里的文字和画这些图元的代码行。"""

EDIT_RULE = """
这次用户要你直接改图。图由 {script} 画，你仍然只读；平台会把你给的替换落到这个脚本、重跑出图、做重叠和覆盖检查，再给用户看改前改后，用户点采用才提交。
- 先用 1–3 句话说改了什么、为什么。
- 最后给一个 ```edits 代码块，内容是 JSON 数组：[{{"old": "脚本里的原文", "new": "改成的样子"}}]。old 从脚本里逐字复制（含缩进、不带行号），在整个脚本里只出现一次；多处改动给多项。
- 只改 {script}，改动尽量小，只动框选的这块；不改 mapfig.py / mapgraph.py / figkit.py / map.json。
- 数字照抄 map.json 或论文，估算写「估算 / 示意」；新文字不要压到旁边的图元上（画布宽 1200，字号 10–13 时一个汉字约等于字号宽）。
- 要改的是 map.json 里的数据（图谱卡片内容、脉络节点）而不是画法时，不给 edits，说明该改 map.json 的哪一条。"""


def script_of(fid: str):
    return FIGDIR / f"draw_{fid.lower()}.py"


def parse_region(s: str) -> tuple[float, float, float, float] | None:
    try:
        x, y, w, h = (float(v) for v in (s or "").split(","))
    except ValueError:
        return None
    return (x, y, w, h) if w > 0 and h > 0 else None


# ---------------- 定位：框 → 图元 → 行号 ----------------
_EL = re.compile(r"<(text)\b([^>]*)>(.*?)</text>|<(rect|line|path|polygon|circle|ellipse)\b([^>]*?)/?>", re.S)
_ATTR = re.compile(r'([\w-]+)="([^"]*)"')
_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def _bbox(tag: str, at: dict, inner: str | None):
    f = lambda k, d=0.0: float(at.get(k, d))  # noqa: E731
    if tag == "text":
        size = f("font-size", 13)
        s = html.unescape(re.sub(r"<[^>]+>", "", inner or ""))
        w = sum(size if ord(c) > 0x2E80 else size * 0.56 for c in s)
        x0 = f("x") - {"middle": w / 2, "end": w}.get(at.get("text-anchor", "start"), 0)
        return x0, f("y") - size, w, size * 1.3
    if tag == "rect":
        return f("x"), f("y"), f("width"), f("height")
    if tag == "line":
        x1, y1, x2, y2 = f("x1"), f("y1"), f("x2"), f("y2")
        return min(x1, x2), min(y1, y2), abs(x2 - x1) + 1, abs(y2 - y1) + 1
    if tag in ("circle", "ellipse"):
        rx, ry = f("r") or f("rx"), f("r") or f("ry")
        return f("cx") - rx, f("cy") - ry, 2 * rx, 2 * ry
    nums = [float(v) for v in _NUM.findall(at.get("d") or at.get("points") or "")]
    xs, ys = nums[0::2], nums[1::2]
    if not xs or not ys:
        return None
    return min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1


def locate(fid: str, region) -> dict:
    """框里的图元：文字、行号（按出现次数排）。比框大得多、把框整个包住的底板（面板背景、泳道）不算。"""
    svg = FIGDIR / f"fig-{fid.lower()}.svg"
    if not svg.is_file() or not region:
        return {"texts": [], "lines": []}
    rx, ry, rw, rh = region
    texts, count = [], {}
    for m in _EL.finditer(svg.read_text("utf-8")):
        tag, attrs, inner = (m[1], m[2], m[3]) if m[1] else (m[4], m[5], None)
        at = dict(_ATTR.findall(attrs))
        if "data-l" not in at:
            continue
        b = _bbox(tag, at, inner)
        if not b:
            continue
        x, y, w, h = b
        if not (x < rx + rw and x + w > rx and y < ry + rh and y + h > ry):
            continue
        if x <= rx and y <= ry and x + w >= rx + rw and y + h >= ry + rh and w * h > 4 * rw * rh:
            continue
        if tag == "text":
            t = html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
            if t:
                texts.append(t)
        for ln in at["data-l"].split(","):
            count[int(ln)] = count.get(int(ln), 0) + 1
    return {"texts": list(dict.fromkeys(texts)), "lines": sorted(count, key=lambda k: -count[k])}


def snippets(fid: str, lines: list[int]) -> str:
    path = script_of(fid)
    if not path.is_file() or not lines:
        return ""
    src = path.read_text("utf-8").splitlines()
    spans, total = [], 0
    for ln in lines:
        a, b = max(1, ln - 4), min(len(src), ln + 4)
        if total + b - a + 1 > MAX_SNIPPET_LINES:
            break
        spans.append((a, b))
        total += b - a + 1
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return "\n…\n".join("\n".join(f"{i:4d}| {src[i - 1]}" for i in range(a, b + 1)) for a, b in merged)


def crop_png(png, region, pad: int = 24) -> bytes:
    from PIL import Image
    img = Image.open(png)
    s = img.width / W
    x, y, w, h = region
    box = (max(0, int((x - pad) * s)), max(0, int((y - pad) * s)), min(img.width, int((x + w + pad) * s)), min(img.height, int((y + h + pad) * s)))
    buf = io.BytesIO()
    img.crop(box).save(buf, "PNG")
    return buf.getvalue()


def source(fid: str, region=None) -> str:
    plan = {g["id"]: g for g in json.loads((FIGDIR / "plan.json").read_text("utf-8"))} if (FIGDIR / "plan.json").is_file() else {}
    g = plan.get(fid, {})
    head = [f"# 技术地图图解 {fid}：{g.get('title', '')}",
            f"负责的子方向：{'、'.join(g.get('subs', [])) or '（总图）'}",
            f"画图脚本：docs/designs/ai-master-map/figures/draw_{fid.lower()}.py；图片：fig-{fid.lower()}.png", ""]
    svg = FIGDIR / f"fig-{fid.lower()}.svg"
    if not svg.is_file():
        return "\n".join(head + ["（图还没生成）"])
    return "\n".join(head + region_block(fid, region) + ["## 图上全部文字（按绘制顺序）"] + all_texts(svg))


def all_texts(svg) -> list[str]:
    lines = []
    for m in re.finditer(r'<text[^>]*font-size="([\d.]+)"[^>]*>(.*?)</text>', svg.read_text("utf-8")):
        t = html.unescape(re.sub(r"<[^>]+>", "", m[2])).strip()
        if t:
            lines.append(("\n## " + t) if float(m[1]) >= 17 else t)
    return lines


def region_block(fid: str, region) -> list[str]:
    if not region:
        return []
    x, y, w, h = region
    hit = locate(fid, region)
    out = [f"## 用户框选的区域：x={x:.0f}, y={y:.0f}, 宽 {w:.0f}, 高 {h:.0f}（画布宽 1200）"]
    png = FIGDIR / f"fig-{fid.lower()}.png"
    if png.is_file():
        WORK.mkdir(parents=True, exist_ok=True)
        shot = WORK / f"crop-{fid.lower()}-{x:.0f}-{y:.0f}-{w:.0f}-{h:.0f}.png"
        shot.write_bytes(crop_png(png, region))
        out.append(f"框选区域截图：{shot}")
    out.append("框里的文字：" + (" / ".join(hit["texts"][:60]) or "（没有文字）"))
    code = snippets(fid, hit["lines"])
    out += ["画框里图元的代码（行号| 代码，按相关度取片段）：", "```python", code or "（没定位到代码行）", "```", ""]
    return out


def edit_prompt(a: dict, question: str, with_region: bool = True) -> str:
    """with_region=False：第一问的材料里已经带了框选区域和代码，这里不重复。"""
    fid = a["doc"].split(":", 1)[1]
    script = f"docs/designs/ai-master-map/figures/{script_of(fid).name}"
    last = db.row("SELECT * FROM techfig_edits WHERE annotation_id=? AND status IN ('failed','reverted') ORDER BY id DESC LIMIT 1", [a["id"]])
    parts = [f"用户要改图（{a['quote'] or '整张图'}）：{question}"]
    if last:
        parts.append(f"上一次修改{'没落成' if last['status'] == 'failed' else '被用户撤销了'}：{last['log'][-1500:]}")
    region = parse_region(a["prefix"])
    if with_region:
        parts += region_block(fid, region) if region else [f"（没有框选；需要时用 Read 读 {script}）"]
    return "\n".join(parts) + EDIT_RULE.format(script=script)


# ---------------- 改图 ----------------
def start_edit(aid: int, fid: str, region: str) -> int:
    """提问时就登记一条 running，防止同一张图同时起两次修改。"""
    busy = db.row("SELECT id, status FROM techfig_edits WHERE fig=? AND status IN ('running','applied') LIMIT 1", [fid])
    if busy:
        raise HTTPException(400, "这张图有一处修改还没定（" + ("正在改" if busy["status"] == "running" else "等你采用或撤销") + "），先处理完再改")
    if not script_of(fid).is_file():
        raise HTTPException(400, f"没有 {script_of(fid).name}")
    now = db.now()
    return db.insert("techfig_edits", {"annotation_id": aid, "fig": fid, "region": region, "created_at": now, "updated_at": now})


def fail(eid: int, why: str) -> str:
    db.update("techfig_edits", eid, {"status": "failed", "log": why[-4000:], "updated_at": db.now()})
    return f"**没有改成**：{why[-600:]}"


def _git(*args) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(db.ROOT), *args], capture_output=True, text=True, timeout=60)


def _run_fig(fid: str) -> tuple[bool, str]:
    env = {**os.environ, "PATH": os.environ.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin:" + os.path.expanduser("~/.local/bin")}
    uv = shutil.which("uv", path=env["PATH"]) or "uv"
    try:
        p = subprocess.run([uv, "run", "--no-project", "--with", "numpy", "--with", "ml_dtypes", "--with", "scipy", "python",
                            script_of(fid).name], cwd=FIGDIR, capture_output=True, text=True, timeout=RUN_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return False, f"出图超过 {RUN_TIMEOUT} 秒"
    return p.returncode == 0, (p.stdout + p.stderr)[-3000:]


def apply(eid: int, msg_id: int, reply: str) -> str:
    e = db.row("SELECT * FROM techfig_edits WHERE id=?", [eid])
    fid = e["fig"]
    db.update("techfig_edits", eid, {"msg_id": msg_id})
    m = re.search(r"```edits\s*\n(.*?)```", reply, re.S)
    if not m:
        return fail(eid, "回答里没有 ```edits 代码块（可能该改的是 map.json，见上面的说明）")
    try:
        edits = json.loads(m[1])
        assert isinstance(edits, list) and edits and all(isinstance(x.get("old"), str) and isinstance(x.get("new"), str) for x in edits)
    except (ValueError, AssertionError, AttributeError):
        return fail(eid, "edits 不是 [{old, new}] 形式的 JSON")
    path = script_of(fid)
    rel = str(path.relative_to(db.ROOT))
    with _fig_locks.setdefault(fid, threading.Lock()):
        if _git("diff", "--quiet", "HEAD", "--", rel).returncode != 0:
            return fail(eid, f"{path.name} 有没提交的改动，先提交或还原再让 Claude 改")
        old = path.read_text("utf-8")
        new = old
        for i, x in enumerate(edits, 1):
            n = new.count(x["old"])
            if n != 1:
                return fail(eid, f"第 {i} 处替换的原文在脚本里出现了 {n} 次（要正好 1 次）：{x['old'][:120]}")
            new = new.replace(x["old"], x["new"])
        d = WORK / "edits" / str(eid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "before.py").write_text(old, "utf-8")
        for ext in ("svg", "png"):
            src = FIGDIR / f"fig-{fid.lower()}.{ext}"
            if src.is_file():
                shutil.copy2(src, d / f"before.{ext}")
        path.write_text(new, "utf-8")
        ok, out = _run_fig(fid)
        if not ok:
            _restore(fid, d)
            return fail(eid, "改完重跑出图报错，已自动恢复原样：\n" + out)
        shutil.copy2(FIGDIR / f"fig-{fid.lower()}.png", d / "after.png")
        cov = subprocess.run([sys.executable, str(FIGDIR / "check_coverage.py"), fid], capture_output=True, text=True, timeout=60)
        warns = [ln for ln in out.splitlines() if ln.startswith("⚠")]
        diff = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), path.name, path.name, n=2))
        plus = sum(1 for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
        minus = sum(1 for ln in diff.splitlines() if ln.startswith("-") and not ln.startswith("---"))
        summary = f"{path.name} +{plus} −{minus} 行"
        check = ("出图检查：" + ("无重叠 / 出界" if not warns else f"{len(warns)} 条警告") + "；覆盖：" + next((ln for ln in cov.stdout.splitlines() if "知识点" in ln), cov.stdout.strip()[-200:] or "?"))
        db.update("techfig_edits", eid, {"status": "applied", "summary": summary, "diff": diff,
                                         "log": "\n".join(warns + [check]), "updated_at": db.now()})
    return f"**已改好，等你采用**：{summary}。{check}" + ("\n" + "\n".join(warns[:8]) if warns else "")


def _restore(fid: str, d) -> None:
    script_of(fid).write_text((d / "before.py").read_text("utf-8"), "utf-8")
    for ext in ("svg", "png"):
        if (d / f"before.{ext}").is_file():
            shutil.copy2(d / f"before.{ext}", FIGDIR / f"fig-{fid.lower()}.{ext}")


def _edit(eid: int) -> dict:
    e = db.row("SELECT * FROM techfig_edits WHERE id=?", [eid])
    if not e:
        raise HTTPException(404, "没有这次修改")
    return e


@router.get("/edits")
def list_edits(fig: str):
    return db.rows("SELECT id, annotation_id, msg_id, fig, region, status, summary, diff, log, commit_sha, created_at, updated_at "
                   "FROM techfig_edits WHERE fig=? ORDER BY id", [fig])


@router.post("/edits/{eid}/accept")
def accept(eid: int):
    e = _edit(eid)
    if e["status"] != "applied":
        raise HTTPException(400, "只有改好待定的修改能采用")
    rel = str(script_of(e["fig"]).relative_to(db.ROOT))
    a = db.row("SELECT quote FROM annotations WHERE id=?", [e["annotation_id"]]) or {}
    msg = f"fix(kb): 图解 {e['fig']} 按讨论修改（{(a.get('quote') or '整张图').split('：')[0]}）\n\n平台批注 annotation:{e['annotation_id']}，修改 {eid}"
    p = _git("commit", "-m", msg, "--", rel)
    if p.returncode != 0:
        raise HTTPException(500, "提交失败：" + (p.stderr or p.stdout)[-400:])
    sha = _git("rev-parse", "--short", "HEAD").stdout.strip()
    db.update("techfig_edits", eid, {"status": "accepted", "commit_sha": sha, "updated_at": db.now()})
    return _edit(eid)


@router.post("/edits/{eid}/revert")
def revert(eid: int):
    e = _edit(eid)
    if e["status"] != "applied":
        raise HTTPException(400, "只有改好待定的修改能撤销")
    with _fig_locks.setdefault(e["fig"], threading.Lock()):
        _restore(e["fig"], WORK / "edits" / str(eid))
    db.update("techfig_edits", eid, {"status": "reverted", "updated_at": db.now()})
    return _edit(eid)


@router.get("/edits/{eid}/{which}.png")
def edit_shot(eid: int, which: str):
    e = _edit(eid)
    if which not in ("before", "after"):
        raise HTTPException(404)
    png = WORK / "edits" / str(eid) / f"{which}.png"
    if not png.is_file():
        raise HTTPException(404, "没有这张图")
    region = parse_region(e["region"])
    return Response(crop_png(png, region, 60) if region else png.read_bytes(), media_type="image/png")


@router.get("/crop")
def crop(fig: str, r: str):
    region = parse_region(r)
    png = FIGDIR / f"fig-{fig.lower()}.png"
    if not region or not re.fullmatch(r"[A-Za-z0-9]+", fig) or not png.is_file():
        raise HTTPException(404)
    return Response(crop_png(png, region, 12), media_type="image/png", headers={"Cache-Control": "no-store"})

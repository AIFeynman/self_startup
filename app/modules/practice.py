"""实践：把知识讲解和可运行代码放在一起，边学边跑（类 Colab，所见即所得）。

课程 = practice/courses/<id>/（平台自带）或 <DATA_DIR>/practice/courses/<id>/（按主题 / 仓库生成，要备份）：
  course.json：id / title / summary / repo（要学的仓库）/ pip（依赖）/ runtime（cloud=阿里云 GPU，local=本机）/ know（相关知识）
  NN-xxx.md：一课。`## ` 分步；每步是「讲解 markdown + ```python 代码格 + > 思考：问题」，代码格信息串可带 long / cloud。
运行：默认都在本机（Mac 的 CPU / Apple GPU）；只有标了 cloud 的格子（全量训练这类本机跑不动的）才开阿里云 GPU，
云上训出的权重用 ss.from_cloud() 拉回本机接着用。_practice_runtime 管运行环境，_practice_kernel 管执行和输出收集。
问答：每步复用批注组件（doc = practice:<course>:<lesson>:<step>），讲解 + 代码 + 输出一起交给本机 Claude。
"""
from __future__ import annotations

import ast
import builtins
import json
import re
import shutil
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import agent, db, jobs
from . import _practice_colab as COLAB, _practice_kernel as K, _practice_runtime as RT

TITLE = "实践"
ORDER = 52
SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_runtime (kind TEXT PRIMARY KEY, status TEXT, port INTEGER, token TEXT, price REAL, cap REAL,
  started_at REAL, ready_at REAL, stopped_at REAL, last_active REAL, info TEXT DEFAULT '{}', log TEXT DEFAULT '', error TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS practice_cells (k TEXT PRIMARY KEY, course TEXT, lesson TEXT, cell TEXT, code TEXT, outputs TEXT,
  status TEXT, secs REAL, at TEXT);
CREATE TABLE IF NOT EXISTS practice_kernels (course TEXT, kind TEXT, kernel TEXT, PRIMARY KEY (course, kind));
CREATE TABLE IF NOT EXISTS practice_done (course TEXT, lesson TEXT, at TEXT, PRIMARY KEY (course, lesson));
CREATE TABLE IF NOT EXISTS practice_lab (id TEXT PRIMARY KEY, course TEXT, lesson TEXT, step INTEGER, title TEXT, code TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS practice_summary (course TEXT PRIMARY KEY, content TEXT, qa_count INTEGER DEFAULT 0, at TEXT);
CREATE TABLE IF NOT EXISTS practice_course_done (course TEXT PRIMARY KEY, at TEXT);
INSERT OR IGNORE INTO practice_course_done (course, at) SELECT course, at FROM practice_summary;
"""
router = APIRouter()

BUILTIN = RT.ASSETS / "courses"
MINE = db.DATA_DIR / "practice" / "courses"


# ---------- 课程 ----------

COURSE_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def course_dirs() -> list[Path]:
    out = []
    for base in (BUILTIN, MINE):
        if base.exists():
            out += sorted(p for p in base.iterdir() if COURSE_ID.match(p.name) and (p / "course.json").exists())
    return out


def load_course(cid: str) -> dict:
    for d in course_dirs():
        if d.name == cid:
            c = json.loads((d / "course.json").read_text(encoding="utf-8"))
            c["id"], c["dir"] = d.name, d
            c["lessons"] = [lesson_meta(p) for p in sorted(d.glob("[0-9]*.md"))]
            return c
    raise HTTPException(404, "没有这门课")


H1 = re.compile(r"^# (.+)$", re.M)
META = re.compile(r"<!--\s*(\w+):\s*(.+?)\s*-->")
FENCE = re.compile(r"^```python([^\n]*)\n(.*?)^```\s*$", re.M | re.S)


def lesson_meta(p: Path) -> dict:
    text = p.read_text(encoding="utf-8")
    m = H1.search(text)
    meta = dict(META.findall(text.split("\n## ", 1)[0]))
    return {"id": p.stem, "title": m[1].strip() if m else p.stem, "minutes": int(meta.get("minutes", 0) or 0),
            "know": [x.strip() for x in meta.get("know", "").split(",") if x.strip()],
            "cloud": sum("cloud" in f[0].split() for f in FENCE.findall(text)),
            "optional": sum(bool({"cloud", "optional"} & set(f[0].split())) for f in FENCE.findall(text)), "cells": len(FENCE.findall(text))}


def parse_lesson(text: str) -> dict:
    """拆成步骤：每步 {title, parts:[{type: md|code|ask, ...}]}；代码格编号全课连续。"""
    head, *chunks = re.split(r"^## ", text, flags=re.M)
    m = H1.search(head)
    intro = META.sub("", H1.sub("", head, count=1)).strip()
    steps, n = [], 0
    for ch in chunks:
        title, _, body = ch.partition("\n")
        parts, pos = [], 0
        for fm in FENCE.finditer(body):
            pre = body[pos:fm.start()]
            parts += _md_parts(pre)
            flags = fm[1].split()
            parts.append({"type": "code", "n": n, "code": fm[2].rstrip("\n"), "long": "long" in flags, "cloud": "cloud" in flags,
                          "optional": "optional" in flags or "cloud" in flags})
            n += 1
            pos = fm.end()
        parts += _md_parts(body[pos:])
        steps.append({"title": title.strip(), "parts": parts})
    return {"title": m[1].strip() if m else "", "intro": intro, "meta": dict(META.findall(head)), "steps": steps}


def _md_parts(s: str) -> list[dict]:
    out = []
    for blk in re.split(r"\n(?=> 思考[：:])", s.strip()):
        blk = blk.strip()
        if not blk:
            continue
        if re.match(r"> 思考[：:]", blk):
            out.append({"type": "ask", "text": re.sub(r"^> ?", "", blk, flags=re.M).split("：", 1)[-1].split(":", 1)[-1].strip()})
        else:
            out.append({"type": "md", "text": blk})
    return out


def lesson_path(c: dict, lid: str) -> Path:
    p = c["dir"] / f"{lid}.md"
    if not p.exists() or not re.fullmatch(r"[\w.-]+", lid):
        raise HTTPException(404, "没有这一课")
    return p


@router.get("/courses")
def courses():
    done = {r["course"]: r["n"] for r in db.rows("SELECT course, count(*) AS n FROM practice_done GROUP BY course")}
    finished = {r["course"]: r["at"] for r in db.rows("SELECT course, at FROM practice_course_done")}
    out = []
    for d in course_dirs():
        c = load_course(d.name)
        out.append({k: c.get(k) for k in ("id", "title", "summary", "topic", "runtime", "know", "repo", "level")}
                   | {"lessons": len(c["lessons"]), "done": done.get(c["id"], 0), "completed_at": finished.get(c["id"]), "mine": d.parent == MINE,
                      "minutes": sum(x["minutes"] for x in c["lessons"])})
    return {"courses": out, "runtimes": {k: RT.view(k) for k in RT.RUNNERS}}


@router.get("/courses/{cid}")
def course(cid: str):
    c = load_course(cid)
    done = {r["lesson"]: r["at"] for r in db.rows("SELECT lesson, at FROM practice_done WHERE course=?", [cid])}
    srow = db.row("SELECT content, qa_count, at FROM practice_summary WHERE course=?", [cid])
    fin = db.row("SELECT at FROM practice_course_done WHERE course=?", [cid])
    return {k: v for k, v in c.items() if k != "dir"} | {"done": done, "summary_doc": dict(srow) if srow else None,
                                                       "summary_busy": cid in _summary_busy, "completed_at": fin["at"] if fin else None}


@router.get("/courses/{cid}/assets/{name}")
def course_asset(cid: str, name: str):
    """课文里引用的图片：课程目录 assets/ 下的文件，md 里写成 ![](/api/practice/courses/<课程>/assets/<文件名>)。"""
    f = load_course(cid)["dir"] / "assets" / name
    if not re.fullmatch(r"[\w.-]+\.(png|jpe?g|webp)", name) or not f.is_file():
        raise HTTPException(404, "没有这张图")
    return FileResponse(f)


@router.post("/courses/{cid}/lessons/{lid}/done")
def lesson_done(cid: str, lid: str):
    """在一课末尾点「下一章 / 去总复习」就记这一课完成，全部学完自动生成总复习。"""
    c = load_course(cid)
    meta = next((x for x in c["lessons"] if x["id"] == lid), None)
    if not meta:
        raise HTTPException(404, "没有这一课")
    if not db.row("SELECT 1 FROM practice_done WHERE course=? AND lesson=?", [cid, lid]):
        db.execute("INSERT OR IGNORE INTO practice_done (course, lesson, at) VALUES (?,?,?)", [cid, lid, db.now()])
        from . import _read_log
        _read_log.log("practice", f"{cid}/{lid}", f"{c['title']} · {meta['title']}", f"#practice/{cid}/{lid}", "实践")
        done_n = db.row("SELECT count(*) AS n FROM practice_done WHERE course=?", [cid])["n"]
        if done_n >= len(c["lessons"]) and not db.row("SELECT 1 FROM practice_summary WHERE course=?", [cid]):
            threading.Thread(target=_generate_summary_safe, args=(cid,), daemon=True).start()
    return course(cid)


@router.get("/courses/{cid}/lessons/{lid}")
def lesson(cid: str, lid: str):
    c = load_course(cid)
    L = parse_lesson(lesson_path(c, lid).read_text(encoding="utf-8"))
    cells = {r["cell"]: {"code": r["code"], "outputs": json.loads(r["outputs"] or "[]"), "status": r["status"], "secs": r["secs"], "at": r["at"]}
             for r in db.rows("SELECT * FROM practice_cells WHERE course=? AND lesson=?", [cid, lid])}
    live = {e.key.split(":")[2]: e.id for e in K.running() if e.key.startswith(f"{cid}:{lid}:")}
    lab = db.rows("SELECT id, step, title, code, at FROM practice_lab WHERE course=? AND lesson=? ORDER BY at, id", [cid, lid])
    return L | {"id": lid, "course": cid, "cells": cells, "live": live, "lab": lab,
                "done": bool(db.row("SELECT 1 FROM practice_done WHERE course=? AND lesson=?", [cid, lid]))}


# ---------- 运行环境 ----------

class StartIn(BaseModel):
    kind: str = "colab"
    confirm: bool = False
    gpu: str = ""


@router.get("/runtime")
def runtime_all():
    return {k: RT.view(k) for k in RT.RUNNERS}


@router.get("/colab/usage")
def colab_usage(refresh: bool = False):
    return RT.colab_usage(refresh=refresh)


@router.post("/runtime/start")
def runtime_start(body: StartIn):
    if body.kind not in RT.RUNNERS:
        raise HTTPException(400, "未知运行环境")
    if body.kind == "cloud" and not body.confirm:
        try:
            return {"quote": RT.start("cloud", quote=True)}
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"查价格失败：{e}") from e
    return RT.start(body.kind, gpu=body.gpu)


@router.post("/runtime/stop")
def runtime_stop(body: StartIn):
    return RT.stop(body.kind)


# ---------- 执行 ----------

class RunIn(BaseModel):
    course: str
    lesson: str
    cell: int | str
    code: str
    kind: str = ""


BOOT = ("import os, sys, warnings\nwarnings.filterwarnings('ignore', message='IProgress not found')\nwarnings.filterwarnings('ignore', category=FutureWarning)\n"
        "os.environ['HF_DATASETS_DISABLE_PROGRESS_BARS'] = '1'\nos.environ['TRANSFORMERS_VERBOSITY'] = 'error'\nos.environ['DATASETS_VERBOSITY'] = 'error'\n"
        "{env_extra}"
        "W = os.environ.get('SS_WORK') or os.getcwd()\nos.chdir(W)\nsys.path.insert(0, W)\n"
        "os.path.isdir({cid!r}) and os.chdir({cid!r})\nsys.path.insert(0, os.getcwd())\nimport ss\n")
_klocks: dict[tuple, threading.Lock] = {}


def kernel_for(c: dict, kind: str) -> tuple[K.Server, str]:
    with _klocks.setdefault((c["id"], kind), threading.Lock()):
        return _kernel_for(c, kind)


def _sync_local(c: dict) -> list[str]:
    work = RT.Local().work
    changed = []
    for f in [RT.ASSETS / "ss.py", *sorted((c["dir"] / "lib").glob("*.py"))]:
        dst = work / f.name
        if not dst.exists() or dst.read_bytes() != f.read_bytes():
            shutil.copy(f, dst)
            changed.append(f.stem)
    return changed


def _exec_wait(s: K.Server, kid: str, key: str, code: str):
    ex = K.execute(key, code, lambda: K.ws_transport(s, kid))
    for _ in range(600):
        if ex.status not in ("queued", "running"):
            break
        threading.Event().wait(0.1)
    return ex


def _kernel_for(c: dict, kind: str) -> tuple[K.Server, str]:
    s = RT.server(kind)
    if not s:
        raise HTTPException(409, "运行环境没开")
    RT.ensure_course(kind, c)
    changed = _sync_local(c) if kind == "local" else []
    r = db.row("SELECT kernel FROM practice_kernels WHERE course=? AND kind=?", [c["id"], kind])
    if r and s.kernel_alive(r["kernel"]):
        if changed:
            _exec_wait(s, r["kernel"], f"{c['id']}:_reload:0", "import importlib, sys\n" + "".join(
                f"{m!r} in sys.modules and importlib.reload(sys.modules[{m!r}])\n" for m in changed))
        return s, r["kernel"]
    kid = s.new_kernel(RT.kernel_name(c) if kind == "local" else "python3")
    env_extra = ("os.environ['SS_WORK'] = '/content/work'\nos.environ['SS_RUNTIME'] = 'colab'\nos.environ['SS_VIZ'] = 'platform'\n"
                 if kind == "colab" else "")
    boot = _exec_wait(s, kid, f"{c['id']}:_boot:0", BOOT.format(cid=c["id"], env_extra=env_extra))
    if boot.status != "done":
        s.shutdown(kid)
        raise HTTPException(500, "内核初始化失败：" + json.dumps(boot.outputs, ensure_ascii=False)[:300])
    db.execute("INSERT OR REPLACE INTO practice_kernels (course, kind, kernel) VALUES (?,?,?)", [c["id"], kind, kid])
    return s, kid


_BUILTINS = frozenset(dir(builtins)) | {"ss", "__name__", "__file__"}


def _cell_symbols(code: str) -> tuple[set[str], set[str]] | None:
    """AST 提取代码格的 (顶层定义名, 依赖的外部变量名)；语法错误返回 None。"""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    defined_all, used = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                defined_all.add(a.asname or a.name.split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined_all.add(node.name)
        elif isinstance(node, ast.arg):
            defined_all.add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            defined_all.add(node.name)
        elif isinstance(node, ast.Name):
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                defined_all.add(node.id)
            elif isinstance(node.ctx, ast.Load):
                used.add(node.id)
    top_def = set()
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            top_def.add(stmt.name)
        elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
            for a in stmt.names:
                top_def.add(a.asname or a.name.split(".")[0])
        elif isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                for n in ast.walk(t):
                    if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                        top_def.add(n.id)
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            top_def.add(stmt.target.id)
    return top_def, used - defined_all - _BUILTINS


def _can_parallel(code: str, later_codes: list[str]) -> bool:
    """只有完全自包含（不读前格变量）且后续格不依赖本格顶层变量时，才允许在临时副内核里并行跑。"""
    sym = _cell_symbols(code)
    if sym is None:
        return False
    top_def, ext_reads = sym
    if ext_reads:
        return False
    for later in later_codes:
        lsym = _cell_symbols(later)
        if lsym and (lsym[1] & top_def):
            return False
    return True


def _temp_kernel(c: dict, kind: str) -> tuple[K.Server, str]:
    s = RT.server(kind)
    if not s:
        raise HTTPException(409, "运行环境没开")
    RT.ensure_course(kind, c)
    if kind == "local":
        _sync_local(c)
    kid = s.new_kernel(RT.kernel_name(c) if kind == "local" else "python3")
    env_extra = ("os.environ['SS_WORK'] = '/content/work'\nos.environ['SS_RUNTIME'] = 'colab'\nos.environ['SS_VIZ'] = 'platform'\n"
                 if kind == "colab" else "")
    boot = _exec_wait(s, kid, f"{c['id']}:_boot_tmp:0", BOOT.format(cid=c["id"], env_extra=env_extra))
    if boot.status != "done":
        s.shutdown(kid)
        raise HTTPException(500, "临时并行内核初始化失败：" + json.dumps(boot.outputs, ensure_ascii=False)[:300])
    return s, kid


@router.post("/run")
def run(body: RunIn):
    c = load_course(body.course)
    lp = lesson_path(c, body.lesson)
    kind = body.kind or "local"
    if not RT.server(kind):
        raise HTTPException(409, "运行环境没开")
    RT.touch(kind)
    if isinstance(body.cell, str):
        if not db.execute("UPDATE practice_lab SET code=? WHERE id=? AND course=? AND lesson=?", [body.code, body.cell, body.course, body.lesson]):
            raise HTTPException(404, "没有这个实验格")
    code = COLAB.adapt_code_for_colab(body.code, c) if kind == "colab" else body.code

    # 智能并行：主内核正忙 + 格子 AST 自包含且后续格不依赖本格变量 + 机器资源有余量 → 自动起临时副内核并行跑
    main_busy = any(e.kind == kind and not e.parallel and e.key.startswith(f"{body.course}:") for e in K.running())
    later_codes = []
    if main_busy and isinstance(body.cell, int):
        L = parse_lesson(lp.read_text(encoding="utf-8"))
        later_codes = [p["code"] for s in L["steps"] for p in s["parts"] if p["type"] == "code" and p["n"] > body.cell]
    use_parallel = main_busy and _can_parallel(code, later_codes) and RT.has_headroom(kind, code)

    exec_ref: list[K.Exec] = []

    def transport():
        if use_parallel:
            s, kid = _temp_kernel(c, kind)
            if exec_ref:
                exec_ref[0].interrupt_fn = lambda: s.interrupt(kid)
            send, recv, close = K.ws_transport(s, kid)

            def close_and_cleanup():
                try:
                    close()
                finally:
                    s.shutdown(kid)
            return send, recv, close_and_cleanup
        s, kid = kernel_for(c, kind)   # 首次要装课程依赖，可能几分钟：放在执行线程里，接口立即返回
        return K.ws_transport(s, kid)

    e = K.execute(f"{body.course}:{body.lesson}:{body.cell}", code, transport, on_activity=lambda: RT.touch(kind),
                  kind=kind, parallel=use_parallel)
    exec_ref.append(e)
    return e.view()


@router.get("/exec/{eid}")
def exec_view(eid: str, ver: int = -1):
    e = K.EXECS.get(eid)
    if not e:
        raise HTTPException(404, "没有这次执行")
    v = e.view()
    if v["ver"] == ver:
        return {"id": eid, "ver": ver, "status": v["status"], "secs": v["secs"], "parallel": v["parallel"], "same": True}
    return v


class PullIn(BaseModel):
    course: str
    path: str


@router.post("/pull")
def pull(body: PullIn):
    """课程里 ss.from_cloud(path)：把云端（Colab / 阿里云）课程目录下的文件拉到本机同一位置。"""
    c = load_course(body.course)
    if ".." in body.path or body.path.startswith("/"):
        raise HTTPException(400, "只接受课程目录内的相对路径")
    dst = RT.Local().work / c["id"] / body.path
    cloud_dst = dst.parent / ("cloud_" + dst.name)
    if RT.server("colab"):
        RT.Colab().get(f"/content/work/{c['id']}/{body.path}", dst)
        return {"path": str(dst), "size": dst.stat().st_size}
    if RT.server("cloud"):
        RT.Cloud().get(f"/root/work/{c['id']}/{body.path}", dst)
        return {"path": str(dst), "size": dst.stat().st_size}
    for cand in (dst, cloud_dst):
        if cand.exists():
            return {"path": str(cand), "size": cand.stat().st_size}
    raise HTTPException(409, "Colab / 云端未开机，且本机未找到该权重")


class ColabExportIn(BaseModel):
    course: str
    lesson: str
    cell: int
    code: str = ""


@router.post("/colab/export")
def colab_export(body: ColabExportIn):
    """把指定代码格打包成可在 Google Colab Pro（L4 / A100）一键运行的 .ipynb。"""
    c = load_course(body.course)
    L = parse_lesson(lesson_path(c, body.lesson).read_text(encoding="utf-8"))
    L["id"] = body.lesson
    step_title, orig_code = "", ""
    for s in L["steps"]:
        for p in s["parts"]:
            if p["type"] == "code" and p["n"] == body.cell:
                step_title, orig_code = s["title"], p["code"]
                break
    code = body.code if body.code.strip() else orig_code
    if not code:
        raise HTTPException(404, "没有这个代码格")
    nb = COLAB.build_notebook(c, L, body.cell, code, step_title=step_title)
    filename = nb["metadata"]["colab"]["name"]
    raw = json.dumps(nb, ensure_ascii=False, indent=1).encode("utf-8")
    out_dir = RT.ROOT / "colab"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / filename).write_bytes(raw)
    return Response(content=raw, media_type="application/x-ipynb+json",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "X-Colab-Filename": filename})


ALLOWED_UPLOAD_EXT = {".pth", ".pt", ".safetensors", ".jsonl", ".json", ".parquet"}


@router.post("/colab/upload")
async def colab_upload(course: str, filename: str, request: Request):
    """把 Colab 训完下载回来的权重/日志导入本机课程的 out/ 目录，后续本机格可直接 ss.load / ss.from_cloud 使用。"""
    c = load_course(course)
    name = Path(filename or "").name
    if not name or Path(name).suffix.lower() not in ALLOWED_UPLOAD_EXT:
        raise HTTPException(400, f"仅支持上传 {', '.join(sorted(ALLOWED_UPLOAD_EXT))} 文件")
    out_dir = RT.Local().work / c["id"] / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    save_name = name if (not name.endswith(".pth") or name.startswith("cloud_")) else f"cloud_{name}"
    dst = out_dir / save_name
    data = await request.body()
    dst.write_bytes(data)
    return {"path": f"out/{save_name}", "full_path": str(dst), "size": len(data)}


class KindIn(BaseModel):
    course: str
    kind: str = ""
    exec_id: str = ""


@router.post("/interrupt")
def interrupt(body: KindIn):
    if body.exec_id:
        e = K.EXECS.get(body.exec_id)
        if e and e.interrupt_fn:
            e.interrupt_fn()
            return {"ok": True}
    c = load_course(body.course)
    kind = body.kind or "local"
    s = RT.server(kind)
    r = db.row("SELECT kernel FROM practice_kernels WHERE course=? AND kind=?", [c["id"], kind])
    if s and r:
        s.interrupt(r["kernel"])
    return {"ok": True}


@router.post("/restart")
def restart(body: KindIn):
    c = load_course(body.course)
    kind = body.kind or "local"
    r = db.row("SELECT kernel FROM practice_kernels WHERE course=? AND kind=?", [c["id"], kind])
    s = RT.server(kind)
    if r and s:
        s.shutdown(r["kernel"])
    db.execute("DELETE FROM practice_kernels WHERE course=? AND kind=?", [c["id"], kind])
    return {"ok": True}


# ---------- 课程总结与薄弱点复盘（完课自动生成，也可随时手动生成 / 刷新） ----------

SUMMARY_PROMPT = """你正在为本地学习平台的「实践」课程生成一份「课程总结与复盘」文档，放到课程最前面便于学员复习。

课程：{title}
简介：{summary}
已完成：{done_n}/{total_n} 课
课程大纲：
{outline}

学员在学习过程中的提问、思考题回答与讨论记录（共 {qa_count} 组）：
{qa_text}

请输出结构清晰、可直接用于复习的 Markdown（不要写最外层 `# ` 一级标题），包含以下四部分：
1. `## 一、全链路核心总结（融合前沿进展）`：按工程链路分阶段总结这门课的核心机制，并用表格或要点自然融入当前工业界/学术界的前沿演进。
2. `## 二、已掌握较好的方向`：根据问答和思考题表现，简明列出学员已经懂了的知识点（一句带过即可，**不要展开详细讲解**）。
3. `## 三、需要重点加强的方向`：聚焦学员反复追问、容易混淆或思考题答偏的地方，归纳 3–6 个薄弱方向；每条写清「卡点表现」「强化要点」和建议回看的章节。若暂无问答记录，则列出本课最容易踩坑的 3–5 个核心难点供自测。
4. `## 四、复习与下一步建议`：给出简洁可执行的复习顺序或衔接方向。
"""

_summary_busy: set[str] = set()
_summary_lock = threading.Lock()


def _collect_course_qa(cid: str) -> tuple[str, int]:
    rows = db.rows(
        "SELECT a.id, a.doc, a.title, m.role, m.content FROM annotations a "
        "JOIN annotation_msgs m ON m.annotation_id = a.id "
        "WHERE a.doc LIKE ? ORDER BY a.doc, a.id, m.id",
        [f"practice:{cid}:%"],
    )
    by_ann: dict[int, dict] = {}
    for r in rows:
        item = by_ann.setdefault(r["id"], {"doc": r["doc"], "title": r["title"], "msgs": []})
        item["msgs"].append((r["role"], r["content"] or ""))
    chunks = []
    for item in by_ann.values():
        lines = [f"### {item['title']} ({item['doc']})"]
        for role, content in item["msgs"]:
            lim = 400 if role == "user" else 260
            lines.append(f"{'学员' if role == 'user' else '助教'}：{content.replace(chr(10), ' ')[:lim]}")
        chunks.append("\n".join(lines))
    text = "\n\n".join(chunks)
    if len(text) > 16000:
        text = text[:16000] + "\n…（其余记录已截断）"
    return text or "（暂无问答记录）", len(by_ann)


def _course_outline(c: dict) -> str:
    lines = []
    for x in c["lessons"]:
        p = c["dir"] / f"{x['id']}.md"
        steps = re.findall(r"^##\s+(.+)", p.read_text(encoding="utf-8"), re.M) if p.exists() else []
        lines.append(f"- {x['id']} {x['title']}：{' / '.join(steps)}")
    return "\n".join(lines)


def _generate_summary(cid: str) -> dict:
    c = load_course(cid)
    done_n = db.row("SELECT count(*) AS n FROM practice_done WHERE course=?", [cid])["n"]
    qa_text, qa_count = _collect_course_qa(cid)
    prompt = SUMMARY_PROMPT.format(
        title=c["title"], summary=c.get("summary") or "", done_n=done_n, total_n=len(c["lessons"]),
        outline=_course_outline(c), qa_count=qa_count, qa_text=qa_text,
    )
    r = agent.run_once(prompt, module="practice", readonly=True)
    content = (r.get("text") or "").strip()
    if not content:
        raise HTTPException(502, "生成课程总结失败：返回为空")
    now = db.now()
    db.execute("INSERT OR REPLACE INTO practice_summary (course, content, qa_count, at) VALUES (?,?,?,?)",
               [cid, content, qa_count, now])
    db.execute("INSERT OR IGNORE INTO practice_course_done (course, at) VALUES (?,?)", [cid, now])
    return {"content": content, "qa_count": qa_count, "at": now}


def _generate_summary_safe(cid: str) -> None:
    with _summary_lock:
        if cid in _summary_busy:
            return
        _summary_busy.add(cid)
    try:
        _generate_summary(cid)
    except Exception:  # noqa: BLE001
        pass
    finally:
        with _summary_lock:
            _summary_busy.discard(cid)


@router.post("/courses/{cid}/summary")
def course_summary_generate(cid: str):
    load_course(cid)
    with _summary_lock:
        if cid in _summary_busy:
            raise HTTPException(409, "这门课的总结正在生成中，请稍候")
        _summary_busy.add(cid)
    try:
        return {"summary_doc": _generate_summary(cid)}
    finally:
        with _summary_lock:
            _summary_busy.discard(cid)


# ---------- 实验格：学员（或 Claude 给的代码）在某一步下自己加的格子，代码和输出都存着 ----------

class LabIn(BaseModel):
    course: str
    lesson: str
    step: int = 0
    title: str = ""
    code: str = ""


class LabPatch(BaseModel):
    title: str | None = None
    code: str | None = None


@router.post("/lab")
def lab_add(body: LabIn):
    lesson_path(load_course(body.course), body.lesson)
    import secrets
    lab_id = "x" + secrets.token_hex(4)
    row = {"id": lab_id, "step": body.step, "title": body.title.strip()[:80] or "我的实验", "code": body.code, "at": db.now()}
    db.execute("INSERT INTO practice_lab (id, course, lesson, step, title, code, at) VALUES (?,?,?,?,?,?,?)",
               [lab_id, body.course, body.lesson, row["step"], row["title"], row["code"], row["at"]])
    return row


@router.patch("/lab/{lab_id}")
def lab_edit(lab_id: str, body: LabPatch):
    r = db.row("SELECT * FROM practice_lab WHERE id=?", [lab_id])
    if not r:
        raise HTTPException(404, "没有这个实验格")
    db.execute("UPDATE practice_lab SET title=?, code=? WHERE id=?",
               [(body.title if body.title is not None else r["title"]).strip()[:80] or r["title"], r["code"] if body.code is None else body.code, lab_id])
    return {"ok": True}


@router.delete("/lab/{lab_id}")
def lab_del(lab_id: str):
    r = db.row("SELECT course, lesson FROM practice_lab WHERE id=?", [lab_id])
    if not r:
        raise HTTPException(404, "没有这个实验格")
    db.execute("DELETE FROM practice_lab WHERE id=?", [lab_id])
    db.execute("DELETE FROM practice_cells WHERE k=?", [f"{r['course']}:{r['lesson']}:{lab_id}"])
    return {"ok": True}


class LabWriteIn(BaseModel):
    course: str
    lesson: str
    step: int = 0
    ask: str = ""
    context: str = ""
    lab_id: str = ""
    code: str = ""
    title: str = ""
    run: bool = False


LAB_PROMPT = """你在给实践课页面的「实验区」写一个代码格，学员会直接在页面里运行它。

## 课程上下文（这一步的讲解、课程代码格和最近的输出）
{context}

## 学员想做的实验
{ask}

## 要求
- 只输出两部分：第一行「标题：<不超过 20 字>」，然后一个 ```python 代码块，别的都不要。
- 代码在这门课的同一个 Jupyter 内核里执行：前面格子定义的变量可能还在，但别依赖，需要的 import 和数据自己准备。
- 结果用 ss 库展示（也可以 print），常用签名：`ss.kv(pairs, title="")`、`ss.table(rows, cols=None, title="")`、`ss.bars(items, title="", unit="")`、`ss.line(series, title="", x="step", y="loss")`、`ss.compare(a_title, a_text, b_title, b_text, title="")`、`ss.code(text, lang="python", title="")`、`ss.note(text, level="info")`。读结果的要点用 `ss.note(...)` 写一两句。
- 内核里没有 matplotlib、ipywidgets，页面也显示不了 ipywidgets 控件；想「拖动参数看曲线变化」用 `ss.sweep(fn, values, param="参数", title="", x="x", y="y")`，fn(值) 返回 `{{曲线名: [(x, y), ...]}}` 或 `(曲线, "读数说明")`。
- 控制在 1 分钟内跑完；要调大模型用 ss.llm(prompt, system)；不访问外网、不读写课程目录以外的文件。
- 不要使用任何工具，直接给代码。"""

EDIT_RULES = """## 怎么改
在现在的代码上改，只输出改动，不要重写整段。每处改动写成：
<<<<<<< 原
（现在代码里要换掉的连续几行，逐字照抄，能唯一定位）
=======
（换成的新代码）
>>>>>>> 新
可以有多处。只有几乎整段都要重写时，才直接给一个完整的 ```python 代码块。
要改标题就在第一行写「标题：…」，不改不写。别的解释都不要，不要使用任何工具。"""

LAB_EDIT_PROMPT = """你在改实践课页面「实验区」里的一个代码格，学员会直接在页面里运行它。

## 课程上下文（这一步的讲解、课程代码格和最近的输出）
{context}

## 现在的代码
```python
{code}
```
上次运行输出：{last}

## 学员要的改动
{ask}

""" + EDIT_RULES

LAB_FIX_PROMPT = """这个实验格有问题，在现在的代码上修好它，保持原来的意图。

## 现在的代码
```python
{code}
```

## 问题
{err}

""" + EDIT_RULES

EDIT_RE = re.compile(r"<<<<<<< ?原\n(.*?)\n?=======\n(.*?)\n?>>>>>>> ?新", re.S)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
LAB_MAX_FIX = 2
LAB_WAIT = 240


class EditMiss(Exception):
    pass


def _split_lab_reply(text: str) -> tuple[str, str]:
    m = re.search(r"```(?:python|py)?\n(.*?)```", text, re.S)
    if not m:
        raise HTTPException(502, "Claude 没给出代码块：" + text[:200])
    return _reply_title(text), m[1].rstrip() + "\n"


def _reply_title(text: str) -> str:
    t = re.search(r"标题[:：]\s*(.+)", text)
    return t[1].strip().strip("「」*")[:40] if t else ""


def _apply_reply(code: str, text: str) -> tuple[str, str]:
    edits = EDIT_RE.findall(text)
    if not edits:
        return _split_lab_reply(text)
    for old, new in edits:
        if code.count(old) != 1:
            raise EditMiss(f"这段「原」代码在现在的代码里{'找不到' if old not in code else '出现了不止一次'}，没法替换：\n{old[:600]}")
        code = code.replace(old, new, 1)
    return _reply_title(text), code


def _err_text(outputs: list[dict]) -> str:
    errs = [o for o in outputs if o.get("type") == "error"]
    tail = "\n".join(ANSI_RE.sub("", "\n".join(e.get("traceback") or [f"{e.get('ename')}: {e.get('evalue', '')}"])) for e in errs)
    return "运行报错：\n" + tail[-3000:]


def _run_lab(c: dict, course: str, lesson: str, lab_id: str, code: str):
    RT.touch("local")
    s, kid = kernel_for(c, "local")
    ex = K.execute(f"{course}:{lesson}:{lab_id}", code, lambda: K.ws_transport(s, kid), on_activity=lambda: RT.touch("local"))
    for _ in range(LAB_WAIT * 10):
        if ex.status not in ("queued", "running"):
            break
        threading.Event().wait(0.1)
    return ex


@router.post("/lab/write")
def lab_write(body: LabWriteIn):
    """实验格：Claude 新写一格，或在原代码上只改改动的几行；讨论里 Claude 给的代码原样放进来（带 lab_id 就替换那一格）。
    run=True 时先在内核里跑，报错把报错交回 Claude 在原代码上修，最多修两轮，跑通再交给页面。"""
    c = load_course(body.course)
    lesson_path(c, body.lesson)
    cur = db.row("SELECT * FROM practice_lab WHERE id=? AND course=? AND lesson=?", [body.lab_id, body.course, body.lesson]) if body.lab_id else None
    if body.lab_id and not cur:
        raise HTTPException(404, "没有这个实验格")
    if not body.code and not body.ask.strip():
        raise HTTPException(400, "先写想做的实验")
    session, err = "", ""
    if body.code:
        title, code = (cur["title"] if cur else body.title.strip()[:80] or "我的实验"), body.code
    elif cur:
        out = db.row("SELECT outputs FROM practice_cells WHERE k=?", [f"{body.course}:{body.lesson}:{cur['id']}"])
        r = agent.run_once(LAB_EDIT_PROMPT.format(context=body.context[-12000:], code=cur["code"], last=out["outputs"][:3000] if out else "（还没运行）",
                                                  ask=body.ask), module="practice", readonly=True)
        session = r.get("session") or ""
        try:
            title, code = _apply_reply(cur["code"], r.get("text") or "")
        except EditMiss as e:
            title, code, err = "", cur["code"], str(e)
        title = title or cur["title"]
    else:
        r = agent.run_once(LAB_PROMPT.format(context=body.context[-12000:], ask=body.ask), module="practice", readonly=True)
        session = r.get("session") or ""
        title, code = _split_lab_reply(r.get("text") or "")
        title = title or body.ask[:30]
    row = dict(cur) if cur else lab_add(LabIn(course=body.course, lesson=body.lesson, step=body.step, title=title, code=code))
    ex, fixes = None, 0
    while body.run or err:
        if not err:
            try:
                ex = _run_lab(c, body.course, body.lesson, row["id"], code)
            except HTTPException:
                break
            if ex.status != "error":
                break
            err = _err_text(ex.outputs)
        if fixes == LAB_MAX_FIX:
            break
        fixes += 1
        r = agent.run_once(LAB_FIX_PROMPT.format(code=code, err=err), module="practice", readonly=True, session=session)
        session = r.get("session") or session
        try:
            t, code = _apply_reply(code, r.get("text") or "")
            title, err = t or title, ""
        except (EditMiss, HTTPException) as e:
            err = str(getattr(e, "detail", e))
    db.execute("UPDATE practice_lab SET code=?, title=? WHERE id=?", [code, title, row["id"]])
    return {**{k: row[k] for k in ("id", "step", "at")}, "title": title, "code": code,
            "exec": ex.id if ex else "", "status": ex.status if ex else "", "fixes": fixes, "miss": err}


# ---------- 课程里 ss.llm() 用的本机 Claude ----------

class LlmIn(BaseModel):
    prompt: str
    system: str = ""


LLM_PREAMBLE = ("你正在一段教学代码里充当被调用的大模型：只根据收到的输入生成文本，严格按要求的格式输出。"
                "不要使用任何工具，不要搜索、不要读文件、不要访问输入里出现的网址。\n\n")


@router.post("/llm")
def llm(body: LlmIn):
    r = agent.run_once(body.prompt, module="practice", system=LLM_PREAMBLE + body.system, readonly=True)
    return {"text": r["text"]}


# ---------- 生成新课程（任意主题 / 仓库） ----------

class GenIn(BaseModel):
    topic: str
    repo: str = ""
    runtime: str = "local"


GEN_PROMPT = """为本地学习平台的「实践」板块写一门实践课，主题：{topic}{repo_line}。
要求：讲解和动手交替，读者能在页面里逐格运行代码、看到结果。先读格式说明 {fmt}，再参考范例课程 {example}（看 course.json 和前两课）。
把课程写到目录 {out}/<课程 id>/（id 用小写英文和短横线）：course.json + 4–6 课 NN-xxx.md。
- runtime 用 "{runtime}"（cloud=阿里云 GPU，local=本机 CPU / Apple GPU）；依赖写进 pip。
- 每课 3–6 步，每步遵循五件套：讲清一个概念（附参数/符号表）→ 一个短代码格（≤ 25 行，辅助函数放 `lib/`，能在几秒到几十秒内跑完）→ 用 `ss.note(...)` 写清读结果要点 → 适当附「改动 → 预期 → 说明」或 `ss.sweep` 滑块 → 一个「> 思考：」问题；每课末尾加「对照与防坑」或横向对比表。
- 可视化一律用 ss 库（`ss.kv / table(rows, cols, title) / bars / tokens / topk / heat / image / compare / line / sweep / trace / note / train_live`），严禁使用 matplotlib 或 ipywidgets。
- 要调大模型就用 ss.llm(prompt, system)（走本机 Claude，不需要 API key）。
- 代码要真能跑：写完后在本机用 python 检查语法（python -m py_compile 不适用于 md，可把代码格抽出来检查）。
最后一行只输出课程 id。"""


@router.post("/generate")
def generate(body: GenIn):
    MINE.mkdir(parents=True, exist_ok=True)
    jid = jobs.submit("practice", GEN_PROMPT.format(
        topic=body.topic, repo_line=f"，围绕仓库 {body.repo}" if body.repo else "", fmt=RT.ASSETS / "COURSE_FORMAT.md",
        example=BUILTIN / "minimind", out=MINE, runtime=body.runtime), ref=f"practice:gen", add_dirs=[str(RT.ASSETS), str(MINE)])
    return {"job": jid}


@router.get("/for")
def course_for(url: str = ""):
    """深度学习板块的项目页用：这个仓库有没有对应的实践课。"""
    u = url.rstrip("/").lower()
    for d in course_dirs():
        c = json.loads((d / "course.json").read_text(encoding="utf-8"))
        repo = c.get("repo") or ""
        repo = repo["url"] if isinstance(repo, dict) else repo
        if repo and repo.rstrip("/").removesuffix(".git").lower() == u.removesuffix(".git"):
            return {"id": d.name, "title": c.get("title")}
    return {}


def on_startup():
    RT.on_startup()


def agent_context(ref: str) -> str:
    cs = courses()["courses"]
    return "实践课：" + "；".join(f"{c['title']}（{'已完成，' if c['completed_at'] else ''}{c['done']}/{c['lessons']} 课完成，运行在{'阿里云 GPU' if c['runtime'] == 'cloud' else '本机'}）" for c in cs)

"""阅读批注：平台里能读的材料（调研报告、深读笔记、知识库文档、学习计划、产品雷达卡片、复盘 AI 分析）可以划线评论、直接问 Claude，讨论都存下来。

doc 是材料的稳定标识：research:<id>:synth / research:<id>:r<结果id> / research_doc:<id> / learn:item:<id> /
learn:plan:<id> / learn:step:<id> / kb:<相对路径> /
intel:event:<id> / intel:company:<slug> / intel:growth:<id> / review:<日期>:improve|check|reflection /
practice:<课程>:<课>:<步骤序号|intro>（实践课的一步，source 带讲解 + 代码 + 最新输出） /
techfig:<图号>（技术地图图解的一张图，quote = 针对的面板标题，prefix = 框选区域；source 由后端从图的 SVG 抽，见 techfig.py）。一条批注 = 一段划线（quote 为空表示针对全文）+ 一串讨论；
每份材料可以打 1–5 星（doc_ratings，按 doc 一条），深读条目的星级同步回 learn_items.rating。
问 Claude 时在后台线程里跑 claude -p，第一问带上全文和划线，追问续接同一个会话。讨论同步进知识库 annotations/。
"""
from __future__ import annotations

import logging
import re
import threading

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import agent, db, image_gen_mcp, kb, settings, techfig, usage

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/annotations", tags=["annotations"])
active = 0  # 正在回答的提问数；自动重启会等它归零（和对话一起算）
_lock = threading.Lock()
MAX_PARALLEL = 3
_slots = threading.Condition()
_running = 0
_queue: list[int] = []

SCHEMA = """
CREATE TABLE IF NOT EXISTS annotations (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    doc            TEXT NOT NULL,
    title          TEXT DEFAULT '',
    link           TEXT DEFAULT '',           -- 平台内链接，如 #research/r/3
    quote          TEXT DEFAULT '',           -- 划线的原文；空 = 针对全文
    prefix         TEXT DEFAULT '',           -- 划线前后的原文，材料重新渲染后用来重新定位
    suffix         TEXT DEFAULT '',
    status         TEXT DEFAULT 'open',       -- open / resolved
    engine_session TEXT DEFAULT '',           -- 问 Claude 的会话，追问时续接
    created_at     TEXT,
    updated_at     TEXT
);
CREATE INDEX IF NOT EXISTS idx_annotations_doc ON annotations(doc);
CREATE TABLE IF NOT EXISTS annotation_msgs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    annotation_id INTEGER NOT NULL,
    role          TEXT NOT NULL,              -- user / assistant
    content       TEXT DEFAULT '',
    status        TEXT DEFAULT 'done',        -- assistant：pending / done / failed
    log           TEXT DEFAULT '',            -- assistant：回答过程中用到的工具
    created_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_annotation_msgs ON annotation_msgs(annotation_id);
CREATE TABLE IF NOT EXISTS doc_ratings (
    doc        TEXT PRIMARY KEY,
    stars      INTEGER NOT NULL,              -- 1-5
    title      TEXT DEFAULT '',
    link       TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_doc_ratings_stars ON doc_ratings(stars);
"""

SYSTEM = agent.PLATFORM_GUIDE + """

## 你现在的角色：阅读助手
用户正在平台里读一份材料，对其中一段（或全文）提问。围绕这份材料回答：先直接回答，再补充必要的背景；
引用原文时用「」标出；材料里没有、需要外部信息的可以联网查，给出来源和日期；不确定就说不确定。
这是讨论，不要修改平台数据。回答用中文 markdown，一般 3–10 行，用户要求展开时再展开。
用户要你画图时有两个工具，拿到结果后把它给的 markdown 原样放进回答，再用几行文字说明图里画了什么：
- draw_diagram（默认）：你按工具说明里的画法写 SVG，平台渲染成图。网络结构、矩阵形状、流程、参数账本这类文字和数字多的图都用它，字和数字不会写错。
- draw_figure：AI 生图（Codex / Antigravity），只用于示意图、插画这类不在乎精确文字的图，或用户点名要用 Codex / Antigravity 生图时；prompt 里把要画的内容原样写全，用户点名 Antigravity / Gemini 就传 engine="antigravity"。
你自己仍然不能跑命令或写文件，也不要用 Mermaid 代替出图（除非工具报错，那时先说明错误）。"""

ASK_PROMPT = """材料：《{title}》{link}
{quote_part}
材料全文（markdown{cut}）：
<<<材料
{source}
材料>>>

用户的问题：{question}"""
FOLLOW_PROMPT = """（继续讨论同一份材料{quote_ref}）用户追问：{question}"""
PRACTICE_RULE = """
这是实践课页面。你给的代码会被放进实验格、在平台的 Jupyter 内核里直接运行，必须能跑通：
- 展示一律用 ss 库（ss.kv / table / bars / line / heat / compare / code / note），内核里没有 matplotlib、ipywidgets，页面也显示不了 ipywidgets 控件。
- 想要「拖动参数、看曲线跟着变」用 ss.sweep(fn, values, param="β", x="Δ", y="损失")：fn(值) 返回 {曲线名: [(x, y), ...]}，可以返回 (曲线, "读数说明")。
- 前面课程格子里的变量可能还在，但别依赖；需要的 import 和数据自己准备，1 分钟内跑完。"""
DEFAULT_QUESTION = "解释这段：在说什么、为什么重要、有什么容易误解或需要注意的地方。"
MAX_SOURCE = 60000


def _thread(aid: int) -> dict:
    a = db.row("SELECT * FROM annotations WHERE id=?", [aid])
    if not a:
        raise HTTPException(404, "批注不存在")
    a["msgs"] = db.rows("SELECT * FROM annotation_msgs WHERE annotation_id=? ORDER BY id", [aid])
    return a


@router.get("")
def list_annotations(doc: str):
    return [_thread(a["id"]) for a in db.rows("SELECT id FROM annotations WHERE doc=? ORDER BY id", [doc])]


@router.get("/counts")
def counts(prefix: str):
    """按 doc 前缀统计讨论串：{doc: {open, total}}，给列表页打角标。"""
    rows = db.rows("SELECT doc, sum(status='open') AS open, count(*) AS total FROM annotations WHERE doc LIKE ? GROUP BY doc",
                   [prefix.replace("%", "") + "%"])
    return {r["doc"]: {"open": r["open"], "total": r["total"]} for r in rows}


@router.get("/recent")
def recent(limit: int = 30):
    """最近有讨论的批注（不分材料），给知识库 / 对话 Agent 用。"""
    rows = db.rows("SELECT id FROM annotations ORDER BY updated_at DESC LIMIT ?", [limit])
    return [_thread(a["id"]) for a in rows]


class RatingIn(BaseModel):
    doc: str
    title: str = ""
    link: str = ""
    stars: int = Field(ge=0, le=5)


_LEARN_ITEM = re.compile(r"^learn:item:(\d+)$")
_seeded = False


def _seed_learn_items() -> None:
    """深读条目以前的评分记在 learn_items.rating，第一次用评分时并进来。"""
    global _seeded
    if _seeded:
        return
    _seeded = True
    if db.row("SELECT name FROM sqlite_master WHERE type='table' AND name='learn_items'"):
        db.execute("INSERT OR IGNORE INTO doc_ratings (doc, stars, title, link, created_at, updated_at) "
                   "SELECT 'learn:item:'||id, rating, COALESCE(title,''), '#learn/item/'||id, updated_at, updated_at "
                   "FROM learn_items WHERE rating>0")


@router.get("/rating")
def get_rating(doc: str):
    _seed_learn_items()
    return db.row("SELECT * FROM doc_ratings WHERE doc=?", [doc]) or {"doc": doc, "stars": 0}


@router.put("/rating")
def put_rating(body: RatingIn):
    if not body.doc.strip():
        raise HTTPException(400, "缺少 doc")
    _seed_learn_items()
    now = db.now()
    if body.stars:
        db.execute("INSERT INTO doc_ratings (doc, stars, title, link, created_at, updated_at) VALUES (?,?,?,?,?,?) "
                   "ON CONFLICT(doc) DO UPDATE SET stars=excluded.stars, title=excluded.title, link=excluded.link, updated_at=excluded.updated_at",
                   [body.doc, body.stars, body.title[:200], body.link, now, now])
    else:
        db.execute("DELETE FROM doc_ratings WHERE doc=?", [body.doc])
    m = _LEARN_ITEM.match(body.doc)
    if m and db.row("SELECT id FROM learn_items WHERE id=?", [int(m[1])]):
        from .modules import _reads
        db.update("learn_items", int(m[1]), {"rating": body.stars, "updated_at": now})
        _reads.sync_task(int(m[1]))
    return get_rating(body.doc)


@router.get("/ratings")
def list_ratings(min: int = 1, prefix: str = "", limit: int = 500):
    """打过分的材料，分高的、新的在前；prefix 按 doc 前缀筛（intel:growth: / research / learn:item: …）。"""
    _seed_learn_items()
    return db.rows("SELECT * FROM doc_ratings WHERE stars>=? AND doc LIKE ? ORDER BY stars DESC, updated_at DESC LIMIT ?",
                   [min, prefix.replace("%", "") + "%", limit])


class NewIn(BaseModel):
    doc: str
    title: str = ""
    link: str = ""
    quote: str = ""
    prefix: str = ""
    suffix: str = ""
    text: str = ""
    ask: bool = False        # 要 Claude 回答
    edit: bool = False       # 图解：要 Claude 直接改图（techfig.py）
    source: str = ""         # 材料全文（markdown），第一次提问时作为上下文
    note_kind: str = ""      # 评论或提问同时贴到便签，这是便签类型；空 = 不贴


@router.post("")
def create(body: NewIn):
    if not body.doc.strip():
        raise HTTPException(400, "缺少 doc")
    if not body.text.strip() and not body.ask and not body.edit:
        raise HTTPException(400, "写点评论，或者问 Claude")
    if body.edit:
        _edit_fig(body.doc)
    now = db.now()
    aid = db.insert("annotations", {"doc": body.doc, "title": body.title[:200], "link": body.link, "quote": body.quote[:2000],
                                    "prefix": body.prefix[-200:], "suffix": body.suffix[:200], "created_at": now, "updated_at": now})
    _post(aid, body.text, body.ask, body.source, techfig.start_edit(aid, _edit_fig(body.doc), body.prefix) if body.edit else 0)
    _to_note(aid, body.text, body.note_kind)
    return _thread(aid)


def _edit_fig(doc: str) -> str:
    if not doc.startswith("techfig:"):
        raise HTTPException(400, "只有技术地图图解能让 Claude 直接改")
    return doc.split(":", 1)[1]


class MsgIn(BaseModel):
    text: str = ""
    ask: bool = False
    edit: bool = False
    source: str = ""
    note_kind: str = ""


@router.post("/{aid}/msgs")
def reply(aid: int, body: MsgIn):
    a = _thread(aid)
    if not body.text.strip() and not body.ask and not body.edit:
        raise HTTPException(400, "内容为空")
    if any(m["status"] == "pending" for m in a["msgs"]):
        raise HTTPException(400, "Claude 还在回答上一个问题")
    eid = techfig.start_edit(aid, _edit_fig(a["doc"]), a["prefix"]) if body.edit else 0
    _post(aid, body.text, body.ask, body.source, eid)
    _to_note(aid, body.text, body.note_kind)
    return _thread(aid)


class PatchIn(BaseModel):
    status: str


@router.patch("/{aid}")
def patch(aid: int, body: PatchIn):
    if body.status not in ("open", "resolved"):
        raise HTTPException(400, "status 只能是 open / resolved")
    _thread(aid)
    db.update("annotations", aid, {"status": body.status, "updated_at": db.now()})
    kb.schedule_sync()
    return _thread(aid)


@router.delete("/{aid}")
def delete(aid: int):
    _thread(aid)
    db.execute("DELETE FROM annotation_msgs WHERE annotation_id=?", [aid])
    db.execute("DELETE FROM annotations WHERE id=?", [aid])
    kb.schedule_sync()
    return {"ok": True}


def _to_note(aid: int, text: str, kind: str) -> None:
    """人写的评论和问题贴到便签；没写字只点「问 Claude」的只在深度学习的材料上算，一条讨论串记一张。"""
    if not kind.strip():
        return
    from .modules import notes
    a = db.row("SELECT * FROM annotations WHERE id=?", [aid])
    if text.strip():
        notes.from_comment(a, text.strip(), kind)
    elif a["doc"].startswith("learn:") and not notes.has_annotation_note(aid):
        notes.from_comment(a, notes.asked_text(a), kind)


def _post(aid: int, text: str, ask: bool, source: str, eid: int = 0) -> None:
    """eid：图解改图（techfig_edits 的 id），回答完把 Claude 给的替换落到画图脚本。"""
    ask = ask or bool(eid)
    now = db.now()
    text = text.strip()
    if text:
        db.insert("annotation_msgs", {"annotation_id": aid, "role": "user", "content": text, "created_at": now})
    elif ask:  # 只点了「问 Claude」：记下默认问题，讨论串里看得出问了什么
        db.insert("annotation_msgs", {"annotation_id": aid, "role": "user", "content": DEFAULT_QUESTION, "created_at": now})
    db.update("annotations", aid, {"updated_at": now})
    if ask:
        mid = db.insert("annotation_msgs", {"annotation_id": aid, "role": "assistant", "status": "pending", "created_at": now})
        threading.Thread(target=_answer, args=(aid, mid, text or DEFAULT_QUESTION, source, eid), daemon=True,
                         name=f"annotation-{aid}").start()
    doc = db.row("SELECT doc FROM annotations WHERE id=?", [aid])["doc"]
    if doc.startswith("learn:item:") and doc.rsplit(":", 1)[1].isdigit():  # 在深读文档上划线讨论也算读完
        from .modules import _reads
        _reads.sync_task(int(doc.rsplit(":", 1)[1]))
    kb.schedule_sync()


def _prompt(a: dict, question: str, source: str) -> str:
    if a["engine_session"]:
        return FOLLOW_PROMPT.format(quote_ref=f"，划线：「{a['quote'][:200]}」" if a["quote"] else "", question=question)
    quote_part = (f"用户针对：{a['quote'] or '整张图'}\n" if a["doc"].startswith("techfig:") else
                  f"用户划线的段落：「{a['quote']}」\n（前文：…{a['prefix'][-80:]}　后文：{a['suffix'][:80]}…）\n"
                  if a["quote"] else "用户针对全文提问。\n")
    cut = len(source) > MAX_SOURCE
    return ASK_PROMPT.format(title=a["title"] or a["doc"], link=f"（平台链接 {a['link']}）" if a["link"] else "",
                             quote_part=quote_part, cut="，太长已截断" if cut else "",
                             source=(source[:MAX_SOURCE] if source else "（没有提供全文，只根据划线和你能查到的资料回答）"),
                             question=question) + (PRACTICE_RULE if a["doc"].startswith("practice:") else "") + \
        (techfig.RULE if a["doc"].startswith("techfig:") else "")


def _enter(mid: int) -> None:
    global _running
    shown = -1
    with _slots:
        _queue.append(mid)
        while _queue[0] != mid or _running >= MAX_PARALLEL:
            ahead = _queue.index(mid)
            if ahead != shown:
                shown = ahead
                db.update("annotation_msgs", mid, {"log": f"排队中：同时最多 {MAX_PARALLEL} 个问 Claude，前面还有 {ahead} 个"})
            _slots.wait(1)
        _queue.pop(0)
        _running += 1
        _slots.notify_all()
    if shown >= 0:
        db.update("annotation_msgs", mid, {"log": ""})


def _leave() -> None:
    global _running
    with _slots:
        _running -= 1
        _slots.notify_all()


def _answer(aid: int, mid: int, question: str, source: str, eid: int = 0) -> None:
    global active
    with _lock:
        active += 1
    texts, tools, errors, session, final, status = [], [], [], "", "", "failed"
    _enter(mid)
    try:
        a = db.row("SELECT * FROM annotations WHERE id=?", [aid])
        engine = settings.get("engines.default", "claude")
        dirs = [str(kb.KB_DIR)]
        prompt = ""
        if a["doc"].startswith("techfig:"):
            fid = a["doc"].split(":", 1)[1]
            source = source or techfig.source(fid, techfig.parse_region(a["prefix"]))
            dirs += [str(techfig.FIGDIR), str(techfig.WORK)]
            if eid:
                prompt = techfig.edit_prompt(a, question, with_region=bool(a["engine_session"]))
                if not a["engine_session"]:
                    prompt = _prompt(a, "（见文末改图要求）", source) + "\n\n" + prompt
        for ev in agent.run_stream(prompt or _prompt(a, question, source), engine=engine, system=SYSTEM,
                                   session=a["engine_session"], add_dirs=dirs, readonly=True, mcp=image_gen_mcp.server()):
            if ev["type"] == "session":
                session = ev["id"]
            elif ev["type"] == "text":  # 边写边存，页面轮询时能看到进度
                texts.append(ev["text"])
                db.update("annotation_msgs", mid, {"content": "\n\n".join(texts)})
            elif ev["type"] == "tool":
                tools.append(ev["text"])
                db.update("annotation_msgs", mid, {"log": "\n".join(tools[-30:])})
            elif ev["type"] == "error":
                errors.append(ev["text"])
            elif ev["type"] == "done":
                final = ev["text"]
                usage.record("annotate", ev.get("usage"), ref=f"annotation:{aid}", engine=ev.get("engine", ""))
        status = "done" if final else "failed"
        if eid and final:
            db.update("annotation_msgs", mid, {"content": final + "\n\n（正在把修改落到画图脚本并重跑出图…）"})
            final += "\n\n" + techfig.apply(eid, mid, final)
    except Exception as e:  # noqa: BLE001
        log.exception("annotation %s answer failed", aid)
        errors.append(str(e))
    finally:
        if eid and db.row("SELECT status FROM techfig_edits WHERE id=?", [eid])["status"] == "running":
            techfig.fail(eid, errors[-1] if errors else "Claude 没有给出回答")
        content = final or "\n\n".join(texts) or "（没有得到回答：" + (errors[-1] if errors else "Claude 没有输出") + "）"
        db.update("annotation_msgs", mid, {"content": content, "status": status,
                                           "log": "\n".join(tools[-30:] + [f"[error] {x}" for x in errors[-5:]])})
        patch_ = {"updated_at": db.now()}
        if session:
            patch_["engine_session"] = session
        db.update("annotations", aid, patch_)
        kb.schedule_sync()
        _leave()
        with _lock:
            active -= 1

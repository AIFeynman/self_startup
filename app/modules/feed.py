"""信息推荐：从 HN/HF/AlphaXiv/GitHub/博客 RSS 与官方站/播客/Reddit/X/Product Hunt/YouTube 与 B 站视频收集 AI 相关内容，按热度/新鲜度/兴趣/反馈排序。

不做逐条提炼：只展示标题 + 简介 + 链接 + 「为什么推荐」。排序逻辑见 _feed_rank.py，采集见 _feed_sources.py。
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import agent, db, notify, settings
from . import _feed_follow as follow
from . import _feed_cluster as cluster
from . import _feed_gist as gist
from . import _feed_hn as hnd
from . import _people as people_mod
from . import _people_methods as methods_mod
from . import _feed_product as pa
from . import _read_log
from . import _feed_profile as prof
from . import _feed_judge as judge
from . import _feed_rank as rk
from . import _feed_sources as src
from . import _xart
from . import _feed_topics as topics

log = logging.getLogger(__name__)

TITLE = "信息推荐"
ORDER = 30
SCHEMA = """
CREATE TABLE IF NOT EXISTS feed_items (
    id          TEXT PRIMARY KEY,          -- source:external_id，稳定去重键
    source      TEXT NOT NULL,             -- hn / hf / arxiv / github / blog / reddit / producthunt / twitter ...
    type        TEXT NOT NULL,             -- paper / blog / product / repo / discussion / news
    title       TEXT NOT NULL,
    summary     TEXT DEFAULT '',           -- ≤400 字
    url         TEXT DEFAULT '',
    date        TEXT DEFAULT '',
    popularity  REAL DEFAULT 0,            -- 来源热度：points / stars / likes / upvotes
    extra       TEXT DEFAULT '{}',
    fetched_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_feed_items_fetched ON feed_items(fetched_at);
CREATE TABLE IF NOT EXISTS feed_feedback (
    item_id     TEXT PRIMARY KEY,
    vote        INTEGER DEFAULT 0,         -- 1 赞 / -1 踩 / 0 无
    saved       INTEGER DEFAULT 0,
    hidden      INTEGER DEFAULT 0,
    updated_at  TEXT
);
CREATE TABLE IF NOT EXISTS feed_picks (         -- 进过今日精选的条目：被换下后还能在「之前的精选」里找到
    item_id     TEXT PRIMARY KEY,
    first_at    TEXT NOT NULL,
    last_at     TEXT NOT NULL              -- 最后一次在精选里，UTC
);
CREATE TABLE IF NOT EXISTS feed_query_log (    -- 每个搜索词搜过几次：没收到条目时靠它判「没搜到」
    source      TEXT NOT NULL,             -- hn / github / reddit / youtube / zhihu / x
    query       TEXT NOT NULL,             -- 小写
    runs        INTEGER DEFAULT 0,
    last_run    TEXT,
    PRIMARY KEY (source, query)
);
CREATE TABLE IF NOT EXISTS feed_vote_log (     -- 每次赞 / 踩 / 取消都追加一行：feed_feedback 只有当前状态，算不出每周变化
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id     TEXT NOT NULL,
    vote        INTEGER NOT NULL,
    at          TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feed_profiles (     -- 每周提炼的偏好，只追加，最新一条生效
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    model       TEXT DEFAULT '',
    n_liked     INTEGER DEFAULT 0,
    n_disliked  INTEGER DEFAULT 0,
    data        TEXT NOT NULL              -- summary / interests / differences / boost / penalize / recall
);
"""

# settings.feed 之外的旋钮的缺省值（可在 data/settings.json 的 feed 下覆盖）
CFG_DEFAULTS = {
    "half_life_hours": 72,
    "profile_on": True,           # 每周偏好提炼：关掉后不再自动提炼，提炼结果也不影响排序和搜索词
    "profile_days": 7,
    "auto_refresh_hours": 6,      # 数据超过这么久自动后台刷新；0 = 关闭
    "stale_source_days": 7,       # 某来源最新条目早于这么多天，status 里标为停更
    # 搜索关键词：一份主题表派生 HN / GitHub / Reddit / YouTube / 知乎（/ X）的搜索词，见 _feed_topics.py；
    # 页面「关键词」里维护。settings 里显式写了 <来源>_queries 的来源仍用老列表
    "topics": topics.DEFAULT_TOPICS,
    "topic_caps": {},             # 覆盖每个来源的词数上限，如 {"youtube": 4, "x": 3}
    "github_min_stars": 100,      # 搜索新建仓库时的最低星数（太低全是刚建的小项目）
    "github_trending_languages": [""],  # 每日 Trending 看哪些语言："" = 全部语言，可加 "python" "typescript"
    # 重点机构的新仓库：和官方博客一样加「官方」分；机构名对照见 _feed_rank.GITHUB_ORGS，不在里面的显示 GitHub 账号名
    "github_watch_orgs": ["deepseek-ai", "openai", "anthropics", "google", "google-deepmind", "google-research",
                          "meta-llama", "facebookresearch", "microsoft"],
    "github_watch_min_stars": 5,  # 重点机构新仓库的最低星数：滤掉大厂每天建的内部空仓库
    # Reddit：实践经验和前沿讨论最集中的版块；.env 配 REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET 走官方 API（有票数），否则走 RSS
    "reddit": ["LocalLLaMA", "ClaudeAI", "ClaudeCode", "MachineLearning", "LLMDevs", "AI_Agents", "ChatGPTCoding", "mcp"],
    # 视频：YouTube 频道 id（UC 开头；显示名见 _feed_follow.KNOWN_NAMES，「关注源」里可用 @handle 添加）
    "youtube_channels": ["UCXUPKJO5MZQN11PqgIvyuvQ", "UCbfYPyITQ-7l4upoX8nvctg", "UCZHmQk67mSJgfCCTn7xBfew",
                         "UCNJ1Ymd5yFuUPtn21xtRbbw", "UCXl4i9dYBrFOabk0xGmbkRA", "UCMLtBahI5DMrt0NPvDSoIRQ",
                         "UCrDwWp7EBBv4NwvScIpBDOA", "UCXZCJLdBC09xxGZ6gcdrc6A", "UCP7jMXSY2xbc3KCAE0MHQ-A",
                         "UCLKPca3kwwd-B59HNr-_lvA", "UCxBcwypKK-W3GHd_RZ9FZrQ", "UC2ggjtuuWvxrHHHiaDH1dlQ",
                         "UCYO_jab_esuFRV4b17AJtAw", "UCSHZKyawb77ixDdsGog4iWA", "UCcefcZRL2oaA_uBNeo5UOWg",
                         "UCtAcpQcYerN8xxZJYTfWBMw", "UCBa5G_ESCn8Yd4vw5U-gIcg",
                         # 创投 / 创业访谈：a16z、Sequoia、Every、Cognitive Revolution、20VC
                         "UC9cn0TuPq4dnbTY-CBsm8XA", "UCWrF0oN6unbXrWsTN7RctTw", "UCjIMtrzxYc0lblGhmOgC_CA",
                         "UCjNRVMBVI30Sak_p6HRWhIA", "UCf0PBRjhf0rF8fWBIxTuoWA",
                         # 知名技术博主：Fireship、bycloud、Computerphile、StatQuest、Jeremy Howard、Sebastian Raschka、
                         # hu-po、Welch Labs、Sam Witteveen、ByteByteGo、code_report、Theo、Cole Medin、IndyDevDan、
                         # LangChain、No Priors
                         "UCsBjURrPoezykLs9EqgamOA", "UCgfe2ooZD3VJPB6aJAnuQng", "UC9-y-6csu5WGm29I7JiwpnA",
                         "UCtYLUTtgS3k1Fg4y5tAhLbw", "UCX7Y2qWriXpqocG97SFW2OQ", "UC_CzsS7UTjcxJ-xXp1ftxtA",
                         "UCI5dM9hNYAXwuvhQRXwzzww", "UConVfxXodg78Tzh5nNu85Ew", "UC55ODQSvARtgSyc8ThfiepQ",
                         "UCZgt6AzoyjslHTC9dz0UoTw", "UC1kBxkk2bcG78YBX7LMl9pQ", "UCbRP3c757lWg9M-U7TyEkXA",
                         "UCMwVTLZIRRUyyVrkjDpn4pA", "UC_x36zCEGilGpB1m-V4gmjg", "UCC-lyoTfSrcJzA1ab3APAgw",
                         "UCSI7h9hydQ40K5MJHnCrQvw"],
    "bilibili": ["1567748478"],   # B 站 UP 主 uid（经 RSSHub，公共实例不稳）
    "video_days": 21,
    # 知乎：专栏 id（zhuanlan.zhihu.com/<id>，经 RSSHub；公共实例限流狠，别加太多）+ 热榜里技术相关的问题；都过 Jev 价值判断
    "zhihu_columns": ["jiqizhixin"],
    "zhihu_hot": True,
    "zhihu_days": 14,
    "video_langs": ["en", "zh"],   # YouTube 搜索 / 热门只收这些语言（音频语言）；订阅频道不受影响
    "youtube_trending": ["28", "27"],   # YouTube 热门榜分类：28 科技、27 教育（要 YOUTUBE_API_KEY，1 配额 / 次）
    "youtube_region": "US",
    "bilibili_ranking": ["knowledge"],   # B 站排行榜分区（经 RSSHub）：knowledge 知识区，可加 tech 科技区
    "x_days": 3,                  # X：只要最近几天的推文
    "x_min_likes": 100,           # X 名单账号：低于这个赞数的推文不收
    "x_per_account": 2,           # X 名单账号：每人每次最多收几条
    "x_priority": ["thedankoe"],  # X 重点关注：加分比普通名单高，前 30 不占 X 配额；不在名单里也会抓
    "producthunt_days": 2,
    "yc_days": 3,                 # Launch YC：只要最近几天的产品发布（只留 AI 相关）
    "gist_enabled": True,         # 完整刷新后给排序前列生成中文一句话（DeepSeek，.env 的 DEEPSEEK_API_KEY）
    "gist_top": 60,               # 「全部」前多少条
    "gist_per_type": 10,          # 每个分类前多少条
    "gist_max": 150,              # 每次最多生成几条（排序前列优先，其余往后补）
    "gist_model": "deepseek-v4-flash",
    "local_model": "light",   # 本机引擎的档位：中文一句话、X 事件聚合这类低强度活
    "hn_digest_enabled": True,    # 刷新 HN 后读评论区提炼（链接 / 技术产品 / 观点 / 经验），进「HN 精读」
    "hn_digest_top": 30,          # 每次最多提炼几帖（按分数从高到低，已提炼且评论没明显变多的跳过）
    "hn_digest_min_comments": 30, # 评论少于这个数的帖子不提炼
    "product_analysis_top": 20,   # 「产品」分类前多少条生成产品分析（收入 / 商业模式 / 定位 / 价值 / 痛点）
    "trustmrr_days": 30,          # TrustMRR：只要最近几天挂牌出售的产品
    "judge_enabled": True,        # 每次刷新后用 Jev 判：Trending 项目是否 AI、官方内容是否重要（.env 的 TYPESAFE_API_KEY / JEV_API_KEY）
    "sources": ["hn", "hf", "alphaxiv", "arxiv_search", "github", "rss", "sites", "podcast", "xiaoyuzhou", "reddit", "x", "producthunt",
                "yc", "trustmrr", "analysis", "video", "zhihu"],
}
# 分类 → 采集器：分类页上的「刷新」只跑这些来源
TYPE_SOURCES = {"paper": ["hf", "alphaxiv", "arxiv_search"], "blog": ["rss", "sites", "zhihu"], "podcast": ["podcast", "xiaoyuzhou"],
                "product": ["producthunt", "yc", "trustmrr", "analysis"], "repo": ["github"], "discussion": ["reddit", "x", "zhihu"],
                "x_article": ["x"], "video": ["video"], "hn": ["hn"], "cn": ["zhihu", "video"]}
TYPES = {"paper": "论文", "blog": "博客", "podcast": "播客", "product": "产品", "repo": "项目", "discussion": "讨论",
         "video": "视频", "news": "资讯"}

router = APIRouter()
_state: dict = {"running": False, "started_at": "", "started_utc": "", "finished_at": "", "results": {}, "scope": ""}
_state_lock = threading.Lock()


PAPER_AFFIL_DAYS = 14
PAPER_AFFIL_MAX = 60
ARXIV_ID = re.compile(r"\b\d{4}\.\d{4,5}\b")


def cfg(key: str):
    v = settings.get(f"feed.{key}")
    return CFG_DEFAULTS.get(key) if v is None else v


# ---------- 存储 ----------

_cols_ok = False


def _ensure_cols() -> None:
    """feed_feedback 后加的点击列（老库迁移）。"""
    global _cols_ok
    if _cols_ok:
        return
    cols = {r["name"] for r in db.rows("PRAGMA table_info(feed_feedback)")}
    if "clicks" not in cols:
        db.execute("ALTER TABLE feed_feedback ADD COLUMN clicks INTEGER DEFAULT 0")
    if "last_click" not in cols:
        db.execute("ALTER TABLE feed_feedback ADD COLUMN last_click TEXT DEFAULT ''")
    if "verdict" not in cols:  # 读完论文写的一句话判断（每日论文习惯，进知识库）
        db.execute("ALTER TABLE feed_feedback ADD COLUMN verdict TEXT DEFAULT ''")
    if "verdict_at" not in cols:
        db.execute("ALTER TABLE feed_feedback ADD COLUMN verdict_at TEXT DEFAULT ''")
    _cols_ok = True


def norm_date(s: str) -> str:
    """各来源日期格式不一（2026-06-10 / ...000Z / +00:00），统一成 ISO UTC 秒级；解析不了原样保留。"""
    d = rk._parse_dt(s or "")
    return _iso(d) if d else (s or "")


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).isoformat(timespec="seconds")

def upsert(items: list[dict]) -> int:
    return _upsert(items)[0]


OFFICIAL_PAPER = re.compile(r"arxiv:\d{4}\.\d{4,5}")


def _title_key(title: str) -> str:
    k = re.sub(r"[^0-9a-z]+", "", (title or "").lower())
    return k if len(k) >= 20 else ""


def _official_papers(items: list[dict]) -> dict[str, str]:
    idx: dict[str, str] = {}
    for r in db.rows("SELECT id, title FROM feed_items WHERE source='arxiv'") + items:
        if OFFICIAL_PAPER.fullmatch(r.get("id") or "") and (k := _title_key(r.get("title") or "")):
            idx.setdefault(k, r["id"])
    return idx


def _to_official(it: dict, idx: dict[str, str]) -> dict:
    if it.get("source") != "arxiv" or OFFICIAL_PAPER.fullmatch(it["id"]) or not (oid := idx.get(_title_key(it["title"]))):
        return it
    return {**it, "id": oid, "url": f"https://arxiv.org/abs/{oid.split(':', 1)[1]}"}


def _fold_provisional(idx: dict[str, str]) -> None:
    for p in db.rows("SELECT * FROM feed_items WHERE source='arxiv'"):
        oid = idx.get(_title_key(p["title"]))
        if OFFICIAL_PAPER.fullmatch(p["id"]) or not oid or not (o := db.row("SELECT * FROM feed_items WHERE id=?", [oid])):
            continue
        pe, oe = _extra(p), _extra(o)
        extra = {**pe, **{k: v for k, v in oe.items() if v not in ("", None, [], {})}}
        if seen := [x for x in (pe.get("first_seen"), oe.get("first_seen")) if x]:
            extra["first_seen"] = min(seen)
        db.execute("UPDATE feed_items SET popularity=?, extra=? WHERE id=?",
                   [max(float(p["popularity"] or 0), float(o["popularity"] or 0)), json.dumps(extra, ensure_ascii=False), oid])
        for t in ("feed_feedback", "feed_picks"):
            db.execute(f"UPDATE OR IGNORE {t} SET item_id=? WHERE item_id=?", [oid, p["id"]])
            db.execute(f"DELETE FROM {t} WHERE item_id=?", [p["id"]])
        db.execute("UPDATE feed_vote_log SET item_id=? WHERE item_id=?", [oid, p["id"]])
        db.execute("DELETE FROM feed_items WHERE id=?", [p["id"]])


def _upsert(items: list[dict]) -> tuple[int, int]:
    """写入/合并：新值非空才覆盖；extra 合并（保留旧条目已有的字段）。同一条（id 相同）再抓到只更新不重复入库。
    AlphaXiv 先给的临时编号（arxiv:2611.harness-cg）按标题并到正式编号那条。返回 (写入条数, 其中新增条数)。"""
    n = new = 0
    ts = db.now()
    papers = any(it.get("source") == "arxiv" for it in items)
    idx = _official_papers(items) if papers else {}
    for it in items:
        if not it.get("id") or not it.get("title"):
            continue
        it = _to_official(it, idx)
        old = db.row("SELECT * FROM feed_items WHERE id=?", [it["id"]])
        it = {**it, "date": norm_date(it.get("date") or "")}
        extra = dict(it.get("extra") or {})
        if old:
            merged = {**_extra(old), **{k: v for k, v in extra.items() if v not in ("", None, [], {})}}
            merged.setdefault("first_seen", rk.FIRST_SEEN_LEGACY)
            if merged.get("search_only") and not extra.get("search_only"):
                merged.pop("search_only")   # 信息源刷新也抓到了，回到正常推荐
            if merged.get("article_title") and not extra.get("article_title"):
                it = {**it, "title": old["title"], "summary": old["summary"]}   # X 长文已补过标题，别被占位文案盖掉
            if (it.get("summary") or "").startswith("链接到") and old["summary"] and not old["summary"].startswith("链接到"):
                it = {**it, "summary": old["summary"]}     # HN 已读到原文简介，别被占位文案盖掉
            db.execute("UPDATE feed_items SET source=?, type=?, title=?, summary=?, url=?, date=?, popularity=?, extra=?, "
                       "fetched_at=? WHERE id=?",
                       [it["source"], it["type"], it["title"], it.get("summary") or old["summary"],
                        it.get("url") or old["url"], it.get("date") or old["date"],
                        max(float(it.get("popularity") or 0), float(old["popularity"] or 0))
                        if it["source"] == old["source"] else float(it.get("popularity") or 0),
                        json.dumps(merged, ensure_ascii=False), ts, it["id"]])
        else:
            extra.setdefault("first_seen", datetime.now(timezone.utc).isoformat(timespec="seconds"))   # 新增标识用；更新时 merged 保留旧值
            db.insert("feed_items", {"id": it["id"], "source": it["source"], "type": it["type"], "title": it["title"],
                                     "summary": it.get("summary") or "", "url": it.get("url") or "",
                                     "date": it.get("date") or "", "popularity": float(it.get("popularity") or 0),
                                     "extra": extra, "fetched_at": ts})
            new += 1
        n += 1
    if papers:
        _fold_provisional(_official_papers([]))
    return n, new


def _extra(r: dict) -> dict:
    try:
        return json.loads(r.get("extra") or "{}") if isinstance(r.get("extra"), str) else (r.get("extra") or {})
    except ValueError:
        return {}


RANK_LOAD_LIMIT = 5000   # 排序只算最近收的这么多条；搜索不受这个限制，库里的都查


def _load_items(limit: int = 0) -> list[dict]:
    rows = db.rows("SELECT * FROM feed_items ORDER BY fetched_at DESC LIMIT ?", [limit or RANK_LOAD_LIMIT])
    for r in rows:
        r["extra"] = _extra(r)
    return rows


def _feedback() -> dict[str, dict]:
    _ensure_cols()
    return {r["item_id"]: {"vote": r["vote"], "saved": r["saved"], "hidden": r["hidden"], "verdict": r.get("verdict") or "",
                           "verdict_at": r.get("verdict_at") or ""}
            for r in db.rows("SELECT * FROM feed_feedback")}


def _examples(items: list[dict], fb: dict[str, dict], deep_urls: set[str] = frozenset()) -> list[dict]:
    """亲和度样本：本平台的赞/收藏/深读（+）与踩/隐藏（-）；早先从 learn_evolve 导入的条目，其 star/good（+）与 bad（-）评分也算。"""
    ex = []
    for it in items:
        f = fb.get(it["id"], {})
        pol = 1 if (f.get("vote", 0) > 0 or f.get("saved")) else (-1 if (f.get("vote", 0) < 0 or f.get("hidden")) else 0)
        if not pol and rk.norm_url(it.get("url") or "") in deep_urls:
            pol = 1
        if not pol:
            pol = {"star": 1, "good": 1, "bad": -1}.get(it["extra"].get("le_rating", ""), 0)
        if pol:
            ex.append({"id": it["id"], "title": it["title"], "summary": it.get("summary", ""), "source": it["source"], "polarity": pol})
    return ex


def _mark_gone(items: list[dict]) -> None:
    """直连 GitHub 来源：最近一次抓取里没再出现、但仍在抓取窗口内的仓库，多半已删除或刷星后掉榜。"""
    gh = [it for it in items if it["source"] == "github" and it["extra"].get("query")]
    if not gh:
        return
    last = max(it["fetched_at"] or "" for it in gh)
    cutoff = (rk._parse_dt(last) or datetime.now(timezone.utc)).timestamp() - 3600
    window = datetime.now(timezone.utc).timestamp() - 13 * 86400   # 抓取窗口 14 天，留 1 天余量：过窗口的只是变旧
    for it in gh:
        d, pub = rk._parse_dt(it["fetched_at"] or ""), rk._parse_dt(it.get("date") or "")
        if d and d.timestamp() < cutoff and pub and pub.timestamp() > window:
            it["extra"]["gone"] = True


def _without_radar(items: list[dict]) -> list[dict]:
    try:
        from . import intel
        ids, urls = intel.feed_covered()
    except Exception as e:  # noqa: BLE001  雷达表还没建 / 板块没加载，不影响信息推荐
        log.debug("radar coverage unavailable: %s", e)
        return items
    urls = {rk.norm_url(u) for u in urls}
    return [x for x in items if x["id"] not in ids and x["norm_url"] not in urls]


# 全量算分要近 1 秒，翻页和切分类只是在结果上筛选：算好的结果留一份，排序用到的数据变了才重算
PICKS_KEEP_DAYS = 7   # 换下来的精选留多久，过了退回普通列表
RANK_MAX_AGE_S = 600   # 分数随时间衰减：放久了也要重算
_rank_snaps: dict[bool, dict] = {}
_rank_lock = threading.Lock()


def _items_version() -> int:
    r = db.row("SELECT group_concat(id || coalesce(fetched_at,'') || coalesce(popularity,'') || coalesce(date,'') || coalesce(url,'') || "
               "coalesce(title,'') || coalesce(summary,'') || coalesce(extra,'') || source || type) v FROM feed_items")
    return hash(r["v"] if r else None)


def _rank_inputs() -> dict:
    return {"half_life_h": float(cfg("half_life_hours")), "interests": list(cfg("interests") or []), "feedback": _feedback(),
            "deep_urls": _deep_urls(), "profile": active_profile(), "priority": list(cfg("x_priority") or [])}


def _compute_rank(inputs: dict, include_hidden: bool, now: datetime) -> list[dict]:
    items = _load_items()
    _mark_gone(items)
    fb = inputs["feedback"]
    out = rk.rank(items, now=now, half_life_h=inputs["half_life_h"], interests=inputs["interests"], feedback=fb,
                  examples=_examples(items, fb, inputs["deep_urls"]), include_hidden=include_hidden,
                  profile=inputs["profile"], priority=inputs["priority"])
    for x in out:
        x["norm_url"] = rk.norm_url(x["url"])
    return out


def _rebuild_rank(include_hidden: bool, version: int, inputs: dict) -> list[dict]:
    out = _compute_rank(inputs, include_hidden, datetime.now(timezone.utc))
    _rank_snaps[include_hidden] = {"version": version, "inputs": inputs, "items": out, "at": time.monotonic()}
    return out


def _warm_rank() -> None:
    """后台把排序算好，下一次打开不用等；已有别的线程在算就不重复。"""
    if not _rank_lock.acquire(blocking=False):
        return
    try:
        _rebuild_rank(False, _items_version(), _rank_inputs())
    except Exception as e:  # noqa: BLE001
        log.warning("feed rank warm failed: %s", e)
    finally:
        _rank_lock.release()


def _warm_rank_bg() -> None:
    threading.Thread(target=_warm_rank, daemon=True, name="feed-rank-warm").start()


def _scored(include_hidden: bool, stale_ok: bool) -> list[dict]:
    """stale_ok：页面请求可以先拿上一份结果（刷新中数据一直在变、或分数放久了），后台再算新的；反馈和设置变了一定重算。"""
    version, inputs = _items_version(), _rank_inputs()
    snap = _rank_snaps.get(include_hidden)
    if snap and snap["inputs"] == inputs:
        same_items, young = snap["version"] == version, time.monotonic() - snap["at"] < RANK_MAX_AGE_S
        if same_items and young:
            return snap["items"]
        if stale_ok and (not same_items and _state["running"] or same_items and not young):
            if not include_hidden:
                _warm_rank_bg()
            return snap["items"]
    with _rank_lock:
        snap = _rank_snaps.get(include_hidden)   # 排队等锁时别的请求可能已经算好
        if snap and snap["inputs"] == inputs and snap["version"] == version and time.monotonic() - snap["at"] < RANK_MAX_AGE_S:
            return snap["items"]
        return _rebuild_rank(include_hidden, version, inputs)


CN_SOURCES = ("zhihu", "bilibili")


_QSEP = re.compile(r"[\s\-_./:：·|,，;；()（）\[\]【】\"'“”‘’!?！？#@+]+")


def query_words(q: str) -> list[str]:
    """连字符、下划线、点、冒号等都当分隔：MiniMax-M4 / MiniMax_M4 / MiniMax M4 是同一个查询。"""
    return [w for w in _QSEP.split(q.lower()) if w]


def matches_query(x: dict, q: str) -> bool:
    """每个词都出现在标题、简介、链接、作者等任一处（不要求连在一起、不分大小写、不管标点），或这条就是用这个词联网搜到的。"""
    ql = " ".join(q.lower().split())
    e = x["extra"]
    if ql in (e.get("web_q") or []):
        return True
    hay = " ".join(_QSEP.split(" ".join(str(v) for v in (
        x["title"], x.get("summary") or "", x.get("url") or "", e.get("gist", ""), e.get("channel", ""), e.get("author", ""),
        rk.SOURCE_LABEL.get(x["source"], x["source"]))).lower()))
    return all(_has_word(hay, w) for w in query_words(q))


def _has_word(hay: str, w: str) -> bool:
    """短的英文数字词（m4、gpt、r1）要整词出现，不然 m4 会命中 Trainium4、Cortex-M42；长词和中文按子串。"""
    if len(w) <= 3 and w.isascii() and w.isalnum():
        return re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", hay) is not None
    return w in hay


def _search_pool(q: str, stale_ok: bool, now: datetime) -> list[dict]:
    """搜索查整张表：排序里被隐藏、判为没干货、并进同一事件、超出加载条数的，都按库里的原样列出来（分数沿用排序结果，没有的记 0）。"""
    words = query_words(q)
    if not words:
        return []
    like = " AND ".join("lower(coalesce(title,'') || ' ' || coalesce(summary,'') || ' ' || coalesce(url,'') || ' ' || coalesce(extra,'')) LIKE ?"
                        for _ in words)
    rows = db.rows(f"SELECT * FROM feed_items WHERE ({like}) OR extra LIKE ?", [f"%{w}%" for w in words] + [f"%{q.lower()}%"])
    scored = {x["id"]: x for x in _scored(True, stale_ok)}
    fb = _feedback() if any(r["id"] not in scored for r in rows) else {}
    out = []
    for r in rows:
        if r["id"] in scored:
            out.append(scored[r["id"]])
            continue
        r["extra"] = _extra(r)
        new, days = rk.seen_age(r, now)
        out.append({**r, "score": 0.0, "pop_norm": 0.0, "why": "", "feedback": fb.get(r["id"], {}), "pinned": False, "priority": False,
                    "release": "", "new": new, "seen_days": days, "also": [], "norm_url": rk.norm_url(r["url"])})
    out.sort(key=lambda x: (-x["score"], x["id"]))
    return out


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def relevance(q: str, text: str) -> float:
    """查询里的实词（去掉 your / first 这类停用词，复数当单数）有几成出现在 text 里；查询全是停用词时按全部词算。"""
    allw = query_words(q)
    words = {_stem(w) for w in allw if w not in rk._STOP} or {_stem(w) for w in allw}
    t = " ".join(_QSEP.split((text or "").lower()))
    return sum(_has_word(t, w) for w in words) / len(words) if words else 0.0


WEB_MIN_RELEVANCE = 0.6   # 联网搜到的只留标题 + 简介命中六成以上实词的：X 热门、HN、网页搜索按单个词就会返回很多不相干的


def ranked(type_: str = "", saved: bool = False, q: str = "", now: datetime | None = None, days: float = 0,
           sort: str = "score", read: str = "", stale_ok: bool = False, events: bool = True, radar: bool = True) -> list[dict]:
    """days: 只要最近 N 天发布的（0 = 不限）；sort: score 综合（默认）/ day 按天（新的天在前，天内按综合） / new 最新 / hot 最热（同源热度百分位）；
    read: unread 只要没读过的 / read 只要读过的（打开过原文、详情、深读结果或手动标过）/ deep 深读完看过的，收藏夹不按这个筛。
    产品雷达已有的内容不重复展示；收藏、搜索、已读里仍能找到。
    只有「全部 + 综合 + 不限时间 + 无筛选」时做类型 / 来源多样化（今日精选就取这个列表的前 5 条）。"""
    search = bool(q) and not saved
    if search:
        out = _search_pool(q, stale_ok, now or datetime.now(timezone.utc))
    else:
        out = _compute_rank(_rank_inputs(), saved, now) if now else _scored(saved, stale_ok)
    now = now or datetime.now(timezone.utc)
    if saved:
        out = [x for x in out if x["feedback"].get("saved")]
    if type_ == "x_article":  # 「X 长文」标签页：自己发的长文 + 引用了长文的推文
        out = [x for x in out if x["extra"].get("x_article")]
    elif type_ == "hn":       # 「HN 精读」标签页：HN 帖子单独一页，带评论区提炼
        out = [x for x in out if x["source"] == "hn"]
    elif type_ == "cn":       # 「国内」标签页：知乎、B 站
        out = [x for x in out if x["source"] in CN_SOURCES]
    elif type_ == "discussion":   # HN 移到「HN 精读」，讨论里只留 Reddit / X / 知乎
        out = [x for x in out if x["type"] == type_ and x["source"] != "hn"]
    elif type_:
        out = [x for x in out if x["type"] == type_]
    if q:
        out = [x for x in out if matches_query(x, q)]
    elif not saved:
        out = [x for x in out if not x["extra"].get("search_only")]
    out = rk.within_days(out, days, now)
    if radar and not (saved or q or read in ("read", "deep")):
        out = _without_radar(out)
    deeps = _deep_latest()
    read_urls = _read_log.urls("feed") | {u for u, d in deeps.items() if d.get("finished_at")}
    out = [{**x, "read": x["norm_url"] in read_urls, "deep": deep_state(deeps[x["norm_url"]]) if x["norm_url"] in deeps else None}
           for x in out]
    if read == "deep" and not saved:
        out = [x for x in out if x["deep"] and x["deep"]["finished"]]
    elif read and not saved:
        out = [x for x in out if x["read"] == (read == "read")]
    out = rk.lead_bursts(out)
    if events and not saved and not search:
        out = cluster.collapse(out)
    if sort in ("new", "hot", "day", "views", "followers"):
        out = rk.sort_items(out, sort, now)
    elif not (type_ or saved or q or days):
        out = rk.diversify(out)
    if q:   # 搜索时标题命中查询词多的在前，同样多的保持原排序
        out = sorted(out, key=lambda x: -relevance(q, x["title"]))
    return out


# ---------- 采集 ----------

def follow_cfg() -> dict:
    return settings.get("feed.follow", {}) or {}


def src_list(lst: str) -> list:
    """某个关注列表的实际内容：默认名单 + 用户加的 − 用户删的。"""
    return follow.effective(list(cfg(lst) or []), follow_cfg(), lst)


def x_accounts_to_fetch() -> list[str]:
    accounts = src_list("x_accounts")
    known = {a.lower() for a in accounts}
    return accounts + [a for a in cfg("x_priority") or [] if a.lower() not in known]


def queries(source: str, stats: dict | None = None, auto: bool = True) -> list[str]:
    """某来源这次搜哪些词：settings 显式写了 <来源>_queries 用它，否则从主题表派生（效果差的排后、按上限截），
    再加上每周提炼的新词（auto，不占上限）。"""
    explicit = settings.get(f"feed.{source}_queries")
    if explicit is not None:
        return list(explicit or [])
    caps = {**topics.CAPS, **(cfg("topic_caps") or {})}
    cap = int(caps.get(source, 6))
    out = topics.queries_for(list(cfg("topics") or []), source, stats, cap=cap)
    if auto and cap > 0:   # 上限 0 的来源（X 按量付费）不加词
        out += prof.recall_terms(active_profile(), source, out, stats, settings.get("feed.topic_dismissed", []) or [])
    return out


# 采集器 → 它会用到搜索词的来源；跑完记查询日志。YouTube / 知乎没 key 时不搜，不记
QUERY_SOURCES = {"hn": "hn", "arxiv_search": "arxiv", "github": "github", "reddit": "reddit", "video": "youtube", "zhihu": "zhihu", "x": "x"}
QUERY_KEYS = {"youtube": "YOUTUBE_API_KEY", "zhihu": "DEEPSEEK_API_KEY"}


def _log_queries(source: str, qs: list[str], errors: list[str]) -> None:
    if (env := QUERY_KEYS.get(source)) and not os.environ.get(env, "").strip():
        return
    for q in qs:
        if any(q.lower() in str(e).lower() for e in errors):   # 这个词这次报错了，不算搜过
            continue
        db.execute("INSERT INTO feed_query_log (source, query, runs, last_run) VALUES (?,?,1,?) "
                   "ON CONFLICT(source, query) DO UPDATE SET runs=runs+1, last_run=excluded.last_run",
                   [source, q.strip().lower(), db.now()])


def query_runs() -> dict[str, dict]:
    return {f"{r['source']}|{r['query']}": r for r in db.rows("SELECT * FROM feed_query_log")}


def term_stats() -> dict[str, dict]:
    _ensure_cols()
    fb = {r["item_id"]: r for r in db.rows("SELECT * FROM feed_feedback")}
    return topics.term_stats(_load_items(), fb, _deep_urls(), query_runs(), low_value=rk.low_value, norm_url=rk.norm_url)


def _collectors(stats: dict | None = None) -> dict:
    fc = settings.get("feed", {}) or {}
    q = lambda s: queries(s, stats)   # noqa: E731
    return {
        "hn": lambda: src.fetch_hn(q("hn"), known_ids=_enriched_hn()),
        "hf": lambda: src.fetch_hf_papers(),
        "alphaxiv": lambda: src.fetch_alphaxiv(),
        "arxiv_search": lambda: src.fetch_arxiv_search(q("arxiv")),
        "github": lambda: src.fetch_github_all(q("github"), min_stars=int(cfg("github_min_stars")),
                                               trending_languages=list(cfg("github_trending_languages")),
                                               watch_orgs=src_list("github_watch_orgs"),
                                               watch_min_stars=int(cfg("github_watch_min_stars"))),
        "rss": lambda: src.fetch_rss(src_list("rss")),
        "sites": lambda: src.fetch_sites(src_list("sites"), known_urls=_known_urls("blog")),
        "podcast": lambda: src.fetch_rss(src_list("podcasts"), per_feed=5, source="podcast", typ="podcast"),
        "xiaoyuzhou": lambda: src.fetch_xiaoyuzhou(src_list("xiaoyuzhou"),
                                                   rsshub_bases=list(fc.get("rsshub_bases") or []) or None),
        "reddit": lambda: src.fetch_reddit(src_list("reddit"), q("reddit")),
        "video": lambda: src.fetch_videos(src_list("youtube_channels"), q("youtube"),
                                          bilibili=src_list("bilibili"), days=int(cfg("video_days")),
                                          rsshub_bases=list(fc.get("rsshub_bases") or []) or None,
                                          langs=tuple(cfg("video_langs") or ()),
                                          trending=tuple(cfg("youtube_trending") or ()),
                                          region=str(cfg("youtube_region") or "US"),
                                          bili_boards=tuple(cfg("bilibili_ranking") or ())),
        "zhihu": lambda: src.fetch_zhihu(src_list("zhihu_columns"), hot=bool(cfg("zhihu_hot")),
                                         queries=q("zhihu"),
                                         days=int(cfg("zhihu_days")),
                                         rsshub_bases=list(fc.get("rsshub_bases") or []) or None),
        "x": lambda: _fetch_x(q("x")),
        "producthunt": lambda: src.fetch_producthunt(days=int(cfg("producthunt_days"))),
        "yc": lambda: src.fetch_yc_launches(days=int(cfg("yc_days"))),
        "trustmrr": lambda: src.fetch_trustmrr(days=int(cfg("trustmrr_days")), known=_known_extra("trustmrr")),
        "analysis": lambda: src.fetch_rss([_url_of(v) for v in src_list("product_rss")], per_feed=10,
                                          source="analysis", typ="product"),
    }


def _url_of(v) -> str:
    return v.get("url", "") if isinstance(v, dict) else str(v)


def _enriched_hn() -> set[str]:
    """已经有原文简介的 HN 条目（summary 不再是「链接到 …」占位），刷新时不再读原文页。"""
    return {r["id"] for r in db.rows("SELECT id FROM feed_items WHERE source='hn' AND summary NOT LIKE '链接到%'")}


def _fetch_x(queries: list[str]) -> tuple[list[dict], list[str]]:
    """信息推荐的 X 来源；长文标题优先用长文库已有的，自己发的长文登记进长文库，由它统一取全文和打分。"""
    items, errors = src.fetch_x(x_accounts_to_fetch(), queries,
                                days=int(cfg("x_days")), min_likes=int(cfg("x_min_likes")),
                                per_account=int(cfg("x_per_account")), known_articles=_known_articles(),
                                heads=_xart.heads())
    _xart.register(items)
    return items, errors


def _known_articles() -> set[str]:
    """已补过标题的 X 长文（标题不再是占位文案），刷新时不再调 twitterapi.io。"""
    return {r["id"] for r in db.rows("SELECT id FROM feed_items WHERE source='twitter' AND extra LIKE '%article_title%'")}


def _known_extra(source: str) -> dict[str, dict]:
    return {r["id"]: _extra(r) for r in db.rows("SELECT id, extra FROM feed_items WHERE source=?", [source])}


def _known_urls(source: str) -> set[str]:
    return {r["url"] for r in db.rows("SELECT url FROM feed_items WHERE source=?", [source])}


def refresh_sync(only: list[str] | None = None, gists: bool | None = None) -> dict:
    """跑一遍采集；每个来源独立 fail-soft。返回 {source: {count, new, errors}}。
    gists：是否补中文一句话，默认只在全量刷新时补（分类页手动刷新也补，新抓的要能看懂）。"""
    try:
        stats = term_stats()
    except Exception as e:  # noqa: BLE001  统计坏了也照常刷新，只是不按效果排词
        log.warning("feed term stats failed: %s", e)
        stats = {}
    cols = _collectors(stats)
    names = [n for n in (only or cfg("sources")) if n in cols]
    results: dict = {}

    def run(name):
        try:
            got = cols[name]()
            items, errs = got if isinstance(got, tuple) else (got, [])
            if s := QUERY_SOURCES.get(name):
                _log_queries(s, queries(s, stats), errs)
            n, new = _upsert(items)
            return name, {"count": n, "new": new, "errors": errs}
        except Exception as e:  # noqa: BLE001
            log.warning("feed source %s failed: %s", name, e)
            return name, {"count": 0, "errors": [f"{type(e).__name__}: {str(e)[:200]}"]}

    with ThreadPoolExecutor(max_workers=4) as ex:
        for name, res in ex.map(run, names):
            results[name] = res
    if {"hf", "alphaxiv"} & set(names):
        results["paper_affil"] = run_paper_affil()
    if "hn" in names and cfg("hn_digest_enabled"):   # 刷了 HN 就补评论区提炼（只做新的 / 评论明显变多的）
        results["hn_digest"] = run_hn_digest()
    if cfg("judge_enabled"):    # 判断决定过滤和置顶，刷了哪个来源都跑；只问新的或内容变了的，量很小
        results["judge"] = run_judge()
    if (not only if gists is None else gists) and cfg("gist_enabled"):       # 只刷部分来源时不跑，避免每次小刷新都调模型
        results["gist"] = run_gists()
        results["events"] = run_events()
        results["product_analysis"] = run_product_analysis()
    return results


def run_paper_affil(now: datetime | None = None) -> dict:
    """给最近的论文补作者单位，写回 extra.affil；AlphaXiv 自带机构的不用读。一篇只读一次，每次最多 PAPER_AFFIL_MAX 篇、新的优先。"""
    now = now or datetime.now(timezone.utc)
    todo: dict[str, list[str]] = {}
    papers = [x for x in _load_items() if x["type"] == "paper" and not x["extra"].get("affil_checked")
              and not (x["source"] == "arxiv" and x["extra"].get("orgs"))]
    for it in sorted(rk.within_days(papers, PAPER_AFFIL_DAYS, now), key=lambda x: x["date"], reverse=True):
        if m := ARXIV_ID.search(it["url"] + " " + str(it["extra"].get("arxiv_url") or "")):
            todo.setdefault(m[0], []).append(it["id"])
    pids = list(todo)[:PAPER_AFFIL_MAX]
    got, errors = src.fetch_paper_authors(pids)
    for pid, text in got.items():
        for item_id in todo[pid]:
            _patch_extra(item_id, {"affil": text, "affil_checked": True})
    return {"count": len(got), "errors": errors}


def run_judge(now: datetime | None = None) -> dict:
    """给最近的 Trending 仓库（是否 AI）、官方内容（是否重要）、Reddit / 视频搜索结果（有没有干货）补 Jev 判断，写回 extra。没判过的排序时走关键词规则。"""
    now = now or datetime.now(timezone.utc)
    todo = []
    items = _load_items()
    radar = oss_labels(items)
    for it in items:
        ex = it["extra"]
        if ex.get("judge_src") == judge.judge_key(it):
            continue
        d = rk.item_time(it, now)
        if not d or (now - d).total_seconds() > rk.PIN_DAYS * 86400:
            continue
        if rk.trending_only(it):
            if lab := radar.get(ex.get("repo") or ""):
                # 开源雷达库里有：用它的 AI 关系（看过 README 和功能标签），省一次 Jev
                _patch_extra(it["id"], {"judge_ai": 0.0 if lab["ai"] == "none" else 1.0, "judge_by": "oss",
                                        "judge_src": judge.judge_key(it)})
                continue
            todo.append((it, "ai", ""))
        elif org := rk.official_org(it):
            todo.append((it, "important", org))
        elif rk.needs_value(it):
            todo.append((it, "value", ""))
    if not todo:
        return {"count": 0, "errors": []}
    got, errors = judge.judge(todo)
    for it, _, _ in todo:
        if it["id"] in got:
            row = db.row("SELECT extra FROM feed_items WHERE id=?", [it["id"]])
            ex = {**_extra(row or {}), **got[it["id"]], "judge_src": judge.judge_key(it)}
            db.execute("UPDATE feed_items SET extra=? WHERE id=?", [json.dumps(ex, ensure_ascii=False), it["id"]])
    return {"count": len(got), "errors": errors}


def oss_labels(items: list[dict]) -> dict[str, dict]:
    """GitHub 条目在开源雷达库里的标签（owner/repo → {ai, s, d, t}）；顺手把领域和功能标签写进 extra.oss，卡片上可跳「同类项目」。"""
    names = [it["extra"].get("repo") for it in items if it.get("source") == "github" and (it.get("extra") or {}).get("repo")]
    if not names:
        return {}
    try:
        from . import intel
        got = intel.labels_for(names)
    except Exception as e:  # noqa: BLE001  雷达表还没建 / 板块没加载，不影响信息推荐
        log.debug("oss labels unavailable: %s", e)
        return {}
    for it in items:
        lab = got.get((it.get("extra") or {}).get("repo") or "")
        if lab and (it["extra"].get("oss") or {}).get("src") != lab["label_src"]:
            _patch_extra(it["id"], {"oss": {"d": lab["d"], "t": lab["t"][:6], "src": lab["label_src"]}})
    return got


def _patch_extra(item_id: str, patch: dict) -> None:
    row = db.row("SELECT extra FROM feed_items WHERE id=?", [item_id])
    ex = {**_extra(row or {}), **patch}
    db.execute("UPDATE feed_items SET extra=? WHERE id=?", [json.dumps(ex, ensure_ascii=False), item_id])


def _local(prompt: str, system: str = "", model: str = "") -> dict:
    r = agent.run_once(prompt, module="feed", system=system, model=model, readonly=True, fallback=False)
    if not (r.get("text") or "").strip():
        raise RuntimeError((r.get("log") or "本机模型没有返回内容")[-200:])
    return r


def run_gists() -> dict:
    """给缺中文一句话（或标题 / 简介变了）的条目生成，写回 extra.gist：先排序前列，再往后补到 gist_max 条。"""
    try:
        # 每个标签页的前列都要有：分类之外还有「X 长文」页
        tabs = {t: ranked(type_=t, events=False) for t in [*TYPES, "x_article", "hn"]}
        todo = gist.pick(ranked(events=False), tabs, int(cfg("gist_top")), int(cfg("gist_per_type")), limit=int(cfg("gist_max")))
        radar = oss_labels(todo)
        for it in [x for x in todo if (x["extra"].get("repo") or "") in radar]:
            # 开源雷达已有中文一句话：直接用，不再单独生成
            _patch_extra(it["id"], {"gist": radar[it["extra"]["repo"]]["s"], "gist_src": gist.gist_key(it)})
        todo = [x for x in todo if (x["extra"].get("repo") or "") not in radar]
        if not todo:
            return {"count": 0, "errors": []}
        got, errors = gist.generate(todo, run=_local, model=str(cfg("local_model")))
        for it in todo:
            if it["id"] in got:
                row = db.row("SELECT extra FROM feed_items WHERE id=?", [it["id"]])
                ex = {**_extra(row or {}), "gist": got[it["id"]], "gist_src": gist.gist_key(it)}
                db.execute("UPDATE feed_items SET extra=? WHERE id=?", [json.dumps(ex, ensure_ascii=False), it["id"]])
        return {"count": len(got), "errors": errors}
    except Exception as e:  # noqa: BLE001
        log.warning("feed gist failed: %s", e)
        return {"count": 0, "errors": [f"{type(e).__name__}: {str(e)[:200]}"]}


def run_events() -> dict:
    """把 X 上说同一件事的推文归成事件（本机 light 档），写回 extra.event / event_title；列表里每个事件只出一条，见 _feed_cluster.collapse。"""
    try:
        xs = [x for x in ranked(type_="discussion", stale_ok=True, events=False) if x["source"] == "twitter"][:cluster.BATCH_MAX]
        groups = cluster.group(xs, run=_local, model=str(cfg("local_model")))
        member = {i: g for g in groups for i in g["ids"]}
        for x in xs:
            g = member.get(x["id"])
            old = x["extra"].get("event")
            if g:
                _patch_extra(x["id"], {"event": g["key"], "event_title": g["title"]})
            elif old:
                _patch_extra(x["id"], {"event": "", "event_title": ""})
        return {"count": len(member), "events": len(groups), "errors": []}
    except Exception as e:  # noqa: BLE001
        log.warning("feed events failed: %s", e)
        return {"count": 0, "errors": [f"{type(e).__name__}: {str(e)[:200]}"]}


def _save_hn_digest(item_id: str, d: dict, comments: int) -> None:
    row = db.row("SELECT extra FROM feed_items WHERE id=?", [item_id])
    ex = {**_extra(row or {}), "hn": d, "hn_src": comments, "hn_at": db.now()}
    db.execute("UPDATE feed_items SET extra=? WHERE id=?", [json.dumps(ex, ensure_ascii=False), item_id])


def run_hn_digest(ids: list[str] | None = None) -> dict:
    """HN 评论区提炼，写回 extra.hn。ids 指定时只做这几帖（不看评论数门槛，手动「重新提炼」用）。"""
    try:
        items = [it for it in _load_items() if it["source"] == "hn"]
        if ids:
            todo = [it for it in items if it["id"] in set(ids)]
        else:
            todo = hnd.pick(items, int(cfg("hn_digest_top")), int(cfg("hn_digest_min_comments")))
        reused = 0
        for it in list(todo):
            hit = hnd.cache_get(hnd.oid_of(it), hnd.comments_of(it))
            if hit:
                _save_hn_digest(it["id"], hit, hnd.comments_of(it))
                todo.remove(it)
                reused += 1
        if not todo:
            return {"count": reused, "errors": []}
        got, errors = hnd.generate(todo, model=str(cfg("gist_model")))
        for it in todo:
            if it["id"] in got:
                _save_hn_digest(it["id"], got[it["id"]], hnd.comments_of(it))
        return {"count": len(got) + reused, "errors": errors}
    except Exception as e:  # noqa: BLE001
        log.warning("feed hn digest failed: %s", e)
        return {"count": 0, "errors": [f"{type(e).__name__}: {str(e)[:200]}"]}


def run_product_analysis() -> dict:
    """给「产品」分类前列生成产品分析，写回 extra.pa。"""
    try:
        todo = pa.pick(ranked(type_="product"), int(cfg("product_analysis_top")))
        if not todo:
            return {"count": 0, "errors": []}
        got, errors = pa.generate(todo, model=str(cfg("gist_model")))
        for it in todo:
            if it["id"] in got:
                row = db.row("SELECT extra FROM feed_items WHERE id=?", [it["id"]])
                ex = {**_extra(row or {}), "pa": got[it["id"]], "pa_src": pa.pa_key(it)}
                db.execute("UPDATE feed_items SET extra=? WHERE id=?", [json.dumps(ex, ensure_ascii=False), it["id"]])
        return {"count": len(got), "errors": errors}
    except Exception as e:  # noqa: BLE001
        log.warning("feed product analysis failed: %s", e)
        return {"count": 0, "errors": [f"{type(e).__name__}: {str(e)[:200]}"]}


def _bg(only, gists=None):
    try:
        res = refresh_sync(only, gists)
    except Exception as e:  # noqa: BLE001
        res = {"_": {"count": 0, "errors": [str(e)]}}
    _warm_rank()   # 算好再报「刷新完成」，页面一重载就是新结果
    with _state_lock:
        _state.update(running=False, finished_at=db.now(), results=res)
    alert_failures(res)
    if only is None or {"hf", "alphaxiv"} & set(only):
        paper_ingest()


STEP_LABEL = {"_": "整轮刷新", "gist": "中文一句话", "judge": "判断", "events": "事件归并", "hn_digest": "HN 评论提炼",
              "paper_affil": "论文单位", "product_analysis": "产品分析"}


def alert_failures(res: dict) -> int | None:
    """一个来源 / 步骤这轮一条没拿到又报了错才算失败；拿到了部分（比如个别搜索词超时）不提醒。"""
    return notify.failures("feed", "信息推荐抓取 / 解析", {
        k: "；".join(map(str, v.get("errors") or [])) if not v.get("count") else ""
        for k, v in res.items() if isinstance(v, dict)}, link="#feed", names={**rk.SOURCE_LABEL, **STEP_LABEL})


def paper_ingest() -> dict | None:
    """刷新后把最近的 HF 每日论文 / AlphaXiv 论文送进论文脉络库（记热门、过门槛、标注）；settings paper.feed_ingest 关掉就跳过。"""
    from . import _paper_add, _paper_maintain
    if not settings.get("paper.feed_ingest", True):
        return None
    try:
        st = _paper_maintain.record("feed", lambda step: _paper_add.ingest_feed())
        log.info("论文库每日热门入库：%s", st)
        return st
    except Exception as e:  # noqa: BLE001  论文库出错不影响信息推荐
        log.warning("论文库每日热门入库失败：%s", e)
        return None


class HnDigestIn(BaseModel):
    id: str


@router.post("/hn/digest")
def hn_digest(body: HnDigestIn):
    """手动（重新）提炼一帖 HN 评论区，同步返回提炼结果。"""
    if not (body.id.startswith("hn:") and db.row("SELECT id FROM feed_items WHERE id=?", [body.id])):
        raise HTTPException(404, "HN 条目不存在")
    res = run_hn_digest([body.id])
    row = db.row("SELECT extra FROM feed_items WHERE id=?", [body.id])
    d = _extra(row or {}).get("hn")
    if not d:
        raise HTTPException(502, "；".join(res["errors"]) or "提炼失败")
    return {"id": body.id, "hn": d}


@router.get("/hn/library")
def hn_library(q: str = "", days: float = 0):
    """经验库：已提炼的 HN 帖子跨帖累计（技术与产品口碑、被反复推荐的链接、经验卡片）。days：只看最近 N 天发布的帖子。"""
    fb = _feedback()
    items = [it for it in _load_items() if it["source"] == "hn" and it["extra"].get("hn") and not fb.get(it["id"], {}).get("hidden")]
    items = rk.within_days(items, days, datetime.now(timezone.utc))
    total = (db.row("SELECT count(*) n FROM feed_items WHERE source='hn'") or {}).get("n", 0)
    return {**hnd.library(items, q), "total": total}


class WebSearchIn(BaseModel):
    q: str


@router.post("/search_web")
def search_web(body: WebSearchIn):
    """本地没排上来的：现搜 YouTube / X / 网页（DeepSeek）/ HN，入库并记下搜索词，之后同一个词在本地筛选里也能找到。
    只靠联网搜到的条目标 search_only，不进日常推荐和精选；信息源刷新也抓到了就去掉标记。"""
    q = " ".join(body.q.split())
    if not q:
        raise HTTPException(400, "q 不能为空")
    found, errors = src.search_web(q)
    ql = q.lower()
    items = []
    found = {k: [x for x in xs if relevance(q, f"{x['title']} {x['summary']}") >= WEB_MIN_RELEVANCE] for k, xs in found.items()}
    for it in (x for xs in found.values() for x in xs):
        old = db.row("SELECT extra FROM feed_items WHERE id=?", [it["id"]])
        oe = _extra(old) if old else {}
        extra = {**it["extra"], "web_q": list(dict.fromkeys([*(oe.get("web_q") or []), ql]))}
        if not old or oe.get("search_only"):
            extra["search_only"] = True
        items.append({**it, "extra": extra})
    _, new = _upsert(items)
    return {"q": q, "counts": {k: len(v) for k, v in found.items()}, "new": new, "errors": errors}


class RefreshIn(BaseModel):
    sources: list[str] = []      # 空 = 全部
    type: str = ""               # 只刷这个分类的来源（TYPE_SOURCES），和 sources 二选一
    wait: bool = False           # true = 同步等结果（CLI / Agent 用）


@router.post("/gist")
def gist_now():
    """手动补一次中文一句话（不抓取），同步返回 {count, errors}。"""
    return run_gists()


@router.post("/refresh")
def refresh(body: RefreshIn | None = None):
    body = body or RefreshIn()
    if body.type and body.type not in TYPE_SOURCES:
        raise HTTPException(400, f"未知分类：{body.type}")
    only = TYPE_SOURCES[body.type] if body.type else (body.sources or None)
    gists = True if body.type else None
    if body.wait:
        res = refresh_sync(only, gists)
        with _state_lock:
            _state.update(finished_at=db.now(), results=res, scope=body.type)
        return status()
    start_refresh(only, gists, scope=body.type)
    return status()


def start_refresh(only=None, gists=None, scope: str = "") -> bool:
    """后台刷新；已有刷新在跑时不重复起（返回 False）。scope 记下这次刷的是哪个分类，页面据此显示。"""
    with _state_lock:
        if _state["running"]:
            return False
        _state.update(running=True, started_at=db.now(), results={}, scope=scope,
                      started_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))   # 和 first_seen 同口径，列表置顶本次新增用
    threading.Thread(target=_bg, args=(only, gists), daemon=True).start()
    return True


# ---------- 关注源 ----------

def follow_groups() -> list[dict]:
    fc = follow_cfg()
    names = fc.get("names") or {}
    added = {lst: {follow.entry_key(lst, v) for v in vs} for lst, vs in (fc.get("add") or {}).items()}
    out = []
    for gid, g in follow.GROUPS.items():
        items = [{"list": lst, "key": follow.entry_key(lst, v), "label": follow.label(lst, v, names),
                  "custom": follow.entry_key(lst, v) in added.get(lst, set()),
                  "url": v.get("url") if isinstance(v, dict) else (v if lst in follow.URL_LISTS else "")}
                 for lst in g["lists"] for v in src_list(lst)]
        out.append({"id": gid, "label": g["label"], "hint": g["hint"], "items": items})
    return out


class PeopleRefreshIn(BaseModel):
    channels: list[str] = []


@router.get("/people")
def people_view(days: int = 1, person: str = "", batch: int = 0):
    return people_mod.view(days=days, person=person, batch=batch)


class PeopleSeenIn(BaseModel):
    batches: list[int]


@router.post("/people/seen")
def people_seen(body: PeopleSeenIn):
    people_mod.mark_seen(body.batches)
    return {"ok": True}


@router.get("/people/status")
def people_status():
    return people_mod.status()


@router.post("/people/refresh")
def people_refresh(body: PeopleRefreshIn):
    people_mod._init()
    chans = body.channels or people_mod.manual_channels()
    started = bool(chans) and people_mod.start(chans)
    return {"started": started, **people_mod.status()}


@router.get("/people/methods")
def people_methods():
    return methods_mod.view()


@router.post("/people/methods/run")
def people_methods_run():
    return methods_mod.start()


class MethodRateIn(BaseModel):
    key: str
    stars: int


@router.post("/people/methods/rate")
def people_methods_rate(body: MethodRateIn):
    if not 0 <= body.stars <= 5:
        raise HTTPException(400, "星级只能是 0–5")
    if not methods_mod.rate(body.key, body.stars):
        raise HTTPException(404, "没有这张卡")
    return {"ok": True}


class MethodLinkIn(BaseModel):
    url: str
    person: str


@router.post("/people/methods/links")
def people_methods_link(body: MethodLinkIn):
    if not re.match(r"https?://", body.url.strip()) or body.person not in people_mod.by_id():
        raise HTTPException(400, "链接要以 http 开头，人物要在名单里")
    return {"links": methods_mod.add_link(body.url.strip(), body.person)}


class FollowIn(BaseModel):
    group: str
    value: str


class UnfollowIn(BaseModel):
    list: str
    key: str


def _save_follow(fc: dict) -> None:
    settings.save({"feed": {"follow": fc}})


@router.get("/sources")
def sources():
    return {"groups": follow_groups()}


@router.post("/sources")
def add_source(body: FollowIn):
    """加关注源：解析输入（可能联网验证）→ 记进 feed.follow → 后台只刷这个来源。"""
    if body.group not in follow.GROUPS:
        raise HTTPException(400, f"未知类别：{body.group}")
    try:
        lst, entry, name = follow.resolve(body.group, body.value)
    except follow.FollowError as e:
        raise HTTPException(400, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(400, f"网络错误：{type(e).__name__}") from e
    key = follow.entry_key(lst, entry)
    exists = key in {follow.entry_key(lst, v) for v in src_list(lst)}
    fc = follow_cfg()
    rm = [k for k in (fc.get("remove") or {}).get(lst) or [] if k != key]
    patch: dict = {"remove": {lst: rm}, "names": {key: name}}
    if not exists and key not in {follow.entry_key(lst, v) for v in cfg(lst) or []}:
        patch["add"] = {lst: [*((fc.get("add") or {}).get(lst) or []), entry]}
    _save_follow(patch)
    started = start_refresh([follow.LIST_COLLECTOR[lst]], gists=True, scope=f"source:{lst}") if not exists else False
    return {"ok": True, "exists": exists, "list": lst, "key": key, "label": name, "refreshing": started,
            "groups": follow_groups()}


@router.post("/sources/remove")
def remove_source(body: UnfollowIn):
    """取消关注：自己加的直接删；默认名单里的记进 remove。已经抓到的条目留着，随时间自然沉下去。"""
    fc = follow_cfg()
    add = (fc.get("add") or {}).get(body.list) or []
    patch: dict = {}
    if any(follow.entry_key(body.list, v) == body.key for v in add):
        patch["add"] = {body.list: [v for v in add if follow.entry_key(body.list, v) != body.key]}
    if body.key in {follow.entry_key(body.list, v) for v in cfg(body.list) or []}:
        patch["remove"] = {body.list: sorted({*((fc.get("remove") or {}).get(body.list) or []), body.key})}
    if not patch:
        raise HTTPException(404, "没有这个关注源")
    _save_follow(patch)
    return {"ok": True, "groups": follow_groups()}


@router.get("/status")
def status():
    with _state_lock:
        st = json.loads(json.dumps(_state))
    st["total"] = (db.row("SELECT count(*) n FROM feed_items") or {}).get("n", 0)
    st["by_source"] = {r["source"]: r["n"] for r in db.rows("SELECT source, count(*) n FROM feed_items GROUP BY source")}
    st["last_fetched"] = (db.row("SELECT max(fetched_at) t FROM feed_items") or {}).get("t") or ""
    st["sources"] = source_health()
    st["auto_refresh_hours"] = cfg("auto_refresh_hours")
    st["feedback"] = feedback_stats()
    return st


def source_health() -> dict:
    """各来源：条数、最新发布日期、最近抓取时间、是否停更（最新条目早于 stale_source_days 天）。"""
    now = datetime.now(timezone.utc)
    out = {}
    for r in db.rows("SELECT source, count(*) n, max(date) latest, max(fetched_at) fetched FROM feed_items GROUP BY source"):
        d = rk._parse_dt(r["latest"] or "")
        age = (now - d).days if d else None
        out[r["source"]] = {"count": r["n"], "latest": r["latest"] or "", "fetched": r["fetched"] or "",
                            "latest_age_days": age, "stale": age is None or age > int(cfg("stale_source_days"))}
    return out


# ---------- 列表与反馈 ----------

def _public(x: dict) -> dict:
    return {k: x[k] for k in ("id", "source", "type", "title", "url", "date", "popularity", "score",
                              "why", "feedback", "also", "read", "deep")} | {k: x.get(k) for k in ("new", "seen_days", "day", "event")} | {"summary": rk.display_summary(x["title"], x["summary"]),
                                                              "gist": (x.get("extra") or {}).get("gist", ""),
                                                              "extra": x.get("extra", {}),
                                                              "source_label": rk.SOURCE_LABEL.get(x["source"], x["source"])}


@router.get("/items")
def items(type: str = "", saved: bool = False, q: str = "", limit: int = 60, offset: int = 0, days: float = 0,
          sort: str = "day", since: str = "", read: str = ""):
    """since：刷新开始时间（status.started_utc），这之后第一次收进来的条目排到最前（刷完让人一眼看到新增）。"""
    if sort not in ("day", "score", "new", "hot", "views", "followers"):
        raise HTTPException(400, "sort 只能是 day / score / new / hot / views / followers")
    if read not in ("", "unread", "read", "deep"):
        raise HTTPException(400, "read 只能是 unread / read / deep")
    out = ranked(type, saved, q, days=days, sort=sort, read=read, stale_ok=True)
    if t0 := rk._parse_dt(since):
        fresh = lambda x: (rk._parse_dt((x.get("extra") or {}).get("first_seen") or "") or datetime.min.replace(tzinfo=timezone.utc)) >= t0
        out = [x for x in out if fresh(x)] + [x for x in out if not fresh(x)]
    return {"total": len(out), "items": [_public(x) for x in out[offset: offset + limit]]}


def _still_open(x: dict) -> bool:
    """换下来的精选还算没处理：没发起过深读（失败的要能重试）、没踩过；打开过和隐藏的不在未读列表里。"""
    return (not x["deep"] or x["deep"]["status"] == "failed") and x["feedback"].get("vote", 0) >= 0


MUST_HOURS = 48   # 重要事件只看最近这么久的
MUST_N = 3        # 精选里重要事件最多占几条：S 级在前，再按时间新的在前
PICKS_TOTAL = rk.PICKS_N   # 精选一共几条（5）：重要事件在前，个性化推荐补足
MUST_TYPES = ("model", "launch")   # 雷达事件里只有模型发布、产品上线算重要信息；定价、打包、收入、融资留在雷达看


def _radar_events(now: datetime) -> list[dict]:
    cutoff = (now.astimezone() - timedelta(hours=MUST_HOURS)).replace(tzinfo=None).isoformat(timespec="seconds")
    try:
        return db.rows("SELECT e.id, e.level, e.title, e.summary, e.sources, e.date, e.created_at, c.name AS company FROM intel_event e "
                       "JOIN intel_company c ON c.id=e.company_id WHERE e.merged_into IS NULL AND e.level IN ('S','A') AND e.created_at>=? "
                       f"AND e.type IN ({','.join('?' * len(MUST_TYPES))}) ORDER BY e.created_at DESC", [cutoff, *MUST_TYPES])
    except Exception as e:  # noqa: BLE001  雷达表还没建，不影响信息推荐
        log.debug("radar events unavailable: %s", e)
        return []


def _bigrams(title: str) -> set[str]:
    t = rk.norm_title(title)
    return {t[i:i + 2] for i in range(len(t) - 1)}


def must_see(items: list[dict], now: datetime) -> list[dict]:
    """精选里的重要事件：近 MUST_HOURS 小时产品雷达 S/A 级的模型发布和产品上线（一件事一张卡：信息流抓到了就用分最高的那条，没抓到用雷达事件卡）、
    官方重要发布、多来源大事件。不和个性化分数比，看过（打开原文 / 雷达里看过 / 标读完）、踩过的移出。
    items：带 read 标记、没隐藏的全部条目（含雷达已收录的）。"""
    by_url: dict[str, dict] = {}
    for x in items:
        if x["norm_url"] and (x["norm_url"] not in by_url or x["score"] > by_url[x["norm_url"]]["score"]):
            by_url[x["norm_url"]] = x
    read_events = _read_log.refs("intel_event")
    taken: set[str] = set()
    events = []
    seen_titles: list[tuple[str, set[str]]] = []
    for e in _radar_events(now):
        if str(e["id"]) in read_events:
            continue
        grams = _bigrams(e["title"])
        if any(c == e["company"] and len(g & grams) >= 0.6 * min(len(g), len(grams)) for c, g in seen_titles):
            continue   # 雷达里同一件事登记了两次（如 Google / DeepMind 各一条）
        seen_titles.append((e["company"], grams))
        srcs = [s for s in (json.loads(e["sources"] or "[]") or []) if isinstance(s, dict)]
        reps = [by_url[u] for u in {rk.norm_url(s.get("url") or "") for s in srcs} if u in by_url]
        radar = {"id": e["id"], "level": e["level"], "title": e["title"], "company": e["company"]}
        tag = f"雷达 {e['level']} 级 · {e['company']}"
        if reps:
            rep = max(reps, key=lambda x: x["score"])
            if rep["id"] in taken or rep["read"] or any(r["read"] or r["feedback"].get("vote", 0) < 0 for r in reps):
                continue
            taken.add(rep["id"])
            events.append((e["level"], e["created_at"], {**rep, "why": tag + " · " + rep["why"], "radar": radar}))
        else:
            events.append((e["level"], e["created_at"], {
                "id": f"intel:event:{e['id']}", "source": "intel", "type": "event", "title": e["title"], "summary": e["summary"] or "",
                "url": f"#intel/e/{e['id']}", "date": e["date"] or e["created_at"], "popularity": 0, "score": 0.0, "why": tag,
                "feedback": {}, "also": [s.get("label") or "" for s in srcs][:4], "read": False, "deep": None, "extra": {}, "radar": radar}))
    events.sort(key=lambda t: t[1], reverse=True)
    events = [t for t in events if t[0] == "S"] + [t for t in events if t[0] != "S"]
    out = [t[2] for t in events]
    cutoff = now - timedelta(hours=MUST_HOURS)
    extra = []
    for x in items:
        if x["id"] in taken or x["read"] or x["feedback"].get("vote", 0) < 0:
            continue
        big = (x.get("why") or "").startswith("大事件")
        if not (x.get("pinned") or big):
            continue
        d = rk.item_time(x, now)
        if not d or d < cutoff:
            continue
        taken.add(x["id"])
        extra.append((d, x if big else {**x, "why": "重要更新 · " + x["why"].replace(" · 重要更新", "")}))
    out += [x for _, x in sorted(extra, key=lambda t: t[0], reverse=True)]
    return out[:MUST_N]


def _public_must(x: dict) -> dict:
    if x["source"] == "intel":
        return {**{k: x[k] for k in ("id", "source", "type", "title", "url", "date", "popularity", "score", "why", "feedback", "also",
                                     "read", "deep", "summary", "extra", "radar")}, "gist": "", "source_label": "产品雷达", "must": True}
    return {**_public(x), "radar": x.get("radar"), "must": True}


@router.get("/picks")
def picks():
    """页面顶部：top 今日精选（前面最多 MUST_N 条重要事件，带 radar / 重要更新标记，不和个性化分数比；其余个性化推荐补到 PICKS_TOTAL 条，
    个性化的那几条打开页面时记下来）、waiting 深读完还没开始读、reading 读了一部分没读完、earlier 被换下但还没处理的精选。"""
    all_items = ranked(stale_ok=True)
    done = [x for x in all_items if x["deep"] and x["deep"]["status"] == "done"]
    waiting = sorted((x for x in done if not x["deep"]["finished"] and not x["deep"]["reading"]), key=lambda x: -x["deep"]["id"])
    reading = sorted((x for x in done if x["deep"]["reading"]), key=lambda x: -x["deep"]["id"])
    waiting_ids = {x["id"] for x in waiting + reading}
    now = datetime.now(timezone.utc)
    pool = [x for x in ranked(q="", stale_ok=True, events=False, radar=False) if x["id"] not in waiting_ids]
    must = must_see(pool, now)
    must_ids = {x["id"] for x in must}
    rest = [x for x in ranked(read="unread", stale_ok=True) if x["id"] not in waiting_ids and x["id"] not in must_ids]
    n = PICKS_TOTAL - len(must)
    mine = rest[:n]
    for x in mine:
        db.execute("INSERT INTO feed_picks (item_id, first_at, last_at) VALUES (?,?,?) "
                   "ON CONFLICT(item_id) DO UPDATE SET last_at=excluded.last_at", [x["id"], _iso(now), _iso(now)])
    cutoff = _iso(now - timedelta(days=PICKS_KEEP_DAYS))
    shown = {r["item_id"]: r["last_at"] for r in db.rows("SELECT item_id, last_at FROM feed_picks WHERE last_at>=?", [cutoff])}
    earlier = sorted((x for x in rest[n:] if x["id"] in shown and _still_open(x)), key=lambda x: shown[x["id"]], reverse=True)
    return {"top": [_public_must(x) for x in must] + [_public(x) for x in mine],
            **{k: [_public(x) for x in v] for k, v in (("waiting", waiting), ("reading", reading), ("earlier", earlier))}}


class FeedbackIn(BaseModel):
    id: str
    vote: int | None = None      # 1 / -1 / 0
    saved: bool | None = None
    hidden: bool | None = None


@router.post("/feedback")
def feedback(body: FeedbackIn):
    if not db.row("SELECT id FROM feed_items WHERE id=?", [body.id]):
        raise HTTPException(404, "条目不存在")
    cur = db.row("SELECT * FROM feed_feedback WHERE item_id=?", [body.id]) or {"vote": 0, "saved": 0, "hidden": 0}
    new = {"vote": max(-1, min(1, body.vote)) if body.vote is not None else cur["vote"],
           "saved": int(body.saved) if body.saved is not None else cur["saved"],
           "hidden": int(body.hidden) if body.hidden is not None else cur["hidden"]}
    if new["vote"] != cur["vote"]:
        db.execute("INSERT INTO feed_vote_log (item_id, vote, at) VALUES (?,?,?)", [body.id, new["vote"], db.now()])
    db.execute("INSERT INTO feed_feedback (item_id, vote, saved, hidden, updated_at) VALUES (?,?,?,?,?) "
               "ON CONFLICT(item_id) DO UPDATE SET vote=excluded.vote, saved=excluded.saved, hidden=excluded.hidden, "
               "updated_at=excluded.updated_at", [body.id, new["vote"], new["saved"], new["hidden"], db.now()])
    _warm_rank_bg()
    return {"id": body.id, **new}


class VerdictIn(BaseModel):
    id: str
    text: str = ""


@router.post("/verdict")
def verdict(body: VerdictIn):
    """读完一篇写一句话判断（值不值得跟、增量在哪、证据可不可信）；空字符串 = 删掉。当天的判断汇成知识库里的论文笔记。"""
    _ensure_cols()
    if not db.row("SELECT id FROM feed_items WHERE id=?", [body.id]):
        raise HTTPException(404, "条目不存在")
    text = body.text.strip()[:500]
    at = db.now() if text else ""
    db.execute("INSERT INTO feed_feedback (item_id, verdict, verdict_at, updated_at) VALUES (?,?,?,?) "
               "ON CONFLICT(item_id) DO UPDATE SET verdict=excluded.verdict, verdict_at=excluded.verdict_at, "
               "updated_at=excluded.updated_at", [body.id, text, at, db.now()])
    try:
        from .. import kb
        from . import _habits
        _habits.sync_paper_task(db.today())
        kb.schedule_sync()
    except Exception:  # noqa: BLE001
        pass
    _warm_rank_bg()
    return {"id": body.id, "verdict": text, "verdict_at": at}


def paper_notes(date: str) -> list[dict]:
    """某天写了一句话判断的条目（每日论文习惯的证据）。"""
    _ensure_cols()
    return db.rows("SELECT i.id, i.type, i.title, i.url, i.source, i.date, f.verdict, f.verdict_at FROM feed_feedback f "
                   "JOIN feed_items i ON i.id=f.item_id WHERE f.verdict<>'' AND substr(f.verdict_at,1,10)=? ORDER BY f.verdict_at", [date])


class ClickIn(BaseModel):
    id: str


def _log_read(item_id: str) -> None:
    it = db.row("SELECT title, url, source FROM feed_items WHERE id=?", [item_id])
    if not it:
        raise HTTPException(404, "条目不存在")
    _read_log.log("feed", item_id, it["title"], it["url"], rk.SOURCE_LABEL.get(it["source"], it["source"]))


@router.post("/read")
def mark_read(body: ClickIn):
    """进详情或手动点「读完」：只记已读，不算原文点击。"""
    _log_read(body.id)
    return {"id": body.id, "ok": True}


@router.post("/click")
def click(body: ClickIn):
    """打开原文链接时前端上报一次：记已读历史 + 转化漏斗统计，不参与排序。"""
    _ensure_cols()
    _log_read(body.id)
    db.execute("INSERT INTO feed_feedback (item_id, clicks, last_click, updated_at) VALUES (?,1,?,?) "
               "ON CONFLICT(item_id) DO UPDATE SET clicks=coalesce(clicks,0)+1, last_click=excluded.last_click",
               [body.id, db.now(), db.now()])
    return {"id": body.id, "ok": True}


def feedback_stats() -> dict:
    _ensure_cols()
    r = db.row("SELECT sum(vote>0) likes, sum(vote<0) dislikes, sum(saved) saved, sum(hidden) hidden, "
               "sum(coalesce(clicks,0)) clicks, sum(coalesce(clicks,0)>0) clicked_items FROM feed_feedback") or {}
    out = {k: int(r.get(k) or 0) for k in ("likes", "dislikes", "saved", "hidden", "clicks", "clicked_items")}
    out["deep_reads"] = deep_reads()
    return out


def deep_state(d: dict) -> dict:
    return {"id": d["id"], "status": d["status"], "seen": bool(d.get("opened_at")), "finished": bool(d.get("finished_at")),
            "reading": bool(d.get("read_pos")) and not d.get("finished_at"), "pos": d.get("read_pos") or 0}


def _deep_latest() -> dict[str, dict]:
    """每个链接最新一次深读。点了深读但还没打开看结果的不算已读，留在列表里显示进度。"""
    try:
        rows = db.rows("SELECT id, url, status, opened_at, finished_at, read_pos FROM learn_items ORDER BY id")
    except Exception:  # noqa: BLE001  学习模块不存在
        return {}
    latest = {rk.norm_url(r["url"]): r for r in rows}
    latest.pop("", None)
    return latest


def _deep_urls() -> set[str]:
    try:
        urls = {rk.norm_url(r["url"]) for r in db.rows("SELECT url FROM learn_items")}
    except Exception:  # noqa: BLE001  学习模块不存在
        return set()
    urls.discard("")
    return urls


def deep_reads() -> int:
    """从推荐进了深读的条目数：learn_items 的 url 与 feed 条目（或其 arXiv id）一致。"""
    urls = _deep_urls()
    if not urls:
        return 0
    return sum(1 for r in db.rows("SELECT url FROM feed_items") if rk.norm_url(r["url"]) in urls)


@router.get("/config")
def config():
    return {k: cfg(k) for k in ("interests", "half_life_hours", "topics", "topic_caps", "reddit", "x_days",
                                "x_min_likes", "x_per_account", "x_priority", "producthunt_days", "yc_days", "trustmrr_days", "sources", "github_min_stars",
                                "github_trending_languages", "github_watch_orgs", "github_watch_min_stars",
                                "youtube_channels", "bilibili", "video_days", "video_langs",
                                "youtube_trending", "youtube_region", "bilibili_ranking",
                                "zhihu_columns", "zhihu_hot", "zhihu_days")} | {
        k: settings.get(f"feed.{k}", []) for k in ("rss", "sites", "podcasts", "xiaoyuzhou", "product_rss", "rsshub_bases", "x_accounts")} | {
        "queries": {s: queries(s) for s in topics.LANG}, "types": TYPES}



# ---------- 关键词（主题表） ----------

class TopicsIn(BaseModel):
    topics: list[dict]


class SuggestionIn(BaseModel):
    name: str
    action: str   # accept / dismiss


def topics_view() -> dict:
    stats = term_stats()
    explicit = [s for s in topics.LANG if settings.get(f"feed.{s}_queries") is not None]
    caps = {**topics.CAPS, **(cfg("topic_caps") or {})}
    return {"topics": list(cfg("topics") or []), "queries": {s: queries(s, stats) for s in topics.LANG},
            "auto": {s: queries(s, stats)[len(queries(s, stats, auto=False)):] for s in topics.LANG},
            "stats": stats, "caps": caps, "explicit": explicit, "labels": topics.SOURCE_LABEL, "langs": topics.LANG,
            "suggestions": settings.get("feed.topic_suggestions", []) or [], "days": topics.STATS_DAYS}


@router.get("/topics")
def get_topics():
    return topics_view()


@router.put("/topics")
def put_topics(body: TopicsIn):
    settings.save({"feed": {"topics": topics.normalize(body.topics)}})
    return topics_view()


def _liked_titles(days: int = 60) -> list[str]:
    """推荐候选词用的正样本：近 days 天赞过 / 收藏 / 深读过的条目标题（新的在前）。"""
    _ensure_cols()
    fb = {r["item_id"]: r for r in db.rows("SELECT * FROM feed_feedback")}
    deep = _deep_urls()
    since = datetime.fromtimestamp(time.time() - days * 86400, timezone.utc).isoformat(timespec="seconds")
    out = []
    for it in _load_items():
        f = fb.get(it["id"], {})
        if ((f.get("vote") or 0) > 0 or f.get("saved") or rk.norm_url(it.get("url") or "") in deep) \
                and str(it.get("fetched_at") or "") >= since[:19]:
            out.append(it["title"])
    return out


@router.post("/topics/suggest")
def suggest_topics():
    got, err = topics.suggest(_liked_titles(), list(cfg("topics") or []), settings.get("feed.topic_dismissed", []) or [],
                              model=str(cfg("gist_model")))
    if err:
        raise HTTPException(400, err)
    settings.save({"feed": {"topic_suggestions": got}})
    return topics_view() | {"added": len(got)}


@router.post("/topics/suggestion")
def answer_suggestion(body: SuggestionIn):
    sugg = settings.get("feed.topic_suggestions", []) or []
    hit = next((x for x in sugg if x.get("name") == body.name), None)
    if not hit:
        raise HTTPException(404, "这个候选已经处理过了")
    rest = [x for x in sugg if x is not hit]
    if body.action == "accept":
        new = {k: v for k, v in hit.items() if k != "reason"}
        settings.save({"feed": {"topics": topics.normalize([*(cfg("topics") or []), new]), "topic_suggestions": rest}})
    elif body.action == "dismiss":
        dismissed = list(settings.get("feed.topic_dismissed", []) or [])
        dismissed += [t for k in ("en", "zh") for t in hit.get(k, [])]
        settings.save({"feed": {"topic_dismissed": dismissed[-200:], "topic_suggestions": rest}})
    else:
        raise HTTPException(400, "action 只能是 accept / dismiss")
    return topics_view()

# ---------- 定时刷新 ----------

def _stale_hours() -> float:
    """距上次抓取的小时数；fetched_at 是 db.now() 写的本地时间（不带时区）。"""
    last = (db.row("SELECT max(fetched_at) t FROM feed_items") or {}).get("t") or ""
    try:
        d = datetime.fromisoformat(last)
    except ValueError:
        return float("inf")
    now = datetime.now(d.tzinfo) if d.tzinfo else datetime.now()
    return (now - d).total_seconds() / 3600


def maybe_auto_refresh() -> bool:
    """数据超过 auto_refresh_hours 就起一次后台刷新；返回是否启动了。"""
    hours = float(cfg("auto_refresh_hours") or 0)
    if hours <= 0 or _stale_hours() < hours:
        return False
    if not start_refresh():
        return False
    log.info("feed auto refresh started (data older than %sh)", hours)
    return True


# ---------- 每周偏好提炼 ----------

_profile_lock = threading.Lock()
_profile_state = {"error": "", "last_try": 0.0}   # 失败后隔一天才自动重试；重启后清零无妨


def _latest_profile() -> dict | None:
    r = db.row("SELECT * FROM feed_profiles ORDER BY id DESC LIMIT 1")
    return {**json.loads(r.pop("data")), **r} if r else None


def active_profile() -> dict | None:
    return _latest_profile() if cfg("profile_on") else None


def _profile_samples() -> dict:
    _ensure_cols()
    fb = {r["item_id"]: r for r in db.rows("SELECT * FROM feed_feedback")}
    return prof.samples(_load_items(), fb, _deep_urls())


def _vote_log() -> list[dict]:
    """加日志之前就有的赞踩没有历史，按它最后更新的时间算一次。"""
    log_rows = db.rows("SELECT item_id, vote, at FROM feed_vote_log ORDER BY id")
    seen = {r["item_id"] for r in log_rows}
    old = [{"item_id": r["item_id"], "vote": r["vote"], "at": r["updated_at"]}
           for r in db.rows("SELECT item_id, vote, updated_at FROM feed_feedback WHERE vote<>0 AND updated_at IS NOT NULL")
           if r["item_id"] not in seen]
    return old + log_rows


def run_profile() -> dict:
    """调本机引擎的 standard 档提炼一版偏好并存下来。不回退备选引擎，模型不对宁可这周不更新。"""
    from . import plan
    if not _profile_lock.acquire(blocking=False):
        raise RuntimeError("正在提炼，稍等一下")
    try:
        _profile_state["last_try"] = time.time()
        sample = _profile_samples()
        if not prof.enough(sample):
            raise ValueError(f"样本不够：至少要 {prof.MIN_LIKED} 条喜欢、{prof.MIN_DISLIKED} 条不喜欢，"
                             f"现在 {len(sample['liked'])} / {len(sample['disliked'])}")
        interests = list(cfg("interests") or [])
        r = agent.run_once(prof.prompt(sample, interests), module="feed", fallback=False, readonly=True, model="standard")
        raw = plan.extract_json(r["text"])
        data = prof.normalize(raw, sample, interests) if isinstance(raw, dict) else {}
        if not data.get("summary"):
            raise RuntimeError("模型没有返回可用的结果：" + (r["text"] or r["log"] or "")[:200])
        db.insert("feed_profiles", {"created_at": db.now(), "model": agent.model_for("standard", r.get("engine") or ""), "n_liked": len(sample["liked"]),
                                    "n_disliked": len(sample["disliked"]), "data": json.dumps(data, ensure_ascii=False)})
        _profile_state["error"] = ""
        return _latest_profile()
    except Exception as e:
        _profile_state["error"] = str(e)[:300]
        raise
    finally:
        _profile_lock.release()


def _profile_next(last: dict | None) -> str:
    if not last:
        return ""
    return (datetime.fromisoformat(last["created_at"]) + timedelta(days=float(cfg("profile_days")))).isoformat(timespec="seconds")


def profile_due() -> bool:
    """到期（距上一版满 profile_days 天）、上一版之后有新反馈、样本够，才值得花一次模型。第一版不用等。"""
    if not cfg("profile_on") or _profile_lock.locked() or time.time() - _profile_state["last_try"] < 86400:
        return False
    last = _latest_profile()
    if last:
        if db.now() < _profile_next(last):
            return False
        if not db.row("SELECT 1 FROM feed_feedback WHERE updated_at>? AND (vote<>0 OR saved OR hidden) LIMIT 1", [last["created_at"]]):
            return False
    return prof.enough(_profile_samples())


def _profile_bg():
    try:
        run_profile()
    except Exception as e:  # noqa: BLE001
        log.warning("feed profile failed: %s", e)


@router.get("/profile")
def profile_view():
    """进化面板：最新一版偏好、每周赞踩变化、下次更新时间。"""
    last = _latest_profile()
    versions = db.rows("SELECT id, created_at FROM feed_profiles ORDER BY id")
    sample = _profile_samples()
    weeks = prof.vote_weeks(_vote_log(), datetime.now(), versions)
    return {"profile": last, "version_count": len(versions), "weeks": weeks, "trend": prof.trend(weeks),
            "on": bool(cfg("profile_on")), "running": _profile_lock.locked(), "error": _profile_state["error"],
            "next_at": _profile_next(last) if cfg("profile_on") else "",
            "samples": {"liked": len(sample["liked"]), "disliked": len(sample["disliked"]), "native": sample["native"],
                        "enough": prof.enough(sample), "min_liked": prof.MIN_LIKED, "min_disliked": prof.MIN_DISLIKED}}


@router.post("/profile/run")
def profile_run():
    """手动提炼一版：阻塞到模型返回，约一两分钟。"""
    if _profile_lock.locked():
        raise HTTPException(409, "正在提炼，稍等一下")
    try:
        run_profile()
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(502, f"提炼失败：{e}") from e
    return profile_view()


class ProfileToggleIn(BaseModel):
    on: bool


@router.post("/profile/toggle")
def profile_toggle(body: ProfileToggleIn):
    settings.save({"feed": {"profile_on": body.on}})
    return profile_view()


def _auto_loop():
    time.sleep(90)  # 启动后先等一会儿，别和服务启动抢资源
    while True:
        _warm_rank()
        try:
            maybe_auto_refresh()
        except Exception as e:  # noqa: BLE001
            log.warning("feed auto refresh check failed: %s", e)
        try:
            if profile_due():
                threading.Thread(target=_profile_bg, daemon=True, name="feed-profile").start()
        except Exception as e:  # noqa: BLE001
            log.warning("feed profile check failed: %s", e)
        try:
            people_mod.start()               # 人物发声：各渠道到期才跑（X 3 小时、新闻 6 小时…）
        except Exception as e:  # noqa: BLE001
            log.warning("people check failed: %s", e)
        try:
            methods_mod.maybe_run()          # 名人 · 高人方法：每周增量提炼一次
        except Exception as e:  # noqa: BLE001
            log.warning("people methods weekly check failed: %s", e)
        try:
            _xart.start()                    # X 长文库每日抓取：每天 RUN_HOUR 点后跑一次
        except Exception as e:  # noqa: BLE001
            log.warning("xart daily check failed: %s", e)
        try:
            from . import _paper_maintain
            _paper_maintain.start()          # 论文库每周维护：到期才跑（paper.maintain_days）
        except Exception as e:  # noqa: BLE001
            log.warning("paper maintain check failed: %s", e)
        time.sleep(600)


def on_startup():
    if os.environ.get("SELF_STARTUP_NO_AUTOREFRESH"):
        return
    _warm_rank_bg()
    threading.Thread(target=_auto_loop, daemon=True, name="feed-auto-refresh").start()


# ---------- Agent ----------

def agent_context(ref: str) -> str:
    top = ranked()[:30]
    lines = [f"兴趣词：{', '.join(cfg('interests') or [])}",
             f"反馈统计（clicks=打开原文次数，deep_reads=进了深读的条目）：{json.dumps(feedback_stats(), ensure_ascii=False)}；"
             f"库内共 {status()['total']} 条",
             "停更的来源：" + ("、".join(f"{k}（最新 {v['latest'][:10] or '无日期'}）" for k, v in source_health().items()
                                     if v["stale"]) or "无"),
             "", "## 当前排序前 30（标题 | 类型 | 推荐理由 | 链接 | 简介）"]
    for i, x in enumerate(top, 1):
        lines.append(f"{i}. [{x['id']}] {x['title']} | {TYPES.get(x['type'], x['type'])} | {x['why'] or '-'} | "
                     f"{x['url']} | {src.clean(x['summary'], 120)}")
    return "\n".join(lines)

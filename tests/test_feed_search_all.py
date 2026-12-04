"""库里有的都能搜到：标点和连字符不影响匹配、链接里的词也算；被隐藏、判为没干货、合并进同一事件、雷达已收录、
超出排序加载条数的老条目，搜索都照样列出来。
精选分两层：必看（雷达 S/A 级事件、官方重要发布、多来源大事件）在前，个性化推荐在后。"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import db
from app.modules import feed, intel
from tests.test_feed_radar_dedup import _clear, _event


def _it(id_, title, url, source="blog", type_="blog", days=0, **extra):
    return {"id": id_, "source": source, "type": type_, "title": title, "url": url, "popularity": 100,
            "date": (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(), "extra": extra}


@pytest.fixture()
def fresh(client):
    intel.seed()
    _clear()
    db.execute("DELETE FROM feed_picks")
    db.insert("intel_company", {"slug": "dedup-co", "name": "DedupCo"})
    yield client
    _clear()


def _search(client, q):
    return {x["id"] for x in client.get("/api/feed/items", params={"q": q, "limit": 500}).json()["items"]}


def test_hyphen_underscore_and_link_words_match(fresh):
    feed.upsert([_it("blog:m4", "MiniMax M4: The Intelligence Frontier", "https://www.minimax.io/blog/m4"),
                 _it("blog:pdf", "Technical report", "https://github.com/MiniMax-AI/MiniMax-M4/blob/main/docs/MiniMax_M4_Technical_Report.pdf"),
                 _it("blog:other", "Something else", "https://e.x/a")])
    assert _search(fresh, "MiniMax-M4") == {"blog:m4", "blog:pdf"}
    assert _search(fresh, "MiniMax_M4") == {"blog:m4", "blog:pdf"}
    assert _search(fresh, "minimax m4 technical report") == {"blog:pdf"}


def test_short_words_match_whole_words_and_spellings_rank_alike(fresh):
    feed.upsert([_it("blog:m4", "MiniMax M4 launch", "https://e.x/m4"), _it("blog:trn", "AWS Trainium4 review", "https://e.x/trn"),
                 _it("blog:cortex", "Arm Cortex-M42 chip", "https://e.x/cortex"), _it("blog:hy", "MiniMax-M4 hands-on", "https://e.x/hy")])
    assert _search(fresh, "M4") == {"blog:m4", "blog:hy"}
    order = lambda q: [x["id"] for x in fresh.get("/api/feed/items", params={"q": q}).json()["items"]]
    assert order("MiniMax-M4") == order("MiniMax M4") == order("minimax_m4")


def test_search_lists_items_the_feed_folds_hides_or_leaves_to_radar(fresh):
    feed.upsert([_it("blog:m4", "MiniMax M4: The Intelligence Frontier Under Compute Constraints", "https://www.minimax.io/blog/m4"),
                 _it("twitter:1", "@MiniMax_AI：MiniMax M4: The Intelligence Frontier Under Compute Constraints", "https://x.com/MiniMax_AI/status/1",
                     source="twitter", type_="discussion"),
                 _it("blog:hidden", "MiniMax M4 hands-on", "https://e.x/hidden"),
                 _it("reddit:junk", "MiniMax M4 meme", "https://reddit.com/r/x/1", source="reddit", type_="discussion", judge_value=0.0)])
    _event("https://www.minimax.io/blog/m4")
    fresh.post("/api/feed/feedback", json={"id": "blog:hidden", "hidden": True})
    assert _search(fresh, "MiniMax M4") == {"blog:m4", "twitter:1", "blog:hidden", "reddit:junk"}


def test_search_reaches_items_older_than_the_ranking_window(fresh, monkeypatch):
    monkeypatch.setattr(feed, "RANK_LOAD_LIMIT", 2)
    feed.upsert([_it("blog:old", "MiniMax M1 report", "https://e.x/old", days=40)])
    db.execute("UPDATE feed_items SET fetched_at='2026-01-01T00:00:00' WHERE id='blog:old'")
    feed.upsert([_it(f"blog:n{i}", f"New {i}", f"https://e.x/n{i}") for i in range(3)])
    assert _search(fresh, "MiniMax M1") == {"blog:old"}


def _ev(url, level, title="事件", hours=1, company="dedup-co", **kw):
    cid = db.row("SELECT id FROM intel_company WHERE slug=?", [company])["id"]
    at = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
    return db.insert("intel_event", {"company_id": cid, "title": title, "level": level, "level_auto": level, "created_at": at,
                                     "sources": json.dumps([{"label": "官方", "url": url, "official": True}]), **kw})


def test_must_see_puts_radar_s_a_events_above_personal_picks(fresh):
    feed.upsert([_it("blog:m4", "MiniMax M4", "https://www.minimax.io/blog/m4"),
                 _it("blog:paper", "A paper everyone likes", "https://e.x/paper")])
    s = _ev("https://www.minimax.io/blog/m4", "A", "MiniMax 发布 M4")
    only = _ev("https://claude.ai/changelog#science", "S", "Claude Science 并入 Claude")
    _ev("https://e.x/c-level", "C", "小事")
    _ev("https://e.x/old", "S", "两天多前的大事", hours=60)
    r = fresh.get("/api/feed/picks").json()
    must = r["must"]
    assert [x["radar"]["id"] for x in must] == [only, s]                            # S 在前；C 级和过了 48 小时的不进
    assert must[0]["id"] == f"intel:event:{only}" and must[0]["url"] == f"#intel/e/{only}"   # 信息流没抓到的用雷达事件卡
    assert must[1]["id"] == "blog:m4" and must[1]["why"].startswith("雷达 A 级")       # 抓到了的用信息流那条
    assert "blog:m4" not in {x["id"] for x in r["top"]} and "blog:paper" in {x["id"] for x in r["top"]}


def test_must_see_drops_what_was_read_and_keeps_official_releases(fresh):
    feed.upsert([_it("blog:m4", "MiniMax M4", "https://www.minimax.io/blog/m4"),
                 _it("blog:rel", "Introducing MedGemma 2", "https://research.google/blog/medgemma-2", judge_important=0.9)])
    _ev("https://www.minimax.io/blog/m4", "A")
    seen = _ev("https://claude.ai/changelog#design", "S")
    fresh.post("/api/feed/click", json={"id": "blog:m4"})
    fresh.post(f"/api/intel/events/{seen}/read")
    must = fresh.get("/api/feed/picks").json()["must"]
    assert [x["id"] for x in must] == ["blog:rel"] and must[0]["why"].startswith("重要更新")


def test_radar_still_dedupes_the_plain_list(fresh):
    feed.upsert([_it("blog:m4", "MiniMax M4", "https://www.minimax.io/blog/m4", judge_important=0.96), _it("blog:x", "Other", "https://e.x/x")])
    _ev("https://www.minimax.io/blog/m4", "A")
    assert {x["id"] for x in fresh.get("/api/feed/items?limit=50").json()["items"]} == {"blog:x"}


def test_must_see_shows_one_card_when_radar_logged_the_same_event_twice(fresh):
    a = _ev("https://blog.google/gemini-4-live", "S", "Google 发布 Gemini 4 Live 与 Live Translate 模型", hours=2)
    _ev("https://deepmind.google/gemini-4-live", "S", "DeepMind 发布 Gemini 4 Live 与 Live Translate", hours=5)
    _ev("https://blog.google/other", "S", "Google 推出 Chrome 新功能", hours=6)
    must = fresh.get("/api/feed/picks").json()["must"]
    assert [x["radar"]["id"] for x in must][:1] == [a] and len(must) == 2

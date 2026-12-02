import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import db
from app.modules import _feed_sources as src
from app.modules import _people as P

_real_screen = P.screen


def _iso(days_ago=0.0):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _xtime(days_ago=0.0):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%a %b %d %H:%M:%S +0000 %Y")


def _mock(monkeypatch, handler):
    monkeypatch.setattr(src, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))


def _person(pid):
    return P.by_id()[pid]


def _wipe():
    P._init()
    db.execute("DELETE FROM people_rejected")
    db.execute("DELETE FROM people_items")
    db.execute("DELETE FROM people_runs")
    db.execute("DELETE FROM people_seen")


def test_people_file_is_complete():
    ps = P.people()
    assert len(ps) == 110 and len({p["id"] for p in ps}) == 110
    assert all(p["name"] and p["tier"] in (1, 2) for p in ps)
    assert all(p["orgs"] for p in ps if p["strict"])


def test_mentions_uses_names_aliases_and_org_for_common_names():
    karpathy, tony, feifei = _person("karpathy"), _person("tonywu"), _person("feifei")
    assert P.mentions(karpathy, "Andrej Karpathy on agents")
    assert not P.mentions(karpathy, "Andrej Karpathyx")
    assert P.mentions(feifei, "李飞飞谈空间智能") and P.mentions(feifei, "Fei-Fei Li at Stanford")
    assert not P.mentions(tony, "Tony Wu wins local chess cup")
    assert P.mentions(tony, "Tony Wu, xAI co-founder, on math reasoning")
    assert P.mentions(_person("dario"), "Anthropic CEO predicts AI could help end major diseases")
    assert P.mentions(_person("yanjunjie"), "MiniMax CEO：低推理成本就是护城河")
    assert not P.mentions(_person("dario"), "OpenAI CEO on compute")


def test_fetch_x_maps_authors_and_drops_old(monkeypatch):
    seen = []

    def call(c, provs, kind, q):
        seen.append(q)
        if "from:karpathy" not in q:
            return []
        return [{"id": "1", "text": "new thoughts on agents", "createdAt": _xtime(0.2), "likeCount": 9, "author": {"userName": "karpathy"}},
                {"id": "2", "text": "old", "createdAt": _xtime(5), "author": {"userName": "karpathy"}},
                {"id": "3", "text": "reply", "createdAt": _xtime(0.1), "isReply": True, "author": {"userName": "karpathy"}}]
    monkeypatch.setattr(src, "_x_providers", lambda: [{"name": "fake"}])
    monkeypatch.setattr(src, "_x_call", call)
    items, errs = P.fetch_x(P.people())
    assert not errs and [i["id"] for i in items] == ["twitter:1"] and items[0]["people"] == ["karpathy"]
    assert all("-filter:replies" in q and "since:" in q for q in seen)
    assert all(q.count("from:") <= P.X_CHUNK for q in seen)


def test_fetch_youtube_keeps_own_talks_and_drops_shorts_and_unrelated(monkeypatch):
    sn = lambda t, ch="UCother": {"title": t, "description": "", "publishedAt": _iso(0.5), "channelId": ch, "channelTitle": "c",
                                  "defaultAudioLanguage": "en"}
    vids = {"a": (sn("Andrej Karpathy: full interview on agents"), "PT1H2M"), "b": (sn("Andrej Karpathy #shorts"), "PT50S"),
            "c": (sn("Cooking pasta at home"), "PT20M"), "d": (sn("Weekly roundup", "UCtrusted"), "PT30M")}
    vids["d"][0]["description"] = "with Andrej Karpathy"

    def handler(req):
        if req.url.path.endswith("/search"):
            return httpx.Response(200, json={"items": [{"id": {"videoId": v}, "snippet": vids[v][0]} for v in vids]})
        ids = req.url.params["id"].split(",")
        return httpx.Response(200, json={"items": [{"id": v, "snippet": vids[v][0], "contentDetails": {"duration": vids[v][1]},
                                                    "statistics": {"viewCount": "10"}} for v in ids]})
    _mock(monkeypatch, handler)
    monkeypatch.setattr(P, "trusted_channels", lambda: {"UCtrusted"})
    items, errs = P.fetch_youtube([_person("karpathy")], key="k")
    assert not errs and sorted(i["id"] for i in items) == ["youtube:a", "youtube:d"]
    assert all(i["people"] == ["karpathy"] for i in items)


def test_fetch_podcast_needs_recent_and_named(monkeypatch):
    def handler(req):
        return httpx.Response(200, json={"results": [
            {"trackId": 1, "trackName": "Jim Fan on foundation agents", "releaseDate": _iso(1), "collectionName": "Show"},
            {"trackId": 2, "trackName": "Jim Fan on robots", "releaseDate": _iso(30)},
            {"trackId": 3, "trackName": "Gardening tips", "releaseDate": _iso(1)}]})
    _mock(monkeypatch, handler)
    items, _ = P.fetch_podcast([_person("jimfan")], pause=0)
    assert [i["id"] for i in items] == ["podcast:1"] and items[0]["extra"]["show"] == "Show"


def test_fetch_paper_matches_exact_author(monkeypatch):
    feed = f"""<feed xmlns="http://www.w3.org/2005/Atom">
      <entry><id>http://arxiv.org/abs/2611.00001v1</id><published>{_iso(1)}</published><title>A</title><summary>s</summary>
        <author><name>Neel Nanda</name></author></entry>
      <entry><id>http://arxiv.org/abs/2611.00002v1</id><published>{_iso(1)}</published><title>B</title><summary>s</summary>
        <author><name>Neel Nandakumar</name></author></entry></feed>"""
    _mock(monkeypatch, lambda req: httpx.Response(200, text=feed))
    items, errs = P.fetch_paper([_person("neel")], pause=0)
    assert not errs and [i["id"] for i in items] == ["arxiv:2611.00001"] and items[0]["people"] == ["neel"]


def test_fetch_paper_falls_back_to_html_on_403(monkeypatch):
    today = datetime.now(timezone.utc).strftime("%-d %B, %Y")
    html_page = f'''<ol>
      <li class="arxiv-result">
        <p class="list-title"><a href="https://arxiv.org/abs/2612.00001">arXiv:2612.00001</a></p>
        <p class="title">Exact Author Paper</p>
        <p class="authors"><a href="/a">Neel Nanda</a></p>
        <p class="abstract"><span class="abstract-full">Summary.<a href="#">Less</a></span></p>
        <p class="is-size-7"><span>Submitted</span> {today};</p>
      </li>
      <li class="arxiv-result">
        <p class="list-title"><a href="https://arxiv.org/abs/2612.00002">arXiv:2612.00002</a></p>
        <p class="title">Wrong Author Paper</p>
        <p class="authors"><a href="/b">Neel Nandakumar</a></p>
        <p class="abstract"><span class="abstract-full">Summary.<a href="#">Less</a></span></p>
        <p class="is-size-7"><span>Submitted</span> {today};</p>
      </li></ol>'''

    def handler(req):
        if req.url.host == "export.arxiv.org":
            return httpx.Response(403, text="Forbidden")
        return httpx.Response(200, text=html_page)

    _mock(monkeypatch, handler)
    items, errs = P.fetch_paper([_person("neel")], pause=0)
    assert not errs and [i["id"] for i in items] == ["arxiv:2612.00001"] and items[0]["people"] == ["neel"]


def test_news_items_keep_titles_naming_the_person_within_window():
    pub = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
    old = (datetime.now(timezone.utc) - timedelta(days=9)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    rss = f"""<rss><channel>
      <item><title>Geoffrey Hinton likens AI risks to Chernobyl - Outlet</title><link>https://n/1</link><pubDate>{pub}</pubDate></item>
      <item><title>Yoshua Bengio on safety - Outlet</title><link>https://n/2</link><pubDate>{pub}</pubDate></item>
      <item><title>Geoffrey Hinton wins prize - Outlet</title><link>https://n/3</link><pubDate>{old}</pubDate></item>
    </channel></rss>"""
    items = P.news_items(_person("hinton"), rss)
    assert [i["title"] for i in items] == ["Geoffrey Hinton likens AI risks to Chernobyl"]
    assert "hl=zh-CN" in P.news_url("杨植麟") and "hl=en-US" in P.news_url("Geoffrey Hinton")
    assert P.search_names(_person("ng")) == ["Andrew Ng", "吴恩达"] and P.search_names(_person("yangzhilin")) == ["杨植麟"]


def test_bili_waits_and_retries_when_rsshub_rate_limits(monkeypatch):
    """公共 RSSHub 一轮连发会被 429：人和人之间留间隔，429 了等一会儿同一实例再试一次。"""
    slept, hits = [], []
    monkeypatch.setattr(P.time, "sleep", lambda s: slept.append(s))
    rss = (f'<?xml version="1.0"?><rss version="2.0"><channel><item><title>吴恩达谈智能体</title>'
           f'<link>https://www.bilibili.com/video/BV1aa411c7mD</link><pubDate>{_xtime(0.1)}</pubDate></item></channel></rss>')

    def handler(req):
        hits.append(req.url.host)
        if len(hits) == 1:
            return httpx.Response(429)
        return httpx.Response(200, text=rss)
    _mock(monkeypatch, handler)
    items, errs = P.fetch_bili([_person("ng"), _person("feifei")], bases=["https://hub.a"], pause=2, retry_wait=9)
    assert not errs and [i["id"] for i in items] == ["bilibili:BV1aa411c7mD"]
    assert hits == ["hub.a"] * 3 and slept == [9, 2]


def test_bili_prefers_direct_search_api(monkeypatch):
    now_ts = int(datetime.now(timezone.utc).timestamp())

    def handler(req):
        if req.url.host == "www.bilibili.com":
            return httpx.Response(200, text="ok")
        if req.url.host == "api.bilibili.com":
            return httpx.Response(200, json={"code": 0, "data": {"result": [
                {"bvid": "BV1dir000001", "title": '<em class="keyword">吴恩达</em>谈 Agent',
                 "description": "深度访谈", "author": "某UP", "pubdate": now_ts}
            ]}})
        raise AssertionError(f"unexpected host {req.url.host}")

    _mock(monkeypatch, handler)
    items, errs = P.fetch_bili([_person("ng")], pause=0)
    assert not errs and [i["id"] for i in items] == ["bilibili:BV1dir000001"] and items[0]["title"] == "吴恩达谈 Agent"


def test_bilingual_people_are_searched_in_both_languages(monkeypatch):
    terms = []

    def handler(req):
        terms.append((req.url.params["term"], req.url.params["country"]))
        return httpx.Response(200, json={"results": []})
    _mock(monkeypatch, handler)
    P.fetch_podcast([_person("feifei")], pause=0)
    assert terms == [("Fei-Fei Li", "us"), ("李飞飞", "cn")]


def test_loud_x_accounts_are_searched_alone(monkeypatch):
    seen = []
    monkeypatch.setattr(src, "_x_providers", lambda: [{"name": "fake"}])
    monkeypatch.setattr(src, "_x_call", lambda c, provs, kind, q: seen.append(q) or [])
    P.fetch_x(P.people())
    assert any(q.startswith("(from:elonmusk)") for q in seen)
    assert not any("from:elonmusk" in q and " OR " in q for q in seen)


def test_voice_filter_drops_commentary_and_keeps_batch_on_failure():
    items = [P._item("news:1", "news", ["hinton"], "Hinton warns", "u", ""), P._item("news:2", "news", ["hinton"], "About Hinton", "u", "")]
    judge = lambda prompt, system, model: {"text": json.dumps({"items": [{"id": "news:1", "voice": True}, {"id": "news:2", "voice": False}]})}
    kept, rejected, errs = P.voice_filter(items, judge)
    assert [i["id"] for i in kept] == ["news:1"] and rejected == ["news:2"] and not errs

    calls = []

    def boom(*a, **k):
        calls.append(1)
        raise RuntimeError("offline")
    kept, rejected, errs = P.voice_filter(items, boom, retry_wait=0)
    assert kept == [] and rejected == [] and len(calls) == 2 and "下轮重判" in errs[0]

    replies = iter(["busy", json.dumps({"items": [{"id": "news:1", "voice": True}, {"id": "news:2", "voice": False}]})])
    kept, _, errs = P.voice_filter(items, lambda *a, **k: {"text": next(replies)}, retry_wait=0)
    assert [i["id"] for i in kept] == ["news:1"] and not errs


def test_run_merges_people_judges_new_only_and_notifies_once(monkeypatch):
    _wipe()
    sent = []
    monkeypatch.setattr(P.notify, "notify", lambda *a, **k: k.get("kind") == "failure" or sent.append((a, k)) or 1)
    batches = [[P._item("youtube:v1", "youtube", ["karpathy"], "Karpathy talk", "u", "2026-11-10"),
                P._item("youtube:v2", "youtube", ["karpathy"], "About Karpathy", "u", "2026-11-10")],
               [P._item("youtube:v1", "youtube", ["feifei"], "Karpathy talk", "u", "2026-11-10"),
                P._item("youtube:v2", "youtube", ["karpathy"], "About Karpathy", "u", "2026-11-10")]]
    monkeypatch.setattr(P, "FETCHERS", {"youtube": lambda pool: (batches.pop(0), []), "x": lambda pool: ([], ["X boom"])})
    judged = []

    def judge(prompt, system, model):
        rows = json.loads(prompt)
        if system == P.VOICE_SYSTEM:
            judged.extend(r["id"] for r in rows)
        return {"text": json.dumps({"items": [{"id": r["id"], "voice": r["id"] == "youtube:v1", "gist": "一句话", "keep": True} for r in rows]},
                                   ensure_ascii=False)}
    r = P.run(["youtube", "x"], judge=(judge, "m"))
    assert r["youtube"] == {"count": 1, "new": 1, "errors": []} and r["x"]["errors"] == ["X boom"]
    assert len(sent) == 1 and "名人新发声 1 条" in sent[0][0][1] and sent[0][1]["mac"] is False
    r = P.run(["youtube"], judge=(judge, "m"))
    assert judged == ["youtube:v1", "youtube:v2"] and r["youtube"]["new"] == 0 and len(sent) == 1
    assert db.row("SELECT id FROM people_rejected WHERE id='youtube:v2'")
    row = db.row("SELECT people, notified FROM people_items WHERE id='youtube:v1'")
    assert json.loads(row["people"]) == ["feifei", "karpathy"] and row["notified"] == 1
    assert set(P.due()) == set(P.CHANNELS) - {"youtube", "x"}


def test_news_keeps_one_report_per_story_and_drops_gossip(monkeypatch):
    _wipe()
    monkeypatch.setattr(P.notify, "notify", lambda *a, **k: 1)
    P.upsert([P._item("news:old", "news", ["dario"], "Dario: AI will cure cancer in 10 years", "u", "2026-11-11")])
    fetched = [P._item("news:" + k, "news", [pid], t, "u", d) for k, pid, t, d in [
        ("same", "dario", "Cancer will be history in 10 years: Anthropic CEO", "2026-11-12T01:00:00"),
        ("gossip", "musk", "Musk says hiring Jensen Huang would be an honor", "2026-11-12T02:00:00"),
        ("first", "altman", "Altman warns Samsung of double-counted AI demand", "2026-11-12T03:00:00"),
        ("again", "altman", "Sam Altman: AI demand double counted", "2026-11-12T04:00:00"),
        ("lost", "altman", "Altman on devices", "2026-11-12T05:00:00")]]
    monkeypatch.setattr(P, "FETCHERS", {"news": lambda pool: (list(fetched), [])})
    verdict = {"news:same": {"worth": True, "dup_of": "news:old"}, "news:gossip": {"worth": False},
               "news:first": {"worth": True}, "news:again": {"worth": True, "dup_of": "news:first"},
               "news:lost": {"worth": True, "dup_of": "news:nowhere"}}
    seen = {}

    def judge(prompt, system, model):
        d = json.loads(prompt)
        if system == P.NEWS_SYSTEM:
            seen["recent"] = [r["id"] for r in d["recent"]]
            seen["order"] = [r["id"] for r in d["items"]]
            return {"text": json.dumps({"items": [{"id": r["id"], **verdict[r["id"]]} for r in d["items"]]})}
        return {"text": json.dumps({"items": [{"id": r["id"], "voice": True, "gist": "一句话", "keep": True} for r in d]})}
    r = P.run(["news"], judge=(judge, "m"))
    assert seen["recent"] == ["news:old"]
    assert seen["order"] == ["news:same", "news:gossip", "news:first", "news:again", "news:lost"]
    assert r["news"]["new"] == 2
    assert {x["id"] for x in db.rows("SELECT id FROM people_items")} == {"news:old", "news:first", "news:lost"}
    assert {x["id"] for x in db.rows("SELECT id FROM people_rejected")} == {"news:same", "news:gossip", "news:again"}


def test_news_later_batches_see_what_earlier_batches_kept(monkeypatch):
    _wipe()
    monkeypatch.setattr(P, "VOICE_BATCH", 1)
    items = [P._item("news:a", "news", ["altman"], "A", "u", "2026-11-12T01:00:00"),
             P._item("news:b", "news", ["altman"], "A again", "u", "2026-11-12T02:00:00")]
    seen = []

    def judge(prompt, system, model):
        d = json.loads(prompt)
        seen.append([r["id"] for r in d["recent"]])
        return {"text": json.dumps({"items": [{"id": r["id"], "worth": True, "dup_of": "news:a" if r["id"] == "news:b" else None} for r in d["items"]]})}
    keep, drop, _ = P.news_triage(items, judge, retry_wait=0)
    assert seen == [[], ["news:a"]] and [it["id"] for it in keep] == ["news:a"] and drop == ["news:b"]


def test_people_api(client, monkeypatch):
    _wipe()
    P.upsert([P._item("arxiv:1", "paper", ["neel", "hinton"], "Paper", "https://arxiv.org/abs/1", db.now())])
    r = client.get("/api/feed/people?days=1").json()
    assert [it["id"] for it in r["pinned"]] == ["arxiv:1"] and r["groups"] == []
    assert {c["id"] for c in r["channels"]} == set(P.CHANNELS)
    r = client.get("/api/feed/people?person=neel").json()
    assert r["person"]["id"] == "neel" and [i["id"] for i in r["items"]] == ["arxiv:1"]
    calls = []
    monkeypatch.setattr(P, "start", lambda chans=None: calls.append(chans) or True)
    assert client.post("/api/feed/people/refresh", json={"channels": ["x"]}).json()["started"] is True
    assert calls == [["x"]]
    db.execute("INSERT OR REPLACE INTO people_runs(channel, at) VALUES('youtube', ?)", [db.now()])
    assert "youtube" not in P.manual_channels() and "x" in P.manual_channels()


def test_pinned_follows_chosen_days_by_publish_date(client):
    _wipe()
    old = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S")
    P.upsert([P._item("arxiv:new", "paper", ["hinton"], "New paper", "u", db.now()),
              P._item("arxiv:old", "paper", ["hinton"], "Found today, published 3 days ago", "u", old)])
    assert [it["id"] for it in client.get("/api/feed/people?days=1").json()["pinned"]] == ["arxiv:new"]
    assert [it["id"] for it in client.get("/api/feed/people?days=7").json()["pinned"]] == ["arxiv:new", "arxiv:old"]


def test_today_lists_only_items_published_in_last_day(client):
    _wipe()
    utc = lambda h: (datetime.now(timezone.utc) - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    P.upsert([P._item("twitter:fresh", "x", ["karpathy"], "@karpathy：fresh thought on agents", "u", utc(2)),
              P._item("twitter:stale", "x", ["karpathy"], "@karpathy：posted yesterday, found today", "u", utc(30)),
              P._item("news:stale", "news", ["hinton"], "Hinton old interview", "u",
                      (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S")),
              P._item("news:undated", "news", ["hinton"], "Hinton undated", "u", "")])
    day = {it["id"] for g in client.get("/api/feed/people?days=1").json()["groups"] for it in g["items"]}
    assert day == {"twitter:fresh", "news:undated"}
    week = {it["id"] for g in client.get("/api/feed/people?days=7").json()["groups"] for it in g["items"]}
    assert week == {"twitter:fresh", "twitter:stale", "news:stale", "news:undated"}


def test_fetch_blog_reads_own_feeds_within_window(monkeypatch):
    pub = lambda d: (datetime.now(timezone.utc) - timedelta(days=d)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    rss = f"""<rss><channel>
      <item><title>New essay</title><link>https://garymarcus.substack.com/p/new</link><pubDate>{pub(1)}</pubDate></item>
      <item><title>Old essay</title><link>https://garymarcus.substack.com/p/old</link><pubDate>{pub(30)}</pubDate></item>
    </channel></rss>"""
    _mock(monkeypatch, lambda req: httpx.Response(200, text=rss))
    items, errs = P.fetch_blog([_person("marcus"), _person("hinton")])
    assert not errs and [i["title"] for i in items] == ["New essay"] and items[0]["people"] == ["marcus"]
    assert items[0]["extra"]["site"] == "garymarcus.substack.com"



def test_x_substance_rule_drops_bare_reactions():
    assert not P.x_substantive("nice", [])
    assert not P.x_substantive("Gemini", [])
    assert not P.x_substantive("looks that way @someone https://t.co/abc", [])
    assert not P.x_substantive("好的", [])
    assert P.x_substantive("short but has a link", ["https://example.com/post"])
    assert P.x_substantive("Day 0 launch of Gemini 4 Carbon on @databricks! You can just get the tokens", [])
    assert P.x_substantive("开源模型的护城河在产品层而不是模型层", [])


@pytest.fixture(autouse=True)
def _no_jev(monkeypatch):
    monkeypatch.setattr(P, "screen", lambda items: ({}, []))


def test_annotate_writes_chinese_gist():
    items = [P._item("twitter:1", "x", ["karpathy"], "@karpathy：nice job", "u", ""),
             P._item("blog:1", "blog", ["marcus"], "Just say no to Anthropic's IPO", "u", "")]
    reply = {"items": [{"id": "twitter:1", "gist": "Karpathy 点赞"}, {"id": "blog:1", "gist": "Marcus 撰文反对 Anthropic 上市"}]}
    gists, errs = P.annotate(items, lambda *a, **k: {"text": json.dumps(reply, ensure_ascii=False)})
    assert gists == {"twitter:1": "Karpathy 点赞", "blog:1": "Marcus 撰文反对 Anthropic 上市"} and not errs

    def boom(*a, **k):
        raise RuntimeError("offline")
    gists, errs = P.annotate(items, boom, retry_wait=0)
    assert gists == {} and errs


def test_screen_asks_jev_whether_each_item_is_substance(monkeypatch):
    from app.modules import _feed_judge as J
    seen = []

    def judge(todo, module="feed"):
        assert module == "people"
        seen.extend(todo)
        return {"twitter:1": {"judge_value": 0.1}}, ["第 1 批少返回 1 条"]
    monkeypatch.setattr(J, "judge", judge)
    items = [P._item("twitter:1", "x", ["marcus"], "@GaryMarcus：lutnick needs to go jail.", "u", ""),
             P._item("blog:1", "blog", ["marcus"], "Essay", "u", "")]
    scores, errs = _real_screen(items)
    assert scores == {"twitter:1": 0.1} and errs
    assert [(it["id"], kind) for it, kind, _ in seen] == [("twitter:1", "value"), ("blog:1", "value")]
    assert seen[0][0]["source"] == "people" and "Gary Marcus" in seen[0][2] and "channel=x" in seen[0][2]
    assert "people" in J.Q_VALUE


def _gist_judge(prompt, system, model):
    return {"text": json.dumps({"items": [{"id": r["id"], "voice": True, "gist": "中文：" + r["title"][:10]} for r in json.loads(prompt)]},
                               ensure_ascii=False)}


def _jev(monkeypatch, scores):
    monkeypatch.setattr(P, "screen", lambda items: ({it["id"]: scores.get(it["id"], 0.9) for it in items}, []))


def test_run_hides_items_jev_says_are_not_substance_and_backfills(monkeypatch):
    _wipe()
    monkeypatch.setattr(P.notify, "notify", lambda *a, **k: 1)
    _jev(monkeypatch, {"twitter:b": 0.2, "blog:gossip": 0.05})
    P.upsert([P._item("blog:old", "blog", ["marcus"], "Old essay without gist", "u", "2026-11-09")])
    monkeypatch.setattr(P, "FETCHERS", {"x": lambda pool: ([P._item("twitter:a", "x", ["karpathy"], "@karpathy：thoughts on agents and memory", "u", "2026-11-10"),
                                                           P._item("twitter:b", "x", ["karpathy"], "@karpathy：this is so great honestly", "u", "2026-11-10")], []),
                                        "blog": lambda pool: ([P._item("blog:gossip", "blog", ["marcus"], "Jensen is reportedly about to get fired", "u", "2026-11-10")], [])})
    P.run(["x", "blog"], judge=(_gist_judge, "m"))
    ids = {r["id"]: json.loads(r["extra"]) for r in db.rows("SELECT id, extra FROM people_items")}
    assert ids["twitter:a"]["gist"].startswith("中文：") and "low" not in ids["twitter:a"]
    assert ids["twitter:b"].get("low") == 1 and ids["blog:gossip"].get("low") == 1
    assert ids["blog:old"]["gist"].startswith("中文：")
    shown = [it["id"] for g in P.view(days=30)["groups"] for it in g["items"]] + [it["id"] for it in P.view(days=30)["pinned"]]
    assert set(shown) & {"twitter:b", "blog:gossip"} == set() and "twitter:a" in shown


def test_x_keeps_only_a_few_best_posts_per_person_per_day(monkeypatch):
    _wipe()
    sent = []
    monkeypatch.setattr(P.notify, "notify", lambda *a, **k: sent.append(a[1]) or 1)
    _jev(monkeypatch, {"twitter:m1": 0.95, "twitter:m2": 0.6, "twitter:m3": 0.9, "twitter:m4": 0.7, "twitter:m5": 0.55})
    P.upsert([P._item("twitter:m0", "x", ["marcus"], "@GaryMarcus：earlier today", "u", "2026-11-12")])
    posts = [P._item(f"twitter:m{i}", "x", ["marcus"], f"@GaryMarcus：take {i}", "u", "2026-11-12", popularity=i) for i in range(1, 6)]
    monkeypatch.setattr(P, "FETCHERS", {"x": lambda pool: (posts + [P._item("twitter:k", "x", ["karpathy"], "@karpathy：one post", "u", "2026-11-12")], [])})
    P.run(["x"], judge=(_gist_judge, "m"))
    visible = {r["id"] for r in db.rows("SELECT id FROM people_items WHERE json_extract(extra, '$.low') IS NULL")}
    assert visible == {"twitter:m0", "twitter:m1", "twitter:m3", "twitter:k"}
    assert sent[-1] == "名人新发声 4 条"


def test_rescreen_hides_recent_items_that_fall_short(monkeypatch):
    _wipe()
    _jev(monkeypatch, {"twitter:r1": 0.03})
    P.upsert([P._item("twitter:r1", "x", ["marcus"], "@GaryMarcus：lutnick needs to go jail.", "u", "2026-11-12"),
              P._item("twitter:r2", "x", ["demis"], "@demishassabis：AlphaGenome 2", "u", "2026-11-12"),
              P._item("news:r3", "news", ["altman"], "Altman on compute", "u", "2026-11-12")])
    hidden, errs = P.rescreen(days=2)
    assert hidden == ["twitter:r1"] and not errs
    visible = {r["id"] for r in db.rows("SELECT id FROM people_items WHERE json_extract(extra, '$.low') IS NULL")}
    assert visible == {"twitter:r2", "news:r3"}


def test_view_pins_core_long_form_and_video():
    _wipe()
    now = db.now()
    P.upsert([P._item("blog:1", "blog", ["marcus"], "Essay", "u", now),
              P._item("youtube:long", "youtube", ["dario"], "Dario interview", "u", now, seconds=3600),
              P._item("youtube:short", "youtube", ["dario"], "Dario clip", "u", now, seconds=300),
              P._item("podcast:1", "podcast", ["yanjunjie"], "访谈", "u", now),
              P._item("twitter:art", "x", ["karpathy"], "@karpathy：long read", "u", now, x_article="own"),
              P._item("twitter:plain", "x", ["karpathy"], "@karpathy：a thought", "u", now),
              P._item("news:1", "news", ["hinton"], "Hinton warns", "u", now)])
    r = P.view(days=1)
    pinned = [it["id"] for it in r["pinned"]]
    assert set(pinned) == {"blog:1", "youtube:long", "podcast:1", "twitter:art"}
    assert pinned.index("youtube:long") < pinned.index("blog:1")
    grouped = {it["id"] for g in r["groups"] for it in g["items"]}
    assert grouped == {"youtube:short", "twitter:plain", "news:1"}


def test_chinese_titled_media_about_english_speakers_is_translation():
    dean_fei = P._item("podcast:t", "podcast", ["dean", "feifei"], "直面我们的 AI 未来：Jeff Dean与李飞飞在斯坦福的对谈", "u", "")
    yan = P._item("podcast:y", "podcast", ["yanjunjie"], "MiniMax CEO闫俊杰：低推理成本就是我们的护城河", "u", "")
    en = P._item("podcast:e", "podcast", ["dean"], "Jeff Dean on Discovery Loop", "u", "")
    news = P._item("news:t", "news", ["dean"], "李飞飞对话Jeff Dean：AI 能加速科学", "u", "")
    assert P.is_translation(dean_fei) and not P.is_translation(yan) and not P.is_translation(en) and not P.is_translation(news)


def test_translations_are_dropped_and_hidden(monkeypatch):
    _wipe()
    monkeypatch.setattr(P.notify, "notify", lambda *a, **k: 1)
    P.upsert([P._item("podcast:old", "podcast", ["dean"], "Jeff Dean 谈人工智能的未来与科学发现", "u", "2026-11-10")])
    monkeypatch.setattr(P, "FETCHERS", {"podcast": lambda pool: ([P._item("podcast:new", "podcast", ["feifei"], "李飞飞最新访谈：空间智能的下一步", "u", "2026-11-10"),
                                                                 P._item("podcast:ok", "podcast", ["feifei"], "Fei-Fei Li on spatial intelligence", "u", "2026-11-10")], [])})
    judge = lambda prompt, system, model: {"text": json.dumps({"items": [{"id": r["id"], "voice": True, "gist": "一句话", "keep": True}
                                                                          for r in json.loads(prompt)]}, ensure_ascii=False)}
    P.run(["podcast"], judge=(judge, "m"))
    ids = {r["id"] for r in db.rows("SELECT id FROM people_items")}
    assert "podcast:new" not in ids and "podcast:ok" in ids
    shown = {it["id"] for it in P.view(days=30)["pinned"]} | {it["id"] for g in P.view(days=30)["groups"] for it in g["items"]}
    assert "podcast:old" not in shown and "podcast:ok" in shown


def test_notification_opens_its_own_batch(client, monkeypatch):
    _wipe()
    sent = []
    monkeypatch.setattr(P.notify, "notify", lambda *a, **k: sent.append(k["link"]) or 1)
    P.upsert([P._item("twitter:a", "x", ["sundar"], "@sundarpichai：Gemini Decision 1", "u", "2026-11-11"),
              P._item("news:a", "news", ["hinton"], "Hinton warns", "u", "2026-11-11")])
    P.summarize_and_notify()
    P.upsert([P._item("twitter:b", "x", ["karpathy"], "@karpathy：later", "u", "2026-11-11")])
    P.summarize_and_notify()
    first, second = (int(link.split("/")[3]) for link in sent)
    assert sent[0].startswith("#feed/people/batch/") and first != second
    assert [link.split("/", 4)[4] for link in sent] == ["twitter%3Aa", "twitter%3Ab"]
    r = client.get(f"/api/feed/people?batch={first}").json()
    assert [it["id"] for it in r["batch"]] == ["twitter:a", "news:a"]
    assert [it["id"] for it in client.get(f"/api/feed/people?batch={second}").json()["batch"]] == ["twitter:b"]


def test_missed_notifications_stay_until_opened(client, monkeypatch):
    _wipe()
    monkeypatch.setattr(P.notify, "notify", lambda *a, **k: 1)
    old = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
    P.upsert([P._item("twitter:k", "x", ["karpathy"], "@karpathy：game map", "u", old)])
    P.summarize_and_notify()
    P.upsert([P._item("news:h", "news", ["hinton"], "Hinton warns", "u", db.now())])
    P.summarize_and_notify()
    r = client.get("/api/feed/people?days=1").json()
    assert "twitter:k" not in {it["id"] for g in r["groups"] for it in g["items"]}
    assert [it["id"] for it in r["unseen"]] == ["news:h", "twitter:k"]
    first = r["unseen"][1]["batch"]
    assert client.post("/api/feed/people/seen", json={"batches": [first]}).status_code == 200
    assert [it["id"] for it in client.get("/api/feed/people?days=1").json()["unseen"]] == ["news:h"]
    db.execute("UPDATE people_items SET first_seen=? WHERE id='news:h'", [(datetime.now() - timedelta(days=4)).isoformat(timespec="seconds")])
    assert client.get("/api/feed/people?days=1").json()["unseen"] == []


def test_view_marks_items_already_deep_read():
    _wipe()
    P.upsert([P._item("blog:1", "blog", ["marcus"], "Essay", "https://garymarcus.substack.com/p/x", db.today()),
              P._item("podcast:1", "podcast", ["amasad"], "Talk", "https://podcasts.apple.com/x", db.today(), audio="https://cdn/a.mp3"),
              P._item("news:1", "news", ["hinton"], "Hinton warns", "https://news/x", db.today())])
    done = db.insert("learn_items", {"kind": "article", "url": "https://garymarcus.substack.com/p/x", "status": "done", "created_at": db.now()})
    running = db.insert("learn_items", {"kind": "video", "url": "https://cdn/a.mp3", "status": "running", "created_at": db.now()})
    r = P.view(days=1)
    items = {it["id"]: it for it in r["pinned"] + [i for g in r["groups"] for i in g["items"]]}
    assert items["blog:1"]["learn"] == {"id": done, "status": "done"}
    assert items["podcast:1"]["learn"] == {"id": running, "status": "running"}
    assert "learn" not in items["news:1"]

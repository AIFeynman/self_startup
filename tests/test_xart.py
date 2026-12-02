import json

import pytest

from app import db


@pytest.fixture()
def x(client):
    from app.modules import _xart
    _xart.init()
    db.execute("DELETE FROM x_art")
    yield _xart
    db.execute("DELETE FROM x_art")


def _row(x, tid, **kw):
    cols = {"id": tid, "user": "u", "views": 0, "likes": 0, "day": "2026-11-29", "stage": "titled", "title": "t", "preview": "p",
            "text": "正文" * 200, "n": 400, "rel": "", "updated": db.now(), **kw}
    db.execute(f"INSERT INTO x_art ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", list(cols.values()))


def test_growth_articles_enter_the_library(x, monkeypatch):
    _row(x, "1", title="A Masterclass On The Psychology Behind Addictive Storytelling")
    _row(x, "2", title="My cat")
    monkeypatch.setattr(x.pl, "chat", lambda s, u, module: (json.dumps(
        [{"id": "1", "rel": "growth", "why": "短视频叙事"}, {"id": "2", "rel": "none", "why": "无关"}]), None))
    st = x.relevance()
    assert st["growth"] == 1 and st["none"] == 1
    assert db.row("SELECT stage, rel FROM x_art WHERE id='1'") == {"stage": "rel", "rel": "growth"}
    assert db.row("SELECT stage FROM x_art WHERE id='2'")["stage"] == "drop_rel"
    assert "growth" in x.DOMAINS


def test_hot_dropped_articles_are_rejudged_once(x):
    _row(x, "hot", stage="drop_rel", rel="none", views=1_700_000)
    _row(x, "liked", stage="drop_rel", rel="none", views=5000, likes=3000)
    _row(x, "cold", stage="drop_rel", rel="none", views=5000, likes=10)
    _row(x, "done", stage="drop_rel", rel="none", views=1_700_000, rejudge=1)
    assert x.revive() == {"revived": 2}
    assert {r["id"]: r["stage"] for r in db.rows("SELECT id, stage FROM x_art")} == \
        {"hot": "titled", "liked": "titled", "cold": "drop_rel", "done": "drop_rel"}
    db.execute("UPDATE x_art SET stage='drop_rel'")
    assert x.revive() == {"revived": 0}


def test_hot_sweep_refreshes_counts_of_already_dropped_articles(x, monkeypatch):
    _row(x, "9", stage="drop_rel", rel="none", views=7744, likes=127)
    seen = []

    def fake_get(c, url, params, headers=None, tries=4):
        seen.append(params["q"])
        return {"tweets": [{"id": "9", "likeCount": 26000, "viewCount": 1_700_000, "author": {"userName": "tuanle", "followers": 9000},
                            "createdAt": "Sun Nov 29 17:35:00 +0000 2026"}], "has_more": False}
    monkeypatch.setattr(x, "_get", fake_get)
    st = x.hot_sweep(now=1796155610)
    assert st["found"] == 1 and all(f"min_faves:{x.HOT_FAVES}" in q for q in seen)
    assert db.row("SELECT views, likes FROM x_art WHERE id='9'") == {"views": 1_700_000, "likes": 26000}
    assert x.revive() == {"revived": 1}

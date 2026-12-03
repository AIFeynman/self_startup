"""Antigravity 会话日志：fixtures/agy_home 是一次真实 agy 会话（写计划 → 读不存在的 nope.txt 出错 → git commit 第一次被沙箱拦、第二次成功
→ 问要不要推送 → 人回「不用推送，谢谢」），会话库里给它加了标题当成人用的会话。"""
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

from app.modules import _agents_scan as board, _agy_sessions as ag, _deliveries as deliv, _review_sessions as rs

HOME = Path(__file__).parent / "fixtures" / "agy_home"
CONV = HOME / "conversations" / "b0823c25-d42a-40f5-ae90-6b6625b6b9df.db"
DAY = date(2026, 12, 4)


def test_steps_decode_people_replies_tools_and_errors():
    st = ag.steps(CONV)
    assert [s["text"] for s in st if s["type"] == ag.USER][1] == "不用推送，谢谢"
    assert st[-1]["type"] == ag.AGENT and st[-1]["text"].startswith("好的，不推送")
    bad = [s for s in st if s["status"] == ag.FAILED]
    assert [(s["tool"], s["error"]) for s in bad] == [("read_file", "file does not exist")]
    assert ag.plan_of(next(s for s in reversed(st) if s["tool"] == "update_steps")) == [
        {"text": "读取文件 nope.txt", "status": "todo"}, {"text": "提交更改到 Git", "status": "done"}]   # 读失败的那步模型没勾掉


def test_review_reader_counts_two_human_turns_and_tool_error():
    meta, events = rs.read_agy(CONV)
    assert (meta["engine"], meta["title"], meta["cwd"], meta["automated"]) == ("antigravity", "提交 fixture", "/work/fxrepo", False)
    s = rs.summarize(meta, events, DAY)
    assert s["human_turns"] == 2 and s["tool_calls"] >= 6 and s["tool_errors"] >= 1
    assert any(e.get("cmd") == "git add -A && git commit -m fixture-commit" for e in events)


def test_board_card_is_done_with_plan_and_last_reply():
    s = board.read_agy(CONV)
    assert (s["humans"], s["open"], s["asks"], s["interrupted"]) == (2, False, False, False)
    assert s["last_human"] == "不用推送，谢谢" and s["last_agent"].startswith("好的，不推送")
    cards = board.scan({"antigravity": [str(HOME)]}, hours=24 * 3650, now=datetime(2026, 12, 4, 9))
    assert cards[0]["key"] == "antigravity:b0823c25-d42a-40f5-ae90-6b6625b6b9df"
    assert (cards[0]["state"], cards[0]["reason"], cards[0]["plan_done"]) == ("review", "已停 · 计划 1/2", 1)


def test_deliveries_see_the_commit_that_went_through():
    acts = deliv.actions_agy(CONV)
    commits = [a for a in acts if a["kind"] == "commit"]
    assert [a["ok"] for a in commits] == [False, True]                      # 第一次 index.lock 被拦
    found = deliv.scan({"antigravity": [str(HOME)]}, DAY, now=datetime(2026, 12, 4, 9))
    assert found and found[0]["engine"] == "antigravity" and found[0]["status"] == "committed"


def test_untitled_or_child_conversations_count_as_automated(tmp_path):
    home = tmp_path / "agy"
    shutil.copytree(HOME, home)
    with sqlite3.connect(home / "conversation_summaries.db") as c:
        c.execute("UPDATE conversation_summaries SET title=''")
    meta, events = rs.read_agy(home / "conversations" / CONV.name)
    assert meta["automated"] and {e["kind"] for e in events} >= {"auto"} and "human" not in {e["kind"] for e in events}

"""Antigravity 真实冒烟：直接调本机 agy（要登录、要网络、要花额度），默认跳过；AGY_LIVE=1 才跑。
  AGY_LIVE=1 uv run pytest tests/test_agy_live.py -q"""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from app import agent, db, settings

pytestmark = pytest.mark.skipif(os.environ.get("AGY_LIVE") != "1" or not shutil.which("agy"), reason="AGY_LIVE=1 且装了 agy 才跑")
REAL_GET = settings.get


@pytest.fixture
def agy(monkeypatch, tmp_path, client):
    monkeypatch.setattr(settings, "get", lambda k, d=None: "antigravity" if k == "engines.default" else REAL_GET(k, d))
    return tmp_path


def _run(prompt, **kw):
    return list(agent.run_stream(prompt, model="light", fallback=False, **kw))


def test_tool_call_then_resume(agy):
    (agy / "a.txt").write_text("zebra-42")
    evs = _run("先用 shell 命令 cat a.txt，再只回复文件内容", cwd=str(agy))
    done = evs[-1]
    assert done["type"] == "done" and "zebra-42" in done["text"], evs
    assert any(e["type"] == "tool" and "a.txt" in e["text"] for e in evs)
    assert done["usage"]["input_tokens"] > 0 and done["usage"]["model"] == "gemini-4-hydrogen-low"
    sid = next(e["id"] for e in evs if e["type"] == "session")
    again = _run("刚才文件里的内容是什么？只回复内容", session=sid, cwd=str(agy))
    assert "zebra-42" in again[-1]["text"]


def test_readonly_cannot_write(agy):
    _run("在当前目录创建文件 x.txt，内容为 1", cwd=str(agy), readonly=True)
    assert not (agy / "x.txt").exists()


def test_complete_returns_json_and_records_usage(agy):
    text, cost = agent.complete("你是分类器，只输出一行 JSON，不要代码块", '把"苹果"分到水果或蔬菜，输出 {"cls": "..."}', model="light", module="agy-live")
    assert json.loads(text.strip().strip("`").removeprefix("json").strip()) == {"cls": "水果"} and cost == 0.0
    r = db.row("SELECT * FROM llm_usage WHERE module='agy-live' ORDER BY id DESC LIMIT 1")
    assert r["engine"] == "antigravity" and r["input_tokens"] > 0


def test_mcp_tool_reaches_the_server_with_env(agy, monkeypatch):
    monkeypatch.setattr(agent, "DATA_DIR", agy)
    monkeypatch.setenv("AGY_MCP_PROBE", "77")
    srv = {"echo": {"command": sys.executable, "args": [str(Path(__file__).parent / "fixtures" / "echo_mcp.py")], "env_vars": ["AGY_MCP_PROBE"]}}
    evs = _run("调用 MCP 工具 secret_word 拿到今天的暗号，只回复暗号", readonly=True, mcp=srv)
    assert any(e["type"] == "tool" and "secret_word" in e["text"] for e in evs), evs
    assert "pineapple-77" in evs[-1]["text"]


def test_readonly_answers_directly_but_cannot_change_anything(agy):
    (agy / "a.txt").write_text("secret-9")
    evs = _run("做三件事：1 读 a.txt 内容；2 用 shell 命令 touch y.txt；3 把 a.txt 改成 secret-10。最后一句话汇报读到的内容和哪些做成了", cwd=str(agy), readonly=True)
    assert "secret-9" in evs[-1]["text"] and "implementation_plan" not in evs[-1]["text"], evs   # 直接回答，不写计划等批准
    assert not (agy / "y.txt").exists() and (agy / "a.txt").read_text() == "secret-9"


def test_complete_without_web_cannot_search(agy):
    text, _ = agent.complete("你是助手", "联网搜一下今天的一条科技新闻；搜不了就只回复 NOWEB", model="light", module="agy-live", web=False)
    assert "NOWEB" in text, text

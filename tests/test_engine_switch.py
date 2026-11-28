"""引擎开关：engines.default 切 claude / codex，档位（light / standard / strong）按引擎换成对应模型。"""
import json
from types import SimpleNamespace

import pytest

from app import agent, db, jobs, settings, usage

REAL_GET = settings.get


def use(monkeypatch, engine: str, **over):
    vals = {"engines.default": engine, **over}
    monkeypatch.setattr(settings, "get", lambda k, d=None: vals[k] if k in vals else REAL_GET(k, d))


def test_tiers_map_to_each_engines_model(monkeypatch):
    use(monkeypatch, "codex")
    assert [agent.model_for(t, "claude") for t in ("light", "standard", "strong")] == ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]
    assert [agent.model_for(t, "codex") for t in ("light", "standard", "strong")] == ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol"]
    assert agent.model_for("", "codex") == "gpt-6.2-sol" and agent.model_for("", "claude") == "claude-opus-5-5"   # 没写档位 = 强档
    assert agent.model_for("light") == "gpt-6-luna"                                                               # 不写引擎 = 开关选的引擎


def test_commands_carry_the_mapped_model(monkeypatch):
    use(monkeypatch, "codex")
    c = agent._claude_cmd("p", "", "", [], "light")
    assert c[c.index("--model") + 1] == "claude-haiku-5-5"
    x = agent._codex_cmd("p", "", "", [], "/tmp", model="standard")
    assert x[x.index("-m") + 1] == "gpt-6.1-terra"
    assert "--ignore-user-config" in x and 'approval_policy="never"' in x and 'web_search="live"' in x   # 不吃用户 config.toml 里的全放开沙箱和插件
    ro = agent._codex_cmd("p", "", "", [], "/tmp", readonly=True, model="strong")
    assert ro[ro.index("-s") + 1] == "read-only" and ro[ro.index("-m") + 1] == "gpt-6.2-sol"


def test_codex_gets_mcp_servers_as_config(monkeypatch):
    use(monkeypatch, "codex")
    x = agent._codex_cmd("p", "", "", [], "/tmp", readonly=True, mcp={"voice_search": {"command": "/py", "args": ["-m", "app.x"], "env": {"PYTHONPATH": "/r"}}})
    assert 'mcp_servers.voice_search.command="/py"' in x and 'mcp_servers.voice_search.args=["-m", "app.x"]' in x
    assert 'mcp_servers.voice_search.env={PYTHONPATH="/r"}' in x
    assert 'mcp_servers.voice_search.default_tools_approval_mode="approve"' in x   # 否则 approval_policy=never 会把工具调用直接拒掉


def test_mcp_env_vars_pass_through_names_only(monkeypatch):
    use(monkeypatch, "codex")
    for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy", "DEEPSEEK_API_BASE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-x")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    srv = {"s": {"command": "/py", "args": [], "env_vars": ["DEEPSEEK_API_KEY", "DEEPSEEK_API_BASE"]}}
    x = agent._codex_cmd("p", "", "", [], "/tmp", readonly=True, mcp=srv)
    assert 'mcp_servers.s.env_vars=["DEEPSEEK_API_KEY", "HTTPS_PROXY"]' in x       # 只传变量名、只传有的（没设的 BASE 不传），代理一起传
    assert "sk-x" not in " ".join(x)
    c = agent._claude_cmd("p", "", "", [], "light", True, srv)
    assert "env_vars" not in c[c.index("--mcp-config") + 1]                         # Claude 本来就继承环境变量，它也不认这个字段


def test_run_stream_follows_the_switch_and_records_model(monkeypatch):
    use(monkeypatch, "codex")
    seen = []

    def fake_run(eng, cmd, cwd, on_proc=None, proc=None):
        seen.append((eng, cmd))
        yield {"type": "text", "text": "好"}
        yield {"type": "done", "text": "好", "engine": eng, "usage": usage.empty()}
    monkeypatch.setattr(agent, "_run", fake_run)
    monkeypatch.setattr(agent, "available", lambda e: True)
    done = [e for e in agent.run_stream("hi", model="light") if e["type"] == "done"][0]
    assert seen[0][0] == "codex" and seen[0][1][seen[0][1].index("-m") + 1] == "gpt-6-luna"
    assert done["usage"]["model"] == "gpt-6-luna"
    use(monkeypatch, "claude")
    list(agent.run_stream("hi", model="light"))
    assert seen[-1][0] == "claude" and seen[-1][1][seen[-1][1].index("--model") + 1] == "claude-haiku-5-5"


CODEX_OUT = "\n".join(json.dumps(x) for x in [
    {"type": "thread.started", "thread_id": "t1"},
    {"type": "item.completed", "item": {"type": "agent_message", "text": "先看看"}},
    {"type": "item.completed", "item": {"type": "agent_message", "text": '{"ok": 1}'}},
    {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 40, "output_tokens": 7}}])


def test_complete_on_codex_returns_last_message_and_records_usage(client, monkeypatch):
    use(monkeypatch, "codex")
    calls = []
    monkeypatch.setattr(agent.subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw)) or SimpleNamespace(stdout=CODEX_OUT, stderr="", returncode=0))
    text, cost = agent.complete("你是标注器", "标这条", model="light", module="paper", web=True)
    assert (text, cost) == ('{"ok": 1}', 0.0)
    cmd, kw = calls[0]
    assert cmd[0] == "codex" and cmd[cmd.index("-m") + 1] == "gpt-6-luna" and "read-only" in cmd and 'web_search="live"' in cmd
    assert "你是标注器" in kw["input"] and "标这条" in kw["input"]
    r = db.row("SELECT * FROM llm_usage ORDER BY id DESC LIMIT 1")
    assert (r["module"], r["engine"], r["model"], r["input_tokens"], r["cache_read"], r["output_tokens"]) == ("paper", "codex", "gpt-6-luna", 60, 40, 7)
    agent.complete("s", "u", model="light", module="paper")
    assert 'web_search="disabled"' in calls[-1][0]


def test_complete_on_claude_checks_local_login(client, monkeypatch):
    use(monkeypatch, "claude")
    out = {"result": "答", "total_cost_usd": 0.01, "usage": {}, "modelUsage": {"claude-haiku-5-5": {"provider": "firstParty"}}}
    calls = []
    monkeypatch.setattr(agent.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or SimpleNamespace(stdout=json.dumps(out), stderr="", returncode=0))
    assert agent.complete("s", "u", model="light", module="engine-test") == ("答", 0.01)
    assert calls[0][calls[0].index("--model") + 1] == "claude-haiku-5-5" and calls[0][calls[0].index("--tools") + 1] == ""
    out["modelUsage"] = {"claude-haiku-5-5": {"provider": "openrouter"}}
    with pytest.raises(RuntimeError, match="本机登录"):
        agent.complete("s", "u", model="light", module="engine-test")


def test_jobs_keep_the_tier_so_the_engine_decides_the_model(client, monkeypatch):
    use(monkeypatch, "codex")
    monkeypatch.setattr(jobs, "kick", lambda: None)
    jid = jobs.submit("intel", "p", tier="standard")
    assert db.row("SELECT model FROM jobs WHERE id=?", [jid])["model"] == "standard"
    use(monkeypatch, "codex", module_tiers={"learn": "standard", "talk": "strong"})
    assert agent.module_tier("talk") == "strong" and agent.module_tier("plan") == ""


def test_codex_reconnect_notice_is_not_an_error():
    evs = agent._parse_codex({"type": "error", "message": "Reconnecting... 2/5 (stream disconnected before completion: Connection refused (os error 61))"})
    assert [e["type"] for e in evs] == ["tool"] and "重连" in evs[0]["text"]
    assert agent._parse_codex({"type": "error", "message": "quota exceeded"})[0]["type"] == "error"

"""引擎开关：engines.default 切 claude / codex，档位（light / standard / strong）按引擎换成对应模型。"""
import json
import sys
from pathlib import Path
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


AGY_OUT = (Path(__file__).parent / "fixtures" / "agy_stream.jsonl").read_text()   # 真实 agy -p --output-format stream-json 录下来的（先 cat a.txt 再回答）


def test_antigravity_tiers_and_commands(monkeypatch):
    use(monkeypatch, "antigravity")
    assert [agent.model_for(t) for t in ("light", "standard", "strong")] == ["gemini-4-hydrogen-low", "gemini-4-hydrogen-medium", "gemini-4-neon-high"]
    x = agent._agy_cmd("问题", "系统", "", ["/d"], model="light")
    assert x[0] == "agy" and x[x.index("--model") + 1] == "gemini-4-hydrogen-low" and x[x.index("--output-format") + 1] == "stream-json"
    assert "系统" in x[x.index("-p") + 1] and "问题" in x[x.index("-p") + 1] and x[x.index("--add-dir") + 1] == "/d"
    assert "--mode" not in x and "--settings" not in x
    ro = agent._agy_cmd("问题", "系统", "c1", [], readonly=True)
    assert ro[ro.index("--conversation") + 1] == "c1"
    assert ro[ro.index("-p") + 1] == "问题"                                                    # 续聊不再重复系统提示


def test_antigravity_stream_parses_text_tools_session_and_usage(monkeypatch):
    use(monkeypatch, "antigravity")
    proc = SimpleNamespace(stdout=iter(AGY_OUT.splitlines()), stderr=None, returncode=0, wait=lambda: 0)
    evs = list(agent._read("antigravity", proc, agent._parser("antigravity")))
    assert evs[0] == {"type": "session", "id": "666b394d-edb9-4053-ac42-d32fab09ea4e"}
    assert [e["text"] for e in evs if e["type"] == "text"] == ["hi"]
    assert [e["text"] for e in evs if e["type"] == "tool"] == ["run_command: cat a.txt"]
    done = evs[-1]
    assert done["type"] == "done" and done["text"] == "hi" and done["engine"] == "antigravity"
    assert (done["usage"]["input_tokens"], done["usage"]["cache_read"], done["usage"]["output_tokens"]) == (34739, 30456, 166)   # 思考 token 算输出


def test_antigravity_failed_result_is_an_error():
    p = agent._parser("antigravity")
    evs = p({"event": "result", "result": {"status": "ERROR", "error": {"message": "quota"}, "response": ""}})
    assert evs[0]["type"] == "error" and "quota" in evs[0]["text"]


def test_fallback_order_covers_all_three_engines(monkeypatch):
    use(monkeypatch, "antigravity")
    tried = []

    def fake_run(eng, cmd, cwd, on_proc=None, proc=None):
        tried.append(eng)
        yield {"type": "error", "text": "boom", "fatal": True}
    monkeypatch.setattr(agent, "_run", fake_run)
    monkeypatch.setattr(agent, "available", lambda e: True)
    list(agent.run_stream("hi"))
    assert tried == ["antigravity", "claude", "codex"]


def test_antigravity_home_carries_mcp_and_deny_hooks(monkeypatch, tmp_path):
    use(monkeypatch, "antigravity")
    monkeypatch.setattr(agent, "DATA_DIR", tmp_path)
    srv = {"voice_search": {"command": "/py", "args": ["-m", "app.x"], "env": {"PYTHONPATH": "/r"}, "env_vars": ["DEEPSEEK_API_KEY"]}}
    assert agent._agy_home(None, readonly=False, web=True) == ""                                  # 普通写任务不用插件目录
    home = agent._agy_home(srv, readonly=True, web=True)
    assert home == agent._agy_home(srv, readonly=True, web=True) and home != agent._agy_home(srv, readonly=True, web=False)
    plugin = Path(home) / ".agents/plugins/platform"
    assert json.loads((plugin / "mcp_config.json").read_text()) == {"mcpServers": {"voice_search": {"command": "/py", "args": ["-m", "app.x"], "env": {"PYTHONPATH": "/r"}}}}
    hooks = json.loads((plugin / "hooks.json").read_text())
    matchers = [e["matcher"] for h in hooks.values() for e in h["PreToolUse"]]
    assert len(matchers) == 1 and "run_command" in matchers[0] and "write_file" in matchers[0] and "search_web" not in matchers[0]
    noweb = json.loads((Path(agent._agy_home(None, readonly=False, web=False)) / ".agents/plugins/platform/hooks.json").read_text())
    assert [e["matcher"] for h in noweb.values() for e in h["PreToolUse"]] == ["search_web|read_url_content"]


def test_antigravity_readonly_and_mcp_command(monkeypatch, tmp_path):
    use(monkeypatch, "antigravity")
    monkeypatch.setattr(agent, "DATA_DIR", tmp_path)
    srv = {"voice_search": {"command": "/py", "args": []}}
    x = agent._agy_cmd("p", "", "", [], readonly=True, mcp=srv)
    perms = json.loads(x[x.index("--settings") + 1])["permissions"]
    assert perms == {"allow": ["mcp(platform_voice_search/*)"], "deny": ["command(*)", "write_file(*)"]} and "--mode" not in x
    seen = []
    monkeypatch.setattr(agent, "_run", lambda eng, cmd, cwd, on_proc=None, proc=None: seen.append((cmd, cwd)) or iter([]))
    monkeypatch.setattr(agent, "available", lambda e: True)
    list(agent.run_stream("hi", readonly=True, mcp=srv, cwd="/work", fallback=False))
    cmd, cwd = seen[0]
    assert cwd == agent._agy_home(srv, readonly=True, web=True) and cmd[cmd.index("--add-dir") + 1] == "/work"   # 在插件目录里跑，原目录照样能读


def test_every_codex_run_skips_plugin_and_skill_downloads(monkeypatch):
    use(monkeypatch, "codex")
    for cmd in (agent._codex_cmd("p", "", "", [], "/tmp"), agent._codex_cmd("p", "", "s1", [], "/tmp")):
        assert 'features.plugins=false' in cmd and 'features.apps=false' in cmd and 'features.skill_search=false' in cmd
        assert "skills.include_instructions=false" in cmd                    # 用户的 skills 清单（~1.7 万字）不进每次调用


def test_claude_complete_loads_no_mcp_servers(client, monkeypatch):
    use(monkeypatch, "claude")
    out = {"result": "答", "total_cost_usd": 0, "usage": {}, "modelUsage": {"claude-haiku-5-5": {"provider": "firstParty"}}}
    calls = []
    monkeypatch.setattr(agent.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or SimpleNamespace(stdout=json.dumps(out), stderr="", returncode=0))
    agent.complete("s", "u", model="light", module="engine-test")
    assert "--strict-mcp-config" in calls[0]


@pytest.fixture
def fake_server(monkeypatch):
    monkeypatch.setattr(agent, "CODEX_SERVER_CMD_REAL", agent._codex_server_cmd, raising=False)
    monkeypatch.setattr(agent, "_codex_server_cmd", lambda: [sys.executable, str(Path(__file__).parent / "fixtures" / "fake_app_server.py")])
    agent.CODEX_SERVER.stop()
    agent.CODEX_SERVER.starts = 0
    yield agent.CODEX_SERVER
    agent.CODEX_SERVER.stop()


def test_codex_complete_reuses_one_server_and_keeps_parallel_answers_apart(client, fake_server, monkeypatch):
    use(monkeypatch, "codex")
    from concurrent.futures import ThreadPoolExecutor
    qs = [f"问题{i}" + (" SLOW" if i % 2 else "") for i in range(6)]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda q: agent.complete("答：", q, model="light", module="paper"), qs))
    assert [t for t, _ in res] == ["答：" + q for q in qs]                       # 并发的回答不串
    assert fake_server.starts == 1                                                # 一个进程答完全部
    r = db.row("SELECT * FROM llm_usage WHERE module='paper' ORDER BY id DESC LIMIT 1")
    assert (r["engine"], r["model"], r["input_tokens"], r["cache_read"], r["output_tokens"]) == ("codex", "gpt-6-luna", 60, 40, 7)


def test_codex_server_failed_turn_raises_and_dead_server_restarts(client, fake_server, monkeypatch):
    use(monkeypatch, "codex")
    with pytest.raises(RuntimeError, match="boom"):
        agent.complete("s", "FAIL", model="light", module="paper")
    with pytest.raises(RuntimeError, match="退出"):
        agent.complete("s", "DIE", model="light", module="paper")
    assert agent.complete("答：", "好", model="light", module="paper")[0] == "答：好"   # 下一次自动重起
    assert fake_server.starts == 2


def test_codex_server_is_text_only_and_each_call_brings_its_own_system_model_and_web(client, fake_server, monkeypatch):
    use(monkeypatch, "codex")
    cmd = agent.CODEX_SERVER_CMD_REAL()
    assert cmd[1] == "app-server" and "features.shell_tool=false" in cmd and "features.plugins=false" in cmd
    assert "include_environment_context=false" in cmd and "skills.include_instructions=false" in cmd and "-m" not in cmd
    text, _ = agent.complete("你是标注器", "ECHO", model="light", module="paper", web=True)
    assert json.loads(text[len("你是"):]) == {"model": "gpt-6-luna", "base": "你是标注器", "web": "live", "sandbox": "read-only", "ephemeral": True}
    assert json.loads(agent.complete("s", "ECHO", model="light", module="paper")[0][1:])["web"] == "disabled"


@pytest.fixture
def fake_agy(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "DATA_DIR", tmp_path)
    real = agent._agy_stream_cmd
    monkeypatch.setattr(agent, "_agy_stream_cmd", lambda *a: [sys.executable, str(Path(__file__).parent / "fixtures" / "fake_agy_stream.py")])
    monkeypatch.setattr(agent, "AGY_STREAM_REAL", real, raising=False)
    agent.AGY_POOL.stop()
    agent.AGY_POOL.starts = 0
    yield agent.AGY_POOL
    agent.AGY_POOL.stop()


def test_agy_stream_cmd_is_lean_readonly_and_offline(monkeypatch, tmp_path, fake_agy):
    use(monkeypatch, "antigravity")
    cmd = agent.AGY_STREAM_REAL("light", "/w")
    assert cmd[0] == "agy" and cmd[-1] == "--print=" and cmd[cmd.index("--input-format") + 1] == "stream-json"
    assert cmd[cmd.index("--agent") + 1] == "lean" and "--disable-slash-commands" in cmd and cmd[cmd.index("--model") + 1] == "gemini-4-hydrogen-low"
    assert "write_file(*)" in cmd[cmd.index("--settings") + 1] and cmd[cmd.index("--add-dir") + 1] == "/w"


def test_agy_complete_reuses_processes_counts_each_turn_and_keeps_parallel_answers_apart(client, fake_agy, monkeypatch):
    use(monkeypatch, "antigravity")
    from concurrent.futures import ThreadPoolExecutor
    qs = [f"问题{i}" + (" SLOW" if i % 2 else "") for i in range(8)]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda q: agent.complete("你是标注器", q, model="light", module="agypool"), qs))
    assert [t for t, _ in res] == ["答:" + q for q in qs]
    assert 1 <= fake_agy.starts <= 4
    rows = db.rows("SELECT * FROM llm_usage WHERE module='agypool'")
    assert len(rows) == 8 and {r["engine"] for r in rows} == {"antigravity"}
    assert sum(r["input_tokens"] for r in rows) == 1000 * fake_agy.starts + 100 * (8 - fake_agy.starts)   # 每轮记增量，不重复记累计
    assert sum(r["cache_read"] for r in rows) == 900 * (8 - fake_agy.starts)


def test_agy_later_turns_say_the_task_is_independent_and_carry_their_own_system(client, fake_agy, monkeypatch):
    use(monkeypatch, "antigravity")
    first = agent.complete("系统甲", "ECHO 一", model="light", module="paper")[0]
    second = agent.complete("系统甲", "ECHO 二", model="light", module="paper")[0]
    assert first.startswith("系统甲") and "独立" not in first
    assert "独立任务" in second and "系统甲" in second and second.endswith("ECHO 二") and fake_agy.starts == 1
    other = agent.complete("系统乙", "ECHO 三", model="light", module="paper")[0]
    assert "独立" not in other and fake_agy.starts == 2                                # 别的任务不进同一个进程


def test_agy_pool_never_runs_more_than_max_processes(client, fake_agy, monkeypatch):
    use(monkeypatch, "antigravity")
    for i in range(7):
        agent.complete(f"系统{i}", "x", model="light", module="paper")
    assert sum(len(ws) for ws in fake_agy.idle.values()) <= agent._AgyPool.MAX_PROCS


def test_agy_process_retires_after_max_turns_and_restarts_after_failure(client, fake_agy, monkeypatch):
    use(monkeypatch, "antigravity")
    monkeypatch.setattr(agent._AgyPool, "MAX_TURNS", 2)
    for q in ("a", "b", "c"):
        agent.complete("s", q, model="light", module="paper")
    assert fake_agy.starts == 2
    with pytest.raises(RuntimeError, match="boom"):
        agent.complete("s", "FAIL", model="light", module="paper")
    with pytest.raises(RuntimeError, match="退出"):
        agent.complete("s", "DIE", model="light", module="paper")
    assert agent.complete("s", "好", model="light", module="paper")[0] == "答:好"

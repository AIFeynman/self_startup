"""调用本地 Agent CLI：Claude Code / Codex / Antigravity（agy），由设置 engines.default 切换，其余做备选。
模型按档位写（light / standard / strong），每个引擎在 engines.<引擎>.models 里把档位对应到自己的模型。

run_stream() 产出统一事件：
    {"type": "session", "id": "..."}      引擎侧会话 id（用于续聊）
    {"type": "text", "text": "..."}       助手文本（整段）
    {"type": "delta", "text": "..."}      还在生成的片段（只读板块才有），随后的 text 是这一段的完整内容
    {"type": "tool", "text": "..."}       工具调用摘要
    {"type": "error", "text": "..."}
    {"type": "done", "text": 最终文本, "engine": "claude|codex|antigravity"}
所选引擎启动失败或报错时按 ENGINES 顺序回退到其它引擎（仅新会话）；启动器/网络的瞬时故障先重试同一引擎。
"""
from __future__ import annotations

import atexit
import hashlib
import json
import logging
import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Iterator

from . import settings, usage
from .db import DATA_DIR, ROOT

log = logging.getLogger(__name__)

API_BASE = os.environ.get("SELF_STARTUP_API") or f"http://127.0.0.1:{os.environ.get('PORT', '8780')}"

FETCH_RULE = """读网页原文时：
- 直连 401 / 402 / 403 / 429、超时、证书错误或只拿到空壳，都不算读不到：改读 `https://r.jina.ai/<原链接>`（WebFetch 或 curl；环境变量 JINA_API_KEY 有值时 curl 加 `-H "Authorization: Bearer $JINA_API_KEY"`）。X 帖子先试 `https://api.fxtwitter.com/<用户>/status/<id>`。
- 404 或 Jina 显示页面不存在（如 Nothing to see here）：说明链接失效，换抓法没用，去搜官方站的新地址和其它一手来源。
- 都试过仍拿不到，才写没读到，并写清试了哪些办法、缺了什么内容。"""

PLATFORM_GUIDE = f"""
你运行在「本地学习平台」中，作为某个板块的对话 Agent。平台 HTTP API：{API_BASE}
- 读写平台数据用 curl 调 API（JSON），例如：curl -s {API_BASE}/api/plan/day
- 所有接口列表：curl -s {API_BASE}/openapi.json | python3 -c 'import json,sys;[print(m.upper(),p) for p,v in json.load(sys.stdin)["paths"].items() for m in v]'
- 用户要求修改数据时直接调用接口完成并简述结果；只是讨论时不要写数据。
- 本地知识库（只读 markdown，自动同步）：{DATA_DIR / "kb"}。先读 INDEX.md；按日期看 daily/、按主题看 tags/；
  关键词检索用 curl -s "{API_BASE}/api/kb/search?q=关键词" 或 rg；先看 frontmatter 的 summary 再决定读哪几个文件。
  引用知识库文件写成站内链接 [标题](#kb/doc/<相对 kb 目录的路径>)，不要写 file:// 或绝对路径（页面里点不开）。
  回答涉及用户过往记录、学习、调研时，先查知识库。
- 提交后台任务（深读、学习计划、调研等）后不要 sleep / 轮询等结果：说明已提交、大概多久、在哪看，然后结束本轮。
  任务完成后平台会自动把结果回帖到这个对话并通知用户。
- 默认中文回答，简洁、具体，不要过度设计。
""".strip() + "\n" + FETCH_RULE


READONLY_TOOLS = ["Read", "Glob", "Grep", "WebSearch", "WebFetch"]
CODEX_MCP_KEYS = ("env_vars", "tool_timeout_sec")  # 只有 Codex 认的 MCP 配置项


def _skill_text(module: str) -> str:
    p = ROOT / "skills" / module / "SKILL.md"
    return p.read_text("utf-8") if p.exists() else ""


def build_system(module: str, context: str = "") -> str:
    parts = [PLATFORM_GUIDE, _skill_text(module)]
    if context:
        parts.append("## 当前数据快照\n" + context)
    return "\n\n".join(p for p in parts if p)


def available(engine: str) -> bool:
    cfg = settings.get(f"engines.{engine}", {}) or {}
    return bool(shutil.which(cfg.get("bin", engine)))


TIERS = ("light", "standard", "strong")
ENGINES = ("claude", "codex", "antigravity")


def default_engine() -> str:
    return settings.get("engines.default", "claude")


def model_for(tier: str, engine: str = "") -> str:
    """档位 → 这个引擎的模型；空 = 引擎的默认档（engines.<引擎>.models.default）。传的不是档位名就当具体模型原样用。"""
    models = settings.get(f"engines.{engine or default_engine()}.models", {}) or {}
    tier = tier or models.get("default") or "strong"
    return str(models.get(tier) or ("" if tier in TIERS else tier))


def module_tier(module: str) -> str:
    """板块的默认档位（设置 module_tiers.<板块>）；空 = 引擎默认档。"""
    return str((settings.get("module_tiers", {}) or {}).get(module) or "")


def _claude_cmd(prompt: str, system: str, session: str, add_dirs: list[str], model: str = "", readonly: bool = False, mcp: dict | None = None) -> list[str]:
    cfg = settings.get("engines.claude", {})
    cmd = [cfg.get("bin", "claude"), "-p", prompt, "--output-format", "stream-json", "--verbose"]
    if session:
        cmd += ["--resume", session]
    if system:
        cmd += ["--append-system-prompt", system]
    cmd += ["--model", model_for(model, "claude")]
    if readonly:  # 只读板块工具只留这几个（子 Agent、Bash 都不给，curl 能调写接口）；回复要快，边生成边出字，也不加载用不上的 MCP
        cmd += ["--tools", ",".join(READONLY_TOOLS), "--allowedTools", *READONLY_TOOLS, *[f"mcp__{name}" for name in mcp or {}],
                "--include-partial-messages", "--strict-mcp-config"]
        # 只读会话不改仓库：用户级 Stop hook（finish_check）会因仓库里别人留下的未推送提交拦下回复
        cmd += ["--settings", json.dumps({"disableAllHooks": True})]
        if mcp:
            servers = {k: {f: v for f, v in srv.items() if f not in CODEX_MCP_KEYS} for k, srv in mcp.items()}   # Claude 继承环境变量，不认 env_vars
            cmd += ["--mcp-config", json.dumps({"mcpServers": servers}, ensure_ascii=False)]
    else:
        # 用户级配置开了沙箱时，Bash 连不上本机端口，任务里 curl 平台接口全失败；放行本机连接
        cmd += ["--settings", json.dumps({"sandbox": {"network": {"allowLocalBinding": True}}})]
        if cfg.get("permission_mode"):
            cmd += ["--permission-mode", cfg["permission_mode"]]
        if cfg.get("allowed_tools"):
            cmd += ["--allowedTools", *cfg["allowed_tools"]]
    for d in add_dirs:
        cmd += ["--add-dir", d]
    return cmd


def _toml(v) -> str:
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}={_toml(x)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "[" + ", ".join(_toml(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)


# 每次冷启动都要重新拉插件 / 应用目录（2026-12 实测一次 8–11MB，关掉后 1–2MB）；平台任务用不到
CODEX_NO_DOWNLOAD = ("apps", "plugins", "plugin_discovery_prefetch", "remote_plugin", "plugin_sharing", "skill_search", "tool_suggest")
# 纯文本问答（complete）用不到的工具和说明：关掉后输入从 ~1.9 万 token 降到 ~0.7 万
CODEX_TEXT_ONLY = ("shell_tool", "unified_exec", "multi_agent", "image_generation", "browser_use", "browser_use_external", "computer_use",
                   "goals", "view_image", "sleep_tool", "hooks", "shell_snapshot", "in_app_browser", "workspace_dependencies")
CODEX_NO_CONTEXT = ("include_permissions_instructions", "include_environment_context", "include_collaboration_mode_instructions",
                    "include_apps_instructions")


def _features_off(names) -> list[str]:
    return [x for f in names for x in ("-c", f"features.{f}=false")]


def _codex_common(model: str, web: bool = True, mcp: dict | None = None) -> list[str]:
    """不加载用户的 ~/.codex/config.toml（那里是全放开沙箱、操控电脑的插件和 MCP），沙箱、审批、联网都由平台指定。
    用户的 skills 清单（~1.7 万字）也不进：平台任务的说明由平台自己给。"""
    out = ["--json", "--skip-git-repo-check", "--ignore-user-config", "-m", model_for(model, "codex"),
           "-c", 'approval_policy="never"', "-c", "sandbox_workspace_write.network_access=true",
           "-c", f'web_search="{"live" if web else "disabled"}"', *_features_off(CODEX_NO_DOWNLOAD), "-c", "skills.include_instructions=false"]
    for name, srv in (mcp or {}).items():
        # Codex 不把环境变量给 MCP 服务：声明的变量和代理按名字透传；只传当前有的，缺一个它就起不来这个服务
        names = [v for v in dict.fromkeys([*srv.get("env_vars", []), *_PROXY_KEYS, "NO_PROXY", "no_proxy"]) if os.environ.get(v)]
        # 平台只传自己的 MCP 服务：工具调用默认要人批准，而 approval_policy=never 会直接拒掉，所以这些服务的工具自动批准
        srv = {k: v for k, v in srv.items() if k != "env_vars"} | ({"env_vars": names} if names else {}) | {"default_tools_approval_mode": "approve"}
        out += [x for k, v in srv.items() for x in ("-c", f"mcp_servers.{name}.{k}={_toml(v)}")]
    return out


def _codex_cmd(prompt: str, system: str, session: str, add_dirs: list[str], cwd: str, readonly: bool = False,
               model: str = "", mcp: dict | None = None) -> list[str]:
    cfg = settings.get("engines.codex", {})
    common = _codex_common(model, mcp=mcp)
    if readonly:
        common += ["-c", 'sandbox_mode="read-only"']
    if session:
        return [cfg.get("bin", "codex"), "exec", "resume", *common, session, prompt]
    full = f"{system}\n\n---\n\n{prompt}" if system else prompt
    cmd = [cfg.get("bin", "codex"), "exec", *common, "-s", "read-only" if readonly else cfg.get("sandbox", "workspace-write"), "-C", cwd]
    for d in add_dirs:
        cmd += ["--add-dir", d]
    return cmd + [full]


AGY_PLUGIN = "platform"
# 只读时拦下会改东西的工具（读文件、搜索、读网页、MCP 留着）；命令和写文件另有权限规则兜底
AGY_WRITE_TOOLS = ("run_command", "send_command_input", "write_file", "edit_file", "replace_file_content", "multi_replace_file_content",
                   "sed_file", "notebook_edit", "notebook_execution", "delete_knowledge", "generate_image", "send_message", "schedule",
                   "manage_task", "manage_inbox", "run_workflow", "invoke_subagent", "define_subagent", "manage_subagents", "browser_subagent",
                   "open_browser_url", "click_browser_pixel", "execute_browser_javascript", "browser_click_element", "browser_drag_pixel_to_pixel",
                   "browser_input", "browser_mouse_down", "browser_mouse_up", "browser_move_mouse", "browser_press_key", "browser_refresh_page",
                   "browser_resize_window", "browser_scroll", "browser_scroll_dom", "browser_select_option")
AGY_WEB_TOOLS = ("search_web", "read_url_content")


AGY_LEAN_AGENT = """---
name: lean
tools: []
description: Concise text-only assistant for one-shot classification, extraction and writing.
---
You are a concise assistant. Follow the user's instructions exactly and answer directly.
"""


def _agy_home(mcp: dict | None, readonly: bool, web: bool, lean: bool = False) -> str:
    """agy 不能在命令行临时挂 MCP，也没有关工具的开关，只认工作区插件：每套配置一个固定目录，
    里面放 .agents/plugins/platform（mcp_config.json 挂服务，hooks.json 用 PreToolUse 钩子拒掉不该用的工具），agy 在这里跑。
    都不需要时返回空串。agy 会把环境变量传给 MCP 服务，env_vars 不用写。"""
    deny = {"readonly": AGY_WRITE_TOOLS} if readonly else {}
    deny |= {"noweb": AGY_WEB_TOOLS} if not web else {}
    if not mcp and not deny and not lean:
        return ""
    servers = {k: {f: v for f, v in srv.items() if f not in CODEX_MCP_KEYS} for k, srv in (mcp or {}).items()}
    key = json.dumps([servers, sorted(deny), lean], ensure_ascii=False, sort_keys=True)
    home = DATA_DIR / "agy-home" / hashlib.sha1(key.encode()).hexdigest()[:12]
    plugin = home / ".agents" / "plugins" / AGY_PLUGIN
    plugin.mkdir(parents=True, exist_ok=True)
    if lean:   # 纯文本问答用的精简 Agent：输入从 ~3.2 万 token 降到 ~2.5 万
        (home / ".agents" / "agents").mkdir(exist_ok=True)
        (home / ".agents" / "agents" / "lean.md").write_text(AGY_LEAN_AGENT)
    (plugin / "plugin.json").write_text(json.dumps({"name": AGY_PLUGIN, "version": "1.0.0", "description": "本地学习平台给这次调用的 MCP 服务和工具限制"}))
    if servers:
        (plugin / "mcp_config.json").write_text(json.dumps({"mcpServers": servers}, ensure_ascii=False))
    hooks = {}
    for name, tools in deny.items():
        why = "这次调用是只读的，不能改文件、跑命令或操作浏览器" if name == "readonly" else "这次调用不允许联网"
        script = plugin / f"deny_{name}.sh"
        script.write_text(f"#!/bin/sh\ncat >/dev/null\necho '{json.dumps({'decision': 'deny', 'reason': why}, ensure_ascii=False)}'\n")
        script.chmod(0o755)
        hooks[f"platform_{name}"] = {"PreToolUse": [{"matcher": "|".join(tools), "hooks": [{"type": "command", "command": str(script)}]}]}
    (plugin / "hooks.json").write_text(json.dumps(hooks, ensure_ascii=False))
    return str(home)


def _agy_cmd(prompt: str, system: str, session: str, add_dirs: list[str], readonly: bool = False, model: str = "",
             mcp: dict | None = None) -> list[str]:
    """Antigravity 没有系统提示参数：新会话把系统提示拼在问题前，续聊只发问题。
    只读不用 plan 模式（那样它会先写计划等人批准，不直接回答）：权限规则拒掉命令和写文件，其余工具由 _agy_home 的钩子拦。
    mcp：无人值守时 MCP 工具调用默认被拒，按服务放行。要在 _agy_home 的目录里跑。"""
    cfg = settings.get("engines.antigravity", {})
    full = f"{system}\n\n---\n\n{prompt}" if system and not session else prompt
    cmd = [cfg.get("bin", "agy"), "-p", full, "--output-format", "stream-json", "--model", model_for(model, "antigravity")]
    if session:
        cmd += ["--conversation", session]
    perms = {"allow": [f"mcp({AGY_PLUGIN}_{name}/*)" for name in mcp or {}]} if mcp else {}
    perms |= {"deny": ["command(*)", "write_file(*)"]} if readonly else {}
    if perms:
        cmd += ["--settings", json.dumps({"permissions": perms})]
    for d in add_dirs:
        cmd += ["--add-dir", d]
    return cmd


def _parser(engine: str):
    return {"claude": _parse_claude, "codex": _parse_codex}.get(engine) or _AgyParser()


class _AgyParser:
    """agy 的 stream-json：init → step_update（agent_response 逐段 text_delta，到 DONE 为止是一段；tool 步骤）→ result。"""

    def __init__(self):
        self.buf: dict[int, str] = {}

    def __call__(self, obj: dict) -> list[dict]:
        ev = obj.get("event")
        if ev == "init":
            return [{"type": "session", "id": obj.get("conversation_id", "")}]
        if ev == "step_update":
            st = obj.get("step_update") or {}
            if st.get("step_type") == "agent_response":
                i, piece = st.get("step_index", 0), st.get("text_delta", "")
                self.buf[i] = self.buf.get(i, "") + piece
                out = [{"type": "delta", "text": piece}] if piece else []
                if st.get("state") == "DONE":
                    text = self.buf.pop(i).strip()
                    out += [{"type": "text", "text": text}] if text else []
                return out
            if st.get("step_type") == "tool" and st.get("state") == "ACTIVE":
                info = st.get("tool_info") or {}
                params = info.get("parameters") or {}
                brief = next((params[k] for k in ("CommandLine", "AbsolutePath", "Path", "Url", "Query", "SearchPath") if params.get(k)), "")
                return [{"type": "tool", "text": f"{st.get('tool_name')}: {str(brief or json.dumps(params, ensure_ascii=False))[:200]}"}]
            if st.get("state") == "ERROR" and st.get("step_type") != "tool":
                return [{"type": "error", "text": json.dumps(st.get("error") or st, ensure_ascii=False)[:1000]}]
            return []
        if ev == "result":
            r = obj.get("result") or {}
            out = [] if r.get("status") == "SUCCESS" else [{"type": "error", "text": f"Antigravity {r.get('status')}: {json.dumps(r.get('error') or r, ensure_ascii=False)[:1000]}"}]
            return out + [{"type": "result", "text": (r.get("response") or "").strip(), "session": r.get("conversation_id", ""), "usage": usage.from_agy(r)}]
        if ev == "error":
            return [{"type": "error", "text": json.dumps(obj, ensure_ascii=False)[:1000]}]
        return []


def _parse_claude(obj: dict) -> list[dict]:
    t = obj.get("type")
    out: list[dict] = []
    if t == "system" and obj.get("subtype") == "init":
        out.append({"type": "session", "id": obj.get("session_id", "")})
    elif t == "assistant":
        for block in obj.get("message", {}).get("content", []):
            if block.get("type") == "text" and block.get("text"):
                out.append({"type": "text", "text": block["text"]})
            elif block.get("type") == "tool_use":
                inp = block.get("input", {})
                brief = inp.get("command") or inp.get("file_path") or inp.get("pattern") or inp.get("url") or inp.get("query") or ""
                out.append({"type": "tool", "text": f"{block.get('name')}: {str(brief)[:200]}"})
    elif t == "user" and isinstance(obj.get("message", {}).get("content"), list):
        for block in obj["message"]["content"]:
            if block.get("type") == "text" and str(block.get("text", "")).startswith("Stop hook feedback"):
                out.append({"type": "hook", "text": block["text"]})
    elif t == "stream_event":
        delta = obj.get("event", {}).get("delta", {})
        if delta.get("type") == "text_delta" and delta.get("text"):
            out.append({"type": "delta", "text": delta["text"]})
    elif t == "result":
        providers = {m: u.get("provider") for m, u in (obj.get("modelUsage") or {}).items()}
        bad = {m: p for m, p in providers.items() if p and p != "firstParty"}
        if providers and "firstParty" not in providers.values():  # 续聊时 CLI 的辅助调用（Haiku）不带 provider，主模型带就算数
            bad = providers
        if bad:  # 这一轮不算数，也不回退别的引擎，让人知道
            return [{"type": "error", "text": f"Claude 调用没有走本机登录（provider={bad}），已停止", "fatal": True, "gateway": True}]
        if obj.get("is_error"):
            out.append({"type": "error", "text": str(obj.get("result") or obj.get("subtype"))})
        out.append({"type": "result", "text": obj.get("result") or "", "session": obj.get("session_id", ""), "usage": usage.from_claude(obj)})
    return out


def _parse_codex(obj: dict) -> list[dict]:
    t = obj.get("type")
    if t == "thread.started":
        return [{"type": "session", "id": obj.get("thread_id", "")}]
    if t == "item.completed":
        item = obj.get("item", {})
        it = item.get("type")
        if it in ("agent_message", "assistant_message") and item.get("text"):
            return [{"type": "text", "text": item["text"]}]
        if it in ("command_execution", "local_shell_call"):
            return [{"type": "tool", "text": f"shell: {str(item.get('command', ''))[:200]}"}]
        if it in ("web_search", "file_change", "mcp_tool_call"):
            return [{"type": "tool", "text": f"{it}: {json.dumps(item, ensure_ascii=False)[:200]}"}]
    if t == "turn.completed":
        return [{"type": "usage", "usage": usage.from_codex(obj)}]
    if t in ("turn.failed", "error"):
        msg = obj.get("error", {}).get("message") if isinstance(obj.get("error"), dict) else obj.get("message")
        if t == "error" and str(msg).startswith("Reconnecting"):      # CLI 自己在重连，连上就接着答，不算出错
            return [{"type": "tool", "text": f"Codex 重连：{str(msg)[:160]}"}]
        return [{"type": "error", "text": str(msg)[:1000]}]
    return []


GATEWAY_ENV = ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENROUTER_API_KEY")  # Claude 只走本机登录
_PROXY_KEYS = ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")


def clean_env(env: dict | None = None) -> dict:
    """去掉从 Claude Code 会话里继承来的沙箱代理和会话变量。

    平台在 Claude Code 会话里用 ./run.sh 启动时，会带上该会话的 HTTPS_PROXY=127.0.0.1:<port>；
    那个代理只放行 Anthropic 的域名，Codex 连 OpenAI 会一直 tls handshake eof，会话结束后代理没了 Claude 也会断。
    还会带上 CLAUDECODE / CLAUDE_CODE_*（含「登录由宿主会话续期」）：子进程里的 claude 就绑在那个会话上，
    会话一结束登录过期，论文标注等后台调用只拿到报错正文。全部去掉，让子进程用本机自己的登录。
    只在确有 Claude Code 会话标记（CLAUDECODE）时处理，用户自己配的远程代理保留。"""
    env = dict(os.environ if env is None else env)
    if env.get("CLAUDECODE"):
        for k in _PROXY_KEYS:
            if any(h in env.get(k, "") for h in ("://127.0.0.1:", "://localhost:", "://[::1]:")):
                env.pop(k)
        env = {k: v for k, v in env.items() if k != "CLAUDECODE" and not k.startswith("CLAUDE_CODE_")}
        # 只要环境里还有 NO_PROXY，Python 就不再读 macOS 系统代理；去掉会话代理后显式补上系统代理，否则抓取全部直连超时
        sysp = _system_proxies()
        if not any(env.get(k) for k in _PROXY_KEYS):
            env.update({k: sysp[s] for k, s in (("HTTPS_PROXY", "https"), ("HTTP_PROXY", "http")) if sysp.get(s)})
    return env


def _system_proxies() -> dict:
    import urllib.request
    f = getattr(urllib.request, "getproxies_macosx_sysconf", None)
    try:
        return f() if f else {}
    except Exception:  # noqa: BLE001  读系统配置失败就当没有系统代理
        return {}


def _proxy_up(url: str) -> bool:
    import socket
    from urllib.parse import urlsplit
    u = urlsplit(url)
    try:
        socket.create_connection((u.hostname or "127.0.0.1", u.port or 80), timeout=1).close()
        return True
    except OSError:
        return False


def _child_env(engine: str = "", cwd: str = "") -> dict:
    # 子进程不继承数据目录，避免 Agent 在项目里跑测试/服务时写进真实数据库
    drop = ("SELF_STARTUP_DATA", *GATEWAY_ENV) if engine == "claude" else ("SELF_STARTUP_DATA",)
    env = {k: v for k, v in clean_env().items() if k not in drop}
    # 在平台目录里（data/ 下的工作区、深读目录）跑的任务看不到平台仓库：否则用户的收尾检查钩子会拿线上分支没推的提交追问，最后一轮回答顶掉正文
    here = Path(cwd).resolve() if cwd else None
    if here and here != ROOT.resolve() and ROOT.resolve() in here.parents:
        env["GIT_CEILING_DIRECTORIES"] = str(ROOT)
    # engines.<engine>.proxy：给该引擎单独指定代理（如 http://127.0.0.1:12001）；代理没开时直连，不让任务卡在重连
    proxy = settings.get(f"engines.{engine}.proxy", "") if engine else ""
    if proxy and _proxy_up(proxy):
        env.update({k: proxy for k in _PROXY_KEYS[:4]})
    env["SELF_STARTUP_API"] = API_BASE
    return env


# ---------- 预热：讨论要接得快，下一轮的 CLI 先起好等在 stdin 上（启动占了首字延迟的一大半）----------
WARM_IDLE_S = 300
_warm_lock = threading.Lock()
_warm: dict = {}  # 只留一个：{"key": 命令, "proc": 进程}


def _workspace() -> str:
    ws = DATA_DIR / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    return str(ws)


def _waiting_cmd(cmd: list[str]) -> list[str]:
    """同一条命令去掉 -p 后面的问题，改成从 stdin 读。命令里有会话、系统提示、模型，完全相同才算同一轮能用。"""
    return [*cmd[:2], *cmd[3:], "--input-format", "stream-json"]


def _drop_warm() -> None:
    with _warm_lock:
        proc = _warm.pop("proc", None)
        _warm.clear()
    if proc:
        stop(proc)


def warm_up(*, system: str = "", session: str = "", add_dirs: list[str] | None = None, model: str = "", mcp: dict | None = None) -> None:
    """只读会话用：提前起好下一轮的 CLI。没用上的 WARM_IDLE_S 后停掉；平台退出时 stdin 断开，它也自己退出。"""
    if default_engine() != "claude" or not available("claude"):
        return
    add_dirs = [d for d in (add_dirs or []) if d and Path(d).expanduser().exists()]
    cmd = _waiting_cmd(_claude_cmd("", system, session, add_dirs, model, True, mcp))
    if _warm.get("key") == cmd and _warm["proc"].poll() is None:
        return
    _drop_warm()
    try:
        proc = subprocess.Popen(cmd, cwd=_workspace(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, bufsize=1, env=_child_env("claude", _workspace()), start_new_session=True)
    except OSError as e:
        log.warning("预热失败：%s", e)
        return
    with _warm_lock:
        _warm.update(key=cmd, proc=proc)
    timer = threading.Timer(WARM_IDLE_S, lambda: _warm.get("proc") is proc and _drop_warm())
    timer.daemon = True
    timer.start()


def _take_warm(cmd: list[str], prompt: str):
    """命令对得上就把问题交给等着的进程；写完关 stdin，它答完这一轮就退出，读法和普通进程一样。"""
    with _warm_lock:
        if _warm.get("key") != _waiting_cmd(cmd):
            return None
        proc = _warm.pop("proc")
        _warm.clear()
    try:
        if proc.poll() is not None:
            return None
        proc.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": prompt}}, ensure_ascii=False) + "\n")
        proc.stdin.close()
    except OSError:
        stop(proc)
        return None
    return proc


def _run(engine: str, cmd: list[str], cwd: str, on_proc=None, proc=None) -> Iterator[dict]:
    parse = _parser(engine)
    try:
        proc = proc or subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, bufsize=1,
                                        env=_child_env(engine, cwd), start_new_session=True)  # 自成进程组，停的时候连它起的子进程一起停
    except FileNotFoundError as e:
        yield {"type": "error", "text": f"{engine} 未安装: {e}", "fatal": True}
        return
    if on_proc:
        on_proc(proc)
    try:
        yield from _read(engine, proc, parse)
    finally:  # 调用方提前停止（如任务被暂停）时不留下子进程
        stop(proc)


def stop(proc) -> None:
    """停掉 CLI 和它起的子进程（工具调用里的 shell、渲染…），否则它们占着输出管道，读不到结束。"""
    if proc.poll() is not None:
        return
    try:
        if proc.pid <= 1:
            raise ProcessLookupError
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        proc.terminate()


def _read(engine: str, proc, parse) -> Iterator[dict]:
    texts: list[str] = []
    final = ""  # Claude 的 result 只含最终回答，不含过程中的旁白；开过后台任务时 CLI 会多发一个 result，正式回答在前面那个
    answered = ""  # 收尾钩子追问前的最后一段回答：钩子让它再答一轮时，result 只剩对钩子的回复
    errored = False
    used = usage.empty()
    assert proc.stdout
    for line in proc.stdout:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        for ev in parse(obj):
            if ev.get("usage"):
                used = usage.add(used, ev["usage"])
            if ev["type"] == "usage":
                continue
            if ev["type"] == "text":
                texts.append(ev["text"])
            if ev["type"] == "error":
                errored = True
            if ev["type"] == "hook":
                answered = answered or (texts[-1] if texts else "")
                yield {"type": "tool", "text": "收尾钩子追问：" + ev["text"][:200]}
                continue
            if ev["type"] == "result":
                final = f"{final}\n\n{ev['text']}" if final and ev["text"] else final or ev["text"]
                continue
            yield ev
            if ev.get("gateway"):
                return
    proc.wait()
    if proc.returncode != 0 and not texts:
        err = (proc.stderr.read() if proc.stderr else "")[-1500:]
        yield {"type": "error", "text": f"{engine} 退出码 {proc.returncode}: {err}", "fatal": True}
        return
    if answered:
        final = answered
    if not final and texts:
        # Codex 的最后一条 agent_message 是最终回答
        final = texts[-1] if engine == "codex" else "\n\n".join(texts)
    yield {"type": "done", "text": final, "engine": engine, "errored": errored and not texts, "usage": used}


# 启动器 / 网络的瞬时故障（还没开始干活就退出）：同一引擎稍等重试，不急着换引擎
TRANSIENT_MARKERS = ("unavailable right now", "EOF", "timeout", "timed out", "connection reset",
                     "connection refused", "overloaded", "529", "503", "502")
TRANSIENT_RETRIES = 2
RETRY_DELAY_S = 5


def _transient(text: str) -> bool:
    low = text.lower()
    return any(m.lower() in low for m in TRANSIENT_MARKERS)


def run_stream(prompt: str, *, engine: str = "", system: str = "", session: str = "",
               cwd: str | None = None, add_dirs: list[str] | None = None,
               fallback: bool = True, on_proc=None, model: str = "", readonly: bool = False, mcp: dict | None = None) -> Iterator[dict]:
    """on_proc(proc)：每启动一个 CLI 子进程回调一次（后台任务用它来暂停）。
    model：档位（light / standard / strong），按实际用的引擎换成对应模型；空 = 引擎默认档。
    readonly：Agent 只能读，不能改文件、不能跑命令（语音讨论用，听错一句不会动到数据）。
    mcp：只读时额外给的 MCP 服务（语音通话的搜索），格式同 mcpServers。"""
    engine = engine or default_engine()
    # 默认不在项目目录里跑（acceptEdits 下可写文件），放到 data/workspace
    default_cwd = not cwd
    cwd = cwd or _workspace()
    add_dirs = [d for d in (add_dirs or []) if d and Path(d).expanduser().exists()]
    order = [engine]
    if fallback and not session:
        order += [e for e in ENGINES if e != engine]
    for i, eng in enumerate(order):
        if not available(eng):
            yield {"type": "error", "text": f"{eng} 不可用，尝试备选" if i + 1 < len(order) else f"{eng} 不可用"}
            continue
        home = _agy_home(mcp, readonly, True) if eng == "antigravity" else ""
        cmd = _claude_cmd(prompt, system, session, add_dirs, model, readonly, mcp) if eng == "claude" \
            else _codex_cmd(prompt, system, session, add_dirs, cwd, readonly, model, mcp) if eng == "codex" \
            else _agy_cmd(prompt, system, session, [cwd, *add_dirs] if home else add_dirs, readonly, model, mcp)
        run_cwd = home or cwd
        for attempt in range(TRANSIENT_RETRIES + 1):
            failed = retry = False
            ready = _take_warm(cmd, prompt) if readonly and eng == "claude" and default_cwd and not attempt else None
            for ev in _run(eng, cmd, run_cwd, on_proc, ready):
                # fatal = 进程退出且没产出任何文本，重跑不会重复已做的工作
                if ev.get("fatal") and not ev.get("gateway") and attempt < TRANSIENT_RETRIES and _transient(ev["text"]):
                    retry = True
                    yield {"type": "error", "text": ev["text"] + f"；{RETRY_DELAY_S} 秒后重试 {eng}（第 {attempt + 1} 次）"}
                    break
                if ev["type"] == "done" and not (ev.get("usage") or {}).get("model"):
                    ev["usage"] = {**(ev.get("usage") or usage.empty()), "model": model_for(model, eng)}
                if ev["type"] == "done" and ev.get("errored") and i + 1 < len(order):
                    failed = True
                    break
                if ev.get("fatal") and not ev.get("gateway") and i + 1 < len(order):
                    failed = True
                    yield {"type": "error", "text": ev["text"] + "；回退到备选引擎"}
                    break
                yield ev
            if not retry:
                break
            time.sleep(RETRY_DELAY_S)
        if not failed:
            return
        yield {"type": "engine", "text": f"切换到 {order[i + 1]}"}


def run_once(prompt: str, *, module: str, **kw) -> dict:
    """阻塞执行，返回 {text, session, engine, log}；用量记在 module 名下。"""
    text, session, eng, log = "", "", kw.get("engine", ""), []
    for ev in run_stream(prompt, **kw):
        if ev["type"] == "session":
            session = ev["id"]
        elif ev["type"] == "done":
            text, eng = ev["text"], ev["engine"]
            usage.record(module, ev.get("usage"), engine=eng)
        elif ev["type"] in ("tool", "error", "engine"):
            log.append(f"[{ev['type']}] {ev['text']}")
    return {"text": text, "session": session, "engine": eng, "log": "\n".join(log)}


class _CodexServer:
    """常驻的 codex app-server：complete() 的问答都走它，免掉每次 codex exec 冷启动（~4 秒、下载插件/模型清单）。
    一次问答 = thread/start（临时线程，系统提示和模型按次给）+ turn/start，等 turn/completed；多线程并发按 threadId 分发。
    进程挂了，等着的调用报错，下一次调用重起；闲置 SERVER_IDLE_S 秒自动退出。"""
    SERVER_IDLE_S = 600

    def __init__(self):
        self.lock = threading.Lock()
        self.proc: subprocess.Popen | None = None
        self.key: tuple = ()
        self.nid = 0
        self.waiting: dict = {}   # 请求 id 或 threadId → Queue
        self.starts = 0
        self.timer: threading.Timer | None = None

    def _start(self, cmd: list[str], env: dict, cwd: str) -> subprocess.Popen:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                bufsize=1, env=env, cwd=cwd)
        self.proc, self.waiting, self.starts = proc, {}, self.starts + 1
        threading.Thread(target=self._read, args=(proc,), daemon=True).start()
        q = self._send(proc, "initialize", {"clientInfo": {"name": "self_startup", "version": "1"}})
        self._take(q, 30, "初始化")
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "initialized"}) + "\n")
        proc.stdin.flush()
        return proc

    def _send(self, proc: subprocess.Popen, method: str, params: dict):
        import queue
        q: queue.Queue = queue.Queue()
        with self.lock:
            self.nid += 1
            self.waiting[self.nid] = q
            proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.nid, "method": method, "params": params}) + "\n")
            proc.stdin.flush()
        return q

    @staticmethod
    def _take(q, timeout: float, what: str) -> dict:
        import queue
        try:
            o = q.get(timeout=timeout)
        except queue.Empty:
            raise RuntimeError(f"Codex app-server {what}超时（{timeout:.0f} 秒）") from None
        if o is None:
            raise RuntimeError("Codex app-server 进程退出了，下次调用会重起")
        if "error" in o:
            raise RuntimeError(f"Codex app-server {what}出错：{str(o['error'])[:300]}")
        return o

    def _read(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if "id" in o and "method" in o:   # 服务端要批准：平台的问答不给任何工具，一律拒
                with self.lock:
                    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": o["id"], "error": {"code": -32601, "message": "not supported"}}) + "\n")
                    proc.stdin.flush()
                continue
            key = o.get("id") if "id" in o else (o.get("params") or {}).get("threadId")
            with self.lock:
                q = self.waiting.pop(key, None) if "id" in o else self.waiting.get(key)
            if q:
                q.put(o)
        with self.lock:
            if self.proc not in (proc, None):
                return
            self.proc, dead, self.waiting = None, list(self.waiting.values()), {}
        for q in dead:
            q.put(None)

    def stop(self) -> None:
        with self.lock:
            proc, self.proc = self.proc, None
            if self.timer:
                self.timer.cancel()
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def ask(self, system: str, user: str, model: str, web: bool, cwd: str, timeout: float) -> tuple[str, dict]:
        import queue
        cmd, env = _codex_server_cmd(), _child_env("codex", cwd)
        key = (tuple(cmd), env.get("HTTPS_PROXY", ""))
        with self.lock:
            if self.timer:
                self.timer.cancel()
            proc = self.proc if self.proc and self.proc.poll() is None and self.key == key else None
        if not proc:
            self.stop()
            with _codex_start_lock:
                with self.lock:
                    proc = self.proc if self.proc and self.proc.poll() is None and self.key == key else None
                if not proc:
                    self.key = key
                    proc = self._start(cmd, env, _workspace())
        tid = None
        try:
            r = self._take(self._send(proc, "thread/start", {
                "model": model, "baseInstructions": system or "Follow the user's instructions exactly and answer directly.", "ephemeral": True, "sandbox": "read-only", "approvalPolicy": "never",
                "cwd": cwd, "config": {"web_search": "live" if web else "disabled"}}), 60, "开线程")
            tid = r["result"]["thread"]["id"]
            q: queue.Queue = queue.Queue()
            with self.lock:
                self.waiting[tid] = q
            self._take(self._send(proc, "turn/start", {"threadId": tid, "input": [{"type": "text", "text": user}]}), 60, "提问")
            text, tokens, end = "", {}, time.time() + timeout
            while True:
                o = self._take(q, max(1.0, end - time.time()), "回答")
                m, prm = o.get("method"), o.get("params") or {}
                if m == "item/completed" and (prm.get("item") or {}).get("type") == "agentMessage":
                    text = prm["item"].get("text") or ""
                elif m == "thread/tokenUsage/updated":
                    tokens = (prm.get("tokenUsage") or {}).get("total") or {}
                elif m == "turn/completed":
                    turn = prm.get("turn") or {}
                    if turn.get("status") != "completed":
                        raise RuntimeError(f"Codex 返回错误：{str((turn.get('error') or {}).get('message') or turn.get('status'))[:300]}")
                    break
        finally:
            with self.lock:
                self.waiting.pop(tid, None)
                if self.proc and not self.waiting:
                    self.timer = threading.Timer(self.SERVER_IDLE_S, self.stop)
                    self.timer.daemon = True
                    self.timer.start()
        cached = tokens.get("cachedInputTokens", 0)
        used = {**usage.empty(), "input_tokens": tokens.get("inputTokens", 0) - cached, "cache_read": cached,
                "output_tokens": tokens.get("outputTokens", 0)}
        return text, used


def _codex_user_off() -> list[str]:
    """app-server 没有 --ignore-user-config，-c 只能合并不能删表：把用户 config.toml 里的 MCP 服务和插件逐个关掉、通知钩子置空。"""
    import tomllib
    f = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
    try:
        cfg = tomllib.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        cfg = {}
    return ["-c", "notify=[]", "-c", 'sandbox_mode="read-only"',
            *[x for n in cfg.get("mcp_servers") or {} for x in ("-c", f"mcp_servers.{n}.enabled=false")],
            *[x for n in cfg.get("plugins") or {} for x in ("-c", f"plugins.{n}.enabled=false")]]


def _codex_server_cmd() -> list[str]:
    common = [x for x in _codex_common("", False) if x not in ("--json", "--skip-git-repo-check", "--ignore-user-config")]
    i = common.index("-m")
    del common[i:i + 2]
    return [settings.get("engines.codex.bin", "codex"), "app-server", *common, *_features_off(CODEX_TEXT_ONLY),
            *[x for k in CODEX_NO_CONTEXT for x in ("-c", f"{k}=false")], "-c", "project_doc_max_bytes=0", *_codex_user_off()]


_codex_start_lock = threading.Lock()
CODEX_SERVER = _CodexServer()
atexit.register(CODEX_SERVER.stop)


def _agy_stream_cmd(model: str, cwd: str) -> list[str]:
    """常驻 agy：--input-format stream-json 每行一题；-p 必须放最后且带值（--print=），不然它把下一个参数当问题。"""
    cmd = _agy_cmd("", "", "", [cwd], readonly=True, model=model)
    i = cmd.index("-p")
    del cmd[i:i + 2]
    return [*cmd, "--input-format", "stream-json", "--agent", "lean", "--disable-slash-commands", "--print="]


class _AgyPool:
    """常驻 agy 进程池：complete() 走 Antigravity 时一个进程连答多题，省掉每次 ~4 秒冷启动；
    同一会话里后面的题命中前缀缓存（每题新输入 ~2k，另 ~2.3 万走缓存），不再每题 2.5 万全价。
    agy 在 print 模式没有 /clear，各题共享上下文：按系统提示分进程（同一类任务才同进程），每题标明是独立任务，\n    答满 MAX_TURNS 题或上下文超过 MAX_CTX 就换新进程；总进程不超过 MAX_PROCS，满了先关别的任务的闲置进程。
    usage 是整个进程的累计，按题取差值记。"""
    MAX_TURNS = 8
    MAX_CTX = 150_000
    MAX_PROCS = 4
    IDLE_S = 600
    FRESH = "（新的独立任务，和上面的对话无关，不要参考前面的题目和回答，只按下面的要求回答）\n\n"

    def __init__(self):
        self.cv = threading.Condition()
        self.idle: dict[tuple, list] = {}
        self.busy = 0
        self.starts = 0

    def _spawn(self, key: tuple, home: str) -> dict:
        import queue
        cmd = _agy_stream_cmd(key[0], key[1])
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1,
                                cwd=home, env=_child_env("antigravity", key[1]))
        q: queue.Queue = queue.Queue()

        def read():
            for line in proc.stdout:
                if line.startswith("{"):
                    try:
                        q.put(json.loads(line))
                    except ValueError:
                        pass
            q.put(None)

        threading.Thread(target=read, daemon=True).start()
        self.starts += 1
        return {"proc": proc, "q": q, "turns": 0, "prev": {}, "ctx": 0, "timer": None}

    @staticmethod
    def _kill(w: dict) -> None:
        if w.get("timer"):
            w["timer"].cancel()
        p = w["proc"]
        if p.poll() is None:
            try:
                p.stdin.close()
            except OSError:
                pass
            try:
                p.wait(3)
            except subprocess.TimeoutExpired:
                p.kill()

    def _acquire(self, key: tuple, home: str) -> dict:
        with self.cv:
            while True:
                pool = self.idle.setdefault(key, [])
                while pool:
                    w = pool.pop()
                    if w["timer"]:
                        w["timer"].cancel()
                    if w["proc"].poll() is None:
                        self.busy += 1
                        return w
                others = [(k, x) for k, ws in self.idle.items() for x in ws]
                if self.busy + len(others) >= self.MAX_PROCS and others:
                    k, x = others[0]
                    self.idle[k].remove(x)
                    threading.Thread(target=self._kill, args=(x,), daemon=True).start()
                    continue
                if self.busy < self.MAX_PROCS:
                    self.busy += 1
                    break
                self.cv.wait()
        try:
            return self._spawn(key, home)
        except Exception:
            with self.cv:
                self.busy -= 1
                self.cv.notify()
            raise

    def _release(self, key: tuple, w: dict, ok: bool) -> None:
        keep = ok and w["proc"].poll() is None and w["turns"] < self.MAX_TURNS and w["ctx"] < self.MAX_CTX
        with self.cv:
            self.busy -= 1
            if keep:
                w["timer"] = threading.Timer(self.IDLE_S, self._expire, args=(key, w))
                w["timer"].daemon = True
                w["timer"].start()
                self.idle.setdefault(key, []).append(w)
            self.cv.notify()
        if not keep:
            self._kill(w)

    def _expire(self, key: tuple, w: dict) -> None:
        with self.cv:
            pool = self.idle.get(key, [])
            if w not in pool:
                return
            pool.remove(w)
        self._kill(w)

    def stop(self) -> None:
        with self.cv:
            ws = [w for pool in self.idle.values() for w in pool]
            self.idle = {}
        for w in ws:
            self._kill(w)

    def ask(self, system: str, user: str, model: str, web: bool, cwd: str, timeout: float) -> tuple[str, dict]:
        import queue
        home = _agy_home(None, True, web, lean=True)
        key = (model, cwd, home, hashlib.sha1(system.encode()).hexdigest()[:12])
        w = self._acquire(key, home)
        ok = False
        try:
            body = f"{system}\n\n---\n\n{user}" if system else user
            msg = {"event": "user", "message": {"role": "user", "content": [{"type": "text", "text": (self.FRESH if w["turns"] else "") + body}]}}
            w["proc"].stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
            w["proc"].stdin.flush()
            w["turns"] += 1
            parse, texts, end = _AgyParser(), [], time.time() + timeout
            while True:
                try:
                    o = w["q"].get(timeout=max(1.0, end - time.time()))
                except queue.Empty:
                    raise RuntimeError(f"Antigravity 回答超时（{timeout:.0f} 秒）") from None
                if o is None:
                    raise RuntimeError("Antigravity 进程退出了，下次调用会重起")
                if o.get("event") != "result":
                    texts += [ev["text"] for ev in parse(o) if ev["type"] == "text"]
                    continue
                r = o.get("result") or {}
                total = r.get("usage") or {}
                delta = {k: (total.get(k) or 0) - (w["prev"].get(k) or 0) for k in total}
                w["prev"], w["ctx"] = total, delta.get("input_tokens", 0) + delta.get("cache_read_tokens", 0)
                used = usage.from_agy({"usage": delta})
                if r.get("status") != "SUCCESS":
                    raise RuntimeError(f"Antigravity 返回错误：{str(r.get('error') or r.get('status'))[:300]}")
                ok = True
                return (r.get("response") or "").strip() or (texts[-1] if texts else ""), used
        except OSError as e:
            raise RuntimeError(f"Antigravity 进程退出了，下次调用会重起：{e}") from None
        finally:
            self._release(key, w, ok)


AGY_POOL = _AgyPool()
atexit.register(AGY_POOL.stop)


def complete(system: str, user: str, *, model: str, module: str, web: bool = False, timeout: int = 900, cwd: str = "") -> tuple[str, float]:
    """一次性问答，不给工具（web=True 时只开联网搜索）→ (最终回答, 美元)。批量标注、抽取用；引擎跟 engines.default。
    美元是 Claude CLI 报的等价价（订阅不按次扣费）；Codex、Antigravity 记 0，token 数照记。"""
    engine = default_engine()
    cwd = cwd or _workspace()
    env = _child_env(engine, cwd)
    if engine == "antigravity":
        text, used = AGY_POOL.ask(system, user, model_for(model, "antigravity"), web, cwd, timeout)
        if not text:
            raise RuntimeError("Antigravity 调用失败：没有回答")
        usage.record(module, {**used, "model": model_for(model, "antigravity")}, engine="antigravity")
        return text, 0.0
    if engine == "codex":
        text, used = CODEX_SERVER.ask(system, user, model_for(model, "codex"), web, cwd, timeout)
        if not text:
            raise RuntimeError("Codex 调用失败：没有回答")
        usage.record(module, {**used, "model": model_for(model, "codex")}, engine="codex")
        return text, 0.0
    cmd = [settings.get("engines.claude.bin", "claude"), "-p", "--model", model_for(model, "claude"), "--output-format", "json",
           "--tools", "WebSearch" if web else "", *(["--allowedTools", "WebSearch"] if web else []),
           "--system-prompt", system, "--settings", json.dumps({"disableAllHooks": True}), "--strict-mcp-config"]
    p = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
    try:
        j = json.loads(p.stdout)
    except ValueError:
        raise RuntimeError(f"Claude Code 调用失败：{(p.stdout + p.stderr)[-300:] or '空输出'}") from None
    bad = {m: u.get("provider") for m, u in (j.get("modelUsage") or {}).items() if u.get("provider") != "firstParty"}
    if bad or not j.get("modelUsage"):
        raise RuntimeError(f"Claude 调用没有走本机登录（provider={bad or '缺失'}），已停止")
    usage.record(module, usage.from_claude(j), engine="claude")
    if j.get("is_error"):
        raise RuntimeError(f"Claude Code 返回错误：{str(j.get('result'))[:300]}")
    return j.get("result") or "", float(j.get("total_cost_usd") or 0)

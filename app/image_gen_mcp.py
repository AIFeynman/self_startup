"""阅读助手（只读）用的生图工具：MCP 服务（stdio，一行一个 JSON），转给平台接口 /api/chat/images/generate，由平台调 Codex / Antigravity CLI 出图。"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

API = os.environ.get("SELF_STARTUP_API", "http://127.0.0.1:8780")
TIMEOUT_S = 900
TOOL = {"name": "draw_figure",
        "description": "调用本机 Codex 或 Antigravity 的图片生成能力画一张图（结构图、示意图、信息图、插画），1–3 分钟出图。"
                       "返回图片链接，回答里用 markdown 图片语法把它放出来。",
        "inputSchema": {"type": "object", "properties": {
            "prompt": {"type": "string", "description": "完整的画图要求：画什么、版式、每个模块的文字/公式/数字（原样写全，图里文字以此为准）、配色和风格"},
            "engine": {"type": "string", "enum": ["codex", "antigravity"], "description": "用谁画；用户没指定用 codex"}},
            "required": ["prompt"]}}


def draw(args: dict) -> tuple[str, bool]:
    body = json.dumps({"prompt": str(args.get("prompt", "")), "engine": str(args.get("engine") or "codex")}).encode()
    req = urllib.request.Request(f"{API}/api/chat/images/generate", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=TIMEOUT_S) as r:
            img = json.load(r)
    except urllib.error.HTTPError as e:
        return f"生图失败：{e.read().decode(errors='replace')[:500]}", True
    except (urllib.error.URLError, TimeoutError) as e:
        return f"生图失败：连不上平台（{e}）", True
    return json.dumps({"url": img["url"], "engine": img["engine"],
                       "markdown": f"[![{img['name']}]({img['url']})]({img['url']})"}, ensure_ascii=False), False


def handle(msg: dict) -> dict | None:
    method, msg_id = msg.get("method"), msg.get("id")
    if msg_id is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": msg["params"]["protocolVersion"], "capabilities": {"tools": {}},
                  "serverInfo": {"name": "image_gen", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [TOOL]}
    elif method == "tools/call":
        text, err = draw(msg["params"].get("arguments", {}))
        result = {"content": [{"type": "text", "text": text}], "isError": err}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"没有这个方法：{method}"}}
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def main() -> None:
    for line in sys.stdin:
        reply = handle(json.loads(line))
        if reply:
            print(json.dumps(reply, ensure_ascii=False), flush=True)


def server() -> dict:
    """给 agent.run_stream(mcp=...) 的配置。tool_timeout_sec 只有 Codex 认（默认 60 秒，生图要几分钟），其他引擎会去掉。"""
    from pathlib import Path
    from . import agent
    root = str(Path(__file__).resolve().parent.parent)
    return {"image_gen": {"command": sys.executable, "args": ["-m", "app.image_gen_mcp"],
                          "env": {"PYTHONPATH": root, "SELF_STARTUP_API": agent.API_BASE}, "tool_timeout_sec": TIMEOUT_S}}


if __name__ == "__main__":
    main()

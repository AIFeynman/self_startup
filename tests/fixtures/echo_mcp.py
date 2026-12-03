"""测试用最小 MCP 服务：工具 secret_word 返回暗号和环境变量 AGY_MCP_PROBE（验证环境变量传到了服务里）。"""
import json
import os
import sys

TOOL = {"name": "secret_word", "description": "返回今天的暗号", "inputSchema": {"type": "object", "properties": {}}}
for line in sys.stdin:
    m = json.loads(line)
    i, meth = m.get("id"), m.get("method")
    if meth == "initialize":
        r = {"protocolVersion": m["params"].get("protocolVersion", "2024-11-05"), "capabilities": {"tools": {}}, "serverInfo": {"name": "echo", "version": "1"}}
    elif meth == "tools/list":
        r = {"tools": [TOOL]}
    elif meth == "tools/call":
        r = {"content": [{"type": "text", "text": f"pineapple-{os.environ.get('AGY_MCP_PROBE', 'none')}"}]}
    elif i is None:
        continue
    else:
        r = {}
    print(json.dumps({"jsonrpc": "2.0", "id": i, "result": r}), flush=True)

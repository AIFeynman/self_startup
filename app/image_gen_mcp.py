"""阅读助手（只读）用的出图工具：MCP 服务（stdio，一行一个 JSON）。draw_diagram 把助手写的 SVG 交给平台渲染（/api/chat/images/svg）；
draw_figure 交给平台调 Codex / Antigravity CLI 生图（/api/chat/images/generate）。"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

API = os.environ.get("SELF_STARTUP_API", "http://127.0.0.1:8780")
TIMEOUT_S = 900
DIAGRAM_GUIDE = """把你写的一段完整 SVG 渲染成 PNG，返回图片链接。图里的每个字、每个数字都由你写死，不会出错，所以结构图、网络结构、矩阵形状、流程、表格、公式推导这类文字和数字多的图优先用它（draw_figure 是 AI 生图，小字常写错）。
画法（照这个风格画）：
- 图要自己讲清原理：先想好要揭示的步骤、因果、数量变化，用一个贯穿的具体例子（真实数字：向量取值、字节数、微秒、被选中的元素）串起来；对的做法和错的做法并排画、让数字差异一眼可见；涉及硬件就画出数据在 CPU / GPU / HBM / SRAM / SSD 的哪里、搬多少字节、花多久（时间条）。不要画“几个方框 + 一段说明文字”，文字只做一行以内的短标注。
- 根元素 <svg xmlns="http://www.w3.org/2000/svg" width=".." height=".." viewBox="0 0 .. ..">，宽 900–1200；先画一个白底 rect。只用 rect / line / path / circle / polygon / text / tspan / g / defs / marker，不要 <image>、外部链接、脚本。
- 字体：每个 text 写 font-family="PingFang SC, Helvetica, sans-serif"；正文 12–15px，标题 24–28px 加粗；次要说明用灰色 #5B6474。文字加白色描边防止压线：stroke="#fff" stroke-width="3" paint-order="stroke"，并把所有 text 放在最后画（在线和框的上面）。
- 下标 / 上标用 tspan：<tspan dy="4" font-size="10">q</tspan> 之后再用 dy="-4" 回到基线；不要在一个下标里再套下标。
- 模块：圆角矩形（rx 8），按类型配色（浅底 + 深描边）：注意力 #FDEBD3/#E0893A，FFN/MoE #DCEBFA/#3F86CC，Norm #FFF4C2/#C9A227，索引/辅助分支 #DFF3E4/#3E9A5C，输入输出 #FBDDE6/#CC5B83，分组框用灰色虚线。
- 矩阵和张量画成带网格的矩形块：高 = 行数、宽 = 列数，按维度的对数比例缩放（px ≈ 8·log2(n/16)），左边竖着标行维（如 d = 7,168）、下边标列维，块旁写形状 [行 × 列] 和参数量；特殊的列（如加 RoPE 的前 64 维）涂深色。
- 数据流用带箭头的线（defs 里定义 marker），残差画成旁路接到圆圈加号 ⊕；重复的层用大框包住并标 × N。
- 选中 / 高亮的数量必须和正文一致（Top-4 就只高亮 4 个）。数字照抄材料，材料里没有的写“假设值”。
画完自己检查：没有文字超出框、没有文字互相重叠、所有数字与材料一致。"""
DIAGRAM = {"name": "draw_diagram", "description": DIAGRAM_GUIDE,
           "inputSchema": {"type": "object", "properties": {
               "svg": {"type": "string", "description": "完整的 <svg …>…</svg>，自包含"},
               "title": {"type": "string", "description": "图的名字，几个字"}},
               "required": ["svg"]}}
TOOL = {"name": "draw_figure",
        "description": "调用本机 Codex 或 Antigravity 的图片生成能力画一张图（结构图、示意图、信息图、插画），1–3 分钟出图。"
                       "返回图片链接，回答里用 markdown 图片语法把它放出来。",
        "inputSchema": {"type": "object", "properties": {
            "prompt": {"type": "string", "description": "完整的画图要求：画什么、版式、每个模块的文字/公式/数字（原样写全，图里文字以此为准）、配色和风格"},
            "engine": {"type": "string", "enum": ["codex", "antigravity"], "description": "用谁画；用户没指定用 codex"}},
            "required": ["prompt"]}}


def draw(args: dict) -> tuple[str, bool]:
    return _post("/api/chat/images/generate", {"prompt": str(args.get("prompt", "")), "engine": str(args.get("engine") or "codex")})


def diagram(args: dict) -> tuple[str, bool]:
    return _post("/api/chat/images/svg", {"svg": str(args.get("svg", "")), "title": str(args.get("title") or "图")})


def _post(route: str, payload: dict) -> tuple[str, bool]:
    body = json.dumps(payload).encode()
    req = urllib.request.Request(f"{API}{route}", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=TIMEOUT_S) as r:
            img = json.load(r)
    except urllib.error.HTTPError as e:
        return f"出图失败：{e.read().decode(errors='replace')[:500]}", True
    except (urllib.error.URLError, TimeoutError) as e:
        return f"出图失败：连不上平台（{e}）", True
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
        result = {"tools": [DIAGRAM, TOOL]}
    elif method == "tools/call":
        fn = diagram if msg["params"].get("name") == "draw_diagram" else draw
        text, err = fn(msg["params"].get("arguments", {}))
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

# 9 跨框架协议：MCP 工具与 A2A 远程 Agent
<!-- minutes: 20 -->
<!-- know: MCP 协议, A2A Agent Card, 跨团队协作, 工具与技能中心 -->
<!-- gpu: no -->

到目前为止，团队里所有 Agent 都在同一个进程、同一个框架里。真实组织里不会这样：工具由平台组维护，评审 Agent 是 QA 团队的服务，客服 Agent 是另一个部门用别的框架写的。这时需要两个协议：

| 协议 | 连接什么 | 方向 | 对方暴露什么 | 本课 |
|---|---|---|---|---|
| **MCP**（Model Context Protocol） | Agent ↔ 工具 / 资源 | 垂直：Agent 调用能力 | 工具清单 + JSON Schema，调用即返回 | minishop 工具做成 MCP 服务器，LangGraph 和 Agents SDK 共用 |
| **A2A**（Agent2Agent） | Agent ↔ Agent | 水平：委托一个任务给另一个 Agent | Agent Card（能力描述）+ 任务生命周期（working → completed / input-required） | QA 团队的评审 Agent 做成 A2A 服务，我们的 Lead 远程调用 |

关键区别：MCP 工具是**透明**的（你知道它做什么、参数是什么），A2A Agent 是**不透明**的（你只知道它声称的技能，内部用什么模型、什么提示、什么工具都看不到）。不透明意味着它的输出必须经过验收，不能直接信。

## 一个 MCP 服务器，两个框架共用
把 minishop 的只读工具写成一个标准 MCP 服务器（`lib/shop_mcp_server.py`，mcp 2.x 的 `MCPServer`，stdio 传输）。先用官方 `mcp.Client` 连上去看它暴露了什么：

```python
import json
import team_lab as L
ss.code(L.MCP_SERVER.read_text(), "python", "lib/shop_mcp_server.py")
shop = L.make_shop("minishop-09")
tools = L.run_async(L.mcp_list(shop))
ss.table([[t.name, t.description, json.dumps(t.input_schema, ensure_ascii=False)] for t in tools],
         ["工具", "描述", "inputSchema"], "MCP 服务器暴露的工具清单（tools/list）")
```

> 思考：MCP 服务器是一个独立进程，Agent 通过 stdin/stdout 跟它说 JSON-RPC。和直接 import 一个 Python 函数比，多出来的这层进程边界带来了什么（权限、版本、语言无关）？代价是什么？

## LangGraph 和 Agents SDK 接同一个服务器
- **OpenAI Agents SDK** 原生支持：`MCPServerStdio` 作为 `mcp_servers=[...]` 传给 Agent，运行时自动 `tools/list` 和 `tools/call`；
- **LangGraph / LangChain**：官方适配包 `langchain-mcp-adapters` 目前还要求 `mcp<2`，这里用 `lib` 里 20 行的适配器把 MCP 工具转成 `StructuredTool`（schema 直接用服务器给的 `input_schema`）。

两边问同一个问题，看它们是不是用同一套工具得出同样的结论：

```python
import sys
from agents import Agent, Runner
from agents.mcp import MCPServerStdio
from langchain.agents import create_agent
L.sdk_offline_tracing()
Q = "minishop 现在有哪些测试文件存在失败？每个文件失败几条？用一句话回答。"
m = L.BOOK.mark()
async with MCPServerStdio(params={"command": sys.executable, "args": [str(L.MCP_SERVER), str(shop)]}, name="minishop", client_session_timeout_seconds=60) as srv:
    sdk_agent = Agent(name="sdk-mcp", instructions="用工具查证后回答。", model=L.sdk_model(), model_settings=L.sdk_settings(), mcp_servers=[srv])
    sdk_ans = (await Runner.run(sdk_agent, Q, hooks=L.sdk_hooks())).final_output
lg_agent = create_agent(L.chat("langgraph-mcp"), L.mcp_tools(shop), system_prompt="用工具查证后回答。", name="lg_mcp")
lg_out = lg_agent.invoke({"messages": [("user", Q)]})
ss.compare("OpenAI Agents SDK + MCPServerStdio", sdk_ans, "LangGraph + MCP 适配器", lg_out["messages"][-1].content, "同一个 MCP 服务器，两个框架")
L.BOOK.table(m, "两边的花费")
```

> 思考：两个框架拿到的工具描述完全一样。如果平台组把 `run_tests` 的描述改了（比如加了一句「只在必要时调用」），两个团队的 Agent 行为都会变。工具描述算不算「接口」？要不要版本号？

## A2A：QA 团队的远程评审 Agent
QA 团队把评审 Agent 部署成一个 A2A 服务（这里在后台线程里起一个 uvicorn）。别的团队只需要知道它的地址：先取 `/.well-known/agent-card.json` 看它会什么，再发任务。

```python
srv_a2a, url = L.start_a2a_reviewer()
card = L.run_async(L.a2a_fetch_card(url))
ss.code(json.dumps(L.card_dict(card), ensure_ascii=False, indent=1), "json", f"{url}/.well-known/agent-card.json")
```

Agent Card 回答三个问题：**它是谁**（name / version）、**它会什么**（skills，带示例和输入输出格式）、**怎么连**（supported_interfaces：JSON-RPC / REST / gRPC 和协议版本）。注意它不暴露模型、提示词和成本。

> 思考：Agent Card 里的 skills 是对方**自己声称**的能力。你怎么知道它真的会、而且一直会？（提示：和第 7 课「不让生成者自评」是同一个问题。）

## 发一个任务：任务生命周期
A2A 的调用单位是**任务**（Task），它有状态：`submitted → working → completed`，也可以停在 `input-required`（需要调用方补信息）。结果以 **artifact** 形式返回。

```python
spec = "apply_discount(price, pct)：按百分比打折，pct 在 0~100 之间，否则 ValueError。返回保留两位小数。"
code = (shop / "minishop/pricing.py").read_text()
r = L.run_async(L.a2a_send(url, f"规格：{spec}\n\n代码：\n```python\n{code}\n```"))
ss.kv({"任务最终状态": r.get("state"), "收到的事件": ", ".join(r["events"]), "artifact（评审结果）": r["artifact"]}, "一次 A2A 任务")
```

> 思考：远程评审返回的是一段 JSON 文本。我们的系统要怎么处理「对方返回了格式不对的东西」「对方超时」「对方说 input-required」这三种情况？哪种应该重试、哪种应该转人工？

## 把远程 Agent 接进我们的团队
最后把两者组合：我们的 Lead 用 **MCP 工具**读代码，用 **A2A** 把评审委托给 QA 团队，自己汇总。对 Lead 来说，远程 Agent 就是一个普通工具——但它的结果要被当成「外部意见」而不是「事实」。

```python
from langchain_core.tools import tool

@tool
def ask_qa_reviewer(spec: str, code: str) -> str:
    """把一段代码和它的规格发给 QA 团队的远程评审 Agent（A2A），返回评审 JSON。"""
    return L.run_async(L.a2a_send(url, f"规格：{spec}\n\n代码：\n```python\n{code}\n```"))["artifact"]

lead = create_agent(L.chat("lead"), L.mcp_tools(shop) + [ask_qa_reviewer], name="lead",
                    system_prompt="你是技术负责人。用工具读代码，把需要评审的函数交给 QA 远程评审，再用测试结果核对评审意见是否属实，最后汇总。")
m = L.BOOK.mark()
out = lead.invoke({"messages": [("user", "评审 minishop/inventory.py 的 reserve 函数是否符合它的 docstring，并用测试结果核对。")]}, {"recursion_limit": 20})
L.show_trace(out["messages"], "Lead：MCP 读代码 + A2A 委托评审 + 测试核对")
L.BOOK.table(m, "这次协作的账（a2a-reviewer 在真实场景里是 QA 团队的账单）")
srv_a2a.should_exit = True
```

> 思考：这次运行里 `a2a-reviewer` 的花费出现在我们的账本上，只是因为它和我们跑在同一个进程。真实跨团队时你看不到对方的 token 用量，成本和配额要怎么谈？A2A 协议里有没有地方放这些信息？

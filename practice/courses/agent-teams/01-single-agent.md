# 1 单 Agent 基线：一个循环、几件工具
<!-- minutes: 15 -->
<!-- know: Agent 循环, 工具调用, ReAct, create_agent, 上下文增长 -->
<!-- gpu: no -->

讨论多 Agent 之前，先把单 Agent 跑透：它就是「模型 ↔ 工具」的循环。这一课先用 `StateGraph` 手搭这个循环，再换成 LangChain 1.x 的 `create_agent`（底层也是 LangGraph），最后在练习项目 minishop 上跑一次诊断任务，量出单 Agent 的**上下文随步数增长**——这是后面所有多 Agent 设计要解决的第一个问题。

## 练习项目 minishop
一个带 bug 的小商城：折扣、购物车、库存、小票四个模块，`pytest` 有 10 条用例，现在 7 条失败。这个项目贯穿全课，第 11 课由一支 AI 团队把它修好。

```python
import team_lab as L
shop = L.make_shop("minishop-01")
r = L.pytest_run(shop)
ss.tree(shop, "minishop/")
ss.kv({"通过": r["passed"], "失败": r["failed"]}, "初始 pytest")
ss.code(r["tail"].split("short test summary info")[-1], "bash", "失败摘要")
```

> 思考：这 7 条失败背后有几个**独立**的根因？哪几个可以并行交给不同的人修，哪几个会改同一个文件？

## 手搭循环：两个节点一条回边
ReAct 循环在 LangGraph 里只有两个节点：`model`（让模型决定下一步）和 `tools`（执行工具调用），`tools_condition` 看最后一条消息有没有工具调用来决定回到 `tools` 还是结束。状态只有一个字段 `messages`，reducer 是 `add_messages`（追加）。

| 部件 | 作用 | 常见误区 |
|---|---|---|
| `MessagesState` | `messages` 字段 + `add_messages` reducer | 自己定义成普通 list 会被覆盖而不是追加 |
| `ToolNode` | 并发执行一条 AI 消息里的所有工具调用 | 工具抛异常默认会被包成错误消息回给模型，不会让图崩 |
| `tools_condition` | 有工具调用 → `tools`，否则 → END | 没有步数上限时模型可以无限调工具，要靠 `recursion_limit` |

```python
from langgraph.graph import StateGraph, MessagesState, START, END
from langgraph.prebuilt import ToolNode, tools_condition

tools = L.shop_tools(shop)
llm = L.chat("单 Agent").bind_tools(tools)

def model(state: MessagesState):
    return {"messages": [llm.invoke(state["messages"])]}

g = StateGraph(MessagesState)
g.add_node("model", model)
g.add_node("tools", ToolNode(tools))
g.add_edge(START, "model")
g.add_conditional_edges("model", tools_condition)
g.add_edge("tools", "model")
react = g.compile()
ss.code(react.get_graph().draw_mermaid(), "bash", "手搭的 ReAct 图（mermaid）")
```

> 思考：`ToolNode` 会把一条 AI 消息里的多个工具调用**并发**执行。如果两个调用都是 `write_file` 写同一个文件，会发生什么？单 Agent 内部其实已经有并发问题了。

## 跑一次诊断任务
任务：找出所有测试失败的根因，给出修复建议，不改代码。判分是确定性的：报告里是否点到 6 个根因（折扣公式、折扣范围校验、购物车累加、数量校验、库存不足、小票未实现）。

```python
import time
TASK = "这是 minishop 项目。先跑测试，再读相关源码，找出所有测试失败的根因（一个根因一条），每条给出修复建议。不要修改代码。最后用中文列表输出。"
m, t0 = L.BOOK.mark(), time.time()
out = react.invoke({"messages": [("system", "你是资深 Python 工程师。"), ("user", TASK)]}, {"recursion_limit": 30})
single = {"secs": time.time() - t0, **L.BOOK.total(m), "grade": L.grade_diagnosis(out["messages"][-1].content), "calls": L.BOOK.since(m)}
L.show_trace(out["messages"], "单 Agent 诊断轨迹")
ss.table([[k, "✓" if v else "✗"] for k, v in single["grade"].items()], ["根因", "命中"], f"判分：{sum(single['grade'].values())}/6")
```

> 思考：判分只看关键词，可能有误判（说到了但说错，或者换了个说法没匹配上）。第 7 课会讲为什么验收要「确定性检查在先、模型评审在后」，这里的关键词判分属于哪一类，有什么盲区？

## 上下文随步数增长
每次调模型都要把**整段历史**重新发一遍。读的文件越多，后面每一步越贵、越慢，注意力也越分散。下面把每次调用的输入 token 画出来：

```python
pts = [(i + 1, c["in"]) for i, c in enumerate(single["calls"])]
ss.line({"每次调用的输入 token": pts, "其中缓存命中": [(i + 1, c["cached"]) for i, c in enumerate(single["calls"])]},
        "单 Agent：上下文只增不减", x="第几次模型调用", y="token")
ss.kv({"模型调用次数": single["calls"].__len__(), "累计输入 token": single["in"], "缓存命中": single["cached"],
       "输出 token": single["out"], "花费": f"{single['yuan']:.4f} 元", "墙钟耗时": f"{single['secs']:.1f}s"}, "单 Agent 基线")
```

DeepSeek 的前缀缓存让重复的历史前缀便宜很多（命中价约为未命中的 1/30），所以账单涨得比 token 慢；但**注意力不会因为缓存变便宜**，历史越长越容易漏看。多 Agent 的第一个动机就是：让每个子 Agent 只看自己那一份。

> 思考：缓存命中率高说明什么？如果中途有人往系统提示里插了一句话（比如加了当前时间），命中率会怎样变化？

## 换成 create_agent：同一张图，多了中间件
LangChain 1.x 的 `create_agent` 是生产里更常用的写法：同样是 model ↔ tools 循环，但多了中间件钩子（调用前后、工具前后），后面会用它的 `HumanInTheLoopMiddleware`、`ModelCallLimitMiddleware`。看它编出来的图和我们手搭的有什么不同：

```python
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
agent = create_agent(L.chat("create_agent"), tools, system_prompt="你是资深 Python 工程师。", name="diagnoser",
                     middleware=[ModelCallLimitMiddleware(run_limit=12, exit_behavior="end")])
ss.code(agent.get_graph().draw_mermaid(), "bash", "create_agent 编出来的图")
L.src(create_agent, grep="def create_agent", max_lines=30, title="langchain/agents/factory.py · create_agent（签名）")
```

> 思考：`ModelCallLimitMiddleware(run_limit=12)` 和 LangGraph 的 `recursion_limit=30` 都在限步数。一个在「模型调用」层面计数，一个在「超步」层面计数，哪个更适合当成本护栏？

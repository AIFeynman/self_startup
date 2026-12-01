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
ss.note("盯「失败」数量（7 条）和失败文件名：4 个模块各有独立失败点，这就是后面拆给多个专家并行排查的自然边界。")
```

> 思考：这 7 条失败背后有几个**独立**的根因？哪几个可以并行交给不同的人修，哪几个会改同一个文件？

## 手搭循环：两个节点一条回边
把 `StateGraph` 想象成诊室里传递的一份**病历字典** `{"messages": [...]}`：每个 **Node（节点）** 是一位医生，读当前字典、只返回自己新写的增量（比如 `model` 节点返回 `{"messages": [ai_msg]}`）；**Reducer（合并器）** 决定这份增量怎么合进旧病历——普通字段会直接覆盖旧值，而 `add_messages` 会把新消息追加到列表末尾；**Edge（边）** 决定下一站去哪（模型发出工具调用就转去 `tools` 节点执行再绕回 `model`，没有工具调用就去 `END`）。而 **`recursion_limit`**（比如设为 30）就像“最多转诊 30 次”的安全熔断线：防止模型反复查同一个报错文件陷入死循环，一旦超限就强制停机。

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
ss.note("先看轨迹里的工具调用顺序（先跑测试再逐个读文件），再看判分表里有没有漏掉某个根因——单 Agent 在小仓库里通常能全中，但所有文件内容都堆进了同一条消息历史。")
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
ss.note("盯两条线之间的距离：总输入 token 随步数单调上升（每次都要重发全量历史），缓存命中紧贴总输入说明前缀缓存摊薄了费用，但上下文窗口和注意力压力依然线性膨胀。")
```

**动手改一改**：把上一步的 `recursion_limit` 从 `30` 改成 `4` 后重跑 → 预期：图在读完部分文件前抛出 `GraphRecursionError`，无法产出完整报告 → 说明：步数上限既是防死循环的安全阀，设太紧也会把正常多步探索腰斩。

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

## 对照与防坑
| 维度 | 本课单 Agent 小实验 | 工业界大规模单 Agent 实战 |
|---|---|---|
| 上下文管理 | 4 个小文件全塞进历史，缓存兜底 | 数百文件会迅速撑爆上下文并稀释注意力，必须做裁剪/摘要或拆子 Agent |
| 步数与成本护栏 | `recursion_limit=30` 防死循环 | 叠加模型调用上限、token 预算上限、单工具超时三道护栏 |
| 工具并发 | `ToolNode` 默认并发执行同轮工具调用 | 写操作工具必须加锁或串行，否则同轮两次写同一文件会静默覆盖 |

- **防坑 1（破坏前缀缓存）**：不要在每轮 system prompt 里动态拼当前时间戳或随机 ID，否则缓存命中率归零、账单立刻暴涨。
- **防坑 2（盲信 `recursion_limit`）**：一次超步可能包含多条并发工具调用或子图调用，控成本要优先按「模型调用次数 + 真实 usage」记账。

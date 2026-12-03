# 0 全景：Agent Teams 参考架构与框架选型
<!-- minutes: 15 -->
<!-- know: Agent Teams 参考架构, Orchestrator-Worker, 谁干活谁不裁决, 协调开销 Coordination Overhead, MAST 多 Agent 失败分类 -->
<!-- gpu: no -->

一个人带一群 AI，和带一群人一样，难点不在「每个人会不会干活」，而在**分工、交接、验收和成本**。这门课把深度学习板块里那套 Agent Teams 参考架构，逐层落到真实框架的原语上，每个模式都用 DeepSeek（`deepseek-v4-flash`）真跑一遍，看轨迹、看谁做了什么、花了多少钱。

这一课先对齐地图、选好框架、确认 DeepSeek 连得通、记账准确。

先把一个常见误区说透：**多 Agent Teams 不是默认比单 Agent 更强**。比如要修一个 200 行脚本里的日期格式 bug，单个 Agent 读完文件 30 秒就能改好、只花约 2000 token；如果硬拆成“产品 + 开发 + 测试”三个 Agent 互相写文档交接，光同步上下文就要烧掉 15000 token、慢 3 倍，还容易在传话时漏掉细节。反过来，如果要同时巡检 20 个微服务的日志再汇总事故报告，单 Agent 会被十几万行日志撑爆注意力，拆成多个只看各自服务的子 Agent 才划算——多 Agent 的本质，是拿**协调成本**去换**并行度、上下文隔离和权限分立**。

## 参考架构：六层，各自落到哪个框架原语
参考架构从上到下六层。右边两列是这门课用来实现它的原语——同一个概念在不同框架里叫法不同，记住「它在架构里干什么」比记 API 名重要。

| 层 | 职责 | LangGraph（主线） | OpenAI Agents SDK（对照） | 课 |
|---|---|---|---|---|
| 人类负责人 | 目标、优先级、关键批准、验收 | `interrupt()` + `Command(resume=…)` | `needs_approval` 工具 / guardrail | 6、11 |
| 主 Agent（Lead） | 准入、研判、拆解、协调、汇总；Policy / Mandate | Supervisor 节点、子 Agent 当工具 | `agent.as_tool()` | 2 |
| 工单板与调度 | 状态、依赖、派工、并发、重试、恢复续办；「没有工单不干活」 | `StateGraph` 状态 + reducer、`Send` 扇出、checkpointer | （无内建，需外接） | 3、5 |
| 子 Agent 执行 | 独立会话 / 工作目录 / 超时 / 结构化汇报；工具、上下文与记忆 | 子图、`create_agent`、`Store` | `Agent` + `handoffs` | 1、4、8 |
| 验收流水线 | 产物+测试 → 独立评审 → 真实入口验证 → 人工批准 → 回写 | 评审节点 + 测试门禁节点 + interrupt | output guardrail | 7、11 |
| 平台底座 | 权限、可靠性、可观测与成本 | callbacks、`stream_mode="debug"`、RetryPolicy | Tracing processors、RunHooks | 5、10 |
| 跨团队协议 | 工具与 Agent 跨框架、跨团队互通 | MCP 工具适配、A2A 客户端 | `MCPServerStdio` | 9 |
| 进阶：管理科学与 Meta-Agent 治理 | 防群体思维、动态重组、反事实检验、可逆轨迹分叉与权限衰减 | `get_state_history` / `update_state` 分叉、证据聚合、声明式 `Grant` | （对照 Shepherd / NeurIPS 2026 治理原则） | 12、13 |

还有三条贯穿全课的原则，后面每课都会用实验验证：

| 原则 | 意思 | 不遵守会怎样 |
|---|---|---|
| **谁干活谁不裁决** | 生成者不能给自己的产出打分；裁决交给独立评审 + 确定性测试 | Anthropic 报告过自评偏宽：Agent 倾向于说自己做完了（第 7 课实测） |
| **没有工单不干活** | 每个子 Agent 的工作都挂在一张有验收标准的工单上 | 做了没人要的事、重复做、做完没人验 |
| **协调有成本** | 多一个 Agent 就多一份系统提示、多一次交接、多一处信息丢失 | Anthropic 的多 Agent 研究系统 token 用量约为普通对话的 15 倍；Google 的 *Towards a Science of Scaling Agent Systems* 报告顺序依赖型任务上多 Agent 全面退化（第 3 课实测） |

```python
import team_lab as L
ss.table([
    ["人类负责人", "interrupt / Command(resume)", "目标、批准、验收"],
    ["主 Agent", "Supervisor 节点 · 子 Agent 当工具", "拆解与汇总"],
    ["工单板与调度", "StateGraph + reducer · Send · checkpointer", "依赖、并发、重试、续办"],
    ["子 Agent 执行", "create_agent 子图 · Store · Handoff", "独立上下文、工具、记忆"],
    ["验收流水线", "生成者 / 评审者分离 · pytest 门禁", "谁干活谁不裁决"],
    ["平台底座", "callbacks · debug stream · tracing", "权限、可观测、成本"],
], cols=["层", "LangGraph 原语", "要解决的问题"], title="参考架构 → 框架原语")
ss.note("盯右边两列：同一套六层职责在不同框架里只是原语名字不同；记住每层要解决的问题（隔离、续办、门禁、账本），换框架也能照样搭。")
```

> 思考：表里「工单板」这一层在 OpenAI Agents SDK 里写的是「无内建」。如果你只用 handoff 搭团队，工单的状态、依赖和重试会落到哪里？出问题时你从哪里查？

## 选型：为什么 LangGraph 做主线
下面的数字是 2026-11-29 用 `gh api repos/<owner>/<repo>` 和 PyPI 核实的（star、最近推送、License、最新版本）。

| 项目 | Star | 最近推送 | 版本 | 定位 | 本课怎么用 |
|---|---|---|---|---|---|
| **langchain-ai/langgraph** | 45.6k | 2026-11-29 | 1.2.24 | 有状态图 + checkpointer + interrupt + Send，LangChain 1.x 的 `create_agent` 也跑在它上面 | **主线** |
| openai/openai-agents-python | 30.9k | 2026-11-29 | 0.26.0 | 轻量：Agent / Runner / Handoff / Guardrail / Tracing，可接任何 OpenAI 兼容接口 | 对照（第 4、9、10 课） |
| crewAIInc/crewAI | 61.4k | 2026-11-29 | 1.15.45 | 角色 + 任务的高层抽象，上手最快 | 不选：抽象层高，状态与恢复不透明，不利于拆机制 |
| microsoft/autogen | 62.0k | 2026-11-12 | — | 对话式多 Agent 的先驱 | 不选：仓库已归档（archived），后继是 Microsoft Agent Framework（PyPI `agent-framework` 1.26.0） |
| google/adk-python | 22.4k | 2026-11-28 | 2.15.1 | Google 的 Agent 开发套件，2.0 加强确定性图工作流 | 不选作主线：与 Gemini / Vertex 绑定较深；A2A 协议我们直接用官方 SDK |
| a2aproject/A2A + a2a-python | 26.7k / 2.3k | 2026-11-27 | a2a-sdk 1.3.1 | 跨团队、跨框架的 Agent 互调协议（Agent Card + 任务） | 第 9 课 |
| modelcontextprotocol/python-sdk | 25.0k | 2026-11-17 | mcp 2.3.0 | 工具与资源的标准协议 | 第 9 课 |
| langchain-ai/langgraph-supervisor-py | 1.6k | 2026-07-15 | 0.0.31 | 预制 supervisor | 不用：仓库已归档，官方改推「子 Agent 当工具」的写法（第 2 课） |
| langchain-ai/langgraph-swarm-py | 1.6k | 2026-10-28 | 0.1.0 | 预制 swarm（去中心化交接） | 第 4 课 |

选 LangGraph 的三个理由，都是这门课要拆的机制：**状态显式**（工单板就是图状态 + reducer）、**持久化执行**（checkpointer 让崩溃后续办成为一行代码）、**人机中断是一等公民**（`interrupt()` 能在任意节点暂停等人）。OpenAI Agents SDK 则把 handoff 和 guardrail 做得最省事，正好做对照。

```python
import json
ss.kv(L.versions(), "本课独立环境里的框架版本")
ss.kv({"LangGraph 仓库": "当前目录（tag 1.2.24）", "源码根": "libs/langgraph/langgraph/",
       "Pregel 执行引擎": "libs/langgraph/langgraph/pregel/main.py"}, "源码位置")
ss.note("确认版本非空且能定位到 LangGraph 源码根：后面每课都会用 `L.src(...)` 直接读真实实现，而不是背二手教程。")
```

> 思考：CrewAI star 最多、上手最快，为什么工业部署里反而常见「原型用 CrewAI，上线换 LangGraph」？想想「崩溃后从哪里续」「人批准时进程是不是要一直挂着」这两个问题。

## LangGraph 的执行模型：超步（superstep）
LangGraph 的图不是「调函数」，而是 Google Pregel 式的**超步**：每一步找出所有该跑的节点并发执行，它们写回的更新按 reducer 合并进状态，然后存一个 checkpoint，再算下一步。多 Agent 里几乎所有工程性质都从这里来：

- 并行：同一超步里的节点（包括 `Send` 派出去的）并发跑；
- 合并：并发写同一字段必须有 reducer（比如列表相加），否则报 `InvalidUpdateError`；
- 续办：每个超步结束都有 checkpoint，崩了从最后一个超步重来，已完成的节点不重跑。

先看 `StateGraph.add_node` 和 `Send` 的真实源码：

```python
from langgraph.graph import StateGraph
from langgraph.types import Send
L.src(Send, max_lines=40, title="langgraph/types.py · Send（把一份私有输入派给某个节点）")
```

> 思考：`Send("worker", {"ticket": t})` 派出去的输入不是全局状态，而是一份私有输入。这对「子 Agent 上下文隔离」意味着什么？

## DeepSeek 连通与记账
所有 Agent 都调 `deepseek-v4-flash`（OpenAI 兼容接口 `https://api.deepseek.com`）。两件工程细节：

1. **关掉思考模式**：v4-flash 默认带推理（`reasoning_content`），多轮工具调用时框架要回传推理内容，LangChain / Agents SDK 都不会；`lib/team_lab.py` 统一传 `extra_body={"thinking": {"type": "disabled"}}`。
2. **按 Agent 记账**：LangChain 侧用一个 callback 在 `on_chat_model_start` 记下 Agent 名（来自 `metadata`），`on_llm_end` 读 `usage_metadata`；Agents SDK 侧用 `RunHooks.on_llm_end`。价格按缓存命中 / 未命中 / 输出分别计，单格超 2 元或全课超 60 元自动抛 `ss.OverBudget`。

```python
m = L.BOOK.mark()
reply = L.ask("用一句话说明 orchestrator-worker 模式是什么。", agent="连通测试")
r = L.BOOK.since(m)[-1]
ss.kv({"回答": reply, "输入 token": r["in"], "缓存命中": r["cached"], "输出 token": r["out"],
       "这次花费": f"{r['yuan']:.5f} 元", "单价(USD/百万 token：命中/未命中/输出)": ss.PRICE[L.MODEL]}, "DeepSeek 一次真实调用")
ss.note("盯「缓存命中」与「这次花费」：首次调用通常缓存命中为 0，单次只花几厘钱；全课靠 `L.BOOK` 实时累加并在超限前熔断，防止死循环把账单打穿。")
L.src(L.Book.add, title="lib/team_lab.py · Book.add（按 usage 记账 + 预算熔断）")
ss.spent()
```

**动手改一改**：把上面 `L.ask(...)` 里的问题再原样运行一次（或改成带相同前缀的新问题） → 预期：第二次「缓存命中」跳升、单次花费明显低于首次 → 说明：DeepSeek 的前缀缓存只对完全一致的前缀生效，系统提示稳定是省钱的前提。

> 思考：记账是在**每次模型调用后**按真实 usage 算的。为什么不在任务开始前估算一个总价、超了就不跑？两种方式各适合挡住哪类失控？

## 对照与防坑
| 维度 | 本课小实验 | 工业界多 Agent 生产落地 |
|---|---|---|
| 框架选型 | 单机 SQLite + 内存状态，方便看清原语 | 持久化数据库（Postgres checkpointer）+ 队列/分布式调度 |
| 成本护栏 | 单格 `CELL_CAP` + 全课 `COURSE_CAP` 硬熔断 | 按租户/任务/Agent 分级配额 + 软上限人工审批 + 异常告警 |
| 模型接口 | 统一关闭 `thinking` 避免框架不回传推理字段 | 需为不同角色混用模型（路由用小模型、复杂规划/评审用强模型） |

- **防坑 1（先上多 Agent 再想问题）**：能用单 Agent + 好工具解决的，不要硬拆多 Agent；协调本身就有 3–15× 的 token 放大。
- **防坑 2（只看框架封装不看状态模型）**：选框架时先问三个问题——崩溃后从哪续、等人审批时进程要不要常驻、并发写状态怎么合并。

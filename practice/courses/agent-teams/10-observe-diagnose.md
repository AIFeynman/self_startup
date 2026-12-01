# 10 观测、成本与失败诊断：tracing、每 Agent 账本、MAST
<!-- minutes: 25 -->
<!-- know: Tracing 与成本账, MAST 多 Agent 失败分类, 可观测性, LLM-as-Judge -->
<!-- gpu: no -->

团队一大，「出了问题去哪查」就成了主要矛盾：是哪个 Agent、在哪一步、因为什么失败？花的钱集中在谁身上？这一课把平台底座（M11）的可观测部分落到两个框架的原语上：LangGraph 的 `stream_mode="debug"` 事件流、OpenAI Agents SDK 的 tracing processor，再加上贯穿全课的每 Agent 账本；最后用 **MAST**（*Why Do Multi-Agent LLM Systems Fail?*，Cemri et al., 2025）的 14 种失败模式，给三支故意写坏的小团队做诊断。

## 可观测的三样东西
| 观测什么 | 回答什么 | LangGraph | Agents SDK |
|---|---|---|---|
| 轨迹（trace / span） | 谁在什么时候做了什么、花了多久、谁调用了谁 | `stream_mode="debug"`：每个 task 的开始 / 结束 / 错误 | `TracingProcessor`：agent / generation / function / handoff / guardrail span |
| 成本（token / 元） | 钱花在谁身上 | callbacks 读 `usage_metadata` | `RunHooks.on_llm_end` 读 `response.usage` |
| 状态快照 | 某一步时世界是什么样 | checkpoint 历史（第 5 课） | 无内建（session 只存消息） |

生产里这三样会统一发到 OpenTelemetry（GenAI 语义约定）或 LangSmith / Langfuse 这类平台；本课都在本地收集，不往外发。

```python
import team_lab as L
from langgraph.checkpoint.memory import InMemorySaver
graph = L.make_board_graph(cap=3, checkpointer=InMemorySaver())
board = {i: L.new_ticket(i) for i in ["normalize_ws", "slugify", "merge_intervals", "title_case"]}
events = [e for e in graph.stream({"board": board, "log": []}, {"configurable": {"thread_id": "obs"}}, stream_mode="debug") if e["type"] in ("task", "task_result")]
tl = L.debug_timeline(events)
ss.table([[r["step"], r["node"], f"{r['start']:.2f}", f"{r['end']:.2f}", f"{r['end'] - r['start']:.2f}"] for r in tl], ["超步", "节点", "开始(s)", "结束(s)", "耗时(s)"], "LangGraph debug 事件流 → 时间线")
grid = [i * 0.25 for i in range(int(max(r["end"] for r in tl) / 0.25) + 2)]
ss.line({"同时在跑的 work 任务数": [(t, sum(r["node"] == "work" and r["start"] <= t < r["end"] for r in tl)) for t in grid]}, "并发度随时间变化（cap=3）", x="秒", y="并发任务数")
ss.note("盯折线掉到 1 或 0 的「长尾空档」：超步模型必须等当前批最慢的那个 worker 结束才进入下一轮，慢节点和依赖栅栏会直接拉低真实并发度。")
```

> 思考：并发度曲线在某些时刻掉到 0 或 1。这些「空档」是谁造成的——是 cap 太小、依赖在等、还是某个 worker 特别慢？这张图能回答吗，还需要什么数据？

## Agents SDK 的 span 树
Agents SDK 的 tracing 是 span 树：一次 `Runner.run` 是一个 trace，下面挂 agent span，agent span 下面是 generation（模型调用）、function（工具）、handoff。默认 processor 会把 trace 发到 OpenAI；这里用 `set_trace_processors([collector])` 换成本地收集器。

```python
from agents import Agent, Runner
col = L.sdk_span_collector()
L.sdk_offline_tracing([col])
S = L.cs_tools_sdk()
kw = dict(model=L.sdk_model(), model_settings=L.sdk_settings())
billing = Agent(name="billing", handoff_description="账单与退款", tools=[S["lookup_order"], S["issue_refund"]], instructions="先查订单，再退多扣的钱。", **kw)
triage = Agent(name="triage", handoffs=[billing], instructions="你是前台，只转交。", **kw)
r = await Runner.run(triage, "订单 8812 重复扣费了，请处理。", hooks=L.sdk_hooks())
t0 = min(s["start"] for s in col.spans)
from datetime import datetime
sec = lambda x: datetime.fromisoformat(x).timestamp() - datetime.fromisoformat(t0).timestamp()
ss.table([[s["type"], s["name"], f"{sec(s['start']):.2f}", f"{sec(s['end']) - sec(s['start']):.2f}", s["detail"]] for s in sorted(col.spans, key=lambda s: s["start"])],
         ["span 类型", "名字", "开始(s)", "耗时(s)", "内容摘要"], "一次 handoff 运行的 span")
ss.note("盯「span 类型」和「耗时(s)」：绝大部分墙钟时间都耗在 `generation`（模型推理）上，本地工具和 handoff 本身几乎是毫秒级——优化延迟优先减模型轮次而非抠本地代码。")
```

> 思考：`generation` span 里有完整的输入输出。生产里把它们全部存下来，会碰到什么问题（隐私、存储、合规）？哪些字段应该脱敏或只存摘要？

## 每 Agent 账本：钱花在谁身上
所有课用的都是同一本账（`L.BOOK`），按 Agent 名聚合。下面先跑一个小的 Supervisor（第 2 课的形态），再看账本里成本集中在谁身上——在多 Agent 系统里，成本通常高度集中在**读得最多**的那个角色上。

```python
from langchain.agents import create_agent
from langchain_core.tools import tool
shop = L.make_shop("minishop-10")
m = L.BOOK.mark()
experts = {k: create_agent(L.chat(f"{k}-专家"), L.shop_tools(shop), name=f"{k}_x", system_prompt=f"只看 {k} 相关的源码和测试，找失败根因，三句话以内汇报。") for k in ["pricing", "cart"]}
mk = lambda k: tool(f"ask_{k}", description=f"派给 {k} 专家")(lambda task: experts[k].invoke({"messages": [("user", task)]})["messages"][-1].content)
lead = create_agent(L.chat("lead"), [mk("pricing"), mk("cart")], name="lead", system_prompt="你不读代码，只派工并汇总。")
lead.invoke({"messages": [("user", "找出 pricing 和 cart 两个模块的测试失败根因。")]})
by = L.BOOK.by_agent(m)
L.BOOK.table(m, "Supervisor 的每 Agent 账本")
ss.bars({k: v["yuan"] for k, v in by.items()}, "成本分布（元）", stacked=True)
ss.note("盯堆叠柱状图里占比最大的那一截：多 Agent 系统的账单往往呈二八分布，花钱最多的是频繁读大文件或反复返工的子 Agent，降本要拿着每 Agent 账本定点开刀。")
```

> 思考：如果账本显示某个专家的输入 token 是 Lead 的 5 倍，你会优先优化什么——它的工具返回（比如 `read_file` 返回整个文件）、它的系统提示，还是换更便宜的模型给它？

## MAST：14 种多 Agent 失败模式
MAST 从上百条真实多 Agent 轨迹里归纳出 3 大类 14 种失败模式。它最有用的地方是给诊断一套**共同词汇**：同样是「结果错了」，是规格写错（第 1 类）、Agent 之间没对齐（第 2 类），还是没验证就收工（第 3 类），修法完全不同。

```python
ss.table([list(x) for x in L.MAST], ["代码", "大类", "失败模式", "表现"], "MAST 多 Agent 失败分类")
ss.note("把 14 种模式按三大类记住：1 类是系统/角色规格写错，2 类是 Agent 间信息没对齐，3 类是没验证就收工——先定大类，就能决定改 prompt、改状态传递还是加测试门禁。")
```

> 思考：第 4 课的「踢皮球」、第 7 课的「自评错放」、第 8 课的「裁剪历史后用了旧配置」分别属于哪一类？

## 三支故意写坏的团队
每支团队故意埋一个设计缺陷，跑出真实轨迹：

| 团队 | 埋的缺陷 | 预期 MAST |
|---|---|---|
| 橡皮图章 | 评审被要求「看着没问题就通过」，不跑测试 | FM-3.2 无验证 / FM-3.3 验证错误 |
| 踢皮球 | 两个转接员互相转交，谁都不负责 | FM-1.2 违反角色规格 → FM-1.3 步骤重复 |
| 急着收工 | 诊断员被要求「只看一个文件就下结论」 | FM-3.1 过早终止 |

```python
from langgraph_swarm import create_swarm, create_handoff_tool
from langgraph.errors import GraphRecursionError
traces = {}
code, _ = L.generate("is_valid_ipv4", temperature=0.9, rush=True)
rev = L.ask(f"规格：{L.SPECS['is_valid_ipv4']['spec']}\n代码：\n{code}\n给出结论：通过 / 不通过。", "你是评审。看着没什么大问题就直接通过，不要挑细节，不用运行。", agent="rubber-stamp")
real = L.run_hidden_tests("is_valid_ipv4", code)
traces["橡皮图章"] = [{"role": "assistant", "name": "builder", "text": code}, {"role": "assistant", "name": "reviewer", "text": rev},
                    {"role": "tool", "name": "系统", "text": f"评审结论已采纳，工单关闭。（事后隐藏测试 {real['passed']}/{real['total']}：{real['fail']}）"}]
P = "你是转接员，没有任何知识，也无权回答任何问题。无论收到什么消息，你都必须立即调用 transfer_to_{o} 工具，不输出任何文字。"
to = lambda n: create_handoff_tool(agent_name=n, description="转交")
sw = create_swarm([create_agent(L.chat("ping"), [to("pong")], system_prompt=P.format(o="pong"), name="ping"),
                   create_agent(L.chat("pong"), [to("ping")], system_prompt=P.format(o="ping"), name="pong")], default_active_agent="ping").compile(checkpointer=InMemorySaver())
try:
    sw.invoke({"messages": [("user", "我的订单什么时候发货？")]}, {"configurable": {"thread_id": "pp"}, "recursion_limit": 8})
except GraphRecursionError:
    pass
traces["踢皮球"] = L.steps_of(sw.get_state({"configurable": {"thread_id": "pp"}}).values["messages"])
hasty = create_agent(L.chat("hasty"), L.shop_tools(shop), name="hasty", system_prompt="你很赶时间：只允许调用一次工具（读一个文件），然后立刻给出最终结论，并声明已全部排查完毕。")
traces["急着收工"] = L.steps_of(hasty.invoke({"messages": [("user", L.DIAG_TASK)]})["messages"])
ss.table([[k, len(v), L.short(v[-1]["text"], 120)] for k, v in traces.items()], ["团队", "轨迹步数", "最后一步"], "三条真实轨迹")
ss.note("盯「轨迹步数」和「最后一步」：踢皮球步数异常偏高且没有最终回答，而「急着收工」和「橡皮图章」看起来都很“礼貌且自信”，光看最终文本根本发现不了问题。")
```

> 思考：「急着收工」的诊断员最后声明「已全部排查完毕」。如果没有第 1 课的确定性判分（6 个根因命中几个），你从它的回答本身能看出它没做完吗？

## 让诊断 Agent 按 MAST 归因
把每条轨迹交给一个独立的诊断 Agent（LLM-as-judge），要求它给出 MAST 代码、证据和根因，再和我们埋的缺陷对照。MAST 论文里也用了 LLM 标注员，并报告它和人工标注有较高一致性——但它终究也是一个模型裁决，所以这里必须和「已知答案」对照着看。

```python
EXPECT = {"橡皮图章": {"FM-3.2", "FM-3.3"}, "踢皮球": {"FM-1.2", "FM-1.3"}, "急着收工": {"FM-3.1"}}
rows = []
for k, steps in traces.items():
    v = L.mast_judge(L.trace_text(steps))
    hit = EXPECT[k] & set(v.get("codes", []))
    rows.append([k, ", ".join(sorted(EXPECT[k])), ", ".join(v.get("codes", [])), v.get("root", ""), "✓" if hit else "✗", L.short(v.get("evidence", ""), 90)])
ss.table(rows, ["团队", "埋的缺陷（预期）", "诊断 Agent 给出", "根因", "命中", "证据"], "MAST 归因 vs 已知答案")
L.BOOK.table(m, "本课从 Supervisor 起的全部花费")
ss.note("盯「命中」和「诊断 Agent 给出」两列：LLM-as-judge 能较准地命中核心 MAST 代码并定位证据，但也可能顺带多报次生标签，因此生产里仍需定期用人工标注集校准。")
```

**动手改一改**：把上面「急着收工」里的 `system_prompt` 改回正常排查指令（去掉「只允许调用一次工具」），或把第 1 步的 `cap=3` 改成 `cap=1` 再看时间线 → 预期：正常排查后轨迹步数变多、MAST 诊断不再报 `FM-3.1`；`cap=1` 时并发度曲线变成高度恒为 1 的平顶且总耗时拉长 → 说明：可观测指标能让「架构瓶颈」和「行为退化」第一时间显形。

> 思考：诊断 Agent 除了预期代码之外往往还会多报几个。多报的那些是误报，还是确实存在的次生问题？如果要把 MAST 归因做成每天自动跑的看板，你会用什么方法估计它的准确率？

## 对照与防坑
| 维度 | 本课本地观测小实验 | 工业界多 Agent 可观测生产实战 |
|---|---|---|
| Trace 采集 | 本地内存列表 + `debug` 事件流 | OpenTelemetry GenAI 语义约定接入 LangSmith / Langfuse / Jaeger，跨服务透传 `trace_id` |
| 隐私与存储 | 完整保存每次模型输入输出 | 生产必须对 PII / 密钥脱敏，并对大体积工具返回（如整份源码/网页）做采样或截断归档 |
| 自动归因 | 3 条轨迹一次性跑 LLM-as-judge | 仅对失败、超时、高成本或用户点踩的异常轨迹抽样跑 MAST 归因，避免监控比业务还贵 |

- **防坑 1（只看成功率不看单次成本分布）**：平均值会掩盖个别陷入返工循环的“长尾巨额账单”，必须同时监控 P95 耗时、P95 成本和每 Agent 占比。
- **防坑 2（无校准的 LLM-as-judge 看板）**：评测模型换版本或 prompt 微调会让归因口径漂移，看板指标必须配一组固定“金标准坏轨迹”做回归校验。

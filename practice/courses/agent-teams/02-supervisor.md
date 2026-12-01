# 2 Supervisor：主 Agent 拆解、派工、汇总
<!-- minutes: 20 -->
<!-- know: Orchestrator-Worker, Supervisor 模式, Policy / Mandate 授权, 结构化汇报, 上下文隔离与污染 -->
<!-- gpu: no -->

Anthropic 的多 Agent 研究系统、Cursor 的 planner / worker、Claude Code 的 Agent Teams，骨架都是 **orchestrator-worker**：一个主 Agent 拆任务、派给几个子 Agent 各自在独立上下文里干、再汇总。这一课在 LangGraph 里用「子 Agent 当工具」的写法搭一个 Supervisor，在同一个 minishop 诊断任务上和单 Agent 基线比质量、成本和耗时。

## 主 Agent 管什么、不管什么
可以把 Supervisor（Orchestrator-Worker）想象成装修三居室的项目经理：经理自己不刷墙、不接电线，只负责把水电、木工、油漆拆成 3 张任务单派给师傅，最后验收汇总。如果经理手里也拎着扳手、顺手自己下场拆橱柜（**越权亲自干活**），结果就是师傅闲着、经理的上下文被几千行源码塞满，退化成更贵更慢的“单人包工队”；反过来，如果每个师傅拧一颗螺丝都要回来请示，经理又会成为整支团队的**串行瓶颈**，一忙起来还容易漏派某个工种。

参考架构里主 Agent（M4）有五个职责，加一份 **Mandate**（授权清单）：它能做什么、不能做什么。

| 职责 | 做什么 | 这一课的落法 |
|---|---|---|
| 准入 | 判断任务该不该接、缺不缺信息 | 系统提示：信息不足就先问 |
| 研判 | 搞清任务涉及哪些模块 | Lead 只看文件列表，不读源码 |
| 拆解 | 一个子任务一个负责人，写清验收标准 | 每个模块派一个专家 |
| 协调 | 并行派发、处理冲突 | 一条消息里同时发多个工具调用 → 并发 |
| 汇总 | 合并结构化汇报，去重、排优先级 | Lead 写最终报告 |

**Mandate 的关键一条：Lead 不碰代码。** 它手里只有「派工」工具，没有 `read_file`。这样 Lead 的上下文里只有各子 Agent 的**结构化汇报**，而不是几千行源码——这就是上下文隔离。

LangGraph 官方曾经有个预制包 `langgraph-supervisor`，2026-07 已归档，官方文档改推「把子 Agent 包成工具交给主 Agent」的写法：路由逻辑就是模型的工具调用，不需要额外的 handoff 状态机。

```python
import team_lab as L
from pydantic import BaseModel, Field

class Finding(BaseModel):
    test: str = Field(description="失败的测试名")
    cause: str = Field(description="根因，一句话")
    fix: str = Field(description="修复建议，一句话")

class WorkerReport(BaseModel):
    module: str
    findings: list[Finding]
    confidence: float = Field(description="0~1，对结论的把握")

import json
ss.code(json.dumps(WorkerReport.model_json_schema(), ensure_ascii=False, indent=1), "json", "子 Agent 的结构化汇报格式（WorkerReport）")
```

> 思考：为什么要求子 Agent 交**结构化**汇报，而不是一段自由文本？想想 Lead 汇总时要做的去重、排序，以及第 10 课要做的「从轨迹里统计谁漏报了什么」。

## 定义三个模块专家
每个专家是一个独立的 `create_agent`：自己的系统提示、只读工具、`response_format=WorkerReport`。它们之间互相看不到对方的对话。

```python
from langchain.agents import create_agent
from langchain_core.tools import tool

shop = L.make_shop("minishop-02")
SCOPES = {"pricing": "minishop/pricing.py 与 tests/test_pricing.py",
          "cart": "minishop/cart.py、minishop/report.py 与 tests/test_cart.py、tests/test_report.py",
          "inventory": "minishop/inventory.py 与 tests/test_inventory.py"}
workers = {k: create_agent(L.chat(f"{k}-专家"), L.shop_tools(shop), response_format=WorkerReport, name=f"{k}_expert",
                           system_prompt=f"你只负责 {v}。只读不改。先跑对应测试，再读源码，找出每个失败测试的根因。")
           for k, v in SCOPES.items()}

def as_tool(key):
    @tool(f"ask_{key}_expert", description=f"把任务派给 {key} 模块专家（负责 {SCOPES[key]}），返回结构化诊断。")
    def _t(task: str) -> str:
        r = workers[key].invoke({"messages": [("user", task)]}, {"recursion_limit": 20})
        return r["structured_response"].model_dump_json()
    return _t

dispatch_tools = [as_tool(k) for k in SCOPES]
ss.table([[t.name, t.description] for t in dispatch_tools], ["Lead 手里的工具", "说明"], "Lead 的 Mandate：只能派工，不能读代码")
ss.note("盯工具列表：Lead 没有 `read_file` 和 `run_tests`，从代码层面强制上下文隔离——它只能通过结构化派工工具拿到摘要，杜绝主会话被源码塞满。")
```

> 思考：三个专家共用同一个工作区（同一份代码）。这里它们只读所以没问题。如果允许它们写，会出什么事？第 5、11 课的工单板要怎么防？

## 跑 Supervisor
Lead 拿到的是和单 Agent 一样的任务。它会在一条消息里同时调用三个派工工具（`ToolNode` 并发执行），收到三份汇报后写总报告。

```python
import time
lead = create_agent(L.chat("lead"), dispatch_tools, name="lead",
                    system_prompt="你是技术负责人。你不能读代码，只能把任务派给模块专家。一次性并行派给所有相关专家，收到汇报后去重、合并，输出最终根因清单与修复建议（中文列表）。")
m, t0 = L.BOOK.mark(), time.time()
out = lead.invoke({"messages": [("user", L.DIAG_TASK)]}, {"recursion_limit": 20})
sup = {"secs": time.time() - t0, **L.BOOK.total(m), "grade": L.grade_diagnosis(out["messages"][-1].content)}
L.show_trace(out["messages"], "Lead 视角的轨迹（只看到派工和汇报）")
L.BOOK.table(m, "Supervisor：每个 Agent 的账")
ss.note("盯账本里 `lead` 与三位专家的输入 token 占比：大头花在读源码的专家身上，Lead 自己只消费了三份精简 JSON 汇报，上下文保持干净。")
```

> 思考：Lead 的输入 token 和单 Agent 比起来是多了还是少了？三个专家加起来呢？「多 Agent 更省」和「多 Agent 更贵」哪个说法对，分母是什么？

## 和单 Agent 基线对比
在同一个任务上再跑一次单 Agent 基线（第 1 课的做法，封装在 `L.single_baseline`），放在一张表里比：

```python
single = L.single_baseline(L.make_shop("minishop-02-single"))
rows = []
for name, r in [("单 Agent", single), ("Supervisor + 3 专家", sup)]:
    rows.append([name, f"{sum(r['grade'].values())}/6", r["calls"], r["in"], r["out"], f"{r['yuan']:.4f}", f"{r['secs']:.1f}"])
ss.table(rows, ["方案", "根因命中", "模型调用", "输入 token", "输出 token", "花费(元)", "墙钟(s)"], "同一任务：单 Agent vs Supervisor")
ss.bars({"单 Agent": single["in"] + single["out"], "Supervisor": sup["in"] + sup["out"]}, "总 token", "token")
ss.note("盯「总 token」和「墙钟(s)」两列：小项目上 Supervisor 质量持平但总 token 明显翻倍（多了 Lead 与多份系统提示），并行优势和上下文隔离只在更大、更宽的仓库里才回本。")
```

在这么小的项目上，单 Agent 一个上下文就装得下全部代码，多 Agent 往往**质量持平、token 翻倍**。Anthropic 在多 Agent 研究系统的文章里给的数字是：多 Agent 用的 token 约是普通对话的 15 倍（单 Agent 约 4 倍），换来的是在「宽而浅、可并行」的研究任务上明显更好的结果；他们也明确说，需要所有 Agent 共享同一份上下文、或彼此强依赖的任务（大多数写代码任务）并不适合。

> 思考：把 minishop 换成一个 200 个文件的仓库，单 Agent 的哪条曲线会先出问题（第 1 课那张上下文增长图）？Supervisor 的哪部分成本会随之增长，哪部分不会？

## 派工覆盖检查：Lead 拆漏了怎么办
Lead 最常见的失败不是汇总错，而是**拆漏**：某个模块没派人，最终报告里自然没有它。这是可以确定性检查的——对照「应该派的范围」和「实际调用的工具」：

```python
called = [tc["name"] for msg in out["messages"] if msg.type == "ai" for tc in (msg.tool_calls or [])]
need = {f"ask_{k}_expert" for k in SCOPES}
ss.table([[n, "✓" if n in called else "✗ 漏派", called.count(n)] for n in sorted(need)], ["派工工具", "是否派出", "次数"], "派工覆盖")
ss.table([[k, "✓" if v else "✗"] for k, v in sup["grade"].items()], ["根因", "Supervisor 命中"], "按根因看")
ss.note("先看第一张表有没有「✗ 漏派」，再对照第二张表看漏派是否直接导致对应根因掉分——拆解遗漏是 Supervisor 架构最隐蔽的失败，必须靠确定性代码兜底检查。")
```

**动手改一改**：把 Lead 的 `system_prompt` 里「一次性并行派给所有相关专家」删掉，或者把 `SCOPES` 中 `inventory` 的描述写得含糊一些再重跑 → 预期：Lead 可能串行派工（墙钟变慢）或漏派 `ask_inventory_expert`（覆盖表立刻亮红） → 说明：Supervisor 的路由质量高度依赖工具描述清晰度，且不能只靠 prompt 保证覆盖率。

> 思考：如果 Lead 漏派了 inventory，单靠 Lead 自己「检查一遍」能发现吗？要在哪一层加一个确定性检查（提示：第 5 课工单板的「验收标准」字段）？

## 对照与防坑
| 维度 | 本课 Supervisor 小实验 | 工业界大规模 Supervisor 实战 |
|---|---|---|
| 派工覆盖 | 3 个固定模块，用集合差集即可查漏 | 动态拆解时需把目标拆成显式工单清单，并做确定性覆盖校验 |
| 子 Agent 隔离 | 只读共享目录，互不干扰 | 有写权限时必须配合独立 worktree / 沙箱，防止并发写冲突 |
| 成本结构 | 小仓库上比单 Agent 贵 2× 左右 | 宽而浅的任务可并行提速；强耦合任务拆开反而质量降、成本爆 |

- **防坑 1（Lead 越权亲自下场）**：如果把 `read_file` 也给了 Lead，它往往会自己读完所有文件，退化成“更贵的单 Agent”。
- **防坑 2（自由文本汇报）**：子 Agent 返回非结构化长文时，Lead 汇总极易丢字段或重复计数，务必强制 Schema（`response_format`）。

# 1 循环：一轮里到底发生了什么
<!-- minutes: 30 -->
<!-- know: Agent 循环, ReAct, 工具调用, inbox, 终止条件 -->

所有 coding agent 的骨架都是同一个循环：请求模型 → 模型要么回答、要么要调工具 → 执行工具、把结果塞回去 → 再请求，直到模型不再要工具。这一课先在 dsh 的源码里找到这个循环，再订阅它运行时发出的事件，把一轮拆成一步一步看。

## 源码里的循环
dsh 的循环在 `packages/core/agent-loop/src/agent.ts` 的 `ReactLoopAgent`。`kick()` 一直调 `turn()`，一个 turn 里反复调 `step()`；每一步：准备请求 → 流式读模型输出 → 交给工具执行器 → 结果回填。举个具体场景：你发了一句「加一个 `upper` 子命令」（这是 1 个 `turn`），模型先读文件（step 1）、再改代码（step 2）、最后跑测试（step 3）；如果你在 step 2 正在写文件时中途插话「顺便加个 `lower`」，强行打断会让 `tool_call` 缺少配对的 `tool_result` 直接报协议错，因此 harness 会先把插话暂存进 `inbox`，等 step 2 落盘后在 step 3 开头拼进上下文（`spliced`）。把循环拆成 `turn` 和 `step` 两层，正是为了让钩子、压缩、审批和中途插话都有清晰、原子的挂接点。

| 概念 / 事件 | 发生时机 | 工程作用 |
|---|---|---|
| `turn`（`turn/start` / `turn/end`） | 一次用户输入开始到 Agent 交还控制权 | 决定会话级终止原因（完成、超预算、出错、被中止） |
| `step`（`step/start` / `step/end`） | turn 内每一次模型请求 + 工具执行 | 记账、压缩检查、中途插话拼接的最小安全边界 |
| `inbox`（`agent/inbox/spliced`） | 运行中收到新消息，在下一个 step 前拼入上下文 | 避免在工具执行到一半时破坏消息配对（tool_call / tool_result） |
| `tool/call` & `tool/result` | 模型声明调用工具 → 执行器跑完回填 | 把「模型意图」与「真实副作用」解耦，方便审计与拦截 |

```python
import harness_lab as lab, json, time
P = "packages/core/agent-loop/src/agent.ts"
lab.src(P, "private async kick", 12, "kick：有活就一直转")
lab.src(P, "private async turn", 40, "turn：一轮里循环多步，直到这一步不再需要继续")
```

> 先补背景：dsh 把一次用户输入叫一个 **turn**，turn 里每请求一次模型叫一个 **step**。用户的新消息先进 **inbox**（收件箱），在下一个 step 开始前「拼接」进上下文，事件名 `agent/inbox/spliced`。所以运行中插的话不会打断当前这步，而是在下一步生效。

> 思考：为什么 `ReactLoopAgent` 要用 `kick()` 包一层外循环，而不是收到一条用户消息就只执行一个 `turn()` 结束？当本轮执行期间 `inbox` 又进了新消息时会发生什么？

## 订阅事件，画出一轮
`ss.agent` 订阅 SDK 的 `session.event` 通知，边跑边画轨迹。跑完我们按事件类型数一数，再把每一步的 token 和缓存命中列出来。

```python
r = lab.run("chunks-tail", tag="loop", show=True)["run"]
from collections import Counter
ss.bars(dict(Counter(e["type"] for e in r.events).most_common(14)), "这一轮发出的事件（按类型计数）")
rows, step = [], 0
for e in r.events:
    if e["type"] == "assistant/message" and e["data"].get("usage"):
        u, step = e["data"]["usage"], step + 1
        calls = [c["name"] for c in e["data"]["message"]["content"] if c.get("type") == "tool-call"]
        rows.append([step, " ".join(calls) or "（回答）", u["inputTokens"], u["cacheReadTokens"], u["outputTokens"], f"{ss.cost_of(u):.4f}"])
ss.table(rows, ["step", "要调的工具", "输入（未命中）", "输入（命中缓存）", "输出", "元"], "每一步")
r.summary()
ss.note("盯住第 1 行与第 2 行之后的「输入（未命中）」vs「输入（命中缓存）」：第 1 步冷启动最贵，第 2 步起前缀命中缓存，单步费用骤降。")
```

读表要点：第一步几乎全是「未命中」——系统提示和工具定义第一次发给服务端；从第二步起绝大部分输入命中缓存，因为前缀没变，只是在末尾追加了上一步的工具结果。第 3 课专门讲这件事。

> 思考：观察「每一步」表里的「要调的工具」和「输出」列：如果模型把 3 个独立文件的读取合并到同 1 个 step 里并行调用，相比分 3 个 step 依次调用，会省掉哪部分成本与延迟？

## 运行中插一句话
给一个需要好几步的任务，在第 2 步结束时插话改需求，看它从哪一步开始照新要求做。

```python
h = ss.harness(lab.workspace("cli-upper", "steer"))
sid = f"steer{int(__import__('time').time())}"
said = []
def at_step2(e, run, h):
    if e["type"] == "step/end" and e["data"].get("step") == 2 and not said:
        said.append(1)
        lab.steer(h, sid, "补充要求：upper 子命令之外，再加一个 lower 子命令，输出小写。")
r = ss.agent(lab.BY_ID["cli-upper"].prompt, h=h, session=sid, on_event=at_step2, title="中途插话")
h.close()
spliced = [e["data"].get("turn") for e in r.events if e["type"] == "agent/inbox/spliced" and e["data"].get("inserted")]
ss.kv({"插话被拼进上下文的次数": len(spliced), "最终是否加了 lower": "lower" in (lab.ss.DSH / "ws/steer-cli-upper/textkit/cli.py").read_text()}, "插话生效了吗")
ss.note("若「插话被拼进上下文的次数」≥ 1 且「最终是否加了 lower」为 True，说明 inbox 机制在不重启会话的前提下把中途增量需求接进了下一步。")
```

**动手改一改**：修改 `at_step2` 的触发时机或插话内容。
- **改动**：把 `e["data"].get("step") == 2` 改成 `== 1`，或者把插话改成 `"不要改 cli.py，只汇报当前支持的子命令"`。
- **预期**：`step == 1` 会更早转向、省去返工；反向约束则能观察到模型在已经读完文件后如何放弃编辑。
- **说明**：插话越晚，已经落盘的副作用越多，说明「边界点控制」比「事后纠偏」更重要。

> 思考：插话进 inbox、下一步才生效，而不是立刻打断当前工具调用。这样设计的好处和代价各是什么？如果当前一步是一条要跑 10 分钟的命令呢？

## 结束原因
一轮结束时 `turn/end` 事件带原因。常见的是 `completed`（模型不再调工具）；被中止、出错、预算用完会是别的值。`ss.agent` 把它放在 `run.reason`。生产系统绝不能把所有退出都当成「做完了」，必须按退出原因分支处理：

| `turn/end` 的 `reason` | 含义 | 上层编排应该怎么处理 |
|---|---|---|
| `completed` | 模型本轮不再发起工具调用，正常收尾 | 进入验收集成（跑测试 / Stop 钩子检查），不能直接信口头汇报 |
| `over-budget` | 触发 token / 金额上限被 harness 强制切断 | 保留半成品现场与账单，提示人工介入或降级模型，禁止盲目重试 |
| `aborted` / `cancelled` | 外部主动中止或权限被拒绝导致停止 | 记录中止点，支持后续 `resume` 续跑 |
| `error` / `max-steps` | 工具/模型异常或步数耗尽 | 归因是环境故障还是模型死循环，再决定退避重试或人工接管 |

```python
ends = [(e["data"].get("turn"), e["data"].get("reason")) for e in r.events if e["type"] == "turn/end"]
ss.table([[t, str(x)] for t, x in ends], ["turn", "reason"], "turn/end 事件")
ss.note("盯住 reason 列：它只代表循环「为什么停下来」，并不代表任务「通过了验收」——把循环终止和任务成功分开是评测体系的基础。")
```

> 思考：为什么一个 `reason == "completed"` 的 turn 依然可能是失败的？在没有外部判分器（如测试套件）的场景里，harness 还能靠哪些信号发现「假完成」？

## 对照与坑
- 对照：learn-claude-code [s01](https://github.com/shareAI-lab/learn-claude-code) 的 30 行循环：`while True: resp = llm(...); if no tool_use: break; run tools; append results`。把它的每一行对到上面的事件上：请求 = `request/header`，回复 = `assistant/message`，执行 = `tool/call`/`tool/result`，退出 = `turn/end`。
- 坑：SDK 的通知对象字段是 `.method` 和 `.payload`（不是 `.params`）；事件在 `payload["event"]`，usage 在 `assistant/message` 的 `data.usage`，其中 `inputTokens` **不含**缓存命中部分。
- 坑：SDK 没有「取消运行」的接口，要中止只能关掉 harness（`ss.agent` 超预算时就是这样做的）。

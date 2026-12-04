# 2 pi-ai 多模型热切换与 Steering/Follow-up 双队列
<!-- minutes: 35 -->
<!-- know: pi-ai 统一网关, 多模型热切换, Steering 与 Follow-up 队列, 双层 Agent Loop -->
<!-- gpu: no -->

上一课我们拆开了 Pi 的静态骨架（4 工具 + 分节提示词）。但只要你真正用 Agent 干过超过 5 步的工程活，很快就会撞上两个“动态控制面”的经典痛点：

1. **成本与智商的两难**：让最贵的推理模型去 `ls`、读 10 个文件、跑测试太烧钱；但全程用便宜快模型，一到复杂架构重构就容易漏边界条件。能不能在**同一条会话里、不丢任何上下文的前提下，中途把模型热切换掉**？
2. **黑盒循环失控**：传统 Agent 的 `while True` 循环一旦跑起来就是脱缰野马——你眼睁睁看着它在第 2 步理解错了需求、准备改错文件，却只有两个糟糕选择：要么干等它把 10 步全改烂再撤回，要么 `Ctrl+C` 强杀进程导致前面摸底的上下文全部作废。

这一课我们深入 Pi 最核心的两层运行时：**`packages/ai`（`pi-ai` 统一模型网关）** 与 **`packages/agent`（双层循环 + `steering`/`follow-up` 双队列）**，讲透它们的内部状态机、协议难题、真实运行效果，以及它们各自的工程代价。

---

## 一、架构原理 1：`pi-ai` 如何做到“同一会话中途热切模型”？

很多人以为“切换模型”只是改一下 HTTP 请求里的 `model` 字段。但在真实的 Multi-Provider 场景下，直接切模型几乎必然报错，原因有三：
1. **消息与工具调用协议不兼容**：Anthropic 用 `tool_use` / `tool_result` 内容块，OpenAI Completions 用 `tool_calls` + `role: "tool"`，OpenAI Responses / Google Gemini 又各有独立结构。
2. **思考块（Thinking / Reasoning）签名不可跨厂商互认**：A 模型的加密 `thinking_signature` 发给 B 模型会直接被服务端 400 拒收。
3. **工具 ID 长度与字符集约束不同**：某些 Provider 限制 `tool_call_id` 长度或字符集，直接转发旧历史会触发校验失败。

**`pi-ai` 的设计思路（Canonical Message Bus + 边缘适配器）**：
Pi 在内部维护一套**厂商无关的规范化消息格式（`AgentMessage`）**。每次发请求前，由对应 Provider 的适配器把历史上下文“按目标模型的能力边界即时投影（Project）”：
* 保留纯文本、工具调用名/参数/结果等通用语义；
* 对不兼容的跨厂商思考签名做安全剥离或降级为普通上下文；
* 统一把各家返回的流式事件归一化为 `text_delta` / `toolcall_delta` / `message_end` + 统一的 `usage` & `cost` 账本。

因此，在 Pi 里切换模型不需要新建会话，只需一条 `set_model` 指令，下一步请求就会带着完整的历史轨迹发给新模型。

---

## 二、架构原理 2：为什么必须是“双层循环 + 双队列”？

再看第二个痛点：运行中用户（或外层监控程序）发来一条新消息，到底应该**立刻打断当前工作**，还是**等手头做完再接着干**？

如果你把所有中途输入都塞进同一个队列，就会陷入两难：
- 如果一律“立刻打断”，用户想提前交代一句“改完后顺便更新下 README”，结果把正在进行的重构给打断了；
- 如果一律“等整轮结束再看”，那发现 Agent 正准备删错文件时，根本来不及喊停！

而且，**即使要“立刻打断”，也绝不能在任意时刻硬插消息**：如果模型刚发出了 `tool_call`，工具还没跑完你就硬塞一条 `user` 消息进历史，下一次请求发给大模型时会因为 `tool_call` 缺少配对的 `tool_result` 直接报 400 协议错！

Pi 在 `packages/agent/src/agent-loop.ts` 里用一个极其干净的**双层循环 + 双队列状态机**完美解耦了这两种语义：

```
┌──────────────────────────────────────────────────────────────────────┐
│ 外层循环（Outer Loop）：负责整轮任务收敛后的“后续追问”                 │
│                                                                      │
│   ┌──────────────────────────────────────────────────────────────┐   │
│   │ 内层循环（Inner Loop）：只要还有工具调用或待处理消息就继续转   │   │
│   │   1. 拼入 pendingMessages（初始输入或上步截获的 steering）     │   │
│   │   2. 通过 pi-ai 流式请求当前模型（支持在步间热切 model）       │   │
│   │   3. 模型若发起 toolCall → 逐个原子执行工具并写回 toolResult   │   │
│   │   4. ★ 安全边界检查 getSteeringMessages()：                    │   │
│   │      若收到 steering → 立刻设为 pendingMessages 进入下一内步！ │   │
│   └──────────────────────────────┬───────────────────────────────┘   │
│                                  ▼ 内层收敛（模型不再调工具）          │
│   ★ 检查 getFollowUpMessages()：                                      │
│     • 若有 follow-up 消息 → 塞进 pendingMessages，重启内层循环！       │
│     • 若队列全空 → 发出 agent_end / agent_settled，交还控制权          │
└──────────────────────────────────────────────────────────────────────┘
```

| 控制原语 | 检查与生效时机 | 协议安全性保证 | 典型工程场景 |
|---|---|---|---|
| **`steering`（纠偏队列）** | 内层循环中，当前工具执行完成并落盘 `toolResult` 后**立刻生效** | 绝不破坏 `tool_call ↔ tool_result` 配对 | 发现方向跑偏立刻刹停、运维熔断器介入收口（第 8 课） |
| **`follow-up`（追问队列）** | 内层循环彻底收敛（模型不再调工具）后，在外层循环开头生效 | 不打断当前正在进行的原子多步改造 | 提前排队后续指令：“改完记得跑 bench 并总结” |
| **`abort`（硬中止）** | 立即向正在流式生成或执行的工具发 `AbortSignal` | 清理未完成状态，把未发出的队列退回编辑器 | 工具死循环卡死、预算硬顶触发 |

我们直接看 `packages/agent/src/agent-loop.ts` 的真实源码，验证这两层循环的精确边界：

```python
import pi_lab as lab

lab.src("packages/agent/src/agent-loop.ts", "// Inner loop: process tool calls and steering messages", 42, "真实源码：内层循环处理工具调用、热切快照与 steering")
lab.src("packages/agent/src/agent-loop.ts", "const followUpMessages =", 18, "真实源码：外层循环在自然收敛后接管 follow-up")
ss.note("看懂这两段源码就抓住了 Pi 运行时的精髓：prepareNextTurn 允许步间热切模型与 thinkingLevel；steering 在内层原子边界抢占，follow-up 在外层收敛后接力。")
```

> 思考：假设模型在同一步里并发发起了 3 个工具调用（比如 3 个 `bash` 命令），第 1 个刚执行完时外部发来了 `steering` 消息。你认为运行时应该等这 3 个工具都落盘后再注入 `steering`，还是立刻跳过后 2 个并给它们补两条“被跳过”的 `tool_result`？两种做法在协议安全与响应速度上各有什么权衡？

---

## 三、真跑实测 1：同一会话中途热切模型（`deepseek-flash` → `deepseek-v4-pro`）

下面我们用真实的 `pi --mode rpc` 启动长驻会话：
- **Turn 1**：用便宜快速的 `deepseek-flash` 读 `miniops/log_parser.py` 并定位瓶颈；
- **中途热切**：调用 RPC `set_model("deepseek", "deepseek-v4-pro")`，**不重启进程、不重读文件**；
- **Turn 2**：让 `deepseek-v4-pro` 直接基于 Turn 1 已经读入的上下文，给出 $O(N)$ 重构方案。

```python
ws = lab.workspace("l02-switch")
with lab.PiRpc(cwd=ws, model="deepseek/deepseek-flash", session_dir=ws / ".sessions") as rpc:
    m1 = (rpc.get_state().get("model") or {}).get("id")
    r1 = rpc.prompt_and_wait("Read miniops/log_parser.py and state in 1 sentence what its performance bottleneck is.")

    # 会话中途无缝切换模型（保留全部历史消息与工具结果）
    sw = rpc.set_model("deepseek", "deepseek-v4-pro")
    m2 = (rpc.get_state().get("model") or {}).get("id")
    r2 = rpc.prompt_and_wait("Based on the file you just read, give a 2-bullet O(N) optimization plan. Do not edit files yet.")

ss.table([
    ["Turn 1（摸底读码）", m1, r1.usage.get("input", 0), r1.usage.get("cacheRead", 0), r1.duration_ms, f"{r1.cost_yuan:.4f}"],
    ["Turn 2（热切强模型）", m2, r2.usage.get("input", 0), r2.usage.get("cacheRead", 0), r2.duration_ms, f"{r2.cost_yuan:.4f}"],
], ["阶段", "实际模型", "未命中输入", "缓存命中", "耗时(ms)", "费用(元)"], "同一 Session 中途热切模型实测")
ss.compare(f"Turn 1 ({m1})", r1.final[:280], f"Turn 2 ({m2})", r2.final[:280], "两轮输出对照")
ss.note("Turn 2 没有重新调用 read 就精准引用了 Turn 1 的代码细节，说明 pi-ai 在底层完成了无缝消息投影。同时注意：切模型后 Turn 2 的未命中输入会短暂升高（新模型 KV 缓存冷启动）。")
```

---

## 四、真跑实测 2：运行中 `steer` 实时刹停 vs `follow_up` 顺序接力

我们给 Pi 一个“读代码 → 重构 → 跑测试”的多步任务，但在事件监听器里埋一个钩子：只要看到第一次 `tool_execution_end`（通常是 `read` 刚完成），立刻发送 `rpc.steer(...)` 要求**停止修改文件，只列出函数名**，验证它能否在产生任何写副作用前原地刹停！

```python
ws2 = lab.workspace("l02-steer")
steered = []

def on_ev(ev, rpc):
    if ev.get("type") == "tool_execution_end" and not steered:
        steered.append(ev.get("toolName"))
        rpc.steer("STOP editing code! Instead, only list the function names in miniops/log_parser.py and end with STEERED_OK.")

with lab.PiRpc(cwd=ws2, model="deepseek/deepseek-flash", no_session=True) as rpc:
    r = rpc.prompt_and_wait(
        "Read miniops/log_parser.py, then refactor summarize() to use defaultdict, and run tests.",
        on_event=on_ev,
    )

git_diff = __import__("subprocess").run(["git", "status", "--short"], cwd=ws2, capture_output=True, text=True).stdout.strip()
ss.kv({
    "触发 steer 的工具": ", ".join(steered) or "未触发",
    "实际执行工具列表": ", ".join(t["name"] for t in r.tools),
    "工作区是否被改脏": bool(git_diff),
    "最终回复包含 STEERED_OK": "STEERED_OK" in r.final,
}, "运行中 Steering 实时刹停实测")
ss.note("如果「工作区是否被改脏」为 False 且包含 STEERED_OK，说明 steering 在 read 刚结束、edit 尚未发出前成功截胡了执行流。")
```

**动手改一改**：把 `steer` 换成 `follow_up`，直观体会双队列的行为差异。
- **改动**：把 `on_ev` 里的 `rpc.steer(...)` 改成 `rpc.follow_up("After finishing, also print FOLLOWUP_DONE.")`。
- **预期**：Pi 会完整执行完 `read → edit → bash` 全部重构与测试（`git_diff` 变为非空），等整轮任务自然收敛后，再由外层循环接管并输出 `FOLLOWUP_DONE`。

---

## 五、设计优缺点与工业界防坑指南

| 维度 | 优势（为什么值得采用） | 代价与常见坑（什么时候会踩雷） |
|---|---|---|
| **多模型热切换** | 探索/批量改代码用快模型、关键设计/排障切强模型，**性价比提升 3–5 倍** | **高频切换会反复打穿 KV Prompt Cache**！正确用法是“按阶段切换”（摸底阶段 → 设计阶段 → 实施阶段），切忌每步来回横跳 |
| **`steering` 队列** | 无需强杀进程即可实时纠偏，同时也是外层运维熔断器（第 8 课）的最佳控制口 | 仅在当前工具返回后生效；如果当前工具是一条卡死 10 分钟的 `bash`，`steering` 救不了场，必须配工具 `timeout` 或 `abort` |
| **`follow-up` 队列** | 允许人工或调度器提前把多阶段指令排进流水线，不打断原子改造 | 如果前一个任务其实已经失败，盲目执行 `follow-up` 会在烂摊子上继续叠加错误——生产编排器应先检查前一轮退出状态再决定是否清队列（`clear_queue`） |

**下一课预告（承上启下）**：
现在我们的循环既能动态切模型，又能中途实时纠偏。但还有一个更隐蔽的敌人：**即使你中途用 `steering` 把走歪的 Agent 拉回来了，前面那 5 步走弯路的报错日志、试错代码依然躺在对话历史里污染注意力！** 怎么把“死胡同里的垃圾上下文”彻底清掉，却又保留“踩过坑的经验”？下一课我们拆解 Pi 最具特色的 **树状 JSONL Session** 与 **Context Mode 防腐烂架构**。

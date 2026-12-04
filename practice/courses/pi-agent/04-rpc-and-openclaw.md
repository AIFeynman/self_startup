# 4 Headless / RPC 模式：把 Pi 当引擎嵌入（解密 OpenClaw）
<!-- minutes: 30 -->
<!-- know: Pi RPC 协议, 进程隔离, JSONL Framing, OpenClaw 架构, 宿主解耦 -->
<!-- gpu: no -->

前三课我们一直在“引擎盖里面”看 Pi：4 工具、多模型热切、双队列控制和树状 Session。但一个现实的问题摆在面前：**如果你不是想在终端里自己敲命令，而是想做一个飞书/Telegram AI 助手（如 `openclaw/openclaw`，395k★）、一个桌面端应用（如 `PI-Desktop`，8.4k★）、或者一个 Python 驱动的自动化运维平台，该怎么复用 Pi？**

很多人第一次做 Agent 产品时，都会忍不住从零写一遍 Agent Loop——结果花了 3 个月在调流式解析、工具截断、上下文压缩、多厂商协议兼容和会话持久化的边角 bug 上，真正的业务功能反而没时间做。

这一课我们跳出终端 CLI，进入第二阶段「外部装配」的第一课：拆解 Pi 如何通过 **统一的五种接口形态** 成为其他产品的“嵌入式发动机”，讲透 **RPC 协议的底层帧设计与生命周期陷阱**，并用 Python 搭建一个真实的跨语言微宿主。

---

## 一、架构原理：为什么 OpenClaw 选择 Pi 当底层引擎？

普通 CLI 工具往往把“终端渲染（TUI）”和“核心 Agent 逻辑”缠在一起；当你试图把它做成无头服务（Headless）时，只能去抓终端 ANSI 转义码，脆弱不堪。

Pi 从第一天起就把 **运行内核（`AgentSession`）** 与 **外部表面（Surface）** 彻底切开——无论你用哪种形态启动 Pi，底层跑的都是完全同一套代码：

```
                     ┌─ Interactive TUI（人类在终端交互）
                     ├─ Print Mode (-p)（一次性脚本，吐最终文本）
                     ├─ JSON Mode (--mode json)（单次非交互，stdout 吐完整 JSONL 事件流）
  同一个 AgentSession ┼─ RPC Mode (--mode rpc)（长驻子进程，stdin 收命令 / stdout 吐响应+事件）
  (核心循环+树状会话)  └─ TypeScript SDK（进程内直接 new Session，供 Node/Bun 宿主调用）
```

### SDK（进程内） vs RPC（子进程）：宿主该怎么选？

| 对比维度 | TypeScript SDK（进程内） | RPC 模式（`pi --mode rpc` 子进程） |
|---|---|---|
| **代表宿主** | OpenClaw 核心（Node/Bun 同栈） | Python 运维/数据平台、Go/Rust 网关、Electron 桌面端、IDE 插件 |
| **进程边界与故障隔离** | 同进程：零 IPC 开销，但**一个扩展 OOM 或未捕获异常可能拖垮整个宿主** | **独立 OS 子进程**：单会话卡死/内存泄漏可直接 `kill`，绝不波及其他用户 |
| **多语言能力** | 仅限 TS/JS 生态 | **任意语言**（只需能读写管道 JSONL） |
| **并发与多租户** | 共享同一事件循环，需小心阻塞操作 | 天然适合维护**子进程池**，每个租户/仓库绑定独立 `cwd` 与 `--session-dir` |
| **主要缺点** | 语言锁定、升级与宿主强耦合 | 每次冷启动 Node 子进程约 200–500ms；需自己处理管道背压与子进程回收 |

---

## 二、协议深潜：手写 RPC 宿主必须避开的 4 个底层大坑

Pi 的 RPC 协议表面上只是“stdin 写一行 JSON，stdout 读一行 JSON”，但在生产环境里，有 **4 个极其隐蔽的协议细节**，踩中任何一个都会导致偶发死锁或数据损坏：

```
Python 宿主                                      Pi 子进程 (pi --mode rpc)
    │                                                       │
    │── stdin: {"id":"req-1","type":"prompt","message":..}\n│
    │                                                       ├─ 1. 立刻回执（仅代表已受理！）
    │◄─ stdout: {"id":"req-1","type":"response","success":true,"data":{"disposition":"started"}}\n
    │                                                       │
    │◄─ stdout: {"type":"turn_start"}\n                     ├─ 2. 持续流式推送事件（无 id）
    │◄─ stdout: {"type":"tool_execution_start",...}\n       │
    │◄─ stdout: {"type":"tool_execution_end",...}\n         │
    │◄─ stdout: {"type":"agent_end"}\n                      ├─ 3. 注意：此时可能还有重试/压缩/follow-up！
    │◄─ stdout: {"type":"agent_settled"}\n                  └─ 4. ★ 真正空闲边界，宿主此时才可判定本轮结束
```

1. **必须按 `id` 异步关联响应**：RPC 命令是异步处理的，先发的命令未必先回响应；宿主必须用 `id -> response` 字典匹配，不能按队列顺序盲猜。
2. **严禁使用按 Unicode 换行符切分的文本 `readline`**：JSON 字符串里合法包含 `U+2028`（行分隔符）和 `U+2029`（段分隔符）；Node 的 `readline` 或某些语言文本行读取器会在这些字符处把一条合法 JSON 拦腰劈成两半！**必须以二进制字节流严格按 `\n`（LF）切帧**（见 [pi_lab.py](file:///Users/libiao/project/test_feynman/self_startup/practice/courses/pi-agent/lib/pi_lab.py) 的 `_read_loop`）。
3. **盯紧 `agent_settled` 而不是 `agent_end`**：`agent_end` 只是低层循环停了一次，后面可能紧接着触发自动重试、溢出恢复、Compaction 或 `follow-up` 队列。只有收到 **`agent_settled`**，才代表 Pi 不会再自动继续干活。
4. **必须有独立后台线程持续排空 stdout 和 stderr**：操作系统管道缓冲区只有 ~64KB；如果宿主在等待某个条件时停止读 stdout，Pi 写满缓冲区后就会被 OS 挂起，形成经典死锁。

我们直接看 `packages/coding-agent/docs/rpc.md` 的官方协议规范：

```python
import pi_lab as lab

lab.src("packages/coding-agent/docs/rpc.md", "## Protocol records", 36, "官方文档：RPC 四类协议记录与 ID 关联规则")
lab.src("packages/coding-agent/docs/rpc.md", "## Run lifecycle", 24, "官方文档：为什么必须等 agent_settled 而不是 agent_end")
ss.note("把这 4 条协议铁律封装进一个 100 行的客户端（如 lib/pi_lab.py 的 PiRpc）后，你就能在 Python/Go/Rust 里像调用本地函数一样稳稳驱动 Pi。")
```

> 思考：假设你要做一个类似 OpenClaw 的“团队群聊机器人”，同时服务 30 个活跃项目群。你会用 **1 个 Pi 进程不断 `switch_session`**，还是维护一个 **按 LRU 回收的 Pi RPC 子进程池（每群独立子进程与 `cwd`）**？请从并发串话风险、内存占用、冷启动延迟三个维度权衡。

---

## 三、真跑实测：用 Python 搭建一个多命令「微宿主」驱动真实 Pi

下面用 `lab.PiRpc` 启动一个真实的长驻 Pi 子进程，依次下发 4 条不同族的 RPC 指令：`get_state`（查初始配置）→ `prompt`（让 Pi 读 `bench.py` 回答问题）→ `get_session_stats`（拉取实时账本）→ `get_commands`（发现当前会话注册的全部斜杠命令）。

```python
ws = lab.workspace("l04-rpc")

with lab.PiRpc(cwd=ws, session_dir=ws / ".sessions") as rpc:
    st0 = rpc.get_state()
    r1 = rpc.prompt_and_wait("Use read to inspect bench.py and tell me how many lines of logs make_logs() generates by default. Reply with just the number.")
    stats = rpc.get_session_stats()
    cmds = rpc.cmd("get_commands").get("data") or []

ss.kv({
    "宿主语言": "Python (subprocess JSONL RPC)",
    "Pi 模型": (st0.get("model") or {}).get("id"),
    "回答结果": r1.final,
    "调用工具": ", ".join(t["name"] for t in r1.tools),
    "事件总数": len(r1.events),
    "累计 tokens": (stats.get("tokens") or {}).get("total"),
    "发现的可用命令数": len(cmds) if isinstance(cmds, list) else len(cmds.get("commands", [])),
}, "Python 微宿主 ↔ 真实 Pi RPC 交互实测")
ss.note("不到 10 行 Python 业务代码，就完整接管了一个带流式工具调用、树状持久化会话与实时计费账本的生产级 Agent 引擎。")
```

**动手改一改**：体验常驻 RPC 进程的多轮会话复用。
- **改动**：在 `r1` 之后追加 `r2 = rpc.prompt_and_wait("Now run bench.py via bash and report elapsed_ms.")`，对比第 1 轮与第 2 轮的 `r.usage["cacheRead"]`。
- **预期**：由于复用同一常驻进程与同一 Session，第 2 轮无冷启动开销且直接命中第 1 轮的 Prompt Cache。

---

## 四、架构优缺点与防坑指南

* **优点**：
  * **彻底解耦“产品层”与“Agent 内核”**：宿主专注 IM 通道、Web UI、鉴权与调度，内核跟随 Pi 社区演进零成本升级。
  * **跨语言与强故障隔离**：Python/Go 宿主可以随时对失控的 Pi 子进程执行 `abort → 关闭 stdin → SIGTERM → SIGKILL` 四级优雅回收。
* **缺点与坑**：
  * **切忌把高频短任务做成“每次现启一个 `pi` 进程”**：Node.js 启动开销会吃掉几百毫秒；高并发场景必须池化复用常驻 RPC 进程，任务间用 `new_session` 重置上下文。
  * **Extension UI 需要显式桥接**：如果加载的扩展调用了 `ctx.ui.confirm(...)`，RPC 模式下 Pi 会向 stdout 发 `extension_ui_request` 并阻塞等待宿主回 `extension_ui_response`；无头自动化场景下必须关闭交互确认或在宿主侧自动应答。

**下一课预告（承上启下）**：
现在我们已经能从外部把 Pi 当引擎稳稳驱动起来了。但还有一个问题：**既然 Pi 内核故意“什么高阶能力都不内置”（没权限门禁、没业务工具、没审批逻辑），我们又不想去改 Pi 源码，怎么把这些专属能力干净地“装”进去？** 下一课我们深入 Pi 生态的灵魂——**Extension-First 扩展系统与自生长工作流**。

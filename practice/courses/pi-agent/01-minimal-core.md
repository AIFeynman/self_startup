# 1 极简 4 工具内核：为什么 Pi 刻意“少做”反而长出最大生态
<!-- minutes: 35 -->
<!-- know: Pi 极简架构, 四工具原语, 系统提示词分节, 反框架哲学, KV Prompt Cache -->
<!-- gpu: no -->

如果你已经拆解过 DeepSeek Harness 或 Claude Code，大概率会形成一种直觉：**一个工业级 Coding Agent 就应该内置几十个工具、完备的 Plan Mode、内置子 Agent 树和复杂的权限系统**。

但 2026 年开源界最反直觉的现象之一，是 **`earendil-works/pi`**（原 `badlogic/pi-mono`，125k★）走了一条截然相反的路：它的核心默认只给 **4 个基础工具（`read` / `bash` / `edit` / `write`）**，系统提示词极短，甚至刻意拒绝把重型工作流硬塞进内核。结果这套“极简微内核”不仅自己拿到 12 万星，还成了 **OpenClaw（395k★）**、**oh-my-pi（40k★）**、**pi-autoresearch（8.5k★）** 等庞大生态的共同底座。

这一课是我们整门 Pi 实战课的起点。我们会先从“重型框架为什么越做越脆”的真实工程痛点切入，彻底讲透 Pi 的**四层 Monorepo 架构**、**四工具正交设计**、**分节系统提示词如何吃满 KV Cache**，再用真实 Pi v1.8.0 跑一轮代码改造，最后客观剖析这种极简哲学的优点与致命短板。

---

## 一、问题铺垫：为什么“工具越多、提示词越长”，Agent 反而越容易崩？

先看一个真实工程里非常普遍的退化现象。假设你在构建一个 Coding Agent，第一版给了 4 个工具，效果不错；随后业务提需求：
- “加一个 `grep_code`、`find_files`、`git_diff`、`git_commit`、`run_pytest`、`http_get`……”
- “再加一个 `enter_plan_mode`、`update_todo_list`、`spawn_subagent`……”
- “为了防止模型乱用这些工具，我们在 System Prompt 里为每个工具写 200 字使用规范和 3 个反例……”

三个月后，你会撞上三堵互相放大的工程墙：
1. **上下文税（Context Tax）**：还没开始干活，35 个工具的 JSON Schema + 8,000 字规则就已经吃掉 12,000–18,000 tokens。每跑一轮 15 步的任务，哪怕命不中缓存，光静态开销就翻了好几倍。
2. **工具语义重叠导致决策犹豫**：当 `bash`、`grep_code`、`search_symbol`、`find_files` 同时存在时，模型在“该调哪个工具、参数名是 `pattern` 还是 `query`”上消耗了大量注意力，反而更容易出错。
3. **内核被特定工作流绑死**：今天你硬编码了一套 Plan Mode，明天另一个团队想拿你的内核做无人值守的 AutoResearch 或线上告警巡检——他们根本不需要交互式 Plan Mode，却不得不顶着你硬编码的提示词和状态机去“对抗框架”。

Pi 作者 Mario Zechner 给出的解法是回到 **UNIX 微内核哲学**：**内核只负责最稳定、最通用的极小原语集合；凡是不同团队有分歧的工作流，一律移出内核，做成可热插拔的 Extension 或外层宿主。**

---

## 二、架构原理：四层解耦的 Monorepo 积木与数据流

打开 `earendil-works/pi`（v1.8.0）的 `packages/` 目录，它不是一个大而全的单体应用，而是按**“变化频率”与“依赖方向”**严格分层的积木：

```
┌─────────────────────────────────────────────────────────────────────────┐
│  交互与宿主表面：TUI (packages/tui) | CLI / Print / JSON / RPC / SDK     │
│  + 外围生态：OpenClaw / oh-my-pi / pi-web / pi-autoresearch / 运维超集   │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ 统一订阅 SessionEvent & 调用 AgentSession
┌───────────────────────────────────▼─────────────────────────────────────┐
│  应用装配层：packages/coding-agent                                       │
│  • 4 基础工具 (read / bash / edit / write)                               │
│  • 树状 JSONL SessionManager (第 3 课)                                   │
│  • Extension / Skill / Prompt Template 加载器 (第 5 课)                  │
│  • 分节系统提示词 buildSystemPromptSections                               │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ 驱动状态机 & 注入 steering / follow-up
┌───────────────────────────────────▼─────────────────────────────────────┐
│  运行时内核：packages/agent (pi-agent-core)                              │
│  • 双层 Agent Loop（内层工具+steering / 外层 follow-up，第 2 课）         │
│  • 工具执行与并发/错误封装（完全不绑定文件系统或终端 UI）                  │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ 统一 Stream / ToolCall / Usage 协议
┌───────────────────────────────────▼─────────────────────────────────────┐
│  模型网关层：packages/ai (pi-ai)                                         │
│  • 统一 20+ Provider（OpenAI / Anthropic / DeepSeek / Google / Ollama）  │
│  • 归一化消息结构与成本计费 → 支持会话中途无缝切模型（第 2 课）            │
└─────────────────────────────────────────────────────────────────────────┘
  * 旁路可选积木：packages/durable (持久续跑) | packages/mcp | packages/evals | packages/telemetry
```

### 为什么这套分层能同时撑起“个人 CLI”和“商业级底座”？
关键在于**每一层都不越权**：
* `pi-ai` 不知道什么是“工具循环”，只管把不同厂商五花八门的流式协议翻译成同一种事件流。
* `pi-agent-core` 不知道什么是“文件”或“终端”，只管跑“模型请求 → 工具执行 → 队列检查”的纯状态机。
* `coding-agent` 才把 `read/bash/edit/write`、树状 Session 和扩展系统装配上去，并且通过 **Interactive / Print / JSON / RPC / SDK** 五种等价入口对外暴露。

### 核心细节 1：为什么偏偏是 `read / bash / edit / write` 这 4 个工具？
这四个工具构成了一个**最小完备正交集（Minimal Orthogonal Basis）**：

| 工具 | 不可替代的工程职责 | 为什么不能全合并进 `bash`？ |
|---|---|---|
| **`read`** | 支持行号偏移（`offset/limit`）、图片附件、自动截断保护（2000 行或 50KB） | 用 `cat`/`sed` 容易一次性把几 MB 日志灌爆上下文，且无法传图 |
| **`edit`** | 精确文本匹配替换（支持单次调用批量多处非重叠 `edits[]`） | 用 `bash` + `sed`/`python -c` 改代码极易因引号转义、缩进错位破坏文件 |
| **`write`** | 创建新文件或整文件重写，自动建父目录 | 避免 shell heredoc（`cat <<EOF`）在文件内含 `$VAR` 或 `EOF` 时意外展开 |
| **`bash`** | 开放世界兜底：`rg`、`find`、`git`、`pytest`、`curl`、任何 CLI 工具 | 现代前沿模型对 UNIX CLI 极其熟练，一个 `bash` 就能替代 30 个专用只读/构建工具 |

### 核心细节 2：分节系统提示词（Sectioned System Prompt）与 KV Cache 保护
大模型 API 的 Prompt Cache（前缀缓存）有一个铁律：**只要前缀里第 100 个 token 变了一个字符，后面几万个 token 的缓存全部击穿**。
Pi v1.8.0 在 `packages/coding-agent/src/core/system-prompt.ts` 中没有把提示词拼成一整坨字符串，而是拆成了结构化的 `sections`（`preamble` / `tools` / `rules` / `docs` / `cwd`），并配合 `diffSystemPromptSections` 追踪变化：
- 静态不变的基础规则与工具摘要放在最前面；
- 动态扩展与工作目录信息放在后面；
- 只有真正启用了某个工具时，才注入对应的 `toolGuidelines`（绝不写废话）。

下面我们直接读 `earendil-works/pi` v1.8.0 的真实目录与源码，亲眼验证这一设计：

```python
import pi_lab as lab
from pathlib import Path

pkgs = sorted(p.name for p in Path("packages").iterdir() if p.is_dir()) if Path("packages").exists() else []
ss.kv({"Pi 版本": "v1.8.0", "Monorepo 子包数": len(pkgs), "子包列表": ", ".join(pkgs)}, "earendil-works/pi 目录全景")
lab.src("packages/coding-agent/src/core/system-prompt.ts", "export function buildSystemPromptSections", 38, "真实源码：分节构建极简系统提示词")
ss.note("注意 buildSystemPromptSections 把提示词拆成 preamble / tools / rules / docs / cwd 等稳定分节——既短小，又让静态前缀高度稳定以吃满 KV Prompt Cache。")
```

> 思考：为什么 Pi 把系统提示词拆成结构化的 `sections`（并配合 `diffSystemPromptSections`），而不是拼成一整坨动态字符串？如果一个扩展在每轮都把「当前精确时间戳（秒级）」插进 `preamble` 开头，会对整条会话的成本造成什么灾难性后果？

---

## 三、真跑实测：观察真实 Pi v1.8.0 的 4 工具执行与缓存命中曲线

光看架构图不够，我们用真实 `pi --mode json -p`（驱动 DeepSeek 模型）在隔离的练习项目 `miniops` 里跑一个真实编码任务：**读懂代码 → 新增 `error_rate(summary)` 函数 → 补充单元测试 → 跑 `unittest` 验证**。

重点观察表格里的两列：**第 1 步的未命中输入（冷启动系统提示词 + 4 工具 Schema 大小）**，以及**第 2 步起 KV Cache 命中后的成本变化**。

```python
ws = lab.workspace("l01-core")
before = lab.grade_miniops(ws)

r = lab.pi_run(
    "Read miniops/log_parser.py and tests/test_miniops.py. "
    "Add a helper `error_rate(summary)` that returns overall error rate (errors/count, 0.0 if empty), "
    "add a unit test for it, and run unittest to verify.",
    cwd=ws,
)
after = lab.grade_miniops(ws)

rows = []
for i, ev in enumerate([e for e in r.events if e.get("type") == "message_end" and (e.get("message") or {}).get("role") == "assistant"], 1):
    m = ev["message"]
    u = m.get("usage") or {}
    calls = [c["name"] for c in m.get("content", []) if c.get("type") == "toolCall"]
    rows.append([i, ", ".join(calls) or "（最终回答）", u.get("input", 0), u.get("cacheRead", 0), u.get("output", 0), m.get("durationMs", 0)])

ss.table(rows, ["step", "工具调用", "未命中输入", "缓存命中", "输出", "耗时(ms)"], "真实 Pi v1.8.0 逐步执行账单")
r.summary("4 工具内核实测结果")
ss.kv({"改动前测试": before["tests_passed"], "改动后测试": after["tests_passed"], "Pi 最终回复": r.final[:180]}, "客观验收")
ss.note("盯住「未命中输入」和「缓存命中」：首步冷启动仅 ~1.5k tokens；第 2 步起前缀几乎全量命中缓存，单次真实改代码+跑测试的总成本仅几厘到几分钱。")
```

**动手改一改**：体验「破坏正交工具集」后的退化效应。
- **改动**：给 `lab.pi_run(...)` 加上 `tools="read,bash"`（拿掉 `edit` 和 `write`），重新运行上面的任务。
- **预期**：Pi 被迫退化为在 `bash` 里用 `python -c` 或 heredoc 改文件，步骤数增加、更容易触发引号/缩进错误。
- **说明**：极简不是“越少越好”，而是把工具集合压缩到**恰好覆盖确定性文件操作（`read/edit/write`）+ 开放世界执行（`bash`）**的黄金平衡点。

> 思考：`edit` 工具要求 `oldText` 在文件里**精确且唯一匹配**，而不是按行号替换。这样设计的优点是什么？当文件里存在多处重复代码片段时，它的缺点又是什么？（第 10 课我们会对比 `oh-my-pi` 的 Hash-anchored Edits 如何解决这个痛点。）

---

## 四、架构优缺点深度剖析与选型对照

极简微内核不是银弹。理解“它省掉了什么、代价转嫁给了谁”，才能在真实项目里做对架构选型：

| 维度 | Pi 极简内核（`earendil-works/pi`） | 重型内置 Harness（DeepSeek Harness / Claude Code） |
|---|---|---|
| **上下文开销与响应速度** | **极优**：首步 ~1.5k tokens，高缓存命中，适合高频自动化与长循环 | **中等**：内置大量工具与规则，需依赖 Tool Search 延迟加载缓解 |
| **可定制与可嵌入性** | **极强**：Extension 热加载 + JSON/RPC/SDK 一等公民，天然适合做底层引擎 | **中等**：围绕官方预设工作流优化，深度魔改或跨语言嵌入成本较高 |
| **开箱即用治理能力** | **较弱（核心短板）**：默认无细粒度权限墙、无内置子 Agent 编排、无运维熔断 | **强**：开箱自带审批流、沙箱、Hooks、子 Agent 与企业级默认护栏 |
| **安全边界** | **高风险（需自行补齐）**：工具与扩展共享宿主机 OS 进程权限，无人值守必须外挂沙箱 | 默认自带一定程度的命令拦截、工作区隔离与审批机制 |
| **工程维护成本** | 内核升级极轻松，但**团队需要自己维护外围装配（Extension/沙箱/治理）** | 初期零装配直接用，但遇到框架不支持的特殊工作流时难以绕过 |
| **语言与对照学习** | TypeScript（Node/Bun）；Python 栈可对照 Hugging Face 的 `huggingface/tau`（3.1k★） | 源码体量庞大，适合做完备生产架构蓝本 |

**下一课预告（承上启下）**：
现在我们看懂了 Pi 的静态骨架（四层包 + 4 工具 + 分节提示词）。但骨架一旦跑起来，就会立刻面临两个动态难题：**（1）长任务全程烧最贵模型太贵，能不能在同一个会话中途无缝切模型？（2）Agent 跑偏了，能不能不等整轮结束就中途插队纠偏？** 下一课我们深入 `pi-ai` 和 `packages/agent/src/agent-loop.ts`，拆解 Pi 的动态控制面。

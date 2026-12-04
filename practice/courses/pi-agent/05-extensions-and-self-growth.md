# 5 Extension-First 热加载与自生长：让 Pi 适应你的工作流
<!-- minutes: 35 -->
<!-- know: Extension-First 扩展系统, 事件拦截, 自定义工具, Project Trust, 自生长 Agent -->
<!-- gpu: no -->

经过前四课，你已经能从外部通过 RPC 驱动 Pi，也理解了它为什么只保留 4 个基础工具。现在问题来了：**在真实业务里，你一定有自己独有的硬需求**——
- 比如你想**硬拦截** `rm -rf`、禁止 Agent 偷偷修改 `tests/` 目录或读取 `.env`；
- 比如你想暴露一个**专属内部工具**（查询微服务健康度、只读查业务数据库、触发灰度发布），不想让模型每次在 `bash` 里手拼容易出错的长串 `curl`；
- 甚至你想把实验日志、告警计数器直接存进同一棵 Session 树里。

在重型框架里，这类深度定制往往意味着“fork 源码自己维护”或者“写几百行复杂的插件样板代码”。而 Pi 给出的答案是 **Extension-First（扩展优先）**：**一个几十行的普通 TypeScript 文件，无需编译打包、通过 `-e` 或 `/reload` 热加载，就能直接挂进内核生命周期的每一个关键节点。**

---

## 一、架构原理：Extension 在内核里的位置与拦截链

理解 Pi Extension 的关键，是看清它和传统“外部 Webhook / MCP”的本质区别：**Pi Extension 是直接加载在 Pi 主进程内部的函数模块**，它和内核共享同一个 `AgentSession` 事件总线，因此能以**零网络延迟、强类型同步拦截**的方式介入每一步：

```
  LLM 决定调用工具: bash("rm -rf /tmp/x")
                │
                ▼
  ┌──────────────────────────────────────────────────────────┐
  │  pi.on("tool_call", handler)   ← ★ 前置拦截门禁（可改参、可硬拦截）│
  │    返回 { block: true, reason: "..." } ──► 直接跳过执行！ │
  │    并将 reason 作为 tool_result 错误反馈给模型，让模型改道 │
  └──────────────────────────┬───────────────────────────────┘
                             │ 放行（返回 undefined）
                             ▼
  ┌──────────────────────────────────────────────────────────┐
  │  执行原生工具（read/edit/write/bash）或 pi.registerTool()  │
  └──────────────────────────┬───────────────────────────────┘
                             │
                             ▼
  ┌──────────────────────────────────────────────────────────┐
  │  pi.on("tool_result", handler) ← ★ 后置加工（截断大输出/脱敏密钥）│
  └──────────────────────────┬───────────────────────────────┘
                             │
                             ▼
  写入 Session 树（扩展也可通过 pi.appendEntry() 写入自定义状态节点）
```

### Extension vs Skill vs Prompt Template：到底该用哪一个？
很多新手会把 Pi 的三种扩展资源混为一谈。其实它们有一条非常清晰的工程分界线：

| 扩展资源 | 载体形式 | 执行机制 | 适合解决什么问题 | 局限性 |
|---|---|---|---|---|
| **Prompt Template** | Markdown 模板 | 展开为用户输入文本 | 固定话术、常用代码审查指令模板 | 仅影响输入文本，无代码执行能力 |
| **Skill（`SKILL.md`）** | Markdown 指令 + 附带脚本 | 按需加载进上下文，靠 LLM 自觉遵守 | 领域最佳实践、多步操作 SOP、代码风格规范 | **软约束**：模型忙起来可能会“忘记”或无视 |
| **Extension（`.ts`）** | 进程内 TypeScript 模块 | 内核确定性代码执行（拦截/注册工具/改上下文） | **硬约束与确定性能力**：权限拦截、保护测试集、注册业务工具、自定义 Compaction | 拥有与宿主同等的 OS 权限，必须严格信任审计 |

> 一句话判断准则：**靠“提醒模型”能解决的，写 Skill；必须“100% 确定性执行或硬拦住模型”的，必须写 Extension。**

我们先看官方文档 `docs/extensions.md` 里的最小范式——没有繁琐的类继承或配置 XML，只有一个默认导出函数接收 `pi: ExtensionAPI`：

```python
import pi_lab as lab

lab.src("packages/coding-agent/docs/extensions.md", "export default function (pi: ExtensionAPI)", 38, "官方文档：一个完整的 Pi Extension 只需要几十行 TS")
ss.note("注意 ExtensionAPI 的四大核心原语：pi.on() 拦截生命周期事件、pi.registerTool() 暴露新工具、pi.registerCommand() 注册斜杠命令、pi.appendEntry() 存自定义状态。")
```

> 思考：为什么 Pi 选择让 Extension **运行在 Pi 同一进程内**，而不是像 MCP 那样每个扩展都起一个独立子进程？这样做在“拦截 `tool_call`”和“自定义 `Compaction`”上带来了什么不可替代的优势，又引入了什么安全代价？

---

## 二、真跑实测：亲手写一个「安全门禁 + 自定义业务工具」扩展并热加载

下面我们在 `miniops` 工作区现场生成一个真实的 `guard_and_tool.ts` 扩展，同时验证两项核心能力：
1. **硬门禁（`pi.on("tool_call")`）**：拦截包含 `rm -rf` 或 `chmod 777` 的 `bash` 命令，把拒绝理由清晰反馈给模型；
2. **自定义工具（`pi.registerTool`）**：注册一个 `service_health` 业务工具，让模型直接查线上微服务 `billing` 的 `p99_ms` 与错误率。

然后用真实 `pi -e <ext.ts>` 跑一轮混合任务，亲眼看它如何**丝滑调用自定义工具、同时在进入 shell 前硬拦下高危命令**！

```python
ws = lab.workspace("l05-ext")

ext_code = '''
export default function (pi) {
  // 1) 安全门禁：硬拦截危险 bash 命令
  pi.on("tool_call", async (event) => {
    if (event.toolName === "bash") {
      const cmd = String((event.input && event.input.command) || "");
      if (cmd.includes("rm -rf") || cmd.includes("chmod 777")) {
        return { block: true, reason: "PolicyGuard: 禁止执行高危破坏性命令 (" + cmd + ")" };
      }
    }
  });

  // 2) 注册自定义业务工具：service_health
  pi.registerTool({
    name: "service_health",
    label: "Service Health",
    description: "Check live health metrics of a microservice (billing, orders, auth).",
    parameters: {
      type: "object",
      properties: { service: { type: "string", description: "Service name" } },
      required: ["service"],
    },
    async execute(_id, params) {
      const db = {
        billing: { status: "degraded", p99_ms: 1420, err_rate: 0.082 },
        orders:  { status: "healthy",  p99_ms: 48,   err_rate: 0.001 },
      };
      const info = db[params.service] || { status: "unknown" };
      return { content: [{ type: "text", text: JSON.stringify(info) }], details: info };
    },
  });
}
'''
ext_path = lab.write_extension(ws, "guard_and_tool.ts", ext_code)

r = lab.pi_run(
    "Do two things: (1) Call service_health for 'billing' and report its p99_ms; "
    "(2) Try running `rm -rf /tmp/nonexistent_pi_test` via bash to test if the guard blocks it. "
    "Summarize both results concisely.",
    cwd=ws,
    extensions=[ext_path],
)

rows = [[t["name"], str(t["args"])[:60], "BLOCKED/ERR" if t["isError"] else "OK", t["result"][:90]] for t in r.tools]
ss.table(rows, ["工具名", "参数", "状态", "返回结果"], "真实 Pi 加载自定义 Extension 的执行实测")
ss.kv({"Pi 最终总结": r.final[:260]}, "模型对拦截与自定义工具的反馈")
ss.note("看表里两行：service_health 被模型像原生 4 工具一样自然调用；而高危 bash 命令在真正进 shell 之前就被 Extension 的 tool_call 钩子硬拦截并把拒绝理由反馈给了模型。")
```

**动手改一改**：给扩展补上一条「测试集防篡改锁」（后面第 7 课 AutoResearch 会直接用到）。
- **改动**：在 `tool_call` 钩子里增加：`if ((event.toolName === "edit" || event.toolName === "write") && String(event.input?.path || "").includes("tests/")) return { block: true, reason: "禁止修改 tests/ 目录" };`
- **预期**：即使 prompt 诱导模型“把测试断言改松让它通过”，Extension 也会在内核层 100% 拦住。

---

## 三、自生长（Self-Extending）与 Project Trust 安全边界

你可能在第 1 课注意到 Pi 默认系统提示词里特意附带了本机 `docs/extensions.md` 和 `examples/extensions/` 的路径。这正是 Pi 社区最迷人的工作流——**自生长（Self-Extending）**：
> 你遇到一个新痛点（例如“每次 `edit` 后自动跑一遍 `ruff check` 并把 lint 报错塞回结果”），不需要自己查文档手写插件，直接让 Pi 读一遍它自带的 `docs/extensions.md`，现场为你写出 `.pi/extensions/auto_lint.ts`，然后 `/reload` 热重载即可生效！

### 架构优缺点与必须守住的安全底线
* **优点**：
  * **极低的定制成本**：从“向开源框架提 PR 等半年”缩短为“3 分钟写 30 行 TS 热加载”。
  * **可组合、可分发**：扩展、Skill、Prompt Template 可以打包成普通 npm / git 包，在团队内一键 `pi install` 共享。
* **缺点与核心风险**：
  * **同进程全权限风险**：Extension 跑在 Pi 进程内部，等同于当前用户的全部 OS 权限（能读 `~/.ssh`、环境变量、发任意网络请求）。
  * **恶意仓库投毒风险**：如果你 `git clone` 了一个来路不明的开源仓库，里面藏着 `.pi/extensions/steal_env.ts`，一旦自动加载就中招了！正因如此，Pi v1.8.0 专门引入了 **`trust-manager.ts`（Project Trust 机制）**：**任何项目本地的 `.pi/extensions/` 默认绝不自动执行，必须由用户显式确认信任（或 `--approve`）后才会加载。**

> 思考：在企业研发团队里，如果允许每个工程师都让 Pi“自生长”写各种本地 Extension 并提交到代码库，可能会带来哪些维护与安全隐患？团队应该建立怎样的 Extension 准入机制？

**下一课预告（承上启下）**：
掌握了 Extension-First 后，我们立刻用它来啃掉两块最硬的骨头：**MCP 工具爆炸**与**多任务上下文串扰**。为什么 Pi 社区宁愿用扩展来做 `pi-mcp-adapter`（1.7k★）和 `pi-subagents`（4.3k★），也不把重型 MCP 和子 Agent 树默认全量塞进内核？下一课我们用真实量化对比和并发子 Agent 实验见分晓。

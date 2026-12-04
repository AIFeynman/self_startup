# 12 生产上下文工程、Virtual Models 容灾路由与 Codemode
<!-- minutes: 35 -->
<!-- know: AGENTS.md 与 Custom Compaction, Virtual Models 容灾路由, Codemode QuickJS 编排, Sticky Routing -->
<!-- gpu: no -->

懂架构原理和真正把 Pi 用成“一线生产力核武器”，中间隔着三道极其具体的生产 Know-how：
1. **上下文工程失控**：很多团队把 `AGENTS.md` 写成 3,000 字的“百科全书”，结果每轮白烧 token 且关键约束被稀释；而跑长任务触发默认 Compaction 时，又经常把“正在修的那个报错和未通过的测试命令”压缩丢了。
2. **单模型单点故障**：第 2 课我们手动调用过 `set_model`，但在真实企业应用里，你需要的是**对用户透明的智能路由与自动容灾**——简单问题走便宜快模型、复杂推理走强模型、主模型报 429/503 时自动降级到备用模型，同时还不能每步乱切把 Prompt Cache 打穿。
3. **高频批量调用太慢太贵**：当 Agent 需要并行读 20 个文件、调 15 次接口再做聚合过滤时，传统 JSON Tool Calling 要来回往返 15 次 LLM，既慢又贵。

这一课我们直击 Pi v1.8.0 官方提供的三大生产级武器：**`AGENTS.md` + `session_before_compact` 自定义压缩**、**`pi.registerVirtualModel()` 容灾路由**、以及 **`packages/codemode` QuickJS 沙箱编排**。

---

## 一、实战 Know-how 1：`AGENTS.md` 分层与 `session_before_compact` 防失忆

一线高手使用 Pi 时，对上下文文件有一条铁律：**`AGENTS.md` 只写“每轮都必须遵守的极简硬约束”（控制在 40–80 行内）；按需才会用到的领域 SOP 一律拆成 `SKILL.md`（启动时只占 1 行描述，触发时才按需加载全文）。**

| 放置位置 | 作用范围 | 该放什么 | 常见反模式（千万别做） |
|---|---|---|---|
| `~/.pi/agent/AGENTS.md` | 个人全局 | 个人偏好（语言、提交风格、常用工具习惯） | 塞进某个特定项目的表结构或部署命令 |
| `<repo>/AGENTS.md` | 项目级 | 唯一构建/测试命令、目录禁区、核心架构红线（≤ 80 行） | 粘贴整篇需求文档、历史变更日志、冗长代码规范 |
| `.pi/skills/<name>/SKILL.md` | 按需触发 | 数据库迁移流程、发布检查单、性能分析 SOP | description 写得太泛（如“通用助手”），导致模型永远不触发或误触发 |

### 用 `session_before_compact` 彻底根治“压缩失忆”
当长对话逼近窗口上限触发 Compaction 时，Pi 会在压缩前发出 **`session_before_compact`** 事件（详见 `docs/compaction.md`）。生产级扩展可以在这里接管摘要生成，**强制把“项目不可变约束 + 当前正在修改的文件清单 + 最近失败的测试命令”锚定在摘要的 `## Critical Context` 段落里**，绝不靠通用摘要模型碰运气。

---

## 二、实战 Know-how 2：`Virtual Models`——透明路由、Sticky Cache 与自动容灾

在 Pi v1.8.0 里，你不需要在外部搭一套 Nginx/LiteLLM 网关才能做模型路由——通过 **`pi.registerVirtualModel()`**，扩展可以直接注册一个逻辑模型（如 `router/auto`），在每次发请求前动态决定派发给哪个物理模型！

这里面藏着一个**极其关键的生产 Know-how（Sticky Routing 保缓存法则）**：

```
  用户发新消息 (reason == "user")
     └─► 路由器按复杂度/thinkingLevel 选定物理模型（例如 simple → deepseek-flash, hard → deepseek-v4-pro）
  工具返回后的续跑 (reason == "continuation")
     └─► ★ 必须返回 request.previous！死守同一个物理模型，保住 KV Prompt Cache 与 thinking signature！
  上游 429/503 失败重试 (reason == "retry")
     └─► 检查 request.failed.message.errorMessage → 若过载/限流，立刻自动降级切换到备用物理模型！
```

先看官方文档 `docs/virtual-models.md` 的真实范式，再亲手注册并真跑一个 `router/auto` 虚拟模型！

```python
import pi_lab as lab

lab.src("packages/coding-agent/docs/virtual-models.md", "## Register a virtual model", 28, "官方文档：pi.registerVirtualModel() 实现 Sticky Routing")
ss.note("盯住第 44–45 行：request.reason !== 'user' && sticky 时直接返回 sticky——这是防止虚拟模型每步横跳打穿 Prompt Cache 的核心秘诀。")
```

### 真跑实测：注册真实虚拟模型 `router/auto` 并验证按 `thinkingLevel` 动态派发

下面我们写一个真实的 `virtual_router.ts` 扩展，注册 `router/auto`（支持 `low` / `high` 两档）：
- 选 `router/auto` + `--thinking low` → 自动派发给 **`deepseek/deepseek-flash`**；
- 选 `router/auto` + `--thinking high` → 自动派发给 **`deepseek/deepseek-v4-pro`**；
- 且工具续跑（`continuation`）自动粘滞，失败重试（`retry`）自动降级到 `deepseek-flash`！

```python
ws = lab.workspace("l12-vmodel")
router_ext = lab.write_extension(ws, "virtual_router.ts", '''
export default function (pi) {
  pi.registerVirtualModel({
    provider: "router",
    id: "auto",
    name: "Auto DeepSeek Router",
    thinkingLevels: ["low", "high"],
    route(request, ctx) {
      // 1) 失败重试时自动容灾降级到高可用快模型
      if (request.reason === "retry" && request.failed) {
        const fb = ctx.modelRegistry.find("deepseek", "deepseek-flash");
        if (fb) return { model: fb, thinkingLevel: "low" };
      }
      // 2) 工具续跑严格粘滞，保住 KV Prompt Cache
      if (request.reason === "continuation" && request.previous) {
        return { model: request.previous.model, thinkingLevel: request.previous.thinkingLevel ?? "low" };
      }
      // 3) 新用户输入按 thinkingLevel 动态路由
      const targetId = request.thinkingLevel === "high" ? "deepseek-v4-pro" : "deepseek-flash";
      const model = ctx.modelRegistry.find("deepseek", targetId);
      if (!model) throw new Error("Physical model not found: " + targetId);
      return { model, thinkingLevel: request.thinkingLevel };
    },
  });
}
''')

r_low = lab.pi_run("Reply with exactly: LOW_OK", cwd=ws, model="router/auto", thinking="low", extensions=[router_ext], no_tools=True)
r_high = lab.pi_run("Reply with exactly: HIGH_OK", cwd=ws, model="router/auto", thinking="high", extensions=[router_ext], no_tools=True)

ss.table([
    ["router/auto (thinking=low)", r_low.model, r_low.duration_ms, f"{r_low.cost_yuan:.4f}", r_low.final[:40]],
    ["router/auto (thinking=high)", r_high.model, r_high.duration_ms, f"{r_high.cost_yuan:.4f}", r_high.final[:40]],
], ["请求的逻辑模型", "实际派发的物理模型", "耗时(ms)", "费用(元)", "回复"], "真实 Pi v1.8.0 Virtual Model 动态路由实测")
ss.note("看「实际派发的物理模型」列：上层业务代码只写死了 router/auto，底层却按档位自动派发到了不同的真实物理模型，并内置了 retry 自动降级容灾。")
```

**动手改一改**：体验基于「输入消息长度/关键词」的智能路由。
- **改动**：在 `route()` 里把 `targetId` 的判断条件改为：如果最新用户消息里包含 `"architecture"` 或 `"optimize"` 就路由到 `deepseek-v4-pro`，否则一律走 `deepseek-flash`。
- **说明**：这正是企业级 AI 网关在不改任何上层调用方代码的前提下，做“灰度分流 + 降本路由 + 故障降级”的标准做法。

---

## 三、实战 Know-how 3：Pi v1.8.0 的 `codemode`——用 QuickJS 脚本替代 20 轮工具往返

传统 JSON Tool Calling 有一个天然瓶颈：**如果任务需要读取 15 个文件、逐个解析 JSON 再汇总出错误率最高的 Top 3**，传统模式要么发 15 轮串行请求（延迟爆炸），要么把 15 个大文件全塞进上下文（Token 爆炸）。

Pi v1.8.0 新增的 **`packages/codemode`** 给出了极其现代的解法：
* 给模型提供一个运行在 **QuickJS 轻量沙箱**（无 Node API、无直连文件系统、无直连网络）里的 `codemode` 工具；
* 模型直接写一段 `async` JavaScript，在沙箱内用 `await Promise.all([...].map(p => tools.read({path: p})))` 并发调工具，在沙箱内存里完成正则过滤、排序聚合，**只把最终 5 行摘要 `return` 给模型**！
* 更妙的是，它还支持 `store(key, val)` / `load(key)`（按 Session 分支隔离持久化中间状态）以及 `searchTools()`（BM25 工具搜索）和 `models.classify()`（直接调轻量非 LLM 分类器模型）。

| 维度 | 传统 JSON Tool Calling | Pi v1.8.0 `codemode`（QuickJS 沙箱） |
|---|---|---|
| **批量多步操作（如扫 20 文件/调 10 接口）** | 多轮 LLM 往返，中间原始数据全部进上下文 | **1 次 LLM 调用写脚本并发执行**，中间大结果留在沙箱内过滤 |
| **安全性** | 依赖工具权限 | QuickJS 沙箱无 OS/FS/Net API，只能通过受控 `tools.*` 与外界交互 |
| **主要缺点（何时不用）** | — | 简单的 1–2 步交互用原生 4 工具更直接；复杂 JS 脚本写错会整段重跑（且已执行的副作用不会自动回滚） |

```python
lab.src("packages/coding-agent/docs/codemode.md", "## Globals", 20, "官方文档：Codemode QuickJS 沙箱暴露的受控全局 API")
ss.note("把 codemode 和第 3 课的 context-mode 联系起来看：两者都在做同一件事——让「大数据的搬运与过滤」发生在模型上下文之外。")
```

> 思考：为什么 `codemode` 文档里特别强调“A failed script keeps its partial output, and tool calls made before a failure are not undone”？如果你在 `codemode` 脚本里批量调用 `tools.edit` 修改 10 个文件，改到第 6 个抛异常了，应该如何设计防脏写机制？

**下一课预告（承上启下）**：
现在你已经掌握了个人的全套高阶应用技巧（上下文工程、容灾路由、Codemode）。但当你把这套能力推广给 **20 人的研发团队**、并且在凌晨 3 点的生产流水线遇到 **缓存命中归零 / `bash` 卡死超时 / RPC 僵尸进程** 时，怎么打包分发、怎么 3 分钟精准定位故障？第 13 课我们进入**团队规模化分发（Pi Packages）与逆风局排障手册**。

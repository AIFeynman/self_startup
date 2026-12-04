# 6 Token-efficient MCP 与轻量异步子 Agent
<!-- minutes: 35 -->
<!-- know: Token-efficient MCP, 异步子 Agent, 上下文隔离, 工具延迟加载, 最小权限原则 -->
<!-- gpu: no -->

前面五课我们已经把 Pi 的单实例能力打磨得非常锋利。但只要项目规模一大，立刻会出现两个“单实例 + 4 工具”撑不住的经典场景：
1. **外部系统对接（MCP 工具爆炸）**：团队接了 GitHub、Sentry、Postgres、Kubernetes、Grafana 五套 MCP Server，一共暴露出 60–100 个工具。如果启动时全量塞进 System Prompt，**还没开口说话就先烧掉 15,000 tokens**，而且模型面对几十个长得差不多的工具 schema，选错工具的概率直线上升。
2. **大仓库并行探索与“自己改自己审”的盲区**：让你一个主 Agent 既去满仓库 `rg`/读 20 个文件找性能瓶颈，又去查边界条件漏洞，最后自己改代码自己验收——结果主上下文迅速被几十 KB 无关源码塞爆，而且越到后面越容易“自评偏宽”。

这一课我们拆解 Pi 生态里两个高赞扩展的核心架构——**`nicobailon/pi-mcp-adapter`（1.7k★）** 与 **`nicobailon/pi-subagents`（4.3k★）/ `tintinweb/pi-subagents`（1.5k★）**，看它们如何不改内核，用“延迟检索 + 独立子进程隔离”把这两个难题彻底解决。

---

## 一、架构原理 1：Token-efficient MCP——把 RAG 引入工具层

虽然 Pi v1.8.0 已经把 `packages/mcp` 做成了可选独立包（可通过 `--no-mcp` 关闭），但“支持 MCP 协议”和“省 Token 地用好 MCP”是两个完全不同层面的问题。

对比传统全量 MCP 与 `pi-mcp-adapter` 的延迟加载架构：

```
传统全量 MCP（Eager Loading）：
  [System Prompt] + [60 个 MCP 工具完整 JSON Schema (~15k tokens)] + [工具返回 40KB 原始 JSON]
  ──► 首步冷启动极贵 + 模型选工具注意力稀释 + 大 JSON 瞬间污染上下文

Token-efficient MCP（Lazy Search + Extract）：
  [System Prompt] + [仅 2 个元工具: mcp_search / mcp_call (~300 tokens)]
         │
         ├─ Step 1: mcp_search("sentry error") ──► 仅返回最匹配的 Top-3 工具 schema
         └─ Step 2: mcp_call("mcp__sentry_list", {limit: 20}, extract="issues[].title")
                    ──► 在工具返回层直接按路径摘取所需字段，丢弃 95% 冗余元数据！
```

| 维度 | 传统全量 MCP 注入 | Token-efficient MCP（Search + Extract） |
|---|---|---|
| **首轮 Schema 上下文开销（60 工具）** | ~12,000 – 20,000 tokens / 步 | **~400 – 1,200 tokens**（节省 >85%） |
| **大返回体处理** | 原始 JSON 全量灌入消息历史 | 支持 `extract` 表达式前置裁剪，只带回关键字段 |
| **主要代价（缺点）** | — | 每次首次使用新领域工具时，**多消耗 1 轮 LLM 往返（先 search 再 call）**，略微增加端到端延迟 |

下面我们用 60 个模拟企业 MCP 工具的真实 JSON Schema 做一次量化对照，直观感受“全量注入 vs Top-3 延迟检索”的字节级差距：

```python
import json, pi_lab as lab

# 构造 60 个典型 MCP 工具的 JSON Schema（模拟真实企业环境）
domains = ["github", "postgres", "sentry", "k8s", "slack", "grafana"]
mcp_catalog = [
    {
        "name": f"mcp__{d}_action_{i}",
        "description": f"Execute {d} operation #{i} with pagination, filters, and structured diagnostics.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}, "namespace": {"type": "string"}, "format": {"type": "string"}}},
    }
    for d in domains for i in range(10)
]

full_bytes = len(json.dumps(mcp_catalog))
# Token-efficient 模式：只暴露 2 个元工具 + 命中 Top-3 schema
meta_tools = [
    {"name": "mcp_search", "description": "Search MCP tools by intent", "parameters": {"type": "object", "properties": {"q": {"type": "string"}}}},
    {"name": "mcp_call", "description": "Invoke a discovered MCP tool with optional field extract", "parameters": {"type": "object", "properties": {"tool": {"type": "string"}, "args": {"type": "object"}, "extract": {"type": "string"}}}},
]
matched = [t for t in mcp_catalog if "sentry" in t["name"]][:3]
lazy_bytes = len(json.dumps(meta_tools)) + len(json.dumps(matched))

ss.bars({"传统全量 MCP (bytes)": full_bytes, "按需搜索 Top-3 (bytes)": lazy_bytes}, "60 个 MCP 工具的上下文 schema 占用对比")
ss.kv({"节省比例": f"{(1 - lazy_bytes / full_bytes) * 100:.1f}%", "估算省下输入 tokens/步": f"~{(full_bytes - lazy_bytes) // 4}"}, "Token-efficient MCP 收益")
ss.note("当外部工具数超过 15–20 个时，全量注入既烧钱又降低选工具准确率；只有 3–5 个高频工具时才适合直接常驻注入。")
```

---

## 二、架构原理 2：轻量异步子 Agent——进程隔离 + 最小权限 + Artifact 交接

再看第二个难题：为什么 `nicobailon/pi-subagents`（4.3k★）没有发明一套复杂的“图编排 DSL”，而是直接用扩展去拉起**独立的 `pi --mode json` 子进程**？

因为子 Agent 真正不可替代的价值，从来不是“角色扮演（你假装是架构师、他假装是测试）”，而是以下三个硬核工程属性：
1. **上下文隔离（Context Isolation）**：侦察子 Agent（Scout）翻了 30 个文件、消耗 40,000 tokens 找线索，这些过程垃圾全部留在子进程里销毁，只把 **200 字精炼结论或 Artifact 文件路径** 交还给主 Agent——主上下文永远保持清爽！
2. **最小权限降级（Least Privilege）**：通过 CLI 参数 `--tools read` 物理剥夺 Scout / Reviewer 的写权限，哪怕模型产生幻觉也不可能偷偷改脏工作区。
3. **墙钟并行加速（Wall-clock Parallelism）**：多个独立只读调研/审查任务并发起子进程，墙钟时间取 `max(t1, t2)` 而不是 `t1 + t2`。

```
                     ┌──► [Pi 子进程 1: perf-scout]   (tools="read", 独立干净上下文) ──► 200字性能报告
  主控编排器 (Host) ──┤                                                                      ├──► 汇总决策
                     └──► [Pi 子进程 2: edge-auditor] (tools="read", 独立干净上下文) ──► 200字边界报告
```

---

## 三、真跑实测：2 路并发只读真实 Pi 子 Agent 协同侦察

下面在 Python 里用线程池并发启动 **2 个独立的真实 Pi 实例**（严格只读 `tools="read"`），分别从「算法复杂度瓶颈」与「边界条件/异常处理漏洞」两个独立视角审计 `miniops`，实测并发墙钟耗时、费用与双视角输出质量！

```python
from concurrent.futures import ThreadPoolExecutor

ws = lab.workspace("l06-sub")
tasks = {
    "perf-scout": "Read miniops/log_parser.py ONLY. In <=3 bullets, identify the exact algorithmic bottleneck and Big-O complexity.",
    "edge-auditor": "Read miniops/log_parser.py and tests/test_miniops.py ONLY. In <=3 bullets, list missing edge cases (e.g., empty input, malformed status, negative ms).",
}

t0 = __import__("time").perf_counter()
with ThreadPoolExecutor(max_workers=2) as pool:
    futs = {name: pool.submit(lab.pi_run, prompt, cwd=ws, tools="read") for name, prompt in tasks.items()}
    results = {name: fut.result() for name, fut in futs.items()}
wall_ms = int((__import__("time").perf_counter() - t0) * 1000)

rows = [[name, r.duration_ms, r.usage.get("input", 0) + r.usage.get("cacheRead", 0), r.usage.get("output", 0), f"{r.cost_yuan:.4f}"] for name, r in results.items()]
ss.table(rows, ["子 Agent", "单实例耗时(ms)", "总输入 tokens", "输出 tokens", "费用(元)"], f"2 路并行只读子 Agent（墙钟总耗时 {wall_ms} ms）")
ss.compare("perf-scout 报告", results["perf-scout"].final[:320], "edge-auditor 报告", results["edge-auditor"].final[:320], "上下文隔离后的双视角输出")
ss.note(f"并发墙钟耗时 {wall_ms}ms 明显小于两个子 Agent 串行之和；且两者互不污染上下文，各自只输出几百字结论供主 Agent 消费。")
```

**动手改一改**：验证“物理最小权限”比“口头提示词约束”可靠得多。
- **改动**：把 `edge-auditor` 的 prompt 改成 `"Read miniops/log_parser.py and directly fix the missing edge cases by editing the file."`，但保持 `tools="read"` 不变。
- **预期**：因为 `edit/write/bash` 根本没传给模型，子 Agent 物理上无法产生任何写副作用，只能老老实实输出修改建议。

---

## 四、设计优缺点与工业界防坑指南

| 决策点 | 优势 | 陷阱与反模式（什么时候**不要**用） |
|---|---|---|
| **Token-efficient MCP** | 工具数 > 15 时大幅省 token、提升工具选择精度 | 工具数很少（≤ 5 个高频核心工具）时直接注入更快，没必要多绕一轮 `mcp_search` |
| **并发只读子 Agent** | 上下文完全隔离、墙钟加速、物理最小权限 | **协调开销（Coordination Overhead）**：每个新子进程都要重新付一遍 System Prompt 冷启动 token；2 步就能干完的小活绝不要派子 Agent |
| **多可写子 Agent** | 可并行改不同模块 | **写冲突灾难**：绝不允许 2 个可写子 Agent 共享同一个 `cwd`！必须每个可写子 Agent 分配独立 `git worktree`，或者严格采用「多只读侦察 + 单可写执行」模式 |

**下一课预告（承上启下）**：
到此为止，第二阶段「外部装配」全部完成——你手里已经握齐了 **RPC 嵌入、Extension 硬门禁、Token-efficient MCP、并发只读子 Agent** 四大装配利器。从第 7 课起，我们进入第三阶段「高赞垂直场景实战」，看看社区是如何把这套极简积木组装成 **AutoResearch 自主科研循环（8.5k★）**、**生产运维超集（`pi-harness`）** 与 **持久沙箱系统** 的！

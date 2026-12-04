# 3 树状 JSONL Session、Branch Summary 与上下文防腐烂
<!-- minutes: 35 -->
<!-- know: 树状 JSONL Session, Branch Summary, Context Mode 防腐烂, 非破坏性 Compaction -->
<!-- gpu: no -->

上一课结尾留下了一个现实问题：你在第 2 步发现 Agent 走偏了，用 `steering` 把它拉回正轨；或者你尝试了一种激进的重构思路，折腾了 6 步、吐了 300 行报错，最后决定放弃。

在传统的**线性会话（Linear History：`messages = [...]`）**架构里，这时你只有两个都不好的选择：
1. **继续在当前会话硬聊**：前面 6 步的报错堆栈和废弃代码永远留在上下文里，不仅每步都在多付 token 钱，还会持续分散模型注意力（上下文污染 / Context Rot）；
2. **彻底 `/new` 重开一个新会话**：干净是干净了，但你前 5 步辛辛苦苦让模型读完的仓库架构、以及“刚才那种重构方案为什么行不通”的教训全丢了，新会话很可能一头再撞进同一个坑！

这一课拆解 Pi 解决“长程上下文退化”的两道核心防线：
* **防线一（内核级数据结构）**：Pi 独有的 **Append-only 树状 JSONL Session + Branch Summary + 非破坏性 Compaction**；
* **防线二（生态级前置拦截）**：社区 34.6k★ 的 **`mksglu/context-mode`**，用本地 SQLite FTS5 把大工具输出挡在上下文窗口之外。

---

## 一、架构原理 1：把“存储日志”与“模型上下文”彻底解耦

绝大多数框架把 `messages[]` 同时当成「持久化文件」和「发给 LLM 的上下文」——两者强耦合的结果就是：一旦要回滚或压缩，就不得不破坏性地修改历史。

Pi 在 `packages/coding-agent/src/core/session-manager.ts` 里采用了经典的 **事件溯源（Event Sourcing）** 架构：

```
磁盘上的 session.jsonl（永不修改历史行，永远只向末尾 Append）：
  L1: {id: "a1", parentId: null, type: "message", role: "user",      text: "摸底 miniops"}
  L2: {id: "a2", parentId: "a1", type: "message", role: "assistant", text: "读完 log_parser.py..."}
  L3: {id: "b1", parentId: "a2", type: "message", role: "user",      text: "尝试激进重写"}        ← 分支 A（死胡同）
  L4: {id: "b2", parentId: "b1", type: "message", role: "assistant", text: "报错 200 行..."}      ← 放弃！
  L5: {id: "c1", parentId: "a2", type: "branch_summary",             text: "分支A因边界条件失败"} ← 从 a2 分叉并带回教训！
  L6: {id: "c2", parentId: "c1", type: "message", role: "user",      text: "改用稳健字典聚合"}    ← 当前 leafId = c2

发给 LLM 的真实上下文（Projection：从 root 沿 parentId 走到当前 leafId）：
  [a1] → [a2] → [c1 (仅 2 行教训摘要)] → [c2]    （b1、b2 的 200 行报错彻底消失！）
```

### 这套数据结构一次解决了 3 个高难度工程问题：

| 机制 | 底层实现 | 解决的痛点 |
|---|---|---|
| **任意节点回溯与分叉（`branch` / `/fork`）** | 只需把内存指针 `leafId` 移回早期节点（如 `a2`），新消息的 `parentId` 指向 `a2` 即可 | 试错零成本；废弃支线的报错瞬间从上下文中消失，却仍完整保留在磁盘上供审计 |
| **分支摘要（`branchWithSummary`）** | 切分支时自动/手动追加一条 `branch_summary` 节点，把废弃支线的结论浓缩带入新分支 | **既清掉了死胡同的噪音，又防止新分支重踩同一个坑** |
| **非破坏性 Compaction** | 压缩时不删除旧行，而是在树上追加一条 `compaction` 节点；`buildSessionContext()` 投影时从最新 `compaction` 节点往后组装 | 100% 保留原始审计轨迹，且支持事后回放、对比不同压缩策略的效果 |

我们直接看 `SessionManager` 的真实源码，确认 `byId`、`leafId` 和 `branchWithSummary` 是如何寥寥数行就撑起整棵会话树的：

```python
import pi_lab as lab

lab.src("packages/coding-agent/src/core/session-manager.ts", "export class SessionManager", 26, "真实源码：SessionManager 用 byId + leafId 维护树状会话")
lab.src("packages/coding-agent/src/core/session-manager.ts", "branch(branchFromId: string)", 26, "真实源码：branch() 与 branchWithSummary() 分支机制")
ss.note("关键洞察：磁盘上是完整历史树（Append-only JSONL），内存投影是从根到当前 leafId 的单一活跃路径。这种读写分离是构建可回溯 Agent 的基石。")
```

> 思考：为什么 Pi 选择 **Append-only JSONL**（每行一条独立 JSON），而不是把整个会话树存成一个大 JSON 文件？当进程在写入中途突然被 `kill -9` 或断电时，JSONL 和整体 JSON 覆盖写的结果有什么本质区别？

---

## 二、真跑实测：透视真实落盘的 `.jsonl` 树结构

下面用真实 `PiRpc` 在独立 `session_dir` 里连续跑两轮对话，直接读取磁盘上生成的 `.jsonl` 文件，把每一行的 `type`、`id`、`parentId` 打印出来——你会亲眼看到一条真实的父子链表是如何在磁盘上逐行生长的。

```python
import json
from pathlib import Path

ws = lab.workspace("l03-tree")
sdir = ws / ".sessions"

with lab.PiRpc(cwd=ws, session_dir=sdir) as rpc:
    r1 = rpc.prompt_and_wait("Read README.md and reply with one word: READ_OK")
    r2 = rpc.prompt_and_wait("Now invent a random codename for this project in 1 word.")
    stats = rpc.get_session_stats()
    entries = rpc.get_entries()

sfile = Path(stats["sessionFile"])
raw_lines = [json.loads(x) for x in sfile.read_text(encoding="utf-8").splitlines() if x.strip()]
rows = [[e.get("type"), str(e.get("id", ""))[:8], str(e.get("parentId", ""))[:8], (e.get("message") or {}).get("role", "-")] for e in raw_lines[:10]]

ss.table(rows, ["entry type", "id", "parentId", "role"], f"真实落盘 JSONL 树结构（共 {len(raw_lines)} 行）")
ss.kv({"Session 文件": sfile.name, "树节点数": len(entries), "总 tokens": (stats.get("tokens") or {}).get("total")}, "Session 树统计")
ss.note("盯住 id 和 parentId 列：每一条消息、工具调用、模型变更都通过 parentId 串成有向树；后续任何 RPC fork(entryId) 都只需指向其中任意一个 id。")
```

---

## 三、架构原理 2：上下文防腐烂的“另一半”——Context Mode（34.6k★）

树状会话和 Compaction 解决了**“走弯路后的清理”**与**“长对话后的总结”**，但它们治不了另一个更凶猛的污染源：**单次工具调用的原始大输出**。

在真实运维或测试排障里，一个 `kubectl logs`、一次 Playwright DOM 快照、一次全量 `pytest -vv`，动辄吐出 **45KB–100KB** 原始文本。如果直接塞进上下文：
1. 3 次查询就能吃掉 40% 的有效注意力窗口；
2. 等被迫触发 Compaction 时，摘要模型面对几万字日志，极易把**你真正正在修改的文件名、行号和未通过的断言**给摘要丢了（这就是臭名昭著的 **Compaction 失忆症**）。

Pi 生态 34.6k★ 的 **`mksglu/context-mode`** 给出了极简而致命的解法——**把大输出挡在上下文门外**：
- 工具执行后的原始大结果**不直接返回给 LLM**，而是留在本地并写入一个内存/临时 **SQLite FTS5 全文倒排索引**；
- 只给 LLM 返回一句简短回执（“共 600 行，已建索引”），由 LLM 按关键词（如 `ERROR OR 502`）检索出真正相关的 Top-K 行！

下面我们用 600 行（~45KB）模拟运维日志实测两种方式的上下文占用差距：

```python
import sqlite3

# 模拟一条 600 行（~45KB）的真实运维日志，其中只藏了 4 条关键错误
raw_logs = [f"2026-12-01T10:{i//60:02d}:{i%60:02d}Z INFO worker={i%8} GET /health 200 12ms" for i in range(600)]
for pos, msg in [(88, "ERROR db_pool exhausted timeout=5000ms"), (241, "ERROR OOMKilled container=billing"), (412, "WARN retry=3 /api/pay 502"), (519, "ERROR db_pool deadlock detected")]:
    raw_logs[pos] = f"2026-12-01T10:05:00Z {msg}"
full_text = "\n".join(raw_logs)

# Context Mode 思路：落盘到 SQLite FTS5，只检索相关片段返回给 Agent
con = sqlite3.connect(":memory:")
con.execute("CREATE VIRTUAL TABLE logs USING fts5(line_no, body)")
con.executemany("INSERT INTO logs VALUES (?, ?)", [(str(i), ln) for i, ln in enumerate(raw_logs)])
hits = con.execute("SELECT line_no, body FROM logs WHERE logs MATCH 'ERROR OR 502' LIMIT 10").fetchall()
filtered_text = "\n".join(f"L{n}: {b}" for n, b in hits)

ratio = (1 - len(filtered_text) / len(full_text)) * 100
ss.bars({"原始全量灌入 (bytes)": len(full_text), "FTS5 按需提取 (bytes)": len(filtered_text)}, "单次运维日志查询的上下文占用对比")
ss.kv({"压缩率": f"{ratio:.1f}%", "命中关键错误行数": len(hits), "返回给模型的内容": filtered_text}, "Context Mode 效果")
ss.note("99%+ 的字节被挡在了上下文窗口之外！前置过滤不仅比事后 LLM Compaction 便宜两个数量级，而且 100% 保留精确行号与原始报错。")
```

**动手改一改**：把 `raw_logs` 规模扩大到 `3000` 行，或把 FTS5 查询改成 `'db_pool'`，观察上下文压缩率与精准召回效果。

---

## 四、设计优缺点与工业界防坑指南

| 方案 | 优点 | 缺点与适用边界 |
|---|---|---|
| **树状 JSONL Session + Branch Summary** | 探索回溯零负担、保留完整审计日志、崩溃只可能损坏最后一行 | 长期不归档的巨型会话树文件可能膨胀到数十 MB，解析变慢；不适合高并发多进程同时写同一个 `.jsonl` |
| **非破坏性 Compaction** | 突破窗口上限、可随时回溯压缩前原文 | **天生有信息损耗**（容易丢精确路径、变量名、隐含约束）；关键工作状态应显式写入 `TODO.md` 或状态文件，不要赌压缩器记性好 |
| **Context Mode（本地索引前置过滤）** | 从源头防止上下文腐烂，省钱且不失真 | 需要 Agent 多花 1 步发起检索查询；对需要通读全局结构的短文件（<200 行）反而多此一举，应按字节阈值（如 `>8KB`）自动触发 |

**下一课预告（承上启下）**：
到此为止，第一阶段「极简内核」全部讲透：我们已经理解了 Pi 内部的 4 工具、多模型热切、双队列控制和树状上下文。从第 4 课起，我们跨出终端 CLI，进入第二阶段「外部装配」——先看看 **OpenClaw（395k★）** 是如何通过 **RPC / SDK** 把 Pi 当成一个可嵌入的“Agent 发动机”装进各种跨语言产品里的。

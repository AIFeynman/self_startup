# 9 子 Agent、团队与 workflow：把活分出去
<!-- minutes: 35 -->
<!-- know: 子 Agent, 上下文隔离, Agent team, workflow -->

一个 agent 读二十个文件，二十份内容都堆在它的上下文里，后面每一步都要为它们付钱，还会把注意力冲散。**子 Agent** 的核心价值不是「并行」，而是**上下文隔离**：子 agent 在自己的上下文里读完、只把结论交回来，主 agent 的上下文只多了几百字。代价是：子 agent 看不到主 agent 知道的东西，交回的结论可能丢细节；总 token 往往更多。

dsh 给了三个层次：
- `subagent` / `subagent_fork` 工具：主 agent 临时派一个（fork 会继承主会话的上下文）；
- `agent-team`：多个长期存在的 agent 互发消息（`send_message`、`list_agents`）；
- `workflow`：用程序写死编排（谁先谁后、扇出几个），不让模型临场决定怎么拆。

## 一个要读很多文件的调研任务
把活分出去之前，先分清 dsh 四种协作原语的上下文隔离方式：

| 机制 | 子方看到的上下文 | 编排方式 | 适用场景 |
|---|---|---|---|
| `subagent` | 全新空上下文（仅主 Agent 给的 prompt） | 主 Agent 临场决定 | 独立调研、隔离大日志/大文件阅读 |
| `subagent_fork` | 继承主会话已有全部历史 | 主 Agent 临场决定 | 需要复用主会话已有前置背景的分支探索 |
| `agent-team` | 各成员持久独立上下文，通过消息互传 | 对等/分工异步协作 | 长期角色分工（开发、测试、审查并发推进） |
| `workflow` | 程序指定输入输出 | 代码写死 DAG / 扇出 | 固定批量流水线，避免模型临场漏项或跑偏 |

在 dsh 源码里（只读模式）调研：`packages/compaction` 下每个包各管什么、彼此怎么配合。单 agent 自己读 vs 要求它把每个包派给一个子 agent。比主上下文的峰值、总花费、耗时。

```python
import harness_lab as lab, json, time
import os
Q = "调研 packages/compaction 目录：下面每个包各管什么、在什么时机起作用、彼此怎么配合。读各包的 README.zh.md 和 src/index.ts，最后用一张表总结。不要修改任何文件。"
ways = [("单 agent", Q), ("委托子 agent", Q + "\n要求：每个包交给一个 subagent 去读，你只汇总它们交回的结论。")]
rows, answers = [], {}
for name, prompt in ways:
    r = ss.agent(prompt, os.getcwd(), env={"DSH_PERMISSION_MODE": "read-only"}, approve=lambda t, why: False, title=name, quiet_tools=True)
    peak = max(u["inputTokens"] + u["cacheReadTokens"] for u in r.usage)
    sub = sum(u["inputTokens"] + u["cacheReadTokens"] for u in r.sub_usage)
    rows.append([name, len(r.usage), peak, len(r.sub_usage), sub, f"{r.cost:.4f}", round(r.seconds)])
    answers[name] = r.final
ss.table(rows, ["方式", "主会话调用", "主上下文峰值 token", "子会话调用", "子会话输入 token", "总花费（元）", "秒"], "上下文隔离的账")
ss.compare("单 agent 的结论", answers["单 agent"][:2000], "委托子 agent 的结论", answers["委托子 agent"][:2000])
ss.note("重点对比「主上下文峰值 token」和「总花费（元）」：委托子 Agent 明显压低了主会话峰值，但因为每个子 Agent 都要重新背一份系统前缀，总花费通常会高于单 Agent。")
```

> 思考：哪份结论更准？逐条对一下 `packages/compaction/README.zh.md` 里的官方说法。如果委托版丢了细节，丢在哪一环——子 agent 没读到，还是交回结论时被压缩掉了？

## 让程序决定怎么拆：workflow
`workflow` 工具让模型写一段固定的编排程序（底层跑在 PTC 运行时上）：例如「对每个包并行派一个子 agent，全部完成后汇总」。比较它和让模型临场决定。

```python
r = ss.agent(Q + "\n要求：用 workflow 工具写一个固定流程——对 packages/compaction 下的每个子目录并行派一个 agent 读，全部完成后再汇总。",
             os.getcwd(), env={"DSH_PERMISSION_MODE": "read-only"}, approve=lambda t, why: False, title="workflow", quiet_tools=True)
wf = [c for c in r.calls if c["name"] == "workflow"]
ss.kv({"调用 workflow 次数": len(wf), "子会话调用": len(r.sub_usage), "花费（元）": f"{r.cost:.4f}"}, "workflow")
if wf:
    ss.show("table", title="模型写的编排程序（参数开头）", cols=["参数"], rows=[[wf[0]["arguments"][:1500]]])
ss.note("看「调用 workflow 次数」和下面展开的编排代码：workflow 把扇出和汇总逻辑固化进一段确定性脚本，主模型不再需要逐个盯进度。")
```

**动手改一改**：把上面 `Q` 里的目录从 `packages/compaction` 换成只含 1–2 个包的目录（如 `packages/spill`），比较单 Agent 与 `workflow` 的耗时和花费。
- **改动**：替换 `Q` 中的目录路径后重跑。
- **预期**：子目录很少时，写 workflow + 拉起子会话的固定开销反而超过单 Agent 直接读。
- **说明**：多 Agent 扇出存在明显的「规模盈亏线」——只有当并行分支数足够多、单分支上下文足够重时才划算。

> 思考：如果 `workflow` 扇出 10 个子 Agent 调研，其中 1 个中途超时失败了，你希望整个 workflow 立刻报错重跑，还是允许部分失败并在汇总阶段显式标注缺失项？这两种策略分别适合什么业务？

## 对照与坑
- 源码：`packages/subagent/subagent`、`packages/subagent/subagent-fork-in-process`、`packages/team/agent-team`、`packages/workflow/workflow-ptc`。
- 对照：learn-claude-code s06（子 agent）、s13（团队）、s16（workflow）；Anthropic《How we built our multi-agent research system》：多 agent 总 token 约为单 agent 的 15 倍，换来的是广度任务上的质量（厂商自报）。
- 坑：子 agent 的 token 记在**子会话**上，只看主会话的 usage 会严重低估花费——`ss.agent` 已把子会话的调用一并记账（`run.sub_usage`）。
- 坑：fork 型子 agent 继承主会话全部上下文，隔离效果最差；要隔离就用普通 subagent 并把任务写完整。

## 前沿：多 Agent 的典型失败模式与工作区隔离
子 Agent 不是越多越好。2025–2026 生产落地里，多 Agent 协作最常踩的三个坑是：
1. **传话失真（Telephone Game）**：主 Agent 摘要给子 Agent、子 Agent 再摘要回报，每经一手就丢一次关键细节（如报错行号、隐含约束），最终合成出看似合理但接口对不上的代码。
2. **共享工作区冲突**：多个写代码子 Agent 同时改同一个目录，会互相覆盖文件、弄乱 `git status` 或跑测试互相干扰——生产级方案是用 **`git worktree` / 独立分支工作区** 给每个写手隔离目录，合并时再统一跑测试。
3. **Token 成本非线性放大**：每个子 Agent 都要重新读系统提示、项目结构与核心文件，且协调轮次本身也要烧 token。如果任务高度耦合（频繁互相依赖中间结果），**单 Agent + 干净上下文压缩**往往比多 Agent 更便宜、更准。

下面用一张对照表梳理「单 Agent / 子 Agent / 多 Agent 团队」的适用边界与隔离方式：

```python
ss.table([
    ["单 Agent + 上下文管理", "强耦合任务（改同一模块、连续调试）", "无传话损耗、缓存命中率最高", "上下文过长后会变慢或遗忘约束"],
    ["独立 Subagent（只读调研）", "大范围只读检索、多视角并行审查", "主会话不被中间日志污染，天然无文件冲突", "交接 prompt 写不清会导致漏查"],
    ["独立 Subagent + git worktree", "模块边界清晰的并行开发/多方案对比", "代码修改与单测互不干扰，失败可直接丢弃分支", "合并冲突需主 Agent 验收，Token 成本约 ×N"],
    ["Workflow（程序编排）", "固定流水线（收集 → 评审 → 汇总）", "流程确定、不会跑偏，适合大批量扇出", "灵活性低于自主 Agent"],
], ["模式", "最适合的场景", "核心优势", "主要风险"], "多 Agent 架构选型与隔离边界")
ss.note("选型口诀：强耦合用单 Agent，只读广度调研用 Subagent，并行写代码必须配 git worktree 物理隔离。")
```

> 思考：什么时候应该用「主 Agent 自己串行干完」，什么时候值得派 3 个子 Agent 并行？（提示：从「上下文污染程度」「任务间耦合度」「文件写冲突」三个维度判断。）

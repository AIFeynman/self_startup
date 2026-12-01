# 3 并行扇出：Send / Map-Reduce 与协调开销实测
<!-- minutes: 20 -->
<!-- know: Send 并行扇出 / Map-Reduce, 协调开销 Coordination Overhead, reducer, 上下文隔离与污染 -->
<!-- gpu: no -->

「多派几个 Agent 并行干」听起来总是更快。这一课用 LangGraph 的 `Send` 搭一个 map-reduce 团队，处理 24 张客服工单（分类 + 找出重复工单），把 Agent 数 k 从 1 加到 8，实测**质量、成本、延迟**三条曲线，看协调开销具体出在哪。

## Send：一条边派出 k 个并发任务
把 24 张客服工单拆给 3 个分拣员同时处理、再由主管汇总，这就是典型的 **Map-Reduce 并行扇出**。听起来 3 个 Agent 并行应该快 3 倍，但实际算一笔账：每个分拣员都要重读一遍约 500 token 的分拣规则和输出格式（3 人就多烧 1000 token 固定成本），主管最后还要额外花 3 秒和 800 token 合并 3 份结果、再查跨组重复工单——结果往往只快了 1.8 倍，总 token 反倒涨了 60%。这部分多出来的重复读提示、沟通与汇总代价，就是**协调开销（Coordination Overhead）**。

条件边返回一个 `Send` 列表，LangGraph 会在下一个超步里**并发**执行这些任务，每个任务拿到的是自己那份私有输入（不是全局状态）。它们的返回值通过 reducer（这里是 `operator.add`，列表拼接）合并回状态，再进入 reduce 节点。

| 部件 | 作用 | 常见误区 |
|---|---|---|
| `Send(node, arg)` | 给某个节点派一份私有输入 | 以为 worker 能看到全局状态——看不到，除非你放进 arg |
| `Annotated[list, operator.add]` | 并发写同一字段时按顺序拼接 | 不加 reducer 直接报 `InvalidUpdateError` |
| `max_concurrency`（config） | 限制同一超步并发数 | 不限时 k=100 会同时打 100 个请求，被限流 |

```python
import operator, time
from typing import Annotated, TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
import team_lab as L

SYS = "你是客服工单分拣员。类别只能是 billing / tech / account / shipping 之一。同时找出你手里这批工单中描述同一问题的重复工单对。"

class S(TypedDict):
    k: int
    results: Annotated[list, operator.add]
    labels: dict
    dups: list

def fan_out(s: S):
    return [Send("worker", {"wid": i, "batch": b}) for i, b in enumerate(L.shard(L.TICKETS, s["k"]))]

def worker(arg: dict):
    text = "\n".join(f"{t}: {d}" for t, d, _ in arg["batch"])
    r = L.ask_json(f"工单：\n{text}\n\n输出 {{\"labels\": {{工单号: 类别}}, \"dups\": [[工单号, 工单号], ...]}}", SYS, agent=f"worker-{arg['wid']}")
    return {"results": [r]}

def reduce(s: S):
    labels, dups = {}, []
    for r in s["results"]:
        labels.update(r.get("labels", {}))
        dups += r.get("dups", [])
    return {"labels": labels, "dups": dups}

g = StateGraph(S)
g.add_node("worker", worker)
g.add_node("reduce", reduce)
g.add_conditional_edges(START, fan_out, ["worker"])
g.add_edge("worker", "reduce")
g.add_edge("reduce", END)
team = g.compile()
ss.table([[t, d, c] for t, d, c in L.TICKETS[:8]], ["工单", "描述", "标准类别"], "24 张工单（前 8 张）；其中有 5 对重复")
ss.note("注意任务混合了两种依赖：单张分类只看当前行，而找重复工单需要同时看到跨行配对——后面 k 增大时，这两项指标会走向完全相反的方向。")
```

> 思考：工单是按 `items[i::k]` 轮流切分的。重复的两张工单（比如 T01 和 T09）在 k=2、k=4、k=8 时会不会被分到同一个 worker？算一下。

## k = 1, 2, 4, 8 实测
每个 k 跑一遍完整团队，记录分类准确率、重复工单召回率、总 token、墙钟耗时。

```python
runs = {}
for k in [1, 2, 4, 8]:
    m, t0 = L.BOOK.mark(), time.time()
    out = team.invoke({"k": k, "results": []}, {"max_concurrency": 8})
    runs[k] = {**L.score_tickets(out["labels"], out["dups"]), **L.BOOK.total(m), "secs": time.time() - t0}
ss.table([[k, f"{r['acc']:.0%}", f"{r['dup_recall']:.0%}", f"{r['dup_precision']:.0%}", r["calls"], r["in"] + r["out"], f"{r['yuan']:.4f}", f"{r['secs']:.1f}"]
          for k, r in runs.items()], ["k 个 worker", "分类准确率", "重复召回", "重复精确率", "调用", "总 token", "花费(元)", "墙钟(s)"], "Agent 数 vs 质量 / 成本 / 延迟")
ss.note("横向扫「分类准确率」「重复召回」「总 token」「墙钟(s)」四列：k 从 1 增到 8，延迟下降但总 token 上升，而重复召回断崖下跌——因为被切到不同分片的重复工单互相看不见。")
```

> 思考：分类准确率和重复召回率随 k 的变化方向一样吗？为什么一个几乎不受 k 影响，另一个会掉？

## 三条曲线
```python
ks = list(runs)
ss.line({"分类准确率": [(k, runs[k]["acc"]) for k in ks], "重复工单召回": [(k, runs[k]["dup_recall"]) for k in ks]},
        "质量：可独立完成的子任务不受影响，跨分片的子任务随 k 掉", x="worker 数 k", y="比例")
base = runs[1]
ss.line({"总 token（相对 k=1）": [(k, (runs[k]["in"] + runs[k]["out"]) / (base["in"] + base["out"])) for k in ks],
         "墙钟耗时（相对 k=1）": [(k, runs[k]["secs"] / base["secs"]) for k in ks]},
        "成本涨、延迟降：每个 worker 都要重读一遍系统提示和输出格式", x="worker 数 k", y="倍数")
ss.note("盯两张图的剪刀差：上图里「重复工单召回」随 k 走低，下图里「总 token」随 k 走高；并行扇出只对无跨片依赖的子任务划算，强依赖任务盲目加人反而花更多钱得更差结果。")
```

两类子任务的差别就是**协调开销**的来源：

| 子任务 | 依赖范围 | 拆开以后 |
|---|---|---|
| 给一张工单分类 | 只依赖这一张 | 完全可并行，质量不变 |
| 找重复工单 | 依赖**所有**工单 | 跨分片的重复对没有任何一个 worker 能看到——信息被隔离掉了 |

Google 的 *Towards a Science of Scaling Agent Systems*（arXiv:2512.08296）在 180 种配置上系统测过：可并行分解的任务上，带中心协调的多 Agent 明显更好；顺序依赖强的规划类任务上，所有多 Agent 架构都比单 Agent 差；而且没有协调者、各干各的「独立」团队，错误放大比中心化团队严重得多（论文报告约 17 倍 vs 4 倍）。

> 思考：k=8 时每个 worker 只拿 3 张工单，系统提示和格式说明的 token 可能比工单本身还多。这部分固定开销在真实系统里通常有多大？有什么办法摊薄（提示：第 1 课的前缀缓存）？

## 把丢掉的信息补回来：加一个协调者
只要补一个**能看到全局**的环节，跨分片的信息就能找回来。这里在 reduce 之后加一个聚合 Agent：它不看工单全文，只看「工单号 + 一句摘要」，专门找跨批次的重复。这是 Google 论文里「中心化协调」的最小形态——代价是多一次调用和一个串行环节。

```python
def coordinator(s: S):
    brief = "\n".join(f"{t}: {d[:18]}" for t, d, _ in L.TICKETS)
    r = L.ask_json(f"已有重复对：{s['dups']}\n全部工单摘要：\n{brief}\n\n补全所有描述同一问题的重复工单对，输出 {{\"dups\": [[a, b], ...]}}",
                   "你是工单协调员，只负责跨批次查重。", agent="coordinator")
    return {"dups": r.get("dups", [])}

g2 = StateGraph(S)
g2.add_node("worker", worker); g2.add_node("reduce", reduce); g2.add_node("coordinator", coordinator)
g2.add_conditional_edges(START, fan_out, ["worker"])
g2.add_edge("worker", "reduce"); g2.add_edge("reduce", "coordinator"); g2.add_edge("coordinator", END)
m, t0 = L.BOOK.mark(), time.time()
out = g2.compile().invoke({"k": 8, "results": []}, {"max_concurrency": 8})
coord = {**L.score_tickets(out["labels"], out["dups"]), **L.BOOK.total(m), "secs": time.time() - t0}
ss.table([[name, f"{r['acc']:.0%}", f"{r['dup_recall']:.0%}", r["in"] + r["out"], f"{r['secs']:.1f}"]
          for name, r in [("k=1 单 Agent", runs[1]), ("k=8 各干各的", runs[8]), ("k=8 + 协调者", coord)]],
         ["方案", "分类准确率", "重复召回", "总 token", "墙钟(s)"], "协调者把跨分片信息找回来")
ss.note("对比「k=8 各干各的」和「k=8 + 协调者」：多花一次串行调用的延迟和少量摘要 token，就把跨分片丢失的重复召回拉了回来，这就是中心化协调的价值。")
```

**动手改一改**：把 `coordinator` 里的 `d[:18]` 改成 `d[:6]`（过度压缩摘要），或把 `invoke` 里的 `max_concurrency` 从 `8` 改成 `1` 再跑一次 → 预期：改成 `d[:6]` 会导致重复召回再次下跌；改成 `max_concurrency=1` 后墙钟耗时退化到接近串行 → 说明：协调者的摘要粒度决定信息上限，`max_concurrency` 决定真实并行度。

> 思考：协调者只看 18 个字的摘要。摘要写得太短会漏掉什么？写成全文又退化成了什么？这是「上下文隔离」和「信息完整」之间的取舍。

## 拖动看：任务耦合度决定最优团队规模
把实测现象抽象成一个简化模型：质量 = 单 Agent 质量 + 并行增益 × (1 − 1/k) − 耦合损失 × 耦合度 × (k − 1)（增益很快饱和，而每多一个 Agent 就多一组需要对齐的交接，损失线性增长）；成本 ≈ k × 固定开销 + 任务本身。拖动「耦合度」（0 = 子任务完全独立，1 = 每一步都依赖别人的结果），看最优 k 怎么移动。参数按上面的实测量级取，曲线形状才是重点。

```python
def model(c):
    pts = [(k, round(0.80 + 0.15 * (1 - 1 / k) - 0.08 * c * (k - 1), 3)) for k in range(1, 11)]
    best = max(pts, key=lambda p: p[1])
    return {"质量": pts, "成本（相对单 Agent / 10）": [(k, (1 + 0.6 * (k - 1)) / 10) for k in range(1, 11)]}, f"耦合度 {c}：质量最高在 k={best[0]}（{best[1]:.2f}）"
ss.sweep(model, [0.0, 0.05, 0.1, 0.2, 0.4, 0.8], param="任务耦合度", title="耦合度越高，最优团队越小", x="Agent 数 k", y="质量 / 成本", start=0.2)
ss.note("把滑块从 0.0 拖到 0.8：耦合度越高，质量曲线峰值越往左移——超过 0.4 时单 Agent（k=1）反而最优，盲目扩编只会线性推高成本。")
```

> 思考：minishop 的四个根因里，哪几个耦合度接近 0，哪几个会改同一个文件？按这个模型，第 11 课的 AI 软件团队应该配几个 builder？

## 对照与防坑
| 维度 | 本课 Map-Reduce 小实验 | 工业界大规模并行扇出实战 |
|---|---|---|
| 并发控制 | `max_concurrency=8` 防止同时打爆接口 | 需配合令牌桶限流 + 按错误类型指数退避（区分 429 限流与业务失败） |
| 跨分片信息 | 24 条工单靠 18 字摘要全量塞给协调者 | 上千条产物需先聚类/向量召回再交给协调者，否则 reduce 节点本身会撑爆上下文 |
| 状态合并 | `Annotated[list, operator.add]` 简单追加 | 需按工单 ID 去重并保证合并顺序确定性，避免并发返回顺序抖动影响下游 |

- **防坑 1（忘记加 reducer）**：`Send` 并发返回同名字段时若没声明 reducer，LangGraph 直接抛 `InvalidUpdateError`。
- **防坑 2（用并行去解强串行问题）**：前后步强依赖的规划/改代码任务，硬拆成 k 个独立 worker 只会放大错误率并白烧固定 prompt 开销。

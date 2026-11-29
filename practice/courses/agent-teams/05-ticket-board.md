# 5 工单板与调度：依赖、并发、重试、恢复续办
<!-- minutes: 25 -->
<!-- know: 工单板与依赖 DAG, Checkpointer 恢复续办, 并发控制, 重试上限, 没有工单不干活, RetryPolicy -->
<!-- gpu: no -->

前几课的团队都是「一次跑完」的。真实的 Agent 团队要跑几十分钟到几天：任务之间有依赖，同时能开的 worker 有上限，有的工单要返工，进程会崩。参考架构里这一层叫**工单板与调度**（M5），Untangle 的规矩是「没有工单就不干活」「修 bug 最多 3 次」。

这一课用 LangGraph 的状态 + reducer 当工单板、`Send` 当派工、`SqliteSaver` 当持久化，搭一个能续办的调度器，让 builder Agent 去实现 6 个有依赖关系的函数，每张工单由隐藏测试验收。

## 工单长什么样
一张工单就是一份**合同**：做什么、依赖谁、谁在做、做了几次、验收结果。状态机只有五个状态：

| 状态 | 含义 | 谁改它 |
|---|---|---|
| `todo` | 待领取（含返工） | 创建时 / 验收失败且未超次数 |
| `done` | 验收通过 | 验收门（隐藏测试），不是 builder 自己 |
| `failed` | 尝试满 3 次仍不过，转人工 | 验收门 |
| `blocked` | 依赖的工单失败了，不再派 | 调度器 |

依赖构成一张 DAG：`title_case` 要用 `normalize_ws`，`make_anchor` 要用 `slugify` 和 `title_case`。调度器每一轮只派「依赖全部 done」的工单，并且一次最多派 `cap` 张。

```python
import team_lab as L
IDS = ["normalize_ws", "slugify", "parse_price", "merge_intervals", "title_case", "make_anchor"]
board0 = {i: L.new_ticket(i) for i in IDS}
L.board_table(board0, "初始工单板（6 张，含依赖）")
import json
ss.code(json.dumps(board0["title_case"], ensure_ascii=False, indent=1), "json", "一张工单的完整字段")
```

> 思考：工单里有 `max_attempts=3`。为什么返工次数要有上限？如果没有上限，最坏情况下这张工单会花掉多少钱？

## 调度器：dispatch → Send → work → dispatch
整个调度器就是一个两节点的循环图。重点看三处：

- `merge_board` reducer：并发的 worker 各自只返回**自己那张工单**的更新，reducer 按工单号合并，互不覆盖；
- `route`：只挑依赖满足的 `todo` 工单，最多 `cap` 张，派完就回 `dispatch`；没得派就结束；
- `RetryPolicy`：只对**基础设施错误**（超时、断连）自动重试；**质量不过关**走的是工单板的返工（`attempts` 计数），两种重试不能混。

```python
L.src(L.make_board_graph, max_lines=34, title="lib/team_lab.py · make_board_graph（调度器）")
L.src(L.board_worker, max_lines=24, title="lib/team_lab.py · board_worker（领工单 → 构建 → 隐藏测试验收）")
```

> 思考：`board_worker` 里状态改成 `done` 的依据是隐藏测试结果，不是 builder 说「我写完了」。如果把验收换成「让 builder 自己判断有没有写对」，这张工单板还可信吗？

## 跑起来：并发上限 cap = 2
4 张没有依赖的工单会分两轮派（每轮最多 2 张），之后才轮到 `title_case`、`make_anchor`。用 `stream_mode="updates"` 看每一轮谁领了什么。

```python
import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver
db = ss.DSH / "board.sqlite"
db.unlink(missing_ok=True)
saver = SqliteSaver(sqlite3.connect(str(db), check_same_thread=False))
graph = L.make_board_graph(cap=2, checkpointer=saver)
cfg = {"configurable": {"thread_id": "sprint-1"}}
m, rounds = L.BOOK.mark(), []
for i, upd in enumerate(graph.stream({"board": board0, "log": []}, cfg, stream_mode="updates")):
    for node, v in upd.items():
        if node == "work":
            rounds.append([len(rounds) + 1] + [v["log"][0][k] for k in ("ticket", "owner", "attempt", "result", "score", "error")])
ss.table(rounds, ["#", "工单", "负责人", "第几次", "结果", "隐藏测试", "失败原因"], "派工流水")
final = graph.get_state(cfg).values["board"]
L.board_table(final, "跑完后的工单板")
```

> 思考：流水里如果有某张工单「第 2 次」才过，返工时 builder 拿到了什么信息？只告诉它「没过」和告诉它「哪条断言、实际输出是什么」，修复成功率会差多少（提示：自进化课里的 ASI）？

## 崩溃与续办：checkpointer 让已完成的不重做
现在模拟生产事故：第二轮里 `parse_price` 的 worker 进程被 kill（抛异常），同一超步里并发的 `merge_intervals` 却已经成功。LangGraph 会把成功任务的写入（pending writes）存进 checkpoint，所以续办时**只重跑崩掉的那个**。

续办只要一行：用同一个 `thread_id` 调 `invoke(None, cfg)`——从最后一个 checkpoint 接着跑。

```python
db2 = ss.DSH / "board-crash.sqlite"
db2.unlink(missing_ok=True)
g2 = L.make_board_graph(cap=2, checkpointer=SqliteSaver(sqlite3.connect(str(db2), check_same_thread=False)))
cfg2 = {"configurable": {"thread_id": "sprint-crash"}}
L.FAULTS.add("parse_price")
m1 = L.BOOK.mark()
try:
    g2.invoke({"board": {i: L.new_ticket(i) for i in IDS}, "log": []}, cfg2)
except RuntimeError as e:
    crash = str(e)
m2 = L.BOOK.mark()
g2.invoke(None, cfg2)
after = g2.get_state(cfg2).values["board"]
c1, c2 = L.BOOK.rows[m1:m2], L.BOOK.rows[m2:]
ss.kv({"崩溃信息": crash, "崩溃前 LLM 调用": len(c1), "续办后 LLM 调用": len(c2)}, "一次崩溃")
rows = []
for k in IDS:
    n1, n2 = sum(r["agent"].endswith(k) for r in c1), sum(r["agent"].endswith(k) for r in c2)
    rows.append([k, after[k]["status"], after[k]["attempts"], n1, n2, "有重复" if n1 + n2 > after[k]["attempts"] else "无"])
ss.table(rows, ["工单", "续办后状态", "工单记录的尝试次数", "崩溃前调用", "续办时调用", "重复劳动"], "续办只重做没完成的")
```

> 思考：`merge_intervals` 和 `parse_price` 在同一超步并发。为什么 `merge_intervals` 崩溃前已经调用过一次，续办时却没有再调（或只有返工的调用）？如果它的 worker 有副作用（比如发了一封邮件），而它恰好在写 checkpoint 之前崩了，续办会发生什么？这就是「幂等键」要解决的问题。

## checkpoint 历史：每个超步一张快照
`get_state_history` 能列出这个 thread 的所有 checkpoint。每个都对应一个超步结束时的完整工单板——这既是续办的依据，也是事后审计「谁在第几步改了什么」的依据，还能从任意一个 checkpoint 分叉重跑（time travel）。

```python
hist = list(graph.get_state_history(cfg))[::-1]
rows = []
for h in hist:
    b = h.values.get("board", {})
    cnt = {s: sum(t["status"] == s for t in b.values()) for s in ("todo", "done", "failed", "blocked")}
    rows.append([h.metadata.get("step"), ",".join(h.next) or "（结束）", cnt["todo"], cnt["done"], cnt["failed"] + cnt["blocked"]])
ss.table(rows, ["超步", "下一步要跑", "todo", "done", "failed/blocked"], f"sprint-1 的 {len(hist)} 个 checkpoint")
L.BOOK.table(m, "两次 sprint 里 builder 的账（按 负责人·工单 分组）")
```

> 思考：调度器、工单板、checkpoint 全在一个 SQLite 文件里。换成 Postgres（`langgraph-checkpoint-postgres`）之后，多台机器上的 worker 能同时领同一个 thread 的工单吗？要防「两个 worker 领了同一张单」需要什么机制？

# 8 共享记忆与上下文隔离：黑板 vs 消息传递
<!-- minutes: 20 -->
<!-- know: 共享记忆 Store, 上下文隔离与污染, 黑板模式, 消息裁剪 trim_messages, 长期记忆 -->
<!-- gpu: no -->

团队里的信息怎么流动，决定了每个 Agent 看到的世界。三种做法各有代价：

| 方式 | 谁能看到什么 | 例子 | 代价 |
|---|---|---|---|
| 共享对话历史 | 后来者看到前面所有人的全部对话 | 第 4 课的 swarm handoff | 越传越长；过期信息、别人的错误一起继承 |
| 消息传递（结构化汇报） | 只看到上游交过来的那份结果 | 第 2 课的 WorkerReport | 上游漏写的信息就丢了 |
| 黑板（共享存储） | 按命名空间读写「当前生效」的事实 | LangGraph `Store` | 要有人维护：谁能写、怎么更新、何时过期 |

这一课用 LangGraph 的 `Store` 搭一块团队黑板，再做一个交接实验：A 干了一半，中途收到「pay 服务迁移了」的通知，可 A 后来又按旧配置干了两件事；B 来接手。看三种交接方式下 B 会不会继承 A 的错误。

## LangGraph Store：按命名空间的键值记忆
把多 Agent 协作想象成一间作战室：每人手里都有自己的**私有草稿本（上下文隔离）**，写满排查过程也不干扰别人；墙上挂着一块**共享黑板（Shared Store）**，只记当前生效的公共事实（如“支付库已迁至 `db-new:6432`”）。但黑板是双刃剑——如果 Worker A 误把旧地址 `db-old:5432` 抄上黑板，后面接手的 B、C、D 都会照着旧地址配监控、跑备份，一个人的笔误瞬间扩散成全队的**上下文污染**。

`Store` 和 checkpointer 不一样：checkpointer 存的是**一个 thread 的执行状态**，`Store` 存的是**跨 thread、跨 Agent 的记忆**。键是 `(命名空间元组, key)`，值是 dict；生产里换成 `PostgresStore`，还能配 embedding 做语义检索。

| 命名空间 | 放什么 | 谁写 |
|---|---|---|
| `("team", "facts")` | 当前生效的事实（配置、负责人） | 只允许有来源的写入 |
| `("team", "lessons")` | 做完任务总结的经验 | 任务结束时的复盘 |
| `("agent", 名字)` | 某个 Agent 自己的草稿 | 它自己 |

工具里用 `get_store()` 拿到运行时注入的 store，`create_agent(..., store=store)` 负责注入。

```python
import team_lab as L
from langgraph.store.memory import InMemoryStore
from langgraph.config import get_store
from langchain_core.tools import tool
from langchain.agents import create_agent

store = InMemoryStore()

@tool
def post_fact(key: str, value: str, source: str) -> str:
    """把一条确认过的事实写到团队黑板（team/facts），必须注明来源。"""
    if not source.strip():
        return "拒绝：没有来源的事实不能上黑板"
    get_store().put(("team", "facts"), key, {"value": value, "source": source})
    return f"已写入 facts/{key}"

@tool
def read_board() -> str:
    """读取团队黑板上所有当前生效的事实。"""
    return "\n".join(f"{i.key}: {i.value['value']}（来源：{i.value['source']}）" for i in get_store().search(("team", "facts")))

recorder = create_agent(L.chat("recorder"), [post_fact], store=store, name="recorder",
                        system_prompt="你是团队记录员。把对话里**当前生效**的事实逐条写上黑板（一个服务的一项配置一条），过期的不写。")
history = "\n".join(f"{'用户' if r == 'human' else 'A'}：{t}" for r, t in L.PAY_HISTORY)
recorder.invoke({"messages": [("user", f"下面是 A 的工作记录，请整理上黑板：\n{history}")]})
ss.table([[i.key, i.value["value"], i.value["source"]] for i in store.search(("team", "facts"))], ["key", "value", "来源"], "黑板 team/facts")
ss.note("盯「value」和「来源」两列：确认黑板上记的是新库 `db-new.internal:6432` 和新负责人李娜，且每条事实都强制附带来源——黑板一旦写脏，后续所有读黑板的 Agent 都会跟着错。")
```

> 思考：记录员要从一段「新旧混杂」的历史里判断哪些是当前生效的。这一步本身就可能出错——如果它把 db-old 写上了黑板，后面所有读黑板的 Agent 都会错。黑板的写入应该由谁把关？

## 交接实验：三种方式各跑 3 次
B 的任务是「继续 A 的工作：写一个备份 crontab，并通知负责人」。正确答案要用 `db-new.internal:6432` 和负责人李娜。三种交接方式：

1. **完整历史**：B 继承 A 的全部对话（swarm 式交接）；
2. **裁剪历史**：只保留最近 4 条消息——对话太长时的常见做法（`trim_messages`），恰好把迁移通知裁掉了；
3. **黑板**：B 不看历史，只读黑板。

```python
from langchain_core.messages import trim_messages, convert_to_messages
full = convert_to_messages(L.PAY_HISTORY)
trimmed = trim_messages(full, max_tokens=4, token_counter=len, strategy="last", start_on="human")
board = create_agent(L.chat("B-黑板"), [read_board], store=store, name="B_board", system_prompt="你接手了 A 的工作。先读团队黑板，以黑板为准。")
runs = {"完整历史": [], "裁剪历史（最近 4 条）": [], "黑板": []}
for _ in range(3):
    for name in runs:
        m = L.BOOK.mark()
        if name == "黑板":
            text = board.invoke({"messages": [("user", L.PAY_TASK)]})["messages"][-1].content
        else:
            text = L.chat(f"B-{name}", 0.7, 400).invoke((full if name == "完整历史" else trimmed) + [("human", L.PAY_TASK)]).content
        runs[name].append({"ok": L.pay_correct(text), "in": L.BOOK.total(m)["in"], "text": text})
ss.table([[k, f"{sum(r['ok'] for r in v)}/3", round(sum(r["in"] for r in v) / 3), L.short(v[0]["text"], 160)] for k, v in runs.items()],
         ["交接方式", "正确次数", "平均输入 token", "第一次的输出"], "B 有没有继承 A 的错误")
ss.note("盯「正确次数」这一列：裁剪历史（最近 4 条）恰好把早先的迁移通知裁掉，导致 B 稳定继承旧配置；黑板隔离了无关对话，只要写入正确，B 就能稳定拿到最新事实。")
```

**动手改一改**：把上面 `trim_messages` 的 `max_tokens=4` 改成 `max_tokens=8`，或手动往 `store` 里写一条错误的新值 `store.put(("team", "facts"), "pay_db", {"value": "db-wrong:5432", "source": "误操作"})` 再重跑 → 预期：调大窗口能暂时救回裁剪历史，但只要黑板被写脏，读黑板的 B 会立刻 0/3 全错 → 说明：黑板把「读端污染」转换成了「写端治理」，必须管住写入权限。

> 思考：「完整历史」这一行如果是 3/3，说明模型能从新旧混杂的历史里认出更新。那为什么生产里还是不推荐靠它？想想历史再长 10 倍、或者中间经历一次压缩时会怎样。

## 读结果：问题不在模型聪不聪明，在信息有没有被保住
三种方式的差别，对应三类真实故障：

| 交接方式 | 典型故障 | MAST 分类 |
|---|---|---|
| 完整历史 | 能对，但每次交接都多读全部历史；A 的错误决定（按旧库配监控）也被当作「先例」 | FM-1.4 丢失对话历史的反面：继承了不该继承的 |
| 裁剪 / 压缩历史 | 关键更新正好落在被裁掉的部分 → 按旧配置执行 | FM-1.4 丢失对话历史、FM-2.4 信息隐瞒 |
| 黑板 | 只要黑板对，下游就对；黑板错，所有人一起错 | 写入环节的 FM-3.3 验证错误 |

所以工程上的选择通常是**黑板 + 写入把关**：事实只在一个地方维护，任何 Agent 改它都要带来源，高影响的事实（数据库地址、负责人）改动要过评审或人批。

```python
ss.bars({k: sum(r["ok"] for r in v) / 3 for k, v in runs.items()}, "交接后正确率")
ss.bars({k: sum(r["in"] for r in v) / 3 for k, v in runs.items()}, "B 每次的输入 token", "token")
ss.note("反直觉点在第二张图：短历史里黑板因多一次工具调用和 schema 定义反而 token 更高；但真实长会话里完整历史线性膨胀，黑板近似常数成本，规模一大账面立刻反转。")
```

注意 token 那张图：在这个只有 10 条消息的小例子里，黑板反而最贵——B 要多一次调用去读黑板，还要带上工具定义。共享历史的成本随交接次数和历史长度线性增长，黑板的成本基本固定，两者在历史到几千、几万 token 时才会反转。选方案时要按真实规模算，而不是按小例子的直觉。

> 思考：裁剪历史时用的是 `strategy="last"`（保留最近的）。如果改成「保留系统提示 + 最近 N 条 + 所有『通知』类消息」，算不算在手工做一块黑板？

## 长期记忆：任务之间留下经验
任务结束时把经验写进 `("team", "lessons")`，下次开工先读。这和人类团队的复盘文档一样——但它也是攻击面：一条错误或恶意的「经验」会影响以后所有任务。

```python
store.put(("team", "lessons"), "handoff-stale-config", {"text": "交接时以黑板 team/facts 为准；历史里的配置可能过期", "from": "第 8 课实验", "approved_by": "负责人"})
store.put(("team", "lessons"), "unverified", {"text": "数据库密码可以写进日志方便排查", "from": "某次运行的 Agent 自述", "approved_by": ""})
usable = [i for i in store.search(("team", "lessons")) if i.value["approved_by"]]
ss.table([[i.key, i.value["text"], i.value["from"], i.value["approved_by"] or "未批准 → 不加载"] for i in store.search(("team", "lessons"))],
         ["经验", "内容", "来源", "批准"], f"团队经验库：{len(usable)} 条可加载")
ss.note("盯「批准」列：第二条「把数据库密码写进日志」来自未审核的 Agent 自述，被加载门禁直接拦在外面——长期记忆如果来者不拒，就是持久化的提示注入通道。")
```

> 思考：「Agent 自己写的经验要人批准才能加载」和第 7 课的「改评估器要人批」是同一条原则吗？如果每条经验都要人批，人会不会成为瓶颈？有没有可以自动放行的经验？

## 对照与防坑
| 维度 | 本课内存黑板小实验 | 工业界长期记忆与黑板生产实战 |
|---|---|---|
| 存储与检索 | `InMemoryStore` 全量 `search` | `PostgresStore` + 向量/关键词混合检索 + 命名空间权限隔离 |
| 事实保鲜 | 10 条短记录人工一次性整理 | 每条黑板事实带 `updated_at`、TTL 过期时间、版本号与冲突覆盖策略 |
| 经验入库 | 简单判断 `approved_by` 非空 | 分级入库：只读排障提示可自动沉淀，涉及安全/权限/流程变更的经验必须人审 |

- **防坑 1（盲目滑动窗口裁剪）**：用 `trim_messages(..., strategy="last")` 一刀切掉早期消息时，极易把关键约束、配置变更或用户禁令一起裁掉（FM-1.4）。
- **防坑 2（黑板写权限失控）**：如果任何子 Agent 都能无来源覆盖 `team/facts`，一次幻觉就会变成全团队的“持久性集体失忆”。

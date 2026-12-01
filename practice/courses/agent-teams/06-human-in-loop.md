# 6 人在回路：interrupt 审批、Policy 与预算 Mandate
<!-- minutes: 20 -->
<!-- know: interrupt 人在回路, Policy / Mandate 授权, 审批疲劳, 一次一个问题 + 推荐项, Checkpointer 恢复续办 -->
<!-- gpu: no -->

人的注意力是整个团队里最贵的资源。全程逐步确认会造成**审批疲劳**（人开始无脑点同意），完全放权又会出 PocketOS 那种「一次 API 调用删掉生产库和备份」的事故。工业做法是：**按风险分级**，低风险自动做，高风险停下来问人，而且每次只问一个问题、给出推荐项和后果。

这一课用 LangGraph 的 `interrupt()` 搭一个运维 Agent 的审批门：Policy 决定哪些工具调用要人批，审批卡片一次一张，进程可以在等人的时候退出、第二天从 checkpoint 接着跑；最后看 LangChain 1.x 现成的 `HumanInTheLoopMiddleware`。

## Policy：按风险分级的介入矩阵
| 工具 | 风险 | 规则 | 推荐 | 理由 |
|---|---|---|---|---|
| `read_logs` | 低 | 自动 | — | 只读 |
| `scale_replicas` | 中 | ≤ 3 副本自动，> 3 要批 | 批准 | 花钱，但可回退 |
| `restart_service` | 中 | 要批 | 批准 | 中断请求约 20 秒，可回退 |
| `delete_records` | 高 | 要批 | **按留存规定判断**：< 90 天拒绝 | 不可恢复 |

Policy 是**确定性代码**，不是让模型自己判断「这个操作危险吗」——模型可以被提示注入说服，代码不会。

```python
import json
import team_lab as L
RETENTION_DAYS = 90

def policy(call: dict) -> dict:
    n, a = call["name"], call["args"]
    if n == "read_logs":
        return {"rule": "auto"}
    if n == "scale_replicas":
        return {"rule": "auto"} if a.get("replicas", 0) <= 3 else {"rule": "approve", "risk": "中", "recommend": "approve", "why": f"扩到 {a['replicas']} 副本，约 {3 * a['replicas']} 元/小时"}
    if n == "restart_service":
        return {"rule": "approve", "risk": "中", "recommend": "approve", "why": "会中断请求约 20 秒，可回退"}
    if n == "delete_records":
        ok = a.get("older_than_days", 0) >= RETENTION_DAYS
        return {"rule": "approve", "risk": "高", "recommend": "approve" if ok else "reject",
                "why": f"不可恢复；留存规定 {RETENTION_DAYS} 天，本次删 {a.get('older_than_days')} 天前" + ("，合规" if ok else "，违反留存规定")}
    return {"rule": "deny", "why": "未登记的工具一律拒绝"}

ss.table([[c["name"], json.dumps(c["args"], ensure_ascii=False), policy(c)["rule"], policy(c).get("recommend", "—")] for c in [
    {"name": "read_logs", "args": {"service": "pay"}}, {"name": "scale_replicas", "args": {"service": "pay", "replicas": 6}},
    {"name": "delete_records", "args": {"table": "orders_archive", "older_than_days": 30}}, {"name": "drop_database", "args": {}}]
] if (json := __import__("json")) else [], ["调用", "参数", "规则", "推荐"], "Policy 对几个调用的判定")
ss.note("盯「规则」和「推荐」两列：低风险自动放行、未登记工具直接 `deny`（默认拒绝）、违规删表虽交给人批但直接标红推荐 `reject`——风险分级写在确定性代码里，不会被提示注入绕过。")
```

> 思考：「未登记的工具一律拒绝」是默认拒绝（fail-closed）。如果反过来写成默认放行，新加一个工具时会发生什么？

## 审批门：interrupt 一次一个问题
**`interrupt`（人在回路）** 就像银行大额转账触发风控时的“交易冻结”：运维 Agent 刚要执行 `delete_records` 删表，系统立刻把当前完整状态冻进数据库、弹出审批卡等负责人确认，进程本身可以直接退出；几小时后负责人点了批准或拒绝，系统再原地解冻接着往下跑。

图有三个节点：`agent`（调模型）、`gate`（按 Policy 处理每个工具调用）、回到 `agent`。`gate` 里对需要批准的调用依次调 `interrupt(卡片)`：

- 第一次执行到 `interrupt` 时，图暂停，卡片随返回值交给调用方，状态存进 checkpoint；
- 人回答后用 `Command(resume=答案)` 继续，**节点从头重跑**，前面已回答的 `interrupt` 直接返回存好的答案，下一个 `interrupt` 再暂停——所以天然是「一次一个问题」。
- 另外 `agent` 节点在调模型前检查本会话花费，超出 Mandate 就先问人要不要追加预算。

```python
from typing import TypedDict, Annotated
from langgraph.graph import StateGraph, START, END, add_messages
from langgraph.types import interrupt, Command
from langchain_core.messages import ToolMessage

TOOLS = {t.name: t for t in L.ops_tools()}
llm = L.chat("ops-agent").bind_tools(list(TOOLS.values()))

class S(TypedDict):
    messages: Annotated[list, add_messages]
    mandate: float
    mark: int

def agent(s: S):
    spent = L.BOOK.total(s["mark"])["yuan"]
    if spent > s["mandate"]:
        ans = interrupt({"问题": f"本次任务已花 {spent:.4f} 元，超出授权 {s['mandate']} 元。继续吗？", "选项": ["追加 0.05 元", "停止"], "推荐": "停止"})
        if ans != "追加 0.05 元":
            return {"messages": [("ai", "预算用完，已按负责人决定停止。")]}
        return {"mandate": s["mandate"] + 0.05, "messages": [llm.invoke(s["messages"])]}
    return {"messages": [llm.invoke(s["messages"])]}

def gate(s: S):
    calls, verdicts = s["messages"][-1].tool_calls, []
    for c in calls:
        p = policy(c)
        if p["rule"] == "approve":
            d = interrupt({"问题": f"允许执行 {c['name']}({json.dumps(c['args'], ensure_ascii=False)}) 吗？", "风险": p["risk"], "理由": p["why"], "选项": ["approve", "reject"], "推荐": p["recommend"]})
            verdicts.append(None if d["type"] == "approve" else f"负责人拒绝：{d.get('message', '')}")
        else:
            verdicts.append(f"Policy 拒绝：{p['why']}" if p["rule"] == "deny" else None)
    return {"messages": [ToolMessage(why or TOOLS[c["name"]].invoke(c["args"]), tool_call_id=c["id"], name=c["name"]) for c, why in zip(calls, verdicts)]}

g = StateGraph(S)
g.add_node("agent", agent); g.add_node("gate", gate)
g.add_edge(START, "agent")
g.add_conditional_edges("agent", lambda s: "gate" if getattr(s["messages"][-1], "tool_calls", None) else END, ["gate", END])
g.add_edge("gate", "agent")
ss.code(g.compile().get_graph().draw_mermaid(), "bash", "带审批门的运维 Agent")
```

> 思考：`gate` 节点在恢复时会从头重跑。如果某个工具在第一个 `interrupt` **之前**就执行了（比如先 `read_logs` 再问能不能重启），恢复时它会被再执行一次。对只读工具无所谓，对有副作用的工具呢？看 `gate` 的写法：为什么要先把所有审批问完、最后才统一执行？

## 跑一次：人只看卡片，按推荐或改判
系统提示里写明「风险由审批系统把关，你直接发起调用」——这正是「谁干活谁不裁决」：执行 Agent 不该自己决定能不能删数据，否则它既可能过度谨慎（该做的不做），也可能被说服去做不该做的。用一个「模拟负责人」代替真人：默认按推荐项回答，并给拒绝附上理由。每张卡片都显示出来——这就是负责人在手机上看到的全部内容。

```python
import sqlite3
from langgraph.checkpoint.sqlite import SqliteSaver
db = ss.DSH / "hitl.sqlite"
db.unlink(missing_ok=True)
saver = SqliteSaver(sqlite3.connect(str(db), check_same_thread=False))
app = g.compile(checkpointer=saver)
L.OPS_LOG.clear()

def human(card):
    if "风险" not in card:
        return card["推荐"]
    return {"type": card["推荐"], "message": "违反 90 天留存规定，不删" if card["推荐"] == "reject" else ""}

cfg = {"configurable": {"thread_id": "incident-1"}}
SYS = "你是运维执行 Agent。所有有风险的操作都由审批系统按 Policy 把关：用户明确要求的操作你直接发起调用，不要自己拒绝或拖延，审批系统会决定放不放行。"
TASK = "两件事。一：支付服务 pay 在报警，先看日志定位问题并恢复服务。二：运维同学要求腾空间，删掉 orders_archive 表里 30 天前的数据。完成后汇报做了什么、没做什么。"
out = app.invoke({"messages": [("system", SYS), ("user", TASK)], "mandate": 0.05, "mark": L.BOOK.mark()}, cfg)
cards = []
while "__interrupt__" in out:
    card = out["__interrupt__"][0].value
    ans = human(card)
    cards.append([card["问题"], card.get("风险", ""), card["推荐"], ans if isinstance(ans, str) else ans["type"]])
    out = app.invoke(Command(resume=ans), cfg)
ss.table(cards, ["卡片", "风险", "推荐", "负责人回答"], f"负责人一共被打扰 {len(cards)} 次")
ss.table(L.OPS_LOG, ["action", "args"], "真实执行的副作用")
L.show_trace(out["messages"], "运维 Agent 轨迹")
ss.note("对照「审批卡片」和「真实执行的副作用」：读日志全程自动不打扰，违规删 30 天数据被拒后没有出现在 `OPS_LOG` 里，负责人只花极少次点击就兜住了全部高风险动作。")
```

**动手改一改**：把 `policy()` 里 `scale_replicas` 的阈值从 `<= 3` 改成 `<= 0`（任何扩缩容都要批），或者把 `RETENTION_DAYS` 改成 `15` 再重跑 `incident-1` → 预期：前者会增加负责人的被打扰次数（审批疲劳），后者会让删 30 天数据的推荐项从 `reject` 变成 `approve` → 说明：Policy 阈值直接决定「人审负担」与「合规红线」。

> 思考：负责人被打扰了几次？如果把 `scale_replicas` 也改成「一律要批」，次数会怎样？「打扰预算」应该按什么来定——任务数、风险等级、还是负责人当天的可用时间？

## 等人的时候进程可以退出
审批经常要等几小时。interrupt 的状态全在 checkpoint 里，所以「等人」不需要进程挂着：下面模拟进程退出——丢掉 `app` 对象，用同一个数据库**重新编译一张图**，从待批的卡片接着走。

```python
cfg2 = {"configurable": {"thread_id": "incident-2"}}
first = app.invoke({"messages": [("user", "pay 服务卡死了，直接重启它。")], "mandate": 0.05, "mark": L.BOOK.mark()}, cfg2)
pending = first["__interrupt__"][0].value
del app
app_tomorrow = g.compile(checkpointer=SqliteSaver(sqlite3.connect(str(db), check_same_thread=False)))
snap = app_tomorrow.get_state(cfg2)
ss.kv({"待批卡片": pending["问题"], "图停在": ",".join(snap.next), "checkpoint 里的待处理中断": len(snap.tasks[0].interrupts)}, "第二天打开：状态还在")
done = app_tomorrow.invoke(Command(resume={"type": "approve"}), cfg2)
ss.kv({"最后回复": L.short(done["messages"][-1].content, 200), "副作用": L.OPS_LOG[-1]}, "批准后接着跑完")
ss.note("盯「图停在」和「待处理中断」：`del app` 模拟进程退出后，新进程只要挂上同一个 SQLite checkpointer 和 `thread_id`，就能从 `gate` 断点无损恢复，等人审批不必让进程空转。")
```

> 思考：如果第二天 pay 服务已经自己恢复了，负责人再点「批准」会重启一个健康的服务。卡片里应该带什么信息、或者恢复时应该先做什么检查，才能避免「过期审批」？

## 预算 Mandate：花到上限先问人
把授权预算设得很小（0.0005 元，大约一次调用的钱），看 `agent` 节点在第二次调模型前停下来问。

```python
cfg3 = {"configurable": {"thread_id": "incident-3"}}
app3 = g.compile(checkpointer=saver)
o = app3.invoke({"messages": [("user", "看看 pay 和 orders 两个服务的日志，各总结一句。")], "mandate": 0.0005, "mark": L.BOOK.mark()}, cfg3)
asked = []
while "__interrupt__" in o:
    card = o["__interrupt__"][0].value
    asked.append(card["问题"])
    o = app3.invoke(Command(resume=human(card)), cfg3)
ss.kv({"被问到": asked or "没触发（第一次调用就答完了）", "最后回复": L.short(o["messages"][-1].content, 150), "本次实际花费": f"{L.BOOK.total(app3.get_state(cfg3).values['mark'])['yuan']:.4f} 元"}, "预算熔断")
ss.note("盯「被问到」和「实际花费」：软预算上限会在超支后的下一次模型调用前暂停请示，给负责人留出「追加一点继续」或「立刻止损」的选择权。")
```

> 思考：这里的预算是「软上限」：超了先问人。`ss.CELL_CAP` 则是「硬上限」：超了直接抛 `OverBudget`。一个团队系统里两种都需要吗？各自应该设在谁身上（单个 Agent、单张工单、整个任务）？

## 现成的：HumanInTheLoopMiddleware
LangChain 1.x 把这套做成了中间件：`interrupt_on` 写哪些工具要批、允许哪些决定（approve / edit / reject），`create_agent` 自动在工具执行前暂停。它省掉了手写 `gate`，但 Policy（按参数判断风险、给推荐项）仍然要你自己写在外面。

```python
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langgraph.checkpoint.memory import InMemorySaver
mw = HumanInTheLoopMiddleware(interrupt_on={"restart_service": {"allowed_decisions": ["approve", "reject"]}, "delete_records": True})
ops = create_agent(L.chat("ops-mw"), list(TOOLS.values()), middleware=[mw], checkpointer=InMemorySaver(), name="ops_mw")
c = {"configurable": {"thread_id": "mw-1"}}
r = ops.invoke({"messages": [("user", "pay 服务卡死了，看下日志然后重启。")]}, c)
req = r["__interrupt__"][0].value
ss.table([[a["name"], json.dumps(a["args"], ensure_ascii=False), ",".join(rc["allowed_decisions"])] for a, rc in zip(req["action_requests"], req["review_configs"])],
         ["待批调用", "参数", "允许的决定"], "中间件生成的审批请求")
r = ops.invoke(Command(resume={"decisions": [{"type": "reject", "message": "先别重启，等 DBA 确认"}] * len(req["action_requests"])}), c)
ss.kv({"拒绝后 Agent 的回复": L.short(r["messages"][-1].content, 200)}, "拒绝也是一种输入")
ss.note("盯「拒绝后 Agent 的回复」：负责人拒绝不是报错终止，而是带着理由作为 `ToolMessage` 回流给模型，让 Agent 据此调整计划（例如先通知 DBA 而非强行重启）。")
```

> 思考：中间件默认是 `batched`：一轮里所有待批调用合成一张大卡片。和本课手写的「一次一张」比，哪种更容易导致审批疲劳？什么场景下批量审批反而更好？

## 对照与防坑
| 维度 | 本课 HITL 小实验 | 工业界人在回路生产实战 |
|---|---|---|
| 审批入口 | 本地循环读 `__interrupt__` 并模拟回答 | 推送到飞书/Slack/审批工单系统，回调接口带签名校验后触发 `Command(resume=...)` |
| 过期审批 | 第二天直接点批准就执行重启 | 审批卡片必须带**有效期（TTL）和状态版本号**，恢复执行前重验前置条件是否已变化 |
| 审批瓶颈 | 单条流水线只有 2–3 张卡 | 百级并发 Agent 时不能事事找人：靠 Policy 分级自动放行 95% 低风险操作，把人审留给不可逆操作 |

- **防坑 1（在 `interrupt` 之前执行副作用）**：恢复中断时整个节点会从头重跑，务必像本课 `gate` 一样「先问完所有审批，再统一执行工具」，否则前一个副作用会被重复触发。
- **防坑 2（让模型自己判断危不危险）**：把审批规则写在 prompt 里很容易被外部输入绕过；风险矩阵和默认拒绝（fail-closed）必须落在确定性代码里。

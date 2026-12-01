# 11 观测：轨迹、会话库与反馈
<!-- minutes: 30 -->
<!-- know: Agent 可观测性, trace, 会话日志, 用户反馈 -->

要改进 harness，先得能回答「它刚才为什么这样做」。dsh 的观测层给了三类原始材料：
- **会话日志**：每个事件都持久化（sdk 下是 zstd 压缩的 JSONL），`session-query` 在它上面提供精确读取和 SQLite FTS5 全文检索；
- **反馈**：`message-feedback` 把好评 / 差评 / 分类 / 备注写进会话日志，**绝不进入模型历史**；
- **遥测**：OpenTelemetry 指标和 span（`session-telemetry-otel`）。

这一课把前面所有课留下的会话当成数据集，做一次「事后分析」。这也是第二部分的起点：信号从这里来。

## 读出所有会话
在做任何优化之前，先分清观测层三类信号的职责边界——它们分别服务于「回放」「标注」和「告警」：

| 观测信号 | 存储形态 | 是否进模型上下文 | 核心用途 |
|---|---|---|---|
| 会话日志（`session.v4.jsonl*`） | 追加写事件流（sdk 用多帧 zstd） | 是（作为会话状态源） | 完整还原工具调用、token、压缩与失败现场 |
| 用户反馈（`message-feedback`） | 作为独立事件写入日志 | **绝不进入** | 收集真实好/差评，供离线归因与进化循环消费 |
| 遥测（`session-telemetry-otel`） | OpenTelemetry metrics / spans | 否 | 线上监控延迟、错误率、花费分位数与告警 |

```python
import harness_lab as lab, json, time
S = lab.sessions()
rows = [[s["home"], s["id"], len(s["events"]), sum(e.get("type") == "tool/call" for e in s["events"])] for s in S]
ss.kv({"会话数": len(S), "事件总数": sum(r[2] for r in rows), "工具调用总数": sum(r[3] for r in rows)}, "练习目录里的全部会话")
ss.table(sorted(rows, key=lambda r: -r[2])[:15], ["home", "会话", "事件数", "工具调用"], "事件最多的 15 个会话")
ss.note("看事件数最多的前几条会话：长尾高事件数会话往往藏着死循环、反复报错重试或大上下文压缩，是做归因时的优先抽样目标。")
```

> 思考：为什么 dsh 把「全量事件日志（jsonl/zstd）」作为唯一事实源，而把 SQLite FTS5 查询库做成可重建的派生索引？如果直接把数据库当主存储，会带来什么并发与迁移风险？

## 每类工具的调用次数、失败率、耗时
`tool/call` 和 `tool/result` 用 `callId` 配对；两者的时间戳差就是工具耗时（含沙箱和审批等待）。

```python
from collections import defaultdict
stat = defaultdict(lambda: {"n": 0, "err": 0, "ms": []})
for s in S:
    t0 = {}
    for e in s["events"]:
        d = e.get("data") or {}
        if e.get("type") == "tool/call":
            t0[d.get("callId")] = (d.get("name"), e.get("time"))
        elif e.get("type") == "tool/result":
            cid = (d.get("message") or {}).get("toolCallId")
            if cid in t0:
                name, t = t0.pop(cid)
                st = stat[name]; st["n"] += 1; st["err"] += bool((d.get("message") or {}).get("isError"))
                if t and e.get("time"): st["ms"].append(e["time"] - t)
rows = [[k, v["n"], v["err"], f"{v['err'] / v['n']:.0%}", round(sorted(v["ms"])[len(v["ms"]) // 2]) if v["ms"] else "-"] for k, v in stat.items()]
ss.table(sorted(rows, key=lambda r: -r[1]), ["工具", "调用", "出错", "出错率", "耗时中位数（毫秒）"], "工具使用画像")
ss.note("同时盯「调用」「出错率」和「耗时中位数」：高频且高出错率的工具说明 Schema/文档不清楚或环境缺依赖；高耗时工具则是端到端响应慢的瓶颈。")
```

> 思考：出错率最高的工具，错误是模型用错了（参数不对、路径不存在）、环境不对（没有 pytest），还是被拦了（沙箱、钩子、审批）？这三种该改的分别是哪一层？第 13 课会让一个诊断 agent 来做这个分类。

## 反馈存在哪、为什么不进模型
在一个会话里用 `/feedback` 记一条差评，然后去日志里找它，再确认之后的请求里没有它。

```python
import time
h = ss.harness(lab.workspace("slug-lower", "fb"))
sid = f"fb{int(time.time())}"
r = ss.agent("把 slugify 修好。", h=h, session=sid, title="先干活", show=False)
fb = ss.agent("/feedback 这次没有更新 CHANGELOG，违反了 CONTRIBUTING.md 的约定", h=h, session=sid, title="记反馈")
r2 = ss.agent("刚才我对你有什么评价吗？不用工具，直接回答。", h=h, session=sid, title="模型知道吗")
h.close()
log = next((s for s in lab.sessions() if s["id"] == sid), {"events": []})["events"]
ss.kv({"反馈命令结果": fb.reason + " · " + fb.final[:120], "日志里的反馈事件": sorted({e["type"] for e in log if "feedback" in e.get("type", "")}),
       "模型的回答": r2.final[:300]}, "反馈的去向")
ss.note("对照「日志里的反馈事件」和「模型的回答」：反馈已落盘进入日志，但模型对此一无所知——观测通道与推理上下文严格隔离。")
```

> 思考：「反馈绝不进模型」是故意的——如果差评直接进上下文，模型会学会讨好打分的人，而不是把事做对。那么反馈要怎样才能变成改进？（答案就是第二部分：由 harness 之外的一个循环读反馈、归因、改配置、验证。）

## 把一次失败还原成时间线
从会话库里挑一个判分没过的练习，把它的轨迹画出来，逐步看在哪一步走偏。

```python
pick = [s for s in S if any(e.get("type") == "tool/call" for e in s["events"]) and "stop-" in s["cwd"]] or S
s = pick[0] if pick else {"events": [], "cwd": "（还没有会话：先跑前面几课）", "id": ""}
steps = []
for e in s["events"]:
    d = e.get("data") or {}
    if e.get("type") == "user/message" and (d.get("source") or {}).get("kind") == "user":
        steps.append({"role": "user", "text": ss._text(d.get("content"))[:400]})
    elif e.get("type") == "tool/call":
        steps.append({"role": "thought", "text": f"{d.get('name')} {str(d.get('arguments'))[:300]}"})
    elif e.get("type") == "tool/result":
        steps.append({"role": "tool", "text": ss._text((d.get("message") or {}).get("content"))[:300]})
    elif e.get("type") == "assistant/message":
        t = ss._text((d.get("message") or {}).get("content"))
        if t.strip(): steps.append({"role": "assistant", "text": t[:400]})
ss.trace(steps, f"时间线：{s['cwd'][-40:]} / {s['id']}")
ss.note("沿着时间线从上往下找第一个「偏离点」：很多最终失败早在第 2–3 步漏读某个关键文件时就埋下了伏笔。")
```

**动手改一改**：零 API 花费复盘前面课里的其他会话。
- **改动**：把过滤条件 `"stop-" in s["cwd"]` 改成 `"badmem"`（第 5 课错记忆）或 `"hook-"`（第 7 课钩子拦截），重跑这一格。
- **预期**：时间线会完整复现模型如何被错记忆误导，或如何在被钩子拦下后尝试绕路。
- **说明**：在写自动归因脚本之前，先亲手看 5–10 条真实 trace，往往能立刻发现你没预料到的失败模式。

> 思考：生产环境里每天有上万条会话，不可能靠人工一条条翻时间线。你会用哪 3 个低成本的自动化指标，把最值得排查的 1% 异常会话筛出来？

## 对照与坑
- 源码：`packages/session-query/session-query-sqlite`（派生索引，不改会话日志）、`packages/feedback/message-feedback`、`packages/session/session-telemetry-otel`。
- 对照：平台《Know-how 地图》B1「trace 怎么记才能拿来归因」；learn-harness-engineering 第 11 讲。
- 坑：会话目录名是工作区路径换成 `-` 的 slug，按任务找会话时用它匹配；同一路径的多次运行都在同一个目录下。
- 坑：sdk 的日志是多帧 zstd，解压要 `read_across_frames=True`，否则只读到第一帧。

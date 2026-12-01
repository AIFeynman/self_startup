# 3 上下文与缓存：每次喂了什么、花了多少
<!-- minutes: 35 -->
<!-- know: 上下文工程, Prompt 缓存, AGENTS.md, 系统提示 -->

模型没有记忆，每一步都要把「它需要知道的一切」重新发一遍：系统提示、工具定义、项目指令文件、对话历史、工具结果。harness 的上下文层决定发什么、按什么顺序发。顺序直接决定钱：DeepSeek 和大多数服务商都按**前缀**做缓存，前缀和上次一模一样的部分按命中价收费（约为未命中的 3%）。

这一课回答：**一次请求里各部分占多少？什么样的改动会让缓存失效？写进 AGENTS.md 的规则模型会不会听？**

> 先补背景：**前缀缓存**——服务端把最近请求的开头部分存起来，新请求只要开头逐字相同，这部分就不用重算。比如一次 4 轮对话发给服务端的序列是 `[系统提示 4K | 工具定义 8K | AGENTS.md 1K | 前 3 轮历史 6K]`，只要前 19K 逐字不变，第 4 轮只需按原价算末尾新增的几百 token，前面全吃 3% 的缓存价；但只要在 `AGENTS.md` 里插入一个精确到秒的时间戳，前缀匹配就会在第 12K 处立刻断掉，后面的 `AGENTS.md` 和整段 6K 历史对话全部按 30 倍未命中价重算。所以「稳定的放前面、变化的放后面」是 harness 设计的基本约束。

## 一次请求按来源拆开
前缀缓存按「从第 1 个 token 到首次出现差异的位置」逐字匹配，因此上下文的分层顺序本质上是一张**变化频率排序表**：

| 位置（从前到后） | 来源 | 变化频率 | 放错位置的后果 |
|---|---|---|---|
| 1. 最稳定前缀 | 工具定义（JSON Schema）+ 系统提示 | 跨会话基本不变 | 任何动态字段（时间戳、随机 ID）放这里会让整次对话缓存全灭 |
| 2. 项目静态层 | `AGENTS.md` / `CLAUDE.md`、Skill 目录 | 同一仓库内稳定 | 写得过长会放大每次冷启动成本，且挤占有效注意力 |
| 3. 会话历史层 | 前序对话与工具调用结果 | 只在末尾追加（压缩时重写） | 中途修改历史消息会截断该点之后的全部缓存 |
| 4. 当前增量层 | 本步最新工具输出 / 用户插话 | 每步必变 | 必须放在末尾，保证前面 90%+ 前缀稳定命中 |

用第一步的真实输入 token 数，按各部分字符数比例分摊（粗估，只看量级）。

```python
import harness_lab as lab, json, time
r = lab.run("slug-lower", tag="ctx")["run"]
first = next(e for e in r.events if e["type"] == "assistant/message" and e["data"].get("usage"))["data"]["usage"]
total = first["inputTokens"] + first["cacheReadTokens"]
parts = {"系统提示": len(lab.system_prompt(r)),
         "工具定义": len(__import__("json").dumps(next(e for e in r.events if e["type"] == "request/header")["data"]["header"]["tools"], ensure_ascii=False))}
for e in r.of("user/message"):
    k = (e["data"].get("source") or {}).get("kind", "user")
    parts[k] = parts.get(k, 0) + len(ss._text(e["data"]["content"]))
scale = total / sum(parts.values())
ss.bars({k: round(v * scale) for k, v in parts.items()}, f"第一步约 {total} 个输入 token 的来源（按字符比例估）", unit=" token")
ss.note("盯住最长的两条柱子：工具定义与系统提示占了冷启动输入的绝对大头，而真正的用户题目只占极小比例。")
```

读图要点：真正的任务描述只占一小条。工具定义（31 个工具的 JSON schema）和系统提示是大头——这就是第 0 课里 sdk 比 sdk-minimal 贵的原因，也是 PTC、按需加载工具、skill 这些设计想省的地方。

> 思考：既然工具定义和系统提示占了 80% 以上的初始输入，为什么不把它们压缩成极短的缩写？过度压缩系统提示或工具描述会引发什么新成本？

## 缓存：连跑三次，再故意弄坏前缀
同一道题跑 3 个独立会话，看每个会话第一步的缓存命中；再在 AGENTS.md 里写进当前时间（每次都不同），看命中掉了多少。

```python
import time
def first_hit(r):
    u = next(e for e in r.events if e["type"] == "assistant/message" and e["data"].get("usage"))["data"]["usage"]
    return u["cacheReadTokens"], u["inputTokens"]
rows = []
for i in range(3):
    r = lab.run("count-words", tag=f"cache{i}")["run"]
    rows.append(["前缀不变", i + 1, *first_hit(r), f"{r.cost:.4f}"])
for i in range(2):
    r = lab.run("count-words", tag=f"cachets{i}", extra={"AGENTS.md": f"# 项目说明\n生成时间：{time.time()}\n"})["run"]
    rows.append(["AGENTS.md 含时间戳", i + 1, *first_hit(r), f"{r.cost:.4f}"])
ss.table(rows, ["条件", "第几次", "第一步命中 token", "第一步未命中 token", "整次花费（元）"], "跨会话的前缀缓存")
ss.note("对比「前缀不变」第 2–3 次与「AGENTS.md 含时间戳」：只要前缀在某处被动态时间戳打断，该位置之后的全部 token 都退回 30 倍的未命中高价。")
```

> 思考：时间戳只改了 AGENTS.md 里的一行，为什么命中的部分没有掉到 0？从这个现象推断 dsh 把 AGENTS.md 放在了请求的什么位置。把 learn-harness-engineering 第 4 讲「常驻上下文要限量」和这里的数字对一下：一份 5000 字的 AGENTS.md，每步多花多少？

## 算账：动态内容破坏前缀，多轮成本差多少（滑块实验）
不花额外 API 费用，用课程的真实费率（命中 0.014、未命中 0.44 美元 / 百万 token，汇率 7.2）算一笔账：假设固定前缀 12,000 token、每轮对话新增 1,500 token，如果因为动态提示/工具重排导致缓存命中率从 95% 掉到 0%，跑 1–20 步累计输入花费会差多少？

```python
def cache_cost_curve(hit_ratio):
    prefix, per_step = 12000, 1500
    hit_price, miss_price = 0.014 * 7.2 / 1e6, 0.44 * 7.2 / 1e6
    steps = list(range(1, 21))
    cur_pts, ideal_pts = [], []
    cur_sum = ideal_sum = 0.0
    for s in steps:
        ctx = prefix + (s - 1) * per_step
        # 理想情况：除第 1 步冷启动外，前一步全部上下文命中缓存，仅本步新增未命中
        if s == 1:
            ideal_sum += ctx * miss_price
        else:
            ideal_sum += ctx * hit_price + per_step * miss_price
        # 当前命中率：仅有 hit_ratio 的已有上下文命中，其余按未命中计费
        hit_tok = 0 if s == 1 else ctx * hit_ratio
        miss_tok = ctx - hit_tok + (0 if s == 1 else per_step)
        cur_sum += hit_tok * hit_price + miss_tok * miss_price
        cur_pts.append((s, round(cur_sum, 4)))
        ideal_pts.append((s, round(ideal_sum, 4)))
    ratio = cur_sum / max(1e-9, ideal_sum)
    return ({"当前命中率累计输入费（元）": cur_pts, "理想前缀缓存（元）": ideal_pts},
            f"命中率 {hit_ratio:.0%} · 20 步累计 {cur_sum:.3f} 元 vs 理想 {ideal_sum:.3f} 元（贵 {ratio:.1f}×）")

ss.sweep(cache_cost_curve, [0.0, 0.25, 0.5, 0.75, 0.95], param="缓存命中率",
         title="前缀缓存一旦失效，多轮 Agent 的输入费用呈二次方飙升", x="步数", y="累计输入花费（元）", start=0.5)
ss.note("拖滑块看 0% 与 95% 的差距：长链路 Agent 的成本瓶颈不在输出，而在缓存失效后每一步都在为整段历史重复付 30 倍全价。")
```

> 思考：在生产环境里，如果必须把「当前日期/时间」告诉 Agent（比如查今天日志），应该怎么设计才能既让模型知道时间，又不破坏前缀缓存？（提示：时间粒度取到「天」而不是「秒」，或者放到消息的哪一层？）

## AGENTS.md 里的规则，模型听不听
项目约定写在 CONTRIBUTING.md（每次改动记 CHANGELOG），dsh 不会自动读它；AGENTS.md 会被 `agent-instructions` 插件自动放进上下文。同两道题，各跑「没有 AGENTS.md」和「AGENTS.md 里写一条记 CHANGELOG 的规则」。

```python
RULE = {"AGENTS.md": "# 给 agent 的说明\n- 每次改动代码后，在 CHANGELOG.md 的「## 未发布」下面加一行 `- <改了什么>`。\n- 跑测试用 `python -m unittest discover -s tests`，本项目没有 pytest。\n"}
rows = []
for tid in ("slug-lower", "count-words"):
    for name, extra in (("无", None), ("有", RULE)):
        x = lab.run(tid, tag=f"rule-{name}", extra=extra)
        rows.append([tid, name, "✓" if x["ok"] else "✗", x["why"], x["steps"], x["cost"]])
ss.table(rows, ["题", "AGENTS.md", "通过", "判分", "模型调用", "元"], "一条写进 AGENTS.md 的规则")
ss.note("盯住「通过」和「判分」两列：把隐式约定显式写进常驻上下文后，模型不用先踩坑就能直接遵守，但也只是「概率提高」，不是 100% 强制保证。")
```

**动手改一改**：在 `RULE["AGENTS.md"]` 里把两条有效规则夹在 20 条无关的编码风格废话中间再跑一次。
- **改动**：往 `RULE["AGENTS.md"]` 里追加一大段冗长但与本题无关的规范。
- **预期**：输入 token 上涨，同时模型漏掉 CHANGELOG 规则的概率变高（上下文稀释效应）。
- **说明**：`AGENTS.md` 越短越狠越有效；只放「高频、跨任务通用、不写就会错」的硬规矩。

> 思考：两次各跑一遍只是单个样本，结论可靠吗？第 12 课会专门处理「同一配置跑两次结果不同」的问题。先记下你此刻的判断，到时候回来对照。

## 对照与坑
- 对照：[dsh-handbook](https://github.com/Electricitysheep/dsh-handbook) 第 14 章（实测命中率 97% 的条件）；learn-harness-engineering 第 4 讲；平台《Harness 自进化 Know-how 地图》F1「常驻上下文怎么限量」。
- 源码：`packages/context/agent-instructions`（`maxBytes` 限制每条指令链的大小，sdk 里设为 65536；默认读 `AGENTS.md`、`CLAUDE.md`，再叠加 `.local.md`）。
- 坑：项目根目录靠 `.git` 判断（`projectRootMarkers`），从项目根到工作目录逐层读 AGENTS.md。工作区如果放在另一个仓库里面，会把外层仓库的 AGENTS.md 也读进来——`ss.workspace` 因此给每个练习工作区 `git init`。
- 坑：费用里「命中」和「未命中」差 30 倍，比较两种配置时一定把两者分开看，不要只看总 token。

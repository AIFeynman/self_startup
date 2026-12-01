# 8 规划与目标：先列计划，独立判断做完没
<!-- minutes: 35 -->
<!-- know: Plan mode, Goal, Ralph loop, 过早完成 -->

多步任务常见两种失败：一上来就动手、做到一半方向错了；或者做着做着发生**目标漂移**——比如一个要「加 `freq` 子命令 + 补单测 + 写 CHANGELOG」的 15 步任务，模型花了 10 步修一个 import 报错后，上下文被报错日志占满，忘了原始清单里的 CHANGELOG 就直接宣布「做完了」。为了解决「乱动手」和「假收工」，dsh 给了几种编排方式：
- **直接做**：一轮对话，模型自己决定步骤；
- **`/plan`**（`plan-mode`）：先只读地调研、写计划，交给人审阅，批准后才动手；
- **`/goal`**（`goal` + `goal-round-driver`）：设一个目标，harness 自动开多轮，每轮结束判断目标达成没有，没达成就继续；
- **ralph**（实验包 `tool-ralph`）：每一轮都开一个**全新**的子 agent，只靠文件里的进度接力，避免长上下文把它带偏。

这一课同一道多步题四种跑法，比完成度、步数和花费；再用 SDK 驳回一次计划，看它怎么改。

## 四种跑法
不同编排方式的核心差异在于**「谁在什么时机叫停，以及下一轮带着什么上下文」**：

| 跑法 | 控制流 | 上下文连续性 | 最适合的任务 | 主要代价 |
|---|---|---|---|---|
| 直接做 | 单轮循环，模型自定何时结束 | 单会话连续 | 边界清楚、几步内可完成的小改 | 易未看清全局就动手，或漏掉收尾约定 |
| `/plan` | 先只读出方案 → 人审阅批准 → 执行 | 同会话（计划留存） | 改动面广、返工成本高的设计/重构 | 需人工介入，多一轮只读调研延迟 |
| `/goal` | 设定验收目标，多轮自动驱动直到达标 | 同会话滚动 | 需要多轮试错推进的长目标 | 同一上下文里容易「自我说服」，且轮次多易烧钱 |
| `ralph` | 每轮拉起全新子 Agent，靠文件接力 | 每轮清空（仅读磁盘） | 易受长上下文干扰的迭代型工程任务 | 每轮冷启动重读代码，总 token 明显更高 |

题：`cli-freq`（给命令行加 freq 子命令，要读 core、改 cli、记 CHANGELOG）。`/plan` 的计划审阅通过 SDK 的 `on_user_question` 回答，这里先一律批准。

```python
import harness_lab as lab, json, time
def approve_all(req):
    q = req.questions[0]
    return {"answers": [{"id": q["id"], "selected": ["Approve"]}]}
RALPH = __import__("pathlib").Path("packages/experimental/ralph-bundle/cordis.patch.yml").resolve()
t = lab.BY_ID["cli-freq"]
ways = [("直接", t.prompt, {}), ("/plan", "/plan " + t.prompt, {"on_user_question": approve_all}),
        ("/goal", "/goal " + t.prompt + " 完成标准：命令输出正确，CHANGELOG 已记录。", {}),
        ("ralph", "用 ralph 工具完成这个任务：" + t.prompt, {"patches": [RALPH]})]
rows = []
for name, prompt, kw in ways:
    x = lab.run("cli-freq", tag="orch-" + name.strip("/"), prompt=prompt, show=True, **kw)
    r = x["run"]
    rows.append([name, "✓" if x["ok"] else "✗", x["why"], len(r.usage), len(r.sub_usage), f"{r.cost:.4f}", round(r.seconds)])
ss.table(rows, ["跑法", "通过", "判分", "主会话模型调用", "子会话模型调用", "元", "秒"], "同一道多步题，四种编排")
ss.note("重点对比「通过」「子会话模型调用」和「元」：更重的编排（/goal、ralph）用额外的轮次与子会话费用换取更高的完成确定性，简单题上并不总是划算。")
```

> 思考：`/goal` 和 ralph 都是「做完一轮再判断要不要继续」，区别在于判断者看到的上下文：goal 在同一个会话里接着跑，ralph 每轮从零开始只读文件。哪种更不容易「自我感觉良好」地宣布完成？哪种更贵？learn-harness-engineering 第 7、9 讲专门讲过早宣布完成。

## 驳回一次计划
第一次审阅时驳回，并给出修改意见（「计划里必须包含更新 CHANGELOG 和跑单元测试」），第二次再批准。看修改后的计划有没有采纳意见。

```python
reviews = []
def review_once(req):
    q = req.questions[0]
    reviews.append(q.get("detail", ""))
    if len(reviews) == 1:
        return {"answers": [{"id": q["id"], "selected": ["Keep planning"], "custom": "计划里必须包含：更新 CHANGELOG.md、用 python -m unittest 跑测试。"}]}
    return {"answers": [{"id": q["id"], "selected": ["Approve"]}]}
x = lab.run("cli-freq", tag="plan-review", prompt="/plan " + t.prompt, on_user_question=review_once)
ss.compare("第一版计划", reviews[0][:1500] if reviews else "（没收到计划）", "第二版计划", reviews[1][:1500] if len(reviews) > 1 else "（没有第二版）", "驳回前后")
ss.kv({"判分": x["why"], "审阅次数": len(reviews)}, "结果")
ss.note("对照左右两版计划与最终「判分」：在代码落盘前用一句话驳回计划，比等它写完错了再返工省得多，也更容易把隐式要求提前钉死。")
```

**动手改一改**：把 `review_once` 里的 `custom` 意见改成更严格的工程要求（例如 `"要求：不能直接把统计逻辑全堆在 cli.py，必须先在 core.py 复用 word_freq"`）。
- **改动**：替换 `custom` 字符串后重跑这一格。
- **预期**：第二版计划会调整模块拆分，最终落盘的代码结构也会跟着改变。
- **说明**：`/plan` 的核心杠杆是在「尚未产生副作用」时把架构决策对齐。

> 思考：为什么 `/plan` 在规划阶段通常要配合只读权限（不许改代码）？如果规划阶段允许顺手改文件，审阅驳回时会带来什么麻烦？

## 对照与坑
- 源码：`packages/plan/plan-mode`、`packages/goal/goal-round-driver`、`packages/experimental/tool-ralph`。
- 对照：learn-claude-code s05（todo）、s17；Geoffrey Huntley 的 Ralph Wiggum 循环（每轮全新上下文、靠文件接力）。
- 坑：计划审阅走的是 `user-question/ask` 请求，`intent.kind` 为 `plan-review`；SDK 里没设 `on_user_question` 时，计划会一直等审阅。
- 坑：`/goal` 会自动开很多轮，一定配花费上限（`ss.agent` 的单格 2 元上限在这里最容易触发）。

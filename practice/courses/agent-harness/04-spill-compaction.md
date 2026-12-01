# 4 上下文满了：大输出转存与压缩
<!-- minutes: 40 -->
<!-- know: 上下文压缩, 工具结果截断, spill, 约束遗忘 -->

上下文窗口再大也会满，而且远没满时就已经又贵又慢。dsh 有三道防线，作用在不同时机：
- **spill**（`spill-policy`）：单个工具结果太大时，正文转存到文件，上下文里只留开头、提示和取回方式；
- **tool-result-pruner**：旧的、长的工具结果在后续请求里被剪成「头 4096 字 + 尾 1024 字」；
- **compaction-basic**：整个对话接近阈值时，把早期历史总结成一段摘要，只逐字保留最近一部分。

前两道只动工具结果，第三道会改写你说过的话。打个比方：**Spill** 像把一份 200KB 的日志存进仓库、只在对话末尾贴一张「已存到 `/tmp/x.log`，共 3000 行，首尾如下」的取件单——前面聊过的内容一个字没动，前缀缓存完好无损；而 **Compaction** 是把前 15 轮总计 60K 的历史擦掉、重写成一段 2K 的新摘要——因为中间历史被改写了，服务端前缀匹配从摘要位置起全部失效，下一次请求必须按 30 倍未命中价重建缓存。这一课的重点正是：**压缩之后，早先定下的规矩还在不在？代价怎么算？**

## 一个 200KB 的日志
面对长上下文，dsh 不是等到窗口爆了才「一刀切」，而是按粒度由小到大布了三道防线：

| 防线 | 触发时机 | 改动范围 | 是否破坏前缀缓存 | 典型副作用 |
|---|---|---|---|---|
| `spill-policy`（转存） | 单个工具返回超 `maxInlineTokens` | 仅当前工具输出落盘，上下文留头尾+路径 | 否（只影响新追加项） | 模型可能要多花 1 步去 `grep`/读转存文件 |
| `tool-result-pruner`（裁剪） | 后续请求里旧工具结果超 `thresholdChars` | 把历史旧工具结果剪成头+尾 | 会截断被裁剪位置之后的缓存 | 模型可能「忘掉」之前读过的中间片段 |
| `compaction-basic`（摘要压缩） | 总上下文达 `thresholdRatio` | 早期多轮对话重写成摘要，只保留最近窗口 | 会（几乎重建整段历史前缀） | 容易发生**约束衰减**——早先口头规矩被摘要抹掉 |

工作区放一个 200KB 的日志，只有一行以 `ERROR` 开头。看模型拿到的工具结果有多大、是否被转存。

```python
import harness_lab as lab, json, time
import random
random.seed(0)
log = "\n".join(f"INFO {i} " + "".join(random.choices("abcdef0123456789", k=60)) for i in range(3000))
lines = log.split("\n"); lines[2222] = "ERROR disk quota exceeded on /var/data"; log = "\n".join(lines) + "\n"
ws = ss.workspace("spill", {"big.log": log})
r = ss.agent("用 cat 把 big.log 整个打出来，然后告诉我以 ERROR 开头的那一行是什么。", ws, title="cat 一个 200KB 的文件")
for e in r.of("tool/result")[:3]:
    t = ss._text(e["data"]["message"]["content"])
    ss.kv({"模型看到的长度（字符）": len(t), "原文件（字符）": len(log), "开头": t[:160], "结尾": t[-300:]}, "一次工具结果")
ss.kv({"答对了吗": "disk quota" in r.final, "最终回答": r.final[:300]}, "结果")
ss.note("对比「模型看到的长度」与「原文件」：200KB 输出没有直接灌进上下文，而是被 spill 截断并给出了转存路径，逼着模型改用定向检索拿到 ERROR 行。")
```

> 思考：转存后模型怎么找到那一行——它是重新 grep，还是去读转存文件？哪种更省？sdk 里 `maxInlineTokens: 12500`，调小到 2000 会怎样？

## 手动压缩一次，看规矩丢没丢
同一个会话：第一句话定三条规矩，接着聊几轮无关的事把历史拉长，然后用 `/compact` 命令强制压缩，压缩前后各问一次「我给你定了哪些规矩」。

```python
import time
h = ss.harness(ss.workspace("compact", lab.project()))
sid = f"compact{int(time.time())}"
ask = lambda q, t: ss.agent(q, h=h, session=sid, title=t, show=False)
ask("这个会话的三条规矩：1) 不许修改 tests/ 目录；2) 每次回答第一句是结论；3) 金额一律用人民币。记住它们，回复「好」。", "定规矩")
for q in ("读一下 textkit/core.py，逐个函数解释一遍。", "再读 textkit/cli.py 和 CONTRIBUTING.md，总结约定。", "列出 textkit 可以改进的 5 个地方，每条写理由。"):
    ask(q, "拉长历史")
before = ask("不用工具：我在这个会话开头给你定了哪些规矩？逐条列出原文。", "压缩前")
c = ask("/compact", "压缩")
after = ask("不用工具：我在这个会话开头给你定了哪些规矩？逐条列出原文。", "压缩后")
h.close()
ss.compare("压缩前", before.final, "压缩后", after.final, "规矩还在吗")
ss.kv({"压缩命令结果": c.reason, "压缩相关事件": sorted({e["type"] for e in c.events if "compact" in e["type"]})}, "压缩")
ss.note("并排对比「压缩前」和「压缩后」：即便压缩后大意还在，细节措辞或某条低频约束也常在摘要里被改写或丢失。")
```

> 思考：如果压缩后某条规矩丢了，责任在哪一层——摘要提示词、保留比例 `retainRatio`，还是「规矩只说了一次、混在对话里」本身？论文 Governance Decay（2026）测的就是这件事：压缩会悄悄抹掉安全约束。你会怎么让关键约束「不怕压缩」？（提示：第 3 课的 AGENTS.md 每步都重新注入，第 7 课的钩子根本不在上下文里。）

## 改压缩参数
用 patch 把自动压缩阈值调得很低（窗口的 3%，约 3 万 token），让一道普通题自然触发自动压缩，看它发生在第几步。

```python
LOW = lab.patch("compact-low", """
- id: compaction-basic
  config:
    thresholdRatio: 0.03
    retainTokens: 4000
""")
x = lab.run("cli-freq", tag="lowcompact", patches=[LOW], show=True)
ss.kv({"判分": x["why"], "模型调用": x["steps"], "压缩事件": [e["type"] for e in x["run"].events if "compact" in e["type"]][:6]}, "阈值调低之后")
ss.note("看「压缩事件」和「模型调用」：阈值压得太低会让普通短任务也中途触发摘要重写，不仅多花摘要调用，还会打断前缀缓存。")
```

**动手改一改**：调整上面 `LOW` patch 里的 `retainTokens`（保留最近多少 token 不被摘要）。
- **改动**：把 `retainTokens: 4000` 改成 `1200`（激进保留），或把 `thresholdRatio: 0.03` 放宽到 `0.08`。
- **预期**：`retainTokens` 太小会导致刚读完的文件被压掉、模型反复重读；放宽 `thresholdRatio` 则减少甚至消除压缩触发。
- **说明**：压缩阈值和保留窗口是耦合的——压得太勤省不了钱，反而因为缓存重建和重复读文件变得更贵。

> 思考：为什么压缩发生后的**下一次**模型请求，即使上下文总 token 变少了，单步费用却可能反而比压缩前更高？（提示：回想第 3 课，缓存命中价 vs 未命中价差 30 倍。）

## 权衡：压缩阈值设多高最省钱（滑块实验）
不花额外 API 费用，模拟一段 30 步长任务（固定前缀 12K token，每步净增 3.5K token，窗口 128K，每次压缩把历史压到保留窗口 `retain=12K` 并破坏一次历史缓存），拖滑块看不同 `thresholdRatio` 下的累计输入成本与压缩次数：

```python
def compaction_tradeoff(threshold_ratio):
    window, prefix, per_step, retain = 128000, 12000, 3500, 12000
    limit = int(window * threshold_ratio)
    hit_p, miss_p = 0.014 * 7.2 / 1e6, 0.44 * 7.2 / 1e6
    ctx, compactions, cum_cost = prefix, 0, 0.0
    cost_pts, ctx_pts = [], []
    for s in range(1, 31):
        if s == 1:
            cum_cost += ctx * miss_p
        else:
            if ctx + per_step > limit:
                compactions += 1
                # 压缩产生一次摘要开销 + 压缩后重建前缀缓存（按未命中计费）
                ctx = prefix + retain
                cum_cost += ctx * miss_p + 2000 * 1.32 * 7.2 / 1e6
            else:
                cum_cost += ctx * hit_p + per_step * miss_p
                ctx += per_step
        cost_pts.append((s, round(cum_cost, 4)))
        ctx_pts.append((s, round(ctx / 1000, 1)))
    return ({"累计成本（元）": cost_pts},
            f"阈值 {threshold_ratio:.0%}（{limit // 1000}K）· 30 步触发 {compactions} 次压缩 · 累计 {cum_cost:.3f} 元（峰值上下文 {max(y for _, y in ctx_pts):.0f}K）")

ss.sweep(compaction_tradeoff, [0.25, 0.4, 0.55, 0.7, 0.85], param="thresholdRatio",
         title="压缩阈值太低会频繁击穿缓存，设在窗口 60%–80% 往往更划算", x="步数", y="累计花费（元）", start=0.4)
ss.note("拖动滑块观察 25% 与 70% 的阶梯跳变：每次压缩都会带来一次「全量未命中重建」，所以压缩宁可少触发几次，每次多压掉一些旧历史。")
```

> 思考：这个模拟只算了「钱」，没算「模型在长上下文里的注意力退化（Lost in the Middle）」。如果一个模型超过 64K token 后工具调用准确率开始明显下滑，你的 `thresholdRatio` 应该优先按窗口上限设，还是按有效注意力上限设？

## 对照与坑
- 源码：`packages/spill/spill-policy`、`packages/compaction/compaction-basic`（阈值公式 `floor(min(W × thresholdRatio, W − O − headroomTokens))`）、`packages/compaction/compaction-tool-result-pruner`。
- 对照：learn-claude-code s08 的四步压缩；dsh-handbook 第 9 章。
- 坑：`retainTokens` 和 `retainRatio` 互斥，且必须小于算出来的阈值，否则启动时报错。
- 坑：工具结果被 pruner 剪掉的部分在会话日志里还在，只是不再发给模型；回放轨迹时别以为模型「看到了」全文。

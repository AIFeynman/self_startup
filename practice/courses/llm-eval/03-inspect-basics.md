# 3 inspect_ai 基础：Task、Solver、Scorer 和一份可审计的日志
<!-- minutes: 20 -->
<!-- know: inspect_ai, Task / Solver / Scorer, eval log, epochs, pass@k 无偏估计, pass^k 稳定性 -->
<!-- gpu: no -->

lm-eval 适合「给定题库、给定模型、出一个分」。到了自己的任务——提示词在变、判分规则在变、还可能要调工具——就需要一个能把每个环节拆开替换的框架。这一课用 inspect_ai 在 GSM8K 上跑第一个真实评估，读懂它的日志，再用同一份日志换一个判分器重新打分（不再调用模型）。

## 四个抽象
inspect 的评估 = **Task**（数据 + 怎么答 + 怎么判）× **Model**。

| 抽象 | 是什么 | 常用实现 | 设计要点 |
|---|---|---|---|
| `Dataset` / `Sample` | 一条样本：`input`、`target`、`id`、`metadata`，可带 `choices`、`files`、`sandbox` | `json_dataset`、`csv_dataset`、`hf_dataset`、`MemoryDataset` | `id` 稳定，才能跨版本配对比较 |
| `Solver` | `TaskState → TaskState` 的变换，串成一条链 | `system_message`、`prompt_template`、`chain_of_thought`、`multiple_choice`、`generate`、`use_tools`、`react` Agent | 「怎么答」与「答什么」解耦：换提示词只换 solver |
| `Scorer` | 读最终 `TaskState`，给出 `Score(value, answer, explanation)` | `match`、`includes`、`pattern`、`exact`、`f1`、`choice`、`model_graded_qa` / `model_graded_fact` | `answer` 和 `explanation` 写进日志，判分可复查 |
| `Metric` / reducer | 样本分数 → 总指标；多 epoch 的分数怎么合并 | `accuracy`、`stderr`、`mean`、`bootstrap_stderr`；reducer `mean`、`mode`、`pass_at_k`、`pass_k_k` | 指标自带标准误；reducer 决定「多次运行」怎么算 |

下面直接读两个真实实现：`prompt_template` 只是把模板套到用户消息上；`match` 判数字时会从回答**末尾**找数——这个细节后面会让它「宽容」一些格式错误。

```python
import eval_lab as E, eval_tasks as T
from inspect_ai.solver import prompt_template
from inspect_ai.scorer import match
E.src(prompt_template, title="inspect_ai/solver/_prompt.py：prompt_template")
E.src(match, title="inspect_ai/scorer/_match.py：match", max_lines=40)
ss.note("看 match 源码里的 location 默认值：它默认从回答末尾抽取答案，所以同一句回答末尾多加一个单位或备注，判分结果就可能反转。")
```

> 思考：Solver 是「`TaskState` 进、`TaskState` 出」的函数链，而不是「给我 prompt、返回字符串」。这个设计让 Agent（多轮、调工具）和单轮问答能共用同一个 Task 和 Scorer，代价是什么？

## 跑第一个评估：直接答 vs 先推理
30 道 GSM8K，同一个模型、同一个判分器，只换 solver 里的提示词：

- `direct`：不写过程，直接给答案；
- `cot`：一步步推理再给答案。

`E.run_eval` 是 `inspect_ai.eval` 的薄封装：模型 `deepseek/deepseek-v4-flash`、`reasoning_effort="none"`（关思考）、并发 8、日志写到课程数据目录，钩子自动记账。

```python
logs = E.run_eval([T.gsm8k_task(30, "direct"), T.gsm8k_task(30, "cot")])
rows = []
for lg in logs:
    m = lg.results.scores[0].metrics
    u = next(iter(lg.stats.model_usage.values()))
    rows.append([lg.eval.task, f"{m['accuracy'].value:.1%}", f"±{1.96 * m['stderr'].value:.1%}", u.input_tokens, u.output_tokens, f"{E.duration(lg):.0f} 秒"])
ss.table(rows, cols=["任务", "准确率", "95% 区间半宽", "输入 token", "输出 token", "墙钟耗时"], title="同一模型，只换 solver")
ss.kv({"这一格花费": f"{E.LAST['cost']:.4f} 元", "累计": f"{E.spent():.3f} 元"}, "花费")
ss.note("把「准确率」和「95% 区间半宽」「输出 token」合在一起看：CoT 的提分是用几倍输出 token 和墙钟耗时换来的；常见误读是只晒准确率涨幅、不报 30 题的大误差带和额外延迟成本。")
```

读要点：CoT 多花了几倍输出 token；准确率的差距要和区间半宽一起看——30 道题时 ±10 个百分点很常见（上一课的 Wilson 区间）。

> 思考：这里的「准确率提升」同时混进了两件事：模型推理变强，和「输出格式更规范、更容易被 match 抽出来」。怎么设计实验把这两件事分开？

## 读日志：每个样本都留了底
`EvalLog` 是评估的「黑匣子」：`eval`（任务、模型、配置、数据集哈希）、`plan`（solver 链）、`results`（指标）、`stats`（token、时间）、`samples`（每个样本的完整消息、事件流、分数和判分说明）。错题是最有信息量的地方——先看判分器抽到了什么，再决定是模型错还是判分错。

```python
direct, cot = logs
ss.kv({"任务": direct.eval.task, "模型": direct.eval.model, "数据集样本数": direct.eval.dataset.samples, "solver 链": " → ".join(s.solver for s in direct.plan.steps),
       "日志文件": direct.location.split("/")[-1], "格式": "zip 压缩的 .eval（可用 inspect view 打开）"}, "EvalLog 头部")
ss.table(T.sample_rows(direct, 8, only_wrong=True), cols=["id", "epoch", "标准答案", "抽到的答案", "判分", "回答末尾"], title="direct 的错题：先看抽到了什么")
s = cot.samples[0]
from collections import Counter
ss.trace(T.trace_of(s), title=f"cot 第一个样本的消息（判分：{s.scores['match'].value}）")
ss.bars(Counter(e.event for e in s.events), title="这个样本的事件流里有什么")
ss.note("错题表里先盯「标准答案」和「抽到的答案」两列：能一眼区分是模型算错了，还是算对了但抽错数字；常见误读是只看总分不看错题明细，结果花大力气调模型却没修判分器。")
```

> 思考：事件流里的 `model` 事件记录了发给模型的完整输入和配置。如果三个月后有人质疑「这个分数是怎么来的」，你能仅凭日志复现哪些东西？哪些东西复现不了？

## 不重跑模型，换一个判分器
`inspect_ai.score(log, scorers)` 拿已有日志重新打分：模型输出不变，只换判分规则。对比三个判分器：

| 判分器 | 规则 | 风险 |
|---|---|---|
| `match(numeric=True)` | 从回答**末尾**找数字 | 回答末尾多一句话、单位写在最后就会抽错 |
| `includes()` | 标准答案作为子串出现在回答**任何位置**就算对 | CoT 的中间步骤里经常出现这个数 → 假阳性 |
| 自定义 `answer_line` | 只认最后一个 `ANSWER:` 行 | 格式不对一律算错（严格，但和下游解析器一致） |

```python
from inspect_ai import score as rescore
from inspect_ai.scorer import includes
rows = []
for lg in logs:
    a = E.scores_of(lg)
    b = E.scores_of(rescore(lg, includes(), action="overwrite", display="none"))
    c = E.scores_of(rescore(lg, T.answer_line_scorer(), action="overwrite", display="none"))
    rows.append([lg.eval.task, f"{E.mean(a):.1%}", f"{E.mean(b):.1%}", f"{E.mean(c):.1%}", sum(1 for x, y in zip(a, b) if x != y)])
ss.table(rows, cols=["任务", "match(numeric)", "includes", "只认 ANSWER 行", "match 与 includes 不一致"], title="同一批输出，三种判分器（没有再调用模型）")
E.src(T.answer_line_scorer, title="eval_tasks.py：自定义 scorer（@scorer 装饰器 + async score 函数）")
ss.note("盯 `cot` 那一行的三列分数：模型输出一字未改，仅把 scorer 从宽松的 includes 换成严格的 ANSWER 行，分数就会明显分化；常见误读是把宽松判分器制造的假阳性当成模型能力提升。")
```

**动手改一改**（纯离线复判已有 `logs`，零 API 花费，1 秒出结果）：
- **改动**：在本格里把 `includes()` 换成 `match(location="begin", numeric=True)`（改从回答**开头**找数字）再跑一次 `rescore`。
- **预期**：`direct` 分数几乎不变，但 `cot` 会断崖式下跌（因为 CoT 开头是推理步骤里的中间数字，最终答案在末尾）。
- **说明**：`inspect_ai.score` 让你可以零成本反复调试和对比判分器，不必每次重跑模型。

读要点：`direct` 的回答很短，`includes` 和 `match` 几乎一样；`cot` 的回答里满是中间数字，`includes` 会把一些错题判成对。判分器越宽，分数越高，但这部分「高」是假的。

> 思考：如果你的产品下游是一个只认 `ANSWER:` 行的解析器，应该用哪个分数做上线决策？用 `includes` 汇报给老板会出什么事？

## 多次运行：epochs 与 reducer
温度 0.8 下每题跑 4 次（`epochs=4`）。同一份样本分数，三个 reducer 给出三种指标：

- `mean`：4 次的平均正确率（≈ 单次成功率 pass@1）；
- `pass_at_2`：从 4 次里任取 2 次、至少 1 次对的概率（Chen 等 2021 的无偏估计）——「给用户 2 次机会」；
- `pass_k_2`：任取 2 次、**都**对的概率（τ-bench 的 pass^k）——「每次都得对」。

```python
ep = E.run_eval(T.gsm8k_task(20, "cot", epochs=4, temperature=0.8))[0]
ss.table([[sc.reducer, f"{sc.metrics['accuracy'].value:.3f}", f"{sc.metrics['stderr'].value:.3f}"] for sc in ep.results.scores],
         cols=["reducer", "值", "标准误"], title="20 题 × 4 次（温度 0.8）：同一份分数，三种合并方式")
per = {}
for s in ep.samples:
    per.setdefault(s.id, []).append(E.scores_of_sample(s))
unstable = [[i, "".join("✓" if v else "✗" for v in vs)] for i, vs in per.items() if 0 < sum(vs) < len(vs)]
ss.table(unstable or [["（没有）", "每题 4 次结果一致"]], cols=["题", "4 次结果"], title="不稳定的题")
ss.kv({"这一格花费": f"{E.LAST['cost']:.4f} 元", "累计": f"{E.spent():.3f} 元"}, "花费")
ss.note("盯「reducer」表里 pass_at_2、mean、pass_k_2 的落差以及「不稳定的题」数量：落差越大说明采样方差越高；常见误读是拿 pass_at_2 去估计用户单次提问的稳定体验。")
```

读要点：`pass_at_2 ≥ mean ≥ pass_k_2` 总成立；三者差距越大，说明模型在这批题上越「看运气」。对面向用户、只给一次机会的产品，`pass_k` 比 `pass_at` 更贴近体验（第 7 课 Agent 会更明显）。

> 思考：为什么 reducer 要用无偏估计，而不是「4 次里前 2 次有没有对」？如果只跑 2 次就算 pass@2，估计的方差会怎样？

### 对照与防坑：小实验 vs 工业界落地
| 维度 | 课程小实验（30 题） | 工业界大规模评测落地 | 常见坑 |
|---|---|---|---|
| 日志审计 | `.eval` 文件存在本地目录 | 日志统一归档到对象存储，按 commit + dataset hash 索引 | 只把总分写进表格不留原始日志，事后发现 scorer 有 bug 只能全量重跑烧钱 |
| 判分器演进 | 离线 `rescore` 秒级对比 | 判分器版本化，改正则后对历史基线日志批量重算 | 偷偷升级判分器却拿新分和旧分直接画趋势图，制造虚假增长 |
| 采样稳定性 | 20 题 × 4 epoch 观察方差 | 核心回归集按温度/业务形态设多 epoch 并监控 `pass_k` | 只跑 `epochs=1` 过门禁，线上温度 > 0 时用户遇到大量偶发错答 |

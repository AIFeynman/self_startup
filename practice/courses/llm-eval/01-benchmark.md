# 1 基座 benchmark：lm-evaluation-harness 在本机怎么算分
<!-- minutes: 25 -->
<!-- know: lm-evaluation-harness, loglikelihood 与 generate_until, acc_norm, few-shot, prompt 格式敏感度, 能力 benchmark -->
<!-- gpu: no -->

排行榜上的 MMLU、ARC、GSM8K 分数，大多是 lm-evaluation-harness（下称 lm-eval）算出来的。这一课在本机用 Qwen2.5-0.5B / 1.5B-Instruct 真跑一遍，拆开它的两类请求，再自己手写一遍选择题打分，看清**同一个模型换个 prompt 格式能差多少分**。

《minimind》第 16 课讲过选择题按条件对数概率打分、随机基线和 acc_norm；这里在真实框架和真实题库上把这些量化出来。

## 两类请求：loglikelihood 和 generate_until
给模型出一道题，其实有两种完全不同的「考法」。比如问「光合作用的能量来源是什么？」配 A/B/C/D 四个选项：**`loglikelihood`** 不让模型自己写，而是把四个选项分别拼在题目后面，算模型觉得哪句话的概率最高（像老师只看学生对四个选项的「眼熟程度」）；**`generate_until`** 则是简答题，让模型自己从头写到停止词，再用正则抽答案（比如数学应用题算出 `42`）。前一种考法里有个天然坑：每多一个词都要多乘一个小于 1 的概率（比如每个词 0.5，10 个词的正确选项总概率是 $0.5^{10}$，天然远小于 2 个词的错误选项 $0.5^2$），所以框架还会算一个按长度归一化的 **`acc_norm`**，避免短选项占便宜。

lm-eval 的每个任务是一份 YAML：数据集在哪、题目怎么拼成 prompt（`doc_to_text`）、候选答案（`doc_to_choice`）、判分指标。最关键的字段是 `output_type`：

| output_type | 模型要做什么 | 典型任务 | 判分 | 优点 / 坑 |
|---|---|---|---|---|
| `multiple_choice`（→ loglikelihood 请求） | 不生成，只算每个候选续写的 $\log p(\text{续写} \mid \text{上下文})$ | ARC、MMLU、HellaSwag | 取对数概率最大的候选：`acc`；按长度归一：`acc_norm` | 便宜、确定；但测的是「打分能力」，不是「会不会答」 |
| `generate_until` | 贪心生成到停止词 | GSM8K、HumanEval | 正则抽答案再精确匹配（`strict-match` / `flexible-extract`） | 贴近真实使用；对输出格式极敏感 |

下面读两份真实 YAML，并让 lm-eval 为第一道 ARC 题构造请求（不跑模型）：一道四选一题变成 4 个 loglikelihood 请求，上下文相同、续写不同。

```python
import eval_lab as E, eval_tasks as T
ss.code(E.site("lm_eval/tasks/arc/arc_easy.yaml").read_text(), "yaml", "lm_eval/tasks/arc/arc_easy.yaml")
ss.code(E.site("lm_eval/tasks/mmlu/default/_default_template_yaml").read_text(), "yaml", "lm_eval/tasks/mmlu/default/_default_template_yaml（MMLU 所有学科共用）")
inst = T.requests_of("arc_easy")
ss.table([[i.request_type, repr(i.arguments[0]), repr(i.arguments[1])] for i in inst], cols=["请求类型", "上下文", "续写"], title="lm-eval 为第 1 道 ARC-Easy 题构造的请求")
ss.note("盯「续写」列：ARC-Easy 算的是完整选项句子的对数概率，而 MMLU 算的是单个字母 A/B/C/D 的概率；常见误读是以为两者考的是同一种选择机制。")
```

注意两份模板的区别：ARC 的续写是**选项全文**（`" Sunlight is the source..."`），MMLU 的续写只是**字母**（`" A"`）。前者考的是模型觉得哪句话更像答案；后者要求模型理解「A/B/C/D 对应哪个选项」——小模型往往做不到，这正是第三步要量化的。

> 思考：ARC 用选项全文做续写时，选项越长，log p 之和天然越小（每多一个 token 多乘一个小于 1 的概率）。`acc_norm` 按字符数归一，为什么不按 token 数归一？

## 真跑：0.5B vs 1.5B，ARC 和 MMLU
ARC-Easy 前 100 题和 MMLU 高中计算机学科 100 题，0-shot，两个尺寸各跑一次。结果按参数缓存到磁盘，重跑这一格是秒出。（lm-eval 放在 CPU 上跑：它的 loglikelihood 路径在 Apple GPU 上会撞到单个张量 4GB 的上限断言；后面手写的打分走 Apple GPU。）

```python long
runs = {s: T.lmeval(["arc_easy", "mmlu_high_school_computer_science"], size=s, limit=100) for s in ("0.5b", "1.5b")}
rows = []
for s, r in runs.items():
    for t, m in r["results"].items():
        rows.append([s, t, f"{m['acc,none']:.1%}", f"±{1.96 * m['acc_stderr,none']:.1%}", f"{m['acc_norm,none']:.1%}" if "acc_norm,none" in m else "—", "25%"])
ss.table(rows, cols=["模型", "任务", "acc", "95% 区间半宽", "acc_norm", "随机基线"], title="lm-eval 真实结果（每个任务 100 题，0-shot）")
ss.kv({s: f"{r['seconds']:.0f} 秒（首次运行；之后读缓存）" for s, r in runs.items()}, "耗时")
ss.note("先盯「95% 区间半宽」列：100 题时半宽接近 ±9%，两个模型差距必须明显盖过误差带才算数；常见误读是把 ARC 和 MMLU 的百分比直接横比「哪科更强」，忽略了两者续写方式与难度完全不同。")
```

读要点：两个尺寸都明显高于 25% 的随机基线，1.5B 在两个任务上都更高。但看区间半宽：100 题时大约 ±9 个百分点，差距要明显大于这个才算数（下一课用配对检验算得更精确）。还要注意两个任务的续写方式不同：ARC 比的是选项全文的概率，MMLU 比的是字母的概率——两个分数不能直接横向比较「哪门知识更好」。

> 思考：0.5B 在 MMLU 计算机学科上的分数低于 ARC。在下结论「0.5B 的计算机知识更差」之前，你还需要排除哪些解释？（提示：题目难度、续写方式、只有 100 题。）

## 自己实现一遍打分：同一题，换五种 prompt 格式
`T.loglik` 是 lm-eval loglikelihood 请求的手写版：上下文和续写分别分词再拼接，前向一次，累加续写 token 的 log p。先确认 `cloze` 模板（和 lm-eval 的 ARC 模板一字不差）与 lm-eval 结果逐题一致，再换四种常见的选项写法：

| 模板 | 上下文末尾 | 续写 |
|---|---|---|
| `cloze` | `Question: …\nAnswer:` | 选项全文 |
| `letters` | 列出 `A. … B. …` 后接 `Answer:` | ` A` / ` B`… |
| `letters_reversed` | 同上，但选项顺序倒过来 | 字母 |
| `letters_paren` | `(a) … (b) …` 后接 `The answer is (` | `a` / `b`… |
| `letters_chat` | 套 Qwen 对话模板，要求只回答字母 | `A` / `B`… |

```python long
items = T.arc(100)
mine = {t: T.mc_accuracy("0.5b", items, t) for t in ["cloze", "letters", "letters_reversed", "letters_paren", "letters_chat"]}
ref = T.per_item(runs["0.5b"], "arc_easy")
agree = sum(a == b for a, b in zip(mine["cloze"]["acc"], ref)) / len(ref)
ss.kv({"手写 cloze 与 lm-eval 逐题一致率": f"{agree:.0%}", "lm-eval acc": f"{E.mean(ref):.1%}", "手写 acc": f"{E.mean(mine['cloze']['acc']):.1%}"}, "先对齐：手写实现 = lm-eval")
ss.bars([(t, round(100 * E.mean(r["acc"]), 1), f"acc_norm {100 * E.mean(r['acc_norm']):.0f}%") for t, r in mine.items()], title="Qwen2.5-0.5B · ARC-Easy 100 题 · 同一模型只换 prompt 格式", unit="%")
c, xs, a = mine["letters_chat"]["example"]
ss.compare("letters_chat 的上下文", c, "候选续写 / 正确答案", f"{xs} → {xs[a]}", title="对话模板版的真实输入")
ss.note(f"盯柱状图里最高与最低模板的落差：手写 cloze 与 lm-eval 逐题一致率 {agree:.0%}，说明算分逻辑完全对齐，但只换 prompt 格式就能掉出 10+ 个百分点；常见误读是把不同模板跑出的榜单分直接做差。")
```

**动手改一改**（纯本地小样本，零 API 花费，约 5 秒）：
- **改动**：把本格前两行改成 `items = T.arc(20)`，并只跑 `["letters", "letters_reversed"]`，比较正序与倒序选项在 `0.5b` 和 `1.5b` 上的分差。
- **预期**：`0.5b` 在 `letters` 和 `letters_reversed` 之间通常有明显分差（选项位置偏好），换成 `1.5b` 后位置偏好通常会减弱但未必消失。
- **说明**：小模型对字母位置和选项格式极其敏感；对比模型能力时，必须锁死完全一致的模板，必要时做选项置换取平均。

读要点：只换格式，准确率就能差出 10 个百分点量级——和 0.5B → 1.5B 的差距是一个数量级。`letters` 与 `letters_reversed` 的差，是小模型的**选项位置偏好**（偏爱 A 或偏爱最后一个）。所以对比两个模型时，prompt 格式必须完全一致，报告里要写清用的哪个模板。

> 思考：Open LLM Leaderboard v2 把 MMLU 换成了 MMLU-Pro（十个选项）并统一了模板，HELM 则对每个模型尝试多种模板取平均。这两种做法各在解决「格式敏感」的哪一面？

## few-shot 和对话模板
指令模型通常要套对话模板才是它「训练时见过的样子」；基座模型则靠 few-shot 示例学会格式。lm-eval 用 `num_fewshot` 和 `apply_chat_template` 两个开关控制。

```python long
cfg = {"0-shot": T.lmeval(["arc_easy"], "0.5b", 100), "5-shot": T.lmeval(["arc_easy"], "0.5b", 100, num_fewshot=5),
       "0-shot + 对话模板": T.lmeval(["arc_easy"], "0.5b", 100, chat=True)}
base = T.per_item(cfg["0-shot"], "arc_easy")
rows = []
for k, r in cfg.items():
    x = T.per_item(r, "arc_easy")
    rows.append([k, f"{E.mean(x):.1%}", f"{E.mean(T.per_item(r, 'arc_easy', 'acc_norm')):.1%}", sum(1 for a, b in zip(base, x) if a != b), f"{r['seconds']:.0f} 秒"])
ss.table(rows, cols=["设置", "acc", "acc_norm", "与 0-shot 判对错不同的题", "耗时"], title="Qwen2.5-0.5B-Instruct · ARC-Easy：同一模型、同一批题")
ss.note("重点盯「与 0-shot 判对错不同的题」这一列：总分可能只差两三个点，但逐题翻转的题数往往远大于分差（对变错和错变对相互抵消）；常见误读是看总分差不多就以为设置改动没影响。")
```

读要点：总分变化可能只有几个点，但「判对错不同的题」可能多得多——设置一变，一部分题由对变错、另一部分由错变对，总分相互抵消。只看总分会低估设置的影响。

> 思考：5-shot 的上下文长了好几倍，CPU 上耗时也翻了几倍。如果评估预算固定，你会把钱花在「更多 shot」还是「更多题」上？依据是什么？

## 生成式任务：格式错 ≠ 不会做
GSM8K 是 `generate_until`：5 个示例 + 题目，贪心生成到 `Question:` 为止，再用两种正则抽答案——`strict-match` 只认 `#### 数字`，`flexible-extract` 取回答里最后一个数字。

```python long
g = T.lmeval(["gsm8k"], "0.5b", limit=20)
m = g["results"]["gsm8k"]
strict, flex = T.per_item(g, "gsm8k", "exact_match", "strict-match"), T.per_item(g, "gsm8k", "exact_match", "flexible-extract")
ss.kv({"strict-match": f"{m['exact_match,strict-match']:.0%}", "flexible-extract": f"{m['exact_match,flexible-extract']:.0%}",
       "只有 flexible 判对的题": sum(1 for a, b in zip(strict, flex) if b > a), "耗时": f"{g['seconds']:.0f} 秒（CPU，20 题）"}, "Qwen2.5-0.5B-Instruct · GSM8K 5-shot")
rows = [[s["doc_id"], s["filter"], s["target"].split("####")[-1].strip(), s["resp"], s["exact_match"]] for s in g["samples"]["gsm8k"][:12]]
ss.table(rows, cols=["题", "抽取方式", "标准答案", "抽到的", "对否"], title="两种抽取方式逐题对比")
ss.note("盯「只有 flexible 判对的题」与逐题对比表的「抽到的」列：strict-match 抽成 [invalid] 的题里常有算对但没按 #### 格式写的样本；常见误读是把格式抽取失败当成数学推理不会做。")
```

读要点：两种抽取的分差衡量的是「格式遵循」而不是「数学能力」。报告 GSM8K 分数必须写明用的哪种抽取；不同论文之间常常因为这一点不可比。

> 思考：第 3 课里 DeepSeek 用 inspect 跑 GSM8K 得了九成以上，这里 0.5B 只有个位数到二三十分。两个数字能直接比较吗？列出至少三处评估设置上的差别。

### 对照与防坑：小实验 vs 工业界落地
| 维度 | 课程小实验（100 题 / 20 题） | 工业界基座榜单评测 | 常见坑 |
|---|---|---|---|
| 模板与对齐 | 同机锁死 lm-eval YAML 与手写模板 | 多框架（lm-eval / OpenCompass / lighteval）并行 | 不同报告混用 `acc` 与 `acc_norm`、或混用 `strict` 与 `flexible` 抽取，导致跨论文对比失真 |
| 对话模板 | 显式对比 `chat=False` vs `chat=True` | 基座模型与 Instruct 模型常混在同一榜单 | 给 Instruct 模型不套 chat template、或给 Base 模型强套模板，直接掉十几个点 |
| 数据污染 | 仅作题库示例，不排污染 | 公开榜单（MMLU / ARC / GSM8K）广泛进入预训练语料 | 把高榜单分当成真实泛化能力，上线到私有业务数据后表现断崖式下跌 |

# 8 评估数据：从哪来、怎么分层、有没有被污染
<!-- minutes: 25 -->
<!-- know: 评估集构建, 数据污染, Min-K% Prob, benchmark 饱和, 能力 benchmark -->
<!-- gpu: no -->

前几课的判分器再精巧，评估集本身不对，分数也没有意义：题目不代表真实流量、难度全挤在一头、或者早就出现在模型的训练数据里。这一课走一遍评估集的生命周期：从线上日志采样 → 按难度分层 → 合成 + 自动审核补题 → 检测污染 → 判断 benchmark 什么时候该退休。

## 从线上日志采样：随机抽会漏掉长尾
真实流量是长尾的：退货、退款、物流三类占一半，「投诉」「超出范围」加起来不到 1%——但这些恰恰是出事概率最高的请求。下面模拟一个月 2000 条客服日志，比较两种抽 60 条评估集的方式：

- **按流量随机抽**：分布和线上一致，适合估计「线上平均表现」；
- **分层抽**：每个意图至少 2 条，剩下按流量分配，适合**发现问题**、保证每类都被测到。

```python
import eval_lab as E, eval_tasks as T
from collections import Counter
logs = T.prod_logs(2000)
freq = Counter(r["intent"] for r in logs)
ss.bars(freq.most_common(), title="2000 条模拟线上日志的意图分布（长尾）")
cover = {how: [len({r["intent"] for r in T.sample_eval(logs, 60, how, seed=s)}) for s in range(200)] for how in ("random", "stratified")}
rare = {how: E.mean(any(r["intent"] in ("投诉", "超出范围") for r in T.sample_eval(logs, 60, how, seed=s)) for s in range(200)) for how in ("random", "stratified")}
ss.table([[{"random": "按流量随机", "stratified": "分层（每类 ≥2）"}[h], f"{E.mean(c):.1f} / {len(T.INTENTS)}", f"{min(c)}", f"{rare[h]:.0%}"] for h, c in cover.items()],
         cols=["抽样方式", "平均覆盖的意图数", "最差一次", "抽到「投诉 / 超出范围」的概率"], title="抽 60 条评估集，重复 200 次")
```

读要点：随机抽 60 条，大概率一条投诉都没有——评估集上 100 分也说明不了投诉处理得好不好。分层集要**按层报告**分数，汇总时再按线上流量加权回去，否则会高估长尾类的权重。

> 思考：日志里还有多轮会话（`turns` 字段）。如果多轮会话的失败率更高，但只占 10% 流量，你的评估集里应该放多少比例？

## 按难度分层：饱和的题不提供信息
同一个模型对每道题跑几次，按通过率把题分成「稳过 / 不稳 / 稳挂」。稳过的题对比两个强模型几乎没有区分度；**不稳**的那一层最能暴露差异。拿 40 道 GSM8K，用「不写推理、直接给答案」的模式跑 3 次（温度 0.8）：

```python
lg = E.run_eval(T.gsm8k_task(40, "direct", epochs=3, temperature=0.8, seed=3))[0]
per = {}
for s in lg.samples:
    per.setdefault(s.id, []).append(E.scores_of_sample(s))
layer = Counter({3: "稳过（3/3）", 0: "稳挂（0/3）"}.get(int(sum(v)), "不稳（1–2/3）") for v in per.values())
ss.bars(list(layer.items()), title="40 道 GSM8K · deepseek-v4-flash 直接作答 × 3 次")
ss.kv({"平均正确率": f"{E.mean(E.scores_of(lg)):.0%}", "这一格花费": f"{E.LAST['cost']:.4f} 元", "累计": f"{E.spent():.3f} 元"}, "分层")
```

读要点：第 3 课里同一模型用 CoT 做 GSM8K 已经九成以上——对它来说 GSM8K 接近饱和，只有「不让它推理」才能拉出区分度。真实做法是保留「不稳」和「稳挂」层作为**回归集的核心**，稳过层只抽一小部分做冒烟测试，并定期用更强的模型重分层。

> 思考：用模型 A 的通过率分层，然后拿这个评估集比较 A 和 B。这个评估集对 A 公平吗？（提示：选择偏差——「A 不稳的题」不一定是「B 不稳的题」。）

## 合成 + 自动审核：补齐覆盖不到的地方
线上没出现过、但上线后一定会遇到的情况（新规则、罕见组合），只能靠合成。流程是**生成 → 自动审核 → 人工抽检**。让 DeepSeek 针对知识库每条规则各写 2 道题，再过三道自动关：

| 关卡 | 拦什么 | 做法 |
|---|---|---|
| 可回答 | 参考答案和规则矛盾、或规则推不出答案 | 判官看规则 + 问题 + 参考答案，回答 Yes / No |
| 去重 | 和已有题（第 6 课的 12 道）或彼此太像 | 字符 3-gram Jaccard ≥ 0.5 |
| 不照抄 | 问题直接抄规则原文，太容易 | 问题的 3-gram 有 60% 以上出现在规则里 |

```python
items = T.review(T.synth_items(2), existing=[q for q, _, _ in T.RAG_QA])
ss.kv({"生成": len(items), "通过可回答": sum(i["answerable"] for i in items), "通过去重": sum(i["max_sim"] < 0.5 for i in items),
       "通过不照抄": sum(i["copy"] < 0.6 for i in items), "最终保留": sum(i["keep"] for i in items)}, f"合成 {len(items)} 道，自动审核后")
ss.table([[i["doc"], i["question"], i["answer"][:50], "✓" if i["answerable"] else "✗", f"{i['max_sim']:.2f}", f"{i['copy']:.2f}", "保留" if i["keep"] else "丢弃"] for i in items[:14]],
         cols=["来源规则", "问题", "参考答案", "可回答", "最大相似度", "照抄比例", "结果"], title="逐条审核（前 14 条）")
```

读要点：自动审核只能拦掉明显的问题，**最终入库前仍要人工抽检**——尤其是参考答案本身的正确性，判官和出题模型是同一个家族时，它们可能「一起错」。合成题在报告里要单独成层，不和真实日志题混在一起算平均分。

> 思考：出题和审题都是 DeepSeek。如果后面被评估的也是 DeepSeek，这批合成题会不会对它特别「友好」？怎么缓解？

## 污染检测（一）：n-gram 重叠
评估题出现在训练数据里，分数就测的是记忆而不是能力。有训练语料时，最直接的检测是 **n-gram 重叠**：GPT-3 论文用 13-gram，评估题与训练语料有任意 13-gram 重合就算可能污染。下面模拟一份「训练语料」：200 道 GSM8K 训练题，再故意混进 10 道测试题原文和 10 道测试题的改写版，看不同 n 能抓到多少：

```python
test = E.gsm8k(40, "test", seed=11)
train = E.gsm8k(200, "train", seed=12)
leaked, para_src = test[:10], test[10:20]
paras = E.chat_many([{"prompt": f"用不同的措辞改写这道数学题，保持数字和意思不变，只输出改写后的题目：\n{q['question']}", "max_tokens": 300} for q in para_src])
corpus = [q["question"] for q in train] + [q["question"] for q in leaked] + [p["text"] for p in paras]
rows = []
for n in (5, 8, 13):
    grams = set().union(*(T.ngrams(t, n) for t in corpus))
    flag = [bool(T.ngrams(q["question"], n) & grams) for q in test]
    rows.append([f"{n}-gram", f"{sum(flag[:10])}/10", f"{sum(flag[10:20])}/10", f"{sum(flag[20:])}/20"])
ss.table(rows, cols=["n", "原文泄露（应抓到）", "改写泄露（也算污染）", "干净题（误报）"], title="n-gram 重叠检测")
ss.kv(E.bill(paras), "改写花费")
```

读要点：原文泄露很好抓；**改写过的泄露 n-gram 几乎抓不到**，但模型照样可能记住了题意和答案。n 小了误报多（「How many」「in total」这类常见短语），n 大了漏报多。而且对闭源模型、甚至大部分开源模型，你根本拿不到训练语料。

> 思考：如果你只拿得到模型、拿不到训练数据，还有什么信号能提示「这道题它见过」？

## 污染检测（二）：Min-K% Prob 和难度扰动
拿不到训练数据时，看模型自己的概率。**Min-K% Prob**（Shi 等，2023）：一段文本里模型最「意外」的 20% 个 token 的平均 log p。见过的文本，连最难的 token 也不太意外，分数更高。用本地 Qwen2.5-0.5B 比较三组文本：GSM8K 测试题原文、DeepSeek 改写的同一批题、DeepSeek 新写的同类题。

```python long
orig = [q["question"] for q in para_src]
fresh = E.chat_many([{"prompt": f"仿照这道题的难度和风格，写一道全新的英文小学数学应用题（换人物、情节和数字），只输出题目：\n{q['question']}", "max_tokens": 300, "temperature": 0.9} for q in para_src])
s_orig, s_para, s_new = T.min_k_prob(orig), T.min_k_prob([p["text"] for p in paras]), T.min_k_prob([f["text"] for f in fresh])
ss.table([["GSM8K 测试题原文", f"{E.mean(s_orig):.2f}", "—"], ["同题改写", f"{E.mean(s_para):.2f}", f"{T.auc(s_orig, s_para):.2f}"], ["新写的同类题", f"{E.mean(s_new):.2f}", f"{T.auc(s_orig, s_new):.2f}"]],
         cols=["文本", "Min-20% Prob 均值（越高越「熟悉」）", "AUC：原文比它更「熟悉」的概率"], title="Qwen2.5-0.5B 对三组文本的熟悉程度（各 10 条）")
```

读要点：先看方向。如果原文的分数**更低**（AUC < 0.5），说明这里主导结果的不是「见没见过」，而是**文本来源**：DeepSeek 写的改写题和新题措辞更规整、更「像模型」，另一个语言模型天然觉得它们更好预测；人写的原题反而更「意外」。如果 AUC > 0.5，同样不能直接下结论，因为风格差异同样能制造这个差距。所以 Min-K% 只能在**同一来源、同一分布**的文本之间比较——它的原始基准 WikiMIA 用的是「模型训练截止前 vs 截止后」的同类维基百科文本。更可靠的做法是配合**难度扰动**：GSM-Symbolic（Apple，2024）把 GSM8K 的数字和人名换掉，很多模型分数明显下降，说明它们部分依赖记忆的表面模式。

> 思考：AUC 只有 10 对样本支撑，区间有多宽？如果你要据此在报告里写「疑似污染」，至少还需要什么证据？

## benchmark 的一生：饱和、刷榜和退休
| 阶段 | 现象 | 例子 |
|---|---|---|
| 新发布 | 头部模型远低于人类，区分度高 | MMLU（2020）、GPQA（2023）、HLE（2025） |
| 被优化 | 分数快速上涨，训练数据开始「贴近」它 | GSM8K、HumanEval 的头部分数在两三年内冲到九成以上 |
| 饱和 | 头部模型差距落在误差范围内；剩下的错题有不少是标注错误 | MMLU 被 MMLU-Pro 取代；HumanEval 被 LiveCodeBench、SWE-bench Verified 取代 |
| 刷榜 | 针对榜单调 prompt、选 checkpoint、甚至在测试集上训练 | 公开排行榜常见；Chatbot Arena 也被指出存在选择性发布的问题 |

应对：**私有留出集**（从不公开、定期轮换）、**持续更新**（LiveCodeBench 按发布日期切分，只用模型训练截止之后的新题）、**人工复核饱和题**（MMLU 被发现有相当比例的题目本身有错）。

```python
ss.table([["你自己的线上日志采样集", "高", "高", "低", "需要人工标注，定期更新"],
          ["合成 + 审核集", "中", "高", "低", "单独成层，警惕出题模型的偏好"],
          ["私有 benchmark（不公开）", "中", "中", "低", "定期轮换，防止泄露"],
          ["公开 benchmark", "低", "低", "高", "只用来粗筛模型，不用来做产品决策"]],
         cols=["评估集来源", "和真实分布的相关性", "对产品决策的价值", "被污染风险", "注意"], title="第 8 课速记：评估集从哪来")
```

> 思考：你的私有评估集已经用了一年，团队每周都在上面调 prompt。它会不会也「饱和」或「被污染」？怎么发现？

# 10 评估与幻觉：POPE、计数、LLM 当裁判
<!-- minutes: 25 -->
<!-- know: 物体幻觉, POPE, yes 偏置, 对抗性负样本, 计数能力, LLM-as-judge, VLMEvalKit -->

VLM 最让产品团队头疼的是**幻觉**：图里没有的东西，它说得有鼻子有眼。这一课搭三个小评测，标准答案都是确定的：
1. **POPE 式物体幻觉**：问「图里有没有 X」，X 有一半是真的有、一半是故意构造的「没有」；
2. **计数**：1～8 个物体，数对没有；
3. **描述质量**：用 DeepSeek 当裁判，拿人工参考描述给 minimind-v 和 Qwen3-VL 的描述打分、找幻觉。

## POPE：三种「没有」的问法
为什么 VLM 会凭空编造物体？很多时候不是没看清，而是被语言常识带偏了——比如看到一张只有灶台和砧板的厨房照片，问「图里有微波炉吗？」，因为训练语料里「厨房」和「微波炉」常成对出现，模型顺嘴就答「有」。POPE（Polling-based Object Probing Evaluation）专门挑出图里**本来不存在、却常伴随出现**的物体来反向拷问，把幻觉评估变成二分类：正样本是图里真有的物体，负样本有三种采法，一种比一种难：

| 负样本 | 怎么选 | 考的是什么 |
|-|-|-|
| random | 随机一个图里没有的物体 | 基本的「看没看见」 |
| popular | 整个数据集里最常见、但这张图没有的物体 | 语言先验：常见的东西容易被「脑补」 |
| adversarial | 和图里某个物体经常一起出现的（这里：同形状换颜色） | 属性绑定：看见了圆，但颜色张冠李戴 |

```python long
import mm_lab as L
m, proc = L.qwen()
items = L.pope_set(n_scenes=15)
q_en = lambda it: f"Is there a {it['obj'][0]} {it['obj'][1]} in the image? Answer yes or no."
preds_q = [L.yes_no(L.ask(it["image"], q_en(it), max_new_tokens=3)["text"]) for it in items]
v = L.load_v("sft_vlm")
q_zh = lambda it: f"图中有{L.ZH[it['obj'][0]]}的{L.ZH[it['obj'][1]]}吗？请回答是或否。"
preds_v = [L.yes_no(L.v_chat(v, it["image"], q_zh(it), max_new_tokens=8)) for it in items]
rows = []
for name, preds in (("Qwen3-VL-2B", preds_q), ("minimind-v（65M）", preds_v)):
    for st in ("random", "popular", "adversarial"):
        sub = [(it, p) for it, p in zip(items, preds) if it["setting"] in ("positive", st)]
        rows.append([name, st, *L.pope_metrics([a for a, _ in sub], [b for _, b in sub]).values()])
ss.table(rows, cols=["模型", "负样本", "准确率", "精确率", "召回率", "F1", "yes 比例"], title=f"POPE 式评估：{len(items)} 道题（每种设置 正:负 = 3:1，yes 比例的中性值是 0.75）")
ss.image(items[0]["image"], title="例题图", caption="、".join(f"{it['obj'][0]} {it['obj'][1]}（{it['label']}）" for it in items[:6]))
ss.note("盯「yes 比例」与三档负样本的准确率变化：65M 的 minimind-v 明显偏向答 yes（高于中性值 0.75），且从 random 到 adversarial 掉点明显，暴露出语言先验脑补和颜色-形状绑定错位。")
```

本机实测：Qwen3-VL-2B 在这些干净的合成图上几乎不犯错，三种负样本没有区别（天花板效应）；65M 的 minimind-v 准确率只有约 0.6，yes 比例高于中性值 0.75，而且 popular / adversarial 比 random 更差——这正是「语言先验脑补」和「属性绑定错误」两种幻觉的样子。真实 POPE 用的是物体杂乱的 COCO 照片，比这里难得多。

> 思考：如果一个模型对所有问题都答 yes，它在这张表上的准确率、精确率、召回率各是多少？为什么 POPE 一定要同时报告「yes 比例」？

## 提示词能压幻觉吗
同一批对抗性题目，给 Qwen3-VL 加一条系统提示，要求它「不确定就说 no」，看 yes 比例和精确率怎么变。

```python
SYS = "You are a careful visual inspector. Only answer 'yes' if you can clearly see an object with exactly that color AND shape. If unsure, answer 'no'."
adv = [it for it in items if it["setting"] in ("positive", "adversarial")]
base = [p for it, p in zip(items, preds_q) if it["setting"] in ("positive", "adversarial")]
careful = [L.yes_no(L.ask(it["image"], q_en(it), max_new_tokens=3, system=SYS)["text"]) for it in adv]
ss.table([["默认", *L.pope_metrics(adv, base).values()], ["加「不确定就说 no」", *L.pope_metrics(adv, careful).values()]],
         cols=["提示", "准确率", "精确率", "召回率", "F1", "yes 比例"], title="对抗性设置：系统提示的效果")
ss.note("看两行几乎重合的分数：不是提示词没用，而是这套合成题对 Qwen3-VL-2B 来说已经触发了「天花板效应」——好的评测集必须能拉开模型与策略的区分度。")
```

在这批题上 Qwen3-VL 已经接近满分，系统提示几乎改变不了什么——**评测集太容易时，任何改进都测不出来**。这也是 POPE 要专门造 adversarial 负样本、HallusionBench 要专门造错觉图的原因。

> 思考：提示词让模型更保守，通常是精确率升、召回率降。要让这个实验测得出差别，你会怎么把题目变难？真正从根上减少幻觉，训练阶段能做什么？（提示：POPE 式负样本做 DPO 偏好对、RLHF-V，让「说没有」也能得到奖励。）

## 计数：VLM 的老大难
1～8 个物体各造 4 张图，问「图里有几个形状」。

```python
import re
acc = {}
for n in range(1, 9):
    ok = 0
    for s in range(4):
        img, objs = L.scene(seed=200 + 10 * n + s, n=n)
        t = L.ask(img, "How many shapes are in the image? Answer with a number only.", max_new_tokens=4)["text"]
        ok += bool(re.findall(r"\d+", t)) and int(re.findall(r"\d+", t)[0]) == len(objs)
    acc[f"{n} 个"] = ok / 4
ss.bars(acc, title="Qwen3-VL-2B 计数准确率（每档 4 张图）")
ss.note("看柱状图随物体数量递增的走势：1–4 个物体时基本稳住，一到 6–8 个准确率明显滑坡——因为自回归模型没有内置「逐个点名再加一」的计数机制，容易靠全局密度估算。")
```

> 思考：实测里 8 个物体时几乎全错（1 个时也有失手）。换成「先让模型输出每个物体的框，再用代码数框的个数」会更好吗？这和上一课的「逐帧感知 + 代码聚合」是同一个思路吗？

**动手改一改**：把上面计数提示改成 `"List each shape with its color one by one, then write Total: N."` 并把 `max_new_tokens` 放大到 `80`（解析最后出现的数字）→ **预期**：6–8 个物体档位的计数准确率明显回升 → **说明**：强制「先逐个列举/定位，再汇总」相当于把隐式视觉估数拆成了显式工作记忆。

## 描述质量：让 DeepSeek 当裁判
开放式描述没有唯一标准答案。常见做法是 **LLM-as-judge**：拿人工核对过的参考描述，让一个强文本模型判断待评描述「说对了多少、编了什么」。裁判看不到图，只看参考描述，这样不会被它自己的视觉幻觉干扰。
从对齐数据的验证集取 6 张图（参考描述来自数据集），比较三个模型。每次调用都按 DeepSeek 返回的 usage 记账。

```python
rows_ = L.read_rows(L.split_parquet(L.fetch_parquet("pretrain_i2t.parquet", groups=(0,)), 4500, 500, "pt")[1])
cases = [(r["image"], r["conversations"][1]["content"]) for r in rows_ if not r["conversations"][1]["content"][:1].isascii()][:6]
pre = L.load_v("pretrain_vlm")
cands = {"minimind-v 对齐": lambda im: L.v_chat(pre, im, max_new_tokens=80), "minimind-v SFT": lambda im: L.v_chat(v, im, max_new_tokens=80),
         "Qwen3-VL-2B": lambda im: L.ask(im, "请用两三句话描述这张图中的主要物体和场景。", max_new_tokens=100)["text"]}
scores, examples = {k: [] for k in cands}, []
for i, (im, ref) in enumerate(cases):
    for k, f in cands.items():
        cap = f(im)
        j = L.judge_caption(ref, cap)
        scores[k].append(j["score"])
        if i == 0:
            examples.append([k, cap[:90], j["score"], "、".join(map(str, j["hallucinations"]))[:80]])
ss.bars({k: round(sum(v_) / len(v_), 2) for k, v_ in scores.items()}, title=f"DeepSeek 裁判平均分（1–5，{len(cases)} 张图）")
ss.table(examples, cols=["模型", "描述（截断）", "分", "裁判找出的幻觉"], title="第 1 张图的逐条评审 · 参考：" + cases[0][1][:60] + "…")
ss.note("盯「裁判找出的幻觉」一列：单看平均分能分出三个模型的档次，但真正帮我们定位迭代方向的是逐条列出的幻觉细节（无中生有的物体、错配的颜色或动作）。")
ss.spent()
```

> 思考：LLM 裁判也有偏差：偏爱长回答、偏爱和自己文风相近的回答。怎么校准裁判？（提示：先人工标一小批，算裁判和人的一致率；交换顺序、多次打分取平均。）

## 工业界的评测集与工具
建多模态评测集还有个常见陷阱叫「伪多模态题」：比如给一张埃菲尔铁塔照片问「图中建筑位于哪个城市？」，哪怕把图片删掉，纯文本模型只读题干也能靠常识答对。因此像 MMStar 这样的榜单会先跑一遍**无图盲测**，把不看图也能蒙对的题筛掉，再测真正的视觉理解。本课的三个小评测对应着一批标准评测集，实际选模型、回归测试时一般用 **VLMEvalKit**（OpenCompass）或 **lmms-eval** 一键跑。

```python
ss.table([["POPE", "物体幻觉（是 / 否）", "本课第 1 格的原型，COCO 图片"], ["HallusionBench", "视觉错觉、图表幻觉", "专门诱导模型「脑补」"],
          ["MMBench / MMStar", "综合多选题", "MMStar 剔除了不看图也能答对的题"], ["OCRBench", "文字识别、文档问答", "第 6 课小票抽取的工业版"],
          ["ChartQA / DocVQA", "图表、文档问答", "读数 + 推理"], ["RefCOCO", "指代定位（输出框）", "第 6 课 grounding 的工业版，用 IoU>0.5 判对"],
          ["MMMU", "大学学科多模态推理", "看图做题"], ["Video-MME", "视频理解", "第 8 课的工业版，短 / 中 / 长视频"]],
         cols=["评测集", "考什么", "和本课的关系"], title="常用 VLM 评测集")
ss.note("选型时别只盯一个综合榜单总分：先对照业务场景挑 2–3 个垂直评测集（如票据看 OCRBench/DocVQA，质检定位看 RefCOCO，防编造看 POPE/HallusionBench），再补 50–200 条自己的真实业务样本做回归。")
```

> 思考：MMStar 专门剔除了「不看图、只读文字题干也能靠常识蒙对」的题目。如果你要给自家产品建一套多模态回归评测集，可以怎么用「无图盲测」筛掉这类伪多模态样本？

## 对照与防坑
- **小实验 vs 工业实战**：本课用 15 组合成场景和 6 张真实图展示了 POPE 偏置、计数瓶颈与 LLM-as-judge 流程；工业评测会用 VLMEvalKit / lmms-eval 在数千题的公开集 + 私有业务集上跑自动化回归，并用人工抽检校准裁判模型。
- **常见坑 1（只看 Accuracy 不看 yes 比例）**：当正负样本不均衡时，一个无脑答 yes 的模型也能拿到很高准确率，必须同时盯 Precision / Recall / F1 和 yes 比例。
- **常见坑 2（天花板效应与无图捷径）**：评测集过简单或题干泄题会让所有模型都考 95+ 分，上线前务必做一次「去掉图片纯文本盲测」作为基线。

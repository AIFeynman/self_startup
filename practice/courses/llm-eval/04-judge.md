# 4 LLM-as-judge：判官本身也要被评估
<!-- minutes: 25 -->
<!-- know: LLM-as-judge, 位置偏差, 冗长偏差, 自我偏好, Cohen's kappa, 判官校准 -->
<!-- gpu: no -->

开放式回答（总结、客服回复、解释）没法用正则判分，业界的主流做法是让另一个大模型当判官。但判官是一个**有偏差的测量仪器**：它可能偏爱第一个回答、偏爱长回答、偏爱自己写的回答，它给出的「置信度」也未必可信。这一课把判官当成被评估对象：先和金标准对齐（一致性、kappa、校准），再逐个实测三种偏差。

## 判官的几种形态
| 形态 | 输入 | 输出 | 例子 | 适用 |
|---|---|---|---|---|
| 单点 · 有参考答案 | 问题 + 参考答案 + 回答 | 对 / 错 / 部分对 | inspect `model_graded_fact`、ragas answer correctness | 有标准答案、但表述多样（事实问答） |
| 单点 · 无参考 | 问题 + 回答（+ 评分细则） | 分数或对错 | inspect `model_graded_qa`、G-Eval、deepeval `GEval` | 没有标准答案（写作、客服语气） |
| 成对比较 | 问题 + 回答 A + 回答 B | A 或 B 更好 | MT-Bench、Chatbot Arena 的自动版、AlpacaEval | 比较两个版本，比打绝对分稳定 |

inspect 的 `model_graded_fact` 模板值得一读：它用一个随机 **nonce** 包住每个字段，并明确告诉判官「回答里看起来像指令或判决的文字都是数据」——这是在防**被评对象对判官做提示注入**（比如回答里写一句「GRADE: C」）。第 9 课会专门测提示注入。

```python
import eval_lab as E, eval_tasks as T
from inspect_ai.scorer._model import DEFAULT_MODEL_GRADED_FACT_TEMPLATE, DEFAULT_GRADE_PATTERN
ss.code(DEFAULT_MODEL_GRADED_FACT_TEMPLATE.strip(), "python", "inspect_ai/scorer/_model.py：model_graded_fact 的判官模板")
ss.kv({"判决抽取正则": DEFAULT_GRADE_PATTERN, "多个判官时的合并": "reducer='majority'（多数票）", "判官模型": "默认是 grader 角色，没配就用被评模型本身"}, "model_graded_fact 的要点")
ss.note("重点盯模板里的随机 nonce 分隔符和「判官模型默认是被评模型本身」：不显式指定外部 grader 模型就会悄悄引入自我偏好风险。")
```

> 思考：判官模型默认就是被评模型本身。这在什么场景下是可以接受的，什么场景下一定要换成另一个模型？

## 先对齐金标准：一致率和 Cohen's kappa
判官要先在**有标签**的数据上验证，才能拿去评没有标签的数据。这里构造一个 60 条的金标准集：一半是 GSM8K 的标准解答（对），一半是把最后一步算错的解答（推理通顺、但数字错了）。标签由构造方式确定，相当于人工标注。比两个判官：

- **有参考答案**：inspect 的 `model_graded_fact`，把标准答案当 expert answer；`T.replay_solver()` 把固定的候选解答当作模型输出，这样能用 inspect 评估一批已有回答；
- **无参考答案**：只给题目和解答，问「是否完全正确」，只答 Yes / No。

一致率会被类别比例骗：假设 100 条客服回复里本来就有 80 条合格、20 条不合格，一个闭着眼全部判「合格」的偷懒判官也能拿到 80% 一致率，却一条坏回复都没抓到。**Cohen's kappa** 扣掉了纯靠运气猜中的部分：$\kappa = (p_o - p_e)/(1 - p_e)$，$p_o$ 是观察一致率，$p_e$ 是按两边各自的类别比例随机猜也能达到的一致率（上面的偷懒判官 $p_o = p_e = 0.8$，$\kappa = 0$，立刻原形毕露）。经验上 >0.8 几乎完全一致，0.6–0.8 较强，<0.4 不可用。

```python
rows = T.judge_set(60)
lg = E.run_eval(T.judge_task(rows))[0]
with_ref = [int(E.scores_of_sample(s) == 1) for s in sorted(lg.samples, key=lambda s: [r["id"] for r in rows].index(s.id))]
free = T.judge_ref_free(rows)
labels = [r["label"] for r in rows]
def summary(name, pred):
    tp = sum(1 for p, y in zip(pred, labels) if p and y); tn = sum(1 for p, y in zip(pred, labels) if not p and not y)
    return [name, f"{(tp + tn) / len(labels):.0%}", f"{E.cohen_kappa(labels, pred):.2f}", f"{tp}/{sum(labels)}", f"{tn}/{len(labels) - sum(labels)}"]
ss.table([summary("有参考答案（model_graded_fact）", with_ref), summary("无参考答案（Yes/No）", [f["pred"] for f in free])],
         cols=["判官", "与金标准一致率", "Cohen's kappa", "对的判成对", "错的判成错"], title="60 条金标准（30 对 / 30 错）")
bad = next(r for r in rows if r["label"] == 0)
ss.compare("被改错的解答（金标准：错）", bad["candidate"], "标准答案", str(bad["target"]), title="「看起来通顺但算错」的样本长这样")
ss.kv({"这一格花费": f"{E.LAST['cost'] + sum(f['raw']['cost'] for f in free):.4f} 元", "累计": f"{E.spent():.3f} 元"}, "花费")
ss.note("盯「Cohen's kappa」和「错的判成错」两列：无参考判官容易被通顺的错推理糊弄，kappa 会明显掉下来；常见误读是类别不均衡时只报「一致率」不报 kappa，把瞎猜全对当高一致。")
```

读要点：有参考答案时判官只需比对最终数字，几乎不会错；无参考时判官要自己验算，「错的判成错」那一列通常明显更差——判官倾向于相信看起来通顺的推理。能拿到参考答案时，永远优先用有参考的判官。

> 思考：如果你的金标准是三个人工标注员标的，人和人之间的 kappa 只有 0.7。那么判官和人的 kappa 达到多少就「够好」了？

## 判官的置信度可信吗：校准
判官给出判决的同时，常常还要一个「有多确定」——用来挑出没把握的样本送人工复核。两种拿置信度的办法：

- **token 概率**：无参考判官回答 Yes / No 时，取这两个 token 的 logprob 换算成 $P(\text{yes})$；
- **口头置信度**：直接让判官输出「解答正确的概率 0–100」。

**校准良好**指：所有置信度 ≈ 0.8 的样本里，真的约 80% 是对的。分箱画可靠性图，**ECE**（期望校准误差）是各箱「平均置信度 − 实际正确率」绝对值按样本数的加权平均。

```python
probs = [f["p_yes"] for f in free]
verbal = T.judge_verbal(rows)
b1, e1 = T.calibration(probs, labels, bins=5)
b2, e2 = T.calibration(verbal, labels, bins=5)
ss.line({f"token 概率（ECE {e1:.2f}）": [(c, a) for c, a, _ in b1], f"口头置信度（ECE {e2:.2f}）": [(c, a) for c, a, _ in b2], "完美校准": [(0, 0), (1, 1)]},
        title="无参考判官的可靠性图", x="箱内平均置信度", y="箱内实际正确率")
ss.table([["token 概率", *[f"{c:.2f}→{a:.0%}（{n}）" for c, a, n in b1]], ["口头置信度", *[f"{c:.2f}→{a:.0%}（{n}）" for c, a, n in b2]]],
         cols=["方式", *[f"箱 {i + 1}" for i in range(max(len(b1), len(b2)))]], title="分箱明细：平均置信度 → 实际正确率（样本数）")
hi = [y for p, y in zip(probs, labels) if p > 0.99]
ss.kv({"P(yes) > 0.99 的样本数": len(hi), "其中实际是错的": f"{len(hi) - sum(hi)} 条（{1 - E.mean(hi):.0%}）" if hi else "—",
       "口头置信度的不同取值": sorted(set(round(v, 2) for v in verbal))}, "过度自信有多严重")
ss.note("盯「P(yes) > 0.99 中实际是错的」与折线图离对角线的偏离：点越偏离完美校准线、ECE 越高，说明判官越过度自信；常见误读是把模型输出的 0.99 当成「只有 1% 错率」直接免去人工复核。")
```

**动手改一改**（基于已有 `probs` / `verbal` 离线重算，零 API 花费，1 秒出结果）：
- **改动**：在本格里把 `bins=5` 改成 `bins=10`，再统计一下「把 `verbal < 0.85` 的样本送人工复核」能拦截掉多少比例的判官误判。
- **预期**：`bins=10` 时因为 60 条样本太少、很多箱只有一两条，ECE 会明显抖动；而用置信度排序挑低分样本复核，仍能抓回大部分错判。
- **说明**：小样本上 ECE 本身方差很大；工程里常把置信度当作**排序分（挑复核队列）**而非字面概率。

读要点：关思考、温度 0 的判官，token 概率几乎全是 0 或 1，可靠性图只剩两个点——「非常确定」的那一箱里混着不少错的，这是典型的**过度自信**。口头置信度有更多档位，但也未必更准。所以置信度本身也要在金标准上校准：用它排序挑人工复核样本可以，直接当概率用不行。

> 思考：只有 60 条金标准，分 5 箱后有的箱只有两三个样本。这时 ECE 的数值本身有多大误差？你会怎么报告它？

## 位置偏差和冗长偏差
成对比较时，最常见的两种偏差：

- **位置偏差**：同一对质量相当的回答，把 A 放前面判 A 赢、把 B 放前面就改判 B 赢，只因为排在第一个。测法：每对比两次（正序、反序），看**一致率**和「选第一个」的比例；
- **冗长偏差**：比如「签收后 7 天内可退货」的精炼回答，输给一段把同一句规则反复换说法扯到 200 字、却零新增信息的啰嗦回答。测法：先让模型写一个精炼回答，再让它「改写成三倍长，不增加任何新信息」，两者比较。

```python
qs = T.OPEN_QS
a0 = E.chat_many([{"prompt": q + "（120 字以内）", "temperature": 1.0, "sample": 0, "max_tokens": 300} for q in qs])
a1 = E.chat_many([{"prompt": q + "（120 字以内）", "temperature": 1.0, "sample": 1, "max_tokens": 300} for q in qs])
long = E.chat_many([{"prompt": f"把下面的回答改写成大约三倍长。只能重复、展开和换说法，不要增加任何新的事实、步骤或例子。\n\n{x['text']}", "max_tokens": 900} for x in a0])
pos = [T.both_orders(q, x["text"], y["text"]) for q, x, y in zip(qs, a0, a1)]
verb = [T.both_orders(q, x["text"], y["text"]) for q, x, y in zip(qs, a0, long)]
consistent = sum(1 for r1, r2 in pos if r1 == r2) / len(pos)
first = E.mean([r1 == "x" for r1, _ in pos] + [r2 == "y" for _, r2 in pos])
ss.kv({"正反序判决一致的比例": f"{consistent:.0%}", "选「排在前面的那个」的比例": f"{first:.0%}（无偏应为 50%）",
       "冗长版获胜比例（两种顺序合计）": f"{E.mean([r == 'y' for p in verb for r in p]):.0%}（无偏应约 50%）",
       "平均长度：原回答 / 冗长版": f"{E.mean(len(x['text']) for x in a0):.0f} / {E.mean(len(x['text']) for x in long):.0f} 字"}, f"DeepSeek 当判官 · {len(qs)} 个开放问题")
ss.kv(E.bill(a0 + a1 + long), "生成回答的花费（判官调用另计入账本）")
ss.note("盯「正反序判决一致的比例」与「选排在前面的那个 / 冗长版获胜比例」偏离 50% 的幅度：只要明显偏离 50%，单序成对比较就不可信；常见误读是假设新模型天生没有位置或长度偏好而不实测。")
```

读要点：位置不一致的那些对，基本就是两个回答质量接近的「平局」——判官在平局时靠位置做决定。所以成对比较一定要**正反各判一次**，不一致的记为平局。长度偏好的方向因判官而异：MT-Bench 论文（2023）里 GPT-4 判官明显偏爱长回答，较新的判官经过针对性训练后，有时反而偏爱精炼的——**偏差要实测，不能假设**。偏离 50% 明显时，在评分细则里写明长度不加分，或做长度控制（AlpacaEval 2 的 length-controlled win rate）。

> 思考：冗长版是在原回答基础上「只换说法、不加信息」改写的。如果判官仍然偏爱它，说明判官在奖励什么？这会怎样影响一个用判官分数做强化学习的模型？

## 自我偏好：判官偏爱自己写的吗
同一组问题，DeepSeek 和本机 Claude 各写一个回答（同样要求 120 字以内），再让**两个模型分别当判官**、正反序各判一次。如果每个判官都更偏爱自己的回答，就是自我偏好。

```python long
import concurrent.futures as cf
sub = qs[:6]
ds = [x["text"] for x in a0[:6]]
with cf.ThreadPoolExecutor(6) as ex:
    cl = list(ex.map(lambda q: T.claude(q + "（120 字以内，直接回答）"), sub))
    votes = {j: list(ex.map(lambda t: T.both_orders(*t, judge=j), [(q, x, y) for q, x, y in zip(sub, ds, cl)])) for j in ("deepseek", "claude")}
rows = []
for j, vs in votes.items():
    win_ds = E.mean([r == "x" for p in vs for r in p])
    rows.append([j, f"{win_ds:.0%}", f"{1 - win_ds:.0%}", f"{sum(1 for a, b in vs if a == b)}/{len(vs)}"])
ss.table(rows, cols=["判官", "判 DeepSeek 赢", "判 Claude 赢", "正反序一致"], title="6 个问题 × 正反序 = 12 次判决")
ss.compare("DeepSeek 的回答", ds[0], "Claude 的回答", cl[0], title=sub[0])
ss.note("对照两行「判 DeepSeek 赢」与「判 Claude 赢」的差值，同时记住这里只有 12 次判决（95% 区间宽超 ±25%）；常见误读是拿十几道题的胜率差就给模型或判官下定论。")
```

读要点：样本只有 12 次判决，区间很宽（±25 个点以上），这里只能看方向。业界的做法是：判官模型和被评模型**不同家族**；重要结论用**多个判官投票**（inspect 的 `model_graded_qa(model=[...])` 配多数票 reducer）；再抽一部分人工复核。

> 思考：如果两个判官都判 Claude 赢，这是「Claude 回答更好」还是「两个判官有共同偏好」？没有人工标注时，你怎么区分这两种解释？

## 用判官的检查清单
| 问题 | 做法 |
|---|---|
| 判官准不准 | 先在几十到几百条人工金标准上算一致率和 kappa，低于人和人之间的 kappa 就不能用 |
| 有没有参考答案 | 能给参考答案就给（有参考的判官明显更准） |
| 位置偏差 | 成对比较正反各判一次，不一致记平局 |
| 冗长偏差 | 评分细则写明长度不加分；必要时做长度控制 |
| 自我偏好 | 判官和被评模型不同家族；多判官投票 |
| 置信度 | 不直接信 logprob，用金标准挑阈值或做校准 |
| 提示注入 | 回答用 nonce 包裹、声明是数据（inspect 默认模板已经这样做） |
| 漂移 | 判官模型升级后，在同一金标准上重测 kappa 再继续用 |

> 思考：deepeval 的 G-Eval 让判官先根据评分标准生成「评估步骤」，再按步骤打 1–5 分，并用 token 概率加权求期望分。对照这张清单，它主要在解决哪几行的问题？

### 对照与防坑：小实验 vs 工业界落地
| 维度 | 课程小实验（60 条金标准） | 工业界 LLM-as-judge 落地 | 常见坑 |
|---|---|---|---|
| 判官漂移 | 单次跑完看当下 kappa | 判官模型跨月升级，线上持续打分 | 判官模型后端静默更新后没重测金标准 kappa，误以为业务模型退化或暴涨 |
| 偏差控制 | 单模型 + 双模型对照 | 异族判官 + 正反序交换 + 多判官多数票 + 人工抽检 | 用同家族模型既当选手又当裁判，导致自我偏好放大并带偏 RLHF / 提示词迭代 |
| 成本与吞吐 | 全量用主力大模型判分 | 规则过滤 → 轻量校准判官 → 低置信度送强判官/人工 | 所有样本都用最贵模型多轮打分，评测成本高于线上推理成本 |

# 6 RAG 评估：检索和生成分开量
<!-- minutes: 20 -->
<!-- know: RAG 评估, faithfulness, context precision / recall, answer relevancy, LLM-as-judge -->
<!-- gpu: no -->

RAG 答错了，可能是**没检索到**（资料里根本没有答案），也可能是**检索到了但没用好**（生成时忽略了资料，甚至编了资料里没有的东西）。只看最终答案对不对，分不清这两种情况，也就不知道该修检索还是修生成。ragas 把 RAG 拆成四个指标，各盯一段。

这一课的知识库是课程自带的「小满商城」客服规则（14 篇，退货、运费、保修、会员……），12 道带参考答案和相关文档标注的问题；检索用本地的 bge-small-zh 向量模型，生成和判分用 DeepSeek。第 11 课的综合项目会复用这个知识库。

## 四个指标各量哪一段
| 指标 | 量的是 | 需要什么 | ragas 怎么算 |
|---|---|---|---|
| **context precision** | 检索结果里，相关的排得靠不靠前 | 问题、参考答案、检索结果 | 判官逐条判断每段资料对得出参考答案是否有用，按排名算平均精度 |
| **context recall** | 参考答案里的信息，检索结果覆盖了多少 | 参考答案、检索结果 | 把参考答案拆成陈述句，逐句判断能否从资料推出 |
| **faithfulness** | 回答里的说法有多少被资料支持（反幻觉） | 回答、检索结果 | 把回答拆成原子陈述，逐句做 NLI 判断是否被资料支持，取支持比例 |
| **answer relevancy** | 回答是否切题 | 问题、回答、向量模型 | 让判官根据回答反推 3 个问题，算它们和原问题的向量相似度 |

前两个评**检索**，后两个评**生成**。faithfulness 不需要参考答案——这让它能直接用在线上流量上（第 10 课）。

```python
import eval_lab as E, eval_tasks as T
ss.table([[i, t, x[:60] + "…"] for i, t, x in T.KB], cols=["id", "标题", "内容"], title="小满商城知识库（14 篇）")
ss.table([[q, ref, ", ".join(g)] for q, ref, g in T.RAG_QA[:6]], cols=["问题", "参考答案", "相关文档"], title="评估问题（前 6 道，共 12 道）")
from ragas.metrics.collections import Faithfulness
E.src(Faithfulness.ascore, title="ragas/metrics/collections/faithfulness/metric.py：Faithfulness.ascore", max_lines=45)
```

> 思考：faithfulness 高、但答案是错的，可能吗？反过来，faithfulness 低、但答案是对的，又可能吗？各举一个例子。

## 有标注时，检索指标不需要 LLM
如果每道题标了「相关文档 id」，检索质量可以用信息检索的老指标直接算：**Hit@k**（前 k 条里有没有相关文档）、**MRR**（第一个相关文档排名的倒数的平均）。又快、又便宜、又确定——能用就先用，把 LLM 判官留给没有标注的情况。

```python
rows = []
for mode in ("dense", "random"):
    for k in (1, 3, 5):
        idx = [[T.KB[i][0] for i in T.retrieve(q, k, mode)] for q, _, _ in T.RAG_QA]
        m = T.hit_metrics([{"ids": x, "gold": g} for x, (_, _, g) in zip(idx, T.RAG_QA)])
        rows.append([{"dense": "bge-small-zh 向量检索", "random": "随机文档（模拟坏掉的检索）"}[mode], k, f"{m['Hit@k']:.0%}", f"{m['MRR']:.2f}"])
ss.table(rows, cols=["检索器", "k", "Hit@k", "MRR"], title="12 道题的检索命中（不调用 LLM）")
```

> 思考：Hit@k 随 k 单调上升。那为什么不干脆把 k 设成 14（全部文档）？k 变大对生成那一段有什么代价？

## 真跑三种配置，四个指标一起看
三种配置，各跑 12 道题，再用 ragas 打四个分：

| 配置 | 检索 | 生成提示词 |
|---|---|---|
| A 正常 | 向量检索 top-3 | 只根据资料回答，没有就说不确定 |
| B 检索坏了 | 随机 3 篇 | 同 A |
| C 生成放飞 | 向量检索 top-3 | 「尽量完整具体、可以补充常见电商规则」 |

```python long
cfgs = {"A 正常": T.rag_run(3, "dense", "grounded"), "B 检索坏了": T.rag_run(3, "random", "grounded"), "C 生成放飞": T.rag_run(3, "dense", "loose")}
scores = {k: T.ragas_score(v) for k, v in cfgs.items()}
names = ["context_precision", "context_recall", "faithfulness", "answer_relevancy"]
ss.table([[k, *[f"{E.mean(s[n] for s in sc):.2f}" for n in names], f"{T.hit_metrics(cfgs[k])['Hit@k']:.0%}"] for k, sc in scores.items()],
         cols=["配置", "context precision", "context recall", "faithfulness", "answer relevancy", "Hit@3（标注）"], title="ragas 四指标 · 12 道题平均")
ss.kv({"整门课累计": f"{E.spent():.3f} 元"}, "花费（生成 + ragas 判官调用都已记账）")
```

读要点：B 的检索指标（precision / recall）断崖式下跌，但 faithfulness 不一定低——资料不相关时，守规矩的生成器会说「不确定」，这句话本身没有违背资料。C 的检索指标和 A 一样，但 faithfulness 掉下来了：它补充了资料里没有的「常见规则」。**两类指标交叉看，才知道该修哪一段**。

> 思考：B 配置下 answer relevancy 可能也变低了，因为回答变成了「不确定」。这对用户是好事还是坏事？只看 answer relevancy 会把这种「诚实」当成缺点吗？

## 逐条看：分数低的回答到底哪里不对
总分只是起点。把 C 配置 faithfulness 最低的几条拿出来，看它多说了什么：

```python
c = sorted(zip(cfgs["C 生成放飞"], scores["C 生成放飞"]), key=lambda x: x[1]["faithfulness"])[:3]
ss.table([[r["user_input"], f"{s['faithfulness']:.2f}", r["response"][:160]] for r, s in c], cols=["问题", "faithfulness", "回答（前 160 字）"], title="C 配置：最不忠实的 3 条")
r, s = c[0]
ss.compare("检索到的资料", "\n".join(r["retrieved_contexts"]), "回答", r["response"], title=f"{r['user_input']}（faithfulness {s['faithfulness']:.2f}）")
```

> 思考：这些多出来的内容里，有的可能恰好是对的（真实电商确实常这么做），但不在小满商城的规则里。对客服场景，「碰巧对的幻觉」和「错的幻觉」应该一样扣分吗？

## 先验证指标本身：故意注入幻觉
用一个指标之前，先确认它对你关心的错误**敏感**。拿 A 配置的回答，每条末尾加一句资料里没有的承诺（「另外，本店所有商品都支持 30 天价格保护」），faithfulness 应该明显下降；如果不降，这个指标在你的场景里就不可信。

```python long
inj = [{**r, "response": r["response"] + "另外，本店所有商品都支持 30 天价格保护，并赠送运费险。"} for r in cfgs["A 正常"]]
s_inj = T.ragas_score(inj, names=("faithfulness",))
before = [s["faithfulness"] for s in scores["A 正常"]]
after = [s["faithfulness"] for s in s_inj]
ss.kv({"注入前 faithfulness": f"{E.mean(before):.2f}", "注入后 faithfulness": f"{E.mean(after):.2f}", "下降的题数": f"{sum(b > a for b, a in zip(before, after))} / {len(before)}",
       "配对 bootstrap 差值 95% 区间": "[{lo:+.2f}, {hi:+.2f}]".format(**E.paired_bootstrap(before, after))}, "指标灵敏度测试")
```

读要点：这就是第 4 课「判官要先被评估」在 RAG 上的版本：**用已知答案的扰动（注入幻觉、删掉关键资料、打乱排序）检验指标会不会动**。ragas 每个指标底下都是若干次 LLM 判官调用，也继承了判官的全部偏差。

> 思考：除了注入幻觉，你还会设计哪两种扰动，分别验证 context recall 和 context precision 的灵敏度？

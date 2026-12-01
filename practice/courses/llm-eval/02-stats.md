# 2 指标与统计：一个分数能信几位
<!-- minutes: 20 -->
<!-- know: 置信区间, bootstrap, 配对检验, 聚类标准误, 最小可检测差异 MDE, pass@k 无偏估计 -->
<!-- gpu: no -->

上一课得到了一串准确率。这一课回答三个问题：一个准确率的误差有多大？两个模型的差距是不是真的？要多少题才能分出 2 个百分点的差距？最后推导 pass@k 为什么要用无偏估计。全部用上一课的真实逐题结果（读缓存），不调模型。

《Agent Harness》第 12 课用「跑三遍看最高最低」量噪声线、用配对比较去掉题目难度差异；这里给出背后的公式，并用区间代替「最高 - 最低」。参考：Anthropic 的 Evan Miller，*Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations*（2024）。

## 一个准确率的区间：Wald、Wilson、bootstrap
$n$ 道题答对 $k$ 道，$\hat p = k/n$。三种 95% 区间：

| 方法 | 公式 / 做法 | 什么时候用 |
|---|---|---|
| Wald（正态近似） | $\hat p \pm 1.96\sqrt{\hat p(1-\hat p)/n}$ | $n$ 大、$\hat p$ 不靠近 0 或 1；lm-eval 和 inspect 的 `stderr` 就是这个 |
| Wilson | 解 $\lvert \hat p - p\rvert = 1.96\sqrt{p(1-p)/n}$ 得到的 $p$ 的范围 | 小样本、接近 0/1（比如 20 题对 19 题）时更准，不会越出 [0,1] |
| bootstrap | 有放回重抽 $n$ 题、重算准确率几千次，取 2.5% 和 97.5% 分位 | 任意指标（F1、中位数延迟、加权分）都能用 |

```python
import eval_lab as E, eval_tasks as T
runs = {s: T.lmeval(["arc_easy", "mmlu_high_school_computer_science"], size=s, limit=100) for s in ("0.5b", "1.5b")}
rows = []
for s, r in runs.items():
    for t in r["results"]:
        x = T.per_item(r, t)
        k, n = int(sum(x)), len(x)
        w, wl, b = E.wald_ci(k, n), E.wilson_ci(k, n), E.bootstrap_ci(x)
        rows.append([s, t.replace("mmlu_high_school_", "mmlu_"), f"{k}/{n}", f"[{w[0]:.1%}, {w[1]:.1%}]", f"[{wl[0]:.1%}, {wl[1]:.1%}]", f"[{b[0]:.1%}, {b[1]:.1%}]"])
rows.append(["（极端例子）", "20 题对 19 题", "19/20", *[f"[{c[0]:.1%}, {c[1]:.1%}]" for c in (E.wald_ci(19, 20), E.wilson_ci(19, 20), E.bootstrap_ci([1] * 19 + [0]))]])
ss.table(rows, cols=["模型", "任务", "对/总", "Wald", "Wilson", "bootstrap"], title="上一课的真实结果，三种 95% 区间")
ss.note("重点盯最后一行「20 题对 19 题」：Wald 上界冲破 100%（非法），Wilson 和 bootstrap 留在 [0,1] 内且向左拉长；常见误读是小样本或高分场景仍照抄正态近似 ±1.96*stderr。")
```

拖动滑块改题量 $n$，看区间半宽怎么随真实准确率 $p$ 变化：

```python
import math
def width(n):
    ps = [i / 20 for i in range(1, 20)]
    wald = [(p, 1.96 * math.sqrt(p * (1 - p) / n)) for p in ps]
    wil = [(p, (E.wilson_ci(round(p * n), n)[1] - E.wilson_ci(round(p * n), n)[0]) / 2) for p in ps]
    return {"Wald 半宽": wald, "Wilson 半宽": wil}, f"n={n}：p=50% 时半宽 ±{1.96 * math.sqrt(0.25 / n):.1%}；要减半需要 {4 * n} 题"
ss.sweep(width, [20, 50, 100, 200, 500, 1000, 3000], param="题量 n", title="95% 区间半宽 vs 真实准确率", x="真实准确率 p", y="区间半宽", start=100)
ss.note("把滑块从 n=100 拖到 n=400：误差半宽只缩了一半（遵循 1/√n 规律）；常见误读是以为 100 题上差 3–5 个百分点就足以宣布新版本胜出。")
```

读要点：半宽和 $1/\sqrt n$ 成正比——题量翻 4 倍，误差才减半。100 题、准确率 50% 附近时约 ±10 个百分点，这就是为什么上一课说 100 题上差 5 个点「看不出差别」。

> 思考：一个 benchmark 有 1 万题，报告精确到小数点后两位（比如 71.43%）。按 Wald 公式，第二位小数有意义吗？

## 配对比较：同一批题上比两个模型
举个具体数字例子：假设 100 道题里有 60 道简单题（A 和 B 全对）、30 道难题（A 和 B 全错），剩下 10 道分歧题里 B 对了 9 道、A 只对了 1 道（总分 69% vs 61%）。如果把它们当成两次独立抽样，各自 95% 区间半宽约 ±9%，两个区间严重重叠，你会误以为「分不出高下」；但把同一批题逐题配对后，90 道打平的题互相抵消，只看分歧题上的 9 比 1，立刻就能断定 B 显著更强。

两个模型答的是**同一批题**。如果分别算区间再看是否重叠，就忽略了「难题两个模型都错、易题都对」这种相关性。配对做法只看逐题差 $d_i = b_i - a_i$：

$$\mathrm{Var}(\bar b - \bar a) = \frac{\mathrm{Var}(a) + \mathrm{Var}(b) - 2\,\mathrm{Cov}(a, b)}{n}$$

两个模型在题目上越相关（Cov 越大），配对的方差越小。对 0/1 结果，精确检验是 **McNemar**：只看「一个对一个错」的题，检验两种不一致的次数是否对称。

```python
rows = []
for t in runs["0.5b"]["results"]:
    a, b = T.per_item(runs["0.5b"], t), T.per_item(runs["1.5b"], t)
    n = len(a)
    se_unpaired = math.sqrt(E.naive_se(a) ** 2 + E.naive_se(b) ** 2)
    pb, mc = E.paired_bootstrap(a, b), E.mcnemar(a, b)
    rho = sum((x - E.mean(a)) * (y - E.mean(b)) for x, y in zip(a, b)) / (n - 1) / max(1e-9, E.naive_se(a) * E.naive_se(b) * n)
    rows.append([t.replace("mmlu_high_school_", "mmlu_"), f"{pb['diff']:+.1%}", f"±{1.96 * se_unpaired:.1%}", f"[{pb['lo']:+.1%}, {pb['hi']:+.1%}]",
                 f"{mc['A错B对']} / {mc['A对B错']}", f"{mc['p']:.3f}", f"{rho:.2f}"])
ss.table(rows, cols=["任务", "1.5B − 0.5B", "不配对区间半宽", "配对 bootstrap 95% 区间", "McNemar 不一致（0.5B错1.5B对 / 反之）", "McNemar p", "逐题相关系数"],
         title="同一批 100 题：1.5B 真的比 0.5B 好吗")
ss.note("对照「不配对区间半宽」和「配对 bootstrap 95% 区间」以及「McNemar p」：只要配对区间跨过 0 或 p > 0.05，就不能断定显著更强；常见误读是拿两个模型各自的置信区间是否重叠来判断显著性，那样会过于保守。")
```

**动手改一改**（纯本地计算，零花费，1 秒出结果）：
- **改动**：在本格末尾临时加两行，把 `b` 换成只比 `a` 多对 4 题、但同对同错完全一致的合成序列（`a2 = [1]*70 + [0]*30; b2 = [1]*74 + [0]*26; ss.kv({"配对 p": f"{E.mcnemar(a2, b2)['p']:.3f}", "不配对半宽": f"±{1.96*math.sqrt(E.naive_se(a2)**2+E.naive_se(b2)**2):.1%}"})`)。
- **预期**：不配对半宽高达 ±12%，看似毫无希望；但因为逐题高度相关且分歧全偏向 B，配对检验会灵敏得多。
- **说明**：同一批题上做配对比较能把「题目本身难易」带来的方差消掉，是评估里最廉价的提效手段。

读要点：配对区间比不配对的窄，窄多少取决于逐题相关系数。McNemar 的 $p$ 只由「不一致的题」决定——两个模型都对、都错的题对「谁更好」不提供信息。

> 思考：如果两个模型逐题相关系数接近 1（几乎同对同错），但总分差了 3 个点，McNemar 会怎么判？这种情况在实践中对应什么（提示：同一模型的两个相邻 checkpoint）？

## 题目不独立时：聚类标准误
上面都假设题目彼此独立。但很多评估集的题是**成簇**的：同一篇文章下的 5 道阅读题、同一个代码仓库的 10 个 issue、第 3 课里同一道题跑的 4 个 epoch。簇内结果相关，naive 标准误会**低估**误差。Miller（2024）给的修正是聚类稳健标准误：同一簇内的残差先求和再平方。

拖动簇内相关（ICC）看低估有多严重（模拟 50 个簇 × 每簇 8 题，重复 400 次看真实波动）：

```python
import random
def cluster_demo(icc):
    rng = random.Random(0)
    pts_naive, pts_cl, pts_true = [], [], []
    for size in [1, 2, 4, 8, 16]:
        means, nses, cses = [], [], []
        for rep in range(300):
            xs, cs = [], []
            for c in range(400 // size):
                pc = min(0.99, max(0.01, 0.6 + rng.gauss(0, math.sqrt(icc * 0.24))))
                for _ in range(size):
                    xs.append(1.0 if rng.random() < pc else 0.0); cs.append(c)
            means.append(E.mean(xs)); nses.append(E.naive_se(xs)); cses.append(E.cluster_se(xs, cs))
        true = math.sqrt(sum((m - E.mean(means)) ** 2 for m in means) / (len(means) - 1))
        pts_true.append((size, true)); pts_naive.append((size, E.mean(nses))); pts_cl.append((size, E.mean(cses)))
    return {"真实标准误（重复实验）": pts_true, "naive 标准误": pts_naive, "聚类标准误": pts_cl}, f"ICC={icc}：每簇 16 题时 naive 低估约 {pts_true[-1][1] / pts_naive[-1][1]:.1f} 倍"
ss.sweep(cluster_demo, [0.0, 0.1, 0.3, 0.6], param="簇内相关 ICC", title="总题量 400 不变，每簇题数越多，naive 标准误低估越严重", x="每簇题数", y="标准误", start=0.3)
ss.note("把 ICC 拖到 0.3 或 0.6，盯「naive 标准误」和「真实标准误」之间的缺口：簇越大低估越惨，而「聚类标准误」几乎贴着真值走；常见误读是把同一会话/同一文档下的多题或多次 epoch 当成独立样本。")
```

读要点：总题量相同，但如果是 25 篇文章 × 16 题，有效样本量远小于 400。多 epoch 也是一样——4 个 epoch 不是 4 倍的样本，正确做法是先按题平均（inspect 的 `mean` reducer 就是这么做的），再在题之间算标准误。

> 思考：你的客服评估集有 300 条，其实来自 60 个用户会话、每个会话 5 轮。报告标准误时，簇应该怎么定义？

## 要多少题：最小可检测差异
精度只有 ±50 克的厨房秤，不可能称出两个苹果相差 5 克。评估集也一样：100 道题本身的随机波动就有将近 ±9%，你想在 100 题上验证「新提示词提升了 2%」，就像拿粗秤量几克，纯属白忙活。**最小可检测差异（MDE）**就是在动工前先算清「这把尺子最细能看清多大的真差距」。

做实验前先算：在显著性 5%、功效 80%（有 80% 的把握发现真实存在的差异）下，能检测出的最小差距（MDE）是

$$\text{MDE} \approx (z_{0.975} + z_{0.8}) \sqrt{\frac{2p(1-p)(1-\rho)}{n}} = 2.8\sqrt{\frac{2p(1-p)(1-\rho)}{n}}$$

$\rho$ 是配对时两个模型逐题结果的相关系数。不配对就是 $\rho=0$。

```python
def mde_curve(rho):
    ns = [50, 100, 200, 400, 800, 1600, 3200]
    return ({"不配对": [(n, E.mde(0.7, n)) for n in ns], f"配对（ρ={rho}）": [(n, E.mde(0.7, n, paired_rho=rho)) for n in ns]},
            f"基线 70%、ρ={rho}：200 题配对能检测 {E.mde(0.7, 200, paired_rho=rho):.1%}；要检测 2 个点需要约 {math.ceil(2.8 ** 2 * 2 * 0.21 * (1 - rho) / 0.02 ** 2)} 题")
ss.sweep(mde_curve, [0.0, 0.3, 0.5, 0.7, 0.9], param="逐题相关 ρ", title="最小可检测差异 vs 题量（基线准确率 70%）", x="题量 n", y="MDE", start=0.5)
ss.table([[f"{d:.0%}", math.ceil(2.8 ** 2 * 2 * 0.21 / d ** 2), math.ceil(2.8 ** 2 * 2 * 0.21 * 0.5 / d ** 2)] for d in (0.10, 0.05, 0.02, 0.01)],
         cols=["想检测的差距", "不配对需要的题数", "配对（ρ=0.5）需要的题数"], title="基线 70% 时的样本量速查")
ss.note("盯「2%」和「1%」两行：即使配对（ρ=0.5），想稳稳检出 1 个百分点的提升也需要超过 1.6 万题；常见误读是拿几百题的小评测集去追 0.5% 的微弱涨幅。")
```

读要点：想分出 1 个百分点的差距，即使配对也要上万题。所以产品评估里常见的做法是：**先定 MDE，再定题量**；题量受限时，就接受「只能发现 5 个点以上的差异」，并在报告里写明。

> 思考：你的评估集只有 150 题，基线 80%。新 prompt 在上面高了 3 个点。你会怎么向团队汇报这个结果？

## pass@k：为什么要无偏估计
先感受一对反差极大的指标：假设一个模型单次成功率是 **80%**。如果允许它生成 5 次、只要有 1 次跑通就行（**`pass@5`**），成功率高达 $1 - 0.2^5 = 99.97\%$，几乎百发百中；但如果这是一个线上客服 Agent，必须连续 5 次**全部**办对不能失手（**`pass^5`**），成功率会暴跌到 $0.8^5 = 32.8\%$。前者量「能不能撞对一次」，后者量「能不能每次都稳」。

代码题常报 pass@k：生成 $k$ 个答案、至少一个通过的概率。朴素做法是先估单次通过率 $\hat p = c/n$，再算 $1-(1-\hat p)^k$；但 $1-(1-p)^k$ 是 $p$ 的凹函数，代入估计值会**系统性高估或低估**（比如难题真实 $p=10\%$，只抽 5 次时经常 $c=0$ 直接算成 0%）。HumanEval 论文（Chen 等 2021）的无偏估计：每题生成 $n \ge k$ 个、通过 $c$ 个，

$$\text{pass@}k = \mathbb{E}\left[1 - \binom{n-c}{k} \Big/ \binom{n}{k}\right]$$

它等于「从这 $n$ 个里不放回地抽 $k$ 个、至少一个通过」的概率。对偶的 **pass^k**（τ-bench）是「抽 $k$ 个全部通过」：$\binom{c}{k}/\binom{n}{k}$。

```python
def bias(k):
    rng = random.Random(1)
    ps = [0.02, 0.05, 0.1, 0.2, 0.4, 0.6]
    true, naive, unb = [], [], []
    for p in ps:
        nv, ub = [], []
        for _ in range(3000):
            c = sum(rng.random() < p for _ in range(10))
            nv.append(1 - (1 - c / 10) ** k); ub.append(E.pass_at_k(10, c, k))
        true.append((p, 1 - (1 - p) ** k)); naive.append((p, E.mean(nv))); unb.append((p, E.mean(ub)))
    return {"真值 1-(1-p)^k": true, "朴素 1-(1-ĉ/n)^k": naive, "无偏估计（Chen 2021）": unb}, f"每题 n=10 个样本、k={k}：朴素估计在 p=5% 时偏差 {naive[1][1] - true[1][1]:+.3f}，无偏估计偏差 {unb[1][1] - true[1][1]:+.3f}"
ss.sweep(bias, [1, 2, 5, 10], param="k", title="pass@k 的两种估计（每题采样 n=10，重复 3000 次取平均）", x="单次通过率 p", y="pass@k 估计的期望", start=5)
E.src(E.pass_at_k, title="eval_lab.py：pass@k 无偏估计（和 inspect 的 pass_at reducer 同一个公式）")
ss.note("把 k 拖到 5 或 10，盯低 p 区域「朴素估计」相对「真值」的下偏，而「无偏估计」与真值重合；常见误读是直接把单次通过率 ĉ/n 代入 1-(1-p)^k，在难题上会系统性算歪。")
```

读要点：$k=1$ 时两者相同；$k$ 越大、$p$ 越小，朴素估计偏差越大。inspect 的 `pass_at_k` reducer（第 3 课用过）和 HumanEval 官方代码都用无偏公式；第 5 课在真实代码题上用它，第 7 课用 pass^k 衡量 Agent 稳定性。

> 思考：无偏估计要求每题采样 $n \ge k$ 次。如果预算只够每题采样 5 次，却想报 pass@10，你会怎么办？

### 对照与防坑：小实验 vs 工业界落地
| 维度 | 课程小实验 | 工业界大规模评测落地 | 常见坑 |
|---|---|---|---|
| 显著性与多重比较 | 一次只比 2 个模型 | 同时比 10 个 prompt / 模型并挑最高分 | 多次检验不做校正（Bonferroni / FDR），靠采样方差「挑」出假冠军 |
| 聚类结构 | 模拟单层簇结构 | 多轮对话、同仓库多 issue、同题多 epoch 嵌套 | 忽略聚类相关性直接算 naive stderr，把不显著的噪音报成显著提升 |
| 采样方差 | 固定 seed 重现单次采样 | 温度 > 0 时每次跑分都在抖动 | CI 门禁阈值卡得比 MDE 还窄，导致正常 PR 频繁误报红灯 |

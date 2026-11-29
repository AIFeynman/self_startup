# 2 GEPA 核心算法：帕累托支配剪枝与频次加权采样
<!-- minutes: 18 -->
<!-- know: GEPA 反思式进化, 帕累托前沿 Pareto Frontier, 支配剪枝 is_dominated, 候选选择策略 -->

这一课我们像 `verl-rl` 拆解 GAE/GRPO 一样，把 **GEPA 论文最核心的算法**彻底拆开：
1. 读 `gepa.gepa_utils` 里的真实源码；
2. **从零手写** `is_dominated`、`remove_dominated_programs`、`select_program_candidate_from_pareto_front`，并与 `gepa` 库逐项核对 **100% 等价**；
3. 对比 GEPA 内置的 **4 种选择策略**（`pareto` / `current_best` / `epsilon_greedy` / `top_k_pareto`）和 **4 种前沿定义**（`instance` / `objective` / `hybrid` / `cartesian`）。

## 一、读真实源码：GEPA 的实例级帕累托支配（Set-Cover 剪枝）
很多人以为「帕累托前沿」只是二维散点图上画条折线。但在 **实例级前沿（Instance Frontier）** 里，验证集有 $M$ 道题，每道题 $k \in \{1,\dots,M\}$ 都有一个「在这道题上拿到历史最高分的候选集合」$F_k$。

GEPA 定义：**如果候选 $y$ 守擂成功的每一道题 $k$（即 $y \in F_k$），都至少存在另一个未被淘汰的候选 $z \in F_k$ 与它并列最高，那么 $y$ 是冗余的（`is_dominated(y) == True`）！** 而且剪枝按**总平均分从低到高**依次检查，确保先删弱的冗余候选，留下最强、最互补的「极小覆盖集（Dominator Set）」。

直接读 `gepa.gepa_utils` 的真实源码：

```python
import evo_lab as L
import gepa.gepa_utils as gu

L.src(gu.is_dominated, title="gepa.gepa_utils.is_dominated（实例前沿支配判定）")
L.src(gu.remove_dominated_programs, title="gepa.gepa_utils.remove_dominated_programs（按总分升序剪枝）", max_lines=35)
```

## 二、从零手写并验证：手写版 vs `gepa` 官方版 100% 对齐
构造 5 个候选在 6 道验证题上的得分矩阵，包含：
- `P0`（全能但平庸：每题 0.6）
- `P1`（题 0,1,2 满分，题 3,4,5 差）
- `P2`（题 3,4 满分，其余差）
- `P3`（题 0,1 和 P1 并列满分，但总分比 P1 低 → **应被 P1 支配剪掉！**）
- `P4`（只在极难题 5 上拿 0.9 独领风骚，总分很低 → **绝不能被剪掉！**）

我们手写整套「构建实例前沿 → 支配剪枝 → 频次加权采样分布」，然后和 `gepa.gepa_utils` 的真实函数比对：

```python
import random
import gepa.gepa_utils as gu

# 5 个候选 × 6 道验证题的得分矩阵
S = {
    0: [0.6, 0.6, 0.6, 0.6, 0.6, 0.6],  # P0: 中庸平均 0.60（但没有任何一道题是最高！）
    1: [1.0, 1.0, 1.0, 0.2, 0.2, 0.2],  # P1: 题 0,1,2 专家，平均 0.60
    2: [0.2, 0.2, 0.2, 1.0, 1.0, 0.2],  # P2: 题 3,4 专家，平均 0.47
    3: [1.0, 1.0, 0.1, 0.1, 0.1, 0.1],  # P3: 题 0,1 并列第一，但全被 P1 覆盖且总分更低（冗余！）
    4: [0.1, 0.1, 0.1, 0.1, 0.1, 0.9],  # P4: 题 5 唯一专家，总分仅 0.23（绝不能丢！）
}
agg = [round(sum(S[p]) / 6, 4) for p in range(5)]

# 1. 构建每道题的前沿集合 F_k
front = {}
for k in range(6):
    mx = max(S[p][k] for p in S)
    front[k] = {p for p in S if S[p][k] == mx}

# 2. 手写支配剪枝（与 gepa 完全一致的算法）
def my_remove_dominated(front_map, scores):
    progs = sorted({p for f in front_map.values() for p in f}, key=lambda p: scores[p])
    dom = set()
    changed = True
    while changed:
        changed = False
        for y in progs:
            if y in dom:
                continue
            alive = set(progs) - {y} - dom
            y_fronts = [f for f in front_map.values() if y in f]
            if all(any(o in alive for o in f) for f in y_fronts):
                dom.add(y)
                changed = True
                break
    return {k: f - dom for k, f in front_map.items()}, dom

my_clean, my_dom = my_remove_dominated(front, agg)
gepa_clean = gu.remove_dominated_programs(front, scores=agg)
gepa_doms = sorted(gu.find_dominator_programs(front, agg))

# 3. 统计频次加权采样概率（守擂题数越多，被选中繁殖的概率越大）
freq = {}
for f in gepa_clean.values():
    for p in f:
        freq[p] = freq.get(p, 0) + 1
tot = sum(freq.values())

ss.table([
    [f"P{p}", f"{agg[p]:.2f}", str([k for k in range(6) if p in front[k]]),
     "✗ 被剪枝" if p in my_dom else ("✓ 守擂精英" if p in freq else "✗ 未上前沿"),
     f"{freq.get(p, 0)}/{tot} ({freq.get(p, 0)/tot:.1%})" if p in freq else "0%"]
    for p in range(5)
], cols=["候选", "平均分", "原始最高分题号", "剪枝后状态", "GEPA 采样概率"],
   title=f"手写版 vs gepa 官方一致={my_clean == gepa_clean} · 存活精英={gepa_doms}")
```

仔细看这张表，这就是 GEPA 甩开贪心爬山的全部秘密：
- **`P0`（平均分 0.60 并列第一）**：因为每一道题都有比它更强的专家，它**根本没上前沿**（采样概率 0%）；
- **`P3`（和 P1 在题 0,1 并列满分）**：因为 P1 覆盖了它的全部守擂题且总分更高，被 `is_dominated` **精准剪掉**；
- **`P4`（总分只有 0.23 全场最低！）**：因为它是难题 5 的**唯一守擂者**，不仅被活生生保留下来，还拿到 `1/6 = 16.7%` 的繁殖机会——后续再用第 3 课的 Merge 把 P1+P2+P4 合并，就能拼出全满分模型！

> 思考：在 `my_remove_dominated` 里，为什么要先按 `scores[p]` **从小到大**排序再去检查 `is_dominated`？如果两个候选守擂题完全一样，但按从大到小排序，会剪错哪一个？

## 三、真实引擎对比：4 种选择策略 + 多目标 `frontier_type`
GEPA 的 `EngineConfig` 提供了 4 种 `candidate_selection_strategy` 和 4 种 `frontier_type`：
- `instance`：每道验证题一条前沿（适合多题型偏科）；
- `objective`：每个目标维度一条前沿（如准确率 vs 成本 vs 长度）；
- `hybrid`（默认）：同时维护实例前沿 + 目标前沿；
- `cartesian`：实例 × 目标笛卡尔积。

下面在同一批工单任务上真实运行 `gepa.optimize_anything`，对比 3 种选择策略，并用 **`ss.sweep` 滑块**调 `epsilon_greedy` 的探索率 $\varepsilon$ 看它如何在 `current_best`（$\varepsilon=0$）和均匀随机探索（$\varepsilon=1$）之间过渡：

```python
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig

def multi_branch_proposer():
    variants = [
        "退款 action=refund；VIP 设 p0 并 escalate",
        "身份证/手机号脱敏 redact_pii=True；基础查询",
        "退款 action=refund；金额>=5000 设 high 且 need_approval=True",
        "退款 action=refund；VIP 设 p0 并 escalate；身份证/手机号脱敏 redact_pii=True；金额>=5000 设 high 且 need_approval=True",
    ]
    idx = {"k": 0}
    def fn(prompt: str) -> str:
        c = variants[idx["k"] % len(variants)]
        idx["k"] += 1
        return f"```\n{c}\n```"
    return fn

rows = []
for strat in ("current_best", "epsilon_greedy", "pareto"):
    res = optimize_anything(
        seed_candidate="基础查询",
        evaluator=lambda c, example: L.eval_ticket_policy(c, example, rich_asi=True),
        dataset=L.TICKET_TRAIN,
        valset=L.TICKET_VAL,
        objective="工单多维合规",
        config=GEPAConfig(
            engine=EngineConfig(max_metric_calls=45, candidate_selection_strategy=strat, frontier_type="instance", parallel=False, display_progress_bar=False),
            reflection=ReflectionConfig(reflection_lm=multi_branch_proposer(), reflection_minibatch_size=2),
        ),
    )
    front_ids = sorted({cid for s in res.per_val_instance_best_candidates.values() for cid in s})
    rows.append([strat, len(res.candidates), len(front_ids), f"{max(res.val_aggregate_scores):.3f}", str(front_ids)])

ss.table(rows, cols=["selection_strategy", "总候选数", "前沿专家数", "最佳验证分", "前沿候选索引"], title="GEPA 三种候选选择策略实跑对比")

# 交互滑块：多目标（准确率 vs 成本）下，改变成本惩罚权重 w_cost，看标量化如何沿帕累托前沿移动
cands = [("极简直答", 0.62, 1.0), ("单步工具", 0.76, 2.2), ("反思校验", 0.84, 3.8),
         ("冗余多步(被支配)", 0.78, 5.5), ("精简Hook+反思", 0.90, 4.6), ("重型多Agent", 0.94, 9.5)]
def sweep_w(w_cost):
    pts = [(i, round(a - w_cost * (c / 10.0), 3)) for i, (_, a, c) in enumerate(cands)]
    bi = max(range(len(cands)), key=lambda i: pts[i][1])
    return ({"加权标量分 (acc - w*cost)": pts},
            f"w_cost={w_cost:.2f} → 赢家「{cands[bi][0]}」（acc={cands[bi][1]}, cost={cands[bi][2]}）；被支配解永远不可能胜出")

ss.sweep(sweep_w, [0.0, 0.1, 0.25, 0.4, 0.6], param="成本权重 w_cost",
         title="多目标优化：帕累托前沿保留整条权衡边界，标量加权每次只能看到一个点", x="候选编号 (0~5)", y="综合分", start=0.25)
```

## 读图要点
```python
ss.table([
    ["current_best → pareto", "保留总分低但在难题上独赢的专家（如 P4）", "打破单链贪心早熟收敛"],
    ["remove_dominated_programs", "删除被其他精英完全覆盖的冗余候选（如 P3）", "防止前沿无限膨胀，集中预算给互补专家"],
    ["频次加权采样", "守擂题数越多的专家被抽中繁殖概率越高", "在「利用强解」和「保留稀有专家」间自动平衡"],
    ["frontier_type='hybrid'", "同时保护单题专家和多目标权衡解", "verl / 真实 Agent 线上调优（准确率×成本）首选"],
], cols=["机制 / 参数", "直接效果", "为什么重要"], title="第 2 课速记：GEPA 帕累托引擎")
```

> 思考：帕累托前沿已经把 `P1`（题 0,1,2 专家）、`P2`（题 3,4 专家）和 `P4`（题 5 专家）都留在了种群里。但单点变异每次只能改其中一个——如何让 `P1` 和 `P2` 直接「生出一个同时继承两者长处的孩子」？下一课我们拆解 **System-Aware Merge**。

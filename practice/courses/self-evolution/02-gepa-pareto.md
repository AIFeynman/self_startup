# 2 GEPA 核心算法：帕累托支配剪枝与频次加权采样
<!-- minutes: 18 -->
<!-- know: GEPA 反思式进化, 帕累托前沿 Pareto Frontier, 支配剪枝 is_dominated, 候选选择策略 -->

这一课我们把 **GEPA 论文最核心的算法**彻底拆开：
1. 读 `gepa.gepa_utils` 里的真实源码；
2. **从零手写**支配剪枝 `my_remove_dominated`，并与 `gepa` 官方库逐项核对 **100% 等价**；
3. 对比 GEPA 内置的选择策略（`pareto` / `current_best` / `epsilon_greedy`）和多目标前沿（`instance` / `objective` / `hybrid` / `cartesian`）。

## 一、读真实源码：GEPA 的实例级帕累托支配（Set-Cover 剪枝）
先用选模型的直觉理解「支配」与「帕累托前沿」：假设有 3 个客服候选——**A（正确率 90%、延迟 200ms）**、**B（正确率 85%、延迟 100ms）**、**C（正确率 82%、延迟 250ms）**。C 在正确率和延迟两项上都打不过 A，属于**被支配（Dominated）**的冗余解，可以直接淘汰；而 A 更准、B 更快，谁也无法全面压倒谁，它们互不支配，共同组成**帕累托前沿（Pareto Frontier）**。GEPA 的**反思式变异**正是从这个前沿里按频次挑出互补父代，把它的失败日志（ASI）交给反思模型定向改出新候选，而不是只盯着单一最高分硬改。

把这套直觉从二维指标推广到验证集的 $M$ 道题，就是 **实例级前沿（Instance Frontier）**：验证集有 $M$ 道题，每道题 $k \in \{1,\dots,M\}$ 都有一个「在这道题上拿到历史最高分的候选集合」$F_k$。

GEPA 定义：**如果候选 $y$ 守擂成功的每一道题 $k$（即 $y \in F_k$），都至少存在另一个未被淘汰的候选 $z \in F_k$ 与它并列最高，那么 $y$ 是冗余的（`is_dominated(y) == True`）！** 而且剪枝按**总平均分从低到高**依次检查，确保先删弱的冗余候选，留下最强、最互补的「极小覆盖集（Dominator Set）」。

```python
import evo_lab as L
import gepa.gepa_utils as gu

L.src(gu.is_dominated, title="gepa.gepa_utils.is_dominated（实例前沿支配判定）")
L.src(gu.remove_dominated_programs, title="gepa.gepa_utils.remove_dominated_programs（按总分升序剪枝）", max_lines=35)
ss.note("重点看 remove_dominated_programs 的排序方向：先按总分从低到高遍历候选，确保两个守擂题完全相同的候选竞争时，淘汰低分、保留高分。")
```

> 思考：在实例级前沿中，如果一个候选的总平均分全场最高，但它**在任何一道题上都不是最高分**（每道题都被不同专家压过一头），它会被放进前沿吗？这对维持种群多样性有什么意义？

## 二、从零手写并验证：手写版 vs `gepa` 官方版 100% 对齐
`L.PARETO_SCORES` 构造了 5 个候选在 6 道验证题上的得分矩阵：`P0`（全能平庸，每题 0.6）、`P1`（题 0,1,2 满分）、`P2`（题 3,4 满分）、`P3`（题 0,1 和 P1 并列满分但总分更低 → 冗余）、`P4`（只在极难题 5 拿 0.9 独赢，总分仅 0.23 → 绝不能丢）。下面手写核心剪枝循环并与 `gepa` 官方函数逐项核对：

```python
import evo_lab as L
import gepa.gepa_utils as gu

S = L.PARETO_SCORES
agg = [round(sum(S[p]) / 6, 4) for p in range(5)]
front = {k: {p for p in S if S[p][k] == max(S[q][k] for q in S)} for k in range(6)}

def my_remove_dominated(front_map, scores):
    progs = sorted({p for f in front_map.values() for p in f}, key=lambda p: scores[p])
    dom, changed = set(), True
    while changed:
        changed = False
        for y in progs:
            if y in dom: continue
            alive = set(progs) - {y} - dom
            if all(any(o in alive for o in f) for f in front_map.values() if y in f):
                dom.add(y); changed = True; break
    return {k: f - dom for k, f in front_map.items()}, dom

my_clean, my_dom = my_remove_dominated(front, agg)
gepa_clean = gu.remove_dominated_programs(front, scores=agg)
rows = L.format_pareto_rows(S, front, my_dom, gepa_clean)
ss.table(rows, cols=["候选", "平均分", "原始最高分题号", "剪枝后状态", "GEPA 采样概率"],
         title=f"手写版 vs gepa 官方一致={my_clean == gepa_clean} · 存活精英={sorted(gu.find_dominator_programs(front, agg))}")
ss.note("盯住 P0、P3 和 P4：P0 平均分并列第一却未上前沿；P3 被 P1 精准剪掉；总分最低的 P4 凭难题 5 独赢拿到 16.7% 繁殖机会。")
```

**动手改一改**：把 `my_remove_dominated` 中的 `sorted(..., key=lambda p: scores[p])` 加上 `reverse=True`（改为从高到低排序）→ **预期**：如果两个候选守擂题完全一致，高分者反而会被低分者覆盖并剪掉 → **说明**：升序检查是保证「去弱留强」的必要条件。

> 思考：在 `my_remove_dominated` 里，为什么要先按 `scores[p]` **从小到大**排序再去检查 `is_dominated`？如果两个候选守擂题完全一样，但按从大到小排序，会剪错哪一个？

## 三、真实引擎对比：4 种选择策略与 4 种前沿定义
下表拉通 GEPA `EngineConfig` 提供的 4 种 `candidate_selection_strategy` 和 4 种 `frontier_type`：

| 配置维度 | 可选值 | 核心机制 | 适用场景与权衡 |
| :--- | :--- | :--- | :--- |
| **选择策略** | `current_best` | 永远选当前总分最高者变异 | 单峰简单任务收敛快，多题型极易早熟卡死 |
| **选择策略** | `epsilon_greedy` | $1-\varepsilon$ 选最高分，$\varepsilon$ 随机探索 | 比纯贪心稳，但随机探索不区分冗余解与互补专家 |
| **选择策略** | `pareto`（默认） | 在剪枝后帕累托前沿按守擂频次加权采样 | 兼顾「利用强解」与「保护稀有专家」，多分支首选 |
| **选择策略** | `top_k_pareto` | 仅在前沿中取总分前 $k$ 名采样 | 验证集极大、前沿过宽时控制探索发散 |
| **前沿类型** | `instance` / `objective` / `hybrid` / `cartesian` | 按单题 / 按多目标（准确率×成本）/ 两者合并 / 笛卡尔积 | 线上 Agent 兼顾准确率与成本时首选 `hybrid` |

下面在工单任务上真实运行 `gepa.optimize_anything` 对比 3 种选择策略：

```python
import evo_lab as L
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig

rows = []
for strat in ("current_best", "epsilon_greedy", "pareto"):
    res = optimize_anything(
        seed_candidate="基础查询",
        evaluator=lambda c, example: L.eval_ticket_policy(c, example, rich_asi=True),
        dataset=L.TICKET_TRAIN, valset=L.TICKET_VAL, objective="工单多维合规",
        config=GEPAConfig(
            engine=EngineConfig(max_metric_calls=45, candidate_selection_strategy=strat, frontier_type="instance", parallel=False, display_progress_bar=False),
            reflection=ReflectionConfig(reflection_lm=L.make_ticket_branch_proposer(), reflection_minibatch_size=2),
        ),
    )
    front_ids = sorted({cid for s in res.per_val_instance_best_candidates.values() for cid in s})
    rows.append([strat, len(res.candidates), len(front_ids), f"{max(res.val_aggregate_scores):.3f}", str(front_ids)])

ss.table(rows, cols=["selection_strategy", "总候选数", "前沿专家数", "最佳验证分", "前沿候选索引"], title="GEPA 三种候选选择策略实跑对比")
ss.note("对比「前沿专家数」与「最佳验证分」：pareto 策略在预算相同时持续维护多个互补分支，避免像 current_best 一样把全部算力押在单一早期解上。")
```

再用交互滑块看多目标（准确率 vs 成本）下，改变成本惩罚权重 $w_{\text{cost}}$ 时，标量化如何沿帕累托前沿移动：

```python
import evo_lab as L

ss.sweep(
    L.multi_obj_weight_sweep,
    [0.0, 0.1, 0.25, 0.4, 0.6],
    param="成本权重 w_cost",
    title="多目标优化：帕累托前沿保留整条权衡边界，标量加权每次只能看到一个点",
    x="候选编号 (0~5)",
    y="综合分",
    start=0.25,
)
ss.note("无论怎么拖动成本权重 w_cost，编号 3 的「冗余多步(被支配)」永远拿不到第一；而帕累托前沿一次保留整条边界，业务切档时无需重新进化。")
```

> 思考：为什么在多目标场景（准确率 vs 延迟/成本）下，直接把两个目标拼成一个固定加权公式 `acc - 0.25 * cost` 去跑进化，往往不如用 `frontier_type="hybrid"` 保留整条帕累托前沿？

## 四、对照与防坑：小实验 vs 工业界大规模前沿管理
| 风险点 | 课程小实验（6 道验证题） | 工业界大规模验证集（500–5000 题） | 工程防线 |
| :--- | :--- | :--- | :--- |
| **前沿膨胀** | 最多 3–4 个专家 | 几十上百个偏科候选占满前沿，稀释采样预算 | 必开 `remove_dominated_programs` + 必要时切 `top_k_pareto` |
| **噪声制造假专家** | 确定性打分，无噪声 | 单题随机抖动让弱候选偶发拿高分霸占前沿 | 验证集采用低温/多次平均，或按任务簇（cluster）建前沿 |
| **只保留不合并** | P1/P2/P4 各自存活 | 互补专家长期分裂，没人把长处合到一起 | 必须配合第 3 课的 **System-Aware Merge** |

> 思考：帕累托前沿已经把 `P1`（题 0,1,2 专家）、`P2`（题 3,4 专家）和 `P4`（题 5 专家）都留在了种群里。但单点变异每次只能改其中一个——如何让 `P1` 和 `P2` 直接「生出一个同时继承两者长处的孩子」？下一课我们拆解 **System-Aware Merge**。

# 3 系统感知交叉（Merge）：谱系树 LCA 与多模块联合进化
<!-- minutes: 15 -->
<!-- know: System-Aware Merge, 谱系树 LCA, 三方合并 3-way merge, round_robin -->

在复杂 Agent 系统里（例如 `planner` + `tool_router` + `checker` 三个模块），帕累托前沿上往往同时存在两个「偏科孩子」。举个具体例子：假设初始退款 Agent `A` 写着「路由：全转人工；脱敏：不遮手机号」——分支 `P1` 改好了路由（「小额自动退」），没动脱敏；分支 `P2` 改好了脱敏（「手机号打码」），没动路由。

如果丢掉共同起点 `A`、直接把 `P1` 和 `P2` 硬拼在一起，面对 `P1` 的「不遮手机号」和 `P2` 的「手机号打码」，系统根本分不清谁是新改的、谁是旧遗留，强行拼接要么覆盖掉好改动、要么两条规则当场冲突；用 LLM 重写又贵又容易揉丢细节。GEPA 的 **System-Aware Merge** 做的本质上是 **Git 风格的三方合并（3-way Merge）**：沿着候选谱系 DAG 找回最近公共祖先 `A`，一眼认出 `P1` 动了路由、`P2` 动了脱敏，零 LLM 成本无损合成「小额自动退 + 手机号打码」的全能版本！

## 一、读真实源码：`does_triplet_have_desirable_predictors` 与三方合并规则
对每个模块 $m$，三方合并决策规则非常清晰：

| 父代相对祖先 $A$ 的改动情况 | 合并结果 `child[m]` | 原因与风险 |
| :--- | :--- | :--- |
| $P_1[m] = A[m]$ 且 $P_2[m] \ne A[m]$ | 继承 **$P_2[m]$** | 仅 $P_2$ 进化了该模块，无损吸收 |
| $P_2[m] = A[m]$ 且 $P_1[m] \ne A[m]$ | 继承 **$P_1[m]$** | 仅 $P_1$ 进化了该模块，无损吸收 |
| $P_1[m] = P_2[m]$（均未改或改得相同） | 任取其一 | 无冲突 |
| $P_1[m] \ne A[m]$ 且 $P_2[m] \ne A[m]$ 且 $P_1[m] \ne P_2[m]$ | 取总分更高者（或跳过/LLM 消解） | 模块冲突，需靠重叠验证子集验分防回归 |

直接读 `gepa.proposer.merge` 里的真实判别源码：

```python
import evo_lab as L
import gepa.proposer.merge as mg

L.src(mg.does_triplet_have_desirable_predictors, title="gepa.proposer.merge.does_triplet_have_desirable_predictors（互补模块判定）")
L.src(mg.find_common_ancestor_pair, title="gepa.proposer.merge.find_common_ancestor_pair（谱系树找公共祖先）", max_lines=45)
ss.note("重点看 does_triplet_have_desirable_predictors：只有当 P1 和 P2 各自在「不同模块」上偏离了公共祖先 A 时，才值得触发零 LLM 成本的三方合并。")
```

> 思考：为什么 GEPA 必须沿着谱系树找**公共祖先 $A$** 来做 3-way Merge，而不能直接把任意两个高分候选 $P_1, P_2$ 的模块两两拼在一起？

## 二、手写谱系树三方合并，并与 `gepa` 核对
使用 `L.MERGE_CANDS` 的 5 节点谱系树（`P0` 祖先；`P1` 改 `action`；`P2` 改 `pii`；`P3` 从 `P1` 改 `approval`；`P4` 也只改 `action`），手写 `merge_3way` 并调用 `mg.does_triplet_have_desirable_predictors` 验证：

```python
import evo_lab as L
import gepa.proposer.merge as mg

cands = L.MERGE_CANDS

def merge_3way(anc_id, p1_id, p2_id):
    anc, p1, p2 = cands[anc_id], cands[p1_id], cands[p2_id]
    child, sources = {}, {}
    for m in anc:
        if p1[m] == anc[m] and p2[m] != anc[m]:
            child[m], sources[m] = p2[m], f"P{p2_id}"
        elif p2[m] == anc[m] and p1[m] != anc[m]:
            child[m], sources[m] = p1[m], f"P{p1_id}"
        else:
            child[m], sources[m] = p1[m], f"P{p1_id}(同/冲突)"
    return child, sources

rows = []
for (a, i, j) in [(0, 1, 2), (0, 2, 3), (0, 1, 4)]:
    ok = mg.does_triplet_have_desirable_predictors(cands, a, i, j)
    child, src_map = merge_3way(a, i, j)
    rows.append([f"Anc=P{a}, P{i}×P{j}", "✓ 可互补合并" if ok else "✗ 无互补模块", str(src_map), str(child)])

ss.table(rows, cols=["三元组", "gepa 官方判定", "各模块继承来源", "合并后新候选"], title="System-Aware Merge 三方合并对照")
ss.note("看最后一行 P1×P4：两者都只改了 action，官方判定直接返回 False 跳过；而 P2×P3 零 LLM 成本无损合成了 3/3 全满分版本。")
```

> 思考：为什么 GEPA 要求合并后的新候选必须先在两个父代的**重叠验证子集（`merge_val_overlap_floor`）**上打赢两个父代，才允许进入种群？如果直接跳过这个门槛会怎样？

## 三、真实 `gepa.optimize_anything` 消融：`use_merge=False` vs `MergeConfig`
先看多模块联合进化的 3 个核心超参：

| 参数 | 所属配置 | 典型值 | 调大 / 调小的工程影响 |
| :--- | :--- | :--- | :--- |
| `module_selector` | `ReflectionConfig` | `"round_robin"` / `"all"` | `round_robin` 每次只改 1 个模块，归因清晰；`all` 一次全改，易互相污染 |
| `max_merge_invocations` | `MergeConfig` | `3 ~ 10` | 最多尝试几次 Merge；太小错过合体机会，太大占满评测预算 |
| `merge_val_overlap_floor` | `MergeConfig` | `2 ~ 5` | 两父代至少共同测过多少验证题才允许合并；太小易碰运气，太大难触发 |

下面在 3 模块工单系统上用真实 GEPA 跑两组对比（关闭 Merge vs 开启 `MergeConfig`）：

```python
import evo_lab as L
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig, MergeConfig

curves, summary = {}, []
for label, mcfg in (
    ("单点变异 (use_merge=False)", None),
    ("变异 + Merge (MergeConfig)", MergeConfig(max_merge_invocations=5, merge_val_overlap_floor=2)),
):
    r = optimize_anything(
        seed_candidate=L.SEED_3MOD, evaluator=L.eval_3mod_ticket,
        dataset=L.TICKET_TRAIN, valset=L.TICKET_VAL, objective="联合进化 3 模块合规策略",
        config=GEPAConfig(
            engine=EngineConfig(max_metric_calls=48, parallel=False, display_progress_bar=False),
            reflection=ReflectionConfig(reflection_lm=L.ticket_mod_proposer, reflection_minibatch_size=2, module_selector="round_robin"),
            merge=mcfg,
        ),
    )
    curves[label] = [(i, round(s, 3)) for i, s in enumerate(r.val_aggregate_scores)]
    summary.append([label, len(r.candidates), f"{r.val_aggregate_scores[0]:.3f}", f"{max(r.val_aggregate_scores):.3f}", r.total_metric_calls])

ss.line(curves, title="3 模块联合进化：开启 Merge 对比", x="候选代次", y="验证集平均分")
ss.table(summary, cols=["配置", "候选数", "初始分", "最佳验证分", "总评测次数"], title="GEPA Merge 消融")
ss.note("观察两条曲线在相同评测预算（48 次）下的收敛高度与速度：round_robin 让各模块独立突破，Merge 再把不同分支的成果拼成一个完整系统。")
```

再用交互滑块观察模块数量 $M$ 增大时，单线串行变异 vs 帕累托多分支 + Merge 的收敛差距：

```python
import evo_lab as L

ss.sweep(
    L.merge_scaling_sweep,
    [2, 4, 6, 8, 12],
    param="模块数量 M",
    title="模块越多，系统感知交叉（Merge）的组合加速越明显",
    x="进化轮次",
    y="模块达标率",
    start=6,
)
ss.note("把模块数 M 从 2 拖到 12：单线串行变异被模块耦合拖慢，而帕累托多分支 + Merge 的覆盖率优势越来越大。")
```

**动手改一改**：把上面实验的 `merge_val_overlap_floor=2` 改成 `10`（超过 `TICKET_VAL` 的 6 题总数）→ **预期**：Merge 永远无法满足重叠门槛，曲线退化回 `use_merge=False` → **说明**：`merge_val_overlap_floor` 必须结合验证集规模来定。

> 思考：在多模块系统里，什么时候应该用 `module_selector="round_robin"`，什么时候反而必须用 `module_selector="all"`（一次同时改两个模块）？

## 四、对照与防坑：小实验 vs 工业界多模块联合进化
| 痛点 | 课程小实验（3 个弱耦合规则模块） | 工业界多 Agent 流水线（Planner / Retriever / Verifier） | 工程防线 |
| :--- | :--- | :--- | :--- |
| **接口破坏** | 三个模块拼接为纯文本，无 schema 依赖 | `planner` 改了 JSON 字段名而 `executor` 还在读旧字段 | 3-way Merge 后必须过**集成验证子集** + JSON Schema 契约检查 |
| **模块粒度** | 3 个模块，清晰正交 | 拆太细（20 个片段）导致互相依赖；拆太粗退化为单文件 | 按**稳定 I/O 边界**拆分模块，每个模块保持独立职责 |
| **合并频率** | `max_merge_invocations=5` | 早期种群尚未分化就频繁 Merge 纯属浪费验分 | 待前沿至少积累 2–3 个互补分支后再触发 Merge |

> 思考：如果两个模块之间存在**强接口耦合**（比如 `planner` 改了输出 JSON 字段名，而 `executor` 还在读旧字段名），纯粹的 3-way Merge 把两者拼在一起后会发生什么？GEPA 的哪一步机制能拦住这种接口不兼容的后代？

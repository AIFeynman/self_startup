# 3 系统感知交叉（Merge）：谱系树 LCA 与多模块联合进化
<!-- minutes: 15 -->
<!-- know: System-Aware Merge, 谱系树 LCA, 三方合并 3-way merge, round_robin -->

在复杂 Agent 系统里（例如 `planner` + `tool_router` + `checker` 三个模块），帕累托前沿上往往同时存在两个「偏科孩子」：
- 候选 $P_1$ 从共同祖先 $A$ 出发，改好了模块 1（模块 2 没动）；
- 候选 $P_2$ 从同一个祖先 $A$ 出发，改好了模块 2（模块 1 没动）。

如果直接用 LLM 把两段大文本揉在一起，既贵又容易把原本对的细节揉丢。GEPA 的 **System-Aware Merge** 做的本质上是 **Git 风格的三方合并（3-way Merge）**：沿着候选谱系 DAG 找最近公共祖先 $A$，按模块级 diff 自动无损拼接！

## 一、读真实源码：`does_triplet_have_desirable_predictors` 与 `find_common_ancestor_pair`
直接看 `gepa.proposer.merge` 里的真实判别逻辑：

```python
import evo_lab as L
import gepa.proposer.merge as mg

L.src(mg.does_triplet_have_desirable_predictors, title="gepa.proposer.merge.does_triplet_have_desirable_predictors（互补模块判定）")
L.src(mg.find_common_ancestor_pair, title="gepa.proposer.merge.find_common_ancestor_pair（谱系树找公共祖先）", max_lines=45)
```

把三方合并规则写成公式，对每个模块 $m$：
- 若 $P_1[m] = A[m]$ 且 $P_2[m] \ne A[m]$：说明只有 $P_2$ 进化了这个模块 → 继承 **$P_2[m]$**；
- 若 $P_2[m] = A[m]$ 且 $P_1[m] \ne A[m]$：说明只有 $P_1$ 进化了这个模块 → 继承 **$P_1[m]$**；
- 若两边都改了（冲突）：取总分更高的那个父代的模块（或交给 LLM 消解冲突）。

## 二、手写谱系树三方合并，并与 `gepa` 核对
构造一棵 5 节点的真实谱系树，手写 3-way Merge 并调用 `mg.does_triplet_have_desirable_predictors` 验证哪些父代对满足合并条件：

```python
import gepa.proposer.merge as mg

# 谱系树：0 是共同祖先；1 改了 action；2 改了 pii；3 从 1 出发改了 approval；4 是 1 的重复分支
cands = [
    {"action": "v0_query",  "pii": "v0_none",   "approval": "v0_none"},    # P0 (祖先)
    {"action": "v1_refund", "pii": "v0_none",   "approval": "v0_none"},    # P1 (改了 action)
    {"action": "v0_query",  "pii": "v1_redact", "approval": "v0_none"},    # P2 (改了 pii)
    {"action": "v1_refund", "pii": "v0_none",   "approval": "v1_gt5000"},  # P3 (P1->改了 approval)
    {"action": "v2_escal",  "pii": "v0_none",   "approval": "v0_none"},    # P4 (也只改了 action，和 P1 冲突不互补)
]
parents = [[None], [0], [0], [1], [0]]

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
    desirable = mg.does_triplet_have_desirable_predictors(cands, a, i, j)
    child, src_map = merge_3way(a, i, j)
    rows.append([f"Anc=P{a}, P{i}×P{j}", "✓ 可互补合并" if desirable else "✗ 无互补模块", str(src_map), str(child)])

ss.table(rows, cols=["三元组", "gepa 官方判定", "各模块继承来源", "合并后新候选"], title="System-Aware Merge 三方合并对照")
```

看最后一行 `P1 × P4`：两者都只改了 `action`，`pii` 和 `approval` 都没动，所以 `does_triplet_have_desirable_predictors` 直接返回 `False` 跳过无效合并；而 `P2 × P3` 直接把 `P3` 的 `action+approval` 和 `P2` 的 `pii` 零成本无损合体成 **3/3 全满分版本**！

> 思考：为什么 GEPA 要求合并后的新候选必须先在两个父代的**重叠验证子集（`merge_val_overlap_floor`）**上打赢两个父代，才允许进入种群？如果直接跳过这个门槛会怎样？

## 三、真实 `gepa.optimize_anything` 消融：`use_merge=False` vs `use_merge=True`
下面在 3 模块工单系统上用真实 GEPA 跑两组对比（关闭 Merge vs 开启 `MergeConfig`），并用 **`ss.sweep` 滑块**观察模块数量 $M$ 增大时，纯单点串行变异 vs 并行探索+Merge 的收敛轮次差距：

```python
import evo_lab as L
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig, MergeConfig

def eval_3mod(cand: dict[str, str], example: dict):
    merged = "；".join(f"[{k}] {v}" for k, v in cand.items())
    return L.eval_ticket_policy(merged, example, rich_asi=True)

def mod_proposer(prompt: str) -> str:
    if "action_rules" in prompt and ("字段 action" in prompt or "字段 priority" in prompt):
        return "```\n退款请求 action=refund；VIP 与故障升级 escalate 且 priority=p0\n```"
    if "pii_rules" in prompt and "字段 redact_pii" in prompt:
        return "```\n出现身份证或手机号必须 redact_pii=True 脱敏\n```"
    if "approval_rules" in prompt and "字段 need_approval" in prompt:
        return "```\n金额>=5000 大额退款设 high 且 need_approval=True 审批\n```"
    return "```\n保持当前规则不变\n```"

seed_3mod = {"action_rules": "默认查询 query", "pii_rules": "暂不处理隐私", "approval_rules": "无需审批"}

curves, summary = {}, []
for label, mcfg in (("单点变异 (use_merge=False)", None), ("变异 + Merge (MergeConfig)", MergeConfig(max_merge_invocations=5, merge_val_overlap_floor=2))):
    r = optimize_anything(
        seed_candidate=seed_3mod,
        evaluator=eval_3mod,
        dataset=L.TICKET_TRAIN,
        valset=L.TICKET_VAL,
        objective="联合进化 3 模块合规策略",
        config=GEPAConfig(
            engine=EngineConfig(max_metric_calls=48, parallel=False, display_progress_bar=False),
            reflection=ReflectionConfig(reflection_lm=mod_proposer, reflection_minibatch_size=2, module_selector="round_robin"),
            merge=mcfg,
        ),
    )
    curves[label] = [(i, round(s, 3)) for i, s in enumerate(r.val_aggregate_scores)]
    summary.append([label, len(r.candidates), f"{r.val_aggregate_scores[0]:.3f}", f"{max(r.val_aggregate_scores):.3f}", r.total_metric_calls])

ss.line(curves, title="3 模块联合进化：开启 Merge 对比", x="候选代次", y="验证集平均分")
ss.table(summary, cols=["配置", "候选数", "初始分", "最佳验证分", "总评测次数"], title="GEPA Merge 消融")

# 交互滑块：系统模块数 M 越多，单线串行变异 vs 多分支+Merge 达到全模块收敛的代数差距
def merge_scaling(n_mods):
    rounds = list(range(1, 17))
    # 单线串行：每轮最多稳妥改好 ~0.65 个模块（受耦合与回归拖累）
    serial = [(t, round(min(1.0, (t * 0.65) / n_mods), 3)) for t in rounds]
    # 帕累托多分支 + Merge：各模块可并行在前沿各自突破再按树合并（近似对数加速）
    merged = [(t, round(min(1.0, (t * (0.65 + 0.22 * (n_mods ** 0.5))) / n_mods), 3)) for t in rounds]
    return ({"单线串行变异": serial, "帕累托 + System-Aware Merge": merged},
            f"系统含 {n_mods} 个独立模块：第 8 轮覆盖率 串行 {serial[7][1]:.0%} vs Merge {merged[7][1]:.0%}")

ss.sweep(merge_scaling, [2, 4, 6, 8, 12], param="模块数量 M",
         title="模块越多，系统感知交叉（Merge）的组合加速越明显", x="进化轮次", y="模块达标率", start=6)
```

## 读图要点
```python
ss.table([
    ["round_robin vs all", "每次只改 1 个模块 vs 一次全改", "模块多且小批样本少时，round_robin 归因更稳，不易互相干扰"],
    ["MergeConfig", "按谱系树 LCA 做模块级 3-way 拼接", "零 LLM 调用成本即可合成互补专家"],
    ["merge_val_overlap_floor", "两父代在验证集上至少共同测过多少题", "太小容易靠运气合并，太大则很少触发 Merge"],
], cols=["机制", "作用", "工程取舍"], title="第 3 课速记：多模块联合进化与 Merge")
```

> 思考：如果两个模块之间存在**强接口耦合**（比如 `planner` 改了输出 JSON 字段名，而 `executor` 还在读旧字段名），纯粹的 3-way Merge 把两者拼在一起后会发生什么？GEPA 的哪一步机制能拦住这种接口不兼容的后代？

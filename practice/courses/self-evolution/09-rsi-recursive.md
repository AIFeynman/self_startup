# 9 前沿 RSI（递归自我改进）：二阶元进化（DGM）与模型塌缩相变
<!-- minutes: 20 -->
<!-- know: 二阶递归自改进 RSI, Darwin Gödel Machine (DGM), HyperAgents, 模型塌缩 Model Collapse, 非线性 RSI Tax -->

前面 0–8 课讲的几乎都是**一阶自改进（First-Order Self-Improvement）**：用一个**固定不变的优化器**（GEPA / AutoResearch / MAP-Elites）去改进下游的 Prompt、Harness、算法或模型权重。

而 2025–2026 最前沿的 **RSI（Recursive Self-Improvement，递归自我改进）**——代表工作如 **Darwin Gödel Machine（DGM）**、**HyperAgents** 与 **Self-Harness**——研究的是更本质的问题：**能不能让系统修改「改进器自己（Meta-Improver）」，并在多代递归中避免「模型塌缩（Model Collapse）」与「RSI Tax 边际撞墙」？**

先用一张全景表分清三种递归范式：

| 范式 | 进化对象 | 更新公式 | 收益能否跨新任务泛化 | 核心瓶颈与最大风险 |
| :--- | :--- | :--- | :--- | :--- |
| **一阶自改进** | 单个任务解 $s_t$ | $s_{t+1} = \mathcal{I}(s_t, \text{ASI}_t)$ | 弱（通常绑定当前任务） | 改进器 $\mathcal{I}$ 本身不会变强 |
| **二阶 RSI（DGM / HyperAgents）** | 改进器本身 $\mathcal{I}_m$ | $\mathcal{I}_{m+1} = \text{MetaMutate}(\mathcal{I}_m, \text{MetaTrace}_m)$ | **强**（升级的是修 Bug 方法论与工具链） | 改进器自改时弱化/绕过验证器 |
| **权重多代递归自训练** | 模型参数 $\theta_g$ | $\theta_{g+1} = \text{Train}(\theta_g, \mathcal{D}_{\text{syn}}^{(g)})$ | 强（内化进权重） | 无高保真验证器过滤必然触发 **Model Collapse** |

## 一、一阶自改进 vs 二阶递归自改进（DGM / HyperAgents）
用修车打个比方：**一阶自改进**是拿同一套扳手把某辆车的发动机反复调好，换一辆坏车还得从头摸索；**二阶递归自改进（DGM / HyperAgents）**则是边修车边升级工具箱本身（给自己造出故障诊断仪和自动质检台），下次遇到从未见过的新故障，成功率也一并跃升。

我们在 `L.BUG_SUITE` 的 **8 道真实 Python 工程 Bug（4 训练 + 4 留出，全部真实 `exec` + `assert` 单测验证）** 上，跑一个 DGM 风格的二阶外循环：每代升级的不是单个补丁，而是**改进器自身的能力**（读 traceback、沉淀诊断清单、提交前单测自验）：

```python
import evo_lab as L

archive, best_imp = [L.INIT_IMPROVER], L.INIT_IMPROVER
tr0, va0 = L.eval_improver_splits(best_imp)
best_tr = tr0
rows = [[best_imp["name"], f"{tr0:.1%}", f"{va0:.1%}", "基线入库"]]
tr_curve, va_curve = [(0, tr0)], [(0, va0)]

for gen, (label, mut_fn) in enumerate(L.META_MUTATIONS, 1):
    cand_imp = mut_fn(best_imp) | {"name": label}
    tr, va = L.eval_improver_splits(cand_imp)
    if tr > best_tr:
        best_imp, best_tr = cand_imp, tr
        archive.append(cand_imp)
        dec = "✓ 进化改进器本身（入 DGM 档案库）"
    else:
        dec = "✗ 淘汰"
    rows.append([label, f"{tr:.1%}", f"{va:.1%}", dec])
    tr_curve.append((gen, tr)); va_curve.append((gen, va))

ss.table(rows, cols=["元代次（改进器版本）", "训练 Bug 修复率", "留出 Bug 修复率", "元进化决策"],
         title="二阶 RSI（DGM 机制）：进化「修 Bug 改进器本身」，在新留出 Bug 上泛化跃升")
ss.line({"改进器在训练 Bug 集修复率": tr_curve, "改进器在未见过留出 Bug 集修复率": va_curve},
        title="二阶 RSI 曲线：每代升级的是「修 Bug 的方法论与工具链」，而非单个补丁", x="元代次 (Meta-Gen)", y="平均修复率")
ss.note("盯住留出 Bug 修复率曲线：M1–M4 从未见过 B5–B8，但因为改进器自身学会了读 traceback、单测自验与通用诊断清单，留出集修复率与训练集同步飙升。")
```

> 思考：看清楚二阶 RSI（DGM / HyperAgents）为什么威力巨大——它把一次性的修 Bug 经验固化成了改进器本身的方法论。但它的最大风险是什么？（提示：如果改进器在改自己源码时，不小心把 `verify_patch` 改成了 `return True` 会发生什么？）

## 二、真实 PyTorch 实跑：多代自训练的「模型塌缩（Model Collapse）」vs「验证器过滤 RSI」
就像拿一张照片去复印，再拿复印件反复复印 5 代：第一代只是略发灰，到了第五代细微纹理（分布里的长尾/稀有样本）彻底糊成黑块。模型用自己生成的未校验输出反复训练自己也是同理——第 1 代的 10% 错觉会被第 2 代当真话放大，最终触发**模型塌缩（Model Collapse）**。*Nature (2024)* 及 2025–2026 的合成数据研究表明：**没有高保真验证器过滤的递归自训练，必然引发误差逐代放大与尾部分布消失！**

下面用真实 PyTorch MLP 在非线性分类任务上连跑 **6 代递归自训练（Gen 0 → Gen 5）**，对比路线 A（无验证器伪标签自训练）与路线 B（客观验证器过滤 + 保留原始真值锚点）：

```python
import evo_lab as L

raw_pts, ver_pts = L.run_model_collapse_sim(gens=5, seed=7)
ss.line(
    {"无验证器递归自训练（Model Collapse）": raw_pts, "验证器过滤 + 锚点（Verified RSI）": ver_pts},
    title="真实 PyTorch 6 代递归自训练：验证器决定系统是「复利起飞」还是「逐代塌缩」",
    x="递归代数 (Generation)",
    y="留出集准确率",
)
ss.table(
    [[f"Gen {g}", f"{raw_pts[g][1]:.1%}", f"{ver_pts[g][1]:.1%}", f"{ver_pts[g][1] - raw_pts[g][1]:+.1%}"] for g in range(6)],
    cols=["代数", "无验证器自训练", "验证器过滤 RSI", "差距"],
    title="6 代递归自训练留出集准确率对比",
)
ss.note("盯住「差距」列：同样从 Gen 0 的 36 条种子出发，无验证器路线逐代自我强化错标签走向塌缩，而验证器过滤 + 锚点路线实现多代复利爬升。")
```

**动手改一改**：把 `L.run_model_collapse_sim(gens=5, seed=7)` 的 `gens` 改成 `8` 再跑一次 → **预期**：两条曲线的剪刀差进一步拉大，验证器路线稳在高位，无验证器路线继续滑坡 → **说明**：递归代数越多，验证器保真度与真实锚点数据的重要性越被指数放大。

> 思考：在路线 B（Verified RSI）里，为什么除了用客观验证器过滤合成样本之外，还要每代都把**原始真值锚点数据 `X_seed`** 混回训练集？如果去掉锚点只用通过验证器的合成样本，长期会出现什么分布偏移？

## 三、交互滑块：RSI 三相动力学（起飞 / 撞墙 / 塌缩）与非线性 RSI Tax
把上面实验抽象成通用的 RSI 动力学方程，核心参数如下：

| 参数 / 相态 | 含义与阈值区间 | 系统动力学表现 | 工程启示 |
| :--- | :--- | :--- | :--- |
| **验证器保真度 $f$** | 拦住错误/作弊样本的比例（$0.5 \sim 1.0$） | $f < 0.75$ 塌缩；$f \approx 0.82$ 撞墙；$f > 0.92$ 复利起飞 | 验证器精度是 RSI 的生死线 |
| **边际递减项 $(1-q)^{1.4}$** | 越接近能力上限，每代榨出新提升越难 | 能力曲线后期自然趋平 | 警惕把算力盲目烧在最后 1% 的边际区 |
| **非线性 RSI Tax** | 每代探索与验证算力按指数增长（$1.18^g$） | 后期单位提升成本暴涨 | 必须设置早停与 ROI 熔断线 |

拖动滑块调节 **验证器保真度 $f$**，观察系统如何跨过临界点发生相变：

```python
import evo_lab as L

ss.sweep(
    L.rsi_phase_sweep,
    [0.55, 0.70, 0.82, 0.92, 0.99],
    param="验证器保真度 f",
    title="RSI 动力学相变：验证器保真度决定系统走向塌缩、撞墙还是复利起飞",
    x="递归代数",
    y="真实能力 / 归一化成本",
    start=0.92,
)
ss.note("把保真度 f 从 0.92 往下拖到 0.70 和 0.55：一旦跨过临界点，多跑递归代数不仅不能提分，反而把系统推向不可逆的递归塌缩。")
```

> 思考：看着 RSI 相变曲线里两条线（真实能力 $q_t$ vs 归一化成本），即便在 $f=0.99$ 的「复利起飞」相态下，为什么依然要在某个代数主动停下来，而不是无限递归下去？

## 四、对照与防坑：小实验 vs 工业界前沿 RSI 落地铁律
| 维度 | 课程小实验 | 工业界前沿 RSI（DGM / 合成数据飞轮） | 不可逾越的工程红线 |
| :--- | :--- | :--- | :--- |
| **二阶自改边界** | 仅允许改改进器配置字典 | 允许改 Agent 源码与工作流 | **验证器代码与评测集必须物理只读隔离**，严禁被改进器触碰 |
| **合成数据飞轮** | 300 条二维分类留出集 | 百万级代码/数学推理合成轨迹 | 必须保留高比例**客观验证过滤 + 人类/真实生产锚点数据** |
| **预算分配优先级** | 毫秒级跑 20 代 | 单代训练/评测成本数万至数百万 | 宁可把 70% 预算花在造更准的 Verifier，也不要盲目堆递归代数 |

> 思考：结合第 6 课的 AutoResearch 和本课的 RSI 相变曲线，如果一家公司想在 2026 年落地一套「能长期自己变强的 Coding Agent」，你认为最先应该重兵投入建设的是 **更强的提议者 LLM**，还是 **更高保真度的自动化沙箱验证器（Verifier）**？为什么？

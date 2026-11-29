# 0 全景：自迭代与自进化的三层版图与信息带宽原理
<!-- minutes: 15 -->
<!-- know: 自进化三层架构, 信息带宽, GEPA 反思式进化, AutoResearch Keep/Discard, OpenEvolve / AlphaEvolve, Absolute Zero (AZR) -->

这门课把大模型、Agent 与 Harness 的「自迭代、自进化」当成一门**可计算的优化与搜索工程**来拆解：不只讲概念，而是把 **GEPA**、**MIPROv2/UCB**、**ACE Playbook**、**AutoResearch**、**OpenEvolve（MAP-Elites + 岛屿模型）**、**Meta-Harness**、**Absolute Zero（AZR）** 与 **SEAL** 的核心算法逐个手写出来，并对照真实开源源码跑出中间状态、梯度/前沿与参数滑块曲线。

## 一、三层自进化架构：进化对象、搜索空间与反馈信号
所有自进化框架都可以映射到一张二维坐标：**横轴是「改动哪一层」**（Prompt/Skill → Harness/Code → Model Weights），**纵轴是「每轮评测获取多少 bit 的反馈信息」**。

```python
import evo_lab as L
import gepa
from gepa.core.engine import GEPAEngine

ss.table([
    ["Layer 1：Prompt / Skill / 记忆", "系统提示词、Few-shot、Skill、Playbook 条目", "文本离散空间", "GEPA、DSPy MIPROv2、Reflexion、ACE、OpenViking", "分钟级闭环，零权重风险", "第 1–4 课"],
    ["Layer 2：Harness / 算法代码", "PreTool/Stop Hook、工具路由、启发式/训练代码", "AST / Diff 程序空间", "GEPA optimize_anything、AutoResearch、OpenEvolve、Meta-Harness", "把经验固化成确定性程序", "第 5–7 课"],
    ["Layer 3：模型权重（Weight）", "LoRA / 全参权重（π_θ）", "连续高维参数空间 ℝ^N", "Absolute Zero (AZR)、SEAL、verl-rl (GRPO/OPD)", "突破底座推理与工具上限", "第 8 课"],
], cols=["层级", "进化对象", "搜索空间", "代表框架 / 论文", "工程定位", "课程"], title="大模型 · Agent · Harness 自进化三层架构")

ss.kv({
    "主框架 gepa 版本": getattr(gepa, "__version__", "0.1.4"),
    "核心引擎类": f"{GEPAEngine.__module__}.{GEPAEngine.__name__}",
    "实验环境": "本机 Python + gepa 0.1.4 + 平台内置 ss.llm（零外部 API Key）",
}, title="环境检查")
```

> 思考：在 `minimind` 和 `verl-rl` 里我们优化的是连续参数 $\theta \in \mathbb{R}^N$，靠反向传播拿梯度；到了 Layer 1/2，候选对象是一段文本或一段 Python 代码，**没有解析梯度 $\nabla_\theta L$**。那么优化器靠什么知道「往哪边改」？

## 二、信息带宽对比：为什么反思进化比标量 RL 省 10–35 倍采样？
假设一个系统有 $D$ 个独立约束（比如 8 条业务规则或 8 个边界条件），每次 rollout 耗时固定：
- **纯标量搜索 / 稀疏 RLVR（0/1 奖励）**：每跑一条轨迹，你只拿到 **$\le 1$ bit** 信息（「整条全对」或「至少错了一处」），在最坏情况下需要 $O(2^D)$ 或 $O(D^2)$ 次试错才能把错因逐个试出来；
- **在线蒸馏 OPD（逐 token logp）**：每条轨迹拿到 $O(T)$ 个连续浮点数，定位到出错 token；
- **文本反思进化（GEPA / TextGrad）**：评测器把**报错栈、失败样例、字段 diff、耗时**（即 ASI）直接交给反思 LLM，一次反思就能同时修掉多个暴露出来的约束，样本复杂度降到接近 $O(\log D)$ 或常数轮！

拖动滑块改变**系统约束数 $D$**，直观对比四类优化算法达到 95% 准确率所需的评测次数（rollout 预算）：

```python
import math

def sample_complexity(D):
    # 横轴：目标准确率 0.50 -> 0.95；纵轴：达到该准确率所需的估算 rollout 次数（对数尺度更直观，这里展示实际次数）
    targets = [0.5, 0.6, 0.7, 0.8, 0.9, 0.95]
    # 模型：随机搜索 ~ D^2 * t/(1-t)；贪心爬山 ~ D * 3 * t；标量 RLVR ~ D * 8 * t^2；GEPA 反思 ~ 2.5 * log2(D+1) * (1 + 2*t)
    rand_pts = [(t, round(min(5000, D * D * 1.5 * t / (1.02 - t)), 1)) for t in targets]
    rlvr_pts = [(t, round(D * 14 * (t ** 2) + 8, 1)) for t in targets]
    hc_pts = [(t, round(D * 4.5 * t + 4, 1)) for t in targets]
    gepa_pts = [(t, round(3.0 * math.log2(D + 1) * (0.6 + 1.8 * t), 1)) for t in targets]
    ratio = rlvr_pts[-1][1] / max(1.0, gepa_pts[-1][1])
    return ({
        "标量 RLVR (0/1 稀疏信号)": rlvr_pts,
        "无诊断爬山 (每次盲改 1 处)": hc_pts,
        "GEPA 文本反思 (带 ASI 诊断)": gepa_pts,
    }, f"约束数 D={D} 达到 95%：标量 RLVR 约需 {rlvr_pts[-1][1]:.0f} 次 vs GEPA 约 {gepa_pts[-1][1]:.0f} 次（样本效率高约 {ratio:.1f}×）")

ss.sweep(sample_complexity, [4, 8, 12, 20, 32], param="独立约束数 D",
         title="信息带宽决定样本效率：约束越多，带 ASI 的反思进化相对纯标量优势越大", x="目标准确率", y="所需评测次数", start=12)
```

## 三、拆开主框架：`GEPAEngine.run` 的真实外循环骨架
后面 1–5 课我们都会以 `gepa` 为主框架，先直接读 `GEPAEngine` 的核心主循环源码，看清它每一步到底在调哪些组件：

```python
from gepa.core.engine import GEPAEngine
L.src(GEPAEngine.run, title="gepa.core.engine.GEPAEngine.run（真实主循环源码节选）", max_lines=52)
```

你可以把 `GEPAEngine.run` 记住成一张 **5 步状态机**：
1. **初始化**：用 `seed_candidate` 跑全量 `valset`，建好 `GEPAState`（记录每道验证题的帕累托前沿 `program_at_pareto_front_valset`）；
2. **尝试 Merge（可选）**：每隔几轮由 `MergeProposer` 从前沿找两个互补父代交叉；
3. **反思变异（`ReflectiveMutationProposer`）**：
   - `CandidateSelector`（默认 `ParetoCandidateSelector`）从前沿抽一个父代；
   - `BatchSampler` 从 `trainset` 抽一个小批（`reflection_minibatch_size`）；
   - `adapter.evaluate(..., capture_traces=True)` 收集分数 + ASI 诊断；
   - 调 `reflection_lm` 生成新候选，并先在**同一个小批**上做快速验分（**Subsample Acceptance**，打不赢旧父代就直接丢弃，省掉昂贵的全量验证！）；
4. **全量验证与更新前沿**：只有通过小批筛选的新候选才跑 `valset`，更新帕累托前沿和谱系树 `parent_program_for_candidate`；
5. **终止检查**：达到 `max_metric_calls`、`max_reflection_cost` 或 `NoImprovementStopper` 即停。

## 读图要点
```python
ss.table([
    ["只改 Prompt / Skill", "GEPA / MIPROv2 / ACE", "不改权重、样本效率极高，但受限于底座模型能力上限"],
    ["改 Harness / 外部代码", "GEPA / AutoResearch / OpenEvolve", "把软规则固化为确定性代码，需要沙箱与留出集防作弊"],
    ["改模型权重", "AZR / SEAL / verl-rl", "突破模型自身推理上限，但每轮算力贵、易 Reward Hacking"],
    ["Subsample Acceptance", "GEPAEngine 核心省钱设计", "先在小批上比过父代，才花钱跑全量验证集"],
], cols=["维度", "关键机制", "核心取舍"], title="第 0 课速记：三层架构与 GEPA 状态机")
```

> 思考：`GEPAEngine` 先在 `reflection_minibatch_size`（比如 3 题）上做快速筛选，通过了才跑全量 `valset`。如果 `minibatch_size` 设成 1（只看 1 题就决定要不要跑全量），会有什么问题？设成 50 又会有什么问题？

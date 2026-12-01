# 0 全景：自迭代与自进化的三层版图与信息带宽原理
<!-- minutes: 15 -->
<!-- know: 自进化三层架构, 信息带宽, GEPA 反思式进化, AutoResearch Keep/Discard, OpenEvolve / AlphaEvolve, Absolute Zero (AZR) -->

这门课把大模型、Agent 与 Harness 的「自迭代、自进化」当成一门**可计算的优化与搜索工程**来拆解：不只讲概念，而是把 **GEPA**、**MIPROv2/UCB**、**ACE Playbook**、**AutoResearch**、**OpenEvolve（MAP-Elites + 岛屿模型）**、**Meta-Harness**、**Absolute Zero（AZR）** 与 **SEAL** 的核心算法逐个手写出来，并对照真实开源源码跑出中间状态、前沿与参数滑块曲线。

## 一、三层自进化架构：进化对象、搜索空间与反馈信号
想象一个线上退款客服 Agent 刚开始准确率只有 72%：第一周你先改它的 Prompt 和经验手册（比如补上「超过 7 天需转人工」），5 分钟见效、零风险，这是 **Layer 1（Prompt/Skill 层）**；第二周发现它聊长了老忘查订单或手滑泄露手机号，干脆把校验写成确定性 Python Hook 代码拦在工具调用前，这是 **Layer 2（Harness/代码层）**；等外围全做到位、每天 10 万次调用还想把复杂推理从 90% 推到 97%，才用真实验证轨迹去微调模型参数，这是 **Layer 3（权重/二阶 RSI 层）**。

所有自进化框架都可以映射到一张二维坐标：**横轴是「改动哪一层」**（Prompt/Skill → Harness/Code → Model Weights），**纵轴是「每轮评测获取多少 bit 的反馈信息」**。

| 层级 | 进化对象 | 搜索空间 | 典型反馈带宽 | 代表框架 / 论文 | 闭环耗时与风险 | 对应课程 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Layer 1** | Prompt / Skill / 记忆 | 文本离散空间 | 文本反思（ASI）/ 胜率统计 | GEPA、MIPROv2、Reflexion、ACE | 分钟级、零权重风险 | 第 1–4 课 |
| **Layer 2** | Harness / 算法代码 | AST / Diff 程序空间 | 单测报错栈 + 性能指标 | GEPA `optimize_anything`、AutoResearch、OpenEvolve | 几分钟–数小时、需沙箱防越权 | 第 5–7 课 |
| **Layer 3** | 模型权重（LoRA / 全参） | 连续参数空间 $\mathbb{R}^N$ | 可验证奖励 / 梯度 | AZR、SEAL、verl-rl（GRPO/OPD） | 小时–天级、算力贵且易 Reward Hacking | 第 8–9 课 |

先做一次环境体检，确认主框架 `gepa` 与课程公共实验台 `evo_lab` 均已就绪：

```python
import evo_lab as L
import gepa
from gepa.core.engine import GEPAEngine

ss.kv({
    "主框架 gepa 版本": getattr(gepa, "__version__", "0.1.4"),
    "核心引擎类": f"{GEPAEngine.__module__}.{GEPAEngine.__name__}",
    "公共实验台符号数": len(dir(L)),
    "实验环境": "本机 Python + gepa 0.1.4 + 平台内置 ss.llm（零外部 API Key）",
}, title="环境检查")
ss.note("主框架 gepa 与公共实验台 evo_lab 已就绪；后续第 1–5 课将直接剖析并运行 GEPAEngine，第 6–9 课拓展到 PyTorch AutoResearch、MAP-Elites 与二阶 RSI。")
```

> 思考：在连续权重训练里我们靠反向传播拿解析梯度 $\nabla_\theta L$；到了 Layer 1/2，候选对象是一段文本或一段 Python 代码，**没有解析梯度**。那么进化优化器靠什么知道「往哪边改」，又为什么不能只给一个 0/1 总分？

## 二、信息带宽对比：为什么反思进化比标量 RL 省 10–35 倍采样？
假设一个系统有 $D$ 个独立约束（比如 8 条业务规则或 8 个边界条件），每次 rollout 耗时固定：
- **纯标量搜索 / 稀疏 RLVR（0/1 奖励）**：每跑一条轨迹只拿到 $\le 1$ bit 信息（「全对」或「至少错了一处」），需要 $O(D^2)$ 量级试错才能逐个排查；
- **在线蒸馏 OPD（逐 token logp）**：每条轨迹拿到 $O(T)$ 个连续浮点数，能定位到出错 token；
- **文本反思进化（GEPA / TextGrad）**：评测器把**报错栈、失败样例、字段 diff、耗时**（ASI）直接交给反思 LLM，一次反思就能同时修掉多个暴露出来的约束，样本复杂度降到接近 $O(\log D)$。

拖动滑块改变**系统约束数 $D$**，直观对比三类优化算法达到 95% 准确率所需的评测预算：

```python
import evo_lab as L

ss.sweep(
    L.sample_complexity_curve,
    [4, 8, 12, 20, 32],
    param="独立约束数 D",
    title="信息带宽决定样本效率：约束越多，带 ASI 的反思进化相对纯标量优势越大",
    x="目标准确率",
    y="所需评测次数",
    start=12,
)
ss.note("把滑块从 D=4 拖到 D=32，观察标量 RLVR（二次增长）与 GEPA 文本反思（对数增长）在 95% 处的差距如何迅速拉大到 10 倍以上。")
```

**动手改一改**：把上面滑块的取值列表改成 `[4, 16, 64]` 并把 `start=16` → **预期**：当 $D=64$ 时标量 RLVR 需要数千次评测而 GEPA 仍仅需几十次 → **说明**：业务规则越多、约束维度越高，从「只打总分」升级为「结构化诊断反馈（ASI）」的 ROI 越高。

> 思考：既然带 ASI 的反思进化样本效率高出 10–35 倍，为什么工业界在 Layer 3 仍然需要昂贵的 RLVR（GRPO）和在线蒸馏，而不能只用 Layer 1 的文本反思？

## 三、拆开主框架：`GEPAEngine.run` 的真实外循环骨架与关键参数
后面第 1–5 课我们都会以 `gepa` 为主框架，先直接读 `GEPAEngine.run` 的核心主循环源码，再对照下表记住 4 个最关键的配置开关：

| 核心参数 | 所属配置 | 默认 / 典型值 | 调大 / 调小的影响 |
| :--- | :--- | :--- | :--- |
| `max_metric_calls` | `EngineConfig` | `24 ~ 200` | 总评测预算上限；越大探索越充分，但成本和过拟合风险同步上升 |
| `reflection_minibatch_size` | `ReflectionConfig` | `2 ~ 5` | 每次反思抽几道题；太小噪声大、易过拟合单题，太大单轮耗时高且信息稀释 |
| `candidate_selection_strategy` | `EngineConfig` | `"pareto"` | 决定从种群里挑谁当父代（`current_best` 贪心 vs `pareto` 保多样性） |
| `frontier_type` | `EngineConfig` | `"hybrid"` | 帕累托前沿定义方式（`instance` / `objective` / `hybrid` / `cartesian`） |

```python
import evo_lab as L
from gepa.core.engine import GEPAEngine

L.src(GEPAEngine.run, title="gepa.core.engine.GEPAEngine.run（真实主循环源码节选）", max_lines=52)
ss.note("顺着主循环盯住 5 个核心环节：seed 全量初始化 → MergeProposer 交叉 → ReflectiveMutationProposer 反思变异 → Subsample Acceptance 小批验分 → 全量 valset 更新前沿。")
```

你可以把 `GEPAEngine.run` 记住成一张 **5 步状态机**：
1. **初始化**：用 `seed_candidate` 跑全量 `valset`，建好 `GEPAState`（记录每道验证题的帕累托前沿 `program_at_pareto_front_valset`）；
2. **尝试 Merge（可选）**：每隔几轮由 `MergeProposer` 从前沿找两个互补父代交叉；
3. **反思变异（`ReflectiveMutationProposer`）**：选父代 → 抽小批 `trainset` → `capture_traces=True` 收集分数 + ASI → 调 `reflection_lm` 生成新候选 → 先在**同一个小批**上做快速验分（**Subsample Acceptance**，打不赢父代直接丢弃，省掉昂贵的全量验证！）；
4. **全量验证与更新前沿**：只有通过小批筛选的新候选才跑 `valset`，更新帕累托前沿和谱系树；
5. **终止检查**：达到 `max_metric_calls`、`max_reflection_cost` 或 `NoImprovementStopper` 即停。

> 思考：`GEPAEngine` 先在 `reflection_minibatch_size`（比如 3 题）上做快速筛选，通过了才跑全量 `valset`。如果 `minibatch_size` 设成 1（只看 1 题就决定要不要跑全量），会有什么问题？设成 50 又会有什么问题？

## 四、对照与防坑：小实验 vs 工业界自进化落地
上线前必须先算一笔 **RSI Tax（自进化成本账）**：假设你花 500 元算力把一个每周只用 2 次的周报 Agent 从 85% 进化到 92%，每次省 2 元人工，要 250 周（近 5 年）才能回本——而底座大模型 4 个月就换代了，旧补丁瞬间作废。只有把预算优先投在高频、长寿且评测便宜的层级，自进化才是正收益。

| 维度 | 课程小实验（本机分钟级） | 工业界大规模落地 | 常见坑与防线 |
| :--- | :--- | :--- | :--- |
| **优化层级选择** | 三层逐个拆开验证 | 严格遵循 **Layer 1 → Layer 2 → Layer 3** 递进 | 上来就微调权重，成本高出 100× 且底座换代即作废（RSI Tax） |
| **评测器设计** | 小样本确定性单测 | 沙箱单测 + 留出集 + 线上灰度指标 | 只给标量分不给 ASI 导致盲搜；评测脚本放在 Agent 可写目录被篡改 |
| **预算控制** | 40–120 次评测 | 必须设置 `max_metric_calls` 与 Subsample Acceptance | 不做小批预筛直接全量验证，90% 算力浪费在劣质变异上 |

> 思考：假设你接手一个线上客服 Agent，当前准确率 72%，每天 5000 次调用。你会优先把第一周的工程预算投在 Layer 1（GEPA/ACE）、Layer 2（Hook/路由代码），还是 Layer 3（LoRA/GRPO）？给出你的判断依据与验证指标。

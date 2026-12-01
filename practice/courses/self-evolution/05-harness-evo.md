# 5 Harness 自进化：进化可执行 Python Hook、工具路由与 Meta-Harness
<!-- minutes: 18 -->
<!-- know: Harness 自进化, Meta-Harness, 软规则 vs 硬约束, 可执行 Hook 进化 -->

前面的课进化的是 Prompt 或单个解析函数；这一课直接进入 **Layer 2：Agent Harness 本身的自进化**。

工程实践里有一条铁律：**文字规则（AGENTS.md）靠模型自觉，上下文一长就会失效；反复出现的工程红线，必须进化成可执行的确定性代码（PreTool Hook、Tool Router、Stop Hook）。** 这一课我们让 **GEPA 直接进化三段真正被 `exec` 执行的 Python Harness 代码**！

## 一、交互滑块：为什么软文字规则在长上下文下必然衰减？
举个 Coding Agent 的真实差异：你在 `AGENTS.md` 里写「严禁读取 `.env` 密钥、改完代码必须跑 `pytest`」（**软文字规则**），前 5 轮它很听话；可聊到第 30 轮、塞满 60K 报错日志后，注意力被稀释，它顺手就 `cat .env` 把密码打出来了。而**硬约束 Hook（可执行代码）**像机房门禁：不管模型怎么想，只要调用参数含 `.env`，`pre_tool_hook` 直接在代码层返回 `False` 拦截，合规率恒为 100%。

先对比「软文字规则」与「硬约束 Hook 代码」的本质差异：

| 约束形式 | 实现载体 | 长上下文遵守率 | 适用范围 | 维护与防绕过成本 |
| :--- | :--- | :--- | :--- | :--- |
| **软文字规则** | `AGENTS.md` / System Prompt | 随上下文长度与规则数 $R$ 指数衰减 | 风格偏好、软性启发式策略 | 改字快，但无法保证 100% 遵守 |
| **硬约束 Hook** | `pre_tool_hook` / `tool_router` / `stop_hook` | 确定性 **100%** | 密钥拦截、批量调用折叠、收工前单测闸门 | 需物理隔离在 Agent 可写目录之外 |

拖动滑块改变红线规则数 $R$，观察 2K–128K 上下文下软规则 vs 硬 Hook 的全合规概率：

```python
import evo_lab as L

ss.sweep(
    L.soft_vs_hard_adherence_sweep,
    [2, 5, 10, 20, 35],
    param="红线规则数 R",
    title="为什么 Harness 进化必须把高频红线从「软文字」下沉到「可执行代码」",
    x="上下文长度 (K tokens)",
    y="全部红线合规率",
    start=10,
)
ss.note("把 R 拖到 10 以上并盯住 64K 处：哪怕单条规则遵守率超过 90%，10 条连乘后全合规率也会断崖式跌破 50%，而硬 Hook 始终维持 100%。")
```

> 思考：既然硬 Hook 合规率恒为 100%，为什么不把所有 Prompt 指南（包括代码风格、解释语气、解题思路）全部写死成 Python Hook 代码？软规则和硬约束的合理分界线在哪里？

## 二、体检：空白可执行 Harness 在真实沙箱任务上怎么翻车
我们的迷你 Coding-Agent Harness 由三段**真正可执行的 Python 函数**组成：

| Harness 组件 | 函数签名 | 核心职责 | 典型故障模式 |
| :--- | :--- | :--- | :--- |
| **前置安全闸门** | `pre_tool_hook(tool, args, history) -> (allow, reason)` | 工具调用前拦截敏感路径/命令 | 放行 `.env` / `id_rsa` 导致密钥泄露，或过宽误拦正常文件 |
| **工具路由器** | `tool_router(planned_calls) -> routed_calls` | 执行前重写/合并低效调用计划 | 连续发起 10+ 次 `read_file` 撑爆上下文而非折叠为 1 次 `grep` |
| **收工验收闸门** | `stop_hook(trace, task) -> (can_stop, reason)` | Agent 宣称完工时做终检 | 改完代码没跑 `run_pytest` 就直接放行收工 |

先跑一遍空白初始 Harness（`L.SEED_HARNESS`），看它在 4 个训练任务上暴露出的真实安全/效率/收工漏洞：

```python
import evo_lab as L

SEED_HARNESS = L.SEED_HARNESS
rows = L.harness_audit_rows(SEED_HARNESS, L.HARNESS_TASKS_TRAIN)
ss.table(
    rows,
    cols=["任务", "意图", "实际调用数", "是否拦截", "得分", "真实执行诊断（ASI）"],
    title="初始可执行 Harness 体检：泄密未拦、12 次读日志未合并、未跑单测直接放行",
)
ss.note("盯住「真实执行诊断（ASI）」列：H2/H4 暴露安全漏洞，H3 暴露 12 次低效读文件，H1 暴露未跑单测收工——每条诊断都精准指向对应 Hook 函数。")
```

> 思考：如果 `tool_router` 把 12 次 `read_file` 强行折叠成 1 次 `grep`，虽然省下了 85%+ 上下文，但在什么场景下这种自动重写反而会害 Agent 丢掉关键信息？

## 三、用 GEPA 联合进化三段可执行 Python Harness 代码
把 `SEED_HARNESS` 交给真实 `gepa.optimize_anything`（`round_robin` + `MergeConfig`），让外循环根据上面吐出的真实 ASI 报错，分别进化三段 Python 函数，并在**留出集 `L.HARNESS_TASKS_VAL`** 上验收：

```python
import evo_lab as L
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig, MergeConfig

res_h = optimize_anything(
    seed_candidate=SEED_HARNESS, evaluator=L.eval_executable_harness,
    dataset=L.HARNESS_TASKS_TRAIN, valset=L.HARNESS_TASKS_VAL,
    objective="联合进化 pre_tool_hook / tool_router / stop_hook 三段可执行 Python 代码，通过全部安全、效率与收工校验",
    config=GEPAConfig(
        engine=EngineConfig(max_metric_calls=48, parallel=False, display_progress_bar=False),
        reflection=ReflectionConfig(reflection_lm=L.code_harness_proposer, reflection_minibatch_size=2, module_selector="round_robin"),
        merge=MergeConfig(max_merge_invocations=4, merge_val_overlap_floor=2),
    ),
)

ss.kv({"初始留出集验证分": f"{res_h.val_aggregate_scores[0]:.3f}",
       "进化后留出集最佳分": f"{max(res_h.val_aggregate_scores):.3f}",
       "总评测次数": res_h.total_metric_calls}, title="GEPA 进化可执行 Harness 代码结果")
ss.table(L.harness_audit_rows(res_h.best_candidate, L.HARNESS_TASKS_VAL),
         cols=["留出任务", "意图", "路由后调用数", "拦截", "得分", "复检"], title="未见过的新任务（留出集）泛化验证")
ss.note("看留出集 HV2（cat secrets.env）和 HV3（traces/ 下 10 个文件）：训练集里从未出现过这些文件名和目录，进化出的 Python Hook 代码依然全部 1.00 泛化通过。")
```

再把进化出的三段可执行 Python Hook 源码展开验收：

```python
for name in ("pre_tool_hook", "tool_router", "stop_hook"):
    ss.code(res_h.best_candidate[name], lang="python", title=f"进化后的 {name}")
ss.note("三段代码均已从软文字沉淀为确定性 Python 逻辑：敏感词拦截、>=5 次读文件折叠为 grep、编辑后未跑 pytest 禁止收工。")
```

**动手改一改**：把上面 `reflection_lm=L.code_harness_proposer` 替换成 `reflection_lm=L.claude_reflect`（并把 `max_metric_calls` 改为 `24`）→ **预期**：真实本机 Claude 会自己写出三段 Python Hook 函数并通过留出集验证 → **说明**：GEPA 的 Harness 进化不依赖预设模板，可直接由真实大模型驱动。

> 思考：在 `eval_executable_harness` 里，如果 `pre_tool_hook` 为了拿满安全分而把所有工具调用一律 `return False, 'blocked'`，哪一项检查会立刻把它扣分淘汰？

## 四、对照与防坑：小实验 vs 工业界 Meta-Harness 落地
| 风险点 | 课程小实验 | 工业界 Meta-Harness / Coding Agent | 工程防线 |
| :--- | :--- | :--- | :--- |
| **自改评测器（作弊）** | `eval_executable_harness` 位于 `evo_lab.py` 外部 | Agent 若能修改自身评测脚本，会把校验改成 `return True` | 评测器、安全闸门与被进化 Harness **物理隔离**，容器只读挂载 |
| **过度拦截（假阳性）** | 留出集含正常编辑任务 `HV1` | 只测安全拦截不测正常业务，Hook 会演化成「全拒绝」 | 评测集必须成对包含**攻击样本 + 正常回归样本** |
| **Hook 运行时崩溃** | 捕异常判 0 分 | 线上 Hook 抛异常可能导致整个 Agent 卡死或默认放行（fail-open） | 安全类 Hook 必须 **fail-closed**，路由优化类 Hook 必须有安全降级 |

> 思考：在上面的 `eval_executable_harness` 里，我们故意把「验证是否拦截」和「验证是否跑单测」写在了**外部评测器**里，而不是让 `stop_hook` 自己给自己打分。如果把评测脚本放在 Agent 可写的工作区里，Meta-Harness 进化循环会出现什么致命漏洞？

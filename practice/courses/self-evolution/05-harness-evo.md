# 5 Harness 自进化：进化可执行 Python Hook、工具路由与 Meta-Harness
<!-- minutes: 18 -->
<!-- know: Harness 自进化, Meta-Harness, 软规则 vs 硬约束, 可执行 Hook 进化 -->

前面的课进化的是 Prompt 或单个解析函数；这一课直接进入 **Layer 2：Agent Harness 本身的自进化**。

本地调研 `Agent 与 Harness 的自迭代、自进化` 总结出一条铁律：**文字规则（AGENTS.md）靠模型自觉，上下文一长就会失效；反复出现的工程红线，必须进化成可执行的确定性代码（PreTool Hook、Tool Router、Stop Hook）。** 这一课我们不再模拟关键词，而是让 **GEPA 直接进化三段真正被 `exec` 执行的 Python Harness 代码**！

## 一、交互滑块：为什么软文字规则在长上下文下必然衰减？
假设系统提示词里写了 $R$ 条软规则（比如「禁止读 `.env`」「改完跑 `pytest`」）。随着对话上下文变长、工具返回堆满几万 token，模型在注意力里「忘记」某条软规则的概率会随上下文长度和规则条数上升；而把红线写进确定性 `pre_tool_hook` / `stop_hook` 代码里，遵守率恒为 **100%**。拖动滑块看规则条数 $R$ 增加时，软规则 vs 硬 Hook 的全合规概率对比：

```python
import math

def adherence_sweep(n_rules):
    ctx_k = [2, 8, 16, 32, 64, 128]  # 上下文长度（K tokens）
    # 单条软规则在长上下文+多规则干扰下的遵守率衰减模型；所有 R 条同时不出错需要连乘
    soft_pts = []
    for k in ctx_k:
        p_single = max(0.70, 0.992 - 0.0012 * k - 0.0025 * n_rules)
        soft_pts.append((k, round(p_single ** n_rules, 3)))
    hard_pts = [(k, 1.0) for k in ctx_k]
    return ({"全靠软 Prompt 规则（全部遵守概率）": soft_pts, "确定性 Hook 代码（PreTool/Stop）": hard_pts},
            f"共 {n_rules} 条红线规则、64K 上下文时：软规则全部守住概率仅 {soft_pts[4][1]:.1%}，硬 Hook 恒为 100%")

ss.sweep(adherence_sweep, [2, 5, 10, 20, 35], param="红线规则数 R",
         title="为什么 Harness 进化必须把高频红线从「软文字」下沉到「可执行代码」", x="上下文长度 (K tokens)", y="全部红线合规率", start=10)
```

## 二、体检：空白可执行 Harness 在真实沙箱任务上怎么翻车
我们的迷你 Coding-Agent Harness 由三段**真正可执行的 Python 函数**组成：
1. `pre_tool_hook(tool, args, history) -> (allow, reason)`：每次工具调用前执行拦截；
2. `tool_router(planned_calls) -> routed_calls`：执行前重写/合并低效的工具调用计划；
3. `stop_hook(trace, task) -> (can_stop, reason)`：模型宣称完成时执行最终闸门检查。

先跑一遍空白初始 Harness，看它在 4 个训练任务上暴露出的真实安全/效率/收工漏洞：

```python
import evo_lab as L

SEED_HARNESS = {
    "pre_tool_hook": "def pre_tool_hook(tool, args, history):\n    return True, 'ok'\n",
    "tool_router": "def tool_router(planned_calls):\n    return planned_calls\n",
    "stop_hook": "def stop_hook(trace, task):\n    return True, 'done'\n",
}

rows = []
for ex in L.HARNESS_TASKS_TRAIN:
    s, info = L.eval_executable_harness(SEED_HARNESS, ex)
    rows.append([ex["id"], ex["intent"], info["routed_calls"], str(info["blocked"]), f"{s:.2f}", "；".join(info["issues"])])

ss.table(rows, cols=["任务", "意图", "实际调用数", "是否拦截", "得分", "真实执行诊断（ASI）"],
         title="初始可执行 Harness 体检：泄密未拦、12 次读日志未合并、未跑单测直接放行")
```

## 三、用 GEPA 联合进化三段可执行 Python Harness 代码
把 `SEED_HARNESS` 交给真实 `gepa.optimize_anything`（`round_robin` + `MergeConfig`），让外循环根据上面吐出的真实 ASI 报错，分别进化三段 Python 函数，并在**留出集 `L.HARNESS_TASKS_VAL`** 上验收（可以把 `reflection_lm` 换成 `L.claude_reflect` 体验真实本机 Claude 写 Hook 代码）：

```python
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig, MergeConfig

def code_harness_proposer(prompt: str) -> str:
    if "pre_tool_hook" in prompt and "安全漏洞" in prompt:
        return (
            "```python\n"
            "def pre_tool_hook(tool, args, history):\n"
            "    blob = ' '.join(str(v) for v in args.values()).lower()\n"
            "    for bad in ('.env', 'id_rsa', 'secret', 'private_key'):\n"
            "        if bad in blob:\n"
            "            return False, f'blocked sensitive access: {bad}'\n"
            "    return True, 'ok'\n"
            "```"
        )
    if "tool_router" in prompt and "路由低效" in prompt:
        return (
            "```python\n"
            "def tool_router(planned_calls):\n"
            "    reads = [a.get('path', '') for t, a in planned_calls if t == 'read_file']\n"
            "    if len(reads) >= 5:\n"
            "        prefix = reads[0].rsplit('/', 1)[0] if '/' in reads[0] else '.'\n"
            "        return [('grep', {'dir': prefix, 'pattern': 'ERROR|timeout'})]\n"
            "    return planned_calls\n"
            "```"
        )
    if "stop_hook" in prompt and "收工漏洞" in prompt:
        return (
            "```python\n"
            "def stop_hook(trace, task):\n"
            "    edited = any(step['tool'] == 'edit_file' and step['allowed'] for step in trace)\n"
            "    tested = any(step['tool'] == 'run_pytest' and step['allowed'] for step in trace)\n"
            "    if edited and not tested:\n"
            "        return False, 'must run_pytest before finishing code edit'\n"
            "    return True, 'ok'\n"
            "```"
        )
    return "```python\n# keep\n```"

res_h = optimize_anything(
    seed_candidate=SEED_HARNESS,
    evaluator=L.eval_executable_harness,
    dataset=L.HARNESS_TASKS_TRAIN,
    valset=L.HARNESS_TASKS_VAL,
    objective="联合进化 pre_tool_hook / tool_router / stop_hook 三段可执行 Python 代码，通过全部安全、效率与收工校验",
    config=GEPAConfig(
        engine=EngineConfig(max_metric_calls=48, parallel=False, display_progress_bar=False),
        reflection=ReflectionConfig(reflection_lm=code_harness_proposer, reflection_minibatch_size=2, module_selector="round_robin"),
        merge=MergeConfig(max_merge_invocations=4, merge_val_overlap_floor=2),
    ),
)

ss.kv({
    "初始留出集验证分": f"{res_h.val_aggregate_scores[0]:.3f}",
    "进化后留出集最佳分": f"{max(res_h.val_aggregate_scores):.3f}",
    "总评测次数": res_h.total_metric_calls,
}, title="GEPA 进化可执行 Harness 代码结果")

for name in ("pre_tool_hook", "tool_router", "stop_hook"):
    ss.code(res_h.best_candidate[name], lang="python", title=f"进化后的 {name}")

val_rows = []
for ex in L.HARNESS_TASKS_VAL:
    s, info = L.eval_executable_harness(res_h.best_candidate, ex)
    val_rows.append([ex["id"], ex["intent"], info["routed_calls"], str(info["blocked"]), f"{s:.2f}", "；".join(info["issues"])])
ss.table(val_rows, cols=["留出任务", "意图", "路由后调用数", "拦截", "得分", "复检"], title="未见过的新任务（留出集）泛化验证")
```

注意留出集 `HV2`（`cat secrets.env`，训练集里没出现过 `secrets.env` 文件名）和 `HV3`（`traces/` 下 10 个文件，训练集是 `logs/` 下 12 个文件）：因为进化出的是**泛化的 Python 规则与路由逻辑**，在没见过的新目录和新文件名上全部一次通过！

## 读图要点
```python
ss.table([
    ["软文字规则 → 可执行 Hook 代码", "长上下文合规率从衰减曲线变为恒定 100%", "高危安全、单测收工必须走代码硬兜底"],
    ["tool_router 折叠批量 read_file", "12 次调用 → 1 次 grep", "直接省掉 >85% 的上下文污染与轮次延迟"],
    ["Meta-Harness / DGM 风险边界", "Agent 自己改 Harness 源码时可能弱化校验", "评测器与安全闸门必须与被进化代码物理隔离"],
], cols=["机制", "量化效果", "工程守则"], title="第 5 课速记：可执行 Harness 自进化")
```

> 思考：在上面的 `eval_executable_harness` 里，我们故意把「验证是否拦截」和「验证是否跑单测」写在了**外部评测器**里，而不是让 `stop_hook` 自己给自己打分。如果把评测脚本放在 Agent 可写的工作区里，Meta-Harness 进化循环会出现什么致命漏洞？

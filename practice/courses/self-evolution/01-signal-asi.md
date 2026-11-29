# 1 进化燃料：从标量分数到可行动反馈（ASI）与文本梯度
<!-- minutes: 16 -->
<!-- know: Actionable Side Information (ASI), TextGrad 文本梯度, 失败归因, 反馈粒度 -->

为什么同一个进化引擎，换一个评测器写法，收敛速度能差 10 倍？秘密在于 **ASI（Actionable Side Information，可行动侧信息）**——在 TextGrad / GEPA 论文里，它扮演着**连续优化中「梯度 $\nabla L$」的角色**：标量分数只是损失值 $L$，而报错栈、字段 diff、超时日志才是告诉你「往哪边走能让 $L$ 下降」的**文本梯度**。

这一课我们不用玩具关键词，而是用**真实可执行的 Python 日志解析代码**（`exec` 真跑、真抓 `Exception` / `traceback` / 微秒耗时）来拆解 ASI 的构造与机制。

## 一、读真实源码：GEPA 如何把 `side_info` 打包成反思数据集
看 `gepa.adapters.optimize_anything_adapter.OptimizeAnythingAdapter.make_reflective_dataset` 的真实源码——它决定了反思模型到底「看见」了什么：

```python
import evo_lab as L
from gepa.adapters.optimize_anything_adapter.optimize_anything_adapter import OptimizeAnythingAdapter

L.src(OptimizeAnythingAdapter.make_reflective_dataset, title="OptimizeAnythingAdapter.make_reflective_dataset（ASI 打包源码）", max_lines=48)
```

## 二、4 种反馈粒度实测：从 `0/1` 二值到完整 ASI
下面是一个有 3 个真实 Bug 的初始日志解析函数 `parse_log(line)`：
1. 正则 `svc=(\w+)` 没考虑连字符，遇到 `svc=auth-v2` 会截断成 `auth`；
2. 没处理秒单位 `latency=1.25s`（直接 `int("1.25s")` 会抛 `ValueError` 崩溃！）；
3. 慢请求阈值写成了 `> 300`，而规范要求 `>= 200`。

我们在 `L.LOG_TRAIN` 上真跑 `exec`，对比 4 种反馈粒度吐给优化器的内容：

```python
BUGGY_PARSER = """import re
def parse_log(line: str) -> dict:
    lv = re.search(r"\\[(\\w+)\\]", line).group(1)
    svc = re.search(r"svc=(\\w+)", line).group(1)
    st = int(re.search(r"status=(\\d+)", line).group(1))
    lat = int(re.search(r"latency=(\\d+)ms", line).group(1))
    return {"level": lv, "svc": svc, "status": st, "latency_ms": lat, "is_slow": lat > 300}
"""

rows = []
for ex in L.LOG_TRAIN:
    s_bin, d_bin = L.eval_log_parser(BUGGY_PARSER, ex, "binary")
    s_sca, d_sca = L.eval_log_parser(BUGGY_PARSER, ex, "scalar")
    _, d_diff = L.eval_log_parser(BUGGY_PARSER, ex, "io_diff")
    _, d_asi = L.eval_log_parser(BUGGY_PARSER, ex, "full_asi")
    asi_str = d_asi.get("error") or "; ".join(d_asi.get("diffs", []))
    rows.append([ex["id"], f"{s_bin:.0f}", f"{s_sca:.2f}", str(d_diff.get("diffs") or d_diff.get("error"))[:42], asi_str[:65]])

ss.table(rows, cols=["样本", "① 二值 0/1", "② 连续标量", "③ 字段 Diff", "④ 完整 ASI（含异常/耗时/根因提示）"],
         title="同一个有 3 个 Bug 的解析函数，4 种评测反馈的信息量对比")
```

盯着 `L3` 和 `L6` 看：
- 在「① 二值」下，`L3`（崩溃）和 `L6`（连字符截断 + 阈值错）得分都是 `0`，优化器完全分不清是**语法崩了、单位没转还是阈值错了**；
- 在「④ 完整 ASI」下，`L3` 直接爆出 `AttributeError: 'NoneType' object has no attribute 'group'`（因为 `1.25s` 没匹配到 `(\d+)ms`），`L6` 直接指出 `svc: got='auth' != expect='auth-v2'; is_slow: got=False != expect=True`——这就是**精准的文本梯度**！

> 思考：设计评测器时，是不是把所有原始日志（比如 50KB 调试输出）全塞进 `side_info` 越好？为什么 GEPA 和 Meta-Harness 都强调要对 ASI 做「结构化压缩」？

## 三、真实 `gepa.optimize_anything` 对照：4 种反馈粒度谁先修好全部 3 个 Bug？
我们把 `BUGGY_PARSER` 喂给真实 `gepa.optimize_anything`，固定总评测预算 `max_metric_calls=40`，只改变 `feedback_level`（`binary` vs `scalar` vs `full_asi`），看它们在验证集 `L.LOG_VAL` 上的进化曲线：

```python
import random
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig

# 3 个独立代码补丁：分别修 1) 连字符 svc  2) 秒/毫秒单位转换  3) 慢请求阈值 >=200
def apply_patches(fix_svc: bool, fix_unit: bool, fix_thr: bool) -> str:
    svc_pat = r"svc=([\w-]+)" if fix_svc else r"svc=(\w+)"
    lat_code = (
        'm = re.search(r"latency=([\\d.]+)(ms|s)", line)\n'
        '    lat = int(round(float(m.group(1)) * (1000 if m.group(2) == "s" else 1)))'
        if fix_unit else
        'lat = int(re.search(r"latency=(\\d+)ms", line).group(1))'
    )
    thr_expr = "lat >= 200" if fix_thr else "lat > 300"
    return (
        "import re\n"
        "def parse_log(line: str) -> dict:\n"
        '    lv = re.search(r"\\[(\\w+)\\]", line).group(1)\n'
        f'    svc = re.search(r"{svc_pat}", line).group(1)\n'
        '    st = int(re.search(r"status=(\\d+)", line).group(1))\n'
        f"    {lat_code}\n"
        f'    return {{"level": lv, "svc": svc, "status": st, "latency_ms": lat, "is_slow": {thr_expr}}}\n'
    )

def make_code_proposer(has_asi: bool, seed: int = 11):
    rng = random.Random(seed)
    def proposer(prompt: str) -> str:
        cur_svc = r"[\w-]" in prompt
        cur_unit = "(ms|s)" in prompt
        cur_thr = "lat >= 200" in prompt
        if not has_asi:
            # 没看到报错和字段 diff，只能随机翻转一个假设
            pick = rng.choice(["svc", "unit", "thr", "noop"])
            if pick == "svc": cur_svc = not cur_svc
            elif pick == "unit": cur_unit = not cur_unit
            elif pick == "thr": cur_thr = not cur_thr
        else:
            # 读到 ASI 文本梯度：看到哪个报错就精准修哪一行！
            if "AttributeError" in prompt or "latency_ms" in prompt or "1.25s" in prompt:
                cur_unit = True
            if "svc:" in prompt or "auth-v2" in prompt:
                cur_svc = True
            if "is_slow:" in prompt:
                cur_thr = True
        return "```python\n" + apply_patches(cur_svc, cur_unit, cur_thr) + "```"
    return proposer

curves, rows = {}, []
for label, lvl, use_asi in (
    ("① 二值 0/1（无诊断）", "binary", False),
    ("② 连续标量（无诊断）", "scalar", False),
    ("④ 完整 ASI（含报错+Diff）", "full_asi", True),
):
    r = optimize_anything(
        seed_candidate=BUGGY_PARSER,
        evaluator=lambda c, example, l=lvl: L.eval_log_parser(c, example, l),
        dataset=L.LOG_TRAIN,
        valset=L.LOG_VAL,
        objective="修复 parse_log 的全部解析与边界 Bug",
        config=GEPAConfig(
            engine=EngineConfig(max_metric_calls=40, parallel=False, display_progress_bar=False),
            reflection=ReflectionConfig(reflection_lm=make_code_proposer(use_asi), reflection_minibatch_size=2),
        ),
    )
    curves[label] = [(i, round(s, 3)) for i, s in enumerate(r.val_aggregate_scores)]
    rows.append([label, len(r.candidates), f"{r.val_aggregate_scores[0]:.3f}", f"{max(r.val_aggregate_scores):.3f}", r.total_metric_calls])

ss.line(curves, title="真实执行代码进化：完整 ASI 1 步定位 3 个 Bug，无诊断只能碰运气", x="接受的候选代次", y="验证集平均分")
ss.table(rows, cols=["反馈粒度", "候选数", "初始分", "最佳验证分", "评测次数"], title="反馈粒度消融对比")
```

## 四、交互滑块：ASI 诊断准确率 × 误伤率对收敛的影响
如果 ASI 不是来自确定性单测/报错栈，而是来自 **LLM-as-a-Judge 归因**，归因准确率 $p_{\text{acc}}$ 往往只有 60%–85%。拖动滑块观察：**诊断准确率掉到 50% 以下时，反思进化甚至会退化成原地震荡！**

```python
import random

def asi_sweep(p_acc):
    rng = random.Random(7)
    K, trials, rounds = 6, 80, 16  # 6 个独立 Bug
    acc_curve = [0.0] * (rounds + 1)
    for _ in range(trials):
        fixed = 0
        for t in range(rounds + 1):
            acc_curve[t] += fixed / K
            if fixed < K:
                if rng.random() < p_acc:
                    fixed += 1
                elif rng.random() < 0.30 and fixed > 0:
                    fixed -= 1  # 错误诊断导致引入回归 Bug
    pts = [(t, round(v / trials, 3)) for t, v in enumerate(acc_curve)]
    return ({"期望修复率": pts}, f"归因准确率={p_acc:.0%}：16 轮后修复率 {pts[-1][1]:.1%}（<50% 时误归因回归会抵消进步）")

ss.sweep(asi_sweep, [0.25, 0.45, 0.65, 0.85, 1.0], param="归因准确率 p_acc",
         title="为什么确定性报错栈（p≈100%）远优于模糊的 LLM 拍脑袋打分", x="进化轮次", y="Bug 修复率", start=0.85)
```

## 读图要点
```python
ss.table([
    ["二值 0/1 → 连续标量", "能看出局部进展，但仍不知道「错在哪一处」", "适合做最终验收，不适合单独驱动反思"],
    ["加入 Traceback + Field Diff（ASI）", "进化轮次断崖下降（从几十轮降到 1–3 轮）", "把盲搜变成了带方向的「文本梯度下降」"],
    ["归因准确率 < 50%", "收敛停滞甚至倒退", "用 LLM 做归因前必须先抽查人工一致率（如 agent-harness 第 13 课）"],
], cols=["改动 / 现象", "影响", "工程原则"], title="第 1 课速记：ASI 设计原则")
```

> 思考：在 `L.eval_log_parser` 里，如果候选代码写出了一个**死循环** `while True: pass`，现在的 `exec` 会卡死整个进化循环。生产级的 Code Evolution 评测器（如 OpenEvolve / SWE-bench）必须补上哪两道执行层保护？

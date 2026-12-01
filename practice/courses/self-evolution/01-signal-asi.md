# 1 进化燃料：从标量分数到可行动反馈（ASI）与文本梯度
<!-- minutes: 16 -->
<!-- know: Actionable Side Information (ASI), TextGrad 文本梯度, 失败归因, 反馈粒度 -->

想象你在改一份数学卷子：如果老师只在卷头写个冷冰冰的「60 分」（标量分数 0.6），你根本不知道是第 2 题公式背错了还是第 5 题小数点点歪了，只能盲猜重做；但如果老师用红笔圈出「第 2 题漏了负号，第 5 题单位没从秒换算成毫秒」，你下一遍 10 秒就能改到 100 分。

在自进化引擎里，这份「红笔批注」就是 **ASI（Actionable Side Information，可行动侧信息）**——在 TextGrad / GEPA 论文里，它扮演着**连续优化中「梯度 $\nabla L$」的角色**：标量分数只是损失值 $L$，而报错栈、字段 diff、耗时日志才是告诉你「往哪边走能让 $L$ 下降」的**文本梯度**。这也是为什么同一个进化引擎，换一个评测器写法，收敛速度能差 10 倍。

这一课我们用**真实可执行的 Python 日志解析代码**（`exec` 真跑、真抓 `Exception` / `traceback` / 微秒耗时）来拆解 ASI 的构造与机制。

## 一、读真实源码：GEPA 如何把 `side_info` 打包成反思数据集
先看 4 种反馈粒度在信息带宽上的本质区别：

| 反馈粒度 | 典型内容 | 单次评测信息量 | 对反思优化器的价值 | 典型风险 |
| :--- | :--- | :--- | :--- | :--- |
| **① 二值 0/1** | `pass` / `fail` | $\le 1$ bit | 仅适合最终验收 | 无法区分崩溃、解析错还是阈值错 |
| **② 连续标量** | `score = 0.60` | 几 bit | 可排序筛选候选 | 仍不知道「5 个字段里错哪 2 个」 |
| **③ 字段 Diff** | `svc: 'auth' != 'auth-v2'` | 数十 bit | 精准定位错误字段 | 缺少异常上下文与性能约束 |
| **④ 完整 ASI** | 报错栈 + 字段 Diff + 耗时 + 规则提示 | 数百 bit（文本梯度） | 1 步定位多个独立 Bug | 原始日志过长会淹没关键信号，需结构化压缩 |

直接读 `OptimizeAnythingAdapter.make_reflective_dataset` 的真实源码——它决定了反思模型到底「看见」了什么：

```python
import evo_lab as L
from gepa.adapters.optimize_anything_adapter.optimize_anything_adapter import OptimizeAnythingAdapter

L.src(OptimizeAnythingAdapter.make_reflective_dataset, title="OptimizeAnythingAdapter.make_reflective_dataset（ASI 打包源码）", max_lines=48)
ss.note("重点看它如何把 evaluator 返回的 side_info 字典（含错误栈、输入输出对比）原样注入 reflective dataset，成为 reflection_lm 的直接输入。")
```

> 思考：从源码看，GEPA 并不要求用户写一套固定的报错格式，而是把 `side_info` 字典直接序列化给反思 LLM。这种开放式设计的最大好处是什么？如果不同样本返回的 `side_info` 字段名杂乱无章，又会带来什么副作用？

## 二、4 种反馈粒度实测：从 `0/1` 二值到完整 ASI
`L.BUGGY_PARSER` 是一个有 3 个真实 Bug 的初始日志解析函数 `parse_log(line)`：
1. 正则 `svc=(\w+)` 没考虑连字符，遇到 `svc=auth-v2` 会截断成 `auth`；
2. 没处理秒单位 `latency=1.25s`（`re.search` 返回 `None`，`.group(1)` 直接抛 `AttributeError` 崩溃！）；
3. 慢请求阈值写成了 `> 300`，而规范要求 `>= 200`。

我们在 `L.LOG_TRAIN` 上真跑 `exec`，对比 4 种反馈粒度吐给优化器的内容：

```python
import evo_lab as L

BUGGY_PARSER = L.BUGGY_PARSER
rows = L.eval_log_feedback_rows(BUGGY_PARSER)
ss.table(
    rows,
    cols=["样本", "① 二值 0/1", "② 连续标量", "③ 字段 Diff", "④ 完整 ASI（含异常/耗时/根因提示）"],
    title="同一个有 3 个 Bug 的解析函数，4 种评测反馈的信息量对比",
)
ss.note("盯住 L3 和 L6：在 ① 二值列两者都是 0，完全分不清死因；在 ④ 完整 ASI 列，L3 直接给出 AttributeError（1.25s 崩溃），L6 直接给出 svc 截断与 is_slow 阈值错。")
```

> 思考：设计评测器时，是不是把所有原始日志（比如 50KB 调试输出）全塞进 `side_info` 越好？为什么 GEPA 和 Meta-Harness 都强调要对 ASI 做「结构化压缩」？

## 三、真实 `gepa.optimize_anything` 对照：4 种反馈粒度谁先修好全部 3 个 Bug？
把 `BUGGY_PARSER` 喂给真实 `gepa.optimize_anything`，固定总评测预算 `max_metric_calls=40`，只改变 `feedback_level`（`binary` vs `scalar` vs `full_asi`），看它们在验证集 `L.LOG_VAL` 上的进化曲线：

```python
import evo_lab as L
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig

curves, rows = {}, []
for label, lvl, use_asi in (
    ("① 二值 0/1（无诊断）", "binary", False),
    ("② 连续标量（无诊断）", "scalar", False),
    ("④ 完整 ASI（含报错+Diff）", "full_asi", True),
):
    r = optimize_anything(
        seed_candidate=BUGGY_PARSER,
        evaluator=lambda c, example, l=lvl: L.eval_log_parser(c, example, l),
        dataset=L.LOG_TRAIN, valset=L.LOG_VAL, objective="修复 parse_log 的全部解析与边界 Bug",
        config=GEPAConfig(
            engine=EngineConfig(max_metric_calls=40, parallel=False, display_progress_bar=False),
            reflection=ReflectionConfig(reflection_lm=L.make_log_code_proposer(use_asi), reflection_minibatch_size=2),
        ),
    )
    curves[label] = [(i, round(s, 3)) for i, s in enumerate(r.val_aggregate_scores)]
    rows.append([label, len(r.candidates), f"{r.val_aggregate_scores[0]:.3f}", f"{max(r.val_aggregate_scores):.3f}", r.total_metric_calls])

ss.line(curves, title="真实执行代码进化：完整 ASI 1 步定位 3 个 Bug，无诊断只能碰运气", x="接受的候选代次", y="验证集平均分")
ss.table(rows, cols=["反馈粒度", "候选数", "初始分", "最佳验证分", "评测次数"], title="反馈粒度消融对比")
ss.note("看最佳验证分与候选数：④ 完整 ASI 靠精准文本梯度极少几代就冲到 1.000，而 ① 二值 / ② 连续标量只能盲目随机翻转，预算耗尽仍难以稳定收敛。")
```

**动手改一改**：把上面 `reflection_minibatch_size=2` 改成 `1` 再跑一次 → **预期**：即使有完整 ASI，因为每轮只看到 1 条样例（比如恰好抽到全对的 `L2` 或只暴露 1 个 Bug 的样本），收敛所需代次会变多 → **说明**：ASI 质量和小批覆盖度共同决定文本梯度的完整度。

> 思考：在上面的消融里，为什么 `② 连续标量` 虽然比 `① 二值` 提供了局部得分梯度（例如 0.6 → 0.8），却仍然远慢于 `④ 完整 ASI`？

## 四、交互滑块：ASI 诊断准确率 × 误伤率对收敛的影响
如果 ASI 不是来自确定性单测/报错栈，而是来自 **LLM-as-a-Judge 归因**，归因准确率 $p_{\text{acc}}$ 往往只有 60%–85%。拖动滑块观察：**诊断准确率掉到 50% 以下时，反思进化甚至会退化成原地震荡！**

```python
import evo_lab as L

ss.sweep(
    L.asi_accuracy_sweep,
    [0.25, 0.45, 0.65, 0.85, 1.0],
    param="归因准确率 p_acc",
    title="为什么确定性报错栈（p≈100%）远优于模糊的 LLM 拍脑袋打分",
    x="进化轮次",
    y="Bug 修复率",
    start=0.85,
)
ss.note("把滑块拉到 p_acc=0.45 以下看曲线：错误归因引入的回归 Bug 会抵消正向修复，导致系统陷入低位震荡——脏 ASI 比没有 ASI 更危险。")
```

> 思考：如果你的业务任务没有确定性单测（例如客服话术质量、长文总结），必须用 LLM-as-a-Judge 生成 ASI，上线前你应该做哪两步校验来保证 $p_{\text{acc}}$ 足够高？

## 五、对照与防坑：小实验 vs 生产级代码评测器
| 防护维度 | 课程小实验（`L.eval_log_parser`） | 生产级 Code Evolution 评测器（OpenEvolve / SWE-bench） | 不加防护的后果 |
| :--- | :--- | :--- | :--- |
| **超时与死循环** | 进程内直接 `exec` | 子进程 + 严格 `timeout` + 内存/CPU cgroup 限制 | 候选写出 `while True: pass` 直接卡死整个进化循环 |
| **文件系统隔离** | 共享当前工作区 | Docker / Firecracker 只读挂载 + 禁用网络 | 候选代码读取评测集真值或破坏宿主机文件 |
| **ASI 长度与脱敏** | 短字符串直接返回 | 截断栈帧（保留首尾关键行）+ 脱敏密钥 | 50KB 噪声日志撑爆反思上下文，拖垮归因准确率 |

> 思考：在 `L.eval_log_parser` 里，如果候选代码写出了一个**死循环** `while True: pass` 或 `import os; os.system("rm -rf ...")`，现在的 `exec` 会直接翻车。生产级的 Code Evolution 评测器必须补上哪两道执行层保护？

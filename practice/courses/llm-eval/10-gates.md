# 10 线上评估与回归门禁：每次改动都要过一道闸
<!-- minutes: 25 -->
<!-- know: 回归门禁, 评估集版本化, 线上评估与 A/B, 配对检验, 最小可检测差异 MDE, eval log -->
<!-- gpu: no -->

评估最有价值的用法不是「出一份报告」，而是**每次改提示词、换模型、调检索时自动跑一遍，不达标就不让合并**。这一课把前面的东西组装成一道回归门禁：版本化的评估集 → 基线与候选在同一批题上跑 → 准确率、成本、延迟一起判 → 写进 CI。最后讲上线之后的事：A/B 要多少流量，线上怎么持续监控。

《Agent Harness》第 16 课讲过按风险给闸门分级；这里给出一道闸门内部的具体判定方法。

## 评估集版本化：分数要能追溯到「用什么测的」
同一个「准确率 85%」，换了评估集、换了判分模板、换了检索器，就不再可比。每次评估记一份 **manifest**：数据、提示词、判分器、检索器、模型各自的内容哈希。inspect 的日志里本身已存了数据集哈希、solver 链、模型配置和包版本；manifest 把你自己代码里的版本也补上。

回归集用第 6 课的 12 道人工题 + 第 8 课合成并通过自动审核的题，按来源分层。

```python
import eval_lab as E, eval_tasks as T
items = T.qa_items()
from collections import Counter
ss.kv(T.manifest(items, "v1-grounded"), "manifest：这次评估的身份证")
ss.bars(Counter(r["layer"] for r in items).most_common(), title=f"回归集 {len(items)} 条，按来源分层")
ss.note("盯 manifest 里的每一项内容哈希：数据、提示词、判分模板、模型只要改了任意一项，哈希就会变；常见误读是只给评估集起名 v1/v2 却不锁哈希，结果别人往里偷偷加了题还以为在同口径对比。")
```

> 思考：判分器的模板改了一个字（比如把「结论一致即可」改成「信息完整才算对」），历史分数还能和新分数画在同一条曲线上吗？你会怎么处理？

## 基线与候选：同一批题、同一个判官
三个提示词版本：`v1-grounded`（现网基线）、`v2-short`（30 字以内，想省钱）、`v3-friendly`（热情、可以补充常识，想提升体验）。检索都是 bge top-3，判分用 `model_graded_qa` 配一个只看「结论是否一致」的模板。

```python long
logs = {v: E.run_eval(T.qa_task(v, items))[0] for v in ("v1-grounded", "v2-short", "v3-friendly")}
per = {v: T.per_sample(lg) for v, lg in logs.items()}
rows = []
for v, p in per.items():
    xs = list(p.values())
    lat = sorted(x[1] for x in xs)
    rows.append([v, f"{E.mean(x[0] for x in xs):.1%}", *[f"{E.mean(x[0] for i, x in p.items() if i.startswith(l)):.0%}" for l in ("human", "synth")],
                 f"{E.mean(x[3] for x in xs):.0f}", f"{E.mean(x[2] for x in xs) * 1000:.3f} 厘", f"{lat[len(lat) // 2]:.1f} / {lat[int(0.95 * (len(lat) - 1))]:.1f} 秒"])
ss.table(rows, cols=["版本", "准确率", "人工层", "合成层", "平均输出 token", "单条成本（含判官）", "延迟 p50 / p95"], title="三个版本 · 同一回归集")
ss.kv({"这一格花费": f"{E.LAST['cost']:.4f} 元", "累计": f"{E.spent():.3f} 元"}, "花费")
ss.note("把「人工层 / 合成层」与「平均输出 token」「延迟 p50 / p95」一起看：`v3-friendly` 输出更长、延迟更高且成本更贵，但单靠「结论一致」判官看不出它多编了资料外内容；常见误读是只盯总准确率选版本。")
```

> 思考：单条成本里包含了判官调用。上线后判官不会跟着每条请求跑，你在比较「版本成本」时应该把判官成本算进去吗？

## 门禁判定：非劣效 + 成本 + 延迟
门禁不是「新版本分数更高才放行」——那样任何省钱的改动都过不去。常用的是**非劣效**判定：候选减基线的配对差，95% 区间**下界**高于 −margin（比如 −5 个点），就认为「没有变差到不可接受」；同时成本、延迟不超预算。

```python
gates = {v: T.gate(per["v1-grounded"], per[v], margin=0.05, cost_ratio=1.2, p95_s=15) for v in ("v2-short", "v3-friendly")}
for v, (checks, ok) in gates.items():
    ss.table([[c[0], c[1], c[2], "✓" if c[3] else "✗"] for c in checks], cols=["检查", "结果", "阈值", "通过"], title=f"{v} vs v1-grounded：{'放行' if ok else '拦截'}")
n = len(items)
ss.kv({"回归集大小": n, "基线准确率": f"{E.mean(x[0] for x in per['v1-grounded'].values()):.0%}",
       "这个题量下的 MDE（配对 ρ=0.5）": f"{E.mde(max(0.05, min(0.95, E.mean(x[0] for x in per['v1-grounded'].values()))), n, paired_rho=0.5):.0%}"}, "门禁的分辨率")
ss.note("同时盯「门禁通过/拦截」和「这个题量下的 MDE」：几十条题的门禁分辨率在十几个百分点，只能挡住明显退化；常见误读是把非劣效 margin 设得比 MDE 还小，导致正常改动因采样波动频繁误报红灯。")
```

**动手改一改**（纯离线重算 `T.gate`，零 API 花费，1 秒出结果）：
- **改动**：把本格第一行的 `margin=0.05, cost_ratio=1.2` 分别改成 `margin=0.01`（过严）或 `cost_ratio=3.0`（放宽成本），重新运行看 `v2-short` 和 `v3-friendly` 的放行/拦截状态如何翻转。
- **预期**：`margin=0.01` 时即使真实性能没退化，配对区间下界也极易跌破 −1% 触发误报拦截；`cost_ratio=3.0` 时 `v3-friendly` 会被放行，暴露「没加忠实度检查项」的漏洞。
- **说明**：门禁阈值必须匹配样本量的 MDE，并且把所有不可接受的退化维度（质量、忠实度、成本、延迟）都写进检查项。

读要点：`v3-friendly` 准确率最高，却因为成本翻倍被拦下——但更要紧的是，这道门禁**根本没有测忠实度**：第 6 课已经测出这种「热情、可补充常识」的提示词 faithfulness 很低，判官只看「结论是否一致」就放过了它多编的内容。门禁只能拦住它测了的东西，所以检查项要覆盖所有不可接受的失败模式（这里应该加一项 ragas faithfulness 或「无资料外承诺」规则）。

再看分辨率：几十条题的回归集，MDE 在十个百分点上下——门禁只能拦住**大的回归**，小的退化会漏过。这是有意识的取舍：回归集要小到每个 PR 都跑得起，再用更大的离线集定期跑、线上监控兜底。margin、成本倍数、延迟阈值都应该写进配置、随评估集一起版本化。

> 思考：`v2-short` 如果准确率掉了 3 个点但成本降了一半，非劣效门禁（margin 5 个点）会放行。这个决定应该由门禁自动做，还是要人拍板？

## 写进 CI
门禁脚本读两份 inspect 日志（主干基线 + 本次 PR），调同一个 `gate()`，不通过就以非零码退出；CI 只在提示词、检索、Agent 代码或评估集变动时触发，日志作为构建产物保存，方便事后复查。

```python
ss.code(T.GATE_SCRIPT, "python", "evals/eval_gate.py")
ss.code(T.CI_YAML, "yaml", ".github/workflows/eval-gate.yml")
import json
report = {"manifest": T.manifest(items, "v2-short"), "baseline": "v1-grounded", "candidate": "v2-short", "pass": gates["v2-short"][1],
          "checks": [[c[0], c[1], c[2], bool(c[3])] for c in gates["v2-short"][0]], "logs": {v: lg.location.split("/")[-1] for v, lg in logs.items()}}
p = E.DATA / "gate" / "gate_report.json"
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(report, ensure_ascii=False, indent=2))
ss.code(p.read_text(), "json", "这次门禁的报告（存档在 llm_eval_data/gate/）")
ss.note("看 JSON 报告里的 `manifest` 和 `logs` 字段：CI 每次放行或拦截都把原始 `.eval` 日志名和内容哈希焊进产物，出线上事故时 1 分钟就能回溯到具体哪次 PR 放行了哪个样本。")
```

> 思考：CI 每跑一次都要真实调用模型、花钱。如果一天有 50 个 PR，你会怎么控制门禁的成本？（提示：第 0 课的磁盘缓存、只跑受影响的子集、夜间跑全量。）

## 上线之后：A/B 要多少流量，线上怎么盯
离线门禁通过后，真正的裁判是线上指标（问题解决率、转人工率、用户评分）。A/B 的样本量公式和第 2 课的 MDE 一样，只是 $n$ 变成每组的流量——而线上指标的基线和噪声往往让所需流量大得惊人。

```python
import math
def ab(base):
    lifts = [0.005, 0.01, 0.02, 0.03, 0.05]
    need = [(d, 2.8 ** 2 * 2 * base * (1 - base) / d ** 2) for d in lifts]
    return {"每组需要的会话数": need}, f"基线解决率 {base:.0%}：检测 +1 个点需每组约 {need[1][1]:,.0f} 个会话；日流量 5000、对半分流，要跑 {need[1][1] / 2500:.0f} 天"
ss.sweep(ab, [0.5, 0.7, 0.85, 0.95], param="基线解决率", title="线上 A/B：想检测的提升 vs 每组所需会话数", x="想检测的提升（绝对值）", y="每组会话数", start=0.7)
ss.table([["抽样在线判官", "每天随机抽 1–5% 的会话，用离线验证过的判官打 faithfulness / 是否解决", "判官漂移：定期在金标准上重测 kappa"],
          ["用户信号", "点踩、转人工、重复提问、会话时长", "有偏：不满意的用户不一定反馈"],
          ["护栏指标", "拒答率、泄密规则命中、越权写操作次数、成本 / 延迟分位数", "超阈值直接告警或回滚"],
          ["回流", "线上失败样本人工复核后进入回归集（第 8 课），评估集版本 +1", "防止回归集只覆盖老问题"]],
         cols=["线上手段", "做法", "注意"], title="线上评估与监控")
ss.note("拖动滑块看曲线左端（+0.5% / +1% 提升）：线上 A/B 检出 1 个百分点往往要每组上万会话、跑一两周；常见误读是凡改动都直接开 A/B，或者离线回归集长期不与线上真实指标校准。")
```

读要点：线上 A/B 检测 1 个点的提升往往要跑一两周；所以绝大多数改动靠**离线门禁**筛掉，只有少数值得的才上 A/B。离线集和线上指标之间的相关性也要定期检验：离线涨了线上不涨，说明评估集已经和真实流量脱节。

> 思考：你的离线回归集准确率三个月涨了 15 个点，线上解决率只涨了 1 个点。列出至少三种可能的原因，以及分别怎么验证。

### 对照与防坑：小实验 vs 工业界落地
| 维度 | 课程小实验（约 30 题） | 工业界 CI 回归门禁与线上监控 | 常见坑 |
|---|---|---|---|
| CI 门禁误报 | 单次 PR 对比 3 个版本 | 每天数十个 PR 并发触发门禁 | 采样温度 > 0 + 样本量小 + 阈值卡太死，导致开发者习惯性重跑 CI 直到蒙混过绿（「重跑刷绿」） |
| 成本与分层门禁 | 一套集合跑完全部检查 | PR 跑轻量冒烟集（秒级/低成本），合并后夜间跑全量集 + 红队集 | 每个微小的文案 PR 都触发全量大模型评测，CI 排队半小时且月账单失控 |
| 离线与线上脱节 | 静态人工 + 合成题 | 线上点踩/转人工样本按周人工复核回流，评估集版本号递增 | 离线集半年不更新，变成团队刷分工具，离线连涨而线上体验原地踏步 |

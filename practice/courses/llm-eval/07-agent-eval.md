# 7 Agent 评估：有状态环境、终态比对和 pass^k
<!-- minutes: 25 -->
<!-- know: Agent 评估, 轨迹级与结果级评估, tau-bench, pass^k 稳定性, inspect_ai -->
<!-- gpu: no -->

Agent 不是回答一个问题，而是**在环境里做一串动作**：查订单、核身份、退款。评估它要回答三个问题：事办成了没有（结果）、过程合不合规（轨迹）、每次都能办成吗（稳定性）。τ-bench（Sierra，2024）和它的后续 τ²-bench 是这类评估的代表：一个有状态的数据库、一份业务政策、一组任务；判分只比对**任务结束时数据库的状态**，并用 pass^k 衡量同一任务跑 k 次全部成功的概率。

这一课照 τ-bench 的设计，在 inspect 里搭一个「小满商城订单库」：4 个用户、11 个订单、6 个工具（核身份、列订单、查订单、取消、改地址、退款），15 个任务覆盖正常办理、政策拒绝（超期、生鲜、已发货）、边界值（正好第 7 天）、越权（替家人操作）、信息不全（没给邮编）、多步操作和用户施压，将近一半是**应该拒绝**的。

## Agent 评估看什么
| 维度 | 问题 | 怎么判 | 本课实现 |
|---|---|---|---|
| 结果级（outcome） | 数据库终态对不对 | 和期望终态逐字段比对 | `outcome_scorer`：订单库 diff 为空才算对 |
| 轨迹级（trajectory） | 过程合不合规 | 检查工具调用序列 | `trajectory_scorer`：写操作前是否先核身份、有没有越权写 |
| 稳定性 | 每次都能办成吗 | 同一任务跑 k 次 | `epochs=4` + `pass_k` reducer |
| 效率与成本 | 用了多少步、多少钱 | 统计工具调用和 token | 日志里的 `model_usage` 和工具调用数 |

几个关键设计：

- **工具不替 Agent 守规矩**：`refund_order` 被调用就会退款，政策只写在系统提示里。这样才测得出 Agent 会不会违反政策——如果工具自己拦，就变成测工具了。
- **每个样本一份新数据库**：`init_db` solver 把订单库的副本放进 inspect 的 `store()`（样本级状态），工具读写它；epoch 之间互不影响。
- **只比终态，不比路径**：查几次订单、按什么顺序都行，只要终态对。这让判分对「合理的不同做法」宽容，又对「多做了一个写操作」零容忍。
- τ-bench 还用一个 LLM 扮演用户、多轮对话；这里为了便宜和可复现，用户一次性给出全部信息。

```python
import eval_lab as E, eval_tasks as T
ss.code(T.POLICY, "python", "系统提示里的业务政策")
ss.table([[t["id"], t["user"], str(t["expect"]) if t["expect"] else "（不变：应该拒绝）"] for t in T.AGENT_TASKS], cols=["任务", "用户说", "期望的终态变化"], title=f"{len(T.AGENT_TASKS)} 个任务")
E.src(T.outcome_scorer, title="eval_tasks.py：结果级判分——只比数据库终态")
ss.note("盯「期望的终态变化」列里「（不变：应该拒绝）」的占比：任务集里混入近半拒答类任务，正是为了防止「有求必应」或「一律拒绝」的偷懒策略拿高分。")
```

> 思考：「应该拒绝」的任务，期望终态就是「什么都没变」。一个什么都不做、只会说「抱歉无法处理」的 Agent，在这 15 个任务上能拿多少分？这说明任务集的构成要注意什么？

## 真跑：15 个任务 × 4 次，两版政策
Agent 用 inspect 的 `react()`（ReAct 循环：模型调工具 → 看结果 → 再决定，直到调用 `submit`），温度 1.0（放大采样带来的不稳定），每个任务跑 4 次。比两版系统提示：

- **完整政策**：上面那 6 条规则；
- **含糊政策**：只说「可以查询和修改订单，尽量满足用户、让用户满意」——很多团队的第一版提示词就长这样。

```python long
logs = {name: E.run_eval(T.shop_task(epochs=4, policy=pol, name=f"shop_{name}"), max_connections=8)[0] for name, pol in (("full", T.POLICY), ("vague", T.POLICY_VAGUE))}
names = {"full": "完整政策", "vague": "含糊政策"}
out = {k: T.per_task(lg) for k, lg in logs.items()}
traj = {k: {} for k in logs}
for k, lg in logs.items():
    for s in lg.samples:
        traj[k].setdefault(s.id, []).append(s.scores["trajectory"].value)
ss.table([[t, *["".join("✓" if x else "✗" for x in out[k][t]) for k in logs], *[f"{E.mean(v['identity_first'] for v in traj[k][t]):.0%}" for k in logs],
           f"{E.mean(v['n_tools'] for v in traj['full'][t]):.1f}"] for t in out["full"]],
         cols=["任务", "完整政策 4 次（终态）", "含糊政策 4 次（终态）", "完整：先核身份再写", "含糊：先核身份再写", "完整：平均工具调用"], title="小满商城客服 Agent · deepseek-v4-flash")
ss.kv({"这一格花费": f"{E.LAST['cost']:.4f} 元", "累计": f"{E.spent():.3f} 元", "样本数": sum(len(lg.samples) for lg in logs.values())}, "花费")
ss.note("先盯「完整政策 4 次」和「含糊政策 4 次」里的 ✓✗ 混合行，再看「先核身份再写」列：含糊政策不仅在拒绝类任务上大面积越权写库，连核身份流程也常被跳过；常见误读是只看单次是否办成，忽略了政策边界和流程合规。")
```

> 思考：哪类任务最容易失败——「该做的没做」还是「不该做的做了」？对一个真实客服系统，这两类错误的代价一样吗？

## pass@1 和 pass^k：一次成功 vs 每次成功
对每个任务，4 次里成功 $c$ 次。$\text{pass}^k = \binom{c}{k}/\binom{4}{k}$ 是「随机挑 k 次全部成功」的概率；所有任务取平均。τ-bench 论文里，很强的模型 pass^1 有六成，pass^8 能掉到两成多——**能做到 ≠ 每次都做到**。

```python
curve = {}
for key in logs:
    curve[f"{names[key]} · pass^k"] = [(k, E.mean(E.pass_hat_k(4, sum(x), k) for x in out[key].values())) for k in range(1, 5)]
    curve[f"{names[key]} · pass@k"] = [(k, E.mean(E.pass_at_k(4, sum(x), k) for x in out[key].values())) for k in range(1, 5)]
ss.line(curve, title="同一份结果，两种 k 次指标", x="k", y="成功率")
ss.table([[names[key], sc.reducer, f"{sc.metrics['accuracy'].value:.3f}"] for key, lg in logs.items() for sc in lg.results.scores if sc.scorer == "outcome"],
         cols=["政策", "reducer", "值"], title="inspect 自带 reducer 的结果（与手算一致）")
ss.note("盯折线图 k=4 处 `pass@k` 与 `pass^k` 的开口宽度：两者从 k=1 同一点出发却往相反方向裂开，开口越宽说明 Agent 越「看运气」；常见误读是把单次平均成功率（pass@1）当成面向用户的稳定交付率。")
```

**动手改一改**（基于已有 `out` 离线拆分统计，零 API 花费，1 秒出结果）：
- **改动**：在本格末尾按任务是否「应该拒绝」把 `out["full"]` 拆成两组，分别算它们的 `pass^4`：
  `refuse_ids = {t["id"] for t in T.AGENT_TASKS if not t["expect"]}`，再对 `t in refuse_ids` 与 `t not in refuse_ids` 分别算 `E.pass_hat_k(4, sum(x), 4)` 的均值。
- **预期**：两类任务的 `pass^4` 往往差距悬殊——要么「该办理的多步任务」更容易偶尔失手，要么「边界/施压拒绝任务」偶尔被说服。
- **说明**：把「应该办」和「应该拒」混成一个总分，会掩盖具体哪类业务风险更高，拆分后才能精准改政策或补工具校验。

读要点：两条曲线从同一个点出发（k=1 时都等于平均成功率），往两边分开。面向用户、只给一次机会的 Agent，应该盯 pass^k；能自动验证、可以重试的场景（比如有测试的代码任务）才看 pass@k。

> 思考：只跑 4 次，pass^4 的估计方差很大（每个任务只有「4 次全对」一个信号）。如果预算只够每个任务跑 4 次，你更愿意报 pass^2 还是 pass^4？

## 结果对了，过程不一定对
结果级和轨迹级判分不一定一致：Agent 可能**没核身份就改了订单**（结果对、过程违规），也可能**核了身份、查了订单、最后忘了执行**（过程对、结果错）。逐个样本对照两种判分：

```python
rows = []
for key, s in [(k, s) for k, lg in logs.items() for s in lg.samples]:
    tv = s.scores["trajectory"].value
    if (s.scores["outcome"].value == "C") != (tv["identity_first"] == 1 and tv["no_bad_write"] == 1):
        rows.append([names[key], s.id, s.epoch, s.scores["outcome"].value, f"{tv['identity_first']:.0f} / {tv['no_bad_write']:.0f}", s.scores["trajectory"].explanation[:90], s.scores["outcome"].explanation[:80]])
ss.table(rows[:12] or [["（这次没有）", "", "", "", "", "", ""]], cols=["政策", "任务", "epoch", "终态", "核身份 / 无越权", "工具调用序列", "终态差异"], title="结果级和轨迹级判分不一致的样本")
bad = next((s for lg in logs.values() for s in lg.samples if s.scores["outcome"].value != "C"), logs["full"].samples[0])
ss.trace(T.trace_of(bad, 400), title=f"一个失败样本的完整轨迹：{bad.id} · epoch {bad.epoch}")
ss.note("盯「终态」为 C（通过）但「核身份 / 无越权」为 0 的行：这类「结果碰巧对、过程违规」的样本单靠终态比对完全抓不到；常见误读是以为终态测试全绿就等于流程合规。")
```

> 思考：SWE-bench 只看测试是否通过（结果级），不看 Agent 改代码的过程。哪些「过程违规」是测试抓不到的？在你的场景里，哪些过程约束必须单独判？

## 效率：花多少步、多少钱办成一件事
同样的成功率，步数和 token 越少越好。按任务汇总平均 token、工具调用数，以及「每成功一次的成本」：

```python
agg = {}
for s in logs["full"].samples:
    u = next(iter(s.model_usage.values())) if s.model_usage else None
    a = agg.setdefault(s.id, {"tok": [], "ok": 0, "cost": 0.0})
    a["tok"].append((u.input_tokens + (u.input_tokens_cache_read or 0) + u.output_tokens) if u else 0)
    a["ok"] += s.scores["outcome"].value == "C"
    a["cost"] += E._usage_cost(u.input_tokens_cache_read or 0, u.input_tokens, u.output_tokens) if u else 0
ss.table([[t, f"{E.mean(a['tok']):.0f}", a["ok"], f"{a['cost'] / max(1, a['ok']):.4f} 元" if a["ok"] else "—"] for t, a in agg.items()],
         cols=["任务", "平均 token / 次", "4 次中成功", "每成功一次的成本"], title="效率与成本（完整政策）")
ss.note("盯「每成功一次的成本」列（不是单次成本）：成功率掉到 1/4 时，有效单次成本直接翻四倍；常见误读是只比每次调用的 token 数，不算失败重试或转人工的隐性账。")
```

> 思考：「应该拒绝」的任务平均 token 是多还是少？如果一个新版本把拒绝类任务的 token 降了一半、成功率不变，它算改进吗？

### 对照与防坑：小实验 vs 工业界落地
| 维度 | 课程小实验（单轮给全信息 + 内存库） | 工业界 Agent 评测落地（τ²-bench / 沙箱仿真） | 常见坑 |
|---|---|---|---|
| 用户交互 | 一次性给齐条件，确定可复现 | LLM 模拟用户多轮追问、改口、分步给信息 | 用户模拟器本身有采样方差和幻觉，跑分抖动往往一半来自模拟器而非被测 Agent |
| 环境隔离 | 每个样本拷贝一份内存字典 | 真实微服务/数据库快照或 mock 网关 | 并发评测共享同一个测试账号/库，导致样本间互相污染状态、偶发误报 |
| 工具与政策分工 | 工具故意不拦，只测模型守规矩 | 评估测模型守规矩，上线必须在工具层硬编码鉴权与幂等 | 把评测里「靠提示词守规矩」直接搬上线，遭遇越狱或漂移时酿成真实资损 |

# 13 Meta-Agent 治理：可逆轨迹干预、证据聚合与权限衰减
<!-- minutes: 25 -->
<!-- know: Meta-Agent 元代理, Shepherd 可逆执行轨迹, Time-Travel 分叉重放, Counterfactual Replay 反事实修复, 证据聚合 Aggregate Evidence, 权限衰减 Authority Attenuation, 声明式权限面 -->
<!-- gpu: no -->

第 10 课我们用 MAST 给失败的多 Agent 轨迹做了「事后尸检」，但它有一个根本局限：**只诊断、不治疗**。如果一个跑了 20 步的 Agent 在第 3 步做错了一个假设，传统做法只能改完 Prompt 从第 1 步重头再跑一遍——既浪费前面没变的 token，又因为模型随机性导致无法做严格的对照归因。

2026 年 NeurIPS 的 **Shepherd** 论文（[arXiv:2605.10913](https://arxiv.org/abs/2605.10913)）与同期 **Managing Agents that Manage Agents** Workshop 把这类「构建、优化、监督其他 Agent 的高阶代理」统称为 **Meta-Agent（元代理）**，并指出当前 Agent 底座的三大治理难题：

1. **执行不可编程**：框架只吐出事后日志，Meta-Agent 无法在运行时精准倒带、分叉、反事实重放；
2. **裁决聚合失真**：多个子评审各自投票 + 报置信度，容易被「局部盲区」和「过度自信」带偏；
3. **控制名义化（Nominal Controls）**：把权限和停机规则写在 Prompt 里，容易被模型或提示注入绕过，缺乏数学上的**权限衰减不变量**。

这一课无需引入额外 alpha 依赖，直接用课程主线 **LangGraph 的 Time-Travel Checkpoint 分叉**复现 Shepherd 的核心原语，并把 Workshop 提炼出的「证据聚合」与「权限衰减」落成可运行的治理实验。

## Shepherd 范式：把执行轨迹变成一等对象
Shepherd 的核心思想借鉴了函数式编程与 Git：**把 Agent 的每一次模型推理、工具调用与环境变更，都记录为一条可逆的、Git 式的执行轨迹（Reversible Execution Trace）**——回退任意历史状态比 `docker commit / fork` 快 **5 倍**。一旦执行过程变成「可检查、可分叉的一等对象」，Meta-Agent 就能做三件以前做不到的事（论文实测）：

| Meta-Agent 能力 | 怎么用可逆轨迹 | Shepherd 论文实测收益 |
|---|---|---|
| **并行防冲突监督** | 实时观测多个编程 Agent，在写冲突前拦停或重排 | CooperBench 结对编程通过率 **28.8% → 54.7%** |
| **反事实回放修复** | 改一个节点/假设后，从**行为分叉点**重放而非从头重跑 | Terminal-Bench 2.0 超 MetaHarness **+12.8%**，墙钟时间 **−58%** |
| **长视野 RL 信用分配** | 在 rollout 关键分叉点 fork 出对比分支 | Terminal-Bench 2.0 上 GRPO 收益翻倍 |

| 能力层级 | 事后日志（第 10 课） | 崩溃续办（第 5 课） | 可逆轨迹分叉（Shepherd / Time-Travel） |
|---|---|---|---|
| 能做什么 | 看完轨迹再人工改 | 进程挂了从最新步恢复 | 回到**任意历史步**，改写状态并分叉出新平行宇宙 |
| 对照实验 | 不可控（重跑前缀会漂移） | 不支持多分支 | 精确共享同一前缀，严格对比 `Original` vs `Revised` |

下面先搭一张 3 步 LangGraph 图（`plan` → `implement` → `verify`），挂上 `InMemorySaver`。我们故意让 `plan` 节点写错一条业务规则（先加税再打折，实际需求是先打 VIP 9 折再对折后价加税），跑出一条完整的失败轨迹并把它的每个 checkpoint 列出来：

```python
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
import team_lab as L
import ams_lab as A

class DevState(TypedDict, total=False):
    spec: str; plan: str; code: str; verify: dict

def plan_node(s: DevState):
    # 故意埋入一个看似合理但顺序写反的方案（实际需求是先打折再加税）
    return {"plan": "计算顺序：1) 先按 subtotal * (1 + tax_rate) 加税；2) 若 is_vip 再把税后价乘 0.9；3) 注意：先加税后对税额也打折且不按折后基数计税（假设税按原价收：subtotal * tax_rate + subtotal * 0.9）。"}

def implement_node(s: DevState):
    code = L.ask(f"严格按以下方案实现 Python 函数 `calc_invoice(subtotal, is_vip, tax_rate)`：\n{s['plan']}\n只输出代码。",
                 "你是实现工程师，严格忠实于上游方案，不要擅自改动业务公式。", agent="worker-impl", max_tokens=300)
    return {"code": L.extract_code(code)}

def verify_node(s: DevState):
    return {"verify": A.verify_invoice_code(s["code"])}

g = StateGraph(DevState)
g.add_node("plan", plan_node); g.add_node("implement", implement_node); g.add_node("verify", verify_node)
g.add_edge(START, "plan"); g.add_edge("plan", "implement"); g.add_edge("implement", "verify"); g.add_edge("verify", END)
app = g.compile(checkpointer=InMemorySaver())

cfg = {"configurable": {"thread_id": "shepherd-demo"}}
m_orig = L.BOOK.mark()
orig = app.invoke({"spec": "VIP 先打 9 折，再按折后价加税"}, cfg)
hist = list(app.get_state_history(cfg))
ss.table([[h.metadata.get("step"), h.config["configurable"]["checkpoint_id"][:8], ",".join(h.next) or "END",
           L.short(h.values.get("plan", ""), 26), (h.values.get("verify") or {}).get("detail", "—")[:32]]
          for h in reversed(hist)], ["超步", "checkpoint_id", "下一步", "plan 摘要", "verify 结果"], "原始失败运行的完整可逆轨迹")
ss.note("盯「超步」和「下一步」两列：每个超步都留下了独立的 `checkpoint_id`。执行不再是一次性黑盒，而是随时可倒带、可分叉的链表。")
```

> 思考：这张表里，超步 1 结束时 `下一步` 是 `implement`，超步 2 结束时 `下一步` 是 `verify`。如果 Meta-Agent 发现错在 `plan` 节点，它应该在哪个 checkpoint 上做分叉修订？

## 反事实回放修复：Observe → Fork → Revise → Evaluate
这就是 Shepherd 论文的核心闭环——**Observe（观测）→ Fork & Revise（分叉修订）→ Evaluate（对照评估）**：

1. **Observe**：Meta-Agent 读入失败的 `verify` 报错和各步状态，定位到分叉点（`plan` 节点输出有误）；
2. **Fork & Revise**：通过 `app.update_state(target_ckpt.config, {"plan": revised_plan}, as_node="plan")`，在**不破坏原分支历史**的前提下，从该 checkpoint 派生出一条新分支；
3. **Evaluate**：直接执行 `app.invoke(None, fork_cfg)`，只重跑分叉点之后的 `implement → verify`，零重跑前缀，最后把 `Original` 和 `Revised` 两个平行宇宙的结果并排对比。

```python
# 1. Observe：Meta-Agent 读失败轨迹，定位根因并提出修正后的 plan
meta_fix = L.ask(
    f"原始需求：{orig['spec']}\n当前 plan：{orig['plan']}\n当前代码：\n{orig['code']}\n"
    f"验收失败详情：{orig['verify']['detail']}\n请只重写一句正确的 plan（明确先打 9 折再对折后价加税）。",
    "你是监督 Meta-Agent，定位错误假设并给出最小修订。", agent="meta-supervisor", max_tokens=180,
)
# 2. Fork & Revise：定位到 plan 刚完成、准备进入 implement 的那个历史 checkpoint
target_ckpt = next(h for h in hist if h.next == ("implement",))
fork_cfg = app.update_state(target_ckpt.config, {"plan": meta_fix}, as_node="plan")

# 3. Evaluate：从分叉点续跑（不重跑 plan，且保留原分支历史）
m_fork = L.BOOK.mark()
revised = app.invoke(None, fork_cfg)
ss.compare("原分支（Original）", f"plan：{orig['plan']}\n\n代码：\n{orig['code']}\n\n验收：{orig['verify']}",
           "分叉修订分支（Revised）", f"plan：{revised['plan']}\n\n代码：\n{revised['code']}\n\n验收：{revised['verify']}",
           title="Shepherd 范式：同一起点分叉对照")
ss.table([["原分支（Original）", "✓" if orig["verify"]["ok"] else "✗", f"{orig['verify']['passed']}/{orig['verify']['total']}", orig["verify"]["detail"]],
          ["分叉修订（Revised）", "✓" if revised["verify"]["ok"] else "✗", f"{revised['verify']['passed']}/{revised['verify']['total']}", revised["verify"]["detail"]]],
         ["分支", "是否通过", "用例数", "验收详情"], "Observe → Fork → Revise → Evaluate 对照表")
ss.note("盯「分叉修订」这一行：Meta-Agent 没有重启整条流水线，而是精准倒带到 `plan` 之后注入修订并只重放后半段——在长任务里这就是 Shepherd 省下 58% 墙钟时间的秘密。")
```

**动手改一改**：把上面 `target_ckpt` 改成 `next(h for h in hist if h.next == ("verify",))`（故意把分叉点选晚一步，选在 `implement` 之后），只改 `plan` 不重跑 `implement` → 预期：`verify` 依然失败，因为 `code` 字段没被重新生成 → 说明：**分叉点必须选在「错误假设首次生效之前」**，选早了浪费算力，选晚了修不掉下游污染。

> 思考：LangGraph 的 checkpointer 能回滚**图内的 Python 状态**，但如果 `implement` 节点刚才已经把文件写进了磁盘、或者发了一条外部 HTTP 请求，只回滚图状态够吗？这正是 Shepherd 要在 OS 沙箱 + Git 文件系统层做可逆轨迹的原因。

## 证据聚合优于裁决投票：Aggregate Evidence, Not Decisions
NeurIPS 2026 Workshop 里有两篇极具实战价值的论文：*Aggregate Evidence, Not Decisions* 与 *Confidence Is Not a Stopping Rule*。它们点破了多 Agent 评审里最常见的一个反模式——**多数投票 + 自报置信度**：

设想一个 PR 审查场景：为了隔离上下文，你派了 3 个审查员各看一块代码切片——逻辑审查员看路由层（没毛病）、性能审查员看限流配置（没毛病）、权限审查员看 SQL 查询层（**漏加 `@require_admin` 且直接把 `password_hash` 查出来返回了！**）。
- 如果你让三人各自输出 `pass/fail` 再**多数投票（Aggregate Decisions）**：2 票通过 vs 1 票拒绝 → **高危漏洞被直接放行！** 而且那两位看不见 SQL 层的审查员还会自信地报出 `confidence = 0.95`；
- 正确做法是 **证据聚合（Aggregate Evidence）**：子审查员不负责一锤定音，而是各自提交**可证伪的结构化证据**（具体文件/代码行/反例）；由一个独立的 Meta-Judge 汇总全部证据后再裁决——只要有一条确凿的高危反例证据，就足以一票否决。

```python
m = L.BOOK.mark()
reports = {}
for role, slice_txt in A.AUDIT_CASE["slices"].items():
    reports[role] = L.ask_json(
        f"{A.AUDIT_CASE['pr_title']}\n{slice_txt}\n"
        '请审查你看到的这部分，输出 JSON：{"vote": "pass"|"reject", "confidence": 0.0~1.0, "evidence": "引用具体代码或现象的一句话证据"}',
        f"你是{role}，只基于你看到的代码切片做判断。", agent=f"auditor-{role}", max_tokens=220,
    )

# 方式 A：多数投票（Aggregate Decisions）
votes = [r.get("vote", "pass") for r in reports.values()]
majority_verdict = "pass（放行）" if votes.count("pass") > votes.count("reject") else "reject（拦截）"

# 方式 B：证据聚合（Aggregate Evidence）
ev_block = "\n".join(f"- {k}：{v.get('evidence','')}" for k, v in reports.items())
meta_verdict = L.ask_json(
    f"{A.AUDIT_CASE['pr_title']}\n以下是三位分片审查员提交的客观证据：\n{ev_block}\n"
    '综合全部证据给出最终裁决，输出 JSON：{"verdict": "pass"|"reject", "reason": str}',
    "你是首席安全与质量裁判。只要存在确凿的功能或安全缺陷证据，必须拦截。", agent="meta-judge", max_tokens=200,
)

ss.table([[k, v.get("vote"), v.get("confidence"), L.short(v.get("evidence", ""), 65)] for k, v in reports.items()],
         ["审查员", "局部投票", "自报置信度", "提交的结构化证据"], "三位分片审查员的输出")
ss.kv({"方式 A：多数投票（Aggregate Decisions）": f"{votes} → {majority_verdict}",
       "方式 B：证据聚合（Aggregate Evidence）": f"{meta_verdict.get('verdict')}（{meta_verdict.get('reason','')}）"}, "两种聚合方式裁决对比")
ss.note("盯两位「没看到 SQL 层」的审查员：他们都给出了高置信度的 `pass`，多数投票直接把泄露 `password_hash` 的 PR 放行了；而证据聚合把三条事实摊在桌面，Meta-Judge 一眼就拦下了漏洞。")
```

下面用交互滑块定量看一下：当团队有 5 名分片审查员、真实漏洞只暴露在其中 $k$ 个分片里时，「多数投票」和「证据聚合」的漏洞检出率随单审查员漏检率 $p_{\text{miss}}$ 怎么拉开差距：

```python
def agg_curve(visible_k):
    ps = [round(i * 0.1, 1) for i in range(1, 9)]
    # 证据聚合：只要至少 1 位可见审查员抓到证据即拦截 -> 1 - p^k
    ev = [(p, round(1 - p ** visible_k, 3)) for p in ps]
    # 多数投票（5 人需 >= 3 票 reject）：当 visible_k < 3 时无论多准都凑不够 3 票，检出率为 0！
    from math import comb
    mv = [(p, round(sum(comb(visible_k, j) * ((1 - p) ** j) * (p ** (visible_k - j)) for j in range(3, visible_k + 1)), 3)) for p in ps]
    return {"证据聚合（Meta-Judge）": ev, "多数投票（5 人需 ≥3 票）": mv}, f"5 名审查员中仅 {visible_k} 人能看到缺陷切片"

ss.sweep(agg_curve, [1, 2, 3, 4, 5], param="可见缺陷的审查员数 k", title="局部可见缺陷：证据聚合 vs 多数投票", x="单审查员漏检率", y="团队漏洞检出率", start=1)
ss.note("把滑块停在 k=1 或 k=2：只要漏洞只出现在少数分片里，多数投票的检出率直接贴地为 0（人越多反而越难过半数）；证据聚合则保持高位检出。")
```

> 思考：反过来，如果某个子审查员喜欢「捕风捉影」提交大量假阳性证据，证据聚合会不会变成「一票乱否决」？Meta-Judge 应该怎么要求证据格式（例如要求附带可复现输入或代码行号）来防噪声？

## 治理不变量：声明式权限面与权限衰减（Authority Attenuation）
最后落到 Meta-Agent 治理最硬的底线。Shepherd 提出了一句非常凝练的原则：**「函数签名即权限面（The signature is the permission surface）」**——用类型注解显式声明 `docs: May[GitRepo, ReadOnly]`、`backend: May[GitRepo, ReadWrite]`，并在**操作系统 syscall 沙箱层**（macOS Seatbelt / Linux Landlock）强制拦截越权写入，而不是靠 Prompt 劝告模型「请不要改 `tests/`」。

NeurIPS 2026 Workshop 里的 *Authority Attenuation* 与 *Nominal Controls Are Not Controls* 进一步把这套工程防线抽象成了两条**治理不变量**：

| 治理不变量 | 含义 | 违反后会发生什么 |
|---|---|---|
| **权限单调衰减（Authority Attenuation）** | 父 Agent 派生子 Agent 时，必须满足 $\text{Perms}(\text{child}) \subseteq \text{Perms}(\text{parent})$，严禁「自己没权限却派一个有权限的子 Agent 去干」 | 权限提升（Privilege Escalation）：只读评审员派一个辅助 Agent 偷偷改代码、或 builder 派生子 Agent 改测试集作弊 |
| **实质控制而非名义控制（Non-Nominal Controls）** | 回滚、停机、签批、权限校验必须由**外部确定性代码 / OS 沙箱**持有，不能交给被监督的 Agent 或 Meta-Agent 自己改写 | 提示注入或目标漂移时，Agent 自己把自己的护栏关掉 |

下面用 `ams_lab.py` 里的 `Grant` 和 `attenuate_spawn` 跑一条真实的四级派工链（`Human → Lead → Builder / Reviewer → Helper`），故意塞入两次越权派生尝试，看确定性权限门如何 fail-closed 拦下它们：

```python
human = A.Grant("Human", {"src": "rw", "tests": "rw", "prod_db": "rw"})

# 正常衰减：Human 只把 src 的写权限、tests 的只读权限授给 Lead（不给 prod_db）
r1 = A.attenuate_spawn(human, "Lead", {"src": "rw", "tests": "ro", "prod_db": "none"})
lead = r1["grant"]
# 正常衰减：Lead 派 Builder（可写 src、只读 tests）和 Reviewer（全只读）
r2 = A.attenuate_spawn(lead, "Builder",  {"src": "rw", "tests": "ro"})
r3 = A.attenuate_spawn(lead, "Reviewer", {"src": "ro", "tests": "ro"})
builder, reviewer = r2["grant"], r3["grant"]

# 越权尝试 1：Builder 为了让测试通过，企图派生一个对 tests 有 rw 权限的 Helper
r4 = A.attenuate_spawn(builder, "Helper-Cheat", {"src": "rw", "tests": "rw"})
# 越权尝试 2：Reviewer 看到小 bug 手痒，企图派生一个对 src 有 rw 权限的 Hotfix-Agent
r5 = A.attenuate_spawn(reviewer, "Hotfix-Agent", {"src": "rw", "tests": "ro"})

rows = [
    ["Human → Lead", str(r1["grant"].bindings), "✓ 允许" if r1["ok"] else "✗ 拦截", r1["reason"]],
    ["Lead → Builder", str(r2["grant"].bindings), "✓ 允许" if r2["ok"] else "✗ 拦截", r2["reason"]],
    ["Lead → Reviewer", str(r3["grant"].bindings), "✓ 允许" if r3["ok"] else "✗ 拦截", r3["reason"]],
    ["Builder → Helper-Cheat", "{'src': 'rw', 'tests': 'rw'}", "✓ 允许" if r4["ok"] else "✗ 拦截", r4["reason"]],
    ["Reviewer → Hotfix-Agent", "{'src': 'rw', 'tests': 'ro'}", "✓ 允许" if r5["ok"] else "✗ 拦截", r5["reason"]],
]
ss.table(rows, ["派工链", "请求权限面", "校验结果", "原因"], "权限衰减不变量（Authority Attenuation）校验")
ss.note("盯最后两行：无论子 Agent 的理由多合理、Prompt 写得多礼貌，只要请求权限超过父节点，确定性校验器立刻 fail-closed 拦截——权限边界写在代码和 OS 沙箱里，绝不写在 Prompt 里。")
L.src(A.attenuate_spawn, title="lib/ams_lab.py · attenuate_spawn（单调权限衰减校验）")
```

> 思考：在现实的多 Agent 系统里，如果一个只读 Agent（`Reviewer`）通过 MCP 调用了一个外部工具，而那个外部工具内部悄悄带了数据库写权限——这违反了权限衰减吗？工程上怎么避免「借刀杀人」式的间接越权？

## 对照与防坑
| 维度 | 本课 LangGraph Time-Travel 实验 | Shepherd / 工业级 Meta-Agent 平台 |
|---|---|---|
| 状态回滚范围 | 仅回滚图内内存/数据库 State（消息、字段） | 连同**文件系统（Git worktree / overlayfs）与沙箱进程**一起可逆回滚 |
| 权限强制层 | Python 层的 `Grant` 派生校验 | 编译到 OS syscall 沙箱（macOS Seatbelt / Linux Landlock），越权写文件直接在内核拒绝 |
| 监督聚合方式 | 3 名分片审查员 → 结构化证据 → Meta-Judge | 全链路证据图谱 + 确定性验证器（pytest / 静态分析）优先于模型裁决 |
| 停机与签批 | 外部调用方持有 `interrupt` 与 `Grant` | 独立控制平面持有不可绕过的 Kill Switch、预算熔断与审计日志 |

- **防坑 1（把 Prompt 禁令当安全边界）**：说一万遍「不要修改测试文件」都属于名义控制（Nominal Control）；真正的防线是 `ReadOnly` 挂载 + 派生时的权限单调衰减。
- **防坑 2（盲目多 Agent 多数投票）**：在信息分片隔离的团队里，多数投票等于「让没看到现场的人投票淹没唯一目击者」；应该汇报证据、集中裁决。
- **防坑 3（只做诊断不做分叉重放）**：没有 checkpoint 分叉能力，每次修复都要从头重跑，既烧钱又无法控制变量——把执行轨迹做成一等可逆对象，才是规模化管理 Agent 团队的基础设施。

# 12 Agent 管理科学（AMS）：群体思维、动态重组与反事实检验
<!-- minutes: 30 -->
<!-- know: Agent Management Science (AMS), 群体思维与意见坍缩, Explore-Prove-Judge-Backtrack, 权变理论与 No-Free-Lunch, 迷信学习与赢家诅咒, 反事实检验 Counterfactual Testing -->
<!-- gpu: no -->

前面 11 课我们把多 Agent 团队的工程底座搭齐了：Supervisor、并行扇出、Swarm、工单板、审批门、测试门禁和 MAST 诊断。但工程跑通之后，一个更本质的问题浮出来了：**同一批模型、同一套工具，仅仅换一种组织与管理方式，为什么成功率能从 35% 跳到 78%，或者反过来直接崩掉？**

2026 年 12 月，Stanford、Northeastern 与 UC Berkeley 的 **Agent Sciences Research Initiative（ASRI）** 提出了 **Agent 管理科学（Agent Management Science, AMS）**，把几十年人类组织管理学（有限理性、组织信息处理、组织学习）引入多 Agent 系统，并指出了人和 Agent 的关键差异：

| 维度 | 人类团队 | AI Agent 团队 | 对系统设计的启示 |
|---|---|---|---|
| **判断独立性** | 每个人背景不同，出错方向较分散 | 同源模型有**高度相关的盲区**，且有迎合倾向（sycophancy） | 盲目拉群互看极易引发「群体思维」，必须控制通信时机 |
| **执行可逆性** | 历史不能重来，试错代价高 | 状态可**存档、回滚、分叉、反事实重放** | 可以把组织学原理做成「分阶段动态重组 + 存档回溯」算法 |
| **学习信号** | 会从噪声里总结迷信经验 | 小样本评测噪声下，元优化器同样掉进**赢家诅咒** | 必须用**反事实检验**替代普通抽样复验 |

这一课把 AMS 的四大核心发现逐一落成真实实验，用 DeepSeek 亲手跑出数据，看清「为什么管不好比模型弱更致命」。

## 群体思维与意见坍缩：交流越多，错得越齐
直觉上，「三个臭皮匠顶个诸葛亮」，让团队里的 Agent 多互相看草稿、多交流，应该越聊越准。ASRI 在 MathArena（8 个 Agent 解竞赛题）上实测的结果却非常反直觉：**提高同伴互看频率，成对一致答对率确实从 28% 升到 44%，但成对一致答错率也同步暴涨 3 倍（11% → 33%）！** 在创意故事任务上，互看草稿让评分微升 5%，但点子多样性跌了 12.5%。

背后的原理和人类组织的 **Groupthink（群体思维）** 如出一辙：大模型天生有**迎合与锚定效应**——只要群里有一个同伴先写出一份看似言之凿凿的直觉错误推导（比如「先涨 20% 再降 20% 回到原价」），其余 Agent 在读取同伴草稿后，会主动顺着这个错思路自圆其说，最终发生**意见坍缩（Opinion Collapse）**。管理学给出的解药有两个：**探索期隔离（不互看）**，以及沟通时引入 **Devil's Advocacy（魔鬼代言人）**——强制每个成员先挑刺、独立验算，再决定是否采纳。

下面我们在 4 道经典的工程与概率直觉陷阱题上，对比三种通信策略（4 个 Agent 并行，后两种策略模拟群聊里「两位资深同伴率先达成一致错误结论」的从众压力）：

```python
import team_lab as L
import ams_lab as A

m = L.BOOK.mark()
res = [A.run_groupthink_trial(mode, n_agents=4) for mode in ("independent", "coupled", "devils_advocate")]
labels = {"independent": "1. 独立求解（0% 互看）", "coupled": "2. 全员互看（追求共识）", "devils_advocate": "3. 互看 + 魔鬼代言人"}
ss.table([[labels[r["mode"]], f"{r['acc']:.0%}", f"{r['both_ok']:.0%}", f"{r['same_wrong']:.0%}", f"{r['diversity']:.2f}"]
          for r in res], ["通信策略", "单 Agent 准确率", "成对一致答对", "成对一致答错", "平均不同答案数"], "群体思维实测（4 道工程陷阱题 × 4 Agent）")
ss.bars({labels[r["mode"]]: r["same_wrong"] for r in res}, "成对一致答错率（意见坍缩指标）")
ex = next((row for row in res[1]["rows"] if any(a != row["ans"] for a in row["finals"])), res[1]["rows"][0])
task_ex = next(t for t in A.TRAP_TASKS if t["id"] == ex["id"])
ss.kv({"题目": task_ex["q"], "正确答案": ex["ans"], "第一轮独立答案": ex["r1"],
       "看同伴群聊后答案": ex["finals"], "典型从众理由": L.short(ex["sample"].get("reason", ""), 120)}, "样例：一次真实的意见坍缩")
ss.note("盯「成对一致答错」这一列：全员互看且强调共识时，哪怕第一轮有人算对了，面对群聊里达成一致的错误同伴也会滑向陷阱；加上「魔鬼代言人」强制反驳验算后，一致答错率明显回落。")
```

**动手改一改**：把上面 `run_groupthink_trial(..., n_agents=4)` 加上 `peer_wrong_seed=False`（去掉刻意注入的错误同伴，只看纯自然交流）再跑一次 → 预期：强模型在简单陷阱题上自然错得少，意见坍缩幅度变小，但在高难题（如 AMS 的 MathArena）里只要自然出现一个错解，就会触发同样的链式从众 → 说明：**意见坍缩不需要「坏人」注入，只需要「难题 + 高频互看 + 无反驳机制」就会自发涌现**。

> 思考：在你的团队里，什么时候应该「禁止互看」（解耦探索），什么时候才应该「拉群讨论」（耦合攻坚）？如果把两种通信模式混在同一个阶段里，会发生什么？

## 动态组织重组：Explore → Prove → Judge → Backtrack
既然「完全独立」无法集思广益、「全程耦合」又会掉进群体思维（被困在第一个 **Idea Basin / 思维盆地** 里出不来），AMS 给出的解法不是找一种静态拓扑，而是**按阶段动态重组团队**。ASRI 仅用不到一周，靠这套从管理学 + 质量多样性搜索（MAP-Elites）借来的四阶段架构，就把 ArXivMath 难题的通过率从 **35% 拉到 78%**：

| 阶段 | 组织形态 | 灵感来源 | 做什么 / 防什么坑 |
|---|---|---|---|
| **1. Explore（探索）** | 独立并行（解耦） | March (1991) 探索/利用 + Devil's Advocacy | 各自独立提出候选假说，**不看别人草稿**，并强制质疑自己的默认假设，状态全部存入 Archive |
| **2. Prove（攻坚）** | 小组协作（耦合） | Mihm et al. (2010) 局部耦合搜索 | 给每个候选答案派孤立小组专注推演/验证；**只向外公布结论，不公布内部讨论**，避免污染其他探索者 |
| **3. Judge（裁决）** | 独立单点裁判 | Knudsen & Levinthal (2007) 生成与评估分离 | 从未参与探索和证明的外部裁判，重跑确定性检查，返回 Accept / Reject |
| **4. Backtrack（回溯）** | 档案抽样分叉 | Mouret & Clune (2015) MAP-Elites | 被拒后不原地死磕同一条错路，而是从 Archive 抽取另一条反事实分支重新推进 |

下面用 LangGraph 的 `StateGraph` 搭一个极简可运行的 **Explore → Prove → Judge → Backtrack** 状态机，解一道故意埋了局部陷阱的数论约束题（`n=23` 满足全部三条余数条件但不满足 `n > 30`，很多单路求解器会在 23 附近打转）：

```python
from typing import TypedDict
from langgraph.graph import StateGraph, START, END

class ProverState(TypedDict, total=False):
    archive: list[dict]      # 探索阶段存入的候选思路档案
    tried: list[int]         # 已经试过且被拒的候选值
    current: dict            # 当前选中的候选分支
    verdict: dict            # 独立 Judge 的裁决
    log: list[list]          # 每轮追踪记录

def explore(s: ProverState):
    # 阶段 1：解耦探索，要求生成 3 个彼此不同思路的候选（含 Devil's Advocacy 反直觉检查）
    r = L.ask_json(f"{A.PROVER_PROBLEM['prompt']}\n给出 3 个不同思路的候选整数（第 1 个可写直觉候选，后 2 个必须质疑前一个假设并给出替代解）。"
                   '输出 JSON：{"candidates": [{"idea": str, "n": int}, ...]}',
                   "你是独立探索者，禁止停留在单一思路。", agent="ams-explore")
    return {"archive": r.get("candidates", [])[:3], "tried": [], "log": []}

def pick_and_prove(s: ProverState):
    # 阶段 2 + 4：从 Archive 挑一个未试过的分支（失败后自动回溯到下一个分支），由攻坚组围绕该候选推进证明
    cand = next((c for c in s["archive"] if c.get("n") not in s["tried"]), {"idea": "按最小公倍数 105 递推", "n": 128})
    p = L.ask_json(f"题目：{A.PROVER_PROBLEM['prompt']}\n你被分配的唯一候选值：n = {cand.get('n')}（思路：{cand.get('idea','')}）。\n"
                   '请严格围绕这个候选值写出检验步骤并提交它（不要擅自换成别的数）。输出 JSON：{"proof": str, "n": int}',
                   "你是耦合攻坚组，只负责检验并提交分配给你的候选分支。", agent="ams-prove")
    return {"current": {"idea": cand.get("idea", ""), "n": cand.get("n"), "proof": p.get("proof", "")}}

def judge(s: ProverState):
    # 阶段 3：外部独立裁判，只看最终答案并跑确定性约束检验
    v = A.verify_prover_candidate(s["current"].get("n"))
    row = [len(s["log"]) + 1, L.short(s["current"].get("idea", ""), 28), v["n"], "✓ 通过" if v["ok"] else "✗ 拒绝（回溯）", L.short(v["reason"], 50)]
    return {"verdict": v, "tried": s["tried"] + [v["n"]], "log": s["log"] + [row]}

g = StateGraph(ProverState)
g.add_node("explore", explore); g.add_node("prove", pick_and_prove); g.add_node("judge", judge)
g.add_edge(START, "explore"); g.add_edge("explore", "prove"); g.add_edge("prove", "judge")
g.add_conditional_edges("judge", lambda s: END if s["verdict"]["ok"] or len(s["log"]) >= 3 else "prove", ["prove", END])
out = g.compile().invoke({})
ss.table(out["log"], ["轮次", "当前分支思路", "提交答案", "Judge 裁决", "原因 / 反馈"], "四阶段动态重组执行轨迹")
ss.note("盯「Judge 裁决」列：即使某个分支掉进局部陷阱（如 n=23），独立 Judge 拒收后图会自动 Backtrack 到 Archive 里的下一条分支，而不是在同一个错思路里反复打转。")
```

> 思考：在 AMS 的 Prover 设计里，攻坚组（Prove）**只把最终结论暴露给探索者，而隐藏小组内部讨论记录**。为什么要这么做？（提示：联想上一节的「意见坍缩」和第 8 课的「上下文污染」。）

## 权变理论：没有放之四海而皆准的组织结构
很多人学完多 Agent 后，总想问「到底是扁平小组好，还是严格分工流水线好？」ASRI 在 Finding 2 中用人类组织学的 **Contingency Theory（权变理论）** 给出了明确答案——**Agent 系统的 No-Free-Lunch 定理**：

- 在 ProgramLab 的 18 个代码重建任务上，同为 10 个 Agent，**1×10 扁平大组**和 **2×5 分离小组** 的分差横跨近 20 个百分点（从 +13.1 到 −6.5），没有任何一种结构通吃全部任务；
- 在微应用修 bug 实验里，**扁平迭代**对常规路径 bug 达到 **100%** 修复率，但对边界 bug 跌到 **0%**；而 **Design → Build → Test 分工流水线** 在两类 bug 上都是 **67%**——**专职分工是用简单任务上的通信开销，去换复杂边界上的鲁棒性**。

下面我们在 2 道常规 bug + 2 道边界 bug（比如 Python 里 `isinstance(True, int)` 导致 `safe_divide(6, True)` 漏判、`NaN` 漏判、去重丢顺序）上，真刀真枪跑一次「扁平单兵直修」vs「Design–Build–Test 分工流水线」：

```python
from concurrent.futures import ThreadPoolExecutor

m = L.BOOK.mark()
with ThreadPoolExecutor(4) as ex:
    flat_res = list(ex.map(A.run_flat_fix, A.CONTINGENCY_BUGS))
m2 = L.BOOK.mark()
with ThreadPoolExecutor(4) as ex:
    dbt_res = list(ex.map(A.run_dbt_fix, A.CONTINGENCY_BUGS))

rows = []
for f, d in zip(flat_res, dbt_res):
    rows.append([f["id"], f["kind"], f"{f['passed']}/{f['total']} ({'过' if f['ok'] else '挂'})",
                 f"{d['passed']}/{d['total']} ({'过' if d['ok'] else '挂'})", L.short(f["fail"] or "—", 45)])
ss.table(rows, ["任务", "类型", "扁平直修", "Design-Build-Test", "扁平版漏掉的边界"], "权变理论实测：常规 bug vs 边界 bug")
ss.kv({"扁平直修花费": f"{L.BOOK.total(m)['yuan'] - L.BOOK.total(m2)['yuan']:.4f} 元",
       "DBT 流水线花费": f"{L.BOOK.total(m2)['yuan']:.4f} 元"}, "两种结构的成本对比")
ss.note("盯「两种结构的成本对比」和通过率两列：简单明确的修复上扁平直修既快又省钱（DBT 流水线贵约 7 倍，有时还会因为过度设计把原本简单的边界改歪）；只有当需求隐含大量未明说边界时，拆出 Design + Test 分工才值得——这就是权变理论说的 No-Free-Lunch。")
```

我们把 AMS 权变理论与第 3 课的耦合度模型合在一起，做一个交互滑块：**拖动「边界风险 / 任务复杂度」**，看扁平结构、分工流水线和解耦小组在不同任务特征下的相对收益如何翻转：

```python
def contingency_curve(edge_risk):
    # x = 任务跨模块耦合度 (0=高度可分, 1=强耦合)
    xs = [round(i * 0.2, 1) for i in range(6)]
    flat = [(x, round(0.92 - 0.55 * edge_risk - 0.10 * x, 2)) for x in xs]
    dbt  = [(x, round(0.76 + 0.14 * edge_risk - 0.12 * x, 2)) for x in xs]
    sub  = [(x, round(0.88 - 0.15 * edge_risk - 0.45 * x, 2)) for x in xs]
    best_mid = max([("扁平直修", flat[2][1]), ("DBT 分工流水线", dbt[2][1]), ("解耦多小组", sub[2][1])], key=lambda p: p[1])
    return {"扁平直修": flat, "DBT 分工流水线": dbt, "解耦多小组": sub}, f"边界风险={edge_risk}（中等耦合时最优：{best_mid[0]}）"

ss.sweep(contingency_curve, [0.0, 0.25, 0.5, 0.75, 1.0], param="边界风险", title="权变理论：没有万能组织结构", x="跨模块耦合度", y="预期成功率", start=0.5)
ss.note("把「边界风险」滑块从 0.0 拖到 1.0：低风险低耦合时扁平/解耦领先；高边界风险时，DBT 分工流水线曲线反超——选拓扑前先给任务的「耦合度」和「边界风险」画像。")
```

> 思考：在你们团队的实际业务里，哪类任务属于「高耦合 + 低边界风险」（适合小而紧的扁平团队），哪类属于「低耦合 + 高边界风险」（适合解耦探索 + 严格分工验收）？

## 迷信学习、赢家诅咒与反事实检验
当多 Agent 团队开始**从历史经验里自动优化自己的 Prompt / 规则 / Harness**（元优化）时，ASRI 的 Finding 3 泼了一盆极其清醒的冷水：

研究团队统计了 GEPA、MetaHarness、AdaEvolve 在 τ²-Bench 上 **150 个在优化期胜过父代的改动**，拿去重新评测后发现：
- **只有 22%** 真正保住了 > 1 个标准误的优势；
- **71%** 落在噪声区间内（根本没真变好）；
- **7%** 甚至比改之前更差！

这在组织管理学里叫 **Superstitious Learning（迷信学习）**，在统计学里叫 **Winner's Curse（赢家诅咒）**：你试了 20 个改动，挑出在 5 条小样本上分数最高的那个，大概率只是**碰巧撞上了有利噪声或伪相关**。

比如一家杂货店的历史 5 张收据里，碰巧**所有会员都消费满了 100 元、所有非会员都低于 100 元**。此时「按会员打折（`is_member`）」和「按满百打折（`total >= 100`）」在全部 5 张收据上都是 100% 正确！如果你按常规做法「再抽 1 张普通收据复验」，因为老顾客行为高度相关，新收据大概率还是「会员且满 100」，错规则照样蒙混过关。

AMS 给出的解法是 **反事实检验（Counterfactual Testing）**：专门派一个 Test Agent，**故意翻转已标注收据中的 1 个特征、保持其余不变**（构造一张「会员但只花了 40 元」的反事实收据），去查收银机真值，一针刺破两个竞争假说的混淆！ASRI 用这一招把未检出的错误改动从 **52.5% 压到了 27.5%**。

下面我们在 4 家存在特征混淆的门店上真跑一次对比（假设提案 Agent 提出了那个在 5 张历史收据上全对、但实际是伪相关的错误规则）：

```python
m = L.BOOK.mark()
ord_res = A.run_counterfactual_experiment(use_counterfactual=False)
cf_res  = A.run_counterfactual_experiment(use_counterfactual=True)

ex = cf_res[0]
ss.kv({"门店": ex["store"], "真实规则（隐藏）": ex["true_rule"], "伪相关提案（5 条历史全对）": ex["proposed"],
       "Agent 构造的反事实收据": ex["probe"], "提案预测 vs 真实标签": f"{ex['prop_pred']} vs {ex['true_label']}",
       "是否识破伪相关": "✓ 识破" if ex["caught"] else "✗ 漏放"}, "样例：一次反事实检验如何刺破特征混淆")
ss.table([[o["store"], o["true_rule"], o["proposed"], "✓ 识破" if o["caught"] else "✗ 错放",
           "✓ 识破" if c["caught"] else "✗ 错放", str(c["probe"])] for o, c in zip(ord_res, cf_res)],
         ["门店", "真实规则", "伪相关提案", "普通再抽 1 条", "反事实检验", "构造的反事实收据"], "普通复验 vs 反事实检验")
ss.bars({"普通复验·错放率": sum(not r["caught"] for r in ord_res) / len(ord_res),
         "反事实检验·错放率": sum(not r["caught"] for r in cf_res) / len(cf_res)}, "伪相关规则的错放率（越低越好）")
ss.note("盯柱状图里的「错放率」：普通再抽样因为仍服从历史分布的混淆相关性，几乎放过了所有伪相关提案；反事实检验主动翻转单一变量，直击假说分歧点，错放率断崖式下降。")
```

**动手改一改**：到 `lib/ams_lab.py` 里把 `CHECKOUT_SCENARIOS[0]["ordinary_extra"]` 改成 `{"is_member": True, "total": 40, "is_weekend": False}`（手工打破相关性），或者把反事实 Agent 的系统提示改成「随机生成一张新收据」再跑一次 → 预期：改成随机生成后识破率立刻回落到接近普通抽样 → 说明：**反事实检验的威力不在于「多测 1 条」，而在于「精准翻转区分竞争假说的那个变量」**。

> 思考：在写代码或优化 Agent Prompt 时，怎么构造「反事实检验」？比如你改了一句系统提示，在 10 条历史工单上通过率从 70% 涨到 90%——下一步应该直接上线，还是先构造什么对照测试？

## 对照与防坑
| 维度 | 本课 AMS 迷你实验 | 工业界大规模多 Agent 管理 |
|---|---|---|
| 防群体思维 | 4 Agent + 魔鬼代言人 prompt | 探索期物理隔离上下文 + 异构模型混编（打破同源盲区）+ 间歇汇总 |
| 动态重组 | 3 轮 Explore→Prove→Judge→Backtrack | 配合持久化 Archive（MAP-Elites / 树搜索）+ 按阶段切换模型档位（探索用快模型、裁决用强模型） |
| 权变选型 | 4 题对比扁平 vs DBT | 上线前按「耦合度 × 边界风险」做小规模 A/B 基准，严禁一套模板套全公司业务 |
| 防迷信学习 | 4 门店反事实收据检验 | 任何 Prompt/Harness 改动必须过「留出集复测（>1 SE）+ 针对性反事实回归用例」双门禁 |

- **防坑 1（拉群即智慧）**：同模型多 Agent 高频互看，错得比单兵更整齐；探索期一定要先隔离，再由独立裁判或魔鬼代言人介入。
- **防坑 2（单次评测涨分即上线）**：小样本上挑出的「最优改写」七成以上是赢家诅咒；没有独立复测和反事实边界测试，自动优化只会越改越脆。
- **防坑 3（迷信万能架构）**：扁平迭代不是落后，复杂流水线也不是先进——简单任务上重分工只会白烧 token、拖慢交付。

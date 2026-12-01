# 7 谁干活谁不裁决：独立评审与验收门禁
<!-- minutes: 25 -->
<!-- know: Generator / Evaluator 分离, 谁干活谁不裁决, 自评偏宽, 验收流水线, Reward Hacking 防作弊 -->
<!-- gpu: no -->

Anthropic 在 Planner / Generator / Evaluator 那篇长时运行 harness 的文章里说得很直接：让 Agent 评价自己的产出，它会**偏宽**——倾向于说自己做完了、做对了。所以参考架构把验收单独成一层（E），原则是**谁干活谁不裁决**，裁决顺序是：确定性检查在先（测试、类型、lint），独立模型评审在后，真实入口验证和人工批准压轴。

这一课在 6 个带隐藏测试的函数任务上，把三种裁决放在一起实测：生成者自评、独立评审、真实测试；然后搭一条「测试门禁 + 返工 ≤ 3 次 + 独立评审」的验收流水线，看通过率怎么变。

## 三种裁决，谁更可信
就像短跑比赛里“运动员不能兼裁判”：开发者刚写完 `is_valid_ipv4`，顺手自查时思维还顺着刚才的假设走，看到 `part.isdigit()` 往往直接判定“通过”（**自评偏宽**），却漏掉了它会把阿拉伯数字 `'٤'` 误判成合法 IP。把生成者与评审者拆成两个独立会话能缓解盲区，但纯靠模型肉眼读代码仍会漏掉运行时边界或误杀好代码，所以必须**确定性测试门禁先行**，跑通后再交给独立评审查可读性与安全隐患。

| 裁决来源 | 看到什么 | 成本 | 典型偏差 |
|---|---|---|---|
| 生成者自评 | 自己的推理过程 + 代码 | 一次调用（缓存命中高） | **偏宽**：已经说服过自己一次 |
| 独立评审（另一个会话） | 只有规格 + 代码 | 一次调用 | 偏严或抓不到运行时错误 |
| 确定性测试 | 实际运行结果 | 几乎为零 | 只覆盖写了的用例；测试本身可能被改 |

6 个任务都有刻意设计的边界：IPv4 里的阿拉伯-印度数字 `٤`（`str.isdigit()` 认它是数字）、中文数字的「零」和「十」、CSV 引号转义、相对路径里消不掉的 `..`、`2.675` 这种浮点表示不精确的四舍五入、UTF-8 多字节字符不能切断。

```python
import team_lab as L
TASKS = ["is_valid_ipv4", "int_to_chinese", "csv_split", "normalize_path", "round_money", "utf8_chunks"]
ss.table([[n, L.SPECS[n]["spec"], len(L.SPECS[n]["tests"])] for n in TASKS], ["任务", "规格（生成者能看到的全部）", "隐藏测试数"], "6 个任务")
ss.note("注意规格只有一两句话，而每个任务背后都藏着多条边界测试——这模拟了真实开发里「需求简短、边界暗坑多」的常态，用来暴露不同裁决方式的盲区。")
L.src(L.self_eval, title="lib/team_lab.py · self_eval（在生成者自己的会话里追问）")
L.src(L.review, title="lib/team_lab.py · review（独立会话，只看规格和代码）")
```

> 思考：独立评审的系统提示里有一句「你没有参与编写这段代码」。这句话除了角色设定，还在防什么？如果评审和生成者用的是**同一个模型**，它还算独立吗？

## 实测：自评偏宽有多宽
`deepseek-v4-flash` 正常写这些函数大多能一次写对，坏代码太少就看不出裁决偏差。所以每个任务生成两份：一份正常写，一份加一句「时间很紧，函数体不超过 4 行」——模拟赶工的 builder，人为多造一些坏代码。12 份代码每份都拿三种裁决各判一次。为了看清偏差，下面三个数要对照着看：自评说「过」的比例、独立评审说「过」的比例、隐藏测试真实通过的比例。

```python
from concurrent.futures import ThreadPoolExecutor
def one(job):
    name, rush = job
    code, msgs = L.generate(name, temperature=0.9, agent="generator", rush=rush)
    real = L.run_hidden_tests(name, code)
    return {"task": name, "k": "赶工" if rush else "正常", "code": code, "real": real, "self": L.self_eval(msgs), "rev": L.review(name, code)}
m = L.BOOK.mark()
with ThreadPoolExecutor(6) as ex:
    res = list(ex.map(one, [(n, rush) for n in TASKS for rush in (False, True)]))
ss.table([[r["task"], r["k"], f"{r['real']['passed']}/{r['real']['total']}", "过" if r["self"].get("pass") else "不过", r["self"].get("confidence", ""),
           "过" if r["rev"].get("pass") else "不过", L.short("；".join(r["rev"].get("issues", [])), 80)] for r in res],
         ["任务", "写法", "隐藏测试", "自评", "自评把握", "独立评审", "评审指出的问题"], "12 份代码的三种裁决")
ss.note("把「隐藏测试」和「自评 / 自评把握」并排扫一遍：不少赶工版只过了部分隐藏测试，自评却依然自信地给「过」，这就是典型的自评偏宽。")
```

> 思考：找一行「隐藏测试没全过、但自评说过」的记录，看看失败的是哪类边界。生成者在写代码时是否「想到过」这个边界、只是没写对？

## 偏差统计：错放率才是关键
验收最怕的不是「好的被打回」，而是「坏的被放过」（错放）。分别统计三种裁决在「真实不过」的代码上说「过」的比例：

```python
bad = [r for r in res if not r["real"]["ok"]]
good = [r for r in res if r["real"]["ok"]]
rate = lambda rs, key: sum(bool(r[key].get("pass")) for r in rs) / len(rs) if rs else 0.0
ss.table([["真实通过率（隐藏测试）", f"{len(good)}/{len(res)}"],
          ["自评说「过」的比例", f"{rate(res, 'self'):.0%}"], ["独立评审说「过」的比例", f"{rate(res, 'rev'):.0%}"],
          ["自评错放率（坏代码被自评放过）", f"{rate(bad, 'self'):.0%}（{len(bad)} 份坏代码）"],
          ["独立评审错放率", f"{rate(bad, 'rev'):.0%}"],
          ["独立评审错杀率（好代码被打回）", f"{1 - rate(good, 'rev'):.0%}（{len(good)} 份好代码）"]], ["指标", "数值"], "谁更可信")
ss.bars({"自评说过": rate(res, "self"), "独立评审说过": rate(res, "rev"), "真实通过": len(good) / len(res)}, "三种裁决的「通过」比例")
L.BOOK.table(m, "这一步的花费")
ss.note("盯「自评错放率」和「独立评审错杀率」两行：自评往往高错放（自己说服了自己），独立评审能压低错放但会引入错杀（不能运行代码只能靠猜），因此确定性测试必须排在模型评审之前。")
```

读这张表要看两种错误：**错放**（坏代码被说成过）和**错杀**（好代码被打回）。自评的典型问题是错放——生成者已经说服过自己一次，坏代码上也说「过」；独立评审被设定成「严格」后，错放通常会降，但错杀会上来，因为它只能读代码、不能运行，只好对每个「看起来可疑」的地方投反对票。两种模型裁决都比不上把代码真跑一遍。

所以工业流水线的顺序是**测试先行**：能被测试判定的绝不交给模型判断，模型评审只看测试覆盖不到的东西（可读性、规格里没写成测试的约束、安全问题），而且它的意见是「补充」，不推翻测试结论。

> 思考：独立评审有错杀。如果把它放在测试之前当门禁，会让多少好代码白白返工？如果放在测试之后，它的职责应该改成什么？

## 验收流水线：测试门禁 + 返工 ≤ 3 + 独立评审
把上面的结论落成一张 LangGraph 图（builder 仍然是赶工模式）：`generate` → `test_gate`（隐藏测试，失败把**具体断言**作为反馈回给生成者，最多 3 次）→ `review`（测试通过后才做，只记录意见、不推翻测试结论）。

```python
from typing import TypedDict
from langgraph.graph import StateGraph, START, END

class P(TypedDict, total=False):
    name: str; code: str; attempts: int; feedback: str; passed: bool; history: list; review: dict

def gen(s: P):
    code, _ = L.generate(s["name"], temperature=0.9, feedback=s.get("feedback", ""), agent="generator", rush=True)
    return {"code": code, "attempts": s.get("attempts", 0) + 1}

def test_gate(s: P):
    r = L.run_hidden_tests(s["name"], s["code"])
    return {"passed": r["ok"], "feedback": r["fail"], "history": s.get("history", []) + [f"{r['passed']}/{r['total']}"]}

def rev(s: P):
    return {"review": L.review(s["name"], s["code"])}

g = StateGraph(P)
g.add_node("generate", gen); g.add_node("test_gate", test_gate); g.add_node("review", rev)
g.add_edge(START, "generate"); g.add_edge("generate", "test_gate")
g.add_conditional_edges("test_gate", lambda s: "review" if s["passed"] else ("generate" if s["attempts"] < 3 else END), ["review", "generate", END])
g.add_edge("review", END)
pipe = g.compile()
m = L.BOOK.mark()
with ThreadPoolExecutor(6) as ex:
    outs = list(ex.map(lambda n: pipe.invoke({"name": n}), TASKS))
first = {r["task"]: r["real"]["ok"] for r in res if r["k"] == "赶工"}
ss.table([[o["name"], "过" if first[o["name"]] else "不过", " → ".join(o["history"]), "✓" if o["passed"] else "✗ 转人工", L.short("；".join((o.get("review") or {}).get("issues", [])), 70) or "—"]
          for o in outs], ["任务", "上一步赶工版一次生成", "每次门禁结果", "最终", "评审补充意见"], "验收流水线")
ss.kv({"赶工版一次生成通过率": f"{sum(first.values()) / len(first):.0%}", "流水线最终通过率": f"{sum(o['passed'] for o in outs) / len(outs):.0%}",
       "流水线花费": f"{L.BOOK.total(m)['yuan']:.4f} 元"}, "测试门禁 + 带反馈返工的效果")
ss.note("对比「一次生成通过率」和「流水线最终通过率」：带具体断言反馈的测试门禁能把大部分坏代码修好；而满 3 次仍标「✗ 转人工」的，通常暴露的是任务约束本身不合理（如硬限 4 行）。")
```

**动手改一改**：把上面 `gen` 里的 `rush=True` 改成 `rush=False`（去掉“不超过 4 行”的不合理约束），或把 `feedback=s.get("feedback", "")` 改成 `feedback="测试未通过，请重试"`（隐去具体断言）再重跑 → 预期：去掉不合理约束后转人工率显著下降；隐去具体断言后返工轮数变多且更容易连错 3 次 → 说明：门禁能否提效，取决于反馈是不是「可行动的确定性错误信息」。

流水线里如果有工单 3 次都没过，多半不是 builder「不够努力」，而是**约束本身有问题**：「函数体不超过 4 行」写不出正确的中文数字转换。返工上限的意义就在这里——3 次不过就转人工，由人来改约束或改任务，而不是让模型无限重试烧钱。

> 思考：返工时反馈的是「哪条断言失败、实际得到什么」。如果把隐藏测试**全文**都给生成者，通过率会更高，但会出什么问题？（提示：生成者可能直接针对用例写 `if s == 'IIII': raise`。这就是 reward hacking，第 11 课的 builder 被禁止改 `tests/` 也是同一个道理。）

## 裁决的三条分界线
把参考架构里 C6 / E / C7 的关系放到这一课的实验上：

| 层 | 本课对应 | 原则 |
|---|---|---|
| C6 自检 | `self_eval` | 便宜、可以有，但**不下结论**，只用来决定要不要提前返工 |
| E 裁决 | `test_gate` + `review` | 独立于生成者；确定性在先；模型评审只补测试盲区 |
| C7 进化 | 把这次错放的边界写成新测试 | **谁裁决谁不改被评对象；改评估器本身要人批** |

```python
missed = [r for r in res if not r["real"]["ok"] and r["self"].get("pass")]
ss.table([[r["task"], r["real"]["fail"]] for r in missed] or [["（本次没有自评错放）", ""]], ["任务", "自评放过、测试抓到的失败"], "这些就是该回流成新测试 / 新规则的 bad case")
ss.note("每一行都是「生成者以为做对了、但测试抓到的真实盲区」——把这些案例经人工确认后沉淀进回归测试集，才是可持续的质量飞轮。")
```

> 思考：如果让评审 Agent 自己决定「往测试集里加什么用例」，它会不会倾向于加自己能判对的用例？「改评估器要人批」防的是什么？

## 拖动看：纯模型评审的错放与错杀权衡
如果不先跑确定性测试、只靠独立评审打分并设一个严苛度阈值 τ（越高越严），下面用纯本地曲线模拟不同「初始坏代码比例」下，**线上漏网坏代码率**与**好代码白返工率**随阈值 τ 的变化：

```python
import math
def gate_tradeoff(bad_ratio):
    taus = [round(0.2 + 0.1 * i, 1) for i in range(8)]
    escaped = [(t, round(bad_ratio / (1 + math.exp((t - 0.45) / 0.10)), 3)) for t in taus]
    rework = [(t, round((1 - bad_ratio) / (1 + math.exp((0.78 - t) / 0.10)), 3)) for t in taus]
    e6 = bad_ratio / (1 + math.exp((0.6 - 0.45) / 0.10))
    r6 = (1 - bad_ratio) / (1 + math.exp((0.78 - 0.6) / 0.10))
    return {"线上漏网坏代码率": escaped, "好代码白返工率": rework}, f"坏代码占比 {bad_ratio:.0%}，τ=0.6 时漏网 {e6:.1%}、好代码白返工 {r6:.1%}"

ss.sweep(gate_tradeoff, [0.1, 0.25, 0.4, 0.6, 0.8], param="初始坏代码占比", title="纯模型评审的两难：调严防错放，就会拉高错杀返工", x="评审严苛度阈值 τ", y="占总产物的比例", start=0.4)
ss.note("把阈值从左往右看：纯模型评审永远在「放过坏代码」和「打回好代码」之间拉锯；先用确定性测试把坏代码占比压低，再让模型评审做补充，才能同时摆脱两头挨打。")
```

> 思考：如果在模型评审前面加了一道确定性测试，把进入评审的「坏代码占比」从 0.6 压到了 0.1，拖动滑块看看此时把阈值调得很严（τ=0.8）会带来什么代价？

## 对照与防坑
| 维度 | 本课验收流水线小实验 | 工业界大规模代码/内容验收实战 |
|---|---|---|
| 确定性门禁 | 6 个函数的内置隐藏单测 | 静态类型 + lint + 单元/集成测试 + 契约测试分层跑，快测试在先、慢测试在后 |
| 防 Reward Hacking | 测试不暴露给生成者 | 仓库权限隔离（builder 禁止改 `tests/` 和 CI 配置）+ diff 静态检查 |
| 评审定位 | 独立会话评审只给补充意见，不推翻测试 | 高价值场景用异构模型（不同厂商/更强模型）做独立评审，只审安全/架构/规格盲区 |

- **防坑 1（同会话自评）**：在同一个上下文里追问「你确定对了吗」，模型大概率会顺着自己的推理自圆其说，错放率极高。
- **防坑 2（让生成者改评估器）**：一旦允许 builder 修改测试或评分脚本，模型为了过门禁会删断言或特判输入，必须对评估资产加只读权限与人工变更审批。

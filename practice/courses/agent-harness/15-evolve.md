# 15 进化外循环：让 harness 用失败改自己
<!-- minutes: 60 -->
<!-- know: Harness 进化, 外循环, 提议者, 过拟合, 自我改进 -->

前三课的零件拼起来，就是一个进化外循环：

1. 用当前配置跑训练集，收集失败；
2. **提议者**读失败轨迹，提出**一处**改动（加一条规则 / 一个 skill / 一个 Stop 检查）；
3. 在训练集上评测改动后的配置；
4. 比当前最好的配置好过噪声线才接受，否则回滚；
5. 记账：这一轮花了多少。

跑几轮后，在留出集上验证最终配置——这一步决定前面的提升是真的还是刷分。最后比较三种提议者：本机 Claude（外部强模型）、dsh 自己（Self-Harness 式：被改进的 agent 自己提议）、随机改动（对照组，用来回答「是不是随便改改也能涨」）。

这是花钱最多的一课：每轮评测 5 题（约 0.4 元），每个格子跑一轮，不会撞单格 2 元的上限。

## 循环的骨架
为了判断「智能提议」到底值不值，这一课把三种提议者放进完全相同的「提议 → 评测 → 过噪声线才接受」外循环里做对照：

| 提议者 | 机制 | 优势 | 典型风险 |
|---|---|---|---|
| 本机 Claude（外部强模型） | 独立审视失败轨迹与当前配置 | 视角独立、归因更准、不易陷入执行者盲区 | 需额外强模型调用，依赖轨迹摘要质量 |
| dsh 自提议（Self-Harness） | 被测 Agent 自己读自己的失败日志改配置 | 闭环自洽、不依赖外部更强模型 | 容易「自己替自己辩护」或输出不规范 JSON |
| 随机改动（对照组） | 从候选池随机抽一条改动 | 零推理成本，专门检验尺子有没有在放水 | 若随机组也能靠运气连续过关，说明门槛太松或样本太小 |

```python
import harness_lab as lab, json, time
assert "base_rows" in globals() and "CANDIDATES" in globals(), "先按顺序跑第 12–14 课"
import random
LAYERS_OK = ("rule", "skill", "stop")
def ask_claude(fail_briefs, cfg):
    return lab.parse_json(ss.llm(
        "你在改进一个 coding agent 的 harness 配置。当前配置：\n" + str({"rules": cfg.rules, "skills": list(cfg.skills), "stop_checks": cfg.stop_checks}) +
        "\n可以改的层：rule（往 AGENTS.md 加一条规则）、skill（加一个 skill 文件，content 是 Markdown 正文）、stop（加 Stop 闸门检查，content 只能是 tests 或 changelog）。\n"
        "下面是最近的失败轨迹。只提一处改动，越小越好，针对最常见的失败。只输出 JSON：{\"layer\": ..., \"name\": 可选, \"content\": ..., \"why\": 一句话}\n\n" + "\n\n----\n\n".join(fail_briefs)))
def ask_dsh(fail_briefs, cfg):
    ws = ss.workspace("proposer", {"failures.md": "\n\n----\n\n".join(fail_briefs), "config.json": json.dumps({"rules": cfg.rules, "skills": list(cfg.skills), "stop_checks": cfg.stop_checks}, ensure_ascii=False)})
    r = ss.agent("failures.md 是你自己（同一个 agent harness）最近的失败轨迹，config.json 是当前的 harness 配置。提出一处最小的配置改动来减少这类失败。"
                 "可改的层：rule（AGENTS.md 一条规则）、skill（一个 skill 的 Markdown 正文）、stop（Stop 闸门检查，tests 或 changelog）。"
                 "把改动写成 JSON 存到 proposal.json：{\"layer\": ..., \"name\": 可选, \"content\": ..., \"why\": ...}", ws, title="dsh 给自己提议", quiet_tools=True)
    f = ws / "proposal.json"
    return json.loads(f.read_text()) if f.exists() else {"layer": "none", "why": "没有写出 proposal.json：" + r.final[:80]}
def ask_random(fail_briefs, cfg):
    pool = [v for v in CANDIDATES.values()] + [{"layer": "rule", "content": random.choice(["回答尽量简短。", "优先使用 bash 工具。", "每一步先说明计划。", "修改前先备份文件。"])}]
    return random.choice(pool)
import json
def evolve_round(state, proposer, tag):
    fails = [r for r in state["rows"] if not r["ok"]][:4]
    if not fails:
        ss.note("当前配置在训练集上全过了，没有失败可学。", "info"); return state
    ch = proposer([lab.brief(r, 2500) for r in fails], state["cfg"])
    if ch.get("layer") not in LAYERS_OK:
        ss.note(f"提议的层不合法：{ch}", "warn"); return state
    cand = lab.apply_change(state["cfg"], ch)
    rows = lab.evaluate(cand, lab.TRAIN, tag, title=f"{tag}：{ch['layer']} · {str(ch.get('content'))[:40]}")
    new, old = lab.score(rows)["通过率"], lab.score(state["rows"])["通过率"]
    accept = new - old > state["noise"]
    state["log"].append([tag, ch["layer"], str(ch.get("content"))[:80], ch.get("why", "")[:60], old, new, "接受" if accept else "回滚", round(sum(r["cost"] for r in rows), 3)])
    if accept:
        state.update(cfg=cand, rows=rows)
    ss.table(state["log"], ["轮", "层", "改动", "理由", "原通过率", "新通过率", "结论", "本轮花费"], "进化日志")
    return state
NOISE = max(lab.noise(base_rows)["最高-最低"], 0.1)
first = [r for r in base_rows if r["rep"] == 0]
S_claude = {"cfg": BASE, "rows": first, "noise": NOISE, "log": []}
ss.kv({"接受门槛（噪声线，至少 0.1）": NOISE, "起点通过率": lab.score(first)["通过率"]}, "开跑前")
ss.note("记下这里的接受门槛 NOISE 与起点通过率：每一轮只有新通过率比当前最好配置高出超过 NOISE 才会被保留，否则自动回滚。")
```

> 先补背景：接受门槛取噪声线（第 12 课量的「最高-最低」，至少 0.1）。门槛太低，噪声会被当成进步一路接受，配置越堆越大；门槛太高，真实的小改进也会被拒。论文 [RRSI](https://arxiv.org/abs/2609.24972) 讨论的就是怎样约束「提议」和「选择」两个环节，防止自我改进退化。

> 思考：为什么 `evolve_round` 里一旦接受改动，下一轮的 `old` 基准就更新为 `new`（贪心爬山），而不是每轮都和最初的 `BASE` 比？如果某轮接受了一个「恰好踩到运气」的高分，对后续轮次会造成什么棘轮效应？

## 本机 Claude 当提议者，跑 3 轮
每格一轮。

```python
S_claude = evolve_round(S_claude, ask_claude, "claude-1")
```

```python
S_claude = evolve_round(S_claude, ask_claude, "claude-2")
```

```python
S_claude = evolve_round(S_claude, ask_claude, "claude-3")
S_claude["cfg"].show("Claude 提议者进化出的配置")
ss.note("检查最终留下的配置表：真正有价值的改动通常是简洁、直指共性失败的规则或 Stop 闸门，而不是针对某一道题的细碎特判。")
```

> 思考：观察 3 轮日志里 Claude 提议的改动——如果它连续两轮都在往 `AGENTS.md` 加长规则，而不是改用 `stop` 闸门，你会怎么调整提议者的系统提示来引导它优先选高确定性的层？

## 对照组：dsh 自己提议、随机改动
各跑 2 轮。dsh 自己提议时，它读的是自己的失败轨迹——这就是 Self-Harness 的设定。

```python
S_self = {"cfg": BASE, "rows": first, "noise": NOISE, "log": []}
S_self = evolve_round(S_self, ask_dsh, "self-1")
S_self = evolve_round(S_self, ask_dsh, "self-2")
```

```python
random.seed(7)
S_rand = {"cfg": BASE, "rows": first, "noise": NOISE, "log": []}
S_rand = evolve_round(S_rand, ask_random, "rand-1")
S_rand = evolve_round(S_rand, ask_random, "rand-2")
ss.note("对比三组进化日志的「结论」与「改动」列：看 dsh 自提议能否定位到真问题，以及随机对照组是否被噪声门槛有效挡住。")
```

> 思考：Self-Harness（让被测模型自己改自己的 harness）在什么条件下会优于「外部更强模型提议」，又在什么条件下容易出现「盲区自锁」（自己看不出自己为什么错）？

## 留出集上见真章
三条路线各自的最终配置 + 基线，在**从没参与过选择**的留出集上各跑 1 遍。

```python
final = {"基线": BASE, "Claude 提议": S_claude["cfg"], "dsh 自提议": S_self["cfg"], "随机": S_rand["cfg"]}
hold = {}
for k, cfg in final.items():
    if k != "基线" and cfg.size() == 0:
        continue
    hold[k] = lab.evaluate(cfg, lab.HOLDOUT, "hold-" + str(len(hold)), title="留出集 · " + k)
```

```python
spent_evo = {k: round(sum(x[-1] for x in s["log"]), 3) for k, s in (("Claude 提议", S_claude), ("dsh 自提议", S_self), ("随机", S_rand))}
ss.table([[k, final[k].size(), lab.score(base_rows if k == "基线" else ([r for s in (S_claude, S_self, S_rand) if s["cfg"] is final[k] for r in s["rows"]] or base_rows))["通过率"],
           lab.score(v)["通过率"], spent_evo.get(k, 0)] for k, v in hold.items()],
         ["配置", "改动数", "训练集通过率", "留出集通过率", "进化花费（元）"], "训练集 vs 留出集")

# 画出三条路线在训练集上按轮次的通过率轨迹（接受才更新），对照留出集基线看有没有过拟合
base_tr = lab.score(first)["通过率"]
curves = {}
for name, s in (("Claude 提议（训练）", S_claude), ("dsh 自提议（训练）", S_self), ("随机（训练）", S_rand)):
    cur, pts = base_tr, [(0, base_tr)]
    for k, row in enumerate(s["log"], 1):
        if row[6] == "接受":
            cur = row[5]
        pts.append((k, cur))
    curves[name] = pts
if "基线" in hold:
    max_r = max((len(s["log"]) for s in (S_claude, S_self, S_rand)), default=1)
    hb = lab.score(hold["基线"])["通过率"]
    curves["留出集基线"] = [(0, hb), (max_r, hb)]
ss.line(curves, title="外循环进化轨迹：训练集按轮次变化（对照留出集基线）", x="进化轮次", y="通过率")
ss.spent()
ss.note("同时盯「训练集通过率」「留出集通过率」和「进化花费（元）」：只有留出集也稳步跑赢基线、且收益盖过进化成本的路线，才算真正的自进化。")
```

**动手改一改**：零 API 花费，用已记录的进化日志复盘「如果当初把接受门槛设成 0（只要不降就接受）会怎样」。
- **改动**：用一行列表推导统计各组日志里 `row[5] >= row[4]`（宽松门槛）与 `row[6] == "接受"`（噪声门槛）的轮数差：`[(n, sum(r[5] >= r[4] for r in s["log"]), sum(r[6] == "接受" for r in s["log"])) for n, s in (("Claude", S_claude), ("Self", S_self), ("Rand", S_rand))]`。
- **预期**：门槛降到 0 会放进更多零增益甚至噪声改动，配置体积膨胀但留出集未必更好。
- **说明**：进化循环里「拒绝平庸改动」比「提出聪明改动」同等重要。

> 思考：训练集涨了、留出集没涨的路线，学到的是什么？（看它接受的改动：是不是只对某一道训练题有用的「补丁」？）随机组如果也涨了，说明什么？[The RSI Tax](https://arxiv.org/abs/2611.13524)（2026）提醒：改进本身要花钱，算上进化的花费后，提升还值不值？

## 对照与坑
- 对照：[Meta-Harness](https://arxiv.org/abs/2603.28052)（在 harness 代码上做外循环搜索，提议者读完整的历史轨迹文件系统）；[Self-Harness](https://arxiv.org/abs/2606.09498)（agent 改进自己的 harness）；[HarnessCompass](https://arxiv.org/abs/2608.01918)（5 轮 Pass@1 从 54% 到 66%，论文自报）；RRSI；The RSI Tax。
- 坑：样本很小（训练 5 题 × 1 遍），一次接受可能就是运气。课程里只演示机制；真要用，训练集要大、每轮要重复、门槛要按重复次数调整。
- 坑：进化循环最容易学会「讨好判分器」。这里判分只看隐藏检查和项目约定，改动层也限定在三类，提议者够不着判分器——这是第 12 课防线的用处。

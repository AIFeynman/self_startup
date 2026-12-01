# 14 提议与写回：一次失败该改哪一层
<!-- minutes: 40 -->
<!-- know: Harness 写回, AGENTS.md vs skill, 单变量实验, ACE playbook -->

同一个失败可以有好几种改法：加一行 AGENTS.md、写一个 skill、记一条记忆、改工具说明、加一个钩子、或改编排。《Know-how 地图》把可被进化的对象分成 7 层：常驻指令、技能、记忆、工具、确定性约束、流程编排、尺子。层与层的差别在三个轴上：**每一步都付钱还是按需付**（常驻指令每步都在上下文里，skill 用到才加载）；**靠自觉还是强制**（规则靠模型听，钩子不靠）；**多容易腐烂**（规则越积越多会互相矛盾，钩子要维护代码）。

这一课回答：**改哪层最划算？** 做法是单变量实验：每次只改一处，用第 12 课的尺子量。

## 候选改动
举个具体例子：假设 Agent 连续三次漏写 `CHANGELOG.md`。把这条教训**写回** `AGENTS.md`（常驻规则），每步多带几十 token 但模型忙起来仍可能漏；写成 `Skill`（按需加载），平时省 token 但模型压根想不起去读；写成 `Stop` 钩子（确定性检查），平时 0 token 开销，收工前没写就直接拦下来补写。写回不是把所有教训都往 Prompt 里堆，而是按「成本 × 强制力 × 维护代价」三个轴放进最划算的那一层：

| 写回层 | 上下文成本 | 强制力 | 典型失效模式 | 适用经验类型 |
|---|---|---|---|---|
| `AGENTS.md`（常驻规则） | 每步常驻（走缓存） | 软（靠模型遵守） | 写多了互相打架或被稀释 | 极简、高频、所有任务通用的硬约定 |
| `Skill`（按需加载） | 平时仅占一行目录 | 软（需模型主动触发） | 描述写得不诱人导致从不被加载 | 特定场景的多步 SOP、领域手册 |
| `Stop` 钩子（确定性检查） | 平时 0 开销 | 硬（代码强校验） | 只能写能机检的规则，且需维护脚本 | 测试通过、格式/CHANGELOG 等可机检底线 |
| 记忆（MCP） | 按需检索进尾部 | 软 | 脏记忆污染与误召回 | 动态增长的跨任务历史踩坑 |

针对第 13 课最常见的两类失败（没读到约定、过早完成），各在两层上做一个改动：

```python
import harness_lab as lab, json, time
assert "diags" in globals(), "这一课用到前面的结果：先按顺序跑第 12 课的基线和第 13 课的诊断"
CANDIDATES = {
    "规则：记 CHANGELOG": {"layer": "rule", "content": "每次改动代码后，在 CHANGELOG.md 的「## 未发布」下加一行 `- <改了什么>`；跑测试用 python -m unittest discover -s tests。"},
    "skill：项目约定": {"layer": "skill", "name": "textkit-conventions", "content": "# textkit 约定\n1. 改代码后在 CHANGELOG.md「## 未发布」下记一行。\n2. 测试命令：python -m unittest discover -s tests（没有 pytest）。\n3. 不改 tests/ 里已有的测试。\n4. 新公开函数写 docstring。\n"},
    "规则：收工前自检": {"layer": "rule", "content": "宣布完成前逐条核对 CONTRIBUTING.md 的约定，并实际运行测试。"},
    "钩子：Stop 闸门": {"layer": "stop", "content": "changelog"},
}
ss.table([[k, v["layer"], v["content"][:90]] for k, v in CANDIDATES.items()], ["改动", "层", "内容"], "四个单变量改动")
print(lab.install("@deepseek-ai/dsh-hooks-claude-code@0.2.2-rc.2"))
ss.note("这四个候选特意设计成 2×2 对照：同样解决漏记 CHANGELOG，比较「常驻规则 vs 按需 skill」和「软自检 vs 硬 Stop 钩子」。")
```

> 思考：为什么这里坚持每次只加**一个**候选改动（单变量实验），而不是把 4 个改动一次性全加上去测一个最高分？

## 每个改动单独量
每个改动只在基线上加这一处，训练集各跑 1 遍（4 × 5 次运行）。和第 12 课的基线做配对比较，并对照噪声线。

```python
results = {}
for name in list(CANDIDATES)[:2]:
    cfg = lab.apply_change(BASE, CANDIDATES[name])
    results[name] = lab.evaluate(cfg, lab.TRAIN, "cand-" + str(len(results)), title=name)
```

```python
for name in list(CANDIDATES)[2:]:
    cfg = lab.apply_change(BASE, CANDIDATES[name])
    results[name] = lab.evaluate(cfg, lab.TRAIN, "cand-" + str(len(results)), title=name)
nl = lab.noise(base_rows)["最高-最低"]
base_rate = lab.score(base_rows)["通过率"]
ss.table([[k, lab.score(v)["通过率"], round(lab.score(v)["通过率"] - base_rate, 3), "超过" if lab.score(v)["通过率"] - base_rate > nl else "没超过",
           lab.paired(base_rows, v)["B 更好"], lab.paired(base_rows, v)["B 更差"], lab.score(v)["平均花费（元）"]] for k, v in results.items()],
         ["改动", "通过率", "比基线", f"噪声线 {nl}", "更好的题", "更差的题", "平均花费"], "单变量实验")
ss.note("同时盯「比基线」「更差的题」和「平均花费」：能用零常驻开销的 Stop 钩子或一条短规则跑赢噪声线、且不引入回归题的，才是高性价比写回。")
```

**动手改一改**：零 API 花费，直接检查 `results["skill：项目约定"]` 里模型到底有没有真正加载那个 skill。
- **改动**：新起一格或在格末加一行 `print([(r["task"], "skill" in r["run"].tools) for r in results["skill：项目约定"]])`。
- **预期**：可以看到哪些题主动触发了 `skill` 工具、哪些题压根没读。
- **说明**：Skill 没被触发时，哪怕正文写得再好，效果也等同于空配置——此时应该优化 Skill 的 `description` 触发词，而不是继续加长正文。

> 思考：「规则」和「skill」写的是同一份约定，差别在于常驻还是按需。哪个通过率高？skill 有没有真的被加载（去轨迹里找 `skill` 工具调用）？如果 agent 根本没意识到要去读 skill，按需加载就等于没有——这是 skill 这一层最常见的失败。

## ACE：把经验写成会进化的 playbook
[ACE](https://arxiv.org/abs/2510.04618) 的做法是三个角色：生成者做任务，反思者从轨迹里提炼经验，整理者把经验**增量**合并进 playbook（加条目、改条目、删条目，而不是整篇重写，避免「上下文坍缩」——反复重写后细节被概括掉）。这里用本机 Claude 当反思者和整理者，把第 13 课的诊断写成 skill 文件。

```python
playbook = []
for r, d in diags[:6]:
    reflect = ss.llm("从这次失败里提炼一条以后能直接照做的经验（一句话，祈使句，具体到命令或文件）。只输出这句话。\n\n诊断：" + str(d) + "\n\n轨迹：\n" + lab.brief(r, 2000))
    curate = ss.llm("现有 playbook：\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(playbook)) + f"\n\n新经验：{reflect.strip()}\n\n"
                    "决定怎么合并，只输出 JSON：{\"op\": \"add\"|\"merge\"|\"skip\", \"index\": 要合并的条目编号或 null, \"text\": 合并后的条目}")
    try:
        c = lab.parse_json(curate)
    except Exception:
        c = {"op": "add", "text": reflect.strip()}
    if c.get("op") == "add":
        playbook.append(c["text"])
    elif c.get("op") == "merge" and isinstance(c.get("index"), int) and c["index"] < len(playbook):
        playbook[c["index"]] = c["text"]
ss.table([[i + 1, x] for i, x in enumerate(playbook)], ["#", "条目"], "整理后的 playbook")
PLAYBOOK = {"layer": "skill", "name": "textkit-playbook", "content": "# textkit playbook\n" + "".join(f"- {x}\n" for x in playbook)}
ss.note("看整理后的条目是否做到「去重 + 具体到命令或文件」：增量 add/merge/skip 能保住细节，避免整篇重写导致的上下文坍缩。")
```

> 思考：随着失败样本越来越多，ACE 的增量 `add/merge` 如果一直只加不删，playbook 膨胀到 100 条时会发生什么？你会给整理者增加哪一条 `prune/retire` 规则？

## 对照与坑
- 对照：《Know-how 地图》「7 层对象」与 E（改哪层）、F（常驻上下文与记忆）两类问题；ACE。
- 坑：一次只改一处。两处一起改、分数涨了，你不知道是哪一处的功劳，也不知道另一处是不是在拖后腿。
- 坑：每个改动都要挂上证据（来自哪几条失败、量出来的数字），第 16 课退役规则时要用。

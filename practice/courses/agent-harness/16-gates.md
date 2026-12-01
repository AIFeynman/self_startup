# 16 闸门、退役与运行中自进化
<!-- minutes: 45 -->
<!-- know: 人工闸门, 规则退役, 消融实验, 运行中自进化, 成熟度 -->

第 15 课的循环会一直往配置里加东西。最后三个问题：**哪些改动可以自动生效、哪些要人批？规则越积越多怎么办？能不能在一次任务里边做边改？**

## 闸门：按风险分级
改动的风险取决于它能做什么：一条 AGENTS.md 规则最坏是让模型多做点事；一个钩子是一段会被执行的程序；一个权限改动会扩大 agent 能碰到的范围。分级规则：

| 层 | 风险 | 闸门 |
|---|---|---|
| 规则、skill | 只影响模型读到的文字 | 过了尺子就自动生效 |
| Stop 检查（我们预置的两种） | 执行固定代码 | 自动生效 |
| 新钩子脚本、权限、工具 | 执行任意代码 / 扩大权限 | 必须人批 |

人批用的就是第 6 课的审批协议思路：把改动摊开给人看，人点了才生效。这里用一个集合模拟「人已批准的改动」。

```python
import harness_lab as lab, json, time
assert "S_claude" in globals(), "先跑第 15 课"
AUTO = {"rule", "skill", "stop"}
HUMAN_APPROVED = set()          # 人审过的改动写在这里，例如 HUMAN_APPROVED.add("hook:check_docstring")
def gate(ch):
    kind = ch["layer"]
    if kind in AUTO:
        return True, "自动"
    key = f"{kind}:{ch.get('name', '')}"
    return key in HUMAN_APPROVED, "人工" + ("已批" if key in HUMAN_APPROVED else "未批，不生效")
rows = [[ch["layer"], ch.get("name", ch.get("content", "")), "放行" if ok else "拦下", why]
        for ch in [{"layer": "rule", "content": "x"}, {"layer": "hook", "name": "check_docstring"}, {"layer": "permission", "name": "danger-full-access"}]
        for ok, why in [gate(ch)]]
ss.table(rows, ["层", "改动", "结果", "原因"], "按风险分级的闸门")
ss.note("看「结果」列：只改文字的 rule 自动放行，而涉及代码执行（hook）和权限扩张（permission）的改动默认 fail-closed，必须人工显式签字。")
```

**动手改一改**：零 API 花费，模拟人工审批放行一个新钩子。
- **改动**：把上面代码里的 `HUMAN_APPROVED = set()` 改成 `HUMAN_APPROVED = {"hook:check_docstring"}` 再重跑。
- **预期**：`hook / check_docstring` 变为「放行（人工已批）」，而 `permission / danger-full-access` 依然被拦下。
- **说明**：分级闸门的目标不是「全都人工审」（太慢）也不是「全都自动上」（太危险），而是把人的注意力集中到高爆炸半径改动上。

> 思考：为什么即使一条 `AGENTS.md` 规则被划为低风险「自动生效」，生产系统仍然需要为它保留版本回滚（git history）和单次生效上限？连续自动追加 50 条低风险规则会变成什么风险？

## 退役：每条规则还有没有贡献
对进化出的配置做消融：每次去掉一处，在训练集上重跑。去掉后分数不降的，就是可以退役的。

```python
cfg = S_claude["cfg"] if S_claude["cfg"].size() else lab.apply_change(lab.apply_change(BASE, CANDIDATES["规则：记 CHANGELOG"]), CANDIDATES["钩子：Stop 闸门"])
full_rows = lab.evaluate(cfg, lab.TRAIN, "ablate-full", title="完整配置")
items = [("rule", i) for i in range(len(cfg.rules))] + [("skill", k) for k in cfg.skills] + [("stop", c) for c in cfg.stop_checks]
abl = []
for kind, key in items[:3]:
    c = cfg.copy()
    if kind == "rule": label = c.rules.pop(key)
    elif kind == "skill": c.skills.pop(key); label = key
    else: c.stop_checks.remove(key); label = key
    rows = lab.evaluate(c, lab.TRAIN, f"ablate-{len(abl)}", title="去掉 " + str(label)[:30])
    abl.append([kind, str(label)[:60], lab.score(full_rows)["通过率"], lab.score(rows)["通过率"], "可退役" if lab.score(rows)["通过率"] >= lab.score(full_rows)["通过率"] else "保留"])
ss.table(abl, ["层", "改动", "完整配置通过率", "去掉后", "结论"], "消融")
ss.note("盯住「完整配置通过率」vs「去掉后」：去掉后不掉分的规则属于冗余负担，应该果断退役，防止常驻上下文越积越重。")
```

> 思考：一次消融只跑 1 遍，同样受噪声影响。规则「去掉后分数不降」可能是因为它真没用，也可能是因为另一条规则覆盖了同样的事（两条规则说同一件事）。实际系统里，退役前还会看触发次数（钩子触发了几次、规则被违反过几次）——第 11 课的会话库就能统计。

## 权衡：自动晋升门禁设多严（滑块实验）
工程里最怕「修好 1 个 Bug 搞坏 3 个旧功能」，或者把纯靠运气蒙对的改动当成真提升。比如我们在 $N=20$ 道留出题上验收一条新规则（基线通过率 $60\%$），哪怕它真实提升为 $0\%$，仅靠随机波动也有不小概率多过 1–2 题（+5%~+10%）。发布门禁设成 `+0%`（只要不降就放行），会有一半无效改动混进线上（假阳性）；设到 `+20%`，又会把真正能涨 +15% 的好改动挡在门外（错杀真阳性）。不花 API 费用，用滑块算清门禁阈值 `min_gain` 的两难：

```python
import math

def gate_tradeoff(min_gain_pct):
    n, p0 = 20, 0.60
    se = math.sqrt(2 * p0 * (1 - p0) / n)
    gains = [-5, 0, 5, 10, 15, 20, 25]
    pass_pts = []
    for g in gains:
        z = (g - min_gain_pct) / (100.0 * se)
        prob = 0.5 * (1.0 + math.erf(z / math.sqrt(2)))
        pass_pts.append((g, round(prob * 100, 1)))
    fp = dict(pass_pts)[0]
    tp15 = dict(pass_pts)[15]
    return ({"通过门禁的概率（%）": pass_pts},
            f"门禁门槛 +{min_gain_pct}%（n=20）· 假阳性（真提升 0%）={fp:.1f}% · 真阳性（真提升 +15%）={tp15:.1f}%")

ss.sweep(gate_tradeoff, [0, 5, 10, 15, 20], param="门禁最小提升（%）",
         title="门禁太松放进噪声，门禁太严错杀真改进", x="候选改动的真实提升 Δp（%）", y="通过门禁的概率（%）", start=10)
ss.note("拖滑块对比 0% 与 15%：门禁 0% 时一半的无效改动会靠运气混进线上；调到 +10%~+15% 能大幅压低假阳性，但小幅真提升需要更大样本量才能通过。")
```

> 思考：在「自动晋升门禁」里，除了通过率净提升 `min_gain`，为什么通常还要叠加一条硬约束——「花费增幅不超过 X%，且核心回归集 0 退化」？

## 运行中自进化：让 agent 在任务里给自己建 skill
前面的进化都发生在任务之间。另一条路是让 agent 在任务**进行中**改进自己：允许它把重复做的事写成 skill，后面的任务直接用。同一个工作区连续做三道题，看它有没有建 skill、后面的题有没有用上。

```python
SELF = {"AGENTS.md": "# 给 agent 的说明\n- 如果你发现某个操作在这个项目里会反复用到（比如项目约定、测试命令、常见检查），把它写成一个 skill：.agents/skills/<名字>/SKILL.md，开头 YAML frontmatter 写 name 和 description。以后的任务可以直接用。\n"}
ws = lab.workspace("slug-lower", "live", SELF)
rows = []
for tid in ("slug-lower", "count-words", "cli-upper"):
    t = lab.BY_ID[tid]
    for rel, change in t.seed.items():
        p = ws / rel; old, new = change; p.write_text(p.read_text().replace(old, new, 1))
    r = ss.agent(t.prompt, ws, title="同一工作区 · " + tid)
    ok, why = lab.grade(t, ws)
    skills = sorted(p.parent.name for p in ws.glob(".agents/skills/*/SKILL.md"))
    rows.append([tid, "✓" if ok else "✗", why, len(r.usage), ", ".join(skills) or "无", "skill" in r.tools, f"{r.cost:.4f}"])
ss.table(rows, ["题（按顺序）", "通过", "判分", "模型调用", "此时已有的 skill", "这题用了 skill", "元"], "运行中自建 skill")
ss.note("盯住后两道题的「此时已有的 skill」和「这题用了 skill」：自建 skill 只有被后续任务真正召回并缩短步数，才算完成了运行中闭环。")
```

> 思考：它建的 skill 是帮了忙还是添了乱（后面的题步数少了吗？有没有因为 skill 写错而照着错做）？[Live-SWE-agent](https://arxiv.org/abs/2511.13646) 让 agent 在运行中自建工具，[TTHE](https://arxiv.org/abs/2607.08124)（测试时 harness 进化）指出难点在于：任务中途能拿到的「好不好」的信号（测试过没过、命令报不报错）是否可靠。

## 给自己的配置定级
《Know-how 地图》把 harness 进化的成熟度分成五级。对照这门课搭出来的东西，看自己在哪一级、离下一级缺什么。

```python
ss.table([["L0", "全靠人改，没有记录", "—"],
          ["L1", "有轨迹和反馈的记录，人看了再改", "第 11 课"],
          ["L2", "有可重复的评测，改动要过尺子", "第 12 课"],
          ["L3", "失败自动归因、自动提议，人批准后生效", "第 13–15 课 + 闸门"],
          ["L4", "低风险改动自动生效、自动退役，高风险走人工闸门，持续在留出集上监控", "第 16 课，仍缺持续监控"]],
         ["级别", "特征", "这门课里对应"], "Harness 进化成熟度")
ss.spent()
ss.note("用这张成熟度阶梯做团队自检：大多数项目卡在 L0→L2（缺少可重复的评测集与隐藏判分器），跨越 L2 之后自动化进化才真正安全。")
```

> 思考：假设你所在的团队目前处于 L0（全靠工程师凭感觉改 Prompt），给你两周时间往 L2 推进，你会优先建设哪三个基础设施，又会刻意先不做哪些花哨功能？

## 前沿：从 Harness 进化走向数据飞轮与模型微调
学完 `minimind` → `verl-rl` → `agent-harness` 三门课，可以把它们拼成一条完整的闭环：**改外壳（Harness）和改权重（模型训练）不是对立的，而是同一套系统的两层优化**。

1. **先分清「该改哪一层」**：
   - **留在 Harness 层**：确定性规则（安全权限、Stop Hook 强跑单测）、上下文工程（缓存前缀、Spill 压缩、Tool Search）、业务工作流。改造成本低、当天上线、跨模型复用。
   - **下沉到模型权重（SFT / OPD / Agentic RL）**：反复靠 Prompt/规则都压不住的底层短板——比如长程规划容易迷路、复杂工具参数经常写错、多轮纠错意识弱。把第 11 课 `observe` 收集的真实成功/失败轨迹清洗出来，直接变成 `verl-rl` 的训练数据，就形成了 **Harness 观测 → 评测筛选 → 轨迹回流训练 → 更强模型** 的数据飞轮。
2. **模型变强时，反向给 Harness 做减法（The Bitter Lesson）**：
   - 很多规则和复杂脚手架是为了补旧模型的短板写的；当底层模型升级后，这些过细的强制流程反而会限制模型发挥、拉高延迟和 Token 成本。因此每次换更强基座模型时，都应该重跑上面「规则退役」的消融实验，把不再带来正收益的规则果断删掉。

```python
ss.table([
    ["安全红线 / 必须跑单测 / 审批拦截", "Harness（Hooks / 权限沙箱）", "确定性 100% 兜底，不能只靠模型自觉"],
    ["项目约定 / 领域 SOP / 工具路由", "Harness（AGENTS.md / Skill / Tool Search）", "迭代快、易版本化，随时可退役"],
    ["高频工具调用出错 / 长程规划漂移", "数据飞轮 → SFT / OPD / Agentic RL（verl-rl）", "属于底层能力短板，靠堆规则会越堆越脆"],
    ["旧模型遗留的繁琐分步提示词", "模型升级后做减法（消融退役）", "新模型已原生具备，留着反而降速或过拟合"],
], ["问题 / 需求类型", "优先处理层", "原因"], "Harness 与模型训练的分工与数据飞轮")
ss.note("收束全课核心原则：能用确定性代码兜底的留在 Harness，反复靠规则压不住的底层短板回流训练，基座升级后及时做减法。")
```

> 思考：如果你现在维护一个线上 Coding Agent，换了一个更强的新一代基座模型，上线前除了跑留出集对比总分，为什么还要专门把旧的 `AGENTS.md` 和 `skills` 做一次「全删基线」对照？

## 课程小结
第一部分把 dsh 一层层拆开：循环和事件、两种工具执行器、上下文和缓存、转存和压缩、外接记忆、沙箱和审批、钩子、计划和目标、子 agent、续跑、观测。第二部分在它上面搭了一个 dsh 自己没有的东西：用尺子量、用诊断者归因、按层写回、外循环进化、按风险过闸、消融退役。

还没人解决好的问题：小样本下怎样可靠地判断「真提升」；进化出的规则怎样避免互相矛盾、越积越乱；运行中自进化的信号怎样不被 agent 自己「做出来」；改进本身的花费什么时候不值。

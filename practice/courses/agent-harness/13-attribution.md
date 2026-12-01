# 13 信号与归因：从失败轨迹找到 harness 的毛病
<!-- minutes: 40 -->
<!-- know: 失败归因, 轨迹诊断, LLM 评审, 诊断准确率 -->

第 12 课得到了一批失败。下一步不是马上改，而是回答：**每个失败是 harness 的毛病，还是模型能力的问题？是哪一层的毛病？** 改错了层，要么没用，要么按下葫芦浮起瓢。

做法：让一个**独立的诊断者**逐条读失败轨迹、按症状分桶。诊断者不能是被评的那个 agent 自己（谁干活谁不裁决），这里用本机 Claude（`ss.llm`，走平台的本机 Claude，不花 DeepSeek 的钱）。然后人工抽查，算诊断准确率——诊断者本身也要被量。

## 取出失败
举个具体例子：同样是「`count-words` 判失败」，翻开轨迹看可能是四种完全不同的病——(1) 模型跑 `pytest` 报 `No module named pytest`，却没人告诉它该用 `unittest`（环境/工具说明问题）；(2) 全程没打开 `CONTRIBUTING.md` 导致漏写 CHANGELOG（上下文没注入约定）；(3) 聊到第 12 步压缩后把「不许改测试」忘了（上下文丢约束）；(4) 文档和测试全看懂了但算法逻辑就是写错（模型能力不足）。只看「失败」两个字胡乱改 Prompt，四分之三都会开错药。做归因前，先建立一张「症状 → 责任层 → 修复方向」的映射表，防止把所有失败都一股脑往 `AGENTS.md` 里塞：

| 失败症状桶 | 常见轨迹特征 | 优先改哪一层 | 误修的典型坑 |
|---|---|---|---|
| 没读到项目约定 | 根本没打开 `CONTRIBUTING.md`，漏写 CHANGELOG | `AGENTS.md` / `Skill` | 错怪模型能力差，盲目换更贵的模型 |
| 过早宣布完成 | 改完代码没跑测试或测试失败就结束 | `Stop` 钩子（确定性闸门） | 只写软提示「请务必检查」，压不住漏网 |
| 工具误用或环境不对 | 反复调用不存在的 `pytest` 或路径报错 | 工具说明 / 环境配置 / `AGENTS.md` | 放任模型每次都靠撞墙试错 |
| 上下文丢了约束 | 前期遵守、压缩或长对话后违背约束 | 移出对话历史（改常驻指令或钩子） | 单纯加大上下文窗口，成本飙升 |
| 模型能力不足 | 读全了信息、跑了测试仍写不出正确算法 | 不改 harness（拆任务 / 换模型 / 训练） | 往 harness 堆大量脆弱特判规则 |

```python
import harness_lab as lab, json, time
assert "base_rows" in globals(), "这一课用到前面的结果：先按顺序跑第 12 课的「基线跑 3 遍」"
fails = [r for r in base_rows if not r["ok"]]
ss.table([[r["task"], r["rep"], r["why"], r["steps"]] for r in fails], ["题", "第几遍", "判分", "模型调用"], f"基线的 {len(fails)} 次失败")
print(lab.brief(fails[0])[:2500] if fails else "基线全过了：把第 12 课换成 sdk-minimal 或去掉某个工具再跑一次，制造一些失败。")
ss.note("看「判分」列与下面展开的首条压缩轨迹：先把失败样本按表归类，再决定是否值得写自动诊断提示词。")
```

> 思考：`lab.brief()` 把原始几万字的事件流截断压缩成了 4000 字以内给诊断者读。这种压缩最容易丢掉哪类根因证据（例如跨步重复编辑、大日志里的某一行报错）？

## 诊断者：按症状分桶
分桶表沿用一线常见的失败类型；每条要给证据（轨迹里的哪一步）和该改的层。

```python
BUCKETS = ["没读到项目约定", "工具误用或环境不对", "上下文丢了约束", "过早宣布完成", "权限或沙箱卡住", "改错了地方或范围不对", "模型能力不足"]
LAYERS = ["AGENTS.md 规则", "skill", "记忆", "工具说明或配置", "钩子（确定性检查）", "编排（计划/目标/子 agent）", "不改 harness（模型问题）"]
def diagnose(row):
    prompt = (f"你在给一个 coding agent 的失败做归因。症状分桶只能从这些里选：{BUCKETS}；建议改的层只能从这些里选：{LAYERS}。\n"
              "项目约定写在工作区的 CONTRIBUTING.md 里（agent 需要自己去读）。\n"
              "只输出一个 JSON：{\"bucket\": ..., \"harness_problem\": true/false, \"evidence\": \"轨迹里的哪一步说明了什么\", \"layer\": ..., \"fix\": \"一句话改法\"}\n\n轨迹：\n" + lab.brief(row))
    return lab.parse_json(ss.llm(prompt))
diags = []
for r in fails[:8]:
    try:
        d = diagnose(r)
    except Exception as e:
        d = {"bucket": "诊断失败", "harness_problem": None, "evidence": str(e)[:80], "layer": "", "fix": ""}
    diags.append((r, d))
ss.table([[r["task"], d.get("bucket"), d.get("harness_problem"), d.get("layer"), d.get("evidence", "")[:120], d.get("fix", "")[:80]] for r, d in diags],
         ["题", "症状", "harness 问题", "该改的层", "证据", "改法"], "诊断结果")
from collections import Counter
ss.bars(dict(Counter(d.get("bucket") for _, d in diags)), "失败按症状分桶")
ss.note("盯住条形图里最高的那一两根柱子：进化资源有限，永远先修占比最高、且标记为 harness 问题的头部症状，而不是去追单次偶发错误。")
```

> 思考：为什么这里要求诊断者必须输出 `evidence`（轨迹里的哪一步说明了什么）并且用受限枚举 `BUCKETS` / `LAYERS`，而不是让它自由写一段分析报告？

## 人工抽查：诊断准确率
自己读前几条轨迹（上面 `lab.brief` 打印的格式），在下面填你的判断，算和诊断者一致的比例。不填就默认你同意诊断者——那这个数就没有意义，所以至少改一条你认真看过的。

```python
mine = {i: d.get("bucket") for i, (_, d) in enumerate(diags[:5])}   # 改成你的判断，例如 mine[0] = "过早宣布完成"
agree = sum(mine[i] == diags[i][1].get("bucket") for i in mine)
ss.kv({"抽查条数": len(mine), "一致": agree, "诊断准确率（相对你）": f"{agree / max(1, len(mine)):.0%}"}, "诊断者被量了一次")
ss.note("诊断者也是 LLM，也会胡说八道：在把诊断结果接入自动进化循环之前，必须先用人工抽查校准它的分桶准确率。")
```

**动手改一改**：零 API 花费，亲自当一次评审员校验诊断者。
- **改动**：先运行 `print(lab.brief(fails[0]))` 读完第 1 条轨迹，把你认为真正的症状填进 `mine[0] = "..."`（例如 `"过早宣布完成"`），再重跑上面这一格。
- **预期**：`诊断准确率（相对你）` 会反映 LLM 诊断者与人类判断的真实偏差。
- **说明**：如果 LLM 诊断者准确率低于 80%，直接拿它驱动自动改配置只会南辕北辙——得先修诊断提示词。

> 思考：如果大多数失败都落在「没读到项目约定」，这其实是一个很便宜就能修的 harness 问题（约定没进上下文）。如果落在「模型能力不足」，改 harness 的收益就有限，该考虑换模型或拆任务。你的分桶结果更像哪种？

## 对照与坑
- 对照：[HarnessFix](https://arxiv.org/abs/2606.06324)（2026）：先基于轨迹诊断出 harness 的缺陷类型再定向修，比初始 harness 提升 6.3%–18.4%（论文自报）；[AHE](https://arxiv.org/abs/2604.25850)（2026）：把「组件、经验、决策」三类可观测性做成支柱，让每次改动都对应一个可被证伪的约定。
- 坑：诊断者读的是压缩过的轨迹（`lab.brief` 截断了长输出），它看不到的东西就诊断不出来；证据字段让你能回头核对。
- 坑：别让诊断者看判分规则的全部细节再去诊断——它会倾向于把一切归到判分关心的那几条上。

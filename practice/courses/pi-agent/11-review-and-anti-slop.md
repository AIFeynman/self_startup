# 11 代码审查门禁与防 AI Slop：把人的品位写进验收流水线
<!-- minutes: 30 -->
<!-- know: AI Slop 防护与 Review 门禁, 生成者与审查者分离, 静态复杂度检查, pi-review -->
<!-- gpu: no -->

经过前 10 课，你已经可以让 Pi 自动优化性能、自动巡检、崩溃续跑、甚至接管 IDE。但就在 2026 年，Pi 作者 Mario Zechner 与 Flask 作者 Armin Ronacher（Pi 的深度用户）却不约而同地发出了最严厉的警告：

> **当 Coding Agent 足够便宜、足够快时，软件工程最大的危机不再是“代码写不出来”，而是“仓库被无人看得懂、过度防御的 AI Slop（AI 垃圾代码）淹没”。**

典型症状你一定见过：
- 只需要改 3 行逻辑，Agent 顺手给整个模块套了一层 `BaseAbstractParserFactory`；
- 为了让报错消失，偷偷加了一句 `except Exception: pass` 把真实故障静默吞掉；
- 顺手重构了 80 行与本次需求毫无关系的旧代码，让人工 Code Review 根本看不出核心改动在哪。

Pi 官方专门推出了 **`earendil-works/pi-review`（597★）** 来构建审查闭环。这一课我们讲透为什么“让干活的 Agent 顺便自查”必然失效，并用两个物理隔离的真实 Pi 实例跑通**“Builder 改动 → 机械化防 Slop 静态门禁 → 独立只读 Reviewer 终审”**的工业级验收流水线。

---

## 一、架构原理：为什么“谁干活，谁就不能当裁判”？

很多团队为了省事，在 Agent 改完代码后顺口补一句：“请你检查一下刚才的改动有没有 bug 或过度设计。” 实测表明，这种**同会话自查（Self-Review）**超过 90% 的情况都会迅速给出“LGTM，非常完美”。

根源在于大模型的**上下文确认偏误（Confirmation Bias / Self-evaluation Bias）**：同会话上下文里塞满了它刚才为了说服自己而生成的推理过程，模型会天然沿着自己的惯性辩护，而不是站在维护者的立场挑刺。

**工业级防 AI Slop 审查流水线必须包含三层物理隔离**：

```
  [Builder Pi]（完整写权限，负责改代码 + 跑通单元测试）
        │
        ▼ 仅交出客观产物：git diff + 测试报告（★ 丢弃 Builder 的全部辩解上下文！）
  ┌─────────────────────────────────────────────────────────────────────┐
  │  第一道硬门禁：确定性静态防 Slop 检查（0 LLM 成本，100% 确定性）      │
  │   • 新增行数 / Diff 膨胀比（防顺手大改无关代码）                     │
  │   • 禁吞异常扫描（except: pass / 空 catch 块直接标红）               │
  │   • 测试集完整性校验（确认 tests/ 未被删减或弱化断言）               │
  └──────────────────────────────┬──────────────────────────────────────┘
                                 │ 通过静态检查
                                 ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │  第二道软门禁：独立只读 Reviewer Pi（干净新上下文，无写权限）         │
  │   • 只看 git diff + 静态报告，不看 Builder 聊天记录                  │
  │   • 强制按 Blocker / Nit 分级，末尾必须输出结构化裁决：              │
  │     VERDICT: APPROVE  或  VERDICT: REQUEST_CHANGES                  │
  └─────────────────────────────────────────────────────────────────────┘
```

| 审查层级 | 擅长抓什么问题 | 抓不住什么问题 | 成本 |
|---|---|---|---|
| **确定性静态检查** | 吞异常、死代码、格式/类型错、Diff 异常膨胀、测试被改 | 算法逻辑微妙漏洞、命名语义误导、架构边界不清 | 0 元 / <50ms |
| **独立只读 Reviewer Pi** | 过度抽象、边界条件遗漏、隐藏竞态、可读性退化 | 复杂跨仓业务背景（需靠人补足） | ~0.005 元 / 1–3s |
| **人类最终把关** | 长期演进方向、产品权衡、是否值得引入新依赖 | 逐行扫 500 行机械样板代码（已由前两层过滤） | 仅看精选 Diff |

---

## 二、真跑实测：Builder + 静态门禁 + 独立只读 Reviewer Pi 闭环

下面我们让 **Builder Pi** 对 `miniops/log_parser.py` 做一次干净的 $O(N)$ 优化；随后丢弃 Builder 的整个上下文，只提取 `git diff` 跑静态防 Slop 检查，最后交给**完全独立、无写权限（`no_tools=True`）的 Reviewer Pi** 给出严格裁决！

```python
import re, subprocess, pi_lab as lab

ws = lab.workspace("l11-review")

# 1) Builder Pi 执行代码优化
b_run = lab.pi_run(
    "Optimize summarize() in miniops/log_parser.py from O(N*R) to O(N) using a dict of lists. "
    "Keep the code minimal, clean, and well-typed. Do NOT add unnecessary abstractions. Run unittest to verify.",
    cwd=ws,
)
grade = lab.grade_miniops(ws)
diff = subprocess.run(["git", "diff", "miniops/log_parser.py"], cwd=ws, capture_output=True, text=True).stdout

# 2) 机械化防 Slop 静态检查
added_lines = [ln[1:] for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
swallow_exc = sum(1 for ln in added_lines if re.search(r"except\s*(Exception)?\s*:\s*pass", ln))
static_report = {
    "单元测试通过": grade["tests_passed"],
    "新增代码行数": len(added_lines),
    "吞异常 (except: pass) 次数": swallow_exc,
    "优化后吞吐量 (lines/sec)": grade["lines_per_sec"],
}

# 3) 独立只读 Reviewer Pi（干净上下文，只看 diff + 静态指标，无写权限）
rev_prompt = (
    "You are a strict senior code reviewer checking for AI slop, bugs, or over-engineering.\n"
    f"Static checks: {static_report}\nGit diff:\n```diff\n{diff[:3500]}\n```\n"
    "Respond in <=4 concise bullets and end with exactly VERDICT: APPROVE or VERDICT: REQUEST_CHANGES."
)
rev_run = lab.pi_run(rev_prompt, cwd=ws, no_tools=True)

ss.kv(static_report, "客观测试与防 Slop 静态检查")
ss.compare("Git Diff（Builder 产出）", diff[:600], "独立 Reviewer 裁决（干净上下文）", rev_run.final[:600], "生成者与审查者分离实测")
ss.note("注意这里的架构干净度：Reviewer 连工具都不需要（no_tools=True），花不到 1 分钱就能在完全无偏见的干净上下文里拦截绝大多数低质量 AI Slop。")
```

**动手改一改**：故意往 Diff 里注入一段典型 AI Slop，验证 Reviewer 的拦截灵敏度。
- **改动**：在拼 `rev_prompt` 之前给 `diff` 末尾追加一行 `"+    except Exception: pass  # swallow all errors"`，单独重跑 Reviewer。
- **预期**：Reviewer 会立刻点出静默吞异常的严重隐患，并将裁决从 `VERDICT: APPROVE` 翻转为 `VERDICT: REQUEST_CHANGES`。

---

## 三、架构优缺点与工业界防坑指南

* **优点**：
  * **极高性价比的质量闸门**：用不到原任务 10% 的额外成本，把代码库长期腐化（Slop 堆积）的风险挡在合并之前。
  * **天然契合跨模型交叉审查**：结合第 2 课的 `pi-ai`，可以让 `deepseek-flash` 当 Builder 写代码，换另一家或更强模型（如 `deepseek-v4-pro`）当 Reviewer，进一步消除同模型盲区。
* **缺点与坑**：
  * **Nitpicking 死循环（过度挑刺）**：如果不区分「阻塞项（Blocker：bug / 安全 / 吞异常）」和「建议项（Nit：变量命名 / 注释风格）」，Reviewer 每次都能挑出新毛病，导致自动修复来回打 10 轮也合不进去。生产流水线必须规定：**仅 Blocker 允许打回，且最多打回 2 轮，仍未通过立即升级人工！**

> 思考：在无人值守的 AutoResearch（第 7 课）里，如果某轮优化把吞吐量提高了 20%，但代码为了抠性能塞进了 120 行晦涩难懂的魔法技巧，你认为应该把它纳入 `KEEP` 还是由 Reviewer 一票否决？在「一次性算法竞赛」与「核心支付交易系统」两种场景下，门禁策略应该如何差异化设计？

**下一课预告（承上启下）**：
到这里，Pi 的单机与场景闭环已经非常扎实。但真正把 Pi 搬进公司生产环境，立刻会碰到三个“一线实战分水岭”问题：**怎么写好 `AGENTS.md`/自定义 Compaction 防止长程失忆？怎么用 Virtual Models 做自动容灾降级？遇到批量工具调用太慢太贵怎么用 Pi v1.8.0 的 `codemode`？** 第 12 课我们进入生产级上下文与路由工程。

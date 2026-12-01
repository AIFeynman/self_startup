# 2 工具：模型看到的，和真正执行的
<!-- minutes: 35 -->
<!-- know: 工具调用, 工具执行器, Programmatic Tool Calling, Code mode, 工具错误恢复 -->

模型并不「执行」工具，它只输出一段「我要调哪个工具、参数是什么」的文字；真正执行、校验参数、处理失败的是 harness 里的**工具执行器**。dsh 有两种执行器：
- `tool-executor-native`（默认）：模型每次调一个或几个工具，一次请求一来一回；
- `tool-executor-ptc`（Programmatic Tool Calling，又叫 Code mode）：只给模型一个 `run_code` 工具，模型写一段程序，在程序里循环调用其他工具，中间结果不回到上下文，只有最终输出回来。

这一课回答：**同样的工具，换一种调用方式，步数和 token 能差多少？工具不顺手时模型会怎么绕？**

## 读执行器的说明
两个执行器同一作用域只能挂一个。把「工具定义」和「执行器」拆开，意味着同一套文件/搜索/Shell 能力可以按任务形态切换交互协议：

| 模式 | 模型看到的接口 | 中间数据去向 | 优势 | 短板 |
|---|---|---|---|---|
| `tool-executor-native`（默认） | 全部启用工具的 JSON Schema | 每次工具返回都进上下文 | 单步简单、容错好、便于人工审批每步 | 批量处理时往返多、大输出撑爆上下文 |
| `tool-executor-ptc`（Code mode） | 仅 `run_code` + 生成的 SDK 说明 | 中间结果留在脚本内存，只返回最终 print | 批量读取/过滤大幅省步数与 token | 依赖模型一次写对脚本，出错调试成本高 |
| 延迟加载（Tool Search） | 核心工具 + `tool_search` 元工具 | 按需展开冷门工具 Schema | 工具数 50+ 时把 Schema 固定开销压成常数 | 多一次搜索往返，检索不准会漏工具 |

看 PTC 的源码入口，注意它怎样给模型生成「SDK」、怎样限制一个程序里的子调用数。

```python
import harness_lab as lab, json, time
lab.src("packages/core/tool-executor-ptc/README.zh.md", "## 概述", 6, "PTC 执行器做什么")
ss.table([[r[0], r[1], "禁用" if r[2] else "启用"] for r in lab.dump("sdk") if "executor" in r[0] or r[0] == "ptc-runtime"], ["id", "包", "状态"], "sdk 里的执行器")
ss.note("看状态列：默认 sdk 同时内置了两个执行器，但只启用 native、禁用 ptc；切执行器只需要一段 4 行 YAML patch，不动任何业务代码。")
```

> 思考：为什么 PTC 执行器必须限制「单个程序里的最大子调用数」和执行超时？如果不限制，模型写错一个循环会造成什么后果？

## 一个要读很多文件的任务：native vs PTC
任务：统计 textkit 每个 `.py` 文件里的函数个数和行数，写成表。native 执行器下模型通常一个个文件读；PTC 下它可以写一段循环一次做完。

```python
PTC = lab.patch("ptc", """
- id: tool-executor-native
  disabled: true
- id: tool-executor-ptc
  disabled: false
""")
task = "统计 textkit/ 和 tests/ 下每个 .py 文件的函数个数（def 开头的行）和总行数，结果写到 stats.md 的表格里。"
rows = []
for name, patches in (("native", []), ("ptc", [PTC])):
    ws = ss.workspace(f"tools-{name}", lab.project())
    r = ss.agent(task, ws, patches=patches, title=name)
    t = r.tokens()
    rows.append([name, len(r.usage), " ".join(r.tools[:8]), t["inputTokens"] + t["cacheReadTokens"], t["outputTokens"], f"{r.cost:.4f}", round(r.seconds), (ws / "stats.md").exists()])
ss.table(rows, ["执行器", "模型调用", "工具", "输入 token", "输出 token", "元", "秒", "写出 stats.md"], "同一任务，两种执行器")
ss.note("重点对比「模型调用」和「输入 token」两列：批量扫描类任务里，PTC 把多次工具往返折叠进一段代码，避免了把每个文件全文反复塞进上下文。")
```

**动手改一改**：把上面的 `task` 换成只需看 1 个文件的小任务（例如 `"把 textkit/core.py 里 slugify 的 docstring 翻译成英文"`），再对比 native 与 PTC。
- **改动**：替换 `task` 字符串，重跑这一格。
- **预期**：简单单步任务上 PTC 的步数优势消失，甚至因多写胶水代码而略慢或输出 token 更多。
- **说明**：执行器没有绝对优劣——数据密集、循环过滤适合 PTC，交互试探、单点编辑适合 native。

> 思考：PTC 省的是哪一部分 token？如果中间某个文件读出来是 50KB，两种方式下它分别会不会进上下文？PTC 的代价是什么（提示：模型要写对程序，出错时调试信息也更少）？

## 拿掉一个工具，看模型怎么绕
用 patch 关掉 `tool-fs`（读写编辑文件的工具），只留 shell，再做一道修 bug 的题。

```python
NOFS = lab.patch("no-fs", """
- id: tool-fs
  disabled: true
""")
r = lab.run("slug-lower", tag="nofs", patches=[NOFS], show=True)
ss.kv({"判分": r["why"], "用到的工具": " → ".join(r["run"].tools), "模型调用": r["steps"]}, "没有文件工具时")
ss.note("看「用到的工具」：即使拿掉专用文件工具，模型也能用 shell 里的 cat/python/sed 绕过完成任务——但安全边界和可读性会立刻变差。")
```

> 思考：既然单靠一个 Shell 工具模型就能完成文件读写，为什么几乎所有成熟的 coding harness 仍然要单独提供 `read_file` / `edit_file` 等专用文件工具？（提示：从权限审计、大文件截断、行号定位、编辑冲突和跨平台兼容性五个角度想）

## 工具报错时
让工具报错：工作区里放一个模型会去跑、但一定失败的测试命令说明，看它读到错误后怎么调整。

```python
extra = {"Makefile": "test:\n\tpython -m pytest tests\n"}
r = lab.run("chunks-tail", tag="toolerr", extra=extra, show=True)
errs = [e for e in r["run"].of("tool/result") if e["data"]["message"].get("isError") or "No module named pytest" in ss._text(e["data"]["message"]["content"])]
ss.kv({"判分": r["why"], "出错的工具结果": len(errs), "用到的工具": " → ".join(r["run"].tools)}, "撞到 pytest 不存在之后")
ss.note("看「出错的工具结果」与「判分」：把原始 stderr 清晰地回填给模型，比替它吞掉异常更能促成自我恢复；但每次撞墙都会白花一轮 token 和时间。")
```

> 思考：项目里 CONTRIBUTING.md 写了「本项目不用 pytest」。模型是先读约定再动手，还是先撞墙再回头读？这个差别后面「写回」那一课会用到：一条经验写进哪里，才能让它下次先读到。

## 对照与坑
- 对照：learn-claude-code s02（工具注册表 + 分发）；dsh-handbook 第 8 章；Anthropic 的 Programmatic Tool Calling 与 Cloudflare 的 Code Mode 是同一个思路。
- 坑：在纯 PTC 下，模型直接调程序专用的工具会得到 `UNKNOWN_TOOL`——「通告给模型的」和「能调的」保持一致，这是故意的。
- 坑：`disabled: true` 关掉的是整个插件；只想对模型隐藏某个工具、但保留给别的插件用，要看该插件自己的配置项。

## 前沿：工具爆炸与渐进式披露（Tool Search / Deferred Tools）
上面演示的只有几个内置工具。但生产级 Harness 一旦接上 3–5 个 MCP 服务，工具数很容易飙到 50–100 个，会立刻引发三个问题：
1. **Context 膨胀**：每个工具的 JSON Schema 平均 150–300 token，80 个工具还没开始对话就吃掉 1.5–2 万 token，且每轮都要重复计费；
2. **选择准确率下降**：相似工具一多（如 6 个不同平台的 `search_*`），模型更容易选错或填错参数；
3. **动态增删破坏 Prompt Cache**：如果每轮按需动态修改 tools 数组前缀，前缀缓存会频繁失效。

2025–2026 主流 Harness（如 Claude Code 的 Tool Search、Skill 渐进披露）的做法是**延迟加载（Deferred Loading）**：就像去餐厅点菜，80 个工具全量注入等于每说一句话都要把 80 页厚菜单全文背一遍，哪怕你今天只改两行 Python；延迟加载则是桌面上只留 6 个常用核心工具 + 一个轻量的 `tool_search` 元工具（以及各工具的一句话目录），真要查 Jira 或发 Slack 时再按需翻出那 1 个工具的完整 Schema。下面拖滑块看工具总数从 10 涨到 120 时，全量注入 vs 延迟加载在 10 轮对话里的累计 Schema token 开销：

```python
def schema_cost(n_tools):
    tokens_per_tool = 220
    turns = list(range(1, 11))
    # 全量注入：每轮都把全部 n_tools 的 schema 喂给模型
    full_pts = [(t, t * n_tools * tokens_per_tool) for t in turns]
    # 延迟加载：固定 6 个核心工具 + 1 个 tool_search + 每次任务平均按需展开 3 个冷门工具
    active = min(n_tools, 6 + 1 + 3)
    defer_pts = [(t, t * active * tokens_per_tool + n_tools * 18) for t in turns]  # 18 tok/tool 的极简索引目录
    saved = 1.0 - defer_pts[-1][1] / max(1, full_pts[-1][1])
    return ({"全量注入 Schema（累计 token）": full_pts, "延迟加载 Tool Search（累计 token）": defer_pts},
            f"共 {n_tools} 个工具、10 轮累计：全量 {full_pts[-1][1]:,} tok vs 延迟加载 {defer_pts[-1][1]:,} tok（省 {saved:.0%}）")

ss.sweep(schema_cost, [10, 20, 40, 80, 120], param="工具总数",
         title="工具数越多，全量注入 Schema 越吃上下文；延迟加载把开销压成常数级", x="对话轮数", y="累计 Schema token", start=80)
ss.note("拖动滑块把工具总数拉到 80–120：全量注入的累计 Schema token 呈线性飙升，而延迟加载把每轮开销锁定在常数级，10 轮即可省下近 90% 的上下文成本。")
```

> 思考：如果把 `tool_search` 查到的新工具 Schema 直接插到系统提示词最前面，会有什么副作用？（提示：结合下一课的 Prompt 缓存前缀命中来想，应该插在对话尾部还是系统前缀里？）

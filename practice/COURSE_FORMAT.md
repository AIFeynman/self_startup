# 实践课格式

一门课一个目录：`practice/courses/<id>/`（平台自带）或 `data/practice/courses/<id>/`（生成的；练习环境、源码、产物在 `cache/practice/`）。

## course.json

```json
{
  "title": "从零训练一个小语言模型",
  "topic": "LLM 训练",
  "summary": "一句话说明学完能做什么",
  "level": "入门 / 进阶",
  "repo": "https://github.com/owner/repo",
  "runtime": "cloud",
  "pip": ["transformers==4.57.6"],
  "know": ["分词", "自注意力"]
}
```

- `repo`：要学的仓库，平台在本机 clone，运行时工作目录就是仓库根目录；没有仓库就省略。`ref` 建议固定到 tag、分支或 40 位 commit hash（课里引用的源码行号与接口才不会漂移）。
- `runtime`：`cloud` = 阿里云 GPU（用时才开机，按小时计费），`local` = 本机（CPU / Apple GPU）。
- `pip`：课程额外依赖。`torch` 由运行环境自带，不要写。
- `torch`（可选）：依赖和共享环境冲突时（比如要新版 torch / transformers），写版本号如 `"2.8.0"`，本机为这门课单独建虚拟环境、注册单独的内核，不影响其他课。macOS 14 上 MPS 能用的版本：2.5.1（共享环境）、2.8.0；2.15 会崩。
- `know`：这门课涉及的关键概念，页面上可以点开查知识库或让 Claude 讲解。

## NN-xxx.md（一课一个文件，按文件名排序）

```markdown
# 1 分词器：模型看到的不是字
<!-- minutes: 10 -->
<!-- know: 分词, BPE, 词表大小 -->
<!-- gpu: no -->

一两句话说明这课的目标。

## 第一步的标题
讲解（为什么这样设计、常见误区，可以用表格和公式）。

（这里放一个 python 代码块；信息串可带 long 表示要跑几分钟以上、gpu 表示需要 GPU）

> 思考：一个让人停下来想的问题（页面上可以点「问 Claude」对答案）。
```

- `## ` 分步，每步建议遵循「**五件套**」：
  1. **讲解**：**只在核心算法或反直觉的关键观念处**，用 2–3 句极简具体数字或真实场景例子做铺垫（常规工程概念与已直观处不要硬加，保持精炼），再讲为什么这样设计、常见误区；涉及公式或配置参数时配一张**符号/参数含义表**（含义、默认值、调大/调小会怎样）。
  2. **短代码格（建议 ≤ 25 行）**：只露核心逻辑，样板代码/数据加载/判分器一律放 `lib/*.py`；尽量控制在 10–30 秒内跑完。涉及训练数据、打分或工具调用时，先打印 1–2 条**真实完整样例**，再跑批量统计。
  3. **读结果要点（`ss.note(...)`）**：每个出表或出图的代码格末尾用 1–2 句 `ss.note(...)` 点明「盯哪一列/哪条线、反直觉现象为什么出现、核心结论是什么」，不要只抛数字不解读。
  4. **交互调参或动手微调**：每课至少包含 1 个 `ss.sweep` 滑块或 1 处「**动手改一改**（改动 → 预期 → 说明）」提示，鼓励做 10 秒可验证的微实验 / 反例消融。
  5. **思考题（`> 思考：`）**：除纯总结节外，每步配 1 个思考题，优先问机制、反例、边界条件或工程权衡，避免死记硬背。
- **章末与横向总结**：每课末尾（或每 3–4 课阶段节点）建议配一个「**对照与防坑**」小节或横向对比表，拉通同类算法/方案的本质差异，并说明「小实验 vs 工业界大规模实战」的区别与常见坑。
- 同一门课的所有代码格共享一个内核（变量跨课保留），开头已执行 `import ss`，当前目录是仓库根目录。
- 可视化用 `ss`（**严禁使用 `matplotlib` 或 `ipywidgets`**），常用签名：
  - `ss.kv(pairs, title="")`
  - `ss.table(rows, cols=None, title="")`
  - `ss.bars(items, title="", unit="", stacked=False)`
  - `ss.line(series, title="", x="step", y="loss")`
  - `ss.compare(a_title, a_text, b_title, b_text, title="")`
  - `ss.note(text, level="info")`
  - `ss.code(text, lang="python", title="", start=1, mark=())`
  - `ss.tokens / pieces / topk / heat / image / trace / train_live / env_info / device`
- 显示图片用 `ss.image(img, title="", boxes=None, caption="")`：img 是 PIL.Image / numpy 数组（uint8，或 0–1 浮点灰度）/ 文件路径，传列表排成网格；`boxes=[(x1, y1, x2, y2, 标签), ...]` 用原图像素坐标，页面叠加彩色检测框（多张图时 boxes、caption 按图给列表）；长边超过 `max_side`（默认 512）等比缩小后以 PNG 送到页面。别再用 `ss.heat` 画缩略图。
- 想让读者拖动参数看曲线变化，用 `ss.sweep(fn, values, param="β", x="Δ", y="损失")`：fn(值) 返回 {曲线名: [(x, y), ...]}（可返回 (曲线, "读数说明")），各取值先算好、共用一套坐标，页面上拖滑块切换。内核里没有 matplotlib / ipywidgets，页面也显示不了 ipywidgets 控件。
- 调大模型用 `ss.llm(prompt, system)`，走本机 Claude，不需要 API key。
- 取数据用 `ss.fetch_head(modelscope 数据集, 文件, 行数, 存放路径)`，只下前 N 行。

## 课程自带模块（lib/）

课程目录下 `lib/*.py` 会在每次起内核时拷进运行目录，格子里直接 `import`。多课共用的练习任务、判分器、辅助函数放这里，别塞进代码格。例：`agent-harness/lib/harness_lab.py`。

## 调 DeepSeek Harness（dsh）跑真实 Agent

- `ss.agent(prompt, 工作区, profile="sdk", patches=[...], env={...}, approve=fn)`：跑一轮，格子里实时画轨迹；返回 `Run`（`final / reason / events / tools / usage / sub_usage / cost / approvals`）。
- `ss.harness(...)` 起一个可复用的运行时（同一会话多轮、`resume=True` 恢复）；`ss.workspace(名字, {路径: 内容})` 建练习目录（会 `git init`，并隔离本机 `~/.agents`）。
- 按真实 usage 记账：单格超 `ss.CELL_CAP`（2 元）、整门超 `ss.COURSE_CAP`（60 元）自动中止；`ss.spent()` 看已花。
- 平台自测时设环境变量 `SS_DSH_FAKE=1`：`ss.agent` 不起 dsh、不调模型，返回形状相同的合成结果，用来把格子从头到尾跑通而不花钱。

# 实践课格式

一门课一个目录：`practice/courses/<id>/`（平台自带）或 `data/practice/courses/<id>/`（生成的）。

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

- `repo`：要学的仓库，平台在本机 clone，运行时工作目录就是仓库根目录；没有仓库就省略。`ref` 可选，固定到某个 tag 或分支（课里引用的源码行号才对得上）。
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

- `## ` 分步，每步建议「讲解 → 一个短代码格 → 一个思考题」。
- 同一门课的所有代码格共享一个内核（变量跨课保留），开头已执行 `import ss`，当前目录是仓库根目录。
- 可视化用 `ss`：`ss.kv / table / bars / tokens / topk / heat / image / compare / line / trace / code / note / train_live / env_info / device`（`ss.code(text, lang, title, start, mark)` 显示带行号、高亮的代码）。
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

# 技术地图图解任务书（每个画图子任务共用）

## 目标
把知识库「技术地图」（`docs/designs/ai-master-map/map.json`）画成一套「看图就懂」的长图，总数 40 张（`plan.json`）。T0 是总图，T1 是总脉络，其余 38 张每张负责 1–5 个子方向。
读者只看你这张图，就要能说出三件事：
- 这几个子方向的体系：有哪些知识点，谁和谁相关；
- 核心机制怎么做：一步步、带数字；
- 经典做法和新做法差在哪：同一个例子、一个数字。

信息要压缩：一个面板讲透一个机制，不要每个知识点各画一个小面板。

## 必读（按顺序）
1. Skill：`skills/explain-figure/SKILL.md`、`references/patterns.md`、`references/example_lora.py`（看 `example-lora.png`）。**严格照 SKILL.md 做**：
   - 不画表格和罗列，不要“方框 + 一段说明”；
   - 关键差异编码进颜色、形状和数量；
   - 文字只做一行以内的标注。
2. 已验收的样例：`practice/courses/minimax-m4/assets/draw_m4_msa2_select.py`、`draw_m4_shared_kv.py`、`draw_m4_f2.py`，以及同名 PNG。
3. 公共模块 `docs/designs/ai-master-map/figures/mapfig.py`：读一遍，它会自动画两个面板：
   - **① 体系**：子方向列 → 知识点卡片（ID + 名称 + 一句话本质），图内关联连线，↗ 标出跨图去向；
   - **脉络**：每个知识点一条演进链，含年份、和前一步的关系、文献短名。

   全部知识点、全部演进节点、全部引用文献都靠这两个面板保证上图（`check_coverage.py` 核对）。运行 `python3 mapfig.py <图id>` 可以先看自动面板长什么样。
4. 材料：`map.json` 里你负责的子方向。每个知识点有这些字段：
   - `core`、`keypoints`、`details`（带数字）、`essence`；
   - `key_formula`、`story`、`remember`；
   - `timeline`（每步的 problem / change / effect 和 refs）；
   - `cases`（模型案例 what / why / vs）、`related`。

   读取方式：`from mapfig import SUB, POINT, points_of`。

## 你要手画的部分（自动面板之间）
脚本 `docs/designs/ai-master-map/figures/draw_<图id小写>.py`，骨架：
```python
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *          # Fig、start、system_panel、lineage_panel、finish、SUB、POINT、颜色常量
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK
f, y = start("A1", "贯穿例子：……")      # 副标题写贯穿全图的具体例子
y = system_panel(f, y, "A1")
y0 = y; y = f.section(y, 430, "② 结论句……", "A.1.1 · A.1.2 · A.1.4"); ...; y = y0 + 430 + 20
...
y = lineage_panel(f, y, "A1", "⑥")      # 编号接着手画面板往下排
finish(f, y, "A1", "账本：全图关键数字一行写完（标出估算）")
```

**原理面板**：每个子方向至少 1 个，按 SKILL.md 第 1.3 节画“怎么做”：
- 前向数据流：输入 → 每步的中间结果画成带维度的块、格子或向量；
- 玩具数值例子，用真实或小尺寸的数；
- 必要时加上硬件、时间和字节账。

挑这个子方向里最核心的 2–4 个机制，合在一个贯穿例子里画；面板右上角写覆盖的知识点 ID。

**对比面板**：整张图至少 1 个，从 timeline 里 rel = 替代 / 改进的步骤挑最重要的几组：
- 经典做法 vs 新做法，用同一个输入并排；
- 每行写一个数字，取材料里 effect 的数；
- 用 `verdict` 标对错或代价。

**手画面板合计要碰到本图 ≥ 60% 的知识点 ID**，写在面板右上角的 ID 标签里，而且要画出它的机制或数字，不能只挂编号。

**数字**：照抄 map.json；自己估算的写“估算 / 示意”并给依据；能算的用 Python 算。

**篇幅**：手画面板合计高度建议 1600–2800 px；画布宽 1200 固定，高度 `finish` 会自动算。

**风格**：中文；下标写 `d_{h}`，不嵌套；面板标题写结论句。

## 自检（交付前必须做）
1. 跑脚本。`f.save` 会自动跑 check_svg，修掉出界、重叠和超长句（超长句尽量改成图）。
2. 运行 `python3 skills/explain-figure/scripts/check_svg.py <svg> --crops <你的临时目录>`，用 Read 逐段看截图，至少看两轮。要修的问题：
   - 文字压线或挤在一起；
   - 箭头指错；
   - 数字和材料不符。
3. `python3 docs/designs/ai-master-map/figures/check_coverage.py <图id>` 必须全满。自动面板保证满，手画部分别把它弄坏。
4. 逐个面板自问：只看图，能说出①几步 ②为什么 ③数字是多少吗？

## 约束
- 只新建你负责的 `draw_<id>.py` 和它的输出 `fig-<id>.svg/png`。
- **不要改** `mapfig.py`、`figkit.py`、`check_svg.py`、`plan.json`、`map.json` 和别人的脚本；发现公共模块缺什么，写进汇报。
- 不跑 git，不调用大模型 API，不启动服务。

## 汇报（最后一条消息）
每张图写清：
- PNG 路径和面板列表；
- 每个手画面板覆盖的知识点 ID，用什么元素表达；
- 估算 / 示意的数字；
- check_svg 和 check_coverage 的最终输出；
- 你觉得还不够好的地方。

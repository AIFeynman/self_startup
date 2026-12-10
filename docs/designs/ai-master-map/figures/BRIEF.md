# 技术地图图解任务书 v2（重画用，每个画图子任务共用）

## 目标
把知识库「技术地图」（`docs/designs/ai-master-map/map.json`）画成「看图就懂」的长图，共 40 张（`plan.json`）。你负责其中几张子图的**重画**：旧版脚本 `draw_<id>.py` 已存在，用户验收后提了三条意见，必须全部改到：

1. **开篇不要卡片网格**。换成真正的关系图谱：用 `mapgraph.graph_panel`，按有含义的结构摆放（阶段 / 层级 / 数据流 / 问题 → 方法），边写清关系类型和一句话原因。
2. **核心算法要讲到 YaRN 那个程度，不能偷懒**。多个算法的改进要能在图上直接看出本质差异和相互关系，不能只是「方框 + 一句话」。
3. **时间线要精美，写出每步的核心改进**。`lineage_panel` 已经改好，自动画，你只管调用。

## 金标准样张（先看，照这个水平做）
- 脚本 `docs/designs/ai-master-map/figures/draw_pt2.py`，图 `fig-pt2.png`。
- ① 图谱：`graph_panel` 的用法。
- ⑤ Mid-training 流程：训练流程画成「阶段列 × 属性行」的流程图（上下文长度、RoPE 缩放、学习率曲线、数据配比、长度桶、优化器重置），每格是图元，不是文字。
- ⑥ YaRN 原理：用户点名认可的画法，结构如下：
  - a. **原理一步步**：用真实或示意的数算出来画（每对维度转了几圈，柱状 + 阈值线 + 分区着色）；
  - b. **为什么**：一个直观图（角度圈：训练见过的角度 vs 外推到没见过的角度）；
  - c. **多个算法放在同一坐标系里对比**：PI / NTK / YaRN 的每维缩放曲线画在一张图上，一眼看出「一刀切 / 平滑 / 分三段」的本质差异；
  - d. **关键超参的数值**：温度 ×1.46 / ×1.63 / ×1.89；
  - e. **之后的改进**：一行一个，每行对准前者的一个弱点，并写效果数字。
- ⑨ 脉络：`lineage_panel` 的新样式。

## 每张图的结构
```python
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *                      # Fig、start、lineage_panel、finish、SUB、POINT、points_of、wrap、color
from mapgraph import graph_panel, related_edges
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK
f, y = start("A1", "贯穿例子：……")
y = graph_panel(f, y, "A1", "① 图谱：一句结论", pos={...}, edges=[...], cols=…, rows=…, lanes=[...])
# ② … 手画的原理 / 算法对比面板
y = lineage_panel(f, y, "A1", "⑦")
finish(f, y, "A1", "账本：……")
```
**不要再调用 `system_panel`**，它会被删除。

### ① 图谱（graph_panel）
- 先跑 `python3 -c "import sys; sys.path.insert(0,'docs/designs/ai-master-map/figures'); from mapgraph import related_edges; print(*related_edges('A1'), sep='\n')"`，看图内已有的关系。
- `lanes` 写有含义的分区，例如：
  - 「训练前 / 训练中 / 训练后」；
  - 「问题 → 方法 → 工程」；
  - 「输入 → 编码 → 融合 → 输出」。

  不要简单地「一个子方向一列」，除非子方向本身就是流程上的先后。
- 位置按因果和流程排，让边尽量短、少交叉；不必每个格子都填满。
- 边的类型：
  - `solve`：解决；
  - `cause`：导致 / 暴露问题；
  - `evo`：演进 / 替代；
  - `use`：用到；
  - `pair`：一体两面。

  标签不超过 10 个字。
- 不需要把所有 related 都画成边，挑能讲清结构的 10–18 条。长距离、横穿多列的边宁可不画。
- 参数参考：
  - 3–4 列，`card_w` 默认即可；
  - 5 列用 `card_w≈178`；
  - `row_gap` 取 58–66。
- 画完必须看截图：标签不能压在卡片或其他标签上，线别乱成一团。不满意就调 `pos`。

### 核心算法面板（重点）
- 找核心算法族。从本图知识点的 `timeline` 里找 rel = 改进 / 替代的链，从 `details` 里找对照线（「改进线：A → B → C」）。每张图挑 **2–4 个核心算法族**，每个族一个面板，按 YaRN 面板的 a–e 结构画：
  1. **原理一步步**：同一个玩具输入，画出中间量。数要能算的用 numpy 现算；示意数标「示意」。
  2. **多算法同图对比**：最关键的一步。把同一族的几个算法画在**同一坐标系或同一输入**上，让本质差异变成形状差异。例子：
     - PPO / DAPO / GSPO / CISPO：裁剪函数画成「比率 → 有效梯度权重」曲线，叠在一张图上；
     - DPO / IPO / SimPO / KTO：画「margin → loss」的曲线；
     - SGD / Adam / Lion / Muon：对同一个梯度矩阵画更新方向和奇异值谱；
     - MHA / GQA / MQA / MLA：画每 token KV 字节和头共享连线；
     - INT8 / FP8 / MXFP4 / NVFP4：画同一组数的量化网格和误差；
     - BM25 / 稠密 / ColBERT：同一个 query-文档对的打分方式；
     - CLIP / SigLIP：同一个 batch 的相似度矩阵和 loss 作用位置；
     - DDPM / DDIM / Flow Matching：同一条从噪声到数据的轨迹；
     - LoRA / DoRA / PiSSA：同一个权重矩阵的分解方式。
  3. **关系**：用箭头或标注写明谁在改谁的哪个弱点（例如「CISPO：不裁 token，只截 IS 权重 → 保住低概率关键 token 的梯度」）。
  4. **数字**：每个改进配一个效果数字，照抄 map.json 的 effect / details。
- 训练流程、数据管线类内容（如 SFT 流水线、RL 训推管线、推理调度）画成 PT2 ⑤ 那样的**流程图**：阶段列 × 属性行，每格是图元。
- 手画面板合计要覆盖本图 ≥ 60% 的知识点，ID 写在面板右上角，而且要画出机制或数字，不能只挂编号。
- 旧脚本里已经够好的面板（真算了数、有对比的）可以保留，只升级浅的那些。宁可面板少而深，不要多而浅。

### 篇幅与风格
- 手画面板合计高度约 2000–3500 px；画布宽 1200。
- 中文；面板标题写结论句；下标写 `d_{h}`。
- 面板内小节用 a. b. c. 编号，不要用 ①②，避免和面板编号冲突。
- 数字照抄 map.json；估算写「估算 / 示意」并给依据。

## 运行
- 本仓库 `.venv` 里没有 ml_dtypes。统一用：
  ```
  uv run --no-project --with numpy --with ml_dtypes python docs/designs/ai-master-map/figures/draw_<id>.py
  ```
  需要别的包就继续加 `--with`。
- 出图：`f.save` 会自动跑 check_svg，并生成 PNG。

## 自检（交付前必须做）
1. 脚本跑完没有 ⚠：没有重叠、出界、超长句。
2. 运行 `python3 skills/explain-figure/scripts/check_svg.py docs/designs/ai-master-map/figures/fig-<id>.svg --crops <你的临时目录>`，用 Read **逐段看截图**，至少两轮。重点看：
   - 图谱的线和标签；
   - 对比图的曲线是否一眼可分；
   - 数字和材料是否一致。
3. 运行 `.venv/bin/python docs/designs/ai-master-map/figures/check_coverage.py <id>`，必须全满（知识点 / 演进节点 / 文献）。
4. 逐个算法面板自问：只看图，能说出「这几个算法的本质差异是什么、谁改了谁的什么弱点、改进后数字多少」吗？

## 约束
- 只改你负责的 `draw_<id>.py` 和它的输出 `fig-<id>.svg/png`。
- **不要改** `mapfig.py`、`mapgraph.py`、`figkit.py`、`check_svg.py`、`plan.json`、`map.json` 和别人的脚本。公共模块缺什么，写进汇报。
- 不跑 git，不调用大模型 API，不启动服务。

## 汇报（最后一条消息，简短）
每张图写：
- PNG 路径和面板列表；
- 每个算法面板的「多算法同图对比」用了什么坐标或输入；
- 估算 / 示意的数字；
- check_svg 和 check_coverage 的最终输出；
- 还不够好的地方。

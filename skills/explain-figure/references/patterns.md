# 画法片段（figkit）

```python
import sys; sys.path.insert(0, "<skill 目录>/scripts")
from figkit import Fig, GREEN, RED, BLUE, ORANGE, DARK, MUTED
f = Fig(1200, 1000, "标题：一句话说清机制", "例子：用哪组真实数字贯穿全图")
y = f.section(96, 240, "① 结论句", "ID-01")   # 返回面板内容起始 y
```

## 张量 / 矩阵乘
```python
f.S = 14                                   # 小矩阵临时放大
w, h = f.matrix(x, y, 4096, 4096, "gray", "W")              # 高=行 宽=列，对数比例
f.matrix(x2, y, 4096, 8, "idx", "B", size=(16, h))          # 指定像素尺寸，细条矩阵
f.matrix(x, y, 128, 256, "attn", "q", dark_cols=64)         # 前 64 列涂深（如 RoPE 维）
```

## 机制怎么做（第一个面板）
```python
f.rect(62, y + 85, 18, 140, *KIND["emb"], 1.4)              # 输入 x 条
f.grid(150, cu - 60, 120, 120, "gray", 4, 4)               # 冻结的 W
f.trap(150, cl, 110, 120, 32, "idx", "A")                   # 降维 4096 → 8：收窄梯形
f.trap(294, cl, 110, 32, 120, "idx", "B")                   # 升维 8 → 4096：张开梯形
f.plus(530, (cu + cl) / 2)                                  # 两路相加
f.text(210, cu + 80, "✗ 冻结：不求梯度、不存 Adam", 11, "middle", "bold", RED)
f.vec(80, ty, [1, 2, 0, 1], kind="emb", cell=28)            # 玩具数值例子，每格写数
f.vec(744, ty, [3.3, 1, 1.4, 0], kind="emb", cell=28, hot={0, 2})   # 变了的维度描红
```
完整写法见 `example_lora.py` 的 ① 面板。

## 步骤与因果
```python
f.chain(x, y, ["key 压缩 4×", "索引用 FP4", "提前两层算"], BLUE)
f.arrow(x1, y1, x2, y2, label="max")
f.curve(x1, y1, x2, y2, bend=-40, label="读 32 MiB")         # HBM → SRAM 的弯箭头
f.verdict(x, y, True, "推理时合并，零额外延迟")
```

## 硬件场景
```python
f.hw(60, y, 520, 450, "hbm", "HBM（显存）", "这一层缓存的全部历史")
f.hw(700, y, 440, 450, "sram", "SM（计算单元）", "片上 SRAM + Tensor Core")
f.pipe(x, y, 160, width=6 + 2 * math.log2(nbytes / 1024), label="256 MiB")
f.timebar(x, y, [("读索引", 10.0, GREEN), ("打分", 1.1, GREEN), ("注意力", 0.24, ORANGE)], scale=30)
```

## 数量与构成
```python
f.stacked(x, y, 800, 32, [(14, "#8A94A6", "权重"), (14, ORANGE, "梯度"), (84, RED, "Adam")])
f.bars(x, y, [3.51, 0.36, 3.19], labels=["(1,0)", "(3,2)", "(6,5)"], color=RED)
f.cells(x, y, scores, hot={5, 22, 37, 51})                  # 热力格，选中的描红边
f.cells(x, y, attn_8x24, cols=24, cw=10, ch=9)              # 多行热力图
```

## 精度 / 几何
```python
f.numberline(x, y, 560, 63.5, 65.5, 0.5, [(64.65, 64.5)], "BF16 在 64 附近刻度 0.5", RED)
f.plane(cx, cy, 60, [(0.9, 0.9, ORANGE, "q"), (0.0, 0.9, BLUE, "k")])
```

## 对照（对的 vs 错的）
同一输入，左右两列、或上下两行，各自走完整流程，最后一格写结果数字，配 `verdict`。
例：VO-RoPE（旋转→BF16→转回，0.30 → 0.05，−83%） vs 不旋转（0.30 → 0.3008，+0.3%）。

## 共享 / 复用
颜色编码：每份数据一种颜色，使用者（点）涂成它读的那份的颜色；份数少时画扇形线连过去。
标签写清“N 份 × 每份字节 = 总字节；每份被 M 个复用”。不要画一片同色点。

## 检查
```bash
python <skill>/scripts/check_svg.py out/x.svg --crops <scratchpad>/crops
```

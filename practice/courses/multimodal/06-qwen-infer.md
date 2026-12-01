# 6 工业级 VLM 推理：Qwen3-VL 的描述、OCR、图表问答与定位
<!-- minutes: 25 -->
<!-- know: Qwen3-VL, chat template, 视觉 token 展开, OCR, 图表问答, 视觉 grounding, 相对坐标 0-1000 -->

从这一课起换成工业界的主力：**Qwen3-VL-2B-Instruct**（视觉塔是 SigLIP2 系 ViT，2×2 merger，语言主干 Qwen3，2B 参数、bf16 约 4.3GB）。用 `transformers` 原生的 `Qwen3VLForConditionalGeneration` 在 Mac 上跑。
四类最常见的任务各做一遍，而且**每道题都有标准答案**（测试图是程序生成的小票、图表、几何场景），能直接判对错。先看这四类任务在工程上的差异：

| 任务类型 | 输出约定 | 核心瓶颈 | 工程常见兜底 |
|-|-|-|-|
| 看图描述 | 自然语言 | 视觉 token 越多预填充越慢 | 按场景设 `max_pixels` 控制 TTFT |
| OCR 与结构化抽取 | 严格 JSON schema | 小字模糊、字段漏抽或格式漂移 | 正则/Schema 校验 + 金额加总自洽核验 |
| 图表问答 | 数值 / 标签 | 2B–7B 模型心算与坐标轴估读易错 | VLM 只负责读数，汇总计算交给 Python 工具 |
| 视觉定位（Grounding） | 框坐标（Qwen3-VL 为 `0–1000` 相对坐标） | 换模型坐标约定易混、小目标偏移 | 按模型版本严格换算 + 裁剪二次确认 |

## 加载模型，看 chat template 把图变成了什么
第一次运行会从 ModelScope 下载约 4.3GB（几分钟到几十分钟，看网速）。
VLM 的输入构造比纯文本多一步：消息里写 `{"type": "image"}` 占位，`apply_chat_template` 先把它变成 `<|vision_start|><|image_pad|><|vision_end|>`，processor 再按这张图的 `image_grid_thw` 把 `<|image_pad|>` **展开**成 N 个（N = 网格数 / 4）。

```python long
import mm_lab as L, torch, json
m, proc = L.qwen()
img, gt = L.receipt(seed=1)
inputs, text = L.qwen_inputs(img, "What is the total amount on this receipt?")
ids = inputs["input_ids"][0].tolist()
n_pad = ids.count(m.config.image_token_id)
ss.code(text, lang="bash", title="apply_chat_template 的输出（展开前）")
ss.kv({"图片原始尺寸": img.size, "image_grid_thw（时间, 高, 宽）": inputs["image_grid_thw"][0].tolist(), "展开后的 <|image_pad|> 个数": n_pad,
       "pixel_values 形状": tuple(inputs["pixel_values"].shape), "总输入 token": len(ids), "模型权重": f"{sum(p.numel() for p in m.parameters()) / 1e9:.2f}B 参数 · {m.dtype}"}, "一次输入的构成")
ss.note("对照 `image_grid_thw` 与 `展开后的 <|image_pad|> 个数`：前者是 16px patch 网格 `(t, gh, gw)`，后者恰好等于 `t * gh * gw // 4`（2×2 合并后的视觉 token 数），其余才是文本与模板 token。")
```

> 思考：`pixel_values` 的形状是 `(patch 数, 1536)`，1536 = 3 × 2 × 16 × 16。这里的「2」是什么？一张静态图为什么也有它？

## 任务 1：看图描述，顺便测速度
推理分两段，瓶颈截然不同：输入一张 1080p 截图（约 2040 个视觉 token）让模型答 50 个字时，**预填充（Prefill）**要把这 2040 个 token 一次性并行做大规模矩阵乘，吃满 GPU 算力（**计算受限**），直接决定首字延迟；而**解码（Decode）**每次只吐 1 个字、计算量极小，却要把 4.3 GB 权重和 KV cache 完整从显存搬一遍，瓶颈变成了搬运速度（**显存带宽受限**）。视觉 token 越多，预填充越慢，首字延迟越高。

```python
name, photo = L.eval_images()[0]
r = L.ask(photo, "Describe this image in two sentences.", max_new_tokens=80)
ss.kv({"回答": r["text"], "输入 token（其中视觉）": f"{r['in_tokens']}（{r['vis_tokens']}）", "预填充": f"{r['prefill_s']} 秒",
       "总耗时": f"{r['total_s']} 秒", "解码速度": f"{r['tok_s']} token/秒"}, f"{name} · {photo.size[0]}×{photo.size[1]}")
ss.image(photo, title=name)
ss.note("盯「输入 token（其中视觉）」和「预填充」两项：一张普通照片就占掉绝大部分输入 token，因此多模态请求的首字延迟（TTFT）几乎完全由视觉编码 + 视觉 token 预填充主导。")
```

> 思考：在同样显卡上，预填充（prefill）通常是计算受限（compute-bound），而逐字解码（decode）通常是显存带宽受限（memory-bandwidth-bound）。把图片分辨率翻倍，对这两段耗时的影响各有多大？

## 任务 2：OCR 与结构化抽取
文档、票据是 VLM 最赚钱的场景。让模型按给定 JSON 格式输出，再和标准答案逐字段比。

```python
PROMPT = ('Read this receipt and return JSON only: {"store": str, "date": "YYYY-MM-DD", '
          '"items": [{"name": str, "qty": int, "amount": float}], "total": float}')
rows = []
for s in range(3):
    img, gt = L.receipt(seed=s)
    r = L.ask(img, PROMPT, max_new_tokens=200)
    pred = L.parse_json(r["text"]) or {}
    items_ok = sum(any(p.get("name", "").lower() == g["name"].lower() and abs(float(p.get("amount", -1)) - g["amount"]) < 0.01 for p in pred.get("items", [])) for g in gt["items"])
    rows.append([s, pred.get("store") == gt["store"], pred.get("date") == gt["date"], f"{items_ok}/{len(gt['items'])}",
                 abs(float(pred.get("total", -1)) - gt["total"]) < 0.01, r["vis_tokens"], r["total_s"]])
ss.table(rows, cols=["小票", "店名对", "日期对", "商品行对", "总价对", "视觉 token", "秒"], title="Qwen3-VL-2B 结构化抽取：逐字段判分")
ss.image(img, title="第 2 张小票")
ss.note("盯「商品行对」与「总价对」两列：清晰印刷体小票上 2B 模型已能稳定输出合法 JSON 并准确抽取字段，但一旦出现模糊、手写或遮挡，仍需要业务规则复核。")
```

> 思考：生产里抽取结果要进财务系统。除了逐字段判分，你还会加哪些「自洽性」检查？（提示：商品金额之和是否等于总价。）

## 任务 3：图表问答
图表题要「读数 + 推理」两步。问三个难度递增的问题：读一个值、找最大、算总和。

```python
import re
img, vals = L.chart({"Q1": 12.5, "Q2": 18.0, "Q3": 9.5, "Q4": 21.0})
qs = [("What is the value for Q3? Answer with a number only.", vals["Q3"]),
      ("Which quarter has the highest value? Answer with the label only.", max(vals, key=vals.get)),
      ("What is the sum of all four values? Answer with a number only.", sum(vals.values()))]
rows = []
for q, ans in qs:
    t = L.ask(img, q, max_new_tokens=20)["text"]
    ok = (str(ans) in t) if isinstance(ans, str) else any(abs(float(x) - ans) < 0.05 for x in re.findall(r"-?\d+(?:\.\d+)?", t))
    rows.append([q, t, ans, "✓" if ok else "✗"])
ss.table(rows, cols=["问题", "模型回答", "标准答案", "对错"], title="图表问答（柱顶标了数值）")
ss.image(img, title="测试图表")
ss.note("盯第 3 行（求和题）的「对错」列：读单值和找最大值都能直接从图上「看」出来，但一步输出总和往往算错——暴露了小尺寸 VLM 视觉感知强、隐式心算弱的典型特征。")
```

本机实测：读单个值、找最大值都对，**求和却算错**——2B 模型的「心算」不可靠。生产里的常见做法是让 VLM 只负责读数，计算交给代码（第 11 课的 Agent 就这么分工）。

> 思考：如果柱顶**不**标数值，只能按坐标轴估读，准确率会怎样？很多图表评测集（ChartQA）的难点正在这里。

**动手改一改**：把上面第 3 个问题改成 `"First list the four values Q1..Q4, then add them step by step and give the final sum."` 并把 `max_new_tokens` 放宽到 `80` → **预期**：显式写出读数和加法步骤后，求和正确率明显提高 → **说明**：把「读图」和「计算」拆成显式步骤（或交给外部计算器）能有效绕开小模型心算短板。

## 任务 4：定位（grounding）：输出框坐标
传统目标检测（如 YOLO）要单独接一个回归头画框，而 VLM 的**视觉 Grounding** 直接把检测框坐标当成普通文本 token 一个字一个字「写」出来（例如 `[100, 200, 500, 800]`）。为了让同一套数字适配任意分辨率，**Qwen3-VL 约定输出 0–1000 的归一化相对坐标**——比如在 $800\times 600$ 的图里，`x=500, y=500` 永远代表正中心 `(400, 300)`（而 Qwen2.5-VL 用的是 resize 后图片上的绝对像素，换模型时搞错这一点框就会整体偏移，是线上最常见的 bug 之一）。下面换算回原图像素，和程序生成时记下的真实框算 IoU，并把框画回图上。

```python
img, objs = L.scene(seed=3, n=4)
r = L.ask(img, 'Detect every shape. For each one give its color and type (circle, square or triangle). '
               'Output JSON only: [{"bbox_2d": [x1, y1, x2, y2], "label": "red circle"}]', max_new_tokens=300)
pred = [p for p in (L.parse_json(r["text"]) or []) if len(p.get("bbox_2d", [])) == 4]
rows, boxes = [], [L.to_pixels(p["bbox_2d"], img) for p in pred]
for o in objs:
    j = max(range(len(boxes)), key=lambda k: L.iou(o["box"], boxes[k])) if boxes else None
    pb, lab = (boxes[j], pred[j].get("label", "")) if j is not None else (None, "")
    rows.append([f"{o['color']} {o['shape']}", lab, o["box"], tuple(round(v) for v in pb) if pb else "没找到", f"{L.iou(o['box'], pb):.2f}" if pb else "0",
                 "✓" if o["color"] in lab.lower() and o["shape"] in lab.lower() else "✗"])
ss.table(rows, cols=["真实物体", "预测标签", "真实框（像素）", "最匹配的预测框（换算后）", "IoU", "标签对"],
         title=f"定位：{len(pred)} 个预测框 · 平均 IoU {sum(float(x[4]) for x in rows) / len(rows):.2f}")
ss.image([img, img], title="框画回原图", caption=["真实框（程序生成时记下）", "模型预测（0–1000 换算回像素）"],
         boxes=[[(*o["box"], f"{o['color']} {o['shape']}") for o in objs], [(*b, p.get("label", "")) for b, p in zip(boxes, pred)]])
ss.note("对照左右两张图的彩色框与「IoU / 标签对」两列：相比第 2 课在属性绑定上接近随机的双塔模型，Qwen3-VL 既把每个颜色-形状绑对了，IoU 也普遍在 0.8+——因为保留了空间 patch 序列并在 LLM 里做了细粒度跨模态交互。")
```

> 思考：如果把上面的 `to_pixels` 换成「直接当像素用」，在这张 448×448 的图上框会偏到哪里？在一张 1920×1080 的图上呢？

## 在真实照片上定位
合成图太干净。换一张真实照片，让它框出主体。

```python
name, photo = L.eval_images()[0]
r = L.ask(photo, 'Locate the dog and every balloon. Output JSON only: [{"bbox_2d": [x1, y1, x2, y2], "label": str}]', max_new_tokens=300)
pred = L.parse_json(r["text"]) or []
ss.table([[p.get("label"), p.get("bbox_2d")] for p in pred], cols=["标签", "bbox_2d（0–1000）"], title=f"{name}：{len(pred)} 个框")
ss.image(photo, title=f"{name}：预测框", boxes=[(*L.to_pixels(p["bbox_2d"], photo), p.get("label", "")) for p in pred if len(p.get("bbox_2d", [])) == 4])
ss.note("看原图上叠加的检测框：自然照片里主体（狗）和显著目标通常框得较准，但相互遮挡或边缘残缺的小气球容易出现漏检或框偏大——生产定位任务常配合置信度过滤或二次裁剪。")
```

> 思考：定位能力是怎么训出来的？（提示：训练数据里把框坐标写成普通文本 token，比如 `[120, 340, 560, 900]`，模型就是在「生成数字」。这也意味着它会像编文字一样编坐标。）

## 对照与防坑
- **小实验 vs 工业实战**：本课用 2B 模型在单机验证了描述、OCR、图表和定位四类能力；工业落地通常按难度路由——简单 OCR/分类用 2B–7B，复杂多栏表格、密集图表或跨图推理才路由到 32B/72B 或云端旗舰模型。
- **常见坑 1（坐标约定错位）**：Qwen2.5-VL 用 resize 后的绝对像素坐标，Qwen3-VL 用 `0–1000` 归一化相对坐标，InternVL / GroundingDINO 又各有约定——升级或切换模型时若不核对坐标规范，画出来的框会整体偏移。
- **常见坑 2（让 VLM 硬算账）**：直接让小 VLM 对票据或图表做加总、算增长率极易出错；可靠做法是「VLM 抽结构化 JSON + 代码做校验和计算」。

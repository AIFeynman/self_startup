# 1 图像怎么变成 token：patch、位置编码、动态分辨率与显存账
<!-- minutes: 20 -->
<!-- know: ViT patch, patch embedding, 位置编码, 动态分辨率, 2x2 token merge, 视觉 token 预算, KV cache 显存 -->

LLM 只认 token。VLM 的第一件事是把一张图切成小方块（patch），每块变成一个向量——图像就成了「一串 token」。
这一课用两个真实的视觉编码器拆这件事：minimind-v 的 **SigLIP2-B/32**（固定 256×256，永远 64 个 token）和 **Qwen3-VL** 的处理器（按原图分辨率动态决定 token 数）。最后算一笔账：一张 4K 截图、一段视频到底占多少 token 和显存。

## 切 patch：一张图 = 8×8 个小方块
语言模型读文章时，会先把句子切成「词（token）」再逐个送进 Transformer。图片如果按单个像素送进去，一张 $224\times 224$ 的小图就有 50,176 个像素，自注意力根本算不动；所以 ViT 像切词一样把整张图切成规整的小方块（patch）——比如把 $224\times 224$ 的图按 $14\times 14$ 切块，就能得到 $16\times 16 = 256$ 个「视觉词」。

SigLIP2-B/32 走的是同一套路：把图缩放到 256×256，按 32×32 像素切块：256/32 = 8，一共 8×8 = **64 个 patch**。每个 patch 有 32×32×3 = 3072 个像素值，被一个线性层映射成 768 维向量，这就是 patch embedding。
代码里它写成 `Conv2d(3, 768, kernel_size=32, stride=32)`——步长等于卷积核大小时，卷积就是「对每个不重叠的块做同一个线性变换」。下面在真实权重上验证这一点。

```python
import mm_lab as L, torch
from transformers import SiglipVisionModel, SiglipImageProcessor
L.vision_encoder()
ve = SiglipVisionModel.from_pretrained(L.VE_DIR).eval()
proc = SiglipImageProcessor.from_pretrained(L.VE_DIR)
name, img = L.eval_images()[0]
ss.image(L.patch_grid(img.resize((256, 256)), 32), title=f"{name}：缩放到 256×256，网格线是 32 像素的 patch 边界")
px = proc(images=img, return_tensors="pt").pixel_values
conv = ve.vision_model.embeddings.patch_embedding
patches = px.unfold(2, 32, 32).unfold(3, 32, 32).permute(0, 2, 3, 1, 4, 5).reshape(1, 64, 3 * 32 * 32)
by_linear = patches @ conv.weight.reshape(768, -1).T + conv.bias
by_conv = conv(px).flatten(2).transpose(1, 2)
ss.kv({"输入": tuple(px.shape), "卷积核": tuple(conv.weight.shape), "切块后": tuple(patches.shape), "patch embedding 输出": tuple(by_conv.shape),
       "卷积 vs 「切块 + 矩阵乘」最大差": f"{(by_conv - by_linear).abs().max().item():.2e}"}, "patch embedding = 对每个块做同一个线性层")
ss.note("盯最后一行「最大差」：数值在 1e-6 量级（仅浮点舍入误差），证明 stride=kernel_size 的 Conv2d 和「先 unfold 切块再过线性层」数学上完全等价。")
```

> 思考：patch 从 32 改成 16，token 数变成多少？ViT 里自注意力的计算量又变成原来的几倍？

## 位置编码：模型怎么知道 patch 在哪
把一张人脸照片剪成 64 块拼图撒进袋子里，如果不标明哪块在「第 2 行第 3 列」、哪块在「第 5 行第 4 列」，单看碎片根本分不清眼睛和嘴巴的上下关系。切块后 64 个向量对自注意力来说就是一个无序「集合」，打乱顺序算出的结果完全一样，所以必须给每个 patch 加上**二维位置编码**（像棋盘坐标一样标清行和列）。SigLIP 用的是**可学习的绝对位置编码**：64 个位置各有一个 768 维向量，训练时和其他参数一起学。
它学到了什么？取中心某个位置，算它和其余 63 个位置编码的余弦相似度，再排回 8×8：如果模型学会了「二维空间」，相似度应该随距离衰减。

```python
pos = ve.vision_model.embeddings.position_embedding.weight.detach()
pos = torch.nn.functional.normalize(pos, dim=-1)
c = 3 * 8 + 4
sim = (pos @ pos[c]).reshape(8, 8)
ss.heat(sim, [f"行{i}" for i in range(8)], [f"列{j}" for j in range(8)], title=f"第 {c} 号位置（第 3 行第 4 列）和其他位置编码的余弦相似度")
ss.note("盯热力图的高亮区域：不仅第 3 行第 4 列本身是 1.0，整条第 3 行和第 4 列都明显更亮，形成「十字」结构——说明绝对位置编码在训练中自发学出了可分解的行/列二维坐标。")
```

固定 64 个位置有个硬伤：换分辨率就要插值位置表。所以 Qwen2-VL 以后的模型改用 **2D RoPE**（视觉塔里按行、列两个坐标旋转），进 LLM 后再用 **M-RoPE**（时间、高、宽三路位置）。好处是任意宽高比、任意分辨率都不用插值。

| 方案 | 代表 | 换分辨率 | 视频 |
|-|-|-|-|
| 可学习绝对位置 | CLIP、SigLIP、minimind-v | 要插值位置表，效果下降 | 不支持 |
| 2D RoPE（视觉塔） | Qwen2/2.5/3-VL 的 ViT | 天然支持 | 帧间另编码 |
| M-RoPE / 交错 MRoPE（LLM） | Qwen2-VL 起；Qwen3-VL 用交错排布 | 天然支持 | 时间维单独一路 |

> 思考：实测的热力图是一个「十字」：和第 3 行、第 4 列上的位置最像，斜对角反而不像。这说明模型把二维位置大致拆成了「行坐标 + 列坐标」两部分来记。这和 2D RoPE「行、列各转一半维度」的设计有什么相通之处？

## 动态分辨率：Qwen3-VL 按原图大小给 token
固定 256×256 对自然照片够用，但文档、截图、图表全是小字。想象一张 $600\times 1800$ 的细长超市发票或手机长截图：如果硬挤进 $256\times 256$ 的正方形框里，高度被压扁 7 倍、字形又被拉变形，原本 14 像素高的小数字直接缩成不到 2 像素的一团马赛克，人眼都认不出。**动态分辨率**和 `smart_resize` 的思路就是「不强行捏成正方形，而是保住原图宽高比」，只按显存预算把边长微调到 32 的倍数。Qwen3-VL 的处理器具体做三件事：
1. `smart_resize`：保持宽高比，把宽、高各取整到 32 的倍数（patch 16 × 合并 2），总像素夹在 `[min_pixels, max_pixels]` 之间；
2. 按 16×16 切 patch（视频还在时间上 2 帧合一）；
3. 视觉塔输出后，相邻 **2×2 个 patch 合并成 1 个 token** 再交给 LLM。所以 LLM 看到的 token 数 = (高/32) × (宽/32)。

下面把不同尺寸的图真的送进 Qwen3-VL 的处理器（只下了处理器的配置文件，几 MB），看 `image_grid_thw` 和最终插入的 `<|image_pad|>` 数量。先看几个核心参数的含义：

| 参数 | 含义 | Qwen3-VL 默认值 | 调大 / 调小会怎样 |
|-|-|-|-|
| `patch_size` | 单个视觉 patch 的边长（像素） | 16 | 调小则细节更清但 ViT 计算量按四次方暴涨；调大省算力但小字变糊 |
| `merge_size` | 空间合并倍率（相邻 `m×m` 个 patch 合为 1 token） | 2（即 2×2 合 1） | 调大能按 $m^2$ 倍省 LLM token，但细粒度定位和 OCR 精度下降 |
| `min_pixels` | resize 后的最小总像素下限 | 65,536（256×256） | 防止极小图被缩没；调太大会给缩略图浪费多余 token |
| `max_pixels` | resize 后的最大总像素上限 | 16,777,216（约 16.8MP） | 生产最常调的旋钮：调小直接降延迟和显存，调大保 4K 小字清晰度 |
| `temporal_patch_size` | 视频时间维合并帧数 | 2（每 2 帧合 1 块） | 调大省视频 token，但会丢失高速运动的帧间细节 |

```python
from PIL import Image
qp = L.qwen_processor()
rows = []
for w, h, what in [(224, 224, "缩略图"), (640, 480, "手机照片缩小"), (1024, 768, "普通照片"), (1080, 1920, "手机竖屏截图"), (1920, 1080, "1080p 截图"), (3840, 2160, "4K 截图")]:
    x = qp.image_processor(images=[Image.new("RGB", (w, h))], return_tensors="pt")
    t, gh, gw = x["image_grid_thw"][0].tolist()
    rows.append([what, f"{w}×{h}", f"{gw * 16}×{gh * 16}", f"{gh}×{gw}={gh * gw}", gh * gw // 4])
ss.table(rows, cols=["场景", "原图", "resize 后", "16px patch 网格", "LLM 看到的视觉 token"], title="Qwen3-VL 处理器的真实输出（默认 max_pixels）")
ss.kv({"min_pixels": qp.image_processor.size["shortest_edge"], "max_pixels": qp.image_processor.size["longest_edge"], "patch_size": qp.image_processor.patch_size,
       "merge_size": qp.image_processor.merge_size, "temporal_patch_size": qp.image_processor.temporal_patch_size}, "处理器参数（preprocessor_config.json）")
ss.note("盯最后一列：同一张 1080p 截图占 2040 个 token，而 4K 截图暴涨到 8160 个（相当于一篇 5000 字长文）。另外注意 224×224 的缩略图被放大到了 256×256，这就是 `min_pixels` 在起作用。")
```

> 思考：224×224 的小图实际被**放大**到了 256×256。为什么要设 `min_pixels` 下限？

## 拖一拖：分辨率 vs token 数
三种方案对比：minimind-v（固定 256、P32）、LLaVA-1.5（固定 336、P14 → 576 个）、Qwen3-VL（动态，2×2 合并）。横轴是正方形图的边长，滑块是 Qwen3-VL 的 `max_pixels` 上限——生产里最常调的一个旋钮。曲线用的是 transformers 里真实的 `smart_resize`。

```python
from transformers.models.qwen2_vl.image_processing_qwen2_vl import smart_resize
sides = list(range(128, 4097, 128))
def tokens_vs_side(cap_mp):
    cap = int(cap_mp * 1e6)
    q = [(s, smart_resize(s, s, factor=32, min_pixels=65536, max_pixels=cap)[0] ** 2 // 1024) for s in sides]
    return ({"Qwen3-VL 动态分辨率": q, "LLaVA-1.5 固定 336/P14": [(s, 576) for s in sides], "minimind-v 固定 256/P32": [(s, 64) for s in sides]},
            f"max_pixels = {cap_mp} MP：边长 4096 的图被压到 {int(q[-1][1] ** 0.5 * 32)}² 像素，{q[-1][1]} 个视觉 token")
ss.sweep(tokens_vs_side, [0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.8], param="max_pixels（百万像素）", title="正方形图的边长 → LLM 看到的视觉 token 数",
         x="图片边长（像素）", y="视觉 token 数", start=1.0)
ss.note("把滑块从 1.0 MP 拖到 16.8 MP：固定分辨率方案永远是水平直线，而动态分辨率在触及 `max_pixels` 天花板前按边长平方上升、触顶后拉平——这个拐点就是算力与清晰度的分界线。")
```

> 思考：把 `max_pixels` 从 16.8MP 降到 1MP，对「描述一张风景照」和「读一张 4K 截图里的小字」两类任务，影响一样吗？

## 显存账：视觉 token 都要进 KV cache
视觉 token 进了 LLM 以后和文本 token 没区别，每一层都要存 K、V。每个 token 的 KV cache 字节数 = 2（K 和 V）× 层数 × KV 头数 × 头维度 × 2 字节（bf16）。直接读 Qwen3-VL-2B 的 `config.json` 算。

```python
import json
cfg = json.load(open(f"{L.QWEN_DIR}/config.json"))["text_config"]
per_tok = 2 * cfg["num_hidden_layers"] * cfg["num_key_value_heads"] * cfg.get("head_dim", cfg["hidden_size"] // cfg["num_attention_heads"]) * 2
cases = [("一张 1024×768 照片", 768), ("一张 1080p 截图", 2040), ("一张 4K 截图（默认 max_pixels）", 8160), ("10 张 1080p 截图", 20400),
         ("1 分钟视频 · 2fps · 448×448", 60 * 2 // 2 * 196), ("128 页 PDF · 每页 1280×960", 128 * 1200)]
ss.table([[k, n, f"{n * per_tok / 2**20:.0f} MB", f"{n * per_tok / 2**30:.2f} GB"] for k, n in cases], cols=["输入", "视觉 token", "KV cache", "KV cache（GB）"],
         title=f"Qwen3-VL-2B：{cfg['num_hidden_layers']} 层 × {cfg['num_key_value_heads']} 个 KV 头 × 头维度 {cfg.get('head_dim')} → 每 token {per_tok / 1024:.0f} KB")
ss.note("盯「KV cache（GB）」一列：单张 1080p 截图只占 ~220 MB，但 128 页 PDF 直接吃掉十几 GB 显存——这还只是 2B 模型的单条请求，高并发下 KV cache 才是真正瓶颈。")
```

视频那一行：Qwen3-VL 把相邻 2 帧合成一个时间块（`temporal_patch_size=2`），448×448 每块 14×14 = 196 个 token。这就是为什么第 7 课要专门讲视觉 token 压缩，第 8 课讲帧采样。

> 思考：KV cache 只是显存的一部分。视觉塔自己对 8160×4 = 32640 个 patch 做自注意力时（合并前），注意力矩阵有多大？Qwen 系列用什么办法避免它爆掉？（提示：窗口注意力 / 分块。）

**动手改一改**：把第 2 步位置编码代码里的中心点 `c = 3 * 8 + 4` 改成左上角 `c = 0` 重新跑一遍 → **预期**：热力图的「十字」会变成贴在左边缘和上边缘的「Γ」形 → **说明**：模型对每个位置都独立学出了行/列边界信息，而一旦换分辨率插值，这种精细的二维坐标结构最容易被破坏。

## 对照与防坑
- **固定分辨率 vs AnyRes 切图 vs 原生动态分辨率**：固定 256/336（minimind-v / LLaVA-1.5）便宜但看不清小字；AnyRes（LLaVA-NeXT / InternVL）把大图切成多个子块再拼缩略图，跨块边界容易割裂文字；原生动态分辨率（Qwen2/3-VL + 2D RoPE）保持原图宽高比，但必须靠 `max_pixels` 兜底。
- **常见坑**：线上直接用默认的 `max_pixels = 16.8MP` 接用户上传的 4K 原图，单图就会产生 8000+ token，prefill 延迟和 KV cache 瞬间飙升；按任务分级设 `max_pixels`（自然图 0.5–1MP，文档/OCR 1.5–3MP）是最立竿见影的优化。

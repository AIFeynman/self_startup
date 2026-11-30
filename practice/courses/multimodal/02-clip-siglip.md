# 2 CLIP 与 SigLIP：对比学习怎么让图和字说同一种语言
<!-- minutes: 25 -->
<!-- know: CLIP 对比学习, InfoNCE, sigmoid loss, SigLIP2, 零样本分类, 图文检索, Recall@k, 温度系数 -->

VLM 的视觉编码器几乎都来自对比学习：CLIP 开了头，SigLIP / SigLIP2 是今天的默认选择（minimind-v、Qwen3-VL 用的都是 SigLIP2 系）。
这一课用两个真实模型——**CLIP ViT-B/32**（OpenAI，2021）和 **SigLIP2 B/16**（Google，2025）——做零样本分类、图文检索，然后在冻结特征上从零训两个投影头，亲手比较 InfoNCE 和 sigmoid 两种损失。

## 两种损失：一行公式的差别
一个 batch 有 N 对（图，文）。两个塔各出一个归一化向量，算出 N×N 的相似度矩阵 $S_{ij} = t \cdot \cos(x_i, y_j)$，对角线是正确配对。

| | CLIP：InfoNCE（softmax） | SigLIP：sigmoid |
|-|-|-|
| 公式 | $-\frac{1}{2N}\sum_i \left[\log \frac{e^{S_{ii}}}{\sum_j e^{S_{ij}}} + \log \frac{e^{S_{ii}}}{\sum_j e^{S_{ji}}}\right]$ | $-\frac{1}{N}\sum_{i,j} \log \sigma\big(z_{ij}(S_{ij} + b)\big)$，$z_{ii}=1$，其余 $-1$ |
| 每对怎么看 | 第 i 张图在 N 段文字里**选一个**（N 选 1 分类） | 每一对**独立**判断「是不是一对」（二分类） |
| 需要全局归一化 | 要：分母要看整行整列，多卡要 all-gather | 不要：可以分块算，省显存、batch 能做到很大 |
| 输出含义 | 相对概率（和为 1） | 绝对概率（每个都是 0–1） |
| 偏置 b | 无 | 初始化 −10：负样本远多于正样本，先让模型默认「不是一对」 |

SigLIP2 在 SigLIP 的基础上又加了解码器式的 caption 损失、自蒸馏和掩码预测，多语言、定位和密集特征都更好，所以 2025 年以后的 VLM 普遍换成了它。

```python
import mm_lab as L, numpy as np, torch
clip_m, clip_p = L.clip()
sig_m, sig_p = L.siglip2()
ss.table([["CLIP ViT-B/32", f"{sum(p.numel() for p in clip_m.vision_model.parameters()) / 1e6:.0f}M", f"{sum(p.numel() for p in clip_m.text_model.parameters()) / 1e6:.0f}M",
           f"{clip_m.logit_scale.exp().item():.1f}", "—", "224 / P32 → 49 个 patch"],
          ["SigLIP2 B/16", f"{sum(p.numel() for p in sig_m.vision_model.parameters()) / 1e6:.0f}M", f"{sum(p.numel() for p in sig_m.text_model.parameters()) / 1e6:.0f}M",
           f"{sig_m.logit_scale.exp().item():.1f}", f"{sig_m.logit_bias.item():.1f}", "224 / P16 → 196 个 patch"]],
         cols=["模型", "图像塔", "文本塔", "训练出的温度 t", "偏置 b", "输入"], title="两个真实模型（参数从权重里数出来）")
```

> 思考：SigLIP2 的文本塔比图像塔还大，主要大在哪里？（提示：它用的是 Gemma 的 25 万词表，支持多语言。）

## 零样本分类：把类别名写成句子
不用任何训练数据：把每个类别写成「a photo of a {类别}」，和图片算相似度，最像的就是答案。先用仓库自带的 6 张照片。

```python
labels = ["dog", "umbrella", "bicycle", "car", "superhero", "race car", "cat", "pizza"]
prompts = [f"a photo of a {c}" for c in labels]
imgs = L.eval_images()
rows = []
for which, m in [("clip", clip_m), ("siglip2", sig_m)]:
    iv, tv = L.embed(which, [im for _, im in imgs], prompts)
    logits = torch.tensor(iv @ tv.T) * m.logit_scale.exp().item()
    prob = logits.softmax(-1) if which == "clip" else torch.sigmoid(logits + m.logit_bias.item())
    for (name, _), p in zip(imgs, prob):
        rows.append([which, name, labels[int(p.argmax())], f"{p.max():.2f}", f"{p.sum():.2f}"])
ss.table(rows, cols=["模型", "图片", "预测", "最高概率", "8 个概率之和"], title="零样本分类：8 个候选类别")
```

> 思考：CLIP 的概率加起来恰好是 1，SigLIP2 的不是。如果把一张「既有狗又有气球」的图拿来做多标签打标，哪一个的输出更好用？

## 它们的盲区：属性绑定
对比学习只要求「整体像」，所以模型容易变成「词袋」：知道图里有红色、有蓝色、有圆、有方块，却不一定知道是**红圆 + 蓝方**还是**蓝圆 + 红方**——两句话用的词完全一样，只是绑定关系不同。数数也一样：「4 个」和「5 个」只差一个词。用程序生成的几何图测一下，每张图的答案是确定的。

```python
tests = []
for s in range(40):
    img, objs = L.scene(seed=s, n=2)
    o1, o2 = objs
    if o1["color"] == o2["color"] or o1["shape"] == o2["shape"]:
        continue
    tests.append((img, f"a {o1['color']} {o1['shape']} and a {o2['color']} {o2['shape']}", f"a {o2['color']} {o1['shape']} and a {o1['color']} {o2['shape']}"))
    big, bo = L.scene(seed=50 + s, n=4)
    tests.append((big, f"{len(bo)} shapes", f"{len(bo) + 1} shapes"))
res = {}
for which in ("clip", "siglip2"):
    iv, tv = L.embed(which, [t[0] for t in tests], [x for t in tests for x in t[1:]])
    ok = [(iv[i] @ tv[2 * i]) > (iv[i] @ tv[2 * i + 1]) for i in range(len(tests))]
    res[which] = {"颜色绑定": np.mean(ok[0::2]), "数数": np.mean(ok[1::2])}
ss.table([[k, f"{v['颜色绑定']:.0%}", f"{v['数数']:.0%}"] for k, v in res.items()], cols=["模型", "「红圆 + 蓝方」vs「蓝圆 + 红方」选对", "「4 个」vs「5 个」选对"],
         title=f"二选一，随机猜 = 50%（{len(tests) // 2} 组合成图）")
ss.image([tests[0][0], tests[1][0]], title="例图", caption=[f"正确 = {t[1]}，干扰 = {t[2]}" for t in tests[:2]])
```

本机实测：「4 个 vs 5 个」这种粗粒度数数两个模型都还行，但**属性绑定接近随机**——同一组词换个搭配，双塔模型分不出来。

> 思考：如果双塔模型在属性绑定上接近随机，那基于它的 VLM（视觉塔是同一个）为什么能答对「哪个是红色的圆」（第 6 课的定位实验里 Qwen3-VL 的标签全对）？信息是在哪一步「补」回来的？

## 图文检索：500 对真实图文，Recall@k
从 minimind-v 的对齐数据里取 500 对（只用英文描述，取第一句，因为 CLIP 的文本最长 77 个 token），图→文检索：每张图在 500 段文字里排序，正确那段排进前 k 就算命中。再用同样 500 张图配**中文**描述测一次。

```python
import re
rows_ = L.read_rows(L.fetch_parquet("pretrain_i2t.parquet", groups=(0,)))
en = [(r["image"], re.split(r"(?<=[.!?])\s", r["conversations"][1]["content"])[0]) for r in rows_ if r["conversations"][1]["content"][:1].isascii()][:500]
zh = [(r["image"], r["conversations"][1]["content"].split("。")[0]) for r in rows_ if not r["conversations"][1]["content"][:1].isascii()][:500]
table = []
for which in ("clip", "siglip2"):
    for lang, pairs in (("英文", en), ("中文", zh)):
        iv, tv = L.embed(which, [p[0] for p in pairs], [p[1] for p in pairs])
        table.append([which, lang, *L.recall_at(iv @ tv.T).values()])
ss.table(table, cols=["模型", "描述语言", "R@1", "R@5", "R@10"], title=f"图→文检索（{len(en)} 对英文 / {len(zh)} 对中文，随机猜 R@1 = 0.2%）")
```

> 思考：CLIP 在中文上几乎失效，SigLIP2 还能用。为什么一个视觉编码器的「文本塔会不会中文」会影响后面 VLM 的效果——VLM 明明不用它的文本塔？

## 亲手训：InfoNCE vs sigmoid，batch 大小的影响
把两个**从没一起训练过**的冻结模型对齐：图像侧用 minimind-v 的 SigLIP2-B/32 视觉塔（64 个 patch 特征取平均），文本侧用 CLIP 的文本塔。在它们上面各接一个从零初始化的线性投影头，只训这两个头——这就是对比学习的最小版本（也是 LiT「锁住一侧」的思路）。
2000 对训练、500 对验证，每种设置训 300 步。拖滑块切换 batch 大小，看两种损失的验证集 R@1。

```python
from transformers import SiglipVisionModel, SiglipImageProcessor
ve = SiglipVisionModel.from_pretrained(L.VE_DIR).to(ss.device()).eval()
ve_proc = SiglipImageProcessor.from_pretrained(L.VE_DIR)
pairs = en[:500] + [(r["image"], re.split(r"(?<=[.!?])\s", r["conversations"][1]["content"])[0]) for r in rows_ if r["conversations"][1]["content"][:1].isascii()][500:2500]
with torch.no_grad():
    img_f = torch.cat([ve(**ve_proc(images=[p[0] for p in pairs[i:i + 64]], return_tensors="pt").to(ss.device())).last_hidden_state.mean(1).cpu() for i in range(0, len(pairs), 64)]).numpy()
_, txt_f = L.embed("clip", [], [p[1] for p in pairs])
val, tr = (img_f[:500], txt_f[:500]), (img_f[500:], txt_f[500:])
runs = {(loss, b): L.contrastive_run(*tr, loss=loss, batch=b, steps=300, val=val) for loss in ("infonce", "sigmoid") for b in (16, 64, 256, 1024)}
ss.sweep(lambda b: ({"InfoNCE（CLIP）": runs[("infonce", b)]["r1"], "sigmoid（SigLIP）": runs[("sigmoid", b)]["r1"]},
                    f"batch={b}：InfoNCE 最终 R@1 = {runs[('infonce', b)]['r1'][-1][1]:.3f}，sigmoid = {runs[('sigmoid', b)]['r1'][-1][1]:.3f}；"
                    f"学到的温度 t = {runs[('infonce', b)]['t']} / {runs[('sigmoid', b)]['t']}，sigmoid 偏置 b = {runs[('sigmoid', b)]['b']}"),
         [16, 64, 256, 1024], param="batch 大小", title="冻结特征 + 两个线性头：验证集图→文 R@1（500 选 1）", x="训练步", y="R@1", start=256)
```

> 思考：SigLIP 论文的结论是「batch 小时 sigmoid 明显更好，batch 很大（3 万以上）时两者接近」。你的实验在 16～1024 的范围里是这样吗？为什么 batch 越大对比学习越好？（提示：每步见到的负样本数。）

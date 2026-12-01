# 2 CLIP 与 SigLIP：对比学习怎么让图和字说同一种语言
<!-- minutes: 25 -->
<!-- know: CLIP 对比学习, InfoNCE, sigmoid loss, SigLIP2, 零样本分类, 图文检索, Recall@k, 温度系数 -->

VLM 的视觉编码器几乎都来自对比学习：CLIP 开了头，SigLIP / SigLIP2 是今天的默认选择（minimind-v、Qwen3-VL 用的都是 SigLIP2 系）。
这一课用两个真实模型——**CLIP ViT-B/32**（OpenAI，2021）和 **SigLIP2 B/16**（Google，2025）——做零样本分类、图文检索，然后在冻结特征上从零训两个投影头，亲手比较 InfoNCE 和 sigmoid 两种损失。

## 两种损失：一行公式的差别
怎么教模型「猫的照片」和「一只猫」说的是同一回事？**对比学习**的核心动作非常朴素：把配对的图文向量往一块拉近，把不配对的往远处推开。

举个极简数字例子：假设一个 batch 里有 4 对图文（猫、狗、车、树），两两算相似度就得到一张 **$4\times 4$ 得分矩阵**——对角线 4 个格子是正确配对（比如余弦相似度 0.35），其余 12 个格子都是错配（比如 0.20）。
- **InfoNCE（CLIP）** 把它当成「4 选 1 单选题」：对猫图这一行做 softmax，强迫它在整批文字里只挑出猫字。为了凑够足够多的难负样本把分母撑大，它非常吃大 batch（常需 32k 跨卡同步）。
- **Sigmoid Loss（SigLIP）** 把它拆成「16 道独立判断题」：逐格单独判断「猫图配猫字→是」「猫图配狗字→否」，每对独立算二分类损失，不用凑齐整行做全局 softmax，因此小 batch 或分块计算也能稳训。
- **温度参数 $\tau$**（代码里常写成放大倍数 $t = 1/\tau$）：原始余弦相似度常挤在 0.20 和 0.35 之间，差值太小拉不开梯度；除以很小的 $\tau$（比如 $\tau = 0.02$，即乘以 $t = 50$），0.35 和 0.20 就被放大成 17.5 和 10.0，模型才能下重手把混淆的负样本推远。

把这套直觉写成正式公式：一个 batch 有 N 对（图，文），两个塔各出一个归一化向量，算出 N×N 的相似度矩阵 $S_{ij} = t \cdot \cos(x_i, y_j)$，对角线是正确配对。

| | CLIP：InfoNCE（softmax） | SigLIP：sigmoid |
|-|-|-|
| 公式 | $-\frac{1}{2N}\sum_i \left[\log \frac{e^{S_{ii}}}{\sum_j e^{S_{ij}}} + \log \frac{e^{S_{ii}}}{\sum_j e^{S_{ji}}}\right]$ | $-\frac{1}{N}\sum_{i,j} \log \sigma\big(z_{ij}(S_{ij} + b)\big)$，$z_{ii}=1$，其余 $-1$ |
| 每对怎么看 | 第 i 张图在 N 段文字里**选一个**（N 选 1 分类） | 每一对**独立**判断「是不是一对」（二分类） |
| 需要全局归一化 | 要：分母要看整行整列，多卡要 all-gather | 不要：可以分块算，省显存、batch 能做到很大 |
| 输出含义 | 相对概率（和为 1） | 绝对概率（每个都是 0–1） |
| 偏置 b | 无 | 初始化 −10：负样本远多于正样本，先让模型默认「不是一对」 |

SigLIP2 在 SigLIP 的基础上又加了解码器式的 caption 损失、自蒸馏和掩码预测，多语言、定位和密集特征都更好，所以 2025 年以后的 VLM 普遍换成了它。对比学习里有三个关键旋钮：

| 参数 | 含义 | 典型默认值 | 调大 / 调小会怎样 |
|-|-|-|-|
| 温度尺度 $t = 1/\tau$（`logit_scale.exp()`） | 放大余弦相似度的缩放系数 | 初始化约 14，训练后常涨到 50–100（CLIP 上限 100） | 调大让分布更尖锐、拉大难负样本惩罚，过大易梯度震荡；调小则区分度不足 |
| 偏置 $b$（`logit_bias`，仅 SigLIP） | sigmoid 里的全局阈值偏移 | 初始化 −10 | 平衡正负样本极度不均（1 正配 $N-1$ 负）；不设负偏置时初期梯度会被负样本淹没 |
| batch 大小 $N$ | 每步参与对比的图文对数量 | CLIP 常用 32k；SigLIP 可扩到 32k–1M | 调大增加同批难负样本数、提升检索 R@1，但 InfoNCE 显存和跨卡通信开销随之增加 |

```python
import mm_lab as L, numpy as np, torch
clip_m, clip_p = L.clip()
sig_m, sig_p = L.siglip2()
ss.table([["CLIP ViT-B/32", f"{sum(p.numel() for p in clip_m.vision_model.parameters()) / 1e6:.0f}M", f"{sum(p.numel() for p in clip_m.text_model.parameters()) / 1e6:.0f}M",
           f"{clip_m.logit_scale.exp().item():.1f}", "—", "224 / P32 → 49 个 patch"],
          ["SigLIP2 B/16", f"{sum(p.numel() for p in sig_m.vision_model.parameters()) / 1e6:.0f}M", f"{sum(p.numel() for p in sig_m.text_model.parameters()) / 1e6:.0f}M",
           f"{sig_m.logit_scale.exp().item():.1f}", f"{sig_m.logit_bias.item():.1f}", "224 / P16 → 196 个 patch"]],
         cols=["模型", "图像塔", "文本塔", "训练出的温度 t", "偏置 b", "输入"], title="两个真实模型（参数从权重里数出来）")
ss.note("盯「训练出的温度 t」与「输入」两列：CLIP 把 t 顶到了上限 100，用来把余弦差（通常仅 0.05–0.15）放大成尖锐的 softmax 概率；SigLIP2 的 patch 数是 CLIP 的 4 倍（196 vs 49），保留了更细的空间特征。")
# 拖一拖：温度 t = 1/τ 如何影响 InfoNCE 损失（设正样本 cos=0.35，63 个负样本 cos 均在 0.20）
xs = np.linspace(0.0, 0.5, 41)
def loss_vs_temp(t):
    neg_logsum = np.log(63) + t * 0.20
    infonce = [(float(c), float(np.logaddexp(t * c, neg_logsum) - t * c)) for c in xs]
    prob = [(float(c), float(1.0 / (1.0 + 63.0 * np.exp(t * (0.20 - c))))) for c in xs]
    return ({"InfoNCE 损失": infonce, "正样本 softmax 概率": prob},
            f"t = {t}（τ = {1/t:.3f}）：正样本 cos=0.35（负样本 0.20）时，InfoNCE 损失 = {np.logaddexp(t*0.35, neg_logsum)-t*0.35:.2f}，正样本概率 = {1/(1+63*np.exp(t*(0.20-0.35))):.2%}")
ss.sweep(loss_vs_temp, [1, 5, 10, 20, 50, 100], param="温度尺度 t = 1/τ", title="温度 t 对 InfoNCE 损失与正样本概率的影响（64 选 1，负样本 cos=0.20）",
         x="正样本余弦相似度 cos", y="数值", start=20)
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
ss.note("盯「8 个概率之和」一列：CLIP 因为做了 softmax 永远等于 1.00（强迫 8 选 1），而 SigLIP2 每个类别独立过 sigmoid，概率之和可小于 1 也可大于 1——这让它天然适配多标签和「都不匹配」的拒答场景。")
```

> 思考：CLIP 的概率加起来恰好是 1，SigLIP2 的不是。如果把一张「既有狗又有气球」的图拿来做多标签打标，哪一个的输出更好用？

**动手改一改**：把上面 `prompts` 从 `[f"a photo of a {c}" for c in labels]` 改成直接用中文类别 `["狗", "雨伞", "自行车", "汽车", "超级英雄", "赛车", "猫", "披萨"]` 再跑一次 → **预期**：CLIP 的预测准确率大幅掉线，而 SigLIP2 依然能猜中大部分 → **说明**：提示模板和词表语言会直接决定零样本检索的上限。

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
ss.note("盯「颜色绑定」一列：两个双塔模型都在 50% 上下徘徊（接近盲猜）。根源在于双塔只在最后把整张图和整句话各压成一个全局向量点积，丢掉了「哪个颜色属于哪个物体」的局部绑定关系。")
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
ss.note("对比「英文」与「中文」两行：CLIP 在中文上 R@1 几乎归零，而 SigLIP2 在中英文上都保持高召回——这得益于多语言词表与多语言图文预训练数据。")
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
ss.note("把滑块从 16 拖到 1024：两条曲线的最终 R@1 都随 batch 增大明显抬升，因为每步能见到的负样本更多；同时注意小 batch 下两种损失的收敛速度和学到的温度/偏置差异。")
```

> 思考：SigLIP 论文的结论是「batch 小时 sigmoid 明显更好，batch 很大（3 万以上）时两者接近」。你的实验在 16～1024 的范围里是这样吗？为什么 batch 越大对比学习越好？（提示：每步见到的负样本数。）

## 对照与防坑
- **小实验 vs 工业实战**：本课用 2000 对图文和冻结特征在几秒内复现了 InfoNCE vs sigmoid 的趋势；工业界训练 CLIP/SigLIP2 需要十亿级图文对和 32k+ 超大 batch，并加入去重、难负样本挖掘以及 caption/自蒸馏联合损失。
- **常见坑 1**：直接拿 CLIP 做中文搜索或细粒度属性匹配（如「红衣人拿蓝包」），结果会很差——中文场景优先选 SigLIP2 / Chinese-CLIP，属性绑定和复杂条件则要交给 VLM 重排或生成式回答。
- **常见坑 2**：自训对比学习时忘了给 `logit_scale` 设上限（如 `clamp(max=ln(100))`）或忘了给 SigLIP 设负偏置初值，容易导致梯度爆炸或训练初期停滞。

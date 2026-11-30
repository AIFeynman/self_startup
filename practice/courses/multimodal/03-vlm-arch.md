# 3 VLM 架构拆解：视觉编码器 + 投影层 + 占位 token 拼接
<!-- minutes: 20 -->
<!-- know: 视觉投影层 projector, 图像占位 token, LLaVA 架构, 模态拼接, 遮挡敏感度 -->

minimind-v 的作者说「核心算法改动不到 50 行」。这一课就把这 50 行逐段读完，然后真的前向一遍，记下每一步的张量形状，最后看看模型在描述图片时到底「看」了哪些区域。

## 读源码：投影层就是一个两层 MLP
`model/model_vlm.py` 只有三个类：`VLMConfig`（加了图像占位符和视觉 token 数两个字段）、`MMVisionProjector`、`MiniMindVLM`（继承语言模型 `MiniMindForCausalLM`）。
投影层是 LLaVA-1.5 的方案：`LayerNorm → Linear → GELU → Linear`，把 SigLIP 的 768 维 patch 特征映射到 LLM 的隐藏维度（这里恰好也是 768）。

```python
import mm_lab as L, torch, numpy as np
from model.model_vlm import MiniMindVLM, MMVisionProjector, VLMConfig
L.src(VLMConfig, title="model/model_vlm.py · VLMConfig")
L.src(MMVisionProjector, title="model/model_vlm.py · MMVisionProjector（LLaVA-1.5 式 2 层 MLP）")
```

各家投影层对比：

| 模型 | 投影层 | 视觉 token 数 | 说明 |
|-|-|-|-|
| LLaVA-1 | 1 个 Linear | 256 | 最简单的「翻译」 |
| LLaVA-1.5 / minimind-v | 2 层 MLP | 576 / 64 | 非线性让对齐更好，几乎成为默认 |
| BLIP-2 / Qwen-VL（第一代） | Q-Former / 交叉注意力重采样 | 固定 32 / 256 | 用可学习 query 把任意多 patch 压成固定数量 |
| Qwen2-VL ～ Qwen3-VL | 2×2 patch 合并 + MLP（merger） | 随分辨率变 | 先在空间上 4 合 1 再投影；Qwen3-VL 还把视觉塔中间层特征也注入 LLM 前几层（DeepStack） |

> 思考：Q-Former 能把 token 数压到固定 32 个，为什么后来的主流模型反而回到了「MLP + 很多 token」？

## 读源码：图像特征怎么塞进文本序列
VLM 的输入仍是一段文本，`<image>` 被替换成 64 个 `<|image_pad|>`。前向时先正常查词嵌入，然后 `count_vision_proj` 找到连续的占位 token，把那一段的嵌入**整段替换**成投影后的视觉特征。之后的 8 层 Transformer 完全不知道哪些 token 来自图像。

```python
L.src(MiniMindVLM.count_vision_proj, title="model/model_vlm.py · count_vision_proj：用视觉特征替换占位符的嵌入")
L.file_src("model/model_vlm.py", "hidden_states = self.model.dropout(self.model.embed_tokens(input_ids))", n=16,
           title="model/model_vlm.py · forward 里的视觉分支", mark_words=("vision_proj", "count_vision_proj"))
```

> 思考：`count_vision_proj` 用 Python 的 while 循环逐个 token 找占位符，还加了 `@torch.compiler.disable`。为什么这里不好写成向量化的 `torch.where`？（提示：一条样本里可能有多张图。）

## 真的前向一遍：每一步的形状
加载官方 SFT 权重，用钩子（forward hook）记下视觉编码器、投影层、词嵌入、每层 Transformer、lm_head 的输出形状，并验证占位符位置的隐藏状态确实被换成了投影层的输出。

```python
from model.model_vlm import MiniMindVLM
v = L.load_v("sft_vlm")
name, img = L.eval_images()[0]
ids, _ = L.v_prompt_ids(v)
dev = next(v.parameters()).device
pv = {k: t.to(dev) for k, t in MiniMindVLM.image2tensor(img, v.processor).items()}
rec = {}
def keep(n):
    def hook(mod, inp, o):
        rec.setdefault(n, o[0] if isinstance(o, tuple) else getattr(o, "last_hidden_state", o))
    return hook
hooks = [m.register_forward_hook(keep(n)) for n, m in [("视觉编码器 SigLIP2", v.vision_encoder), ("投影层 vision_proj", v.vision_proj), ("词嵌入 embed_tokens", v.model.embed_tokens),
                      ("第 1 层 Transformer", v.model.layers[0]), ("第 8 层 Transformer", v.model.layers[-1]), ("lm_head", v.lm_head)]]
try:
    with torch.no_grad():
        out = v(ids.to(dev), pixel_values=pv)
finally:
    for h in hooks: h.remove()
ss.table([["pixel_values", tuple(pv["pixel_values"].shape), "SigLIP 预处理：缩放到 256×256、归一化到 [-1, 1]"]] +
         [[k, tuple(t.shape), ""] for k, t in rec.items()], cols=["阶段", "形状", "说明"], title=f"一次前向：{ids.shape[1]} 个 token，其中 64 个是图像")
pos = (ids[0] == v.config.image_ids[0]).nonzero().flatten()
ss.kv({"占位符位置": f"第 {pos[0].item()}–{pos[-1].item()} 个 token", "词表大小": out.logits.shape[-1],
       "拼接后占位符那一段 == 投影层输出？": "是，逐元素相等" if torch.allclose(rec["投影层 vision_proj"][0], v.count_vision_proj(ids.to(dev), rec["词嵌入 embed_tokens"], rec["投影层 vision_proj"], ids.shape[1])[0, pos]) else "否"}, "拼接检查")
```

> 思考：视觉编码器在 `get_image_embeddings` 里被包在 `torch.no_grad()` 中。这对训练意味着什么？如果想微调视觉塔，要改哪几行？

## 看它说话：官方 SFT 模型描述 6 张测试图
仓库自带 6 张测试图（`dataset/eval_images/`）。用和 `eval_vlm.py` 完全一样的流程描述它们（贪心解码，便于复现）。

```python
rows = []
for name, im in L.eval_images():
    rows.append([name, L.v_chat(v, im, max_new_tokens=60)])
ss.table(rows, cols=["图片", "minimind-v（65M）的描述"], title="官方 sft_vlm_768.pth · 贪心解码")
ss.image([im for _, im in L.eval_images()], title="评测图", caption=[n for n, _ in L.eval_images()])
```

> 思考：65M 的模型能说出主体和颜色，但常常编造细节。你觉得错误主要来自视觉编码器（看不清）、投影层（翻译错）、还是 LLM（太小、爱编）？下一格给一个线索。

## 模型在看哪里：遮挡敏感度
不改模型、不需要注意力权重，也能看出哪些视觉 token 对回答重要：每次把 64 个视觉 token 中的一个换成平均值，看模型对**它自己那段描述**的 loss 涨了多少。涨得越多，说明这个位置的信息越被用到。

```python
name, im = L.eval_images()[3]
cap = L.v_chat(v, im, max_new_tokens=40)
sens, base = L.v_occlusion(v, im, cap)
ss.heat(sens * 1000, [f"行{i}" for i in range(8)], [f"列{j}" for j in range(8)], title=f"遮挡每个视觉 token 后 loss 的上升（×1000）· {name}")
norm = MiniMindVLM.get_image_embeddings({k: t.to(dev) for k, t in MiniMindVLM.image2tensor(im, v.processor).items()}, v.vision_encoder)[0].norm(dim=-1).reshape(8, 8)
ss.heat(norm, [f"行{i}" for i in range(8)], [f"列{j}" for j in range(8)], title="同一张图：SigLIP 输出的 64 个 patch 特征的 L2 范数")
nf = norm.flatten().cpu().numpy(); k = int(sens.argmax()); dev_rank = int((np.abs(nf - np.median(nf)) > abs(nf[k] - np.median(nf))).sum()) + 1
ss.kv({"模型的描述": cap, "原始 loss": f"{base:.3f}", "最敏感的位置": f"第 {k // 8} 行第 {k % 8} 列（loss 上升 {sens.max():.4f}）",
       "该位置的特征范数": f"{nf[k]:.1f}（64 个的中位数 {np.median(nf):.1f}，偏离程度排第 {dev_rank}）"}, "遮挡实验")
```

实测的敏感度并不铺在车身上，而是集中在少数几个位置，而且最敏感的那个 token 特征范数明显异常（和其余 patch 差得很远）。这是 ViT 的一个已知现象：训练久了，模型会把全局信息「寄存」在少数几个背景 patch 里，它们的特征统计量和普通 patch 不一样；论文《Vision Transformers Need Registers》专门为此加了几个「寄存器 token」。对 VLM 来说，这意味着**删掉或压缩视觉 token 时，不能只按「是不是背景」来删**——第 7 课做 token 压缩时会再遇到它。

> 思考：如果敏感区域和图里的主体（车）对得上，说明什么？实测结果集中在少数背景位置，又说明模型是怎么「读图」的？这个方法和看注意力权重相比，各有什么优缺点？

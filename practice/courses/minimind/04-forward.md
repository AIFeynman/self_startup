# 4 一次前向：模型怎么「猜下一个字」
<!-- minutes: 15 -->
<!-- know: 自回归, logits, softmax, 交叉熵损失, 困惑度 PPL, 注意力图, 因果掩码 -->

语言模型只做一件事：给定前面的 token，输出下一个 token 在整个词表上的概率分布。训练就是让正确答案的概率越来越大。
这一课对比**随机初始化的模型**和作者发布的**预训练模型**，看同一次前向里到底发生了什么。

## 随机模型 vs 预训练模型：猜下一个字
随机模型的权重是乱的，对 6400 个 token 几乎均匀瞎猜（每个约 0.016%）；预训练模型读过十几亿字，会把概率集中到合理的几个字上。
预训练权重第一次用会自动下载（约 138MB）。

```python
import torch, math
from model.model_minimind import MiniMindConfig, MiniMindForCausalLM
tok = ss.tokenizer()
dev = ss.device()
fresh = MiniMindForCausalLM(MiniMindConfig()).to(dev).eval()
pre = ss.load("pretrain")
ids = tok(tok.bos_token + "秦始皇是中国历史上第一位", return_tensors="pt").input_ids.to(dev)
for name, m in [("随机初始化", fresh), ("官方预训练", pre)]:
    with torch.no_grad():
        probs = m(ids).logits[0, -1].float().softmax(-1)
    top = probs.topk(10)
    ss.topk([(tok.decode([i]), p) for p, i in zip(top.values.tolist(), top.indices.tolist())], f"{name}：「秦始皇是中国历史上第一位」后面接什么")
ss.note("随机模型 Top-10 概率几乎全是 ~0.02%（1/6400 附近）；预训练模型把绝大部分概率集中到「皇帝」「统一」等合理续写上。")
```

> 思考：即使对「秦始皇是中国历史上第一位」这样确定的事实，预训练模型也不会给「皇帝」100% 概率（还会分一部分给「统一」「帝王」等）。这说明语言模型学到的是「唯一答案」还是「条件概率分布」？

## 损失（loss）是怎么算的
**交叉熵** = 正确答案概率的负对数（$-\ln p$）。猜对的概率是 1，loss 是 0；概率越小，loss 越大。
随机模型对每个 token 都是瞎猜，loss 应该 ≈ **ln(6400) ≈ 8.76**——训练开始时看到 loss ≈ 8.8，说明初始化正常。

> 举例：词表有 6400 个词，随机初始化时模型给每个词的概率都是 $p = 1/6400$，代入公式得 $-\ln(1/6400) = \ln 6400 \approx 8.76$；等模型学聪明了、把正确答案概率提到 0.5，loss 就降到 $-\ln 0.5 \approx 0.69$；如果给错词高分、给正确答案只留 0.01，loss 就会飙到 $-\ln 0.01 \approx 4.61$ 重罚它。

**困惑度 PPL = e^loss**：可以理解为「平均每一步在多少个候选里犹豫」。

```python
text = "人工智能是研究如何让计算机模拟人类智能的学科。"
ids = tok(tok.bos_token + text, return_tensors="pt").input_ids.to(dev)
rows = []
for name, m in [("随机初始化", fresh), ("官方预训练", pre)]:
    with torch.no_grad():
        loss = m(ids, labels=ids).loss.item()
    rows.append([name, f"{loss:.3f}", f"{math.exp(loss):.1f}"])
rows.append(["理论瞎猜 ln(6400)", f"{math.log(6400):.3f}", "6400"])
ss.table(rows, cols=["模型", "loss", "困惑度 PPL"], title=f"同一句话「{text}」上的交叉熵")
ss.note("盯住「随机初始化」与「理论瞎猜」两行：两者都紧贴 8.76，这是检查权重初始化和词表对齐最便宜的体检指标；预训练后 PPL 从 6400 级直接压到个位数。")
```

> 思考：如果训练开始时 loss 是 20 而不是 8.8，可能哪里出了问题？

## 逐 token 看：哪些字好猜、哪些难猜
把每个位置「正确答案的概率」画出来。标点、固定搭配很好猜；句子开头的新信息很难猜——这就是语言的信息量分布。

```python
with torch.no_grad():
    lp = pre(ids).logits[0, :-1].float().log_softmax(-1)
tgt = ids[0, 1:]
p = lp.gather(-1, tgt[:, None]).squeeze(-1).exp().tolist()
ss.bars([(tok.decode([t]), round(x * 100, 1)) for t, x in zip(tgt.tolist(), p)], title="预训练模型：每个位置猜中正确 token 的概率", unit="%")
ss.note("固定搭配的后半截（如「智能」的「能」、句末标点）概率接近 100%，新概念开头则很低——真正推动权重更新的梯度主要来自这些低概率、高信息量的位置。")
```

> 思考：交叉熵对句中所有 token 等权求平均，但「智能」的「能」已经 99% 猜中、梯度几乎为 0。这意味着训练后期，模型实际上主要在学哪些位置的 token？

## 注意力在看哪里
每个 token 通过注意力决定「从前面哪些 token 取信息」。**因果掩码**保证只能看前面、不能偷看后面（所以热力图是下三角）。
下面挂一个钩子，复现模型里的注意力计算，画出第 1 层和最后一层某个头的注意力。

```python
from model.model_minimind import apply_rotary_pos_emb, repeat_kv
def attn_map(m, ids, layer, head):
    got = {}
    attn = m.model.layers[layer].self_attn
    h = attn.register_forward_hook(lambda mod, args, kwargs, out: got.update(x=args[0], pe=args[1]), with_kwargs=True)
    with torch.no_grad():
        m(ids)
        x, (cos, sin) = got["x"], got["pe"]
        b, n, _ = x.shape
        q = attn.q_norm(attn.q_proj(x).view(b, n, attn.n_local_heads, attn.head_dim))
        k = attn.k_norm(attn.k_proj(x).view(b, n, attn.n_local_kv_heads, attn.head_dim))
        q, k = apply_rotary_pos_emb(q, k, cos, sin)
        k = repeat_kv(k, attn.n_rep)
        s = (q.transpose(1, 2) @ k.transpose(1, 2).transpose(-2, -1)) / math.sqrt(attn.head_dim)
        s = s + torch.full((n, n), float("-inf"), device=s.device).triu(1)
    h.remove()
    return s.softmax(-1)[0, head].float().cpu()
sent = "小明把苹果给了小红，因为她饿了。"
ids2 = tok(tok.bos_token + sent, return_tensors="pt").input_ids.to(dev)
labels = [tok.decode([t]) for t in ids2[0]]
for layer, head in [(0, 0), (7, 3)]:
    ss.heat(attn_map(pre, ids2, layer, head), rows=labels, cols=labels, title=f"第 {layer + 1} 层 · 第 {head + 1} 个头：每一行是一个 token 在看谁")
ss.note("看热力图最左一列：大量行把高权重丢在起始符上（attention sink），因为 softmax 要求每行权重和必须为 1，没有特定关注对象时就把多余概率「停泊」在首 token。")
```

> 思考：很多头会把大量注意力放在第一个 token（开始符）上，这被称为「注意力汇聚点（attention sink）」。为什么模型会学出这种模式？

## 数据在模型里怎么流动
给每一层挂钩子记录输出形状：`[B, T, D]`（批大小 × 序列长度 × 隐藏维度）一路不变，只有最后的输出层把 $D=768$ 维映射回 $V=6400$ 个 token 的分数。

单个 **Transformer Block** 内部逐层张量形状、公式与前向计算量（符号：$B$ 批大小，$T$ 序列长，$D=768$ 隐藏维，$H=8$ Q 头数，$KV=4$ KV 头数，$d_h=D/H=96$ 每头维，$I=2048$ FFN 中间维）：

| 子模块 | 输入 → 输出形状 | 核心公式 | 前向计算量（FLOPs） | 说明 |
|---|---|---|---|---|
| Input RMSNorm | $(B,T,D) \to (B,T,D)$ | $x / \sqrt{\text{mean}(x^2)+\varepsilon} \odot \gamma$ | $\approx 3BTD$ | 逐 token 归一，极轻 |
| Q / K / V 投影 | $(B,T,D) \to Q(B,T,H,d_h),\;K,V(B,T,KV,d_h)$ | $Q=xW_Q,\;K=xW_K,\;V=xW_V$ | $2BT D(H+2KV)d_h$ | GQA 下 K/V 只有 Q 一半大 |
| QK-Norm + RoPE | 形状不变 | $\text{RoPE}(\text{RMSNorm}(Q,K))$ | $\approx 6BT(H+KV)d_h$ | 稳住分数并注入相对位置 |
| 注意力分数 & 加权 | $(B,H,T,d_h) \to (B,H,T,d_h)$ | $\text{softmax}(QK^\top/\sqrt{d_h}+\text{mask})\,V$ | $4B H T^2 d_h$ | 唯一含 $T^2$ 的项，长文本瓶颈 |
| O 投影 + 残差 | $(B,T,D) \to (B,T,D)$ | $x_1 = x + \text{concat}(O)W_O$ | $2BT D^2$ | 合并多头并加回残差流 |
| Post RMSNorm | $(B,T,D) \to (B,T,D)$ | 同 Input RMSNorm | $\approx 3BTD$ | FFN 前再次归一 |
| SwiGLU FFN + 残差 | $(B,T,D) \to (B,T,I) \to (B,T,D)$ | $x_2 = x_1 + (\text{SiLU}(x_1 W_g)\odot x_1 W_u)W_d$ | $6BT D I$ | 三块大矩阵，占全层 ~70% 参数 |

```python
shapes = []
hooks = [m.register_forward_hook(lambda mod, i, o, n=n: shapes.append({"模块": n, "输出形状": "×".join(map(str, (o[0] if isinstance(o, tuple) else o).shape))}))
         for n, m in [("词嵌入", pre.model.embed_tokens), *[(f"Block {i + 1}", l) for i, l in enumerate(pre.model.layers)], ("最终归一化", pre.model.norm), ("输出层", pre.lm_head)]]
with torch.no_grad():
    pre(ids2)
for h in hooks: h.remove()
ss.table(shapes, title=f"「{sent}」（{ids2.shape[1]} 个 token）经过每一层")
ss.note("8 个 Block 的输入输出形状完全相同，像 8 段串接的残差加工站；直到最后 lm_head 才一次性把 768 维投影到 6400 词表。")
```

**动手改一改**：
- 改动：把上面注意力热力图里的 `[(0, 0), (7, 3)]` 改成 `[(0, 1), (3, 2), (7, 0)]`，再把 `sent` 换成一句带指代关系的句子（如 `"张三告诉李四他明天要请假。"`）。
- 预期：浅层头更多盯着相邻词和标点，深层头会出现跨越多个 token 的长程指代连线。
- 说明：不同层、不同注意力头会自动分工（局部语法 vs 语义指代 vs attention sink）。

> 思考：对照上表的计算量列，当上下文长度 $T$ 很短（如 512）时，是注意力（$4BHT^2 d_h$）算得多还是 FFN（$6BTDI$）算得多？$T$ 超过多少以后注意力会反超成为主导？

## 对照与防坑
- **logits 不是概率**：`model(ids).logits` 输出的是未归一化的实数分数，算概率必须过 `softmax(-1)`；PyTorch 的 `CrossEntropyLoss` 内部自带 `log_softmax`，千万不要提前手动 softmax 再喂进去。
- **训练 vs 推理前向差异**：训练时所有 $T$ 个位置并行一次前向算完（靠因果掩码防偷看），推理时第 1 步 Prefill 并行算 prompt，之后 Decode 每次只送 1 个新 token 并复用 KV 缓存。

# 9 多模态 RAG 与文档理解：检索图片，再交给 VLM 回答
<!-- minutes: 25 -->
<!-- know: 多模态 RAG, 视觉向量检索, OCR 文本检索, BM25, 倒数排名融合 RRF, ColPali 晚交互, MaxSim -->

公司知识库里一半是 PDF、扫描件、截图、照片。多模态 RAG 要回答两类问题：「找那张黄色跑车的照片」（看画面）和「出差住酒店每晚上限多少」（读文字）。
这一课建一个小图文库（16 张照片 + 14 页文字密集的文档，其中 6 页是版式完全相同、只有型号 / 年份和数字不同的「近似页」），比较三条检索路线的 Recall@1，再把检索到的图交给 Qwen3-VL 作答——每个查询都有标准答案。

查询分三类：**照片**（看画面）、**主题文档**（问题和某页的主题对得上，但答案在正文里）、**细粒度文档**（要分清 X100 / X400、2024 / 2025 这类只差几个字的页面）。

## 建库：照片 + 文档页
照片来自仓库测试图和对齐数据；文档页是程序生成的「公司制度 / 产品规格」页面，事实（5–7 天、182 g、$180…）都写在图里，只能靠读字找到。

```python
import mm_lab as L, numpy as np
corpus = L.rag_corpus(n_extra=10)
queries = L.RAG_QUERIES
ss.table([[k, sum(c["kind"] == k for c in corpus)] for k in ("照片", "文档")] + [["查询", len(queries)]], cols=["", "数量"], title="小图文库")
GROUPS = {"照片": range(0, 4), "主题文档": range(4, 12), "细粒度文档": range(12, len(queries))}
ex = [next(c for c in corpus if c["kind"] == "照片"), next(c for c in corpus if c["kind"] == "文档"), corpus[-3]]
ss.image([c["image"] for c in ex], title="图文库举例", caption=[c["id"] for c in ex])
```

## 路线 A：视觉向量检索（CLIP vs SigLIP2）
图和查询都编码成向量，算余弦相似度。对照片很自然；对文档页呢？早期的 CLIP 几乎不认字；SigLIP2 的训练数据里有大量带字的网页图片，号称能「读」一些文字。两个都测。

```python
ids = [c["id"] for c in corpus]
def r1(S):
    hit = [ids[int(np.argmax(S[i]))] == g for i, (_, g, _) in enumerate(queries)]
    return {**{k: np.mean([hit[i] for i in r]) for k, r in GROUPS.items()}, "全部": np.mean(hit)}, hit
vis = {}
for which in ("clip", "siglip2"):
    iv, _ = L.embed(which, [c["image"] for c in corpus], [])
    _, qv = L.embed(which, [], [q for q, _, _ in queries])
    vis[which] = qv @ iv.T
S_vis = vis["siglip2"]
ra, hit_a = r1(S_vis)
ss.table([[w, *[f"{v:.0%}" for v in r1(S)[0].values()]] for w, S in vis.items()], cols=["模型", *[f"{k} R@1" for k in GROUPS], "全部"], title="路线 A：两个双塔模型")
ss.table([[q, g, ids[int(np.argmax(S_vis[i]))], "✓" if h else "✗"] for i, ((q, g, _), h) in enumerate(zip(queries, hit_a))],
         cols=["查询", "标准答案", "SigLIP2 第 1 名", ""], title="SigLIP2 逐条结果")
```

本机实测 SigLIP2 在这些**干净、大字号**的合成页面上检索得相当好，连只差一个型号的近似页也多数能分清——它是在「读」大号标题；CLIP 则明显差一截。这正是 SigLIP2 相比 CLIP 的进步之一。但别急着下结论：真实的扫描件、手机拍的票据、小字表格比这难得多，而且一个全局向量只能装下「这一页大概讲什么」。

> 思考：如果把型号从大标题挪到正文第三行的小字里，你预计 SigLIP2 的细粒度检索会怎样？一个 768 维的全局向量，最多能「记住」一页里多少个具体数字？

## 路线 B：先 OCR 成文字，再文字检索
入库时让 VLM 把每张图「读」一遍：有字就转写，没字就一句话描述。之后就是普通的文本检索（这里用 BM25）。这是工业界最常见的文档 RAG 方案，代价是入库要跑一遍 VLM。

```python long
import time
t0 = time.time()
for c in corpus:
    if "ocr" not in c:
        c["ocr"] = L.ask(c["image"], "Describe the image in one sentence. Then transcribe all visible text verbatim (write NO TEXT if there is none).",
                         max_new_tokens=160, max_pixels=400_000)["text"]
build_s = time.time() - t0
S_ocr = np.stack([L.bm25(q, [c["ocr"] for c in corpus]) for q, _, _ in queries])
rb, hit_b = r1(S_ocr)
ss.kv({"入库耗时": f"{build_s:.0f} 秒（{len(corpus)} 张图，每张一次 VLM 调用）", **{f"Recall@1 {k}": f"{v:.0%}" for k, v in rb.items()}}, "路线 B：VLM 转写 + BM25")
ss.table([[c["id"], c["ocr"][:100]] for c in corpus[:2] + corpus[-2:]], cols=["图", "VLM 转写 / 描述（截断）"])
```

## 路线 C：两路融合
两路的错误不完全重合时，融合才有用。用 **RRF（倒数排名融合）** 合并：每路只看名次，分数 = Σ 1/(60 + 名次)。不需要把余弦相似度和 BM25 分数归一化到同一量纲。

```python
S_mix = np.stack([L.rrf(S_vis[i], S_ocr[i]) for i in range(len(queries))])
rc, hit_c = r1(S_mix)
ss.table([[name, *[f"{v:.0%}" for v in r.values()]] for name, r in (("A · SigLIP2 向量", ra), ("B · VLM 转写 + BM25", rb), ("C · RRF 融合", rc))],
         cols=["路线", *[f"{k} R@1" for k in GROUPS], "全部"], title=f"{len(queries)} 个查询 · {len(corpus)} 张图")
```

> 思考：看看三行的差别——如果融合没有超过最好的单路，说明两路错在同一批查询上，还是一路明显更强把另一路拖累了？另外，如果库里是 10 万页扫描 PDF，路线 B 的入库成本是多少次 VLM 调用？有没有办法既不 OCR、又能按文字检索？（下一格。）

## ColPali：不 OCR，直接用 VLM 的 patch 向量检索
ColPali（及 ColQwen 系列）的思路：把文档页当图送进 VLM，**每个视觉 patch 保留一个小向量**（约 1000 个 × 128 维）；查询的每个文本 token 也出一个向量。打分用 **MaxSim**（晚交互，来自 ColBERT）：

$$\text{score}(q, d) = \sum_{i \in q} \max_{j \in d} \langle q_i, d_j \rangle$$

每个查询词去页面上找「最像自己的那一块」，再求和——所以能定位到页面上写着「45 days」的那一小块，而不需要先转成文字。代价是存储：

```python
pages, dim = 100_000, 128
ss.table([["单向量（SigLIP2 / CLIP）", 1, 768, f"{pages * 768 * 4 / 2**30:.2f} GB"],
          ["ColPali 多向量", 1030, dim, f"{pages * 1030 * dim * 4 / 2**30:.1f} GB"],
          ["ColPali + 半精度 + 池化到 1/3", 343, dim, f"{pages * 343 * dim * 2 / 2**30:.1f} GB"],
          ["OCR 文本（BM25 倒排）", "—", "—", "约为原文大小"]], cols=["索引", "每页向量数", "维度", f"{pages:,} 页的索引大小"], title="存储代价对比")
q = np.random.default_rng(0).normal(size=(6, dim)); d = np.random.default_rng(1).normal(size=(1030, dim))
ss.kv({"MaxSim 一次打分": "6 个查询向量 × 1030 个 patch 向量 → 取每行最大再求和", "示例分数": f"{(q @ d.T).max(1).sum():.2f}"}, "MaxSim 的计算形状")
```

## 生成：把检索到的图交给 VLM 回答
用融合路线的第 1 名作为上下文，让 Qwen3-VL 回答文档类问题，和标准答案比对。再对照一下「检索错了」时会怎样：故意把第 2 名喂给它。

```python
rows = []
for i, (q, g, ans) in enumerate(queries):
    if ans is None:
        continue
    order = np.argsort(-S_mix[i])
    top, second = corpus[int(order[0])], corpus[int(order[1])]
    a1 = L.ask(top["image"], q + " Answer briefly based on the image.", max_new_tokens=24)["text"]
    a2 = L.ask(second["image"], q + " Answer briefly based on the image. If the image does not contain the answer, say 'not found'.", max_new_tokens=24)["text"]
    rows.append([q, top["id"], a1, "✓" if ans.lower() in a1.lower() else "✗", a2])
ss.table(rows, cols=["问题", "检索第 1 名", "回答", "对", "喂第 2 名（错的上下文）时的回答"], title="检索 + 生成")
```

> 思考：喂错上下文时，模型是老实说 not found，还是编了一个答案？生产里怎么降低这类「上下文错了还硬答」的风险？

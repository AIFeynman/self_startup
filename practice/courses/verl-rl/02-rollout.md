# 2 采样（rollout）：一题采 n 个回答
<!-- minutes: 30 -->
<!-- know: rollout, 温度采样, top-p, response_mask, 左填充, 截断, 退化组, 探索 -->

RL 的数据不是现成的，是模型自己现场生成的。生成占了一步训练的大头时间（官方日志里 `timing/gen` 是最大的几项之一），生成的分布也决定了后面能学到什么：回答太像（温度低）组内没差异；太散（温度高）满是胡话；太长被截断，答案写不出来直接 0 分。

这一课看清 rollout 的输出长什么样，再用真实采样量化**温度**和**长度上限**各影响哪些指标。

## verl 的 rollout 配置，和模型自带配置的坑
verl 的 rollout 由推理引擎（vLLM / SGLang）完成，采样参数在 `actor_rollout_ref.rollout.*`。先用一个极简数字例子建立直觉：假设下一步候选词只有 3 个 `["72", "70", "苹果"]`，模型算出的原始 logits 是 `[4.0, 2.0, 0.0]`。`temperature=1.0` 时 softmax 概率约为 `[86%, 12%, 2%]`；把 `temperature` 降到 `0.5`（logits 翻倍成 `[8, 4, 0]`），概率立刻尖锐成 `[98%, 2%, 0%]`（几乎只选 `"72"`，多采几次全撞车）；升到 `2.0`（logits 减半成 `[2, 1, 0]`），概率被摊平成 `[67%, 24%, 9%]`（连 `"苹果"` 都有近一成机会被抽中）。而 `top_p=0.9` 则是把候选词按概率从高到低累加，刚凑满 90%（`"72"+"70"=98%`）就把剩下的长尾词 `"苹果"` 一刀切掉。明确直觉后，再看各个采样参数的完整配置与调参方向：

| 参数 | 含义与目的 | verl 训练默认 | 调大 / 调小的影响 |
|---|---|---|---|
| `temperature` | 采样前对 logits 除以 T，控制分布平缓度 | `1.0` | 调大：熵↑、多样性↑、容易胡说和截断；调小：趋同、退化组↑ |
| `top_p` | 核采样累计概率截断阈值 | `1.0`（关闭） | 调小（如 0.8）：切掉长尾 token，导致采样分布偏离完整 softmax `π_old` |
| `top_k` | 只在概率前 k 个 token 中采样 | `-1`（关闭） | 设正数（如 20）：同上，破坏重要性比率无偏性 |
| `n` | 每道题采样几个回答组成一组 | `1`（GRPO 常用 4~16） | 调大：退化组↓、基线更稳，但生成耗时和显存线性↑ |
| `max_response_length` | 单条回答允许生成的最大 token 数 | `512`~`4096` | 调小：推理没写完就截断判 0；调大：KV cache 暴涨，受 batch 内最长样本拖慢 |
| `padding`（左/右填充） | 补齐变长序列组成规则二维矩阵，供 GPU 并行矩阵乘 | prompt 左填充、response 右填充 | 左填充让所有回答从同一列起步；右填充靠 `response_mask=0` 屏蔽，不参与 loss |

下面直接读 verl 的默认配置文件，和模型目录里 `generation_config.json` 对比：

```python
import json
from omegaconf import OmegaConf
import rl_lab as L
cfg = OmegaConf.load("verl/trainer/config/_generated_ppo_trainer.yaml")
r = cfg.actor_rollout_ref.rollout
gen = json.load(open(f"{L.model_dir()}/generation_config.json"))
ss.table([["temperature", r.temperature, r.val_kwargs.temperature, gen.get("temperature")],
          ["top_p", r.top_p, r.val_kwargs.top_p, gen.get("top_p")],
          ["top_k", r.top_k, r.val_kwargs.top_k, gen.get("top_k")],
          ["do_sample", r.do_sample, r.val_kwargs.do_sample, gen.get("do_sample")],
          ["repetition_penalty", "不加", "不加", gen.get("repetition_penalty")],
          ["n（每题几个回答）", r.n, r.val_kwargs.n, "—"]],
         cols=["参数", "verl 训练 rollout", "verl 验证（val_kwargs）", "模型自带 generation_config.json"], title="采样参数：verl 默认值 vs 模型自带")
ss.note("读结果要点：盯住「verl 训练 rollout」与「模型自带」两列——模型自带的 top_k=20、top_p=0.8、repetition_penalty=1.1 在 RL 训练里全部被关闭，以保证采样分布与 π_old 严格一致。")
```

模型自带的 `top_k=20、top_p=0.8、repetition_penalty=1.1` 是为了聊天好看。RL 里不能用：PPO 的重要性比率 `π_θ / π_old` 默认分母是**训练引擎重算**的 `π_old`（完整的 softmax），如果采样时截掉了长尾、加了重复惩罚，实际采样分布就不是 π_old，比率从第一步就是错的。所以 verl 训练默认 `top_k=-1、top_p=1`，课程的 `rl_lab.load_model()` 也把这份自带配置清掉了。

还有一点：温度 T ≠ 1 时，verl 算 logprob 也会先把 logits 除以 T（`batch.meta_info["temperature"]` 一路传给 actor），保证「采样用的分布」和「算比率用的分布」是同一个。

> 思考：验证集用贪心（温度 0）、训练用温度 1。为什么验证不也用温度 1、采多次取平均？

## 一批 rollout 的形状：左填充 + response_mask
GPU 矩阵乘要求同一 batch 内所有序列等长，因此需要填充对齐。为什么 prompt 必须**左填充**、回答却是**右填充**？假设两道题分别是 3 个 token（`"1+1=?"`）和 5 个 token（`"小明买苹果花了多少钱?"`）：如果批推理时把短题做右填充（`["1+1=?", <pad>, <pad>]`），模型生成第 1 个回答词时紧挨着的上文是 `<pad>`，位置和注意力全乱了；改成**左填充**（`[<pad>, <pad>, "1+1=?"]`），所有 prompt 的最后一个真 token 都齐刷刷顶在第 5 列，GPU 就能从第 6 列同步吐出回答的第 1 个词。等回答生成完后长短不一，在第一个结束符之后补**右填充**供批训练并行算矩阵乘，再靠 `response_mask` 标出哪些是模型真正生成的 token——后面所有的损失、KL、熵都只在 mask=1 的位置上算。

```python
tok = L.tokenizer()
policy = L.load_model()
probs = L.problems("train", 2, seed=3)
ro = L.rollout_problems(policy, probs, n=2, max_new=300, temperature=1.0, seed=1)
ss.table([["input_ids", tuple(ro.input_ids.shape), "prompt（左填充）+ 回答（右填充）"], ["attention_mask", tuple(ro.attention_mask.shape), "1 = 真 token"],
          ["responses", tuple(ro.responses.shape), f"回答部分，宽度 = max_new = {ro.max_new}"],
          ["response_mask", tuple(ro.response_mask.shape), "1 = 模型生成的 token（含第一个结束符）"], ["index（uid）", len(ro.index), str(list(ro.index))]],
         cols=["张量", "形状", "含义"], title="一批 2 题 × 2 个回答")
i = int(ro.lengths.argmin())
pad_left = int((ro.attention_mask[i, :ro.P] == 0).sum())
a = max(0, pad_left - 3)
ss.pieces([(tok.decode([t]), t, bool(m)) for t, m in zip(ro.input_ids[i, a:pad_left + 8].tolist(), ro.attention_mask[i, a:pad_left + 8].tolist())],
          title=f"第 {i} 条的 prompt 开头：前面共 {pad_left} 个左填充（这里只显示最后 3 个，不高亮），之后是真 prompt（高亮）")
L_i = int(ro.lengths[i])
seg = range(max(0, L_i - 12), min(ro.max_new, L_i + 6))
ss.pieces([(tok.decode([ro.responses[i, j].item()]) or "␣", ro.responses[i, j].item(), bool(ro.response_mask[i, j])) for j in seg],
          title=f"第 {i} 条回答的结尾：高亮 = response_mask 为 1（共 {L_i} 个），最后一个高亮的是结束符 <|im_end|>，之后是填充")
ss.note("读结果要点：左填充把真 prompt 顶到最右端，保证回答统一从第 P 列开始；回答末尾的 <|im_end|> 也在 response_mask=1 之内，只有它之后的填充位才被屏蔽。")
```

> 思考：如果把结束符本身的 mask 设成 0，模型学不到什么？（提示：模型需要学会「什么时候该停」。）

## 温度：多样性、退化组、截断、熵
4 道训练题 × 每题 8 个回答，温度取 0.6 / 1.0 / 1.3，最长 400 token。每个温度一行，跑完一个刷新一次（共约 90 秒）。

- **不同答案数**：一组 8 个回答里抽出了几种不同的最终答案（flexible 抽取），衡量探索；
- **退化组**：8 个回答分数全相同（全对或全错）的组，GRPO 优势全 0；
- **熵**：每个 token 处采样分布的熵（用除以 T 之后的 logits 算），按 token 平均。

```python
import time, torch
from verl.utils.reward_score import gsm8k as G
probs = L.problems("train", 4, seed=11)
rows, keep = [], {}
v = ss.table([], cols=["温度", "flexible 正确率", "每组不同答案数（平均）", "退化组", "平均长度", "截断率", "平均熵", "生成耗时"], title="温度扫描 · 准备中")
t0 = time.time()
for k, T in enumerate((0.6, 1.0, 1.3), 1):
    ro = L.rollout_problems(policy, probs, n=8, max_new=400, temperature=T, seed=0)
    sc = L.score(ro.texts, ro.gts, "flexible")
    _, ent = L.logprobs(policy, ro, entropy=True, temperature=T)
    answers = L.groups(ro.index, [G.extract_solution(t, "flexible") for t in ro.texts])
    rows.append([T, f"{sum(sc) / len(sc):.0%}", f"{sum(len(set(a)) for a in answers.values()) / len(answers):.1f} / 8", f"{L.degenerate(ro.index, sc)} / 4",
                 f"{ro.lengths.mean():.0f}", f"{ro.truncated.float().mean():.0%}", f"{(ent.sum() / ro.response_mask.sum()):.3f}", f"{ro.gen_s:.0f}s"])
    keep[T] = (ro, sc)
    v.update(rows=rows, cols=["温度", "flexible 正确率", "每组不同答案数（平均）", "退化组", "平均长度", "截断率", "平均熵", "生成耗时"],
             title=f"温度扫描 · 第 {k}/3 个温度 · {time.time() - t0:.0f}s")
ro13 = keep[1.3][0]
ss.compare("温度 1.0 的一个回答（结尾）", L.short(keep[1.0][0].texts[0], 300), "温度 1.3 的一个回答（结尾）", L.short(ro13.texts[0], 300), title="同一道题")
ss.note("读结果要点：盯住「每组不同答案数」「退化组」「截断率」「平均熵」四列——温度从 0.6 升到 1.3，logits/T 把分布拉平导致熵单调上升，长尾词更容易被采到，不同答案数增多但更易啰嗦触发截断、正确率反而可能掉。实战里训练温度不是靠盲猜手感：通常锚定 T=1.0 保证分布无偏，再配合熵曲线在 0.7~1.2 之间微调。")
```

**动手改一改**：
- 把上面循环里的 `(0.6, 1.0, 1.3)` 改成 `(0.2, 1.0, 1.8)`（注意：后面格子会用到 `keep[1.0]`，保留 `1.0`）→ 预期：`T=0.2` 时每组不同答案数接近 1、退化组飙升；`T=1.8` 时出现乱码且截断率大幅上升 → 说明：有效探索区间其实很窄，温度过低无信号、过高全噪声。

> 思考：温度越高，「不同答案数」越多，但正确率不一定更高。对 RL 来说，多样性高但大多是错的，和多样性低但大多是对的，哪个更有利于学习？

## 长度上限：截断率和「白给的 0 分」
自回归采样的前 k 个 token 和上限设多少无关，所以把温度 1.0 那批回答截到更短，**等价于**用更小的 `response_length` 重新采样——不用再跑模型。

```python
ro, _ = keep[1.0]
rows = []
for cap in (100, 200, 300, 400):
    r = L.truncate(ro, cap)
    sc = L.score(r.texts, r.gts, "flexible")
    rows.append([cap, f"{r.truncated.float().mean():.0%}", f"{sum(sc) / len(sc):.0%}", f"{L.degenerate(r.index, sc)} / 4", f"{r.lengths.mean():.0f}"])
ss.table(rows, cols=["response_length（token）", "截断率", "flexible 正确率", "退化组", "平均有效长度"], title="同一批回答，不同长度上限（温度 1.0）")
ss.note("读结果要点：上限从 400 压到 100，截断率急剧上升、正确率塌陷——并不是模型不会算，而是还没写到最终答案就被强行掐断判了 0 分。")
```

被截断的回答没写到最后的答案，判分几乎一定是 0——这部分 0 分和「算错」无关，却同样产生负优势，会把「写得长」本身当成坏事来惩罚。为什么不能不设长度上限、只靠 reward 里扣长度分？因为工程上 KV cache 显存必须有硬顶，且同步 batch 推理存在木桶效应（最长的那条决定整步生成耗时）。DAPO 的**超长惩罚**和**超长过滤**（第 9 课）就是为了把「显存硬上限」和「惩罚写太长」这两件事解耦。

> 思考：上限太短，模型会被训得越来越短（因为长的都被截断判 0）。这是好事还是坏事？GSM8K 和 AIME 这种需要长推理的任务结论一样吗？

## 每题采几个（n）：退化组的概率
一道题模型的正确率是 p，采 n 个回答全对或全错的概率是 `pⁿ + (1−p)ⁿ`。用上面温度 1.0 那批，每道题 8 个回答估出来的 p，画出 n 从 2 到 16 时这道题成为退化组的概率：

```python
ro, sc = keep[1.0]
series = {}
for q, v in L.groups(ro.index, sc).items():
    p = sum(v) / len(v)
    series[f"{q}（p={p:.2f}）"] = [[n, round(p ** n + (1 - p) ** n, 3)] for n in range(2, 17)]
ss.line(series, title="退化组概率 = pⁿ + (1−p)ⁿ（p 是这道题在温度 1.0 下的实测正确率）", x="每题回答数 n", y="退化概率")
ss.sweep(lambda p: ({"退化组概率": [(n, round(p ** n + (1 - p) ** n, 3)) for n in range(2, 17)]},
                    f"题目正确率 p={p:.2f}：n=4 时退化概率={p**4+(1-p)**4:.1%}，n=8 时={p**8+(1-p)**8:.1%}"),
         [0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 0.95], param="p（题目正确率）", title="拖滑块看不同难度下，增大 n 能否救回退化组", x="每题回答数 n", y="退化概率", start=0.3)
ss.note("读结果要点：p=0 或 p=1 的题无论 n 多大都是退化组——这类题对 GRPO 没有任何训练信号，只能靠换题（动态采样、课程式选题）解决；"
        "p 在中间（0.2~0.8）的题，n 从 4 提到 8，退化概率下降很快。n 越大越稳，但生成时间线性增长。")
ss.table([["温度 ↑", "不同答案数 ↑、熵 ↑、截断率通常 ↑", "分布更平，长尾 token 更容易被采到，回答更散、更长"],
          ["温度 ↓", "退化组 ↑", "回答趋同，一组里分数一样的概率变大"],
          ["response_length ↓", "截断率 ↑、正确率 ↓（白给的 0 分）", "答案还没写出来就被截断"],
          ["n ↑", "退化组 ↓、生成耗时 ↑", "一组里出现对错混合的概率变大"],
          ["top_k / top_p / 重复惩罚", "比率 π_θ/π_old 的偏差", "采样分布不再是 π_old 本身"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="采样参数 → 指标")
```

> 思考：一道题 p=0（模型完全不会）。除了换题，还有什么办法让它产生训练信号？（提示：提示词里给个示例、或者混入一个标准答案——这就是一些「引导式 RL」方法的思路。）

## 对照与防坑：当题目太难（p=0）学不到时，业界怎么做？
RL 非常依赖底座的初始能力：如果模型在一道题上 `p=0`（采 16 次全错），纯结果奖励的组内方差为 0，永远产生不了梯度。工业界通常用四类手段破局：

| 手段 | 核心做法 | 适用场景与常见坑 |
|---|---|---|
| **先 SFT / RFT 冷启动** | 先用少量高质量思维链做 SFT，把目标题型的 `p` 抬到 > 0 再进 RL | DeepSeek-R1 的做法；SFT 过多会压低熵、缩窄探索空间 |
| **课程学习 & 动态采样** | 离线按难度分桶由易到难，或在线丢弃全 0 / 全 1 退化组（如 DAPO） | 最稳妥；但在线过采样会增加 rollout 耗时 |
| **引导式采样（Hint / Off-policy 混入）** | 对全错题在 prompt 里加一步提示，或把少量标准解法混入训练 batch | 能撬动难题，但混入外部轨迹需注意重要性采样分布偏移 |
| **过程奖励（PRM / 步骤分）** | 不只判最终答案，按中间推理步骤正确数给分（如 `[0, 1, 1, 2]`） | 全错也能拉开组内方差；坑在于 PRM 本身容易被 reward hacking |

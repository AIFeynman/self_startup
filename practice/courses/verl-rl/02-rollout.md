# 2 采样（rollout）：一题采 n 个回答
<!-- minutes: 30 -->
<!-- know: rollout, 温度采样, top-p, response_mask, 左填充, 截断, 退化组, 探索 -->

RL 的数据不是现成的，是模型自己现场生成的。生成占了一步训练的大头时间（官方日志里 `timing/gen` 是最大的几项之一），生成的分布也决定了后面能学到什么：回答太像（温度低）组内没差异；太散（温度高）满是胡话；太长被截断，答案写不出来直接 0 分。

这一课看清 rollout 的输出长什么样，再用真实采样量化**温度**和**长度上限**各影响哪些指标。

## verl 的 rollout 配置，和模型自带配置的坑
verl 的 rollout 由推理引擎（vLLM / SGLang）完成，采样参数在 `actor_rollout_ref.rollout.*`。下面直接读 verl 的默认配置文件，和模型目录里 `generation_config.json` 对比：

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
```

模型自带的 `top_k=20、top_p=0.8、repetition_penalty=1.1` 是为了聊天好看。RL 里不能用：PPO 的重要性比率 `π_θ / π_old` 默认分母是**训练引擎重算**的 `π_old`（完整的 softmax），如果采样时截掉了长尾、加了重复惩罚，实际采样分布就不是 π_old，比率从第一步就是错的。所以 verl 训练默认 `top_k=-1、top_p=1`，课程的 `rl_lab.load_model()` 也把这份自带配置清掉了。

还有一点：温度 T ≠ 1 时，verl 算 logprob 也会先把 logits 除以 T（`batch.meta_info["temperature"]` 一路传给 actor），保证「采样用的分布」和「算比率用的分布」是同一个。

> 思考：验证集用贪心（温度 0）、训练用温度 1。为什么验证不也用温度 1、采多次取平均？

## 一批 rollout 的形状：左填充 + response_mask
批量生成时 prompt 长短不一，**左填充**让所有回答从同一列开始；回答有长有短，第一个结束符之后的位置是填充。`response_mask` 标出哪些是模型真正生成的 token——后面所有的损失、KL、熵都只在 mask=1 的位置上算。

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
```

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
```

被截断的回答没写到最后的答案，判分几乎一定是 0——这部分 0 分和「算错」无关，却同样产生负优势，会把「写得长」本身当成坏事来惩罚。DAPO 的**超长惩罚**和**超长过滤**（第 9 课）就是为了把这两件事分开。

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
ss.note("读图要点：p=0 或 p=1 的题无论 n 多大都是退化组——这类题对 GRPO 没有任何训练信号，只能靠换题（动态采样、课程式选题）解决；"
        "p 在中间的题，n 从 4 提到 8，退化概率下降很快。n 越大越稳，但生成时间线性增长。")
ss.table([["温度 ↑", "不同答案数 ↑、熵 ↑、截断率通常 ↑", "分布更平，长尾 token 更容易被采到，回答更散、更长"],
          ["温度 ↓", "退化组 ↑", "回答趋同，一组里分数一样的概率变大"],
          ["response_length ↓", "截断率 ↑、正确率 ↓（白给的 0 分）", "答案还没写出来就被截断"],
          ["n ↑", "退化组 ↓、生成耗时 ↑", "一组里出现对错混合的概率变大"],
          ["top_k / top_p / 重复惩罚", "比率 π_θ/π_old 的偏差", "采样分布不再是 π_old 本身"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="采样参数 → 指标")
```

> 思考：一道题 p=0（模型完全不会）。除了换题，还有什么办法让它产生训练信号？（提示：提示词里给个示例、或者混入一个标准答案——这就是一些「引导式 RL」方法的思路。）

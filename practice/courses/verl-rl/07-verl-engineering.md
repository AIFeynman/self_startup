# 7 verl 的工程骨架：DataProto、一步训练、指标和配置
<!-- minutes: 40 -->
<!-- know: HybridFlow, 单控制器, WorkerGroup, DataProto, TensorDict, marked_timer, compute_data_metrics, ppo_mini_batch_size, ppo_micro_batch_size, 配置体系 -->

前 6 课的算法都是几十行的张量计算。verl 的大部分代码在解决另一件事：**这些计算分布在几十张卡、几个不同的模型上时，数据怎么流动**。

- **单控制器**：一个驱动进程跑训练循环（`PPOTrainer.fit`），像写单机代码一样按顺序调「生成 → 判分 → 算 logprob → 优势 → 更新」；
- **WorkerGroup**：每个角色（actor+rollout+ref、critic、reward）是一组 Ray worker，控制器对一组 worker 调方法，数据自动按 data-parallel 切分、分发、收回；
- **3D-HybridEngine**：actor 训练（FSDP / Megatron 切法）和 rollout 推理（vLLM / SGLang 切法）共用同一批卡，每步在两种切法之间重排权重——比如 4 卡合训一个 7B 模型，FSDP 训练时把参数、梯度、优化器均摊到 4 张卡（每卡常驻 1/4 最省显存），而 vLLM 推理时需按张量并行（TP）切分每层并留出大片 KV cache；HybridEngine 让同一批卡推理完释放 KV cache 休眠 → 切 FSDP 更新权重 → 卡间高速重排把新权重同步回 vLLM，省掉一半机器；
- **DataProto**：worker 之间传的数据包，一批样本的所有张量（同样的 batch 维）+ 非张量（uid、原始文本）+ meta_info。

## v1 训练器：数据从队列里取
v1 训练器（`trainer.use_v1=True`，0.9 起默认）更进一步：rollout 由 agent loop worker 异步生成，写进 replay buffer（TransferQueue），训练器每步从里面取一批。下面是 v1 算优势那一步的源码——注意它先从队列里按字段取出数据、拼成 DataProto，再调和旧训练器同一个 `compute_advantage`：

```python
import rl_lab as L
L.src("verl/trainer/ppo/v1/trainer_base.py", lines=(1758, 1800), mark=("kv_batch_get", "DataProto(", "apply_kl_penalty", "token_level_rewards\"] =", "compute_advantage_for_multi_trajectories"),
      title="verl/trainer/ppo/v1/trainer_base.py · _compute_advantage")
```

> 思考：v1 训练器引入 TransferQueue 把 rollout 和 actor 训练解耦成异步生产者-消费者，吞吐上去了，但最直接引入的算法风险是什么？（提示：想想队列里积压的轨迹是用几步前的权重生成的。）

## DataProto：一批数据在 worker 之间怎么切
用一批真实回答（2 道题 × 4 个回答）构造 DataProto，做训练器里真正会做的几个操作：

```python
import torch
from verl import DataProto
policy = L.load_model()
probs = L.problems("train", 2, seed=8)
prompts = DataProto.from_dict(tensors={"raw_prompt_len": torch.tensor([len(p["question"]) for p in probs])},
                              non_tensors={"uid": [f"q{p['idx']}" for p in probs], "ground_truth": [p["gt"] for p in probs]}, meta_info={"temperature": 1.0})
def desc(d):
    return "；".join([f"{k} {tuple(v.shape)}" for k, v in d.batch.items()] + [f"{k}: {list(v)}" for k, v in d.non_tensor_batch.items() if k == "uid"])
log = [["DataProto.from_dict（2 道题）", len(prompts), desc(prompts)]]
rep = prompts.repeat(repeat_times=4, interleave=True)                       # rollout.n=4：每道题复制 4 份
log.append(["repeat(4, interleave=True)", len(rep), desc(rep)])
ro = L.rollout_problems(policy, probs, n=4, max_new=200, temperature=1.0, seed=0)
cpu = lambda t: t.detach().cpu()
gen = DataProto.from_dict(tensors={"prompts": cpu(ro.input_ids[:, :ro.P]), "responses": cpu(ro.responses), "input_ids": cpu(ro.input_ids),
                                   "attention_mask": cpu(ro.attention_mask), "response_mask": cpu(ro.response_mask)})
log.append(["生成结果", len(gen), desc(gen)])
batch = rep.union(gen)                                                     # 生成结果和 prompt 信息按行拼到一起（原地修改 rep 并返回它）
log.append(["rep.union(gen)", len(batch), desc(batch) + f"；返回的就是 rep 本身：{batch is rep}"])
parts = batch.chunk(2)                                                     # 分给 2 个 data-parallel worker
ss.table([*log, *[[f"chunk(2) → 第 {i} 份", len(p), desc(p)] for i, p in enumerate(parts)],
          ["DataProto.concat(parts)", len(DataProto.concat(parts)), "和 union 后的 batch 逐元素相等：" + str(all(torch.equal(DataProto.concat(parts).batch[k], batch.batch[k]) for k in batch.batch.keys()))]],
         cols=["操作", "行数", "内容（张量形状 / uid）"], title="DataProto 的几个操作（真实数据）")
ss.note("读结果要点：盯住「行数」与 uid 列——repeat(4, interleave=True) 把 2 道题扩成 8 行且同题相邻；chunk(2) 均匀切给 2 个 worker，concat 后逐元素无损还原。")
```

`interleave=True` 让同一道题的 4 个回答挨着（uid 是 q.., q.., q.., q..），`chunk` 按行切——同一组的回答通常落在同一个 worker 上。但优势是在控制器上对**整批**算的（`compute_advantage` 在 driver 里跑），所以就算一组被切开了，组内均值也是对的。

> 思考：`union` 要求两个 DataProto 行数相同、同名字段内容一致。如果 rollout 时每题生成数量不一样（比如有的回答失败被丢掉），会发生什么？

## 用 verl 的函数跑完整一步，输出官方日志里的指标
把这一批数据按训练器的顺序走一遍：每一段用 verl 的 `marked_timer` 计时，优势用 `ray_trainer.compute_advantage`，最后用 `metric_utils.compute_data_metrics` 和 `compute_timing_metrics` 出指标——这些就是第 8 课官方日志里每一行的那些名字。

```python
import time
from verl.trainer.ppo import core_algos as C
from verl.trainer.ppo.ray_trainer import compute_advantage
from verl.trainer.ppo.metric_utils import compute_data_metrics, compute_timing_metrics
from verl.utils.profiler.performance import marked_timer
ref = L.ref_model()
opt = torch.optim.AdamW(policy.parameters(), lr=1e-6, weight_decay=0.0)
probs = L.problems("train", 4, seed=21)
timing, metrics = {}, {}
with marked_timer("step", timing):
    with marked_timer("gen", timing):
        ro = L.rollout_problems(policy, probs, n=4, max_new=256, temperature=1.0, seed=0)
    batch = DataProto.from_dict(tensors={"prompts": cpu(ro.input_ids[:, :ro.P]), "responses": cpu(ro.responses), "input_ids": cpu(ro.input_ids),
                                         "attention_mask": cpu(ro.attention_mask), "response_mask": cpu(ro.response_mask)}, non_tensors={"uid": ro.index})
    with marked_timer("reward", timing):
        batch.batch["token_level_scores"] = L.outcome_rewards(L.score(ro.texts, ro.gts), batch.batch["response_mask"])
    with marked_timer("old_log_prob", timing):
        batch = batch.union(DataProto.from_dict(tensors={"old_log_probs": cpu(L.logprobs(policy, ro))}))
    with marked_timer("ref", timing):
        batch = batch.union(DataProto.from_dict(tensors={"ref_log_prob": cpu(L.logprobs(ref, ro))}))
    with marked_timer("adv", timing):
        batch.batch["token_level_rewards"] = batch.batch["token_level_scores"]            # use_kl_in_reward=False
        batch = compute_advantage(batch, adv_estimator="grpo", num_repeat=4)
    with marked_timer("update_actor", timing):
        dev = ro.response_mask.device
        m = L.update_actor(policy, opt, ro, batch.batch["old_log_probs"].to(dev), batch.batch["advantages"].to(dev), L.actor_config(len(ro)),
                           ref_lp=batch.batch["ref_log_prob"].to(dev), kl_coef=0.001)
metrics.update(m)
metrics.update(compute_data_metrics(batch, use_critic=False))
metrics.update(compute_timing_metrics(batch, timing))
MEAN = {"critic/score/mean": "判分的平均（每条回答一个数）", "critic/rewards/mean": "加 KL 惩罚后的奖励（这里没加，等于 score）", "critic/advantages/max": "优势最大值",
        "critic/advantages/min": "优势最小值", "response_length/mean": "回答平均长度", "response_length/clip_ratio": "写满上限（被截断）的比例",
        "actor/pg_loss": "策略损失", "actor/pg_clipfrac": "被裁剪的 token 比例", "actor/ppo_kl": "π_old 和 π_θ 的近似 KL", "actor/kl_loss": "到参考模型的 KL（k3）",
        "actor/entropy": "熵", "actor/grad_norm": "裁剪前梯度范数", "timing_s/gen": "生成耗时", "timing_s/update_actor": "更新耗时", "timing_s/step": "一步总耗时",
        "timing_per_token_ms/gen": "每个回答 token 的生成耗时（毫秒）"}
rows = [[k, f"{v:.4g}" if isinstance(v, float) else v, MEAN.get(k, "")] for k, v in sorted(metrics.items()) if not k.startswith("prompt_length")]
ss.table(rows, cols=["指标名（和 verl 日志一致）", "本机这一步的值", "含义"], title=f"一步 GRPO 的全部指标（{len(ro)} 条回答，总耗时 {timing['step']:.0f}s）")
ss.bars({k.split("/")[1]: round(v, 2) for k, v in metrics.items() if k.startswith("timing_s/") and k != "timing_s/step"}, title="这一步各环节耗时", unit="s")
ss.note("读结果要点：盯住耗时柱状图里的 gen 柱——自回归采样几乎吃掉了整步的大头时间，这也是为什么生产环境必须用 HybridEngine 接入 vLLM/SGLang 加速 rollout。")
```

本机上 `gen` 占了一步的大半时间：HF `generate` 一次只能逐 token 解码。生产环境里 vLLM / SGLang 的连续批处理和 PagedAttention 让生成快一两个数量级，但第 8 课的官方日志里 `timing/gen` 仍然是最大的几项之一。

> 思考：`timing_per_token_ms/gen` 按回答 token 数归一，`update_actor` 按 prompt+回答的总 token 数归一。为什么不同环节用不同的分母？

## 改一个参数：ppo_mini_batch_size
一批 16 条回答，`ppo_mini_batch_size` 决定切成几份、走几次优化器：16 → 1 次，8 → 2 次，4 → 4 次。从同一个初始模型、同一批数据出发，各跑一遍（约 30 秒）：

```python
lp_ref = batch.batch["ref_log_prob"].to(dev)
old, adv = batch.batch["old_log_probs"].to(dev), batch.batch["advantages"].to(dev)
rows, t0 = [], time.time()
v = ss.table([], cols=["ppo_mini_batch_size", "优化器步数", "每个 mini-batch 的 pg_clipfrac", "每个 mini-batch 的 ppo_kl", "更新后 KL(π_old‖π_θ)", "耗时"], title="准备中")
for k, mb in enumerate((16, 8, 4), 1):
    policy.load_state_dict(ref.state_dict())
    opt = torch.optim.AdamW(policy.parameters(), lr=1e-6, weight_decay=0.0)
    t1, clips, kls = time.time(), [], []
    for s in range(0, len(ro), mb):
        idx = list(range(s, s + mb))
        mm = L.update_actor(policy, opt, ro.take(idx), old[idx], adv[idx], L.actor_config(mb), ref_lp=lp_ref[idx], kl_coef=0.001)
        clips.append(mm["actor/pg_clipfrac"]); kls.append(mm["actor/ppo_kl"])
    new = L.logprobs(policy, ro)
    k3 = (C.kl_penalty(new, old, "k3") * ro.response_mask).sum() / ro.response_mask.sum()
    rows.append([mb, len(clips), " / ".join(f"{c:.3f}" for c in clips), " / ".join(f"{x:+.5f}" for x in kls), f"{k3:.5f}", f"{time.time() - t1:.1f}s"])
    v.update(rows=rows, cols=["ppo_mini_batch_size", "优化器步数", "每个 mini-batch 的 pg_clipfrac", "每个 mini-batch 的 ppo_kl", "更新后 KL(π_old‖π_θ)", "耗时"],
             title=f"同一批 16 条回答 · 第 {k}/3 种切法 · {time.time() - t0:.0f}s")
ss.note("读结果要点：盯住「每个 mini-batch 的 pg_clipfrac」——无论怎么切，第 1 个 mini-batch 必为 0；从第 2 个起数据已变成 off-policy，切得越细，末尾 mini-batch 漂移越远、最终 KL 越大。")
```

**动手改一改**：
- 把上面循环里的 `(16, 8, 4)` 改成 `(16, 8, 2)` → 预期：`mb=2` 走 8 次优化器步，后面 mini-batch 的 `pg_clipfrac` 和最终 `KL(π_old‖π_θ)` 明显继续增大 → 说明：增大每步优化器步数相当于提高数据复用率，但也把训练推向更强的 off-policy 区间。

第一个 mini-batch 的 pg_clipfrac 和 ppo_kl 永远是 0（策略还没动）；从第二个开始，数据已经是「旧策略」采的了，比率开始偏离 1，裁剪开始起作用。mini-batch 越小，一批数据走的优化器步数越多，策略离 π_old 越远。

注意 verl 里 `ppo_mini_batch_size` 按**题数**算（会自动乘以 `rollout.n`），`ppo_micro_batch_size_per_gpu` 只是显存切分：同一个 mini-batch 拆成几份分别反向、梯度累加后一步更新——改它不改变数学，只改变显存和速度（本课 `update_actor` 的 `micro=4` 就是这个）。

> 思考：mini-batch 越多，同样的数据被「利用」得越充分。这和第 4 课「同一批数据更新 4 次」有什么区别？哪个更容易训崩？

## verl 配置：一个 GRPO 训练要设哪些键
verl 用 Hydra 组织配置，`verl/trainer/config/_generated_ppo_trainer.yaml` 是展开后的完整默认值。下面读出 GRPO 最常改的键：

```python
from omegaconf import OmegaConf
cfg = OmegaConf.load("verl/trainer/config/_generated_ppo_trainer.yaml")
KEYS = [("data.train_batch_size", "每步多少道题"), ("data.max_prompt_length", "prompt 上限"), ("data.max_response_length", "回答上限"),
        ("actor_rollout_ref.rollout.n", "每题采几个回答"), ("actor_rollout_ref.rollout.temperature", "训练采样温度"), ("actor_rollout_ref.rollout.name", "推理引擎"),
        ("actor_rollout_ref.rollout.gpu_memory_utilization", "推理引擎占的显存比例"), ("actor_rollout_ref.actor.ppo_mini_batch_size", "一次优化器更新用多少道题"),
        ("actor_rollout_ref.actor.ppo_micro_batch_size_per_gpu", "每卡一次前向多少条（只影响显存）"), ("actor_rollout_ref.actor.ppo_epochs", "同一批数据过几遍"),
        ("actor_rollout_ref.actor.optim.lr", "actor 学习率"), ("actor_rollout_ref.actor.clip_ratio_low", "ε 下界"), ("actor_rollout_ref.actor.clip_ratio_high", "ε 上界"),
        ("actor_rollout_ref.actor.loss_agg_mode", "损失聚合"), ("actor_rollout_ref.actor.use_kl_loss", "KL 放进损失"), ("actor_rollout_ref.actor.kl_loss_coef", "KL 损失系数"),
        ("actor_rollout_ref.actor.kl_loss_type", "KL 估计"), ("actor_rollout_ref.actor.entropy_coeff", "熵系数"), ("algorithm.adv_estimator", "优势估计"),
        ("algorithm.norm_adv_by_std_in_grpo", "GRPO 是否除以标准差"), ("algorithm.use_kl_in_reward", "KL 放进奖励"), ("trainer.use_v1", "用 v1 训练器"),
        ("trainer.test_freq", "每几步测一次验证集"), ("trainer.total_epochs", "训练几轮")]
ss.table([[k, str(OmegaConf.select(cfg, k)), d] for k, d in KEYS], cols=["配置键", "verl 默认值", "含义"], title="GRPO 常用配置（v0.9.1 默认值）")
n, bs, mb = 4, 64, 16
ss.kv({"每步回答数": f"train_batch_size × n = {bs} × {n} = {bs * n}", "每步优化器步数": f"train_batch_size / ppo_mini_batch_size × ppo_epochs = {bs} / {mb} × 1 = {bs // mb}",
       "每次优化器更新用的回答数": f"ppo_mini_batch_size × n = {mb * n}"}, title="批大小换算（以第 8 课云端格的配置为例：train_batch_size=64、rollout.n=4、ppo_mini_batch_size=16）")
ss.note("读结果要点：最容易踩坑的是批大小单位——train_batch_size 和 ppo_mini_batch_size 均按「题数」算（会自动乘 rollout.n），而 ppo_micro_batch_size_per_gpu 按「每卡单次前向条数」算，只改显存不改数学。")
```

> 思考：上面换算里 `train_batch_size=64, rollout.n=4, ppo_mini_batch_size=16`。如果只把 `ppo_micro_batch_size_per_gpu` 从 8 降到 2 来省显存，每步优化器更新次数和数学梯度会变吗？

## 对照与防坑
| 工程维度 | 常见误区 / 坑 | 正确做法 |
|---|---|---|
| `mini_batch` vs `micro_batch` | 把 `ppo_mini_batch_size` 当成显存参数乱调小 | 调显存只改 `ppo_micro_batch_size_per_gpu`；改 `mini_batch` 会改变每步优化器更新次数与 off-policy 程度 |
| 同卡 Hybrid vs 异卡 Separate | 以为异步一定更快更准 | 同步 Hybrid 卡利用率高、无陈旧度偏差；异步 Separate 吞吐稳，但需控 staleness + 上 TIS 截断 |
| 推理引擎显存预留 | `gpu_memory_utilization` 设太高（如 0.9）导致切回训练 OOM | 共卡模式下一般设 `0.4~0.6`，给 FSDP 参数、梯度和优化器状态留足余量 |

```python
ss.note("读图要点：DataProto 是按行对齐的一包张量 + 非张量，repeat / union / chunk / concat 就是训练器里数据流动的全部操作；"
        "compute_data_metrics 和 compute_timing_metrics 把一批数据变成官方日志里的指标名；ppo_mini_batch_size 越小，一批数据走的优化器步数越多，"
        "后面的 mini-batch 上 pg_clipfrac、ppo_kl 才开始不为 0。")
ss.table([["ppo_mini_batch_size 16 → 4（题数 4 → 1）", "优化器步数 1 → 4、后面几个 mini-batch 的 pg_clipfrac / ppo_kl ↑、更新后 KL ↑", "数据被切得越细，后面的 mini-batch 越 off-policy"],
          ["ppo_micro_batch_size_per_gpu", "显存、速度（数学不变）", "只是梯度累加的切法"],
          ["rollout.n", "每步回答数、timing/gen", "生成量 = train_batch_size × n"],
          ["trainer.use_v1 False → True", "rollout 和训练可以异步、数据走 TransferQueue", "v1 训练器从 replay buffer 取数据"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="工程配置 → 指标")
del policy, opt
L.free()
```

> 思考：3D-HybridEngine 让训练和推理共用同一批卡，每步都要在两种权重切法之间重排。如果改成训练和推理各用一半卡（verl 也支持，叫 separate / 异步模式），会省掉什么、多出什么？

## 前沿：训推精度失配（Train-Inference Mismatch）与异步陈旧度
在同步、同引擎小实验里，`old_log_prob` 是训练引擎直接重算的，不会和采样引擎打架。但大规模生产里用 **vLLM / SGLang（BF16/FP8）做异步 rollout、FSDP / Megatron 做训练** 时，会出现两个经典工程问题：
1. **精度失配**：同一套权重、同一段文本，推理引擎算出的 $\log \pi_{\text{rollout}}$ 和训练引擎重算的 $\log \pi_{\text{train}}$ 往往并不相等（量化误差、RoPE/Attention kernel 差异、MoE 路由边界抖动）。如果直接忽略采样时的真实分布，相当于用错的重要性权重在更新。
2. **异步陈旧度（Staleness）**：推理侧还在用 2–4 步前的旧权重吐数据，训练侧已经往前走了好几步，真实分布漂移更大。

工业界（verl / AReal / Kimi）常用的修正是 **TIS（Truncated Importance Sampling，截断重要性采样）**：把推理侧顺手返回的 `rollout_log_prob` 带进 DataProto，给策略梯度乘上截断修正因子 $\min\!\left(\frac{\pi_{\text{train}}}{\pi_{\text{rollout}}},\, C\right)$（通常 $C \in [2, 5]$），既纠正偏差，又防止单个数值毛刺炸掉梯度。下面用滑块看精度失配（标准差 `σ`）变大时，直接训练 vs TIS 修正的权重爆炸比例：

```python
import math, random

def mismatch_curve(sigma):
    rng = random.Random(42)
    raw_ratios = [math.exp(rng.gauss(0.0, sigma)) for _ in range(400)]
    raw_ratios.sort()
    # 展示 400 个 token 按分位排布的比率：原始 π_train/π_rollout vs TIS 截断（C=2.0）
    raw_pts = [(k, round(min(raw_ratios[k], 6.0), 3)) for k in range(0, 400, 8)]
    tis_pts = [(k, round(min(raw_ratios[k], 2.0), 3)) for k in range(0, 400, 8)]
    over2 = sum(r > 2.0 for r in raw_ratios) / len(raw_ratios)
    return ({"原始比率 (capped@6 显示)": raw_pts, "TIS 截断权重 (C=2.0)": tis_pts},
            f"log_prob 失配 σ={sigma:.2f}：超过 2 倍的极端 token 占 {over2:.1%}（无 TIS 时这些点会主导梯度）")

ss.sweep(mismatch_curve, [0.05, 0.15, 0.30, 0.50, 0.80], param="失配 σ",
         title="训推 log_prob 失配越大，原始重要性比率尾部越陡，TIS 截断防止梯度爆炸", x="token 排序分位", y="修正权重", start=0.30)
ss.note("读结果要点：拖动失配 σ 滑块——当 σ ≥ 0.30 时，原始比率最右侧尾部急剧翘起（>2x 甚至 >6x），极少数毛刺 token 就会炸毁整步梯度；TIS 把修正权重硬封顶在 C=2.0 守住了稳定性。")
```

> 思考：既然 MoE 模型在推理和训练间更容易出现路由不一致（失配 `σ` 更大），把 TIS 截断和第 4 课的 GSPO 序列级比率结合起来，各解决什么问题？

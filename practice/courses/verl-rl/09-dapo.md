# 9 从 GRPO 到 DAPO：四个改动各治什么病
<!-- minutes: 45 -->
<!-- know: DAPO, clip-higher, 动态采样 dynamic sampling, token 级损失, 超长惩罚 overlong penalty, 熵塌缩, 退化组, 长度偏差 -->
<!-- gpu: optional -->

DAPO（ByteDance Seed，2025）在 GRPO 上做了四个改动，每个都对应前面课里亲眼见过的一个问题：

| 改动 | 治什么（在哪课见过） | verl 配置 |
|---|---|---|
| **clip-higher**：上界 ε_high 放宽到 0.28 | 熵塌缩：低概率 token 涨不上去（第 4、5、8 课） | `actor.clip_ratio_low=0.2`、`actor.clip_ratio_high=0.28` |
| **动态采样**：丢掉全对 / 全错的组，补采到够数 | 退化组没有梯度（第 2、3 课） | `algorithm.filter_groups.enable=True`、`metric=acc` |
| **token 级损失**：所有 token 一起平均 | 长度偏差：长的错回答单 token 惩罚小（第 4 课） | `actor.loss_agg_mode=token-mean` |
| **超长惩罚**：接近上限时线性扣分 | 截断回答白给 0 分（第 2 课） | `reward.reward_manager.name=dapo`、`reward.reward_kwargs.overlong_buffer_cfg.*` |

另外 DAPO 去掉了 KL（`use_kl_loss=False`、`use_kl_in_reward=False`）：长推理训练里模型本来就要离初始模型很远。

## clip-higher：低概率 token 的上涨空间
PPO-clip 限制的是**比率** r = π_θ/π_old。对一个 π_old=0.9 的 token，r≤1.2 意味着它最多涨到 1.0（已经封顶）；对一个 π_old=0.01 的 token，r≤1.2 意味着它一次最多涨到 0.012——好回答里那些「意外」的低概率 token，正是探索新解法的地方，却被裁得最狠。先在真实回答的 token 上看这个分布：

```python
import time, torch
import rl_lab as L
from verl.trainer.ppo import core_algos as C
ref = L.ref_model()
policy = L.load_model()
probs = L.problems("train", 4, seed=21)                       # 和第 4、5 课同一批题
ro = L.rollout_problems(policy, probs, n=4, max_new=256, temperature=1.0, seed=0)
R = torch.tensor(L.score(ro.texts, ro.gts))
M = ro.response_mask.bool()
old_lp = L.logprobs(policy, ro)
adv = C.compute_grpo_outcome_advantage(L.outcome_rewards(R, ro.response_mask.cpu()), ro.response_mask.cpu(), ro.index)[0].to(M.device)
p_old = old_lp.exp()
edges = [0, 0.01, 0.1, 0.5, 0.9, 1.01]
rows = []
for a, b in zip(edges, edges[1:]):
    sel = M & (p_old >= a) & (p_old < b)
    pos = sel & (adv > 0)
    rows.append([f"[{a:g}, {min(b, 1):g})", int(sel.sum()), int(pos.sum()), f"{p_old[pos].mean():.3f}" if pos.any() else "—",
                 f"{(p_old[pos] * 1.2).clamp(max=1).mean():.3f}" if pos.any() else "—", f"{(p_old[pos] * 1.28).clamp(max=1).mean():.3f}" if pos.any() else "—"])
ss.table(rows, cols=["π_old 区间", "token 数", "其中 A>0", "A>0 平均 π_old", "ε_high=0.2 时一次最多涨到", "ε_high=0.28 时一次最多涨到"],
         title=f"真实回答 {int(M.sum())} 个 token：按采样时的概率分桶")
ss.note("读结果要点：盯住前两行（π_old < 0.1）和最后一行（π_old ≥ 0.9）——高概率确定词本来就接近 1.0 涨不动，低概率分叉词才是探索新思路的关键，放宽 ε_high 正是为了给它们多留上涨空间。")
```

> 思考：A<0 的 token 不受 clip-higher 影响（下界还是 0.2）。为什么 DAPO 只放宽上界、不放宽下界？（提示：下界放宽，坏回答里的 token 概率可以被压到接近 0。）

下面在这批数据上同一个初始模型分别用 ε_high=0.2 和 0.28 各更新 4 次（lr=1e-6，同第 4 课），看低概率 token 被裁的比例和熵（约 40 秒）：

```python
cols = ["clip_ratio_high", "轮", "pg_clipfrac", "A>0 且 π_old<0.1 的 token 被裁比例", "A>0 且 π_old≥0.5 被裁比例", "熵"]
v = ss.table([], cols=cols, title="准备中")
rows, t0 = [], time.time()
low, high = M & (adv > 0) & (p_old < 0.1), M & (adv > 0) & (p_old >= 0.5)
for hi in (0.2, 0.28):
    policy.load_state_dict(ref.state_dict())
    opt = torch.optim.AdamW(policy.parameters(), lr=1e-6, weight_decay=0.0)
    for k in range(1, 5):
        cfg = L.actor_config(len(ro), clip_ratio_low=0.2, clip_ratio_high=hi)
        m = L.update_actor(policy, opt, ro, old_lp, adv, cfg)
        lp, ent = L.logprobs(policy, ro, entropy=True)
        r = (lp - old_lp).exp()
        rows.append([hi, k, f"{m['actor/pg_clipfrac']:.3f}", f"{(r[low] > 1 + hi).float().mean():.1%}", f"{(r[high] > 1 + hi).float().mean():.1%}", f"{ent[M].mean():.4f}"])
        v.update(rows=rows, cols=cols, title=f"ε_high={hi} · 第 {k}/4 轮 · {time.time() - t0:.0f}s")
    del opt
L.free()
first = {r[0]: r for r in rows if r[1] == 1}
last = {r[0]: r for r in rows if r[1] == 4}
ss.note(f"第 1 次更新后，A>0 的低概率 token 被裁比例：ε_high=0.2 时 {first[0.2][3]}，0.28 时 {first[0.28][3]}；高概率 token 只有 {first[0.2][4]} / {first[0.28][4]}。"
        f"4 次更新后的熵：{last[0.2][5]} vs {last[0.28][5]}。")
```

「被裁比例」是更新后比率已经超过 1+ε_high 的 token（下一次更新它们就没有梯度了）。低概率 token 的比率涨得最快，被裁的比例远高于高概率 token；把上界放到 0.28，第 1 次更新后被裁的低概率 token 少了一截。但只有 4 次更新、16 条回答，**熵看不出差别**——DAPO 论文里 clip-higher 防熵塌缩的效果是在几百步的训练上体现的，这里只能看到机制，看不到长期结果（本课末尾的云端格可以验证）。

## 动态采样：丢掉没有信号的组
退化组的优势全是 0，对梯度毫无贡献，却占着 batch 的位置。DAPO 的做法：采完先看每组的分数，标准差为 0 的组直接扔掉，再补采，直到凑够 `train_batch_size` 组有信号的。verl v1 的 replay buffer 里就是这一行判断：

```python
L.src("verl/trainer/ppo/v1/replay_buffer.py", lines=(310, 315), mark=("np.std(values)) == 0.0",), title="verl/trainer/ppo/v1/replay_buffer.py · 动态采样的判定")
```

下面用真实采样模拟：目标是凑够 4 个有信号的组，每次采 4 道新题 × 4 个回答，直到凑够为止（每批约 15 秒，最多 4 批）：

```python
target, got, batches, log = 4, [], 0, []
v = ss.table([], cols=["第几批", "这批的题", "每组分数", "保留的组", "累计保留"], title="动态采样 · 准备中")
t0 = time.time()
while len(got) < target and batches < 4:
    batches += 1
    pb = L.problems("train", 4, seed=500 + batches)
    rb = L.rollout_problems(policy, pb, n=4, max_new=256, temperature=1.0, seed=batches)
    sc = L.groups(rb.index, L.score(rb.texts, rb.gts))
    keep = [q for q, s in sc.items() if torch.tensor(s).std() > 0]
    got += keep
    log.append([batches, " ".join(sc), " | ".join(str([int(x) for x in s]) for s in sc.values()), " ".join(keep) or "（无）", len(got)])
    v.update(rows=log, cols=["第几批", "这批的题", "每组分数", "保留的组", "累计保留"], title=f"动态采样 · 第 {batches} 批 · {time.time() - t0:.0f}s")
n_all = 4 * batches
ss.kv({"采了多少组": n_all, "有信号（保留）的组": f"{len(got)}（{len(got) / n_all:.0%}）", "退化组（扔掉）": n_all - len(got),
       "生成开销": f"凑 {target} 组用了 {batches} 批，是不过滤时的 {batches}×"}, title="动态采样的代价")
ss.note("读结果要点：盯住「生成开销」与「保留比例」——动态采样用多倍 rollout 换来 batch 内 100% 有效梯度，但当模型过弱或过强时退化组激增，补采倍率会急剧拉长单步耗时。")
```

动态采样保证每个 batch 里**每条回答都在贡献梯度**，代价是生成量变成原来的几倍（模型越强或越弱，退化组越多，补采越多）。verl 用 `max_inflight_gen_batches` 控制最多同时补采几批。

> 思考：训练后期模型在训练集上大多全对，动态采样每步要补采很多批。除了补采，还有什么办法？（提示：课程式选题，把太简单的题从数据里去掉。）

## token 级损失：再看一次长度偏差
第 4 课在单批数据上看过 `loss_agg_mode` 的权重。这里只看 DAPO 最关心的那个比较：**答错的**回答里，长回答和短回答每个 token 受到的惩罚：

```python
W = {}
x = torch.zeros_like(old_lp, requires_grad=True)
for mode in ("seq-mean-token-mean", "token-mean"):
    W[mode] = torch.autograd.grad(C.agg_loss(loss_mat=x, loss_mask=ro.response_mask, loss_agg_mode=mode), x)[0]
wrong = [i for i in range(len(ro)) if R[i] == 0 and adv[i, 0] < 0]
s, l = min(wrong, key=lambda i: ro.lengths[i]), max(wrong, key=lambda i: ro.lengths[i])
ss.table([[mode, f"{W[mode][s, 0] * 1e4:.2f}", f"{W[mode][l, 0] * 1e4:.2f}", f"{W[mode][l, 0] / W[mode][s, 0]:.2f}"] for mode in W],
         cols=["loss_agg_mode", f"短的错回答（{int(ro.lengths[s])} token）单 token 权重 ×1e4", f"长的错回答（{int(ro.lengths[l])} token）单 token 权重 ×1e4", "长 / 短"],
         title="同样是答错，每个 token 被惩罚的力度")
ss.note("读结果要点：盯住最后一列「长 / 短」——seq-mean-token-mean 下比值远小于 1，意味着错答写得越长每个 token 挨打越轻；换成 token-mean 后比值严格为 1.00，堵住了靠写长逃避惩罚的漏洞。")
```

seq-mean-token-mean 下，长的错回答每个 token 的权重更小——「写长」能稀释惩罚；token-mean 下两者一样。

> 思考：如果一道难题的正确回答普遍比错误回答长（需要多步推导才能算对），换成 `token-mean` 后，长正确回答的整条总权重也变大了——这对鼓励模型做长思考是有利还是有弊？

## 超长惩罚：verl 的 DAPORewardManager
被截断的回答本来就是 0 分；超长惩罚再加一段**软惩罚**：设 `max_resp_len=L_max`、缓冲区长度 `L_buf`，长度超过 `L_max − L_buf` 后线性扣分，写满时扣满 `penalty_factor`。比如 `L_max=256, L_buf=64`，从 `192` token 进入「黄灯减速区」：写到 `224` token（超出一半缓冲区）温和扣 `0.5` 分，写满 `256` 才扣满 `1.0` 分——把原本「255 字免费、256 字断崖判 0」变成平滑提醒。下面把这批真实回答（上限 256）包成 DataProto，直接调 verl 的 `DAPORewardManager`：

```python
import numpy as np
from omegaconf import OmegaConf
from verl import DataProto
from verl.workers.reward_manager.dapo import DAPORewardManager
from verl.utils.reward_score import gsm8k as G
L.src("verl/workers/reward_manager/dapo.py", lines=(121, 132), mark=("expected_len", "exceed_len", "overlong_reward = "), title="verl/workers/reward_manager/dapo.py · 超长惩罚")
cpu = lambda t: t.detach().cpu()
data = DataProto.from_dict(tensors={"prompts": cpu(ro.input_ids[:, :ro.P]), "responses": cpu(ro.responses), "attention_mask": cpu(ro.attention_mask)},
                           non_tensors={"data_source": np.array(["openai/gsm8k"] * len(ro), dtype=object),
                                        "reward_model": np.array([{"ground_truth": g} for g in ro.gts], dtype=object)})
flex = lambda data_source, solution_str, ground_truth, extra_info=None: G.compute_score(solution_str, ground_truth, method="flexible")
def dapo_reward(buf, factor=1.0):
    rm = DAPORewardManager(L.tokenizer(), num_examine=0, compute_score=flex, max_resp_len=256,
                           overlong_buffer_cfg=OmegaConf.create({"enable": buf > 0, "len": max(buf, 1), "penalty_factor": factor, "log": True}))
    out = rm(data, return_dict=True)
    return out["reward_tensor"].sum(-1), out["reward_extra_info"]
base, _ = dapo_reward(0)
pen, info = dapo_reward(64)
mask_cpu = cpu(ro.response_mask)
a0 = C.compute_grpo_outcome_advantage(L.outcome_rewards(base, mask_cpu), mask_cpu, ro.index)[0][:, 0]
a1 = C.compute_grpo_outcome_advantage(L.outcome_rewards(pen, mask_cpu), mask_cpu, ro.index)[0][:, 0]
ss.table([[ro.index[i], int(ro.lengths[i]), "是" if ro.truncated[i] else "", f"{base[i]:.0f}", f"{info['overlong_reward'][i]:+.3f}", f"{pen[i]:+.3f}", f"{a0[i]:+.2f}", f"{a1[i]:+.2f}"]
          for i in range(len(ro))], cols=["题", "长度", "截断", "原始分数", "超长惩罚", "最终奖励", "GRPO 优势（不罚）", "GRPO 优势（罚）"],
         title="max_resp_len=256、overlong_buffer.len=64、penalty_factor=1.0：超过 192 token 开始扣分")
ss.note("读结果要点：对比最后两列 GRPO 优势——组内长度有差异时，超过 192 token 的冗长错答会被更重地压低；但如果全组都写满 256，扣分相同、优势依然归零。")
```

逐组看：
- **组内长度不同时**（q4530）：两个答错的短回答（136、148 token）没被扣分，优势从 −0.50 变成 −0.25；答错的 218 token 回答被扣 0.41，优势从 −0.50 变成 −0.93——同样是错，写得长的被罚得更重。
- **组内大家都写满时**（q5446 四个都截断在 256）：扣分完全一样，优势仍然全是 0——超长惩罚只在组内长度有差异时才产生信号。
- **答对但很长**（q658 那个 255 token 的对回答）：被扣了 0.98，最终奖励只剩 +0.02；但同组另外三个都截断、都扣满 1 分，组内排序没变，GRPO 标准化后优势仍是 +1.50。缓冲区相对上限太大时，惩罚几乎吃掉了答对的奖励，只是被组内标准化「救」了回来。

这就是超长惩罚的作用和副作用：它同时在教模型「别写太长」。

> 思考：DAPO 论文还提了一个**超长过滤**（被截断的回答不参与损失，`response_mask` 全置 0）。它和超长惩罚相比，在「不惩罚长推理」上谁更彻底？

## 改一个参数：overlong_buffer.len
同一批回答，只改缓冲区长度：

```python
rows = []
for buf in (0, 32, 64, 128):
    r, inf = dapo_reward(buf)
    a = C.compute_grpo_outcome_advantage(L.outcome_rewards(r, mask_cpu), mask_cpu, ro.index)[0][:, 0]
    rows.append([buf, 256 - buf if buf else "—", f"{sum(1 for x in inf.get('overlong', []) if x)}/{len(ro)}", f"{r.mean():+.3f}", f"{(a != 0).float().mean():.0%}",
                 f"{torch.corrcoef(torch.stack([a, ro.lengths.float().cpu()]))[0, 1]:+.2f}" if a.std() > 0 else "—"])
ss.table(rows, cols=["overlong_buffer.len", "从多长开始扣分", "被扣分的回答", "平均奖励", "优势不为 0 的回答", "优势和长度的相关"], title="同一批 16 条回答，只改缓冲区长度")
ss.note("读结果要点：盯住「优势和长度的相关」列——缓冲区越宽（0 → 128），被扣分的回答越多、优势与长度的负相关越强，模型被推着写短的力度也越大。")
```

**动手改一改**：
- 把上面循环里的 `dapo_reward(buf)` 改成 `dapo_reward(buf, factor=0.2)` → 预期：平均奖励降幅变小，即使答对的长回答也不会被扣掉几乎全部正确分 → 说明：`penalty_factor` 控制软惩罚与正确率分数的相对权重，不能大到盖过答对本身的收益。

> 思考：随着 `overlong_buffer.len` 从 0 放大到 128，「优势和长度的相关」越来越负。如果缓冲区设得过大（占到 `max_resp_len` 的一半），会对需要长思考的难题造成什么伤害？

## 云端：DAPO 配置训 60 步（可选）
和第 8 课的 GRPO 同样的数据和规模，换成 DAPO 的四个改动、去掉 KL。跑完把 `out/dapo_run.jsonl` 拉回来，用第 8 课的 `replay` 对照两条曲线（重点看 `actor/entropy` 是不是降得更慢、`training/filter_groups/evicted_samples` 每步扔掉多少）。

```python long cloud optional
import pathlib
import rl_lab as L
train, test = L.verl_parquet("train"), L.verl_parquet("test")
tag = pathlib.Path(L.__file__).parent / "step_tag.py"
STEPS = 60
cmd = f"""set -o pipefail; VERL_FILE_LOGGER_PATH=out/dapo_run.jsonl uv run --frozen --all-packages --extra vllm --extra fsdp python3 -m verl.trainer.main_ppo \\
 algorithm.adv_estimator=grpo algorithm.use_kl_in_reward=False \\
 algorithm.filter_groups.enable=True algorithm.filter_groups.metric=acc \\
 data.train_files={train} data.val_files={test} data.train_batch_size=64 data.max_prompt_length=512 data.max_response_length=512 \\
 data.filter_overlong_prompts=True data.truncation=error \\
 actor_rollout_ref.model.path={L.model_dir()} actor_rollout_ref.model.enable_gradient_checkpointing=True \\
 actor_rollout_ref.actor.optim.lr=1e-6 actor_rollout_ref.actor.ppo_mini_batch_size=16 actor_rollout_ref.actor.ppo_micro_batch_size_per_gpu=8 \\
 actor_rollout_ref.actor.use_kl_loss=False actor_rollout_ref.actor.entropy_coeff=0 \\
 actor_rollout_ref.actor.clip_ratio_low=0.2 actor_rollout_ref.actor.clip_ratio_high=0.28 actor_rollout_ref.actor.loss_agg_mode=token-mean \\
 actor_rollout_ref.rollout.name=vllm actor_rollout_ref.rollout.n=4 actor_rollout_ref.rollout.tensor_model_parallel_size=1 actor_rollout_ref.rollout.gpu_memory_utilization=0.5 \\
 actor_rollout_ref.rollout.log_prob_micro_batch_size_per_gpu=16 actor_rollout_ref.ref.log_prob_micro_batch_size_per_gpu=16 \\
 reward.reward_manager.name=dapo +reward.reward_kwargs.overlong_buffer_cfg.enable=True +reward.reward_kwargs.overlong_buffer_cfg.len=128 \\
 +reward.reward_kwargs.overlong_buffer_cfg.penalty_factor=1.0 +reward.reward_kwargs.overlong_buffer_cfg.log=False +reward.reward_kwargs.max_resp_len=512 \\
 trainer.logger='["console","file"]' trainer.project_name=verl_rl_course trainer.experiment_name=qwen05b_dapo_gsm8k \\
 trainer.rollout_data_dir=out/rollout_data_dapo trainer.n_gpus_per_node=1 trainer.nnodes=1 \\
 trainer.save_freq=-1 trainer.test_freq=10 trainer.val_before_train=True trainer.total_training_steps={STEPS} \\
 2>&1 | python3 -u {tag} {STEPS}"""
ss.train_live(cmd, title="verl DAPO · Qwen2.5-0.5B · GSM8K",
              metrics=("critic/score/mean", "actor/entropy", "actor/pg_clipfrac", "response_length/mean", "training/filter_groups/evicted_samples"))
ss.note("读结果要点：和第 8 课 GRPO 对照时重点看 actor/entropy（下降是否变缓）和 training/filter_groups/evicted_samples（每步扔掉了多少退化组）。")
```

> 思考：云端 DAPO 配置里同时设了 `algorithm.filter_groups.enable=True` 和 `actor.use_kl_loss=False`。如果训到第 50 步发现 `training/filter_groups/evicted_samples` 越来越高、每步耗时明显变慢，背后是什么原因？

## 对照与防坑
| 维度 | 原始 GRPO | Dr.GRPO | DAPO |
|---|---|---|---|
| 组内优势 | 减均值 ÷ 组内 std | 减均值（不除 std，去难度偏差） | 减均值 ÷ 组内 std（配合动态采样） |
| 损失聚合 | `seq-mean-token-mean`（有长度偏差） | `seq-mean-token-sum-norm`（固定常数分母） | `token-mean`（单 token 平权） |
| 裁剪上界 | 对称 `0.2 / 0.2` | 对称 `0.2 / 0.2` | 非对称 `clip-higher 0.2 / 0.28`（保探索） |
| 退化组 & 超长 | 不处理 | 不处理 | 动态采样丢退化组 + 超长软惩罚/过滤 |
| KL 约束 | 开 `use_kl_loss=True` | 可选 | 关闭（允许长推理远离初始分布） |

```python
ss.note("读图要点：低概率 token 的比率涨得最快、也被裁得最多，clip-higher 只给 A>0 这一侧放宽；动态采样用多倍生成换「每条回答都有梯度」；"
        "token-mean 让长短回答的单 token 惩罚一样；超长惩罚给接近上限的回答扣分，组内长度不同时长的回答优势更低，组内都写满时没有信号。")
ss.table([["clip_ratio_high 0.2 → 0.28", f"第 1 次更新后低概率 token 被裁比例 {first[0.2][3]} → {first[0.28][3]}；熵（4 次更新内看不出差别）", "上界放宽，好回答里的低概率 token 能涨更多"],
          ["filter_groups.enable False → True", "退化组 → 0、生成耗时 ↑、filter_groups/evicted_samples > 0", "标准差为 0 的组被扔掉并补采"],
          ["loss_agg_mode seq-mean-token-mean → token-mean", "长的错回答的单 token 惩罚 ↑", "每个 token 权重相同"],
          ["overlong_buffer.len 0 → 128", f"被扣分的回答 {rows[0][2]} → {rows[-1][2]}、平均奖励 {rows[0][3]} → {rows[-1][3]}、优势和长度的相关 {rows[0][5]} → {rows[-1][5]}", "超过 max_resp_len − len 开始线性扣分"],
          ["use_kl_loss True → False", "KL 到参考不再被约束", "长推理需要离初始模型很远"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="DAPO 设置 → 指标")
del policy
L.free()
```

> 思考：DAPO 的四个改动里，哪一个在 GSM8K + 0.5B 这种「回答短、模型弱」的设置下收益最大？哪一个几乎没用？说说你的理由，再用云端格验证。

# 5 KL 和熵：别跑太远，也别想得太死
<!-- minutes: 40 -->
<!-- know: KL 散度, 参考模型, k1 k2 k3 估计, low_var_kl, use_kl_in_reward, use_kl_loss, AdaptiveKLController, 熵, 熵塌缩, 熵爆炸, entropy_coeff -->

策略损失只管「好回答概率往上、坏回答往下」，不管模型整体变成什么样。两个兜底量：

- **KL(π_θ ‖ π_ref)**：当前策略离初始模型（参考模型，冻结）多远。太远说明模型可能找到了奖励漏洞，或者忘了原来的语言能力；
- **熵 H(π_θ)**：每个位置的下一个 token 分布有多「散」。熵塌缩到 0 = 模型只会一种写法，再也探索不到新答案；熵暴涨 = 胡言乱语。

verl 里 KL 有两个放法（二选一或都开）：

| 放法 | 开关 | 系数 | 默认估计 | 典型算法 |
|---|---|---|---|---|
| 放进奖励（每个 token 的奖励减 β·KL） | `algorithm.use_kl_in_reward=True` | `algorithm.kl_ctrl.kl_coef`（可 adaptive） | `algorithm.kl_penalty=kl`（k1） | PPO（InstructGPT 式） |
| 放进损失（actor loss 加 β·KL） | `actor_rollout_ref.actor.use_kl_loss=True` | `actor.kl_loss_coef` | `actor.kl_loss_type=low_var_kl`（k3） | GRPO |

## KL 只能估：k1 / k2 / k3
真正的 KL 要在每个位置对整个词表（15 万个 token）求和：`KL_t = Σ_v π_θ(v)·(log π_θ(v) − log π_ref(v))`。训练时只有被采到的那个 token 的两个 log 概率，于是用单样本估计（记 `x = log π_ref(y) − log π_θ(y)`，y 从 π_θ 采样）：

- **k1** = `−x`：无偏，但单个值可正可负，方差大；
- **k2** = `x²/2`：恒 ≥ 0，有偏，但它的梯度期望正好是 KL 的梯度；
- **k3** = `eˣ − x − 1`：无偏、恒 ≥ 0、方差小（verl 里叫 `low_var_kl`）。

代一个具体数就一目了然：假设某位置参考模型给词 y 的概率是 `π_ref = 0.4`，当前策略降到了 `π_θ = 0.2`，此时 `π_ref / π_θ = 2`、`x = log 2 ≈ +0.693`。算出来 **k1 = −0.693**（真实 KL 永不为负，单点 k1 却冒出负数，导致正负剧烈震荡）；**k2 ≈ +0.240**；**k3 = 2 − 0.693 − 1 = +0.307**（因为 `eˣ ≥ x + 1` 恒成立，k3 永远 ≥ 0，且在 π_θ 采样下 `E[eˣ − 1] = 0`，既无偏又大幅降低了方差）。

```python
import rl_lab as L
L.src("verl/trainer/ppo/core_algos.py", "kl_penalty_forward", mark=("kl\", \"k1", "mse", "low_var_kl", "kld = "), title="verl/trainer/ppo/core_algos.py · kl_penalty_forward")
```

先得有一个和参考模型不一样的策略：4 道题 × 4 个回答，lr=1e-5，**不加 KL**，同一批数据连续更新 5 次，每次看它离参考模型多远（约 50 秒）：

```python
import time, torch
from verl.trainer.ppo import core_algos as C
ref = L.ref_model()
policy = L.load_model()
probs = L.problems("train", 4, seed=21)                       # 和第 4 课同一批题：4 组里 3 组有对有错
ro = L.rollout_problems(policy, probs, n=4, max_new=256, temperature=1.0, seed=0)
R = torch.tensor(L.score(ro.texts, ro.gts))
mask = ro.response_mask
old_lp, ref_lp = L.logprobs(policy, ro), L.logprobs(ref, ro)
adv = C.compute_grpo_outcome_advantage(L.outcome_rewards(R, mask.cpu()), mask.cpu(), ro.index)[0].to(mask.device)
ss.table([[q, [int(x) for x in v]] for q, v in L.groups(ro.index, R.tolist()).items()], cols=["题", "4 个回答的分数"], title="训练用的这批回答")
COLS = ["设置", "轮", "pg_loss", "actor/kl_loss", "k3 KL 到参考（平均每 token）", "熵（平均每 token）", "grad_norm"]
def train(kl_coef=0.0, entropy_coeff=0.0, rounds=5, view=None, rows=None, label=""):
    policy.load_state_dict(ref.state_dict())
    opt = torch.optim.AdamW(policy.parameters(), lr=1e-5, weight_decay=0.0)
    t0 = time.time()
    for k in range(1, rounds + 1):
        m = L.update_actor(policy, opt, ro, old_lp, adv, L.actor_config(len(ro)), ref_lp=ref_lp if kl_coef else None, kl_coef=kl_coef, entropy_coeff=entropy_coeff)
        lp, ent = L.logprobs(policy, ro, entropy=True)
        k3 = (C.kl_penalty(lp, ref_lp, "k3") * mask).sum() / mask.sum()
        rows.append([label, k, f"{m['actor/pg_loss']:+.4f}", f"{m.get('actor/kl_loss', 0):.4f}", f"{k3:.4f}", f"{ent.sum() / mask.sum():.3f}", f"{m['actor/grad_norm']:.2f}"])
        view.update(rows=rows, cols=COLS, title=f"{label} · 第 {k}/{rounds} 轮 · {time.time() - t0:.0f}s")
    del opt
    L.free()
rows0 = []
v = ss.table([], cols=COLS, title="准备中")
train(0.0, view=v, rows=rows0, label="β=0（不加 KL）")
ss.note("读结果要点：盯住「k3 KL 到参考」和「熵」两列——不加 KL 且 lr=1e-5 连更 5 轮，模型会迅速漂离参考模型，这正好为我们下一步对比三种 KL 估计提供了漂移后的策略。")
```

> 思考：在上面 5 次不加 KL 的更新里，为什么第 1 轮开始前 KL 为 0，而越往后每轮新增的 KL 往往越快？如果把学习率降到 `1e-6`，KL 的增长量级会怎么变？

## 三个估计和真实 KL 对比
从漂移后的策略**重新采样**（KL 的期望是对 π_θ 采样取的），每个回答 token 处同时算：三个单样本估计、和对整个词表求和的真实 KL。

```python
fresh = L.rollout_problems(policy, probs, n=2, max_new=256, temperature=1.0, seed=7)
fm = fresh.response_mask.bool()
lp_p, lp_r = L.logprobs(policy, fresh), L.logprobs(ref, fresh)
exact = []
with torch.no_grad():
    for s in range(0, len(fresh), 2):
        rows = slice(s, s + 2)
        a = torch.log_softmax(L.response_logits(policy, fresh, rows), -1)
        b = torch.log_softmax(L.response_logits(ref, fresh, rows), -1)
        exact.append((a.exp() * (a - b)).sum(-1))
exact_full = torch.cat(exact) * fresh.response_mask
exact = exact_full[fm]
est = {k: C.kl_penalty(lp_p, lp_r, k)[fm] for k in ("k1", "k2", "k3")}
rows = [["真实 KL（全词表求和）", f"{exact.mean():.4f}", f"{exact.std():.4f}", "0%", "—"]]
for k, e in est.items():
    rows.append([f"{k}（verl kl_penalty='{k}'）", f"{e.mean():.4f}", f"{e.std():.4f}", f"{(e < 0).float().mean():.0%}", f"{torch.corrcoef(torch.stack([e, exact]))[0, 1]:.2f}"])
ss.table(rows, cols=["估计", "平均（每 token）", "标准差", "取负值的 token", "和真实 KL 的相关"], title=f"漂移后的策略重新采 {len(fresh)} 个回答、{int(fm.sum())} 个 token")
i = int(fresh.lengths.argmax())
n = int(fresh.lengths[i])
ex_i = exact_full[i, :n]
step = max(1, n // 80)
ss.line({"真实 KL": [[t, round(float(ex_i[t]), 4)] for t in range(0, n, step)],
         "k1": [[t, round(float(C.kl_penalty(lp_p, lp_r, 'k1')[i, t]), 4)] for t in range(0, n, step)],
         "k3": [[t, round(float(C.kl_penalty(lp_p, lp_r, 'k3')[i, t]), 4)] for t in range(0, n, step)]},
        title=f"第 {i} 条回答逐 token 的 KL（共 {n} 个 token）", x="token 位置", y="KL")
ss.note("读结果要点：盯住表格「取负值的 token」列和折线图——k1 有一半左右 token 取负值且剧烈上下震荡，k3 则恒 ≥ 0、标准差小且均值贴近全词表真实 KL。")
```

k1、k3 的平均都接近真实 KL（无偏，有限样本会有误差），k2 明显偏大（有偏）。k1 有大量负值，单个 token 的 k1 几乎不能用；k3 恒正、标准差小。这就是 GRPO 在损失里默认用 k3 的原因。

> 思考：k1 的平均值无偏，为什么还说它不适合放进损失？（提示：放进损失要对它求梯度。`∂k1/∂log π_θ = 1`，和这个 token 离参考模型远不远完全无关。）

## 梯度：放进损失时谁真的在拉回
放进损失后，KL 项对每个 token 的 log π_θ 求导，就是这个 token 被「拉回参考模型」的力度：

```python
x = lp_p.detach().clone().requires_grad_(True)
grads = {}
for k in ("k1", "k2", "k3", "k3+"):
    g = torch.autograd.grad((C.kl_penalty(x, lp_r, k) * fresh.response_mask).sum(), x)[0]
    grads[k] = g[fm]
d = (lp_p - lp_r)[fm]
rows = [[k, f"{g.mean():+.3f}", f"{g.std():.3f}", f"{torch.corrcoef(torch.stack([g, d]))[0, 1]:+.2f}" if g.std() > 0 else "—（常数）",
         {"k1": "恒为 1", "k2": "log π_θ − log π_ref", "k3": "1 − π_ref/π_θ", "k3+": "前向值用 k3，梯度用 k2（直通）"}[k]] for k, g in grads.items()]
ss.table(rows, cols=["kl_loss_type", "∂/∂logπ 平均", "标准差", "和 (log π_θ − log π_ref) 的相关", "梯度公式"], title="KL 项对每个 token 的梯度（真实 token）")
import math
def kl_grad_curve(beta):
    xs = [round(-1.5 + 0.1 * k, 2) for k in range(31)]  # Δ = log π_θ - log π_ref ∈ [-1.5, +1.5]
    k1_g = [(dx, round(beta * 1.0, 4)) for dx in xs]
    k2_g = [(dx, round(beta * dx, 4)) for dx in xs]
    k3_g = [(dx, round(beta * (1.0 - math.exp(-dx)), 4)) for dx in xs]
    return ({"k1 梯度 (β·1)": k1_g, "k2/k3+ 梯度 (β·Δ)": k2_g, "k3 梯度 (β·(1-e^-Δ))": k3_g},
            f"β={beta}：k1 永远是常数拉回；k2 线性拉回；k3 在 Δ<0（π_θ 低于 π_ref）时拉回力度指数级放大")
ss.sweep(kl_grad_curve, [0.001, 0.01, 0.05, 0.1, 0.5], param="β（kl_loss_coef）",
         title="拖滑块看不同 β 下，k1 / k2 / k3 对单个 token 的拉回梯度（Δ = log π_θ − log π_ref）", x="偏离度 Δ", y="梯度 ∂(β·KL)/∂logπ", start=0.05)
ss.note("读结果要点：盯住「和 (log π_θ − log π_ref) 的相关」列与滑块曲线——k1 梯度是平的常数线（跟偏离远近无关），k2 严格线性相关，k3 在负偏离时惩罚更陡。")
```

k1 的梯度恒为 1：对所有采到的 token 一视同仁往下压，和它们离参考模型多远无关；k2 / k3 的梯度才和「离得多远」挂钩。verl 的 `k3+` 是 `kl_penalty` 里的直通写法：数值显示 k3，反向用 k2 的梯度。

> 思考：放进**奖励**里时用 k1 没问题（PPO 默认就是 `kl_penalty=kl`）。为什么那里不需要对它求梯度？

## 放进奖励 vs 放进损失
放进奖励时，verl 的 `apply_kl_penalty` 把每个 token 的奖励改成 `score − β·KL`，然后再算优势。下面在真实数据上构造一个 DataProto 调它（β=0.1，为了看得清放大了 100 倍；GSM8K PPO 示例用 0.001）：

```python
from verl import DataProto
from verl.trainer.ppo.ray_trainer import apply_kl_penalty, compute_advantage
from verl.trainer.ppo.core_algos import FixedKLController
Rf = torch.tensor(L.score(fresh.texts, fresh.gts))
cpu = lambda t: t.detach().float().cpu()
def batch():
    return DataProto.from_dict(tensors={"token_level_scores": L.outcome_rewards(Rf, cpu(fresh.response_mask)), "old_log_probs": cpu(lp_p), "ref_log_prob": cpu(lp_r),
                                        "response_mask": cpu(fresh.response_mask)}, non_tensors={"uid": fresh.index})
L.src("verl/trainer/ppo/ray_trainer.py", "apply_kl_penalty", mark=("kl_penalty(", "token_level_scores - beta", "kl_ctrl.update"), max_lines=40)
b0 = batch(); b0.batch["token_level_rewards"] = b0.batch["token_level_scores"]
b1, km = apply_kl_penalty(batch(), FixedKLController(0.1), "kl")
a0 = compute_advantage(b0, "grpo").batch["advantages"]
a1 = compute_advantage(b1, "grpo").batch["advantages"]
m = cpu(fresh.response_mask)
tr = b1.batch["token_level_rewards"]
ss.table([[fresh.index[j], int(Rf[j]), int(fresh.lengths[j]), f"{(tr[j] * m[j]).sum():+.3f}", f"{L.seq_mean(a0, m)[j]:+.3f}", f"{L.seq_mean(a1, m)[j]:+.3f}"] for j in range(len(fresh))],
         cols=["题", "分数", "长度", "加 KL 后整条奖励 Σ(score − 0.1·k1)", "GRPO 优势（不加）", "GRPO 优势（KL 在奖励里）"],
         title=f"apply_kl_penalty：actor/reward_kl_penalty = {km['actor/reward_kl_penalty']:.4f}，coeff = {km['actor/reward_kl_penalty_coeff']}")
ss.note("读结果要点：对比最后两列——原来分数全相同、优势全为 0 的退化组，在把 KL 放进奖励后会出现非 0 优势，谁离参考模型更近谁就在组内胜出。")
```

两种放法的差别：
看最后一列：只要有退化组（上表里分数全是 0 的组），不加 KL 时它们的优势全是 0；KL 放进奖励后，组内谁的 KL 小谁的优势就高——没有任何答题信号，模型也在被往参考模型拉。

- **放进奖励**：KL 先变成奖励的一部分，再经过优势估计。对 GRPO 来说，整条回答的奖励是 Σ token 奖励，所以**同一组里 KL 大的回答优势变低**——它影响的是「哪个回答更好」的排序，而且会被组内标准化放大或抵消；对 PPO+GAE，KL 在每个 token 上，Critic 也要学着预测它。
- **放进损失**：KL 不参与优势，直接作为一个独立的正则项拉回每个 token，强度只由 `kl_loss_coef` 决定。GRPO 论文、DAPO 前的大部分 GRPO 配置都用这种放法；DAPO 干脆两个都关（`use_kl_loss=False`）。

> 思考：分数都是 0 的退化组，加 KL 进奖励后优势不再全是 0 了。这是好事还是坏事？

## 自适应 KL 系数：回放官方日志
`algorithm.kl_ctrl.type=adaptive` 时，系数按 `β ← β·(1 + clip(KL/target − 1, ±0.2)·batch_size/horizon)` 调整：KL 超过目标就加大惩罚，低于目标就放松。官方 GSM8K PPO 用的是固定系数 0.001。下面把官方日志里每一步真实的 `critic/kl` 喂给 verl 的 `AdaptiveKLController`，看**如果**当时开了自适应，β 会怎么走（只回放系数，不代表 KL 本身会怎么变）：

```python
import ref_runs as RR
from verl.trainer.ppo.core_algos import AdaptiveKLController
kl = RR.PPO_LOG["metrics"]["critic/kl"]
series = {}
for target in (0.05, 0.1, 0.2):
    c = AdaptiveKLController(init_kl_coef=0.001, target_kl=target, horizon=10000)
    pts = []
    for step, val in kl:
        pts.append([step, round(c.value * 1000, 4)])
        c.update(current_kl=val, n_steps=256)
    series[f"target_kl={target}"] = pts[::5]
ss.line({"官方日志 critic/kl": [[s, v] for s, v in kl[::5]]}, title=f"官方 GSM8K PPO：每步 KL（{RR.PPO_LOG['n_steps']} 步，固定 β=0.001）", x="step", y="KL")
ss.line(series, title="回放：同样的 KL 序列喂给 AdaptiveKLController，β（×1e-3）的轨迹", x="step", y="β × 1000")
ss.note("读结果要点：对照上下两张图——前期 KL 低于 target 时 β 缓慢下调；一旦 KL 突破 target_kl，β 立即拐头向上，且 target 越严（0.05）反弹越早越猛。")
```

KL 一开始是 0，低于任何目标，β 每步缩小；KL 越过目标后 β 开始上涨。target 越低，β 越早反弹、涨得越多。

> 思考：自适应控制器每一步最多改 `0.2·256/10000 ≈ 0.5%`。KL 突然暴涨时，它来得及刹车吗？

## 熵：哪些 token 在做选择
大多数位置的下一个 token 几乎是确定的（熵≈0：标点、公式里的数字），只有少数「分叉点」熵很高——用哪种解法、要不要再检查一遍。下面用参考模型在一条真实回答上算每个位置的熵，熵最高的 10% 高亮：

```python
_, ent0 = L.logprobs(ref, ro, entropy=True)
tok = L.tokenizer()
j = int((R == 1).nonzero()[0]) if (R == 1).any() else 0
nj = int(ro.lengths[j])
e = ent0[j, :nj]
thr = e.quantile(0.9)
ss.pieces([(tok.decode([t]), t, bool(e[q] >= thr)) for q, t in enumerate(ro.responses[j, :nj].tolist())],
          title=f"参考模型、第 {j} 条回答：熵最高的 10%（≥ {thr:.2f}）高亮；全部 token 平均熵 {e.mean():.3f}，中位数 {e.median():.3f}")
top = e.argsort(descending=True)[:10].tolist()
ss.table([[q, repr(tok.decode(ro.responses[j, max(0, q - 4):q].tolist())), repr(tok.decode([ro.responses[j, q].item()])), f"{e[q]:.2f}"] for q in sorted(top)],
         cols=["位置", "前文", "这个 token", "熵"], title="熵最高的 10 个位置")
ss.note("读结果要点：看平均熵与中位数的落差——绝大多数 token 的熵接近 0（确定性续写），真正决定推理走向的高熵分叉点只占极少数。")
```

> 思考：熵最高的 token 只占一小部分，却决定了回答走向。如果加熵奖励（`entropy_coeff > 0`）对所有 token 一视同仁地抬熵，会有什么副作用？

## 熵塌缩和熵爆炸：两条真实曲线
左边是官方 GSM8K PPO（lr=1e-6，435 步）的 `actor/entropy_loss`；右边是本机真实跑的两组 GRPO（第 6 课会细看），只有学习率不同：

```python
ent = RR.PPO_LOG["metrics"]["actor/entropy_loss"]
val = RR.PPO_LOG["metrics"]["val/test_score/openai/gsm8k"]
ss.line({"actor/entropy_loss": [[s, v] for s, v in ent[::3]], "验证集准确率": [[s, v] for s, v in val]}, title="官方 PPO：熵一路降、准确率一路涨", x="step", y="值")
runs = RR.LR_RUNS["runs"]
ss.line({f"{k} 熵": [[r["iter"], r["entropy"]] for r in v] for k, v in runs.items()} | {f"{k} 准确率": [[r["iter"], r["correct"]] for r in v] for k, v in runs.items()},
        title="本机 GRPO（4 题×4 回答/轮，12 轮）：lr=1e-5 的熵一路涨、准确率掉到 0", x="轮", y="值")
ss.note("读结果要点：对比两张图里熵与准确率的相关方向——左图是典型的熵塌缩（熵稳步跌向 0、短期涨分但长期失探索）；右图 lr=1e-5 是熵爆炸（熵失控飙升、准确率归零，说明策略已被打散）。")
```

两种失败：
- **塌缩**（官方 PPO 后期）：熵从 0.53 降到 0.06，模型几乎每个位置都只选一个 token。GSM8K 上准确率还在涨，但继续训练就探索不到新解法了——DAPO 的 clip-higher 就是为了缓解它；
- **爆炸**（本机 lr=1e-5）：一步走太大，概率分布被打乱，熵上升、回答越来越长、开始被截断，准确率归零。这不是「探索多」，是模型坏了。

> 思考：同样是熵异常，为什么「熵塌缩」时验证准确率往往还在涨，而「熵爆炸」时准确率立刻掉到 0？如果你在监控面板上看到熵连续 5 步快速上涨，第一步该排查哪个超参？

## 改一个参数：kl_loss_coef 和 entropy_coeff
从同一个初始模型、同一批数据出发，只改 KL 损失系数或熵系数，各更新 5 次（第一组就是上面 β=0 那次，直接复用；另外三组约 90 秒）：

```python
rows = list(rows0)
v = ss.table(rows, cols=COLS, title="准备中")
for label, kc, ec in (("β=0.1", 0.1, 0.0), ("β=1.0", 1.0, 0.0), ("entropy_coeff=0.01", 0.0, 0.01)):
    train(kc, ec, view=v, rows=rows, label=label)
final = {r[0]: r for r in rows if r[1] == 5}
ss.bars({k: float(r[4]) for k, r in final.items()}, title="5 次更新后到参考模型的 KL（k3，每 token）")
ss.bars({k: float(r[5]) for k, r in final.items()}, title="5 次更新后的熵（每 token）")
ss.note("读结果要点：盯住 β=1.0 和 entropy_coeff=0.01 两根柱子——β=1.0 把 KL 压得很低但 grad_norm 飙升淹没了答题信号；entropy_coeff=0.01 虽小却让每轮熵持续抬高。")
```

**动手改一改**：
- 把上面循环里的 `("β=0.1", 0.1, 0.0)` 改成 `("β=0.01", 0.01, 0.0)` → 预期：KL 明显小于 `β=0`，同时 `grad_norm` 不会像 `β=1.0` 那样剧烈跳升 → 说明：工业界 GRPO 常把 `kl_loss_coef` 设在 `0.001~0.01` 的温和区间，既拉住防跑偏又不压死答题梯度。

β=1 时第 2 轮的 grad_norm 一下跳到 20 以上：KL 项的梯度远大于策略梯度，这几步几乎全在「往回拉」，答题信号被淹没。entropy_coeff=0.01 看起来很小，但熵每轮都在涨——熵奖励对所有 token 一视同仁，正是上面思考题里说的副作用。

> 思考：在 `β=1.0` 时 `grad_norm` 飙升、策略梯度几乎被 KL 淹没。如果在长训练中既不想模型漂得太远，又不想 KL 压死答题信号，除了把 `kl_loss_coef` 调小，还可以怎么动态调整参考模型？

## 对照与防坑
- **选估算子**：放进损失时绝不要用 `k1`（梯度恒为 1），优先 `low_var_kl`（`k3`）或 `k3+`；放进奖励时 `k1` 即可（不对其求导）。
- **熵正则的坑**：给全部 token 加 `entropy_coeff` 很容易把本该确定的标点/数字也搅散，现代长推理 RL（如 DAPO）更倾向于设 `entropy_coeff=0`，改用 **clip-higher** 在高熵分叉点保探索。

```python
ss.note("读图要点：k1/k3 都是无偏估计，k3 恒正、方差小，所以损失里用 k3；放进奖励的 KL 会改变组内谁的优势更高，放进损失的 KL 是独立的拉回力；"
        f"同一批数据更新 5 次，β 从 0 到 1，KL 从 {final['β=0（不加 KL）'][4]} 降到 {final['β=1.0'][4]}。熵只集中在少数分叉 token 上，熵塌缩和熵爆炸是两种不同的失败。")
ss.table([["kl_loss_coef 0 → 1.0", f"k3 KL 到参考 ↓（{final['β=0（不加 KL）'][4]} → {final['β=1.0'][4]}）、grad_norm ↑", "损失里多了一个把每个 token 拉回参考模型的项"],
          ["kl_loss_type k1 → k3", "KL 梯度从常数变成和偏离程度相关", "k1 的梯度恒为 1"],
          ["use_kl_in_reward False → True", "退化组优势不再全 0、组内排序变化", "KL 变成奖励的一部分，参与优势估计"],
          ["kl_ctrl.type fixed → adaptive", "actor/reward_kl_penalty_coeff 随 KL 变化", "KL 高于 target 时加大 β"],
          ["entropy_coeff 0 → 0.01", f"熵 ↑（5 次后 {final['β=0（不加 KL）'][5]} → {final['entropy_coeff=0.01'][5]}）", "损失里减去 entropy_coeff × 熵，直接奖励更散的分布"],
          ["actor lr 1e-6 → 1e-5", "熵 ↑、截断率 ↑、准确率 → 0（本机实测）", "单步更新太大，分布被打乱"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="KL / 熵设置 → 指标")
del policy
L.free()
```

> 思考：DAPO 去掉了 KL 项（不怕跑远），但长时间 RL 的工作（如 ProRL）又把 KL 加了回来，并定期把参考模型重置为当前策略。KL 在长训练里到底在防什么？

## 前沿：On-Policy Distillation（OPD，在线蒸馏）
RLVR 只有整条回答末尾的一个 0/1 标量分（稀疏信号），整条回答 200 个 token 只能共用同一个优势；而传统白盒蒸馏（MiniMind 第 9 课）是在固定数据集上学老师（off-policy），推理时一旦自己写偏就容易滚雪球。

2025–2026 年后训练非常主流的融合方案是 **On-Policy Distillation（OPD）**：
1. 像 RL 一样，让**学生自己 rollout** 生成回答 $y \sim \pi_{\text{student}}(\cdot \mid x)$；
2. 拿一个更强的老师模型对学生自己写出的每个 token $y_t$ 算一次前向，得到逐 token 的对数概率差作为**稠密优势**：
   $$A_t^{\text{OPD}} = \log \pi_{\text{teacher}}(y_t \mid x, y_{<t}) - \log \pi_{\text{student}}(y_t \mid x, y_{<t})$$
3. 本质上等价于「在学生自己的采样分布上最小化反向 KL」——既避免了 off-policy 暴露偏差，又把信息密度从「整句 1 bit」提升到了「每个 token 都有方向和幅度」。

下面用一个 6-token 微型对照看稀疏 RLVR（整句同一标量优势）和 OPD（逐 token 指出哪一步写错）给梯度的差异：

```python
import math
tokens = ["设", "苹果", "=", "12", "+", "8"]
# 假设学生写错了第 4 个 token（把 12 写成了误算值），其余都对；老师只在出错位置给出极低概率
lp_student = [-0.2, -0.3, -0.1, -0.4, -0.2, -0.3]
lp_teacher = [-0.15, -0.25, -0.1, -3.5, -0.2, -0.25]
adv_rlvr = [-1.0] * len(tokens)                                      # 稀疏结果分：整句答错，6 个 token 全受同等惩罚
adv_opd = [round(t - s, 2) for t, s in zip(lp_teacher, lp_student)]  # OPD 稠密优势：精准定位到出错 token
ss.table([[tok, f"{s:.2f}", f"{t:.2f}", f"{ar:+.2f}", f"{ao:+.2f}"]
          for tok, s, t, ar, ao in zip(tokens, lp_student, lp_teacher, adv_rlvr, adv_opd)],
         cols=["token", "log π_student", "log π_teacher", "稀疏 RLVR 优势", "OPD 逐 token 优势"],
         title="稀疏 RLVR vs 在线蒸馏 OPD：同样答错一句，梯度精准度差一个量级")
ss.note("读结果要点：盯第 4 行「12」——稀疏 RLVR 把 6 个 token 全打成 -1.00，而 OPD 精准把 -3.10 的惩罚集中在出错的数字上，其余正确 token 几乎不受误伤。")
```

> 思考：OPD 信息密度这么高，为什么不能完全取代 RLVR？（提示：OPD 的上限受限于老师模型的能力，当你想让模型超越老师、学会新推理路径时谁来给信号？）

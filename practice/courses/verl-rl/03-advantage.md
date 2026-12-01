# 3 优势估计：这个回答比「平均水平」好多少
<!-- minutes: 40 -->
<!-- know: 策略梯度, 基线 baseline, 方差缩减, GAE 广义优势估计, GRPO, Dr.GRPO, RLOO, REINFORCE++, ReMax, 白化 whitening -->

策略梯度最朴素的形式是 `∇J = E[ R · ∇log π(回答) ]`：分数高的回答，把它的概率往上推。问题是方差极大——假设一道简单题 4 个回答得分 `[1, 1, 1, 0]`，不减基线时前 3 个对答各推 `+1`、错答是 `0`（不仅没被压低，整体还全往一个方向猛拉）；如果减掉组均值**基线** `b = 0.75`，优势变成 `A = R − b = [+0.25, +0.25, +0.25, −0.75]`，对错立刻拉开且步幅更稳。为什么减掉不依赖具体回答的 `b` 不会改期望？因为所有回答的概率之和恒为 1（`Σ π(y) = 1`），求导恒为 0，所以 `E[b · ∇log π(y)] = b · ∇(Σ π(y)) = 0`——整体更新方向完全无偏，但把大块均值噪声直接抵消掉了。

各种算法的区别，几乎全在 **b 怎么来**：

| 算法 | 基线 b | 需要什么 | verl 里的名字 |
|---|---|---|---|
| PPO + GAE | Critic 网络逐 token 预测的 V(s) | 训一个和策略一样大的价值网络 | `gae` |
| GRPO | 同一题 n 个回答的平均分，再除以组内标准差 | 每题采 n ≥ 2 个 | `grpo` |
| Dr.GRPO | 同上，但**不除**标准差 | 同上 | `grpo` + `norm_adv_by_std_in_grpo=False` |
| RLOO | 同一题**其他** n−1 个回答的平均分 | 每题采 n ≥ 2 个 | `rloo` |
| REINFORCE++ | 整个 batch 所有 token 一起白化（减均值除标准差） | 可以每题只采 1 个 | `reinforce_plus_plus` |
| REINFORCE++-baseline | 先减组内均值，再整个 batch 白化 | 每题 n ≥ 2 | `reinforce_plus_plus_baseline` |
| ReMax | 同一题**贪心解码**那个回答的分数 | 每题多跑一次贪心 | `remax` |

这一课在同一批真实回答上把它们全部手写一遍，再调 `verl/trainer/ppo/core_algos.py` 里对应的函数，逐个对照。

## 一批真实回答
4 道训练题 × 每题 6 个回答（温度 1.0），verl flexible 判分。ReMax 还需要每题一个贪心回答当基线。约 40 秒。

```python
import torch, numpy as np
import rl_lab as L
from verl.trainer.ppo import core_algos as C
policy = L.load_model()
probs = L.problems("train", 4, seed=5)
ro = L.rollout_problems(policy, probs, n=6, max_new=300, temperature=1.0, seed=0)
R = torch.tensor(L.score(ro.texts, ro.gts, "flexible"))
greedy = L.rollout_problems(policy, probs, n=1, max_new=300, temperature=0)
R_greedy = torch.tensor(L.score(greedy.texts, greedy.gts, "flexible"))
mask = ro.response_mask.cpu()
tlr = L.outcome_rewards(R, mask)                      # (B, T)：分数放在最后一个有效 token 上
ss.table([[q, [int(x) for x in v], int(R_greedy[k])] for k, (q, v) in enumerate(L.groups(ro.index, R.tolist()).items())],
         cols=["题", "6 个采样回答的分数", "贪心回答的分数（ReMax 基线）"], title=f"真实回答：生成 {ro.gen_s + greedy.gen_s:.0f}s，平均分 {R.mean():.2f}")
ss.note("读结果要点：先看每道题的 6 个采样分里有没有同时出现 0 和 1——全 0 或全 1 的题是退化组，后续分组基线算法会给它们 0 优势。")
```

> 思考：这 4 道题里，如果有题目 6 个采样全 0 分、贪心也是 0 分，前面表里的 6 种优势算法中哪些会给它 0 梯度，哪些还会给非 0 梯度？

## 手写六种基线，和 verl 逐个对照
结果奖励只在最后一个 token 上，γ=1 时每个 token 的回报都等于 R，所以这几种方法给同一个回答的每个 token 的优势都一样（REINFORCE++ 系列除外：它在**所有 token** 上一起白化，长回答的 token 多，权重就大）。

```python
from verl.trainer.config import AlgoConfig
from verl.utils.torch_functional import masked_whiten
idx = ro.index
groups = {k: [i for i in range(len(idx)) if idx[i] == k] for k in dict.fromkeys(idx)}
def per_group(fn):
    out = torch.zeros_like(R)
    for ids in groups.values():
        out[ids] = fn(R[ids])
    return out
def whiten_tokens(seq_values):                        # 广播到每个有效 token 后，按全部 token 一起减均值、除标准差（无偏方差）
    x = seq_values[:, None] * mask
    mean = (x * mask).sum() / mask.sum()
    var = (((x - mean) ** 2) * mask).sum() / mask.sum() * mask.sum() / (mask.sum() - 1)
    return (x - mean) / torch.sqrt(var + 1e-8) * mask
hand = {
    "GRPO": per_group(lambda r: (r - r.mean()) / (r.std() + 1e-6)),          # torch.std 默认无偏（除以 n−1），和 verl 一致
    "Dr.GRPO": per_group(lambda r: r - r.mean()),
    "RLOO": per_group(lambda r: r - (r.sum() - r) / (len(r) - 1)),            # 减掉「其他人」的平均分
    "REINFORCE++": whiten_tokens(R),
    "RF++-baseline": whiten_tokens(per_group(lambda r: r - r.mean())),
    "ReMax": R - R_greedy[[list(groups).index(k) for k in idx]],
}
cfg = AlgoConfig(gamma=1.0, lam=1.0)
verl_out = {
    "GRPO": C.compute_grpo_outcome_advantage(tlr, mask, idx)[0],
    "Dr.GRPO": C.compute_grpo_outcome_advantage(tlr, mask, idx, norm_adv_by_std_in_grpo=False)[0],
    "RLOO": C.get_adv_estimator_fn("rloo")(token_level_rewards=tlr, response_mask=mask, index=idx, config=cfg)[0],
    "REINFORCE++": C.get_adv_estimator_fn("reinforce_plus_plus")(token_level_rewards=tlr, response_mask=mask, config=cfg)[0],
    "RF++-baseline": C.get_adv_estimator_fn("reinforce_plus_plus_baseline")(token_level_rewards=tlr, response_mask=mask, index=idx, config=cfg)[0],
    "ReMax": C.get_adv_estimator_fn("remax")(token_level_rewards=tlr, reward_baselines=R_greedy[[list(groups).index(k) for k in idx]], response_mask=mask, config=cfg)[0],
}
check = []
for k in hand:
    h = hand[k] if hand[k].dim() == 2 else hand[k][:, None] * mask
    check.append([k, f"{(h - verl_out[k]).abs().max():.2e}", f"{L.seq_mean(verl_out[k], mask).abs().mean():.3f}"])
ss.table(check, cols=["方法", "手写 vs verl 最大差", "平均 |优势|"], title="手写实现和 core_algos 的结果对照（差在 1e-6 量级即一致）")
seq = {k: L.seq_mean(v, mask) for k, v in verl_out.items()}
rows = [[idx[i], int(R[i]), int(ro.lengths[i]), *[f"{seq[k][i]:+.2f}" for k in seq]] for i in range(len(R))]
ss.table(rows, cols=["题", "R", "长度", *seq.keys()], title="每个回答拿到的优势（verl 计算，按 token 平均）")
ss.note("读结果要点：先确认上表最大差在 1e-6 量级（手写与 verl 完全一致），再盯下表同题的 GRPO / Dr.GRPO / RLOO / REINFORCE++ 四列——退化组在分组算法里全为 0，在 REINFORCE++ 里却非 0。")
```

几个值得盯着看的地方：
- **GRPO vs RLOO**：符号总是一样，RLOO 的幅度不受组内标准差影响。RLOO 是无偏的（基线里不含自己）；GRPO 的基线含自己，相当于 RLOO 乘了一个 (n−1)/n 再除以标准差。
- **退化组**：GRPO / Dr.GRPO / RLOO 的退化组全是 0；REINFORCE++ 不分组，全对的题照样得到正优势、全错的题得到负优势——它把「这道题简单」也当成了信号。RF++-baseline 先减了组内均值，退化组本来是 0，但随后整批白化要减去全 batch 的 token 均值，所以退化组也会拿到一个不为 0 的小优势，符号由「其他组的 token 多数是正还是负」决定。
- **ReMax**：贪心回答答对了，采样回答答对也只有 0 分优势，答错是 −1；贪心答错了，采样答对就是 +1。
- **长错答 vs 短错答的白化权重（极简数字例子）**：假设 batch 里只有 3 条回答：长错答（400 token, `R=0`）、短错答（100 token, `R=0`）、对答（100 token, `R=1`），共 600 个 token。REINFORCE++ 在所有 600 个 token 上一起白化，均值被 400 个长错答 token 拉低到 `100/600 ≈ 0.167`（长错答占了 **66.7%** 的统计权重！）。算出来每个错答 token 的优势约 `−0.45`，对答每个 token 约 `+2.24`；但整条累加起来，长错答的总负优势（`400 × −0.45 = −180`）是短错答（`100 × −0.45 = −45`）的 **4 倍**——长错答被更猛地压低，同时它在统计量里压低了均值、顺带抬高了对答的每 token 正优势。

> 思考：REINFORCE++ 在所有 token 上白化。一个答错的 400 token 长回答和一个答错的 100 token 短回答，谁在白化统计量里占的分量大？这会让模型倾向于写长还是写短？

## Dr.GRPO：除以标准差会放大什么
GRPO 除以组内标准差，让每组优势的尺度一样。Dr.GRPO 论文指出这会引入**难度偏差**：**同样一个对答（R=1）和一个错答（R=0），光是同组其他回答变了，这一对的对错优势差就会跟着变**——
- `1/6 对`（极难，`[1,0,0,0,0,0]`，std=0.408）：GRPO 对错优势差 = `1 / 0.408 = 2.45`；
- `3/6 对`（中等，`[1,1,1,0,0,0]`，std=0.548）：GRPO 对错优势差 = `1 / 0.548 = 1.83`；
- `5/6 对`（极简，`[1,1,1,1,1,0]`，std=0.408）：GRPO 对错优势差又弹回 **`2.45`**！

也就是说，除以标准差把「极难（1/6）」和「极简（5/6）」的题同时放大，反而压低了最值得学的「中等难度（3/6）」题的权重。而 Dr.GRPO 不除标准差，无论同组其他回答怎么变，对答与错答的优势差永远恒等于 `1.0`。下面先用**构造的**分数组合看这个效应，再看真实数据：

```python
rows = []
for k in range(0, 7):
    r = torch.tensor([1.0] * k + [0.0] * (6 - k))                 # 构造：6 个回答里 k 个对
    g = (r - r.mean()) / (r.std() + 1e-6)
    rows.append([f"{k}/6", f"{r.std():.3f}", f"{g.max():+.2f}" if k else "—", f"{g.min():+.2f}" if k < 6 else "—",
                 f"{(r - r.mean()).max():+.2f}" if k else "—", f"{(r - r.mean()).min():+.2f}" if k < 6 else "—"])
ss.table(rows, cols=["答对几个（构造）", "组内标准差", "GRPO 对的优势", "GRPO 错的优势", "Dr.GRPO 对的优势", "Dr.GRPO 错的优势"],
         title="norm_adv_by_std_in_grpo：True（GRPO）vs False（Dr.GRPO）")
real = [[q, f"{R[ids].mean():.2f}", f"{R[ids].std():.3f}", f"{seq['GRPO'][ids].abs().max():.2f}", f"{seq['Dr.GRPO'][ids].abs().max():.2f}"] for q, ids in groups.items()]
ss.table(real, cols=["题（真实）", "组内正确率", "组内标准差", "GRPO 最大 |优势|", "Dr.GRPO 最大 |优势|"], title="同一批真实回答")
ss.note("读结果要点：盯住构造表的 1/6、3/6、5/6 三行——GRPO 下 1/6 和 5/6 的最大 |优势| 都超过 2.0，而 3/6 只有 0.91；Dr.GRPO 则平滑递减且对错之差恒为 1.0。")
```

**动手改一改**：
- 把上面代码里的 `6` 改成 `16`（`range(0, 17)`，`16 - k`）→ 预期：当 `1/16 对` 时，GRPO 少数派优势会被放大到 `+3.75`，而 `8/16 对` 只有 `+0.97` → 说明：组大小 `n` 越大，除以 std 带来的极端难度放大效应越剧烈。

> 思考：「太难的题（1/6 对）被加权更重」听起来是好事——难题信号更宝贵。Dr.GRPO 为什么还说它是偏差？（提示：标准差小也可能来自 6/6 中有 5 个对的「简单题」。）

## GAE：Critic 给每个 token 一个基线
想象你在解一道 10 步数学题，旁边坐着一位实时估胜率的解说员（Critic 网络，预测每个位置「从这里往后能拿多少分」V(s_t)）：写完第 3 步时他觉得你的胜率从 `0.4` 跳到了 `0.6`，这一步带来的「即时惊喜」就是单步 TD 误差 `δ_t = r_t + γ·V(s_{t+1}) − V(s_t)`（这里约 `+0.2`）。`γ` 控制「有多看重遥远的未来分数」（大模型推理通常设 `γ=1` 不打折），而 `λ` 控制「你有多信解说员的即时打分 vs 等交卷看最终对错」：GAE 把未来每步的惊喜按 (γλ) 衰减累加：`A_t = δ_t + γλ·δ_{t+1} + (γλ)²·δ_{t+2} + …`。

- λ = 1：`A_t = R − V(s_t)`，蒙特卡洛回报减基线，无偏、方差大；
- λ = 0：`A_t = δ_t`，只看一步，方差小、但完全依赖 Critic 准不准。

这里没有训好的 Critic，下面用一个**构造的**估值序列（从 0.2 线性升到 0.8，假装 Critic 读到后面越来越有把握），放在一个真实回答的长度和真实分数上，比较不同 λ 下每个 token 的优势。verl 的 `compute_gae_advantage_return` 最后还会对优势做一次 batch 白化，这里同时给出白化前的手写值。

```python
i = int(torch.nonzero(R == 1)[0]) if (R == 1).any() else 0
Ti = int(ro.lengths[i])
V = torch.zeros(1, mask.shape[1]); V[0, :Ti] = torch.linspace(0.2, 0.8, Ti)          # 构造的 Critic 估值
def gae(r, v, gamma, lam):
    adv, last = torch.zeros(Ti), 0.0
    for t in reversed(range(Ti)):
        nxt = v[t + 1] if t + 1 < Ti else 0.0
        last = r[t] + gamma * nxt - v[t] + gamma * lam * last
        adv[t] = last
    return adv
series, rows = {}, []
for lam in (0.0, 0.9, 0.95, 1.0):
    a = gae(tlr[i, :Ti], V[0, :Ti], 1.0, lam)
    va, _ = C.compute_gae_advantage_return(tlr[i:i + 1], V, mask[i:i + 1], gamma=1.0, lam=lam)
    hw = (a - a.mean()) / torch.sqrt(a.var() + 1e-8)                               # verl 末尾的 masked_whiten
    rows.append([lam, f"{a[0]:+.3f}", f"{a[Ti // 2]:+.3f}", f"{a[-1]:+.3f}", f"{(hw - va[0, :Ti]).abs().max():.1e}"])
    series[f"λ={lam}"] = [[t, round(float(x), 4)] for t, x in enumerate(a) if t % max(1, Ti // 60) == 0 or t == Ti - 1]
ss.line(series, title=f"GAE 优势沿 token 的分布（真实回答 {Ti} token、真实分数 R={int(R[i])}、构造的 Critic 估值）", x="token 位置", y="优势（白化前）")
ss.table(rows, cols=["λ", "第 1 个 token", "中间 token", "最后 token", "白化后 vs verl 最大差"], title="γ = 1")
ss.note("读结果要点：盯住 λ=1.0 与 λ=0.0 两条线——λ=1 时优势平滑覆盖整条回答（开头最大、末尾最小）；λ=0 时前面几乎贴着 0，只有最后一步拿到大的 TD 误差。")
```

λ=1 时每个位置的优势就是 `R − V(s_t)`：开头 Critic 估得低（0.2），优势大；越往后 Critic 越接近 R，优势越小。λ=0 时只有最后一个 token 有大的 TD 误差，前面每步只剩 `V(s_{t+1}) − V(s_t)` 这点小差值——信用几乎全分给了最后一步。

下面把整条链路压成 **4 个 token 的手算贯通表**（明确区分两个容易混的符号：**即时奖励 `r_t`** vs 下一课策略项里的 **概率比 `ratio_t = π_θ / π_old`**），再拖滑块看 λ 从 0 变到 1 时优势怎么从「集中在末尾」铺向「整条回答」：

```python
# 4-token 迷你贯通：即时奖励 r_t → Critic 估值 V_t → TD 误差 δ_t → GAE 优势 A_t → 策略项 ratio_t × A_t
r4 = [0.0, 0.0, 0.0, 1.0]         # 只在末尾发结果分 1.0（即时奖励 r_t）
v4 = [0.2, 0.4, 0.6, 0.8]         # Critic 预测「从这里往后还能拿多少分」
ratio4 = [1.0, 1.05, 0.95, 1.15]  # 下一课的主角：新旧策略概率比 π_θ / π_old（不是即时奖励！）
lam4, adv4, delta4 = 0.95, [0.0] * 4, [0.0] * 4
last = 0.0
for t in reversed(range(4)):
    nxt = v4[t + 1] if t + 1 < 4 else 0.0
    delta4[t] = r4[t] + nxt - v4[t]
    last = delta4[t] + lam4 * last
    adv4[t] = last
ss.table([[f"t={t}", f"{r4[t]:.1f}", f"{v4[t]:.2f}", f"{delta4[t]:+.2f}", f"{adv4[t]:+.3f}", f"{ratio4[t]:.2f}", f"{ratio4[t] * adv4[t]:+.3f}"] for t in range(4)],
         cols=["位置", "即时奖励 r_t", "Critic 估值 V_t", "TD 误差 δ_t", "GAE 优势 A_t", "概率比 ratio_t", "策略项 ratio×A"],
         title="一张表串通：r_t → V_t → δ_t → A_t → ratio_t × A_t（注意区分即时奖励 r_t 与概率比 ratio_t）")

def gae_curve(lam):
    a = gae(tlr[i, :Ti], V[0, :Ti], 1.0, lam)
    pts = [(t, round(float(a[t]), 4)) for t in range(0, Ti, max(1, Ti // 50))]
    if pts[-1][0] != Ti - 1:
        pts.append((Ti - 1, round(float(a[-1]), 4)))
    return ({"GAE 优势": pts}, f"第 1 个 token={a[0]:+.3f}，最后 token={a[-1]:+.3f}；λ 越小信用越集中在末尾")

ss.sweep(gae_curve, [0.0, 0.3, 0.6, 0.8, 0.9, 0.95, 1.0], param="λ", title="拖滑块看 λ 如何把信用从末尾分到整条回答", x="token 位置", y="优势 A_t", start=0.95)
ss.note("读结果要点：上表把即时奖励 r_t 和策略概率比 ratio_t 放在同一行——GAE 只用 r_t 和 Critic 估值 V_t 算出优势 A_t，再交给下一课乘以 ratio_t 构造策略损失。")
```

> 思考：Critic 刚初始化时估值是噪声。λ 越小，优势越依赖 Critic。所以 PPO 训练早期该用大 λ 还是小 λ？verl 的 GSM8K PPO 示例用的是 λ=1（第 8 课的日志里能看到）。

## 对照与防坑：六种优势估计横向对比
| 算法 | 基线 `b` | 是否需 Critic | 是否除组内 std | 退化组梯度 | 优势与局限 |
|---|---|---|---|---|---|
| **PPO + GAE** | Critic 预测的逐 token `V(s_t)` | 是（显存/算力翻倍） | 否（全 batch 白化） | 非 0（取决于 V 误差） | 信用分配最细，适合多轮/密集奖励；前期 Critic 不准会带偏 Actor |
| **GRPO** | 组内均值（含自己） | 否 | 是 | 0 | 省 Critic、实现简单；除 std 引入极难/极简题的难度偏差 |
| **Dr.GRPO** | 组内均值（含自己） | 否 | 否 | 0 | 消除难度偏差，对错差恒为 1；不除 std 时需注意学习率尺度 |
| **RLOO** | 组内其余 `n−1` 个均值 | 否 | 否 | 0 | 统计学严格无偏，不放大少数派；组太小（n=2）时方差偏大 |
| **REINFORCE++** | 全 batch token 均值 | 否 | 否（全 batch 白化） | 非 0 | 支持 `n=1`；但把题目难易混进信号，且长回答占更大白化权重 |
| **ReMax** | 同题贪心解码的分数 | 否 | 否 | 贪心=采样时为 0 | 只需一次贪心就能当基线；额外多一次 rollout 推理，且优势只取 {-1,0,+1} |

**过程奖励（PRM）与组内优势的关系**：GRPO 系列省掉 Critic 的代价，是整条回答共享同一个标量优势——如果前半段推理全对、最后一步抄错数字，整条轨迹都被统一压低。**过程奖励（PRM）**在每个推理步骤或工具调用处给出局部打分，再配合步级/组内基线，可以把粗粒度的「整条一个数」细化为「每步一个数」，在不训 Critic 的前提下缓解信用分配过粗的问题（工业界如多步数学/代码 Agent 常将结果分 + 步骤分结合）。

```python
ss.note("读图要点：所有方法的差别都在基线。分组方法（GRPO / Dr.GRPO / RLOO）在退化组上给 0，不分组的 REINFORCE++ 会把题目难度也当成信号；"
        "GRPO 除以标准差会放大「几乎全对 / 几乎全错」组里少数派的优势；GAE 的 λ 决定信用分给最后一步还是平均分给整条回答。")
ss.table([["norm_adv_by_std_in_grpo True → False", "少数派回答的 |优势|（例：1/6 对时 2.04 → 0.83）", "不再除以组内标准差"],
          ["adv_estimator grpo → rloo", "优势幅度、无偏性", "基线不含自己，幅度只和对错比例有关"],
          ["adv_estimator grpo → reinforce_plus_plus", "退化组的优势从 0 变成非 0", "不分组，按整个 batch 白化"],
          ["adv_estimator → remax", "需要额外一次贪心生成；优势只取 −1 / 0 / +1", "基线是贪心回答的分数"],
          ["GAE 的 λ 1 → 0", "优势在 token 上的分布：从「每个 token 都有」到「集中在最后」", "λ 控制 TD 误差往前传多远"],
          ["rollout.n（每题回答数）", "退化组比例、基线的噪声", "n 越大组内均值越准"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="优势估计设置 → 指标")
```

> 思考：GRPO 系列不需要 Critic，省了一个模型的显存和训练时间，代价是什么？什么任务里「每个 token 一个基线」比「整条回答一个基线」重要得多？（提示：想想多轮工具调用、每一轮都有中间奖励的任务。）

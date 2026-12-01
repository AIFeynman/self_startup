# 4 策略损失：比率、裁剪和聚合
<!-- minutes: 40 -->
<!-- know: 重要性比率 ratio, PPO-clip, dual-clip, clip_ratio_low/high, GSPO, CISPO, pg_clipfrac, ppo_kl, loss_agg_mode, 长度偏差 -->

有了优势 A，最直接的损失是 `−A · log π(token)`。但 RL 一批数据通常要更新好几次（`ppo_epochs`、多个 mini-batch），第二次更新时数据已经不是「当前策略」采出来的了。举个极简例子：旧策略给某个好词的概率是 `0.1`，更新一轮后新策略涨到了 `0.2`，拿旧策略采的样本估新策略收益时，权重就得乘以 `0.2 / 0.1 = 2.0` 来纠偏；但若新策略一口气拉到 `0.5`（比率 `5.0`），靠旧样本外推早已失真。PPO 的做法：

1. 用**重要性比率** `r = π_θ(token) / π_old(token)` 修正分布差异，目标变成 `r · A`；
2. **裁剪**：r 超出 `[1−ε, 1+ε]`（如 `[0.8, 1.2]`）且继续往「有利」方向走时立刻松油门（不再给梯度）——不让一批数据把策略推得太远。

## verl 的 PPO-clip 源码
先熟悉策略损失的几个核心超参，再对照源码：

| 参数 | 含义 | verl 默认 | 调大 / 调小的影响 |
|---|---|---|---|
| `clip_ratio_low` | 重要性比率裁剪下界 `1 − ε_low` | `0.2` | 调小：更保守、更多负优势 token 被裁；调大：允许更快压低坏 token |
| `clip_ratio_high` | 重要性比率裁剪上界 `1 + ε_high` | `0.2`（DAPO 用 `0.28`） | 调大（clip-higher）：给好回答里的低概率 token 更多上涨空间，缓解熵塌缩 |
| `clip_ratio_c` | dual-clip 封顶常数 `c`（仅 `A<0` 生效） | `3.0` | 调大或 `∞`：失去封顶保护，`A<0` 且 `r` 极大时梯度可能炸崩 |
| `loss_mode` | 策略损失形式 | `vanilla` | 可选 `gspo`（序列级比率，MoE 更稳）、`cispo`（裁权重不丢梯度） |
| `loss_agg_mode` | 逐 token 损失聚合成标量的方式 | `token-mean` | `seq-mean-token-mean` 会稀释长回答单 token 权重，引发长度偏差 |

verl 里这一步在 `verl/trainer/ppo/core_algos.py`，按 `actor_rollout_ref.actor.policy_loss.loss_mode` 选函数（`vanilla` 就是 PPO-clip + dual-clip）：

```python
import rl_lab as L
L.src("verl/trainer/ppo/core_algos.py", lines=(1336, 1369), mark=("ratio = torch.exp", "torch.clamp(", "torch.maximum", "clip_ratio_c", "torch.where", "agg_loss("),
      title="verl/trainer/ppo/core_algos.py · compute_policy_loss_vanilla（核心部分）")
```

> 思考：源码里先算 `ratio = exp(log_prob - old_log_prob)` 再裁剪到 `[1 - ε_low, 1 + ε_high]`，而不是直接裁剪 `log_prob - old_log_prob`。当 `ε = 0.2` 时，上涨 20%（`r=1.2`）和下跌 20%（`r=0.8`）对应的对数概率变化幅度对称吗？

## 真实的比率从哪来：同一批数据更新 4 次
4 道训练题 × 4 个回答，算出 `old_log_prob` 和 GRPO 优势后，用 lr=1e-6（官方 GSM8K PPO 示例的 actor 学习率）在这同一批数据上连续更新 4 次（相当于 `ppo_epochs=4`），每次更新后重算比率。表格每轮刷新（约 60 秒）。

```python
import time, torch
from verl.trainer.ppo import core_algos as C
policy = L.load_model()
probs = L.problems("train", 4, seed=21)
ro = L.rollout_problems(policy, probs, n=4, max_new=256, temperature=1.0, seed=0)
R = torch.tensor(L.score(ro.texts, ro.gts))
mask = ro.response_mask
old_lp = L.logprobs(policy, ro)
adv = C.compute_grpo_outcome_advantage(L.outcome_rewards(R, mask.cpu()), mask.cpu(), ro.index)[0].to(mask.device)
opt = torch.optim.AdamW(policy.parameters(), lr=1e-6, weight_decay=0.0)
cols = ["轮", "pg_loss", "pg_clipfrac", "ppo_kl", "更新后比率最小", "更新后比率最大", "更新后 |比率−1|>0.2 的 token", "grad_norm", "耗时"]
v = ss.table([], cols=cols, title=f"同一批 16 个回答（平均分 {R.mean():.2f}，退化组 {L.degenerate(ro.index, R.tolist())}/4）· 准备中")
rows, t0 = [], time.time()
for k in range(1, 5):
    cfg = L.actor_config(len(ro), rollout_n=4)
    m = L.update_actor(policy, opt, ro, old_lp, adv, cfg)
    lp = L.logprobs(policy, ro)
    r = torch.exp(lp - old_lp)[mask.bool()]
    rows.append([k, f"{m['actor/pg_loss']:+.4f}", f"{m['actor/pg_clipfrac']:.3f}", f"{m['actor/ppo_kl']:+.5f}", f"{r.min():.3f}", f"{r.max():.3f}",
                 f"{((r - 1).abs() > 0.2).float().mean():.1%}", f"{m['actor/grad_norm']:.2f}", f"{time.time() - t0:.0f}s"])
    v.update(rows=rows, cols=cols, title=f"同一批数据反复更新 · 第 {k}/4 轮 · {time.time() - t0:.0f}s")
ratio = torch.exp(lp - old_lp)
edges = [0, 0.5, 0.8, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2, 1.5, 2.0, 1e9]
rv = ratio[mask.bool()]
hist = {f"{a:g}–{b:g}" if b < 1e9 else f">{a:g}": int(((rv >= a) & (rv < b)).sum()) for a, b in zip(edges, edges[1:])}
ss.bars(hist, title=f"4 次更新后每个 token 的比率 π_θ/π_old 分布（共 {len(rv)} 个 token）", unit="个 token")
ss.note("读结果要点：盯住「pg_clipfrac」和柱状图尾部——第 1 轮参数未动时 clipfrac 必为 0，随后每轮策略漂移变大、出界 token 增多；但绝大多数 token 仍聚在 1.0 附近，少数极端 token 主导了尾部。")
```

表里的 `pg_clipfrac`、`ppo_kl` 都是**更新前**那一刻（用上一轮的参数）算的：第 1 轮参数还没动，比率全是 1，clipfrac 必然为 0、ppo_kl 为 0；之后每轮策略离 `π_old` 更远，被裁剪的 token 越来越多。大部分 token 的比率仍在 1 附近——一次 lr=1e-5 的更新对绝大多数 token 影响很小，少数 token 变化很大。

> 思考：verl 默认 `ppo_epochs=1`、`ppo_mini_batch_size` 等于整批时，比率永远是 1，裁剪根本不起作用。那裁剪什么时候才真的起作用？（提示：mini-batch 把一批拆成几份，第二份更新时策略已经被第一份改过了。）

## 手写 PPO-clip / dual-clip / GSPO / CISPO，和 verl 对照
在同一组真实的 `log_prob / old_log_prob / advantages` 上，手写四种损失，和 verl 的函数比较损失值和指标。

- **PPO-clip**：`max(−A·r, −A·clip(r, 1−ε_low, 1+ε_high))`，逐 token；
- **dual-clip**：A<0 时再和 `−A·c`（c=`clip_ratio_c`=3）取 min——比如常见词 `"the"` 落在错答里（`A=−1`）且新策略比率飙到 `r=5`，普通 PPO-clip 会给出 `+5` 的巨额惩罚把语言能力压崩，dual-clip 把它封顶在 `c=3`；
- **GSPO**：比率改成**整条回答**的几何平均 `s = exp(mean_t(log π_θ − log π_old))`，整条回答一起裁剪——哪怕 100 个词里有 1 个词因 MoE 路由抖动飙到 `r=3`，整条平均下来仍在 `1.01` 附近，不会被误伤；
- **CISPO**：不丢梯度，裁剪的是**权重**：`−sg(clip(r)) · A · log π_θ`（sg = 停止梯度）——比率出界时只把步幅封顶在 `1±ε`，仍保留 `log π_θ` 的更新方向。

```python
lp_d, old_d, A, M = lp.detach(), old_lp, adv, mask
eps_l, eps_h, c = 0.2, 0.2, 3.0
def token_mean(x):
    return (x * M).sum() / M.sum()
r = torch.exp((lp_d - old_d).clamp(-20, 20))
l1, l2 = -A * r, -A * r.clamp(1 - eps_l, 1 + eps_h)
clip1 = torch.maximum(l1, l2)
dual = torch.where(A < 0, torch.minimum(-A * c, clip1), clip1)
s = torch.exp(((lp_d - old_d) * M).sum(-1) / M.sum(-1)).unsqueeze(-1).expand_as(lp_d)
gspo_tok = torch.maximum(-A * s, -A * s.clamp(1 - eps_l, 1 + eps_h))
gspo = ((gspo_tok * M).sum(-1) / M.sum(-1)).mean()                                # seq-mean-token-mean
cispo = token_mean(-r.clamp(1 - eps_l, 1 + eps_h) * A * lp_d)
hand = {"PPO-clip（c=∞）": (token_mean(clip1), token_mean((l2 > l1).float())), "dual-clip（vanilla）": (token_mean(dual), token_mean((l2 > l1).float())),
        "GSPO": (gspo, token_mean((-A * s.clamp(1 - eps_l, 1 + eps_h) > -A * s).float())), "CISPO": (cispo, token_mean((r.clamp(1 - eps_l, 1 + eps_h) != r).float()))}
runs = {"PPO-clip（c=∞）": ("vanilla", "token-mean", dict(clip_ratio_c=1e9)), "dual-clip（vanilla）": ("vanilla", "token-mean", {}),
        "GSPO": ("gspo", "seq-mean-token-mean", {}), "CISPO": ("cispo", "token-mean", {})}
rows = []
for name, (mode, agg, extra) in runs.items():
    cfg = L.actor_config(len(ro), loss_mode=mode, loss_agg_mode=agg, **extra)
    vl, vm = C.get_policy_loss_fn(mode)(old_log_prob=old_d, log_prob=lp_d, advantages=A, response_mask=M, loss_agg_mode=agg, config=cfg)
    hl, hc = hand[name]
    rows.append([name, f"loss_mode={mode}", agg, f"{hl.item():+.5f}", f"{vl.item():+.5f}", f"{hc.item():.3f}", f"{vm['actor/pg_clipfrac']:.3f}", f"{vm['actor/pg_clipfrac_lower']:.3f}"])
ss.table(rows, cols=["方法", "verl 配置", "loss_agg_mode", "手写损失", "verl 损失", "手写 clipfrac", "verl pg_clipfrac", "verl pg_clipfrac_lower"],
         title="4 次更新后的真实比率上：手写 vs core_algos")
seq_r = s[:, 0]
ss.table([[ro.index[i], int(R[i]), int(ro.lengths[i]), f"{A[i, 0]:+.2f}", f"{ratio[i][M[i].bool()].min():.3f}", f"{ratio[i][M[i].bool()].max():.3f}", f"{seq_r[i]:.4f}",
           "被裁剪" if (seq_r[i] - 1).abs() > eps_h and (A[i, 0] * (seq_r[i] - 1)) > 0 else ""] for i in range(len(ro))],
         cols=["题", "R", "长度", "优势", "逐 token 比率最小", "逐 token 比率最大", "GSPO 序列比率 s", "GSPO"], title="逐 token 比率 vs 序列比率")
ss.note("读结果要点：先核对上表「手写损失」与「verl 损失」完全一致；再对比下表「逐 token 比率最大」与「GSPO 序列比率 s」——单 token 比率可飙到数倍，但整条几何平均几乎贴近 1，故 GSPO 裁剪极少触发。")
```

| 策略损失 | 比率粒度 | 裁剪后梯度 | 核心优势与工业界适用场景 |
|---|---|---|---|
| **PPO-clip** | 逐 token | 往有利方向出界时归 0 | 经典稳健，单卡/稠密模型默认首选 |
| **dual-clip** | 逐 token | `A<0` 且 `r>c` 时额外归 0 | 防止高频常见词在坏回答里被超大比率一步压崩 |
| **GSPO** | 整条序列几何平均 | 整条一起裁或一起留 | 抹平单 token 噪声，MoE 模型训推路由抖动时显著更稳 |
| **CISPO** | 逐 token（`detach` 权重） | 永不归 0，仅把权重封顶在 `1±ε` | 训推分离 / off-policy 比率偏离大时不丢有效学习信号 |

GSPO 把整条回答几百个 token 的 log 比率取平均，单个 token 比率再极端，平均下来也很接近 1，所以 GSPO 的 clipfrac 通常比逐 token 小得多——要么整条被裁、要么整条不裁。这一批里逐 token 比率最大到了十几，但序列比率都还在 [0.8, 1.2] 里，GSPO 一条都没裁。CISPO 的损失值量级和其他三种不同（乘的是 log π 而不是 π），只看梯度方向就行。

> 思考：MoE 模型上，同一个 token 训练时和推理时可能被路由到不同专家，逐 token 比率噪声很大。GSPO 为什么在这种情况下更稳？

## 裁剪到底丢掉了谁的梯度
裁剪「起作用」的方式是让 `∂loss/∂log π` 变成 0。下面直接对 log_prob 求导，看每种方法下多少 token 的梯度被丢掉，按「优势正负 × 比率在哪一侧」分开统计（真实数据）：

```python
def grads(mode, agg, **extra):
    x = lp_d.clone().requires_grad_(True)
    cfg = L.actor_config(len(ro), loss_mode=mode, loss_agg_mode=agg, **extra)
    loss, _ = C.get_policy_loss_fn(mode)(old_log_prob=old_d, log_prob=x, advantages=A, response_mask=M, loss_agg_mode=agg, config=cfg)
    return torch.autograd.grad(loss, x)[0]
G = {name: grads(mode, agg, **extra) for name, (mode, agg, extra) in runs.items()}
cells = {"A>0 且 r>1.2（想继续推高）": (A > 0) & (r > 1.2), "A>0 且 r<0.8": (A > 0) & (r < 0.8), "A<0 且 r<0.8（想继续压低）": (A < 0) & (r < 0.8),
         "A<0 且 r>1.2": (A < 0) & (r > 1.2), "其他（比率在区间内）": (A != 0) & ((r - 1).abs() <= 0.2)}
rows = []
for cell, sel in cells.items():
    sel = sel & M.bool()
    n = int(sel.sum())
    rows.append([cell, n, *[f"{(G[k][sel] == 0).float().mean():.0%}" if n else "—" for k in G]])
ss.table(rows, cols=["token 类别（真实）", "token 数", *[f"{k} 梯度为 0 的比例" for k in G]], title="对 log_prob 求导：裁剪丢掉的是哪些 token")
ss.note("读结果要点：盯住「A>0 且 r>1.2」与「A<0 且 r<0.8」两行——PPO-clip 在这两行把 100% 梯度清零（防止贪多走远），而 CISPO 在所有行里都是 0%（一个梯度都不丢）。")
```

PPO-clip 只在「已经往有利方向走出区间」的 token 上丢梯度（A>0 且 r>1+ε、A<0 且 r<1−ε）；另外两种出界（A>0 但 r 被压低了）它照样给梯度，把策略拉回来。CISPO 一个梯度都不丢，只是把这些 token 的权重封顶在 1±ε。GSPO 是整条回答一起丢——这批没有序列比率出界，所以它那一列全是 0%。

dual-clip 在真实数据里几乎看不到（需要 A<0 且 r>3）。下面用**构造的**比率值单独看一个 token 的损失和梯度：

```python
rows = []
for a in (1.0, -1.0):
    for rv0 in (0.5, 0.8, 1.0, 1.2, 1.5, 3.0, 5.0):
        out = []
        for mode, extra in (("vanilla", dict(clip_ratio_c=1e9)), ("vanilla", {}), ("cispo", {})):
            x = torch.tensor([[float(torch.log(torch.tensor(rv0)))]], requires_grad=True)      # 构造：old_log_prob = 0，log_prob = log r
            cfg = L.actor_config(1, loss_mode=mode, **extra)
            loss, _ = C.get_policy_loss_fn(mode)(old_log_prob=torch.zeros(1, 1), log_prob=x, advantages=torch.tensor([[a]]), response_mask=torch.ones(1, 1), config=cfg)
            out += [f"{loss.item():+.2f}", f"{torch.autograd.grad(loss, x)[0].item():+.2f}"]
        rows.append([f"{a:+.0f}", rv0, *out])
ss.table(rows, cols=["A（构造）", "r（构造）", "PPO-clip 损失", "PPO-clip ∂/∂logπ", "dual-clip 损失", "dual-clip ∂/∂logπ", "CISPO 损失", "CISPO ∂/∂logπ"],
         title="单个 token 的损失和梯度（ε=0.2，c=3；构造的比率）")
ss.note("读结果要点：盯最后一行 A=-1, r=5.0——PPO-clip 给出高达 +5.00 的惩罚梯度（极易把常见词压崩），而 dual-clip 把损失封顶在 +3.00、梯度清零。")
```

看 A=−1、r=5 这一行：PPO-clip 的损失是 +5，而且梯度 +5——一个本来就被采到概率涨了 5 倍的坏 token，会被很大的梯度往下压，一步就可能压崩。dual-clip 把这一行的损失封顶在 c=3、梯度变 0。

> 思考：A<0 且 r 很大，意味着「这个 token 当前策略很想选，但它出现在一个坏回答里」。为什么这种 token 的梯度大反而危险？（提示：它可能只是一个很常见的词，比如 "the"。）

## 改一个参数：ε 从 0.1 到 0.4
在同一组真实比率上只改裁剪范围（verl 的 `clip_ratio_low` / `clip_ratio_high`，注意它们的默认值是 0.2 而不是 None，只改 `clip_ratio` 不会生效）。最后一行是 DAPO 的 clip-higher：只放宽上界。

```python
rows = []
for lo, hi in ((0.1, 0.1), (0.2, 0.2), (0.3, 0.3), (0.4, 0.4), (0.2, 0.28)):
    cfg = L.actor_config(len(ro), clip_ratio_low=lo, clip_ratio_high=hi)
    x = lp_d.clone().requires_grad_(True)
    loss, m = C.compute_policy_loss_vanilla(old_log_prob=old_d, log_prob=x, advantages=A, response_mask=M, config=cfg)
    g = torch.autograd.grad(loss, x)[0]
    zero = ((g == 0) & M.bool() & (A != 0)).sum() / (M.bool() & (A != 0)).sum()
    up = ((g == 0) & M.bool() & (A > 0)).sum() / (M.bool() & (A > 0)).sum()
    rows.append([lo, hi, f"{loss.item():+.5f}", f"{m['actor/pg_clipfrac']:.3f}", f"{zero:.1%}", f"{up:.1%}", f"{g.abs().sum():.4f}"])
ss.table(rows, cols=["clip_ratio_low", "clip_ratio_high", "pg_loss", "pg_clipfrac", "梯度为 0 的 token（A≠0）", "其中 A>0 的 token 丢梯度比例", "总梯度大小 Σ|∂L/∂logπ|"],
         title="同一批真实比率，只改 ε")
ss.note("读结果要点：对照 (0.2, 0.2) 和最后一行 (0.2, 0.28)——clip-higher 只放宽上界，精准降低了「A>0 丢梯度比例」，让好回答里的低概率探索词有更多涨概率的空间。")
```

**动手改一改**：
- 在上面循环里多加一组 `(0.2, 0.5)` 或 `(0.05, 0.05)` → 预期：`(0.05, 0.05)` 时大部分出界 token 都被裁掉、总梯度锐减；`(0.2, 0.5)` 时 `A>0` 侧几乎不丢梯度 → 说明：`clip_ratio_high` 决定了策略往新解法探索的步幅上限。

ε 越小，被裁的 token 越多、总梯度越小——更新更保守。clip-higher（0.2 / 0.28）只减少了 A>0 那一侧被丢掉的梯度：让「好回答里概率还低的 token」有更多上涨空间，DAPO 用它对抗熵塌缩（第 9 课）。

下面用滑块直接看 **单个好 token（A = +1）的梯度大小 `|∂L/∂logπ|`** 随 `ratio` 的变化：拖动 `ε` 观察 PPO-clip 在 `ratio > 1+ε` 后梯度如何瞬间归零，而 CISPO（用 `detach()` 截断权重）如何把梯度封顶在 `1+ε` 而不归零：

```python
ratios = [round(0.4 + 0.05 * k, 2) for k in range(33)]  # 0.40 ~ 2.00

def grad_curve(eps):
    ppo_g, cispo_g = [], []
    for rv in ratios:
        # A = +1：PPO-clip 在 ratio > 1 + eps 时梯度为 0；CISPO 权重 clip 到 [1-eps, 1+eps] 后 detach，梯度为 min(max(r, 1-eps), 1+eps)
        g_ppo = 0.0 if rv > 1.0 + eps else rv
        g_cispo = min(max(rv, 1.0 - eps), 1.0 + eps)
        ppo_g.append((rv, round(g_ppo, 3)))
        cispo_g.append((rv, round(g_cispo, 3)))
    return ({"PPO-clip |∂L/∂logπ|": ppo_g, "CISPO |∂L/∂logπ| (detach 权重)": cispo_g},
            f"ε={eps:.2f}：ratio > {1+eps:.2f} 时 PPO-clip 梯度归零，CISPO 保持封顶斜率 {1+eps:.2f}")

ss.sweep(grad_curve, [0.05, 0.1, 0.2, 0.28, 0.4], param="ε", title="A=+1 时，PPO-clip vs CISPO 的策略梯度随 ratio 变化", x="概率比 ratio", y="|∂L/∂logπ|", start=0.2)
ss.note("读结果要点：拖动 ε 滑块观察 ratio = 1+ε 处的断崖——PPO-clip 跨过上界后梯度直接跌落到 0（硬截断），而 CISPO 只是把梯度封顶在水平线 1+ε 上（软封顶）。")
```

> 思考：ε 越大更新越激进，那为什么不干脆不裁剪？在什么样的设置下（ppo_epochs、mini-batch 数）不裁剪也没问题？

## loss_agg_mode：每条回答在损失里占多少分量
同一个逐 token 损失矩阵，聚合成一个数的方式不同，每条回答（以及它的每个 token）拿到的权重就不同。把 `agg_loss` 对 `loss_mat` 求导，就是每个 token 的权重；按回答加起来，就是每条回答的总权重：

```python
L.src("verl/trainer/ppo/core_algos.py", lines=(1170, 1202), mark=("token-mean", "seq-mean-token-sum", "seq-mean-token-mean", "loss_scale_factor"),
      title="verl/trainer/ppo/core_algos.py · agg_loss")
modes = ["token-mean", "seq-mean-token-mean", "seq-mean-token-sum", "seq-mean-token-sum-norm"]
W = {}
for mode in modes:
    x = torch.zeros_like(lp_d, requires_grad=True)
    W[mode] = torch.autograd.grad(C.agg_loss(loss_mat=x, loss_mask=M, loss_agg_mode=mode), x)[0]
order = ro.lengths.argsort().tolist()
rows = [[ro.index[i], int(ro.lengths[i]), int(R[i]), *[f"{W[k][i].sum():.4f}" for k in modes], *[f"{W[k][i][0] * 1e4:.1f}" for k in ("token-mean", "seq-mean-token-mean")]] for i in order]
ss.table(rows, cols=["题", "长度", "R", *[f"{k} 整条权重" for k in modes], "token-mean 单 token 权重×1e4", "seq-mean-token-mean 单 token 权重×1e4"],
         title="真实回答按长度排序：每条回答在策略损失里的权重")
ss.line({k: [[int(ro.lengths[i]), round(float(W[k][i].sum() / W[k].sum()), 4)] for i in order] for k in modes},
        title="每条回答的权重占比 vs 长度", x="回答长度（token）", y="权重占比")
ss.note("读结果要点：盯住 seq-mean-token-mean 那条水平线——每条回答权重恒等意味着长回答的单个 token 权重被严重稀释，长错答反而受罚轻；token-mean 与 seq-mean-token-sum-norm 则让整条权重与长度成正比，每个 token 平权。")
```

- `token-mean`（verl 默认、DAPO 推荐）：每个 token 一样重，长回答整条权重更大；
- `seq-mean-token-mean`（原始 GRPO 论文）：每条回答一样重，长回答里每个 token 被稀释——一个答错的长回答，每个 token 受到的惩罚比答错的短回答小，模型就有动力把错的回答写长。这就是 Dr.GRPO 和 DAPO 指出的**长度偏差**；
- `seq-mean-token-sum`：每条回答按 token 求和再平均，整条权重 ∝ 长度，和 token-mean 同比例但尺度大得多（相当于学习率乘了平均长度）；
- `seq-mean-token-sum-norm`（Dr.GRPO）：再除以一个常数（默认是 `response_length`），比例同 token-mean、尺度不随 batch 变化。

> 思考：token-mean 的分母是「这一批的总 token 数」，这批回答都很长时，每个 token 的权重就变小。Dr.GRPO 为什么坚持用一个**固定常数**做分母？

## 对照与防坑
- **配置陷阱**：verl 里 `clip_ratio_low` 和 `clip_ratio_high` 默认都是 `0.2`（不是 `None`），只改旧键 `clip_ratio` 不会覆盖它们，务必显式修改 `low`/`high`。
- **单步 on-policy 误区**：如果 `ppo_epochs=1` 且 `ppo_mini_batch_size == train_batch_size`，全步只有 1 次优化器更新，`ratio` 恒等于 1，裁剪根本不会触发；只有拆成多个 mini-batch 或多 epoch 时，裁剪和 GSPO/CISPO 的差异才会显现。

```python
ss.note("读图要点：比率只有在一批数据更新多次后才偏离 1，裁剪丢掉的是「已经往有利方向走出区间」的 token 梯度；dual-clip 只在 A<0、r>c 时生效；"
        "GSPO 用整条回答的平均比率，裁剪是整条进出；CISPO 不丢梯度只封顶权重；loss_agg_mode 决定长回答和短回答谁的分量更大。")
ss.table([["ppo_epochs 1 → 4（或 mini-batch 变多）", "pg_clipfrac ↑、ppo_kl ↑", "同一批数据多次更新，策略离采样时越来越远"],
          ["clip_ratio_low/high 0.2 → 0.1", "pg_clipfrac ↑、总梯度 ↓", "更多 token 被裁剪"],
          ["clip_ratio_high 0.2 → 0.28（clip-higher）", "A>0 一侧丢梯度的比例 ↓", "只放宽上界，好回答里的 token 能涨得更多"],
          ["clip_ratio_c 3 → ∞", "A<0、r>c 时的损失和梯度不再封顶", "去掉 dual-clip"],
          ["loss_mode vanilla → gspo", "pg_clipfrac 通常 ↓", "序列比率是几何平均，接近 1"],
          ["loss_mode vanilla → cispo", "梯度为 0 的 token 比例 → 0", "裁剪权重而不是丢梯度"],
          ["loss_agg_mode token-mean → seq-mean-token-mean", "长回答的单 token 权重 ↓、长度偏差", "每条回答权重相同"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="策略损失设置 → 指标")
L.free()
```

> 思考：这一课用 lr=1e-6、16 条回答，同一批数据更新 4 次后 pg_clipfrac 已经到 0.1 左右。真实训练（第 8 课官方 PPO）也是 lr=1e-6，但每批 256 条、`ppo_mini_batch_size=64`（一批拆成 4 份依次更新，每份数据只用一次），你觉得它的 `actor/pg_clipfrac` 大概是什么量级？去第 8 课的日志里验证（答案：约 0.003）。

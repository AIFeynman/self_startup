# 6 手写一个完整的 GRPO 训练循环
<!-- minutes: 45 -->
<!-- know: GRPO 训练循环, 固定验证集, 学习率, 训练崩溃, 训练指标, ppo_mini_batch_size -->

前几课的零件拼起来就是一轮 RL：

| 一轮里的步骤 | 本课手写 | verl `PPOTrainer._step_once` 里的计时名 |
|---|---|---|
| 1. 用当前策略给一批题各采 n 个回答 | `L.rollout_problems` | `gen` |
| 2. 判分 | `L.score`（verl gsm8k.compute_score） | `reward` |
| 3. 算采样时的 log 概率 π_old | `L.logprobs(policy)` | `old_log_prob` |
| 4. 算参考模型的 log 概率 | `L.logprobs(ref)` | `ref` |
| 5. 组内优势 | `compute_grpo_outcome_advantage` | `adv` |
| 6. 更新策略（PPO-clip + k3 KL 损失） | `L.update_actor` | `update_actor` |

另外还要一个**固定的验证集**：每隔几轮用贪心解码在同一批没见过的测试题上测一次。训练集上的平均分每轮换题、噪声很大，只有固定验证集的分数能比较前后。

开写代码前先厘清两个最容易混的批处理概念：**On-policy vs Off-policy** 与 **mini-batch vs micro-batch**。假设每步采出 64 条回答：如果整批只做 1 次优化器更新就扔掉，采样和更新用的是同一个策略（**on-policy**）；如果按 `ppo_mini_batch_size=16` 切成 4 份依次更新，从第 2 份起策略参数已被第 1 份改过，相当于拿「旧策略的草稿」更新当前策略，就进入了 **off-policy**（这就是为什么要存 `old_lp` 并做 PPO-clip）。而单卡显存一次塞不下 16 条时，再拆成 4 个 `micro_batch=4` 依次前向反向、累加梯度后统一更新 1 次——`micro_batch` 只省显存，数学上完全等价。

## 一轮的全部代码
```python
import time, torch
import rl_lab as L
from verl.trainer.ppo import core_algos as C
VAL = L.problems("test", 16, start=100)                       # 固定验证集：测试集第 100–115 题
def validate(model):
    ro = L.rollout_problems(model, VAL, n=1, max_new=256, temperature=0)
    return {"val/acc": sum(L.score(ro.texts, ro.gts)) / len(VAL), "val/format": sum(map(L.has_format, ro.texts)) / len(VAL),
            "val/len": float(ro.lengths.float().mean()), "val/truncated": float(ro.truncated.float().mean()), "val/s": ro.gen_s, "sample": ro.texts[0]}

def grpo_step(policy, ref, opt, it, n_q=4, n=4, max_new=200, kl_coef=0.001, seed=0):
    t = {}
    probs = L.problems("train", n_q, seed=seed * 1000 + it)
    with L.timer(t, "gen"):
        ro = L.rollout_problems(policy, probs, n=n, max_new=max_new, temperature=1.0, seed=seed * 1000 + it)
    with L.timer(t, "reward"):
        R = torch.tensor(L.score(ro.texts, ro.gts))
    mask = ro.response_mask
    with L.timer(t, "old_log_prob"):
        old_lp, ent = L.logprobs(policy, ro, entropy=True)
    with L.timer(t, "ref"):
        ref_lp = L.logprobs(ref, ro)
    with L.timer(t, "adv"):
        adv = C.compute_grpo_outcome_advantage(L.outcome_rewards(R, mask.cpu()), mask.cpu(), ro.index)[0].to(mask.device)
    with L.timer(t, "update_actor"):
        m = L.update_actor(policy, opt, ro, old_lp, adv, L.actor_config(len(ro), rollout_n=n), ref_lp=ref_lp, kl_coef=kl_coef)
    k3 = (C.kl_penalty(old_lp, ref_lp, "k3") * mask).sum() / mask.sum()
    return {"it": it, "score": float(R.mean()), "degenerate": L.degenerate(ro.index, R.tolist()), "pg_loss": m["actor/pg_loss"], "pg_clipfrac": m["actor/pg_clipfrac"],
            "kl_to_ref": float(k3), "entropy": float(ent.sum() / mask.sum()), "grad_norm": m["actor/grad_norm"], "resp_len": float(ro.lengths.float().mean()),
            "truncated": float(ro.truncated.float().mean()), **{f"t/{k}": v for k, v in t.items()}, "sample": ro.texts[0]}
ss.kv({"验证集": f"测试集第 100–115 题，共 {len(VAL)} 道，贪心解码，最长 256 token", "每轮训练数据": "训练集随机 4 题 × 每题 4 个回答，温度 1.0，最长 200 token",
       "更新": "每轮 1 次（ppo_mini_batch_size = 整批），PPO-clip ε=0.2，k3 KL 损失 β=0.001，grad clip 1.0"}, title="实验设置")
ss.note("读结果要点：每步训练随机抽 4 道新题（得分受题目难度波动影响），真正用来判断模型变强还是变弱的标尺是上面固定的 16 道贪心验证集。")
```

> 思考：在 `grpo_step` 里，`old_lp` 是在 `update_actor` 之前算好的。当每轮只更新 1 次（`ppo_epochs=1` 且 `mini_batch=整批`）时，第一次更新前 `policy` 的 `log_prob` 等于 `old_lp`，为什么框架依然坚持把 `old_lp` 单独存下来？

## 现场跑 4 轮：lr = 1e-5
先在训练前测一次验证集，然后跑 4 轮，每轮一行刷新指标、曲线，最后再测一次验证集（约 80 秒）。

```python
ref = L.ref_model()
policy = L.load_model()
opt = torch.optim.AdamW(policy.parameters(), lr=1e-5, weight_decay=0.0)
t0 = time.time()
v0 = validate(policy)
COLS = ["轮", "训练分数", "退化组", "pg_loss", "pg_clipfrac", "KL 到参考", "熵", "grad_norm", "平均长度", "截断率", "gen / 更新 秒"]
tv = ss.table([], cols=COLS, title=f"训练前验证集准确率 {v0['val/acc']:.0%} · 准备中")
cv = ss.line({}, title="训练曲线", x="轮", y="值")
hist = []
for it in range(1, 5):
    h = grpo_step(policy, ref, opt, it)
    hist.append(h)
    tv.update(rows=[[x["it"], f"{x['score']:.2f}", f"{x['degenerate']}/4", f"{x['pg_loss']:+.4f}", f"{x['pg_clipfrac']:.3f}", f"{x['kl_to_ref']:.4f}", f"{x['entropy']:.3f}",
                     f"{x['grad_norm']:.2f}", f"{x['resp_len']:.0f}", f"{x['truncated']:.0%}", f"{x['t/gen']:.0f} / {x['t/update_actor']:.1f}"] for x in hist],
              cols=COLS, title=f"lr=1e-5 · 第 {it}/4 轮 · {time.time() - t0:.0f}s")
    cv.update(series=[[k, [[x["it"], round(x[k], 4)] for x in hist]] for k in ("score", "kl_to_ref", "entropy")], title=f"训练曲线 · 第 {it}/4 轮", x="轮", y="值")
v1 = validate(policy)
ss.table([[k, f"{v0[k]:.2f}", f"{v1[k]:.2f}"] for k in ("val/acc", "val/format", "val/len", "val/truncated")], cols=["验证指标", "训练前", "4 轮后"],
         title=f"固定验证集（贪心）· 总耗时 {time.time() - t0:.0f}s")
ss.compare("训练前：验证集第 1 题", L.short(v0["sample"], 400), "4 轮后：同一题", L.short(v1["sample"], 400))
ss.note(f"4 轮后：验证准确率 {v0['val/acc']:.0%} → {v1['val/acc']:.0%}，平均长度 {v0['val/len']:.0f} → {v1['val/len']:.0f} token，"
        f"截断率 {v0['val/truncated']:.0%} → {v1['val/truncated']:.0%}；训练回答的截断率 {hist[0]['truncated']:.0%} → {hist[-1]['truncated']:.0%}。"
        "被截断的回答拿 0 分、拿负优势（第 2 课），几轮里最容易学到的就是「写短一点」。")
```

只跑 4 轮、每轮 16 个回答，训练分数的起伏主要是**换题**造成的（每轮 4 道新题，难度不同），不能当成进步或退步。要看的是 KL、熵、长度这些「模型变了多少」的量，和固定验证集。

**动手改一改**：
- 把上面第 3 行的 `lr=1e-5` 改成 `lr=1e-6` 再跑 4 轮 → 预期：`KL 到参考` 和 `熵` 都会稳得多，不再剧烈上跳 → 说明：小 batch 下梯度噪声大，学习率放大 10 倍极易把策略分布打散。
- 把 `grpo_step(policy, ref, opt, it)` 改成 `grpo_step(policy, ref, opt, it, kl_coef=0.1)` → 预期：`KL 到参考` 被显著压低，但模型回答风格也几乎不动 → 说明：KL 系数过大时正则项会压过答题梯度。

> 思考：每轮只有 4 道题，有的轮次 4 组里有 3 组是退化组，实际只有 4 个回答在产生梯度。真实训练里 `data.train_batch_size=256`、`rollout.n=5` 是在解决什么问题？

## 回放：lr = 1e-5 vs 1e-6，各 12 轮
现场跑 12 轮太久。下面是本机真实跑出来的两组记录（逐轮写进了 `lib/ref_runs.py`），除了学习率，其他完全相同：同一个种子、同样的抽题、同样的回答上限。逐轮回放，每轮刷新一次：

```python
import ref_runs as RR
runs = RR.LR_RUNS["runs"]
ss.note(RR.LR_RUNS["source"])
keys = [("correct", "训练正确率"), ("kl_to_ref", "KL 到参考"), ("entropy", "熵"), ("resp_len", "平均长度")]
cv = ss.line({}, title="回放", x="轮", y="值")
tv = ss.table([], cols=["轮", *[f"{lr} {name}" for lr in runs for _, name in keys[:3]]], title="回放")
n = len(next(iter(runs.values())))
for i in range(1, n + 1):
    cv.update(series=[[f"{lr} {name}", [[r["iter"], r[k]] for r in rs[:i]]] for lr, rs in runs.items() for k, name in keys[:3]], title=f"回放 · 第 {i}/{n} 轮", x="轮", y="值")
    tv.update(rows=[[runs["lr=1e-5"][j]["iter"], *[f"{rs[j][k]:.3f}" for rs in runs.values() for k, _ in keys[:3]]] for j in range(i)],
              cols=["轮", *[f"{lr} {name}" for lr in runs for _, name in keys[:3]]], title=f"回放 · 第 {i}/{n} 轮 · 0s（读记录）")
ss.line({f"{lr}": [[r["iter"], r["truncated"]] for r in rs] for lr, rs in runs.items()}, title="被截断的回答数（每轮 16 个回答里）", x="轮", y="个")
last = {lr: rs[-1] for lr, rs in runs.items()}
ss.compare("lr=1e-5 第 12 轮的一个回答", L.short(last["lr=1e-5"]["sample"], 400), "lr=1e-6 第 12 轮的一个回答", L.short(last["lr=1e-6"]["sample"], 400))
ss.note("读结果要点：盯住 KL、熵与截断数三条曲线——lr=1e-5 在第 4~6 轮 KL 和熵就已经起飞，比训练准确率彻底归零更早发出崩盘预警。")
```

lr=1e-5 的 KL 在 12 轮内涨到 0.4、熵翻了几倍、回答越来越长并被截断、准确率掉到 0——这是**训崩**，不是在学。lr=1e-6 的 KL 只到 0.01 量级，熵基本不变，12 轮还看不出准确率的趋势（16 个回答一轮，噪声太大）。

> 思考：只看训练分数，lr=1e-5 在前几轮和 lr=1e-6 差不多。哪个指标最早报警？早几轮？

## 对照与防坑
| 维度 | 本课 4 题×4 回答小循环 | 工业界 GRPO 实战 | 防坑要点 |
|---|---|---|---|
| 监控优先级 | 先看 KL / 熵 / 长度，再看固定验证集 | 同上，外加 `pg_clipfrac` / `grad_norm` / 退化组占比 | 切忌盯单步训练分数下结论（换题方差远大于单步增益） |
| 长度上限 | 200 token（极易触发截断惩罚） | 2048~32768 token（按任务推理深度定） | 上限过紧会逼出「强行写短」的假收敛 |
| 学习率与 Batch | `lr=1e-5` 12 轮即崩，`1e-6` 稳但慢 | `train_batch_size=256~1024`，`lr=5e-7~1e-6` | RL 阶段学习率通常比 SFT 小 1 个数量级，宁慢勿炸 |

```python
r5, r6 = runs["lr=1e-5"], runs["lr=1e-6"]
ss.note(f"读图要点：同样 12 轮，lr=1e-5 的 KL 到参考从 0 涨到 {r5[-1]['kl_to_ref']:.2f}、熵从 {r5[0]['entropy']:.2f} 到 {r5[-1]['entropy']:.2f}、截断 {r5[-1]['truncated']}/16；"
        f"lr=1e-6 的 KL 只到 {r6[-1]['kl_to_ref']:.3f}、熵 {r6[-1]['entropy']:.2f}。KL 和熵比训练分数更早、更稳定地告诉你模型在变坏。")
ss.table([["actor lr 1e-6 → 1e-5", f"KL 到参考 ↑（{r6[-1]['kl_to_ref']:.3f} → {r5[-1]['kl_to_ref']:.2f}）、熵 ↑、截断 ↑、准确率 → 0", "每步改动太大，分布被打乱"],
          ["每轮题数 / rollout.n ↑", "训练分数的噪声 ↓、退化组占比更稳定", "一批里样本多，平均更准"],
          ["kl_loss_coef ↑", "KL 到参考 ↓", "拉回参考模型的力度更大（第 5 课）"],
          ["验证集：固定 vs 每次随机", "前后可比性", "固定题目才能区分「模型变了」和「题目变了」"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="训练循环设置 → 指标")
del policy, opt
L.free()
```

> 思考：真实训练里 lr=1e-6 跑几百步才见效。如果你只有本机这种算力，能不能用更大的学习率加上更强的 KL、更小的 clip 来「加速」？可能出什么问题？

# 11 诊断清单：一条 RL 曲线不对劲，先看哪几个数
<!-- minutes: 30 -->
<!-- know: 训练诊断, 熵塌缩, 熵爆炸, KL 失控, 截断率, 退化组, 奖励作弊, grad_norm, pg_clipfrac -->

RL 训练出问题时，训练分数往往是**最后**一个反应的指标：它噪声大（每步换题）、还可能被判分器的漏洞骗（第 1、8 课）。前面 10 课里每一个失败，其实都更早地在别的指标上露过头。这一课把它们整理成一张清单，写成可以直接跑在日志上的检查函数，然后用三份真实记录检验它：官方 435 步 PPO、本机 lr=1e-5 和 lr=1e-6 两组 GRPO。

## 清单
先记住四种最常见崩坏的一句话直觉：**奖励作弊** = 训练分暴涨但固定验证不涨、原文在钻判分空子；**熵归零（塌缩）** = 每个位置都 99% 只选一个词，探索彻底锁死；**KL 爆炸** = 单步步幅过大把分布打散、模型开始胡言乱语；**长度坍缩** = 上限太紧或惩罚过重，模型只敢写极短废话逃避截断。下面把它们落到具体指标和阈值上：

| 症状 | 看哪个指标（verl 日志名） | 报警条件（本课用的阈值） | 常见原因 | 先改什么 |
|---|---|---|---|---|
| 熵塌缩 | `actor/entropy` | 降到初值的 20% 以下 | 只会一种写法，探索没了 | `clip_ratio_high` ↑（第 9 课）、`entropy_coeff` 小幅 ↑ |
| 熵爆炸 | `actor/entropy` | 涨到初值的 2 倍以上 | 学习率太大、分布被打乱 | `optim.lr` ↓、`grad_clip` ↓ |
| 离参考模型太远 | `actor/kl_loss`、`critic/kl` | > 0.1 | 漂移过快或奖励作弊 | `kl_loss_coef` ↑、lr ↓ |
| 截断太多 | `response_length/clip_ratio` | > 30% | 回答上限太短、或模型开始胡写 | `max_response_length` ↑、超长惩罚（第 9 课） |
| 没有梯度信号 | 退化组比例（`filter_groups/evicted_samples`） | > 50% | 题太难或太简单 | 动态采样、换题、`rollout.n` ↑ |
| 离策略太远 | `actor/pg_clipfrac`、`actor/ppo_kl` | clipfrac > 0.2 | mini-batch 太多、lr 太大 | `ppo_mini_batch_size` ↑、lr ↓ |
| 梯度尖峰 | `actor/grad_norm` | > 中位数的 5 倍 | 个别极端比率 / 长回答 | `grad_clip`、dual-clip（第 4 课） |
| 分数涨、验证不涨 | `critic/score/mean` vs `val-core/...` | 训练涨 > 0.2，验证涨 < 0.05 | 奖励作弊、只学了格式 | 看回答原文（`rollout_data_dir`）、修判分 |

> 思考：这张清单里的阈值都是经验值（如 KL > 0.1、截断 > 30%）。如果任务从 GSM8K（短答）切到 AIME 竞赛数学（长思维链 16k token），哪几条阈值最需要放宽，哪几条依然必须死守？

## 把清单写成函数
输入是「指标名 → [[step, 值], …]」——和 verl 的 FileLogger、第 8 课的回放函数同一种格式。每条规则返回第一次报警的步数：

```python
import statistics
import rl_lab as L
import ref_runs as RR
def first(series, cond):
    return next((s for s, v in series if cond(v)), None)
def diagnose(M, names):
    get = lambda key: M.get(names.get(key, key), [])
    out = []
    ent = get("entropy")
    if ent:
        e0 = ent[0][1]
        out.append(("熵塌缩", first(ent, lambda v: v < 0.2 * e0), f"初值 {e0:.3f} → 末值 {ent[-1][1]:.3f}"))
        out.append(("熵爆炸", first(ent, lambda v: v > 2 * e0), f"最大 {max(v for _, v in ent):.3f}"))
    kl = get("kl")
    if kl:
        out.append(("离参考模型太远（KL>0.1）", first(kl, lambda v: v > 0.1), f"末值 {kl[-1][1]:.3f}"))
    tr = get("clip_ratio")
    if tr:
        out.append(("截断太多（>30%）", first(tr, lambda v: v > 0.3), f"最大 {max(v for _, v in tr):.0%}"))
    dg = get("degenerate")
    if dg:
        out.append(("没有梯度信号（退化组>50%）", first(dg, lambda v: v > 0.5), f"平均 {statistics.mean(v for _, v in dg):.0%}"))
    cf = get("pg_clipfrac")
    if cf:
        out.append(("离策略太远（clipfrac>0.2）", first(cf, lambda v: v > 0.2), f"最大 {max(v for _, v in cf):.3f}"))
    gn = get("grad_norm")
    if len(gn) > 3:
        med = statistics.median(v for _, v in gn)
        out.append(("梯度尖峰（>5×中位数）", first(gn[1:], lambda v: v > 5 * med), f"中位数 {med:.2f}、最大 {max(v for _, v in gn):.2f}"))
    sc, va = get("score"), get("val")
    if sc and va:
        d_train, d_val = sc[-1][1] - sc[0][1], va[-1][1] - va[0][1]
        out.append(("分数涨、验证不涨", sc[-1][0] if d_train > 0.2 and d_val < 0.05 else None, f"训练 {d_train:+.2f}、验证 {d_val:+.2f}"))
    return out
def lr_run(rows):
    pick = lambda f: [[r["iter"], f(r)] for r in rows]
    return {"entropy": pick(lambda r: r["entropy"]), "kl": pick(lambda r: r["kl_to_ref"]), "clip_ratio": pick(lambda r: r["truncated"] / sum(map(len, r["groups"].values()))),
            "degenerate": pick(lambda r: r["degenerate_groups"] / len(r["groups"])), "pg_clipfrac": pick(lambda r: r["pg_clipfrac"]),
            "grad_norm": pick(lambda r: r["grad_norm"]), "score": pick(lambda r: r["correct"])}
PPO_NAMES = {"entropy": "actor/entropy_loss", "kl": "critic/kl", "pg_clipfrac": "actor/pg_clipfrac", "grad_norm": "actor/grad_norm",
             "score": "critic/score/mean", "val": "val/test_score/openai/gsm8k"}
runs = {"官方 PPO（435 步）": (RR.PPO_LOG["metrics"], PPO_NAMES), "本机 GRPO lr=1e-5（12 轮）": (lr_run(RR.LR_RUNS["runs"]["lr=1e-5"]), {}),
        "本机 GRPO lr=1e-6（12 轮）": (lr_run(RR.LR_RUNS["runs"]["lr=1e-6"]), {})}
report = {name: diagnose(M, names) for name, (M, names) in runs.items()}
rules = [r[0] for r in report["本机 GRPO lr=1e-5（12 轮）"]]
ss.table([[rule, *[next((f"第 {s} 步报警 · {d}" if s is not None else f"— · {d}") for r, s, d in rep if r == rule) if any(r == rule for r, _, _ in rep) else "无此指标"
                    for rep in report.values()]] for rule in dict.fromkeys(rules + [r[0] for rep in report.values() for r in rep])],
         cols=["检查项", *report.keys()], title="三份真实记录跑同一张清单")
ss.note("读结果要点：横向对比三列——官方 PPO 报的是后期熵塌缩与 KL 缓涨（能收敛但探索枯竭）；本机 lr=1e-5 报的是早期熵爆炸 + KL 越线（典型训崩）；lr=1e-6 仅报截断（上限偏短，本身未崩）。")
```

**动手改一改**：
- 把上面 `diagnose` 函数里的 `0.2 * e0` 改成 `0.3 * e0`，或把 `v > 0.1`（KL 报警线）改成 `v > 0.25` → 预期：官方 PPO 的熵塌缩报警步数会显著提前，而 KL 报警会消失 → 说明：诊断脚本的阈值必须结合任务长度和是否开启 KL 约束来定制，不能机械照搬。

> 思考：官方 PPO 的 KL 在第几步越过 0.1？那时验证集已经到多少了？KL 报警一定意味着训练出问题吗？

## 改一个参数：学习率让哪些检查先报警
两组本机 GRPO 只差学习率。把两组的关键指标画在一起，报警线画成水平线：

```python
r5, r6 = runs["本机 GRPO lr=1e-5（12 轮）"][0], runs["本机 GRPO lr=1e-6（12 轮）"][0]
n = len(r5["kl"])
ss.line({"lr=1e-5 KL": r5["kl"], "lr=1e-6 KL": r6["kl"], "KL 报警线 0.1": [[1, 0.1], [n, 0.1]]}, title="KL 到参考模型", x="轮", y="KL")
e0 = r5["entropy"][0][1]
ss.line({"lr=1e-5 熵": r5["entropy"], "lr=1e-6 熵": r6["entropy"], "熵爆炸线（2×初值）": [[1, 2 * e0], [n, 2 * e0]]}, title="熵", x="轮", y="熵")
ss.line({"lr=1e-5 截断比例": r5["clip_ratio"], "lr=1e-6 截断比例": r6["clip_ratio"], "截断报警线 30%": [[1, 0.3], [n, 0.3]]}, title="截断比例", x="轮", y="比例")
ss.line({"lr=1e-5 训练正确率": r5["score"], "lr=1e-6 训练正确率": r6["score"]}, title="训练正确率（噪声很大）", x="轮", y="正确率")
alarm = {name: {r: s for r, s, _ in rep} for name, rep in report.items()}
a5, a6 = alarm["本机 GRPO lr=1e-5（12 轮）"], alarm["本机 GRPO lr=1e-6（12 轮）"]
zero5 = next((s for s, v in r5["score"] if v == 0), None)
ss.table([[k, a5.get(k) or "—", a6.get(k) or "—"] for k in a5] + [["（对照）训练正确率第一次掉到 0", zero5 or "—", next((s for s, v in r6["score"] if v == 0), None) or "—"]],
         cols=["检查项", "lr=1e-5 第一次报警的轮", "lr=1e-6 第一次报警的轮"], title="lr 1e-6 → 1e-5：哪些检查报警、早多少")
ss.note("读结果要点：对比「熵爆炸 / KL 报警」与最后一行「训练正确率掉到 0」——lr=1e-5 的熵和 KL 早在第 3–4 轮就报警，比正确率归零早了 3–4 轮；而 lr=1e-6 第 5 轮的 0 分没有任何 KL/熵异常配合，只是抽到了难题。")
```

lr=1e-5 那组的熵在第 3 轮就翻倍、KL 在第 4 轮越过 0.1，而训练正确率要到第 7 轮才第一次掉到 0——如果只盯分数，会晚好几轮才发现。截断在两组第 1 轮就报警：初始模型在 256 token 上限下本来就有近一半回答写不完（第 2 课），这条报警说的是**上限设短了**，不是训练出了问题——清单报警只是提示去看，不是结论。注意 lr=1e-6 那组的训练正确率也在第 5、9 轮掉到过 0：每轮只有 4 道题，这只是**换到了难题**。单看分数分不清这两种 0。

> 思考：上面曲线里 `lr=1e-6` 在第 5、9 轮训练正确率也掉到了 0，为什么我们不判定它训崩了？如果线上监控自动根据「单步训练分数跌到 0」就中断任务，会带来什么问题？

## 排查顺序与防坑总结
工业界排查 RL 异常的铁律是**「先看分布健康度，再看信号密度，最后看分数，落点必看原文」**：
- **防坑 1**：绝不靠单步训练分数判死刑，必须结合 `KL + 熵 + 截断率` 交叉验证；
- **防坑 2**：分数涨了不等于能力涨了，第一时间抽读 `rollout_data_dir` 原文，排查格式投机、截断投机与工具幻觉；
- **防坑 3**：一次只改一个超参（如只降 `lr` 或只调 `clip_ratio_high`），并保留同一份固定验证集做前后对照。
```python
fired = {name: "、".join(f"{r}（第 {s} 步）" for r, s, _ in rep if s is not None) or "无" for name, rep in report.items()}
ss.note("读图要点：先看「模型变了多少」（KL、熵、长度、截断），再看「信号够不够」（退化组、clipfrac），最后才看分数；分数涨了还要对照固定验证集和回答原文。"
        + "报警情况——" + "；".join(f"{k}：{v}" for k, v in fired.items()))
ss.table([["optim.lr 1e-6 → 1e-5", f"熵（第 {a5.get('熵爆炸') or '—'} 轮）、KL（第 {a5.get('离参考模型太远（KL>0.1）') or '—'} 轮）报警，1e-6 那组不报；截断两组都在第 1 轮报", "单步更新太大，分布先乱、分数后掉"],
          ["只看 critic/score/mean", "分辨不了「换到难题」和「模型坏了」", "每步换题，分数噪声大"],
          ["报警阈值放宽（如 KL 0.1 → 0.3）", "报警更晚、漏报更多", "阈值是经验值，要按任务和规模调"],
          ["固定验证集 + rollout_data_dir", "能发现「分数涨、能力不涨」", "判分器可能被骗"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="诊断设置 → 指标")
ss.table([["1", "KL / 熵有没有剧烈变化", "actor/kl_loss、critic/kl、actor/entropy", "第 5 课"],
          ["2", "回答长度和截断", "response_length/mean、response_length/clip_ratio", "第 2、9 课"],
          ["3", "有没有梯度信号", "退化组比例、critic/advantages/max|min", "第 2、3 课"],
          ["4", "更新是否太激进", "actor/pg_clipfrac、actor/ppo_kl、actor/grad_norm", "第 4、7 课"],
          ["5", "分数和验证集", "critic/score/mean、val-core/...", "第 6、8 课"],
          ["6", "读回答原文", "trainer.rollout_data_dir 里的 jsonl", "第 1、8 课"]],
         cols=["顺序", "问什么", "看哪些指标", "回到哪一课"], title="一条曲线不对劲时的排查顺序")
```

> 思考：给这张清单再加一条你认为最重要的检查。它需要 verl 日志里已有的指标吗？如果没有，要在哪个函数里加（提示：`compute_data_metrics`，第 7 课）？

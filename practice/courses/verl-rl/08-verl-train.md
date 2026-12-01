# 8 用 verl 真训一次：云端 GRPO + 官方日志逐项读
<!-- minutes: 40 -->
<!-- know: main_ppo, Hydra 配置, vLLM rollout, FileLogger, rollout_data_dir, 验证集, 格式奖励, 训练日志解读 -->
<!-- gpu: optional -->

前面所有零件都是在本机一小批数据上拆开看的。这一课用 verl 自己的入口 `python -m verl.trainer.main_ppo` 真训一次，再把 verl 官方公开的一份完整训练日志（GSM8K + Qwen2.5-0.5B-Instruct，PPO，435 步）逐项读一遍。

本机没有 CUDA，跑不了 vLLM 和 FSDP，所以训练格是**云端可选格**：在 GPU 上跑约 60 步，需要开云端机器（按小时计费），不跑也不影响后面的格子。

## 云端：verl GRPO 训 60 步（可选）
配置是第 7 课那张表的缩小版：每步 64 道题 × 4 个回答，回答最长 512 token，lr=1e-6，KL 放在损失里（k3，β=0.001），每 10 步测一次验证集。`trainer.logger` 同时写控制台和文件，`trainer.rollout_data_dir` 把每步的回答和分数存成 jsonl。启动方式和 verl 官方示例脚本一样用 `uv run`（按仓库自己的 `uv.lock` 装 vLLM 和 FSDP 依赖）。

```python long cloud optional
import pathlib
import rl_lab as L
train, test = L.verl_parquet("train"), L.verl_parquet("test")
tag = pathlib.Path(L.__file__).parent / "step_tag.py"
STEPS = 60
cmd = f"""set -o pipefail; VERL_FILE_LOGGER_PATH=out/grpo_run.jsonl uv run --frozen --all-packages --extra vllm --extra fsdp python3 -m verl.trainer.main_ppo \\
 algorithm.adv_estimator=grpo algorithm.use_kl_in_reward=False \\
 data.train_files={train} data.val_files={test} data.train_batch_size=64 data.max_prompt_length=512 data.max_response_length=512 \\
 data.filter_overlong_prompts=True data.truncation=error \\
 actor_rollout_ref.model.path={L.model_dir()} actor_rollout_ref.model.enable_gradient_checkpointing=True \\
 actor_rollout_ref.actor.optim.lr=1e-6 actor_rollout_ref.actor.ppo_mini_batch_size=16 actor_rollout_ref.actor.ppo_micro_batch_size_per_gpu=8 \\
 actor_rollout_ref.actor.use_kl_loss=True actor_rollout_ref.actor.kl_loss_coef=0.001 actor_rollout_ref.actor.kl_loss_type=low_var_kl actor_rollout_ref.actor.entropy_coeff=0 \\
 actor_rollout_ref.rollout.name=vllm actor_rollout_ref.rollout.n=4 actor_rollout_ref.rollout.tensor_model_parallel_size=1 actor_rollout_ref.rollout.gpu_memory_utilization=0.5 \\
 actor_rollout_ref.rollout.log_prob_micro_batch_size_per_gpu=16 actor_rollout_ref.ref.log_prob_micro_batch_size_per_gpu=16 \\
 trainer.logger='["console","file"]' trainer.project_name=verl_rl_course trainer.experiment_name=qwen05b_grpo_gsm8k \\
 trainer.rollout_data_dir=out/rollout_data trainer.n_gpus_per_node=1 trainer.nnodes=1 \\
 trainer.save_freq=-1 trainer.test_freq=10 trainer.val_before_train=True trainer.total_training_steps={STEPS} \\
 2>&1 | python3 -u {tag} {STEPS}"""
pts = ss.train_live(cmd, title="verl GRPO · Qwen2.5-0.5B · GSM8K",
                    metrics=("critic/score/mean", "actor/entropy", "actor/kl_loss", "actor/pg_clipfrac", "response_length/clip_ratio"))
ss.note("读结果要点：实时看板优先盯 actor/entropy 和 actor/kl_loss 是否平稳，再看 critic/score/mean 是否抬升；如果 response_length/clip_ratio 持续 >30%，说明 512 上限偏紧。")
```

跑完后 `out/grpo_run.jsonl` 是每步全部指标，`out/rollout_data/` 是每步的回答。用 `ss.from_cloud("out/grpo_run.jsonl")` 拉回本机后，下面「读自己的日志」那一格就会用它画图。

> 思考：`ppo_mini_batch_size=16` 而 `train_batch_size=64`，每步走几次优化器？每次用多少条回答？（第 7 课的换算）

## 官方日志：435 步 PPO 逐步回放
verl 文档的 GSM8K 基线（`docs/algo/baseline.md`）给出了这份日志：同一个模型和数据集，用 PPO + GAE（带 Critic）、KL 放在奖励里。日志里每一步的全部指标已经解析好放在 `lib/ref_runs.py`，下面逐步回放（读记录，不用模型）：

```python
import time
import rl_lab as L
import ref_runs as RR
P = RR.PPO_LOG
ss.kv({"来源": P["source"], "启动命令": P["command"], **{f"配置 · {k}": v for k, v in P["config"].items()}}, title=f"官方 GSM8K PPO：{P['n_steps']} 步")
M = P["metrics"]
def replay(M, n, title, every=15):
    groups = {"分数": ["critic/score/mean", "val/test_score/openai/gsm8k", "val-core/openai/gsm8k/reward/mean@1"],
              "熵 / KL": ["actor/entropy_loss", "actor/entropy", "critic/kl", "actor/kl_loss", "actor/pg_clipfrac"],
              "回答长度": ["response_length/mean"]}
    views = {g: ss.line({}, title=f"{title} · {g}", x="step", y=g) for g in groups}
    t0 = time.time()
    for i in list(range(every, n, every)) + [n]:
        for g, keys in groups.items():
            views[g].update(series=[[k, [p for p in M[k] if p[0] < i]] for k in keys if k in M], title=f"{title} · {g} · 第 {i}/{n} 步 · {time.time() - t0:.1f}s", x="step", y=g)
        time.sleep(0.05)
replay(M, P["n_steps"], "官方 PPO 回放")
tm = {k.split("/")[1]: sum(v for _, v in M[k]) / len(M[k]) for k in M if k.startswith("timing/")}
ss.bars({k: round(v, 1) for k, v in tm.items()}, title="官方日志：每步各环节平均耗时（testing 只在测验证集的步上有）", unit="s")
ss.note("读结果要点：盯三条核心趋势——前 30 步验证分从 1.3% 跃升到 45.8%（主要在学格式），后期 400 步缓慢爬到 55% 且熵一路塌到 0.06；耗时柱图里 Critic 的 values + update_critic 几乎与 update_actor 持平。")
```

**动手改一改**：
- 在上面的 `groups` 字典里把 `"Critic 损失": ["critic/vf_loss"]` 加进去再回放一次 → 预期：`critic/vf_loss` 开局高达 14，几十步后跌到 0.1 以下 → 说明：PPO 前几十步 Critic 本身还在剧烈收敛期，这也是 GAE 早期常把 `λ` 设为 `1.0` 的原因。

几条值得**联动**盯住的曲线（读 RL 日志不能只看分数，健康训练应是 `reward↑ + kl 缓升 + entropy 缓降不归零 + clipfrac 低位 + 长度稳`；一旦 `entropy` 飙升或 `kl` 冲天，哪怕 `reward` 还没跌也已开始训崩）：
- **训练分数 0.01 → 0.74、验证集 1.3% → 55%**，但几乎全部涨幅发生在前 30 步：第 9 步验证集 1.3%，第 29 步已经 45.8%，之后 400 步只再涨了不到 10 个点；
- **熵 0.53 → 0.06**：第 5 课说的熵塌缩，后期模型几乎每个位置只选一个 token；
- **KL 0 → 0.21**：一直在涨，β=0.001 的惩罚很轻；
- **耗时**：`gen` 不到一半，PPO 多出来的 `values`、`update_critic`（Critic 前向和训练）加起来和 `update_actor` 差不多——这就是 GRPO 去掉 Critic 省下的部分。

> 思考：Critic 的 `critic/vf_loss` 在开头是 14（日志里能查到），几十步后降到 0.1 以下。Critic 还没学好的那些步里，GAE 算出来的优势靠谱吗？

## 前 30 步到底学了什么：格式还是能力
GSM8K 默认的判分（`data_source=openai/gsm8k` → `gsm8k.compute_score`，method=**strict**）只认 `#### 数字` 这种格式。下面在本机用初始模型对 32 道测试题贪心解码，同一批输出分别用 strict 和 flexible 判（约 40 秒）：

```python
policy = L.load_model()
probs = L.problems("test", 32, start=0)
ro = L.rollout_problems(policy, probs, n=1, max_new=400, temperature=0)
strict, flex = L.score(ro.texts, ro.gts, "strict"), L.score(ro.texts, ro.gts, "flexible")
fmt = [L.has_format(t) for t in ro.texts]
boxed = ["\\boxed" in t for t in ro.texts]
ss.table([["strict（官方训练和验证用的判分）", f"{sum(strict) / 32:.0%}", f"官方第 0 步训练分数 {M['critic/score/mean'][0][1]:.1%}，第 9 步验证 {M['val/test_score/openai/gsm8k'][0][1]:.1%}"],
          ["flexible（取最后一个数字）", f"{sum(flex) / 32:.0%}", "模型本来就会算的比例"],
          ["写出了「#### 数字」", f"{sum(fmt) / 32:.0%}", "strict 能抽到答案的前提"],
          ["写了 \\boxed{}", f"{sum(boxed) / 32:.0%}", "Qwen 指令模型自己的习惯格式"]],
         cols=["同一批 32 个贪心回答", "比例", "对照"], title=f"初始模型（生成 {ro.gen_s:.0f}s）：改判分方法，分数差多少")
i = next((k for k in range(32) if flex[k] and not strict[k]), 0)
ss.compare("题目", probs[i]["question"], f"模型的回答（flexible 判对、strict 判错；标准答案 {probs[i]['gt']}）", L.short(ro.texts[i], 500))
ss.note("读结果要点：对照表中 strict 与 flexible 两行——初始模型本来就能算对不少题，只是习惯用 \\boxed{} 收尾；这直接解释了为什么官方 PPO 前 30 步验证分暴涨主要是在补齐格式对齐。")
```

初始模型 flexible 已经有三成左右，strict 几乎为 0：它会算，只是不按 `####` 的格式写。官方日志前 30 步从 1% 涨到 46%，主体是**学会了格式**；之后到 55% 的那部分才更接近能力本身的提升。读 RL 曲线时要先问：这个分数涨，是在学任务，还是在学判分器的口味？

> 思考：如果一开始就用 flexible 判分训练，你预期官方曲线的前 30 步会长什么样？最终准确率会更高还是更低？

## 读自己的日志
云端格跑完并拉回 `out/grpo_run.jsonl` 后，这一格用同一个回放函数画自己的 GRPO 曲线、并和官方 PPO 对照；没有云端结果时只给提示。

```python
import json, pathlib
p = pathlib.Path("out/grpo_run.jsonl")
if not p.exists():
    ss.note("还没有云端训练结果：先跑上面的云端格，再执行 ss.from_cloud('out/grpo_run.jsonl') 和 ss.from_cloud('out/rollout_data') 拉回本机。", "warn")
else:
    mine = {}
    for ln in p.read_text().splitlines():
        r = json.loads(ln)
        for k, v in r["data"].items():
            if isinstance(v, (int, float)):
                mine.setdefault(k, []).append([r["step"], v])
    n = max(s for s, _ in mine["critic/score/mean"])
    replay(mine, n, "我的 GRPO", every=2)
    ss.table([[k, f"{mine[k][0][1]:.3g}", f"{mine[k][-1][1]:.3g}"] for k in sorted(mine) if k.startswith(("critic/score", "actor/", "response_length/mean", "val-core"))],
             cols=["指标", "第一步", "最后一步"], title="我的 GRPO：首尾对照")
    dumps = sorted(pathlib.Path("out/rollout_data").glob("*.jsonl"), key=lambda x: int(x.stem) if x.stem.isdigit() else 0)
    if dumps:
        rec = [json.loads(x) for x in dumps[-1].read_text().splitlines()[:3]]
        ss.table([[L.short(r.get("input", ""), 80), L.short(r.get("output", ""), 200), r.get("score", r.get("reward", ""))] for r in rec], cols=["prompt", "回答", "分数"],
                 title=f"rollout_data_dir 里第 {dumps[-1].stem} 步的回答")
    ss.note("读结果要点：对照首尾表与 rollout_data 原文——不仅要看分数是否涨了，还要亲眼确认回答结尾是否真正写出了合理推导 + 规范格式，而不是靠重复或钻空子拿分。")
```

> 思考：在 `out/rollout_data` 里抽查第 1 步和第 60 步的回答原文时，除了看分数有没有涨，你最应该重点检查哪两个信号来排除「只学了格式 / 钻了空子」？

## 对照与防坑
| 维度 | 官方 PPO（GAE + Critic） | 本课 GRPO（无 Critic） | 实战防坑要点 |
|---|---|---|---|
| 显存与单步耗时 | 多维护一个 Critic 模型，`values + update_critic` 占比可观 | 省去 Critic，但每题需采 `n ≥ 4` 条，rollout 耗时更重 | 算力受限时，对比的是「Critic 训练开销」vs「多倍 rollout 开销」 |
| 前期涨分归因 | 前 30 步从 1% → 46% 大头是 `####` 格式对齐 | 同上，若直接用 strict 判分，前几步退化组极多 | 看 RL 曲线务必同时查初始模型的 `flexible` 基线，别把学格式当成能力暴涨 |
| 后期瓶颈 | 熵从 0.53 塌到 0.06，探索枯竭 | 同样容易熵塌缩，且后期简单题全对导致退化组增多 | 后期需配合下一课 DAPO 的 `clip-higher` + 动态采样续命 |

```python
ss.note(f"读图要点：官方 PPO 的验证集 {M['val/test_score/openai/gsm8k'][0][1]:.1%} → {M['val/test_score/openai/gsm8k'][2][1]:.1%}（前 30 步）→ {M['val/test_score/openai/gsm8k'][-1][1]:.1%}（第 {M['val/test_score/openai/gsm8k'][-1][0]} 步），"
        f"本机初始模型 strict {sum(strict) / 32:.0%}、flexible {sum(flex) / 32:.0%}：前期涨幅主要是格式。熵从 {M['actor/entropy_loss'][0][1]:.2f} 塌到 {M['actor/entropy_loss'][-1][1]:.2f}，"
        f"KL 涨到 {M['critic/kl'][-1][1]:.2f}；Critic 相关的 values + update_critic 每步 {tm['values'] + tm['update_critic']:.0f}s，和 update_actor 的 {tm['update_actor']:.0f}s 相当。")
ss.table([["reward 判分 strict → flexible（同一批回答）", f"分数 {sum(strict) / 32:.0%} → {sum(flex) / 32:.0%}", "strict 只认「#### 数字」，flexible 取最后一个数"],
          ["adv_estimator gae → grpo", "timing/values、timing/update_critic 消失", "不需要 Critic"],
          ["训练步数", "前 30 步分数涨得最快，后期熵持续下降", "先学格式，再慢慢提能力，同时探索变少"],
          ["kl_coef（奖励里）0.001", "critic/kl 一路涨到 0.2", "惩罚很轻，几乎不限制漂移"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="训练设置 → 指标")
del policy
L.free()
```

> 思考：如果你只有官方日志、没有模型，怎么判断第 400 步的模型是不是比第 100 步的「更会做题」，而不只是「更会迎合判分器」？

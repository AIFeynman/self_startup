# 0 全景：RL 后训练与 verl 的 HybridFlow
<!-- minutes: 20 -->
<!-- know: RLHF, RLVR 可验证奖励, HybridFlow, 单控制器, Actor, Rollout, Critic, 参考模型, 3D-HybridEngine -->
<!-- gpu: no -->

[verl](https://github.com/verl-project/verl) 是字节 Seed 团队开源的大模型强化学习后训练框架（论文 *HybridFlow*，EuroSys 2025）。DAPO、Seed-Thinking 这些推理模型就是用它训的。这门课把 verl 一层层拆开：每个算法先手写核心公式讲清原理，再调 verl 的真实函数对照；数据用真实的 GSM8K 小学数学题，模型用 Qwen2.5-0.5B-Instruct，所有中间量都画出来。

这一课先看全景：RL 后训练在做什么、verl 的架构为什么长这样，然后把模型和数据下好。

## RL 后训练在 LLM 训练里的位置
| 阶段 | 数据 | 学的是什么 | 典型方法 |
|---|---|---|---|
| 预训练 | 海量网页、书、代码 | 语言和世界知识（下一个词预测） | 交叉熵 |
| SFT（指令微调） | 人写的问答 | 回答的格式和风格（模仿标准答案） | 交叉熵 |
| **RL 后训练** | 只要题目 + 打分规则 | 在**自己生成的回答**里找更好的，把它的概率调高 | PPO / GRPO / DAPO… |

RL 和 SFT 最本质的区别：SFT 模仿别人写好的答案；RL 让模型**自己**写，由奖励告诉它哪个更好。所以 RL 能学到训练数据里没有的解法，也会学到奖励函数的漏洞。

> **为什么 RL 要按「优势」调高/调低 token 概率，而不是只拿对的做 SFT（RFT）？**
> 假设同一道题模型采了 4 个回答，得分 `[1, 0, 0, 0]`，组均值（基线）为 `0.25`：
> - **RFT（拒绝采样微调）**：只把第 1 个对答留下来做交叉熵，其余 3 个错答直接扔掉——只有**正信号**，不知道「哪种错法该避开」。
> - **RL（带基线的策略梯度）**：算相对基线的优势 `A = R − b = [+0.75, −0.25, −0.25, −0.25]`。对答因为「超预期（来之不易）」获得正优势，把这条轨迹的 token 概率推高；错答因为「低于基线」获得负优势，把对应错误推理路径的概率压低。而且同样是错答，在「多数答对的简单题 `[1, 1, 1, 0]`」里优势是 `−0.75`（扣得更狠），在「多数答错的难题 `[1, 0, 0, 0]`」里只有 `−0.25`（扣得更轻）——基线自动按题目难度校准了奖惩力度。

怎么给模型的回答打分，把 RL 后训练分成了两条路线：**RLHF** 就像批改语文作文，没有唯一标准答案，得先请人标注「哪个回答更讨喜」，训一个独立的奖励模型（RM）当裁判；而数学、代码这类任务像批改算术卷——最终数字是不是 `72`、单元测试跑过没过，写 3 行程序 1 毫秒就能给出绝对客观的 0/1 分，不训奖励模型、直接用规则判分，这就叫**可验证奖励（RLVR）**。DeepSeek-R1、DAPO 都是这条路线，GSM8K 正好是最小的 RLVR 任务。

一步 RL 永远是同一个循环，后面每一课拆其中一环：

| 环节 | 做什么 | 第几课 |
|---|---|---|
| 采样（rollout） | 每道题让当前模型生成 n 个回答 | 2 |
| 打分（reward） | 规则判对错，得到每个回答的分数 | 1 |
| 优势估计（advantage） | 这个回答比「平均水平」好多少 | 3 |
| 策略更新（actor update） | 按优势调高 / 调低每个 token 的概率，裁剪防止一步走太远 | 4 |
| 约束（KL / 熵） | 别离原模型太远，别过早失去多样性 | 5 |

```python
import sys, torch, verl, platform
ss.env_info()
ss.kv({"verl 版本": verl.__version__, "verl 源码位置": verl.__file__.replace(sys.prefix, "<env>"), "当前目录": "verl 仓库根目录（v0.9.1）",
       "设备": ss.device(), "PyTorch": torch.__version__}, "这门课的运行环境")
ss.note("读结果要点：确认 verl 版本与设备（Mac 为 mps，云端为 cuda）。本机实验全程用 float32 以避免 Apple GPU 上 bf16 梯度出现 NaN。")
```

> 思考：SFT 也能用「模型自己生成、挑出对的、再拿来 SFT」（拒绝采样微调，RFT）。它和 RL 的区别在哪？只学对的，丢掉了什么信号？

## verl 的架构：一个控制器 + 几组 worker
RL 训练比预训练复杂得多：一步里要用**同一份权重**做两件性质完全不同的事——

- **生成**（rollout）：自回归、一个 token 一个 token 地出，显存主要给 KV cache，适合 vLLM / SGLang 这类推理引擎；
- **训练**（actor update）：整段前向 + 反向，显存给参数、梯度、优化器状态，适合 FSDP / Megatron 这类训练引擎。

此外还有**参考模型**（Ref，冻结的原模型，算 KL 用）和 **Critic**（PPO 的价值网络）。可以把 verl 的 **HybridFlow** 想象成一场交响乐排练：**Driver（单控制器）** 是只拿一根指挥棒的总指挥，负责按乐谱念流程「先采样 → 再打分 → 算优势 → 更新权重」，自己不扛重乐器（不存大模型参数）；**Worker 组（多控制器）** 是各声部乐手（多张 GPU），收到指挥指令后各自按最擅长的分布式阵型把重计算干完；而 **HybridEngine** 让同一批乐手在「演出（vLLM 推理）」和「练琴（FSDP 训练）」之间原地换阵，不用买两套乐器。具体分工如下：

| 设计 | 是什么 | 为什么 |
|---|---|---|
| 单控制器（single controller） | 一个 driver 进程用普通 Python 写整个数据流：先采样、再打分、再算优势、再更新 | 算法逻辑写在一处，改算法只改 driver 里几行；优势这类轻计算直接在 driver 上算 |
| 多控制器 worker | 每个角色（Actor / Rollout / Ref / Critic）是一组 GPU 进程，组内用 FSDP / Megatron 自己并行 | 重计算交给成熟的分布式引擎，driver 只发 RPC |
| HybridEngine | Actor 和 Rollout 放在**同一批 GPU、同一份权重**上，每步在训练引擎和推理引擎之间切换（推理引擎睡眠 → 训练 → 把新权重同步给推理引擎 → 唤醒） | 不用为生成单独占一份 GPU，也不用每步把权重拷到另一台机器 |

下面是 verl 里定义的角色，以及 v1 训练器（v0.9.1 默认 `trainer.use_v1=True`）里**一步**真实的调用顺序。注意每一环都包在 `marked_timer` 里——训练日志里的 `timing/gen`、`timing/update_actor` 就是这么来的（第 8 课会读官方日志里的这些数）。

```python
import rl_lab as L
L.src("verl/trainer/ppo/utils.py", "Role", title="verl 的角色：verl/trainer/ppo/utils.py")
L.src("verl/trainer/ppo/v1/trainer_base.py", "_step_once", mark=("marked_timer",), title="一步 RL：PPOTrainer._step_once（标亮的是每个计时环节）")
```

> 思考：driver 上只算优势，不碰模型参数。如果把优势计算也放进 worker 里做，会有什么好处和坏处？（提示：GRPO 的优势要按「同一道题」分组，而一道题的 n 个回答可能分在不同 GPU 上。）

## 下载模型和数据
两样东西都从 ModelScope 下（已经下过就直接用缓存）：

- **Qwen2.5-0.5B-Instruct**：约 1GB，放在 `models/qwen2.5-0.5b-instruct/`；
- **GSM8K**（`AI-ModelScope/gsm8k` 的 `main` 子集）：7473 道训练题、1319 道测试题，放在 `data/gsm8k/`。

```python
import os
path = L.model_dir()
train, test = L.gsm8k("train"), L.gsm8k("test")
rows = [[f, f"{os.path.getsize(f'{path}/{f}') / 1e6:.1f} MB"] for f in L.MODEL_FILES]
rows += [[L.gsm8k_file(s), f"{os.path.getsize(L.gsm8k_file(s)) / 1e6:.1f} MB · {len(d)} 题"] for s, d in (("train", train), ("test", test))]
ss.table(rows, cols=["文件", "大小"], title="模型和数据（本地缓存）")
ss.note("读结果要点：Qwen2.5-0.5B-Instruct 权重约 1GB，GSM8K 含 7473 道训练题与 1319 道测试题；后续所有课程都直接复用这份本地缓存。")
```

> 思考：为什么这里选 `Qwen2.5-0.5B-Instruct`（指令微调版）而不是纯基座 `Qwen2.5-0.5B` 做 RL 起步？如果直接用没有对话能力的基座跑 GSM8K RL，第一步 rollout 会发生什么？

## 先看模型会不会做题
用 verl 官方 GSM8K 预处理脚本里的提示词（题目后面加一句 *Let's think step by step and output the final answer after "####".*），贪心解码做一道测试题。模型一律用 **float32**：bf16 在 Apple GPU 上训练会出 NaN。

```python
import time
tok = L.tokenizer()
policy = L.load_model()
p = L.problems("test", 1, start=0)[0]
t0 = time.time()
ro = L.rollout_problems(policy, [p], n=1, max_new=400, temperature=0)
ss.kv({"prompt token 数": int(ro.attention_mask[0, :ro.P].sum()), "回答 token 数": int(ro.lengths[0]), "是否被截断": bool(ro.truncated[0]),
       "标准答案": p["gt"], "生成耗时": f"{ro.gen_s:.1f}s"}, "一道 GSM8K 测试题")
ss.compare("题目", p["question"], "Qwen2.5-0.5B-Instruct 的回答", ro.texts[0], title="注意它最后写的是什么格式")
ss.note("读结果要点：盯回答最后一行——模型大概率能算出正确数字，但常写成 \\boxed{} 或自然语言，而不是指令要求的 #### 格式。")
```

**动手改一改**：
- 把上面代码里的 `start=0` 改成 `start=1` 或 `start=2` → 预期：不同题目的推理长度和结尾格式都不太稳定 → 说明：未经 RL 对齐前，模型对 `####` 格式指令的服从度并不高。
- 把 `temperature=0` 改成 `temperature=1.0` 且 `n=2` → 预期：同一道题会生成两条不同思路甚至不同答案的回答 → 说明：这就是 RL 采样（rollout）产生组内差异的起点。

> 思考：回答里答案写在哪、用的什么格式？verl 默认的 GSM8K 判分只认 `#### 数字`——下一课会看到这个细节让「一开始几乎全 0 分」。

## 这门课怎么跑（对照与防坑）
- **本机格子**：都在 Mac 的 Apple GPU 上跑，规模缩小到每格几十秒到两三分钟（每步 4 道题 × 4 个回答这个量级），足够看清每个中间量。
- **云端格子**（标着「云端 GPU · 可选」）：verl 的完整训练器 `python -m verl.trainer.main_ppo` 依赖 NCCL 和 vLLM，Mac 上跑不了，要开阿里云 A10 才能跑。不跑也能学完：第 8 课有官方真实训练日志的完整曲线，本机就能看。
- **变量跨课保留**，但每课开头都会自己重建需要的东西（模型和数据走缓存，不会重复下载）。

| 维度 | 本机教学小实验 | 工业界大规模 RL（如 verl 多机多卡） | 常见坑 |
|---|---|---|---|
| Batch / 组大小 | 4 题 × 4 回答 | 256~1024 题 × 8~32 回答 | 小 batch 梯度噪声大，不能直接拿本机的学习率/步数外推到千卡规模 |
| 推理与训练引擎 | 同一个 PyTorch 模型串行跑 | vLLM/SGLang 推理 + FSDP/Megatron 训练（HybridEngine 切换） | 推理与训练数值精度不一致（bf16/fp8）会导致重要性比率偏移 |
| 奖励与优势 | 单进程直接算 | Driver 汇聚跨卡同题回答算组内优势 | 严禁在单卡子集上各自算 GRPO 优势，否则同一道题在不同卡上基线错乱 |

> 思考：本机小规模实验能说明什么、不能说明什么？比如「学习率 1e-5 训崩了」这个结论，换到 batch 大 100 倍时还成立吗？

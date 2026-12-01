# 6 SFT 指令微调：从「续写」到「回答」
<!-- minutes: 20 -->
<!-- know: 有监督微调 SFT, 对话模板, loss 掩码, 指令跟随, mid training, Zero 模型 -->

预训练模型只会续写。SFT（有监督微调）用高质量的多轮对话继续训练，让模型适应 `user / assistant / system / tool` 的角色结构，学会「看到问题 → 给出回答」。
SFT 不只是调说话格式：像 minimind 主线 14GB 的 SFT 数据，已经接近一种 **mid training**——继续往参数里灌知识、任务模式和助手风格。
训练时对指令和回答长度做截断，兼顾显存和效率；需要更长上下文时，补少量长样本做增量微调，推理时再用 YaRN 外推到 2048 以上。

## 关键细节：只在回答上算 loss
SFT 的输入是整段对话，但 loss **只算 assistant 的回答部分**：问题是给定的，模型要学的是怎么答，不是怎么问。

> 举例：对样本「用户：推荐杭州美食 → 助手：西湖醋鱼和龙井虾仁」，我们只希望模型看到问题时答出菜名，而不是去背“用户下一句会问什么”。把问题段标签设成 `-100` 屏蔽梯度，模型就能把全部学习预算花在“怎么答”以及“答完何时输出 `<|im_end|>` 停下来”上。

`dataset/lm_dataset.py` 的 `SFTDataset.generate_labels` 找到每段 `<|im_start|>assistant` 到 `<|im_end|>` 之间的 token，其余位置的标签设成 -100（不算 loss）。下面把一条样本里参与 loss 的 token 标出来（彩色 = 算 loss，灰色 = 不算）。

```python
import json, torch
from dataset.lm_dataset import SFTDataset
tok = ss.tokenizer()
p2 = ss.fetch_head("gongjy/minimind_dataset", "sft_t2t_mini.jsonl", 2000, "dataset/sft_head.jsonl")
ds = SFTDataset(p2, tok, max_length=256)
x, y = ds[3]
n = int((x != tok.pad_token_id).sum())
ss.pieces([(tok.decode([int(a)]), int(a), int(b) != -100) for a, b in zip(x[:n], y[:n])],
          title=f"一条 SFT 样本：{n} 个 token，其中 {(y[:n] != -100).sum().item()} 个参与 loss")
ss.note("灰色是 user/system 提示词（label=-100，只参与前向注意力、不算梯度），彩色才是 assistant 回答（含结尾的 <|im_end|>，教模型什么时候停下来）。")
```

> 思考：如果问题部分也算 loss，模型会学到什么奇怪的东西？多轮对话里，前几轮的回答要不要算 loss？

## 小规模 SFT（本机）
从**官方预训练权重**出发，用 2000 条对话训 1 个 epoch（约 2–4 分钟）。
SFT 为什么**特别容易过拟合**？因为预训练看过几亿到几万亿 token，而 SFT 数据量往往小 2–4 个数量级、分布又高度同质（固定问答腔调），一旦学习率大或 epoch 多，模型会迅速背诵 SFT 句式并「灾难性遗忘」预训练知识。常见防过拟合手段对比：

| 手段 | 做法 | 作用机制 | 适用场景 |
|---|---|---|---|
| **小学习率 + 少 epoch** | LR 降到预训练的 1/20–1/50（如 `1e-5`），1–3 epoch | 限制权重漂移幅度，保住底座分布 | 所有全参 SFT 的默认底线 |
| **混合通用/预训练数据** | 按 5%–20% 混入通用对话或预训练回放（replay） | 用旧分布锚定参数，防灾难性遗忘 | 垂直领域 SFT、大规模全参微调 |
| **参数高效微调（LoRA）** | 冻结底座，只训低秩旁路（第 8 课） | 物理限制可调自由度 | 数据极少（几百–几千条） |
| **正则与早停** | Weight decay / Dropout / NEFTune 噪声 + 验证集早停 | 平滑决策边界，验证 loss 反弹即停 | 数据重复度高、易复读的场景 |

这里只训 2000 条、1 个 epoch，为了几分钟内看到效果，用 `5e-5`（预训练的 1/10）；正式全量 SFT 用默认的 `1e-5`。

```python long
import os
os.makedirs("out", exist_ok=True)
base = ss.weights("pretrain_768.pth")                      # 官方预训练权重（out/official/）
if not os.path.exists("out/base_pretrain_768.pth"):
    os.symlink(os.path.abspath(base), "out/base_pretrain_768.pth")
pts = ss.train_live(f"python train_full_sft.py --data_path ../dataset/sft_head.jsonl --from_weight base_pretrain --save_dir ../out "
                    f"--epochs 1 --batch_size 8 --max_seq_len 512 --learning_rate 5e-5 --log_interval 5 --num_workers 0 --device {ss.device()}",
                    cwd="trainer", title="小规模 SFT（2000 条对话，本机）")
ss.note("注意起始 loss 远低于预训练的 8.8（通常在 2–3 左右），因为底座已经懂中文；SFT loss 掉得太低（如 < 0.5）反而是过拟合的危险信号。")
```

> 思考：如果在 2000 条数据上把 `--epochs` 从 1 改成 10，训练 loss 会降得很漂亮，但在没见过的新问题上会发生什么？为什么验证集 loss 和人工抽检比训练 loss 更可靠？

## 预训练 vs 我的 SFT vs 官方 SFT
同样的问题，套上对话模板问三个模型。注意预训练模型会「接着编问题」或答非所问，而 SFT 后会正经回答。

```python
pre = ss.load("pretrain")
mine = ss.load("full_sft", mine=True)
official = ss.load("full_sft")
for q in ["请介绍一下自己。", "推荐一些杭州的特色美食。", "解释什么是机器学习"]:
    ss.table([["官方预训练（没学过对话）", ss.chat(pre, q, max_new_tokens=80)],
              ["我的小跑 SFT（2000 条）", ss.chat(mine, q, max_new_tokens=80)],
              ["官方 SFT（14GB 对话）", ss.chat(official, q, max_new_tokens=120)]], cols=["模型", q])
ss.note("对照三行：预训练模型常常不懂得在合适的地方输出 <|im_end|>；小跑 2000 条就能学会「问答格式与停顿」，但知识准确度明显不如 14GB 官方 SFT。")
```

> 思考：只训了 2000 条，模型已经学会「用回答的口吻」说话，但内容常常不对。格式和知识，哪个更容易通过 SFT 学到？

## Zero 模型：只用 mini 数据从零训出来的样子
作者用 `pretrain_t2t_mini + sft_t2t_mini`、单卡 3090 约 2 小时训出了 **Zero 模型**（`full_sft_zero_768.pth`）。它具备基础对话能力，但事实知识和泛化都有限——比如英文问题会胡言乱语。看看「最低成本」能训到什么程度。

```python
zero = ss.load("full_sft_zero")
for q in ["请为我讲解「大语言模型」这个概念。", "Introduce the history of the United States, please."]:
    ss.compare("Zero 模型（约 2 小时 / 3 元）", ss.chat(zero, q, max_new_tokens=120), "官方 SFT（完整数据）", ss.chat(official, q, max_new_tokens=120), title=q)
ss.note("盯住英文那题：Zero 模型只吃过 1.2GB 中文为主的 mini 语料，英文几乎完全失效；这说明 SFT 很难凭空变出预训练里没见过的语言能力。")
```

**动手改一改**：
- 改动：把上面小规模 SFT 的 `--learning_rate 5e-5` 改成 `5e-4`（预训练学习率），或把 `--epochs` 改成 `3`，观察生成结果。
- 预期：学习率太大或轮数过多时，模型容易陷入复读（「好的，我是一个……」反复循环）或胡言乱语。
- 说明：SFT 是在「不破坏底座」的前提下轻推分布，步子迈大了会直接冲毁预训练表征。

> 思考：Zero 模型和官方 SFT 参数量完全一样（都是 64M），为什么英文差距如此悬殊？如果要给一个已有中文小模型补英文能力，应该补在预训练/Mid-training 还是 SFT？

## （可选）全量 SFT：上云
在你自己全量预训练的基础上做 SFT（或者直接从官方预训练出发）。A10 上 mini SFT 集约 1.2 小时。

```python long cloud
import subprocess
subprocess.run("pip install -q modelscope -i https://mirrors.aliyun.com/pypi/simple/ && "
               "modelscope download --dataset gongjy/minimind_dataset sft_t2t_mini.jsonl --local_dir dataset", shell=True, check=True)
import os
if not os.path.exists("out/pretrain_768.pth"):          # 没在云上做全量预训练，就从官方预训练权重出发
    ss.weights("pretrain_768.pth", out="out")
ss.train_live("python train_full_sft.py --data_path ../dataset/sft_t2t_mini.jsonl --from_weight pretrain --epochs 1 --batch_size 16 "
              "--max_seq_len 768 --log_interval 50 --save_dir ../out --num_workers 4", cwd="trainer", title="全量 SFT（云端 A10）")
```

> 思考：全量 SFT 时如果把 `max_seq_len` 从 768 截成 256，很多回答末尾的 `<|im_end|>` 会被截掉。模型训完后推理时会出现什么怪现象？

## 对照与防坑
- **小实验 vs 工业界 SFT**：2000 条 SFT 能立竿见影地「教会说话格式」（LIMA 假说：少量高质量样本即可激发对话格式），但要同时具备代码、推理、工具调用与多语言能力，仍需百万级多领域高质量 SFT / Mid-training 数据。
- **防坑**：`SFTDataset` 依赖精确匹配 `<|im_start|>assistant\n` 来打 loss mask；如果模板改了字符却没同步改 mask 查找逻辑，整条样本的标签会全变成 `-100`，loss 直接变成 `nan` 或 0。

# 5 视觉指令微调 SFT：数据格式、loss 掩码与解冻策略
<!-- minutes: 25 -->
<!-- know: 视觉指令微调, loss 掩码, 多轮图文对话, 纯文本混合, 解冻策略, 灾难性遗忘 -->

对齐后的模型只会「描述图片」。SFT 用各种图文问答（推理、OCR、图表、细节追问）加一部分纯文本对话继续训，让它学会「看图 + 听指令 + 回答」。
这一课先读懂 SFT 数据和 loss 掩码，然后在本机做两个真实的小实验：**同样的数据，只解冻首尾层 vs 解冻整个 LLM**，看图像能力和纯文本能力各变成什么样；以及学习率过大时模型怎么坏掉。

## SFT 数据：图文问答 + 纯文本对话
从 290 万条的 `sft_i2t.parquet` 里取 3 个 row group（第 0、100、300 组，各 5000 条）：前后两组是图文指令，第 100 组是纯文本对话（图像列填 8×8 黑图占位，作者用它保住语言能力）。

```python
import mm_lab as L, json, os
src = L.fetch_parquet("sft_i2t.parquet", groups=(0, 100, 300))
train_pq = L.mix_parquet(src, "dataset/sft_train.parquet", 2400, seed=0)
val_img = L.only_text(L.mix_parquet(src, "dataset/sft_val_all.parquet", 600, seed=0, skip=2400), "dataset/sft_val_img.parquet", want_text=False)
val_txt = L.only_text("dataset/sft_val_all.parquet", "dataset/sft_val_txt.parquet", want_text=True)
import pyarrow.parquet as pq
convs = [json.loads(c) for c in pq.read_table(train_pq).column("conversations").to_pylist()]
kinds = {"图文单轮": sum("<image>" in json.dumps(c, ensure_ascii=False) and len(c) <= 2 for c in convs),
         "图文多轮": sum("<image>" in json.dumps(c, ensure_ascii=False) and len(c) > 2 for c in convs),
         "纯文本": sum("<image>" not in json.dumps(c, ensure_ascii=False) for c in convs)}
ss.bars(kinds, title=f"本机 SFT 训练集 {len(convs)} 条的构成")
ss.table([[k, c[0]["content"].replace("<image>", "〈图〉")[:80], c[1]["content"][:80] + "…"] for k, c in
          [("图文", next(c for c in convs if "<image>" in c[0]["content"])), ("纯文本", next(c for c in convs if "<image>" not in json.dumps(c, ensure_ascii=False)))]],
         cols=["类型", "user", "assistant"], title="两类样本各一条")
ss.note("看柱状图的构成：训练集同时混入了图文单轮、图文多轮和一定比例的纯文本对话；纯文本样本用 8×8 黑图占位，是为了在多模态微调时锚住原本的语言指令能力。")
```

> 思考：作者在 SFT 数据里放了约 8% 的纯文本对话。如果一条都不放，65M 的语言主干会发生什么？

## loss 掩码：只在 assistant 的回答上算 loss
`dataset/lm_dataset.py` 的 `VLMDataset` 做三件事：把 `<image>` 换成 64 个 `<|image_pad|>`；套 chat template；`generate_labels` 找到每段 `<|im_start|>assistant` 到 `<|im_end|>` 之间的 token，其余位置标签设成 −100。
下面把一条真实样本的 token 排出来：高亮 = 算 loss，灰色 = 不算，64 个图像占位符折叠成一块。

```python
from dataset.lm_dataset import VLMDataset
L.src(VLMDataset.generate_labels, title="dataset/lm_dataset.py · VLMDataset.generate_labels")
tok = L.v_tokenizer()
v0 = L.load_v("pretrain_vlm")
ds = VLMDataset(train_pq, tok, preprocess=v0.processor, max_length=512)
i = next(k for k, c in enumerate(convs) if "<image>" in c[0]["content"])
x, y, _ = ds[i]
ss.pieces(L.label_pieces(x, y, tok)[:160], title=f"第 {i} 条：{int((x != tok.pad_token_id).sum())} 个 token，{int((y != -100).sum())} 个算 loss（只显示前 160 段）")
ss.note("盯高亮片段与灰色片段：所有系统提示、64 个图像占位符以及用户提问都是灰色（标签 −100，不计入梯度），只有 assistant 回答部分高亮——确保模型学的是「看图作答」而不是复读提问。")
```

> 思考：图像占位符位置的标签是 −100。如果不小心让它们参与 loss，模型要学「预测下一个 `<|image_pad|>`」——这会带来什么问题？

## 解冻策略：只放开首尾层 vs 整个 LLM
README 的解释：首层是视觉 token 进入 LLM 后的第一道处理，负责跨模态融合；末层决定回答的格式和风格；中间层存着语言知识，不想被图文梯度改写。至于最前面的**视觉塔（ViT）**，常规 SFT 默认保持冻结——它已在十亿级图文对上练出通用看图能力，若拿几千条小数据直接解冻，不仅显存翻倍，还容易把通用视觉特征「训偏」；只有在医学 CT、芯片缺陷、卫星遥感这类预训练极少见的垂直领域，才需用极小学习率解冻微调。先对照 SFT 阶段最关键的几个配置旋钮：

| 参数 / 开关 | 含义 | 本课设置 | 调大 / 调小（或切换）会怎样 |
|-|-|-|-|
| `--freeze_llm` | 冻结范围（`1` 首尾层，`0` 全解冻） | 对比 `1` vs `0` | 全解冻拟合快但小模型极易遗忘纯文本能力；只解冻首尾层更保底 |
| `--learning_rate` | SFT 峰值学习率 | `2e-5`（对比 `5e-5`） | 偏大会放大模板偏差甚至把模型训崩；工业全量全参 SFT 通常仅 `5e-6 ~ 1e-5` |
| `--max_seq_len` | 单条样本最大 token 数 | `512`（本机）/ `768`（云端） | 调大可容纳更长多轮对话，但显存随序列长度平方增长 |
| 纯文本数据占比 | SFT 中无图对话的比例 | 约 8%–20% | 降到 0% 容易引发灾难性遗忘；过高会稀释视觉指令拟合效率 |

做个实验：都从**官方对齐权重**出发、同样 2400 条、同样学习率 2e-5（默认 5e-6 的 4 倍，让几分钟内能看出差别），序列截到 512，跑两次。

```python long
if not os.path.exists("out/base_pretrain_vlm_768.pth"):
    os.symlink(os.path.abspath(L.v_weights("pretrain_vlm_768.pth")), "out/base_pretrain_vlm_768.pth")
def sft(freeze, lr, name):
    return ss.train_live(
        f"python train_sft_vlm.py --data_path ../{train_pq} --from_weight base_pretrain_vlm --save_weight {name} --freeze_llm {freeze} "
        f"--epochs 1 --batch_size 8 --max_seq_len 512 --learning_rate {lr} --log_interval 10 --save_dir ../out --num_workers 0 --device {ss.device()}",
        cwd="trainer", title=f"SFT · --freeze_llm {freeze} · lr {lr}（2400 条，本机）")
curves = {f"freeze_llm={f}": sft(f, 2e-5, f"sft_f{f}") for f in (1, 0)}
ss.line({k: list(v) for k, v in curves.items()}, title="两种解冻策略的训练 loss")
ss.note("看两条曲线：`freeze_llm=0`（全解冻）因为可调参数多出几倍，训练 loss 往往降得更低，但这并不代表泛化更好——必须用下一格的独立验证集核查是否过拟合与遗忘。")
```

> 思考：全解冻的训练 loss 通常降得更快。训练 loss 更低就一定更好吗？下一格用两个验证集回答。

## 两个验证集：图像能力和语言能力
- **图文验证集**：算原图 loss 和错图 loss，得到图像信息增益（上一课的方法）；
- **纯文本验证集**：对话里没有图，只看语言能力有没有被冲掉（灾难性遗忘）。

参照物：官方对齐模型（LLM 还是原样）和作者全量 SFT 的官方模型。

```python
models = {"官方对齐（SFT 前）": dict(weight="pretrain_vlm"), "我的 SFT · 只解冻首尾层": dict(path="out/sft_f1_768.pth"),
          "我的 SFT · 全解冻": dict(path="out/sft_f0_768.pth"), "官方 SFT（290 万条）": dict(weight="sft_vlm")}
rows = []
for name, kw in models.items():
    m = L.load_v(**kw)
    a, b, t = L.v_loss(m, val_img, n=64, max_len=512), L.v_loss(m, val_img, n=64, shuffle=True, max_len=512), L.v_loss(m, val_txt, n=64, max_len=512)
    rows.append([name, f"{a:.3f}", f"{b - a:.3f}", f"{t:.3f}"])
ss.table(rows, cols=["模型", "图文 loss ↓", "图像信息增益 ↑", "纯文本 loss ↓（遗忘看这里）"], title="同一份验证集（训练时没见过）")
ss.note("盯最右列「纯文本 loss ↓」：全解冻在 2400 条小数据上虽然训练 loss 降得更快，但验证集纯文本 loss 明显恶化（灾难性遗忘），而只解冻首尾层基本守住了语言底子。")
```

本机 2400 条只够看清**机制和风险**，不够学到新能力：官方 SFT 见过 290 万条，验证集 loss 远低于小跑。小跑真正能看到的是两种解冻策略的**遗忘**差别——全解冻时纯文本 loss 和图文 loss 一起变差，首尾层策略基本守住。

> 思考：如果「全解冻」在大数据上图文 loss 更低、纯文本 loss 却明显上升，你在产品里会怎么选？除了冻结层，还有哪些办法防遗忘？（提示：混纯文本数据、LoRA、更小学习率。）

## 失败模式：学习率太大，模型陷进 `<think>` 循环
同样只解冻首尾层，把学习率再放大到 5e-5，跑完问一句话。

```python long
sft(1, 5e-5, "sft_hot")
hot = L.load_v(path="out/sft_hot_768.pth")
name, im = L.eval_images()[0]
ans = L.v_chat(hot, im, "图中有什么动物？它在做什么？", max_new_tokens=40)
ss.kv({"回答（repr）": repr(ans)[:200], "纯文本验证 loss": f"{L.v_loss(hot, val_txt, n=64, max_len=512):.3f}"}, "lr = 5e-5 的结果")
tok = L.v_tokenizer()
ss.code(tok.apply_chat_template([{"role": "user", "content": "hi"}], tokenize=False, add_generation_prompt=True), lang="bash", title="推理时的生成前缀（add_generation_prompt=True）")
L.file_src("dataset/lm_dataset.py", "def post_processing_chat", n=5, title="训练时：80% 的样本删掉空的 <think></think>", mark_words=("random",))
ss.note("盯「回答（repr）」里的重复 `<think>` 标签与纯文本验证 loss：学习率推高到 5e-5 后，训练与推理 chat template 的细微不一致被迅速放大，导致解码陷入死循环。")
```

原因是**训练和推理的模板不一致**：推理时 chat template 总会在 `assistant\n` 后面先放一段空的 `<think>\n\n</think>\n\n`；训练时 `post_processing_chat` 把 80% 样本里的这段删掉了，剩下 20% 的样本里这段 token 还要算 loss。学习率一大，首尾层迅速学会「assistant 后面先输出 `<think>`」，推理时看到已经有一段 think 了，就一遍遍重复。全量 SFT 用 5e-6 加 290 万条数据，这个偏差被稀释掉了；小数据 + 大学习率会把它放大。

> 思考：怎么修？（提示：要么推理时用和训练一致的前缀，要么训练时让空 think 块不参与 loss，要么干脆统一保留。）上线前用什么检查能提前发现这类问题？

## 看看回答
同一张图问三个问题，比较 SFT 前后。

```python
pre, mine, off = L.load_v("pretrain_vlm"), L.load_v(path="out/sft_f1_768.pth"), L.load_v("sft_vlm")
name, im = L.eval_images()[0]
for q in ["图中有什么动物？它在做什么？", "图片的主要颜色有哪些？", "给这张图写一句广告语。"]:
    ss.table([["官方对齐（没做过 SFT）", L.v_chat(pre, im, q, max_new_tokens=50)], ["我的 SFT（首尾层，2400 条）", L.v_chat(mine, im, q, max_new_tokens=50)],
              ["官方 SFT", L.v_chat(off, im, q, max_new_tokens=50)]], cols=["模型", q])
ss.note("对比第 1 行（仅对齐）与第 3 行（官方 SFT）：没做过 SFT 的模型不管你怎么问都倾向于笼统描述画面，而 SFT 后的模型能按问题类型切换回答方式（答颜色、写广告语）。")
```

> 思考：SFT 之后模型学会了「按指令切换格式」，但 65M 模型在「写广告语」这类开放任务上依然容易跑题或生硬。这说明 SFT 解锁的是模型本来就有的语言能力，还是凭空造出了新能力？

**动手改一改**：把上面列表里的第 3 个问题 `"给这张图写一句广告语。"` 替换成一个需要计数的细节问题（如 `"图里一共有几个气球？只回答数字。"`）再跑一遍 → **预期**：三个 65M 模型大概率都数不准或答出长句子 → **说明**：视觉计数受限于 256×256 分辨率和模型容量，单靠小模型 SFT 很难补齐，需要更高分辨率与更大主干（下一课 Qwen3-VL）。

## 工业界怎么做：LlamaFactory / ms-swift 微调 Qwen3-VL
大模型 SFT 很少自己写训练循环。LlamaFactory 的 Qwen3-VL LoRA 配置大致如下：冻结视觉塔、可选冻结 projector、只在 LLM 上挂 LoRA；数据用 ShareGPT 格式，`<image>` 占位和 minimind-v 完全同一套思路。

```python
yaml = """### model
model_name_or_path: Qwen/Qwen3-VL-2B-Instruct
image_max_pixels: 262144          # 限制每张图的 token 数（第 1 课的 max_pixels）
trust_remote_code: true
### method
stage: sft
finetuning_type: lora
lora_rank: 8
lora_target: all
freeze_vision_tower: true         # 视觉塔冻结
freeze_multi_modal_projector: false
### dataset
dataset: mllm_demo                # ShareGPT 格式：messages + images 列表
template: qwen3_vl
cutoff_len: 2048
### train
per_device_train_batch_size: 1
gradient_accumulation_steps: 8
learning_rate: 1.0e-4
num_train_epochs: 3.0
bf16: true"""
ss.code(yaml, lang="yaml", title="LlamaFactory：Qwen3-VL LoRA SFT 配置（参考 examples/train_lora/ 下的多模态样例，字段以所用版本为准）")
ss.table([["minimind-v", "--freeze_llm 1", "首尾层全参", "视觉塔冻结"], ["LlamaFactory", "finetuning_type: lora", "所有线性层挂 LoRA", "freeze_vision_tower: true"],
          ["ms-swift", "--train_type lora", "--freeze_vit true --freeze_aligner false", "同上"]], cols=["框架", "开关", "训练什么", "视觉塔"], title="同一个问题的三种写法")
ss.note("对比三行写法：不管框架怎么换，核心决策永远是同一个——冻结视觉塔保特征、放开对齐层/LLM 适配层（LoRA 或局部层），并用 `image_max_pixels` 控住显存。")
```

> 思考：上面的 LlamaFactory 配置里 LoRA 学习率是 `1.0e-4`，比全参 SFT 的 `5e-6` 高了 20 倍；同时 `freeze_vision_tower` 设成了 `true`。什么垂直领域（如医学影像、卫星遥感、工业质检）才应该把视觉塔也解冻？

## （可选）全量 SFT：上云
在官方对齐权重上跑完整 `sft_i2t.parquet`（4.9GB）1 个 epoch，单张 A10 约 3 小时（作者在 3090 上约 2 小时）。

```python long cloud
import subprocess
subprocess.run("pip install -q modelscope -i https://mirrors.aliyun.com/pypi/simple/ && "
               "modelscope download --dataset gongjy/minimind-v_dataset sft_i2t.parquet --local_dir dataset && "
               "modelscope download --model gongjy/minimind-3v-pytorch pretrain_vlm_768.pth --local_dir out && "
               "modelscope download --model gongjy/siglip2-base-p32-256-ve --local_dir model/siglip2-base-p32-256-ve", shell=True, check=True)
ss.train_live("python train_sft_vlm.py --data_path ../dataset/sft_i2t.parquet --from_weight pretrain_vlm --epochs 1 --batch_size 16 "
              "--max_seq_len 768 --log_interval 100 --save_dir ../out --num_workers 4", cwd="trainer", title="全量 SFT（云端 A10）")
```

> 思考：云端全量 SFT 把 `--max_seq_len` 从本机的 512 提到 768。如果数据里有不少超长多轮对话被直接截断，被截断掉的那半段在 loss 计算里会带来什么副作用？

## 对照与防坑
- **小实验 vs 工业实战**：本机 2400 条跑出的是「解冻范围 vs 遗忘」和「模板错位被大学习率放大」的机理；工业微调 2B–72B VLM 通常用 LlamaFactory / ms-swift 跑 LoRA，混入 10%–20% 纯文本/通用多模态数据防退化。
- **常见坑 1**：训练与推理的 chat template 哪怕多一个换行或 `<think>` 块不一致，在学习率稍大时都会引爆重复循环——上线前务必把训练侧解码出的原始字符串和推理侧 `apply_chat_template` 逐字符 diff。
- **常见坑 2**：只看图文验证集 loss 下降就上线，没测纯文本验证集，结果微调完后模型的通用对话、格式遵循和代码能力严重退化。

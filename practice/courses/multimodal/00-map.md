# 0 全景：多模态大模型的谱系、训练三阶段与这门课的主线
<!-- minutes: 15 -->
<!-- know: 多模态大模型 VLM, 双塔对比学习 CLIP, 连接器式 VLM, 原生多模态, 模态对齐预训练, 视觉指令微调 -->

这门课讲「看得懂图的大模型」怎么造、怎么用。主线有两条，正好对应工业界的两种角色：
- **训练主线：[minimind-v](https://github.com/jingyaogong/minimind-v)**。它是平台上「从零训练小语言模型（minimind）」那门课的视觉版：拿 minimind 的 64M 语言模型，接一个冻结的 SigLIP2 视觉编码器和一个 MLP 投影层，训成能看图说话的 VLM。模型小到能在 Mac 上真训，每一层都能拆开看。
- **推理与应用主线：[Qwen3-VL](https://github.com/QwenLM/Qwen3-VL)**（用 `transformers` 跑 2B Instruct 版）。开源 VLM 里工业界用得最多的一家，描述、OCR、图表、定位、视频、多图都能做，用来学「真实产品里 VLM 怎么调、怎么省、怎么评」。

## 一、三条技术路线：图像怎么进到模型里
怎么让一个只认文字的语言大模型「看懂」一张照片？最直观的办法是给它配三样零件：**视觉编码器当「眼睛」**，把一张 $256\times 256$ 的猫照片看成一串 64 个视觉特征向量；**投影层当「同声传译」**，把这 64 个「眼睛说的话」翻译成语言模型能听懂的词向量格式；最后交给原本的**语言模型当「大脑」**，像读一段 64 个词的句子一样顺着往下回答「图里有一只橘猫」。

按照「图像和文字在哪一层见面、以什么形式交给大脑」，多模态模型分成三类：

| 路线 | 代表 | 图像怎么接进来 | 擅长 | 短板 |
|-|-|-|-|-|
| 双塔对比学习 | CLIP（2021）、SigLIP（2023）、SigLIP2（2025） | 图像塔、文本塔各出一个向量，只在最后算相似度 | 零样本分类、图文检索、给 VLM 当视觉编码器 | 不会生成文字，细节和计数弱 |
| 连接器式 VLM | LLaVA（MLP）、BLIP-2（Q-Former）、Qwen2.5/3-VL、InternVL、minimind-v | 视觉编码器出一串 patch 特征 → 投影层翻译成「LLM 能读的 token」→ 插进文本序列 | 复用现成 LLM 的语言和知识，训练便宜 | 视觉 token 多、长图和视频贵；幻觉 |
| 原生多模态 | Chameleon、Emu3、GPT-4o / Gemini 一类 | 图像也离散成 token 或从预训练第一天起就混在一起训 | 图文交错生成、理解与生成统一 | 训练成本极高，开源可复现的少 |

今天开源界的主流是**第二类**：视觉编码器（几乎都用 SigLIP / SigLIP2 或自研 ViT）+ 投影层 + LLM。这门课的大部分时间都在拆它。

```python
import mm_lab as L
ss.table([
    ["双塔", "图像向量 · 文本向量", "余弦相似度", "第 2 课：CLIP vs SigLIP2 真实零样本分类、检索、InfoNCE vs sigmoid"],
    ["连接器式", "patch 特征 → projector → 视觉 token", "LLM 自回归生成", "第 3–5 课：minimind-v 架构、对齐预训练、SFT；第 6–11 课：Qwen3-VL"],
    ["原生多模态", "图像 token 与文本 token 同一词表", "统一自回归", "本课只讲概念，不实操"],
], cols=["路线", "模型内部的表示", "输出方式", "本课在哪里动手"], title="三条路线与课程安排")
ss.note("盯「模型内部的表示」一列：双塔把整张图压成 1 个向量，连接器式保留一整串 patch 特征。保留空间序列，是 VLM 能做 OCR、定位和细粒度问答的根本原因。")
```

> 思考：CLIP 的图像塔已经能把图片变成一个 768 维向量了，为什么 VLM 不直接把这 **1 个**向量交给 LLM，而要交一串 64～几千个 patch 特征？

## 二、训练三阶段：先接上，再教会，再对齐偏好
连接器式 VLM 的训练套路几乎是固定的：

| 阶段 | 训练谁 | 数据 | minimind-v | 大模型（如 Qwen3-VL 报告里的做法） |
|-|-|-|-|-|
| ① 对齐预训练 | 只训投影层（视觉塔、LLM 冻结） | 大量「图 → 描述」对 | `train_pretrain_vlm.py --freeze_llm 2`，127 万条 caption | 先只训 merger，再全参多模态预训练、长上下文阶段 |
| ② 指令微调 SFT | 投影层 + 部分或全部 LLM 层 | 多轮图文问答、OCR、图表、纯文本对话 | `train_sft_vlm.py --freeze_llm 1`（只解冻首尾层），290 万条 | 全参 SFT，上百种任务混合 |
| ③ 偏好 / 强化学习 | LLM（视觉塔通常仍冻结） | 偏好对、可验证奖励（数数、定位、数学） | 无 | DPO / RL，用来压幻觉、提推理 |

为什么阶段 ① 只训投影层？因为刚初始化的投影层输出的是「乱码 token」，这时候如果放开 LLM，乱码产生的大梯度会把 LLM 学过的语言能力冲坏。先让翻译官（projector）学会翻译，再让 LLM 和它磨合。

```python
ss.table([
    ["① 对齐预训练", "4e-4", "2（只训 projector）", "450", "第 4 课本机真训几百步"],
    ["② SFT", "5e-6 ~ 1e-5", "1（projector + LLM 首尾层）", "768", "第 5 课本机小跑 + 云上全量格"],
], cols=["阶段", "minimind-v 学习率", "--freeze_llm", "最大序列长度", "本课"], title="minimind-v 两个训练阶段的默认配置（来自 README 和 trainer/*.py）")
ss.note("对比两行学习率：阶段 ① 比阶段 ② 高近两个数量级（4e-4 vs 5e-6）。因为 projector 是随机初始化的，需要大步子快速对齐；进入 SFT 解冻 LLM 层后必须降学习率，否则会冲毁语言主干。")
```

> 思考：SFT 阶段 minimind-v 只解冻 LLM 的首层和末层，而 7B 以上的 VLM 一般全参解冻。是什么让小模型「不敢」全参解冻？（提示：语言主干只有 64M，SFT 数据 92% 和图像有关。）

## 三、项目选型：为什么是 minimind-v + Qwen3-VL
下表的 star 数和最近提交时间是用 `gh api repos/<owner>/<name>` 在 **2026-11-29** 实际查到的；「定位」来自各仓库 README 与 2026 年的业界使用情况。

| 项目 | Star | 最近提交 | 定位 | 本课怎么用 |
|-|-|-|-|-|
| [jingyaogong/minimind-v](https://github.com/jingyaogong/minimind-v) | 8.9k | 2026-10 | 从零训 65M 小 VLM，原生 PyTorch，数据和权重在 ModelScope | **训练主线**：和 minimind 课衔接，本机能真训、每层能拆 |
| [QwenLM/Qwen3-VL](https://github.com/QwenLM/Qwen3-VL) | 20.3k | 2026-01 | 工业界最常用的开源 VLM 家族（2B–235B），transformers 原生支持 | **推理 / 应用主线**：2B Instruct（4.3GB）在 Mac 上 bf16 跑 |
| [haotian-liu/LLaVA](https://github.com/haotian-liu/LLaVA) | 25.1k | 2024-08 | 连接器式 VLM 的开山范式（MLP projector） | 只讲思想：minimind-v 的 projector 就是 LLaVA-1.5 方案；仓库已停更 |
| [LLaVA-VL/LLaVA-NeXT](https://github.com/LLaVA-VL/LLaVA-NeXT) | 4.7k | 2026-06 | LLaVA 的 AnyRes 高分辨率、视频版本 | 第 1 课讲切图（AnyRes）时对照 |
| [huggingface/nanoVLM](https://github.com/huggingface/nanoVLM) | 5.1k | 2025-10 | 极简 VLM 训练（SigLIP + SmolLM） | 备选训练主线：近一年没更新，且和平台已有 minimind 课不衔接 |
| [OpenGVLab/InternVL](https://github.com/OpenGVLab/InternVL) | 10.2k | 2025-09 | 强力开源 VLM 家族，动态切图 | 对照：思路和 Qwen-VL 接近，本课不重复 |
| [hiyouga/LlamaFactory](https://github.com/hiyouga/LlamaFactory) | 76.3k | 2026-11 | 100+ 模型的 SFT / LoRA / DPO 一站式框架，支持 Qwen3-VL | 工业微调首选，第 5 课云端格给出命令 |
| [modelscope/ms-swift](https://github.com/modelscope/ms-swift) | 16.2k | 2026-11 | 魔搭的训练框架，600+ 模型、多模态 SFT/GRPO | 对照：和 LlamaFactory 同类 |
| [vllm-project/vllm](https://github.com/vllm-project/vllm) | 97.8k | 2026-11 | 高吞吐推理服务，多模态支持完整 | 第 7 课云端可选格：起 OpenAI 兼容服务 |
| [mlfoundations/open_clip](https://github.com/mlfoundations/open_clip) | 14.3k | 2026-11 | CLIP 开源复现与大规模训练 | 第 2 课对照；本课直接用 transformers 加载 CLIP / SigLIP2 |
| [illuin-tech/colpali](https://github.com/illuin-tech/colpali) | 2.9k | 2026-09 | 用 VLM 的 patch 向量做文档检索（晚交互） | 第 9 课讲原理并手写 MaxSim |

选型理由一句话：**训练要能看清每一层、能在本机跑完——minimind-v；推理要贴近真实生产——Qwen3-VL**。nanoVLM 同样小巧，但近一年没更新，且 minimind-v 的 LLM 主干正是 minimind 课训出来的那个，两门课能接起来。

```python
import subprocess
head = subprocess.run(["git", "log", "-1", "--format=%h %cd", "--date=short"], capture_output=True, text=True).stdout.strip()
ss.kv({"课程仓库": "jingyaogong/minimind-v", "本机 clone 的提交": head, "当前目录": os.getcwd(),
       "关键文件": "model/model_vlm.py · dataset/lm_dataset.py · trainer/train_pretrain_vlm.py · trainer/train_sft_vlm.py · eval_vlm.py"}, "训练主线仓库")
ss.note("整个训练主线的核心改动集中在 `model/model_vlm.py` 和两个 `trainer/*.py` 中；后面第 3–5 课会直接读这些文件的源码并真跑训练。")
```

> 思考：既然工业界普遍用 Qwen3-VL / InternVL 这类 2B–72B 模型，为什么学习阶段还要先用 65M 的 minimind-v 走一遍训练，而不是直接拿 Qwen3-VL-2B 从零复现对齐预训练？

## 四、环境检查与要下载的东西
本课用独立的 Python 环境（torch 2.8 + transformers 4.57，后者原生支持 Qwen3-VL）。下面先看环境，再列出整门课要下的模型——数字是从 ModelScope 的文件列表接口实时查的。

```python
import torch, transformers
ss.env_info()
need = [("minimind-v 视觉编码器 SigLIP2-B/32", L.VE_REPO, ()), ("minimind-v 官方权重（llm / pretrain_vlm / sft_vlm）", L.V_REPO, ("llm_768.pth", "pretrain_vlm_768.pth", "sft_vlm_768.pth")),
        ("CLIP ViT-B/32", L.CLIP_REPO, ("pytorch_model.bin",)), ("SigLIP2-B/16", L.SIGLIP2_REPO, ("model.safetensors",)), ("Qwen3-VL-2B-Instruct", L.QWEN_REPO, ("model.safetensors",))]
rows = []
for name, repo, only in need:
    size = sum(s for p, s in L.ms_files(repo) if ((p in only) if only else not p.endswith(L.SKIP)))
    rows.append([name, repo, f"{size / 1e9:.2f} GB"])
ss.table(rows, cols=["用途", "ModelScope 仓库", "大小"], title=f"整门课要下的模型（transformers {transformers.__version__} · torch {torch.__version__}）")
ss.note("所有权重按需下载并缓存：前 5 课只需不到 1 GB 的小权重，第 6 课才会下载约 4.3 GB 的 Qwen3-VL-2B，笔记本也能完整跑通。")
```

> 思考：Qwen3-VL-2B 只有 2B 参数，文件却有 4.3GB。按 bf16 每个参数 2 字节算对得上吗？如果换成 4-bit 量化，大概多大？

## 五、先拆一个 VLM 看看零件有多大
把 minimind-v 的官方 SFT 权重加载起来（第一次会下视觉编码器约 190MB、权重约 140MB），按模块数参数。

```python
v = L.load_v("sft_vlm")
groups = {"视觉编码器 SigLIP2（冻结）": "vision_encoder.", "投影层 vision_proj": "vision_proj.", "LLM 主干": "model.", "lm_head（与词嵌入共享）": "lm_head."}
cnt = {k: sum(p.numel() for n, p in v.named_parameters() if n.startswith(pre)) / 1e6 for k, pre in groups.items()}
ss.bars({k: round(c, 2) for k, c in cnt.items()}, title="minimind-v 各部分参数量（百万）", unit="M")
ss.note(f"视觉 token 数 = {v.config.image_token_len}（256×256 / 32×32）；图像占位符 = {v.config.image_special_token}，id = {v.config.image_ids}。"
        "投影层只占全模型不到 1%，却是对齐阶段唯一在学的部分。")
```

> 思考：lm_head 和词嵌入共享权重时，`named_parameters()` 只会列一次。上面「lm_head」那一栏是 0 还是 2500 万？为什么？

**动手改一改**：把上面代码里的 `L.load_v("sft_vlm")` 改成 `L.load_v("pretrain_vlm")`，并打印 `list(v.vision_proj.named_parameters())` 的形状 → **预期**：各模块参数量完全一致，但你可以直接看到投影层只是两个 768×768 的线性矩阵加偏置和 LayerNorm → **说明**：对齐预训练与 SFT 共享完全相同的网络结构，差别只在「哪些参数可训、喂什么数据」。

## 对照与防坑
- **小实验 vs 工业实战**：本课用 65M 的 minimind-v（固定 64 个视觉 token）走通训练闭环，用 2B 的 Qwen3-VL（动态分辨率）体验生产推理；工业界 7B–72B 模型在预训练和 SFT 阶段往往会解冻更多 LLM 层甚至联合微调视觉编码器，并引入高分辨率切图与偏好对齐（DPO/GRPO）。
- **常见坑 1**：把 CLIP 的单个全局向量直接喂给 LLM，导致丢掉空间位置与细粒度文字信息。
- **常见坑 2**：刚接上随机初始化的 projector 就全参解冻 LLM，大梯度会瞬间冲坏语言主干的对话能力。

# 4 对齐预训练：冻住两头，只训投影层
<!-- minutes: 20 -->
<!-- know: 模态对齐预训练, 冻结策略, 投影层训练, 图像信息增益, 错配对照实验 -->

刚接上的投影层是随机初始化的：它吐给 LLM 的 64 个「视觉 token」是乱码。就像让一位说外语的摄影师（SigLIP）和一位中文作家（LLM）搭档，中间只配了个刚上岗的新手翻译（投影层）——如果第一天就让作家跟着新手的胡言乱语改自己的语言习惯（解冻 LLM），初期乱码产生的巨大梯度几百步就会把预训练好的语言能力冲坏。因此对齐预训练必须**冻住眼睛和大脑、只训中间翻译官**（可训练参数仅约 118 万，占全模型 1.6 亿参数的 0.7%），先让投影层学会把 SigLIP 特征翻译成 LLM 读得懂的 token。
这一课在本机用 4500 条图文描述真训一遍（约 3 分钟），再用一个干净的对照实验量化「图像到底帮了模型多少」。

## 数据：一张图 + 一段描述
`pretrain_i2t.parquet` 有 127 万条、4.3GB。parquet 是列式格式，文件尾部有元数据，记录每个 row group（这里每 5000 条一组）在文件里的字节位置。所以不用下整个文件：先用 HTTP Range 读尾部元数据，再只读第 0 个 row group（约 18MB）。

```python
import mm_lab as L, json, os
src = L.fetch_parquet("pretrain_i2t.parquet", groups=(0,))
train_pq, val_pq = L.split_parquet(src, 4500, 500, "pt")
rows = L.read_rows(val_pq, 4)
ss.table([[i, r["conversations"][0]["content"].replace("<image>", "〈图〉"), r["conversations"][1]["content"][:120] + "…"] for i, r in enumerate(rows)],
         cols=["#", "user", "assistant（截断）"], title="对齐数据长这样：各种问法的「描述这张图」+ 一段长描述（中英混合）")
ss.image([r["image"] for r in rows], title="这 4 条对齐数据的图（256×256）", caption=[f"#{i}" for i in range(len(rows))])
ss.note("看表格里的 `user` 和 `assistant`：对齐数据几乎全是单一的「描述这张图」指令配上详尽描述，目的是让投影层把视觉特征映射到 LLM 熟悉的描述词空间，而不是教复杂推理。")
```

> 思考：同一张图在数据里常常出现两次（一条英文描述、一条中文描述）。这对对齐有什么好处？切训练 / 验证集时要注意什么？

## 冻结策略：三档 `--freeze_llm`
`trainer/trainer_utils.py` 的 `init_vlm_model` 先把所有参数冻住、只放开 `vision_proj`，再按 `freeze_llm` 决定额外解冻哪些层。视觉塔在任何一档都不训练。先看本课训练脚本的核心参数含义：

| 参数 | 含义 | 本课默认值 | 调大 / 调小会怎样 |
|-|-|-|-|
| `--freeze_llm` | 冻结档位（2 只训投影层，1 解冻首尾层，0 全解冻 LLM） | `2`（预训练） | 档位越小可训参数越多，拟合越快，但初期随机 projector 梯度容易冲坏 LLM |
| `--learning_rate` | 优化器峰值学习率 | `4e-4` | 只训投影层时需较大学习率快速收敛；若解冻 LLM 必须降到 `5e-6 ~ 1e-5` |
| `--batch_size` | 每步全局样本数 | `16`（本机）/ `32`（云端） | 调大梯度更稳、显存占用增加；通常需同步微调学习率 |
| `--from_weight` | 初始化语言主干权重 | `llm`（纯文本预训练权重） | 决定 LLM 的起始语言先验，对齐阶段只在其上「接眼睛」 |

下面真的建三次模型，数可训练参数。

```python
L.file_src("trainer/trainer_utils.py", "def init_vlm_model", n=30, title="trainer/trainer_utils.py · init_vlm_model", mark_words=("requires_grad",))
from model.model_vlm import VLMConfig
from trainer.trainer_utils import init_vlm_model
import contextlib, io
os.makedirs("out", exist_ok=True)
if not os.path.exists("out/llm_768.pth"):
    os.symlink(os.path.abspath(L.v_weights("llm_768.pth")), "out/llm_768.pth")
rows = []
for f, what in [(2, "只训 projector（预训练默认）"), (1, "projector + LLM 首尾层（SFT 默认）"), (0, "projector + 整个 LLM")]:
    with contextlib.redirect_stdout(io.StringIO()):
        m, _, _ = init_vlm_model(VLMConfig(hidden_size=768, num_hidden_layers=8), from_weight="llm", tokenizer_path="./model",
                                 vision_model_path=L.VE_DIR, save_dir="out", device="cpu", freeze_llm=f)
    tr = sum(p.numel() for p in m.parameters() if p.requires_grad)
    rows.append([f, what, f"{tr / 1e6:.2f} M", f"{tr / sum(p.numel() for p in m.parameters()):.1%}"])
ss.table(rows, cols=["--freeze_llm", "解冻了什么", "可训练参数", "占全模型"], title="三档冻结策略的真实参数量（全模型含冻结的视觉塔）")
ss.note("盯「占全模型」一列：`freeze_llm=2` 仅训练 0.7% 的参数（约 1.18M 的投影层），既保护了语言主干不被随机梯度冲坏，也让本机几分钟跑完一轮成为可能。")
```

> 思考：即使全解冻（`freeze_llm=0`），可训练参数也只占全模型的约 41%——剩下的是始终冻结的视觉塔（约 95M）。另外，对齐阶段为什么敢用 4e-4 这么大的学习率（SFT 只用 5e-6）？

## 训练前先量一个基线：图像现在有用吗
怎么判断「模型在用图」？一个干净的对照实验：在验证集上算两次 loss——一次图文正确配对，一次把一个 batch 里的图片**错位**（第 i 条配第 i−1 条的图）。错图时能预测对的部分只能来自语言先验（「这张图片展示了……」这类套话），所以
**图像信息增益 = loss(错图) − loss(原图)**。
随机初始化的投影层，增益应该是 0。

```python
base = L.load_v(path="out/official/llm_768.pth")
a, b = L.v_loss(base, val_pq, n=64), L.v_loss(base, val_pq, n=64, shuffle=True)
ss.kv({"原图 loss": f"{a:.3f}", "错图 loss": f"{b:.3f}", "图像信息增益": f"{b - a:.3f}"}, "训练前（LLM 权重 + 随机 projector）")
ss.note("盯「图像信息增益」：未对齐时数值接近 0（甚至略负），说明模型给对图和给错图的预测损失几乎一样——随机投影层吐出的视觉 token 对 LLM 来说就是纯噪声。")
```

> 思考：为什么基线对照实验用「把 batch 里的图片错位」而不是「把图片换成全黑图」来算图像信息增益？（提示：从特征分布和统计量是否越界的角度想。）

## 本机对齐预训练（实时曲线）
4500 条 × 1 epoch，batch 16，约 280 步。从 `llm_768.pth`（minimind 课训出来的那个 64M 语言模型）出发，只训投影层，权重存到 `out/pretrain_vlm_768.pth`（官方权重在 `out/official/`，不会覆盖）。

```python long
pts = ss.train_live(f"python train_pretrain_vlm.py --data_path ../{train_pq} --epochs 1 --batch_size 16 --log_interval 10 "
                    f"--save_dir ../out --from_weight llm --freeze_llm 2 --num_workers 0 --device {ss.device()}",
                    cwd="trainer", title="对齐预训练（4500 条，只训 projector）")
ss.kv({"起始 loss": pts[0][1], "最终 loss": pts[-1][1], "步数": pts[-1][0]}, "训练结果")
ss.note("训练曲线前 50 步下降最快，之后趋于平缓：前段主要在压掉随机投影层带来的分布偏移，后段才开始细化具体视觉语义的对齐。")
```

> 思考：loss 只从 2.9 降到 2.7 左右，看起来很少。但 LLM 已经是一个好的语言模型——大部分 token（标点、套话、语法）不看图也能猜。真正要学的那部分信息有多大？下一格量一下。

## 对齐了吗：三个模型的图像信息增益
同一个验证集、同一个错位方式，比较随机 projector、你刚训的、作者用全量 127 万条训的官方 `pretrain_vlm`。

```python
res = {}
for name, kw in [("随机 projector", dict(path="out/official/llm_768.pth")), ("我的对齐（4500 条）", dict(path="out/pretrain_vlm_768.pth")),
                 ("官方对齐（127 万条全量）", dict(weight="pretrain_vlm"))]:
    m = L.load_v(**kw)
    a, b = L.v_loss(m, val_pq, n=64), L.v_loss(m, val_pq, n=64, shuffle=True)
    res[name] = (a, b)
ss.table([[k, f"{a:.3f}", f"{b:.3f}", f"{b - a:.3f}"] for k, (a, b) in res.items()], cols=["模型", "原图 loss", "错图 loss", "图像信息增益"], title="500 条没参与训练的验证集（前 64 条）")
ss.bars({k: round(b - a, 3) for k, (a, b) in res.items()}, title="图像信息增益：越大说明模型越依赖真实图像")
ss.note("盯「图像信息增益」柱状图：只用 4500 条本机训 3 分钟，增益就从 ~0 跃升到明显正值；再对照 127 万条的官方权重，能直观看到数据规模把「看图能力」又拉高了一大截。")
```

> 思考：官方模型的「错图 loss」也比随机 projector 低。既然 LLM 是冻结的，错图时它为什么也能更好？（提示：projector 还学会了输出一种「这是一张图片的描述」的通用信号。）

**动手改一改**：把上面评测里的 `n=64` 改成 `n=200`（或在对齐训练格里把 `--epochs 1` 改成 `--epochs 2` 重跑并重新测增益）→ **预期**：`n=200` 时三档模型的增益排序不变、方差更小；多训 1 epoch 后本机模型的图像信息增益继续小幅上升但很快受限于 4500 条数据量 → **说明**：对齐阶段的数据多样性比单靠反复刷同一批小数据更重要。

## 看看它会说什么
对齐预训练只见过「描述这张图」，所以只拿描述任务测。注意：这个阶段 LLM 没变，回答的格式和语气完全来自原来的语言模型。

```python
mine = L.load_v(path="out/pretrain_vlm_768.pth")
off = L.load_v("pretrain_vlm")
for name, im in L.eval_images()[:3]:
    ss.compare("我的对齐（4500 条）", L.v_chat(mine, im, max_new_tokens=60), "官方对齐", L.v_chat(off, im, max_new_tokens=60), title=name)
ss.note("对比左右两栏：4500 条训出来的投影层已经能让冻结 LLM 说出主色调和大致物体，但细节常靠语言先验补全；127 万条对齐后的官方模型在主体准确度上明显更稳。")
```

> 思考：此时拿这个对齐模型去问「图里有几个人？把答案做成 JSON」，它大概率还是只会输出一段描述。为什么对齐预训练不能顺便把指令遵循也教会？

## （可选）全量对齐预训练：上云
完整 `pretrain_i2t.parquet`（4.3GB，127 万条）在单张 A10 上 1 个 epoch 约 1 小时。点运行会先报价，确认后才开机。

```python long cloud
import subprocess
subprocess.run("pip install -q modelscope -i https://mirrors.aliyun.com/pypi/simple/ && "
               "modelscope download --dataset gongjy/minimind-v_dataset pretrain_i2t.parquet --local_dir dataset && "
               "modelscope download --model gongjy/minimind-3v-pytorch llm_768.pth --local_dir out && "
               "modelscope download --model gongjy/siglip2-base-p32-256-ve --local_dir model/siglip2-base-p32-256-ve", shell=True, check=True)
ss.train_live("python train_pretrain_vlm.py --data_path ../dataset/pretrain_i2t.parquet --epochs 1 --batch_size 32 "
              "--log_interval 100 --save_dir ../out --from_weight llm --freeze_llm 2 --num_workers 4", cwd="trainer", title="全量对齐预训练（云端 A10）")
```

> 思考：云端脚本把 `--batch_size` 从本机的 16 翻倍到 32。按经验缩放规律，学习率和 warmup 步数应该怎么配合调整才不容易欠拟合或发散？

## 对照与防坑
- **小实验 vs 工业实战**：本课用 4500 条 caption 复现了「冻两头、只训投影层」的对齐机制；工业界（如 Qwen3-VL / LLaVA-OneVision）的预训练往往分成多子阶段——先仅训 projector 对齐，再解冻全模型在亿级图文交错文档、OCR 和字幕数据上做长上下文继续预训练。
- **常见坑 1**：只盯训练 loss 降了 0.2 就觉得「没学到东西」——因为大部分 token 是通用语法，必须用「原图 loss vs 错图 loss」的图像信息增益才能真实度量视觉对齐效果。
- **常见坑 2**：切分训练/验证集时若按行随机切，同一张图的中英文两条描述可能分别落进训练集和验证集，造成数据泄漏与验证指标虚高。

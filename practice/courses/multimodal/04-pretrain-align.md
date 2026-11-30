# 4 对齐预训练：冻住两头，只训投影层
<!-- minutes: 20 -->
<!-- know: 模态对齐预训练, 冻结策略, 投影层训练, 图像信息增益, 错配对照实验 -->

刚接上的投影层是随机初始化的：它吐给 LLM 的 64 个「视觉 token」是乱码。对齐预训练只做一件事——**让投影层学会把 SigLIP 的特征翻译成 LLM 读得懂的 token**。视觉塔和 LLM 都冻住，可训练参数只有约 118 万（全模型约 1.6 亿参数的 0.7%）。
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
```

> 思考：同一张图在数据里常常出现两次（一条英文描述、一条中文描述）。这对对齐有什么好处？切训练 / 验证集时要注意什么？

## 冻结策略：三档 `--freeze_llm`
`trainer/trainer_utils.py` 的 `init_vlm_model` 先把所有参数冻住、只放开 `vision_proj`，再按 `freeze_llm` 决定额外解冻哪些层。视觉塔在任何一档都不训练。下面真的建三次模型，数可训练参数。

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
```

## 本机对齐预训练（实时曲线）
4500 条 × 1 epoch，batch 16，约 280 步。从 `llm_768.pth`（minimind 课训出来的那个 64M 语言模型）出发，只训投影层，权重存到 `out/pretrain_vlm_768.pth`（官方权重在 `out/official/`，不会覆盖）。

```python long
pts = ss.train_live(f"python train_pretrain_vlm.py --data_path ../{train_pq} --epochs 1 --batch_size 16 --log_interval 10 "
                    f"--save_dir ../out --from_weight llm --freeze_llm 2 --num_workers 0 --device {ss.device()}",
                    cwd="trainer", title="对齐预训练（4500 条，只训 projector）")
ss.kv({"起始 loss": pts[0][1], "最终 loss": pts[-1][1], "步数": pts[-1][0]}, "训练结果")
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
```

> 思考：官方模型的「错图 loss」也比随机 projector 低。既然 LLM 是冻结的，错图时它为什么也能更好？（提示：projector 还学会了输出一种「这是一张图片的描述」的通用信号。）

## 看看它会说什么
对齐预训练只见过「描述这张图」，所以只拿描述任务测。注意：这个阶段 LLM 没变，回答的格式和语气完全来自原来的语言模型。

```python
mine = L.load_v(path="out/pretrain_vlm_768.pth")
off = L.load_v("pretrain_vlm")
for name, im in L.eval_images()[:3]:
    ss.compare("我的对齐（4500 条）", L.v_chat(mine, im, max_new_tokens=60), "官方对齐", L.v_chat(off, im, max_new_tokens=60), title=name)
```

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

# 7 推理优化：视觉 token 预算、KV cache、批处理与 vLLM 服务
<!-- minutes: 25 -->
<!-- know: 视觉 token 压缩, max_pixels, 首字延迟 TTFT, KV cache, 批处理吞吐, 先定位再放大, vLLM 多模态服务 -->

VLM 上线后最常见的三个问题：**慢**（首字延迟高）、**贵**（显存撑不住并发）、**看不清**（小字读错）。三者都绕不开视觉 token 数。
这一课全部用实测数字说话：同一张图在不同 `max_pixels` 下的 token 数、延迟、准确率；KV cache 开关的速度差；批处理的吞吐；以及一个工业界常用的「先看缩略图定位，再裁剪放大」的两阶段方案。先看这几种优化手段的权衡：

| 优化手段 / 参数 | 作用阶段 | 主要收益 | 代价与适用边界 |
|-|-|-|-|
| 下调 `max_pixels` | 视觉编码 + Prefill + KV | 同步降低 TTFT 与显存占用 | 降过小字清晰度拐点后，OCR/细节准确率会断崖下跌 |
| 开启 `use_cache=True`（KV cache） | Decode | 避免每步重算所有视觉 token，解码提速数倍 | 占用显存（长上下文高并发时成为主要瓶颈） |
| 视觉 token 剪枝 / 合并 | Prefill + KV | 在不缩图的情况下砍掉冗余背景 token | 误删寄存器 token（第 3 课）或小目标 patch 会掉点 |
| Continuous Batching（vLLM） | Prefill + Decode | 大幅拉高 GPU 利用率与吞吐（req/s） | 并发过高时单请求排队延迟上升 |
| 先定位再裁剪（两阶段） | 端到端链路 | 大图小字场景总视觉 token 降 50%–80% | 多一次调用，首阶段框错时需要回退机制 |

## 视觉 token 预算：max_pixels 怎么定
同一张小票，`max_pixels` 从大到小（处理器按比例缩图），每档都实测预填充时间、总时间，并判断总价读得对不对。MPS 遇到新的张量形状要先编译一次内核，所以每档跑两次取快的那次。

```python long
import mm_lab as L, re
m, proc = L.qwen()
img, gt = L.receipt(seed=2)
img = img.resize((img.size[0] * 2, img.size[1] * 2))
rows, pts_t, pts_acc = [], [], []
for mp in [1_000_000, 400_000, 200_000, 100_000, 50_000, 25_000, 12_000]:
    r = min((L.ask(img, "What is the TOTAL on this receipt? Answer with the number only.", max_new_tokens=12, max_pixels=mp) for _ in range(2)), key=lambda x: x["prefill_s"])
    ok = any(abs(float(x) - gt["total"]) < 0.01 for x in re.findall(r"\d+(?:\.\d+)?", r["text"]))
    rows.append([f"{mp:,}", r["vis_tokens"], r["prefill_s"], r["total_s"], r["text"], "✓" if ok else "✗"])
    pts_t.append([r["vis_tokens"], r["prefill_s"]]); pts_acc.append([r["vis_tokens"], int(ok)])
ss.table(rows, cols=["max_pixels", "视觉 token", "预填充 秒", "总 秒", "回答", "对错"], title=f"同一张小票（{img.size[0]}×{img.size[1]}，标准答案 {gt['total']}）")
ss.line({"预填充耗时（秒）": pts_t}, title="视觉 token 数 vs 预填充耗时（本机实测）", x="视觉 token", y="秒")
ss.note("对照表格的「对错」列和折线图：随着 `max_pixels` 下调，预填充耗时近乎线性下降，但总价准确率一直稳到某个临界点才突然掉成 ✗——上线调优就是找这个「刚好不掉点」的最低预算。")
```

> 思考：token 少到某个程度时答案突然变错。这个「断崖」的位置由什么决定？（提示：字的像素高度和 patch 大小 16×2。）一个产品里同时有照片和票据，你会怎么分别设 `max_pixels`？

## KV cache：解码为什么不必重算前文
生成第 t 个 token 时，前面所有 token 的 K、V 在上一步已经算过。缓存起来（KV cache），每步只算 1 个新 token；不缓存，每步都把整段（含几百个视觉 token）重算一遍。

```python
r1 = L.ask(img, "List every item name on this receipt.", max_new_tokens=48, max_pixels=200_000)
r0 = L.ask(img, "List every item name on this receipt.", max_new_tokens=48, max_pixels=200_000, use_cache=False)
ss.table([["开 KV cache", r1["out_tokens"], r1["total_s"], r1["tok_s"]], ["关 KV cache", r0["out_tokens"], r0["total_s"], r0["tok_s"]]],
         cols=["设置", "输出 token", "总秒", "解码 token/秒"], title=f"同一问题、同样 {r1['vis_tokens']} 个视觉 token")
ss.kv({"两次输出一致？": r1["text"] == r0["text"], "加速比": f"{r0['total_s'] / max(r1['total_s'], 1e-6):.1f}×",
       "这次 KV cache 占用": f"{r1['in_tokens'] + r1['out_tokens']} token × 112 KB ≈ {(r1['in_tokens'] + r1['out_tokens']) * 112 / 1024:.0f} MB"}, "KV cache 的代价与收益")
ss.note("盯「两次输出一致？」与「加速比」：结果完全一致，但关掉 KV cache 后每吐 1 个字都要把几百个视觉 token 全部重算一遍，速度慢了数倍；代价只是多占几十 MB 显存。")
# 拖一拖：视觉 token 压缩（保留比例）如何同时节省高并发 KV cache 与 Prefill 注意力计算量
concs = [1, 8, 16, 32, 64, 128]
def compress_budget(keep):
    toks = int(2040 * keep) + 128  # 1080p 截图 2040 视觉 token 压缩后 + 128 文本 token
    kv_gb = [(c, round(c * toks * 112 / 1024 / 1024, 2)) for c in concs]
    kv_base = [(c, round(c * (2040 + 128) * 112 / 1024 / 1024, 2)) for c in concs]
    attn_pct = (toks / (2040 + 128)) ** 2
    return ({"压缩后 KV cache (GB)": kv_gb, "未压缩基线 (GB)": kv_base},
            f"保留 {keep:.0%} 视觉 token（{int(2040 * keep)} 个）：128 并发 KV cache 从 {kv_base[-1][1]:.1f} GB 降到 {kv_gb[-1][1]:.1f} GB，自注意力矩阵计算量降为 {attn_pct:.0%}")
ss.sweep(compress_budget, [0.1, 0.25, 0.5, 0.75, 1.0], param="视觉 token 保留率", title="1080p 截图高并发服务：视觉 token 压缩率 vs KV cache 显存",
         x="并发请求数", y="KV cache（GB）", start=0.5)
ss.note("拖动滑块把保留率从 100% 降到 25%：128 并发时的 KV cache 显存直接省下超过 70%，而且由于自注意力复杂度与长度平方成正比，Prefill 注意力计算量更是降到不足一成。")
```

> 思考：KV cache 用显存换计算。并发 100 路、每路一张 1080p 截图（约 2000 视觉 token），光 KV cache 要多少显存？vLLM 的 PagedAttention 解决的是这个问题的哪一部分？

## 批处理：一次喂多张图
GPU / MPS 在 batch=1 时大部分算力闲着。把 4 个请求拼成一个 batch（左侧补齐），一次前向处理完。先空跑一次 batch 让内核编译好，再计时。

```python
imgs = [L.receipt(seed=s)[0] for s in range(4)]
q = "What is the store name? Answer briefly."
L.ask_batch(imgs, [q] * 4, max_new_tokens=16, max_pixels=200_000)
seq_t = sum(L.ask(im, q, max_new_tokens=16, max_pixels=200_000)["total_s"] for im in imgs)
b = L.ask_batch(imgs, [q] * 4, max_new_tokens=16, max_pixels=200_000)
ss.table([["逐个跑 4 次", f"{seq_t:.2f}", f"{4 / seq_t:.2f}"], ["batch=4 一次跑", f"{b['seconds']:.2f}", f"{4 / b['seconds']:.2f}"]],
         cols=["方式", "总秒", "请求/秒"], title="批处理吞吐（同样 4 个请求）")
ss.table([[i, t] for i, t in enumerate(b["texts"])], cols=["#", "batch 里每条的回答"])
ss.kv({"当前进程占用统一内存": f"{L.mem_gb():.1f} GB"}, "显存")
ss.note("盯「请求/秒」一列：把 4 张图并成一个 batch 后吞吐明显高于串行逐张跑，因为矩阵乘法把原本闲置的 GPU/MPS 计算单元吃满了。")
```

> 思考：批处理提高了吞吐，但单个请求的延迟变长了吗？在线服务为什么要用「连续批处理」（continuous batching）而不是凑齐一批再跑？

## 先定位、再放大：用更少的 token 读小字
一张 2400×1800 的大图，只有右下角一小块写着订单号和金额。两种方案：
- **A 直接看全图**：`max_pixels` 给小了字糊，给大了 token 爆；
- **B 两阶段**：先用很小的 `max_pixels` 看缩略图，让模型输出目标区域的框；再按框把原图裁出来，用高分辨率读字。

这就是很多文档 Agent、「thinking with images」类方法的基本套路。

```python
doc, ans = L.big_doc(seed=0)
q = "What is the Order ID? Answer with the ID only."
a_small = L.ask(doc, q, max_new_tokens=16, max_pixels=150_000)
a_big = L.ask(doc, q, max_new_tokens=16, max_pixels=2_000_000)
loc = L.ask(doc, 'Locate the white box that contains the Order ID. Output JSON only: [{"bbox_2d": [x1, y1, x2, y2]}]', max_new_tokens=60, max_pixels=150_000)
bb = (L.parse_json(loc["text"]) or [{}])[0].get("bbox_2d", [0, 0, 1000, 1000])
x1, y1, x2, y2 = L.to_pixels(bb, doc)
pad = 40
crop = doc.crop((max(0, x1 - pad), max(0, y1 - pad), min(doc.size[0], x2 + pad), min(doc.size[1], y2 + pad)))
b_read = L.ask(crop, q, max_new_tokens=16)
ss.table([["A · 全图 · 小 max_pixels", a_small["vis_tokens"], a_small["total_s"], a_small["text"], ans["order"] in a_small["text"]],
          ["A · 全图 · 大 max_pixels", a_big["vis_tokens"], a_big["total_s"], a_big["text"], ans["order"] in a_big["text"]],
          ["B · 两阶段（定位 + 裁剪）", loc["vis_tokens"] + b_read["vis_tokens"], round(loc["total_s"] + b_read["total_s"], 2), b_read["text"], ans["order"] in b_read["text"]]],
         cols=["方案", "视觉 token 合计", "总秒", "回答", "对"], title=f"标准答案 {ans['order']}")
ss.image([doc, crop], title="两阶段：先在缩略图上定位，再裁原图读字", caption=[f"{doc.size[0]}×{doc.size[1]} 原图", f"第二阶段读的裁剪图 {crop.size[0]}×{crop.size[1]}"],
         boxes=[[(x1, y1, x2, y2, "第一阶段预测"), (*ans["box"], "真实位置")], None])
ss.note("盯表格三行对比：方案 A 小预算快但读错，方案 A 大预算读对但视觉 token 暴涨；方案 B 用更少的总视觉 token 拿到了正确答案，且在原图上能清楚看到定位框与真实框的重合度。")
```

> 思考：两阶段方案多了一次模型调用。什么情况下它反而更慢、更贵？如果第一阶段框错了，怎么设计兜底？

**动手改一改**：把上面两阶段裁剪里的外扩边距 `pad = 40` 改成 `pad = 0`（或把定位阶段的 `max_pixels=150_000` 降到 `40_000`）再运行一次 → **预期**：`pad = 0` 时只要预测框稍微偏几个像素就会把订单号首尾字符切掉导致读错；定位预算过低则会框偏整个区域 → **说明**：两阶段方案里「适当外扩 padding」和「给第一阶段留足能看清版面结构的最低分辨率」是必不可少的工程细节。

## 生产部署：vLLM 起一个 OpenAI 兼容的多模态服务（云端可选）
本机的 `transformers` 适合学习和调试；线上一般用 vLLM：连续批处理、PagedAttention 管理 KV cache、图像预处理和前向流水线并行。它还支持**多模态前缀缓存（Prefix Caching）**：如果用户围绕同一张 1080p 截图连续追问 5 轮，vLLM 会按图片哈希复用前文已算好的 2040 个视觉 token KV，后 4 轮首字延迟大幅下降；但限制也很严格——必须从序列最开头完全一致才能命中，只要系统提示里插了动态时间戳或图片被重压缩改了字节哈希，整段缓存就会失效重算。下面这一格在云端 GPU 上起服务并压测，本机不跑。
常用参数：`--limit-mm-per-prompt` 限制每个请求的图片数，`--mm-processor-kwargs` 设 `max_pixels`，`--max-model-len` 决定 KV cache 预留。

```python long cloud
import subprocess, time, base64, io, concurrent.futures as cf
subprocess.run("pip install -q vllm -i https://mirrors.aliyun.com/pypi/simple/ && pip install -q modelscope && "
               "modelscope download --model Qwen/Qwen3-VL-2B-Instruct --local_dir models/Qwen3-VL-2B-Instruct", shell=True, check=True)
srv = subprocess.Popen("vllm serve models/Qwen3-VL-2B-Instruct --served-model-name qwen3-vl --max-model-len 8192 "
                       "--limit-mm-per-prompt '{\"image\": 4}' --mm-processor-kwargs '{\"max_pixels\": 1003520}' --port 8000", shell=True)
from openai import OpenAI
cli = OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="none")
for _ in range(120):
    try: cli.models.list(); break
    except Exception: time.sleep(5)
def b64(im):
    buf = io.BytesIO(); im.save(buf, format="PNG"); return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
def one(s):
    im, gt = L.receipt(seed=s)
    t = time.time()
    r = cli.chat.completions.create(model="qwen3-vl", max_tokens=16, messages=[{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": b64(im)}}, {"type": "text", "text": "What is the TOTAL? Number only."}]}])
    return time.time() - t, r.choices[0].message.content, gt["total"]
t0 = time.time()
with cf.ThreadPoolExecutor(16) as ex:
    res = list(ex.map(one, range(64)))
ss.kv({"64 个请求 · 16 并发 总耗时": f"{time.time() - t0:.1f} 秒", "吞吐": f"{64 / (time.time() - t0):.1f} 请求/秒",
       "平均延迟": f"{sum(r[0] for r in res) / len(res):.2f} 秒", "总价读对": f"{sum(str(r[2]) in r[1] for r in res)}/64"}, "vLLM 压测（云端 GPU）")
ss.note("看 16 并发下的吞吐与平均延迟：vLLM 通过 Continuous Batching 和 PagedAttention 把多路请求的 prefill/decode 拼成动态批次，吞吐远高于单进程串行 `transformers`。")
srv.terminate()
```

> 思考：为什么生产部署 vLLM 时一定要显式配 `--limit-mm-per-prompt` 和 `--mm-processor-kwargs` 的 `max_pixels`？如果放任调用方随意传 20 张 4K 图，服务会发生什么？

## 对照与防坑
- **小实验 vs 工业实战**：单机 `transformers` 用来测单图 `max_pixels` 拐点和验证两阶段裁剪逻辑；生产服务则交给 vLLM / SGLang，并叠加 Prefix Caching（复用的系统提示与多轮对话里的历史图片 KV 不必重复算）与 FP8/AWQ 量化。
- **常见坑 1**：做两阶段定位裁剪时不加 `pad` 外扩，模型框偏 5 个像素就把关键数字切没了。
- **常见坑 2**：压测多模态服务只测纯文本请求或只测固定 256×256 小图，结果上线后真实用户上传高分辨率长图直接把 KV cache 打爆 OOM。

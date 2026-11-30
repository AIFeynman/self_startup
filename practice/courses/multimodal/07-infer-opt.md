# 7 推理优化：视觉 token 预算、KV cache、批处理与 vLLM 服务
<!-- minutes: 25 -->
<!-- know: 视觉 token 压缩, max_pixels, 首字延迟 TTFT, KV cache, 批处理吞吐, 先定位再放大, vLLM 多模态服务 -->

VLM 上线后最常见的三个问题：**慢**（首字延迟高）、**贵**（显存撑不住并发）、**看不清**（小字读错）。三者都绕不开视觉 token 数。
这一课全部用实测数字说话：同一张图在不同 `max_pixels` 下的 token 数、延迟、准确率；KV cache 开关的速度差；批处理的吞吐；以及一个工业界常用的「先看缩略图定位，再裁剪放大」的两阶段方案。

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
```

> 思考：两阶段方案多了一次模型调用。什么情况下它反而更慢、更贵？如果第一阶段框错了，怎么设计兜底？

## 生产部署：vLLM 起一个 OpenAI 兼容的多模态服务（云端可选）
本机的 `transformers` 适合学习和调试；线上一般用 vLLM：连续批处理、PagedAttention 管理 KV cache、图像预处理和前向流水线并行。下面这一格在云端 GPU 上起服务并压测，本机不跑。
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
srv.terminate()
```

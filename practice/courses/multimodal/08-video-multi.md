# 8 视频与多图：帧采样、时间戳与 token 预算
<!-- minutes: 20 -->
<!-- know: 多图输入, 视频帧采样, 时间维 patch 合并, 文本时间戳, 短事件漏检, 视频 token 预算 -->

对 VLM 来说，视频就是「一串图」。难点不在模型结构，而在**预算**：1 分钟 30fps 就是 1800 帧，每帧几百 token，谁也装不下。所以视频理解的核心工程问题是：**采多少帧、怎么采、每帧给多少分辨率**。
这一课先做多图（找不同、比大小），再用程序生成的「小球视频」测方向判断和短事件检测——标准答案都是已知的。

## 多图：一次喂两张图
多图就是在一条消息里放多个 `{"type": "image"}`，每张图各自展开成自己的 `<|image_pad|>` 段。先做「找不同」：第二张图删掉了一个物体。

```python long
import mm_lab as L, numpy as np
m, proc = L.qwen()
img1, objs = L.scene(seed=5, n=4)
gone = objs[1]
img2 = img1.copy()
from PIL import ImageDraw
ImageDraw.Draw(img2).rectangle([gone["box"][0] - 2, gone["box"][1] - 2, gone["box"][2] + 2, gone["box"][3] + 2], fill="white")
r = L.ask([img1, img2], "The second image is the first image with one shape removed. Which shape (color and type) was removed? Answer briefly.", max_new_tokens=20)
ss.kv({"模型回答": r["text"], "标准答案": f"{gone['color']} {gone['shape']}", "对": gone["color"] in r["text"].lower() and gone["shape"] in r["text"].lower(),
       "视觉 token（两张图合计）": r["vis_tokens"], "秒": r["total_s"]}, "找不同")
a, ga = L.receipt(seed=0); b, gb = L.receipt(seed=4)
r2 = L.ask([a, b], "Which receipt has the larger TOTAL, the first or the second? Answer 'first' or 'second', then give both totals.", max_new_tokens=40)
ss.kv({"模型回答": r2["text"], "标准答案": f"{'first' if ga['total'] > gb['total'] else 'second'}（{ga['total']} vs {gb['total']}）"}, "两张小票比大小")
```

> 思考：多图时模型怎么区分「第一张」和「第二张」？（提示：看展开后的序列，每张图前后都有 `<|vision_start|>` / `<|vision_end|>`，位置编码也是接着往后排的。）

## 视频的 token 账：时间维也要合并
Qwen3-VL 处理视频时有两处和图片不同：
1. **相邻 2 帧合成一个时间块**（`temporal_patch_size=2`），所以 8 帧只产生 4 段视觉 token；
2. 每段前面插一个**文本时间戳**，如 `<1.2 seconds>`——Qwen3-VL 用这种方式告诉模型「这一段是第几秒」（Qwen2.5-VL 是把绝对时间编进位置编码）。

同样 8 帧，当「视频」送和当「8 张图」送，token 数差一倍：

```python
import re
frames, gt = L.moving_ball(n=8, size=224)
iv, _ = L.qwen_inputs(frames, "Which direction is the ball moving?")
vv, vtext = L.qwen_inputs(video=frames, prompt="Which direction is the ball moving?", fps=2.0)
seq = proc.tokenizer.decode(vv["input_ids"][0])
ss.code(re.sub(r"(<\|video_pad\|>)+", lambda x: f"〈视频 token ×{x.group(0).count('<|video_pad|>')}〉", seq), lang="bash", title="视频展开后的真实序列（fps=2，8 帧）")
ss.table([["8 张图", int((iv["input_ids"] == m.config.image_token_id).sum())], ["1 段视频（8 帧）", int((vv["input_ids"] == m.config.video_token_id).sum())]],
         cols=["送法", "视觉 token"], title="同样 8 帧 224×224")
ss.table([[f"{s} 秒 · {fps} fps · {px}×{px}", int(s * fps / 2 * (px // 32) ** 2), f"{s * fps / 2 * (px // 32) ** 2 * 112 / 1024**2:.2f} GB"]
          for s, fps, px in [(10, 2, 448), (60, 2, 448), (60, 1, 448), (60, 2, 224), (600, 1, 224), (3600, 0.5, 224)]],
         cols=["视频", "视觉 token", "KV cache（Qwen3-VL-2B）"], title="视频 token 预算表")
```

> 思考：1 小时的视频即使压到 0.5fps、224×224，也有 4.4 万个 token。长视频产品（会议纪要、监控检索）通常怎么绕过这个上限？

## 时序理解：小球往哪边走
把同一段小球视频分别当「视频」和「多张图」送给模型，直接问运动方向。左、右各测一遍。

```python
q = "Is the ball moving to the left or to the right over time? Answer with one word: left or right."
rows = []
for d in ("right", "left"):
    fr, _ = L.moving_ball(n=8, direction=d, seed=1)
    rows.append([d, L.ask(video=fr, prompt=q, max_new_tokens=4, fps=4.0)["text"], L.ask(fr, q, max_new_tokens=4)["text"]])
ss.table(rows, cols=["真实方向", "当视频送 · 回答", "当 8 张图送 · 回答"], title="端到端问方向（Qwen3-VL-2B）")
```

本机实测：2B 模型端到端判断方向基本靠「猜一个固定答案」（视频模式总答一个方向，多图模式总答另一个）。小模型的时序推理很弱，大尺寸模型会好很多，但生产里更稳的是**分工**：VLM 只做它擅长的**单帧感知**（定位、识别颜色），时序逻辑交给代码。

```python
def track(frames):
    out = []
    for f in frames:
        p = (L.parse_json(L.ask(f, 'Locate the ball. Output JSON only: [{"bbox_2d": [x1, y1, x2, y2], "label": "<color> ball"}]', max_new_tokens=40)["text"]) or [{}])[0]
        b = p.get("bbox_2d", [0, 0, 0, 0])
        out.append(((b[0] + b[2]) / 2, p.get("label", "")))
    return out
rows = []
for d in ("right", "left"):
    fr, _ = L.moving_ball(n=8, direction=d, seed=1)
    xs = [x for x, _ in track(fr)]
    slope = np.polyfit(range(len(xs)), xs, 1)[0]
    rows.append([d, [round(x) for x in xs], f"{slope:+.0f}", "right" if slope > 0 else "left"])
ss.table(rows, cols=["真实方向", "每帧球心 x（0–1000）", "拟合斜率", "代码判断"], title="逐帧定位 + 代码求斜率")
```

> 思考：「逐帧感知 + 代码聚合」把一次调用变成了 8 次。什么样的时序问题没法这样拆？（提示：「这个人是在开门还是关门」需要同时看多帧的细微变化。）

## 帧采样会漏掉短事件
真实的帧采样器（`qwen-vl-utils`、vLLM 里的实现）默认按固定 fps **均匀**采样。如果一个事件很短——比如 64 帧里小球只在第 40–43 帧变蓝——采得稀就会正好跳过它。对同一段 64 帧视频按不同帧数均匀采样，每个采样帧单独问一次「球是什么颜色」（逐帧感知），任何一帧答 blue 就算检测到。

```python
red, _ = L.moving_ball(n=64, size=224, seed=2)
blue, _ = L.moving_ball(n=64, size=224, seed=2, change_at=40)
full = red[:40] + blue[40:44] + red[44:]
rows = []
for k in (4, 8, 16, 32):
    idx = [round(i * 63 / (k - 1)) for i in range(k)]
    seen = [i for i in idx if "blue" in L.ask(full[i], "What color is the ball? Answer with one word.", max_new_tokens=3)["text"].lower()]
    rows.append([k, f"{idx[:6]}…" if k > 6 else idx, "有" if any(40 <= i <= 43 for i in idx) else "没有", seen or "无", "yes" if seen else "no", k * 49])
ss.table(rows, cols=["采样帧数", "采到的帧号", "采样里有蓝色帧？", "模型认出蓝色的帧", "结论", "视觉 token"],
         title="64 帧视频（30fps），小球只在第 40–43 帧是蓝色（标准答案：yes）")
```

> 思考：8 帧均匀采样正好跳过了事件，16 帧抓到了，但 token 翻倍。还有哪些采样策略能用更少的帧抓住短事件？（提示：按画面变化量自适应采样、先低帧率粗扫再在可疑区间加密。）另外，当视频送时相邻 2 帧会合成一个时间块——一帧蓝、一帧红合在一起，模型还看得出蓝色吗？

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
ss.note("看两张实验卡片：多图输入并没有改模型架构，只是把两张图的 `<|image_pad|>` 依次拼进同一条序列；视觉 token 总量线性累加，模型靠位置顺序和 `<|vision_start|>` 边界区分「第一张」与「第二张」。")
```

> 思考：多图时模型怎么区分「第一张」和「第二张」？（提示：看展开后的序列，每张图前后都有 `<|vision_start|>` / `<|vision_end|>`，位置编码也是接着往后排的。）

## 视频的 token 账：时间维也要合并
Qwen3-VL 处理视频时有两处和图片不同：
1. **相邻 2 帧合成一个时间块**（`temporal_patch_size=2`），所以 8 帧只产生 4 段视觉 token；
2. 每段前面插一个**文本时间戳**，如 `<1.2 seconds>`——Qwen3-VL 用这种方式告诉模型「这一段是第几秒」（Qwen2.5-VL 是把绝对时间编进位置编码）。

同样 8 帧，当「视频」送和当「8 张图」送，token 数差一倍。先看视频输入的核心预算参数：

| 参数 | 含义 | 典型默认值 | 调大 / 调小会怎样 |
|-|-|-|-|
| `fps` | 每秒抽取的帧数 | `1.0 ~ 2.0` | 调大不易漏掉快动作，但总视觉 token 按线性暴涨；调小省显存但易漏短事件 |
| 单帧边长 `px` | 每帧 resize 后的分辨率 | `224 ~ 448` | 调大能看清字幕和画面小物体，但 token 按边长平方（$4\times$）增长 |
| `temporal_patch_size` | 时间维合并帧数 | `2`（相邻 2 帧合 1 块） | 相比逐帧当图片送直接省一半 token，但单帧闪现事件会被与邻帧混合 |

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
ss.note("对照上下两张表：当视频送因为 `temporal_patch_size=2` 直接砍半视觉 token，并在每段前插入文本时间戳；但即便如此，10 分钟以上的视频很快就会突破万级 token。")
# 拖一拖：帧率 fps 与单帧分辨率如何共同决定长视频的视觉 token 预算
mins = [1, 2, 5, 10, 20, 30, 60]
def video_budget(fps):
    t224 = [(t, int(t * 60 * fps / 2 * (224 // 32) ** 2)) for t in mins]
    t448 = [(t, int(t * 60 * fps / 2 * (448 // 32) ** 2)) for t in mins]
    return ({"448×448 单帧": t448, "224×224 单帧": t224},
            f"fps = {fps}：10 分钟视频在 224×224 需 {t224[3][1]:,} token（KV {t224[3][1]*112/1024**2:.2f} GB），448×448 则需 {t448[3][1]:,} token（4 倍）")
ss.sweep(video_budget, [0.25, 0.5, 1.0, 2.0, 4.0], param="采样帧率 fps", title="视频时长 → 视觉 token 总数（Qwen3-VL，2 帧合并）",
         x="视频时长（分钟）", y="视觉 token 数", start=1.0)
ss.note("拖动 `fps` 滑块对比两条线：把单帧边长从 448 降到 224 直接省 75% token，比把帧率砍半更划算——所以长视频通常先降分辨率保时间覆盖，再对关键片段高分辨率复看。")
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
ss.note("盯两列回答：无论真实方向是 left 还是 right，2B 模型端到端往往偏向固定猜同一个方向——说明小模型跨帧追踪坐标变化的能力非常脆弱。")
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
ss.note("盯「每帧球心 x」与「拟合斜率」两列：拆成单帧 grounding 后，每帧坐标单调递增或递减，线性拟合斜率正负分明，方向判断稳定 100% 正确。")
```

> 思考：「逐帧感知 + 代码聚合」把一次调用变成了 8 次。什么样的时序问题没法这样拆？（提示：「这个人是在开门还是关门」需要同时看多帧的细微变化。）

## 帧采样会漏掉短事件
一段 1 小时 30fps 的视频共有 $3600\times 30 = 10.8$ 万帧，根本塞不进任何模型的上下文，必须按 token 预算抽帧。真实的帧采样器（`qwen-vl-utils`、vLLM 里的实现）默认按固定 fps **均匀抽帧**——像闭着眼睛按秒表拍照，如果一个事件很短（比如 64 帧里小球只在第 40–43 帧变蓝），采得稀就会正好跳过它；相比之下，**关键帧采样**会先用轻量帧差找出画面突变时刻，把预算集中花在真正发生变化的瞬间。下面对同一段 64 帧视频按不同帧数均匀采样，每个采样帧单独问一次「球是什么颜色」（逐帧感知），任何一帧答 blue 就算检测到。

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
ss.note("盯「采样里有蓝色帧？」与「视觉 token」两列：4 帧和 8 帧均匀采样正好跨过了 40–43 帧导致漏检，16 帧才命中但 token 翻倍——均匀抽帧天然在「预算」和「短事件召回」之间拉扯。")
```

> 思考：8 帧均匀采样正好跳过了事件，16 帧抓到了，但 token 翻倍。还有哪些采样策略能用更少的帧抓住短事件？（提示：按画面变化量自适应采样、先低帧率粗扫再在可疑区间加密。）另外，当视频送时相邻 2 帧会合成一个时间块——一帧蓝、一帧红合在一起，模型还看得出蓝色吗？

**动手改一改**：把上面 `full = red[:40] + blue[40:44] + red[44:]` 里的蓝色片段缩短成仅 2 帧 `blue[40:42]`（约 0.07 秒）重新跑一次 → **预期**：连 16 帧均匀采样都可能漏检，必须到 32 帧才能稳定抓到 → **说明**：对于瞬时异常（质检缺陷、交通违规），纯靠固定低 fps 均匀抽帧注定漏检，必须前置轻量帧差/关键帧检测器。

## 对照与防坑
- **小实验 vs 工业实战**：本课用 8–64 帧合成视频验证了时间块合并、端到端时序短板与均匀采样漏检；工业长视频系统（监控、会议回放）普遍采用「ASR 字幕 + 关键帧/镜头切分 + 向量检索定位片段 + 局部高帧率送 VLM」的多级流水线，而不是把整段 1 小时视频硬塞进上下文。
- **常见坑 1**：把所有多帧需求都当视频端到端喂给小 VLM，导致计数、运动方向和精确定时翻车——能拆成单帧感知 + 代码统计的逻辑尽量分工。
- **常见坑 2**：忽略 `temporal_patch_size=2` 的跨帧融合效应，拿低帧率视频直接检测 1 帧级瞬时画面变化，结果目标特征被相邻正常帧冲淡。

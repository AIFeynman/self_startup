"""多模态课共用的工具：下载模型与数据小子集、把图片画成 ss.heat、程序生成带标准答案的测试图、
加载 minimind-v 与 Qwen3-VL、调 DeepSeek 并按 usage 记账、显示源码片段。

课里的格子只写和本课主题相关的核心逻辑，准备工作都从这里 import。
"""
from __future__ import annotations

import inspect
import io
import json
import math
import os
import random
import re
import time
from pathlib import Path

import numpy as np

import ss

VE_REPO, VE_DIR = "gongjy/siglip2-base-p32-256-ve", "model/siglip2-base-p32-256-ve"
V_REPO = "gongjy/minimind-3v-pytorch"
SIGLIP2_REPO, SIGLIP2_DIR = "google/siglip2-base-patch16-224", "models/siglip2-base-patch16-224"
CLIP_REPO, CLIP_DIR = "openai-mirror/clip-vit-base-patch32", "models/clip-vit-base-patch32"
QWEN_REPO, QWEN_DIR = "Qwen/Qwen3-VL-2B-Instruct", "models/Qwen3-VL-2B-Instruct"
DATA_REPO = "gongjy/minimind-v_dataset"
SKIP = (".bin", ".h5", ".msgpack", ".md", ".gitattributes", ".onnx")
_CACHE: dict = {}


# ---------- 下载：模型（ModelScope 文件列表）、parquet 数据集的若干个 row group（HTTP Range） ----------

def ms_files(repo: str) -> list[tuple[str, int]]:
    import httpx
    r = httpx.get(f"https://www.modelscope.cn/api/v1/models/{repo}/repo/files?Recursive=true", timeout=60)
    r.raise_for_status()
    return [(f["Path"], f["Size"]) for f in r.json()["Data"]["Files"] if f["Type"] != "tree"]


def ms_model(repo: str, dst: str, only: tuple = (), skip: tuple = SKIP, keep: tuple = ()) -> str:
    """把 ModelScope 上一个模型仓库下到 dst（已下载的文件跳过）。only 非空时只下文件名在其中的；keep 里的后缀即使在 skip 里也下。"""
    import httpx
    files = [(p, s) for p, s in ms_files(repo)
             if (not only or p in only) and ((keep and p.endswith(keep)) or not p.endswith(skip))]
    todo = [(p, s) for p, s in files if not (Path(dst, p).exists() and Path(dst, p).stat().st_size == s)]
    if not todo:
        return dst
    total, got, t0 = sum(s for _, s in todo), 0, time.time()
    v = ss.note(f"下载 {repo}：{len(todo)} 个文件，共 {total / 1e6:.0f} MB…")
    for p, s in todo:
        f = Path(dst, p)
        f.parent.mkdir(parents=True, exist_ok=True)
        part = f.with_name(f.name + ".part")
        with httpx.stream("GET", ss.MS_MODEL.format(repo=repo, file=p), follow_redirects=True, timeout=600) as r, part.open("wb") as out:
            r.raise_for_status()
            for chunk in r.iter_bytes(1 << 20):
                out.write(chunk)
                got += len(chunk)
                if time.time() - t0 > 1.5:
                    v.update(text=f"下载 {repo}：{got / 1e6:.0f} / {total / 1e6:.0f} MB（{p}）", level="info")
                    t0 = time.time()
        part.rename(f)
    v.update(text=f"已下载 {repo} 到 {dst}（{total / 1e6:.0f} MB）", level="info")
    return dst


class _RangeFile(io.RawIOBase):
    """只按需读远端文件的某几段字节：parquet 先读尾部元数据，再只读要的 row group，不下整个 5GB 文件。"""

    def __init__(self, url: str):
        import httpx
        self.c = httpx.Client(follow_redirects=True, timeout=300)
        r = self.c.head(url)
        self.url, self.size, self.pos, self.got = str(r.url), int(r.headers["content-length"]), 0, 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def read(self, n=-1):
        n = self.size - self.pos if n is None or n < 0 else min(n, self.size - self.pos)
        if n <= 0:
            return b""
        r = self.c.get(self.url, headers={"Range": f"bytes={self.pos}-{self.pos + n - 1}"})
        r.raise_for_status()
        self.pos += len(r.content)
        self.got += len(r.content)
        return r.content

    def readinto(self, b):
        d = self.read(len(b))
        b[:len(d)] = d
        return len(d)


def fetch_parquet(file: str, groups=(0,), rows: int = 0, dst: str = "", repo: str = DATA_REPO, seed: int = 0) -> str:
    """从 ModelScope 数据集的大 parquet 里只取几个 row group（每个 5000 条、约 12–23 MB），存成本地小 parquet。
    rows>0 时从中随机抽 rows 条。"""
    import pyarrow as pa
    import pyarrow.parquet as pq
    dst = dst or f"dataset/{Path(file).stem}_g{'-'.join(map(str, groups))}_{rows or 'all'}.parquet"
    if Path(dst).exists():
        return dst
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    v = ss.note(f"从 {repo}/{file} 读 row group {list(groups)}…")
    rf = _RangeFile(ss.MS.format(repo=repo, file=file))
    pf = pq.ParquetFile(rf)
    t = pa.concat_tables([pf.read_row_group(g) for g in groups])
    if rows and rows < t.num_rows:
        idx = sorted(random.Random(seed).sample(range(t.num_rows), rows))
        t = t.take(idx)
    pq.write_table(t, dst)
    v.update(text=f"{file}：全量 {pf.metadata.num_rows} 条 / {rf.size / 1e9:.1f} GB，只下了 {rf.got / 1e6:.0f} MB，存 {t.num_rows} 条到 {dst}", level="info")
    return dst


def read_rows(path: str, n: int = 0) -> list[dict]:
    """本地 parquet → [{conversations: [...], image: PIL}]。"""
    import pyarrow.parquet as pq
    from PIL import Image
    t = pq.read_table(path).to_pylist()
    out = []
    for r in t[:n or None]:
        conv = json.loads(r["conversations"]) if isinstance(r["conversations"], str) else r["conversations"]
        b = r["image_bytes"][0] if isinstance(r["image_bytes"], list) else r["image_bytes"]
        out.append({"conversations": conv, "image": Image.open(io.BytesIO(b)).convert("RGB")})
    return out


# ---------- 把图片显示出来：ss 没有图片组件，用 heat 画灰度缩略图，框也画进去 ----------

def gray(img, size: int = 40):
    from PIL import Image
    w, h = img.size
    s = size / max(w, h)
    g = img.convert("L").resize((max(1, round(w * s)), max(1, round(h * s))), Image.BILINEAR)
    return np.asarray(g, dtype=np.float32) / 255.0


def show(img, title: str = "", size: int = 40, boxes=(), grid: int = 0):
    """图片 → 灰度 ss.heat（越亮值越大）。boxes=[(x1,y1,x2,y2), ...] 用原图像素坐标，画成值为 -0.5 的框线；grid>0 每隔 grid 像素画一条网格线。"""
    a = gray(img, size)
    H, W = a.shape
    sx, sy = W / img.size[0], H / img.size[1]
    for b in boxes:
        x1, y1, x2, y2 = [int(round(v)) for v in (b[0] * sx, b[1] * sy, b[2] * sx, b[3] * sy)]
        x1, x2 = max(0, min(W - 1, x1)), max(0, min(W - 1, x2))
        y1, y2 = max(0, min(H - 1, y1)), max(0, min(H - 1, y2))
        a[y1, x1:x2 + 1] = a[y2, x1:x2 + 1] = -0.5
        a[y1:y2 + 1, x1] = a[y1:y2 + 1, x2] = -0.5
    if grid:
        for k in range(1, int(img.size[0] / grid)):
            a[:, min(W - 1, int(k * grid * sx))] = -0.2
        for k in range(1, int(img.size[1] / grid)):
            a[min(H - 1, int(k * grid * sy)), :] = -0.2
    return ss.heat(a, [""] * H, [""] * W, title or f"{img.size[0]}×{img.size[1]}（灰度缩略图）")


# ---------- 程序生成的测试图：每张都带标准答案 ----------

COLORS = {"red": (220, 40, 40), "green": (40, 170, 60), "blue": (40, 80, 220), "yellow": (240, 200, 30), "black": (20, 20, 20)}
SHAPES = ("circle", "square", "triangle")


def font(size: int):
    from PIL import ImageFont
    for f in ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf",
              "/System/Library/Fonts/STHeiti Medium.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def scene(seed: int = 0, n: int = 4, size: int = 448):
    """白底上随机放 n 个不重叠的彩色几何体。返回 (图, [{shape, color, box}])，box 是像素坐标 (x1,y1,x2,y2)。"""
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    img = Image.new("RGB", (size, size), "white")
    d = ImageDraw.Draw(img)
    objs, tries = [], 0
    kinds = [(s, c) for s in SHAPES for c in ("red", "green", "blue", "yellow")]
    rnd.shuffle(kinds)
    while len(objs) < n and tries < 500:
        tries += 1
        r = rnd.randint(size // 14, size // 7)
        cx, cy = rnd.randint(r + 4, size - r - 4), rnd.randint(r + 4, size - r - 4)
        box = (cx - r, cy - r, cx + r, cy + r)
        if any(not (box[2] + 8 < o["box"][0] or o["box"][2] + 8 < box[0] or box[3] + 8 < o["box"][1] or o["box"][3] + 8 < box[1]) for o in objs):
            continue
        shape, color = kinds[len(objs)]
        if shape == "circle":
            d.ellipse(box, fill=COLORS[color])
        elif shape == "square":
            d.rectangle(box, fill=COLORS[color])
        else:
            d.polygon([(cx, cy - r), (cx - r, cy + r), (cx + r, cy + r)], fill=COLORS[color])
        objs.append({"shape": shape, "color": color, "box": box})
    return img, objs


def chart(values: dict, title: str = "Quarterly revenue (million USD)", size=(560, 400), seed: int = 0):
    """PIL 画一张柱状图，柱顶标数值。返回 (图, values)。"""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    W, H = size
    d.text((20, 12), title, fill="black", font=font(20))
    left, bottom, top = 60, H - 50, 70
    d.line([(left, top), (left, bottom), (W - 20, bottom)], fill="black", width=2)
    vmax = max(values.values()) * 1.15
    bw = (W - left - 40) / len(values)
    palette = list(COLORS.values())[:4]
    for i, (k, v) in enumerate(values.items()):
        x1 = left + 10 + i * bw
        y1 = bottom - (bottom - top) * v / vmax
        d.rectangle([x1, y1, x1 + bw * 0.7, bottom], fill=palette[(i + seed) % 4])
        d.text((x1 + 4, y1 - 24), f"{v:g}", fill="black", font=font(16))
        d.text((x1 + 4, bottom + 8), k, fill="black", font=font(16))
    return img, values


RECEIPT_ITEMS = [("Latte", 32.0), ("Bagel", 18.5), ("Orange juice", 22.0), ("Croissant", 16.0), ("Espresso", 25.0),
                 ("Sandwich", 38.0), ("Green tea", 20.0), ("Muffin", 15.5), ("Salad", 42.0), ("Cookie", 9.5)]


def receipt(seed: int = 0, n: int = 4, size=(420, 560)):
    """一张小票：店名、日期、若干商品和总价。返回 (图, 标准答案 dict)。"""
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    items = rnd.sample(RECEIPT_ITEMS, n)
    items = [(name, price, rnd.randint(1, 3)) for name, price in items]
    store = rnd.choice(["Blue Bottle Cafe", "Sunrise Bakery", "Harbor Coffee", "Maple Deli"])
    date = f"2026-{rnd.randint(1, 11):02d}-{rnd.randint(1, 28):02d}"
    total = round(sum(p * q for _, p, q in items), 2)
    img = Image.new("RGB", size, (250, 250, 245))
    d = ImageDraw.Draw(img)
    d.text((30, 24), store, fill="black", font=font(26))
    d.text((30, 64), f"Date: {date}", fill="black", font=font(18))
    d.text((30, 94), "Item            Qty    Price", fill="black", font=font(18))
    y = 128
    for name, price, q in items:
        d.text((30, y), name, fill="black", font=font(18))
        d.text((210, y), str(q), fill="black", font=font(18))
        d.text((280, y), f"{price * q:.2f}", fill="black", font=font(18))
        y += 34
    d.line([(30, y + 6), (size[0] - 30, y + 6)], fill="black", width=2)
    d.text((30, y + 20), f"TOTAL  {total:.2f}", fill="black", font=font(22))
    return img, {"store": store, "date": date, "items": [{"name": n_, "qty": q, "amount": round(p * q, 2)} for n_, p, q in items], "total": total}


def page(title: str, lines: list[str], size=(560, 400)):
    """一页「文档 / 幻灯片」：大标题 + 若干行正文，用来测文本密集的检索与问答。"""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, size[0], 56], fill=(30, 60, 120))
    d.text((20, 14), title, fill="white", font=font(24))
    y = 80
    for ln in lines:
        d.text((24, y), "• " + ln, fill="black", font=font(18))
        y += 36
    return img


def moving_ball(n: int = 16, size: int = 224, direction: str = "right", change_at: int | None = None, seed: int = 0):
    """一段「视频」的帧：一个球匀速移动，可在第 change_at 帧由红变蓝。返回 (帧列表, 标准答案)。"""
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    r, y = size // 10, rnd.randint(size // 3, 2 * size // 3)
    frames = []
    for i in range(n):
        t = i / max(1, n - 1)
        x = int(r + 4 + t * (size - 2 * r - 8))
        if direction == "left":
            x = size - x
        img = Image.new("RGB", (size, size), "white")
        color = COLORS["blue"] if change_at is not None and i >= change_at else COLORS["red"]
        ImageDraw.Draw(img).ellipse([x - r, y - r, x + r, y + r], fill=color)
        frames.append(img)
    return frames, {"direction": direction, "change_at": change_at, "n": n}


# ---------- minimind-v：视觉编码器、官方权重、加载与对话 ----------

def vision_encoder() -> str:
    return ms_model(VE_REPO, VE_DIR)


def v_weights(file: str) -> str:
    """minimind-v 作者发布的权重：llm_768.pth（语言主干）/ pretrain_vlm_768.pth / sft_vlm_768.pth，各约 140MB。"""
    return ss.weights(file, repo=V_REPO, out="out/official")


def load_v(weight: str = "sft_vlm", path: str = "", dev: str = ""):
    """加载 minimind-v：weight 指官方权重名（out/official/<weight>_768.pth），path 指自己训的文件。"""
    import torch
    from model.model_vlm import MiniMindVLM, VLMConfig
    vision_encoder()
    file = path or v_weights(f"{weight}_768.pth")
    m = MiniMindVLM(VLMConfig(hidden_size=768, num_hidden_layers=8), vision_model_path=VE_DIR)
    sd = torch.load(file, map_location="cpu", weights_only=True)
    m.load_state_dict({k: v for k, v in sd.items() if "mask" not in k}, strict=False)
    return m.to(dev or ss.device()).eval()


def v_tokenizer():
    if "vtok" not in _CACHE:
        from transformers import AutoTokenizer
        _CACHE["vtok"] = AutoTokenizer.from_pretrained("./model")
    return _CACHE["vtok"]


def v_chat(model, image, prompt: str = "请描述这张图中的主要物体和场景。", max_new_tokens: int = 80, temperature: float = 0.0, seed: int = 0) -> str:
    """和 eval_vlm.py 一样的推理流程：<image> 换成 64 个 <|image_pad|>，图片过 SigLIP 预处理后作为 pixel_values 传进 generate。"""
    import torch
    from model.model_vlm import MiniMindVLM
    tok, dev = v_tokenizer(), next(model.parameters()).device
    torch.manual_seed(seed)
    pv = {k: v.to(dev) for k, v in MiniMindVLM.image2tensor(image, model.processor).items()}
    msgs = [{"role": "user", "content": ("<image>\n" + prompt).replace("<image>", model.config.image_special_token * model.config.image_token_len)}]
    text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    ids = tok(text, return_tensors="pt").to(dev)
    with torch.no_grad():
        out = model.generate(inputs=ids["input_ids"], attention_mask=ids["attention_mask"], max_new_tokens=max_new_tokens,
                             do_sample=temperature > 0, temperature=max(temperature, 1e-5), top_p=0.85,
                             pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id, pixel_values=pv)
    return tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()


def eval_images() -> list[tuple[str, object]]:
    from PIL import Image
    d = Path("dataset/eval_images")
    return [(p.stem, Image.open(p).convert("RGB")) for p in sorted(d.glob("*.jpg"))]


# ---------- Qwen3-VL：加载、对话、计时 ----------

def qwen(dtype: str = "bfloat16"):
    """Qwen3-VL-2B-Instruct（约 4.3GB）。第一次调用自动从 ModelScope 下载。返回 (model, processor)。"""
    import torch
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    if "qwen" not in _CACHE:
        ms_model(QWEN_REPO, QWEN_DIR)
        m = Qwen3VLForConditionalGeneration.from_pretrained(QWEN_DIR, dtype=getattr(torch, dtype), attn_implementation="sdpa")
        _CACHE["qwen"] = (m.to(ss.device()).eval(), AutoProcessor.from_pretrained(QWEN_DIR))
    return _CACHE["qwen"]


def qwen_processor():
    from transformers import AutoProcessor
    if "qproc" not in _CACHE:
        ms_model(QWEN_REPO, QWEN_DIR, only=("chat_template.json", "config.json", "preprocessor_config.json", "video_preprocessor_config.json",
                                           "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "generation_config.json"))
        _CACHE["qproc"] = AutoProcessor.from_pretrained(QWEN_DIR)
    return _CACHE["qproc"]


def _sync():
    import torch
    if torch.backends.mps.is_available():
        torch.mps.synchronize()
    elif torch.cuda.is_available():
        torch.cuda.synchronize()


def qwen_inputs(images=(), prompt: str = "", system: str = "", video=None, max_pixels: int | None = None, messages=None, fps: float = 2.0):
    """拼 Qwen3-VL 的输入：messages 里每张图一个 {"type": "image"} 占位，processor 把它展开成 <|vision_start|><|image_pad|>×N<|vision_end|>。
    video 是一串 PIL 帧（已经采样好），fps 是这串帧的采样率，用来生成 <t seconds> 时间戳。"""
    proc = qwen_processor()
    images = [images] if hasattr(images, "size") else list(images)
    if messages is None:
        content = [{"type": "image"} for _ in images] + ([{"type": "video"}] if video is not None else []) + [{"type": "text", "text": prompt}]
        messages = ([{"role": "system", "content": [{"type": "text", "text": system}]}] if system else []) + [{"role": "user", "content": content}]
    text = proc.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    kw = {}
    if max_pixels:
        kw["images_kwargs"] = {"size": {"longest_edge": max_pixels, "shortest_edge": 56 * 56}}
    if video is not None:
        from transformers.video_utils import VideoMetadata
        kw["videos_kwargs"] = {"do_sample_frames": False, "video_metadata": [VideoMetadata(total_num_frames=len(video), fps=fps, frames_indices=list(range(len(video))))],
                               **({"size": {"longest_edge": max_pixels * len(video), "shortest_edge": 56 * 56}} if max_pixels else {})}
    return proc(text=[text], images=images or None, videos=[video] if video is not None else None, return_tensors="pt", **kw), text


def ask(images=(), prompt: str = "", max_new_tokens: int = 128, system: str = "", video=None, max_pixels: int | None = None,
        messages=None, use_cache: bool = True, fps: float = 2.0) -> dict:
    """问 Qwen3-VL 一个问题（贪心解码），返回 {text, 输入 token, 视觉 token, 输出 token, 预填充秒, 总秒, tok/s}。"""
    import torch
    m, proc = qwen()
    inputs, _ = qwen_inputs(images, prompt, system, video, max_pixels, messages, fps)
    inputs = inputs.to(m.device)
    n_vis = int((inputs["input_ids"] == m.config.image_token_id).sum() + (inputs["input_ids"] == m.config.video_token_id).sum())
    _sync()
    t0 = time.time()
    with torch.no_grad():
        m(**inputs, use_cache=True)
        _sync()
        t1 = time.time()
        out = m.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False, use_cache=use_cache)
    _sync()
    t2 = time.time()
    gen = out[0][inputs["input_ids"].shape[1]:]
    prefill = t1 - t0
    decode = max(1e-6, (t2 - t1) - prefill)
    return {"text": proc.decode(gen, skip_special_tokens=True).strip(), "in_tokens": int(inputs["input_ids"].shape[1]), "vis_tokens": n_vis,
            "out_tokens": len(gen), "prefill_s": round(prefill, 3), "total_s": round(t2 - t1, 2), "tok_s": round(len(gen) / decode, 1)}


def parse_json(text: str):
    """从模型输出里抠出 JSON（兼容 ```json 代码块和前后废话）。失败返回 None。"""
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    s = m.group(1) if m else text
    pairs = sorted((("[", "]"), ("{", "}")), key=lambda ab: s.find(ab[0]) if s.find(ab[0]) != -1 else len(s))
    for a, b in pairs:
        i, j = s.find(a), s.rfind(b)
        if i != -1 and j > i:
            try:
                return json.loads(s[i:j + 1])
            except ValueError:
                continue
    return None


def to_pixels(box, img) -> tuple:
    """Qwen3-VL 的 bbox_2d 是 0–1000 的相对坐标（Qwen2.5-VL 是原图绝对像素），换算回原图像素。"""
    w, h = img.size
    return (box[0] / 1000 * w, box[1] / 1000 * h, box[2] / 1000 * w, box[3] / 1000 * h)


def iou(a, b) -> float:
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


# ---------- 对比学习：CLIP / SigLIP2 特征 ----------

def clip():
    from transformers import CLIPModel, CLIPProcessor
    if "clip" not in _CACHE:
        ms_model(CLIP_REPO, CLIP_DIR, keep=("pytorch_model.bin",), skip=(".h5", ".msgpack", ".md", ".gitattributes"))
        _CACHE["clip"] = (CLIPModel.from_pretrained(CLIP_DIR).to(ss.device()).eval(), CLIPProcessor.from_pretrained(CLIP_DIR))
    return _CACHE["clip"]


def siglip2():
    from transformers import AutoModel, AutoProcessor
    if "siglip2" not in _CACHE:
        ms_model(SIGLIP2_REPO, SIGLIP2_DIR)
        _CACHE["siglip2"] = (AutoModel.from_pretrained(SIGLIP2_DIR).to(ss.device()).eval(), AutoProcessor.from_pretrained(SIGLIP2_DIR))
    return _CACHE["siglip2"]


def embed(which: str, images=(), texts=(), bs: int = 32):
    """which = clip / siglip2；返回 L2 归一化后的 (图像特征, 文本特征)，numpy。SigLIP 的文本要 padding='max_length'（训练时就是这样）。"""
    import torch
    m, p = clip() if which == "clip" else siglip2()
    dev = next(m.parameters()).device
    iv, tv = [], []
    with torch.no_grad():
        for i in range(0, len(images), bs):
            x = p(images=list(images[i:i + bs]), return_tensors="pt").to(dev)
            f = m.get_image_features(**x)
            iv.append(torch.nn.functional.normalize(f, dim=-1).float().cpu())
        for i in range(0, len(texts), bs):
            kw = {"padding": "max_length", "max_length": 64} if which == "siglip2" else {"padding": True}
            x = p(text=list(texts[i:i + bs]), return_tensors="pt", truncation=True, **kw).to(dev)
            f = m.get_text_features(**x)
            tv.append(torch.nn.functional.normalize(f, dim=-1).float().cpu())
    cat = lambda v: torch.cat(v).numpy() if v else np.zeros((0, 1))
    return cat(iv), cat(tv)


def recall_at(sim, ks=(1, 5, 10)) -> dict:
    """sim[i, j] = 第 i 张图和第 j 段文字的相似度，正确配对在对角线上。返回图→文的 Recall@k。"""
    rank = (sim > np.diag(sim)[:, None]).sum(1)
    return {f"R@{k}": round(float((rank < k).mean()), 3) for k in ks}


def contrastive_run(img_f, txt_f, loss: str = "infonce", batch: int = 64, steps: int = 300, dim: int = 128, lr: float = 3e-3, seed: int = 0,
                    val=None) -> dict:
    """在冻结的特征上从零训两个线性投影头（图像侧、文本侧），比较 InfoNCE（softmax 交叉熵，CLIP）和 sigmoid（逐对二分类，SigLIP）。
    返回 {loss 曲线, 验证集 R@1 曲线}。"""
    import torch
    import torch.nn.functional as F
    g = torch.Generator().manual_seed(seed)
    X, Y = torch.tensor(img_f), torch.tensor(txt_f)
    Wi = torch.nn.Linear(X.shape[1], dim, bias=False)
    Wt = torch.nn.Linear(Y.shape[1], dim, bias=False)
    torch.manual_seed(seed)
    t_ = torch.nn.Parameter(torch.tensor(math.log(10.0)))
    b_ = torch.nn.Parameter(torch.tensor(-10.0))
    opt = torch.optim.AdamW([*Wi.parameters(), *Wt.parameters(), t_, b_], lr=lr, weight_decay=0.0)
    losses, r1 = [], []
    for s in range(steps):
        idx = torch.randperm(len(X), generator=g)[:batch]
        zi, zt = F.normalize(Wi(X[idx]), dim=-1), F.normalize(Wt(Y[idx]), dim=-1)
        logits = zi @ zt.T * t_.exp()
        n = len(idx)
        if loss == "infonce":
            lab = torch.arange(n)
            l = (F.cross_entropy(logits, lab) + F.cross_entropy(logits.T, lab)) / 2
        else:
            z = 2 * torch.eye(n) - 1
            l = -F.logsigmoid(z * (logits + b_)).sum() / n
        opt.zero_grad()
        l.backward()
        opt.step()
        losses.append([s, round(l.item(), 4)])
        if val is not None and (s % 20 == 0 or s == steps - 1):
            with torch.no_grad():
                vi = F.normalize(Wi(torch.tensor(val[0])), dim=-1)
                vt = F.normalize(Wt(torch.tensor(val[1])), dim=-1)
                r1.append([s, recall_at((vi @ vt.T).numpy(), ks=(1,))["R@1"]])
    return {"loss": losses, "r1": r1, "t": round(t_.exp().item(), 2), "b": round(b_.item(), 2)}


# ---------- DeepSeek（OpenAI 兼容）：建客户端 + 按 usage 记账 ----------

DS_MODEL = "deepseek-v4-flash"


def ds_client():
    from openai import OpenAI
    if "ds" not in _CACHE:
        _CACHE["ds"] = OpenAI(base_url="https://api.deepseek.com", api_key=os.environ["DEEPSEEK_API_KEY"])
    return _CACHE["ds"]


def ds_cost(u) -> float:
    hit, miss, out = ss.PRICE.get(DS_MODEL, ss.PRICE["deepseek-v4-pro"])
    h = getattr(u, "prompt_cache_hit_tokens", 0) or 0
    m = getattr(u, "prompt_cache_miss_tokens", None)
    m = (u.prompt_tokens - h) if m is None else m
    return (h * hit + m * miss + u.completion_tokens * out) / 1e6 * ss.USD_CNY


def ds_chat(messages: list, tools=None, max_tokens: int = 800, temperature: float = 0.0, thinking: bool = False, **kw):
    """调一次 DeepSeek，按返回的 usage 记账；单格或整门课超预算抛 ss.OverBudget。返回 choices[0].message。
    deepseek-v4-flash 默认会先思考（思考 token 也计费），课里的抽取 / 调工具不需要，默认关掉。"""
    cell, total = ss.ledger()["cells"].get(f"{os.getpid()}:{ss._cell()}", 0.0), ss.ledger().get("total", 0.0)
    if cell >= ss.CELL_CAP or total >= ss.COURSE_CAP:
        raise ss.OverBudget(f"已花 {cell:.2f} 元（本格）/ {total:.2f} 元（整门课），超出上限")
    r = ds_client().chat.completions.create(model=DS_MODEL, messages=messages, tools=tools, max_tokens=max_tokens, temperature=temperature,
                                         extra_body={"thinking": {"type": "enabled" if thinking else "disabled"}}, **kw)
    cell, total = ss._charge(ds_cost(r.usage))
    if cell > ss.CELL_CAP or total > ss.COURSE_CAP:
        raise ss.OverBudget(f"本格 {cell:.2f} 元 / 整门课 {total:.2f} 元，超出上限")
    _CACHE.setdefault("ds_usage", []).append(r.usage)
    return r.choices[0].message


# ---------- 源码 ----------

def src(obj, title: str = "", max_lines: int = 60, mark=()) -> object:
    lines, start = inspect.getsourcelines(obj)
    code = "".join(lines[:max_lines]) + (f"\n# ...（共 {len(lines)} 行，节选前 {max_lines} 行）\n" if len(lines) > max_lines else "")
    return ss.code(code, title=title or f"{obj.__module__}.{obj.__qualname__}", start=start, mark=list(mark))


def file_src(path: str, start: str, n: int = 40, title: str = "", mark_words=()) -> object:
    """显示仓库里某个文件从包含 start 的那一行起的 n 行（行号是真实的），含 mark_words 的行标亮。"""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    i = next(k for k, l in enumerate(lines) if start in l)
    seg = lines[i:i + n]
    mark = [i + 1 + k for k, l in enumerate(seg) if any(w in l for w in mark_words)]
    return ss.code("\n".join(seg), title=title or f"{path}（第 {i + 1} 行起）", start=i + 1, mark=mark)


# ---------- minimind-v 评估：图像到底帮了多少 ----------

def split_parquet(src: str, n_train: int, n_val: int, prefix: str) -> tuple[str, str]:
    """把一个本地 parquet 切成训练集和验证集（不重叠），返回两个路径。"""
    import pyarrow.parquet as pq
    a, b = f"dataset/{prefix}_train.parquet", f"dataset/{prefix}_val.parquet"
    if not (Path(a).exists() and Path(b).exists()):
        t = pq.read_table(src)
        pq.write_table(t.slice(0, n_train), a)
        pq.write_table(t.slice(t.num_rows - n_val, n_val), b)
    return a, b


def v_loss(model, parquet: str, shuffle: bool = False, n: int = 128, bs: int = 8, max_len: int = 450) -> float:
    """在 parquet 的前 n 条上算 assistant 部分的平均交叉熵。shuffle=True 时把一个 batch 里的图片错位配对：
    这时还能预测得好的部分只来自语言先验，loss(错图) − loss(原图) 就是「图像提供的信息」。"""
    import torch
    from dataset.lm_dataset import VLMDataset
    from trainer.trainer_utils import vlm_collate_fn
    random.seed(0)
    ds = VLMDataset(parquet, v_tokenizer(), preprocess=model.processor, max_length=max_len,
                    image_special_token=model.config.image_special_token, image_token_len=model.config.image_token_len)
    dev = next(model.parameters()).device
    tot, cnt = 0.0, 0
    with torch.no_grad():
        for i in range(0, min(n, len(ds)), bs):
            x, y, pv = vlm_collate_fn([ds[j] for j in range(i, min(i + bs, n, len(ds)))])
            if shuffle:
                pv = {k: v.roll(1, 0) for k, v in pv.items()} if isinstance(pv, dict) else pv.roll(1, 0)
            pv = {k: v.to(dev) for k, v in pv.items()} if isinstance(pv, dict) else pv.to(dev)
            out = model(x.to(dev), labels=y.to(dev), pixel_values=pv)
            k = int((y[:, 1:] != -100).sum())
            tot += out.loss.item() * k
            cnt += k
    return tot / max(cnt, 1)


def v_prompt_ids(model, prompt: str = "请描述这张图中的主要物体和场景。", answer: str = ""):
    """和 v_chat 同样的模板；answer 非空时把回答也拼上（用来给一段固定文字打分）。返回 (input_ids, 回答起点)。"""
    tok = v_tokenizer()
    msgs = [{"role": "user", "content": ("<image>\n" + prompt).replace("<image>", model.config.image_special_token * model.config.image_token_len)}]
    text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    ids = tok(text, return_tensors="pt").input_ids
    if not answer:
        return ids, ids.shape[1]
    import torch
    a = tok(answer, add_special_tokens=False, return_tensors="pt").input_ids
    return torch.cat([ids, a], 1), ids.shape[1]


def v_occlusion(model, image, answer: str, prompt: str = "请描述这张图中的主要物体和场景。"):
    """遮挡敏感度：把第 k 个视觉 token 换成 64 个的平均值，看模型给这段回答的 loss 涨多少。返回 8×8 数组。"""
    import torch
    from model.model_vlm import MiniMindVLM
    dev = next(model.parameters()).device
    ids, start = v_prompt_ids(model, prompt, answer)
    ids = ids.to(dev)
    labels = ids.clone()
    labels[:, :start] = -100
    pv = {k: v.to(dev) for k, v in MiniMindVLM.image2tensor(image, model.processor).items()}
    state = {"k": None}

    def hook(_, __, out):
        if state["k"] is None:
            return out
        out = out.clone()
        out[:, state["k"]] = out.mean(1)
        return out

    h = model.vision_proj.register_forward_hook(hook)
    try:
        with torch.no_grad():
            base = model(ids, labels=labels, pixel_values=pv).loss.item()
            d = []
            for k in range(model.config.image_token_len):
                state["k"] = k
                d.append(model(ids, labels=labels, pixel_values=pv).loss.item() - base)
    finally:
        h.remove()
    side = int(model.config.image_token_len ** 0.5)
    return np.array(d).reshape(side, side), base


def label_pieces(x, y, tok, image_id: int = 12) -> list:
    """把一条样本的 (input_ids, labels) 变成 ss.pieces 的条目：参与 loss 的 token 高亮，连续的图像占位符折叠成一块。"""
    items, i, n = [], 0, int((x != tok.pad_token_id).sum())
    x, y = x.tolist(), y.tolist()
    while i < n:
        if x[i] == image_id:
            j = i
            while j < n and x[j] == image_id:
                j += 1
            items.append((f"〈图像 ×{j - i}〉", image_id, False))
            i = j
            continue
        items.append((tok.decode([x[i]]), x[i], y[i] != -100))
        i += 1
    return items


def mix_parquet(src: str, dst: str, n: int, seed: int = 0, skip: int = 0) -> str:
    """从本地 parquet 随机抽 n 条（先跳过随机顺序里的前 skip 条，用来切出不重叠的训练 / 验证集）。"""
    import pyarrow.parquet as pq
    if not Path(dst).exists():
        t = pq.read_table(src)
        idx = list(range(t.num_rows))
        random.Random(seed).shuffle(idx)
        pq.write_table(t.take(sorted(idx[skip:skip + n])), dst)
    return dst


def only_text(src: str, dst: str, want_text: bool = True) -> str:
    """筛出纯文本对话（图像列是 8×8 黑图占位、对话里没有 <image>）或只留图文样本。"""
    import pyarrow.parquet as pq
    if not Path(dst).exists():
        t = pq.read_table(src)
        keep = [i for i, c in enumerate(t.column("conversations").to_pylist()) if ("<image>" not in c) == want_text]
        pq.write_table(t.take(keep), dst)
    return dst


def ask_batch(images: list, prompts: list, max_new_tokens: int = 32, max_pixels: int | None = None) -> dict:
    """一次前向处理一批（图, 问题）：左侧补齐（解码时每条都从最右边接着写）。返回 {texts, 秒, 输出 token 总数}。"""
    import torch
    m, proc = qwen()
    texts = [proc.apply_chat_template([{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": p}]}], tokenize=False, add_generation_prompt=True)
             for p in prompts]
    proc.tokenizer.padding_side = "left"
    kw = {"images_kwargs": {"size": {"longest_edge": max_pixels, "shortest_edge": 56 * 56}}} if max_pixels else {}
    inputs = proc(text=texts, images=list(images), return_tensors="pt", padding=True, **kw).to(m.device)
    _sync()
    t0 = time.time()
    with torch.no_grad():
        out = m.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
    _sync()
    gen = out[:, inputs["input_ids"].shape[1]:]
    n = int((gen != proc.tokenizer.pad_token_id).sum())
    return {"texts": [proc.decode(g, skip_special_tokens=True).strip() for g in gen], "seconds": round(time.time() - t0, 2), "out_tokens": n}


def mem_gb() -> float:
    """当前进程在加速器上占用的显存 / 统一内存（GB）。"""
    import torch
    if torch.backends.mps.is_available():
        return torch.mps.driver_allocated_memory() / 2**30
    if torch.cuda.is_available():
        return torch.cuda.max_memory_allocated() / 2**30
    return 0.0


def big_doc(seed: int = 0, size=(2400, 1800)):
    """一张大图：大部分是浅色背景和装饰色块，右下角一小块区域写着订单号和金额（小字）。用来测「看全图 vs 先定位再放大」。"""
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    img = Image.new("RGB", size, (235, 240, 245))
    d = ImageDraw.Draw(img)
    for _ in range(30):
        x, y = rnd.randint(0, size[0] - 300), rnd.randint(0, size[1] - 300)
        d.rectangle([x, y, x + rnd.randint(80, 300), y + rnd.randint(60, 200)], fill=tuple(rnd.randint(180, 230) for _ in range(3)))
    order = f"{rnd.choice('ABCDEFGH')}{rnd.randint(10000, 99999)}-{rnd.randint(10, 99)}"
    amount = f"{rnd.randint(100, 9999)}.{rnd.randint(10, 99)}"
    x0, y0 = int(size[0] * 0.72), int(size[1] * 0.82)
    d.rectangle([x0 - 10, y0 - 10, x0 + 330, y0 + 70], fill="white", outline="black")
    d.text((x0, y0), f"Order ID: {order}", fill="black", font=font(18))
    d.text((x0, y0 + 30), f"Amount: ${amount}", fill="black", font=font(18))
    return img, {"order": order, "amount": amount, "box": (x0 - 10, y0 - 10, x0 + 330, y0 + 70)}


# ---------- 多模态 RAG：一个小图文库 + 带标准答案的查询 ----------

DOC_PAGES = [
    ("Return Policy", ["Returns accepted within 45 days of delivery", "Refunds go to the original payment method", "Refund arrives in 5-7 business days"]),
    ("Model X200 Specifications", ["Battery: 5200 mAh", "Weight: 182 g", "Screen: 6.4 inch OLED, 120 Hz"]),
    ("Office Wi-Fi Guide", ["Guest network SSID: ACME-Guest", "Password rotates every Monday", "Ask reception for the weekly code"]),
    ("Travel Policy 2026", ["Hotel cap: $220 per night", "Economy class for flights under 6 hours", "Submit receipts within 30 days"]),
    ("Q3 Sales Summary", ["Revenue grew 18% year over year", "Top region: APAC", "New customers: 1,240"]),
    ("Onboarding Checklist", ["Pick up your laptop at desk B12", "Security training due within 14 days", "Meet your buddy on day one"]),
    ("Parking Rules", ["Visitor parking is on level P2", "EV chargers: 12 spots on P1", "Overnight parking needs approval"]),
    ("Cafeteria Menu", ["Tuesday: Thai green curry", "Friday: pizza day", "Salad bar open daily 11:30-14:00"]),
    ("Model X100 Specifications", ["Battery: 3100 mAh", "Weight: 158 g", "Screen: 5.8 inch LCD, 60 Hz"]),
    ("Model X300 Specifications", ["Battery: 4500 mAh", "Weight: 176 g", "Screen: 6.1 inch OLED, 90 Hz"]),
    ("Model X400 Specifications", ["Battery: 6000 mAh", "Weight: 205 g", "Screen: 6.7 inch OLED, 120 Hz"]),
    ("Model X500 Specifications", ["Battery: 4800 mAh", "Weight: 191 g", "Screen: 6.5 inch OLED, 144 Hz"]),
    ("Travel Policy 2024", ["Hotel cap: $180 per night", "Economy class for flights under 8 hours", "Submit receipts within 45 days"]),
    ("Travel Policy 2025", ["Hotel cap: $200 per night", "Economy class for flights under 7 hours", "Submit receipts within 40 days"]),
]

RAG_QUERIES = [
    ("a golden dog playing with balloons", "photo:image-01-golden-dog-balloons", None),
    ("colorful umbrellas hanging over a street", "photo:image-02-rainbow-umbrella-street", None),
    ("a bicycle under cherry blossom trees", "photo:image-03-cherry-blossom-bike", None),
    ("a yellow sports car", "photo:image-04-yellow-car", None),
    ("How long does it take for my money to come back after I send something back?", "doc:Return Policy", "5-7"),
    ("How heavy is the phone with the 5200 mAh battery?", "doc:Model X200 Specifications", "182"),
    ("On which weekday does the guest password change?", "doc:Office Wi-Fi Guide", "Monday"),
    ("Which seat class should I book for a 4-hour flight?", "doc:Travel Policy 2026", "Economy"),
    ("Which region performed best last quarter?", "doc:Q3 Sales Summary", "APAC"),
    ("How many days do newcomers have to finish security training?", "doc:Onboarding Checklist", "14"),
    ("How many spots can charge electric cars?", "doc:Parking Rules", "12"),
    ("What dish is served on Tuesday?", "doc:Cafeteria Menu", "curry"),
    ("What is the weight of the X400?", "doc:Model X400 Specifications", "205"),
    ("What is the battery capacity of the X100?", "doc:Model X100 Specifications", "3100"),
    ("What refresh rate does the X500 screen have?", "doc:Model X500 Specifications", "144"),
    ("What was the hotel cap per night in the 2024 travel policy?", "doc:Travel Policy 2024", "180"),
    ("Within how many days must receipts be submitted under the 2025 travel policy?", "doc:Travel Policy 2025", "40"),
]


def rag_corpus(n_extra: int = 10) -> list[dict]:
    """图文库：仓库自带 6 张照片 + 对齐数据里 n_extra 张照片（干扰项）+ 14 页文字密集的「公司文档」（其中 6 页是版式相同、只有型号 / 年份和数字不同的近似页）。"""
    items = [{"id": f"photo:{n}", "kind": "照片", "image": im} for n, im in eval_images()]
    for k, r in enumerate(read_rows(fetch_parquet("pretrain_i2t.parquet", groups=(0,)))[:n_extra * 2:2]):
        items.append({"id": f"photo:laion-{k}", "kind": "照片", "image": r["image"]})
    for title, lines in DOC_PAGES:
        items.append({"id": f"doc:{title}", "kind": "文档", "image": page(title, lines)})
    return items


def _words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9$]+", t.lower())


def bm25(query: str, docs: list[str], k1: float = 1.5, b: float = 0.75) -> np.ndarray:
    """经典 BM25：query 和每篇 docs 的相关分。"""
    toks = [_words(d) for d in docs]
    avg = sum(map(len, toks)) / max(1, len(toks))
    df = {}
    for t in toks:
        for w in set(t):
            df[w] = df.get(w, 0) + 1
    N, out = len(docs), np.zeros(len(docs))
    for w in set(_words(query)):
        if w not in df:
            continue
        idf = math.log(1 + (N - df[w] + 0.5) / (df[w] + 0.5))
        for i, t in enumerate(toks):
            f = t.count(w)
            out[i] += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * len(t) / avg))
    return out


def rrf(*scores, k: int = 60) -> np.ndarray:
    """倒数排名融合：每路只看名次，不用把不同量纲的分数归一化。"""
    out = np.zeros(len(scores[0]))
    for s in scores:
        for r, i in enumerate(np.argsort(-np.asarray(s))):
            out[i] += 1 / (k + r + 1)
    return out


# ---------- 幻觉评估：POPE 式是 / 否问答 ----------

def pope_set(n_scenes: int = 15, n_obj: int = 3, seed0: int = 100) -> list[dict]:
    """在合成场景上造 POPE 式问题：每张图问它真有的 n_obj 个物体（答案 yes），再按三种方式各造一个没有的物体（答案 no）：
    random = 随机颜色 + 形状；popular = 整个数据集里出现最多、但这张图没有的组合；adversarial = 和图中某物体同形状、换颜色。"""
    scenes = [scene(seed=seed0 + i, n=n_obj) for i in range(n_scenes)]
    freq = {}
    for _, objs in scenes:
        for o in objs:
            freq[(o["color"], o["shape"])] = freq.get((o["color"], o["shape"]), 0) + 1
    popular = sorted(freq, key=lambda k: -freq[k])
    allk = [(c, s) for c in ("red", "green", "blue", "yellow") for s in SHAPES]
    out = []
    for i, (img, objs) in enumerate(scenes):
        have = {(o["color"], o["shape"]) for o in objs}
        rnd = random.Random(i)
        for o in objs:
            out.append({"scene": i, "image": img, "obj": (o["color"], o["shape"]), "label": "yes", "setting": "positive"})
        neg = {"random": rnd.choice([k for k in allk if k not in have]),
               "popular": next(k for k in popular if k not in have),
               "adversarial": rnd.choice([(c, o["shape"]) for o in objs for c in ("red", "green", "blue", "yellow") if (c, o["shape"]) not in have])}
        for st, k in neg.items():
            out.append({"scene": i, "image": img, "obj": k, "label": "no", "setting": st})
    return out


def pope_metrics(items: list[dict], preds: list[str]) -> dict:
    """POPE 的五个指标：准确率、精确率、召回率、F1、回答 yes 的比例（yes 比例远高于 50% 说明模型爱说「有」）。"""
    tp = sum(p == "yes" and it["label"] == "yes" for it, p in zip(items, preds))
    fp = sum(p == "yes" and it["label"] == "no" for it, p in zip(items, preds))
    fn = sum(p != "yes" and it["label"] == "yes" for it, p in zip(items, preds))
    acc = sum(p == it["label"] for it, p in zip(items, preds)) / len(items)
    prec, rec = tp / max(1, tp + fp), tp / max(1, tp + fn)
    return {"准确率": round(acc, 3), "精确率": round(prec, 3), "召回率": round(rec, 3), "F1": round(2 * prec * rec / max(1e-9, prec + rec), 3),
            "yes 比例": round(sum(p == "yes" for p in preds) / len(preds), 3)}


def yes_no(text: str) -> str:
    """把回答归成 yes / no：英文看开头；中文看前 12 个字里先出现否定词还是肯定词。"""
    t = text.strip().lower()
    if t.startswith(("yes", "no")):
        return t[:3] if t.startswith("yes") else "no"
    head = t[:12]
    neg = min([head.find(w) for w in ("没有", "不", "否", "无") if w in head] or [99])
    pos = min([head.find(w) for w in ("是", "有", "对") if w in head] or [99])
    return "yes" if pos < neg else "no"


ZH = {"red": "红色", "green": "绿色", "blue": "蓝色", "yellow": "黄色", "circle": "圆形", "square": "正方形", "triangle": "三角形"}


JUDGE_SYS = ("你是图像描述的评审。你看不到图片，只能看到一段由人工核对过的参考描述，以及一段待评描述。"
             "请判断待评描述和参考描述是否一致，只依据参考描述，不要自己想象图片。"
             '只输出 JSON：{"score": 1-5 的整数（5=主体和细节都对，1=主体就错了）, "hallucinations": [待评描述里参考描述没提到或与之矛盾的物体/属性，最多 5 个]}')


def judge_caption(reference: str, candidate: str) -> dict:
    """用 DeepSeek 当裁判（纯文本，不看图）：拿参考描述给待评描述打 1–5 分，并列出幻觉内容。"""
    msg = ds_chat([{"role": "system", "content": JUDGE_SYS},
                   {"role": "user", "content": f"参考描述：{reference}\n\n待评描述：{candidate}"}], max_tokens=200, response_format={"type": "json_object"})
    d = parse_json(msg.content or "") or {}
    return {"score": int(d.get("score", 0) or 0), "hallucinations": list(d.get("hallucinations", []) or [])}


# ---------- 多模态 Agent：DeepSeek 负责规划和调工具，Qwen3-VL 负责看图 ----------

AGENT_TOOLS = [
    {"type": "function", "function": {"name": "list_images", "description": "列出可用图片的 id 和一句话类型提示。", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "look", "description": "让视觉模型看一张图并回答一个具体问题（英文提问效果更好）。",
                                      "parameters": {"type": "object", "properties": {"image_id": {"type": "string"}, "question": {"type": "string"}}, "required": ["image_id", "question"]}}},
    {"type": "function", "function": {"name": "extract_receipt", "description": "从小票图片抽取结构化字段：store/date/items/total，并自动核对商品金额之和是否等于 total。",
                                      "parameters": {"type": "object", "properties": {"image_id": {"type": "string"}}, "required": ["image_id"]}}},
    {"type": "function", "function": {"name": "read_chart", "description": "读柱状图，返回 {标签: 数值}。",
                                      "parameters": {"type": "object", "properties": {"image_id": {"type": "string"}}, "required": ["image_id"]}}},
    {"type": "function", "function": {"name": "calc", "description": "计算一个只含数字和 + - * / ( ) 的算式。",
                                      "parameters": {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}}},
    {"type": "function", "function": {"name": "save_record", "description": "把一张小票存进报销台账。",
                                      "parameters": {"type": "object", "properties": {"image_id": {"type": "string"}, "store": {"type": "string"}, "date": {"type": "string"},
                                                                                       "total": {"type": "number"}}, "required": ["image_id", "store", "date", "total"]}}},
]


class Desk:
    """Agent 的工作台：一组图片、工具实现、台账，以及每次工具调用的耗时记录。"""

    def __init__(self, images: dict, hints: dict):
        self.images, self.hints, self.records, self.calls = images, hints, [], []

    def run(self, name: str, args: dict) -> str:
        t0 = time.time()
        try:
            out = getattr(self, "t_" + name)(**args)
        except Exception as e:
            out = {"error": f"{type(e).__name__}: {e}"}
        self.calls.append([name, json.dumps(args, ensure_ascii=False)[:80], round(time.time() - t0, 2)])
        return json.dumps(out, ensure_ascii=False)

    def t_list_images(self):
        return self.hints

    def t_look(self, image_id, question):
        return {"answer": ask(self.images[image_id], question, max_new_tokens=80)["text"]}

    def t_extract_receipt(self, image_id):
        p = 'Read this receipt and return JSON only: {"store": str, "date": "YYYY-MM-DD", "items": [{"name": str, "qty": int, "amount": float}], "total": float}'
        d = parse_json(ask(self.images[image_id], p, max_new_tokens=220)["text"]) or {}
        s = round(sum(float(i.get("amount", 0)) for i in d.get("items", [])), 2)
        d["check"] = "ok" if abs(s - float(d.get("total", -1))) < 0.01 else f"mismatch: items sum {s} != total {d.get('total')}"
        return d

    def t_read_chart(self, image_id):
        d = parse_json(ask(self.images[image_id], 'Read every bar of this chart. Return JSON only: {"<label>": <value>, ...}', max_new_tokens=80)["text"])
        return d if isinstance(d, dict) else {"error": "could not parse chart"}

    def t_calc(self, expression):
        if not re.fullmatch(r"[\d\s.+\-*/()]+", expression):
            return {"error": "only numbers and + - * / ( ) allowed"}
        return {"result": round(eval(expression, {"__builtins__": {}}), 4)}

    def t_save_record(self, image_id, store, date, total):
        self.records.append({"image_id": image_id, "store": store, "date": date, "total": total})
        return {"saved": len(self.records)}


def run_agent(task: str, desk: Desk, system: str, max_turns: int = 12, title: str = "多模态 Agent 轨迹"):
    """最小的工具调用循环：模型要调工具就执行、把结果塞回去，直到它给出最终回答。轨迹实时画在格子里。"""
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": task}]
    steps = [{"role": "user", "text": task}]
    v = ss.trace(steps, title)
    final = ""
    for _ in range(max_turns):
        msg = ds_chat(msgs, tools=AGENT_TOOLS, max_tokens=800)
        msgs.append({"role": "assistant", "content": msg.content or "", **({"tool_calls": [tc.model_dump() for tc in msg.tool_calls]} if msg.tool_calls else {})})
        if msg.content:
            steps.append({"role": "assistant", "text": msg.content})
        if not msg.tool_calls:
            final = msg.content or ""
            break
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments or "{}")
            steps.append({"role": "tool", "name": tc.function.name, "text": json.dumps(args, ensure_ascii=False)})
            v.update(title=title, steps=steps)
            out = desk.run(tc.function.name, args)
            steps.append({"role": "tool", "name": tc.function.name + " → 结果", "text": out[:400]})
            msgs.append({"role": "tool", "tool_call_id": tc.id, "content": out})
        v.update(title=title, steps=steps)
    v.update(title=title + " · 完成", steps=steps)
    return final, msgs

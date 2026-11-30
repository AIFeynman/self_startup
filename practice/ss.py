"""实践课在内核里用的小工具：可视化（平台原生渲染，不依赖 matplotlib）、调本机 Claude、取数据、带实时曲线的训练。

所有可视化都输出 MIME application/vnd.ssviz+json，平台前端按 kind 渲染；display_id 可原地更新（实时曲线）。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

MIME = "application/vnd.ssviz+json"
PLATFORM = os.environ.get("SS_PLATFORM", "http://127.0.0.1:8780")
RUNTIME = os.environ.get("SS_RUNTIME", "local")


def _colab_html(kind: str, data: dict) -> str:
    """Colab 没有平台的 ssviz 渲染器：把常用可视化（尤其是 train_live 实时曲线）渲染成原生 HTML/SVG。"""
    import html as _h
    esc = lambda x: _h.escape(str(x))
    title = f"<div style='font-weight:600;margin:4px 0'>{esc(data['title'])}</div>" if data.get("title") else ""
    if kind == "note":
        bg = "#fff4e5" if data.get("level") == "warn" else "#f4f6f8"
        return f"<div style='padding:6px 10px;border-radius:6px;background:{bg};font-size:13px'>{esc(data.get('text', ''))}</div>"
    if kind == "kv":
        rows = "".join(f"<tr><td style='color:#666;padding:2px 12px 2px 0'>{esc(k)}</td><td style='padding:2px 0'>{esc(v)}</td></tr>"
                       for k, v in data.get("items", []))
        return f"{title}<table style='border-collapse:collapse;font-size:13px'>{rows}</table>"
    if kind == "table":
        th = "".join(f"<th style='border-bottom:1px solid #ddd;padding:4px 8px;text-align:left'>{esc(c)}</th>" for c in data.get("cols", []))
        tb = "".join("<tr>" + "".join(f"<td style='border-bottom:1px solid #eee;padding:4px 8px'>{esc(x)}</td>" for x in r) + "</tr>"
                     for r in data.get("rows", []))
        return f"{title}<table style='border-collapse:collapse;font-size:12.5px'><tr>{th}</tr>{tb}</table>"
    if kind == "line":
        series = data.get("series", [])
        pts = [p for _, ps in series for p in ps]
        colors = ("#b8432f", "#2f7a4a", "#4a6fa5", "#8a5aa8", "#c9a96e", "#3a9a9a")
        svg = "<div style='color:#888;font-size:12px'>等待首批训练日志…</div>"
        if pts:
            w, h, l, b = 600, 200, 48, 22
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            x0, x1 = min(xs), max(max(xs), min(xs) + 1)
            y0, y1 = min(ys), max(max(ys), min(ys) + 1e-6)
            X = lambda x: l + (x - x0) / (x1 - x0) * (w - l - 8)
            Y = lambda y: 8 + (1 - (y - y0) / (y1 - y0)) * (h - b - 8)
            lines = []
            for i, (name, ps) in enumerate(series):
                if not ps:
                    continue
                poly = " ".join(f"{X(p[0]):.1f},{Y(p[1]):.1f}" for p in ps)
                lines.append(f"<polyline fill='none' stroke='{colors[i % len(colors)]}' stroke-width='2' points='{poly}'/>")
            leg = " ".join(f"<span style='color:{colors[i % len(colors)]};margin-right:10px'>● {esc(n)}</span>" for i, (n, _) in enumerate(series))
            svg = (f"<svg viewBox='0 0 {w} {h}' style='max-width:640px;width:100%;height:auto;background:#fafafa;border:1px solid #eee;border-radius:6px'>"
                   f"<text x='{l-4}' y='{Y(y1)+4}' font-size='10' text-anchor='end' fill='#666'>{y1:.3g}</text>"
                   f"<text x='{l-4}' y='{Y(y0)+4}' font-size='10' text-anchor='end' fill='#666'>{y0:.3g}</text>"
                   f"<text x='{l}' y='{h-4}' font-size='10' fill='#666'>{esc(data.get('x','step'))} {x0}</text>"
                   f"<text x='{w-8}' y='{h-4}' font-size='10' text-anchor='end' fill='#666'>{x1}</text>"
                   f"{''.join(lines)}</svg><div style='font-size:12px;margin-top:2px'>{leg}</div>")
        tail = "\n".join(data.get("tail", []))
        pre = f"<pre style='font-size:11.5px;color:#555;background:#f7f7f7;padding:6px 8px;border-radius:4px;max-height:11em;overflow:auto;margin:6px 0 0'>{esc(tail)}</pre>" if tail else ""
        return f"{title}{svg}{pre}"
    return f"{title}<pre style='font-size:12px'>{esc(json.dumps(data, ensure_ascii=False)[:1500])}</pre>"


def _is_colab() -> bool:
    if os.environ.get("SS_VIZ") == "platform":
        return False
    return RUNTIME == "colab" or "COLAB_RELEASE_TAG" in os.environ or "COLAB_GPU" in os.environ


class View:
    def __init__(self, kind: str, data: dict, plain: str = ""):
        from IPython.display import display
        self.kind = kind
        payload = {"text/html": _colab_html(kind, data), "text/plain": plain or kind} if _is_colab() else {MIME: {"kind": kind, **data}, "text/plain": plain or kind}
        self.h = display(payload, raw=True, display_id=True)

    def _ipython_display_(self):   # 作为格子最后一行的返回值时不再重复显示
        pass

    def update(self, **data):
        payload = {"text/html": _colab_html(self.kind, data), "text/plain": self.kind} if _is_colab() else {MIME: {"kind": self.kind, **data}, "text/plain": self.kind}
        self.h.update(payload, raw=True)


def show(kind: str, **data) -> View:
    """通用出口：show('table', cols=[...], rows=[...])。"""
    return View(kind, data)


def kv(pairs: dict | list, title: str = "") -> View:
    items = list(pairs.items()) if isinstance(pairs, dict) else list(pairs)
    return View("kv", {"title": title, "items": [[str(k), str(v)] for k, v in items]})


def table(rows: list, cols: list | None = None, title: str = "", headers: list | None = None) -> View:
    cols = cols or headers          # 表头参数两个名字都认（cols / headers），Claude 写实验代码时常用后者
    if rows and isinstance(rows[0], dict):
        cols = cols or list(rows[0].keys())
        rows = [[r.get(c, "") for c in cols] for r in rows]
    return View("table", {"title": title, "cols": cols or [], "rows": [[str(x) for x in r] for r in rows[:200]]})


def bars(items: dict | list, title: str = "", unit: str = "", stacked: bool = False) -> View:
    """items: {名字: 数值} 或 [(名字, 数值, 备注)]；stacked=True 画成一条占比条。"""
    it = list(items.items()) if isinstance(items, dict) else list(items)
    return View("bars", {"title": title, "unit": unit, "stacked": stacked,
                         "items": [[str(x[0]), float(x[1]), str(x[2]) if len(x) > 2 else ""] for x in it]})


def _byte_map() -> dict:
    """ByteLevel BPE 把每个字节映射成一个可见字符（GPT-2 方案），这里反查回字节。"""
    bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("¡"), ord("¬") + 1)) + list(range(ord("®"), ord("ÿ") + 1))
    cs, n = bs[:], 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return {chr(c): b for b, c in zip(bs, cs)}


_BYTES = _byte_map()


def piece(text: str, raw_token: str) -> str:
    """单个 token 只解码出半个汉字（显示成 �）时，改成显示它的原始字节，如 ‹E6 94›。"""
    if "\ufffd" not in text:
        return text
    try:
        return "‹" + " ".join(f"{_BYTES[ch]:02X}" for ch in raw_token) + "›"
    except KeyError:
        return text


def tokens(text: str, tokenizer, title: str = "") -> View:
    ids = tokenizer(text, add_special_tokens=False).input_ids
    pieces = [piece(tokenizer.decode([i]), r) for i, r in zip(ids, tokenizer.convert_ids_to_tokens(ids))]
    return View("tokens", {"title": title or f"{len(text)} 个字符 → {len(ids)} 个 token",
                           "items": [[p, int(i)] for p, i in zip(pieces, ids)]})


def pieces(items: list, title: str = "") -> View:
    """直接显示 [(片段, id)] 或 [(片段, id, 是否高亮)]：用于自训分词器、标出参与 loss 的 token 等。"""
    return View("tokens", {"title": title, "items": [[str(x[0]), int(x[1]), *([bool(x[2])] if len(x) > 2 else [])] for x in items]})


def topk(pairs: list, title: str = "下一个词的概率") -> View:
    return View("bars", {"title": title, "unit": "%", "stacked": False,
                         "items": [[repr(t)[1:-1] if t.strip() != t or not t else t, round(float(p) * 100, 2), ""] for t, p in pairs]})


def heat(values, rows: list, cols: list, title: str = "") -> View:
    v = [[round(float(x), 4) for x in r] for r in (values.tolist() if hasattr(values, "tolist") else values)]
    return View("heat", {"title": title, "rows": [str(x) for x in rows], "cols": [str(x) for x in cols], "values": v})


def _pil(img):
    from PIL import Image
    if isinstance(img, (str, Path)):
        return Image.open(img)
    if isinstance(img, Image.Image):
        return img
    import numpy as np
    a = np.asarray(img)
    if a.dtype != np.uint8:
        a = (np.clip(a.astype(np.float32), 0, 1) * 255).round().astype(np.uint8)
    return Image.fromarray(a[..., 0] if a.ndim == 3 and a.shape[2] == 1 else a)


def _image_item(img, boxes, caption: str, max_side: int) -> dict:
    import base64
    import io
    from PIL import Image
    im = _pil(img)
    im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
    s = min(1.0, max_side / max(im.size))
    if s < 1:
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    bx = [[round(float(v) * s, 2) for v in b[:4]] + [str(b[4]) if len(b) > 4 else ""] for b in boxes or []]
    return {"src": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(), "w": im.width, "h": im.height,
            "boxes": bx, "caption": str(caption or "")}


def image(img, title: str = "", boxes=None, caption="", max_side: int = 512) -> View:
    """显示彩色图片：img 是 PIL.Image / numpy 数组（uint8，或 0–1 浮点）/ 文件路径；传列表就排成网格。
    boxes=[(x1, y1, x2, y2, 标签), ...] 用原图像素坐标，页面上叠加成检测框；多张图时 boxes、caption 按图给列表。长边超过 max_side 会等比缩小。"""
    if not isinstance(img, (list, tuple)):
        return View("image", {"title": title, "caption": "", "items": [_image_item(img, boxes, caption, max_side)]})
    bxs = list(boxes) if boxes is not None else [None] * len(img)
    caps = list(caption) if isinstance(caption, (list, tuple)) else [""] * len(img)
    return View("image", {"title": title, "caption": "" if isinstance(caption, (list, tuple)) else str(caption or ""),
                          "items": [_image_item(i, b, c, max_side) for i, b, c in zip(img, bxs, caps)]})


def compare(a_title: str, a_text: str, b_title: str, b_text: str, title: str = "") -> View:
    return View("compare", {"title": title, "a": [a_title, a_text], "b": [b_title, b_text]})


def line(series: dict, title: str = "", x: str = "step", y: str = "loss") -> View:
    return View("line", {"title": title, "x": x, "y": y, "series": [[k, v] for k, v in series.items()]})


def sweep(fn, values: list, param: str = "参数", title: str = "", x: str = "x", y: str = "y", start=None) -> View:
    """拖滑块看一个参数怎么改变曲线（代替 ipywidgets）。对 values 里每个值调一次 fn(值)，返回 {曲线名: [(x, y), ...]}
    或只一条 [(x, y), ...]；想在图下写一句读数就返回 (曲线, "说明")。全部先算好送到页面，拖动时不再跑内核，所有取值共用一套坐标。"""
    frames, notes = [], []
    for v in values:
        r = fn(v)
        r, note = r if isinstance(r, tuple) else (r, "")
        r = r if isinstance(r, dict) else {y: r}
        frames.append([[k, [[float(a), float(b)] for a, b in pts]] for k, pts in r.items()])
        notes.append(str(note))
    pts = [p for f in frames for _, s in f for p in s]
    rng = [min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)] if pts else None
    i = values.index(start) if start in values else len(values) // 2
    return View("sweep", {"title": title, "param": param, "values": list(values), "frames": frames, "notes": notes,
                          "x": x, "y": y, "range": rng, "start": i})


def trace(steps: list, title: str = "Agent 运行轨迹") -> View:
    """steps: [{role: user|assistant|tool|thought, name?, text}]"""
    return View("trace", {"title": title, "steps": steps})


def code(text: str, lang: str = "python", title: str = "", start: int = 1, mark=()) -> View:
    """带行号和高亮的代码块；start 是第一行的行号，mark 里的行号会标亮。lang: python / ts / js / yaml / json / bash。"""
    return View("code", {"title": title, "code": str(text), "lang": lang, "start": int(start), "mark": [int(x) for x in mark]})


def note(text: str, level: str = "info") -> View:
    return View("note", {"text": text, "level": level})


# ---------- 环境 ----------

def env_info() -> View:
    import platform
    info = {"运行环境": "阿里云 GPU" if RUNTIME == "cloud" else "本机", "Python": platform.python_version()}
    try:
        import torch
        info["PyTorch"] = torch.__version__
        if torch.cuda.is_available():
            p = torch.cuda.get_device_properties(0)
            info["加速"] = f"CUDA · {p.name} · {p.total_memory / 2**30:.0f} GB 显存"
            info["bf16"] = "支持" if torch.cuda.is_bf16_supported() else "不支持"
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            info["加速"] = "Apple MPS（统一内存）"
        else:
            info["加速"] = "只有 CPU"
    except ImportError:
        info["PyTorch"] = "未安装"
    return kv(info, "运行环境")


def device() -> str:
    import torch
    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


# ---------- 调本机 Claude（经平台；云端经 SSH 反向隧道） ----------

def llm(prompt: str, system: str = "", timeout: int = 600) -> str:
    import httpx
    r = httpx.post(PLATFORM + "/api/practice/llm", json={"prompt": prompt, "system": system}, timeout=timeout, trust_env=False)
    r.raise_for_status()
    return r.json()["text"]


# ---------- 数据：只取前 N 行，不下整个数据集 ----------

MS = "https://www.modelscope.cn/datasets/{repo}/resolve/master/{file}"


def fetch_head(repo: str, file: str, lines: int, dst: str) -> str:
    """从 ModelScope 流式读前 N 行存到 dst（几 MB），够课堂小跑；全量用 modelscope download。"""
    import httpx
    p = Path(dst)
    if p.exists() and sum(1 for _ in p.open(encoding="utf-8")) >= lines:
        return str(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with httpx.stream("GET", MS.format(repo=repo, file=file), follow_redirects=True, timeout=120) as r, p.open("w", encoding="utf-8") as f:
        r.raise_for_status()
        for ln in r.iter_lines():
            if ln.strip():
                f.write(ln + "\n")
                n += 1
                if n >= lines:
                    break
    return str(p)


# ---------- 带实时 loss 曲线的训练 ----------

class Points(list):
    """训练曲线的点；作为格子最后一行时不再打印一长串数字。"""
    def _ipython_display_(self):
        pass


STEP_RE = re.compile(r"\((\d+)/(\d+)\)")


_ORIG_SUBPROCESS_RUN = subprocess.run


def _streaming_run(args, *p, **kw):
    """在 Jupyter 内核里拦截未重定向的 subprocess.run，把 pip / modelscope download 等中间日志实时推到平台前端。"""
    if kw.get("capture_output") or kw.get("stdout") is not None or kw.get("stderr") is not None:
        return _ORIG_SUBPROCESS_RUN(args, *p, **kw)
    import sys
    check = kw.pop("check", False)
    timeout = kw.pop("timeout", None)
    kw.pop("text", None)
    kw.pop("universal_newlines", None)
    env = {**(kw.pop("env", None) or os.environ), "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen(args, *p, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=env, **kw)
    buf, tail, last_flush = [], [], 0.0
    v = View("note", {"text": "执行中…", "level": "info"})
    try:
        assert proc.stdout is not None
        while True:
            ch = proc.stdout.read(1)
            if not ch:
                break
            if ch in ("\n", "\r"):
                line = "".join(buf).strip()
                buf.clear()
                if line:
                    if ch == "\r" and tail and ("%" in line or "MB" in line or "it/s" in line):
                        tail[-1] = line
                    else:
                        tail = (tail + [line])[-16:]
                    now = time.time()
                    if now - last_flush > 0.5:
                        v.update(text="\n".join(tail), level="info")
                        last_flush = now
            else:
                buf.append(ch)
        if buf:
            tail = (tail + ["".join(buf).strip()])[-16:]
        rc = proc.wait(timeout=timeout)
    except Exception:
        proc.kill()
        raise
    if tail:
        v.update(text="\n".join(tail), level="warn" if rc else "info")
    if check and rc:
        raise subprocess.CalledProcessError(rc, args)
    return subprocess.CompletedProcess(args, rc)


if "ipykernel" in os.environ.get("MPLBACKEND", "") or "IPYKERNEL_CELL_NAME" in os.environ or RUNTIME in ("local", "colab", "cloud"):
    try:
        from IPython import get_ipython as _get_ip
        if _get_ip() is not None and subprocess.run is _ORIG_SUBPROCESS_RUN:
            subprocess.run = _streaming_run
    except Exception:
        pass


def train_live(cmd: str, cwd: str = ".", title: str = "训练中", metrics=("loss",), sample=None, every: int = 0) -> list:
    """跑训练命令，从日志里解析 (step/total) 和 metrics 里每个指标（如 loss / ce / distill / reward）画实时曲线。
    返回第一个指标的 [[step, 值], ...]；sample() 返回字符串时每 every 步插一条生成样例。"""
    import sys
    if cmd.startswith("python "):
        cmd = f'"{sys.executable}" -u ' + cmd[7:]          # 用内核同一个 Python 环境；-u 让日志实时吐出来
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTORCH_ENABLE_MPS_FALLBACK": "1"}
    res = {m: re.compile(rf"(?<![\w_]){re.escape(m)}:\s*(-?[\d.]+(?:e-?\d+)?)") for m in metrics}
    series = {m: [] for m in metrics}
    tail, samples = [], []
    v = View("line", {"title": title, "x": "step", "y": metrics[0], "series": [[m, []] for m in metrics], "tail": [], "samples": [], "progress": None})
    t0, last, prog, progress = time.time(), 0.0, "", None
    p = subprocess.Popen(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
    for ln in p.stdout:
        tail = (tail + [ln.rstrip()])[-30:]
        sm = STEP_RE.search(ln)
        got = False
        if sm:
            step, total = int(sm[1]), max(1, int(sm[2]))
            elapsed = time.time() - t0
            pct = min(100.0, round(step / total * 100, 1))
            eta = int(elapsed * (total - step) / max(1, step)) if step > 0 else 0
            progress = {"step": step, "total": total, "pct": pct, "elapsed": int(elapsed), "eta": eta}
            for m, rx in res.items():
                mm = rx.search(ln)
                if mm:
                    series[m].append([step, float(mm[1])])
                    got = True
            if got:
                prog = f"{step}/{total} ({pct}%) · {elapsed:.0f}s"
                if sample and every and step // every > len(samples):
                    samples.append([step, sample()])
        if time.time() - last > 0.8 or got:
            v.update(title=title + (f" · {prog}" if prog else f" · {time.time() - t0:.0f}s"), x="step", y=metrics[0],
                     series=[[m, series[m]] for m in metrics], tail=tail, samples=samples, progress=progress)
            last = time.time()
    p.wait()
    v.update(title=title + (" · 完成" if p.returncode == 0 else f" · 退出码 {p.returncode}"), x="step", y=metrics[0],
             series=[[m, series[m]] for m in metrics], tail=tail, samples=samples, progress=progress)
    if p.returncode:
        raise RuntimeError("训练命令失败，见上面日志最后几行")
    return Points(series[metrics[0]])


# ---------- minimind 课程用：官方权重、加载模型、对话、拉回云端权重 ----------

MS_MODEL = "https://www.modelscope.cn/models/{repo}/resolve/master/{file}"
_TOK = {}


def weights(file: str, repo: str = "gongjy/minimind-3-pytorch", out: str = "out/official") -> str:
    """把作者发布的官方权重（如 full_sft_768.pth，约 138MB）下到 out/official/，已有就跳过。和自己训的 out/*.pth 分开放，不会互相覆盖。"""
    import httpx
    p = Path(out) / file
    if p.exists() and p.stat().st_size > 1000:
        return str(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    v = View("note", {"text": f"下载官方权重 {file}…", "level": "info"})
    tmp, got, t0 = p.with_suffix(".part"), 0, time.time()
    with httpx.stream("GET", MS_MODEL.format(repo=repo, file=file), follow_redirects=True, timeout=300) as r, tmp.open("wb") as f:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        for chunk in r.iter_bytes(1 << 20):
            f.write(chunk)
            got += len(chunk)
            if time.time() - t0 > 1:
                v.update(text=f"下载官方权重 {file}：{got / 1e6:.0f} / {total / 1e6:.0f} MB", level="info")
                t0 = time.time()
    tmp.rename(p)
    v.update(text=f"已下载 {file}（{got / 1e6:.0f} MB）", level="info")
    return str(p)


def tokenizer(path: str = "./model"):
    if path not in _TOK:
        from transformers import AutoTokenizer
        _TOK[path] = AutoTokenizer.from_pretrained(path)
    return _TOK[path]


def load(weight: str = "full_sft", moe: bool = False, lora: str = "", path: str = "", mine: bool = False, hidden_size: int = 768,
         layers: int = 8, rope_scaling: bool = False, dev: str = ""):
    """加载 minimind。默认加载作者发布的官方权重（weight = pretrain / full_sft / dpo / grpo / ppo_actor / agent …，没有就自动下载）；
    mine=True 加载自己训的 out/<weight>_768.pth；path= 指定任意文件。"""
    import torch
    from model.model_minimind import MiniMindConfig, MiniMindForCausalLM
    name = f"{weight}_{hidden_size}{'_moe' if moe else ''}.pth"
    file = path or (f"out/{name}" if mine else f"out/official/{name}")
    if not Path(file).exists():
        if path or mine:
            raise FileNotFoundError(f"{file} 不存在：先跑这一课前面的训练格子")
        weights(name)
    m = MiniMindForCausalLM(MiniMindConfig(hidden_size=hidden_size, num_hidden_layers=layers, use_moe=moe, inference_rope_scaling=rope_scaling))
    m.load_state_dict(torch.load(file, map_location="cpu", weights_only=True), strict=False)
    if lora:
        from model.model_lora import apply_lora, load_lora
        lp = lora if lora.endswith(".pth") else f"out/official/{lora}_{hidden_size}.pth"
        if not Path(lp).exists():
            weights(Path(lp).name)
        apply_lora(m)
        load_lora(m, lp)
    return m.to(dev or device()).eval()


def chat(model, prompt, history=None, open_thinking=False, tools=None, max_new_tokens=256, temperature=0.7, top_p=0.9, raw=False) -> str:
    """一问一答。prompt 是字符串或完整 messages；raw=True 不套对话模板（给预训练模型续写用）。"""
    import torch
    tok = tokenizer()
    if raw:
        text = tok.bos_token + prompt
    else:
        msgs = prompt if isinstance(prompt, list) else [*(history or []), {"role": "user", "content": prompt}]
        text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, open_thinking=open_thinking, tools=tools)
    dev = next(model.parameters()).device
    ids = tok(text, return_tensors="pt").to(dev)
    with torch.no_grad():
        out = model.generate(ids["input_ids"], attention_mask=ids["attention_mask"], max_new_tokens=max_new_tokens, do_sample=temperature > 0,
                             temperature=max(temperature, 1e-5), top_p=top_p, eos_token_id=tok.eos_token_id, pad_token_id=tok.pad_token_id)
    return tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=not tools and not open_thinking)


def from_cloud(path: str) -> str:
    """把云端课程目录里的文件（比如云上训的 out/pretrain_768.pth）拉回本机同一位置。"""
    import httpx
    r = httpx.post(PLATFORM + "/api/practice/pull", json={"course": Path.cwd().name, "path": path}, timeout=1800, trust_env=False)
    if r.status_code != 200:
        raise RuntimeError(r.json().get("detail", r.text))
    return r.json()["path"]


# ---------- DeepSeek Harness（dsh）：跑一次 Agent，实时轨迹 + 计费 + 上限 ----------
# 价格：USD / 百万 token（缓存命中、未命中、输出），取高峰价，宁可多记
PRICE = {"deepseek-v4-flash": (0.014, 0.44, 1.32), "deepseek-v4-pro": (0.044, 1.32, 3.96)}
USD_CNY = 7.2
CELL_CAP, COURSE_CAP = 2.0, 60.0
WORK = Path(os.environ.get("SS_WORK", ".")).resolve()
DSH = WORK / "dsh"
LEDGER = DSH / "cost.json"


class OverBudget(RuntimeError):
    pass


def cost_of(usage: dict, model: str = "deepseek-v4-flash") -> float:
    """一次模型调用的花费（元）。dsh 的 inputTokens 不含缓存命中部分。"""
    hit, miss, out = PRICE.get(model, PRICE["deepseek-v4-pro"])
    usd = (usage.get("cacheReadTokens", 0) * hit + (usage.get("inputTokens", 0) + usage.get("cacheWriteTokens", 0)) * miss
           + usage.get("outputTokens", 0) * out) / 1e6
    return usd * USD_CNY


def _cell() -> int:
    try:
        return get_ipython().execution_count   # noqa: F821
    except NameError:
        return 0


def ledger() -> dict:
    try:
        return json.loads(LEDGER.read_text())
    except (FileNotFoundError, ValueError):
        return {"total": 0.0, "cells": {}}


def _charge(yuan: float) -> tuple[float, float]:
    d = ledger()
    key = f"{os.getpid()}:{_cell()}"
    d["total"] = d.get("total", 0.0) + yuan
    d["cells"][key] = d["cells"].get(key, 0.0) + yuan
    DSH.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(d))
    return d["cells"][key], d["total"]


def spent() -> View:
    d = ledger()
    return kv({"整门课已花": f"{d.get('total', 0):.3f} 元 / 上限 {COURSE_CAP:.0f} 元", "跑过的格子": len(d.get("cells", {}))}, "DeepSeek 花费")


def workspace(name: str, files: dict | None = None, fresh: bool = True) -> Path:
    """建一个练习用的工作目录（在课程仓库外），files={相对路径: 内容}。fresh=True 先清空。"""
    import shutil
    p = DSH / "ws" / name
    if fresh and p.exists():
        shutil.rmtree(p)
    p.mkdir(parents=True, exist_ok=True)
    for rel, text in (files or {}).items():
        f = p / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    if not (p / ".git").exists():         # 自成项目根，dsh 不会往上读到外层仓库的 AGENTS.md
        subprocess.run(["git", "init", "-q", str(p)], capture_output=True)
    return p


def tree(path, title: str = "") -> View:
    p = Path(path)
    rows = [[str(f.relative_to(p)), f.stat().st_size] for f in sorted(p.rglob("*")) if f.is_file() and ".git" not in f.parts]
    return table(rows, ["文件", "字节"], title or f"{p.name}/")


def _text(content) -> str:
    return "".join(c.get("text", "") for c in content or [] if c.get("type") == "text")


class Run:
    """一次 Agent 运行的结果：final / reason / events / tools / steps / usage / cost / session / seconds。"""
    def __init__(self, session, model):
        self.session, self.model = session, model
        self.final, self.reason, self.events, self.steps, self.calls = "", None, [], [], []
        self.usage, self.cost, self.seconds, self.approvals, self.sub_usage = [], 0.0, 0.0, [], []

    @property
    def tools(self) -> list:
        return [c["name"] for c in self.calls]

    def tokens(self) -> dict:
        keys = ("inputTokens", "cacheReadTokens", "outputTokens")
        return {k: sum(u.get(k, 0) for u in self.usage) for k in keys}

    def of(self, *types) -> list:
        return [e for e in self.events if e["type"] in types]

    def summary(self) -> View:
        t = self.tokens()
        hit = t["cacheReadTokens"] / max(1, t["cacheReadTokens"] + t["inputTokens"])
        return kv({"结束原因": self.reason, "模型调用": len(self.usage), "工具调用": " → ".join(self.tools) or "无",
                   "输入（未命中缓存）": t["inputTokens"], "输入（命中缓存）": t["cacheReadTokens"], "缓存命中率": f"{hit:.0%}",
                   "输出": t["outputTokens"], "花费": f"{self.cost:.4f} 元", "耗时": f"{self.seconds:.1f} 秒"}, "这次运行")

    def _ipython_display_(self):
        pass


def _short(s: str, n: int = 600) -> str:
    s = s.strip()
    return s if len(s) <= n else s[:n] + f" …（共 {len(s)} 字）"


def harness(ws=None, profile: str = "sdk", patches=(), env: dict | None = None, model: str = "deepseek-v4-flash",
            home: str | None = None, approve=None, **kw):
    """起一个 dsh 运行时（DeepSeekHarness）。home 默认按 profile 分开（不同 profile 的会话存储格式不同）。
    approve(tool_name, reason) -> bool：给了就开启审批请求，每次需要批准时调用它。"""
    from deepseek_harness import DeepSeekHarness
    env = dict(env or {})
    if "DSH_AGENTS_HOME" not in env:      # 不读你本机 ~/.agents 里的全局指令和 skill
        (DSH / "agents-home").mkdir(parents=True, exist_ok=True)
        env["DSH_AGENTS_HOME"] = str(DSH / "agents-home")
    h = DeepSeekHarness(dsh_home=str(home or DSH / f"home-{profile}"), cwd=str(ws or WORK), profile=profile,
                        patches=tuple(str(p) for p in patches), env=env, model=model,
                        approval_requests=approve is not None, **kw)
    h._ss_approve = approve
    return h


def _approver(h):
    import threading

    def loop():
        while True:
            try:
                req = h.client.next_request()
            except BaseException:
                return
            if req.method != "approval/request":
                h.client.respond_error(req.id, -32601, "unsupported")
                continue
            p = req.payload
            ok = bool(h._ss_approve(p.get("toolName"), p.get("reason") or ""))
            h._ss_run.approvals.append({"tool": p.get("toolName"), "reason": p.get("reason") or "", "allowed": ok})
            h.client.respond(req.id, {"outcome": "allowed-once" if ok else "rejected"})
    threading.Thread(target=loop, daemon=True).start()


def agent(prompt: str, ws=None, h=None, session: str | None = None, resume: bool = False, title: str = "",
          show: bool = True, quiet_tools: bool = False, on_event=None, **hkw) -> Run:
    """让 dsh 跑一轮：边跑边在格子里画轨迹，按真实 usage 记账，单格超 CELL_CAP 或整门超 COURSE_CAP 就中止。
    h：复用已起的 harness（同一会话多轮、resume 时用）；不给就临时起一个，跑完关掉。
    on_event(event, run, h)：每个会话事件都回调一次（例如跑到第几步时插一句话）。"""
    if os.environ.get("SS_DSH_FAKE"):
        return _fake_run(prompt, session, show, title)
    own = h is None
    h = h or harness(ws, **hkw)
    model = h.config.model
    sid = session or f"s{int(time.time() * 1000)}"
    run = Run(sid, model)
    steps = [{"role": "user", "text": prompt}]
    view = trace(steps, title or "dsh 运行轨迹") if show else None
    names = {}
    t0 = time.time()

    def charge(u):
        c = cost_of(u, model)
        run.cost += c
        cell, total = _charge(c)
        if cell > CELL_CAP or total > COURSE_CAP:
            raise OverBudget(f"超出上限：本格 {cell:.2f} 元（上限 {CELL_CAP}）、整门 {total:.2f} 元（上限 {COURSE_CAP}）")

    def on(n):
        if n.method != "session.event":
            return
        e = n.payload.get("event") or {}
        if n.payload.get("sessionId") != sid:      # 子 Agent 的会话：只记账，不画进主轨迹
            u = (e.get("data") or {}).get("usage") if e.get("type") == "assistant/message" else None
            if u:
                run.sub_usage.append(u)
                charge(u)
            return
        run.events.append(e)
        typ, d = e.get("type"), e.get("data") or {}
        if typ == "assistant/message":
            msg = d.get("message") or {}
            if d.get("usage"):
                run.usage.append(d["usage"])
                charge(d["usage"])
            txt = _text(msg.get("content"))
            has_call = any(c.get("type") == "tool-call" for c in msg.get("content") or [])
            if txt.strip():
                steps.append({"role": "thought" if has_call else "assistant", "text": _short(txt, 1200)})
        elif typ == "tool/call":
            run.calls.append({"name": d.get("name"), "arguments": d.get("arguments"), "id": d.get("callId")})
            names[d.get("callId")] = d.get("name")
            steps.append({"role": "thought", "name": d.get("name"), "text": f"调用 {d.get('name')}  {_short(str(d.get('arguments')), 400)}"})
        elif typ == "tool/result" and not quiet_tools:
            msg = d.get("message") or {}
            steps.append({"role": "tool", "text": f"{names.get(msg.get('toolCallId'), '')} → {_short(_text(msg.get('content')), 500)}"})
        elif typ in ("compaction/end", "context/compacted", "agent/compacted"):
            steps.append({"role": "thought", "text": f"[{typ}]"})
        elif typ == "user/message" and run.calls:
            steps.append({"role": "user", "text": "插话：" + _short(_text((d.get("message") or {}).get("content")), 300)})
        if on_event:
            on_event(e, run, h)
        if view:
            view.update(title=f"{title or 'dsh 运行轨迹'} · {len(run.usage)} 次调用 · {run.cost:.4f} 元", steps=steps)

    try:
        h._ss_run = run
        if h._ss_approve is not None and not getattr(h, "_ss_approver", False):
            h.start()
            _approver(h)
            h._ss_approver = True
        s = h.resume_session(sid) if resume else h.start_session(sid)
        r = s.run(prompt, on_notification=on)
        run.final, run.reason = r.final_response, r.finish_reason
    except OverBudget as e:
        run.reason = "over-budget"
        note(str(e), "warn")
        own = True
    finally:
        run.seconds = time.time() - t0
        if own:
            h.close()
    if view:
        view.update(title=f"{title or 'dsh 运行轨迹'} · {run.reason} · {len(run.usage)} 次调用 · {run.cost:.4f} 元 · {run.seconds:.0f} 秒", steps=steps)
    return run


def _fake_run(prompt, session, show, title) -> Run:
    """只给平台自测用：不起 dsh、不调模型，返回一份形状和真运行一样的合成结果。"""
    run = Run(session or "fake", "deepseek-v4-flash")
    u = {"inputTokens": 900, "outputTokens": 40, "cacheReadTokens": 16000, "cacheWriteTokens": 0, "totalTokens": 16940}
    tool = {"name": "bash", "inputSchema": {}}
    run.events = [{"type": "request/header", "data": {"header": {"tools": [tool]}}},
                  {"type": "system/message", "data": {"message": {"content": [{"type": "text", "text": "You are a coding agent."}]}}},
                  {"type": "assistant/message", "data": {"usage": u, "message": {"content": [{"type": "text", "text": "（假运行）"}]}}},
                  {"type": "tool/call", "data": {"name": "bash", "arguments": "{}", "callId": "c1"}},
                  {"type": "turn/end", "data": {"reason": {"kind": "completed"}}}]
    run.usage, run.calls = [u], [{"name": "bash", "arguments": "{}", "id": "c1"}]
    run.cost, run.final, run.reason, run.seconds = cost_of(u), "（假运行，没有调用模型）", "completed", 0.1
    if show:
        trace([{"role": "user", "text": prompt}, {"role": "assistant", "text": run.final}], (title or "dsh 运行轨迹") + " · 假运行")
    return run

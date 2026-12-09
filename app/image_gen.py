"""两种出图，都存进对话图片库、返回可在页面里显示的链接：调本机 Codex / Antigravity CLI 生图（两者都自带生图工具）；或把助手写的 SVG 渲染成 PNG。
只读的阅读助手通过 image_gen_mcp 调平台接口用它：生图的 CLI 只在一次性的临时目录里写文件。"""
from __future__ import annotations

import re
import shutil
import subprocess
import threading
import uuid

from . import agent, chat_images, db

ENGINES = {"codex": "Codex", "antigravity": "Antigravity"}
active = 0  # 正在出图的请求数；自动重启要等它归零，否则请求被打断、图白画
_lock = threading.Lock()
PROMPT = """用你自带的图片生成工具生成一张图，要求如下：
<<<要求
{prompt}
要求>>>
生成后把图片文件复制到 {out}（PNG 或 JPEG 都行，保留扩展名 .png）。不要做别的事，不要写说明文档。
完成后只回复这个文件的绝对路径。"""


def generate(prompt: str, engine: str = "codex") -> dict:
    """返回 {id, name, url, engine}；失败抛 ValueError（带原因）。"""
    if engine not in ENGINES:
        raise ValueError(f"engine 只能是 {' / '.join(ENGINES)}")
    if not prompt.strip():
        raise ValueError("先写要画什么")
    global active
    with _lock:
        active += 1
    try:
        return _generate(prompt, engine)
    finally:
        with _lock:
            active -= 1


def _generate(prompt: str, engine: str) -> dict:
    work = (db.DATA_DIR / "workspace" / "imagegen").resolve() / uuid.uuid4().hex   # data 是软链，Codex 沙箱不让往含软链的路径写
    work.mkdir(parents=True)
    out = work / "out.png"
    try:
        r = agent.run_once(PROMPT.format(prompt=prompt.strip()[:6000], out=out), module="imagegen", engine=engine,
                           cwd=str(work), add_dirs=[str(work)], fallback=False)
        raw = out.read_bytes() if out.is_file() else b""
        mime = chat_images.sniff(raw)
        if not mime:
            tail = (r.get("text") or r.get("log") or "").strip()[-400:]
            raise ValueError(f"{ENGINES[engine]} 没有生成出图片" + (f"：{tail}" if tail else ""))
        if len(raw) > chat_images.MAX_BYTES:
            raise ValueError(f"{ENGINES[engine]} 生成的图片超过 8 MB")
        return chat_images.save(f"{ENGINES[engine]}-{prompt.strip()[:20]}.png", raw, mime) | {"engine": engine}
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------- 代码画图：助手写 SVG，平台渲染成 PNG（文字、数字由代码写死，适合结构图 / 矩阵图 / 流程图）----------
SVG_MAX = 400_000
_SVG_BAD = re.compile(r"<!DOCTYPE|<!ENTITY|<script|<foreignObject|\bon\w+\s*=|@import", re.I)
_SVG_HREF = re.compile(r"""(?:xlink:)?href\s*=\s*["']\s*([^"']*)""", re.I)
_SVG_URL = re.compile(r"url\(\s*['\"]?\s*([^)'\"]*)", re.I)


def render_svg(svg: str, title: str = "图") -> dict:
    """SVG → PNG 存进对话图片库。只渲染自包含的 SVG：外链、脚本、实体一律拒绝（rsvg 会去读 href 指向的本机文件）。"""
    svg = svg.strip()
    if not svg.startswith("<svg") or not svg.endswith("</svg>"):
        raise ValueError("要给一段完整的 <svg …>…</svg>")
    if len(svg) > SVG_MAX:
        raise ValueError(f"SVG 太大（上限 {SVG_MAX // 1000} KB）")
    if _SVG_BAD.search(svg):
        raise ValueError("SVG 里不能有 DOCTYPE / 实体 / 脚本 / foreignObject / 事件属性")
    if any(not (u.startswith("#") or u.startswith("data:image/")) for u in _SVG_HREF.findall(svg) + _SVG_URL.findall(svg)):
        raise ValueError("SVG 只能引用自身的 #id 或 data:image，不能引用外部文件或网址")
    raw = b""
    for zoom in ("1.5", "1"):
        try:
            p = subprocess.run(["rsvg-convert", "-z", zoom, "-f", "png"], input=svg.encode(), capture_output=True, timeout=60)
        except FileNotFoundError:
            raise ValueError("本机没有 rsvg-convert（brew install librsvg）")
        except subprocess.TimeoutExpired:
            raise ValueError("SVG 渲染超时")
        if p.returncode:
            raise ValueError("SVG 渲染失败：" + p.stderr.decode(errors="replace")[-400:])
        raw = p.stdout
        if len(raw) <= chat_images.MAX_BYTES:
            break
    if chat_images.sniff(raw) != "image/png" or len(raw) > chat_images.MAX_BYTES:
        raise ValueError("渲染出的图片无效或超过 8 MB")
    return chat_images.save(f"{title.strip()[:30] or '图'}.png", raw, "image/png") | {"engine": "svg"}

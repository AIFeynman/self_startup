"""调本机 Codex / Antigravity CLI 生成图片（两者都自带生图工具），存进对话图片库，返回可在页面里显示的链接。
只读的阅读助手通过 image_gen_mcp 调平台接口用它：生图的 CLI 只在一次性的临时目录里写文件。"""
from __future__ import annotations

import shutil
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

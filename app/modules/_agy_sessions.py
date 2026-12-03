"""Antigravity 会话（命令行 agy 和桌面 App 同一格式）：<根目录>/conversation_summaries.db 一行一个会话（标题、工作目录、父会话），
<根目录>/conversations/<id>.db 的 steps 表一行一步，内容是没有公开 schema 的 protobuf。字段号按 2026-12 本机实测：
    步骤.1 类型   14 人  15 模型回复  132 工具  101 系统通知  17 出错  23 上下文压缩摘要
    步骤.4 状态   1 等待  2 运行中  3 完成  5 取消/中断  6 转后台  7 出错
    步骤.5.1 开始时间、5.8 结束时间（{1 秒, 2 纳秒}）；5.4 工具调用 {2 名字, 3 参数 JSON}
    人：19.3.1（或 19.2）文本；模型：20.1 文本；工具出错：31.2；出错步骤：24.3.2 / 24.3.1；工具输出：140.2.1
有标题、没有父会话的是人用的会话；`agy -p` 和子 Agent 没有标题，算自动。
只读打开（immutable），App 正在写也不加锁。"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Iterable

USER, AGENT, TOOL, NOTICE, ERROR, SUMMARY = 14, 15, 132, 101, 17, 23
PENDING, RUNNING, DONE, CANCELED, BACKGROUND, FAILED = 1, 2, 3, 5, 6, 7


def _varint(b: bytes, i: int) -> tuple[int, int]:
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return r, i


def pb(b: bytes) -> dict[int, list]:
    """protobuf 原始解码：字段号 → 值列表（varint 是 int，长度前缀是 bytes，定长是 bytes）。"""
    out: dict[int, list] = {}
    i = 0
    while i < len(b):
        key, i = _varint(b, i)
        f, wt = key >> 3, key & 7
        if wt == 0:
            v, i = _varint(b, i)
        elif wt == 1:
            v, i = b[i:i + 8], i + 8
        elif wt == 5:
            v, i = b[i:i + 4], i + 4
        elif wt == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        else:
            raise ValueError(f"wire type {wt}")
        out.setdefault(f, []).append(v)
    return out


def _get(b, *path):
    for f in path:
        if not isinstance(b, (bytes, bytearray)):
            return None
        try:
            vals = pb(b).get(f)
        except (ValueError, IndexError):
            return None
        if not vals:
            return None
        b = vals[0]
    return b


def _str(b, *path) -> str:
    v = _get(b, *path)
    return v.decode("utf-8", "replace") if isinstance(v, (bytes, bytearray)) else ""


def _time(b, *path) -> datetime | None:
    v = _get(b, *path)
    if not isinstance(v, (bytes, bytearray)):
        return None
    try:
        sec = pb(v).get(1, [0])[0]
    except (ValueError, IndexError):
        return None
    return datetime.fromtimestamp(sec) if isinstance(sec, int) and sec > 0 else None


def _connect(p: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{p}?immutable=1", uri=True)


def steps(path: Path) -> list[dict]:
    """一个会话的步骤，按顺序：{type, status, ts, end, text, tool, args, error, output}。"""
    out = []
    with _connect(path) as c:
        for idx, payload in c.execute("SELECT idx, step_payload FROM steps ORDER BY idx"):
            if not payload:
                continue
            t, st = _get(payload, 1), _get(payload, 4)
            s = {"idx": idx, "type": t, "status": st, "ts": _time(payload, 5, 1), "end": _time(payload, 5, 8),
                 "text": "", "tool": "", "args": {}, "error": "", "output": ""}
            if t == USER:
                s["text"] = _str(payload, 19, 3, 1) or _str(payload, 19, 2)
            elif t == AGENT:
                s["text"] = _str(payload, 20, 1)
            elif t == TOOL:
                s["tool"] = _str(payload, 5, 4, 2)
                try:
                    s["args"] = json.loads(_str(payload, 5, 4, 3) or "{}")
                except json.JSONDecodeError:
                    s["args"] = {}
                s["error"] = _str(payload, 31, 2)
                s["output"] = _str(payload, 140, 2, 1)
            elif t == ERROR:
                s["error"] = _str(payload, 24, 3, 2) or _str(payload, 24, 3, 1)
            out.append(s)
    return out


def summary(path: Path) -> dict:
    """会话库里这一行：title / cwd / automated / running。没有这一行（库还没写）时按自动、无标题算。"""
    sid = path.stem
    meta = {"title": "", "cwd": "", "automated": True, "running": False}
    db = path.parent.parent / "conversation_summaries.db"
    if not db.exists():
        return meta
    try:
        with _connect(db) as c:
            r = c.execute("SELECT title, workspace_uris, status, parent_conversation_id, nesting_depth FROM conversation_summaries"
                          " WHERE conversation_id=?", [sid]).fetchone()
    except sqlite3.Error:
        return meta
    if not r:
        return meta
    title, uris, status, parent, depth = r
    try:
        first = (json.loads(uris or "[]") or [""])[0]
    except json.JSONDecodeError:
        first = ""
    return {"title": title or "", "cwd": first.removeprefix("file://"), "automated": not title or bool(parent) or bool(depth),
            "running": status == "CASCADE_RUN_STATUS_RUNNING"}


def files(dirs: Iterable[str], since: float) -> list[Path]:
    out = []
    for d in dirs:
        root = Path(d).expanduser() / "conversations"
        if not root.is_dir():
            continue
        for p in root.glob("*.db"):
            try:
                if p.stat().st_mtime >= since:
                    out.append(p)
            except OSError:
                pass
    return out


def brief(s: dict) -> str:
    a = s["args"]
    for k in ("CommandLine", "Path", "AbsolutePath", "Url", "Query", "SearchPath", "TaskName"):
        if a.get(k):
            return str(a[k])[:200]
    return ""


def plan_of(s: dict) -> list[dict] | None:
    if s["tool"] != "update_steps" or not isinstance(s["args"].get("steps"), list):
        return None
    norm = {"completed": "done", "done": "done", "in_progress": "doing", "doing": "doing"}
    return [{"text": str(x.get("title") or ""), "status": norm.get(str(x.get("status")).lower(), "todo")}
            for x in s["args"]["steps"] if isinstance(x, dict)]

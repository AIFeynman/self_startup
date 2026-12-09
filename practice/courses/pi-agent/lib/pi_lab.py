"""Pi Agent 实践课公共实验台：驱动真实 Pi v1.8.0（JSON / RPC 模式）、源码阅读器、
隔离练习仓库（miniops）与客观基准/测试判分器。
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import ss

PY = sys.executable
USD_TO_CNY = 7.25
DEFAULT_MODEL = "deepseek/deepseek-flash"
ROOT_ENV = Path("/Users/libiao/project/test_feynman/self_startup/.env")
PI_WORK = Path(tempfile.gettempdir()) / "ss-pi-lab"
PI_WORK.mkdir(parents=True, exist_ok=True)


def _load_env() -> dict[str, str]:
    env = os.environ.copy()
    if ROOT_ENV.exists():
        for line in ROOT_ENV.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    # 确保 homebrew node/pi 在 PATH 里
    extra = "/opt/homebrew/bin:/usr/local/bin"
    env["PATH"] = f"{extra}:{env.get('PATH', '')}"
    return env


def pi_bin() -> str:
    env = _load_env()
    found = shutil.which("pi", path=env["PATH"])
    if not found:
        raise RuntimeError(
            "未找到真实 pi 可执行文件，请先执行：npm install -g @earendil-works/pi-coding-agent@1.8.0"
        )
    return found


def is_fake() -> bool:
    return os.environ.get("SS_PI_FAKE") == "1" or os.environ.get("SS_DSH_FAKE") == "1"


def src(rel_path: str, anchor: str = "", lines: int = 35, title: str = "") -> Any:
    """读取当前仓库（earendil-works/pi v1.8.0）的真实源码并用 ss.code 高亮展示。"""
    p = Path(rel_path)
    if not p.exists():
        alt = Path("/Users/libiao/project/test_feynman/self_startup/cache/practice/src/pi-agent") / rel_path
        if alt.exists():
            p = alt
    text = p.read_text(encoding="utf-8")
    all_lines = text.splitlines()
    start = 1
    if anchor:
        for i, ln in enumerate(all_lines, 1):
            if anchor in ln:
                start = i
                break
    chunk = "\n".join(all_lines[start - 1 : start - 1 + lines])
    lang = "typescript" if p.suffix in (".ts", ".tsx") else ("markdown" if p.suffix == ".md" else "python")
    return ss.code(chunk, lang=lang, title=title or f"{rel_path}:{start}", start=start)


# ---------------------------------------------------------------------------
# 练习项目 miniops：适合编码改造、AutoResearch 性能自动优化、运维日志分析与审查
# ---------------------------------------------------------------------------

MINIOPS_PARSER = '''"""miniops.log_parser：解析 Nginx/API 访问日志并统计路由延迟与错误率。"""
from __future__ import annotations


def parse_line(line: str) -> dict | None:
    """解析单行日志：'2026-12-01T10:00:00Z GET /api/orders 200 42ms'"""
    parts = line.strip().split()
    if len(parts) != 5:
        return None
    ts, method, path, status_s, ms_s = parts
    if not ms_s.endswith("ms"):
        return None
    try:
        return {
            "ts": ts,
            "method": method,
            "path": path,
            "status": int(status_s),
            "ms": float(ms_s[:-2]),
        }
    except ValueError:
        return None


def summarize(lines: list[str]) -> dict[str, dict]:
    """按 path 聚合：count、errors(>=500)、p95_ms。
    注意：当前实现故意写得较慢（每条日志反复遍历并排序），留给 AutoResearch 优化。
    """
    paths = []
    parsed = []
    for ln in lines:
        rec = parse_line(ln)
        if rec is not None:
            parsed.append(rec)
            if rec["path"] not in paths:
                paths.append(rec["path"])

    out: dict[str, dict] = {}
    for p in paths:
        latencies = []
        errs = 0
        for rec in parsed:
            if rec["path"] == p:
                latencies.append(rec["ms"])
                if rec["status"] >= 500:
                    errs += 1
        latencies.sort()
        idx = max(0, int(0.95 * (len(latencies) - 1)))
        out[p] = {
            "count": len(latencies),
            "errors": errs,
            "p95_ms": latencies[idx] if latencies else 0.0,
        }
    return out
'''

MINIOPS_BENCH = '''"""客观性能基准：生成固定日志集，测 summarize() 吞吐量（lines/sec）并校验正确性。"""
from __future__ import annotations

import json
import time
from miniops.log_parser import summarize


def make_logs(n: int = 12000) -> list[str]:
    routes = [f"/api/v1/resource_{i}" for i in range(40)]
    lines = []
    for i in range(n):
        r = routes[i % len(routes)]
        status = 500 if (i % 37 == 0) else 200
        ms = 10 + (i * 17) % 190
        lines.append(f"2026-12-01T10:00:00Z GET {r} {status} {ms}ms")
    return lines


def main() -> None:
    logs = make_logs(12000)
    t0 = time.perf_counter()
    res = summarize(logs)
    dt = time.perf_counter() - t0
    assert len(res) == 40, f"expected 40 routes, got {len(res)}"
    assert res["/api/v1/resource_0"]["count"] == 300
    print(json.dumps({
        "lines": len(logs),
        "elapsed_ms": round(dt * 1000, 2),
        "lines_per_sec": round(len(logs) / max(dt, 1e-6), 1),
    }))


if __name__ == "__main__":
    main()
'''

MINIOPS_TESTS = '''import unittest
from miniops.log_parser import parse_line, summarize


class LogParserTest(unittest.TestCase):
    def test_parse_valid(self):
        rec = parse_line("2026-12-01T10:00:00Z GET /api/orders 200 42ms")
        self.assertEqual(rec["path"], "/api/orders")
        self.assertEqual(rec["status"], 200)
        self.assertEqual(rec["ms"], 42.0)

    def test_parse_invalid(self):
        self.assertIsNone(parse_line("corrupted line"))
        self.assertIsNone(parse_line("ts GET /x 200 42s"))

    def test_summarize(self):
        logs = [
            "2026-12-01T10:00:00Z GET /a 200 10ms",
            "2026-12-01T10:00:01Z GET /a 502 90ms",
            "2026-12-01T10:00:02Z POST /b 200 20ms",
            "bad line",
        ]
        res = summarize(logs)
        self.assertEqual(res["/a"]["count"], 2)
        self.assertEqual(res["/a"]["errors"], 1)
        self.assertEqual(res["/b"]["count"], 1)
        self.assertEqual(res["/b"]["errors"], 0)


if __name__ == "__main__":
    unittest.main()
'''

MINIOPS_README = '''# miniops
小型日志分析服务。
- 跑测试：`python -m unittest discover -s tests`
- 跑基准：`python bench.py`
'''


def workspace(name: str, extra_files: dict[str, str] | None = None, fresh: bool = True) -> Path:
    """在隔离目录创建带 git 历史的小型练习项目 miniops。"""
    ws = PI_WORK / "ws" / name
    if fresh and ws.exists():
        shutil.rmtree(ws)
    ws.mkdir(parents=True, exist_ok=True)
    files = {
        "miniops/__init__.py": "",
        "miniops/log_parser.py": MINIOPS_PARSER,
        "bench.py": MINIOPS_BENCH,
        "tests/test_miniops.py": MINIOPS_TESTS,
        "README.md": MINIOPS_README,
    }
    if extra_files:
        files.update(extra_files)
    for rel, content in files.items():
        fp = ws / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
    if not (ws / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=ws, check=True)
        subprocess.run(["git", "config", "user.email", "pi-lab@example.com"], cwd=ws, check=True)
        subprocess.run(["git", "config", "user.name", "Pi Lab"], cwd=ws, check=True)
        subprocess.run(["git", "add", "."], cwd=ws, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init miniops"], cwd=ws, check=True)
    return ws


def grade_miniops(ws: Path) -> dict[str, Any]:
    """客观验收：独立运行 unittest 与 bench.py。"""
    t = subprocess.run([PY, "-m", "unittest", "discover", "-s", "tests"], cwd=ws, capture_output=True, text=True)
    passed = t.returncode == 0
    bench_out = {}
    if passed:
        b = subprocess.run([PY, "bench.py"], cwd=ws, capture_output=True, text=True)
        if b.returncode == 0:
            try:
                bench_out = json.loads(b.stdout.strip().splitlines()[-1])
            except Exception:
                pass
    return {
        "tests_passed": passed,
        "test_stderr": (t.stderr or t.stdout)[-300:].strip(),
        "elapsed_ms": bench_out.get("elapsed_ms"),
        "lines_per_sec": bench_out.get("lines_per_sec"),
    }


def write_extension(ws: Path, filename: str, ts_code: str) -> Path:
    """在工作区写入一个 Pi TypeScript 扩展并返回路径。"""
    ext_dir = ws / ".pi_ext"
    ext_dir.mkdir(parents=True, exist_ok=True)
    p = ext_dir / filename
    p.write_text(ts_code.strip() + "\n", encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Pi 运行结果与统一事件解析
# ---------------------------------------------------------------------------

@dataclass
class PiRun:
    prompt: str
    model: str
    final: str = ""
    events: list[dict[str, Any]] = field(default_factory=list)
    tools: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    cost_yuan: float = 0.0
    duration_ms: int = 0
    stop_reason: str = ""
    session_id: str = ""
    stderr: str = ""
    returncode: int = 0

    def summary(self, title: str = "Pi 运行摘要") -> Any:
        u = self.usage
        return ss.kv(
            {
                "模型": self.model,
                "停止原因": self.stop_reason or "unknown",
                "工具调用次数": len(self.tools),
                "调用的工具": ", ".join(t["name"] for t in self.tools) or "（无）",
                "输入 tokens（未命中/缓存）": f"{u.get('input', 0)} / {u.get('cacheRead', 0)}",
                "输出 tokens": u.get("output", 0),
                "耗时 (ms)": self.duration_ms,
                "预估费用 (元)": f"{self.cost_yuan:.4f}",
            },
            title,
        )

    def show_trace(self, title: str = "Pi 运行轨迹") -> Any:
        steps = []
        for t in self.tools:
            steps.append({
                "kind": "tool",
                "name": t["name"],
                "detail": str(t.get("args", ""))[:140],
                "result": str(t.get("result", ""))[:160],
                "error": bool(t.get("isError")),
            })
        steps.append({"kind": "final", "name": "assistant", "detail": self.final[:240]})
        return ss.trace(steps, title=title)


def _parse_events(events: list[dict[str, Any]], prompt: str, model: str, t0: float) -> PiRun:
    run = PiRun(prompt=prompt, model=model, events=events, duration_ms=int((time.perf_counter() - t0) * 1000))
    totals = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "cost_usd": 0.0}
    pending_tools: dict[str, dict[str, Any]] = {}

    for ev in events:
        etype = ev.get("type")
        if etype == "session":
            run.session_id = ev.get("id", "")
        elif etype == "tool_execution_start":
            tid = ev.get("toolCallId", str(len(run.tools)))
            rec = {"id": tid, "name": ev.get("toolName", "?"), "args": ev.get("args", {}), "result": "", "isError": False}
            pending_tools[tid] = rec
            run.tools.append(rec)
        elif etype == "tool_execution_end":
            tid = ev.get("toolCallId", "")
            rec = pending_tools.get(tid)
            if rec is not None:
                res = ev.get("result", {})
                if isinstance(res, dict):
                    parts = [c.get("text", "") for c in res.get("content", []) if isinstance(c, dict)]
                    rec["result"] = "\n".join(parts)
                else:
                    rec["result"] = str(res)
                rec["isError"] = bool(ev.get("isError"))
        elif etype == "message_end":
            msg = ev.get("message", {})
            if msg.get("role") == "assistant":
                texts = [c.get("text", "") for c in msg.get("content", []) if isinstance(c, dict) and c.get("type") == "text"]
                if texts:
                    run.final = "\n".join(texts).strip()
                run.stop_reason = msg.get("stopReason", run.stop_reason)
                u = msg.get("usage") or {}
                totals["input"] += int(u.get("input", 0) or 0)
                totals["output"] += int(u.get("output", 0) or 0)
                totals["cacheRead"] += int(u.get("cacheRead", 0) or 0)
                totals["cacheWrite"] += int(u.get("cacheWrite", 0) or 0)
                c = u.get("cost") or {}
                totals["cost_usd"] += float(c.get("total", 0.0) or 0.0)
                if msg.get("model"):
                    run.model = f"{msg.get('provider', '')}/{msg.get('model')}".strip("/")

    run.usage = totals
    run.cost_yuan = round(totals["cost_usd"] * USD_TO_CNY, 6)
    try:
        if run.cost_yuan > 0:
            ss._charge(run.cost_yuan)
    except Exception:
        pass
    return run


def _agent_dir() -> Path:
    d = PI_WORK / "agent-dir"
    d.mkdir(parents=True, exist_ok=True)
    return d


def pi_run(
    prompt: str,
    cwd: Path | str | None = None,
    model: str = DEFAULT_MODEL,
    tools: str | None = None,
    no_tools: bool = False,
    extensions: list[Path | str] | None = None,
    skills: list[Path | str] | None = None,
    session_dir: Path | str | None = None,
    session: Path | str | None = None,
    fork: Path | str | None = None,
    system_prompt: str | None = None,
    append_system_prompt: str | None = None,
    thinking: str | None = None,
    timeout: int = 120,
    no_session: bool = True,
) -> PiRun:
    """单次非交互运行真实 Pi（--mode json -p），返回结构化 PiRun。"""
    t0 = time.perf_counter()
    if is_fake():
        return PiRun(
            prompt=prompt,
            model=model,
            final=f"[FAKE_PI] handled: {prompt[:60]}",
            tools=[{"id": "t1", "name": "read", "args": {"path": "README.md"}, "result": "ok", "isError": False}],
            usage={"input": 1200, "output": 80, "cacheRead": 900, "cacheWrite": 0, "cost_usd": 0.0005},
            cost_yuan=0.0036,
            duration_ms=45,
            stop_reason="stop",
            session_id="fake-session",
        )

    cmd = [
        pi_bin(),
        "--mode", "json",
        "--model", model,
        "--agent-dir", str(_agent_dir()),
        "--no-extensions",
        "--no-skills",
        "--no-context-files",
        "--no-mcp",
        "--offline",
    ]
    if no_session and not session and not session_dir and not fork:
        cmd.append("--no-session")
    if session_dir:
        cmd += ["--session-dir", str(session_dir)]
    if session:
        cmd += ["--session", str(session)]
    if fork:
        cmd += ["--fork", str(fork)]
    if no_tools:
        cmd.append("--no-tools")
    elif tools:
        cmd += ["--tools", tools]
    if system_prompt:
        cmd += ["--system-prompt", system_prompt]
    if append_system_prompt:
        cmd += ["--append-system-prompt", append_system_prompt]
    if thinking:
        cmd += ["--thinking", thinking]
    for ext in (extensions or []):
        cmd += ["-e", str(ext)]
    for sk in (skills or []):
        cmd += ["--skill", str(sk)]
    cmd += ["-p", prompt]

    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=_load_env(),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    events = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    run = _parse_events(events, prompt=prompt, model=model, t0=t0)
    run.stderr = proc.stderr
    run.returncode = proc.returncode
    return run


# ---------------------------------------------------------------------------
# 长驻真实 Pi RPC 客户端（pi --mode rpc）
# ---------------------------------------------------------------------------

class PiRpc:
    """驱动真实 `pi --mode rpc` 子进程的 Python 客户端（严格按 LF 切分 JSONL）。"""

    def __init__(
        self,
        cwd: Path | str | None = None,
        model: str = DEFAULT_MODEL,
        extensions: list[Path | str] | None = None,
        session_dir: Path | str | None = None,
        no_session: bool = False,
        tools: str | None = None,
        thinking: str | None = None,
    ) -> None:
        self.cwd = str(cwd) if cwd else None
        self.model = model
        self._seq = 0
        self._events: queue.Queue[dict[str, Any]] = queue.Queue()
        self._responses: dict[str, dict[str, Any]] = {}
        self._cond = threading.Condition()
        self._closed = False
        self._fake = is_fake()
        self._fake_session_file: Path | None = None

        if self._fake:
            self.proc = None
            if session_dir:
                Path(session_dir).mkdir(parents=True, exist_ok=True)
                sf = Path(session_dir) / "fake-session.jsonl"
                sf.write_text(
                    '{"type":"session","version":3,"id":"fake-s1","cwd":"."}\n'
                    '{"type":"message","id":"e1","parentId":null,"message":{"role":"user","content":"fake"}}\n'
                    '{"type":"message","id":"e2","parentId":"e1","message":{"role":"assistant","content":"ok"}}\n',
                    encoding="utf-8",
                )
                self._fake_session_file = sf
            return

        cmd = [
            pi_bin(),
            "--mode", "rpc",
            "--model", model,
            "--agent-dir", str(_agent_dir()),
            "--no-extensions",
            "--no-skills",
            "--no-context-files",
            "--no-mcp",
            "--offline",
        ]
        if no_session and not session_dir:
            cmd.append("--no-session")
        if session_dir:
            Path(session_dir).mkdir(parents=True, exist_ok=True)
            cmd += ["--session-dir", str(session_dir)]
        if tools:
            cmd += ["--tools", tools]
        if thinking:
            cmd += ["--thinking", thinking]
        for ext in (extensions or []):
            cmd += ["-e", str(ext)]

        self.proc = subprocess.Popen(
            cmd,
            cwd=self.cwd,
            env=_load_env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _read_loop(self) -> None:
        assert self.proc and self.proc.stdout
        while True:
            raw = self.proc.stdout.readline()
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("type") == "response" and rec.get("id"):
                with self._cond:
                    self._responses[rec["id"]] = rec
                    self._cond.notify_all()
            else:
                self._events.put(rec)
        self._events.put({"type": "_eof"})

    def cmd(self, cmd_type: str, timeout: float = 30.0, **kwargs: Any) -> dict[str, Any]:
        if self._fake:
            if cmd_type == "get_state":
                return {"type": "response", "command": cmd_type, "success": True, "data": {"model": {"id": self.model.split("/")[-1]}}}
            if cmd_type == "get_session_stats":
                return {
                    "type": "response", "command": cmd_type, "success": True,
                    "data": {
                        "sessionFile": str(self._fake_session_file) if self._fake_session_file else "",
                        "sessionId": "fake-s1",
                        "tokens": {"input": 1200, "output": 80, "cacheRead": 900, "total": 2180},
                    },
                }
            if cmd_type == "get_entries":
                return {"type": "response", "command": cmd_type, "success": True, "data": [{"id": "e1", "parentId": None}, {"id": "e2", "parentId": "e1"}]}
            return {"type": "response", "command": cmd_type, "success": True, "data": {"fake": True, **kwargs}}
        assert self.proc and self.proc.stdin
        self._seq += 1
        req_id = f"req-{self._seq}"
        payload = {"id": req_id, "type": cmd_type, **kwargs}
        self.proc.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

        deadline = time.time() + timeout
        with self._cond:
            while req_id not in self._responses:
                rem = deadline - time.time()
                if rem <= 0:
                    raise TimeoutError(f"RPC command {cmd_type} timed out")
                self._cond.wait(timeout=rem)
            return self._responses.pop(req_id)

    def prompt_and_wait(
        self,
        message: str,
        on_event: Callable[[dict[str, Any], "PiRpc"], None] | None = None,
        timeout: float = 120.0,
    ) -> PiRun:
        t0 = time.perf_counter()
        if self._fake:
            return pi_run(message, model=self.model)

        # 清空残留事件
        while not self._events.empty():
            try:
                self._events.get_nowait()
            except queue.Empty:
                break

        resp = self.cmd("prompt", message=message)
        if not resp.get("success"):
            raise RuntimeError(f"RPC prompt failed: {resp}")
        if (resp.get("data") or {}).get("disposition") == "handled":
            return _parse_events([], prompt=message, model=self.model, t0=t0)

        collected: list[dict[str, Any]] = []
        deadline = time.time() + timeout
        while True:
            rem = max(0.05, deadline - time.time())
            try:
                ev = self._events.get(timeout=rem)
            except queue.Empty:
                raise TimeoutError(f"Pi RPC run timed out after {timeout}s")
            if ev.get("type") == "_eof":
                break
            collected.append(ev)
            if on_event:
                on_event(ev, self)
            if ev.get("type") == "agent_settled":
                break
        return _parse_events(collected, prompt=message, model=self.model, t0=t0)

    def steer(self, message: str) -> dict[str, Any]:
        return self.cmd("steer", message=message)

    def follow_up(self, message: str) -> dict[str, Any]:
        return self.cmd("follow_up", message=message)

    def set_model(self, provider: str, model_id: str) -> dict[str, Any]:
        self.model = f"{provider}/{model_id}"
        return self.cmd("set_model", provider=provider, modelId=model_id)

    def get_state(self) -> dict[str, Any]:
        return self.cmd("get_state").get("data") or {}

    def get_tree(self) -> Any:
        return self.cmd("get_tree").get("data")

    def get_entries(self) -> list[dict[str, Any]]:
        data = self.cmd("get_entries").get("data")
        if isinstance(data, list):
            return data
        return (data or {}).get("entries", [])

    def get_session_stats(self) -> dict[str, Any]:
        return self.cmd("get_session_stats").get("data") or {}

    def fork(self, entry_id: str) -> dict[str, Any]:
        return self.cmd("fork", entryId=entry_id)

    def compact(self, custom_instructions: str = "") -> dict[str, Any]:
        kw = {"customInstructions": custom_instructions} if custom_instructions else {}
        return self.cmd("compact", timeout=90.0, **kw)

    def close(self) -> None:
        if self._closed or self._fake or not self.proc:
            return
        self._closed = True
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()

    def __enter__(self) -> "PiRpc":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

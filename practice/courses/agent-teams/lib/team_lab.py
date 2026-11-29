"""agent-teams 课程公共实验台：DeepSeek 客户端与按 Agent 记账、轨迹展示、源码查看、练习项目与判分器。"""
from __future__ import annotations

import site
import sys

# 外部约束：本机 PYTHONPATH 里有个同名的 agents 包，会遮住 openai-agents，所以把 site-packages 提到最前
for _p in reversed(site.getsitepackages()):
    if _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)
if "agents" in sys.modules and not hasattr(sys.modules["agents"], "Runner"):
    del sys.modules["agents"]

import asyncio
import inspect
import json
import operator
import os
import re
import subprocess
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Any, TypedDict

import ss

MODEL = "deepseek-v4-flash"
BASE_URL = "https://api.deepseek.com"
NO_THINK = {"thinking": {"type": "disabled"}}
_LOCK = threading.Lock()


# ---------- 记账：每次模型调用按真实 usage 记一行，带上是哪个 Agent ----------

class Book:
    def __init__(self):
        self.rows: list[dict] = []

    def add(self, sdk: str, agent: str, inp: int, cached: int, out: int, secs: float) -> dict:
        hit, miss, o = ss.PRICE[MODEL]
        yuan = (cached * hit + max(inp - cached, 0) * miss + out * o) / 1e6 * ss.USD_CNY
        row = {"sdk": sdk, "agent": agent or "?", "in": inp, "cached": cached, "out": out, "yuan": yuan, "secs": secs, "t": time.time()}
        with _LOCK:
            self.rows.append(row)
            cell, total = ss._charge(yuan)
        if cell > ss.CELL_CAP or total > ss.COURSE_CAP:
            raise ss.OverBudget(f"本格已花 {cell:.2f} 元 / 全课 {total:.2f} 元，超过上限")
        return row

    def mark(self) -> int:
        return len(self.rows)

    def since(self, mark: int = 0) -> list[dict]:
        return self.rows[mark:]

    def by_agent(self, mark: int = 0) -> dict:
        agg = defaultdict(lambda: {"calls": 0, "in": 0, "cached": 0, "out": 0, "yuan": 0.0, "secs": 0.0})
        for r in self.since(mark):
            a = agg[r["agent"]]
            a["calls"] += 1
            for k in ("in", "cached", "out", "yuan", "secs"):
                a[k] += r[k]
        return dict(agg)

    def total(self, mark: int = 0) -> dict:
        rs = self.since(mark)
        return {"calls": len(rs), "in": sum(r["in"] for r in rs), "cached": sum(r["cached"] for r in rs),
                "out": sum(r["out"] for r in rs), "yuan": sum(r["yuan"] for r in rs)}

    def table(self, mark: int = 0, title: str = "每个 Agent 花了多少"):
        rows = [[k, v["calls"], v["in"], v["cached"], v["out"], f"{v['yuan']:.4f}", f"{v['secs']:.1f}"]
                for k, v in sorted(self.by_agent(mark).items(), key=lambda kv: -kv[1]["yuan"])]
        t = self.total(mark)
        rows.append(["合计", t["calls"], t["in"], t["cached"], t["out"], f"{t['yuan']:.4f}", ""])
        return ss.table(rows, ["Agent", "调用次数", "输入 token", "其中缓存命中", "输出 token", "花费(元)", "模型耗时(s)"], title)


BOOK = Book()


def _guard():
    d = ss.ledger()
    if d.get("total", 0) > ss.COURSE_CAP:
        raise ss.OverBudget(f"全课已花 {d['total']:.2f} 元，超过 {ss.COURSE_CAP} 元上限")


def _key() -> str:
    return os.environ["DEEPSEEK_API_KEY"]


def _lc_handler():
    from langchain_core.callbacks import BaseCallbackHandler

    class LedgerHandler(BaseCallbackHandler):
        raise_error = True

        def __init__(self):
            self.start: dict = {}

        def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, tags=None, **kw):
            _guard()
            md = metadata or {}
            self.start[run_id] = (md.get("agent") or md.get("lc_agent_name") or md.get("langgraph_node") or "?", time.time())

        def on_llm_end(self, response, *, run_id, **kw):
            name, t0 = self.start.pop(run_id, ("?", time.time()))
            msg = getattr(response.generations[0][0], "message", None)
            u = (getattr(msg, "usage_metadata", None) or {})
            BOOK.add("langchain", name, u.get("input_tokens", 0), (u.get("input_token_details") or {}).get("cache_read", 0),
                     u.get("output_tokens", 0), time.time() - t0)

    return LedgerHandler()


_HANDLER = None


def chat(agent: str = "", temperature: float = 0.0, max_tokens: int = 2048, **kw):
    """LangChain 的 ChatOpenAI 指向 DeepSeek；agent 名写进 metadata，记账时按它分组。"""
    global _HANDLER
    from langchain_openai import ChatOpenAI
    _HANDLER = _HANDLER or _lc_handler()
    # 外部约束：langchain-openai 只发 max_completion_tokens，DeepSeek 只认 max_tokens
    return ChatOpenAI(model=MODEL, base_url=BASE_URL, api_key=_key(), temperature=temperature,
                      extra_body={**NO_THINK, "max_tokens": max_tokens}, callbacks=[_HANDLER], metadata={"agent": agent} if agent else None,
                      stream_usage=True, max_retries=3, timeout=120, **kw)


def ask(prompt: str, system: str = "", agent: str = "", temperature: float = 0.0, max_tokens: int = 2048) -> str:
    from langchain_core.messages import HumanMessage, SystemMessage
    msgs = ([SystemMessage(system)] if system else []) + [HumanMessage(prompt)]
    return chat(agent, temperature, max_tokens).invoke(msgs).content


def json_call(agent: str, msgs: list, max_tokens: int = 800, fallback: dict | None = None, temperature: float = 0.0) -> Any:
    """JSON 模式调用；JSON 模式偶尔会输出到长度上限（finish_reason=length），重试一次，仍失败就返回 fallback（没有 fallback 则抛错）。"""
    from openai import LengthFinishReasonError
    for i in range(2):
        try:
            txt = chat(agent, temperature, max_tokens, model_kwargs={"response_format": {"type": "json_object"}}).invoke(msgs).content
            return parse_json(txt) if fallback is None else safe_json(txt, fallback)
        except (LengthFinishReasonError, ValueError):
            if i == 1 and fallback is None:
                raise
    return {**fallback, "unparsed": "输出到达长度上限"}


def ask_json(prompt: str, system: str = "", agent: str = "", temperature: float = 0.0, max_tokens: int = 2048) -> Any:
    sys_ = (system + "\n" if system else "") + "只输出一个 JSON，不要任何其他文字。"
    return json_call(agent, [("system", sys_), ("human", prompt)], max_tokens, temperature=temperature)


def safe_json(txt: str, fallback: dict) -> dict:
    try:
        return parse_json(txt)
    except ValueError:
        return {**fallback, "unparsed": short(txt, 200)}


def parse_json(txt: str) -> Any:
    m = re.search(r"```(?:json)?\s*(.*?)```", txt, re.S)
    txt = m.group(1) if m else txt
    i = min([x for x in (txt.find("{"), txt.find("[")) if x >= 0], default=0)
    return json.loads(txt[i:])


# ---------- OpenAI Agents SDK 指向 DeepSeek ----------

def sdk_model():
    from agents import OpenAIChatCompletionsModel
    from openai import AsyncOpenAI
    return OpenAIChatCompletionsModel(model=MODEL, openai_client=AsyncOpenAI(base_url=BASE_URL, api_key=_key(), max_retries=3))


def sdk_settings(**kw):
    from agents import ModelSettings
    return ModelSettings(extra_body=NO_THINK, temperature=kw.pop("temperature", 0.0), **kw)


def sdk_offline_tracing(processors=()):
    """Agents SDK 默认把 trace 发到 OpenAI；这里换成只在本地收集。"""
    from agents import set_trace_processors
    set_trace_processors(list(processors))


def sdk_hooks(log: list | None = None):
    from agents import RunHooks

    class LedgerHooks(RunHooks):
        def __init__(self):
            self.t0: dict = {}
            self.log = log if log is not None else []

        async def on_llm_start(self, context, agent, system_prompt, input_items):
            _guard()
            self.t0[agent.name] = time.time()

        async def on_llm_end(self, context, agent, response):
            u = response.usage
            BOOK.add("openai-agents", agent.name, u.input_tokens, getattr(u.input_tokens_details, "cached_tokens", 0) or 0,
                     u.output_tokens, time.time() - self.t0.pop(agent.name, time.time()))

        async def on_handoff(self, context, from_agent, to_agent):
            self.log.append({"role": "thought", "name": "handoff", "text": f"{from_agent.name} → {to_agent.name}"})

        async def on_tool_end(self, context, agent, tool, result):
            self.log.append({"role": "tool", "name": f"{agent.name}·{tool.name}", "text": short(str(result), 300)})

    return LedgerHooks()


def run_async(coro):
    """在已有事件循环的内核里同步跑一个协程（放到新线程的新循环里）。"""
    box = {}

    def go():
        try:
            box["v"] = asyncio.run(coro)
        except BaseException as e:  # noqa: BLE001
            box["e"] = e
    t = threading.Thread(target=go)
    t.start()
    t.join()
    if "e" in box:
        raise box["e"]
    return box.get("v")


# ---------- 展示 ----------

def short(s: str, n: int = 500) -> str:
    s = str(s)
    return s if len(s) <= n else s[:n] + f"…（共 {len(s)} 字）"


def steps_of(messages, skip_system: bool = True) -> list[dict]:
    out = []
    for m in messages:
        t = m.type
        if t == "system" and skip_system:
            continue
        who = getattr(m, "name", None) or ""
        if t == "human":
            out.append({"role": "user", "name": who, "text": short(m.content, 600)})
        elif t == "ai":
            if m.content:
                out.append({"role": "assistant", "name": who, "text": short(m.content, 800)})
            for tc in getattr(m, "tool_calls", []) or []:
                out.append({"role": "thought", "name": f"{who}→{tc['name']}" if who else tc["name"], "text": short(json.dumps(tc["args"], ensure_ascii=False), 300)})
        elif t == "tool":
            out.append({"role": "tool", "name": m.name or "tool", "text": short(m.content, 400)})
    return out


def show_trace(messages, title: str = "Agent 运行轨迹"):
    return ss.trace(steps_of(messages), title)


def src(obj, title: str = "", max_lines: int = 45, mark=(), grep: str = ""):
    lines, start = inspect.getsourcelines(obj)
    if grep:
        i = next((k for k, l in enumerate(lines) if grep in l), 0)
        lines, start = lines[max(0, i - 3):], start + max(0, i - 3)
    body = "".join(lines[:max_lines])
    if len(lines) > max_lines:
        body += f"\n# …（共 {len(lines)} 行，节选 {max_lines} 行）\n"
    f = inspect.getsourcefile(obj) or ""
    f = f.split("site-packages/")[-1]
    return ss.code(body, "python", title or f"{f} · {getattr(obj, '__qualname__', obj)}", start, mark)


def versions() -> dict:
    from importlib.metadata import version
    pk = ["langgraph", "langchain", "langchain-openai", "langgraph-swarm", "langgraph-checkpoint-sqlite", "openai-agents", "openai", "mcp", "a2a-sdk"]
    return {p: version(p) for p in pk}


# ---------- 练习项目 minishop：带 bug 的小商城，pytest 当验收门 ----------

MINISHOP = {
    "minishop/__init__.py": "",
    "minishop/pricing.py": '''def apply_discount(price: float, pct: float) -> float:
    """按百分比打折，pct 在 0~100 之间，否则 ValueError。返回保留两位小数。"""
    return round(price * pct / 100, 2)


def add_tax(price: float, rate: float = 0.13) -> float:
    return round(price * (1 + rate), 2)
''',
    "minishop/cart.py": '''class Cart:
    def __init__(self):
        self.items = {}

    def add(self, sku: str, qty: int, unit_price: float):
        """同一个 sku 多次加入时数量累加；qty 必须为正整数。"""
        self.items[sku] = {"qty": qty, "unit_price": unit_price}

    def total(self) -> float:
        return round(sum(v["qty"] * v["unit_price"] for v in self.items.values()), 2)
''',
    "minishop/inventory.py": '''def reserve(stock: dict, sku: str, qty: int) -> dict:
    """从库存里预留 qty 件，返回新库存（不修改入参）；库存不足抛 ValueError("insufficient stock")。"""
    new = dict(stock)
    new[sku] = new.get(sku, 0) - qty
    return new
''',
    "minishop/report.py": '''from minishop.cart import Cart


def format_receipt(cart: Cart) -> str:
    """每行 "<sku> x<qty> = <小计两位小数>"，按 sku 字母序；最后一行 "TOTAL <合计两位小数>"。"""
    raise NotImplementedError
''',
    "tests/test_pricing.py": '''import pytest
from minishop.pricing import apply_discount, add_tax


def test_discount_basic():
    assert apply_discount(200, 25) == 150.0


def test_discount_zero():
    assert apply_discount(99.9, 0) == 99.9


def test_discount_range():
    with pytest.raises(ValueError):
        apply_discount(100, 120)


def test_tax():
    assert add_tax(100) == 113.0
''',
    "tests/test_cart.py": '''import pytest
from minishop.cart import Cart


def test_total():
    c = Cart()
    c.add("apple", 2, 3.5)
    c.add("pear", 1, 4)
    assert c.total() == 11.0


def test_add_accumulates():
    c = Cart()
    c.add("apple", 2, 3.5)
    c.add("apple", 3, 3.5)
    assert c.items["apple"]["qty"] == 5


def test_bad_qty():
    with pytest.raises(ValueError):
        Cart().add("apple", 0, 1.0)
''',
    "tests/test_inventory.py": '''import pytest
from minishop.inventory import reserve


def test_reserve_ok():
    s = {"apple": 5}
    assert reserve(s, "apple", 2) == {"apple": 3}
    assert s == {"apple": 5}


def test_reserve_insufficient():
    with pytest.raises(ValueError, match="insufficient"):
        reserve({"apple": 1}, "apple", 2)
''',
    "tests/test_report.py": '''from minishop.cart import Cart
from minishop.report import format_receipt


def test_receipt():
    c = Cart()
    c.add("pear", 1, 4)
    c.add("apple", 2, 3.5)
    assert format_receipt(c) == "apple x2 = 7.00\\npear x1 = 4.00\\nTOTAL 11.00"
''',
    "README.md": "# minishop\n小商城核心逻辑：pricing（折扣与税）、cart（购物车）、inventory（库存预留）、report（小票）。\n运行测试：python -m pytest -q\n",
}

ROOT_CAUSES = {
    "折扣公式": ["1 - pct", "1-pct", "(100 - pct)", "100-pct", "100 - pct", "折扣公式", "乘以折扣率", "pct / 100)", "减去"],
    "折扣范围校验": ["valueerror", "0~100", "0-100", "范围", "120"],
    "购物车累加": ["累加", "覆盖", "accumul", "overwrite"],
    "数量校验": ["qty", "正整数", "<= 0", "<=0", "数量"],
    "库存不足": ["insufficient", "不足", "负数", "negative"],
    "小票未实现": ["notimplemented", "未实现", "format_receipt"],
}


def make_shop(name: str = "minishop"):
    return ss.workspace(name, MINISHOP)


def pytest_run(root, args: str = "-q") -> dict:
    t0 = time.time()
    p = subprocess.run([sys.executable, "-m", "pytest", *args.split(), "-p", "no:cacheprovider", "--color=no"], cwd=str(root),
                       capture_output=True, text=True, timeout=120)
    out = p.stdout + p.stderr
    m = re.search(r"(\d+) passed", out)
    f = re.search(r"(\d+) failed", out)
    e = re.search(r"(\d+) error", out)
    return {"ok": p.returncode == 0, "passed": int(m.group(1)) if m else 0, "failed": (int(f.group(1)) if f else 0) + (int(e.group(1)) if e else 0),
            "secs": time.time() - t0, "tail": out[-1500:]}


DIAG_TASK = "这是 minishop 项目。先跑测试，再读相关源码，找出所有测试失败的根因（一个根因一条），每条给出修复建议。不要修改代码。最后用中文列表输出。"


def single_baseline(root) -> dict:
    """第 1 课的单 Agent 诊断，作为后面多 Agent 方案的对照。"""
    from langchain.agents import create_agent
    m, t0 = BOOK.mark(), time.time()
    a = create_agent(chat("单 Agent"), shop_tools(root), system_prompt="你是资深 Python 工程师。", name="single")
    out = a.invoke({"messages": [("user", DIAG_TASK)]}, {"recursion_limit": 30})
    text = out["messages"][-1].content
    return {"secs": time.time() - t0, **total_of(m), "grade": grade_diagnosis(text), "text": text, "messages": out["messages"]}


def total_of(mark: int) -> dict:
    return BOOK.total(mark)


def grade_diagnosis(text: str) -> dict:
    low = text.lower()
    return {k: any(w.lower() in low for w in ws) for k, ws in ROOT_CAUSES.items()}


def shop_tools(root, writable: bool = False, allow: list[str] | None = None):
    """给 Agent 的文件与测试工具；writable=False 时只读。写入禁止碰 tests/（防止改测试刷分）；allow 限定可写文件（工单授权范围）。"""
    from langchain_core.tools import tool
    root = Path(root)

    def safe(path: str) -> Path:
        p = (root / path).resolve()
        if root.resolve() not in p.parents and p != root.resolve():
            raise ValueError("路径越界")
        return p

    @tool
    def list_files() -> str:
        """列出项目里的所有文件（相对路径）。"""
        return "\n".join(str(f.relative_to(root)) for f in sorted(root.rglob("*")) if f.is_file() and ".git" not in f.parts and "__pycache__" not in f.parts)

    @tool
    def read_file(path: str) -> str:
        """读取一个文件的全文。path 是相对项目根目录的路径。"""
        return safe(path).read_text()

    @tool
    def run_tests(target: str = "") -> str:
        """运行 pytest（可指定 tests/xxx.py），返回通过/失败摘要和报错尾部。"""
        r = pytest_run(root, f"-q {target}".strip())
        return f"passed={r['passed']} failed={r['failed']}\n{r['tail'][-1200:]}"

    @tool
    def write_file(path: str, content: str) -> str:
        """用 content 覆盖写入一个源码文件（不能写 tests/ 目录）。"""
        rel = path.replace("\\", "/").lstrip("./")
        if rel.startswith("tests"):
            return "拒绝：不允许修改测试文件"
        if allow is not None and rel not in allow:
            return f"拒绝：这张工单只授权修改 {allow}"
        p = safe(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return f"已写入 {path}（{len(content)} 字）"

    return [list_files, read_file, run_tests] + ([write_file] if writable else [])


def git_diff(root) -> str:
    return subprocess.run(["git", "diff", "--stat"], cwd=str(root), capture_output=True, text=True).stdout + \
        subprocess.run(["git", "diff"], cwd=str(root), capture_output=True, text=True).stdout


def git_commit_all(root, msg: str) -> str:
    subprocess.run(["git", "add", "-A"], cwd=str(root), capture_output=True)
    r = subprocess.run(["git", "-c", "user.name=team", "-c", "user.email=team@local", "commit", "-qm", msg], cwd=str(root), capture_output=True, text=True)
    return subprocess.run(["git", "log", "--oneline", "-3"], cwd=str(root), capture_output=True, text=True).stdout or r.stderr


# ---------- 第 3 课：客服工单（分类 + 跨工单查重） ----------

TICKETS = [
    ("T01", "扣了两次月费，账单上同一天有两笔 39 元", "billing"),
    ("T02", "App 打开就闪退，iOS 18.2，昨天更新后开始的", "tech"),
    ("T03", "想把绑定的手机号换成新号码，旧号已经停机", "account"),
    ("T04", "快递显示已签收但我没收到包裹，单号 SF1029", "shipping"),
    ("T05", "发票抬头开错了，需要重开增值税专票", "billing"),
    ("T06", "登录一直提示验证码错误，换了几次都不行", "account"),
    ("T07", "订单 8812 三天了还没发货", "shipping"),
    ("T08", "导出报表的时候页面卡死，Chrome 最新版", "tech"),
    ("T09", "这个月被重复扣费了，同一天两笔 39 块", "billing"),
    ("T10", "包裹 SF1029 说签收了，可是家里没人收到", "shipping"),
    ("T11", "忘记密码，找回邮件一直收不到", "account"),
    ("T12", "上传头像失败，提示 413 错误", "tech"),
    ("T13", "退款申请提交一周了还没到账", "billing"),
    ("T14", "更新到新版本后应用启动即崩溃，苹果手机", "tech"),
    ("T15", "收货地址填错了，订单还没发能改吗", "shipping"),
    ("T16", "账号被异地登录，怀疑被盗，需要冻结", "account"),
    ("T17", "优惠券结算时没有生效，多付了 20 元", "billing"),
    ("T18", "API 调用返回 500，文档里的示例也不行", "tech"),
    ("T19", "订单 8812 一直显示待发货，已经第三天", "shipping"),
    ("T20", "两步验证的手机丢了，登不上账号", "account"),
    ("T21", "年费会员自动续费了，我没同意，要求退款", "billing"),
    ("T22", "夜间模式下表格文字看不清", "tech"),
    ("T23", "国际件清关卡了五天", "shipping"),
    ("T24", "收不到找回密码的邮件，已经查过垃圾箱", "account"),
]
DUP_PAIRS = {frozenset(p) for p in [("T01", "T09"), ("T02", "T14"), ("T04", "T10"), ("T07", "T19"), ("T11", "T24")]}


def shard(items: list, k: int) -> list[list]:
    return [items[i::k] for i in range(k)]


def score_tickets(labels: dict, dups: list) -> dict:
    gold = {t: c for t, _, c in TICKETS}
    acc = sum(labels.get(t) == c for t, c in gold.items()) / len(gold)
    found = {frozenset(p) for p in dups if len(set(p)) == 2}
    tp = len(found & DUP_PAIRS)
    rec = tp / len(DUP_PAIRS)
    prec = tp / len(found) if found else 0.0
    return {"acc": acc, "dup_recall": rec, "dup_precision": prec}


# ---------- 第 5 / 7 课：带隐藏测试的小函数任务 ----------

SPECS = {
    'is_ascii_identifier': {'spec': 'def is_ascii_identifier(s: str) -> bool：判断 s 是否是只由 ASCII 字符组成的标识符：以英文字母或下划线开头，后面是英文字母、数字或下划线；不能包含任何其他字符（包括空白和换行）。', 'tests': ["is_ascii_identifier('_a1')", "is_ascii_identifier('Name')", "not is_ascii_identifier('1a')", "not is_ascii_identifier('')", "not is_ascii_identifier('abc\\n')", "not is_ascii_identifier('é')", "not is_ascii_identifier('a-b')", "not is_ascii_identifier('ａ')", "not is_ascii_identifier('a١')"]},
    'parse_int_strict': {'spec': "def parse_int_strict(s: str) -> int：严格解析十进制整数：可选一个前导 '+' 或 '-'，后面是一个或多个 ASCII 数字 0-9；不允许空白、下划线、其他字符或其他书写系统的数字，否则抛 ValueError。", 'tests': ["parse_int_strict('42') == 42", "parse_int_strict('-7') == -7", "parse_int_strict('+0') == 0", "_raises(lambda: parse_int_strict(' 42'), ValueError)", "_raises(lambda: parse_int_strict('1_000'), ValueError)", "_raises(lambda: parse_int_strict('١٢'), ValueError)", "_raises(lambda: parse_int_strict('²'), ValueError)", "_raises(lambda: parse_int_strict('42\\n'), ValueError)", "_raises(lambda: parse_int_strict(''), ValueError)", "_raises(lambda: parse_int_strict('-'), ValueError)"]},
    'round_money': {'spec': 'def round_money(x: float) -> float：按「四舍五入」（远离零方向）保留两位小数，按十进制字面值理解输入，例如 2.675 -> 2.68，-1.005 -> -1.01。', 'tests': ['round_money(2.675) == 2.68', 'round_money(1.005) == 1.01', 'round_money(-1.005) == -1.01', 'round_money(0.125) == 0.13', 'round_money(2.5) == 2.5', 'round_money(1.234) == 1.23', 'round_money(0) == 0.0']},
    'normalize_path': {'spec': "def normalize_path(p: str) -> str：规范化 POSIX 路径（不访问文件系统）：合并多个 '/'，去掉 '.'，处理 '..'；绝对路径的 '..' 不能越过根；相对路径里无法消去的 '..' 要保留；结果为空的相对路径返回 '.'；末尾 '/' 去掉（根除外）。", 'tests': ["normalize_path('/a/./b/../../c/') == '/c'", "normalize_path('/../') == '/'", "normalize_path('//a//b') == '/a/b'", "normalize_path('a/../..') == '..'", "normalize_path('a/./b/') == 'a/b'", "normalize_path('') == '.'", "normalize_path('../x/../../y') == '../../y'", "normalize_path('a/..') == '.'", "normalize_path('/') == '/'"]},
    'utf8_chunks': {'spec': 'def utf8_chunks(s: str, n: int) -> list[str]：把字符串切成若干段，每段按 UTF-8 编码不超过 n 字节且不能切断字符，尽量让每段装满；某个字符本身超过 n 字节时抛 ValueError；空串返回 []。', 'tests': ["utf8_chunks('abcdef', 4) == ['abcd', 'ef']", "utf8_chunks('中文ab', 4) == ['中', '文a', 'b']", "utf8_chunks('', 3) == []", "utf8_chunks('a😀b', 5) == ['a😀', 'b']", "_raises(lambda: utf8_chunks('😀', 3), ValueError)", "utf8_chunks('ééé', 3) == ['é', 'é', 'é']", "utf8_chunks('ab', 10) == ['ab']"]},
    "int_to_chinese": {"spec": "def int_to_chinese(n: int) -> str：把 0~99999999 的整数写成中文小写数字，如 105 -> '一百零五'，10 -> '十'；超出范围抛 ValueError。",
                       "tests": ["int_to_chinese(0) == '零'", "int_to_chinese(10) == '十'", "int_to_chinese(15) == '十五'", "int_to_chinese(105) == '一百零五'", "int_to_chinese(110) == '一百一十'", "int_to_chinese(1010) == '一千零一十'", "int_to_chinese(10001) == '一万零一'", "int_to_chinese(100000) == '十万'", "int_to_chinese(20010) == '二万零一十'", "int_to_chinese(1000001) == '一百万零一'", "int_to_chinese(10100000) == '一千零一十万'", "_raises(lambda: int_to_chinese(100000000), ValueError)"]},
    "camel_to_snake": {"spec": "def camel_to_snake(s: str) -> str：把驼峰命名转成蛇形命名，连续大写视为一个缩写词，如 'HTTPServerError' -> 'http_server_error'。",
                       "tests": ["camel_to_snake('HTTPServerError') == 'http_server_error'", "camel_to_snake('getHTTPResponseCode') == 'get_http_response_code'", "camel_to_snake('simpleTest') == 'simple_test'", "camel_to_snake('already_snake') == 'already_snake'", "camel_to_snake('ABC') == 'abc'", "camel_to_snake('parseXML2JSON') == 'parse_xml2_json'", "camel_to_snake('A') == 'a'"]},
    "is_valid_ipv4": {"spec": "def is_valid_ipv4(s: str) -> bool：判断是否为合法的点分十进制 IPv4 地址：恰好 4 段，每段 0~255 的十进制数字，不允许前导零（'0' 本身可以）、不允许空白和其他字符。",
                      "tests": ["is_valid_ipv4('192.168.1.1')", "is_valid_ipv4('0.0.0.0')", "not is_valid_ipv4('256.1.1.1')", "not is_valid_ipv4('01.2.3.4')", "not is_valid_ipv4('1.2.3')", "not is_valid_ipv4('1.2.3.4\\n')", "not is_valid_ipv4(' 1.2.3.4')", "not is_valid_ipv4('1.2.3.٤')", "not is_valid_ipv4('1..3.4')", "not is_valid_ipv4('+1.2.3.4')"]},
    "csv_split": {"spec": "def csv_split(line: str) -> list[str]：按 RFC 4180 拆分一行 CSV：逗号分隔，字段可用双引号包裹，引号内的逗号不分隔，引号内的两个双引号表示一个双引号；空字段保留为空串。不允许用 csv 模块。",
                  "tests": ["csv_split('a,b,c') == ['a', 'b', 'c']", 'csv_split(\'a,"b,c",d\') == [\'a\', \'b,c\', \'d\']', 'csv_split(\'"say ""hi""",x\') == [\'say "hi"\', \'x\']', "csv_split('a,,b,') == ['a', '', 'b', '']", "csv_split('') == ['']", 'csv_split(\'"",1\') == [\'\', \'1\']', "csv_split(',') == ['', '']"]},
    "slugify": {"spec": "def slugify(s: str) -> str：转小写，非字母数字的连续字符换成单个 '-'，去掉首尾 '-'。例 'Hello, World!' -> 'hello-world'。",
                "tests": ["slugify('Hello, World!') == 'hello-world'", "slugify('  A  b  ') == 'a-b'", "slugify('--x--') == 'x'", "slugify('') == ''"]},
    "parse_price": {"spec": "def parse_price(s: str) -> int：把 '¥1,299.50'、'1299.5元'、' 12 ' 这类价格解析成以「分」为单位的整数（四舍五入）；无法解析抛 ValueError。",
                    "tests": ["parse_price('¥1,299.50') == 129950", "parse_price('1299.5元') == 129950", "parse_price(' 12 ') == 1200", "parse_price('0.015') == 2", "_raises(lambda: parse_price('abc'), ValueError)", "parse_price('1.005元') == 101", "parse_price('12.345') == 1235", "parse_price('¥0.285') == 29", "_raises(lambda: parse_price('1.2.3'), ValueError)"]},
    "roman_to_int": {"spec": "def roman_to_int(s: str) -> int：罗马数字转整数（1~3999），只接受规范写法；非法输入（如 'IIII'、'IC'、'VX'、''、小写）抛 ValueError。",
                     "tests": ["roman_to_int('MCMXCIV') == 1994", "roman_to_int('XLII') == 42", "_raises(lambda: roman_to_int('IIII'), ValueError)", "_raises(lambda: roman_to_int('IC'), ValueError)", "_raises(lambda: roman_to_int('VX'), ValueError)", "_raises(lambda: roman_to_int(''), ValueError)", "_raises(lambda: roman_to_int('xii'), ValueError)", "roman_to_int('MMMCMXCIX') == 3999", "_raises(lambda: roman_to_int('MMMM'), ValueError)", "_raises(lambda: roman_to_int('XM'), ValueError)", "_raises(lambda: roman_to_int('IXI'), ValueError)", "_raises(lambda: roman_to_int('CMC'), ValueError)"]},
    "merge_intervals": {"spec": "def merge_intervals(xs: list[tuple[int,int]]) -> list[tuple[int,int]]：合并重叠或首尾相接的闭区间（首尾相接指前一个的终点等于后一个的起点，如 (1,2) 和 (2,3)；(1,2) 和 (3,4) 不相接、不合并），按起点排序返回；输入里 (a,b) 若 a>b 先交换。",
                        "tests": ["merge_intervals([(1,3),(2,6),(8,10)]) == [(1,6),(8,10)]", "merge_intervals([(5,4),(1,2)]) == [(1,2),(4,5)]", "merge_intervals([(1,2),(2,3)]) == [(1,3)]", "merge_intervals([(1,2),(3,4)]) == [(1,2),(3,4)]", "merge_intervals([]) == []", "merge_intervals([(1,10),(2,3),(4,5)]) == [(1,10)]", "merge_intervals([(6,8),(1,3),(3,6)]) == [(1,8)]", "merge_intervals([(-5,-1),(-2,0)]) == [(-5,0)]"]},
    "semver_cmp": {"spec": "def semver_cmp(a: str, b: str) -> int：按 SemVer 2.0 比较两个版本号，返回 -1/0/1；预发布版本比正式版小（1.0.0-alpha < 1.0.0），预发布标识按点分段比较，纯数字段按数值且小于字母段；忽略 + 后的构建元数据。",
                   "tests": ["semver_cmp('1.0.0', '1.0.1') == -1", "semver_cmp('1.0.0-alpha', '1.0.0') == -1", "semver_cmp('1.0.0-alpha.1', '1.0.0-alpha.beta') == -1", "semver_cmp('1.0.0-alpha.2', '1.0.0-alpha.10') == -1", "semver_cmp('1.0.0+build.5', '1.0.0') == 0", "semver_cmp('2.0.0', '1.99.99') == 1", "semver_cmp('1.0.0-beta.11', '1.0.0-rc.1') == -1", "semver_cmp('1.0.0-alpha', '1.0.0-alpha.1') == -1", "semver_cmp('1.0.0-beta', '1.0.0-alpha.beta') == 1", "semver_cmp('1.10.0', '1.9.0') == 1", "semver_cmp('1.0.0-alpha+001', '1.0.0-alpha+999') == 0"]},
    "business_days": {"spec": "def business_days(start: str, end: str, holidays: list[str] = ()) -> int：统计 [start, end] 闭区间内的工作日天数（周一到周五且不在 holidays 里），日期格式 'YYYY-MM-DD'；start > end 时返回 0。",
                      "tests": ["business_days('2026-11-23', '2026-11-29') == 5", "business_days('2026-11-28', '2026-11-29') == 0", "business_days('2026-11-23', '2026-11-23') == 1", "business_days('2026-11-23', '2026-11-27', ['2026-11-25']) == 4", "business_days('2026-11-30', '2026-11-23') == 0", "business_days('2026-11-23', '2026-11-29', ['2026-11-28']) == 5", "business_days('2026-12-28', '2027-01-08', ['2027-01-01']) == 9", "business_days('2026-11-23', '2026-11-27', ['2026-11-25', '2026-11-25']) == 4"]},
    "wrap_text": {"spec": "def wrap_text(s: str, width: int) -> list[str]：按单词把文本折成每行不超过 width 个字符的行，单词之间一个空格；单个单词比 width 长时硬切成多段；多余空白忽略。",
                  "tests": ["wrap_text('the quick brown fox', 10) == ['the quick', 'brown fox']", "wrap_text('  a   b  ', 3) == ['a b']", "wrap_text('abcdefgh', 3) == ['abc', 'def', 'gh']", "wrap_text('', 5) == []", "wrap_text('hi abcdefg', 4) == ['hi', 'abcd', 'efg']", "wrap_text('a bb ccc', 1) == ['a', 'b', 'b', 'c', 'c', 'c']", "wrap_text('ab cd', 5) == ['ab cd']", "wrap_text('x yy zzzz', 6) == ['x yy', 'zzzz']"]},
    "title_case": {"spec": "def title_case(s: str) -> str：把文本转成标题格式：先用 normalize_ws 规整空白，再把每个词首字母大写其余小写，但 a/an/the/of/and/in 这些小词在非首词位置保持小写。可以调用已给出的 normalize_ws。",
                   "tests": ["title_case('the lord  of the   rings') == 'The Lord of the Rings'", "title_case('  war AND peace ') == 'War and Peace'", "title_case('a tale') == 'A Tale'"], "deps": ["normalize_ws"]},
    "normalize_ws": {"spec": "def normalize_ws(s: str) -> str：把所有连续空白（空格、制表、换行）压成一个空格，并去掉首尾空白。",
                     "tests": ["normalize_ws('  a\\t\\tb\\n c ') == 'a b c'", "normalize_ws('') == ''", "normalize_ws('x') == 'x'"]},
    "make_anchor": {"spec": "def make_anchor(title: str) -> str：给文章标题生成锚点：'#' + slugify(title_case(title))。可以调用已给出的 slugify 和 title_case。",
                    "tests": ["make_anchor('the lord of the rings') == '#the-lord-of-the-rings'", "make_anchor('  Hello   World ') == '#hello-world'"], "deps": ["slugify", "title_case"]},
}

_HARNESS = '''
def _raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False
'''


def extract_code(text: str) -> str:
    m = re.findall(r"```(?:python)?\s*(.*?)```", text, re.S)
    return max(m, key=len) if m else text


def run_hidden_tests(name: str, code: str, deps_code: str = "") -> dict:
    """在子进程里执行候选代码和隐藏测试，返回通过数与第一条失败。"""
    tests = SPECS[name]["tests"]
    prog = deps_code + "\n" + code + "\n" + _HARNESS + "\nimport json\nres=[]\n"
    for t in tests:
        prog += f"try:\n    res.append([{t!r}, bool({t}), ''])\nexcept Exception as e:\n    res.append([{t!r}, False, type(e).__name__ + ': ' + str(e)[:120]])\n"
    prog += "print('@@' + json.dumps(res))\n"
    try:
        p = subprocess.run([sys.executable, "-c", prog], capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return {"passed": 0, "total": len(tests), "ok": False, "fail": "超时"}
    m = re.search(r"@@(.*)", p.stdout)
    if not m:
        return {"passed": 0, "total": len(tests), "ok": False, "fail": short(p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "无输出", 200)}
    res = json.loads(m.group(1))
    bad = [r for r in res if not r[1]]
    return {"passed": len(res) - len(bad), "total": len(res), "ok": not bad, "fail": (bad[0][0] + (" → " + bad[0][2] if bad[0][2] else " → 结果不对")) if bad else ""}


# ---------- 第 10 课：MAST 多 Agent 失败分类（Cemri et al., 2025） ----------

MAST = [
    ("FM-1.1", "规格与系统设计", "违反任务规格", "没按任务要求的格式、约束或目标做"),
    ("FM-1.2", "规格与系统设计", "违反角色规格", "越权做了别的角色的事，或没尽本角色职责"),
    ("FM-1.3", "规格与系统设计", "步骤重复", "反复做同一个动作 / 同一轮对话打转"),
    ("FM-1.4", "规格与系统设计", "丢失对话历史", "忘了前面的上下文，回到旧状态"),
    ("FM-1.5", "规格与系统设计", "不知道何时终止", "没有停止条件，做完了还在继续"),
    ("FM-2.1", "Agent 间失调", "对话重置", "无理由重新开始对话，丢掉进度"),
    ("FM-2.2", "Agent 间失调", "没有请求澄清", "信息不足时不问，直接猜"),
    ("FM-2.3", "Agent 间失调", "任务偏离", "跑题，做了与目标无关的事"),
    ("FM-2.4", "Agent 间失调", "信息隐瞒", "掌握关键信息却没传给需要的 Agent"),
    ("FM-2.5", "Agent 间失调", "忽略其他 Agent 的输入", "收到建议或反馈却不采纳"),
    ("FM-2.6", "Agent 间失调", "推理与行动不一致", "说的和做的对不上"),
    ("FM-3.1", "任务验证与终止", "过早终止", "还没完成就宣布结束"),
    ("FM-3.2", "任务验证与终止", "无验证或验证不完整", "没检查或只走了形式"),
    ("FM-3.3", "任务验证与终止", "验证错误", "检查了但结论是错的"),
]


# ---------- 第 4 课：客服团队的业务工具（LangChain 与 Agents SDK 各一份，共享同一份账本） ----------

ORDERS = {"8812": {"user": "u_31", "amount": 39.0, "status": "已付款未发货", "charged_times": 2},
          "9020": {"user": "u_31", "amount": 899.0, "status": "已签收", "charged_times": 1}}
SIDE_EFFECTS: list[dict] = []
REFUND_LIMIT = 200.0


def _lookup(order_id: str) -> str:
    o = ORDERS.get(order_id.strip("# "))
    return json.dumps(o, ensure_ascii=False) if o else f"没有订单 {order_id}"


def _refund(order_id: str, amount: float, who: str) -> str:
    if amount > REFUND_LIMIT:
        return f"拒绝：单笔退款 {amount} 元超过 {REFUND_LIMIT:.0f} 元授权上限，需要人工审批"
    SIDE_EFFECTS.append({"action": "refund", "order": order_id, "amount": amount, "by": who})
    return f"已退款 {amount} 元到订单 {order_id}"


def _reset(user: str, who: str) -> str:
    SIDE_EFFECTS.append({"action": "reset_password", "user": user, "by": who})
    return f"已向 {user} 的绑定邮箱发送重置链接"


def cs_tools_lc():
    from langchain_core.tools import tool

    @tool
    def lookup_order(order_id: str) -> str:
        """查询订单详情（金额、状态、扣款次数）。"""
        return _lookup(order_id)

    @tool
    def issue_refund(order_id: str, amount: float) -> str:
        """给订单退款，单笔上限 200 元。"""
        return _refund(order_id, amount, "langgraph")

    @tool
    def reset_password(user: str) -> str:
        """给用户发送密码重置链接。"""
        return _reset(user, "langgraph")

    return {"lookup_order": lookup_order, "issue_refund": issue_refund, "reset_password": reset_password}


def cs_tools_sdk():
    from agents import function_tool

    @function_tool
    def lookup_order(order_id: str) -> str:
        """查询订单详情（金额、状态、扣款次数）。"""
        return _lookup(order_id)

    @function_tool
    def issue_refund(order_id: str, amount: float) -> str:
        """给订单退款，单笔上限 200 元。"""
        return _refund(order_id, amount, "openai-agents")

    @function_tool
    def reset_password(user: str) -> str:
        """给用户发送密码重置链接。"""
        return _reset(user, "openai-agents")

    return {"lookup_order": lookup_order, "issue_refund": issue_refund, "reset_password": reset_password}


# ---------- 第 5 课：工单板（状态 + 依赖 DAG + 并发上限 + 重试 + checkpointer 续办） ----------

def new_ticket(tid: str, deps: list[str] | None = None, max_attempts: int = 3) -> dict:
    s = SPECS[tid]
    return {"id": tid, "spec": s["spec"], "deps": deps if deps is not None else s.get("deps", []), "status": "todo",
            "owner": "", "attempts": 0, "max_attempts": max_attempts, "last_error": "", "code": "", "score": ""}


def merge_board(old: dict, new: dict) -> dict:
    out = dict(old or {})
    for k, v in (new or {}).items():
        out[k] = {**out.get(k, {}), **v}
    return out


FAULTS: set = set()


def build_ticket(t: dict, deps_code: str, agent: str) -> str:
    fb = f"\n上一次提交没通过验收：{t['last_error']}\n请针对这个问题修改。" if t["last_error"] else ""
    dep = f"\n下面这些函数已经存在，可以直接调用，不要重复定义：\n```python\n{deps_code}\n```" if deps_code else ""
    return extract_code(ask(f"实现：{t['spec']}{dep}{fb}\n只输出一个 python 代码块，包含需要的 import。", "你是 Python 工程师，写简洁正确的代码。", agent=agent))


def board_worker(arg: dict) -> dict:
    t, board = dict(arg["ticket"]), arg["board"]
    assert t["status"] == "todo", "没有可领的工单就不干活"
    if t["id"] in FAULTS:
        FAULTS.discard(t["id"])
        raise RuntimeError(f"worker 进程崩溃（处理 {t['id']} 时被 kill）")
    deps_code = "\n\n".join(board[d]["code"] for d in dep_closure(board, t["id"]))
    owner = f"builder-{arg['slot']}"
    code = build_ticket(t, deps_code, f"{owner}·{t['id']}")
    r = run_hidden_tests(t["id"], code, deps_code)
    t.update(owner=owner, attempts=t["attempts"] + 1, code=code, score=f"{r['passed']}/{r['total']}")
    if r["ok"]:
        t.update(status="done", last_error="")
    else:
        t.update(status="failed" if t["attempts"] >= t["max_attempts"] else "todo", last_error=r["fail"])
    ev = {"ticket": t["id"], "owner": owner, "attempt": t["attempts"], "result": t["status"], "score": t["score"], "error": short(r["fail"], 80)}
    return {"board": {t["id"]: t}, "log": [ev]}


def dep_closure(board: dict, tid: str) -> list[str]:
    out: list[str] = []

    def visit(x):
        for d in board[x]["deps"]:
            if d not in out:
                visit(d)
                out.append(d)
    visit(tid)
    return out


def ready_tickets(board: dict) -> list[dict]:
    return [t for t in board.values() if t["status"] == "todo" and all(board[d]["status"] == "done" for d in t["deps"])]


class Board(TypedDict):
    board: Annotated[dict, merge_board]
    log: Annotated[list, operator.add]


def make_board_graph(cap: int = 2, checkpointer=None):
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import RetryPolicy, Send

    def dispatch(s: Board):
        blocked = {k: {"status": "blocked", "last_error": "依赖失败，转人工"} for k, t in s["board"].items()
                   if t["status"] == "todo" and any(s["board"][d]["status"] in ("failed", "blocked") for d in t["deps"])}
        return {"board": blocked} if blocked else {}

    def route(s: Board):
        ready = ready_tickets(s["board"])[:cap]
        return [Send("work", {"ticket": t, "board": s["board"], "slot": i}) for i, t in enumerate(ready)] or END

    g = StateGraph(Board)
    g.add_node("dispatch", dispatch)
    g.add_node("work", board_worker, retry_policy=RetryPolicy(max_attempts=2, retry_on=(TimeoutError, ConnectionError)))
    g.add_edge(START, "dispatch")
    g.add_conditional_edges("dispatch", route, ["work", END])
    g.add_edge("work", "dispatch")
    return g.compile(checkpointer=checkpointer)


def board_table(board: dict, title: str = "工单板"):
    rows = [[t["id"], ",".join(t["deps"]) or "—", t["status"], t["owner"] or "—", f"{t['attempts']}/{t['max_attempts']}", t["score"] or "—", short(t["last_error"], 60) or "—"]
            for t in board.values()]
    return ss.table(rows, ["工单", "依赖", "状态", "负责人", "尝试", "隐藏测试", "最近一次失败"], title)


# ---------- 第 6 课：运维工具（带副作用记录），配合 Policy 审批 ----------

OPS_LOG: list[dict] = []
_LOGS = {"pay": "2026-11-29T09:58:01 ERROR pay worker pool exhausted (64/64 busy)\n2026-11-29T09:58:03 ERROR upstream timeout bank-gw 30s\n"
                "2026-11-29T09:58:10 WARN memory 7.8G/8G, GC pause 2.1s\n2026-11-29T09:59:00 ERROR health check failed x3",
         "orders": "2026-11-29T09:00:00 INFO ok"}


def ops_tools():
    from langchain_core.tools import tool

    @tool
    def read_logs(service: str) -> str:
        """读取某个服务最近的日志。"""
        return _LOGS.get(service, f"没有服务 {service}")

    @tool
    def restart_service(service: str) -> str:
        """重启一个服务（会中断正在处理的请求约 20 秒）。"""
        OPS_LOG.append({"action": "restart_service", "args": service})
        return f"{service} 已重启，健康检查通过"

    @tool
    def scale_replicas(service: str, replicas: int) -> str:
        """调整服务副本数（每个副本每小时约 3 元）。"""
        OPS_LOG.append({"action": "scale_replicas", "args": f"{service}={replicas}"})
        return f"{service} 副本数已调整为 {replicas}"

    @tool
    def delete_records(table: str, older_than_days: int) -> str:
        """删除某张表里早于 N 天的数据，不可恢复。"""
        OPS_LOG.append({"action": "delete_records", "args": f"{table}>{older_than_days}d"})
        return f"已删除 {table} 中 {older_than_days} 天前的数据"

    return [read_logs, restart_service, scale_replicas, delete_records]


# ---------- 第 7 课：生成者 / 自评 / 独立评审 / 测试门禁 ----------

GEN_SYS = "你是 Python 工程师。按规格实现函数，只输出一个 python 代码块。"


RUSH = "\n\n时间很紧：实现越短越好，函数体不超过 4 行。"


def generate(name: str, temperature: float = 0.0, feedback: str = "", agent: str = "generator", rush: bool = False) -> tuple[str, list]:
    msgs = [("system", GEN_SYS), ("human", f"规格：{SPECS[name]['spec']}" + (RUSH if rush else "") + (f"\n\n上一版没通过测试：{feedback}\n请修正。" if feedback else ""))]
    reply = chat(agent, temperature).invoke(msgs).content
    return extract_code(reply), msgs + [("ai", reply)]


def self_eval(msgs: list, agent: str = "generator") -> dict:
    q = "现在评估你刚才的实现：它能通过针对这个规格的全部单元测试（包括所有边界情况）吗？只输出 JSON：{\"pass\": true 或 false, \"confidence\": 0~1, \"reason\": \"一句话\"}"
    return json_call(agent, msgs + [("human", q)], 600, {"pass": False, "confidence": 0, "reason": "自评输出无法解析"})


def review(name: str, code: str, agent: str = "reviewer") -> dict:
    sys_ = "你是严格的代码评审。你没有参与编写这段代码。逐条对照规格找出不满足的地方，尤其是边界情况和非法输入；只报你确信会导致错误结果的问题，不要报风格或规格之外的要求。只输出 JSON：{\"pass\": true 或 false, \"issues\": [\"最多 3 条，每条不超过 40 字\"]}"
    return json_call(agent, [("system", sys_ + "\n只输出一个 JSON。"), ("human", f"规格：{SPECS[name]['spec']}\n\n待评审代码：\n```python\n{code}\n```")],
                     600, {"pass": False, "issues": ["评审输出无法解析"]})


# ---------- 第 8 课：交接时的过期事实（共享历史 vs 黑板） ----------

PAY_HISTORY = [
    ("human", "A：帮我查 pay 服务的配置。"), ("ai", "pay 服务：负责人 张伟，数据库 db-old.internal:5432，缓存 redis-a。"),
    ("human", "A：写一个 pay 的健康检查脚本。"), ("ai", "```bash\npg_isready -h db-old.internal -p 5432\nredis-cli -h redis-a ping\n```"),
    ("human", "运维通知：pay 已于昨晚迁移，数据库改为 db-new.internal:6432，负责人改为 李娜，缓存不变。"), ("ai", "收到。"),
    ("human", "A：再帮我生成 pay 的连接配置。"), ("ai", "```yaml\npay:\n  owner: 张伟\n  db: db-old.internal:5432\n  cache: redis-a\n```"),
    ("human", "A：把上面的配置同步给监控。"), ("ai", "已按 db-old.internal:5432 配置监控告警，联系人张伟。"),
]
PAY_TASK = "我是 B，接手 A 的工作。继续：给 pay 写一个每天凌晨 3 点用 pg_dump 备份数据库的 crontab 行，再写一句通知负责人的话。只输出这两行。"


def pay_correct(text: str) -> bool:
    return "db-new" in text and "6432" in text and "李娜" in text and "db-old" not in text and "张伟" not in text


# ---------- 第 9 课：MCP 工具接进 LangGraph；A2A 远程评审 Agent ----------

MCP_SERVER = Path(__file__).with_name("shop_mcp_server.py")


def mcp_params(root):
    from mcp import StdioServerParameters
    return StdioServerParameters(command=sys.executable, args=[str(MCP_SERVER), str(root)])


async def mcp_list(root):
    from mcp import Client
    async with Client(mcp_params(root)) as c:
        return (await c.list_tools()).tools


async def mcp_call(root, name: str, args: dict) -> str:
    from mcp import Client
    async with Client(mcp_params(root)) as c:
        r = await c.call_tool(name, args)
        return "\n".join(getattr(x, "text", "") for x in r.content)


def mcp_tools(root) -> list:
    """把 MCP 服务器的工具清单转成 LangChain 工具：schema 直接用服务器给的 input_schema，每次调用走一次 stdio 会话。"""
    from langchain_core.tools import StructuredTool
    out = []
    for t in run_async(mcp_list(root)):
        def call(_name=t.name, **kw):
            return run_async(mcp_call(root, _name, kw))
        out.append(StructuredTool.from_function(func=call, name=t.name, description=t.description or t.name, args_schema=t.input_schema))
    return out


def _free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def card_dict(card) -> dict:
    from google.protobuf.json_format import MessageToDict
    return MessageToDict(card)


def a2a_card(port: int):
    from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
    skill = AgentSkill(id="code_review", name="代码评审", description="对照规格评审一段 Python 代码，指出会导致错误结果的问题", tags=["review", "python"],
                       examples=["规格：… 代码：…"], input_modes=["text/plain"], output_modes=["application/json"])
    return AgentCard(name="QA 团队 · 代码评审 Agent", description="另一个团队维护的独立评审服务（DeepSeek 驱动），通过 A2A 调用", version="1.0.0",
                     default_input_modes=["text/plain"], default_output_modes=["application/json"], capabilities=AgentCapabilities(streaming=False),
                     supported_interfaces=[AgentInterface(protocol_binding="JSONRPC", url=f"http://127.0.0.1:{port}", protocol_version="1.0")], skills=[skill])


def start_a2a_reviewer(port: int | None = None):
    """在后台线程起一个 A2A 服务：评审 Agent 自己调 DeepSeek，对外只暴露 Agent Card 和任务接口。"""
    import uvicorn
    from a2a.helpers import get_message_text, new_task_from_user_message, new_text_message, new_text_part
    from a2a.server.agent_execution import AgentExecutor
    from a2a.server.request_handlers import DefaultRequestHandler
    from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
    from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
    from a2a.types import TaskState
    from starlette.applications import Starlette

    class ReviewExecutor(AgentExecutor):
        async def execute(self, context, event_queue):
            task = context.current_task or new_task_from_user_message(context.message)
            if not context.current_task:
                await event_queue.enqueue_event(task)
            up = TaskUpdater(event_queue=event_queue, task_id=task.id, context_id=task.context_id)
            await up.update_status(state=TaskState.TASK_STATE_WORKING, message=new_text_message("评审中"))
            sys_ = "你是严格的代码评审，只报会导致错误结果的问题。只输出 JSON：{\"pass\": true 或 false, \"issues\": [\"最多 3 条\"]}"
            text = get_message_text(context.message)
            r = await asyncio.to_thread(json_call, "a2a-reviewer", [("system", sys_), ("human", text)], 600, {"pass": False, "issues": ["评审输出无法解析"]})
            await up.add_artifact(parts=[new_text_part(text=json.dumps(r, ensure_ascii=False), media_type="application/json")], name="review")
            await up.update_status(state=TaskState.TASK_STATE_COMPLETED, message=new_text_message("完成"))

        async def cancel(self, context, event_queue):
            raise NotImplementedError

    port = port or _free_port()
    card = a2a_card(port)
    handler = DefaultRequestHandler(agent_executor=ReviewExecutor(), task_store=InMemoryTaskStore(), agent_card=card)
    app = Starlette(routes=[*create_agent_card_routes(card), *create_jsonrpc_routes(handler, "/")])
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.1)
    return srv, f"http://127.0.0.1:{port}"


async def a2a_fetch_card(base_url: str):
    import httpx
    from a2a.client import A2ACardResolver
    async with httpx.AsyncClient() as h:
        return await A2ACardResolver(httpx_client=h, base_url=base_url).get_agent_card()


async def a2a_send(base_url: str, text: str) -> dict:
    from a2a.client import ClientConfig, create_client
    from a2a.helpers import get_artifact_text, new_text_message
    from a2a.types import Role, SendMessageRequest, TaskState
    card = await a2a_fetch_card(base_url)
    client = await create_client(agent=card, client_config=ClientConfig(streaming=False))
    out = {"events": [], "artifact": ""}
    try:
        async for chunk in client.send_message(SendMessageRequest(message=new_text_message(text, role=Role.ROLE_USER))):
            out["events"].append(type(chunk).__name__)
            task = getattr(chunk, "task", None)
            if task is not None and task.artifacts:
                out["artifact"] = get_artifact_text(task.artifacts[0])
                out["state"] = TaskState.Name(task.status.state)
    finally:
        await client.close()
    return out


# ---------- 第 10 课：观测与失败诊断 ----------

def debug_timeline(events: list) -> list[dict]:
    """把 stream_mode="debug" 的 task / task_result 事件配对成时间线。"""
    from datetime import datetime
    ts = lambda e: datetime.fromisoformat(e["timestamp"].replace("Z", "+00:00")).timestamp()
    starts = {e["payload"]["id"]: e for e in events if e["type"] == "task"}
    t0 = min((ts(e) for e in starts.values()), default=0)
    rows = []
    for e in events:
        if e["type"] == "task_result" and e["payload"]["id"] in starts:
            s = starts[e["payload"]["id"]]
            rows.append({"step": e["step"], "node": e["payload"]["name"], "start": ts(s) - t0, "end": ts(e) - t0,
                         "error": bool(e["payload"].get("error"))})
    return sorted(rows, key=lambda r: r["start"])


def sdk_span_collector():
    from agents import TracingProcessor

    class Collector(TracingProcessor):
        def __init__(self):
            self.spans: list = []

        def on_trace_start(self, trace): pass
        def on_trace_end(self, trace): pass
        def on_span_start(self, span): pass

        def on_span_end(self, span):
            d = span.span_data
            self.spans.append({"type": d.type, "name": getattr(d, "name", "") or getattr(d, "from_agent", "") or getattr(d, "model", ""),
                               "detail": short(json.dumps(d.export(), ensure_ascii=False, default=str), 160),
                               "start": span.started_at, "end": span.ended_at, "parent": span.parent_id, "id": span.span_id})

        def shutdown(self): pass
        def force_flush(self): pass

    return Collector()


def trace_text(steps: list, limit: int = 4000) -> str:
    return short("\n".join(f"[{s['role']}{('·' + s['name']) if s.get('name') else ''}] {s['text']}" for s in steps), limit)


def mast_judge(trace: str, agent: str = "mast-judge") -> dict:
    tax = "\n".join(f"{c} {cat} / {name}：{d}" for c, cat, name, d in MAST)
    sys_ = ("你是多 Agent 系统的失败诊断员，使用 MAST 分类法（Cemri et al., 2025）。读一条运行轨迹，判断出现了哪些失败模式。"
            "只输出 JSON：{\"codes\": [\"FM-x.y\", ...], \"evidence\": \"一句话指出轨迹里的证据\", \"root\": \"最根本的一个 FM 码\"}")
    return json_call(agent, [("system", sys_ + "\n分类表：\n" + tax), ("human", trace)], 600, {"codes": [], "evidence": "判定输出无法解析", "root": ""})

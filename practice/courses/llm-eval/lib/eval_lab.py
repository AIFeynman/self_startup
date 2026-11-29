"""llm-eval 课程共用：小数据下载、DeepSeek 客户端与记账、inspect_ai 记账钩子、本地 Qwen、统计工具、源码显示。

各课的任务、环境和判分器在 eval_tasks.py；这里只放所有课都要用的底座。
"""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import inspect as _inspect
import json
import math
import os
import random
import threading
import time
from pathlib import Path

import ss

DATA = ss.WORK / "llm_eval_data"
DATA.mkdir(parents=True, exist_ok=True)
MODEL = "deepseek-v4-flash"
INSPECT_MODEL = f"deepseek/{MODEL}"
LOGS = DATA / "logs"
os.environ.setdefault("INSPECT_LOG_DIR", str(LOGS))
os.environ.setdefault("INSPECT_DISPLAY", "none")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")
os.environ["HF_ENDPOINT"] = "https://huggingface.co"   # datasets 5 经 hf-mirror 解析不到数据文件；要在 import datasets 之前设

_LOCK = threading.Lock()


# ---------- 记账 ----------

def _usage_cost(hit: int, miss: int, out: int) -> float:
    return ss.cost_of({"cacheReadTokens": hit, "inputTokens": miss, "outputTokens": out}, MODEL)


COST = DATA / "cost.json"


def _book(yuan: float) -> tuple[float, float]:
    """本课自己的账本（跨进程加文件锁）：平台的 dsh/cost.json 是所有课共用的，只用来触发平台上限。"""
    import fcntl
    with _LOCK, open(DATA / "cost.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = json.loads(COST.read_text()) if COST.exists() else {"total": 0.0, "cells": {}}
        key = f"{os.getpid()}:{ss._cell()}"
        d["total"] += yuan
        d["cells"][key] = d["cells"].get(key, 0.0) + yuan
        COST.write_text(json.dumps(d))
        ss._charge(yuan)
    return d["cells"][key], d["total"]


def charge(hit: int, miss: int, out: int) -> float:
    c = _usage_cost(hit, miss, out)
    cell, total = _book(c)
    if cell > ss.CELL_CAP or total > ss.COURSE_CAP:
        raise ss.OverBudget(f"超出上限：本格 {cell:.2f} 元（上限 {ss.CELL_CAP}）、本课 {total:.2f} 元（上限 {ss.COURSE_CAP}）")
    return c


def _ledger() -> dict:
    try:
        return json.loads(COST.read_text())
    except (FileNotFoundError, ValueError):
        return {"total": 0.0, "cells": {}}


def spent() -> float:
    return float(_ledger()["total"])


def _cell_spent() -> float:
    return float(_ledger()["cells"].get(f"{os.getpid()}:{ss._cell()}", 0.0))


def spent_view():
    d = _ledger()
    return ss.kv({"本课已花": f"{d['total']:.3f} 元 / 上限 {ss.COURSE_CAP:.0f} 元", "跑过的计费格子": len(d["cells"])}, "DeepSeek 花费（本课账本）")


def _register_inspect_hook():
    from inspect_ai.hooks import Hooks, hooks
    from inspect_ai.util import LimitExceededError

    @hooks(name="ss_ledger", description="把 inspect 里每次 DeepSeek 调用的 usage 记进课程账本，超上限就中止")
    class Ledger(Hooks):
        async def on_before_model_generate(self, data):
            total, cell = spent(), _cell_spent()
            if total > ss.COURSE_CAP or cell > ss.CELL_CAP:
                raise LimitExceededError("cost", value=max(total, cell), limit=ss.CELL_CAP, message="课程预算用完")

        async def on_model_usage(self, data):
            if "deepseek" not in data.model_name:
                return
            u = data.usage
            _book(_usage_cost(u.input_tokens_cache_read or 0, u.input_tokens + (u.input_tokens_cache_write or 0), u.output_tokens))
    return Ledger


try:
    _register_inspect_hook()
except Exception:   # 重复 import 时钩子已注册
    pass


# ---------- DeepSeek：直接调用（带磁盘缓存） ----------

_CLIENT = {}
CACHE = DATA / "ds_cache"


def client():
    if "c" not in _CLIENT:
        from openai import OpenAI
        _CLIENT["c"] = OpenAI(base_url="https://api.deepseek.com", api_key=os.environ["DEEPSEEK_API_KEY"], timeout=180, max_retries=3)
    return _CLIENT["c"]


def chat(prompt: str = "", system: str = "", messages: list | None = None, temperature: float = 0.0, max_tokens: int = 600,
         logprobs: int = 0, json_mode: bool = False, sample: int = 0, cache: bool = True, thinking: bool = False) -> dict:
    """调一次 deepseek-v4-flash（默认关思考），返回 {text, usage, logprobs, cost, cached, seconds}。
    同样的请求（含 sample 序号）命中磁盘缓存就不再花钱：评估要可复现，重跑不该重复付费。"""
    msgs = messages or ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    req = {"model": MODEL, "messages": msgs, "temperature": temperature, "max_tokens": max_tokens}
    if logprobs:
        req |= {"logprobs": True, "top_logprobs": logprobs}
    if json_mode:
        req["response_format"] = {"type": "json_object"}
    extra = {} if thinking else {"thinking": {"type": "disabled"}}
    key = hashlib.sha256(json.dumps([req, extra, sample], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    f = CACHE / key[:2] / f"{key}.json"
    if cache and f.exists():
        return json.loads(f.read_text()) | {"cached": True, "cost": 0.0}
    t0 = time.time()
    r = client().chat.completions.create(**req, extra_body=extra)
    u = r.usage.model_dump()
    hit, miss = u.get("prompt_cache_hit_tokens") or 0, u.get("prompt_cache_miss_tokens") or u.get("prompt_tokens", 0)
    lp = []
    if logprobs and r.choices[0].logprobs and r.choices[0].logprobs.content:
        lp = [{"token": t.token, "logprob": t.logprob, "top": {x.token: x.logprob for x in t.top_logprobs}} for t in r.choices[0].logprobs.content]
    out = {"text": r.choices[0].message.content or "", "usage": {"hit": hit, "miss": miss, "out": u.get("completion_tokens", 0)},
           "logprobs": lp, "seconds": round(time.time() - t0, 2), "finish": r.choices[0].finish_reason}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, ensure_ascii=False))
    out["cost"] = charge(hit, miss, out["usage"]["out"])
    return out | {"cached": False}


def chat_many(reqs: list[dict], workers: int = 8) -> list[dict]:
    """并发调多次 chat：reqs 是 chat 的关键字参数列表，返回顺序和输入一致。"""
    with cf.ThreadPoolExecutor(workers) as ex:
        return list(ex.map(lambda kw: chat(**kw), reqs))


def bill(results: list[dict]) -> dict:
    new = [r for r in results if not r.get("cached")]
    return {"调用次数": len(results), "命中本地缓存": len(results) - len(new), "本次花费": f"{sum(r['cost'] for r in new):.4f} 元",
            "输出 token": sum(r["usage"]["out"] for r in results), "整门课累计": f"{spent():.3f} 元"}


# ---------- inspect_ai：跑评估并记账 ----------

LAST = {"cost": 0.0}


def run_eval(tasks, model: str = INSPECT_MODEL, **kw):
    """inspect_ai.eval 的薄封装：默认 deepseek-v4-flash、关思考、不弹终端界面；跑完返回 EvalLog 列表并显示花费。"""
    from inspect_ai import eval as inspect_eval
    kw.setdefault("reasoning_effort", "none")
    kw.setdefault("display", "none")
    kw.setdefault("log_dir", str(LOGS))
    kw.setdefault("max_connections", 8)
    before = spent()
    logs = inspect_eval(tasks, model=model, **kw)
    after = spent()
    for lg in logs:
        if lg.status != "success":
            ss.note(f"{lg.eval.task}：{lg.status} {getattr(lg.error, 'message', '')[:300]}", "warn")
    if after > ss.COURSE_CAP:
        raise ss.OverBudget(f"整门课已花 {after:.2f} 元，超过上限 {ss.COURSE_CAP}")
    LAST["cost"] = after - before
    return logs


def log_usage(lg) -> dict:
    u = {k: v.model_dump() for k, v in (lg.stats.model_usage or {}).items()}
    return {m: {"输入(未命中)": x["input_tokens"], "输入(命中缓存)": x.get("input_tokens_cache_read") or 0, "输出": x["output_tokens"]} for m, x in u.items()}


def scores_of(lg, scorer: str | None = None) -> list[float]:
    """一份 EvalLog 里每个样本的分数（C/I 映射到 1/0），多 epoch 时按样本顺序展开。"""
    from inspect_ai.scorer import value_to_float
    f = value_to_float()
    out = []
    for s in lg.samples or []:
        sc = s.scores or {}
        name = scorer or next(iter(sc), None)
        if name in sc:
            out.append(f(sc[name].value))
    return out


def scores_of_sample(s, scorer: str | None = None) -> float:
    from inspect_ai.scorer import value_to_float
    sc = s.scores or {}
    return value_to_float()(sc[scorer or next(iter(sc))].value)


def duration(lg) -> float:
    from datetime import datetime
    return (datetime.fromisoformat(lg.stats.completed_at) - datetime.fromisoformat(lg.stats.started_at)).total_seconds()


# ---------- 本地 Qwen（ModelScope） ----------

QWEN = {"0.5b": "Qwen/Qwen2.5-0.5B-Instruct", "1.5b": "Qwen/Qwen2.5-1.5B-Instruct"}
QWEN_FILES = ("config.json", "generation_config.json", "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "model.safetensors")
_MODELS: dict = {}


def qwen_dir(size: str = "0.5b") -> str:
    out = ss.WORK / "models" / QWEN[size].split("/")[1].lower()
    for f in QWEN_FILES:
        _download(ss.MS_MODEL.format(repo=QWEN[size], file=f), out / f)
    return str(out)


def qwen(size: str = "0.5b"):
    """(tokenizer, model)：float32 放 MPS；同一内核里只加载一次。"""
    if size not in _MODELS:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        p = qwen_dir(size)
        tok = AutoTokenizer.from_pretrained(p)
        m = AutoModelForCausalLM.from_pretrained(p, dtype=torch.float32).to(ss.device()).eval()
        _MODELS[size] = (tok, m)
    return _MODELS[size]


# ---------- 数据：只取小子集 ----------

def _download(url: str, dst: Path) -> Path:
    import httpx
    if dst.exists() and dst.stat().st_size > 100:
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=300) as r, tmp.open("wb") as f:
        r.raise_for_status()
        for chunk in r.iter_bytes(1 << 20):
            f.write(chunk)
    tmp.rename(dst)
    return dst


def hf_parquet(repo: str, config: str, split: str):
    """HF 数据集的一个 split（走 HF 自动转换的 parquet，几十 KB 到几 MB）。"""
    import pandas as pd
    p = _download(f"https://huggingface.co/api/datasets/{repo}/parquet/{config}/{split}/0.parquet",
                  DATA / "hf" / repo.replace("/", "__") / config / f"{split}.parquet")
    return pd.read_parquet(p)


def gsm8k(n: int = 50, split: str = "test", seed: int = 0) -> list[dict]:
    """GSM8K（ModelScope 镜像）随机 n 题：[{id, question, answer, target}]。"""
    import pandas as pd
    name = f"{split}-00000-of-00001.parquet"
    p = _download(ss.MS.format(repo="AI-ModelScope/gsm8k", file=f"main/{name}"), DATA / "gsm8k" / name)
    df = pd.read_parquet(p).sample(n, random_state=seed) if n else pd.read_parquet(p)
    return [{"id": f"gsm8k-{i}", "question": q, "answer": a, "target": a.split("####")[-1].strip().replace(",", "")}
            for i, q, a in zip(df.index, df["question"], df["answer"])]


def humaneval(n: int = 20, seed: int = 0) -> list[dict]:
    df = hf_parquet("openai/openai_humaneval", "openai_humaneval", "test")
    df = df.sample(n, random_state=seed) if n else df
    return df.to_dict("records")


# ---------- 统计 ----------

def mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def wald_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    h = z * math.sqrt(p * (1 - p) / n)
    return max(0.0, p - h), min(1.0, p + h)


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def bootstrap_ci(xs, iters: int = 5000, seed: int = 0, stat=None, alpha: float = 0.05) -> tuple[float, float]:
    rng = random.Random(seed)
    xs = list(xs)
    stat = stat or mean
    vals = sorted(stat([xs[rng.randrange(len(xs))] for _ in xs]) for _ in range(iters))
    return vals[int(alpha / 2 * iters)], vals[int((1 - alpha / 2) * iters) - 1]


def paired_bootstrap(a, b, iters: int = 5000, seed: int = 0) -> dict:
    """同一批题上 A、B 的配对 bootstrap：差值均值、95% 区间、B 不比 A 好的概率。"""
    rng = random.Random(seed)
    d = [y - x for x, y in zip(a, b)]
    n = len(d)
    boots = sorted(mean(d[rng.randrange(n)] for _ in range(n)) for _ in range(iters))
    return {"diff": mean(d), "lo": boots[int(0.025 * iters)], "hi": boots[int(0.975 * iters) - 1],
            "p_le0": sum(x <= 0 for x in boots) / iters}


def mcnemar(a, b) -> dict:
    """配对 0/1 结果的精确 McNemar 检验：只看「一个对一个错」的题。"""
    b01 = sum(1 for x, y in zip(a, b) if x < 0.5 <= y)
    b10 = sum(1 for x, y in zip(a, b) if y < 0.5 <= x)
    n = b01 + b10
    k = min(b01, b10)
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0
    return {"A错B对": b01, "A对B错": b10, "p": p}


def pass_at_k(n: int, c: int, k: int) -> float:
    """Chen et al. 2021（HumanEval 论文）的无偏估计：1 - C(n-c, k) / C(n, k)。"""
    if n - c < k:
        return 1.0
    return 1.0 - math.prod((n - c - i) / (n - i) for i in range(k))


def pass_hat_k(n: int, c: int, k: int) -> float:
    """τ-bench 的 pass^k：k 次独立运行全部成功的概率的无偏估计 C(c, k) / C(n, k)。"""
    return math.comb(c, k) / math.comb(n, k) if n >= k else float("nan")


def mde(p: float, n: int, alpha_z: float = 1.96, power_z: float = 0.84, paired_rho: float = 0.0) -> float:
    """两组各 n 题、基线准确率 p 时的最小可检测差异（80% 功效、双侧 5%）；paired_rho 是同题两次结果的相关系数。"""
    return (alpha_z + power_z) * math.sqrt(2 * p * (1 - p) * (1 - paired_rho) / n)


def naive_se(xs) -> float:
    xs = list(xs)
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1) / len(xs))


def cluster_se(xs, clusters) -> float:
    """聚类稳健标准误（Miller 2024《Adding Error Bars to Evals》式 (4)）：同一簇内的残差先求和再平方。"""
    xs, clusters = list(xs), list(clusters)
    m, n = mean(xs), len(xs)
    sums: dict = {}
    for x, c in zip(xs, clusters):
        sums[c] = sums.get(c, 0.0) + (x - m)
    return math.sqrt(sum(v * v for v in sums.values())) / n


def cohen_kappa(a, b) -> float:
    from sklearn.metrics import cohen_kappa_score
    return float(cohen_kappa_score(list(a), list(b)))


# ---------- 显示源码 ----------

def src(obj, title: str = "", max_lines: int = 60, mark=(), start_at: str | None = None):
    """显示真实源码（函数、类或文件路径）。start_at 给定时从包含它的那一行开始截。"""
    if isinstance(obj, (str, Path)):
        text, start = Path(obj).read_text(), 1
        name = str(obj)
    else:
        lines, start = _inspect.getsourcelines(obj)
        text = "".join(lines)
        name = f"{obj.__module__}.{obj.__qualname__}"
    ls = text.splitlines()
    if start_at:
        i = next((j for j, l in enumerate(ls) if start_at in l), 0)
        ls, start = ls[i:], start + i
    marks = [start + j for j, l in enumerate(ls[:max_lines]) if any(m in l for m in mark)]
    body = "\n".join(ls[:max_lines]) + (f"\n# …（共 {len(ls)} 行，只显示前 {max_lines} 行）" if len(ls) > max_lines else "")
    return ss.code(body, "python", title or name, start=start, mark=marks)


def site(rel: str) -> Path:
    """已安装包里的文件（读 lm_eval 的任务 yaml 之类）。"""
    import importlib
    pkg, _, rest = rel.partition("/")
    return Path(importlib.import_module(pkg).__file__).parent / rest

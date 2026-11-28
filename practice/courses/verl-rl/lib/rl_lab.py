"""verl-rl 课程共用的工具：下载 GSM8K 和 Qwen2.5-0.5B-Instruct、构造 verl 格式的数据、批量采样并返回 response_mask、
算逐 token 的 logprob / 熵、调 verl 判分、按 verl 的方式组装 actor 损失、显示 verl 源码片段。

课里的格子只写和本课主题相关的核心逻辑，准备工作都从这里 import。
"""
from __future__ import annotations

import re
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch

import ss

MODEL_REPO = "Qwen/Qwen2.5-0.5B-Instruct"
MODEL_DIR = "models/qwen2.5-0.5b-instruct"
MODEL_FILES = ("config.json", "generation_config.json", "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "model.safetensors")
DATA_REPO = "AI-ModelScope/gsm8k"
DATA_DIR = "data/gsm8k"
DATA_SOURCE = "openai/gsm8k"
INSTR = 'Let\'s think step by step and output the final answer after "####".'   # 和 examples/data_preprocess/gsm8k.py 一字不差

_CACHE: dict = {}


# ---------- 数据 ----------

def gsm8k_file(split: str = "train") -> str:
    """ModelScope 上 GSM8K 的原始 parquet（main 子集），已下载就跳过。"""
    import httpx
    name = f"{split}-00000-of-00001.parquet"
    p = Path(DATA_DIR) / name
    if p.exists() and p.stat().st_size > 1000:
        return str(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    v = ss.note(f"下载 GSM8K {split}…")
    with httpx.stream("GET", ss.MS.format(repo=DATA_REPO, file=f"main/{name}"), follow_redirects=True, timeout=300) as r:
        r.raise_for_status()
        p.with_suffix(".part").write_bytes(r.read())
    p.with_suffix(".part").rename(p)
    v.update(text=f"已下载 GSM8K {split}（{p.stat().st_size / 1e6:.1f} MB）", level="info")
    return str(p)


def gsm8k(split: str = "train"):
    """GSM8K 原始表：question / answer 两列。"""
    import pandas as pd
    key = ("gsm8k", split)
    if key not in _CACHE:
        _CACHE[key] = pd.read_parquet(gsm8k_file(split))
    return _CACHE[key]


def ground_truth(answer: str) -> str:
    """和 examples/data_preprocess/gsm8k.py 的 extract_solution 相同：取 #### 后的数字，去掉千分位逗号。"""
    return re.search("#### (\\-?[0-9\\.\\,]+)", answer).group(0).split("#### ")[1].replace(",", "")


def to_verl_row(question: str, answer: str, split: str, idx: int) -> dict:
    """一条 GSM8K → verl RL 数据格式（字段和 examples/data_preprocess/gsm8k.py 的 process_fn 一致）。"""
    return {
        "data_source": DATA_SOURCE,
        "prompt": [{"role": "user", "content": question + " " + INSTR}],
        "ability": "math",
        "reward_model": {"style": "rule", "ground_truth": ground_truth(answer)},
        "extra_info": {"split": split, "index": idx, "answer": answer, "question": question},
    }


def verl_parquet(split: str = "train") -> str:
    """把整个 split 转成 verl 格式存成 data/gsm8k/verl_{split}.parquet（verl 训练器 data.train_files 读的就是它）。"""
    import pandas as pd
    p = Path(DATA_DIR) / f"verl_{split}.parquet"
    if not p.exists():
        df = gsm8k(split)
        pd.DataFrame([to_verl_row(q, a, split, i) for i, (q, a) in enumerate(zip(df["question"], df["answer"]))]).to_parquet(p)
    return str(p)


def problems(split: str = "train", n: int = 4, seed: int = 0, start: int | None = None) -> list[dict]:
    """取 n 道题：start 给定就按顺序取（固定验证集用），否则按 seed 随机抽。返回 [{idx, question, answer, gt}]。"""
    df = gsm8k(split)
    rows = df.iloc[start:start + n] if start is not None else df.sample(n, random_state=seed)
    return [{"idx": int(i), "question": q, "answer": a, "gt": ground_truth(a)} for i, q, a in zip(rows.index, rows["question"], rows["answer"])]


# ---------- 模型 ----------

def model_dir() -> str:
    for f in MODEL_FILES:
        if not (Path(MODEL_DIR) / f).exists():
            ss.weights(f, MODEL_REPO, MODEL_DIR)
    return MODEL_DIR


def tokenizer():
    if "tok" not in _CACHE:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(model_dir())
        tok.padding_side = "left"          # 批量生成时 prompt 靠右对齐，回答从同一列开始
        _CACHE["tok"] = tok
    return _CACHE["tok"]


def load_model(dev: str = ""):
    """新加载一份 Qwen2.5-0.5B-Instruct（float32：bf16 在 MPS 上训练会出 NaN）。每次调用都是新的权重。"""
    from transformers import AutoModelForCausalLM, GenerationConfig
    m = AutoModelForCausalLM.from_pretrained(model_dir(), dtype=torch.float32)
    # 模型自带的 generation_config.json 有 repetition_penalty=1.1 / top_k=20 / top_p=0.8：采样分布就不再是 π 本身。
    # RL 要从 π 本身采样（verl 的 rollout 默认 top_k=-1、top_p=1、不加重复惩罚），所以只保留结束符和填充符。
    tok = tokenizer()
    m.generation_config = GenerationConfig(eos_token_id=sorted(end_ids()), pad_token_id=tok.pad_token_id)
    return m.to(dev or ss.device()).eval()


def ref_model():
    """参考模型（冻结、整门课共用一份）。"""
    if "ref" not in _CACHE:
        _CACHE["ref"] = load_model().requires_grad_(False)
    return _CACHE["ref"]


def end_ids() -> set[int]:
    tok = tokenizer()
    return {tok.eos_token_id, tok.convert_tokens_to_ids("<|im_end|>"), tok.convert_tokens_to_ids("<|endoftext|>")}


def chat_prompt(question: str, instr: str | None = INSTR, system: str | None = None) -> str:
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": question + (" " + instr if instr else "")}]
    return tokenizer().apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)


# ---------- 采样 ----------

@dataclass
class Rollout:
    input_ids: torch.Tensor          # (B, P+T) prompt（左填充）+ 回答（右填充）
    attention_mask: torch.Tensor     # (B, P+T)
    P: int                           # prompt 部分的列数
    responses: torch.Tensor          # (B, T)
    response_mask: torch.Tensor      # (B, T) 1 = 模型生成的有效 token（含第一个结束符），0 = 结束之后的填充
    texts: list[str]
    index: np.ndarray                # 每条回答属于哪道题（verl 里叫 uid）
    max_new: int
    gen_s: float
    gts: list[str] = field(default_factory=list)

    @property
    def lengths(self) -> torch.Tensor:
        return self.response_mask.sum(1)

    @property
    def truncated(self) -> torch.Tensor:
        """写满 max_new 还没输出结束符 = 被截断。"""
        ends = torch.zeros_like(self.responses, dtype=torch.bool)
        for e in end_ids():
            ends |= self.responses == e
        return ~ends.any(1)

    def __len__(self):
        return self.responses.shape[0]

    def take(self, rows) -> "Rollout":
        """取其中几条（mini-batch 切分用）。"""
        rows = torch.as_tensor(rows, dtype=torch.long)
        r = rows.tolist()
        return Rollout(self.input_ids[rows.to(self.input_ids.device)], self.attention_mask[rows.to(self.input_ids.device)], self.P,
                       self.responses[rows.to(self.input_ids.device)], self.response_mask[rows.to(self.input_ids.device)], [self.texts[i] for i in r],
                       self.index[r], self.max_new, self.gen_s, [self.gts[i] for i in r] if self.gts else [])


def rollout(model, prompts: list[str], n: int = 1, max_new: int = 256, temperature: float = 1.0, top_p: float = 1.0,
            seed: int | None = 0, index=None, gts=None, chunk: int = 32) -> Rollout:
    """每个 prompt 采 n 个回答（和 verl 的 batch.repeat(n, interleave=True) 同样的顺序：同一题的回答挨着）。
    temperature=0 表示贪心解码。返回 Rollout，里面有 response_mask。"""
    tok = tokenizer()
    reps = [p for p in prompts for _ in range(n)]
    idx = np.array([str(i) for i in (index if index is not None else range(len(prompts))) for _ in range(n)], dtype=object)
    if seed is not None:
        torch.manual_seed(seed)
    dev = next(model.parameters()).device
    enc = tok(reps, return_tensors="pt", padding=True).to(dev)
    t0 = time.time()
    outs = []
    with torch.no_grad():
        for s in range(0, len(reps), chunk):
            kw = dict(do_sample=True, temperature=temperature, top_p=top_p) if temperature > 0 else dict(do_sample=False)
            o = model.generate(input_ids=enc.input_ids[s:s + chunk], attention_mask=enc.attention_mask[s:s + chunk], max_new_tokens=max_new,
                               pad_token_id=tok.pad_token_id, **kw)
            outs.append(torch.nn.functional.pad(o[:, enc.input_ids.shape[1]:], (0, max_new - (o.shape[1] - enc.input_ids.shape[1])), value=tok.pad_token_id))
    gen_s = time.time() - t0
    resp = torch.cat(outs)
    ends = torch.zeros_like(resp, dtype=torch.bool)
    for e in end_ids():
        ends |= resp == e
    mask = ((ends.int().cumsum(1) - ends.int()) == 0).float()          # 第一个结束符（含）之前算回答
    resp = torch.where(mask.bool(), resp, tok.pad_token_id)
    texts = tok.batch_decode(resp, skip_special_tokens=True)
    attn = torch.cat([enc.attention_mask, mask.long()], 1)
    gt = [g for g in (gts or []) for _ in range(n)]
    return Rollout(torch.cat([enc.input_ids, resp], 1), attn, enc.input_ids.shape[1], resp, mask, texts, idx, max_new, gen_s, gt)


def rollout_problems(model, probs: list[dict], n: int = 4, max_new: int = 256, temperature: float = 1.0, **kw) -> Rollout:
    return rollout(model, [chat_prompt(p["question"]) for p in probs], n=n, max_new=max_new, temperature=temperature,
                   index=[f"q{p['idx']}" for p in probs], gts=[p["gt"] for p in probs], **kw)


def truncate(ro: Rollout, max_new: int) -> Rollout:
    """把已采好的回答截到更短的上限：和用更小的 max_new 重新采样完全等价（自回归采样前 k 个 token 与上限无关）。"""
    tok = tokenizer()
    resp, mask = ro.responses[:, :max_new], ro.response_mask[:, :max_new]
    texts = tok.batch_decode(torch.where(mask.bool(), resp, tok.pad_token_id), skip_special_tokens=True)
    return Rollout(torch.cat([ro.input_ids[:, :ro.P], resp], 1), torch.cat([ro.attention_mask[:, :ro.P], mask.long()], 1), ro.P,
                   resp, mask, texts, ro.index, max_new, ro.gen_s, ro.gts)


# ---------- logprob / 熵 ----------

def response_logits(model, ro: Rollout, rows, temperature: float = 1.0):
    """回答部分每个位置的完整 logits（B, T, 词表），已除以温度。"""
    T = ro.responses.shape[1]
    out = model(input_ids=ro.input_ids[rows], attention_mask=ro.attention_mask[rows], logits_to_keep=T + 1)
    logits = out.logits[:, :-1].float() / temperature            # 位置 P-1 … P+T-2 的 logits 预测回答的第 1 … T 个 token
    return logits


def logprobs(model, ro: Rollout, micro: int = 8, entropy: bool = False, temperature: float = 1.0):
    """不求梯度地算每个回答 token 的 log π(token)（old_log_prob / ref_log_prob 就是这么来的），可选同时算熵。"""
    from verl.utils.torch_functional import entropy_from_logits, logprobs_from_logits
    lps, ents = [], []
    with torch.no_grad():
        for s in range(0, len(ro), micro):
            rows = slice(s, s + micro)
            logits = response_logits(model, ro, rows, temperature)
            lps.append(logprobs_from_logits(logits, ro.responses[rows]))
            if entropy:
                ents.append(entropy_from_logits(logits))
    lp = torch.cat(lps) * ro.response_mask
    return (lp, torch.cat(ents) * ro.response_mask) if entropy else lp


def logprobs_grad(model, ro: Rollout, rows, temperature: float = 1.0):
    """带梯度的 logprob（更新 actor 用），只算 rows 这几条，方便分 micro batch 反向。"""
    from verl.utils.torch_functional import entropy_from_logits, logprobs_from_logits
    logits = response_logits(model, ro, rows, temperature)
    return logprobs_from_logits(logits, ro.responses[rows]), entropy_from_logits(logits)


# ---------- 奖励 ----------

def score(texts, gts, method: str = "flexible", format_score: float = 0.0) -> list[float]:
    """verl 的 GSM8K 规则判分：verl/utils/reward_score/gsm8k.py 的 compute_score。"""
    from verl.utils.reward_score import gsm8k as G
    return [float(G.compute_score(t, g, method=method, format_score=format_score)) for t, g in zip(texts, gts)]


def has_format(text: str) -> bool:
    """格式对 = verl strict 判分能抽出「#### 数字」（只写 Markdown 标题 "#### Step 1" 不算）。"""
    from verl.utils.reward_score import gsm8k as G
    return G.extract_solution(text, "strict") is not None


def outcome_rewards(scores, mask: torch.Tensor) -> torch.Tensor:
    """结果奖励放在最后一个有效 token 上，其余位置 0（verl 的 reward manager 也是这么写 token_level_scores 的）。"""
    r = torch.zeros_like(mask, dtype=torch.float32)
    last = (mask.sum(1).long() - 1).clamp(min=0)
    r[torch.arange(mask.shape[0]), last] = torch.as_tensor(scores, dtype=torch.float32, device=mask.device)
    return r


def groups(index, values) -> dict:
    out = {}
    for k, v in zip(index, values):
        out.setdefault(k, []).append(v)
    return out


def degenerate(index, scores) -> int:
    """组内所有回答分数相同（全对 / 全错）的组数：这些组的 GRPO 优势全是 0。"""
    return sum(len(set(v)) == 1 for v in groups(index, scores).values())


def seq_mean(x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    return (x * mask).sum(-1) / mask.sum(-1).clamp(min=1)


# ---------- actor 损失：按 verl/workers/utils/losses.py 的 ppo_loss 组装 ----------

def actor_config(n: int, rollout_n: int = 4, loss_mode: str = "vanilla", loss_agg_mode: str = "token-mean", **kw):
    """verl 的 ActorConfig（和训练器里 actor_rollout_ref.actor.* 是同一个类）。"""
    from verl.workers.config import ActorConfig
    from verl.workers.config.actor import PolicyLossConfig
    base = dict(strategy="fsdp", clip_ratio=0.2, ppo_micro_batch_size_per_gpu=1, use_dynamic_bsz=False, ppo_mini_batch_size=n, rollout_n=rollout_n,
                loss_agg_mode=loss_agg_mode, policy_loss=PolicyLossConfig(loss_mode=loss_mode))
    return ActorConfig(**{**base, **kw})


def actor_loss(cfg, log_prob, old_log_prob, advantages, mask, ref_log_prob=None, entropy=None, kl_coef: float = 0.0,
               kl_type: str = "low_var_kl", entropy_coeff: float = 0.0, batch_num_tokens=None, global_batch_size=None):
    """和 verl ppo_loss 同样的三段：策略损失（按 loss_mode 选 core_algos 里的函数）− 熵系数 × 熵 + KL 系数 × KL。
    batch_num_tokens / global_batch_size 给整批的数，分 micro batch 反向时梯度和整批一次算完全相同。"""
    from verl.trainer.ppo.core_algos import agg_loss, get_policy_loss_fn, kl_penalty
    cfg.global_batch_info.update(dp_size=1, batch_num_tokens=batch_num_tokens, global_batch_size=global_batch_size, loss_scale_factor=None)
    fn = get_policy_loss_fn(cfg.policy_loss.get("loss_mode", "vanilla"))
    pg, m = fn(old_log_prob=old_log_prob, log_prob=log_prob, advantages=advantages, response_mask=mask, loss_agg_mode=cfg.loss_agg_mode, config=cfg)
    loss, m = pg, {**m, "actor/pg_loss": pg.item()}
    if entropy is not None:
        ent = agg_loss(loss_mat=entropy, loss_mask=mask, loss_agg_mode=cfg.loss_agg_mode, **cfg.global_batch_info)
        loss = loss - entropy_coeff * ent
        m["actor/entropy"] = ent.item()
    if ref_log_prob is not None:
        kl = agg_loss(loss_mat=kl_penalty(log_prob, ref_log_prob, kl_type), loss_mask=mask, loss_agg_mode=cfg.loss_agg_mode, **cfg.global_batch_info)
        loss = loss + kl_coef * kl
        m["actor/kl_loss"] = kl.item()
    return loss, m


def update_actor(model, opt, ro: Rollout, old_lp, adv, cfg, ref_lp=None, kl_coef=0.0, entropy_coeff=0.0, micro: int = 4, grad_clip: float = 1.0):
    """一次 actor 更新：分 micro batch 前向 + 反向，梯度累加后裁剪、走一步。返回指标（按 token 数加权平均）。"""
    model.train()
    opt.zero_grad()
    N, B = ro.response_mask.sum(), len(ro)
    additive = ("actor/pg_loss", "actor/entropy", "actor/kl_loss")     # 已按整批归一化：各 micro batch 的值相加 = 整批的值
    out, w = {}, 0.0
    for s in range(0, B, micro):
        rows = slice(s, s + micro)
        lp, ent = logprobs_grad(model, ro, rows)
        loss, m = actor_loss(cfg, lp, old_lp[rows], adv[rows], ro.response_mask[rows], None if ref_lp is None else ref_lp[rows], ent,
                             kl_coef, entropy_coeff=entropy_coeff, batch_num_tokens=N, global_batch_size=B)
        loss.backward()
        k = ro.response_mask[rows].sum().item()
        for key, v in m.items():
            out[key] = out.get(key, 0.0) + (v if key in additive else v * k)
        w += k
    gn = float(torch.nn.utils.clip_grad_norm_(model.parameters(), grad_clip))
    opt.step()
    model.eval()
    out = {k: (v if k in additive else v / w) for k, v in out.items()}
    out["actor/grad_norm"] = gn
    return out


# ---------- 工具（第 10 课） ----------

AGENT_TOOLS = str(Path(__file__).with_name("agent_tools.py"))
AGENT_SYSTEM = ("You are a math expert. You are given a question and you need to solve it step by step. "
                "Use the `calculator` tool for arithmetic: call it, wait for the result, then continue. "
                "Put your final answer in the format of `#### <answer>`.")   # 改写自 examples/data_preprocess/gsm8k_tool_agent_loop.py 的 system prompt


def calculator_tool():
    """和 verl 训练时一样，用 load_function_tools_from_path 加载 agent_tools.py 里 @function_tool 注册的计算器（同一路径只执行一次）。"""
    from verl.tools.function_tool import load_function_tools_from_path
    return load_function_tools_from_path(AGENT_TOOLS)[0]


def tool_agent_parquet(split: str = "train") -> str:
    """多轮工具调用版的 verl 数据：多了 system prompt 和 agent_name=tool_agent（字段同 examples/data_preprocess/gsm8k_tool_agent_loop.py）。"""
    import pandas as pd
    p = Path(DATA_DIR) / f"verl_tool_{split}.parquet"
    if not p.exists():
        df = gsm8k(split)
        rows = []
        for i, (q, a) in enumerate(zip(df["question"], df["answer"])):
            r = to_verl_row(q, a, split, i)
            r["prompt"] = [{"role": "system", "content": AGENT_SYSTEM}, {"role": "user", "content": q}]
            r["agent_name"] = "tool_agent"
            rows.append(r)
        pd.DataFrame(rows).to_parquet(p)
    return str(p)


# ---------- 显示 ----------

def src(path: str, name: str | None = None, mark=(), title: str = "", lines: tuple[int, int] | None = None, max_lines: int = 120):
    """在格子里显示 verl 仓库里的真实源码。name 给函数名 / 类名（找 def name / class name 那一段），
    mark 里的字符串出现在哪一行就标亮哪一行。行号就是仓库里的真实行号。"""
    text = Path(path).read_text(encoding="utf-8").splitlines()
    if lines:
        a, b = lines[0] - 1, lines[1]
    else:
        a = next(i for i, l in enumerate(text) if re.match(rf"\s*(async\s+)?(def|class)\s+{re.escape(name)}\b", l))
        while a > 0 and text[a - 1].lstrip().startswith("@"):
            a -= 1
        indent = len(text[a]) - len(text[a].lstrip())
        b = a + 1
        while b < len(text) and (not text[b].strip() or len(text[b]) - len(text[b].lstrip()) > indent or text[b].strip().startswith(")")):
            b += 1
        b = min(b, a + max_lines)
    seg = text[a:b]
    marks = [a + 1 + i for i, l in enumerate(seg) if any(m in l for m in mark)]
    return ss.code("\n".join(seg), "python", title or f"{path}:{a + 1}", start=a + 1, mark=marks)


@contextmanager
def timer(timing: dict, name: str):
    """用法同 verl 的 marked_timer：with timer(t, "gen"): ...，耗时累加进 t[name]。"""
    if ss.device() == "mps":
        torch.mps.synchronize()
    t0 = time.time()
    yield
    if ss.device() == "mps":
        torch.mps.synchronize()
    timing[name] = timing.get(name, 0.0) + time.time() - t0


def short(text: str, n: int = 120, tail: bool = True) -> str:
    t = " ".join(text.split())
    return t if len(t) <= n else ("…" + t[-n:] if tail else t[:n] + "…")


def free():
    """释放 MPS 缓存（跑完一大批生成 / 训练后调用，避免后面的格子内存吃紧）。"""
    import gc
    gc.collect()
    if ss.device() == "mps":
        torch.mps.empty_cache()

# 6 真实产业级 AutoResearch：改写 PyTorch `train.py`、`results.tsv` 与噪声闸门
<!-- minutes: 20 -->
<!-- know: AutoResearch Keep/Discard, results.tsv 失败记忆, val_bpb, 评测噪声与假阳性, Crash 自动恢复 -->

`karpathy/autoresearch`（10 万+ Star）之所以引爆整个社区，是因为它直接作用在**真实的大模型预训练脚本 `train.py`** 上：给 Agent 一份 `program.md`、固定时间/步数预算、单一客观指标 `val_bpb`（验证集 bits-per-byte），以及 **`git commit`（Keep）/ `git checkout`（Discard / Crash）+ `results.tsv` 实验记忆表**。

这一课我们不做玩具启发式，而是把这套工业级闭环原汁原味搬到本机——用**小数据 + 迷你 PyTorch Transformer 语言模型（`train.py`，每轮约 1–2 秒）**在真实临时 Git 仓库里完整跑通 6 轮自主科研实验！

## 一、交互滑块：揭穿 AutoResearch 的「噪声假阳性」陷阱
在真实 ML 训练里，不同随机种子或小验证集会让 `val_bpb` 带上评估噪声 $\sigma$。如果只用朴素的 `if new < best: keep`，哪怕每次改动毫无用处（真实提升 = 0），只要碰巧向下抖动就会被 `git commit` 吃进主干——30 轮后表面曲线一路漂亮下降，实则全是噪音！拖动滑块对比朴素 Keep vs 统计显著性闸门（`best - new > 2σ/√m`）：

```python
import math, random

def noise_trap_sweep(sigma):
    rng = random.Random(2026)
    rounds = 30
    naive_best, gate_best = 2.00, 2.00  # 假设真实 val_bpb 恒为 2.00（越低越好）
    naive_keeps, gate_keeps = 0, 0
    naive_pts, gate_pts, true_pts = [(0, 2.00)], [(0, 2.00)], [(0, 2.00)]
    for t in range(1, rounds + 1):
        obs1 = 2.00 + rng.gauss(0, sigma)
        if obs1 < naive_best:
            naive_best = obs1
            naive_keeps += 1
        obs_m = sum(2.00 + rng.gauss(0, sigma) for _ in range(3)) / 3.0
        thr = 2.0 * sigma / math.sqrt(3)
        if obs_m < gate_best - thr:
            gate_best = obs_m
            gate_keeps += 1
        naive_pts.append((t, round(naive_best, 4)))
        gate_pts.append((t, round(gate_best, 4)))
        true_pts.append((t, 2.00))
    return ({
        "朴素 new<best（虚假下降！）": naive_pts,
        "统计闸门 (m=3, Δ>2σ/√m)": gate_pts,
        "真实 val_bpb（恒为 2.00）": true_pts,
    }, f"噪声 σ={sigma:.3f}：30 轮无效改动，朴素规则误提交 {naive_keeps} 次（虚降 {2.00-naive_best:.3f}），统计闸门误提交 {gate_keeps} 次")

ss.sweep(noise_trap_sweep, [0.005, 0.015, 0.03, 0.05, 0.08], param="val_bpb 噪声 σ",
         title="AutoResearch 隐形杀手：没有噪声门槛，随机抖动就会制造「虚假科研进步」", x="实验轮次", y="表面 val_bpb（越低越好）", start=0.03)
```

## 二、真跑 PyTorch `train.py` AutoResearch 闭环（含 `results.tsv` + Crash 自动恢复）
我们在本机临时目录建一个真实的 Git 仓库，放入固定数据切分（真实 Python 源码语料，分 `train` / `val` 互不重叠）和一个 **PyTorch 迷你 GPT 语言模型 `train.py`**（每轮固定训 45 步，严格评测 `val_bpb = val_loss / ln(2)`）：
- **R0 基线**：Post-LayerNorm + ReLU + 固定学习率；
- **R1 架构升级**：换成现代 LLM 标配 **Pre-RMSNorm + SiLU**；
- **R2 崩溃测试（Crash）**：故意引入矩阵维度写错的 Bug，验证 `status=crash` 自动回滚并记录报错进 `results.tsv`；
- **R3 激进学习率（Discard）**：把学习率拉到 `0.08` 导致发散，自动 `git checkout` 丢弃；
- **R4 优化器升级**：加入 **Cosine Annealing + Linear Warmup + Weight Decay**；
- **R5 参数共享 + 梯度裁剪**：引入 **Weight Tying（Embedding 与 LM Head 共享权重）+ Grad Clip**。

```python
import ast, math, pathlib, subprocess, sys, tempfile, time

tmp = pathlib.Path(tempfile.mkdtemp(prefix="autoresearch_pt_"))
train_py = tmp / "train.py"
results_tsv = tmp / "results.tsv"

# 共享框架头：固定真实 Python 代码语料与固定 45 步算力预算，只允许改动模型架构与优化器段
CORPUS = (
    "def attention(q, k, v, mask=None):\n    scores = q @ k.transpose(-2, -1) / math.sqrt(q.size(-1))\n"
    "    if mask is not None:\n        scores = scores.masked_fill(mask == 0, -1e9)\n"
    "    return torch.softmax(scores, dim=-1) @ v\n\n"
    "class RMSNorm(nn.Module):\n    def __init__(self, d, eps=1e-6):\n        super().__init__()\n"
    "        self.w = nn.Parameter(torch.ones(d)); self.eps = eps\n"
    "    def forward(self, x):\n        return x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * self.w\n\n"
    "def grpo_advantage(rewards):\n    mean = rewards.mean(); std = rewards.std() + 1e-6\n    return (rewards - mean) / std\n\n"
) * 18

(tmp / "corpus.txt").write_text(CORPUS, encoding="utf-8")

def make_train_py(norm="ln", act="relu", lr=3e-3, cosine=False, tie=False, bug=False):
    norm_cls = "nn.LayerNorm(D)" if norm == "ln" else "RMSNorm(D)"
    act_fn = "F.relu" if act == "relu" else "F.silu"
    bad_line = "        x = x + torch.zeros(1, 999)  # 故意制造 shape mismatch crash\n" if bug else ""
    sched_line = (
        "    lr_t = LR * (step / 8 if step < 8 else 0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * (step - 8) / max(1, STEPS - 8))))\n"
        "    for g in opt.param_groups: g['lr'] = lr_t\n"
    ) if cosine else ""
    tie_line = "        self.head.weight = self.emb.weight\n" if tie else ""
    wd = 0.05 if cosine else 0.0
    return f"""import math, pathlib, time, torch, torch.nn as nn, torch.nn.functional as F
torch.manual_seed(42)
text = pathlib.Path("corpus.txt").read_text(encoding="utf-8")
chars = sorted(set(text)); stoi = {{c: i for i, c in enumerate(chars)}}; V = len(chars)
data = torch.tensor([stoi[c] for c in text], dtype=torch.long)
n = int(len(data) * 0.85); tr_data, va_data = data[:n], data[n:]
D, T, B, STEPS, LR = 48, 32, 24, 45, {lr}

class RMSNorm(nn.Module):
    def __init__(self, d, eps=1e-6):
        super().__init__(); self.w = nn.Parameter(torch.ones(d)); self.eps = eps
    def forward(self, x): return x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * self.w

class TinyLM(nn.Module):
    def __init__(self):
        super().__init__()
        self.emb = nn.Embedding(V, D); self.pos = nn.Embedding(T, D)
        self.n1 = {norm_cls}; self.qkv = nn.Linear(D, 3 * D); self.proj = nn.Linear(D, D)
        self.n2 = {norm_cls}; self.fc1 = nn.Linear(D, 3 * D); self.fc2 = nn.Linear(3 * D, D)
        self.nf = {norm_cls}; self.head = nn.Linear(D, V, bias=False)
{tie_line}        self.register_buffer("mask", torch.tril(torch.ones(T, T)).view(1, T, T))
    def forward(self, idx):
        B0, T0 = idx.shape
        x = self.emb(idx) + self.pos(torch.arange(T0))
{bad_line}        h = self.n1(x); q, k, v = self.qkv(h).chunk(3, dim=-1)
        att = (q @ k.transpose(-2, -1)) / math.sqrt(D)
        att = att.masked_fill(self.mask[:, :T0, :T0] == 0, -1e9)
        x = x + self.proj(F.softmax(att, dim=-1) @ v)
        h2 = self.n2(x); x = x + self.fc2({act_fn}(self.fc1(h2)))
        return self.head(self.nf(x))

def batch(src, seed):
    g = torch.Generator().manual_seed(seed)
    ix = torch.randint(0, len(src) - T - 1, (B,), generator=g)
    return torch.stack([src[i:i+T] for i in ix]), torch.stack([src[i+1:i+T+1] for i in ix])

t0 = time.perf_counter()
m = TinyLM(); opt = torch.optim.AdamW(m.parameters(), lr=LR, weight_decay={wd})
for step in range(1, STEPS + 1):
{sched_line}    xb, yb = batch(tr_data, step)
    loss = F.cross_entropy(m(xb).view(-1, V), yb.view(-1))
    opt.zero_grad(); loss.backward()
    torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0)
    opt.step()
m.eval()
with torch.no_grad():
    vx, vy = batch(va_data, 999)
    val_bpb = F.cross_entropy(m(vx).view(-1, V), vy.view(-1)).item() / math.log(2)
print(f"VAL_BPB={{val_bpb:.5f}} TIME={{time.perf_counter()-t0:.2f}}")
"""

def git(*args):
    return subprocess.check_output(["git", *args], cwd=tmp, text=True, stderr=subprocess.DEVNULL).strip()

def run_train_py():
    code = train_py.read_text(encoding="utf-8")
    nodes = sum(1 for _ in ast.walk(ast.parse(code)))
    p = subprocess.run([sys.executable, "train.py"], cwd=tmp, capture_output=True, text=True, timeout=20)
    if p.returncode != 0:
        err = (p.stderr.strip().splitlines() or ["unknown error"])[-1]
        return None, 0.0, nodes, err
    out = p.stdout.strip().splitlines()[-1]
    kv = dict(tok.split("=") for tok in out.split())
    return float(kv["VAL_BPB"]), float(kv["TIME"]), nodes, ""

EXPS = [
    ("R1: 换 Pre-RMSNorm + SiLU", make_train_py(norm="rms", act="silu", lr=3e-3)),
    ("R2: 故意引入维度 Bug（测 Crash 恢复）", make_train_py(norm="rms", act="silu", lr=3e-3, bug=True)),
    ("R3: 激进学习率 lr=0.08（测 Discard）", make_train_py(norm="rms", act="silu", lr=0.08)),
    ("R4: Cosine Warmup + Weight Decay + lr=6e-3", make_train_py(norm="rms", act="silu", lr=6e-3, cosine=True)),
    ("R5: 叠加 Weight Tying（共享词表头）", make_train_py(norm="rms", act="silu", lr=6e-3, cosine=True, tie=True)),
]

git("init"); git("config", "user.email", "auto@local"); git("config", "user.name", "AutoResearch")
train_py.write_text(make_train_py(), encoding="utf-8")
git("add", "train.py", "corpus.txt"); git("commit", "-m", "R0: baseline LayerNorm+ReLU")
bpb0, dt0, nd0, _ = run_train_py()
best_bpb = bpb0
tsv_lines = ["commit\tval_bpb\ttime_s\tast\tstatus\tdescription", f"{git('rev-parse','--short','HEAD')}\t{bpb0:.5f}\t{dt0:.2f}\t{nd0}\tkeep\tR0: baseline LayerNorm+ReLU"]
rows = [["R0: baseline", f"{bpb0:.4f}", f"{dt0:.2f}s", nd0, "✓ KEEP (基线)", "—"]]
bpb_pts = [(0, round(bpb0, 4))]

for step, (desc, code) in enumerate(EXPS, 1):
    train_py.write_text(code, encoding="utf-8")
    bpb, dt, nd, err = run_train_py()
    if bpb is None:
        git("checkout", "--", "train.py")
        status, note = "✗ CRASH (回滚)", err[:55]
        tsv_lines.append(f"-------\t0.00000\t{dt:.2f}\t{nd}\tcrash\t{desc} | {err[:40]}")
    elif bpb < best_bpb - 0.005:
        best_bpb = bpb
        git("add", "train.py"); git("commit", "-m", f"{desc} (val_bpb={bpb:.4f})")
        status, note = "✓ KEEP (commit)", f"下降 {bpb - bpb_pts[-1][1]:+.4f}"
        tsv_lines.append(f"{git('rev-parse','--short','HEAD')}\t{bpb:.5f}\t{dt:.2f}\t{nd}\tkeep\t{desc}")
    else:
        git("checkout", "--", "train.py")
        status, note = "✗ DISCARD (回滚)", f"未优于 {best_bpb:.4f}"
        tsv_lines.append(f"-------\t{bpb:.5f}\t{dt:.2f}\t{nd}\tdiscard\t{desc}")
    bpb_pts.append((step, round(best_bpb, 4)))
    rows.append([desc, f"{bpb:.4f}" if bpb else "CRASH", f"{dt:.2f}s", nd, status, note])

results_tsv.write_text("\n".join(tsv_lines) + "\n", encoding="utf-8")
ss.table(rows, cols=["实验假设", "本次 val_bpb", "耗时", "AST", "决策", "说明"], title="真实 PyTorch TinyLM AutoResearch（固定 45 步预算）")
ss.line({"主干最佳 val_bpb（越低越好）": bpb_pts}, title="AutoResearch 验证集 bits-per-byte 阶梯下降曲线", x="实验轮次", y="val_bpb")
ss.code(results_tsv.read_text(encoding="utf-8"), lang="text", title="自动维护的 results.tsv（含 keep / discard / crash 失败记忆）")
```

注意看 `results.tsv`：它忠实记录了每一次 `keep`、`discard` 和 `crash`（含报错尾行），而 `git log` 里只留下真正让 `val_bpb` 下降的优胜提交！

## 三、可选实跑：让本机 Claude 读 `results.tsv` + `train.py` 提出 R6
这一格完整模拟 Karpathy AutoResearch 的真实工作流：把 `results.tsv`（避免重踩 R2/R3 死胡同）和当前最佳 `train.py` 一起交给本机 Claude，让它自主提出一个全新的 PyTorch 架构/优化器改进并自动 Keep/Discard：

```python optional
import re
fence = "`" * 3
prompt = (
    f"你是 AutoResearch 研究员，目标是把 `train.py` 的 `val_bpb` 降到 {best_bpb:.4f} 以下（保持 STEPS=45 和数据切分不变）。\n"
    f"历史实验记录 results.tsv：\n{fence}text\n{results_tsv.read_text(encoding='utf-8')}{fence}\n"
    f"当前最佳 train.py：\n{fence}python\n{train_py.read_text(encoding='utf-8')}{fence}\n"
    f"请提出一个还没试过的改动（如多头注意力、残差缩放、Muon/AdamW beta2 调整、SwiGLU 门控等），输出完整 {fence}python 代码块。"
)
reply = ss.llm(prompt)
m = re.search(rf"{fence}(?:python)?\n(.*?){fence}", reply, re.S)
if m:
    train_py.write_text(m.group(1), encoding="utf-8")
    bpb6, dt6, nd6, err6 = run_train_py()
    if bpb6 is not None and bpb6 < best_bpb - 0.005:
        git("add", "train.py"); git("commit", "-m", f"R6: Claude proposal (val_bpb={bpb6:.4f})")
        dec = "✓ KEEP"
    else:
        git("checkout", "--", "train.py")
        dec = f"✗ {'CRASH: ' + err6[:40] if bpb6 is None else 'DISCARD'}"
    ss.kv({"Claude R6 val_bpb": f"{bpb6:.4f}" if bpb6 else "CRASH", "原最佳": f"{best_bpb:.4f}", "耗时": f"{dt6:.2f}s", "决策": dec}, title="Claude 读 results.tsv 自主科研 R6")
```

## 读图要点
```python
ss.table([
    ["固定算力预算 + 单一 val_bpb", "不同架构/超参改动在同一把尺子上公平比拼", "防止靠偷偷加步数刷低 loss"],
    ["results.tsv 记录 discard/crash", "提议者能看见历史死胡同，不反复踩同一个坑", "比只看 git log 多保留了关键的负样本记忆"],
    ["统计闸门 Δ > 2σ/√m", "过滤随机种子抖动导致的假阳性 commit", "小验证集与高噪声任务必配"],
], cols=["AutoResearch 原语", "作用", "产业落地守则"], title="第 6 课速记：真实 ML AutoResearch 闭环")
```

> 思考：在上面的 `train.py` 实验里，如果我们允许 Agent 自由修改 `train.py` 的任意行，它可能会偷偷把 `STEPS = 45` 改成 `STEPS = 200`，或者把 `va_data` 混进 `tr_data` 来作弊刷低 `val_bpb`。在真实产业级 AutoResearch 系统里，代码结构应该怎么拆分才能彻底杜绝这类作弊？

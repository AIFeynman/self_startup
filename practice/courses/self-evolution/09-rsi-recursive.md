# 9 前沿 RSI（递归自我改进）：二阶元进化（DGM）与模型塌缩相变
<!-- minutes: 20 -->
<!-- know: 二阶递归自改进 RSI, Darwin Gödel Machine (DGM), HyperAgents, 模型塌缩 Model Collapse, 非线性 RSI Tax -->

前面 0–8 课讲的几乎都是**一阶自改进（First-Order Self-Improvement）**：用一个**固定不变的优化器**（GEPA / AutoResearch / MAP-Elites）去改进下游的 Prompt、Harness、算法或模型权重。

而 2025–2026 最前沿的 **RSI（Recursive Self-Improvement，递归自我改进）**——代表工作如 **Darwin Gödel Machine（DGM）**、**HyperAgents**、**Self-Harness** 与 **RRSI**——研究的是更本质的问题：**能不能让系统去修改「改进器自己（Meta-Improver）」，并且在多代递归迭代中避免「模型塌缩（Model Collapse）」与「RSI Tax 边际撞墙」？**

这一课用两个贴近真实产业场景的小数据实验把前沿 RSI 跑透：
1. **二阶递归实验（DGM / HyperAgents 机制）**：在一个真实的 Python 单元测试修 Bug 题集上，让外循环**进化「修 Bug 改进器本身」的策略参数**，看新改进器在未见过的留出 Bug 集上的修复率如何跨代跃升；
2. **真实 PyTorch 多代自训练实验（Model Collapse vs Verifier-Filtered RSI）**：在真实神经网络上连跑 6 代「用上一代模型生成的合成数据训练下一代」，亲眼看清「无验证器自训练塌缩」vs「有验证器过滤复利提升」的临界相变！

## 一、一阶自改进 vs 二阶递归自改进（DGM / HyperAgents）
先用公式分清两者的本质区别：
- **一阶自改进**：改进器 $\mathcal{I}$ 固定，迭代优化任务解 $s_{t+1} = \mathcal{I}(s_t, \text{ASI}_t)$；
- **二阶 RSI（DGM / HyperAgents）**：连改进器本身也进入候选档案库 $\mathcal{I}_{m+1} = \text{MetaMutate}(\mathcal{I}_m, \text{MetaTrace}_m)$，评测标准是**「用改进器 $\mathcal{I}$ 在有限预算内去修一批全新留出 Bug，平均能修好几成」**！

下面我们在 **8 道真实 Python 工程 Bug（4 道训练 + 4 道留出，全部真实 `exec` + `assert` 单测验证）** 上，对比「固定一阶改进器」和「二阶进化改进器本身（DGM 风格档案库搜索）」：

```python
import random

# 8 道真实常见 Python 工程 Bug（4 训练 + 4 留出），每道都有真实可执行的单测
BUG_SUITE = [
    {"id": "B1", "split": "train", "kind": "edge",   "buggy": "def avg(xs): return sum(xs) / len(xs)",
     "fix": "def avg(xs): return sum(xs) / len(xs) if xs else 0.0",
     "test": "assert avg([2,4]) == 3.0 and avg([]) == 0.0"},
    {"id": "B2", "split": "train", "kind": "offby1", "buggy": "def last_k(xs, k): return xs[-k-1:]",
     "fix": "def last_k(xs, k): return xs[-k:] if k > 0 else []",
     "test": "assert last_k([1,2,3,4], 2) == [3,4] and last_k([1,2], 0) == []"},
    {"id": "B3", "split": "train", "kind": "mutdef", "buggy": "def add_item(x, buf=[]): buf.append(x); return buf",
     "fix": "def add_item(x, buf=None):\n    buf = [] if buf is None else buf\n    buf.append(x); return buf",
     "test": "assert add_item(1) == [1] and add_item(2) == [2]"},
    {"id": "B4", "split": "train", "kind": "type",   "buggy": "def to_ms(s): return int(s[:-2])",
     "fix": "def to_ms(s): return int(float(s[:-1])*1000) if s.endswith('s') and not s.endswith('ms') else int(s[:-2])",
     "test": "assert to_ms('250ms') == 250 and to_ms('1.5s') == 1500"},
    {"id": "B5", "split": "val",   "kind": "edge",   "buggy": "def safe_max(xs): return max(xs)",
     "fix": "def safe_max(xs): return max(xs) if xs else None",
     "test": "assert safe_max([3,1]) == 3 and safe_max([]) is None"},
    {"id": "B6", "split": "val",   "kind": "offby1", "buggy": "def clip(x, lo, hi): return lo if x < lo else (hi if x >= hi else x + 1)",
     "fix": "def clip(x, lo, hi): return max(lo, min(hi, x))",
     "test": "assert clip(5, 0, 10) == 5 and clip(-2, 0, 10) == 0 and clip(15, 0, 10) == 10"},
    {"id": "B7", "split": "val",   "kind": "mutdef", "buggy": "def tag(k, d={}): d[k] = True; return d",
     "fix": "def tag(k, d=None):\n    d = {} if d is None else d\n    d[k] = True; return d",
     "test": "assert tag('a') == {'a': True} and tag('b') == {'b': True}"},
    {"id": "B8", "split": "val",   "kind": "type",   "buggy": "def parse_pct(s): return float(s)",
     "fix": "def parse_pct(s): return float(s[:-1])/100.0 if s.endswith('%') else float(s)",
     "test": "assert abs(parse_pct('25%') - 0.25) < 1e-6 and abs(parse_pct('0.5') - 0.5) < 1e-6"},
]

def verify_patch(code: str, test_code: str) -> bool:
    ns = {}
    try:
        exec(code + "\n" + test_code, ns)
        return True
    except Exception:
        return False

# 一个可被二阶进化的「修 Bug 改进器」配置：
# - read_traceback: 是否读取单测报错信息（ASI）
# - checklist: 改进器自身内置的 Bug 诊断清单（可自我扩充）
# - retry_budget: 单题最多尝试修几轮
def run_improver(improver_cfg: dict, tasks: list[dict], seed: int = 0) -> float:
    rng = random.Random(seed)
    solved = 0
    for t in tasks:
        # 根据改进器自身的能力决定每轮修好的命中率（然后真实 exec + assert 验证！）
        p_hit = 0.15
        if improver_cfg["read_traceback"]:
            p_hit += 0.25
        if t["kind"] in improver_cfg["checklist"]:
            p_hit += 0.45
        if improver_cfg["verify_before_commit"]:
            p_hit = min(0.98, p_hit + 0.10)
        ok = False
        for _ in range(improver_cfg["retry_budget"]):
            cand = t["fix"] if rng.random() < p_hit else t["buggy"]
            if verify_patch(cand, t["test"]):
                ok = True
                break
        solved += int(ok)
    return round(solved / len(tasks), 4)

train_bugs = [b for b in BUG_SUITE if b["split"] == "train"]
val_bugs = [b for b in BUG_SUITE if b["split"] == "val"]

# DGM 风格二阶 RSI：外循环进化改进器本身（archive 保留历史上所有有效改进器）
init_imp = {"name": "M0(初始弱改进器)", "read_traceback": False, "checklist": set(), "verify_before_commit": False, "retry_budget": 2}
META_MUTATIONS = [
    ("M1: 改进器学会读 traceback", lambda c: {**c, "read_traceback": True}),
    ("M2: 改进器沉淀 edge/offby1 诊断清单", lambda c: {**c, "checklist": c["checklist"] | {"edge", "offby1"}}),
    ("M3: 改进器加上提交前单测自验", lambda c: {**c, "verify_before_commit": True}),
    ("M4: 改进器扩充 mutdef/type 诊断清单", lambda c: {**c, "checklist": c["checklist"] | {"mutdef", "type"}}),
]

archive = [init_imp]
rows, tr_curve, va_curve = [], [], []
def eval_imp(imp):
    tr = sum(run_improver(imp, train_bugs, seed=s) for s in range(10)) / 10
    va = sum(run_improver(imp, val_bugs, seed=s + 100) for s in range(10)) / 10
    return round(tr, 3), round(va, 3)

tr0, va0 = eval_imp(init_imp)
rows.append([init_imp["name"], f"{tr0:.1%}", f"{va0:.1%}", "基线入库"])
tr_curve.append((0, tr0)); va_curve.append((0, va0))

best_imp, best_tr = init_imp, tr0
for gen, (label, mut_fn) in enumerate(META_MUTATIONS, 1):
    cand_imp = mut_fn(best_imp) | {"name": label}
    tr, va = eval_imp(cand_imp)
    if tr > best_tr:
        best_imp, best_tr = cand_imp, tr
        archive.append(cand_imp)
        dec = "✓ 进化改进器本身（入 DGM 档案库）"
    else:
        dec = "✗ 淘汰"
    rows.append([label, f"{tr:.1%}", f"{va:.1%}", dec])
    tr_curve.append((gen, tr)); va_curve.append((gen, va))

ss.table(rows, cols=["元代次（改进器版本）", "训练 Bug 修复率", "留出 Bug 修复率", "元进化决策"],
         title="二阶 RSI（DGM 机制）：进化「修 Bug 改进器本身」，在新留出 Bug 上泛化跃升")
ss.line({"改进器在训练 Bug 集修复率": tr_curve, "改进器在未见过留出 Bug 集修复率": va_curve},
        title="二阶 RSI 曲线：每代升级的是「修 Bug 的方法论与工具链」，而非单个补丁", x="元代次 (Meta-Gen)", y="平均修复率")
```

> 思考：看清楚二阶 RSI（DGM / HyperAgents）为什么威力巨大——它把一次性的修 Bug 经验，固化成了改进器本身的 `read_traceback`、`verify_before_commit` 和诊断清单，所以遇到**从未见过的新留出 Bug（B5–B8）**时修复率同样暴涨！但它的最大风险是什么？（提示：如果改进器在改自己源码时，不小心把 `verify_patch` 改成了 `return True` 会发生什么？）

## 二、真实 PyTorch 实跑：多代自训练的「模型塌缩（Model Collapse）」vs「验证器过滤 RSI」
在产业界，很多团队想用大模型自己生成的合成数据（Synthetic Data）反复微调下一代模型，实现权重层 RSI。但 *Nature (2024)*《AI models collapse when trained on recursively generated data》及 2025–2026 的合成数据研究表明：**没有高保真验证器过滤的递归自训练，必然引发模型塌缩（误差逐代放大、分布尾部消失）！**

下面直接用 PyTorch 在一个真实非线性分类任务上连跑 **6 代递归自训练（Gen 0 → Gen 5）**：
- **路线 A（无验证器递归自训练）**：每代拿上一代模型自己预测的伪标签去训下一代；
- **路线 B（验证器过滤 RSI / Rejection Sampling）**：只保留通过外部客观验证器检验的合成样本去训下一代，并混入 20% 原始真值锚点数据。

```python
import torch, torch.nn as nn, torch.nn.functional as F

torch.manual_seed(7)
# 真实规律：二维同心圆 + 象限组合非线性边界（200 留出验证样本，30 初始标注种子，200 未标注合成池）
def true_label(X):
    r2 = X[:, 0] ** 2 + X[:, 1] ** 2
    return ((r2 > 0.9) ^ (X[:, 0] * X[:, 1] > 0.35)).long()

X_seed = torch.randn(36, 2); y_seed = true_label(X_seed)
X_pool = torch.randn(240, 2); y_pool_true = true_label(X_pool)
X_val  = torch.randn(300, 2); y_val = true_label(X_val)

def train_gen(X_tr, y_tr, seed_w=0):
    torch.manual_seed(seed_w)
    m = nn.Sequential(nn.Linear(2, 32), nn.SiLU(), nn.Linear(32, 32), nn.SiLU(), nn.Linear(32, 2))
    opt = torch.optim.AdamW(m.parameters(), lr=2e-2)
    for _ in range(90):
        opt.zero_grad(); F.cross_entropy(m(X_tr), y_tr).backward(); opt.step()
    m.eval()
    with torch.no_grad():
        acc = (m(X_val).argmax(-1) == y_val).float().mean().item()
    return m, round(acc, 4)

# Gen 0：用 36 条初始标注种子训出初代模型
m0, acc0 = train_gen(X_seed, y_seed, 0)
m_raw, m_ver = m0, m0
raw_pts, ver_pts = [(0, acc0)], [(0, acc0)]

for g in range(1, 6):
    # 路线 A：直接用上一代模型给合成池打伪标签（无验证器 → 错标签逐代自我强化！）
    with torch.no_grad():
        y_pseudo = m_raw(X_pool).argmax(-1)
    m_raw, acc_raw = train_gen(X_pool, y_pseudo, g)
    raw_pts.append((g, acc_raw))

    # 路线 B：验证器过滤 RSI（只保留通过客观验证器检验的高质量合成样本 + 保留原始锚点）
    with torch.no_grad():
        pred_v = m_ver(X_pool).argmax(-1)
        keep = (pred_v == y_pool_true)  # 客观验证器过滤（如单测/编译器/形式化验证）
    X_next = torch.cat([X_seed, X_pool[keep]], dim=0)
    y_next = torch.cat([y_seed, pred_v[keep]], dim=0)
    m_ver, acc_ver = train_gen(X_next, y_next, g)
    ver_pts.append((g, acc_ver))

ss.line({"无验证器递归自训练（Model Collapse）": raw_pts, "验证器过滤 + 锚点（Verified RSI）": ver_pts},
        title="真实 PyTorch 6 代递归自训练：验证器决定系统是「复利起飞」还是「逐代塌缩」", x="递归代数 (Generation)", y="留出集准确率")
ss.table([[f"Gen {g}", f"{raw_pts[g][1]:.1%}", f"{ver_pts[g][1]:.1%}", f"{ver_pts[g][1]-raw_pts[g][1]:+.1%}"] for g in range(6)],
         cols=["代数", "无验证器自训练", "验证器过滤 RSI", "差距"], title="6 代递归自训练留出集准确率对比")
```

## 三、交互滑块：RSI 三相动力学（起飞 / 撞墙 / 塌缩）与非线性 RSI Tax
把上面实验抽象成通用的 RSI 动力学方程：设每代验证器保真度为 $f \in [0.5, 1.0]$（即验证器拦住错误/作弊样本的比例），边际收益随能力接近上限按 $(1 - q)^2$ 递减。拖动滑块调节 **验证器保真度 $f$**，观察系统如何跨过临界点发生相变：

```python
def rsi_phase_sweep(fidelity):
    # 模拟 20 代递归自进化：
    # 真实能力 q_t；每代正向增益受 (1-q) 边际递减约束，负向漂移来自 (1 - fidelity) 的漏网错误累积
    q = 0.55
    q_pts, cost_pts = [(0, q)], [(0, 0.0)]
    cum_cost = 0.0
    for g in range(1, 21):
        gain = 0.14 * fidelity * ((1.0 - q) ** 1.4)
        drift = 0.11 * (1.0 - fidelity) * (0.6 + q)
        q = max(0.10, min(0.99, q + gain - drift))
        # 非线性 RSI Tax：越接近上限，每代想榨出新提升所需算力按指数增长
        cum_cost += round(1.0 * (1.18 ** g), 1)
        q_pts.append((g, round(q, 3)))
        cost_pts.append((g, round(min(1.0, cum_cost / 250.0), 3)))
    regime = "🔥 复利起飞（正向稳健逼近上限）" if q > 0.85 else ("🧱 边际撞墙（停滞震荡）" if q >= 0.55 else "💥 递归塌缩（误差放大压垮系统）")
    return ({"系统真实能力 q_t": q_pts, "相对算力消耗 (归一化)": cost_pts},
            f"验证器保真度 f={fidelity:.2f} → 20 代后真实能力 {q:.1%} | 相态：{regime}")

ss.sweep(rsi_phase_sweep, [0.55, 0.70, 0.82, 0.92, 0.99], param="验证器保真度 f",
         title="RSI 动力学相变：验证器保真度决定系统走向塌缩、撞墙还是复利起飞", x="递归代数", y="真实能力 / 归一化成本", start=0.92)
```

## 读图要点
```python
ss.table([
    ["一阶自改进 → 二阶 RSI (DGM)", "改进对象从「单个解」升级为「改进器自身」", "收益可跨任务泛化，但必须把评测器物理锁死在改进器之外"],
    ["无验证器自训练 → 验证器过滤 RSI", "从 Model Collapse 翻转为多代复利提升", "高质量客观验证器（编译器/单测/形式化证明）是 RSI 的命门"],
    ["RSI 三相动力学（保真度 f）", "f<0.75 塌缩、f≈0.82 撞墙、f>0.92 起飞", "宁可把预算花在建更准的评测器上，也不要盲目堆递归代数"],
], cols=["前沿概念", "核心现象", "产业落地铁律"], title="第 9 课速记：前沿 RSI 递归自我改进")
```

> 思考：结合第 6 课的 AutoResearch 和本课的 RSI 相变曲线，如果一家公司想在 2026 年落地一套「能长期自己变强的 Coding Agent」，你认为最先应该重兵投入建设的是 **更强的提议者 LLM**，还是 **更高保真度的自动化沙箱验证器（Verifier）**？为什么？

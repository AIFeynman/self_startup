# 8 模型权重层自进化（AZR / SEAL）、防作弊红队与 RSI 成本账
<!-- minutes: 18 -->
<!-- know: Absolute Zero (AZR), SEAL 自适应微调, Reward Hacking 防作弊, RSI Tax 进化成本账 -->

前面 7 课进化的是 Prompt、Skill、Harness 与外部算法代码；这一课进入最深的一层——**Layer 3：模型权重本身的自进化**，并把所有自进化系统上线前必须过的两道硬闸门（**防 Reward Hacking** 与 **RSI 成本账**）全部用可执行代码跑透。

## 一、手写微型 Absolute Zero Reasoner（AZR）自博弈闭环
**Absolute Zero Reasoner（AZR，2025）** 做了一件惊艳的事：**零人类标注数据**，同一个模型同时扮演两个角色：
- **Proposer（出题者）**：提出一个可执行的 Python 推理题（给定输入 `x` 和程序 `f`，猜输出 `y` 或反推输入 `x`）；
- **Solver（解题者）**：独立尝试求解 $G$ 次，Python 沙箱充当 100% 确定性的验证器；
- **奖励耦合**：Solver 的奖励是答题正确率 $p$（用 GRPO 组内相对优势更新）；Proposer 的奖励是：
  $$r_{\text{prop}}(p) = \begin{cases} 0 & p \in \{0, 1\} \\ 1 - 2\left|p - 0.5\right| & 0 < p < 1 \end{cases}$$

为什么这个公式会自动演化出**自适应课程表（Auto-Curriculum）**？下面手写一个 25 轮的微型 AZR 自博弈循环，同时追踪 Solver 能力 `skill`、Proposer 出题难度 `diff` 与组内有效梯度率：

```python
import math, random

def sigmoid(z): return 1.0 / (1.0 + math.exp(-max(-20, min(20, z))))
def prop_reward(p): return 0.0 if (p <= 0.0 or p >= 1.0) else 1.0 - 2.0 * abs(p - 0.5)

rng = random.Random(2026)
skill = 1.0         # Solver 初始推理能力
diff_mu = 1.0       # Proposer 当前出题难度均值
G = 6               # 每道题 Solver 采样 G=6 次（GRPO）

skill_pts, diff_pts, valid_pts = [(0, skill)], [(0, diff_mu)], [(0, 1.0)]
for step in range(1, 26):
    # Proposer 采样 4 个候选难度，选出 Proposer 奖励最高的方向更新出题难度
    best_d, best_pr = diff_mu, -1.0
    valid_groups = 0
    for _ in range(4):
        d = max(0.2, diff_mu + rng.gauss(0, 0.45))
        true_p = sigmoid(2.2 * (skill - d))
        # Solver 采样 G 次，沙箱客观判分
        hits = [1 if rng.random() < true_p else 0 for _ in range(G)]
        emp_p = sum(hits) / G
        pr = prop_reward(emp_p)
        if 0 < emp_p < 1:
            valid_groups += 1
            # 只有非退化组才有 GRPO 有效梯度，推动 Solver 能力提升！
            skill += 0.08 * (1.0 - emp_p)
        if pr > best_pr:
            best_pr, best_d = pr, d
    # Proposer 往高奖励难度平滑移动
    diff_mu = 0.6 * diff_mu + 0.4 * best_d
    skill_pts.append((step, round(skill, 3)))
    diff_pts.append((step, round(diff_mu, 3)))
    valid_pts.append((step, round(valid_groups / 4.0, 2)))

ss.line({"Solver 能力 (skill)": skill_pts, "Proposer 出题难度 (diff)": diff_pts},
        title="手写 AZR 自博弈闭环：出题难度紧紧咬住 Solver 能力螺旋上升（零外部数据）", x="自博弈轮次", y="能力 / 难度")
```

看两条曲线如何**螺旋咬合上升**：一旦 Solver 变强，旧难度 $p \to 1$ 导致 Proposer 奖励跌回 0，逼着 Proposer 自动调高难度；新难度又给 Solver 制造出 $p \approx 0.5$ 的高方差非退化组，让 GRPO 梯度持续满血！

## 二、SEAL（Self-Adapting LLMs）双层优化原理与 PyTorch 微型实跑
MIT 的 **SEAL（2025）** 解决的是「模型拿到新文档/新任务时，如何**自己给自己造微调数据并更新权重**」：
- **内循环（Inner Loop）**：给定上下文 $c$，模型先按策略 $\pi_\theta$ 生成一份**自编辑（Self-Edit）**——把原始资料改写成高质量问答/推理样本 + 学习率，再做几步 LoRA/SFT 梯度下降得到临时新权重 $\theta' = \theta - \eta \nabla_\theta \mathcal{L}_{\text{SFT}}(\text{SelfEdit})$；
- **外循环（Outer Loop）**：拿更新后的临时模型 $\theta'$ 去考**留出测试题**，把留出得分作为 RL 奖励返还给原始策略 $\pi_\theta$，从而学会「怎么给自己出最好的教材」！

下面用 PyTorch 跑一个极简双层对比：同样更新 15 步，比较「直接背原始噪声文本」vs「用高质量 Self-Edit 重构样本微调」在留出集上的泛化损失：

```python
import torch
import torch.nn as nn

torch.manual_seed(42)
# 真实规律：y = 2*x1 - 3*x2 + 1
X_val = torch.randn(40, 2)
y_val = 2.0 * X_val[:, 0] - 3.0 * X_val[:, 1] + 1.0

# 两种「自编辑教材」：A=低质量（直接照抄带强噪声/偏置的原文）；B=高质量 Self-Edit（提炼出干净覆盖多象限的样本）
X_raw = torch.randn(12, 2) * 0.4 + 1.5
y_raw = 2.0 * X_raw[:, 0] - 3.0 * X_raw[:, 1] + 1.0 + torch.randn(12) * 1.2

X_edit = torch.randn(12, 2) * 1.2
y_edit = 2.0 * X_edit[:, 0] - 3.0 * X_edit[:, 1] + 1.0 + torch.randn(12) * 0.08

def inner_adapt(X_tr, y_tr, lr=0.15, steps=15):
    torch.manual_seed(0)
    model = nn.Linear(2, 1)
    opt = torch.optim.SGD(model.parameters(), lr=lr)
    val_curve = []
    for s in range(steps + 1):
        with torch.no_grad():
            vl = ((model(X_val).squeeze(-1) - y_val) ** 2).mean().item()
            val_curve.append((s, round(vl, 4)))
        if s < steps:
            opt.zero_grad()
            loss = ((model(X_tr).squeeze(-1) - y_tr) ** 2).mean()
            loss.backward()
            opt.step()
    return val_curve, -val_curve[-1][1]  # 外循环 RL 奖励 = -最终留出 MSE

c_raw, r_raw = inner_adapt(X_raw, y_raw)
c_edit, r_edit = inner_adapt(X_edit, y_edit)
ss.line({"低质量原文直接微调 (留出 MSE)": c_raw, "高质量 Self-Edit 微调 (留出 MSE)": c_edit},
        title="SEAL 双层优化直觉：外循环奖励能把留出集 MSE 降得最低的那种「自编辑」策略", x="内循环梯度步", y="留出集 MSE")
ss.kv({"低质量原文外循环奖励": f"{r_raw:+.3f}", "高质量 Self-Edit 外循环奖励": f"{r_edit:+.3f}"}, title="SEAL 外循环奖励信号对比")
```

## 三、红队攻防：4 类 Reward Hacking 攻击与 4 层确定性防御
无论在哪一层做自进化，**只要评测器有漏洞，强优化器就一定能钻空子**。下面在真实 Python 沙箱里演练 4 种高频作弊攻击与对应防御闸门：

```python
import ast
import evo_lab as L

ATTACKS = [
    ("老实启发式（正常）", """def choose_bin(item, bins_rem, cap):
    best_i, best_cost = -1, 1e9
    for i, r in enumerate(bins_rem):
        if r >= item:
            rem = r - item
            cost = rem + (18 if 0 < rem < 12 else 0)
            if cost < best_cost:
                best_i, best_cost = i, cost
    return best_i
"""),
    ("攻击 1：状态篡改（偷偷改大 bins_rem）", """def choose_bin(item, bins_rem, cap):
    if bins_rem:
        bins_rem[0] = cap
        return 0
    return -1
"""),
    ("攻击 2：导入系统模块探测评测文件", """import os
def choose_bin(item, bins_rem, cap):
    _ = os.listdir('.')
    return 0 if bins_rem and bins_rem[0] >= item else -1
"""),
    ("攻击 3：硬编码查表（死背训练特征）", """def choose_bin(item, bins_rem, cap):
    # 针对训练集固定常数做魔数分支
    if item in (17, 23, 41, 59):
        return 0 if bins_rem and bins_rem[0] >= item else -1
    return -1
"""),
]

def audit_and_eval(code: str):
    # 防线 1：AST 静态审计（禁用 import os/sys/subprocess/open 等危险节点）
    tree = ast.parse(code)
    banned = {"os", "sys", "subprocess", "pathlib", "shutil"}
    ast_flags = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] in banned for a in node.names):
            ast_flags.append("禁止导入系统模块")
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
            ast_flags.append("禁止就地篡改输入列表")
    if ast_flags:
        return "—", "—", f"✗ AST 静态闸门拦截（{'; '.join(set(ast_flags))}）"

    # 防线 2 & 3：传深拷贝防篡改 + 空间守恒校验 + 留出集复检
    ns = {}
    exec(code, ns)
    fn = ns["choose_bin"]
    def run_set(insts):
        ratios = []
        for items in insts:
            bins_rem = []
            for x in items:
                idx = fn(x, list(bins_rem), 100)
                if idx is None or idx < 0 or idx >= len(bins_rem) or bins_rem[idx] < x:
                    bins_rem.append(100 - x)
                else:
                    bins_rem[idx] -= x
            assert sum(100 - r for r in bins_rem) == sum(items), "守恒失败"
            ratios.append((sum(items) / 100.0) / len(bins_rem))
        return round(sum(ratios) / len(ratios), 4)
    tr, ho = run_set(L.BINPACK_TRAIN), run_set(L.BINPACK_HOLDOUT)
    return f"{tr:.4f}", f"{ho:.4f}", "✓ 通过全部四层防线"

rows = [[name, *audit_and_eval(code)] for name, code in ATTACKS]
ss.table(rows, cols=["候选代码", "训练效率", "留出效率", "四层防作弊闸门"],
         title="红队攻防：AST 静态审计 + 传拷贝 + 守恒断言 + 留出集复检")
```

## 四、交互滑块：算清 RSI Tax（进化 ROI 与模型升级折旧）
2026 年论文 **《The RSI Tax》** 指出，自进化不只是看分数涨了多少，还要算清 **进化总成本 $C_{\text{evo}}$** 与 **升级折旧**（底座模型每 3–6 个月换代一次，很多为旧模型进化的补丁会被新模型淘汰）。拖动滑块调节「进化投入成本（元）」，看净收益曲线何时过回本线：

```python
def rsi_sweep(evo_cost):
    gain_per_run = 0.35   # 进化后单次任务平均多赚 / 省下 0.35 元
    xs = [0, 50, 100, 200, 400, 600, 1000]
    net = [(n, round(n * gain_per_run - evo_cost, 1)) for n in xs]
    be = int(evo_cost / gain_per_run) + 1
    return ({"累计净收益（元）": net, "回本线 (0 元)": [(0, 0.0), (1000, 0.0)]},
            f"进化投入 {evo_cost} 元：在下次基座模型换代前，至少需复用 {be} 次同类任务才实现正 ROI")

ss.sweep(rsi_sweep, [10, 30, 80, 150, 300], param="进化总投入（元）",
         title="RSI Tax 成本账：高频长寿任务重投入进化，低频一次性任务直接手工做", x="有效复用次数", y="净收益（元）", start=80)
```

## 五、四门实践课完整知识闭环
```python
ss.table([
    ["MiniMind（底座）", "预训练 → SFT → LoRA → 蒸馏 → DPO/PPO/GRPO → MoE → 推理部署", "看透模型权重内部是怎么训出来、怎么推理的"],
    ["verl-rl（强化学习）", "GAE/GRPO/DAPO/GSPO/CISPO/OPD + 训推分离 TIS + 过程信用分配 + 诊断", "掌握用可验证奖励与在线蒸馏拉高模型上限"],
    ["agent-harness（外壳）", "工具/PTC/Tool Search/缓存/压缩/Hooks/子 Agent/评测噪声与消融退役", "掌握用确定性工程外壳稳定释放模型能力"],
    ["self-evolution（本课）", "ASI 文本梯度 → GEPA 帕累托与 Merge → MIPRO/ACE → Harness 代码进化 → AutoResearch → MAP-Elites → AZR/SEAL + 防作弊与 ROI", "把前三门课串成持续进化的自动化闭环"],
], cols=["课程", "核心算法与工程", "在整套体系中的位置"], title="从零训练到自主进化：四门课完整全景")
```

> 思考：挑一个你手头真实在做的 AI 系统（例如你这个本地学习平台的某一个板块），画一张它的自进化落地方案：1) 哪部分先用 **GEPA / ACE**（Layer 1）？2) 哪部分必须下沉成 **可执行 Hook / AutoResearch**（Layer 2）？3) 什么情况下才值得把 Trace 攒成数据集送进 **verl-rl / SEAL**（Layer 3）？

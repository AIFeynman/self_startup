# 4 Layer 1 四大算法横评：Reflexion、MIPROv2(UCB)、GEPA 与 ACE Playbook
<!-- minutes: 18 -->
<!-- know: Reflexion, MIPROv2 UCB1, GEPA 反思式进化, ACE Playbook, 记忆淘汰与去重 -->

在 **Layer 1（Prompt / Skill / 记忆层）**，工业界与学术界并不是只有 GEPA 一种做法。这一课把四代代表性算法全部写成**可运行代码**放到同一张台面上横评，看清它们各自的数学原理与适用边界：
1. **Reflexion**：单题试错 + 情景记忆缓存（不改系统指令，只把反思塞进下一轮尝试）；
2. **MIPROv2（DSPy）核心原理**：把「候选指令 × Few-shot 组合」当成**多臂老虎机（Multi-Armed Bandit）**，用 **UCB1 / 贝叶斯代理模型** 在有限预算下平衡探索与利用；
3. **GEPA**：用真实本机 Claude（`ss.llm`）跑反思变异 + 帕累托前沿；
4. **ACE Playbook**：把经验拆成带 **Beta-Bernoulli 置信度** 的原子规则条目，支持增量追加、冲突检测与自动淘汰。

## 一、手写 MIPROv2 核心：UCB1 候选指令与 Few-shot 联合搜索
DSPy 的 `MIPROv2` 先生成一批候选指令 $I_1 \dots I_k$ 和一批自举 Few-shot 集合 $F_1 \dots F_m$，然后用代理模型在组合空间里挑下一组去跑小批评测。下面手写经典的 **UCB1（Upper Confidence Bound）** 选择公式：
$$\text{UCB}(a) = \bar{\mu}_a + c \sqrt{\frac{\ln N}{n_a}}$$
其中 $\bar{\mu}_a$ 是组合 $a$ 目前的平均分，$n_a$ 是测过的次数，$N$ 是总评测次数，$c$ 控制「探索冷门组合」的激进程度。拖动滑块改 $c$，看探索不足（卡在次优臂）和探索过度（浪费预算）的分界：

```python
import math, random

# 模拟 6 个 (指令 × Few-shot) 组合，真实期望得分隐藏如下（组合 4 最强=0.91）
TRUE_MEANS = [0.55, 0.72, 0.68, 0.80, 0.91, 0.60]

def ucb_sim(c_explore):
    rng = random.Random(42)
    K, T = len(TRUE_MEANS), 60
    counts, sums = [0] * K, [0.0] * K
    regret_pts, best_hit = [], 0
    cum_regret = 0.0
    for t in range(1, T + 1):
        if t <= K:
            a = t - 1
        else:
            a = max(range(K), key=lambda i: (sums[i] / counts[i]) + c_explore * math.sqrt(math.log(t) / counts[i]))
        # 模拟带噪声的小批评测（标准差 0.12）
        obs = max(0.0, min(1.0, rng.gauss(TRUE_MEANS[a], 0.12)))
        counts[a] += 1
        sums[a] += obs
        cum_regret += (max(TRUE_MEANS) - TRUE_MEANS[a])
        if a == 4:
            best_hit += 1
        if t % 3 == 0:
            regret_pts.append((t, round(cum_regret, 2)))
    best_found = max(range(K), key=lambda i: sums[i] / max(1, counts[i]))
    return ({"累计遗憾 Regret（越低越好）": regret_pts},
            f"c={c_explore:.2f}：60 步选中真最优臂 {best_hit} 次，最终推荐组合 #{best_found}（真最优=#4），总遗憾={cum_regret:.2f}")

ss.sweep(ucb_sim, [0.0, 0.15, 0.4, 0.8, 1.5], param="探索系数 c",
         title="MIPROv2 / UCB1 原理：c=0 贪心容易卡在 #3，c 太大浪费预算，c≈0.4 最稳", x="小批评测步数", y="累计遗憾", start=0.4)
```

> 思考：对比 MIPROv2（UCB 在**预先生成好的**候选池里挑）和 GEPA（每轮看失败 ASI **动态生成新候选**），为什么说 MIPROv2 像「选择题」，而 GEPA 像「改错本」？

## 二、真实 LLM 实战：接通本机 Claude × GEPA 进化真实日志解析器
把第 1 课那份有 3 个真实 Bug 的 `parse_log` 代码交给 **`L.claude_reflect`（本机 Claude）+ `gepa.optimize_anything`**，让 Claude 自己读 `traceback` 和字段 diff，自动修复并在留出集 `L.LOG_VAL` 上验分：

```python long
import evo_lab as L
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig

SEED_PARSER = """import re
def parse_log(line: str) -> dict:
    lv = re.search(r"\\[(\\w+)\\]", line).group(1)
    svc = re.search(r"svc=(\\w+)", line).group(1)
    st = int(re.search(r"status=(\\d+)", line).group(1))
    lat = int(re.search(r"latency=(\\d+)ms", line).group(1))
    return {"level": lv, "svc": svc, "status": st, "latency_ms": lat, "is_slow": lat > 300}
"""

res_claude = optimize_anything(
    seed_candidate=SEED_PARSER,
    evaluator=lambda c, example: L.eval_log_parser(c, example, "full_asi"),
    dataset=L.LOG_TRAIN,
    valset=L.LOG_VAL,
    objective="修复 parse_log(line) 的全部解析 Bug（含连字符 svc、ms/s 单位转换、is_slow>=200），只返回纯 Python 代码",
    config=GEPAConfig(
        engine=EngineConfig(max_metric_calls=24, parallel=False, display_progress_bar=False),
        reflection=ReflectionConfig(reflection_lm=L.claude_reflect, reflection_minibatch_size=3),
    ),
)

ss.kv({
    "初始验证分": f"{res_claude.val_aggregate_scores[0]:.3f}",
    "Claude × GEPA 最佳验证分": f"{max(res_claude.val_aggregate_scores):.3f}",
    "总评测次数": res_claude.total_metric_calls,
}, title="真实 LLM 反思（本机 Claude × GEPA）修代码结果")
ss.code(str(res_claude.best_candidate), lang="python", title="Claude 自主进化出的最佳 parse_log 代码")
```

## 三、ACE Playbook 引擎：增量写回、冲突检测与 Beta 置信度淘汰
长期运行的线上 Agent（如客服、个人助手、研发助手）每天都在产生零散反馈。调研里关于「记忆只追加够不够用」的分歧，核心就在**去重、冲突消解与淘汰机制**。下面手写一个带 **Beta 分布下界（Wilson / 贝叶斯置信区间）** 和 **词汇冲突检测** 的 ACE Playbook 引擎：

```python
from dataclasses import dataclass

@dataclass
class PlaybookBullet:
    id: str
    scope: str
    rule: str
    helpful: int = 0
    harmful: int = 0
    active: bool = True

    @property
    def mean(self) -> float:
        return (self.helpful + 1) / (self.helpful + self.harmful + 2)

    @property
    def lcb(self) -> float:
        # 置信下界（Lower Confidence Bound）：样本越少惩罚越重，防止 1/1 偶然命中被当成金律
        n = self.helpful + self.harmful + 2
        std = ((self.mean * (1 - self.mean)) / (n + 1)) ** 0.5
        return round(max(0.0, self.mean - 1.65 * std), 3)

bullets = [
    PlaybookBullet("B1", "refund", "退款金额 >= 5000 必须走财务审批", helpful=14, harmful=1),
    PlaybookBullet("B2", "pii",    "所有含数字文本一律打标 PII（过宽旧规则）", helpful=3, harmful=9),
    PlaybookBullet("B3", "pii",    "仅 11 位手机号或 18 位身份证号触发 PII 脱敏", helpful=11, harmful=0),
    PlaybookBullet("B4", "refund", "订单 #8821 直接退款（单题硬背补丁）", helpful=1, harmful=0),
    PlaybookBullet("B5", "vip",    "VIP 生产故障直接升级 P0", helpful=9, harmful=0),
]

# 自动规则治理：1) 同一 scope 内若存在高置信新规则且旧规则胜率 < 0.4，标记冲突淘汰；2) 置信下界过低暂降级观察
rows = []
for b in bullets:
    same_scope_best = max(x.mean for x in bullets if x.scope == b.scope)
    if (b.helpful + b.harmful) >= 5 and b.mean < 0.45:
        status = "✗ 自动淘汰（高误伤）"
        b.active = False
    elif b.lcb < 0.45:
        status = "⚠ 观察期（样本不足，暂不进全局前缀）"
    elif b.mean < same_scope_best - 0.3:
        status = "✗ 被同域优胜规则替代"
        b.active = False
    else:
        status = "✓ 注入常驻 Playbook"
    rows.append([b.id, b.scope, b.rule, f"{b.helpful}/{b.harmful}", f"{b.mean:.2f}", f"{b.lcb:.2f}", status])

ss.table(rows, cols=["ID", "作用域", "经验条目", "正/负", "胜率均值", "90% 置信下界", "治理决策"],
         title="ACE Playbook 治理引擎：用置信下界区分「真规律」「偶发补丁」和「过时规则」")
```

看 `B4`（`1/0`，均值 `0.67`）和 `B1`（`14/1`，均值 `0.88`）的差别：如果只看胜率均值，`B4` 这种只命中过 1 次的单题补丁就会被误当成高分规则写进全局 Prompt；加上 **90% 置信下界（LCB）** 后，`B4` 的下界只有 `0.31`，被稳稳拦在观察期！

## 读图要点
```python
ss.table([
    ["Reflexion", "单题上下文内试错反思", "零训练成本，但经验不跨题持久化"],
    ["MIPROv2 (UCB1)", "在固定候选池里用代理模型搜最优组合", "适合指令+Few-shot 联合选型，但不会动态创造新解法"],
    ["GEPA", "读取 ASI 动态反思变异 + 帕累托 + Merge", "样本效率最高，直接把报错/轨迹编译进系统指令或代码"],
    ["ACE Playbook", "原子条目 + Beta 置信下界 + 冲突淘汰", "适合长期在线积累经验，防止「只追加」导致上下文腐烂"],
], cols=["算法", "核心机制", "最适用场景"], title="第 4 课速记：Layer 1 四大算法选型")
```

> 思考：在生产环境里，如何把 **ACE Playbook（每天在线攒原子经验）** 和 **GEPA（每周离线把攒下的经验重新编译精简成一份干净的 System Prompt）** 串成一个双速进化系统？

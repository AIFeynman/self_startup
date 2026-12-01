# 4 Layer 1 四大算法横评：Reflexion、MIPROv2(UCB)、GEPA 与 ACE Playbook
<!-- minutes: 18 -->
<!-- know: Reflexion, MIPROv2 UCB1, GEPA 反思式进化, ACE Playbook, 记忆淘汰与去重 -->

在 **Layer 1（Prompt / Skill / 记忆层）**，工业界与学术界并不是只有 GEPA 一种做法。这一课把四代代表性算法放到同一张台面上横评，并全部跑通可执行代码：

| 算法 / 框架 | 优化对象 | 候选来源 | 探索与利用机制 | 经验是否跨任务持久化 | 最适用场景 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Reflexion** | 单题上下文反思 | 当前失败轨迹 | 单题内重试循环 | 否（局限于单题会话） | 偶发复杂题在线自纠 |
| **MIPROv2 (DSPy)** | 指令 × Few-shot 组合 | 预先生成固定候选池 | UCB1 / 贝叶斯代理模型 | 是（固化为最优组合） | 固定模板 + 示例联合选型 |
| **GEPA** | 任意文本 / 多模块指令 / 代码 | 每轮读 ASI 动态反思生成 | 帕累托前沿 + Merge | 是（编译进系统提示/代码） | 有结构化诊断的离线深度优化 |
| **ACE Playbook** | 原子经验条目库 | 线上增量反思写回 | Beta 置信下界 + 冲突淘汰 | 是（动态增删改） | 长期在线运行、规则持续演变的 Agent |

## 一、手写 MIPROv2 核心：UCB1 候选指令与 Few-shot 联合搜索
DSPy 的 `MIPROv2` 先生成一批候选指令 $I_1 \dots I_k$ 和自举 Few-shot 集合 $F_1 \dots F_m$，再像去美食街挑餐厅一样在组合空间里选下一组跑小批评测：A 店吃过 10 次均分 4.2，B 店只吃过 1 次打了 3.8，但 B 店样本太少说不定其实值 4.9。核心选择公式 **UCB1** 就是在「历史均分 $\bar{\mu}_a$」上加一项「探索奖励」，测得越少的组合奖励越高，兼顾利用强解与发掘潜力股：
$$\text{UCB}(a) = \bar{\mu}_a + c \sqrt{\frac{\ln N}{n_a}}$$

| 参数 / 符号 | 含义 | 典型值 | 调大 / 调小的影响 |
| :--- | :--- | :--- | :--- |
| $\bar{\mu}_a$ | 组合 $a$ 的历史平均分（利用项） | $[0, 1]$ | 分数越高越容易被重复选中 |
| $n_a / N$ | 组合 $a$ 已测次数 / 总评测次数 | 随步数增长 | 冷门臂 $n_a$ 小，置信上界宽 |
| $c$ | 探索系数（`c_explore`） | `0.3 ~ 0.6` | `c=0` 纯贪心易卡次优臂；`c` 过大把预算浪费在明显弱臂上 |

拖动滑块调节探索系数 $c$，观察 60 步内累计遗憾（Regret，越低越好）的变化：

```python
import evo_lab as L

ss.sweep(
    L.ucb1_sweep,
    [0.0, 0.15, 0.4, 0.8, 1.5],
    param="探索系数 c",
    title="MIPROv2 / UCB1 原理：c=0 贪心容易卡在 #3，c 太大浪费预算，c≈0.4 最稳",
    x="小批评测步数",
    y="累计遗憾",
    start=0.4,
)
ss.note("对比 c=0.0、0.40 和 1.50 的累计遗憾终点：c=0.40 最快锁定真最优组合 #4；c=0 容易因小批噪声过早锁死在次优组合 #3。")
```

> 思考：对比 MIPROv2（UCB 在**预先生成好的**候选池里挑）和 GEPA（每轮看失败 ASI **动态生成新候选**），为什么说 MIPROv2 像「选择题」，而 GEPA 像「改错本」？

## 二、真实 LLM 实战：接通本机 Claude × GEPA 进化真实日志解析器
把第 1 课那份有 3 个真实 Bug 的 `L.BUGGY_PARSER` 交给 **`L.claude_reflect`（本机 Claude）+ `gepa.optimize_anything`**，让真实大模型自己读 `traceback` 和字段 diff，自动修复并在留出集 `L.LOG_VAL` 上验分：

```python long
import evo_lab as L
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig

res_claude = optimize_anything(
    seed_candidate=L.BUGGY_PARSER,
    evaluator=lambda c, example: L.eval_log_parser(c, example, "full_asi"),
    dataset=L.LOG_TRAIN, valset=L.LOG_VAL,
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
ss.note("对比初始验证分与最终最佳验证分：仅需不到 24 次评测，真实 Claude 读取 ASI 报错后即可写出在留出集 L.LOG_VAL 上泛化通过的解析器。")
```

> 思考：在上面调用真实 `L.claude_reflect` 时，如果把 `objective` 里的括号提示（「含连字符 svc、ms/s 单位转换、is_slow>=200」）删掉，只留「修复 parse_log 使其通过全部样例」，Claude 还能修好吗？靠的是什么信息？

## 三、ACE Playbook 引擎：增量写回、冲突检测与 Beta 置信度淘汰
想象一个客服 Agent 第一周记下「VIP 客户一律免运费」，第三周又因为单次投诉追加「订单 #8821 直接退款」，两个月后政策调整又追加「大促期间满 99 才免邮」。如果经验库**只追加不淘汰**，Prompt 很快膨胀到几百条，新旧免邮规则当场打架，单题硬背补丁还会误伤普通订单。**ACE Playbook** 把零散经验沉淀为可增、可删、可改的原子规则库——下面用带 **90% 置信下界（LCB）** 和 **同域冲突检测** 的 `L.govern_playbook` 对 5 条真实规则做治理：

```python
import evo_lab as L

bullets = L.sample_playbook_bullets()
rows = L.govern_playbook(bullets, lcb_floor=0.45)
ss.table(
    rows,
    cols=["ID", "作用域", "经验条目", "正/负", "胜率均值", "90% 置信下界", "治理决策"],
    title="ACE Playbook 治理引擎：用置信下界区分「真规律」「偶发补丁」和「过时规则」",
)
ss.note("重点对比 B4（1/0，均值 0.67 但 LCB 仅 0.31）与 B1（14/1，LCB=0.75）：LCB 把单题硬背补丁稳稳拦在观察期，同时自动淘汰高误伤旧规则 B2。")
```

**动手改一改**：把 `lcb_floor=0.45` 调低到 `0.20` 再跑一次 → **预期**：只命中过 1 次的单题补丁 `B4`（`订单 #8821 直接退款`）会混进常驻 Playbook → **说明**：生产记忆库必须设置最低样本数或置信下界门槛，防止「幸存者偏差」污染全局前缀。

> 思考：为什么不能只靠语义相似度（Embedding 去重）来治理 ACE Playbook，而必须结合「正/负反馈计数 + 同作用域冲突淘汰」？

## 四、对照与防坑：小实验 vs 工业界 Layer 1 双速进化架构
| 常见坑 | 小实验表现 | 工业界线上后果 | 工程防线 |
| :--- | :--- | :--- | :--- |
| **记忆只增不减** | 5 条规则清晰可读 | 3 个月攒出 300 条互相矛盾的规则，Prompt 膨胀且注意力稀释 | 线上用 ACE（LCB 准入 + 自动淘汰），定期用 GEPA 离线重编译压缩 |
| **把单题补丁当金律** | `B4` 均值 0.67 虚高 | 针对单个用户的特例规则误伤全量流量 | 强制要求置信下界 `lcb >= 0.45` 或至少 5 次独立命中后才转正 |
| **停在软文字层** | Prompt 改好即通过 | 高危安全红线在长上下文下仍会偶发漏遵 | 反复出现的硬红线必须下沉到第 5 课的 **Layer 2 可执行 Hook** |

> 思考：在生产环境里，如何把 **ACE Playbook（每天在线攒原子经验）** 和 **GEPA（每周离线把攒下的经验重新编译精简成一份干净的 System Prompt）** 串成一个双速进化系统？

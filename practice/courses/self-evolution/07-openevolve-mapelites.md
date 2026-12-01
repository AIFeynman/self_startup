# 7 算法开放式进化：AlphaEvolve / OpenEvolve 的 MAP-Elites、岛屿模型与 Diff 变异
<!-- minutes: 18 -->
<!-- know: MAP-Elites, OpenEvolve / AlphaEvolve, 岛屿模型 Island Model, Search/Replace Diff 变异 -->

上一课末尾留下了一个根本问题：**如果优化地形里有一个宽阔的「局部最优陷阱（0.78）」和一个窄而高的「全局最优峰（1.00）」，中间隔着一条低谷，单链贪心（AutoResearch）会发生什么？**

先用一张横向对比表拉通 **AutoResearch**、**GEPA** 与 **OpenEvolve（AlphaEvolve）** 三大代码/策略进化引擎：

| 引擎 | 种群拓扑 | 保留机制 | 变异方式 | 能否跨过低谷逃离局部陷阱 | 最适用场景 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **AutoResearch** | 单链（Single-track） | `new < best - Δ` 才 Keep | 全文件或大段代码改动 | 难（变差即 Discard） | 指标平滑、预算紧的 ML 训练调优 |
| **GEPA** | 实例/多目标帕累托前沿 | 支配剪枝 + 3-way Merge | 读 ASI 文本梯度反思变异 | 中（靠多题互补分支保留多样性） | 多题型 Prompt / 多模块 Harness |
| **OpenEvolve / AlphaEvolve** | **MAP-Elites 网格 + 多岛屿** | 每个行为格子保留本格精英 | **Search/Replace Diff + AST 门禁** | **强**（低谷过渡解作垫脚石） | 算法发现、核函数/调度/组合优化 |

## 一、正面交锋：在欺骗性多峰地形上，单链贪心 vs MAP-Elites
为什么贪心只留最高分会被困死？打个比方，优化一个调度算法时，按「代码短/长 × 省内存/高并发」划出一个 **2×2 网格**：当前最高分是左上格的简单启发式（78 分），而通往 100 分全局最优的动态规划初稿落在右下格、刚开始只拿 55 分。贪心会当场删掉 55 分；**MAP-Elites** 则为 4 个格子各自保留「本赛道冠军」，让右下格的 55 分活下来继续变异，最终反超登顶。

看 `L.deceptive_landscape(x, y)` 这张二维地形：左下 `(0.25, 0.25)` 是宽阔局部陷阱（峰值 `0.78`），右上 `(0.82, 0.80)` 是窄而高的全局最优（峰值 `1.00`）。从 `(0.15, 0.15)` 出发，给**单链贪心**和 **MAP-Elites（8×8 网格）** 同样 120 次评测预算：

```python
import evo_lab as L

res = L.run_deceptive_benchmark(steps=120, n_grid=8, seed=7)
ss.heat(res["grid"], rows=res["rows"], cols=res["cols"],
        title="欺骗性双峰地形：左下宽陷阱 (0.78) vs 右上窄全局峰 (1.00)")
ss.line({"单链贪心 (AutoResearch)": res["g_curve"], "MAP-Elites (8×8 网格)": res["m_curve"]},
        title="120 次评测正面对决：单链贪心被死锁在 0.78 局部陷阱，MAP-Elites 跨过低谷冲到全局峰",
        x="评测次数", y="历史最高分")
ss.kv({"单链贪心最终分": f"{res['g_best']:.4f} @ ({res['gx']:.2f}, {res['gy']:.2f})",
       "MAP-Elites 最终分": f"{res['m_best']:.4f}（探索了 {res['covered']}/{res['total_cells']} 个行为格子）"},
      title="逃离局部最优对比")
ss.note("看两条曲线在 40–120 次评测的分化：单链贪心早早撞死在 0.78 局部峰；MAP-Elites 允许低谷过渡解在各自格子里存活并继续变异，最终跨谷登顶。")
```

**动手改一改**：把 `n_grid=8` 改成 `n_grid=2`（极粗网格）再跑一次 → **预期**：网格太粗导致整个低谷和局部陷阱挤在同一个格子里，低谷过渡解立刻被 0.78 淘汰，MAP-Elites 退化回单链贪心 → **说明**：行为特征轴与网格分辨率决定了垫脚石能否活下来。

> 思考：反过来，如果把 MAP-Elites 的网格设得过细（例如 `100×100 = 10,000` 个格子），而总评测预算只有 120 次，会发生什么问题？

## 二、手写 OpenEvolve 的 Search/Replace Diff 变异器 + AST 校验
AlphaEvolve 和 OpenEvolve 修改长代码文件时，不让 LLM 每次全文重写，而是用**精确 Search/Replace Diff 块** + **`ast.parse` 静态语法门禁**（语法错的变异直接淘汰，不进沙箱浪费算力）。下面手写核心 Diff 引擎并在留出集 `L.BINPACK_HOLDOUT` 上验证补丁效果：

```python
import ast, re
import evo_lab as L

DIFF_RE = re.compile(r"<<<<<<< SEARCH\n(.*?)\n=======\n(.*?)\n>>>>>>> REPLACE", re.S)

def apply_evolve_diff(base_code: str, diff_text: str) -> tuple[str, str]:
    patches = DIFF_RE.findall(diff_text)
    if not patches: return base_code, "error: 未找到合法 SEARCH/REPLACE 块"
    out = base_code
    for old, new in patches:
        if out.count(old) != 1: return base_code, f"error: SEARCH 块命中 {out.count(old)} 次（必须唯一）"
        out = out.replace(old, new, 1)
    try: ast.parse(out)
    except SyntaxError as e: return base_code, f"error: 语法错误 ({e})"
    return out, f"ok: 成功应用 {len(patches)} 处局部补丁"

patched, status = apply_evolve_diff(L.BASE_BINPACK_CODE, L.SAMPLE_BINPACK_DIFF)
ns0, ns1 = {}, {}
exec(L.BASE_BINPACK_CODE, ns0); exec(patched, ns1)
r0, r1 = L.eval_binpack_fn(ns0["choose_bin"], L.BINPACK_HOLDOUT), L.eval_binpack_fn(ns1["choose_bin"], L.BINPACK_HOLDOUT)
ss.kv({"Diff 应用状态": status, "补丁前留出效率": f"{r0['efficiency']:.4f} ({r0['total_bins']} 箱)",
       "补丁后留出效率": f"{r1['efficiency']:.4f} ({r1['total_bins']} 箱)"}, title="OpenEvolve 风格局部 Diff 变异实测")
ss.note("Diff 变异只替换 6 行核心打分公式并通过 AST 静态门禁，在未见过的留出装箱集上直接提升装箱效率并减少总用箱数。")
```

> 思考：为什么 `apply_evolve_diff` 要求 `out.count(old) == 1`（唯一匹配），而不是用 `out.replace(old, new)` 全文替换？如果在长文件里允许模糊匹配，会引发什么隐患？

## 三、交互滑块：多岛屿模型的迁移间隔（探索 vs 同步收敛）
**岛屿模型**就像让 4 个独立实验室各自闭门攻关：每天互相抄作业（迁移间隔=1）很快全员同质化、一起钻死胡同；永远不交流（间隔=0）又浪费了 4 号实验室的重大突破。OpenEvolve 同时维护 4–5 个岛屿（各有一份独立 MAP-Elites 网格），每隔 `migrate_every` 代把各岛顶尖精英同步给邻岛。先看核心超参权衡：

| 超参 | 典型值 | 调小的影响 | 调大的影响 |
| :--- | :--- | :--- | :--- |
| 网格分辨率 `n_grid` | `6 ~ 12` / 轴 | 格子太粗退化为贪心 | 格子太细导致预算被稀释、每格深度不足 |
| 岛屿数 `num_islands` | `4 ~ 5` | 多样性不足，易集体早熟 | 单岛分到的评测预算过少 |
| 迁移间隔 `migrate_every` | `5 ~ 10` 代 | 过勤（1 代）导致全岛瞬间同质化 | 不迁（0）浪费单个岛的突破成果 |

拖动滑块感受迁移间隔对「四岛平均分」与「种群多样性」的拉锯：

```python
import evo_lab as L

ss.sweep(
    L.island_migration_sweep,
    [0, 1, 5, 10, 20],
    param="跨岛迁移间隔（代）",
    title="岛屿模型：太勤(1代)丧失多样性，不迁(0)浪费孤岛突破，5–10 代兼顾探索与传播",
    x="演化代数",
    y="值",
    start=5,
)
ss.note("把迁移间隔在 0、1、5 之间切换：间隔=1 时多样性迅速归零；间隔=0 时 4 号岛的突破无法惠及其他岛；间隔=5–10 代兼顾了独立探索与突破扩散。")
```

> 思考：在岛屿模型里，每次迁移应该只迁移「全局最高分 1 个解」，还是应该连同「该解的失败教训 / 行为特征」一起迁移？为什么？

## 四、对照与防坑：小实验 vs 工业界 OpenEvolve 实战
| 维度 | 课程小实验（8×8 网格 + 装箱脚本） | 工业界 AlphaEvolve / OpenEvolve | 常见坑与防线 |
| :--- | :--- | :--- | :--- |
| **行为特征轴设计** | 已知坐标 `(x, y)` | 真实代码没有天然二维坐标，需定义可计算特征（AST 复杂度 × 内存/延迟/启发式风格） | 特征轴与性能强共线时，MAP-Elites 会退化成一维排序 |
| **级联评测（Cascade Eval）** | 每次直接跑全量留出集 | 先过 AST → 1 秒烟雾测试 → 10 秒基准 → 昂贵全量测试 | 不做级联早退，90% 算力会烧在编译报错和慢死循环上 |
| **模型路由成本** | 固定模板 Diff | 80% 常规变异用便宜快模型，20% 跨谷创新用强推理模型 | 全程用最贵大模型跑几千代，RSI Tax 直接爆表 |

> 思考：MAP-Elites 最关键的人工设计其实是**行为特征轴（Behavior Descriptors）**（比如上面选了 `x, y`）。如果让你用 OpenEvolve 进化一个 **RAG 检索重排器** 或 **SQL 优化器**，你会选哪两个尽量正交的行为特征轴来建网格？

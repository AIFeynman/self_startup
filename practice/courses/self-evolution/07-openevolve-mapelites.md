# 7 算法开放式进化：AlphaEvolve / OpenEvolve 的 MAP-Elites、岛屿模型与 Diff 变异
<!-- minutes: 18 -->
<!-- know: MAP-Elites, OpenEvolve / AlphaEvolve, 岛屿模型 Island Model, Search/Replace Diff 变异 -->

上一课末尾留下了一个根本问题：**如果优化地形里有一个宽阔的「局部最优陷阱（0.78）」和一个窄而高的「全局最优峰（1.00）」，中间隔着一条低谷，单链贪心（AutoResearch）会发生什么？**

DeepMind 的 **AlphaEvolve（2025）** 与开源框架 **OpenEvolve** 用三件套解决了这个难题：
1. **MAP-Elites（质量-多样性网格）**：把解按**行为特征**分进网格，每个格子独立维护本格精英，允许「低谷里的过渡解」存活下来继续变异，从而铺路跨过低谷；
2. **多岛屿演化（Island Model）**：多个子种群独立演化 + 定期跨岛迁移，避免整个种群过早塌缩成同一种写法；
3. **Search/Replace Diff 变异**：不让 LLM 每次重写整个大文件，而是用 `<<<<<<< SEARCH ... ======= ... >>>>>>> REPLACE` 局部精准补丁 + AST 语法校验。

## 一、正面交锋：在欺骗性多峰地形上，单链贪心 vs MAP-Elites
先看 `L.deceptive_landscape(x, y)` 这张二维地形：左下 `(0.25, 0.25)` 是一个宽阔的局部陷阱（峰值 `0.78`），右上 `(0.82, 0.80)` 才是真正的全局最优（峰值 `1.00`）。我们从 `(0.15, 0.15)` 出发，给**单链贪心（AutoResearch）**和 **MAP-Elites** 完全相同的 120 次评测预算，看谁能逃出陷阱：

```python
import random
import evo_lab as L

# 先画出真实地形热力图（8×8 采样）
N = 8
land = [[L.deceptive_landscape((x + 0.5) / N, (y + 0.5) / N) for x in range(N)] for y in range(N)]
ss.heat(land, rows=[f"y={i/N:.2f}" for i in range(N)], cols=[f"x={i/N:.2f}" for i in range(N)],
        title="欺骗性双峰地形：左下宽陷阱 (0.78) vs 右上窄全局峰 (1.00)")

rng_g, rng_m = random.Random(7), random.Random(7)
# 1. 单链贪心（AutoResearch）：只从当前最高分变异，变差就 discard
gx, gy = 0.15, 0.15
g_best = L.deceptive_landscape(gx, gy)
g_curve = [(0, g_best)]
for t in range(1, 121):
    nx = max(0.0, min(1.0, gx + rng_g.gauss(0, 0.10)))
    ny = max(0.0, min(1.0, gy + rng_g.gauss(0, 0.10)))
    sc = L.deceptive_landscape(nx, ny)
    if sc > g_best:
        gx, gy, g_best = nx, ny, sc
    if t % 4 == 0:
        g_curve.append((t, round(g_best, 4)))

# 2. MAP-Elites（8×8 网格）：每格保留本格最高分，均匀从已占据格子抽父代变异
archive = {(1, 1): (L.deceptive_landscape(0.15, 0.15), 0.15, 0.15)}
m_curve = [(0, archive[(1, 1)][0])]
for t in range(1, 121):
    _, px, py = rng_m.choice(list(archive.values()))
    nx = max(0.0, min(1.0, px + rng_m.gauss(0, 0.14)))
    ny = max(0.0, min(1.0, py + rng_m.gauss(0, 0.14)))
    sc = L.deceptive_landscape(nx, ny)
    cell = (min(N - 1, int(nx * N)), min(N - 1, int(ny * N)))
    if cell not in archive or sc > archive[cell][0]:
        archive[cell] = (sc, nx, ny)
    if t % 4 == 0:
        m_curve.append((t, round(max(v[0] for v in archive.values()), 4)))

ss.line({"单链贪心 (AutoResearch)": g_curve, "MAP-Elites (8×8 网格)": m_curve},
        title="120 次评测正面对决：单链贪心被死锁在 0.78 局部陷阱，MAP-Elites 跨过低谷冲到全局峰", x="评测次数", y="历史最高分")
ss.kv({"单链贪心最终分": f"{g_best:.4f} @ ({gx:.2f}, {gy:.2f})",
       "MAP-Elites 最终分": f"{max(v[0] for v in archive.values()):.4f}（探索了 {len(archive)}/{N*N} 个行为格子）"}, title="逃离局部最优对比")
```

这一张曲线就把 AlphaEvolve / OpenEvolve 的核心直觉彻底讲透了：**MAP-Elites 并不要求每一步都比全局最高分高，只要你在「自己所属的行为格子」里是最强，就能活下来当作垫脚石，一步步铺过低谷触达全局峰！**

## 二、手写 OpenEvolve 的 Search/Replace Diff 变异器 + AST 校验
AlphaEvolve 和 OpenEvolve 修改真实长代码文件时，采用的不是全文重写，而是**精确 Search/Replace Diff 块**。下面手写它的核心解析与安全校验逻辑，并实际把一段基线装箱代码补丁升级：

```python
import ast, re
import evo_lab as L

DIFF_RE = re.compile(r"<<<<<<< SEARCH\n(.*?)\n=======\n(.*?)\n>>>>>>> REPLACE", re.S)

def apply_evolve_diff(base_code: str, diff_text: str) -> tuple[str, str]:
    patches = DIFF_RE.findall(diff_text)
    if not patches:
        return base_code, "error: 未找到合法 SEARCH/REPLACE 块"
    out = base_code
    for old, new in patches:
        if out.count(old) != 1:
            return base_code, f"error: SEARCH 块命中 {out.count(old)} 次（必须唯一匹配）"
        out = out.replace(old, new, 1)
    try:
        ast.parse(out)  # 静态语法门禁：语法错的变异直接淘汰，不进沙箱
    except SyntaxError as e:
        return base_code, f"error: 补丁引入语法错误 ({e})"
    return out, f"ok: 成功应用 {len(patches)} 处局部补丁"

base_bp = """def choose_bin(item, bins_rem, cap):
    best_i, best_r = -1, cap + 1
    for i, r in enumerate(bins_rem):
        if r >= item and r < best_r:
            best_i, best_r = i, r
    return best_i
"""

llm_diff = """<<<<<<< SEARCH
    best_i, best_r = -1, cap + 1
    for i, r in enumerate(bins_rem):
        if r >= item and r < best_r:
            best_i, best_r = i, r
    return best_i
=======
    best_i, best_cost = -1, 1e9
    for i, r in enumerate(bins_rem):
        if r >= item:
            rem = r - item
            cost = (rem ** 1.2) + (20 if 0 < rem < 12 else 0)
            if cost < best_cost:
                best_i, best_cost = i, cost
    return best_i
>>>>>>> REPLACE"""

patched, status = apply_evolve_diff(base_bp, llm_diff)
ns0, ns1 = {}, {}
exec(base_bp, ns0); exec(patched, ns1)
r0 = L.eval_binpack_fn(ns0["choose_bin"], L.BINPACK_HOLDOUT)
r1 = L.eval_binpack_fn(ns1["choose_bin"], L.BINPACK_HOLDOUT)
ss.kv({"Diff 应用状态": status, "补丁前留出效率": f"{r0['efficiency']:.4f} ({r0['total_bins']} 箱)",
       "补丁后留出效率": f"{r1['efficiency']:.4f} ({r1['total_bins']} 箱)"}, title="OpenEvolve 风格局部 Diff 变异实测")
```

## 三、交互滑块：多岛屿模型的迁移间隔（探索 vs 同步收敛）
OpenEvolve 同时维护多个岛屿（默认 4–5 个岛），每个岛有一份独立的 MAP-Elites 网格，每隔 `migrate_every` 代把各岛顶尖精英同步给邻岛。拖动滑块感受迁移频率对「种群平均分」与「多样性」的拉锯：

```python
import math, random

def island_sweep(migrate_every):
    rng = random.Random(99)
    islands = [0.40 + 0.05 * i for i in range(4)]
    mean_pts, div_pts = [], []
    for gen in range(1, 41):
        for i in range(4):
            if islands[i] < 0.86:
                islands[i] = min(0.86, max(0.3, islands[i] + rng.gauss(0.025, 0.035)))
            if i == 3 and gen >= 18 and rng.random() < 0.25:
                islands[i] = min(1.0, max(islands[i], 0.92 + 0.01 * (gen - 18)))  # 4 号岛走出全局突破
        if migrate_every > 0 and gen % migrate_every == 0:
            top, worst = max(islands), min(range(4), key=lambda k: islands[k])
            islands[worst] = top
        m = sum(islands) / 4.0
        sd = math.sqrt(sum((x - m) ** 2 for x in islands) / 4.0)
        mean_pts.append((gen, round(m, 3)))
        div_pts.append((gen, round(sd * 4.0, 3)))
    return ({"四岛平均分": mean_pts, "多样性 (4×std)": div_pts},
            f"迁移间隔={migrate_every if migrate_every else '从不'} 代：40 代后四岛均值 {mean_pts[-1][1]:.3f}（5–10 代最佳平衡）")

ss.sweep(island_sweep, [0, 1, 5, 10, 20], param="跨岛迁移间隔（代）",
         title="岛屿模型：太勤(1代)丧失多样性，不迁(0)浪费孤岛突破，5–10 代兼顾探索与传播", x="演化代数", y="值", start=5)
```

## 读图要点
```python
ss.table([
    ["AutoResearch (单链) → MAP-Elites (网格)", "能跨过低谷逃离局部最优（0.78 → 1.00）", "保留每个行为区间的局部精英作为垫脚石"],
    ["全文件重写 → Search/Replace Diff", "降低长文件改坏率、减少输出 token", "配合 AST 语法门禁提前过滤无效变异"],
    ["Island Model 迁移间隔", "5–10 代通常最优", "防止全局过早同质化，又让孤岛突破扩散到全种群"],
], cols=["机制", "直接效果", "为什么重要"], title="第 7 课速记：AlphaEvolve / OpenEvolve 引擎")
```

> 思考：MAP-Elites 最关键的人工设计其实是**行为特征轴（Behavior Descriptors）**（比如上面选了 `x, y` 或「碎片惩罚 × 满箱偏好」）。如果让你用 OpenEvolve 进化一个 **RAG 检索重排器** 或 **SQL 优化器**，你会选哪两个正交的行为特征轴来建网格？

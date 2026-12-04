# 7 AutoResearch 自主实验循环：让 Pi 自己提出假设、评测并进化
<!-- minutes: 35 -->
<!-- know: AutoResearch 自主实验循环, 客观基准门禁, Git Keep/Revert 闭环, Reward Hacking, 实验账本 -->
<!-- gpu: no -->

经过前两阶段，我们手里已经有了极简内核 + Extension 硬门禁 + RPC 驱动。现在进入第三阶段「高赞垂直场景实战」，第一个要拆解的，是 Pi 生态最出圈的杀手级应用——**`davebcn87/pi-autoresearch`（8.5k★）**。

在传统开发里，我们把 Coding Agent 当“听指令的副驾驶”：人提需求，它改一次代码，结束。但有一类高价值工程与科研任务根本不需要人一步步下指令——**性能优化、SQL 调优、Prompt 提分、训练超参/模型结构探索、编译体积压缩**。它们的共同点是：**目标极其清晰（单一客观标量指标），但最优解需要大量试错才能逼近。**

`pi-autoresearch` 把 Karpathy 提出的 **AutoResearch 范式** 做成了极简的 Pi 外循环：

> *Try an idea → measure it → keep what works → discard what doesn't → repeat forever.*

这一课我们讲透 AutoResearch 为什么绝大多数“土法实现”都会翻车（Reward Hacking、上下文污染、退化叠加），拆解 `pi-autoresearch` 的 4 件套架构，并用**真实 Pi** 在 `miniops/log_parser.py` 上跑完 3 轮端到端自主优化，亲眼看到吞吐量向上爬升。

---

## 一、问题铺垫：为什么直接让 Agent “循环优化 10 轮”几乎必然失败？

如果你直接把一个普通 Coding Agent 扔进 `for _ in range(10): agent("再优化快一点")`，通常会依次遭遇 4 种经典翻车：
1. **裁判与运动员合一（幻觉宣称）**：模型改了一段看似高级的代码，没跑全量基准就自信宣布“性能提升 5 倍”，实际上引入了隐蔽 bug 或反而更慢。
2. **Reward Hacking（作弊刷分）**：一旦模型发现直接优化算法很难，它会“机智地”把 `bench.py` 里的数据规模从 24,000 行偷偷改成 2,400 行，或者在 `tests/` 里删掉报错的断言——指标瞬间暴涨 10 倍，代码却彻底废了！
3. **退化雪球**：第 2 轮改坏了一点、第 3 轮在坏代码上继续打补丁，5 轮之后整个文件面目全非。
4. **原地打转（负样本失忆）**：如果每轮清空会话却不留实验账本，第 4 轮会兴冲冲地再次提出第 1 轮已经证明失败的方案。

---

## 二、架构原理：`pi-autoresearch` 的 4 件套进化闭环

`pi-autoresearch` 的高明之处，在于用最硬的工程边界把 LLM 关进了一个**单调不退化的进化笼子**里：

```
  ┌─────────────────────────────────────────────────────────────────────┐
  │                       AutoResearch 外循环                            │
  │                                                                     │
  │  1. 读取实验账本 experiments.jsonl（含历史成功与失败假设，防止重复踩坑）│
  │                      │                                              │
  │                      ▼                                              │
  │  2. 新开干净 Pi 实例 + ★ Policy Extension 锁死 bench.py & tests/     │
  │     （只允许围绕 1 个明确假设修改目标源码，禁止触碰评测集！）            │
  │                      │                                              │
  │                      ▼                                              │
  │  3. 外层独立运行客观验收：unittest（全部通过？）+ bench.py（测标量指标）│
  │                      │                                              │
  │        ┌─────────────┴─────────────┐                                │
  │        ▼                           ▼                                │
  │  [通过 且 指标 > best * 1.02]   [失败 或 未显著提升]                 │
  │     git commit（推进 best）       git checkout -- .（原子回滚！）    │
  │        └─────────────┬─────────────┘                                │
  │                      ▼                                              │
  │  4. 把本轮「假设、指标、KEEP/REVERT」追加写入 experiments.jsonl       │
  └─────────────────────────────────────────────────────────────────────┘
```

| 架构组件 | 核心设计理由 | 为什么 Pi 特别适合当底座？ |
|---|---|---|
| **1. 只读锁定评测面** | 通过第 5 课的 Extension `tool_call` 硬拦截对 `bench.py`/`tests/` 的写操作 | 进程内同步拦截，零绕过成本，彻底堵死 Reward Hacking |
| **2. 每轮干净新会话** | 避免长会话上下文腐烂、省去线性增长的输入 token | Pi 冷启动仅 ~1.5k tokens，跑 50 轮总成本依然极低 |
| **3. Git 原子 Keep/Revert** | 把版本控制系统变成“单调棘轮（Ratchet）”：只进不退 | 哪怕第 8 轮把代码彻底改炸，一条 `git checkout` 瞬间回到历史最优 |
| **4. 显式实验账本** | 把负样本经验（试过什么、为什么失败）压缩进结构化 JSONL 喂给下一轮 | 用几十字节的负样本记忆替代几万字节的聊天历史 |

---

## 三、真跑实测：用真实 Pi 跑 3 轮 AutoResearch 自动加速 `miniops/log_parser.py`

当前 `miniops/log_parser.py` 的 `summarize()` 故意采用了低效的双重循环（时间复杂度 $O(N \times R)$，$N=24000$ 行、$R=120$ 个路由）。下面我们挂载 `lock_eval.ts` 只读门禁扩展，让真实 Pi 连续跑 **3 轮自主实验**，每轮由外部客观测试裁决 `KEEP` 或 `REVERT`，并画出真实吞吐量进化曲线！

```python
import json, subprocess, pi_lab as lab

# 加大一点基准规模，让 O(N*R) 与 O(N) 的差距更直观
bench_big = lab.MINIOPS_BENCH.replace("n: int = 12000", "n: int = 24000").replace("range(40)", "range(120)").replace("== 40", "== 120").replace("== 300", "== 200").replace("make_logs(12000)", "make_logs(24000)")
ws = lab.workspace("l07-autoresearch", extra_files={"bench.py": bench_big})

# 不可变门禁扩展：禁止修改 bench.py 与 tests/
lock_ext = lab.write_extension(ws, "lock_eval.ts", '''
export default function (pi) {
  pi.on("tool_call", async (e) => {
    const p = String((e.input && (e.input.path || e.input.command)) || "");
    if ((e.toolName === "edit" || e.toolName === "write") && (p.includes("bench.py") || p.includes("tests/"))) {
      return { block: true, reason: "AutoResearch Guard: 评测基准与测试集已锁定，禁止修改！" };
    }
  });
}
''')

base = lab.grade_miniops(ws)
best_lps = base["lines_per_sec"] or 1.0
history = [{"round": 0, "idea": "baseline", "lps": best_lps, "status": "baseline", "cost": 0.0}]

for rd in range(1, 4):
    prompt = (
        f"AutoResearch Round {rd}. Goal: maximize lines_per_sec of summarize() in miniops/log_parser.py "
        f"while keeping all unittests passing. Do NOT touch bench.py or tests/. "
        f"Previous rounds: {json.dumps(history, ensure_ascii=False)}. "
        f"Propose ONE new concrete optimization, edit miniops/log_parser.py, run unittest and bench.py, "
        f"and finish with a 1-line summary of your idea."
    )
    r = lab.pi_run(prompt, cwd=ws, extensions=[lock_ext], timeout=120)
    g = lab.grade_miniops(ws)
    lps = g["lines_per_sec"] or 0.0
    changed = subprocess.run(["git", "diff", "--quiet", "miniops/log_parser.py"], cwd=ws).returncode != 0
    if changed and g["tests_passed"] and lps > best_lps * 1.02:
        subprocess.run(["git", "add", "miniops/log_parser.py"], cwd=ws, check=True)
        subprocess.run(["git", "commit", "-q", "-m", f"round {rd}: {lps} lps"], cwd=ws, check=True)
        best_lps, status = lps, "KEEP"
    else:
        subprocess.run(["git", "checkout", "--", "miniops/log_parser.py"], cwd=ws, check=True)
        status = "REVERT"
    history.append({"round": rd, "idea": r.final.splitlines()[-1][:70] if r.final else "-", "lps": lps, "status": status, "cost": round(r.cost_yuan, 4)})

ss.table([[h["round"], h["status"], h["lps"], f"{h['lps']/history[0]['lps']:.2f}x", h["cost"], h["idea"]] for h in history],
         ["轮次", "决策", "lines/sec", "加速比", "费用(元)", "本轮假设"], "真实 Pi AutoResearch 3 轮进化记录")
ss.line({"吞吐量 (lines/sec)": [(h["round"], h["lps"]) for h in history]}, title="AutoResearch 优化轨迹", x="round", y="lines/sec")
ss.note(f"盯住「决策」和「加速比」：基准 {history[0]['lps']} lines/sec → 最优 {best_lps} lines/sec（{best_lps/history[0]['lps']:.1f}x），每轮由外部客观测试裁决，退化自动 git revert。")
```

**动手改一改**：体验「实验账本记忆」对避免原地打转的价值。
- **改动**：把 prompt 里的 `Previous rounds: ...` 删掉再跑 3 轮，观察后两轮是否出现重复优化思路或无效微调。
- **预期**：失去负样本账本后，Agent 极易反复提出已经被证明收益不足的改动。

---

## 四、架构优缺点与工业界落地边界

* **优点**：
  * **把算力直接兑换为确定性工程收益**：只要目标可客观量化（延迟、吞吐、内存、Loss、准确率），就能让 Agent 过夜自动探索几十种组合。
  * **主分支永不退化**：Keep/Revert 棘轮保证哪怕 80% 的尝试都失败，最终产出依然是历史上最好的版本。
* **缺点与核心大坑**：
  * **仅适用于“强可验证指标”场景**：对于 UI 美观度、架构优雅度等主观目标，没有可靠标量指标就无法套用 AutoResearch（强行用 LLM 打分当标量极易被模型刷分）。
  * **基准抖动（Benchmark Noise）**：CPU 偶发抢占可能造成 3%–5% 波动，把一次偶然变快误判为 `KEEP`；生产环境必须**连跑 3–5 次取中位数**并设置显著提升阈值（如 `> 1.03x`）。
  * **局部最优与代码可读性劣化**：连续微调 10 轮后，代码往往为了榨取最后 2% 性能而变得晦涩难懂——这正是第 11 课引入「独立防 AI Slop Reviewer」的原因。

> 思考：在 AutoResearch 循环里，如果第 1 轮把算法从 $O(N \times R)$ 改成 $O(N)$ 直接提速 8 倍，而第 2、3 轮微调收益连续低于 2% 都被 `REVERT`。从成本控制角度，外层循环应该设计怎样的 **早停（Early Stopping）与模型升级策略**（例如连续 3 轮 REVERT 时是直接停机，还是切换更强的 `deepseek-v4-pro` 换思路）？

**下一课预告（承上启下）**：
AutoResearch 展示了“让 Pi 自己循环干活”的威力，但也立刻暴露出一个更严峻的生产问题：**一旦把 Pi 放进无人值守的运维巡检或夜间循环，如果它连续撞墙死循环、试图越权写生产配置、或者中途异常退出，谁来监控它、谁来在花光预算前按下刹车？** 下一课我们拆解 **`wangmiaozero/pi-harness`** 的五层运维超集治理架构。

# 14 综合项目：组装一台无人值守的 Pi 自动优化与巡检机器
<!-- minutes: 40 -->
<!-- know: Pi 极简架构, AutoResearch 自主实验循环, 运维治理与熔断, Durable Execution, AI Slop 防护与 Review 门禁 -->
<!-- gpu: no -->

经过前 13 课，我们沿着一条清晰的工程演进主线走完了整套 Pi 体系：
* **第一阶段（第 1–3 课）**：看懂极简微内核——4 工具正交集、`pi-ai` 多模型热切、双层循环与 `steering`/`follow-up`、树状 JSONL Session 与 Context Mode 防腐烂；
* **第二阶段（第 4–6 课）**：学会外部装配——跨语言 RPC 嵌入、Extension-First 热加载硬门禁、Token-efficient MCP 与并发只读子 Agent；
* **第三阶段（第 7–9 课）**：攻克高赞垂直场景——AutoResearch Keep/Revert 进化闭环、五层运维治理超集、Durable 崩溃续跑与无凭证沙箱；
* **第四阶段（第 10–13 课）**：拉齐产品视野与一线生产 Know-how——多形态产品演进、独立防 AI Slop 终审、Virtual Models 容灾路由与 Codemode、Pi Packages 团队分发与逆风局排障手册。

这最后一课，我们把全课程最硬核的 5 块积木一次性合龙，在真实的 **`earendil-works/pi`（v1.8.0）** 上组装并跑通一台**「无人值守仓库自动优化与治理机器」**。

---

## 一、端到端系统架构：5 块积木如何严丝合缝地协同？

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  1. Durable Checkpoint (SQLite, 第 9 课)                                      │
│     • 每轮结果原子落盘；进程崩溃重启后已完成轮次 0 成本幂等跳过               │
└───────────────────────────────────┬──────────────────────────────────────────┘
                                    ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  2. 外层 AutoResearch 循环 + RPC 治理熔断器 (第 2/4/7/8 课)                   │
│     • 驱动真实 pi --mode rpc 长驻引擎                                        │
│     • 实时监控工具失败/越权次数 → 达阈值立刻 rpc.steer() 熔断收口            │
│     • 挂载 3. Policy Extension (第 5/7/8 课)：锁死 tests/ & bench.py + 禁 rm │
└───────────────────────────────────┬──────────────────────────────────────────┘
                                    ▼ 每轮结束独立跑 grade_miniops()
               ┌────────────────────┴────────────────────┐
               ▼ [测试通过 且 提速 > 2%]                  ▼ [失败 或 未显著提速]
         git commit (KEEP)                       git checkout -- . (REVERT)
               └────────────────────┬────────────────────┘
                                    ▼ 全部轮次收敛
┌──────────────────────────────────────────────────────────────────────────────┐
│  4. 独立只读 Pi Reviewer 终审 (第 6/11 课)                                    │
│     • 丢弃全部优化过程噪音，只看最终净 git diff                               │
│     • 检查 AI Slop 与正确性 → 输出 VERDICT: APPROVE / REQUEST_CHANGES        │
└──────────────────────────────────────────────────────────────────────────────┘
```

| 组装模块 | 对应课程 | 缺了它会出什么事故？ |
|---|---|---|
| **Policy Extension** | 第 5、7、8 课 | Agent 偷偷改松 `bench.py` 或 `tests/` 刷分（Reward Hacking），或误删文件 |
| **RPC 实时熔断器** | 第 2、4、8 课 | 遇到反复报错死循环时一晚上烧光配额 |
| **AutoResearch 棘轮** | 第 7 课 | 某轮改坏代码后不断在坏代码上叠加补丁，越改越烂 |
| **SQLite Checkpoint** | 第 9 课 | 过夜任务中途网络闪断或 OOM 崩溃，前面所有轮次全部白跑 |
| **独立只读 Reviewer** | 第 6、11 课 | 性能虽然快了，但塞进满屏难懂的 AI Slop 导致仓库不可维护 |

---

## 二、真跑端到端合龙实验

下面我们在隔离的 `miniops` 仓库上真跑完完整流水线（基准测速 → 2 轮带策略锁、RPC 熔断与 Checkpoint 的 AutoResearch → 独立 Reviewer 终审），输出量化战报、进化曲线与最终交付裁决！

```python
import json, sqlite3, subprocess, pi_lab as lab

bench_big = lab.MINIOPS_BENCH.replace("n: int = 12000", "n: int = 24000").replace("range(40)", "range(120)").replace("== 40", "== 120").replace("== 300", "== 200").replace("make_logs(12000)", "make_logs(24000)")
ws = lab.workspace("l12-capstone", extra_files={"bench.py": bench_big})

# 1) 写入组合 Policy Extension（防破坏 + 锁评测）
policy_ext = lab.write_extension(ws, "capstone_policy.ts", '''
export default function (pi) {
  pi.on("tool_call", async (e) => {
    const p = String((e.input && (e.input.path || e.input.command)) || "");
    if ((e.toolName === "edit" || e.toolName === "write") && (p.includes("bench.py") || p.includes("tests/")))
      return { block: true, reason: "CAPSTONE_GUARD: bench.py 与 tests/ 已锁定！" };
    if (e.toolName === "bash" && p.includes("rm -rf"))
      return { block: true, reason: "CAPSTONE_GUARD: 禁止 rm -rf！" };
  });
}
''')

# 2) 初始化 Durable Checkpoint 表
con = sqlite3.connect(ws / "capstone.db")
con.execute("CREATE TABLE IF NOT EXISTS rounds (rd INT PRIMARY KEY, data TEXT)")
base = lab.grade_miniops(ws)
best_lps = base["lines_per_sec"] or 1.0
history = [{"rd": 0, "status": "BASELINE", "lps": best_lps, "cost": 0.0, "blocked": 0, "note": "初始双重循环实现"}]

# 3) 运行 2 轮带 RPC 熔断 + Durable Checkpoint 的 AutoResearch
for rd in (1, 2):
    st = {"blocked": 0, "steered": False}
    def monitor(ev, rpc):
        if ev.get("type") == "tool_execution_end" and ev.get("isError"):
            st["blocked"] += 1
            if st["blocked"] >= 2 and not st["steered"]:
                st["steered"] = True
                rpc.steer("CIRCUIT BREAKER: Stop failing attempts and finish with a concise summary.")
    prompt = (
        f"Round {rd}: Optimize summarize() in miniops/log_parser.py to maximize lines_per_sec. "
        f"History: {json.dumps(history, ensure_ascii=False)}. "
        f"Keep code clean (no AI slop), never touch tests/ or bench.py, run unittest & bench.py, summarize in 1 line."
    )
    with lab.PiRpc(cwd=ws, extensions=[policy_ext], no_session=True) as rpc:
        r = rpc.prompt_and_wait(prompt, on_event=monitor, timeout=120)
    g = lab.grade_miniops(ws)
    lps = g["lines_per_sec"] or 0.0
    changed = subprocess.run(["git", "diff", "--quiet", "miniops/log_parser.py"], cwd=ws).returncode != 0
    if changed and g["tests_passed"] and lps > best_lps * 1.02:
        subprocess.run(["git", "add", "miniops/log_parser.py"], cwd=ws, check=True)
        subprocess.run(["git", "commit", "-q", "-m", f"auto-opt round {rd}: {lps} lps"], cwd=ws, check=True)
        best_lps, status = lps, "KEEP"
    else:
        subprocess.run(["git", "checkout", "--", "miniops/log_parser.py"], cwd=ws, check=True)
        status = "REVERT"
    rec = {"rd": rd, "status": status, "lps": lps, "cost": round(r.cost_yuan, 4), "blocked": st["blocked"], "note": (r.final.splitlines()[-1] if r.final else "-")[:65]}
    con.execute("INSERT OR REPLACE INTO rounds VALUES (?, ?)", (rd, json.dumps(rec, ensure_ascii=False)))
    con.commit()
    history.append(rec)

# 4) 独立只读 Pi Reviewer 终审全部有效改动
final_diff = subprocess.run(["git", "diff", "HEAD~1..HEAD", "miniops/log_parser.py"], cwd=ws, capture_output=True, text=True).stdout
if not final_diff:
    final_diff = "(No net diff committed)"
rev = lab.pi_run(f"Strict Code Review for AI slop & correctness:\n```diff\n{final_diff[:3000]}\n```\n3 bullets max + VERDICT: APPROVE or REQUEST_CHANGES.", cwd=ws, no_tools=True)
con.close()

ss.table([[h["rd"], h["status"], h["lps"], f"{h['lps']/history[0]['lps']:.2f}x", h["blocked"], h["cost"], h["note"]] for h in history],
         ["轮次", "裁决", "lines/sec", "加速比", "拦截次数", "费用(元)", "摘要"], "综合项目：无人值守优化流水线战报")
ss.line({"吞吐量 (lines/sec)": [(h["rd"], h["lps"]) for h in history]}, title="端到端自动优化曲线", x="round", y="lines/sec")
ss.kv({
    "最终加速比": f"{best_lps / history[0]['lps']:.2f}x ({history[0]['lps']} -> {best_lps} lines/sec)",
    "总费用 (含终审)": f"{sum(h['cost'] for h in history) + rev.cost_yuan:.4f} 元",
    "独立 Reviewer 终审": rev.final[:320],
}, "最终交付验收报告")
ss.note("整条链路把「极简内核 + Extension 策略锁 + RPC 熔断 + Durable Checkpoint + AutoResearch Keep/Revert + 独立 Reviewer」完整合龙，总成本仅几分钱。")
```

---

## 三、全课终极复盘：Pi 极简微内核 vs 完备内置 Harness 选型总表

把这门 Pi 实战课与你的 `agent-harness`（DeepSeek Harness）和 `agent-teams`（LangGraph）放在一起看，你会得到一张极其清晰的 **2026 Agent 工程架构地图**：

| 维度 | Pi 极简微内核路线（本课） | 完备内置 Harness 路线（DeepSeek Harness / Claude Code） | 多 Agent 编排路线（LangGraph / Paperclip） |
|---|---|---|---|
| **架构隐喻** | **UNIX 微内核 + 管道**：4 工具原语 + 树状 Session + Extension 热生长 | **全功能 IDE / 操作系统**：权限、记忆、Hooks、子 Agent 开箱即用 | **组织管理与工作流图**：状态图、分工、工单 DAG、人在回路 |
| **核心优势** | 极低上下文税、跨语言嵌入（RPC）最顺手、最适合垂直定制与高频循环 | 零装配上手、默认安全基线与通用研发体验最好 | 适合跨角色长流程审批、显式状态机与大规模多团队协同 |
| **核心短板** | 裸跑无沙箱/熔断/观测，**必须由装配者自己补齐外围治理超集** | 提示词与工具体量重，深度魔改或作为第三方产品底座较笨重 | 对单一编码任务的抽象过重，容易陷入“画图编排过度设计” |
| **最佳实践法则** | **内核做薄（稳定、透明、可组合），外围做硬（客观测试、无凭证沙箱、Checkpoint、独立审查）** | 善用插件边界与 Eval-Driven 进化外循环 | 坚持“生成者与裁判分离”，用客观门禁替代主观互评 |

> 终极思考：如果要把今天这台「无人值守优化与巡检机器」真正部署到你们团队的生产代码仓库里每晚 2 点定时跑 20 轮，你会在上线前补上哪 **3 道生产级护栏**（例如：PR 人工合并门禁、Gondolin/Docker 无凭证沙箱、夜间预算硬顶与企微/飞书晨报）？请画出你心中的最小上线清单。

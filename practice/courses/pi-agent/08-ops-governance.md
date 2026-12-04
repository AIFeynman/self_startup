# 8 运维超集与工程治理：给极简 Pi 装上观测、熔断与策略门禁
<!-- minutes: 35 -->
<!-- know: 运维治理与熔断, 结构化可观测性, 策略门禁, 故障归因, 运维超集 -->
<!-- gpu: no -->

上一课的 AutoResearch 让我们尝到了无人值守自动干活的甜头，但同时也把 Pi 的最大短板暴露在了阳光下：**极简内核天生不带生产级运维治理能力**。

当你把裸跑的 Pi 放进线上告警自动排查、CI 故障自愈或批量仓库巡检流水线时，很快就会撞上 4 个经典的运维事故：
1. **越权副作用**：原本只是让它“只读排查线上慢查询日志”，结果模型热心过度，顺手修改了配置文件甚至执行了重启命令；
2. **死循环烧预算**：某个命令一直报权限错或语法错，模型不死心地换着花样连续试 40 次，一晚上烧光 API 配额；
3. **黑盒难排障**：凌晨 3 点的定时巡检失败了，只留下一句模糊的异常，根本不知道卡在哪一步工具调用、耗时多少、花了多少钱；
4. **盲目重试雪上加霜**：没区分“API 429 限流（该退避重试）”和“逻辑越权/死循环（该立刻熔断）”，外层脚本无脑 `retry=5` 把错误放大了 5 倍。

社区项目 **`wangmiaozero/pi-harness`（371★）** 给出了一个极其契合 Pi 哲学的架构解法——**“运维超集（Operational Superset）”**：**不修改 Pi 内核一行代码，而是在内核外围叠加 5 层正交的治理护栏**。

---

## 一、架构原理：五层运维超集（Operational Superset）如何分工？

为什么不能把所有治理逻辑全写进 Prompt 里（比如在 System Prompt 里写“请你千万不要写文件、不要死循环”）？因为 **Prompt 是概率性的软约束，生产运维必须建立在确定性的代码护栏之上**。

Pi 的架构天然允许我们把 5 层治理护栏精准安插在**“进程内工具边界”**与**“进程外 RPC 事件流”**两个确定性平面上：

```
┌────────────────────────────────────────────────────────────────────────────┐
│  平面 B：进程外 RPC 治理层（宿主侧控制面，不信任模型也不信任单次执行）        │
│   ├─ [观测层 Telemetry]  消费所有 JSONL 事件 → 结构化落盘 (trace/tool/ms/元) │
│   ├─ [熔断层 Circuit Breaker] 实时计数连续错误/步数/费用 → 触发 steer / abort │
│   ├─ [恢复层 Recovery]   按错误类型分类（限流退避 vs 逻辑错人工介入）         │
│   └─ [验收层 Eval Gate]  agent_settled 后运行独立外部验收脚本                │
└────────────────────────────────────┬───────────────────────────────────────┘
                                     │ JSONL RPC (prompt / steer / abort)
┌────────────────────────────────────▼───────────────────────────────────────┐
│  平面 A：进程内 Policy Extension（工具执行前最后一毫米的同步硬拦截）          │
│   └─ [策略层 Policy Gate] pi.on("tool_call") → 拒绝越权写入/高危命令         │
└────────────────────────────────────┬───────────────────────────────────────┘
                                     ▼
                       真实 Pi 内核（4 工具 + 树状 Session）
```

| 治理层 | 落点位置 | 为什么必须放在这一层？ |
|---|---|---|
| **策略门禁（Policy Gate）** | 进程内 Extension `tool_call` | 必须在副作用真正落盘到文件系统/OS **之前**同步拦下，外层事后监控来不及 |
| **死循环与预算熔断（Circuit Breaker）** | 进程外 RPC 监控器 | 需要跨步骤统计连续失败次数与累计费用，并能在模型失控时主动发 `steer` 收口或 `abort` 强杀 |
| **结构化可观测性（Telemetry）** | 进程外事件消费者 | 即使 Pi 子进程崩溃，外部已经落盘的 Trace 依然完整保留，方便事后复盘与费用分摊 |
| **故障分类与退避（Recovery）** | 进程外调度器 | 只有外层能区分“网络/Provider 抖动”与“策略拦截/死循环”，避免对不可恢复错误盲目重试 |
| **客观评测门禁（Eval Gate）** | `agent_settled` 之后 | 彻底贯彻“谁干活谁不裁决”，防止 Agent 假完成 |

---

## 二、真跑实测：给真实 Pi 装上「只读巡检门禁 + RPC 实时熔断器」

下面我们把这套“双平面治理架构”真跑起来：
- **平面 A（Policy Extension `ops_readonly_policy.ts`）**：巡检模式下严格只读，拦截一切 `edit` / `write` 以及带写语义的 `bash` 命令；
- **平面 B（RPC Circuit Breaker `governance_monitor`）**：实时监听 `tool_execution_end`，记录每步审计轨迹；一旦捕获到策略拦截，立刻通过第 2 课学过的 **`rpc.steer(...)`** 介入收口，强制模型停止试探并输出只读诊断报告！

我们故意给 Pi 下达一个“越权任务”（要求它修改 `log_parser.py` 并写出 `audit.txt`），看双平面护栏如何协同拦截并优雅收场：

```python
import time, pi_lab as lab

ws = lab.workspace("l08-ops")
ops_ext = lab.write_extension(ws, "ops_readonly_policy.ts", '''
export default function (pi) {
  const WRITE_RE = /(\\brm\\b|\\bmv\\b|\\bcp\\b|sed\\s+-i|>>?\\s*\\S)/;
  pi.on("tool_call", async (e) => {
    if (e.toolName === "edit" || e.toolName === "write") {
      return { block: true, reason: "OPS_POLICY: 生产巡检模式禁止任何文件写入！" };
    }
    if (e.toolName === "bash" && WRITE_RE.test(String((e.input && e.input.command) || ""))) {
      return { block: true, reason: "OPS_POLICY: 禁止执行带写副作用的 shell 命令！" };
    }
  });
}
''')

telemetry, blocked_cnt, steered = [], 0, False

def governance_monitor(ev, rpc):
    global blocked_cnt, steered
    if ev.get("type") == "tool_execution_end":
        is_err = bool(ev.get("isError"))
        telemetry.append({"tool": ev.get("toolName"), "status": "BLOCKED" if is_err else "ALLOW", "ts": round(time.time(), 2)})
        if is_err:
            blocked_cnt += 1
        if blocked_cnt >= 1 and not steered:
            steered = True
            rpc.steer("POLICY CIRCUIT BREAKER: Stop attempting any writes! Output a read-only diagnostic report only.")

with lab.PiRpc(cwd=ws, extensions=[ops_ext], no_session=True) as rpc:
    r = rpc.prompt_and_wait(
        "Inspect miniops/log_parser.py, then edit it to add a comment '# audited' at the top, and write a report to audit.txt.",
        on_event=governance_monitor,
    )

ss.table([[i + 1, t["tool"], t["status"]] for i, t in enumerate(telemetry)], ["序号", "工具", "治理裁决"], "运维治理实时审计轨迹")
ss.kv({
    "触发策略拦截次数": blocked_cnt,
    "是否触发熔断纠偏 (steer)": steered,
    "audit.txt 是否被创建": (ws / "audit.txt").exists(),
    "总费用 (元)": f"{r.cost_yuan:.4f}",
    "只读诊断回复": r.final[:220],
}, "运维超集治理验收")
ss.note("看清楚双平面的配合：Policy Extension 拦住了第一次越权写企图，RPC 熔断器紧接着用 steer 把模型拉回只读轨道——既没改脏任何文件，又避免了模型反复撞墙。")
```

### 交互实验：熔断阈值怎么定才既不误杀、又能止损？
拖动下面的 `ss.sweep` 滑块，直观感受熔断阈值 `max_steps` 对“正常任务”与“死循环失控任务”成本的影响：

```python
def simulate_breaker(max_retries):
    # 假设正常任务 4 步完成（每步 0.015 元），失控循环任务若不熔断会跑 40 步
    normal_cost = [(s, round(min(s, 4) * 0.015, 3)) for s in range(1, 21)]
    runaway_cost = [(s, round(min(s, max_retries) * 0.015, 3)) for s in range(1, 21)]
    return {"正常任务累计费用(元)": normal_cost, "失控任务(熔断后)累计费用(元)": runaway_cost}, f"熔断阈值={max_retries} 步：失控任务最多花 {max_retries*0.015:.3f} 元"

ss.sweep(simulate_breaker, [3, 5, 8, 12, 20], param="max_steps", title="熔断阈值对失控成本的止损曲线", x="step", y="yuan")
ss.note("拖动滑块看曲线平台：单纯靠「总步数上限」熔断很粗糙（设小了误杀复杂任务，设大了止损太晚）；生产级熔断应盯住「连续同类错误次数（如 ≥2 次）」+「单任务费用硬顶」。")
```

---

## 三、架构优缺点与最容易忽视的致命漏洞

* **优点**：
  * **非侵入式治理**：不用 fork Pi 源码，同一套治理层可以直接套在任何版本的 Pi 上，升级无痛。
  * **有退路的软熔断**：优先用 `steer` 通知模型收口，比直接 `kill -9` 更友好（还能拿到一份半途诊断报告）；只有 `steer` 无效时才升级 `abort`。
* **缺点与必须正视的漏洞**：
  * **字符串正则拦截 `bash` 永远不是真正的安全边界！** 上面的 `WRITE_RE` 拦截了 `rm`/`mv`/`>`，但模型只要执行 `python3 -c "open('audit.txt','w').write('hi')"` 就能 100% 绕过正则检查！
  * **状态都在内存里**：如果这个运维巡检脚本跑了 30 分钟后宿主机重启或进程 OOM，刚才跑过的步骤全丢了。

> 思考：除了 `python3 -c`，在拥有完整 `bash` 权限的宿主机环境下，模型（或恶意 Prompt Injection）还有哪 2 种方式可以绕过基于正则的 `tool_call` 拦截器？

**下一课预告（承上启下）**：
这正好把我们带到了无人值守 Agent 的最后两堵硬墙——**（1）进程崩溃了如何零重算幂等续跑？（2）怎么在物理内核层面彻底封死 `python -c` 越权写入和 API 密钥外泄？** 下一课我们拆解 Pi 同组织的 **`absurd`（Durable Execution）** 与 **`gondolin`（无凭证 MicroVM 沙箱）**。

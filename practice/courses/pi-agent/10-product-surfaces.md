# 10 同一内核的多种产品形态：oh-my-pi、OpenClaw 与 HarnessRouter
<!-- minutes: 30 -->
<!-- know: 多形态产品演进, Hash-anchored Edits, LSP/DAP 集成, Unified Harness Protocol, 微内核生态 -->
<!-- gpu: no -->

走到这里，我们已经从零把 Pi 的内核、扩展、AutoResearch、运维治理、持久续跑与沙箱全部打通。现在把视角拉高一层，看一个在开源史上非常有意思的架构现象：

**为什么 `earendil-works/pi`（125k★）自己保持极简，却在外部催生出了 `openclaw`（395k★）、`oh-my-pi`（40k★）、`pi-web`（8.5k★）、`PI-Desktop`（8.4k★）以及 `HarnessRouter`（4.6k★）等完全不同形态的明星产品？**

这一课我们横向解剖这 5 种产品形态在“Pi 微内核之上到底多加了什么、放弃了什么”，并把第 1 课留下的伏笔收回来——亲手复现 `oh-my-pi` 最著名的一项底层编辑创新：**Hash-anchored Edits（行哈希锚点编辑）**。

---

## 一、架构全景：从“微内核”向上生长的 5 条演进分叉

把这几个高星项目放在同一张分层图里，你能清晰看到 **“内核做薄，产品做厚”** 的生态分工：

```
                     ┌─ [个人多通道 OS]    openclaw (395k★)     : IM 网关 + 跨设备记忆 + 定时唤醒
                     ├─ [IDE 级重型编码]   oh-my-pi (40k★)      : 31 工具 + 14 LSP + 28 DAP + Rust 核心
  earendil-works/pi ─┼─ [可视化工作台]     pi-web / PI-Desktop  : Web/Electron 壳 + 多会话面板 + 插件 UI
  (极简 4 工具内核)   ├─ [垂直自治循环]     pi-autoresearch / 运维超集 : 客观基准 + 治理熔断 + Durable
                     └─ [多引擎统一路由]   HarnessRouter (4.6k★): UHP 统一协议，路由 Pi/Codex/Claude/DSH
```

| 产品形态 | 核心增量能力 | 解决的痛点 | 相比裸 Pi 的代价（缺点） |
|---|---|---|---|
| **裸 Pi（基准底座）** | 4 工具 + 树状 Session + Extension | 极致透明、低上下文税、任意嵌入 | 无开箱即用权限/IDE/多通道能力，需自行装配 |
| **`oh-my-pi`（厚发行版）** | 接入 14 种 **LSP**（跳转定义、实时类型报错）+ 28 种 **DAP**（断点单步调试）+ Hash-anchored Edits + ~80k 行 Rust 核心 | 大型复杂代码库里，纯靠 `read/edit/bash` 经常盲人摸象、改完才知类型错 | 代码体量暴增、定制门槛变高，失去了 Pi 的极致轻盈感 |
| **`openclaw`（个人 OS）** | 把 Pi 藏在 WhatsApp / Telegram / 桌面网关后面，加长期记忆与定时触发 | 让非终端用户随时随地发一句话就能让 Agent 调本机/云端干活 | 攻击面随通道数量激增，极度依赖权限隔离与防 Prompt Injection |
| **`pi-web` / `PI-Desktop`** | 用 Web/Electron 接管 RPC 事件流，呈现 Diff 视图与多任务分屏 | 降低终端操作门槛，方便团队并行监管多条 Agent 轨迹 | 需维护前后端状态同步、断线重连与 Extension UI 协议转发 |
| **`HarnessRouter`（元路由）** | 实现 **Unified Harness Protocol（UHP）**，一套 OpenAI 兼容 API 背后自由切换 Pi / Codex / Claude / Hermes / DSH | 避免企业平台被单一 Coding Agent 厂商绑定，按任务类型动态路由最优引擎 | 多一层抽象必然抹平各家特色功能（最小公分母效应） |

---

## 二、硬核技术深潜：为什么 `oh-my-pi` 要把 `edit` 升级为 Hash-anchored Edits？

还记得第 1 课留下的思考题吗？Pi 原生的 `edit` 工具采用 **精确文本替换（Exact Text Replacement）**：要求模型传一个 `oldText`，且 `oldText` 必须在文件里**精确且唯一匹配**。

这种设计在小文件里很干净，但在大型工程里会高频踩中 3 个痛点：
1. **重复片段歧义**：两个函数里都有 `if not x: return None`，模型只传这两行就匹配到 2 处报错；为了凑唯一性，模型不得不抄写前后 15 行无关上下文，**白白浪费大量昂贵的输出 token**。
2. **空白与缩进错配**：模型默写旧代码时少敲一个空格或把 Tab 写成 4 空格，直接匹配失败，被迫再多跑一轮重试。
3. **文件并发漂移**：如果外部格式化工具或另一个并行任务在文件顶部插了一行注释，按纯行号替换（`replace line 8`）就会悄悄改错到第 7 行！

**Hash-anchored Edits 的优雅解法**：
- 在 `read` 返回文件内容给模型时，为每一行自动加上 **行号 + 3 位内容短哈希**（例如 `08#6a9 |         return None`）；
- 模型调用编辑工具时，只需传 `(line=8, hash="6a9", new_text="        return 0")`——**零旧文本抄写**；
- 落盘前校验第 8 行当前哈希是否仍等于 `6a9`：只要被人插入过行，哈希立刻不匹配并安全拒改！

下面我们用 25 行 Python 实测对比两种编辑协议在「重复片段」与「文件并发漂移」两个经典陷阱里的表现：

```python
import hashlib, pi_lab as lab

sample = """def step_a(x):
    if not x:
        return None
    return x * 2

def step_b(x):
    if not x:
        return None
    return x + 1
"""

def annotate_hashlines(text: str) -> list[str]:
    return [f"{i:02d}#{hashlib.md5(ln.encode()).hexdigest()[:3]} | {ln}" for i, ln in enumerate(text.splitlines(), 1)]

def apply_exact_edit(text: str, old: str, new: str) -> str:
    cnt = text.count(old)
    if cnt != 1:
        return f"FAILED (匹配 {cnt} 处，要求唯一匹配)"
    return "OK"

def apply_hash_edit(text: str, line_no: int, expect_hash: str, new_line: str) -> str:
    lines = text.splitlines()
    actual = hashlib.md5(lines[line_no - 1].encode()).hexdigest()[:3]
    if actual != expect_hash:
        return f"CONFLICT (期望 #{expect_hash}，实际 #{actual}，安全拒改)"
    return "OK (零上下文抄写，精准命中)"

annotated = annotate_hashlines(sample)
target_line = annotated[7]  # 第 8 行：step_b 里的 return None
h8 = target_line.split("#")[1].split(" ")[0]
drifted = "# new header comment\n" + sample  # 模拟文件顶部被人插了一行

rows = [
    ["修改重复代码 `return None`", apply_exact_edit(sample, "        return None", "        return 0"), apply_hash_edit(sample, 8, h8, "        return 0")],
    ["文件被他人插入 1 行后修改", apply_exact_edit(drifted, "        return None", "        return 0"), apply_hash_edit(drifted, 8, h8, "        return 0")],
]
ss.code("\n".join(annotated), lang="text", title="Hash-anchored 视图（模型看到的带锚点代码）")
ss.table(rows, ["测试场景", "原生 exact edit", "Hash-anchored edit"], "两种编辑协议的鲁棒性对比")
ss.note("原生 exact edit 的优点是读文件零噪音、协议极简；Hash-anchored edit 则用每行多 6 字节输入，换来了「零重复歧义 + 防并发漂移 + 省输出 token」。")
```

**动手改一改**：把 `apply_exact_edit` 的 `old` 扩充成 3 行上下文（带上 `def step_b(x):`）再跑一次，体会两种协议在“输入噪音 vs 输出 token 与重试率”之间的精确权衡。

---

## 三、选型心法：何时用裸 Pi，何时上厚封装？

* **选裸 Pi + 2–3 个定制 Extension**：你在做**垂直领域专用 Agent**（AutoResearch、专用运维巡检、内部数据管道），最看重提示词完全透明、低成本和自主可控。
* **选 `oh-my-pi` 类重型发行版**：你的核心诉求是**复杂大型代码库的日常编码**，LSP/DAP 提供的编译器级语义反馈能把一次改对率显著拉高。
* **选 `HarnessRouter` 类元路由**：你在建设企业级 AI 研发平台，需要统一审计、计费并在多家 Harness 之间按场景动态切换。

> 思考：为什么 `earendil-works/pi` 宁愿让 `oh-my-pi` 成为一个独立维护的 40k★ 发行版，也不把 31 个工具、LSP、DAP 全部合进 Pi 主干？这和 Linux 内核 vs Ubuntu/Android 发行版的分工有什么异曲同工之处？

**下一课预告（承上启下）**：
不管外层套了多炫的产品壳、编辑工具多精准，无人值守的 Coding Agent 还有一个全行业共同的终极敌人——**AI Slop（看似能跑、实则腐化代码库的垃圾代码）**。第 11 课我们拆解 **`earendil-works/pi-review`** 与「生成者/审查者分离」门禁，把人类的工程品位固化进自动化验收里。

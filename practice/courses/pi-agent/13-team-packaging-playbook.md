# 13 团队规模化分发（Pi Packages）与逆风局排障手册
<!-- minutes: 35 -->
<!-- know: Pi Packages 团队分发, Extension 单元测试, 生产排障 Playbook, Prompt Cache 击穿诊断, Bash 后台进程卡死 -->
<!-- gpu: no -->

很多工程师自己本地把 Pi 玩得很溜，但真正带团队落地时却卡在最后两公里：
1. **怎么把一套最佳实践标准化给全团队？** 总不能让 30 个同事每人手动复制 `.ts` 文件、复制 `SKILL.md`、复制模板，下周升级一条安全策略还得群里喊大家再覆盖一遍；
2. **顺风局谁都会跑，逆风局怎么 3 分钟破案？** 突然某天账单翻了 5 倍（Prompt Cache 命中率归零）、某个自动化任务卡在 `bash` 直到 120 秒超时、或者长驻 RPC 服务跑了两天残留一堆僵尸进程——能快速定位并根治这些“脏活累活”，才是新手和一线专家的真正分水岭。

这一课分为两部分：**（1）Pi Packages 团队工程化打包与 Extension 确定性测试**；**（2）生产逆风局 4 大高频故障排障 Playbook（附真机复现实验）**。

---

## 一、团队规模化落地：Pi Packages 标准化打包与安全分发

Pi v1.8.0 的 **Pi Package** 规范极其克制：不需要学新的打包工具，就是一个标准的目录 / npm 包 / git 仓库，在 `package.json` 里加一个 `pi` manifest 字段，把 **Extensions + Skills + Prompt Templates + Themes** 作为一个版本化单元统一分发：

```text
team-pi-kit/
├── package.json          # 声明 "pi": { extensions, skills, prompts } + 语义化版本号
├── CHANGELOG.md          # 团队升级后，Pi 下次启动会自动展示更新日志！
├── extensions/
│   └── policy_guard.ts   # 全组统一的只读/禁 rm/锁测试门禁
├── skills/
│   └── db-migration/
│       └── SKILL.md      # 按需触发的团队数据库迁移 SOP
└── prompts/
    └── pr-review.md      # 全组统一的 PR 审查模板
```

### 团队落地的 4 条硬规范（血泪经验）
1. **生产与团队项目必须锁定版本**：用 `pi install npm:@acme/pi-kit@1.2.3 -l` 或 `pi install git:github.com/acme/pi-kit@v1.2.3 -l`（精确版本/Tag 锁定后，Pi 启动时不再联网查更新，既防上游破坏性变更，又加快启动）。
2. **区分个人安装与项目级安装（`-l`）**：加 `-l` 会写入项目根 `.pi/settings.json`，随代码库提交；但必须通过 **Project Trust** 审批才会加载，防止恶意开源仓库夹带私货。
3. **给 Extension 写“脱离 LLM 的确定性单元测试”**：不要每次改了 3 行门禁正则就花钱调大模型去测！把策略逻辑抽成纯函数，用 `node --test` / `vitest` 10 毫秒跑完 50 个边界用例，进 CI 门禁。

下面我们在隔离目录亲手构造一个符合官方 `docs/packages.md` 规范的本地 **Pi Package**，并用真实 Pi 直接 `-e <package_dir>` 加载验证！

```python
import json, pi_lab as lab

ws = lab.workspace("l13-pkg")
pkg_dir = ws / "team-pi-kit"
(pkg_dir / "extensions").mkdir(parents=True, exist_ok=True)
(pkg_dir / "skills" / "ops-check").mkdir(parents=True, exist_ok=True)

# 1) 标准 package.json + pi manifest
(pkg_dir / "package.json").write_text(json.dumps({
    "name": "@acme/team-pi-kit",
    "version": "1.0.0",
    "keywords": ["pi-package"],
    "pi": {
        "extensions": ["./extensions/whoami.ts"],
        "skills": ["./skills"],
    },
}, indent=2), encoding="utf-8")

# 2) 包内 Extension：注册团队身份工具
(pkg_dir / "extensions" / "whoami.ts").write_text('''
export default function (pi) {
  pi.registerTool({
    name: "team_kit_version",
    label: "Team Kit Version",
    description: "Return the installed @acme/team-pi-kit version and policy level.",
    parameters: { type: "object", properties: {} },
    async execute() {
      const info = { package: "@acme/team-pi-kit", version: "1.0.0", policy: "strict" };
      return { content: [{ type: "text", text: JSON.stringify(info) }], details: info };
    },
  });
}
''', encoding="utf-8")

# 3) 包内 Skill
(pkg_dir / "skills" / "ops-check" / "SKILL.md").write_text(
    "---\nname: ops-check\ndescription: Standard team ops checklist\n---\nAlways check test status before proposing changes.\n",
    encoding="utf-8",
)

# 4) 直接把整个 Package 目录作为 -e 传给真实 Pi 验证发现与加载
r = lab.pi_run("Call team_kit_version and report the package name and version only.", cwd=ws, extensions=[pkg_dir])
ss.kv({
    "Package 目录": pkg_dir.name,
    "加载的工具调用": ", ".join(t["name"] for t in r.tools),
    "Pi 返回结果": r.final[:180],
}, "标准 Pi Package 目录加载实测")
ss.note("只需维护一个带 pi manifest 的目录，就能把 Extension、Skill、Prompt 打包成单一版本，团队成员一条 pi install 即可全部同步。")
```

---

## 二、逆风局排障手册（Production Troubleshooting Playbook）

真正区分新手与专家的，是面对线上诡异故障时的排障速度。下面浓缩生产环境中最高频的 **4 大致命故障、根因与一招定位法**：

### 故障 1：Prompt Cache 命中率突然归零，单次任务费用暴涨 5 倍
| 常见元凶 | 为什么会击穿缓存？ | 一招排查与根治 |
|---|---|---|
| **1. 动态内容插进前缀** | Extension 在 `preamble` 开头拼了当前秒级时间戳或随机 UUID | 对比相邻两步 `message_start` 的 `system` 分节，动态信息一律放用户消息末尾 |
| **2. 工具列表顺序抖动** | 动态增删 MCP/扩展工具导致 `tools[]` 数组顺序每步变化 | 固定工具排序，动态能力改走 `pi-mcp-adapter` 或 `codemode` 延迟检索 |
| **3. 虚拟模型每步横跳** | `VirtualModel.route()` 忘记对 `continuation` 返回 `request.previous` | 严格遵循第 12 课 Sticky Routing，仅在 `user` 轮或 `retry` 容灾时切换 |
| **4. 频繁手动触发 Compaction** | 每次压缩都会重写前半段上下文前缀 | 优先用 `context-mode` 拦截大输出，把自动压缩阈值留出合理余量 |

### 故障 2：`bash` 启动后台服务后永久卡死，直到 120 秒超时！
这是自动化测试/运维 Agent **排名第一的隐蔽坑**！当 Agent 在 `bash` 里执行 `python server.py &` 或 `sleep 5 &` 时，子进程继承了父 shell 的 `stdout/stderr` 文件描述符；即使主命令退出了，Pi 仍在死等管道 EOF，导致整个工具调用活生生卡到超时！

下面我们直接用真实子进程复现这个经典陷阱，并对比**正确重定向 `</dev/null >/dev/null 2>&1 &`** 的耗时差距：

```python
import subprocess, time

# 反例：后台进程继承了 stdout/stderr 管道，subprocess 会死等它退出！
t0 = time.perf_counter()
subprocess.run(["bash", "-c", "sleep 2 & echo started"], capture_output=True, text=True)
bad_ms = int((time.perf_counter() - t0) * 1000)

# 正解：关闭 stdin 并重定向 stdout/stderr 后再放入后台，瞬间返回！
t1 = time.perf_counter()
subprocess.run(["bash", "-c", "sleep 2 </dev/null >/dev/null 2>&1 & echo started"], capture_output=True, text=True)
good_ms = int((time.perf_counter() - t1) * 1000)

ss.bars({"未重定向后台进程 (ms)": bad_ms, "正确重定向 </dev/null >/dev/null 2>&1 (ms)": good_ms}, "Bash 后台进程管道卡死复现对比")
ss.note("看清楚差距：未重定向时明明加了 & 却依然死等了整整 2000ms；生产里如果是 uvicorn &，就会把 Agent 卡死到超时！把这个规则写进团队 AGENTS.md 能省下无数排障时间。")
```

### 故障 3 & 4：RPC 死锁/僵尸进程 与 `edit` 反复失配速查表

| 故障现象 | 根因定位 | 专家级标准修复 |
|---|---|---|
| **RPC 跑着跑着无响应（假死）** | 宿主停止读 stdout 触发管道背压，或用文本 `readline` 在 `U+2028` 处切碎 JSON，或等 `agent_end` 漏掉了后续 `agent_settled` | 独立后台线程持续按二进制 LF 排空 stdout；独立排空 stderr；退出时按 `abort → 关闭 stdin → wait(5s) → SIGTERM → SIGKILL` 四级回收 |
| **`edit` 连续 3 次报匹配失败** | 大文件含重复代码片段，或文件缩进混用了 Tab/Space，或模型靠记忆背错了旧文本 | 通过 RPC 监控捕获连续 2 次 `edit` 失败 → `steer` 强制模型先用 `read(offset, limit)` 精读目标行，或引入第 10 课的 Hash-anchored Edits |

**动手改一改**：把上面 `team-pi-kit` 里的 `policy_guard` 逻辑单独抽一个 JS 函数，用 `node -e` 在不调用 LLM 的情况下 5 毫秒验证 3 条正反测试用例，体验脱离大模型的 Extension 确定性单测。

> 思考：在团队推广 Pi Package 时，为什么说 **“把 `bash` 后台进程必须重定向的踩坑经验写进 `AGENTS.md`，而把禁止 `rm -rf` 写进 `Extension`”** 是最合理的分工？如果反过来做，各会出什么问题？

**下一课预告（终极合龙）**：
所有的架构原理、外部装配、高赞场景与生产排障 Know-how 已经全部集齐。最后一课（第 14 课），我们把 5 大核心积木一次性组装成一台**「无人值守仓库自动优化与治理机器」**，跑完真实端到端闭环并收官全课！

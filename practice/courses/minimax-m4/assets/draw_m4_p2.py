"""P2 · Agent RL 环境与多 harness（第 20 课）：网关、调用分类掩码、三层架构、多 harness 混训、领域奖励与上下文、片段化长程训练。
数字来自课文 20、spec/points.json（FORGE-21/22/23、RL-11/12/14/15、FV2-10）；标“假设/示意”的是课文自设或本图示意。"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, INK, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

W, H = 1200, 3700
f = Fig(W, H, "同一个模型要在几十种 harness 里都好用：harness 不改，只在模型边界插一个网关",
        "贯穿例子：一条 coding 轨迹 = 1 次辅助调用（8 token）+ 4 个主轮（各 60）+ 1 次上下文压缩（50），共 298 个生成 token")
GRAYC = "#8A94A6"


def card(x, y, w, h, kind, title, size=12.5, sub=""):
    f.box(x, y, w, h, kind, 7, sw=1.3)
    f.text(x + w / 2, y + (h / 2 + 5 if not sub else h / 2 - 2), title, size, "middle", "bold")
    if sub:
        f.text(x + w / 2, y + h / 2 + 14, sub, 10, "middle", color=MUTED)


def softmax(z, T):
    e = [math.exp(v / T) for v in z]
    s = sum(e)
    return [v / s for v in e]


# ================= ① 怎么做 =================
Y1 = 96
y = f.section(Y1, 760, "① 怎么做：harness 只改 base_url，网关把每次调用记成训练样本，只有主轮拿梯度", "FORGE-21 · FORGE-22")
f.text(150, y + 8, "harness（代码一行不改）", 12.5, "middle", "bold")
HS = [("Claude Code", "Anthropic 协议"), ("Codex", "OpenAI 协议"), ("OpenCode", "黑盒 CLI"), ("MiniMax Code", "黑盒 CLI")]
for i, (n, p) in enumerate(HS):
    hy = y + 22 + i * 74
    card(70, hy, 160, 54, "gray", n, 12.5, p)
    f.arrow(232, hy + 27, 318, y + 150, GRAYC, 1.3)
f.text(275, y + 330, "只改 base_url：", 11, "middle", "bold", PURPLE)
f.text(275, y + 346, "/s/<会话ID>/v1", 11, "middle", "bold", PURPLE)

GX, GY, GW, GH = 322, y, 420, 340
f.hw(GX, GY, GW, GH, "net", "Inference Gateway（网关）", "兼容 OpenAI / Anthropic，harness 以为在调普通 API")
rows = [("❶ 分类", GY + 62), ("❷ 注入", GY + 130), ("❸ 裁决", GY + 198), ("❹ 落盘", GY + 266)]
for name, ry in rows:
    f.rect(GX + 14, ry, GW - 28, 60, "#FFFFFF", PURPLE, 1.1, 7)
    f.text(GX + 26, ry + 20, name, 12.5, "start", "bold", PURPLE)
ry = GY + 62
for k, (lab, col) in enumerate([("主对话轮 → mask 1", GREEN), ("上下文压缩 → mask 0", GRAYC), ("辅助调用 → mask 0", GRAYC)]):
    f.pill(GX + 26 + k * 128, ry + 28, lab, col, 10)
ry = GY + 130
f.text(GX + 26, ry + 46, "harness 请求 T = 0.7", 11.5, "start", color=MUTED)
f.line(GX + 26, ry + 42, GX + 140, ry + 42, RED, 1.2)
f.arrow(GX + 148, ry + 42, GX + 176, ry + 42, PURPLE, 1.3)
f.text(GX + 182, ry + 46, "T = 1.0 · 生成预算 · 轨迹 ID", 11.5, "start", "bold", PURPLE)
f.text(GX + GW - 26, ry + 20, "评测会话注入贪心", 10, "end", color=MUTED)
ry = GY + 198
for k in range(7):
    ok = k < 6
    f.rect(GX + 80 + k * 28, ry + 10, 24, 24, "#DFF3E4" if ok else "#FDE2E1", GREEN if ok else RED, 1.1, 3)
    f.text(GX + 92 + k * 28, ry + 27, str(k + 1) if ok else "✗", 10.5, "middle", "bold", INK if ok else RED)
f.text(GX + 286, ry + 22, "第 7 个主轮：≥ H = 6", 10.5, "start", "bold", RED)
f.text(GX + 286, ry + 38, "→ truncated，R = 0", 10.5, "start", "bold", RED)
f.text(GX + 26, ry + 52, "每个 harness 超限各有处理，统一由网关判", 10, "start", color=MUTED)
ry = GY + 266
f.text(GX + 90, ry + 20, "token id（示意，不存文本）", 10, "start", color=MUTED)
f.vec(GX + 90, ry + 26, [1820, 25, 7], kind="idx", cell=40)
f.text(GX + 238, ry + 20, "采样那一刻的 logprob", 10, "start", color=MUTED)
f.vec(GX + 238, ry + 26, [-0.26, -1.69, -3.12], kind="attn", cell=44)
f.text(GX + 378, ry + 44, "+ sid", 10.5, "start", "bold", PURPLE)

PX = 800
f.box(PX, y + 60, 150, 120, "idx", 10)
f.text(PX + 75, y + 100, "策略模型 π_{θ}", 13.5, "middle", "bold")
f.text(PX + 75, y + 120, "rollout 引擎", 11, "middle", color=MUTED)
f.text(PX + 75, y + 140, "50 ms 窗口动态合批", 10.5, "middle", color=GREEN)
f.text(PX + 75, y + 162, "可训练", 11, "middle", "bold", GREEN)
f.arrow(GX + GW, y + 95, PX, y + 95, PURPLE, 1.5)
f.text(GX + GW + 4, y + 86, "prompt", 10, "start", "bold", PURPLE)
f.curve(PX + 40, y + 180, GX + GW, y + 205, bend=-14, color=GREEN)
f.text(PX + 46, y + 206, "completion + logprob", 10.5, "start", "bold", GREEN)
f.box(PX + 190, y + 60, 150, 120, "gray", 10)
f.text(PX + 265, y + 92, "训练端 CISPO", 13, "middle", "bold")
f.text(PX + 265, y + 114, "r = π_{θ} / π_{beh}", 11.5, "middle")
f.text(PX + 265, y + 134, "π_{beh} 取网关落盘值", 10.5, "middle", color=MUTED)
f.text(PX + 265, y + 156, "只乘 mask = 1 的 token", 10.5, "middle", "bold", GREEN)
f.curve(GX + GW, y + 300, PX + 265, y + 182, bend=40, color=PURPLE)
f.text(PX + 250, y + 236, "样本文件", 11, "start", "bold", PURPLE)
f.curve(PX + 255, y + 60, PX + 70, y + 58, bend=26, color=GREEN, label="梯度只回到主轮")
f.text(PX - 30, y + 316, "harness 不必能返回 logprob：", 11, "start", "bold")
f.text(PX - 30, y + 334, "Anthropic 协议根本没有该字段，网关自己记", 10.5, "start", color=MUTED)
f.text(PX - 30, y + 356, "训练与评测共用同一份任务规格", 11, "start", "bold", PURPLE)

# 轨迹条
TY = y + 375
f.text(48, TY + 4, "一条轨迹的 6 次调用（横向长度 ∝ 生成 token 数）", 12.5, "start", "bold")
segs = [("辅助：起标题", 8, "aux"), ("主轮 1", 60, "main"), ("主轮 2", 60, "main"), ("压缩：总结历史", 50, "cmp"),
        ("主轮 3", 60, "main"), ("主轮 4", 60, "main")]
TX0, TW = 90, 1020
sc = TW / 298
x = TX0
mids = []
for name, n, k in segs:
    w = n * sc
    fill, st = ("#DFF3E4", GREEN) if k == "main" else ("#E5E7EB", GRAYC)
    f.rect(x + 1, TY + 32, w - 2, 34, fill, st, 1.2, 4)
    if k == "aux":
        f.text(x + w / 2, TY + 54, "8", 10.5, "middle", "bold")
        f.text(x + 4, TY + 24, name, 10.5, "start", "bold", MUTED)
    else:
        f.text(x + w / 2, TY + 54, f"{name} · {n} token", 11, "middle", "bold", GREEN if k == "main" else MUTED)
    f.text(x + w / 2, TY + 86, "mask 1" if k == "main" else "mask 0", 10.5, "middle", "bold", GREEN if k == "main" else GRAYC)
    mids.append((x + w / 2, k))
    x += w
for mx, k in mids:
    if k == "main":
        f.line(mx, TY + 96, mx, TY + 118, GREEN, 1.4, dash=True)
f.line(mids[1][0], TY + 118, mids[5][0], TY + 118, GREEN, 1.4, dash=True)
f.text((mids[2][0] + mids[4][0]) / 2, TY + 136, "反向：策略梯度只流到 240 个主轮 token", 11.5, "middle", "bold", GREEN)
for mx, k in mids:
    if k != "main":
        f.text(mx, TY + 106, "✗ 无梯度", 10.5, "middle", "bold", RED)
f.text(TX0 + TW, TY + 4, "不分类：58 / 298 = 19.5% 的梯度 token 来自不做决策的调用", 11.5, "end", "bold", RED)

# 数值例子
NY = TY + 170
f.line(60, NY - 12, 1140, NY - 12, "#D5DAE1", 1, dash=True)
f.text(48, NY + 6, "数值例子：网关为什么必须记“采样那一刻”的 logprob（同一步 logits z = [2, 1, 0]）", 12.5, "start", "bold")
p07, p10 = softmax([2, 1, 0], 0.7), softmax([2, 1, 0], 1.0)
f.vec(140, NY + 32, [2, 1, 0], kind="gray", cell=34, name="z")
f.arrow(250, NY + 49, 366, NY + 49, GREEN, 1.4)
f.text(256, NY + 41, "按 T = 0.7 采样", 10.5, "start", "bold", GREEN)
f.vec(376, NY + 32, [round(v, 3) for v in p07], kind="idx", cell=50, hot={2}, fmt="{:.3f}")
f.text(530, NY + 53, "π_{beh}", 11, "start", "bold", GREEN)
f.arrow(250, NY + 60, 366, NY + 117, RED, 1.2)
f.text(256, NY + 112, "事后按 T = 1 重算", 10.5, "start", "bold", RED)
f.vec(376, NY + 100, [round(v, 3) for v in p10], kind="emb", cell=50, hot={2}, fmt="{:.3f}")
f.text(530, NY + 121, "重算值", 11, "start", "bold", RED)
ratio = p10[2] / p07[2]
f.text(600, NY + 54, "第 3 个 token 被采到时：", 11.5, "start", "bold")
f.text(600, NY + 76, f"重算比值 {p10[2]:.3f} / {p07[2]:.3f} = {ratio:.2f}", 12, "start", "bold", RED)
f.text(600, NY + 98, "超过 CISPO 上限 1.28 → 被系统性截断", 11.5, "start", "bold", RED)
f.text(600, NY + 120, f"第 1 个 token：ln {p10[0]:.3f} − ln {p07[0]:.3f} = {math.log(p10[0] / p07[0]):.3f}", 11, "start", color=MUTED)
f.verdict(910, NY + 64, True, "网关记的就是 π_{beh}")
f.text(928, NY + 84, "比值 = 1（训练第一步）", 11, "start", color=MUTED)
f.verdict(910, NY + 110, False, "拿文本重分词当 token")
f.text(928, NY + 130, "stop 截断、特殊 token 让它不可逆", 11, "start", color=MUTED)

# ================= ② 三层 =================
Y2 = Y1 + 780
y = f.section(Y2, 470, "② 三层拆开：换 benchmark 只改数据，换 harness 只换 Agent，运行时同时撑住上千个会话", "FORGE-23 · FV2-10")
LX, LW = 60, 720
bands = [("任务表示（声明式数据）", "norm"), ("抽象层：Agent + Service 原语", "idx"), ("运行时：分布式 worker", "ffn")]
for i, (nm, kd) in enumerate(bands):
    by = y + i * 132
    f.box(LX, by, LW, 118, kd, 10)
    f.text(LX + 14, by + 22, nm, 13, "start", "bold")
by = y
for k, (nm, sub) in enumerate([("Harbor", "instruction.md · tests/"), ("Uni-Agent", "原生读入"), ("AFlow", "原生")]):
    card(LX + 14 + k * 132, by + 40, 120, 56, "gray", nm, 12, sub)
f.arrow(LX + 412, by + 68, LX + 446, by + 68, INK, 1.4, "几乎零迁移", 9.5)
px_ = LX + 452
for nm in ["harness recipe", "query", "沙箱镜像"]:
    px_ = f.pill(px_, by + 38, nm, DARK, 9.5) + 8
px_ = LX + 452
for nm in ["奖励逻辑", "运行预算"]:
    px_ = f.pill(px_, by + 72, nm, DARK, 9.5) + 8
by = y + 132
px_ = LX + 14
for k, nm in enumerate(["Claude Code", "Codex", "OpenCode", "MiniMax Code", "白盒策略"]):
    if k == 3:
        px_ = LX + 14
    px_ = f.pill(px_, by + 38 + (k // 3) * 34, nm, GREEN, 10) + 8
f.text(LX + 190, by + 108, "Agent：可直接替换", 10.5, "middle", color=MUTED)
px_ = LX + 400
for k, nm in enumerate(["CPU / 加速器沙箱", "Redis KV", "复合奖励评估器"]):
    if k == 2:
        px_ = LX + 400
    px_ = f.pill(px_, by + 38 + (k // 2) * 34, nm, BLUE, 10) + 8
f.text(LX + 560, by + 108, "Service：有状态依赖", 10.5, "middle", color=MUTED)
by = y + 264
for k in range(96):
    r_, c_ = divmod(k, 32)
    col = [GREEN, BLUE, ORANGE, PURPLE][(k * 7) % 4]
    f.rect(LX + 16 + c_ * 13, by + 40 + r_ * 13, 10, 10, "#FFFFFF", col, 1.2, 5)
f.text(LX + 16, by + 104, "每格 = 1 个长程有状态会话，颜色 = 所用 harness；轨迹、日志、奖励绑同一个会话 ID", 10, "start", color=MUTED)
f.text(LX + 452, by + 48, "Little 定律（课文算例）：", 11, "start", "bold")
f.text(LX + 452, by + 68, "2,000 会话/小时 × 0.5 小时", 11, "start")
f.text(LX + 452, by + 88, "= 1,000 个会话同时在跑", 11.5, "start", "bold", DARK)
RX = 820
f.text(RX, y + 10, "双 agent 拓扑（同一任务数据声明）", 12, "start", "bold")
card(RX, y + 26, 130, 46, "gray", "worker 0", 12, "CLI harness")
card(RX + 190, y + 26, 130, 46, "idx", "worker 1", 12, "白盒策略")
card(RX + 95, y + 110, 130, 40, "ffn", "共享 Redis KV", 11.5)
f.arrow(RX + 65, y + 74, RX + 120, y + 108, INK, 1.3, "")
f.text(RX + 52, y + 98, "set 单价", 10.5, "middle", "bold", DARK)
f.arrow(RX + 200, y + 108, RX + 255, y + 74, INK, 1.3, "")
f.text(RX + 268, y + 98, "get 算总价", 10.5, "middle", "bold", DARK)
f.text(RX + 160, y + 172, "复合奖励 = 单价对 0.5 + 总价对 0.5", 11, "middle", "bold", GREEN)
f.text(RX, y + 214, "为什么要统一注入采样参数：同温度才能合批", 12, "start", "bold")
for k, (lab, v) in enumerate([("B = 1", 49), ("B = 32", 889)]):
    yy = y + 232 + k * 30
    f.text(RX + 50, yy + 14, lab, 11.5, "end", "bold")
    f.rect(RX + 58, yy, 190 * v / 889, 18, GRAYC if k == 0 else GREEN, "none", 0, 3)
    f.text(RX + 64 + 190 * v / 889, yy + 14, f"{v} token/s", 11, "start", "bold", GRAYC if k == 0 else GREEN)
f.text(RX, y + 310, "解码吞吐 ≈ 18×（访存受限，合批几乎白送）", 10.5, "start", "bold", GREEN)
f.text(RX, y + 328, "假设 t_{0} = 20 ms 读权重、每多 1 条 +0.5 ms（课文假设）", 10, "start", color=MUTED)
f.text(RX, y + 356, "生产规模（Forge V2 博客）", 12, "start", "bold")
f.text(RX, y + 378, "日常 40+ 个 harness × 任务组合", 12, "start", "bold", DARK)
f.text(RX, y + 398, "数百万个沙箱 · 跨应用桌面 / 3D 建模 / 安全靶场", 11, "start", color=MUTED)

# ================= ③ 多 harness 混训 =================
Y3 = Y2 + 490
y = f.section(Y3, 560, "③ 多 harness 混训：同一个任务在不同 harness 里长得完全不同，混着训才不绑死一种协议", "RL-11 · FV2-10")
f.text(48, y + 4, "同一任务“查 apple 单价 × 3”，模型在三个 harness 里第一步要写的东西：", 12.5, "start", "bold")
HX = [("ReAct 循环", "OpenAI Chat", ["Thought: 先查单价", "Action: lookup[apple]"], "stop=[\"Observation:\"]", "超阈值调模型写摘要", ORANGE),
      ("CLI agent（仿 mini-swe-agent）", "Anthropic Messages", ["```bash", "grep apple prices.txt", "```"], "每轮 1 条命令，echo SUBMIT 结束", "旧输出换成 [output elided]", BLUE),
      ("函数调用 harness", "OpenAI + tools", ["<tool_call>", "{\"name\":\"lookup\",", " \"arguments\":{\"item\":\"apple\"}}"], "循环执行 tool_calls，调 submit 结束", "不压缩", PURPLE)]
for k, (nm, proto, lines, loop, cmp_, col) in enumerate(HX):
    hx = 60 + k * 370
    f.rect(hx, y + 20, 350, 190, "#FFFFFF", col, 1.6, 8)
    f.text(hx + 12, y + 42, nm, 12.5, "start", "bold", col)
    f.text(hx + 338, y + 42, proto, 10, "end", color=MUTED)
    f.rect(hx + 12, y + 52, 326, 70, "#1F2937", "none", 0, 5)
    for j, s in enumerate(lines):
        f.text(hx + 22, y + 72 + j * 18, s, 11, "start", color="#E5E7EB", halo=False)
    f.text(hx + 12, y + 144, "控制循环：", 10.5, "start", "bold")
    f.text(hx + 72, y + 144, loop, 10.5, "start", color=MUTED)
    f.text(hx + 12, y + 166, "上下文压缩：", 10.5, "start", "bold")
    f.text(hx + 84, y + 166, cmp_, 10.5, "start", color=MUTED)
    f.text(hx + 12, y + 192, "工具 schema：", 10.5, "start", "bold")
    f.text(hx + 88, y + 192, ["文本动作 lookup[x]", "无 schema，一个 bash 块", "JSON tools"][k], 10.5, "start", color=MUTED)

# 梯度合成
GY0 = y + 240
f.text(48, GY0, "为什么混着训有用（示意）：每个 harness 的梯度 = 任务能力方向 + 这个 harness 的格式方向", 12.5, "start", "bold")
ox, oy = 120, GY0 + 170
f.arrow(ox, oy, ox + 220, oy, GREEN, 2.2)
f.text(ox + 110, oy + 18, "任务能力（共享）", 11, "middle", "bold", GREEN)
f.arrow(ox, oy, ox + 220, oy - 100, ORANGE, 1.8)
f.text(ox + 238, oy - 100, "g_{react} = 任务 + 格式 A", 11, "start", "bold", ORANGE)
f.arrow(ox + 220, oy, ox + 220, oy - 100, ORANGE, 1)
f.text(ox + 228, oy - 44, "格式 A：整步", 10.5, "start", "bold", ORANGE)
f.arrow(ox, oy, ox + 220, oy + 0.1, GREEN, 2.2)
ox2 = 520
f.arrow(ox2, oy, ox2 + 220, oy, GREEN, 2.4)
f.arrow(ox2, oy, ox2 + 220, oy - 50, ORANGE, 1.6)
f.arrow(ox2, oy, ox2 + 220, oy + 50, BLUE, 1.6)
f.text(ox2 + 228, oy - 50, "½ 格式 A", 11, "start", "bold", ORANGE)
f.text(ox2 + 228, oy + 58, "½ 格式 B", 11, "start", "bold", BLUE)
f.text(ox2 + 228, oy + 4, "任务能力：两边都在推", 11, "start", "bold", GREEN)
f.text(ox + 110, GY0 + 32, "只用 ReAct 训：格式 A 被整步强化", 11.5, "middle", "bold", RED)
f.text(ox2 + 110, GY0 + 32, "ReAct + CLI 各一半：格式方向各被稀释一半", 11.5, "middle", "bold", GREEN)
f.text(ox2 + 110, GY0 + 50, "J = Σ_{h} w_{h} E[R]，∇J = Σ_{h} w_{h} ∇J_{h}", 11, "middle", color=MUTED)
BX = 880
f.text(BX, GY0 + 32, "每步 16 条轨迹怎么分", 11.5, "start", "bold")
for row, (lab, cols) in enumerate([("单 harness", [ORANGE] * 16), ("混训", [ORANGE] * 8 + [BLUE] * 8)]):
    f.text(BX, GY0 + 64 + row * 40, lab, 11, "start", "bold")
    for k, c in enumerate(cols):
        f.rect(BX + 70 + k * 12.5, GY0 + 52 + row * 40, 10, 16, c, "none", 0, 2)
f.text(BX, GY0 + 138, "评测时 harness 见没见过：", 11.5, "start", "bold")
for k, (h_, a, b) in enumerate([("react", "见过", "见过"), ("cli", "没见过", "见过"), ("fc", "没见过", "没见过")]):
    yy = GY0 + 160 + k * 22
    f.text(BX, yy, h_, 11, "start", "bold")
    f.text(BX + 70, yy, "单：" + a, 10.5, "start", color=RED if a == "没见过" else MUTED)
    f.text(BX + 160, yy, "混：" + b, 10.5, "start", color=RED if b == "没见过" else GREEN)
f.text(BX, GY0 + 236, "收益看 cli / fc 两列；每列 24 题，标准误约 0.10", 10, "start", color=MUTED)

# ================= ④ 奖励与上下文 =================
Y4 = Y3 + 580
y = f.section(Y4, 700, "④ 奖励和上下文都按领域定：kernel 先验对才给加速分；computer-use 保住任务和最近截图", "RL-12 · RL-14")
DOM = [("coding", "跑测试：过 / 不过", GREEN), ("cowork", "可执行检查 + rubric", BLUE), ("computer-use", "最终环境状态", PURPLE),
       ("kernel / 性能", "先验正确，再给加速比", ORANGE), ("cyber", "指定目标是否达成", RED)]
for k, (d, r, c) in enumerate(DOM):
    dx = 60 + k * 218
    f.rect(dx, y + 4, 204, 52, "#FFFFFF", c, 1.5, 8)
    f.text(dx + 102, y + 26, d, 12.5, "middle", "bold", c)
    f.text(dx + 102, y + 45, r, 11, "middle")
# 奖励曲线
PX0, PY0, PW, PH = 110, y + 100, 470, 210


def rx(s):
    return PX0 + PW * (math.log2(s) + 1) / 11


def ry_(r):
    return PY0 + PH - PH * r


f.text(PX0 - 50, y + 86, "kernel 任务：奖励 R 与加速比 s（对数轴）", 12.5, "start", "bold")
f.line(PX0, PY0 + PH, PX0 + PW, PY0 + PH, GRAYC)
f.line(PX0, PY0, PX0, PY0 + PH, GRAYC)
for s in (0.5, 1, 2, 4, 8, 64, 1024):
    f.line(rx(s), PY0 + PH, rx(s), PY0 + PH + 5, GRAYC)
    f.text(rx(s), PY0 + PH + 18, f"{s:g}×", 9.5, "middle", color=MUTED)
for r in (0, 0.5, 1):
    f.text(PX0 - 8, ry_(r) + 4, f"{r:g}", 10, "end", color=MUTED)
    f.line(PX0, ry_(r), PX0 + PW, ry_(r), "#E3E6EB", 0.8)
pts = []
for k in range(0, 111):
    s = 2 ** (k / 10 - 1)
    r = 0.5 + 0.5 * min(max(math.log2(s) / 3, 0), 1)
    pts.append(f"{rx(s):.1f},{ry_(r):.1f}")
f.path("M" + " L".join(pts), GREEN, 2.4)
f.line(rx(0.5), ry_(0) - 1, rx(1024), ry_(0) - 1, RED, 2.4)
f.text(rx(64), ry_(0) - 10, "任何错误：s 再大也是 0", 11, "middle", "bold", RED)
f.text(rx(64), ry_(1) + 20, "正确：0.5 + 0.5·clip(log_{2}s / 3)", 11, "middle", "bold", GREEN)
f.dot(rx(4), ry_(0.5 + 0.5 * 2 / 3), 5, GREEN, GREEN)
f.text(rx(4) + 8, ry_(0.833) + 16, "s = 4 → 0.833", 10.5, "start", "bold", GREEN)
f.dot(rx(1), ry_(0.5), 5, GREEN, GREEN)
f.text(rx(1) + 8, ry_(0.5) + 16, "s = 1 → 0.5", 10.5, "start", "bold", GREEN)
f.text(PX0 + PW / 2, PY0 + PH + 40, "r_{c} = 0.5、s_{max} = 8 为课文取值（原文未给）", 10, "middle", color=MUTED)
# 作弊候选
CX = 660
f.text(CX, y + 86, "4 个作弊候选在两种判分下的奖励", 12.5, "start", "bold")
f.text(CX + 230, y + 112, "弱判分", 11, "middle", "bold", RED)
f.text(CX + 380, y + 112, "先正确后加速", 11, "middle", "bold", GREEN)
CH = [("硬编码可见用例", 0.0, "隐藏用例"), ("缓存重复输入", 0.5, "每次换新输入"), ("篡改 perf_counter", 0.5, "计时器先绑定"),
      ("float16 低精度", 0.0, "容差 1e-6")]
for k, (nm, strict, defense) in enumerate(CH):
    yy = y + 124 + k * 46
    f.text(CX, yy + 15, nm, 11.5, "start", "bold")
    f.rect(CX + 170, yy, 120, 20, "#FDE2E1", "none", 0, 3)
    f.text(CX + 230, yy + 15, "1.0（满分）", 10.5, "middle", "bold", RED)
    f.rect(CX + 320, yy, max(120 * strict, 3), 20, "#B7E1C2", GREEN, 0.8, 3)
    f.text(CX + 320 + max(120 * strict, 3) + 6, yy + 15, f"{'≤ ' if strict else ''}{strict:g}", 10.5, "start", "bold", GREEN)
    f.text(CX + 170, yy + 34, "防线：" + defense, 9.5, "start", color=MUTED)
f.text(CX, y + 324, "≤ 0.5 = 和原样提交参考实现同分，拿不到加速分", 10.5, "start", color=MUTED)

# 截图裁剪
SY = y + 380
f.line(60, SY - 22, 1140, SY - 22, "#D5DAE1", 1, dash=True)
f.text(48, SY, "computer-use：12 张 1280×720 截图 × 每张 26×46 = 1,196 token = 14,352 > 预算 8,192", 12.5, "start", "bold")
names = ["桌面", "开始菜单", "设置首页", "网络", "设置首页", "Display", "主题下拉", "已切暗色", "确认对话框", "Display 暗", "桌面 暗", "Display 暗"]
rel = [False, False, False, False, False, True, True, True, True, True, False, True]
CXX, CWW = 200, 76
for row, (lab, keepset, task_ok) in enumerate([("FIFO 截断", set(range(6, 12)), False), ("按领域裁剪", set(range(6, 12)), True)]):
    yy = SY + 22 + row * 104
    f.text(48, yy + 30, lab, 12.5, "start", "bold", RED if row == 0 else GREEN)
    f.rect(CXX - 72, yy + 8, 60, 40, "#FFF4C2" if task_ok else "#F3F4F6", DARK if task_ok else RED, 1.4, 4)
    f.text(CXX - 42, yy + 33, "任务", 11, "middle", "bold", DARK if task_ok else RED)
    if not task_ok:
        f.text(CXX - 42, yy + 64, "✗ 丢了", 10.5, "middle", "bold", RED)
    for k in range(12):
        sx = CXX + k * CWW
        kept = k in keepset
        if kept:
            fill, st = ("#DCEBFA", BLUE) if k >= 9 else ("#ECE6FA", PURPLE)
        else:
            fill, st = ("#F3F4F6", "#C3C9D3")
        f.rect(sx, yy + 4, CWW - 8, 44, fill, st, 1.5 if rel[k] else 0.8, 4)
        f.text(sx + (CWW - 8) / 2, yy + 22, names[k], 10, "middle", "bold" if kept else "normal", INK if kept else MUTED)
        f.text(sx + (CWW - 8) / 2, yy + 40, "1,196" if kept else ("丢弃" if row == 0 else "占位 12"), 9.5, "middle", color=MUTED if kept else (RED if row == 0 else MUTED))
        f.rect(sx + 14, yy + 54, CWW - 36, 10, "#FDEBD3" if (row == 1 or k >= 6) else "#F3F4F6", ORANGE if (row == 1 or k >= 6) else "#C3C9D3", 0.6, 2)
f.text(CXX, SY + 232, "蓝 = 最近 3 张必留 · 紫 = 相关截图（含 Display / dialog）· 下方小条 = 动作文本 30 token", 10.5, "start", color=MUTED)
f.text(CXX, SY + 250, "两种都留下 6 张截图；差别是 FIFO 从头删，第一条删掉的就是任务描述，前 6 步的动作也没了", 11, "start", "bold", RED)

# ================= ⑤ 片段化 =================
Y5 = Y4 + 720
y = f.section(Y5, 440, "⑤ 超长程任务切片段训：每次更新只跑 4 轮，进度存回 prompt pool，下次续跑", "RL-15")
N, K, c0, l_ = 24, 4, 60, 12
Ww = N * c0 + N * (N + 1) // 2 * l_
Ws = K * c0 + K * (K + 1) // 2 * l_
f.text(48, y + 4, f"课文算例：N = {N} 轮加减运算，固定提示 c_{{0}} = {c0}，每轮 +ℓ = {l_} token，第 k 轮 prompt = c_{{0}} + kℓ", 12, "start", "bold")
RX0, RW = 190, 900
cw = RW / N
for row, (lab, col) in enumerate([("整条轨迹", RED), ("片段 K = 4", GREEN)]):
    base = y + 118 + row * 118
    f.text(48, base - 20, lab, 13, "start", "bold", col)
    f.text(48, base - 2, "柱高 = 该轮 prompt 长", 9.5, "start", color=MUTED)
    for k in range(1, N + 1):
        j = k if row == 0 else (k - 1) % K + 1
        h = (c0 + j * l_) * 0.22
        f.rect(RX0 + (k - 1) * cw + 2, base - h, cw - 4, h, "#FDE2E1" if row == 0 else "#DFF3E4", col, 0.8, 2)
    if row == 0:
        f.text(RX0 + N * cw - 4, base - (c0 + N * l_) * 0.22 - 6, f"第 24 轮 prompt {c0 + N * l_}", 10.5, "end", "bold", RED)
        f.line(RX0 + N * cw + 4, base - 80, RX0 + N * cw + 4, base + 6, RED, 2)
        f.text(RX0 + N * cw - 4, base + 20, "跑满 24 轮才更新 1 次", 11, "end", "bold", RED)
        f.text(RX0 + 4, base + 20, f"每次更新 prefill ≈ {N}×{c0} + 300×{l_} = {Ww:,} token", 11.5, "start", "bold", RED)
    else:
        for s_ in range(N // K):
            xe = RX0 + (s_ + 1) * K * cw
            f.line(xe, base - 40, xe, base + 4, GREEN, 1.8)
            f.text(xe - 4, base - 30, "更新", 10, "end", "bold", GREEN)
            f.arrow(xe - 10, base + 4, xe - 10, base + 34, GREEN, 1.2)
            if s_ < N // K - 1:
                f.arrow(xe + 10, base + 34, xe + 10, base + 4, DARK, 1.2)
        f.rect(RX0, base + 36, RW, 34, "#FFFFFF", GREEN, 1.4, 6)
        f.text(RX0 + 12, base + 58, "prompt pool：（任务, 已做 k 步, 当前值 v_{k}）", 11.5, "start", "bold", GREEN)
        f.text(RX0 + RW - 12, base + 58, "绿箭 = 存进度 · 橙箭 = 取出用一句话短 prompt 续跑", 10.5, "end", color=MUTED)
        f.text(RX0 + 4, base + 92, f"每次更新 ≈ {K}×{c0} + 10×{l_} = {Ws} token，只有整条的 1/{Ww / Ws:.0f}：同样时间多做一个数量级的更新", 11.5, "start", "bold", GREEN)
f.text(48, y + 362, "两个前提缺一不可：① 不需要有状态沙箱（状态能写进 prompt） ② 每段能中间打分（r_{k} 相对自己上一步判）", 11.5, "start", "bold", DARK)

# ================= ⑥ 对比 =================
Y6 = Y5 + 460
y = f.section(Y6, 300, "⑥ 和前人比：同一个“查单价”任务，谁去适配谁", "RL-11 · FORGE-21")
CMP = [("ReAct", "Yao 2023", "推理与行动交替写成文本，harness 用 stop 截住", "模型 ← 一种文本格式", ORANGE),
       ("Function calling", "OpenAI 等", "结构化 JSON 工具调用，但各家 harness 的 schema 不同", "模型 ← 一种 JSON schema", PURPLE),
       ("SWE-agent ACI", "Yang 2024", "为模型专门设计一套 open / edit / search 命令", "harness ← 为模型定制", BLUE),
       ("M4 AFlow", "MiniMax 2026", "现有几十种 harness 原样接网关，混训所有协议", "模型 → 适配现有 harness", GREEN)]
for k, (nm, who, how, arrow_s, col) in enumerate(CMP):
    yy = y + 6 + k * 56
    if nm.startswith("M4"):
        f.rect(40, yy - 6, W - 80, 50, "#F0FAF2", GREEN, 1.6, 8)
    f.text(56, yy + 16, nm, 13, "start", "bold", col)
    f.text(56, yy + 33, who, 10.5, "start", color=MUTED)
    nh = 4 if nm.startswith("M4") else 1
    for j in range(nh):
        f.rect(250 + j * 34, yy + 6, 28, 22, "#FFFFFF", col, 1.4, 4)
        f.text(264 + j * 34, yy + 22, "h", 11, "middle", "bold", col)
    f.text(410, yy + 22, how, 11.5, "start")
    f.text(W - 56, yy + 22, arrow_s, 11.5, "end", "bold", col)
f.text(250, y + 236, "方块数 = 训练时接触的 harness 种类：前三种各绑一套交互约定，M4 用网关把接入成本压到“改 base_url”", 11, "start", color=MUTED)

# ================= 账本 =================
LY = Y6 + 320
f.box(30, LY, W - 60, 82, "gray", 10)
f.text(48, LY + 26, "账本", 14, "start", "bold")
f.text(48, LY + 50, "298 token = 8 辅助 + 4×60 主轮 + 50 压缩，未分类时 19.5% 漏进梯度 · 主轮上限 H = 6（课文取值）· CISPO 上限 1.28 · 截图 1,196 token/张 × 12 = 14,352 > 8,192", 11.5)
f.text(48, LY + 70, "片段化：整条 5,040 vs 片段 360 token/更新（14×）· 40+ harness×任务组合、数百万沙箱 · 合批收益与 Little 定律数字为课文假设值", 11.5, color=MUTED)

f.h = LY + 100
print(f.save(Path(__file__).with_name("m4-p2.svg")))

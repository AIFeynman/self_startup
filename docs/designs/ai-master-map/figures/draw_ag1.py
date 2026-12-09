"""AG1 Agent 核心：循环、规划反思、工具协议与上下文工程。
数字照抄 map.json（AG.1–AG.4）；15 步任务的步骤着色、上下文曲线的每步增量与阈值、200KB 日志折 50K token（按 4 B/token）为示意 / 估算，图上标出。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import INK, MUTED, finish, lineage_panel, start, system_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

FID = "AG1"
GRAYF, GRAYS = KIND["gray"]
HIT, MISS = 0.014, 0.44
f, y = start(FID, "贯穿例子：coding agent 给 CLI 加 freq 子命令 + 补单测 + 写 CHANGELOG（15 步）：每步看见什么、谁来拦")
y = system_panel(f, y, FID)


def node(x, y_, w, h, s, kind="gray", col=INK, size=11, r=8):
    f.box(x, y_, w, h, kind, r)
    f.text(x + w / 2, y_ + h / 2 + 4, s, size, "middle", "bold", col)


# ================= ② 核心循环 =================
Y = y
H = 440
y = f.section(Y, H, "② 核心循环：模型只出调用意图，执行器执行并回填；不再调工具才收工，completed 还得先过 Stop 钩子",
              "AG.1.1 · AG.1.3 · AG.3.1 · AG.2.3")
# 循环图
node(60, y + 30, 100, 34, "用户输入", "emb")
node(220, y + 30, 120, 34, "请求模型", "ffn", BLUE)
f.arrow(160, y + 47, 218, y + 47)
f.path(f"M400 {y + 30} L440 {y + 47} L400 {y + 64} L360 {y + 47} Z", "#C9A227", 1.4, "#FFF4C2")
f.text(400, y + 51, "tool_use?", 9.5, "middle", "bold", DARK)
f.arrow(340, y + 47, 358, y + 47)
node(310, y + 110, 180, 56, "", "idx")
f.text(400, y + 130, "执行器（harness）", 11, "middle", "bold", GREEN)
f.text(400, y + 148, "校验参数 → 执行 → 包装错误", 10, "middle", color=INK)
f.arrow(400, y + 64, 400, y + 108, GREEN, 1.6)
f.text(408, y + 90, "有", 10, "start", "bold", GREEN)
f.curve(310, y + 138, 300, y + 66, bend=-34, color=GREEN, sw=1.6)
f.text(222, y + 112, "tool_result 回填", 10, "middle", "bold", GREEN)
f.text(222, y + 126, "（= 1 个 step）", 9.5, "middle", color=MUTED)
f.arrow(440, y + 47, 500, y + 47)
f.text(468, y + 40, "无", 10, "middle", "bold", RED)
node(502, y + 30, 100, 34, "turn/end", "attn", DARK)
f.text(505, y + 82, "终止原因", 10.5, "start", "bold")
reasons = [("over-budget", RED), ("aborted", MUTED), ("error / max-steps", RED), ("completed", GREEN)]
for k, (r, col) in enumerate(reasons):
    f.pill(505, y + 90 + k * 26, r, col, 10)
node(330, y + 200, 170, 46, "", "purple")
f.text(415, y + 218, "Stop 钩子：跑测试", 11, "middle", "bold", PURPLE)
f.text(415, y + 236, "不过 → {decision: block}", 10, "middle", color=INK)
f.arrow(540, y + 192, 490, y + 210, PURPLE, 1.4)
f.curve(330, y + 223, 236, y + 66, bend=-50, color=RED, sw=1.4)
f.text(252, y + 176, "强制再跑一步", 10.5, "end", "bold", RED)
f.text(60, y + 270, "completed 只说明模型不再调工具 ≠ 做对；over-budget 保留现场、禁止盲目重试", 10.5, "start", "bold", DARK)
f.text(60, y + 290, "最小实现 30 行：while True → llm → 无 tool_use 就 break → 跑工具 → 追加结果", 10.5, color=MUTED)
f.text(60, y + 310, "同会话追问“你确定对了吗”：自查 > 90% 直接给 LGTM；反思要喂测试 / 报错栈", 10.5, "start", "bold", RED)
f.text(60, y + 330, "LangGraph：model、tools 两节点一条回边，recursion_limit = 30", 10.5, color=MUTED)
f.text(60, y + 350, "一个超步可含多条并发工具调用：成本按模型调用次数 + 真实 usage 记", 10.5, color=MUTED)
# 右：step 时间线
TX = 670
f.line(TX - 20, y + 4, TX - 20, y + 400, "#D5D9E0", 1, dash=True)
f.text(TX, y + 10, "运行中控制：插话只在 step 边界拼进去，不拆散 tool_call ↔ tool_result", 12, "start", "bold")
SW = 58
for s in range(6):
    x = TX + 30 + s * SW * 1.3
    f.rect(x, y + 40, SW, 24, KIND["ffn"][0], BLUE, 1, 4)
    f.text(x + SW / 2, y + 56, f"step {s + 1}", 10, "middle", "bold", BLUE)
    if s < 5:
        f.line(x + SW, y + 52, x + SW * 1.3, y + 52, "#9AA3B2", 1)
S2 = TX + 30 + SW * 1.3
S3 = TX + 30 + 2 * SW * 1.3
f.text(S2 + SW / 2, y + 80, "写 cli.py 中", 9.5, "middle", color=MUTED)
f.rect(S2 - 20, y + 92, 124, 22, "#FFF4C2", "#C9A227", 1.2, 11)
f.text(S2 + 42, y + 107, "插话：顺便加个 lower", 9.5, "middle", "bold", DARK)
f.arrow(S2 + 104, y + 100, S3 + 20, y + 67, "#C9A227", 1.4)
f.text(S3 + 40, y + 98, "暂存，step 3 开头拼入", 10, "start", "bold", DARK)
f.text(TX, y + 146, "三个原语，生效时机不同", 11.5, "start", "bold")
prims = [("steering", "当前工具结果落盘后立刻生效", BLUE), ("follow-up", "内层循环收敛后，外层循环开头生效", GREEN),
         ("abort", "直接发 AbortSignal", RED)]
for k, (nm, when, col) in enumerate(prims):
    f.pill(TX, y + 160 + k * 30, nm, col, 10.5)
    f.text(TX + 100, y + 175 + k * 30, when, 10.5, "start", color=INK)
f.text(TX, y + 262, "steering 救不了卡 10 分钟的 bash：工具要配 timeout / abort", 10.5, "start", "bold", RED)
f.text(TX, y + 282, "follow-up 前先查上一轮退出状态，失败就清队列，别叠加错误", 10.5, "start", "bold", DARK)
f.text(TX, y + 310, "同轮两次写同一文件 → 静默覆盖", 10.5, "start", "bold", RED)
for k in range(2):
    f.rect(TX + 210 + k * 70, y + 298, 60, 18, "#FDE2E1", RED, 1, 3)
    f.text(TX + 240 + k * 70, y + 311, f"write #{k + 1}", 9.5, "middle", "bold", RED)
f.text(TX, y + 336, "写工具要加锁或串行；工具抛异常包成错误消息回填，图不崩", 10.5, color=MUTED)
f.text(TX, y + 362, "按阶段换模型（摸底 → 设计 → 实施）性价比 3–5×；thinking 签名跨厂商转发报 400", 10.5, "start", "bold", GREEN)
f.text(TX, y + 382, "每步来回换模型会反复打穿前缀缓存", 10.5, "start", "bold", RED)
y = Y + H + 20

# ================= ③ 上下文分层与缓存 =================
Y = y
H = 450
y = f.section(Y, H, "③ 上下文按变化频率排：稳定的在前吃缓存（命中价约 3%）；秒级时间戳一插，后面全按 30 倍价重算",
              "AG.4.1 · AG.4.2 · AG.4.6 · AG.1.4 · AG.2.1")
LAY = [("系统提示 4K", 4, "#E5E7EB", "#6B7280"), ("工具 8K", 8, "#FDEBD3", ORANGE), ("AGENTS.md 1K", 1, "#ECE6FA", PURPLE),
       ("历史 6K", 6, "#DCEBFA", BLUE), ("本步", 1.5, "#FBD3A8", ORANGE)]
SC = 28


def layer_row(yy, label, break_at, col, ts=False):
    f.text(60, yy + 15, label, 11, "start", "bold", col)
    x = 200
    acc = 0
    for nm, kt, fl, st in LAY:
        w = kt * SC
        f.rect(x, yy, w - 2, 22, fl, st, 1, 3)
        if w > 50:
            f.text(x + w / 2, yy + 15, nm, 9.5, "middle", "bold", st)
        if ts and nm.startswith("AGENTS"):
            f.text(x + w / 2, yy + 15, "⏱", 10, "middle", "bold", RED)
        x += w
        acc += kt
    hit_w = break_at * SC
    f.rect(200, yy + 25, hit_w, 4, GREEN, "none", 0, 1)
    f.rect(200 + hit_w, yy + 25, x - 200 - hit_w, 4, RED, "none", 0, 1)
    return x


x_end = layer_row(y + 30, "正确顺序", 19, GREEN)
f.text(x_end + 8, y + 45, "前 90%+ 命中", 11, "start", "bold", GREEN)
layer_row(y + 76, "AGENTS.md 插时间戳", 12, RED, ts=True)
f.text(x_end + 8, y + 91, "第 12K 处断，后面全未命中", 11, "start", "bold", RED)
f.text(60, y + 14, "四层：工具 + 系统提示（跨会话不变）→ AGENTS.md / Skill 目录 → 历史（只追加）→ 本步增量", 11.5, "start", "bold")
f.text(200, y + 124, "紫块 = AGENTS.md 1K；绿 = 命中 0.014、红 = 未命中 0.44 美元/百万 token；时间只写到“天”", 10.5, color=MUTED)
# 累计成本曲线
CX0, CY0, CW, CHH = 110, y + 170, 380, 150
f.text(60, y + 156, "固定前缀 12K、每轮 +1.5K：20 步累计输入费（美元）", 11.5, "start", "bold")
f.line(CX0, CY0 + CHH, CX0 + CW, CY0 + CHH, "#8A94A6")
f.line(CX0, CY0, CX0, CY0 + CHH, "#8A94A6")
curves = {}
for h in (0.95, 0.0):
    tot, pts = 0.0, []
    for s in range(1, 21):
        prev = 12000 + 1500 * (s - 1)
        tot += prev * (h * HIT + (1 - h) * MISS) / 1e6 + 1500 * MISS / 1e6
        pts.append((s, tot))
    curves[h] = pts
mxc = curves[0.0][-1][1]
px = lambda s: CX0 + (s - 1) / 19 * CW
py = lambda v: CY0 + CHH - v / mxc * CHH
for h, col in ((0.95, GREEN), (0.0, RED)):
    f.path("M" + " L".join(f"{px(s):.1f} {py(v):.1f}" for s, v in curves[h]), col, 2)
    s, v = curves[h][-1]
    f.text(px(s) + 6, py(v) + 4, f"命中 {h:.0%}：${v:.3f}", 11, "start", "bold", col)
for s in (1, 10, 20):
    f.text(px(s), CY0 + CHH + 14, f"{s}", 9.5, "middle", color=MUTED)
f.text(CX0 + CW / 2, CY0 + CHH + 28, "步数", 10, "middle", color=MUTED)
f.text(CX0, CY0 + CHH + 50, f"差 {curves[0.0][-1][1] / curves[0.95][-1][1]:.1f} 倍；击穿四元凶：动态前缀、工具顺序抖动、模型横跳、频繁压缩（费用可暴涨 5 倍）", 10.5, "start", "bold", RED)
# 右：首步上下文税
RX = 700
f.line(RX - 20, y + 140, RX - 20, y + 390, "#D5D9E0", 1, dash=True)
f.text(RX, y + 156, "首步“上下文税”：任务描述只占一小条", 11.5, "start", "bold")
for k, (nm, lo, hi, col, note) in enumerate([("厚 Harness：35 个工具 schema + 8000 字规则", 12, 18, RED, "12k–18k tokens"),
                                              ("Pi：read / bash / edit / write + 分节提示", 1.5, 1.5, GREEN, "约 1.5k tokens")]):
    yy = y + 172 + k * 46
    f.text(RX, yy + 10, nm, 10.5, "start")
    f.rect(RX, yy + 16, lo * 18, 14, col, "none", 0, 2)
    if hi > lo:
        f.rect(RX + lo * 18, yy + 16, (hi - lo) * 18, 14, col, "none", 0, 2, op=0.4)
    f.text(RX + hi * 18 + 6, yy + 28, note, 10.5, "start", "bold", col)
f.text(RX, y + 278, "Pi 短板：默认无权限墙、无子 Agent，无人值守要外挂沙箱", 10, color=MUTED)
f.text(RX, y + 300, "AGENTS.md ≤ 80 行，只放不写就会错的硬规矩", 11, "start", "bold", PURPLE)
f.text(RX, y + 318, "2 条有效规则夹在 20 条无关规范里 → 漏遵变多", 10.5, color=MUTED)
for i in range(22):
    good = i in (6, 15)
    f.rect(RX + i * 15, y + 326, 12, 12, GREEN if good else "#E5E7EB", GREEN if good else GRAYS, 0.6, 2)
f.text(RX, y + 362, "粘滞路由：continuation 必须留在上次的模型，只在 user 轮或 retry 时切", 10.5, "start", "bold", BLUE)
f.text(RX, y + 380, "few-shot 示例的选择、顺序、格式都敏感，可当搜索对象（MIPROv2）", 10, color=MUTED)
y = Y + H + 20

# ================= ④ 上下文预算 =================
Y = y
H = 500
y = f.section(Y, H, "④ 上下文预算：大输出不进窗口，快满时压缩并锚定约束，废支线移出但留下教训",
              "AG.4.3 · AG.4.4 · AG.4.5 · AG.4.7")
W, THR, RET, SUMK = 128, 100, 12, 2
CX0, CY0, CW, CHH = 100, y + 30, 520, 200


def sim(spill):
    c, pts, ev = 12.0, [], []
    for s in range(1, 31):
        c += 3.5
        if s in (6, 18):
            c += 0.6 if spill else 40
        if c >= THR:
            pts.append((s, c))
            ev.append((s, c))
            c = RET + SUMK
        pts.append((s, c))
    return pts, ev


f.text(60, y + 14, "30 步、窗口 128K、每步 +3.5K；第 6、18 步各来一条 160KB 日志（≈ 40K token，按 4 B/token 估）", 11.5, "start", "bold")
px = lambda s: CX0 + (s - 1) / 29 * CW
py = lambda v: CY0 + CHH - v / W * CHH
f.line(CX0, CY0 + CHH, CX0 + CW, CY0 + CHH, "#8A94A6")
f.line(CX0, CY0, CX0, CY0 + CHH, "#8A94A6")
f.line(CX0, py(THR), CX0 + CW, py(THR), RED, 0.9, dash=True)
f.text(CX0 + CW + 4, py(THR) + 4, "压缩阈值", 10, "start", "bold", RED)
f.line(CX0, py(W), CX0 + CW, py(W), "#8A94A6", 0.8, dash=True)
f.text(CX0 + CW + 4, py(W) + 4, "窗口 128K", 10, "start", color=MUTED)
for v in (0, 50, 100):
    f.text(CX0 - 6, py(v) + 4, f"{v}K", 9.5, "end", color=MUTED)
for s in (1, 6, 12, 18, 24, 30):
    f.text(px(s), CY0 + CHH + 14, f"{s}", 9.5, "middle", color=MUTED)
p_raw, ev_raw = sim(False)
p_sp, ev_sp = sim(True)
f.path("M" + " L".join(f"{px(s):.1f} {py(v):.1f}" for s, v in p_raw), RED, 1.6, dash=True)
f.path("M" + " L".join(f"{px(s):.1f} {py(v):.1f}" for s, v in p_sp), GREEN, 2)
for s, c in ev_raw:
    f.dot(px(s), py(c), 4, RED, RED)
for s, c in ev_sp:
    f.dot(px(s), py(c), 4, GREEN, GREEN)
f.text(px(6) - 6, py(73) - 8, "日志全量回填", 10.5, "end", "bold", RED)
f.text(px(6) + 10, py(34) + 22, "转存：只留头尾 + 路径", 10.5, "start", "bold", GREEN)
f.text(CX0, CY0 + CHH + 34, f"压缩：全量回填 {len(ev_raw)} 次（虚线）vs 转存 {len(ev_sp)} 次（实线）；每次 60K → 2K 摘要，之后前缀按未命中价重建", 10.5, "start", "bold", DARK)
f.text(CX0, CY0 + CHH + 54, "阈值 = floor(min(W × r, W − O − headroom))；太低压得太勤，缓存重建 + 重读文件反而更贵（曲线为示意）", 10, color=MUTED)
# 右：压缩锚定 + 会话树
RX = 700
f.line(RX - 20, y + 4, RX - 20, y + 300, "#D5D9E0", 1, dash=True)
f.text(RX, y + 14, "压缩前钩子把这三样锚进 ## Critical Context", 11.5, "start", "bold")
for k, s in enumerate(["不可变约束（用户禁令）", "正在改的文件清单", "最近失败的测试命令"]):
    f.rect(RX, y + 26 + k * 26, 230, 22, KIND["purple"][0], PURPLE, 1, 4)
    f.text(RX + 10, y + 41 + k * 26, s, 10.5, "start", "bold", PURPLE)
f.text(RX + 240, y + 41, "通用摘要会丢", 10.5, "start", "bold", RED)
f.text(RX + 240, y + 59, "trim_messages 一刀切", 10, "start", color=MUTED)
f.text(RX + 240, y + 75, "会裁掉禁令", 10, "start", color=MUTED)
TY = y + 126
f.text(RX, TY, "会话树：分叉 = 把 leafId 移回早期节点", 11.5, "start", "bold")
tn = {"r": (RX + 20, TY + 58), "a": (RX + 90, TY + 58), "b": (RX + 160, TY + 36), "c": (RX + 230, TY + 36), "d": (RX + 300, TY + 36),
      "e": (RX + 160, TY + 82), "f": (RX + 230, TY + 82)}
for a, b in [("r", "a"), ("a", "b"), ("b", "c"), ("c", "d"), ("a", "e"), ("e", "f")]:
    dead = b in "bcd"
    f.line(tn[a][0] + 10, tn[a][1], tn[b][0] - 10, tn[b][1], "#C3C9D3" if dead else GREEN, 1.3, dash=dead)
for k, (x, yy) in tn.items():
    dead = k in "bcd"
    f.dot(x, yy, 9, "#F3F4F6" if dead else KIND["idx"][0], "#9AA3B2" if dead else GREEN, 1.4)
f.text(RX + 230, TY + 20, "6 步报错与废代码：移出上下文、留盘审计", 10, "middle", "bold", MUTED)
f.rect(RX + 300, TY + 70, 120, 24, "#FFF4C2", "#C9A227", 1.2, 4)
f.text(RX + 360, TY + 86, "branch_summary", 10, "middle", "bold", DARK)
f.line(RX + 240, TY + 82, RX + 298, TY + 82, "#C9A227", 1.2)
f.text(RX, TY + 118, "教训带进新分支（“为什么那方案不行”），/new 重开会丢", 10.5, "start", "bold", GREEN)
f.text(RX, TY + 136, "追加写 JSONL：崩溃只伤最后一行；别多进程写同一文件", 10, color=MUTED)
# 底：三种按需载体 + context-mode
BY = y + 320
f.line(48, BY - 12, 1152, BY - 12, "#D5D9E0", 1, dash=True)
f.text(60, BY + 6, "平时常驻多少 token（示意）", 11.5, "start", "bold")
carriers = [("AGENTS.md", "每步常驻", 140, PURPLE), ("Skill", "平时一行目录，触发才加载正文", 14, GREEN), ("Stop 钩子 / Extension", "平时 0，确定性代码硬执行", 1, BLUE)]
for k, (nm, note, w, col) in enumerate(carriers):
    yy = BY + 18 + k * 26
    f.text(200, yy + 13, nm, 10.5, "end", "bold", col)
    f.rect(208, yy + 2, max(w, 2), 16, col, "none", 0, 2)
    f.text(214 + w, yy + 14, note, 10.5, "start", color=INK)
f.text(60, BY + 104, "选型：提醒能解决写 Skill；必须 100% 执行或硬拦截写 Extension（与宿主同权限，要审计）", 10.5, "start", "bold", DARK)
f.text(640, BY + 6, "context-mode：45–100KB 输出先进 FTS5 索引", 11.5, "start", "bold")
f.rect(640, BY + 18, 220, 22, "#FDE2E1", RED, 1, 3)
f.text(750, BY + 33, "kubectl logs 全文回填", 10, "middle", "bold", RED)
f.text(868, BY + 33, "3 次查询吃 40% 窗口", 10.5, "start", "bold", RED)
f.rect(640, BY + 48, 220, 22, KIND["idx"][0], GREEN, 1, 3)
f.text(750, BY + 63, "“共 600 行，已建索引”", 10, "middle", "bold", GREEN)
f.text(868, BY + 63, "再用 ERROR OR 502 取 Top-K 行", 10.5, "start", "bold", GREEN)
f.text(640, BY + 92, "约 8KB 以下要通读的短文件别拦；被剪掉的部分模型没看到", 10, color=MUTED)
y = Y + H + 20

# ================= ⑤ 工具层 =================
Y = y
H = 500
y = f.section(Y, H, "⑤ 工具层：schema 每轮重复付费，按需检索省 >85%；代码动作 15 轮压成 1 次",
              "AG.3.2 · AG.3.3 · AG.3.4 · AG.3.5 · AG.3.6 · AG.3.7")
f.text(60, y + 14, "工具定义吃多少 token / 步", 12, "start", "bold")
bars = [("80 个工具全量（150–300 / 个）", 15, 20, RED), ("60 个工具全量（MCP）", 12, 20, RED), ("核心 6 个 + tool_search 元工具", 0.4, 1.2, GREEN)]
for k, (nm, lo, hi, col) in enumerate(bars):
    yy = y + 30 + k * 34
    f.text(60, yy + 12, nm, 10.5, "start")
    f.rect(270, yy + 2, lo * 12, 14, col, "none", 0, 2)
    f.rect(270 + lo * 12, yy + 2, (hi - lo) * 12, 14, col, "none", 0, 2, op=0.4)
    f.text(276 + hi * 12, yy + 14, f"{lo:g}k–{hi:g}k", 10.5, "start", "bold", col)
f.text(60, y + 140, "search + extract 前置裁剪返回体：省 > 85%，代价是首次用新工具多 1 轮；≤ 5 个核心工具直接注入", 10.5, "start", "bold", GREEN)
f.text(60, y + 160, "6 个 search_* 并存 → pattern / query 常填混；描述改一句全员变，要版本化灰度；报错要告诉模型怎么做", 10, color=MUTED)
f.text(60, y + 178, "tools 数组顺序要固定：动态增删会击穿前缀缓存", 10, color=MUTED)
# code mode
CY = y + 206
f.text(60, CY, "读 15 个文件、解析 JSON、求错误率 Top3", 12, "start", "bold")
f.text(60, CY + 28, "原生工具", 10.5, "start", "bold", RED)
for i in range(15):
    f.rect(140 + i * 26, CY + 16, 10, 18, KIND["ffn"][0], BLUE, 0.8, 2)
    f.rect(151 + i * 26, CY + 16, 12, 18, KIND["idx"][0], GREEN, 0.8, 2)
f.text(140 + 15 * 26 + 6, CY + 30, "15 轮串行", 11, "start", "bold", RED)
f.text(60, CY + 64, "code mode", 10.5, "start", "bold", GREEN)
f.rect(140, CY + 52, 10, 18, KIND["ffn"][0], BLUE, 0.8, 2)
f.rect(152, CY + 52, 120, 18, "#ECE6FA", PURPLE, 1, 3)
f.text(212, CY + 65, "脚本：for f in files…", 9.5, "middle", "bold", PURPLE)
f.text(282, CY + 66, "1 次 LLM 调用，中间结果留在脚本内存", 11, "start", "bold", GREEN)
f.text(60, CY + 96, "QuickJS 沙箱：无 OS / FS / Net，只能调白名单 tools.*；1–2 步交互、单点编辑仍用原生工具", 10, color=MUTED)
# 错误分层
EY = CY + 120
f.text(60, EY, "工具报错分两类，绝不混用", 12, "start", "bold")
node(60, EY + 14, 90, 30, "报错", "attn", DARK)
f.arrow(150, EY + 29, 190, EY + 18, "#4B5563", 1.2)
f.arrow(150, EY + 29, 190, EY + 52, "#4B5563", 1.2)
f.text(194, EY + 22, "429 / 超时 / 断连 → 令牌桶 + 指数退避重试", 10.5, "start", "bold", BLUE)
f.text(194, EY + 56, "参数错 / 越权 / 测试不过 → 带诊断返工，≤ 3 次 → failed，下游 blocked，转人工", 10.5, "start", "bold", GREEN)
f.text(60, EY + 84, "反例：模型换花样连试 40 次 × 外层 retry = 5 → 放大成 200 次，一夜烧光配额", 10.5, "start", "bold", RED)
# 右：MCP / A2A
RX = 700
f.line(RX - 20, y + 4, RX - 20, y + 440, "#D5D9E0", 1, dash=True)
f.text(RX, y + 14, "MCP（纵向）：Agent ↔ 工具，JSON-RPC", 12, "start", "bold")
f.rect(RX, y + 30, 100, 150, KIND["ffn"][0], BLUE, 1.2, 6)
f.text(RX + 50, y + 50, "harness", 11, "middle", "bold", BLUE)
f.rect(RX + 330, y + 30, 100, 150, KIND["idx"][0], GREEN, 1.2, 6)
f.text(RX + 380, y + 50, "MCP 服务", 11, "middle", "bold", GREEN)
msgs = [("initialize：协商能力", True), ("tools/list：工具 + schema", True), ("tools/call", True), ("结果", False)]
for k, (m, right) in enumerate(msgs):
    yy = y + 76 + k * 26
    if right:
        f.arrow(RX + 102, yy, RX + 328, yy, "#4B5563", 1.2)
    else:
        f.arrow(RX + 328, yy, RX + 102, yy, GREEN, 1.2)
    f.text(RX + 215, yy - 5, m, 10, "middle", "bold", INK if right else GREEN)
f.text(RX, y + 198, "stdio 或 Streamable HTTP；stdout 只许协议消息，调试打 stderr", 10, color=MUTED)
f.text(RX, y + 214, "暴露成 mcp__<server>__<tool>；远程要 OAuth2 / mTLS + 按租户限流", 10, color=MUTED)
f.text(RX, y + 244, "A2A（横向）：Agent ↔ Agent，委托有状态任务", 12, "start", "bold")
f.rect(RX, y + 256, 110, 26, "#FFF4C2", "#C9A227", 1.2, 4)
f.text(RX + 55, y + 273, "Agent Card 自述", 10, "middle", "bold", DARK)
st = [("working", BLUE), ("input-required", ORANGE), ("completed", GREEN)]
x = RX
for k, (s, col) in enumerate(st):
    x2 = f.pill(x, y + 296, s, col, 10)
    if k < 2:
        f.arrow(x2 + 2, y + 307, x2 + 18, y + 307, col, 1.2)
    x = x2 + 20
f.text(RX, y + 336, "Card 是自述不是证明：上线前用己方用例 smoke eval", 10.5, "start", "bold", RED)
f.text(RX, y + 354, "调用方设超时、重试、Schema 校验、降级路径", 10, color=MUTED)
f.text(RX, y + 380, "MCP = 拿起工具干活、调用即返回；A2A = 找隔壁部门协作", 10.5, "start", "bold", DARK)
y = Y + H + 20

# ================= ⑥ 规划与 harness =================
Y = y
H = 430
y = f.section(Y, H, "⑥ 同一任务四种跑法：直接做忘 CHANGELOG；/plan 先对齐，/goal 设花费上限，Ralph 用 token 换清醒",
              "AG.2.2 · AG.2.3 · AG.1.2")
ACT = {"r": ("#E5E7EB", "#6B7280", "读"), "i": ("#DCEBFA", BLUE, "写"), "x": ("#FDE2E1", RED, "修"), "t": ("#DFF3E4", GREEN, "测"),
       "c": ("#ECE6FA", PURPLE, "记"), "g": ("#FFF4C2", "#C9A227", "审")}
runs = [
    ("直接做", "rriixxxxxxxxxxt", "收尾项被日志挤掉，宣布完成", False),
    ("/plan", "rrgiiixxxttc", "只读调研 → 人审批 → 执行", True),
    ("/goal", "riixxxxxtt|riitc", "判定没达标就再来一轮；同上下文易自我说服", True),
    ("Ralph", "rriixx|rrrxtt|rrrc", "每轮全新子 Agent，读进度文件接力", True),
]
for k, (nm, seq, note, ok) in enumerate(runs):
    yy = y + 20 + k * 52
    f.text(60, yy + 17, nm, 12, "start", "bold", GREEN if ok else RED)
    x = 130
    ctx = 0
    for ch in seq:
        if ch == "|":
            f.line(x + 2, yy - 4, x + 2, yy + 34, "#4B5563", 1.2, dash=True)
            if nm == "Ralph":
                ctx = 0
            x += 8
            continue
        fl, stc, lab = ACT[ch]
        f.rect(x, yy, 26, 24, fl, stc, 1, 3)
        f.text(x + 13, yy + 16, lab, 10, "middle", "bold", stc)
        ctx += 1
        f.rect(x, yy + 27, 26, 5, "#4B5563", "none", 0, 1, op=min(1, 0.08 + ctx * 0.07))
        x += 28
    if not ok:
        f.rect(x + 4, yy, 26, 24, "#FFFFFF", RED, 1.4, 3, dash=True)
        f.text(x + 17, yy + 16, "记", 10, "middle", "bold", RED)
        f.text(x + 36, yy + 16, "✗ 忘了 CHANGELOG", 11, "start", "bold", RED)
        x += 150
    f.text(max(x + 10, 640), yy + 16, note, 10.5, "start", "bold" if not ok else "normal", RED if not ok else INK)
lg = y + 228
for k, ch in enumerate("rixtcg"):
    fl, stc, lab = ACT[ch]
    nm = {"r": "读代码", "i": "实现", "x": "修 import 报错", "t": "跑测试", "c": "写 CHANGELOG", "g": "人审计划"}[ch]
    f.rect(130 + k * 110, lg, 14, 14, fl, stc, 1, 2)
    f.text(148 + k * 110, lg + 11, nm, 9.5, "start", color=MUTED)
f.text(130, lg + 32, "格子下灰条越深 = 上下文越满；竖虚线 = 新一轮（Ralph 上下文清零，冷启动重读代码，总 token 更高）", 10, color=MUTED)
f.text(60, lg + 60, "/goal 必须配花费上限：按真实 usage 熔断，单格 > 2 元、整门课 > 60 元自动中止", 10.5, "start", "bold", DARK)
f.text(640, lg + 60, "计划审阅没设 on_user_question 会一直等", 10.5, color=MUTED)
f.text(60, lg + 82, "外壳价值看长任务：sdk-minimal（文件 + shell）vs sdk（30+ 工具、Skill、子 Agent、审批）", 10.5, color=INK)
f.text(760, lg + 82, "简单题上完整外壳只是更贵", 10.5, "start", "bold", RED)
f.text(60, lg + 104, "Reflexion：失败轨迹 → 语言反思写进情节记忆 → 同题重试；只有 0/1 结果时只能盲猜，带报错栈能一次定位多个 bug", 10.5, color=MUTED)
f.text(60, lg + 126, "换基座时做消融：删掉不再有正收益的规则（Bitter Lesson 式做减法）", 10.5, "start", "bold", GREEN)
y = Y + H + 20

# ================= ⑦ 对比 =================
Y = y
rows = [
    ("AG.3.5", "60 个工具全量注入", "tool_search + extract", "12k–20k → 400–1,200 tokens / 步", (16, 0.8)),
    ("AG.1.4", "厚内核：35 工具 + 8000 字规则", "4 正交工具 + 扩展", "首步 12k–18k → 约 1.5k tokens", (15, 1.5)),
    ("AG.3.4", "JSON 单步调用 15 轮", "code mode 写脚本", "15 次 LLM 调用 → 1 次", (15, 1)),
    ("AG.3.3", "裸重试 40 次 × retry 5", "分类退避 + 返工 ≤ 3", "200 次尝试 → 最多 3 次返工后转人工", (200, 3)),
    ("AG.4.3", "大输出全量回填", "落盘取件单 / FTS5 索引", "3 次查询吃 40% 窗口 → 一句回执", None),
    ("AG.4.4", "破坏性摘要", "非破坏性 compaction 节点 + 锚定", "原文可回溯，约束不丢", None),
    ("AG.4.5", "线性会话 / /new 重开", "树状会话 + 分支摘要", "废代码移出上下文，教训留下", None),
    ("AG.2.3", "同会话自评", "测试 / 报错栈 + Stop 钩子", "> 90% LGTM → 测试不过不许停", None),
    ("AG.2.2", "同会话 /goal 循环", "Ralph 每轮清空上下文", "不被前序错误带偏，代价是总 token 更高", None),
]
H = 70 + len(rows) * 38
y = f.section(Y, H, "⑦ 经典 vs 新做法：同一个 15 步任务，每换一样省多少", "AG.1.4 · AG.2.2–2.3 · AG.3.3–3.5 · AG.4.3–4.5")
f.text(240, y + 4, "经典做法", 11, "middle", "bold", MUTED)
f.text(540, y + 4, "新做法", 11, "middle", "bold", GREEN)
for k, (pid, old, new, lab, nums) in enumerate(rows):
    yy = y + 18 + k * 38
    f.text(60, yy + 18, pid, 10, "start", color=MUTED)
    f.rect(110, yy + 2, 260, 26, GRAYF, GRAYS, 1, 13)
    f.text(240, yy + 19, old, 11, "middle", "bold", MUTED)
    f.arrow(374, yy + 15, 404, yy + 15, GREEN, 1.4)
    f.rect(408, yy + 2, 264, 26, KIND["idx"][0], GREEN, 1.2, 13)
    f.text(540, yy + 19, new, 11, "middle", "bold", GREEN)
    if nums:
        a, b = nums
        m = max(a, b)
        f.rect(688, yy + 3, a / m * 90, 10, "#9AA3B2", "none", 0, 2)
        f.rect(688, yy + 15, max(b / m * 90, 2), 10, GREEN, "none", 0, 2)
    f.verdict(790, yy + 20, True, lab, 11)
y = Y + H + 20

y = lineage_panel(f, y, FID, "⑧")
finish(f, y, FID, f"账本：命中 0.014 vs 未命中 0.44 美元/百万 token（约 30×）· 前缀 12K + 每轮 1.5K、20 步：命中 95% ${curves[0.95][-1][1]:.3f} vs 0% ${curves[0.0][-1][1]:.3f} · "
       "首步上下文税 12k–18k vs Pi 1.5k · 60 工具 12k–20k → 400–1,200 · 自查 > 90% LGTM · 返工 ≤ 3 · 熔断单格 > 2 元 · "
       "示意 / 估算：15 步着色、上下文曲线（每步 +3.5K、阈值 100K、200KB ≈ 50K token）、常驻 token 条")

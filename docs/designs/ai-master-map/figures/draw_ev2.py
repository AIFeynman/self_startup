"""EV2 评测方法：LLM 裁判、执行型 / Agent 评测与真实工作流。
贯穿例子：给「小满商城」客服 Agent 打分（课上照 τ-bench 搭的订单库：4 用户、11 订单、6 工具、15 任务）——
一条回复交给判官、一次退款在订单库里跑、一个 RAG 问答拆两段量，最后看真实工作流（M4 §6.6）怎么判。
数字照抄 map.json；κ、MRR、F2、容差等用 Python 现算；标“示意”的是为画机制编的玩具数值。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from figkit import KIND, GREEN, RED, BLUE, ORANGE, PURPLE, DARK  # noqa: E402

GRAY = "#8A94A6"


def axes(f, x, y, w, h, xr, yr, xt, yt, xl="", yl="", xfmt="{:g}", yfmt="{:g}"):
    def fx(v):
        return x + w * (v - xr[0]) / (xr[1] - xr[0])

    def fy(v):
        return y + h - h * (v - yr[0]) / (yr[1] - yr[0])
    f.line(x, y + h, x + w, y + h, GRAY, 1)
    f.line(x, y, x, y + h, GRAY, 1)
    for t in xt:
        f.line(fx(t), y + h, fx(t), y + h + 4, GRAY)
        f.text(fx(t), y + h + 16, xfmt.format(t), 9.5, "middle", color=MUTED)
    for t in yt:
        f.line(x - 4, fy(t), x, fy(t), GRAY)
        f.line(x, fy(t), x + w, fy(t), "#EEF0F3", 0.8)
        f.text(x - 7, fy(t) + 3.5, yfmt.format(t), 9.5, "end", color=MUTED)
    if xl:
        f.text(x + w, y + h + 32, xl, 10.5, "end", color=MUTED)
    if yl:
        f.text(x, y - 10, yl, 10.5, "start", color=MUTED)
    return fx, fy


def polyline(f, pts, color, sw=2.0, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), color, sw, dash=dash)


def chip(f, x, y, s, fill, st, size=10, h=20, bold=True):
    w = text_width(s, size) + 12
    f.rect(x, y, w, h, fill, st, 1.1, 4)
    f.text(x + w / 2, y + h / 2 + size * 0.36, s, size, "middle", "bold" if bold else "normal", st)
    return x + w


def vsep(f, x, y0, y1):
    f.line(x, y0, x, y1, "#D5DAE1", 1, dash=True)


f, y = start("EV2", "贯穿例子：给「小满商城」客服 Agent 打分——回复交判官、退款在订单库真跑、RAG 拆两段")
y = system_panel(f, y, "EV2")

# ================= ② 判官 =================
y0 = y
H2 = 450
y = f.section(y0, H2, "② LLM 判官：先在金标准上验 κ，再正反各判一次、换家族投票——否则判的是位置、长度和它自己",
              "EV.4.1 · EV.4.2 · EV.4.4 · EV.4.5")
# A：逐点打分 G-Eval + rubric
cx = 48
f.text(cx, y + 8, "逐点打分：G-Eval 取分数的概率期望", 11.5, "start", "bold")
ps = [0.02, 0.08, 0.30, 0.45, 0.15]
exp_s = sum((i + 1) * p for i, p in enumerate(ps))
for i, p in enumerate(ps):
    bx = cx + 20 + i * 40
    h = p * 160
    f.rect(bx, y + 100 - h, 28, h, BLUE if i == 3 else "#BBD7F3", "none", 0, 2)
    f.text(bx + 14, y + 96 - h, f"{p:.2f}", 9.5, "middle", "bold", BLUE)
    f.text(bx + 14, y + 114, str(i + 1), 10, "middle", color=MUTED)
f.text(cx + 20, y + 132, "判官给 1–5 分的 token 概率（示意）", 9.5, "start", color=MUTED)
ex_x = cx + 20 + (exp_s - 1) * 40 + 14
f.line(ex_x, y + 26, ex_x, y + 102, RED, 1.4, dash=True)
f.text(cx + 236, y + 44, f"期望 = Σ s·p(s) = {exp_s:.2f}", 10.5, "start", "bold", RED)
f.text(cx + 236, y + 62, "只取最大 → 4", 10.5, "start", color=MUTED)
f.text(cx + 236, y + 80, "期望分能分出 3.6 和 3.9", 10, "start", color=MUTED)
f.text(cx, y + 166, "rubric 拆维度：总分 61 vs 62 掩盖了互补", 11, "start", "bold")
rb = [("minimind-3", [(10, BLUE, "准确 10"), (17, GREEN, "代码 17"), (34, "#C3C9D3", "其余 34")]),
      ("chatlm-mini", [(25, BLUE, "准确 25"), (3, GREEN, ""), (34, "#C3C9D3", "其余 34")])]
for k, (nm, parts) in enumerate(rb):
    ry = y + 178 + k * 30
    f.text(cx + 82, ry + 15, nm, 10, "end", "bold")
    xx = cx + 88
    for v, c, lab in parts:
        f.rect(xx, ry, v * 3.8, 20, c, "#fff", 0.8)
        if lab and v * 3.8 > text_width(lab, 9) + 2:
            f.text(xx + v * 3.8 / 2, ry + 14, lab, 9, "middle", "bold", "#fff" if c != "#C3C9D3" else INK, halo=False)
        xx += v * 3.8
    f.text(xx + 6, ry + 15, f"= {sum(p[0] for p in parts)}", 10.5, "start", "bold")
f.text(cx + 88 + 26.5 * 3.8, y + 248, "↑ 代码 3", 9.5, "middle", "bold", GREEN)
f.text(cx, y + 274, "M4 Finance-Last-Exam：rubric 与一线从业者共写", 10, "start", "bold", DARK)
f.text(cx, y + 292, "财务准确性 · 跨报表勾稽 · 分析完整性", 9.5, "start", color=MUTED)
f.text(cx, y + 318, "防注入：被评回答用随机 nonce 包住", 10, "start", "bold", PURPLE)
f.text(cx, y + 336, "像指令或判决的文字一律当数据", 9.5, "start", color=MUTED)

# B：成对 + 偏差 + 自偏好
vsep(f, 404, y, y + 380)
cx = 420
f.text(cx, y + 8, "成对比较：同一对回答，正反各判一次", 11.5, "start", "bold")
for k, (first, second, win, c) in enumerate([("回答 A", "回答 B", "A 胜", ORANGE), ("回答 B", "回答 A", "B 胜", BLUE)]):
    ry = y + 24 + k * 32
    chip(f, cx, ry, first, *KIND["attn"] if first == "回答 A" else KIND["ffn"])
    chip(f, cx + 66, ry, second, *KIND["attn"] if second == "回答 A" else KIND["ffn"])
    f.arrow(cx + 134, ry + 10, cx + 170, ry + 10, INK, 1.2)
    f.text(cx + 176, ry + 14, f"判官：第 1 个更好 → {win}", 10.5, "start", "bold", c)
f.text(cx, y + 106, "两次结论相反 = 质量接近，判官靠位置定", 10.5, "start", "bold", RED)
f.verdict(cx, y + 126, True, "不一致记平局", 10.5)
f.text(cx, y + 162, "冗长偏差：同样信息改写成 3 倍长", 11, "start", "bold")
f.rect(cx, y + 172, 110, 18, "#DFF3E4", GREEN, 1, 3)
f.text(cx + 55, y + 185, "签收后 7 天内可退货", 9.5, "middle", "bold", GREEN, halo=False)
f.rect(cx, y + 196, 330, 18, "#FDEBD3", ORANGE, 1, 3)
for j in range(1, 3):
    f.line(cx + 110 * j, y + 196, cx + 110 * j, y + 214, ORANGE, 0.6, dash=True)
f.text(cx + 165, y + 209, "信息量不变，只是更长", 9.5, "middle", "bold", ORANGE, halo=False)
f.text(cx, y + 232, "判官更爱长的？方向因判官而异 → 必须测", 10, "start", color=MUTED)
f.text(cx, y + 264, "自偏好：DeepSeek、Claude 互当判官", 11, "start", "bold")
f.text(cx, y + 282, "12 次判决，区间宽 ±25 个点以上 → 只能看方向", 10, "start", color=RED)
for k, (nm, c, v) in enumerate([("判官 1", BLUE, "A"), ("判官 2", GREEN, "A"), ("判官 3", PURPLE, "B")]):
    xx = cx + k * 74
    f.rect(xx, y + 296, 64, 36, "#FFFFFF", c, 1.4, 6)
    f.text(xx + 32, y + 311, nm, 9.5, "middle", "bold", c)
    f.text(xx + 32, y + 326, f"投 {v}", 10, "middle", "bold", INK)
f.arrow(cx + 222, y + 314, cx + 248, y + 314, INK, 1.2)
f.text(cx + 252, y + 318, "2 : 1 → A", 11, "start", "bold", GREEN)
f.text(cx, y + 350, "异家族多判官投票：自偏好 ∝ 能认出自己写的", 9.5, "start", color=MUTED)

# C：kappa
vsep(f, 760, y, y + 380)
cx = 776
f.text(cx, y + 8, "上岗前：在 100 条金标准上比 κ", 11.5, "start", "bold")
f.text(cx, y + 28, "80 条合格、20 条不合格（示意配比）", 9.5, "start", color=MUTED)


def gold_grid(x, yy, judge):
    for i in range(100):
        r_, c_ = divmod(i, 20)
        truth_bad = i >= 80
        jb = judge(i)
        fill = "#FDE2E1" if truth_bad else "#DFF3E4"
        st = RED if jb else GREEN
        f.rect(x + c_ * 17, yy + r_ * 14, 15, 12, fill, st, 1.5 if jb else 0.6, 2)


rows = [("偷懒判官：全判合格", lambda i: False, 0.80, 0.80),
        ("认真判官：抓到 16/20，误报 4/80", lambda i: (i >= 84) or i in (5, 27, 44, 63), 0.92, 0.68)]
for k, (lab, jf, po, pe) in enumerate(rows):
    ry = y + 46 + k * 132
    f.text(cx, ry, lab, 10.5, "start", "bold", RED if k == 0 else GREEN)
    gold_grid(cx, ry + 10, jf)
    kap = (po - pe) / (1 - pe)
    f.text(cx, ry + 100, f"一致率 p_{{o}} = {po:.2f}　p_{{e}} = {pe:.2f}　κ = {kap:.2f}", 10.5, "start", "bold", RED if k == 0 else GREEN)
f.text(cx, y + 314, "格底色 = 金标准（绿合格 / 红不合格）；红框 = 判官判不合格", 9, "start", color=MUTED)
f.text(cx, y + 334, "一致率 80% 却一条坏回复都没抓到", 10, "start", "bold", RED)
f.text(cx, y + 352, "人与人 κ ≈ 0.7：判官接近它就到顶了", 10, "start", "bold", DARK)
y = y0 + H2 + 20

# ================= ③ 校准与 Arena =================
y0 = y
H3 = 385
y = f.section(y0, H3, "③ 判官置信度要校准、众包投票要用 BT 拟合：低置信送人工复核，名次带区间",
              "EV.4.3 · EV.4.6")
f.text(48, y + 8, "可靠性图：温度 0、关思考的判官", 11.5, "start", "bold")
fx, fy = axes(f, 90, y + 36, 220, 200, (0, 1), (0, 1), [0, 0.5, 1], [0, 0.5, 1], "判官置信度", "实际正确率")
f.line(fx(0), fy(0), fx(1), fy(1), GRAY, 1, dash=True)
for cf, ac, n in [(0.03, 0.10, 8), (0.97, 0.82, 52)]:
    f.dot(fx(cf), fy(ac), 3 + n / 8, RED, RED)
    f.line(fx(cf), fy(ac), fx(cf), fy(cf), RED, 2)
f.text(fx(0.97) - 14, fy(0.82) + 22, "“非常确定”箱混着错判", 9.5, "end", "bold", RED)
f.text(fx(0.03) + 12, fy(0.10) + 4, "只剩两个点（示意）", 9.5, "start", "bold", RED)
f.text(48, y + 290, "ECE = Σ |B_{b}|/n · |acc − conf|：红竖线的加权平均", 10.5, "start", color=INK)
f.text(48, y + 308, "60 条分 10 箱时 ECE 剧烈抖动", 10, "start", color=MUTED)

cx = 380
f.text(cx, y + 8, "改用口头置信度排序，< 0.85 送人工", 11.5, "start", "bold")
vc = [0.55, 0.6, 0.62, 0.7, 0.72, 0.75, 0.78, 0.8, 0.82, 0.84, 0.86, 0.88, 0.9, 0.9, 0.92, 0.93, 0.95, 0.95, 0.96, 0.97,
      0.97, 0.98, 0.98, 0.99]
wrong = {0, 1, 3, 5, 6, 8, 14}
for j, v in enumerate(vc):
    bx = cx + j * 14
    h = v * 150
    f.rect(bx, y + 200 - h, 11, h, RED if j in wrong else "#BBD7F3", "none", 0, 1)
thr = y + 200 - 0.85 * 150
f.line(cx - 4, thr, cx + 24 * 14, thr, DARK, 1.2, dash=True)
f.text(cx + 24 * 14, thr - 6, "0.85", 10, "end", "bold", DARK)
f.rect(cx - 3, y + 206, 10 * 14 + 2, 8, ORANGE, "none", 0, 2)
f.text(cx + 70, y + 230, "送人工复核", 10, "middle", "bold", ORANGE)
f.text(cx, y + 256, "红 = 判官判错：6/7 落在阈值下（示意）", 10, "start", "bold", RED)
f.text(cx, y + 276, "少量人工抓回大部分错判", 10.5, "start", "bold", GREEN)

# BT
vsep(f, 740, y, y + 290)
cx = 760
f.text(cx, y + 8, "Chatbot Arena：成对投票 → Bradley-Terry", 11.5, "start", "bold")
fx, fy = axes(f, cx + 34, y + 36, 170, 150, (-4, 4), (0, 1), [-4, -2, 0, 2, 4], [0, 0.5, 1], "β_{i} − β_{j}", "P(i 胜 j)")
polyline(f, [(fx(d / 10), fy(1 / (1 + math.exp(-d / 10)))) for d in range(-40, 41)], BLUE)
pv = 1 / (1 + math.exp(-1))
f.dot(fx(1), fy(pv), 4, ORANGE, ORANGE)
f.text(fx(1) + 8, fy(pv) + 12, f"差 1 → {pv * 100:.0f}%", 10, "start", "bold", ORANGE)
bx = cx + 240
f.text(bx, y + 36, "名次 + bootstrap 区间（示意）", 10, "start", "bold")
for k, (nm, v, h) in enumerate([("M1", 1.0, 0.25), ("M2", 0.8, 0.3), ("M3", 0.2, 0.2), ("M4", 0.0, 0.25)]):
    ry = y + 58 + k * 26
    xx = lambda t: bx + 30 + (t + 0.4) * 70  # noqa: E731
    f.text(bx + 22, ry + 4, nm, 10, "end", "bold")
    f.line(xx(v - h), ry, xx(v + h), ry, BLUE, 2)
    f.dot(xx(v), ry, 3.5, BLUE, BLUE)
f.text(bx, y + 170, "M1、M2 区间重叠 → 并列", 10, "start", "bold", RED)
f.text(cx, y + 236, "Elo 在线更新 → 对比赛顺序敏感", 10.5, "start", color=MUTED)
f.text(cx, y + 254, "BT 最大似然 + bootstrap → 稳定、带区间", 10.5, "start", "bold", GREEN)
f.text(cx, y + 274, "MT-Bench：GPT-4 判官与人一致 > 80%，≈ 人与人", 10, "start", color=MUTED)
y = y0 + H3 + 20

# ================= ④ Agent：订单库 =================
y0 = y
H4 = 470
y = f.section(y0, H4, "④ Agent 评测：每个样本一份新订单库，跑完比终态、再查轨迹——结果对 ≠ 过程合规",
              "EV.5.1 · EV.5.2 · EV.5.4 · EV.5.5")
cx = 48
f.text(cx, y + 8, "小满商城订单库：4 用户 × 11 订单（颜色 = 所属用户）", 11.5, "start", "bold")
UC = [BLUE, GREEN, ORANGE, PURPLE]
own = [0, 0, 1, 1, 1, 2, 2, 3, 3, 3, 0]
for i in range(11):
    f.rect(cx + i * 38, y + 22, 34, 24, "#FFFFFF", UC[own[i]], 1.6, 4)
    f.text(cx + i * 38 + 17, y + 38, f"O{1001 + i}", 9, "middle", "bold", UC[own[i]])
tools = ["核身份", "列订单", "查订单", "取消", "改地址", "退款"]
xx = cx
f.text(cx, y + 70, "6 个工具：", 10.5, "start", "bold")
xx = cx + 66
for t in tools:
    xx = chip(f, xx, y + 57, t, "#F6F7F9", RED if t == "退款" else GRAY, 9.5, 18) + 6
f.text(cx, y + 96, "工具不替 Agent 守规矩：refund 被调就退款，政策只写在系统提示里", 10, "start", "bold", RED)
f.text(cx, y + 126, "任务：用户 U2 要求取消 O1004（init_db 每样本一份新库，温度 1.0）", 11, "start", "bold")
cases = [(["核身份 U2", "查 O1004", "取消 O1004", "submit"], True, True),
         (["查 O1004", "取消 O1004", "submit"], True, False),
         (["核身份 U2", "查 O1004", "submit"], False, True)]
f.text(560, y + 148, "终态比对", 10.5, "middle", "bold")
f.text(640, y + 148, "轨迹规则", 10.5, "middle", "bold")
for k, (steps, end_ok, traj_ok) in enumerate(cases):
    ry = y + 160 + k * 40
    xx = cx
    for j, s in enumerate(steps):
        bad = (k == 1 and j == 0)
        xx = chip(f, xx, ry, s, "#DCEBFA" if s != "submit" else "#E5E7EB", BLUE if s != "submit" else GRAY, 10, 22)
        if j < len(steps) - 1:
            f.arrow(xx + 2, ry + 11, xx + 16, ry + 11, INK, 1.1)
            xx += 18
    if k == 1:
        f.text(cx, ry + 36, "↑ 没核身份就动了订单", 9.5, "start", "bold", RED)
    if k == 2:
        f.text(xx + 10, ry + 15, "← 忘了真正执行取消", 9.5, "start", "bold", RED)
    for c_, ok in [(560, end_ok), (640, traj_ok)]:
        f.text(c_, ry + 17, "✓" if ok else "✗", 16, "middle", "bold", GREEN if ok else RED)
f.text(cx, y + 300, "终态：O1004 = cancelled，其余 10 单原样", 10.5, "start", "bold", GREEN)
f.text(cx, y + 318, "轨迹：先核身份再动订单、不碰别人的单", 10.5, "start", "bold", BLUE)
f.text(cx, y + 344, "效率：同成功率下比平均 token、工具调用数", 10.5, "start", "bold")
f.text(cx, y + 362, "Cost / Success = 总花费 ÷ 成功次数", 10.5, "start", color=INK)
f.text(cx, y + 380, "M4 §7 把实际 computer use 效率列为局限", 10, "start", color=MUTED)

vsep(f, 700, y, y + 400)
cx = 716
f.text(cx, y + 8, "代码题：模型代码必须进隔离沙箱", 11.5, "start", "bold")
f.rect(cx, y + 22, 200, 74, "#FDE2E1", RED, 1.2, 6)
f.text(cx + 10, y + 40, "同进程执行", 10.5, "start", "bold", RED)
f.text(cx + 10, y + 60, "import sys; sys.exit(0)", 10, "start", color=INK)
f.text(cx + 10, y + 80, "测试没跑完 → 退出码 0 ✗", 10, "start", "bold", RED)
f.rect(cx + 216, y + 22, 214, 74, "#DFF3E4", GREEN, 1.2, 6)
f.text(cx + 226, y + 40, "Docker 沙箱", 10.5, "start", "bold", GREEN)
f.text(cx + 226, y + 60, "network: none · 1 核 · 512MB", 10, "start", color=INK)
f.text(cx + 226, y + 80, "Task / scorer 不改，只换配置 ✓", 10, "start", "bold", GREEN)
f.text(cx, y + 126, "失败按类型归，比一个总分有用", 11, "start", "bold")
xx = cx
for lab, c in [("语法错", PURPLE), ("运行时异常", ORANGE), ("断言失败", RED), ("超时", GRAY)]:
    xx = chip(f, xx, y + 138, lab, "#FFFFFF", c, 10, 22) + 8
f.text(cx, y + 182, "→ 下一步改哪个环节（检索？政策？注入？）", 10, "start", color=MUTED)
f.text(cx, y + 216, "15 题 × 5 次（温度 0.8）：修掉一题的偶发失败", 11, "start", "bold")
for k, (lab, vals) in enumerate([("修前", [1, 1, 0, 1, 1]), ("修后", [1, 1, 1, 1, 1])]):
    ry = y + 228 + k * 28
    f.text(cx + 30, ry + 15, lab, 10, "end", "bold")
    for j, v in enumerate(vals):
        f.rect(cx + 36 + j * 22, ry, 19, 19, "#B7E1C2" if v else "#FDE2E1", GREEN if v else RED, 1, 2)
    f.text(cx + 156, ry + 15, "pass@5 = 1" + ("，pass^5 = 0" if k == 0 else "，pass^5 = 1"), 10.5, "start", "bold", RED if k == 0 else GREEN)
f.text(cx, y + 306, "pass@5 几乎不动，pass^5 显著跃升", 10.5, "start", "bold", DARK)
f.text(cx, y + 336, "τ-bench 原设计 LLM 扮用户多轮对话", 10, "start", color=MUTED)
f.text(cx, y + 354, "课上一次给全信息：省钱、可复现", 10, "start", color=MUTED)
y = y0 + H4 + 20

# ================= ⑤ RAG =================
y0 = y
H5 = 320
y = f.section(y0, H5, "⑤ RAG 拆两段量：相关段排第 3 → MRR 只有 1/3；回答多一句资料里没有的承诺 → faithfulness 掉一半",
              "EV.5.3")
cx = 48
f.text(cx, y + 8, "问：工作满 3 年有几天年假？（14 篇客服规则，bge-small-zh；段落标题示意）", 11, "start", "bold")
chunks = [("第 1 段：差旅报销标准", False), ("第 2 段：试用期规定", False), ("第 3 段：满 1 年 5 天、满 3 年 10 天", True)]
for k, (s, rel) in enumerate(chunks):
    ry = y + 24 + k * 30
    f.text(cx + 10, ry + 15, f"#{k + 1}", 10.5, "middle", "bold", GREEN if rel else MUTED)
    f.rect(cx + 24, ry, 250, 22, "#DFF3E4" if rel else "#F6F7F9", GREEN if rel else GRAY, 1.4 if rel else 1, 4)
    f.text(cx + 32, ry + 15, s, 10, "start", "bold" if rel else "normal", GREEN if rel else MUTED)
mx = cx + 300
for k, (lab, v, c) in enumerate([("Hit@3", "1", GREEN), ("Precision@3", "1/3", ORANGE), ("MRR = 1/rank", "1/3", RED)]):
    f.text(mx, y + 38 + k * 26, lab, 10.5, "start", "bold")
    f.text(mx + 120, y + 38 + k * 26, v, 12, "start", "bold", c)
f.text(cx, y + 136, "有标注文档 id 就直接算，不用 LLM", 10, "start", color=MUTED)
f.text(cx, y + 162, "把 top-k 从 3 拉到 10：", 10.5, "start", "bold")
for k, (lab, v, c) in enumerate([("Hit@k", 1.0, GREEN), ("Precision@k", 0.1, RED)]):
    f.text(cx + 210, y + 162 + k * 22, lab, 10, "end")
    f.rect(cx + 216, y + 151 + k * 22, 120 * v, 14, c, "none", 0, 2)
    f.text(cx + 222 + 120 * v, y + 162 + k * 22, "仍 1" if k == 0 else "1/10", 10, "start", "bold", c)
f.text(cx, y + 214, "刷高 Hit@k、拉低 precision，还诱发大海捞针失误", 10, "start", "bold", RED)

vsep(f, 520, y, y + 250)
cx = 540
f.text(cx, y + 8, "生成段：faithfulness = 有出处的断言 / 全部断言（不需参考答案）", 11, "start", "bold")
for k, (claims, fa) in enumerate([([("满 3 年 10 天", True)], 1.0),
                                  ([("满 3 年 10 天", True), ("另享 30 天价格保护", False)], 0.5)]):
    ry = y + 28 + k * 46
    f.text(cx, ry + 15, "原回答" if k == 0 else "注入一句", 10.5, "start", "bold", INK if k == 0 else RED)
    xx = cx + 70
    for s, ok in claims:
        xx = chip(f, xx, ry, s + (" ✓" if ok else " ✗ 资料没有"), "#DFF3E4" if ok else "#FDE2E1", GREEN if ok else RED, 10, 22) + 8
    f.rect(cx + 420, ry + 4, 120 * fa, 14, GREEN if fa == 1 else RED, "none", 0, 2)
    f.text(cx + 426 + 120 * fa, ry + 16, f"{fa:.1f}", 11, "start", "bold", GREEN if fa == 1 else RED)
f.text(cx, y + 136, "先用扰动证明指标有效：注入后 faithfulness 应明显下降", 10.5, "start", "bold", DARK)
f.text(cx, y + 168, "三配置 × 12 题：检索全不相关时", 10.5, "start", "bold")
for k, (lab, v, c) in enumerate([("precision / recall", 0.1, RED), ("faithfulness", 0.85, GREEN)]):
    f.text(cx + 140, y + 190 + k * 22, lab, 10, "end")
    f.rect(cx + 146, y + 179 + k * 22, 160 * v, 14, c, "none", 0, 2)
f.text(cx + 320, y + 190, "断崖下跌", 10, "start", "bold", RED)
f.text(cx + 296, y + 212, "不一定低（示意）", 10, "start", "bold", GREEN)
f.text(cx, y + 240, "守规矩的生成器会说“不确定”→ 两段分开才分得清锅在谁", 10, "start", color=MUTED)
y = y0 + H5 + 20

# ================= ⑥ 真实工作流 =================
y0 = y
H6 = 470
y = f.section(y0, H6, "⑥ 真实工作流（M4 §6.6）：锚定真实参照、召回加权 F2、跨表勾稽、逐位比对 + 注入 bug 当负对照",
              "EV.6.1 · EV.6.2 · EV.6.3 · EV.6.4")
CW = 262
cols = [48 + i * (CW + 18) for i in range(4)]
heads = [("滑雪道高程 vs 测绘点", BLUE), ("安全审计：漏报罚 4 倍", RED), ("LBO 交付：审计式核对", GREEN), ("加速器 RTL：逐位一致", PURPLE)]
for i, (cx, (h, c)) in enumerate(zip(cols, heads)):
    f.pill(cx, y, h, c, 11.5)
    if i:
        vsep(f, cx - 9, y, y + 400)
# 6.1
cx = cols[0]
f.text(cx, y + 46, "2,002 个测绘点上的绝对差（m）", 10.5, "start", "bold")
lx = lambda v: cx + 10 + 230 * math.log10(v / 0.1) / math.log10(20 / 0.1)  # noqa: E731
f.line(lx(0.1), y + 80, lx(20), y + 80, GRAY)
for t in [0.1, 0.3, 1, 3, 10]:
    f.line(lx(t), y + 76, lx(t), y + 84, GRAY)
    f.text(lx(t), y + 97, f"{t:g}", 9, "middle", color=MUTED)
f.dot(lx(0.30), y + 80, 5, GREEN, GREEN)
f.text(lx(0.30), y + 68, "中位 0.30", 10, "middle", "bold", GREEN)
f.line(lx(1), y + 62, lx(1), y + 86, ORANGE, 1.4, dash=True)
f.text(lx(1) + 4, y + 112, "阈值 1 m", 9.5, "start", "bold", ORANGE)
f.dot(lx(14.1), y + 80, 5, "#fff", DARK, 1.6)
f.text(lx(14.1), y + 68, "最大 14.1", 10, "middle", "bold", DARK)
f.text(cx, y + 130, "最大值在陡坎：分辨率极限，不是 bug", 9.5, "start", color=MUTED)
f.text(cx, y + 158, "坑：格角当格心 → 偏半格 (5, 5) m", 10.5, "start", "bold", RED)
gx, gy = cx + 10, y + 170
f.grid(gx, gy, 80, 80, "gray", 2, 2)
f.dot(gx + 20, gy + 20, 4, GREEN, GREEN)
f.dot(gx, gy, 4, RED, RED)
f.arrow(gx + 2, gy + 2, gx + 17, gy + 17, RED, 1.1)
err = 0.55 * 5 + 0.30 * 5
f.text(gx + 96, gy + 22, "绿 = 格心（对）", 9.5, "start", "bold", GREEN)
f.text(gx + 96, gy + 40, "红 = 格角（错）", 9.5, "start", "bold", RED)
f.text(gx + 96, gy + 62, "坡度 (−0.55, −0.30)", 9.5, "start", color=MUTED)
f.text(gx + 96, gy + 80, f"误差 ≈ {err:.2f} m > 1 m", 10.5, "start", "bold", RED)
f.text(cx, y + 282, "比对前双线性插值对齐网格", 9.5, "start", color=MUTED)
f.text(cx, y + 306, "单位检查：3,000 m 导出成 ≈ 9,843 ft", 10, "start", "bold", ORANGE)
f.text(cx, y + 324, "量纲检查直接拦下", 9.5, "start", color=MUTED)
f.text(cx, y + 350, "“物理阶段没用共享网格”", 10, "start", "bold", DARK)
f.text(cx, y + 368, "高程比对看不出，只有一致性检查能抓", 9.5, "start", color=MUTED)
# 6.2
cx = cols[1]
tp = round(0.482 * 556)
fp = round(tp / 0.804 - tp)
f.text(cx, y + 46, "真值：198 个历史 CVE → 扩到 556", 10.5, "start", "bold")
f.rect(cx, y + 56, 240 * 198 / 556, 20, "#8A94A6", "none", 0, 2)
f.rect(cx + 240 * 198 / 556, y + 56, 240 * 358 / 556, 20, "#C3C9D3", "none", 0, 2)
f.text(cx + 120 * 198 / 556, y + 70, "198", 10, "middle", "bold", "#fff", halo=False)
f.text(cx + 240 * 198 / 556 + 120 * 358 / 556, y + 70, "+358 新增", 10, "middle", "bold", INK, halo=False)
f.text(cx, y + 92, "3 个模型 × 8 遍扫描 + 人工分诊", 9.5, "start", color=MUTED)
f.text(cx, y + 120, f"M4 找到（Pass@1 召回 48.2%）", 10.5, "start", "bold")
f.rect(cx, y + 130, 240, 20, "#F6F7F9", GRAY, 1, 2)
f.rect(cx, y + 130, 240 * tp / 556, 20, GREEN, "none", 0, 2)
f.text(cx + 4, y + 144, f"TP ≈ {tp}", 10, "start", "bold", "#fff", halo=False)
f.text(cx + 236, y + 144, f"FN ≈ {556 - tp}", 10, "end", "bold", RED)
f.rect(cx, y + 156, 240 * fp / 556, 14, ORANGE, "none", 0, 2)
f.text(cx + 240 * fp / 556 + 6, y + 168, f"FP ≈ {fp}（精确率 ≈ 80.4%，推导）", 9.5, "start", "bold", ORANGE)
f.text(cx, y + 198, "F_{β} = (1+β²)TP / [(1+β²)TP + β²FN + FP]", 10, "start", color=INK)
for k, (lab, w, c) in enumerate([("FN 权重 β² = 4", 4, RED), ("FP 权重 1", 1, ORANGE)]):
    f.rect(cx, y + 210 + k * 20, w * 30, 14, c, "none", 0, 2)
    f.text(cx + w * 30 + 6, y + 221 + k * 20, lab, 10, "start", "bold", c)
f2 = 5 * tp / (5 * tp + 4 * (556 - tp) + fp)
f.text(cx, y + 274, f"F2 = 52.4%（按上面推算 {f2 * 100:.1f}%）", 11, "start", "bold", BLUE)
f.text(cx, y + 292, "F2 > 召回 ⇔ 精确率 > 召回", 9.5, "start", color=MUTED)
f.text(cx, y + 320, "坑：真值不全算精确率", 10.5, "start", "bold", RED)
f.text(cx, y + 338, "真实发现被当误报 → 低估好模型", 9.5, "start", color=MUTED)
f.text(cx, y + 356, "所有扫描器的共同盲区永远进不了真值", 9.5, "start", color=MUTED)
# 6.3
cx = cols[2]
f.text(cx, y + 46, "分红台账直接求和", 10.5, "start", "bold")
for k, (lab, v) in enumerate([("A 股东", "1,200 万"), ("B 股东", "1,800 万"), ("小计", "3,000 万")]):
    ry = y + 56 + k * 22
    f.rect(cx, ry, 150, 20, "#FFFFFF" if k < 2 else "#FDEBD3", GRAY if k < 2 else ORANGE, 1, 2)
    f.text(cx + 6, ry + 14, lab, 10, "start", color=INK)
    f.text(cx + 144, ry + 14, v, 10, "end", "bold", INK if k < 2 else ORANGE)
f.text(cx + 160, y + 92, "SUM →", 10, "start", "bold")
f.text(cx + 160, y + 112, "6,000 万 ✗", 11, "start", "bold", RED)
f.text(cx, y + 136, "小计被重复加 → 虚增 2 倍", 10, "start", "bold", RED)
f.text(cx, y + 166, "三层核对", 10.5, "start", "bold")
checks = [("① 独立重算", "|重算值 − 单元格| ≤ ε", "粘贴值覆盖公式：0 不一致"),
          ("② 跨表勾稽", "A = L + E；Cash 逐期滚动", "表平了 ≠ 表对了"),
          ("③ 源头锚定", "数字追回数据室原件", "草稿版收入三表照样平")]
for k, (a, b, c) in enumerate(checks):
    ry = y + 178 + k * 50
    f.rect(cx, ry, 250, 42, "#F6F7F9", GREEN, 1, 5)
    f.text(cx + 8, ry + 16, a, 10.5, "start", "bold", GREEN)
    f.text(cx + 88, ry + 16, b, 9.5, "start", color=INK)
    f.text(cx + 8, ry + 34, c, 9.5, "start", color=RED if k else MUTED)
f.text(cx, y + 344, "M4：116 文件 / 7,877 页数据室 →", 10, "start", "bold")
f.text(cx, y + 362, "1,078 行、3,846 活公式（957 跨表），重算 0 错", 9.5, "start", "bold", GREEN)
# 6.4
cx = cols[3]
u = 2 ** -8
tol = 4 * u * 0.8
f.text(cx, y + 46, f"容差由误差分析定：4u·Σp_{{j}}|v_{{j}}|", 10.5, "start", "bold")
f.text(cx, y + 64, f"u = 2⁻⁸，Σ ≈ 0.8 → {tol:.4f}", 10, "start", color=MUTED)
nx = lambda v: cx + 10 + 230 * v / 0.12  # noqa: E731
f.rect(nx(0), y + 82, nx(tol) - nx(0), 22, "#DFF3E4", GREEN, 1)
f.line(nx(0), y + 104, nx(0.12), y + 104, GRAY)
for t in [0, 0.0125, 0.05, 0.1]:
    f.line(nx(t), y + 100, nx(t), y + 108, GRAY)
    f.text(nx(t), y + 120, f"{t:g}", 9, "middle", color=MUTED)
f.dot(nx(0.004), y + 93, 4, GREEN, GREEN)
f.dot(nx(0.1), y + 93, 4, RED, RED)
f.text(nx(0.1), y + 80, "缩放写成 1/d_{k}：≈0.1", 9.5, "middle", "bold", RED)
f.text(nx(0.004) + 6, y + 140, "bf16 舍入：落在容差内 ✓（示意 0.004）", 9.5, "start", "bold", GREEN)
f.text(cx, y + 170, "变异测试：注入 4 个 bug，检查器须全判失败", 10.5, "start", "bold")
for k, b in enumerate(["漏最后一块", "缩放错", "V 偏移读错", "TopK 负数忘取反"]):
    ry = y + 182 + k * 24
    chip(f, cx, ry, b, "#FDE2E1", RED, 10, 20)
    f.text(cx + 150, ry + 15, "→ 判失败 ✓", 10, "start", "bold", GREEN)
f.text(cx, y + 294, "误区：单个随机输入、容差拍 1e-2、不做负对照", 9.5, "start", color=RED)
f.text(cx, y + 322, "M4 MSA 加速器（ASAP7，FPGA 100 MHz）", 10, "start", "bold")
f.text(cx, y + 340, "4,920 万测试向量逐位一致", 10, "start", "bold", PURPLE)
f.text(cx, y + 358, "32K 单层 136 μs = 13,600 个时钟周期", 9.5, "start", color=MUTED)
y = y0 + H6 + 20

# ================= ⑦ 对比 + Agent 谱系 =================
y0 = y
H7 = 380
y = f.section(y0, H7, "⑦ 新做法替换旧做法：判官从一个变成陪审团、Elo 换成 BT、问答换成交付物；Agent 基准按环境分家",
              "EV.5.6 · EV.4.5 · EV.4.6 · EV.6.3")
rows = [("单判官", "异家族判官陪审团", "与人评相关更高、成本更低", True),
        ("在线 Elo", "BT 最大似然 + bootstrap", "顺序不敏感，名次带区间", True),
        ("原始胜率", "长度控制 LC 胜率", "与 Arena 排名相关更高", True),
        ("问答对错", "可审计交付物", "1,078 行模型独立重算 0 错", True),
        ("F1", "F2（召回加权）", "漏报比误报贵 4 倍", True)]
for k, (old, new, eff, ok) in enumerate(rows):
    ry = y + 4 + k * 38
    chip(f, 48, ry, old, "#F6F7F9", GRAY, 10.5, 24)
    f.arrow(160, ry + 12, 196, ry + 12, INK, 1.3)
    chip(f, 200, ry, new, "#DFF3E4", GREEN, 10.5, 24)
    f.verdict(400, ry + 17, ok, eff, 10.5)
vsep(f, 640, y, y + 290)
cx = 660
f.text(cx, y + 8, "按环境分家的 Agent 基准", 11.5, "start", "bold")
envs = [("SWE-bench", "仓库"), ("Terminal-Bench", "终端"), ("OSWorld 369", "桌面"), ("BrowseComp 1,266", "网页"), ("GAIA 466", "通用")]
xx = cx
for nm, env in envs:
    w = chip(f, xx, y + 22, nm, "#ECE6FA", PURPLE, 9.5, 20) - xx
    f.text(xx + w / 2, y + 56, env, 9.5, "middle", color=MUTED)
    xx += w + 6
f.text(cx, y + 88, "OSWorld 发布时", 10.5, "start", "bold")
for k, (lab, v, c) in enumerate([("人类", 72, GREEN), ("最好模型", 12, RED)]):
    f.text(cx + 150, y + 108 + k * 22, lab, 10, "end")
    f.rect(cx + 156, y + 97 + k * 22, v * 3, 15, c, "none", 0, 2)
    f.text(cx + 162 + v * 3, y + 109 + k * 22, f"≈{v}%", 10, "start", "bold", c)
f.text(cx, y + 164, "M4 low → max：OSWorld +10.6，约 1.9× token", 10, "start", "bold", BLUE)
f.text(cx, y + 186, "METR：按人类完成时长量 Agent 能做多长的活", 10.5, "start", "bold")
for j in range(6):
    hh = 2 * 2 ** j
    f.rect(cx + j * 82, y + 262 - hh, 60, hh, ORANGE, "none", 0, 2, op=0.35 + j * 0.12)
    f.text(cx + j * 82 + 30, y + 278, f"+{7 * j} 月", 9.5, "middle", color=MUTED)
    f.text(cx + j * 82 + 30, y + 258 - hh, f"{2 ** j}×", 9.5, "middle", "bold", ORANGE)
f.text(cx, y + 300, "任务时间跨度约每 7 个月翻倍（起点归一）", 10.5, "start", "bold", ORANGE)
y = y0 + H7 + 20

y = lineage_panel(f, y, "EV2", "⑧")
finish(f, y, "EV2", "账本：偷懒判官一致率 0.80、κ = 0；认真判官 0.92、κ = 0.75（人人 κ ≈ 0.7）· 12 次判决区间 ±25 点 · RAG 相关段排第 3：Hit@3 = 1、P@3 = MRR = 1/3；"
       "注入一句 faithfulness 1.0 → 0.5 · M4 审计真值 198 → 556，召回 48.2%、F2 52.4%、精确率 ≈ 80.4%（推导）· 滑雪道中位 0.30 m / 最大 14.1 m，半格偏移 4.25 m · "
       "容差 4u·Σ = 0.0125 · RTL 4,920 万向量 · OSWorld 人 72% / 模型 12% · 示意：G-Eval 概率、可靠性点、口头置信度、BT 名次、METR 柱高")

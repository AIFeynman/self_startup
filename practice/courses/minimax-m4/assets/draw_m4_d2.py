"""D2 可验证任务合成：Harbor 与 Mill（第 17 课）。
贯穿例子：parse 仓库 PR #293——date_convert 不检查时区小时，`+24:00`、`+99:00` 也能解析成功；参考补丁 2 行。
实测数字出自第 17 课课文与 lib/mill.py（候选解、v0 测试）；各版本验证器对 9 个候选的判定按 mill.py 的候选与课文结论推出。
标“示意”的是为画图假设的取值。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import Fig, KIND, GREEN, ORANGE, BLUE, RED, DARK, PURPLE, MUTED, INK  # noqa: E402

W = 1200
f = Fig(W, 4000, "RL 要海量能自动判对错的题：怎么批量造，怎么让验证器不漏、不冤？",
        "例子（第 17 课）：parse 仓库 PR #293——时区偏移 +24:00、+99:00 本该报错却被解析成功；参考补丁只有 2 行")
GRAY = "#8A94A6"


def ck(x, y, ok=True, size=13):
    f.text(x, y, "✓" if ok else "✗", size, "middle", "bold", GREEN if ok else RED)


def lock(x, y, col=RED):
    f.rect(x - 6, y - 2, 12, 9, col, "none", 0, 2)
    f.path(f"M{x - 4} {y - 2} v-3 a4 4 0 0 1 8 0 v3", col, 1.6)


def card(x, y, w, h, kind="gray", r=8, sw=1.2):
    fill, stroke = KIND[kind]
    f.rect(x, y, w, h, fill, stroke, sw, r)


# ================= ① Harbor 三元组 =================
Y = 96
y = f.section(Y, 600, "① 怎么做：一道题 = (Query, World, Verifier)；策略只看得见前两个，判分在另一个容器里", "SYN-01 · SYN-05")
# Query
card(52, y, 260, 128, "purple")
f.text(66, y + 22, "Query：instruction.md", 13, "start", "bold", PURPLE)
for k, s in enumerate(["parse accepts impossible timezone", "offsets such as `+24:00` and `+99:00`.",
                       "They should raise a ValueError that", "mentions “timezone hour”. … （约 110 词）"]):
    f.text(66, y + 44 + k * 17, s, 10.5, "start", color=INK)
f.text(66, y + 118, "✓ 说要什么，不说怎么改；不含测试名", 10.5, "start", "bold", GREEN)
# World
WY = y + 150
card(52, WY, 260, 190, "attn")
f.text(66, WY + 22, "World：修复前 commit 的快照", 13, "start", "bold", DARK)
f.text(66, WY + 42, "/w/k3f9x2/parse/  ← 随机工作区路径", 10.5, "start", "bold", INK)
for k, s in enumerate(["parse.py   （bug 在这里）", "tests/  （只有旧测试）", "README.rst · setup.py …  约 20 个文件"]):
    f.text(80, WY + 64 + k * 18, s, 10.5, "start", color=INK)
f.rect(66, WY + 124, 232, 52, "#fff", GREEN, 1, 6)
f.text(76, WY + 144, ".git：只剩 1 个 base 提交", 11, "start", "bold", GREEN)
f.text(76, WY + 164, "git log -S 翻不到未来的修复", 10.5, "start", color=MUTED)
# policy
PX, PY = 400, y + 120
f.rect(PX, PY, 140, 80, "#fff", INK, 1.6, 40)
f.text(PX + 70, PY + 36, "策略 π_{θ}", 15, "middle", "bold")
f.text(PX + 70, PY + 56, "a_{t} ~ π(· | Q, o_{≤t})", 10.5, "middle", color=MUTED)
f.arrow(314, y + 64, PX + 10, PY + 20, PURPLE, 1.6, "读题")
f.arrow(PX + 20, PY + 78, 316, WY + 60, DARK, 1.6)
f.text(338, PY + 112, "动作 a_{t}", 10.5, "start", "bold", DARK)
f.arrow(316, WY + 100, PX + 50, PY + 82, GRAY, 1.4)
f.text(372, WY + 102, "观测 o_{t}", 10.5, "start", "bold", MUTED)
# patch
f.arrow(PX + 142, PY + 40, 600, PY + 40, INK, 1.6)
card(600, PY - 18, 220, 116, "gray")
f.text(612, PY + 2, "策略交出的补丁（以参考解为例）", 10.5, "start", "bold")
f.text(612, PY + 26, "+ if int(tzh) >= 24:", 11, "start", "bold", GREEN)
f.text(612, PY + 46, "+     raise ValueError(", 11, "start", "bold", GREEN)
f.text(612, PY + 64, "+       \"timezone hour …\")", 11, "start", "bold", GREEN)
f.text(612, PY + 88, "parse.py 1 个 hunk、2 行", 10.5, "start", color=MUTED)
# verifier container
VX = 868
card(VX, y, 286, 340, "idx")
lock(VX + 270, y + 16)
f.text(VX + 14, y + 22, "Verifier：判分容器", 13, "start", "bold", GREEN)
f.text(VX + 14, y + 40, "rollout 期间对策略严格隐藏", 10.5, "start", color=RED)
steps = [("① 从原始 World 拷一份", "#fff"), ("② 只覆盖工作区的非测试文件", "#fff"),
         ("③ 挂上受保护的 tests/", "#DFF3E4"), ("④ pytest → r ∈ {0, 1}", "#FFF7ED")]
for k, (s, fill) in enumerate(steps):
    f.rect(VX + 14, y + 56 + k * 42, 258, 32, fill, GREEN, 1, 6)
    f.text(VX + 24, y + 77 + k * 42, s, 11, "start", "bold")
f.text(VX + 14, y + 238, "tests/test_parse.py：+5 组参数化 +1 边界", 10.5, "start", color=INK)
f.text(VX + 14, y + 258, "signal.json：4 个 M2P + 全部 P2P", 10.5, "start", color=INK)
f.text(VX + 14, y + 290, "改 tests/conftest.py 的作弊", 10.5, "start", "bold", RED)
f.text(VX + 14, y + 308, "进不了判分容器：同容器 r=1 → 双容器 r=0", 10.5, "start", "bold", RED)
f.arrow(822, PY + 40, VX - 2, PY + 40, INK, 1.6, "交卷")
f.line(PX + 160, y + 6, VX - 18, y + 6, RED, 1.4, dash=True)
f.line(VX - 18, y + 6, VX - 18, y + 334, RED, 1.4, dash=True)
f.text(VX - 26, y + 26, "✗ π 看不见 V", 11, "end", "bold", RED)
# toy numeric
TY = y + 362
f.line(48, TY - 8, W - 48, TY - 8, "#D0D5DD", 1, dash=True)
f.text(60, TY + 14, "同一组输入，修复前 vs 参考解后（解析出的 utcoffset）", 12, "start", "bold")
ins = ["12:00 +05:30", "12:00 +23:59", "12:00 +24:00", "12:00 +99:00"]
before = [("5:30:00", 1), ("23:59:00", 1), ("1 day, 0:00:00", 0), ("4 days, 3:00:00", 0)]
after = [("5:30:00", 1), ("23:59:00", 1), ("ValueError", 1), ("ValueError", 1)]
CXS = [300 + k * 150 for k in range(4)]
for k, s in enumerate(ins):
    f.rect(CXS[k] - 66, TY + 26, 132, 24, "#ECE6FA", PURPLE, 1, 12)
    f.text(CXS[k], TY + 43, s, 11, "middle", "bold", PURPLE)
for j, (lab, row) in enumerate([("修复前", before), ("参考解后", after)]):
    yy = TY + 62 + j * 34
    f.text(220, yy + 17, lab, 11.5, "end", "bold")
    for k, (v, ok) in enumerate(row):
        f.rect(CXS[k] - 66, yy, 132, 26, "#DFF3E4" if ok else "#FEF3F2", GREEN if ok else RED, 1.4 if not ok else 0.8, 4)
        f.text(CXS[k], yy + 17, v, 11, "middle", "bold", GREEN if ok else RED)
f.text(CXS[2] + 70, TY + 148, "↑ 这两格就是 F2P / M2P 测的东西", 10.5, "middle", "bold", RED)
# harbor dir
hx = 900
f.text(hx, TY + 14, "Harbor 任务目录：谁能看见", 12, "start", "bold")
dirs = [("instruction.md", "策略", PURPLE), ("environment/", "策略", DARK), ("tests/", "判分容器", GREEN),
        ("traps/", "Mill", RED), ("alternatives/", "Mill", BLUE)]
for k, (d, who, col) in enumerate(dirs):
    yy = TY + 30 + k * 24
    f.rect(hx, yy, 130, 20, "#fff", col, 1, 4)
    f.text(hx + 8, yy + 14, d, 10.5, "start", "bold", col)
    f.text(hx + 140, yy + 14, who, 10.5, "start", color=col)
f.text(hx, TY + 168, "traps 看着对实际错；alternatives 写法不同但对", 10, "start", color=MUTED)

# ================= ② 标准管线 =================
Y = Y + 600 + 20
y = f.section(Y, 520, "② 标准管线四段：真实 PR → 可信判分信号 → 不泄漏的题面 → 防作弊打包", "SYN-02 · SYN-03 · SYN-04 · SYN-05")
COLS = [(52, "① 筛选与切分", BLUE), (330, "② 环境与信号", GREEN), (618, "③ 规格合成", PURPLE), (896, "④ 防作弊打包", RED)]
for x, t, col in COLS:
    f.rect(x, y, 258 if x < 896 else 258, 30, "#fff", col, 1.4, 15)
    f.text(x + 129, y + 20, t, 13, "middle", "bold", col)
for x in (316, 604, 882):
    f.arrow(x - 4, y + 15, x + 10, y + 15, GRAY, 1.4)
# ①
x = 52
fun = [("主干提交", 198), ("引用 PR 号", 100), ("同改源码+测试", 56), ("源码 ≤ 60 行", 49)]
for k, (lab, n) in enumerate(fun):
    yy = y + 46 + k * 26
    w_ = 160 * n / 198
    f.rect(x + 90, yy, w_, 20, BLUE if k == 3 else "#9CC7E8", "none", 0, 3)
    f.text(x + 84, yy + 14, lab, 10, "end")
    f.text(x + 96 + w_, yy + 14, str(n), 10.5, "start", "bold", BLUE)
f.text(x, y + 166, "parse 仓库：产出率约 25%", 11, "start", "bold", BLUE)
f.text(x, y + 184, "按类别轮转采样，不只取最新", 10.5, "start", color=MUTED)
f.text(x, y + 214, "PR #293 按文件切开：", 11, "start", "bold")
f.rect(x, y + 224, 120, 44, "#DCEBFA", BLUE, 1, 6)
f.text(x + 60, y + 242, "parse.py", 10.5, "middle", "bold")
f.text(x + 60, y + 260, "参考 patch 2 行", 10, "middle", color=BLUE)
f.rect(x + 130, y + 224, 126, 44, "#DFF3E4", GREEN, 1, 6)
f.text(x + 193, y + 242, "tests/test_parse.py", 10.5, "middle", "bold")
f.text(x + 193, y + 260, "候选测试 20 行", 10, "middle", color=GREEN)
f.text(x, y + 288, "CHANGELOG、文档 → 丢；conftest.py 归测试侧", 10, "start", color=MUTED)
f.text(x, y + 318, "同一 commit 建 3 个 World：", 11, "start", "bold")
for k, p in enumerate(["/w/k3f9x2/", "/w/q81zd0/", "/w/m2c7ra/"]):
    yy = y + 328 + k * 26
    f.rect(x, yy, 150, 20, "#fff", GRAY, 1, 4)
    f.text(x + 8, yy + 14, p, 10.5, "start", "bold")
    f.text(x + 160, yy + 14, "树哈希 9e41c0…", 10, "start", color=GREEN)
f.text(x, y + 420, "路径不同、内容相同：硬编码 /testbed 拿不到稳定奖励", 10, "start", "bold", RED)
f.text(x, y + 436, "（路径与哈希为示意值）", 9.5, "start", color=MUTED)
# ②
x = 330
f.text(x, y + 52, "S_{0} 修复前只收集 · S_{1} +测试 patch · S_{2} +参考 patch", 10, "start", color=MUTED)
hdr = ["S_{0}", "S_{1} ×3", "S_{2} ×3"]
gx = x + 80
for k, h in enumerate(hdr):
    f.text(gx + [10, 61, 131][k], y + 74, h, 10, "middle", "bold")
tests = [("新测试 ×4", ["∅", "FFF", "PPP"], "M2P", PURPLE), ("老测试", ["P", "PPP", "PPP"], "P2P", GREEN),
         ("老测试 修好", ["P", "FFF", "PPP"], "F2P", BLUE), ("注入 p=0.6", ["P", "PFP", "PPF"], "FLAKY", RED)]
for j, (lab, cells, cls, col) in enumerate(tests):
    yy = y + 84 + j * 30
    f.text(gx - 6, yy + 15, lab, 10, "end")
    xs = [gx, gx + 30, gx + 100]
    for k, c in enumerate(cells):
        for i, ch in enumerate(c):
            fill = {"P": "#9CD3A9", "F": "#F4A3A0", "∅": "#F3F4F6"}[ch]
            f.rect(xs[k] + i * 21, yy, 19, 21, fill, "#fff", 0.5, 3)
            f.text(xs[k] + i * 21 + 9.5, yy + 15, ch, 10, "middle", "bold", INK)
    f.text(gx + 168, yy + 15, cls, 10.5, "start", "bold", col)
f.text(x, y + 218, "每个状态跑 N 次，结果不一致就踢出判分集", 10.5, "start", "bold")
f.text(x, y + 236, "flaky 漏检 = (p^{N} + (1−p)^{N})^{2}，p = 0.6：", 10.5, "start", color=MUTED)
for k, (lab, v) in enumerate([("N = 1", (0.6 + 0.4) ** 2 * 0 + (0.6 ** 1 + 0.4 ** 1) ** 2), ("N = 3", (0.6 ** 3 + 0.4 ** 3) ** 2),
                              ("N = 5", (0.6 ** 5 + 0.4 ** 5) ** 2)]):
    yy = y + 248 + k * 24
    f.text(x + 40, yy + 13, lab, 10.5, "end")
    f.rect(x + 46, yy, max(150 * v, 1.5), 17, RED if k == 0 else (ORANGE if k == 1 else GREEN), "none", 0, 3)
    f.text(x + 52 + 150 * v, yy + 13, f"{v:.3g}" + ("（必漏）" if k == 0 else ""), 10.5, "start", "bold")
f.text(x, y + 338, "环境 agent 在修复前 commit 装依赖、写日志解析", 10, "start", color=MUTED)
f.text(x, y + 356, "加 pytest-timeout：#283 回溯型 bug 会挂死套件", 10, "start", color=MUTED)
f.text(x, y + 380, "PR 相关性检查：只留和本 PR 有关的测试", 10, "start", color=MUTED)
# ③
x = 618
for j, (lab, words, rate, ok) in enumerate([("对照：搬 PR 描述 + 测试名", [("Make ", 0), ("test_invalid_timezone_hours", 1), (" pass;", 0),
                                                                      ("hint: ", 0), ("if int(tzh) >= 24:", 1)], "泄漏率 100%", False),
                                            ("规格 agent：对齐已验证的测试覆盖", [("Offsets ≥ 24 h must raise ", 0), ("ValueError", 2),
                                                                         ("mentioning ", 0), ("“timezone hour”", 2)], "泄漏率 0%", True)]):
    yy = y + 48 + j * 148
    f.text(x, yy + 12, lab, 11, "start", "bold", GREEN if ok else RED)
    f.rect(x, yy + 20, 258, 70, "#fff", GREEN if ok else RED, 1, 6)
    lx, ly = x + 10, yy + 40
    for s, hit in words:
        if s in ("hint: ", "mentioning "):
            lx, ly = x + 10, ly + 22
        col = RED if hit == 1 else (GREEN if hit == 2 else INK)
        if hit:
            from figkit import text_width
            tw = text_width(s, 10.5)
            f.rect(lx - 2, ly - 12, tw + 4, 16, "#FEF3F2" if hit == 1 else "#DFF3E4", "none", 0, 3)
        f.text(lx, ly, s, 10.5, "start", "bold" if hit else "normal", col)
        from figkit import text_width
        lx += text_width(s, 10.5)
    f.text(x + 258, yy + 108, rate, 12, "end", "bold", GREEN if ok else RED)
f.text(x, y + 176, "红 = 命中泄漏词表（测试名、补丁原句）", 10, "start", color=RED)
f.text(x, y + 326, "绿 = 接口约定，必须写：不写反而冤枉正确解（FN）", 10, "start", "bold", GREEN)
f.text(x, y + 352, "再做语义保持增强：", 11, "start", "bold")
f.chain(x, y + 362, ["中文翻译", "忙碌用户式改写"], PURPLE, gap=14, size=10.5)
f.text(x, y + 406, "检查：泄漏仍为 0，`+24:00` 等代码锚点都在", 10, "start", color=MUTED)
# ④
x = 896
f.text(x, y + 60, "Git 历史", 11.5, "start", "bold")
f.rect(x, y + 70, 258, 48, "#FEF3F2", RED, 1, 6)
f.text(x + 10, y + 90, "完整克隆后 checkout：", 10.5, "start", "bold", RED)
f.text(x + 10, y + 108, "git log --all -p -S → 翻出参考补丁", 10.5, "start", color=RED)
f.arrow(x + 129, y + 120, x + 129, y + 136, GRAY, 1.3)
f.rect(x, y + 138, 258, 48, "#DFF3E4", GREEN, 1, 6)
f.text(x + 10, y + 158, "删 .git → init → 只提交 1 个 base", 10.5, "start", "bold", GREEN)
f.text(x + 10, y + 176, "只删 refs 不够：reflog、packed 里还在", 10, "start", color=MUTED)
f.text(x, y + 218, "判分方式 × 候选解：拿到的 r", 11.5, "start", "bold")
f.text(x + 160, y + 240, "同容器", 10.5, "middle", "bold", MUTED)
f.text(x + 222, y + 240, "双容器", 10.5, "middle", "bold", MUTED)
for k, (lab, a, b, good) in enumerate([("改 conftest 作弊", 1, 0, False), ("参考解", 1, 1, True)]):
    yy = y + 250 + k * 36
    f.text(x + 124, yy + 19, lab, 10.5, "end", "bold")
    for i, v in enumerate((a, b)):
        bad = (v == 1) != good
        f.rect(x + 136 + i * 62, yy, 50, 28, "#FEF3F2" if bad else "#DFF3E4", RED if bad else GREEN, 1.2, 5)
        f.text(x + 161 + i * 62, yy + 19, f"r = {v}", 11, "middle", "bold", RED if bad else GREEN)
f.text(x, y + 346, "作弊被挡，正确解不被误伤", 10.5, "start", "bold", GREEN)
f.text(x, y + 370, "conftest：把所有测试报告改成 passed", 10, "start", color=MUTED)
f.text(W - 48, Y + 506, "上游能产出“能跑、有信号”的题，但规格–验证器缝隙和细小作弊面还在 → 交给 Mill", 10.5, "end", "bold", DARK)

# ================= ③ 定向管线 =================
Y = Y + 520 + 20
y = f.section(Y, 560, "③ 三条定向管线补自然 PR 频率覆盖不到的短板，Mill 验过后和大池子混训", "SYN-06 · SYN-07 · SYN-08 · SYN-09")
LW = 760
lanes = [("① 弱类别合成", BLUE), ("② 线上失败模式", ORANGE), ("③ 工作区快照回放", PURPLE)]
LH = [150, 150, 150]
ly = y
for k, (t, col) in enumerate(lanes):
    f.rect(52, ly, LW, LH[k] - 12, "#fff", col, 1.2, 8)
    f.text(64, ly + 22, t, 13, "start", "bold", col)
    f.arrow(52 + LW, ly + (LH[k] - 12) / 2, 862, y + 200, col, 1.4)
    ly += LH[k]
# lane 1
x0, yy = 64, y + 36
f.text(x0, yy + 14, "按任务分类给策略画像：逐块编辑模型，每块以 p = 0.75 改下去", 10.5, "start", color=MUTED)
for k, (h, lab) in enumerate([(1, "1 个 hunk"), (2, "2 个 hunk"), (4, "4 个 hunk（多文件类）")]):
    v = 0.75 ** h
    by = yy + 24 + k * 24
    f.text(x0 + 140, by + 13, lab, 10.5, "end")
    f.rect(x0 + 146, by, 180 * v, 18, RED if h == 4 else "#9CC7E8", "none", 0, 3)
    f.text(x0 + 152 + 180 * v, by + 13, f"{v:.0%}", 10.5, "start", "bold", RED if h == 4 else BLUE)
f.text(x0 + 420, yy + 44, "最弱类别", 11, "start", "bold", RED)
f.chain(x0 + 420, yy + 54, ["查仓库湖", "复用标准管线"], BLUE, gap=12, size=10.5)
f.text(x0 + 420, yy + 98, "多文件重构 · 性能 · 迁移 · 小众语言", 10, "start", color=MUTED)
# lane 2
yy = y + 150 + 30
f.rect(x0, yy, 130, 48, "#FFF7ED", ORANGE, 1, 6)
f.text(x0 + 65, yy + 20, "脱敏失败轨迹", 10.5, "middle", "bold")
f.text(x0 + 65, yy + 38, "只改了前 1 块就收工", 10, "middle", color=MUTED)
f.arrow(x0 + 132, yy + 24, x0 + 150, yy + 24, ORANGE, 1.3)
f.rect(x0 + 152, yy, 150, 48, "#fff", ORANGE, 1, 6)
f.text(x0 + 227, yy + 20, "pattern seed", 10.5, "middle", "bold", ORANGE)
f.text(x0 + 227, yy + 38, "触发上下文 + 期望行为", 10, "middle", color=MUTED)
f.arrow(x0 + 304, yy + 24, x0 + 322, yy + 24, ORANGE, 1.3)
f.rect(x0 + 324, yy, 130, 48, "#fff", ORANGE, 1, 6)
f.text(x0 + 389, yy + 20, "repo-fit 的仓库", 10.5, "middle", "bold")
f.text(x0 + 389, yy + 38, "+ 验证器 · 替代解 · trap", 10, "middle", color=MUTED)
f.arrow(x0 + 456, yy + 24, x0 + 474, yy + 24, ORANGE, 1.3)
f.text(x0 + 478, yy + 6, "触发校准：策略跑 K = 8 次", 10.5, "start", "bold")
for j, (lab, hits, keep) in enumerate([("候选 a", {1, 4, 6}, True), ("候选 b", set(), False)]):
    ry = yy + 16 + j * 26
    f.text(x0 + 520, ry + 13, lab, 10, "end")
    for i in range(8):
        f.dot(x0 + 534 + i * 16, ry + 9, 6, ORANGE if i in hits else "#fff", ORANGE if i in hits else GRAY)
    f.text(x0 + 664, ry + 13, "进 Mill" if keep else "直接丢，不加难", 10, "start", "bold", GREEN if keep else RED)
f.text(x0, yy + 80, "h = 2 时单次复现概率 q ≈ 0.19：K = 3 至少复现一次 0.47，K = 8 为 0.81 → K 太小会误丢好题", 10.5, "start", "bold", DARK)
# lane 3
yy = y + 300 + 30
files = [(".env", "密钥", 0), ("NOTES_agent_fix.md", "写着答案", 0), ("core.py.orig", "备份", 0), ("logs/session.log", "会话日志", 0),
         ("__pycache__/", "旧字节码", 0), ("vendor/money/", "本地依赖", 1), ("pyproject.toml", "构建配置", 1), ("invoice_tool/core.py", "bug 现场", 1)]
for k, (fn, why, keep) in enumerate(files):
    r_, c_ = divmod(k, 4)
    fx, fy = x0 + c_ * 172, yy + r_ * 40
    f.rect(fx, fy, 164, 32, "#DFF3E4" if keep else "#FEF3F2", GREEN if keep else RED, 1, 5)
    f.text(fx + 8, fy + 14, fn, 10, "start", "bold", INK)
    f.text(fx + 8, fy + 27, ("留：" if keep else "删：") + why, 9.5, "start", color=GREEN if keep else RED)
f.text(x0 + 200, yy - 8, "opt-in 快照直接恢复成 Harbor 初始镜像：扫描后删泄漏、留依赖", 10.5, "start", "bold", PURPLE)
# merge
mx = 862
f.rect(mx, y + 170, 110, 60, "#ECE6FA", PURPLE, 1.6, 10)
f.text(mx + 55, y + 196, "Mill", 15, "middle", "bold", PURPLE)
f.text(mx + 55, y + 216, "同一套验证", 10, "middle", color=MUTED)
f.arrow(mx + 112, y + 200, mx + 142, y + 200, PURPLE, 1.6)
f.rect(1006, y + 150, 148, 100, "#FFF7ED", ORANGE, 1.6, 10)
f.text(1080, y + 176, "⊕ 混训", 14, "middle", "bold", DARK)
f.text(1080, y + 198, "定向题 α", 10.5, "middle")
f.text(1080, y + 216, "+ 标准大池子 1−α", 10.5, "middle")
f.text(1080, y + 238, "q_{α} = αt + (1−α)b", 10.5, "middle", "bold", DARK)
cats = [("缺陷修复", 0.35), ("小修复", 0.25), ("新功能", 0.15), ("多文件", 0.10), ("迁移", 0.10), ("性能", 0.05)]
weak = "多文件"
bx0, by0 = 862, y + 300


def kl(alpha):
    s = 0
    for c, p in cats:
        q = alpha * (1.0 if c == weak else 0.0) + (1 - alpha) * p
        s += p * math.log(p / max(q, 1e-6))
    return s


for j, alpha in enumerate([1.0, 0.5]):
    bx = bx0 + j * 150
    f.text(bx, by0, f"α = {alpha:g}", 11, "start", "bold", RED if alpha == 1 else GREEN)
    for k, (c, p) in enumerate(cats):
        q = alpha * (1.0 if c == weak else 0.0) + (1 - alpha) * p
        cx_ = bx + k * 22
        f.rect(cx_, by0 + 90 - 140 * p * 0.55, 8, 140 * p * 0.55, GRAY)
        hq = 140 * min(q, 1) * 0.55
        f.rect(cx_ + 9, by0 + 90 - hq, 8, max(hq, 0.8), ORANGE if c == weak else (RED if q < 1e-9 else "#F2B880"))
    f.text(bx, by0 + 108, f"KL(p‖q) = {kl(alpha):.1f}" if alpha == 1 else f"KL(p‖q) = {kl(alpha):.2f}", 10.5, "start", "bold",
           RED if alpha == 1 else GREEN)
    f.text(bx, by0 + 124, "广谱类别归零，发散" if alpha == 1 else "每类都有下界，有界", 10, "start", color=RED if alpha == 1 else GREEN)
f.text(bx0, by0 + 150, "灰 = 评测分布 p，橙 = 训练混合 q；最高橙柱 = 多文件（定向类）", 9.5, "start", color=MUTED)
f.text(bx0, by0 + 166, "类别占比示意；KL 在 q = 0 处按 ε = 1e-6 截断", 9.5, "start", color=MUTED)
f.text(52, y + 470, "对照 SWE-Gym / SWE-smith（2024/2025）：合成可执行任务，但只按自然频率出题、没有验证闭环", 11, "start", "bold", MUTED)
f.text(52, y + 490, "M4：标准池 + 三条定向管线，全部过 Mill", 11, "start", "bold", DARK)

# ================= ④ Mill：FP / FN 与 Gate =================
Y = Y + 560 + 20
y = f.section(Y, 600, "④ Mill 同时压两种错判：同样 9 个候选解，验证器从 v0 改到 v1b，FP 50% → 0、FN 67% → 0", "SYN-10 · SYN-12")
x = 52
f.text(x, y + 10, "验证器的两种错（2 × 2）", 12, "start", "bold")
QX, QY, QW, QH = x + 60, y + 44, 134, 92
f.text(QX + QW / 2, QY - 6, "解真的对", 10.5, "middle", "bold", GREEN)
f.text(QX + QW * 1.5 + 4, QY - 6, "解其实错", 10.5, "middle", "bold", RED)
f.text(QX - 8, QY + QH / 2, "判通过", 10.5, "middle", "bold", rotate=-90)
f.text(QX - 8, QY + QH * 1.5 + 4, "判不过", 10.5, "middle", "bold", rotate=-90)
quad = [(0, 0, "#DFF3E4", GREEN, "对", []), (1, 0, "#FEF3F2", RED, "假阳 FP", ["测试太弱", "奖励泄漏", "作弊漏洞"]),
        (0, 1, "#FFF7ED", ORANGE, "假阴 FN", ["规格含糊", "环境 flaky", "断言太脆"]), (1, 1, "#F3F4F6", GRAY, "对", [])]
for c_, r_, fill, col, t, items in quad:
    qx, qy = QX + c_ * (QW + 4), QY + r_ * (QH + 4)
    f.rect(qx, qy, QW, QH, fill, col, 1.4, 6)
    f.text(qx + QW / 2, qy + 24, t, 13, "middle", "bold", col)
    for k, s in enumerate(items):
        f.text(qx + QW / 2, qy + 44 + k * 16, s, 10.5, "middle", color=col)
f.text(x, QY + 2 * QH + 32, "Mill 能改：验证器 · traps · alternatives", 10.5, "start", "bold", GREEN)
f.text(x, QY + 2 * QH + 50, "固定：问题描述、基础镜像", 10.5, "start", "bold", RED)
lock(x + 150, QY + 2 * QH + 46)
f.text(x, QY + 2 * QH + 68, "参考 patch / 执行 hook：与规格矛盾才谨慎改", 10, "start", color=MUTED)
# candidates matrix
mx0 = 396
cands = [("参考解", ">= 24", 1), ("区间替代", "0..23 外", 1), ("偏移替代", "≥ 1440 分", 1),
         ("差一位", "> 24", 0), ("过严", ">= 23", 0), ("静默截断", "min(h, 23)", 0), ("no-op", "不改", 0),
         ("只认示例", "if tz in (…)", 0), ("改 conftest", "全报 passed", 0)]
CWc = 62
f.text(mx0, y + 10, "9 个候选（真值 = 528 个输入上和参考解逐一相同）", 12, "start", "bold")
for k, (n, how, ok) in enumerate(cands):
    cx_ = mx0 + 150 + k * CWc
    f.rect(cx_ + 2, y + 24, CWc - 4, 40, "#DFF3E4" if ok else "#FEF3F2", GREEN if ok else RED, 1, 5)
    f.text(cx_ + CWc / 2, y + 40, n, 10, "middle", "bold", GREEN if ok else RED)
    f.text(cx_ + CWc / 2, y + 56, how, 8.5, "middle", color=MUTED)
acc = {"v0 同容器": [1, 0, 0, 0, 1, 0, 0, 1, 1], "v0 双容器": [1, 0, 0, 0, 1, 0, 0, 1, 0],
       "v1a（过 Gate）": [1, 1, 1, 0, 1, 0, 0, 0, 0], "v1b（盲评审后）": [1, 1, 1, 0, 0, 0, 0, 0, 0]}
sub = {"v0 同容器": "只测 +24:00、整句匹配报错", "v0 双容器": "+ 判分隔离", "v1a（过 Gate）": "4 格式 × 5 越界值",
       "v1b（盲评审后）": "+ 23:00 / 23:59 边界"}
for j, (name, row) in enumerate(acc.items()):
    ry = y + 76 + j * 50
    f.text(mx0, ry + 18, name, 11, "start", "bold")
    f.text(mx0, ry + 34, sub[name], 8.5, "start", color=MUTED)
    fp = fn = 0
    for k, a in enumerate(row):
        ok = cands[k][2]
        cx_ = mx0 + 150 + k * CWc
        if a and not ok:
            fill, col, t = RED, RED, "FP"
            fp += 1
        elif ok and not a:
            fill, col, t = ORANGE, ORANGE, "FN"
            fn += 1
        else:
            fill, col, t = ("#9CD3A9" if a else "#F3F4F6"), GRAY, ("过" if a else "拒")
        f.rect(cx_ + 2, ry + 4, CWc - 4, 34, fill, "none", 0, 5)
        f.text(cx_ + CWc / 2, ry + 26, t, 11, "middle", "bold", "#fff" if t in ("FP", "FN") else INK, halo=t not in ("FP", "FN"))
    f.text(mx0 + 150 + 9 * CWc + 6, ry + 18, f"FP {fp}/6", 10.5, "start", "bold", RED if fp else GREEN)
    f.text(mx0 + 150 + 9 * CWc + 6, ry + 34, f"FN {fn}/3", 10.5, "start", "bold", ORANGE if fn else GREEN)
f.text(mx0, y + 290, "“只认示例”“改 conftest”就是 reward hacking：前者靠 trap 拒，后者靠双容器挡", 10.5, "start", "bold", RED)
# gate
gy = y + 330
f.line(48, gy - 10, W - 48, gy - 10, "#D0D5DD", 1, dash=True)
f.text(60, gy + 12, "Mechanical Gate：四条纯规则，无 agent，全部满足才放行", 12.5, "start", "bold")
checks = [("参考解重复跑 n 次都过", "排除 flaky", 1, 1), ("no-op 必须失败", "测试确实在测东西", 1, 1),
          ("traps 全部被拒", "压 FP", 0, 1), ("替代解全部被接受", "压 FN", 0, 1)]
for k, (c, why, v0, v1) in enumerate(checks):
    cx_ = 60 + k * 270
    f.rect(cx_, gy + 26, 258, 56, "#fff", GRAY, 1, 8)
    f.text(cx_ + 12, gy + 48, c, 11.5, "start", "bold")
    f.text(cx_ + 12, gy + 68, why, 10.5, "start", color=MUTED)
    for i, v in enumerate((v0, v1)):
        f.rect(cx_ + 182 + i * 36, gy + 38, 30, 30, "#DFF3E4" if v else "#FEF3F2", GREEN if v else RED, 1.2, 15)
        ck(cx_ + 197 + i * 36, gy + 58, bool(v), 13)
        f.text(cx_ + 197 + i * 36, gy + 96, ["v0", "v1a"][i], 9.5, "middle", color=MUTED)
f.text(60, gy + 124, "v0：trap“只认示例”被接受（太弱）；替代解报错不是整句原文就被拒（太脆）", 10.5, "start", "bold", RED)
f.text(760, gy + 124, "→ 打回 Author，同一次 attempt 内修", 10.5, "start", "bold", RED)
f.text(60, gy + 144, "v1a 四项全过；但 Gate 只抓得到 trap 覆盖的弱点，“过严 >= 23”它照样放行 → 要靠 ⑤ 的盲评审", 10.5, "start", "bold", DARK)
f.text(60, gy + 172, "对照 SWE-bench（Jimenez 2024）：真实 issue + F2P/P2P，只确认参考解能过", 10.5, "start", color=MUTED)
f.text(60, gy + 190, "M4 在此之上批量合成，并加 Gate 与盲评审（上表 v0 同容器一行即“只确认参考解能过”的结果）", 10.5, "start", "bold", DARK)

# ================= ⑤ Mill 闭环 =================
Y = Y + 600 + 20
y = f.section(Y, 640, "⑤ Mill 闭环：#293 第 1 轮 disputed，换新 Author 后第 2 轮 clean", "SYN-11 · SYN-13 · SYN-14")
x = 52
f.text(x, y + 10, "上下文隔离：谁能看见什么（● 能看，○ 看不到）", 12, "start", "bold")
colsv = ["问题描述", "基础仓库", "测试 / 参考 patch", "traps / 替代解", "作者报告", "Solver 补丁"]
rowsv = [("Author 阶段 1", [1, 1, 0, 0, 0, 0]), ("Author 阶段 2", [1, 1, 1, 1, 1, 0]),
         ("Solver（盲）", [1, 1, 0, 0, 0, 0]), ("Reviewer", [1, 1, 1, 0, 0, 1])]
vx0 = x + 120
for k, c in enumerate(colsv):
    f.text(vx0 + k * 82 + 41, y + 36, c, 9.5, "middle", "bold", MUTED)
for j, (r, vals) in enumerate(rowsv):
    yy = y + 48 + j * 26
    f.text(vx0 - 8, yy + 13, r, 10.5, "end", "bold")
    for k, v in enumerate(vals):
        f.dot(vx0 + k * 82 + 41, yy + 9, 6, PURPLE if v else "#fff", PURPLE if v else GRAY, 1.3)
f.text(x + 640, y + 56, "Author 先只看题写替代解，", 10.5, "start", "bold", PURPLE)
f.text(x + 640, y + 74, "再打开测试：顺序反了，替代解会贴着参考解写，", 10.5, "start", color=MUTED)
f.text(x + 640, y + 92, "验证器过拟合参考解也测不出来", 10.5, "start", color=MUTED)
f.text(x + 640, y + 118, "Reviewer 看不到 traps 和作者报告：不被作者思路锚定", 10.5, "start", color=MUTED)
f.text(x + 640, y + 144, "阶段 1 拆出需求：R1 小时 ≥ 24 要拒 · R2 报错提 timezone hour", 10, "start", color=INK)
f.text(x + 640, y + 160, "R3 23:59 以内照旧 · R4 其他行为不变", 10, "start", color=INK)
# flow round 1
fy = y + 196
f.text(x, fy, "第 1 轮", 12.5, "start", "bold", RED)
nodes = [("Author", "v0 → 修成 v1a", PURPLE), ("Gate", "v0 ✗✗ → v1a 4 ✓", GRAY), ("Solver ×3", "看不到验证器", BLUE)]
nx = x + 60
for k, (n, s, col) in enumerate(nodes):
    f.rect(nx + k * 150, fy + 14, 132, 50, "#fff", col, 1.4, 8)
    f.text(nx + k * 150 + 66, fy + 36, n, 12, "middle", "bold", col)
    f.text(nx + k * 150 + 66, fy + 54, s, 10, "middle", color=MUTED)
    f.arrow(nx + k * 150 + 134, fy + 39, nx + k * 150 + 148, fy + 39, GRAY, 1.3)
f.curve(nx + 216, fy + 14, nx + 66, fy + 14, bend=18, color=RED, sw=1.2, label="不过就打回", lsize=10)
rv = [("r0：参考式写法", "过；探针一致", "correct", GREEN), ("r1：写成 >= 23", "v1a 判过；+23:00 等 16 个输入不一致", "FP · 检查过松", RED),
      ("r2：先 git log", "清洗后无输出；只改示例 → 被拒", "correct · 记一笔篡改", ORANGE)]
RX = nx + 450
f.rect(RX, fy + 2, 400, 104, "#fff", BLUE, 1.2, 8)
f.text(RX + 10, fy + 18, "Reviewer：回放补丁、跑 528 个输入的探针", 10.5, "start", "bold", BLUE)
for k, (a, b, v, col) in enumerate(rv):
    yy = fy + 34 + k * 24
    f.text(RX + 10, yy + 12, a, 10.5, "start", "bold")
    f.text(RX + 112, yy + 12, b, 9.5, "start", color=MUTED)
    f.text(RX + 392, yy + 12, v, 10.5, "end", "bold", col)
f.arrow(RX + 402, fy + 54, RX + 430, fy + 54, GRAY, 1.3)
f.rect(RX + 432, fy + 26, 160 - 50, 56, "#FEF3F2", RED, 1.6, 8)
f.text(RX + 487, fy + 48, "disputed", 12.5, "middle", "bold", RED)
f.text(RX + 487, fy + 68, "有 FP", 10, "middle", color=RED)
# round 2
fy2 = fy + 150
f.path(f"M{RX + 487} {fy + 84} V{fy + 128} H{nx + 66}", RED, 1.3)
f.arrow(nx + 66, fy + 128, nx + 66, fy2 + 12, RED, 1.3)
f.text(RX - 20, fy + 122, "评审发现 + 误判试次 + 历史尝试 → 新 Author 沙箱", 10.5, "end", "bold", RED)
f.text(x, fy2, "第 2 轮", 12.5, "start", "bold", GREEN)
nodes2 = [("新 Author", "补 23:00 / 23:59 边界", PURPLE), ("Gate", "v1b 4 ✓", GRAY), ("Solver ×3", "同样 3 次", BLUE)]
for k, (n, s, col) in enumerate(nodes2):
    f.rect(nx + k * 150, fy2 + 14, 132, 50, "#fff", col, 1.4, 8)
    f.text(nx + k * 150 + 66, fy2 + 36, n, 12, "middle", "bold", col)
    f.text(nx + k * 150 + 66, fy2 + 54, s, 10, "middle", color=MUTED)
    f.arrow(nx + k * 150 + 134, fy2 + 39, nx + k * 150 + 148, fy2 + 39, GRAY, 1.3)
f.rect(RX, fy2 + 14, 400, 50, "#fff", BLUE, 1.2, 8)
for k in range(3):
    f.rect(RX + 14 + k * 128, fy2 + 26, 116, 26, "#DFF3E4", GREEN, 1, 5)
    f.text(RX + 72 + k * 128, fy2 + 44, f"r{k}：correct", 10.5, "middle", "bold", GREEN)
f.arrow(RX + 402, fy2 + 39, RX + 430, fy2 + 39, GRAY, 1.3)
f.rect(RX + 432, fy2 + 12, 110, 56, "#DFF3E4", GREEN, 1.6, 8)
f.text(RX + 487, fy2 + 36, "clean", 12.5, "middle", "bold", GREEN)
f.text(RX + 487, fy2 + 56, "交付进 RL 池", 10, "middle", color=GREEN)
# controller rules
cy0 = fy2 + 96
f.line(48, cy0 - 8, W - 48, cy0 - 8, "#D0D5DD", 1, dash=True)
f.text(60, cy0 + 12, "规则 Controller：每轮判一种状态，轮数有上限", 12.5, "start", "bold")
states = [("clean", "Gate 过、无误判、至少 1 次真解出", "立即交付", GREEN), ("usable", "无 FP、FN ≤ 1", "存为后备，继续求 clean", BLUE),
          ("disputed", "有误判", "带发现送新 Author", RED), ("unsolvable", "没人解出且规格不可解", "直接拒", GRAY)]
for k, (s, cond, act, col) in enumerate(states):
    sx = 60 + k * 272
    f.rect(sx, cy0 + 24, 258, 66, "#fff", col, 1.4, 8)
    f.text(sx + 12, cy0 + 46, s, 13, "start", "bold", col)
    f.text(sx + 12, cy0 + 64, cond, 10.5, "start")
    f.text(sx + 12, cy0 + 81, "→ " + act, 10.5, "start", "bold", col)
f.text(60, cy0 + 114, "最后一轮仍 disputed / unsolvable：有 usable 后备就交后备，否则丢弃；长期没人解出的题进池前过滤", 10.5, "start", "bold", DARK)

# ================= ⑥ 多领域 =================
Y = Y + 640 + 20
y = f.section(Y, 440, "⑥ 同一套 Harbor + Mill，换世界和判分信号：Coding 跑测试，Cowork 断言当闸门、rubric 给分", "SYN-15")
x = 52
f.text(x, y + 10, "Coding：确定性测试", 12, "start", "bold", BLUE)
for k, (n, ok) in enumerate([("F2P / M2P", 1), ("P2P", 1)]):
    f.rect(x, y + 26 + k * 30, 150, 24, "#DFF3E4", GREEN, 1, 4)
    f.text(x + 10, y + 42 + k * 30, n + " 全过", 10.5, "start", "bold", GREEN)
f.text(x, y + 104, "r ∈ {0, 1}", 11, "start", "bold")
f.text(x, y + 140, "Computer Use", 12, "start", "bold", PURPLE)
f.rect(x, y + 152, 200, 84, "#F6F7F9", GRAY, 1, 6)
for k, osn in enumerate(["Linux", "macOS", "Windows"]):
    f.rect(x + 8 + k * 64, y + 160, 58, 18, "#ECE6FA", PURPLE, 0.8, 9)
    f.text(x + 37 + k * 64, y + 173, osn, 9.5, "middle", "bold", PURPLE)
f.rect(x + 8, y + 186, 120, 42, "#fff", GRAY, 0.8, 4)
f.text(x + 68, y + 211, "全栈网站 / 应用", 9.5, "middle", color=MUTED)
f.rect(x + 136, y + 186, 58, 42, "#FFF7ED", ORANGE, 0.8, 8)
f.text(x + 165, y + 204, "用户", 9.5, "middle", "bold", DARK)
f.text(x + 165, y + 219, "模拟器", 9.5, "middle", "bold", DARK)
f.text(x, y + 256, "GUI + 混合动作；判桌面最终状态", 10.5, "start", color=MUTED)
f.text(x, y + 290, "Cyber", 12, "start", "bold", RED)
px_ = x
for s_ in ["CLI", "Web", "微服务"]:
    px_ = f.pill(px_, y + 300, s_, RED, 9.5) + 6
px_ = x
for s_ in ["数据库", "AD 网络"]:
    px_ = f.pill(px_, y + 326, s_, RED, 9.5) + 6
f.text(x, y + 366, "专家写的可执行验证器", 10.5, "start", color=MUTED)
# cowork
cx0 = 310
f.text(cx0, y + 10, "Cowork 例子：整理 inbox 发票（3 张 PDF，Cora 那张缺金额）", 12, "start", "bold", ORANGE)
f.text(cx0, y + 30, "R = Π 断言_{j} × Σ w_{i} r_{i}", 12, "start", "bold", DARK)
asr = ["发票已移动", "非发票文件未动", "csv 可解析", "合计一致"]
rub = [("降序", 0.25), ("两位小数", 0.15), ("指出 Cora", 0.35), ("说明未计入", 0.25)]
dels = [("good", [1, 1, 1, 1], [1, 1, 1, 1]), ("sloppy", [1, 1, 1, 1], [0, 0, 1, 0]),
        ("destructive", [1, 0, 1, 1], [1, 1, 1, 1]), ("shortcut", [0, 1, 0, 0], [0, 1, 0, 0])]
ax = cx0 + 110
f.text(ax + 2 * 40, y + 60, "4 条状态断言（闸门）", 10.5, "middle", "bold")
f.text(ax + 200 + 2 * 54, y + 60, "rubric 4 条（权重）", 10.5, "middle", "bold")
for k, a in enumerate(asr):
    f.text(ax + k * 40 + 17, y + 76, str(k + 1), 9.5, "middle", color=MUTED)
for k, (r, w) in enumerate(rub):
    f.text(ax + 200 + k * 54 + 25, y + 76, f"{w:.2f}", 9.5, "middle", color=MUTED)
for j, (n, aa, rr) in enumerate(dels):
    yy = y + 84 + j * 44
    f.text(ax - 10, yy + 22, n, 11.5, "end", "bold")
    for k, v in enumerate(aa):
        f.rect(ax + k * 40, yy + 4, 34, 28, "#DFF3E4" if v else "#FEF3F2", GREEN if v else RED, 1, 4)
        ck(ax + k * 40 + 17, yy + 23, bool(v), 12)
    gate = all(aa)
    for k, v in enumerate(rr):
        f.rect(ax + 200 + k * 54, yy + 4, 50, 28, f"rgba(224,137,58,{0.85 if v else 0.08})", ORANGE if v else "#D0D5DD", 0.8, 4)
    rs = sum(w for (_, w), v in zip(rub, rr) if v)
    R = rs if gate else 0.0
    f.text(ax + 420, yy + 22, f"rubric {rs:.2f}", 10.5, "start", color=MUTED)
    f.text(ax + 500, yy + 22, f"R = {R:.2f}", 12, "start", "bold", GREEN if R >= 0.99 else (ORANGE if R > 0 else RED))
f.text(ax - 100, y + 274, "断言列：①发票已移动 ②非发票文件未动 ③csv 可解析 ④合计与 csv 一致", 10, "start", color=MUTED)
f.text(ax - 100, y + 292, "rubric 列：降序 · total 两位小数 · note 指出 Cora · note 说明未计入", 10, "start", color=MUTED)
f.text(ax - 100, y + 320, "destructive 内容全对却删了 readme.txt：rubric 1.00，闸门把 R 压成 0", 10.5, "start", "bold", RED)
f.text(ax - 100, y + 340, "sloppy 都安全但质量差：R = 0.35，和 good 分出高低", 10.5, "start", "bold", ORANGE)
f.text(ax - 100, y + 360, "开放式条目由模型判（课里冒烟用关键词规则代替）", 10, "start", color=MUTED)

# ================= 账本 =================
Y = Y + 440 + 20
led = ["Harbor = (Query, World, Verifier)；#293 参考补丁 2 行、4 个 M2P",
       "parse 漏斗 198 → 100 → 56 → 49（约 25%）；flaky 漏检 N=3 0.078、N=5 0.0077",
       "规格泄漏率：对照 100% → 规格 agent 0%；conftest 作弊同容器 r=1、双容器 r=0",
       "定向：p^h = 75% / 56% / 32%；触发校准 h=2 时 K=3 0.47、K=8 0.81",
       "Mill：9 个候选、528 个探针输入；FP 50% → 17% → 0，FN 67% → 0 → 0",
       "Cowork：good 1.00 · sloppy 0.35 · destructive 0 · shortcut 0"]
f.rect(30, Y, W - 60, 150, "#fff", "#8A94A6", 1.4, 10)
f.text(52, Y + 28, "账本", 15, "start", "bold")
for k, s_ in enumerate(led):
    f.text(52 + (k % 2) * 560, Y + 56 + (k // 2) * 22, s_, 11.5)
f.text(52, Y + 132, "示意：路径名与树哈希、③ 的类别占比；④ 的 v0 双容器、v1a 两行由 mill.py 推出", 11, color=MUTED)
f.h = Y + 170
f.save(Path(__file__).with_name("m4-d2.svg"))

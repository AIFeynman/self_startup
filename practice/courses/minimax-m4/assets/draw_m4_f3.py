"""F3 Forge：训推逐位对齐与容错（第 23、26 课配图）。
数字：Forge V2 博客与原文 §6.4.3（87.50% / 97.25% / 95.64%、>835 tok/s、4,550 tok/s、长尾 −60%、1.2×–1.3×、≈7 s、<1 min）；
fp32 归约例子用 numpy 现算；恢复时间线各阶段、rollout 墙钟占比 84.9%、ETTR 为第 23 / 26 课的假设或反推值，图上标出。"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig, text_width  # noqa: E402

INK = "#1F2937"
W, H = 1200, 2780
f = Fig(W, H, "训推逐位对齐与容错：log prob 为什么要逐位相同，出故障怎么 1 分钟内恢复",
        "贯穿例子：同一个采样 token 的 log prob，训练侧算一次、rollout 侧算一次；一个 16 卡推理实例中途崩溃")

X4 = [np.float32(v) for v in (1e8, 1, -1e8, 1)]
LEAF = ["1e8", "1", "−1e8", "1"]


def fmt(v):
    v = float(v)
    return "1e8" if v == 1e8 else ("−1e8" if v == -1e8 else f"{v:g}")


def cell(x, y, s_, kind="gray", w=40, h=22, hot=False, col=INK):
    fill, st = KIND[kind]
    f.rect(x - w / 2, y, w, h, fill, RED if hot else st, 1.6 if hot else 0.9, 3)
    f.text(x, y + h / 2 + 4, s_, 10, "middle", "bold", col, halo=False)


def tree(x, y, order, label, kind_res="attn", hot=False):
    """4 个叶子 + 两级加法树。order: 'seq' (((a+b)+c)+d)，或 [(i,j),(k,l)] 两两配对。"""
    lx = [x + i * 46 for i in range(4)]
    for i in range(4):
        cell(lx[i], y, LEAF[i], "gray", 42)
    if order == "seq":
        v1 = X4[0] + X4[1]
        v2 = v1 + X4[2]
        v3 = v2 + X4[3]
        p1 = (lx[0] + lx[1]) / 2
        cell(p1, y + 40, fmt(v1), "norm", 42, hot=True)
        f.line(lx[0], y + 22, p1, y + 40, "#9AA3B2")
        f.line(lx[1], y + 22, p1, y + 40, "#9AA3B2")
        p2 = (p1 + lx[2]) / 2 + 10
        cell(p2, y + 80, fmt(v2), "norm", 42)
        f.line(p1, y + 62, p2, y + 80, "#9AA3B2")
        f.line(lx[2], y + 22, p2, y + 80, "#9AA3B2")
        p3 = (p2 + lx[3]) / 2 + 10
        cell(p3, y + 120, fmt(v3), kind_res, 44)
        f.line(p2, y + 102, p3, y + 120, "#9AA3B2")
        f.line(lx[3], y + 22, p3, y + 120, "#9AA3B2")
        res, rx = v3, p3
    else:
        (i, j), (k, l) = order
        va, vb = X4[i] + X4[j], X4[k] + X4[l]
        pa, pb = (lx[i] + lx[j]) / 2, (lx[k] + lx[l]) / 2
        if (i, j) == (0, 2):
            pa, pb = lx[0] + 46, lx[1] + 46 + 20
        cell(pa, y + 60, fmt(va), "norm", 44, hot=(i, j) == (0, 1))
        cell(pb, y + 60, fmt(vb), "norm", 44, hot=(k, l) == (2, 3))
        for a_, p in ((i, pa), (j, pa), (k, pb), (l, pb)):
            f.line(lx[a_], y + 22, p, y + 60, "#9AA3B2")
        res = va + vb
        rx = (pa + pb) / 2
        cell(rx, y + 120, fmt(res), kind_res, 44)
        f.line(pa, y + 82, rx, y + 120, "#9AA3B2")
        f.line(pb, y + 82, rx, y + 120, "#9AA3B2")
    f.text(x + 69, y - 10, label, 11, "middle", "bold")
    return res, rx


# ================= ① 逐位对齐怎么做 =================
Y1 = 96
y = f.section(Y1, 730, "① 怎么做：浮点加法顺序一变结果就变；让每行的加法树只由这一行决定，训推两侧走同一棵树", "FV2-01")
f.text(60, y + 8, "玩具例子：fp32 把 4 个数加起来（10^{8} 附近相邻可表示数间距是 8，所以 10^{8} + 1 舍入回 10^{8}）", 11.5, "start", "bold")
f.text(60, y + 40, "默认：归约顺序随 batch 大小、chunk 切分、并行切分而变", 12, "start", "bold", RED)
cases = [("训练：整序列一次前向", "seq"), ("rollout：batch 1 的 decode kernel", [(0, 1), (2, 3)]),
         ("rollout：batch 32，split-k 换了配对", [(0, 2), (1, 3)])]
res = []
for k, (lab, order) in enumerate(cases):
    r_, rx = tree(110 + k * 270, y + 74, order, lab, "attn" if k else "idx", hot=k > 0)
    res.append(r_)
    f.text(rx, y + 74 + 160, f"= {fmt(r_)}", 13, "middle", "bold", GREEN if k == 0 else RED)
f.text(920, y + 90, "同一个输入、三个结果：", 12, "start", "bold")
f.text(920, y + 112, "1、0、2", 20, "start", "bold", RED)
f.text(920, y + 140, "logprob 的最后几位跟着变", 11.5, "start", color=RED)
f.text(920, y + 166, "r_{t} = π_{train} / π_{rollout}", 12, "start", "bold")
f.text(920, y + 188, "本该恒为 1，却成了 1 ± ε", 11.5, "start", "bold", RED)
f.text(920, y + 214, "红框 = 舍入吃掉了 +1 的那一步", 10.5, color=MUTED)
f.text(920, y + 234, "精确和是 2：哪个对不重要，两侧一致才重要", 10.5, "start", "bold", DARK)

ry = y + 290
f.line(48, ry - 14, 1152, ry - 14, "#D5D9E0", 1, dash=True)
f.text(60, ry + 6, "M4：batch invariance + 逐模块对齐（Thinking Machines 2025 的做法，M4 用于日常生产）", 12, "start", "bold", GREEN)
r0, rx0 = tree(110, ry + 40, "seq", "训练、batch 1、batch 32 都走这棵", "idx")
f.text(rx0, ry + 40 + 160, "= 1，三处一样", 13, "middle", "bold", GREEN)
f.text(400, ry + 54, "每个输出元素的加法树只取决于这一行自己的数，和 batch 里有几行无关", 11.5, "start", "bold")
chain_y = ry + 74
f.chain(400, chain_y, ["split-k = 1 的 GEMM", "TP all-reduce 用固定归约树", "RMSNorm / softmax 固定两级归约"], GREEN, size=10.5)
f.text(400, ry + 128, "逐模块对齐：两侧共用同一量化器与量化字节布局，router / indexer 打分与 top-k 逻辑一致", 11.5, "start", "bold")
# 近似平票例子
ty = ry + 150
f.text(400, ty + 16, "为什么连 top-k 都要一致（示意）：两个专家分数几乎相等", 11, "start", color=MUTED)
for k, (nm, vals, pick, col) in enumerate([("训练侧", ["0.40120", "0.40118"], 0, GREEN), ("rollout 侧", ["0.40117", "0.40118"], 1, RED)]):
    yy = ty + 30 + k * 32
    f.text(470, yy + 16, nm, 11, "end", "bold", col)
    for j, v in enumerate(vals):
        cell(510 + j * 80, yy, v, "ffn", 74, 24, hot=(j == pick))
    f.text(640, yy + 16, f"→ 选专家 {pick + 1}", 11.5, "start", "bold", col)
f.text(740, ty + 62, "末位差一点 → 走了另一个专家 → 整段计算都不同", 11, "start", "bold", RED)

# 差异来源 + IS 比
sy = ty + 112
f.line(48, sy - 10, 1152, sy - 10, "#D5D9E0", 1, dash=True)
f.text(60, sy + 10, "差异从哪来", 12, "start", "bold")
f.chain(60, sy + 22, ["kernel 融合", "归约顺序", "舍入点"], ORANGE, size=10.5)
f.text(60, sy + 66, "推理侧再叠加：", 11, "start", "bold", RED)
f.chain(150, sy + 52, ["batch 组成", "token 数", "prefill / decode 路径", "prefix cache 命中"], RED, size=10.5)
ix, iy, iw, ih = 700, sy + 4, 420, 90
f.text(ix, iy + 4, "每个 token 的 r_{t}（第 26 课实测 max |Δlogprob| ≈ 3e-6，散点示意）", 11, "start", "bold")
f.line(ix, iy + 50, ix + iw, iy + 50, GREEN, 1.6)
f.text(ix + iw + 6, iy + 54, "1", 11, "start", "bold", GREEN)
rng = np.random.default_rng(3)
for k in range(70):
    d = rng.normal(0, 1)
    f.dot(ix + 6 + k * 5.9, iy + 50 - max(-2.6, min(2.6, d)) * 8, 2.2, RED, RED, 0.6)
f.text(ix, iy + 92, "默认：1 ± 3e-6，10 万 token 累乘后序列级 log 比可到 0.1 量级", 10.5, "start", "bold", RED)
f.text(ix, iy + 110, "对齐后：全部落在 1 上 → 不会被当成“策略变了”", 10.5, "start", "bold", GREEN)

# ================= ② 对齐的代价 =================
Y2 = Y1 + 750
y = f.section(Y2, 440, "② 对齐的代价：先保 rollout（墙钟大头），每个算子向约束更紧的一侧对齐，端到端效率 95.64%", "FV2-02")
LX, RX_ = 90, 560
f.text(LX + 90, y + 10, "训练栈", 13, "middle", "bold", GREEN)
f.text(RX_ - 10, y + 10, "推理栈（rollout）", 13, "middle", "bold", BLUE)
ops = [("MoE", "MegaMoE kernel", "训练侧改调推理的 MegaMoE", "←", BLUE),
       ("RMSNorm", "训练实现", "推理侧镜像训练实现 + 融合 kernel", "→", GREEN),
       ("router / indexer", "同一打分 + top-k", "两侧逐位等价", "=", PURPLE)]
for k, (nm, impl, note, dirc, col) in enumerate(ops):
    yy = y + 30 + k * 54
    f.box(LX, yy, 180, 34, "idx" if dirc != "←" else "gray", 6)
    f.box(RX_ - 100, yy, 180, 34, "ffn" if dirc != "→" else "gray", 6)
    f.text(LX + 90, yy + 22, nm, 11.5, "middle", "bold")
    f.text(RX_ - 10, yy + 22, nm, 11.5, "middle", "bold")
    if dirc == "←":
        f.arrow(RX_ - 104, yy + 17, LX + 184, yy + 17, col, 2)
    elif dirc == "→":
        f.arrow(LX + 184, yy + 17, RX_ - 104, yy + 17, col, 2)
    else:
        f.line(LX + 184, yy + 13, RX_ - 104, yy + 13, col, 1.6)
        f.line(LX + 184, yy + 21, RX_ - 104, yy + 21, col, 1.6)
    f.text((LX + RX_ - 104 + 184) / 2 + 0, yy + 10, note, 10.5, "middle", "bold", col)
f.text(LX, y + 200, "推理耗时大的（MoE）保留推理 kernel；推理里耗时可忽略的（RMSNorm）让推理跟训练", 10.5, color=MUTED)
f.verdict(LX, y + 222, True, "开 Fast MegaEngine、Tree-MSA 后仍逐位对齐", 11.5)

ex = 720
f.text(ex, y + 10, "对齐 / 不对齐效率比（博客）", 12, "start", "bold")
for k, (nm, v) in enumerate([("训练", 87.50), ("推理（rollout）", 97.25), ("端到端", 95.64)]):
    yy = y + 28 + k * 30
    f.text(ex + 110, yy + 14, nm, 11, "end")
    f.rect(ex + 118, yy, 300, 18, "#EEF0F3", "none", 0, 3)
    f.rect(ex + 118, yy, 300 * v / 100, 18, [ORANGE, BLUE, GREEN][k], "none", 0, 3)
    f.text(ex + 118 + 300 * v / 100 - 6, yy + 13, f"{v:.2f}%", 10.5, "end", "bold", "#FFFFFF", halo=False)

sy2 = y + 270
f.line(48, sy2 - 14, 1152, sy2 - 14, "#D5D9E0", 1, dash=True)
f.text(60, sy2 + 6, "一个 RL step 的墙钟（不对齐 = 100）：三个比值自洽地对应 rollout 占 84.9%（第 26 课反推）", 12, "start", "bold")
sc_ = 7.2
for k, (nm, parts, tot) in enumerate([("不对齐", [(84.9, "#BBD7F3", BLUE, "rollout 84.9"), (15.1, "#B7E1C2", GREEN, "训练 15.1")], 100),
                                      ("逐位对齐", [(87.3, "#BBD7F3", BLUE, "rollout 87.3（÷0.9725）"), (17.26, "#B7E1C2", GREEN, "17.3（÷0.875）")], 104.56)]):
    yy = sy2 + 26 + k * 40
    f.text(160, yy + 18, nm, 12, "end", "bold")
    x = 170
    for v, fill, st, lab in parts:
        f.rect(x, yy, v * sc_, 26, fill, st, 1, 0)
        f.text(x + v * sc_ / 2, yy + 17, lab, 10.5, "middle", "bold", st, halo=False)
        x += v * sc_
    f.text(x + 8, yy + 18, f"= {tot:g}" + ("（1 / 0.9564）" if k else ""), 12, "start", "bold", RED if k else INK)
f.text(170, sy2 + 116, "训练侧慢 14% 但只占 15%；rollout 只慢 2.8% → 端到端效率 95.64%", 11, "start", "bold", DARK)

# ================= ③ Fast MegaEngine =================
Y3 = Y2 + 460
y = f.section(Y3, 470, "③ Fast MegaEngine：持久化 megakernel + 静态图，单请求 >835 tok/s，长尾时间约 −60%", "FV2-03")
f.text(60, y + 8, "一轮 decode（小 batch）里 GPU 在忙什么（示意）", 12, "start", "bold")
TX, ts = 230, 8.0
rows_ = [("普通引擎（eager）", [(0, 6, "k"), (6, 9, "g"), (9, 15, "k"), (15, 18, "g"), (18, 24, "k"), (24, 27, "g"), (27, 33, "k"), (33, 40, "s"), (40, 46, "k"), (46, 49, "g"), (49, 55, "k"), (55, 62, "s")],
          "kernel 之间等 CPU 发射、跨进程同步"),
         ("CUDA Graph（前人）", [(0, 6, "k"), (6, 7, "g"), (7, 13, "k"), (13, 14, "g"), (14, 20, "k"), (20, 21, "g"), (21, 27, "k"), (27, 28, "g"), (28, 34, "k"), (34, 35, "g"), (35, 41, "k")],
          "整步录成一张图 replay，图内仍有 kernel 边界"),
         ("持久化 megakernel", [(0, 33, "m")], "常驻一个 kernel：注意力 + MoE + DSpark 融合")]
colk = {"k": ("#BBD7F3", BLUE), "g": ("#FDE2E1", RED), "s": ("#F4A3A0", RED), "m": ("#D9CCF5", PURPLE)}
for k, (nm, segs, note) in enumerate(rows_):
    yy = y + 30 + k * 40
    f.text(TX - 10, yy + 16, nm, 11.5, "end", "bold", PURPLE if k == 2 else INK)
    for a, b, t in segs:
        fill, st = colk[t]
        f.rect(TX + a * ts, yy, (b - a) * ts, 22, fill, st, 0.8, 2)
    end = segs[-1][1]
    f.text(TX + end * ts + 10, yy + 16, note, 10.5, "start", color=MUTED)
f.text(TX, y + 158, "蓝 = 计算 kernel，红 = 发射间隙 / 跨进程同步；小 batch 时间隙占大头", 10.5, color=MUTED)

dy = y + 186
f.line(48, dy - 10, 1152, dy - 10, "#D5D9E0", 1, dash=True)
f.text(60, dy + 12, "DSpark 投机解码：每轮起草 4 个、验证一次，平均接受 5 个（含 bonus token）", 12, "start", "bold")
for i in range(4):
    cell(110 + i * 46, dy + 30, f"d{i + 1}", "idx", 42)
f.arrow(300, dy + 41, 330, dy + 41)
f.text(315, dy + 32, "验证", 10, "middle", color=MUTED)
for i in range(5):
    cell(360 + i * 46, dy + 30, "✓" if i < 4 else "+1", "idx" if i < 4 else "attn", 42, col=GREEN if i < 4 else DARK)
f.text(360, dy + 72, "一轮前进 5 个 token", 11, "start", "bold", GREEN)
bx = 660
f.text(bx, dy + 12, "博客实测（接受长度 5）", 12, "start", "bold")
for k, (nm, v, lab, c) in enumerate([("单请求", 835, ">835 tok/s → 每轮约 6.0 ms", PURPLE),
                                     ("32 并发 · 每条", 4550 / 32, "142 tok/s → 每轮约 35 ms", BLUE),
                                     ("32 并发 · 合计", 4550, "4,550 tok/s", BLUE)]):
    yy = dy + 28 + k * 28
    f.text(bx + 108, yy + 13, nm, 11, "end")
    f.rect(bx + 116, yy, v / 4550 * 200, 18, c, "none", 0, 3)
    f.text(bx + 122 + v / 4550 * 200, yy + 13, lab, 10.5, "start", "bold", c)
f.text(60, dy + 120, "835 / 5 = 167 轮/s；4,550 / 32 = 142 tok/s。1 → 32 并发每轮只慢约 6 倍 → 小 batch 时固定开销占大头", 10.5, color=MUTED)
f.text(60, dy + 150, "生产长程 agent 负载：", 12, "start", "bold")
f.rect(210, dy + 138, 300, 18, "#C3C9D3", "none", 0, 3)
f.text(516, dy + 152, "长尾推理时间（之前 = 100%）", 10.5, "start", color=MUTED)
f.rect(210, dy + 162, 120, 18, PURPLE, "none", 0, 3)
f.text(336, dy + 176, "约 40%（−60%）", 11, "start", "bold", PURPLE)
f.text(700, dy + 166, "端到端 rollout 1.2×–1.3×", 14, "start", "bold", GREEN)
f.text(60, dy + 210, "以往 megakernel 多针对单请求基准；快车道上并发在 1–32 间波动，所以每个并发档都预先备好静态图", 10.5, color=MUTED)

# ================= ④ 分层在线容错 =================
Y4 = Y3 + 490
y = f.section(Y4, 830, "④ 分层容错：权重留 HBM 由 holder 守着，崩了 ≈7 s 认领；坏机换备机，作业不重启",
              "FORGE-18 · FORGE-19 · FORGE-20 · FV2-09")
# HBM 句柄
HX, HY = 60, y + 10
f.hw(HX, HY, 560, 250, "hbm", "一台推理节点的 HBM", "权重同步后，live 权重的物理句柄按引用交给 holder（不拷贝）")
for i in range(12):
    f.rect(HX + 30 + i * 42, HY + 66, 36, 46, "#FDEBD3", ORANGE, 0.9, 2)
f.text(HX + 150, HY + 130, "当前 step 的权重（一直在显存里）", 11, "middle", "bold", DARK)
for k, (nm, sub, x, col, dead) in enumerate([("推理进程 A", "崩溃", HX + 40, RED, True), ("holder 守护进程", "只持句柄", HX + 210, PURPLE, False),
                                            ("新推理进程 B", "认领句柄", HX + 390, GREEN, False)]):
    f.rect(x, HY + 160, 140, 52, "#FFFFFF", col, 1.6, 6, dash=dead)
    f.text(x + 70, HY + 182, nm, 11.5, "middle", "bold", col)
    f.text(x + 70, HY + 200, sub, 10.5, "middle", color=col)
    if dead:
        f.text(x + 128, HY + 172, "✗", 16, "middle", "bold", RED)
f.line(HX + 110, HY + 160, HX + 110, HY + 114, RED, 1.2, dash=True)
f.arrow(HX + 280, HY + 160, HX + 280, HY + 116, PURPLE, 1.6)
f.arrow(HX + 352, HY + 186, HX + 388, HY + 186, GREEN, 1.6, "")
f.text(HX + 370, HY + 228, "CUDA IPC 句柄 → ≈7 s 恢复服务", 11.5, "middle", "bold", GREEN)
f.text(HX + 110, HY + 228, "进程死了，权重还在", 11, "middle", "bold", RED)

# 恢复时间线
TX0 = 700
f.text(TX0, y + 22, "rollout 实例崩溃后多久重新服务（第 26 课假设，16 卡实例）", 11.5, "start", "bold")
stages = [("检测", 15, "#C3C9D3"), ("诊断", 3, "#9AA3B2"), ("重启", 20, "#BBD7F3"), ("权重", 0, ORANGE), ("预热", 5, "#B7E1C2")]
paths = [("HBM 句柄", 7, GREEN), ("Checkpoint 内存平面", 15, BLUE), ("从磁盘重载", 300, RED)]
tsc = 1.0
for k, (nm, wt, col) in enumerate(paths):
    yy = y + 46 + k * 50
    f.text(TX0, yy + 10, nm, 11, "start", "bold", col)
    x = TX0
    tot = 0
    for snm, v, c in stages:
        v = wt if snm == "权重" else v
        ww = v * tsc
        f.rect(x, yy + 16, ww, 16, c if snm != "权重" else col, "#FFFFFF", 0.6, 0, op=0.9)
        x += ww
        tot += v
    if x + 150 > 1150:
        f.text(x - 6, yy + 12, f"{tot:g} s · 丢 {tot * 16:,} GPU·s", 10.5, "end", "bold", col)
    else:
        f.text(x + 6, yy + 29, f"{tot:g} s · 丢 {tot * 16:,} GPU·s", 10.5, "start", "bold", col)
f.text(TX0, y + 200, "检测 15 + 诊断 3 + 重启 20 + 权重 + 预热 5（s）", 10.5, color=MUTED)
f.text(TX0, y + 218, "权重：句柄 ≈7 s（原文）；1.5 TB ÷ 100 GB/s；÷ 5 GB/s", 10.5, color=MUTED)
f.verdict(TX0, y + 244, True, "端到端（含故障检测）<1 min（博客）", 11.5)

# 分级处理
gy = y + 290
f.line(48, gy - 10, 1152, gy - 10, "#D5D9E0", 1, dash=True)
f.text(60, gy + 12, "按故障类型选最便宜的恢复动作（硬件健康遥测先分类）", 12, "start", "bold")
tiers = [("trainer 状态", "每迭代异步快照", "最多回滚 1 次迭代", BLUE),
         ("进程崩溃（瞬时）", "就地重启 worker + 认领 HBM 权重", "≈7 s；沙箱不断，在途请求带前缀迁走", GREEN),
         ("机器故障（ECC / NIC）", "隔离坏机，从备机池换入", "从 Checkpoint Service 拉状态，秒级入组，作业不重启", PURPLE)]
for k, (fault, act, res, col) in enumerate(tiers):
    yy = gy + 30 + k * 44
    f.rect(60, yy, 200, 32, "#FFFFFF", col, 1.4, 6)
    f.text(160, yy + 21, fault, 11.5, "middle", "bold", col)
    f.arrow(262, yy + 16, 296, yy + 16, col, 1.4)
    f.rect(300, yy, 280, 32, KIND["gray"][0], col, 1, 6)
    f.text(440, yy + 21, act, 11, "middle", "bold")
    f.arrow(582, yy + 16, 610, yy + 16, col, 1.4)
    f.text(616, yy + 21, res, 11, "start", "bold", col)
f.text(60, gy + 166, "作业级方案：任何故障都停全作业、从上次同步 checkpoint 回滚几次迭代", 10.5, "start", "bold", RED)
ex = 860

# 异步快照 → L3 KV
sy = gy + 196
f.line(48, sy - 6, 1152, sy - 6, "#D5D9E0", 1, dash=True)
f.text(60, sy + 14, "异步快照：持久化不在关键路径上，写完的 host 内存立刻变成 rollout 的 L3 KV 缓存池", 12, "start", "bold")
AX, asc = 180, 0.9
rows3 = [("trainer", [(0, 140, "#B7E1C2", GREEN, "训练 step n"), (140, 200, "#DADFE6", "#8A94A6", "权重同步"), (200, 560, "#FFFFFF", "#C3C9D3", "（rollout 阶段）"), (560, 700, "#B7E1C2", GREEN, "step n+1")]),
         ("rollout", [(0, 140, "#FFFFFF", "#C3C9D3", ""), (140, 200, "#DADFE6", "#8A94A6", ""), (200, 560, "#BBD7F3", BLUE, "生成轨迹"), (560, 700, "#FFFFFF", "#C3C9D3", "")]),
         ("快照写盘", [(140, 400, "#FDEBD3", ORANGE, "异步持久化模型 + 优化器状态")]),
         ("host DRAM", [(140, 400, "#FDEBD3", ORANGE, "存着快照副本"), (400, 700, "#ECE6FA", PURPLE, "释放 → 挂成 L3 KV 池")])]
for k, (nm, segs) in enumerate(rows3):
    yy = sy + 30 + k * 30
    f.text(AX - 10, yy + 15, nm, 11, "end", "bold")
    for a, b, fill, st, lab in segs:
        f.rect(AX + a * asc, yy, (b - a) * asc, 22, fill, st, 0.9, 2, dash=(fill == "#FFFFFF"))
        if lab:
            f.text(AX + (a + b) / 2 * asc, yy + 15, lab, 10, "middle", "bold", st, halo=False)
f.text(AX + 720 * asc, sy + 76, "写盘和权重同步、rollout 并行：", 10.5, "start", color=MUTED)
f.text(AX + 720 * asc, sy + 92, "trainer 崩了最多丢 1 次迭代", 10.5, "start", "bold", BLUE)
f.text(AX + 720 * asc, sy + 116, "L3 KV 池：多轮会话前缀命中", 10.5, "start", "bold", PURPLE)
f.text(AX + 720 * asc, sy + 132, "更多，少做整段 reprefill", 10.5, "start", "bold", PURPLE)

# 备机池 + ETTR
by = sy + 160
f.line(48, by + 6, 1152, by + 6, "#D5D9E0", 1, dash=True)
f.text(60, by + 30, "备机池不闲着：平时跑低优先级 rollout，并把 DRAM / SSD 贡献给全局 KV 与 Checkpoint 池", 12, "start", "bold")
for i in range(6):
    sb, bad = i >= 4, i == 2
    f.rect(60 + i * 58, by + 56, 50, 34, "#ECE6FA" if sb else ("#FDE2E1" if bad else "#BBD7F3"),
           PURPLE if sb else (RED if bad else BLUE), 1.2, 4, dash=bad)
    f.text(85 + i * 58, by + 78, "备机" if sb else ("坏" if bad else "RL"), 10.5, "middle", "bold", PURPLE if sb else (RED if bad else BLUE), halo=False)
f.text(60 + 4 * 58, by + 106, "平时：低优先级 rollout", 10, "start", color=PURPLE)
f.curve(60 + 4 * 58 + 25, by + 56, 60 + 2 * 58 + 25, by + 56, bend=-22, color=PURPLE, sw=1.4)
f.text(420, by + 66, "RL 节点坏了：备机退出低优先级角色、拉最新状态顶上", 10.5, "start", "bold", PURPLE)
f.text(420, by + 86, "被高优作业抢走：RL 作业把在途请求改路由，已完成轨迹全保留", 10.5, "start", "bold", PURPLE)
ex = 900
f.text(ex, by + 40, "ETTR（有效训练时间比，第 23 课估算）", 11, "start", "bold")
for k, (nm, v, c) in enumerate([("作业级重启", 0.77, RED), ("分层处理", 0.99, GREEN)]):
    yy = by + 54 + k * 26
    f.text(ex + 70, yy + 13, nm, 10.5, "end")
    f.rect(ex + 78, yy, v * 160, 18, c, "none", 0, 3)
    f.text(ex + 84 + v * 160, yy + 13, f"{v:.2f}", 11, "start", "bold", c)
f.text(ex, by + 124, "ETTR 假设：512 节点、MTBF 2000 h、每迭代 600 s", 10.5, color=MUTED)

# ================= 账本 =================
Y5 = Y4 + 850
f.rect(30, Y5, W - 60, 112, "#F6F7F9", "#8A94A6", 1.2, 12)
f.text(48, Y5 + 26, "账本", 14, "start", "bold")
f.text(48, Y5 + 50, "博客：对齐效率比 87.50% / 97.25% / 95.64% · 单请求 >835 tok/s · 32 并发 4,550 tok/s", 11.5)
f.text(48, Y5 + 72, "博客 / 原文：长尾 −60% · rollout 1.2×–1.3× · HBM 恢复 ≈7 s · 端到端 <1 min · 最多丢 1 次迭代", 11.5)
f.text(48, Y5 + 94, "反推 / 假设：rollout 占墙钟 84.9% · 恢复阶段 15/3/20/5 s · 100 / 5 GB/s · ETTR 0.77 / 0.99", 11.5, color=MUTED)

f.save(Path(__file__).with_name("m4-f3.svg"))

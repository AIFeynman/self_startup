"""SYS3：RL 训练引擎与训推一致（SYS.8–SYS.9）。
贯穿例子：一次 RL 迭代——64 条 agent 轨迹（单条 3 s 到 120 s 的长尾）落在一池 8 台机器上（机器数与各段时长为示意）。
数字来源 map.json：bubble > 50%、利用率 < 40%、P/D 热切换 5–10 s、预测调度 +51% / +13%、P90 staleness −37% / P99 −68%、
3T 切换 < 10 s vs 文件系统 > 100 s、Delta 1%–10%、40+ 专家、约 7 s 重新认领、恢复 < 1 分钟、效率比 95.64%、
Tree-MSA 760 → 376 token 与 1.77×、训练 +15% / Decode +18%、视觉 +4.6% / +5%–10%。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: E402,F403
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
ROLE = {"P": ("#BBD7F3", BLUE, "Prefill"), "D": ("#FBD3A8", ORANGE, "Decode"), "R": ("#DCEBFA", BLUE, "rollout"),
        "F": ("#D9CCF5", PURPLE, "Fast MegaEngine"), "T": ("#B7E1C2", GREEN, "Trainer"), "S": ("#4B5563", "#4B5563", "权重同步"),
        "I": ("#FFFFFF", "#C3C9D3", "空等"), "W": ("#FFF4C2", "#C9A227", "切换")}


def gantt(x0, y0, rows, sc, rh=13):
    for i, segs in enumerate(rows):
        yy = y0 + i * (rh + 3)
        for t0, t1, r in segs:
            fill, st, _ = ROLE[r]
            f.rect(x0 + t0 * sc, yy, (t1 - t0) * sc, rh, fill, st, 0.8, 2, dash=r == "I")
            if r == "I":
                for k in range(int((t1 - t0) * sc // 8)):
                    f.line(x0 + t0 * sc + k * 8 + 2, yy + rh - 1, x0 + t0 * sc + k * 8 + 8, yy + 1, "#E5A3A0", 0.6)
    return y0 + len(rows) * (rh + 3)


f, y = start("SYS3", "贯穿例子：一次 RL 迭代——64 条 agent 轨迹（单条 3 s 到 120 s 长尾）落在一池 8 台机器上（机器数与时长为示意）")
y = system_panel(f, y, "SYS3")

# ================= ② 对比：三种摆法 =================
H2 = 600
y0 = y
y = f.section(y0, H2, "② 同一批长尾轨迹：同步共置全池干等，分池异步数据变旧，Forge 让每台机器随阶段换角色、长尾送快车道",
              "SYS.8.1 · SYS.8.2 · SYS.8.3 · SYS.8.4")
GX, SC = 230, 3.3
fin = [32, 38, 35, 41, 36, 120, 39, 34]
sync_rows = [[(0, t, "R"), (t, 120, "I"), (120, 150, "T"), (150, 158, "S")] if t < 120 else [(0, 120, "R"), (120, 150, "T"), (150, 158, "S")] for t in fin]
idle = sum(120 - t for t in fin) / (8 * 120)
sep_rows = [[(0, 210, "R")] for _ in range(6)] + [[(0, 40, "I")] + [s for k in range(4) for s in ((40 + k * 44, 74 + k * 44, "T"), (74 + k * 44, 78 + k * 44, "S"))]] * 2
forge_rows = []
for i in range(8):
    segs = [(0, 10, "P")]
    if i < 3:
        segs.append((10, 40, "P"))
    elif i < 6:
        segs.append((10, 40, "D"))
    else:
        segs += [(10, 22, "D"), (22, 40, "F")]
    if i < 6:
        segs += [(40, 46, "W"), (46, 76, "T")]
    else:
        segs += [(40, 76, "F")]
    segs += [(76, 84, "S"), (84, 94, "P")]
    forge_rows.append(segs)
blocks = [("verl：同步共置", sync_rows, f"rollout 段空等 {idle * 100:.0f}%（>50%）", RED, 158),
          ("slime：6 卡生成 + 2 卡训练", sep_rows, "卡都在忙，但样本旧 1–2 步", ORANGE, None),
          ("Forge：共享池 + 动态角色", forge_rows, "84 s 结束一轮（示意）", GREEN, 84)]
yy = y + 20
for nm, rows, note, col, end in blocks:
    f.text(GX - 12, yy + 12, nm, 11.5, "end", "bold", col)
    f.text(GX - 12, yy + 30, "8 台机器", 9.5, "end", color=MUTED)
    ye = gantt(GX, yy, rows, SC)
    f.text(GX - 12, yy + 66, note, 10.5, "end", "bold", col)
    if end:
        f.line(GX + end * SC, yy - 4, GX + end * SC, ye + 2, col, 1.2, dash=True)
        f.text(GX + end * SC + 4, yy - 4, f"{end} s", 10, "start", "bold", col)
    yy = ye + 22
f.text(GX + 120 * SC - 4, y + 14, "1 条 120 s 长尾拖住全池", 10, "end", "bold", RED)
fy = y + 20 + 2 * (8 * 16 + 22)
f.text(GX + 23 * SC, fy - 6, "预测的长尾 → 快车道", 9.5, "start", "bold", PURPLE)
f.text(GX + 47 * SC, fy + 8 * 16 + 12, "凑满 batch → 主池切 Trainer（热切换 5–10 s）", 9.5, "start", "bold", GREEN)
# 图例
lx = GX
ly = y + 20 + 3 * (8 * 16 + 22) + 6
for r in ["P", "D", "R", "F", "T", "S", "W", "I"]:
    fill, st, nm = ROLE[r]
    f.rect(lx, ly, 14, 11, fill, st, 0.8, 2, dash=r == "I")
    f.text(lx + 18, ly + 10, nm, 10, "start")
    lx += 30 + text_width(nm, 10)
# 右栏：调度收益 + 框架谱系
RX = 1000
f.line(RX - 16, y + 10, RX - 16, y + 470, "#D5DAE1", 1, dash=True)
f.text(RX, y + 14, "P/D 划分怎么定", 11.5, "start", "bold")
for k, (nm, v, col) in enumerate([("固定", 1.0, GRAY), ("反应式", 1.51 / 1.13, ORANGE), ("预测式", 1.51, GREEN)]):
    yy = y + 28 + k * 24
    f.text(RX + 44, yy + 13, nm, 10.5, "end", "bold")
    f.rect(RX + 50, yy, v * 60, 16, col, "none", 0, 3)
    f.text(RX + 54 + v * 60, yy + 13, f"{v:.2f}", 10, "start", "bold", col)
f.text(RX, y + 116, "吞吐 +51% / +13%", 10.5, "start", "bold", GREEN)
f.text(RX, y + 136, "rollout 是封闭系统：", 10, "start", color=MUTED)
f.text(RX, y + 152, "每 5 s 预测剩余轮数、", 10, "start", color=MUTED)
f.text(RX, y + 168, "工具耗时、生成 token", 10, "start", color=MUTED)
f.text(RX, y + 184, "净收益过阈值才切", 10, "start", color=MUTED)
f.text(RX, y + 220, "热切换为什么只要 5–10 s", 11.5, "start", "bold")
f.text(RX, y + 240, "两种角色的执行图启动时", 10, "start")
f.text(RX, y + 256, "预捕获在预留虚拟地址，", 10, "start")
f.text(RX, y + 272, "物理显存按需映射；", 10, "start")
f.text(RX, y + 288, "在途请求带前缀续跑", 10, "start")
f.text(RX, y + 324, "框架谱系", 11.5, "start", "bold")
for k, (nm, sub) in enumerate([("OpenRLHF", "Ray 分组"), ("verl", "单控制器 + 共置"), ("slime", "SGLang 异步"),
                               ("AReaL", "全异步"), ("Forge", "共享池 + 动态角色")]):
    yy = y + 336 + k * 26
    f.rect(RX, yy, 64, 20, "#FFFFFF", GREEN if nm == "Forge" else BLUE, 1.2, 10)
    f.text(RX + 32, yy + 14, nm, 9.5, "middle", "bold", GREEN if nm == "Forge" else BLUE)
    f.text(RX + 70, yy + 14, sub, 9.5, "start", color=MUTED)
f.text(60, ly + 32, "同步共置严格 on-policy（staleness = 0）；分池异步要配 SAPO / CISPO + TIS", 10.5, "start", color=MUTED)
f.text(60, ly + 50, "M4：训练 batch 固定时，加训练节点边际收益递减 → 拿少量算力专门清长尾", 10.5, "start", "bold", DARK)
y = y0 + H2 + 20

# ================= ③ 陈旧度窗口 + 快车道 =================
H3 = 270
y0 = y
y = f.section(y0, H3, "③ Windowed FIFO 只往「最老未完成组」后的窗口里放新题；卡在窗口头的长尾优先送快车道，P99 陈旧度 −68%",
              "SYS.8.5")
f.text(60, y + 8, "prompt 组（每组 n 条轨迹）按进入顺序排开", 12, "start", "bold")
groups = ["done", "done", "tail", "done", "run", "done", "run", "new", "wait", "wait"]
for i, g in enumerate(groups):
    x = 60 + i * 72
    fill, st, lab = {"done": ("#DFF3E4", GREEN, "已完成"), "tail": ("#FDE2E1", RED, "长尾卡住"), "run": ("#FDEBD3", ORANGE, "在跑"),
                     "new": ("#DCEBFA", BLUE, "新放入"), "wait": ("#F3F4F6", GRAY, "等窗口")}[g]
    f.rect(x, y + 24, 64, 34, fill, st, 1.4 if g == "tail" else 1, 5, dash=g == "wait")
    f.text(x + 32, y + 40, f"g{i + 1}", 10.5, "middle", "bold", st)
    f.text(x + 32, y + 53, lab, 9, "middle", color=st)
f.rect(60 + 2 * 72 - 4, y + 18, 6 * 72, 46, "none", PURPLE, 1.6, 8, dash=True)
f.text(60 + 2 * 72, y + 80, "窗口 W = 6：从最老未完成组 g3 起", 10.5, "start", "bold", PURPLE)
f.text(60, y + 80, "只消费已完成组", 10.5, "start", "bold", GREEN)
f.curve(60 + 2 * 72 + 32, y + 60, 60 + 2 * 72 + 32, y + 120, 40, PURPLE, 1.4)
f.rect(60 + 2 * 72 - 20, y + 122, 110, 26, "#D9CCF5", PURPLE, 1.4, 6)
f.text(60 + 2 * 72 + 35, y + 140, "Fast MegaEngine", 10.5, "middle", "bold", PURPLE)
f.text(60 + 2 * 72 + 100, y + 140, "迁 KV，免重 prefill；按片段记策略版本 + 行为 logprob", 10.5, "start", color=MUTED)
f.text(60, y + 176, "路由优先级 = 预测剩余（轮数 × 输出长度 × 工具耗时）× 阻塞程度（卡窗口头、组里最后一条的最优先）", 10.5, "start", "bold")
f.text(60, y + 196, "OPD 下学生切 Trainer 后，空闲的专家节点热切成 Fast MegaEngine 清长尾", 10.5, "start", color=MUTED)
SX = 820
f.line(SX - 16, y + 10, SX - 16, y + 230, "#D5DAE1", 1, dash=True)
f.text(SX, y + 8, "快车道效果（吞吐不降）", 12, "start", "bold")
for k, (nm, v) in enumerate([("P90 staleness", 0.37), ("P99 staleness", 0.68)]):
    yy = y + 28 + k * 54
    f.text(SX, yy + 12, nm, 10.5, "start", "bold")
    f.rect(SX, yy + 18, 260, 14, "#E5E7EB", GRAY, 0.8, 3)
    f.rect(SX, yy + 18, 260 * (1 - v), 14, GREEN, "none", 0, 3)
    f.text(SX + 266, yy + 30, f"−{v * 100:.0f}%", 11, "start", "bold", GREEN)
f.text(SX, y + 150, "灰 = 无快车道，绿 = 有", 10, "start", color=MUTED)
y = y0 + H3 + 20

# ================= ④ 权重怎么搬：同步、专家切换、容错 =================
H4 = 380
y0 = y
y = f.section(y0, H4, "④ 搬权重：3T 模型 < 10 s 切换；40+ 专家只传 1%–10% 的差值；坏一台 1 分钟内恢复",
              "SYS.8.6 · SYS.8.7 · SYS.8.8")
f.text(60, y + 8, "3T 模型训练 → rollout 权重切换", 12, "start", "bold")
for k, (nm, v, col, lab) in enumerate([("共享文件系统每次加载", 100, RED, "> 100 s"), ("Checkpoint Service：池中预载 + RDMA 拉分片", 10, GREEN, "< 10 s")]):
    yy = y + 24 + k * 28
    f.text(380, yy + 14, nm, 10.5, "end", "bold")
    f.rect(388, yy + 2, v * 4, 18, col, "none", 0, 3)
    f.text(394 + v * 4, yy + 15, lab, 11, "start", "bold", col)
f.chain(60, y + 92, ["共享文件系统", "DRAM / SSD 存储池", "HBM"], BLUE, 18, 10.5)
f.text(450, y + 108, "一个平面服务：权重同步、P/D 热切换、专家时分复用；跨训推布局重分片", 10.5, "start", color=MUTED)
f.text(60, y + 132, "FP4 rollout 同步用随机舍入，防格内小更新丢失（见 RL2 ⑥）", 10.5, "start", color=MUTED)
# Delta 专家
DX = 60
DY = y + 160
f.line(48, DY - 10, 1152, DY - 10, "#D5DAE1", 1, dash=True)
f.text(DX, DY + 8, "MOPD：40+ 冻结专家轮流上卡打分（条宽与 base 同比例）", 12, "start", "bold")
f.rect(DX, DY + 24, 200, 30, "#E5E7EB", GRAY, 1, 4)
f.text(DX + 100, DY + 44, "共享 base（常驻）", 11, "middle", "bold")
for k, (nm, pct) in enumerate([("Coding 专家 ΔW", 0.04), ("CUA 专家 ΔW", 0.08), ("Science 专家 ΔW", 0.02)]):
    yy = DY + 64 + k * 24
    f.rect(DX, yy, 200 * pct, 18, "#DFF3E4", GREEN, 1, 3)
    f.text(DX + 200 * pct + 6, yy + 13, f"{nm} ≈ {pct * 100:.0f}%（示意）", 10, "start", color=GREEN)
f.text(DX, DY + 150, "W_{expert} = W_{base} + decompress(ΔW)，差值占完整 checkpoint 1%–10%", 10.5, "start", "bold")
f.text(DX + 330, DY + 44, "切换：候选队列深度明显超过当前专家才换；", 10.5, "start")
f.text(DX + 330, DY + 62, "下一 batch 只差少量样本时，抢占切到卡住窗口头的专家", 10.5, "start")
# 容错
FX = 720
f.line(FX - 16, DY - 4, FX - 16, DY + 160, "#D5DAE1", 1, dash=True)
f.text(FX, DY + 8, "一台机器的进程崩了（时间轴示意）", 12, "start", "bold")
tl = [(0, 2, RED, "崩"), (2, 7, BLUE, "HBM 权重仍活着，新实例认领 ≈ 7 s"), (9, 4, GREEN, "在途请求带前缀续跑")]
for t0, d, col, lab in tl:
    f.rect(FX + t0 * 18, DY + 26, d * 18, 18, col, "none", 0, 3, op=0.8)
f.text(FX, DY + 62, "崩 → 认领 ≈ 7 s → 带前缀续跑；端到端恢复 < 1 分钟", 10.5, "start", "bold", BLUE)
for k, s in enumerate(["① 每迭代异步快照：最多丢 1 次迭代", "② HBM 常驻：holder 进程持有权重句柄", "③ 分级：瞬时就地重启，ECC / NIC 换备机",
                       "④ 备机池平时跑低优 rollout、贡献 DRAM / SSD"]):
    f.text(FX, DY + 86 + k * 18, s, 10.5, "start")
y = y0 + H4 + 20

# ================= ⑤ AFlow 网关 =================
H5 = 272
y0 = y
y = f.section(y0, H5, "⑤ 任何 agent 外壳只改 base_url 就能进 RL：网关记下 token 与行为 logprob，并给每次调用定 mask",
              "SYS.8.9")
hs = [("Claude Code", BLUE), ("Codex", GREEN), ("OpenCode", ORANGE), ("MiniMax Code", PURPLE)]
for k, (nm, col) in enumerate(hs):
    f.rect(60, y + 14 + k * 34, 130, 26, "#FFFFFF", col, 1.4, 13)
    f.text(125, y + 32 + k * 34, nm, 10.5, "middle", "bold", col)
    f.arrow(192, y + 27 + k * 34, 268, y + 80, col, 1)
f.text(60, y + 162, "黑盒 / 白盒都行，40+ harness × 任务、数百万沙箱", 10, "start", color=MUTED)
f.box(272, y + 20, 200, 120, "idx", 10)
f.text(372, y + 42, "AFlow 网关", 13, "middle", "bold")
f.text(372, y + 62, "/s/{会话 ID}/v1/…", 10, "middle", color=MUTED)
f.text(372, y + 84, "注入：训练 T = 1，评测贪心", 10, "middle")
f.text(372, y + 102, "预算取最小、轨迹 ID", 10, "middle")
f.text(372, y + 122, "记 requested + applied 两份", 10, "middle", color=MUTED)
f.arrow(474, y + 80, 540, y + 80, INK, 1.4)
f.box(544, y + 50, 120, 60, "ffn", 8)
f.text(604, y + 76, "推理引擎", 12, "middle", "bold")
f.text(604, y + 94, "rollout", 10, "middle", color=MUTED)
f.text(700, y + 14, "落盘每次调用 → 分类 → mask", 12, "start", "bold")
calls = [("主对话轮", "1", GREEN), ("上下文压缩", "0", GRAY), ("辅助：标题 / sidecar 摘要", "0", GRAY), ("被截断的轨迹", "奖励 0", RED)]
for k, (nm, m, col) in enumerate(calls):
    yy = y + 28 + k * 30
    f.rect(700, yy, 210, 24, "#FFFFFF", col, 1.1, 4)
    f.text(710, yy + 16, nm, 10.5, "start", "bold", col)
    f.rect(920, yy, 70, 24, "#DFF3E4" if m == "1" else ("#FDE2E1" if col == RED else "#F3F4F6"), col, 1.1, 4)
    f.text(955, yy + 16, f"mask {m}" if m in "01" else m, 10.5, "middle", "bold", col)
f.arrow(666, y + 66, 696, y + 42, INK, 1.1)
f.text(700, y + 160, "token 存 completion_ids + 采样时 logprob，不对文本重分词、不事后重算", 10.5, "start", "bold", DARK)
f.text(700, y + 180, "通用签名会漏掉 harness 特有提示 → 逐 harness 写 recipe", 10.5, "start", color=MUTED)
f.text(60, y + 196, "三层：任务表示（Harbor / Uni-Agent）→ Agent + Service 原语 → 运行时（数千会话）", 10.5, "start", color=MUTED)
y = y0 + H5 + 20

# ================= ⑥ 训推逐位一致 + Tree-MSA =================
H6 = 400
y0 = y
y = f.section(y0, H6, "⑥ 训练与推理对同一 token 算出逐位相同的 logprob；共享前缀的多次调用合成一棵树，只算一次",
              "SYS.9.1 · SYS.9.2 · SYS.9.3")
f.text(60, y + 8, "同一 token 的 logprob：推理里它和 1 条还是 8 条请求拼 batch 算（数值为示意）", 12, "start", "bold")
rows = [("普通 kernel", "batch 1", "−1.2034", "batch 8", "−1.2041", False), ("batch invariant", "batch 1", "−1.2034", "batch 8", "−1.2034", True)]
for k, (nm, b1, v1, b8, v8, ok) in enumerate(rows):
    yy = y + 26 + k * 32
    f.text(190, yy + 16, nm, 11, "end", "bold", GREEN if ok else RED)
    for j, (b, v) in enumerate([(b1, v1), (b8, v8)]):
        xx = 200 + j * 190
        f.rect(xx, yy, 70, 24, "#F6F7F9", GRAY, 1, 4)
        f.text(xx + 35, yy + 16, b, 10.5, "middle")
        f.text(xx + 80, yy + 16, v, 11, "start", "bold", RED if (not ok and j == 1) else INK)
    f.verdict(600, yy + 16, ok, "逐位相同，IS 比率 ≡ 1" if ok else "差 0.0007 → 比率 ≠ 1，on-policy 假设破了", 11)
f.text(60, y + 104, "做法：split-k = 1 GEMM、固定归约树；router / indexer / top-k 两侧同 kernel、同量化器", 10.5, "start")
f.text(60, y + 122, "性能先保 rollout：MoE 训练侧调推理 MegaMoE；全开后效率比仍有 95.64%", 10.5, "start", color=MUTED)
# Tree-MSA
TY = y + 150
f.line(48, TY - 10, 1152, TY - 10, "#D5DAE1", 1, dash=True)
f.text(60, TY + 8, "一条轨迹 3 次调用 A / B / C 共享系统提示（沿 KV 块边界切）", 12, "start", "bold")
SC2 = 0.95
calls = [("A", [(160, "#E5E7EB"), (40, "#FDEBD3"), (30, "#FBD3A8")]), ("B", [(160, "#E5E7EB"), (40, "#FDEBD3"), (30, "#FBD3A8"), (20, "#DCEBFA"), (30, "#BBD7F3")]),
         ("C", [(160, "#E5E7EB"), (60, "#DFF3E4"), (30, "#B7E1C2")])]
for k, (nm, parts) in enumerate(calls):
    yy = TY + 22 + k * 26
    f.text(76, yy + 14, nm, 12, "end", "bold")
    x = 84
    for n_, c in parts:
        f.rect(x, yy, n_ * SC2, 20, c, "#9AA3B2", 0.8)
        x += n_ * SC2
    f.text(x + 6, yy + 14, f"{sum(p[0] for p in parts)}", 10.5, "start", "bold")
f.text(84, TY + 116, "独立训练 230 + 280 + 250 = 760 token", 11, "start", "bold", RED)
f.arrow(420, TY + 60, 470, TY + 60, INK, 1.6, "合并")
tx = 490
f.rect(tx, TY + 50, 160 * SC2, 20, "#E5E7EB", "#9AA3B2", 0.8)
f.text(tx + 76, TY + 64, "系统提示 160", 10, "middle", "bold")
bx = tx + 160 * SC2


def node(x0, y0, x1, y1, n_, c, lab, lab_out=False):
    f.path(f"M{x0} {y0} C {x0 + 10} {y0}, {x1 - 10} {y1 + 10}, {x1} {y1 + 10}", "#4B5563", 1)
    f.rect(x1, y1, n_ * SC2, 20, c, "#9AA3B2", 0.8)
    if lab_out:
        f.text(x1 + n_ * SC2 + 4, y1 + 14, lab, 9.5, "start", "bold")
    else:
        f.text(x1 + n_ * SC2 / 2, y1 + 14, lab, 9.5, "middle", "bold")


node(bx, TY + 60, bx + 14, TY + 34, 64, "#FDEBD3", "问题+输出 64")
qx = bx + 14 + 64 * SC2
node(qx, TY + 44, qx + 14, TY + 14, 6, "#FBD3A8", "A 尾 6", True)
node(qx, TY + 44, qx + 14, TY + 40, 56, "#BBD7F3", "B 尾 56")
node(bx, TY + 60, bx + 14, TY + 80, 90, "#DFF3E4", "C 尾 90")
f.text(tx, TY + 116, "树 160 + 64 + 6 + 56 + 90 = 376 token（−50.5%）", 11, "start", "bold", GREEN)
f.text(tx, TY + 136, "树 mask：每个 token 只看祖先；loss 按位置拆回 3 次调用，梯度精确等价", 10.5, "start", color=MUTED)
f.text(tx, TY + 154, "后期每 step 训练 1.77×；heavy-path-first 展平 + 预编译 mask 执行计划", 10.5, "start", "bold", GREEN)
IX = 900
f.line(IX - 16, TY - 4, IX - 16, TY + 200, "#D5DAE1", 1, dash=True)
f.text(IX, TY + 8, "树里稀疏选块也要守 mask", 11.5, "start", "bold")
for i, (lab, vis) in enumerate([("sys", 1), ("sys", 1), ("A 问", 1), ("A 尾", 0), ("B 尾", 1)]):
    xx = IX + i * 46
    f.rect(xx, TY + 22, 40, 24, "#DFF3E4" if vis else "#FDE2E1", GREEN if vis else RED, 1.2, 3)
    f.text(xx + 20, TY + 38, lab, 9.5, "middle", "bold", GREEN if vis else RED)
f.text(IX, TY + 64, "B 尾的 query：兄弟 A 尾", 10.5, "start", "bold", RED)
f.text(IX, TY + 80, "永不进 top-k 候选", 10.5, "start", "bold", RED)
f.text(IX, TY + 104, "CP 按祖先路径长度（真实", 10.5, "start")
f.text(IX, TY + 120, "扫描量）切 rank，不按位置", 10.5, "start")
f.text(IX, TY + 144, "课程：物理因果 mask 有违规", 10, "start", color=MUTED)
f.text(IX, TY + 160, "选块，树感知后违规 0", 10, "start", color=MUTED)
y = y0 + H6 + 20

# ================= ⑦ EPLB + 视觉复用 =================
H7 = 246
y0 = y
y = f.section(y0, H7, "⑦ rollout 已经记下每个 token 去了哪个专家，下一步训练照着摆专家；视觉特征 rollout 算一次，训练直接拿",
              "SYS.9.4 · SYS.9.5")
load = [3.1, 0.6, 1.0, 2.2, 0.5, 0.4, 0.8, 0.9]
f.text(60, y + 8, "rollout 统计的 8 个专家负载（示意，均值 = 1.19）", 12, "start", "bold")
f.bars(80, y + 24, load, labels=[f"e{i}" for i in range(8)], bw=26, gap=10, hmax=90, color=BLUE, fmt="{:.1f}", hot={0, 3})
avg = sum(load) / len(load)
f.line(76, y + 24 + 90 - 90 * avg / max(load), 80 + 8 * 36, y + 24 + 90 - 90 * avg / max(load), ORANGE, 1.2, dash=True)
f.text(60, y + 156, "红 = 热专家", 10.5, "start", "bold", RED)
LX = 420
f.text(LX, y + 8, "训练侧两级（优化器状态大，不能随便复制）", 12, "start", "bold")
f.chain(LX, y + 22, ["step 前：跨节点 Expert Shuffle", "每层：节点内 Expert Duplication"], GREEN, 18, 10.5)
f.text(LX, y + 66, "Shuffle：热冷专家连参数带优化器状态交换，step 内固定", 10.5, "start")
f.text(LX, y + 84, "Duplication：热专家权重流到同节点其他卡的临时 buffer，只活一层", 10.5, "start")
f.text(LX, y + 102, "rollout 侧：权重同步时更新常驻映射与冗余副本槽", 10.5, "start")
for k, (nm, v) in enumerate([("训练", 15), ("Decode", 18)]):
    yy = y + 122 + k * 22
    f.text(LX + 52, yy + 13, nm, 10.5, "end", "bold")
    f.rect(LX + 58, yy + 1, v * 10, 16, GREEN, "none", 0, 3)
    f.text(LX + 64 + v * 10, yy + 13, f"+{v}%", 10.5, "start", "bold", GREEN)
VX = 860
f.line(VX - 16, y + 4, VX - 16, y + 200, "#D5DAE1", 1, dash=True)
f.text(VX, y + 8, "视觉：ViT 冻结 + 预处理逐位一致", 12, "start", "bold")
f.rect(VX, y + 26, 110, 30, "#FDEBD3", ORANGE, 1.2, 6)
f.text(VX + 55, y + 46, "Vision Encoder", 10.5, "middle", "bold")
f.arrow(VX + 112, y + 41, VX + 150, y + 41, INK, 1.2)
f.rect(VX + 154, y + 26, 120, 30, "#F3EEE7", "#8B6F47", 1.2, 6)
f.text(VX + 214, y + 46, "全局存储池", 10.5, "middle", "bold")
f.arrow(VX + 214, y + 58, VX + 214, y + 82, INK, 1.2)
f.rect(VX + 154, y + 84, 120, 28, *KIND["idx"], 1.2, 6)
f.text(VX + 214, y + 103, "Trainer 直接读", 10.5, "middle", "bold")
f.text(VX, y + 136, "训练零视觉重算，HBM 不放原图与 ViT 激活", 10.5, "start")
f.text(VX, y + 156, "未命中：编码池当 stage 0 之前的远程阶段", 10, "start", color=MUTED)
f.text(VX, y + 180, "多模态 RL 吞吐 +4.6%（报告）/ +5%–10%（博客）", 10.5, "start", "bold", GREEN)
y = y0 + H7 + 20

y = lineage_panel(f, y, "SYS3", "⑧")
finish(f, y, "SYS3", "账本：长尾 3–120 s，同步共置 bubble > 50%、利用率 < 40%；预测式 P/D 吞吐 +51%（vs 固定）/ +13%（vs 反应式），热切换 5–10 s；"
       "快车道 P90 / P99 staleness −37% / −68%；3T 权重切换 < 10 s（文件系统 > 100 s）；Delta 1%–10%；认领 ≈ 7 s，恢复 < 1 min；"
       "逐位对齐效率比 95.64%；Tree-MSA 760 → 376 token、1.77×；EPLB 训练 +15% / Decode +18%；视觉 +4.6% / +5%–10%。"
       "示意：8 台机器与各段时长、logprob 数值、专家负载与 ΔW 占比")

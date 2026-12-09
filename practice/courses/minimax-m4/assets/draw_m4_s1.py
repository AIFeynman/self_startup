"""S1 训练并行与显存（第 12 课，M4 §3.2–3.2.3）：流水线、ViT 解耦、显存、UltraEP、ViT 三级均衡、MagiSparse。
调度与时序全部用第 12 课 lib/infra_sim.py 的调度器与多流 DAG 仿真现算（时长为示意单位）；课里实测/仿真数字照抄第 12 课结果表。"""
import heapq
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "skills/explain-figure/scripts"))
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(REPO / "practice"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402
import infra_sim as I  # noqa: E402

W, H = 1200, 3392
MB = ["#3F86CC", "#E0893A", "#3E9A5C", "#7C5CC4", "#CC5B83", "#B8941F", "#2AA5A0", "#8B6F47"]
BUB = "#FBE1DE"
GRAYC = "#8A94A6"


def tint(hexc, a):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgb({round(255 - (255 - r) * a)},{round(255 - (255 - g) * a)},{round(255 - (255 - b) * a)})"


f = Fig(W, H, "2.74T 多模态 MoE 怎么切到上千卡上，ViT 和热点专家怎么不拖后腿？",
        "贯穿例子：M4 图 7(a) 的一个训练 step：PP = 4 个流水 rank、每 rank 2 个 chunk（VPP = 2）、8 个 micro-batch；每层 MoE 做 EP 分发/合并，长序列再切 CP")


def blk(x, y, w, h, col, label="", light=False, size=8.5):
    f.rect(x, y, w, h, tint(col, 0.32) if light else col, col, 0.8)
    if label and w >= 7:
        f.text(x + w / 2, y + h / 2 + size * 0.36, label, size, "middle", "bold", INK_ON(light), halo=False)


def INK_ON(light):
    return "#1F2937" if light else "#FFFFFF"


def lane_task(x0, y, sc, t0, t1, h, col, label, light=False, dash=False, size=9):
    w = (t1 - t0) * sc
    f.rect(x0 + t0 * sc, y, w, h, tint(col, 0.3) if light else col, col, 1.0, 2, dash=dash)
    if label:
        f.text(x0 + (t0 + t1) / 2 * sc, y + h / 2 + 3.4, label, size, "middle", "bold", INK_ON(light), halo=False)



def gaps(sim, stream, x0, y, unit):
    """计算流上的空等：红色虚框 + “等”。"""
    busy = sorted(sim["times"][t.name] for t in sim["tasks"] if t.stream == stream)
    cur = 0.0
    for a, b in busy:
        if a > cur + 1e-9:
            f.rect(x0 + cur * unit, y, (a - cur) * unit, 20, BUB, RED, 0.8, 2, dash=True)
            f.text(x0 + (cur + a) / 2 * unit, y + 14, "等", 9.5, "middle", "bold", RED)
        cur = max(cur, b)


def mbl(op):
    return f"{op[0]}{'′' if op[1] else ''}"


# =============================================================== ① 流水线
Y = 96
y = f.section(Y, 690, "① 怎么排：交错把每卡切成 2 个 chunk，气泡 27.3% → 15.8%；combined 再把一个前向和一个反向叠在一起藏通信", "INFRA-02")
RC = [KIND["attn"], KIND["ffn"], KIND["idx"], KIND["purple"]]
f.text(48, y + 16, "怎么切", 13, "start", "bold")
for v in range(8):
    r, c = v % 4, v // 4
    x = 210 + v * 82
    f.rect(x, y + 2, 76, 22, RC[r][0], RC[r][1], 1.3, 4)
    f.text(x + 38, y + 17, f"段 {v + 1} → rank {r}", 10.5, "middle", "bold")
f.arrow(210, y + 34, 210 + 8 * 82 - 6, y + 34, "#9AA3B2", 1.0)
f.text(210, y + 48, "模型沿层切成 8 段，rank r 拿第 r+1 段和第 r+5 段（chunk 0 / chunk 1）；每个 rank 其实是一组卡：组内再 EP 分专家、CP 分序列", 11, color=MUTED)

X0, SC = 250, 720 / 66
sch_t = {"1f1b": {"F": 2, "B": 4, "FB": 6, "F_c": 2, "B_c": 4, "FB_c": 6, "p2p": 0.0},
         "x": {"F": 1, "B": 2, "FB": 3, "F_c": 1, "B_c": 2, "FB_c": 3, "p2p": 0.0}}
rows = [("GPipe", "Huang 2019", "gpipe", "8 前向后才反向：挂 8 份激活"),
        ("1F1B", "Narayanan 2021", "1f1b", "一前一反交替：最多挂 4 份"),
        ("交错 1F1B", "Narayanan 2021（VPP = 2）", "interleaved", "每段减半 → 两头空等减半"),
        ("交错 combined-1F1B", "M4 图 7(a)", "combined", "稳态 F 与 B 配成一块")]
gy = y + 66
for k, (name, who, kind, note) in enumerate(rows):
    res = I.run_pipeline(kind, 4, 2, 8, sch_t["1f1b"] if kind in ("gpipe", "1f1b") else sch_t["x"])
    yy = gy + k * 80
    LH = 20 if kind == "combined" else 14
    m4 = kind == "combined"
    if m4:
        f.rect(40, yy - 10, W - 80, 96, "#FFF7ED", ORANGE, 1.4, 8)
    f.text(48, yy + 14, name, 13, "start", "bold")
    f.text(48, yy + 31, who, 10.5, color=MUTED)
    for s, sg in enumerate(res["seg"]):
        ly = yy + s * LH
        f.rect(X0, ly, res["T"] * SC, LH - 2, BUB, "none")
        f.text(X0 - 6, ly + LH / 2 + 3, f"r{s}", 9, "end", color=MUTED)
        for a, b, op in sg:
            x, w_ = X0 + a * SC, (b - a) * SC
            if op[0] == "FB":
                blk(x, ly, w_, 9, MB[op[1][0]], "", True)
                blk(x, ly + 9, w_, 9, MB[op[2][0]], "", False)
                f.text(x + w_ / 2, ly + 7.6, mbl(op[1]), 8, "middle", "bold", "#1F2937", halo=False)
                f.text(x + w_ / 2, ly + 16.6, mbl(op[2]), 8, "middle", "bold", "#FFFFFF", halo=False)
            else:
                blk(x, ly, w_, LH - 2, MB[op[1]], mbl(op[1:]), op[0] == "F", 8)
    bub = res["bubble"]
    th = I.bubble_theory(4, res["V"], 8)
    f.rect(985, yy + 4, 150 * bub / 0.3, 14, RED, "none", 0, 2)
    f.text(985, yy + 36, f"气泡 {bub:.1%}", 13, "start", "bold", RED)
    f.text(985, yy + 52, f"理论 (P−1)/(V·M+P−1) = {th:.1%}", 10, "start", color=MUTED)
    f.text(48, yy + 48, note, 10.5, "start", "normal", DARK if m4 else MUTED)
    if m4:
        x_end = X0 + res["seg"][0][10][1] * SC
        f.path(f"M{X0} {yy + 82} V {yy + 85} H {x_end} V {yy + 82}", DARK, 1.2)
        f.text((X0 + x_end) / 2, yy + 97, "rank 0 预热 11 个前向（交错 10 个 + 1，凑出第一对 F&B）", 10.5, "middle", "bold", DARK)
ly = gy + 3 * 80 + 120
f.rect(X0, ly, 16, 10, tint(MB[2], 0.32), MB[2], 0.8)
f.text(X0 + 22, ly + 9, "浅 = 前向", 10.5)
f.rect(X0 + 90, ly, 16, 10, MB[2], MB[2], 0.8)
f.text(X0 + 112, ly + 9, "深 = 反向（耗时 ≈ 2× 前向）", 10.5)
f.rect(X0 + 290, ly, 16, 10, BUB, "none")
f.text(X0 + 312, ly + 9, "红底 = 气泡（空等）", 10.5)
f.text(X0 + 440, ly + 9, "颜色 / 数字 = micro-batch 0–7，′ = chunk 1；同一时间刻度", 10.5, color=MUTED)

fy = ly + 30
f.line(50, fy - 8, 1150, fy - 8, "#D5DAE1", 1, dash=True)
f.text(48, fy + 10, "F&B 块内部（M4 图 7b，一层）：mb 6 前向 ∥ mb 1 反向，串行 10 格 → 6 格", 12.5, "start", "bold")
ops = dict(attn_f=1, mlp_f=1, attn_b=2, mlp_b=2, disp=1, comb=1)
NM = {"Attn fwd": ("Attn 前", 6, True), "MLP fwd": ("MLP 前", 6, True), "Dispatch fwd": ("分发 前", 6, True), "Combine fwd": ("合并 前", 6, True),
      "MLP bwd": ("MLP 反", 1, False), "MLP wgrad": ("MLP wgrad", 1, False), "Attn bwd": ("Attn 反", 1, False), "Attn wgrad": ("Attn wgrad", 1, False),
      "Combine bwd": ("合并 反", 1, False), "Dispatch bwd": ("分发 反", 1, False)}
SX, US = 250, 52
ser = I.fb_layer(ops, overlap=False)
comb = I.fb_layer(ops, overlap=True)
for row, (lab, sim, streams) in enumerate([("交错：一条流串行", ser, ["compute"]), ("combined：双流", comb, ["compute", "EP comm"])]):
    by = fy + 26 + row * 58
    f.text(48, by + 15, lab, 12, "start", "bold", RED if row == 0 else GREEN)
    for si, st in enumerate(streams):
        yy_ = by + si * 26
        if len(streams) > 1:
            f.text(SX - 6, yy_ + 15, "计算流" if si == 0 else "EP 通信流", 9.5, "end", color=MUTED)
        for t in sim["tasks"]:
            if t.stream != st:
                continue
            a, b = sim["times"][t.name]
            nm, mbi, lt = NM[t.name]
            iscomm = t.kind == "comm"
            lane_task(SX, yy_, US, a, b, 22, MB[mbi], nm, lt or iscomm, dash=iscomm, size=9.5)
            if row == 0 and iscomm:
                f.text(SX + (a + b) / 2 * US, yy_ + 34, "算力空等", 9, "middle", "bold", RED)
    f.text(SX + sim["makespan"] * US + 10, by + 16, f"{sim['makespan']:g} 格", 13, "start", "bold", RED if row == 0 else GREEN)
f.text(SX, fy + 156, "虚线框 = 通信；计算流按依赖等通信（MLP 反等合并反、MLP 前等分发前）。1 格 = 1 个 MLP 前向（示意）", 10.5, color=MUTED)
RX = 860
pi = {k: I.run_pipeline(k, 4, 2, 8, I.chunk_times(ops, 1, 0.0)) for k in ("interleaved", "combined")}
f.text(RX, fy + 40, "整步（同样示意时长，含通信）", 12, "start", "bold")
f.text(RX, fy + 60, f"交错 {pi['interleaved']['T']:.0f} 格 → combined {pi['combined']['T']:.0f} 格", 12, "start", "bold", GREEN)
f.text(RX, fy + 78, f"计算利用率 {pi['interleaved']['util']:.1%} → {pi['combined']['util']:.1%}", 11.5, "start", "bold", GREEN)
f.text(RX, fy + 104, "第 12 课实测驱动仿真（通信 = 1× 专家前向）：", 11, color=MUTED)
f.text(RX, fy + 121, "202.1 → 154.26 ms，暴露通信 36.1% → 24.6%", 11.5, "start", "bold", DARK)
f.text(RX, fy + 138, "无通信时 combined 与交错气泡相同：收益全在藏通信", 11, "start", color=MUTED)

# =============================================================== ② ViT 解耦
Y = 806
y = f.section(Y, 300, "② ViT 拿出流水线：全 rank 复制、先把整批图编码完，一张 12 ms 的文档不再卡住后面 3 个 rank", "INFRA-01")
ct = {"F": 2, "B": 4, "FB": 6, "F_c": 2, "B_c": 4, "FB_c": 6, "p2p": 0.0}
vf = [2, 2, 2, 12, 2, 2, 2, 2]
ex = {}
for m in range(8):
    ex[("F", m, 0, 0)] = vf[m]
    ex[("B", m, 0, 0)] = 2 * vf[m]
cpl = I.run_pipeline("combined", 4, 2, 8, ct, ex)
dec = I.run_pipeline("combined", 4, 2, 8, ct)
AG = RS = 6.0
vit_share = sum(vf) / 4
pre_c, post_c = AG, RS
pre_d, post_d = max(vit_share, AG), max(vit_share * 3, RS)
T_c = pre_c + cpl["T"] + post_c
T_d = pre_d + dec["T"] + post_d
VX, VS = 250, 720 / T_c
for k, (name, sub, res, pre, post) in enumerate([("耦合：ViT 当第 0 层", "ViT 塞进 rank 0 的 chunk 0", cpl, pre_c, post_c),
                                                  ("M4：解耦", "ViT 在 4 个 rank 上各算 1/4", dec, pre_d, post_d)]):
    yy = y + 14 + k * 92
    f.text(48, yy + 14, name, 13, "start", "bold", RED if k == 0 else GREEN)
    f.text(48, yy + 31, sub, 10.5, color=MUTED)
    for s, sg in enumerate(res["seg"]):
        ly = yy + s * 15
        f.text(VX - 6, ly + 10, f"r{s}", 9, "end", color=MUTED)
        f.rect(VX, ly, (pre + res["T"] + post) * VS, 12, BUB, "none")
        if k == 0:
            lane_task(VX, ly, VS, 0, AG, 12, GRAYC, "AG", True, size=8)
        else:
            lane_task(VX, ly, VS, 0, vit_share, 12, PURPLE, "ViT 前", False, size=8)
            f.rect(VX, ly + 12, AG * VS, 2.5, GRAYC, "none")
        for a, b, op in sg:
            x = VX + (pre + a) * VS
            w_ = (b - a) * VS
            if op[0] == "FB":
                f.rect(x, ly, w_, 6, tint(MB[op[1][0]], 0.32), MB[op[1][0]], 0.5)
                f.rect(x, ly + 6, w_, 6, MB[op[2][0]], MB[op[2][0]], 0.5)
            else:
                f.rect(x, ly, w_, 12, tint(MB[op[1]], 0.32) if op[0] == "F" else MB[op[1]], MB[op[1]], 0.5)
            if k == 0 and s == 0 and op[0] != "FB" and op[2] == 0:
                v = vf[op[1]] * (1 if op[0] == "F" else 2)
                f.rect(x + w_ - v * VS, ly + 1.5, v * VS, 9, PURPLE, "none", 0, 1)
                if op[1] == 3:
                    f.text(x + w_ - v * VS / 2, ly - 3, f"文档 ViT {'前' if op[0] == 'F' else '反'} {v} ms", 9.5, "middle", "bold", PURPLE)
        t2 = pre + res["T"]
        if k == 0:
            lane_task(VX, ly, VS, t2, t2 + RS, 12, GRAYC, "RS", True, size=8)
        else:
            lane_task(VX, ly, VS, t2, t2 + post, 12, PURPLE, "ViT 重算 + 反向", False, size=8)
            f.rect(VX + t2 * VS, ly + 12, RS * VS, 2.5, GRAYC, "none")
    tot = pre + res["T"] + post
    f.text(VX + tot * VS + 8, yy + 26, f"{tot:.0f} ms", 13, "start", "bold", RED if k == 0 else GREEN)
    f.text(VX + tot * VS + 8, yy + 42, f"流水气泡 {res['bubble']:.1%}", 10.5, "start", color=RED if k == 0 else GREEN)
f.text(48, y + 196, "紫 = ViT · 灰 = 参数 all-gather（AG）/ 梯度 reduce（RS）· 细灰线 = 通信在 ViT 底下后台跑", 10.5, color=MUTED)
f.text(48, y + 214, "示意时长：LLM chunk 前 2 / 反 4 ms；8 个 mb 的 ViT 前向 2,2,2,12,2,2,2,2 ms，反向 ×2；AG = RS = 6 ms", 10.5, color=MUTED)
f.text(1150, y + 196, "第 12 课真实图像尺寸：427.65 → 227.08 ms", 11.5, "end", "bold", DARK)
f.text(1150, y + 214, "流水气泡 58.0% → 16.1%", 11.5, "end", "bold", DARK)
f.text(48, y + 234, "代价：多一次 ViT 重算（不存 ViT 激活）；换来 ViT 不均衡不再传染到 LLM 流水", 11, "start", "bold", DARK)

# =============================================================== ③ 显存
Y = 1126
y = f.section(Y, 430, "③ 显存：不 offload 激活（会和 MoE 的 RDMA 抢 PCIe），改选择性重算；MoE 张量用完即释放", "INFRA-03 · INFRA-04")
f.hw(60, y + 6, 150, 96, "hbm", "GPU", "HBM：激活、buffer")
f.hw(420, y + 6, 150, 70, "cpu", "CPU 内存", "")
f.hw(420, y + 108, 150, 60, "net", "网卡 NIC", "")
f.rect(290, y + 40, 60, 40, "#FFFFFF", "#64748B", 1.4, 6)
f.text(320, y + 65, "PCIe", 11, "middle", "bold")
f.pipe(212, y + 50, 78, 10, RED)
f.pipe(212, y + 72, 78, 10, PURPLE)
f.pipe(352, y + 42, 66, 8, RED)
f.curve(352, y + 76, 418, y + 138, -20, PURPLE, 2.2)
f.text(300, y + 24, "激活 offload D2H / H2D", 10.5, "middle", "bold", RED)
f.text(330, y + 160, "MoE 分发/合并 RDMA", 10.5, "middle", "bold", PURPLE)
f.text(250, y + 100, "✗ 抢同一段 PCIe", 11.5, "middle", "bold", RED)
f.text(250, y + 116, "和主机内存带宽", 10.5, "middle", color=RED)
f.text(60, y + 196, "反向要用的激活（第 12 课冒烟实测）", 12.5, "start", "bold")
for k, (lab, v, extra, col) in enumerate([("全量保存", 4.9, "+0 计算", GRAYC), ("选择性重算（M4）", 1.7, "只重算 softmax / 激活", GREEN),
                                          ("全量重算", 0.3, "≈ +33% 计算", ORANGE)]):
    yy = y + 210 + k * 34
    f.text(200, yy + 15, lab, 11.5, "end", "bold", col if k == 1 else "#1F2937")
    f.rect(210, yy + 2, 40 * v, 18, col, "none", 0, 3)
    f.text(214 + 40 * v, yy + 15, f"{v} MiB", 11, "start", "bold", col)
    f.text(470, yy + 15, extra, 10.5, color=MUTED)
f.text(60, y + 326, "前人：Chen 2016 全量重算 / Korthikanti 2023 选择性重算；M4 选后者，且不走 host 拷贝", 10.5, color=MUTED)
f.verdict(60, y + 350, True, "选择性重算：省 65% 激活，不碰 PCIe，只多几个百分点计算", 11.5)

LX, LW = 640, 500
f.line(610, y + 4, 610, y + 360, "#D5DAE1", 1, dash=True)
f.text(LX, y + 14, "一层 MoE 的张量什么时候能扔（示意）", 12.5, "start", "bold")
TP = {"fwd": LX + 120, "mid": LX + 300, "bwd": LX + 380, "end": LX + LW}
f.text(TP["fwd"] + 80, y + 34, "本层前向", 10, "middle", color=MUTED)
f.text((TP["mid"] + TP["bwd"]) / 2, y + 34, "其他层…", 10, "middle", color=MUTED)
f.text((TP["bwd"] + TP["end"]) / 2, y + 34, "本层反向", 10, "middle", color=MUTED)
tens = [("分发发送 buffer", 125, 150, BLUE), ("MoE 激活", 140, 420, ORANGE), ("FC1 输出（2f 维）", 160, 440, ORANGE),
        ("合并接收 buffer", 190, 215, BLUE), ("置换梯度", 400, 440, PURPLE)]
for k, (nm, a, last, col) in enumerate(tens):
    yy = y + 46 + k * 24
    a_, l_ = LX + a, LX + last
    f.text(LX + 112, yy + 12, nm, 10.5, "end", "bold")
    f.rect(a_, yy + 2, l_ - a_, 12, col, "none", 0, 2)
    f.rect(l_, yy + 2, TP["end"] - l_, 12, tint(RED, 0.18), RED, 0.8, 2, dash=True)
    f.text(l_ + 2, yy + 12, "✂", 10, "start", "bold", GREEN)
f.text(LX, y + 182, "实色 = 真正被用的时间；红虚框 = 默认要等本层反向结束才释放（白占）；✂ = M4 在最后一次使用后立刻释放", 10, color=MUTED)
f.text(LX, y + 206, "第 12 课手写 MoE MLP：峰值 6.4 MiB → 4.1 MiB", 12, "start", "bold", GREEN)
Tk, kk, dd = 8192, 4, 1024
buf = Tk * kk * dd * 2 / 2 ** 20
f.text(LX, y + 232, f"放大到真实规模：T = {Tk:,} · k = {kk} · d = {dd:,}，BF16 一份 buffer = {buf:.0f} MiB", 11.5, "start", "bold")
for k in range(10):
    for j in range(12):
        f.rect(LX + j * 9, y + 246 + k * 6, 8, 5, tint(RED, 0.5), "none")
f.text(LX + 118, y + 262, f"每层 3 份 × 4 层 = {buf * 12:.0f} MiB / micro-batch", 11, "start", "bold", RED)
f.text(LX + 118, y + 280, f"预热挂 10 份 micro-batch → {buf * 120 / 1024:.1f} GiB 白占", 11, "start", "bold", RED)
f.text(LX + 118, y + 298, "（每格 64 MiB，10 行 = 10 个 micro-batch）", 10, color=MUTED)
f.text(LX, y + 330, "冷却阶段 host 提交前瞻：", 11.5, "start", "bold")
for j in range(11):
    f.rect(LX + 160 + j * 14, y + 320, 11, 12, tint(RED, 0.6), RED, 0.6)
f.text(LX + 160 + 11 * 14 + 6, y + 330, "不限：挂起 11 个接收 buffer", 10.5, "start", "bold", RED)
f.rect(LX + 160, y + 342, 11, 12, tint(GREEN, 0.6), GREEN, 0.6)
f.text(LX + 178, y + 352, "按流水接收依赖限 1：只挂 1 个（第 12 课）", 10.5, "start", "bold", GREEN)

# =============================================================== ④ UltraEP
Y = 1576
y = f.section(Y, 510, "④ UltraEP：每层每个 micro-batch 按真实负载复制热点专家，max/mean 1.6 → 1.2；副本搬运交给拷贝引擎", "INFRA-05 · INFRA-06")
load = [300, 100, 100, 100, 100, 100, 100, 100]
EC = [ORANGE] + ["#9DB4CF"] * 7


def place(reps):
    """reps: {专家: [额外副本所在 rank]}。专家 e 的主副本在 rank e//2，负载在各副本间平分。返回每 rank 的 [(专家, 负载, 是否副本)]。"""
    out = [[] for _ in range(4)]
    for e, l in enumerate(load):
        holders = [e // 2] + reps.get(e, [])
        for i, r in enumerate(holders):
            out[r].append((e, l / len(holders), i > 0))
    return out


groups = [("不复制", "", place({})), ("EPLB：按历史复制", "DeepSeek-V3：历史上 e5 最热", place({5: [3]})),
          ("UltraEP：按这一批复制", "M4：e0 此刻最热 → 加 2 份", place({0: [1, 2]}))]
GX0, GSC = 60, 0.3
for g, (name, sub, pl) in enumerate(groups):
    gx = GX0 + g * 180
    base = y + 196
    tots = [sum(l for _, l, _ in r) for r in pl]
    mm = max(tots) / (sum(tots) / 4)
    f.text(gx, y + 14, name, 12, "start", "bold", GREEN if g == 2 else "#1F2937")
    f.text(gx, y + 30, sub, 9.5, color=MUTED)
    for r, items in enumerate(pl):
        bx = gx + r * 38
        yy = base
        for e, l, rep in sorted(items, key=lambda t: t[2]):
            h = l * GSC
            yy -= h
            f.rect(bx, yy, 28, h, "#FFFFFF" if rep else EC[e], EC[e], 1.4 if rep else 0.6)
            if h >= 12:
                f.text(bx + 14, yy + h / 2 + 4, f"e{e}" + ("副" if rep else ""), 9, "middle", "bold", "#1F2937" if rep or e else "#FFFFFF", halo=False)
        f.text(bx + 14, yy - 4, f"{tots[r]:.0f}", 9.5, "middle", "bold", RED if tots[r] == max(tots) else MUTED)
        f.text(bx + 14, base + 14, f"r{r}", 9.5, "middle", color=MUTED)
    f.line(gx - 4, base - 250 * GSC, gx + 150, base - 250 * GSC, "#4B5563", 1, dash=True)
    f.text(gx + 75, base + 34, f"max/mean = {mm:.1f}", 12.5, "middle", "bold", GREEN if g == 2 else RED)
f.text(60, y + 252, "每 rank 放 2 个专家；这一批负载 e0 = 300，其余各 100（虚线 = 平均 250）；白框 = 副本，token 在副本间平分", 10.5, color=MUTED)
f.text(60, y + 272, "第 12 课用第 07 课真实路由日志：不复制 1.48 → EPLB 1.33 → UltraEP 1.18", 11.5, "start", "bold", DARK)

TX, TU = 640, 44
f.line(612, y + 4, 612, y + 290, "#D5DAE1", 1, dash=True)
f.text(TX, y + 14, "副本数据通路（一层 F&B，1 格 = 1 个 MLP 前向，示意）", 12, "start", "bold")
T = I.Task


def ultra(orig):
    ts = [T("Attn fwd", "compute", 1), T("MLP bwd", "compute", 1, ("Combine bwd",)), T("MLP wgrad", "compute", 1, ("MLP bwd",)),
          T("MLP fwd", "compute", 1, ("Dispatch fwd",) + (() if orig else ("权重",))), T("Attn bwd", "compute", 1, ("Dispatch bwd",)),
          T("Attn wgrad", "compute", 1, ("Attn bwd",)),
          T("Combine bwd", "EP comm", 1, kind="comm"), T("Dispatch fwd", "EP comm", 1, ("Attn fwd",) + (("权重",) if orig else ()), "comm"),
          T("Dispatch bwd", "EP comm", 1, ("MLP bwd",), "comm"), T("Combine fwd", "EP comm", 1, ("MLP fwd",), "comm")]
    if orig:
        ts += [T("权重", "copy", 1.5, ("Attn fwd",), "comm"), T("归约", "compute", 1.5, ("MLP wgrad", "Attn wgrad"))]
    else:
        ts += [T("权重", "copy", 1.5, (), "comm"), T("归约", "copy", 1.5, ("MLP wgrad",), "comm")]
    return I.simulate(ts)


NM2 = dict(NM, **{"权重": ("副本权重", 0, True), "归约": ("副本梯度归约", 0, False)})
for row, (lab, sim) in enumerate([("UltraEP 原设计", ultra(True)), ("M4 改造", ultra(False))]):
    by = y + 34 + row * 118
    f.text(TX, by + 12, lab, 12, "start", "bold", RED if row == 0 else GREEN)
    f.text(TX + 470, by + 12, f"{sim['makespan']:g} 格", 13, "end", "bold", RED if row == 0 else GREEN)
    for si, (st, sn) in enumerate([("compute", "计算(SM)"), ("EP comm", "EP 通信"), ("copy", "拷贝引擎")]):
        yy = by + 20 + si * 26
        f.text(TX + 52, yy + 14, sn, 9.5, "end", color=MUTED)
        for t in sim["tasks"]:
            if t.stream != st:
                continue
            a, b = sim["times"][t.name]
            nm, mbi, lt = NM2[t.name]
            col = GRAYC if t.name in ("权重", "归约") else MB[mbi]
            if t.name == "归约" and st == "compute":
                col = RED
            lane_task(TX + 58, yy, TU, a, b, 20, col, nm, lt or t.kind == "comm", dash=t.kind == "comm", size=8.5)
        if st == "compute":
            gaps(sim, "compute", TX + 58, yy, TU)
    if row == 0:
        a = sim["times"]["Dispatch fwd"][0]
        f.text(TX + 58 + (1 + a) / 2 * TU, by + 60, "等权重", 9.5, "middle", "bold", RED)
        r0, r1 = sim["times"]["归约"]
        f.text(TX + 58 + (r0 + r1) / 2 * TU, by + 86, "下一层前必须归约完、占 SM", 9.5, "middle", "bold", RED)
    else:
        f.text(TX + 58, by + 108, "副本权重：Attn 前向期间就发，只在专家 GEMM（MLP 前）前等", 9.5, "start", "bold", GREEN)
f.text(TX, y + 290, "per-peer release/acquire 确认副本到齐（分发不再是隐式屏障）", 10.5, "start", "bold", DARK)

sy = y + 306
f.line(50, sy - 6, 1150, sy - 6, "#D5DAE1", 1, dash=True)
f.text(48, sy + 12, "副本梯度归约用谁搬：同时在跑的 Attn 反向会不会被拖慢（第 12 课小算例，假设：SM 方案占 20% SM）", 12.5, "start", "bold")
for k, (lab, red, tline, col) in enumerate([("SM kernel 归约", 4, 12.5, RED), ("DMA 拷贝引擎 + 小归约（M4）", 0, 10.4, GREEN)]):
    gx = 60 + k * 560
    yy = sy + 30
    f.text(gx, yy + 12, lab, 12, "start", "bold", col)
    for j in range(20):
        r_, c_ = divmod(j, 10)
        f.rect(gx + c_ * 15, yy + 22 + r_ * 15, 13, 13, RED if j < red else tint(ORANGE, 0.6), "none", 0, 2)
    f.text(gx + 75, yy + 66, "20 个 SM（红 = 被归约占用）", 9.5, "middle", color=MUTED)
    if k == 1:
        f.rect(gx + 160, yy + 24, 50, 26, tint(GRAYC, 0.3), GRAYC, 1.2, 4)
        f.text(gx + 185, yy + 41, "DMA", 10, "middle", "bold")
        f.text(gx + 185, yy + 64, "搬运不占 SM", 9.5, "middle", color=MUTED)
    f.rect(gx + 230, yy + 30, 10 * 14, 16, tint(ORANGE, 0.6), "none", 0, 2)
    f.rect(gx + 230 + 10 * 14, yy + 30, (tline - 10) * 14, 16, col, "none", 0, 2)
    f.text(gx + 236 + tline * 14, yy + 43, f"Attn 反向 10 → {tline:g} ms" if k else "Attn 反向 10 → 12–13 ms", 11, "start", "bold", col)
f.text(60, sy + 128, "原文另 3 处：", 11, "start", "bold")
px_ = 150
for s_ in ["wgrad（含延迟 wgrad）算完才归约", "去掉清 buffer 前的跨 rank 等待：长尾主因", "兼容 DeepEP，热点 rank 显存不再偏高"]:
    px_ = f.pill(px_, sy + 114, s_, GREEN, 10.5) + 14

# =============================================================== ⑤ ViT 三级
alpha = 1e-4
PB, PA, PS = 11000, 5500, 1500


def cost(p):
    return p + alpha * p * p


samples = [("B", [PB]), ("A", [PA] * 3)] + [("s", [PS])] * 6
units = [(lab, p) for lab, ps in samples for p in ps]


def lpt(items, R=4):
    """最小堆 LPT（Graham 1969）：按代价从大到小，每个放到当前最轻的 rank。items = [(标签, 代价, 展开后的块)]。"""
    heap = [(0.0, r) for r in range(R)]
    out = [[] for _ in range(R)]
    for lab, c, parts in sorted(items, key=lambda t: -t[1]):
        l, r = heapq.heappop(heap)
        out[r] += parts
        heapq.heappush(heap, (l + c, r))
    return out


st0 = [[], [], [], []]
for i, (lab, ps) in enumerate(samples):
    st0[i // 2] += [(lab, cost(p)) for p in ps]
st1 = lpt([(lab, sum(cost(p) for p in ps), [(lab, cost(p)) for p in ps]) for lab, ps in samples])
st2 = lpt([(lab, cost(p), [(lab, cost(p))]) for lab, p in units])
half = cost(PB) / 2
st3 = lpt([("B½", half, [("B½", half)])] * 2 + [(lab, cost(p), [(lab, cost(p))]) for lab, p in units[1:]])
MMS = [max(sum(c for _, c in r) for r in st) / (sum(sum(c for _, c in r) for r in st) / 4) for st in (st0, st1, st2, st3)]
Y = 2106
y = f.section(Y, 560, "⑤ ViT 三级均衡：整样本 → 单张图 → 切 token，max/mean " + " → ".join(f"{m:.2f}" for m in MMS), "INFRA-07 · INFRA-08 · INFRA-09")
SCOL = {"A": ORANGE, "B": BLUE, "B½": BLUE, "s": "#C3C9D3"}
stages = [("按 batch 位置绑定", "每 rank 拿连续 2 个样本", st0), ("T1 DP 级", "按估计代价分整样本，只换元数据", st1),
          ("T2 图像级 LPT", "单张图从过载 rank 迁走", st2), ("T3 token 级 ViT-CP", "max/mean > 1.5 才把 B 切 2 份", st3)]
VSC = 180 / 50000
for g, (name, sub, stt) in enumerate(stages):
    gx = 60 + g * 275
    base = y + 236
    tots = [sum(c for _, c in r) for r in stt]
    mm = max(tots) / (sum(tots) / 4)
    f.text(gx, y + 12, name, 12.5, "start", "bold", GREEN if g == 3 else "#1F2937")
    f.text(gx, y + 28, sub, 10, color=MUTED)
    for r, items in enumerate(stt):
        bx = gx + r * 44
        yy = base
        for lab, c in sorted(items, key=lambda t: -t[1]):
            h = c * VSC
            yy -= h
            f.rect(bx, yy, 32, h, SCOL[lab], "#FFFFFF", 0.8)
            if h >= 13 and lab != "s":
                f.text(bx + 16, yy + h / 2 + 4, lab, 9.5, "middle", "bold", "#FFFFFF", halo=False)
        f.text(bx + 16, yy - 4, f"{tots[r] / 1000:.1f}k", 9.5, "middle", "bold", RED if tots[r] == max(tots) else MUTED)
        f.text(bx + 16, base + 13, f"r{r}", 9.5, "middle", color=MUTED)
    mean = sum(tots) / 4
    f.line(gx - 4, base - mean * VSC, gx + 172, base - mean * VSC, "#4B5563", 1, dash=True)
    f.text(gx + 86, base + 32, f"max/mean = {mm:.2f}", 12.5, "middle", "bold", GREEN if mm < 1.5 else RED)
    if g < 3:
        f.arrow(gx + 190, base - 60, gx + 255, base - 60, "#4B5563", 1.4)
f.text(60, y + 290, f"例子：B = 1 张 {PB:,} patch 的文档；A = 1 个样本含 3 张 {PA:,} patch 的图；灰 = 6 张 {PS:,} patch 照片；代价 p + α·p²，α = 10⁻⁴", 10.5, color=MUTED)
f.text(60, y + 306, "T2 后 B 一张图就超过 1.5 倍平均 → 只这一组开 ViT-CP = 2，沿 token 切 transformer 块", 10.5, color=MUTED)

by = y + 330
f.line(50, by - 6, 1150, by - 6, "#D5DAE1", 1, dash=True)
f.text(60, by + 12, "为什么代价取二次（Graham 1969 LPT 的代价模型）", 12, "start", "bold")
for k, (lab, a, b) in enumerate([("线性 p", 1500, 12000), ("p + α·p²", cost(1500), cost(12000))]):
    yy = by + 26 + k * 34
    f.text(130, yy + 12, lab, 11, "end", "bold")
    f.rect(140, yy, a / 26400 * 300, 12, tint(GRAYC, 0.6), "none", 0, 2)
    f.rect(140, yy + 14, b / 26400 * 300, 12, BLUE, "none", 0, 2)
    f.text(146 + b / 26400 * 300, yy + 25, f"文档是照片的 {b / a:.0f}×", 11, "start", "bold", RED if k == 0 else GREEN)
f.text(140, by + 104, "浅 = 1,500 patch 照片，蓝 = 12,000 patch 文档；线性会低估大图", 10, color=MUTED)
f.text(60, by + 126, "第 12 课真实尺寸仿真：按位置 2.26 → DP 级 1.775 → 图像级 线性 1.518 / 二次 1.466", 11, "start", "bold", DARK)
f.text(60, by + 144, "平局固定时最大样本 95% 落在 rank 0，按 step 轮换后 15%", 11, "start", "bold", DARK)

CX = 580
f.text(CX, by + 12, "ViT-CP 何时开（第 12 课）", 12, "start", "bold")
for k, (lab, v, col) in enumerate([("不开", 194.89, RED), ("常开", 161.49, ORANGE), ("按需（45% 的步）", 171.87, GREEN)]):
    yy = by + 26 + k * 24
    f.text(CX + 104, yy + 12, lab, 10.5, "end", "bold")
    f.rect(CX + 110, yy + 1, v * 0.7, 14, col, "none", 0, 2)
    f.text(CX + 114 + v * 0.7, yy + 12, f"{v} ms", 10.5, "start", "bold", col)
f.text(CX, by + 112, "通信便宜时常开最快；K/V 通信放大到 1000× 时常开最慢", 10, color=MUTED)
GX = 900
f.text(GX, by + 12, "切开后梯度要 ÷ CP 度", 12, "start", "bold")
f.text(GX, by + 30, "一个样本 4 个 token 的梯度：", 10, color=MUTED)
f.vec(GX, by + 38, [1, 2, 3, 2], kind="ffn", cell=22)
f.text(GX + 96, by + 54, "均值 2.0", 11, "start", "bold", GREEN)
f.vec(GX, by + 70, [1, 2], kind="idx", cell=22)
f.vec(GX + 56, by + 70, [3, 2], kind="emb", cell=22)
f.text(GX + 112, by + 86, "各按本地 2 个求均值 1.5 + 2.5", 9.5, "start", color=MUTED)
f.text(GX, by + 114, "不缩放 = 4.0（2 倍）✗ · ÷ CP 度 2 = 2.0 ✓", 10.5, "start", "bold", DARK)
f.text(GX, by + 132, "gloo 实测：缩放 |Δ| ≈ 3e-17，不缩放 ≈ 3e-2", 10, color=MUTED)

# =============================================================== ⑥ MagiSparse
Y = 2686
y = f.section(Y, 590, "⑥ 稀疏注意力的 CP：按负载切（max/mean 1.208 → 1.051），通信藏到另一分支的计算后面，KL 反向提前做", "INFRA-10 · INFRA-11")


def wq(i, Bk=16, k=4):
    return -(-(i + 1) // Bk) + min(i + 1, k * Bk)


def seg_load(a, b):
    return sum(wq(i) for i in range(a, b))


SQX, SQW = 60, 480
f.text(SQX, y + 12, "T = 512 个 token、B_{k} = 16、每 query 选 4 块，切给 4 个 rank", 12, "start", "bold")
pts = " ".join(f"{SQX + SQW * i / 512:.1f},{y + 80 - wq(i) * 0.42:.1f}" for i in range(0, 512, 4))
f.path(f"M{pts.replace(' ', ' L')}", GREEN, 1.4)
f.text(SQX + 4, y + 32, "每个 query 的计算量：打分 ⌈(i+1)/16⌉ 块 + 注意力 min(i+1, 64)", 10, "start", color=GREEN)
for k, (lab, cuts, col) in enumerate([("Ring / 按 token 等分（前人）", [0, 128, 256, 384, 512], RED),
                                      ("MagiSparse 按负载切（M4）", [0, 176, 304, 416, 512], GREEN)]):
    yy = y + 92 + k * 82
    f.text(SQX, yy - 4, lab, 11.5, "start", "bold", col)
    loads = [seg_load(cuts[i], cuts[i + 1]) for i in range(4)]
    for r in range(4):
        a, b = SQX + SQW * cuts[r] / 512, SQX + SQW * cuts[r + 1] / 512
        f.rect(a, yy + 2, b - a, 18, [KIND["attn"], KIND["ffn"], KIND["idx"], KIND["purple"]][r][0], "#8A94A6", 0.8)
        f.text((a + b) / 2, yy + 15, f"r{r}: {cuts[r + 1] - cuts[r]} tok", 9.5, "middle", "bold", halo=False)
        bw = loads[r] / 12000 * 76
        f.rect(SQX + r * 120, yy + 26, bw, 10, col, "none", 0, 2)
        f.text(SQX + r * 120 + bw + 3, yy + 35, f"{loads[r]:,}", 9, "start", color=col)
    f.text(SQX + SQW, yy - 4, f"max/mean = {max(loads) / (sum(loads) / 4):.3f}", 11.5, "end", "bold", col)
f.text(SQX, y + 266, "因果 + 稀疏：越靠后的 query 越贵；MagiAttention（Tao 2025）按真实计算量切、不 padding", 10, color=MUTED)

FX, FU = 620, 80
f.line(592, y + 4, 592, y + 270, "#D5DAE1", 1, dash=True)
f.text(FX, y + 12, "前向一层：两个分支互相掩护通信（示意，1 格 = 1 次投影）", 12, "start", "bold")
ctrl = I.simulate([T("Index 投影", "c", 0.5), T("Main QKV 投影", "c", 1, ("Index 投影",)), T("index-K 交换", "x", 1, ("Main QKV 投影",), "comm"),
                   T("打分+选块", "c", 1, ("index-K 交换",)), T("main-KV 交换", "x", 1, ("打分+选块", "index-K 交换"), "comm"), T("稀疏注意力", "c", 1, ("main-KV 交换",))])
magi = I.simulate([T("Index 投影", "c", 0.5), T("Main QKV 投影", "c", 1, ("Index 投影",)), T("打分+选块", "c", 1, ("Main QKV 投影", "index-K 交换")),
                   T("稀疏注意力", "c", 1, ("打分+选块", "main-KV 交换")),
                   T("index-K 交换", "x", 1, ("Index 投影",), "comm"), T("main-KV 交换", "x", 1, ("Main QKV 投影",), "comm")])
SHORT = {"Index 投影": "Idx", "Main QKV 投影": "Main 投影", "index-K 交换": "idx-K 交换", "打分+选块": "打分选块",
         "main-KV 交换": "KV 交换", "稀疏注意力": "稀疏注意力"}
for row, (lab, sim) in enumerate([("对照：交换排在计算之间", ctrl), ("MagiSparse", magi)]):
    by = y + 32 + row * 100
    f.text(FX, by + 12, lab, 11.5, "start", "bold", RED if row == 0 else GREEN)
    f.text(FX + 530, by + 12, f"{sim['makespan']:g} 格", 13, "end", "bold", RED if row == 0 else GREEN)
    for si, st in enumerate(["c", "x"]):
        yy = by + 20 + si * 26
        f.text(FX + 52, yy + 14, "计算" if si == 0 else "CP 通信", 9.5, "end", color=MUTED)
        for t in sim["tasks"]:
            if t.stream != st:
                continue
            a, b = sim["times"][t.name]
            iscomm = t.kind == "comm"
            col = GREEN if "dx" in t.name.lower() or "index" in t.name.lower() or "打分" in t.name else ORANGE
            lane_task(FX + 58, yy, FU, a, b, 20, col, SHORT[t.name], iscomm, dash=iscomm, size=9)
        if st == "c":
            gaps(sim, "c", FX + 58, yy, FU)
f.text(FX, y + 248, "第 12 课多流仿真：前向 18.513 ms（暴露 4.911）→ 13.602 ms（暴露 0）", 11, "start", "bold", DARK)
f.text(FX, y + 266, "绿 = Index 分支 · 橙 = Main 分支 · 虚框 = 通信", 10, color=MUTED)

ky = y + 290
f.line(50, ky - 8, 1150, ky - 8, "#D5DAE1", 1, dash=True)
f.text(48, ky + 10, "KL 反向预取：KL 只依赖前向张量和存下的统计量，不必等 MoE 分发反向（MoE 分发反向 = 2 格，KV 交换 = 1 格，示意）", 12.5, "start", "bold")


def kl(pref):
    if pref:
        c = [T("QKV 重算", "c", 0.5), T("Idx 重算", "c", 0.5, ("QKV 重算",)), T("MLP 前向", "c", 1, ("Idx 重算",)),
             T("稀疏重算", "c", 0.5, ("MLP 前向", "KV 交换", "Idx 交换")), T("KL 反向", "c", 0.5, ("稀疏重算",)),
             T("输出投影反", "c", 0.5, ("KL 反向", "MoE 分发反")), T("稀疏反向", "c", 0.5, ("输出投影反",)),
             T("投影反向", "c", 1, ("稀疏反向",)),
             T("KV 交换", "x", 1, ("QKV 重算",), "comm"), T("Idx 交换", "x", 0.5, ("Idx 重算", "KV 交换"), "comm"),
             T("dK 归约", "x", 0.5, ("KL 反向", "Idx 交换"), "comm"), T("dKV 归约", "x", 0.5, ("稀疏反向", "dK 归约"), "comm")]
    else:
        c = [T("MLP 前向", "c", 1), T("QKV 重算", "c", 0.5, ("MLP 前向", "MoE 分发反")), T("Idx 重算", "c", 0.5, ("QKV 重算",)),
             T("稀疏重算", "c", 0.5, ("Idx 重算", "KV 交换", "Idx 交换")), T("输出投影反", "c", 0.5, ("稀疏重算",)),
             T("稀疏反向", "c", 0.5, ("输出投影反",)), T("KL 反向", "c", 0.5, ("稀疏反向",)), T("投影反向", "c", 1, ("KL 反向",)),
             T("KV 交换", "x", 1, ("QKV 重算",), "comm"), T("Idx 交换", "x", 0.5, ("Idx 重算", "KV 交换"), "comm"),
             T("dKV 归约", "x", 0.5, ("稀疏反向", "Idx 交换"), "comm"), T("dK 归约", "x", 0.5, ("KL 反向", "dKV 归约"), "comm")]
    return I.simulate(c + [T("MoE 分发反", "m", 2, (), "comm")])


KU = 110
for row, (lab, sim) in enumerate([("不预取", kl(False)), ("KL 预取（M4）", kl(True))]):
    by = ky + 24 + row * 98
    f.text(48, by + 12, lab, 12, "start", "bold", RED if row == 0 else GREEN)
    ex_ = I.exposed(sim, "c")
    f.text(48, by + 30, f"{sim['makespan']:g} 格", 13, "start", "bold", RED if row == 0 else GREEN)
    f.text(48, by + 48, f"计算流空等 {ex_:g} 格", 10.5, "start", "bold", RED if ex_ else GREEN)
    for si, (st, sn) in enumerate([("c", "计算"), ("x", "CP 通信"), ("m", "MoE 通信")]):
        yy = by + si * 26
        f.text(200, yy + 14, sn, 9.5, "end", color=MUTED)
        for t in sim["tasks"]:
            if t.stream != st:
                continue
            a, b = sim["times"][t.name]
            iscomm = t.kind == "comm"
            col = PURPLE if "MoE" in t.name or "MLP" in t.name else (GREEN if "Idx" in t.name or "KL" in t.name or "dK " in t.name else ORANGE)
            lane_task(206, yy, KU, a, b, 20, col, t.name, iscomm, dash=iscomm, size=9)
    gaps(sim, "c", 206, by, KU)
f.text(48, ky + 222, "第 12 课多流仿真：不预取 19.579 ms（计算流暴露 0.712）→ 预取 18.867 ms（暴露 0）；原文图 10 时长为示意", 11, "start", "bold", DARK)

# =============================================================== 账本
LY = 3296
f.box(30, LY, W - 60, 86, "gray", 10)
f.text(48, LY + 26, "账本", 14, "start", "bold")
f.text(48, LY + 50, "PP = 4 · VPP = 2 · M = 8：气泡 27.3% → 15.8%，rank 0 预热 11 个前向 · ViT 全 rank 复制 + 重算 · 选择性重算 4.9 → 1.7 MiB · 用完即释放 6.4 → 4.1 MiB", 11.5)
f.text(48, LY + 72, "UltraEP 1.48 → 1.18（真实路由）· ViT 三级阈值 max/mean > 1.5，代价 p + α·p² · MagiSparse 1.208 → 1.051 · 未标“第 12 课”的时长均为示意单位", 11.5)

f.save(HERE / "m4-s1.svg")

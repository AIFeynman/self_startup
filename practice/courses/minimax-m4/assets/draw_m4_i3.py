"""I3 MFlashKV（上）（第 14、27 课）：为什么只要 HBM–SSD 两层、SSD 小随机读的代价、瓶颈移到 indexer、前瞻必须训练、索引压缩 14.2×、两阶段续训。
论文数字来自 spec/points.json（MFK-01~05、08~12）与 MFlashKV 论文表 1/4/5/6；能算的（容量、成本、字节、池化例子）在脚本里算。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

GiB, L68 = 2 ** 30, 68
SESS_GB = 5.48
cap_lo, cap_hi = 1700 * SESS_GB / 1000, 4000 * SESS_GB / 1000
price = {"HBM": (220, 220), "DRAM": (10, 34), "SSD": (1.25, 1.25)}
cost = {k: (lo * cap_hi * 1000, hi * cap_hi * 1000) for k, (lo, hi) in price.items()}
idx_1m = lambda b: 2 ** 20 * b * L68 / GiB
kv_1m = 2 ** 20 * 256 * L68 / GiB
main16k = 16384 * 256 * L68 / GiB
idx64k, idx1m = 65536 * 72 * L68 / GiB, idx_1m(72)
s_dot = [0.1, 0.2, 3.0, 0.1]
w_soft = [0.04, 0.05, 0.87, 0.04]
avg_pool, soft_pool = sum(s_dot) / 4, sum(a * b for a, b in zip(w_soft, s_dot))

f = Fig(1200, 4000, "MFlashKV（上）：agent 会话的 KV 为什么只能放 SSD，放上去以后瓶颈去了哪",
        "例子：DeepSWE 中位会话 5.48 GB · M4 68 层、1M token 历史 = 65,536 个 16-token 块 · 每步每层选 128 块（2,048 token）")


def poly(pts, color, sw=1.6, dash=False):
    d = ' stroke-dasharray="5 3"' if dash else ""
    f.out.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{color}" stroke-width="{sw}"{d}/>')


def blk(x, y, w, h, kind, name, size=11, sub=""):
    f.box(x, y, w, h, kind, 4, sw=1.2)
    f.text(x + w / 2, y + h / 2 + (0 if sub else 4), name, size, "middle", "bold")
    if sub:
        f.text(x + w / 2, y + h / 2 + 14, sub, 9.5, "middle", color=MUTED)


# ================= ① 怎么做 =================
Y = 96
y = f.section(Y, 620, "① 怎么做：完整 KV 在 SSD，索引常驻 HBM；提前两层选好块，在 1.5 层的窗口里读回来", "MFK-05 · MFK-10 · MFK-09")
f.hw(60, y + 10, 330, 150, "hbm", "HBM（每请求）", "唯一的缓存层，不要 host DRAM")
f.rect(76, y + 66, 298, 26, KIND["idx"][0], KIND["idx"][1], 1.2, 4)
f.text(84, y + 84, f"压缩索引：18 B/token/层 → 1M 时 {idx_1m(18):.2f} GiB，常驻", 10.5, "start", "bold", GREEN)
for i in range(16):
    hot = i in (0, 15)
    f.rect(76 + i * 18.6, y + 102, 16, 22, "#1F6B3A" if hot else ("#F59E42" if i % 3 == 1 else "#FDEBD3"), ORANGE, 0.6, 2)
f.text(76, y + 142, "KV 槽：sink/local 钉住（深绿）+ 选中块（橙），每槽 4 KiB", 10, "start", color=MUTED)
f.hw(60, y + 206, 330, 120, "ssd", "池化 SSD（远端 NVMe）", "完整 KV 历史，一块都不丢")
for i in range(48):
    r_, c_ = divmod(i, 24)
    f.rect(76 + c_ * 12.2, y + 266 + r_ * 14, 10.6, 12, "#E8DCCB", "#8B6F47", 0.4, 1)
f.text(76, y + 314, f"1M × 256 B × 68 层 = {kv_1m:.0f} GiB / 请求", 10.5, "start", "bold", "#8B6F47")
f.arrow(250, y + 204, 250, y + 164, ORANGE, 2)
f.text(262, y + 189, "缺失块：1 块 = 1 次 4 KiB 读", 11, "start", "bold", DARK)
TL = 470
f.text(TL, y + 14, "一层 decode 的时间线（第 ℓ 层的块从哪来）", 12.5, "start", "bold")
U = 0.34
lanes = [("主路径", y + 30), ("侧流 indexer", y + 96), ("SSD 读", y + 156)]
for nm, ly in lanes:
    f.text(TL, ly + 22, nm, 11, "start", "bold", {"主路径": "#1F2937", "侧流 indexer": GREEN, "SSD 读": DARK}[nm])
X0 = TL + 84
segs = [("ℓ−2 注意力", 300, "attn"), ("ℓ−2 MoE", 380, "purple"), ("ℓ−1 注意力", 300, "attn"), ("ℓ−1 MoE", 380, "purple"), ("ℓ 注意力", 300, "attn")]
x = X0
pos = {}
for nm, us, kind in segs:
    w = us * U
    blk(x, y + 30, w - 2, 34, kind, nm, 10.5)
    pos[nm] = (x, x + w)
    x += w
a0 = pos["ℓ−2 MoE"][0]
f.line(a0, y + 26, a0, y + 210, RED, 1.4, dash=True)
f.text(a0 + 4, y + 220, "x^{pre}_{ℓ−2} 就绪", 10.5, "start", "bold", RED)
blk(a0 + 4, y + 96, 300 * U, 34, "idx", "选块 T^{sel}", 10.5)
b0 = pos["ℓ−1 注意力"][0]
blk(b0 + 4, y + 156, 560 * U, 34, "attn", "读缺失块 T^{fetch}", 10.5)
f.arrow(a0 + 4 + 300 * U, y + 113, b0 + 4, y + 170, GREEN, 1.3)
e0 = pos["ℓ 注意力"][0]
f.arrow(b0 + 4 + 560 * U, y + 173, e0 + 8, y + 66, DARK, 1.4)
f.line(a0, y + 234, e0, y + 234, "#4B5563", 1.2)
f.line(a0, y + 228, a0, y + 240, "#4B5563", 1.2)
f.line(e0, y + 228, e0, y + 240, "#4B5563", 1.2)
f.text((a0 + e0) / 2, y + 252, "窗口 A_{ℓ} = T^{MoE}_{ℓ−2} + T^{layer}_{ℓ−1}（≈ 1.5 层）", 11.5, "middle", "bold")
f.text((a0 + e0) / 2, y + 272, "不拖注意力：T^{sel} + T^{fetch} ≤ A_{ℓ}；晚到只会让注意力等，不会丢块", 10.5, "middle", color=MUTED)
f.text(TL, y + 300, "块长 ∝ 时间（示意）；一层 decode ≈ 812 µs（论文）", 10, "start", color=MUTED)

ty = y + 360
f.line(50, ty - 14, 1150, ty - 14, "#D5DAE1", 1, dash=True)
f.text(50, ty + 4, "数值例子：一个 query 在第 ℓ 层走一遍", 12.5, "start", "bold")
steps = [("65,536 块", "1M 历史 / 16", "gray"), ("打分 + TopK", "H_{I} 16 头 · d 128 · max 无 exp", "idx"),
         ("128 块", "= 2,048 token", "attn"), ("命中 HBM / 缺失", "缺失的一批门铃", "attn"), ("注意力直接用", "不再二次选择", "attn")]
for i, (a, b, kind) in enumerate(steps):
    bx = 60 + i * 222
    blk(bx, ty + 22, 176, 40, kind, a, 11.5, b)
    if i < 4:
        f.arrow(bx + 178, ty + 42, bx + 220, ty + 42, "#4B5563", 1.3)
for i in range(64):
    r_, c_ = divmod(i, 32)
    miss = i % 7 == 3
    f.rect(726 + c_ * 12.5 - 60 + 0 * r_, ty + 84 + r_ * 13, 11, 11, "#F59E42" if miss else "#B7E1C2", RED if miss else GREEN, 0.6 if not miss else 1.2, 1)
f.text(666, ty + 126, "128 块里画 64 个：绿 = 已在 HBM，橙红 = 要从 SSD 读（命中率为示意）", 10, "start", color=MUTED)
f.text(60, ty + 98, "每块：16 token × 256 B（FP8 c_{j}）", 11, "start", "bold")
f.rect(60, ty + 108, 256, 18, "#FDEBD3", ORANGE, 1)
f.rect(60, ty + 108, 64, 18, ORANGE, "none")
f.text(92, ty + 121, "64 RoPE", 9.5, "middle", "bold", "#fff", halo=False)
f.text(190, ty + 121, "192 维：直接当 value", 9.5, "middle", "bold")
f.text(330, ty + 121, "= 4,096 B = 1 页 = 1 槽", 11, "start", "bold", DARK)
f.text(60, ty + 146, "128 个 query 头共享同一份存储向量：装入片上一次，128 头复用", 10.5, "start", color=MUTED)
f.verdict(60, ty + 176, True, "预取的就是要用的：选块只做一次，关键路径上没有纠正读", 12)

# ================= ② 容量账 =================
Y = Y + 620 + 20
y = f.section(Y, 350, "② 容量账：几千个暂停会话要 9.4–21.9 TB，是 4 TB DRAM 的 2.4–5.5 倍", "MFK-01")
f.text(60, y + 8, "Little 定律：同时挂着的会话 N = 到达率 λ × 平均存活 W（含等工具）→ 两节点 1,700–4,000 个", 12, "start", "bold")
TBX, TBS = 200, 30
for i, (lab, tb) in enumerate([("1,700 会话", cap_lo), ("4,000 会话", cap_hi)]):
    yy = y + 32 + i * 44
    f.text(TBX - 10, yy + 20, lab, 12, "end", "bold")
    f.rect(TBX, yy, tb * TBS, 28, "#F59E42", ORANGE, 1, 3)
    for k in range(1, int(tb / SESS_GB * 1000) // 250 + 1):
        xx = TBX + k * 250 * SESS_GB / 1000 * TBS
        if xx < TBX + tb * TBS:
            f.line(xx, yy, xx, yy + 28, "#fff", 0.6)
    f.text(TBX + tb * TBS + 8, yy + 20, f"× 5.48 GB = {tb:.1f} TB（{tb / 4:.1f}× DRAM）" if i else f"× 5.48 GB ≈ {tb:.1f} TB（论文 9.4 TB，2.4×）", 12, "start", "bold", RED)
f.rect(TBX, y + 26, 4 * TBS, 92, "none", BLUE, 2, 3, dash=True)
f.text(TBX + 4 * TBS / 2, y + 132, "host DRAM 4 TB", 11, "middle", "bold", BLUE)
f.text(TBX, y + 150, "白线 = 每 250 个会话；论文：9.4–21.9 TB（取整差异），中位数口径是保守的", 10, "start", color=MUTED)
f.text(60, y + 182, f"把 {cap_hi:.1f} TB 放在哪：单价（论文图 1）× 容量，对数轴", 12, "start", "bold")
CX0 = 200
lg = lambda v: (math.log10(v) - 4) * 150
for i, (k, col) in enumerate([("HBM", PURPLE), ("DRAM", BLUE), ("SSD", GREEN)]):
    yy = y + 196 + i * 30
    lo, hi = cost[k]
    f.text(CX0 - 10, yy + 15, f"{k} ${price[k][0]:g}{'–' + str(price[k][1]) if price[k][0] != price[k][1] else ''}/GB", 11, "end", "bold")
    f.rect(CX0, yy + 2, lg(lo), 18, col, "none", 0, 3)
    if hi > lo:
        f.rect(CX0 + lg(lo), yy + 2, lg(hi) - lg(lo), 18, col, col, 0.8, 3, op=0.35)
    f.text(CX0 + lg(hi) + 8, yy + 16, (f"${lo / 1e6:.1f}M" if lo >= 1e6 else f"${lo / 1e3:,.0f}K") + (f"–{hi / 1e3:,.0f}K" if hi > lo else ""), 11.5, "start", "bold", col)
for v, lab in ((1e4, "$10K"), (1e5, "$100K"), (1e6, "$1M")):
    f.text(CX0 + lg(v), y + 290, lab, 9.5, "middle", color=MUTED)
    f.line(CX0 + lg(v), y + 194, CX0 + lg(v), y + 280, "#E3E6EB")
RX2 = 820
f.text(RX2, y + 182, "结论：DRAM 不是全量层", 12, "start", "bold")
f.chain(RX2, y + 196, ["DRAM 每字节 ≈ 22× SSD", "装不下全量"], RED, gap=16, size=10.5)
f.chain(RX2, y + 236, ["只留 HBM–SSD 两层", "存储端只暴露 NVMe 队列"], GREEN, gap=16, size=10.5)

# ================= ③ SSD 读的代价 =================
Y = Y + 350 + 20
y = f.section(Y, 520, "③ SSD 读的代价：远端单读翻倍、逐个读 16 块就吃掉一整层；批量提交 + 一块一页才用得起", "MFK-02 · MFK-10")
f.text(60, y + 8, "4 KiB 读的 P50（论文表 1）", 12, "start", "bold")
f.timebar(40, y + 20, [("本地 fio QD1", 32.3, "#8B6F47"), ("远端单读", 65.6, ORANGE), ("远端 64 块一批", 137.0, GREEN),
                        ("远端逐个 16 块", 802.1, RED)], scale=0.95, label_w=150)
f.line(190 + 812 * 0.95, y + 16, 190 + 812 * 0.95, y + 136, "#1F2937", 1.2, dash=True)
f.text(190 + 812 * 0.95 - 4, y + 150, "一层 decode 812 µs", 10.5, "end", "bold")
f.text(190 + 137 * 0.95 + 80, y + 90, "← 每块摊到 2.1 µs（单读 50.1 → 2.1）", 11, "start", "bold", GREEN)
yb = y + 176
f.text(60, yb, "读放大：SSD 按页读，一页 4,096 B；选块单位要正好填满一页", 12, "start", "bold")
PW = 4096 / 24
rows3 = [("单 token 条目 256 B", 256, 1, "浪费 93.8%", RED), ("B_{k} = 8（FP8）", 2048, 1, "利用 50%，读次数 256", ORANGE),
         ("B_{k} = 16（FP8，M4）", 4096, 1, "100%，读 128 次", GREEN), ("B_{k} = 32（FP8）", 8192, 2, "8 KiB，读进邻居", ORANGE)]
for i, (lab, used, pages, note, col) in enumerate(rows3):
    yy = yb + 14 + i * 30
    f.text(220, yy + 15, lab, 11, "end", "bold")
    for p in range(pages):
        f.rect(230 + p * (PW + 6), yy, PW, 20, "#FFFFFF", "#8A94A6", 1, 2)
    f.rect(230, yy, min(used, 4096) / 24, 20, col, "none", 0, 2)
    if used > 4096:
        f.rect(230 + PW + 6, yy, PW, 20, "#FBD5B5", ORANGE, 0.8, 2)
        f.text(230 + PW + 6 + PW / 2, yy + 15, "没选中的邻居", 9.5, "middle", "bold", DARK)
    f.text(230 + pages * (PW + 6) + 8, yy + 15, note, 11, "start", "bold", col)
f.text(230, yb + 140, "2 KiB 读 ≈ 4 KiB 读（论文观察 1）：块再小也省不了时间，再大就读进邻居", 10.5, "start", color=MUTED)
RX3 = 790
f.line(RX3 - 18, yb - 12, RX3 - 18, yb + 266, "#D5DAE1", 1, dash=True)
f.text(RX3, yb, "谁来发读：CPU 驱动不涨，GPU 发起能涨", 12, "start", "bold")
f.text(RX3, yb + 26, "CPU 驱动 fio，8 盘", 11, "start", "bold", RED)
for i, (jobs, cores, miops) in enumerate([("4 作业", 27.8, 20.6), ("8 作业", 42.4, 20.6)]):
    yy = yb + 36 + i * 26
    f.text(RX3 + 56, yy + 14, jobs, 10.5, "end")
    f.rect(RX3 + 62, yy, cores * 4, 18, "#F4A3A0", "none", 0, 3)
    f.text(RX3 + 66 + cores * 4, yy + 14, f"{cores} 核 → {miops} MIOPS", 10.5, "start", "bold", RED)
f.text(RX3, yb + 112, "GPU 发起：单作业 28.2 MIOPS，随盘数近线性", 11, "start", "bold", GREEN)
f.text(RX3, yb + 140, "BaM 锁步：线程提交后原地自旋等 CQ", 11, "start", "bold", RED)
for c in range(12):
    spin = c < 5
    f.rect(RX3 + c * 26, yb + 150, 22, 22, "#F4A3A0" if spin else "#DCEBFA", RED if spin else BLUE, 0.8, 3)
    f.text(RX3 + c * 26 + 11, yb + 166, "转" if spin else "算", 9.5, "middle", "bold", RED if spin else BLUE)
f.text(RX3, yb + 190, "整个读的时间里占着 SM（5/12 为示意）", 10, "start", color=MUTED)
f.text(RX3, yb + 220, "M4：issue 后立刻回去算，读完再收", 11, "start", "bold", GREEN)
for c in range(12):
    f.rect(RX3 + c * 26, yb + 230, 22, 22, "#DCEBFA", BLUE, 0.8, 3)
    f.text(RX3 + c * 26 + 11, yb + 246, "算", 9.5, "middle", "bold", BLUE)
f.text(60, yb + 176, "M4 的选择：", 11.5, "start", "bold")
f.chain(150, yb + 164, ["1 选中块 = 1 次对齐 4 KiB 读 = 1 个 HBM 槽", "一层缺失一次门铃", "sink/local 钉在 HBM"], GREEN, gap=14, size=10.5)
f.text(60, yb + 220, "sink、local（含未写满的尾块）不会缺失；只有选中的历史块可能要读", 10.5, "start", color=MUTED)
f.text(60, yb + 244, "单位小不损复用：稀疏 kernel 把块流过片上存储，128 个头复用每个装入的块", 10.5, "start", color=MUTED)

# ================= ④ indexer 成了瓶颈 =================
Y = Y + 520 + 20
y = f.section(Y, 360, "④ 注意力稀疏了，瓶颈移到 indexer：它仍要扫全部历史，1M、batch 128 时占每层 63%", "MFK-03")
f.text(60, y + 8, "每层 decode 时间构成（论文图 4）：indexer O(L) 扫描随历史和 batch 线性涨，注意力只看 k 块", 12, "start", "bold")
groups4 = [("1M · batch 2", 16), ("1M · batch 64", 56), ("1M · batch 128", 63), ("batch 64 · 64K 历史", 14),
           ("16K 追加 prefill · 64K", 17), ("16K 追加 prefill · 1M", 66)]
for i, (lab, pct) in enumerate(groups4):
    yy = y + 26 + i * 30
    f.text(240, yy + 15, lab, 11, "end", "bold")
    f.stacked(250, yy, 400, 20, [(pct, GREEN, "indexer"), (100 - pct, "#B8C0CC", "注意力 + MoE")])
    f.text(660, yy + 15, f"{pct}%", 12, "start", "bold", GREEN)
f.text(250, y + 214, "绿 = indexer 打分 + TopK；灰 = 稀疏注意力 + MoE（小 batch 下读权重为主，几乎不随 batch 变）", 10, "start", color=MUTED)
f.text(250, y + 236, "扫描比 MoE 块还长，重叠时还和专家计算抢同一批计算单元", 10.5, "start", "bold", RED)
RX4 = 740
f.line(RX4 - 18, y + 30, RX4 - 18, y + 290, "#D5DAE1", 1, dash=True)
f.text(RX4, y + 36, "主 KV 卸载后，HBM 里最大的是索引（每请求）", 12, "start", "bold")
for i, (lab, idx) in enumerate([("64K 历史", idx64k), ("1M 历史", idx1m)]):
    yy = y + 56 + i * 54
    f.text(RX4, yy + 14, lab, 11, "start", "bold")
    sc = 55
    f.rect(RX4 + 70, yy, main16k * sc, 22, ORANGE, "none", 0, 2)
    f.rect(RX4 + 70 + main16k * sc, yy, idx * sc, 22, GREEN, "none", 0, 2)
    f.text(RX4 + 74 + (main16k + idx) * sc, yy + 16, f"{idx / (idx + main16k):.0%}", 11.5, "start", "bold", GREEN)
    f.text(RX4 + 70, yy + 38, f"主 KV {main16k:.2f} + 索引 {idx:.2f} GiB", 10, "start", color=MUTED)
f.text(RX4, y + 188, "橙 = 主 KV（16K token 缓存，固定）；绿 = FP4 索引 72 B/token/层", 10, "start", color=MUTED)
f.text(RX4, y + 214, "论文：0.30 → 4.78 GiB，占 53%–95%", 11.5, "start", "bold", DARK)
f.text(RX4, y + 240, "FP16 索引 256 B，1M 时就是 17 GiB：和全量 KV 一样大", 10.5, "start", color=MUTED)
f.chain(60, y + 268, ["indexer 挪出关键路径（⑤ 前瞻）", "扫描长度和字节再压（⑥ 压缩）"], GREEN, gap=18, size=11)

# ================= ⑤ 前瞻必须训练 =================
Y = Y + 360 + 20
y = f.section(Y, 500, "⑤ 提前两层选块必须训练：直接拿早期隐状态去猜，典型层漏 12–18% 的块，MK 81.8 → 70", "MFK-04 · MFK-05")
f.text(60, y + 8, "三种 tap 点（论文观察 3，不训练，按 Janus 的做法喂给第 ℓ 层原 indexer）", 12, "start", "bold")
LX5 = 70
chain5 = [("ℓ−2 注意力", "attn"), ("ℓ−2 MoE", "purple"), ("ℓ−1 注意力", "attn"), ("ℓ−1 MoE", "purple"), ("ℓ 注意力", "attn")]
for i, (nm, kind) in enumerate(chain5):
    blk(LX5 + i * 128, y + 60, 110, 32, kind, nm, 10.5)
    if i < 4:
        f.arrow(LX5 + i * 128 + 110, y + 76, LX5 + i * 128 + 126, y + 76, "#4B5563", 1.1)
taps = [("2-A", LX5 - 8, 18.0, 70.0), ("2-M", LX5 + 128 - 8, 16.0, 70.2), ("1-A", LX5 + 256 - 8, 12.4, 74.8)]
for nm, tx, miss, mk in taps:
    f.line(tx, y + 54, tx, y + 104, RED, 2)
    f.text(tx, y + 48, nm, 11, "middle", "bold", RED)
f.text(LX5 + 4 * 128 + 55, y + 112, "第 ℓ 层 indexer 自选 = 基线", 10, "middle", color=MUTED)
f.text(LX5, y + 128, "漏掉的真实选块（典型层）", 11, "start", "bold")
f.bars(LX5 + 10, y + 140, [12.4, 16.0, 18.0], ["1-A", "2-M", "2-A"], bw=40, gap=26, hmax=70, color="#F4A3A0", fmt="{:.1f}%", vmax=20)
f.text(LX5 + 200, y + 160, "最差层漏 47%–54%", 11, "start", "bold", RED)
f.text(LX5 + 200, y + 180, "早期状态与目标层输入", 10.5, "start", color=MUTED)
f.text(LX5 + 200, y + 198, "余弦 0.85–0.90 以上 → 可以学", 10.5, "start", "bold", GREEN)
f.text(LX5 + 360, y + 128, "不纠正直接用：RULER-32K MK", 11, "start", "bold")
f.bars(LX5 + 370, y + 140, [81.8, 74.8, 70.2, 70.0], ["基线", "1-A", "2-M", "2-A"], bw=40, gap=20, hmax=70, color="#F4A3A0",
       fmt="{:.1f}", vmax=90)
f.out[-1:]  # noqa: B018
f.text(780, y + 40, "Janus（不训练，两遍）", 12, "start", "bold", RED)
f.chain(780, y + 52, ["ℓ−2 处猜一遍预取", "ℓ 处精确重选", "补读漏的块"], RED, gap=14, size=10)
f.text(780, y + 102, "k = 128、漏 16% → 每 query 每层约 20 块纠正读，全在关键路径", 10, "start", color=MUTED)
f.text(780, y + 122, "Janus 在自己模型上召回 > 96%，在 M4 上远不到", 10, "start", color=MUTED)
f.text(780, y + 156, "MFlashKV（训练出 2-M）", 12, "start", "bold", GREEN)
f.chain(780, y + 168, ["只选一次", "预取 = 用到", "纠正读 0"], GREEN, gap=14, size=10)

ty = y + 246
f.line(50, ty - 12, 1150, ty - 12, "#D5DAE1", 1, dash=True)
f.text(60, ty + 6, "训练出来的 2-M lookahead：只有 Index Branch 前移，Main Branch 的 KV 仍由第 ℓ 层自己的输入 x_{ℓ} 算", 12, "start", "bold")
fy = ty + 70
f.rect(60, fy - 30, 20, 60, *KIND["emb"], 1.2)
f.text(70, fy - 38, "x^{pre}_{ℓ−2}", 11, "middle", "bold")
f.text(70, fy + 46, "ℓ−2 层 attention 后、MoE 前", 9.5, "start", color=MUTED)
f.line(84, fy, 140, fy, RED, 2, dash=True)
f.text(112, fy - 8, "✕ sg", 11, "middle", "bold", RED)
blk(142, fy - 20, 110, 40, "norm", "RMSNorm_{ℓ}", 11, "用第 ℓ 层参数")
f.arrow(252, fy, 276, fy)
f.trap(278, fy, 90, 50, 30, "idx", "W^{idx}_{ℓ}")
f.text(323, fy + 42, "第 ℓ 层投影 + RoPE", 9.5, "middle", color=MUTED)
f.arrow(368, fy, 392, fy)
f.matrix(398, fy - 24, 16, 128, "idx", "q^{idx}", "16 头", "d = 128", size=(64, 26))
f.text(476, fy + 4, "·", 16, "middle", "bold")
f.matrix(490, fy - 24, 128, 65536, "idx", "K̄^{idx}_{ℓ}", "128", "压缩 key（⑥）", size=(150, 26))
f.arrow(642, fy - 11, 668, fy - 11)
f.text(655, fy - 18, "max", 9.5, "middle", color=MUTED)
f.cells(672, fy - 18, [0.3, 0.9, 0.2, 2.4, 0.4, 0.3, 1.8, 0.2, 0.3, 2.1, 0.5, 0.2], cw=12, ch=14, color=(62, 154, 92), hot={3, 6, 9})
f.text(744, fy + 14, "块分 s_{b}", 9.5, "middle", color=MUTED)
f.arrow(822, fy - 11, 846, fy - 11)
f.pill(850, fy - 23, "I_{ℓ}：TopK 128 块", GREEN, 11)
f.arrow(990, fy - 11, 1030, fy - 11, GREEN, 1.3)
f.text(1036, fy - 6, "ℓ 层注意力", 11, "start", "bold", DARK)
f.text(1036, fy + 12, "直接消费", 10, "start", color=MUTED)
f.rect(790, fy + 40, 330, 30, *KIND["attn"], 1.2)
f.text(955, fy + 60, "Main Branch：KV 由 x_{ℓ} 自己算，不前移", 11, "middle", "bold")
f.arrow(1080, fy + 40, 1080, fy + 22, DARK, 1.2)
gy = fy + 92
f.path(f"M 744 {fy + 24} V {gy} H 323", GREEN, 1.4)
f.out[-1] = f.out[-1].replace("/>", ' stroke-dasharray="6 4"/>')
f.arrow(323, gy, 323, fy + 50, GREEN, 1.4)
f.text(540, gy + 16, "梯度只到 Index Branch（KL 对齐主干组平均注意力）；RMSNorm_{ℓ}、x^{pre} 都收不到", 10.5, "middle", "bold", GREEN)

# ================= ⑥ 索引压缩 =================
Y = Y + 500 + 20
y = f.section(Y, 480, "⑥ 索引压 14.2×：FP4 + 4× Softmax Pool，每 token 256 → 72 → 18 B，扫描短到 1/4", "MFK-08 · MFK-09")
f.text(60, y + 8, "字节瀑布（每 token 每层，FP16 → FP4 → 4× 池化）", 12, "start", "bold")
wf = [("FP16 索引 key", 256, "128 维 × 2 B", "#B8C0CC"), ("FP4（E2M1 码 + E4M3 scale）", 72, "64 B 码 + 8 个 scale", BLUE),
      ("4× Softmax Pool", 18, "72 B 摊给 4 个 token", GREEN)]
for i, (lab, b, sub, col) in enumerate(wf):
    yy = y + 24 + i * 34
    f.text(260, yy + 15, lab, 11, "end", "bold")
    f.rect(270, yy, b, 22, col, "none", 0, 3)
    f.text(276 + b, yy + 15, f"{b} B", 12, "start", "bold", col if col != "#B8C0CC" else "#4B5563")
    f.text(318 + b, yy + 15, sub, 10, "start", color=MUTED)
f.text(60, y + 140, "每个 16-token 块：", 11.5, "start", "bold")
for i, (lab, b, col) in enumerate([("FP16", 4096, "#B8C0CC"), ("FP4 未池化", 16 * 72, BLUE), ("FP4 + 池化", 288, GREEN)]):
    xx = 190 + i * 190
    hh = 60 * b / 4096
    f.rect(xx, y + 192 - hh, 60, hh, col, "none", 0, 2)
    f.text(xx + 30, y + 206, lab, 10, "middle", color=MUTED)
    f.text(xx + 66, y + 190 - hh / 2 + 4, f"{b:,} B", 11, "start", "bold")
f.text(430, y + 140, f"总共 {4096 / 288:.1f}×（比未池化 FP4 再省 4×）", 13, "start", "bold", GREEN)
f.text(60, y + 236, "每块存 4 个池化 key、保留块边界；活跃会话的完整索引常驻 HBM，选块永远不读 SSD", 10.5, "start", color=MUTED)
RX6 = 700
f.line(RX6 - 18, y + 14, RX6 - 18, y + 250, "#D5DAE1", 1, dash=True)
f.text(RX6, y + 8, "4 个相邻 key 怎么并成 1 个（窗口里只有 1 个高分 key）", 12, "start", "bold")
f.text(RX6, y + 32, "与 query 点积", 10.5, "start", color=MUTED)
f.vec(RX6 + 100, y + 18, s_dot, kind="idx", cell=30, hot={2})
for r_, (nm, w, res, col, who) in enumerate([("AvgPool", [0.25] * 4, avg_pool, RED, "NSA / Qwen3.8-Flash-Next"),
                                             ("Softmax Pool", w_soft, soft_pool, GREEN, "M4：probe q̂ = query 均值")]):
    yy = y + 64 + r_ * 70
    f.text(RX6, yy + 18, nm, 12, "start", "bold", col)
    f.text(RX6, yy + 36, who, 9.5, "start", color=MUTED)
    f.cells(RX6 + 100, yy + 4, w, cw=29, ch=22, color=(62, 154, 92) if r_ else (217, 45, 32), vmax=1.0, hot={2} if r_ else ())
    for j, v in enumerate(w):
        f.text(RX6 + 100 + j * 30 + 15, yy + 20, f"{v:.2f}", 9.5, "middle", "bold")
    f.text(RX6 + 230, yy + 20, f"→ 池化分 {res:.2f}", 12, "start", "bold", col)
f.text(RX6, y + 214, "w_{ij} = softmax_{j}(q̂_{ℓ}·k_{4i+j} / √d)：对准 query 的 key 主导，不被冲淡", 10.5, "start", color=MUTED)
f.text(RX6, y + 236, "decode：新 token 先进钉住的尾块，攒满 4 个再池化追加", 10.5, "start", color=MUTED)
by = y + 270
f.text(60, by, "不训练直接压 4×（RULER-32K，论文表 4）", 12, "start", "bold")
for j, (metric, vals) in enumerate([("MK", [81.8, 28.2, 53.2]), ("VT", [99.1, 60.5, 90.2])]):
    bx = 80 + j * 330
    vv, labels = vals, ["基线", "AvgPool", "Softmax"]
    f.text(bx, by + 24, metric, 11.5, "start", "bold")
    f.bars(bx + 30, by + 30, vv, labels, bw=46, gap=30, hmax=80, color="#9AA3B2", fmt="{:.1f}", vmax=100, hot={1})
f.verdict(720, by + 60, True, "Softmax Pool 不训练也更准：MK 28.2 → 53.2", 12)
f.text(720, by + 86, "但仍低于基线 81.8 → 要续训（⑦）", 11, "start", "bold", DARK)

# ================= ⑦ 两阶段续训 =================
Y = Y + 480 + 20
y = f.section(Y, 510, "⑦ 两阶段续训：先开 2 层前瞻、再开 Softmax Pool，切换时掉点，约 420B token 内恢复", "MFK-11 · MFK-12")
for i, (lab, kind) in enumerate([("中间 checkpoint", "gray"), ("阶段 A：开 2-M lookahead", "idx"), ("阶段 B：再开 4× Softmax Pool", "idx")]):
    blk(60 + i * 280, y + 10, 250, 34, kind, lab, 11)
    if i < 2:
        f.arrow(312 + i * 280, y + 27, 338 + i * 280, y + 27, GREEN, 1.4)
f.text(900, y + 24, "保留优化器状态与学习率计划", 10.5, "start", "bold", GREEN)
f.text(900, y + 42, "LM loss 切换时只差 0.002", 10.5, "start", color=MUTED)
CX7, CY7, CW7, CH7 = 100, y + 80, 440, 200
f.rect(CX7, CY7, CW7, CH7, "#FFFFFF", "#D5DAE1", 1)
yv = lambda v: CY7 + CH7 * (100 - v) / 40
for v in (60, 70, 80, 90, 100):
    f.line(CX7, yv(v), CX7 + CW7, yv(v), "#EEF0F3")
    f.text(CX7 - 4, yv(v) + 4, str(v), 9.5, "end", color=MUTED)
xs = [CX7 + 60, CX7 + CW7 / 2, CX7 + CW7 - 60]
for k, lab in enumerate(["续训前", "刚切换", "恢复后"]):
    f.text(xs[k], CY7 + CH7 + 16, lab, 10.5, "middle", color=MUTED)
for nm, vals, col in [("RULER-128K MK", [98.0, 97.6, 99.8], GREEN), ("RULER-512K avg", [78.5, 70.2, 78.2], BLUE),
                      ("LongBio-512K", [71.7, 64.6, 72.1], PURPLE)]:
    poly([(xs[k], yv(v)) for k, v in enumerate(vals)], col, 2)
    for k, v in enumerate(vals):
        f.dot(xs[k], yv(v), 4, col, col)
        f.text(xs[k] + (14 if k == 2 else 0), yv(v) - 8, f"{v}", 10, "start" if k == 2 else "middle", "bold", col)
    f.text(CX7 + CW7 + 10, yv(vals[2]) + 4, nm, 10.5, "start", "bold", col)
f.text(CX7, CY7 - 10, "论文表 5（MRCR-512K 基本不动：10.5 / 11.0 / 10.8）", 11, "start", "bold")
RX7 = 720
f.text(RX7, y + 80, "梯度只留在 Index Branch", 12, "start", "bold")
blk(RX7, y + 96, 90, 30, "emb", "x^{pre}_{ℓ−2}", 10)
f.text(RX7 + 108, y + 116, "✕", 13, "middle", "bold", RED)
blk(RX7 + 126, y + 96, 90, 30, "norm", "RMSNorm_{ℓ}", 10)
f.text(RX7 + 234, y + 116, "✕", 13, "middle", "bold", RED)
blk(RX7 + 252, y + 96, 150, 30, "idx", "Index Branch + q̂", 10)
f.text(RX7 + 108, y + 142, "detach", 9.5, "middle", color=RED)
f.text(RX7 + 234, y + 142, "不回传", 9.5, "middle", color=RED)
f.text(RX7 + 327, y + 142, "唯一被更新", 9.5, "middle", "bold", GREEN)
f.text(RX7, y + 170, "窗口级 KL：老师把 4 个 token 的概率加起来", 11, "start", "bold")
teach = [0.05, 0.10, 0.30, 0.05, 0.02, 0.03, 0.05, 0.02, 0.08, 0.12, 0.06, 0.04, 0.01, 0.02, 0.03, 0.02]
f.cells(RX7, y + 180, teach, cw=16, ch=16, color=(224, 137, 58), vmax=0.3)
for g in range(4):
    s_ = sum(teach[g * 4:g * 4 + 4])
    f.rect(RX7 + 302 + g * 30, y + 180, 26, 16, f"rgba(224,137,58,{min(1, s_ / 0.5):.2f})", ORANGE, 0.6)
    f.text(RX7 + 315 + g * 30, y + 214, f"{s_:.2f}", 9.5, "middle", "bold")
f.arrow(RX7 + 276, y + 188, RX7 + 298, y + 188, "#4B5563", 1.1)
f.rect(RX7 + 12 * 17 - 1, y + 178, 4 * 17 + 1, 20, "none", RED, 1.6)
f.text(RX7 + 12 * 17 + 34, y + 232, "local 块 ✕", 10, "middle", "bold", RED)
f.text(RX7, y + 250, "当前 query 所在块会混进未来位置：老师和学生都排除；probe 初值 = 校准集 query 均值", 10, "start", color=MUTED)
f.text(RX7, y + 280, "不训练叠加两者：MK 只有 32.8%（基线 81.8）→ 所以分阶段续训", 11, "start", "bold", RED)
sy = y + 320
f.text(60, sy, "SFT 后（论文表 6）：Baseline / Lookahead / MFlashKV", 12, "start", "bold")
for j, (nm, vals) in enumerate([("AIME", [87.39, 91.32, 88.52]), ("MMMU-Pro", [73.86, 74.23, 73.37]), ("DeepSWE", [40.22, 40.22, 43.48])]):
    bx = 80 + j * 260
    f.text(bx, sy + 24, nm, 11.5, "start", "bold")
    f.bars(bx + 70, sy + 30, vals, ["基线", "前瞻", "MFK"], bw=36, gap=14, hmax=60, color="#9AA3B2", fmt="{:.2f}", vmax=100, hot=())
    f.rect(bx + 70 + 2 * 50, sy + 30 + 60 - 60 * vals[2] / 100, 36, 60 * vals[2] / 100, GREEN, "none", 0, 2)
f.verdict(880, sy + 70, True, "训练后不掉点，DeepSWE 还 +3.26", 12)

# ================= ⑧ 和前人比 =================
Y = Y + 510 + 20
y = f.section(Y, 360, "⑧ 和前人比：同一个 1M 会话，KV 放哪、每步搬多少", "MFK-01 · MFK-04 · MFK-10")
f.text(60, y + 8, "每行 64 格 = 会话的块（示意）；底色 = 存在哪，橙描边 = 这一步要从慢介质搬进 HBM 的", 11, "start", "bold")
legend = [("HBM", "#C9B7F2"), ("host DRAM", "#BFD8F2"), ("SSD", "#E8DCCB")]
lx = 760
for nm, col in legend:
    f.rect(lx, y - 2, 14, 14, col, "#8A94A6", 0.6)
    f.text(lx + 20, y + 10, nm, 10.5, "start")
    lx += 110
rows8 = [("PagedAttention / vLLM", "Kwon 2023：KV 分页放 HBM", ["HBM"] * 64, set(), f"全放 HBM：1M 就要 {kv_1m:.0f} GiB/请求，挂几千个会话装不下"),
         ("FlexGen / LMCache", "2023/2024：整段卸到 host / 盘", ["host DRAM"] * 64, set(range(64)), "会话恢复时整段搬回：5.48 GB"),
         ("Janus", "两遍：不训练早选 + 纠正读", ["SSD"] * 64, {3, 11, 20, 27, 35, 41, 50, 58, 13, 44}, "预测读 + 纠正读（约 70% 读字节是预测读）"),
         ("MFlashKV（M4）", "训练出 2-M，Softmax Pool", ["SSD"] * 64, {3, 20, 35, 50, 58}, "只读缺失的选中块：1 块 = 1 次 4 KiB 读")]
colmap = dict(legend)
for i, (nm, who, where, moved, note) in enumerate(rows8):
    yy = y + 30 + i * 64
    hl = i == 3
    if hl:
        f.rect(40, yy - 8, 1120, 66, "#FFF7ED", ORANGE, 1.4, 8)
    f.text(56, yy + 14, nm, 12.5, "start", "bold")
    f.text(56, yy + 32, who, 10, "start", color=MUTED)
    for c in range(64):
        w_ = where[c]
        if i >= 2 and c in (0, 62, 63):
            w_ = "HBM"
        st_ = (RED if (i == 2 and c in (13, 44)) else ORANGE) if c in moved else "#FFFFFF"
        f.rect(290 + c * 7.4, yy, 6.6, 26, colmap[w_], st_, 1.6 if c in moved else 0.4, 1)
    f.text(290 + 64 * 7.4 + 14, yy + 18, note, 11, "start", "bold" if hl else "normal", GREEN if hl else "#1F2937")
f.text(290, y + 296, "红描边 = 纠正读（在关键路径上）；首块 sink、尾块 local 钉在 HBM；格子数和选中数为示意", 10, "start", color=MUTED)

# ================= 账本 =================
Y = Y + 360 + 20
f.box(30, Y, 1140, 140, "gray", 10)
f.text(48, Y + 28, "账本", 14, "start", "bold")
f.text(48, Y + 52, "容量：5.48 GB/会话 × 1,700–4,000 = 9.4–21.9 TB = 2.4–5.5× 4 TB DRAM · DRAM ≈ 22× SSD 单价", 11.5)
f.text(48, Y + 74, "读：本地 32.3 / 远端 65.6 / 一批 64 块 137.0 / 串行 16 块 802.1 µs · 256 B 条目浪费 93.8% · 1 块 = 16 × 256 B = 4 KiB", 11.5)
f.text(48, Y + 96, "indexer 16% → 56% → 63% · 漏块 12.4/16.0/18.0% · 索引 256 → 72 → 18 B，块 4,096 → 288 B = 14.2× · MK 28.2 vs 53.2", 11.5)
f.text(48, Y + 118, "示意：① 的时间线长度与命中率、③ 的自旋 SM 比例、⑧ 的格子；成本 = 论文单价 × 21.9 TB（脚本计算）", 11, color=MUTED)
f.h = Y + 160
print(f.save(Path(__file__).with_name("m4-i3.svg")))
print(round(cap_lo, 2), round(cap_hi, 2), {k: tuple(round(v) for v in c) for k, c in cost.items()}, round(kv_1m, 1), round(idx_1m(18), 3),
      round(main16k, 3), round(idx64k, 3), round(idx1m, 3), round(avg_pool, 3), round(soft_pool, 3))

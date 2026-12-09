"""I4 MFlashKV（下）：缓存规划与 GPU 直驱 I/O（第 14、27 课）。
数字来自 spec/points.json（INF-04/05/06、MFK-06/07/13–23）与课文算例；估算/示意处在图里标出。"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "skills/explain-figure/scripts"))
from figkit import BLUE, DARK, GREEN, HW, KIND, MUTED, ORANGE, PURPLE, RED, Fig  # noqa: E402

W = 1200
GIB = 2 ** 30
L, C, SKV = 68, 2 ** 20, 256
KV_FULL = L * C * SKV / GIB
IDX = L * C / 4 * 128 * 1 / GIB
SL = 2 * L * 4096 / GIB
CACHE = 68 / 1024
M_FLASH = IDX + SL + CACHE
SEL, UNIQ, HIT = 8 * 128, 300, 0.938
MISS = round(UNIQ * (1 - HIT))
GEN5 = 3.938
BW_NOW, BW_NEW = 32 * GEN5 / 8, 16 * GEN5
NEED_MB = 205.9

f = Fig(W, 4060, "MFlashKV：两层的时间窗口里，读哪些块、谁发起读、读完放哪",
        f"例子：一个 1M token 历史的会话，decode 一步、第 ℓ 层；8 个投机 token 各选 128 块 = {SEL:,} 次选择")

PAGE, STAGE = "#F3EEE7", "#8B6F47"


def dashed(f_):
    f_.out[-1] = f_.out[-1].replace("/>", ' stroke-dasharray="6 4"/>')


def cellrow(x, y, n, cw, colors, strokes=None, ch=None, gap=1):
    ch = ch or cw
    for i in range(n):
        f.rect(x + i * (cw + gap), y, cw, ch, colors[i], (strokes or ["#9AA3B2"] * n)[i], 0.6 if not strokes else 1.2)


def seg(x, y, w, h, fill, label="", color="#fff", size=10.5, stroke="none"):
    f.rect(x, y, w, h, fill, stroke, 1, 3)
    if label:
        f.text(x + w / 2, y + h / 2 + 4, label, size, "middle", "bold", color, halo=color != "#fff")


# ---------------- ① 怎么做 ----------------
Y = 96
y = f.section(Y, 640, f"① 一步怎么走：{SEL:,} 次选择去重成 ~{UNIQ} 块，命中缓存的直接用，缺的 ~{MISS} 块由 GPU 自己发读", "INF-05 · INF-06")
pal = ["#F59E42", "#3F86CC", "#3E9A5C", "#CC5B83", "#7C5CC4", "#C9A227", "#8B6F47", "#0EA5E9", "#E0893A", "#64748B"]
rng = random.Random(5)
base = rng.sample(range(40), 12)
rows = []
for r in range(8):
    row = [base[(i + (r % 3 == 2 and i > 9)) % 12] if i < 12 else rng.randrange(40) for i in range(16)]
    rng.shuffle(row)
    rows.append(row)
cmap = {b: pal[b % 10] for b in range(40)}
f.text(60, y + 6, "❶ 选块（侧流，ℓ−2 层）", 12.5, "start", "bold")
for r in range(8):
    cellrow(60, y + 18 + r * 12, 16, 10, [cmap[b] for b in rows[r]], ch=10)
f.text(60, y + 132, "8 个投机 token × 128 块（画 16）", 10.5, color=MUTED)
f.text(60, y + 148, f"= {SEL:,} 次选择，同色 = 同一块", 10.5, color=MUTED)
f.arrow(226, y + 66, 272, y + 66, label="Resolve", lsize=10)
uniq = sorted({b for r in rows for b in r})
CW_ = 9
f.text(280, y + 6, "❷ 去重（含共享前缀的请求）", 12.5, "start", "bold")
cellrow(280, y + 56, len(uniq), CW_ - 1, [cmap[b] for b in uniq], ch=12)
f.text(280, y + 98, "1,024 次 → 294–311 个不同块", 11.5, "start", "bold", GREEN)
f.text(280, y + 116, "（1,533 条生产轨迹；下一步约 2/3 重选）", 10.5, color=MUTED)
x2 = 280 + len(uniq) * CW_ + 8
f.arrow(x2, y + 62, x2 + 44, y + 62, label="Access")
xa = x2 + 52
f.text(xa, y + 6, "❸ 查 LRU 池", 12.5, "start", "bold")
miss_idx = {3, 17}
cellrow(xa, y + 56, len(uniq), CW_ - 1, ["#7CC68F" if i not in miss_idx else "#FCA5A5" for i in range(len(uniq))],
        [GREEN if i not in miss_idx else RED for i in range(len(uniq))], ch=12)
f.text(xa, y + 98, f"命中 93.8% ≈ {UNIQ - MISS} 块（绿）", 11.5, "start", "bold", GREEN)
f.text(xa, y + 116, f"缺失 ≈ {MISS} 块（红，估算：300×6.2%）", 11, "start", "bold", RED)
x3 = xa + len(uniq) * CW_ + 8
f.arrow(x3, y + 62, x3 + 36, y + 62, label="Emit")
xe = x3 + 42
f.text(xe, y + 6, "❹ 两张表", 12.5, "start", "bold")
f.rect(xe, y + 22, 100, 34, "#DFF3E4", GREEN, 1.2, 4)
f.text(xe + 50, y + 44, "块表→注意力", 11, "middle", "bold")
f.rect(xe, y + 66, 100, 34, "#FEE2E2", RED, 1.2, 4)
f.text(xe + 50, y + 88, f"{MISS} 条读命令", 11, "middle", "bold", RED)
f.text(xe, y + 118, "I/O 引擎不选槽", 10.5, color=MUTED)

# hardware row
hy = y + 172
f.hw(60, hy, 330, 280, "ssd", "存储节点（本地/远端）", "完整历史 17 GiB，4 KiB 条带化")
for k in range(48):
    r_, c_ = divmod(k, 16)
    hot = k in (5, 20, 37)
    f.rect(76 + c_ * 18.5, hy + 62 + r_ * 18, 16, 15, "#E8C9A0" if hot else PAGE, RED if hot else STAGE, 1.4 if hot else 0.5)
f.text(76, hy + 130, "每格 = 1 块 = 16 token × 256 B = 4 KiB", 10, color=MUTED)
f.rect(76, hy + 150, 140, 54, "#fff", STAGE, 1.2, 5)
f.text(146, hy + 168, "SQ 环（64 B/项）", 10.5, "middle", "bold")
cellrow(84, hy + 178, 8, 14, ["#FCA5A5"] * 3 + ["#fff"] * 5, ch=14)
f.rect(232, hy + 150, 140, 54, "#fff", STAGE, 1.2, 5)
f.text(302, hy + 168, "CQ 环（16 B/项）", 10.5, "middle", "bold")
cellrow(240, hy + 178, 8, 14, ["#B7E1C2"] * 3 + ["#fff"] * 5, ch=14)
f.rect(76, hy + 218, 296, 46, "#fff", STAGE, 1.2, 5)
f.text(88, hy + 236, "暂存槽：每个 SQ 项 1 个 4 KiB", 10.5, "start", "bold")
cellrow(88, hy + 244, 8, 14, ["#E8C9A0"] * 3 + ["#fff"] * 5, ch=12)
f.text(250, hy + 256, "深度 256 = 1 MiB", 10, "start", color=MUTED)

f.hw(560, hy, 590, 280, "sram", "服务 GPU", "")
f.box(580, hy + 44, 226, 220, "ffn", 8)
f.text(594, hy + 64, "SM 上两个小 kernel", 11.5, "start", "bold")
f.rect(592, hy + 80, 202, 70, "#fff", BLUE, 1.2, 5)
f.text(602, hy + 100, "❺ issue（ℓ−2 之后）", 11, "start", "bold", BLUE)
f.text(602, hy + 120, f"写 {MISS} 条 SQE + 敲 1 次门铃", 10.5)
f.text(602, hy + 138, "然后立刻返回，不自旋", 10.5, color=MUTED)
f.rect(592, hy + 170, 202, 80, "#fff", BLUE, 1.2, 5)
f.text(602, hy + 190, "❻ finish（ℓ 注意力前）", 11, "start", "bold", BLUE)
f.text(602, hy + 210, "按 cid + phase 校验 CQE", 10.5)
f.text(602, hy + 230, "暂存页 → 预留 HBM 槽", 10.5, color=MUTED)
f.box(822, hy + 44, 314, 220, "hbm", 8)
f.text(836, hy + 64, "HBM", 12.5, "start", "bold")
f.text(836, hy + 84, "压缩索引 + sink/local + 第 0–1 层 KV", 10.5, color=MUTED)
f.text(836, hy + 112, "LRU 池（冷 → 热）", 11, "start", "bold")
for k in range(24):
    col = "#7CC68F" if 12 <= k < 22 else ("#FCA5A5" if k < 2 else "#E5E7EB")
    f.rect(836 + k * 11.8, hy + 120, 10.6, 22, col, "#9AA3B2", 0.5)
f.text(836, hy + 160, "红 = 缺失认领的冷槽", 10, color=RED)
f.text(1120, hy + 160, "绿 = 命中挪到热端", 10, "end", color=GREEN)
f.rect(836, hy + 176, 284, 74, "#fff", ORANGE, 1.2, 6)
f.text(848, hy + 196, "❼ 第 ℓ 层注意力", 11.5, "start", "bold", DARK)
f.text(848, hy + 216, "按块表读 128 块 = 2,048 token", 10.5)
f.text(848, hy + 236, "全部已在 HBM 槽里", 10.5, color=MUTED)
f.curve(592, hy + 112, 372, hy + 182, bend=20, color=BLUE)
f.text(470, hy + 136, f"RDMA 写 {MISS}×64 B", 10.5, "middle", "bold", BLUE)
f.text(470, hy + 152, "+ 4 B 门铃", 10.5, "middle", "bold", BLUE)
f.curve(372, hy + 240, 592, hy + 220, bend=16, color=GREEN)
f.text(480, hy + 266, f"RDMA 读 {MISS}×4 KiB = {MISS * 4} KiB", 10.5, "middle", "bold", GREEN)
f.arrow(794, hy + 210, 846, hy + 146, GREEN, 1.3)
f.curve(150, hy + 108, 150, hy + 222, bend=-30, color=STAGE, sw=1.3)
f.text(176, hy + 142, "SSD 自己搬", 10, "start", "bold", STAGE)
f.rect(410, hy + 4, 130, 56, "#F6F7F9", "#9AA3B2", 1.2, 6)
f.text(475, hy + 26, "CPU", 13, "middle", "bold", "#8A94A6")
f.text(475, hy + 48, "✗ 不碰每次 I/O", 11, "middle", "bold", RED)
f.text(475, hy + 76, "只做初始化/注册/恢复", 10, "middle", color=MUTED)

# toy numeric example
ty = hy + 300
f.line(50, ty - 8, 1150, ty - 8, "#D5DAE1", 1, dash=True)
f.text(50, ty + 10, "数值例子（玩具）：4 个投机 token 各选 4 块，上一步缓存里有 {3, 7, 9, 12, 15}", 12.5, "start", "bold")
toy = [[3, 7, 9, 12], [3, 7, 9, 15], [3, 7, 12, 15], [3, 9, 12, 20]]
for r, v in enumerate(toy):
    f.vec(80 + r * 124, ty + 26, v, kind="attn", cell=26)
f.text(80, ty + 70, "16 次选择", 10.5, color=MUTED)
f.arrow(580, ty + 39, 630, ty + 39, label="去重")
u = sorted({b for r in toy for b in r})
f.vec(640, ty + 26, u, kind="idx", cell=26, hot={5})
f.text(640, ty + 70, f"{len(u)} 个不同块", 10.5, color=MUTED)
f.arrow(805, ty + 39, 850, ty + 39, label="查池")
f.vec(860, ty + 26, [20], kind="emb", cell=26, hot={0})
f.text(900, ty + 36, "只缺块 20：读 1 次 4 KiB", 12, "start", "bold", RED)
f.text(900, ty + 56, "16 次选择 → 1 次读，其余 5 块挪到热端", 10.5, color=MUTED)

# ---------------- ② 分层与例外 ----------------
Y = 96 + 640 + 20
y = f.section(Y, 470, f"② 只要 HBM–SSD 两层：1M 会话在 HBM 里从 {KV_FULL + IDX:.1f} GiB 缩到 {M_FLASH:.1f} GiB，并发 ×{(KV_FULL + IDX) / M_FLASH:.1f}",
              "INF-04 · MFK-07 · MFK-22")
GP = 34
bx0 = 210
rowsB = [("全放 HBM", [(KV_FULL, "#E0893A", f"KV {KV_FULL:.0f} GiB"), (IDX, GREEN, "索引")]),
         ("MFlashKV · HBM", [(IDX, GREEN, ""), (SL + CACHE, BLUE, "")]),
         ("MFlashKV · SSD", [(KV_FULL, STAGE, f"完整历史 {KV_FULL:.0f} GiB")])]
for k, (name, parts) in enumerate(rowsB):
    yy = y + 6 + k * 40
    f.text(bx0 - 10, yy + 18, name, 12.5, "end", "bold")
    x = bx0
    for v, col, lab in parts:
        f.rect(x, yy, v * GP, 26, col, "none", 0, 2)
        if lab:
            f.text(x + v * GP / 2, yy + 18, lab, 11, "middle", "bold", "#fff", halo=False)
        x += v * GP
    tot = sum(p[0] for p in parts)
    f.text(x + 8, yy + 18, f"{tot:.2f} GiB", 11.5, "start", "bold", RED if k == 0 else (GREEN if k == 1 else STAGE))
f.text(bx0 + 140, y + 64, f"索引 {IDX:.3f} + sink/local 544 KiB + 缓存 68 MiB（估算：每层 2 份 128 块）", 10.5, "start", color=MUTED)
f.text(bx0 + 650, y + 98, "并发上限从“KV 多大”", 11.5, "start", "bold", DARK)
f.text(bx0 + 650, y + 116, "变成“压缩索引多大”", 11.5, "start", "bold", DARK)
f.text(bx0, y + 134, "索引按 1 B/元素估（原文未给）；三条同一比例尺", 10, color=MUTED)

ly = y + 166
f.text(60, ly, "68 层里谁没窗口：", 12.5, "start", "bold")
for k in range(68):
    col = "#7C5CC4" if k < 2 else ("#FCD9B6" if k < 5 else "#F3EEE7")
    st = PURPLE if k < 2 else (ORANGE if k < 5 else STAGE)
    f.rect(200 + k * 13.5, ly - 14, 12, 22, col, st, 0.6)
for k in (0, 2, 5, 67):
    f.text(206 + k * 13.5, ly + 22, str(k), 9.5, "middle", color=MUTED)
f.text(200, ly + 44, "■ 第 0–1 层：前面没两层，自己选、KV 常驻 HBM", 11, "start", "bold", PURPLE)
f.text(560, ly + 44, "■ 第 2–4 层：源是稠密层，无 all-to-all 可藏，小 batch 少量停顿", 11, "start", "bold", DARK)
f.text(200, ly + 62, "■ 其余层：KV 在 SSD，靠两层前瞻窗口取", 11, "start", "bold", STAGE)

py = ly + 96
f.text(60, py, "为什么没有 DRAM 层：离散 GPU 读 DRAM 也过同一条 PCIe", 12.5, "start", "bold")
f.box(60, py + 14, 120, 40, "cpu", 6)
f.text(120, py + 39, "host DRAM", 11.5, "middle", "bold")
f.box(60, py + 66, 120, 40, "ssd", 6)
f.text(120, py + 91, "SSD 阵列", 11.5, "middle", "bold")
f.path(f"M180 {py + 34} C 230 {py + 34}, 230 {py + 60}, 270 {py + 60}", "#64748B", 1.6)
f.path(f"M180 {py + 86} C 230 {py + 86}, 230 {py + 60}, 270 {py + 60}", STAGE, 1.6)
f.pipe(270, py + 60, 200, 16, "#64748B", "PCIe ×16 封顶")
f.box(476, py + 40, 70, 40, "sram", 6)
f.text(511, py + 65, "GPU", 11.5, "middle", "bold")
f.text(60, py + 130, "DRAM 单读快；但盘够多、在途读 ≈1,000 个时，", 10.5, color=MUTED)
f.text(60, py + 146, "SSD 阵列也能逼近同一上限（Little 定律）", 10.5, color=MUTED)

tx = 600
f.text(tx, py, "PCIe 拓扑（Gen5，按 lane 推算）：每 GPU 能拿到的 SSD 带宽", 12.5, "start", "bold")
for k, (name, bw, sub) in enumerate([("现状：SSD 挂 CPU", BW_NOW, "8 盘 ×4 = 32 lane，穿过 root complex"),
                                      ("提议：SSD 挂 NIC 的 PCIe switch", BW_NEW, "每 switch 16 lane 接 4 块 ×4 NVMe")]):
    yy = py + 22 + k * 62
    f.text(tx, yy + 12, name, 11.5, "start", "bold", RED if k == 0 else GREEN)
    f.text(tx + 260, yy + 12, sub, 10.5, "start", color=MUTED)
    f.rect(tx, yy + 20, bw * 5.5, 18, RED if k == 0 else GREEN, "none", 0, 3)
    t_ms = NEED_MB / 1e3 / bw * 1e3
    f.text(tx + bw * 5.5 + 8, yy + 34, f"{bw:.2f} GB/s → 读 205.9 MB 要 {t_ms:.1f} ms", 11.5, "start", "bold", RED if k == 0 else GREEN)

# ---------------- ③ 时间预算 ----------------
Y = Y + 470 + 20
y = f.section(Y, 430, "③ 时间预算：从 ℓ−2 的 pre-MoE 到 ℓ 的注意力有 1.5 层，选块藏进 MoE、读藏进整层", "MFK-06 · MFK-07")
f.text(60, y + 4, "课文算例：T^{MoE} = 0.3、T^{layer} = 0.5（注意力 0.2）→ A_{ℓ} = 0.8 ms；T^{sel} = 0.2、T^{fetch} = 0.55", 11.5, color=MUTED)
TX0, SC = 220, 560
t0 = y + 30


def tx_(t):
    return TX0 + SC * t


for t in [0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2]:
    f.line(tx_(t), t0, tx_(t), t0 + 148, "#E3E6EB", 1)
    f.text(tx_(t), t0 + 162, f"{t:g} ms", 10, "middle", color=MUTED)
main = [(0, 0.2, "#FDEBD3", ORANGE, "ℓ−2 注意力"), (0.2, 0.5, "#DCEBFA", BLUE, "ℓ−2 MoE"),
        (0.5, 0.7, "#FDEBD3", ORANGE, "ℓ−1 注意力"), (0.7, 1.0, "#DCEBFA", BLUE, "ℓ−1 MoE"), (1.0, 1.2, "#F59E42", DARK, "ℓ 注意力")]
f.text(TX0 - 10, t0 + 22, "主路径", 12, "end", "bold")
for a, b, fi, st, lab in main:
    f.rect(tx_(a), t0 + 8, SC * (b - a), 24, fi, st, 1.2, 3)
    f.text(tx_((a + b) / 2), t0 + 25, lab, 10.5, "middle", "bold")
f.text(TX0 - 10, t0 + 62, "侧流", 12, "end", "bold")
f.rect(tx_(0.2), t0 + 48, SC * 0.2, 24, "#B7E1C2", GREEN, 1.2, 3)
f.text(tx_(0.3), t0 + 65, "选块+规划 0.2", 10.5, "middle", "bold")
f.text(tx_(0.45), t0 + 65, "余 0.1", 10, "middle", "bold", GREEN)
f.text(TX0 - 10, t0 + 102, "SSD", 12, "end", "bold")
f.rect(tx_(0.4), t0 + 88, SC * 0.55, 24, PAGE, STAGE, 1.2, 3)
f.text(tx_(0.675), t0 + 105, "读 19 块 0.55（超 T^{layer} 0.05）", 10.5, "middle", "bold")
f.line(tx_(0.4), t0 + 72, tx_(0.4), t0 + 88, BLUE, 1.6)
f.text(tx_(0.4) - 4, t0 + 84, "issue", 10, "end", "bold", BLUE)
f.line(tx_(0.95), t0 + 112, tx_(0.95), t0 + 132, GREEN, 1.6)
f.line(tx_(1.0), t0 + 32, tx_(1.0), t0 + 132, DARK, 1.6)
f.text(tx_(0.95) - 4, t0 + 128, "就绪 0.95", 10, "end", "bold", GREEN)
f.text(tx_(1.0) + 4, t0 + 128, "需要 1.0 → 不暴露", 10.5, "start", "bold", GREEN)
f.path(f"M{tx_(0.2)} {t0 + 140} V {t0 + 146} H {tx_(1.0)} V {t0 + 140}", PURPLE, 1.4)
f.text(tx_(0.6), t0 + 142, "窗口 A_{ℓ} = 0.8 ms", 11, "middle", "bold", PURPLE)
f.text(tx_(1.2) + 14, t0 + 25, "选完得早 → 读就早开", 11, "start", "bold", DARK)
f.text(tx_(1.2) + 14, t0 + 45, "一段的余量吸收另一段超时", 11, "start", color=DARK)
f.text(tx_(1.2) + 14, t0 + 75, "晚到只会让注意力等，", 11, "start", color=MUTED)
f.text(tx_(1.2) + 14, t0 + 93, "不会丢块（预算只管性能）", 11, "start", color=MUTED)

cy = t0 + 190
f.text(60, cy, "选块放在哪一层（tap 点，同一组数字；示意）", 12.5, "start", "bold")
taps = [("无前瞻", 0.0, 0.75, RED, "选+读全挡在注意力前：停 0.75 ms"),
        ("1-A：ℓ−1 注意力后", 0.3, 0.45, ORANGE, "窗口只剩 ℓ−1 的 MoE 0.3 ms：停 0.45 ms"),
        ("2-M：ℓ−2 pre-MoE（M4）", 0.8, 0.0, GREEN, "选块对齐 MoE 通信、整层留给读：停 0"),
        ("2-A：ℓ−2 注意力前", 1.0, 0.0, MUTED, "窗口多 0.2 只够选块用，多一层表示漂移")]
for k, (name, win, stall, col, note) in enumerate(taps):
    yy = cy + 14 + k * 30
    f.text(TX0 - 10, yy + 15, name, 11, "end", "bold", col)
    f.rect(tx_(1.0 - win), yy + 2, SC * win, 18, "#EDE9FE", PURPLE, 0.8, 3) if win else None
    if stall:
        f.rect(tx_(1.0), yy + 2, SC * stall * 0.5, 18, "#FCA5A5", RED, 0.8, 3)
    f.text(tx_(1.0) + (SC * stall * 0.5 if stall else 0) + 8, yy + 15, note, 10.5, "start", color=col)
f.line(tx_(1.0), cy + 10, tx_(1.0), cy + 136, DARK, 1.2, dash=True)
f.text(tx_(1.0) + 60, cy + 6, "ℓ 注意力开始；紫 = 可藏的窗口，红 = 停顿（半比例）", 10, "middle", color=DARK)

# ---------------- ④ 缓存规划 ----------------
Y = Y + 430 + 20
y = f.section(Y, 445, "④ 缓存规划：一个全局 LRU 池比按“请求×层”分区命中更高、最忙层少读 30%", "INF-05 · MFK-13 · MFK-15")
f.text(60, y + 4, "同容量、四种 LRU 作用域的平均命中（生产轨迹，Q = 32K）", 12.5, "start", "bold")
scopes = [("每请求每层", 91.9), ("每请求跨层", 92.5), ("跨请求每层", 93.1), ("全局（M4）", 93.8), ("无限缓存", 95.2)]
BX, BS = 200, 36
for k, (name, v) in enumerate(scopes):
    yy = y + 20 + k * 30
    f.text(BX - 10, yy + 15, name, 11.5, "end", "bold" if "M4" in name else "normal")
    w_ = (v - 88) * BS
    col = GREEN if "M4" in name else ("#C3C9D3" if "无限" in name else "#8FB9E3")
    f.rect(BX, yy + 2, w_, 18, col, "none", 0, 3)
    f.text(BX + w_ + 6, yy + 16, f"{v}%", 11, "start", "bold")
f.text(BX, y + 178, "横轴从 88% 起", 10, color=MUTED)

LX, LW_ = 520, 600
ly = y + 20
f.text(LX, y + 4, "逐层命中（示意形状，锚点为论文数字）", 12.5, "start", "bold")
f.rect(LX, ly, LW_, 140, "#fff", "#D5DAE1", 1)


def curve_pts(base, dip1, dip2):
    pts = []
    for l in range(66):
        v = base - dip1 * math.exp(-((l - 6) / 1.6) ** 2) - dip2 * math.exp(-((l - 64) / 1.2) ** 2) + 0.25 * math.sin(l)
        pts.append((LX + 8 + l * (LW_ - 16) / 65, ly + 140 - (v - 82) / 14 * 140))
    return pts


for (b_, d1, d2, col, lab) in [(95.6, 4.1, 2.5, "#9AA3B2", "无限 · L5–L8 仍只 91.5%"), (94.3, 5.0, 3.5, GREEN, "全局池 · 最差层 89.3%"),
                              (93.0, 7.8, 5.5, RED, "隔离分区 · 最差层 85.2%")]:
    pts = curve_pts(b_, d1, d2)
    f.out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" stroke="{col}" stroke-width="1.8"/>')
for k, (txt, col) in enumerate([("无限缓存：L5–L8 仍只 91.5% → 首次访问缺失，只能预热", "#5B6474"),
                                ("全局池：最差层 89.3%", GREEN), ("隔离分区：最差层 85.2%", RED)]):
    f.text(LX + 120, ly + 160 + k * 17, "— " + txt, 10.5, "start", "bold", col)
f.text(LX + 8 + 6 * (LW_ - 16) / 65, ly + 134, "L5–L8", 10, "middle", color=MUTED)
f.text(LX + 8 + 62 * (LW_ - 16) / 65, ly + 134, "L64", 10, "middle", color=MUTED)

ry = y + 230
f.text(60, ry, "64 个活跃请求下最忙层每步要读的块", 12.5, "start", "bold")
for k, (name, v, col, note) in enumerate([("隔离分区", 3.1 / 0.7, RED, "≈4.4K（估算：3.1K ÷ 0.7）"),
                                          ("全局池", 3.1, GREEN, "3.1K（P99 4.3K），少 30%，跨层贡献 24%")]):
    yy = ry + 14 + k * 30
    f.text(BX - 10, yy + 15, name, 11.5, "end", "bold")
    f.rect(BX, yy + 2, v * 60, 18, col, "none", 0, 3)
    f.text(BX + v * 60 + 6, yy + 16, note, 11, "start", "bold", col)
f.text(60, ry + 90, "每层分区须装下一步全部不同块（≤16.4K token/层），池化只需 0.7K/层；8K 配额下 85% 轨迹溢出", 11, color=MUTED)
f.text(60, ry + 118, "三段 GPU 规划：", 12, "start", "bold")
f.chain(170, ry + 104, ["Resolve：跨投机 token、共享前缀去重", "Access：命中挪热端、缺失认领冷槽", "Emit：块表 + 每个缺失一条读"], GREEN, gap=22, size=11)
f.text(60, ry + 150, "三个块表成环：1 个在执行、最多 2 个提前规划；在途块靠“挪到热端 + 预留两层最坏工作集”保护，不用逐槽 pin", 11, color=MUTED)

# ---------------- ⑤ LRU 池与预热 ----------------
Y = Y + 445 + 20
y = f.section(Y, 470, "⑤ 剩下的 HBM 全做成一个 LRU 池；用 prefill 末尾 512 token 的选块预热，命中 81.6% → 90.5%", "MFK-14 · MFK-16")
f.text(60, y + 4, "一张 decode GPU 的 HBM（比例示意）", 12.5, "start", "bold")
f.stacked(60, y + 16, 1080, 30, [(45, "#8A94A6", "权重"), (8, "#64748B", "运行时缓冲"), (12, GREEN, "压缩索引"),
                                (7, PURPLE, "0–1层KV"), (30, ORANGE, "LRU 池：所有卸载层、所有请求共享")], show_pct=False)
f.text(60, y + 64, "收益是容量不是延迟：配额缩 5 倍以上步时最多 +1.7%；前缀相同的请求共享缓存块", 11, color=MUTED)

dy = y + 92
f.text(60, dy, "精确 LRU 的实现：256 槽一组的描述符列表（冷 → 热），一次规划并行挪动", 12.5, "start", "bold")
for k in range(32):
    col = "#E5E7EB"
    if k in (2, 3):
        col = "#FCA5A5"
    elif k in (9, 14, 18):
        col = "#B7E1C2"
    elif k >= 26:
        col = "#7CC68F"
    f.rect(60 + k * 17, dy + 32, 15, 24, col, "#9AA3B2", 0.5)
f.text(60, dy + 72, "冷端", 10.5, color=MUTED)
f.text(60 + 32 * 17 - 2, dy + 72, "热端", 10.5, "end", color=MUTED)
for k in (9, 14, 18):
    f.curve(60 + k * 17 + 7, dy + 30, 60 + 28 * 17 + 7, dy + 30, bend=-8 - k * 0.4, color=GREEN, sw=1.1)
f.text(60 + 32 * 17, dy + 90, "命中：并行挪到热端（绿弧）", 10.5, "end", "bold", GREEN)
f.text(60, dy + 90, "缺失：认领冷槽（红）", 10.5, "start", "bold", RED)
f.text(620, dy + 22, "释放历史：generation 计数 +1", 11.5, "start", "bold")
f.vec(620, dy + 32, ["g3", "g3", "g4", "g4"], kind="gray", cell=30, hot={0, 1}, fmt="{}")
f.text(752, dy + 52, "历史已到 g4 → g3 的块 O(1) 失效，在冷端自然老化", 10.5, "start", color=MUTED)
f.text(620, dy + 86, "sink/local、待写回、借给预热的槽离开 LRU 链；不用逐槽链表（百万槽指针追逐）", 10.5, color=MUTED)

wy = dy + 130
f.text(60, wy, "prefill → decode 冷启动：第 1 步要读的块 ≈ 稳态的 12 倍（Q = 32K）", 12.5, "start", "bold")
strat = [("随机历史块（填满）", 18, "#C3C9D3"), ("最近连续 KV（填满 32K）", 49, "#9AA3B2"), ("末尾 16 token 选块", 61, "#8FB9E3"),
         ("末尾 64 token（≈259 MiB）", 74, BLUE), ("末尾 512 token（M4，512 MiB）", 84, GREEN)]
for k, (name, v, col) in enumerate(strat):
    yy = wy + 14 + k * 28
    f.text(290, yy + 15, name, 11.5, "end", "bold" if "M4" in name else "normal")
    f.rect(300, yy + 3, v * 3.2, 18, col, "none", 0, 3)
    f.text(300 + v * 3.2 + 6, yy + 17, f"第 1 步命中 {v}%", 11, "start", "bold")
f.text(300, wy + 168, "每层上限 2,048 块 = 8 MiB，68 层 544 MiB；用 atomicMax 记每块最后被哪个 token 选中", 10.5, color=MUTED)
gx, gy_, gw, gh = 780, wy + 14, 340, 140
f.rect(gx, gy_, gw, gh, "#fff", "#D5DAE1", 1)


def hy_(v):
    return gy_ + gh - (v - 40) / 60 * gh


cold = [40 + 0] + [74, 78, 80, 82, 83, 84, 85, 85.5, 86, 86.5, 87, 87.5, 88, 88.3, 88.6, 88.9, 89.2, 89.5, 89.8]
warm = [84, 90, 90.3, 90.5, 90.6, 90.7, 90.8, 90.9, 91, 91, 91.1, 91.1, 91.2, 91.2, 91.3, 91.3, 91.4, 91.4, 91.5, 91.5]
for arr, col in ((cold, RED), (warm, GREEN)):
    pts = " ".join(f"{gx + 10 + i * (gw - 20) / 19:.1f},{hy_(v):.1f}" for i, v in enumerate(arr))
    f.out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="1.8"/>')
f.line(gx, hy_(91.5), gx + gw, hy_(91.5), "#9AA3B2", 1, dash=True)
f.text(gx + gw - 4, hy_(91.5) - 4, "稳态 91.5%", 10, "end", color=MUTED)
f.text(gx + 4, gy_ - 6, "前 20 步命中（示意形状）", 10.5, "start", "bold")
f.text(gx + 60, gy_ + gh - 14, "红 冷启动：单轮平均 81.6%", 10.5, "start", "bold", RED)
f.text(gx + 60, gy_ + gh - 32, "绿 预热：第 1、2 步 84%、90%，平均 90.5%", 10.5, "start", "bold", GREEN)
f.text(gx, gy_ + gh + 20, "SSD 读 −25%；代价：一次 512 MiB GPU→GPU RDMA，在第 1 步前完成", 10.5, "start", "bold", DARK)

# ---------------- ⑥ GPU 直驱 NVMe ----------------
Y = Y + 470 + 20
y = f.section(Y, 500, "⑥ GPU 直驱 NVMe：一条 RDMA 链写命令、敲一次门铃就返回；finish 推迟到用前，调用从 91.5 µs 降到 43.0 µs", "INF-06 · MFK-17 · MFK-18 · MFK-21")
qx, qy = 60, y + 10
f.hw(qx, qy, 560, 250, "ssd", "远端 NVMe 队列对（每 GPU 每盘独占一对）", "5 个 RDMA 区域：SQ、CQ、暂存、两个门铃")
f.text(qx + 16, qy + 80, "SQ（64 B 命令）", 11.5, "start", "bold")
for k in range(10):
    new = 3 <= k < 6
    f.rect(qx + 130 + k * 36, qy + 64, 34, 24, "#FCA5A5" if new else "#fff", RED if new else STAGE, 1)
    f.text(qx + 147 + k * 36, qy + 81, f"c{k}", 9.5, "middle", color=MUTED)
f.text(qx + 130 + 3 * 36, qy + 102, "本批新写的 3 条：LBA + 暂存槽地址", 10, "start", color=RED)
f.rect(qx + 130 + 6 * 36 - 2, qy + 56, 3, 40, BLUE)
f.text(qx + 130 + 6 * 36 + 4, qy + 58, "← SQ-tail 门铃 4 B", 10, "start", "bold", BLUE)
f.text(qx + 16, qy + 150, "CQ（16 B 完成项）", 11.5, "start", "bold")
for k in range(10):
    ph = 1 if k < 6 else 0
    done = 3 <= k < 6
    f.rect(qx + 130 + k * 36, qy + 134, 34, 24, "#B7E1C2" if done else "#fff", GREEN if done else STAGE, 1)
    f.text(qx + 147 + k * 36, qy + 151, f"p={ph}", 9.5, "middle", "bold" if done else "normal", GREEN if done else MUTED)
f.text(qx + 130, qy + 178, "phase 位每绕一圈翻转：p 等于本圈期待值 = 新完成，不用清零", 10, "start", color=MUTED)
f.text(qx + 16, qy + 212, "深度 256：1 MiB 暂存 + 20 KiB SQ/CQ；KV 4 KiB 条带化到所有盘，按盘分组走专属队列", 10.5, "start", color=DARK)

gx = 680
f.hw(gx, qy, 470, 250, "sram", "服务 GPU：两段，中间不占 SM", "")
f.rect(gx + 16, qy + 46, 438, 84, "#fff", BLUE, 1.2, 6)
f.text(gx + 28, qy + 66, "issue（一条有序链，发完即返回）", 11.5, "start", "bold", BLUE)
f.chain(gx + 28, qy + 80, ["写 SQE", "读回 8 B", "fence 写门铃"], BLUE, gap=20, size=10.5)
f.text(gx + 28, qy + 122, "缺失表、LBA、目标槽都在显存 → 同一张图跨步重放", 10, color=MUTED)
f.rect(gx + 16, qy + 146, 438, 90, "#fff", GREEN, 1.2, 6)
f.text(gx + 28, qy + 166, "finish（消费层附近）", 11.5, "start", "bold", GREEN)
f.chain(gx + 28, qy + 180, ["读 CQE 校验", "fence 读暂存页 → HBM 槽", "写 CQ-head"], GREEN, gap=20, size=10.5)
f.text(gx + 28, qy + 228, "按 cid、phase、status 匹配；SSD 写完数据才发完成项", 10, color=MUTED)
f.curve(gx + 16, qy + 90, qx + 560, qy + 76, bend=-14, color=BLUE, sw=1.4)
f.curve(qx + 560, qy + 146, gx + 16, qy + 190, bend=-14, color=GREEN, sw=1.4)

by = qy + 274
f.text(60, by, "一次门铃提交整批（单块远端 SSD）", 12.5, "start", "bold")
for k, (name, us, note) in enumerate([("1 个读", 65.6, "65.6 µs"), ("64 个读", 65.6 * 2.1, "2.1× → 2.14 µs/块"),
                                      ("192 个读", 65.6 * 3.9, "3.9×")]):
    yy = by + 14 + k * 28
    f.text(150, yy + 15, name, 11.5, "end")
    f.rect(160, yy + 3, us * 1.2, 18, STAGE, "none", 0, 3)
    f.text(160 + us * 1.2 + 6, yy + 17, note, 11, "start", "bold", STAGE)
f.text(60, by + 116, "8 盘每盘 64 读：137.02 → 176.13 µs，吞吐为单盘 6.1×", 10.5, color=MUTED)
f.text(60, by + 134, "1→8 盘聚合带宽 7.92×；522 万次调用零错误", 10.5, color=MUTED)

tx = 600
f.text(tx, by, "8 块远端盘 150 读：调用本身占 GPU 多久（整批 110.11 µs）", 12.5, "start", "bold")
for k, (name, us, col, note) in enumerate([("提交（链式）", 16.22, BLUE, "16.22 µs（15%）"),
                                           ("提交（等读回再敲）", 55.26, RED, "55.26 µs：链式快 3.4×"),
                                           ("立刻 finish", 91.52, RED, "91.52 µs（83%）"),
                                           ("延后 500 µs 再 finish", 43.01, GREEN, "43.01 µs（39%）")]):
    yy = by + 14 + k * 28
    f.text(tx + 150, yy + 15, name, 11.5, "end")
    f.rect(tx + 160, yy + 3, us * 3.2, 18, col, "none", 0, 3)
    f.text(tx + 160 + us * 3.2 + 6, yy + 17, note, 11, "start", "bold", col)
f.text(tx, by + 134, "延后 finish：第 31 层前向快 16.0–75.2 µs，66 层合计每步省 1.1–5.0 ms", 11, "start", "bold", GREEN)

# ---------------- ⑦ 和前人比 ----------------
Y = Y + 500 + 20
y = f.section(Y, 400, "⑦ 和前人比：同样读这 19 块，谁发起、谁在等（时间线示意）", "INF-06 · MFK-17")
lanes = [("Linux O_DIRECT", "课 14 基线", [("CPU", 0, 0.75, "#94A3B8", "19 次系统调用"), ("SSD", 0.05, 0.6, STAGE, ""), ("GPU", 0.75, 0.9, "#FCA5A5", "拷贝后才能用")],
          "CPU 逐个发、页先进 pinned 内存"),
         ("GPUDirect Storage", "NVIDIA", [("CPU", 0, 0.45, "#94A3B8", "CPU 发起 cuFile"), ("SSD", 0.05, 0.6, STAGE, "DMA 直进 GPU")],
          "省一次拷贝，发起仍靠 CPU"),
         ("BaM", "2023", [("GPU", 0, 0.62, "#FCA5A5", "线程写命令后原地自旋等完成"), ("SSD", 0.05, 0.6, STAGE, "")],
          "GPU 发起，但锁步等待占 SM"),
         ("HiCache / HiSparse", "分层 KV", [("SSD", 0, 1.1, STAGE, "整段会话换入"), ("GPU", 1.1, 1.2, "#FCA5A5", "")],
          "按会话整段搬：1,152 会话时搬 29.9 TB"),
         ("MFlashKV（M4）", "GPU 发起", [("GPU", 0, 0.05, BLUE, ""), ("SSD", 0.05, 0.6, STAGE, "SSD 自己服务，SM 回去算模型"), ("GPU", 0.85, 0.9, GREEN, "")],
          "issue 即返回、finish 用前收，CPU 不参与")]
LX0, LS = 290, 420
for k, (name, who, segs, note) in enumerate(lanes):
    yy = y + 6 + k * 64
    m4 = "M4" in name
    if m4:
        f.rect(40, yy - 8, W - 80, 58, "#FFF7ED", ORANGE, 1.4, 8)
    f.text(56, yy + 14, name, 13, "start", "bold")
    f.text(56, yy + 32, who, 10.5, color=MUTED)
    for lane_i, ln in enumerate(("CPU", "GPU", "SSD")):
        ly_ = yy + lane_i * 14
        f.text(LX0 - 6, ly_ + 10, ln, 9, "end", color=MUTED)
        f.line(LX0, ly_ + 6, LX0 + LS, ly_ + 6, "#EEF0F3", 1)
        for (lname, a, b, col, lab) in segs:
            if lname == ln:
                f.rect(LX0 + a * LS / 1.2, ly_, (b - a) * LS / 1.2, 12, col, "none", 0, 2)
                if lab:
                    f.text(LX0 + b * LS / 1.2 + 4, ly_ + 10, lab, 9.5, "start", color=MUTED)
    f.text(LX0 + LS + 160, yy + 22, note, 11.5, "start", "bold" if m4 else "normal", GREEN if m4 else "#1F2937")
f.text(LX0, y + 332, "灰 = CPU 忙，红 = GPU 被占或等待，绿/蓝 = GPU 短暂发起或收尾，棕 = SSD 服务", 10.5, color=MUTED)

# ---------------- ⑧ 端到端与消融 ----------------
Y = Y + 400 + 20
y = f.section(Y, 500, "⑧ 端到端：768 会话时达全 HBM 的 99.3%，读停顿 1.7% vs Janus 23.4%；配额缩到 12K 只慢 1.7%", "MFK-19 · MFK-20 · MFK-23")
f.text(60, y + 4, "429 个 DeepSWE 会话回放（平均 prompt 114.4K、输出 0.77K）：吞吐 K tok/s", 12.5, "start", "bold")
groups = [("768 会话（KV 装得下 HBM）", [("全 HBM", 38.8, "#8A94A6"), ("MFlashKV", 38.5, GREEN), ("Janus（估算 38.5/1.71）", 22.5, RED)]),
          ("1,152 会话（超出 HBM 池）", [("全 HBM", 2.1, "#8A94A6"), ("HiCache", 38.6, "#8FB9E3"), ("MFlashKV(DRAM)", 42.9, BLUE), ("MFlashKV", 47.6, GREEN)])]
yy = y + 20
for gname, items in groups:
    f.text(60, yy + 12, gname, 11.5, "start", "bold", DARK)
    yy += 18
    for name, v, col in items:
        f.text(250, yy + 14, name, 11, "end")
        f.rect(260, yy + 2, v * 6, 16, col, "none", 0, 3)
        f.text(260 + v * 6 + 6, yy + 15, f"{v}K", 10.5, "start", "bold", col)
        yy += 22
    yy += 6
f.text(60, yy + 10, "读停顿占 decode 时间：MFlashKV 1.7% · Janus 23.4%（1.71×，中位 TPOT −48.9%）", 11, "start", "bold", GREEN)
f.text(60, yy + 28, "1,920 会话 53.8K tok/s；TPOT ≤ 25 ms 时是 DRAM 版/HiCache/全 HBM 的 1.25/1.39/1.39×", 10.5, color=MUTED)

qx, qy, qw, qh = 720, y + 24, 400, 170
f.text(qx, y + 4, "缓存配额 Q 消融：步时（相对 64K，对数轴）", 12.5, "start", "bold")
f.rect(qx, qy, qw, qh, "#fff", "#D5DAE1", 1)
Qs = [("64K", 1.0, 1.0), ("12K", 1.0, 1.017), ("8K", 1.07, 1.08), ("6K", 1.18, 1.24), ("4K", 3.8, 5.6)]


def qy_(v):
    return qy + qh - 10 - math.log(v) / math.log(6) * (qh - 20)


for g in (1, 2, 4):
    f.line(qx, qy_(g), qx + qw, qy_(g), "#EEF0F3", 1)
    f.text(qx - 4, qy_(g) + 4, f"{g}×", 9.5, "end", color=MUTED)
for k, (lab, lo, hi) in enumerate(Qs):
    xx = qx + 40 + k * 80
    f.rect(xx - 6, qy_(hi), 12, max(qy_(lo) - qy_(hi), 3), RED if lo > 2 else (ORANGE if lo > 1.05 else GREEN), "none", 0, 2)
    f.text(xx, qy + qh + 14, lab, 10.5, "middle", "bold")
    f.text(xx + 10, qy_(hi) - 4, ["1.0", "+1.7%", "+7–8%", "+18–24%", "3.8–5.6×"][k], 10, "start", "bold")
f.text(qx + 330, qy_(5.6) + 30, "4K 低于每步 ~300 个", 10, "end", color=RED)
f.text(qx + 330, qy_(5.6) + 44, "不同块 → 抖动", 10, "end", color=RED)
f.text(qx, qy + qh + 34, "12K：读增 6 倍，步时只 +1.7%（读被藏住）", 10.5, "start", "bold", GREEN)

sy = y + 268
f.text(720, sy, "取数调度（选块不变）：步时 64K / 8K", 12.5, "start", "bold")
for k, (name, a, b, col) in enumerate([("无前瞻", 1.30, 1.59, RED), ("只把选块和 MoE 重叠", 1.23, 1.52, ORANGE),
                                       ("Janus d=1/2（两遍+纠正）", 1.37, 1.64, RED)]):
    yy = sy + 14 + k * 26
    f.text(900, yy + 14, name, 11, "end")
    f.rect(910, yy + 2, (a - 1) * 320, 16, col, "none", 0, 3)
    f.text(910 + (a - 1) * 320 + 6, yy + 15, f"{a}× / {b}×", 10.5, "start", "bold", col)
f.text(720, sy + 104, "MFlashKV：28–31 ms 选块+规划+读藏到计算后，只暴露 2.2–2.4 ms", 10.5, "start", "bold", GREEN)
f.text(60, sy + 132, "开源 MFlashKV（MIT，C++17）：", 12, "start", "bold", DARK)
f.chain(270, sy + 117, ["IoLink 独占一对 NVMe 队列", "submit_batches 发第一波", "finish_batches 收完剩余波次", "同一张图重放"], DARK, gap=22, size=11)
f.text(60, sy + 158, "每波 ≤ depth−1 条 · cid 在 [0, 65534] 回绕 · 写带 FUA · 写示例会覆盖块，只能用专用离线盘", 10.5, color=MUTED)

# ---------------- 账本 ----------------
Y = Y + 500 + 20
f.box(30, Y, W - 60, 92, "gray", 10)
f.text(48, Y + 26, "账本", 14, "start", "bold")
f.text(48, Y + 50, f"1M 会话：KV {KV_FULL:.0f} GiB 在 SSD，HBM 约 {M_FLASH:.1f} GiB · 1,024 次选择 → 294–311 块 · 命中 91.9–95.2% · 窗口 A_{{ℓ}} = T^{{MoE}}_{{ℓ−2}} + T^{{layer}}_{{ℓ−1}}", 12)
f.text(48, Y + 72, "预热 81.6% → 90.5%、读 −25% · 门铃整批 64 读 2.1× · finish 延后省 1.1–5.0 ms/步 · 768 会话 99.3%、停顿 1.7% vs 23.4%、1.71×", 12)
f.h = Y + 112
print(f.save(Path(__file__).with_name("m4-i4.svg")))

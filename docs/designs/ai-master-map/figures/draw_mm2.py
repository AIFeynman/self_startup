"""MM2 视觉语言模型：架构、训练、视频、token 效率与视觉任务（MM.3–MM.7）。
数字照抄 map.json；token 曲线、小字对比度、位置 id、事件命中率、字高用 numpy 现算，图上标“算得 / 示意 / 估算”。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import *  # noqa: F401,F403,E402
from mapfig import INK, MUTED, finish, lineage_panel, start  # noqa: E402
from mapgraph import graph_panel  # noqa: E402
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED  # noqa: E402

GRAY = "#8A94A6"
SEP = "#D5DAE1"
f, y = start("MM2", "贯穿例子：一张 2400×1800 订单截图问「右下角订单号是多少」，和一段 1 分钟 30 fps 的监控视频")

y = graph_panel(
    f, y, "MM2", "① 图谱：像素先被采样、压缩，再选一种接法进 LLM、分阶段训练；省 token 的每一步都在和小字精度拉扯",
    lanes=[("输入 · 采多少", 0, 1), ("压缩 · token 变少", 1, 2), ("接入 · 怎么进 LLM", 2, 3),
           ("训练 · 怎么教会看", 3, 4), ("落地 · 服务与任务", 4, 5)],
    pos={"MM.5.3": (0, 0), "MM.5.1": (0, 1), "MM.6.1": (0, 4),
         "MM.3.2": (1, 0), "MM.3.4": (1, 1), "MM.5.2": (1, 2), "MM.3.5": (1, 3), "MM.6.2": (1, 4),
         "MM.3.1": (2, 0), "MM.3.3": (2, 1), "MM.3.7": (2, 2), "MM.3.6": (2, 3), "MM.3.8": (2, 4),
         "MM.4.2": (3, 0), "MM.4.1": (3, 1), "MM.4.3": (3, 2), "MM.4.4": (3, 3), "MM.4.5": (3, 4), "MM.4.6": (3, 5),
         "MM.6.3": (4, 1), "MM.7.1": (4, 3), "MM.7.2": (4, 4)},
    edges=[("MM.5.1", "MM.5.3", "长视频改流水线", "evo"), ("MM.5.1", "MM.5.2", "采完再压时间", "use"),
           ("MM.6.1", "MM.6.2", "预算外再剪枝", "use"), ("MM.5.2", "MM.3.4", "帧对 × merge = 8×", "use"),
           ("MM.3.2", "MM.3.3", "被 MLP 取代", "evo"), ("MM.3.1", "MM.3.3", "拼进序列取代", "evo"),
           ("MM.3.3", "MM.3.4", "2×2 控 token", "use"), ("MM.3.7", "MM.5.2", "时间怎么标", "use"),
           ("MM.3.3", "MM.4.1", "投影先对齐", "use"), ("MM.4.1", "MM.4.2", "信息增益验收", "use"),
           ("MM.4.3", "MM.4.4", "解冻 + 文本回放", "use"), ("MM.3.6", "MM.4.4", "原生免切换点", "solve"),
           ("MM.3.6", "MM.3.8", "早融合 → 统一", "evo"), ("MM.4.5", "MM.4.6", "配方末端 RL", "use"),
           ("MM.3.5", "MM.3.6", "InternVL3 转原生", "evo"), ("MM.4.6", "MM.7.2", "RL 学带图思考", "use"),
           ("MM.7.2", "MM.7.1", "裁后再 OCR", "use")],
    cols=5, rows=6, card_w=178, row_gap=60, ids="MM.3–MM.7 · 22 个知识点")


def H(x, yy, s, col=INK, size=12.5, anchor="start"):
    f.text(x, yy, s, size, anchor, "bold", col)


def N(x, yy, s, col=MUTED, size=11, anchor="start", weight="normal"):
    f.text(x, yy, s, size, anchor, weight, col)


def poly(pts, col, sw=1.6, dash=False):
    f.path("M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in pts), col, sw, dash=dash)


def cell(x, yy, w, h, s, kind="gray", col=INK, size=10, hot=False, weight="bold"):
    fill, st = KIND[kind]
    f.rect(x, yy, w, h, fill, RED if hot else st, 1.6 if hot else 0.8, 3)
    if s:
        f.text(x + w / 2, yy + h / 2 + size * 0.36, s, size, "middle", weight, col, halo=False)
    return x + w


def heat(x, yy, m, cs, col=(31, 41, 55)):
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            v = float(np.clip(m[i, j], 0, 1))
            f.rect(x + j * cs, yy + i * cs, cs, cs, f"rgba{(*col, round(0.06 + 0.94 * v, 2))}", "none", 0, 0)


def shot(x, y_, w, h, hot=False):
    f.rect(x, y_, w, h, "#FFFFFF", GRAY, 1, 2)
    for k in range(int(h // 12) - 2):
        ww = w * (0.35 + 0.4 * ((k * 37) % 10) / 10)
        f.rect(x + w * 0.06, y_ + 8 + k * 12, ww, 3.5, SEP, "none")
    f.rect(x + w * 0.66, y_ + h * 0.8, w * 0.28, h * 0.1, "#1F2937", RED if hot else "none", 1.4, 1)


# ================= ② 连接器 =================
H2 = 760
y0 = y
c = f.section(y, H2, "② 连接器：固定 query 只给 32 个 token，MLP 给满 576，merger 拼成 144；不做平均才保住小字",
              "MM.3.1 · MM.3.2 · MM.3.3 · MM.3.4 · MM.3.5")
H(60, c + 8, "a. 进 LLM 的视觉 token 数随图像边长怎么涨（同一坐标，patch = 14，算得）")
PX0, PX1, PY0, PY1 = 110, 560, c + 34, c + 254
s_lo, s_hi = 224, 1344
sx = lambda s: PX0 + (s - s_lo) / (s_hi - s_lo) * (PX1 - PX0)  # noqa: E731
ly = lambda v: PY1 - (math.log10(v) - 1) / 3.2 * (PY1 - PY0)  # noqa: E731
for v in [10, 100, 1000, 10000]:
    f.line(PX0, ly(v), PX1, ly(v), "#EEF0F3", 0.8)
    N(PX0 - 6, ly(v) + 4, f"{v:,}", MUTED, 9.5, "end")
f.line(PX0, PY1, PX1, PY1, GRAY)
f.line(PX0, PY0, PX0, PY1, GRAY)
for s in [224, 448, 672, 896, 1120, 1344]:
    N(sx(s), PY1 + 14, f"{s}²", MUTED, 9.5, "middle")
N(PX1, PY1 + 28, "图像边长（像素）", MUTED, 9.5, "end")
N(PX0 - 6, PY0 - 8, "token（对数）", MUTED, 9.5, "end")
ss = np.arange(s_lo, s_hi + 1, 8)
mlp = (ss / 14) ** 2
mrg = (ss / 28) ** 2
tiles = np.minimum(np.ceil(ss / 448) ** 2, 12)
ivl = 256 * (tiles + (tiles > 1))
curves = [(mlp, PURPLE, False, 2.2), (mrg, GREEN, False, 2.4), (ivl, BLUE, True, 1.6),
          (np.full_like(ss, 256.0), ORANGE, True, 1.4), (np.full_like(ss, 64.0), GRAY, True, 1.4), (np.full_like(ss, 32.0), RED, False, 1.8)]
for arr, col_, dash, sw in curves:
    poly([(sx(a), ly(b)) for a, b in zip(ss, arr)], col_, sw, dash)
N(sx(1300), ly((1300 / 14) ** 2) + 18, "LLaVA-1.5 MLP：(s/14)²", PURPLE, 10, "end", "bold")
N(sx(1340), ly(520), "2×2 merger：(s/28)² = MLP 的 1/4", GREEN, 10, "end", "bold")
N(sx(236), ly(5000), "蓝虚线 InternVL：448² 切片 ×256", BLUE, 10, "start", "bold")
N(sx(236), ly(5000) + 14, "（1–12 片 + 缩略图，阶梯上涨）", BLUE, 9.5)
N(PX1 - 4, ly(256) + 14, "Qwen-VL 重采样 256", ORANGE, 10, "end", "bold")
N(PX1 - 4, ly(64) - 6, "Flamingo 64 latent（只作 K/V，序列里 0 个）", GRAY, 10, "end", "bold")
N(PX1 - 4, ly(32) + 14, "BLIP-2 Q-Former 固定 32", RED, 10, "end", "bold")
f.line(sx(336), PY0, sx(336), PY1, DARK, 1, dash=True)
for v, col_ in [(576, PURPLE), (144, GREEN)]:
    f.dot(sx(336), ly(v), 3.5, col_, col_)
    N(sx(336) + 6, ly(v) + 4, f"{v}", col_, 10, weight="bold")
N(sx(336) + 4, PY0 + 10, "336²（LLaVA-1.5）", DARK, 9.5, weight="bold")
f.verdict(60, c + 302, False, "固定 query：图再大也只有 32 个 → 1344² 的小字被压没（OCR 明显弱）", 10.5)
f.verdict(60, c + 322, True, "随像素增长：小字留得住，但 1344² 时 MLP 9,216 个 → 必须配 merger / 预算", 10.5)

# b. 同一输入的小字保留
RX = 610
f.line(RX - 22, c + 4, RX - 22, c + 330, SEP, 1, dash=True)
H(RX, c + 8, "b. 同一块 24×24 patch 特征（右下角是一行 1 格宽的小字）")
H(RX, c + 26, "四种接法各自能还原出什么（numpy 算得）", INK, 11.5)
rng = np.random.default_rng(0)
img = 0.18 + 0.05 * rng.random((24, 24))
yy_, xx_ = np.mgrid[0:24, 0:24]
img += 0.45 * np.exp(-((yy_ - 8) ** 2 + (xx_ - 8) ** 2) / 30)
txt = np.zeros((24, 24), bool)
txt[19, 13:23:2] = True
txt[20, 14:23:3] = True
img[txt] = 0.95
avg = img.reshape(12, 2, 12, 2).mean((1, 3)).repeat(2, 0).repeat(2, 1)
q32 = img.reshape(4, 6, 8, 3).mean((1, 3)).repeat(6, 0).repeat(3, 1)
reg = (slice(18, 22), slice(12, 24))


def contrast(m):
    return float(m[reg].std() / img[reg].std())


cs = 4.6
panels = [("原 576 patch", img, 1.0, INK, ""), ("2×2 拼接 → MLP", img, 1.0, GREEN, "144 token，每个带 4×d 维"),
          ("2×2 平均池化", avg, contrast(avg), ORANGE, "144 token"), ("32 槽（示意）", q32, contrast(q32), RED, "每槽平均 18 个 patch")]
for k, (nm, m, ctr, col_, sub) in enumerate(panels):
    gx = RX + k * 134
    gy = c + 40
    H(gx, gy + 12, nm, col_, 10.5)
    heat(gx, gy + 20, m, cs)
    f.rect(gx + 12 * cs, gy + 20 + 18 * cs, 12 * cs, 4 * cs, "none", RED, 1, 0)
    if k == 1:
        for t in range(1, 12):
            f.line(gx + t * 2 * cs, gy + 20, gx + t * 2 * cs, gy + 20 + 24 * cs, "#FFFFFF", 0.4)
            f.line(gx, gy + 20 + t * 2 * cs, gx + 24 * cs, gy + 20 + t * 2 * cs, "#FFFFFF", 0.4)
    N(gx, gy + 150, f"小字对比度 {ctr * 100:.0f}%", col_, 10.5, weight="bold")
    N(gx, gy + 166, sub, MUTED, 9.5)
N(RX, c + 230, "红框 = 小字区；对比度 = 区内标准差 / 原图区内标准差", MUTED, 10)
N(RX, c + 248, "拼接不丢信息：4 个 patch 的向量并排进 MLP，由网络自己学怎么融", GREEN, 10.5, weight="bold")
N(RX, c + 266, "平均：1 格宽的笔画和背景被抹平；32 槽：一槽盖住 3×6 块，字直接消失", RED, 10.5, weight="bold")
N(RX, c + 284, "Q-Former 是学出来的注意力加权，不是块平均；这里只示意“固定槽数”的瓶颈", MUTED, 10)
N(RX, c + 302, "M4 再进一步：4 个先各过 MLP_{proj}，再拼起来过 MLP_{merge}", GREEN, 10.5, weight="bold")

# c. 三个机制
by = c + 346
f.line(48, by - 10, 1152, by - 10, SEP, 1, dash=True)
H(60, by + 8, "c. 三种“不破坏 LLM”的接入机制")
H(60, by + 30, "Flamingo：y = x + tanh(α)·XAttn(x, V)", INK, 11)
al = np.linspace(0, 3, 40)
GX, GY, GW, GHh = 70, by + 42, 200, 70
f.line(GX, GY + GHh, GX + GW, GY + GHh, GRAY)
f.line(GX, GY, GX, GY + GHh, GRAY)
poly([(GX + a / 3 * GW, GY + GHh - math.tanh(a) * GHh) for a in al], GREEN, 2)
f.dot(GX, GY + GHh, 4, RED, RED)
N(GX + 6, GY + GHh - 8, "α₀ = 0 → 门 0 → y = x，起点就是原 LLM", RED, 9.5, weight="bold")
N(GX + GW, GY + 10, "tanh(α) → 1", GREEN, 9.5, "end", weight="bold")
N(GX + GW / 2, GY + GHh + 14, "训练中 α 增大，视觉才渐渐注入", MUTED, 9.5, "middle")
N(60, by + 148, "64 个 latent 只当 K / V；视觉不进 LLM 自注意力", MUTED, 10)
PX = 340
H(PX, by + 30, "LLaVA：<image> 展开成 64 个 <|image_pad|>，嵌入被覆盖", INK, 11)
for k in range(68):
    img_ = k < 64
    f.rect(PX + k * 5.4, by + 44, 5, 30, "#ECE6FA" if img_ else "#F6F7F9", PURPLE if img_ else GRAY, 0.5)
N(PX + 32 * 5.4, by + 90, "(68, 768) 前 64 行 ← MLP(ViT 特征)", PURPLE, 10, "middle", "bold")
N(PX + 64 * 5.4 + 2, by + 90, "这是什么？", MUTED, 9.5)
N(PX, by + 110, "minimind-v：LN → Linear → GELU → Linear，768 → 768，改动 < 50 行", MUTED, 10)
N(PX, by + 128, "视觉 token 直接参与因果自注意力 → 开源主流", GREEN, 10, weight="bold")
N(PX, by + 146, "坑：get_image_embeddings 有 no_grad，解冻视觉塔梯度恒 0", RED, 10)
MX = 790
H(MX, by + 30, "M4 merger：序列化顺序决定谁和谁拼", INK, 11)
gc = ["#CC5B83", BLUE, GREEN, ORANGE]
for g, (order, ok) in enumerate([("raster", False), ("win", True)]):
    gx = MX + g * 170
    for a in range(4):
        for b in range(4):
            idx = a * 4 + b if order == "raster" else ((a // 2) * 2 + b // 2) * 4 + (a % 2) * 2 + b % 2
            f.rect(gx + b * 21, by + 42 + a * 21, 20, 20, gc[idx // 4], "none", 0, 2, op=0.55)
            N(gx + b * 21 + 10, by + 56 + a * 21, str(idx), INK, 9, "middle", "bold")
    f.verdict(gx, by + 146, ok, "光栅序：1×4 条带" if not ok else "(t,h_{blk},w_{blk},h_{m},w_{m})：2×2", 9.5)
N(MX + 127, by + 74, "同色 = 拼成", MUTED, 9.5, "middle")
N(MX + 127, by + 88, "1 个 token", MUTED, 9.5, "middle")

# d. 改进
ry = by + 170
f.line(48, ry - 10, 1152, ry - 10, SEP, 1, dash=True)
H(60, ry + 8, "d. 连接器怎么演进（每行对准前一个的弱点）")
imp = [("Perceiver / Flamingo 2022", "任意多视觉特征压成 64 latent，层间门控 XAttn，LLM 冻住", "图文交错 few-shot", GRAY),
       ("BLIP-2 Q-Former 2023", "32 个可学习 query 交叉注意；InstructBLIP 把指令也喂进 Q-Former", "可训参数少，泛化更好", RED),
       ("LLaVA → 1.5 2023–24", "对着“固定瓶颈丢小字”：单 Linear 256 个 → 2 层 MLP 576 个", "简单 MLP 超过 Q-Former", PURPLE),
       ("Qwen2-VL / InternVL 2024", "对着“token 太多”：2×2 merger；pixel shuffle 448² 切片 1,024 → 256", "4× 压缩、保空间结构", GREEN),
       ("DeepStack / M4 2025–26", "对着“只用最后一层”：中间层注入 LLM 前几层；M4 先投影后合并", "细粒度更好；图 4×、视频 8×", BLUE)]
for k, (nm, what, eff, col_) in enumerate(imp):
    yy = ry + 20 + k * 28
    f.rect(60, yy, 186, 21, col_, "none", 0, 10, op=0.14)
    N(68, yy + 15, nm, col_, 10, weight="bold")
    N(258, yy + 15, what, INK, 10.5)
    N(1140, yy + 15, "→ " + eff, GREEN, 10.5, "end", "bold")
y = y0 + H2 + 20

# ================= ③ 序列布局与融合 =================
H3 = 610
y0 = y
c = f.section(y, H3, "③ 进了序列怎么排：同一段视频，四家给出四种位置 id；M4 只用 1D 连续 id + 每帧一对边界 token，从第一步就图文混训",
              "MM.3.7 · MM.3.6 · MM.3.8")
H(60, c + 8, "a. 同一段视频「问 题 + 2 个压缩帧（各 2×2 token，第 0 s、第 4 s）+ 答」，四种布局下每个 token 的位置 id（算得）")
V0 = [("v", (0, r, q)) for r in range(2) for q in range(2)]
V1 = [("v", (1, r, q)) for r in range(2) for q in range(2)]
Q, A = [("t", "问"), ("t", "题")], [("t", "答")]
lay_m4 = Q + [("b", "⟨")] + V0 + [("b", "⟩"), ("b", "⟨")] + V1 + [("b", "⟩")] + A
lay_qw = Q + [("b", "⟨")] + V0 + V1 + [("b", "⟩")] + A
lay_q3 = Q + [("b", "⟨"), ("ts", "<0 s>")] + V0 + [("ts", "<4 s>")] + V1 + [("b", "⟩")] + A


def mrope(lay, tstep):
    out, p, vstart, last = [], 0, None, 0
    for kind, v in lay:
        if kind == "v":
            if vstart is None:
                vstart = p
            fr, r, q = v
            t_ = vstart + fr * tstep
            out.append(f"{t_},{vstart + r},{vstart + q}")
            last = max(last, t_, vstart + r, vstart + q)
            p = last + 1
        else:
            vstart = None
            out.append(str(p))
            p += 1
    return out


CW_ = 50
SX = 186
rowsA = [("M4：1D RoPE", lay_m4, [str(i) for i in range(len(lay_m4))], GREEN, ["每个压缩帧一对边界", "时空交给 ViT 内 3D RoPE"]),
         ("Qwen2-VL：M-RoPE", lay_qw, mrope(lay_qw, 1), BLUE, ["视觉带 (t, h, w) 三路 id", "文字三路相同，可读 h / w"]),
         ("Qwen2.5-VL：绝对时间", lay_qw, mrope(lay_qw, 8), PURPLE, ["t 按秒数拉开（示意 0.5 s", "一格）→ 能答“第几秒”"]),
         ("Qwen3-VL：文字时间戳", lay_q3, [str(i) for i in range(len(lay_q3))], ORANGE, ["时间写成文字 token", "插在每帧前，兼容性最好"])]
for k, (nm, lay, ids, col_, note) in enumerate(rowsA):
    yy = c + 26 + k * 50
    H(SX - 10, yy + 16, nm, col_, 11, "end")
    for i, ((kind, v), s) in enumerate(zip(lay, ids)):
        kd = {"t": "gray", "b": "attn", "v": "purple", "ts": "norm"}[kind]
        lab = v if kind != "v" else ""
        cell(SX + i * CW_, yy, CW_ - 3, 22, lab, kd, DARK if kind == "ts" else (ORANGE if kind == "b" else INK), 9.5)
        N(SX + i * CW_ + (CW_ - 3) / 2, yy + 36, s, col_, 9 if "," in s else 10, "middle", "bold")
    for j, s in enumerate(note):
        N(SX + 15 * CW_ + 6, yy + 10 + j * 15, s, col_, 9.5, weight="bold" if j == 0 else "normal")
f.chain(60, c + 236, ["Qwen2-VL 三路 id，管理复杂", "2.5：t 换绝对秒", "3：退回文字时间戳", "M4：LM 侧最简"], BLUE, 16, 10)
N(60, c + 278, "M4 布局实测：10 帧视频 → 5 个压缩帧 → 5 对边界 token（每个压缩帧一对，不是每段一对），1D id 连续", GREEN, 10.5, weight="bold")

# b. 原生 vs 晚融合
by = c + 296
f.line(48, by - 10, 1152, by - 10, SEP, 1, dash=True)
H(60, by + 8, "b. 原生 vs 晚融合：文本验证 loss（课内冒烟 100 步，同数据只改顺序）")
gx, gy, gw, gh = 100, by + 28, 380, 150


def py_(v):
    return gy + gh - (v - 1.5) / 1.3 * gh


f.line(gx, gy + gh, gx + gw, gy + gh, GRAY)
f.line(gx, gy, gx, gy + gh, GRAY)
for v in (1.5, 2.0, 2.5):
    N(gx - 6, py_(v) + 4, f"{v}", MUTED, 9.5, "end")
f.rect(gx, gy, gw / 2, gh, "#F6F7F9", "none", 0, 0, op=0.8)
N(gx + gw / 4, gy + 14, "晚融合：前半纯文本", MUTED, 9.5, "middle")
N(gx + gw * 0.75, gy + gh - 8, "后半接视觉、图文训练", MUTED, 9.5, "middle")
f.line(gx + gw / 2, gy, gx + gw / 2, gy + gh, RED, 1, dash=True)
f.dot(gx + gw / 2, py_(1.98), 4, RED, RED)
f.dot(gx + gw, py_(2.59), 4, RED, RED)
f.line(gx + gw / 2, py_(1.98), gx + gw, py_(2.59), RED, 1.8)
N(gx + gw / 2 - 6, py_(1.98) + 14, "切换点 1.98", RED, 10, "end", "bold")
N(gx + gw - 10, py_(2.59) - 8, "晚融合末尾 2.59", RED, 10, "end", "bold")
f.dot(gx + gw, py_(1.74), 4, GREEN, GREEN)
N(gx + gw - 10, py_(1.74) - 8, "原生末尾 1.74", GREEN, 10, "end", "bold")
N(gx, gy + gh + 16, "只连了 3 个实测点；图文准确率两组冒烟期都为 0", MUTED, 9.5)
N(gx, gy + gh + 32, "补救：后半程每 5 步 1 步纯文本（20%）；论文未报 M4 原生 vs 晚融合数字", MUTED, 9.5)
VX = 520
H(VX, by + 30, "为什么原生更稳", INK, 11)
f.verdict(VX, by + 52, False, "晚融合：切换点视觉 loss 大梯度冲掉文本能力", 10.5)
f.verdict(VX, by + 72, True, "原生：第一步就混图文视频，无切换点", 10.5)
f.verdict(VX, by + 92, True, "scaling law：同算力早融合不劣、更省参数", 10.5)
N(VX, by + 116, "M4 配套：CoCa 预训练 ViT 压住 projector", GREEN, 10, weight="bold")
N(VX, by + 132, "初期噪声；模态分离 MoE 负载均衡", GREEN, 10, weight="bold")
N(VX, by + 152, "InternVL3 / Chameleon / M4 走原生", MUTED, 10)

# c. 统一生成：同一序列的注意力 mask
UX = 800
f.line(UX - 20, by - 4, UX - 20, y0 + H3 - 16, SEP, 1, dash=True)
H(UX, by + 8, "c. 统一理解 + 生成：同一序列「文 4 + 图 4」")
for g, (nm, bidir, loss, col_) in enumerate([("Chameleon / Emu3", False, "全 next-token CE", GRAY),
                                             ("Transfusion / Show-o", True, "文 CE + 图扩散", ORANGE)]):
    gx0 = UX + g * 176
    H(gx0, by + 30, nm, col_, 10.5)
    ms = 14
    for i in range(8):
        for j in range(8):
            vis = j <= i or (bidir and i >= 4 and j >= 4)
            extra = bidir and i >= 4 and j >= 4 and j > i
            fill = (ORANGE if extra else (GRAY if i < 4 else PURPLE)) if vis else "#F3F4F6"
            f.rect(gx0 + j * ms, by + 40 + i * ms, ms - 1, ms - 1, fill, "none", 0, 1, op=0.75 if vis else 1)
    N(gx0, by + 40 + 8 * ms + 14, loss, col_, 10, weight="bold")
N(UX, by + 186, "橙 = 图内双向多看到的“未来”；行 = query", MUTED, 9.5)
N(UX, by + 204, "Chameleon 需 QK-Norm + z-loss；Emu3 512² → 4,096 token", MUTED, 9.5)
N(UX, by + 220, "Janus：理解 SigLIP、生成 VQ，两套编码共享主干", BLUE, 9.5, weight="bold")
N(UX, by + 236, "BAGEL：MoT；理解仍普遍弱于专用 VLM", MUTED, 9.5)
y = y0 + H3 + 20

# ================= ④ 训练配方流程 =================
H4 = 700
y0 = y
c = f.section(y, H4, "④ 训练流程：晚融合五段，先冻两头只训投影、SFT 只算助手回复；M4 把前三段并成一段",
              "MM.4.1 · MM.4.2 · MM.4.3 · MM.4.4 · MM.4.5 · MM.4.6")
stg = [("对齐", "LLaVA 阶段 1"), ("多模态预训练", "交错文档 / OCR / 视频"), ("长上下文", "长文档、长视频"),
       ("指令 SFT", "多轮图文问答"), ("偏好 / RL", "降幻觉、视觉推理")]
LX, CWs = 190, 192
xs_ = [LX + k * CWs for k in range(5)]
rowsY = {"mod": 40, "ratio": 96, "lr": 150, "data": 206, "loss": 258, "mon": 316}
labels = [("可训模块", "mod"), ("可训比例", "ratio"), ("学习率", "lr"), ("数据配比", "data"), ("loss 算在哪", "loss"), ("看什么指标", "mon")]
for nm, key in labels:
    H(170, c + rowsY[key] + 16, nm, INK, 11, "end")
    f.line(60, c + rowsY[key] - 6, xs_[-1] + CWs - 10, c + rowsY[key] - 6, "#EEF0F3", 0.8)
for k, (nm, sub) in enumerate(stg):
    x0 = xs_[k]
    f.rect(x0, c + 2, CWs - 14, 28, KIND["idx"][0] if k != 0 else KIND["attn"][0], GREEN if k else ORANGE, 1.2, 6)
    H(x0 + 8, c + 15, f"{k + 1}. {nm}", INK, 11)
    N(x0 + 8, c + 27, sub, MUTED, 9)
    if k < 4:
        f.arrow(x0 + CWs - 13, c + 16, x0 + CWs - 1, c + 16, INK, 1.2)
mods = [("❄", "🔥", "❄"), ("🔥", "🔥", "🔥"), ("🔥", "🔥", "🔥"), ("❄", "🔥", "🔥"), ("❄", "🔥", "🔥")]
for k, st in enumerate(mods):
    for m, (mn, s_) in enumerate(zip(["ViT", "投影", "LLM"], st)):
        hot = s_ == "🔥"
        half = k in (1, 2) and m == 0
        fill, stc = KIND["idx"] if hot and not half else ("#F6F7F9", GRAY)
        f.rect(xs_[k] + m * 58, c + rowsY["mod"], 52, 38, fill, stc, 1.2, 4, dash=half)
        H(xs_[k] + m * 58 + 26, c + rowsY["mod"] + 16, mn, INK, 10, "middle")
        N(xs_[k] + m * 58 + 26, c + rowsY["mod"] + 31, "大模型才训" if half else ("训练" if hot else "冻结"),
          DARK if half else (GREEN if hot else RED), 9, "middle", "bold")
for k, (v, lab, col_) in enumerate([(0.7, "0.7%（118 万 / 1.6 亿）", GREEN), (100, "全参", BLUE), (100, "全参", BLUE),
                                    (41, "41%（全解冻，ViT 95M 冻）", ORANGE), (41, "同 SFT", GRAY)]):
    bw = max(2, (CWs - 30) * v / 100)
    f.rect(xs_[k], c + rowsY["ratio"] + 4, CWs - 30, 14, "#F3F4F6", "none", 0, 3)
    f.rect(xs_[k], c + rowsY["ratio"] + 4, bw, 14, col_, "none", 0, 3, op=0.85)
    N(xs_[k], c + rowsY["ratio"] + 34, lab, col_, 9.5, weight="bold")
N(xs_[1] + CWs - 40, c + rowsY["ratio"] + 46, "minimind-v 数字；工业 7B+ 常全参解冻甚至联训 ViT", MUTED, 9, "middle")
lrv = [(4e-4, "4e-4", GREEN), (None, "工业配方各异", GRAY), (None, "", GRAY), (1e-5, "5e-6 ~ 1e-5", GREEN), (None, "沿用 SFT 量级", GRAY)]
lx = lambda v: (math.log10(v) + 6) / 3 * (CWs - 30)  # noqa: E731
for k, (v, lab, col_) in enumerate(lrv):
    yy = c + rowsY["lr"]
    if v:
        f.rect(xs_[k], yy + 4, lx(v), 14, col_, "none", 0, 3, op=0.85)
        N(xs_[k] + lx(v) + 4, yy + 16, lab, col_, 9.5, weight="bold")
    else:
        N(xs_[k], yy + 16, lab, col_, 9.5)
f.rect(xs_[3], c + rowsY["lr"] + 24, lx(5e-5), 6, RED, "none", 0, 2, op=0.8)
N(xs_[3] + lx(5e-5) + 4, c + rowsY["lr"] + 31, "5e-5：<think> 循环", RED, 9, weight="bold")
N(xs_[0], c + rowsY["lr"] + 40, "解冻 LLM 时须降到 1e-5 以下", RED, 9)
mixes = [[(100, "#CC5B83", "caption")],
         [(40, BLUE, "交错"), (25, "#CC5B83", "cap"), (20, ORANGE, "OCR"), (15, PURPLE, "视频")],
         [(50, BLUE, "长交错"), (30, PURPLE, "长视频"), (20, GRAY, "文本")],
         [(92, GREEN, "视觉指令 92%"), (8, GRAY, "")],
         [(50, RED, "偏好对"), (50, DARK, "可验证题")]]
for k, mx in enumerate(mixes):
    f.stacked(xs_[k], c + rowsY["data"], CWs - 30, 20, mx, show_pct=False)
N(xs_[1], c + rowsY["data"] + 34, "MMC4 5.7 亿图 / 1 亿文档；OBELICS 1.41 亿网页", MUTED, 9)
N(xs_[3], c + rowsY["data"] + 34, "290 万条，纯文本 8% 保语言", GRAY, 9, weight="bold")
N(xs_[1] - 6, c + rowsY["data"] + 48, "预训练、长上下文两列的配比为示意", MUTED, 9)
lm = [("cap", [0, 0, 1, 1, 1, 1]), ("all", [0, 1, 1, 1, 1, 1]), ("all", [0, 1, 1, 1, 1, 1]), ("ast", [0, 0, 0, 1, 1, 1]), ("dpo", [0, 0, 0, 1, 1, 1])]
for k, (kind, mask) in enumerate(lm):
    yy = c + rowsY["loss"]
    for i, on in enumerate(mask):
        kd = "purple" if i == 0 else ("gray" if not on else "idx")
        cell(xs_[k] + i * 24, yy + 2, 21, 18, "", kd, hot=False)
        N(xs_[k] + i * 24 + 10.5, yy + 34, "算" if on else "✗", GREEN if on else MUTED, 9, "middle", "bold")
N(xs_[0], c + rowsY["loss"] + 48, "紫 = 图像占位，任何阶段都不算", PURPLE, 9)
N(xs_[3], c + rowsY["loss"] + 48, "user / 占位 = −100，只算助手回复", GREEN, 9, weight="bold")
N(xs_[4], c + rowsY["loss"] + 48, "chosen 推高、rejected 压低", RED, 9)
mon = [("图像信息增益 Δ", PURPLE), ("图文 + 纯文本双验证", BLUE), ("长度外推不掉", BLUE), ("双验证集；模板逐字符 diff", GREEN), ("幻觉率；推理正确率", RED)]
for k, (s, col_) in enumerate(mon):
    N(xs_[k], c + rowsY["mon"] + 16, s, col_, 9.5, weight="bold")
N(xs_[0], c + rowsY["mon"] + 32, "Δ = L(配错图) − L(配对图)", PURPLE, 9)
N(xs_[0], c + rowsY["mon"] + 46, "训练 loss 被语法 token 稀释", MUTED, 9)
N(xs_[1], c + rowsY["mon"] + 32, "验证集按图切分，防中英双描述泄漏", MUTED, 9)
# M4 合并条
my = c + 376
f.rect(xs_[0], my, 3 * CWs - 14, 24, "#DFF3E4", GREEN, 1.4, 12)
H(xs_[0] + 10, my + 16, "不设对齐：CoCa ViT + 从零 projector + LLM 第一步联训，ViT lr = LLM/10，24K", GREEN, 10)
H(60, my + 16, "M4 原生", GREEN, 11)
f.verdict(xs_[3], my + 16, False, "刚接随机 projector 就全参解冻：几百步冲坏对话", 10)
N(xs_[0], my + 42, "M4 数据：图像过滤、去重、图文相关性打分；专造 alt-text、grounding、OCR、视频、GUI、视觉代码", MUTED, 9.5)

# b. 同一回答的偏好信号
py0 = c + 440
f.line(48, py0 - 10, 1152, py0 - 10, SEP, 1, dash=True)
H(60, py0 + 8, "b. 同一个回答「图里有 2 只猫 和 1 个红色飞盘」（飞盘是幻觉），四种偏好 / 奖励把梯度给到哪些 token（示意）")
toks = ["图里", "有", "2", "只猫", "和", "1个", "红色", "飞盘"]
bad = {5, 6, 7}
schemes = [("响应级 DPO", [1] * 8, RED, "整句 rejected 一起压，对的“2 只猫”也被罚"),
           ("RLHF-V 段级纠正", [1 if i in bad else 0 for i in range(8)], GREEN, "只改错段，幻觉率显著下降、数据效率高"),
           ("LLaVA-RLHF 事实增强", [0.6] * 8, ORANGE, "奖励模型额外看 caption，标量分摊到整句"),
           ("GRPO 可验证奖励", [0.4] * 8, PURPLE, "几何 / 图表题答案对错，组内比较；收益来源有争议")]
for k, (nm, w_, col_, note) in enumerate(schemes):
    yy = py0 + 24 + k * 34
    H(208, yy + 15, nm, col_, 10.5, "end")
    for i, t in enumerate(toks):
        a = w_[i]
        f.rect(218 + i * 52, yy, 48, 22, col_ if a else "#F3F4F6", RED if i in bad else "none", 1.2 if i in bad else 0, 3, op=0.15 + 0.6 * a if a else 1)
        N(218 + i * 52 + 24, yy + 15, t, INK, 9.5, "middle", "bold")
    N(650, yy + 15, note, col_, 10, weight="bold")
N(60, py0 + 166, "MPO（InternVL2.5）：偏好 + 质量 + 生成三项混合损失，推理与综合能力提升", BLUE, 10, weight="bold")
y = y0 + H4 + 20

# ================= ⑤ 视频与 token 预算 =================
H5 = 706
y0 = y
c = f.section(y, H5, "⑤ token 预算：fps 越高越不漏事件但 token 线性涨；截图降分辨率，小字掉进断崖",
              "MM.5.1 · MM.5.2 · MM.5.3 · MM.6.1 · MM.6.2 · MM.7.2")
per = (252 // 28) * (448 // 28)
H(60, c + 8, f"a. 1 分钟视频（每帧 {per} token）：fps 决定 token 和能否撞上事件（算得）")
AX0, AX1, AY0, AY1 = 110, 560, c + 34, c + 234
fx = lambda v: AX0 + (math.log10(v) + 1) / math.log10(300) * (AX1 - AX0)  # noqa: E731
ty = lambda v: AY1 - (math.log10(v) - 2) / 3.2 * (AY1 - AY0)  # noqa: E731
py2 = lambda p: AY1 - p * (AY1 - AY0)  # noqa: E731
for v in [1e2, 1e3, 1e4, 1e5]:
    f.line(AX0, ty(v), AX1, ty(v), "#EEF0F3", 0.8)
    N(AX0 - 6, ty(v) + 4, f"{v:,.0f}", MUTED, 9.5, "end")
f.line(AX0, AY1, AX1, AY1, GRAY)
f.line(AX0, AY0, AX0, AY1, GRAY)
f.line(AX1, AY0, AX1, AY1, GRAY)
for p in [0, 0.5, 1]:
    N(AX1 + 6, py2(p) + 4, f"{p * 100:.0f}%", RED, 9.5)
for v in [0.1, 0.5, 1, 2, 5, 10, 30]:
    N(fx(v), AY1 + 14, f"{v:g}", MUTED, 9.5, "middle")
N(AX1, AY1 + 28, "采样 fps（对数）", MUTED, 9.5, "end")
N(AX0 - 6, AY0 - 8, "token", MUTED, 9.5, "end")
N(AX1 + 6, AY0 - 8, "命中率", RED, 9.5)
fps = np.logspace(-1, math.log10(30), 60)
tok_img = 60 * fps * per
tok_pair = tok_img / 2
hit = np.minimum(1, 0.3 * fps)
f.rect(AX0, ty(1e5), AX1 - AX0, ty(32768) - ty(1e5), "#FDE2E1", "none", 0, 0, op=0.6)
N(AX0 + 6, ty(32768) - 6, "超出 32K 上下文（示意预算）", RED, 9.5, weight="bold")
poly([(fx(a), ty(b)) for a, b in zip(fps, tok_img)], ORANGE, 2)
poly([(fx(a), ty(b)) for a, b in zip(fps, tok_pair)], GREEN, 2.4)
poly([(fx(a), py2(b)) for a, b in zip(fps, hit)], RED, 1.8, dash=True)
N(fx(0.6), ty(60 * 0.6 * per) - 8, "逐帧当图", ORANGE, 10, "end", "bold")
N(fx(1.2), ty(60 * 1.2 * per / 2) + 18, "帧对（temporal 2）：少一半", GREEN, 10, "start", "bold")
N(fx(0.75), py2(0.3 * 0.75) + 18, "均匀采样撞上 0.3 s 事件的概率 = min(1, 0.3·fps)", RED, 10, "start", "bold")
for v, lab in [(8 / 60, "均匀 8 帧"), (2, "2 fps")]:
    f.line(fx(v), AY0, fx(v), AY1, DARK, 0.9, dash=True)
    N(fx(v) + 3, AY0 + 10, lab, DARK, 9.5, weight="bold")
N(60, c + 278, f"均匀 8 帧：命中 {0.3 * 8 / 60 * 100:.0f}%；2 fps：命中 60%、帧对 {60 * per:,} token；逐帧 30 fps 要 {1800 * per:,}", INK, 10.5, weight="bold")
N(60, c + 296, "M4 帧对：2×14×14×3 = 1,176 维 → 无 bias 线性层 ≡ Conv3d", MUTED, 10)
N(60, c + 312, "再 2×2 merge → 视频 8×（7 帧补 1 帧只有 7×）", MUTED, 10)
# 采样策略
TX = 610
f.line(TX - 22, c + 4, TX - 22, c + 310, SEP, 1, dash=True)
H(TX, c + 8, "b. 同一条 60 s 时间轴，四种选帧（都只给 8 帧）")
TW = 500
ev = 37.2
chg = [3, 14, 15, 26, 37.3, 37.5, 48, 55]
strat = [("均匀", [(k + 0.5) * 7.5 for k in range(8)], False, "间隔 7.5 s，漏掉"),
         ("关键帧 / 动态 fps", chg, True, "帧差、镜头切分处多采"),
         ("查询相关（SeViLA）", [10, 36.8, 37.1, 37.4, 37.7, 38, 50, 58], True, "按问题检索帧，同帧数更准"),
         ("长视频流水线", [36.9, 37.0, 37.1, 37.2, 37.3, 37.4, 37.5, 37.6], True, "字幕 + 镜头索引 → 定位后局部高帧率")]
for k, (nm, fr, ok, note) in enumerate(strat):
    yy = c + 34 + k * 54
    H(TX, yy + 4, nm, INK, 10.5)
    f.verdict(TX + 150, yy + 4, ok, note, 10)
    f.rect(TX, yy + 12, TW, 12, "#F6F7F9", GRAY, 0.8, 2)
    f.rect(TX + ev / 60 * TW, yy + 10, 0.3 / 60 * TW + 2, 16, RED, "none")
    for t in fr:
        f.line(TX + t / 60 * TW, yy + 8, TX + t / 60 * TW, yy + 28, GREEN if ok else BLUE, 1.6)
N(TX + ev / 60 * TW, c + 260, "红 = 37.2 s 处 0.3 s 事件", RED, 9.5, "middle", "bold")
N(TX, c + 280, "对照：Gemini 1.5 百万上下文直读（强、贵）", MUTED, 9.5)
N(TX + 250, c + 280, "MovieChat 流式记忆（显存恒定）", MUTED, 9.5)
N(TX, c + 300, "端到端小 VLM 计数、运动方向、精确定时弱 → 拆成单帧感知 + 代码统计", MUTED, 9.5)

# c. 同一截图：token vs 字高
cy = c + 330
f.line(48, cy - 10, 1152, cy - 10, SEP, 1, dash=True)
H(60, cy + 8, "c. 同一张 2400×1800 截图、24 px 订单号：各种省 token 办法落在「token × 字高」哪里（算得）")
hw_ = 2400 * 1800
low_, crop_ = round(1200 * 900 / 1024), round(600 * 300 / 1024)
full = hw_ / 1024
CX0, CX1, CY0, CY1 = 110, 640, cy + 34, cy + 274
cx_ = lambda v: CX0 + (math.log10(v) - 1) / 2.8 * (CX1 - CX0)  # noqa: E731
cyv = lambda h: CY1 - h / 26 * (CY1 - CY0)  # noqa: E731
f.rect(CX0, cyv(8), CX1 - CX0, CY1 - cyv(8), "#FDE2E1", "none", 0, 0, op=0.7)
N(CX1 - 6, CY1 - 8, "字高 < 8 px（半个 16 px patch）：OCR 断崖区", RED, 10, "end", "bold")
f.line(CX0, CY1, CX1, CY1, GRAY)
f.line(CX0, CY0, CX0, CY1, GRAY)
for v in [10, 100, 1000, 4000]:
    N(cx_(v), CY1 + 14, f"{v:,}", MUTED, 9.5, "middle")
for hh in [0, 8, 16, 24]:
    N(CX0 - 6, cyv(hh) + 4, f"{hh}", MUTED, 9.5, "end")
N(CX1, CY1 + 28, "进 LLM 的视觉 token（对数）", MUTED, 9.5, "end")
N(CX0 - 6, CY0 - 8, "字高 px", MUTED, 9.5, "end")
budgets = [4.32e6, 1e6, 4e5, 2e5, 1e5, 5e4, 2.5e4, 1.2e4]
labs = ["", "1M", "400K", "200K", "100K", "50K", "25K", "12K"]
pts = [(min(hw_, P) / 1024, 24 * math.sqrt(min(1, P / hw_))) for P in budgets]
poly([(cx_(a), cyv(b)) for a, b in pts], BLUE, 2)
for (a, b), lab in zip(pts, labs):
    col_ = BLUE if b >= 8 else RED
    f.dot(cx_(a), cyv(b), 3.5, col_, col_)
    if lab:
        N(cx_(a), cyv(b) - 8, f"{lab} {b:.1f}", col_, 9, "middle", "bold")
N(cx_(pts[3][0]) + 70, cyv(pts[3][1]) + 26, "max_pixels 降预算：沿蓝线往左下滑", BLUE, 10, "start", "bold")
two = round(1200 * 900 / 1024) + round(600 * 300 / 1024)
fastv = full * 0.55
f.arrow(cx_(full) - 6, cyv(24), cx_(two) + 8, cyv(24), GREEN, 1.4)
for a, col_, tag in [(full, RED, "整图"), (two, GREEN, "两阶段"), (fastv, PURPLE, "FastV")]:
    f.dot(cx_(a), cyv(24), 5, col_, col_)
    N(cx_(a), cyv(24) - 10, tag, col_, 9.5, "middle", "bold")
leg = [(RED, f"整图：{full:,.0f} token，字高 24 px"), (GREEN, f"先定位再放大：{low_ + crop_:,} token，字高 24（裁原图）"),
       (PURPLE, "FastV：第 2 层后丢 50% → 等效 55% 计算（FLOPs −45%）"), (ORANGE, "ToMe 同在 24 px 这一行：ViT 内合并 ≈ 2×"),
       (BLUE, "蓝线：max_pixels 缩图，token ∝ 像素、字高 ∝ √像素")]
for k, (col_, s) in enumerate(leg):
    f.dot(CX0 + 18, cyv(19.6) + k * 17 - 4, 3.5, col_, col_)
    N(CX0 + 28, cyv(19.6) + k * 17, s, col_, 9.5, weight="bold")
VX = 740
H(VX, cy + 40, "读图：左上角 = 又省又看得清", INK, 11)
f.verdict(VX, cy + 64, True, f"两阶段：{full:,.0f} → {two:,}（−{(1 - two / full) * 100:.0f}%），字保持 24 px", 10.5)
N(VX + 14, cy + 82, "工程上 −50%~−80%；多一次调用，框错要回退", MUTED, 9.5)
f.verdict(VX, cy + 106, False, "200K 预算：只剩 195 token，但字缩到 5.2 px", 10.5)
N(VX + 14, cy + 124, "1080p 截图约 2,040 token；100K 预算字高 5.3 px", MUTED, 9.5)
f.verdict(VX, cy + 148, True, "FastV / ToMe：分辨率不动，砍中间计算", 10.5)
f.verdict(VX, cy + 172, False, "但像背景的高范数 token 可能是寄存器", 10.5)
N(VX + 14, cy + 190, "小目标 patch 被剪也会掉点（Registers 警示）", MUTED, 9.5)
N(VX, cy + 214, "SparseVLM / VisionZip：文本引导，剪更多仍保精度", PURPLE, 10, weight="bold")
N(VX, cy + 232, "按任务分级：照片 0.5–1MP、票据 / 文档 1.5–3MP", DARK, 10, weight="bold")
N(VX, cy + 250, "AdaptVision：按内容复杂度自适应选分辨率", MUTED, 9.5)
y = y0 + H5 + 20

# ================= ⑥ 服务与视觉任务 =================
H6 = 450
y0 = y
c = f.section(y, H6, "⑥ 落地：视觉 token 拖慢首字、撑大 KV；OCR / grounding 让 VLM 只负责读，坐标和计算交给代码",
              "MM.6.3 · MM.7.1 · MM.7.2")
H(60, c + 8, "a. 2,040 视觉 token 答 50 个字")
N(60, c + 40, "prefill", ORANGE, 11, weight="bold")
f.rect(130, c + 26, 220, 22, ORANGE, "none", 0, 3, op=0.85)
f.text(240, c + 41, "2,040 + 问题 一次前向", 10.5, "middle", "bold", "#fff", halo=False)
N(360, c + 41, "矩阵×矩阵，算力受限 → 定首字延迟", ORANGE, 10.5, weight="bold")
N(60, c + 76, "decode", BLUE, 11, weight="bold")
for k in range(50):
    f.rect(130 + k * 4.4, c + 62, 3.6, 22, BLUE, "none", 0, 1, op=0.85)
N(360, c + 77, "50 步，每步搬 4.3 GB 权重 + KV，带宽受限", BLUE, 10.5, weight="bold")
N(60, c + 106, "按 3.35 TB/s 估：每字 ≥ 1.3 ms，50 字 ≥ 64 ms（理想下界，估算）", MUTED, 10)
N(60, c + 124, "use_cache=False 每步重算整段含几百视觉 token；batch=1 算力闲置，先预热再计时", MUTED, 10)
KX = 640
kv_req = 2 * 28 * 8 * 128 * 2 * 2000
kv_tot = kv_req * 100 / 2 ** 30
H(KX, c + 8, "b. 100 路并发 × 2,000 视觉 token 的 KV（估算）")
f.rect(KX, c + 22, 480, 22, "#F6F7F9", GRAY, 1, 3)
f.rect(KX, c + 22, 480 * kv_tot / 80, 22, RED, "none", 0, 3, op=0.8)
N(KX + 480 * kv_tot / 80 + 8, c + 38, f"占一张 80 GB 卡的 {kv_tot / 80 * 100:.0f}%（只算视觉 KV）", RED, 10.5, weight="bold")
N(KX, c + 64, f"每路 {kv_req / 2 ** 20:.0f} MiB × 100 = {kv_tot:.1f} GiB；假设 28 层 · 8 个 KV 头 · d_{{h}} 128 · BF16", RED, 10, weight="bold")
f.chain(KX, c + 76, ["PagedAttention 去碎片", "按图 hash 前缀缓存", "EPD 编码分离", "FP8 / AWQ"], PURPLE, size=10, gap=14)
N(KX, c + 122, "vLLM / SGLang 起 OpenAI 兼容服务；EPD 让多模态 SLA 更稳", MUTED, 10)
ty0 = c + 150
f.line(48, ty0 - 10, 1152, ty0 - 10, SEP, 1, dash=True)
low, crop = round(1200 * 900 / 1024), round(600 * 300 / 1024)
H(60, ty0 + 8, "c. 先定位再放大（V* → 两阶段裁剪 → thinking with images）", INK, 12)
H(60, ty0 + 30, "❶ 缩到 1200×900 定位", BLUE, 11)
shot(60, ty0 + 40, 120, 90, hot=True)
N(120, ty0 + 148, f"{low:,} token → 框", BLUE, 10.5, "middle", "bold")
f.arrow(186, ty0 + 112, 240, ty0 + 86, INK, 1.3)
H(246, ty0 + 30, "❷ 裁原图 600×300 细读", GREEN, 11)
f.rect(246, ty0 + 46, 160, 80, "#FFFFFF", GRAY, 1, 2)
f.rect(270, ty0 + 68, 112, 30, "#1F2937", "none", 0, 2)
f.text(326, ty0 + 88, "A1-2093", 13, "middle", "bold", "#FFFFFF", halo=False)
f.rect(262, ty0 + 62, 128, 42, "none", GREEN, 1.2, 2, dash=True)
N(326, ty0 + 148, f"{crop:,} token", GREEN, 10.5, "middle", "bold")
f.verdict(60, ty0 + 174, False, "不外扩 pad：框偏 5 px 就切掉数字", 10.5)
f.verdict(60, ty0 + 196, True, "o3 / DeepEyes：推理中调用裁剪 / 缩放，RL 学何时、何处放大", 10.5)
f.verdict(60, ty0 + 218, True, "V* 引导视觉搜索：小目标问答显著提升", 10.5)
GX0 = 560
f.line(GX0 - 22, ty0 - 4, GX0 - 22, y0 + H6 - 16, SEP, 1, dash=True)
H(GX0, ty0 + 8, "d. 同一个订单号框，三种坐标约定（2400×1800 原图）")
box = (2000, 1600, 2350, 1750)
rs = 1008 / 2400
for k, (nm, val, col_) in enumerate([
        ("原图像素", box, INK),
        ("Qwen2.5-VL：resize 后绝对像素（1008×756）", tuple(round(v * rs) for v in box), BLUE),
        ("Qwen3-VL：0–1000 归一化", (round(box[0] / 2.4), round(box[1] / 1.8), round(box[2] / 2.4), round(box[3] / 1.8)), ORANGE)]):
    yy = ty0 + 34 + k * 22
    N(GX0 + 270, yy + 4, nm, col_, 10.5, "end", "bold")
    N(GX0 + 280, yy + 4, f"[{', '.join(str(v) for v in val)}]", col_, 11, weight="bold")
N(GX0, ty0 + 112, "InternVL / GroundingDINO 又各有约定：解析前先查文档", MUTED, 10)
f.verdict(GX0, ty0 + 136, True, "VLM 只抽 JSON，心算、读坐标轴、校验交给代码", 10.5)
f.verdict(GX0, ty0 + 158, True, "按难度路由：简单 OCR 2B–7B，多栏表格 / 密集图表 32B–72B 或云端", 10.5)
N(GX0, ty0 + 182, "Qwen3-VL-2B bf16 ≈ 4.3 GB；考题 DocVQA、ChartQA", MUTED, 10)
N(GX0 + 330, ty0 + 182, "OCR-free：Donut / Pix2Struct", MUTED, 10)
N(GX0, ty0 + 200, "通用 VLM 原生 grounding 一个模型覆盖 OCR、图表、定位", MUTED, 10)
y = y0 + H6 + 20

y = lineage_panel(f, y, "MM2", "⑦")
finish(f, y, "MM2", f"账本：336² 时接法 0 / 32 / 576 / 144 token · 小字对比度 拼接 100% / 平均 {contrast(avg) * 100:.0f}% / 32 槽 {contrast(q32) * 100:.0f}%（玩具算得）· "
       f"门 α₀ = 0 · 占位 64 + 4 = 68 · 对齐 118 万参数 0.7% · SFT 290 万条 8% 文本 · 晚融合 1.98 → 2.59 vs 原生 1.74 · "
       f"视频每帧 {per} token、2 fps 帧对 {60 * per:,}、0.3 s 事件命中 = min(1, 0.3·fps) · 截图 {full:,.0f} → 两阶段 {two:,} · FastV −45% · "
       f"估算：KV {kv_tot:.1f} GiB（假设配置）、1.3 ms/字（3.35 TB/s 下界）；示意：32 槽块平均、偏好梯度分配、数据配比、选帧位置、32K 预算线")

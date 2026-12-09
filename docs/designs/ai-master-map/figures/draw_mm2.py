"""MM2 视觉语言模型：架构、训练、视频、token 效率与视觉任务。
数字照抄 map.json（MM.3–MM.7）；KV 显存按假设配置估算、字高按 24 px 字号计算、晚融合曲线只连课内三个点，图上标出。"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import MUTED, INK, finish, lineage_panel, start, system_panel
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED

GRAYL = "#C3C9D3"
f, y = start("MM2", "贯穿例子：一张 1920×1080 订单截图问「右下角订单号是多少」，和一段 1 分钟 30 fps 的监控视频")
y = system_panel(f, y, "MM2")


def shot(x, y_, w, h, hot=False):
    """示意订单截图：灰色文字行 + 右下角订单号。"""
    f.rect(x, y_, w, h, "#FFFFFF", "#8A94A6", 1, 2)
    for k in range(int(h // 12) - 2):
        ww = w * (0.35 + 0.4 * ((k * 37) % 10) / 10)
        f.rect(x + w * 0.06, y_ + 8 + k * 12, ww, 3.5, "#D5DAE1", "none")
    f.rect(x + w * 0.66, y_ + h * 0.8, w * 0.28, h * 0.1, "#1F2937", RED if hot else "none", 1.4, 1)


def toks(x, y_, n, kind, scale=0.42, h=16):
    f.rect(x, y_, max(n * scale, 1.5), h, *KIND[kind], 1, 2)
    return x + n * scale


# ================= ② 三种接法 =================
y0 = y
H2 = 480
y = f.section(y0, H2, "② 576 个 patch 特征的四种接法：进 LLM 序列的视觉 token 分别是 0 / 32 / 576 / 144 个",
              "MM.3.1 · MM.3.2 · MM.3.3 · MM.3.4 · MM.3.5")
f.text(60, y + 8, "ViT 输出（336² ÷ 14 = 24×24）", 11.5, "start", "bold")
for a in range(6):
    for b in range(6):
        f.rect(70 + b * 15, y + 22 + a * 15, 14, 14, *KIND["attn"], 0.6)
f.text(115, y + 128, "576 × d_{v}", 10.5, "middle", color=MUTED)
RX = 260
rows = [("Flamingo", "Resampler 64 latent → 层间 XAttn", 0, "gray", "视觉不占序列，但不进自注意力", None),
        ("BLIP-2 Q-Former", "32 个可学习 query 交叉注意", 32, "idx", "固定 32 个，小字 / OCR 丢细节", False),
        ("LLaVA-1.5 MLP", "LN → Linear → GELU → Linear", 576, "purple", "视觉直接进自注意力，最简单", True),
        ("Qwen2-VL / M4 merger", "2×2 相邻 4 个融成 1 个", 144, "purple", "保空间结构，token 降到 1/4", True)]
for k, (nm, how, n, kind, note, ok) in enumerate(rows):
    yy = y + 8 + k * 50
    f.curve(162, y + 70, RX - 4, yy + 18, bend=0, color="#9AA3B2", sw=1)
    f.text(RX, yy + 13, nm, 12, "start", "bold")
    f.text(RX, yy + 29, how, 10, "start", color=MUTED)
    sx = 500
    toks(sx, yy + 6, 50, "gray")
    x2 = sx + 50 * 0.42 + 2
    if n:
        x2 = toks(x2, yy + 6, n, kind)
    else:
        f.text(x2 + 4, yy + 19, "0", 11, "start", "bold", MUTED)
        x2 += 16
    toks(x2 + 2, yy + 6, 30, "gray")
    f.text(x2 + 12, yy + 36, "", 9)
    f.text(sx + 350, yy + 19, f"{n}", 12, "end", "bold", PURPLE if n else MUTED)
    if ok is None:
        f.text(862, yy + 19, "✓ 不占序列 · ✗ 视觉不参与自注意力", 10.5, "start", "bold", ORANGE)
    else:
        f.verdict(862, yy + 19, ok, note, 10.5)
f.text(500, y + 2, "LLM 序列：灰 = 文字，紫 = 视觉 token（宽度 ∝ 个数）", 10, "start", color=MUTED)
f.text(RX, y + 216, "InternVL pixel shuffle 同理：448² 切片 1,024 → 256；Q-Former 因丢小字式微", 10.5, color=MUTED)
# 底：三个机制的玩具
by = y + 240
f.line(48, by - 6, 1152, by - 6, "#D5DAE1", 1, dash=True)
f.text(60, by + 12, "Flamingo 门：y = x + tanh(α)·XAttn(x, V)", 11.5, "start", "bold")
f.chain(60, by + 24, ["α_{0} = 0", "tanh(0) = 0", "y = x：起点就是原 LLM"], GREEN, size=10.5, gap=20)
for k in range(5):
    xk = 60 + k * 64
    gate = k % 2 == 1
    f.rect(xk, by + 70, 58, 26, *(KIND["idx"] if gate else KIND["gray"]), 1, 3)
    f.text(xk + 29, by + 87, "XAttn" if gate else "LLM ❄", 10, "middle", "bold", GREEN if gate else MUTED)
    if gate:
        f.arrow(xk + 29, by + 122, xk + 29, by + 100, GREEN, 1.2)
f.text(60, by + 136, "64 个视觉 latent 只作 K / V 从下方注入", 10, "start", color=GREEN)
# 占位符覆盖
PX = 400
f.text(PX, by + 12, "LLaVA 占位符覆盖：<image> 展开成 64 个 <|image_pad|>", 11.5, "start", "bold")
for k in range(68):
    img = k < 64
    f.rect(PX + k * 5.4, by + 30, 5, 34, "#ECE6FA" if img else "#F6F7F9", PURPLE if img else "#8A94A6", 0.5)
f.text(PX + 32 * 5.4, by + 80, "前 64 行嵌入 ← H_{v} = MLP(ViT 特征)", 10.5, "middle", "bold", PURPLE)
f.text(PX + 66 * 5.4, by + 80, "这是什么？", 10, "middle", color=MUTED)
f.text(PX, by + 100, "(68, 768) 嵌入矩阵；minimind-v 改动 < 50 行，投影 768 → 768", 10.5, color=MUTED)
f.text(PX, by + 120, "坑：get_image_embeddings 里有 no_grad，解冻视觉塔梯度恒为 0", 10.5, color=RED)
# merger 顺序
MX = 830
f.text(MX, by + 12, "M4 merger：4 个先 MLP_{proj}，再按窗口序拼", 11.5, "start", "bold")
for g, (title, order, ok) in enumerate([("光栅序", "raster", False), ("(t, h_{blk}, w_{blk}, h_{m}, w_{m}) 序", "win", True)]):
    gx = MX + g * 160
    by_ = by + 4
    gc = ["#CC5B83", BLUE, GREEN, ORANGE]
    for a in range(4):
        for b in range(4):
            idx = a * 4 + b if order == "raster" else ((a // 2) * 2 + b // 2) * 4 + (a % 2) * 2 + b % 2
            grp = idx // 4
            f.rect(gx + b * 22, by_ + 26 + a * 22, 21, 21, gc[grp], "none", 0, 2, op=0.55)
            f.text(gx + b * 22 + 10.5, by_ + 41 + a * 22, str(idx), 9.5, "middle", "bold")
    f.verdict(gx, by_ + 130, ok, "光栅序：1×4 条带" if not ok else "窗口序：2×2 相邻", 10)
f.text(MX + 150, by + 154, "同色 = 拼成 1 个 LM token", 10, "middle", color=MUTED)
y = y0 + H2 + 20

# ================= ③ 序列布局 + 原生 vs 晚融合 + 统一生成 =================
y0 = y
H3 = 420
y = f.section(y0, H3, "③ 视觉进 LLM 后怎么排：M4 每个压缩帧一对边界 token、位置 id 连续；从第一步就图文混训，不留晚融合的切换点",
              "MM.3.7 · MM.3.6 · MM.3.8")
f.text(60, y + 8, "10 帧视频 → 帧对 → 5 个压缩帧，进 LLM 时的序列", 12, "start", "bold")
seq = [("txt", "问"), ("txt", "题")]
for k in range(5):
    seq += [("b", "⟨"), ("v", ""), ("v", ""), ("v", ""), ("b", "⟩")]
seq += [("txt", "答")]
SX = 60
for i, (t, s) in enumerate(seq):
    col = {"txt": KIND["gray"], "b": ("#FDEBD3", ORANGE), "v": KIND["purple"]}[t]
    f.rect(SX + i * 20, y + 22, 19, 22, *col, 1, 2)
    if s:
        f.text(SX + i * 20 + 9.5, y + 37, s, 10, "middle", "bold", ORANGE if t == "b" else INK)
    f.text(SX + i * 20 + 9.5, y + 58, str(i), 8.5, "middle", color=MUTED)
f.text(SX, y + 76, "M4：1D 位置 id 0, 1, 2 … 连续；边界 ⟨ ⟩ 包住每个压缩帧（5 对，不是每段 1 对）；预训练不加时间戳", 10.5, "start", "bold", ORANGE)
for k, (nm, how) in enumerate([("Qwen2-VL M-RoPE", "LLM 侧每个视觉 token 有 (t, h, w) 三路 id"),
                               ("Qwen2.5-VL", "把绝对时间编进 M-RoPE 时间轴，能答“第几秒”"),
                               ("Qwen3-VL", "每段前插文字时间戳 <1.2 seconds>")]):
    f.text(SX, y + 100 + k * 18, f"{nm}：", 10.5, "start", "bold")
    f.text(SX + 128, y + 100 + k * 18, how, 10.5, color=MUTED)
# 原生 vs 晚融合
LX = 700
f.line(LX - 20, y + 4, LX - 20, y + 150, "#D5DAE1", 1, dash=True)
f.text(LX, y + 8, "文本验证 loss（课内冒烟 100 步，同数据只改顺序）", 11.5, "start", "bold")
gx, gy, gw, gh = LX + 30, y + 26, 340, 100


def py_(v):
    return gy + gh - (v - 1.5) / 1.3 * gh


f.line(gx, gy + gh, gx + gw, gy + gh, "#8A94A6")
f.line(gx, gy, gx, gy + gh, "#8A94A6")
for v in (1.5, 2.0, 2.5):
    f.text(gx - 6, py_(v) + 4, f"{v}", 9.5, "end", color=MUTED)
f.rect(gx, gy, gw / 2, gh, "#F6F7F9", "none", 0, 0, op=0.8)
f.text(gx + gw / 4, gy + 12, "晚融合：前半纯文本", 9.5, "middle", color=MUTED)
f.text(gx + gw * 0.75, gy + 12, "后半图文", 9.5, "middle", color=MUTED)
f.line(gx + gw / 2, gy, gx + gw / 2, gy + gh, RED, 1, dash=True)
f.dot(gx + gw / 2, py_(1.98), 4, RED, RED)
f.dot(gx + gw, py_(2.59), 4, RED, RED)
f.line(gx + gw / 2, py_(1.98), gx + gw, py_(2.59), RED, 1.6)
f.text(gx + gw / 2 - 6, py_(1.98) + 14, "1.98", 10, "end", "bold", RED)
f.text(gx + gw - 4, py_(2.59) - 8, "晚融合 2.59", 10, "end", "bold", RED)
f.dot(gx + gw, py_(1.74), 4, GREEN, GREEN)
f.text(gx + gw - 6, py_(1.74) + 16, "原生 1.74", 10, "end", "bold", GREEN)
f.text(LX, gy + gh + 22, "只连了中点、末尾 3 个实测点；工业补救：后半程每 5 步 1 步文本（20%）", 10, color=MUTED)
# 统一生成
uy = y + 168
f.line(48, uy - 6, 1152, uy - 6, "#D5DAE1", 1, dash=True)
f.text(60, uy + 14, "统一理解 + 生成：同一序列「文字 + 一张图」，注意力 mask 和损失怎么分", 12, "start", "bold")
for g, (nm, kind_img, loss, note, col) in enumerate([
        ("Chameleon / Emu3：全离散", "causal", "全部 next-token CE", ("需 QK-Norm + z-loss 稳训练", "Emu3：512² → 4,096 token"), "#8A94A6"),
        ("Transfusion / Show-o：AR + 扩散", "bidir", "文字 CE + 图像扩散损失", ("Show-o：mask 离散扩散", "BAGEL：MoT"), ORANGE),
        ("Janus：理解 SigLIP、生成 VQ", "causal", "两套编码器、一个主干", ("坐实理解与生成的表示冲突", "Janus-Pro：扩数据到 7B"), BLUE)]):
    gx0 = 60 + g * 370
    f.text(gx0, uy + 40, nm, 11.5, "start", "bold", col)
    n_t, n_i = 4, 4
    ms = 15
    for i in range(8):
        for j in range(8):
            vis = j <= i or (kind_img == "bidir" and i >= n_t and j >= n_t)
            extra = kind_img == "bidir" and i >= n_t and j >= n_t and j > i
            fill = (ORANGE if extra else ("#8A94A6" if i < n_t else PURPLE)) if vis else "#F3F4F6"
            f.rect(gx0 + j * ms, uy + 52 + i * ms, ms - 1, ms - 1, fill, "none", 0, 1, op=0.7 if vis else 1)
    f.text(gx0 + 4 * ms - 2, uy + 52 + 8 * ms + 14, "文 4 · 图 4（行 = query）", 9.5, "middle", color=MUTED)
    f.text(gx0 + 132, uy + 66, loss, 10.5, "start", "bold", col)
    f.text(gx0 + 132, uy + 86, "橙 = 图内额外看到的“未来”" if kind_img == "bidir" else "纯因果下三角", 10, "start", color=MUTED)
    for j, s in enumerate(note):
        f.text(gx0 + 132, uy + 112 + j * 16, s, 10, "start", color=MUTED)
y = y0 + H3 + 20

# ================= ④ 训练阶段 =================
y0 = y
H4 = 380
y = f.section(y0, H4, "④ 晚融合配方：先冻两头只训投影（0.7% 参数），再解冻、SFT 只在助手回复上算 loss；M4 不设对齐阶段",
              "MM.4.1 · MM.4.3 · MM.4.4 · MM.4.5 · MM.4.6")
stages = [("❶ 对齐", ("❄", "🔥", "❄"), "图文 caption", "118 万参数 = 0.7%，lr 4e-4"),
          ("❷ 多模态预训练", ("❄/🔥", "🔥", "🔥"), "交错文档 MMC4 5.7 亿图", "OCR、grounding、视频、长上下文"),
          ("❸ 指令 SFT", ("❄", "🔥", "🔥"), "290 万条，8% 纯文本", "lr 5e-6 ~ 1e-5"),
          ("❹ 偏好 / RL", ("❄", "🔥", "🔥"), "DPO（RLHF-V 段级纠正）", "GRPO：几何 / 图表答案可验证")]
mods = ["ViT", "投影", "LLM"]
for s, (nm, st, data, note) in enumerate(stages):
    sx = 60 + s * 272
    f.text(sx, y + 8, nm, 12.5, "start", "bold")
    for m, (mn, state) in enumerate(zip(mods, st)):
        hot = "🔥" in state and "❄" not in state
        half = "/" in state
        fill, stc = (KIND["idx"] if hot else ("#F6F7F9", "#8A94A6"))
        f.rect(sx + m * 74, y + 20, 68, 40, fill, stc, 1.4, 5, dash=half)
        f.text(sx + m * 74 + 34, y + 38, mn, 11, "middle", "bold")
        f.text(sx + m * 74 + 34, y + 54, "训练" if hot else ("大模型才解冻" if half else "冻结"), 9.5, "middle", "bold", GREEN if hot else (DARK if half else RED))
    f.text(sx, y + 78, data, 10.5, "start", "bold", BLUE)
    f.text(sx, y + 94, note, 10, "start", color=MUTED)
    if s < 3:
        f.arrow(sx + 226, y + 40, sx + 266, y + 40, INK, 1.3)
f.text(60, y + 118, "M4：ViT（CoCa 预训练）、projector（从零）、LLM 第一步就一起训，ViT lr = LLM / 10", 10.5, "start", "bold", GREEN)
f.text(60, y + 136, "坑：刚接随机 projector 就全参解冻 LLM，几百步冲坏对话能力", 10.5, "start", "bold", RED)
# loss mask
my = y + 158
f.line(48, my - 6, 1152, my - 6, "#D5DAE1", 1, dash=True)
f.text(60, my + 14, "SFT 的 label：只有助手回复算 loss，其余置 −100", 12, "start", "bold")
segs = [("user", 2, "gray", False), ("image_pad ×64", 6, "purple", False), ("问题", 4, "gray", False),
        ("assistant", 3, "gray", False), ("回复 A1-2093", 5, "idx", True), ("end", 1, "idx", True)]
x = 60
for nm, n, kind, on in segs:
    for i in range(n):
        f.rect(x + i * 20, my + 26, 19, 20, *KIND[kind], 1, 2)
        f.text(x + i * 20 + 9.5, my + 62, "算" if on else "✗", 9.5, "middle", "bold", GREEN if on else MUTED)
    f.text(x + n * 10, my + 80, nm, 9.5, "middle", color=GREEN if on else MUTED)
    x += n * 20 + 4
f.text(60, my + 102, "✗ = label −100。图像占位若参与 loss，模型会学着预测 <|image_pad|>", 10.5, color=RED)
f.text(60, my + 120, "训练 / 推理 chat template 差一个换行就可能引爆重复循环：上线前逐字符 diff", 10.5, color=MUTED)
# 解冻 / 文本占比
ux = 580
f.text(ux + 30, my + 14, "解冻多少（minimind-v，可训比例）", 11.5, "start", "bold")
for k, (nm, v, c) in enumerate([("freeze_llm = 2：只训投影", 0.7, GREEN), ("freeze_llm = 0：全解冻", 41, ORANGE)]):
    yy = my + 26 + k * 24
    f.text(ux + 190, yy + 13, nm, 10.5, "end")
    f.rect(ux + 198, yy + 2, max(2, v * 6), 16, c, "none", 0, 2)
    f.text(ux + 204 + max(2, v * 6), yy + 14, f"{v:g}%", 10.5, "start", "bold", c)
f.text(ux + 30, my + 92, "视觉塔约 95M 始终冻结，所以全解冻也只有 41%", 10, color=MUTED)
f.text(ux + 30, my + 122, "纯文本回放 8%–20%：0% 灾难性遗忘，太多稀释视觉指令；lr 5e-5 陷入 <think> 循环", 10.5, "start", "bold", DARK)
f.text(60, my + 150, "对齐度量：图像信息增益 Δ = L_{val}(配错图) − L_{val}(配对图)；训练 loss 被通用语法 token 稀释，验证集要按图切分", 10.5, "start", "bold", PURPLE)
y = y0 + H4 + 20

# ================= ⑤ 视频 =================
y0 = y
H5 = 400
fps, T, Hf, Wf = 2, 60, 252, 448
pairs = fps * T // 2
per = (Hf // 28) * (Wf // 28)
y = f.section(y0, H5, f"⑤ 1 分钟视频：1,800 帧 → 2 fps 采 120 帧 → 帧对压成 60 个 → 每个 {per} token，共 {pairs * per:,}；均匀采样会漏短事件",
              "MM.5.1 · MM.5.2 · MM.5.3")
f.text(60, y + 8, "时间轴（60 s × 30 fps = 1,800 帧）", 11.5, "start", "bold")
TX, TW = 60, 700
f.rect(TX, y + 20, TW, 14, "#F6F7F9", "#8A94A6", 1, 2)
ev = 37.2
f.rect(TX + ev / 60 * TW, y + 18, 0.3 / 60 * TW + 2, 18, RED, "none")
f.text(TX + ev / 60 * TW, y + 50, "0.3 s 的事件", 10, "middle", "bold", RED)
for k in range(8):
    xx = TX + (k + 0.5) * TW / 8
    f.line(xx, y + 16, xx, y + 38, BLUE, 1.6)
f.text(TX + TW + 10, y + 32, "均匀 8 帧：间隔 7.5 s，漏掉", 10.5, "start", "bold", RED)
for k in range(120):
    xx = TX + (k + 0.5) * TW / 120
    f.line(xx, y + 60, xx, y + 70, GREEN, 0.8)
f.text(TX + TW + 10, y + 70, "2 fps：120 帧，仍可能漏 0.3 s", 10.5, "start", "bold", DARK)
f.text(60, y + 92, "补救：动态 fps / 关键帧（帧差、镜头切分）、按问题检索相关帧（SeViLA）", 10.5, color=MUTED)
# 帧对 Conv3d
cy = y + 108
f.line(48, cy - 6, 1152, cy - 6, "#D5DAE1", 1, dash=True)
f.text(60, cy + 14, "M4 帧对：两帧同一位置 2×14×14×3 = 1,176 维 → 无 bias 线性层 ≡ Conv3d(k = s = 2×14×14)", 12, "start", "bold")
for k in range(2):
    f.rect(70 + k * 14, cy + 30 + k * 10, 80, 50, "#ECE6FA", PURPLE, 1, 2)
    f.rect(70 + k * 14 + 30, cy + 46 + k * 10, 14, 14, "none", RED, 1.4)
f.text(110, cy + 112, "帧 2t、2t+1", 10, "middle", color=MUTED)
f.arrow(176, cy + 64, 220, cy + 64, INK, 1.3)
f.vec(224, cy + 56, n=12, kind="purple", cell=11)
f.text(290, cy + 50, "1,176", 10, "middle", "bold")
f.trap(362, cy + 62, 60, 50, 58, "idx", "W")
f.vec(430, cy + 56, n=12, kind="attn", cell=11)
f.text(496, cy + 50, "1,280", 10, "middle", "bold")
f.text(60, cy + 136, "展平顺序必须是 (c, τ, u, v)，与 Conv3d 权重一致：float64 误差 1e-15、float32 1e-6", 10.5, color=MUTED)
f.text(60, cy + 154, "奇数帧补最后一帧：7 帧只有 7× 压缩；静态图复制成一对 → 图像、视频共用一条通路", 10.5, "start", "bold", DARK)
VX = 600
f.text(VX, cy + 40, "token 账（帧 448×252，每压缩帧 9×16 格）", 11.5, "start", "bold")
for k, (nm, v, c) in enumerate([("当 120 张图", 120 * per, RED), ("帧对视频", pairs * per, GREEN)]):
    yy = cy + 52 + k * 26
    f.text(VX + 90, yy + 13, nm, 10.5, "end")
    f.rect(VX + 98, yy + 2, v / 60, 16, c, "none", 0, 2, op=0.85)
    f.text(VX + 104 + v / 60, yy + 14, f"{v:,}", 10.5, "start", "bold", c)
f.text(VX, cy + 120, "N ≈ fps·T/2 · H/28 · W/28；同 8 帧当视频比当 8 张图少一半", 10, color=MUTED)
f.text(VX, cy + 154, "坑：低帧率下帧对融合会冲淡单帧瞬时变化", 10.5, "start", "bold", RED)
# 长视频
ly = cy + 176
f.line(48, ly - 6, 1152, ly - 6, "#D5DAE1", 1, dash=True)
f.text(60, ly + 14, "1 小时视频怎么办", 12, "start", "bold")
xe = f.chain(190, ly, ["ASR 字幕 + 镜头切分建索引", "按问题检索片段", "局部高帧率送 VLM 精读"], GREEN, size=10.5, gap=20)
f.text(xe - 10, ly + 14, "VideoRAG：成本可控", 10.5, "start", "bold", GREEN)
f.text(190, ly + 44, "对照：Gemini 1.5 百万上下文直读（能力强、成本高）；MovieChat 流式记忆库（显存恒定）", 10.5, color=MUTED)
y = y0 + H5 + 20

# ================= ⑥ token 预算 + 服务 =================
y0 = y
H6 = 380
y = f.section(y0, H6, "⑥ 1080p 截图约 2,040 token：预算砍到 100K 像素只剩 98 个、24 px 的字缩到 5.3 px",
              "MM.6.1 · MM.6.2 · MM.6.3")
f.text(60, y + 8, "max_pixels 扫描：token ≈ 像素 / 32²，24 px 的字缩到多高（计算）", 11.5, "start", "bold")
hw = 1920 * 1080
budgets = [1e6, 4e5, 2e5, 1e5, 5e4, 2.5e4, 1.2e4]
labs = ["1M", "400K", "200K", "100K", "50K", "25K", "12K"]
bx0, by0 = 90, y + 30
for k, P in enumerate(budgets):
    n = round(min(hw, P) / 1024)
    hc = 24 * math.sqrt(min(1, P / hw))
    xx = bx0 + k * 72
    f.rect(xx, by0 + 100 - hc * 5, 26, hc * 5, BLUE if hc >= 8 else RED, "none", 0, 2, op=0.85)
    f.text(xx + 13, by0 + 96 - hc * 5, f"{hc:.1f}", 10, "middle", "bold", BLUE if hc >= 8 else RED)
    f.rect(xx + 30, by0 + 100 - max(1, n / 12), 20, max(1, n / 12), "#8A94A6", "none", 0, 2)
    f.text(xx + 40, by0 + 96 - max(1, n / 12), f"{n}", 9.5, "middle", color=MUTED)
    f.text(xx + 25, by0 + 116, labs[k], 10, "middle", "bold")
f.line(bx0 - 10, by0 + 100 - 8 * 5, bx0 + 500, by0 + 100 - 8 * 5, RED, 1, dash=True)
f.text(bx0 + 500, by0 + 100 - 8 * 5 - 6, "字高 < 半个 patch（8 px）：OCR 断崖区（示意）", 10, "end", "bold", RED)
f.text(bx0, by0 + 136, "蓝 / 红 = 字高 px，灰 = token 数；断崖由字高和 16×2 的 patch×merge 决定", 10, color=MUTED)
f.text(bx0, by0 + 154, "按任务分级：照片 0.5–1MP、票据 / 文档 1.5–3MP；压测要用真实分辨率", 10.5, "start", "bold", DARK)
# 剪枝
PX = 640
f.line(PX - 20, y + 4, PX - 20, y + 190, "#D5DAE1", 1, dash=True)
f.text(PX, y + 8, "剪枝 / 合并：在哪一层丢、丢多少", 11.5, "start", "bold")
import random
random.seed(3)
att = [random.random() ** 2 for _ in range(24)]
keep = set(sorted(range(24), key=lambda i: -att[i])[:12])
f.text(PX, y + 36, "FastV：LLM 第 2 层后", 10.5, "start", "bold", GREEN)
f.cells(PX + 130, y + 24, att, cw=14, ch=16, color=(63, 134, 204), hot=keep)
f.text(PX + 130, y + 58, "按注意力留一半（红框）→ FLOPs −45%，性能几乎不变", 10.5, "start", "bold", GREEN)
f.text(PX, y + 86, "ToMe：ViT 内", 10.5, "start", "bold", BLUE)
for k in range(6):
    f.rect(PX + 130 + k * 30, y + 74, 12, 16, *KIND["ffn"], 1, 2)
    f.rect(PX + 144 + k * 30, y + 74, 12, 16, *KIND["ffn"], 1, 2)
    f.path(f"M{PX + 136 + k * 30} {y + 92} Q {PX + 143 + k * 30} {y + 102} {PX + 150 + k * 30} {y + 92}", BLUE, 1)
f.text(PX + 130, y + 118, "相似的两两合并，免训练提速约 2×", 10.5, "start", "bold", BLUE)
f.text(PX, y + 144, "坑：像背景的高范数 token 可能是寄存器，误删掉点", 10.5, "start", "bold", RED)
f.text(PX, y + 162, "SparseVLM / VisionZip：文本引导或主导 token 选择", 10, color=MUTED)
# 服务
sy = y + 200
f.line(48, sy - 6, 1152, sy - 6, "#D5DAE1", 1, dash=True)
f.text(60, sy + 14, "服务：2,040 视觉 token 答 50 个字", 12, "start", "bold")
f.text(60, sy + 44, "prefill", 11, "start", "bold", ORANGE)
f.rect(130, sy + 30, 220, 22, ORANGE, "none", 0, 3, op=0.85)
f.text(240, sy + 45, "2,040 + 问题 一次前向", 10.5, "middle", "bold", "#fff", halo=False)
f.text(360, sy + 45, "矩阵×矩阵，算力受限 → 定首字延迟", 10.5, "start", "bold", ORANGE)
f.text(60, sy + 80, "decode", 11, "start", "bold", BLUE)
for k in range(50):
    f.rect(130 + k * 4.4, sy + 66, 3.6, 22, BLUE, "none", 0, 1, op=0.85)
f.text(360, sy + 81, "50 步，每步搬 4.3 GB 权重 + KV，带宽受限", 10.5, "start", "bold", BLUE)
f.text(60, sy + 110, "按 3.35 TB/s 估：每字 ≥ 1.3 ms，50 字 ≥ 64 ms（理想下界，估算）", 10.5, color=MUTED)
KX = 640
kv_req = 2 * 28 * 8 * 128 * 2 * 2000
f.text(KX, sy + 14, "100 路并发 × 2,000 视觉 token 的 KV（估算）", 11.5, "start", "bold")
kv_tot = kv_req * 100 / 2 ** 30
f.rect(KX, sy + 26, 480, 22, "#F6F7F9", "#8A94A6", 1, 3)
f.rect(KX, sy + 26, 480 * kv_tot / 80, 22, RED, "none", 0, 3, op=0.8)
f.text(KX + 480 * kv_tot / 80 + 8, sy + 42, f"占一张 80 GB 卡的 {kv_tot / 80 * 100:.0f}%（只算视觉 KV）", 10.5, "start", "bold", RED)
f.text(KX, sy + 66, f"每路 {kv_req / 2 ** 20:.0f} MiB × 100 = {kv_tot:.1f} GiB", 11, "start", "bold", RED)
f.text(KX, sy + 84, "假设 28 层 · 8 个 KV 头 · d_{h} 128 · BF16", 10, color=MUTED)
f.chain(KX, sy + 96, ["PagedAttention 去碎片", "按图 hash 前缀缓存", "EPD 编码分离", "FP8 / AWQ"], PURPLE, size=10, gap=14)
y = y0 + H6 + 20

# ================= ⑦ 视觉任务 =================
y0 = y
H7 = 330
y = f.section(y0, H7, "⑦ 大图找小字：先低分辨率定位、再裁原图细看，4,219 → 1,231 token（−71%）；坐标约定各家不同",
              "MM.7.2 · MM.7.1")
full, low, crop = round(2400 * 1800 / 1024), round(1200 * 900 / 1024), round(600 * 300 / 1024)
f.text(60, y + 8, "整图高分辨率 2400×1800", 11.5, "start", "bold", RED)
shot(60, y + 20, 160, 120)
f.text(140, y + 158, f"{full:,.0f} token", 11, "middle", "bold", RED)
f.text(280, y + 8, "❶ 缩到 1200×900 定位", 11.5, "start", "bold", BLUE)
shot(280, y + 20, 120, 90, hot=True)
f.text(340, y + 128, f"{low:,.0f} token → 框", 11, "middle", "bold", BLUE)
f.arrow(406, y + 96, 470, y + 70, INK, 1.3)
f.text(476, y + 8, "❷ 裁原图 600×300 细读", 11.5, "start", "bold", GREEN)
f.rect(476, y + 30, 160, 80, "#FFFFFF", "#8A94A6", 1, 2)
f.rect(500, y + 52, 112, 30, "#1F2937", "none", 0, 2)
f.text(556, y + 72, "A1-2093", 13, "middle", "bold", "#FFFFFF", halo=False)
f.rect(492, y + 46, 128, 42, "none", GREEN, 1.2, 2, dash=True)
f.text(556, y + 128, f"{crop:,.0f} token", 11, "middle", "bold", GREEN)
f.text(476, y + 150, "外扩 pad：框偏 5 px 就切掉数字", 10.5, "start", "bold", RED)
for k, (nm, v, c) in enumerate([("整图", full, RED), ("两阶段", low + crop, GREEN)]):
    yy = y + 20 + k * 26
    f.text(740, yy + 13, nm, 10.5, "end", "bold")
    f.rect(748, yy + 2, v / 14, 16, c, "none", 0, 2, op=0.85)
    f.text(754 + v / 14, yy + 14, f"{v:,.0f}", 10.5, "start", "bold", c)
f.text(700, y + 88, "工程上 −50%~−80%，代价：多一次调用、框错要回退", 10.5, color=MUTED)
f.chain(700, y + 100, ["V* 引导搜索", "thinking with images：RL 学何时裁剪"], PURPLE, size=10, gap=16)
cy2 = y + 176
f.line(48, cy2 - 6, 1152, cy2 - 6, "#D5DAE1", 1, dash=True)
f.text(60, cy2 + 14, "同一个订单号框，三种坐标约定（2400×1800 原图）", 12, "start", "bold")
box = (2000, 1600, 2350, 1750)
rs = 1008 / 2400
for k, (nm, val, c) in enumerate([
        ("原图像素", box, INK),
        ("Qwen2.5-VL：resize 后绝对像素（按 896² 预算 → 1008×756）", tuple(round(v * rs) for v in box), BLUE),
        ("Qwen3-VL：0–1000 归一化", (round(box[0] / 2400 * 1000), round(box[1] / 1800 * 1000), round(box[2] / 2400 * 1000), round(box[3] / 1800 * 1000)), ORANGE)]):
    yy = cy2 + 34 + k * 22
    f.text(420, yy + 4, nm, 10.5, "end", "bold", c)
    f.text(430, yy + 4, f"[{', '.join(str(v) for v in val)}]", 11, "start", "bold", c)
f.text(640, cy2 + 38, "VLM 只负责读出 JSON，计算和校验交给代码", 10.5, "start", "bold", GREEN)
f.text(640, cy2 + 58, "按难度路由：简单 OCR 2B–7B，多栏表格 / 密集图表 32B–72B", 10.5, "start", "bold", DARK)
f.text(640, cy2 + 78, "Qwen3-VL-2B bf16 ≈ 4.3 GB；评测看 DocVQA、ChartQA", 10, color=MUTED)
y = y0 + H7 + 20

y = lineage_panel(f, y, "MM2", "⑧")
finish(f, y, "MM2", f"账本：接法 0 / 32 / 576 / 144 token · 门 α₀ = 0 · 占位 64 + 4 = 68 · 对齐 118 万参数 0.7% · SFT 290 万条 8% 文本 · "
       f"晚融合 1.98 → 2.59 vs 原生 1.74 · 视频 1,800 帧 → {pairs} 压缩帧 × {per} = {pairs * per:,} token · 1080p ≈ 2,040 token · FastV −45% · "
       f"两阶段 −71% · 估算：KV {kv_req * 100 / 2 ** 30:.1f} GiB（假设配置）、1.3 ms/字（3.35 TB/s 下界）、字高按 24 px 计算")

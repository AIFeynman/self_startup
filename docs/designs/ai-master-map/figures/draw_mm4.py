"""MM4 语音与具身：听说一体与机器人。
数字照抄 map.json（MM.9 / MM.11）；码率、token 速率、RT-2 分箱、DCT 系数用 Python 现算；
CTC 帧输出、RVQ 码字、级联各段延迟拆分、多峰动作示意、驾驶 BEV 为示意，图上标出。"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapfig import MUTED, INK, finish, lineage_panel, start, system_panel
from figkit import BLUE, DARK, GREEN, KIND, ORANGE, PURPLE, RED

GRAYL = "#C3C9D3"
f, y = start("MM4", "贯穿例子：你对机器人说「把桌上的红杯子递给我」——它要听懂、开口回答、伸手把杯子拿过来")
y = system_panel(f, y, "MM4")
rng = np.random.default_rng(1)


def wave(x, y_, w, h, n=120, col=BLUE, seed=0):
    r = np.random.default_rng(seed)
    env = np.concatenate([np.zeros(n // 10), np.hanning(n - n // 5) * (0.6 + 0.4 * r.random(n - n // 5)), np.zeros(n // 10)])
    pts = [f"{x + i * w / n:.1f} {y_ + h / 2 - env[i] * h / 2 * (1 if i % 2 else -1):.1f}" for i in range(n)]
    f.path("M" + " L".join(pts), col, 0.9)


def cup(x, y_, s=1.0, col="#E5484D"):
    f.path(f"M{x} {y_} L{x + 4 * s} {y_ + 22 * s} L{x + 16 * s} {y_ + 22 * s} L{x + 20 * s} {y_} Z", col, 1, col)


# ================= ② 听 =================
y0 = y
H2 = 340
y = f.section(y0, H2, "② 听：3 秒语音 → 80 维 log-Mel → 编码器；CTC 逐帧出字再折叠，Whisper 用解码器 + 任务 token 直接写出",
              "MM.9.1 · MM.9.4")
f.text(60, y + 8, "波形 16 kHz × 3 s = 48,000 个采样点", 11.5, "start", "bold")
wave(60, y + 20, 220, 50)
f.arrow(290, y + 45, 326, y + 45, INK, 1.3)
f.text(330, y + 8, "log-Mel 80 维 × 每 10 ms 一帧", 11.5, "start", "bold")
mel = np.abs(rng.standard_normal((8, 30))) * np.hanning(30)[None, :] * np.linspace(1.2, 0.4, 8)[:, None]
f.cells(330, y + 20, (mel / mel.max()).ravel().tolist(), cw=8, ch=6, color=(124, 92, 196), cols=30, gap=0)
f.text(450, y + 84, "300 帧（Whisper 补齐到 30 s = 3,000 帧）", 10, "middle", color=MUTED)
f.arrow(580, y + 45, 616, y + 45, INK, 1.3)
f.rect(620, y + 22, 110, 46, *KIND["attn"], 1.4, 6)
f.text(675, y + 42, "音频编码器", 11, "middle", "bold")
f.text(675, y + 58, "Conformer / Whisper", 9.5, "middle", color=MUTED)
# CTC
cy = y + 110
f.line(48, cy - 8, 1152, cy - 8, "#D5DAE1", 1, dash=True)
f.text(60, cy + 12, "CTC：每帧独立出一个符号（含空白 _），合并重复、删掉空白", 12, "start", "bold", ORANGE)
frames = ["把", "把", "_", "桌", "_", "上", "上", "_", "的", "_", "红", "红", "_", "杯", "子", "子"]
for i, s in enumerate(frames):
    blank = s == "_"
    f.rect(60 + i * 26, cy + 24, 24, 24, "#F3F4F6" if blank else "#FDEBD3", "#C3C9D3" if blank else ORANGE, 1, 3)
    f.text(72 + i * 26, cy + 41, s, 11, "middle", "bold", MUTED if blank else INK)
f.arrow(60 + 16 * 26 + 6, cy + 36, 60 + 16 * 26 + 40, cy + 36, ORANGE, 1.3)
f.text(60 + 16 * 26 + 46, cy + 41, "把桌上的红杯子", 12.5, "start", "bold", ORANGE)
f.text(60, cy + 70, "P(y|x) = 所有能折叠成 y 的路径概率之和；帧独立 → 要外接语言模型；RNN-T 加预测网络，适合流式", 10.5, color=MUTED)
# Whisper
wy = cy + 92
f.text(60, wy + 12, "Whisper：68 万小时弱监督，encoder-decoder，任务写成开头的 token", 12, "start", "bold", BLUE)
xe = 60
for t, c in [("<|zh|>", PURPLE), ("<|transcribe|>", PURPLE), ("<|notimestamps|>", PURPLE), ("把", INK), ("桌", INK), ("上", INK), ("…", INK)]:
    xe = f.pill(xe, wy + 22, t, c, 10.5) + (26 if "|" in t else 6)
f.text(xe + 6, wy + 37, "换成 <|translate|> 就是语音翻译", 10.5, "start", color=MUTED)
f.text(60, wy + 66, "坑：长音频容易幻觉重复；指标 WER / CER", 10.5, "start", "bold", RED)
# 接 LLM
LX = 760
f.line(LX - 20, y + 4, LX - 20, y + 100, "#D5DAE1", 1, dash=True)
f.text(LX, y + 8, "语音进 LLM（输出文字）", 11.5, "start", "bold", GREEN)
f.chain(LX, y + 20, ["Whisper 编码器", "适配器", "LLM"], GREEN, size=10.5, gap=16)
f.text(LX, y + 66, "Qwen-Audio：Whisper-large-v2 + Qwen，30+ 任务", 10.5, "start", "bold")
f.text(LX, y + 84, "SALMONN：Whisper + BEATs 双编码器 + Q-Former", 10.5, color=MUTED)
f.text(LX, y + 102, "前身：wav2vec 2.0 / HuBERT 自监督", 10.5, color=MUTED)
y = y0 + H2 + 20

# ================= ③ 说 =================
y0 = y
H3 = 450
y = f.section(y0, H3, "③ 说：codec 把声音压成多层 RVQ token，第 1 层管内容、后几层补音色；每秒 token 数从 600 降到 12.5",
              "MM.9.2 · MM.9.3 · MM.9.7")
f.text(60, y + 8, "RVQ：每层量化上一层剩下的残差（一维玩具，示意码字）", 12, "start", "bold")
z = 0.8372
levels = [(0.8, 0.2), (0.04, 0.02), (-0.003, 0.002)]
r = z
for k, (q, step) in enumerate(levels):
    yy = y + 60 + k * 52
    lo, hi = (0, 1) if k == 0 else ((-0.1, 0.1) if k == 1 else (-0.01, 0.01))
    f.numberline(110, yy, 380, lo, hi, (hi - lo) / 5, [], "", INK)
    xr = 110 + 380 * (r - lo) / (hi - lo)
    xq = 110 + 380 * (q - lo) / (hi - lo)
    f.dot(xr, yy, 4.5, "#fff", RED)
    f.dot(xq, yy, 4.5, GREEN, GREEN)
    f.text(100, yy + 4, f"第 {k + 1} 层", 10.5, "end", "bold")
    f.text(510, yy + 4, f"r = {r:.4g} → q_{{{k + 1}}} = {q:g}", 10.5, "start", "bold", GREEN)
    r = r - q
f.text(110, y + 214, f"重建 = 0.8 + 0.04 − 0.003 = {0.8 + 0.04 - 0.003:.3f}，与 z = {z} 只差 {abs(z - 0.837):.4f}：层数越多越准", 10.5, "start", "bold", GREEN)
f.text(110, y + 232, "空心红 = 待量化残差，实心绿 = 选中的码字", 10, color=MUTED)
# token 速率
TX = 700
f.line(TX - 20, y + 4, TX - 20, y + 240, "#D5DAE1", 1, dash=True)
f.text(TX, y + 8, "每秒音频要几个 token（计算）", 12, "start", "bold")
rates = [("EnCodec 75 Hz × 8 层", 75 * 8, RED), ("Mimi 12.5 Hz × 8 层", 12.5 * 8, ORANGE), ("GLM-4-Voice 12.5 Hz 单码本", 12.5, GREEN)]
for k, (nm, v, c) in enumerate(rates):
    yy = y + 22 + k * 26
    f.text(TX + 180, yy + 13, nm, 10.5, "end", "bold")
    wv = 60 * math.log10(v) + 4
    f.rect(TX + 188, yy + 2, wv, 16, c, "none", 0, 2, op=0.85)
    f.text(TX + 194 + wv, yy + 14, f"{v:g}", 10.5, "start", "bold", c)
f.text(TX, y + 112, f"EnCodec 码率：75 × 层数 × 10 bit = {75 * 2 * 10 / 1000:g}–{75 * 32 * 10 / 1000:g} kbps（2–32 层）", 10.5, "start", "bold", DARK)
f.text(TX, y + 132, "语义 token（HuBERT k-means）管内容，声学 token 管音色", 10.5, color=MUTED)
f.text(TX, y + 150, "Mimi 把语义蒸馏进第 1 层；CosyVoice 2 单层 FSQ", 10.5, color=MUTED)
# TTS 生成方式
gy = y + 252
f.line(48, gy - 6, 1152, gy - 6, "#D5DAE1", 1, dash=True)
f.text(60, gy + 14, "用这些 token 怎么生成（行 = codec 层，列 = 时间帧）", 12, "start", "bold")


def tokgrid(x, y_, mode):
    for lv in range(4):
        for t in range(8):
            if mode == "valle":
                c, txt = (ORANGE, str(t + 1)) if lv == 0 else (BLUE, "并")
            else:
                d = t - lv
                c, txt = (PURPLE, str(t + 1)) if d >= 0 else ("#F3F4F6", "")
            f.rect(x + t * 17, y_ + lv * 17, 16, 16, c if c.startswith("#F") else c, "none", 0, 2, op=1 if c.startswith("#F") else 0.6)
            if txt:
                f.text(x + t * 17 + 8, y_ + lv * 17 + 12, txt, 8.5, "middle", "bold", "#fff", halo=False)


tokgrid(60, gy + 30, "valle")
f.text(60, gy + 114, "VALL-E：第 1 层逐帧自回归（橙），其余层一次并行补（蓝）", 10, "start", "bold", ORANGE)
f.text(60, gy + 130, "3 秒提示即可零样本克隆；AR 有漏字 / 重复风险", 10, color=MUTED)
tokgrid(420, gy + 30, "delay")
f.text(420, gy + 114, "MusicGen codebook delay：第 k 层错后 k 帧", 10, "start", "bold", PURPLE)
f.text(420, gy + 130, "一步并行出 4 层，数字 = 第几步生成", 10, color=MUTED)
f.text(780, gy + 34, "其他路线", 11.5, "start", "bold")
f.chain(780, gy + 44, ["LLM 出语义 token", "流匹配出 mel"], GREEN, size=10, gap=14)
f.text(780, gy + 88, "CosyVoice / Seed-TTS：工业主流", 10, "start", "bold", GREEN)
f.text(780, gy + 106, "F5-TTS 纯流匹配非自回归；两段式 Tacotron2 + 声码器、VITS 是前身", 10, color=MUTED)
f.text(780, gy + 124, "音效：AudioLDM 在 CLAP 潜空间扩散、Stable Audio", 10, color=MUTED)
y = y0 + H3 + 20

# ================= ④ 对话：级联 vs 端到端 vs 全双工 =================
y0 = y
H4 = 350
y = f.section(y0, H4, "④ 对比：级联 ASR → LLM → TTS 首包常超 1 s 且丢语气；Moshi 双流约 200 ms 还能被打断",
              "MM.9.5 · MM.9.6")
SC = 0.38
rows = [("级联（半双工 + VAD）", [("VAD 等静音", 300, "#8A94A6"), ("ASR", 250, ORANGE), ("LLM 首字", 300, BLUE), ("TTS 首包", 250, PURPLE)], "> 1 s，语气情绪丢在 ASR 这步", False),
        ("Thinker-Talker（Qwen2.5-Omni）", [("Thinker", 260, BLUE), ("Talker", 200, PURPLE)], "边想边说（示意时长）", True),
        ("Moshi 双流", [("≈ 200 ms", 200, GREEN)], "理论 160 ms", True)]
for k, (nm, parts, note, ok) in enumerate(rows):
    yy = y + 12 + k * 40
    f.text(250, yy + 15, nm, 11, "end", "bold")
    x = 258
    for lab, ms, c in parts:
        f.rect(x, yy, ms * SC, 22, c, "#fff", 1, 3, op=0.85)
        f.text(x + ms * SC / 2, yy + 15, lab, 9.5, "middle", "bold", "#fff", halo=False)
        x += ms * SC
    f.verdict(x + 10, yy + 15, ok, note, 10.5)
f.line(258 + 1000 * SC, y + 6, 258 + 1000 * SC, y + 110, RED, 1, dash=True)
f.text(258 + 1000 * SC + 4, y + 120, "1 s", 10, "start", "bold", RED)
f.text(258, y + 140, "级联分段为示意，合计 > 1 s 是材料数字", 10, color=MUTED)
f.text(258 + 600 * SC, y + 140, "Thinker 出文本和隐状态，Talker 接着流式出语音 token", 10, "start", color=MUTED)
# 全双工双流
dy = y + 160
f.line(48, dy - 6, 1152, dy - 6, "#D5DAE1", 1, dash=True)
f.text(60, dy + 14, "全双工：用户流和模型流同时建模，模型说话时也在听", 12, "start", "bold")
for k, (nm, segs, c) in enumerate([("用户", [(0, 10, "把红杯子递给我"), (22, 28, "等等，蓝的")], BLUE),
                                   ("模型", [(11, 21, "好的，我去拿红…"), (28, 36, "好，改拿蓝杯子")], GREEN)]):
    yy = dy + 30 + k * 30
    f.text(110, yy + 15, nm, 11, "end", "bold", c)
    f.line(118, yy + 11, 118 + 40 * 22, yy + 11, "#E3E6EB", 1)
    for a, b, lab in segs:
        f.rect(118 + a * 22, yy, (b - a) * 22, 22, c, "none", 0, 3, op=0.75)
        f.text(118 + (a + b) / 2 * 22, yy + 15, lab, 10, "middle", "bold", "#fff", halo=False)
f.line(118 + 22 * 22, dy + 24, 118 + 22 * 22, dy + 90, RED, 1.2, dash=True)
f.text(118 + 22 * 22 + 6, dy + 102, "插话：模型立刻停下改口", 10.5, "start", "bold", RED)
f.text(60, dy + 122, "Moshi：多流 RQ-Transformer + 内心独白文本 token", 10.5, color=MUTED)
f.text(500, dy + 122, "Freeze-Omni / MinMo：状态 token 时分复用；评测 Full-Duplex-Bench", 10.5, color=MUTED)
f.text(60, dy + 102, "半双工靠 VAD 切轮次：误切、打断处理差", 10.5, "start", "bold", ORANGE)
y = y0 + H4 + 20

# ================= ⑤ 动：VLA =================
y0 = y
H5 = 420
y = f.section(y0, H5, "⑤ 动：同一个 VLM 三种出动作法——RT-2 每维切 256 箱当文字，π0 流匹配出动作块，FAST 先做 DCT",
              "MM.11.1 · MM.11.4")
f.rect(60, y + 16, 110, 80, "#F6F7F9", "#8A94A6", 1, 3)
f.rect(60, y + 70, 110, 26, "#E9E3D6", "none")
cup(100, y + 50, 0.9)
f.text(115, y + 112, "相机画面 + “递红杯子”", 10, "middle", color=MUTED)
f.arrow(176, y + 56, 210, y + 56, INK, 1.3)
f.rect(214, y + 26, 120, 60, *KIND["purple"], 1.4, 8)
f.text(274, y + 50, "VLM 主干", 12, "middle", "bold")
f.text(274, y + 68, "OpenVLA：SigLIP+DINOv2", 9, "middle", color=MUTED)
# 三条输出
bx = 380
bins_ = math.floor((0.12 + 1) / 2 * 256)
for k, (nm, c) in enumerate([("RT-2 / OpenVLA：动作即 token", ORANGE), ("π0：流匹配动作专家", GREEN), ("π0-FAST：频域 token", BLUE)]):
    yy = y + 8 + k * 106
    f.curve(336, y + 56, bx - 4, yy + 20, bend=0, color="#9AA3B2", sw=1)
    f.text(bx, yy + 12, nm, 12, "start", "bold", c)
# RT-2
yy = y + 8
f.numberline(bx + 10, yy + 52, 300, -1, 1, 0.5, [], "", INK)
for i in range(0, 257, 32):
    f.line(bx + 10 + 300 * i / 256, yy + 46, bx + 10 + 300 * i / 256, yy + 58, ORANGE, 0.6)
xv = bx + 10 + 300 * (0.12 + 1) / 2
f.dot(xv, yy + 52, 4.5, ORANGE, ORANGE)
f.text(xv, yy + 38, f"Δx = 0.12 → 第 {bins_} 箱", 10.5, "middle", "bold", ORANGE)
f.text(bx + 330, yy + 44, "7 维（xyz、转角、夹爪）× 256 箱", 10.5, "start", "bold")
f.text(bx + 330, yy + 62, "→ 7 个文字 token，和网页数据共训", 10.5, "start", color=MUTED)
f.text(bx + 330, yy + 80, "OpenVLA 7B > RT-2-X 55B（97 万轨迹）", 10.5, "start", "bold", GREEN)
# π0
yy = y + 114
noise = np.clip(0.25 + rng.standard_normal(20) * 0.18, -0.1, 0.6)
traj = 0.1 + 0.3 * (1 - np.cos(np.linspace(0, np.pi, 20))) / 2
for s_, alpha in enumerate([0.0, 0.5, 1.0]):
    pts = (1 - alpha) * noise + alpha * traj
    xs = bx + 10 + s_ * 150
    path = " L".join(f"{xs + i * 6:.1f} {yy + 70 - pts[i] * 60:.1f}" for i in range(20))
    f.path("M" + path, GREEN if alpha == 1 else "#9AA3B2", 1.6)
    f.text(xs + 57, yy + 92, ["噪声块", "去噪中", "动作块"][s_], 10, "middle", "bold", GREEN if alpha == 1 else MUTED)
    if s_ < 2:
        f.arrow(xs + 120, yy + 55, xs + 144, yy + 55, GREEN, 1.2)
f.text(bx + 470, yy + 44, "PaliGemma + 动作专家", 10.5, "start", "bold")
f.text(bx + 470, yy + 62, "loss = ‖v − (ε − A)‖²（同 MM3 ③）", 10.5, "start", color=MUTED)
f.text(bx + 470, yy + 80, "输出 50 Hz 动作块，叠衣服等灵巧操作", 10.5, "start", "bold", GREEN)
# FAST
yy = y + 220
a8 = 0.1 + 0.3 * (1 - np.cos(np.pi * np.linspace(0, 1, 8))) / 2
n = 8
Cd = np.array([[math.sqrt((1 if k == 0 else 2) / n) * math.cos(math.pi * (2 * i + 1) * k / (2 * n)) for i in range(n)] for k in range(n)])
coef = Cd @ a8
f.vec(bx + 10, yy + 30, [round(v, 2) for v in a8], kind="ffn", cell=30, fmt="{:.2f}")
f.text(bx + 130, yy + 76, "8 步动作（平滑）", 10, "middle", color=MUTED)
f.arrow(bx + 256, yy + 45, bx + 290, yy + 45, BLUE, 1.3, "DCT")
f.vec(bx + 294, yy + 30, [round(v, 2) + 0.0 for v in coef], kind="ffn", cell=30, fmt="{:.2f}", hot={0, 1}, zero_blank=False)
f.text(bx + 414, yy + 76, f"能量 {((coef[:2] ** 2).sum() / (coef ** 2).sum()) * 100:.2f}% 在前 2 个系数", 10, "middle", "bold", BLUE)
f.text(bx + 560, yy + 44, "只量化少数大系数", 10.5, "start", "bold", BLUE)
f.text(bx + 560, yy + 62, "→ 自回归也能学高频灵巧动作", 10.5, "start", color=MUTED)
f.text(60, y + 330, "快慢双系统（Helix、GR00T N1）：慢的 VLM 想“拿哪个”，快的小网络高频出控制", 10.5, "start", "bold", PURPLE)
f.text(60, y + 350, "数据：OXE 22 种机器人 100 万+ 轨迹；DROID 7.6 万条、564 场景（见 ⑦）", 10.5, color=MUTED)
y = y0 + H5 + 20

# ================= ⑥ 扩散策略 =================
y0 = y
H6 = 320
y = f.section(y0, H6, "⑥ 对比：杯子前有障碍，示范里一半绕左一半绕右——回归取平均直撞上去，扩散策略采出一条完整绕行；动作块预测 16 执行 8",
              "MM.11.2")
for g, (nm, ok) in enumerate([("均方误差回归（行为克隆）", False), ("Diffusion Policy：按观测去噪出动作块", True)]):
    gx = 60 + g * 330
    f.text(gx, y + 8, nm, 11.5, "start", "bold", GREEN if ok else RED)
    f.rect(gx, y + 20, 280, 170, "#FFFFFF", "#D5DAE1", 1, 4)
    sx, sy_ = gx + 30, y + 105
    ex, ey = gx + 250, y + 105
    f.dot(sx, sy_, 6, INK, INK)
    cup(ex - 10, ey - 12, 0.9)
    f.rect(gx + 125, y + 85, 30, 40, "#8A94A6", "none", 0, 3)
    f.text(gx + 140, y + 140, "障碍", 9.5, "middle", color=MUTED)
    for side, col in [(-1, "#9AA3B2"), (1, "#9AA3B2")]:
        f.path(f"M{sx} {sy_} C {gx + 100} {sy_ + side * 70}, {gx + 180} {sy_ + side * 70}, {ex - 12} {ey}", col, 1.1, dash=True)
    if not ok:
        f.arrow(sx, sy_, gx + 122, sy_, RED, 2)
        f.text(gx + 100, sy_ - 10, "两条示范的平均", 10, "end", "bold", RED)
        f.text(gx + 140, y + 182, "✗ 撞上障碍", 11, "middle", "bold", RED)
    else:
        f.path(f"M{sx} {sy_} C {gx + 100} {sy_ - 70}, {gx + 180} {sy_ - 70}, {ex - 12} {ey}", GREEN, 2.2)
        f.text(gx + 140, y + 182, "✓ 采样到一个模式（多峰都能表示）", 11, "middle", "bold", GREEN)
f.text(60, y + 214, "虚线 = 两种人类示范", 10, color=MUTED)
# 动作块时间线
TX = 740
f.text(TX, y + 8, "动作块 + 闭环重规划", 11.5, "start", "bold")
for r_ in range(3):
    yy = y + 26 + r_ * 34
    st = r_ * 8
    for i in range(16):
        exe = i < 8
        f.rect(TX + (st + i) * 11, yy, 10, 18, GREEN if exe else "#DFF3E4", GREEN, 0.6, 1, op=0.85 if exe else 1)
    f.text(TX + st * 11 - 6, yy + 13, f"t={st}", 9.5, "end", color=MUTED)
f.text(TX, y + 140, "每次预测 16 步、只执行前 8 步就重新看一次", 10.5, "start", "bold", GREEN)
f.text(TX, y + 158, "多任务基准平均提升 46.9%", 10.5, "start", "bold", DARK)
f.text(TX, y + 182, "ACT：CVAE + Transformer 出动作块，", 10.5, "start", "bold")
f.text(TX, y + 200, "重叠的块做时间集成平滑（ALOHA 双臂）", 10.5, "start", color=MUTED)
f.text(TX, y + 220, "DP3：换成点云观测", 10.5, "start", color=MUTED)
f.text(60, y + 232, "去噪一步：A^{k−1} = α(A^{k} − γ·ε_{θ}(O, A^{k}, k)) + 噪声；行为克隆的复合误差靠动作块 + 重规划压住", 10.5, "start", "bold", GREEN)
y = y0 + H6 + 20

# ================= ⑦ 驾驶 + 数据 =================
y0 = y
H7 = 340
y = f.section(y0, H7, "⑦ 驾驶：BEV 一张俯视网格串起感知 → 预测 → 规划；机器人数据：从 7.6 万到 100 万+ 条轨迹，仍是 VLA 最大瓶颈",
              "MM.11.3 · MM.11.4")
GX, GY, gs = 60, y + 20, 14
for a in range(12):
    for b in range(14):
        f.rect(GX + b * gs, GY + a * gs, gs - 1, gs - 1, "#FFFFFF", "#E3E6EB", 0.6)
f.rect(GX + 6 * gs, GY + 8 * gs, gs * 2 - 1, gs * 2 - 1, BLUE, "none", 0, 2)
f.text(GX + 7 * gs, GY + 10 * gs + 14, "自车", 9.5, "middle", "bold", BLUE)
f.rect(GX + 9 * gs, GY + 3 * gs, gs * 2 - 1, gs - 1, ORANGE, "none", 0, 2)
f.path(f"M{GX + 10 * gs} {GY + 3 * gs} L{GX + 9 * gs} {GY + 0.5 * gs}", ORANGE, 1.4, dash=True)
f.path(f"M{GX + 7 * gs} {GY + 8 * gs} C {GX + 7 * gs} {GY + 5 * gs}, {GX + 5 * gs} {GY + 4 * gs}, {GX + 5 * gs} {GY + 1 * gs}", GREEN, 2)
f.text(GX + 14 * gs + 8, GY + 3 * gs + 10, "他车：预测轨迹", 10, "start", "bold", ORANGE)
f.text(GX + 14 * gs + 8, GY + 6 * gs + 4, "自车：规划路径", 10, "start", "bold", GREEN)
f.text(GX, GY + 12 * gs + 18, "BEVFormer 时空 Transformer 生成俯视特征", 10, color=MUTED)
f.chain(60, y + 214, ["检测 query", "预测 query", "规划 query"], BLUE, size=10.5, gap=16)
f.text(60, y + 254, "UniAD / VAD：一条 query 链联合优化", 10.5, "start", "bold", BLUE)
f.text(330, y + 254, "坑：开环 nuScenes 高分 ≠ 闭环 CARLA / NAVSIM", 10.5, "start", "bold", RED)
f.text(330, y + 218, "DriveVLM：慢 VLM 想长尾 + 快规划器出轨迹；EMMA", 10.5, "start", color=PURPLE)
# 数据
DX = 640
f.line(DX - 20, y + 4, DX - 20, y + H7 - 70, "#D5DAE1", 1, dash=True)
f.text(DX, y + 8, "机器人轨迹数据量（条，对数长度）", 11.5, "start", "bold")
for k, (nm, v, lab, c) in enumerate([("DROID（564 场景）", 7.6e4, "7.6 万", ORANGE), ("OpenVLA 训练（OXE 子集）", 9.7e5, "97 万", BLUE),
                                     ("Open X-Embodiment（22 种机器人）", 1e6, "100 万+", GREEN)]):
    yy = y + 22 + k * 28
    f.text(DX + 210, yy + 13, nm, 10.5, "end", "bold")
    wv = 60 * math.log10(v / 1e3)
    f.rect(DX + 218, yy + 2, wv, 16, c, "none", 0, 2, op=0.85)
    f.text(DX + 224 + wv, yy + 14, lab, 10.5, "start", "bold", c)
f.text(DX, y + 118, "数据从哪来", 11.5, "start", "bold")
f.chain(DX, y + 128, ["遥操作 ALOHA / UMI", "仿真 Isaac / MuJoCo / ManiSkill"], ORANGE, size=10, gap=14)
f.chain(DX, y + 162, ["域随机化过 sim-to-real", "人类视频学隐动作", "世界模型合成（Cosmos）"], PURPLE, size=10, gap=14)
f.text(DX, y + 214, "生成式数据扩规模最快，但真实性待验证", 10.5, color=MUTED)
y = y0 + H7 + 20

y = lineage_panel(f, y, "MM4", "⑧")
finish(f, y, "MM4", f"账本：Whisper 68 万小时 · log-Mel 80 维 · 30 s 窗口 · EnCodec 75 Hz、1.5–24 kbps · Mimi 12.5 Hz × 8 · 级联 > 1 s vs Moshi 160 / 200 ms · "
       f"RT-2 256 箱（Δx 0.12 → 第 {bins_} 箱）· π0 50 Hz 动作块 · OpenVLA 7B > 55B · 动作块 16 / 8、+46.9% · OXE 100 万+ · DROID 7.6 万 · "
       "示意：CTC 帧、RVQ 码字、级联分段延迟、多峰示范、BEV 场景")

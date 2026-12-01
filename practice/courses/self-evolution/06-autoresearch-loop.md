# 6 真实产业级 AutoResearch：改写 PyTorch `train.py`、`results.tsv` 与噪声闸门
<!-- minutes: 20 -->
<!-- know: AutoResearch Keep/Discard, results.tsv 失败记忆, val_bpb, 评测噪声与假阳性, Crash 自动恢复 -->

`karpathy/autoresearch`（10 万+ Star）之所以引爆整个社区，是因为它直接作用在**真实的大模型预训练脚本 `train.py`** 上：给 Agent 一份 `program.md`、固定时间/步数预算、单一客观指标 `val_bpb`（验证集 bits-per-byte），以及 **`git commit`（Keep）/ `git checkout`（Discard / Crash）+ `results.tsv` 实验记忆表**。

这一课我们把这套工业级闭环原汁原味搬到本机——用**小数据 + 迷你 PyTorch Transformer 语言模型（`train.py`，每轮约 1–2 秒）**在真实临时 Git 仓库里完整跑通 6 轮自主科研实验！

## 一、交互滑块：揭穿 AutoResearch 的「噪声假阳性」陷阱
先搞清为什么主指标用 **`val_bpb`（bits-per-byte）** 而非普通 per-token loss：同一段 100 字节英文，分词器 A 切成 25 个 token、均 loss=2.0（总信息量 50 nats），分词器 B 词表更大、只切 20 个 token、均 loss=2.4（总信息量 48 nats）——看单 token loss 是 A 低，其实 B 压缩得更好！换算成每字节比特数后，A 是 `0.72`、B 是 `0.69`，哪怕换了分词器也能在同一把尺子上公平比拼。

但在真实 ML 训练里，不同随机种子或小验证集会让 `val_bpb` 带上评估噪声 $\sigma$。如果只用朴素的 `if new < best: keep`，哪怕每次改动毫无用处（真实提升 = 0），只要碰巧向下抖动就会被 `git commit` 吃进主干——30 轮后表面曲线一路漂亮下降，实则全是噪音！

| 参数 / 原语 | 含义 | 默认 / 典型值 | 调大 / 调小的影响 |
| :--- | :--- | :--- | :--- |
| `STEPS` / 时间预算 | 每轮实验固定算力上限 | 45 步（本机）/ 5 分钟（GPU） | 保证所有架构改动在同一把尺子上公平比拼 |
| `val_bpb` | 验证集 bits-per-byte（`val_loss / ln 2`） | 越低越好 | 跨词表可比的单一标量目标 |
| 噪声标准差 $\sigma$ | 同配置重复跑的指标波动 | `0.005 ~ 0.05` | $\sigma$ 越大，朴素 `new < best` 制造的虚假下降越严重 |
| 显著性闸门 $\Delta_{\min}$ | 接收提交的最小降幅（如 $2\sigma/\sqrt{m}$） | `0.005` 或 $2\sigma/\sqrt{3}$ | 太小放进假阳性噪音，太大漏掉微弱但真实的正向改进 |

拖动滑块调节 `val_bpb` 噪声 $\sigma$，对比朴素 Keep vs 统计显著性闸门（`m=3, Δ > 2σ/√m`）：

```python
import evo_lab as L

ss.sweep(
    L.noise_trap_sweep,
    [0.005, 0.015, 0.03, 0.05, 0.08],
    param="val_bpb 噪声 σ",
    title="AutoResearch 隐形杀手：没有噪声门槛，随机抖动就会制造「虚假科研进步」",
    x="实验轮次",
    y="表面 val_bpb（越低越好）",
    start=0.03,
)
ss.note("把 σ 拖到 0.03 以上看蓝线：真实 val_bpb 恒为 2.00 毫无提升，朴素规则却连续误提交制造出「虚降」，而统计闸门几乎零误报。")
```

> 思考：既然提高显著性门槛 $\Delta_{\min}$ 可以杜绝假阳性 commit，为什么在真实 ML AutoResearch 里不能把 $\Delta_{\min}$ 设得极大（比如 `0.10`）？这里存在怎样的统计两类错误权衡？

## 二、真跑 PyTorch `train.py` AutoResearch 闭环（含 `results.tsv` + Crash 自动恢复）
我们在本机临时目录建一个真实的 Git 仓库，放入固定数据切分（真实 Python 源码语料，分 `train` / `val` 互不重叠）和一个 **PyTorch 迷你 GPT 语言模型 `train.py`**（每轮固定训 45 步，严格评测 `val_bpb`），依次验证 3 种状态转移：

| 状态 | 触发条件 | Git 动作 | `results.tsv` 记录 | 工程价值 |
| :--- | :--- | :--- | :--- | :--- |
| **KEEP** | 正常跑完且 `val_bpb < best - min_gain` | `git add && git commit` | 记入 commit hash 与新指标 | 推进科研主干 |
| **DISCARD** | 正常跑完但未达门槛 | `git checkout -- train.py` | 记 `discard` 与实测 `val_bpb` | 留存负样本记忆，防重踩死胡同 |
| **CRASH** | 进程非零退出 / 超时 | `git checkout -- train.py` | 记 `crash` 与报错尾行 | 自动恢复现场，不中断通宵无人值守循环 |

下面用 `L.AutoResearchRepo` 真实执行 R0（基线）→ R1（Pre-RMSNorm+SiLU）→ R2（维度 Bug Crash）→ R3（激进学习率 Discard）→ R4（Cosine+WD）→ R5（Weight Tying）：

```python
import evo_lab as L

repo = L.AutoResearchRepo(min_gain=0.005)
for desc, code in L.default_autoresearch_exps():
    repo.try_proposal(desc, code)

ss.table(repo.rows, cols=["实验假设", "本次 val_bpb", "耗时", "AST", "决策", "说明"],
         title="真实 PyTorch TinyLM AutoResearch（固定 45 步预算）")
ss.line({"主干最佳 val_bpb（越低越好）": repo.bpb_pts},
        title="AutoResearch 验证集 bits-per-byte 阶梯下降曲线", x="实验轮次", y="val_bpb")
ss.code(repo.results_tsv.read_text(encoding="utf-8"), lang="text",
        title="自动维护的 results.tsv（含 keep / discard / crash 失败记忆）")
ss.note("盯住 R2（CRASH 回滚）与 R3（DISCARD 回滚）：两者都从 git 主干清干净，但完整留在 results.tsv 里供下一轮提议者避坑，主干 val_bpb 保持单调阶梯下降。")
```

**动手改一改**：把 `L.AutoResearchRepo(min_gain=0.005)` 中的 `min_gain` 改成 `0.25` 再跑一次 → **预期**：R1、R4 等真实有效但单步降幅小于 `0.25` 的改进也会被 `DISCARD`，曲线卡死在基线 → **说明**：`min_gain` 必须贴合任务本身的噪声水平 $\sigma$，不能拍脑袋定死。

> 思考：`git log` 本身已经记录了全部 `KEEP` 提交，为什么 Karpathy 的 AutoResearch 还要专门额外维护一份不入分支历史的 `results.tsv`？

## 三、可选实跑：让本机 Claude 读 `results.tsv` + `train.py` 提出 R6
这一格完整模拟 Karpathy AutoResearch 的真实工作流：把 `results.tsv`（避免重踩 R2/R3 死胡同）和当前最佳 `train.py` 一起交给本机 Claude，让它自主提出一个全新的 PyTorch 架构/优化器改进并自动 Keep/Discard：

```python optional
import re

fence = "`" * 3
prompt = (
    f"你是 AutoResearch 研究员，目标是把 `train.py` 的 `val_bpb` 降到 {repo.best_bpb:.4f} 以下（保持 STEPS=45 和数据切分不变）。\n"
    f"历史实验记录 results.tsv：\n{fence}text\n{repo.results_tsv.read_text(encoding='utf-8')}{fence}\n"
    f"当前最佳 train.py：\n{fence}python\n{repo.train_py.read_text(encoding='utf-8')}{fence}\n"
    f"请提出一个还没试过的改动（如多头注意力、残差缩放、AdamW beta2 调整、SwiGLU 门控等），输出完整 {fence}python 代码块。"
)
m = re.search(rf"{fence}(?:python)?\n(.*?){fence}", ss.llm(prompt), re.S)
if m:
    r6 = repo.try_proposal("R6: Claude proposal", m.group(1))
    ss.kv({"Claude R6 val_bpb": f"{r6['bpb']:.4f}" if r6["bpb"] is not None else "CRASH",
           "当前最佳": f"{repo.best_bpb:.4f}", "耗时": f"{r6['dt']:.2f}s", "决策": r6["status"]},
          title="Claude 读 results.tsv 自主科研 R6")
    ss.note("看决策与耗时：无论 Claude 提出的 R6 是 KEEP、DISCARD 还是 CRASH，AutoResearchRepo 都能自动记账并保持 Git 主干处于最近一次稳定最优提交。")
```

> 思考：在无人值守跑通宵 AutoResearch 时，如果 Claude 连续 8 轮都提出 `DISCARD` 或 `CRASH`，你应该在控制循环里加入什么策略来跳出局部停滞？

## 四、对照与防坑：小实验 vs 工业界大规模 AutoResearch
| 维度 | 课程小实验（TinyLM 45 步） | 工业界大规模预训练 AutoResearch | 常见坑与防线 |
| :--- | :--- | :--- | :--- |
| **防指标作弊** | `train.py` 同时含数据切分与训练循环 | 必须把**数据切分、步数/时间硬限制、验证器**拆进只读 `eval_harness.py` | 若允许改任意行，Agent 会偷偷加大 `STEPS` 或把验证集混进训练集 |
| **单链贪心局限** | 架构超参相对平滑，单链有效 | 遇到多峰欺骗地形（需先改结构短期变差再变好）会直接被 Discard | 复杂算法搜索需升级到第 7 课的 **MAP-Elites + 岛屿模型** |
| **算力成本账** | 每轮 1 秒，几乎零成本 | 每轮 5 分钟 GPU × 200 轮 = 几十小时卡时 | 先用代理小模型快筛，高置信改动再晋级大模型复核 |

> 思考：在上面的 `train.py` 实验里，如果我们允许 Agent 自由修改 `train.py` 的任意行，它可能会偷偷把 `STEPS = 45` 改成 `STEPS = 200`，或者把 `va_data` 混进 `tr_data` 来作弊刷低 `val_bpb`。在真实产业级 AutoResearch 系统里，代码结构应该怎么拆分才能彻底杜绝这类作弊？

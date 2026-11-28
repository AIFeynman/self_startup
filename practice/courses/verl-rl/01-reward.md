# 1 任务与奖励：GSM8K 在 verl 里长什么样、怎么判分
<!-- minutes: 30 -->
<!-- know: RLVR 可验证奖励, 规则奖励, 格式奖励, 奖励稀疏, reward hacking, verl 数据格式 -->

RL 只学奖励告诉它的东西。奖励函数写得松，模型学会钻空子；写得严，模型一开始拿不到分、什么也学不到。这一课把 GSM8K 从原始数据一路走到 verl 的奖励：数据格式 → 判分源码 → 在真实回答上对比 strict / flexible 两种判分，看它们怎么决定后面能不能学。

## GSM8K 原始数据
每道题两列：`question` 和 `answer`。`answer` 是人写的解题过程，`<<48/2=24>>` 是标注的计算器调用，最后一行 `#### 72` 是最终答案。RL 只用最终答案当标准答案，解题过程不给模型看。

```python
import rl_lab as L
train = L.gsm8k("train")
row = train.iloc[0]
ss.compare("question", row["question"], "answer（人写的解题过程）", row["answer"], title=f"GSM8K 训练集第 0 题（共 {len(train)} 题）")
ss.kv({"标准答案（#### 之后）": L.ground_truth(row["answer"]), "解题过程行数": row["answer"].count("\n"),
       "训练集平均解题步数": f"{train['answer'].str.count(chr(10)).mean():.1f}"}, "RL 用到的只有最终答案")
```

## 转成 verl 的数据格式
verl 训练器读 parquet，每行固定几个字段。官方的 `examples/data_preprocess/gsm8k.py` 做的事就是下面这段：题目后面拼一句指令，最终答案放进 `reward_model.ground_truth`。

| 字段 | 谁用 | 作用 |
|---|---|---|
| `data_source` | 奖励管理器 | 按它选判分函数：`openai/gsm8k` → `gsm8k.compute_score` |
| `prompt` | Rollout | 对话消息列表，套 chat template 后送去生成 |
| `reward_model.ground_truth` | 判分函数 | 标准答案 |
| `extra_info` | 判分函数（可选） | 原题、原答案、序号，自定义奖励函数可以用 |

```python
import pandas as pd
L.src("examples/data_preprocess/gsm8k.py", "process_fn", mark=("instruction_following", "ground_truth", "data_source"), title="官方预处理：examples/data_preprocess/gsm8k.py")
path = L.verl_parquet("train"); L.verl_parquet("test")
df = pd.read_parquet(path)
r0 = df.iloc[0]
ss.table([[k, type(r0[k]).__name__, L.short(str(r0[k]), 160, tail=False)] for k in df.columns], cols=["字段", "类型", "第 0 行的值"],
         title=f"{path}：{len(df)} 行，verl 的 data.train_files 指向它")
```

> 思考：指令是拼进题目里的（`question + " " + instruction`），没有用 system prompt。换成 system prompt 会改变什么？（提示：想想 chat template 和模型在 SFT 时见过的格式。）

## verl 的 GSM8K 判分源码
奖励管理器拿到一条回答，按 `data_source` 分发到判分函数：

```python
L.src("verl/utils/reward_score/__init__.py", "default_compute_score", mark=("openai/gsm8k",), max_lines=24, title="按 data_source 分发：default_compute_score（前 24 行）")
L.src("verl/utils/reward_score/gsm8k.py", "extract_solution", mark=("_SOLUTION_CLIP_CHARS]", "#### (", "reversed(answer)"), title="抽答案：strict 只认 #### 数字，flexible 取最后一个数")
L.src("verl/utils/reward_score/gsm8k.py", "compute_score", mark=("return 0", "return score", "return format_score"), title="判分：抽不到 → 0；对了 → score；抽到但错了 → format_score")
```

读源码能看出三个容易忽略的细节：
1. **只看最后 300 个字符**（`_SOLUTION_CLIP_CHARS`）。答案写在前面、后面又啰嗦一大段，就抽不到。
2. **字符串比较**：`18.00` 和 `18` 不相等。
3. **`format_score`**：答案格式对但数字错时给的分，默认 0。设成 0.1 就是一个最简单的「格式分」。

## 构造的边界例子：两种判分各在哪里出错
下面的回答是**构造的**（不是模型输出），专门用来看判分规则的边界。标准答案都是 18。

```python
from verl.utils.reward_score import gsm8k as G
cases = [
    ("标准格式", "16 - 3 - 4 = 9 eggs, 9 * 2 = 18.\n#### 18"),
    ("\\boxed{} 格式", "So she makes $\\boxed{18}$ dollars."),
    ("自然语言", "Janet makes 18 dollars every day."),
    ("答完又补一句带数字的话", "#### 18\nI double-checked it 2 times."),
    ("小数格式", "#### 18.00"),
    ("千分位逗号（标准答案 1000）", "#### 1,000"),
    ("答案在开头，后面很长", "#### 18\n" + "Let me explain the reasoning in more detail. " * 8),
    ("格式对、数字错", "#### 17"),
]
rows = []
for name, text in cases:
    gt = "1000" if "1000" in name else "18"
    rows.append([name, L.short(text, 50, tail=False), G.extract_solution(text, "strict"), G.extract_solution(text, "flexible"),
                 G.compute_score(text, gt), G.compute_score(text, gt, method="flexible"), G.compute_score(text, gt, format_score=0.1)])
ss.table(rows, cols=["例子（构造）", "回答", "strict 抽到", "flexible 抽到", "strict 分", "flexible 分", "strict + format_score=0.1"],
         title="同一个回答，三种判分设置")
```

> 思考：flexible 把「我检查了 2 遍」里的 2 当成答案。如果用 flexible 训练足够久，模型可能学到什么奇怪的习惯？strict 又可能逼出什么习惯？

## 真实回答：验证集上 strict 几乎全 0
verl 的验证默认用贪心解码（`actor_rollout_ref.rollout.val_kwargs.do_sample=False`）。这里也一样：前 32 道测试题、贪心、最长 400 token，两种判分各算一遍。约 30 秒。

```python
import torch
policy = L.load_model()
val = L.problems("test", 32, start=0)
gr = L.rollout_problems(policy, val, n=1, max_new=400, temperature=0)
strict, flex = L.score(gr.texts, gr.gts, "strict"), L.score(gr.texts, gr.gts, "flexible")
n = len(gr)
ss.bars([("格式对（#### 数字）", sum(map(L.has_format, gr.texts)) / n * 100), ("写了 \\boxed{}", sum("\\boxed" in t for t in gr.texts) / n * 100),
         ("被截断", gr.truncated.float().mean().item() * 100), ("strict 正确率", sum(strict) / n * 100), ("flexible 正确率", sum(flex) / n * 100)],
        title=f"32 道测试题 · 贪心解码（生成 {gr.gen_s:.0f}s）", unit="%")
ss.table([[p["gt"], strict[i], flex[i], L.short(gr.texts[i], 90)] for i, p in enumerate(val[:10])], cols=["标准答案", "strict", "flexible", "回答结尾"], title="前 10 题")
```

模型能做对一部分题（flexible 正确率），但它习惯写 `\boxed{}`，不写 `####`，strict 判分就几乎全是 0。

## 判分方式决定了「能不能学」
训练时不是贪心，而是每题采 n 个回答（verl rollout 默认温度 1.0）。GRPO 的优势是**组内**比较：同一道题的 4 个回答分数都一样（全 0 或全 1），优势就全是 0，这一组白采。下面 8 道题 × 4 个回答，用 verl 的 `compute_grpo_outcome_advantage` 在**同一批回答**上算三种判分下的优势。约 30 秒。

```python
from verl.trainer.ppo import core_algos as C
ro = L.rollout_problems(policy, val[:8], n=4, max_new=400, temperature=1.0, seed=0)
n = len(ro)
S = {"strict": L.score(ro.texts, ro.gts, "strict"), "flexible": L.score(ro.texts, ro.gts, "flexible"),
     "strict+fmt0.1": L.score(ro.texts, ro.gts, "strict", format_score=0.1)}
rows, summary = [], []
for name, sc in S.items():
    adv, _ = C.compute_grpo_outcome_advantage(L.outcome_rewards(sc, ro.response_mask).cpu(), ro.response_mask.cpu(), ro.index)
    seq_adv = L.seq_mean(adv, ro.response_mask.cpu())
    g = L.groups(ro.index, sc)
    summary.append([name, f"{sum(sc) / n:.2f}", f"{L.degenerate(ro.index, sc)} / {len(g)}", f"{(seq_adv.abs() > 1e-6).float().mean():.0%}",
                    f"{seq_adv.abs().max():.2f}"])
    for q, v in g.items():
        a = [round(x, 2) for x, k in zip(seq_adv.tolist(), ro.index) if k == q]
        rows.append([name, q, v, a])
ss.table(summary, cols=["判分", "平均奖励", "退化组（组内分数全相同）", "优势非 0 的回答占比", "最大 |优势|"], title=f"同一批 32 个回答（温度 1.0，生成 {ro.gen_s:.0f}s），三种判分")
ss.table(rows, cols=["判分", "题", "4 个回答的分数", "verl 算出的组内优势"], title="每组的分数和优势")
d = {k: L.degenerate(ro.index, v) for k, v in S.items()}
ss.note(f"读图要点：strict 下 {d['strict']}/8 组是退化组（分数全相同），这些组优势全 0、梯度为 0；flexible 下退化组降到 {d['flexible']}/8，"
        f"答对的回答在组内拿到正优势。format_score=0.1 只在「写了 #### 但答错」时生效，模型很少写 ####，所以帮助有限。"
        "第 8 课官方日志里前 30 步验证集从 1% 涨到 46%，主要就是模型学会了按 #### 输出。")
ss.table([["判分方式 strict → flexible", "退化组比例、优势非 0 占比、平均奖励", "flexible 不要求 ####，模型原有的 \\boxed 写法也能拿分"],
          ["format_score 0 → 0.1", "strict 下的组内方差", "写了 #### 但答错的回答比没写的高 0.1；只有模型偶尔写 #### 时才有用"],
          ["只看最后 300 字符", "长回答的得分", "答案写在前面、后面啰嗦，会被判 0"],
          ["指令措辞（提示词）", "格式率", "提示词越明确，模型越可能按 #### 输出（可以自己改 INSTR 试）"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="奖励设置 → 指标")
```

> 思考：用 flexible 训练，模型不需要学 `####` 也能拿分；但评测时如果用 strict，分数会很难看。训练用的奖励和评测用的指标不一致，会发生什么？

## 自己写奖励函数接进 verl
verl 允许用任意 Python 函数替换默认判分，配置两行：`reward.custom_reward_function.path=我的文件.py`、`reward.custom_reward_function.name=函数名`。函数签名和 `default_compute_score` 一样，返回一个分数（或带 `score` 键的字典，其他键会作为额外指标记进日志）。

下面写「答案对 1 分，格式对再加 0.1」。格式怎么判是个坑：模型很爱写 Markdown 四级标题 `#### Step 1`，如果只查字符串里有没有 `"#### "`，这些回答白拿格式分——这是最小号的 **reward hacking**。两种写法在同一批回答上对比：

```python
def naive_score(data_source, solution_str, ground_truth, extra_info=None):
    acc = G.compute_score(solution_str, ground_truth, method="flexible")
    fmt = 0.1 if "#### " in solution_str else 0.0                  # 有漏洞：Markdown 标题也算
    return {"score": acc + fmt, "acc": acc, "format": fmt}
def my_score(data_source, solution_str, ground_truth, extra_info=None):
    acc = G.compute_score(solution_str, ground_truth, method="flexible")
    fmt = 0.1 if G.extract_solution(solution_str, "strict") is not None else 0.0   # 必须是「#### 数字」
    return {"score": acc + fmt, "acc": acc, "format": fmt}
rows = []
for name, fn in (("只查 \"#### \"", naive_score), ("要求 #### 数字", my_score)):
    res = [fn("openai/gsm8k", t, g) for t, g in zip(ro.texts, ro.gts)]
    sc = [r["score"] for r in res]
    rows.append([name, f"{sum(sc) / n:.3f}", f"{sum(r['acc'] for r in res) / n:.3f}", sum(r["format"] > 0 for r in res), f"{L.degenerate(ro.index, sc)} / 8"])
ss.table(rows, cols=["格式判定", "平均奖励", "其中答对", "拿到格式分的回答数", "退化组"], title="同一批 32 个回答，两种自定义奖励")
fooled = [t for t in ro.texts if "#### " in t and not L.has_format(t)]
if fooled:
    i = fooled[0].index("#### ")
    ss.compare("被误判为「格式对」的回答片段", fooled[0][max(0, i - 80):i + 120], "它其实是", "Markdown 四级标题，不是最终答案", title=f"{len(fooled)} 个回答钻了这个空子")
```

> 思考：返回字典时多出来的 `acc` 键很有用——第 9 课 DAPO 的动态采样就按 `acc` 过滤「全对 / 全错」的组，而不是按带格式分的总分。为什么要区分？

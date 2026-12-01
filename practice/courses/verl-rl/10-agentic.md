# 10 Agentic RL：多轮工具调用和 response_mask
<!-- minutes: 40 -->
<!-- know: Agentic RL, agent loop, 工具调用, hermes 格式, response_mask, Continuous Token, 多轮 rollout, 冷启动 -->
<!-- gpu: optional -->

前面的 rollout 都是「prompt → 一段回答」。Agentic RL 里模型在一条轨迹中**多次**生成：想一步 → 调工具 → 读工具结果 → 再想。整条轨迹被拼成一个长序列交给训练器，但里面混着两种 token：

- 模型自己生成的（推理、工具调用的 JSON）——要算损失、算比率、算 KL；
- 不是模型生成的（工具返回的结果、对话模板插入的 `<|im_start|>user` 之类）——**不能**算损失：模型没有「选择」它们，对它们求策略梯度没有意义，还会教模型去背工具输出。

`response_mask` 就是区分这两种 token 的那一列 0/1。比如一条两轮轨迹 `[模型: 调计算器 12*8] → [工具返回: 96] → [模型: 答案是 96]`，对应的 mask 就是 `[1,1,1, 0,0, 1,1,1]`——只给模型自己写的部分打 1，把计算器吐出的 `96` 盖住（0）。单轮时它只区分「回答 / 填充」（第 2 课），多轮时它在回答中间也会出现大段的 0。

## verl 的 agent loop：一个三状态的循环
verl 的 `ToolAgentLoop` 是一个状态机：PENDING（渲染初始 prompt）→ GENERATING（生成一段，解析工具调用）→ PROCESSING_TOOLS（执行工具、把结果拼回去）→ 回到 GENERATING，直到模型不再调工具或到了轮数 / 长度上限。

```python
import rl_lab as L
L.src("verl/experimental/agent_loop/tool_agent_loop.py", lines=(169, 180), mark=("PENDING", "GENERATING", "PROCESSING_TOOLS"), title="tool_agent_loop.py · 状态机主循环")
L.src("verl/experimental/agent_loop/tool_agent_loop.py", lines=(272, 308), mark=("ct_merge_assistant_token", "response_mask = response_mask", "extract_tool_calls", "PROCESSING_TOOLS"),
      title="tool_agent_loop.py · GENERATING：生成后把 token 和 mask 一起拼上")
L.src("verl/utils/tokenizer/continuous_token.py", lines=(392, 400), mark=("[0] * inserted_token_count", "[1] * merge_result.appended_token_count"),
      title="continuous_token.py · align_response_metadata：模型生成的 token 记 1，其他记 0")
```

> 思考：在 `GENERATING → PROCESSING_TOOLS → GENERATING` 循环里，为什么每轮工具返回后都要调用 `merge_context_tokens` 重新对齐 token 和 `response_mask`，而不是直接把工具文本 tokenize 后硬拼到 `ids` 末尾？（提示：想想 BPE 跨边界切分和对话模板特殊 token。）

## 工具和 prompt
工具用 verl 的 `@function_tool` 注册（`lib/agent_tools.py`，云端训练时通过 `multi_turn.function_tool_path` 加载的是同一个文件）。schema 从函数签名和 docstring 自动生成，Qwen 的对话模板把它渲染进 system prompt：

```python
import inspect, json
from verl.experimental.agent_loop.tool_parser import ToolParser
from verl.utils.tokenizer.continuous_token_wiring import create_continuous_token_builder
tok = L.tokenizer()
tool = L.calculator_tool()
schema = tool.tool_schema.model_dump(exclude_unset=True, exclude_none=True)
parser = ToolParser.get_tool_parser("hermes", tok)
builder = create_continuous_token_builder(tok, hf_model_type="qwen2")
ss.code(inspect.getsource(tool.fn), "python", title="lib/agent_tools.py · calculator")
ss.code(json.dumps(schema, ensure_ascii=False, indent=1), "json", title="verl 自动生成的 OpenAI 工具 schema")
p0 = L.problems("test", 1, start=0)[0]
ids0 = builder.build_initial_tokens([{"role": "system", "content": L.AGENT_SYSTEM}, {"role": "user", "content": p0["question"]}], tools=[schema])
ss.code(tok.decode(ids0), "text", title=f"{type(builder).__name__}.build_initial_tokens 渲染出的初始 prompt（{len(ids0)} token）")
```

> 思考：OpenAI 工具 schema 是直接渲染进 system prompt 的。如果给模型挂 30 个工具而不是 1 个计算器，prompt 长度、KV cache 显存和工具选择准确率分别会怎么变？

## 手写一个 agent loop，跑真实的多轮轨迹
下面的循环和 `ToolAgentLoop` 一一对应：生成用本机 HF 模型（verl 里是 vLLM / SGLang 服务），解析用 verl 的 `HermesToolParser`，拼 token 和 mask 用 verl 的 `QwenContinuousTokenBuilder`。4 道测试题 × 每题 2 条轨迹，温度 1.0，最多 3 轮，每段最多 160 token（约 20 秒）：

```python
import time, torch
from verl.tools.function_tool import normalize_function_tool_return
policy = L.load_model()
dev = next(policy.parameters()).device
async def run_agent(p, seed, temperature=1.0, max_turns=3, max_new=160):
    torch.manual_seed(seed)
    messages = [{"role": "system", "content": L.AGENT_SYSTEM}, {"role": "user", "content": p["question"]}]
    ids = builder.build_initial_tokens(messages, tools=[schema])                                     # PENDING
    n_prompt, mask, segs, calls_log = len(ids), [], [], []
    for turn in range(1, max_turns + 1):
        x = torch.tensor([ids], device=dev)                                                         # GENERATING
        with torch.no_grad():
            o = policy.generate(input_ids=x, attention_mask=torch.ones_like(x), max_new_tokens=max_new, do_sample=True, temperature=temperature,
                                pad_token_id=tok.pad_token_id)
        new = o[0, len(ids):].tolist()
        new = new[:next((k for k, t in enumerate(new) if t in L.end_ids()), len(new) - 1) + 1]
        mr = builder.merge_assistant_tokens(ids, new)
        mask, _ = builder.align_response_metadata(mr, mask)
        ids = mr.token_ids
        segs.append(("assistant", len(new)))
        content, calls = await parser.extract_tool_calls(new, [tool.tool_schema])
        messages.append({"role": "assistant", "content": content,
                         **({"tool_calls": [{"type": "function", "function": {"name": c.name, "arguments": json.loads(c.arguments)}} for c in calls]} if calls else {})})
        if not calls or turn == max_turns:
            break
        prev = list(messages)                                                                        # PROCESSING_TOOLS
        for c in calls:
            try:
                resp, _, _ = normalize_function_tool_return(await tool.call(json.loads(c.arguments)))
                text = resp.text
            except Exception as e:
                text = f"error: {type(e).__name__}"
            messages.append({"role": "tool", "content": text})
            calls_log.append((c.arguments, text))
        mr = builder.merge_context_tokens(prev, messages, ids, tools=[schema])
        mask, _ = builder.align_response_metadata(mr, mask)
        segs.append(("tool", len(mr.token_ids) - len(ids)))
        ids = mr.token_ids
    resp_text = tok.decode(ids[n_prompt:], skip_special_tokens=True)
    return {"q": f"q{p['idx']}", "ids": ids, "n_prompt": n_prompt, "mask": mask, "segs": segs, "calls": calls_log, "turns": sum(k == "assistant" for k, _ in segs),
            "score": L.score([resp_text], [p["gt"]])[0], "text": resp_text}
probs = L.problems("test", 4, start=0)
trajs, rows, t0 = [], [], time.time()
cols = ["题", "轨迹", "生成轮数", "工具调用", "回答 token", "mask=1", "mask=0", "flexible 分数"]
v = ss.table([], cols=cols, title="准备中")
jobs = [(p, s) for p in probs for s in range(2)]
for k, (p, s) in enumerate(jobs, 1):
    tr = await run_agent(p, seed=s)
    assert len(tr["mask"]) == len(tr["ids"]) - tr["n_prompt"]
    trajs.append(tr)
    rows.append([tr["q"], s, tr["turns"], " ; ".join(f"{a} → {r}" for a, r in tr["calls"]) or "（没调）", len(tr["mask"]), sum(tr["mask"]), len(tr["mask"]) - sum(tr["mask"]), tr["score"]])
    v.update(rows=rows, cols=cols, title=f"多轮 rollout · 第 {k}/{len(jobs)} 条 · {time.time() - t0:.0f}s")
n_call = sum(1 for t in trajs if t["calls"])
ss.kv({"调用过工具的轨迹": f"{n_call}/{len(trajs)}", "平均生成轮数": f"{sum(t['turns'] for t in trajs) / len(trajs):.2f}",
       "mask=0 的 token 占回答的比例": f"{sum(len(t['mask']) - sum(t['mask']) for t in trajs) / sum(len(t['mask']) for t in trajs):.1%}"}, title="这批轨迹")
ss.note("读结果要点：盯住「调用过工具的轨迹」与「flexible 分数」两项——未经工具 SFT 冷启动的 0.5B 模型极少主动调工具，即便调了也容易把 tool_response 原样抄进正文，直接上纯 RL 很难产生正负对比信号。")
```

0.5B 的指令模型**不太会主动调工具**：本机这次 8 条里只有 2 条调了计算器，其余第一轮就自己写完（或写到 160 token 被截断）。调了工具也不等于答对：q0 那条把题意列错了式子，计算器老老实实算出了错的数；q2 那条拿到结果后，把 `<tool_response>…</tool_response>` 原样抄进了自己的回答——它在模仿上下文里见过的格式。这批 8 条的 flexible 分数全是 0。这正是 Agentic RL 的冷启动问题——如果一开始几乎没有调工具的轨迹，RL 就没有「调工具比不调好」的对比信号。常见做法是先用少量工具调用数据做 SFT，或者在 prompt 里给示例，再上 RL。

> 思考：verl 的奖励只看最终答案。一条「调了工具但答错」的轨迹和一条「没调工具但答对」的轨迹，GRPO 会鼓励哪一个？这对学会用工具是好是坏？

## response_mask 长什么样
取一条调过工具的轨迹（没有就取最长的一条），把回答部分逐 token 画出来：高亮的是 mask=1（模型生成），不高亮的是 mask=0（工具结果和模板插入的 token）。

```python
tr = max(trajs, key=lambda t: (len(t["calls"]) > 0, len(t["segs"]), len(t["mask"])))
resp = tr["ids"][tr["n_prompt"]:]
ss.pieces([(tok.decode([t]), t, bool(m)) for t, m in zip(resp, tr["mask"])], title=f"{tr['q']}：回答部分 {len(resp)} 个 token，高亮 = response_mask 为 1")
pos, seg_rows = 0, []
for kind, n in tr["segs"]:
    m = tr["mask"][pos:pos + n]
    seg_rows.append([kind, n, sum(m), L.short(tok.decode(resp[pos:pos + n]), 120, tail=False)])
    pos += n
ss.table(seg_rows, cols=["段", "token 数", "其中 mask=1", "内容开头"], title="按段拆开：哪一段是谁写的")
ss.note("读结果要点：盯住表格「其中 mask=1」一列——assistant 段全部为 1（含结尾 <|im_end|>），而 tool 段及插入的对话模板 token 严格为 0，确保工具返回完全不进入策略损失。")
```

> 思考：工具返回段的开头是 `<|im_end|>`、`<|im_start|>user`、`<tool_response>` 这些模板 token，它们也是 mask=0。为什么 assistant 那段末尾的 `<|im_end|>` 却是 mask=1？（提示：第 2 课，模型要学会「什么时候停」。）

## 改一个参数：不 mask 工具输出会怎样
同一批轨迹，用当前策略算出每个回答 token 的 log 概率，然后分别按「真实 response_mask」和「全 1（不区分谁写的）」聚合，看损失里有多少来自工具输出：

```python
from verl.utils.torch_functional import logprobs_from_logits
stats = []
for tr in trajs:
    x = torch.tensor([tr["ids"]], device=dev)
    with torch.no_grad():
        logits = policy(input_ids=x).logits[0, tr["n_prompt"] - 1:-1].float()
    lp = logprobs_from_logits(logits, x[0, tr["n_prompt"]:]).cpu()
    m = torch.tensor(tr["mask"], dtype=torch.float32)
    stats.append((lp, m))
lp_all = torch.cat([s[0] for s in stats])
m_all = torch.cat([s[1] for s in stats])
nll1, nll0 = -(lp_all * m_all).sum() / m_all.sum(), -(lp_all * (1 - m_all)).sum() / (1 - m_all).sum().clamp(min=1)
share0 = (-(lp_all * (1 - m_all)).sum() / -lp_all.sum())
ss.table([["真实 response_mask", int(m_all.sum()), f"{nll1:.3f}", "0%"],
          ["全 1（不 mask 工具输出）", len(m_all), f"{-lp_all.mean():.3f}", f"{share0:.0%}"]],
         cols=["loss mask", "参与损失的 token", "平均 −log π（token-mean）", "其中来自 mask=0 token 的份额"], title=f"{len(trajs)} 条真实轨迹：mask=1 token 平均 −log π {nll1:.3f}，mask=0 token {nll0:.3f}")
ss.note("读结果要点：对比两行的「平均 −log π」与「来自 mask=0 的份额」——外部工具输出的 token 对模型来说很意外（−log π 极大），如果不 mask，它们会不成比例地主导梯度，逼模型去自己编造工具返回。")
```

mask=0 的 token 不是模型采样出来的，模型对它们的概率往往很低（−log π 大）：不 mask 的话，它们在损失里占的份额远超 token 数比例，策略梯度会去「推高模型自己写出工具结果的概率」——模型学到的是**编造工具输出**，而不是调用工具。

> 思考：为什么 mask=0 的工具输出 token 平均 `−log π` 往往远高于模型自己写的 mask=1 token？如果一段检索 Agent 轨迹里外部搜索返回了 2000 token 的网页原文却忘了 mask，训练梯度会被谁主导？

## 云端：verl 的 tool agent 训 60 步（可选）
和第 8 课同样规模，换成多轮：数据里带 `agent_name=tool_agent` 和 system prompt，`multi_turn.enable=True`，工具从 `lib/agent_tools.py` 加载，最多 3 轮生成。

```python long cloud optional
import pathlib
import rl_lab as L
train, test = L.tool_agent_parquet("train"), L.tool_agent_parquet("test")
tag = pathlib.Path(L.__file__).parent / "step_tag.py"
STEPS = 60
cmd = f"""set -o pipefail; VERL_FILE_LOGGER_PATH=out/agent_run.jsonl uv run --frozen --all-packages --extra vllm --extra fsdp python3 -m verl.trainer.main_ppo \\
 algorithm.adv_estimator=grpo algorithm.use_kl_in_reward=False \\
 data.train_files={train} data.val_files={test} data.train_batch_size=64 data.max_prompt_length=1024 data.max_response_length=1024 \\
 data.filter_overlong_prompts=True data.truncation=error data.return_raw_chat=True \\
 actor_rollout_ref.model.path={L.model_dir()} actor_rollout_ref.model.enable_gradient_checkpointing=True \\
 actor_rollout_ref.actor.optim.lr=1e-6 actor_rollout_ref.actor.ppo_mini_batch_size=16 actor_rollout_ref.actor.ppo_micro_batch_size_per_gpu=8 \\
 actor_rollout_ref.actor.use_kl_loss=True actor_rollout_ref.actor.kl_loss_coef=0.001 actor_rollout_ref.actor.kl_loss_type=low_var_kl \\
 actor_rollout_ref.rollout.name=vllm actor_rollout_ref.rollout.mode=async actor_rollout_ref.rollout.n=4 actor_rollout_ref.rollout.gpu_memory_utilization=0.5 \\
 actor_rollout_ref.rollout.multi_turn.enable=True actor_rollout_ref.rollout.multi_turn.format=hermes \\
 actor_rollout_ref.rollout.multi_turn.function_tool_path={L.AGENT_TOOLS} actor_rollout_ref.rollout.multi_turn.max_assistant_turns=3 \\
 actor_rollout_ref.rollout.log_prob_micro_batch_size_per_gpu=16 actor_rollout_ref.ref.log_prob_micro_batch_size_per_gpu=16 \\
 trainer.logger='["console","file"]' trainer.project_name=verl_rl_course trainer.experiment_name=qwen05b_tool_agent_gsm8k \\
 trainer.rollout_data_dir=out/rollout_data_agent trainer.n_gpus_per_node=1 trainer.nnodes=1 \\
 trainer.save_freq=-1 trainer.test_freq=10 trainer.val_before_train=True trainer.total_training_steps={STEPS} \\
 2>&1 | python3 -u {tag} {STEPS}"""
ss.train_live(cmd, title="verl tool agent · Qwen2.5-0.5B · GSM8K",
              metrics=("critic/score/mean", "num_turns/mean", "tool_call_counts/mean", "response_length/mean", "actor/entropy"))
ss.note("读结果要点：多轮看板比单轮多了 num_turns/mean 和 tool_call_counts/mean——如果这两个数一直贴近 1 和 0，说明模型卡在冷启动，还没学会主动调工具。")
```

> 思考：多轮配置里必须设 `actor_rollout_ref.rollout.mode=async` 并打开 `data.return_raw_chat=True`。如果把 `max_assistant_turns` 改成 `1`，这个多轮流程会退化成什么？

## 对照与防坑
| 维度 | 单轮 RLVR（第 1–9 课） | 多轮 Agentic RL（本课） | 工业界高频坑 |
|---|---|---|---|
| `response_mask` | 连续一段 1 后接右填充 0 | 1 和 0 交替（模型输出=1，工具/模板=0） | 忘了 mask 工具输出，模型学会「自己幻觉工具结果」 |
| 冷启动依赖 | 中（能输出格式即可起步） | 极高（不会调工具则无正向对比轨迹） | 必须先做少量多轮工具 SFT 或给 few-shot 示例再上 RL |
| 信用分配 | 单轮推理共享 1 个标量分 | 10+ 轮轨迹共享 1 个分容易「连坐」正确工具调用 | 长程任务需引入步级环境检查（PRM）或分叉采样 |
| Rollout 调度 | 批量同步生成 | 必须 `async` 并发（避免等慢工具时 GPU 空转） | 需给工具设超时与沙箱隔离，防止单条坏请求卡死整批 |

```python
ss.note(f"读图要点：多轮轨迹是一条长序列，response_mask 把模型写的（1）和工具 / 模板写的（0）分开；这批 {len(trajs)} 条轨迹里只有 {n_call} 条调了工具（冷启动问题）；"
        f"mask=0 token 的平均 −log π 是 {nll0:.2f}，mask=1 是 {nll1:.2f}，不 mask 的话它们占了 {share0:.0%} 的损失。")
ss.table([["loss mask：response_mask → 全 1", f"参与损失的 token {int(m_all.sum())} → {len(m_all)}、工具输出占损失 0% → {share0:.0%}", "工具输出不是模型采样的，概率低、梯度大"],
          ["multi_turn.max_assistant_turns", "num_turns/mean、回答长度", "每条轨迹最多生成几段"],
          ["max_tool_response_length", "mask=0 段的长度、显存", "工具结果过长会被截断（tool_response_truncate_side）"],
          ["system prompt / SFT 冷启动", "tool_call_counts/mean", "初始模型很少主动调工具"]],
         cols=["改什么", "影响哪些指标", "为什么"], title="Agentic RL 设置 → 指标")
del policy
L.free()
```

> 思考：如果工具很慢（比如调用一次要几秒的搜索引擎），同步地「生成 → 等工具 → 再生成」会让 GPU 大量空转。verl 的 agent loop 为什么全是 `async`？它和第 7 课说的 v1 训练器异步 rollout 是什么关系？

## 前沿：长程多轮的信用分配（Outcome Reward vs Turn-level 奖励）
上面的多轮训练用的是最简单的 **结果奖励（ORM / Outcome Reward）**：整条轨迹跑完，只看最终答案对不对，然后把同一个标量优势广播到所有 `mask=1` 的轮次。

在 2–3 轮简单算术题里这够用；但在 10–30 轮的真实 Coding / DeepResearch Agent 任务里，ORM 会遇到严重的 **信用分配（Credit Assignment）** 问题：如果前 3 轮搜索、读文件、定位 bug 全做对了，只在第 4 轮写改代码时手滑少写了一个括号导致测试失败，ORM 会把前 3 轮**正确的工具调用也一起打成负优势**。

前沿 Agentic RL 通常结合三种手段缓解：
- **Turn-level / 过程奖励（PRM / 步级环境检查）**：每轮工具调用后给中间分（如工具语法合法、检索命中、单测通过数上升），再按每轮做折扣累加；
- **树状分叉采样（Tree / Branch Rollout）**：从同一个中间状态分叉采多条后续轨迹，直接算出「这一步」的局部组内优势；
- **上下文折叠（Context Folding / 轨迹摘要）**：长程多轮里把过长历史压缩后继续 rollout，训练时把折叠边界也正确纳入 mask。

下面用一个 4 轮轨迹对照 ORM 与 Turn-level 折扣奖励给每一轮分配的信号：

```python
turns = ["第 1 轮：搜索定位文件（对）", "第 2 轮：读取关键函数（对）", "第 3 轮：运行复现脚本（对）", "第 4 轮：改代码漏括号（错）"]
orm_adv = [-1.0, -1.0, -1.0, -1.0]                        # 只有最终结果分 -1：前 3 轮全被连坐
step_r = [+0.3, +0.3, +0.4, -1.0]                         # 步级环境反馈（前 3 轮工具/复现有效，第 4 轮单测失败）
gamma = 0.5                                               # 局部折扣：让每轮主要对当前与紧邻结果负责
turn_ret = []
g = 0.0
for r in reversed(step_r):
    g = r + gamma * g
    turn_ret.append(round(g, 3))
turn_ret.reverse()
ss.table([[t, f"{o:+.2f}", f"{sr:+.2f}", f"{tr:+.3f}"] for t, o, sr, tr in zip(turns, orm_adv, step_r, turn_ret)],
         cols=["轮次与行为", "ORM 整条共享信号", "步级即时奖励", "Turn-level 折扣回报 (γ=0.5)"],
         title="长程多轮信用分配：ORM 会连坐前 3 轮，步级回报能保留正向工具行为")
ss.note("读结果要点：对比第 1–3 行的「ORM」与「Turn-level」两列——ORM 把前 3 轮全打成 -1.00，而步级折扣回报保留了第 1、2 轮的正向信号，仅把主要负反馈集中在出错的第 4 轮及紧邻的第 3 轮。")
```

**动手改一改**：
- 把上面代码里的 `gamma = 0.5` 改成 `gamma = 0.95` 和 `gamma = 0.0` 再跑一次 → 预期：`gamma=0.95` 时第 4 轮的 `-1.0` 会强烈倒灌回前几轮；`gamma=0.0` 时每轮只看当下即时奖励、完全不管最终任务成败 → 说明：`gamma` 权衡了「避免连坐」与「最终结果导向」。

> 思考：引入步级过程奖励（PRM）虽然缓解了连坐，但也带来了一个新风险——模型可能为了刷中间分而反复调用「稳赚小分」的工具（Reward Hacking）。如果让你设计 Coding Agent 的步级奖励，你会怎么防这种刷分？

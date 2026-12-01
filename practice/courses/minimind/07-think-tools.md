# 7 自适应思考与工具调用
<!-- minutes: 15 -->
<!-- know: 思考模式 think 标签, open_thinking, chat_template, Tool Calling, tool_call 格式, 多轮工具调用 -->

`2026-03` 起，仓库删掉了单独的 `train_reason.py`，也不再发布 `reason_*.pth` 权重。minimind 不再单独训一个「推理模型」，而是把「要不要显式思考」下沉到**对话模板**：模板总会预留 `<think></think>` 结构，同一个模型在推理时用 `open_thinking` 开关切换。
- `open_thinking=0`：模板注入空的 `<think>\n\n</think>`，模型直接回答。
- `open_thinking=1`：模板只注入 `<think>` 开头，模型先输出思考过程，再给答案。
训练时混合「空 think」「显式 reasoning」样本（按 `thinking_ratio` 采样），让模型见过「该想时想、该直答时直答」。

工具调用也已并入主线 SFT 数据（作者用 qwen3-4b 合成约 10 万条，覆盖约 10 个模拟工具：算数、查时间、查天气、汇率……），默认的 `full_sft` 就有基础工具调用能力。

## 模板长什么样：开 / 关思考
同一个问题，看两种开关下喂给模型的文本差在哪。

```python
tok = ss.tokenizer()
msgs = [{"role": "user", "content": "鸡兔同笼，头 10 个，脚 28 只，各几只？"}]
ss.compare("open_thinking=0（直接答）", tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, open_thinking=False),
           "open_thinking=1（先思考）", tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, open_thinking=True), title="模板差异")
ss.note("开关的秘密全在最后两行：模型在 SFT 时同时见过「<think>\\n\\n</think>直接答」和「<think>思考…</think>答」两类样本，推理时预填一个闭合空标签就能强迫它跳过思考。")
```

> 思考：为什么不用单独训两个模型，只靠推理时往 prompt 末尾预填 `<think>\n\n</think>` 还是 `<think>\n`，就能让同一个模型切换直答和思考？这种开关在预训练阶段能生效吗？

## 让官方 SFT 模型分别直答和思考

```python
model = ss.load("full_sft")
for q in ["鸡兔同笼，头 10 个，脚 28 只，各几只？", "为什么冬天北方比南方干燥？"]:
    ss.compare("直接回答", ss.chat(model, q, max_new_tokens=150), "先思考再回答", ss.chat(model, q, open_thinking=True, max_new_tokens=300), title=q)
ss.note("看两题对比：64M 模型能模仿出「先列条件再推导」的思考格式，但受限于参数容量，中间算术仍可能算错——思考拉长了输出，并不自动保证逻辑正确。")
```

> 思考：64M 的模型「思考」后答案一定更对吗？显式思考对小模型和大模型的收益为什么差别很大？

三个入口都支持这个开关，底层都是把 `open_thinking` 传给 `apply_chat_template`：
- CLI：`python eval_llm.py --weight full_sft --open_thinking 1`
- OpenAI 兼容接口（`scripts/serve_openai_api.py`，端口 8998）：请求里带 `extra_body={"chat_template_kwargs": {"open_thinking": True}}`；服务端也认顶层 `open_thinking` 和 `enable_thinking`。
- WebUI（`scripts/web_demo.py`）：界面上有「思考」开关，提示写着多轮对话或 Tool Call 共存时思考不稳定。

## 多轮对话与解码速度：eval_llm 的 `--historys` 和 `--show_speed`
`eval_llm.py` 默认每轮只发当前这一句（`--historys 0`），模型记不住上一轮。`--historys N` 携带最近 N 条消息（要是偶数：一问一答算 2 条）。
`--show_speed 1`（默认开）在每轮回答后打印 `[Speed]: xx tokens/s`，即生成 token 数 ÷ 用时。
下面用 `ss.chat` 的 messages 输入复现同样的逻辑：先自我介绍，再问「我叫什么」。

```python
import time
def eval_chat(model, prompts, historys=0):
    conv, rows = [], []
    for q in prompts:
        conv = conv[-historys:] if historys else []          # 和 eval_llm.py 一样：只留最近 historys 条
        conv.append({"role": "user", "content": q})
        st = time.time()
        ans = ss.chat(model, conv, max_new_tokens=80, temperature=0.3)
        speed = len(tok(ans).input_ids) / (time.time() - st)
        conv.append({"role": "assistant", "content": ans})
        rows.append([q, ans, f"{speed:.1f}"])
    return rows

qs = ["我叫小明，今年 18 岁，喜欢打篮球。", "我叫什么名字？喜欢什么运动？"]
for h in (0, 2):
    ss.table(eval_chat(model, qs, historys=h), cols=["问题", "回答", "速度 tokens/s"], title=f"--historys {h}")
ss.note("对比两张表的第二行：historys=0 时模型完全不知道你叫小明（因为大模型本身无状态，记忆全靠把历史消息重新拼进 prompt）；historys=2 后立刻答对。")
```

> 思考：历史越长，每轮要处理的 prompt 越长。为什么 `eval_llm.py` 把 `--historys` 默认设成 0？带太多历史对 64M、训练截断较短的模型有什么影响？

## 工具调用：一次完整的来回
工具定义挂在 system 消息上；模型输出 `<tool_call>{"name": ..., "arguments": ...}</tool_call>`；我们执行工具，把结果作为 `tool` 消息塞回去；模型再看结果作答。
一条真实的**工具调用训练样本**在 SFT 里的流转与 loss 掩码规则如下：
1. `system`（含工具 JSON Schema）+ `user`：**不算 loss**（给定条件）；
2. `assistant` 输出 `<tool_call>{"name": "calculate_math", "arguments": {"expression": "256 * 37"}}</tool_call>`：**算 loss**（教模型选哪个工具、填什么参数）；
3. `tool` 返回 `<tool_response>{"result": "9472"}</tool_response>`：**不算 loss**（这是外部环境返回的，绝不能让模型去学着「自己编结果」）；
4. `assistant` 综合工具结果给出最终回答：**算 loss**（教模型读懂返回、甚至在工具报错时重试或改参数）。

| 轮次片段 | 角色 | 是否计入 Loss | 训练目标 / 避坑原因 |
|---|---|---|---|
| 工具 Schema + 用户提问 | `system` + `user` | ❌ 不算 | 给定条件，避免模型背诵提示词 |
| `<tool_call>{...}</tool_call>` | `assistant` | ✅ 算 | 学习「何时调、选哪个工具、填什么参数」 |
| `<tool_response>{...}</tool_response>` | `tool` | ❌ 不算 | 外部环境返回；若算 loss 模型会学会自己捏造结果 |
| 综合结果后的最终回复 | `assistant` | ✅ 算 | 学习解析返回结果，或在工具报错时重试/纠偏 |

这就是 Agent 的最小闭环——下面用 minimind 仓库 `scripts/eval_toolcall.py` 里的模拟工具跑一遍。

```python
import json, re, sys
sys.path.insert(0, "scripts")
from eval_toolcall import TOOLS, execute_tool, get_tools

def run_tools(model, prompt, names, max_turns=4):
    tools, msgs, trace = get_tools(names), [{"role": "user", "content": prompt}], [{"role": "user", "text": prompt}]
    for _ in range(max_turns):
        out = ss.chat(model, msgs, tools=tools, max_new_tokens=200, temperature=0.3)
        calls = []
        for c in re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", out, re.S):
            try:
                calls.append(json.loads(c))
            except json.JSONDecodeError:
                pass                      # 小模型偶尔写出坏 JSON：当作这次调用失败（训练时会在格式分上扣分）
        if not calls:
            final = re.sub(r"<think>.*?</think>", "", out, flags=re.S).replace("<|im_end|>", "").strip()
            trace.append({"role": "assistant", "text": final})
            return trace
        msgs.append({"role": "assistant", "content": out.split("<tool_call>")[0], "tool_calls": calls})
        for c in calls:
            trace.append({"role": "thought", "name": c["name"], "text": json.dumps(c.get("arguments", {}), ensure_ascii=False)})
            res = execute_tool(c)
            trace.append({"role": "tool", "name": c["name"], "text": json.dumps(res, ensure_ascii=False)})
            msgs.append({"role": "tool", "content": json.dumps(res, ensure_ascii=False)})
    return trace

ss.trace(run_tools(model, "帮我算一下 256 乘以 37 等于多少", ["calculate_math", "get_current_time"]), title="单次工具调用")
ss.trace(run_tools(model, "帮我生成一个1到1000的随机数，然后计算它的平方", ["random_number", "calculate_math", "text_length"]), title="两步工具调用")
ss.note("盯住两步轨迹：模型先调 random_number，拿到外部返回的真实数字后，再把该数字填进 calculate_math 的参数里——整个多轮闭环完全靠文本标签驱动。")
```

> 思考：模型怎么知道该调哪个工具、参数怎么填？它「看到」的是什么？（回去看上面模板里 `# Tools` 那段。）

`scripts/eval_toolcall.py` 自己也能跑这个闭环：`cd scripts && python eval_toolcall.py --weight full_sft` 用本地权重（`--backend local`，默认）。
加 `--backend api` 则改走 OpenAI 兼容接口（默认 `--api_base_url http://localhost:11434/v1`，即本机 ollama；`--api_model jingyaogong/minimind-3:latest`）：工具调用先从响应的 `tool_calls` 字段里取（取不到再从文本里解析 `<tool_call>`），工具结果带 `tool_call_id` 塞回去。模型、工具、判分逻辑都一样，只换推理后端。这门课不起 API 服务，这里只做说明。

## 跑一遍作者的 8 个测试用例
统计每个任务是否调了正确的工具。作者坦言：工具只有约 10 个模拟工具，「还谈不上明确的泛化能力」。同时开思考和工具调用时，模型也不太会稳定输出思考——训练数据里缺少两者同时出现的样本。

```python
from eval_toolcall import TEST_CASES
rows = []
for case in TEST_CASES:
    tr = run_tools(model, case["prompt"], case["tools"])
    used = [s["name"] for s in tr if s["role"] == "thought"]
    rows.append([case["prompt"], "、".join(case["tools"]), "、".join(used) or "（没调工具）", tr[-1]["text"][:60] if tr[-1]["role"] == "assistant" else "（超过轮数）"])
ss.table(rows, cols=["任务", "可用工具", "实际调用", "最终回答"], title="full_sft 的工具调用表现")
ss.note("看「实际调用」列：常见单步工具（算数、天气、时间）命中率不错，但遇到复杂多步或不需要调工具的边界题时，纯 SFT 模型容易漏调或误调——第 13 课用 Agentic RL 专门补这一块。")
```

**动手改一改**：
- 改动：在上面 `run_tools` 调用里，把 `"帮我算一下 256 乘以 37 等于多少"` 的工具列表里故意删掉 `"calculate_math"`（只给 `["get_current_time"]`），再跑一次。
- 预期：模型要么强行心算给出错数，要么错误调用无关工具。
- 说明：SFT 阶段如果缺少「无合适工具时应拒绝/直答」的负样本，模型很容易产生工具幻觉。

> 思考：工业界训练通用 Tool Calling 时，除了正确调用的正样本，为什么还要专门构造「不需要调工具」「工具返回报错后重试」「工具名不存在」三类样本？

## 对照与防坑
- **小实验 vs 工业界实战**：MiniMind 只用 ~10 个模拟工具合成 SFT，适合学会格式闭环；工业界会覆盖上千种 API Schema、多轮纠错轨迹，并在 SFT 后接上带真实执行环境反馈的 Agentic RL（第 13 课）。
- **防坑**：`tool_response` 绝不能算进训练 loss，且推理时解析 `<tool_call>` 必须做好 JSON 容错——小模型漏个右括号或多余引号是常态。

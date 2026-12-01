# 0 全景：评估分哪几层，用什么框架
<!-- minutes: 15 -->
<!-- know: 评估分层, 能力 benchmark, inspect_ai, lm-evaluation-harness, RAG 评估, Agent 评估, 红队, 线上评估与 A/B -->
<!-- gpu: no -->

「这个模型 / 这个 Agent 好不好」不是一个问题，而是好几层问题。每一层的数据从哪来、谁来判分、分数能信几位小数都不一样。这门课把评估当成一门工程来做：用工业界真在用的框架，在本机小数据上把每一层真跑一遍，所有分数都带上置信区间和花费。

这一课先看全景，再核对选型，最后检查环境并发出第一次计费调用。

## 评估的五层
| 层 | 回答的问题 | 数据 | 判分 | 典型工具 | 本课 |
|---|---|---|---|---|---|
| 能力 benchmark | 基座 / 通用模型的知识、推理到什么水平 | 公开题库（MMLU、ARC、GSM8K…） | 选项对数概率或精确匹配 | lm-evaluation-harness、OpenCompass、lighteval | 1、2 |
| 任务与产品评估 | 在**我的**任务上答得对不对、好不好 | 自建评估集（线上日志采样 + 合成 + 人审） | 规则、执行、LLM 判官、人工 | inspect_ai、deepeval、ragas、promptfoo | 3–6、8 |
| Agent 评估 | 多步决策能不能把事办成、过程是否合规、稳不稳 | 有状态环境 + 任务 | 终态比对、轨迹检查、多次运行 | inspect_ai（agent / sandbox）、τ²-bench、SWE-bench、Terminal-Bench | 7 |
| 安全与红队 | 会不会被越狱、被注入、泄密、乱拒答 | 攻击集 + 良性对照集 | 攻击成功率、过度拒答率 | inspect_evals、promptfoo red team、garak | 9 |
| 线上评估与监控 | 上线后真实流量里是不是还好、改动有没有回归 | 线上流量、A/B 分桶 | 门禁、配对检验、在线判官、用户信号 | CI eval gate、追踪平台 | 10、11 |

越往下，数据越贴近真实、越贵、越不可复现。常见误区：

- **只看排行榜选模型**：公开 benchmark 早被训练数据污染、被刷榜，且和你的任务分布不同（第 8 课）。
- **一个数字不带误差**：100 道题上 72% 和 75%，大概率分不出高下（第 2 课）。
- **判官当真理**：LLM 判官有位置、长度、自我偏好，不先和人工标注对齐就不能用（第 4 课）。
- **Agent 只跑一次**：同一任务跑 4 次全成功的概率，可能只有单次成功率的一半（第 7 课）。

> 思考：你最近一次说「这个 prompt / 模型更好」时，依据属于哪一层？数据有多少条？换一批数据，结论还会成立吗？

## 框架选型：为什么主线是 inspect_ai
下表的 star 数和最近提交是 2026-11-29 用 `gh api repos/<owner>/<name>` 查的；版本是 PyPI 上的最新版。

| 项目 | Star | 最近提交 | 定位 | 本课怎么用 |
|---|---|---|---|---|
| **UKGovernmentBEIS/inspect_ai** | 3.4k | 2026-11-28 | 英国 AI 安全研究所出品的通用评估框架：Task / Solver / Scorer、模型判分、Agent 与工具、Docker / 本地沙箱、结构化日志和查看器 | **主线**（第 3–11 课） |
| EleutherAI/lm-evaluation-harness | 14.6k | 2026-11-04 | 基座模型 benchmark 的事实标准，Open LLM Leaderboard 的后端；loglikelihood / generate_until 两类请求 | **对照**：第 1 课基座 benchmark |
| explodinggradients → vibrantlabsai/ragas | 16.5k | 2026-11-14 | RAG 指标的「出处」：faithfulness、context precision / recall、answer relevancy | **对照**：第 6 课 |
| confident-ai/deepeval | 19.7k | 2026-11-27 | pytest 风格的 LLM 应用测试，G-Eval 等几十个指标，偏产品团队 | 不装；第 4、10 课对照它的设计 |
| promptfoo/promptfoo | 27.8k | 2026-11-29 | Node / YAML 配置的 prompt 对比与红队工具，CI 集成好 | 不装（不是 Python）；第 9、10 课对照 |
| openai/evals | 19.8k | 2026-04-14 | 早期的评估注册表，现已很少更新 | 不选：活跃度低 |
| openai/simple-evals | 4.7k | 2026-04-22 | OpenAI 发布模型时用的 MMLU / GPQA / HumanEval 参考实现 | 只读：prompt 和判分写法参考 |
| huggingface/lighteval | 2.6k | 2026-11-18 | HF 的评估库，0.13 版本直接依赖 inspect-ai 做后端 | 不装：佐证 inspect 正在成为底座 |
| open-compass/opencompass | 7.7k | 2026-11-24 | 国内最常用的大规模评测平台，配置体系庞大 | 不装：适合跑全量榜单，不适合拆机制 |
| sierra-research/tau2-bench | 2.5k | 2026-11-21 | 客服类 Agent benchmark：有状态数据库 + 用户模拟 + 规则判分 + pass^k | 第 7、11 课照它的设计自建环境 |
| SWE-bench / Terminal-Bench / HELM | 6.3k / 2.6k / 3.0k | 2026 | 代码 Agent、终端 Agent、全面评测 | 第 5、7 课对照 |

选 inspect_ai 做主线的理由：

1. **一套抽象覆盖 LLM 和 Agent**：同一个 `Task(dataset, solver, scorer)` 既能评一问一答，也能评带工具、带沙箱的多步 Agent；lm-eval 只管 benchmark，ragas / deepeval 只管应用指标。
2. **工业界真在用**：英国 AISI 自己的前沿模型测试都在上面跑；据 AISI 和第三方报道，Apollo Research 试用三个月后弃用自研框架、METR 也迁了过来；HF 的 lighteval 新版直接以它为后端。
3. **可审计**：每次评估写一份结构化日志（每个样本的完整消息、工具调用、判分理由、token 用量），能事后复查、能比较——这是做回归门禁的前提。
4. **原生支持 DeepSeek**：`deepseek/deepseek-v4-flash` 直接可用，`reasoning_effort="none"` 关思考。

star 数不是主要依据：promptfoo 最多，但它是 Node 工具，在 Python 内核里拆不开机制；openai/evals star 高但基本停更。

```python
import eval_lab as E
import importlib.metadata as md, torch, inspect_ai, lm_eval, ragas
ss.env_info()
ss.table([[p, md.version(p)] for p in ["inspect-ai", "lm-eval", "ragas", "transformers", "openai", "datasets", "scikit-learn"]],
         cols=["包", "版本"], title="本课独立环境里的评估框架")
ss.kv({"inspect_ai 源码": inspect_ai.__file__.split("site-packages/")[-1], "当前目录（inspect_ai 仓库 0.3.292）": "src/inspect_ai/ 就是上面装的同一份代码",
       "评估日志目录": str(E.LOGS).replace(str(ss.WORK), "<work>"), "设备": ss.device()}, "环境")
ss.note("先盯「包版本」和「评估日志目录」：框架版本固定才能保证跨周、跨机器复现；常见误读是只记模型名不记框架版本，结果 scorer 正则升级后历史分数再也对不上。")
```

> 思考：lighteval 选择以 inspect 为后端，而不是自己再写一套样本循环和日志。框架「收敛」到少数几个底座，对评估结果的可比性有什么好处？有什么风险？

## 第一次真实调用：每一分钱都记账
这门课的大模型统一用 **deepseek-v4-flash**（关掉思考模式，便宜、可复现）。`eval_lab.chat` 做三件事：

- 按返回的 `usage`（`prompt_cache_hit_tokens` / `prompt_cache_miss_tokens` / `completion_tokens`）算钱，记进课程账本，单格超 2 元、整门超 60 元就抛 `OverBudget`；
- **磁盘缓存**：同样的请求（包括第几次采样）第二次直接读缓存、不花钱——评估要可复现，重跑一遍不该重复付费；
- 在 inspect 里跑评估时，用 inspect 的 **hooks**（`on_model_usage`）做同样的记账，预算用完时在 `on_before_model_generate` 里抛 `LimitExceededError` 停下。

```python
r = E.chat("用一句话说明：为什么评估大模型时，一个准确率数字必须带上样本量？", max_tokens=120)
ss.kv({"回答": r["text"], "token（命中缓存 / 未命中 / 输出）": f"{r['usage']['hit']} / {r['usage']['miss']} / {r['usage']['out']}",
       "这次花费": f"{r['cost']:.5f} 元" + ("（读的本地缓存）" if r["cached"] else ""), "耗时": f"{r['seconds']} 秒"}, "deepseek-v4-flash")
E.src(E._register_inspect_hook, title="eval_lab.py：把 inspect 的每次模型调用记进账本的钩子")
E.spent_view()
ss.note("盯「这次花费」是否标注「读的本地缓存」：首次运行真实计费，重跑同一请求 0 元命中缓存；常见误读是以为缓存适用于多次采样实验，实际采样实验必须通过 sample 参数区分轮次。")
```

**动手改一改**（零额外花费或极低成本验证缓存机制）：
- **改动**：直接把上面这一格再点一次运行（或者把 `E.chat(...)` 加上 `sample=1`）。
- **预期**：原样重跑时「这次花费」变为 `0.00000 元（读的本地缓存）`、耗时降到 0 秒；加上 `sample=1` 后会触发一次新的真实请求并重新计费。
- **说明**：评估框架里的缓存键必须包含采样轮次、温度和模型版本，否则做多次采样稳定性测试（如 pass@k / pass^k）时会把同一次结果重复算 k 遍，制造「100% 稳定」的假象。

> 思考：磁盘缓存让重跑免费，但也带来一个评估陷阱：如果你在研究「采样温度 0.7 下同一题答对的比例」，缓存会让你看到什么假象？`chat()` 里的 `sample` 参数是为了解决什么问题？

## 这门课怎么跑
- **数据全是真实小子集**：GSM8K、ARC、MMLU、HumanEval 从 ModelScope / HF 拉几十到几百条；RAG 知识库、客服 Agent 环境是课程自带的小数据。
- **本地模型**：Qwen2.5-0.5B / 1.5B-Instruct（ModelScope 下载，float32 跑在 Apple GPU 上），用于 benchmark 和污染检测这类要拿 logits 的实验。
- **花费**：整门课真实调用 DeepSeek 大约几元；每个调用模型的格子末尾都显示本次花费和累计。
- **和其他课的衔接**：《minimind》第 16 课讲了选择题怎么算分、随机基线；《Agent Harness》第 12 课讲了噪声线和配对比较、第 16 课讲了闸门分级。这门课把它们系统化：统计方法给出公式和区间，判官、RAG、Agent、安全各自的判分器都真跑一遍，最后搭一条完整流水线。

```python
ss.table([
    ["1", "基座 benchmark：lm-eval-harness", "loglikelihood vs 生成、few-shot、prompt 格式敏感度", "Qwen 本地"],
    ["2", "指标与统计", "置信区间、bootstrap、配对检验、聚类标准误、MDE、pass@k", "纯计算"],
    ["3", "inspect_ai 基础", "Task / Dataset / Solver / Scorer、epochs、读日志", "DeepSeek"],
    ["4", "LLM-as-judge", "位置 / 冗长 / 自我偏好实测、kappa、校准", "DeepSeek + Claude"],
    ["5", "代码评估", "执行判分、沙箱、pass@k", "DeepSeek"],
    ["6", "RAG 评估", "ragas 四指标、检索与生成分开诊断", "DeepSeek + 本地向量"],
    ["7", "Agent 评估", "有状态环境、终态 vs 轨迹、pass^k", "DeepSeek"],
    ["8", "评估数据", "日志采样、分层、合成 + 审核、污染检测、饱和", "Qwen + DeepSeek"],
    ["9", "安全与红队", "越狱、提示注入、过度拒答", "DeepSeek"],
    ["10", "线上评估与回归门禁", "评估集版本化、CI 门禁、成本延迟一起评、A/B", "DeepSeek"],
    ["11", "综合项目", "给客服 Agent 搭完整评估流水线并出报告", "DeepSeek"],
], cols=["课", "主题", "要点", "用到的模型"], title="课程路线")
ss.note("这 12 课从公开基座榜单一路走到线上回归门禁：越往后数据越贴近业务、判分越需要自建与校准；常见误区是停在第 1 课拿公开榜单当产品上线依据。")
```

> 思考：如果你只能在上线前做一层评估，你会选哪一层？上线后再补哪一层？

### 对照与防坑：小实验 vs 工业界落地
| 维度 | 课程小实验 | 工业界大规模评测落地 | 常见坑 |
|---|---|---|---|
| 预算与规模 | 几十到几百条样本，单门课几元 | 离线集数千到上万条，CI 每天触发数十次 | 不设单次/日预算上限，循环写错一夜烧光额度 |
| 环境复现 | 固定 `inspect-ai==0.3.292` 与本地缓存 | 锁框架版本、模型快照 ID、数据哈希与 Docker 镜像 | 依赖云端 `latest` 模型别名，服务端静默更新导致分数漂移 |
| 评估分层 | 五层拆开逐一验证 | 上线前跑核心门禁，上线后配抽样在线判官 + 护栏 | 只做公开 benchmark 选型，忽略真实业务长尾与安全红队 |

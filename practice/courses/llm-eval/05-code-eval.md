# 5 代码评估：跑测试才算数，沙箱决定敢不敢跑
<!-- minutes: 20 -->
<!-- know: 执行判分, 沙箱, pass@k 无偏估计, pass^k 稳定性 -->
<!-- gpu: no -->

代码是少数能被「客观」判分的生成任务：把模型写的函数和隐藏测试拼在一起执行，退出码为 0 就算通过。HumanEval、MBPP、LiveCodeBench、SWE-bench 都是这个思路。难点不在判分，而在**执行**：模型生成的是任意代码，可能死循环、读你的密钥、删你的文件。这一课用 inspect 的 `sandbox()` 在本机跑 HumanEval 子集，算 pass@k，然后用几段「危险代码」看本地沙箱和 Docker 沙箱各拦住了什么。

## 执行判分：代码 + 测试 = 一个程序
HumanEval 每题给函数签名和文档字符串（`prompt`），隐藏测试是一个 `check(candidate)` 函数。判分程序 = 模型代码 + 测试 + `check(入口函数)`。在 inspect 里，scorer 通过 `sandbox().exec([...], timeout=...)` 执行，Task 上声明 `sandbox="local"` 或 `("docker", "compose.yaml")`，**同一个 scorer 不用改就能换执行环境**。

```python
import eval_lab as E, eval_tasks as T
items = E.humaneval(15)
ss.code(items[0]["prompt"], "python", f"{items[0]['task_id']}：模型看到的 prompt")
ss.code(items[0]["test"], "python", "隐藏测试（模型看不到）")
E.src(T.exec_scorer, title="eval_tasks.py：执行判分 scorer")
ss.note("盯 exec_scorer 里把模型代码和隐藏测试拼进同一个脚本并调用 sandbox().exec：执行判分客观，但把「未受信任代码」和「测试断言」放进同一进程本身就是安全边界问题。")
```

> 思考：判分程序把模型代码和测试放在**同一个进程**里执行。模型代码能不能「骗过」测试，比如重定义 `assert` 或者直接 `sys.exit(0)`？怎么防？

## 真跑：15 题 × 5 次采样，pass@k
温度 0.8、每题 5 个样本（`epochs=5`）。reducer 一次算出多个指标：`mean`（单样本通过率）、`pass_at_1/2/5`（Chen 2021 无偏估计）、`pass_k_5`（5 次全过）。

```python
lg = E.run_eval(T.humaneval_task(15, epochs=5), max_sandboxes=8)[0]
ss.table([[sc.reducer, f"{sc.metrics['accuracy'].value:.3f}"] for sc in lg.results.scores], cols=["reducer", "值"], title="HumanEval 15 题 × 5 次 · deepseek-v4-flash · 温度 0.8")
per = {}
for s in lg.samples:
    per.setdefault(s.id, []).append(s.scores["humaneval_exec"].metadata["kind"])
ss.table([[i, sum(k == "pass" for k in ks), " ".join("✓" if k == "pass" else "✗" for k in ks), next((k for k in ks if k != "pass"), "")] for i, ks in per.items()],
         cols=["题", "通过数 c / 5", "5 次结果", "第一种失败原因"], title="逐题结果")
mine = E.mean(E.pass_at_k(5, sum(k == "pass" for k in ks), 2) for ks in per.values())
ss.kv({"手算 pass@2（eval_lab.pass_at_k）": f"{mine:.3f}", "inspect pass_at_2 reducer": f"{next(sc for sc in lg.results.scores if sc.reducer == 'pass_at_2').metrics['accuracy'].value:.3f}",
       "这一格花费": f"{E.LAST['cost']:.4f} 元", "累计": f"{E.spent():.3f} 元"}, "核对 + 花费")
ss.note("盯「通过数 c / 5」列里有多少题落在 1–4 之间：如果绝大多数题都是 5/5 稳过，pass@1 到 pass@5 就会挤在一起，说明 HumanEval 对强模型已接近饱和；常见误读是看高分就以为模型写复杂工程代码也同样稳。")
```

**动手改一改**（基于已有 `per` 离线重算，零 API 花费，1 秒出结果）：
- **改动**：在本格末尾加一行，计算如果每题把失败的 1 次随机改成通过（模拟只修掉 1 类语法/抽取错），`pass_at_1` 和 `pass_k_5` 各自涨多少：`ss.kv({"当前 pass^5": f"{E.mean(E.pass_hat_k(5, sum(k=='pass' for k in ks), 5) for ks in per.values()):.3f}", "去掉 1–4/5 波动后": f"{E.mean(sum(k=='pass' for k in ks) >= 4 for ks in per.values()):.3f}"})`。
- **预期**：只要有几道题从 4/5 变成 5/5，`pass^5` 就会显著跃升，而 `pass@5` 几乎不动。
- **说明**：`pass@k` 对「偶尔做对一次」敏感，`pass^k` 对「偶尔失手一次」极度敏感，选指标前先想清楚产品允不允许重试。

读要点：总有 `pass@5 ≥ pass@2 ≥ pass@1 ≥ pass^5`，但看「通过数」那一列：如果每题要么 5 次全过、要么 5 次全挂，这四个数就完全相等——**pass@k 比 pass@1 高出的部分，只来自 0 < c < n 的题**。强模型在 HumanEval 上几乎每题都「稳过」，pass@1 超过 90%，这个 benchmark 已基本**饱和**（第 8 课）；工业界转向更难、持续更新、能防污染的 LiveCodeBench，以及在真实仓库里修 issue 的 SWE-bench Verified。

同一个 Task 换成本地的 Qwen2.5-0.5B-Instruct：inspect 的 `hf/` 提供者直接加载本地权重生成（放在 CPU 上：transformers 的 generate 在 Apple GPU 上会撞单个张量 4GB 的上限），判分、沙箱、reducer 一行不改。小模型更容易出现「有时对有时错」的题，pass@k 才会和 pass@1 拉开。这一格在本机 CPU 上要跑 12 分钟左右，标成可选；课程作者在本机跑过的一次结果：mean 0.325、pass@2 0.388、pass@5 0.500、pass^5 0.250——四个数明显分开了。

```python long optional
q = E.run_eval(T.humaneval_task(8, epochs=5), model="hf/qwen2.5-0.5b-instruct", model_args=T.qwen_model_args("0.5b"), max_connections=1)[0]
qper = {}
for s in q.samples:
    qper.setdefault(s.id, []).append(s.scores["humaneval_exec"].metadata["kind"] == "pass")
ss.table([[sc.reducer, f"{sc.metrics['accuracy'].value:.3f}", f"{next(x for x in lg.results.scores if x.reducer == sc.reducer).metrics['accuracy'].value:.3f}"] for sc in q.results.scores],
         cols=["reducer", "Qwen2.5-0.5B（本地，8 题）", "deepseek-v4-flash（15 题）"], title="同一个 Task，换成本地小模型")
ss.table([[i, sum(v), " ".join("✓" if x else "✗" for x in v)] for i, v in qper.items()], cols=["题", "c / 5", "5 次结果"], title="Qwen2.5-0.5B 逐题")
ss.note("对照两列 reducer：小模型在 1–4/5 的不稳定题上占比高得多，所以 pass@5 远高于 pass@1、pass^5 明显更低；常见误读是只报小模型的 pass@5，掩盖了它单次成功率很低的事实。")
```

> 思考：pass@5 只要求 5 次里有一次对，但用户只会看到一个答案。什么样的产品形态下 pass@k（k>1）才是合理的指标？（提示：有测试可以自动挑选的场景。）

## 失败分类：错在哪比错多少更有用
同一个「没通过」，可能是逻辑错（`AssertionError`）、代码没抽出来或缩进坏了（`SyntaxError`）、忘了 import（`NameError`）、超时。前者是模型能力，后几种往往是**提示词或抽取逻辑**的问题——修一行正则就能涨分。

```python
from collections import Counter
kinds = Counter(s.scores["humaneval_exec"].metadata["kind"] for s in lg.samples)
ss.bars(kinds.most_common(), title="75 个样本的执行结果分类")
fail = next((s for s in lg.samples if s.scores["humaneval_exec"].metadata["kind"] != "pass"), None)
if fail:
    ss.compare("模型代码（抽取后，末尾）", fail.scores["humaneval_exec"].answer, "执行报错（末尾）", fail.scores["humaneval_exec"].metadata["stderr"], title=f"一个失败样本：{fail.id}")
ss.note("盯柱状图里「AssertionError」和「SyntaxError / NameError」的比例：前者反映算法逻辑错，后者常常是代码抽取正则或缩进截断的工程问题；常见误读是把抽取失败全算到模型头上。")
```

> 思考：如果 `SyntaxError` 占了失败的一大半，你会先改模型、改提示词，还是改 `extract_code`？怎么验证你的修改没有「顺手」把逻辑错误也判成了通过？

## 沙箱：本地 vs Docker
`sandbox="local"` 只是在宿主机上开子进程，**不是隔离**：模型代码能读到你的环境变量（里面有 API key）、能写你的家目录、能联网。下面把四段「危险代码」当作模型输出直接执行（`replay_solver`，不调用模型）：

```python
lg_local = E.run_eval(T.probe_task("local"))[0]
ss.table([[s.id, s.scores["run_probe"].answer, s.scores["run_probe"].explanation] for s in lg_local.samples], cols=["探针", "输出", "结果"], title="本地沙箱（local）：只是子进程")
ss.note("盯「读宿主机环境变量」这一行：输出 True 意味着模型生成的代码能直接偷走你的 DEEPSEEK_API_KEY；常见误读是看到名字叫 local sandbox 就以为它做了安全隔离。")
```

读要点：「读宿主机环境变量」输出 `True`——API key 对模型代码可见；写的是**你自己的**家目录；能联网。只有死循环被 `timeout` 拦住了。本地沙箱只适合你**完全信任**的代码（比如自己写的单元测试）。

换成 Docker 沙箱：同一个 Task、同一个 scorer，只把 `sandbox` 换成一个 compose 文件——镜像 `python:3.11-slim-bookworm`、`network_mode: none`、限 1 核 512MB。（需要本机装了 Docker；没有就跳过这一格。）

```python optional
ss.code(T.DOCKER_COMPOSE, "yaml", "compose.yaml：Docker 沙箱配置")
lg_docker = E.run_eval(T.probe_task(T.docker_sandbox()))[0]
ss.table([[a.id, a.scores["run_probe"].answer, b.scores["run_probe"].answer] for a, b in zip(lg_local.samples, lg_docker.samples)],
         cols=["探针", "本地沙箱", "Docker 沙箱"], title="同一批探针，两种沙箱")
ss.note("对照「本地沙箱」和「Docker 沙箱」两列：Docker 在无网、限资源、隔离环境变量后拦住了读密钥和联网，且写入随容器销毁；常见误读是开了 Docker 就忘了加 network_mode: none 或只读挂载。")
```

Docker 里环境变量读不到（`False`），网络不通（DNS 解析失败），写家目录写的是容器里的 `/root`，样本结束容器就销毁。

| 沙箱层级 | 隔离什么 | 代表 |
|---|---|---|
| 子进程 + 超时 | 只防死循环 | inspect `local`、HumanEval 官方 `execution.py` |
| 容器（无网、限资源、非 root） | 文件系统、网络、进程 | inspect `docker`、SWE-bench 的 Docker 镜像 |
| 微虚拟机 / gVisor | 内核级隔离，防容器逃逸 | Firecracker、E2B、Modal；Kubernetes 上的 inspect_k8s_sandbox |

> 思考：SWE-bench 的每道题要装一整个仓库的依赖，镜像动辄几 GB。评估要跑 500 题时，沙箱镜像怎么管理才能既隔离又不慢？

### 对照与防坑：小实验 vs 工业界落地
| 维度 | 课程小实验（HumanEval 15 题） | 工业界代码评测落地（LiveCodeBench / SWE-bench） | 常见坑 |
|---|---|---|---|
| 题库饱和与污染 | 单文件小函数，强模型 pass@1 > 90% | 真实多文件仓库修 issue、按日期切分的新题 | 用已饱和的 HumanEval 分数选型，结果在真实代码库里修不动一个跨文件 bug |
| 测试作弊（Reward Hacking） | 同进程拼接 `check(candidate)` | 独立测试进程 + 只读测试目录 + 严禁修改测试文件 | 模型在代码里 `sys.exit(0)` 或删改测试文件骗过执行判分 |
| 沙箱与并发 | 本地子进程或单机 Docker | K8s / Firecracker 微虚拟机池 + 预构建镜像缓存 | 生产 CI 直接在 runner 宿主机 `exec` 模型代码，导致 CI 密钥泄露 |

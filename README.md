# 本地学习平台（self_startup）

轻量、纯本地的个人工作与学习平台：**规划（默认首页）/ 复盘（含 Agent 看板）/ 信息推荐 / 调研 / 深度学习 / 知识库**，每个板块都有一个可对话的 Agent，直接调用本地 **Claude Code**（`claude -p`），**Codex**（`codex exec`）作为备选。

```bash
./run.sh            # 前台运行：http://127.0.0.1:8780
./run.sh -d         # 后台常驻（日志 cache/logs/server.log）
./run.sh stop       # 停止后台服务
```

改动自动生效：`web/` 改了打开的页面会自动刷新（正在输入或对话中时改为提示条）；`app/` 改了由 supervisor 等对话结束后自动重启；后台任务各在独立的 runner 进程里跑（`app/jobrun.py`），重启不等它们、也不会打断；同时最多跑「Agent 并发度」个，机器 CPU 负载或内存紧张时继续排队（设置 `job_guard`），页面显示「机器忙，排队中」。

依赖：`uv`、`claude`（或 `codex`）。

## 数据放在哪、怎么备份

数据不在仓库里，在 `~/SelfStartupData/`，仓库里的 `data`、`cache` 是指过去的软链（`git clean` 只会删掉软链）：

| 目录 | 放什么 | 备份 |
|---|---|---|
| `vault/`（= `data/`，`SELF_STARTUP_DATA`） | `app.db`、设置、调研、需求、理财、通话录音、学习计划和深读笔记、吸收产物、生成的课程、知识库 | 每天 |
| `cache/`（`SELF_STARTUP_CACHE`） | 练习环境和源码（`practice/`）、Muse 浏览器配置、日志、向量缓存 | 不备份，可重新生成 |
| `backups/` | 每天一份：`app.db.gz`（SQLite 一致快照，备份前做完整性检查）+ `files.tar.gz` + `manifest.json` | 最近 7 天每天一份，再往前 4 周每周一份 |

- supervisor 每小时检查一次，凌晨 3 点后当天还没备份就备份（`app/backup.py`），日志在 `cache/logs/backup.log`；深读克隆的源码（`learn/*/src`、`deepdive/lab/repo`）不进备份。
- 手动：`uv run python -m app.backup run [--force]`；查看：`… list`；恢复演练：`… verify ~/SelfStartupData/backups/<日期>`（解到临时目录，核对库完整性、关键表行数、文件数）。
- 设置 `backup.mirror_dir` 为外置盘或网盘目录时，每份备份再复制一份过去（目前同盘，盘坏了救不回）。
- 恢复：停服务 → `gunzip -c app.db.gz > ~/SelfStartupData/vault/app.db`，`tar xzf files.tar.gz -C ~/SelfStartupData/vault` → 启动。
- 第一次从仓库内 `data/` 搬出来：`uv run python -m scripts.migrate_layout`（先列计划，`--apply` 执行，需先停服务）。

## 板块

| 板块 | 做什么 |
|---|---|
| 讨论 | 脑暴、理思路、做判断都在这里，说出来或打出来就行，不用选类型：平台起一个只读的 Claude Code 会话（默认 Sonnet 5.5，可续聊，可贴图），Agent 自己判断是在发散还是在做判断，做判断时从框架库挑合适的判断卡；回复边生成边显示，可开朗读（默认关）；语音通话时停顿自动发送、回复按句读出、开口就能打断。聊完闲置 5 分钟自动整理成「议题卡」（目标 / 角度 / 方案 / 空间 / 好坏标准 / 风险 + 结论 / 待定问题 / 下一步）存进讨论列表和知识库，接着聊会更新同一张；结论点「记进台账」才作为自己的判断进判断台账，勾选的下一步点了才加到今天的事项。页面下方是框架库：产品 / 设计 / 运营 / 工程 / 算法 / 增长 18 张判断卡（内容在 `app/kb_lens.json`），可翻看或点一张直接开聊 |
| Agent 看板（复盘 · Agent 效率里）| 读取本地 Claude Code / Codex 会话日志 + 平台后台任务，按 运行中 → 等你处理（等回复/等批准/卡住/中断/出错）→ 待验收 → 已验收 流转；显示计划进度与当前步骤、最近要求与回复；可拖动验收、归档、关联规划事项、复制续接命令或在终端续接，每 10 秒刷新；「时间利用」把会话真实事件铺到时间轴：Agent 覆盖与并发容量、空档、专注时间外的人工交互、Agent 等你的时间、近 7 天规律和改进建议（同时进入复盘、知识库每日记录和规划的拆解提示） |
| 复盘 | 当天事项/目标完成情况（Agent 读本地代码和文档取证）、问题、学习任务进度；记录问题与经验；时间线回看；Claude Code / Codex 会话效率复盘（人干预次数、方式、等待时间、是否必要、改进建议） |
| 规划 | 每天列几件事 → AI 拆解（先看相关会话的已有进展和交付，每个事项不超过 4 个子任务；优先级 / 并行组 / 依赖 / 人干预度 / 执行者）→ 出草稿（依据、待你拍板的问题、子任务），在对话里讨论修改，确认采用后才写入 → 确定性排程：重度干预放进专注时间窗，自动任务放非专注时间并按并发度分 Agent 泳道；可一键把自动任务交给 Claude Code/Codex 跑；「正在执行」里可逐个或全部暂停（会话保存，之后「继续」续接）、开关到点自动派发；Agent 只在不可逆的事上问你，审批按事项汇总、问过的不重复问；「我提交的任务」汇总调研、深读、学习计划，按 等你处理 / 进行中 / 可以看了 / 已看完 分组显示进展（按引擎结果和后台任务判断，不只看板块状态），点一行进入；不想再看的可以关闭，在「已关闭」里恢复 |
| 信息推荐 | 直采 HN / HF Papers / AlphaXiv / GitHub / Reddit / 博客 RSS 与官方站 / 播客 / X / Product Hunt（密钥放根目录 `.env`）；按热度、新鲜度、兴趣词、你的点赞反馈排序；只给标题、简介、链接；「名人」标签追踪 110 位 AI 名人（名单在 `app/modules/people.json`，Tier1 企业负责人 / 研究权威、Tier2 新兴公司 / 学者 / 中国 AI 公司负责人）的最近发声：X（名单账号合并成 `from:` 高级搜索，3 小时一轮）、YouTube（人名 OR 搜索，8 小时）、播客（iTunes 按人名搜单集，12 小时）、论文（arXiv 按作者，12 小时）、新闻（Google News 只留本人表态，6 小时）、B站（经 RSSHub，12 小时），常见名要求同时出现机构词，YouTube / 新闻 / 播客 / B站 的新条目再由本机 Haiku 判断是不是本人在说；按人归组，每轮新发现汇总成一条提醒；不转写，点「深读」才走深度学习条目 |
| 调研 | 给定主题 + 关注角度，并行调用 Claude Code / Codex / GrokBot（webhook）/ Muse（桌面 App，复制粘贴桥接），可综合成一篇；调研文档库；产品体验记录 |
| 知识库 | 检索 / 阅读自动同步的本地知识（见下）；「判断」是判断台账：我的观点 / 预测 / 评价 / 疑问按问题线看立场变化，到期回来复查，任意一条可点「接着想」到「讨论」里继续 |
| 理财 | 一年收益目标（QQQ / 谷歌 / 微软 / 红利低波 + 低回撤债基底仓）：各标的增持 / 持有 / 减持和理由、稳健 / 进取两档配比（稳妥档压力回撤上限可调，默认 5%）、红利低波按股息率估值择时、和大盘比、成交量、均线的强弱信号与减持组合回放、每个标的（含美团、债基）的估值分档表和对应价位、按现有资金生成挂单、美股港股 : 内地长期配比的历史对比；美团减持阶梯（目标均价、达标概率、费用、换 QQQ 对比、回测）；行情只在点「刷新行情」时更新（后台不自动刷新），刷新后信号变化和当天 16:30 之后的汇总走通用通知（页内弹出 + Mac 系统通知），记录在「通知」页。旧 wealth 仓库数据用 `scripts/migrate_wealth.py` 迁入 `data/wealth/`。目标页、减持页可以直接提问，回答带上这一页的数据和当前设置。统计估算，不构成投资建议 |
| 深度学习 | 单篇论文 / GitHub 项目深度解析（复用 codex 的 paper-library、github-code-walkthrough 格式并补充）；主题学习计划：三轮由浅入深、每轮结束都能停——① 看懂：以最新综述 / 书籍拿到领域全貌 + 2–3 个主干机制；② 会判断：一篇经典讲透一个机制 + 一线人物的判断；③ 跟前沿、做出来：近 6–12 个月的论文 + 读 GitHub 开源项目（资源里一键速读）+ 亲手用对标产品 / 工具写使用评估；主线约 15–20 小时，深挖靠「按需加一节」；老的六阶段计划可一键「精简成三轮」（另生成新计划，跳过已学、补薄弱处，老计划归档保留）；每一步可「跟着学」：展开成一章教程（目录、源文事实/解读者判断标注、原文折叠、资料时效核对）+ 章末测试（选择题当场判、简答判断题 Agent 批改，70 分过关），读一章时后台预生成下一章，测试薄弱点回流到计划调整；读某一章时可「按需加一节」：选「没懂，换个讲法」或「感兴趣，往深处讲」，写下要点或划线后点「没懂 / 展开讲」，在本章后插一节针对性讲解 + 2–3 题小测试（测试没过也能一键生成补课小节），和普通章节一样计入进度；本板块默认用 Sonnet 5.5（`module_models.learn`） |

全局设置（页面「设置」或 `data/settings.json`）：人重度干预时间窗（默认 10:00–11:40、13:30–16:50）、Agent 并发度、默认引擎、Claude/Codex 模型、复盘分析目录等。

## 阅读批注

调研报告（综合 / 各引擎原文 / 文档库）、深读笔记、知识库文档、学习计划（总览和每一步）都能划线：选中文字 → 「评论」或「问 Claude」。
被评论的文字高亮，讨论串列在旁边（窄屏在下方）；问 Claude 的回答就地挂在讨论串里，第一问带上全文和划线，追问续接同一个会话；
也可以不划线「问全文」。讨论存在 SQLite（`annotations` / `annotation_msgs`，接口 `/api/annotations`），并同步进知识库 `annotations/`，
之后各板块 Agent 检索知识库时能看到你读过、问过什么。

## 本地知识库（data/kb）

SQLite 管应用状态；每次写操作后，平台自动把内容同步成一棵适合大模型检索阅读的 markdown 树（可随时重建，勿手改）：

```
data/kb/
  README.md            结构与检索说明（给大模型）
  INDEX.md             入口：分类计数、最近更新、全部标签
  daily/YYYY-MM-DD.md  一天的事项与完成、复盘、问题与经验、Agent 效率、当天产出链接（时间线）
  notes/               问题 / 经验 / 洞察 / 想法，一条一个文件
  research/  products/ 调研文档、产品体验
  learn/papers|repos|plans/  论文/项目深读（TL;DR + 笔记 + 全文内嵌）、学习计划（阶段/步骤/理解度/反馈）
  feed/saved.md        点赞 / 收藏的信息
  annotations/         阅读批注：一份材料一个文件，划线原文 + 评论 + 问 Claude 的问答
  tags/<标签>.md       按标签的反向索引
```

- 每个文件带 YAML frontmatter：`id type title date updated tags status url summary`，先看 `summary` 判断相关性再读正文，省上下文。
- 全文检索：SQLite FTS5（trigram，中文可用），`GET /api/kb/search?q=`；也可直接 `rg data/kb`。
- 所有板块 Agent 都能只读访问 `data/kb`，并被告知先查知识库；全局 skill `ss-kb` 让普通 Claude Code / Codex 会话也能用。

## 便捷输入

- 每个页面顶部一个大输入框：Enter 发送、Shift+Enter 换行，按 `/` 随时聚焦；可切换模式（如「记一条 / 问 Agent」「加事项 / 问 Agent」）。
- 输入框下的快捷 chip 一键发常用指令；右侧对话面板随时可开（侧栏「新对话」或最近对话）。

- 每个输入框都有麦克风：说话时文字实时出现在输入框，Esc 取消。其他板块说完填进输入框，改完自己发；讨论板块点一下进入语音通话，再点一下结束：停顿约 0.8 秒自动发送，回复按句读出，读的时候开口就打断朗读和生成。

### 语音转写

录音由 ffmpeg 转成 16k wav，再用本机 whisper.cpp 转文字，音频不出本机，转完即删。需要 `whisper-cli`、`ffmpeg` 和模型文件（`brew install whisper-cpp ffmpeg`）；模型路径和术语提示在设置 `voice.model` / `voice.prompt` 里改，默认读 `~/project/robomaster/whisper.cpp/models/ggml-large-v3-q5_0.bin`。

说话途中用常驻的 `whisper-server` 边录边转（点麦克风时自动启动，闲置 10 分钟退出，平台退出它也退出；只监听 127.0.0.1）。朗读用本机 Kokoro（sherpa-onnx，文字不出本机），语音通话开始时加载，约占 400MB 内存，闲置 10 分钟释放；模型下载 [kokoro-multi-lang-v1_1](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_1.tar.bz2) 解压到 `voice.tts_model`（默认 `~/project/test_feynman/models/kokoro-multi-lang-v1_1`），声音编号和语速在 `voice.tts_sid`（3–57 女声、58–102 男声）/ `voice.tts_speed`（默认 1.3 倍）里改。没有模型或合成失败时退回 macOS `say`（声音在 `voice.tts_voice`）。朗读放在页面里播，让浏览器的回声消除起作用；还能听到自己声音时，转出来的文字和刚念的句子对比，一样就当回声丢掉。讨论是只读的，下一轮的 Claude Code 进程会提前起好（只留一个，5 分钟没用上就停），首句回复能快 2 秒左右。

长录音在停顿处切成不超过 28 秒的段，逐段独立转写，避免 whisper 陷入重复后编造后文；静音、持续噪音和转出来的字幕腔套话会被丢掉。真实链路计时：`python scripts/voice_bench.py <样例目录> [--chat]`，`--chat` 会写对话记录，只在预览实例上跑。

### 通话记录、成本和工具权限

每通电话都留在 `data/voice_calls/<id>/`：`call.m4a`（混音，回听用）、`mic.flac` 和 `bot.flac`（分轨，分析用）、`events.jsonl`（发给百炼和百炼发回的全部非音频事件、本机 Claude 用的工具和答的话，时间和录音对齐），约 1–3MB/分钟，不自动清理。讨论页的「历史通话」可以看内容、点时间跳到那一段回听，也显示每通和总共占多大；「删除」连录音、事件和这通电话说的话一起删（Claude Code 自己的会话日志不动）；「接着聊」开一通新电话，接着同一个讨论和同一个 Claude 会话。

每轮回应的 token 用量记进 `voice_calls`，按设置里的 `voice_rt.price` 算钱（元/百万 token，不扣免费额度，以百炼账单为准）。费用只算百炼：本机 Claude 走订阅，DeepSeek 搜索另计。

通话由百炼实时模型直接接话，寒暄、常识、追问都是它自己答，听完马上开口；它答的常识没有核对过。它有两个工具，调用时由平台补一句「我查一下」或「好，我想一下」：

- `web_search`：天气、价格、新闻这类最新事实。DeepSeek 搜到后整理成一两句念的话，搜到的原文不上云。
- `think_deep`：要用你自己的资料，或者你明确要认真想。交给本机 Claude（`module_models.talk`，默认 Sonnet 5.5），想的时候可以接着聊别的，想好了念 `<spoken>` 里的几句，完整回答只显示在屏幕上，不上云。

工具都登记在 `app/voice_tools.py`，写清每样能碰到什么；讨论页可以开关。关掉的不给模型，通话会如实说做不了。这是应用层的权限，不是操作系统隔离：本机 Claude Code 的只读靠它自己的 `--tools` 限制。

## 结构

```
app/
  main.py        入口：核心接口 + 自动挂载 app/modules/*.py
  agent.py       调用 claude / codex CLI（stream-json），统一事件流，失败自动回退
  chat.py        /api/chat/<module>：每个板块的对话 Agent（SSE，可续聊）
  jobs.py        后台 Agent 任务（调研、解析、拆解等长任务）：排队、暂停 / 继续、审批，完成回调板块 on_job_done
  jobrun.py      单个任务的 runner 进程（独立会话，服务重启不影响）
  annotations.py 阅读批注：划线评论、问 Claude（就地回答、可追问），同步进知识库
  voice.py       /api/voice：本机语音转文字（常驻 whisper-server 实时转写）、朗读
  tasks.py       每日事项 CRUD（规划写、复盘读）
  db.py settings.py
  modules/       一个文件一个板块：router / SCHEMA / agent_context / agent_dirs / on_job_done
web/             无构建的 ES module 前端；web/modules/<板块>.js
skills/<板块>/SKILL.md   板块 Agent 的 skill（对话时注入 system prompt；也可装到全局）
```

**Agent 怎么工作**：对话时平台把 `skills/<板块>/SKILL.md` + 当前数据快照拼成 system prompt，Agent 通过 `curl` 调本平台 API 读写数据（接口见 `/docs`）。

**在普通 Claude Code / Codex 会话里用这些 skill**：

```bash
scripts/install_skills.sh
```

会把各板块 skill 以 `ss-<板块>` 软链到 `~/.claude/skills` 和 `~/.codex/skills`（`--uninstall` 移除）；平台需在运行中。

## 开发

```bash
uv run pytest -q
```

新增板块：复制 `app/modules/_example.py` 与 `web/modules/_example.js`，去掉下划线即可被自动发现。

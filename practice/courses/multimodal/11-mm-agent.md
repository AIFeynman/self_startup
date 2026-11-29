# 11 综合实战：一个看图报销的多模态 Agent
<!-- minutes: 25 -->
<!-- know: 多模态 Agent, 工具调用 function calling, 感知与推理分工, 结构化抽取, 自洽校验, 成本观测 -->

把整门课串起来：一个处理报销材料的 Agent。用户丢来一堆图片（小票、图表、无关照片），要它**存档每张小票、算报销总额、读懂一张经营图表**。
分工是工业界最常见的那种：
- **DeepSeek（文本大模型）当大脑**：规划步骤、决定调哪个工具、汇总回答；它看不到图。
- **Qwen3-VL（本机 VLM）当眼睛**：被包装成 `look` / `extract_receipt` / `read_chart` 三个工具，只负责感知。
- **代码当手和算盘**：`calc` 做算术（第 6 课看到 2B 模型心算不可靠），`save_record` 写台账，`extract_receipt` 自带「商品金额之和 = 总价」的核对。

每一步都有标准答案，跑完逐项判分；DeepSeek 的花费按真实 usage 记账。

## 准备材料：5 张图，答案已知
3 张小票、1 张季度图表、1 张无关的照片（干扰项）。

```python long
import mm_lab as L, json
L.qwen()
imgs, truth = {}, {}
for k, s in (("r1", 0), ("r2", 1), ("r3", 4)):
    imgs[k], truth[k] = L.receipt(seed=s)
imgs["c1"], truth["c1"] = L.chart({"Q1": 12.5, "Q2": 18.0, "Q3": 9.5, "Q4": 21.0}, title="2026 revenue by quarter (million USD)")
imgs["p1"] = L.eval_images()[3][1]
hints = {"r1": "image", "r2": "image", "r3": "image", "c1": "image", "p1": "image"}
ss.table([[k, f"{im.size[0]}×{im.size[1]}", json.dumps(truth.get(k, "（干扰项，无答案）"), ensure_ascii=False)[:90]] for k, im in imgs.items()],
         cols=["id", "尺寸", "标准答案（Agent 看不到）"], title="报销材料")
```

> 思考：`list_images` 只告诉 Agent「这里有 5 张图」，不说哪张是小票。它要先「看」才知道分类。这一步你会让它怎么问才省调用？

## 跑起来：看它怎么规划和调工具
系统提示只写职责和规矩，不写步骤。轨迹实时显示在下面。

```python
SYSTEM = ("你是报销助理。你看不到图片，只能通过工具感知：look 回答单个问题，extract_receipt 抽取小票，read_chart 读图表。"
          "规矩：1）先 list_images，再用 look 判断每张图是什么；2）小票必须用 extract_receipt，check 不是 ok 时要用 look 复核总价；"
          "3）所有算术都用 calc，不要心算；4）每张小票都 save_record；5）最后用中文给出：台账、报销总额、图表最高的季度和四季度合计。")
TASK = "这批图片是本月的报销材料。请把小票逐张存档，算出报销总额；另外有一张经营图表，告诉我哪个季度最高、四个季度合计多少。"
desk = L.Desk(imgs, hints)
final, msgs = L.run_agent(TASK, desk, SYSTEM)
ss.note(final)
```

## 判分：逐项对答案
不看 Agent 说得好不好听，只看事实对不对：台账里每张小票的店名、日期、总额；报销总额；图表的最高季度和合计。

```python
gt_sum = round(sum(truth[k]["total"] for k in ("r1", "r2", "r3")), 2)
rec = {r["image_id"]: r for r in desk.records}
rows = [[k, rec.get(k, {}).get("store"), truth[k]["store"], rec.get(k, {}).get("date"), truth[k]["date"], rec.get(k, {}).get("total"), truth[k]["total"],
         "✓" if k in rec and rec[k]["store"] == truth[k]["store"] and rec[k]["date"] == truth[k]["date"] and abs(float(rec[k]["total"]) - truth[k]["total"]) < 0.01 else "✗"]
        for k in ("r1", "r2", "r3")]
ss.table(rows, cols=["小票", "存的店名", "真店名", "存的日期", "真日期", "存的总额", "真总额", "对"], title=f"台账（共存了 {len(desk.records)} 条，干扰项不应入账）")
checks = {f"报销总额 {gt_sum}": str(gt_sum) in final.replace(",", "") or f"{gt_sum:.2f}" in final.replace(",", ""),
          "最高季度 Q4": "Q4" in final, f"四季度合计 {sum(truth['c1'].values())}": str(sum(truth["c1"].values())) in final,
          "干扰照片没入账": "p1" not in rec}
ss.table([[k, "✓" if v else "✗"] for k, v in checks.items()], cols=["检查项", "结果"], title="最终回答判分")
```

> 思考：如果某张小票被 VLM 读错了总价（比如 187.0 读成 181.0），哪一道防线能发现？如果小票本身就印错了（商品之和 ≠ 总价），Agent 应该怎么处理才对财务友好？

## 成本与耗时：钱花在哪、时间花在哪
DeepSeek 按 token 计费；Qwen3-VL 在本机，不花钱但花时间。把两边摊开看。

```python
us = L._CACHE.get("ds_usage", [])[-len([m_ for m_ in msgs if m_["role"] == "assistant"]):]
ss.kv({"DeepSeek 调用次数": len(us), "输入 token（缓存命中 / 未命中）": f"{sum(u.prompt_cache_hit_tokens or 0 for u in us)} / {sum(u.prompt_cache_miss_tokens or 0 for u in us)}",
       "输出 token": sum(u.completion_tokens for u in us), "本次 DeepSeek 花费": f"{sum(L.ds_cost(u) for u in us):.4f} 元",
       "工具调用次数": len(desk.calls), "本机 VLM 总耗时": f"{sum(c[2] for c in desk.calls if c[0] in ('look', 'extract_receipt', 'read_chart')):.1f} 秒"}, "这一单的账")
ss.table(desk.calls, cols=["工具", "参数", "耗时（秒）"], title="每次工具调用")
ss.spent()
```

> 思考：多轮对话里，每一轮都把完整历史重新发给 DeepSeek，输入 token 会越滚越大。上表里缓存命中的比例说明了什么？如果材料有 200 张小票，你会怎么改架构？（提示：批量抽取不进对话历史、只把结构化结果交给大脑。）

## 换一种分工对照：让 VLM 自己端到端做完
不用 Agent，直接把 4 张相关图片一次塞给 Qwen3-VL，让它自己算报销总额。和上面对比准确率。

```python
r = L.ask([imgs["r1"], imgs["r2"], imgs["r3"]], "These are three receipts. What is the sum of their TOTAL amounts? Answer with the number only.", max_new_tokens=16)
r2 = L.ask(imgs["c1"], "Which quarter is highest, and what is the sum of all four quarters? Answer like: Q?, number", max_new_tokens=16)
ss.table([["报销总额", r["text"], gt_sum, "✓" if str(gt_sum) in r["text"] or f"{gt_sum:.2f}" in r["text"] else "✗", r["vis_tokens"]],
          ["图表最高 + 合计", r2["text"], f"Q4, {sum(truth['c1'].values())}", "✓" if "Q4" in r2["text"] and str(sum(truth["c1"].values())).rstrip("0").rstrip(".") in r2["text"] else "✗", r2["vis_tokens"]]],
         cols=["问题", "VLM 端到端回答", "标准答案", "对", "视觉 token"], title="对照：一个 2B VLM 端到端")
```

> 思考：端到端更快、更便宜，Agent 更准、更可审计。你的产品里，哪些环节必须「可审计」？这门课学过的哪些技术（max_pixels、两阶段裁剪、POPE 式自测、LLM 裁判）可以直接放进这个 Agent 的工程里？

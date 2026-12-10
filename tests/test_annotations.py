"""阅读批注：划线评论、问 Claude（第一问带全文，追问续接会话）、解决 / 删除、同步进知识库。"""
import time

import subprocess

from app import agent, annotations, db, kb, techfig


def _wait_answer(client, aid, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        a = client.get("/api/annotations", params={"doc": "research:9:synth"}).json()
        t = next(x for x in a if x["id"] == aid)
        if all(m["status"] != "pending" for m in t["msgs"]):
            return t
        time.sleep(0.05)
    raise AssertionError("回答超时")


def test_comment_ask_followup_and_kb(client, monkeypatch):
    calls = []

    def fake_stream(prompt, **kw):
        calls.append((prompt, kw))
        yield {"type": "session", "id": "s-1"}
        yield {"type": "tool", "text": "WebSearch: tau-bench"}
        yield {"type": "text", "text": "τ-bench 测的是多轮工具调用。"}
        yield {"type": "done", "text": "τ-bench 测的是多轮工具调用。", "engine": "claude"}

    monkeypatch.setattr(agent, "run_stream", fake_stream)
    doc = {"doc": "research:9:synth", "title": "Agent 评测 · 综合结论", "link": "#research/r/9"}

    # 只评论：不调用 Claude
    c = client.post("/api/annotations", json={**doc, "quote": "SWE-bench 用真实 issue", "prefix": "其中", "suffix": "来评测",
                                              "text": "这个和我们的场景接近"}).json()
    assert [m["role"] for m in c["msgs"]] == ["user"] and not calls

    # 划线问 Claude（留空 = 解释这段）：第一问带全文和划线
    a = client.post("/api/annotations", json={**doc, "quote": "τ-bench", "ask": True, "source": "# 综合\n…τ-bench…全文"}).json()
    assert a["msgs"][0]["content"] == annotations.DEFAULT_QUESTION and a["msgs"][1]["status"] in ("pending", "done")
    t = _wait_answer(client, a["id"])
    assert t["msgs"][-1]["content"] == "τ-bench 测的是多轮工具调用。" and "WebSearch" in t["msgs"][-1]["log"]
    assert t["engine_session"] == "s-1"
    prompt, kw = calls[0]
    assert "「τ-bench」" in prompt and "…τ-bench…全文" in prompt and kw["session"] == "" and "阅读助手" in kw["system"]
    assert kw["readonly"] is True

    # 追问：续接会话，不再塞全文
    client.post(f"/api/annotations/{a['id']}/msgs", json={"text": "和 SWE-bench 比呢？", "ask": True, "source": "全文"})
    t = _wait_answer(client, a["id"])
    prompt, kw = calls[1]
    assert kw["session"] == "s-1" and "和 SWE-bench 比呢？" in prompt and "全文" not in prompt and kw["readonly"] is True
    assert [m["role"] for m in t["msgs"]] == ["user", "assistant", "user", "assistant"]

    # 解决、同步进知识库
    assert client.patch(f"/api/annotations/{c['id']}", json={"status": "resolved"}).json()["status"] == "resolved"
    kb.sync()
    files = list((kb.KB_DIR / "annotations").glob("*.md"))
    text = "\n".join(f.read_text("utf-8") for f in files)
    assert "批注：Agent 评测 · 综合结论" in text and "> SWE-bench 用真实 issue" in text and "（已解决）" in text
    assert "**Claude**" in text and "和 SWE-bench 比呢？" in text

    # 删除
    client.delete(f"/api/annotations/{c['id']}")
    assert [x["id"] for x in client.get("/api/annotations", params={"doc": doc["doc"]}).json()] == [a["id"]]
    assert annotations.active == 0


def test_validation_and_pending_guard(client, monkeypatch):
    assert client.post("/api/annotations", json={"doc": "kb:x.md", "quote": "q"}).status_code == 400
    aid = db.insert("annotations", {"doc": "kb:x.md", "created_at": db.now(), "updated_at": db.now()})
    db.insert("annotation_msgs", {"annotation_id": aid, "role": "assistant", "status": "pending", "created_at": db.now()})
    r = client.post(f"/api/annotations/{aid}/msgs", json={"text": "再问", "ask": True})
    assert r.status_code == 400 and "还在回答" in r.json()["detail"]


def test_failed_answer_is_recorded(client, monkeypatch):
    def broken(prompt, **kw):
        yield {"type": "error", "text": "claude 不可用"}
    monkeypatch.setattr(agent, "run_stream", broken)
    a = client.post("/api/annotations", json={"doc": "research:9:synth", "ask": True}).json()
    t = _wait_answer(client, a["id"])
    assert t["msgs"][-1]["status"] == "failed" and "claude 不可用" in t["msgs"][-1]["content"]


def test_intel_card_annotation_reaches_kb(client):
    doc = {"doc": "intel:event:152", "title": "产品变化 · 解读卡", "link": "#intel/e/152"}
    client.post("/api/annotations", json={**doc, "quote": "定价变了", "text": "和竞品对比一下"})
    assert [t["quote"] for t in client.get("/api/annotations", params={"doc": doc["doc"]}).json()] == ["定价变了"]
    kb.sync()
    text = "".join(f.read_text() for f in (kb.KB_DIR / "annotations").glob("*.md"))
    assert "批注：产品变化 · 解读卡" in text and "#intel/e/152" in text and "和竞品对比一下" in text


def test_doc_rating_set_list_and_clear(client):
    doc = {"doc": "intel:growth:7", "title": "Acme · 冷启动", "link": "#intel/g/7"}
    assert client.get("/api/annotations/rating", params={"doc": doc["doc"]}).json()["stars"] == 0

    client.put("/api/annotations/rating", json={**doc, "stars": 4})
    client.put("/api/annotations/rating", json={"doc": "research_doc:3", "title": "调研", "link": "#research/docs/3", "stars": 2})
    assert client.get("/api/annotations/rating", params={"doc": doc["doc"]}).json()["stars"] == 4

    got = client.get("/api/annotations/ratings", params={"min": 3}).json()
    assert [(r["doc"], r["stars"], r["title"]) for r in got] == [("intel:growth:7", 4, "Acme · 冷启动")]
    assert [r["doc"] for r in client.get("/api/annotations/ratings", params={"prefix": "research"}).json()] == ["research_doc:3"]

    client.put("/api/annotations/rating", json={**doc, "stars": 0})
    assert client.get("/api/annotations/rating", params={"doc": doc["doc"]}).json()["stars"] == 0
    assert client.put("/api/annotations/rating", json={**doc, "stars": 6}).status_code == 422


def test_doc_rating_on_deepread_item_updates_item(client):
    iid = db.insert("learn_items", {"kind": "article", "url": "https://ex.com/a", "title": "A", "status": "done"})
    client.put("/api/annotations/rating", json={"doc": f"learn:item:{iid}", "title": "A", "link": f"#learn/item/{iid}", "stars": 5})
    assert db.row("SELECT rating FROM learn_items WHERE id=?", [iid])["rating"] == 5


def test_at_most_three_asks_run_at_once_rest_queue(client, monkeypatch):
    import threading
    gate = threading.Event()
    running, peak = [0], [0]
    lock = threading.Lock()

    def slow(prompt, **kw):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        gate.wait(5)
        with lock:
            running[0] -= 1
        yield {"type": "done", "text": "好了", "engine": "claude"}
    monkeypatch.setattr(agent, "run_stream", slow)
    ids = [client.post("/api/annotations", json={"doc": "research:9:synth", "quote": f"q{i}", "ask": True}).json()["id"] for i in range(5)]
    end = time.time() + 3
    while time.time() < end and running[0] < 3:
        time.sleep(0.02)
    time.sleep(0.2)
    assert running[0] == 3
    logs = [db.row("SELECT log FROM annotation_msgs WHERE annotation_id=? AND role='assistant'", [i])["log"] or "" for i in ids]
    assert sum("排队" in x for x in logs) == 2 and any("前面还有 1 个" in x for x in logs)
    gate.set()
    for i in ids:
        assert _wait_answer(client, i)["msgs"][-1]["content"] == "好了"
    assert peak[0] == 3 and annotations.active == 0


def test_practice_discussion_knows_the_kernel_and_sliders():
    a = {"engine_session": "", "quote": "", "prefix": "", "suffix": "", "title": "DPO", "doc": "practice:minimind:10-dpo:1", "link": ""}
    p = annotations._prompt(a, "写一段能拖动参数看曲线的代码", "讲解")
    assert "ss.sweep" in p and "matplotlib" in p and "ipywidgets" in p
    assert "ss.sweep" not in annotations._prompt({**a, "doc": "research:9:synth"}, "问", "材料")


def test_techfig_discussion_reads_figure_text_and_counts(client, monkeypatch, tmp_path):
    (tmp_path / "plan.json").write_text('[{"id": "PT2", "title": "预训练工程", "subs": ["PT.4"], "file": "fig-pt2.png"}]', "utf-8")
    (tmp_path / "fig-pt2.svg").write_text(
        '<svg><text x="48.0" y="10" font-size="17" text-anchor="start">⑥ YaRN 原理：按圈数分三段</text>'
        '<text x="1" y="2" font-size="10" text-anchor="start">PI：全部 &lt;× 1/s&gt;</text></svg>', "utf-8")
    monkeypatch.setattr(techfig, "FIGDIR", tmp_path)
    calls = []

    def fake_stream(prompt, **kw):
        calls.append((prompt, kw))
        yield {"type": "done", "text": "温度那格数字对。", "engine": "claude"}

    monkeypatch.setattr(agent, "run_stream", fake_stream)
    doc = {"doc": "techfig:PT2", "title": "技术地图图解 PT2", "link": "/api/kb/techmap#fig=PT2"}
    note = client.post("/api/annotations", json={**doc, "quote": "⑥ YaRN 原理：按圈数分三段", "text": "LongRoPE 补一条曲线"}).json()
    asked = client.post("/api/annotations", json={**doc, "quote": "⑥ YaRN 原理：按圈数分三段", "text": "温度数字对吗？", "ask": True}).json()
    end = time.time() + 5
    while any(m["status"] == "pending" for m in client.get("/api/annotations", params={"doc": "techfig:PT2"}).json()[-1]["msgs"]):
        assert time.time() < end
        time.sleep(0.05)
    prompt, kw = calls[0]
    assert "## ⑥ YaRN 原理：按圈数分三段" in prompt and "PI：全部 <× 1/s>" in prompt and "draw_pt2.py" in prompt
    assert "能照着改" in prompt and str(tmp_path) in kw["add_dirs"] and kw["readonly"] is True
    assert "能照着改" not in annotations._prompt({**asked, "doc": "research:1:synth", "engine_session": ""}, "问", "材料")

    client.patch(f"/api/annotations/{note['id']}", json={"status": "resolved"})
    assert client.get("/api/annotations/counts", params={"prefix": "techfig:"}).json() == {"techfig:PT2": {"open": 1, "total": 2}}
    assert client.get("/api/annotations/counts", params={"prefix": "techfig:A"}).json() == {}


def test_techfig_region_locates_code_lines(monkeypatch, tmp_path):
    (tmp_path / "draw_zz.py").write_text("\n".join(f"line{i}" for i in range(1, 41)), "utf-8")
    (tmp_path / "fig-zz.svg").write_text(
        '<svg><rect x="0" y="0" width="1200" height="900" fill="#fff" data-l="3"/>'
        '<text x="100" y="120" font-size="12" text-anchor="start" data-l="20">温度 ×1.46</text>'
        '<line x1="90" y1="100" x2="300" y2="140" data-l="5,22"/>'
        '<text x="800" y="600" font-size="12" text-anchor="start" data-l="35">别的面板</text></svg>', "utf-8")
    monkeypatch.setattr(techfig, "FIGDIR", tmp_path)
    hit = techfig.locate("ZZ", (80, 90, 260, 60))
    assert hit["texts"] == ["温度 ×1.46"] and set(hit["lines"]) == {20, 5, 22}  # 底板 rect 和框外的图元不算
    code = techfig.snippets("ZZ", hit["lines"])
    assert "  20| line20" in code and "line35" not in code


def _techfig_repo(monkeypatch, tmp_path):
    root, figs = tmp_path / "repo", tmp_path / "repo/figs"
    figs.mkdir(parents=True)
    (figs / "draw_zz.py").write_text('TITLE = "旧标题"\nY = 10\n', "utf-8")
    (figs / "check_coverage.py").write_text('print("知识点 1/1")', "utf-8")
    for cmd in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"]):
        subprocess.run(["git", "-C", str(root), *cmd], check=True)
    monkeypatch.setattr(db, "ROOT", root)
    monkeypatch.setattr(techfig, "FIGDIR", figs)
    monkeypatch.setattr(techfig, "WORK", tmp_path / "work")
    real_git = techfig._git
    monkeypatch.setattr(techfig, "_git", lambda *a: real_git(*(("-c", "user.name=t", "-c", "user.email=t@t") if a[0] == "commit" else ()), *a))

    def fake_run(fid):
        from PIL import Image
        Image.new("RGB", (1800, 300), "white").save(figs / "fig-zz.png")
        (figs / "fig-zz.svg").write_text("<svg/>", "utf-8")
        return True, "wrote fig-zz.svg"

    monkeypatch.setattr(techfig, "_run_fig", fake_run)
    fake_run("ZZ")
    return root, figs


def _wait_edit(client, aid, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        t = next(x for x in client.get("/api/annotations", params={"doc": "techfig:ZZ"}).json() if x["id"] == aid)
        if all(m["status"] != "pending" for m in t["msgs"]):
            return t
        time.sleep(0.05)
    raise AssertionError("改图超时")


def test_techfig_edit_apply_accept_and_revert(client, monkeypatch, tmp_path):
    root, figs = _techfig_repo(monkeypatch, tmp_path)
    replies = iter(['标题改短。\n```edits\n[{"old": "TITLE = \\"旧标题\\"", "new": "TITLE = \\"新标题\\""}]\n```',
                    '改 Y。\n```edits\n[{"old": "Y = 10", "new": "Y = 20"}]\n```',
                    '```edits\n[{"old": "不存在的行", "new": "x"}]\n```'])
    prompts = []

    def fake_stream(prompt, **kw):
        prompts.append((prompt, kw))
        yield {"type": "session", "id": "s-edit"}
        yield {"type": "done", "text": next(replies), "engine": "claude"}

    monkeypatch.setattr(agent, "run_stream", fake_stream)
    doc = {"doc": "techfig:ZZ", "title": "图解 ZZ", "quote": "② 标题", "prefix": "0,0,600,100"}
    a = client.post("/api/annotations", json={**doc, "text": "标题太长", "edit": True}).json()
    # 同一张图有一处修改没定时，不能再起第二处
    assert client.post("/api/annotations", json={**doc, "text": "再改", "edit": True}).status_code == 400
    t = _wait_edit(client, a["id"])
    assert "已改好，等你采用" in t["msgs"][-1]["content"] and prompts[0][1]["readonly"] is True
    assert "```edits" in prompts[0][0] and "draw_zz.py" in prompts[0][0]
    assert (figs / "draw_zz.py").read_text("utf-8").startswith('TITLE = "新标题"')
    e = client.get("/api/techfig/edits", params={"fig": "ZZ"}).json()[-1]
    assert e["status"] == "applied" and "+1 −1" in e["summary"] and '+TITLE = "新标题"' in e["diff"]
    assert client.get(f"/api/techfig/edits/{e['id']}/before.png").headers["content-type"] == "image/png"

    assert client.post(f"/api/techfig/edits/{e['id']}/revert").json()["status"] == "reverted"
    assert (figs / "draw_zz.py").read_text("utf-8").startswith('TITLE = "旧标题"')

    # 追问再改：续接会话，带上上次被撤销；采用 = 只提交这一个文件
    client.post(f"/api/annotations/{a['id']}/msgs", json={"text": "改 Y 就行", "edit": True})
    _wait_edit(client, a["id"])
    assert "被用户撤销" in prompts[1][0]
    e2 = client.get("/api/techfig/edits", params={"fig": "ZZ"}).json()[-1]
    (root / "other.txt").write_text("别人的文件", "utf-8")
    done = client.post(f"/api/techfig/edits/{e2['id']}/accept").json()
    assert done["status"] == "accepted" and done["commit_sha"]
    show = subprocess.run(["git", "-C", str(root), "show", "--stat", "--format=%s", "HEAD"], capture_output=True, text=True).stdout
    assert "图解 ZZ" in show and "draw_zz.py" in show and "other.txt" not in show

    # 原文对不上：不动文件，记失败原因
    client.post(f"/api/annotations/{a['id']}/msgs", json={"text": "再改", "edit": True})
    t = _wait_edit(client, a["id"])
    assert "没有改成" in t["msgs"][-1]["content"] and "出现了 0 次" in t["msgs"][-1]["content"]
    assert "Y = 20" in (figs / "draw_zz.py").read_text("utf-8")
    assert client.get("/api/techfig/edits", params={"fig": "ZZ"}).json()[-1]["status"] == "failed"

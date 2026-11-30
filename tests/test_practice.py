"""实践 TAB：课程解析、执行输出合并、阿里云按需开关机（假 aliyun / ssh）、看门狗、接口。不联网、不开机。"""
import ast
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import db
from app.modules import _practice_kernel as K, _practice_runtime as RT, practice as P

RealCloud = RT.Cloud


@pytest.fixture(autouse=True)
def _clean(client):
    for t in ("practice_runtime", "practice_cells", "practice_kernels", "practice_done", "practice_lab"):
        db.execute(f"DELETE FROM {t}")
    K.EXECS.clear()


LESSON = """# 3 模型结构
<!-- minutes: 12 -->
<!-- know: GQA, RoPE -->

开头说明。

## 搭出模型
讲解一段。

```python
x = 1
```

> 思考：为什么？

## 训练
```python long cloud
train()
```
收尾。
"""


def test_parse_lesson_steps_cells_and_asks():
    L = P.parse_lesson(LESSON)
    assert L["title"] == "3 模型结构" and L["intro"] == "开头说明。" and L["meta"]["know"] == "GQA, RoPE"
    s1, s2 = L["steps"]
    assert s1["title"] == "搭出模型" and [p["type"] for p in s1["parts"]] == ["md", "code", "ask"]
    assert s1["parts"][1] == {"type": "code", "n": 0, "code": "x = 1", "long": False, "cloud": False, "optional": False}
    assert s1["parts"][2]["text"] == "为什么？"
    assert s2["parts"][0]["n"] == 1 and s2["parts"][0]["long"] and s2["parts"][0]["cloud"] and s2["parts"][1]["text"] == "收尾。"


def test_builtin_courses_parse_and_have_cells():
    got = {c["id"]: c for c in P.courses()["courses"]}
    assert got["minimind"]["runtime"] == "local" and got["agent-harness"]["runtime"] == "local"   # 默认都在本机跑
    for cid in got:
        c = P.load_course(cid)
        assert c["lessons"] and all(x["cells"] > 0 for x in c["lessons"])
        for x in c["lessons"]:
            L = P.parse_lesson(P.lesson_path(c, x["id"]).read_text(encoding="utf-8"))
            codes = [p["code"] for s in L["steps"] for p in s["parts"] if p["type"] == "code"]
            for code in codes:
                compile(code, f"{cid}/{x['id']}", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)   # 课程里的代码至少语法正确（Jupyter 允许顶层 await）


def test_apply_merges_streams_updates_displays_and_finishes():
    out = []
    assert not K.apply(out, {"msg_type": "stream", "content": {"name": "stdout", "text": "a"}})
    K.apply(out, {"msg_type": "stream", "content": {"name": "stdout", "text": "b"}})
    K.apply(out, {"msg_type": "display_data", "content": {"data": {K.VIZ_MIME: {"kind": "line", "series": []}, "text/plain": "x"},
                                                           "transient": {"display_id": "d1"}}})
    K.apply(out, {"msg_type": "update_display_data", "content": {"data": {K.VIZ_MIME: {"kind": "line", "series": [[1]]}},
                                                                  "transient": {"display_id": "d1"}}})
    K.apply(out, {"msg_type": "error", "content": {"ename": "ValueError", "evalue": "bad", "traceback": ["tb"]}})
    assert out[0] == {"type": "stream", "name": "stdout", "text": "ab"}
    assert out[1]["data"] == {K.VIZ_MIME: {"kind": "line", "series": [[1]]}}   # 原地更新，富输出不带 text/plain
    assert out[2]["ename"] == "ValueError"
    assert K.apply(out, {"msg_type": "status", "content": {"execution_state": "idle"}})


def fake_transport(replies):
    def transport():
        sent = []

        def send(m):
            sent.append(m)

        def recv(timeout):
            if not replies:
                return None
            r = replies.pop(0)
            return {**r, "parent_header": {"msg_id": sent[0]["header"]["msg_id"]}, "channel": "iopub"}
        return send, recv, lambda: None
    return transport


def wait(e):
    for _ in range(100):
        if e.status not in ("queued", "running"):
            return
        time.sleep(0.02)


def test_execute_collects_outputs_and_saves_cell():
    replies = [{"msg_type": "status", "content": {"execution_state": "busy"}},
               {"msg_type": "stream", "content": {"name": "stdout", "text": "hi\n"}},
               {"msg_type": "status", "content": {"execution_state": "idle"}}]
    e = K.execute("minimind:00-env:1", "print('hi')", fake_transport(replies))
    wait(e)
    assert e.status == "done" and e.outputs == [{"type": "stream", "name": "stdout", "text": "hi\n"}]
    row = db.row("SELECT * FROM practice_cells WHERE k='minimind:00-env:1'")
    assert row["status"] == "done" and row["lesson"] == "00-env" and json.loads(row["outputs"])[0]["text"] == "hi\n"

    def broken():
        raise ConnectionError("tunnel down")
    e2 = K.execute("minimind:00-env:2", "x", broken)
    wait(e2)
    assert e2.status == "failed" and "tunnel down" in e2.outputs[0]["evalue"]


# ---------- 阿里云：假 aliyun / ssh ----------

class FakeAli:
    def __init__(self, have_net=False):
        self.calls, self.have_net, self.tagged, self.fail = [], have_net, [], {}

    def __call__(self, cmd, timeout=600):
        self.calls.append(cmd)
        out = {}
        if cmd[0] == "aliyun":
            api = cmd[4]
            if self.fail.get(api):
                self.fail[api] -= 1
                return SimpleNamespace(returncode=1, stdout="", stderr=f"{api} boom")
            if api == "DescribeInstances" and "--Tag.1.Key" in cmd:
                return SimpleNamespace(returncode=0, stdout=json.dumps({"Instances": {"Instance": [{"InstanceId": i} for i in self.tagged]}}), stderr="")
            out = {"DescribeSpotPriceHistory": {"SpotPrices": {"SpotPriceType": [{"SpotPrice": 3.9 if "cn-hangzhou-j" in cmd else 3.3}]}},
                   "DescribeVpcs": {"Vpcs": {"Vpc": [{"VpcId": "vpc-1"}]}},
                   "DescribeVSwitches": {"VSwitches": {"VSwitch": [{"VSwitchId": "vsw-1"}] if self.have_net else []}},
                   "CreateVSwitch": {"VSwitchId": "vsw-new"},
                   "DescribeSecurityGroups": {"SecurityGroups": {"SecurityGroup": [{"SecurityGroupId": "sg-1"}] if self.have_net else []}},
                   "CreateSecurityGroup": {"SecurityGroupId": "sg-new"},
                   "DescribeKeyPairs": {"KeyPairs": {"KeyPair": [{"KeyPairName": "ss-practice"}] if self.have_net else []}},
                   "DescribeImages": {"Images": {"Image": [{"ImageId": "ubuntu_22_04_x64_100G_with_gpu_driver_and_cuda_alibase_20260909.vhd"},
                                                           {"ImageId": "ubuntu_22_04_x64_20G_alibase.vhd"}]}},
                   "RunInstances": {"InstanceIdSets": {"InstanceIdSet": ["i-abc"]}},
                   "DescribeInstances": {"Instances": {"Instance": [{"Status": "Running", "PublicIpAddress": {"IpAddress": ["1.2.3.4"]}}]}},
                   }.get(api, {})
        return SimpleNamespace(returncode=0, stdout=json.dumps(out), stderr="")

    def api(self, name):
        return [c for c in self.calls if c[0] == "aliyun" and c[4] == name]


@pytest.fixture
def cloud(monkeypatch, tmp_path):
    fake = FakeAli()
    monkeypatch.setattr(RT, "ROOT", tmp_path)
    (tmp_path / "ssh").mkdir()
    (tmp_path / "ssh" / "id_ed25519").write_text("k")
    (tmp_path / "ssh" / "id_ed25519.pub").write_text("ssh-ed25519 AAAA ss-practice")
    monkeypatch.setattr(RT, "Cloud", lambda runner=None, _C=RT.Cloud: _C(runner or fake))
    monkeypatch.setitem(RT.RUNNERS, "cloud", RT.Cloud)
    monkeypatch.setattr(RT.subprocess, "Popen", lambda *a, **k: SimpleNamespace(pid=99999999, kill=lambda: None))
    monkeypatch.setattr(K.Server, "ok", lambda self: True)
    monkeypatch.setattr(RT, "gateway_port", lambda: 18999)
    monkeypatch.setattr(RT, "threading", SimpleNamespace(Thread=lambda target, **k: SimpleNamespace(start=target), Lock=RT.threading.Lock))
    return fake


def test_cloud_quote_then_boot_creates_network_and_spot_instance_with_auto_release(client, cloud):
    q = client.post("/api/practice/runtime/start", json={"kind": "cloud"}).json()["quote"]
    assert q["zone"] == "cn-hangzhou-k" and q["price"] == round(3.3 + RT.CLOUD_DEFAULTS["disk_yuan_h"], 3)
    assert not cloud.api("RunInstances")                       # 只报价，不开机
    v = client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True}).json()
    assert v["status"] == "ready" and v["ip"] == "1.2.3.4"
    assert cloud.api("CreateVSwitch") and cloud.api("CreateSecurityGroup") and cloud.api("ImportKeyPair")
    run = cloud.api("RunInstances")[0]
    arg = lambda k: run[run.index(k) + 1]  # noqa: E731
    assert arg("--SpotStrategy") == "SpotAsPriceGo" and arg("--ZoneId") == "cn-hangzhou-k" and arg("--VSwitchId") == "vsw-new"
    assert arg("--ImageId").startswith("ubuntu_22_04_x64_100G_with_gpu_driver")
    assert arg("--AutoReleaseTime").endswith("Z")              # 平台挂了也会到点释放
    assert any(c[0] == "ssh" and "cloud_setup.sh" in c[-1] for c in cloud.calls)


def test_guard_releases_idle_or_over_budget_instance(client, cloud):
    client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True})
    assert RT.guard() == ""
    db.execute("UPDATE practice_runtime SET last_active=? WHERE kind='cloud'", [time.time() - 31 * 60])
    assert RT.guard() == "idle"
    assert cloud.api("DeleteInstance")[0][cloud.api("DeleteInstance")[0].index("--InstanceId") + 1] == "i-abc"
    assert RT.state("cloud")["status"] == "stopped"
    client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True})
    db.execute("UPDATE practice_runtime SET started_at=? WHERE kind='cloud'", [time.time() - 10 * 3600])
    assert RT.guard() == "cap" and len(cloud.api("DeleteInstance")) == 2


def test_boot_failure_releases_instance(client, cloud, monkeypatch):
    monkeypatch.setattr(K.Server, "ok", lambda self: False)
    monkeypatch.setattr(RT.time, "sleep", lambda s: None)
    v = client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True}).json()
    assert RT.state("cloud")["status"] == "failed" and cloud.api("DeleteInstance")
    assert v["kind"] == "cloud"


def test_api_lesson_run_guard_and_progress(client, monkeypatch):
    L = client.get("/api/practice/courses/agent-harness/lessons/00-profiles").json()
    assert L["steps"] and L["cells"] == {} and not L["done"]
    r = client.post("/api/practice/run", json={"course": "agent-harness", "lesson": "00-profiles", "cell": 0, "code": "1"})
    assert r.status_code == 409                                 # 运行环境没开
    assert client.get("/api/practice/for", params={"url": "https://github.com/jingyaogong/minimind/"}).json()["id"] == "minimind"
    n = P.load_course("agent-harness")["lessons"][0]["cells"]
    for i in range(n):
        db.execute("INSERT INTO practice_cells (k, course, lesson, cell, status) VALUES (?,?,?,?, 'done')",
                   [f"agent-harness:00-profiles:{i}", "agent-harness", "00-profiles", str(i)])
    P._maybe_done("agent-harness:00-profiles:0")
    assert client.get("/api/practice/courses/agent-harness").json()["done"]["00-profiles"]
    assert db.row("SELECT * FROM read_log WHERE kind='practice'")["url"] == "#practice/agent-harness/00-profiles"


def test_lesson_done_needs_only_local_cells(client, tmp_path, monkeypatch):
    d = tmp_path / "courses" / "c1"
    d.mkdir(parents=True)
    (d / "course.json").write_text('{"title": "T"}', encoding="utf-8")
    (d / "00-a.md").write_text("# A\n\n## s\n```python\nx=1\n```\n\n## 全量\n```python long cloud\ntrain()\n```\n", encoding="utf-8")
    monkeypatch.setattr(P, "MINE", tmp_path / "courses")
    assert P.load_course("c1")["lessons"][0]["cloud"] == 1 and P.load_course("c1")["lessons"][0]["optional"] == 1
    db.execute("INSERT INTO practice_cells (k, course, lesson, cell, status) VALUES ('c1:00-a:0', 'c1', '00-a', '0', 'done')")
    P._maybe_done("c1:00-a:0")
    assert db.row("SELECT 1 FROM practice_done WHERE course='c1' AND lesson='00-a'")   # 云端全量格子没跑也算学完


def test_start_while_ready_keeps_instance_and_stop_while_stopping_is_noop(client, cloud):
    client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True})
    client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True})   # 第二个报价框也点了确认
    assert len(cloud.api("RunInstances")) == 1 and RT.state("cloud")["info"]["instance"] == "i-abc"
    RT._set("cloud", status="stopping")
    assert client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True}).json()["status"] == "stopping"
    assert len(cloud.api("RunInstances")) == 1


def test_stop_during_boot_releases_new_instance(client, cloud, monkeypatch):
    real = RealCloud.network

    def network(self, zone, say):
        got = real(self, zone, say)
        RT.stop("cloud", "用户点了释放")          # 开机线程走到一半，用户点了释放
        return got
    monkeypatch.setattr(RealCloud, "network", network)
    client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True})
    assert RT.state("cloud")["status"] == "stopped" and not cloud.api("RunInstances")


def test_pull_failure_still_releases_and_orphans_are_swept(client, cloud, monkeypatch):
    client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True})
    RT._set("cloud", info={**RT.state("cloud")["info"], "courses": ["minimind@x"]})
    monkeypatch.setattr(RealCloud, "pull_weights", lambda self, info, say: (_ for _ in ()).throw(TimeoutError("scp 超时")))
    cloud.tagged = ["i-abc", "i-lost"]
    RT.stop("cloud")
    ids = [c[c.index("--InstanceId") + 1] for c in cloud.api("DeleteInstance")]
    assert "i-abc" in ids and "i-lost" in ids and RT.state("cloud")["status"] == "stopped"


def test_release_retries_while_instance_pending(client, cloud, monkeypatch):
    monkeypatch.setattr(RT.time, "sleep", lambda s: None)
    cloud.fail["DeleteInstance"] = 2
    RT.Cloud().release("i-abc", lambda s: None)
    assert len(cloud.api("DeleteInstance")) == 3


def test_restart_with_unreachable_cloud_releases_instance(client, cloud, monkeypatch):
    client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True})
    monkeypatch.setattr(K.Server, "ok", lambda self: False)
    monkeypatch.setattr(RT, "_guard_loop", lambda: None)
    RT.on_startup()
    assert cloud.api("DeleteInstance") and RT.state("cloud")["status"] == "stopped"


def test_guard_keeps_cloud_when_kernel_busy_after_restart(client, cloud, monkeypatch):
    client.post("/api/practice/runtime/start", json={"kind": "cloud", "confirm": True})
    db.execute("UPDATE practice_runtime SET last_active=? WHERE kind='cloud'", [time.time() - 31 * 60])
    monkeypatch.setattr(RT, "_kernel_busy", lambda kind: True)
    assert RT.guard() == "" and not cloud.api("DeleteInstance")


def test_bad_pip_name_and_repo_url_rejected():
    with pytest.raises(RuntimeError):
        RT.pip_pkgs({"pip": ["numpy", "x'; rm -rf / #"]})
    with pytest.raises(RuntimeError):
        RT.pip_pkgs({"pip": ["--index-url=http://evil"]})
    assert RT.pip_pkgs({"pip": ["transformers==4.57.6", "torch"]}, skip_torch=True) == ["transformers==4.57.6"]
    with pytest.raises(RuntimeError):
        RT.course_src({"id": "x", "repo": "--upload-pack=touch /tmp/p"})


def test_gateway_only_forwards_llm_and_pull(client):
    import httpx
    port = RT.gateway_port()
    r = httpx.post(f"http://127.0.0.1:{port}/api/practice/run", json={}, trust_env=False)
    assert r.status_code == 403


def test_kernel_crash_ends_execution():
    replies = [{"msg_type": "status", "content": {"execution_state": "busy"}},
               {"msg_type": "status", "content": {"execution_state": "restarting"}}]
    e = K.execute("minimind:00-env:3", "big()", fake_transport(replies))
    wait(e)
    assert e.status == "error" and e.outputs[-1]["ename"] == "内核崩溃"


def test_claude_writes_lab_cell_then_rewrites_it_and_lab_runs_dont_count_for_done(client, monkeypatch):
    asks = []
    replies = iter(["标题：batch 对比\n```python\nss.kv({'b': 8})\n```", "好的\n```python\nss.kv({'b': 4})\n```"])
    monkeypatch.setattr(P.agent, "run_once", lambda prompt, **kw: asks.append(prompt) or {"text": next(replies)})
    base = {"course": "agent-harness", "lesson": "00-profiles"}
    x = client.post("/api/practice/lab/write", json={**base, "step": 2, "ask": "把 batch 改成 8", "context": "这一步讲 profile"}).json()
    assert (x["title"], x["code"], x["step"]) == ("batch 对比", "ss.kv({'b': 8})\n", 2)
    assert "这一步讲 profile" in asks[0] and "把 batch 改成 8" in asks[0]
    db.execute("INSERT INTO practice_cells (k, course, lesson, cell, outputs, status) VALUES (?,?,?,?,?, 'done')",
               [f"agent-harness:00-profiles:{x['id']}", "agent-harness", "00-profiles", x["id"], '[{"type": "stream", "text": "b=8"}]'])
    y = client.post("/api/practice/lab/write", json={**base, "ask": "改成 4", "lab_id": x["id"]}).json()
    assert (y["id"], y["title"], y["code"]) == (x["id"], "batch 对比", "ss.kv({'b': 4})\n")
    assert "ss.kv({'b': 8})" in asks[1] and "b=8" in asks[1]                 # 改写时带上原代码和上次输出
    lab = client.get("/api/practice/courses/agent-harness/lessons/00-profiles").json()["lab"]
    assert [(r["id"], r["step"], r["code"]) for r in lab] == [(x["id"], 2, "ss.kv({'b': 4})\n")]
    P._maybe_done(f"agent-harness:00-profiles:{x['id']}")
    assert not db.row("SELECT 1 FROM practice_done")                           # 实验格跑通不算学完这一课
    client.patch(f"/api/practice/lab/{x['id']}", json={"title": "新名字", "code": "1\n"})
    assert db.row("SELECT title, code FROM practice_lab")["title"] == "新名字"
    assert client.delete(f"/api/practice/lab/{x['id']}").json()["ok"]
    assert not db.row("SELECT 1 FROM practice_lab") and not db.row("SELECT 1 FROM practice_cells")


def _fake_runs(monkeypatch, statuses):
    ran = []

    def run_lab(c, course, lesson, lab_id, code):
        st = statuses.pop(0)
        ran.append(code)
        return SimpleNamespace(id=f"e{len(ran)}", status=st,
                               outputs=[{"type": "error", "ename": "NameError", "evalue": "name 'B' is not defined",
                                         "traceback": ["\x1b[31mNameError\x1b[0m: name 'B' is not defined"]}] if st == "error" else [])
    monkeypatch.setattr(P, "_run_lab", run_lab)
    return ran


def test_edit_applies_only_the_changed_lines_then_runs(client, monkeypatch):
    big = "".join(f"line{i} = {i}\n" for i in range(200))
    db.execute("INSERT INTO practice_lab (id, course, lesson, step, title, code, at) VALUES ('xa', 'agent-harness', '00-profiles', 1, '表格', ?, '')", [big])
    asks = []
    monkeypatch.setattr(P.agent, "run_once", lambda prompt, **kw: asks.append(prompt) or {"text": "<<<<<<< 原\nline7 = 7\n=======\nline7 = 70\nextra = 1\n>>>>>>> 新\n", "session": "s1"})
    ran = _fake_runs(monkeypatch, ["done"])
    y = client.post("/api/practice/lab/write", json={"course": "agent-harness", "lesson": "00-profiles", "ask": "line7 改 70", "lab_id": "xa", "run": True}).json()
    assert y["code"] == big.replace("line7 = 7\n", "line7 = 70\nextra = 1\n") and y["title"] == "表格"
    assert (y["status"], y["exec"], y["fixes"]) == ("done", "e1", 0) and ran == [y["code"]]
    assert "<<<<<<< 原" in asks[0]                                          # 要求只给改动
    assert db.row("SELECT code FROM practice_lab WHERE id='xa'")["code"] == y["code"]


def test_new_lab_that_errors_is_fixed_by_claude_before_it_is_shown(client, monkeypatch):
    calls = []
    replies = iter([{"text": "标题：对比\n```python\nprint(B)\n```", "session": "s1"},
                    {"text": "<<<<<<< 原\nprint(B)\n=======\nB = 4\nprint(B)\n>>>>>>> 新", "session": "s1"}])
    monkeypatch.setattr(P.agent, "run_once", lambda prompt, **kw: calls.append((prompt, kw.get("session", ""))) or next(replies))
    ran = _fake_runs(monkeypatch, ["error", "done"])
    x = client.post("/api/practice/lab/write", json={"course": "agent-harness", "lesson": "00-profiles", "step": 2, "ask": "打印 B", "run": True}).json()
    assert ran == ["print(B)\n", "B = 4\nprint(B)\n"]
    assert (x["code"], x["status"], x["fixes"], x["title"]) == ("B = 4\nprint(B)\n", "done", 1, "对比")
    assert "name 'B' is not defined" in calls[1][0] and "\x1b" not in calls[1][0] and calls[1][1] == "s1"
    assert [r["code"] for r in db.rows("SELECT code FROM practice_lab")] == ["B = 4\nprint(B)\n"]


def test_fixing_gives_up_after_two_rounds_and_keeps_last_code(client, monkeypatch):
    monkeypatch.setattr(P.agent, "run_once", lambda prompt, **kw: {"text": "```python\nprint(B)\n```"})
    ran = _fake_runs(monkeypatch, ["error"] * 3)
    x = client.post("/api/practice/lab/write", json={"course": "agent-harness", "lesson": "00-profiles", "ask": "打印 B", "run": True}).json()
    assert (len(ran), x["status"], x["fixes"]) == (3, "error", 2)


def test_edit_that_misses_the_code_is_retried(client, monkeypatch):
    db.execute("INSERT INTO practice_lab (id, course, lesson, step, title, code, at) VALUES ('xa', 'agent-harness', '00-profiles', 1, 't', 'a = 1\n', '')")
    asks = []
    replies = iter(["<<<<<<< 原\na = 2\n=======\na = 3\n>>>>>>> 新", "<<<<<<< 原\na = 1\n=======\na = 3\n>>>>>>> 新"])
    monkeypatch.setattr(P.agent, "run_once", lambda prompt, **kw: asks.append(prompt) or {"text": next(replies)})
    ran = _fake_runs(monkeypatch, ["done"])
    y = client.post("/api/practice/lab/write", json={"course": "agent-harness", "lesson": "00-profiles", "ask": "改 3", "lab_id": "xa", "run": True}).json()
    assert ran == ["a = 3\n"] and y["fixes"] == 1 and "a = 2" in asks[1]


def test_code_from_discussion_replaces_that_lab_cell_and_is_verified(client, monkeypatch):
    monkeypatch.setattr(P.agent, "run_once", lambda prompt, **kw: pytest.fail("原样放进来不该再问 Claude"))
    ran = _fake_runs(monkeypatch, ["done", "done"])
    base = {"course": "agent-harness", "lesson": "00-profiles", "step": 3, "run": True}
    x = client.post("/api/practice/lab/write", json={**base, "code": "a = 1\n", "title": "Claude 给的实验"}).json()
    y = client.post("/api/practice/lab/write", json={**base, "code": "a = 2\n", "lab_id": x["id"]}).json()
    assert y["id"] == x["id"] and ran == ["a = 1\n", "a = 2\n"]
    assert [(r["title"], r["code"]) for r in db.rows("SELECT * FROM practice_lab")] == [("Claude 给的实验", "a = 2\n")]


def test_lab_write_without_code_block_is_an_error(client, monkeypatch):
    monkeypatch.setattr(P.agent, "run_once", lambda prompt, **kw: {"text": "我觉得不用做实验"})
    r = client.post("/api/practice/lab/write", json={"course": "agent-harness", "lesson": "00-profiles", "ask": "x"})
    assert r.status_code == 502 and not db.row("SELECT 1 FROM practice_lab")


def test_run_lab_cell_needs_existing_lab(client, monkeypatch):
    monkeypatch.setattr(P.RT, "server", lambda kind: object())
    monkeypatch.setattr(P.RT, "touch", lambda kind: None)
    r = client.post("/api/practice/run", json={"course": "agent-harness", "lesson": "00-profiles", "cell": "xdeadbeef", "code": "1"})
    assert r.status_code == 404


def test_course_with_own_torch_gets_its_own_env_and_kernel(monkeypatch, tmp_path):
    monkeypatch.setattr(RT, "ROOT", tmp_path)
    cmds = []

    def run(cmd, timeout=600, env=None, cwd=None):
        cmds.append(cmd)
        if cmd[1] == "venv":
            (Path(cmd[-1]) / "bin").mkdir(parents=True)
            (Path(cmd[-1]) / "bin" / "python").write_text("")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(RT, "_run", run)
    own = {"id": "verl-rl", "torch": "2.8.0", "pip": ["verl==0.9.1"], "dir": tmp_path}
    shared = {"id": "minimind", "pip": ["transformers==4.57.6"], "dir": tmp_path}
    loc = RT.Local()
    loc.install(own, lambda s: None)
    loc.install(shared, lambda s: None)
    env_py = str(tmp_path / "envs" / "verl-rl" / "bin" / "python")
    installs = [c for c in cmds if c[1:3] == ["pip", "install"]]
    assert installs[0][3:5] == ["--python", env_py] and "torch==2.8.0" in installs[0] and "verl==0.9.1" in installs[0] and "ipykernel" in installs[0]
    assert installs[1][3:5] == ["--python", loc.py()] and "transformers==4.57.6" in installs[1] and not any(x.startswith("torch") for x in installs[1])
    spec = json.loads((tmp_path / "venv" / "share" / "jupyter" / "kernels" / "ss-verl-rl" / "kernel.json").read_text())
    assert spec["argv"][0] == env_py and "ipykernel_launcher" in spec["argv"]
    assert (RT.kernel_name(own), RT.kernel_name(shared)) == ("ss-verl-rl", "python3")


def _ss(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("ss_under_test", P.RT.ASSETS / "ss.py")
    ss = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ss)
    shown = []
    monkeypatch.setattr(ss, "View", lambda kind, data, plain="": shown.append((kind, data)) or SimpleNamespace(kind=kind, data=data))
    return ss, shown


def test_sweep_precomputes_every_value_on_one_shared_scale(monkeypatch):
    ss, shown = _ss(monkeypatch)
    ss.sweep(lambda b: ({"loss": [(d, b * d) for d in (0, 1, 2)], "base": [(0, 0), (2, 1)]}, f"斜率 {b}"), [0.5, 1, 4], param="β", x="Δ", y="损失")
    kind, d = shown[-1]
    assert kind == "sweep" and d["param"] == "β" and d["values"] == [0.5, 1, 4] and d["start"] == 1
    assert d["frames"][2] == [["loss", [[0.0, 0.0], [1.0, 4.0], [2.0, 8.0]]], ["base", [[0.0, 0.0], [2.0, 1.0]]]]
    assert d["range"] == [0.0, 2.0, 0.0, 8.0] and d["notes"] == ["斜率 0.5", "斜率 1", "斜率 4"]   # 所有取值同一套坐标，拖动时看得出变化
    ss.sweep(lambda b: [(0, b), (1, b)], [1, 2], start=2, y="y")
    kind, d = shown[-1]
    assert d["frames"][0] == [["y", [[0.0, 1.0], [1.0, 1.0]]]] and d["start"] == 1 and d["notes"] == ["", ""]


def test_skip_torch_keeps_torchvision_and_torchaudio():
    c = {"pip": ["torch==2.8.0", "torchvision==0.23.0", "torchaudio==2.8.0", "Torch>=2", "transformers==4.57.6"]}
    assert RT.pip_pkgs(c, skip_torch=True) == ["torchvision==0.23.0", "torchaudio==2.8.0", "transformers==4.57.6"]


def _png(src):
    import base64, io
    from PIL import Image
    assert src.startswith("data:image/png;base64,")
    return Image.open(io.BytesIO(base64.b64decode(src.split(",", 1)[1])))


def test_image_downscales_to_png_and_scales_boxes_with_it(monkeypatch):
    from PIL import Image
    ss, shown = _ss(monkeypatch)
    ss.image(Image.new("RGB", (1024, 512), (200, 30, 30)), title="图", boxes=[(100, 50, 300, 150, "cat"), (0, 0, 10, 10)], caption="说明")
    kind, d = shown[-1]
    assert kind == "image" and d["title"] == "图"
    (it,) = d["items"]
    png = _png(it["src"])
    assert (it["w"], it["h"]) == png.size == (512, 256) and png.getpixel((5, 5))[:3] == (200, 30, 30)
    assert it["boxes"] == [[50.0, 25.0, 150.0, 75.0, "cat"], [0.0, 0.0, 5.0, 5.0, ""]] and it["caption"] == "说明"


def test_image_accepts_numpy_path_and_grid_of_several(monkeypatch, tmp_path):
    import numpy as np
    from PIL import Image
    ss, shown = _ss(monkeypatch)
    Image.new("RGB", (40, 30), (0, 0, 255)).save(tmp_path / "a.png")
    ss.image([np.ones((20, 10), dtype=np.float32), np.zeros((8, 8, 3), dtype=np.uint8), tmp_path / "a.png", str(tmp_path / "a.png")],
             boxes=[None, [(1, 1, 4, 4, "x")], [], None], caption=["白", "黑", "蓝", ""])
    kind, d = shown[-1]
    a, b, c, e = d["items"]
    assert (a["w"], a["h"]) == (10, 20) and _png(a["src"]).convert("RGB").getpixel((3, 3)) == (255, 255, 255)   # 0–1 浮点灰度当亮度，小图不放大
    assert b["boxes"] == [[1.0, 1.0, 4.0, 4.0, "x"]] and c["boxes"] == [] and _png(c["src"]).getpixel((0, 0))[:3] == (0, 0, 255)
    assert [x["caption"] for x in d["items"]] == ["白", "黑", "蓝", ""] and (e["w"], e["h"]) == (40, 30)


def test_colab_export_generates_valid_notebooks_for_all_cloud_cells(client, tmp_path, monkeypatch):
    monkeypatch.setattr(RT, "ROOT", tmp_path)
    cases = [
        ("minimind", "05-pretrain", 6, "L4"),
        ("multimodal", "07-infer-opt", 4, "L4"),
        ("verl-rl", "08-verl-train", 0, "A100"),
    ]
    for cid, lid, cell_n, gpu in cases:
        r = client.post("/api/practice/colab/export", json={"course": cid, "lesson": lid, "cell": cell_n})
        assert r.status_code == 200
        assert r.headers["x-colab-filename"] == f"{cid}-{lid}-cell{cell_n + 1}.ipynb"
        nb = json.loads(r.content)
        assert nb["nbformat"] == 4 and nb["metadata"]["colab"]["gpuType"] == gpu
        code_cells = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
        assert len(code_cells) == 3
        for src in code_cells:
            compile(src, f"{cid}/{lid}#{cell_n}", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        assert "mirrors.aliyun.com" not in code_cells[1]
        if cid == "multimodal":
            assert "import mm_lab as L" in code_cells[1]
            assert "mm_lab.py" in code_cells[0]
        if cid == "verl-rl":
            assert '"uv"' in code_cells[0]
            assert "rl_lab.py" in code_cells[0]
        assert (tmp_path / "colab" / f"{cid}-{lid}-cell{cell_n + 1}.ipynb").exists()


def test_colab_upload_and_pull_fallback(client, tmp_path, monkeypatch):
    monkeypatch.setattr(RT, "ROOT", tmp_path)
    r = client.post("/api/practice/colab/upload", params={"course": "minimind", "filename": "pretrain_768.pth"},
                    content=b"fake-weights-bytes")
    assert r.status_code == 200
    d = r.json()
    assert d["path"] == "out/cloud_pretrain_768.pth" and d["size"] == 18
    assert (tmp_path / "work" / "minimind" / "out" / "cloud_pretrain_768.pth").read_bytes() == b"fake-weights-bytes"
    # 本机未开阿里云时，ss.from_cloud("out/pretrain_768.pth") 自动命中上传回来的 cloud_pretrain_768.pth
    p = client.post("/api/practice/pull", json={"course": "minimind", "path": "out/pretrain_768.pth"})
    assert p.status_code == 200 and p.json()["path"].endswith("out/cloud_pretrain_768.pth")
    # 非法后缀被拒
    bad = client.post("/api/practice/colab/upload", params={"course": "minimind", "filename": "evil.sh"}, content=b"rm -rf /")
    assert bad.status_code == 400


def test_ss_colab_html_renderer():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ss_colab_test", RT.ASSETS / "ss.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    html_line = mod._colab_html("line", {"title": "训练曲线", "x": "step", "y": "loss", "series": [["loss", [[1, 2.5], [2, 1.8]]]], "tail": ["step 2 loss: 1.8"]})
    assert "<svg" in html_line and "<polyline" in html_line and "step 2 loss: 1.8" in html_line
    html_kv = mod._colab_html("kv", {"title": "指标", "items": [["吞吐", "12 req/s"]]})
    assert "<table" in html_kv and "12 req/s" in html_kv


def test_colab_cli_runner_boot_install_guard_and_stop(client, tmp_path, monkeypatch):
    calls = []
    fake_bin = tmp_path / "colab"
    fake_bin.write_text("#!/bin/sh\n")

    def fake_runner(cmd, timeout=600, input=None):
        calls.append((cmd, input))
        sub = cmd[cmd.index("--config") + 2]
        cfg_file = Path(cmd[cmd.index("--config") + 1])
        if sub == "new":
            cfg_file.write_text(json.dumps({"sessions": {"ss-practice": {"url": "https://colab.test", "token": "tok-123"}}}), encoding="utf-8")
        elif sub == "stop" and cfg_file.exists():
            cfg_file.unlink()
        elif sub == "exec" and input and "PTH:" in input:
            return SimpleNamespace(returncode=0, stdout="PTH:pretrain_768.pth\n", stderr="")
        elif sub == "download":
            Path(cmd[-1]).write_bytes(b"weights")
        return SimpleNamespace(returncode=0, stdout="OK\n", stderr="")

    monkeypatch.setattr(RT, "ROOT", tmp_path)
    monkeypatch.setattr(RT, "Colab", lambda runner=None, _C=RT.Colab: _C(runner or fake_runner))
    orig_init = RT.Colab

    def make_colab(runner=None):
        c = orig_init(runner or fake_runner)
        c.bin = str(fake_bin)
        return c

    monkeypatch.setattr(RT, "Colab", make_colab)
    monkeypatch.setitem(RT.RUNNERS, "colab", make_colab)
    monkeypatch.setattr(K.Server, "ok", lambda self: True)
    monkeypatch.setattr(RT, "threading", SimpleNamespace(Thread=lambda target, **k: SimpleNamespace(start=target), Lock=RT.threading.Lock))

    v = client.post("/api/practice/runtime/start", json={"kind": "colab", "gpu": "L4"}).json()
    assert v["status"] == "ready" and v["gpu"] == "L4"
    srv = RT.server("colab")
    assert srv and srv.colab and srv._h()["X-Colab-Runtime-Proxy-Token"] == "tok-123"
    assert "colab-runtime-proxy-token=tok-123" in srv.ws_url("k1")

    # 空闲超过 15 分钟自动释放
    db.execute("UPDATE practice_runtime SET last_active=? WHERE kind='colab'", [time.time() - 16 * 60])
    assert RT.guard() == "idle"
    assert RT.state("colab")["status"] == "stopped"
    assert any("stop" in c[0] for c in calls)


def test_colab_usage_parses_cli_output(client, tmp_path, monkeypatch):
    fake_bin = tmp_path / "colab"
    fake_bin.write_text("#!/bin/sh\n")
    RT._colab_usage_cache.update(at=0.0, data=None)

    def fake_runner(cmd, timeout=600, input=None):
        return SimpleNamespace(returncode=0, stdout="Current balance: 87.25 compute units\nUsage rate: 4.50/hr\nActive assignments: 1\n", stderr="")

    orig_init = RT.Colab

    def make_colab(runner=None):
        c = orig_init(runner or fake_runner)
        c.bin = str(fake_bin)
        return c

    monkeypatch.setattr(RT, "Colab", make_colab)
    monkeypatch.setattr(RT, "_colab_has_token", lambda: True)
    r = client.get("/api/practice/colab/usage?refresh=1")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] and d["balance"] == 87.25 and d["rate"] == 4.5 and d["assignments"] == 1


def test_smart_parallel_ast_and_headroom_dispatch(client, monkeypatch):
    # 1. AST 独立性检查：上游有依赖或下游依赖本格变量都不能并行
    assert P._can_parallel("import math\nx = math.sqrt(4)\nprint(x)", ["import os\nprint(os.getcwd())"])
    assert not P._can_parallel("print(prev_var)", [])                       # 读了前格变量
    assert not P._can_parallel("shared = 42", ["print(shared + 1)"])        # 后续格依赖 shared
    assert P._can_parallel("shared = 42", ["shared = 1\nprint(shared)"])    # 后续格自己重新定义了 shared

    # 2. GPU headroom 探针解析
    fake_out = SimpleNamespace(returncode=0, stdout="18000, 25\n", stderr="")
    monkeypatch.setattr(RT.Colab, "_cli", lambda self, *a, **k: fake_out)
    assert RT.gpu_headroom("colab") is True
    monkeypatch.setattr(RT.Colab, "_cli", lambda self, *a, **k: SimpleNamespace(returncode=0, stdout="4096, 85\n", stderr=""))
    assert RT.gpu_headroom("colab") is False

    # 3. 端到端并行调度：主内核正忙 + 格子自包含 + 有余量 → 自动起临时副内核并行跑，跑完自动销毁副内核
    busy_exec = K.Exec("minimind:05-pretrain:0", "sleep()", kind="local", parallel=False)
    busy_exec.status = "running"
    K.EXECS[busy_exec.id] = busy_exec

    shutdowns, interrupted = [], []
    fake_srv = SimpleNamespace(
        interrupt=lambda kid: interrupted.append(kid),
        shutdown=lambda kid: shutdowns.append(kid),
    )
    monkeypatch.setattr(RT, "server", lambda kind: fake_srv)
    monkeypatch.setattr(RT, "has_headroom", lambda kind, code="": True)
    monkeypatch.setattr(P, "_temp_kernel", lambda c, kind: (fake_srv, "tmp-k1"))
    monkeypatch.setattr(K, "ws_transport", lambda s, kid: fake_transport([
        {"msg_type": "status", "content": {"execution_state": "busy"}},
        {"msg_type": "stream", "content": {"name": "stdout", "text": "par-ok\n"}},
        {"msg_type": "status", "content": {"execution_state": "idle"}},
    ])())

    r = client.post("/api/practice/run", json={"course": "minimind", "lesson": "05-pretrain", "cell": 6, "code": "print('par-ok')", "kind": "local"})
    assert r.status_code == 200
    d = r.json()
    assert d["parallel"] is True
    wait(K.EXECS[d["id"]])
    assert K.EXECS[d["id"]].status == "done" and shutdowns == ["tmp-k1"]

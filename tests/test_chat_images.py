import base64

from app import chat, db

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jE7sAAAAASUVORK5CYII="


def test_images_persist_in_discussion_and_reach_model(client, monkeypatch):
    uploaded = client.post("/api/chat/images", json={"name": "test.png", "data": "data:image/png;base64," + PNG})
    assert uploaded.status_code == 200
    img = uploaded.json()
    assert client.get(img["url"]).content == base64.b64decode(PNG)
    calls = []
    def stream(prompt, **kw):
        calls.append(prompt)
        assert img["id"] in prompt and "Read" in prompt
        yield {"type": "done", "text": "图片里的前提值得检验。", "engine": "claude"}
    monkeypatch.setattr(chat.agent, "run_stream", stream)
    client.post("/api/chat/talk", json={"message": "看这张图", "images": [img["id"]]})
    sid = db.row("SELECT id FROM chat_sessions WHERE module='talk' ORDER BY id DESC LIMIT 1")["id"]
    saved = client.get(f"/api/chat/session/{sid}").json()
    assert saved["messages"][0]["images"] == [img]
    assert calls
    assert client.post("/api/chat/images", json={"name": "fake.png", "data": "data:image/png;base64," + base64.b64encode(b"not an image").decode()}).status_code == 400
    assert client.get("/api/chat/images/../../etc/passwd").status_code != 200
    assert client.post("/api/chat/talk", json={"message": "x", "images": ["missing"]}).status_code == 400


def test_image_only_input_and_upload_boundaries(client, monkeypatch):
    from app import chat_images
    img = client.post("/api/chat/images", json={"name": "../photo.png", "data": "data:image/png;base64," + PNG}).json()
    assert img["name"] == "photo.png"
    def stream(prompt, **kw):
        assert img["id"] in prompt
        yield {"type": "done", "text": "我看到了图片。", "engine": "claude"}
    monkeypatch.setattr(chat.agent, "run_stream", stream)
    assert client.post("/api/chat/talk", json={"message": "", "images": [img["id"]]}).status_code == 200
    assert client.post("/api/chat/talk", json={"message": " "}).status_code == 400
    assert client.post("/api/chat/talk", json={"message": "x", "images": [img["id"]] * 5}).status_code == 422
    assert client.post("/api/chat/talk", json={"message": "x", "images": [img["id"]] * 2}).status_code == 400
    monkeypatch.setattr(chat_images, "MAX_BYTES", 16)
    assert client.post("/api/chat/images", json={"name": "big.png", "data": "data:image/png;base64," + PNG}).status_code == 400
    assert client.post("/api/chat/images", json={"name": "a.svg", "data": "data:image/svg+xml;base64," + PNG}).status_code == 400


def test_generate_image_saves_cli_output_and_reports_failure(client, monkeypatch):
    from pathlib import Path
    from app import image_gen
    calls = []
    def fake_run(prompt, **kw):
        calls.append(kw)
        out = Path(prompt.split("复制到 ")[1].split("（")[0])
        if kw["engine"] == "codex":
            out.write_bytes(base64.b64decode(PNG))
        return {"text": "完成", "log": ""}
    monkeypatch.setattr(image_gen.agent, "run_once", fake_run)
    img = client.post("/api/chat/images/generate", json={"prompt": "画一个圆", "engine": "codex"}).json()
    assert img["engine"] == "codex" and client.get(img["url"]).content == base64.b64decode(PNG)
    assert calls[0]["fallback"] is False and not Path(calls[0]["cwd"]).exists()
    failed = client.post("/api/chat/images/generate", json={"prompt": "画一个圆", "engine": "antigravity"})
    assert failed.status_code == 400 and "没有生成出图片" in failed.json()["detail"]
    assert client.post("/api/chat/images/generate", json={"prompt": "画", "engine": "dalle"}).status_code == 400


def test_reading_assistant_gets_draw_tool(client, monkeypatch):
    from app import agent, image_gen_mcp
    tools = image_gen_mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
    assert [t["name"] for t in tools] == ["draw_diagram", "draw_figure"]
    seen = {}
    def fake_stream(prompt, **kw):
        seen.update(kw)
        yield {"type": "done", "text": "好", "engine": "codex"}
    monkeypatch.setattr(agent, "run_stream", fake_stream)
    client.post("/api/annotations", json={"doc": "practice:c:l:1", "quote": "", "ask": True, "text": "画张图"})
    import time
    for _ in range(50):
        if seen:
            break
        time.sleep(0.05)
    assert "image_gen" in seen["mcp"] and seen["readonly"] is True
    assert "tool_timeout_sec" not in agent._claude_cmd("q", "", "", [], readonly=True, mcp=seen["mcp"])[-1]


def test_course_asset_served_only_from_assets_dir(client):
    from app.modules import practice
    c = practice.load_course("minimax-m4")
    files = sorted((c["dir"] / "assets").glob("*.png")) if (c["dir"] / "assets").exists() else []
    if files:
        assert client.get(f"/api/practice/courses/minimax-m4/assets/{files[0].name}").status_code == 200
    assert client.get("/api/practice/courses/minimax-m4/assets/00-map-and-lab.md").status_code == 404
    assert client.get("/api/practice/courses/minimax-m4/assets/..%2Fcourse.json").status_code == 404


def test_svg_diagram_renders_and_rejects_external_refs(client):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="80"><rect width="200" height="80" fill="#fff"/>'
           '<text x="10" y="40" font-family="PingFang SC">W<tspan dy="4" font-size="10">Q</tspan></text></svg>')
    img = client.post("/api/chat/images/svg", json={"svg": svg, "title": "矩阵"}).json()
    raw = client.get(img["url"]).content
    assert img["engine"] == "svg" and raw.startswith(b"\x89PNG")
    for bad in ['<svg xmlns="http://www.w3.org/2000/svg"><image href="file:///etc/passwd"/></svg>',
                '<svg xmlns="http://www.w3.org/2000/svg"><rect fill="url(https://x.test/a)"/></svg>',
                '<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>',
                '<!DOCTYPE svg [<!ENTITY a "b">]><svg></svg>', "<p>不是 svg</p>"]:
        assert client.post("/api/chat/images/svg", json={"svg": bad}).status_code == 400, bad
    ok_ref = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs><marker id="a"/></defs><path d="M0 0L5 5" marker-end="url(#a)"/></svg>'
    assert client.post("/api/chat/images/svg", json={"svg": ok_ref}).status_code == 200

"""精读（Close Reading）模块单元测试：文本/PDF 切分、API CRUD、任务完成回调。"""
from __future__ import annotations

import json

from app.modules import _closeread as cr
from app.modules import learn


def test_parse_sections_markdown():
    raw = """# Overview
This is the first paragraph of the overview section with enough length to be kept as a clean paragraph.

This is the second paragraph of the overview section explaining key trade-offs in model design.

## Architecture
The architecture uses sparse attention with 128 query heads sharing one KV head for high arithmetic intensity.
"""
    secs = cr.parse_sections(raw, "text")
    assert len(secs) == 2
    assert secs[0]["title"] == "Overview"
    assert len(secs[0]["paragraphs"]) == 2
    assert secs[1]["title"] == "Architecture"
    assert len(secs[1]["paragraphs"]) == 1


def test_normalize_file_url():
    assert cr.normalize_source("file:///Users/libiao/Downloads/MiniMax_M4_Technical_Report.pdf") == (
        "/Users/libiao/Downloads/MiniMax_M4_Technical_Report.pdf"
    )
    assert cr.normalize_source("https://arxiv.org/abs/2501.12948") == "https://arxiv.org/pdf/2501.12948.pdf"
    assert cr.normalize_source("2606.19348") == "https://arxiv.org/pdf/2606.19348.pdf"
    assert cr.normalize_source("https://www.alphaxiv.org/abs/2606.19348") == "https://www.alphaxiv.org/abs/2606.19348.pdf"


def test_strip_html_preserves_blog_images():
    html_doc = """<html><head><title>My Tech Blog</title></head><body><article>
    <h1>Intro</h1>
    <p>This is a detailed engineering blog paragraph explaining sparse attention.</p>
    <img src="/img/arch.png" alt="Architecture" />
    </article></body></html>"""
    title, text = cr._strip_html(html_doc, base_url="https://example.com/posts/msa")
    assert title == "My Tech Blog"
    assert "![Architecture](https://example.com/img/arch.png)" in text


def test_closeread_api_and_finish_callback(client, monkeypatch):
    submitted = []

    def fake_submit(module, prompt, ref="", **kwargs):
        submitted.append((module, ref, prompt))
        return 9001

    monkeypatch.setattr(learn.jobs, "submit", fake_submit)

    # 创建一篇直接粘贴正文的精读文章
    r = client.post("/api/learn/closereads", json={
        "title": "Test Article",
        "text": "# Intro\nFirst paragraph with more than twenty five characters for testing.\n\nSecond paragraph also long enough to be preserved cleanly.",
    })
    assert r.status_code == 200
    doc = r.json()
    doc_id = doc["id"]

    # 等后台 ingest 线程跑完（极快，本地文本）
    import time
    for _ in range(30):
        d = client.get(f"/api/learn/closereads/{doc_id}").json()
        if d["status"] == "ready":
            break
        time.sleep(0.05)

    assert d["status"] == "ready"
    assert d["sections_total"] == 1
    refs = [s[1] for s in submitted]
    assert f"learn:close:{doc_id}:prereqs" in refs
    assert f"learn:close:{doc_id}:sec:0" in refs

    # 模拟前置知识任务完成回调
    prereq_payload = {
        "overview": "总览",
        "chapters": [{"chapter": "第 1 章", "sec_idx": 0, "pages": "p.1", "concepts": [{"name": "概念A", "what": "定义", "pain": "痛点", "how_used": "本文用法"}]}],
    }
    learn.on_job_done({
        "ref": f"learn:close:{doc_id}:prereqs",
        "status": "done",
        "output": f"```json\n{json.dumps(prereq_payload, ensure_ascii=False)}\n```",
    })
    all_doc = client.get(f"/api/learn/closereads/{doc_id}/all").json()
    assert all_doc["prereqs_status"] == "ready"
    assert all_doc["prereqs"]["chapters"][0]["concepts"][0]["name"] == "概念A"

    # 模拟后台 LLM 任务完成回调
    payload = {
        "paragraphs": [
            {"idx": 0, "translation": "第一段翻译", "explanation": "第一段解读", "background": "背景1", "example": "例子1"},
            {"idx": 1, "translation": "第二段翻译", "explanation": "第二段解读", "background": "", "example": "例子2"},
        ]
    }
    learn.on_job_done({
        "ref": f"learn:close:{doc_id}:sec:0",
        "status": "done",
        "output": f"```json\n{json.dumps(payload, ensure_ascii=False)}\n```",
    })

    sec = client.get(f"/api/learn/closereads/{doc_id}/sections/0").json()
    assert sec["status"] == "ready"
    assert len(sec["paragraphs"]) == 2
    assert len(sec["annotations"]) == 2
    assert sec["annotations"][0]["translation"] == "第一段翻译"
    assert sec["annotations"][1]["example"] == "例子2"

    # 列表与删除
    lst = client.get("/api/learn/closereads").json()
    assert any(x["id"] == doc_id and x["sections_ready"] == 1 for x in lst)
    assert client.delete(f"/api/learn/closereads/{doc_id}").status_code == 200


def test_closeread_figures_attach_to_sections(client):
    r = client.post("/api/learn/closereads", json={
        "title": "Fig Article",
        "text": "# 2.1. Sparse Attention\nFirst paragraph with more than twenty five characters for testing.\n\n"
                "# 3.2.1. Redundant Experts\nSecond paragraph also long enough to be preserved cleanly.",
    })
    doc_id = r.json()["id"]
    import time
    for _ in range(30):
        if client.get(f"/api/learn/closereads/{doc_id}").json()["status"] == "ready":
            break
        time.sleep(0.05)
    figdir = learn._cr_dir(doc_id) / "figures"
    figdir.mkdir(parents=True)
    (figdir / "m4-a3.png").write_bytes(b"\x89PNG fake")
    (figdir / "figures.json").write_text(json.dumps([
        {"id": "A3", "title": "选块", "file": "m4-a3.png", "secs": ["2.1"]},
        {"id": "S1", "title": "并行", "file": "m4-s1.png", "secs": ["3.2", "9.9"]},
    ]), encoding="utf-8")

    d = client.get(f"/api/learn/closereads/{doc_id}/all").json()
    figs = {f["id"]: f for f in d["figures"]}
    assert figs["A3"]["sec_idx"] == [0]
    assert figs["S1"]["sec_idx"] == [1]
    assert client.get(figs["A3"]["url"]).status_code == 200
    assert client.get(f"/api/learn/closereads/{doc_id}/figures/..%2Fsecret.png").status_code == 404

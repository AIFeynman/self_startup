import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="需要 node")


def call(fn, *args):
    js = f"const m = await import({json.dumps((WEB / 'api.js').as_uri())}); console.log(JSON.stringify(m.{fn}(...{json.dumps(args)})));"
    out = subprocess.run(["node", "--no-warnings", "--input-type=module", "-e", js], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


REL = "x-articles/2123-dspine-单卡实测.md"


@pytest.mark.parametrize("href", [
    "file:///Users/me/proj/data/kb/" + REL,
    "file:///Users/me/proj/data/kb/x-articles/2123-dspine-%E5%8D%95%E5%8D%A1%E5%AE%9E%E6%B5%8B.md",
    "/Users/me/proj/data/kb/" + REL,
    REL,
    "./" + REL,
])
def test_kb_file_links_open_in_app(href):
    assert call("kbHref", href) == "#kb/doc/" + "x-articles%2F2123-dspine-%E5%8D%95%E5%8D%A1%E5%AE%9E%E6%B5%8B.md"


@pytest.mark.parametrize("href", ["https://x.com/a/status/1", "#learn/3", "mailto:a@b.c", "file:///etc/hosts", "notes.txt"])
def test_other_links_untouched(href):
    assert call("kbHref", href) is None


def test_soft_breaks_keep_one_line_per_paragraph():
    src = "## 正文节选\n第一段。\n第二段。\n\n- a\n- b\n\n| x | y |\n|---|---|\n| 1 | 2 |\n\n```\nc1\nc2\n```"
    out = call("softBreaks", src)
    assert "第一段。\n\n第二段。" in out
    assert "- a\n- b" in out
    assert "| x | y |\n|---|---|\n| 1 | 2 |" in out
    assert "```\nc1\nc2\n```" in out

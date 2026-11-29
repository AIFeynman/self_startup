"""minishop 的 MCP 服务器（stdio）：把读文件、跑测试暴露成标准 MCP 工具，任何框架的 Agent 都能接。

用法：python shop_mcp_server.py <项目根目录>
"""
import re
import subprocess
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer

ROOT = Path(sys.argv[1]).resolve()
server = MCPServer("minishop", instructions="minishop 项目的只读工具：列文件、读文件、跑测试。")


def _safe(path: str) -> Path:
    p = (ROOT / path).resolve()
    if ROOT not in p.parents and p != ROOT:
        raise ValueError("路径越界")
    return p


@server.tool()
def list_files() -> str:
    """列出项目里的所有文件（相对路径）。"""
    return "\n".join(str(f.relative_to(ROOT)) for f in sorted(ROOT.rglob("*")) if f.is_file() and ".git" not in f.parts and "__pycache__" not in f.parts)


@server.tool()
def read_file(path: str) -> str:
    """读取一个文件的全文，path 相对项目根目录。"""
    return _safe(path).read_text()


@server.tool()
def run_tests(target: str = "") -> str:
    """运行 pytest（可指定 tests/xxx.py），返回通过 / 失败摘要。"""
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--color=no", *target.split()],
                       cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    out = p.stdout + p.stderr
    summary = out.split("short test summary info")[-1] if "short test summary info" in out else out[-800:]
    return "\n".join(l for l in summary.splitlines() if not re.fullmatch(r"=+.*=+|_+.*_+", l.strip())).strip()[-1500:]


if __name__ == "__main__":
    server.run()

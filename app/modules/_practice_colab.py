"""把实践课里的重型 / 云端代码格导出成可在 Google Colab Pro（L4 / A100）一键运行的 .ipynb。

设计目标：
- 自包含：内嵌 ss.py（含 Colab 原生 HTML/SVG 实时曲线渲染）与课程 lib/*.py，不需要手动上传辅助文件。
- 自动适配 Colab 环境：校验 GPU、拉取课程仓库、安装非 torch 依赖（沿用 Colab 自带 CUDA PyTorch，避免重装 2GB+）、
  去掉国内阿里云 PyPI 镜像参数、为 verl-rl 自动安装 uv。
- 训完可选一键下载权重/日志回本机（或存 Google Drive），与平台「上传权重回本机」闭环。
"""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

from . import _practice_runtime as RT

ALIYUN_PIP_RE = re.compile(r"\s+-i\s+https://mirrors\.aliyun\.com/pypi/simple/?")
HEAVY_GPU_COURSES = {"verl-rl": "A100", "multimodal": "L4", "minimind": "L4"}


def _lines(s: str) -> list[str]:
    return [ln + "\n" for ln in s.rstrip("\n").splitlines()]


def _md_cell(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": _lines(text)}


def _code_cell(code: str) -> dict:
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": _lines(code)}


def adapt_code_for_colab(code: str, course: dict) -> str:
    """把原格子代码适配成 Colab 友好版：去掉国内阿里云 PyPI 镜像；补齐跨格 import（如 mm_lab as L）。"""
    out = ALIYUN_PIP_RE.sub("", code)
    cid = course["id"]
    if cid == "multimodal" and re.search(r"\bL\.", out) and not re.search(r"import\s+mm_lab\s+as\s+L", out):
        out = "import mm_lab as L\n" + out
    if cid == "verl-rl" and re.search(r"\bL\.", out) and not re.search(r"import\s+rl_lab\s+as\s+L", out):
        out = "import rl_lab as L\n" + out
    return out


def _embedded_files(course: dict) -> dict[str, str]:
    """把 ss.py 和课程 lib/*.py 打包成 {文件名: base64}，在 Colab 启动格里直接落盘。"""
    files = {"ss.py": base64.b64encode((RT.ASSETS / "ss.py").read_bytes()).decode("ascii")}
    lib_dir = Path(course["dir"]) / "lib" if course.get("dir") else None
    if lib_dir and lib_dir.exists():
        for f in sorted(lib_dir.glob("*.py")):
            files[f.name] = base64.b64encode(f.read_bytes()).decode("ascii")
    return files


def _setup_code(course: dict) -> str:
    cid = course["id"]
    repo = course.get("repo")
    url = repo["url"] if isinstance(repo, dict) else (repo or "")
    ref = course.get("ref") or ""
    pkgs = RT.pip_pkgs(course, skip_torch=True)
    # 沿用 Colab 自带的 CUDA PyTorch & torchvision，避免版本冲突和慢速重装；同时确保 httpx / modelscope 可用
    pkgs = [p for p in pkgs if not re.split(r"[\s=<>!~\[;]", p, maxsplit=1)[0].lower().startswith(("torch", "torchvision"))]
    if "httpx" not in pkgs:
        pkgs.append("httpx")
    if cid == "verl-rl" and "uv" not in pkgs:
        pkgs.append("uv")
    files = _embedded_files(course)
    clone_cmd = (
        f"git clone --depth 1 {f'--branch {ref} ' if ref else ''}{url} /content/work/{cid}"
        if url else ""
    )
    return f"""import base64, os, subprocess, sys
from pathlib import Path

# 1. 检查 GPU（请在 Colab 菜单「代码执行程序 → 更改运行时类型」里选择 L4 或 A100）
import torch
assert torch.cuda.is_available(), "未检测到 GPU！请先切换 Colab 运行时为 GPU（推荐 L4 24GB 或 A100）"
gpu_name = torch.cuda.get_device_name(0)
vram_gb = torch.cuda.get_device_properties(0).total_memory / 1024**3
print(f"GPU 就绪：{{gpu_name}} · {{vram_gb:.1f}} GB · PyTorch {{torch.__version__}}")

# 2. 准备工作目录与课程仓库
WORK = Path("/content/work")
WORK.mkdir(parents=True, exist_ok=True)
COURSE_DIR = WORK / {cid!r}
if {bool(clone_cmd)!r} and not (COURSE_DIR / ".git").exists():
    subprocess.run({clone_cmd!r}, shell=True, check=True)
COURSE_DIR.mkdir(parents=True, exist_ok=True)

# 3. 写入平台辅助模块（ss.py 与课程 lib）
_FILES = {json.dumps(files, ensure_ascii=False)}
for name, b64 in _FILES.items():
    (WORK / name).write_bytes(base64.b64decode(b64))

# 4. 安装课程依赖（沿用 Colab 自带 CUDA PyTorch）
_PKGS = {json.dumps(pkgs, ensure_ascii=False)}
if _PKGS:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *_PKGS], check=True)

# 5. 初始化运行环境
os.environ["SS_RUNTIME"] = "colab"
os.environ["SS_WORK"] = str(WORK)
os.environ["HF_DATASETS_DISABLE_PROGRESS_BARS"] = "1"
os.environ["TRANSFORMERS_VERBOSITY"] = "error"
os.chdir(COURSE_DIR)
for p in (str(WORK), str(COURSE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import ss
print("环境准备完成，当前工作目录：", os.getcwd())
"""


def _download_code(course: dict) -> str:
    cid = course["id"]
    return f"""# 可选：把本次训练产出的权重（out/*.pth）或日志（out/*.jsonl）下载回本机
# 下载后，在本地学习平台该格点「上传权重回本机」（或手动放到 cache/practice/work/{cid}/out/cloud_<文件名>）
from pathlib import Path

out_dir = Path("out")
files = sorted([*out_dir.glob("*.pth"), *out_dir.glob("*.jsonl")]) if out_dir.exists() else []
if not files:
    print("out/ 目录下暂无 .pth 或 .jsonl 产出文件。")
else:
    print("发现产出文件：")
    for f in files:
        print(f"  - {{f}} ({{f.stat().st_size / 1e6:.1f}} MB)")
    try:
        from google.colab import files as colab_files
        for f in files:
            colab_files.download(str(f))
    except ImportError:
        print("当前不在 Colab 环境，跳过浏览器下载。")
"""


def build_notebook(course: dict, lesson: dict, cell_n: int, code: str, step_title: str = "") -> dict:
    """为指定课程格构造标准 nbformat v4 的 Colab Notebook JSON。"""
    cid = course["id"]
    gpu = HEAVY_GPU_COURSES.get(cid, "L4")
    header = f"""# {course['title']} · {lesson['title']}

- **步骤**：{step_title or f'代码格 [{cell_n + 1}]'}
- **推荐 Colab Pro 运行时**：`{gpu}` GPU（菜单：`代码执行程序 → 更改运行时类型 → 硬件加速器选择 {gpu}`）
- **使用方式**：直接点菜单「`代码执行程序 → 全部运行`」（`Ctrl+F9` / `⌘+F9`）

> 提示：本 Notebook 由本地实践学习平台自动生成，已内嵌 `ss.py` 实时曲线渲染与课程辅助库，可直接独立运行。
"""
    adapted = adapt_code_for_colab(code, course)
    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "colab": {
                "name": f"{cid}-{lesson['id']}-cell{cell_n + 1}.ipynb",
                "provenance": [],
                "gpuType": gpu,
            },
            "accelerator": "GPU",
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "cells": [
            _md_cell(header),
            _code_cell(_setup_code(course)),
            _code_cell(adapted),
            _code_cell(_download_code(course)),
        ],
    }

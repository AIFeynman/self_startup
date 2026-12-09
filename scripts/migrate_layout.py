"""把仓库里的 data/ 搬到仓库外：~/SelfStartupData/{vault,cache,backups}，仓库里留 data、cache 两个软链。

  uv run python -m scripts.migrate_layout            只列计划，不动文件
  uv run python -m scripts.migrate_layout --apply    执行（先停 8780：launchctl bootout gui/$(id -u)/com.self-startup.server）

vault = 不能重建、要备份的；cache = 能重新生成的（练习环境、浏览器配置、日志、向量缓存）。
全部是同一块盘上的改名，不复制，几秒完成；git clean 只会删掉软链，碰不到数据。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("SELF_STARTUP_HOME") or Path.home() / "SelfStartupData")
VAULT, CACHE, BACKUPS = HOME / "vault", HOME / "cache", HOME / "backups"


def plan(data: Path) -> list[tuple[Path, Path]]:
    """(源, 目标)，按顺序执行。源是搬进 vault 之后的路径。"""
    moves = [(data, VAULT)]
    for src, dst in [("practice", CACHE / "practice"), ("muse-browser", CACHE / "muse-browser"), ("logs", CACHE / "logs"),
                     ("absorb/_emb_cache", CACHE / "absorb_emb"), ("absorb/hn/_cache", CACHE / "absorb_hn"),
                     ("backups", BACKUPS / "legacy-in-data")]:
        if (data / src).exists():
            moves.append((VAULT / src, dst))
    if (data / "practice/courses").exists():
        moves.append((CACHE / "practice/courses", VAULT / "practice/courses"))
    moves += [(VAULT / p.name, CACHE / "logs" / p.name) for p in sorted(data.glob("*.log"))]
    return moves


def _du(p: Path) -> str:
    if not p.exists():
        return "-"
    out = subprocess.run(["du", "-sh", str(p)], capture_output=True, text=True).stdout.split()
    return out[0] if out else "?"


def _port_busy(port: int = int(os.environ.get("PORT", "8780"))) -> bool:
    return subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True).returncode == 0


def main(argv: list[str]) -> int:
    data, cache_link = ROOT / "data", ROOT / "cache"
    if data.is_symlink():
        print(f"已经搬过：{data} -> {os.readlink(data)}")
        return 0
    if not data.is_dir():
        print(f"没有 {data}")
        return 1
    if VAULT.exists() or CACHE.exists() or cache_link.exists():
        print(f"{VAULT} / {CACHE} / {cache_link} 已存在，先确认里面是什么再搬")
        return 1
    if os.stat(data).st_dev != os.stat(HOME.parent).st_dev:
        print("数据目录和目标不在同一块盘，改名会变成复制，停下")
        return 1
    moves = plan(data)
    print("计划：")
    for s, d in moves:
        src_now = data / s.relative_to(VAULT) if s.is_relative_to(VAULT) and s != VAULT else s
        print(f"  {_du(src_now):>6}  {s}  ->  {d}")
    print(f"  软链  {data} -> {VAULT}\n  软链  {cache_link} -> {CACHE}\n  写入  {BACKUPS / 'SOURCE'} = {VAULT}")
    if "--apply" not in argv:
        print("\n只列了计划；加 --apply 执行")
        return 0
    if _port_busy():
        print("平台还在跑，先停服务：launchctl bootout gui/$(id -u)/com.self-startup.server")
        return 1
    HOME.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    BACKUPS.mkdir(parents=True, exist_ok=True)
    for s, d in moves:
        d.parent.mkdir(parents=True, exist_ok=True)
        os.rename(s, d)
        print(f"已搬 {s} -> {d}")
    data.symlink_to(VAULT, target_is_directory=True)
    cache_link.symlink_to(CACHE, target_is_directory=True)
    (BACKUPS / "SOURCE").write_text(str(VAULT.resolve()) + "\n", "utf-8")
    print("完成。接着 ./run.sh autostart 重新生成 launchd 配置并启动（日志改到 cache/logs）。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

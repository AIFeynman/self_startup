"""每日备份 DATA_DIR（不能重建的数据）：app.db 走 SQLite backup API 拿一致快照，其余文件打包。

  python -m app.backup run [--force]   备份到 <BACKUP_DIR>/<YYYY-MM-DD>/，当天已有就跳过
  python -m app.backup verify <目录>    解到临时目录，检查库完整性、表行数和文件清单
  python -m app.backup list

保留最近 7 天每天一份，再往前 4 周每周留最新一份；名字不是日期的目录（手动备份）不动。
设置 backup.mirror_dir 时，每份备份再复制一份过去（外置盘 / 网盘目录）。
supervisor 每小时问一次 due()，到点就起子进程跑 run。
备份目录里的 SOURCE 记着它备份的是哪个数据目录（第一次备份时写下）：预览实例、worktree 的数据目录对不上，就不往这里备份。
"""
from __future__ import annotations

import fnmatch
import gzip
import json
import os
import re
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from . import db

BACKUP_DIR = Path(os.environ.get("SELF_STARTUP_BACKUP") or Path.home() / "SelfStartupData" / "backups")
KEEP_DAYS, KEEP_WEEKS, AFTER_HOUR = 7, 4, 3
DB_FILES = {"app.db", "app.db-wal", "app.db-shm", "platform.db", ".reload_pending"}
EXCLUDE = ["learn/*/src", "learn/*/deepdive/lab/repo", "backups", "*/.venv", "*/node_modules", "*/__pycache__", "*/.git",
           # 还没搬到 CACHE_DIR 的老布局里，这些也是能重建的
           "practice/src", "practice/work", "practice/envs", "practice/venv", "practice/m4_src", "practice/*.tar.gz",
           "muse-browser", "logs", "absorb/_emb_cache", "absorb/hn/_cache", "*.log"]
KEY_TABLES = ["tasks", "review_notes", "annotations", "annotation_msgs", "chat_messages", "learn_items", "learn_plans", "learn_steps",
              "learn_events", "practice_cells", "practice_done", "feed_feedback", "kb_judgments", "kb_claim_reviews", "research_docs"]
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _excluded(rel: str) -> bool:
    return rel.split("/")[0] in DB_FILES or any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(rel, p + "/*") for p in EXCLUDE)


def _counts(path: Path) -> dict[str, int]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return {t: con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in KEY_TABLES if t in have}
    finally:
        con.close()


def _snapshot_db(src: Path, out: Path) -> dict:
    raw = out.with_suffix("")
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    d = sqlite3.connect(raw)
    try:
        s.backup(d)
    finally:
        d.close()
        s.close()
    con = sqlite3.connect(raw)
    check = con.execute("PRAGMA quick_check").fetchone()[0]
    con.close()
    if check != "ok":
        raise RuntimeError(f"快照完整性检查没过：{check}")
    counts = _counts(raw)
    with open(raw, "rb") as f, gzip.open(out, "wb", compresslevel=3) as g:
        shutil.copyfileobj(f, g, 4 << 20)
    raw.unlink()
    return {"quick_check": check, "counts": counts}


def _pack_files(data_dir: Path, out: Path) -> list[str]:
    names: list[str] = []
    with tarfile.open(out, "w:gz", compresslevel=3) as tf:
        for root, dirs, files in os.walk(data_dir):
            rel_root = Path(root).relative_to(data_dir).as_posix()
            rel_root = "" if rel_root == "." else rel_root + "/"
            dirs[:] = [d for d in dirs if not _excluded(rel_root + d)]
            for f in files:
                rel = rel_root + f
                p = Path(root) / f
                if _excluded(rel) or not p.is_file():
                    continue
                tf.add(p, arcname=rel, recursive=False)
                names.append(rel)
    return names


def owns(data_dir: Path, backup_dir: Path) -> bool:
    src = backup_dir / "SOURCE"
    return not src.exists() or src.read_text("utf-8").strip() == str(data_dir.resolve())


def run(data_dir: Path | None = None, backup_dir: Path | None = None, day: str | None = None, force: bool = False) -> Path | None:
    data_dir, backup_dir, day = data_dir or db.DATA_DIR, backup_dir or BACKUP_DIR, day or date.today().isoformat()
    if not owns(data_dir, backup_dir):
        raise RuntimeError(f"{backup_dir} 备份的是 {(backup_dir / 'SOURCE').read_text('utf-8').strip()}，不是 {data_dir.resolve()}")
    target = backup_dir / day
    if (target / "manifest.json").exists() and not force:
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    (backup_dir / "SOURCE").write_text(str(data_dir.resolve()) + "\n", "utf-8")
    tmp = backup_dir / f".{day}.partial"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    t0 = time.time()
    manifest: dict = {"day": day, "created_at": datetime.now().isoformat(timespec="seconds"), "data_dir": str(data_dir), "exclude": EXCLUDE}
    if (data_dir / "app.db").exists():
        manifest["db"] = _snapshot_db(data_dir / "app.db", tmp / "app.db.gz")
    manifest["files"] = len(_pack_files(data_dir, tmp / "files.tar.gz"))
    manifest["bytes"] = sum(p.stat().st_size for p in tmp.iterdir())
    manifest["seconds"] = round(time.time() - t0, 1)
    (tmp / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
    shutil.rmtree(target, ignore_errors=True)
    tmp.rename(target)
    rotate(backup_dir)
    mirror = _mirror_dir()
    if mirror:
        mirror.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(mirror / day, ignore_errors=True)
        shutil.copytree(target, mirror / day)
        rotate(mirror)
    return target


def _mirror_dir() -> Path | None:
    from . import settings
    v = (settings.get("backup.mirror_dir") or "").strip()
    return Path(v).expanduser() if v else None


def keep_set(days: list[str], today: date | None = None) -> set[str]:
    today = today or date.today()
    ds = sorted((d for d in days if DAY.match(d)), reverse=True)
    keep = set(ds[:KEEP_DAYS])
    weeks: dict[tuple[int, int], str] = {}
    for d in ds:
        weeks.setdefault(date.fromisoformat(d).isocalendar()[:2], d)
    oldest = today - timedelta(weeks=KEEP_WEEKS)
    keep |= {d for d in weeks.values() if date.fromisoformat(d) > oldest}
    return keep


def rotate(backup_dir: Path, today: date | None = None) -> list[str]:
    days = [p.name for p in backup_dir.iterdir() if p.is_dir() and DAY.match(p.name)]
    keep = keep_set(days, today)
    gone = sorted(set(days) - keep)
    for d in gone:
        shutil.rmtree(backup_dir / d)
    return gone


def verify(target: Path) -> dict:
    m = json.loads((target / "manifest.json").read_text("utf-8"))
    out: dict = {"day": m["day"], "ok": True, "problems": []}
    with tempfile.TemporaryDirectory(prefix="ss-restore-") as t:
        tdir = Path(t)
        if (target / "app.db.gz").exists():
            with gzip.open(target / "app.db.gz", "rb") as g, open(tdir / "app.db", "wb") as f:
                shutil.copyfileobj(g, f, 4 << 20)
            con = sqlite3.connect(tdir / "app.db")
            check = con.execute("PRAGMA quick_check").fetchone()[0]
            con.close()
            counts = _counts(tdir / "app.db")
            out.update(quick_check=check, counts=counts)
            if check != "ok":
                out["problems"].append(f"库完整性：{check}")
            if counts != m["db"]["counts"]:
                out["problems"].append(f"表行数和备份时不一致：{counts} vs {m['db']['counts']}")
        with tarfile.open(target / "files.tar.gz") as tf:
            tf.extractall(tdir / "files", filter="data")
        n = sum(1 for p in (tdir / "files").rglob("*") if p.is_file())
        out["files"] = n
        if n != m["files"]:
            out["problems"].append(f"文件数 {n}，备份时 {m['files']}")
    out["ok"] = not out["problems"]
    return out


def last_day(backup_dir: Path | None = None) -> str:
    backup_dir = backup_dir or BACKUP_DIR
    if not backup_dir.is_dir():
        return ""
    return max((p.name for p in backup_dir.iterdir() if DAY.match(p.name) and (p / "manifest.json").exists()), default="")


def due(now: datetime | None = None, backup_dir: Path | None = None, data_dir: Path | None = None) -> bool:
    now, backup_dir = now or datetime.now(), backup_dir or BACKUP_DIR
    return owns(data_dir or db.DATA_DIR, backup_dir) and now.hour >= AFTER_HOUR and last_day(backup_dir) < now.date().isoformat()


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "run"
    if cmd == "run":
        t = run(force="--force" in argv)
        print(f"已备份到 {t}" if t else "今天已经备份过（--force 重做）")
        return 0
    if cmd == "verify":
        r = verify(Path(argv[1]).expanduser())
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0 if r["ok"] else 1
    if cmd == "list":
        for p in sorted(BACKUP_DIR.iterdir()) if BACKUP_DIR.is_dir() else []:
            mf = p / "manifest.json"
            if mf.exists():
                m = json.loads(mf.read_text("utf-8"))
                print(f"{p.name}\t{m['bytes'] / 1e9:.2f} GB\t{m['files']} 个文件\t{m.get('db', {}).get('quick_check', '-')}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

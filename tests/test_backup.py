import json
import sqlite3
from datetime import date, datetime

import pytest

from app import backup


def _data(tmp_path):
    d = tmp_path / "data"
    (d / "learn/3-x-repo/src").mkdir(parents=True)
    (d / "learn/3-x-repo/src/big.py").write_text("x" * 1000)
    (d / "learn/3-x-repo/note.md").write_text("我的笔记")
    (d / "learn/3-x-repo/deepdive/lab/repo").mkdir(parents=True)
    (d / "learn/3-x-repo/deepdive/lab/repo/a.c").write_text("int a;")
    (d / "learn/3-x-repo/deepdive/lab/run.py").write_text("print(1)")
    (d / "research").mkdir()
    (d / "research/r.md").write_text("调研")
    (d / "backups").mkdir()
    (d / "backups/old.db").write_text("旧")
    (d / "settings.json").write_text("{}")
    (d / "practice/envs/x").mkdir(parents=True)
    (d / "practice/envs/x/lib.so").write_text("bin")
    (d / "practice/courses/c1").mkdir(parents=True)
    (d / "practice/courses/c1/course.json").write_text("{}")
    con = sqlite3.connect(d / "app.db")
    con.execute("CREATE TABLE review_notes (id INTEGER PRIMARY KEY, title TEXT)")
    con.executemany("INSERT INTO review_notes (title) VALUES (?)", [("a",), ("b",), ("c",)])
    con.commit()
    con.close()
    return d


def test_backup_snapshots_db_and_skips_regenerable(tmp_path):
    d, b = _data(tmp_path), tmp_path / "bk"
    t = backup.run(d, b, day="2026-12-08")
    m = json.loads((t / "manifest.json").read_text())
    assert m["db"]["quick_check"] == "ok" and m["db"]["counts"] == {"review_notes": 3}
    r = backup.verify(t)
    assert r["ok"], r
    import tarfile
    names = set(tarfile.open(t / "files.tar.gz").getnames())
    assert {"settings.json", "research/r.md", "practice/courses/c1/course.json", "learn/3-x-repo/note.md", "learn/3-x-repo/deepdive/lab/run.py"} <= names
    assert not any("src/" in n or "lab/repo" in n or n.startswith("backups") or n.startswith("app.db") or "envs" in n for n in names)
    assert backup.run(d, b, day="2026-12-08") is None          # 当天做过就跳过
    assert backup.run(d, b, day="2026-12-08", force=True) == t


def test_verify_catches_damage(tmp_path):
    d, b = _data(tmp_path), tmp_path / "bk"
    t = backup.run(d, b, day="2026-12-08")
    m = json.loads((t / "manifest.json").read_text())
    m["db"]["counts"]["review_notes"] = 4
    (t / "manifest.json").write_text(json.dumps(m))
    assert not backup.verify(t)["ok"]


def test_other_data_dir_does_not_back_up_here(tmp_path):
    d, b = _data(tmp_path), tmp_path / "bk"
    backup.run(d, b, day="2026-12-08")
    other = tmp_path / "preview"
    other.mkdir()
    assert not backup.due(datetime(2026, 12, 9, 10), b, other)
    with pytest.raises(RuntimeError):
        backup.run(other, b, day="2026-12-09")
    assert backup.due(datetime(2026, 12, 9, 10), b, d)
    assert not backup.due(datetime(2026, 12, 9, 2), b, d)         # 凌晨 3 点前不做
    assert not backup.due(datetime(2026, 12, 8, 10), b, d)        # 当天已做


def test_rotation_keeps_7_days_and_4_weeks(tmp_path):
    b = tmp_path / "bk"
    days = [date.fromordinal(date(2026, 12, 8).toordinal() - i).isoformat() for i in range(60)]
    for x in days:
        (b / x).mkdir(parents=True)
    (b / "2026-12-08-pre-reorg").mkdir()
    backup.rotate(b, today=date(2026, 12, 8))
    left = sorted(p.name for p in b.iterdir())
    assert "2026-12-08-pre-reorg" in left
    dated = [x for x in left if backup.DAY.match(x)]
    assert dated[-7:] == sorted(days[:7])
    assert len(dated) <= 7 + 4 and "2026-10-10" not in dated

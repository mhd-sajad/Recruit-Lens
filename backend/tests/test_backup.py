"""Backup and restore of the database and stored resumes, and test isolation."""

import importlib.util
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.config import settings
from app.db.session import engine

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("backup", ROOT / "scripts" / "backup.py")
assert spec and spec.loader
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


def test_tests_never_touch_project_data() -> None:
    assert not settings.data_dir.is_relative_to(ROOT)
    assert not Path(str(engine.url.database)).is_relative_to(ROOT)


def write_db(path: Path, names: list[str]) -> None:
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS people (name TEXT)")
        conn.execute("DELETE FROM people")
        conn.executemany("INSERT INTO people VALUES (?)", [(n,) for n in names])


def test_restore_brings_back_rows_and_files(tmp_path: Path) -> None:
    db, files, out = tmp_path / "app.db", tmp_path / "resumes_storage", tmp_path / "backups"
    write_db(db, ["a", "b"])
    (files / "job").mkdir(parents=True)
    (files / "job" / "one.pdf").write_bytes(b"%PDF one")

    archive = backup.create_backup(db, files, out)
    assert archive.stat().st_mode & 0o077 == 0

    write_db(db, ["changed"])
    (files / "job" / "one.pdf").unlink()
    (files / "job" / "two.pdf").write_bytes(b"%PDF two")

    safety = backup.restore_backup(archive, db, files, out)
    assert backup.row_counts(db) == {"people": 2}
    assert [p.name for p in (files / "job").iterdir()] == ["one.pdf"]
    assert (files / "job" / "one.pdf").read_bytes() == b"%PDF one"

    backup.restore_backup(safety, db, files, out)
    assert backup.row_counts(db) == {"people": 1}
    assert [p.name for p in (files / "job").iterdir()] == ["two.pdf"]


def test_damaged_backup_changes_nothing(tmp_path: Path) -> None:
    db, files, out = tmp_path / "app.db", tmp_path / "resumes_storage", tmp_path / "backups"
    write_db(db, ["a"])
    archive = backup.create_backup(db, files, out)
    archive.write_bytes(archive.read_bytes()[:60])
    with pytest.raises(Exception):  # noqa: B017 - any failure is fine, the data must survive
        backup.restore_backup(archive, db, files, out)
    assert backup.row_counts(db) == {"people": 1}

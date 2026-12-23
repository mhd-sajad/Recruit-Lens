"""Back up and restore the local database and the stored resume files.

    python scripts/backup.py create [--out DIR]
    python scripts/backup.py restore ARCHIVE

Covers the SQLite setup. Restore first saves the current data as a new backup.
Archives hold resumes and password hashes, so they are readable only by you.
"""

import argparse
import os
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

DB_NAME = "database.sqlite"
FILES_NAME = "resumes_storage"


def copy_database(source: Path, target: Path) -> None:
    """Copy a SQLite database consistently, even while the app has it open."""
    with (
        closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(target)) as dst,
    ):
        src.backup(dst)


def row_counts(db: Path) -> dict[str, int]:
    with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as conn:
        names = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        return {n: conn.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in names}


def create_backup(db: Path, files: Path, out: Path) -> Path:
    if not db.is_file():
        raise FileNotFoundError(f"No database at {db}")
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    archive = out / f"recruit-lens-{datetime.now():%Y%m%d-%H%M%S-%f}.tar.gz"
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / DB_NAME
        copy_database(db, snapshot)
        fd = os.open(archive, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz") as tar:
            tar.add(snapshot, arcname=DB_NAME)
            if files.is_dir():
                tar.add(files, arcname=FILES_NAME)
    return archive


def restore_backup(archive: Path, db: Path, files: Path, out: Path) -> Path | None:
    """Replace the current data with the archive. Returns the safety backup, if one was made."""
    db.parent.mkdir(parents=True, exist_ok=True)
    # Unpack beside the live files so the final move stays on one disk.
    with tempfile.TemporaryDirectory(dir=db.parent) as tmp:
        unpacked = Path(tmp)
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(unpacked, filter="data")
        if not (unpacked / DB_NAME).is_file():
            raise ValueError(f"{archive} is not a Recruit Lens backup")
        row_counts(unpacked / DB_NAME)  # fails here, before anything changes, if it is damaged
        safety = create_backup(db, files, out) if db.is_file() else None
        copy_database(unpacked / DB_NAME, db)
        if files.exists():
            shutil.rmtree(files)
        if (unpacked / FILES_NAME).is_dir():
            shutil.move(str(unpacked / FILES_NAME), str(files))
    return safety


def main() -> int:
    from app.config import settings
    from app.db.session import get_database_url

    parser = argparse.ArgumentParser(description="Back up or restore Recruit Lens data")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    restore = commands.add_parser("restore")
    restore.add_argument("archive", type=Path)
    for sub in (create, restore):
        sub.add_argument("--out", type=Path, default=ROOT / "backups")
    args = parser.parse_args()

    prefix = "sqlite+aiosqlite:///"
    url = get_database_url()
    if not url.startswith(prefix):
        print("This command covers SQLite only. For Docker see docs/BACKUP.md.", file=sys.stderr)
        return 2
    db, files = Path(url.removeprefix(prefix)), settings.data_dir / FILES_NAME

    if args.command == "create":
        archive = create_backup(db, files, args.out)
        print(f"Saved {archive}")
    else:
        safety = restore_backup(args.archive, db, files, args.out)
        print(f"Restored {args.archive}")
        if safety:
            print(f"The data it replaced is in {safety}")
    for table, count in sorted(row_counts(db).items()):
        print(f"  {table}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

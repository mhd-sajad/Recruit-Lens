# Back up and restore

A backup holds resumes and password hashes. Keep it private; `backups/` is ignored by git.

## Local setup (SQLite)

```bash
cd backend
uv run python ../scripts/backup.py create
uv run python ../scripts/backup.py restore ../backups/<file>.tar.gz
```

Restore checks the archive first, saves the current data as a new backup, and then replaces
the database and the stored resumes. Stop the app before restoring.

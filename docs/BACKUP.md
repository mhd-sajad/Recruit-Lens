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

## Docker setup

The commands above do not cover Docker, which keeps the database and the resumes in two volumes. From the
project folder, make two files with the same date:

```bash
umask 077; mkdir -p backups; D=$(date +%F-%H%M)
docker compose exec -T db pg_dump -U postgres -Fc recruit_lens > backups/$D.dump
docker compose exec -T app tar -C /app/data -cf - resumes_storage > backups/$D-resumes.tar
```

To go back, set `D` to the date in the file names. This replaces everything in the app with the backup:

```bash
docker compose stop app worker
docker compose exec -T db dropdb -U postgres --force recruit_lens
docker compose exec -T db createdb -U postgres recruit_lens
docker compose exec -T db pg_restore -U postgres -d recruit_lens --exit-on-error < backups/$D.dump
docker compose run --rm -T --no-deps --entrypoint sh app -c 'rm -rf /app/data/resumes_storage && tar -C /app/data -xf -' < backups/$D-resumes.tar
docker compose up -d
```

Keep `.env` too: it holds the database password, which a backup does not contain.

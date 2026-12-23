# Deployment

## On your own computer or server (recommended)

Follow "Start it with Docker" in the [README](../README.md). It starts PostgreSQL, the app and the worker, and
opens port 8000 on that computer only. To let others in, put a web server with HTTPS in front of it, such as
Caddy or nginx.

**Update**

```bash
git pull
docker compose up -d --build
```

The database is upgraded at the start. Results from an older version are checked again by themselves.
Make a [backup](BACKUP.md) first.

**Emails.** Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`, `SMTP_PASSWORD` and `SMTP_FROM` in `.env`.
Gmail and Outlook need an app password. Then run `docker compose up -d`.

**AI text.** The containers use Ollama on the same computer. On Linux, Ollama must listen for them:
start it with `OLLAMA_HOST=0.0.0.0` and block port 11434 from outside. Or set `LLM_PROVIDER=groq` with
`GROQ_API_KEY`; a key alone does nothing.

**Automatic erasing.** Set `RETENTION_DAYS`. The worker looks every hour.

**A database made before December 2026** still has the old password `postgres`, and the app now uses the one in
`.env`. Change it once (this step has not been tried on a real old install yet, so make a backup first):

```bash
docker compose up -d db
docker compose exec db psql -U postgres -c "ALTER USER postgres PASSWORD 'the POSTGRES_PASSWORD from .env'"
docker compose up -d --build
```

## On a free host

The Docker image serves the pages and the API together, so one service is enough. The worker runs inside it.
Resumes are personal data: check that you may store them there.

Free hosts usually forget files when they restart, so use a hosted PostgreSQL and file store, for example
Supabase. Set these:

- `DATABASE_URL`: `postgresql+asyncpg://…`
- `JWT_SECRET_KEY`: from `openssl rand -hex 32`
- `STORAGE_BACKEND=supabase`, `SUPABASE_URL`, `SUPABASE_KEY`
- `LLM_PROVIDER=off`, or `groq` with `GROQ_API_KEY`
- `WORKERS=1` when the service has 512 MB of memory

The health address is `/health`. The port comes from `PORT`, or 8000. This way of running it has not been tested
since the changes of December 2026.

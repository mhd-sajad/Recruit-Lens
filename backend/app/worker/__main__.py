"""Runs the worker on its own: python -m app.worker"""

import asyncio
import signal

from app.config import settings
from app.db.session import migrate_db
from app.logging import setup_logging
from app.worker.runner import run_worker


async def main() -> None:
    setup_logging(log_level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)
    await migrate_db()
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await run_worker(stop)


if __name__ == "__main__":
    asyncio.run(main())

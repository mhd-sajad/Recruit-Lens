"""Takes work from the queue in the database, one batch at a time."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.config import settings
from app.core.privacy import erase_resumes
from app.core.screening import screening_key
from app.db.models import AuditLog, BackgroundTask, EmailRecord, Evaluation, Job, Resume
from app.db.session import AsyncSessionLocal
from app.worker.tasks import process_batch_ingestion, queue_screening

logger = logging.getLogger(__name__)

LOOK_EVERY_SECONDS = 1.0
CLEAN_EVERY = timedelta(hours=1)


async def recover() -> None:
    """Pick up what an earlier run left behind.

    shortcut: assumes one worker. With several, a batch needs a heartbeat to tell dead from busy.
    """
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(BackgroundTask)
            .where(BackgroundTask.status == "processing")
            .values(status="pending")
        )
        # Nobody knows if these left, and sending twice is worse than asking.
        await db.execute(
            update(EmailRecord)
            .where(
                EmailRecord.status == "sending",
                EmailRecord.updated_at < datetime.now(UTC) - timedelta(minutes=5),
            )
            .values(
                status="failed",
                error_message="The app stopped while sending. Check your sent mail first.",
            )
        )
        # Results made by an older version, or before a job changed, are worked out again.
        saved = await db.scalars(
            select(Evaluation).options(
                selectinload(Evaluation.resume), selectinload(Evaluation.job)
            )
        )
        outdated: dict[str, Job] = {
            e.job_id: e.job for e in saved if e.evidence_hash != screening_key(e.resume, e.job)
        }
        for job in outdated.values():
            await queue_screening(db, job)
        await db.commit()


async def claim_next() -> str | None:
    """The oldest waiting task, now marked as ours."""
    async with AsyncSessionLocal() as db:
        task_id = await db.scalar(
            select(BackgroundTask.id)
            .where(BackgroundTask.status == "pending")
            .order_by(BackgroundTask.created_at)
            .limit(1)
        )
        if task_id is None:
            return None
        claimed = await db.execute(
            update(BackgroundTask)
            .where(BackgroundTask.id == task_id, BackgroundTask.status == "pending")
            .values(status="processing")
        )
        await db.commit()
        return task_id if claimed.rowcount else None  # type: ignore[attr-defined]


async def erase_expired() -> int:
    """Erase candidates that were uploaded longer ago than RETENTION_DAYS."""
    if settings.RETENTION_DAYS <= 0:
        return 0
    limit = datetime.now(UTC) - timedelta(days=settings.RETENTION_DAYS)
    async with AsyncSessionLocal() as db:
        expired = (await db.scalars(select(Resume).where(Resume.created_at < limit))).all()
        for resume in expired:
            db.add(
                AuditLog(
                    user_id=resume.user_id,
                    action="retention_delete",
                    target_type="resume",
                    target_id=resume.id,
                    details_json={"job_id": resume.job_id, "days": settings.RETENTION_DAYS},
                )
            )
        await erase_resumes(db, [r.id for r in expired])
        await db.commit()
    return len(expired)


async def run_worker(stop: asyncio.Event) -> None:
    """Work until asked to stop."""
    await recover()
    clean_at = datetime.min.replace(tzinfo=UTC)
    while not stop.is_set():
        task_id = None
        try:
            if datetime.now(UTC) >= clean_at:
                clean_at = datetime.now(UTC) + CLEAN_EVERY
                if count := await erase_expired():
                    logger.info("Erased %s candidates past the retention limit", count)
            task_id = await claim_next()
            if task_id:
                await process_batch_ingestion(task_id)
        except Exception:
            # The database may be away for a moment. The work is still in the queue.
            logger.exception("Background work failed, trying again")
        if task_id is None:
            try:
                await asyncio.wait_for(stop.wait(), LOOK_EVERY_SECONDS)
            except TimeoutError:
                pass

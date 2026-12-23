"""Background work: screening a batch of resumes."""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.scoring import Screening
from app.core.screening import screen_resume, screening_key
from app.db.models import BackgroundTask, EmailRecord, Evaluation, Job, Resume
from app.db.session import AsyncSessionLocal
from app.llm.emails import draft_emails
from app.llm.writer import dump, template_questions, template_summary

logger = logging.getLogger(__name__)


async def process_batch_ingestion(task_id: str) -> None:
    """Screen every resume of a job whose saved result is missing or out of date.

    Each resume is saved on its own, so a run that stops halfway can simply be started again.
    """
    async with AsyncSessionLocal() as db:
        task = await db.get(BackgroundTask, task_id)
        if task is None or task.status in ("completed", "cancelled"):
            return
        job = await db.scalar(
            select(Job).where(
                Job.id == task.payload_json.get("job_id"), Job.user_id == task.user_id
            )
        )
        if job is None:
            task.status, task.error_message = "failed", "The job no longer exists"
            await db.commit()
            return
        job_id = job.id
        resume_ids = (
            await db.scalars(
                select(Resume.id).where(Resume.job_id == job_id).order_by(Resume.created_at)
            )
        ).all()
        task.status, task.total = "processing", len(resume_ids)
        await db.commit()

    failed = 0
    for position, resume_id in enumerate(resume_ids, start=1):
        async with AsyncSessionLocal() as db:
            task = await db.get(BackgroundTask, task_id)
            if task is None or task.status == "cancelled":
                return
            try:
                await _screen_one(db, resume_id, job_id)
            except Exception:
                logger.exception("Could not screen resume %s", resume_id)
                await db.rollback()
                failed += 1
                resume = await db.get(Resume, resume_id)
                if resume:
                    resume.status = "error"
                task = await db.get(BackgroundTask, task_id)
            if task:
                task.progress = position
            await db.commit()

    async with AsyncSessionLocal() as db:
        task = await db.get(BackgroundTask, task_id)
        if task and task.status != "cancelled":
            task.status = "completed"
            task.result_json = {"processed": len(resume_ids), "failed": failed, "job_id": job_id}
            await db.commit()


async def _screen_one(db: AsyncSession, resume_id: str, job_id: str) -> None:
    resume, job = await db.get(Resume, resume_id), await db.get(Job, job_id)
    if resume is None or job is None:
        return  # deleted while the batch was running
    saved = await db.scalar(select(Evaluation).where(Evaluation.resume_id == resume_id))
    if saved and saved.evidence_hash == screening_key(resume, job):
        return
    evaluation, result, parsed = await screen_resume(db, resume, job)
    use_templates(evaluation, result)
    if saved is None:
        await db.flush()
        db.add_all(
            EmailRecord(
                user_id=job.user_id,
                evaluation_id=evaluation.id,
                recipient_email=parsed.pii.email or "",
                email_type=draft.kind,
                subject=draft.subject,
                body=draft.body,
                status="draft",
            )
            for draft in draft_emails(parsed.pii, job.title, result)
        )


def use_templates(evaluation: Evaluation, result: Screening) -> None:
    """Text without AI, ready at once. AI text is written when a person asks for it."""
    evaluation.explanation_json = {"statements": dump(template_summary(result))}
    evaluation.interview_questions_json = {"questions": dump(template_questions(result))}
    evaluation.explanation_type = "template"
    evaluation.llm_generated = False

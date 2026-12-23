"""Work left by a stopped app is finished, once, and old candidates are erased on time."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.db.models import AuditLog, BackgroundTask, EmailRecord, Evaluation, Job, Resume, User
from app.db.session import AsyncSessionLocal
from app.worker import runner, tasks

RESUME = "Ada Smith\nada{0}@example.com\n\nExperience\nBuilt Python services at Acme, 2019 - 2023."


async def _job_with_resumes(count: int) -> str:
    async with AsyncSessionLocal() as db:
        user = User(email="w@example.com", hashed_password="x", role="recruiter")
        db.add(user)
        await db.flush()
        job = Job(
            user_id=user.id,
            title="Dev",
            raw_text="Python",
            requirements_json={"title": "Dev", "must_have_skills": ["Python"]},
        )
        db.add(job)
        await db.flush()
        for i in range(count):
            db.add(
                Resume(
                    user_id=user.id,
                    job_id=job.id,
                    filename=f"{i}.pdf",
                    storage_path=f"missing/{i}.pdf",
                    file_hash=str(i),
                    status="pending",
                    raw_text=RESUME.format(i),
                    parse_result_json={"page_count": 1},
                )
            )
        await tasks.queue_screening(db, job)
        await db.commit()
        return job.id


async def _all(model: type[Any]) -> list[Any]:
    async with AsyncSessionLocal() as db:
        return list(await db.scalars(select(model)))


async def _work_until(done: Callable[[], Awaitable[bool]]) -> None:
    stop = asyncio.Event()
    worker = asyncio.create_task(runner.run_worker(stop))
    async with asyncio.timeout(20):
        while not await done():
            await asyncio.sleep(0.05)
    stop.set()
    await worker


async def test_a_batch_stopped_halfway_is_finished_without_duplicates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _job_with_resumes(4)
    screen_one, screened = tasks._screen_one, 0

    async def power_cut_on_third(*args: Any) -> None:
        nonlocal screened
        screened += 1
        if screened == 3:
            raise asyncio.CancelledError
        await screen_one(*args)

    monkeypatch.setattr(tasks, "_screen_one", power_cut_on_third)
    task_id = await runner.claim_next()
    assert task_id and await runner.claim_next() is None  # taken once
    with pytest.raises(asyncio.CancelledError):
        await tasks.process_batch_ingestion(task_id)
    first = {e.id for e in await _all(Evaluation)}
    assert len(first) == 2
    assert [t.status for t in await _all(BackgroundTask)] == ["processing"]

    async def finished() -> bool:
        return [t.status for t in await _all(BackgroundTask)] == ["completed"]

    await _work_until(finished)
    saved = await _all(Evaluation)
    assert len(saved) == len({e.resume_id for e in saved}) == 4
    assert first < {e.id for e in saved}  # the two finished ones were kept


async def test_results_of_an_older_version_are_made_again(
    run_queue: Callable[[], Awaitable[None]],
) -> None:
    await _job_with_resumes(1)
    await run_queue()
    async with AsyncSessionLocal() as db:
        saved = (await db.scalars(select(Evaluation))).one()
        good = saved.total_score
        saved.evidence_hash, saved.total_score = "old", 0.01
        db.add(
            EmailRecord(
                user_id=saved.user_id,
                evaluation_id=saved.id,
                email_type="rejection",
                recipient_email="a@example.com",
                subject="s",
                body="b",
                status="sending",
                updated_at=datetime.now(UTC) - timedelta(hours=1),
            )
        )
        await db.commit()
    await runner.recover()
    await run_queue()
    assert [e.total_score for e in await _all(Evaluation)] == [good]
    assert [e.status for e in await _all(EmailRecord)] == ["failed"]


async def test_uploads_during_a_run_queue_one_more_batch() -> None:
    job_id = await _job_with_resumes(1)
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, job_id)
        assert job
        await tasks.queue_screening(db, job)
        await db.commit()
    assert len(await _all(BackgroundTask)) == 1
    await runner.claim_next()
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, job_id)
        assert job
        await tasks.queue_screening(db, job)
        await tasks.queue_screening(db, job)
        await db.commit()
    assert sorted(t.status for t in await _all(BackgroundTask)) == ["pending", "processing"]


async def test_expired_candidates_are_erased(monkeypatch: pytest.MonkeyPatch) -> None:
    await _job_with_resumes(2)
    async with AsyncSessionLocal() as db:
        old = (await db.scalars(select(Resume))).first()
        assert old
        old.created_at = datetime.now(UTC) - timedelta(days=31)
        await db.commit()
        old_id = old.id
    assert await runner.erase_expired() == 0  # off unless a number of days is set
    monkeypatch.setattr(settings, "RETENTION_DAYS", 30)
    assert await runner.erase_expired() == 1
    assert old_id not in [r.id for r in await _all(Resume)]
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(Resume.id))) == 1
        log = await db.scalar(select(AuditLog).where(AuditLog.action == "retention_delete"))
        assert log and log.target_id == old_id

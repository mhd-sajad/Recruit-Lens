"""Erasing a candidate leaves nothing behind, and blind review never says who they are."""

import json
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.auth.security import create_access_token, hash_password
from app.core.pdf_parser import extract_and_isolate_pii, segment_sections, split_contact_block
from app.core.storage import get_storage_backend
from app.db.base import Base
from app.db.models import (
    AuditLog,
    DecisionRecord,
    EmailRecord,
    Evaluation,
    EvidenceChunkModel,
    InterviewFeedbackRecord,
    Job,
    Resume,
    User,
)
from app.db.session import AsyncSessionLocal
from app.llm.provider import LLMCache, LLMResponse

RESUME = """Zofia Brzęczyk
Senior Backend Engineer
zofia.b@mail.example | +91 98765 43210
linkedin.com/in/zofia-brz

Experience
Backend Engineer, Acme Ltd, 2019 - 2024
Zofia led the payments team in Python. Ms. Brzęczyk will mentor others.
"""
NAMES = ("zofia", "brzęczyk", "98765", "mail.example")


async def _user(
    role: str = "recruiter", email: str = "hr@example.com"
) -> tuple[str, dict[str, str]]:
    async with AsyncSessionLocal() as db:
        user = User(email=email, hashed_password=hash_password("Aa1!aaaaaaaa"), role=role)
        db.add(user)
        await db.commit()
        return user.id, {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"}


async def _candidate(user_id: str, job_id: str, path: str) -> str:
    """A candidate with a row in every table that can hold something about them."""
    await get_storage_backend().save_file(path, b"%PDF-1.4 resume")
    async with AsyncSessionLocal() as db:
        resume = Resume(
            user_id=user_id,
            job_id=job_id,
            filename="Zofia_Brzęczyk_CV.pdf",
            storage_path=path,
            file_hash="h",
            status="parsed",
            raw_text=RESUME,
        )
        db.add(resume)
        await db.flush()
        said = {"summary": "Zofia Brzęczyk led payments. Zofia knows Python."}
        ev = Evaluation(
            user_id=user_id,
            job_id=job_id,
            resume_id=resume.id,
            total_score=0.8,
            tier="Interview",
            stage="shortlisted",
            evidence_hash="e",
            breakdown_json={"note": "Zofia"},
            explanation_json=said,
            interview_questions_json={"questions": ["Zofia, tell me about Acme"]},
            email_drafts_json={"invite": {"body": "Dear Zofia Brzęczyk"}},
        )
        db.add(ev)
        await db.flush()
        db.add_all(
            [
                EvidenceChunkModel(
                    resume_id=resume.id, chunk_index=0, section="experience", text=RESUME
                ),
                DecisionRecord(
                    user_id=user_id,
                    evaluation_id=ev.id,
                    from_stage="screened",
                    to_stage="shortlisted",
                    notes="Zofia is great",
                ),
                InterviewFeedbackRecord(
                    user_id=user_id,
                    evaluation_id=ev.id,
                    interviewer_name="Sam",
                    overall_score=4,
                    recommendation="hire",
                    notes="Zofia did well",
                ),
                EmailRecord(
                    user_id=user_id,
                    evaluation_id=ev.id,
                    email_type="rejection",
                    recipient_email="zofia.b@mail.example",
                    subject="Hello Zofia",
                    body="Dear Zofia Brzęczyk",
                ),
                AuditLog(
                    user_id=user_id,
                    action="stage_transition",
                    target_type="evaluation",
                    target_id=ev.id,
                    details_json={"notes": "Zofia is great"},
                ),
            ]
        )
        await db.commit()
        return ev.id


async def _job(user_id: str) -> str:
    async with AsyncSessionLocal() as db:
        job = Job(user_id=user_id, title="Backend", raw_text="Python")
        db.add(job)
        await db.commit()
        return job.id


async def _everything_stored() -> str:
    """All rows of all tables as text."""
    async with AsyncSessionLocal() as db:
        rows: list[Any] = []
        for table in Base.metadata.sorted_tables:
            rows += [tuple(r) for r in (await db.execute(select(table))).all()]
        return str(rows).lower()


@pytest.mark.parametrize("whole_job", [False, True])
async def test_erasing_leaves_nothing(async_client: AsyncClient, whole_job: bool) -> None:
    user_id, auth = await _user()
    job_id = await _job(user_id)
    ev_id = await _candidate(user_id, job_id, f"{job_id}/a.pdf")
    cache = LLMCache()
    cache.set("m", "s", "p", 0.0, LLMResponse("Zofia is strong"))

    url = f"/api/v1/jobs/{job_id}" if whole_job else f"/api/v1/evaluations/{ev_id}"
    assert (await async_client.delete(url, headers=auth)).status_code == 204

    stored = await _everything_stored()
    assert not [n for n in ("zofia", "brzęczyk") if n in stored]
    async with AsyncSessionLocal() as db:
        for model in (Resume, Evaluation, EvidenceChunkModel, EmailRecord, DecisionRecord):
            assert await db.scalar(select(func.count()).select_from(model)) == 0
    with pytest.raises(FileNotFoundError):
        await get_storage_backend().get_file(f"{job_id}/a.pdf")
    assert cache.get("m", "s", "p", 0.0) is None


async def test_erasing_a_duplicate_keeps_the_other_file(async_client: AsyncClient) -> None:
    user_id, auth = await _user()
    job_id = await _job(user_id)
    path = f"{job_id}/same.pdf"
    first, second = [await _candidate(user_id, job_id, path) for _ in range(2)]

    await async_client.delete(f"/api/v1/evaluations/{first}", headers=auth)
    assert await get_storage_backend().get_file(path)
    await async_client.delete(f"/api/v1/evaluations/{second}", headers=auth)
    with pytest.raises(FileNotFoundError):
        await get_storage_backend().get_file(path)


async def test_blind_review_never_names_the_candidate(async_client: AsyncClient) -> None:
    user_id, auth = await _user()
    job_id = await _job(user_id)
    ev_id = await _candidate(user_id, job_id, f"{job_id}/a.pdf")
    saved = await async_client.put(
        "/api/v1/auth/settings", json={"blind_mode_enabled": True}, headers=auth
    )
    assert saved.json()["blind_mode_enabled"] is True

    for path in (
        f"evaluations/{ev_id}",
        f"evaluations/job/{job_id}",
        f"evaluations/{ev_id}/emails",
        f"evaluations/{ev_id}/interview-feedback",
        f"evaluations/{ev_id}/export",
        f"evaluations/job/{job_id}/export/csv",
        f"resumes/job/{job_id}",
        "audit-logs",
    ):
        res = await async_client.get(f"/api/v1/{path}", headers=auth)
        assert res.status_code == 200, path
        body = res.text.encode().decode("unicode_escape", "ignore").lower() + res.text.lower()
        assert not [n for n in NAMES if n in body], path
    detail = (await async_client.get(f"/api/v1/evaluations/{ev_id}", headers=auth)).json()
    # Hiding the name must not eat the evidence.
    assert "led the payments team in Python" in json.dumps(detail)
    assert " will mentor others" in detail["raw_text"]

    emails = await async_client.get(f"/api/v1/evaluations/{ev_id}/emails", headers=auth)
    blocked = await async_client.put(
        f"/api/v1/evaluations/emails/{emails.json()[0]['id']}", json={"body": "x"}, headers=auth
    )
    assert blocked.status_code == 409


async def test_reviewer_cannot_change_anything(async_client: AsyncClient) -> None:
    user_id, auth = await _user(role="reviewer")
    job_id = await _job(user_id)
    ev_id = await _candidate(user_id, job_id, f"{job_id}/a.pdf")
    for method, path in (
        ("DELETE", f"jobs/{job_id}"),
        ("PUT", f"jobs/{job_id}"),
        ("DELETE", f"evaluations/{ev_id}"),
        ("POST", f"evaluations/{ev_id}/stage"),
        ("POST", f"evaluations/{ev_id}/generate-llm"),
    ):
        res = await async_client.request(
            method, f"/api/v1/{path}", json={"to_stage": "held"}, headers=auth
        )
        assert res.status_code == 403, path


def test_contact_block_is_kept_out_of_the_evidence() -> None:
    contact, body = split_contact_block(RESUME)
    assert "Zofia Brzęczyk" in contact and "linkedin" in contact
    assert body.startswith("Experience")
    assert "summary" not in segment_sections(body)
    pii, _ = extract_and_isolate_pii(RESUME)
    assert (pii.name, pii.phone) == ("Zofia Brzęczyk", "+91 98765 43210")
    assert (
        extract_and_isolate_pii("Senior Backend Engineer\nAda Lovelace")[0].name == "Ada Lovelace"
    )

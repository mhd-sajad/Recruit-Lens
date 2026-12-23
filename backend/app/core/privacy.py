"""Hides who a candidate is (blind review) and erases candidates completely."""

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.models import ContactPII
from app.core.pdf_parser import extract_and_isolate_pii, split_contact_block
from app.core.storage import get_storage_backend
from app.db.models import AuditLog, EmailRecord, Evaluation, Resume
from app.llm.guardrails import redact_pii_blind_mode
from app.llm.provider import LLMCache

# Keys that older audit entries used for free text about a candidate.
PERSONAL_AUDIT_KEYS = {"notes", "recipient", "subject"}


def candidate_code(evaluation_id: str) -> str:
    """Short label that stands in for a name."""
    return f"Candidate #{evaluation_id.replace('-', '')[-4:].upper()}"


def contact_details(resume: Resume | None) -> ContactPII:
    """Details saved at upload, or read again from the text for older resumes."""
    if resume is None:
        return ContactPII()
    stored = (resume.parse_result_json or {}).get("pii")
    if stored:
        return ContactPII(**stored)
    return extract_and_isolate_pii(resume.raw_text or "")[0]


def blind(value: Any, pii: ContactPII) -> Any:
    """Redact every string inside a JSON-like value."""
    if isinstance(value, str):
        return redact_pii_blind_mode(value, pii)
    if isinstance(value, dict):
        return {k: blind(v, pii) for k, v in value.items()}
    if isinstance(value, list):
        return [blind(v, pii) for v in value]
    return value


def blind_resume_text(text: str, pii: ContactPII) -> str:
    """Resume text without the contact block at the top, which is where names go undetected."""
    return str(blind(split_contact_block(text)[1], pii))


async def erase_resumes(db: AsyncSession, resume_ids: Iterable[str]) -> None:
    """Delete candidates with their files, passages, drafts, notes and saved AI answers.

    Files go first: if one cannot be deleted this raises, the rows stay, and it can be retried.
    """
    ids = list(resume_ids)
    if not ids:
        return
    resumes = (
        (
            await db.execute(
                select(Resume)
                .options(
                    selectinload(Resume.chunks),
                    selectinload(Resume.evaluation).selectinload(Evaluation.decisions),
                    selectinload(Resume.evaluation).selectinload(Evaluation.feedback),
                    selectinload(Resume.evaluation).selectinload(Evaluation.emails),
                )
                .where(Resume.id.in_(ids))
            )
        )
        .scalars()
        .all()
    )
    paths = {r.storage_path for r in resumes}
    # The same file uploaded twice is stored once, so keep it while another resume uses it.
    still_used = set(
        (
            await db.execute(
                select(Resume.storage_path).where(
                    Resume.storage_path.in_(paths), Resume.id.not_in(ids)
                )
            )
        ).scalars()
    )
    storage = get_storage_backend()
    for path in paths - still_used:
        await storage.delete_file(path)

    evaluation_ids = select(Evaluation.id).where(Evaluation.resume_id.in_(ids))
    email_ids = select(EmailRecord.id).where(EmailRecord.evaluation_id.in_(evaluation_ids))
    # The record that something happened stays; what it said about the person goes.
    await db.execute(
        update(AuditLog)
        .where(AuditLog.target_id.in_(evaluation_ids) | AuditLog.target_id.in_(email_ids))
        .values(details_json={"erased": True})
        .execution_options(synchronize_session=False)
    )
    for resume in resumes:
        await db.delete(resume)
    await db.flush()
    # shortcut: clears every saved AI answer, because entries are not tagged by candidate.
    LLMCache().clear()

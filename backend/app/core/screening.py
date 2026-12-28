"""Screens one resume for one job. Every path that produces a result goes through here."""

import hashlib
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.core.embeddings import BaseEmbedder, ONNXEmbedder
from app.core.jd_requirements import JobRequirements
from app.core.models import ContactPII, ResumeParseResult
from app.core.passages import Passage, passage_id, split_passages
from app.core.pdf_parser import parse_text, read_resume
from app.core.privacy import contact_details
from app.core.retrieval import ResumeSearch
from app.core.scoring import Screening, screen
from app.core.storage import get_storage_backend
from app.db.models import Evaluation, EvidenceChunkModel, Job, Resume, User
from app.llm.provider import get_provider
from app.llm.writer import Source, Statement, answer_question, dump, write_questions, write_summary

# Raise this when the scoring rule changes, so that saved results are worked out again.
RULE_VERSION = 2

_embedder: ONNXEmbedder | None = None


def get_embedder() -> BaseEmbedder:
    """The local model that turns text into vectors, loaded once."""
    global _embedder
    if _embedder is None:
        _embedder = ONNXEmbedder(model_type=settings.EMBEDDING_MODEL)
    return _embedder


def job_requirements(job: Job) -> JobRequirements:
    return JobRequirements(
        **{**(job.requirements_json or {}), "skill_weights": job.weights_json or {}}
    )


def asked_for(job: Job) -> dict[str, object]:
    """The parts of a job that affect a result."""
    return job_requirements(job).model_dump(exclude={"edited_by_recruiter", "title"})


def screening_key(resume: Resume, job: Job) -> str:
    """Changes when anything that affects the result changes."""
    parts = [RULE_VERSION, resume.file_hash, asked_for(job)]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


async def load_passages(db: AsyncSession, resume: Resume) -> list[Passage]:
    """The saved passages of one resume, by position."""
    rows = await db.scalars(
        select(EvidenceChunkModel)
        .where(EvidenceChunkModel.resume_id == resume.id)
        .order_by(EvidenceChunkModel.chunk_index)
    )
    return [
        Passage(passage_id(r.chunk_index), r.section, r.text, r.char_start, r.char_end)
        for r in rows
    ]


async def _read_text(resume: Resume) -> tuple[str, int]:
    """Text and page count from the original file."""
    data = await get_storage_backend().get_file(resume.storage_path)
    path = settings.data_dir / "temp" / f"{resume.id}{Path(resume.storage_path).suffix.lower()}"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_bytes(data)
        text, pages, _ = await run_in_threadpool(read_resume, path)
    finally:
        path.unlink(missing_ok=True)
    return text, pages


async def _warnings(db: AsyncSession, resume: Resume, parsed: ResumeParseResult) -> list[str]:
    """Things the recruiter should know about this file. Never names anyone: blind review shows it."""
    warnings: list[str] = []
    if len(parsed.raw_text.strip()) < 100 * max(1, parsed.page_count):
        warnings.append(
            "Little or no text could be read. This is probably a scan: ask for a Word file or a "
            "PDF with selectable text."
        )
    if parsed.pii.email:
        others = await db.scalars(
            select(Resume.parse_result_json).where(
                Resume.job_id == resume.job_id, Resume.id != resume.id
            )
        )
        emails = {((o or {}).get("pii") or {}).get("email") or "" for o in others}
        if parsed.pii.email.lower() in {e.lower() for e in emails}:
            warnings.append("Another resume in this job has the same email address.")
    return warnings


async def screen_resume(db: AsyncSession, resume: Resume, job: Job) -> tuple[Evaluation, Screening]:
    """Read the resume if needed, check it and save the result. Keeps stage, notes and decisions."""
    saved = resume.parse_result_json or {}
    text, pages = resume.raw_text, saved.get("page_count")
    if not text or not pages or "(cid:" in text:  # text read before bullets were cleaned
        text, pages = await _read_text(resume)
    parsed = await run_in_threadpool(parse_text, text, pages, resume.id)

    passages = await load_passages(db, resume)
    # Passages saved before they had exact places are cut again, once.
    if not passages or any(text[p.start : p.end] != p.text for p in passages):
        await db.refresh(resume, ["chunks"])
        resume.chunks.clear()
        await db.flush()
        passages = split_passages(text)
        resume.chunks = [
            EvidenceChunkModel(
                chunk_index=i,
                section=p.section,
                text=p.text,
                char_start=p.start,
                char_end=p.end,
            )
            for i, p in enumerate(passages)
        ]

    def check() -> Screening:
        search = ResumeSearch(passages, get_embedder())
        return screen(parsed, job_requirements(job), passages, search)

    result = await run_in_threadpool(check)

    resume.raw_text = text
    resume.status = "parsed"
    resume.parse_result_json = {
        "pii": parsed.pii.model_dump(),
        "title": next((e.title for e in parsed.experiences if e.title), None),
        "page_count": pages,
        "warnings": await _warnings(db, resume, parsed),
    }

    evaluation = await db.scalar(select(Evaluation).where(Evaluation.resume_id == resume.id))
    if evaluation is None:
        evaluation = Evaluation(
            user_id=resume.user_id, job_id=job.id, resume_id=resume.id, stage="screened"
        )
        db.add(evaluation)
    evaluation.total_score = result.score / 100
    evaluation.tier = result.label
    evaluation.confidence = parsed.parse_confidence
    evaluation.breakdown_json = result.model_dump(mode="json")
    evaluation.evidence_hash = screening_key(resume, job)
    return evaluation, result


async def write_with_ai(db: AsyncSession, evaluation: Evaluation, user: User) -> Source:
    """Ask the model for a better summary and questions. Keeps the templates if it cannot help."""
    resume, job = evaluation.resume, evaluation.job
    result = Screening.model_validate(evaluation.breakdown_json)
    provider, embedder, pii = get_provider(), get_embedder(), contact_details(resume)
    search = await run_in_threadpool(ResumeSearch, await load_passages(db, resume), embedder)

    summary, summary_by = await write_summary(
        provider, user, result, search, pii, job.title, embedder
    )
    questions, questions_by = await write_questions(provider, user, result, search, pii, job.title)
    evaluation.explanation_json = {"statements": dump(summary)}
    evaluation.interview_questions_json = {"questions": dump(questions), "source": questions_by}
    evaluation.explanation_type = summary_by
    evaluation.llm_generated = "llm" in (summary_by, questions_by)
    return "llm" if evaluation.llm_generated else "template"


async def ask_about(
    db: AsyncSession, evaluation: Evaluation, user: User, question: str
) -> tuple[list[Statement], list[Passage], Source, ContactPII]:
    """Answer a recruiter's question from this candidate's own passages."""
    pii, embedder = contact_details(evaluation.resume), get_embedder()
    passages = await load_passages(db, evaluation.resume)
    search = await run_in_threadpool(ResumeSearch, passages, embedder)
    return *await answer_question(get_provider(), user, question, search, pii, embedder), pii

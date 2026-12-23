"""Candidates of a job: the ranked list, one candidate, stage moves, notes and feedback."""

import logging
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.schemas import (
    EvaluationDetailResponse,
    EvaluationSummaryResponse,
    InterviewFeedbackCreate,
    InterviewFeedbackResponse,
    NoteRequest,
    StageTransitionRequest,
    StageTransitionResponse,
    WhatIfRequest,
    WhatIfResponse,
    WriteResponse,
)
from app.auth.dependencies import Blind, Editor, get_current_user
from app.core.passages import passage_id
from app.core.privacy import (
    blind,
    blind_resume_text,
    candidate_code,
    contact_details,
    erase_resumes,
)
from app.core.scoring import GROUP_WEIGHTS, Screening, add_up, label_for
from app.core.screening import write_with_ai
from app.core.storage import get_storage_backend
from app.db.models import (
    AuditLog,
    DecisionRecord,
    Evaluation,
    InterviewFeedbackRecord,
    Job,
    Resume,
    User,
)
from app.db.session import get_db
from app.llm.provider import get_provider
from app.llm.writer import tokens_left

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/evaluations", tags=["Evaluations"])

# Valid state machine transitions
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "screened": {"shortlisted", "held", "rejected"},
    "shortlisted": {"interview_scheduled", "held", "rejected"},
    "interview_scheduled": {"interviewed", "held", "rejected"},
    "interviewed": {"offer_extended", "held", "rejected"},
    "offer_extended": {"hired", "declined"},
    "held": {"shortlisted", "rejected"},
    "rejected": {"screened"},  # Reopening rejected candidate
    "declined": {"held", "rejected"},
    "hired": set(),
}


# A rejected person may ask why, so the reason is written down when it is decided.
NEEDS_REASON = {"rejected"}


def _checklist(ev: Evaluation) -> Screening:
    """The saved result. Ones made before the checklist existed must be screened again."""
    try:
        return Screening.model_validate(ev.breakdown_json)
    except ValidationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This result is from an older version. Screen this candidate again first.",
        ) from None


async def get_evaluation(
    db: AsyncSession, user: User, evaluation_id: str, *load: Any
) -> Evaluation:
    """The user's own evaluation, or 404 (also for one that belongs to somebody else)."""
    evaluation = await db.scalar(
        select(Evaluation)
        .options(*load)
        .where(Evaluation.id == evaluation_id, Evaluation.user_id == user.id)
    )
    if evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evaluation '{evaluation_id}' not found",
        )
    return evaluation


def candidate_name(evaluation: Evaluation, is_blind: bool) -> str:
    """Name on the resume, else the file name, else a code. Always the code in blind review."""
    resume = evaluation.resume
    if is_blind or resume is None:
        return candidate_code(evaluation.id)
    return contact_details(resume).name or resume.filename or candidate_code(evaluation.id)


@router.get("/job/{job_id}", response_model=list[EvaluationSummaryResponse])
async def list_evaluations_for_job(
    job_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    is_blind: Blind,
    tier: str | None = Query(None, description="Filter by fit tier"),
    stage: str | None = Query(None, description="Filter by workflow stage"),
) -> list[EvaluationSummaryResponse]:
    """Retrieve ranked candidate evaluation list for a specific job requisition. Cross-user returns 404."""
    # Verify Job ownership
    job_res = await db.execute(select(Job).where(Job.id == job_id, Job.user_id == current_user.id))
    if job_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job requisition '{job_id}' not found",
        )

    query = (
        select(Evaluation)
        .options(selectinload(Evaluation.resume))
        .where(Evaluation.job_id == job_id, Evaluation.user_id == current_user.id)
    )

    if tier:
        query = query.where(Evaluation.tier == tier)
    if stage:
        query = query.where(Evaluation.stage == stage)

    query = query.order_by(Evaluation.total_score.desc())
    result = await db.execute(query)
    evaluations = result.scalars().all()

    summary_list: list[EvaluationSummaryResponse] = []
    for ev in evaluations:
        breakdown = ev.breakdown_json or {}
        must = [r for r in breakdown.get("requirements", []) if r["kind"] == "must_have"]
        met = [r["name"] for r in must if r["status"] == "met"]
        title = (ev.resume.parse_result_json or {}).get("title")
        pii = contact_details(ev.resume)

        summary_list.append(
            EvaluationSummaryResponse(
                id=ev.id,
                resume_id=ev.resume_id,
                job_id=ev.job_id,
                candidate_filename=candidate_code(ev.id) if is_blind else ev.resume.filename,
                total_score=ev.total_score,
                tier=ev.tier,
                confidence=ev.confidence,
                stage=ev.stage,
                explanation_type=ev.explanation_type,
                llm_generated=ev.llm_generated,
                created_at=ev.created_at,
                candidate_name=candidate_name(ev, is_blind),
                candidate_title=blind(title, pii) if is_blind else title,
                years_experience=breakdown.get("years"),
                must_have_coverage=f"{len(met)} / {len(must)}" if must else None,
                matched_skills=met,
                missing_must_haves=[r["name"] for r in must if r["status"] != "met"],
                reason=blind(breakdown.get("reason"), pii) if is_blind else breakdown.get("reason"),
                warnings=(ev.resume.parse_result_json or {}).get("warnings", []),
                next_stages=sorted(ALLOWED_TRANSITIONS.get(ev.stage, set())),
            )
        )

    return summary_list


@router.get("/{evaluation_id}", response_model=EvaluationDetailResponse)
async def get_evaluation_detail(
    evaluation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    is_blind: Blind,
) -> EvaluationDetailResponse:
    """Everything known about one candidate for one job."""
    ev = await get_evaluation(
        db,
        current_user,
        evaluation_id,
        selectinload(Evaluation.resume).selectinload(Resume.chunks),
        selectinload(Evaluation.job),
        selectinload(Evaluation.decisions),
    )
    resume, saved = ev.resume, ev.resume.parse_result_json or {}
    pii, text = contact_details(resume), resume.raw_text or ""
    download_url = None
    # The original file shows the name, so blind review gets no link to it.
    if not is_blind:
        try:
            download_url = await get_storage_backend().get_signed_url(resume.storage_path, 3600)
        except Exception:
            logger.warning("No download link for resume %s", resume.id)

    try:
        screening = Screening.model_validate(ev.breakdown_json)
    except ValidationError:
        screening = None
    questions = ev.interview_questions_json or {}
    content = {
        "candidate_title": saved.get("title"),
        "screening": screening.model_dump() if screening else None,
        "summary": (ev.explanation_json or {}).get("statements", []),
        "questions": questions.get("questions", []) if screening else [],
        "passages": [
            {
                "id": passage_id(c.chunk_index),
                "section": c.section,
                "text": c.text,
                "start": c.char_start,
                "end": c.char_end,
            }
            for c in sorted(resume.chunks, key=lambda c: c.chunk_index)
        ],
        "history": [
            {
                "from_stage": d.from_stage,
                "to_stage": d.to_stage,
                "notes": d.notes,
                "created_at": d.created_at,
            }
            for d in sorted(ev.decisions, key=lambda d: d.created_at, reverse=True)
        ],
    }
    if is_blind:
        content = blind(content, pii)
    return EvaluationDetailResponse(
        **content,
        id=ev.id,
        job_id=ev.job_id,
        job_title=ev.job.title,
        resume_id=ev.resume_id,
        candidate_name=candidate_name(ev, is_blind),
        candidate_email=None if is_blind else pii.email,
        candidate_phone=None if is_blind else pii.phone,
        total_score=ev.total_score,
        tier=ev.tier,
        stage=ev.stage,
        next_stages=sorted(ALLOWED_TRANSITIONS.get(ev.stage, set())),
        summary_source=ev.explanation_type,
        questions_source=questions.get("source", "template"),
        warnings=saved.get("warnings", []),
        raw_text=blind_resume_text(text, pii) if is_blind else text,
        download_url=download_url,
        created_at=ev.created_at,
        updated_at=ev.updated_at,
    )


@router.post("/{evaluation_id}/stage", response_model=StageTransitionResponse)
async def transition_candidate_stage(
    evaluation_id: str,
    payload: StageTransitionRequest,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StageTransitionResponse:
    """Transition candidate workflow stage according to validated state machine."""
    ev = await get_evaluation(db, current_user, evaluation_id)

    current_stage = ev.stage
    target_stage = payload.to_stage

    allowed = ALLOWED_TRANSITIONS.get(current_stage, set())
    if target_stage not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid transition from '{current_stage}' to '{target_stage}'. Allowed: {sorted(allowed)}",
        )

    if target_stage in NEEDS_REASON and not payload.notes.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Please write down the reason"
        )
    ev.stage = target_stage

    # 1. Append to DecisionRecord
    decision = DecisionRecord(
        user_id=current_user.id,
        evaluation_id=ev.id,
        from_stage=current_stage,
        to_stage=target_stage,
        notes=payload.notes,
    )
    db.add(decision)
    await db.flush()

    # 2. Append to AuditLog
    audit = AuditLog(
        user_id=current_user.id,
        action="stage_transition",
        target_type="evaluation",
        target_id=ev.id,
        details_json={
            "from_stage": current_stage,
            "to_stage": target_stage,
            "decision_id": decision.id,
        },
    )
    db.add(audit)
    await db.commit()

    return StageTransitionResponse(
        id=decision.id,
        evaluation_id=ev.id,
        from_stage=current_stage,
        to_stage=target_stage,
        notes=payload.notes,
        audit_log_id=audit.id,
        updated_at=datetime.now(UTC),
    )


@router.post("/{evaluation_id}/notes", status_code=status.HTTP_201_CREATED)
async def add_note(
    evaluation_id: str,
    payload: NoteRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Add a note to the candidate's history without changing the stage."""
    ev = await get_evaluation(db, current_user, evaluation_id)
    db.add(
        DecisionRecord(
            user_id=current_user.id,
            evaluation_id=ev.id,
            from_stage=ev.stage,
            to_stage=ev.stage,
            notes=payload.text,
        )
    )
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="add_note",
            target_type="evaluation",
            target_id=ev.id,
            details_json={},
        )
    )
    await db.commit()


@router.post("/{evaluation_id}/interview-feedback", response_model=InterviewFeedbackResponse)
async def submit_interview_feedback(
    evaluation_id: str,
    payload: InterviewFeedbackCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InterviewFeedbackResponse:
    """Submit post-interview structured scorecard and feedback."""
    ev = await get_evaluation(db, current_user, evaluation_id)

    feedback = InterviewFeedbackRecord(
        user_id=current_user.id,
        evaluation_id=ev.id,
        interviewer_name=payload.interviewer_name,
        overall_score=payload.overall_score,
        technical_rating=payload.technical_rating,
        communication_rating=payload.communication_rating,
        recommendation=payload.recommendation,
        strengths=payload.strengths,
        concerns=payload.concerns,
        notes=payload.notes,
    )
    db.add(feedback)
    await db.flush()

    audit = AuditLog(
        user_id=current_user.id,
        action="submit_interview_feedback",
        target_type="evaluation",
        target_id=ev.id,
        details_json={
            "feedback_id": feedback.id,
            "recommendation": payload.recommendation,
            "score": payload.overall_score,
        },
    )
    db.add(audit)
    await db.commit()
    await db.refresh(feedback)

    return InterviewFeedbackResponse.model_validate(feedback)


@router.get("/{evaluation_id}/interview-feedback", response_model=list[InterviewFeedbackResponse])
async def list_interview_feedback(
    evaluation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    is_blind: Blind,
) -> list[InterviewFeedbackResponse]:
    """Retrieve all interview feedback scorecards for an evaluation."""
    res = await db.execute(
        select(InterviewFeedbackRecord)
        .where(
            InterviewFeedbackRecord.evaluation_id == evaluation_id,
            InterviewFeedbackRecord.user_id == current_user.id,
        )
        .order_by(InterviewFeedbackRecord.created_at.desc())
    )
    records = res.scalars().all()
    feedback = [InterviewFeedbackResponse.model_validate(r) for r in records]
    if is_blind:
        ev = await get_evaluation(db, current_user, evaluation_id, selectinload(Evaluation.resume))
        pii = contact_details(ev.resume)
        for item in feedback:
            for field in ("strengths", "concerns", "notes"):
                setattr(item, field, blind(getattr(item, field), pii))
    return feedback


@router.post("/{evaluation_id}/what-if", response_model=WhatIfResponse)
async def what_if_analysis(
    evaluation_id: str,
    payload: WhatIfRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WhatIfResponse:
    """Work the score out again with other weights or answers. Nothing is saved."""
    ev = await get_evaluation(db, current_user, evaluation_id)
    requirements = _checklist(ev).requirements
    unknown = set(payload.statuses) - {r.name for r in requirements}
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Not a requirement of this job: {', '.join(sorted(unknown))}",
        )
    for r in requirements:
        if changed := payload.statuses.get(r.name):
            r.status = changed
            r.credit = {"met": 1.0, "partly": 0.5}.get(changed, 0.0)
    score = add_up(requirements, {**GROUP_WEIGHTS, **payload.group_weights})
    label = ev.tier if ev.tier == "Needs review" else label_for(score, requirements)[0]
    return WhatIfResponse(
        original_score=ev.total_score,
        new_score=score / 100,
        original_tier=ev.tier,
        new_tier=label,
        requirements=requirements,
    )


@router.delete("/{evaluation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_candidate_evaluation(
    evaluation_id: str,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Hard delete candidate evaluation, resume file, and chunks (GDPR / compliance)."""
    ev = await get_evaluation(db, current_user, evaluation_id, selectinload(Evaluation.resume))

    # Audit log before deletion
    audit = AuditLog(
        user_id=current_user.id,
        action="hard_delete_candidate",
        target_type="evaluation",
        target_id=ev.id,
        details_json={"job_id": ev.job_id},
    )
    db.add(audit)

    await erase_resumes(db, [ev.resume_id])
    await db.commit()


@router.post("/{evaluation_id}/write", response_model=WriteResponse)
async def write_text(
    evaluation_id: str,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WriteResponse:
    """Write a summary and questions with AI. Says "template" when no AI text could be used."""
    ev = await get_evaluation(
        db,
        current_user,
        evaluation_id,
        selectinload(Evaluation.resume),
        selectinload(Evaluation.job),
    )
    _checklist(ev)
    provider = get_provider()
    if provider and provider.is_external and tokens_left(current_user) <= 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Today's AI allowance is used up. It starts again at midnight UTC.",
        )
    source = await write_with_ai(db, ev, current_user)
    await db.commit()
    return WriteResponse(source=source)

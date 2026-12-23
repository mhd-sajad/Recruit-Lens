"""Downloads: candidate list as CSV, shortlist as PDF, and everything held about one person."""

import csv
import io
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response, StreamingResponse
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.evaluations import candidate_name, get_evaluation
from app.auth.dependencies import Blind, get_current_user
from app.core.privacy import blind, candidate_code, contact_details
from app.db.models import Evaluation, Job, User
from app.db.session import get_db

router = APIRouter(prefix="/evaluations", tags=["Exports"])


def sanitize_csv_cell(value: Any) -> str:
    """Protect against CSV formula injection attacks (=, +, -, @, tab, CR)."""
    val_str = str(value or "")
    if val_str and val_str[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{val_str}"
    return val_str


@router.get("/{evaluation_id}/export")
async def export_candidate_data(
    evaluation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    is_blind: Blind,
) -> dict[str, Any]:
    """Export complete candidate dossier bundle for data portability."""
    ev = await get_evaluation(
        db,
        current_user,
        evaluation_id,
        selectinload(Evaluation.resume),
        selectinload(Evaluation.decisions),
        selectinload(Evaluation.feedback),
        selectinload(Evaluation.emails),
    )

    dossier = {
        "candidate_id": ev.id,
        "resume_id": ev.resume_id,
        "filename": candidate_code(ev.id) if is_blind else ev.resume.filename,
        "total_score": ev.total_score,
        "tier": ev.tier,
        "stage": ev.stage,
        "breakdown": ev.breakdown_json,
        "explanation": ev.explanation_json,
        "interview_questions": ev.interview_questions_json,
        "decisions": [
            {
                "from_stage": d.from_stage,
                "to_stage": d.to_stage,
                "notes": d.notes,
                "created_at": d.created_at.isoformat(),
            }
            for d in ev.decisions
        ],
        "feedback": [
            {
                "interviewer": f.interviewer_name,
                "score": f.overall_score,
                "recommendation": f.recommendation,
                "notes": f.notes,
            }
            for f in ev.feedback
        ],
        "emails": [
            {
                "type": e.email_type,
                "recipient": "" if is_blind else e.recipient_email,
                "status": e.status,
                "subject": e.subject,
                "sent_at": e.sent_at.isoformat() if e.sent_at else None,
            }
            for e in ev.emails
        ],
    }
    return blind(dossier, contact_details(ev.resume)) if is_blind else dossier


@router.get("/job/{job_id}/export/csv")
async def export_candidates_csv(
    job_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    is_blind: Blind,
) -> StreamingResponse:
    """Export candidate evaluations to CSV with formula-injection protection."""
    job_res = await db.execute(select(Job).where(Job.id == job_id, Job.user_id == current_user.id))
    if job_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job '{job_id}' not found",
        )

    res = await db.execute(
        select(Evaluation)
        .options(selectinload(Evaluation.resume))
        .where(Evaluation.job_id == job_id, Evaluation.user_id == current_user.id)
        .order_by(Evaluation.total_score.desc())
    )
    evals = res.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Candidate",
            "Score",
            "Result",
            "Stage",
            "Must-haves met",
            "Not shown",
            "Years of experience",
        ]
    )

    for e in evals:
        b = e.breakdown_json or {}
        must = [r for r in b.get("requirements", []) if r["kind"] == "must_have"]
        writer.writerow(
            [
                sanitize_csv_cell(candidate_name(e, is_blind)),
                f"{100 * e.total_score:.1f}",
                sanitize_csv_cell(e.tier),
                sanitize_csv_cell(e.stage),
                sanitize_csv_cell("; ".join(r["name"] for r in must if r["status"] == "met")),
                sanitize_csv_cell("; ".join(r["name"] for r in must if r["status"] != "met")),
                b.get("years") or "",
            ]
        )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="job_{job_id[:8]}_candidates.csv"'},
    )


@router.get("/job/{job_id}/export/pdf")
async def export_shortlist_pdf(
    job_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    is_blind: Blind,
) -> Response:
    """Export PDF report of shortlisted candidates."""
    job_res = await db.execute(select(Job).where(Job.id == job_id, Job.user_id == current_user.id))
    job = job_res.scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job '{job_id}' not found",
        )

    res = await db.execute(
        select(Evaluation)
        .options(selectinload(Evaluation.resume))
        .where(
            Evaluation.job_id == job_id,
            Evaluation.user_id == current_user.id,
            Evaluation.stage.in_(
                ["shortlisted", "interview_scheduled", "interviewed", "offer_extended", "hired"]
            ),
        )
        .order_by(Evaluation.total_score.desc())
    )
    shortlisted = res.scalars().all()

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 750, "Recruit Lens shortlist")
    c.setFont("Helvetica", 11)
    c.drawString(50, 730, f"Job: {job.title} ({job.department})")
    c.drawString(50, 715, f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    c.drawString(50, 700, f"Candidates: {len(shortlisted)}")

    c.line(50, 690, 560, 690)
    y = 670

    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Candidate")
    c.drawString(250, y, "Score")
    c.drawString(330, y, "Result")
    c.drawString(420, y, "Stage")
    y -= 15
    c.line(50, y + 5, 560, y + 5)

    c.setFont("Helvetica", 9)
    for ev in shortlisted:
        if y < 60:
            c.showPage()
            y = 750
        name = candidate_name(ev, is_blind)
        c.drawString(50, y, name[:35])
        c.drawString(250, y, f"{100 * ev.total_score:.1f}")
        c.drawString(330, y, ev.tier)
        c.drawString(420, y, ev.stage.replace("_", " "))
        y -= 18

    c.save()
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="shortlist_{job_id[:8]}.pdf"'},
    )

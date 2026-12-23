"""Emails to candidates: a draft is written, a person approves it, and only then it is sent."""

from datetime import UTC, datetime
from email.message import EmailMessage
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.concurrency import run_in_threadpool

from app.api.v1.evaluations import candidate_name, get_evaluation
from app.api.v1.schemas import (
    EmailCreateRequest,
    EmailResponse,
    EmailSettingsResponse,
    EmailUpdateRequest,
)
from app.auth.dependencies import Editor, get_current_user, identity_visible
from app.config import settings
from app.core.mail import send_message
from app.core.privacy import contact_details
from app.core.scoring import Screening
from app.db.models import AuditLog, EmailRecord, Evaluation, User
from app.db.session import get_db
from app.llm.emails import draft_emails

# Writing to someone needs their name, so all of this is closed during blind review.
router = APIRouter(prefix="/emails", tags=["Emails"], dependencies=[Depends(identity_visible)])

Db = Annotated[AsyncSession, Depends(get_db)]


def _response(email: EmailRecord) -> EmailResponse:
    ev = email.evaluation
    return EmailResponse(
        id=email.id,
        evaluation_id=ev.id,
        job_id=ev.job_id,
        job_title=ev.job.title,
        candidate_name=candidate_name(ev, False),
        email_type=email.email_type,
        recipient_email=email.recipient_email,
        subject=email.subject,
        body=email.body,
        status=email.status,
        sent_at=email.sent_at,
        error_message=email.error_message,
        created_at=email.created_at,
    )


def _query(user: User):  # type: ignore[no-untyped-def]
    return (
        select(EmailRecord)
        .options(
            selectinload(EmailRecord.evaluation).selectinload(Evaluation.resume),
            selectinload(EmailRecord.evaluation).selectinload(Evaluation.job),
        )
        .where(EmailRecord.user_id == user.id)
        .execution_options(populate_existing=True)
    )


async def _get(db: AsyncSession, user: User, email_id: str) -> EmailRecord:
    email: EmailRecord | None = await db.scalar(_query(user).where(EmailRecord.id == email_id))
    if email is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email not found")
    return email


def _log(user: User, action: str, email: EmailRecord) -> AuditLog:
    return AuditLog(
        user_id=user.id,
        action=action,
        target_type="email",
        target_id=email.id,
        details_json={"type": email.email_type},
    )


async def _sent_today(db: AsyncSession, user: User) -> int:
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    count = await db.scalar(
        select(func.count(EmailRecord.id)).where(
            EmailRecord.user_id == user.id,
            EmailRecord.status.in_(["sent", "sending"]),
            func.coalesce(EmailRecord.sent_at, EmailRecord.updated_at) >= midnight,
        )
    )
    return count or 0


@router.get("/", response_model=list[EmailResponse])
async def list_emails(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Db,
    evaluation_id: str | None = Query(None),
) -> list[EmailResponse]:
    query = _query(current_user).order_by(EmailRecord.created_at.desc())
    if evaluation_id:
        query = query.where(EmailRecord.evaluation_id == evaluation_id)
    return [_response(e) for e in await db.scalars(query)]


@router.get("/settings", response_model=EmailSettingsResponse)
async def email_settings(
    current_user: Annotated[User, Depends(get_current_user)], db: Db
) -> EmailSettingsResponse:
    return EmailSettingsResponse(
        can_send=settings.can_send_email,
        from_address=settings.SMTP_FROM,
        daily_limit=settings.DAILY_EMAIL_CAP,
        sent_today=await _sent_today(db, current_user),
    )


@router.post("/", response_model=EmailResponse, status_code=status.HTTP_201_CREATED)
async def create_email(payload: EmailCreateRequest, current_user: Editor, db: Db) -> EmailResponse:
    """Write a first draft. An unfinished draft of the same kind is opened instead."""
    unfinished = await db.scalar(
        _query(current_user).where(
            EmailRecord.evaluation_id == payload.evaluation_id,
            EmailRecord.email_type == payload.email_type,
            EmailRecord.status.in_(["draft", "approved", "failed"]),
        )
    )
    if unfinished:
        return _response(unfinished)
    ev = await get_evaluation(
        db,
        current_user,
        payload.evaluation_id,
        selectinload(Evaluation.resume),
        selectinload(Evaluation.job),
    )
    pii = contact_details(ev.resume)
    requirements = (ev.breakdown_json or {}).get("requirements")
    result = Screening.model_validate(ev.breakdown_json) if requirements else None
    draft = draft_emails(pii, ev.job.title, result)[payload.email_type]
    email = EmailRecord(
        user_id=current_user.id,
        evaluation_id=ev.id,
        recipient_email=pii.email or "",
        email_type=payload.email_type,
        subject=draft.subject[:255],
        body=draft.body,
        status="draft",
    )
    db.add(email)
    await db.commit()
    return _response(await _get(db, current_user, email.id))


@router.put("/{email_id}", response_model=EmailResponse)
async def update_email(
    email_id: str, payload: EmailUpdateRequest, current_user: Editor, db: Db
) -> EmailResponse:
    """Change an email that was not sent. It becomes a draft again and needs a new approval."""
    changed = await db.execute(
        update(EmailRecord)
        .where(
            EmailRecord.id == email_id,
            EmailRecord.user_id == current_user.id,
            EmailRecord.status.in_(["draft", "approved", "failed"]),
        )
        .values(**payload.model_dump(), status="draft", error_message=None)
    )
    await db.commit()
    email = await _get(db, current_user, email_id)
    if not changed.rowcount:  # type: ignore[attr-defined]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="This email was already sent"
        )
    return _response(email)


@router.post("/{email_id}/approve", response_model=EmailResponse)
async def approve_email(email_id: str, current_user: Editor, db: Db) -> EmailResponse:
    email = await _get(db, current_user, email_id)
    if email.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=f"This email is already {email.status}"
        )
    if not email.recipient_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No email address was found in the resume. Please add one first.",
        )
    email.status = "approved"
    email.approved_by_user_id = current_user.id
    db.add(_log(current_user, "approve_email", email))
    await db.commit()
    return _response(await _get(db, current_user, email_id))


@router.post("/{email_id}/send", response_model=EmailResponse)
async def send_email(email_id: str, current_user: Editor, db: Db) -> EmailResponse:
    """Send an approved email once."""
    email = await _get(db, current_user, email_id)
    if email.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only an approved email can be sent"
            if email.status in ("draft", "failed")
            else f"This email is already {email.status}",
        )
    if not settings.can_send_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Sending is off. Add your mail server to the settings file to turn it on.",
        )
    if await _sent_today(db, current_user) >= settings.DAILY_EMAIL_CAP:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"The daily limit of {settings.DAILY_EMAIL_CAP} emails is reached",
        )

    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = email.recipient_email
    message["Subject"] = email.subject
    message.set_content(email.body)

    # Claimed in one step, so two clicks at the same moment cannot send it twice.
    claimed = await db.execute(
        update(EmailRecord)
        .where(EmailRecord.id == email_id, EmailRecord.status == "approved")
        .values(status="sending")
    )
    await db.commit()
    if not claimed.rowcount:  # type: ignore[attr-defined]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="This email is already being sent"
        )

    problem = await run_in_threadpool(send_message, message)

    email = await _get(db, current_user, email_id)
    email.status = "failed" if problem else "sent"
    email.error_message = problem
    email.sent_at = None if problem else datetime.now(UTC)
    db.add(_log(current_user, "send_email_failed" if problem else "send_email", email))
    await db.commit()
    return _response(await _get(db, current_user, email_id))


@router.delete("/{email_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_email(email_id: str, current_user: Editor, db: Db) -> None:
    """Throw away an email that was not sent."""
    email = await _get(db, current_user, email_id)
    if email.status in ("sent", "sending"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="A sent email stays in the record"
        )
    await db.delete(email)
    await db.commit()

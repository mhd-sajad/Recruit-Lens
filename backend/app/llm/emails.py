"""First drafts of candidate emails. A person edits, approves and sends them."""

from dataclasses import dataclass

from app.core.models import ContactPII
from app.core.scoring import Screening


@dataclass(frozen=True)
class EmailDraft:
    subject: str
    body: str


def draft_emails(
    pii: ContactPII, job_title: str, result: Screening | None
) -> dict[str, EmailDraft]:
    """Invitation, update and rejection. None of them mentions a score or a reason."""
    job_title = " ".join(job_title.split())  # a subject has to stay on one line
    hello = f"Dear {pii.name or 'candidate'},\n\nThank you for applying for {job_title}."
    bye = "\n\nKind regards,\nThe hiring team"
    # Only something the resume shows with a quote is mentioned.
    shown = [
        r.name
        for r in (result.requirements if result else [])
        if r.kind == "must_have" and r.status == "met"
    ]
    noticed = f" We were interested to read about your work with {shown[0]}." if shown else ""
    return {
        "interview_invitation": EmailDraft(
            f"Interview for {job_title}",
            f"{hello}{noticed}\n\nWe would like to invite you to a first interview. "
            f"Please let us know which times suit you over the next few days.{bye}",
        ),
        "hold_update": EmailDraft(
            f"Your application for {job_title}",
            f"{hello} We are still reviewing applications and yours is under consideration. "
            f"We will write to you again as soon as there is news.{bye}",
        ),
        "rejection": EmailDraft(
            f"Your application for {job_title}",
            f"{hello}\n\nAfter careful consideration we have decided to continue with other "
            f"applicants for this role. We appreciate the time you took and wish you all the "
            f"best.{bye}",
        ),
    }

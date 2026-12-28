"""replace the email addresses that older versions made up

Revision ID: d5e9b3a72f68
Revises: c4d8a2f61e57
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d5e9b3a72f68"
down_revision: str | Sequence[str] | None = "c4d8a2f61e57"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drafts to "candidate_1a2b3c4d@example.com" get the address in the resume, or none."""
    emails = sa.table(
        "emails",
        sa.column("id", sa.String),
        sa.column("evaluation_id", sa.String),
        sa.column("recipient_email", sa.String),
        sa.column("status", sa.String),
    )
    evaluations = sa.table("evaluations", sa.column("id"), sa.column("resume_id"))
    resumes = sa.table("resumes", sa.column("id"), sa.column("parse_result_json", sa.JSON))
    made_up = sa.and_(
        emails.c.recipient_email.like("candidate#_%@example.com", escape="#"),
        emails.c.status != "sent",
    )
    rows = op.get_bind().execute(
        sa.select(emails.c.id, resumes.c.parse_result_json)
        .join(evaluations, evaluations.c.id == emails.c.evaluation_id)
        .join(resumes, resumes.c.id == evaluations.c.resume_id)
        .where(made_up)
    )
    for email_id, parsed in rows.fetchall():
        address = ((parsed or {}).get("pii") or {}).get("email") or ""
        # A changed email needs a new approval.
        op.execute(
            emails.update()
            .where(emails.c.id == email_id)
            .values(recipient_email=address, status="draft")
        )


def downgrade() -> None:
    """The made-up addresses are not worth bringing back."""

"""rename result labels and drop the unused copy of email drafts

Revision ID: c4d8a2f61e57
Revises: b7e1f4a92c35
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c4d8a2f61e57"
down_revision: str | Sequence[str] | None = "b7e1f4a92c35"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# "Reject" is gone on purpose: only a person rejects a candidate.
LABELS = {
    "Strong Fit": "Strong",
    "FastTrack": "Strong",
    "Interview": "Partial",
    "Review": "Partial",
    "Hold": "Limited evidence",
    "Reject": "Limited evidence",
    "Abstain": "Needs review",
}


def upgrade() -> None:
    evaluations = sa.table("evaluations", sa.column("tier", sa.String))
    for old, new in LABELS.items():
        op.execute(evaluations.update().where(evaluations.c.tier == old).values(tier=new))
    with op.batch_alter_table("evaluations") as batch:
        batch.drop_column("email_drafts_json")


def downgrade() -> None:
    evaluations = sa.table("evaluations", sa.column("tier", sa.String))
    for old in ("FastTrack", "Review", "Hold", "Abstain"):
        op.execute(evaluations.update().where(evaluations.c.tier == LABELS[old]).values(tier=old))
    with op.batch_alter_table("evaluations") as batch:
        batch.add_column(
            sa.Column("email_drafts_json", sa.JSON(), nullable=False, server_default="{}")
        )

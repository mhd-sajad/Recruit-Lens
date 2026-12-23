"""store each user's settings

Revision ID: b7e1f4a92c35
Revises: a3d9c5e71b20
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7e1f4a92c35"
down_revision: str | Sequence[str] | None = "a3d9c5e71b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("settings_json", sa.JSON(), nullable=False, server_default="{}")
    )


def downgrade() -> None:
    op.drop_column("users", "settings_json")

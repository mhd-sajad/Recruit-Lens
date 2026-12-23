"""remove unused MCP, monitoring and API key storage

Revision ID: a3d9c5e71b20
Revises: f1c7d2e8b4a0
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a3d9c5e71b20"
down_revision: str | Sequence[str] | None = "f1c7d2e8b4a0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("model_versions", "eval_runs", "mcp_confirmation_tokens"):
        op.drop_table(table)
    op.drop_index(op.f("ix_users_api_key"), table_name="users")
    op.drop_column("users", "api_key")


def downgrade() -> None:
    raise NotImplementedError("Restore a backup to go back past this version (docs/BACKUP.md).")

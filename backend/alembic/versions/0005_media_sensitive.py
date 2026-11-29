"""media_item.sensitive + account.show_sensitive_media (#4320).

Carry-forward: a fresh DB already has the columns from the 0003 root's create_all.

Revision ID: 0005_media_sensitive
Revises: 0004_copy_proposal
Create Date: 2026-11-29
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0005_media_sensitive"
down_revision: Union[str, None] = "0004_copy_proposal"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE media_item "
        "ADD COLUMN IF NOT EXISTS sensitive BOOLEAN NOT NULL DEFAULT false"
    )
    op.execute(
        "ALTER TABLE account "
        "ADD COLUMN IF NOT EXISTS show_sensitive_media BOOLEAN NOT NULL DEFAULT false"
    )


def downgrade() -> None:
    op.drop_column("account", "show_sensitive_media")
    op.drop_column("media_item", "sensitive")

"""Rename mod_action's PK and FK to the naming-convention names (#3683).

Carry-forward: a DB built by the pre-squash 0042 got unnamed-constraint defaults;
a fresh DB already has the convention names from the 0003 root's create_all.

Revision ID: 0006_mod_action_names
Revises: 0005_media_sensitive
Create Date: 2026-11-29
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0006_mod_action_names"
down_revision: Union[str, None] = "0005_media_sensitive"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_RENAMES = (
    ("mod_action_pkey", "pk_mod_action"),
    ("mod_action_actor_account_id_fkey", "fk_mod_action_actor_account_id_account"),
)


def upgrade() -> None:
    for old, new in _RENAMES:
        op.execute(
            f"""
            DO $$ BEGIN
              IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = '{old}'
                         AND conrelid = 'mod_action'::regclass) THEN
                ALTER TABLE mod_action RENAME CONSTRAINT {old} TO {new};
              END IF;
            END $$;
            """
        )


def downgrade() -> None:
    pass

import enum
from typing import Optional

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base
from models.mixins import CreatedAtMixin


class ModActionKind(enum.StrEnum):
    """Every ``mod_action.action`` value. The admin catalog's ``console.modlog.did``
    must carry a key for each (test_mod_action_catalog)."""

    ban = "ban"
    unban = "unban"
    suspend = "suspend"
    unsuspend = "unsuspend"
    clear_carried_ban = "clear_carried_ban"
    remove_flagged = "remove_flagged"
    praxis_visible = "praxis_visible"
    praxis_hidden = "praxis_hidden"
    praxis_failed = "praxis_failed"
    praxis_flagged = "praxis_flagged"
    comment_visible = "comment_visible"
    comment_hidden = "comment_hidden"
    comment_deleted = "comment_deleted"
    comment_flagged = "comment_flagged"
    task_status = "task_status"
    task_edit = "task_edit"
    task_delete = "task_delete"
    task_withdraw = "task_withdraw"
    task_import = "task_import"
    role_grant = "role_grant"
    role_revoke = "role_revoke"
    permission_grant = "permission_grant"
    permission_revoke = "permission_revoke"
    era_roll = "era_roll"
    message_archive = "message_archive"
    message_unarchive = "message_unarchive"
    media_sensitive = "media_sensitive"
    media_unsensitive = "media_unsensitive"
    small_world_on = "small_world_on"
    small_world_off = "small_world_off"


class ModTargetType(enum.StrEnum):
    character = "character"
    account = "account"
    task = "task"
    praxis = "praxis"
    comment = "comment"
    era = "era"
    message = "message"


class ModAction(CreatedAtMixin, Base):
    """One moderation action (#3548). Append-only: nothing updates or deletes a row."""

    __tablename__ = "mod_action"
    __table_args__ = (
        Index("ix_mod_action_target", "target_type", "target_id"),
        Index("ix_mod_action_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    actor_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("account.id"), nullable=False
    )
    action: Mapped[str] = mapped_column(String, nullable=False)
    target_type: Mapped[str] = mapped_column(String, nullable=False)
    target_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    detail: Mapped[Optional[str]] = mapped_column(String, nullable=True)

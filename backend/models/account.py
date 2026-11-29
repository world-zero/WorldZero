import enum
from datetime import datetime
from typing import TYPE_CHECKING, List

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    UniqueConstraint,
    event,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base, string_enum
from models.mixins import CreatedAtMixin, TimestampMixin

if TYPE_CHECKING:
    from models.account_secret_faction import AccountSecretFaction
    from models.character import Character


class AccountStatus(enum.Enum):
    """Account lifecycle: playable, moderated, or ended by the player.

    ``deleted`` (one writer: ``services.account_deletion.delete_account``) gates
    like ``suspended``; it differs in that the row is blanked. ADR-0081.
    """

    active = "active"
    suspended = "suspended"
    deleted = "deleted"


class AuthProvider(enum.StrEnum):
    """Vocabulary of ``OAuthProvider.provider``.

    Not a Postgres enum: a new provider must stay "a handler + a row" (ADR-0041).
    The full column vocabulary, not what is wired: ``DISCORD`` has no handler
    (#1772); ``DEMO`` is only for seeded demo accounts.
    """

    GOOGLE = "google"
    DISCORD = "discord"
    DEV = "dev"
    DEMO = "demo"


class Account(TimestampMixin, Base):
    __tablename__ = "account"
    # Case-insensitive: two OAuth providers may report one mailbox in different case.
    __table_args__ = (
        Index("uq_account_email_lower", func.lower(text("email")), unique=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[AccountStatus] = mapped_column(
        string_enum(AccountStatus), nullable=False, default=AccountStatus.active
    )
    # The "last carried life". use_alter breaks the DDL cycle with character.account_id.
    active_character_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("character.id", use_alter=True, name="fk_account_active_character"),
        nullable=True,
    )
    # Eager: the sync predicates in services.albescent_reveal read it (ADR-0097).
    secret_faction_stamps: Mapped[List["AccountSecretFaction"]] = relationship(
        "AccountSecretFaction", lazy="selectin", cascade="all, delete-orphan"
    )

    # Per account (#1047). JSONB so a new event needs no migration: unset keys
    # default in code. Read only via `services.notification_prefs.resolve_prefs`.
    notification_prefs: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    # Viewer setting: show sensitive-marked media unblurred.
    show_sensitive_media: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    # The account's last first-time praxis seal (#3474); the daily cap reads it.
    last_praxis_posted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Disambiguates from the active_character_id FK path.
    characters: Mapped[List["Character"]] = relationship(
        "Character",
        back_populates="account",
        lazy="raise",
        foreign_keys="Character.account_id",
    )
    oauth_providers: Mapped[List["OAuthProvider"]] = relationship(
        "OAuthProvider", back_populates="account", lazy="raise"
    )


@event.listens_for(Account, "init")
def _start_with_no_stamps(target: Account, args: tuple, kwargs: dict) -> None:
    # A new Account's unloaded collection would lazy-load (sync IO) on first read.
    target.secret_faction_stamps = []


class OAuthProvider(TimestampMixin, Base):
    __tablename__ = "oauth_provider"

    # Sign-in uses scalar_one_or_none(); a duplicate from racing first logins
    # would break that account's login forever. Pair, as ids may collide across
    # providers.
    __table_args__ = (UniqueConstraint("provider", "provider_user_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("account.id"), nullable=False
    )
    # :class:`AuthProvider` values.
    provider: Mapped[str] = mapped_column(String, nullable=False)
    provider_user_id: Mapped[str] = mapped_column(String, nullable=False)
    # No `access_token` on purpose (#1374): an unused live credential is liability.

    account: Mapped["Account"] = relationship(
        "Account", back_populates="oauth_providers", lazy="raise"
    )


#: Retention of a deleted account's hashed OAuth identity (ADR-0081); lives here
#: so services.character can read it without importing account_deletion.
TOMBSTONE_RETENTION_DAYS = 90


class AccountTombstone(CreatedAtMixin, Base):
    """What survives the OAuth identity of a deleted account (ADR-0081).

    Keeps the provider and a salted SHA-256 of the id (keyed by SECRET_KEY):
    enough to recognise a returning person, not to identify them.
    ``created_at`` is the deletion time; retention is purged on access in
    ``services.account_deletion.resolve_account_tombstone`` (no job runner).
    """

    __tablename__ = "account_tombstone"

    # One tombstone per identity; ``delete_account`` clears an earlier row first.
    __table_args__ = (UniqueConstraint("provider", "provider_user_hash"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("account.id"), nullable=False
    )
    # :class:`AuthProvider` values.
    provider: Mapped[str] = mapped_column(String, nullable=False)
    #: 64 hex chars; see ``services.account_deletion.hash_provider_user_id``.
    provider_user_hash: Mapped[str] = mapped_column(String, nullable=False)
    # A moderator had banned a life of the account (ADR-0081). Survives sign-back-in
    # by the row staying, re-pointed at the new account, until it expires.
    mod_banned: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # The deleted account whose life was banned, once the tombstone is re-pointed at
    # the returning account: how a mod finds the carried ban from the old life.
    carried_from_account_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("account.id"), nullable=True
    )


# How a character's name shows to others (#4238). Same rule as
# ``services.standing.public_name``; a test pins the two together. A column so every
# ORM read of a Character carries it, with no session or Account load.
from sqlalchemy import case, select  # noqa: E402
from sqlalchemy.orm import column_property  # noqa: E402

from models.character import Character, CharacterStatus, NameState  # noqa: E402

_owner_status = (
    select(Account.status)
    .where(Account.id == Character.account_id)
    .correlate_except(Account)
    .scalar_subquery()
)
Character.name_state = column_property(
    case(
        (
            (Character.status != CharacterStatus.active)
            | (_owner_status == AccountStatus.deleted),
            NameState.absent.value,
        ),
        (_owner_status == AccountStatus.suspended, NameState.suspended.value),
        else_=NameState.ok.value,
    )
)

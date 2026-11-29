"""Assemble the /auth/me CurrentUser payload.

Every signed-in page load gates on this, so minimise queries (#1381): resolve
the era once. ``asyncio.gather`` would not help on one AsyncSession connection.
"""
from dataclasses import asdict

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from dependencies import account_grants
from game_config import CURRENT_ERA, EraConfig
from models.account import Account, OAuthProvider
from models.roles import Permission
from models.terms_acceptance import CURRENT_TERMS_VERSION, TermsAcceptance
from schemas.auth import CurrentUser
from services.albescent_reveal import is_albescent_glimpsed, is_albescent_revealed
from services.character import (
    AccountEligibility,
    build_character_out,
    list_era_invitations_for_character,
    load_account_eligibility,
    resolve_active_character,
)
from services.character_capabilities import compute_capabilities
from services.era import get_current_era_row_safe, load_era_stats
from services.population_dial import rules_revision
from services.vote import account_has_received_vote


async def build_current_user(
    account: Account,
    session: AsyncSession,
    era: EraConfig = CURRENT_ERA,
) -> CurrentUser:
    # None when unseeded: zero-stats / no-unlocks fallbacks.
    era_row = await get_current_era_row_safe(session)
    character = await resolve_active_character(account, session)

    char_out = None
    character_level: int | None = None
    level_jump_used_at_level: int | None = None
    if character:
        stats = None
        # #243: for the frontend InvitationWatcher.
        invitations: list[str] = []
        if era_row is not None:
            stats = await load_era_stats(character.id, era_row.id, session)
            invitations = await list_era_invitations_for_character(
                character.id, era_row.id, session
            )
        char_out = build_character_out(character, stats, invitations=invitations)
        character_level = stats.level if stats else 0
        level_jump_used_at_level = stats.level_jump_used_at_level if stats else None

    is_owner, permissions = await account_grants(account.id, session)
    is_admin = bool(permissions)

    # One FROM-less SELECT for both so /auth/me stays inside its query budget.
    # LIMIT 1: an account holds exactly one identity (ADR-0075).
    provider, has_accepted_terms = (
        await session.execute(
            select(
                select(OAuthProvider.provider)
                .where(OAuthProvider.account_id == account.id)
                .order_by(OAuthProvider.id)
                .limit(1)
                .scalar_subquery(),
                exists().where(
                    TermsAcceptance.account_id == account.id,
                    TermsAcceptance.version == CURRENT_TERMS_VERSION,
                ),
            )
        )
    ).one()

    eligibility = (
        await load_account_eligibility(account.id, era_row.id, session, era)
        if era_row is not None
        else AccountEligibility()
    )

    capabilities = compute_capabilities(
        character_level,
        is_admin,
        era,
        faction_slug=character.faction_slug if character else None,
        level_jump_used_at_level=level_jump_used_at_level,
        peak_level=character.peak_level if character else None,
        has_received_vote=await account_has_received_vote(account.id, session),
    )

    return CurrentUser(
        account_id=account.id,
        email=account.email,
        # Seeded accounts may have no OAuth row; see `AccountSection`.
        provider=provider or "",
        character=char_out,
        is_admin=is_admin,
        is_owner=is_owner,
        permissions=[p for p in Permission if p in permissions],
        has_accepted_terms=has_accepted_terms,
        show_sensitive_media=account.show_sensitive_media,
        can_create_additional_character=eligibility.can_create_additional_character,
        can_start_as_albescent=eligibility.can_start_as_albescent,
        character_creation_banned=eligibility.character_creation_banned,
        # Through the seam (#2400): admins see, but cannot join, Albescent.
        albescent_revealed=is_albescent_revealed(account, is_admin=is_admin, era=era),
        # The seam resolves reveal-implies-glimpse (#2770).
        albescent_glimpsed=is_albescent_glimpsed(account, is_admin=is_admin, era=era),
        second_character_level_required=era.second_character_level_required,
        albescent_level_required=era.secret_faction_join_level,
        vote_level_required=era.vote_level_required,
        era_name=era.name,
        era_id=era_row.id if era_row is not None else 0,
        rules_revision=await rules_revision(session),
        **asdict(capabilities),
    )

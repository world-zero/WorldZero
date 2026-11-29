import hmac
from datetime import datetime
from typing import Literal, Optional

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    UploadFile,
)
from pydantic import ConfigDict
from schemas.base import WireModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from services.population_dial import list_dials, set_dials

from config import settings
from db import get_db
from errors import ErrorCode, raise_coded
from dependencies import (
    account_permissions,
    get_current_character_optional,
    require_admin,
    require_owner,
    require_permission,
)
from models.account import Account
from models.character import Character, CharacterStatus
from models.roles import Permission
from models.praxis import ModerationStatus, Praxis, PraxisStatus, PraxisType
from models.task import TaskStatus
from schemas.admin import (
    AdminPermissionIn,
    PopulationDialOut,
    AdminRow,
    AdminTaskPatch,
    BanAction,
    BanActionOut,
    CarriedBanClearedOut,
    RemoveFlaggedIn,
    RemoveFlaggedOut,
    CharacterSummary,
    CliTokenResponse,
    EraOption,
    EraRollIn,
    EraPreflightOut,
    EraRollOut,
    FlaggedCommentOut,
    FlaggedPraxisOut,
    ModActionOut,
    ModActionPage,
    ModActorOut,
    ModerationAction,
    OverviewStats,
    SuspendAction,
    SuspendActionOut,
    TaskImportResult,
    TaskStatusAction,
    VoteRingOut,
)
from schemas.params import Id
from schemas.task import TaskOut
from schemas.praxis import (
    MediaItemOut,
    MediaSensitiveIn,
    PraxisCardOut,
    PraxisOut,
)
from schemas.comment import CommentModerationIn, CommentOut
from services.account_deletion import clear_carried_ban
from services.mod_log import list_mod_actions, list_mod_actors
from services.praxis import PraxisEraScope, list_praxes, moderate_praxis
from services.praxis_out import build_praxis_cards, build_praxis_out, crowned_praxis_ids
from services.comment import build_comment_out, list_flagged_comments, moderate_comment
from services.task import build_task_out, in_progress_counts_for_tasks
from services.admin_service import (
    admin_edit_task,
    set_media_sensitive,
    apply_ban,
    archive_message,
    authors_for_moderation,
    delete_unreferenced_task,
    completed_task_ids,
    task_ids_with_history,
    remove_flagged_praxes_by_author,
    find_admin_accounts,
    list_admins,
    revoke_admin,
    set_admin_permission,
    flags_for_comments,
    flags_for_praxes,
    game_overview,
    list_characters,
    list_contact_messages,
    list_pending_tasks_with_proposer,
    list_registered_eras,
    preflight_era_roll,
    roll_into_era,
    suspend_account,
    update_task_status,
)
from services.task_import import (
    TaskImportError,
    import_tasks_from_csv,
)
from services.auth import create_jwt
from services.vote_ring import get_vote_ring


router = APIRouter()


class ContactMessageOut(WireModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    message: str
    is_archived: bool = False
    created_at: datetime




@router.get("/overview", response_model=OverviewStats)
async def admin_overview(
    _: Account = Depends(require_admin),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> OverviewStats:
    return await game_overview(session)


@router.get("/messages", response_model=list[ContactMessageOut])
async def admin_list_messages(
    archived: bool = False,
    _: Account = Depends(require_permission(Permission.read_messages)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> list[ContactMessageOut]:
    messages = await list_contact_messages(session, archived=archived)
    return [ContactMessageOut.model_validate(message) for message in messages]


@router.patch("/messages/{message_id}/archive", response_model=ContactMessageOut)
async def admin_archive_message(
    message_id: Id,
    admin: Account = Depends(require_permission(Permission.read_messages)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> ContactMessageOut:
    message = await archive_message(message_id, session, actor_id=admin.id)
    return ContactMessageOut.model_validate(message)


@router.get("/mod-log", response_model=ModActionPage)
async def admin_mod_log(
    target_type: str | None = None,
    target_id: Optional[Id] = None,
    kind: Literal["reports", "tasks", "people", "rules"] | None = None,
    actor: Optional[Id] = None,
    q: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: Account = Depends(require_admin),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> ModActionPage:
    rows, total, counts = await list_mod_actions(
        session, offset, limit, target_type, target_id, kind, actor, q
    )
    return ModActionPage(
        items=[
            ModActionOut(
                id=action.id,
                actor_account_id=action.actor_account_id,
                actor_name=name,
                action=action.action,
                target_type=action.target_type,
                target_id=action.target_id,
                detail=action.detail,
                created_at=action.created_at,
                target_name=target_name,
                target_author=target_author,
            )
            for action, name, target_name, target_author in rows
        ],
        mods=[
            ModActorOut(account_id=a, name=n) for a, n in await list_mod_actors(session)
        ],
        counts=counts,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/accounts/{account_id}/vote-ring", response_model=VoteRingOut)
async def admin_vote_ring(
    account_id: Id,
    _: Account = Depends(require_permission(Permission.ban_suspend)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> VoteRingOut:
    return await get_vote_ring(account_id, session)


# Owner-only admin roster (#3258)


@router.get("/admins", response_model=list[AdminRow])
async def admin_list_admins(
    owner: Account = Depends(require_owner),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> list[AdminRow]:
    """Owner-only: every account holding admin, as its lowest-id character."""
    return await list_admins(session)


@router.put("/admins/{username}/permissions/{permission}", status_code=204)
async def admin_set_permission(
    username: str,
    permission: Permission,
    data: AdminPermissionIn,
    owner: Account = Depends(require_owner),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> None:
    """Owner-only: tick or untick one box; the first tick makes an admin."""
    await set_admin_permission(username, permission, data.on, owner.id, session)


@router.delete("/admins/{username}", status_code=204)
async def admin_revoke_admin(
    username: str,
    owner: Account = Depends(require_owner),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> None:
    """Owner-only: revoke admin. The owner's own role is refused."""
    await revoke_admin(username, owner.id, session)


@router.get("/characters", response_model=list[CharacterSummary])
async def admin_list_characters(
    faction: str | None = None,
    status: CharacterStatus | None = None,
    search: str | None = None,
    _: Account = Depends(require_permission(Permission.ban_suspend)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> list[CharacterSummary]:
    return await list_characters(session, faction=faction, status=status, search=search)




@router.post(
    "/accounts/{account_id}/suspend", response_model=SuspendActionOut, status_code=200
)
async def admin_suspend_account(
    account_id: Id,
    data: SuspendAction,
    admin: Account = Depends(require_permission(Permission.ban_suspend)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> SuspendActionOut:
    account = await suspend_account(
        account_id, data.suspended, session, actor_id=admin.id
    )
    return SuspendActionOut(account_id=account.id, status=account.status.value)




@router.post("/cli-token", response_model=CliTokenResponse)
async def admin_cli_token(
    x_admin_cli_secret: str = Header(..., alias="X-Admin-Cli-Secret"),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> CliTokenResponse:
    """Return a JWT for the first admin account when the CLI secret matches."""
    # One refusal for "unset" and "wrong" so probers can't tell which; this
    # header is the whole boundary for a 7-day admin JWT. compare_digest, not
    # `!=`, to avoid a timing leak; bytes because str raises on non-ASCII.
    if not settings.ADMIN_CLI_SECRET or not hmac.compare_digest(
        x_admin_cli_secret.encode(), settings.ADMIN_CLI_SECRET.encode()
    ):
        raise HTTPException(status_code=403, detail="Invalid CLI secret.")

    admins = await find_admin_accounts(session)
    if not admins:
        raise HTTPException(status_code=500, detail="No admin account found. Run seed first.")
    return CliTokenResponse(access_token=create_jwt(admins[0].id))




@router.get("/praxes", response_model=list[PraxisCardOut])
async def admin_list_praxes(
    task_id: Optional[Id] = None,
    character_id: Optional[Id] = None,
    member_id: Optional[Id] = None,
    type: Optional[PraxisType] = None,
    status: Optional[PraxisStatus] = None,
    moderation_status: Optional[ModerationStatus] = None,
    faction: Optional[list[str]] = Query(None),
    q: Optional[str] = None,
    era_scope: PraxisEraScope = PraxisEraScope.this_era,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    account: Account = Depends(require_permission(Permission.handle_reports)),
    session: AsyncSession = Depends(get_db, scope="function"),
    viewer: Optional[Character] = Depends(get_current_character_optional),
):
    """Find praxes, including hidden and in-progress ones (#3061)."""
    # Same service and payload as public `GET /praxes`, plus unlisted praxes.
    praxes = await list_praxes(
        session=session,
        task_id=task_id,
        character_id=character_id,
        member_id=member_id,
        praxis_type=type,
        status=status,
        moderation_status=moderation_status.value if moderation_status else None,
        faction=faction,
        search=q,
        era_scope=era_scope,
        viewer_id=viewer.id if viewer else None,
        viewer_account=account,
        viewer_is_admin=True,
        include_unlisted=True,
        limit=limit,
        offset=offset,
    )
    return await build_praxis_cards(praxes, session, viewer)


@router.get("/praxes/flagged", response_model=list[FlaggedPraxisOut])
async def admin_list_flagged_praxes(
    _: Account = Depends(require_permission(Permission.handle_reports)),
    session: AsyncSession = Depends(get_db, scope="function"),
    viewer: Optional[Character] = Depends(get_current_character_optional),
):
    """Return praxes with moderation_status == flagged, each with its flag rows (#237)."""
    # Docstrings here are published to `openapi.json`; rationale stays in comments.
    # Viewer-relative fields must be the moderator's character's (#1974).
    result = await session.execute(
        select(Praxis)
        .options(selectinload(Praxis.invites), selectinload(Praxis.media_items))
        .where(Praxis.moderation_status == ModerationStatus.flagged)
        .order_by(Praxis.created_at.desc())
    )
    praxis_list = result.scalars().all()
    # Task Crown (ADR-0028): one batch for the list, one scoring pass per author.
    crowned = await crowned_praxis_ids(
        {praxis.task_id for praxis in praxis_list}, session
    )
    flags_by_praxis = await flags_for_praxes(
        {praxis.id for praxis in praxis_list}, session
    )
    authors = await authors_for_moderation(
        {praxis.created_by_id for praxis in praxis_list}, session
    )
    return [
        FlaggedPraxisOut(
            **(
                await build_praxis_out(
                    praxis, session, viewer=viewer, crowned_ids=crowned
                )
            ).model_dump(),
            flags=flags_by_praxis.get(praxis.id, []),
            author_account_id=authors[praxis.created_by_id].account_id,
            author_username=authors[praxis.created_by_id].username,
            author_flagged_count=authors[praxis.created_by_id].flagged_count,
            author_status=authors[praxis.created_by_id].character_status,
            author_account_status=authors[praxis.created_by_id].account_status,
        )
        for praxis in praxis_list
    ]


@router.patch("/praxes/{praxis_id}/moderate", response_model=PraxisOut)
async def admin_moderate_praxis(
    praxis_id: Id,
    data: ModerationAction,
    admin: Account = Depends(require_permission(Permission.handle_reports)),
    session: AsyncSession = Depends(get_db, scope="function"),
    viewer: Optional[Character] = Depends(get_current_character_optional),
):
    """Rule on a praxis and return it as the moderator sees it."""
    # `usePraxisDetail.handleModerate` reuses this response, so viewer fields
    # must be the moderator's (#1974).
    praxis = await moderate_praxis(
        praxis_id, data.status, data.admin_note, session, actor_id=admin.id
    )
    return await build_praxis_out(praxis, session, viewer=viewer)


@router.patch("/media/{media_id}/sensitive", response_model=MediaItemOut)
async def admin_set_media_sensitive(
    media_id: Id,
    data: MediaSensitiveIn,
    admin: Account = Depends(require_permission(Permission.handle_reports)),
    session: AsyncSession = Depends(get_db, scope="function"),
):
    return await set_media_sensitive(
        media_id, data.sensitive, session, actor_id=admin.id
    )


@router.get("/comments/flagged", response_model=list[FlaggedCommentOut])
async def admin_list_flagged_comments(
    _: Account = Depends(require_permission(Permission.handle_reports)),
    session: AsyncSession = Depends(get_db, scope="function"),
):
    """Return comments with moderation_status == flagged, each with its flag rows (#237)."""
    comments = await list_flagged_comments(session)
    flags_by_comment = await flags_for_comments(
        {comment.id for comment in comments}, session
    )
    return [
        FlaggedCommentOut(
            **build_comment_out(comment).model_dump(),
            flags=flags_by_comment.get(comment.id, []),
        )
        for comment in comments
    ]


@router.patch("/comments/{comment_id}/moderate", response_model=CommentOut)
async def admin_moderate_comment(
    comment_id: Id,
    data: CommentModerationIn,
    admin: Account = Depends(require_permission(Permission.handle_reports)),
    session: AsyncSession = Depends(get_db, scope="function"),
):
    comment = await moderate_comment(
        comment_id, data.status, session, actor_id=admin.id, admin_note=data.admin_note
    )
    return build_comment_out(comment, reveal_note=True)


@router.patch("/tasks/{task_id}", response_model=TaskOut)
async def admin_patch_task(
    task_id: Id,
    data: AdminTaskPatch,
    admin: Account = Depends(require_permission(Permission.manage_tasks)),
    session: AsyncSession = Depends(get_db, scope="function"),
):
    task = await admin_edit_task(task_id, data, session, admin.id)
    return await build_task_out(task, session)


@router.put("/tasks/{task_id}/status", response_model=TaskOut)
async def admin_update_task_status(
    task_id: Id,
    data: TaskStatusAction,
    admin: Account = Depends(
        require_permission(
            Permission.manage_tasks,
            Permission.review_proposals,
            Permission.delete_import_tasks,
        )
    ),
    session: AsyncSession = Depends(get_db, scope="function"),
):
    new_status = TaskStatus(data.status)
    task = await update_task_status(
        task_id,
        new_status,
        session,
        actor_id=admin.id,
        held=await account_permissions(admin.id, session),
        backdoor_opens_at=data.backdoor_opens_at,
        backdoor_closes_at=data.backdoor_closes_at,
    )
    return await build_task_out(task, session)


@router.get("/tasks/completed", response_model=list[int])
async def list_completed_task_ids(
    _: Account = Depends(require_permission(Permission.manage_tasks)),
    session: AsyncSession = Depends(get_db, scope="function"),
):
    """Admin-only: ids of tasks a submitted praxis did (#4298)."""
    return await completed_task_ids(session)


@router.get("/tasks/with-history", response_model=list[int])
async def list_task_ids_with_history(
    _: Account = Depends(require_permission(Permission.delete_import_tasks)),
    session: AsyncSession = Depends(get_db, scope="function"),
):
    """Admin-only: ids of tasks with history, which Delete refuses (#3667).

    Seed-owned tasks are refused too, but separately (``seed_key``); not listed.
    """
    return await task_ids_with_history(session)


@router.delete("/tasks/{task_id}", status_code=204)
async def admin_delete_task(
    task_id: Id,
    admin: Account = Depends(require_permission(Permission.delete_import_tasks)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> None:
    """Soft-delete (status=deleted) a task nothing references; 409 if it has history."""
    await delete_unreferenced_task(task_id, admin.id, session)




class PendingTaskOut(TaskOut):
    created_by_name: str = ""
    # Admin-only (#1823); never on public ``TaskOut``.
    notes: str = ""


@router.get("/tasks/pending", response_model=list[PendingTaskOut])
async def list_pending_tasks(
    _: Account = Depends(require_permission(Permission.review_proposals)),
    session: AsyncSession = Depends(get_db, scope="function"),
):
    rows = await list_pending_tasks_with_proposer(session)
    # One grouped query (#1021). Real count, not 0: some factions may act on
    # pending tasks (era.allow_praxis_on_pending_task_factions).
    in_progress_counts = await in_progress_counts_for_tasks(
        [task.id for task, _ in rows], session
    )
    return [
        PendingTaskOut(
            id=task.id,
            title=task.title,
            description=task.description,
            point_value=task.point_value,
            level_required=task.level_required,
            status=task.status,
            task_type=task.task_type,
            created_by=task.created_by_id,
            primary_faction_slug=task.primary_faction_slug,
            metatask_faction_slug=task.metatask_faction_slug,
            created_at=task.created_at,
            in_progress_count=in_progress_counts.get(task.id, 0),
            created_by_name=display_name or "",
            notes=task.notes,
        )
        for task, display_name in rows
    ]


@router.post(
    "/accounts/{account_id}/clear-carried-ban",
    response_model=CarriedBanClearedOut,
    status_code=200,
)
async def clear_account_carried_ban(
    account_id: Id,
    admin: Account = Depends(require_permission(Permission.ban_suspend)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> CarriedBanClearedOut:
    await clear_carried_ban(account_id, admin.id, session)
    return CarriedBanClearedOut(account_id=account_id)


@router.post(
    "/characters/{character_id}/ban", response_model=BanActionOut, status_code=200
)
async def ban_character(
    character_id: Id,
    data: BanAction,
    admin: Account = Depends(require_permission(Permission.ban_suspend)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> BanActionOut:
    character = await session.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found.")
    await apply_ban(character, data.banned, session, actor_id=admin.id)
    return BanActionOut(character_id=character_id, banned=data.banned)


@router.post(
    "/characters/{character_id}/praxes/remove-flagged",
    response_model=RemoveFlaggedOut,
)
async def remove_flagged_praxes(
    character_id: Id,
    data: RemoveFlaggedIn | None = None,
    admin: Account = Depends(require_permission(Permission.handle_reports)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> RemoveFlaggedOut:
    if await session.get(Character, character_id) is None:
        raise_coded(
            404, ErrorCode.character_not_found, "Character not found."
        )
    return RemoveFlaggedOut(
        removed=await remove_flagged_praxes_by_author(
            character_id, session, actor_id=admin.id, note=data.note if data else None
        )
    )


@router.post("/tasks/import-csv", response_model=TaskImportResult, status_code=201)
async def admin_import_tasks_csv(
    file: UploadFile = File(...),
    admin: Account = Depends(require_permission(Permission.delete_import_tasks)),
    session: AsyncSession = Depends(get_db, scope="function"),
):
    """Admin-only: bulk-create tasks from an uploaded CSV (#1376).

    Atomic — either every row becomes a task or none does. Rejections come back
    as a 422 whose ``detail`` is one ``{row, msg}`` object per failing row, so the
    admin can fix the whole file in one pass. Nothing is added to the session
    before validation succeeds, and ``get_db`` rolls back on the raise besides.
    """
    try:
        outcome = await import_tasks_from_csv(await file.read(), admin, session)
    except TaskImportError as exc:
        raise HTTPException(
            status_code=422,
            detail=[{"row": error.row, "msg": error.msg} for error in exc.errors],
        )
    return TaskImportResult(
        created_count=outcome.created_count,
        created_titles=outcome.created_titles,
        warnings=outcome.warnings,
    )




@router.get("/eras", response_model=list[EraOption])
async def admin_list_eras(
    _: Account = Depends(require_permission(Permission.roll_era)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> list[EraOption]:
    """Admin-only: the eras a rollover may target, and which one is live.

    Which rulesets exist is a code fact; which one is **live** is a database one
    — the latest ``Era`` row (ADR-0091), which is also what ``PUT /eras/live``
    refuses against. Reading it from the process binding instead would let the
    selector offer an era the ``PUT`` then rejects, in the one state where the
    two can disagree.
    """
    return await list_registered_eras(session)


@router.get("/eras/{config_key}/preflight", response_model=EraPreflightOut)
async def admin_preflight_era_roll(
    config_key: str,
    _: Account = Depends(require_permission(Permission.roll_era)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> EraPreflightOut:
    """Admin-only: count what rolling into this era would do. Writes nothing."""
    return await preflight_era_roll(config_key, session)


@router.put("/eras/live", response_model=EraRollOut)
async def admin_roll_into_era(
    data: EraRollIn,
    admin: Account = Depends(require_permission(Permission.roll_era)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> EraRollOut:
    """Admin-only: end the live era and open the one named. **No undo.**

    Everyone's score, level, vote budget and faction reset per the incoming
    era's flags; every unresolved duel freezes into a permanent result (#824);
    the whole board retires; and the process starts playing by the new rules
    before this response is written.

    ``PUT`` rather than ``POST`` because the resource is "the live era" and this
    sets it — and unlike the append it wraps, the call itself settles: repeating
    it with the key that is now live is refused with **409
    ``ERA_ALREADY_LIVE``** rather than opening a second era, and two calls that
    overlap are serialized by an advisory lock, so the second one sees the first
    one's row and refuses on it. What is still not idempotent is rolling on:
    naming a *different* era opens another one every time, and the only thing
    between a mod and that is the confirmation on the admin page — the
    equivalent gate on ``scripts/era_reset.py`` is its ``--yes``.

    This route restores an entry point #1667 deleted, deliberately and on the
    other side of the argument that deleted it: ``PUT /admin/era/reset`` went
    because it was unreachable from any UI and re-instantiated the same era, so
    a destructive rollover sat behind any admin session for no gain. It comes
    back because #827 gives it the two things it lacked — a target to choose,
    and a mod control that chooses it.
    """
    return await roll_into_era(data.config_key, admin, session)


@router.get("/small-world", response_model=list[PopulationDialOut])
async def admin_get_small_world(
    _: Account = Depends(require_permission(Permission.small_world)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> list[PopulationDialOut]:
    """Admin-only: each population dial, its side, both values, who flipped it."""
    return [PopulationDialOut(**vars(state)) for state in await list_dials(session)]


@router.put("/small-world", response_model=list[PopulationDialOut])
async def admin_set_small_world(
    data: dict[str, Literal["small", "full"]] = Body(..., min_length=1),
    admin: Account = Depends(require_permission(Permission.small_world)),
    session: AsyncSession = Depends(get_db, scope="function"),
) -> list[PopulationDialOut]:
    """Admin-only: set the named dials to a side; unchanged dials write nothing."""
    await set_dials(data, admin.id, session)
    return [PopulationDialOut(**vars(state)) for state in await list_dials(session)]

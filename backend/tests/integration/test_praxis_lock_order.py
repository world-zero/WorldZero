"""Per-praxis and per-character locks on the membership paths (#3682, #3655).

Seam: the advisory locks the paths take, probed from a second connection with
``pg_try_advisory_xact_lock`` (the suite shares one transaction, so Postgres
never blocks here; the key and the holding are what is asserted).
"""
import io
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import delete, event, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from game_config import CURRENT_ERA
from models.character import Character
from models.character_stats import CharacterStats
from models.praxis import Praxis, PraxisInvite, PraxisMember, PraxisStatus, PraxisType
from models.task import Task
from services import collab_consensus, google_photos
from services import praxis as praxis_service
from services.character_stats import _STATS_LOCK_NAMESPACE
from services.collab_consensus import _PRAXIS_LOCK_NAMESPACE
from services.praxis import _SIGNUP_LOCK_NAMESPACE, PraxisSort
from tests.integration.factories import make_character, make_duel, make_solo_praxis

_PROBE = text("SELECT pg_try_advisory_xact_lock(:namespace, :key)")


async def _is_held(db_connection, namespace: int, key: int) -> bool:
    async with db_connection.engine.connect() as other:
        return not await other.scalar(_PROBE, {"namespace": namespace, "key": key})


async def _invite(client, praxis_id, headers, invitee_id) -> int:
    response = await client.post(
        f"/praxes/{praxis_id}/invite", json={"invitee_id": invitee_id}, headers=headers
    )
    assert response.status_code in (200, 201), response.text
    return response.json()["id"]


async def _collab(client, task, creator_headers, member_headers, member_id) -> int:
    created = await client.post(
        "/praxes",
        json={"task_id": task.id, "type": "collab", "title": "Locks"},
        headers=creator_headers,
    )
    assert created.status_code == 201, created.text
    praxis_id = created.json()["id"]
    invite = await _invite(client, praxis_id, creator_headers, member_id)
    accept = await client.post(
        f"/praxes/{praxis_id}/invite/{invite}/respond",
        json={"accept": True},
        headers=member_headers,
    )
    assert accept.status_code == 200, accept.text
    return praxis_id


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path", ["leave", "kick", "change-type", "submit", "delete", "invite"]
)
async def test_each_membership_path_holds_the_praxis_lock(
    path,
    client: AsyncClient,
    db_session: AsyncSession,
    character: Character,
    character2: Character,
    character3: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
    db_connection,
):
    # Seeded, not built through an accept: respond_to_invite takes the lock itself,
    # which would hold it for every path below and hide a missing one.
    praxis = await make_solo_praxis(
        db_session,
        active_task,
        character2,
        status=PraxisStatus.in_progress,
        proof=False,
    )
    praxis.type = PraxisType.collab
    db_session.add(PraxisMember(praxis_id=praxis.id, character_id=character.id))
    await db_session.flush()
    praxis_id, member_id, invitee_id = praxis.id, character.id, character3.id
    db_session.expire_all()
    url = f"/praxes/{praxis_id}"
    request = {
        "leave": lambda: client.post(f"{url}/leave", headers=auth_headers),
        "kick": lambda: client.post(
            f"{url}/kick/{member_id}", headers=auth_headers2
        ),
        "change-type": lambda: client.post(
            f"{url}/change-type", json={"type": "solo"}, headers=auth_headers2
        ),
        "submit": lambda: client.post(f"{url}/submit", headers=auth_headers2),
        "delete": lambda: client.delete(url, headers=auth_headers2),
        "invite": lambda: client.post(
            f"{url}/invite", json={"invitee_id": invitee_id}, headers=auth_headers2
        ),
    }[path]
    await request()  # submit refuses for want of proof; the lock comes first

    assert await _is_held(db_connection, _PRAXIS_LOCK_NAMESPACE, praxis_id)
    assert not await _is_held(db_connection, _PRAXIS_LOCK_NAMESPACE, praxis_id + 1000)


@pytest.mark.asyncio
async def test_invite_accept_holds_signup_and_praxis_locks_and_decline_neither(
    client: AsyncClient,
    character: Character,
    character2: Character,
    character3: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
    auth_headers3: dict,
    db_connection,
):
    praxis_id = await _collab(
        client, active_task, auth_headers2, auth_headers, character.id
    )
    invite_id = await _invite(client, praxis_id, auth_headers2, character3.id)

    decline = await client.post(
        f"/praxes/{praxis_id}/invite/{invite_id}/respond",
        json={"accept": False},
        headers=auth_headers3,
    )
    assert decline.status_code == 200, decline.text
    assert not await _is_held(db_connection, _SIGNUP_LOCK_NAMESPACE, character3.id)

    invite_id = await _invite(client, praxis_id, auth_headers2, character3.id)
    accept = await client.post(
        f"/praxes/{praxis_id}/invite/{invite_id}/respond",
        json={"accept": True},
        headers=auth_headers3,
    )
    assert accept.status_code == 200, accept.text
    assert await _is_held(db_connection, _SIGNUP_LOCK_NAMESPACE, character3.id)
    assert await _is_held(db_connection, _PRAXIS_LOCK_NAMESPACE, praxis_id)


@pytest.mark.asyncio
async def test_a_deleted_invite_is_a_404_not_a_500(
    client: AsyncClient,
    monkeypatch,
    character: Character,
    character2: Character,
    character3: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
    auth_headers3: dict,
):
    """The rival (kick, switch to solo) deletes the invite while we wait on the lock."""
    praxis_id = await _collab(
        client, active_task, auth_headers2, auth_headers, character.id
    )
    invite_id = await _invite(client, praxis_id, auth_headers2, character3.id)

    real_lock = praxis_service._lock_praxis

    async def rival_wins_first(pid, session):
        await real_lock(pid, session)
        await session.execute(delete(PraxisInvite).where(PraxisInvite.id == invite_id))

    monkeypatch.setattr(praxis_service, "_lock_praxis", rival_wins_first)
    response = await client.post(
        f"/praxes/{praxis_id}/invite/{invite_id}/respond",
        json={"accept": True},
        headers=auth_headers3,
    )
    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Invite not found."


@pytest.mark.asyncio
async def test_invite_accept_refuses_a_task_the_character_is_already_active_on(
    client: AsyncClient,
    character: Character,
    character2: Character,
    character3: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
    auth_headers3: dict,
):
    praxis_id = await _collab(
        client, active_task, auth_headers2, auth_headers, character.id
    )
    invite_id = await _invite(client, praxis_id, auth_headers2, character3.id)
    own = await client.post(
        "/praxes",
        json={"task_id": active_task.id, "type": "solo", "title": "Mine"},
        headers=auth_headers3,
    )
    assert own.status_code == 201, own.text

    response = await client.post(
        f"/praxes/{praxis_id}/invite/{invite_id}/respond",
        json={"accept": True},
        headers=auth_headers3,
    )
    assert response.status_code == 409, response.text


@pytest.mark.asyncio
async def test_a_lapsed_window_seal_takes_the_praxis_lock_but_a_plain_read_does_not(
    monkeypatch,
    client: AsyncClient,
    character: Character,
    character2: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
    db_session: AsyncSession,
):
    praxis_id = await _collab(
        client, active_task, auth_headers2, auth_headers, character.id
    )
    now = datetime.now(timezone.utc)
    await db_session.execute(
        update(Praxis)
        .where(Praxis.id == praxis_id)
        .values(status=PraxisStatus.pending, submit_proposed_at=now)
    )
    praxis = await db_session.scalar(
        select(Praxis)
        .where(Praxis.id == praxis_id)
        .execution_options(populate_existing=True)
    )
    locked: list[int] = []
    real_lock = collab_consensus._lock_praxis

    async def spy(pid, session):
        locked.append(pid)
        await real_lock(pid, session)

    monkeypatch.setattr(collab_consensus, "_lock_praxis", spy)

    await collab_consensus.settle_if_window_lapsed(praxis, db_session, CURRENT_ERA)
    assert locked == []

    lapsed = now - timedelta(days=CURRENT_ERA.collab_auto_submit_days + 1)
    await db_session.execute(
        update(Praxis).where(Praxis.id == praxis_id).values(submit_proposed_at=lapsed)
    )
    await db_session.refresh(praxis)
    await collab_consensus.settle_if_window_lapsed(praxis, db_session, CURRENT_ERA)
    assert locked == [praxis_id]


@pytest.mark.asyncio
@pytest.mark.parametrize("accept", [True, False])
async def test_duel_accept_holds_the_signup_lock_and_decline_does_not(
    accept,
    client: AsyncClient,
    character: Character,
    character2: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
    db_session: AsyncSession,
    db_connection,
):
    stats = await db_session.scalar(
        select(CharacterStats).where(CharacterStats.character_id == character.id)
    )
    stats.level = 2
    await db_session.commit()

    side = await client.post(
        "/praxes",
        json={"task_id": active_task.id, "type": "solo", "title": "Duel"},
        headers=auth_headers2,
    )
    assert side.status_code == 201, side.text
    issued = await client.post(
        "/duels/challenge",
        json={
            "challenger_praxis_id": side.json()["id"],
            "opponent_character_id": character.id,
        },
        headers=auth_headers2,
    )
    assert issued.status_code == 201, issued.text

    response = await client.post(
        f"/duels/{issued.json()['id']}/respond",
        json={"accept": accept},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert await _is_held(db_connection, _SIGNUP_LOCK_NAMESPACE, character.id) is accept


def _stats_lock_spy(db_connection) -> list[int]:
    """Character ids in the order the stats lock is taken."""
    taken: list[int] = []

    @event.listens_for(db_connection.sync_connection, "before_cursor_execute")
    def record(conn, cursor, statement, parameters, context, executemany):
        locking = "pg_advisory_xact_lock" in statement
        if locking and parameters[0] == _STATS_LOCK_NAMESPACE:
            taken.append(parameters[1])

    return taken


@pytest.mark.asyncio
@pytest.mark.parametrize("sort", [PraxisSort.newest, PraxisSort.oldest])
async def test_list_praxes_settles_in_ascending_id_whatever_the_sort(
    sort, db_session: AsyncSession, character: Character, character2: Character,
    active_task: Task, monkeypatch,
):
    first = await make_solo_praxis(db_session, active_task, character, title="a")
    second = await make_solo_praxis(db_session, active_task, character2, title="b")
    seen: list[int] = []

    async def spy(praxis, session, era):
        seen.append(praxis.id)

    monkeypatch.setattr(collab_consensus, "settle_if_window_lapsed", spy)
    await praxis_service.list_praxes(db_session, sort=sort)

    assert seen == sorted([first.id, second.id])


@pytest.mark.asyncio
async def test_leave_takes_leaver_and_survivor_stats_locks_ascending(
    client: AsyncClient, character: Character, character2: Character,
    active_task: Task, auth_headers: dict, auth_headers2: dict, db_connection,
):
    """The leaver has the lower id and survivors are recalculated by the seal."""
    assert character.id < character2.id
    praxis_id = await _collab(
        client, active_task, auth_headers2, auth_headers, character.id
    )
    await client.post(f"/praxes/{praxis_id}/submit", headers=auth_headers2)
    taken = _stats_lock_spy(db_connection)

    left = await client.post(f"/praxes/{praxis_id}/leave", headers=auth_headers)
    assert left.status_code == 200, left.text

    assert taken[:2] == [character.id, character2.id]


@pytest.mark.asyncio
async def test_leave_locks_duel_opponents_in_the_same_ascending_pass(
    db_session: AsyncSession, db_connection, era, character: Character
):
    """The opponent's id sorts between the survivor's and the leaver's."""
    duel, survivor, opponent = await make_duel(db_session, era, label="lv")
    leaver = await make_character(db_session, era, username="lvleaver")
    praxis = await db_session.get(Praxis, duel.challenger_praxis_id)
    praxis.type = PraxisType.collab
    db_session.add(PraxisMember(praxis_id=praxis.id, character_id=leaver.id))
    await db_session.flush()
    ids = [survivor.id, opponent.id, leaver.id]
    praxis_id = praxis.id
    assert ids == sorted(ids)
    db_session.expire_all()
    taken = _stats_lock_spy(db_connection)

    await praxis_service.leave_praxis(praxis_id, ids[2], db_session)

    assert taken[:3] == ids
    assert sorted(set(taken), key=taken.index) == sorted(set(taken))


def _jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (1, 2, 3)).save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    ["delete-media", "unsubmit", "cancel-invite", "done", "upload", "batch", "google"],
)
async def test_each_praxis_mutation_path_holds_the_praxis_lock(
    path,
    monkeypatch,
    client: AsyncClient,
    character: Character,
    character2: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
    db_connection,
    db_session: AsyncSession,
    era,
):
    """#3994: each writer serialises with ``submit_praxis``; a refusal still locks."""
    # No accept here: an accept's own lock would stay held in the shared transaction.
    created = await client.post(
        "/praxes",
        json={"task_id": active_task.id, "type": "collab", "title": "Locks"},
        headers=auth_headers2,
    )
    assert created.status_code == 201, created.text
    praxis_id = created.json()["id"]
    url = f"/praxes/{praxis_id}"
    media = {"file": ("a.jpg", _jpeg(), "image/jpeg")}
    if path == "cancel-invite":
        stranger = await make_character(
            db_session, era, username="locksbystander"
        )
        invite_id = await _invite(client, praxis_id, auth_headers2, stranger.id)
    if path == "google":
        async def _account(account_id, session):
            return "sub"

        async def _ingest(**kwargs):
            return []

        monkeypatch.setattr(google_photos, "require_google_account", _account)
        monkeypatch.setattr(google_photos, "ingest_picked_media", _ingest)
    request = {
        "delete-media": lambda: client.delete(
            f"{url}/media/1", headers=auth_headers2
        ),
        "unsubmit": lambda: client.post(f"{url}/unsubmit", headers=auth_headers2),
        "cancel-invite": lambda: client.delete(
            f"{url}/invite/{invite_id}", headers=auth_headers2
        ),
        "done": lambda: client.post(
            f"{url}/done", json={"is_done": True}, headers=auth_headers2
        ),
        "upload": lambda: client.post(
            f"{url}/media", files=media, headers=auth_headers2
        ),
        "batch": lambda: client.post(
            f"{url}/media/batch",
            files=[("files", media["file"])],
            headers=auth_headers2,
        ),
        "google": lambda: client.post(
            f"{url}/media/google-photos",
            json={"session_id": "s"},
            headers=auth_headers2,
        ),
    }[path]
    await request()

    assert await _is_held(db_connection, _PRAXIS_LOCK_NAMESPACE, praxis_id)
    assert not await _is_held(db_connection, _PRAXIS_LOCK_NAMESPACE, praxis_id + 1000)

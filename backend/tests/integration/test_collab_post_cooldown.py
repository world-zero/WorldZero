"""#3652: the proposer of a collab pays its post cooldown, on every seal path."""
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from game_config import CURRENT_ERA
from models.account import Account
from models.character import Character
from models.praxis import Praxis, PraxisStatus
from models.task import Task
from tests.integration.factories import attach_proof

pytestmark = pytest.mark.asyncio


async def _collab(
    client: AsyncClient,
    db_session: AsyncSession,
    task: Task,
    proposer_headers: dict,
    invitees: list[tuple[int, dict]],
) -> int:
    created = await client.post(
        "/praxes",
        json={"task_id": task.id, "type": "collab", "title": "t"},
        headers=proposer_headers,
    )
    assert created.status_code == 201, created.text
    praxis_id = created.json()["id"]
    for invitee_id, invitee_headers in invitees:
        invite = await client.post(
            f"/praxes/{praxis_id}/invite",
            json={"invitee_id": invitee_id},
            headers=proposer_headers,
        )
        accepted = await client.post(
            f"/praxes/{praxis_id}/invite/{invite.json()['id']}/respond",
            json={"accept": True},
            headers=invitee_headers,
        )
        assert accepted.status_code == 200
    await attach_proof(db_session, await db_session.get(Praxis, praxis_id))
    await db_session.commit()
    return praxis_id


async def test_seal_charges_the_proposer_not_the_invitee(
    client: AsyncClient,
    db_session: AsyncSession,
    account: Account,
    account2: Account,
    character: Character,
    character2: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
):
    object.__setattr__(CURRENT_ERA, "praxis_post_cooldown_hours", 24)
    praxis_id = await _collab(
        client, db_session, active_task, auth_headers2, [(character.id, auth_headers)]
    )
    url = f"/praxes/{praxis_id}/submit"
    assert (await client.post(url, headers=auth_headers2)).status_code == 200
    sealed = await client.post(url, headers=auth_headers)
    assert sealed.json()["status"] == "submitted"

    await db_session.refresh(account)
    await db_session.refresh(account2)
    assert account2.last_praxis_posted_at is not None
    assert account.last_praxis_posted_at is None


async def test_leave_seal_charges_the_proposer(
    client: AsyncClient,
    db_session: AsyncSession,
    account2: Account,
    character: Character,
    character2: Character,
    character3: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
    auth_headers3: dict,
):
    object.__setattr__(CURRENT_ERA, "praxis_post_cooldown_hours", 24)
    praxis_id = await _collab(
        client,
        db_session,
        active_task,
        auth_headers2,
        [(character.id, auth_headers), (character3.id, auth_headers3)],
    )
    url = f"/praxes/{praxis_id}/submit"
    await client.post(url, headers=auth_headers2)
    await client.post(url, headers=auth_headers)
    left = await client.post(f"/praxes/{praxis_id}/leave", headers=auth_headers3)
    assert left.status_code == 200

    praxis = await db_session.get(Praxis, praxis_id)
    await db_session.refresh(praxis)
    assert praxis.status == PraxisStatus.submitted
    await db_session.refresh(account2)
    assert account2.last_praxis_posted_at is not None


async def test_resubmit_timeout_seal_does_not_charge_again(
    client: AsyncClient,
    db_session: AsyncSession,
    account2: Account,
    character: Character,
    character2: Character,
    active_task: Task,
    auth_headers: dict,
    auth_headers2: dict,
):
    object.__setattr__(CURRENT_ERA, "praxis_post_cooldown_hours", 24)
    praxis_id = await _collab(
        client, db_session, active_task, auth_headers2, [(character.id, auth_headers)]
    )
    url = f"/praxes/{praxis_id}/submit"
    await client.post(url, headers=auth_headers2)
    await client.post(url, headers=auth_headers)
    await db_session.refresh(account2)
    first_charge = account2.last_praxis_posted_at
    assert first_charge is not None

    reopened = await client.post(f"/praxes/{praxis_id}/unsubmit", headers=auth_headers)
    assert reopened.status_code == 200, reopened.text
    assert (await client.post(url, headers=auth_headers2)).json()["status"] == "pending"

    praxis = await db_session.get(Praxis, praxis_id)
    praxis.submit_proposed_at = datetime.now(timezone.utc) - timedelta(days=60)
    await db_session.commit()
    sealed = await client.get(f"/praxes/{praxis_id}", headers=auth_headers2)
    assert sealed.json()["status"] == "submitted"

    await db_session.refresh(account2)
    assert account2.last_praxis_posted_at == first_charge

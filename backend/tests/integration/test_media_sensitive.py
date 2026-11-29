"""Sensitive (blurred) media: poster flag, mod flag, viewer preference (#4320)."""

import io

import pytest
from PIL import Image
from sqlalchemy import select

from models.mod_action import ModAction
from models.praxis import MediaItem, MediaType, ModerationStatus
from tests.integration.factories import make_admin


def _file(name="a.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buffer, format="PNG")
    return (name, buffer.getvalue(), "image/png")


async def _item(db_session, praxis) -> MediaItem:
    item = MediaItem(praxis_id=praxis.id, type=MediaType.image, file_path="x.png")
    db_session.add(item)
    await db_session.commit()
    return item


@pytest.mark.asyncio
@pytest.mark.parametrize("flag,expected", [(None, False), ("true", True)])
async def test_single_upload_flag(
    client, character, praxis_solo, auth_headers, media_root, flag, expected
):
    data = {} if flag is None else {"sensitive": flag}
    r = await client.post(
        f"/praxes/{praxis_solo.id}/media",
        files={"file": _file()}, data=data, headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    assert r.json()["sensitive"] is expected


@pytest.mark.asyncio
@pytest.mark.parametrize("flag,expected", [(None, False), ("true", True)])
async def test_batch_upload_flag(
    client, character, praxis_solo, auth_headers, media_root, flag, expected
):
    data = {} if flag is None else {"sensitive": flag}
    r = await client.post(
        f"/praxes/{praxis_solo.id}/media/batch",
        files=[("files", _file("a.png")), ("files", _file("b.png"))],
        data=data, headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    assert [x["media_item"]["sensitive"] for x in r.json()] == [expected] * 2


@pytest.mark.asyncio
async def test_poster_toggle_and_refusals(
    client, db_session, character, character2, praxis_solo, auth_headers, auth_headers2
):
    item = await _item(db_session, praxis_solo)
    url = f"/praxes/{praxis_solo.id}/media/{item.id}"

    r = await client.patch(url, json={"sensitive": True}, headers=auth_headers)
    assert r.status_code == 200 and r.json()["sensitive"] is True

    other = await client.patch(url, json={"sensitive": False}, headers=auth_headers2)
    assert other.status_code in (403, 404)

    praxis_solo.moderation_status = ModerationStatus.flagged
    await db_session.commit()
    r = await client.patch(url, json={"sensitive": False}, headers=auth_headers)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "UNDER_REVIEW"
    await db_session.refresh(item)
    assert item.sensitive is True


@pytest.mark.asyncio
async def test_mod_sets_clears_and_audits(
    client, db_session, account, account2, character, praxis_solo,
    auth_headers, auth_headers2,
):
    item = await _item(db_session, praxis_solo)
    url = f"/admin/media/{item.id}/sensitive"

    denied = await client.patch(url, json={"sensitive": True}, headers=auth_headers2)
    assert denied.status_code == 403

    await make_admin(db_session, account)
    for value, action in ((True, "media_sensitive"), (False, "media_unsensitive")):
        r = await client.patch(url, json={"sensitive": value}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["sensitive"] is value
        row = (await db_session.scalars(
            select(ModAction).where(ModAction.action == action)
        )).one()
        assert (row.target_type, row.target_id, row.actor_account_id) == (
            "praxis", praxis_solo.id, account.id,
        )
    missing = await client.patch(
        "/admin/media/999999/sensitive", json={"sensitive": True}, headers=auth_headers
    )
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_show_sensitive_media_pref(client, account, character, auth_headers):
    me = await client.get("/auth/me", headers=auth_headers)
    assert me.json()["show_sensitive_media"] is False
    r = await client.put(
        "/me/media-prefs", json={"show_sensitive_media": True}, headers=auth_headers
    )
    assert r.status_code == 200 and r.json() == {"show_sensitive_media": True}
    me = await client.get("/auth/me", headers=auth_headers)
    assert me.json()["show_sensitive_media"] is True


@pytest.mark.asyncio
async def test_nsfw_flag_does_not_blur(
    client, db_session, character, character2, praxis_solo, auth_headers2
):
    item = await _item(db_session, praxis_solo)
    r = await client.post(
        f"/praxes/{praxis_solo.id}/flag", json={"reason": "nsfw"}, headers=auth_headers2
    )
    assert r.status_code in (200, 201), r.text
    await db_session.refresh(item)
    assert item.sensitive is False


@pytest.mark.asyncio
async def test_single_upload_display_order_out_of_range_is_422(
    client, character, praxis_solo, auth_headers, media_root
):
    r = await client.post(
        f"/praxes/{praxis_solo.id}/media",
        files={"file": _file()}, data={"display_order": str(2**31)},
        headers=auth_headers,
    )
    assert r.status_code == 422, r.text

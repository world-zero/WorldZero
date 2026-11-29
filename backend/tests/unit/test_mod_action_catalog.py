"""Every ModActionKind / ModTargetType has the admin catalog wording it renders."""
import json
from pathlib import Path

from models.mod_action import ModActionKind, ModTargetType

ADMIN_JSON = Path(__file__).resolve().parents[3] / "frontend/src/locales/en/admin.json"
ADMIN = json.loads(ADMIN_JSON.read_text(encoding="utf-8"))["console"]["modlog"]


def test_every_action_has_a_did_key():
    assert [a for a in ModActionKind if a not in ADMIN["did"]] == []


def test_every_target_has_a_to_key():
    # "message" rows fall back to the target's name (ModLogTab defaultValue).
    assert [t for t in ModTargetType if t not in ADMIN["to"] and t != "message"] == []


def test_log_mod_action_rejects_unknown_values():
    import asyncio

    import pytest

    from services.mod_log import log_mod_action

    for action, target in (("nope", "task"), ("ban", "nope")):
        with pytest.raises(ValueError):
            asyncio.run(log_mod_action(None, 1, action, target, 1))

from __future__ import annotations

from mlc_backend.models import Platform
from mlc_backend.protocol import ActionType
from mlc_backend.services.cooldown_manager import CooldownManager
from tests.conftest import make_event


def test_global_and_per_user_cooldowns_are_independent() -> None:
    now = [100.0]
    cooldowns = CooldownManager(global_seconds=2, per_user_seconds=5, clock=lambda: now[0])
    first = make_event(platform=Platform.YOUTUBE, user_id="a")
    second = make_event(platform=Platform.YOUTUBE, user_id="b")
    assert cooldowns.acquire(first, ActionType.SPAWN_MOB) == (True, None)
    assert cooldowns.acquire(second, ActionType.SPAWN_MOB) == (False, "global_cooldown")
    now[0] += 2
    assert cooldowns.acquire(second, ActionType.SPAWN_MOB) == (True, None)
    now[0] += 2
    assert cooldowns.acquire(first, ActionType.SPAWN_MOB) == (False, "user_cooldown")
    now[0] += 1
    assert cooldowns.acquire(first, ActionType.SPAWN_MOB) == (True, None)


from __future__ import annotations

import time
from collections.abc import Callable

from mlc_backend.models import NormalizedEvent
from mlc_backend.protocol import ActionType


class CooldownManager:
    def __init__(
        self,
        global_seconds: float,
        per_user_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._global_seconds = global_seconds
        self._per_user_seconds = per_user_seconds
        self._clock = clock
        self._global_last: dict[ActionType, float] = {}
        self._user_last: dict[tuple[str, str, ActionType], float] = {}

    def acquire(self, event: NormalizedEvent, action_type: ActionType) -> tuple[bool, str | None]:
        now = self._clock()
        user_key = (event.platform.value, event.actor.platform_user_id, action_type)
        if now - self._global_last.get(action_type, float("-inf")) < self._global_seconds:
            return False, "global_cooldown"
        if now - self._user_last.get(user_key, float("-inf")) < self._per_user_seconds:
            return False, "user_cooldown"
        self._global_last[action_type] = now
        self._user_last[user_key] = now
        return True, None


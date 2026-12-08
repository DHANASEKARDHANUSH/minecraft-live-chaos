from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable
from uuid import UUID


class DeduplicationService:
    def __init__(
        self,
        ttl_seconds: float = 900,
        capacity: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._capacity = capacity
        self._clock = clock
        self._seen: OrderedDict[UUID, float] = OrderedDict()

    def mark_if_new(self, event_id: UUID) -> bool:
        now = self._clock()
        self._remove_expired(now)
        expiry = self._seen.get(event_id)
        if expiry is not None and expiry > now:
            return False
        self._seen[event_id] = now + self._ttl
        self._seen.move_to_end(event_id)
        while len(self._seen) > self._capacity:
            self._seen.popitem(last=False)
        return True

    def __len__(self) -> int:
        self._remove_expired(self._clock())
        return len(self._seen)

    def _remove_expired(self, now: float) -> None:
        while self._seen:
            _, expiry = next(iter(self._seen.items()))
            if expiry > now:
                break
            self._seen.popitem(last=False)


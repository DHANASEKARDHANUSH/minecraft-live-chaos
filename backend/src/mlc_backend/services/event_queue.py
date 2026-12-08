from __future__ import annotations

import asyncio
import heapq
import time
from dataclasses import dataclass
from enum import StrEnum
from typing import Callable

from mlc_backend.models import NormalizedEvent, QueueStats


class QueuePutResult(StrEnum):
    ACCEPTED = "accepted"
    DROPPED_FULL = "dropped_full"
    DROPPED_LOW_PRIORITY = "dropped_low_priority"


@dataclass(order=True, slots=True)
class _QueuedEvent:
    sort_priority: int
    sequence: int
    expires_at: float
    event: NormalizedEvent


class BoundedPriorityEventQueue:
    """Higher event.priority values are delivered first; expired events never leave the queue."""

    def __init__(self, capacity: int, event_ttl_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        if capacity < 1 or event_ttl_seconds <= 0:
            raise ValueError("capacity and event TTL must be positive")
        self._capacity = capacity
        self._ttl = event_ttl_seconds
        self._clock = clock
        self._items: list[_QueuedEvent] = []
        self._condition = asyncio.Condition()
        self._sequence = 0
        self.accepted = 0
        self.dropped_full = 0
        self.dropped_low_priority = 0
        self.expired = 0

    async def put(self, event: NormalizedEvent) -> QueuePutResult:
        async with self._condition:
            self._purge_expired()
            self._sequence += 1
            item = _QueuedEvent(-event.priority, self._sequence, self._clock() + self._ttl, event)
            if len(self._items) >= self._capacity:
                lowest_index = max(range(len(self._items)), key=lambda index: (self._items[index].sort_priority, -self._items[index].sequence))
                lowest = self._items[lowest_index]
                if event.priority <= -lowest.sort_priority:
                    self.dropped_low_priority += 1
                    return QueuePutResult.DROPPED_LOW_PRIORITY
                self._items[lowest_index] = self._items[-1]
                self._items.pop()
                heapq.heapify(self._items)
                self.dropped_full += 1
            heapq.heappush(self._items, item)
            self.accepted += 1
            self._condition.notify(1)
            return QueuePutResult.ACCEPTED

    async def get(self) -> NormalizedEvent:
        async with self._condition:
            while True:
                self._purge_expired()
                if self._items:
                    item = heapq.heappop(self._items)
                    if item.expires_at <= self._clock():
                        self.expired += 1
                        continue
                    return item.event
                await self._condition.wait()

    async def stats(self) -> QueueStats:
        async with self._condition:
            self._purge_expired()
            return QueueStats(
                size=len(self._items),
                capacity=self._capacity,
                accepted=self.accepted,
                dropped_full=self.dropped_full,
                dropped_low_priority=self.dropped_low_priority,
                expired=self.expired,
            )

    async def __len_async__(self) -> int:
        async with self._condition:
            self._purge_expired()
            return len(self._items)

    def _purge_expired(self) -> None:
        now = self._clock()
        alive = [item for item in self._items if item.expires_at > now]
        self.expired += len(self._items) - len(alive)
        if len(alive) != len(self._items):
            self._items = alive
            heapq.heapify(self._items)


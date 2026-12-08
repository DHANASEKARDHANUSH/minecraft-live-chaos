from __future__ import annotations

import pytest

from mlc_backend.services.event_queue import BoundedPriorityEventQueue, QueuePutResult
from tests.conftest import make_event


@pytest.mark.asyncio
async def test_delivers_highest_priority_first() -> None:
    queue = BoundedPriorityEventQueue(capacity=4, event_ttl_seconds=30)
    low = make_event(priority=10)
    high = make_event(priority=50)
    await queue.put(low)
    await queue.put(high)
    assert (await queue.get()).event_id == high.event_id
    assert (await queue.get()).event_id == low.event_id


@pytest.mark.asyncio
async def test_full_queue_evicts_low_priority_and_rejects_equal_or_lower() -> None:
    queue = BoundedPriorityEventQueue(capacity=2, event_ttl_seconds=30)
    low = make_event(priority=5)
    medium = make_event(priority=20)
    await queue.put(low)
    await queue.put(medium)
    assert await queue.put(make_event(priority=5)) == QueuePutResult.DROPPED_LOW_PRIORITY
    assert await queue.put(make_event(priority=80)) == QueuePutResult.ACCEPTED
    stats = await queue.stats()
    assert stats.size == 2
    assert stats.dropped_full == 1
    assert (await queue.get()).priority == 80
    assert (await queue.get()).event_id == medium.event_id


@pytest.mark.asyncio
async def test_expired_events_are_removed_before_delivery() -> None:
    current = [100.0]
    queue = BoundedPriorityEventQueue(capacity=2, event_ttl_seconds=5, clock=lambda: current[0])
    await queue.put(make_event(priority=10))
    current[0] += 6
    stats = await queue.stats()
    assert stats.size == 0
    assert stats.expired == 1


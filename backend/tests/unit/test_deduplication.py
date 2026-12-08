from __future__ import annotations

from uuid import uuid4

from mlc_backend.services.deduplication import DeduplicationService


def test_deduplicates_with_ttl_and_capacity() -> None:
    now = [10.0]
    service = DeduplicationService(ttl_seconds=5, capacity=2, clock=lambda: now[0])
    first, second, third = uuid4(), uuid4(), uuid4()
    assert service.mark_if_new(first)
    assert not service.mark_if_new(first)
    assert service.mark_if_new(second)
    assert service.mark_if_new(third)
    assert len(service) == 2
    now[0] += 6
    assert service.mark_if_new(first)


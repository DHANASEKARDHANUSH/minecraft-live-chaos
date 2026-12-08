from __future__ import annotations

from datetime import UTC, datetime

from mlc_backend.models import Actor, EventType, NormalizedEvent, Platform


def make_event(*, priority: int = 10, event_type: EventType = EventType.CHAT_MESSAGE,
               platform: Platform = Platform.YOUTUBE, command: str | None = "!zombie",
               user_id: str = "viewer-1", value: float | None = None) -> NormalizedEvent:
    now = datetime.now(UTC)
    return NormalizedEvent(platform=platform, event_type=event_type, occurred_at=now,
                           received_at=now, actor=Actor(platform_user_id=user_id, display_name="Viewer"),
                           command=command, value=value, priority=priority)


from __future__ import annotations

from datetime import UTC, datetime

from mlc_backend.models import Actor, EventType, MockEventInput, MockKind, NormalizedEvent, Platform
from mlc_backend.services.command_parser import parse_chat_command


_KIND_MAP: dict[MockKind, tuple[Platform, EventType, int]] = {
    MockKind.YOUTUBE_CHAT_COMMAND: (Platform.YOUTUBE, EventType.CHAT_MESSAGE, 10),
    MockKind.YOUTUBE_SUPER_CHAT: (Platform.YOUTUBE, EventType.DONATION_NEW, 50),
    MockKind.YOUTUBE_MEMBERSHIP: (Platform.YOUTUBE, EventType.MEMBERSHIP_NEW, 40),
    MockKind.TWITCH_CHAT_COMMAND: (Platform.TWITCH, EventType.CHAT_MESSAGE, 10),
    MockKind.TWITCH_SUBSCRIPTION: (Platform.TWITCH, EventType.SUBSCRIPTION_NEW, 40),
}


class EventNormalizer:
    def normalize_mock(self, incoming: MockEventInput) -> NormalizedEvent:
        platform, event_type, priority = _KIND_MAP[incoming.kind]
        message = incoming.message
        command = None
        if event_type == EventType.CHAT_MESSAGE:
            command = parse_chat_command(message)

        value = incoming.amount
        currency = incoming.currency
        metadata: dict[str, str | int | float] = {"mock_kind": incoming.kind.value}
        now = datetime.now(UTC)
        return NormalizedEvent(
            platform=platform,
            event_type=event_type,
            occurred_at=now,
            received_at=now,
            actor=Actor(platform_user_id=incoming.user_id, display_name=incoming.display_name),
            message=message,
            command=command,
            value=value,
            currency=currency,
            priority=priority,
            metadata=metadata,
        )


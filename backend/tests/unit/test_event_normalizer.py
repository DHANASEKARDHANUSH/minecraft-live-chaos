from __future__ import annotations

import pytest
from pydantic import ValidationError

from mlc_backend.models import EventType, MockEventInput, MockKind, Platform
from mlc_backend.services.event_normalizer import EventNormalizer


@pytest.mark.parametrize(("kind", "platform", "event_type", "command"), [
    (MockKind.YOUTUBE_CHAT_COMMAND, Platform.YOUTUBE, EventType.CHAT_MESSAGE, "zombie"),
    (MockKind.YOUTUBE_SUPER_CHAT, Platform.YOUTUBE, EventType.DONATION_NEW, None),
    (MockKind.YOUTUBE_MEMBERSHIP, Platform.YOUTUBE, EventType.MEMBERSHIP_NEW, None),
    (MockKind.TWITCH_CHAT_COMMAND, Platform.TWITCH, EventType.CHAT_MESSAGE, "jump"),
    (MockKind.TWITCH_SUBSCRIPTION, Platform.TWITCH, EventType.SUBSCRIPTION_NEW, None),
])
def test_normalizes_all_credential_free_mock_platform_events(kind, platform, event_type, command) -> None:
    amount = 5 if kind == MockKind.YOUTUBE_SUPER_CHAT else None
    event = EventNormalizer().normalize_mock(MockEventInput(kind=kind,
        message=("!ZoMbIe" if kind == MockKind.YOUTUBE_CHAT_COMMAND else " JUMP ")
        if kind in {MockKind.YOUTUBE_CHAT_COMMAND, MockKind.TWITCH_CHAT_COMMAND} else None,
        amount=amount, currency="USD" if amount is not None else None))
    assert event.platform == platform
    assert event.event_type == event_type
    assert event.command == command


@pytest.mark.parametrize(("message", "expected"), [
    (" zombie ", "zombie"),
    ("!ZOMBIE", "zombie"),
    ("please spawn zombie now", None),
    ("zombie now", None),
    ("! jump", None),
    ("unknown", None),
])
def test_chat_command_requires_exact_allowlisted_message(message: str, expected: str | None) -> None:
    event = EventNormalizer().normalize_mock(MockEventInput(
        kind=MockKind.YOUTUBE_CHAT_COMMAND, message=message))
    assert event.command == expected


def test_super_chat_requires_positive_value() -> None:
    with pytest.raises(ValidationError):
        MockEventInput(kind=MockKind.YOUTUBE_SUPER_CHAT)


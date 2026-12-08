from __future__ import annotations

import asyncio
import json

import pytest

from mlc_backend.models import EventType, Platform
from mlc_backend.settings import BackendSettings
from app.adapters.twitch.service import EVENTSUB_URL, TwitchAdapter, TwitchAdapterState
from app.adapters.twitch.event_normalizer import TwitchEventNormalizer


def envelope(message_id: str, event_type: str, event: dict[str, object]) -> dict[str, object]:
    return {
        "metadata": {
            "message_id": message_id,
            "message_timestamp": "2026-12-08T12:00:00Z",
            "message_type": "notification",
        },
        "payload": {
            "subscription": {"type": event_type},
            "event": event,
        },
    }


def test_twitch_chat_normalization_keeps_viewer_and_exact_command() -> None:
    normalizer = TwitchEventNormalizer()
    event = normalizer.normalize(envelope("event-1", "channel.chat.message", {
        "user_id": "viewer-42",
        "user_name": "Viewer",
        "message": {"text": "  JuMp  "},
    }))
    assert event is not None
    assert event.platform == Platform.TWITCH
    assert event.event_type == EventType.CHAT_MESSAGE
    assert event.actor.platform_user_id == "viewer-42"
    assert event.actor.display_name == "Viewer"
    assert event.command == "jump"
    assert event.metadata["platform_event_id"] == "event-1"
    assert normalizer.normalize(envelope("event-1", "channel.chat.message", {
        "user_id": "viewer-42", "user_name": "Viewer", "message": {"text": "jump"},
    })).event_id == event.event_id


def test_twitch_chat_does_not_match_commands_in_sentences() -> None:
    event = TwitchEventNormalizer().normalize(envelope("event-2", "channel.chat.message", {
        "user_id": "viewer-42", "user_name": "Viewer",
        "message": {"text": "please spawn zombie now"},
    }))
    assert event is not None
    assert event.command is None


def test_twitch_new_subscription_normalizes_and_gift_is_not_counted_as_new_sub() -> None:
    normalizer = TwitchEventNormalizer()
    subscription = envelope("event-3", "channel.subscribe", {
        "user_id": "subscriber-1",
        "user_login": "subscriber",
        "user_name": "Subscriber",
        "is_gift": False,
        "broadcaster_user_id": "channel-1",
    })
    event = normalizer.normalize(subscription)
    assert event is not None
    assert event.event_type == EventType.SUBSCRIPTION_NEW
    assert event.platform == Platform.TWITCH
    assert event.actor.platform_user_id == "subscriber-1"
    duplicate = normalizer.normalize(subscription)
    assert duplicate is not None
    assert duplicate.event_id == event.event_id
    assert normalizer.normalize(envelope("event-4", "channel.subscribe", {
        "user_id": "gifter-1", "user_name": "Gifter", "is_gift": True,
    })) is None


@pytest.mark.asyncio
async def test_twitch_adapter_subscribes_and_submits_with_mock_transport(monkeypatch) -> None:
    monkeypatch.setenv("MLC_TWITCH_ACCESS_TOKEN", "test-token")
    received = asyncio.Event()
    submitted = []
    subscription_sessions = []

    messages = [
        json.dumps({"metadata": {"message_type": "session_welcome"},
                    "payload": {"session": {"id": "session-1"}}}),
        json.dumps(envelope("event-5", "channel.chat.message", {
            "user_id": "viewer-42", "user_name": "Viewer", "message": {"text": "jump"},
        })),
    ]

    class FakeWebSocket:
        def __aiter__(self):
            return self

        async def __anext__(self):
            if not messages:
                raise StopAsyncIteration
            return messages.pop(0)

    class FakeConnection:
        async def __aenter__(self):
            return FakeWebSocket()

        async def __aexit__(self, *_args):
            return None

    def fake_connect(url, **_kwargs):
        assert url == EVENTSUB_URL
        return FakeConnection()

    def subscribe(_settings, session_id):
        subscription_sessions.append(session_id)

    async def submit(event):
        submitted.append(event)
        received.set()

    settings = BackendSettings(
        twitch_enabled=True,
        twitch_client_id="client",
        twitch_broadcaster_user_id="123456",
        twitch_bot_user_id="123456",
    )
    adapter = TwitchAdapter(settings, submit, websocket_connect=fake_connect,
                            subscription_request=subscribe)
    await adapter.start()
    try:
        await asyncio.wait_for(received.wait(), timeout=2)
        assert subscription_sessions == ["session-1"]
        assert submitted[0].command == "jump"
    finally:
        await adapter.stop()
    assert adapter.state == TwitchAdapterState.STOPPED


@pytest.mark.asyncio
async def test_twitch_adapter_missing_token_does_not_connect(monkeypatch) -> None:
    monkeypatch.delenv("MLC_TWITCH_ACCESS_TOKEN", raising=False)
    settings = BackendSettings(
        twitch_enabled=True,
        twitch_client_id="client",
        twitch_broadcaster_user_id="123456",
        twitch_bot_user_id="123456",
    )
    adapter = TwitchAdapter(settings, lambda _event: asyncio.sleep(0),
                            websocket_connect=lambda *_args, **_kwargs: pytest.fail("unexpected connect"))
    await adapter.start()
    assert adapter.state == TwitchAdapterState.NOT_AUTHORIZED

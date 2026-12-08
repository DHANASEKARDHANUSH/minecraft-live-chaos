from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError

from mlc_backend.models import Actor, EventType, NormalizedEvent, Platform
from mlc_backend.services.command_parser import parse_chat_command


class TwitchEventNormalizer:
    def normalize(self, envelope: Any) -> NormalizedEvent | None:
        if not isinstance(envelope, dict):
            return None
        metadata = envelope.get("metadata")
        payload = envelope.get("payload")
        if not isinstance(metadata, dict) or not isinstance(payload, dict):
            return None
        subscription = payload.get("subscription")
        event = payload.get("event")
        if not isinstance(subscription, dict) or not isinstance(event, dict):
            return None
        message_id = metadata.get("message_id")
        event_type = subscription.get("type")
        if not isinstance(message_id, str) or not message_id:
            return None

        message: str | None = None
        command: str | None = None
        if event_type == "channel.chat.message":
            raw_message = event.get("message")
            message = raw_message.get("text") if isinstance(raw_message, dict) else None
            if not isinstance(message, str):
                return None
            normalized_type = EventType.CHAT_MESSAGE
            command = parse_chat_command(message)
        elif event_type == "channel.subscribe":
            if event.get("is_gift") is True:
                return None
            normalized_type = EventType.SUBSCRIPTION_NEW
        else:
            return None

        user_id = event.get("user_id")
        login = event.get("user_login")
        display_name = event.get("user_name") or login or "Twitch viewer"
        actor_id = str(user_id or f"unknown:{message_id}")[:128]
        display_name = str(display_name).strip()[:64] or "Twitch viewer"
        created_at = metadata.get("message_timestamp")
        try:
            occurred_at = datetime.fromisoformat(str(created_at).replace("Z", "+00:00")) if created_at else datetime.now(UTC)
            if occurred_at.tzinfo is None:
                occurred_at = occurred_at.replace(tzinfo=UTC)
        except ValueError:
            occurred_at = datetime.now(UTC)

        normalized_metadata: dict[str, str | int | float | bool] = {
            "platform_event_id": message_id,
            "twitch_event_type": str(event_type),
        }
        broadcaster_id = event.get("broadcaster_user_id")
        if broadcaster_id:
            normalized_metadata["broadcaster_user_id"] = str(broadcaster_id)[:64]
        try:
            return NormalizedEvent(
                event_id=uuid5(NAMESPACE_URL, f"minecraft-live-chaos/twitch/{message_id}"),
                platform=Platform.TWITCH,
                event_type=normalized_type,
                occurred_at=occurred_at,
                actor=Actor(platform_user_id=actor_id, display_name=display_name),
                message=message[:500] if isinstance(message, str) else None,
                command=command,
                priority=10 if normalized_type == EventType.CHAT_MESSAGE else 40,
                metadata=normalized_metadata,
            )
        except ValidationError:
            return None

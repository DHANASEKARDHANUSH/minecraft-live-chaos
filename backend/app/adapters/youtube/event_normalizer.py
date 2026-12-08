from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from google.protobuf.json_format import MessageToDict
from pydantic import ValidationError

from mlc_backend.models import Actor, EventType, NormalizedEvent, Platform
from mlc_backend.services.command_parser import parse_chat_command


_EVENT_TYPES: dict[str, EventType] = {
    "textMessageEvent": EventType.CHAT_MESSAGE,
    "superChatEvent": EventType.DONATION_NEW,
    "superStickerEvent": EventType.SUPER_STICKER,
    "newSponsorEvent": EventType.MEMBERSHIP_NEW,
    "membershipGiftingEvent": EventType.MEMBERSHIP_GIFTING,
    "giftMembershipReceivedEvent": EventType.MEMBERSHIP_GIFT_RECEIVED,
    "memberMilestoneChatEvent": EventType.MEMBER_MILESTONE,
}
_PRIORITIES: dict[EventType, int] = {
    EventType.CHAT_MESSAGE: 10,
    EventType.DONATION_NEW: 50,
    EventType.SUPER_STICKER: 45,
    EventType.MEMBERSHIP_NEW: 40,
    EventType.MEMBERSHIP_GIFTING: 45,
    EventType.MEMBERSHIP_GIFT_RECEIVED: 30,
    EventType.MEMBER_MILESTONE: 35,
}


class YouTubeEventNormalizer:
    """Converts YouTube liveChatMessage resources to the backend's shared event model."""

    def normalize(self, resource: Any) -> NormalizedEvent | None:
        if hasattr(resource, "DESCRIPTOR"):
            resource = MessageToDict(resource, preserving_proto_field_name=False)
        if not isinstance(resource, dict):
            return None
        message_id = resource.get("id")
        snippet = resource.get("snippet") or {}
        if not isinstance(message_id, str) or not message_id or not isinstance(snippet, dict):
            return None
        raw_type = snippet.get("type")
        if not isinstance(raw_type, str):
            return None
        event_type = _EVENT_TYPES.get(raw_type)
        if event_type is None:
            return None

        author = resource.get("authorDetails") or resource.get("author_details") or {}
        if not isinstance(author, dict):
            author = {}
        channel_id = snippet.get("authorChannelId") or snippet.get("author_channel_id") or author.get("channelId") or author.get("channel_id")
        actor_id = str(channel_id or f"unknown:{message_id}")[:128]
        display_name = author.get("displayName") or author.get("display_name") or "YouTube viewer"
        display_name = str(display_name).strip()[:64] or "YouTube viewer"
        details_key = {
            "textMessageEvent": ("textMessageDetails", "text_message_details"),
            "superChatEvent": ("superChatDetails", "super_chat_details"),
            "superStickerEvent": ("superStickerDetails", "super_sticker_details"),
            "newSponsorEvent": ("newSponsorDetails", "new_sponsor_details"),
            "membershipGiftingEvent": ("membershipGiftingDetails", "membership_gifting_details"),
            "giftMembershipReceivedEvent": ("giftMembershipReceivedDetails", "gift_membership_received_details"),
            "memberMilestoneChatEvent": ("memberMilestoneChatDetails", "member_milestone_chat_details"),
        }[raw_type]
        details = snippet.get(details_key[0]) or snippet.get(details_key[1]) or {}
        if not isinstance(details, dict):
            details = {}

        message: str | None = None
        command: str | None = None
        amount: float | None = None
        currency: str | None = None
        metadata: dict[str, str | int | float | bool] = {
            "platform_event_id": message_id,
            "youtube_message_type": raw_type,
        }
        if raw_type == "textMessageEvent":
            message = details.get("messageText") or details.get("message_text") or snippet.get("displayMessage") or ""
            command = parse_chat_command(message)
        elif raw_type in {"superChatEvent", "superStickerEvent"}:
            amount_micros = details.get("amountMicros", details.get("amount_micros"))
            if amount_micros is not None:
                amount = int(amount_micros) / 1_000_000
            currency = details.get("currency")
            message = details.get("userComment") or details.get("user_comment") or details.get("amountDisplayString") or details.get("amount_display_string")
            tier = details.get("tier")
            if tier is not None:
                metadata["tier"] = int(tier)
            sticker = details.get("superStickerMetadata") or details.get("super_sticker_metadata") or {}
            if isinstance(sticker, dict) and sticker:
                for source, target in (("stickerId", "sticker_id"), ("altText", "alt_text"), ("altTextLanguage", "alt_text_language")):
                    value = sticker.get(source, sticker.get(target))
                    if value is not None:
                        metadata[target] = str(value)[:256]
        elif raw_type == "newSponsorEvent":
            message = snippet.get("displayMessage")
            level = details.get("memberLevelName") or details.get("member_level_name")
            upgrade = details.get("isUpgrade", details.get("is_upgrade"))
            if level:
                metadata["member_level"] = str(level)[:128]
            if upgrade is not None:
                metadata["is_upgrade"] = bool(upgrade)
        elif raw_type == "membershipGiftingEvent":
            count = details.get("giftMembershipsCount", details.get("gift_memberships_count"))
            level = details.get("giftMembershipsLevelName") or details.get("gift_memberships_level_name")
            if count is not None:
                amount = float(count)
                metadata["gift_count"] = int(count)
            if level:
                metadata["member_level"] = str(level)[:128]
            message = snippet.get("displayMessage")
        elif raw_type == "giftMembershipReceivedEvent":
            level = details.get("memberLevelName") or details.get("member_level_name")
            gifter = details.get("gifterChannelId") or details.get("gifter_channel_id")
            gifting_id = details.get("associatedMembershipGiftingMessageId") or details.get("associated_membership_gifting_message_id")
            if level:
                metadata["member_level"] = str(level)[:128]
            if gifter:
                metadata["gifter_channel_id"] = str(gifter)[:128]
            if gifting_id:
                metadata["membership_gifting_event_id"] = str(gifting_id)[:128]
            message = snippet.get("displayMessage")
        elif raw_type == "memberMilestoneChatEvent":
            months = details.get("memberMonth", details.get("member_month"))
            level = details.get("memberLevelName") or details.get("member_level_name")
            message = details.get("userComment") or details.get("user_comment") or snippet.get("displayMessage")
            if months is not None:
                amount = float(months)
                metadata["member_months"] = int(months)
            if level:
                metadata["member_level"] = str(level)[:128]

        live_chat_id = snippet.get("liveChatId") or snippet.get("live_chat_id")
        if live_chat_id:
            metadata["live_chat_id"] = str(live_chat_id)[:128]
        published = snippet.get("publishedAt") or snippet.get("published_at")
        try:
            occurred_at = datetime.fromisoformat(str(published).replace("Z", "+00:00")) if published else datetime.now(UTC)
            if occurred_at.tzinfo is None:
                occurred_at = occurred_at.replace(tzinfo=UTC)
        except ValueError:
            occurred_at = datetime.now(UTC)

        deterministic_id = uuid5(NAMESPACE_URL, f"minecraft-live-chaos/youtube/{live_chat_id or ''}/{message_id}")
        if not isinstance(message, str):
            message = None
        if currency is not None and not isinstance(currency, str):
            currency = None
        try:
            return NormalizedEvent(
                event_id=deterministic_id,
                platform=Platform.YOUTUBE,
                event_type=event_type,
                occurred_at=occurred_at,
                actor=Actor(platform_user_id=actor_id, display_name=display_name),
                message=message[:500] if message else None,
                command=command[:64] if command else None,
                value=amount,
                currency=currency,
                priority=_PRIORITIES[event_type],
                metadata=metadata,
            )
        except ValidationError:
            return None

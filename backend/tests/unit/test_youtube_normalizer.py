from __future__ import annotations

import pytest

from app.adapters.youtube.event_normalizer import YouTubeEventNormalizer
from mlc_backend.models import EventType


@pytest.mark.parametrize(("message_type", "details_key", "details", "expected_type", "expected_value"), [
    ("textMessageEvent", "textMessageDetails", {"messageText": "!zombie"}, EventType.CHAT_MESSAGE, None),
    ("superChatEvent", "superChatDetails", {"amountMicros": "2500000", "currency": "USD", "userComment": "hello", "tier": 2}, EventType.DONATION_NEW, 2.5),
    ("superStickerEvent", "superStickerDetails", {"amountMicros": "5000000", "currency": "EUR", "tier": 3,
        "superStickerMetadata": {"stickerId": "sticker-1", "altText": "Dancing"}}, EventType.SUPER_STICKER, 5.0),
    ("newSponsorEvent", "newSponsorDetails", {"memberLevelName": "Gold", "isUpgrade": True}, EventType.MEMBERSHIP_NEW, None),
    ("membershipGiftingEvent", "membershipGiftingDetails", {"giftMembershipsCount": 4, "giftMembershipsLevelName": "Silver"}, EventType.MEMBERSHIP_GIFTING, 4.0),
    ("giftMembershipReceivedEvent", "giftMembershipReceivedDetails", {"memberLevelName": "Silver", "gifterChannelId": "UCgifter",
        "associatedMembershipGiftingMessageId": "gift-message"}, EventType.MEMBERSHIP_GIFT_RECEIVED, None),
    ("memberMilestoneChatEvent", "memberMilestoneChatDetails", {"memberLevelName": "Gold", "memberMonth": 24, "userComment": "Two years!"}, EventType.MEMBER_MILESTONE, 24.0),
])
def test_normalizes_supported_youtube_live_chat_message_types(message_type, details_key, details, expected_type, expected_value) -> None:
    resource = {
        "id": "youtube-message-123",
        "snippet": {"type": message_type, "liveChatId": "live-chat-1", "authorChannelId": "UCviewer",
                    "publishedAt": "2026-12-08T12:30:00Z", details_key: details},
        "authorDetails": {"channelId": "UCviewer", "displayName": "Viewer"},
    }
    event = YouTubeEventNormalizer().normalize(resource)
    assert event is not None
    assert event.event_type == expected_type
    assert event.value == expected_value
    assert event.actor.platform_user_id == "UCviewer"
    assert event.metadata["platform_event_id"] == "youtube-message-123"
    assert event.metadata["youtube_message_type"] == message_type
    assert event.event_id == YouTubeEventNormalizer().normalize(resource).event_id
    if message_type == "textMessageEvent":
        assert event.command == "zombie"
    if message_type == "membershipGiftingEvent":
        assert event.event_type != EventType.MEMBERSHIP_NEW
        assert event.metadata["gift_count"] == 4
    if message_type == "memberMilestoneChatEvent":
        assert event.metadata["member_months"] == 24


def test_ignores_unsupported_and_malformed_youtube_resources() -> None:
    normalizer = YouTubeEventNormalizer()
    assert normalizer.normalize({"id": "1", "snippet": {"type": "pollEvent"}}) is None
    assert normalizer.normalize({"id": "1", "snippet": {"type": "textMessageEvent"}}) is not None
    assert normalizer.normalize({"snippet": {"type": "textMessageEvent"}}) is None
    assert normalizer.normalize(None) is None


def test_youtube_text_with_command_inside_sentence_does_not_trigger() -> None:
    event = YouTubeEventNormalizer().normalize({
        "id": "youtube-message-sentence",
        "snippet": {"type": "textMessageEvent", "textMessageDetails": {
            "messageText": "please spawn zombie now"}},
        "authorDetails": {"channelId": "viewer", "displayName": "Viewer"},
    })
    assert event is not None
    assert event.command is None


def test_new_membership_upgrade_and_sticker_metadata_remain_distinct() -> None:
    normalizer = YouTubeEventNormalizer()
    sticker = normalizer.normalize({"id": "sticker", "snippet": {"type": "superStickerEvent", "superStickerDetails": {
        "amountMicros": "1000000", "currency": "USD", "superStickerMetadata": {"stickerId": "st-7"}}}})
    membership = normalizer.normalize({"id": "member", "snippet": {"type": "newSponsorEvent", "newSponsorDetails": {
        "memberLevelName": "Gold", "isUpgrade": True}}})
    assert sticker is not None and sticker.event_type == EventType.SUPER_STICKER
    assert sticker.metadata["sticker_id"] == "st-7"
    assert membership is not None and membership.event_type == EventType.MEMBERSHIP_NEW
    assert membership.metadata["is_upgrade"] is True

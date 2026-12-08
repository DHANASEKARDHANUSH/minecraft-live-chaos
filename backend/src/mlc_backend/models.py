from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Platform(StrEnum):
    YOUTUBE = "youtube"
    TWITCH = "twitch"


class EventType(StrEnum):
    CHAT_MESSAGE = "chat.message"
    DONATION_NEW = "donation.new"
    SUPER_STICKER = "donation.super_sticker"
    MEMBERSHIP_NEW = "membership.new"
    MEMBERSHIP_GIFTING = "membership.gifting"
    MEMBERSHIP_GIFT_RECEIVED = "membership.gift_received"
    MEMBER_MILESTONE = "membership.milestone"
    SUBSCRIPTION_NEW = "subscription.new"


class MockKind(StrEnum):
    YOUTUBE_CHAT_COMMAND = "youtube_chat_command"
    YOUTUBE_SUPER_CHAT = "youtube_super_chat"
    YOUTUBE_MEMBERSHIP = "youtube_membership"
    TWITCH_CHAT_COMMAND = "twitch_chat_command"
    TWITCH_SUBSCRIPTION = "twitch_subscription"


class Actor(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    platform_user_id: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=64)


class NormalizedEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    event_id: UUID = Field(default_factory=uuid4)
    platform: Platform
    event_type: EventType
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    received_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    actor: Actor
    message: str | None = Field(default=None, max_length=500)
    command: str | None = Field(default=None, max_length=64)
    value: float | None = Field(default=None, ge=0, le=1_000_000)
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    priority: int = Field(default=10, ge=0, le=100)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("occurred_at", "received_at")
    @classmethod
    def timestamps_must_be_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        return value

    @field_validator("command")
    @classmethod
    def normalize_command(cls, value: str | None) -> str | None:
        return value.lower() if value else None

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else None

    @model_validator(mode="after")
    def metadata_must_be_bounded(self) -> NormalizedEvent:
        if len(self.metadata) > 32 or len(str(self.metadata)) > 4096:
            raise ValueError("event metadata exceeds size limits")
        return self


class MockEventInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: MockKind
    user_id: str = Field(default="mock-user-1", min_length=1, max_length=128)
    display_name: str = Field(default="MockViewer", min_length=1, max_length=64)
    message: str | None = Field(default=None, max_length=500)
    amount: float | None = Field(default=None, ge=0, le=1_000_000)
    currency: str | None = Field(default=None, min_length=3, max_length=8)

    @model_validator(mode="after")
    def monetary_events_need_values(self) -> MockEventInput:
        if self.kind == MockKind.YOUTUBE_SUPER_CHAT and (self.amount is None or self.amount <= 0):
            raise ValueError("Super Chats require a positive amount")
        return self


class QueueStats(BaseModel):
    size: int
    capacity: int
    accepted: int
    dropped_full: int
    dropped_low_priority: int
    expired: int


class HealthSnapshot(BaseModel):
    status: str
    fabric_connected: bool
    fabric_state: str
    pending_requests: int
    paused: bool
    queue: QueueStats


from __future__ import annotations

import pytest

from app.adapters.youtube.data_api import YouTubeDataAPI


class FakeRequest:
    def __init__(self, response, calls, kwargs) -> None:
        self._response = response
        self._calls = calls
        self._kwargs = kwargs

    def execute(self, num_retries=0):
        self._calls.append((self._kwargs, num_retries))
        return self._response


class FakeService:
    def __init__(self, *, channels=(), broadcasts=()) -> None:
        self._channels = list(channels)
        self._broadcasts = list(broadcasts)
        self.calls = []

    def channels(self):
        return self

    def liveBroadcasts(self):
        return self

    def list(self, **kwargs):
        values = self._channels if "mine" in kwargs and "part" in kwargs and kwargs["part"] == "id,snippet" else self._broadcasts
        return FakeRequest(values.pop(0), self.calls, kwargs)


class FakeCredentials:
    pass


@pytest.mark.asyncio
async def test_identifies_authenticated_channels_without_searching_public_channels() -> None:
    service = FakeService(channels=[{"items": [{"id": "UC-channel", "snippet": {"title": "My Channel"}}],
                                    "nextPageToken": "channels-next"},
                          {"items": [{"id": "UC-brand", "snippet": {"title": "Brand Channel"}}]}])
    api = YouTubeDataAPI(service_factory=lambda *args, **kwargs: service)
    channels = await api.authenticated_channels(FakeCredentials())
    assert [(channel.channel_id, channel.title) for channel in channels] == [
        ("UC-channel", "My Channel"), ("UC-brand", "Brand Channel")]
    assert service.calls[0][0] == {"part": "id,snippet", "mine": True, "maxResults": 50}
    assert service.calls[1][0]["pageToken"] == "channels-next"


@pytest.mark.asyncio
async def test_discovers_live_broadcast_across_owned_broadcast_pages() -> None:
    service = FakeService(broadcasts=[
        {"items": [{"id": "upcoming", "snippet": {"title": "Soon", "liveChatId": "chat-upcoming"},
                    "status": {"lifeCycleStatus": "ready"}}], "nextPageToken": "next"},
        {"items": [{"id": "other-live", "snippet": {"title": "Other", "liveChatId": "other-chat", "channelId": "UC-other"},
                    "status": {"lifeCycleStatus": "live"}},
                   {"id": "live-video", "snippet": {"title": "Live now", "liveChatId": "chat-live", "channelId": "UC-channel"},
                    "status": {"lifeCycleStatus": "live"}}]},
    ])
    api = YouTubeDataAPI(service_factory=lambda *args, **kwargs: service)
    broadcast = await api.active_broadcast(FakeCredentials(), "UC-channel")
    assert broadcast is not None
    assert (broadcast.video_id, broadcast.title, broadcast.live_chat_id) == ("live-video", "Live now", "chat-live")
    assert service.calls[0][0] == {"part": "id,snippet,status", "broadcastStatus": "active", "maxResults": 50}
    assert service.calls[1][0]["pageToken"] == "next"
    assert all("mine" not in call[0] for call in service.calls)

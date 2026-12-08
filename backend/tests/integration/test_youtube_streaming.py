from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.adapters.youtube.streaming import LiveChatEnded, STREAM_METHOD, YouTubeLiveChatStreamer, YouTubeQuotaExceeded
from app.adapters.youtube.oauth import YouTubeAuthError
from app.adapters.youtube.proto import stream_list_pb2
from mlc_backend.services.event_queue import BoundedPriorityEventQueue, QueuePutResult


class StreamFailure(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self._detail = detail

    def details(self) -> str:
        return self._detail


class FakeOAuth:
    async def get_credentials(self):
        return object()


def _message(message_id: str, text: str) -> dict[str, object]:
    return {"id": message_id, "snippet": {"type": "textMessageEvent", "liveChatId": "chat-1",
            "authorChannelId": "UC1", "textMessageDetails": {"messageText": text}}}


@pytest.mark.asyncio
async def test_stream_resumes_with_latest_next_page_token_after_connection_loss() -> None:
    cursors: list[str | None] = []
    received = []
    waits: list[float] = []

    async def stream_factory(chat_id: str, cursor: str | None):
        cursors.append(cursor)
        if len(cursors) == 1:
            yield {"nextPageToken": "cursor-1", "items": [_message("m1", "!zombie")]}
            raise StreamFailure("connection reset")
        if len(cursors) == 2:
            yield {"nextPageToken": "cursor-2", "items": [_message("m2", "!creeper")]}
            raise StreamFailure("liveChatEnded")

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    async def on_event(event) -> None:
        received.append(event)

    streamer = YouTubeLiveChatStreamer(FakeOAuth(), on_event, stream_factory=stream_factory,
                                       sleep=fake_sleep, random_uniform=lambda low, high: low,
                                       minimum_stream_interval_seconds=0)
    with pytest.raises(LiveChatEnded):
        await streamer.stream_chat("chat-1")
    assert cursors == [None, "cursor-1"]
    assert [event.metadata["platform_event_id"] for event in received] == ["m1", "m2"]
    assert waits == [1]
    assert streamer.page_token == "cursor-2"


@pytest.mark.asyncio
async def test_invalid_page_token_resets_cursor_and_reconnects_with_backoff() -> None:
    cursors: list[str | None] = []
    waits: list[float] = []

    async def stream_factory(chat_id: str, cursor: str | None):
        cursors.append(cursor)
        if len(cursors) == 1:
            raise StreamFailure("pageTokenInvalid")
        raise StreamFailure("live chat ended")
        yield

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    streamer = YouTubeLiveChatStreamer(FakeOAuth(), _ignore, stream_factory=stream_factory,
                                       sleep=fake_sleep, random_uniform=lambda low, high: low,
                                       minimum_stream_interval_seconds=0)
    with pytest.raises(LiveChatEnded):
        await streamer.stream_chat("chat-1")
    assert cursors == [None, None]
    assert waits == [1]


@pytest.mark.asyncio
async def test_rate_limit_uses_long_backoff_and_auth_rejection_stops_retries() -> None:
    waits: list[float] = []
    cursors = 0

    async def rate_stream(chat_id: str, cursor: str | None):
        nonlocal cursors
        cursors += 1
        if cursors == 1:
            raise StreamFailure("rateLimitExceeded")
        raise StreamFailure("liveChatEnded")
        yield

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    streamer = YouTubeLiveChatStreamer(FakeOAuth(), _ignore, stream_factory=rate_stream,
                                       sleep=fake_sleep, random_uniform=lambda low, high: low,
                                       minimum_stream_interval_seconds=0)
    with pytest.raises(LiveChatEnded):
        await streamer.stream_chat("chat-1")
    assert waits == [30]

    async def unauthorized_stream(chat_id: str, cursor: str | None):
        raise StreamFailure("UNAUTHENTICATED")
        yield

    unauthorized = YouTubeLiveChatStreamer(FakeOAuth(), _ignore, stream_factory=unauthorized_stream,
                                             sleep=fake_sleep, random_uniform=lambda low, high: low,
                                             minimum_stream_interval_seconds=0)
    with pytest.raises(YouTubeAuthError):
        await unauthorized.stream_chat("chat-1")

    async def quota_stream(chat_id: str, cursor: str | None):
        raise StreamFailure("PERMISSION_DENIED: quotaExceeded")
        yield

    quota = YouTubeLiveChatStreamer(FakeOAuth(), _ignore, stream_factory=quota_stream,
                                    sleep=fake_sleep, random_uniform=lambda low, high: low,
                                    minimum_stream_interval_seconds=0)
    with pytest.raises(YouTubeQuotaExceeded):
        await quota.stream_chat("chat-1")


@pytest.mark.asyncio
async def test_normalized_stream_events_enter_shared_priority_queue() -> None:
    queue = BoundedPriorityEventQueue(capacity=4, event_ttl_seconds=30)
    accepted = []

    async def stream_factory(chat_id: str, cursor: str | None):
        yield {"nextPageToken": "cursor", "items": [_message("youtube-id-42", "!lightning")]}
        raise StreamFailure("live chat ended")

    async def submit(event) -> None:
        accepted.append(await queue.put(event))

    streamer = YouTubeLiveChatStreamer(FakeOAuth(), submit, stream_factory=stream_factory,
                                       sleep=_immediate_sleep, random_uniform=lambda low, high: low,
                                       minimum_stream_interval_seconds=0)
    with pytest.raises(LiveChatEnded):
        await streamer.stream_chat("chat-1")
    event = await queue.get()
    assert accepted == [QueuePutResult.ACCEPTED]
    assert event.metadata["platform_event_id"] == "youtube-id-42"
    assert event.command is None


@pytest.mark.asyncio
async def test_server_closed_short_stream_is_paced_to_configured_quota_interval() -> None:
    now = [0.0]
    waits: list[float] = []
    calls = 0

    async def stream_factory(chat_id: str, cursor: str | None):
        nonlocal calls
        calls += 1
        if calls == 1:
            yield {"nextPageToken": "cursor-1", "items": []}
            now[0] += 10
            return
        raise StreamFailure("liveChatEnded")
        yield

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)
        now[0] += seconds

    streamer = YouTubeLiveChatStreamer(FakeOAuth(), _ignore, stream_factory=stream_factory,
                                       sleep=fake_sleep, random_uniform=lambda low, high: low,
                                       minimum_stream_interval_seconds=60, monotonic=lambda: now[0])
    with pytest.raises(LiveChatEnded):
        await streamer.stream_chat("chat-1")
    assert waits == [50]


@pytest.mark.asyncio
async def test_cursor_is_not_committed_until_all_events_in_response_are_accepted() -> None:
    cursors: list[str | None] = []
    callback_calls = 0

    async def stream_factory(chat_id: str, cursor: str | None):
        cursors.append(cursor)
        if len(cursors) == 1:
            yield {"nextPageToken": "should-not-commit", "items": [_message("m1", "!test")]}
            return
        raise StreamFailure("liveChatEnded")
        yield

    async def fail_once(event) -> None:
        nonlocal callback_calls
        callback_calls += 1
        if callback_calls == 1:
            raise RuntimeError("queue temporarily unavailable")

    streamer = YouTubeLiveChatStreamer(FakeOAuth(), fail_once, stream_factory=stream_factory,
                                       sleep=_immediate_sleep, random_uniform=lambda low, high: low,
                                       minimum_stream_interval_seconds=0)
    with pytest.raises(LiveChatEnded):
        await streamer.stream_chat("chat-1")
    assert cursors == [None, None]
    assert streamer.page_token is None


@pytest.mark.asyncio
async def test_grpc_transport_sends_official_streamlist_request_with_oauth_metadata(monkeypatch) -> None:
    captured = {}

    class FakeChannel:
        def unary_stream(self, method, *, request_serializer, response_deserializer):
            captured["method"] = method

            def call(request, metadata):
                captured["request"] = stream_list_pb2.LiveChatMessageListRequest.FromString(request_serializer(request))
                captured["metadata"] = metadata

                async def responses():
                    yield stream_list_pb2.LiveChatMessageListResponse(next_page_token="next")

                return responses()

            return call

        async def close(self):
            return None

    fake_channel = FakeChannel()
    monkeypatch.setattr("app.adapters.youtube.streaming.grpc.aio.secure_channel", lambda *args, **kwargs: fake_channel)
    streamer = YouTubeLiveChatStreamer(FakeOAuth(), _ignore, minimum_stream_interval_seconds=0)
    streamer._oauth = SimpleNamespace(get_credentials=lambda: _credentials_async("oauth-test-token"))
    responses = [response async for response in streamer._grpc_stream("live-chat", "page-cursor")]
    assert captured["method"] == STREAM_METHOD
    assert captured["request"].live_chat_id == "live-chat"
    assert captured["request"].page_token == "page-cursor"
    assert list(captured["request"].part) == ["id", "snippet", "authorDetails"]
    assert captured["metadata"] == (("authorization", "Bearer oauth-test-token"),)
    assert responses[0]["nextPageToken"] == "next"


async def _ignore(event) -> None:
    return None


async def _immediate_sleep(seconds: float) -> None:
    return None


async def _credentials_async(token: str):
    return type("FakeCredentials", (), {"token": token})()

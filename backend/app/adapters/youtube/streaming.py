from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import grpc
from google.protobuf.json_format import MessageToDict

from .event_normalizer import YouTubeEventNormalizer
from .oauth import YouTubeAuthError, YouTubeOAuth
from .proto import stream_list_pb2


STREAM_METHOD = "/youtube.api.v3.V3DataLiveChatMessageService/StreamList"


class LiveChatEnded(RuntimeError):
    """The live chat or its broadcast is no longer available."""


class YouTubeQuotaExceeded(RuntimeError):
    """The daily YouTube API quota is exhausted; automatic calls must stop."""


StreamFactory = Callable[[str, str | None], AsyncIterator[Any]]
EventCallback = Callable[[Any], Awaitable[Any]]


class YouTubeLiveChatStreamer:
    """Consumes Google's gRPC streamList and resumes with the latest page token."""

    def __init__(
        self,
        oauth: YouTubeOAuth,
        on_event: EventCallback,
        *,
        logger: logging.Logger | None = None,
        stream_factory: StreamFactory | None = None,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
        random_uniform: Callable[[float, float], float] = random.uniform,
        minimum_backoff: float = 1,
        maximum_backoff: float = 60,
        minimum_stream_interval_seconds: float = 60,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._oauth = oauth
        self._on_event = on_event
        self._logger = logger or logging.getLogger(__name__)
        self._stream_factory = stream_factory or self._grpc_stream
        self._sleep = sleep
        self._random_uniform = random_uniform
        self._minimum_backoff = minimum_backoff
        self._maximum_backoff = maximum_backoff
        self._minimum_stream_interval = minimum_stream_interval_seconds
        self._monotonic = monotonic
        self._normalizer = YouTubeEventNormalizer()
        self._channel: grpc.aio.Channel | None = None
        self._stopped = asyncio.Event()
        self._cursor: str | None = None

    @property
    def page_token(self) -> str | None:
        return self._cursor

    async def stream_chat(self, live_chat_id: str) -> None:
        self._cursor = None
        delay = self._minimum_backoff
        while not self._stopped.is_set():
            received_response = False
            stream_started = self._monotonic()
            try:
                async for response in self._stream_factory(live_chat_id, self._cursor):
                    received_response = True
                    token = _get(response, "nextPageToken", "next_page_token")
                    items = _get(response, "items") or []
                    for item in items:
                        event = self._normalizer.normalize(item)
                        if event is not None:
                            await self._on_event(event)
                    # Commit the response cursor only after all contained events were
                    # accepted by the shared queue, so callback failures can replay.
                    if token:
                        self._cursor = str(token)
                if not self._stopped.is_set():
                    # streamList RPCs end after a short server-controlled interval.
                    # Resume with the latest cursor while pacing stream starts against
                    # YouTube's default daily quota allocation.
                    delay = self._minimum_backoff
                    await self._wait_for_next_stream(stream_started, 0)
            except asyncio.CancelledError:
                raise
            except YouTubeAuthError:
                raise
            except Exception as exc:
                kind = _classify_stream_error(exc)
                if kind == "ended":
                    self._logger.info("YouTube live chat ended or broadcast expired", extra={"status": "live_chat_ended"})
                    raise LiveChatEnded("YouTube live chat ended or broadcast expired.") from None
                if kind == "unauthenticated":
                    raise YouTubeAuthError("YouTube rejected the stored OAuth grant. Run `mlc-backend youtube-auth` again.") from None
                if kind == "daily_quota":
                    raise YouTubeQuotaExceeded("YouTube daily API quota is exhausted; automatic streaming has stopped.") from None
                if kind == "invalid_page_token":
                    self._logger.warning("YouTube rejected the stream cursor; resuming from the recent chat window", extra={"status": "page_token_invalid"})
                    self._cursor = None
                    retry_after = delay
                elif kind == "rate_limited":
                    retry_after = max(30.0, delay)
                    self._logger.warning("YouTube stream was rate limited; backing off", extra={"status": "rate_limited"})
                else:
                    retry_after = delay
                    self._logger.warning("YouTube live chat stream disconnected; reconnecting", extra={"status": kind})
                if self._stopped.is_set():
                    break
                quota_wait = max(0.0, self._minimum_stream_interval - (self._monotonic() - stream_started))
                await self._sleep(self._random_uniform(max(retry_after, quota_wait), max(retry_after, quota_wait) * 1.2))
                delay = min(max(delay * 2, self._minimum_backoff), self._maximum_backoff)
            else:
                if not received_response:
                    # A server-closed stream without a page is still a connection failure.
                    quota_wait = max(0.0, self._minimum_stream_interval - (self._monotonic() - stream_started))
                    await self._sleep(self._random_uniform(max(delay, quota_wait), max(delay, quota_wait) * 1.2))
                    delay = min(max(delay * 2, self._minimum_backoff), self._maximum_backoff)

    async def _wait_for_next_stream(self, started: float, backoff: float) -> None:
        quota_wait = max(0.0, self._minimum_stream_interval - (self._monotonic() - started))
        wait = max(backoff, quota_wait)
        if wait > 0:
            await self._sleep(self._random_uniform(wait, wait * 1.2))

    async def stop(self) -> None:
        self._stopped.set()
        if self._channel is not None:
            await self._channel.close()
            self._channel = None

    async def _grpc_stream(self, live_chat_id: str, page_token: str | None) -> AsyncIterator[Any]:
        credentials = await self._oauth.get_credentials()
        if not credentials.token:
            raise YouTubeAuthError("YouTube credentials did not provide an access token.")
        if self._channel is None:
            self._channel = grpc.aio.secure_channel("youtube.googleapis.com:443", grpc.ssl_channel_credentials())
        method = self._channel.unary_stream(
            STREAM_METHOD,
            request_serializer=stream_list_pb2.LiveChatMessageListRequest.SerializeToString,
            response_deserializer=stream_list_pb2.LiveChatMessageListResponse.FromString,
        )
        request_values = {"live_chat_id": live_chat_id, "part": ["id", "snippet", "authorDetails"]}
        if page_token:
            request_values["page_token"] = page_token
        request = stream_list_pb2.LiveChatMessageListRequest(**request_values)
        call = method(request, metadata=(("authorization", f"Bearer {credentials.token}"),))
        async for response in call:
            yield MessageToDict(response, preserving_proto_field_name=False)


def _get(value: Any, *names: str) -> Any:
    if isinstance(value, dict):
        for name in names:
            if name in value:
                return value[name]
        return None
    for name in names:
        if hasattr(value, name):
            return getattr(value, name)
    return None


def _classify_stream_error(exc: Exception) -> str:
    code = getattr(exc, "code", None)
    code_name = ""
    if callable(code):
        try:
            code_value = code()
            code_name = getattr(code_value, "name", str(code_value)).upper()
        except Exception:
            code_name = ""
    details = getattr(exc, "details", None)
    try:
        detail_text = str(details() if callable(details) else details or "").lower()
    except Exception:
        detail_text = ""
    combined = f"{code_name} {detail_text} {type(exc).__name__}".lower()
    if "livechatended" in combined or "live chat ended" in combined or "chat is no longer live" in combined or "broadcast expired" in combined:
        return "ended"
    if "pagetokeninvalid" in combined or "page token" in combined and "invalid" in combined:
        return "invalid_page_token"
    if "quotaexceeded" in combined or "dailylimitexceeded" in combined:
        return "daily_quota"
    if "ratelimitexceeded" in combined or "resource_exhausted" in combined or code_name == "RESOURCE_EXHAUSTED":
        return "rate_limited"
    if "unauthenticated" in combined or "invalid credentials" in combined:
        return "unauthenticated"
    return code_name.lower() or type(exc).__name__

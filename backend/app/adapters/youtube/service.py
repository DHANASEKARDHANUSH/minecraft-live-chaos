from __future__ import annotations

import asyncio
import logging
from enum import StrEnum
from typing import Awaitable, Callable

from mlc_backend.models import NormalizedEvent
from mlc_backend.settings import BackendSettings

from .data_api import ActiveBroadcast, YouTubeAPIError, YouTubeChannelSelectionError, YouTubeDataAPI
from .oauth import YouTubeAuthError, YouTubeOAuth
from .streaming import LiveChatEnded, YouTubeLiveChatStreamer, YouTubeQuotaExceeded


class YouTubeAdapterState(StrEnum):
    DISABLED = "disabled"
    NOT_AUTHORIZED = "not_authorized"
    CONNECTING = "connecting"
    WAITING_FOR_BROADCAST = "waiting_for_broadcast"
    STREAMING = "streaming"
    RECONNECTING = "reconnecting"
    ERROR = "error"
    STOPPED = "stopped"


class YouTubeAdapter:
    """Discovers the owner's active broadcast, streams chat and queues normalized events."""

    def __init__(
        self,
        settings: BackendSettings,
        submit_event: Callable[[NormalizedEvent], Awaitable[object]],
        *,
        logger: logging.Logger | None = None,
        oauth: YouTubeOAuth | None = None,
        api: YouTubeDataAPI | None = None,
        streamer_factory: Callable[..., YouTubeLiveChatStreamer] = YouTubeLiveChatStreamer,
    ) -> None:
        self._settings = settings
        self._submit_event = submit_event
        self._logger = logger or logging.getLogger(__name__)
        self.oauth = oauth or YouTubeOAuth(settings.youtube_client_secrets_path, logger=self._logger)
        self._api = api or YouTubeDataAPI(logger=self._logger)
        self._streamer_factory = streamer_factory
        self._state = YouTubeAdapterState.DISABLED if not settings.youtube_enabled else YouTubeAdapterState.STOPPED
        self._channel_id: str | None = None
        self._channel_title: str | None = None
        self._broadcast: ActiveBroadcast | None = None
        self._task: asyncio.Task[None] | None = None
        self._streamer: YouTubeLiveChatStreamer | None = None
        self._stopping = asyncio.Event()
        self._last_error: str | None = None

    @property
    def state(self) -> YouTubeAdapterState:
        return self._state

    @property
    def status(self) -> dict[str, str | None]:
        return {
            "state": self._state.value,
            "channel_id": self._channel_id,
            "channel_title": self._channel_title,
            "broadcast_id": self._broadcast.video_id if self._broadcast else None,
            "broadcast_title": self._broadcast.title if self._broadcast else None,
            "last_error": self._last_error,
        }

    async def start(self) -> None:
        if not self._settings.youtube_enabled:
            self._state = YouTubeAdapterState.DISABLED
            return
        if self._task is not None and not self._task.done():
            return
        try:
            if not await self.oauth.is_authorized():
                self._state = YouTubeAdapterState.NOT_AUTHORIZED
                self._logger.info("YouTube adapter is enabled but has no OAuth grant", extra={"status": self._state.value})
                return
        except YouTubeAuthError as exc:
            self._last_error = str(exc)
            self._state = YouTubeAdapterState.ERROR
            self._logger.error("YouTube secure credential storage unavailable", extra={"status": self._state.value})
            return
        self._stopping.clear()
        self._task = asyncio.create_task(self._run(), name="mlc-youtube-adapter")

    async def stop(self) -> None:
        self._stopping.set()
        if self._streamer is not None:
            await self._streamer.stop()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._state != YouTubeAdapterState.DISABLED:
            self._state = YouTubeAdapterState.STOPPED

    async def _run(self) -> None:
        delay = self._settings.youtube_discovery_interval_seconds
        while not self._stopping.is_set():
            self._state = YouTubeAdapterState.CONNECTING
            try:
                credentials = await self.oauth.get_credentials()
                if self._channel_id is None:
                    channels = await self._api.authenticated_channels(credentials)
                    configured_id = self._settings.youtube_channel_id
                    if configured_id:
                        channel = next((item for item in channels if item.channel_id == configured_id), None)
                        if channel is None:
                            raise YouTubeChannelSelectionError("Configured YouTube channel is not available to this OAuth account.")
                    elif len(channels) == 1:
                        channel = channels[0]
                    else:
                        raise YouTubeChannelSelectionError("This OAuth account owns multiple YouTube channels; set youtube_channel_id in settings.json.")
                    self._channel_id = channel.channel_id
                    self._channel_title = channel.title
                    self._logger.info("Authenticated YouTube channel identified", extra={"channel_id": channel.channel_id})
                self._broadcast = await self._api.active_broadcast(credentials, self._channel_id)
                if self._broadcast is None:
                    self._state = YouTubeAdapterState.WAITING_FOR_BROADCAST
                    self._last_error = None
                    await self._sleep_or_stop(self._settings.youtube_discovery_interval_seconds)
                    continue

                self._logger.info("Active YouTube livestream discovered", extra={"broadcast_id": self._broadcast.video_id})
                self._streamer = self._streamer_factory(
                    self.oauth,
                    self._submit_event,
                    logger=self._logger,
                    minimum_stream_interval_seconds=self._settings.youtube_stream_min_interval_seconds,
                )
                self._state = YouTubeAdapterState.STREAMING
                self._last_error = None
                try:
                    await self._streamer.stream_chat(self._broadcast.live_chat_id)
                except LiveChatEnded:
                    self._logger.info("YouTube broadcast ended; returning to discovery", extra={"broadcast_id": self._broadcast.video_id})
                finally:
                    await self._streamer.stop()
                    self._streamer = None
                    self._broadcast = None
                self._state = YouTubeAdapterState.RECONNECTING
                delay = self._settings.youtube_discovery_interval_seconds
                await self._sleep_or_stop(delay)
            except asyncio.CancelledError:
                raise
            except YouTubeAuthError as exc:
                self._last_error = str(exc)
                self._state = YouTubeAdapterState.NOT_AUTHORIZED
                self._logger.error("YouTube authorization needs attention", extra={"status": self._state.value})
                return
            except YouTubeQuotaExceeded as exc:
                self._last_error = str(exc)
                self._state = YouTubeAdapterState.ERROR
                self._logger.error("YouTube quota is exhausted; adapter stopped until restarted", extra={"status": self._state.value})
                return
            except YouTubeAPIError as exc:
                self._last_error = f"YouTube API error ({exc.status or 'unknown'})."
                if exc.status == 401:
                    self._state = YouTubeAdapterState.NOT_AUTHORIZED
                    self._logger.error("YouTube API rejected the OAuth grant", extra={"status": self._state.value})
                    return
                if exc.reason in {"quotaExceeded", "dailyLimitExceeded", "dailyLimitExceededUnreg"}:
                    self._last_error = "YouTube daily API quota is exhausted; restart the backend after the quota reset."
                    self._state = YouTubeAdapterState.ERROR
                    self._logger.error("YouTube daily quota is exhausted; adapter stopped until restarted", extra={"status": self._state.value})
                    return
                self._state = YouTubeAdapterState.RECONNECTING
                self._logger.warning("YouTube API unavailable; retrying with backoff", extra={"http_status": exc.status, "reason": exc.reason or "unknown"})
                retry_delay = max(30.0, delay) if exc.status == 403 and exc.reason in {"rateLimitExceeded", "quotaExceeded"} else delay
                await self._sleep_or_stop(retry_delay)
                delay = min(max(delay * 2, self._settings.youtube_discovery_interval_seconds), 900)
            except YouTubeChannelSelectionError as exc:
                self._last_error = str(exc)
                self._state = YouTubeAdapterState.ERROR
                self._logger.error("YouTube channel selection is ambiguous or invalid", extra={"status": self._state.value})
                return
            except Exception as exc:
                self._last_error = f"YouTube adapter error ({type(exc).__name__})."
                self._state = YouTubeAdapterState.RECONNECTING
                self._logger.error("Unexpected YouTube adapter failure", extra={"status": type(exc).__name__})
                await self._sleep_or_stop(delay)
                delay = min(max(delay * 2, self._settings.youtube_discovery_interval_seconds), 900)

    async def _sleep_or_stop(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stopping.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass

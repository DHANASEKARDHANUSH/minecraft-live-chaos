from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any, Callable

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


class YouTubeAPIError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None, reason: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.reason = reason


class YouTubeChannelSelectionError(RuntimeError):
    """The authenticated Google account does not identify one unambiguous channel."""


@dataclass(frozen=True, slots=True)
class YouTubeChannel:
    channel_id: str
    title: str


@dataclass(frozen=True, slots=True)
class ActiveBroadcast:
    video_id: str
    title: str
    live_chat_id: str


class YouTubeDataAPI:
    """Small asynchronous facade over Google's official YouTube Data API client."""

    def __init__(
        self,
        *,
        logger: logging.Logger | None = None,
        service_factory: Callable[..., Any] = build,
    ) -> None:
        self._logger = logger or logging.getLogger(__name__)
        self._service_factory = service_factory

    async def authenticated_channels(self, credentials: Credentials) -> list[YouTubeChannel]:
        try:
            return await asyncio.to_thread(self._authenticated_channels_sync, credentials)
        except YouTubeAPIError:
            raise
        except Exception as exc:
            self._raise_safe_api_error(exc)

    async def active_broadcast(self, credentials: Credentials, channel_id: str | None = None) -> ActiveBroadcast | None:
        try:
            return await asyncio.to_thread(self._active_broadcast_sync, credentials, channel_id)
        except YouTubeAPIError:
            raise
        except Exception as exc:
            self._raise_safe_api_error(exc)

    def _service(self, credentials: Credentials) -> Any:
        return self._service_factory("youtube", "v3", credentials=credentials, cache_discovery=False)

    def _authenticated_channels_sync(self, credentials: Credentials) -> list[YouTubeChannel]:
        channels: list[YouTubeChannel] = []
        page_token: str | None = None
        while True:
            parameters: dict[str, Any] = {"part": "id,snippet", "mine": True, "maxResults": 50}
            if page_token:
                parameters["pageToken"] = page_token
            response = self._service(credentials).channels().list(**parameters).execute(num_retries=0)
            for item in response.get("items") or []:
                if item.get("id"):
                    channels.append(YouTubeChannel(channel_id=item["id"],
                        title=(item.get("snippet") or {}).get("title", "YouTube channel")))
            page_token = response.get("nextPageToken")
            if not page_token:
                break
        if not channels:
            raise YouTubeAPIError("No YouTube channel is associated with the authenticated account.")
        return channels

    def _active_broadcast_sync(self, credentials: Credentials, channel_id: str | None) -> ActiveBroadcast | None:
        response = self._service(credentials).liveBroadcasts().list(
            # The API requires exactly one filter among broadcastStatus, id and mine.
            # The active status filter avoids scanning the channel's broadcast history.
            part="id,snippet,status", broadcastStatus="active", maxResults=50,
        ).execute(num_retries=0)
        while True:
            for item in response.get("items") or []:
                snippet = item.get("snippet") or {}
                status = item.get("status") or {}
                live_chat_id = snippet.get("liveChatId")
                item_channel_id = snippet.get("channelId")
                channel_matches = channel_id is None or item_channel_id == channel_id
                if item.get("id") and live_chat_id and channel_matches and status.get("lifeCycleStatus") in {"live", "active"}:
                    return ActiveBroadcast(video_id=item["id"], title=snippet.get("title", "Active livestream"),
                                           live_chat_id=live_chat_id)
            next_page_token = response.get("nextPageToken")
            if not next_page_token:
                break
            response = self._service(credentials).liveBroadcasts().list(
                part="id,snippet,status", broadcastStatus="active", maxResults=50, pageToken=next_page_token,
            ).execute(num_retries=0)
        return None

    def _raise_safe_api_error(self, exc: Exception) -> None:
        if isinstance(exc, HttpError):
            reason = None
            try:
                payload = json.loads(exc.content.decode("utf-8", errors="replace"))
                reason = payload.get("error", {}).get("errors", [{}])[0].get("reason")
            except (ValueError, AttributeError, IndexError, TypeError):
                pass
            self._logger.warning("YouTube Data API request failed", extra={"http_status": exc.status_code, "reason": reason or "unknown"})
            raise YouTubeAPIError("YouTube Data API request failed.", status=exc.status_code, reason=reason) from None
        self._logger.error("YouTube Data API client failed", extra={"status": type(exc).__name__})
        raise YouTubeAPIError("YouTube Data API client failed.") from None

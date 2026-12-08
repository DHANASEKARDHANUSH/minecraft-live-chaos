from __future__ import annotations

import asyncio
import json
import logging
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import Any

from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from mlc_backend.models import NormalizedEvent
from mlc_backend.settings import BackendSettings

from .event_normalizer import TwitchEventNormalizer


EVENTSUB_URL = "wss://eventsub.wss.twitch.tv/ws"
SUBSCRIPTIONS_URL = "https://api.twitch.tv/helix/eventsub/subscriptions"


class TwitchAPIError(RuntimeError):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"Twitch EventSub subscription failed with HTTP {status_code}.")
        self.status_code = status_code


class TwitchRevokedError(RuntimeError):
    pass


class TwitchAdapterState(StrEnum):
    DISABLED = "disabled"
    NOT_AUTHORIZED = "not_authorized"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    ERROR = "error"
    STOPPED = "stopped"


class TwitchAdapter:
    def __init__(
        self,
        settings: BackendSettings,
        submit_event: Callable[[NormalizedEvent], Awaitable[object]],
        *,
        logger: logging.Logger | None = None,
        websocket_connect: Callable[..., Any] = connect,
        subscription_request: Callable[[BackendSettings, str], None] | None = None,
    ) -> None:
        self._settings = settings
        self._submit_event = submit_event
        self._logger = logger or logging.getLogger(__name__)
        self._connect = websocket_connect
        self._subscription_request = subscription_request or _create_subscriptions
        self._normalizer = TwitchEventNormalizer()
        self._state = TwitchAdapterState.DISABLED if not settings.twitch_enabled else TwitchAdapterState.STOPPED
        self._task: asyncio.Task[None] | None = None
        self._stopping = asyncio.Event()
        self._last_error: str | None = None

    @property
    def state(self) -> TwitchAdapterState:
        return self._state

    @property
    def status(self) -> dict[str, str | None]:
        return {"state": self._state.value, "last_error": self._last_error}

    async def start(self) -> None:
        if not self._settings.twitch_enabled:
            self._state = TwitchAdapterState.DISABLED
            return
        if self._task is not None and not self._task.done():
            return
        if not all((self._settings.twitch_client_id, self._settings.twitch_broadcaster_user_id,
                    self._settings.twitch_bot_user_id, self._settings.twitch_access_token)):
            self._state = TwitchAdapterState.NOT_AUTHORIZED
            self._last_error = "Twitch settings or MLC_TWITCH_ACCESS_TOKEN are missing."
            self._logger.error("Twitch adapter is enabled but credentials or user IDs are missing",
                               extra={"status": self._state.value})
            return
        self._stopping.clear()
        self._task = asyncio.create_task(self._run(), name="mlc-twitch-adapter")

    async def stop(self) -> None:
        self._stopping.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._state != TwitchAdapterState.DISABLED:
            self._state = TwitchAdapterState.STOPPED

    async def _run(self) -> None:
        reconnect_url: str | None = None
        subscribe_on_welcome = True
        while not self._stopping.is_set():
            self._state = TwitchAdapterState.CONNECTING
            try:
                async with self._connect(reconnect_url or EVENTSUB_URL, open_timeout=10, ping_interval=20) as websocket:
                    async for raw in websocket:
                        envelope = json.loads(raw)
                        metadata = envelope.get("metadata") if isinstance(envelope, dict) else None
                        payload = envelope.get("payload") if isinstance(envelope, dict) else None
                        message_type = metadata.get("message_type") if isinstance(metadata, dict) else None
                        if message_type == "session_welcome":
                            session = payload.get("session") if isinstance(payload, dict) else None
                            session_id = session.get("id") if isinstance(session, dict) else None
                            if not isinstance(session_id, str) or not session_id:
                                raise ValueError("Twitch EventSub welcome omitted session ID.")
                            if subscribe_on_welcome:
                                await asyncio.to_thread(self._subscription_request, self._settings, session_id)
                            subscribe_on_welcome = True
                            reconnect_url = None
                            self._state = TwitchAdapterState.CONNECTED
                            self._last_error = None
                            self._logger.info("Twitch EventSub session connected", extra={"status": self._state.value})
                        elif message_type == "notification":
                            event = self._normalizer.normalize(envelope)
                            if event is not None:
                                await self._submit_event(event)
                        elif message_type == "session_reconnect":
                            session = payload.get("session") if isinstance(payload, dict) else None
                            reconnect_url = session.get("reconnect_url") if isinstance(session, dict) else None
                            if not isinstance(reconnect_url, str) or not reconnect_url.startswith("wss://"):
                                raise ValueError("Twitch EventSub reconnect URL is invalid.")
                            subscribe_on_welcome = False
                            self._state = TwitchAdapterState.RECONNECTING
                            break
                        elif message_type == "revocation":
                            raise TwitchRevokedError("Twitch revoked an EventSub subscription.")
                if reconnect_url is None and not self._stopping.is_set():
                    raise ConnectionError("Twitch EventSub connection closed.")
            except asyncio.CancelledError:
                raise
            except TwitchAPIError as exc:
                self._last_error = f"Twitch EventSub subscription failed (HTTP {exc.status_code})."
                if exc.status_code in {401, 403}:
                    self._state = TwitchAdapterState.NOT_AUTHORIZED
                    self._logger.error("Twitch EventSub authorization was rejected",
                                       extra={"http_status": exc.status_code})
                    return
                self._state = TwitchAdapterState.RECONNECTING
                self._logger.warning("Twitch EventSub subscription failed",
                                     extra={"http_status": exc.status_code})
                await self._wait_before_retry()
            except TwitchRevokedError:
                self._last_error = "Twitch EventSub authorization was revoked."
                self._state = TwitchAdapterState.NOT_AUTHORIZED
                self._logger.error("Twitch EventSub authorization was revoked")
                return
            except (WebSocketException, json.JSONDecodeError, OSError, RuntimeError, ValueError) as exc:
                self._last_error = f"Twitch EventSub error ({type(exc).__name__})."
                self._state = TwitchAdapterState.RECONNECTING
                self._logger.warning("Twitch EventSub disconnected; reconnecting",
                                     extra={"status": type(exc).__name__})
                reconnect_url = None
                subscribe_on_welcome = True
                await self._wait_before_retry()
            except Exception as exc:
                self._last_error = f"Twitch adapter error ({type(exc).__name__})."
                self._state = TwitchAdapterState.ERROR
                self._logger.exception("Unexpected Twitch adapter failure")
                await self._wait_before_retry()

    async def _wait_before_retry(self) -> None:
        try:
            await asyncio.wait_for(self._stopping.wait(), timeout=5)
        except asyncio.TimeoutError:
            pass


def _create_subscriptions(settings: BackendSettings, session_id: str) -> None:
    token = settings.twitch_access_token
    if token is None:
        raise RuntimeError("Twitch access token is missing.")
    subscriptions = (
        ("channel.chat.message", {"broadcaster_user_id": settings.twitch_broadcaster_user_id,
                                  "user_id": settings.twitch_bot_user_id}),
        ("channel.subscribe", {"broadcaster_user_id": settings.twitch_broadcaster_user_id}),
    )
    for event_type, condition in subscriptions:
        body = json.dumps({
            "type": event_type,
            "version": "1",
            "condition": condition,
            "transport": {"method": "websocket", "session_id": session_id},
        }).encode("utf-8")
        request = urllib.request.Request(
            SUBSCRIPTIONS_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Client-Id": settings.twitch_client_id or "",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                if response.status != 202:
                    raise TwitchAPIError(response.status)
        except urllib.error.HTTPError as exc:
            raise TwitchAPIError(exc.code) from exc

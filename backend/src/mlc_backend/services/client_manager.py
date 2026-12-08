from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from mlc_backend.protocol import ActionAcknowledgement, ActionResult, ExecuteActionRequest, ProtocolCodec, ProtocolError


class FabricDisconnected(ConnectionError):
    pass


class DuplicateRequestId(ValueError):
    pass


class FabricClientManager:
    """Reconnects to the loopback Fabric WebSocket server and correlates action acks."""

    def __init__(
        self,
        url: str,
        connect_timeout: float = 3,
        ack_timeout: float = 10,
        logger: logging.Logger | None = None,
        connector: Callable[..., object] = connect,
    ) -> None:
        self._url = url
        self._connect_timeout = connect_timeout
        self._ack_timeout = ack_timeout
        self._logger = logger or logging.getLogger(__name__)
        self._connector = connector
        self._codec = ProtocolCodec()
        self._pairing_token: str | None = None
        self._state = "disconnected"
        self._socket: ClientConnection | None = None
        self._ready = asyncio.Event()
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._send_lock = asyncio.Lock()
        self._pending: dict[str, asyncio.Future[ActionResult]] = {}

    @property
    def connected(self) -> bool:
        return self._ready.is_set()

    @property
    def state(self) -> str:
        return self._state

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    async def wait_connected(self, timeout: float | None = None) -> None:
        await asyncio.wait_for(self._ready.wait(), timeout=timeout)

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop.clear()
            self._task = asyncio.create_task(self._run(), name="mlc-fabric-websocket")

    def set_pairing_token(self, token: str) -> None:
        if len(token) < 32:
            raise ValueError("Fabric pairing token must contain at least 32 characters.")
        self._pairing_token = token

    async def stop(self) -> None:
        self._stop.set()
        socket = self._socket
        if socket is not None:
            await socket.close(code=1001, reason="Backend shutting down")
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        self._ready.clear()
        self._state = "disconnected"
        self._fail_pending(FabricDisconnected("Backend stopped."))

    async def execute_action(self, request: ExecuteActionRequest) -> ActionResult:
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=self._connect_timeout)
        except asyncio.TimeoutError as exc:
            raise FabricDisconnected("Fabric is not connected.") from exc
        socket = self._socket
        if socket is None or not self._ready.is_set():
            raise FabricDisconnected("Fabric connection was lost before send.")

        request_key = str(request.request_id)
        if request_key in self._pending:
            raise DuplicateRequestId(f"Request ID {request_key} is already pending.")
        future: asyncio.Future[ActionResult] = asyncio.get_running_loop().create_future()
        self._pending[request_key] = future
        try:
            serialized = self._codec.serialize_request(request)
            async with self._send_lock:
                if socket is not self._socket or not socket.state.name == "OPEN":
                    raise FabricDisconnected("Fabric connection was lost before send.")
                await socket.send(serialized)
            return await asyncio.wait_for(future, timeout=self._ack_timeout)
        except (WebSocketException, OSError) as exc:
            raise FabricDisconnected("Fabric connection was lost while sending the action.") from exc
        finally:
            self._pending.pop(request_key, None)
            if not future.done():
                future.cancel()

    async def _run(self) -> None:
        delay = 0.5
        while not self._stop.is_set():
            self._state = "connecting"
            try:
                async with self._connector(
                    self._url,
                    additional_headers={"Authorization": f"Bearer {self._pairing_token}"} if self._pairing_token else None,
                    open_timeout=self._connect_timeout,
                    close_timeout=2,
                    ping_interval=20,
                    ping_timeout=20,
                    max_size=65_536,
                    proxy=None,
                ) as socket:
                    self._socket = socket
                    self._ready.set()
                    self._state = "connected"
                    delay = 0.5
                    self._logger.info("Connected to Fabric WebSocket listener", extra={"status": "connected"})
                    async for raw in socket:
                        self._handle_ack(raw)
            except asyncio.CancelledError:
                raise
            except (OSError, WebSocketException, asyncio.TimeoutError) as exc:
                if not self._stop.is_set():
                    self._logger.warning("Fabric WebSocket unavailable; reconnecting", extra={"status": type(exc).__name__})
            except Exception:
                if not self._stop.is_set():
                    self._logger.exception("Unexpected Fabric WebSocket client failure")
            finally:
                self._ready.clear()
                self._socket = None
                self._fail_pending(FabricDisconnected("Fabric disconnected before returning a terminal acknowledgement."))
                if not self._stop.is_set():
                    self._state = "reconnecting"

            if not self._stop.is_set():
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass
                delay = min(delay * 2, 15.0)
        self._state = "disconnected"

    def _handle_ack(self, raw: str | bytes) -> None:
        try:
            acknowledgement = self._codec.deserialize_ack(raw)
        except ProtocolError:
            self._logger.warning("Rejected malformed Fabric WebSocket message", extra={"status": "invalid_ack"})
            return
        if acknowledgement.request_id is None:
            self._logger.warning("Received uncorrelatable Fabric acknowledgement", extra={"status": acknowledgement.status})
            return
        future = self._pending.get(str(acknowledgement.request_id))
        if future is None:
            self._logger.info("Ignoring acknowledgement for an unknown request", extra={"request_id": acknowledgement.request_id})
            return
        if acknowledgement.status == "accepted":
            return
        if not future.done():
            future.set_result(acknowledgement.as_action_result())

    def _fail_pending(self, error: Exception) -> None:
        for future in tuple(self._pending.values()):
            if not future.done():
                future.set_exception(error)
        self._pending.clear()


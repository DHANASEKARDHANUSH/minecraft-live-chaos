from __future__ import annotations

import asyncio
import json

import pytest
from websockets.asyncio.server import serve

from mlc_backend.protocol import ActionAcknowledgement, ActionType, ProtocolCodec
from mlc_backend.services.client_manager import DuplicateRequestId, FabricClientManager


def _ack(request_id: str, status: str) -> str:
    return ActionAcknowledgement(
        protocolVersion=1,
        type="action.ack",
        requestId=request_id,
        status=status,
        acknowledgedAt="2026-12-08T12:00:00Z",
        reasonCode=None,
        message="ok",
    ).model_dump_json(by_alias=True, exclude_none=True)


@pytest.mark.asyncio
async def test_client_sends_versioned_request_tracks_pending_and_reads_final_ack() -> None:
    accepted_sent = asyncio.Event()
    finish_request = asyncio.Event()
    captured: dict[str, object] = {}

    async def fake_fabric(websocket) -> None:
        captured["authorization"] = websocket.request.headers.get("Authorization")
        raw = await websocket.recv()
        payload = json.loads(raw)
        captured.update(payload)
        request_id = payload["requestId"]
        await websocket.send(_ack(request_id, "accepted"))
        accepted_sent.set()
        await finish_request.wait()
        await websocket.send(_ack(request_id, "completed"))

    async with serve(fake_fabric, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        manager = FabricClientManager(f"ws://127.0.0.1:{port}/minecraft-live-chaos/v1", ack_timeout=3)
        manager.set_pairing_token("test-token-long-enough-to-pass-validation-123")
        await manager.start()
        try:
            await manager.wait_connected(timeout=3)
            request = ProtocolCodec().new_request(ActionType.SPAWN_MOB,
                {"player": "Steve", "entityId": "minecraft:zombie", "count": 1})
            pending = asyncio.create_task(manager.execute_action(request))
            await asyncio.wait_for(accepted_sent.wait(), timeout=3)
            assert manager.pending_count == 1
            assert captured["type"] == "action.request"
            assert captured["action"]["type"] == "SPAWN_MOB"
            assert captured["authorization"] == "Bearer test-token-long-enough-to-pass-validation-123"
            finish_request.set()
            result = await asyncio.wait_for(pending, timeout=3)
            assert result.status == "completed"
            assert manager.pending_count == 0
        finally:
            finish_request.set()
            await manager.stop()


@pytest.mark.asyncio
async def test_client_rejects_duplicate_pending_request_id() -> None:
    received = asyncio.Event()
    release = asyncio.Event()

    async def fake_fabric(websocket) -> None:
        payload = json.loads(await websocket.recv())
        received.set()
        await release.wait()
        await websocket.send(_ack(payload["requestId"], "completed"))

    async with serve(fake_fabric, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        manager = FabricClientManager(f"ws://127.0.0.1:{port}", ack_timeout=3)
        await manager.start()
        try:
            await manager.wait_connected(timeout=3)
            request = ProtocolCodec().new_request(ActionType.LIGHTNING, {"player": "Steve"})
            pending = asyncio.create_task(manager.execute_action(request))
            await asyncio.wait_for(received.wait(), timeout=3)
            with pytest.raises(DuplicateRequestId):
                await manager.execute_action(request)
            release.set()
            assert (await asyncio.wait_for(pending, timeout=3)).status == "completed"
        finally:
            release.set()
            await manager.stop()


@pytest.mark.asyncio
async def test_client_reconnects_after_fabric_socket_disconnect() -> None:
    connections = 0
    reconnected = asyncio.Event()

    async def fake_fabric(websocket) -> None:
        nonlocal connections
        connections += 1
        if connections == 1:
            await websocket.close(code=1012, reason="test restart")
            return
        reconnected.set()
        await websocket.wait_closed()

    async with serve(fake_fabric, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        manager = FabricClientManager(f"ws://127.0.0.1:{port}", connect_timeout=1)
        await manager.start()
        try:
            await asyncio.wait_for(reconnected.wait(), timeout=5)
            await manager.wait_connected(timeout=3)
            assert manager.connected
            assert manager.state == "connected"
        finally:
            await manager.stop()


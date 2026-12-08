from __future__ import annotations

import asyncio
import json

import pytest
from websockets.asyncio.server import serve

from mlc_backend.models import MockEventInput, MockKind
from mlc_backend.protocol import ActionAcknowledgement
from mlc_backend.runtime import BackendRuntime, IngestStatus
from mlc_backend.services.client_manager import FabricClientManager
from mlc_backend.settings import BackendSettings


@pytest.mark.asyncio
async def test_mock_chat_event_runs_through_rules_queue_and_fabric_websocket(tmp_path) -> None:
    received_request: asyncio.Future[dict[str, object]] = asyncio.get_running_loop().create_future()

    async def fake_fabric(websocket) -> None:
        payload = json.loads(await websocket.recv())
        if not received_request.done():
            received_request.set_result(payload)
        await websocket.send(ActionAcknowledgement(
            protocolVersion=1,
            type="action.ack",
            requestId=payload["requestId"],
            status="accepted",
            acknowledgedAt="2026-12-08T12:00:00Z",
        ).model_dump_json(by_alias=True, exclude_none=True))
        await websocket.send(ActionAcknowledgement(
            protocolVersion=1,
            type="action.ack",
            requestId=payload["requestId"],
            status="completed",
            acknowledgedAt="2026-12-08T12:00:01Z",
        ).model_dump_json(by_alias=True, exclude_none=True))

    rule_path = tmp_path / "rules.json"
    rule_path.write_text(json.dumps({"rules": [{
        "id": "youtube-zombie-test", "enabled": True, "platform": "youtube",
        "event_type": "chat.message", "command": "zombie",
        "action": {"type": "SPAWN_TEMPORARY_MOB", "parameters": {
            "player": "{target_player}", "entityId": "minecraft:zombie"}},
    }]}), encoding="utf-8")

    async with serve(fake_fabric, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        settings = BackendSettings(fabric_url=f"ws://127.0.0.1:{port}/minecraft-live-chaos/v1",
                                   pairing_token_file=str(tmp_path / "pairing"), target_player="Alex",
                                   global_cooldown_seconds=0, per_user_cooldown_seconds=0)
        client = FabricClientManager(settings.fabric_url, ack_timeout=3)
        runtime = BackendRuntime(settings, rules_path=rule_path, fabric_client=client)
        await runtime.start()
        try:
            await client.wait_connected(timeout=3)
            result = await runtime.submit_mock(MockEventInput(kind=MockKind.YOUTUBE_CHAT_COMMAND,
                                                               user_id="viewer", display_name="Viewer",
                                                               message="!zombie"))
            assert result.status == IngestStatus.QUEUED
            request = await asyncio.wait_for(received_request, timeout=3)
            assert request["protocolVersion"] == 1
            assert request["type"] == "action.request"
            assert request["action"] == {            "type": "SPAWN_TEMPORARY_MOB", "parameters": {
            "player": "Alex", "entityId": "minecraft:zombie"}}
        finally:
            await runtime.stop()


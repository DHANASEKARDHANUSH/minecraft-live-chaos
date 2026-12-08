from __future__ import annotations

import httpx
import pytest

from mlc_backend.app import create_app
from mlc_backend.runtime import BackendRuntime
from mlc_backend.settings import BackendSettings


class IdleFabricClient:
    connected = False
    state = "disconnected"
    pending_count = 0

    async def start(self) -> None: pass
    async def stop(self) -> None: pass


@pytest.mark.asyncio
async def test_pairing_token_protects_mock_and_control_api(tmp_path) -> None:
    settings = BackendSettings(pairing_token_file=str(tmp_path / "pairing-token"), mock_api_enabled=True)
    runtime = BackendRuntime(settings, fabric_client=IdleFabricClient())
    app = create_app(runtime=runtime)

    async with app.router.lifespan_context(app):
        token = runtime.pairing.load_or_create()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            unauthorized = await client.post("/api/v1/mock/generate", json=["youtube_chat_command"])
            assert unauthorized.status_code == 401

            headers = {"Authorization": f"Bearer {token}"}
            assert (await client.post("/api/v1/pause", headers=headers)).json() == {"status": "paused"}
            generated = await client.post("/api/v1/mock/generate", headers=headers,
                                          json=["youtube_chat_command", "youtube_super_chat"])
            assert generated.status_code == 202
            assert [row["status"] for row in generated.json()] == ["queued", "queued"]
            assert (await client.get("/api/v1/status", headers=headers)).json()["paused"] is True
            assert (await client.get("/health")).status_code == 200


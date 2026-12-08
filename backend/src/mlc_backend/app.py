from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse

from mlc_backend.logging_service import configure_logging
from mlc_backend.mock_generator import MockEventGenerator
from mlc_backend.models import HealthSnapshot, MockEventInput, MockKind
from mlc_backend.runtime import BackendRuntime, IngestStatus
from mlc_backend.settings import BackendSettings, load_settings


def create_app(
    *,
    settings: BackendSettings | None = None,
    rules_path: Path | None = None,
    runtime: BackendRuntime | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_logging()
        service = runtime or BackendRuntime(settings or load_settings(), rules_path=rules_path)
        app.state.runtime = service
        await service.start()
        try:
            yield
        finally:
            await service.stop()

    app = FastAPI(title="Minecraft Live Chaos Backend", version="0.2.0", lifespan=lifespan)

    async def authorized_runtime(
        request: Request,
        authorization: Annotated[str | None, Header()] = None,
    ) -> BackendRuntime:
        service: BackendRuntime = request.app.state.runtime
        candidate = authorization.removeprefix("Bearer ").strip() if authorization else None
        if not service.pairing.verify(candidate):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="A valid pairing token is required.")
        return service

    @app.get("/health")
    async def health(request: Request) -> HealthSnapshot:
        service: BackendRuntime = request.app.state.runtime
        return HealthSnapshot(
            status="ok",
            fabric_connected=service.fabric.connected,
            fabric_state=service.fabric.state,
            pending_requests=service.fabric.pending_count,
            paused=service.scheduler.paused,
            queue=await service.queue.stats(),
        )

    @app.get("/ready")
    async def ready(request: Request) -> JSONResponse:
        service: BackendRuntime = request.app.state.runtime
        result = {"ready": service.fabric.connected, "fabric_state": service.fabric.state}
        return JSONResponse(result, status_code=200 if service.fabric.connected else 503)

    @app.get("/api/v1/status")
    async def status_view(service: Annotated[BackendRuntime, Depends(authorized_runtime)]) -> dict[str, object]:
        return {
            "fabric_connected": service.fabric.connected,
            "fabric_state": service.fabric.state,
            "pending_requests": service.fabric.pending_count,
            "paused": service.scheduler.paused,
            "queue": (await service.queue.stats()).model_dump(),
            "youtube": service.youtube.status,
            "twitch": service.twitch.status,
        }

    @app.post("/api/v1/pause")
    async def pause(service: Annotated[BackendRuntime, Depends(authorized_runtime)]) -> dict[str, str]:
        service.scheduler.pause()
        return {"status": "paused"}

    @app.post("/api/v1/resume")
    async def resume(service: Annotated[BackendRuntime, Depends(authorized_runtime)]) -> dict[str, str]:
        service.scheduler.resume()
        return {"status": "running"}

    @app.post("/api/v1/mock/events", status_code=status.HTTP_202_ACCEPTED)
    async def mock_event(incoming: MockEventInput, service: Annotated[BackendRuntime, Depends(authorized_runtime)]) -> dict[str, str | None]:
        if not service.settings.mock_api_enabled:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mock event API is disabled.")
        result = await service.submit_mock(incoming)
        if result.status in (IngestStatus.DROPPED_FULL, IngestStatus.DROPPED_LOW_PRIORITY):
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=result.status.value)
        return {"status": result.status.value, "event_id": result.event_id}

    @app.post("/api/v1/mock/generate", status_code=status.HTTP_202_ACCEPTED)
    async def generate_mock_events(
        service: Annotated[BackendRuntime, Depends(authorized_runtime)],
        kinds: list[MockKind] | None = Body(default=None),
    ) -> list[dict[str, str | None]]:
        if not service.settings.mock_api_enabled:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mock event API is disabled.")
        samples = MockEventGenerator.samples(kinds)
        results = await service.generate_mock_events(samples)
        return [{"status": result.status.value, "event_id": result.event_id} for result in results]

    return app


app = create_app()


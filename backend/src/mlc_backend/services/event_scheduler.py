from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from mlc_backend.models import NormalizedEvent
from mlc_backend.services.cooldown_manager import CooldownManager
from mlc_backend.services.event_queue import BoundedPriorityEventQueue
from mlc_backend.services.rules_engine import RulesEngine


class EventScheduler:
    def __init__(
        self,
        queue: BoundedPriorityEventQueue,
        rules: RulesEngine,
        cooldowns: CooldownManager,
        client_manager,
        event_ttl_seconds: float,
        logger: logging.Logger | None = None,
    ) -> None:
        self._queue = queue
        self._rules = rules
        self._cooldowns = cooldowns
        self._client = client_manager
        self._ttl = event_ttl_seconds
        self._logger = logger or logging.getLogger(__name__)
        self._resume = asyncio.Event()
        self._resume.set()
        self._task: asyncio.Task[None] | None = None
        self._stopping = asyncio.Event()
        self.processed = 0
        self.expired_while_paused = 0

    @property
    def paused(self) -> bool:
        return not self._resume.is_set()

    def pause(self) -> None:
        self._resume.clear()

    def resume(self) -> None:
        self._resume.set()

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._stopping.clear()
            self._task = asyncio.create_task(self._run(), name="mlc-event-scheduler")

    async def stop(self) -> None:
        self._stopping.set()
        self._resume.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run(self) -> None:
        while not self._stopping.is_set():
            event = await self._queue.get()
            await self._resume.wait()
            deadline = event.received_at + timedelta(seconds=self._ttl)
            if deadline <= datetime.now(UTC):
                self.expired_while_paused += 1
                self._logger.info("Dropped expired paused event", extra={"event_id": event.event_id, "status": "expired"})
                continue
            self.processed += 1
            matches = self._rules.evaluate(event)
            for match in matches:
                allowed, reason = self._cooldowns.acquire(event, match.request.action.type)
                if not allowed:
                    self._logger.info("Event action skipped by cooldown", extra={"event_id": event.event_id, "action_type": match.request.action.type.value, "status": reason})
                    continue
                try:
                    result = await self._client.execute_action(match.request)
                    self._logger.info("Fabric returned action acknowledgement", extra={
                        "event_id": event.event_id,
                        "action_type": match.request.action.type.value,
                        "request_id": result.request_id,
                        "status": result.status,
                    })
                except (asyncio.TimeoutError, ConnectionError, RuntimeError) as exc:
                    self._logger.warning("Could not complete Fabric action request", extra={
                        "event_id": event.event_id,
                        "action_type": match.request.action.type.value,
                        "request_id": match.request.request_id,
                        "status": type(exc).__name__,
                    })


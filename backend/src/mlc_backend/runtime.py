from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.adapters.youtube.service import YouTubeAdapter
from app.adapters.twitch.service import TwitchAdapter
from mlc_backend.models import MockEventInput, NormalizedEvent
from mlc_backend.pairing import PairingService
from mlc_backend.services.client_manager import FabricClientManager
from mlc_backend.services.cooldown_manager import CooldownManager
from mlc_backend.services.deduplication import DeduplicationService
from mlc_backend.services.event_normalizer import EventNormalizer
from mlc_backend.services.event_queue import BoundedPriorityEventQueue, QueuePutResult
from mlc_backend.services.event_scheduler import EventScheduler
from mlc_backend.services.event_validator import EventValidator
from mlc_backend.services.rules_engine import RulesEngine
from mlc_backend.settings import BACKEND_ROOT, CONFIG_DIR, BackendSettings


class IngestStatus(StrEnum):
    QUEUED = "queued"
    DUPLICATE = "duplicate"
    INVALID = "invalid"
    DROPPED_FULL = "dropped_full"
    DROPPED_LOW_PRIORITY = "dropped_low_priority"


@dataclass(frozen=True, slots=True)
class IngestResult:
    status: IngestStatus
    event_id: str | None


class BackendRuntime:
    def __init__(
        self,
        settings: BackendSettings,
        *,
        rules_path: Path | None = None,
        logger: logging.Logger | None = None,
        fabric_client: FabricClientManager | None = None,
    ) -> None:
        self.settings = settings
        self.logger = logger or logging.getLogger("mlc_backend")
        self.pairing = PairingService(settings.token_path)
        self.normalizer = EventNormalizer()
        self.validator = EventValidator(self.logger)
        self.deduplication = DeduplicationService(settings.dedupe_ttl_seconds, settings.dedupe_capacity)
        self.queue = BoundedPriorityEventQueue(settings.queue_capacity, settings.event_ttl_seconds)
        self.rules = RulesEngine.load(rules_path or CONFIG_DIR / "rules.json", settings.target_player, self.logger)
        self.cooldowns = CooldownManager(settings.global_cooldown_seconds, settings.per_user_cooldown_seconds)
        self.fabric = fabric_client or FabricClientManager(
            settings.fabric_url,
            connect_timeout=settings.fabric_connect_timeout_seconds,
            ack_timeout=settings.fabric_ack_timeout_seconds,
            logger=self.logger,
        )
        self.scheduler = EventScheduler(self.queue, self.rules, self.cooldowns, self.fabric,
                                        settings.event_ttl_seconds, self.logger)
        self.youtube = YouTubeAdapter(settings, self.submit_validated, logger=self.logger)
        self.twitch = TwitchAdapter(settings, self.submit_validated, logger=self.logger)
        self._started = False

    async def start(self) -> None:
        if self._started:
            return
        pairing_token = self.pairing.load_or_create()
        if hasattr(self.fabric, "set_pairing_token"):
            self.fabric.set_pairing_token(pairing_token)
        await self.fabric.start()
        await self.scheduler.start()
        await self.youtube.start()
        await self.twitch.start()
        self._started = True
        self.logger.info("Backend services started", extra={"status": "ready"})

    async def stop(self) -> None:
        if not self._started:
            return
        await self.youtube.stop()
        await self.twitch.stop()
        await self.scheduler.stop()
        await self.fabric.stop()
        self._started = False
        self.logger.info("Backend services stopped", extra={"status": "stopped"})

    async def submit(self, value: object) -> IngestResult:
        event = self.validator.validate(value)
        if event is None:
            return IngestResult(IngestStatus.INVALID, None)
        return await self.submit_validated(event)

    async def submit_mock(self, incoming: MockEventInput) -> IngestResult:
        event = self.normalizer.normalize_mock(incoming)
        return await self.submit_validated(event)

    async def submit_validated(self, event: NormalizedEvent) -> IngestResult:
        if not self.deduplication.mark_if_new(event.event_id):
            self.logger.info("Dropped duplicate event", extra={"event_id": event.event_id, "platform": event.platform.value, "status": "duplicate"})
            return IngestResult(IngestStatus.DUPLICATE, str(event.event_id))
        queued = await self.queue.put(event)
        if queued == QueuePutResult.ACCEPTED:
            self.logger.info("Event queued", extra={"event_id": event.event_id, "platform": event.platform.value,
                                                   "event_type": event.event_type.value,
                                                   "queue_size": (await self.queue.stats()).size})
            return IngestResult(IngestStatus.QUEUED, str(event.event_id))
        status = IngestStatus(queued.value)
        self.logger.warning("Event rejected by bounded queue", extra={"event_id": event.event_id,
                                                                       "platform": event.platform.value,
                                                                       "status": status.value})
        return IngestResult(status, str(event.event_id))

    async def generate_mock_events(self, kinds: list[MockEventInput]) -> list[IngestResult]:
        return [await self.submit_mock(event) for event in kinds]


from __future__ import annotations

import logging

from pydantic import ValidationError

from mlc_backend.models import NormalizedEvent


class EventValidator:
    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._logger = logger or logging.getLogger(__name__)

    def validate(self, value: object) -> NormalizedEvent | None:
        try:
            return NormalizedEvent.model_validate(value)
        except ValidationError as exc:
            self._logger.warning("Rejected invalid normalized event", extra={"status": "validation_failed"})
            return None


from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from mlc_backend.models import EventType, NormalizedEvent, Platform
from mlc_backend.protocol import ActionType, ExecuteActionRequest, ProtocolCodec, ProtocolError


class RuleAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: ActionType
    parameters: dict[str, Any]


class ActionRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    enabled: bool = True
    platform: Platform
    event_type: EventType
    command: str | None = None
    priority: int = Field(default=10, ge=0, le=100)
    minimum_value: float | None = Field(default=None, ge=0)
    action: RuleAction


class RuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rules: list[ActionRule]


@dataclass(frozen=True, slots=True)
class RuleMatch:
    rule_id: str
    priority: int
    request: ExecuteActionRequest


class RulesEngine:
    def __init__(self, rules: list[ActionRule], target_player: str, logger: logging.Logger | None = None) -> None:
        self._rules = tuple(rules)
        self._target_player = target_player
        self._codec = ProtocolCodec()
        self._logger = logger or logging.getLogger(__name__)
        ids = [rule.id for rule in rules]
        if len(ids) != len(set(ids)):
            raise ValueError("rule IDs must be unique")

    @classmethod
    def load(cls, path: Path, target_player: str, logger: logging.Logger | None = None) -> RulesEngine:
        raw = json.loads(path.read_text(encoding="utf-8"))
        rule_set = RuleSet.model_validate(raw)
        return cls(rule_set.rules, target_player, logger)

    def evaluate(self, event: NormalizedEvent) -> list[RuleMatch]:
        matches: list[RuleMatch] = []
        for rule in self._rules:
            if not rule.enabled or rule.platform != event.platform or rule.event_type != event.event_type:
                continue
            if rule.command is not None and (event.command or "") != rule.command.lower():
                continue
            if rule.minimum_value is not None and (event.value is None or event.value < rule.minimum_value):
                continue

            parameters = dict(rule.action.parameters)
            if parameters.get("player") == "{target_player}":
                parameters["player"] = self._target_player
            try:
                request = self._codec.new_request(rule.action.type, parameters)
            except ProtocolError as exc:
                self._logger.error("Skipping invalid rule action", extra={"event_id": event.event_id, "status": "invalid_rule"})
                continue
            matches.append(RuleMatch(rule.id, rule.priority, request))
        matches.sort(key=lambda match: (-match.priority, match.rule_id))
        return matches


from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from mlc_backend.models import EventType, Platform
from mlc_backend.services.rules_engine import RuleSet, RulesEngine
from tests.conftest import make_event


def test_rules_match_chat_commands_and_resolve_player() -> None:
    engine = RulesEngine.load(Path(__file__).parents[2] / "config" / "rules.json", "Steve")
    event = make_event(platform=Platform.YOUTUBE, command="zombie")
    matches = engine.evaluate(event)
    assert len(matches) == 1
    assert matches[0].rule_id == "youtube-chat-zombie"
    assert matches[0].request.action.type == "SPAWN_TEMPORARY_MOB"
    assert matches[0].request.action.parameters.player == "Steve"
    assert matches[0].request.action.parameters.entity_id == "minecraft:zombie"


@pytest.mark.parametrize(("platform", "command", "action_type"), [
    (Platform.YOUTUBE, "tnt", "PRIMED_TNT"),
    (Platform.YOUTUBE, "jump", "JUMP_PLAYER"),
    (Platform.TWITCH, "creeper", "SPAWN_TEMPORARY_MOB"),
    (Platform.TWITCH, "dragon", "SPAWN_TEMPORARY_MOB"),
])
def test_default_rules_route_supported_commands(platform: Platform, command: str, action_type: str) -> None:
    engine = RulesEngine.load(Path(__file__).parents[2] / "config" / "rules.json", "Steve")
    matches = engine.evaluate(make_event(platform=platform, command=command))
    assert len(matches) == 1
    assert matches[0].request.action.type == action_type


def test_twitch_subscription_rule_targets_kill_action_without_youtube_subscriber_mapping() -> None:
    engine = RulesEngine.load(Path(__file__).parents[2] / "config" / "rules.json", "Steve")
    twitch = engine.evaluate(make_event(platform=Platform.TWITCH, event_type=EventType.SUBSCRIPTION_NEW))
    youtube = engine.evaluate(make_event(platform=Platform.YOUTUBE, event_type=EventType.SUBSCRIPTION_NEW))
    assert len(twitch) == 1
    assert twitch[0].request.action.type == "KILL_PLAYER"
    assert youtube == []


def test_rules_match_platform_event_type_and_minimum_value() -> None:
    rules = RuleSet.model_validate({"rules": [{
        "id": "yt-superchat-min", "enabled": True, "platform": "youtube", "event_type": "donation.new",
        "minimum_value": 10,
        "action": {"type": "SPAWN_MOB", "parameters": {
            "player": "{target_player}", "entityId": "minecraft:pig", "count": 1}},
    }]})
    engine = RulesEngine(rules.rules, "Alex")
    assert engine.evaluate(make_event(platform=Platform.YOUTUBE, event_type=EventType.DONATION_NEW, value=5)) == []
    matched = engine.evaluate(make_event(platform=Platform.YOUTUBE, event_type=EventType.DONATION_NEW, value=15))
    assert len(matched) == 1
    assert matched[0].request.action.parameters.player == "Alex"


def test_rule_configuration_rejects_unknown_actions() -> None:
    with pytest.raises(ValidationError):
        RuleSet.model_validate({"rules": [{
            "id": "unsafe", "platform": "youtube", "event_type": "chat.message",
            "action": {"type": "EXECUTE_CODE", "parameters": {"code": "..."}},
        }]})


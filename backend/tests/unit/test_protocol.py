from __future__ import annotations

import json
from uuid import UUID

import pytest

from mlc_backend.protocol import ActionAcknowledgement, ActionType, ProtocolCodec, ProtocolError


def test_serializes_action_in_fabric_wire_shape() -> None:
    request_id = UUID("d9b31993-6360-4bb1-a079-10a17a5800cf")
    request = ProtocolCodec().new_request(ActionType.SPAWN_MOB,
        {"player": "Steve", "entityId": "minecraft:zombie", "count": 2}, request_id=request_id)
    payload = json.loads(ProtocolCodec.serialize_request(request))
    assert payload["protocolVersion"] == 1
    assert payload["type"] == "action.request"
    assert payload["requestId"] == str(request_id)
    assert payload["action"] == {"type": "SPAWN_MOB", "parameters": {
        "player": "Steve", "entityId": "minecraft:zombie", "count": 2}}


@pytest.mark.parametrize("action_type,parameters", [
    ("KILL_PLAYER", {"player": "Steve"}),
    ("SPAWN_TEMPORARY_MOB", {"player": "Steve", "entityId": "minecraft:zombie"}),
    ("PRIMED_TNT", {"player": "Steve"}),
    ("JUMP_PLAYER", {"player": "Steve"}),
    ("EXPLOSION", {"player": "Steve", "radius": 1.5}),
    ("POTION_EFFECT", {"player": "Steve", "effectId": "minecraft:speed", "durationTicks": 200, "amplifier": 0}),
    ("LIGHTNING", {"player": "Steve"}),
])
def test_validates_all_supported_action_shapes(action_type: str, parameters: dict[str, object]) -> None:
    request = ProtocolCodec().new_request(action_type, parameters)
    assert request.action.type == action_type


def test_rejects_unknown_actions_and_bad_parameters() -> None:
    codec = ProtocolCodec()
    with pytest.raises(ProtocolError):
        codec.new_request("RUN_JAVA", {"class": "java.lang.Runtime"})
    with pytest.raises(ProtocolError):
        codec.new_request(ActionType.SPAWN_MOB, {"player": "Steve", "entityId": "EntityType.ZOMBIE", "count": 1})
    with pytest.raises(ProtocolError):
        codec.new_request(ActionType.EXPLOSION, {"player": "Steve", "radius": 5})
    with pytest.raises(ProtocolError):
        codec.new_request(ActionType.SPAWN_TEMPORARY_MOB,
                          {"player": "Steve", "entityId": "java.lang.Runtime"})


def test_deserializes_fabric_accepted_and_action_result_acknowledgements() -> None:
    ack = ProtocolCodec.deserialize_ack(json.dumps({
        "protocolVersion": 1,
        "type": "action.ack",
        "requestId": "d9b31993-6360-4bb1-a079-10a17a5800cf",
        "status": "completed",
        "acknowledgedAt": "2026-12-08T12:00:00Z",
        "reasonCode": None,
        "message": "Spawned 1 mob(s).",
    }))
    assert ack.status == "completed"
    assert ack.request_id == UUID("d9b31993-6360-4bb1-a079-10a17a5800cf")


def test_rejects_wrong_ack_version_and_unknown_fields() -> None:
    base = {"protocolVersion": 2, "type": "action.ack", "requestId": None,
            "status": "completed", "acknowledgedAt": "2026-12-08T12:00:00Z"}
    with pytest.raises(ProtocolError):
        ProtocolCodec.deserialize_ack(json.dumps(base))
    base["protocolVersion"] = 1
    base["source"] = "untrusted"
    with pytest.raises(ProtocolError):
        ProtocolCodec.deserialize_ack(json.dumps(base))


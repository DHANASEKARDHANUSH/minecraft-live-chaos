from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal, Union
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError


PROTOCOL_VERSION = 1


class ActionType(StrEnum):
    SPAWN_MOB = "SPAWN_MOB"
    SPAWN_TEMPORARY_MOB = "SPAWN_TEMPORARY_MOB"
    PRIMED_TNT = "PRIMED_TNT"
    JUMP_PLAYER = "JUMP_PLAYER"
    KILL_PLAYER = "KILL_PLAYER"
    EXPLOSION = "EXPLOSION"
    POTION_EFFECT = "POTION_EFFECT"
    LIGHTNING = "LIGHTNING"


class WireModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, str_strip_whitespace=True)


class SpawnMobParameters(WireModel):
    player: str = Field(pattern=r"^[A-Za-z0-9_]{1,16}$")
    entity_id: str = Field(alias="entityId", pattern=r"^[a-z0-9_.-]+:[a-z0-9/._-]+$", max_length=128)
    count: int = Field(ge=1, le=10)


class TemporaryMobParameters(WireModel):
    player: str = Field(pattern=r"^[A-Za-z0-9_]{1,16}$")
    entity_id: str = Field(alias="entityId", pattern=r"^[a-z0-9_.-]+:[a-z0-9/._-]+$", max_length=128)


class KillPlayerParameters(WireModel):
    player: str = Field(pattern=r"^[A-Za-z0-9_]{1,16}$")


class ExplosionParameters(WireModel):
    player: str = Field(pattern=r"^[A-Za-z0-9_]{1,16}$")
    radius: float = Field(ge=0.5, le=4.0, allow_inf_nan=False)


class PotionEffectParameters(WireModel):
    player: str = Field(pattern=r"^[A-Za-z0-9_]{1,16}$")
    effect_id: str = Field(alias="effectId", pattern=r"^[a-z0-9_.-]+:[a-z0-9/._-]+$", max_length=128)
    duration_ticks: int = Field(alias="durationTicks", ge=20, le=12_000)
    amplifier: int = Field(ge=0, le=4)


class LightningParameters(WireModel):
    player: str = Field(pattern=r"^[A-Za-z0-9_]{1,16}$")


class PlayerOnlyParameters(WireModel):
    player: str = Field(pattern=r"^[A-Za-z0-9_]{1,16}$")


class SpawnMobAction(WireModel):
    type: Literal[ActionType.SPAWN_MOB]
    parameters: SpawnMobParameters


class KillPlayerAction(WireModel):
    type: Literal[ActionType.KILL_PLAYER]
    parameters: KillPlayerParameters


class TemporaryMobAction(WireModel):
    type: Literal[ActionType.SPAWN_TEMPORARY_MOB]
    parameters: TemporaryMobParameters


class PrimedTntAction(WireModel):
    type: Literal[ActionType.PRIMED_TNT]
    parameters: PlayerOnlyParameters


class JumpPlayerAction(WireModel):
    type: Literal[ActionType.JUMP_PLAYER]
    parameters: PlayerOnlyParameters


class ExplosionAction(WireModel):
    type: Literal[ActionType.EXPLOSION]
    parameters: ExplosionParameters


class PotionEffectAction(WireModel):
    type: Literal[ActionType.POTION_EFFECT]
    parameters: PotionEffectParameters


class LightningAction(WireModel):
    type: Literal[ActionType.LIGHTNING]
    parameters: LightningParameters


WireAction = Annotated[
    Union[
        SpawnMobAction,
        TemporaryMobAction,
        PrimedTntAction,
        JumpPlayerAction,
        KillPlayerAction,
        ExplosionAction,
        PotionEffectAction,
        LightningAction,
    ],
    Field(discriminator="type"),
]
ACTION_ADAPTER = TypeAdapter(WireAction)


class ExecuteActionRequest(WireModel):
    protocol_version: Literal[PROTOCOL_VERSION] = Field(alias="protocolVersion")
    type: Literal["action.request"]
    request_id: UUID = Field(alias="requestId")
    created_at: datetime = Field(alias="createdAt")
    action: WireAction


class ActionAcknowledgement(WireModel):
    protocol_version: Literal[PROTOCOL_VERSION] = Field(alias="protocolVersion")
    type: Literal["action.ack"]
    request_id: UUID | None = Field(default=None, alias="requestId")
    status: Literal["accepted", "rejected", "completed", "failed"]
    acknowledged_at: datetime = Field(alias="acknowledgedAt")
    reason_code: str | None = Field(default=None, alias="reasonCode", max_length=64)
    message: str | None = Field(default=None, max_length=256)

    def as_action_result(self) -> ActionResult:
        if self.status == "accepted":
            raise ValueError("accepted is an intermediate acknowledgement, not a terminal action result")
        return ActionResult(
            request_id=self.request_id,
            status=self.status,
            reason_code=self.reason_code,
            message=self.message,
            acknowledged_at=self.acknowledged_at,
        )


class ActionResult(WireModel):
    """Backend's normalized result for the Fabric wire-level action.ack response."""

    type: Literal["ACTION_RESULT"] = "ACTION_RESULT"
    request_id: UUID | None
    status: Literal["rejected", "completed", "failed"]
    reason_code: str | None = None
    message: str | None = None
    acknowledged_at: datetime


class ProtocolError(ValueError):
    """An inbound/outbound object does not match the negotiated wire version."""


class ProtocolCodec:
    def new_request(
        self,
        action_type: ActionType | str,
        parameters: dict[str, object],
        *,
        request_id: UUID | None = None,
    ) -> ExecuteActionRequest:
        try:
            action = ACTION_ADAPTER.validate_python({"type": action_type, "parameters": parameters})
            return ExecuteActionRequest(
                protocolVersion=PROTOCOL_VERSION,
                type="action.request",
                requestId=request_id or uuid4(),
                createdAt=datetime.now(UTC),
                action=action,
            )
        except (ValidationError, ValueError, TypeError) as exc:
            raise ProtocolError(f"Invalid action request: {exc}") from exc

    @staticmethod
    def serialize_request(request: ExecuteActionRequest) -> str:
        return request.model_dump_json(by_alias=True, exclude_none=True)

    @staticmethod
    def deserialize_ack(raw: str | bytes) -> ActionAcknowledgement:
        try:
            return ActionAcknowledgement.model_validate_json(raw)
        except ValidationError as exc:
            raise ProtocolError(f"Invalid Fabric acknowledgement: {exc}") from exc


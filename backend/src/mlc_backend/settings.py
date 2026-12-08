from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


BACKEND_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = Path(__file__).resolve().parent
PACKAGE_DEFAULTS_DIR = PACKAGE_DIR / "defaults"


def application_data_dir() -> Path:
    override = os.environ.get("MLC_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "MinecraftLiveChaos"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "MinecraftLiveChaos"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "minecraft-live-chaos"


SOURCE_CONFIG_DIR = BACKEND_ROOT / "config"
APP_DATA_DIR = BACKEND_ROOT if (SOURCE_CONFIG_DIR / "settings.json").is_file() else application_data_dir()
CONFIG_DIR = SOURCE_CONFIG_DIR if APP_DATA_DIR == BACKEND_ROOT else APP_DATA_DIR / "config"


def ensure_config_files(config_dir: Path = CONFIG_DIR) -> None:
    config_dir.mkdir(parents=True, exist_ok=True)
    for filename in ("settings.json", "rules.json"):
        target = config_dir / filename
        if not target.exists():
            default = PACKAGE_DEFAULTS_DIR / filename
            if default.is_file():
                shutil.copyfile(default, target)


class BackendSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fabric_url: str = "ws://127.0.0.1:8765/minecraft-live-chaos/v1"
    http_host: str = "127.0.0.1"
    http_port: int = Field(default=8787, ge=1024, le=65535)
    pairing_token_file: str = ".data/pairing-token"
    target_player: str = Field(default="Steve", pattern=r"^[A-Za-z0-9_]{1,16}$")
    queue_capacity: int = Field(default=128, ge=1, le=10000)
    event_ttl_seconds: float = Field(default=30, ge=1, le=3600)
    dedupe_ttl_seconds: float = Field(default=900, ge=1, le=86400)
    dedupe_capacity: int = Field(default=10000, ge=100, le=1_000_000)
    global_cooldown_seconds: float = Field(default=0, ge=0, le=3600)
    per_user_cooldown_seconds: float = Field(default=5, ge=0, le=86400)
    fabric_connect_timeout_seconds: float = Field(default=3, ge=0.1, le=120)
    fabric_ack_timeout_seconds: float = Field(default=10, ge=0.1, le=300)
    mock_api_enabled: bool = True
    youtube_enabled: bool = False
    youtube_channel_id: str | None = Field(default=None, min_length=3, max_length=128)
    youtube_client_secrets_file: str = ".secrets/youtube-oauth-client.json"
    youtube_discovery_interval_seconds: float = Field(default=60, ge=30, le=3600)
    youtube_stream_min_interval_seconds: float = Field(default=60, ge=10, le=3600)
    twitch_enabled: bool = False
    twitch_client_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9]{1,128}$")
    twitch_broadcaster_user_id: str | None = Field(default=None, pattern=r"^\d{1,20}$")
    twitch_bot_user_id: str | None = Field(default=None, pattern=r"^\d{1,20}$")

    @field_validator("http_host")
    @classmethod
    def http_api_must_bind_to_loopback(cls, value: str) -> str:
        if value not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("HTTP API host must be loopback-only")
        return value

    @field_validator("fabric_url")
    @classmethod
    def fabric_url_must_be_local_websocket(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme not in {"ws", "wss"} or parsed.hostname not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("Fabric URL must use WebSocket and a loopback host")
        return value

    @model_validator(mode="after")
    def twitch_chat_user_matches_broadcaster_grant(self) -> BackendSettings:
        if (self.twitch_enabled and self.twitch_broadcaster_user_id is not None
                and self.twitch_bot_user_id is not None
                and self.twitch_broadcaster_user_id != self.twitch_bot_user_id):
            raise ValueError("Twitch currently uses one broadcaster OAuth grant; bot and broadcaster user IDs must match.")
        return self

    @property
    def token_path(self) -> Path:
        path = Path(self.pairing_token_file)
        return path if path.is_absolute() else APP_DATA_DIR / path

    @property
    def youtube_client_secrets_path(self) -> Path:
        path = Path(self.youtube_client_secrets_file)
        return path if path.is_absolute() else APP_DATA_DIR / path

    @property
    def twitch_access_token(self) -> str | None:
        token = os.environ.get("MLC_TWITCH_ACCESS_TOKEN")
        return token.strip() if token and token.strip() else None


def load_settings(path: Path | None = None) -> BackendSettings:
    config_path = path or CONFIG_DIR / "settings.json"
    if path is None:
        ensure_config_files(CONFIG_DIR)
    data = json.loads(config_path.read_text(encoding="utf-8"))
    return BackendSettings.model_validate(data)


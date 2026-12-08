from __future__ import annotations

import secrets
from pathlib import Path


class PairingService:
    """Owns the backend's random token for local mock/control API requests."""

    def __init__(self, token_path: Path) -> None:
        self._path = token_path
        self._token: str | None = None

    def load_or_create(self) -> str:
        if self._token is not None:
            return self._token
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if self._path.exists():
            token = self._path.read_text(encoding="utf-8").strip()
            if len(token) >= 32:
                self._token = token
                return token
        token = secrets.token_urlsafe(32)
        temporary_path = self._path.with_suffix(self._path.suffix + ".tmp")
        temporary_path.write_text(token + "\n", encoding="utf-8")
        try:
            temporary_path.chmod(0o600)
        except OSError:
            pass
        temporary_path.replace(self._path)
        try:
            self._path.chmod(0o600)
        except OSError:
            pass
        self._token = token
        return token

    def verify(self, candidate: str | None) -> bool:
        if candidate is None:
            return False
        return secrets.compare_digest(self.load_or_create(), candidate)


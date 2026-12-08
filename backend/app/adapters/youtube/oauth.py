from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
import keyring


YOUTUBE_READONLY_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
SCOPES = [YOUTUBE_READONLY_SCOPE]
KEYRING_SERVICE = "minecraft-live-chaos/youtube"
KEYRING_USERNAME = "oauth-credentials-v1"


class YouTubeAuthError(RuntimeError):
    """Safe-to-display YouTube authorization failure; never contains token data."""


class YouTubeOAuth:
    def __init__(
        self,
        client_secrets_path: Path,
        *,
        logger: logging.Logger | None = None,
        keyring_module: Any = keyring,
    ) -> None:
        self._client_secrets_path = client_secrets_path
        self._logger = logger or logging.getLogger(__name__)
        self._keyring = keyring_module

    async def authorize(self) -> None:
        await asyncio.to_thread(self._authorize_sync)

    async def get_credentials(self) -> Credentials:
        return await asyncio.to_thread(self._get_credentials_sync)

    async def revoke(self) -> None:
        await asyncio.to_thread(self._revoke_sync)

    async def is_authorized(self) -> bool:
        return await asyncio.to_thread(self._load_credentials_json) is not None

    def _authorize_sync(self) -> None:
        if not self._client_secrets_path.is_file():
            raise YouTubeAuthError(
                "OAuth client file is missing. Create a Desktop app OAuth client and place its JSON at the configured path."
            )
        self._ensure_secure_keyring()
        try:
            flow = InstalledAppFlow.from_client_secrets_file(str(self._client_secrets_path), scopes=SCOPES)
            credentials = flow.run_local_server(
                host="127.0.0.1",
                port=0,
                open_browser=True,
                access_type="offline",
                prompt="consent",
                authorization_prompt_message="Open this URL to authorize Minecraft Live Chaos: {url}",
                success_message="YouTube authorization completed. You can close this browser window.",
            )
            if not credentials.refresh_token:
                raise YouTubeAuthError("Google did not return a refresh token. Revoke the app grant and authorize again.")
            self._save_credentials(credentials)
            self._logger.info("YouTube OAuth authorization completed", extra={"status": "authorized"})
        except YouTubeAuthError:
            raise
        except Exception as exc:
            self._logger.error("YouTube OAuth authorization failed", extra={"status": type(exc).__name__})
            raise YouTubeAuthError("YouTube OAuth authorization failed. Check the OAuth client configuration and try again.") from None

    def _get_credentials_sync(self) -> Credentials:
        raw = self._load_credentials_json()
        if raw is None:
            raise YouTubeAuthError("YouTube is not authorized. Run `mlc-backend youtube-auth` first.")
        try:
            credentials = Credentials.from_authorized_user_info(json.loads(raw), scopes=SCOPES)
            if credentials.expired or not credentials.token:
                if not credentials.refresh_token:
                    raise YouTubeAuthError("Stored YouTube authorization cannot be refreshed. Authorize again.")
                credentials.refresh(Request())
                self._save_credentials(credentials)
            return credentials
        except YouTubeAuthError:
            raise
        except Exception as exc:
            self._logger.error("Could not refresh YouTube OAuth credentials", extra={"status": type(exc).__name__})
            raise YouTubeAuthError("YouTube authorization expired or was revoked. Run `mlc-backend youtube-auth` again.") from None

    def _revoke_sync(self) -> None:
        raw = self._load_credentials_json()
        if raw is None:
            return
        try:
            from requests import post

            info = json.loads(raw)
            token = info.get("refresh_token") or info.get("token")
            if not token:
                raise YouTubeAuthError("Stored YouTube authorization has no revocable token.")
            response = post("https://oauth2.googleapis.com/revoke", data={"token": token}, timeout=15)
            if response.status_code >= 400:
                raise YouTubeAuthError("Google rejected the revocation request; stored credentials were retained.")
            self._ensure_secure_keyring()
            self._keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
            self._logger.info("YouTube OAuth grant revoked", extra={"status": "revoked"})
        except YouTubeAuthError:
            raise
        except Exception as exc:
            self._logger.error("YouTube OAuth revocation failed", extra={"status": type(exc).__name__})
            raise YouTubeAuthError("YouTube OAuth revocation failed; stored credentials were retained.") from None

    def _save_credentials(self, credentials: Credentials) -> None:
        self._ensure_secure_keyring()
        try:
            self._keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, credentials.to_json())
        except Exception as exc:
            self._logger.error("Secure credential storage failed", extra={"status": type(exc).__name__})
            raise YouTubeAuthError("Could not store credentials in the operating system keyring.") from None

    def _load_credentials_json(self) -> str | None:
        self._ensure_secure_keyring()
        try:
            return self._keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
        except Exception as exc:
            self._logger.error("Could not read credentials from operating system keyring", extra={"status": type(exc).__name__})
            raise YouTubeAuthError("Could not read credentials from the operating system keyring.") from None

    def _ensure_secure_keyring(self) -> None:
        try:
            backend = self._keyring.get_keyring()
            module = type(backend).__module__.lower()
            if float(getattr(backend, "priority", 0)) <= 0 or module.startswith("keyrings.alt") or "plaintext" in type(backend).__name__.lower():
                raise YouTubeAuthError("No secure operating system keyring is available; OAuth credentials will not be written to a plain-text store.")
        except YouTubeAuthError:
            raise
        except Exception:
            raise YouTubeAuthError("No secure operating system keyring is available for OAuth credentials.") from None

from __future__ import annotations

import json
from pathlib import Path

import pytest
from google.oauth2.credentials import Credentials

from app.adapters.youtube import oauth as oauth_module
from app.adapters.youtube.oauth import KEYRING_SERVICE, KEYRING_USERNAME, SCOPES, YouTubeAuthError, YouTubeOAuth


class FakeKeyring:
    priority = 1

    def __init__(self) -> None:
        self.value = None
        self.deleted = False

    def get_keyring(self):
        return self

    def get_password(self, service, username):
        return self.value

    def set_password(self, service, username, value):
        self.value = value

    def delete_password(self, service, username):
        self.deleted = True
        self.value = None


def _credentials(**overrides) -> Credentials:
    values = {"token": "access-secret", "refresh_token": "refresh-secret",
              "token_uri": "https://oauth2.googleapis.com/token", "client_id": "client-id",
              "client_secret": "client-secret", "scopes": SCOPES}
    values.update(overrides)
    return Credentials(**values)


@pytest.mark.asyncio
async def test_desktop_oauth_flow_stores_credentials_in_os_keyring(tmp_path: Path, monkeypatch) -> None:
    client_file = tmp_path / "client.json"
    client_file.write_text("{}", encoding="utf-8")
    keyring = FakeKeyring()
    calls = {}

    class Flow:
        def run_local_server(self, **kwargs):
            calls.update(kwargs)
            return _credentials()

    monkeypatch.setattr(oauth_module.InstalledAppFlow, "from_client_secrets_file",
                        lambda filename, scopes: Flow())
    oauth = YouTubeOAuth(client_file, keyring_module=keyring)
    await oauth.authorize()
    assert json.loads(keyring.value)["refresh_token"] == "refresh-secret"
    assert calls["host"] == "127.0.0.1"
    assert calls["access_type"] == "offline"
    assert calls["prompt"] == "consent"
    assert await oauth.is_authorized()


@pytest.mark.asyncio
async def test_expired_access_token_refreshes_and_persists_updated_credentials(monkeypatch, tmp_path: Path) -> None:
    keyring = FakeKeyring()
    keyring.value = json.dumps({
        "token": None, "refresh_token": "refresh-secret", "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "client-id", "client_secret": "client-secret", "scopes": SCOPES,
        "expiry": "2000-01-01T00:00:00Z",
    })

    def refresh(self, request):
        self.token = "new-access-token"
        self.expiry = None

    monkeypatch.setattr(Credentials, "refresh", refresh)
    oauth = YouTubeOAuth(tmp_path / "client.json", keyring_module=keyring)
    credentials = await oauth.get_credentials()
    assert credentials.token == "new-access-token"
    assert json.loads(keyring.value)["token"] == "new-access-token"


@pytest.mark.asyncio
async def test_revoke_calls_google_and_deletes_local_keyring_credentials(monkeypatch, tmp_path: Path) -> None:
    keyring = FakeKeyring()
    keyring.value = _credentials().to_json()
    calls = {}

    class Response:
        status_code = 200

    def fake_post(url, data, timeout):
        calls.update(url=url, data=data, timeout=timeout)
        return Response()

    monkeypatch.setattr("requests.post", fake_post)
    oauth = YouTubeOAuth(tmp_path / "client.json", keyring_module=keyring)
    await oauth.revoke()
    assert calls["url"] == "https://oauth2.googleapis.com/revoke"
    assert calls["data"]["token"] == "refresh-secret"
    assert keyring.deleted


@pytest.mark.asyncio
async def test_refuses_plaintext_keyring_and_missing_oauth_file(tmp_path: Path) -> None:
    unsafe = FakeKeyring()
    unsafe.priority = 0
    oauth = YouTubeOAuth(tmp_path / "missing-client.json", keyring_module=unsafe)
    with pytest.raises(YouTubeAuthError, match="OAuth client file is missing"):
        await oauth.authorize()
    with pytest.raises(YouTubeAuthError, match="secure operating system keyring"):
        await oauth.is_authorized()


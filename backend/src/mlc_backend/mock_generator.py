from __future__ import annotations

import argparse
import asyncio
import json
import urllib.error
import urllib.request
from pathlib import Path

from mlc_backend.models import MockEventInput, MockKind
from mlc_backend.settings import load_settings


class MockEventGenerator:
    @staticmethod
    def samples(kinds: list[MockKind] | None = None) -> list[MockEventInput]:
        examples = {
            MockKind.YOUTUBE_CHAT_COMMAND: MockEventInput(kind=MockKind.YOUTUBE_CHAT_COMMAND,
                user_id="yt-viewer-1", display_name="YouTubeViewer", message="!zombie"),
            MockKind.YOUTUBE_SUPER_CHAT: MockEventInput(kind=MockKind.YOUTUBE_SUPER_CHAT,
                user_id="yt-supporter-2", display_name="SuperChatter", message="Keep it up!", amount=5.00, currency="USD"),
            MockKind.YOUTUBE_MEMBERSHIP: MockEventInput(kind=MockKind.YOUTUBE_MEMBERSHIP,
                user_id="yt-member-3", display_name="NewMember", message="joined the channel"),
            MockKind.TWITCH_CHAT_COMMAND: MockEventInput(kind=MockKind.TWITCH_CHAT_COMMAND,
                user_id="tw-viewer-4", display_name="TwitchViewer", message="jump"),
            MockKind.TWITCH_SUBSCRIPTION: MockEventInput(kind=MockKind.TWITCH_SUBSCRIPTION,
                user_id="tw-subscriber-5", display_name="TwitchSubscriber"),
        }
        selected = kinds or list(MockKind)
        return [examples[kind].model_copy(deep=True) for kind in selected]


def _post_events(api_url: str, token: str, kinds: list[MockKind] | None) -> dict[str, object]:
    payload = json.dumps([kind.value for kind in kinds] if kinds else None).encode("utf-8")
    request = urllib.request.Request(
        api_url.rstrip("/") + "/api/v1/mock/generate",
        data=payload if kinds else b"null",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Send credential-free mock livestream events to the running backend.")
    parser.add_argument("--api-url", default="http://127.0.0.1:8787")
    parser.add_argument("--token-file", type=Path, default=load_settings().token_path)
    parser.add_argument("--kind", choices=[kind.value for kind in MockKind], action="append")
    args = parser.parse_args()
    token = args.token_file.read_text(encoding="utf-8").strip()
    kinds = [MockKind(value) for value in args.kind] if args.kind else None
    try:
        result = asyncio.run(asyncio.to_thread(_post_events, args.api_url, token, kinds))
    except urllib.error.URLError as exc:
        parser.error(f"Could not reach backend API: {exc.reason}")
    print(json.dumps(result, indent=2))


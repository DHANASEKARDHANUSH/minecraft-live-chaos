from __future__ import annotations

import argparse
import asyncio

import uvicorn

from mlc_backend.pairing import PairingService
from mlc_backend.logging_service import configure_logging
from mlc_backend.settings import load_settings
from app.adapters.youtube.oauth import YouTubeOAuth


def main() -> None:
    parser = argparse.ArgumentParser(description="Run or inspect Minecraft Live Chaos backend services.")
    subcommands = parser.add_subparsers(dest="command")
    run_parser = subcommands.add_parser("run", help="start local HTTP API and Fabric WebSocket client")
    run_parser.add_argument("--host")
    run_parser.add_argument("--port", type=int)
    subcommands.add_parser("token", help="show the local backend pairing token")
    subcommands.add_parser("youtube-auth", help="authorize the authenticated YouTube channel")
    subcommands.add_parser("youtube-revoke", help="revoke and remove the stored YouTube OAuth grant")
    args = parser.parse_args()
    settings = load_settings()

    if args.command == "token":
        print(PairingService(settings.token_path).load_or_create())
        return

    if args.command in {"youtube-auth", "youtube-revoke"}:
        configure_logging()
        oauth = YouTubeOAuth(settings.youtube_client_secrets_path)
        try:
            if args.command == "youtube-auth":
                asyncio.run(oauth.authorize())
                print("YouTube authorization stored in the operating system keyring.")
            else:
                asyncio.run(oauth.revoke())
                print("YouTube authorization revoked and local credentials removed.")
        except RuntimeError as exc:
            parser.error(str(exc))
        return

    uvicorn.run("mlc_backend.app:app", host=getattr(args, "host", None) or settings.http_host,
                port=getattr(args, "port", None) or settings.http_port, log_config=None)


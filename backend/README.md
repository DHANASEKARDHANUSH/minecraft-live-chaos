# Minecraft Live Chaos backend

The backend normalizes YouTube and Twitch events, validates and deduplicates them, queues them by priority, evaluates rules and sends bounded action requests to the Fabric mod. Both live adapters are opt-in; credential-free mock events require no platform credentials.

## Run with Python 3.12+

From this directory in PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\mlc-backend run
```

The service binds to `127.0.0.1:8787` and tries to connect to the Fabric listener at `ws://127.0.0.1:8765/minecraft-live-chaos/v1`. Start the Minecraft world/server with the Fabric mod installed. Change `target_player` in `config/settings.json` to an online Minecraft username before triggering rules.

On first startup the backend creates a random pairing token in its private application data directory (`backend/.data/` in a source checkout; `%APPDATA%\MinecraftLiveChaos` on Windows, `~/.local/share/minecraft-live-chaos` on Linux, and `~/Library/Application Support/MinecraftLiveChaos` on macOS). Show it explicitly with `.venv\Scripts\mlc-backend token`; it is never written to logs. Copy it into Minecraft's `config/minecraft-live-chaos.json` as `pairingToken` and restart the server. The backend sends it as an Authorization bearer header, and Fabric compares it in constant time and rejects invalid peers. The same token authenticates backend mock/control HTTP requests. Set `MLC_DATA_DIR` before launch to choose another private data directory. `/health` is public and contains no credentials; `/ready` reports whether Fabric is connected.

## Generate mock platform events

With the backend running, in a second terminal:

```powershell
.venv\Scripts\mlc-mock-events
```

This submits five credential-free samples across YouTube and Twitch. Use `--kind twitch_chat_command` or `--kind twitch_subscription` to select a Twitch sample. Mock events enter the same normalizer, validator, dedupe service, queue, rules, cooldowns, scheduler and Fabric WebSocket client as live events.

The default rules recognize exact, case-insensitive chat messages `tnt`, `zombie`, `creeper`, `skeleton`, `wither`, `dragon`, and `jump` on either platform. A single legacy `!` prefix is accepted (for example `!zombie`); longer messages do not match. Twitch new non-gift subscriptions map to player kill. Ordinary YouTube subscriber notifications are not available through the supported official live-chat API and are not synthesized. Edit `config/rules.json` to change routing. Dangerous Fabric actions remain disabled by default; the backend receives a rejected acknowledgement if a rule selects a disabled action.

The authenticated local API also exposes:

- `POST /api/v1/mock/events` for one mock event.
- `POST /api/v1/mock/generate` with an optional JSON array of mock kind names.
- `POST /api/v1/pause` and `/api/v1/resume` to pause/resume event processing.
- `GET /api/v1/status` for queue, scheduler and connection state.

Every endpoint above requires `Authorization: Bearer <pairing-token>`.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

Tests cover protocol serialization and validation, priority/expiry queue behavior, rule matching, cooldown and dedupe behavior, backend API token protection, a real local WebSocket request/ack exchange, reconnect handling, and a mock-event-to-Fabric integration path.

## YouTube live chat integration

The YouTube adapter is disabled by default. It uses the official YouTube Data API v3 for authenticated channel identification and active broadcast discovery, then Google's documented gRPC `liveChatMessages.streamList` method for live chat. It maps supported messages into the same `NormalizedEvent` model and submits them through the runtime's deduplicating queue. No API key is required for this OAuth flow.

### Google Cloud and OAuth setup

1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/).
2. In **APIs & Services → Library**, enable **YouTube Data API v3**.
3. Configure the OAuth consent screen. While the application is in testing, add the Google account that owns the channel as a test user. Google may require verification before broad public use because this requests the YouTube read-only scope.
4. In **APIs & Services → Credentials**, choose **Create credentials → OAuth client ID → Desktop app**. Download the client JSON.
5. Put the downloaded file in the backend data directory's `.secrets/youtube-oauth-client.json` (in a source checkout this is `backend/.secrets/youtube-oauth-client.json`; packaged installs use the OS-specific data directory above) or set `youtube_client_secrets_file` in `config/settings.json`. `.secrets/` is ignored by Git. Do not commit or share the file.
6. Install the backend dependencies, then run `mlc-backend youtube-auth` from `backend/`. Complete the Google consent flow in the browser. OAuth tokens are stored only in the operating system keyring (Windows Credential Manager, macOS Keychain, or a Linux Secret Service keyring); the adapter refuses a plain-text keyring backend.
7. Set `youtube_enabled` to `true` in `config/settings.json` and start the backend with `mlc-backend run`. The backend identifies channels available to the OAuth account and checks for an active broadcast at the configured interval (60 seconds by default). If the account owns multiple channels, set `youtube_channel_id` to the intended channel ID; the adapter refuses to guess.
8. Start a public or accessible livestream with live chat enabled. The adapter streams events when an active broadcast is found.

Use `mlc-backend youtube-revoke` to revoke the grant with Google and delete the locally stored credentials. If revocation fails, credentials are retained and the command reports a safe error without printing tokens.

### Supported live chat events

- Only exact allowlisted chat commands populate the shared command field; see the default rules above.
- Super Chats and Super Stickers retain distinct event types and monetary details.
- New memberships/upgrades, membership gift purchases, gift recipients, and Member Milestone Chats each retain their own event type and relevant metadata.
- The YouTube message ID is preserved as `metadata.platform_event_id`; a stable UUID derived from that ID is used by the existing deduplication service.

Ordinary free channel subscriptions do not produce a dependable real-time `liveChatMessage` event and are not synthesized. This adapter handles membership and monetization event types that YouTube actually emits in live chat.

### Stream behavior and limits

`streamList` is a server-streaming gRPC method whose streams close after about 10 seconds. The client reopens it with the latest `nextPageToken` after each server close or connection loss. To fit the documented 10,000-unit daily default quota, stream starts are paced to at least 60 seconds apart by default: `streamList` costs 5 units and active-broadcast discovery costs 1 unit per minute, for roughly 8,641 units/day before small startup overhead. This means events can be delayed while the client waits between streams, but page tokens preserve the unread message cursor. Do not lower `youtube_stream_min_interval_seconds` unless the configured Google Cloud project has enough approved quota. The client does not replace streaming with frequent `liveChatMessages.list` calls. Transient errors use exponential backoff; rate-limit errors wait at least 30 seconds (or longer if quota pacing requires); invalid page tokens restart from the recent live-chat window; `liveChatEnded` returns to active-broadcast discovery. A daily quota exhaustion stops the adapter instead of repeatedly consuming quota with failed requests. YouTube's first stream response can include recent chat history, which the adapter normalizes and deduplicates like other messages.

The adapter requests only `youtube.readonly` scope. It does not access channel membership lists, ordinary subscriber notifications, or YouTube OAuth tokens through the local HTTP API. Check Google Cloud quota monitoring for the project you configure.

## Twitch EventSub

See [the Twitch setup guide](../docs/twitch-setup.md). Twitch is disabled by default. Configure `twitch_enabled`, `twitch_client_id`, `twitch_broadcaster_user_id`, and `twitch_bot_user_id` in `config/settings.json`; provide the OAuth access token only as the backend process environment variable `MLC_TWITCH_ACCESS_TOKEN`. The EventSub adapter subscribes to channel chat messages and new non-gift subscriptions, reconnects on transport loss, and normalizes Twitch's EventSub message ID for duplicate suppression. It does not log or persist the access token.

## Livestream action behavior

See [interaction behavior and safety defaults](../docs/livestream-interactions.md) for target selection, nearby respawn, fuse/lifetime timing, and destructive-mob limitations. Global and per-viewer cooldown durations are configurable in `settings.json`.

### Adapter tests

Mocked tests cover all seven supported YouTube `liveChatMessage` types, unknown/malformed messages, channel and broadcast discovery, next-page cursor resume, disconnects, invalid cursors, rate limits, ended broadcasts, OAuth storage/refresh/revocation, and queue ingestion. Tests do not call Google or require credentials.

## Fabric protocol and pairing

The client emits the exact wire contract accepted by `minecraft-mod/`: `action.request` with `protocolVersion: 1`, a UUID request ID, and an allowlisted Fabric action ID. It validates `action.ack` responses and waits for the terminal `completed`, `failed` or `rejected` result after the intermediate `accepted` acknowledgement. The higher-level Python request object is named `ExecuteActionRequest`; action results are tracked by request ID. The listener binds to loopback and requires the random pairing token in the WebSocket Authorization header.

The `/chaos emergency-stop` and `/chaos resume` commands operate in Minecraft. Backend `/api/v1/pause` pauses events before scheduling; it is not a substitute for the in-game emergency stop.

## Structure

- `src/mlc_backend/app.py`: FastAPI health, status, pause/resume and mock-event endpoints.
- `services/client_manager.py`: outbound asyncio WebSocket client, pending requests, terminal acknowledgements and reconnect backoff.
- `protocol.py`: Pydantic v1 wire models and strict JSON serializer/deserializer.
- `services/event_normalizer.py`, `event_validator.py`, `deduplication.py`, `event_queue.py`: event intake and bounded processing.
- `services/rules_engine.py`, `cooldown_manager.py`, `event_scheduler.py`: configured routing and action scheduling.
- `mock_generator.py`: six deterministic examples with no platform credentials.
- `../shared/`: protocol schemas shared with other project components.


# Architecture and trust boundaries

## Project layout

- `minecraft-mod/`: active Fabric Loom project. Java owns Minecraft state, action validation/execution, local authenticated WebSocket server, and administrator commands.
- `backend/`: active Python package. It owns platform adapters, normalized events, deduplication, bounded priority queue, rules, cooldowns, scheduling, local API, and an outbound Fabric WebSocket client.
- `shared/`: versioned JSON Schema contracts for normalized events and action protocol messages.
- Root `src/`, `python/`, `schemas/`, `config/`, and Gradle files are an older scaffold, not the release build. The canonical projects are under `minecraft-mod/` and `backend/`.

## Current message flow

1. An adapter or mock generator creates a normalized event. The event validator checks its Pydantic model, then deduplication and a bounded priority/expiry queue handle intake.
2. The rules engine matches the event and applies global/per-user cooldowns before the scheduler creates an allowlisted `ExecuteActionRequest`.
3. The Python client sends a v1 `action.request` over `ws://127.0.0.1:8765/minecraft-live-chaos/v1`, with the pairing token in an Authorization bearer header.
4. Fabric's listener accepts only loopback connections and constant-time compares the pairing token from `config/minecraft-live-chaos.json`. The protocol decoder and action registry validate the request; duplicate request IDs are rejected.
5. The listener calls `MinecraftServer.execute`. `GameActionExecutor` checks emergency stop and server-side limits, then calls one registered `GameAction`. The network thread does not mutate world state.
6. Fabric sends an `accepted` acknowledgement, followed by terminal `completed`, `failed`, or `rejected`. Python correlates terminal acknowledgements by UUID request ID and releases pending state on disconnect/timeout.

The emergency stop is currently in-game (`/chaos emergency-stop` and `/chaos resume`); backend pause only pauses event scheduling. All commands require server administrator permission. Dangerous actions remain disabled by default.

## Adapters and operational boundaries

- **YouTube:** opt-in YouTube Data API v3 OAuth read-only integration; uses channel/broadcast discovery and `liveChatMessages.streamList`. Credentials use the OS keyring. Free ordinary subscribers do not generate fabricated real-time events. See [YouTube setup](docs/youtube-setup.md).
- **Local API:** FastAPI binds to loopback by default and requires the random pairing token for mock/control routes. `/health` is credential-free; `/ready` reports Fabric connection status.
- **Reliability:** the backend reconnects to Fabric with bounded exponential backoff; queues are bounded and events expire; event IDs are deduplicated. YouTube adapter reconnect behavior follows its streaming API flow.

## Protocol and schemas

WebSocket path: `/minecraft-live-chaos/v1`; protocol version: `1`. Shared wire types are `action.request` and `action.ack`, defined in `shared/protocol-v1.schema.json` and `shared/action-ack-v1.schema.json`. Internal normalized events have their own shared event schema. Requests contain a UUID `requestId` and allowlisted action ID; no command strings, Java class names, or executable code are accepted. `accepted` means validated and queued to the server thread, not completed.

## Test scope and limitations

Python unit/integration tests exercise protocol code, mocked platform/API flows, queue/rules/cooldowns, local API auth, and Python WebSocket request/ack exchanges with a test peer. Java unit tests exercise action logic/validation and a real local WebSocket handshake/reconnect with a test client. The repository has no automated booted Minecraft server test proving a simulated platform event changes a live world. Singleplayer and dedicated-server runtime smoke tests remain release gates.

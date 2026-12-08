# Minecraft Live Chaos

Minecraft Live Chaos is a local Python backend and Fabric mod that route livestream events through bounded rules into Minecraft gameplay actions. The Python service owns platform adapters and scheduling; the mod validates requests and performs every world change on Minecraft's logical server thread.

## Release status

The backend supports YouTube live chat and Twitch EventSub chat/subscription events. Platform adapters are opt-in. The new gameplay actions have unit and protocol coverage, but still require manual in-world verification before a public release.

## Current compatibility targets

- Minecraft 26.3, Fabric Loader 0.20.1+, Fabric API 0.169.0+26.3
- Java 25+
- Python 3.12+
- Windows, Linux, or macOS with the supported runtimes installed

The version values above are the versions configured and compiled in this repository. The release artifact has not been exercised in a live singleplayer world or dedicated server on all supported operating systems.

## Build the Fabric mod

Run from `minecraft-mod/`:

```powershell
.\gradlew.bat -g ..\.gradle-home clean test build
```

Linux/macOS:

```sh
./gradlew -g ../.gradle-home clean test build
```

The distributable mod is `minecraft-mod/build/libs/minecraft-live-chaos-0.2.0.jar`. Install it and Fabric API in the Minecraft `mods/` directory on the client (singleplayer integrated server) or dedicated server.

## Run the Python backend

From `backend/`, Python 3.12 or newer is required:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\mlc-backend token
.venv\Scripts\mlc-backend run
```

Linux/macOS:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/mlc-backend token
.venv/bin/mlc-backend run
```

The backend's local API and Fabric WebSocket client use loopback addresses by default. `mlc-backend token` prints a randomly generated pairing token once on demand; it is not logged. Put this token in the Fabric config at `config/minecraft-live-chaos.json` as `pairingToken`, then start/restart the Minecraft server. The mod rejects WebSocket peers without the token. Keep both the backend token file and game config private.

Use `mlc-mock-events` or `python -m pytest` in `backend/` for credential-free mock events and tests. Details: [Installation](docs/installation.md), [YouTube setup](docs/youtube-setup.md), [Twitch setup](docs/twitch-setup.md), [interaction behavior](docs/livestream-interactions.md), and [architecture](architecture.md).

## Safety controls

Fabric action allowlists, per-action limits, entity registry checks, a local pairing token, and server-thread execution are enforced in the mod. Player kills, TNT and destructive mobs are disabled by default and require explicit server configuration. `/chaos emergency-stop` blocks queued and future actions; `/chaos resume` re-enables them. `/chaos status`, `/chaos connect`, `/chaos disconnect`, and `/chaos test` are available to server administrators.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md) and [LICENSE](LICENSE). Report security issues privately to the repository maintainers rather than posting credentials or exploitable details in public issues.

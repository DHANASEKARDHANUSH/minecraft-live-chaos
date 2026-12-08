# Installation and local run

## Requirements

- Minecraft 26.3 with Fabric Loader 0.20.1+ and Fabric API 0.169.0+26.3
- Java 25+ for Minecraft
- Python 3.12+ for the backend

These are the repository's configured versions. Only the build environment and mocked tests have been verified here; a live client/server matrix is still required before a production release.

## Fabric mod

Build from `minecraft-mod/` with `./gradlew -g ../.gradle-home clean build` (Windows: `gradlew.bat`). Copy `build/libs/minecraft-live-chaos-0.2.0.jar` and the matching Fabric API jar into the Minecraft instance's `mods/` directory. For singleplayer the mod runs inside the integrated server. For a dedicated server install both jars server-side.

Start once so the mod creates `config/minecraft-live-chaos.json`. Stop Minecraft before editing it. The mod defaults to loopback port `8765`; leave the configured action limits in place initially. The backend pairing token must be at least 32 characters.

## Backend

From `backend/`, create a Python 3.12 virtual environment and install the project:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/mlc-backend token
.venv/bin/mlc-backend run
```

Windows uses `.venv\Scripts\python.exe` and `.venv\Scripts\mlc-backend.exe` (or the provided `scripts/start-backend.ps1`). The token command prints the pairing token for copying; do not paste it into a public issue or commit.

Paste the token into the mod's `pairingToken` property in the Minecraft config, then restart Minecraft. The mod refuses to open its listener without a valid token. Check backend `GET /ready` (loopback port 8787) and Minecraft `/chaos status`. Backend control/mock endpoints require `Authorization: Bearer <token>`.

Run credential-free simulated YouTube events with `.venv/bin/mlc-mock-events` or `.venv\Scripts\mlc-mock-events.exe`. Actual YouTube requires the separate [YouTube setup](youtube-setup.md).

## Configuration and emergency stop

Backend settings/rules live in `backend/config/`. Platform connectors default disabled. Fabric dangerous actions (`KILL_PLAYER`, `EXPLOSION`, `LIGHTNING`) default disabled in the Minecraft config. `/chaos emergency-stop` rejects already queued and new actions; `/chaos resume` re-enables them. Only server administrators can use these commands.

## Backend package

The backend is a pure Python package. For a portable wheel, from `backend/` run `python -m pip wheel --no-deps --wheel-dir dist .`; install that wheel with Python 3.12+ on the target OS. The repository does not currently produce self-contained Windows/macOS/Linux executables.

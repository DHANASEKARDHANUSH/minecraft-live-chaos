# Contributing

Thanks for helping improve Minecraft Live Chaos. Keep changes focused and preserve the boundary between the platform backend and Minecraft gameplay code.

## Development checks

- Fabric changes: from `minecraft-mod/`, run `./gradlew -g ../.gradle-home clean test build` (use `gradlew.bat` on Windows).
- Backend changes: from `backend/`, use Python 3.12+, install `.[dev]`, and run `python -m pytest`.
- Protocol changes: update the versioned schemas in `shared/`, Python models/codec, Java decoder/acknowledgement, and cross-language tests together.
- Never include real OAuth files, tokens, Minecraft logs with private server data, or account identifiers in commits or test fixtures.

## Pull requests

Describe behavior changes, compatibility impact, tests run, and any manual Minecraft/server checks. Do not claim a platform integration works based solely on mocked API responses. Keep actions allowlisted and validate limits at the Fabric boundary.

## Security reports

Do not open a public issue containing credentials or an exploitable vulnerability. Contact the repository maintainers privately.

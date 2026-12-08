# First public release checklist

Release is blocked until all required rows are checked with evidence.

- [x] Root documentation points to the active `minecraft-mod/` and `backend/` projects.
- [x] MIT license and contribution instructions are present.
- [x] Added a manual/tag-triggered artifact workflow for Java 25 and Python 3.12 builds across Ubuntu, Windows, and macOS.
- [x] Fabric initializer, server lifecycle hooks, administrator commands, pairing-token handshake and emergency stop are in the active mod source.
- [x] Clean Fabric `test build` succeeds locally on Java 25.
- [ ] Add automated, authenticated Python-to-real-Fabric-server end-to-end test proving action receipt and execution.
- [ ] Exercise singleplayer integrated server and dedicated server in a live Minecraft 26.3 instance.
- [x] Execute the full backend suite on Python 3.12.10 (70 tests pass).
- [ ] Validate YouTube OAuth and stream behavior with an authorized test channel, without committing credentials.
- [x] Build and smoke-test the Python 3.12 backend wheel on Windows; it initializes packaged YouTube settings and rules in its user data directory.
- [ ] Build and smoke-test distributable backend packages on Linux and macOS through the release workflow.
- [ ] Run the new GitHub Actions workflow and review its artifacts before publishing.
- [x] Inspect final staged paths and scan common credential formats; the initial workspace had no prior Git history to audit.
- [ ] Review the generated mod jar and Python package contents, calculate release checksums, and attach installation/configuration guides.

Do not mark the release production-ready until these remaining checks pass.

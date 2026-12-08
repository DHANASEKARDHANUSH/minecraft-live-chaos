# Minecraft Live Chaos Fabric mod

This directory is the standalone Fabric mod project. It is server-side and uses the integrated logical server in singleplayer as well as a dedicated server. The WebSocket listener binds only to `127.0.0.1`.

## Build and test

From this directory:

```powershell
.\gradlew.bat test build
```

The jar is written to `build/libs/`. On Linux or macOS, run `chmod +x ./gradlew` once and use `./gradlew -g ../.gradle-home clean test build`.

## Commands

All commands require Minecraft's admin command permission.

- `/chaos status` shows listener state and connected bridge clients.
- `/chaos connect` starts or retries the local listener.
- `/chaos disconnect` closes connected clients and stops the listener.
- `/chaos emergency-stop` rejects queued and future gameplay actions until `/chaos resume`.
- `/chaos resume` re-enables gameplay actions after the emergency stop.
- `/chaos test` performs one real `SPAWN_MOB` action by spawning a pig near the first online player. It reports an error if no player is online or spawning fails.

The listener starts when a server starts by default, but only after `pairingToken` is set. Run `mlc-backend token`, paste that token into the generated `config/minecraft-live-chaos.json` file, and restart Minecraft. Connections without the matching Authorization bearer token are rejected. Edit the file while Minecraft is stopped.

## Configuration limits

`default-config.json` is copied into the game config directory on first run. It includes the listener port and hard bounds for request size, action rate, mob count, explosion radius, potion duration, and amplifier. Player kills, primed TNT, destructive temporary mobs, explosions, and lightning are disabled by default and require their corresponding `allow...` setting to be enabled. Explosions never break blocks. Temporary mob entity IDs are additionally restricted to the configured allowlist. Configuration values outside hard safety bounds are reset to defaults.

## Protocol v1

The listener accepts one JSON action request per WebSocket text message. It does not run commands, load classes, or accept executable code.

```json
{
  "protocolVersion": 1,
  "type": "action.request",
  "requestId": "d9b31993-6360-4bb1-a079-10a17a5800cf",
  "createdAt": "2026-12-08T12:00:00Z",
  "action": {
    "type": "SPAWN_MOB",
    "parameters": {
      "player": "PlayerName",
      "entityId": "minecraft:zombie",
      "count": 1
    }
  }
}
```

Action types are `SPAWN_MOB`, `SPAWN_TEMPORARY_MOB`, `PRIMED_TNT`, `JUMP_PLAYER`, `KILL_PLAYER`, `EXPLOSION`, `POTION_EFFECT`, and `LIGHTNING`. Each type has an exact parameter allowlist. Responses use `type: "action.ack"`, echo the `requestId`, and report `accepted`, `completed`, `failed`, or `rejected`. A duplicate UUID within the 30-minute deduplication window is rejected.

## Implemented behavior and limits

Actions are only run on the Minecraft server thread. Temporary mob IDs are an explicit allowlist; non-destructive mobs are enabled by default, while creepers, withers, and Ender Dragons require `allowDestructiveMobs`. If enabled, those mobs retain their normal destructive behavior; removing one later does not undo damage. Primed TNT is a primed entity, uses `tntFuseTicks` (20 by default), and is opt-in because it can damage blocks. Temporary entities are tracked by UUID and discarded after `temporaryMobLifetimeTicks` (200 by default), including after changing dimension. `jumpVerticalVelocity` defaults to 1.5.

For subscription kills, the mod records the death location and dimension before invoking Minecraft's normal kill lifecycle. After respawn it searches for a non-hazardous, collision-free position within `respawnSearchRadius` (maximum 10 blocks) in the death dimension. If the dimension or a safe nearby position is unavailable, the vanilla respawn location is retained. In singleplayer, the integrated-server owner is targeted; on a dedicated server, the backend's configured `target_player` is used. An offline target receives a failure acknowledgement.

Reconnects are handled by keeping the listener open after a bridge client disconnects; a client can reconnect without restarting Minecraft. Listener bind errors show in `/chaos status` and in the server log. The server does not retry a failed bind automatically; use `/chaos connect` after resolving the port conflict.


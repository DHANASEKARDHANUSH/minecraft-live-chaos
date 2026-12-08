# Livestream interaction behavior

## Chat commands

YouTube live chat and Twitch chat accept exact, case-insensitive messages: `tnt`, `zombie`, `creeper`, `skeleton`, `wither`, `dragon`, and `jump`. Leading and trailing whitespace is ignored. The old exact `!command` spelling remains accepted for compatibility. Sentences such as `please spawn zombie now` do not trigger actions.

Commands are normalized to an allowlisted action in `backend/config/rules.json`; viewers cannot submit arbitrary Minecraft entity IDs or commands. The backend deduplicates platform event IDs and applies its configured global and per-viewer cooldowns before dispatch.

## Subscription behavior

A Twitch new, non-gift `channel.subscribe` event maps to `KILL_PLAYER`. The Fabric mod records the death location and dimension, calls Minecraft's normal player-kill lifecycle, then handles the post-respawn callback on the server thread. It searches up to the configured horizontal radius (maximum 10 blocks) for a collision-free location with solid footing and without fire, lava, fluids, or selected hazardous blocks. If no candidate is safe, or the death dimension is unavailable, the player remains at Minecraft's normal spawn.

YouTube's supported official live-chat API does not provide ordinary free-subscription notifications. The backend does not invent or infer them. YouTube memberships remain their own event type and do not trigger subscription kills.

## TNT, temporary mobs, and jump

- `tnt` creates a **primed TNT entity**, not a TNT block. Its fuse is configurable and defaults to 20 game ticks. TNT is disabled in the Fabric config until `allowPrimedTnt` is enabled; vanilla TNT can damage terrain.
- Mob commands spawn only the fixed entity mapping in `allowedMobEntities`. Spawn distance is configurable. Spawned entities are tracked by UUID and discarded after 200 game ticks by default, even if they move or change dimension. Cleanup does not reverse damage already caused.
- Creepers, withers, and Ender Dragons are destructive. They are denied unless `allowDestructiveMobs` is explicitly enabled. If enabled, they retain normal Minecraft behavior; the mod does not change the world-wide `mobGriefing` gamerule.
- `jump` sets the target's vertical velocity to the configured value (1.5 by default) while preserving horizontal velocity.

## Target selection and opt-in

In singleplayer, the integrated-server owner is targeted. On a dedicated server, `backend/config/settings.json`'s `target_player` is the only target; no other player is selected as a fallback. If that player is offline, Fabric returns a failure acknowledgement.

Player kills, TNT, and destructive mobs are disabled by default in `config/minecraft-live-chaos.json`. Enable only the specific effects you accept. The backend global and per-user cooldowns are in `backend/config/settings.json`; the Fabric mod also enforces its own action-rate limit. Review these settings before connecting a live audience.

## Verification limits

Automated tests cover command parsing, event normalization/deduplication, wire validation, rule routing, configuration bounds, and action dispatch. They do not simulate a full Minecraft world. Verify safe respawn placement, entity fuse/lifetime, and destructive effects in a disposable test world before using a live server.

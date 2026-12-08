package dev.minecraftlivechaos.config;

import java.util.List;
import java.util.Set;

public record ModConfig(
        boolean autoStart,
        int port,
        int maxMessageBytes,
        int maxActionsPerMinute,
        int maxMobsPerRequest,
        double maxExplosionRadius,
        int maxPotionDurationTicks,
        int maxPotionAmplifier,
        boolean allowKillPlayer,
        boolean allowExplosion,
        boolean allowLightning,
        boolean allowPrimedTnt,
        boolean allowDestructiveMobs,
        int tntFuseTicks,
        int temporaryMobLifetimeTicks,
        double mobSpawnDistance,
        double jumpVerticalVelocity,
        int respawnSearchRadius,
        List<String> allowedMobEntities,
        String pairingToken
) {
    public static final List<String> SUPPORTED_TEMPORARY_MOBS = List.of(
            "minecraft:zombie",
            "minecraft:creeper",
            "minecraft:skeleton",
            "minecraft:wither",
            "minecraft:ender_dragon"
    );
    private static final Set<String> DESTRUCTIVE_MOBS = Set.of(
            "minecraft:creeper",
            "minecraft:wither",
            "minecraft:ender_dragon"
    );

    public ModConfig(boolean autoStart, int port, int maxMessageBytes, int maxActionsPerMinute,
                     int maxMobsPerRequest, double maxExplosionRadius, int maxPotionDurationTicks,
                     int maxPotionAmplifier, boolean allowKillPlayer, boolean allowExplosion,
                     boolean allowLightning, String pairingToken) {
        this(autoStart, port, maxMessageBytes, maxActionsPerMinute, maxMobsPerRequest,
                maxExplosionRadius, maxPotionDurationTicks, maxPotionAmplifier, allowKillPlayer,
                allowExplosion, allowLightning, false, false, 20, 200, 3.0, 1.5, 10,
                SUPPORTED_TEMPORARY_MOBS, pairingToken);
    }

    public static ModConfig defaults() {
        return new ModConfig(true, 8765, 16_384, 12, 3, 2.0, 1_200, 1,
                false, false, false, false, false, 20, 200, 3.0, 1.5, 10,
                SUPPORTED_TEMPORARY_MOBS, "");
    }

    public boolean isActionEnabled(String actionId) {
        return switch (actionId) {
            case "SPAWN_MOB", "SPAWN_TEMPORARY_MOB", "JUMP_PLAYER", "POTION_EFFECT" -> true;
            case "KILL_PLAYER" -> allowKillPlayer;
            case "PRIMED_TNT" -> allowPrimedTnt;
            case "EXPLOSION" -> allowExplosion;
            case "LIGHTNING" -> allowLightning;
            default -> false;
        };
    }

    public boolean isTemporaryMobAllowed(String entityId) {
        return allowedMobEntities != null && allowedMobEntities.contains(entityId)
                && (!DESTRUCTIVE_MOBS.contains(entityId) || allowDestructiveMobs);
    }
}


package dev.minecraftlivechaos.config;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonParseException;
import org.slf4j.Logger;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

public final class ConfigManager {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();
    private final Path configPath;
    private final Logger logger;
    private volatile ModConfig current = ModConfig.defaults();

    public ConfigManager(Path configDirectory, Logger logger) {
        this.configPath = configDirectory.resolve("minecraft-live-chaos.json");
        this.logger = logger;
    }

    public synchronized ModConfig load() {
        try {
            Files.createDirectories(configPath.getParent());
            if (Files.notExists(configPath)) {
                try (InputStream defaults = getClass().getResourceAsStream("/default-config.json")) {
                    if (defaults == null) throw new IOException("Bundled default config is missing.");
                    Files.copy(defaults, configPath);
                }
            }
            ModConfig loaded = GSON.fromJson(Files.readString(configPath), ModConfig.class);
            current = sanitize(loaded);
            if (!current.equals(loaded)) {
                logger.warn("Unsafe or out-of-range values in {} were reset to safe limits.", configPath);
            }
            Files.writeString(configPath, GSON.toJson(current));
            logger.info("Loaded Minecraft Live Chaos configuration from {}", configPath);
        } catch (IOException | JsonParseException | NullPointerException exception) {
            current = ModConfig.defaults();
            logger.error("Could not load config {}. Using safe defaults: {}", configPath,
                    exception.getMessage());
        }
        return current;
    }

    public ModConfig current() {
        return current;
    }

    private ModConfig sanitize(ModConfig config) {
        if (config == null) return ModConfig.defaults();
        return new ModConfig(
                config.autoStart(),
                clamp(config.port(), 1024, 65_535, 8765),
                clamp(config.maxMessageBytes(), 1_024, 65_536, 16_384),
                clamp(config.maxActionsPerMinute(), 1, 120, 12),
                clamp(config.maxMobsPerRequest(), 1, 10, 3),
                clamp(config.maxExplosionRadius(), 0.5, 4.0, 2.0),
                clamp(config.maxPotionDurationTicks(), 20, 12_000, 1_200),
                clamp(config.maxPotionAmplifier(), 0, 4, 1),
                config.allowKillPlayer(), config.allowExplosion(), config.allowLightning(),
                config.allowPrimedTnt(), config.allowDestructiveMobs(),
                clamp(config.tntFuseTicks(), 1, 1_200, 20),
                clamp(config.temporaryMobLifetimeTicks(), 1, 12_000, 200),
                clamp(config.mobSpawnDistance(), 1.0, 16.0, 3.0),
                clamp(config.jumpVerticalVelocity(), 0.1, 3.0, 1.5),
                clamp(config.respawnSearchRadius(), 0, 10, 10),
                allowedMobs(config.allowedMobEntities()),
                config.pairingToken() == null || config.pairingToken().length() > 256 ? "" : config.pairingToken());
    }

    private static List<String> allowedMobs(List<String> configured) {
        if (configured == null) return ModConfig.SUPPORTED_TEMPORARY_MOBS;
        return configured.stream()
                .filter(ModConfig.SUPPORTED_TEMPORARY_MOBS::contains)
                .distinct()
                .toList();
    }

    private static int clamp(int value, int min, int max, int fallback) {
        return value < min || value > max ? fallback : value;
    }

    private static double clamp(double value, double min, double max, double fallback) {
        return !Double.isFinite(value) || value < min || value > max ? fallback : value;
    }
}


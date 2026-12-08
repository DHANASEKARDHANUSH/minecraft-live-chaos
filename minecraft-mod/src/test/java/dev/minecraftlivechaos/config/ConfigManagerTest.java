package dev.minecraftlivechaos.config;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.slf4j.LoggerFactory;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

final class ConfigManagerTest {
    @TempDir
    Path tempDirectory;

    @Test
    void sanitizesInteractionBoundsAndRejectsUnlistedMobIds() throws Exception {
        ConfigManager manager = new ConfigManager(tempDirectory, LoggerFactory.getLogger(ConfigManagerTest.class));
        manager.load();
        Path configPath = tempDirectory.resolve("minecraft-live-chaos.json");
        String config = Files.readString(configPath)
                .replace("\"tntFuseTicks\": 20", "\"tntFuseTicks\": 1201")
                .replace("\"temporaryMobLifetimeTicks\": 200", "\"temporaryMobLifetimeTicks\": 12001")
                .replace("\"mobSpawnDistance\": 3.0", "\"mobSpawnDistance\": 17.0")
                .replace("\"jumpVerticalVelocity\": 1.5", "\"jumpVerticalVelocity\": 4.0")
                .replace("\"respawnSearchRadius\": 10", "\"respawnSearchRadius\": 11")
                .replace("\"minecraft:zombie\"", "\"java.lang.Runtime\"");
        Files.writeString(configPath, config);

        ModConfig sanitized = manager.load();
        assertEquals(20, sanitized.tntFuseTicks());
        assertEquals(200, sanitized.temporaryMobLifetimeTicks());
        assertEquals(3.0, sanitized.mobSpawnDistance());
        assertEquals(1.5, sanitized.jumpVerticalVelocity());
        assertEquals(10, sanitized.respawnSearchRadius());
        assertFalse(sanitized.allowedMobEntities().contains("java.lang.Runtime"));
    }
}

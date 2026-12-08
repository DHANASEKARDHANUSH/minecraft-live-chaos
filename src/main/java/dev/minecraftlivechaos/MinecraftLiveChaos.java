package dev.minecraftlivechaos;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** Fabric entry point. Gameplay and network handling are intentionally not wired yet. */
public final class MinecraftLiveChaos implements ModInitializer {
    public static final String MOD_ID = "minecraft_live_chaos";
    private static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        LOGGER.info("Minecraft Live Chaos loaded; action execution is not enabled in this foundation build.");
    }
}


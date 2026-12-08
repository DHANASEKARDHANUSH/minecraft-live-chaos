package dev.minecraftlivechaos;

import dev.minecraftlivechaos.action.ActionRegistry;
import dev.minecraftlivechaos.action.GameActionExecutor;
import dev.minecraftlivechaos.command.ChaosCommands;
import dev.minecraftlivechaos.config.ConfigManager;
import dev.minecraftlivechaos.network.ConnectionManager;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.entity.event.v1.ServerPlayerEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.loader.api.FabricLoader;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public final class MinecraftLiveChaos implements ModInitializer {
    public static final String MOD_ID = "minecraft_live_chaos";
    private static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        ConfigManager config = new ConfigManager(FabricLoader.getInstance().getConfigDir(), LOGGER);
        config.load();
        GameActionExecutor executor = new GameActionExecutor(new ActionRegistry(), config);
        ConnectionManager connections = new ConnectionManager(config,
                new dev.minecraftlivechaos.network.EventDispatcher(executor, config, LOGGER), LOGGER);

        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) ->
                ChaosCommands.register(dispatcher, connections, executor, config));
        ServerLifecycleEvents.SERVER_STARTED.register(server -> {
            executor.serverStarted(server);
            if (config.current().autoStart()) connections.connect(server);
        });
        ServerTickEvents.END_SERVER_TICK.register(executor::endServerTick);
        ServerPlayerEvents.AFTER_RESPAWN.register(executor::afterRespawn);
        ServerPlayConnectionEvents.DISCONNECT.register((handler, server) -> executor.playerLeft(handler.player));
        ServerLifecycleEvents.SERVER_STOPPING.register(server -> {
            executor.serverStopping(server);
            connections.disconnect();
        });
        LOGGER.info("Minecraft Live Chaos initialized; local listener binds to loopback and requires a pairing token.");
    }
}

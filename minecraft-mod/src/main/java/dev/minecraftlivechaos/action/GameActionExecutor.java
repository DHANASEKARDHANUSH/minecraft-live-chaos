package dev.minecraftlivechaos.action;

import dev.minecraftlivechaos.action.minecraft.MinecraftActionEnvironment;
import dev.minecraftlivechaos.config.ConfigManager;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;

import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;

public final class GameActionExecutor {
    private final ActionRegistry registry;
    private final ConfigManager configManager;
    private final ActionRateLimiter rateLimiter = new ActionRateLimiter();
    private final AtomicBoolean emergencyStopped = new AtomicBoolean();
    private final ConcurrentHashMap<MinecraftServer, MinecraftActionEnvironment> environments = new ConcurrentHashMap<>();

    public GameActionExecutor(ActionRegistry registry, ConfigManager configManager) {
        this.registry = registry;
        this.configManager = configManager;
    }

    public ActionResult execute(MinecraftServer server, ActionRequest request) {
        if (!server.isSameThread()) {
            return ActionResult.failure("wrong_thread", "Action executor was called outside the server thread.");
        }
        if (emergencyStopped.get()) {
            return ActionResult.failure("emergency_stopped", "Gameplay actions are paused by the emergency stop.");
        }
        var config = configManager.current();
        if (!config.isActionEnabled(request.type().name())) {
            return ActionResult.failure("action_disabled", "This action is disabled in the server config.");
        }
        var action = registry.find(request.type());
        if (action.isEmpty()) {
            return ActionResult.failure("unknown_action", "The requested action is not registered.");
        }
        if (!rateLimiter.tryAcquire(config.maxActionsPerMinute())) {
            return ActionResult.failure("rate_limited", "The configured actions-per-minute limit was reached.");
        }
        return action.get().execute(environment(server), config, request);
    }

    public void serverStarted(MinecraftServer server) {
        environments.computeIfAbsent(server, MinecraftActionEnvironment::new);
    }

    public void endServerTick(MinecraftServer server) {
        MinecraftActionEnvironment environment = environments.get(server);
        if (environment != null) environment.endServerTick();
    }

    public void afterRespawn(ServerPlayer oldPlayer, ServerPlayer newPlayer, boolean alive) {
        MinecraftServer server = newPlayer.level().getServer();
        MinecraftActionEnvironment environment = server == null ? null : environments.get(server);
        if (environment != null) environment.afterRespawn(newPlayer);
    }

    public void playerLeft(ServerPlayer player) {
        MinecraftServer server = player.level().getServer();
        MinecraftActionEnvironment environment = server == null ? null : environments.get(server);
        if (environment != null) environment.playerLeft(player);
    }

    public void serverStopping(MinecraftServer server) {
        MinecraftActionEnvironment environment = environments.remove(server);
        if (environment != null) environment.stop();
    }

    private MinecraftActionEnvironment environment(MinecraftServer server) {
        return environments.computeIfAbsent(server, MinecraftActionEnvironment::new);
    }

    public boolean emergencyStop() { return emergencyStopped.compareAndSet(false, true); }

    public boolean resume() { return emergencyStopped.compareAndSet(true, false); }

    public boolean isEmergencyStopped() { return emergencyStopped.get(); }
}


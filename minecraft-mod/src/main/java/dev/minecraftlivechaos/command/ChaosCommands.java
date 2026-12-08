package dev.minecraftlivechaos.command;

import dev.minecraftlivechaos.action.ActionRequest;
import dev.minecraftlivechaos.action.ActionResult;
import dev.minecraftlivechaos.action.ActionType;
import dev.minecraftlivechaos.action.GameActionExecutor;
import dev.minecraftlivechaos.config.ConfigManager;
import dev.minecraftlivechaos.network.ConnectionManager;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.permissions.Permissions;

import java.util.UUID;

public final class ChaosCommands {
    private ChaosCommands() {
    }

    public static void register(com.mojang.brigadier.CommandDispatcher<CommandSourceStack> dispatcher,
                                ConnectionManager connections, GameActionExecutor executor,
                                ConfigManager configManager) {
        dispatcher.register(Commands.literal("chaos")
                .requires(source -> source.permissions().hasPermission(Permissions.COMMANDS_ADMIN))
                .then(Commands.literal("status").executes(context -> {
                    context.getSource().sendSuccess(() -> Component.literal("Minecraft Live Chaos: " + connections.status()
                            + "; emergency stop=" + (executor.isEmergencyStopped() ? "ON" : "off")), false);
                    return 1;
                }))
                .then(Commands.literal("connect").executes(context -> {
                    boolean started = connections.connect(context.getSource().getServer());
                    context.getSource().sendSuccess(() -> Component.literal(started
                            ? "Minecraft Live Chaos listener starting on 127.0.0.1:" + configManager.current().port()
                            : "Minecraft Live Chaos listener is already active or failed to start. " + connections.status()), false);
                    return started ? 1 : 0;
                }))
                .then(Commands.literal("disconnect").executes(context -> {
                    boolean stopped = connections.disconnect();
                    context.getSource().sendSuccess(() -> Component.literal(stopped
                            ? "Minecraft Live Chaos listener disconnected."
                            : "Minecraft Live Chaos listener was already stopped."), false);
                    return 1;
                }))
                .then(Commands.literal("emergency-stop").executes(context -> {
                    boolean stopped = executor.emergencyStop();
                    context.getSource().sendSuccess(() -> Component.literal(stopped
                            ? "Emergency stop enabled; queued and future gameplay actions will be rejected."
                            : "Emergency stop is already enabled."), false);
                    return 1;
                }))
                .then(Commands.literal("resume").executes(context -> {
                    boolean resumed = executor.resume();
                    context.getSource().sendSuccess(() -> Component.literal(resumed
                            ? "Gameplay actions resumed."
                            : "Gameplay actions were not emergency-stopped."), false);
                    return 1;
                }))
                .then(Commands.literal("test").executes(context -> {
                    var server = context.getSource().getServer();
                    var target = server.getPlayerList().getPlayers().stream().findFirst().orElse(null);
                    if (target == null) {
                        context.getSource().sendFailure(Component.literal("Cannot run test action: no player is online."));
                        return 0;
                    }
                    var request = new ActionRequest(UUID.randomUUID(), ActionType.SPAWN_MOB,
                            target.getName().getString(), "minecraft:pig", 1, 0, null, 0, 0);
                    ActionResult result = executor.execute(server, request);
                    if (result.success()) {
                        context.getSource().sendSuccess(() -> Component.literal("Test action completed: " + result.message()), false);
                        return 1;
                    }
                    context.getSource().sendFailure(Component.literal("Test action failed [" + result.reasonCode() + "]: " + result.message()));
                    return 0;
                })));
    }
}


package dev.minecraftlivechaos.action;

import dev.minecraftlivechaos.config.ModConfig;

public final class ActionChecks {
    private ActionChecks() {
    }

    public static ActionResult validate(ActionEnvironment environment, ModConfig config,
                                        ActionRequest request, boolean requiresPlayer) {
        if (!environment.isServerThread()) {
            return ActionResult.failure("wrong_thread", "Action execution must run on the server thread.");
        }
        if (!environment.hasWorld()) {
            return ActionResult.failure("world_unavailable", "No active server world is available.");
        }
        if (requiresPlayer && !environment.hasPlayer(request.targetPlayer())) {
            return ActionResult.failure("player_unavailable", "The requested player is not online.");
        }
        if (!config.isActionEnabled(request.type().name())) {
            return ActionResult.failure("action_disabled", "This action is disabled in the server config.");
        }
        return null;
    }
}


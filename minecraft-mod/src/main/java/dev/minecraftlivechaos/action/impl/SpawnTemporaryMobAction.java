package dev.minecraftlivechaos.action.impl;

import dev.minecraftlivechaos.action.ActionChecks;
import dev.minecraftlivechaos.action.ActionEnvironment;
import dev.minecraftlivechaos.action.ActionRequest;
import dev.minecraftlivechaos.action.ActionResult;
import dev.minecraftlivechaos.action.ActionType;
import dev.minecraftlivechaos.action.GameAction;
import dev.minecraftlivechaos.config.ModConfig;

public final class SpawnTemporaryMobAction implements GameAction {
    @Override
    public ActionType type() {
        return ActionType.SPAWN_TEMPORARY_MOB;
    }

    @Override
    public ActionResult execute(ActionEnvironment environment, ModConfig config, ActionRequest request) {
        var error = ActionChecks.validate(environment, config, request, true);
        if (error != null) return error;
        if (!config.isTemporaryMobAllowed(request.entityId())) {
            return ActionResult.failure("mob_not_allowed", "This temporary mob is not enabled by server configuration.");
        }
        if (!environment.isRegisteredMob(request.entityId())) {
            return ActionResult.failure("invalid_entity", "Entity ID is not a registered mob.");
        }
        return environment.spawnTemporaryMob(request, config);
    }
}

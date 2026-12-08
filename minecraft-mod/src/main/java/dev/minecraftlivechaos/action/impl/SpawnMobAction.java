package dev.minecraftlivechaos.action.impl;

import dev.minecraftlivechaos.action.ActionChecks;
import dev.minecraftlivechaos.action.ActionEnvironment;
import dev.minecraftlivechaos.action.ActionRequest;
import dev.minecraftlivechaos.action.ActionResult;
import dev.minecraftlivechaos.action.ActionType;
import dev.minecraftlivechaos.action.GameAction;
import dev.minecraftlivechaos.config.ModConfig;

public final class SpawnMobAction implements GameAction {
    @Override
    public ActionType type() {
        return ActionType.SPAWN_MOB;
    }

    @Override
    public ActionResult execute(ActionEnvironment environment, ModConfig config, ActionRequest request) {
        var error = ActionChecks.validate(environment, config, request, true);
        if (error != null) return error;
        if (request.count() < 1 || request.count() > config.maxMobsPerRequest()) {
            return ActionResult.failure("limit_exceeded", "Mob count exceeds the configured limit.");
        }
        if (!environment.isRegisteredMob(request.entityId())) {
            return ActionResult.failure("invalid_entity", "Entity ID is not a registered spawnable mob.");
        }
        return environment.spawnMob(request);
    }
}


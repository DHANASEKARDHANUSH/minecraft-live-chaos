package dev.minecraftlivechaos.action.impl;

import dev.minecraftlivechaos.action.ActionChecks;
import dev.minecraftlivechaos.action.ActionEnvironment;
import dev.minecraftlivechaos.action.ActionRequest;
import dev.minecraftlivechaos.action.ActionResult;
import dev.minecraftlivechaos.action.ActionType;
import dev.minecraftlivechaos.action.GameAction;
import dev.minecraftlivechaos.config.ModConfig;

public final class ExplosionAction implements GameAction {
    @Override
    public ActionType type() {
        return ActionType.EXPLOSION;
    }

    @Override
    public ActionResult execute(ActionEnvironment environment, ModConfig config, ActionRequest request) {
        var error = ActionChecks.validate(environment, config, request, true);
        if (error != null) return error;
        if (!Double.isFinite(request.radius()) || request.radius() < 0.5
                || request.radius() > config.maxExplosionRadius()) {
            return ActionResult.failure("limit_exceeded", "Explosion radius exceeds the configured limit.");
        }
        return environment.createExplosion(request);
    }
}


package dev.minecraftlivechaos.action.impl;

import dev.minecraftlivechaos.action.ActionChecks;
import dev.minecraftlivechaos.action.ActionEnvironment;
import dev.minecraftlivechaos.action.ActionRequest;
import dev.minecraftlivechaos.action.ActionResult;
import dev.minecraftlivechaos.action.ActionType;
import dev.minecraftlivechaos.action.GameAction;
import dev.minecraftlivechaos.config.ModConfig;

public final class PotionEffectAction implements GameAction {
    @Override
    public ActionType type() {
        return ActionType.POTION_EFFECT;
    }

    @Override
    public ActionResult execute(ActionEnvironment environment, ModConfig config, ActionRequest request) {
        var error = ActionChecks.validate(environment, config, request, true);
        if (error != null) return error;
        if (request.durationTicks() < 20 || request.durationTicks() > config.maxPotionDurationTicks()
                || request.amplifier() < 0 || request.amplifier() > config.maxPotionAmplifier()) {
            return ActionResult.failure("limit_exceeded", "Potion duration or amplifier exceeds the configured limit.");
        }
        if (!environment.isRegisteredEffect(request.effectId())) {
            return ActionResult.failure("invalid_effect", "Effect ID is not registered by Minecraft.");
        }
        return environment.applyPotionEffect(request);
    }
}


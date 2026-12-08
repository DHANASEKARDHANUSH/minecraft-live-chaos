package dev.minecraftlivechaos.action.impl;

import dev.minecraftlivechaos.action.ActionChecks;
import dev.minecraftlivechaos.action.ActionEnvironment;
import dev.minecraftlivechaos.action.ActionRequest;
import dev.minecraftlivechaos.action.ActionResult;
import dev.minecraftlivechaos.action.ActionType;
import dev.minecraftlivechaos.action.GameAction;
import dev.minecraftlivechaos.config.ModConfig;

public final class LightningAction implements GameAction {
    @Override
    public ActionType type() {
        return ActionType.LIGHTNING;
    }

    @Override
    public ActionResult execute(ActionEnvironment environment, ModConfig config, ActionRequest request) {
        var error = ActionChecks.validate(environment, config, request, true);
        return error == null ? environment.summonLightning(request) : error;
    }
}


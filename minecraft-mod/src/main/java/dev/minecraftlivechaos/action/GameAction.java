package dev.minecraftlivechaos.action;

import dev.minecraftlivechaos.config.ModConfig;

public interface GameAction {
    ActionType type();

    ActionResult execute(ActionEnvironment environment, ModConfig config, ActionRequest request);
}


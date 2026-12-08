package dev.minecraftlivechaos.action;

import dev.minecraftlivechaos.config.ModConfig;

public interface ActionEnvironment {
    boolean isServerThread();

    boolean hasWorld();

    boolean hasPlayer(String playerName);

    boolean isRegisteredMob(String identifier);

    boolean isRegisteredEffect(String identifier);

    ActionResult spawnMob(ActionRequest request);

    default ActionResult spawnTemporaryMob(ActionRequest request, ModConfig config) {
        return ActionResult.failure("unsupported_action", "Temporary mob spawning is unavailable.");
    }

    default ActionResult spawnPrimedTnt(ActionRequest request, ModConfig config) {
        return ActionResult.failure("unsupported_action", "Primed TNT spawning is unavailable.");
    }

    default ActionResult launchPlayer(ActionRequest request, ModConfig config) {
        return ActionResult.failure("unsupported_action", "Player launch is unavailable.");
    }

    ActionResult killPlayer(ActionRequest request);

    default ActionResult killPlayer(ActionRequest request, ModConfig config) {
        return killPlayer(request);
    }

    ActionResult createExplosion(ActionRequest request);

    ActionResult applyPotionEffect(ActionRequest request);

    ActionResult summonLightning(ActionRequest request);
}


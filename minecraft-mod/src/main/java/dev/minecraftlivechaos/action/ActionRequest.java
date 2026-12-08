package dev.minecraftlivechaos.action;

import java.util.UUID;

public record ActionRequest(UUID requestId, ActionType type, String targetPlayer,
                            String entityId, int count, double radius,
                            String effectId, int durationTicks, int amplifier) {
}


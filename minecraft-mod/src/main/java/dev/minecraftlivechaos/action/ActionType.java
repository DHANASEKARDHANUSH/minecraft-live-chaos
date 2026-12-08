package dev.minecraftlivechaos.action;

public enum ActionType {
    SPAWN_MOB,
    SPAWN_TEMPORARY_MOB,
    PRIMED_TNT,
    JUMP_PLAYER,
    KILL_PLAYER,
    EXPLOSION,
    POTION_EFFECT,
    LIGHTNING;

    public static ActionType parse(String value) {
        try {
            return ActionType.valueOf(value);
        } catch (IllegalArgumentException | NullPointerException exception) {
            return null;
        }
    }
}


package dev.minecraftlivechaos.action;

public record ActionResult(boolean success, String reasonCode, String message) {
    public static ActionResult success(String message) {
        return new ActionResult(true, "completed", message);
    }

    public static ActionResult failure(String reasonCode, String message) {
        return new ActionResult(false, reasonCode, message);
    }
}


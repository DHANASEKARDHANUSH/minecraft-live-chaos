package dev.minecraftlivechaos.network;

import java.time.Instant;
import java.util.UUID;

public record ActionAcknowledgement(int protocolVersion, String type, UUID requestId, String status,
                                    String acknowledgedAt, String reasonCode, String message) {
    public static ActionAcknowledgement of(UUID requestId, String status, String reasonCode, String message) {
        return new ActionAcknowledgement(1, "action.ack", requestId, status, Instant.now().toString(), reasonCode, message);
    }
}


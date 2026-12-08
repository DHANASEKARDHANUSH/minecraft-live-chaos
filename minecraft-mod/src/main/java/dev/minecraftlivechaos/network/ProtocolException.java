package dev.minecraftlivechaos.network;

import java.util.UUID;

public final class ProtocolException extends Exception {
    private final UUID requestId;
    private final String reasonCode;

    public ProtocolException(String reasonCode, String message, UUID requestId) {
        super(message);
        this.reasonCode = reasonCode;
        this.requestId = requestId;
    }

    public UUID requestId() {
        return requestId;
    }

    public String reasonCode() {
        return reasonCode;
    }
}


package dev.minecraftlivechaos.network;

import com.google.gson.Gson;
import dev.minecraftlivechaos.action.ActionRequest;
import dev.minecraftlivechaos.action.ActionResult;
import dev.minecraftlivechaos.action.GameActionExecutor;
import dev.minecraftlivechaos.config.ConfigManager;
import net.minecraft.server.MinecraftServer;
import org.java_websocket.WebSocket;
import org.slf4j.Logger;

import java.nio.charset.StandardCharsets;

public final class EventDispatcher {
    private static final Gson GSON = new Gson();
    private final GameActionExecutor executor;
    private final ConfigManager configManager;
    private final ActionRequestDecoder decoder = new ActionRequestDecoder();
    private final RequestIdCache requestIds = new RequestIdCache();
    private final Logger logger;

    public EventDispatcher(GameActionExecutor executor, ConfigManager configManager, Logger logger) {
        this.executor = executor;
        this.configManager = configManager;
        this.logger = logger;
    }

    public void accept(MinecraftServer server, WebSocket connection, String message) {
        if (message.getBytes(StandardCharsets.UTF_8).length > configManager.current().maxMessageBytes()) {
            send(connection, ActionAcknowledgement.of(null, "rejected", "message_too_large", "Message exceeds the configured size limit."));
            return;
        }

        final ActionRequest request;
        try {
            request = decoder.decode(message);
        } catch (ProtocolException exception) {
            send(connection, ActionAcknowledgement.of(exception.requestId(), "rejected",
                    exception.reasonCode(), exception.getMessage()));
            logger.warn("Rejected invalid action request: {}", exception.reasonCode());
            return;
        }

        if (!requestIds.addIfNew(request.requestId())) {
            send(connection, ActionAcknowledgement.of(request.requestId(), "rejected", "duplicate_request",
                    "This requestId was already received."));
            logger.warn("Rejected duplicate action request {}", request.requestId());
            return;
        }

        send(connection, ActionAcknowledgement.of(request.requestId(), "accepted", null,
                "Validated; queued for server-thread execution."));
        server.execute(() -> {
            ActionResult result;
            try {
                result = executor.execute(server, request);
            } catch (RuntimeException exception) {
                logger.error("Action {} failed unexpectedly (request {})", request.type(), request.requestId(), exception);
                result = ActionResult.failure("internal_error", "Minecraft could not complete the action.");
            }
            String status = result.success() ? "completed" : "failed";
            send(connection, ActionAcknowledgement.of(request.requestId(), status,
                    result.success() ? null : result.reasonCode(), result.message()));
            if (result.success()) {
                logger.info("Completed action {} for request {}", request.type(), request.requestId());
            } else {
                logger.warn("Action {} failed for request {}: {}", request.type(), request.requestId(), result.reasonCode());
            }
        });
    }

    private static void send(WebSocket connection, ActionAcknowledgement acknowledgement) {
        if (connection != null && connection.isOpen()) {
            try {
                connection.send(GSON.toJson(acknowledgement));
            } catch (RuntimeException ignored) {
                // A dropped peer must not interrupt the server-thread action or shutdown.
            }
        }
    }
}


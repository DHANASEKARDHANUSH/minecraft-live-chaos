package dev.minecraftlivechaos.network;

import dev.minecraftlivechaos.config.ConfigManager;
import net.minecraft.server.MinecraftServer;
import org.java_websocket.WebSocket;
import org.java_websocket.drafts.Draft_6455;
import org.java_websocket.handshake.ClientHandshake;
import org.java_websocket.server.WebSocketServer;
import org.slf4j.Logger;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public final class ConnectionManager {
    private final ConfigManager configManager;
    private final EventDispatcher dispatcher;
    private final Logger logger;
    private final ConnectionState state = new ConnectionState();
    private final Set<WebSocket> clients = ConcurrentHashMap.newKeySet();
    private volatile MinecraftServer server;
    private volatile LocalWebSocketServer listener;

    public ConnectionManager(ConfigManager configManager, EventDispatcher dispatcher, Logger logger) {
        this.configManager = configManager;
        this.dispatcher = dispatcher;
        this.logger = logger;
    }

    public synchronized boolean connect(MinecraftServer activeServer) {
        String pairingToken = configManager.current().pairingToken();
        if (pairingToken == null || pairingToken.length() < 32) {
            state.failed("Pairing token is missing; configure it in config/minecraft-live-chaos.json.");
            logger.error("Local listener was not started because no valid pairing token is configured.");
            return false;
        }
        if (listener != null && state.status() != ConnectionState.Status.ERROR
                && state.status() != ConnectionState.Status.STOPPED) {
            return false;
        }
        if (listener != null) {
            try {
                listener.stop(1_000);
            } catch (InterruptedException exception) {
                Thread.currentThread().interrupt();
                state.failed("Interrupted while replacing the failed listener.");
                return false;
            } catch (Exception exception) {
                logger.debug("Failed listener had already stopped: {}", exception.getClass().getSimpleName());
            }
            listener = null;
            clients.clear();
        }
        this.server = activeServer;
        state.starting();
        try {
            listener = new LocalWebSocketServer(configManager.current().port());
            listener.setReuseAddr(true);
            listener.setConnectionLostTimeout(20);
            listener.start();
            logger.info("Starting local WebSocket listener on 127.0.0.1:{}", configManager.current().port());
            return true;
        } catch (RuntimeException exception) {
            state.failed("Could not start local listener: " + exception.getClass().getSimpleName());
            listener = null;
            logger.error("Could not start local WebSocket listener on port {}", configManager.current().port(), exception);
            return false;
        }
    }

    public synchronized boolean disconnect() {
        LocalWebSocketServer current = listener;
        if (current == null) {
            state.stopped();
            return false;
        }
        state.stopping();
        for (WebSocket client : clients) {
            try {
                client.close(1001, "Minecraft server stopping");
            } catch (RuntimeException exception) {
                logger.debug("Could not close a WebSocket peer cleanly: {}", exception.getClass().getSimpleName());
            }
        }
        clients.clear();
        try {
            current.stop(1_000);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            logger.warn("Interrupted while stopping the local WebSocket listener.");
        } catch (Exception exception) {
            logger.warn("Error while stopping the local WebSocket listener: {}", exception.getClass().getSimpleName());
        } finally {
            listener = null;
            server = null;
            state.stopped();
        }
        logger.info("Local WebSocket listener stopped.");
        return true;
    }

    public String status() {
        return state.status() + " — " + state.detail() + "; connected clients=" + clients.size();
    }

    public ConnectionState.Status connectionStatus() {
        return state.status();
    }

    private final class LocalWebSocketServer extends WebSocketServer {
        private LocalWebSocketServer(int port) {
            super(new InetSocketAddress("127.0.0.1", port), List.of(new Draft_6455(
                    List.of(), configManager.current().maxMessageBytes())));
            setMaxPendingConnections(8);
        }

        @Override
        public void onOpen(WebSocket connection, ClientHandshake handshake) {
            String configured = configManager.current().pairingToken();
            String authorization = handshake.getFieldValue("Authorization");
            String supplied = authorization != null && authorization.startsWith("Bearer ")
                    ? authorization.substring("Bearer ".length()) : "";
            if (configured == null || configured.length() < 32 || !MessageDigest.isEqual(
                    configured.getBytes(StandardCharsets.UTF_8), supplied.getBytes(StandardCharsets.UTF_8))) {
                logger.warn("Rejected unauthenticated local WebSocket peer from {}", connection.getRemoteSocketAddress());
                connection.close(1008, "Invalid pairing token");
                return;
            }
            if (clients.add(connection)) state.clientConnected();
            logger.info("Local action client connected from {}", connection.getRemoteSocketAddress());
        }

        @Override
        public void onClose(WebSocket connection, int code, String reason, boolean remote) {
            if (clients.remove(connection)) state.clientDisconnected();
            logger.info("Local action client disconnected (code {}, remote={}): {}", code, remote, reason);
            // The listener stays open and accepts a reconnecting bridge client.
        }

        @Override
        public void onMessage(WebSocket connection, String message) {
            MinecraftServer currentServer = server;
            if (currentServer == null || currentServer.isStopped()) {
                connection.send(new com.google.gson.Gson().toJson(ActionAcknowledgement.of(null,
                        "rejected", "server_unavailable", "No active server is available.")));
                return;
            }
            dispatcher.accept(currentServer, connection, message);
        }

        @Override
        public void onError(WebSocket connection, Exception exception) {
            if (connection == null) {
                state.failed("Listener error: " + exception.getClass().getSimpleName());
                logger.error("Local WebSocket listener failed", exception);
            } else {
                logger.warn("WebSocket peer error from {}: {}", connection.getRemoteSocketAddress(),
                        exception.getClass().getSimpleName());
            }
        }

        @Override
        public void onStart() {
            state.listening();
            logger.info("Local WebSocket listener is ready on 127.0.0.1:{}", configManager.current().port());
        }
    }
}


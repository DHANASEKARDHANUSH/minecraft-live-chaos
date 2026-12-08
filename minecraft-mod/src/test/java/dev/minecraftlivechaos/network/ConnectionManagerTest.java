package dev.minecraftlivechaos.network;

import dev.minecraftlivechaos.action.ActionRegistry;
import dev.minecraftlivechaos.action.GameActionExecutor;
import dev.minecraftlivechaos.config.ConfigManager;
import org.java_websocket.client.WebSocketClient;
import org.java_websocket.handshake.ServerHandshake;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.slf4j.LoggerFactory;

import java.net.ServerSocket;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class ConnectionManagerTest {
    @TempDir
    Path temporaryDirectory;

    @Test
    void acceptsReconnectAfterClientConnectionLoss() throws Exception {
        int port;
        String token = "test-pairing-token-0123456789-abcdef";
        try (ServerSocket socket = new ServerSocket(0)) {
            port = socket.getLocalPort();
        }
        Path configFile = temporaryDirectory.resolve("minecraft-live-chaos.json");
        Files.writeString(configFile, """
                {"autoStart":false,"port":%d,"maxMessageBytes":16384,"maxActionsPerMinute":12,
                 "maxMobsPerRequest":3,"maxExplosionRadius":2.0,"maxPotionDurationTicks":1200,
                 "maxPotionAmplifier":1,"allowKillPlayer":false,"allowExplosion":false,"allowLightning":false,
                 "pairingToken":"%s"}
                """.formatted(port, token));
        var logger = LoggerFactory.getLogger("connection-test");
        var config = new ConfigManager(temporaryDirectory, logger);
        config.load();
        var executor = new GameActionExecutor(new ActionRegistry(), config);
        var dispatcher = new EventDispatcher(executor, config, logger);
        var manager = new ConnectionManager(config, dispatcher, logger);

        WebSocketClient first = null;
        WebSocketClient second = null;
        try {
            assertTrue(manager.connect(null));
            await(() -> manager.connectionStatus() == ConnectionState.Status.LISTENING, Duration.ofSeconds(5));

            WebSocketClient unauthorized = client(port, "wrong-token");
            unauthorized.connectBlocking(5, TimeUnit.SECONDS);
            await(() -> !unauthorized.isOpen(), Duration.ofSeconds(5));
            assertTrue(manager.status().contains("connected clients=0"));

            first = client(port, token);
            assertTrue(first.connectBlocking(5, TimeUnit.SECONDS));
            await(() -> manager.status().contains("connected clients=1"), Duration.ofSeconds(5));
            first.closeBlocking();
            await(() -> manager.status().contains("connected clients=0"), Duration.ofSeconds(5));
            assertEquals(ConnectionState.Status.LISTENING, manager.connectionStatus());

            second = client(port, token);
            assertTrue(second.connectBlocking(5, TimeUnit.SECONDS));
            await(() -> manager.status().contains("connected clients=1"), Duration.ofSeconds(5));
            assertEquals(ConnectionState.Status.LISTENING, manager.connectionStatus());
        } finally {
            if (first != null && first.isOpen()) first.closeBlocking();
            if (second != null && second.isOpen()) second.closeBlocking();
            manager.disconnect();
        }
    }

    private static WebSocketClient client(int port, String token) throws Exception {
        return new WebSocketClient(new URI("ws://127.0.0.1:" + port + "/minecraft-live-chaos/v1"),
                new org.java_websocket.drafts.Draft_6455(), java.util.Map.of("Authorization", "Bearer " + token), 0) {
            @Override public void onOpen(ServerHandshake handshake) { }
            @Override public void onMessage(String message) { }
            @Override public void onClose(int code, String reason, boolean remote) { }
            @Override public void onError(Exception exception) { }
        };
    }

    private static void await(BooleanSupplier condition, Duration timeout) throws InterruptedException {
        long deadline = System.nanoTime() + timeout.toNanos();
        while (!condition.getAsBoolean() && System.nanoTime() < deadline) {
            Thread.sleep(20);
        }
        assertTrue(condition.getAsBoolean(), "Condition was not reached within " + timeout);
    }
}


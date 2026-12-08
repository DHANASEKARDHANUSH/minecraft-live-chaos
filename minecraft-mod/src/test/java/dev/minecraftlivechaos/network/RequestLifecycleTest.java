package dev.minecraftlivechaos.network;

import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class RequestLifecycleTest {
    @Test
    void rejectsDuplicateRequestIds() {
        RequestIdCache cache = new RequestIdCache();
        UUID id = UUID.fromString("00000000-0000-0000-0000-000000000001");
        assertTrue(cache.addIfNew(id));
        assertFalse(cache.addIfNew(id));
    }

    @Test
    void connectionLossLeavesListenerReadyForReconnect() {
        ConnectionState state = new ConnectionState();
        state.starting();
        state.listening();
        state.clientConnected();
        assertEquals(ConnectionState.Status.LISTENING, state.status());
        assertEquals(1, state.activeClients());

        state.clientDisconnected();
        assertEquals(ConnectionState.Status.LISTENING, state.status());
        assertEquals(0, state.activeClients());

        state.clientConnected();
        assertEquals(1, state.activeClients());
    }

    @Test
    void disconnectClearsConnectedClientCount() {
        ConnectionState state = new ConnectionState();
        state.listening();
        state.clientConnected();
        state.stopped();
        assertEquals(ConnectionState.Status.STOPPED, state.status());
        assertEquals(0, state.activeClients());
    }
}


package dev.minecraftlivechaos.network;

import dev.minecraftlivechaos.action.ActionType;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

final class ActionRequestDecoderTest {
    private final ActionRequestDecoder decoder = new ActionRequestDecoder();

    @Test
    void decodesAValidActionRequest() throws ProtocolException {
        var request = decoder.decode(request("SPAWN_MOB", "\"player\":\"Alex\",\"entityId\":\"minecraft:zombie\",\"count\":2"));
        assertEquals(ActionType.SPAWN_MOB, request.type());
        assertEquals(2, request.count());
        assertNotNull(request.requestId());
    }

    @Test
    void rejectsInvalidActionIdentifier() {
        ProtocolException error = assertThrows(ProtocolException.class,
                () -> decoder.decode(request("org.example.DestroyWorld", "\"player\":\"Alex\"")));
        assertEquals("invalid_action", error.reasonCode());
    }

    @Test
    void rejectsMalformedAndUnnamespacedEntityIdentifiers() {
        ProtocolException error = assertThrows(ProtocolException.class,
                () -> decoder.decode(request("SPAWN_MOB", "\"player\":\"Alex\",\"entityId\":\"net.minecraft.Zombie\",\"count\":1")));
        assertEquals("invalid_request", error.reasonCode());
    }

    @Test
    void rejectsUnknownFieldsAndNonIntegralLimits() {
        assertThrows(ProtocolException.class, () -> decoder.decode(request("KILL_PLAYER", "\"player\":\"Alex\",\"class\":\"X\"")));
        assertThrows(ProtocolException.class, () -> decoder.decode(request("SPAWN_MOB", "\"player\":\"Alex\",\"entityId\":\"minecraft:pig\",\"count\":1.5")));
    }

    @Test
    void decodesTemporaryMobTntAndJumpRequests() throws ProtocolException {
        assertEquals(ActionType.SPAWN_TEMPORARY_MOB, decoder.decode(request(
                "SPAWN_TEMPORARY_MOB", "\"player\":\"Alex\",\"entityId\":\"minecraft:zombie\"")).type());
        assertEquals(ActionType.PRIMED_TNT, decoder.decode(request("PRIMED_TNT", "\"player\":\"Alex\"")).type());
        assertEquals(ActionType.JUMP_PLAYER, decoder.decode(request("JUMP_PLAYER", "\"player\":\"Alex\"")).type());
    }

    private static String request(String action, String parameters) {
        return "{\"protocolVersion\":1,\"type\":\"action.request\",\"requestId\":\"00000000-0000-0000-0000-000000000001\","
                + "\"createdAt\":\"2026-12-08T00:00:00Z\",\"action\":{\"type\":\"" + action
                + "\",\"parameters\":{" + parameters + "}}}";
    }
}


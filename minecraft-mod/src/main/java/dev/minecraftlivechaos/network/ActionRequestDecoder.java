package dev.minecraftlivechaos.network;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParseException;
import com.google.gson.JsonParser;
import dev.minecraftlivechaos.action.ActionRequest;
import dev.minecraftlivechaos.action.ActionType;
import net.minecraft.resources.Identifier;

import java.time.Instant;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;

public final class ActionRequestDecoder {
    private static final Set<String> ROOT_FIELDS = Set.of("protocolVersion", "type", "requestId", "createdAt", "action");
    private static final Pattern PLAYER_NAME = Pattern.compile("[A-Za-z0-9_]{1,16}");

    public ActionRequest decode(String json) throws ProtocolException {
        JsonObject root;
        try {
            JsonElement parsed = JsonParser.parseString(json);
            if (!parsed.isJsonObject()) throw invalid("Message must be a JSON object.", null);
            root = parsed.getAsJsonObject();
        } catch (JsonParseException exception) {
            throw invalid("Message is not valid JSON.", null);
        }

        UUID requestId = tryUuid(root.get("requestId"));
        if (!root.keySet().equals(ROOT_FIELDS)) {
            throw invalid("Message fields do not match the protocol v1 action request.", requestId);
        }
        if (!isInteger(root.get("protocolVersion"), 1) || !isString(root.get("type"), "action.request")) {
            throw invalid("Unsupported protocol version or message type.", requestId);
        }
        if (requestId == null) throw invalid("requestId must be a UUID.", null);
        if (!isStringValue(root.get("createdAt"))) throw invalid("createdAt must be an ISO-8601 timestamp.", requestId);
        try {
            Instant.parse(root.get("createdAt").getAsString());
        } catch (RuntimeException exception) {
            throw invalid("createdAt must be an ISO-8601 timestamp.", requestId);
        }

        if (!root.get("action").isJsonObject()) throw invalid("action must be an object.", requestId);
        JsonObject action = root.getAsJsonObject("action");
        if (!action.keySet().equals(Set.of("type", "parameters")) || !isStringValue(action.get("type"))
                || !action.get("parameters").isJsonObject()) {
            throw invalid("action requires only type and parameters fields.", requestId);
        }
        ActionType actionType = ActionType.parse(action.get("type").getAsString());
        if (actionType == null) throw new ProtocolException("invalid_action", "Action identifier is not supported.", requestId);

        JsonObject parameters = action.getAsJsonObject("parameters");
        return switch (actionType) {
            case SPAWN_MOB -> decodeSpawn(requestId, parameters);
            case SPAWN_TEMPORARY_MOB -> decodeTemporaryMob(requestId, parameters);
            case PRIMED_TNT, JUMP_PLAYER -> decodePlayerOnly(requestId, actionType, parameters);
            case KILL_PLAYER -> decodeKill(requestId, parameters);
            case EXPLOSION -> decodeExplosion(requestId, parameters);
            case POTION_EFFECT -> decodePotion(requestId, parameters);
            case LIGHTNING -> decodeLightning(requestId, parameters);
        };
    }

    private ActionRequest decodeSpawn(UUID id, JsonObject parameters) throws ProtocolException {
        requireFields(parameters, Set.of("player", "entityId", "count"), id);
        String player = player(parameters.get("player"), id);
        String entityId = identifier(parameters.get("entityId"), "entityId", id);
        int count = integer(parameters.get("count"), 1, 10, "count", id);
        return new ActionRequest(id, ActionType.SPAWN_MOB, player, entityId, count, 0, null, 0, 0);
    }

    private ActionRequest decodeKill(UUID id, JsonObject parameters) throws ProtocolException {
        requireFields(parameters, Set.of("player"), id);
        return new ActionRequest(id, ActionType.KILL_PLAYER, player(parameters.get("player"), id), null, 0, 0, null, 0, 0);
    }

    private ActionRequest decodeTemporaryMob(UUID id, JsonObject parameters) throws ProtocolException {
        requireFields(parameters, Set.of("player", "entityId"), id);
        String player = player(parameters.get("player"), id);
        String entityId = identifier(parameters.get("entityId"), "entityId", id);
        return new ActionRequest(id, ActionType.SPAWN_TEMPORARY_MOB, player, entityId, 1, 0, null, 0, 0);
    }

    private ActionRequest decodePlayerOnly(UUID id, ActionType type, JsonObject parameters)
            throws ProtocolException {
        requireFields(parameters, Set.of("player"), id);
        return new ActionRequest(id, type, player(parameters.get("player"), id), null, 0, 0, null, 0, 0);
    }

    private ActionRequest decodeExplosion(UUID id, JsonObject parameters) throws ProtocolException {
        requireFields(parameters, Set.of("player", "radius"), id);
        JsonElement radiusElement = parameters.get("radius");
        if (radiusElement == null || !radiusElement.isJsonPrimitive() || !radiusElement.getAsJsonPrimitive().isNumber()) {
            throw invalid("radius must be a number.", id);
        }
        double radius = radiusElement.getAsDouble();
        if (!Double.isFinite(radius) || radius < 0.5 || radius > 4.0) throw invalid("radius must be between 0.5 and 4.0.", id);
        return new ActionRequest(id, ActionType.EXPLOSION, player(parameters.get("player"), id), null, 0, radius, null, 0, 0);
    }

    private ActionRequest decodePotion(UUID id, JsonObject parameters) throws ProtocolException {
        requireFields(parameters, Set.of("player", "effectId", "durationTicks", "amplifier"), id);
        String player = player(parameters.get("player"), id);
        String effectId = identifier(parameters.get("effectId"), "effectId", id);
        int duration = integer(parameters.get("durationTicks"), 20, 12_000, "durationTicks", id);
        int amplifier = integer(parameters.get("amplifier"), 0, 4, "amplifier", id);
        return new ActionRequest(id, ActionType.POTION_EFFECT, player, null, 0, 0, effectId, duration, amplifier);
    }

    private ActionRequest decodeLightning(UUID id, JsonObject parameters) throws ProtocolException {
        requireFields(parameters, Set.of("player"), id);
        return new ActionRequest(id, ActionType.LIGHTNING, player(parameters.get("player"), id), null, 0, 0, null, 0, 0);
    }

    private static String player(JsonElement element, UUID id) throws ProtocolException {
        if (!isStringValue(element) || !PLAYER_NAME.matcher(element.getAsString()).matches()) {
            throw invalid("player must be an online Minecraft username.", id);
        }
        return element.getAsString();
    }

    private static String identifier(JsonElement element, String field, UUID id) throws ProtocolException {
        if (!isStringValue(element)) throw invalid(field + " must be a Minecraft registry identifier.", id);
        String value = element.getAsString();
        Identifier parsed = Identifier.tryParse(value);
        if (parsed == null || !value.contains(":")) {
            throw invalid(field + " must use a namespaced ID such as minecraft:zombie.", id);
        }
        return value;
    }

    private static int integer(JsonElement element, int min, int max, String field, UUID id) throws ProtocolException {
        try {
            if (element == null || !element.isJsonPrimitive() || !element.getAsJsonPrimitive().isNumber()) throw new NumberFormatException();
            int value = element.getAsBigDecimal().intValueExact();
            if (value < min || value > max) throw new ArithmeticException();
            return value;
        } catch (NumberFormatException | ArithmeticException exception) {
            throw invalid(field + " must be an integer between " + min + " and " + max + ".", id);
        }
    }

    private static void requireFields(JsonObject object, Set<String> fields, UUID id) throws ProtocolException {
        if (!object.keySet().equals(fields)) throw invalid("Action parameters contain missing or unknown fields.", id);
    }

    private static boolean isInteger(JsonElement element, int expected) {
        try {
            return element != null && element.isJsonPrimitive() && element.getAsJsonPrimitive().isNumber()
                    && element.getAsBigDecimal().intValueExact() == expected;
        } catch (ArithmeticException exception) {
            return false;
        }
    }

    private static boolean isString(JsonElement element, String expected) {
        return isStringValue(element) && expected.equals(element.getAsString());
    }

    private static boolean isStringValue(JsonElement element) {
        return element != null && element.isJsonPrimitive() && element.getAsJsonPrimitive().isString();
    }

    private static UUID tryUuid(JsonElement element) {
        try {
            if (!isStringValue(element)) return null;
            String value = element.getAsString();
            UUID parsed = UUID.fromString(value);
            return parsed.toString().equalsIgnoreCase(value) ? parsed : null;
        } catch (IllegalArgumentException exception) {
            return null;
        }
    }

    private static ProtocolException invalid(String message, UUID id) {
        return new ProtocolException("invalid_request", message, id);
    }
}


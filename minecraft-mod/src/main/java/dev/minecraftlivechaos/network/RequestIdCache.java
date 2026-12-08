package dev.minecraftlivechaos.network;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

public final class RequestIdCache {
    private static final int CAPACITY = 8_192;
    private static final Duration TTL = Duration.ofMinutes(30);
    private final Clock clock;
    private final Map<UUID, Instant> seen = new LinkedHashMap<>();

    public RequestIdCache() {
        this(Clock.systemUTC());
    }

    RequestIdCache(Clock clock) {
        this.clock = clock;
    }

    public synchronized boolean addIfNew(UUID requestId) {
        Instant now = clock.instant();
        seen.entrySet().removeIf(entry -> !entry.getValue().plus(TTL).isAfter(now));
        if (seen.containsKey(requestId)) return false;
        while (seen.size() >= CAPACITY) {
            seen.remove(seen.keySet().iterator().next());
        }
        seen.put(requestId, now);
        return true;
    }
}


package dev.minecraftlivechaos.action;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.Deque;

public final class ActionRateLimiter {
    private static final Duration WINDOW = Duration.ofMinutes(1);
    private final Clock clock;
    private final Deque<Instant> accepted = new ArrayDeque<>();

    public ActionRateLimiter() {
        this(Clock.systemUTC());
    }

    ActionRateLimiter(Clock clock) {
        this.clock = clock;
    }

    public synchronized boolean tryAcquire(int maxPerMinute) {
        Instant now = clock.instant();
        while (!accepted.isEmpty() && !accepted.peekFirst().plus(WINDOW).isAfter(now)) {
            accepted.removeFirst();
        }
        if (accepted.size() >= maxPerMinute) {
            return false;
        }
        accepted.addLast(now);
        return true;
    }
}


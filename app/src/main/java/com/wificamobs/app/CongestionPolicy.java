package com.wificamobs.app;

/** Five-second samples of actual sender queue pressure, not scene brightness or FPS. */
final class CongestionPolicy {
    private int ceiling = Integer.MAX_VALUE;
    private int busy, quiet;
    private long lastSampleAt = -1;

    int sampleAt(long now, int requested, Boolean connected, Boolean congested) {
        if (lastSampleAt >= 0 && (now < lastSampleAt || now - lastSampleAt > 10000L)) {
            busy = quiet = 0;
        }
        lastSampleAt = now;
        if (connected == null) {
            busy = quiet = 0;
            return Math.min(requested, ceiling);
        }
        return sample(requested, connected, congested);
    }

    int sample(int requested, boolean connected, Boolean congested) {
        if (!connected) {
            ceiling = Integer.MAX_VALUE;
            busy = quiet = 0;
            return requested;
        }
        int current = Math.min(requested, ceiling);
        if (congested == null) {
            busy = quiet = 0;
            return current;
        }
        if (congested) {
            quiet = 0;
            if (++busy >= 2) {
                ceiling = Math.max(Math.min(requested, 4), (current * 3) / 4);
                busy = 0;
            }
        } else {
            busy = 0;
            if (++quiet >= 6) {
                ceiling = Math.min(requested, current + 2);
                if (ceiling >= requested) ceiling = Integer.MAX_VALUE;
                quiet = 0;
            }
        }
        return Math.min(requested, ceiling);
    }
}

package com.wificamobs.app;

/** One pending display-only value per listener, at most one new post per second. */
final class BitrateUiGate {
    private boolean pending;
    private long latest, lastPost = -1;

    synchronized boolean offer(long now, long bitrate) {
        if (bitrate < 0) return false;
        if (pending) {
            latest = bitrate;
            return false;
        }
        if (lastPost >= 0 && now >= lastPost && now - lastPost < 1000L) return false;
        latest = bitrate;
        lastPost = now;
        pending = true;
        return true;
    }

    synchronized long take() {
        pending = false;
        return latest;
    }
}

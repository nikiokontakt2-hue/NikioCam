package com.wificamobs.app;

/** Sample no more than every 15s. Current is net battery current, not USB input. */
final class PowerPolicy {
    private int bad, good;
    private int lastPlugged = -1;
    private boolean limited;
    private long lastSampleAt = -1;

    static int validPlugged(int plugged) {
        return plugged == 0 || plugged == 1 || plugged == 2 || plugged == 4 || plugged == 8 ? plugged : -1;
    }

    static double currentMa(int rawMicroamps) {
        return rawMicroamps >= -20000000 && rawMicroamps <= 20000000 ? rawMicroamps / 1000.0 : Double.NaN;
    }

    int sampleAt(long now, int plugged, double currentMa, int requested) {
        if (lastSampleAt >= 0 && (now < lastSampleAt || now - lastSampleAt > 30000L)) {
            bad = good = 0;
        }
        lastSampleAt = now;
        return sample(plugged, currentMa, requested);
    }

    int sample(int plugged, double currentMa, int requested) {
        plugged = validPlugged(plugged);
        // Do not accumulate evidence across different power sources. Keep a
        // previously active cap until recovery is confirmed on the new source.
        if (plugged != lastPlugged) {
            bad = good = 0;
            lastPlugged = plugged;
        }
        if (plugged == 0) {
            bad = good = 0;
            limited = false;
        } else if (plugged < 0 || !Double.isFinite(currentMa) || Math.abs(currentMa) > 20000) {
            bad = good = 0;
        } else if (currentMa <= -300) {
            good = 0;
            if (bad < 4) bad++;
            if (bad >= 4) limited = true;
        } else if (currentMa >= 100) {
            bad = 0;
            if (good < 6) good++;
            if (good >= 6) limited = false;
        } else {
            bad = good = 0;
        }
        return cap(requested);
    }

    int cap(int requested) { return limited ? Math.min(requested, 12) : requested; }
    boolean limited() { return limited; }
}

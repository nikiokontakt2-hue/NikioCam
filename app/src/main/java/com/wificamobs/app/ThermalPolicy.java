package com.wificamobs.app;

/** Android thermal status levels: 0 none, 3 severe, 4 critical. No automatic restart. */
final class ThermalPolicy {
    private boolean limited;
    private int coolSamples;
    int sample(int level, int requestedMbps) {
        if (level >= 4) return 0;
        if (level >= 3) {
            limited = true;
            coolSamples = 0;
        } else if (level >= 0 && level <= 1 && limited) {
            if (++coolSamples >= 6) {
                limited = false;
                coolSamples = 0;
            }
        } else {
            coolSamples = 0;
        }
        return limited ? Math.min(requestedMbps, 12) : requestedMbps;
    }
}

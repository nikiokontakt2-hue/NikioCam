package com.wificamobs.app;

/** Early, hysteretic runtime cap. Never modify persisted preferences or auto-start. */
final class ThermalPolicy {
    private int cap = Integer.MAX_VALUE;
    private int coolSamples;
    int sample(int level, int requestedMbps) {
        if (level >= 4) return 0;
        if (level >= 2) {
            cap = Math.min(cap, level >= 3 ? 12 : 16);
            coolSamples = 0;
        } else if (level >= 0 && cap != Integer.MAX_VALUE) {
            if (++coolSamples >= 6) {
                cap = Integer.MAX_VALUE;
                coolSamples = 0;
            }
        } else {
            coolSamples = 0;
        }
        return Math.min(requestedMbps, cap);
    }
}

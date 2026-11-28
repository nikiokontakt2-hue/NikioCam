package com.wificamobs.app;

/** Bounded AE compensation feedback. Input is one measured sensor window per second. */
final class AdaptiveExposure {
    private final int baseline, minimum, step;
    private int current, slow, bright, cooldown;
    AdaptiveExposure(int baseline, int minimum, int step) {
        this.baseline = baseline;
        this.minimum = Math.min(baseline, minimum);
        this.step = Math.max(1, step);
        this.current = baseline;
    }
    int current() { return current; }
    int sample(double fps, long exposureNs) {
        if (!Double.isFinite(fps) || exposureNs <= 0L) {
            slow = bright = 0;
            return current;
        }
        if (cooldown > 0) {
            cooldown--;
            return current;
        }
        slow = fps < 53.0 && exposureNs >= 15_000_000L ? slow + 1 : 0;
        bright = fps >= 57.0 && exposureNs < 10_000_000L ? bright + 1 : 0;
        if (slow >= 2 && current > minimum) {
            current = Math.max(minimum, current - step);
            slow = bright = 0;
            cooldown = 3;
        } else if (bright >= 8 && current < baseline) {
            current = Math.min(baseline, current + step);
            slow = bright = 0;
            cooldown = 3;
        }
        return current;
    }
}

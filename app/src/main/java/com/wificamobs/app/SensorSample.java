package com.wificamobs.app;

import java.util.Locale;

/** Immutable measurements, with a lazily formatted display-only cache. */
final class SensorSample {
    final int generation;
    final long at;
    final double fps;
    final Long exposure, duration;
    final Integer iso, aeMin, aeMax;
    final Float focus;
    private volatile String display;

    SensorSample(int generation, long at, double fps, Long exposure, Long duration,
                 Integer iso, Integer aeMin, Integer aeMax, Float focus) {
        this.generation = generation; this.at = at; this.fps = fps;
        this.exposure = exposure; this.duration = duration; this.iso = iso;
        this.aeMin = aeMin; this.aeMax = aeMax; this.focus = focus;
    }

    boolean fresh(int expectedGeneration, long now) {
        return generation == expectedGeneration && now >= at && now - at <= 2500L;
    }

    String text() {
        String cached = display;
        if (cached != null) return cached;
        cached = String.format(Locale.US, "Matryca: %.1f FPS | ekspozycja: %s ms | ISO: %s | klatka: %s ms | AE: %s",
                fps, exposure == null ? "—" : String.format(Locale.US, "%.1f", exposure / 1e6),
                iso == null ? "—" : iso.toString(),
                duration == null ? "—" : String.format(Locale.US, "%.1f", duration / 1e6),
                aeMin == null || aeMax == null ? "—" : "[" + aeMin + ", " + aeMax + "]")
                + (focus == null ? "" : String.format(Locale.US, " | ostrość %.2f D", focus));
        display = cached;
        return cached;
    }
}

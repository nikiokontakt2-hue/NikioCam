package com.wificamobs.app;

public final class SensorSampleTest {
    private static void check(boolean b) { if (!b) throw new AssertionError(); }
    public static void main(String[] args) {
        SensorSample s = new SensorSample(2, 1000, 59.7, 16700000L, 16700000L, 400, 15, 60, 1.25f);
        check(s.fresh(2, 1000) && s.fresh(2, 3500));
        check(!s.fresh(2, 3501) && !s.fresh(3, 1000) && !s.fresh(2, 999));
        String display = s.text();
        check(display.equals("Matryca: 59.7 FPS | ekspozycja: 16.7 ms | ISO: 400 | klatka: 16.7 ms | AE: [15, 60] | ostrość 1.25 D"));
        check(display == s.text());
        SensorSample missing = new SensorSample(3, 4000, 30, null, null, null, null, null, null);
        check(missing.text().equals("Matryca: 30.0 FPS | ekspozycja: — ms | ISO: — | klatka: — ms | AE: —"));
        check(s.fps == 59.7 && s.exposure == 16700000L && s.iso == 400);
        System.out.println("PASS: freshness, generation, rollback, exact display, cache, missing values");
    }
}

package com.wificamobs.app;

public final class AdaptiveExposureTest {
    private static void check(int expected, int actual) {
        if (expected != actual) throw new AssertionError(expected + " != " + actual);
    }
    private static void testDropAndCooldown() {
        AdaptiveExposure a = new AdaptiveExposure(0, -6, 2);
        check(0, a.sample(30, 30_000_000L));
        check(-2, a.sample(30, 30_000_000L));
        for (int i = 0; i < 3; i++) check(-2, a.sample(30, 30_000_000L));
        check(-2, a.sample(30, 30_000_000L));
        check(-4, a.sample(30, 30_000_000L));
    }
    private static void testBoundsAndRecovery() {
        AdaptiveExposure a = new AdaptiveExposure(3, -3, 2);
        for (int i = 0; i < 100; i++) a.sample(30, 30_000_000L);
        check(-3, a.current());
        for (int i = 0; i < 7; i++) check(-3, a.sample(60, 5_000_000L));
        check(-1, a.sample(60, 5_000_000L));
        for (int i = 0; i < 100; i++) a.sample(60, 5_000_000L);
        check(3, a.current());
    }
    private static void testNoChangeWhenUnrelated() {
        AdaptiveExposure a = new AdaptiveExposure(0, -6, 2);
        for (int i = 0; i < 20; i++) check(0, a.sample(30, 5_000_000L));
        check(0, a.sample(30, 30_000_000L));
        check(0, a.sample(Double.NaN, 30_000_000L));
        check(0, a.sample(30, 30_000_000L));
        check(0, a.sample(30, 0L));
        check(0, a.sample(30, 30_000_000L));
    }
    public static void main(String[] args) {
        testDropAndCooldown();
        testBoundsAndRecovery();
        testNoChangeWhenUnrelated();
        System.out.println("3/3 PASS");
    }
}

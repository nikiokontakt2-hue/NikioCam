package com.wificamobs.app;

public final class EnergyContinuityTest {
    private static void eq(int expected, int actual) {
        if (expected != actual) throw new AssertionError(expected + " != " + actual);
    }
    private static void check(boolean value) {
        if (!value) throw new AssertionError("Invalid current conversion");
    }
    public static void main(String[] args) {
        PowerPolicy p = new PowerPolicy();
        for (int i = 0; i < 3; i++) eq(20, p.sampleAt(i * 15000L, 2, -400, 20));
        for (int i = 0; i < 3; i++) eq(20, p.sampleAt(90000L + i * 15000L, 2, -400, 20));
        eq(12, p.sampleAt(135000L, 2, -400, 20));
        for (int i = 0; i < 5; i++) eq(12, p.sampleAt(150000L + i * 15000L, 2, 150, 20));
        for (int i = 0; i < 5; i++) eq(12, p.sampleAt(300000L + i * 15000L, 2, 150, 20));
        eq(20, p.sampleAt(375000L, 2, 150, 20));
        for (int i = 0; i < 8; i++) eq(20, p.sample(3, -400, 20));
        for (int i = 0; i < 8; i++) eq(20, p.sample(2, -20001, 20));
        for (int i = 0; i < 4; i++) p.sample(2, -400, 20);
        for (int i = 0; i < 8; i++) eq(12, p.sample(99, 150, 20));
        eq(20, p.sample(0, Double.NaN, 20));
        check(Double.isNaN(PowerPolicy.currentMa(Integer.MIN_VALUE)));
        check(Double.isNaN(PowerPolicy.currentMa(Integer.MAX_VALUE)));
        check(PowerPolicy.currentMa(-400000) == -400.0);
        check(PowerPolicy.currentMa(0) == 0.0);
        ThermalPolicy t = new ThermalPolicy();
        eq(12, t.sampleAt(0, 3, 20));
        for (int i = 1; i <= 5; i++) eq(12, t.sampleAt(i * 5000L, 1, 20));
        for (int i = 0; i < 5; i++) eq(12, t.sampleAt(50000L + i * 5000L, 1, 20));
        eq(20, t.sampleAt(75000L, 1, 20));
        eq(16, t.sampleAt(80000L, 2, 20));
        for (int i = 1; i <= 5; i++) eq(16, t.sampleAt(80000L + i * 5000L, 0, 20));
        eq(16, t.sampleAt(10L, 0, 20));
        eq(0, t.sampleAt(11L, 4, 20));
        System.out.println("PASS: power gaps, recovery gaps, invalid inputs, unplug, conversion, thermal gaps, clock rollback, critical stop");
    }
}

package com.wificamobs.app;

public final class CongestionContinuityTest {
    private static void eq(int expected, int actual) {
        if (expected != actual) throw new AssertionError(expected + " != " + actual);
    }
    public static void main(String[] args) {
        CongestionPolicy p = new CongestionPolicy();
        eq(20, p.sampleAt(0, 20, true, true));
        eq(20, p.sampleAt(20000, 20, true, true));
        eq(15, p.sampleAt(25000, 20, true, true));
        for (int i = 0; i < 5; i++) eq(15, p.sampleAt(30000 + i * 5000, 20, true, false));
        eq(15, p.sampleAt(55000, 20, null, null));
        for (int i = 0; i < 5; i++) eq(15, p.sampleAt(60000 + i * 5000, 20, true, false));
        eq(15, p.sampleAt(100000, 20, true, false));
        for (int i = 1; i <= 4; i++) eq(15, p.sampleAt(100000 + i * 5000, 20, true, false));
        eq(17, p.sampleAt(125000, 20, true, false));
        eq(17, p.sampleAt(130000, 20, true, true));
        eq(17, p.sampleAt(1, 20, true, true));
        eq(12, p.sampleAt(5001, 20, true, true));
        eq(8, p.sampleAt(10001, 8, null, null));
        eq(20, p.sampleAt(15001, 20, false, null));
        System.out.println("PASS: gap, unknown connection, recovery, rollback, user cap, confirmed disconnect");
    }
}

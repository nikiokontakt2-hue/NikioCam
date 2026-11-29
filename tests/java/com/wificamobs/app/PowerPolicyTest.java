package com.wificamobs.app;
public final class PowerPolicyTest {
    private static void eq(int expected, int actual) {
        if (expected != actual) throw new AssertionError(expected + " != " + actual);
    }
    public static void main(String[] args) {
        PowerPolicy p = new PowerPolicy();
        for (int i=0;i<3;i++) eq(20,p.sample(2,-400,20));
        eq(12,p.sample(2,-400,20));
        eq(8,p.cap(8));
        eq(12,p.sample(2,Double.NaN,20));
        for (int i=0;i<5;i++) eq(12,p.sample(2,150,20));
        eq(20,p.sample(2,150,20));
        for (int i=0;i<3;i++) eq(20,p.sample(2,-400,20));
        eq(20,p.sample(2,-50,20));
        for (int i=0;i<3;i++) eq(20,p.sample(2,-400,20));
        eq(12,p.sample(2,-400,20));
        eq(20,p.sample(0,-400,20));
        eq(20,p.sample(-1,-400,20));
        PowerPolicy changed = new PowerPolicy();
        for (int i=0;i<3;i++) eq(20,changed.sample(2,-400,20));
        for (int i=0;i<3;i++) eq(20,changed.sample(1,-400,20));
        eq(12,changed.sample(1,-400,20));
        for (int i=0;i<5;i++) eq(12,changed.sample(1,150,20));
        for (int i=0;i<5;i++) eq(12,changed.sample(2,150,20));
        eq(20,changed.sample(2,150,20));
        System.out.println("PASS: sustained deficit, recovery, unknown, interruption, unplug, requested limit, source changes");
    }
}

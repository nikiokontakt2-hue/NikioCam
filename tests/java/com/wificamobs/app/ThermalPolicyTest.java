package com.wificamobs.app;
public final class ThermalPolicyTest {
    private static void check(int expected, int actual) { if (expected != actual) throw new AssertionError(expected + " != " + actual); }
    public static void main(String[] args) {
        ThermalPolicy p = new ThermalPolicy();
        check(30, p.sample(0,30)); check(16,p.sample(2,30)); check(8,p.sample(2,8));
        check(12,p.sample(3,20)); check(12,p.sample(2,20)); check(8,p.sample(3,8));
        for(int i=0;i<5;i++) check(12,p.sample(1,20)); check(20,p.sample(1,20));
        check(12,p.sample(3,20)); for(int i=0;i<5;i++) check(12,p.sample(0,20)); check(12,p.sample(2,20)); check(12,p.sample(0,20));
        check(12,p.sample(-1,20)); for(int i=0;i<5;i++) check(12,p.sample(0,20)); check(20,p.sample(0,20));
        check(0,p.sample(4,20)); check(0,p.sample(6,20));
        System.out.println("6/6 PASS: early cap, severe cap, cool recovery, interrupted recovery, unknown, critical stop");
    }
}

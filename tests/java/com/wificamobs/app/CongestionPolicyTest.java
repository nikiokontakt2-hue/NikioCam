package com.wificamobs.app;

public final class CongestionPolicyTest {
    static void check(int expected, int actual) {
        if (expected != actual) throw new AssertionError(expected + " != " + actual);
    }
    public static void main(String[] args) {
        CongestionPolicy p = new CongestionPolicy();
        check(20,p.sample(20,true,true)); check(15,p.sample(20,true,true));
        for(int i=0;i<5;i++) check(15,p.sample(20,true,false));
        check(17,p.sample(20,true,false));
        for(int i=0;i<100;i++) p.sample(20,true,true);
        check(4,p.sample(20,true,null)); check(2,p.sample(2,true,true));
        check(20,p.sample(20,false,null));
        check(20,p.sample(20,true,true)); check(20,p.sample(20,true,null));
        check(20,p.sample(20,true,true));
        System.out.println("PASS: decrease, recovery, floor, reset and unknown samples");
    }
}

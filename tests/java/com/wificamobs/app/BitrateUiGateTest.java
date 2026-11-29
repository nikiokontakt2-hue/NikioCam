package com.wificamobs.app;

import java.util.concurrent.atomic.AtomicInteger;

public final class BitrateUiGateTest {
    private static void check(boolean value) { if (!value) throw new AssertionError(); }
    public static void main(String[] args) throws InterruptedException {
        BitrateUiGate g = new BitrateUiGate();
        check(!g.offer(0, -1));
        check(g.offer(0, 10));
        for (int i = 0; i < 100000; i++) check(!g.offer(i, i));
        check(g.take() == 99999);
        check(g.offer(100000, 20));
        check(g.take() == 20);
        check(!g.offer(100999, 30));
        check(g.offer(101000, 40));
        check(g.take() == 40);
        check(g.offer(5, 0));
        check(g.take() == 0);
        BitrateUiGate concurrent = new BitrateUiGate();
        AtomicInteger posts = new AtomicInteger();
        Thread[] threads = new Thread[4];
        for (int i = 0; i < threads.length; i++) {
            threads[i] = new Thread(() -> {
                for (int j = 0; j < 25000; j++) if (concurrent.offer(j, j)) posts.incrementAndGet();
            });
            threads[i].start();
        }
        for (Thread t : threads) t.join();
        check(posts.get() == 1);
        check(concurrent.take() == 24999);
        System.out.println("PASS: bounded pending slot, rate limit, rollback, invalid input, 200000 offers including concurrent producers");
    }
}

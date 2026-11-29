package com.wificamobs.app;

public final class FpsWindowTest {
    private static void check(boolean b) { if (!b) throw new AssertionError(); }
    public static void main(String[] args) {
        FpsWindow w = new FpsWindow();
        check(w.size() == 0 && w.average() == 0);
        int[] reference = new int[5];
        for (int i = 0; i < 100000; i++) {
            int value = i % 121;
            w.add(value);
            reference[i % 5] = value;
            int sum = 0;
            for (int x : reference) sum += x;
            check(w.size() == Math.min(i + 1, 5));
            check(w.average() == (double) sum / w.size());
        }
        w.clear();
        check(w.size() == 0 && w.average() == 0);
        w.add(60); w.add(0);
        check(w.size() == 2 && w.average() == 30);
        w.clear();
        w.add(Integer.MAX_VALUE); w.add(Integer.MAX_VALUE);
        check(w.average() == Integer.MAX_VALUE);
        System.out.println("PASS: 100000 samples, rolling average, reset, zero, large sum");
    }
}

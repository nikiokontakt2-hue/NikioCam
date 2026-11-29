package com.wificamobs.app;

/** Main-thread rolling average, with fixed storage and no boxing. */
final class FpsWindow {
    private final int[] values = new int[5];
    private int next, size;
    private long sum;

    void add(int fps) {
        if (size == values.length) sum -= values[next];
        else size++;
        values[next] = fps;
        sum += fps;
        next = (next + 1) % values.length;
    }

    int size() { return size; }
    double average() { return size == 0 ? 0.0 : (double) sum / size; }
    void clear() { next = size = 0; sum = 0; }
}

package com.wificamobs.app;
import java.util.List;

public final class SelectionPolicyTest {
    static void check(boolean condition) { if (!condition) throw new AssertionError(); }
    public static void main(String[] args) {
        check(SelectionPolicy.resolutionKey("1920 x 1080").equals("1920×1080"));
        check(SelectionPolicy.resolutionKey("1280×720").equals("1280×720"));
        check(SelectionPolicy.resolutionKey("bad").equals("1920×1080"));
        check(SelectionPolicy.selectedIndex(List.of("1280×720","1920×1080"), "1920×1080") == 1);
        check(SelectionPolicy.selectedIndex(List.of("1280×720"), "1920×1080") == -1);
        check(SelectionPolicy.fps(60) == 60 && SelectionPolicy.fps(30) == 30);
        check(SelectionPolicy.currentEvent(1,1,2));
        check(!SelectionPolicy.currentEvent(0,1,2));
        check(!SelectionPolicy.currentEvent(2,2,2));
        System.out.println("PASS: 9 selection policy assertions");
    }
}

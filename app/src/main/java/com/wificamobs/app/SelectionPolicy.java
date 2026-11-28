package com.wificamobs.app;

import java.util.List;

/** Stable preference keys, independent of adapter positions and runtime fallback. */
final class SelectionPolicy {
    static String resolutionKey(String value) {
        if (value == null) return "1920×1080";
        String normalized = value.replace(" ", "").replace('x', '×').replace('X', '×');
        if (!normalized.matches("[1-9][0-9]{0,4}×[1-9][0-9]{0,4}")) return "1920×1080";
        return normalized;
    }

    static int selectedIndex(List<String> keys, String desired) {
        return keys.indexOf(desired);
    }

    static int fps(int value) { return value == 30 ? 30 : 60; }

    static boolean currentEvent(int callbackPosition, int currentPosition, int count) {
        return callbackPosition >= 0 && callbackPosition < count && callbackPosition == currentPosition;
    }
}

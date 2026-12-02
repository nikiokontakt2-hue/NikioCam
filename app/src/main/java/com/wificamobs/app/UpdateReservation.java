package com.wificamobs.app;

/** A version-bound reservation never expires while the old APK is installed. */
final class UpdateReservation {
    static boolean validToken(String token) {
        return token != null && token.matches("[0-9a-f]{32}");
    }

    static String value(int version, String token) {
        if (!validToken(token)) throw new IllegalArgumentException("Invalid token");
        return version + ":" + token;
    }

    static boolean active(int version, String stored) {
        return stored != null && stored.startsWith(version + ":");
    }

    static boolean canReserve(int version, String stored, String token, boolean busy) {
        return !busy && validToken(token) && (!active(version, stored) || value(version, token).equals(stored));
    }

    static boolean canRelease(int version, String stored, String token) {
        return validToken(token) && value(version, token).equals(stored);
    }
}

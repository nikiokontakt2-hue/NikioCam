package com.wificamobs.app;

public final class UpdateReservationTest {
    private static void check(boolean value) {
        if (!value) throw new AssertionError();
    }

    public static void main(String[] args) {
        String a = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
        String b = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
        String stored = UpdateReservation.value(688, a);
        check(UpdateReservation.active(688, stored));
        check(!UpdateReservation.active(689, stored));
        check(!UpdateReservation.active(688, null));
        check(UpdateReservation.canReserve(688, null, a, false));
        check(!UpdateReservation.canReserve(688, null, a, true));
        check(UpdateReservation.canReserve(688, stored, a, false));
        check(!UpdateReservation.canReserve(688, stored, b, false));
        check(!UpdateReservation.canReserve(688, stored, a, true));
        check(UpdateReservation.canReserve(689, stored, b, false));
        check(UpdateReservation.canRelease(688, stored, a));
        check(!UpdateReservation.canRelease(688, stored, b));
        check(!UpdateReservation.canRelease(689, stored, a));
        check(!UpdateReservation.canReserve(688, null, "invalid", false));
        System.out.println("13 checks PASS");
    }
}

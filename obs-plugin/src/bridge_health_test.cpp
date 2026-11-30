#include "bridge_health.hpp"
#include "bridge_clock.hpp"
#include <cstdlib>
#include <iostream>

static void check(bool ok) { if (!ok) std::exit(1); }
int main()
{
    nikio::AudioSequence a;
    check(a.observe(0xffffffffU, 100, true));
    check(!a.observe(0, 200, false));
    check(!a.observe(4, 300, false));
    check(a.missing_estimate == 3 && a.gap_events == 1);
    check(a.observe(4, 400, false));
    check(a.observe(2, 500, false));
    check(a.observe(3, 600, true));
    check(a.observe(100, 3000000000ULL, false));
    check(a.observe(101, 1, false));
    check(a.observe(99999, 2, false));
    check(a.missing_estimate == 3 && a.epochs == 2 && a.discontinuities == 6);
    check(nikio::video_poll_ms(0) == 1);
    check(nikio::video_poll_ms(99999999) == 1);
    check(nikio::video_poll_ms(100000000) == 10);
    check(nikio::video_poll_ms(999999999) == 10);
    check(nikio::video_poll_ms(1000000000) == 50);
    nikio::VideoIdentity v;
    check(!v.seen(1, 1)); v.consume(1);
    check(v.seen(1, 1)); // same mapping reopened
    check(!v.seen(1, 2)); v.consume(2);
    check(v.seen(1, 0));
    check(!v.seen(1, 2)); v.consume(2);
    check(!v.seen(2, 2)); v.consume(2);
    check(v.seen(2, 2));
    nikio::AudioClock clock;
    check(clock.next(true, 100, 480, 48000, 10, 1000) == 100);
    clock.reset_continuity();
    check(clock.next(false, 0, 480, 48000, 11, 2000) == 2000);
    check(clock.next(false, 0, 480, 48000, 12, 3000) == 10002000);
    check(clock.fallback_anchors == 1);
    clock.reset_continuity();
    check(clock.next(true, 0, 480, 48000, 13, 4000) == 0);
    std::cout << "PASS: 28 checks (sequence, epoch, polling, stale identity, clock reset)\n";
}

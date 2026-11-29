#include "bridge_clock.hpp"
#include <cstdlib>
#include <iostream>

static void check(bool ok, const char *label)
{
    if (!ok) {
        std::cerr << "FAIL: " << label << '\n';
        std::exit(1);
    }
}

int main()
{
    using nikio::AudioClock;
    using nikio::NS_PER_SECOND;
    check(nikio::video_timestamp(0, nikio::VIDEO_TS_MEDIA, 999) == 0, "valid zero video PTS");
    check(nikio::video_timestamp(0, 0, 999) == 999, "legacy zero fallback");
    check(nikio::video_timestamp(123, 0, 999) == 123, "legacy nonzero");
    check(nikio::video_timestamp(456, nikio::VIDEO_TS_LOCAL, 999) == 456, "local video timestamp");
    AudioClock c;
    check(c.next(true, 0, 480, 48000, 0, NS_PER_SECOND) == 0, "valid zero audio PTS");
    check(c.next(false, 0, 480, 48000, 1, NS_PER_SECOND + 10000000) == 10000000, "media to fallback");
    check(c.next(false, 0, 480, 48000, 2, NS_PER_SECOND + 20000000) == 20000000, "continuous fallback");
    check(c.next(true, 30000000, 480, 48000, 3, NS_PER_SECOND + 30000000) == 30000000, "media resumes unchanged");
    check(c.fallback_packets == 2 && c.fallback_anchors == 0 && c.media_resumes == 1, "counters");
    check(c.next(false, 0, 480, 48000, 5, 2 * NS_PER_SECOND) == 2 * NS_PER_SECOND, "sequence gap reanchor");
    check(c.next(false, 0, 480, 48000, 6, 5 * NS_PER_SECOND) == 5 * NS_PER_SECOND, "arrival gap reanchor");
    check(c.next(false, 0, 480, 48000, 7, 4 * NS_PER_SECOND) == 4 * NS_PER_SECOND, "arrival rollback");
    check(c.next(true, 123, 480, 48000, 0, 6 * NS_PER_SECOND) == 123, "receiver restart valid PTS");
    AudioClock wrap;
    check(wrap.next(false, 0, 480, 48000, 0xffffffffU, 100) == 100, "initial local anchor");
    check(wrap.next(false, 0, 480, 48000, 0, 200) == 10000100, "sequence wrap");
    AudioClock exact;
    for (std::uint32_t i = 0; i < 2025000; ++i) {
        const std::uint64_t expected = static_cast<std::uint64_t>(i) * 1024 * NS_PER_SECOND / 48000;
        check(exact.next(false, 0, 1024, 48000, i, expected + 100) == expected + 100, "12h fractional cadence");
    }
    check(exact.fallback_anchors == 1, "single anchor over 12h");
    AudioClock overflow;
    check(overflow.next(true, UINT64_MAX, 480, 48000, 0, 100) == UINT64_MAX, "valid timestamp passthrough");
    check(overflow.next(false, 0, 480, 48000, 1, 200) == 200, "overflow reanchor");
    check(overflow.next(false, 0, 480, 0, 2, 300) == 10000200, "zero rate guard");
    check(overflow.next(false, 0, 480, 48000, 3, 400) == 400, "recover after invalid rate");
    std::cout << "PASS: 20 checks plus 2025000 synthetic audio blocks (12h), exact fractional cadence\n";
}

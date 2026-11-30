#pragma once

#include <cstdint>
#include <limits>

namespace nikio {
constexpr std::uint64_t NS_PER_SECOND = 1000000000ULL;
constexpr std::uint32_t VIDEO_TS_MEDIA = 1;
constexpr std::uint32_t VIDEO_TS_LOCAL = 2;

// Legacy slots have zero flags. New slots explicitly identify a valid zero PTS.
inline std::uint64_t video_timestamp(std::uint64_t stamp, std::uint32_t flags,
                                     std::uint64_t now)
{
    return flags == VIDEO_TS_MEDIA || stamp != 0 ? stamp : now;
}

// Audio-thread-only state; valid media PTS is always passed through unchanged.
// Missing PTS continues the prior packet only if sequence and arrival are continuous.
class AudioClock {
public:
    std::uint64_t fallback_packets = 0;
    std::uint64_t fallback_anchors = 0;
    std::uint64_t media_resumes = 0;

    void reset_continuity() { have_ = next_valid_ = false; remainder_ = 0; }

    std::uint64_t next(bool media, std::uint64_t stamp, std::uint32_t frames,
                       std::uint32_t rate, std::uint32_t sequence, std::uint64_t now)
    {
        const bool continuous = have_ && sequence == static_cast<std::uint32_t>(sequence_ + 1U)
            && now >= arrival_ && now - arrival_ <= 2 * NS_PER_SECOND;
        std::uint64_t out;
        if (media) {
            if (have_ && !media_) ++media_resumes;
            out = stamp;
            remainder_ = 0;
        } else {
            ++fallback_packets;
            if (continuous && next_valid_) {
                out = next_;
            } else {
                out = now;
                remainder_ = 0;
                ++fallback_anchors;
            }
        }
        if (rate != rate_) remainder_ = 0;
        // The bridge validates the sample rate; also guard standalone callers.
        next_valid_ = false;
        if (rate != 0) {
            const auto numerator = static_cast<std::uint64_t>(frames) * NS_PER_SECOND + remainder_;
            const auto duration = numerator / rate;
            remainder_ = numerator % rate;
            if (out <= (std::numeric_limits<std::uint64_t>::max)() - duration) {
                next_ = out + duration;
                next_valid_ = true;
            }
        }
        have_ = true;
        media_ = media;
        sequence_ = sequence;
        rate_ = rate;
        arrival_ = now;
        return out;
    }

private:
    bool have_ = false, media_ = false, next_valid_ = false;
    std::uint32_t sequence_ = 0, rate_ = 0;
    std::uint64_t arrival_ = 0, next_ = 0, remainder_ = 0;
};
} // namespace nikio

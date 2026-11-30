#pragma once
#include <cstdint>

namespace nikio {
// UDP gaps are estimates within a continuous epoch, never across restarts.
class AudioSequence {
public:
    std::uint64_t gap_events = 0, missing_estimate = 0, discontinuities = 0;
    std::uint64_t epochs = 0;

    bool observe(std::uint32_t seq, std::uint64_t now, bool epoch)
    {
        const bool restart = !have_ || epoch || now < last_at_ || now - last_at_ > 2000000000ULL;
        bool reset = restart;
        if (epoch) ++epochs;
        if (have_) {
            if (restart) {
                ++discontinuities;
            } else {
                const auto delta = static_cast<std::uint32_t>(seq - last_);
                if (delta != 1U) {
                    ++gap_events;
                    if (delta > 1U && delta <= 4096U) missing_estimate += delta - 1U;
                    else { ++discontinuities; reset = true; }
                }
            }
        }
        have_ = true;
        last_ = seq;
        last_at_ = now;
        return reset;
    }
private:
    bool have_ = false;
    std::uint32_t last_ = 0;
    std::uint64_t last_at_ = 0;
};

// Keep active capture polling unchanged; back off only after no fresh frame.
inline unsigned video_poll_ms(std::uint64_t idle_ns)
{
    if (idle_ns < 100000000ULL) return 1;
    if (idle_ns < 1000000000ULL) return 10;
    return 50;
}

// Retain identity across mapping reopen so a stalled frame is not replayed.
class VideoIdentity {
public:
    bool seen(std::uint32_t pid, std::uint64_t sequence)
    {
        if (pid != pid_ || sequence == 0) { pid_ = pid; last_ = 0; }
        return sequence == 0 || sequence == last_;
    }
    void consume(std::uint64_t sequence) { last_ = sequence; }
private:
    std::uint32_t pid_ = 0;
    std::uint64_t last_ = 0;
};
} // namespace nikio

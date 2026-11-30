#include <obs-module.h>
#include <media-io/video-io.h>
#include <util/platform.h>

#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <thread>
#include <vector>
#include "bridge_clock.hpp"
#include "bridge_health.hpp"

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
using socket_handle_t = SOCKET;
static constexpr socket_handle_t INVALID_SOCK = INVALID_SOCKET;
static int socket_last_error() { return WSAGetLastError(); }
static void socket_close(socket_handle_t s) { closesocket(s); }
#else
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>
using socket_handle_t = int;
static constexpr socket_handle_t INVALID_SOCK = -1;
static int socket_last_error() { return errno; }
static void socket_close(socket_handle_t s) { close(s); }
#endif

OBS_DECLARE_MODULE()
OBS_MODULE_AUTHOR("CamDroid contributors")

MODULE_EXPORT const char *obs_module_name(void)
{
    return "NikioCam";
}

MODULE_EXPORT const char *obs_module_description(void)
{
    return "Odbiera obraz i dzwiek PCM z lokalnego odbiornika NikioCam. nikio.pl";
}

namespace {
/* Keep the old source id so scenes created with CamDroid Audio keep working. */
constexpr const char *SOURCE_ID = "wifi_cam_obs_audio";
constexpr const char *SOURCE_NAME = "NikioCam";

constexpr uint16_t AUDIO_BRIDGE_PORT = 44560;
constexpr uint8_t AUDIO_BRIDGE_VERSION = 1;
constexpr uint8_t FLAG_MEDIA_TIMESTAMP = 0x01;
constexpr uint8_t FLAG_AUDIO_EPOCH = 0x02;
constexpr size_t AUDIO_HEADER_SIZE = 32;
constexpr size_t MAX_DATAGRAM = 65535;
constexpr uint64_t NSEC_PER_SEC = 1000000000ULL;

constexpr const char *VIDEO_SHM_NAME_WIN = "CamDroidVideoV1";
constexpr const char *VIDEO_SHM_NAME_POSIX = "/CamDroidVideoV1";
constexpr uint32_t VIDEO_BRIDGE_VERSION = 1;
constexpr uint32_t VIDEO_PIXEL_I420 = 1;
constexpr uint32_t VIDEO_SLOT_COUNT = 3;
constexpr size_t VIDEO_GLOBAL_HEADER_SIZE = 128;
constexpr size_t VIDEO_SLOT_HEADER_SIZE = 64;
constexpr size_t VIDEO_MAX_PAYLOAD = 3840ULL * 2160ULL * 3ULL / 2ULL;
constexpr size_t VIDEO_TOTAL_SIZE =
    VIDEO_GLOBAL_HEADER_SIZE + VIDEO_SLOT_COUNT * (VIDEO_SLOT_HEADER_SIZE + VIDEO_MAX_PAYLOAD);

#pragma pack(push, 1)
struct AudioBridgeHeader {
    char magic[4];
    uint8_t version;
    uint8_t flags;
    uint16_t channels;
    uint32_t sample_rate;
    uint32_t frame_count;
    uint32_t sequence;
    uint64_t timestamp_ns;
    uint32_t payload_bytes;
};

struct VideoGlobalHeader {
    char magic[4];
    uint32_t version;
    uint32_t header_size;
    uint32_t slot_count;
    uint32_t slot_header_size;
    uint32_t max_payload;
    uint32_t latest_slot;
    uint32_t reserved0;
    uint64_t latest_sequence;
    uint64_t frames_published;
    uint64_t frames_dropped;
    uint32_t writer_pid;
    uint32_t reserved1;
};

struct VideoSlotHeader {
    uint64_t token_begin;
    uint64_t sequence;
    uint64_t timestamp_ns;
    uint32_t width;
    uint32_t height;
    uint32_t pixel_format;
    uint32_t payload_bytes;
    uint32_t stride_y;
    uint32_t stride_u;
    uint32_t stride_v;
    uint32_t reserved;
    uint64_t token_end;
};
#pragma pack(pop)

static_assert(sizeof(AudioBridgeHeader) == AUDIO_HEADER_SIZE, "NikioCam audio header must be 32 bytes");
static_assert(sizeof(VideoSlotHeader) == VIDEO_SLOT_HEADER_SIZE, "NikioCam video slot header must be 64 bytes");
static_assert(sizeof(VideoGlobalHeader) <= VIDEO_GLOBAL_HEADER_SIZE, "NikioCam video global header overflow");

struct VideoMapping {
#ifdef _WIN32
    HANDLE handle = nullptr;
#else
    int fd = -1;
#endif
    const uint8_t *base = nullptr;
    size_t size = 0;
};

struct CamDroidSource {
    obs_source_t *source = nullptr;
    std::atomic<bool> running{false};
    std::thread audio_worker;
    std::thread video_worker;

    nikio::AudioSequence audio_sequence;
    uint64_t audio_packets = 0;
    uint64_t audio_frames = 0;
    uint64_t audio_invalid = 0;
    uint64_t last_audio_log_ns = 0;
    nikio::AudioClock audio_clock;

    nikio::VideoIdentity video_identity;
    uint64_t video_frames = 0;
    uint64_t video_torn = 0;
    uint64_t video_invalid = 0;
    uint64_t last_video_log_ns = 0;
};

bool valid_audio_header(const AudioBridgeHeader &h, size_t datagram_size)
{
    if (std::memcmp(h.magic, "WCA1", 4) != 0 || h.version != AUDIO_BRIDGE_VERSION)
        return false;
    if (h.channels != 1 && h.channels != 2)
        return false;
    if (h.sample_rate < 8000 || h.sample_rate > 192000 || h.frame_count == 0)
        return false;

    const uint64_t expected = static_cast<uint64_t>(h.frame_count) * h.channels * 2ULL;
    if (expected != h.payload_bytes)
        return false;
    return AUDIO_HEADER_SIZE + static_cast<size_t>(h.payload_bytes) == datagram_size;
}

socket_handle_t create_bound_audio_socket()
{
    socket_handle_t sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock == INVALID_SOCK)
        return INVALID_SOCK;

#ifdef _WIN32
    DWORD timeout_ms = 200;
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char *>(&timeout_ms), sizeof(timeout_ms));
#else
    timeval timeout{};
    timeout.tv_usec = 200000;
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
#endif

    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(AUDIO_BRIDGE_PORT);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);

    if (bind(sock, reinterpret_cast<const sockaddr *>(&addr), sizeof(addr)) != 0) {
        blog(LOG_ERROR,
             "[NikioCam] bind 127.0.0.1:%u failed (error=%d). Close audio_probe before using the OBS source.",
             AUDIO_BRIDGE_PORT, socket_last_error());
        socket_close(sock);
        return INVALID_SOCK;
    }
    return sock;
}

void audio_receiver_loop(CamDroidSource *ctx)
{
    socket_handle_t sock = create_bound_audio_socket();
    if (sock == INVALID_SOCK)
        return;

    blog(LOG_INFO, "[NikioCam] audio listening on UDP 127.0.0.1:%u", AUDIO_BRIDGE_PORT);
    std::vector<uint8_t> buffer(MAX_DATAGRAM);
    ctx->last_audio_log_ns = os_gettime_ns();

    while (ctx->running.load(std::memory_order_relaxed)) {
#ifdef _WIN32
        int received = recvfrom(sock, reinterpret_cast<char *>(buffer.data()), static_cast<int>(buffer.size()), 0,
                                nullptr, nullptr);
#else
        ssize_t received = recvfrom(sock, buffer.data(), buffer.size(), 0, nullptr, nullptr);
#endif
        if (received <= 0)
            continue;

        const size_t size = static_cast<size_t>(received);
        if (size < AUDIO_HEADER_SIZE) {
            ++ctx->audio_invalid;
            continue;
        }

        AudioBridgeHeader h{};
        std::memcpy(&h, buffer.data(), sizeof(h));
        if (!valid_audio_header(h, size)) {
            ++ctx->audio_invalid;
            continue;
        }

        const uint64_t now = os_gettime_ns();
        if (ctx->audio_sequence.observe(h.sequence, now, (h.flags & FLAG_AUDIO_EPOCH) != 0))
            ctx->audio_clock.reset_continuity();

        obs_source_audio audio{};
        audio.data[0] = buffer.data() + AUDIO_HEADER_SIZE;
        audio.frames = h.frame_count;
        audio.speakers = h.channels == 1 ? SPEAKERS_MONO : SPEAKERS_STEREO;
        audio.format = AUDIO_FORMAT_16BIT;
        audio.samples_per_sec = h.sample_rate;
        audio.timestamp = ctx->audio_clock.next((h.flags & FLAG_MEDIA_TIMESTAMP) != 0,
                                                h.timestamp_ns, h.frame_count, h.sample_rate, h.sequence, now);
        obs_source_output_audio(ctx->source, &audio);

        ++ctx->audio_packets;
        ctx->audio_frames += h.frame_count;

        if (now - ctx->last_audio_log_ns >= 5ULL * NSEC_PER_SEC) {
            blog(LOG_INFO,
                 "[NikioCam] audio OK: packets=%llu frames=%llu gaps=%llu missing_estimate=%llu discontinuities=%llu epochs=%llu invalid=%llu fallback=%llu anchors=%llu media_resumes=%llu format=%uHz/%uch/s16le",
                 static_cast<unsigned long long>(ctx->audio_packets),
                 static_cast<unsigned long long>(ctx->audio_frames),
                 static_cast<unsigned long long>(ctx->audio_sequence.gap_events),
                 static_cast<unsigned long long>(ctx->audio_sequence.missing_estimate),
                 static_cast<unsigned long long>(ctx->audio_sequence.discontinuities),
                 static_cast<unsigned long long>(ctx->audio_sequence.epochs),
                 static_cast<unsigned long long>(ctx->audio_invalid),
                 static_cast<unsigned long long>(ctx->audio_clock.fallback_packets),
                 static_cast<unsigned long long>(ctx->audio_clock.fallback_anchors),
                 static_cast<unsigned long long>(ctx->audio_clock.media_resumes), h.sample_rate, h.channels);
            ctx->last_audio_log_ns = now;
        }
    }

    socket_close(sock);
    blog(LOG_INFO, "[NikioCam] audio listener stopped");
}

void close_video_mapping(VideoMapping &m)
{
#ifdef _WIN32
    if (m.base)
        UnmapViewOfFile(m.base);
    if (m.handle)
        CloseHandle(m.handle);
    m.handle = nullptr;
#else
    if (m.base && m.size)
        munmap(const_cast<uint8_t *>(m.base), m.size);
    if (m.fd >= 0)
        close(m.fd);
    m.fd = -1;
#endif
    m.base = nullptr;
    m.size = 0;
}

bool open_video_mapping(VideoMapping &m)
{
    close_video_mapping(m);
#ifdef _WIN32
    m.handle = OpenFileMappingA(FILE_MAP_READ, FALSE, VIDEO_SHM_NAME_WIN);
    if (!m.handle)
        return false;
    m.base = static_cast<const uint8_t *>(MapViewOfFile(m.handle, FILE_MAP_READ, 0, 0, 0));
    if (!m.base) {
        close_video_mapping(m);
        return false;
    }
    m.size = VIDEO_TOTAL_SIZE;
#else
    m.fd = shm_open(VIDEO_SHM_NAME_POSIX, O_RDONLY, 0);
    if (m.fd < 0)
        return false;
    struct stat st {};
    if (fstat(m.fd, &st) != 0 || st.st_size < static_cast<off_t>(VIDEO_GLOBAL_HEADER_SIZE)) {
        close_video_mapping(m);
        return false;
    }
    m.size = static_cast<size_t>(st.st_size);
    m.base = static_cast<const uint8_t *>(mmap(nullptr, m.size, PROT_READ, MAP_SHARED, m.fd, 0));
    if (m.base == MAP_FAILED) {
        m.base = nullptr;
        close_video_mapping(m);
        return false;
    }
#endif
    return true;
}

bool valid_video_global(const VideoMapping &m, VideoGlobalHeader &g)
{
    if (!m.base || m.size < VIDEO_GLOBAL_HEADER_SIZE)
        return false;
    std::memcpy(&g, m.base, sizeof(g));
    if (std::memcmp(g.magic, "CDV1", 4) != 0 || g.version != VIDEO_BRIDGE_VERSION)
        return false;
    if (g.header_size != VIDEO_GLOBAL_HEADER_SIZE || g.slot_count != VIDEO_SLOT_COUNT ||
        g.slot_header_size != VIDEO_SLOT_HEADER_SIZE || g.max_payload != VIDEO_MAX_PAYLOAD)
        return false;
    return true;
}

size_t video_slot_offset(uint32_t slot)
{
    return VIDEO_GLOBAL_HEADER_SIZE + static_cast<size_t>(slot) * (VIDEO_SLOT_HEADER_SIZE + VIDEO_MAX_PAYLOAD);
}

bool copy_latest_video(CamDroidSource *ctx, const VideoMapping &m, std::vector<uint8_t> &copy,
                       VideoSlotHeader &out)
{
    VideoGlobalHeader g{};
    if (!valid_video_global(m, g) || g.latest_slot >= VIDEO_SLOT_COUNT)
        return false;
    if (ctx->video_identity.seen(g.writer_pid, g.latest_sequence))
        return false;

    const size_t off = video_slot_offset(g.latest_slot);
    if (off + VIDEO_SLOT_HEADER_SIZE > m.size) {
        ++ctx->video_invalid;
        return false;
    }

    uint64_t token_before = 0;
    std::memcpy(&token_before, m.base + off, sizeof(token_before));
    if (token_before == 0 || (token_before & 1ULL) != 0)
        return false;

    VideoSlotHeader h{};
    std::memcpy(&h, m.base + off, sizeof(h));
    if (h.sequence != g.latest_sequence) {
        ++ctx->video_torn;
        return false;
    }
    if (h.pixel_format != VIDEO_PIXEL_I420 || h.width == 0 || h.height == 0 ||
        h.width > 3840U || h.height > 2160U ||
        h.payload_bytes == 0 || h.payload_bytes > VIDEO_MAX_PAYLOAD) {
        ++ctx->video_invalid;
        ctx->video_identity.consume(g.latest_sequence);
        return false;
    }

    const uint64_t chroma_w = (static_cast<uint64_t>(h.width) + 1ULL) / 2ULL;
    const uint64_t chroma_h = (static_cast<uint64_t>(h.height) + 1ULL) / 2ULL;
    const uint64_t expected = static_cast<uint64_t>(h.width) * h.height + 2ULL * chroma_w * chroma_h;
    if (expected != h.payload_bytes || h.stride_y != h.width || h.stride_u != chroma_w || h.stride_v != chroma_w) {
        ++ctx->video_invalid;
        ctx->video_identity.consume(g.latest_sequence);
        return false;
    }

    const size_t payload_off = off + VIDEO_SLOT_HEADER_SIZE;
    if (payload_off + h.payload_bytes > m.size) {
        ++ctx->video_invalid;
        return false;
    }

    copy.resize(h.payload_bytes);
    std::memcpy(copy.data(), m.base + payload_off, h.payload_bytes);

    uint64_t token_after = 0;
    uint64_t token_begin_after = 0;
    std::memcpy(&token_after, m.base + off + 56, sizeof(token_after));
    std::memcpy(&token_begin_after, m.base + off, sizeof(token_begin_after));
    if (token_before != token_after || token_before != token_begin_after || h.token_begin != token_before ||
        h.token_end != token_after) {
        ++ctx->video_torn;
        return false;
    }

    out = h;
    ctx->video_identity.consume(h.sequence);
    return true;
}

void output_i420(CamDroidSource *ctx, const VideoSlotHeader &h, std::vector<uint8_t> &data)
{
    const size_t y_size = static_cast<size_t>(h.width) * h.height;
    const size_t cw = (static_cast<size_t>(h.width) + 1U) / 2U;
    const size_t ch = (static_cast<size_t>(h.height) + 1U) / 2U;
    const size_t u_size = cw * ch;

    obs_source_frame frame{};
    frame.data[0] = data.data();
    frame.data[1] = data.data() + y_size;
    frame.data[2] = data.data() + y_size + u_size;
    frame.linesize[0] = h.width;
    frame.linesize[1] = static_cast<uint32_t>(cw);
    frame.linesize[2] = static_cast<uint32_t>(cw);
    frame.width = h.width;
    frame.height = h.height;
    frame.timestamp = nikio::video_timestamp(h.timestamp_ns, h.reserved, os_gettime_ns());
    frame.format = VIDEO_FORMAT_I420;
    frame.full_range = false;
    frame.flip = false;
    video_format_get_parameters_for_format(h.width >= 1280 ? VIDEO_CS_709 : VIDEO_CS_601, VIDEO_RANGE_PARTIAL,
                                           frame.format, frame.color_matrix, frame.color_range_min,
                                           frame.color_range_max);
    obs_source_output_video(ctx->source, &frame);
}

void video_receiver_loop(CamDroidSource *ctx)
{
    VideoMapping mapping{};
    std::vector<uint8_t> frame_copy;
    uint64_t last_seen_ns = os_gettime_ns();
    uint64_t last_open_log_ns = 0;
    ctx->last_video_log_ns = os_gettime_ns();

    while (ctx->running.load(std::memory_order_relaxed)) {
        if (!mapping.base) {
            if (!open_video_mapping(mapping)) {
                const uint64_t now = os_gettime_ns();
                if (now - last_open_log_ns >= 5ULL * NSEC_PER_SEC) {
                    blog(LOG_INFO, "[NikioCam] waiting for video shared memory %s", VIDEO_SHM_NAME_WIN);
                    last_open_log_ns = now;
                }
                std::this_thread::sleep_for(std::chrono::milliseconds(200));
                continue;
            }
            last_seen_ns = os_gettime_ns();
            blog(LOG_INFO, "[NikioCam] video shared memory connected");
        }

        VideoSlotHeader h{};
        if (copy_latest_video(ctx, mapping, frame_copy, h)) {
            output_i420(ctx, h, frame_copy);
            ++ctx->video_frames;
            last_seen_ns = os_gettime_ns();

            const uint64_t now = last_seen_ns;
            if (now - ctx->last_video_log_ns >= 5ULL * NSEC_PER_SEC) {
                blog(LOG_INFO, "[NikioCam] video OK: frames=%llu torn=%llu invalid=%llu %ux%u I420",
                     static_cast<unsigned long long>(ctx->video_frames),
                     static_cast<unsigned long long>(ctx->video_torn),
                     static_cast<unsigned long long>(ctx->video_invalid), h.width, h.height);
                ctx->last_video_log_ns = now;
            }
        } else {
            const uint64_t now = os_gettime_ns();
            const uint64_t idle = now >= last_seen_ns ? now - last_seen_ns : 0;
            std::this_thread::sleep_for(std::chrono::milliseconds(nikio::video_poll_ms(idle)));
        }

        /* On POSIX the receiver can unlink/recreate the shm name while OBS still has
           the old mapping. Re-open after a quiet period so reconnects recover. The
           same logic is harmless on Windows. */
        const uint64_t now = os_gettime_ns();
        if (now - last_seen_ns > 3ULL * NSEC_PER_SEC) {
            close_video_mapping(mapping);
            last_seen_ns = now;
            obs_source_output_video(ctx->source, nullptr);
        }
    }

    obs_source_output_video(ctx->source, nullptr);
    close_video_mapping(mapping);
    blog(LOG_INFO, "[NikioCam] video listener stopped");
}

const char *source_get_name(void *)
{
    return SOURCE_NAME;
}

void source_destroy(void *data)
{
    auto *ctx = static_cast<CamDroidSource *>(data);
    if (!ctx)
        return;

    ctx->running.store(false, std::memory_order_relaxed);
    if (ctx->audio_worker.joinable())
        ctx->audio_worker.join();
    if (ctx->video_worker.joinable())
        ctx->video_worker.join();

    blog(LOG_INFO,
         "[NikioCam] source destroyed: audio packets=%llu frames=%llu gaps=%llu invalid=%llu; "
         "video frames=%llu torn=%llu invalid=%llu",
         static_cast<unsigned long long>(ctx->audio_packets),
         static_cast<unsigned long long>(ctx->audio_frames),
         static_cast<unsigned long long>(ctx->audio_sequence.gap_events),
         static_cast<unsigned long long>(ctx->audio_invalid),
         static_cast<unsigned long long>(ctx->video_frames),
         static_cast<unsigned long long>(ctx->video_torn),
         static_cast<unsigned long long>(ctx->video_invalid));
    delete ctx;
}

void *source_create(obs_data_t *, obs_source_t *source)
{
    auto *ctx = new CamDroidSource();
    ctx->source = source;
    ctx->running.store(true, std::memory_order_relaxed);

    try {
        ctx->audio_worker = std::thread(audio_receiver_loop, ctx);
        ctx->video_worker = std::thread(video_receiver_loop, ctx);
    } catch (...) {
        ctx->running.store(false, std::memory_order_relaxed);
        if (ctx->audio_worker.joinable())
            ctx->audio_worker.join();
        if (ctx->video_worker.joinable())
            ctx->video_worker.join();
        delete ctx;
        blog(LOG_ERROR, "[NikioCam] failed to create bridge receiver threads");
        return nullptr;
    }

    blog(LOG_INFO, "[NikioCam] source created (audio + async video)");
    return ctx;
}

obs_source_info source_info{};
} // namespace

bool obs_module_load(void)
{
#ifdef _WIN32
    WSADATA wsa{};
    const int rc = WSAStartup(MAKEWORD(2, 2), &wsa);
    if (rc != 0) {
        blog(LOG_ERROR, "[NikioCam] WSAStartup failed: %d", rc);
        return false;
    }
#endif

    source_info.id = SOURCE_ID;
    source_info.type = OBS_SOURCE_TYPE_INPUT;
    source_info.output_flags = OBS_SOURCE_AUDIO | OBS_SOURCE_ASYNC_VIDEO;
    source_info.get_name = source_get_name;
    source_info.create = source_create;
    source_info.destroy = source_destroy;
    obs_register_source(&source_info);

    blog(LOG_INFO, "[NikioCam] plugin loaded (audio + video)");
    return true;
}

void obs_module_unload(void)
{
#ifdef _WIN32
    WSACleanup();
#endif
    blog(LOG_INFO, "[NikioCam] plugin unloaded");
}

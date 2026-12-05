#pragma once
#include <cstdint>
#include <cstring>
#include <vector>
#include <atomic>
#include <algorithm>

namespace nikio {
constexpr size_t header_size = 128, slot_header = 64;
constexpr size_t max_payload = 3840u * 2160u * 3u / 2u;
constexpr size_t mapping_size = header_size + 3u * (slot_header + max_payload);
inline uint32_t u32(const volatile uint8_t* p) {
    return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24;
}
inline uint64_t u64(const volatile uint8_t* p) {
    return uint64_t(u32(p)) | uint64_t(u32(p + 4)) << 32;
}
inline void barrier() { std::atomic_thread_fence(std::memory_order_seq_cst); }
struct Frame {
    uint32_t w = 0, h = 0, pid = 0;
    uint64_t seq = 0;
    std::vector<uint8_t> pixels;
};
enum class Read { absent, retry, same, fresh };
inline Read snapshot(const uint8_t* p, size_t n, Frame& frame, std::vector<uint8_t>& scratch) {
    if (!p || n < mapping_size || u32(p) != 0x31564443 || u32(p+4) != 1 ||
        u32(p+8) != header_size || u32(p+12) != 3 || u32(p+16) != slot_header ||
        u32(p+20) != max_payload) return Read::absent;
    const uint64_t seq = u64(p+32);
    const uint32_t pid = u32(p+56), slot = u32(p+24);
    if (!seq || !pid) return Read::absent;
    if (slot >= 3 || seq > UINT64_MAX/2 || slot != seq % 3) return Read::retry;
    const uint8_t* s = p + header_size + slot * (slot_header + max_payload);
    const uint64_t token = seq * 2;
    if (u64(s) != token || u64(s+8) != seq || u64(s+56) != token) return Read::retry;
    barrier();
    const uint32_t w = u32(s+24), h = u32(s+28), count = u32(s+36);
    if (!w || !h || w > 3840 || h > 3840 || u32(s+32) != 1) return Read::retry;
    const uint32_t cw = (w+1)/2, ch = (h+1)/2;
    const size_t expected = size_t(w)*h + 2u*size_t(cw)*ch;
    if (expected > max_payload || count != expected || u32(s+40) != w ||
        u32(s+44) != cw || u32(s+48) != cw) return Read::retry;
    if (frame.seq == seq && frame.pid == pid) return Read::same;
    scratch.resize(expected);
    std::memcpy(scratch.data(), s+slot_header, expected);
    barrier();
    if (u64(s) != token || u64(s+56) != token || u64(s+8) != seq ||
        u64(p+32) != seq || u32(p+24) != slot || u32(p+56) != pid) return Read::retry;
    frame.pixels.swap(scratch);
    frame.w=w; frame.h=h; frame.seq=seq; frame.pid=pid;
    return Read::fresh;
}
inline uint8_t clip(int value) { return uint8_t(value < 0 ? 0 : value > 255 ? 255 : value); }
inline bool render(const Frame* f, uint8_t* dest, size_t size, unsigned w, unsigned h, unsigned bpp) {
    if (!dest || !w || !h || w>1920 || h>1920 || (bpp!=3 && bpp!=4)) return false;
    const size_t stride = (size_t(w)*bpp+3u)&~size_t(3);
    if (stride*h>size) return false;
    std::memset(dest,0,stride*h);
    if (bpp==4) for (unsigned y=0;y<h;++y) for (unsigned x=0;x<w;++x) dest[y*stride+x*4+3]=255;
    if (!f || !f->w || !f->h || f->w>3840 || f->h>3840) return true;
    const unsigned cw=(f->w+1)/2, ch=(f->h+1)/2;
    const size_t ysize=size_t(f->w)*f->h, csize=size_t(cw)*ch;
    if (ysize+2*csize!=f->pixels.size() || f->pixels.size()>max_payload) return false;
    unsigned dw=w, dh=h;
    if (uint64_t(w)*f->h > uint64_t(h)*f->w) dw=std::max(1u,unsigned(uint64_t(h)*f->w/f->h));
    else dh=std::max(1u,unsigned(uint64_t(w)*f->h/f->w));
    const unsigned dx=(w-dw)/2, dy=(h-dh)/2;
    const uint8_t* yp=f->pixels.data(), *up=yp+ysize, *vp=up+csize;
    for (unsigned y=0;y<dh;++y) {
        const unsigned sy=unsigned(uint64_t(y)*f->h/dh);
        uint8_t* row=dest+(h-1-dy-y)*stride+dx*bpp;
        for (unsigned x=0;x<dw;++x) {
            const unsigned sx=unsigned(uint64_t(x)*f->w/dw);
            const size_t ci=size_t(sy/2)*cw+sx/2;
            const int c=std::max(0,int(yp[size_t(sy)*f->w+sx])-16), d=int(up[ci])-128, e=int(vp[ci])-128;
            row[0]=clip((298*c+516*d+128)>>8);
            row[1]=clip((298*c-100*d-208*e+128)>>8);
            row[2]=clip((298*c+409*e+128)>>8);
            row+=bpp;
        }
    }
    return true;
}
}

#pragma once
#include "frame_protocol.h"
#include <array>

namespace nikio {
// The first snapshot of a mapping is only a baseline, not evidence of live video.
class FreshGate {
    uint32_t pid_=0;
    uint64_t seq_=0, last_=0;
    bool live_=false;
public:
    void reset() { pid_=0; seq_=last_=0; live_=false; }
    bool observe(Read state, const Frame& frame, uint64_t now) {
        if(state==Read::absent) { reset(); return false; }
        if(state==Read::fresh) {
            if(!pid_ || pid_!=frame.pid || frame.seq<seq_) {
                pid_=frame.pid; seq_=frame.seq; live_=false;
            } else if(frame.seq!=seq_) {
                seq_=frame.seq; last_=now; live_=true;
            }
        }
        return live_ && now>=last_ && now-last_<=1000;
    }
};

template<unsigned Bpp>
inline void convert_row(const uint8_t* y, const uint8_t* u, const uint8_t* v,
                        uint8_t* dst, unsigned width, const unsigned* map) {
    for(unsigned x=0;x<width;++x) {
        const unsigned sx=map[x];
        const int c=std::max(0,int(y[sx])-16), d=int(u[sx/2])-128, e=int(v[sx/2])-128;
        dst[0]=clip((298*c+516*d+128)>>8);
        dst[1]=clip((298*c-100*d-208*e+128)>>8);
        dst[2]=clip((298*c+409*e+128)>>8);
        if constexpr(Bpp==4) dst[3]=255;
        dst+=Bpp;
    }
}
inline bool render_fast(const Frame* f, uint8_t* dest, size_t size, unsigned w, unsigned h, unsigned bpp) {
    if(!dest || !w || !h || w>1920 || h>1920 || (bpp!=3 && bpp!=4)) return false;
    const size_t stride=(size_t(w)*bpp+3u)&~size_t(3);
    if(stride*h>size) return false;
    auto blank=[&] {
        std::memset(dest,0,stride*h);
        if(bpp==4) for(size_t i=3;i<stride*h;i+=4) dest[i]=255;
    };
    if(!f) { blank(); return true; }
    if(!f->w || !f->h || f->w>3840 || f->h>3840) return false;
    const unsigned cw=(f->w+1)/2, ch=(f->h+1)/2;
    const size_t ys=size_t(f->w)*f->h, cs=size_t(cw)*ch;
    if(ys+2*cs!=f->pixels.size() || f->pixels.size()>max_payload) return false;
    unsigned dw=w, dh=h;
    if(uint64_t(w)*f->h>uint64_t(h)*f->w) dw=std::max(1u,unsigned(uint64_t(h)*f->w/f->h));
    else dh=std::max(1u,unsigned(uint64_t(w)*f->h/f->w));
    if(dw!=w || dh!=h || stride!=size_t(w)*bpp) blank();
    const unsigned dx=(w-dw)/2, dy=(h-dh)/2;
    std::array<unsigned,1920> xmap;
    for(unsigned x=0;x<dw;++x) xmap[x]=unsigned(uint64_t(x)*f->w/dw);
    const uint8_t* yp=f->pixels.data(), *up=yp+ys, *vp=up+cs;
    for(unsigned y=0;y<dh;++y) {
        const unsigned sy=unsigned(uint64_t(y)*f->h/dh);
        const auto* yr=yp+size_t(sy)*f->w;
        const auto* ur=up+size_t(sy/2)*cw;
        const auto* vr=vp+size_t(sy/2)*cw;
        auto* dst=dest+(h-1-dy-y)*stride+dx*bpp;
        if(bpp==4) convert_row<4>(yr,ur,vr,dst,dw,xmap.data());
        else convert_row<3>(yr,ur,vr,dst,dw,xmap.data());
    }
    return true;
}
class CaptureOutput {
    uint32_t pid_=0;
    uint64_t seq_=0;
    unsigned w_=0,h_=0,bpp_=0;
    bool valid_=false, black_=true;
    std::vector<uint8_t> rgb_;
    size_t conversions_=0;
public:
    void reset() { valid_=false; }
    size_t conversions() const { return conversions_; }
    bool write(const Frame* frame,uint8_t* dest,size_t size,unsigned w,unsigned h,unsigned bpp) {
        if(!dest || !w || !h || w>1920 || h>1920 || (bpp!=3 && bpp!=4)) return false;
        const size_t bytes=((size_t(w)*bpp+3u)&~size_t(3))*h;
        if(bytes>size) return false;
        const bool same=valid_ && w_==w && h_==h && bpp_==bpp && black_==(!frame) &&
            (!frame || (frame->pid==pid_ && frame->seq==seq_));
        if(!same) {
            valid_=false;
            rgb_.resize(bytes);
            if(!render_fast(frame,rgb_.data(),bytes,w,h,bpp)) return false;
            ++conversions_;
            w_=w;h_=h;bpp_=bpp;black_=!frame;
            pid_=frame?frame->pid:0;seq_=frame?frame->seq:0;
            valid_=true;
        }
        std::memcpy(dest,rgb_.data(),bytes);
        return true;
    }
};
}

#include "capture_output.h"
#include <cassert>
#include <chrono>
#include <iostream>
using namespace nikio;
int main() {
    FreshGate gate;
    Frame f; f.pid=1; f.seq=9;
    assert(!gate.observe(Read::fresh,f,100));
    assert(!gate.observe(Read::same,f,110));
    ++f.seq; assert(gate.observe(Read::fresh,f,120));
    assert(gate.observe(Read::same,f,1120));
    assert(!gate.observe(Read::same,f,1121));
    ++f.seq; assert(gate.observe(Read::fresh,f,1200));
    f.pid=2; assert(!gate.observe(Read::fresh,f,1210));
    ++f.seq; assert(gate.observe(Read::fresh,f,1220));
    f.seq=1; assert(!gate.observe(Read::fresh,f,1230));
    ++f.seq; assert(gate.observe(Read::fresh,f,1240));
    assert(!gate.observe(Read::absent,f,1250));
    assert(!gate.observe(Read::fresh,f,1260));
    ++f.seq; assert(gate.observe(Read::fresh,f,1270));
    assert(!gate.observe(Read::retry,f,1269));
    for(unsigned sw:{2u,3u,9u,18u}) for(unsigned sh:{2u,5u,12u}) {
        f.w=sw; f.h=sh; f.pixels.resize(sw*sh+2*((sw+1)/2)*((sh+1)/2));
        for(size_t i=0;i<f.pixels.size();++i) f.pixels[i]=uint8_t(i*53+7);
        for(unsigned w:{3u,8u,21u}) for(unsigned h:{3u,10u,25u}) for(unsigned bpp:{3u,4u}) {
            const size_t bytes=((w*bpp+3u)&~3u)*h;
            std::vector<uint8_t> a(bytes,0xCC),b(bytes,0xDD);
            assert(render(&f,a.data(),a.size(),w,h,bpp));
            assert(render_fast(&f,b.data(),b.size(),w,h,bpp));
            assert(a==b);
        }
    }
    CaptureOutput output;
    std::vector<uint8_t> dst(8*4*4);
    f.w=2;f.h=2;f.pixels={235,235,16,16,128,128};
    assert(output.write(&f,dst.data(),dst.size(),8,4,4));
    auto first=dst;assert(output.conversions()==1);
    assert(output.write(&f,dst.data(),dst.size(),8,4,4) && first==dst && output.conversions()==1);
    assert(output.write(nullptr,dst.data(),dst.size(),8,4,4) && first!=dst && output.conversions()==2);
    assert(output.write(nullptr,dst.data(),dst.size(),8,4,4) && output.conversions()==2);
    assert(output.write(&f,dst.data(),dst.size(),8,4,4) && first==dst && output.conversions()==3);
    ++f.seq;assert(output.write(&f,dst.data(),dst.size(),8,4,4) && output.conversions()==4);
    output.reset();assert(output.write(&f,dst.data(),dst.size(),8,4,4) && output.conversions()==5);
    assert(!output.write(&f,dst.data(),1,8,4,4));
    ++f.seq;f.pixels.clear();assert(!output.write(&f,dst.data(),dst.size(),8,4,4));
    f.w=1920;f.h=1080;f.pixels.assign(1920*1080*3/2,128);dst.resize(1920*1080*3);
    using clock=std::chrono::steady_clock;
    auto bench=[&](bool fast){auto start=clock::now();for(int i=0;i<60;++i){++f.seq;assert(fast?output.write(&f,dst.data(),dst.size(),1920,1080,3):render(&f,dst.data(),dst.size(),1920,1080,3));}return std::chrono::duration<double,std::milli>(clock::now()-start).count()/60;};
    auto baseline=bench(false),fast=bench(true);
    std::cout << "PASS: freshness, 216 pixel comparisons, cache, bounds; 1080p RGB24 ms/frame baseline=" << baseline << " optimized=" << fast << '\n';
}

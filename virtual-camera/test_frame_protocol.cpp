#include "frame_protocol.h"
#include <cassert>
#include <iostream>
using namespace nikio;
void put(std::vector<uint8_t>& v,size_t at,uint64_t x,unsigned bytes=4){for(unsigned i=0;i<bytes;++i)v[at+i]=uint8_t(x>>(8*i));}
int main(){
    std::vector<uint8_t> m(mapping_size),scratch;
    Frame f;
    assert(snapshot(m.data(),m.size(),f,scratch)==Read::absent);
    put(m,0,0x31564443);put(m,4,1);put(m,8,128);put(m,12,3);put(m,16,64);put(m,20,max_payload);put(m,24,1);put(m,32,1,8);put(m,56,123);
    size_t s=128+64+max_payload;
    put(m,s,2,8);put(m,s+8,1,8);put(m,s+24,2);put(m,s+28,2);put(m,s+32,1);put(m,s+36,6);put(m,s+40,2);put(m,s+44,1);put(m,s+48,1);put(m,s+56,2,8);
    uint8_t frame[]={235,235,16,16,128,128};std::memcpy(m.data()+s+64,frame,6);
    assert(snapshot(m.data(),m.size()-1,f,scratch)==Read::absent);
    assert(snapshot(m.data(),m.size(),f,scratch)==Read::fresh);
    assert(f.pixels.size()==6 && f.pid==123 && f.seq==1);
    assert(snapshot(m.data(),m.size(),f,scratch)==Read::same);
    std::vector<uint8_t> out(32,99);
    assert(render(&f,out.data(),out.size(),4,2,4));
    assert(out[3]==255 && out[7]==255 && out[4]==0 && out[20]==255 && out[24]==255 && out[16]==0);
    assert(!render(&f,out.data(),3,4,2,4));
    assert(!render(&f,out.data(),out.size(),4000,2,4));
    assert(render(nullptr,out.data(),out.size(),4,2,4) && out[20]==0 && out[23]==255);
    put(m,s+36,999);assert(snapshot(m.data(),m.size(),f,scratch)==Read::retry);put(m,s+36,6);
    put(m,s+56,3,8);assert(snapshot(m.data(),m.size(),f,scratch)==Read::retry);put(m,s+56,2,8);
    put(m,56,124);assert(snapshot(m.data(),m.size(),f,scratch)==Read::fresh && f.pid==124);
    put(m,32,0,8);assert(snapshot(m.data(),m.size(),f,scratch)==Read::absent);
    std::cout << "PASS: native protocol, bounds, orientation, stale/empty and writer restart\n";
}

// NikioCam DirectShow capture source (MIT).
#include "streams.h"
#include <initguid.h>
#undef min
#undef max
#include "capture_output.h"
#include <chrono>
#include <new>
#include <climits>

DEFINE_GUID(CLSID_NikioCam,0x9be4e87a,0x64fc,0x4c32,0xaf,0x43,0x79,0x21,0x72,0x3d,0x8c,0x61);
static constexpr unsigned sizes[][2]={{1920,1080},{1280,720},{1080,1920},{720,1280},{640,480},{640,360}};
static constexpr int format_count=sizeof(sizes)/sizeof(sizes[0])*4;
static bool valid_type(const AM_MEDIA_TYPE* mt) {
    if(!mt || !mt->pbFormat || mt->cbFormat<sizeof(VIDEOINFOHEADER) ||
        mt->formattype!=FORMAT_VideoInfo || mt->majortype!=MEDIATYPE_Video) return false;
    auto* v=reinterpret_cast<const VIDEOINFOHEADER*>(mt->pbFormat);
    const auto& b=v->bmiHeader;
    bool supported=false;
    for(auto& s:sizes) if(b.biWidth==LONG(s[0]) && b.biHeight==LONG(s[1])) supported=true;
    if(!supported || b.biSize!=sizeof(BITMAPINFOHEADER) || b.biPlanes!=1 || b.biCompression!=BI_RGB ||
        (b.biBitCount!=24 && b.biBitCount!=32) ||
        mt->subtype!=(b.biBitCount==24?MEDIASUBTYPE_RGB24:MEDIASUBTYPE_RGB32) ||
        v->AvgTimePerFrame<10000000/60 || v->AvgTimePerFrame>10000000/15) return false;
    return b.biSizeImage==DWORD(b.biWidth*b.biHeight*b.biBitCount/8);
}
static HRESULT make_type(int index,CMediaType* mt) {
    if(!mt) return E_POINTER;
    if(index<0 || index>=format_count) return E_INVALIDARG;
    auto* v=reinterpret_cast<VIDEOINFOHEADER*>(mt->AllocFormatBuffer(sizeof(VIDEOINFOHEADER)));
    if(!v) return E_OUTOFMEMORY;
    ZeroMemory(v,sizeof(*v)); auto& b=v->bmiHeader;
    b.biSize=sizeof(b); b.biWidth=sizes[index/4][0]; b.biHeight=sizes[index/4][1];
    b.biPlanes=1; b.biBitCount=(index%4>=2?32:24); b.biCompression=BI_RGB;
    b.biSizeImage=b.biWidth*b.biHeight*b.biBitCount/8;
    v->AvgTimePerFrame=10000000/(index%2?30:60);
    mt->SetType(&MEDIATYPE_Video); mt->SetFormatType(&FORMAT_VideoInfo);
    mt->SetSubtype(b.biBitCount==24?&MEDIASUBTYPE_RGB24:&MEDIASUBTYPE_RGB32);
    mt->SetTemporalCompression(FALSE); mt->SetSampleSize(b.biSizeImage);
    return S_OK;
}
class RingReader {
    HANDLE mapping_=nullptr, writer_=nullptr;
    const uint8_t* view_=nullptr;
    nikio::Frame frame_;
    std::vector<uint8_t> scratch_;
    nikio::FreshGate freshness_;
public:
    ~RingReader(){reset();}
    void reset() {
        if(view_) UnmapViewOfFile(view_);
        if(mapping_) CloseHandle(mapping_);
        if(writer_) CloseHandle(writer_);
        view_=nullptr; mapping_=writer_=nullptr; freshness_.reset(); frame_.seq=0; frame_.pid=0;
    }
    const nikio::Frame* current() {
        if(!view_) {
            mapping_=OpenFileMappingW(FILE_MAP_READ,FALSE,L"CamDroidVideoV1");
            if(!mapping_) return nullptr;
            view_=static_cast<const uint8_t*>(MapViewOfFile(mapping_,FILE_MAP_READ,0,0,nikio::mapping_size));
            if(!view_) {reset();return nullptr;}
        }
        auto old_pid=frame_.pid;
        auto state=nikio::snapshot(view_,nikio::mapping_size,frame_,scratch_);
        auto now=GetTickCount64();
        if(state==nikio::Read::absent) {reset();return nullptr;}
        if(state==nikio::Read::fresh) {
            if(!writer_ || old_pid!=frame_.pid) {
                if(writer_) CloseHandle(writer_);
                writer_=OpenProcess(SYNCHRONIZE,FALSE,frame_.pid);
            }
        }
        if(!writer_ || WaitForSingleObject(writer_,0)!=WAIT_TIMEOUT) {reset();return nullptr;}
        return freshness_.observe(state,frame_,now)?&frame_:nullptr;
    }
};
class NikioStream final:public CSourceStream,public IAMStreamConfig,public IKsPropertySet {
    CMediaType selected_;
    RingReader reader_;
    nikio::CaptureOutput output_;
    HANDLE timer_=nullptr;
    std::chrono::steady_clock::time_point next_{};
    REFERENCE_TIME timestamp_=0;
    bool first_=true;
    void pace(REFERENCE_TIME interval) {
        using namespace std::chrono;
        const auto period=nanoseconds(interval*100);
        auto now=steady_clock::now();
        if(next_.time_since_epoch().count()==0 || now>next_+period) next_=now;
        if(next_>now) {
            auto delay=duration_cast<nanoseconds>(next_-now).count();
            LARGE_INTEGER due; due.QuadPart=-std::max<LONGLONG>(1,delay/100);
            if(timer_ && SetWaitableTimer(timer_,&due,0,nullptr,nullptr,FALSE)) WaitForSingleObject(timer_,100);
            else Sleep(DWORD(std::max<LONGLONG>(1,delay/1000000)));
        }
        next_+=period;
    }
public:
    NikioStream(CSource* owner,HRESULT* hr):CSourceStream("NikioCam video",hr,owner,L"Output") {
        if(SUCCEEDED(*hr)) *hr=make_type(0,&selected_);
        timer_=CreateWaitableTimerExW(nullptr,nullptr,0x2,TIMER_ALL_ACCESS);
        if(!timer_) timer_=CreateWaitableTimerW(nullptr,FALSE,nullptr);
    }
    ~NikioStream() override {if(timer_) CloseHandle(timer_);}
    STDMETHODIMP QueryInterface(REFIID id,void** out) override {
        if(!out) return E_POINTER;
        if(id==IID_IAMStreamConfig) {*out=static_cast<IAMStreamConfig*>(this);AddRef();return S_OK;}
        if(id==IID_IKsPropertySet) {*out=static_cast<IKsPropertySet*>(this);AddRef();return S_OK;}
        return CSourceStream::QueryInterface(id,out);
    }
    STDMETHODIMP_(ULONG) AddRef() override {return GetOwner()->AddRef();}
    STDMETHODIMP_(ULONG) Release() override {return GetOwner()->Release();}
    STDMETHODIMP NonDelegatingQueryInterface(REFIID id,void** out) override {
        if(!out) return E_POINTER;
        if(id==IID_IAMStreamConfig) {*out=static_cast<IAMStreamConfig*>(this);AddRef();return S_OK;}
        if(id==IID_IKsPropertySet) {*out=static_cast<IKsPropertySet*>(this);AddRef();return S_OK;}
        return CSourceStream::NonDelegatingQueryInterface(id,out);
    }
    STDMETHODIMP QuerySupported(REFGUID set,ULONG id,PULONG support) override {
        if(set!=AMPROPSETID_Pin) return E_PROP_SET_UNSUPPORTED;
        if(id!=AMPROPERTY_PIN_CATEGORY) return E_PROP_ID_UNSUPPORTED;
        if(support) *support=KSPROPERTY_SUPPORT_GET; return S_OK;
    }
    STDMETHODIMP Get(REFGUID set,ULONG id,LPVOID,ULONG,LPVOID out,ULONG size,PULONG actual) override {
        if(set!=AMPROPSETID_Pin) return E_PROP_SET_UNSUPPORTED;
        if(id!=AMPROPERTY_PIN_CATEGORY) return E_PROP_ID_UNSUPPORTED;
        if(actual) *actual=sizeof(GUID);
        if(!out) return actual?S_OK:E_POINTER;
        if(size<sizeof(GUID)) return E_INVALIDARG;
        std::memcpy(out,&PIN_CATEGORY_CAPTURE,sizeof(GUID));return S_OK;
    }
    STDMETHODIMP Set(REFGUID,ULONG,LPVOID,ULONG,LPVOID,ULONG) override {return E_NOTIMPL;}
    HRESULT GetMediaType(int index,CMediaType* out) override {
        if(!out) return E_POINTER;
        if(index<0) return E_INVALIDARG;
        CAutoLock lock(m_pFilter->pStateLock());
        if(index==0) {*out=selected_;return S_OK;}
        if(index>format_count) return VFW_S_NO_MORE_ITEMS;
        return make_type(index-1,out);
    }
    HRESULT CheckMediaType(const CMediaType* mt) override {return valid_type(mt)?S_OK:VFW_E_TYPE_NOT_ACCEPTED;}
    HRESULT SetMediaType(const CMediaType* mt) override {
        if(!valid_type(mt)) return VFW_E_TYPE_NOT_ACCEPTED;
        auto hr=CSourceStream::SetMediaType(mt);
        if(SUCCEEDED(hr)) selected_=*mt;return hr;
    }
    STDMETHODIMP SetFormat(AM_MEDIA_TYPE* mt) override {
        if(!valid_type(mt)) return E_INVALIDARG;
        CAutoLock lock(m_pFilter->pStateLock());
        CMediaType proposed(*mt);
        if(IsConnected()) return proposed==selected_?S_OK:VFW_E_ALREADY_CONNECTED;
        selected_=proposed;return S_OK;
    }
    STDMETHODIMP GetFormat(AM_MEDIA_TYPE** out) override {
        if(!out) return E_POINTER;
        CAutoLock lock(m_pFilter->pStateLock());
        *out=CreateMediaType(&selected_);return *out?S_OK:E_OUTOFMEMORY;
    }
    STDMETHODIMP GetNumberOfCapabilities(int* count,int* bytes) override {
        if(!count || !bytes) return E_POINTER;
        *count=format_count;*bytes=sizeof(VIDEO_STREAM_CONFIG_CAPS);return S_OK;
    }
    STDMETHODIMP GetStreamCaps(int index,AM_MEDIA_TYPE** out,BYTE* caps) override {
        if(!out || !caps) return E_POINTER;
        *out=nullptr; CMediaType mt;auto hr=make_type(index,&mt);
        if(FAILED(hr)) return hr;
        const auto* v=reinterpret_cast<const VIDEOINFOHEADER*>(mt.Format());
        auto* c=reinterpret_cast<VIDEO_STREAM_CONFIG_CAPS*>(caps);
        ZeroMemory(c,sizeof(*c));c->guid=FORMAT_VideoInfo;
        SIZE size={v->bmiHeader.biWidth,v->bmiHeader.biHeight};
        c->InputSize=c->MinCroppingSize=c->MaxCroppingSize=c->MinOutputSize=c->MaxOutputSize=size;
        c->CropGranularityX=c->CropGranularityY=c->CropAlignX=c->CropAlignY=1;
        c->OutputGranularityX=c->OutputGranularityY=1;
        c->MinFrameInterval=c->MaxFrameInterval=v->AvgTimePerFrame;
        auto bits=LONGLONG(v->bmiHeader.biSizeImage)*8*10000000/v->AvgTimePerFrame;
        c->MinBitsPerSecond=c->MaxBitsPerSecond=LONG(std::min<LONGLONG>(bits,LONG_MAX));
        *out=CreateMediaType(&mt);return *out?S_OK:E_OUTOFMEMORY;
    }
    HRESULT DecideBufferSize(IMemAllocator* alloc,ALLOCATOR_PROPERTIES* request) override {
        if(!alloc || !request) return E_POINTER;
        if(!valid_type(&selected_)) return E_FAIL;
        auto* v=reinterpret_cast<VIDEOINFOHEADER*>(selected_.Format());
        request->cBuffers=1;request->cbBuffer=std::max<LONG>(request->cbBuffer,LONG(v->bmiHeader.biSizeImage));
        ALLOCATOR_PROPERTIES actual={};auto hr=alloc->SetProperties(request,&actual);
        return FAILED(hr)?hr:(actual.cbBuffer>=request->cbBuffer && actual.cBuffers>=1?S_OK:E_FAIL);
    }
    HRESULT OnThreadStartPlay() override {
        reader_.reset();output_.reset();next_={};timestamp_=0;first_=true;
        return CSourceStream::OnThreadStartPlay();
    }
    HRESULT FillBuffer(IMediaSample* sample) override {
        if(!sample || !valid_type(&selected_)) return E_FAIL;
        auto* v=reinterpret_cast<VIDEOINFOHEADER*>(selected_.Format());
        const auto& b=v->bmiHeader;
        if(sample->GetSize()<LONG(b.biSizeImage)) return E_FAIL;
        pace(v->AvgTimePerFrame);
        BYTE* data=nullptr;auto hr=sample->GetPointer(&data);
        if(FAILED(hr)) return hr;
        const nikio::Frame* frame=nullptr;
        try {frame=reader_.current();}catch(...){reader_.reset();}
        try {
            if(!output_.write(frame,data,sample->GetSize(),b.biWidth,b.biHeight,b.biBitCount/8))return E_FAIL;
        }catch(...){output_.reset();return E_OUTOFMEMORY;}
        auto end=timestamp_+v->AvgTimePerFrame;
        if(FAILED(hr=sample->SetActualDataLength(b.biSizeImage))) return hr;
        if(FAILED(hr=sample->SetTime(&timestamp_,&end))) return hr;
        timestamp_=end;sample->SetSyncPoint(TRUE);sample->SetDiscontinuity(first_?TRUE:FALSE);first_=false;
        return S_OK;
    }
};
class NikioSource final:public CSource {
public:
    NikioSource(LPUNKNOWN outer,HRESULT* hr):CSource("NikioCam",outer,CLSID_NikioCam,hr){}
};
extern "C" int CustomGetFactoryType(const IID& id){return id==CLSID_NikioCam?2:0;}
CUnknown* CustomCreateInstance(int type,LPUNKNOWN outer,HRESULT* hr) {
    if(!hr) return nullptr;*hr=E_NOINTERFACE;
    if(type!=2) return nullptr;*hr=S_OK;
    auto* source=new(std::nothrow) NikioSource(outer,hr);
    if(!source || FAILED(*hr)){if(!source)*hr=E_OUTOFMEMORY;delete source;return nullptr;}
    auto* stream=new(std::nothrow) NikioStream(source,hr);
    if(!stream || FAILED(*hr)){if(!stream)*hr=E_OUTOFMEMORY;delete stream;delete source;return nullptr;}
    return source;
}
STDAPI AMovieSetupRegisterServer(CLSID,LPCWSTR,LPCWSTR,LPCWSTR,LPCWSTR);
STDAPI AMovieSetupUnregisterServer(CLSID);
static HRESULT register_camera(bool install) {
    auto init=CoInitialize(nullptr);if(FAILED(init))return init;
    IFilterMapper2* mapper=nullptr;
    auto hr=CoCreateInstance(CLSID_FilterMapper2,nullptr,CLSCTX_INPROC_SERVER,IID_IFilterMapper2,reinterpret_cast<void**>(&mapper));
    if(SUCCEEDED(hr) && install) {
        wchar_t path[MAX_PATH]={};DWORD len=GetModuleFileNameW(g_hInst,path,MAX_PATH);
        if(!len || len>=MAX_PATH) hr=E_FAIL;
        else hr=AMovieSetupRegisterServer(CLSID_NikioCam,L"NikioCam",path,L"Both",L"InprocServer32");
        if(SUCCEEDED(hr)) {
            const AMOVIESETUP_MEDIATYPE type={&MEDIATYPE_Video,&MEDIASUBTYPE_NULL};
            const AMOVIESETUP_PIN pin={L"Output",FALSE,TRUE,FALSE,FALSE,&CLSID_NULL,nullptr,1,&type};
            REGFILTER2 reg={};reg.dwVersion=1;reg.dwMerit=MERIT_DO_NOT_USE;reg.cPins=1;reg.rgPins=&pin;
            hr=mapper->RegisterFilter(CLSID_NikioCam,L"NikioCam",nullptr,&CLSID_VideoInputDeviceCategory,nullptr,&reg);
        }
    }else if(SUCCEEDED(hr)){
        auto remove=mapper->UnregisterFilter(&CLSID_VideoInputDeviceCategory,nullptr,CLSID_NikioCam);
        hr=AMovieSetupUnregisterServer(CLSID_NikioCam);
        if(SUCCEEDED(hr)&&FAILED(remove))hr=remove;
    }
    if(mapper)mapper->Release();
    CoUninitialize();return hr;
}
STDAPI DllRegisterServer(){return register_camera(true);}
STDAPI DllUnregisterServer(){return register_camera(false);}
extern "C" BOOL WINAPI DllEntryPoint(HINSTANCE,ULONG,LPVOID);
BOOL APIENTRY DllMain(HMODULE h,DWORD reason,LPVOID reserved){return DllEntryPoint(h,reason,reserved);}

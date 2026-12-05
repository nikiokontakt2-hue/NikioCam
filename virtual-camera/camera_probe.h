#pragma once
#include <dshow.h>
#include <oleauto.h>
#include <cwchar>
#include <vector>

namespace nikio {
inline constexpr GUID camera_id={0x9be4e87a,0x64fc,0x4c32,{0xaf,0x43,0x79,0x21,0x72,0x3d,0x8c,0x61}};
template<class T> struct Com {
    T* p=nullptr;
    ~Com(){if(p)p->Release();}
    Com()=default;
    Com(const Com&)=delete;
    Com& operator=(const Com&)=delete;
    T* operator->() const {return p;}
    void** out(){return reinterpret_cast<void**>(&p);}
};
inline void free_type(AM_MEDIA_TYPE* mt) {
    if(!mt)return;
    if(mt->pbFormat)CoTaskMemFree(mt->pbFormat);
    if(mt->pUnk)mt->pUnk->Release();
    CoTaskMemFree(mt);
}
inline HRESULT check_filter(IBaseFilter* filter) {
    CLSID id={};
    if(!filter || FAILED(filter->GetClassID(&id)) || id!=camera_id)return E_FAIL;
    Com<IEnumPins> pins;
    if(FAILED(filter->EnumPins(&pins.p)))return E_FAIL;
    Com<IPin> pin;
    if(pins->Next(1,&pin.p,nullptr)!=S_OK)return E_FAIL;
    PIN_DIRECTION direction;
    if(FAILED(pin->QueryDirection(&direction)) || direction!=PINDIR_OUTPUT)return E_FAIL;
    Com<IAMStreamConfig> config;
    if(FAILED(pin->QueryInterface(IID_IAMStreamConfig,config.out())))return E_FAIL;
    int count=0,bytes=0;
    if(FAILED(config->GetNumberOfCapabilities(&count,&bytes)) || count<1 || count>128 ||
       bytes!=sizeof(VIDEO_STREAM_CONFIG_CAPS))return E_FAIL;
    bool hd60=false, hd30=false, portrait=false;
    for(int i=0;i<count;++i) {
        AM_MEDIA_TYPE* mt=nullptr; VIDEO_STREAM_CONFIG_CAPS caps={};
        auto hr=config->GetStreamCaps(i,&mt,reinterpret_cast<BYTE*>(&caps));
        if(FAILED(hr) || !mt){free_type(mt);return E_FAIL;}
        if(mt->formattype==FORMAT_VideoInfo && mt->cbFormat>=sizeof(VIDEOINFOHEADER) && mt->pbFormat) {
            auto* v=reinterpret_cast<VIDEOINFOHEADER*>(mt->pbFormat);
            const auto& b=v->bmiHeader;
            hd60|=b.biWidth==1920 && b.biHeight==1080 && v->AvgTimePerFrame==10000000/60;
            hd30|=b.biWidth==1920 && b.biHeight==1080 && v->AvgTimePerFrame==10000000/30;
            portrait|=b.biWidth==1080 && b.biHeight==1920 && v->AvgTimePerFrame==10000000/60;
        }
        free_type(mt);
    }
    return hd60 && hd30 && portrait?S_OK:E_FAIL;
}
inline HRESULT check_registered() {
    Com<ICreateDevEnum> dev;
    auto hr=CoCreateInstance(CLSID_SystemDeviceEnum,nullptr,CLSCTX_INPROC_SERVER,IID_ICreateDevEnum,dev.out());
    if(FAILED(hr))return hr;
    Com<IEnumMoniker> list;
    if(dev->CreateClassEnumerator(CLSID_VideoInputDeviceCategory,&list.p,0)!=S_OK)return E_FAIL;
    unsigned count=0;
    for(unsigned i=0;i<1024;++i) {
        Com<IMoniker> moniker;
        hr=list->Next(1,&moniker.p,nullptr);
        if(hr==S_FALSE)return count==1?S_OK:E_FAIL;
        if(hr!=S_OK)return E_FAIL;
        Com<IPropertyBag> bag;
        if(FAILED(moniker->BindToStorage(nullptr,nullptr,IID_IPropertyBag,bag.out())))continue;
        VARIANT name;VariantInit(&name);
        hr=bag->Read(L"FriendlyName",&name,nullptr);
        bool match=SUCCEEDED(hr) && name.vt==VT_BSTR && name.bstrVal && std::wcscmp(name.bstrVal,L"NikioCam")==0;
        VariantClear(&name);
        if(!match)continue;
        ++count;
        Com<IBaseFilter> filter;
        if(FAILED(moniker->BindToObject(nullptr,nullptr,IID_IBaseFilter,filter.out())) || FAILED(check_filter(filter.p)))return E_FAIL;
    }
    return E_FAIL;
}
}

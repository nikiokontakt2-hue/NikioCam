// No recording, no stream graph, no phone commands. Checks COM and format enumeration.
#include <windows.h>
#include "camera_probe.h"
#include <cstdio>

int wmain(int argc,wchar_t** argv) {
    auto init=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    if(FAILED(init))return 1;
    HRESULT hr=E_INVALIDARG;
    if(argc==2 && std::wcscmp(argv[1],L"--registered")==0) {
        hr=nikio::check_registered();
    } else if(argc==3 && std::wcscmp(argv[1],L"--dll")==0) {
        auto module=LoadLibraryExW(argv[2],nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
        if(module) {
            using Factory=HRESULT (STDAPICALLTYPE*)(REFCLSID,REFIID,void**);
            auto create=reinterpret_cast<Factory>(GetProcAddress(module,"DllGetClassObject"));
            if(create) {
                nikio::Com<IClassFactory> factory;
                hr=create(nikio::camera_id,IID_IClassFactory,factory.out());
                if(SUCCEEDED(hr)) {
                    nikio::Com<IBaseFilter> filter;
                    hr=factory->CreateInstance(nullptr,IID_IBaseFilter,filter.out());
                    if(SUCCEEDED(hr))hr=nikio::check_filter(filter.p);
                }
            }
            // Release the module explicitly before emitting PASS; teardown failures
            // must not masquerade as a successful activation test.
            if(!FreeLibrary(module) && SUCCEEDED(hr))hr=HRESULT_FROM_WIN32(GetLastError());
        } else hr=HRESULT_FROM_WIN32(GetLastError());
    }
    CoUninitialize();
    if(FAILED(hr)){std::printf("NikioCam COM probe failed: 0x%08lx\n",static_cast<unsigned long>(hr));return 1;}
    std::puts("PASS: NikioCam COM activation and 1080p60/30 + portrait caps (not video capture)");
    std::fflush(stdout);
    return 0;
}

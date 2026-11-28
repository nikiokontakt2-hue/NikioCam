"""Optional D3D11VA decoding; frames are downloaded for the existing OBS bridge."""
from __future__ import annotations


def hardware_options(av_module):
    # Older versions have known crashes on hardware initialization failure.
    version = str(getattr(av_module, "__version__", "0"))
    try:
        major = int(version.split(".", 1)[0])
    except ValueError:
        major = 0
    if major < 17:
        raise RuntimeError("GPU wymaga PyAV 17 lub nowszego")
    from av.codec.hwaccel import HWAccel, hwdevices_available
    if "d3d11va" not in hwdevices_available():
        raise RuntimeError("D3D11VA niedostępne w tej kompilacji FFmpeg")
    return {"hwaccel": HWAccel("d3d11va", allow_software_fallback=False)}


def active_decoder(context, requested_gpu: bool) -> str:
    if not requested_gpu:
        return "CPU"
    # Do not advertise GPU before the decoder has opened.
    return "GPU D3D11VA" if getattr(context, "is_hwaccel", False) else "GPU żądane / niepotwierdzone"

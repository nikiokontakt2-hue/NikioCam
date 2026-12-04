"""Low-frequency process memory sampling; no subprocess, network or GPU guess."""
import ctypes
import sys


class MemoryCounters(ctypes.Structure):
    _fields_ = [('cb', ctypes.c_uint32), ('PageFaultCount', ctypes.c_uint32)] + [
        (name, ctypes.c_size_t) for name in (
            'PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage',
            'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage', 'QuotaNonPagedPoolUsage',
            'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]


def memory_reader():
    """Return a Windows current-process sampler, or a no-data sampler."""
    if sys.platform != 'win32':
        return lambda: {}
    try:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        psapi = ctypes.WinDLL('psapi', use_last_error=True)
        get_process = kernel.GetCurrentProcess
        get_process.argtypes = []
        get_process.restype = ctypes.c_void_p
        query = psapi.GetProcessMemoryInfo
        query.argtypes = [ctypes.c_void_p, ctypes.POINTER(MemoryCounters), ctypes.c_uint32]
        query.restype = ctypes.c_int
        process = get_process()
    except (OSError, AttributeError):
        return lambda: {}

    def sample():
        counters = MemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        try:
            if not query(process, ctypes.byref(counters), counters.cb):
                return {}
        except (OSError, ValueError, ctypes.ArgumentError):
            return {}
        return memory_values(counters)
    return sample


def memory_values(counters):
    """Working set is resident RAM; private bytes are committed private memory."""
    out = {}
    for key, name in (('working_set_mib', 'WorkingSetSize'), ('private_commit_mib', 'PrivateUsage')):
        value = getattr(counters, name)
        if type(value) is int and 0 < value <= 2**50:
            out[key] = value / 1048576
    return out


RESOURCE_METRICS = {'working_set_mib': (0, 2**30), 'private_commit_mib': (0, 2**30),
                    'input_video_mbps': (0, 100000), 'decode_ms_per_frame': (0, 100000),
                    'decode_busy_percent': (0, 100000)}
RESOURCE_COUNTERS = ('decoded_frames', 'obs_video_frames', 'obs_video_drops',
                     'obs_packets', 'obs_frames', 'obs_drops', 'audio_drops')


def worker_ended(worker, stopping):
    """A dead worker still owns a session until the UI retires it."""
    return worker is not None and not stopping and not worker.is_alive()

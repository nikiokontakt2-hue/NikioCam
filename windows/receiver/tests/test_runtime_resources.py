import ctypes
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from runtime_resources import (MemoryCounters, memory_reader, memory_values,
                               RESOURCE_METRICS, RESOURCE_COUNTERS, worker_ended)


class ResourceTests(unittest.TestCase):
    def test_native_layout(self):
        self.assertEqual(ctypes.sizeof(MemoryCounters), 8 + 9 * ctypes.sizeof(ctypes.c_size_t))

    def test_memory_units(self):
        c = MemoryCounters(WorkingSetSize=256 * 1048576, PrivateUsage=512 * 1048576)
        self.assertEqual(memory_values(c), {'working_set_mib': 256, 'private_commit_mib': 512})

    def test_zero_is_not_measurement(self):
        self.assertEqual(memory_values(MemoryCounters()), {})

    def test_missing_platform(self):
        with patch('runtime_resources.sys.platform', 'linux'):
            self.assertEqual(memory_reader()(), {})

    def test_missing_api(self):
        with patch('runtime_resources.sys.platform', 'win32'), patch('runtime_resources.ctypes.WinDLL', side_effect=OSError, create=True):
            self.assertEqual(memory_reader()(), {})

    def test_windows_query_adapter(self):
        def query(handle, ptr, size):
            self.assertEqual(handle, 42)
            self.assertEqual(size, ctypes.sizeof(MemoryCounters))
            c = ctypes.cast(ptr, ctypes.POINTER(MemoryCounters)).contents
            self.assertEqual(c.cb, size)
            c.WorkingSetSize = 128 * 1048576
            c.PrivateUsage = 192 * 1048576
            return 1
        libraries = [SimpleNamespace(GetCurrentProcess=lambda: 42), SimpleNamespace(GetProcessMemoryInfo=query)]
        with patch('runtime_resources.sys.platform', 'win32'), patch('runtime_resources.ctypes.WinDLL', side_effect=libraries, create=True):
            self.assertEqual(memory_reader()(), {'working_set_mib': 128, 'private_commit_mib': 192})

    def test_failed_query(self):
        libraries = [SimpleNamespace(GetCurrentProcess=lambda: 42), SimpleNamespace(GetProcessMemoryInfo=lambda *args: 0)]
        with patch('runtime_resources.sys.platform', 'win32'), patch('runtime_resources.ctypes.WinDLL', side_effect=libraries, create=True):
            self.assertEqual(memory_reader()(), {})

    def test_dead_worker(self):
        for alive in (True, False):
            w = SimpleNamespace(is_alive=lambda: alive)
            self.assertEqual(worker_ended(w, False), not alive)
            self.assertFalse(worker_ended(w, True))
        self.assertFalse(worker_ended(None, False))

    def test_metric_scope(self):
        self.assertIn('working_set_mib', RESOURCE_METRICS)
        self.assertIn('private_commit_mib', RESOURCE_METRICS)
        self.assertIn('obs_video_drops', RESOURCE_COUNTERS)
        self.assertNotIn('gpu_utilization', RESOURCE_METRICS)

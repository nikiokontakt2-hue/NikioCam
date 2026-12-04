"""Bounded runtime observations. No device commands or network on the receiver."""
import json
import math
import os
import re
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from runtime_resources import RESOURCE_METRICS, RESOURCE_COUNTERS

NAME = '.nikio_runtime_evidence.json'
LIMIT = 16384
METRICS = {'decode_fps': (0, 1000), 'obs_video_fps': (0, 1000),
           'relative_delay_ms': (0, 10**7), 'encoder_fps': (0, 1000),
           'sensor_fps': (0, 1000), 'thermal_level': (0, 6),
           'battery_percent': (0, 100), 'battery_temp_c': (-40, 100), **RESOURCE_METRICS}
COUNTERS = ('connection_attempts', 'reconnects', 'stall_recoveries',
            'latency_recoveries', 'gpu_fallbacks') + RESOURCE_COUNTERS


def number(value, lo, hi):
    return type(value) in (int, float) and lo <= value <= hi and math.isfinite(value)


def normalize(data):
    if not isinstance(data, dict):
        raise ValueError('runtime schema')
    version, utc = data.get('version'), data.get('utc')
    if not isinstance(version, str) or not re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}', version):
        raise ValueError('runtime version')
    if not isinstance(utc, str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', utc):
        raise ValueError('runtime timestamp')
    out = {'version': version, 'utc': utc}
    sha = data.get('build_sha')
    if isinstance(sha, str) and re.fullmatch('[0-9a-f]{40}', sha):
        out['build_sha'] = sha
    for key in ('finished', 'usb_requested', 'thermal_stop_seen'):
        if type(data.get(key)) is bool:
            out[key] = data[key]
    if data.get('end_reason') in ('stop_requested', 'worker_exit', 'fatal', 'cleanup_waiting') and out.get('finished') is True:
        out['end_reason'] = data['end_reason']
    if data.get('output') in ('bridge', 'obs', 'unitycapture'):
        out['output'] = data['output']
    for key, lo, hi in (('elapsed_s', 0, 10**8), ('max_sample_gap_s', 0, 10**8),
                        ('cpu_core_percent_mean', 0, 100000), ('phone_observations', 0, 10**8),
                        ('last_receiver_sample_age_s', 0, 10**8), ('last_phone_sample_age_s', 0, 10**8)):
        value = data.get(key)
        if number(value, lo, hi):
            out[key] = round(value, 2)
    for key, names in (('receiver_observations', ('fresh', 'no_frame', 'standby')),
                       ('receiver_counter_max', COUNTERS)):
        values = data.get(key)
        if isinstance(values, dict):
            out[key] = {n: values[n] for n in names if type(values.get(n)) is int and 0 <= values[n] <= 10**12}
    sources = data.get('power_sources_observed')
    if isinstance(sources, list):
        out['power_sources_observed'] = [n for n in (0, 1, 2, 4, 8) if any(type(s) is int and s == n for s in sources[:16])]
    values = data.get('metrics')
    if isinstance(values, dict):
        metrics = {}
        for name, (lo, hi) in METRICS.items():
            m = values.get(name)
            if not isinstance(m, dict) or type(m.get('count')) is not int or not 1 <= m['count'] <= 10**8:
                continue
            fields = ('first', 'last', 'min', 'max', 'sample_mean')
            if all(number(m.get(k), lo, hi) for k in fields) and all(m['min'] <= m[k] <= m['max'] for k in ('first', 'last', 'sample_mean')):
                metrics[name] = dict(count=m['count'], **{k: round(m[k], 2) for k in fields})
        out['metrics'] = metrics
    return out


def read_bounded(path):
    with path.open('rb') as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError('runtime size')
    return json.loads(raw.decode('utf-8-sig'))


def build_sha(path, version):
    try:
        data = read_bounded(path)
        sha = data.get('sha')
        if data.get('version') == version and isinstance(sha, str) and re.fullmatch('[0-9a-f]{40}', sha):
            return sha
    except (OSError, ValueError, AttributeError):
        pass
    return None


def write_snapshot(path, data):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            tmp = Path(stream.name)
            json.dump(normalize(data), stream, sort_keys=True, allow_nan=False)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


class Recorder:
    """One latest pending snapshot, no per-frame I/O, no unbounded history."""
    def __init__(self, path, version, sha=None, write=write_snapshot):
        self.path, self.version, self.sha, self.write = path, version, sha, write
        self.lock = threading.Lock()
        self.pending = None
        self.thread = None
        self.last = self.started = None
        self.max_gap = 0
        self.deadline = 0

    def begin(self, now, cpu):
        self.started, self.cpu_start = now, cpu
        self.last, self.max_gap, self.deadline = now, 0, now

    def observe(self, now, cpu, summary, usb, output, final=False):
        if self.started is None:
            return
        self.max_gap = max(self.max_gap, now - self.last)
        self.last = now
        if not final and now < self.deadline:
            return
        if not summary:
            return
        data = dict(summary, version=self.version, build_sha=self.sha,
                    utc=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                    usb_requested=usb, output=output, max_sample_gap_s=self.max_gap)
        if now > self.started and cpu >= self.cpu_start:
            data['cpu_core_percent_mean'] = 100 * (cpu-self.cpu_start)/(now-self.started)
        data = normalize(data)
        self.deadline = now + 60
        if final:
            self.started = None
        with self.lock:
            self.pending = data
            if self.thread is None:
                self.thread = threading.Thread(target=self._drain, daemon=True)
                try:
                    self.thread.start()
                except RuntimeError:
                    self.thread = None

    def _drain(self):
        while True:
            with self.lock:
                data, self.pending = self.pending, None
                if data is None:
                    self.thread = None
                    return
            try:
                self.write(self.path, data)
            except (OSError, ValueError):
                pass

    def wait(self, timeout=0.25):
        with self.lock:
            thread = self.thread
        if thread is not None:
            thread.join(timeout)

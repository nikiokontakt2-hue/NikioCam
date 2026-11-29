"""One bounded GPU trial per receiver session; never changes phone settings."""
import math
from statistics import median


class DecoderTrial:
    def __init__(self, enabled=False):
        self.enabled = enabled
        self.state = "cpu"
        self.pressure = []
        self.probe = []
        self.baseline = None
        self.signature = None
        self.last_at = None
        self.attempts = 0
        self.failures = 0

    def reconnect(self):
        self.pressure.clear()
        self.probe.clear()
        self.last_at = None

    def sample(self, now, fps, busy, delay, backend, signature):
        if not self.enabled or self.state not in ("cpu", "trial"):
            return None
        if self.last_at is not None and not 0.5 <= now-self.last_at <= 2.5:
            self.pressure.clear()
            self.probe.clear()
        self.last_at = now
        if not all(type(x) in (int,float) and math.isfinite(x) for x in (fps,busy)) or fps <= 0:
            self.pressure.clear()
            self.probe.clear()
            return None
        if self.state == "cpu":
            if backend != "CPU" or busy < 85 or fps < 20:
                self.pressure.clear()
                return None
            if self.signature != signature:
                self.pressure.clear()
            self.signature = signature
            self.pressure.append(fps)
            if len(self.pressure) >= 5:
                self.baseline = median(self.pressure)
                self.pressure.clear()
                self.state = "trial"
                self.attempts += 1
                return "gpu"
        else:
            if signature != self.signature or backend != "GPU D3D11VA":
                return self.reject()
            self.probe.append((fps, busy, delay))
            if len(self.probe) >= 5:
                rate = median(x[0] for x in self.probe)
                load = median(x[1] for x in self.probe)
                lag = [x[2] for x in self.probe if type(x[2]) in (float,int) and math.isfinite(x[2])]
                if rate < self.baseline * .95 or load >= 85 or (lag and median(lag) >= 750):
                    return self.reject()
                self.state = "gpu"
                self.probe.clear()
        return None

    def reject(self):
        self.state = "cpu_final"
        self.probe.clear()
        return "cpu"

    def failure(self):
        if self.state == "trial":
            self.failures += 1
            if self.failures >= 2:
                return self.reject()
        return None

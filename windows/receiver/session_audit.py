"""Bounded whole-session observations, not a continuous uptime guarantee."""
import math


def valid(value, low, high):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


class SessionAudit:
    def __init__(self):
        self.clear()

    def clear(self):
        self.started = self.ended = self.last_receiver = self.last_phone = None
        self.phone_stamp = None
        self.counts = {"fresh": 0, "no_frame": 0, "standby": 0}
        self.metrics = {}
        self.counters = {}
        self.phone_samples = 0
        self.power_sources = set()

    def begin(self, now):
        self.clear()
        self.started = now

    def finish(self, now):
        if self.started is not None and self.ended is None:
            self.ended = max(self.started, now)

    def due(self, now):
        return (self.started is not None and self.ended is None
                and (self.last_receiver is None or now-self.last_receiver >= 5))

    def _metric(self, key, value, low, high):
        if not valid(value, low, high):
            return
        m = self.metrics.get(key)
        if m is None:
            self.metrics[key] = {"count": 1, "first": value, "last": value,
                                 "min": value, "max": value, "sum": value}
        else:
            m["count"] += 1
            m["last"] = value
            m["min"] = min(m["min"], value)
            m["max"] = max(m["max"], value)
            m["sum"] += value

    def receiver(self, now, stats, standby=False):
        if not self.due(now):
            return
        self.last_receiver = now
        frame = stats.get("last_frame_at")
        fresh = valid(frame, 0, now) and frame > 0 and now-frame < 2
        state = "standby" if standby else ("fresh" if fresh else "no_frame")
        self.counts[state] += 1
        for key in ("connection_attempts", "reconnects", "stall_recoveries",
                    "latency_recoveries", "gpu_fallbacks"):
            value = stats.get(key)
            if valid(value, 0, 10**12):
                self.counters[key] = max(self.counters.get(key, 0), value)
        if state == "fresh":
            for key, high in (("decode_fps", 1000), ("obs_video_fps", 1000),
                              ("relative_delay_ms", 10**7)):
                self._metric(key, stats.get(key), 0, high)

    def phone(self, now, snapshot):
        if self.started is None or self.ended is not None or not isinstance(snapshot, dict):
            return
        d = snapshot.get("diagnostics")
        if not isinstance(d, dict):
            return
        stamp = d.get("captured_at_ms")
        if not valid(stamp, 0, 10**16) or (self.phone_stamp is not None and stamp <= self.phone_stamp):
            return
        if self.last_phone is not None and now-self.last_phone < 14:
            return
        self.phone_stamp, self.last_phone = stamp, now
        self.phone_samples += 1
        self._metric("thermal_level", d.get("thermal_level"), 0, 6)
        b = d.get("battery")
        if isinstance(b, dict):
            self._metric("battery_percent", b.get("percent"), 0, 100)
            self._metric("battery_temp_c", b.get("temp_c"), -40, 100)
            source = b.get("plugged")
            if type(source) is int and source in (0, 1, 2, 4, 8):
                self.power_sources.add(source)
        if d.get("streaming") is True and d.get("thermal_stopped") is not True:
            self._metric("encoder_fps", d.get("encoder_fps"), 0, 1000)
            s = d.get("sensor_metrics")
            if isinstance(s, dict) and s.get("fresh") is True:
                self._metric("sensor_fps", s.get("fps"), 0, 1000)

    def summary(self, now):
        if self.started is None:
            return {}
        end = self.ended if self.ended is not None else now
        return {"elapsed_s": round(max(0, end-self.started), 1),
                "finished": self.ended is not None,
                "receiver_sample_interval_s": 5,
                "receiver_observations": dict(self.counts),
                "phone_observations": self.phone_samples,
                "power_sources_observed": sorted(self.power_sources),
                "receiver_counter_max": dict(self.counters),
                "metrics": {key: {**{k:v for k,v in m.items() if k != "sum"},
                                  "sample_mean": round(m["sum"]/m["count"], 2)}
                            for key,m in self.metrics.items()}}

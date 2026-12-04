"""Bounded whole-session observations, not a continuous uptime guarantee."""
import math
from diagnostic_charts import TrendHistory
from runtime_resources import RESOURCE_METRICS, RESOURCE_COUNTERS


def valid(value, low, high):
    return type(value) in (int, float) and low <= value <= high and math.isfinite(value)


class SessionAudit:
    def __init__(self):
        self.clear()

    def clear(self):
        self.started = self.ended = self.last_receiver = self.last_phone = None
        self.phone_stamp = None
        self.end_reason = None
        self.counts = {"fresh": 0, "no_frame": 0, "standby": 0}
        self.metrics = {}
        self.counters = {}
        self.phone_samples = 0
        self.thermal_stop_seen = False
        self.power_sources = set()
        self.trends = TrendHistory()

    def begin(self, now):
        self.clear()
        self.started = now

    def finish(self, now, stats=None, reason='stop_requested'):
        if self.started is not None and self.ended is None:
            if stats is not None:
                self._counters(stats)
            self.ended = max(self.started, now)
            if reason in ('stop_requested', 'worker_exit', 'fatal', 'cleanup_waiting'):
                self.end_reason = reason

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

    def _counters(self, stats):
        for key in ("connection_attempts", "reconnects", "stall_recoveries",
                    "latency_recoveries", "gpu_fallbacks") + RESOURCE_COUNTERS:
            value = stats.get(key)
            if type(value) is int and 0 <= value <= 10**12:
                self.counters[key] = max(self.counters.get(key, 0), value)

    def receiver(self, now, stats, standby=False, resources=None):
        if not self.due(now):
            return
        self.last_receiver = now
        frame = stats.get("last_frame_at")
        fresh = valid(frame, 0, now) and frame > 0 and now-frame < 2
        state = "standby" if standby else ("fresh" if fresh else "no_frame")
        self.counts[state] += 1
        self._counters(stats)
        self.trends.add_receiver(now-self.started, stats, state == "fresh")
        if isinstance(resources, dict):
            for key in ("working_set_mib", "private_commit_mib"):
                self._metric(key, resources.get(key), *RESOURCE_METRICS[key])
        if state == "fresh":
            for key, high in (("decode_fps", 1000), ("obs_video_fps", 1000),
                              ("relative_delay_ms", 10**7)):
                self._metric(key, stats.get(key), 0, high)
            for key in ("input_video_mbps", "decode_ms_per_frame", "decode_busy_percent"):
                self._metric(key, stats.get(key), *RESOURCE_METRICS[key])

    def phone(self, now, snapshot):
        if self.started is None or self.ended is not None or not isinstance(snapshot, dict):
            return
        d = snapshot.get("diagnostics")
        if not isinstance(d, dict):
            return
        stamp = d.get("captured_at_ms")
        if not valid(stamp, 0, 10**16) or (self.phone_stamp is not None and stamp <= self.phone_stamp):
            return
        self.phone_stamp = stamp
        terminal = d.get("thermal_stopped") is True and not self.thermal_stop_seen
        if terminal:
            self.thermal_stop_seen = True
        if not terminal and self.last_phone is not None and now-self.last_phone < 14:
            return
        self.last_phone = now
        self.phone_samples += 1
        self.trends.add_phone(now-self.started, d)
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
                "end_reason": self.end_reason,
                "receiver_sample_interval_s": 5,
                "receiver_observations": dict(self.counts),
                "phone_observations": self.phone_samples,
                "thermal_stop_seen": self.thermal_stop_seen,
                "last_phone_sample_age_s": round(max(0, end-self.last_phone), 1) if self.last_phone is not None else None,
                "last_receiver_sample_age_s": round(max(0, end-self.last_receiver), 1) if self.last_receiver is not None else None,
                "power_sources_observed": sorted(self.power_sources),
                "receiver_counter_max": dict(self.counters),
                "metrics": {key: {**{k:(v if k == "count" else round(v, 2)) for k,v in m.items() if k != "sum"},
                                  "sample_mean": round(m["sum"]/m["count"], 2)}
                            for key,m in self.metrics.items()}}

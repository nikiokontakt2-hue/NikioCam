"""Explicit camera presets and advisory bottleneck classification."""
import math
from camera_controls import SAFE

PROFILES = (
    ("1080p60 / 20", dict(SAFE)),
    ("1080p60 / 12", {**SAFE, "bitrate":12, "no_preview":True}),
    ("720p60 / 8", {**SAFE, "resolution":"1280x720", "bitrate":8, "no_preview":True}),
    ("1080p30 / 8", {**SAFE, "fps":30, "bitrate":8, "no_preview":True}),
)


def stage_profile(index, original):
    return {k:v for k,v in PROFILES[index][1].items() if k in original}


def num(value):
    return type(value) in (int,float) and math.isfinite(value)


def bottlenecks(snapshot, stats, output_fps, fresh):
    if not fresh or not isinstance(snapshot, dict):
        return ("NO_DATA",)
    d, c = snapshot.get("diagnostics",{}), snapshot.get("config",{})
    if not isinstance(d,dict) or not isinstance(c,dict):
        return ("NO_DATA",)
    if d.get("thermal_stopped") is True:
        return ("THERMAL_STOP",)
    if d.get("streaming") is not True:
        return ("STOPPED",)
    found = []
    level = d.get("thermal_level")
    if num(level) and level >= 3:
        found.append("THERMAL")
    if d.get("power_limited") is True:
        found.append("POWER")
    target, enc, dec = c.get("fps"), d.get("encoder_fps"), stats.get("decode_fps")
    s = d.get("sensor_metrics")
    sensor = s.get("fps") if isinstance(s,dict) and s.get("fresh") is True else None
    exposure = s.get("exposure_ms") if isinstance(s,dict) else None
    if num(target) and target > 0 and num(sensor) and 0 < sensor < target*.85:
        found.append("EXPOSURE" if num(exposure) and exposure > 1000/target*1.05 else "SENSOR")
    if num(sensor) and sensor > 0 and num(enc) and 0 < enc < sensor*.85:
        found.append("ENCODER")
    if num(enc) and enc > 0 and num(dec) and 0 < dec < enc*.85:
        busy = stats.get("decode_busy_percent")
        found.append("DECODE" if num(busy) and busy >= 85 else "TRANSPORT_OR_DECODE")
    lag = stats.get("relative_delay_ms")
    if num(lag) and lag >= 750:
        found.append("BACKLOG")
    if num(dec) and dec > 0 and num(output_fps) and 0 < output_fps < dec*.85:
        found.append("OUTPUT")
    if found:
        return tuple(found)
    if all(num(v) and v > 0 for v in (target,sensor,enc,dec,output_fps)):
        return ("OK",)
    return ("NO_DATA",)

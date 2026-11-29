"""Explicit camera presets and advisory bottleneck classification."""
import math
PROFILES = (
    ("1080p60 / 20", {"resolution":"1920x1080", "fps":60, "bitrate":20}),
    ("1080p60 / 12", {"resolution":"1920x1080", "fps":60, "bitrate":12}),
    ("720p60 / 8", {"resolution":"1280x720", "fps":60, "bitrate":8}),
    ("1080p30 / 8", {"resolution":"1920x1080", "fps":30, "bitrate":8}),
)


def stage_profile(index, original):
    return {k:v for k,v in PROFILES[index][1].items() if k in original}


def num(value):
    return type(value) in (int,float) and math.isfinite(value)


def bottlenecks(snapshot, stats, output_fps, fresh, receiver_fresh=True, output_target_fps=None):
    if not fresh or not isinstance(snapshot, dict):
        return ("NO_DATA",)
    d, c = snapshot.get("diagnostics",{}), snapshot.get("config",{})
    if not isinstance(d,dict) or not isinstance(c,dict):
        return ("NO_DATA",)
    if d.get("thermal_stopped") is True:
        return ("THERMAL_STOP",)
    if d.get("streaming") is False:
        return ("STOPPED",)
    if d.get("streaming") is not True:
        return ("NO_DATA",)
    if not receiver_fresh or not isinstance(stats, dict):
        stats = {}
        output_fps = None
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
    if num(sensor) and sensor > 0 and num(enc) and 0 <= enc < sensor*.85:
        found.append("ENCODER")
    if num(enc) and enc > 0 and num(dec) and 0 < dec < enc*.85:
        busy = stats.get("decode_busy_percent")
        found.append("DECODE" if num(busy) and busy >= 85 else "TRANSPORT_OR_DECODE")
    if not receiver_fresh:
        found.append("NO_FRAME")
    lag = stats.get("relative_delay_ms")
    if num(lag) and lag >= 750:
        found.append("BACKLOG")
    expected_output = dec
    if num(dec) and num(output_target_fps) and output_target_fps > 0:
        expected_output = min(dec, output_target_fps)
    if num(expected_output) and expected_output > 0 and num(output_fps) and 0 <= output_fps < expected_output*.85:
        found.append("OUTPUT")
    if found:
        return tuple(found)
    if all(num(v) and v > 0 for v in (target,sensor,enc,dec,output_fps)):
        return ("OK",)
    return ("NO_DATA",)

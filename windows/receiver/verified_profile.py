"""Conservative local evidence for staging the last observed stable video mode."""
import hashlib
import json
import math
from pathlib import Path
from runtime_policy import save_json_atomic

FIELDS = ("resolution", "fps", "bitrate", "hevc")


def mode(config):
    if not isinstance(config, dict):
        return None
    r, f, b, h = (config.get(k) for k in FIELDS)
    if (r not in ("1920x1080", "1280x720", "640x480") or type(f) is not int or f not in (30,60)
            or type(b) is not int or b not in (2,4,6,8,12,16,20,25,30,40,50,60) or type(h) is not bool):
        return None
    return dict(zip(FIELDS, (r,f,b,h)))


def key_for(serial, config):
    camera = config.get("camera_id") if isinstance(config, dict) else None
    if not isinstance(serial, str) or not serial or not isinstance(camera, str) or not camera:
        return None
    return hashlib.sha256((serial + "\0" + camera).encode()).hexdigest()


def number(value, low, high):
    return type(value) in (int,float) and low <= value <= high and math.isfinite(value)


class VerifiedProfile:
    def __init__(self, path):
        self.path = Path(path)
        self.records = {}
        try:
            if self.path.stat().st_size <= 65536:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self.records = {k: mode(v) for k,v in list(raw.items())[-8:]
                                    if isinstance(k,str) and len(k)==64 and mode(v) is not None}
        except (OSError, ValueError):
            pass
        self.begin()

    def begin(self):
        self.saved = False
        self.attempted = False
        self.missing()

    def missing(self):
        self.signature = self.first = self.last = self.stamp = None
        self.count = 0

    def stage(self, serial, config):
        saved = self.records.get(key_for(serial, config), {})
        return {k:v for k,v in saved.items() if k in config}

    def observe(self, now, serial, snapshot, stats):
        if self.attempted:
            return False
        c = snapshot.get("config") if isinstance(snapshot,dict) else None
        d = snapshot.get("diagnostics") if isinstance(snapshot,dict) else None
        m, key = mode(c), key_for(serial,c)
        if not m or not key or not isinstance(d,dict):
            self.missing(); return False
        s = d.get("sensor_metrics")
        fps = m["fps"]
        frame = stats.get("last_frame_at")
        stamp = d.get("captured_at_ms")
        good = (d.get("streaming") is True and d.get("thermal_stopped") is False
                and d.get("power_limited") is False and number(d.get("thermal_level"),0,1)
                and isinstance(s,dict) and s.get("fresh") is True
                and number(s.get("fps"),fps*.95,fps*1.1)
                and number(d.get("encoder_fps"),fps*.95,fps*1.1)
                and number(stats.get("decode_fps"),fps*.95,fps*1.1)
                and number(stats.get("obs_video_fps"),fps*.95,fps*1.1)
                and number(stats.get("relative_delay_ms"),0,250)
                and number(d.get("active_mbps"),m["bitrate"]*.9,m["bitrate"]*1.1)
                and number(frame,max(0,now-2),now) and frame > 0
                and number(stamp,0,10**16))
        if not good:
            self.missing(); return False
        # Changes to exposure, focus, decoder, reconnect count, or any other
        # reported configuration break the evidence window.
        try:
            signature = (key, json.dumps(c, sort_keys=True, allow_nan=False),
                         stats.get("decoder_backend"), stats.get("reconnects"))
        except (ValueError, TypeError):
            self.missing(); return False
        if self.signature == signature and self.stamp is not None and stamp <= self.stamp:
            self.missing(); return False
        if self.signature != signature or self.last is None or not 0 < now-self.last <= 25:
            self.missing()
            self.signature, self.first = signature, now
        self.last, self.stamp = now, stamp
        self.count += 1
        if now-self.first < 120 or self.count < 9:
            return False
        records = dict(self.records)
        records.pop(key, None)
        records[key] = m
        records = dict(list(records.items())[-8:])
        self.attempted = True
        if records != self.records:
            try:
                save_json_atomic(self.path, records)
            except (OSError, ValueError):
                # No recurring disk retry in a session. Do not report success.
                return False
        self.records = records
        self.saved = True
        return True

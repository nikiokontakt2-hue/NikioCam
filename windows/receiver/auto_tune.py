"""Bounded, opt-in USB tuning. No camera START and no thermal override."""
import math

# v0.6.50 and v0.6.51 change APK metadata only; v0.6.49 has the same USB controls.
COMPATIBLE_PHONE_VERSIONS = frozenset(("0.6.49-nikio", "0.6.50-nikio", "0.6.51-nikio", "0.6.52-nikio", "0.6.53-nikio"))


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


class AutoTune:
    def __init__(self):
        self.enabled = False
        self.status = "AUTO wyłączone"
        self.reset()

    def reset(self):
        self.count = 0
        self.refreshes = 0
        self.live_changes = 0
        self.next_at = 0
        self.streak = 0
        self.signature = None
        self.last_sample = None
        self.last_decision_at = None

    def toggle(self, now):
        self.enabled = not self.enabled
        self.reset()
        self.next_at = now
        self.status = "AUTO: zbieram pomiary" if self.enabled else "AUTO wyłączone"

    def stop(self, reason):
        self.enabled = False
        self.status = reason
        self.streak = 0
        self.signature = None

    def missing(self):
        self.streak = 0
        self.signature = None

    def decide(self, snapshot, stats, now, *, dirty=False, receiver_fresh=True):
        if not self.enabled:
            return None
        d = snapshot.get("diagnostics", {})
        c = snapshot.get("config", {})
        if not isinstance(d, dict) or not isinstance(c, dict) or not c:
            self.missing()
            return None
        if d.get("version") not in COMPATIBLE_PHONE_VERSIONS:
            self.stop("AUTO: zaktualizuj APK")
            return None
        if not d.get("streaming"):
            self.stop("AUTO: kamera zatrzymana")
            return None
        if dirty:
            self.missing()
            self.status = "AUTO: oczekuję na zapis zmian"
            return None
        level = d.get("thermal_level")
        stamp = d.get("captured_at_ms")
        if not number(stamp) or stamp == self.last_sample:
            return None
        if self.last_sample is not None and stamp < self.last_sample:
            self.missing()
        self.last_sample = stamp
        if self.last_decision_at is not None and now-self.last_decision_at > 12:
            self.missing()
        self.last_decision_at = now
        if not receiver_fresh:
            self.missing()
            return None
        if not number(level) or level < 0 or level >= 4 or d.get("thermal_protection") is not True:
            self.missing()
            self.status = "AUTO: ochrona termiczna / brak danych"
            return None
        if now < self.next_at:
            return None
        if not number(d.get("uptime_s")) or d["uptime_s"] < 15:
            self.missing()
            return None
        lag = stats.get("relative_delay_ms")
        stalled = number(lag) and lag >= 750
        enc = d.get("encoder_fps")
        dec = stats.get("decode_fps")
        cpu = str(stats.get("decoder_backend", "")).startswith("CPU")
        busy = stats.get("decode_busy_percent")
        slow = number(enc) and number(dec) and enc >= 50 and 0 < dec < enc * .92
        pressure = cpu and (slow or (number(busy) and busy >= 85))
        patch = {}
        if level < 3 and self.count < 2:
            if c.get("no_preview") is False and d.get("local_preview_active") is not False:
                patch["no_preview"] = True
            # AMOLED already dims the display; preserve the user's manual brightness preference.
            if number(c.get("bitrate")) and c["bitrate"] > 20 and d.get("power_limited") is not True and level < 2:
                patch["bitrate"] = 20
            if c.get("hevc") is True and (pressure or stalled):
                patch["hevc"] = False
            s = d.get("sensor_metrics", {})
            if not isinstance(s, dict):
                s = {}
            if (d.get("native_samsung") is True and c.get("fps") == 60 and
                    c.get("manual") is False and c.get("fixed60") is False and
                    c.get("adaptive_ev") is False and s.get("fresh") is True and
                    number(s.get("fps")) and s["fps"] < 50 and
                    number(s.get("exposure_ms")) and s["exposure_ms"] > 18):
                patch["adaptive_ev"] = True
        if set(patch) == {"bitrate"}:
            action = ("live", patch) if self.live_changes < 1 else (("refresh", {}) if stalled and self.refreshes < 2 else None)
        else:
            action = ("apply", patch) if patch else (("refresh", {}) if stalled and self.refreshes < 2 else None)
        if action is None:
            self.missing()
            self.status = "AUTO: gorący telefon, bez restartu" if level >= 3 else "AUTO: obserwuję obraz"
            return None
        sig = (action[0], tuple(sorted(action[1].items())))
        if sig != self.signature:
            self.signature, self.streak = sig, 1
        else:
            self.streak += 1
        self.status = "AUTO: potwierdzam problem"
        if self.streak < 3:
            return None
        self.missing()
        self.next_at = now + 60
        if action[0] == "apply":
            self.count += 1
            self.status = "AUTO: zapis i restart kamery"
        elif action[0] == "live":
            self.live_changes += 1
            self.status = "AUTO: bitrate bez restartu"
        else:
            self.refreshes += 1
            self.status = "AUTO: odświeżam odbiornik"
        return action

from __future__ import annotations

from math import isfinite
from time import monotonic_ns


MAX_TIMESTAMP_NS = (1 << 64) - 1
VIDEO_TS_MEDIA = 1
VIDEO_TS_LOCAL = 2


def media_timestamp_ns(frame):
    """Exact rational PTS conversion; never wrap a negative value into uint64."""
    try:
        if frame.pts is None or frame.time_base is None or frame.time_base <= 0:
            return None
        value = frame.pts * frame.time_base * 1_000_000_000
        if value < 0 or value > MAX_TIMESTAMP_NS:
            return None
        return int(value)
    except Exception:
        return None


def audio_timestamp(frame):
    value = media_timestamp_ns(frame)
    return (monotonic_ns(), False) if value is None else (value, True)


def video_timestamp(frame):
    stamp, media = audio_timestamp(frame)
    return stamp, VIDEO_TS_MEDIA if media else VIDEO_TS_LOCAL


def frame_seconds(frame):
    """A diagnostic property failure must not interrupt media delivery."""
    try:
        return frame.time
    except Exception:
        return None


class AvTiming:
    """Decode-side relative timing only, not lip sync or end-to-end latency.

    Each track has its own first observed offset. Never compare raw RTP epochs.
    A discontinuity invalidates both baselines; no history grows with duration.
    Single decode-thread owner, snapshots are copied for the UI.
    """
    def __init__(self):
        self._tracks = {}
        self.discontinuities = 0
        self.invalid = 0

    def observe(self, kind, pts, now):
        if kind not in ('audio', 'video'):
            return
        try:
            valid = pts is not None and isfinite(pts) and isfinite(now) and isfinite(now - pts)
        except (TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            self.invalid += 1
            # New comparison must start from a fresh pair of baselines.
            self._tracks.clear()
            return
        previous = self._tracks.get(kind)
        if previous is not None:
            start_pts, start_now, last_pts, last_now, count = previous
            if now < last_now or now - last_now > 2.0 or pts < last_pts - 0.5 or pts > last_pts + 10.0:
                self.discontinuities += 1
                self._tracks.clear()
                previous = None
        if previous is None:
            self._tracks[kind] = [pts, now, pts, now, 1]
        else:
            previous[2] = pts
            previous[3] = now
            previous[4] = count + 1

    def snapshot(self, now):
        result = {'audio_drift_ms': None, 'video_drift_ms': None,
                  'audio_minus_video_drift_ms': None, 'comparable': False,
                  'discontinuities': self.discontinuities, 'invalid_samples': self.invalid}
        for kind, (start_pts, start_now, last_pts, last_now, count) in self._tracks.items():
            if count >= 2 and 0 <= now - last_now <= 2.0:
                drift = ((last_now - start_now) - (last_pts - start_pts)) * 1000.0
                if isfinite(drift):
                    result[kind + '_drift_ms'] = round(drift, 3)
        a, v = result['audio_drift_ms'], result['video_drift_ms']
        if a is not None and v is not None and abs(self._tracks['audio'][3] - self._tracks['video'][3]) <= 0.25:
            difference = a - v
            if isfinite(difference):
                result['audio_minus_video_drift_ms'] = round(difference, 3)
                result['comparable'] = True
        return result

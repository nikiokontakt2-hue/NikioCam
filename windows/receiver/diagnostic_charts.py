"""Bounded numeric observations and a standalone, offline F8 report."""
from collections import deque
import math
from html import escape

LIMIT = 120
RECEIVER_FIELDS = {"decode_fps": 1000, "obs_video_fps": 1000, "relative_delay_ms": 10**7}
PHONE_FIELDS = {"sensor_fps": (0, 1000), "encoder_fps": (0, 1000),
                "battery_percent": (0, 100), "battery_temp_c": (-40, 100),
                "thermal_level": (0, 6), "battery_current_ma": (-20000, 20000)}


def numeric(value, low, high):
    return value if type(value) in (int, float) and low <= value <= high and math.isfinite(value) else None


class TrendHistory:
    def __init__(self):
        self.receiver = deque(maxlen=LIMIT)
        self.phone = deque(maxlen=LIMIT)

    def add_receiver(self, elapsed, stats, fresh):
        point = {"s": round(elapsed, 2)}
        for key, high in RECEIVER_FIELDS.items():
            point[key] = numeric(stats.get(key), 0, high) if fresh else None
        self.receiver.append(point)

    def add_phone(self, elapsed, d):
        battery = d.get("battery")
        if not isinstance(battery, dict):
            battery = {}
        sensor = d.get("sensor_metrics")
        running = d.get("streaming") is True and d.get("thermal_stopped") is not True
        current = numeric(battery.get("average_ma"), -20000, 20000)
        if current is None:
            current = numeric(battery.get("current_ma"), -20000, 20000)
        values = {"sensor_fps": sensor.get("fps") if running and isinstance(sensor, dict) and sensor.get("fresh") is True else None,
                  "encoder_fps": d.get("encoder_fps") if running else None,
                  "battery_percent": battery.get("percent"), "battery_temp_c": battery.get("temp_c"),
                  "thermal_level": d.get("thermal_level"), "battery_current_ma": current}
        self.phone.append({"s": round(elapsed, 2), **{k: numeric(values[k], *bounds) for k, bounds in PHONE_FIELDS.items()}})

    def snapshot(self):
        return {"receiver": [dict(p) for p in self.receiver], "phone": [dict(p) for p in self.phone]}


def _chart(points, keys, title, bounds, gap):
    points = points[-LIMIT:]
    points = [p for p in points if isinstance(p, dict) and numeric(p.get("s"), 0, 10**9) is not None]
    if not points:
        return '<section><h2>' + escape(title) + '</h2><p>No observations.</p></section>'
    low, high = bounds
    vals = [numeric(p.get(k), low, high) for p in points for k in keys]
    vals = [v for v in vals if v is not None]
    if not vals:
        return '<section><h2>' + escape(title) + '</h2><p>No valid measurements.</p></section>'
    first, last = min(p['s'] for p in points), max(p['s'] for p in points)
    span = max(1, last-first)
    ymin, ymax = min(0, min(vals)), max(1, max(vals))
    colors = ('#63b3ed', '#f6ad55')
    shapes = []
    for k, color in zip(keys, colors):
        previous = None
        for p in points:
            v = numeric(p.get(k), low, high)
            if v is None:
                previous = None
                continue
            x = 44 + 540*(p['s']-first)/span
            y = 145 - 125*(v-ymin)/(ymax-ymin)
            if previous and 0 < p['s']-previous[0] <= gap:
                shapes.append(f'<line x1="{previous[1]:.2f}" y1="{previous[2]:.2f}" x2="{x:.2f}" y2="{y:.2f}" stroke="{color}" stroke-width="2"/>')
            shapes.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2" fill="{color}"/>')
            previous = (p['s'], x, y)
    legend = ' &nbsp; '.join(f'<span style="color:{c}">{escape(k)}</span>' for k,c in zip(keys, colors))
    return (f'<section><h2>{escape(title)}</h2><p>{legend}</p><svg viewBox="0 0 610 175" role="img" aria-label="{escape(title)}">'
            f'<path d="M44 20 V145 H584" fill="none" stroke="#8291a5"/><text x="4" y="24">{ymax:.1f}</text><text x="4" y="145">{ymin:.1f}</text>'
            f'<text x="44" y="165">{first:.0f}s</text><text x="584" y="165" text-anchor="end">{last:.0f}s</text>'
            + ''.join(shapes) + '</svg></section>')


def render_html(trends):
    """Only selected numeric series; no serial, URL, settings or scripts."""
    r, p = trends['receiver'], trends['phone']
    charts = [
        _chart(r, ('decode_fps', 'obs_video_fps'), 'Receiver / OBS FPS', (0,1000), 12),
        _chart(r, ('relative_delay_ms',), 'Relative backlog (ms, not end-to-end latency)', (0,10**7), 12),
        _chart(p, ('sensor_fps', 'encoder_fps'), 'Phone sensor / encoder FPS', (0,1000), 35),
        _chart(p, ('battery_percent',), 'Battery (%)', (0,100), 35),
        _chart(p, ('battery_temp_c',), 'Battery temperature (°C)', (-40,100), 35),
        _chart(p, ('thermal_level',), 'Android thermal level', (0,6), 35),
        _chart(p, ('battery_current_ma',), 'Net battery current (mA, not USB input power)', (-20000,20000), 35),
    ]
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>NikioCam F8 trends</title><style>body{background:#101722;color:#e5edf5;font:15px system-ui;margin:24px auto;max-width:1100px;padding:0 16px}'
            'main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr));gap:16px}section{background:#1b2635;padding:16px;border-radius:10px}'
            'h2{font-size:17px;margin:0}svg{width:100%;height:auto}svg text{fill:#d5dfea;font-size:11px}</style>'
            '<h1>NikioCam — F8 trends</h1><p>Recent observations only (up to 120 per source). Seconds since session start. Gaps mean missing or stale measurements, not zero. Not a continuous uptime or latency measurement.</p><main>'
            + ''.join(charts) + '</main><p>nikio.pl · TikTok @nikio1337 · YouTube @nikiogaming · tipply.pl/@nikio</p></html>')

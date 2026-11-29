"""Desktop camera draft. Never write settings before explicit Apply."""
PAGES = (
    ("Transmisja", ("resolution", "fps", "bitrate", "hevc", "auto_bitrate", "mic")),
    ("Ekspozycja", ("fixed60", "manual", "iso_index", "exposure_index", "ev", "adaptive_ev")),
    ("Obraz", ("wb_index", "zoom_index", "focus_index", "eis", "no_preview", "dim_screen")),
    ("Sprzęt", ("camera_id", "audio_input", "background")),
)
FIELDS = {
    "resolution": ("Rozdzielczość", ("1920x1080", "1280x720", "640x480")),
    "fps": ("FPS", (30, 60)),
    "bitrate": ("Mb/s", (2,4,6,8,12,16,20,25,30,40,50,60)),
    "hevc": ("H.265", (False, True)),
    "auto_bitrate": ("Auto bitrate", (False, True)),
    "mic": ("Mikrofon", (False, True)),
    "fixed60": ("Stałe 60 (test)", (False, True)),
    "manual": ("Ręczna eksp.", (False, True)),
    "iso_index": ("ISO", tuple(range(6))),
    "exposure_index": ("Czas eksp.", tuple(range(5))),
    "ev": ("EV", (-2,-1,0,1,2)),
    "adaptive_ev": ("Adapt. eksp.", (False, True)),
    "wb_index": ("Balans bieli", tuple(range(5))),
    "zoom_index": ("Zoom", tuple(range(4))),
    "focus_index": ("Ostrość", tuple(range(7))),
    "eis": ("EIS", (False, True)),
    "no_preview": ("Bez podglądu", (False, True)),
    "dim_screen": ("Przyciemnienie", (False, True)),
    "camera_id": ("Aparat", ()),
    "audio_input": ("Wejście audio", ()),
    "background": ("Tryb tła", (False, True)),
}
LABELS = {
    "iso_index": ("100","200","400","800","1600","3200"),
    "exposure_index": ("4 ms","8 ms","10 ms","12,5 ms","15 ms"),
    "wb_index": ("Auto","Dzień","Chmury","Żarowe","Świetlówka"),
    "zoom_index": ("1x","1,5x","2x","3x"),
    "focus_index": ("Auto","∞","2 m","1 m","50 cm","25 cm","12,5 cm"),
}
SAFE = {"resolution":"1920x1080","fps":60,"bitrate":20,"hevc":False,"auto_bitrate":False,
        "fixed60":False,"manual":False,"adaptive_ev":False,"ev":0,"wb_index":0,"zoom_index":0,"focus_index":0,"eis":False}


def cycle(key, value, capabilities=None):
    choices = FIELDS[key][1]
    if key in ("camera_id", "audio_input"):
        choices = tuple(item["value"] for item in (capabilities or {}).get(key, ()) if isinstance(item, dict) and isinstance(item.get("value"), str))
    if not choices:
        return value
    return choices[(choices.index(value)+1)%len(choices)] if value in choices else choices[0]


def label(key, value, capabilities=None):
    if key in ("camera_id", "audio_input"):
        for item in (capabilities or {}).get(key, ()):
            if isinstance(item, dict) and item.get("value") == value:
                return str(item.get("label", value))[:28]
        return "Niedostępne"
    if key in LABELS and type(value) is int and 0 <= value < len(LABELS[key]):
        return LABELS[key][value]
    return ("WŁ." if value else "WYŁ.") if type(value) is bool else str(value)


def changes(original, draft):
    patch = {k: v for k,v in draft.items() if k in FIELDS and k in original and v != original[k]}
    return patch, {k: original[k] for k in patch}


def camera_telemetry(snapshot):
    if not snapshot:
        return "Brak telemetrii"
    d = snapshot.get("diagnostics", {})
    if not isinstance(d, dict):
        return "Brak telemetrii"
    if not d.get("streaming"):
        previous = snapshot.get("last_session")
        legacy_critical = ("thermal_stopped" not in d and isinstance(previous, dict)
                           and previous.get("thermal_level") in (4, 5, 6))
        if d.get("thermal_stopped") is True:
            return "Telefon: STOP termiczny"
        if legacy_critical:
            return "Telefon: prawdopodobny STOP termiczny"
        return "Telefon: kamera zatrzymana"
    fps = d.get("encoder_fps")
    fps_label = f"{fps:g}" if type(fps) in (int, float) else "—"
    return f"Telefon: {fps_label} FPS • {d.get('active_mbps', '—')} Mb/s • term. {d.get('thermal_level', '—')}"


def sensor_telemetry(snapshot):
    d = (snapshot or {}).get("diagnostics", {})
    s = d.get("sensor_metrics", {}) if isinstance(d, dict) else {}
    if not isinstance(s, dict) or not s.get("fresh"):
        return "Matryca: brak aktualnego pomiaru"
    def num(key, precision=1):
        v = s.get(key)
        return f"{v:.{precision}f}" if type(v) in (int, float) else "—"
    return f"Matryca: {num('fps')} FPS • {num('exposure_ms')} ms • ISO {num('iso', 0)}"


def telemetry_sample(snapshot, utc, decode_fps, relative_delay_ms):
    d = (snapshot or {}).get("diagnostics", {})
    if not isinstance(d, dict):
        return None
    sensor = d.get("sensor_metrics", {})
    return {"utc": utc, "streaming": bool(d.get("streaming")),
            "encoder_fps": d.get("encoder_fps"), "active_mbps": d.get("active_mbps"),
            "thermal": d.get("thermal_level"), "sensor": sensor if isinstance(sensor, dict) else {},
            "battery": d.get("battery") if isinstance(d.get("battery"), dict) else {},
            "local_preview_active": d.get("local_preview_active"),
            "power_limited": d.get("power_limited"), "thermal_action": d.get("thermal_action"),
            "decode_fps": decode_fps, "relative_delay_ms": relative_delay_ms}


def undo_patch(before, actual, applied):
    """Only revert fields that were actually changed by the last acknowledged write."""
    return {k: before[k] for k, wanted in applied.items()
            if k in before and k in actual and actual[k] == wanted and before[k] != wanted}


def refresh_camera_draft(original, draft, current_serial, incoming_serial, config, explicit=False):
    """Seed from any valid snapshot; passive reads never overwrite same-device edits."""
    if not isinstance(config, dict) or not config or not incoming_serial:
        return False
    if explicit or not original or current_serial != incoming_serial:
        return True
    return not changes(original, draft)[0] and original != config


def camera_health_hint(snapshot, relative_delay_ms):
    """Advisory only: never change camera settings or restart the stream."""
    d = (snapshot or {}).get("diagnostics", {})
    if not isinstance(d, dict):
        d = {}
    level = d.get("thermal_level")
    thermal = ""
    if type(level) is int and level >= 4:
        thermal = "Temperatura krytyczna — schłodź telefon."
    elif type(level) is int and level == 3:
        thermal = "Gorący telefon — wyłącz podgląd, schłodź."
    elif d.get("thermal_stopped") is True:
        thermal = "STOP termiczny — uruchom ręcznie po schłodzeniu."
    lag = ""
    if type(relative_delay_ms) in (int, float) and relative_delay_ms >= 750:
        lag = f"Narastanie lagów: {relative_delay_ms:.0f} ms • sprawdź GPU/H.264"
    return thermal, lag


def field_text(key, draft, capabilities=None):
    return FIELDS[key][0] + ": " + (label(key, draft[key], capabilities) if key in draft else "Odczytaj")


def edit_field(key, draft, capabilities=None):
    if key not in FIELDS or key not in draft:
        return False
    value = cycle(key, draft[key], capabilities)
    if value == draft[key]:
        return False
    draft[key] = value
    return True


def tripod_black_ready(snapshot):
    d = (snapshot or {}).get("diagnostics", {})
    return (isinstance(d, dict) and d.get("streaming") is True and
            d.get("black_screen") is False and d.get("thermal_stopped") is not True and
            type(d.get("thermal_level")) is int and 0 <= d["thermal_level"] < 4 and
            type(d.get("encoder_fps")) in (int, float) and d["encoder_fps"] > 0)

def battery_labels(snapshot):
    """Current is battery net current, not negotiated USB input current."""
    d = (snapshot or {}).get("diagnostics", {})
    b = d.get("battery", {}) if isinstance(d, dict) else {}
    if not isinstance(b, dict) or not b:
        return "Bateria: brak danych", ""
    def fmt(key, suffix, digits=0):
        v = b.get(key)
        return f"{v:.{digits}f}{suffix}" if type(v) in (int, float) else "—"
    source = {0:"bez zasilania", 1:"AC", 2:"USB", 4:"bezprz.", 8:"dock"}.get(b.get("plugged"), "zasilanie ?")
    current = b.get("average_ma")
    if type(current) not in (int, float):
        current = b.get("current_ma")
    net = f"{current:+.0f} mA netto" if type(current) in (int, float) else "prąd —"
    line = f"Bateria: {fmt('percent','%')} • {fmt('temp_c','°C',1)} • {source}"
    plugged = type(b.get("plugged")) is int and b["plugged"] > 0
    if plugged and type(current) in (int, float) and current < -100:
        hint = f"{net} • bateria oddaje energię"
    elif plugged and b.get("status") == 4:
        hint = f"{net} • ładowanie wstrzymane"
    else:
        hint = net + (" • ładowanie" if b.get("charging") is True else "")
    if d.get("power_limited") is True:
        hint = "Limit energii 12 Mb/s • " + net
    return line, hint

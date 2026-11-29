"""Layout and presentation helpers; no graphical dependencies."""
from urllib.parse import urlsplit

MIN_WIDTH = 780
MIN_HEIGHT = 740
SIDEBAR = 420
TABS = ("connection", "usb", "camera", "settings", "diagnostics", "about")


def preview_bounds(width, height, controls):
    left = SIDEBAR + 12 if controls else 0
    return left, 0, max(1, width - left), max(1, height)


def connection_state(active, stopping, closing, last_age):
    if closing:
        return "ZAMYKANIE", "neutral"
    if stopping:
        return "ROZŁĄCZANIE", "neutral"
    if not active:
        return "ROZŁĄCZONO", "neutral"
    if last_age is None or last_age >= 2:
        return "OCZEKIWANIE", "warning"
    return "OBRAZ NA ŻYWO", "success"


def display_address(value, editing=False):
    if editing:
        return value
    try:
        if "@" in value:
            parts = urlsplit(value)
            if parts.netloc and "@" in parts.netloc:
                return value.replace(parts.netloc, "***@" + parts.netloc.rsplit("@", 1)[1], 1)
            return "***@" + value.rsplit("@", 1)[1]
    except ValueError:
        return "Nieprawidłowy adres"
    return value


def clean_address(value):
    return "".join(ch for ch in value if ord(ch) >= 32 and ord(ch) != 127)[:2048]

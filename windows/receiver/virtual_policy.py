"""Virtual camera format policy, independent of Windows drivers."""
MODES = ("bridge", "obs", "unitycapture")
PROFILES = ((1920, 1080, 60), (1920, 1080, 30), (1280, 720, 60), (1280, 720, 30),
            (1080, 1920, 60), (1080, 1920, 30), (720, 1280, 60), (720, 1280, 30))


def fit_even(sw, sh, dw, dh):
    if min(sw, sh, dw, dh) <= 0 or dw % 2 or dh % 2:
        raise ValueError("Invalid canvas")
    scale = min(dw / sw, dh / sh)
    w = min(dw, max(2, int(sw * scale) // 2 * 2))
    h = min(dh, max(2, int(sh * scale) // 2 * 2))
    return (dw - w) // 4 * 2, (dh - h) // 4 * 2, w, h


class FramePacer:
    """Cap fresh frames without manufacturing duplicate frames or catch-up bursts."""
    def __init__(self, fps):
        self.period = 1 / fps
        self.next_due = None

    def accept(self, now):
        if self.next_due is None or now >= self.next_due + self.period:
            self.next_due = now + self.period
            return True
        if now + self.period * 0.10 < self.next_due:
            return False
        self.next_due += self.period
        return True

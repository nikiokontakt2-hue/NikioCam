"""Pack a fixed I420 canvas with validated padded planes, reusing pixel storage."""
from virtual_policy import fit_even


def pack_canvas(frame, dw, dh, canvas, previous_geometry):
    import numpy as np
    x, y, w, h = fit_even(frame.width, frame.height, dw, dh)
    if (w, h) == (frame.width, frame.height) and getattr(getattr(frame, "format", None), "name", "") == "yuv420p":
        yuv = frame
    else:
        yuv = frame.reformat(width=w, height=h, format="yuv420p")
    if len(yuv.planes) < 3:
        raise ValueError("Missing I420 planes")
    # Validate all three views before touching the reusable canvas. No pixel copy.
    sources = []
    for i in range(3):
        plane = yuv.planes[i]
        div = 1 if i == 0 else 2
        pw, ph = w // div, h // div
        stride = int(plane.line_size)
        src = memoryview(plane).cast("B")
        if stride < pw or src.nbytes < (ph - 1) * stride + pw:
            raise ValueError("Invalid I420 plane size")
        sources.append(np.ndarray((ph, pw), dtype=np.uint8, buffer=src, strides=(stride, 1)))
    geometry = (x, y, w, h)
    if canvas is None:
        canvas = np.empty(dw * dh * 3 // 2, dtype=np.uint8)
        previous_geometry = None
    if previous_geometry != geometry:
        canvas[:dw * dh].fill(16)
        canvas[dw * dh:].fill(128)
    offset = 0
    for i, src in enumerate(sources):
        div = 1 if i == 0 else 2
        stride, rows = dw // div, dh // div
        pw, ph = w // div, h // div
        dest = canvas[offset:offset + stride * rows].reshape(rows, stride)
        dest[y // div:y // div + ph, x // div:x // div + pw] = src
        offset += stride * rows
    return canvas, geometry

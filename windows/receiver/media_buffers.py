"""Validated media buffer copies without intermediate full-plane allocations."""


def plane_view(plane):
    try:
        return memoryview(plane).cast("B")
    except TypeError:
        return memoryview(bytes(plane))


def copy_plane_region(dest, offset, plane, x, y, width, height):
    """Copy visible rows to a tightly packed destination, including padded sources."""
    src = plane_view(plane)
    dst = memoryview(dest).cast("B")
    stride = int(getattr(plane, "line_size", width) or width)
    if min(x, y, offset) < 0 or width <= 0 or height <= 0 or stride < x + width:
        raise ValueError("Invalid plane geometry")
    start = y * stride + x
    size = width * height
    end = start + (height - 1) * stride + width
    if end > src.nbytes or offset + size > dst.nbytes:
        raise ValueError("Plane buffer too short")
    if stride == width:
        dst[offset:offset + size] = src[start:start + size]
    else:
        # NumPy is already a receiver dependency. Strided views allocate no pixel
        # buffers; the native copy loop avoids per-row Python slice assignments.
        import numpy as np
        source = np.ndarray((height, width), dtype=np.uint8, buffer=src,
                            offset=start, strides=(stride, 1))
        target = np.ndarray((height, width), dtype=np.uint8, buffer=dst, offset=offset)
        np.copyto(target, source)
    return size


def pcm_bytes(plane, size):
    """One owned copy of valid packed PCM; never include allocator padding."""
    src = plane_view(plane)
    if size < 0 or size > src.nbytes:
        raise ValueError("Invalid PCM buffer size")
    return src[:size].tobytes()

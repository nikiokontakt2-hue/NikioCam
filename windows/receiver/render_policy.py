"""Scheduling and settings helpers; no GUI or decoder dependencies."""
from __future__ import annotations


def update_interval(*, active: bool, preview: bool, hidden: bool, eco: bool, closing: bool) -> float:
    if closing:
        return 0.05
    if not active or not preview or hidden:
        return 0.1
    return 1 / (60 if eco else 120)


def saved_bool(data: dict, key: str, default: bool) -> bool:
    value = data.get(key)
    return value if isinstance(value, bool) else default


def saved_threads(data: dict) -> int:
    value = data.get("decoder_threads")
    return value if type(value) is int and value in (1, 2, 4) else 2


def saved_url(data: dict, default: str) -> str:
    value = data.get("url")
    return value if isinstance(value, str) and 0 < len(value) <= 2048 else default


def gpu_retry_on_cpu(stage: str) -> bool:
    return stage in ("gpu_setup", "decode")

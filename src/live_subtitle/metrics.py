"""Thread-safe runtime metrics for the live subtitle pipelines.

Pipeline threads write counters/timings here; the GUI reads a snapshot from
its existing 0.5 s poll.  Nothing here blocks, allocates noticeably in the
hot path, or starts another thread.  A failed memory probe never affects the
pipeline: it returns ``0.0`` instead of raising.
"""

from __future__ import annotations

import math
import os
import sys
import threading
import time
from collections import Counter, deque
from typing import Any

# Only the last N samples are shown, so an old slow sentence cannot skew the
# average forever.
SAMPLE_WINDOW = 40


def _new_samples() -> dict[str, deque[float]]:
    return {}


_samples: dict[str, deque[float]] = _new_samples()
_counts: Counter[str] = Counter()
_drops: Counter[str] = Counter()
_gauges: dict[str, float] = {}
_errors: Counter[str] = Counter()
_started = time.monotonic()
_level = 0.0
_noise = 0.0
_level_lock = threading.Lock()

DROP_LABELS = {
    "tts_queue_full": "TTS queue",
    "pipeline_queue_full": "translate queue",
    "speaker_backlog": "speaker backlog",
    "web_subscriber_full": "browser queue",
    "browser_backlog": "browser backlog",
    "no_voice": "no-voice discard",
    "loop_guard": "loop guard",
}
GAUGE_LABELS = {
    "tts_queue": "TTS queue",
    "translate_queue": "translate queue",
    "speaker_backlog": "speaker backlog",
    "browser_queue": "browser queue",
    "capture_queue": "capture queue",
}
ERROR_LABELS = {"asr": "ASR", "translate": "translate", "tts": "TTS", "stream": "stream"}


def reset() -> None:
    """Forget previous session data (called when a new GUI session starts)."""
    global _level, _noise, _started
    with _level_lock:
        _samples.clear()
        _counts.clear()
        _drops.clear()
        _gauges.clear()
        _errors.clear()
        _started = time.monotonic()
        _level = 0.0
        _noise = 0.0


def record_stage(stage: str, seconds: float) -> None:
    """Record the duration of one ASR / translation / TTS operation."""
    if not stage or not math.isfinite(seconds) or seconds < 0.0:
        return
    with _level_lock:
        _samples.setdefault(stage, deque(maxlen=SAMPLE_WINDOW)).append(float(seconds))
        _counts[stage] += 1


def count_drop(reason: str, amount: int = 1) -> None:
    """Count a discarded sentence/chunk and why it was discarded."""
    if not reason or amount <= 0:
        return
    with _level_lock:
        _drops[reason] += int(amount)


def set_gauge(name: str, value: float) -> None:
    """Set a current-depth gauge (queue length, backlog seconds, ...)."""
    if not name or not math.isfinite(value) or value < 0.0:
        return
    with _level_lock:
        _gauges[name] = float(value)


def count_error(stage: str) -> None:
    """Count a handled pipeline exception so it is visible in the GUI."""
    if not stage:
        return
    with _level_lock:
        _errors[stage] += 1


def set_audio_level(rms: float, noise_floor: float | None = None) -> None:
    """Set the smoothed input level and VAD noise floor (both 0..1)."""
    global _level, _noise
    if not math.isfinite(rms) or rms < 0.0:
        return
    with _level_lock:
        _level = 0.8 * _level + 0.2 * float(rms)
        if noise_floor is not None and math.isfinite(noise_floor):
            _noise = 0.98 * _noise + 0.02 * float(max(0.0, noise_floor))


def _rss_mb() -> tuple[float, float]:
    """Return (current RSS MB, peak RSS MB) for this process when available."""
    current = 0.0
    peak = 0.0
    try:
        if sys.platform == "darwin":
            import ctypes
            import ctypes.util

            class _TaskInfo(ctypes.Structure):
                _fields_ = [
                    ("virtual_size", ctypes.c_uint64),
                    ("resident_size", ctypes.c_uint64),
                    ("resident_size_max", ctypes.c_uint64),
                    ("user_sec", ctypes.c_int32),
                    ("user_usec", ctypes.c_int32),
                    ("system_sec", ctypes.c_int32),
                    ("system_usec", ctypes.c_int32),
                    ("policy", ctypes.c_int32),
                    ("suspend_count", ctypes.c_int32),
                ]

            library = ctypes.CDLL(ctypes.util.find_library("System"))
            info = _TaskInfo()
            count = ctypes.c_uint32(12)
            if library.task_info(
                library.mach_task_self(), 20, ctypes.byref(info), ctypes.byref(count)
            ) == 0:
                current = info.resident_size / 1048576.0
                peak = info.resident_size_max / 1048576.0
        elif sys.platform.startswith("linux"):
            with open("/proc/self/statm", encoding="ascii") as handle:
                pages = int(handle.read().split()[1])
            current = pages * os.sysconf("SC_PAGE_SIZE") / 1048576.0
    except Exception:
        pass
    if peak <= 0.0:
        try:
            import resource

            value = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            peak = value / 1048576.0 if sys.platform == "darwin" else value / 1024.0
        except Exception:
            pass
    peak = max(peak, current)
    return current, peak


def snapshot() -> dict[str, Any]:
    """Return a point-in-time copy for the GUI."""
    with _level_lock:
        stages = {}
        for stage, values in _samples.items():
            ordered = sorted(values)
            p95 = ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)] if ordered else 0.0
            stages[stage] = {
                "count": _counts.get(stage, 0),
                "last": values[-1] if values else 0.0,
                "avg": sum(values) / len(values) if values else 0.0,
                "max": max(values) if values else 0.0,
                "p95": p95,
            }
        drops = dict(_drops)
        gauges = dict(_gauges)
        errors = dict(_errors)
        level, noise = _level, _noise
        uptime = time.monotonic() - _started
    rss, peak = _rss_mb()
    return {
        "stages": stages,
        "drops": drops,
        "gauges": gauges,
        "errors": errors,
        "uptime_sec": max(0.0, uptime),
        "level": level,
        "noise": noise,
        "rss_mb": rss,
        "peak_mb": peak,
    }


def _ms(seconds: float) -> str:
    return f"{seconds * 1000:.0f}"


def format_text() -> str:
    """Compact multi-line diagnostics text for the Gradio status box."""
    data = snapshot()
    stages = data["stages"]
    if stages:
        timing = " · ".join(
            f"{stage.upper()} {_ms(item['last'])}/{_ms(item['avg'])} ms"
            for stage, item in stages.items()
        )
    else:
        timing = "Stage latency — (no data yet)"
    drops = data["drops"]
    if drops:
        drop_text = " · ".join(
            f"{DROP_LABELS.get(reason, reason)} {count}"
            for reason, count in sorted(drops.items())
        )
    else:
        drop_text = "0"
    memory = data["rss_mb"]
    peak = data["peak_mb"]
    memory_text = (
        f"{memory / 1024:.2f} GB / max {peak / 1024:.2f} GB" if memory else "n/a"
    )
    return (
        f"Latency (last/avg): {timing}\n"
        f"Dropped: {drop_text}\n"
        f"Input RMS {data['level']:.4f} · noise floor {data['noise']:.4f}\n"
        f"Memory RSS {memory_text}"
    )


def format_advanced_text() -> str:
    """Optional deeper diagnostics, shown only when the GUI switch is on."""
    data = snapshot()
    stages = data["stages"]
    timing = " · ".join(
        f"{stage.upper()} p95 {_ms(item['p95'])} ms"
        for stage, item in stages.items()
    ) or "no data yet"
    queues = data["gauges"]
    queue_text = " · ".join(
        f"{GAUGE_LABELS.get(name, name)} {value:.1f}"
        for name, value in sorted(queues.items())
    ) or "—"
    errors = data["errors"]
    error_text = " · ".join(
        f"{ERROR_LABELS.get(stage, stage)} {count}"
        for stage, count in sorted(errors.items())
    ) or "0"
    ops = " · ".join(
        f"{stage} {item['count']}" for stage, item in sorted(stages.items())
    ) or "0"
    return (
        f"Latency p95: {timing}\n"
        f"Queue depth: {queue_text}\n"
        f"Errors: {error_text}\n"
        f"Uptime {data['uptime_sec']:.0f} s · operations: {ops}"
    )

"""Prometheus metrics definitions for Viewer-Centric Playback QoE Analytics."""
from __future__ import annotations

from typing import Optional

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

# ---------------------------------------------------------------------------
# 1. Startup Latency & Failures
# ---------------------------------------------------------------------------

QOE_STARTUP_DURATION = Histogram(
    "qoe_startup_duration_seconds",
    "Viewer time to first frame (startup latency) in seconds",
    ["stream_id", "device_type"],
    buckets=[0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 15.0],
)

QOE_STARTUP_ATTEMPTS_TOTAL = Counter(
    "qoe_startup_attempts_total",
    "Total playback startup attempts",
    ["stream_id", "status"],  # success, failure
)

# ---------------------------------------------------------------------------
# 2. Buffering & Stalls
# ---------------------------------------------------------------------------

QOE_BUFFERING_EVENTS_TOTAL = Counter(
    "qoe_buffering_events_total",
    "Total viewer stall/buffering events",
    ["stream_id", "device_type"],
)

QOE_BUFFERING_DURATION = Histogram(
    "qoe_buffering_duration_seconds",
    "Duration of individual viewer stall/buffering events in seconds",
    ["stream_id"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 15.0, 30.0],
)

QOE_TOTAL_BUFFER_DURATION = Counter(
    "qoe_total_buffer_duration_seconds_total",
    "Total cumulative buffering duration across viewers in seconds",
    ["stream_id"],
)

QOE_REBUFFERING_RATIO = Gauge(
    "qoe_rebuffering_ratio",
    "Viewer rebuffering ratio (buffering_time / (play_time + buffering_time))",
    ["stream_id"],
)

# ---------------------------------------------------------------------------
# 3. Playback Errors
# ---------------------------------------------------------------------------

QOE_PLAYBACK_ERRORS_TOTAL = Counter(
    "qoe_playback_errors_total",
    "Total client playback errors encountered by viewers",
    ["stream_id", "error_type", "fatal"],  # fatal: "true" | "false"
)

# ---------------------------------------------------------------------------
# 4. Bitrate & Quality
# ---------------------------------------------------------------------------

QOE_PLAYBACK_BITRATE = Gauge(
    "qoe_playback_bitrate_bits_per_second",
    "Current active playback rendition bitrate in bps",
    ["stream_id", "resolution"],
)

QOE_BITRATE_SWITCHES_TOTAL = Counter(
    "qoe_bitrate_switches_total",
    "Total adaptive bitrate switches during playback",
    ["stream_id", "direction"],  # up, down
)

# ---------------------------------------------------------------------------
# 5. Watch Duration, Completion & Abandonment
# ---------------------------------------------------------------------------

QOE_WATCH_DURATION = Counter(
    "qoe_watch_duration_seconds_total",
    "Total cumulative video playback watch time in seconds",
    ["stream_id"],
)

QOE_VIDEO_COMPLETION_TOTAL = Counter(
    "qoe_video_completion_total",
    "Total video playback completions",
    ["stream_id"],
)

QOE_SESSION_ENDS_TOTAL = Counter(
    "qoe_session_ends_total",
    "Total viewer playback sessions ended",
    ["stream_id", "reason"],  # completed, abandoned, error, user_closed
)

QOE_SEEK_EVENTS_TOTAL = Counter(
    "qoe_seek_events_total",
    "Total user seek operations",
    ["stream_id"],
)

QOE_SEEK_DURATION = Histogram(
    "qoe_seek_duration_seconds",
    "Seek recovery latency in seconds",
    ["stream_id"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0],
)

# ---------------------------------------------------------------------------
# 6. Concurrent Viewers & Active Sessions
# ---------------------------------------------------------------------------

QOE_CONCURRENT_VIEWERS = Gauge(
    "qoe_concurrent_viewers",
    "Number of currently active concurrent viewers playing or buffering",
    ["stream_id"],
)

QOE_SESSION_STARTS_TOTAL = Counter(
    "qoe_session_starts_total",
    "Total viewer playback sessions started",
    ["stream_id", "device_type"],
)

# ---------------------------------------------------------------------------
# 7. Device, Browser & Network Breakdown
# ---------------------------------------------------------------------------

QOE_VIEWER_DEVICES_TOTAL = Counter(
    "qoe_viewer_devices_total",
    "Total playback sessions broken down by device, browser, and network type",
    ["device_type", "browser", "network_type"],
)

QOE_ACTIVE_DEVICES = Gauge(
    "qoe_active_devices",
    "Active viewer playback sessions by device, browser, and network type",
    ["device_type", "browser", "network_type"],
)


# ---------------------------------------------------------------------------
# Metric Update Helper Functions
# ---------------------------------------------------------------------------


def record_qoe_session_start(
    stream_id: str,
    device_type: str = "desktop",
    browser: str = "Chrome",
    network_type: str = "unknown",
) -> None:
    QOE_SESSION_STARTS_TOTAL.labels(stream_id=stream_id, device_type=device_type).inc()
    QOE_VIEWER_DEVICES_TOTAL.labels(
        device_type=device_type, browser=browser, network_type=network_type
    ).inc()
    QOE_ACTIVE_DEVICES.labels(
        device_type=device_type, browser=browser, network_type=network_type
    ).inc()


def record_qoe_session_end(
    stream_id: str,
    reason: str,
    device_type: str = "desktop",
    browser: str = "Chrome",
    network_type: str = "unknown",
) -> None:
    clean_reason = (
        reason if reason in {"completed", "abandoned", "error", "user_closed"} else "other"
    )
    QOE_SESSION_ENDS_TOTAL.labels(stream_id=stream_id, reason=clean_reason).inc()
    try:
        QOE_ACTIVE_DEVICES.labels(
            device_type=device_type, browser=browser, network_type=network_type
        ).dec()
    except (KeyError, ValueError):
        pass


def set_qoe_concurrent_viewers(stream_id: str, count: int) -> None:
    QOE_CONCURRENT_VIEWERS.labels(stream_id=stream_id).set(max(0, count))


def record_qoe_startup(
    stream_id: str,
    duration: float,
    device_type: str = "desktop",
    success: bool = True,
) -> None:
    status = "success" if success else "failure"
    QOE_STARTUP_ATTEMPTS_TOTAL.labels(stream_id=stream_id, status=status).inc()
    if success and duration >= 0:
        QOE_STARTUP_DURATION.labels(stream_id=stream_id, device_type=device_type).observe(duration)


def record_qoe_buffering(
    stream_id: str,
    duration: float,
    device_type: str = "desktop",
) -> None:
    QOE_BUFFERING_EVENTS_TOTAL.labels(stream_id=stream_id, device_type=device_type).inc()
    if duration > 0:
        QOE_BUFFERING_DURATION.labels(stream_id=stream_id).observe(duration)
        QOE_TOTAL_BUFFER_DURATION.labels(stream_id=stream_id).inc(duration)


def record_qoe_heartbeat(
    stream_id: str,
    watch_increment: float,
    rebuffering_ratio: float,
    bitrate: Optional[int] = None,
    resolution: Optional[str] = None,
) -> None:
    if watch_increment > 0:
        QOE_WATCH_DURATION.labels(stream_id=stream_id).inc(watch_increment)
    QOE_REBUFFERING_RATIO.labels(stream_id=stream_id).set(max(0.0, min(1.0, rebuffering_ratio)))
    if bitrate is not None and bitrate > 0:
        res_label = resolution or "auto"
        QOE_PLAYBACK_BITRATE.labels(stream_id=stream_id, resolution=res_label).set(bitrate)


def record_qoe_bitrate_switch(
    stream_id: str,
    direction: str,
    bitrate: int,
    resolution: Optional[str] = None,
) -> None:
    dir_label = "up" if direction.lower() == "up" else "down"
    QOE_BITRATE_SWITCHES_TOTAL.labels(stream_id=stream_id, direction=dir_label).inc()
    res_label = resolution or "auto"
    if bitrate > 0:
        QOE_PLAYBACK_BITRATE.labels(stream_id=stream_id, resolution=res_label).set(bitrate)


def record_qoe_seek(stream_id: str, duration: float) -> None:
    QOE_SEEK_EVENTS_TOTAL.labels(stream_id=stream_id).inc()
    if duration > 0:
        QOE_SEEK_DURATION.labels(stream_id=stream_id).observe(duration)


def record_qoe_completion(stream_id: str) -> None:
    QOE_VIDEO_COMPLETION_TOTAL.labels(stream_id=stream_id).inc()


def record_qoe_error(
    stream_id: str,
    error_type: str,
    fatal: bool = False,
) -> None:
    # Normalize error type to bounded categories
    norm_type = "other"
    low = error_type.lower()
    if "network" in low or "timeout" in low:
        norm_type = "networkError"
    elif "media" in low or "decode" in low:
        norm_type = "mediaError"
    elif "mux" in low:
        norm_type = "muxError"
    elif "key" in low or "decrypt" in low:
        norm_type = "keySystemError"

    fatal_str = "true" if fatal else "false"
    QOE_PLAYBACK_ERRORS_TOTAL.labels(
        stream_id=stream_id, error_type=norm_type, fatal=fatal_str
    ).inc()


def get_metrics_output() -> tuple[bytes, str]:
    """Return (bytes, content_type) for the /metrics endpoint."""
    from app.metrics.system import update_server_metrics

    update_server_metrics()
    return generate_latest(), CONTENT_TYPE_LATEST

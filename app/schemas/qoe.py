"""Pydantic schemas for Viewer-Centric Playback QoE Analytics."""
from __future__ import annotations

import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class QoESessionStartRequest(BaseModel):
    session_id: str
    stream_id: str
    user_id: Optional[str] = None
    device_type: str = "desktop"  # desktop, mobile, tablet, tv
    browser: str = "Chrome"  # Chrome, Safari, Firefox, Edge, Other
    network_type: str = "unknown"  # 4g, 3g, 2g, wifi, ethernet, unknown
    player_name: str = "hls.js"
    player_version: Optional[str] = None
    user_agent: Optional[str] = None
    timestamp: float = Field(default_factory=time.time)

    @field_validator("session_id", "stream_id")
    @classmethod
    def not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Field must not be empty")
        return v

    @field_validator("device_type")
    @classmethod
    def clean_device(cls, v: str) -> str:
        allowed = {"desktop", "mobile", "tablet", "tv"}
        v_low = v.strip().lower()
        return v_low if v_low in allowed else "desktop"


class QoEEventRequest(BaseModel):
    session_id: str
    stream_id: str
    event_type: str  # startup, startup_failure, buffer_start, buffer_end, seek_start, seek_end, quality_change, error, completion
    timestamp: float = Field(default_factory=time.time)
    playhead_time: float = 0.0
    duration: Optional[float] = None  # seconds (startup latency, stall duration, seek latency)
    bitrate: Optional[int] = None  # bps
    resolution: Optional[str] = None  # e.g. "1080p", "720p"
    direction: Optional[str] = None  # up, down (for quality_change)
    error_type: Optional[str] = None  # networkError, mediaError, etc.
    error_message: Optional[str] = None
    fatal: bool = False
    device_type: Optional[str] = None
    browser: Optional[str] = None
    network_type: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

    @field_validator("event_type")
    @classmethod
    def valid_event(cls, v: str) -> str:
        allowed = {
            "startup",
            "startup_failure",
            "buffer_start",
            "buffer_end",
            "seek_start",
            "seek_end",
            "quality_change",
            "error",
            "completion",
            "pause",
            "resume",
        }
        v = v.strip().lower()
        if v not in allowed:
            raise ValueError(f"event_type must be one of {allowed}")
        return v


class QoEHeartbeatRequest(BaseModel):
    session_id: str
    stream_id: str
    timestamp: float = Field(default_factory=time.time)
    playhead_time: float = 0.0
    watch_time: float = 0.0  # cumulative active seconds played
    buffering_duration: float = 0.0  # cumulative buffering seconds
    buffering_count: int = 0  # total stalls encountered
    rebuffering_ratio: float = 0.0  # buffering_duration / (watch_time + buffering_duration)
    current_bitrate: Optional[int] = None
    current_resolution: Optional[str] = None
    device_type: Optional[str] = None
    browser: Optional[str] = None
    network_type: Optional[str] = None
    dropped_frames: Optional[int] = 0

    @field_validator("rebuffering_ratio")
    @classmethod
    def validate_ratio(cls, v: float) -> float:
        return max(0.0, min(1.0, float(v)))


class QoESessionEndRequest(BaseModel):
    session_id: str
    stream_id: str
    reason: str = "completed"  # completed, abandoned, error, user_closed
    total_watch_time: float = 0.0
    total_buffering_time: float = 0.0
    completion_percentage: float = 0.0
    timestamp: float = Field(default_factory=time.time)


class QoEStatusResponse(BaseModel):
    status: str = "ok"
    message: Optional[str] = None


class QoESessionSummarySchema(BaseModel):
    session_id: str
    stream_id: str
    device_type: str
    browser: str
    network_type: str
    started_at: datetime
    last_heartbeat: datetime
    startup_time_seconds: Optional[float] = None
    startup_success: bool = True
    watch_time_seconds: float = 0.0
    buffering_time_seconds: float = 0.0
    buffering_count: int = 0
    rebuffering_ratio: float = 0.0
    seek_count: int = 0
    current_bitrate: Optional[int] = None
    current_resolution: Optional[str] = None
    fatal_error: bool = False
    error_count: int = 0
    completed: bool = False
    ended: bool = False
    end_reason: Optional[str] = None
    events_count: int = 0

    model_config = {"from_attributes": True}


class QoEAggregateSummarySchema(BaseModel):
    active_sessions: int
    total_sessions_tracked: int
    avg_startup_time_seconds: Optional[float] = None
    startup_failure_rate: float = 0.0
    avg_rebuffering_ratio: float = 0.0
    total_watch_time_seconds: float = 0.0
    total_playback_errors: int = 0
    total_fatal_errors: int = 0
    total_completions: int = 0
    abandonment_rate: float = 0.0
    device_breakdown: Dict[str, int] = Field(default_factory=dict)
    browser_breakdown: Dict[str, int] = Field(default_factory=dict)
    network_breakdown: Dict[str, int] = Field(default_factory=dict)


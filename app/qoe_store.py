"""In-memory QoE session tracking and metrics aggregation."""
from __future__ import annotations

import threading
from collections import Counter as PyCounter, deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional

from app.core.logging import get_logger
from app.metrics import prometheus as prom
from app.schemas.qoe import (
    QoEAggregateSummarySchema,
    QoEEventRequest,
    QoEHeartbeatRequest,
    QoESessionEndRequest,
    QoESessionStartRequest,
    QoESessionSummarySchema,
)

logger = get_logger(__name__)


class QoESession:
    """Represents a single viewer's video playback session."""

    def __init__(
        self,
        session_id: str,
        stream_id: str,
        user_id: Optional[str] = None,
        device_type: str = "desktop",
        browser: str = "Chrome",
        network_type: str = "unknown",
        player_name: str = "hls.js",
        player_version: Optional[str] = None,
        user_agent: Optional[str] = None,
        started_at: Optional[datetime] = None,
    ) -> None:
        self.session_id = session_id
        self.stream_id = stream_id
        self.user_id = user_id
        self.device_type = device_type
        self.browser = browser
        self.network_type = network_type
        self.player_name = player_name
        self.player_version = player_version
        self.user_agent = user_agent
        self.started_at = started_at or datetime.now(timezone.utc)
        self.last_heartbeat = self.started_at

        # QoE metrics state
        self.startup_time_seconds: Optional[float] = None
        self.startup_success: bool = True
        self.watch_time_seconds: float = 0.0
        self.buffering_time_seconds: float = 0.0
        self.buffering_count: int = 0
        self.rebuffering_ratio: float = 0.0
        self.seek_count: int = 0
        self.current_bitrate: Optional[int] = None
        self.current_resolution: Optional[str] = None
        self.dropped_frames: int = 0

        # Errors & Lifecycle
        self.fatal_error: bool = False
        self.error_count: int = 0
        self.completed: bool = False
        self.ended: bool = False
        self.ended_at: Optional[datetime] = None
        self.end_reason: Optional[str] = None

        # Event audit log (ring buffer of last 50 events)
        self.events: Deque[Dict[str, Any]] = deque(maxlen=50)

    def to_schema(self) -> QoESessionSummarySchema:
        return QoESessionSummarySchema(
            session_id=self.session_id,
            stream_id=self.stream_id,
            device_type=self.device_type,
            browser=self.browser,
            network_type=self.network_type,
            started_at=self.started_at,
            last_heartbeat=self.last_heartbeat,
            startup_time_seconds=self.startup_time_seconds,
            startup_success=self.startup_success,
            watch_time_seconds=round(self.watch_time_seconds, 2),
            buffering_time_seconds=round(self.buffering_time_seconds, 2),
            buffering_count=self.buffering_count,
            rebuffering_ratio=round(self.rebuffering_ratio, 4),
            seek_count=self.seek_count,
            current_bitrate=self.current_bitrate,
            current_resolution=self.current_resolution,
            fatal_error=self.fatal_error,
            error_count=self.error_count,
            completed=self.completed,
            ended=self.ended,
            end_reason=self.end_reason,
            events_count=len(self.events),
        )


class QoEStore:
    """Thread-safe store for active and recent QoE playback sessions."""

    def __init__(self, history_limit: int = 500, session_timeout_seconds: float = 60.0) -> None:
        self._lock = threading.RLock()
        self._active_sessions: Dict[str, QoESession] = {}  # session_id -> QoESession
        self._completed_sessions: Deque[QoESession] = deque(maxlen=history_limit)
        self._timeout_seconds = session_timeout_seconds

        # Aggregation counters
        self._total_sessions_tracked = 0
        self._total_errors = 0
        self._total_fatal_errors = 0
        self._total_completions = 0
        self._total_abandoned = 0
        self._startup_durations: List[float] = []
        self._startup_failures = 0

    def start_session(self, req: QoESessionStartRequest) -> QoESession:
        with self._lock:
            self._cleanup_expired_sessions()
            session = self._active_sessions.get(req.session_id)
            if not session:
                session = QoESession(
                    session_id=req.session_id,
                    stream_id=req.stream_id,
                    user_id=req.user_id,
                    device_type=req.device_type,
                    browser=req.browser,
                    network_type=req.network_type,
                    player_name=req.player_name,
                    player_version=req.player_version,
                    user_agent=req.user_agent,
                )
                self._active_sessions[req.session_id] = session
                self._total_sessions_tracked += 1
                prom.record_qoe_session_start(
                    stream_id=req.stream_id,
                    device_type=req.device_type,
                    browser=req.browser,
                    network_type=req.network_type,
                )
                self._update_concurrent_gauge(req.stream_id)

            logger.info("qoe_session_started", session_id=req.session_id, stream_id=req.stream_id)
            return session

    def record_event(self, req: QoEEventRequest) -> Optional[QoESession]:
        with self._lock:
            self._cleanup_expired_sessions()
            session = self._active_sessions.get(req.session_id)
            if not session:
                session = self.start_session(
                    QoESessionStartRequest(
                        session_id=req.session_id,
                        stream_id=req.stream_id,
                        device_type=req.device_type or "desktop",
                        browser=req.browser or "Chrome",
                        network_type=req.network_type or "unknown",
                    )
                )

            session.last_heartbeat = datetime.now(timezone.utc)
            session.events.append({
                "type": req.event_type,
                "timestamp": req.timestamp,
                "playhead_time": req.playhead_time,
                "duration": req.duration,
                "bitrate": req.bitrate,
                "resolution": req.resolution,
                "error_type": req.error_type,
                "fatal": req.fatal,
            })

            # Process event types
            if req.event_type == "startup":
                dur = req.duration or 0.0
                session.startup_time_seconds = dur
                session.startup_success = True
                self._startup_durations.append(dur)
                prom.record_qoe_startup(
                    stream_id=req.stream_id,
                    duration=dur,
                    device_type=session.device_type,
                    success=True,
                )
                logger.info("qoe_startup_recorded", session_id=req.session_id, duration=dur)

            elif req.event_type == "startup_failure":
                session.startup_success = False
                self._startup_failures += 1
                prom.record_qoe_startup(
                    stream_id=req.stream_id,
                    duration=0.0,
                    device_type=session.device_type,
                    success=False,
                )
                logger.warning("qoe_startup_failure", session_id=req.session_id, stream_id=req.stream_id)

            elif req.event_type == "buffer_end":
                dur = req.duration or 0.0
                session.buffering_count += 1
                session.buffering_time_seconds += dur
                prom.record_qoe_buffering(req.stream_id, dur, device_type=session.device_type)

            elif req.event_type == "seek_end":
                dur = req.duration or 0.0
                session.seek_count += 1
                prom.record_qoe_seek(req.stream_id, dur)

            elif req.event_type == "quality_change":
                old_bw = session.current_bitrate or 0
                new_bw = req.bitrate or 0
                direction = req.direction or ("up" if new_bw >= old_bw else "down")
                session.current_bitrate = new_bw
                session.current_resolution = req.resolution
                prom.record_qoe_bitrate_switch(req.stream_id, direction, new_bw, req.resolution)

            elif req.event_type == "completion":
                session.completed = True
                self._total_completions += 1
                prom.record_qoe_completion(req.stream_id)
                logger.info("qoe_video_completed", session_id=req.session_id, stream_id=req.stream_id)

            elif req.event_type == "error":
                err_type = req.error_type or "mediaError"
                session.error_count += 1
                self._total_errors += 1
                if req.fatal:
                    session.fatal_error = True
                    self._total_fatal_errors += 1
                prom.record_qoe_error(req.stream_id, err_type, fatal=req.fatal)
                logger.warning(
                    "qoe_playback_error",
                    session_id=req.session_id,
                    error_type=err_type,
                    fatal=req.fatal,
                    message=req.error_message,
                )

            return session

    def record_heartbeat(self, req: QoEHeartbeatRequest) -> Optional[QoESession]:
        with self._lock:
            self._cleanup_expired_sessions()
            session = self._active_sessions.get(req.session_id)
            if not session:
                session = self.start_session(
                    QoESessionStartRequest(
                        session_id=req.session_id,
                        stream_id=req.stream_id,
                        device_type=req.device_type or "desktop",
                        browser=req.browser or "Chrome",
                        network_type=req.network_type or "unknown",
                    )
                )

            session.last_heartbeat = datetime.now(timezone.utc)

            # Incremental watch time for counter
            watch_increment = max(0.0, req.watch_time - session.watch_time_seconds)
            session.watch_time_seconds = req.watch_time
            session.buffering_time_seconds = req.buffering_duration
            session.buffering_count = req.buffering_count
            session.rebuffering_ratio = req.rebuffering_ratio
            if req.current_bitrate:
                session.current_bitrate = req.current_bitrate
            if req.current_resolution:
                session.current_resolution = req.current_resolution
            session.dropped_frames = req.dropped_frames or 0

            prom.record_qoe_heartbeat(
                stream_id=req.stream_id,
                watch_increment=watch_increment,
                rebuffering_ratio=req.rebuffering_ratio,
                bitrate=session.current_bitrate,
                resolution=session.current_resolution,
            )

            return session

    def end_session(self, req: QoESessionEndRequest) -> Optional[QoESession]:
        with self._lock:
            session = self._active_sessions.pop(req.session_id, None)
            if not session:
                return None

            session.ended = True
            session.ended_at = datetime.now(timezone.utc)
            session.end_reason = req.reason
            session.watch_time_seconds = max(session.watch_time_seconds, req.total_watch_time)
            session.buffering_time_seconds = max(session.buffering_time_seconds, req.total_buffering_time)

            if req.reason == "abandoned":
                self._total_abandoned += 1

            self._completed_sessions.appendleft(session)
            self._update_concurrent_gauge(session.stream_id)
            prom.record_qoe_session_end(
                stream_id=session.stream_id,
                reason=req.reason,
                device_type=session.device_type,
                browser=session.browser,
                network_type=session.network_type,
            )

            logger.info(
                "qoe_session_ended",
                session_id=req.session_id,
                stream_id=session.stream_id,
                reason=req.reason,
                watch_time=round(session.watch_time_seconds, 2),
            )
            return session

    def get_session(self, session_id: str) -> Optional[QoESession]:
        with self._lock:
            session = self._active_sessions.get(session_id)
            if session:
                return session
            for s in self._completed_sessions:
                if s.session_id == session_id:
                    return s
            return None

    def list_sessions(self, stream_id: Optional[str] = None, limit: int = 50) -> List[QoESession]:
        with self._lock:
            self._cleanup_expired_sessions()
            all_sessions = list(self._active_sessions.values()) + list(self._completed_sessions)
            if stream_id:
                all_sessions = [s for s in all_sessions if s.stream_id == stream_id]
            all_sessions.sort(key=lambda s: s.last_heartbeat, reverse=True)
            max_limit = limit if isinstance(limit, int) else 50
            return all_sessions[:max_limit]

    def list_active_sessions(self, stream_id: Optional[str] = None) -> List[QoESession]:
        with self._lock:
            self._cleanup_expired_sessions()
            sessions = list(self._active_sessions.values())
            if stream_id:
                sessions = [s for s in sessions if s.stream_id == stream_id]
            return sessions

    def list_recent_sessions(self, limit: int = 50) -> List[QoESession]:
        with self._lock:
            active = list(self._active_sessions.values())
            completed = list(self._completed_sessions)
            all_sessions = active + completed
            all_sessions.sort(key=lambda s: s.last_heartbeat, reverse=True)
            return all_sessions[:limit]

    def get_aggregate_summary(self) -> QoEAggregateSummarySchema:
        with self._lock:
            self._cleanup_expired_sessions()
            all_sessions = list(self._active_sessions.values()) + list(self._completed_sessions)

            active_count = len(self._active_sessions)
            total_watch = sum(s.watch_time_seconds for s in all_sessions)

            ratios = [s.rebuffering_ratio for s in self._active_sessions.values()]
            avg_ratio = sum(ratios) / len(ratios) if ratios else 0.0

            avg_startup = (
                sum(self._startup_durations) / len(self._startup_durations)
                if self._startup_durations
                else None
            )

            total_starts = len(self._startup_durations) + self._startup_failures
            startup_fail_rate = (
                (self._startup_failures / total_starts * 100) if total_starts > 0 else 0.0
            )

            abandon_rate = (
                (self._total_abandoned / self._total_sessions_tracked * 100)
                if self._total_sessions_tracked > 0
                else 0.0
            )

            dev_counter = PyCounter(s.device_type for s in all_sessions)
            browser_counter = PyCounter(s.browser for s in all_sessions)
            net_counter = PyCounter(s.network_type for s in all_sessions)

            return QoEAggregateSummarySchema(
                active_sessions=active_count,
                total_sessions_tracked=self._total_sessions_tracked,
                avg_startup_time_seconds=round(avg_startup, 3) if avg_startup else None,
                startup_failure_rate=round(startup_fail_rate, 2),
                avg_rebuffering_ratio=round(avg_ratio, 4),
                total_watch_time_seconds=round(total_watch, 2),
                total_playback_errors=self._total_errors,
                total_fatal_errors=self._total_fatal_errors,
                total_completions=self._total_completions,
                abandonment_rate=round(abandon_rate, 2),
                device_breakdown=dict(dev_counter),
                browser_breakdown=dict(browser_counter),
                network_breakdown=dict(net_counter),
            )

    def clear(self) -> None:
        with self._lock:
            for s in self._active_sessions.values():
                prom.set_qoe_concurrent_viewers(s.stream_id, 0)
            self._active_sessions.clear()
            self._completed_sessions.clear()
            self._startup_durations.clear()
            self._total_sessions_tracked = 0
            self._total_errors = 0
            self._total_fatal_errors = 0
            self._total_completions = 0
            self._total_abandoned = 0
            self._startup_failures = 0

    def _cleanup_expired_sessions(self) -> None:
        """Remove sessions that have not sent a heartbeat within the timeout period."""
        now = datetime.now(timezone.utc)
        streams_affected = set()
        expired_ids = []

        for sid, session in list(self._active_sessions.items()):
            idle_seconds = (now - session.last_heartbeat).total_seconds()
            if idle_seconds > self._timeout_seconds:
                expired_ids.append(sid)
                session.ended = True
                session.ended_at = now
                session.end_reason = "abandoned"
                self._total_abandoned += 1
                self._completed_sessions.appendleft(session)
                streams_affected.add(session.stream_id)
                prom.record_qoe_session_end(
                    stream_id=session.stream_id,
                    reason="abandoned",
                    device_type=session.device_type,
                    browser=session.browser,
                    network_type=session.network_type,
                )

        for sid in expired_ids:
            self._active_sessions.pop(sid, None)

        for st_id in streams_affected:
            self._update_concurrent_gauge(st_id)

    def _update_concurrent_gauge(self, stream_id: str) -> None:
        count = sum(1 for s in self._active_sessions.values() if s.stream_id == stream_id)
        prom.set_qoe_concurrent_viewers(stream_id, count)


qoe_store = QoEStore()

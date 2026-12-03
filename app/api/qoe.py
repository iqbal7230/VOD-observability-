"""FastAPI router for Viewer-Centric Playback QoE Analytics."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.core.logging import get_logger
from app.qoe_store import qoe_store
from app.schemas.qoe import (
    QoEAggregateSummarySchema,
    QoEEventRequest,
    QoEHeartbeatRequest,
    QoESessionEndRequest,
    QoESessionStartRequest,
    QoESessionSummarySchema,
    QoEStatusResponse,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/qoe", tags=["qoe-analytics"])


@router.post(
    "/session/start",
    response_model=QoEStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Register a new viewer playback session",
)
async def start_session(req: QoESessionStartRequest) -> QoEStatusResponse:
    """Invoked when the player initializes or prepares to play an HLS stream."""
    session = qoe_store.start_session(req)
    return QoEStatusResponse(status="ok", message=f"Session {session.session_id} registered")


@router.post(
    "/events",
    response_model=QoEStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Ingest player playback QoE events",
)
async def ingest_event(req: QoEEventRequest) -> QoEStatusResponse:
    """Ingest playback events: startup, buffer_start/end, seek_start/end, quality_change, error, completion."""
    session = qoe_store.record_event(req)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not record event for session {req.session_id}",
        )
    return QoEStatusResponse(status="ok", message=f"Event {req.event_type} recorded")


@router.post(
    "/heartbeat",
    response_model=QoEStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Periodic viewer playback heartbeat (every 5-10s)",
)
async def heartbeat(req: QoEHeartbeatRequest) -> QoEStatusResponse:
    """Receive periodic playback heartbeats with cumulative watch time, buffering, and bitrate."""
    session = qoe_store.record_heartbeat(req)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Session {req.session_id} not found or inactive",
        )
    return QoEStatusResponse(status="ok", message="Heartbeat processed")


@router.post(
    "/session/end",
    response_model=QoEStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Gracefully conclude a playback session",
)
async def end_session(req: QoESessionEndRequest) -> QoEStatusResponse:
    """Invoked when user navigates away, video completes, or fatal error terminates playback."""
    session = qoe_store.end_session(req)
    if not session:
        return QoEStatusResponse(
            status="ok",
            message=f"Session {req.session_id} was already closed or expired",
        )
    return QoEStatusResponse(status="ok", message=f"Session {req.session_id} ended ({req.reason})")


@router.get(
    "/sessions",
    response_model=List[QoESessionSummarySchema],
    summary="List active and recent playback sessions",
)
async def list_sessions(
    stream_id: Optional[str] = Query(None, description="Filter by stream ID"),
    limit: int = Query(50, ge=1, le=200, description="Max sessions to return"),
) -> List[QoESessionSummarySchema]:
    """Retrieve in-memory session summaries for active and recently ended playback sessions."""
    sessions = qoe_store.list_sessions(stream_id=stream_id, limit=limit)
    return [s.to_schema() for s in sessions]


@router.get(
    "/sessions/{session_id}",
    response_model=QoESessionSummarySchema,
    summary="Get single playback session details",
)
async def get_session(session_id: str) -> QoESessionSummarySchema:
    """Retrieve details and metrics for an individual playback session."""
    session = qoe_store.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found",
        )
    return session.to_schema()


@router.get(
    "/summary",
    response_model=QoEAggregateSummarySchema,
    summary="Get aggregated viewer QoE summary across all active/recent sessions",
)
async def get_aggregate_summary() -> QoEAggregateSummarySchema:
    """Retrieve high-level QoE KPIs: active viewers, startup failure rate, avg rebuffering, completion rate."""
    return qoe_store.get_aggregate_summary()


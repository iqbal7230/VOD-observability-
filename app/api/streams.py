"""Stream catalog routes (in-memory store, YAML-initialized)."""
from __future__ import annotations

import json
from urllib.parse import urlparse
from typing import List

from fastapi import APIRouter, HTTPException, Response, status

from app.models.stream import Stream
from app.schemas.stream import StreamCreate, StreamResponse
from app.store import stream_store

router = APIRouter(prefix="/api/v1/streams", tags=["streams"])


def validate_stream_url(url: str) -> str:
    """Validate that stream URL is a well-formed HTTP/HTTPS URL."""
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must be a valid http or https address")
    return url


@router.post("", response_model=StreamResponse, status_code=status.HTTP_201_CREATED)
async def create_stream(
    body: StreamCreate,
) -> Stream:
    """Register a new M3U8 stream in catalog."""
    try:
        validated_url = validate_stream_url(body.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid URL: {exc}")

    if stream_store.get_by_url(validated_url):
        raise HTTPException(status_code=409, detail="Stream with this URL is already registered")

    custom_headers_json: str | None = None
    if body.custom_headers:
        custom_headers_json = json.dumps(body.custom_headers)

    stream = Stream(
        name=body.name,
        url=validated_url,
        check_interval_seconds=body.check_interval_seconds,
        segment_sample_count=body.segment_sample_count,
        custom_headers_json=custom_headers_json,
    )
    stream_store.add_stream(stream)
    return stream


@router.get("", response_model=List[StreamResponse])
async def list_streams() -> List[Stream]:
    """List all registered streams."""
    return stream_store.list_streams()


@router.get("/{stream_id}", response_model=StreamResponse)
async def get_stream(stream_id: str) -> Stream:
    """Get stream configuration."""
    return _get_stream_or_404(stream_id)


@router.delete("/{stream_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def delete_stream(stream_id: str) -> Response:
    """Delete a registered stream."""
    _get_stream_or_404(stream_id)
    stream_store.delete_stream(stream_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _get_stream_or_404(stream_id: str) -> Stream:
    stream = stream_store.get_stream(stream_id)
    if not stream:
        raise HTTPException(status_code=404, detail="Stream not found")
    return stream

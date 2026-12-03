"""In-memory store for stream catalog."""
from __future__ import annotations

import json
import threading
from typing import Dict, List, Optional

from app.core.logging import get_logger
from app.models.stream import Stream
from app.streams_config import StreamConfig

logger = get_logger(__name__)


class StreamStore:
    """Stateless in-memory store for registered HLS streams."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._streams: Dict[str, Stream] = {}

    def load_from_configs(self, configs: List[StreamConfig]) -> List[Stream]:
        """Load and initialize streams from validated StreamConfig list."""
        with self._lock:
            loaded_streams = []
            for cfg in configs:
                custom_headers_json = None
                if cfg.custom_headers:
                    custom_headers_json = json.dumps(cfg.custom_headers)

                stream = Stream(
                    id=cfg.stream_id,
                    name=cfg.name,
                    url=cfg.url,
                    enabled=cfg.enabled,
                    check_interval_seconds=cfg.check_interval,
                    segment_sample_count=cfg.segment_sample_count,
                    custom_headers_json=custom_headers_json,
                )
                self._streams[stream.id] = stream
                loaded_streams.append(stream)
            logger.info("streams_loaded_into_store", count=len(loaded_streams))
            return loaded_streams

    def init_default_stream(
        self,
        stream_id: str,
        name: str,
        url: str,
        check_interval_seconds: int = 60,
        segment_sample_count: int = 3,
    ) -> Stream:
        """Register a single stream if not already present."""
        with self._lock:
            if stream_id in self._streams:
                return self._streams[stream_id]

            for s in self._streams.values():
                if s.url == url:
                    return s

            stream = Stream(
                id=stream_id,
                name=name,
                url=url,
                check_interval_seconds=check_interval_seconds,
                segment_sample_count=segment_sample_count,
            )
            self._streams[stream_id] = stream
            return stream

    def add_stream(self, stream: Stream) -> Stream:
        with self._lock:
            self._streams[stream.id] = stream
            return stream

    def get_stream(self, stream_id: str) -> Optional[Stream]:
        with self._lock:
            return self._streams.get(stream_id)

    def get_by_url(self, url: str) -> Optional[Stream]:
        with self._lock:
            for s in self._streams.values():
                if s.url == url:
                    return s
            return None

    def list_streams(self) -> List[Stream]:
        with self._lock:
            return list(self._streams.values())

    def delete_stream(self, stream_id: str) -> bool:
        with self._lock:
            if stream_id in self._streams:
                del self._streams[stream_id]
                return True
            return False

    def clear(self) -> None:
        with self._lock:
            self._streams.clear()


stream_store = StreamStore()

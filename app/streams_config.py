"""Streams YAML configuration loader and validator."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from pydantic import BaseModel, Field, field_validator

from app.core.logging import get_logger

logger = get_logger(__name__)

_ENV_VAR_PATTERN = re.compile(r"\$\{([^}^{]+)\}")


def _interpolate_env_vars(raw: str) -> str:
    """Expand ${ENV_VAR} or ${ENV_VAR:-default} from environment."""
    def replacer(match: re.Match) -> str:
        var_spec = match.group(1)
        if ":-" in var_spec:
            var_name, default = var_spec.split(":-", 1)
        else:
            var_name, default = var_spec, ""
        return os.environ.get(var_name, default)

    return _ENV_VAR_PATTERN.sub(replacer, raw)


class StreamConfig(BaseModel):
    stream_id: str
    name: str
    url: str
    enabled: bool = True
    check_interval: int = Field(default=60, alias="check_interval_seconds")
    segment_sample_count: int = 3
    custom_headers: Optional[Dict[str, str]] = None

    model_config = {"populate_by_name": True}

    @field_validator("stream_id", "name")
    @classmethod
    def not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Field must not be empty")
        return v

    @field_validator("url")
    @classmethod
    def validate_stream_url(cls, v: str) -> str:
        v = v.strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("check_interval")
    @classmethod
    def validate_interval(cls, v: int) -> int:
        if v < 10:
            raise ValueError("check_interval must be >= 10 seconds")
        return v

    @field_validator("segment_sample_count")
    @classmethod
    def validate_sample_count(cls, v: int) -> int:
        if v < 1 or v > 20:
            raise ValueError("segment_sample_count must be between 1 and 20")
        return v


def load_streams_from_yaml(config_path: str | Path) -> List[StreamConfig]:
    """Load, interpolate, and validate stream configurations from a YAML file."""
    path = Path(config_path)
    if not path.is_file():
        logger.warning("streams_config_not_found", path=str(path))
        return []

    try:
        raw_content = path.read_text(encoding="utf-8")
        interpolated = _interpolate_env_vars(raw_content)
        data = yaml.safe_load(interpolated)
    except Exception as exc:
        logger.error("streams_config_read_error", path=str(path), error=str(exc))
        raise ValueError(f"Failed to parse streams YAML at {path}: {exc}") from exc

    if not isinstance(data, dict) or "streams" not in data:
        logger.warning("streams_config_empty_or_invalid", path=str(path))
        return []

    streams_raw = data.get("streams", [])
    if not isinstance(streams_raw, list):
        raise ValueError("Key 'streams' in YAML must be a list")

    parsed_streams: List[StreamConfig] = []
    seen_ids = set()

    for idx, item in enumerate(streams_raw):
        try:
            cfg = StreamConfig.model_validate(item)
            if cfg.stream_id in seen_ids:
                logger.warning("duplicate_stream_id_skipped", stream_id=cfg.stream_id, index=idx)
                continue
            seen_ids.add(cfg.stream_id)
            parsed_streams.append(cfg)
        except Exception as exc:
            logger.error("stream_config_validation_error", index=idx, item=item, error=str(exc))
            raise ValueError(f"Invalid stream entry at index {idx}: {exc}") from exc

    logger.info("streams_config_loaded", count=len(parsed_streams), path=str(path))
    return parsed_streams


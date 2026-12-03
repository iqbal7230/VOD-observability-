"""Pydantic schemas for stream CRUD."""
from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional

from pydantic import BaseModel, HttpUrl, field_validator, model_validator


class StreamCreate(BaseModel):
    name: str
    url: str  # validated by security layer, not pydantic HttpUrl to avoid double-parse
    check_interval_seconds: int = 60
    segment_sample_count: int = 3
    # custom_headers is accepted but NEVER returned in responses
    custom_headers: Optional[Dict[str, str]] = None

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be empty")
        return v

    @field_validator("check_interval_seconds")
    @classmethod
    def interval_positive(cls, v: int) -> int:
        if v < 10:
            raise ValueError("check_interval_seconds must be >= 10")
        return v

    @field_validator("segment_sample_count")
    @classmethod
    def sample_count_positive(cls, v: int) -> int:
        if v < 1:
            raise ValueError("segment_sample_count must be >= 1")
        if v > 20:
            raise ValueError("segment_sample_count must be <= 20")
        return v


class StreamUpdate(BaseModel):
    name: Optional[str] = None
    enabled: Optional[bool] = None
    check_interval_seconds: Optional[int] = None
    segment_sample_count: Optional[int] = None
    custom_headers: Optional[Dict[str, str]] = None


class StreamResponse(BaseModel):
    id: str
    name: str
    url: str
    enabled: bool
    check_interval_seconds: int
    segment_sample_count: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

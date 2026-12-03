"""FastAPI application entry point for Viewer-Centric Playback QoE Analytics."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api import qoe as qoe_router
from app.api import streams as streams_router
from app.config import settings
from app.core.logging import configure_logging, get_logger
from app.metrics.prometheus import get_metrics_output
from app.qoe_store import qoe_store
from app.store import stream_store
from app.streams_config import load_streams_from_yaml

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("startup_begin")

    # Load stream configurations from YAML catalog
    if os.path.exists(settings.streams_config_path):
        configs = load_streams_from_yaml(settings.streams_config_path)
        loaded_streams = stream_store.load_from_configs(configs)
        logger.info(
            "catalog_loaded",
            total_streams=len(loaded_streams),
            config_path=settings.streams_config_path,
        )
    else:
        logger.warning("streams_config_missing", config_path=settings.streams_config_path)

    yield

    logger.info("shutdown_complete")


app = FastAPI(
    title="OTT Playback QoE Analytics Platform",
    description="Viewer-Centric Playback QoE Analytics backed by hls.js, FastAPI, Prometheus, and Grafana",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files & Player UI
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Routers
app.include_router(streams_router.router)
app.include_router(qoe_router.router)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
@app.get("/player", response_class=HTMLResponse, tags=["player"])
async def player_page():
    """Interactive HLS Video Player with live QoE telemetry."""
    index_path = os.path.join(static_dir, "player", "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path, media_type="text/html")
    return HTMLResponse("<h2>Player UI not found</h2>", status_code=404)


@app.get("/metrics", include_in_schema=False)
async def metrics_endpoint() -> Response:
    """Prometheus scrape endpoint."""
    data, content_type = get_metrics_output()
    return Response(content=data, media_type=content_type)


@app.get("/health", tags=["system"])
async def health_endpoint() -> dict:
    """Application health check (Prometheus-backed QoE platform with multi-server system stats)."""
    from app.metrics.system import collect_system_metrics

    streams = stream_store.list_streams()
    agg = qoe_store.get_aggregate_summary()
    sys_metrics = collect_system_metrics()

    return {
        "status": "ok",
        "service": "ott-qoe-analytics",
        "server_id": settings.server_id,
        "server_name": settings.server_name,
        "server_port": settings.server_port,
        "ram_utilization_percent": sys_metrics["memory_utilization_percent"],
        "disk_utilization_percent": sys_metrics["disk_utilization_percent"],
        "uptime_seconds": sys_metrics["uptime_seconds"],
        "total_streams": len(streams),
        "active_viewers": agg.active_sessions,
        "total_sessions_tracked": agg.total_sessions_tracked,
        "metrics_backend": "prometheus",
    }

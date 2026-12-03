# Viewer-Centric Playback QoE Analytics Platform

A production-grade OTT video playback Quality of Experience (QoE) observability platform built with **React**, **hls.js**, **FastAPI**, **Prometheus**, and **Grafana**, packaged with **Docker Compose**.

Designed from the viewer's perspective: captures real playback telemetry from the browser video player (startup time, buffer stalls, rendition switches, errors, and session completion) rather than synthetic server-side health probes.


---

## 1. Architecture Overview

```
 +-------------------------------------------------------------------------------+
 |                       Viewer Browser / Client Applications                   |
 |                                                                               |
 |   +-----------------------------------------------------------------------+   |
 |   |          React Video Player + hls.js (or Native HLS)                  |   |
 |   |  - Real-time QoE Tracker (TTFF, stalls, ABR shifts, heartbeats)       |   |
 |   |  - Live Diagnostic HUD overlay + rendition switcher                   |   |
 |   +-----------------------------------+-----------------------------------+   |
 +---------------------------------------|---------------------------------------+
                                         |
                                         | Ingests telemetry (POST /api/v1/qoe/*)
                                         v
                         +-------------------------------+
                         |      FastAPI QoE Backend      |
                         |  - In-memory session tracking |
                         |  - Session lifecycle manager  |
                         |  - Low-cardinality Prom client|
                         |  - GET /metrics endpoint      |
                         +---------------+---------------+
                                         |
                                         | Scrapes /metrics (every 15s)
                                         v
                         +-------------------------------+
                         |          Prometheus           |
                         |  - Time-series metrics engine |
                         |  - 15-day persistent TSDB     |
                         |  - QoE alerting rules         |
                         +---------------+---------------+
                                         |
                                         | PromQL Queries
                                         v
                         +-------------------------------+
                         |            Grafana            |
                         |  - 6 Viewer QoE Dashboards    |
                         |  - Auto-provisioned datasource|
                         +-------------------------------+
```

### Key Architectural Pillars
- **Viewer-Centric Telemetry**: Built entirely around actual viewer experience rather than synthetic synthetic polling. Captures true Time to First Frame (TTFF), rebuffering stalls, ABR switches, fatal errors, and completion.
- **100% Database-Free**: No MySQL, PostgreSQL, SQLite, or Redis. Playback sessions and rolling event logs reside in high-speed, thread-safe in-memory stores; historical time series and trends are managed by Prometheus TSDB.
- **Live Interactive Player**: Integrated Web Player served at `/player` and `/` allows instant testing with the target CloudFront HLS stream (`https://d1a59p5cukiywj.cloudfront.net/vox-ott/content/v_31blad30/a.m3u8`).
- **Low-Cardinality Metrics**: All Prometheus metrics use bounded label spaces (`desktop`/`mobile`/`tablet`/`tv`, `Chrome`/`Safari`/`Firefox`/`Edge`, `networkError`/`mediaError`), avoiding metric cardinality explosions.

---

## 2. Core Playback QoE Capabilities

| Feature | Implementation & Telemetry Details |
|---|---|
| **1. Startup Time (TTFF)** | Measures time from play request to first rendered video frame (`qoe_startup_duration_seconds`). Detects initiation timeouts (> 15s) via `qoe_startup_attempts_total{status="failure"}`. |
| **2. Buffering & Stalls** | Tracks video `waiting` and `playing` events. Records stall count (`qoe_buffering_events_total`), individual stall durations (`qoe_buffering_duration_seconds`), and rebuffering ratio (`qoe_rebuffering_ratio`). |
| **3. Playback Errors** | Captures fatal and non-fatal client errors (`qoe_playback_errors_total{error_type, fatal}`). Classifies errors into bounded categories (`networkError`, `mediaError`, `muxError`, `keySystemError`). |
| **4. Bitrate & ABR Switches** | Monitors hls.js `LEVEL_SWITCHED` events. Exposes active rendition bitrates (`qoe_playback_bitrate_bits_per_second{resolution}`) and tracks adaptive switches (`qoe_bitrate_switches_total{direction="up\|down"}`). |
| **5. Watch Time & Completion** | Tracks active playback watch seconds (`qoe_watch_duration_seconds_total`), video completions $\ge 98\%$ (`qoe_video_completion_total`), and premature abandonments (`qoe_session_ends_total{reason="abandoned"}`). |
| **6. Active Sessions & Concurrency** | Periodic 10-second heartbeats maintain active viewer gauges (`qoe_concurrent_viewers`). Inactive sessions (> 60s without heartbeat) are auto-expired and classified as abandoned. |
| **7. Device & Platform Breakdown** | Automatically identifies device categories (`desktop`, `mobile`, `tablet`, `tv`), browsers (`Chrome`, `Safari`, `Firefox`, `Edge`), and network types (`4g`, `wifi`, `ethernet`) exposed in `qoe_active_devices` and `qoe_viewer_devices_total`. |
| **8. Session Lifecycle Tracking** | Generates client-side UUIDs for each playback session. Tracks end reasons (`completed`, `abandoned`, `error`, `user_closed`). |

---

## 3. Prometheus Metrics Catalog (`qoe_*`)

### Startup & Latency
- `qoe_startup_duration_seconds` (Histogram): Viewer time to first frame (TTFF) in seconds `[stream_id, device_type]`.
- `qoe_startup_attempts_total` (Counter): Total playback startup attempts `[stream_id, status]`.

### Buffering & Stalls
- `qoe_buffering_events_total` (Counter): Total stall events encountered by viewers `[stream_id, device_type]`.
- `qoe_buffering_duration_seconds` (Histogram): Duration of individual buffer stalls `[stream_id]`.
- `qoe_total_buffer_duration_seconds_total` (Counter): Cumulative buffer duration in seconds `[stream_id]`.
- `qoe_rebuffering_ratio` (Gauge): Current viewer rebuffering ratio `[stream_id]`.

### Playback Errors
- `qoe_playback_errors_total` (Counter): Client errors encountered `[stream_id, error_type, fatal]`.

### Bitrate & Rendition
- `qoe_playback_bitrate_bits_per_second` (Gauge): Active playback bitrate in bps `[stream_id, resolution]`.
- `qoe_bitrate_switches_total` (Counter): Adaptive bitrate switches `[stream_id, direction]`.

### Viewer Engagement & Lifecycle
- `qoe_watch_duration_seconds_total` (Counter): Cumulative video watch time in seconds `[stream_id]`.
- `qoe_video_completion_total` (Counter): Video completions ($\ge 98\%$) `[stream_id]`.
- `qoe_session_starts_total` (Counter): Playback sessions started `[stream_id, device_type]`.
- `qoe_session_ends_total` (Counter): Playback sessions ended `[stream_id, reason]`.
- `qoe_seek_events_total` (Counter): User seek events `[stream_id]`.
- `qoe_seek_duration_seconds` (Histogram): Seek recovery latency `[stream_id]`.

### Viewers & Demographics
- `qoe_concurrent_viewers` (Gauge): Concurrent active viewers `[stream_id]`.
- `qoe_active_devices` (Gauge): Active playback sessions `[device_type, browser, network_type]`.
- `qoe_viewer_devices_total` (Counter): Historical sessions `[device_type, browser, network_type]`.

---

## 4. Grafana Dashboards

Seven dedicated dashboards are provisioned in Grafana (`http://localhost:3000`):

1. **Multi-Server Health & Infrastructure** (`/d/multi-server-health`):
   - **Fleet Status**: Total servers monitored, servers online, servers offline, and overall fleet health score.
   - **UP/DOWN Status**: Real-time status cards for Server 1 (:8000), Server 2 (:8001), Server 3 (:8002) with dynamic green (UP) and red (DOWN) color mapping.
   - **State Timeline**: Historic UP/DOWN availability timeline over time for each server instance.
   - **RAM Utilization**: Live memory utilization gauges (0-100%) and historic timeline per server.
   - **Disk Utilization**: Live disk utilization gauges (0-100%) and historic timeline per server.
   - **Server Infrastructure Matrix**: Full tabular overview showing server ID, port, status, RAM %, Disk %, and total memory.

2. **Playback Overview** (`/d/qoe-playback-overview`):
   - Active concurrent viewers, P95 startup latency (TTFF), average rebuffering ratio, fatal error rate.
   - Concurrent viewers over time, session churn rate (starts vs ends), latency percentiles (P50, P90, P99).
3. **Startup & Buffering Analytics** (`/d/qoe-startup-buffering`):
   - Median TTFF (P50), P95 TTFF, startup failure rate, rebuffering ratio timeline.
   - P95 startup latency by device type, stall frequency (stalls/min), stall duration percentiles, seek recovery latency.
4. **Playback Error Analytics** (`/d/qoe-playback-errors`):
   - Total errors, fatal errors, error drop-off rate, error category breakdown (`networkError`, `mediaError`, etc.).
   - Fatal vs recoverable error timelines over time.
5. **Bitrate & Video Quality** (`/d/qoe-bitrate-quality`):
   - Active playback bitrate gauge, ABR upgrades vs downgrades, playback bitrate timeline by rendition.
   - Rendition resolution share donut chart, ABR switch frequency (switches/min).
6. **Viewer Engagement** (`/d/qoe-viewer-engagement`):
   - Cumulative watch time, completion rate, abandonment rate, seconds watched per second.
   - Session termination reasons breakdown (`completed`, `abandoned`, `error`, `user_closed`), seek activity frequency.
7. **Device & Browser Analytics** (`/d/qoe-device-browser`):
   - Active devices breakdown (Desktop vs Mobile vs TV), active browsers (Chrome, Safari, Firefox, Edge), network types (wifi, 4g, etc.).
   - Ingestion rate by device type, P95 startup latency across devices, full demographic cross-tabulation table.

---

## 5. Automated Prometheus Alerts (`prometheus/alerts.yml`)

### Multi-Server Infrastructure Alerts
1. **`ServerDown`**: Fires when any server instance (`server-1`, `server-2`, `server-3`) is unreachable (`up == 0`) for $\ge 15\text{s}$.
2. **`HighRAMUtilization`**: Fires when server RAM usage exceeds 85% for 2 minutes.
3. **`HighDiskUtilization`**: Fires when root filesystem disk usage exceeds 90% for 5 minutes.

### Playback QoE Alerts
1. **`QoEHighStartupLatency`**: Fires when P95 startup latency (TTFF) exceeds 3.0s for 2 minutes.
2. **`QoEElevatedStartupFailures`**: Fires when startup failure rate exceeds 5% for 2 minutes.
3. **`QoEHighRebufferingRatio`**: Fires when viewer rebuffering ratio exceeds 5% (0.05) for 2 minutes.
4. **`QoEFrequentBufferingStalls`**: Fires when stall frequency exceeds 12 stalls/minute (0.2/sec) for 2 minutes.
5. **`QoEElevatedFatalErrors`**: Fires when fatal client errors terminate sessions (> 0.05/sec) for 2 minutes.
6. **`QoEHighAbandonmentRate`**: Fires when viewer abandonment rate exceeds 40% for 5 minutes.

---

## 6. REST API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/player` or `/` | Interactive Video Player UI with live QoE HUD |
| `POST` | `/api/v1/qoe/session/start` | Register a new playback session |
| `POST` | `/api/v1/qoe/events` | Ingest playback events (`startup`, `buffer_start`, `buffer_end`, `quality_change`, `error`, `completion`) |
| `POST` | `/api/v1/qoe/heartbeat` | Ingest periodic viewer heartbeat (watch time, buffering duration, bitrate) |
| `POST` | `/api/v1/qoe/session/end` | Gracefully close a playback session with completion metrics |
| `GET` | `/api/v1/qoe/sessions` | List active and recent playback sessions |
| `GET` | `/api/v1/qoe/sessions/{id}` | Get individual session details and event log |
| `GET` | `/api/v1/qoe/summary` | High-level aggregated QoE KPIs (active viewers, avg rebuffering, abandonment) |
| `GET` | `/api/v1/streams` | List configured HLS streams |
| `GET` | `/health` | System health check and active viewer count |
| `GET` | `/metrics` | Prometheus metrics scrape endpoint |

---

## 7. Quick Start & Docker Deployment

### Prerequisites
- Docker & Docker Compose (`docker-compose`)
- Python 3.12+ (for local testing)

### 1. Run Unit Tests
```bash
python -m pytest -v
```

### 2. Launch with Docker Compose
```bash
docker-compose build
docker-compose up -d
```

### 3. Access Services & Multi-Server Endpoints
- **Server 1 (Primary - Port 8000)**:
  - Interactive Player: [http://localhost:8000/player](http://localhost:8000/player)
  - Health & Metrics: [http://localhost:8000/health](http://localhost:8000/health) | [http://localhost:8000/metrics](http://localhost:8000/metrics)
- **Server 2 (Edge A - Port 8001)**:
  - Health & Metrics: [http://localhost:8001/health](http://localhost:8001/health) | [http://localhost:8001/metrics](http://localhost:8001/metrics)
- **Server 3 (Edge B - Port 8002)**:
  - Health & Metrics: [http://localhost:8002/health](http://localhost:8002/health) | [http://localhost:8002/metrics](http://localhost:8002/metrics)
- **Prometheus UI**: [http://localhost:9090](http://localhost:9090)
- **Grafana UI**: [http://localhost:3000](http://localhost:3000) (Credentials: `admin` / `admin123`)
  - **Multi-Server Health Dashboard**: [http://localhost:3000/d/multi-server-health](http://localhost:3000/d/multi-server-health)

### 4. Testing Server UP / DOWN Status in Real-Time
To see Grafana dynamically reflect a server going DOWN and coming back UP:

```bash
# 1. Stop Server 2 (port 8001)
docker-compose stop api-2

# Within 5-10 seconds, Grafana Dashboard 7 shows:
# - Server 2 Status: RED ("DOWN")
# - Online Servers: 2 / 3
# - Fleet Health: 66.7%

# 2. Restart Server 2
docker-compose start api-2

# Within 5-10 seconds, Grafana Dashboard 7 recovers:
# - Server 2 Status: GREEN ("UP")
# - Online Servers: 3 / 3
# - Fleet Health: 100%
```

/**
 * Viewer-Centric Playback QoE Analytics Tracker for hls.js and HTML5 Video.
 *
 * Captures:
 * - Startup time (Time to First Frame / TTFF) and startup failure detection
 * - Buffering events, total buffering duration, and rebuffering ratio
 * - Playback errors, error types, and fatal vs non-fatal errors
 * - Current bitrate, resolution, and adaptive bitrate switches (up/down)
 * - Watch duration, video completion, and abandonment
 * - Active sessions and concurrent viewer heartbeats
 * - Device, browser, and network-type breakdown
 */

export class QoETracker {
  constructor(options = {}) {
    this.streamId = options.streamId || 'vox-ott';
    this.endpoint = options.endpoint || '/api/v1/qoe';
    this.userId = options.userId || null;
    this.heartbeatIntervalMs = options.heartbeatIntervalMs || 10000;
    this.onMetricsUpdate = options.onMetricsUpdate || null;

    // Detect environment
    this.deviceType = options.deviceType || this._detectDeviceType();
    this.browser = options.browser || this._detectBrowser();
    this.networkType = options.networkType || this._detectNetworkType();

    // Unique session ID
    this.sessionId = this._generateUUID();

    // Internal state
    this.videoElement = null;
    this.hlsInstance = null;
    this.heartbeatTimer = null;
    this.startupTimeoutTimer = null;

    // Timings & Startup
    this.sessionStartTime = performance.now();
    this.playRequestedTime = null;
    this.startupTimeSeconds = null;
    this.hasFirstFrameRendered = false;
    this.startupFailed = false;

    // Buffering & Stalls
    this.isBuffering = false;
    this.bufferStartTime = null;
    this.totalBufferingSeconds = 0;
    this.bufferingCount = 0;

    // Watch Time
    this.lastPlayheadTime = 0;
    this.totalWatchSeconds = 0;
    this.lastWatchIncrementTime = null;

    // Seeking
    this.isSeeking = false;
    this.seekStartTime = null;
    this.seekCount = 0;

    // Bitrate / Rendition
    this.currentBitrate = null;
    this.currentResolution = null;

    // Completion & Errors
    this.hasCompleted = false;
    this.errorCount = 0;
    this.fatalError = false;

    // Event listener bindings
    this._onPlay = this._onPlay.bind(this);
    this._onPlaying = this._onPlaying.bind(this);
    this._onPause = this._onPause.bind(this);
    this._onWaiting = this._onWaiting.bind(this);
    this._onTimeUpdate = this._onTimeUpdate.bind(this);
    this._onSeeking = this._onSeeking.bind(this);
    this._onSeeked = this._onSeeked.bind(this);
    this._onEnded = this._onEnded.bind(this);
    this._onError = this._onError.bind(this);
    this._onPageUnload = this._onPageUnload.bind(this);
  }

  /**
   * Attach tracker to HTML5 video element and hls.js instance.
   */
  attach(videoElement, hlsInstance = null) {
    if (!videoElement) return;
    this.videoElement = videoElement;
    this.hlsInstance = hlsInstance;

    // HTML5 Video Event Listeners
    videoElement.addEventListener('play', this._onPlay);
    videoElement.addEventListener('playing', this._onPlaying);
    videoElement.addEventListener('pause', this._onPause);
    videoElement.addEventListener('waiting', this._onWaiting);
    videoElement.addEventListener('timeupdate', this._onTimeUpdate);
    videoElement.addEventListener('seeking', this._onSeeking);
    videoElement.addEventListener('seeked', this._onSeeked);
    videoElement.addEventListener('ended', this._onEnded);
    videoElement.addEventListener('error', this._onError);
    window.addEventListener('pagehide', this._onPageUnload);
    window.addEventListener('beforeunload', this._onPageUnload);

    // hls.js Event Listeners
    if (hlsInstance && hlsInstance.constructor && hlsInstance.constructor.Events) {
      const HlsEvents = hlsInstance.constructor.Events;

      hlsInstance.on(HlsEvents.LEVEL_SWITCHED, (event, data) => {
        const levels = hlsInstance.levels;
        if (levels && levels[data.level]) {
          const level = levels[data.level];
          const bitrate = level.bitrate || level.bandwidth || 0;
          const resolution = level.height ? `${level.height}p` : `${level.width}x${level.height}`;
          this._onQualityChange(bitrate, resolution);
        }
      });

      hlsInstance.on(HlsEvents.ERROR, (event, data) => {
        if (data) {
          const isFatal = Boolean(data.fatal);
          this._onHlsError(data.type, data.details, isFatal);
        }
      });
    }

    // Refresh network type dynamically
    this.networkType = this._detectNetworkType();

    // Emit session start beacon
    this._sendBeacon('/session/start', {
      session_id: this.sessionId,
      stream_id: this.streamId,
      user_id: this.userId,
      device_type: this.deviceType,
      browser: this.browser,
      network_type: this.networkType,
      player_name: 'hls.js',
      player_version: this.hlsInstance?.version || '1.5.x',
      user_agent: navigator.userAgent,
      timestamp: Date.now() / 1000,
    });

    // Start periodic heartbeats
    this._startHeartbeat();
  }

  /**
   * Detach tracker and send session end beacon.
   */
  detach() {
    this._stopHeartbeat();
    this._clearStartupTimeout();

    if (this.videoElement) {
      this.videoElement.removeEventListener('play', this._onPlay);
      this.videoElement.removeEventListener('playing', this._onPlaying);
      this.videoElement.removeEventListener('pause', this._onPause);
      this.videoElement.removeEventListener('waiting', this._onWaiting);
      this.videoElement.removeEventListener('timeupdate', this._onTimeUpdate);
      this.videoElement.removeEventListener('seeking', this._onSeeking);
      this.videoElement.removeEventListener('seeked', this._onSeeked);
      this.videoElement.removeEventListener('ended', this._onEnded);
      this.videoElement.removeEventListener('error', this._onError);
    }

    window.removeEventListener('pagehide', this._onPageUnload);
    window.removeEventListener('beforeunload', this._onPageUnload);

    const reason = this.hasCompleted ? 'completed' : this.fatalError ? 'error' : 'user_closed';
    this.sendSessionEnd(reason);
  }

  _onPlay() {
    if (!this.hasFirstFrameRendered && !this.playRequestedTime) {
      this.playRequestedTime = performance.now();
      // Set 15-second startup failure watchdog
      this._startStartupTimeout();
    }
    this.lastWatchIncrementTime = performance.now();
  }

  _onPlaying() {
    const now = performance.now();
    this._clearStartupTimeout();

    // Startup Time (TTFF) Calculation
    if (!this.hasFirstFrameRendered && this.playRequestedTime) {
      this.hasFirstFrameRendered = true;
      this.startupTimeSeconds = (now - this.playRequestedTime) / 1000;

      this._sendEvent('startup', {
        duration: this.startupTimeSeconds,
        playhead_time: this.videoElement?.currentTime || 0,
      });
    }

    // Buffering Stall End Calculation
    if (this.isBuffering && this.bufferStartTime) {
      const stallDuration = (now - this.bufferStartTime) / 1000;
      this.totalBufferingSeconds += stallDuration;
      this.bufferingCount += 1;
      this.isBuffering = false;
      this.bufferStartTime = null;

      this._sendEvent('buffer_end', {
        duration: stallDuration,
        playhead_time: this.videoElement?.currentTime || 0,
      });
    }

    this.lastWatchIncrementTime = now;
    this._notifyUpdate();
  }

  _onPause() {
    this._accumulateWatchTime();
    this.lastWatchIncrementTime = null;
  }

  _onWaiting() {
    // Only count as buffering if video is actively playing (not paused and not seeking)
    if (this.videoElement && !this.videoElement.paused && !this.isSeeking) {
      if (!this.isBuffering) {
        this.isBuffering = true;
        this.bufferStartTime = performance.now();
        this._accumulateWatchTime();
        this._sendEvent('buffer_start', {
          playhead_time: this.videoElement.currentTime,
        });
      }
    }
  }

  _onTimeUpdate() {
    this._accumulateWatchTime();
    this.lastPlayheadTime = this.videoElement?.currentTime || 0;

    // Check completion threshold (>98% of duration)
    if (this.videoElement && this.videoElement.duration > 0 && !this.hasCompleted) {
      if (this.videoElement.currentTime >= this.videoElement.duration * 0.98) {
        this.hasCompleted = true;
        this._sendEvent('completion', {
          playhead_time: this.videoElement.currentTime,
          duration: this.videoElement.duration,
        });
      }
    }

    this._notifyUpdate();
  }

  _onSeeking() {
    this.isSeeking = true;
    this.seekStartTime = performance.now();
    this.seekCount += 1;
    this._accumulateWatchTime();
    this._sendEvent('seek_start', {
      playhead_time: this.videoElement?.currentTime || 0,
    });
  }

  _onSeeked() {
    if (this.isSeeking && this.seekStartTime) {
      const seekDuration = (performance.now() - this.seekStartTime) / 1000;
      this.isSeeking = false;
      this.seekStartTime = null;
      this._sendEvent('seek_end', {
        duration: seekDuration,
        playhead_time: this.videoElement?.currentTime || 0,
      });
    }
  }

  _onEnded() {
    this._accumulateWatchTime();
    if (!this.hasCompleted) {
      this.hasCompleted = true;
      this._sendEvent('completion', {
        playhead_time: this.videoElement?.duration || 0,
      });
    }
    this.sendSessionEnd('completed');
  }

  _onError(event) {
    this.errorCount += 1;
    const mediaError = this.videoElement?.error;
    let errType = 'mediaError';
    if (mediaError) {
      if (mediaError.code === 2) errType = 'networkError';
      if (mediaError.code === 3) errType = 'decodeError';
    }
    this.fatalError = true;
    this._sendEvent('error', {
      error_type: errType,
      error_message: mediaError?.message || 'HTML5 Media Error',
      fatal: true,
      playhead_time: this.videoElement?.currentTime || 0,
    });
  }

  _onQualityChange(bitrate, resolution) {
    const oldBw = this.currentBitrate || 0;
    const direction = bitrate >= oldBw ? 'up' : 'down';
    this.currentBitrate = bitrate;
    this.currentResolution = resolution;

    this._sendEvent('quality_change', {
      bitrate,
      resolution,
      direction,
      playhead_time: this.videoElement?.currentTime || 0,
    });
    this._notifyUpdate();
  }

  _onHlsError(errorType, details, isFatal) {
    this.errorCount += 1;
    if (isFatal) this.fatalError = true;

    this._sendEvent('error', {
      error_type: errorType,
      error_message: details || 'HLS Error',
      fatal: isFatal,
      playhead_time: this.videoElement?.currentTime || 0,
    });
  }

  _startStartupTimeout() {
    this._clearStartupTimeout();
    this.startupTimeoutTimer = setTimeout(() => {
      if (!this.hasFirstFrameRendered) {
        this.startupFailed = true;
        this._sendEvent('startup_failure', {
          playhead_time: this.videoElement?.currentTime || 0,
        });
      }
    }, 15000);
  }

  _clearStartupTimeout() {
    if (this.startupTimeoutTimer) {
      clearTimeout(this.startupTimeoutTimer);
      this.startupTimeoutTimer = null;
    }
  }

  _accumulateWatchTime() {
    if (this.lastWatchIncrementTime) {
      const delta = (performance.now() - this.lastWatchIncrementTime) / 1000;
      if (delta > 0 && delta < 5) {
        this.totalWatchSeconds += delta;
      }
      this.lastWatchIncrementTime = performance.now();
    }
  }

  getRebufferingRatio() {
    const denom = this.totalWatchSeconds + this.totalBufferingSeconds;
    if (denom <= 0) return 0.0;
    return Math.min(1.0, this.totalBufferingSeconds / denom);
  }

  getMetricsSnapshot() {
    return {
      sessionId: this.sessionId,
      streamId: this.streamId,
      deviceType: this.deviceType,
      browser: this.browser,
      networkType: this.networkType,
      startupTimeSeconds: this.startupTimeSeconds ? Number(this.startupTimeSeconds.toFixed(3)) : null,
      watchTimeSeconds: Number(this.totalWatchSeconds.toFixed(1)),
      bufferingSeconds: Number(this.totalBufferingSeconds.toFixed(1)),
      bufferingCount: this.bufferingCount,
      rebufferingRatio: Number(this.getRebufferingRatio().toFixed(4)),
      currentBitrate: this.currentBitrate,
      currentResolution: this.currentResolution,
      seekCount: this.seekCount,
      errorCount: this.errorCount,
      fatalError: this.fatalError,
      hasCompleted: this.hasCompleted,
    };
  }

  _notifyUpdate() {
    if (typeof this.onMetricsUpdate === 'function') {
      this.onMetricsUpdate(this.getMetricsSnapshot());
    }
  }

  _startHeartbeat() {
    this._stopHeartbeat();
    this.heartbeatTimer = setInterval(() => {
      this._accumulateWatchTime();
      this.networkType = this._detectNetworkType();

      this._sendBeacon('/heartbeat', {
        session_id: this.sessionId,
        stream_id: this.streamId,
        timestamp: Date.now() / 1000,
        playhead_time: this.videoElement?.currentTime || 0,
        watch_time: this.totalWatchSeconds,
        buffering_duration: this.totalBufferingSeconds,
        buffering_count: this.bufferingCount,
        rebuffering_ratio: this.getRebufferingRatio(),
        current_bitrate: this.currentBitrate,
        current_resolution: this.currentResolution,
        device_type: this.deviceType,
        browser: this.browser,
        network_type: this.networkType,
        dropped_frames: this.videoElement?.webkitDroppedFrameCount || 0,
      });
      this._notifyUpdate();
    }, this.heartbeatIntervalMs);
  }

  _stopHeartbeat() {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  _sendEvent(eventType, payload = {}) {
    const body = {
      session_id: this.sessionId,
      stream_id: this.streamId,
      event_type: eventType,
      timestamp: Date.now() / 1000,
      playhead_time: payload.playhead_time || 0,
      duration: payload.duration !== undefined ? payload.duration : null,
      bitrate: payload.bitrate || this.currentBitrate || null,
      resolution: payload.resolution || this.currentResolution || null,
      direction: payload.direction || null,
      error_type: payload.error_type || null,
      error_message: payload.error_message || null,
      fatal: Boolean(payload.fatal),
      device_type: this.deviceType,
      browser: this.browser,
      network_type: this.networkType,
    };
    this._sendBeacon('/events', body);
  }

  sendSessionEnd(reason = 'user_closed') {
    this._accumulateWatchTime();
    const duration = this.videoElement?.duration || 1;
    const completionPct = duration > 0 ? (this.totalWatchSeconds / duration) * 100 : 0;

    const body = {
      session_id: this.sessionId,
      stream_id: this.streamId,
      reason,
      total_watch_time: this.totalWatchSeconds,
      total_buffering_time: this.totalBufferingSeconds,
      completion_percentage: Math.min(100, Math.round(completionPct)),
      timestamp: Date.now() / 1000,
    };

    this._sendBeacon('/session/end', body, true);
  }

  _onPageUnload() {
    const reason = this.hasCompleted ? 'completed' : 'abandoned';
    this.sendSessionEnd(reason);
  }

  _sendBeacon(path, data, useBeaconApi = false) {
    const url = `${this.endpoint}${path}`;
    const payload = JSON.stringify(data);

    if (useBeaconApi && navigator.sendBeacon) {
      const blob = new Blob([payload], { type: 'application/json' });
      navigator.sendBeacon(url, blob);
      return;
    }

    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: payload,
      keepalive: true,
    }).catch((err) => {
      console.debug('QoE beacon error:', err.message);
    });
  }

  _detectDeviceType() {
    const ua = navigator.userAgent.toLowerCase();
    if (/smart-tv|googletv|appletv|hbbtv|pov_tv|netcast.tv|tizen|webos/i.test(ua)) {
      return 'tv';
    }
    if (/ipad|tablet|(android(?!.*mobile))/i.test(ua)) {
      return 'tablet';
    }
    if (/mobile|iphone|ipod|android|blackberry|opera mini|iemobile/i.test(ua)) {
      return 'mobile';
    }
    return 'desktop';
  }

  _detectBrowser() {
    const ua = navigator.userAgent;
    if (/edg/i.test(ua)) return 'Edge';
    if (/chrome|crios/i.test(ua) && !/edg/i.test(ua)) return 'Chrome';
    if (/safari/i.test(ua) && !/chrome|crios|android/i.test(ua)) return 'Safari';
    if (/firefox|fxios/i.test(ua)) return 'Firefox';
    return 'Other';
  }

  _detectNetworkType() {
    if (typeof navigator !== 'undefined' && navigator.connection) {
      return navigator.connection.effectiveType || navigator.connection.type || 'unknown';
    }
    return 'unknown';
  }

  _generateUUID() {
    if (typeof crypto !== 'undefined' && crypto.randomUUID) {
      return crypto.randomUUID();
    }
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
      const r = (Math.random() * 16) | 0;
      const v = c === 'x' ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
  }
}


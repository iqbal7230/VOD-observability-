import React, { useEffect, useRef, useState, useCallback } from 'react';
import Hls from 'hls.js';
import { QoETracker } from '../analytics/qoeTracker';

/**
 * React Video Player with integrated Viewer-Centric Playback QoE Analytics.
 *
 * Props:
 * - streamUrl: string (HLS M3U8 URL)
 * - streamId: string (Stream identifier, default 'vox-ott')
 * - apiEndpoint: string (Backend QoE analytics API endpoint, default '/api/v1/qoe')
 * - autoPlay: boolean (default true)
 */
export const VideoPlayer = ({
  streamUrl = 'https://d1a59p5cukiywj.cloudfront.net/vox-ott/content/v_31blad30/a.m3u8',
  streamId = 'vox-ott',
  apiEndpoint = '/api/v1/qoe',
  autoPlay = true,
}) => {
  const videoRef = useRef(null);
  const hlsRef = useRef(null);
  const trackerRef = useRef(null);

  const [isPlaying, setIsPlaying] = useState(false);
  const [isMuted, setIsMuted] = useState(true);
  const [levels, setLevels] = useState([]);
  const [currentLevel, setCurrentLevel] = useState(-1); // -1 = Auto
  const [showHud, setShowHud] = useState(true);
  const [showOverlay, setShowOverlay] = useState(false);
  const [statusMessage, setStatusMessage] = useState('Initializing stream...');

  const [qoeMetrics, setQoeMetrics] = useState({
    sessionId: '',
    startupTime: null,
    bufferingCount: 0,
    totalBuffering: 0,
    rebufferingRatio: 0,
    watchTime: 0,
    bitrate: null,
    resolution: null,
    isBuffering: false,
    fatalError: false,
    hasCompleted: false,
  });

  const handleMetricsUpdate = useCallback((metrics) => {
    setQoeMetrics((prev) => ({ ...prev, ...metrics }));
  }, []);

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !streamUrl) return;

    // 1. Initialize QoE Tracker
    const tracker = new QoETracker({
      streamId,
      endpoint: apiEndpoint,
      onMetricsUpdate: handleMetricsUpdate,
    });
    trackerRef.current = tracker;

    setQoeMetrics((prev) => ({ ...prev, sessionId: tracker.sessionId }));

    // 2. Initialize HLS or Native Player
    if (Hls.isSupported()) {
      const hls = new Hls({
        enableWorker: true,
        lowLatencyMode: false,
        backBufferLength: 90,
        maxBufferLength: 30,
        maxMaxBufferLength: 60,
        nudgeOffset: 0.1,
        nudgeMaxRetry: 5,
        progressive: true,
      });
      hlsRef.current = hls;

      hls.loadSource(streamUrl);
      hls.attachMedia(video);

      // Attach QoE Tracker to video element & hls.js
      tracker.attach(video, hls);

      hls.on(Hls.Events.MANIFEST_PARSED, (event, data) => {
        const availableLevels = data.levels.map((lvl, index) => ({
          index,
          bitrate: lvl.bitrate,
          height: lvl.height,
          name: lvl.height ? `${lvl.height}p (${Math.round(lvl.bitrate / 1000)} kbps)` : `Level ${index}`,
        }));
        setLevels(availableLevels);
        setStatusMessage(`Manifest parsed: ${availableLevels.length} renditions found.`);

        if (autoPlay) {
          video.play().then(() => {
            setIsPlaying(true);
            setShowOverlay(false);
          }).catch(() => {
            // Autoplay blocked by browser policy: show play overlay
            setShowOverlay(true);
            setStatusMessage('Autoplay paused by browser policy. Click "Play with Sound" below.');
          });
        }
      });

      hls.on(Hls.Events.LEVEL_SWITCHED, (event, data) => {
        const lvl = hls.levels[data.level];
        if (lvl) {
          setQoeMetrics((prev) => ({
            ...prev,
            bitrate: lvl.bitrate,
            resolution: lvl.height ? `${lvl.height}p` : null,
          }));
        }
      });

      // Comprehensive error recovery
      hls.on(Hls.Events.ERROR, (event, data) => {
        if (data.fatal) {
          switch (data.type) {
            case Hls.ErrorTypes.NETWORK_ERROR:
              setStatusMessage('Network error encountered: recovering stream...');
              hls.startLoad();
              break;
            case Hls.ErrorTypes.MEDIA_ERROR:
              setStatusMessage('Media error encountered: recovering media decoder...');
              hls.recoverMediaError();
              break;
            default:
              setStatusMessage(`Fatal unrecoverable error: ${data.details}`);
              hls.destroy();
              break;
          }
        }
      });

    } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
      // Native Safari HLS
      video.src = streamUrl;
      tracker.attach(video, null);

      if (autoPlay) {
        video.play().then(() => {
          setIsPlaying(true);
        }).catch(() => {
          setShowOverlay(true);
        });
      }
    }

    const onPlay = () => {
      setIsPlaying(true);
      setShowOverlay(false);
    };
    const onPause = () => setIsPlaying(false);

    video.addEventListener('play', onPlay);
    video.addEventListener('pause', onPause);

    // 3. Cleanup on unmount
    return () => {
      video.removeEventListener('play', onPlay);
      video.removeEventListener('pause', onPause);

      if (trackerRef.current) {
        trackerRef.current.detach();
        trackerRef.current = null;
      }

      if (hlsRef.current) {
        hlsRef.current.destroy();
        hlsRef.current = null;
      }
    };
  }, [streamUrl, streamId, apiEndpoint, autoPlay, handleMetricsUpdate]);

  const handleStartPlay = () => {
    const video = videoRef.current;
    if (!video) return;
    video.muted = false;
    setIsMuted(false);
    video.play().then(() => {
      setIsPlaying(true);
      setShowOverlay(false);
    }).catch(console.error);
  };

  const togglePlay = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      handleStartPlay();
    } else {
      video.pause();
    }
  };

  const toggleMute = () => {
    const video = videoRef.current;
    if (!video) return;
    video.muted = !video.muted;
    setIsMuted(video.muted);
  };

  const handleLevelChange = (e) => {
    const lvlIndex = parseInt(e.target.value, 10);
    setCurrentLevel(lvlIndex);
    if (hlsRef.current) {
      hlsRef.current.currentLevel = lvlIndex;
    }
  };

  const formatSeconds = (sec) => {
    if (!sec && sec !== 0) return '0.0s';
    return `${sec.toFixed(2)}s`;
  };

  const formatBitrate = (bps) => {
    if (!bps) return 'Auto';
    if (bps >= 1000000) return `${(bps / 1000000).toFixed(2)} Mbps`;
    return `${Math.round(bps / 1000)} kbps`;
  };

  return (
    <div style={styles.container}>
      {/* Video Container */}
      <div style={styles.videoWrapper}>
        <video
          ref={videoRef}
          style={styles.video}
          playsInline
          controls
          muted={isMuted}
        />

        {/* Big Click to Play Overlay */}
        {showOverlay && (
          <div style={styles.overlay} onClick={handleStartPlay}>
            <div style={styles.overlayCircle}>
              <svg style={{ width: '36px', height: '36px', fill: '#fff', marginLeft: '4px' }} viewBox="0 0 24 24">
                <path d="M8 5v14l11-7z" />
              </svg>
            </div>
            <span style={styles.overlayText}>CLICK TO PLAY WITH SOUND</span>
          </div>
        )}

        {/* Real-time QoE HUD Overlay */}
        {showHud && (
          <div style={styles.hudOverlay}>
            <div style={styles.hudHeader}>
              <span style={styles.hudTitle}>LIVE QoE HUD</span>
              <span style={styles.sessionId}>ID: {qoeMetrics.sessionId.slice(0, 8)}...</span>
            </div>

            <div style={styles.hudGrid}>
              <div style={styles.hudItem}>
                <span style={styles.hudLabel}>Startup (TTFF):</span>
                <span style={styles.hudValue}>
                  {qoeMetrics.startupTime !== null ? `${qoeMetrics.startupTime.toFixed(3)}s` : 'Waiting...'}
                </span>
              </div>

              <div style={styles.hudItem}>
                <span style={styles.hudLabel}>Rendition / Bitrate:</span>
                <span style={styles.hudValue}>
                  {qoeMetrics.resolution || 'Auto'} ({formatBitrate(qoeMetrics.bitrate)})
                </span>
              </div>

              <div style={styles.hudItem}>
                <span style={styles.hudLabel}>Rebuffering Ratio:</span>
                <span style={{
                  ...styles.hudValue,
                  color: qoeMetrics.rebufferingRatio > 0.05 ? '#ff4d4f' : '#52c41a'
                }}>
                  {(qoeMetrics.rebufferingRatio * 100).toFixed(2)}%
                </span>
              </div>

              <div style={styles.hudItem}>
                <span style={styles.hudLabel}>Stalls / Duration:</span>
                <span style={styles.hudValue}>
                  {qoeMetrics.bufferingCount} ({formatSeconds(qoeMetrics.totalBuffering)})
                </span>
              </div>

              <div style={styles.hudItem}>
                <span style={styles.hudLabel}>Watch Time:</span>
                <span style={styles.hudValue}>{formatSeconds(qoeMetrics.watchTime)}</span>
              </div>

              <div style={styles.hudItem}>
                <span style={styles.hudLabel}>Status:</span>
                <span style={{
                  ...styles.hudValue,
                  color: qoeMetrics.fatalError ? '#ff4d4f' : qoeMetrics.isBuffering ? '#faad14' : '#52c41a'
                }}>
                  {qoeMetrics.fatalError
                    ? 'Fatal Error'
                    : qoeMetrics.isBuffering
                    ? 'Buffering...'
                    : qoeMetrics.hasCompleted
                    ? 'Completed'
                    : isPlaying
                    ? (isMuted ? 'Playing (Muted)' : 'Playing')
                    : 'Paused'}
                </span>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Control Bar */}
      <div style={styles.controlBar}>
        <div style={styles.leftControls}>
          <button style={styles.btn} onClick={togglePlay}>
            {isPlaying ? 'Pause' : 'Play'}
          </button>

          <button
            style={{
              ...styles.btn,
              backgroundColor: isMuted ? '#10b981' : '#334155'
            }}
            onClick={toggleMute}
          >
            {isMuted ? 'Unmute' : 'Mute'}
          </button>

          <label style={styles.selectorLabel}>
            ABR Rendition:
            <select
              style={styles.select}
              value={currentLevel}
              onChange={handleLevelChange}
            >
              <option value="-1">Auto (ABR)</option>
              {levels.map((lvl) => (
                <option key={lvl.index} value={lvl.index}>
                  {lvl.name}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div style={styles.rightControls}>
          <button
            style={styles.toggleBtn}
            onClick={() => setShowHud(!showHud)}
          >
            {showHud ? 'Hide QoE HUD' : 'Show QoE HUD'}
          </button>
        </div>
      </div>

      {/* Status Bar */}
      <div style={styles.statusBar}>
        <span style={styles.statusDot}></span>
        <span style={styles.statusText}>{statusMessage}</span>
      </div>
    </div>
  );
};

const styles = {
  container: {
    display: 'flex',
    flexDirection: 'column',
    backgroundColor: '#0f172a',
    borderRadius: '12px',
    overflow: 'hidden',
    boxShadow: '0 10px 25px -5px rgba(0, 0, 0, 0.5)',
    fontFamily: 'Inter, system-ui, -apple-system, sans-serif',
    maxWidth: '960px',
    margin: '0 auto',
  },
  videoWrapper: {
    position: 'relative',
    backgroundColor: '#000',
    width: '100%',
    aspectRatio: '16/9',
  },
  video: {
    width: '100%',
    height: '100%',
    objectFit: 'contain',
  },
  overlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    width: '100%',
    height: '100%',
    backgroundColor: 'rgba(0, 0, 0, 0.65)',
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'center',
    alignItems: 'center',
    gap: '12px',
    cursor: 'pointer',
    zIndex: 15,
  },
  overlayCircle: {
    width: '68px',
    height: '68px',
    borderRadius: '50%',
    backgroundColor: '#2563eb',
    display: 'flex',
    justifyContent: 'center',
    alignItems: 'center',
    boxShadow: '0 0 25px rgba(37, 99, 235, 0.6)',
  },
  overlayText: {
    color: '#fff',
    fontSize: '13px',
    fontWeight: '600',
    letterSpacing: '0.05em',
  },
  hudOverlay: {
    position: 'absolute',
    top: '12px',
    right: '12px',
    backgroundColor: 'rgba(15, 23, 42, 0.88)',
    backdropFilter: 'blur(8px)',
    border: '1px solid rgba(255, 255, 255, 0.12)',
    borderRadius: '8px',
    padding: '12px 16px',
    color: '#e2e8f0',
    fontSize: '12px',
    minWidth: '260px',
    pointerEvents: 'none',
    zIndex: 10,
  },
  hudHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '8px',
    borderBottom: '1px solid rgba(255, 255, 255, 0.1)',
    paddingBottom: '4px',
  },
  hudTitle: {
    fontWeight: 'bold',
    letterSpacing: '0.05em',
    color: '#38bdf8',
  },
  sessionId: {
    color: '#94a3b8',
    fontSize: '10px',
  },
  hudGrid: {
    display: 'grid',
    gridTemplateColumns: '1fr',
    gap: '4px',
  },
  hudItem: {
    display: 'flex',
    justifyContent: 'space-between',
  },
  hudLabel: {
    color: '#94a3b8',
  },
  hudValue: {
    fontWeight: '600',
    fontVariantNumeric: 'tabular-nums',
  },
  controlBar: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '12px 20px',
    backgroundColor: '#1e293b',
    borderTop: '1px solid #334155',
    flexWrap: 'wrap',
    gap: '12px',
  },
  leftControls: {
    display: 'flex',
    alignItems: 'center',
    gap: '12px',
  },
  rightControls: {
    display: 'flex',
    alignItems: 'center',
  },
  btn: {
    backgroundColor: '#2563eb',
    color: '#fff',
    border: 'none',
    borderRadius: '6px',
    padding: '6px 16px',
    fontSize: '13px',
    fontWeight: '600',
    cursor: 'pointer',
    transition: 'background-color 0.2s',
  },
  selectorLabel: {
    color: '#cbd5e1',
    fontSize: '13px',
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
  },
  select: {
    backgroundColor: '#0f172a',
    color: '#e2e8f0',
    border: '1px solid #475569',
    borderRadius: '4px',
    padding: '4px 8px',
    fontSize: '13px',
    cursor: 'pointer',
  },
  toggleBtn: {
    backgroundColor: '#334155',
    color: '#cbd5e1',
    border: 'none',
    borderRadius: '6px',
    padding: '6px 12px',
    fontSize: '12px',
    cursor: 'pointer',
  },
  statusBar: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    padding: '8px 16px',
    backgroundColor: '#0f172a',
    borderTop: '1px solid #1e293b',
    fontSize: '12px',
    color: '#94a3b8',
  },
  statusDot: {
    width: '8px',
    height: '8px',
    borderRadius: '50%',
    backgroundColor: '#10b981',
  },
  statusText: {
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
};

export default VideoPlayer;

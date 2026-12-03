import React, { useState } from 'react';
import { VideoPlayer } from './components/VideoPlayer';

export const App = () => {
  const [streamUrl, setStreamUrl] = useState(
    'https://d1a59p5cukiywj.cloudfront.net/vox-ott/content/v_31blad30/a.m3u8'
  );
  const [streamId, setStreamId] = useState('vox-ott');

  return (
    <div style={styles.appContainer}>
      {/* Header */}
      <header style={styles.header}>
        <div style={styles.headerLeft}>
          <h1 style={styles.title}>
            Player 
          </h1>
          
        </div>
        <div style={styles.headerRight}>
          <a
            href="http://localhost:3000/d/multi-server-health"
            target="_blank"
            rel="noreferrer"
            style={{ ...styles.grafanaBtn, backgroundColor: '#22c55e', color: '#fff' }}
          >
            Server Health (UP/DOWN)
          </a>
          <a
            href="http://localhost:3000"
            target="_blank"
            rel="noreferrer"
            style={styles.grafanaBtn}
          >
            Grafana
          </a>
        </div>
      </header>

      {/* Stream Selector Bar */}
      <div style={styles.streamBar}>
        <span style={styles.streamLabel}>Stream URL:</span>
        <input
          type="text"
          value={streamUrl}
          onChange={(e) => setStreamUrl(e.target.value)}
          style={styles.streamInput}
        />
        <span style={styles.streamLabel}>Stream ID:</span>
        <input
          type="text"
          value={streamId}
          onChange={(e) => setStreamId(e.target.value)}
          style={styles.streamIdInput}
        />
      </div>

      {/* Main Video Player */}
      <main style={styles.main}>
        <VideoPlayer
          streamUrl={streamUrl}
          streamId={streamId}
          apiEndpoint="/api/v1/qoe"
        />
      </main>

      {/* Grafana Dashboards Grid */}
      <section style={styles.dashboardsSection}>
        <h2 style={styles.sectionTitle}>Observability &amp; Health Dashboards</h2>
        <div style={styles.dashboardGrid}>
          <a
            href="http://localhost:3000/d/multi-server-health"
            target="_blank"
            rel="noreferrer"
            style={{ ...styles.dashCard, borderColor: '#22c55e' }}
          >
            <div style={{ ...styles.cardHeader, color: '#4ade80' }}>
              7. Multi-Server Health &amp; Infrastructure
            </div>
            <p style={styles.cardDesc}>
              Real-time UP/DOWN status across ports 8000, 8001, 8002, RAM and Disk utilization.
            </p>
          </a>
          <a
            href="http://localhost:3000/d/qoe-playback-overview"
            target="_blank"
            rel="noreferrer"
            style={styles.dashCard}
          >
            <div style={styles.cardHeader}>1. Playback Overview</div>
            <p style={styles.cardDesc}>
              Active sessions, concurrent viewers, startup time, rebuffering ratio, fatal errors.
            </p>
          </a>
          <a
            href="http://localhost:3000/d/qoe-startup-buffering"
            target="_blank"
            rel="noreferrer"
            style={styles.dashCard}
          >
            <div style={styles.cardHeader}>2. Startup &amp; Buffering</div>
            <p style={styles.cardDesc}>
              P50 / P95 TTFF startup latency, buffer stall events, rebuffering timeline.
            </p>
          </a>
          <a
            href="http://localhost:3000/d/qoe-playback-errors"
            target="_blank"
            rel="noreferrer"
            style={styles.dashCard}
          >
            <div style={styles.cardHeader}>3. Playback Errors</div>
            <p style={styles.cardDesc}>
              Fatal vs non-fatal error rates, error category breakdown, network errors.
            </p>
          </a>
          <a
            href="http://localhost:3000/d/qoe-bitrate-quality"
            target="_blank"
            rel="noreferrer"
            style={styles.dashCard}
          >
            <div style={styles.cardHeader}>4. Bitrate &amp; Video Quality</div>
            <p style={styles.cardDesc}>
              Average playing bitrate, resolution distribution, ABR rendition switches.
            </p>
          </a>
          <a
            href="http://localhost:3000/d/qoe-viewer-engagement"
            target="_blank"
            rel="noreferrer"
            style={styles.dashCard}
          >
            <div style={styles.cardHeader}>5. Viewer Engagement</div>
            <p style={styles.cardDesc}>
              Watch time distribution, completion rate, abandonment tracking.
            </p>
          </a>
          <a
            href="http://localhost:3000/d/qoe-device-browser"
            target="_blank"
            rel="noreferrer"
            style={styles.dashCard}
          >
            <div style={styles.cardHeader}>6. Device &amp; Browser Analytics</div>
            <p style={styles.cardDesc}>
              QoE segmented by browser, OS, device form factor, and network connection.
            </p>
          </a>
        </div>
      </section>
    </div>
  );
};

const styles = {
  appContainer: {
    maxWidth: '1100px',
    margin: '0 auto',
    padding: '24px 16px',
  },
  header: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '20px',
    paddingBottom: '16px',
    borderBottom: '1px solid #1e293b',
    flexWrap: 'wrap',
    gap: '12px',
  },
  headerLeft: {
    display: 'flex',
    flexDirection: 'column',
    gap: '4px',
  },
  title: {
    fontSize: '22px',
    fontWeight: '700',
    margin: 0,
    display: 'flex',
    alignItems: 'center',
    gap: '10px',
  },
  badge: {
    fontSize: '11px',
    padding: '3px 8px',
    borderRadius: '9999px',
    backgroundColor: 'rgba(37, 99, 235, 0.2)',
    color: '#60a5fa',
    border: '1px solid rgba(37, 99, 235, 0.4)',
    textTransform: 'uppercase',
  },
  subtitle: {
    fontSize: '13px',
    color: '#94a3b8',
    margin: 0,
  },
  headerRight: {
    display: 'flex',
    gap: '12px',
    alignItems: 'center',
  },
  grafanaBtn: {
    backgroundColor: '#ff9900',
    color: '#000',
    fontWeight: '600',
    fontSize: '13px',
    padding: '8px 16px',
    borderRadius: '6px',
    textDecoration: 'none',
    boxShadow: '0 2px 4px rgba(0,0,0,0.2)',
  },
  metricsBtn: {
    backgroundColor: '#1e293b',
    color: '#38bdf8',
    border: '1px solid #38bdf8',
    fontWeight: '600',
    fontSize: '13px',
    padding: '7px 14px',
    borderRadius: '6px',
    textDecoration: 'none',
  },
  streamBar: {
    display: 'flex',
    alignItems: 'center',
    gap: '10px',
    backgroundColor: '#151c2c',
    padding: '10px 16px',
    borderRadius: '8px',
    marginBottom: '20px',
    border: '1px solid #222f46',
    flexWrap: 'wrap',
  },
  streamLabel: {
    fontSize: '13px',
    color: '#94a3b8',
    fontWeight: '500',
  },
  streamInput: {
    flex: 1,
    minWidth: '280px',
    backgroundColor: '#0b0f19',
    color: '#e2e8f0',
    border: '1px solid #334155',
    borderRadius: '4px',
    padding: '6px 10px',
    fontSize: '13px',
  },
  streamIdInput: {
    width: '100px',
    backgroundColor: '#0b0f19',
    color: '#e2e8f0',
    border: '1px solid #334155',
    borderRadius: '4px',
    padding: '6px 10px',
    fontSize: '13px',
  },
  main: {
    marginBottom: '32px',
  },
  dashboardsSection: {
    marginTop: '32px',
  },
  sectionTitle: {
    fontSize: '16px',
    fontWeight: '600',
    color: '#cbd5e1',
    marginBottom: '16px',
  },
  dashboardGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
    gap: '16px',
  },
  dashCard: {
    backgroundColor: '#151c2c',
    border: '1px solid #222f46',
    borderRadius: '8px',
    padding: '16px',
    textDecoration: 'none',
    transition: 'border-color 0.2s',
  },
  cardHeader: {
    fontSize: '14px',
    fontWeight: '600',
    color: '#38bdf8',
    marginBottom: '6px',
  },
  cardDesc: {
    fontSize: '12px',
    color: '#94a3b8',
    margin: 0,
    lineHeight: 1.4,
  },
};

export default App;


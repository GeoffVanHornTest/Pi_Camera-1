#!/usr/bin/env python3
"""
Web Display — Real-time monitoring dashboard for motion detection.

Serves a simple web interface displaying live system status, recent clips,
and motion detection statistics.
"""

from flask import Flask, render_template_string, jsonify
from pathlib import Path
import json
import logging
from datetime import datetime
from collections import deque

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SystemMonitor:
    """Monitors system status and motion events."""

    def __init__(self, event_log_path: str = "event_log.txt", clips_dir: str = "00-clips"):
        self.event_log_path = Path(event_log_path)
        self.clips_dir = Path(clips_dir)
        self.recent_events = deque(maxlen=20)
        self.stats = {
            "uptime_hours": 0,
            "total_motions": 0,
            "today_motions": 0,
            "cpu_percent": 0,
            "memory_percent": 0,
            "disk_free_gb": 0,
        }

    def load_recent_events(self):
        """Load recent motion events from log."""
        events = []

        if not self.event_log_path.exists():
            return events

        try:
            with open(self.event_log_path, 'r') as f:
                lines = f.readlines()
                # Get last 20 events
                for line in lines[-20:]:
                    if line.strip() and not line.startswith('#'):
                        parts = line.strip().split(None, 2)
                        if len(parts) >= 2:
                            events.append({
                                "timestamp": parts[0],
                                "type": parts[1],
                                "details": parts[2] if len(parts) > 2 else ""
                            })
        except Exception as e:
            logger.error(f"Error loading events: {e}")

        return events

    def get_stats(self) -> dict:
        """Get current system statistics."""
        # Count clips
        clip_files = list(self.clips_dir.glob("*.mp4"))

        self.stats["total_clips"] = len(clip_files)

        # Try to get CPU/memory (requires psutil)
        try:
            import psutil
            self.stats["cpu_percent"] = psutil.cpu_percent(interval=0.1)
            self.stats["memory_percent"] = psutil.virtual_memory().percent
            disk = psutil.disk_usage('/')
            self.stats["disk_free_gb"] = disk.free / (1024**3)
        except ImportError:
            logger.warning("psutil not available for system stats")
        except Exception as e:
            logger.warning(f"Could not get system stats: {e}")

        return self.stats


# Flask app
app = Flask(__name__)
monitor = SystemMonitor()

# HTML template for dashboard
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Pi Camera Monitor</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
            background: #0f1419;
            color: #e1e8ed;
            line-height: 1.5;
        }

        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }

        header {
            border-bottom: 2px solid #38444d;
            padding-bottom: 20px;
            margin-bottom: 30px;
        }

        h1 {
            font-size: 28px;
            font-weight: 700;
            margin-bottom: 5px;
        }

        .timestamp {
            font-size: 12px;
            color: #657786;
        }

        .metrics {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }

        .metric-card {
            background: #192734;
            border: 1px solid #38444d;
            border-radius: 8px;
            padding: 15px;
        }

        .metric-label {
            font-size: 12px;
            color: #657786;
            text-transform: uppercase;
            margin-bottom: 8px;
        }

        .metric-value {
            font-size: 24px;
            font-weight: 700;
            color: #1da1f2;
        }

        .metric-unit {
            font-size: 12px;
            color: #657786;
            margin-left: 5px;
        }

        .section {
            margin-bottom: 30px;
        }

        .section-title {
            font-size: 16px;
            font-weight: 700;
            margin-bottom: 15px;
            border-bottom: 1px solid #38444d;
            padding-bottom: 10px;
        }

        .event-list {
            background: #192734;
            border: 1px solid #38444d;
            border-radius: 8px;
            overflow: hidden;
        }

        .event-item {
            padding: 12px 15px;
            border-bottom: 1px solid #38444d;
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 14px;
        }

        .event-item:last-child {
            border-bottom: none;
        }

        .event-time {
            color: #657786;
            font-size: 12px;
            min-width: 80px;
        }

        .event-type {
            font-weight: 700;
            color: #1da1f2;
            min-width: 100px;
        }

        .event-detail {
            color: #657786;
            font-size: 12px;
            flex: 1;
            margin-left: 15px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }

        .status-ok {
            color: #17bf63;
        }

        .status-warning {
            color: #ffad1f;
        }

        .status-error {
            color: #e0245e;
        }

        .footer {
            text-align: center;
            padding-top: 20px;
            border-top: 1px solid #38444d;
            color: #657786;
            font-size: 12px;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>🎥 Pi Camera Monitor</h1>
            <span class="timestamp">Updated: <span id="update-time">-</span></span>
        </header>

        <div class="metrics">
            <div class="metric-card">
                <div class="metric-label">Status</div>
                <div class="metric-value"><span id="status" class="status-ok">●</span> Running</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Today's Events</div>
                <div class="metric-value"><span id="events-today">0</span></div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Total Clips</div>
                <div class="metric-value"><span id="clips-total">0</span></div>
            </div>
            <div class="metric-card">
                <div class="metric-label">CPU Usage</div>
                <div class="metric-value"><span id="cpu">0</span><span class="metric-unit">%</span></div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Memory Usage</div>
                <div class="metric-value"><span id="memory">0</span><span class="metric-unit">%</span></div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Disk Free</div>
                <div class="metric-value"><span id="disk">0</span><span class="metric-unit">GB</span></div>
            </div>
        </div>

        <div class="section">
            <h2 class="section-title">Recent Events</h2>
            <div class="event-list" id="event-list">
                <div class="event-item">
                    <span class="event-time">-</span>
                    <span class="event-type">-</span>
                    <span class="event-detail">Loading...</span>
                </div>
            </div>
        </div>

        <div class="footer">
            Pi Camera v0.5.0 • Auto-refresh every 5 seconds
        </div>
    </div>

    <script>
        async function updateDashboard() {
            try {
                const response = await fetch('/api/status');
                const data = await response.json();

                // Update metrics
                document.getElementById('events-today').textContent = data.stats.today_motions || 0;
                document.getElementById('clips-total').textContent = data.stats.total_clips || 0;
                document.getElementById('cpu').textContent = Math.round(data.stats.cpu_percent);
                document.getElementById('memory').textContent = Math.round(data.stats.memory_percent);
                document.getElementById('disk').textContent = Math.round(data.stats.disk_free_gb * 10) / 10;
                document.getElementById('update-time').textContent = new Date().toLocaleTimeString();

                // Update events
                const eventList = document.getElementById('event-list');
                if (data.events.length === 0) {
                    eventList.innerHTML = '<div class="event-item"><span class="event-time">-</span><span class="event-type">-</span><span class="event-detail">No events yet</span></div>';
                } else {
                    eventList.innerHTML = data.events.map(e => `
                        <div class="event-item">
                            <span class="event-time">${e.timestamp}</span>
                            <span class="event-type">${e.type}</span>
                            <span class="event-detail">${e.details}</span>
                        </div>
                    `).join('');
                }
            } catch (error) {
                console.error('Error updating dashboard:', error);
            }
        }

        // Update on load and every 5 seconds
        updateDashboard();
        setInterval(updateDashboard, 5000);
    </script>
</body>
</html>
"""


@app.route('/')
def index():
    """Serve main dashboard."""
    return render_template_string(HTML_TEMPLATE)


@app.route('/api/status')
def api_status():
    """API endpoint for system status."""
    stats = monitor.get_stats()
    events = monitor.load_recent_events()

    return jsonify({
        "stats": stats,
        "events": events,
        "timestamp": datetime.now().isoformat(),
    })


if __name__ == "__main__":
    logger.info("Starting Pi Camera Monitor web server...")
    logger.info("Open http://localhost:5000 in your browser")

    app.run(host='0.0.0.0', port=5000, debug=False)

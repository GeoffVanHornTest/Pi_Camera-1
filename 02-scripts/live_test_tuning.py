#!/usr/bin/env python3
"""Live motion detection with real-time tuning controls.

Streams live video with motion detection overlays and provides a web interface
to adjust config parameters in real-time without restarting.
"""

import threading
import time
from datetime import datetime

import cv2
from flask import Flask, render_template_string, Response, request, jsonify

import camera
import config
import motion_detector
import motion_monitor


app = Flask(__name__)

# Global state
_frame_lock = threading.Lock()
_latest_frame = None
_start_time = time.time()
_frame_num = 0
_motion_count = 0

# Store original defaults before they can be modified
_default_params = {
    'MOTION_THRESHOLD_DAY': config.MOTION_THRESHOLD_DAY,
    'MOTION_THRESHOLD_NIGHT': config.MOTION_THRESHOLD_NIGHT,
    'BRIGHTNESS_THRESHOLD': config.BRIGHTNESS_THRESHOLD,
    'SCENE_CHANGE_THRESHOLD': config.SCENE_CHANGE_THRESHOLD,
    'MIN_BLOB_COHERENCE': config.MIN_BLOB_COHERENCE,
    'MIN_CONSECUTIVE_FRAMES': config.MIN_CONSECUTIVE_FRAMES,
    'INSTANT_STEP_THRESHOLD': config.INSTANT_STEP_THRESHOLD if hasattr(config, 'INSTANT_STEP_THRESHOLD') else 8.0,
}

# Tuning parameters (writable via web UI) - starts as copy of defaults
_tuning_params = dict(_default_params)

_tuning_lock = threading.Lock()


def apply_tuning_params():
    """Apply tuning parameters to config module."""
    with _tuning_lock:
        for key, value in _tuning_params.items():
            if hasattr(config, key):
                setattr(config, key, value)


def capture_frames():
    """Background thread that captures and processes frames."""
    global _latest_frame, _frame_num, _motion_count

    motion_monitor.print_session_header("LIVE MOTION DETECTION TUNING")
    print("Open browser to: http://localhost:5000")
    print("Adjust parameters in real-time and see results immediately")
    print("Press Ctrl+C to stop")
    print("=" * 100)
    print()

    try:
        while True:
            frame = camera.get_frame()
            if frame is None:
                print("ERROR: get_frame() returned None")
                time.sleep(0.1)
                continue

            # Apply current tuning parameters
            apply_tuning_params()

            # Detect motion with current parameters
            motion, _ = motion_detector.detect(frame)

            _frame_num += 1
            if motion:
                _motion_count += 1

            # Calculate metrics
            metrics = motion_monitor.calculate_metrics(frame)
            elapsed_sec = time.time() - _start_time

            # Log event
            motion_monitor.log_terminal_event(_frame_num, motion, metrics, elapsed_sec)

            # Prepare display frame with overlays
            display_frame = motion_monitor.draw_motion_overlays(frame, motion)
            display_frame = motion_monitor.add_text_overlay(
                display_frame, _frame_num, _motion_count, _start_time, metrics
            )

            # Add tuning info overlay
            h, w = display_frame.shape[:2]
            tuning_text = f"TUNING MODE - Thresh(Day): {_tuning_params['MOTION_THRESHOLD_DAY']:.0f} | Coherence: {_tuning_params['MIN_BLOB_COHERENCE']:.2f}"
            cv2.putText(
                display_frame, tuning_text, (10, h - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 1  # Orange
            )

            # Store for web streaming
            with _frame_lock:
                _latest_frame = display_frame

            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\n\nShutdown requested...")
    except Exception as e:
        print(f"ERROR in capture thread: {e}")
        import traceback
        traceback.print_exc()
    finally:
        motion_monitor.print_session_summary(_frame_num, _motion_count, _start_time)


def generate_frames():
    """Generator that yields JPEG frames for streaming."""
    while True:
        with _frame_lock:
            if _latest_frame is None:
                time.sleep(0.03)
                continue
            frame = _latest_frame.copy()

        ret, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ret:
            continue
        frame_bytes = buffer.tobytes()

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n'
               b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n'
               + frame_bytes + b'\r\n')

        time.sleep(0.03)


@app.route('/')
def index():
    """Serve the main page with tuning controls."""
    html = '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Live Motion Detection - Tuning</title>
        <style>
            * { box-sizing: border-box; }
            body {
                font-family: 'Courier New', monospace;
                margin: 0;
                padding: 20px;
                background-color: #0a0a0a;
                color: #0f0;
            }
            .container {
                max-width: 1400px;
                margin: 0 auto;
                display: grid;
                grid-template-columns: 1fr 350px;
                gap: 20px;
            }
            h1 {
                grid-column: 1 / -1;
                text-align: center;
                color: #0f0;
                margin: 0 0 10px 0;
            }
            .video-section {
                background-color: #000;
                border: 3px solid #0f0;
                padding: 10px;
            }
            #stream {
                width: 100%;
                display: block;
                background-color: #000;
            }
            .controls-section {
                background-color: #1a1a1a;
                border: 2px solid #0a0;
                padding: 15px;
                border-radius: 5px;
                overflow-y: auto;
                max-height: 800px;
            }
            .control-group {
                margin-bottom: 20px;
                padding-bottom: 15px;
                border-bottom: 1px solid #333;
            }
            .control-group:last-child {
                border-bottom: none;
            }
            label {
                display: block;
                font-size: 12px;
                color: #0a0;
                margin-bottom: 5px;
                font-weight: bold;
            }
            input[type="range"] {
                width: 100%;
                margin-bottom: 5px;
                cursor: pointer;
            }
            input[type="number"] {
                width: 100%;
                padding: 5px;
                background-color: #222;
                color: #0f0;
                border: 1px solid #0a0;
                font-family: 'Courier New', monospace;
                font-size: 12px;
            }
            .value-display {
                text-align: right;
                font-size: 12px;
                color: #0a0;
                margin-top: 3px;
                font-weight: bold;
            }
            button {
                width: 100%;
                padding: 8px;
                background-color: #0a0;
                color: #000;
                border: none;
                border-radius: 3px;
                font-weight: bold;
                cursor: pointer;
                margin-top: 10px;
                font-family: 'Courier New', monospace;
            }
            button:hover {
                background-color: #0f0;
            }
            .info {
                grid-column: 1 / -1;
                background-color: #1a1a1a;
                border: 1px solid #333;
                padding: 10px;
                font-size: 12px;
                color: #aaa;
                text-align: center;
            }
        </style>
    </head>
    <body>
        <h1>Motion Detection Tuning Console</h1>

        <div class="container">
            <div class="video-section">
                <img id="stream" src="/video_feed" />
            </div>

            <div class="controls-section">
                <div class="control-group">
                    <label for="thresh_day">Motion Threshold (Day)</label>
                    <input type="range" id="thresh_day" min="1000" max="20000" step="100">
                    <div class="value-display" id="thresh_day_val"></div>
                </div>

                <div class="control-group">
                    <label for="thresh_night">Motion Threshold (Night)</label>
                    <input type="range" id="thresh_night" min="1000" max="20000" step="100">
                    <div class="value-display" id="thresh_night_val"></div>
                </div>

                <div class="control-group">
                    <label for="bright_thresh">Brightness Threshold</label>
                    <input type="range" id="bright_thresh" min="20" max="150" step="5">
                    <div class="value-display" id="bright_thresh_val"></div>
                </div>

                <div class="control-group">
                    <label for="scene_change">Scene Change Threshold</label>
                    <input type="range" id="scene_change" min="1" max="50" step="0.5">
                    <div class="value-display" id="scene_change_val"></div>
                </div>

                <div class="control-group">
                    <label for="coherence">Min Blob Coherence</label>
                    <input type="range" id="coherence" min="0.1" max="0.95" step="0.05">
                    <div class="value-display" id="coherence_val"></div>
                </div>

                <div class="control-group">
                    <label for="consecutive">Min Consecutive Frames</label>
                    <input type="range" id="consecutive" min="1" max="10" step="1">
                    <div class="value-display" id="consecutive_val"></div>
                </div>

                <div class="control-group">
                    <label for="instant_step">Instant Step Threshold</label>
                    <input type="range" id="instant_step" min="1" max="20" step="0.5">
                    <div class="value-display" id="instant_step_val"></div>
                </div>

                <button onclick="resetDefaults()">Reset to Defaults</button>
            </div>

            <div class="info">
                Adjust sliders to tune motion detection sensitivity in real-time.
                Changes apply immediately to the detection algorithm.
            </div>
        </div>

        <script>
            const params = [
                {id: 'thresh_day', key: 'MOTION_THRESHOLD_DAY', display: 'thresh_day_val'},
                {id: 'thresh_night', key: 'MOTION_THRESHOLD_NIGHT', display: 'thresh_night_val'},
                {id: 'bright_thresh', key: 'BRIGHTNESS_THRESHOLD', display: 'bright_thresh_val'},
                {id: 'scene_change', key: 'SCENE_CHANGE_THRESHOLD', display: 'scene_change_val'},
                {id: 'coherence', key: 'MIN_BLOB_COHERENCE', display: 'coherence_val'},
                {id: 'consecutive', key: 'MIN_CONSECUTIVE_FRAMES', display: 'consecutive_val'},
                {id: 'instant_step', key: 'INSTANT_STEP_THRESHOLD', display: 'instant_step_val'},
            ];

            // Load initial values
            fetch('/get_params', {cache: 'no-store'})
                .then(r => r.json())
                .then(data => {
                    params.forEach(p => {
                        const elem = document.getElementById(p.id);
                        elem.value = data[p.key];
                        updateDisplay(p);
                    });
                })
                .catch(e => console.error('Failed to load params:', e));

            // Setup sliders
            params.forEach(p => {
                const elem = document.getElementById(p.id);
                elem.addEventListener('input', () => {
                    updateDisplay(p);
                    updateServer(p);
                });
            });

            function updateDisplay(p) {
                const elem = document.getElementById(p.id);
                const display = document.getElementById(p.display);
                if (!elem || !display) {
                    console.error(`Missing element for ${p.id}`);
                    return;
                }
                const val = parseFloat(elem.value);
                const formatted = val.toFixed(val < 10 ? 2 : 0);
                console.log(`updateDisplay ${p.id}: value=${elem.value}, formatted=${formatted}, display=${p.display}`);
                display.textContent = formatted;
                console.log(`After update, display.textContent=${display.textContent}`);
            }

            function updateServer(p) {
                const elem = document.getElementById(p.id);
                fetch('/set_param', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    cache: 'no-store',
                    body: JSON.stringify({key: p.key, value: parseFloat(elem.value)})
                }).catch(e => console.error('Failed to set param:', e));
            }

            function resetDefaults() {
                console.log('Reset button clicked');
                fetch('/reset_params', {
                    method: 'POST',
                    cache: 'no-store',
                    headers: {'Content-Type': 'application/json'}
                })
                    .then(r => {
                        console.log('Reset response status:', r.status);
                        if (!r.ok) throw new Error('Reset failed: ' + r.status);
                        return r.json();
                    })
                    .then(data => {
                        console.log('Reset data received:', JSON.stringify(data));
                        params.forEach(p => {
                            const elem = document.getElementById(p.id);
                            const newValue = parseFloat(data[p.key]);
                            console.log(`Resetting ${p.id}: old=${elem.value} new=${newValue}`);
                            elem.value = newValue;
                            elem.dispatchEvent(new Event('change', { bubbles: true }));
                            updateDisplay(p);
                        });
                        console.log('Reset complete');
                    })
                    .catch(e => {
                        console.error('Reset error:', e);
                        alert('Reset failed: ' + e.message);
                    });
            }
        </script>
    </body>
    </html>
    '''
    return render_template_string(html)


@app.route('/video_feed')
def video_feed():
    """Stream video frames as MJPEG."""
    return Response(generate_frames(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/get_params')
def get_params():
    """Get current tuning parameters."""
    with _tuning_lock:
        return jsonify(_tuning_params)


@app.route('/set_param', methods=['POST'])
def set_param():
    """Set a tuning parameter."""
    data = request.json
    key = data.get('key')
    value = data.get('value')

    if key in _tuning_params:
        with _tuning_lock:
            _tuning_params[key] = value
        print(f"[TUNING] Updated {key} = {value}")
        return jsonify({'status': 'ok'})

    return jsonify({'status': 'error', 'message': f'Unknown parameter: {key}'})


@app.route('/reset_params', methods=['POST'])
def reset_params():
    """Reset parameters to config defaults."""
    global _tuning_params

    with _tuning_lock:
        _tuning_params = dict(_default_params)

    print("[TUNING] Reset all parameters to defaults")
    return jsonify(_tuning_params)


if __name__ == "__main__":
    capture_thread = threading.Thread(target=capture_frames, daemon=True)
    capture_thread.start()

    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)

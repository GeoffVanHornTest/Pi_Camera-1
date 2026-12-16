#!/usr/bin/env python3
"""Live motion detection monitoring for validation testing.

Runs motion detection in real-time on the camera feed. Streams video with
motion overlays to a web browser and logs events to the terminal.
"""

import threading
import time

import cv2
from flask import Flask, render_template_string, Response

import camera
import motion_detector
import motion_monitor


app = Flask(__name__)

# Global state
_frame_lock = threading.Lock()
_latest_frame = None
_start_time = time.time()
_frame_num = 0
_motion_count = 0


def capture_frames():
    """Background thread that captures and processes frames."""
    global _latest_frame, _frame_num, _motion_count

    motion_monitor.print_session_header("LIVE MOTION DETECTION MONITOR (Web Browser)")
    print("Open browser to: http://localhost:5000")
    print("Terminal: Logs motion events and periodic frame count")
    print("Press Ctrl+C to stop")
    print("=" * 70)
    print()

    try:
        while True:
            frame = camera.get_frame()
            if frame is None:
                print("ERROR: get_frame() returned None")
                time.sleep(0.1)
                continue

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
    """Serve the main page."""
    html = '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Live Motion Detection</title>
        <style>
            body {
                font-family: Arial, sans-serif;
                margin: 0;
                padding: 20px;
                background-color: #1a1a1a;
                color: #fff;
            }
            h1 { text-align: center; color: #0f0; }
            .container { max-width: 1200px; margin: 0 auto; }
            #video-container {
                position: relative;
                width: 100%;
                max-width: 1024px;
                margin: 20px auto;
                background-color: #000;
                border: 3px solid #333;
            }
            #stream { width: 100%; display: block; }
            .info {
                text-align: center;
                margin-top: 20px;
                font-size: 14px;
                color: #aaa;
            }
            .status {
                text-align: center;
                padding: 10px;
                margin: 10px 0;
                background-color: #222;
                border-radius: 5px;
                border: 1px solid #444;
            }
        </style>
    </head>
    <body>
        <h1>Live Motion Detection Monitor</h1>
        <div class="container">
            <div class="status">
                Stream updates every frame with motion detection.
                <strong>Red border = motion detected</strong>
            </div>
            <div id="video-container">
                <img id="stream" src="/video_feed" />
            </div>
            <div class="info">
                <p>Auto-streaming live from camera</p>
                <p>Close browser to stop</p>
            </div>
        </div>
    </body>
    </html>
    '''
    return render_template_string(html)


@app.route('/video_feed')
def video_feed():
    """Stream video frames as MJPEG."""
    return Response(generate_frames(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


if __name__ == "__main__":
    capture_thread = threading.Thread(target=capture_frames, daemon=True)
    capture_thread.start()

    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)

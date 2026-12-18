#!/usr/bin/env python3
"""Live motion detection with CSV logging and video recording.

Combines live web streaming with:
- Frame-level CSV logging (motion, brightness, environment)
- Continuous video recording to MP4
- Real-time web display with motion overlays
"""

import csv
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
from flask import Flask, render_template_string, Response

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

# Recording state
_results_dir = None
_csv_file = None
_csv_writer = None
_video_writer = None
_video_path = None


def initialize_recording(results_base_dir="/home/pi/pi_camera_live_tests"):
    """Initialize recording directories and files."""
    global _results_dir, _csv_file, _csv_writer, _video_writer, _video_path

    results_base = Path(results_base_dir)
    results_base.mkdir(parents=True, exist_ok=True)

    # Create session directory with timestamp
    test_start = datetime.now()
    session_name = f"{test_start.strftime('%Y%m%d_%H%M%S')}_live_test"
    _results_dir = results_base / session_name
    _results_dir.mkdir(parents=True, exist_ok=True)

    # Initialize CSV
    csv_path = _results_dir / "detections.csv"
    _csv_file = open(csv_path, 'w', newline='')
    _csv_writer = csv.DictWriter(
        _csv_file,
        fieldnames=[
            'timestamp', 'frame_number', 'elapsed_seconds', 'motion_detected',
            'env', 'luma', 'blue', 'scene_change', 'gate_decision'
        ]
    )
    _csv_writer.writeheader()

    # Initialize video writer
    frame_width = config.RESOLUTION[0] if hasattr(config, 'RESOLUTION') else 1280
    frame_height = config.RESOLUTION[1] if hasattr(config, 'RESOLUTION') else 720

    # Try MJPEG (Motion JPEG) - more robust with OpenCV, uses AVI container
    fourcc_primary = cv2.VideoWriter_fourcc(*'MJPG')
    _video_path = _results_dir / "recording.avi"
    _video_writer = cv2.VideoWriter(
        str(_video_path), fourcc_primary, config.FPS, (frame_width, frame_height)
    )

    codec_used = 'MJPG'
    if not _video_writer.isOpened():
        print(f"WARNING: MJPG codec failed, trying mp4v...")
        # mp4v requires MP4 container
        _video_path = _results_dir / "recording.mp4"
        fourcc_fallback = cv2.VideoWriter_fourcc(*'mp4v')
        _video_writer = cv2.VideoWriter(
            str(_video_path), fourcc_fallback, config.FPS, (frame_width, frame_height)
        )
        codec_used = 'mp4v'

    if not _video_writer.isOpened():
        print(f"ERROR: Failed to open VideoWriter for {_video_path}")
        print(f"  Tried: MJPG, mp4v")
        print(f"  Dims: {frame_width}x{frame_height} @ {config.FPS} FPS")
        print("  Check: codec availability, resolution, FPS, write permissions")
        raise RuntimeError(f"Cannot open VideoWriter: {_video_path}")

    print(f"[Recording] VideoWriter opened successfully with {codec_used}")
    print(f"  Dims: {frame_width}x{frame_height}")
    print(f"  FPS: {config.FPS}")

    print(f"Recording to: {_results_dir}")
    print(f"  Video: {frame_width}x{frame_height} @ {config.FPS} FPS, codec: mp4v")
    return _results_dir


def log_frame_to_csv(motion, metrics):
    """Log frame data to CSV."""
    global _csv_writer, _csv_file

    if _csv_writer is None:
        return

    elapsed = time.time() - _start_time
    _csv_writer.writerow({
        'timestamp': datetime.now().isoformat(),
        'frame_number': _frame_num,
        'elapsed_seconds': f'{elapsed:.1f}',
        'motion_detected': motion,
        'env': motion_detector.get_current_env(),
        'luma': f'{metrics["luma_mean"]:.1f}',
        'blue': f'{metrics["blue_mean"]:.1f}',
        'scene_change': '0.0',
        'gate_decision': 'PASS' if motion else 'GATE'
    })
    _csv_file.flush()


def capture_frames(max_duration_sec=None):
    """Background thread that captures and processes frames.

    Args:
        max_duration_sec: Optional max duration in seconds (None = run until Ctrl+C)
    """
    global _latest_frame, _frame_num, _motion_count, _video_writer

    motion_monitor.print_session_header("LIVE MOTION DETECTION WITH RECORDING")
    print("Open browser to: http://localhost:5000")
    print(f"Results saved to: {_results_dir}")
    if max_duration_sec:
        print(f"Duration limit: {max_duration_sec/60:.0f} minutes")
    print("Press Ctrl+C to stop")
    print("=" * 70)
    print()

    try:
        while True:
            if max_duration_sec and (time.time() - _start_time) > max_duration_sec:
                print(f"\nDuration limit reached ({max_duration_sec/60:.0f} min). Shutting down...")
                break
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

            # Log to CSV
            log_frame_to_csv(motion, metrics)

            # Terminal output
            motion_monitor.log_terminal_event(_frame_num, motion, metrics, elapsed_sec)

            # Prepare display frame with overlays
            display_frame = motion_monitor.draw_motion_overlays(frame, motion)
            display_frame = motion_monitor.add_text_overlay(
                display_frame, _frame_num, _motion_count, _start_time, metrics
            )

            # Write to video file with error checking
            if _video_writer is not None:
                # Ensure frame is in BGR format and correct type
                if display_frame.dtype != 'uint8':
                    display_frame = display_frame.astype('uint8')

                success = _video_writer.write(display_frame)
                if not success:
                    if _frame_num <= 3:
                        h, w = display_frame.shape[:2]
                        print(f"WARNING: Frame {_frame_num} write failed")
                        print(f"  Frame shape: {display_frame.shape}, dtype: {display_frame.dtype}")
                        print(f"  Expected dims: {config.RESOLUTION}")
                        print(f"  Is opened: {_video_writer.isOpened()}")
                    # Don't exit, just warn and continue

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
        close_recording()


def close_recording():
    """Close and verify CSV and video files."""
    global _csv_file, _video_writer

    # Close CSV
    if _csv_file:
        _csv_file.close()
        print("[Recording] CSV file closed")

    # Release video writer with verification
    if _video_writer:
        success = _video_writer.release()
        if success:
            print("[Recording] VideoWriter released successfully")
        else:
            print("[Recording] WARNING: VideoWriter.release() returned False")

        # Verify file exists and has content
        if _video_path.exists():
            file_size_mb = _video_path.stat().st_size / (1024 * 1024)
            print(f"[Recording] Video file: {_video_path.name} ({file_size_mb:.1f} MB)")

            # If MP4 format, remux with ffmpeg to ensure proper container finalization
            if _video_path.suffix.lower() == '.mp4':
                temp_path = _video_path.parent / f"{_video_path.stem}_temp.mp4"
                try:
                    print("[Recording] Finalizing MP4 container with ffmpeg...")
                    result = subprocess.run(
                        ['ffmpeg', '-i', str(_video_path), '-c', 'copy', '-y', str(temp_path)],
                        capture_output=True, text=True, timeout=120
                    )
                    if result.returncode == 0:
                        _video_path.unlink()
                        temp_path.rename(_video_path)
                        print("[Recording] MP4 remuxed successfully")
                    else:
                        print("[Recording] ffmpeg remux failed")
                except Exception as e:
                    print(f"[Recording] Could not remux MP4: {e}")

            # Verify it's a valid MP4
            try:
                result = subprocess.run(
                    ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration',
                     '-of', 'default=noprint_wrappers=1:nokey=1:noquote=1',
                     str(_video_path)],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    duration = float(result.stdout.strip())
                    print(f"[Recording] Valid MP4 video: {duration:.1f}s duration")
                else:
                    print(f"[Recording] INVALID MP4 - ffprobe failed")
            except Exception as e:
                print(f"[Recording] Could not verify MP4: {e}")
        else:
            print(f"[Recording] ✗ ERROR: Video file not found: {_video_path}")

    extra_info = f"Results saved to: {_results_dir}"
    if _video_path:
        extra_info += f"\nVideo: {_video_path.name}"
    motion_monitor.print_session_summary(_frame_num, _motion_count, _start_time, extra_info)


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
        <title>Live Motion Detection (Recording)</title>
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
            .recording {
                background-color: #440000;
                border-color: #ff0000;
                color: #ff6666;
                font-weight: bold;
            }
        </style>
    </head>
    <body>
        <h1>Live Motion Detection Monitor (Recording)</h1>
        <div class="container">
            <div class="status recording">
                🔴 RECORDING - Results saved to CSV and video file
                <br>Yellow = background | Green boxes = motion | Red border = detected
            </div>
            <div id="video-container">
                <img id="stream" src="/video_feed" />
            </div>
            <div class="info">
                <p>Auto-streaming live from camera with simultaneous recording</p>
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
    import sys
    from werkzeug.serving import make_server

    # Parse --duration=N (N in minutes)
    max_duration = None
    for arg in sys.argv[1:]:
        if arg.startswith('--duration='):
            max_duration = int(arg.split('=')[1]) * 60  # Convert to seconds

    initialize_recording()

    # Create Flask server in a separate thread
    server = make_server('0.0.0.0', 5000, app)
    flask_thread = threading.Thread(target=server.serve_forever, daemon=True)
    flask_thread.start()

    # Start capture thread
    capture_thread = threading.Thread(target=capture_frames, args=(max_duration,), daemon=False)
    capture_thread.start()

    # Wait for capture to complete
    capture_thread.join()

    # Shutdown Flask server
    server.shutdown()
    close_recording()

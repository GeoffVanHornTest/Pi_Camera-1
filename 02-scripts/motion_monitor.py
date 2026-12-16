#!/usr/bin/env python3
"""Shared motion detection monitoring utilities.

Common functions for live_test.py and live_test_with_recording.py to avoid
code duplication. Handles frame capture, visualization, and metrics.
"""

from datetime import datetime
import time

import cv2
import numpy as np

import camera
import config
import motion_detector


# Track previous luma for scene_change calculation
_prev_luma = -1.0


def classify_brightness(frame):
    """Classify frame brightness as day or night.

    Args:
        frame: BGR image array

    Returns:
        str: "DAY" or "NIGHT"
    """
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    brightness = np.mean(gray)
    return "DAY" if brightness > config.BRIGHTNESS_THRESHOLD else "NIGHT"


def calculate_metrics(frame):
    """Calculate brightness metrics for the frame.

    Args:
        frame: BGR image array

    Returns:
        dict: Metrics including luma, blue, env, scene_change
    """
    global _prev_luma

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    brightness = np.mean(gray)

    b, g, r = cv2.split(frame)
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    luma_mean = np.mean(luma)
    blue_mean = np.mean(b)
    brightness_class = "DAY" if brightness > config.BRIGHTNESS_THRESHOLD else "NIGHT"

    # Calculate scene change (frame-to-frame brightness delta)
    scene_change = 0.0
    if _prev_luma >= 0:
        scene_change = abs(luma_mean - _prev_luma)
    _prev_luma = luma_mean

    # Get environment classification from motion_detector
    env = "UNKNOWN"
    if hasattr(motion_detector, '_env_classifier'):
        env = motion_detector._env_classifier.get_current_env()

    return {
        'brightness': brightness,
        'luma_mean': luma_mean,
        'blue_mean': blue_mean,
        'brightness_class': brightness_class,
        'scene_change': scene_change,
        'env': env,
    }


def draw_motion_overlays(frame, motion):
    """Draw motion detection overlays on frame.

    Args:
        frame: BGR image array
        motion: Boolean, True if motion detected

    Returns:
        frame with overlays drawn
    """
    display_frame = frame.copy()

    # Get foreground mask and draw overlays
    fg_mask = motion_detector.get_fg_mask()
    if fg_mask is not None and fg_mask.size > 0:
        # Create background mask (invert foreground)
        bg_mask = cv2.bitwise_not(fg_mask)

        # Draw background areas in semi-transparent yellow
        bg_overlay = display_frame.copy()
        bg_overlay[bg_mask > 0] = [0, 255, 255]  # Yellow in BGR
        display_frame = cv2.addWeighted(display_frame, 0.7, bg_overlay, 0.3, 0)

        # Draw foreground contours with green boxes
        contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            area = cv2.contourArea(contour)
            if area > config.MOTION_THRESHOLD_DAY * 0.1:
                x, y, w_box, h_box = cv2.boundingRect(contour)
                cv2.rectangle(display_frame, (x, y), (x + w_box, y + h_box), (0, 255, 0), 2)

    if motion:
        h, w = display_frame.shape[:2]
        cv2.rectangle(display_frame, (0, 0), (w - 1, h - 1), (0, 0, 255), 3)

    return display_frame


def add_text_overlay(frame, frame_num, motion_count, start_time, metrics):
    """Add text overlay with metrics to frame.

    Args:
        frame: BGR image array (will be modified)
        frame_num: Frame counter
        motion_count: Total motion events detected
        start_time: Timestamp when monitoring started
        metrics: Dict from calculate_metrics()

    Returns:
        frame with text overlay added
    """
    display_frame = frame.copy()
    h, w = display_frame.shape[:2]

    elapsed = time.time() - start_time
    fps = frame_num / elapsed if elapsed > 0 else 0

    text_lines = [
        f"Frame: {frame_num} | FPS: {fps:.1f}",
        f"Motion Events: {motion_count} | Brightness: {metrics['brightness_class']}",
        f"Uptime: {elapsed:.1f}s",
        f"Luma: {metrics['luma_mean']:.1f} | Blue: {metrics['blue_mean']:.1f}",
    ]

    for i, text in enumerate(text_lines):
        y = 30 + (i * 25)
        cv2.putText(
            display_frame, text, (10, y),
            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1
        )

    return display_frame


def log_terminal_event(frame_num, motion, metrics, elapsed_sec):
    """Log motion event to terminal with all CSV fields.

    Args:
        frame_num: Frame counter
        motion: Boolean, True if motion detected
        metrics: Dict from calculate_metrics()
        elapsed_sec: Seconds since start
    """
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    gate_decision = "PASS" if motion else "GATE"

    if motion:
        print(
            f"[{timestamp}] MOTION | F:{frame_num:5d} {elapsed_sec:7.1f}s | "
            f"Env:{metrics['env']:12s} | Luma:{metrics['luma_mean']:6.1f} "
            f"Blue:{metrics['blue_mean']:6.1f} ΔBr:{metrics['scene_change']:5.1f} | "
            f"{gate_decision}"
        )
    else:
        if frame_num % 50 == 0:
            print(
                f"[{timestamp}] Running | F:{frame_num:5d} {elapsed_sec:7.1f}s | "
                f"Env:{metrics['env']:12s} | Luma:{metrics['luma_mean']:6.1f} "
                f"Blue:{metrics['blue_mean']:6.1f} ΔBr:{metrics['scene_change']:5.1f} | "
                f"{gate_decision}"
            )


def print_session_header(test_name="MOTION DETECTION MONITOR"):
    """Print session startup header.

    Args:
        test_name: Name of the test session
    """
    print("=" * 100)
    print(test_name)
    print("=" * 100)
    print(f"Config:")
    print(f"  BRIGHTNESS_THRESHOLD: {config.BRIGHTNESS_THRESHOLD}")
    print(f"  MOTION_THRESHOLD_DAY: {config.MOTION_THRESHOLD_DAY} px²")
    print(f"  MOTION_THRESHOLD_NIGHT: {config.MOTION_THRESHOLD_NIGHT} px²")
    print(f"  SCENE_CHANGE_THRESHOLD: {config.SCENE_CHANGE_THRESHOLD}")
    print(f"  MIN_BLOB_COHERENCE: {config.MIN_BLOB_COHERENCE}")
    print(f"  MIN_CONSECUTIVE_FRAMES: {config.MIN_CONSECUTIVE_FRAMES}")
    print("=" * 100)


def print_session_summary(frame_num, motion_count, start_time, extra_info=""):
    """Print session completion summary.

    Args:
        frame_num: Total frames processed
        motion_count: Total motion events detected
        start_time: Timestamp when monitoring started
        extra_info: Additional info to print (e.g., file paths)
    """
    elapsed = time.time() - start_time
    print("\n" + "=" * 100)
    print("SESSION COMPLETE")
    print("=" * 100)
    print(f"Duration: {elapsed:.1f}s")
    print(f"Frames processed: {frame_num}")
    print(f"Motion events: {motion_count}")
    if frame_num > 0:
        print(f"Average FPS: {frame_num / elapsed:.1f}")
    if extra_info:
        print(extra_info)
    print("=" * 100)

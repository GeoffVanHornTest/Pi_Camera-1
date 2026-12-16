#!/usr/bin/env python3
"""Validate motion detection accuracy by comparing multiple detection methods."""

import csv
import sys
from pathlib import Path

import cv2
import numpy as np


def frame_difference_detection(prev_frame, curr_frame, threshold=15):
    """Detect motion using frame difference (SAD - Sum of Absolute Differences)."""
    if prev_frame is None:
        return False

    gray_prev = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
    gray_curr = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2GRAY)

    diff = cv2.absdiff(gray_prev, gray_curr)
    sad = np.sum(diff)

    return sad > threshold


def optical_flow_detection(prev_frame, curr_frame, threshold=0.5):
    """Detect motion using optical flow (Farneback algorithm)."""
    if prev_frame is None:
        return False

    gray_prev = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
    gray_curr = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2GRAY)

    flow = cv2.calcOpticalFlowFarneback(gray_prev, gray_curr, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    magnitude, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])

    mean_magnitude = np.mean(magnitude)
    return mean_magnitude > threshold


def scene_change_detection(prev_frame, curr_frame, threshold=5.0):
    """Detect motion using scene change (brightness change)."""
    if prev_frame is None:
        return False

    # Convert to LAB for perceptual brightness
    lab_prev = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2LAB)
    lab_curr = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2LAB)

    # Compare L (lightness) channel
    luma_prev = np.mean(lab_prev[:, :, 0])
    luma_curr = np.mean(lab_curr[:, :, 0])

    brightness_delta = abs(luma_prev - luma_curr)
    return brightness_delta > threshold


def majority_vote(methods_results):
    """2-out-of-3 voting for motion detection."""
    votes = sum(methods_results)
    return votes >= 2


def validate_detection(test_dir):
    """Validate motion detection by comparing multiple methods against CSV."""
    test_path = Path(test_dir)

    csv_path = test_path / "detections.csv"
    video_path = None

    # Find video file (AVI or MP4)
    if (test_path / "recording.avi").exists():
        video_path = test_path / "recording.avi"
    elif (test_path / "recording.mp4").exists():
        video_path = test_path / "recording.mp4"
    else:
        print("ERROR: No video file found (recording.avi or recording.mp4)")
        return

    if not csv_path.exists():
        print(f"ERROR: No CSV file found: {csv_path}")
        return

    print(f"\n{'='*70}")
    print(f"VALIDATING: {test_path.name}")
    print(f"{'='*70}")
    print(f"Video: {video_path.name}")
    print(f"CSV: {csv_path.name}\n")

    # Read CSV
    csv_data = {}
    with open(csv_path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            frame_num = int(row['frame_number'])
            csv_data[frame_num] = row['motion_detected'].lower() == 'true'

    # Open video
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print(f"ERROR: Could not open video: {video_path}")
        return

    frame_num = 0
    prev_frame = None
    tp = tn = fp = fn = 0

    report_rows = [['frame_number', 'csv_motion', 'frame_diff', 'optical_flow',
                    'scene_change', 'validator_vote', 'match']]

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_num += 1

        if frame_num not in csv_data:
            prev_frame = frame
            continue

        csv_motion = csv_data[frame_num]

        # Run detection methods
        fd_result = frame_difference_detection(prev_frame, frame)
        of_result = optical_flow_detection(prev_frame, frame)
        sc_result = scene_change_detection(prev_frame, frame)

        # Vote
        validator_motion = majority_vote([fd_result, of_result, sc_result])

        # Compare
        match = validator_motion == csv_motion

        # Update metrics
        if csv_motion and validator_motion:
            tp += 1
        elif not csv_motion and not validator_motion:
            tn += 1
        elif csv_motion and not validator_motion:
            fn += 1
        else:  # not csv_motion and validator_motion
            fp += 1

        # Log frame-level data
        report_rows.append([
            str(frame_num),
            str(csv_motion),
            str(fd_result),
            str(of_result),
            str(sc_result),
            str(validator_motion),
            str(match)
        ])

        prev_frame = frame

    cap.release()

    # Calculate metrics
    total = tp + tn + fp + fn
    if total > 0:
        accuracy = (tp + tn) / total
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0
        f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0
    else:
        accuracy = precision = recall = f1 = 0

    # Print results
    print(f"Results:")
    print(f"  Total frames: {total}")
    print(f"  True Positives:  {tp}")
    print(f"  True Negatives:  {tn}")
    print(f"  False Positives: {fp}")
    print(f"  False Negatives: {fn}")
    print(f"\nMetrics:")
    print(f"  Accuracy:  {accuracy:.3f}")
    print(f"  Precision: {precision:.3f}")
    print(f"  Recall:    {recall:.3f}")
    print(f"  F1 Score:  {f1:.3f}")
    print()

    # Write report
    report_path = test_path / "validation_report.csv"
    with open(report_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerows(report_rows)

    print(f"Report saved to: {report_path}")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Usage: python {sys.argv[0]} <test_directory>")
        sys.exit(1)

    test_dir = sys.argv[1]
    validate_detection(test_dir)

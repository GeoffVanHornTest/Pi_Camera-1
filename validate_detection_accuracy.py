#!/usr/bin/env python3
"""Validate motion detection accuracy using multi-method voting.

Compares CSV detection results against three independent validators:
1. Frame differencing (sum of absolute differences)
2. Optical flow (Farneback)
3. Scene change detection (brightness delta)

Uses 2-out-of-3 voting to determine ground truth motion, then compares
against CSV's motion_detected column to report accuracy metrics.

Usage:
    python validate_detection_accuracy.py <path_to_test_results_dir>

Example:
    python validate_detection_accuracy.py /home/pi/pi_camera_live_tests/20261216_120000_live_test/
"""

import csv
import sys
from pathlib import Path

import cv2
import numpy as np


class MotionValidator:
    """Multi-method motion validator with voting logic."""

    def __init__(self, video_path, csv_path, frame_diff_threshold=15, flow_threshold=0.5, brightness_threshold=5.0):
        """Initialize validator.

        Args:
            video_path: Path to MP4 video file
            csv_path: Path to detections.csv from field_test_runner
            frame_diff_threshold: SAD threshold for frame differencing
            flow_threshold: Magnitude threshold for optical flow
            brightness_threshold: Luma delta threshold for scene change
        """
        self.video_path = Path(video_path)
        self.csv_path = Path(csv_path)
        self.frame_diff_threshold = frame_diff_threshold
        self.flow_threshold = flow_threshold
        self.brightness_threshold = brightness_threshold

        self.results = []
        self.stats = {
            'total_frames': 0,
            'true_positives': 0,
            'true_negatives': 0,
            'false_positives': 0,
            'false_negatives': 0,
        }

    def load_csv_detections(self):
        """Load motion_detected column from CSV."""
        detections = {}
        try:
            with open(self.csv_path, 'r') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    frame_num = int(row['frame_number'])
                    detected = row['motion_detected'].lower() == 'true'
                    detections[frame_num] = detected
            return detections
        except Exception as e:
            print(f"Error loading CSV: {e}")
            return {}

    def method_frame_differencing(self, prev_frame, curr_frame):
        """Method 1: Frame differencing using SAD."""
        if prev_frame is None:
            return False

        gray_prev = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
        gray_curr = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2GRAY)

        diff = cv2.absdiff(gray_prev, gray_curr)
        sad = np.sum(diff)

        # Normalize by frame size
        frame_size = gray_curr.shape[0] * gray_curr.shape[1]
        normalized_sad = sad / frame_size

        return normalized_sad > self.frame_diff_threshold

    def method_optical_flow(self, prev_frame, curr_frame):
        """Method 2: Optical flow using Farneback."""
        if prev_frame is None:
            return False

        gray_prev = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
        gray_curr = cv2.cvtColor(curr_frame, cv2.COLOR_BGR2GRAY)

        flow = cv2.calcOpticalFlowFarneback(
            gray_prev, gray_curr, None, 0.5, 3, 15, 3, 5, 1.2, 0
        )

        # Calculate magnitude of flow
        magnitude, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])

        # Check if significant motion exists
        mean_magnitude = np.mean(magnitude)
        return mean_magnitude > self.flow_threshold

    def method_scene_change(self, prev_frame, curr_frame):
        """Method 3: Scene change detection based on brightness."""
        if prev_frame is None:
            return False

        # Calculate luma for both frames
        def get_luma(frame):
            b, g, r = cv2.split(frame)
            luma = 0.299 * r + 0.587 * g + 0.114 * b
            return np.mean(luma)

        prev_luma = get_luma(prev_frame)
        curr_luma = get_luma(curr_frame)

        delta = abs(curr_luma - prev_luma)
        return delta > self.brightness_threshold

    def voting_consensus(self, method1, method2, method3):
        """2-out-of-3 voting: return True if at least 2 methods detect motion."""
        votes = sum([method1, method2, method3])
        return votes >= 2

    def validate(self):
        """Run validation on video against CSV."""
        print(f"Loading video: {self.video_path}")
        cap = cv2.VideoCapture(str(self.video_path))

        if not cap.isOpened():
            print(f"ERROR: Cannot open video {self.video_path}")
            return False

        print(f"Loading CSV: {self.csv_path}")
        csv_detections = self.load_csv_detections()

        if not csv_detections:
            print("ERROR: No detections loaded from CSV")
            return False

        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        print(f"Video: {total_frames} frames @ {fps} FPS")
        print(f"CSV: {len(csv_detections)} entries")
        print("\nValidating frames...")

        prev_frame = None
        frame_num = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            frame_num += 1
            self.stats['total_frames'] += 1

            # Run three validation methods
            m1_result = self.method_frame_differencing(prev_frame, frame)
            m2_result = self.method_optical_flow(prev_frame, frame)
            m3_result = self.method_scene_change(prev_frame, frame)

            # Consensus: 2-out-of-3
            validator_consensus = self.voting_consensus(m1_result, m2_result, m3_result)

            # CSV says
            csv_detected = csv_detections.get(frame_num, False)

            # Compare and tally
            if csv_detected and validator_consensus:
                self.stats['true_positives'] += 1
                result_type = "TP"
            elif not csv_detected and not validator_consensus:
                self.stats['true_negatives'] += 1
                result_type = "TN"
            elif csv_detected and not validator_consensus:
                self.stats['false_negatives'] += 1
                result_type = "FN"
            elif not csv_detected and validator_consensus:
                self.stats['false_positives'] += 1
                result_type = "FP"

            self.results.append({
                'frame': frame_num,
                'csv_detected': csv_detected,
                'diff_detected': m1_result,
                'flow_detected': m2_result,
                'scene_detected': m3_result,
                'consensus': validator_consensus,
                'result_type': result_type,
            })

            if frame_num % 100 == 0:
                print(f"  Frame {frame_num}/{total_frames}...")

            prev_frame = frame

        cap.release()
        return True

    def print_report(self):
        """Print validation report."""
        tp = self.stats['true_positives']
        tn = self.stats['true_negatives']
        fp = self.stats['false_positives']
        fn = self.stats['false_negatives']
        total = self.stats['total_frames']

        accuracy = (tp + tn) / total if total > 0 else 0
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0
        f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0

        print("\n" + "=" * 70)
        print("VALIDATION REPORT")
        print("=" * 70)
        print(f"\nTotal frames analyzed: {total}")
        print(f"\nResults:")
        print(f"  True Positives (TP):   {tp:5d}  (detected, validators agree)")
        print(f"  True Negatives (TN):   {tn:5d}  (not detected, validators agree)")
        print(f"  False Positives (FP):  {fp:5d}  (detected, but validators disagree)")
        print(f"  False Negatives (FN):  {fn:5d}  (not detected, but validators found motion)")

        print(f"\nAccuracy Metrics:")
        print(f"  Accuracy:  {accuracy:.1%}  (TP+TN) / Total")
        print(f"  Precision: {precision:.1%}  TP / (TP+FP) — % of detections that are correct")
        print(f"  Recall:    {recall:.1%}  TP / (TP+FN) — % of real motion that was detected")
        print(f"  F1 Score:  {f1:.3f}  (Harmonic mean of precision and recall)")

        print(f"\nInterpretation:")
        if accuracy > 0.95:
            print("  ✓ Excellent detection accuracy")
        elif accuracy > 0.90:
            print("  ✓ Good detection accuracy")
        elif accuracy > 0.80:
            print("  ⚠ Moderate accuracy - some mismatches")
        else:
            print("  ✗ Poor accuracy - significant mismatches")

        if fp > tp * 0.1:
            print(f"  ⚠ High false positive rate ({fp} vs {tp} TP)")
        if fn > tp * 0.1:
            print(f"  ⚠ High false negative rate ({fn} vs {tp} TP)")

        print("\n" + "=" * 70)

    def save_detailed_report(self, output_path=None):
        """Save detailed frame-by-frame report to CSV."""
        if output_path is None:
            output_path = self.csv_path.parent / "validation_report.csv"

        try:
            with open(output_path, 'w', newline='') as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=['frame', 'csv_detected', 'diff_detected', 'flow_detected',
                               'scene_detected', 'consensus', 'result_type']
                )
                writer.writeheader()
                writer.writerows(self.results)
            print(f"\nDetailed report saved to: {output_path}")
        except Exception as e:
            print(f"Error saving report: {e}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    results_dir = Path(sys.argv[1])

    # Find video and CSV
    video_path = results_dir / "recording.mp4"
    csv_path = results_dir / "detections.csv"

    if not video_path.exists():
        print(f"ERROR: Video not found: {video_path}")
        sys.exit(1)

    if not csv_path.exists():
        print(f"ERROR: CSV not found: {csv_path}")
        sys.exit(1)

    print(f"Test results directory: {results_dir}")

    # Create validator and run
    validator = MotionValidator(video_path, csv_path)

    if validator.validate():
        validator.print_report()
        validator.save_detailed_report()
    else:
        print("Validation failed")
        sys.exit(1)


if __name__ == "__main__":
    main()

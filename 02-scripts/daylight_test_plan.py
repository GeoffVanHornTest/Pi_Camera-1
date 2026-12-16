#!/usr/bin/env python3
"""Day-long validation test plan across lighting conditions.

Schedule 1-hour recording tests at intervals throughout the day to validate
motion detection performance as lighting changes (sunrise to sunset).

Today: 2026-12-16
Sunrise: 09:44, Sunset: 17:13 (5:13 PM)

Test schedule (1 hour each):
- 09:00  Early morning (pre-sunrise, twilight)
- 11:00  Mid-morning (early daylight)
- 13:00  Midday (peak daylight)
- 15:00  Afternoon (late daylight)
- 17:00  Evening (post-sunset, twilight)

Each test produces:
- recording.mp4 (video with overlays)
- detections.csv (frame-level detection data)

Then validate each with validate_detection_accuracy.py and compare results.

Usage:
    python daylight_test_plan.py --run     # Run the full test plan
    python daylight_test_plan.py --analyze # Analyze existing results
    python daylight_test_plan.py --compare # Compare all results
"""

import argparse
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path


# Test schedule (time, name)
TEST_SCHEDULE = [
    ("09:00", "early_morning_pretwilight"),
    ("11:00", "midmorning_daylight"),
    ("13:00", "midday_peak"),
    ("15:00", "afternoon_daylight"),
    ("17:00", "evening_posttwillight"),
]

DURATION_MINUTES = 60
RESULTS_BASE_DIR = Path("/home/pi/pi_camera_live_tests")
SCRIPTS_DIR = Path("/home/pi/Desktop/PI_Camera/02-scripts")


def parse_time(time_str):
    """Parse HH:MM string to datetime today."""
    hour, minute = map(int, time_str.split(':'))
    today = datetime.now().date()
    return datetime.combine(today, datetime.min.time()).replace(hour=hour, minute=minute)


def run_test(test_time, test_name):
    """Run a single recording test at specified time."""
    scheduled = parse_time(test_time)
    now = datetime.now()

    print(f"\n{'='*70}")
    print(f"TEST: {test_name}")
    print(f"{'='*70}")
    print(f"Scheduled: {scheduled.strftime('%H:%M')}")
    print(f"Current:   {now.strftime('%H:%M')}")

    if scheduled > now:
        wait_seconds = (scheduled - now).total_seconds()
        wait_minutes = wait_seconds / 60
        print(f"Waiting {wait_minutes:.1f} minutes until test time...")
        print(f"Press Ctrl+C to skip this test\n")

        try:
            time.sleep(wait_seconds)
        except KeyboardInterrupt:
            print("Skipped by user")
            return None

    print(f"Starting test: {test_name}")
    print(f"Duration: {DURATION_MINUTES} minutes")
    print(f"Output: {RESULTS_BASE_DIR}\n")

    # Run live_test_with_recording.py
    try:
        cmd = [
            "uv", "run", "python", "live_test_with_recording.py"
        ]

        # Set environment to auto-exit after duration
        # Note: live_test_with_recording runs until Ctrl+C
        # For this test plan, user needs to manually stop after ~60 minutes
        # Or we could modify live_test_with_recording to support --duration flag

        result = subprocess.run(cmd, cwd=SCRIPTS_DIR, timeout=DURATION_MINUTES * 60 + 60)

        if result.returncode == 0:
            print(f"\n✓ Test completed: {test_name}")
            return str(RESULTS_BASE_DIR)
        else:
            print(f"\n✗ Test failed: {test_name}")
            return None

    except subprocess.TimeoutExpired:
        print(f"\n⚠ Test timeout after {DURATION_MINUTES} minutes")
        return str(RESULTS_BASE_DIR)
    except Exception as e:
        print(f"\n✗ Error running test: {e}")
        return None


def find_latest_test_dirs():
    """Find the most recent test directory for each test name."""
    test_dirs = {}

    if not RESULTS_BASE_DIR.exists():
        print(f"Results directory not found: {RESULTS_BASE_DIR}")
        return test_dirs

    # Find all test directories
    for test_time, test_name in TEST_SCHEDULE:
        # Look for directories matching the test name
        matches = sorted(RESULTS_BASE_DIR.glob(f"*{test_name}*"))
        if matches:
            # Get the most recent
            test_dirs[test_name] = matches[-1]

    return test_dirs


def validate_test(test_dir):
    """Run validation on a test directory."""
    print(f"\nValidating: {test_dir.name}")

    video = test_dir / "recording.mp4"
    csv = test_dir / "detections.csv"

    if not video.exists() or not csv.exists():
        print(f"  ✗ Missing files (video: {video.exists()}, csv: {csv.exists()})")
        return None

    try:
        cmd = [
            "python", str(SCRIPTS_DIR / "validate_detection_accuracy.py"), str(test_dir)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

        if result.returncode == 0:
            print(f"  ✓ Validation complete")
            # Parse metrics from output
            return result.stdout
        else:
            print(f"  ✗ Validation failed")
            return None

    except Exception as e:
        print(f"  ✗ Error: {e}")
        return None


def analyze_all_tests():
    """Run validation on all test directories."""
    test_dirs = find_latest_test_dirs()

    if not test_dirs:
        print("No test directories found")
        return

    print(f"\n{'='*70}")
    print("VALIDATING ALL TESTS")
    print(f"{'='*70}")

    results = {}
    for test_name, test_dir in test_dirs.items():
        results[test_name] = validate_test(test_dir)

    return results


def compare_results():
    """Compare results across all tests."""
    test_dirs = find_latest_test_dirs()

    if not test_dirs:
        print("No test directories found")
        return

    print(f"\n{'='*70}")
    print("COMPARISON SUMMARY")
    print(f"{'='*70}")

    # Extract metrics from each validation report
    print("\nTest Performance Across Lighting Conditions:")
    print(f"{'Time':<12} {'Test':<30} {'Accuracy':<12} {'Precision':<12} {'Recall':<12} {'F1':<10}")
    print("-" * 90)

    for test_time, test_name in TEST_SCHEDULE:
        if test_name in test_dirs:
            test_dir = test_dirs[test_name]
            report_file = test_dir / "validation_report.csv"

            # TODO: Parse metrics from validation output
            # For now, just list what was tested
            print(f"{test_time:<12} {test_name:<30} [validation output]")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', help='Run the full test plan')
    parser.add_argument('--analyze', action='store_true', help='Analyze existing results')
    parser.add_argument('--compare', action='store_true', help='Compare all results')

    args = parser.parse_args()

    if not args.run and not args.analyze and not args.compare:
        parser.print_help()
        sys.exit(1)

    if args.run:
        print(f"\n{'='*70}")
        print("DAYLIGHT VALIDATION TEST PLAN")
        print(f"{'='*70}")
        print(f"Date: 2026-12-16")
        print(f"Sunrise: 09:44, Sunset: 17:13")
        print(f"Test duration: {DURATION_MINUTES} min each")
        print(f"Number of tests: {len(TEST_SCHEDULE)}")
        print(f"{'='*70}\n")

        for test_time, test_name in TEST_SCHEDULE:
            run_test(test_time, test_name)
            print("\nPress Enter to continue to next test, Ctrl+C to stop\n")
            try:
                input()
            except KeyboardInterrupt:
                print("\nTest plan stopped by user")
                break

        print(f"\n{'='*70}")
        print("Test plan complete!")
        print(f"Results saved to: {RESULTS_BASE_DIR}")
        print(f"{'='*70}")

    if args.analyze:
        analyze_all_tests()

    if args.compare:
        compare_results()


if __name__ == "__main__":
    main()

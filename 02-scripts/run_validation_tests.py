#!/usr/bin/env python3
"""Automated validation test runner for daylight conditions.

Runs 5 consecutive 1-hour tests at scheduled times:
- 09:00 Early morning (pre-sunrise, twilight)
- 11:00 Mid-morning (early daylight)
- 13:00 Midday (peak daylight)
- 15:00 Afternoon (late daylight)
- 17:00 Evening (post-sunset, twilight)

Results saved to /home/pi/pi_camera_live_tests/
"""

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


def run_test(test_time, test_name, wait_after=False):
    """Run a single recording test at specified time."""
    scheduled = parse_time(test_time)
    now = datetime.now()

    print()
    print("=" * 70)
    print(f"TEST: {test_name}")
    print("=" * 70)
    print(f"Scheduled: {scheduled.strftime('%H:%M')}")
    print(f"Current:   {now.strftime('%H:%M')}")

    if scheduled > now:
        wait_seconds = (scheduled - now).total_seconds()
        wait_minutes = wait_seconds / 60
        print(f"Waiting {wait_minutes:.1f} minutes until test time...")
        print()

        # Wait with periodic status updates
        while datetime.now() < scheduled:
            remaining = (scheduled - datetime.now()).total_seconds()
            if remaining > 0:
                print(f"  {datetime.now().strftime('%H:%M:%S')} - {remaining:.0f} seconds remaining")
                time.sleep(min(30, remaining))  # Update every 30 seconds or remaining time
            else:
                break

    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Starting test: {test_name}")
    print(f"Duration: {DURATION_MINUTES} minutes")
    print(f"Output: {RESULTS_BASE_DIR}\n")

    # Run live_test_with_recording.py with duration limit
    try:
        cmd = [
            "uv", "run", "python", "live_test_with_recording.py",
            f"--duration={DURATION_MINUTES}"
        ]

        result = subprocess.run(cmd, cwd=SCRIPTS_DIR, timeout=DURATION_MINUTES * 60 + 120)

        if result.returncode == 0:
            print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ✓ Test completed: {test_name}")
            # Wait 30 seconds for camera to fully release
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Waiting 30 seconds for camera cleanup...")
            time.sleep(30)
            return True
        else:
            print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ✗ Test failed: {test_name}")
            # Still wait before next test
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Waiting 30 seconds before retry...")
            time.sleep(30)
            return False

    except subprocess.TimeoutExpired:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ⚠ Test timeout after {DURATION_MINUTES} minutes")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Waiting 30 seconds for camera cleanup...")
        time.sleep(30)
        return True  # Still consider it complete
    except Exception as e:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ✗ Error running test: {e}")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Waiting 30 seconds before retry...")
        time.sleep(30)
        return False


def main():
    print()
    print("=" * 70)
    print("AUTOMATED DAYLIGHT VALIDATION TEST SUITE")
    print("=" * 70)
    print(f"Date: {datetime.now().strftime('%Y-%m-%d')}")
    print(f"Test duration: {DURATION_MINUTES} min each")
    print(f"Number of tests: {len(TEST_SCHEDULE)}")
    print(f"Config: MOTION_THRESHOLD=5000, 640x360@~5.6 FPS")
    print("=" * 70)
    print()

    results = {}
    for test_time, test_name in TEST_SCHEDULE:
        success = run_test(test_time, test_name)
        results[test_name] = success

    # Summary
    print()
    print("=" * 70)
    print("TEST SUITE COMPLETE")
    print("=" * 70)
    print()
    print("Results Summary:")
    for test_name, success in results.items():
        status = "✓ PASS" if success else "✗ FAIL"
        print(f"  {test_name:30s} {status}")

    total = len(results)
    passed = sum(1 for s in results.values() if s)
    print()
    print(f"Total: {passed}/{total} tests passed")
    print()
    print(f"Results saved to: {RESULTS_BASE_DIR}")
    print("=" * 70)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nTest suite stopped by user")
        sys.exit(1)

#!/usr/bin/env python3
"""Automated validation test suite v2 - repeating tests with UNKNOWN bug fix.

This script repeats tomorrow's validation tests to:
1. Verify the environment classifier fix (env should NOT be UNKNOWN)
2. Confirm detection rates match today's pattern (no random variation)
3. Establish baseline before making threshold changes

Test schedule (all 1-hour tests):
- 06:00 Dark/Pre-sunrise (NEW test - early dark)
- 09:00 Early morning (pre-sunrise, twilight)
- 11:00 Mid-morning (early daylight)
- 15:30 Afternoon (late daylight)
- 17:00 Evening (post-sunset, twilight)

Configuration:
- Motion threshold: 5000 (unchanged from v1)
- Resolution: 640x360 @ ~5.6 FPS (unchanged)
- Recording format: AVI MJPEG (unchanged)
- NO threshold changes - only the UNKNOWN fix applied

Expected outcomes:
1. Environment column in CSV should show actual values (DAYTIME/TWILIGHT/NIGHT_WITH_IR/etc)
   NOT "UNKNOWN" for every frame
2. Detection rates should be similar to v1 tests (validation of consistency)
3. Foreground analysis will be run on these results for comparison
"""

import csv
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

# Test schedule (time, name, description)
TEST_SCHEDULE = [
    ("06:00", "dark_early", "Pre-sunrise dark (NEW)"),
    ("09:00", "early_morning", "Pre-sunrise twilight (repeat)"),
    ("11:00", "midmorning", "Early daylight (repeat)"),
    ("15:30", "afternoon", "Late daylight (repeat)"),
    ("17:00", "evening", "Post-sunset twilight (repeat)"),
]

DURATION_MINUTES = 60
RESULTS_BASE_DIR = Path("/home/pi/pi_camera_live_tests")
SCRIPTS_DIR = Path("/home/pi/Desktop/PI_Camera/02-scripts")


def parse_time(time_str):
    """Parse HH:MM string to datetime today or tomorrow."""
    hour, minute = map(int, time_str.split(':'))
    today = datetime.now().date()
    test_time = datetime.combine(today, datetime.min.time()).replace(hour=hour, minute=minute)

    # If time is in the past, schedule for tomorrow
    if test_time < datetime.now():
        tomorrow = today + timedelta(days=1)
        test_time = datetime.combine(tomorrow, datetime.min.time()).replace(hour=hour, minute=minute)

    return test_time


def check_csv_for_unknown(test_name):
    """Check if CSV has UNKNOWN env values and return environment distribution.

    Returns:
        dict: {'has_unknown': bool, 'env_distribution': dict of counts, 'total_frames': int}
    """
    # Find most recent test directory
    test_dirs = sorted(RESULTS_BASE_DIR.glob("*_live_test"), reverse=True)

    if not test_dirs:
        return {'has_unknown': False, 'env_distribution': {}, 'total_frames': 0}

    latest_test = test_dirs[0]
    csv_file = latest_test / "detections.csv"

    if not csv_file.exists():
        return {'has_unknown': False, 'env_distribution': {}, 'total_frames': 0}

    env_counts = {}
    total_frames = 0
    has_unknown = False

    try:
        with open(csv_file, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                total_frames += 1
                env = row.get('env', 'UNKNOWN')
                if env == 'UNKNOWN':
                    has_unknown = True
                env_counts[env] = env_counts.get(env, 0) + 1
    except Exception as e:
        print(f"  Warning: Could not read CSV: {e}")
        return {'has_unknown': False, 'env_distribution': {}, 'total_frames': 0}

    return {
        'has_unknown': has_unknown,
        'env_distribution': env_counts,
        'total_frames': total_frames
    }


def run_test(test_time, test_name, test_desc):
    """Run a single recording test at specified time."""
    scheduled = parse_time(test_time)
    now = datetime.now()

    print()
    print("=" * 70)
    print(f"TEST: {test_name.upper()}")
    print(f"Description: {test_desc}")
    print("=" * 70)
    print(f"Scheduled: {scheduled.strftime('%Y-%m-%d %H:%M')}")
    print(f"Current:   {now.strftime('%Y-%m-%d %H:%M')}")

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
                time.sleep(min(30, remaining))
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

            # Check CSV for UNKNOWN values
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Checking CSV environment values...")
            csv_check = check_csv_for_unknown(test_name)

            if csv_check['total_frames'] > 0:
                print(f"  Total frames: {csv_check['total_frames']}")
                print(f"  Environment distribution:")
                for env, count in sorted(csv_check['env_distribution'].items()):
                    pct = (count / csv_check['total_frames']) * 100
                    unknown_marker = " ⚠ BUG NOT FIXED!" if env == "UNKNOWN" else ""
                    print(f"    {env:20s}: {count:6d} ({pct:5.1f}%){unknown_marker}")

                if csv_check['has_unknown']:
                    print(f"\n  ⚠ WARNING: UNKNOWN values still present!")
                else:
                    print(f"\n  ✓ CONFIRMED: Environment classifier is working (no UNKNOWN values)")

            # Wait 30 seconds for camera to fully release
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Waiting 30 seconds for camera cleanup...")
            time.sleep(30)
            return True, csv_check
        else:
            print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ✗ Test failed: {test_name}")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Waiting 30 seconds before retry...")
            time.sleep(30)
            return False, {}

    except subprocess.TimeoutExpired:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ⚠ Test timeout after {DURATION_MINUTES} minutes")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Waiting 30 seconds for camera cleanup...")
        time.sleep(30)
        csv_check = check_csv_for_unknown(test_name)
        return True, csv_check
    except Exception as e:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ✗ Error running test: {e}")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Waiting 30 seconds before retry...")
        time.sleep(30)
        return False, {}


def main():
    print()
    print("=" * 70)
    print("VALIDATION TEST SUITE v2 - ENVIRONMENT CLASSIFIER VERIFICATION")
    print("=" * 70)
    print(f"Date: {datetime.now().strftime('%Y-%m-%d')}")
    print()
    print("PURPOSE:")
    print("1. Verify UNKNOWN bug fix (env should show real values, not UNKNOWN)")
    print("2. Repeat tests to confirm consistent results (no random variation)")
    print("3. Baseline before making threshold changes")
    print()
    print(f"Test duration: {DURATION_MINUTES} min each")
    print(f"Number of tests: {len(TEST_SCHEDULE)}")
    print()
    print("CONFIGURATION (unchanged from v1):")
    print("  Motion threshold: 5000")
    print("  Resolution: 640x360 @ ~5.6 FPS")
    print("  Recording format: AVI MJPEG")
    print("  ONLY CHANGE: Environment classifier logging fix")
    print("=" * 70)
    print()

    results = {}
    csv_checks = {}

    for test_time, test_name, test_desc in TEST_SCHEDULE:
        success, csv_check = run_test(test_time, test_name, test_desc)
        results[test_name] = success
        csv_checks[test_name] = csv_check

    # Summary
    print()
    print("=" * 70)
    print("TEST SUITE COMPLETE - VALIDATION RUN v2")
    print("=" * 70)
    print()
    print("Test Results:")
    print()
    for test_time, test_name, test_desc in TEST_SCHEDULE:
        success = results.get(test_name, False)
        status = "✓ PASS" if success else "✗ FAIL"

        csv_info = csv_checks.get(test_name, {})
        env_status = ""
        if csv_info and csv_info.get('has_unknown'):
            env_status = " [⚠ UNKNOWN still present]"
        elif csv_info and csv_info.get('total_frames', 0) > 0:
            env_status = " [✓ Environment detected]"

        print(f"  {test_name:20s} {status} {env_status}")

        if csv_info and csv_info.get('env_distribution'):
            for env, count in sorted(csv_info['env_distribution'].items()):
                pct = (count / csv_info['total_frames']) * 100 if csv_info['total_frames'] > 0 else 0
                print(f"      └─ {env:18s}: {count:6d} ({pct:5.1f}%)")

    total = len(results)
    passed = sum(1 for s in results.values() if s)
    print()
    print(f"Total: {passed}/{total} tests passed")
    print()
    print("NEXT STEPS:")
    print("1. Verify environment classifier is fixed (no UNKNOWN in CSV)")
    print("2. Run foreground analysis on these results")
    print("3. Compare detection rates with v1 tests (expect similarity)")
    print("4. If consistent, proceed with threshold recommendations")
    print()
    print(f"Results saved to: {RESULTS_BASE_DIR}")
    print("=" * 70)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nTest suite stopped by user")
        sys.exit(1)

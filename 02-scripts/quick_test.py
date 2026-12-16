#!/usr/bin/env python3
"""Quick 10-minute test of the full pipeline with analysis."""

import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path("/home/pi/Desktop/PI_Camera/02-scripts")
RESULTS_DIR = Path("/home/pi/pi_camera_live_tests")

print("="*70)
print("QUICK 10-MINUTE PIPELINE TEST")
print("="*70)
print("\nPhase 1: Running 10-minute recording test...")
print(f"Output: {RESULTS_DIR}\n")

# Run 10-minute recording
try:
    result = subprocess.run(
        ["uv", "run", "python", "live_test_with_recording.py", "--duration=10"],
        cwd=SCRIPTS_DIR
    )

    if result.returncode != 0:
        print("\n✗ Recording test failed")
        sys.exit(1)

except Exception as e:
    print(f"\n✗ Error running test: {e}")
    sys.exit(1)

print("\n" + "="*70)
print("Phase 2: Validating results...")
print("="*70 + "\n")

# Find the most recent test directory
latest_dirs = sorted(RESULTS_DIR.glob("*"))
if not latest_dirs:
    print("✗ No test results found")
    sys.exit(1)

test_dir = latest_dirs[-1]
print(f"Analyzing: {test_dir.name}\n")

# Check files exist
video = test_dir / "recording.mp4"
csv = test_dir / "detections.csv"

if not video.exists():
    print(f"✗ Video not found: {video}")
    sys.exit(1)
if not csv.exists():
    print(f"✗ CSV not found: {csv}")
    sys.exit(1)

print(f"✓ Video: {video.stat().st_size / (1024*1024):.1f} MB")
print(f"✓ CSV: {csv.stat().st_size / 1024:.1f} KB\n")

# Run validation
try:
    result = subprocess.run(
        ["python", str(SCRIPTS_DIR / "validate_detection_accuracy.py"), str(test_dir)],
        timeout=600
    )

    if result.returncode == 0:
        print("\n" + "="*70)
        print("✓ PIPELINE TEST COMPLETE")
        print("="*70)
        print(f"Results: {test_dir}")
        print(f"Check: {test_dir / 'validation_report.csv'}")
    else:
        print("\n✗ Validation failed")
        sys.exit(1)

except Exception as e:
    print(f"\n✗ Error: {e}")
    sys.exit(1)

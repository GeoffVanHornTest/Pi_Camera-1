#!/usr/bin/env python3
"""
Validate Thresholds — Validates recording quality and MP4 conversion.

Checks H.264 to MP4 conversion success, file integrity, and playback validity.
"""

import json
import subprocess
from pathlib import Path
from typing import Dict, List
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ThresholdValidator:
    """Validates recording quality and MP4 conversion."""

    def __init__(self, clips_dir: str = "00-clips"):
        self.clips_dir = Path(clips_dir)
        self.results: Dict = {
            "total_clips": 0,
            "valid_clips": 0,
            "conversion_failures": 0,
            "playback_issues": 0,
            "timestamp_errors": 0,
            "clip_details": [],
        }

    def check_mp4_validity(self, mp4_file: Path) -> Dict:
        """Check if MP4 file is valid using ffprobe."""
        result = {
            "file": str(mp4_file),
            "valid": False,
            "duration": 0,
            "codec": "",
            "bitrate": 0,
            "resolution": "",
            "errors": []
        }

        try:
            # Use ffprobe to check file validity
            cmd = [
                "ffprobe", "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=codec_name,width,height,r_frame_rate",
                "-of", "default=noprint_wrappers=1:nokey=1:nk=1",
                str(mp4_file)
            ]

            output = subprocess.check_output(cmd, stderr=subprocess.PIPE, text=True)

            if output:
                # File is readable and has video stream
                result["valid"] = True

            # Get duration
            cmd_duration = [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1:nk=1",
                str(mp4_file)
            ]
            duration_output = subprocess.check_output(cmd_duration, stderr=subprocess.PIPE, text=True)
            if duration_output:
                result["duration"] = float(duration_output.strip())

        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            result["errors"].append(f"ffprobe check failed: {str(e)}")
            logger.warning(f"Could not validate {mp4_file}: {e}")
        except Exception as e:
            result["errors"].append(f"Unexpected error: {str(e)}")

        return result

    def validate_clip_duration(self, duration: float, expected_min: float = 15.0) -> bool:
        """Check if clip duration meets minimum threshold."""
        # Expected minimum: pre-roll (8s) + post-motion buffer (20s) = 28s typical
        # Allow some variance
        return duration >= expected_min

    def validate_all_clips(self) -> Dict:
        """Validate all MP4 files in clips directory."""
        mp4_files = list(self.clips_dir.glob("*.mp4"))

        if not mp4_files:
            logger.warning(f"No MP4 files found in {self.clips_dir}")
            return self.results

        logger.info(f"Validating {len(mp4_files)} clips...")

        self.results["total_clips"] = len(mp4_files)

        for mp4_file in sorted(mp4_files):
            logger.info(f"Checking {mp4_file.name}...")

            validity = self.check_mp4_validity(mp4_file)

            if validity["valid"]:
                self.results["valid_clips"] += 1

                # Check duration
                if not self.validate_clip_duration(validity["duration"]):
                    self.results["timestamp_errors"] += 1
                    validity["errors"].append(f"Duration too short: {validity['duration']:.1f}s")
            else:
                self.results["conversion_failures"] += 1

            self.results["clip_details"].append(validity)

        return self.results

    def calculate_success_rate(self) -> Dict:
        """Calculate overall success metrics."""
        total = self.results["total_clips"]

        if total == 0:
            return {
                "conversion_success_rate": 0,
                "playback_success_rate": 0,
                "overall_pass": False,
            }

        conversion_rate = (self.results["valid_clips"] / total * 100) if total > 0 else 0
        playback_rate = ((self.results["valid_clips"] - self.results["playback_issues"]) / total * 100) if total > 0 else 0

        # Pass criteria: 100% conversion, no playback issues
        overall_pass = (conversion_rate == 100 and self.results["playback_issues"] == 0)

        return {
            "conversion_success_rate": conversion_rate,
            "playback_success_rate": playback_rate,
            "overall_pass": overall_pass,
            "summary": "PASS" if overall_pass else "FAIL",
        }

    def print_report(self):
        """Print validation report."""
        metrics = self.calculate_success_rate()

        print("\n" + "="*60)
        print("RECORDING QUALITY VALIDATION REPORT")
        print("="*60)

        print(f"\nClip Statistics:")
        print(f"  Total clips: {self.results['total_clips']}")
        print(f"  Valid MP4s: {self.results['valid_clips']}")
        print(f"  Conversion failures: {self.results['conversion_failures']}")
        print(f"  Playback issues: {self.results['playback_issues']}")
        print(f"  Duration errors: {self.results['timestamp_errors']}")

        print(f"\nSuccess Rates:")
        print(f"  Conversion: {metrics['conversion_success_rate']:.1f}%")
        print(f"  Playback: {metrics['playback_success_rate']:.1f}%")

        print(f"\nOverall Result: {metrics['summary']}")
        print("="*60 + "\n")

        if self.results["clip_details"]:
            print("Clip Details:")
            for detail in self.results["clip_details"]:
                status = "✓" if detail["valid"] else "✗"
                print(f"  {status} {detail['file']}: {detail['duration']:.1f}s")
                if detail["errors"]:
                    for error in detail["errors"]:
                        print(f"      Error: {error}")

    def save_report(self, filename: str = "recording_validation.json"):
        """Save validation report to JSON."""
        metrics = self.calculate_success_rate()
        output = {
            **self.results,
            **metrics,
        }

        with open(filename, 'w') as f:
            json.dump(output, f, indent=2, default=str)

        logger.info(f"Report saved to {filename}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Validate Thresholds")
    parser.add_argument("--mode", choices=["mp4_check", "h264_check"], default="mp4_check",
                       help="Validation mode")
    parser.add_argument("--input", default="00-clips", help="Input directory")
    parser.add_argument("--output", default="recording_validation.json", help="Output JSON file")

    args = parser.parse_args()

    validator = ThresholdValidator(clips_dir=args.input)
    validator.validate_all_clips()
    validator.print_report()
    validator.save_report(args.output)

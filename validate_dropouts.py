#!/usr/bin/env python3
"""
Validate Dropouts — Analyzes motion detection performance from event logs.

Parses event_log.txt and test results to identify missed detections,
false positives, and performance issues.
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Tuple
from dataclasses import dataclass
import sys


@dataclass
class MotionEvent:
    """Motion detection event from log."""
    timestamp: float
    event_type: str  # DETECT, DROPOUT, FALSE_POS, SCENE_CHANGE
    duration_sec: float = 0
    motion_score: float = 0
    notes: str = ""


class DropoutValidator:
    """Analyzes motion detection dropouts and performance."""

    def __init__(self, event_log_path: str = "event_log.txt", results_json: str = "test_results.json"):
        self.event_log_path = Path(event_log_path)
        self.results_json = Path(results_json)
        self.events: List[MotionEvent] = []
        self.statistics: Dict = {}

    def parse_event_log(self) -> List[MotionEvent]:
        """Parse event_log.txt and extract motion events."""
        events = []

        if not self.event_log_path.exists():
            print(f"Warning: {self.event_log_path} not found")
            return events

        with open(self.event_log_path, 'r') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue

                # Parse log format: TIMESTAMP EVENT_TYPE DETAILS
                parts = line.split(None, 2)
                if len(parts) < 2:
                    continue

                try:
                    timestamp = float(parts[0])
                    event_type = parts[1]
                    details = parts[2] if len(parts) > 2 else ""

                    event = MotionEvent(
                        timestamp=timestamp,
                        event_type=event_type,
                        notes=details
                    )
                    events.append(event)
                except (ValueError, IndexError):
                    continue

        self.events = events
        return events

    def analyze_detection_rate(self) -> Dict:
        """Calculate detection rate and dropout statistics."""
        total_detections = sum(1 for e in self.events if e.event_type == "DETECT")
        total_dropouts = sum(1 for e in self.events if e.event_type == "DROPOUT")
        total_false_pos = sum(1 for e in self.events if e.event_type == "FALSE_POS")

        total_events = total_detections + total_dropouts
        detection_rate = (total_detections / total_events * 100) if total_events > 0 else 0

        result = {
            "total_events": total_events,
            "detections": total_detections,
            "dropouts": total_dropouts,
            "false_positives": total_false_pos,
            "detection_rate_percent": detection_rate,
            "dropout_rate_percent": 100 - detection_rate if total_events > 0 else 0,
        }

        return result

    def find_consecutive_dropouts(self, max_gap_sec: float = 5.0) -> List[Tuple[int, int]]:
        """Find groups of consecutive dropouts."""
        dropout_indices = [i for i, e in enumerate(self.events) if e.event_type == "DROPOUT"]

        if not dropout_indices:
            return []

        groups = []
        current_group_start = dropout_indices[0]
        current_group_end = dropout_indices[0]

        for idx in dropout_indices[1:]:
            # Check if this dropout is "close" to the previous one
            time_gap = self.events[idx].timestamp - self.events[current_group_end].timestamp

            if time_gap <= max_gap_sec:
                current_group_end = idx
            else:
                # Start a new group
                if current_group_end - current_group_start > 0:  # Group of 2+
                    groups.append((current_group_start, current_group_end))
                current_group_start = idx
                current_group_end = idx

        # Add final group
        if current_group_end - current_group_start > 0:
            groups.append((current_group_start, current_group_end))

        return groups

    def analyze_scene_changes(self) -> Dict:
        """Analyze scene change events and their correlation with dropouts."""
        scene_changes = [e for e in self.events if e.event_type == "SCENE_CHANGE"]

        # For each scene change, check if dropouts follow
        dropouts_after_scene_change = 0

        for sc in scene_changes:
            # Check events within 10 seconds after scene change
            following_dropouts = [
                e for e in self.events
                if e.timestamp > sc.timestamp
                and e.timestamp < sc.timestamp + 10
                and e.event_type == "DROPOUT"
            ]
            if following_dropouts:
                dropouts_after_scene_change += len(following_dropouts)

        return {
            "scene_changes_detected": len(scene_changes),
            "dropouts_after_scene_change": dropouts_after_scene_change,
        }

    def generate_report(self) -> Dict:
        """Generate comprehensive analysis report."""
        detection_stats = self.analyze_detection_rate()
        consecutive_dropouts = self.find_consecutive_dropouts()
        scene_change_stats = self.analyze_scene_changes()

        report = {
            "detection_analysis": detection_stats,
            "consecutive_dropout_groups": len(consecutive_dropouts),
            "max_consecutive_dropouts": max([end - start + 1 for start, end in consecutive_dropouts]) if consecutive_dropouts else 0,
            "scene_change_analysis": scene_change_stats,
            "total_events_analyzed": len(self.events),
        }

        return report

    def print_report(self):
        """Print human-readable analysis report."""
        report = self.generate_report()

        print("\n" + "="*60)
        print("MOTION DETECTION ANALYSIS REPORT")
        print("="*60)

        det = report["detection_analysis"]
        print(f"\nDetection Statistics:")
        print(f"  Total events analyzed: {det['total_events']}")
        print(f"  Detected: {det['detections']} ({det['detection_rate_percent']:.1f}%)")
        print(f"  Dropouts (missed): {det['dropouts']} ({det['dropout_rate_percent']:.1f}%)")
        print(f"  False positives: {det['false_positives']}")

        print(f"\nConsecutive Dropout Analysis:")
        print(f"  Groups with 2+ consecutive dropouts: {report['consecutive_dropout_groups']}")
        print(f"  Longest dropout streak: {report['max_consecutive_dropouts']} events")

        sc = report["scene_change_analysis"]
        print(f"\nScene Change Analysis:")
        print(f"  Scene changes detected: {sc['scene_changes_detected']}")
        print(f"  Dropouts following scene changes: {sc['dropouts_after_scene_change']}")

        print(f"\nTotal events analyzed: {report['total_events_analyzed']}")
        print("="*60 + "\n")

    def save_report(self, filename: str = "dropout_analysis.json"):
        """Save analysis report to JSON."""
        report = self.generate_report()
        with open(filename, 'w') as f:
            json.dump(report, f, indent=2)
        print(f"Report saved to {filename}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Validate Dropouts")
    parser.add_argument("log_file", nargs="?", default="event_log.txt", help="Event log file to analyze")
    parser.add_argument("--output", default="dropout_analysis.json", help="Output JSON file")

    args = parser.parse_args()

    validator = DropoutValidator(event_log_path=args.log_file)
    validator.parse_event_log()
    validator.print_report()
    validator.save_report(args.output)

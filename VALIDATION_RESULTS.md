# Motion Detection Validation Results

## Test Configuration (Day 1, 2026-12-16/17)
- **Resolution / FPS:** 640x360, 10 FPS target. Achieved rate varied by run: 4.1 (dark), 9.1 (09:00), 6.2 (11:00), 5.1 (15:25), 5.6 (17:00). The AVI header always says 10 FPS, so recordings play back faster than real time.
- **Recording:** AVI (MJPEG). Recorded frames include the live overlays (green boxes, coloured foreground, text), so they are not clean camera frames.
- **Thresholds actually applied:** The detector classifies the lighting itself and uses `THRESHOLD_PROFILES` in `config.py`: DAYTIME 7500, TWILIGHT 8000, NIGHT_NO_IR / NIGHT_WITH_IR 8500 (largest single blob, in pixels). `MOTION_THRESHOLD_DAY/NIGHT = 5000` is not used on this path.
- **Known logging gaps:** On Day 1 the `env` column was hardcoded to `UNKNOWN` (fixed in 3e88c51). `scene_change` is still hardcoded to `0.0`, and `gate_decision` only mirrors `motion_detected`, so the CSV cannot show which filter rejected a frame.

## Test Results Summary

| # | Start–End | Lighting (CSV luma / blue, median) | Length | Frames | Motion frames | % |
|---|---|---|---|---|---|---|
| 0 | 22:06–22:09 | Dark, IR (34 / 10) | **3.7 min, aborted** | 1,843 | 0 | 0.00% |
| 1 | 22:14–23:14 | Dark, IR (39 / 10) | 60 min | 14,883 | 213 | 1.43% |
| 2 | 09:00–10:00 | Low light (44 / 8) | 60 min | 32,789 | 31 | 0.09% |
| 3 | 11:00–12:00 | Daylight (104 / 108) | 60 min | 22,356 | 43 | 0.19% |
| 4 | 15:25–16:25 | Daylight (108 / 114) | 60 min | 18,430 | 28 | 0.15% |
| 5 | 16:55–17:55 | Dusk into dark (27 / 36) | 60 min | 20,011 | 117 | 0.58% |

Folders: `/home/pi/pi_camera_live_tests/<timestamp>_live_test/` (20261216_220602, 20261216_221406, 20261217_090002, 20261217_110001, 20261217_152516, 20261217_165543).

Run 0 was a short aborted run, not the dark test. The real 60-minute dark test (run 1) had the highest detection rate of the day.

By the classifier's rules (luma < 60 is night), runs 2 and 5 were mostly NIGHT_NO_IR, not twilight.

## Foreground Analysis (full frame, all frames)

MOG2 was rerun offline on every recorded frame, with the same settings as `motion_detector.py`. Area is the **total** foreground pixels per frame; the detector instead uses the largest single blob, so these counts are an upper bound.

| Run | CSV motion | Total foreground > 5000 px | > 10000 px | Ratio (> 10000 / CSV) |
|---|---|---|---|---|
| 1 Dark | 1.43% | 4.88% | 4.21% | 2.9× |
| 2 Low light | 0.09% | 0.29% | 0.26% | 2.8× |
| 3 Daylight | 0.19% | 1.21% | 0.81% | 4.2× |
| 4 Daylight | 0.15% | 1.62% | 1.08% | 7.1× (about 4.6× without the IR-switch event) |
| 5 Dusk | 0.58% | 3.20% | 2.70% | 4.6× |

- Every frame has some MOG2 noise (median 100–220 px out of 230,400), so "frames with any foreground" is always 100% and is not a useful measure. The earlier "99% of foreground filtered out" figure came from that count and was wrong.
- Large foreground is rare. Going from 10000 down to 5000 px adds only 0.1–0.7% more frames, so the size threshold is not the main bottleneck.
- Every frame logged as motion had heavy foreground (in runs 2 and 5, all 148 logged frames were above 10000 px).
- Run 4 at 16:16:18: the camera switched IR filter or colour mode (luma 87→58, then blue 59→161). Up to the whole frame counted as foreground for about 13 s, and the CSV correctly logged no motion.

Per-frame data and scripts: `/tmp/foreground_{dark,twilight,daylight}_tests.txt`, and `fg*.py`, `*.npy`, `*.npz`, `*.json` in the session scratchpad (temporary).

## Frame Review: Rejected Large-Foreground Frames

Sample frames are in `/home/pi/pi_camera_live_tests/frame_review/`: one contact sheet per run, plus `missed_visits_sheet.jpg`. Red labels are frames with large foreground that were not logged; green labels are logged frames.

Large-foreground frames (> 10000 px, after the first 500 frames, excluding frames where more than half the image is foreground) were grouped into **visits**: activity with no gap longer than 10 s.

| Run | Visits | Visits with at least one logged frame | Missed visits | What the missed visits show |
|---|---|---|---|---|
| 1 Dark | 11 | 8 | 3 | 22:16:01 and 22:24:49: foreground on the doorway (a door moving or someone at it). 22:49:43: speckle noise across the frame, correctly rejected. |
| 2 Low light | 0 | 0 | 0 | No activity after start-up. All 31 logged frames were at 09:00:17–21, during MOG2 warm-up. |
| 3 Daylight | 6 | 3 | 3 | **A person clearly visible** at 11:18:21, 11:18:46 and 11:32:43 (at the left edge, by the window). |
| 4 Daylight | 5 | 4 | 1 | 16:16:29: speckle after the IR switch, correctly rejected. |
| 5 Dusk | 2 | 2 | 0 | — |

**Findings**
- Per visit, the detector caught 17 of 24. Of the 7 misses, 3 were clearly a person, 2 were doorway activity in the dark, and 2 were noise or lighting that was correctly rejected.
- Many individual frames with a person in view are rejected, even within visits that were eventually logged. In those frames the person is often split into several boxes (partly behind the chair, or against the window), which points to the blob-coherence filter or the single-blob size check rather than the overall threshold. This is unconfirmed, because the CSV doesn't record which filter rejected each frame.
- What you saw live (responsive green boxes) is the raw foreground before the filters. The boxes appear far more often than real visits do.

## Issues Identified

1. **No record of why a frame was rejected.** `scene_change` is hardcoded to `0.0`, and `gate_decision` mirrors `motion_detected` (`live_test_with_recording.py`, lines 122–123). Logging the actual filter that rejected each frame (scene gate, brightness gate, blob size, coherence, consecutive frames) would show exactly where real visits are lost.
2. **Recordings include overlays.** Offline reanalysis is skewed by the drawn boxes and text (the dark recording measures luma 87 against 26 live). Saving the plain frame alongside the overlay video would make analysis reliable.
3. **Missed person visits in daylight** (3 of 6 in run 3). Likely cause: the person fragments into several blobs. To be confirmed once rejection reasons are logged.
4. **IR switch and lighting transitions** produce whole-frame foreground. These are currently rejected correctly; keep it that way.
5. **Red channel not logged:** IR LED effects can't be separated from IR filter effects.

---

# Day 2 Results (2026-12-18)

## Purpose and configuration
Repeat of Day 1 with one change: the CSV `env` column now logs the classifier's real output (commit 3e88c51) instead of `UNKNOWN`. Detection code, thresholds, resolution and recording format are unchanged. Run by `run_validation_tests_v2.py`; a new 06:00 dark test was added. The 15:30 and 17:00 tests were restarted separately after the disk-full crash (same script, schedule limited to those two tests).

## Test Results Summary

| Start–End | Lighting (env, CSV luma / blue median) | fps | Frames | Motion frames | % |
|---|---|---|---|---|---|
| 06:00–07:00 (new) | NIGHT_NO_IR 100% (33.5 / 4.1) | 8.86 | 31,870 | 74 | 0.23% |
| 09:00–10:00 | NIGHT_NO_IR 100% (41.1 / 8.3) | 8.52 | 30,646 | 12 | 0.04% |
| 11:00–11:28 **(crashed)** | DAYTIME 95.8%, TWILIGHT 4.2% (luma 78–110) | 8.92 | 15,093 | 0 | 0.00% |
| 15:30–16:30 | DAYTIME 68.7%, TWILIGHT 31.3% | 9.56 | 34,403 | 0 | 0.00% |
| 17:00–18:00 | NIGHT_NO_IR 100% (42.0 / 8.5) | 8.87 | 31,908 | 0 | 0.00% |

Folders: `20261218_060003`, `20261218_090001`, `20261218_110001`, `20261218_153004`, `20261218_170014` under `/home/pi/pi_camera_live_tests/`.

**The 11:00 crash:** the SD card filled up at 11:21 (`OSError: No space left on device`), and the runner exited, so the 15:30 and 17:00 tests had to be restarted. Space was recovered by removing conda and pruning about 3.6 GB of old video files from git history. The 11:00 AVI had no index; an ffmpeg copy recovered 15,058 of 15,093 frames.

## Analysis (full frame, all frames)
Same method as Day 1: an offline MOG2 pass over every frame, visits grouped with a 10 s gap, and peak frames reviewed by eye. For the zero-detection runs, two extra checks were run:
- a full replay through `detect()`, which is more sensitive than live (on Day 1 data it caught every live detection plus the 3 missed person visits);
- frame-to-frame differencing, which doesn't depend on MOG2.

| Run | CSV motion | Total foreground > 10000 px | Visits (logged) | What the visits were (checked by looking) |
|---|---|---|---|---|
| 06:00 | 0.23% | 0.51% | 1 (1) | **Person**, 06:12:08, 18 s, peak 46k px. Logged 74 frames; the end of the visit at the doorway was not logged. |
| 09:00 | 0.04% | 0.31% | 1 (1) | **Person**, 09:08:32, 9 s, peak 28k px; all 12 logged frames fall in it. A speckle burst at 09:00:55 was correctly not logged. |
| 11:00 | 0% | 0.03% (0 after warm-up) | 0 | Empty room. Largest foreground after warm-up: 2.9k px (a thin strip on the door jamb at 11:20). |
| 15:30 | 0% | 0.33% (IR switch only) | 1 (0) | IR switch at 16:28:26 (luma 70→100, blue spiked to 163, then a pink cast). Correctly suppressed by the scene-change gate. |
| 17:00 | 0% | 0.02% (warm-up only) | 0 | Empty room. Largest single blob after warm-up: 162 px, against a threshold of 8,500. |

Images: `/home/pi/pi_camera_live_tests/frame_review/day2/` (contact sheets, time-lapse sheets, chair close-ups). The per-run reports are in its `reports/` folder.

## Findings
1. **The `env` fix works.** All five runs logged real values (NIGHT_NO_IR, DAYTIME, TWILIGHT), with no `UNKNOWN`.
2. **No false alarms.** Day 1's 09:00 run had 31 frames logged during MOG2 warm-up; Day 2's 09:00 run had none. The Day 2 IR switch was rejected correctly, as on Day 1.
3. **Both people who appeared were detected** (06:12 and 09:08, in the dark and low light).
4. **The three zero-detection runs are true negatives:** nobody entered the frame. Nothing person-sized appeared: at most 2.9k px against 14k–65k px for Day 1's person visits. The time-lapse sheets show an empty, unchanging room.
5. **Daytime detection was not retested.** Nobody walked through during the 11:00 or 15:30 runs, and the 11:00 run stopped before the 11:28–11:32 window that held two of Day 1's visits. Day 2 therefore neither confirms nor rules out the daylight fragmentation misses from Day 1.

## New issues
1. **Frame rate varies between runs** (4.1–9.6 fps across Days 1–2). The 3-consecutive-frame gate covers about 0.3 s at 9.5 fps but about 0.6 s at 5 fps, and MOG2 adapts faster in real time at higher fps. Compare runs with this in mind.
2. **False recorder warnings.** "Frame 1–3 write failed" always fires because `VideoWriter.write()` returns `None` (`live_test_with_recording.py`, about lines 184–188); no frames are lost. "INVALID MP4 – ffprobe failed" appears even though the AVIs are readable.
3. **Camera stalls** of up to 24 s, mostly in the first few minutes (94 s lost in total at 17:00, 53 s at 11:00).
4. **No disk-space guard.** A full disk crashes the recorder, and the runner then abandons the remaining tests. Day 1+2+3 recordings total about 11 GB.

## Next Steps
1. **Day 3** (2026-12-22, same conditions as Day 2) has completed all five runs, logging 31 / 325 / 265 / 365 / 71 motion frames. People appear to have been present, including during the daytime runs, so it should test daytime detection. Not yet analysed.
2. After the Day 3 analysis: apply the rejection-reason logging (drafted, uncommitted: `/home/pi/Desktop/rejection_logging.patch`) and save clean frames, then rerun.
3. Free disk space before any further runs.
4. Tuning only after the rejecting filter is known. No threshold changes are recommended from the current data.

---

**Last updated:** 2026-12-22 (Day 2 write-up)

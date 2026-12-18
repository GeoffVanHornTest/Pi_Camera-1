# Motion Detection Validation Results

## Test Configuration (Day 1, 2026-12-16/17)
- **Resolution / FPS:** 640x360, 10 FPS target (about 5–6 FPS achieved)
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

## Next Steps

1. **Day 2 repeat run** (`run_validation_tests_v2.py`, see `VALIDATION_V2_PLAN.md`): only the env-logging fix changes. Confirm that `env` is populated and that detection rates repeat.
2. After Day 2, log the rejecting filter per frame and save clean frames; then rerun.
3. Only then consider tuning, aimed at whichever filter is dropping real visits. No threshold changes are recommended from the current data.

---

**Last updated:** 2026-12-17 (evening, after full-frame analysis and frame review)

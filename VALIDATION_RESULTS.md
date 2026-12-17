# Motion Detection Validation Results

## Test Configuration
- **Config Version:** MOTION_THRESHOLD_DAY = 5000, MOTION_THRESHOLD_NIGHT = 5000
- **Resolution:** 640x360
- **FPS (Target):** 10, (Actual):** ~5.6
- **Recording Format:** AVI (MJPEG)
- **Date Range:** 2026-12-16 to 2026-12-17

## Test Results Summary

| Test # | Date | Time | Lighting Condition | Duration | Frames | Motions Detected | % of Frames | File Location | Notes |
|--------|------|------|-------------------|----------|--------|------------------|------------|---------------|-------|
| 1 | 2026-12-16 | 22:06-23:06 | Dark (IR Active) | 60 min | 1835 | 0 | 0.0% | `/home/pi/pi_camera_live_tests/20261216_220602_live_test/` | IR LEDs + filter active; Environment=UNKNOWN; MOG2 foreground in 100% frames |
| 2 | 2026-12-17 | 09:00-10:00 | Early morning (twilight) | 60 min | TBD | TBD | TBD | `/home/pi/pi_camera_live_tests/[YYYYMMDD_HHMMSS]_live_test/` | Pre-sunrise |
| 3 | 2026-12-17 | 11:00-12:00 | Mid-morning (early daylight) | 60 min | TBD | TBD | TBD | `/home/pi/pi_camera_live_tests/[YYYYMMDD_HHMMSS]_live_test/` | Early daylight |
| 4 | 2026-12-17 | 13:00-14:00 | Midday (peak daylight) | 60 min | TBD | TBD | TBD | `/home/pi/pi_camera_live_tests/[YYYYMMDD_HHMMSS]_live_test/` | Peak lighting |
| 5 | 2026-12-17 | 15:00-16:00 | Afternoon (late daylight) | 60 min | TBD | TBD | TBD | `/home/pi/pi_camera_live_tests/[YYYYMMDD_HHMMSS]_live_test/` | Late daylight |
| 6 | 2026-12-17 | 17:00-18:00 | Evening (post-sunset, twilight) | 60 min | TBD | TBD | TBD | `/home/pi/pi_camera_live_tests/[YYYYMMDD_HHMMSS]_live_test/` | Post-sunset |

## Detailed Analysis Per Test

### Test 1: Dark (IR Active) - 2026-12-16 22:06-23:06
**Environment Metrics:**
- Luma: 26-36 (Mean: 33.3)
- Blue: 9.6-13.8 (Mean: 10.6)
- Brightness Class: UNKNOWN (should be NIGHT)
- MOG2 Foreground: 100% of frames

**Detection Analysis:**
- Motions Detected (CSV): 0
- MOG2 foreground areas:
  - Threshold > 5000: 4 frames (0.2%)
  - Threshold > 2000: 40 frames (2.2%)
  - Threshold > 1000: 77 frames (4.2%)
- Coherence filter pass: 3 frames @ threshold 5000

**Key Findings:**
- Environment classifier failed (UNKNOWN instead of NIGHT/IR)
- MOG2 detecting foreground in every frame (IR noise)
- Current threshold (5000) too high for IR environment
- Potential improvement: Threshold 2000 would capture ~40 frames

**User Observations:**
- Green boxes (foreground) detected motion within ~2m reliably
- Beyond 2m: hit or miss
- IR LEDs and IR filter both active during test

### Test 2: Early Morning (Twilight) - TBD
**Environment Metrics:**
- Luma: TBD
- Blue: TBD
- Brightness Class: TBD
- MOG2 Foreground: TBD%

**Detection Analysis:**
- Motions Detected: TBD
- Performance vs Test 1: TBD

**Notes:**
- Pre-sunrise, twilight conditions
- Expected: Improving light, some motion detectable

---

### Test 3: Mid-Morning - TBD
*Analysis to be completed after test run*

---

### Test 4: Midday - TBD
*Analysis to be completed after test run*

---

### Test 5: Afternoon - TBD
*Analysis to be completed after test run*

---

### Test 6: Evening (Twilight) - TBD
*Analysis to be completed after test run*

---

## Adaptive Scaling Analysis (To Be Completed)

### Lighting Condition vs Threshold Requirements
| Condition | Luma Range | Current Threshold | Recommended | Confidence |
|-----------|------------|-------------------|-------------|------------|
| Dark (IR) | 26-36 | 5000 | 1500-2000 | LOW (need more data) |
| Twilight | TBD | 5000 | TBD | PENDING |
| Daylight | TBD | 5000 | TBD | PENDING |

### Environment Classification Mapping
| Env Class | Luma Range | Blue Range | IR Indicator | Current Issue |
|-----------|-----------|------------|--------------|--------------|
| NIGHT | <40 | <15 | Possible IR | Classifier broken, returns UNKNOWN |
| TWILIGHT | 40-80 | TBD | Minimal | PENDING TEST DATA |
| DAYTIME | >80 | TBD | No | PENDING TEST DATA |

## Issues Identified

### Critical
1. **Environment classifier broken in IR**: Returns UNKNOWN instead of NIGHT/IR_MODE
   - Impact: Motion thresholds not applied correctly
   - Fix needed: Detect IR using Blue < 15 AND Luma < 40

2. **MOG2 instability in IR**: Foreground detected in 100% of frames
   - Impact: High noise, poor signal-to-noise ratio
   - Potential fix: IR-specific MOG2 parameters or alternative algorithm

### High Priority
3. **Threshold too aggressive for all environments**: Current 5000 requires tuning per lighting
   - Impact: Missed detections (especially IR and distant motion)
   - Solution: Adaptive thresholds based on environment classification

### Medium Priority
4. **Red channel not logged in CSV**: Can't analyze IR LED behavior directly
   - Impact: Can't distinguish IR filter effects from IR LED effects
   - Future fix: Separate independent control test for IR LED/filter

## Next Steps After Tomorrow's Tests

1. **Analyze all 6 test results**
   - Extract environment metrics (luma, blue, brightness class)
   - Calculate detection rates per lighting condition
   - Identify optimal threshold per environment

2. **Build adaptive threshold model**
   - Map Luma/Blue values to recommended threshold
   - Create environment-specific profiles

3. **Fix environment classifier**
   - Add IR_MODE detection
   - Fix TWILIGHT classification

4. **Plan independent IR LED/filter test**
   - Control IR LED on/off
   - Control IR filter on/off
   - Measure effects separately

---

**Last Updated:** 2026-12-16 22:30
**Test Status:** 1 of 6 complete

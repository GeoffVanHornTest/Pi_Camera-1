# Validation Test Suite v2 — UNKNOWN Fix Verification & Baseline

## Overview

This document explains the validation test plan for tomorrow (Day 2). The goal is to:

1. **Verify the UNKNOWN bug is fixed** — Environment classifier should log actual values (DAYTIME/TWILIGHT/NIGHT_WITH_IR) instead of UNKNOWN for every frame
2. **Establish a baseline** — Run similar tests to today and confirm detection rates are consistent (not random)
3. **Avoid misguided changes** — Do NOT make threshold changes yet; validate our understanding first

## Configuration

**What is UNCHANGED from Day 1:**
- Motion threshold: 5000 (same as today)
- Resolution: 640x360 (same as today)
- FPS: ~5.6 target / ~10 actual (same as today)
- Recording format: AVI MJPEG (same as today)
- ALL filter parameters: coherence, consecutive frames, scene-change gate (all same)

**What IS CHANGED:**
- Environment classifier logging (the UNKNOWN bug fix we committed)
  - Before: CSV env column was hardcoded to 'UNKNOWN'
  - After: CSV env column shows actual environment (DAYTIME/TWILIGHT/NIGHT_WITH_IR/ANOMALY)

## Test Schedule

| Time | Test Name | Duration | Lighting | Notes |
|------|-----------|----------|----------|-------|
| **06:00** | dark_early | 1 hour | Pre-sunrise dark | **NEW** — earlier than v1 dark test |
| **09:00** | early_morning | 1 hour | Pre-sunrise twilight | Repeat from v1 |
| **11:00** | midmorning | 1 hour | Early daylight | Repeat from v1 |
| **15:30** | afternoon | 1 hour | Late daylight | Repeat from v1 |
| **17:00** | evening | 1 hour | Post-sunset twilight | Repeat from v1 |

**Total:** 5 tests, 5 hours of recording

## What We're Testing

### Primary Goal: Verify UNKNOWN Fix

The script will check each test's CSV output and report:

```
Environment distribution:
  DAYTIME:       1234 ( 5.6%)
  TWILIGHT:      18901 (85.2%)
  NIGHT_WITH_IR:  2165 ( 9.2%)

✓ CONFIRMED: Environment classifier is working (no UNKNOWN values)
```

If UNKNOWN still appears in any test, we'll see:
```
  UNKNOWN:       22357 (100.0%) ⚠ BUG NOT FIXED!
```

### Secondary Goal: Baseline Detection Rates

We expect detection rates to be **similar to Day 1**:

| Test | Day 1 CSV % | Day 2 Expected | Variance Threshold |
|------|-------------|-----------------|-------------------|
| Early Morning | 0.1% | 0.05-0.15% | ±0.1% |
| Mid-Morning | 0.2% | 0.1-0.3% | ±0.2% |
| Afternoon | 0.2% | 0.1-0.3% | ±0.2% |
| Evening | 0.6% | 0.4-0.8% | ±0.3% |
| Dark (early) | ? | ? | Baseline |

If rates are **similar**, it validates that:
- Our Day 1 results weren't random fluctuations
- The system is repeatable
- Safe to analyze Day 1 data for threshold recommendations

If rates **differ significantly**, we need to investigate:
- Were conditions different? (cloud cover, temperature, etc.)
- Is there systematic drift in the camera or algorithm?
- Need more baseline data before making changes

## How to Run

```bash
cd /home/pi/Desktop/PI_Camera/02-scripts
python run_validation_tests_v2.py
```

The script will:
1. Display the schedule
2. Wait until each test time
3. Run the test for 60 minutes
4. Check the CSV for environment values
5. Report whether UNKNOWN was fixed
6. Print a summary at the end

**Output:** Test results saved to `/home/pi/pi_camera_live_tests/YYYYMMDD_HHMMSS_live_test/`

## Key Verification Points

✅ **What we're looking for:**
- [ ] Environment column shows DAYTIME, TWILIGHT, or NIGHT_WITH_IR (not UNKNOWN)
- [ ] At least 90% of frames have a valid environment (not UNKNOWN)
- [ ] Environment matches expected lighting at each time:
  - 06:00: Should be NIGHT_WITH_IR or NIGHT_NO_IR
  - 09:00: Should be TWILIGHT or DAYTIME
  - 11:00: Should be DAYTIME
  - 15:30: Should be DAYTIME
  - 17:00: Should be TWILIGHT
- [ ] Detection rates are within ±0.3% of Day 1 (consistent, not random)

❌ **Red flags to investigate:**
- [ ] UNKNOWN appears in env column
- [ ] Detection rate changes by >0.5% between days
- [ ] One test shows very different environment than expected
- [ ] Coherence or other filtering behavior changes unexpectedly

## After Tomorrow's Tests

### If Verification Succeeds (UNKNOWN is fixed)

1. **Re-analyze Day 1 results** with knowledge that ANOMALY profile was used
   - MOG2 foreground rates: Expected 60-100%
   - Threshold (5000) filtering rates: Expected 95-99.8% loss
   - Recommendation: Lower threshold to 2000-3000 per environment

2. **Analyze Day 2 results** to confirm baseline
   - Should match Day 1 within measurement noise
   - Validates analysis approach

3. **Build adaptive threshold model**
   - Map (Luma, Blue) → recommended threshold per environment
   - Test with one threshold change in controlled test

### If Verification Fails (UNKNOWN still appears)

1. **Debug the fix** — The commit may not be working
2. **Check if changes were applied** — Did live_test_with_recording.py get the new code?
3. **Review git diff** — Compare current code vs expected changes
4. **Re-apply fix if needed** — Ensure motion_detector.get_current_env() is called

## Expected Outcomes

| Outcome | Confidence | Next Action |
|---------|------------|------------|
| UNKNOWN fixed + rates match Day 1 | HIGH | Proceed with threshold analysis and recommendations |
| UNKNOWN fixed + rates differ >0.5% | MEDIUM | Investigate differences, then proceed cautiously |
| UNKNOWN still present | LOW | Debug, re-apply fix, re-run Day 2 tests |
| Environment incorrect for time of day | LOW | Check camera settings, check classifier code |

## Commits & Branch Info

- **Branch:** `dynamic-thresholding`
- **Latest commit:** Environment classifier logging fix + v2 test runner
- **Script location:** `/home/pi/Desktop/PI_Camera/02-scripts/run_validation_tests_v2.py`

## Notes

- Each test is exactly 1 hour to match Day 1 test duration
- 06:00 start is NEW (Day 1 darkest test was 22:06) for pre-sunrise baseline
- All other tests repeat Day 1 times for direct comparison
- No threshold changes: We want to isolate the UNKNOWN fix impact
- Once verified, we can safely recommend threshold changes based on foreground analysis

---

**Purpose:** Establish confidence in our data before making system changes.
**Risk:** Very low — we're only verifying existing code changes, not adding new ones.
**Expected Duration:** 5 hours of tests + verification

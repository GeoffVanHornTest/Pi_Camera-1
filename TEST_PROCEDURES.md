# v0.5.0 Test Procedures

## Overview

Comprehensive three-phase testing strategy for v0.5.0 release validation. Each phase builds on the previous, culminating in full end-to-end system integration testing.

**Total Time Estimate:** 24-36 hours over multiple days

---

## Phase 1: Motion Detection Performance Testing

**Duration:** 8 hours  
**Target:** ≥85% detection rate across all lighting conditions  
**Key Files:**
- `validate_dropouts.py` — detects and logs motion events
- `field_test_runner.py` — orchestrates test scenarios
- Event log analysis

### Methodology

1. **Test Environment Setup** (30 min)
   - Clear clips directory
   - Configure 8 test lighting scenarios:
     - Full daylight (outdoor)
     - Partial shade
     - Indoor bright (lights on)
     - Indoor medium
     - Indoor dim
     - IR night mode
     - Flashing lights (strobe test)
     - Darkness transition (day→night)

2. **Controlled Motion Events** (7.5 hours)
   - 10 motion events per lighting condition = 80 total events
   - Each event: 5-10 seconds of deliberate motion
   - Log timestamp, lighting condition, expected detection
   - Measure: detection latency, false positives, dropouts

3. **Data Collection**
   - Automated via `field_test_runner.py`
   - Captures: event timestamps, raw frames, motion scores
   - Outputs: `test_results_phase1.json`

4. **Pass/Fail Criteria**
   - ✅ **PASS:** ≥85% detection across all 8 conditions
   - ✅ **PASS:** <2% false positive rate
   - ✅ **PASS:** Motion latency <500ms (from motion onset to clip save)
   - ❌ **FAIL:** Any condition <70% detection
   - ❌ **FAIL:** Consecutive dropouts >3 events

### Validation Command
```bash
python field_test_runner.py --phase 1 --duration 8h --verbose
python validate_dropouts.py test_results_phase1.json
```

### Analysis
```bash
# Motion detection efficiency
grep "DETECT" event_log.txt | wc -l
grep "FALSE_POS" event_log.txt | wc -l
grep "DROPOUT" event_log.txt | wc -l
```

---

## Phase 2: Recording Quality Testing

**Duration:** 4 hours  
**Target:** 100% successful MP4 conversion  
**Key Files:**
- `validate_thresholds.py` — MP4 validation
- Recording log output

### Methodology

1. **Recording Trigger & Capture** (2 hours)
   - Trigger 20 motion events across different lighting
   - Capture raw H.264 video + motion metadata
   - Verify file creation timestamps

2. **H.264 → MP4 Conversion** (1 hour)
   - ffmpeg processing via `video_recorder.py`
   - Measure conversion time per clip
   - Verify codec, bitrate, resolution (1920×1440 @ 20fps target)

3. **Playback Verification** (1 hour)
   - Play each MP4 in VLC/native player
   - Check: no corruption, smooth playback, correct duration
   - Verify: overlay timestamp accuracy
   - Audio: check for artifacts (if audio enabled)

### Pass/Fail Criteria
- ✅ **PASS:** 100% of clips converted to valid MP4
- ✅ **PASS:** All clips play without errors
- ✅ **PASS:** Duration matches expected (pre-roll + motion + post-roll)
- ✅ **PASS:** Timestamps overlay correct within ±100ms
- ❌ **FAIL:** Any failed conversion
- ❌ **FAIL:** Any playback artifacts or corruption

### Validation Command
```bash
python validate_thresholds.py --mode mp4_check --input 00-clips/
```

### Manual Spot Checks
```bash
# Check clip metadata
ffprobe 00-clips/*.mp4 | grep -E "duration|codec_name|bitrate"

# Play sample clips
vlc 00-clips/motion_*.mp4 &
```

---

## Phase 3: End-to-End System Integration

**Duration:** 12-24 hours continuous  
**Target:** Uptime ≥95%, stable operation, Telegram + Dropbox sync  
**Key Files:**
- `main.py` — primary recording loop
- `event_log.txt` — all system events
- Telegram bot validation
- Dropbox API logs

### Methodology

1. **System Boot & Initialization** (10 min)
   - Start `main.py` recording service
   - Verify camera connection
   - Check event log initialization
   - Confirm Telegram bot responsiveness

2. **Free-Run Recording** (12-24 hours)
   - Leave system running continuously
   - Allow natural motion events (not forced)
   - Monitor for crashes, hangs, or degradation
   - Log all events to `event_log.txt`

3. **Telegram Notifications**
   - Verify bot sends motion alerts in <2 seconds
   - Check alert includes: timestamp, clip filename, lighting condition
   - Test bot commands: `/status`, `/clips`, `/toggle`

4. **Dropbox Cloud Sync**
   - Verify clips upload to Dropbox within 5 min of recording
   - Check: no duplicate uploads, no missing clips
   - Verify file permissions/accessibility

5. **Resource Monitoring**
   - CPU usage: <60% sustained
   - Memory: <80% usage
   - Disk: monitor free space (cleanup old clips if needed)
   - Network: stable connection (no dropouts)

6. **Event Log Analysis**
   - Parse `event_log.txt` for errors/warnings
   - Count total motion events detected
   - Measure average detection latency
   - Check for any SIGTERM or crash events

### Pass/Fail Criteria
- ✅ **PASS:** System uptime ≥95% (≤36 min downtime over 12 hours)
- ✅ **PASS:** 0 crashes or unhandled exceptions
- ✅ **PASS:** Telegram notifications 100% delivery
- ✅ **PASS:** Dropbox sync 100% success, <5 min latency
- ✅ **PASS:** Resource usage stable (no memory leaks)
- ✅ **PASS:** Motion detection working in natural lighting
- ❌ **FAIL:** Any unexpected shutdown
- ❌ **FAIL:** Any lost clips
- ❌ **FAIL:** Notification delivery <90%

### Validation Commands
```bash
# Start system
python main.py &
sleep 2
echo "System started at $(date)"

# Monitor in real-time (another terminal)
tail -f event_log.txt | grep -E "DETECT|ERROR|UPLOAD"

# After 12+ hours, analyze
python validate_dropouts.py event_log.txt
wc -l event_log.txt
grep "DETECT" event_log.txt | wc -l
grep "UPLOAD_SUCCESS" event_log.txt | wc -l
grep "ERROR" event_log.txt | wc -l
```

### Telegram Testing
```bash
# Send test command to bot (configure with YOUR bot token and chat ID in .env)
# From phone/computer: /status → should respond with uptime
# /clips → should list recent clips
```

---

## Approval Checklist

### Phase 1: Motion Detection ✓
- [ ] All 8 lighting scenarios tested
- [ ] ≥85% detection rate achieved
- [ ] False positive rate <2%
- [ ] Motion latency <500ms
- [ ] No consecutive dropouts
- [ ] `test_results_phase1.json` saved

### Phase 2: Recording Quality ✓
- [ ] 20+ clips created and converted
- [ ] 100% conversion success
- [ ] All clips play without corruption
- [ ] Duration matches expected
- [ ] Overlay timestamps accurate
- [ ] `validate_thresholds.py` passed

### Phase 3: End-to-End ✓
- [ ] 12+ hour continuous run completed
- [ ] Uptime ≥95%
- [ ] 0 crashes or exceptions
- [ ] Telegram notifications working
- [ ] Dropbox sync 100% success
- [ ] Resource usage stable
- [ ] Event log analyzed
- [ ] Sign-off date: ____________
- [ ] Sign-off by: ____________

---

## Post-Test Cleanup

```bash
# Archive test results
mkdir -p backups/test_v0.5.0_$(date +%Y%m%d)
cp event_log.txt backups/test_v0.5.0_$(date +%Y%m%d)/
cp test_results_phase*.json backups/test_v0.5.0_$(date +%Y%m%d)/
tar -czf backups/test_v0.5.0_$(date +%Y%m%d).tar.gz backups/test_v0.5.0_$(date +%Y%m%d)/

# Clean up test clips (optional)
rm -rf 00-clips/*
touch 00-clips/.gitkeep

# Reset event log
> event_log.txt
```

---

## Notes

- **Lighting Conditions:** Use same 8 scenarios for all three phases for consistency
- **Latency Measurement:** Use frame timestamps + system clock sync
- **Network Stability:** Test during stable internet hours; re-run Phase 3 if network issues occur
- **Automation:** Use `field_test_runner.py` to log timing automatically

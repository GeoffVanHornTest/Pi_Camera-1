"""
Configuration Defaults — All tunable parameters for motion detection and recording.

These values are calibrated from field testing. Can be overridden via config_overrides.json.
Last updated: 2026-12-15 (Phase 4 completion)
"""

# ============================================================================
# MOTION DETECTION THRESHOLDS
# ============================================================================

# Day/night brightness classification
BRIGHTNESS_THRESHOLD = 60  # Mean grayscale pixel value (0-255) separating day from night
MOTION_THRESHOLD_DAY = 7500  # px² - minimum blob area in good light
MOTION_THRESHOLD_NIGHT = 7500  # px² - minimum blob area in IR/dark mode

# Note: Both thresholds currently equal, calibrated from overnight field dataset
# (midnight–9:45am, 19 clips). Will be tuned independently as more night data collected.


# ============================================================================
# FILTER STAGE PARAMETERS
# ============================================================================

# Filter 0: Scene-change gate (prevents false triggers from illumination changes)
SCENE_CHANGE_THRESHOLD = 5.0  # Gray-unit delta that arms gate
# Calibrated: catches AGC steps (~10+ units); ignores sunrise drift (~0.03 units/5s)
SCENE_CHANGE_WINDOW_SEC = 5  # Rolling brightness window length (seconds)
SCENE_CHANGE_WINDOW_FRAMES = int(SCENE_CHANGE_WINDOW_SEC * 30)  # Derived: 150 at 30fps
SCENE_CHANGE_SUPPRESS_SEC = 10  # Suppression duration after gate fires (~300 frames at 30fps)

# Filter 1: Large-blob gate
# (Automatic: any contour < MOTION_THRESHOLD is rejected)

# Filter 2: Blob coherence gate
# Coherence = largest_blob_area / total_foreground_pixels
# Person: typically 0.7-0.95
# Wind/leaves: typically 0.05-0.20
MIN_BLOB_COHERENCE = 0.30  # Single largest blob must be ≥30% of total foreground

# Filter 3: Consecutive-frame gate
MIN_CONSECUTIVE_FRAMES = 3  # Frames at 30fps = ~100ms. Rejects single-frame noise/glitches.


# ============================================================================
# BACKGROUND SUBTRACTION
# ============================================================================

MOG2_HISTORY_FRAMES = 500  # Number of frames MOG2 learns from
MOG2_DETECT_SHADOWS = False  # Disable on IR cameras (unreliable shadows)
MOG2_SHADOW_THRESHOLD = 0.5  # (Unused, since DETECT_SHADOWS=False)


# ============================================================================
# CLIP TIMING & RECORDING
# ============================================================================

# Pre-roll (ring buffer)
PRE_ROLL_SEC = 8  # Seconds before motion trigger to include
FPS = 30  # Frames per second
VIDEO_BITRATE_BPS = 2_500_000  # H.264 target bitrate (bits/second)

# Post-motion buffer (trailing buffer)
POST_MOTION_BUFFER_SEC = 20  # Seconds after motion stops before ending clip

# Watchdog (prevents infinite clips during continuous motion)
MAX_RECORD_SEC = 120  # Hard cap on clip duration (seconds)

# Cooldown between events
MOTION_COOLDOWN_SEC = 5  # Minimum time between new recording events


# ============================================================================
# CAMERA SETTINGS
# ============================================================================

CAMERA_RESOLUTION = (1920, 1440)  # (width, height)
CAMERA_FPS = 30  # Frames per second
CAMERA_ROTATION = 0  # Degrees (0, 90, 180, 270)
CAMERA_EXPOSURE_MODE = "auto"  # auto, sports, night, etc.
CAMERA_AWB_MODE = "auto"  # Auto white balance mode


# ============================================================================
# FILE MANAGEMENT
# ============================================================================

CLIPS_DIR = "00-clips"
LOG_DIR = "05-logs"
MAX_LOCAL_CLIPS = 100  # Keep at most this many clips locally
CLEANUP_MIN_FREE_MB = 500  # Delete old clips if free space < this


# ============================================================================
# NOTIFICATIONS
# ============================================================================

# Telegram bot (if configured via .env)
TELEGRAM_ENABLED = False
TELEGRAM_NOTIFICATION_COOLDOWN_SEC = 60  # Min time between notifications

# Dropbox sync (if configured via .env)
DROPBOX_ENABLED = False
DROPBOX_UPLOAD_TIMEOUT_SEC = 300


# ============================================================================
# LOGGING & DIAGNOSTICS
# ============================================================================

EVENT_LOG_PATH = "event_log.txt"
LOG_LEVEL = "INFO"  # DEBUG, INFO, WARNING, ERROR
VERBOSE_LOGGING = False


# ============================================================================
# TUNING NOTES & CALIBRATION DATA
# ============================================================================

"""
CALIBRATION HISTORY
====================

v0.4.3 (Baseline)
- MOTION_THRESHOLD_DAY: 10,000 → 7,500 (reduced to catch smaller subjects)
- Reduced false negatives in indoor medium lighting
- Overnight field dataset: midnight-9:45am, 19 clips

v0.5.0 (Phase 4 Completion)
- Scene change gate added to handle AGC/AEC step transitions
- SCENE_CHANGE_THRESHOLD calibrated at 5.0 gray units
- Blob coherence threshold validated at 0.30
- Min consecutive frames set to 3 (100ms @ 30fps)
- Both day and night thresholds remain equal (7,500 px²)

KNOWN ISSUES
============

1. Motion threshold assumes 1920×1440 resolution
   - If resolution changes, thresholds need recalibration
   - Rough formula: threshold ∝ (resolution_megapixels)

2. Scene change gate may miss slow AGC transitions
   - Sunrise/sunset gradual drift won't be detected
   - Only catches discrete steps > 5 gray units

3. Night mode (MOTION_THRESHOLD_NIGHT) is undertested
   - Only 19 clips collected so far
   - Consider tuning separately as more data accumulates

NEXT STEPS FOR TUNING
=====================

1. Collect more night-mode data (100+ clips)
2. Test in different environments (outdoor, covered area, etc.)
3. Measure actual coherence scores for real objects (people, animals, vehicles)
4. Consider time-of-day based thresholds (morning vs evening transitions)
"""

# motion_detector.py
import time
from collections import deque

import config
import cv2
import event_log
import numpy as np

_bg_subtractor = cv2.createBackgroundSubtractorMOG2(detectShadows=False)
_last_motion = 0.0
_latest_fg_mask = None  # Store latest foreground mask for visualization

# Filter state — reset between motion events via reset_motion_state().
_consecutive_motion_frames = 0  # count of back-to-back frames that passed all blob checks
_centroid_history = deque(maxlen=config.CENTROID_HISTORY_LEN)  # (cx, cy) ring buffer

# Scene-change gate state — rolling brightness window + suppress timer.
_brightness_history: deque = deque(maxlen=config.SCENE_CHANGE_WINDOW_FRAMES)
_scene_suppress_until: float = 0.0
_last_gate_brightness: float = -1.0  # previous frame's background brightness; -1.0 = no prior frame


# --- Brightness Metrics (Step 1: Helper Functions) ---

def calculate_luma(frame: np.ndarray) -> float:
    """Calculate luminance (Y channel) from BGR frame.

    Luma = 0.299*R + 0.587*G + 0.114*B (ITU-R BT.601)
    Perceptually accurate brightness metric.

    Args:
        frame: BGR numpy.ndarray from camera

    Returns:
        float: Mean luma value (0-255)
    """
    b, g, r = cv2.split(frame)
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    return np.mean(luma)


def calculate_blue_channel(frame: np.ndarray) -> float:
    """Calculate mean of blue channel.

    Useful for IR illumination detection. IR lights reflect strongly
    in blue channel when IR filter is present.

    Args:
        frame: BGR numpy.ndarray from camera

    Returns:
        float: Mean blue channel value (0-255)
    """
    b = frame[:, :, 0]  # OpenCV uses BGR order
    return np.mean(b)


def calculate_grey(frame: np.ndarray) -> float:
    """Calculate grayscale mean (average of RGB).

    Less perceptually accurate than luma, but simple.

    Args:
        frame: BGR numpy.ndarray from camera

    Returns:
        float: Mean grayscale value (0-255)
    """
    return np.mean(frame)


def calculate_scene_change(luma_current: float, luma_previous: float) -> float:
    """Calculate frame-to-frame brightness change.

    Magnitude indicates scene activity or transitions. Used to detect
    environment changes (lights on/off, AGC/AEC steps).

    Args:
        luma_current: Current frame's luma value
        luma_previous: Previous frame's luma value

    Returns:
        float: Absolute difference in luma (0-255)
    """
    return abs(luma_current - luma_previous)


# --- Lighting Environment Classification (Step 2) ---

class LightingEnvironmentClassifier:
    """Classifies lighting conditions based on frame brightness metrics.

    Maintains state to smooth transitions between environments and prevent
    flickering at environment boundaries.
    """

    def __init__(self):
        """Initialize classifier with default state."""
        self.current_env = "DAYTIME"
        self.confidence = 1.0
        self.history = []
        self.max_history = 10

    def classify(self, luma: float, blue: float, scene_change: float = 0) -> tuple:
        """Classify environment based on brightness metrics.

        Args:
            luma: Luminance (0-255)
            blue: Blue channel mean (0-255)
            scene_change: Frame-to-frame brightness delta (default 0)

        Returns:
            tuple: (env_class, confidence) where env_class is one of:
                'DAYTIME', 'TWILIGHT', 'NIGHT_NO_IR', 'NIGHT_WITH_IR', 'ANOMALY'
                and confidence is 0.0-1.0
        """
        if luma > 80:
            if blue > 100:
                return "DAYTIME", 0.95
            else:
                # Bright but non-blue: likely daytime (foliage, warm/tungsten
                # lighting, overcast) rather than a genuine anomaly (#60).
                # Lower confidence than the blue>100 case, but still enough
                # to switch environment via the hysteresis check.
                return "DAYTIME", 0.80
        elif 60 <= luma <= 80:
            return "TWILIGHT", 0.85
        else:
            if blue > 110:
                return "NIGHT_WITH_IR", 0.90
            elif 90 <= blue <= 110:
                return "NIGHT_NO_IR", 0.65
            else:
                return "NIGHT_NO_IR", 0.90

    def update(self, luma: float, blue: float, scene_change: float = 0) -> tuple:
        """Update environment state with hysteresis (smoothing).

        Prevents rapid oscillation at environment boundaries.

        Args:
            luma: Luminance (0-255)
            blue: Blue channel mean (0-255)
            scene_change: Frame-to-frame brightness delta (default 0)

        Returns:
            tuple: (current_env, confidence)
        """
        env_candidate, confidence = self.classify(luma, blue, scene_change)

        if confidence > 0.8:
            self.current_env = env_candidate
            self.confidence = confidence
        else:
            if env_candidate == self.current_env:
                self.confidence = max(self.confidence, confidence)
            elif confidence >= 0.7:
                self.current_env = env_candidate
                self.confidence = confidence

        self.history.append({
            "luma": luma,
            "blue": blue,
            "env": self.current_env,
            "confidence": self.confidence,
        })

        if len(self.history) > self.max_history:
            self.history.pop(0)

        return self.current_env, self.confidence

    def get_current_env(self) -> str:
        """Get current environment classification."""
        return self.current_env

    def get_debug_info(self) -> dict:
        """Return debug info for logging."""
        return {
            "current_env": self.current_env,
            "confidence": self.confidence,
            "history_size": len(self.history),
        }

    def reset(self) -> None:
        """Reset to initial state so the next event classifies from scratch."""
        self.current_env = "DAYTIME"
        self.confidence = 1.0
        self.history = []


# Initialize global environment classifier instance
_env_classifier = LightingEnvironmentClassifier()
_prev_luma: float = -1.0  # Previous frame luma for scene change calc


# --- Step 3: Dynamic Threshold Integration ---

def _get_adaptive_thresholds(env: str) -> dict:
    """Get threshold profile for the detected environment.

    Args:
        env: Environment class (DAYTIME, TWILIGHT, NIGHT_NO_IR, NIGHT_WITH_IR, ANOMALY)

    Returns:
        dict: Threshold profile with motion_threshold, coherence, gates, etc.
    """
    return config.THRESHOLD_PROFILES.get(env, config.THRESHOLD_PROFILES["ANOMALY"])


def _apply_luma_gate(luma: float, thresholds: dict) -> tuple:
    """Check if frame should be rejected by luma gate.

    Args:
        luma: Current frame luminance (0-255)
        thresholds: Threshold profile dict

    Returns:
        tuple: (gate_triggered, reason) where gate_triggered is bool
    """
    if not thresholds.get("apply_luma_gate", False):
        return False, None

    luma_max = thresholds.get("luma_max")
    if luma_max is not None and luma > luma_max:
        return True, f"luma_gate: {luma:.1f} > {luma_max}"

    return False, None


def _apply_blue_gate(blue: float, thresholds: dict) -> tuple:
    """Check if frame should be rejected by blue channel gate.

    Args:
        blue: Current frame blue channel mean (0-255)
        thresholds: Threshold profile dict

    Returns:
        tuple: (gate_triggered, reason) where gate_triggered is bool
    """
    if not thresholds.get("apply_blue_gate", False):
        return False, None

    blue_min = thresholds.get("blue_min")
    if blue_min is not None and blue < blue_min:
        return True, f"blue_gate: {blue:.1f} < {blue_min}"

    return False, None


def reset_motion_state() -> None:
    """Reset per-event filter counters.

    Call when a recording session ends so the next motion event must earn
    its consecutive-frame count from scratch rather than inheriting leftover
    state from the previous clip.
    """
    global _consecutive_motion_frames, _prev_luma
    _consecutive_motion_frames = 0
    _centroid_history.clear()
    _brightness_history.clear()
    _env_classifier.reset()
    _prev_luma = -1.0
    # _scene_suppress_until intentionally NOT reset — the gate timer is a
    # property of the external scene, not of the per-clip detection state.
    # Zeroing it here would re-enable detection mid-transition if a clip
    # ends while the gate is still suppressing (#100).


def _is_scene_transition(gray: float) -> bool:
    """Return True if the rolling brightness window shows a significant jump.

    Appends gray to the history on every call. Once the window is full,
    returns True when the end-to-end delta exceeds SCENE_CHANGE_THRESHOLD.
    A delta this large indicates a global illumination change (AGC/AEC step,
    lights on/off) rather than a person moving through the frame.
    """
    _brightness_history.append(gray)
    if len(_brightness_history) < _brightness_history.maxlen:
        return False
    return abs(_brightness_history[-1] - _brightness_history[0]) > config.SCENE_CHANGE_THRESHOLD


def detect(frame: np.ndarray) -> tuple[bool, np.ndarray]:
    """Analyse a frame for motion — layered filter pipeline.

    The pipeline runs four stages in order. Each stage must pass before the
    next runs. Failure at any stage resets the consecutive-frame counter so
    flickering noise cannot accumulate credit across interruptions.

    Pipeline:
        0. Scene-change gate: if mean frame brightness jumps significantly
           over the rolling window, suppress detection for SCENE_CHANGE_SUPPRESS_SEC
           while MOG2 re-adapts to the new illumination level. MOG2 continues
           updating even while suppressed.
        1. MOG2 foreground mask + large-blob gate (blob area > threshold).
        2. Blob coherence: largest blob must account for MIN_BLOB_COHERENCE
           fraction of all foreground pixels. Person = one big shape;
           leaves = many scattered specks.
        3. Consecutive-frame gate: MIN_CONSECUTIVE_FRAMES back-to-back passes
           required before returning True. Eliminates single-frame flickers.
        4. Centroid history update. Not yet a hard gate — tracked for the
           translation-vs-oscillation discriminator in the next calibration step.

    Args:
        frame: A BGR numpy.ndarray from camera.get_frame().

    Returns:
        tuple: (motion_detected, frame) where motion_detected is a bool
        and frame is the original frame unchanged.
    """
    global _consecutive_motion_frames, _scene_suppress_until, _last_gate_brightness, _prev_luma

    gray_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    brightness = cv2.mean(gray_frame)[0]

    # --- Step 3: Calculate brightness metrics for environment detection ---
    luma = calculate_luma(frame)
    blue = calculate_blue_channel(frame)
    scene_change = calculate_scene_change(luma, _prev_luma) if _prev_luma >= 0 else 0
    _prev_luma = luma

    # --- Step 3: Classify lighting environment ---
    env, env_confidence = _env_classifier.update(luma, blue, scene_change)
    adaptive_thresholds = _get_adaptive_thresholds(env)
    threshold = adaptive_thresholds.get("motion_threshold", config.MOTION_THRESHOLD_NIGHT)

    # Always apply MOG2 so the model keeps adapting to the current scene,
    # even when the scene-change gate is suppressing motion detection below.
    global _latest_fg_mask
    fg_mask = _bg_subtractor.apply(frame)
    _latest_fg_mask = fg_mask  # Store for visualization

    # Gate brightness from background pixels only — excludes any large/close
    # subject from shifting the brightness metric and arming the gate against
    # itself (#97). Falls back to full-frame mean if MOG2 has no background yet.
    bg_mask = cv2.bitwise_not(fg_mask)
    bg_count = cv2.countNonZero(bg_mask)
    gate_brightness = cv2.mean(gray_frame, mask=bg_mask)[0] if bg_count > 0 else brightness

    # --- Scene-change gate (Filter 0) ---
    # Two-stage check. Stage A catches instantaneous single-frame AGC/AEC steps
    # before the rolling window accumulates enough history (#104). Stage B catches
    # slower transitions using the 5-second rolling window (#96). Both arm
    # SCENE_CHANGE_SUPPRESS_SEC of suppression. The timer uses max() so it only
    # ever moves forward: each trigger during an ongoing transition extends it to
    # now + SUPPRESS_SEC. Total suppression from the first trigger therefore equals
    # the transition duration plus SUPPRESS_SEC — a 5 s sunrise step suppresses for
    # ~15 s, not 10 s. This is intentional: detection resumes SUPPRESS_SEC after
    # the scene stabilises, not SUPPRESS_SEC after it started changing (#98).
    now = time.time()

    # Stage A — instant-step pre-filter
    prev_gate_brightness = _last_gate_brightness
    _last_gate_brightness = gate_brightness
    instant_delta = abs(gate_brightness - prev_gate_brightness)
    if prev_gate_brightness >= 0.0 and instant_delta > config.INSTANT_STEP_THRESHOLD:
        if now >= _scene_suppress_until:
            event_log.log(
                "SCENE_CHANGE",
                f"instant step {instant_delta:.1f} gray units",
            )
        _scene_suppress_until = max(_scene_suppress_until, now + config.SCENE_CHANGE_SUPPRESS_SEC)
        _consecutive_motion_frames = 0
        _centroid_history.clear()
        return False, frame

    # Stage B — rolling-window gate
    if _is_scene_transition(gate_brightness):
        if now >= _scene_suppress_until:
            event_log.log(
                "SCENE_CHANGE",
                f"rolling gate — delta >{config.SCENE_CHANGE_THRESHOLD:.0f}"
                f" over {config.SCENE_CHANGE_WINDOW_SEC}s",
            )
        _scene_suppress_until = max(_scene_suppress_until, now + config.SCENE_CHANGE_SUPPRESS_SEC)
        _consecutive_motion_frames = 0
        _centroid_history.clear()
        return False, frame

    if now < _scene_suppress_until:
        _consecutive_motion_frames = 0
        _centroid_history.clear()
        return False, frame

    # --- Step 3: Apply environment-specific brightness gates ---
    luma_triggered, luma_reason = _apply_luma_gate(luma, adaptive_thresholds)
    if luma_triggered:
        event_log.log("BRIGHTNESS_GATE", luma_reason)
        _consecutive_motion_frames = 0
        _centroid_history.clear()
        return False, frame

    blue_triggered, blue_reason = _apply_blue_gate(blue, adaptive_thresholds)
    if blue_triggered:
        event_log.log("BRIGHTNESS_GATE", blue_reason)
        _consecutive_motion_frames = 0
        _centroid_history.clear()
        return False, frame

    contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    # --- Filter 1: large-blob gate ---
    # At least one contour must exceed the area threshold. Anything smaller
    # (insects, sensor noise, compression artifacts) is ignored here.
    if not any(cv2.contourArea(c) > threshold for c in contours):
        _consecutive_motion_frames = 0
        _centroid_history.clear()
        return False, frame

    # --- Filter 2: blob coherence ---
    # A person produces one dominant blob; windblown foliage scatters into
    # many small disconnected specks. Coherence = largest blob area / total
    # foreground pixels. Low coherence means the movement is fragmented.
    # Use environment-specific coherence threshold (Step 3).
    total_fg = cv2.countNonZero(fg_mask)
    if total_fg > 0:
        largest_area = max(cv2.contourArea(c) for c in contours)
        coherence = largest_area / total_fg
        min_coherence = adaptive_thresholds.get("min_blob_coherence", config.MIN_BLOB_COHERENCE)
        if coherence < min_coherence:
            _consecutive_motion_frames = 0
            _centroid_history.clear()
            return False, frame

    # --- Centroid tracking (infrastructure — not yet a hard gate) ---
    # Track the centroid of the largest blob over time. Steady translation
    # indicates a person moving across the frame; oscillation around a fixed
    # point indicates foliage or reflections. The history is kept for the
    # translation-vs-oscillation discriminator in the next calibration step.
    largest_blob = max(contours, key=cv2.contourArea)
    M = cv2.moments(largest_blob)
    if M["m00"] > 0:
        cx = int(M["m10"] / M["m00"])
        cy = int(M["m01"] / M["m00"])
        _centroid_history.append((cx, cy))

    # --- Filter 3: consecutive-frame gate ---
    # Require MIN_CONSECUTIVE_FRAMES successive frames to all pass Filters 1
    # and 2 before returning True. A single bright flash or brief leaf flutter
    # cannot accumulate across gaps — Filter 1/2 failure resets the counter.
    _consecutive_motion_frames += 1
    if _consecutive_motion_frames < config.MIN_CONSECUTIVE_FRAMES:
        return False, frame

    return True, frame


def get_current_env() -> str:
    """Return the current environment classification.

    Call after detect() to get the environment classification for the current frame.

    Returns:
        str: One of 'DAYTIME', 'TWILIGHT', 'NIGHT_NO_IR', 'NIGHT_WITH_IR', 'ANOMALY'
    """
    global _env_classifier
    return _env_classifier.get_current_env()


def get_fg_mask() -> np.ndarray:
    """Return the latest foreground mask from MOG2.

    Used for visualization — shows all detected motion regions as white pixels.
    Call after detect() to get the current frame's mask.

    Returns:
        np.ndarray: Foreground mask (same shape as frame, binary 0/255 values)
    """
    global _latest_fg_mask
    return _latest_fg_mask if _latest_fg_mask is not None else np.array([])


def new_event_allowed() -> bool:
    """Return True if enough time has passed to treat this as a new motion event.

    Separate from detect() so the recording loop can key off the raw motion
    signal while only new clips and alerts are cooldown-gated.

    Returns:
        bool: True if MOTION_COOLDOWN_SEC has elapsed since the last event.
    """
    global _last_motion
    now = time.time()
    if now - _last_motion > config.MOTION_COOLDOWN_SEC:
        _last_motion = now
        return True
    return False
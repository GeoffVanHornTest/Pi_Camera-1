#!/usr/bin/env python3
"""Debug script to check actual frame dimensions from camera."""

import camera
import config

print(f"Config RESOLUTION: {config.RESOLUTION if hasattr(config, 'RESOLUTION') else 'NOT SET'}")
print(f"Config FPS: {config.FPS}")

# Get a few frames and check their dimensions
for i in range(5):
    frame = camera.get_frame()
    if frame is not None:
        h, w = frame.shape[:2]
        print(f"Frame {i+1}: {w}x{h} (shape: {frame.shape})")
    else:
        print(f"Frame {i+1}: None")

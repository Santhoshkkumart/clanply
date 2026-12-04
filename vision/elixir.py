"""Conservative HSV estimate of filled elixir pixels."""
from __future__ import annotations

import cv2
import numpy as np


def detect_elixir(crop: np.ndarray, maximum: int = 10) -> tuple[int | None, float]:
    if crop.size == 0:
        return None, 0.0
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    # Purple elixir band; calibrated region should exclude most surrounding UI.
    mask = cv2.inRange(hsv, np.array([125, 65, 65]), np.array([165, 255, 255]))
    column_fill = np.mean(mask > 0, axis=0)
    if column_fill.size == 0:
        return None, 0.0
    active = column_fill >= 0.35
    fraction = float(np.count_nonzero(active) / active.size)
    # Confidence is high when columns are clearly above or below the fill cutoff,
    # and low when many columns sit near the ambiguous boundary.
    confidence = float(np.clip(np.mean(np.abs(column_fill - 0.35) / 0.65), 0, 1))
    # Floor the measured amount to avoid overstating spendable elixir.
    return min(maximum, int(fraction * maximum)), confidence

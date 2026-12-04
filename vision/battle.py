"""Fast local battle-screen check using the calibrated hand row and timer HUD."""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

TIMER_ROI = (0.83, 0.015, 0.995, 0.085)


def _pixels(rect: tuple[float, float, float, float], width: int, height: int) -> tuple[int, int, int, int]:
    x1, y1, x2, y2 = rect
    return (max(0, round(x1 * width)), max(0, round(y1 * height)),
            min(width, round(x2 * width)), min(height, round(y2 * height)))


def detect_battle_active(frame: Any, profile: dict[str, Any]) -> bool:
    """Require both the live timer HUD and four visible hand-card frames."""
    if frame is None or frame.size == 0 or len(profile.get("cards", [])) != 4:
        return False
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = _pixels(TIMER_ROI, width, height)
    timer = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    if timer.size == 0:
        return False
    timer_edges = cv2.Canny(timer, 60, 140)
    timer_edge_ratio = float(np.mean(timer_edges > 0))
    white_text_ratio = float(np.mean(timer > 200))
    if timer_edge_ratio < 0.07 or white_text_ratio < 0.04:
        return False

    card_edge_ratios = []
    for roi in profile["cards"]:
        ax, ay, bx, by = _pixels(tuple(roi), width, height)
        crop = frame[ay:by, ax:bx]
        if crop.size == 0:
            return False
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 60, 140)
        card_edge_ratios.append(float(np.mean(edges > 0)))
    return all(ratio >= 0.05 for ratio in card_edge_ratios)

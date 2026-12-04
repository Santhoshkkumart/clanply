"""Normalized viewport calibration profile utilities."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TARGETS = ("middle", "left_bridge", "right_bridge", "left_lane", "right_lane", "back_left", "back_right")


def validate_profile(profile: dict[str, Any], width: int, height: int, tolerance: float = 0.015) -> None:
    if not isinstance(profile, dict) or profile.get("fixture_only"):
        raise ValueError("use a measured calibration profile, not the example fixture")
    if width <= 0 or height <= 0:
        raise ValueError("viewport dimensions must be positive")
    ratio = profile.get("viewport_aspect_ratio")
    if not isinstance(ratio, (int, float)) or abs(width / height - ratio) > tolerance:
        raise ValueError("viewport aspect ratio does not match calibration")
    cards = profile.get("cards", [])
    elixir = profile.get("elixir", [])
    arena = profile.get("arena", [])
    targets = profile.get("targets", {})
    if len(cards) != 4 or set(targets) != set(TARGETS):
        raise ValueError("calibration must contain four card ROIs and all seven targets")
    def check_rect(rect: Any, label: str) -> tuple[float, float, float, float]:
        if not isinstance(rect, (list, tuple)) or len(rect) != 4 or any(not isinstance(v, (int, float)) for v in rect):
            raise ValueError(f"{label} must be a normalized rectangle")
        x1, y1, x2, y2 = map(float, rect)
        if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
            raise ValueError(f"{label} is outside normalized viewport bounds")
        return x1, y1, x2, y2

    card_rects = [check_rect(rect, f"card slot {index}") for index, rect in enumerate(cards, 1)]
    for index, (x1, y1, x2, y2) in enumerate(card_rects, 1):
        if not (0.07 <= x2-x1 <= 0.24 and 0.06 <= y2-y1 <= 0.20 and y1 >= 0.70):
            raise ValueError(f"card slot {index} ROI has implausible size or is not in the hand row")
    for index, rect in enumerate(card_rects):
        for other in card_rects[index+1:]:
            overlap_x = max(0.0, min(rect[2], other[2]) - max(rect[0], other[0]))
            overlap_y = max(0.0, min(rect[3], other[3]) - max(rect[1], other[1]))
            if overlap_x * overlap_y > 0.002:
                raise ValueError("card slot ROIs overlap")
    ex1, ey1, ex2, ey2 = check_rect(elixir, "elixir ROI")
    if ex2-ex1 < 0.35 or ey1 < 0.88 or ey2-ey1 > 0.08:
        raise ValueError("elixir ROI must be a thin horizontal bar near the bottom of the viewport")
    ax1, ay1, ax2, ay2 = check_rect(arena, "arena ROI")
    if ax2-ax1 < 0.60 or ay2-ay1 < 0.45 or ay1 > 0.30 or ay2 > 0.92:
        raise ValueError("arena ROI has implausible size or location")
    own_half_min_y = ay1 + 0.45 * (ay2-ay1)
    for name, point in targets.items():
        if not isinstance(point, (list, tuple)) or len(point) != 2 or any(not isinstance(v, (int, float)) for v in point):
            raise ValueError(f"target {name} must be a normalized point")
        x, y = map(float, point)
        if not (ax1 <= x <= ax2 and own_half_min_y <= y <= ay2):
            raise ValueError(f"target {name} is outside the player's arena half")


def point_pixels(point: list[float], width: int, height: int) -> list[int]:
    return [max(0, min(width, round(point[0] * width))), max(0, min(height, round(point[1] * height)))]


def rect_pixels(rect: list[float], width: int, height: int) -> tuple[int, int, int, int]:
    x1, y1, x2, y2 = rect
    px1, py1 = round(x1 * width), round(y1 * height)
    px2, py2 = round(x2 * width), round(y2 * height)
    return (max(0, min(width, px1)), max(0, min(height, py1)), max(0, min(width, px2)), max(0, min(height, py2)))


def load_profile(path: str | Path, width: int, height: int) -> dict[str, Any]:
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    if profile.get("review_required"):
        raise ValueError("AI calibration draft needs visual review before activation")
    validate_profile(profile, width, height)
    return profile


def save_profile(path: str | Path, profile: dict[str, Any]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")

"""Normalized viewport calibration profile utilities."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TARGETS = ("middle", "left_bridge", "right_bridge", "left_lane", "right_lane", "back_left", "back_right")


def validate_profile(profile: dict[str, Any], width: int, height: int, tolerance: float = 0.015) -> None:
    if width <= 0 or height <= 0:
        raise ValueError("viewport dimensions must be positive")
    ratio = profile.get("viewport_aspect_ratio")
    if not isinstance(ratio, (int, float)) or abs(width / height - ratio) > tolerance:
        raise ValueError("viewport aspect ratio does not match calibration")
    if len(profile.get("cards", [])) != 4 or set(profile.get("targets", {})) != set(TARGETS):
        raise ValueError("calibration must contain four card ROIs and all seven targets")


def point_pixels(point: list[float], width: int, height: int) -> list[int]:
    return [max(0, min(width, round(point[0] * width))), max(0, min(height, round(point[1] * height)))]


def rect_pixels(rect: list[float], width: int, height: int) -> tuple[int, int, int, int]:
    x1, y1, x2, y2 = rect
    px1, py1 = round(x1 * width), round(y1 * height)
    px2, py2 = round(x2 * width), round(y2 * height)
    return (max(0, min(width, px1)), max(0, min(height, py1)), max(0, min(width, px2)), max(0, min(height, py2)))


def load_profile(path: str | Path, width: int, height: int) -> dict[str, Any]:
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_profile(profile, width, height)
    return profile


def save_profile(path: str | Path, profile: dict[str, Any]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")

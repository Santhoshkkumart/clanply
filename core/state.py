"""Game state adapters and the shared snapshot contract."""
from __future__ import annotations

from copy import deepcopy
import math
import time
from typing import Any, Protocol


class StateProvider(Protocol):
    def get_game_state(self) -> dict[str, Any]: ...
    def get_visual_report(self) -> dict[str, Any]: ...


class VisionStateProvider:
    """Lazy adapter to the OpenCV provider; import performs no capture."""

    def get_game_state(self) -> dict[str, Any]:
        from vision.state import get_game_state
        return get_game_state()

    def get_visual_report(self) -> dict[str, Any]:
        from vision.state import get_visual_report
        return get_visual_report()


class MockStateProvider:
    """Deterministic state provider for dry-run development."""

    def __init__(self, state: dict[str, Any] | None = None) -> None:
        self.state = state or {
            "frame_id": 1, "captured_at": time.monotonic(), "battle_active": True,
            "window_focused": True, "window_handle": 1,
            "viewport": {"left": 100, "top": 50, "width": 720, "height": 1280},
            "elixir": 7, "elixir_confidence": 0.99,
            "minimum_deck_cost": 3,
            "hand": [
                {"slot": i, "name": name, "cost": cost,
                 "center": center, "confidence": 0.99, "playable": True}
                for i, (name, cost, center) in enumerate([
                    ("Valkyrie", 4, [180, 1120]), ("Fireball", 4, [300, 1120]),
                    ("Giant", 5, [420, 1120]), ("Arrows", 3, [540, 1120]),
                ], 1)
            ],
            "positions": {"middle": [360, 800], "left_bridge": [160, 600],
                "right_bridge": [560, 600], "left_lane": [160, 800],
                "right_lane": [560, 800], "back_left": [160, 950],
                "back_right": [560, 950]}, "errors": [],
        }

    def get_game_state(self) -> dict[str, Any]:
        state = deepcopy(self.state)
        state["source"] = "mock"
        state["captured_at"] = time.monotonic()
        return state

    def get_visual_report(self) -> dict[str, Any]:
        state = self.get_game_state()
        return {"frame_id": state["frame_id"], "captured_at": state["captured_at"],
                "enemy_troops": [], "battle_situation": "unknown",
                "errors": ["visual analysis is unavailable in mock mode"]}


def validate_snapshot(state: dict[str, Any]) -> list[str]:
    if not isinstance(state, dict):
        return ["snapshot must be an object"]
    errors: list[str] = []
    for key in ("frame_id", "captured_at", "battle_active", "window_focused", "window_handle", "viewport", "elixir", "elixir_confidence", "hand", "positions", "errors"):
        if key not in state:
            errors.append(f"missing {key}")
    viewport = state.get("viewport") or {}
    if not isinstance(viewport, dict) or not all(isinstance(viewport.get(k), int) and not isinstance(viewport.get(k), bool) and viewport[k] > 0 for k in ("width", "height")):
        errors.append("invalid viewport dimensions")
    if isinstance(viewport, dict) and not all(isinstance(viewport.get(k), int) and not isinstance(viewport.get(k), bool) for k in ("left", "top")):
        errors.append("invalid desktop viewport origin")
    if not isinstance(state.get("hand"), list) or len(state.get("hand", [])) != 4:
        errors.append("hand must contain four slots")
    else:
        for expected, slot in enumerate(state["hand"], 1):
            if not isinstance(slot, dict) or slot.get("slot") != expected:
                errors.append("hand slots must be objects numbered 1 through 4")
                break
            if slot.get("name") is not None and not isinstance(slot.get("name"), str):
                errors.append("card name must be text or null")
                break
            if slot.get("name") is None and slot.get("cost") is not None:
                errors.append("unknown cards must have null cost")
                break
            cost = slot.get("cost")
            if cost is not None and (not isinstance(cost, int) or isinstance(cost, bool) or not 0 <= cost <= 10):
                errors.append("invalid card cost")
                break
            confidence = slot.get("confidence")
            if not isinstance(confidence, (int, float)) or isinstance(confidence, bool) or not 0 <= confidence <= 1:
                errors.append("invalid card confidence")
                break
            center = slot.get("center")
            if center is not None and (not isinstance(center, (list, tuple)) or len(center) != 2 or any(not isinstance(p, int) or isinstance(p, bool) for p in center)):
                errors.append("invalid card center")
                break
    if (not isinstance(state.get("captured_at"), (int, float))
            or isinstance(state.get("captured_at"), bool)
            or not math.isfinite(state["captured_at"])):
        errors.append("invalid capture timestamp")
    if not isinstance(state.get("battle_active"), bool) or not isinstance(state.get("window_focused"), bool):
        errors.append("invalid battle or focus status")
    elixir = state.get("elixir")
    confidence = state.get("elixir_confidence")
    if elixir is not None and (not isinstance(elixir, int) or isinstance(elixir, bool) or not 0 <= elixir <= 10):
        errors.append("invalid elixir value")
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool) or not 0 <= confidence <= 1:
        errors.append("invalid elixir confidence")
    if not isinstance(state.get("positions"), dict) or not isinstance(state.get("errors"), list):
        errors.append("invalid positions or errors field")
    if isinstance(state.get("positions"), dict):
        for name, point in state["positions"].items():
            if not isinstance(point, (list, tuple)) or len(point) != 2 or any(not isinstance(p, int) or isinstance(p, bool) for p in point):
                errors.append(f"invalid target coordinates: {name}")
                break
    if state.get("battle_active") is True:
        if not isinstance(state.get("window_handle"), int) or isinstance(state.get("window_handle"), bool):
            errors.append("active battle has no valid window handle")
        if state.get("errors"):
            errors.append("active battle state contains errors")
    return errors

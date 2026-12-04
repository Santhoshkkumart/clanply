"""Game state adapters and the shared snapshot contract."""
from __future__ import annotations

from copy import deepcopy
import time
from typing import Any, Protocol


class StateProvider(Protocol):
    def get_game_state(self) -> dict[str, Any]: ...
    def get_visual_report(self) -> dict[str, Any]: ...


class MockStateProvider:
    """Deterministic state provider for dry-run development."""

    def __init__(self, state: dict[str, Any] | None = None) -> None:
        self.state = state or {
            "frame_id": 1, "captured_at": time.monotonic(), "battle_active": True,
            "window_focused": True, "window_handle": 1,
            "viewport": {"left": 100, "top": 50, "width": 720, "height": 1280},
            "elixir": 7, "elixir_confidence": 0.99,
            "hand": [
                {"slot": i, "name": name, "cost": cost,
                 "center": center, "confidence": 0.99}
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
        state["captured_at"] = time.monotonic()
        return state

    def get_visual_report(self) -> dict[str, Any]:
        state = self.get_game_state()
        return {"frame_id": state["frame_id"], "captured_at": state["captured_at"],
                "enemy_troops": [], "battle_situation": "unknown",
                "errors": ["visual analysis is unavailable in mock mode"]}


def validate_snapshot(state: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in ("frame_id", "captured_at", "battle_active", "window_focused", "viewport", "elixir", "hand", "positions"):
        if key not in state:
            errors.append(f"missing {key}")
    viewport = state.get("viewport") or {}
    if not all(isinstance(viewport.get(k), int) and viewport[k] > 0 for k in ("width", "height")):
        errors.append("invalid viewport dimensions")
    if not isinstance(state.get("hand"), list) or len(state.get("hand", [])) != 4:
        errors.append("hand must contain four slots")
    return errors

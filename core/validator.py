"""Fail-closed validation before a card deployment."""
from __future__ import annotations

import time
from typing import Any
from core.state import validate_snapshot

MAX_STATE_AGE = 0.5
MIN_CONFIDENCE = 0.85


def validate_deployment(state: dict[str, Any], card: str, location: str, *,
                        now: float | None = None, emergency_stop: bool = False,
                        live: bool = False) -> tuple[bool, str, dict[str, Any] | None]:
    if emergency_stop:
        return False, "emergency stop is active", None
    schema_errors = validate_snapshot(state)
    if schema_errors:
        return False, "invalid game state: " + "; ".join(schema_errors), None
    if not state.get("battle_active"):
        return False, "battle is not active", None
    if not state.get("window_focused"):
        return False, "game window is not focused", None
    viewport = state.get("viewport") or {}
    if not viewport.get("width") or not viewport.get("height"):
        return False, "viewport is invalid", None
    captured = state.get("captured_at")
    if not isinstance(captured, (int, float)):
        return False, "state timestamp is unknown", None
    age = (time.monotonic() if now is None else now) - captured
    if age < 0 or age > MAX_STATE_AGE:
        return False, f"state is stale ({age:.2f}s)", None
    if state.get("elixir") is None or state.get("elixir_confidence", 0) < MIN_CONFIDENCE:
        return False, "elixir is unknown or uncertain", None
    slot = next((s for s in state.get("hand", []) if (s.get("name") or "").casefold() == card.casefold()), None)
    if not slot or slot.get("confidence", 0) < MIN_CONFIDENCE or slot.get("cost") is None:
        return False, f"{card} is not confidently present in hand", None
    if state["elixir"] < slot["cost"]:
        return False, "insufficient elixir", None
    target = (state.get("positions") or {}).get(location)
    if not isinstance(target, (list, tuple)) or len(target) != 2:
        return False, f"unknown location: {location}", None
    x, y = target
    if not (0 <= x < viewport["width"] and 0 <= y < viewport["height"]):
        return False, "target is outside viewport", None
    return True, "validated", {"slot": slot, "target": [int(x), int(y)]}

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
    if not isinstance(card, str) or not card.strip():
        return False, "card must be non-empty text", None
    slot = next((s for s in state.get("hand", []) if (s.get("name") or "").casefold() == card.casefold()), None)
    if not slot or slot.get("confidence", 0) < MIN_CONFIDENCE or slot.get("cost") is None:
        return False, f"{card} is not confidently present in hand", None
    return validate_slot_deployment(state, slot["slot"], location, now=now,
                                    emergency_stop=emergency_stop, live=live,
                                    expected_card=card)


def validate_slot_deployment(state: dict[str, Any], slot_number: int, location: str, *,
                             now: float | None = None, emergency_stop: bool = False,
                             expected_cost: int | None = None, expected_card: str | None = None,
                             live: bool = False) -> tuple[bool, str, dict[str, Any] | None]:
    """Validate a player-selected hand slot without guessing its card identity."""
    if emergency_stop:
        return False, "emergency stop is active", None
    schema_errors = validate_snapshot(state)
    if schema_errors:
        return False, "invalid game state: " + "; ".join(schema_errors), None
    if isinstance(slot_number, bool) or not isinstance(slot_number, int) or not 1 <= slot_number <= 4:
        return False, "slot must be an integer from 1 to 4", None
    if not isinstance(location, str) or not location.strip():
        return False, "location must be non-empty text", None
    if live and state.get("source") == "mock":
        return False, "mock state cannot authorize live input", None
    if not state.get("battle_active"):
        return False, "battle screen was not detected", None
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
    if expected_cost is not None:
        if isinstance(expected_cost, bool) or not isinstance(expected_cost, int) or not 0 <= expected_cost <= 10:
            return False, "expected card cost is invalid", None
        if state["elixir"] < expected_cost:
            return False, "insufficient elixir for the recommended card", None
    slot = state["hand"][slot_number - 1]
    if live and (not slot.get("name") or slot.get("cost") is None
                 or slot.get("confidence", 0) < MIN_CONFIDENCE):
        return False, "current card identity is uncertain; capture a card template before live deployment", None
    if expected_card is not None:
        if not isinstance(expected_card, str) or not expected_card.strip():
            return False, "expected card is invalid", None
        observed_name = slot.get("name")
        if (isinstance(observed_name, str) and slot.get("confidence", 0) >= MIN_CONFIDENCE
                and observed_name.casefold() != expected_card.casefold()):
            return False, "hand slot changed since the recommendation", None
        if expected_cost is not None and slot.get("cost") is not None and slot["cost"] != expected_cost:
            return False, "hand slot cost changed since the recommendation", None
    if slot.get("playable") is not True:
        return False, "selected card does not appear playable from the current hand", None
    center = slot.get("center")
    if not isinstance(center, (list, tuple)) or len(center) != 2:
        return False, "selected hand slot has no calibrated center", None
    if any(not isinstance(point, int) or isinstance(point, bool) for point in center):
        return False, "selected hand slot has invalid coordinates", None
    if not (0 <= center[0] < viewport["width"] and 0 <= center[1] < viewport["height"]):
        return False, "selected hand slot is outside the viewport", None
    target = (state.get("positions") or {}).get(location)
    if not isinstance(target, (list, tuple)) or len(target) != 2:
        return False, f"unknown location: {location}", None
    x, y = target
    if not (0 <= x < viewport["width"] and 0 <= y < viewport["height"]):
        return False, "target is outside viewport", None
    if slot.get("cost") is not None and state["elixir"] < slot["cost"]:
        return False, "insufficient elixir", None
    return True, "validated", {"slot": slot, "target": [int(x), int(y)]}

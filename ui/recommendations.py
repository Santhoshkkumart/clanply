"""Filter vision-model move suggestions against the fresh local game snapshot."""
from __future__ import annotations

import time
from typing import Any

from ui.theme import CommandCardSpec
from core.state import validate_snapshot
from core.validator import MAX_STATE_AGE

MAX_RECOMMENDATION_AGE = 8.0
SPELLS = {"arrows", "fireball"}
COLORS = {
    "arrows": "#34d399", "fireball": "#fb7185", "cannon": "#38bdf8",
    "mega minion": "#a855f7", "barbarians": "#f59e0b", "goblin cage": "#00e5ff",
    "giant": "#00e5ff", "mini p.e.k.k.a": "#a855f7",
}
LOCATION_LABELS = {
    "middle": "at middle", "left_bridge": "at left bridge",
    "right_bridge": "at right bridge", "left_lane": "in left lane",
    "right_lane": "in right lane", "back_left": "at back left",
    "back_right": "at back right",
}


def make_recommendation(report: dict[str, Any], state: dict[str, Any],
                        deck: list[dict[str, Any]], *,
                        now: float | None = None) -> tuple[CommandCardSpec | None, str]:
    """Return one clickable card only when model and local safety checks agree."""
    if validate_snapshot(state):
        return None, "Waiting for a valid local screen read."
    local_age = (time.monotonic() if now is None else now) - state["captured_at"]
    if not 0 <= local_age <= MAX_STATE_AGE:
        return None, "Local screen read expired; waiting for a new capture."
    if report.get("errors"):
        return None, "Vision report unavailable: " + "; ".join(map(str, report["errors"]))
    if not state.get("battle_active") or not report.get("battle_active"):
        return None, "Waiting for a confirmed active battle."
    if not state.get("window_focused") or state.get("errors"):
        return None, "Focus the game and wait for a clean local state capture."
    timestamp = report.get("captured_at")
    age = (time.monotonic() if now is None else now) - timestamp if isinstance(timestamp, (int, float)) else float("inf")
    if age < 0 or age > MAX_RECOMMENDATION_AGE:
        return None, "Recommendation expired; analyzing the latest frame."
    if state.get("elixir") is None or state.get("elixir_confidence", 0.0) < 0.85:
        return None, "Elixir is unclear; no move is recommended."
    if report.get("elixir") is None or abs(report["elixir"] - state["elixir"]) > 1:
        return None, "The screen changed during analysis; waiting for a fresh recommendation."
    suggestion = report.get("recommendation")
    if not isinstance(suggestion, dict):
        return None, str(report.get("battle_situation") or "No clear move is recommended.")[:180]
    if suggestion.get("confidence") != "high":
        return None, "The model is uncertain, so no card is recommended."
    slot_number = suggestion.get("slot")
    if isinstance(slot_number, bool) or not isinstance(slot_number, int) or not 1 <= slot_number <= 4:
        return None, "The recommended hand slot is invalid."
    recognized = next((item for item in report.get("hand", [])
                       if isinstance(item, dict) and item.get("slot") == slot_number), None)
    if (not recognized or recognized.get("confidence") != "high"
            or recognized.get("playable") is not True
            or not isinstance(recognized.get("card"), str)
            or recognized["card"].casefold() != str(suggestion.get("card", "")).casefold()):
        return None, "The recommended card is not confidently identified as playable."
    card = next((item for item in deck if isinstance(item, dict)
                 and str(item.get("name", "")).casefold() == str(suggestion["card"]).casefold()), None)
    if not card or not isinstance(card.get("cost"), int):
        return None, "The recommended card is missing from the configured deck."
    cost = card["cost"]
    if state["elixir"] < cost:
        return None, "Not enough locally measured elixir for the recommended card."
    local_slot = state.get("hand", [])[slot_number - 1]
    if (local_slot.get("name") and local_slot.get("confidence", 0) >= 0.85
            and local_slot["name"].casefold() != str(card["name"]).casefold()):
        return None, "The hand changed during analysis; waiting for a new recommendation."
    if local_slot.get("playable") is not True:
        return None, "The selected hand slot does not look playable in the fresh local frame."
    location = suggestion.get("location")
    if location not in (state.get("positions") or {}):
        return None, "The recommended location is not in the calibrated arena targets."
    name = str(card["name"])
    kind = "spell" if name.casefold() in SPELLS else "troop"
    verb = "Cast" if kind == "spell" else "Deploy"
    location_label = LOCATION_LABELS.get(location, location.replace("_", " "))
    spec = CommandCardSpec(
        card=name,
        cost=cost,
        verb=verb,
        location=location,
        location_label=location_label,
        command_text=f"play slot {slot_number} at {location.replace('_', ' ')}",
        glow_color=COLORS.get(name.casefold(), "#00e5ff"),
        kind=kind,
        slot=slot_number,
        recommendation_reason=str(suggestion.get("reason", ""))[:180],
        generated_at=float(timestamp),
    )
    return spec, "Recommended from the current frame; click to preview or deploy."

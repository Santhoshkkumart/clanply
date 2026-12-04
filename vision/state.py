"""Shared fresh snapshot provider. Importing this module opens no windows or models."""
from __future__ import annotations

import time
from typing import Any
from config.paths import CALIBRATION, CARDS, CARD_TEMPLATES

_frame_id = 0


def _empty(errors: list[str]) -> dict[str, Any]:
    return {"frame_id": _frame_id, "captured_at": time.monotonic(), "battle_active": False,
            "window_focused": False, "window_handle": None, "viewport": None,
            "elixir": None, "elixir_confidence": 0.0,
            "hand": [{"slot": i, "name": None, "cost": None, "center": None, "confidence": 0.0} for i in range(1, 5)],
            "positions": {}, "errors": errors}


def analyze_local_frame(frame: Any, meta: dict[str, Any], *, frame_id: int = 0) -> dict[str, Any]:
    """Analyze supplied pixels for both live capture and repeatable replay checks."""
    try:
        from .calibration import load_profile, point_pixels, rect_pixels
        from .cards import load_cards, match_card
        from .elixir import detect_elixir
        from .battle import detect_battle_active
        import cv2
        h, w = frame.shape[:2]
        profile_path = CALIBRATION
        if not profile_path.exists():
            result = _empty(["calibration profile unavailable"])
            result.update(frame_id=frame_id, window_handle=meta["handle"], window_focused=meta["focused"], viewport=meta["viewport"])
            return result
        profile = load_profile(profile_path, w, h)
        deck = load_cards(CARDS)
        costs = [card.get("cost") for card in deck if isinstance(card.get("cost"), int)]
        minimum_deck_cost = min(costs) if costs else None
        hand = []
        for slot, roi in enumerate(profile["cards"], 1):
            x1, y1, x2, y2 = rect_pixels(roi, w, h)
            name, cost, confidence = match_card(frame[y1:y2, x1:x2], deck, CARD_TEMPLATES)
            card_roi = frame[y1:y2, x1:x2]
            saturation = float(cv2.cvtColor(card_roi, cv2.COLOR_BGR2HSV)[:, :, 1].mean())
            hand.append({"slot": slot, "name": name, "cost": cost,
                         "center": [(x1+x2)//2, (y1+y2)//2], "confidence": confidence,
                         "playable": saturation >= 32.0})
        x1, y1, x2, y2 = rect_pixels(profile["elixir"], w, h)
        elixir, elixir_conf = detect_elixir(frame[y1:y2, x1:x2])
        positions = {key: point_pixels(value, w, h) for key, value in profile["targets"].items()}
        battle_active = detect_battle_active(frame, profile)
        return {"frame_id": frame_id, "captured_at": meta["captured_at"], "battle_active": battle_active,
                "window_focused": bool(meta["focused"]), "window_handle": meta["handle"], "viewport": meta["viewport"],
                "elixir": elixir if elixir_conf >= 0.55 else None, "elixir_confidence": elixir_conf,
                "minimum_deck_cost": minimum_deck_cost,
                "hand": hand, "positions": positions,
                "errors": [] if battle_active and meta["focused"] else
                          (["battle screen not detected"] if meta["focused"] else ["game window is not focused"])}
    except Exception as exc:
        return _empty([f"vision unavailable: {exc}"])


def get_game_state() -> dict[str, Any]:
    """Capture one frame; no model request or physical input."""
    global _frame_id
    try:
        from .capture import capture_selected
        frame, meta = capture_selected()
        _frame_id += 1
        return analyze_local_frame(frame, meta, frame_id=_frame_id)
    except Exception as exc:
        return _empty([f"vision unavailable: {exc}"])


def get_visual_report() -> dict[str, Any]:
    """Extract the battle state and recommendation with OpenRouter."""
    global _frame_id
    _frame_id += 1
    report: dict[str, Any] = {"frame_id": _frame_id, "captured_at": time.monotonic(),
                              "enemy_troops": [], "battle_situation": "unknown", "errors": []}
    try:
        from .capture import capture_selected
        from agent.battle_pipeline import analyze_battle
        from .cards import load_cards
        frame, _meta = capture_selected()
        report["captured_at"] = _meta["captured_at"]
        local = analyze_local_frame(frame, _meta, frame_id=_frame_id)
        report.update(analyze_battle(frame, load_cards(CARDS), captured_at=_meta["captured_at"], local_state=local))
    except Exception as exc:
        report["errors"].append(str(exc))
    return report

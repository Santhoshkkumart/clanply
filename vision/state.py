"""Shared fresh snapshot provider. Importing this module opens no windows or models."""
from __future__ import annotations

import time
from typing import Any

_frame_id = 0


def _empty(errors: list[str]) -> dict[str, Any]:
    return {"frame_id": _frame_id, "captured_at": time.monotonic(), "battle_active": False,
            "window_focused": False, "window_handle": None, "viewport": None,
            "elixir": None, "elixir_confidence": 0.0,
            "hand": [{"slot": i, "name": None, "cost": None, "center": None, "confidence": 0.0} for i in range(1, 5)],
            "positions": {}, "errors": errors}


def get_game_state() -> dict[str, Any]:
    """Capture one frame and return a conservative snapshot; never call the vision model."""
    global _frame_id
    try:
        from .capture import capture_selected
        from .calibration import load_profile, point_pixels, rect_pixels
        from .cards import load_cards, match_card
        from .elixir import detect_elixir
        from .battle import detect_battle_active
        import cv2
        from pathlib import Path
        import json
        frame, meta = capture_selected()
        h, w = frame.shape[:2]
        _frame_id += 1
        profile_path = Path("config/calibration.json")
        if not profile_path.exists():
            result = _empty(["calibration profile unavailable"])
            result.update(frame_id=_frame_id, window_handle=meta["handle"], window_focused=meta["focused"], viewport=meta["viewport"])
            return result
        profile = load_profile(profile_path, w, h)
        deck = load_cards("config/cards.json")
        hand = []
        for slot, roi in enumerate(profile["cards"], 1):
            x1, y1, x2, y2 = rect_pixels(roi, w, h)
            name, cost, confidence = match_card(frame[y1:y2, x1:x2], deck, "assets/cards")
            card_roi = frame[y1:y2, x1:x2]
            saturation = float(cv2.cvtColor(card_roi, cv2.COLOR_BGR2HSV)[:, :, 1].mean())
            hand.append({"slot": slot, "name": name, "cost": cost,
                         "center": [(x1+x2)//2, (y1+y2)//2], "confidence": confidence,
                         "playable": saturation >= 32.0})
        x1, y1, x2, y2 = rect_pixels(profile["elixir"], w, h)
        elixir, elixir_conf = detect_elixir(frame[y1:y2, x1:x2])
        positions = {key: point_pixels(value, w, h) for key, value in profile["targets"].items()}
        battle_active = detect_battle_active(frame, profile)
        return {"frame_id": _frame_id, "captured_at": meta["captured_at"], "battle_active": battle_active,
                "window_focused": bool(meta["focused"]), "window_handle": meta["handle"], "viewport": meta["viewport"],
                "elixir": elixir if elixir_conf >= 0.55 else None, "elixir_confidence": elixir_conf,
                "hand": hand, "positions": positions,
                "errors": [] if battle_active and meta["focused"] else
                          (["battle screen not detected"] if meta["focused"] else ["game window is not focused"])}
    except Exception as exc:
        return _empty([f"vision unavailable: {exc}"])


def get_visual_report() -> dict[str, Any]:
    """Request OpenRouter visual analysis on demand; return errors if unavailable."""
    global _frame_id
    _frame_id += 1
    report: dict[str, Any] = {"frame_id": _frame_id, "captured_at": time.monotonic(),
                              "enemy_troops": [], "battle_situation": "unknown", "errors": []}
    try:
        from .capture import capture_selected
        from .openrouter_vision import analyze_frame
        frame, _meta = capture_selected()
        report["captured_at"] = _meta["captured_at"]
        report.update(analyze_frame(frame))
    except Exception as exc:
        report["errors"].append(str(exc))
    return report

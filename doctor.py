"""Offline installation checks. Never sends input or contacts a model provider."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys

from config.paths import ROOT, CALIBRATION, CARDS, CARD_TEMPLATES


def check_setup(check_gui: bool = False) -> dict:
    checks = []

    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})

    add("platform", "ok" if sys.platform == "win32" else "warning", "Live capture requires Windows.")
    for module in ("dotenv", "google.genai", "pyautogui", "win32gui", "mss", "numpy", "cv2", "PIL", "tkinter"):
        try:
            available = importlib.util.find_spec(module) is not None
        except ModuleNotFoundError:
            available = False
        add(module, "ok" if available else "error", "Installed" if available else "Install requirements-lock.txt")
    try:
        from vision.cards import load_cards
        deck = load_cards(CARDS)
        if len(deck) != 8:
            raise ValueError("Configure eight cards in config/cards.json")
        missing = [card["name"] for card in deck if not (CARD_TEMPLATES / f"{card['name']}.png").is_file()]
        add("card templates", "warning" if missing else "ok",
            "Missing: " + ", ".join(missing) if missing else "All deck templates are present")
    except (ValueError, OSError, KeyError) as exc:
        add("deck", "error", str(exc))
    try:
        from vision.calibration import validate_profile
        profile = json.loads(CALIBRATION.read_text(encoding="utf-8"))
        ratio = profile["viewport_aspect_ratio"]
        validate_profile(profile, round(ratio * 10000), 10000)
        add("calibration", "ok", "Valid local profile; live window size must still match.")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        add("calibration", "warning", f"Run python -m vision.debug calibrate. {exc}")
    if importlib.util.find_spec("dotenv"):
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)
    for setting in ("GEMINI_API_KEY", "GEMINI_MODEL"):
        configured = bool(os.getenv(setting, "").strip())
        add(setting, "ok" if configured else "info",
            "Configured (not tested online)" if configured else "Optional; used only for typed AI commands.")
    provider = os.getenv("VISION_PROVIDER", "openrouter").strip().lower()
    if provider == "openrouter":
        add("vision provider", "ok", "OpenRouter vision and recommendation; test with python -m vision.debug pipeline --image <screenshot>")
        add("OPENROUTER_API_KEY", "ok" if os.getenv("OPENROUTER_API_KEY", "").strip() else "warning",
            "Configured (not tested online)" if os.getenv("OPENROUTER_API_KEY", "").strip()
            else "Required for OpenRouter battle analysis.")
    else:
        add("vision provider", "warning", "VISION_PROVIDER must be 'openrouter' for battle recommendations.")
    if check_gui:
        try:
            from ui.runtime import configure_tk
            configure_tk()
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
            root.update()
            root.destroy()
            add("GUI startup", "ok", "Tcl/Tk window initialized successfully.")
        except Exception as exc:
            add("GUI startup", "error", f"{exc}. Use Python 3.11 with Tcl/Tk and run in a desktop session.")
    return {"ready_for_mock": not any(c["status"] == "error" for c in checks), "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui", action="store_true", help="Also initialize and close a hidden Tk window")
    result = check_setup(parser.parse_args().gui)
    print(json.dumps(result, indent=2))
    return 0 if result["ready_for_mock"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

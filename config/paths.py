"""Project paths independent of the caller's working directory."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARDS = ROOT / "config" / "cards.json"
CALIBRATION = ROOT / "config" / "calibration.json"
CARD_TEMPLATES = ROOT / "assets" / "cards"
VISION_DEBUG = ROOT / "debug" / "vision"

"""Conservative template matching for the four current hand slots."""
from __future__ import annotations

from pathlib import Path
from typing import Any

def load_cards(path: str | Path) -> list[dict[str, Any]]:
    import json
    cards = json.loads(Path(path).read_text(encoding="utf-8")).get("cards", [])
    if len(cards) not in (0, 8):
        raise ValueError("card metadata must contain exactly eight cards or be empty")
    return cards


def match_card(crop: np.ndarray, cards: list[dict[str, Any]], assets: str | Path, threshold: float = 0.78, margin: float = 0.06) -> tuple[str | None, int | None, float]:
    """Return unknown unless best normalized correlation clears threshold and margin."""
    if crop.size == 0 or not cards:
        return None, None, 0.0
    import cv2
    sample = cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (64, 64))
    scored: list[tuple[float, dict[str, Any]]] = []
    for card in cards:
        path = Path(assets) / f"{card['name']}.png"
        if not path.is_file():
            continue
        template = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if template is None:
            continue
        template = cv2.resize(template, (64, 64))
        score = float(cv2.matchTemplate(sample, template, cv2.TM_CCOEFF_NORMED)[0, 0])
        scored.append((score, card))
    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored:
        return None, None, 0.0
    best = scored[0]
    separation = best[0] - (scored[1][0] if len(scored) > 1 else -1.0)
    if best[0] < threshold or separation < margin:
        return None, None, max(0.0, best[0])
    return str(best[1]["name"]), int(best[1]["cost"]), max(0.0, best[0])

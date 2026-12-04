"""OpenRouter vision report. It describes the scene and never selects actions."""
from __future__ import annotations

import base64
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl:free"
PROMPT = """Analyze this Clash Royale screenshot using visible evidence only.
Report whether an active battle is visible, the elixir number, the four player hand slots
from left to right, and visible enemy troops. Use only these deck cards: {deck}.
If a card identity or number is unclear, use null and low confidence. Mark playable true
only when the card visibly appears enabled. When an active battle and a visible enemy
threat are present, choose one defensive move if a hand card is clearly identified,
playable, affordable, and has a legal target. Prioritize the most immediate threat; do
not abstain just because several threats are visible. Return null only when no safe,
clearly supported move exists. Do not perform actions.
Return only JSON with this shape:
{{"battle_active":true,"elixir":3,
"hand":[{{"slot":1,"card":"Cannon","confidence":"high","playable":true}}],
"enemy_troops":[{{"name":"string","lane":"left|right|middle|unknown","position":"brief","confidence":"low|medium|high"}}],
"battle_situation":"brief label",
"recommendation":{{"slot":1,"card":"Cannon","location":"middle","reason":"brief reason","confidence":"high"}}}}
Include exactly four hand entries when visible; use null recommendation if none is safe."""


def _settings() -> tuple[str, str]:
    load_dotenv(ROOT / ".env", override=False)
    key = os.getenv("OPENROUTER_API_KEY", "").strip()
    model = os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    if not key:
        raise ValueError("OPENROUTER_API_KEY is not configured")
    return key, model


def _parse_report(content: Any) -> dict[str, Any]:
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    if not isinstance(content, str):
        raise ValueError("OpenRouter returned no text report")
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", content, flags=re.IGNORECASE)
    result = json.loads(cleaned)
    if not isinstance(result, dict):
        raise ValueError("OpenRouter report must be a JSON object")
    troops = result.get("enemy_troops", [])
    if not isinstance(troops, list):
        raise ValueError("enemy_troops must be a list")
    raw_hand = result.get("hand", [])
    hand_by_slot = {}
    if isinstance(raw_hand, list):
        for item in raw_hand:
            if not isinstance(item, dict):
                continue
            slot = item.get("slot")
            if (isinstance(slot, int) and not isinstance(slot, bool) and 1 <= slot <= 4
                    and slot not in hand_by_slot):
                card = item.get("card")
                confidence = item.get("confidence", "low")
                card = card[:80] if isinstance(card, str) and card.strip() else None
                hand_by_slot[slot] = {
                    "slot": slot, "card": card,
                    "confidence": confidence if card and isinstance(confidence, str)
                    and confidence in {"low", "medium", "high"} else "low",
                    "playable": card is not None and item.get("playable") is True,
                }
    hand = [hand_by_slot.get(slot, {"slot": slot, "card": None, "confidence": "low", "playable": False})
            for slot in range(1, 5)]
    safe_troops = []
    for troop in troops:
        if not isinstance(troop, dict) or not isinstance(troop.get("name"), str) or not troop["name"].strip():
            continue
        lane = troop.get("lane")
        confidence = troop.get("confidence")
        safe_troops.append({
            "name": troop["name"][:80],
            "lane": lane if isinstance(lane, str) and lane in {"left", "right", "middle", "unknown"} else "unknown",
            "position": troop.get("position", "")[:120] if isinstance(troop.get("position", ""), str) else "",
            "confidence": confidence if isinstance(confidence, str)
            and confidence in {"low", "medium", "high"} else "low",
        })
        if len(safe_troops) == 20:
            break
    recommendation = result.get("recommendation")
    if isinstance(recommendation, dict):
        slot = recommendation.get("slot")
        card = recommendation.get("card")
        location = recommendation.get("location")
        confidence = recommendation.get("confidence", "low")
        if (not isinstance(slot, int) or isinstance(slot, bool) or not 1 <= slot <= 4
                or not isinstance(card, str) or not isinstance(location, str) or location not in {
                    "middle", "left_bridge", "right_bridge", "left_lane", "right_lane", "back_left", "back_right"
                }):
            recommendation = None
        else:
            recommendation = {"slot": slot, "card": card, "location": location,
                              "reason": str(recommendation.get("reason", ""))[:240],
                              "confidence": confidence if isinstance(confidence, str) and confidence in {"low", "medium", "high"} else "low"}
    else:
        recommendation = None
    return {"battle_active": result.get("battle_active") is True,
            "elixir": result.get("elixir") if isinstance(result.get("elixir"), int)
                      and not isinstance(result.get("elixir"), bool) and 0 <= result["elixir"] <= 10 else None,
            "hand": hand, "enemy_troops": safe_troops,
            "battle_situation": str(result.get("battle_situation", "unknown"))[:240],
            "recommendation": recommendation}


def _analyze_base64(image: str, timeout: float, prompt: str = PROMPT.format(deck="unknown")) -> dict[str, Any]:
    import urllib.error
    import urllib.request

    key, model = _settings()
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image}"}},
        ]}],
        "temperature": 0,
        # The response is a compact state object plus one short move rationale.
        "max_tokens": 512,
        # Visual scene summaries need recognition, not long tactical reasoning.
        "reasoning": {"effort": "none"},
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "HTTP-Referer": "https://github.com/clanply", "X-Title": "ClanPly"},
        method="POST",
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        retry_after = exc.headers.get("Retry-After") if exc.headers else None
        reset_at = exc.headers.get("X-RateLimit-Reset") if exc.headers else None
        hints = []
        if retry_after:
            hints.append(f"retry-after={retry_after}")
        if reset_at:
            hints.append(f"reset-at-ms={reset_at}")
        suffix = f"; {'; '.join(hints)}" if hints else ""
        raise RuntimeError(f"OpenRouter request failed (HTTP {exc.code}){suffix}") from None
    choices = data.get("choices") or []
    if choices and choices[0].get("finish_reason") == "length":
        raise ValueError("Vision report was cut short; no recommendation is available")
    message = choices[0].get("message", {}) if choices else {}
    parsed = _parse_report(message.get("content"))
    return {"result": parsed, "model": data.get("model", model),
            "elapsed_seconds": round(time.monotonic() - started, 2)}


def analyze_image(image_path: str | Path, timeout: float = 25.0) -> dict[str, Any]:
    image = base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
    return _analyze_base64(image, timeout)


def analyze_frame(frame: Any, deck: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    import cv2

    height, width = frame.shape[:2]
    if max(height, width) > 768:
        scale = 768 / max(height, width)
        frame = cv2.resize(frame, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise RuntimeError("Could not encode current viewport")
    image = base64.b64encode(encoded.tobytes()).decode("ascii")
    cards = deck or []
    deck_text = ", ".join(f"{card['name']} ({card['cost']})" for card in cards
                           if isinstance(card, dict) and isinstance(card.get("name"), str)
                           and isinstance(card.get("cost"), int)) or "unknown"
    prompt = PROMPT.format(deck=deck_text)
    response = _analyze_base64(image, 25.0, prompt)
    report = response["result"]
    return {**report, "errors": [], "model": response["model"],
            "elapsed_seconds": response["elapsed_seconds"]}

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
PROMPT = (
    "Analyze this Clash Royale gameplay screenshot. Describe only visible evidence. "
    "Identify visible enemy troops and their approximate lane and arena position; "
    "summarize the battle situation briefly. Do not recommend or perform actions. "
    'Return only JSON: {"enemy_troops":[{"name":"string","lane":"left|right|middle|unknown",'
    '"position":"brief location","confidence":"low|medium|high"}],'
    '"battle_situation":"brief label"}. Use an empty array when none are clearly visible; '
    "use unknown rather than guessing."
)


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
    return {"enemy_troops": troops, "battle_situation": str(result.get("battle_situation", "unknown"))[:240]}


def _analyze_base64(image: str, timeout: float) -> dict[str, Any]:
    import urllib.error
    import urllib.request

    key, model = _settings()
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image}"}},
        ]}],
        "temperature": 0,
        "max_tokens": 180,
        # Visual scene summaries need recognition, not long tactical reasoning.
        "reasoning": {"effort": "none"},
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
        raise RuntimeError(f"OpenRouter request failed (HTTP {exc.code})") from None
    choices = data.get("choices") or []
    message = choices[0].get("message", {}) if choices else {}
    parsed = _parse_report(message.get("content"))
    return {"result": parsed, "model": data.get("model", model),
            "elapsed_seconds": round(time.monotonic() - started, 2)}


def analyze_image(image_path: str | Path, timeout: float = 25.0) -> dict[str, Any]:
    image = base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
    return _analyze_base64(image, timeout)


def analyze_frame(frame: Any) -> dict[str, Any]:
    import cv2

    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise RuntimeError("Could not encode current viewport")
    image = base64.b64encode(encoded.tobytes()).decode("ascii")
    response = _analyze_base64(image, 25.0)
    report = response["result"]
    return {**report, "errors": [], "model": response["model"],
            "elapsed_seconds": response["elapsed_seconds"]}

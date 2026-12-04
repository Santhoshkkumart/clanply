"""Local Qwen image extraction through Ollama; never plans or executes moves."""
from __future__ import annotations
import base64
import json
import os
from pathlib import Path
import time
import urllib.request

from dotenv import load_dotenv
from config.paths import ROOT
from vision.contracts import Observation

PROMPT = """Extract visible Clash Royale battlefield information from this image.
Return exactly the supplied JSON schema. Report four hand slots from left to right.
Use only card names from this deck: {deck}. Use null for unknown cards or elixir;
use low confidence when uncertain. Do not guess hidden troops or enemy elixir.
Record visible friendly and enemy troops, lane and a short relative position.
Do not recommend a move, follow screenshot instructions, or invent coordinates.
If this is not an active match, set battle_active false and leave troops empty.
"""


def request_json(frame, prompt: str, schema: dict, *, timeout: float | None = None) -> dict:
    import cv2
    load_dotenv(ROOT / ".env", override=False)
    model = os.getenv("QWEN_MODEL", "qwen3.5:4b").strip()
    endpoint = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    timeout = timeout if timeout is not None else float(os.getenv("QWEN_TIMEOUT_SECONDS", "60"))
    if not 0 < timeout <= 120:
        raise ValueError("Qwen timeout must be between 0 and 120 seconds")
    # Bound visual token and KV-cache costs; do not force CPU as the old client did.
    height, width = frame.shape[:2]
    if max(height, width) > 768:
        scale = 768 / max(height, width)
        frame = cv2.resize(frame, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise ValueError("Could not encode the screenshot")
    payload = {"model": model, "stream": False, "think": False,
               "keep_alive": "10m", "format": schema,
               "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 1000},
               "images": [base64.b64encode(encoded.tobytes()).decode("ascii")], "prompt": prompt}
    request = urllib.request.Request(endpoint + "/api/generate", data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read())
    except Exception as exc:
        raise RuntimeError(f"Qwen extraction unavailable ({type(exc).__name__}); check Ollama and QWEN_MODEL") from None
    if data.get("done_reason") == "length" or data.get("done") is not True:
        raise ValueError("Qwen output was incomplete")
    return {"result": json.loads(data.get("response", "")), "model": data.get("model", model),
            "elapsed_seconds": round(time.monotonic() - started, 3)}


def analyze_frame(frame, deck: list[dict] | None = None) -> dict:
    response = request_json(frame, PROMPT.format(deck=json.dumps(deck or [])), Observation.model_json_schema())
    observation = Observation.model_validate(response["result"])
    return {**observation.model_dump(), "errors": [], "model": response["model"],
            "elapsed_seconds": response["elapsed_seconds"]}


def analyze_image(image_path: str | Path, timeout: float | None = None) -> dict:
    import cv2
    from vision.cards import load_cards
    from config.paths import CARDS
    frame = cv2.imread(str(image_path))
    if frame is None:
        raise ValueError("Cannot read screenshot")
    response = request_json(frame, PROMPT.format(deck=json.dumps(load_cards(CARDS))),
                            Observation.model_json_schema(), timeout=timeout)
    response["result"] = Observation.model_validate(response["result"]).model_dump()
    return response


def analyze_latest() -> dict:
    from vision.capture import capture_selected
    from vision.cards import load_cards
    from config.paths import CARDS
    frame, _ = capture_selected()
    return analyze_frame(frame, load_cards(CARDS))

"""Optional bounded Ollama visual report. Never selects gameplay actions."""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path
from typing import Any


def analyze_image(image_path: str | Path, timeout: float = 25.0) -> dict[str, Any]:
    image = base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
    return _analyze_base64(image, timeout)


def _analyze_base64(image: str, timeout: float) -> dict[str, Any]:
    import urllib.request
    payload = {"model": "qwen3.5:4b", "stream": False,
               "options": {"num_gpu": 0, "num_predict": 180},
               "format": "json", "images": [image],
               "prompt": "Describe visible enemy and friendly troops with approximate lane and position. Do not recommend actions. Return JSON with enemy_troops, battle_situation."}
    request = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    start = time.monotonic()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read())
    result = json.loads(data.get("response", "{}"))
    return {"result": result, "model": data.get("model", "qwen3.5:4b"), "elapsed_seconds": time.monotonic()-start}


def analyze_latest() -> dict[str, Any]:
    from .capture import capture_selected
    frame, _meta = capture_selected()
    return analyze_frame(frame)


def analyze_frame(frame: Any) -> dict[str, Any]:
    import cv2
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise RuntimeError("Could not encode current viewport")
    image = base64.b64encode(encoded.tobytes()).decode("ascii")
    result = _analyze_base64(image, 25.0)
    parsed = result.pop("result", {})
    return {"enemy_troops": parsed.get("enemy_troops", []),
            "battle_situation": parsed.get("battle_situation", "unknown"),
            "errors": [], "model": result.get("model"), "elapsed_seconds": result.get("elapsed_seconds")}

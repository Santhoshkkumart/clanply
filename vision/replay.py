"""Evaluate labeled saved frames without capturing the desktop or sending input.

Run: python -m vision.replay path/to/manifest.json
Manifest: {"cases": [{"image": "frame.png", "hand": ["Cannon", null, null, null],
                     "elixir": 10, "battle_active": true}]}
Image paths are relative to the manifest. Null hand labels mean an unknown/empty slot.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import time

from vision.state import analyze_local_frame


def evaluate(manifest_path: Path) -> dict:
    import cv2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    results = []
    for case in manifest["cases"]:
        image = manifest_path.parent / case["image"]
        frame = cv2.imread(str(image))
        if frame is None:
            raise ValueError(f"Cannot read {image}")
        height, width = frame.shape[:2]
        meta = {"captured_at": time.monotonic(), "focused": True, "handle": 1,
                "viewport": {"left": 0, "top": 0, "width": width, "height": height}}
        state = analyze_local_frame(frame, meta)
        actual = {"hand": [s["name"] for s in state["hand"]],
                  "elixir": state["elixir"], "battle_active": state["battle_active"]}
        comparisons = {key: actual[key] == case[key] for key in actual if key in case}
        if not comparisons:
            raise ValueError("Each case needs at least one expected label")
        results.append({"image": case["image"], "actual": actual,
                        "matches": comparisons, "errors": state["errors"]})
    if not results:
        raise ValueError("Provide at least one labeled frame")
    return {"frames": len(results),
            "matching_fields": sum(sum(r["matches"].values()) for r in results),
            "checked_fields": sum(len(r["matches"]) for r in results), "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    result = evaluate(parser.parse_args().manifest)
    print(json.dumps(result, indent=2))
    return 0 if result["matching_fields"] == result["checked_fields"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

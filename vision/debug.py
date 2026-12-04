"""Command-line diagnostics for capture and vision stages."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from config.paths import CALIBRATION, CARDS, CARD_TEMPLATES, VISION_DEBUG


def _capture(window: str | None = None):
    from .capture import capture_selected
    frame, meta = capture_selected(window)
    Path("debug/vision").mkdir(parents=True, exist_ok=True)
    import cv2
    path = Path("debug/vision/frame.png")
    if not cv2.imwrite(str(path), frame):
        raise RuntimeError("Could not write capture image")
    print(json.dumps(meta, indent=2))
    print(f"saved: {path.resolve()}")
    return frame


def _calibrate() -> None:
    import cv2
    from .calibration import TARGETS, save_profile, validate_profile
    frame = _capture()
    h, w = frame.shape[:2]
    cards = []
    for slot in range(1, 5):
        cv2.imshow(f"Calibration: select card slot {slot}", frame)
        x, y, rw, rh = cv2.selectROI("Calibration: select card slot " + str(slot), frame, False, False)
        cv2.destroyAllWindows()
        if rw <= 0 or rh <= 0:
            raise RuntimeError("Calibration cancelled")
        cards.append([x/w, y/h, (x+rw)/w, (y+rh)/h])
    cv2.imshow("Calibration: select elixir bar", frame)
    x, y, rw, rh = cv2.selectROI("Calibration: select elixir bar", frame, False, False)
    cv2.destroyAllWindows()
    elixir = [x/w, y/h, (x+rw)/w, (y+rh)/h]
    cv2.imshow("Calibration: select arena bounds", frame)
    x, y, rw, rh = cv2.selectROI("Calibration: select arena bounds", frame, False, False)
    cv2.destroyAllWindows()
    arena = [x/w, y/h, (x+rw)/w, (y+rh)/h]
    points: dict[str, list[float]] = {}
    view = frame.copy()
    for name in TARGETS:
        print(f"Click target: {name}")
        clicked: list[tuple[int, int]] = []
        cv2.namedWindow("Calibration targets")
        cv2.setMouseCallback("Calibration targets", lambda event, px, py, flags, param: clicked.append((px, py)) if event == cv2.EVENT_LBUTTONDOWN else None)
        while not clicked:
            cv2.imshow("Calibration targets", view)
            if cv2.waitKey(20) == 27:
                cv2.destroyAllWindows()
                raise RuntimeError("Calibration cancelled")
        px, py = clicked[0]
        points[name] = [px/w, py/h]
        cv2.circle(view, (px, py), 8, (0, 255, 0), -1)
        cv2.putText(view, name, (px+4, py-4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
        cv2.destroyWindow("Calibration targets")
    profile = {"schema_version": 1, "viewport_aspect_ratio": w/h, "cards": cards, "elixir": elixir,
               "arena": arena, "targets": points}
    validate_profile(profile, w, h)
    save_profile(CALIBRATION, profile)
    Path("debug/vision").mkdir(parents=True, exist_ok=True)
    for roi in [*cards, elixir, arena]:
        x1, y1, x2, y2 = int(roi[0]*w), int(roi[1]*h), int(roi[2]*w), int(roi[3]*h)
        cv2.rectangle(view, (x1,y1), (x2,y2), (255,180,0), 2)
    cv2.imwrite("debug/vision/calibrated.png", view)
    print("saved: config/calibration.json (local profile)")
    print("saved: debug/vision/calibrated.png")


def _detect(image: str) -> None:
    import cv2
    from .calibration import load_profile, rect_pixels
    from .cards import load_cards, match_card
    from .elixir import detect_elixir
    frame = cv2.imread(image)
    if frame is None:
        raise RuntimeError(f"Cannot read image: {image}")
    h, w = frame.shape[:2]
    profile = load_profile(CALIBRATION, w, h)
    cards = load_cards(CARDS)
    found = []
    for slot, roi in enumerate(profile["cards"], 1):
        x1, y1, x2, y2 = rect_pixels(roi, w, h)
        name, cost, confidence = match_card(frame[y1:y2, x1:x2], cards, CARD_TEMPLATES)
        found.append({"slot": slot, "name": name, "cost": cost, "center": [(x1+x2)//2, (y1+y2)//2], "confidence": confidence})
        cv2.rectangle(frame, (x1,y1), (x2,y2), (0,255,0), 2)
    x1,y1,x2,y2 = rect_pixels(profile["elixir"], w, h)
    elixir, confidence = detect_elixir(frame[y1:y2,x1:x2])
    print(json.dumps({"hand": found, "elixir": elixir if confidence >= .55 else None, "elixir_confidence": confidence}, indent=2))
    Path("debug/vision").mkdir(parents=True, exist_ok=True)
    cv2.imwrite("debug/vision/detected.png", frame)
    print("saved: debug/vision/detected.png")


def save_template(image: str, slot: int, card: str, *, replace: bool = False) -> Path:
    """Save an explicitly labeled hand crop; never infer labels from a model."""
    import cv2
    from .calibration import load_profile, rect_pixels
    from .cards import load_cards
    deck = load_cards(CARDS)
    matched = next((row for row in deck if row["name"].casefold() == card.casefold()), None)
    if matched is None or not 1 <= slot <= 4:
        raise ValueError("Choose a configured deck card and a slot from 1 to 4")
    frame = cv2.imread(image)
    if frame is None:
        raise ValueError("Cannot read the supplied screenshot")
    height, width = frame.shape[:2]
    profile = load_profile(CALIBRATION, width, height)
    x1, y1, x2, y2 = rect_pixels(profile["cards"][slot - 1], width, height)
    destination = CARD_TEMPLATES / f"{matched['name']}.png"
    if destination.exists() and not replace:
        raise ValueError("Template already exists; inspect the new screenshot and pass --replace to replace it")
    CARD_TEMPLATES.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(destination), frame[y1:y2, x1:x2]):
        raise RuntimeError("Could not save template")
    return destination


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("capture"); p.add_argument("--window")
    sub.add_parser("calibrate")
    p = sub.add_parser("detect"); p.add_argument("--image", required=True)
    p = sub.add_parser("live"); p.add_argument("--frames", type=int, default=10)
    sub.add_parser("state")
    p = sub.add_parser("openrouter"); p.add_argument("--image", required=True)
    p = sub.add_parser("pipeline", help="OpenRouter image analysis and move recommendation")
    p.add_argument("--image", required=True)
    p.add_argument("--output", help="Optional JSON debug report path")
    p = sub.add_parser("qwen-calibrate", help="Create an AI calibration draft and labeled preview")
    p.add_argument("--image", required=True)
    p.add_argument("--output", default="debug/vision/calibration.proposed.json")
    p = sub.add_parser("plan-json", help="Optional Gemini diagnostic for saved observation JSON; no image upload or clicks")
    p.add_argument("--input", required=True)
    p = sub.add_parser("template", help="Label a visible card in a saved calibrated screenshot")
    p.add_argument("--image", required=True)
    p.add_argument("--slot", type=int, choices=range(1, 5), required=True)
    p.add_argument("--card", required=True)
    p.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    if args.command == "capture": _capture(args.window)
    elif args.command == "calibrate": _calibrate()
    elif args.command == "detect": _detect(args.image)
    elif args.command == "template":
        print(save_template(args.image, args.slot, args.card, replace=args.replace))
    elif args.command == "qwen-calibrate":
        from .model_calibration import propose
        print(json.dumps(propose(args.image, args.output), indent=2))
    elif args.command == "plan-json":
        from agent.planner import plan_move
        from .cards import load_cards
        from .calibration import TARGETS
        from .contracts import Observation
        saved = json.loads(Path(args.input).read_text(encoding="utf-8"))
        obs = saved.get("result", saved)
        observation = Observation.model_validate({key: obs[key] for key in Observation.model_fields}).model_dump()
        print(json.dumps(plan_move(observation, load_cards(CARDS), list(TARGETS)), indent=2))
    elif args.command == "pipeline":
        import cv2
        from agent.battle_pipeline import analyze_battle
        from .cards import load_cards
        frame = cv2.imread(args.image)
        if frame is None:
            parser.error("Cannot read screenshot")
        from .state import analyze_local_frame
        captured_at = time.monotonic()
        h, w = frame.shape[:2]
        meta = {"captured_at": captured_at, "focused": True, "handle": 1,
                "viewport": {"left": 0, "top": 0, "width": w, "height": h}}
        local = analyze_local_frame(frame, meta)
        result = analyze_battle(frame, load_cards(CARDS), captured_at=captured_at, local_state=local)
        result["source"] = "saved_image_diagnostic_only"
        rendered = json.dumps(result, indent=2)
        if args.output:
            output = Path(args.output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8")
        print(rendered)
        if result["errors"]:
            raise SystemExit(1)
    elif args.command == "state":
        from .state import get_game_state
        print(json.dumps(get_game_state(), indent=2))
    elif args.command == "live":
        from .state import get_game_state
        for _ in range(max(1, args.frames)):
            state = get_game_state()
            print(json.dumps({"frame_id": state["frame_id"], "captured_at": state["captured_at"], "hand": state["hand"], "elixir": state["elixir"], "errors": state["errors"]}))
    elif args.command == "openrouter":
        from .openrouter_vision import analyze_image
        start = time.monotonic()
        print(json.dumps(analyze_image(args.image), indent=2))
        print(f"elapsed_seconds={time.monotonic()-start:.3f}")


if __name__ == "__main__":
    main()

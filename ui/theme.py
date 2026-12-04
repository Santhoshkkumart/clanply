"""Royal palette, typography, card metadata, and procedural PIL helpers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Core Clash-inspired royal palette
BG_OUTER = "#070d1d"
BG_NAVY = "#0b142c"
BG_PANEL = "#101c3b"
BG_CARD = "#15254d"
BG_CARD_HOVER = "#1c3369"
BG_HEADER = "#0c1b42"

ROYAL_BLUE = "#1d4ed8"
ROYAL_BLUE_LIGHT = "#3b82f6"
ROYAL_BANNER = "#1543a8"
ROYAL_BANNER_DARK = "#0e2b73"

GOLD = "#f5b82e"
GOLD_BRIGHT = "#ffe074"
GOLD_DARK = "#9e6b10"
PARCHMENT = "#f5e1b8"
PARCHMENT_EDGE = "#b98d46"

STONE_DARK = "#232a3d"
STONE_MID = "#343e59"
STONE_LIGHT = "#4a5678"
STONE_HIGHLIGHT = "#67759c"

CYAN = "#00e5ff"
PURPLE = "#9333ea"
PURPLE_PILL = "#6d28d9"
ELECTRIC_BLUE = "#38bdf8"
GREEN = "#22c55e"
GREEN_DARK = "#14532d"
RED = "#ef4444"
RED_DARK = "#7f1d1d"
AMBER = "#f59e0b"

TEXT_PRIMARY = "#f4f8ff"
TEXT_MUTED = "#9cb2d4"
TEXT_GOLD = "#ffd966"

FONT_DISPLAY = "Segoe UI"
FONT_MONO = "Cascadia Mono"


@dataclass(frozen=True)
class VoiceStateStyle:
    key: str
    ring_primary: str
    ring_secondary: str
    core_fill: str
    pill_bg: str
    pill_border: str
    status_text: str


VOICE_STATES: dict[str, VoiceStateStyle] = {
    "idle": VoiceStateStyle(
        key="idle",
        ring_primary="#2563eb",
        ring_secondary="#0ea5e9",
        core_fill="#163573",
        pill_bg="#182b57",
        pill_border="#3b82f6",
        status_text="Tap Mic to Speak",
    ),
    "listening": VoiceStateStyle(
        key="listening",
        ring_primary="#00e5ff",
        ring_secondary="#a855f7",
        core_fill="#2b216b",
        pill_bg="#5b21b6",
        pill_border="#c084fc",
        status_text="Listening...",
    ),
    "processing": VoiceStateStyle(
        key="processing",
        ring_primary="#fbbf24",
        ring_secondary="#f59e0b",
        core_fill="#422a0d",
        pill_bg="#78350f",
        pill_border="#fcd34d",
        status_text="Processing...",
    ),
    "executing": VoiceStateStyle(
        key="executing",
        ring_primary="#38bdf8",
        ring_secondary="#2563eb",
        core_fill="#133d6e",
        pill_bg="#1d4ed8",
        pill_border="#7dd3fc",
        status_text="Executing...",
    ),
    "success": VoiceStateStyle(
        key="success",
        ring_primary="#22c55e",
        ring_secondary="#4ade80",
        core_fill="#14532d",
        pill_bg="#166534",
        pill_border="#86efac",
        status_text="Ready",
    ),
    "error": VoiceStateStyle(
        key="error",
        ring_primary="#ef4444",
        ring_secondary="#f97316",
        core_fill="#691616",
        pill_bg="#7f1d1d",
        pill_border="#fca5a5",
        status_text="Stopped Safely",
    ),
}


@dataclass(frozen=True)
class CommandCardSpec:
    card: str
    cost: int
    verb: str
    location: str
    location_label: str
    command_text: str
    glow_color: str
    kind: str = "troop"
    slot: int | None = None
    recommendation_reason: str = ""
    generated_at: float | None = None


DEFAULT_COMMAND_DECK: tuple[CommandCardSpec, ...] = (
    CommandCardSpec("Giant", 5, "Deploy", "middle", "in the middle", "Deploy Giant in the middle", "#00e5ff", "troop"),
    CommandCardSpec("Hog Rider", 4, "Send", "left_bridge", "at left bridge", "Send Hog Rider at left bridge", "#38bdf8", "troop"),
    CommandCardSpec("Valkyrie", 4, "Drop", "right_lane", "in right lane", "Drop Valkyrie in right lane", "#f59e0b", "troop"),
    CommandCardSpec("Fireball", 4, "Cast", "right_bridge", "on right bridge", "Cast Fireball on right bridge", "#fb7185", "spell"),
    CommandCardSpec("Skeleton Army", 3, "Deploy", "middle", "at center", "Deploy Skeleton Army in the middle", "#a855f7", "troop"),
    CommandCardSpec("Arrows", 3, "Cast", "left_lane", "on enemy troops", "Cast Arrows on left lane", "#34d399", "spell"),
)


CARD_DEFAULTS: dict[str, tuple[int, str, str, str, str]] = {
    "giant": (5, "Deploy", "middle", "in the middle", "#00e5ff"),
    "hog rider": (4, "Send", "left_bridge", "at left bridge", "#38bdf8"),
    "valkyrie": (4, "Drop", "right_lane", "in right lane", "#f59e0b"),
    "fireball": (4, "Cast", "right_bridge", "on right bridge", "#fb7185"),
    "skeleton army": (3, "Deploy", "middle", "at center", "#a855f7"),
    "arrows": (3, "Cast", "left_lane", "on enemy troops", "#34d399"),
    "knight": (3, "Drop", "middle", "in the middle", "#38bdf8"),
    "musketeer": (4, "Deploy", "back_left", "in back left", "#a855f7"),
    "archers": (3, "Drop", "back_right", "in back right", "#00e5ff"),
    "mini p.e.k.k.a": (4, "Drop", "left_bridge", "at left bridge", "#a855f7"),
}


def build_dynamic_deck(hand: list[dict[str, Any]] | None) -> list[CommandCardSpec]:
    """Generate command cards from live detected hand slots, falling back to defaults."""
    if not hand:
        return list(DEFAULT_COMMAND_DECK)
    detected: list[CommandCardSpec] = []
    seen: set[str] = set()
    for slot in hand:
        name = (slot.get("name") or "").strip()
        conf = float(slot.get("confidence") or 0.0)
        if not name or conf < 0.75:
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        default_cost, verb, loc, label, glow = CARD_DEFAULTS.get(
            key, (4, "Deploy", "middle", "in the middle", "#00e5ff")
        )
        cost = int(slot["cost"]) if isinstance(slot.get("cost"), int) else default_cost
        kind = "spell" if key in {"fireball", "arrows", "zap", "log"} else "troop"
        detected.append(
            CommandCardSpec(
                card=name,
                cost=cost,
                verb=verb,
                location=loc,
                location_label=label,
                command_text=f"{verb} {name} {label}",
                glow_color=glow,
                kind=kind,
            )
        )
    if not detected:
        return list(DEFAULT_COMMAND_DECK)
    for fallback in DEFAULT_COMMAND_DECK:
        if len(detected) >= 6:
            break
        if fallback.card.casefold() not in seen:
            detected.append(fallback)
    return detected[:6]

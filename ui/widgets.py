"""Reusable Clash-inspired Canvas UI components for the ClanPly companion."""
from __future__ import annotations

import math
import random
import tkinter as tk
from typing import Any, Callable

from ui.assets import AssetLibrary
from ui.theme import (
    BG_CARD,
    BG_CARD_HOVER,
    BG_HEADER,
    BG_NAVY,
    BG_OUTER,
    BG_PANEL,
    CYAN,
    FONT_DISPLAY,
    FONT_MONO,
    GOLD,
    GOLD_BRIGHT,
    GOLD_DARK,
    GREEN,
    PARCHMENT,
    PARCHMENT_EDGE,
    PURPLE,
    RED,
    ROYAL_BANNER,
    ROYAL_BANNER_DARK,
    ROYAL_BLUE,
    ROYAL_BLUE_LIGHT,
    STONE_DARK,
    STONE_HIGHLIGHT,
    STONE_LIGHT,
    STONE_MID,
    TEXT_GOLD,
    TEXT_MUTED,
    TEXT_PRIMARY,
    VOICE_STATES,
    CommandCardSpec,
)


def rounded_rect_points(x1: float, y1: float, x2: float, y2: float, r: float) -> list[float]:
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]


def draw_rounded_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kwargs: Any) -> int:
    return canvas.create_polygon(rounded_rect_points(x1, y1, x2, y2, r), smooth=True, **kwargs)


class RoyalHeaderBar(tk.Canvas):
    """Frameless castle header with King/PEKKA artwork, crown emblem, banners, and controls."""

    def __init__(
        self,
        parent: tk.Widget,
        assets: AssetLibrary,
        *,
        on_pin: Callable[[], None],
        on_opacity: Callable[[], None],
        on_collapse: Callable[[], None],
        on_minimize: Callable[[], None],
        on_close: Callable[[], None],
        on_drag_start: Callable[[tk.Event], None],
        on_drag_move: Callable[[tk.Event], None],
    ) -> None:
        super().__init__(parent, width=1, height=136, bg=BG_OUTER, highlightthickness=0, bd=0)
        self.assets = assets
        self._callbacks = {
            "pin": on_pin,
            "opacity": on_opacity,
            "collapse": on_collapse,
            "min": on_minimize,
            "close": on_close,
        }
        self._pinned = True
        self._opacity_pct = 100
        self._collapsed = False
        self._conn_state = "searching"  # searching | open | connected
        self._conn_text = "Searching Game..."
        self._elixir_text = "Elixir: --"
        self._mode_text = "DRY-RUN"
        self._btn_boxes: dict[str, tuple[int, int, int, int]] = {}
        self._hover_btn: str | None = None

        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", lambda e: self._on_press(e, on_drag_start))
        self.bind("<B1-Motion>", lambda e: self._on_drag(e, on_drag_move))

    def set_controls_state(self, *, pinned: bool, opacity_pct: int, collapsed: bool) -> None:
        self._pinned = pinned
        self._opacity_pct = opacity_pct
        self._collapsed = collapsed
        self.redraw()

    def set_connection(self, state: str, label: str, elixir: int | None, mode_label: str) -> None:
        self._conn_state = state
        self._conn_text = label
        self._elixir_text = f"Elixir: {elixir}" if elixir is not None else "Elixir: --"
        self._mode_text = mode_label
        self.redraw()

    def _on_motion(self, event: tk.Event) -> None:
        hit = self._hit_test(event.x, event.y)
        if hit != self._hover_btn:
            self._hover_btn = hit
            self.configure(cursor="hand2" if hit else "fleur")
            self.redraw()

    def _on_leave(self, _event: tk.Event) -> None:
        if self._hover_btn is not None:
            self._hover_btn = None
            self.configure(cursor="")
            self.redraw()

    def _on_press(self, event: tk.Event, on_drag_start: Callable[[tk.Event], None]) -> None:
        hit = self._hit_test(event.x, event.y)
        if hit:
            self._callbacks[hit]()
            return
        on_drag_start(event)

    def _on_drag(self, event: tk.Event, on_drag_move: Callable[[tk.Event], None]) -> None:
        if self._hit_test(event.x, event.y) is None:
            on_drag_move(event)

    def _hit_test(self, x: int, y: int) -> str | None:
        for name, (x1, y1, x2, y2) in self._btn_boxes.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return name
        return None

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 340)
        h = max(self.winfo_height(), 136)
        cx = w / 2

        # Outer stone top arch backdrop
        self.create_rectangle(0, 0, w, h, fill=BG_OUTER, outline="")
        self.create_rectangle(10, 22, w - 10, h, fill=BG_NAVY, outline=STONE_LIGHT, width=2)

        # Left and right stone castle turrets
        self.create_rectangle(4, 34, 24, h, fill=STONE_MID, outline=STONE_DARK, width=1)
        self.create_rectangle(w - 24, 34, w - 4, h, fill=STONE_MID, outline=STONE_DARK, width=1)

        # Character artwork flanking the royal arch
        king_img = self.assets.get("characters/king.png", 92, 84)
        if king_img is not None:
            self.create_image(54, 56, image=king_img)
        pekka_img = self.assets.get("characters/pekka.png", 92, 70)
        if pekka_img is not None:
            self.create_image(w - 54, 62, image=pekka_img)

        # Curved royal-blue and gold header banner
        banner_w = min(w - 92, 336)
        bx1 = cx - banner_w / 2
        bx2 = cx + banner_w / 2
        # Drop shadow
        draw_rounded_rect(self, bx1 + 2, 42, bx2 + 2, 98, 16, fill="#040814", outline="")
        # Gold trim + Royal blue body
        draw_rounded_rect(self, bx1, 38, bx2, 94, 16, fill=ROYAL_BANNER, outline=GOLD, width=3)
        draw_rounded_rect(self, bx1 + 4, 42, bx2 - 4, 62, 12, fill=ROYAL_BLUE_LIGHT, outline="")

        # Top golden crown emblem centered over banner
        crown_img = self.assets.get("emblems/crown_shield.png", 44, 42)
        if crown_img is not None:
            self.create_image(cx, 25, image=crown_img)
        else:
            draw_rounded_rect(self, cx - 18, 8, cx + 18, 40, 8, fill=ROYAL_BLUE, outline=GOLD, width=2)
            self.create_text(cx, 24, text="CR", fill=GOLD_BRIGHT, font=(FONT_DISPLAY, 10, "bold"))

        # Banner Title with 3D drop shadow
        title_size = 13 if w >= 410 else 11
        self.create_text(cx + 1, 69, text="Royale Voice Controller", fill="#06122e",
                         font=(FONT_DISPLAY, title_size, "bold"))
        self.create_text(cx, 67, text="Royale Voice Controller", fill=TEXT_PRIMARY,
                         font=(FONT_DISPLAY, title_size, "bold"))

        # Custom frameless top-right controls: Opacity, Collapse, Pin, Min, Close
        controls = [
            ("close", "X", "#991b1b" if self._hover_btn == "close" else STONE_MID, "#ffffff"),
            ("min", "-", STONE_LIGHT if self._hover_btn == "min" else STONE_MID, TEXT_PRIMARY),
            ("collapse", "v" if self._collapsed else "^", STONE_LIGHT if self._hover_btn == "collapse" else STONE_MID, GOLD_BRIGHT),
            ("pin", "PIN", ROYAL_BLUE if self._pinned else STONE_MID, GOLD_BRIGHT if self._pinned else TEXT_MUTED),
            ("opacity", f"{self._opacity_pct}%", STONE_LIGHT if self._hover_btn == "opacity" else STONE_MID, TEXT_PRIMARY),
        ]
        self._btn_boxes.clear()
        rx = w - 10
        for key, label, bg_col, fg_col in controls:
            bw = 34 if key in {"pin", "opacity"} else 24
            bx_left = rx - bw
            bx_right = rx
            outline_col = GOLD_BRIGHT if self._hover_btn == key else STONE_HIGHLIGHT
            draw_rounded_rect(self, bx_left, 6, bx_right, 26, 6, fill=bg_col, outline=outline_col, width=1)
            self.create_text((bx_left + bx_right) / 2, 16, text=label, fill=fg_col,
                             font=(FONT_DISPLAY, 8, "bold"))
            self._btn_boxes[key] = (int(bx_left), 6, int(bx_right), 26)
            rx = bx_left - 5

        # Connection + Elixir + Safe Mode strip below banner
        strip_y1, strip_y2 = 102, 128
        draw_rounded_rect(self, 28, strip_y1, w - 28, strip_y2, 10, fill=BG_PANEL, outline=STONE_LIGHT, width=1)

        dot_col = GREEN if self._conn_state == "connected" else ("#f59e0b" if self._conn_state == "open" else "#64748b")
        self.create_oval(38, 110, 48, 120, fill=dot_col, outline="#ffffff", width=1)
        self.create_text(54, 115, text=self._conn_text, anchor="w", fill=TEXT_PRIMARY,
                         font=(FONT_DISPLAY, 8, "bold"))

        # Elixir pill & mode badge on the right side of the strip
        mode_bg = "#14532d" if self._mode_text == "VISION" else "#4c1d95"
        mode_fg = "#86efac" if self._mode_text == "VISION" else "#e9d5ff"
        draw_rounded_rect(self, w - 98, 106, w - 34, 124, 7, fill=mode_bg, outline=GOLD_DARK, width=1)
        self.create_text(w - 66, 115, text=self._mode_text, fill=mode_fg, font=(FONT_DISPLAY, 7, "bold"))

        elixir_badge = self.assets.get_elixir_badge("", 14)
        self.create_image(w - 174, 115, image=elixir_badge)
        self.create_text(w - 163, 115, text=self._elixir_text, anchor="w", fill="#f0abfc",
                         font=(FONT_DISPLAY, 8, "bold"))


class CommandCardTile(tk.Canvas):
    """Single clickable Clash-style command card with artwork, elixir cost, and arena icon."""

    def __init__(
        self,
        parent: tk.Widget,
        spec: CommandCardSpec,
        assets: AssetLibrary,
        on_click: Callable[[CommandCardSpec], None],
        *,
        compact: bool = False,
    ) -> None:
        h = 56 if compact else 64
        super().__init__(parent, width=1, height=h, bg=BG_NAVY, highlightthickness=0, bd=0, cursor="hand2")
        self.spec = spec
        self.assets = assets
        self.on_click = on_click
        self._compact = compact
        self._hovered = False
        self._pressed = False

        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def update_spec(self, spec: CommandCardSpec, *, compact: bool = False) -> None:
        self.spec = spec
        self._compact = compact
        self.configure(height=56 if compact else 64)
        self.redraw()

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self.redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._pressed = False
        self.redraw()

    def _on_press(self, _e: tk.Event) -> None:
        self._pressed = True
        self.redraw()

    def _on_release(self, event: tk.Event) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self.redraw()
        if was_pressed and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self.on_click(self.spec)

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 160)
        h = max(self.winfo_height(), 54)
        y_off = 1 if self._pressed else 0

        # Glowing outer aura on hover
        border_col = GOLD_BRIGHT if self._hovered else self.spec.glow_color
        fill_col = BG_CARD_HOVER if self._hovered else BG_CARD
        if self._hovered:
            draw_rounded_rect(self, 1, 1 + y_off, w - 1, h - 1 + y_off, 12,
                              fill="", outline=self.spec.glow_color, width=3)
        draw_rounded_rect(self, 3, 3 + y_off, w - 3, h - 3 + y_off, 11,
                          fill=fill_col, outline=border_col, width=2)
        # Subtle top glass sheen
        self.create_line(14, 5 + y_off, w - 14, 5 + y_off, fill="#4f74b8", width=1)

        # Card artwork
        art_size = 36 if (self._compact or w < 225) else 44
        art_x = 8 + art_size // 2
        art_y = h // 2 + y_off
        card_img = self.assets.get_card(self.spec.card, art_size)
        if card_img is not None:
            self.create_image(art_x, art_y, image=card_img)

        # Elixir cost teardrop badge overlapping top-left of card art
        elixir_img = self.assets.get_elixir_badge(self.spec.cost, 17)
        self.create_image(12, 13 + y_off, image=elixir_img)
        self.create_text(12, 14 + y_off, text=str(self.spec.cost), fill="#ffffff",
                         font=(FONT_DISPLAY, 7, "bold"))

        # Miniature arena location icon on right
        loc_w = 34 if w < 230 else 42
        loc_h = 26 if (self._compact or w < 230) else 30
        loc_img = self.assets.get_location(self.spec.location, loc_w, loc_h)
        loc_cx = w - 9 - loc_w // 2
        if loc_img is not None:
            draw_rounded_rect(self, loc_cx - loc_w // 2 - 2, h // 2 - loc_h // 2 - 2 + y_off,
                              loc_cx + loc_w // 2 + 2, h // 2 + loc_h // 2 + 2 + y_off,
                              7, fill="#0a1228", outline=GOLD_DARK, width=1)
            self.create_image(loc_cx, h // 2 + y_off, image=loc_img)

        # Command verb + card + location instruction
        text_x = 13 + art_size
        max_text_w = max(55, (loc_cx - loc_w // 2 - 6) - text_x)
        if w >= 238:
            line1 = f"{self.spec.verb} {self.spec.card}"
            line2 = (f"Slot {self.spec.slot} · {self.spec.location_label}"
                     if self.spec.slot is not None else self.spec.location_label)
        else:
            line1 = self.spec.card
            line2 = f"{self.spec.verb} {self.spec.location_label}".replace("in the ", "in ").replace("on ", "on ")
        self.create_text(text_x, h * 0.34 + y_off, text=line1, anchor="w",
                         fill=TEXT_PRIMARY, font=(FONT_DISPLAY, 8 if w < 230 else 9, "bold"), width=max_text_w)
        self.create_text(text_x, h * 0.68 + y_off, text=line2, anchor="w",
                         fill=TEXT_GOLD, font=(FONT_DISPLAY, 7 if w < 230 else 8, "bold"), width=max_text_w)


class CommandDeckPanel(tk.Frame):
    """Scroll-banner Command Deck containing a dynamic 2-column grid of command cards."""

    def __init__(
        self,
        parent: tk.Widget,
        assets: AssetLibrary,
        on_card_click: Callable[[CommandCardSpec], None],
    ) -> None:
        super().__init__(parent, bg=BG_NAVY)
        self.assets = assets
        self.on_card_click = on_card_click
        self._compact = False
        self._is_live_hand = False
        self._cards: list[CommandCardTile] = []

        self.ribbon = tk.Canvas(self, width=1, height=34, bg=BG_NAVY, highlightthickness=0, bd=0)
        self.ribbon.pack(fill="x", pady=(0, 6))
        self.ribbon.bind("<Configure>", lambda _e: self._draw_ribbon())

        self.grid_frame = tk.Frame(self, bg=BG_NAVY)
        self.grid_frame.pack(fill="both", expand=True)
        self.grid_frame.columnconfigure(0, weight=1, uniform="deck")
        self.grid_frame.columnconfigure(1, weight=1, uniform="deck")

    def _draw_ribbon(self) -> None:
        c = self.ribbon
        c.delete("all")
        w = max(c.winfo_width(), 300)
        cx = w / 2
        rw = min(w - 36, 290)
        x1, x2 = cx - rw / 2, cx + rw / 2
        # Ribbon notched tails
        c.create_polygon(x1 - 14, 7, x1 + 4, 7, x1 + 4, 27, x1 - 14, 27, x1 - 6, 17,
                         fill="#caa05a", outline=PARCHMENT_EDGE, width=1)
        c.create_polygon(x2 + 14, 7, x2 - 4, 7, x2 - 4, 27, x2 + 14, 27, x2 + 6, 17,
                         fill="#caa05a", outline=PARCHMENT_EDGE, width=1)
        draw_rounded_rect(c, x1, 4, x2, 30, 8, fill=PARCHMENT, outline=PARCHMENT_EDGE, width=2)
        title = "Recommended Move" if self._is_live_hand else "Command Deck"
        c.create_text(cx, 17, text=title, fill="#2f1c06", font=(FONT_DISPLAY, 9, "bold"))

    def set_cards(self, specs: list[CommandCardSpec], *, live_hand: bool = False, compact: bool = False) -> None:
        if not specs:
            self.show_message("No safe recommendation yet.")
            return
        self._is_live_hand = live_hand
        self._compact = compact
        self._draw_ribbon()

        if len(self._cards) == len(specs):
            for tile, spec in zip(self._cards, specs):
                tile.update_spec(spec, compact=compact)
            return

        for child in self.grid_frame.winfo_children():
            child.destroy()
        self._cards.clear()

        for idx, spec in enumerate(specs):
            tile = CommandCardTile(self.grid_frame, spec, self.assets, self.on_card_click, compact=compact)
            tile.grid(row=idx // 2, column=idx % 2, sticky="ew", padx=3, pady=3)
            self._cards.append(tile)

    def show_message(self, message: str) -> None:
        self._is_live_hand = True
        self._cards.clear()
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self._draw_ribbon()
        tk.Label(self.grid_frame, text=message, bg=BG_NAVY, fg=TEXT_MUTED,
                 font=(FONT_DISPLAY, 9), wraplength=360, justify="center").pack(
                     fill="both", expand=True, padx=12, pady=8)


class CommandFeedbackPanel(tk.Canvas):
    """Compact live command feedback panel: [Troop] -> [Location] -> [Status] + measured ms."""

    def __init__(self, parent: tk.Widget, assets: AssetLibrary) -> None:
        super().__init__(parent, width=1, height=118, bg=BG_NAVY, highlightthickness=0, bd=0)
        self.assets = assets
        self._command = "Ready for voice or quick command"
        self._card: str | None = None
        self._location: str | None = None
        self._status = "idle"
        self._reason = "Dry-run mode active (no clicks sent)"
        self._elapsed_ms: float | None = None
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_feedback(
        self,
        *,
        command: str,
        status: str,
        reason: str,
        elapsed_ms: float | None = None,
        card: str | None = None,
        location: str | None = None,
    ) -> None:
        self._command = command
        self._status = status
        self._reason = reason
        self._elapsed_ms = elapsed_ms
        self._card = card
        self._location = location
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 300)
        h = max(self.winfo_height(), 72)

        border = {
            "dry_run": CYAN,
            "success": GREEN,
            "rejected": "#f59e0b",
            "error": RED,
            "processing": GOLD,
            "executing": ELECTRIC_BLUE_COLOR(),
        }.get(self._status, STONE_LIGHT)

        draw_rounded_rect(self, 2, 2, w - 2, h - 2, 12, fill=BG_PANEL, outline=border, width=2)

        # Top row: recognized command + measured latency pill
        cmd_text = self._command if len(self._command) <= 40 else self._command[:37] + "..."
        self.create_text(12, 16, text=f'"{cmd_text}"', anchor="w", fill=TEXT_PRIMARY,
                         font=(FONT_DISPLAY, 8, "bold"))

        if self._elapsed_ms is not None:
            lat_text = f"{self._elapsed_ms:.0f} ms"
            draw_rounded_rect(self, w - 70, 6, w - 8, 24, 7, fill="#0c264a", outline=CYAN, width=1)
            self.create_text(w - 39, 15, text=lat_text, fill=CYAN, font=(FONT_MONO, 7, "bold"))

        # Visual pipeline flow row: [Troop] -> [Location] -> [Status]
        y_mid = 48
        x_cursor = 26
        if self._card:
            c_img = self.assets.get_card(self._card, 32)
            if c_img is not None:
                self.create_image(x_cursor, y_mid, image=c_img)
            self.create_text(x_cursor + 22, y_mid, text=self._card, anchor="w",
                             fill=TEXT_GOLD, font=(FONT_DISPLAY, 8, "bold"))
            x_cursor += 96
        else:
            self.create_text(14, y_mid, text="Parse", anchor="w", fill=TEXT_MUTED, font=(FONT_DISPLAY, 8, "bold"))
            x_cursor = 54

        self.create_text(x_cursor, y_mid, text="->", fill=GOLD_BRIGHT, font=(FONT_DISPLAY, 9, "bold"))
        x_cursor += 16

        if self._location:
            l_img = self.assets.get_location(self._location, 34, 24)
            if l_img is not None:
                self.create_image(x_cursor + 17, y_mid, image=l_img)
                x_cursor += 40
            loc_pretty = self._location.replace("_", " ")
            loc_id = self.create_text(x_cursor, y_mid, text=loc_pretty, anchor="w",
                                      fill=TEXT_PRIMARY, font=(FONT_DISPLAY, 8, "bold"))
            bbox = self.bbox(loc_id)
            x_cursor = (bbox[2] + 12) if bbox else (x_cursor + len(loc_pretty) * 6 + 16)
            self.create_text(x_cursor, y_mid, text="->", fill=GOLD_BRIGHT, font=(FONT_DISPLAY, 9, "bold"))
            x_cursor += 14

        # Status badge + concise reason
        status_fg = {
            "dry_run": "#67e8f9",
            "success": "#86efac",
            "rejected": "#fde68a",
            "error": "#fca5a5",
        }.get(self._status, TEXT_MUTED)
        avail = max(60, w - x_cursor - 10)
        self.create_text(x_cursor, y_mid, text=self._status.upper(),
                         anchor="w", fill=status_fg, font=(FONT_DISPLAY, 8, "bold"), width=avail)
        self.create_text(12, 76, text=self._reason, anchor="nw", fill=status_fg,
                         font=(FONT_DISPLAY, 8), width=w - 24)


def ELECTRIC_BLUE_COLOR() -> str:
    return "#38bdf8"


class VoiceMicHub(tk.Canvas):
    """Animated circular microphone button with waveforms, particles, and 6 distinct states."""

    def __init__(
        self,
        parent: tk.Widget,
        assets: AssetLibrary,
        on_toggle_mic: Callable[[], None],
    ) -> None:
        super().__init__(parent, width=1, height=212, bg=BG_NAVY, highlightthickness=0, bd=0)
        self.assets = assets
        self.on_toggle_mic = on_toggle_mic
        self._state = "idle"
        self._status_override: str | None = None
        self._amplitude = 0.0
        self._phase = 0.0
        self._btn_bounds = (0.0, 0.0, 0.0, 0.0)
        self._particles = [
            [random.uniform(0.18, 0.82), random.uniform(0.15, 0.78), random.uniform(0.6, 1.5), random.uniform(0.0, 6.28)]
            for _ in range(12)
        ]
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)

    def set_state(self, state: str, status_text: str | None = None) -> None:
        self._state = state if state in VOICE_STATES else "idle"
        self._status_override = status_text
        self.redraw()

    def step_animation(self, amplitude: float) -> None:
        self._amplitude = max(0.0, min(1.0, amplitude))
        self._phase = (self._phase + 0.18) % (math.tau * 100)
        for p in self._particles:
            p[1] -= 0.004 * p[2]
            if p[1] < 0.08:
                p[1] = 0.78
                p[0] = random.uniform(0.18, 0.82)
        self.redraw()

    def _on_motion(self, event: tk.Event) -> None:
        x1, y1, x2, y2 = self._btn_bounds
        inside = x1 <= event.x <= x2 and y1 <= event.y <= y2
        self.configure(cursor="hand2" if inside else "")

    def _on_click(self, event: tk.Event) -> None:
        x1, y1, x2, y2 = self._btn_bounds
        if x1 <= event.x <= x2 and y1 <= event.y <= y2:
            self.on_toggle_mic()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 320)
        h = max(self.winfo_height(), 208)
        cx = w / 2
        cy = h * 0.34
        radius = min(40.0, h * 0.20)
        style = VOICE_STATES[self._state]

        # Ambient radial glow rings behind mic
        pulse = 0.5 + 0.5 * math.sin(self._phase * 0.8)
        amp_boost = self._amplitude * 14.0 if self._state == "listening" else pulse * 4.0
        for extra, col in [(16 + amp_boost, style.ring_secondary), (9 + amp_boost * 0.6, style.ring_primary)]:
            self.create_oval(
                cx - radius - extra, cy - radius - extra,
                cx + radius + extra, cy + radius + extra,
                fill="", outline=col, width=2,
            )

        # Floating particles
        for px_n, py_n, spd, offset in self._particles:
            px = px_n * w + math.sin(self._phase * 0.5 + offset) * 5
            py = py_n * (h * 0.78)
            pr = 1.5 if spd < 1.0 else 2.4
            pcol = CYAN if int(offset * 10) % 2 == 0 else "#c084fc"
            if self._state == "error":
                pcol = RED
            elif self._state == "success":
                pcol = GREEN
            self.create_oval(px - pr, py - pr, px + pr, py + pr, fill=pcol, outline="")

        # Symmetric animated waveforms on both sides of the mic
        bars = 10
        bar_gap = max(6.0, min(9.5, (w / 2 - radius - 44) / bars))
        for side in (-1, 1):
            for i in range(bars):
                dist_factor = 1.0 - (i / (bars + 1)) * 0.72
                wave = 0.5 + 0.5 * math.sin(self._phase * 1.4 - i * 0.55)
                if self._state == "listening":
                    bar_h = (6 + 26 * (0.25 + 0.75 * self._amplitude) * wave) * dist_factor
                elif self._state in {"processing", "executing"}:
                    bar_h = (8 + 16 * wave) * dist_factor
                else:
                    bar_h = (4 + 6 * wave) * dist_factor
                bx = cx + side * (radius + 20 + i * bar_gap)
                col = style.ring_primary if i % 2 == 0 else style.ring_secondary
                self.create_line(bx, cy - bar_h, bx, cy + bar_h, fill=col, width=3, capstyle="round")

        # Processing rotating golden ring arcs
        if self._state == "processing":
            deg = (self._phase * 38) % 360
            r_arc = radius + 6
            self.create_arc(cx - r_arc, cy - r_arc, cx + r_arc, cy + r_arc,
                            start=deg, extent=110, style="arc", outline=GOLD_BRIGHT, width=4)
            self.create_arc(cx - r_arc, cy - r_arc, cx + r_arc, cy + r_arc,
                            start=deg + 180, extent=110, style="arc", outline=GOLD, width=4)

        # Central circular mic disc
        self._btn_bounds = (cx - radius, cy - radius, cx + radius, cy + radius)
        self.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                         fill=style.core_fill, outline=style.ring_primary, width=4)
        self.create_oval(cx - radius + 5, cy - radius + 5, cx + radius - 5, cy + radius - 5,
                         fill="", outline=style.ring_secondary, width=1)

        # Crisp vector glyph in center (Mic, Checkmark, or Alert)
        if self._state == "success":
            self.create_line(cx - 14, cy + 1, cx - 4, cy + 12, cx + 16, cy - 10,
                             fill="#ffffff", width=5, capstyle="round", joinstyle="round")
        elif self._state == "error":
            self.create_line(cx, cy - 13, cx, cy + 4, fill="#ffffff", width=5, capstyle="round")
            self.create_oval(cx - 3, cy + 9, cx + 3, cy + 15, fill="#ffffff", outline="")
        else:
            # Vector Microphone icon
            draw_rounded_rect(self, cx - 7, cy - 17, cx + 7, cy + 3, 7, fill="#ffffff", outline="")
            self.create_arc(cx - 13, cy - 8, cx + 13, cy + 11, start=180, extent=180,
                            style="arc", outline="#ffffff", width=3)
            self.create_line(cx, cy + 11, cx, cy + 18, fill="#ffffff", width=3, capstyle="round")
            self.create_line(cx - 8, cy + 18, cx + 8, cy + 18, fill="#ffffff", width=3, capstyle="round")

        # Glowing Status Pill under mic
        pill_y = cy + radius + 24
        pill_w = min(w - 110, 210)
        draw_rounded_rect(self, cx - pill_w / 2, pill_y - 12, cx + pill_w / 2, pill_y + 12, 12,
                          fill=style.pill_bg, outline=style.pill_border, width=2)
        status_str = self._status_override or style.status_text
        if len(status_str) > 28:
            status_str = status_str[:25] + "..."
        self.create_text(cx, pill_y, text=status_str, fill="#ffffff", font=(FONT_DISPLAY, 9, "bold"))

        # Bottom castle battlements + crossed swords golden shield crest cleanly below status pill
        batt_y = h - 28
        self.create_rectangle(0, batt_y + 6, w, h, fill=STONE_DARK, outline="")
        for bx in range(8, int(w), 28):
            self.create_rectangle(bx, batt_y, bx + 18, batt_y + 10, fill=STONE_MID, outline=STONE_LIGHT, width=1)
        crest = self.assets.get("emblems/bottom_crest.png", 82, 40)
        if crest is not None:
            self.create_image(cx, h - 20, image=crest)

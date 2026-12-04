"""Portrait Royale Voice Controller panel docked beside Clash Royale."""
from __future__ import annotations

import ctypes
import math
import queue
import re
import sys
import threading
import time
import tkinter as tk
from typing import Any

from ui.assets import AssetLibrary
from ui.audio_listener import CommandOutcome, CompanionController, VoiceInputController
from ui.theme import (
    BG_NAVY,
    BG_OUTER,
    BG_PANEL,
    CYAN,
    FONT_DISPLAY,
    GOLD,
    GOLD_BRIGHT,
    GOLD_DARK,
    ROYAL_BANNER,
    STONE_DARK,
    STONE_LIGHT,
    STONE_MID,
    TEXT_MUTED,
    TEXT_PRIMARY,
    CommandCardSpec,
    build_dynamic_deck,
)
from ui.widgets import CommandDeckPanel, CommandFeedbackPanel, RoyalHeaderBar, VoiceMicHub
from ui.recommendations import make_recommendation, MAX_RECOMMENDATION_AGE
from ui.runtime import configure_tk
from config.paths import CARDS

WINDOW_SCAN_INTERVAL_MS = 750
# OpenRouter free models allow 20 requests/minute. A 3.5s floor stays below
# that cap; the controller increases it when inference is slower or throttled.
VISION_POLL_INTERVAL_MS = 3500
ANIMATION_INTERVAL_MS = 35
PORTRAIT_ASPECT = 620 / 1028
OPACITY_STEPS = (100, 90, 80)


class SideCastleWall(tk.Canvas):
    """Decorative castle stone wall with royal blue banner and flickering torch flame."""

    def __init__(self, parent: tk.Widget, side: str) -> None:
        super().__init__(parent, width=18, bg=BG_OUTER, highlightthickness=0, bd=0)
        self.side = side
        self._phase = 0.0 if side == "left" else 1.7
        self.bind("<Configure>", lambda _e: self.redraw())

    def tick(self) -> None:
        self._phase = (self._phase + 0.25) % (math.tau * 10)
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 18)
        h = max(self.winfo_height(), 120)

        # Stone masonry blocks
        self.create_rectangle(2, 0, w - 2, h, fill=STONE_MID, outline=STONE_DARK, width=1)
        for y in range(0, h, 26):
            self.create_line(2, y, w - 2, y, fill=STONE_DARK, width=1)
            self.create_line(2, y + 1, w - 2, y + 1, fill=STONE_LIGHT, width=1)

        # Royal blue side banner near top
        bx1, bx2 = 3, w - 3
        self.create_polygon(bx1, 6, bx2, 6, bx2, 66, (bx1 + bx2) / 2, 56, bx1, 66,
                            fill=ROYAL_BANNER, outline=GOLD, width=1)
        self.create_rectangle(bx1 + 3, 22, bx2 - 3, 30, fill=GOLD, outline="")

        # Animated torch sconce near mid-height
        ty = int(h * 0.48)
        self.create_rectangle(5, ty + 8, w - 5, ty + 24, fill=STONE_DARK, outline=GOLD_DARK, width=1)
        flicker = math.sin(self._phase * 1.9) * 2.2
        self.create_oval(3, ty - 14 + flicker * 0.4, w - 3, ty + 10, fill="#f97316", outline="")
        self.create_oval(5, ty - 9 + flicker, w - 5, ty + 8, fill="#fde047", outline="")


class ClanPlyOverlay:
    """Floating Clash-inspired companion window. Never sends raw mouse/key input to the game."""

    def __init__(self) -> None:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        configure_tk()
        self.root = tk.Tk()
        self.root.title("Royale Voice Controller")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=BG_OUTER)
        self.root.geometry("500x840+24+24")
        self.root.minsize(380, 136)

        self.assets = AssetLibrary()
        self._window_icon = self.assets.get("emblems/crown_shield.png", 64, 64)
        if self._window_icon is not None:
            self.root.iconphoto(True, self._window_icon)
        self.voice = VoiceInputController()
        self.controller = CompanionController()

        self._pinned = True
        self._opacity_idx = 0
        self._collapsed = False
        self._minimizing = False
        self._drag_origin = (0, 0)
        self._full_height = 840

        self._game_hwnd: int | None = None
        self._game_foreground = False
        self._last_geometry: str | None = None
        self._busy = False
        self._analysis_active = False
        self._analysis_after_id: str | None = None
        self._compact = False
        self._current_hand: list[dict[str, Any]] | None = None
        self._current_elixir: int | None = None
        self._current_state: dict[str, Any] | None = None
        self._recommendation: CommandCardSpec | None = None
        self._recommendations_after = 0.0
        self._recommendation_message = "Say or type 'Get ready for battle' to analyze a match."

        self._location_hook: int | None = None
        self._location_callback: Any = None
        self._location_callback_type: Any = None
        self._location_changed = threading.Event()
        self._reset_state_after_id: str | None = None

        self.use_gemini = tk.BooleanVar(value=False)
        self.use_mock = tk.BooleanVar(value=True)
        self.live_mode = tk.BooleanVar(value=False)

        self.root.bind("<Destroy>", self._on_destroy)
        self.root.bind("<Map>", self._on_map)

        self._build()
        self._poll_window()
        self._poll_location_events()
        self._poll_events()
        self._animate()

    def _build(self) -> None:
        self.header = RoyalHeaderBar(
            self.root,
            self.assets,
            on_pin=self._toggle_pin,
            on_opacity=self._cycle_opacity,
            on_collapse=self._toggle_collapse,
            on_minimize=self._minimize,
            on_close=self._close,
            on_drag_start=self._drag_start,
            on_drag_move=self._drag_move,
        )
        self.header.pack(fill="x")

        self.body_wrap = tk.Frame(self.root, bg=BG_OUTER)
        self.body_wrap.pack(fill="both", expand=True)

        self.left_wall = SideCastleWall(self.body_wrap, "left")
        self.left_wall.pack(side="left", fill="y")
        self.right_wall = SideCastleWall(self.body_wrap, "right")
        self.right_wall.pack(side="right", fill="y")

        self.center = tk.Frame(self.body_wrap, bg=BG_NAVY, padx=8, pady=6)
        self.center.pack(side="left", fill="both", expand=True)

        # Quick Voice Commands Deck
        self.deck = CommandDeckPanel(self.center, self.assets, self._on_card_command)
        self.deck.pack(fill="both", expand=True, pady=(0, 6))
        self.deck.show_message("Open a match, then press Get Ready.")

        action_row = tk.Frame(self.center, bg=BG_NAVY)
        action_row.pack(fill="x", pady=(0, 3))
        self.ready_button = tk.Button(
            action_row, text="Get Ready", command=self._toggle_analysis,
            bg=CYAN, fg="#06122e", activebackground="#8cf4ff", activeforeground="#06122e",
            relief="flat", bd=0, padx=9, pady=5, font=(FONT_DISPLAY, 9, "bold"), cursor="hand2",
        )
        self.ready_button.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.deploy_button = tk.Button(
            action_row, text="Preview Move", command=self._deploy_recommendation,
            bg=GOLD, fg="#1f1202", activebackground=GOLD_BRIGHT, activeforeground="#1f1202",
            relief="flat", bd=0, padx=9, pady=5, font=(FONT_DISPLAY, 9, "bold"),
            cursor="hand2", state="disabled",
        )
        self.deploy_button.pack(side="left", fill="x", expand=True, padx=(4, 0))
        self.mode_hint = tk.Label(
            self.center, text="Get Ready: OpenRouter reads the screen and recommends a move. Preview before deploying.",
            bg=BG_NAVY, fg=TEXT_MUTED, font=(FONT_DISPLAY, 7), anchor="w", justify="left",
            wraplength=480,
        )
        self.mode_hint.pack(fill="x", pady=(0, 4))

        # Live Command Feedback above microphone
        self.feedback = CommandFeedbackPanel(self.center, self.assets)
        self.feedback.pack(fill="x", pady=(0, 6))

        # Slim command input + Gemini / Mock switches
        bar = tk.Frame(self.center, bg=BG_PANEL, padx=8, pady=5, highlightthickness=1, highlightbackground=GOLD_DARK)
        bar.pack(fill="x", pady=(0, 4))

        self.command_entry = tk.Entry(
            bar, bg="#09132b", fg=TEXT_PRIMARY, insertbackground=CYAN, relief="flat",
            font=(FONT_DISPLAY, 9), highlightthickness=1, highlightbackground=STONE_LIGHT, highlightcolor=CYAN,
        )
        self.command_entry.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))
        self.command_entry.insert(0, "Type a move (e.g. play slot 2 at left bridge)...")
        self.command_entry.bind("<FocusIn>", self._clear_placeholder)
        self.command_entry.bind("<Return>", lambda _e: self._submit_entry())

        self.gemini_check = tk.Checkbutton(
            bar, text="Typed AI", variable=self.use_gemini, bg=BG_PANEL, fg=TEXT_MUTED,
            selectcolor="#09132b", activebackground=BG_PANEL, activeforeground=TEXT_PRIMARY,
            font=(FONT_DISPLAY, 8), command=self._mode_changed,
        )
        self.gemini_check.pack(side="left", padx=(0, 2))
        self.mock_check = tk.Checkbutton(
            bar, text="Mock", variable=self.use_mock, bg=BG_PANEL, fg=TEXT_MUTED,
            selectcolor="#09132b", activebackground=BG_PANEL, activeforeground=TEXT_PRIMARY,
            font=(FONT_DISPLAY, 8), command=self._mode_changed,
        )
        self.mock_check.pack(side="left", padx=(0, 2))
        self.live_check = tk.Checkbutton(
            bar, text="Live Deploy", variable=self.live_mode, bg=BG_PANEL, fg=GOLD_BRIGHT,
            selectcolor="#09132b", activebackground=BG_PANEL, activeforeground=GOLD_BRIGHT,
            font=(FONT_DISPLAY, 8, "bold"), command=self._toggle_live_mode,
        )
        self.live_check.pack(side="left", padx=(0, 4))

        self.send_btn = tk.Button(
            bar, text="Go", command=self._submit_entry, bg=GOLD, fg="#1f1202",
            activebackground=GOLD_BRIGHT, activeforeground="#1f1202",
            relief="flat", bd=0, padx=10, pady=3, font=(FONT_DISPLAY, 8, "bold"), cursor="hand2",
        )
        self.send_btn.pack(side="right")

        # Bottom Live Voice Recognition Hub
        self.mic_hub = VoiceMicHub(self.center, self.assets, self._toggle_mic)
        self.mic_hub.pack(fill="x")

        self._refresh_header_status()

    # -- Frameless window controls --

    def _drag_start(self, event: tk.Event) -> None:
        self._drag_origin = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _drag_move(self, event: tk.Event) -> None:
        if self._game_hwnd is not None:
            return
        x = event.x_root - self._drag_origin[0]
        y = event.y_root - self._drag_origin[1]
        self.root.geometry(f"+{x}+{y}")

    def _toggle_pin(self) -> None:
        self._pinned = not self._pinned
        self.root.attributes("-topmost", self._pinned)
        self.header.set_controls_state(
            pinned=self._pinned,
            opacity_pct=OPACITY_STEPS[self._opacity_idx],
            collapsed=self._collapsed,
        )

    def _cycle_opacity(self) -> None:
        self._opacity_idx = (self._opacity_idx + 1) % len(OPACITY_STEPS)
        pct = OPACITY_STEPS[self._opacity_idx]
        self.root.attributes("-alpha", pct / 100.0)
        self.header.set_controls_state(pinned=self._pinned, opacity_pct=pct, collapsed=self._collapsed)

    def _toggle_collapse(self) -> None:
        self._collapsed = not self._collapsed
        w = max(380, self.root.winfo_width())
        x = self.root.winfo_x()
        y = self.root.winfo_y()
        if self._collapsed:
            self._full_height = max(620, self.root.winfo_height())
            self.body_wrap.pack_forget()
            self.root.geometry(f"{w}x136+{x}+{y}")
        else:
            self.body_wrap.pack(fill="both", expand=True)
            self.root.geometry(f"{w}x{self._full_height}+{x}+{y}")
        self.header.set_controls_state(
            pinned=self._pinned,
            opacity_pct=OPACITY_STEPS[self._opacity_idx],
            collapsed=self._collapsed,
        )

    def _minimize(self) -> None:
        self._minimizing = True
        self.root.overrideredirect(False)
        self.root.iconify()

    def _on_map(self, event: tk.Event) -> None:
        if event.widget is self.root and self._minimizing:
            self._minimizing = False
            self.root.after(10, lambda: self.root.overrideredirect(True))

    # -- Game window detection & OS WinEvent tracking --

    @staticmethod
    def _find_game_window() -> tuple[int | None, tuple[int, int, int, int] | None, bool]:
        try:
            import win32gui
        except ImportError:
            return None, None, False

        candidates: list[tuple[int, tuple[int, int, int, int], bool, int]] = []

        def visit(hwnd: int, _extra: object) -> None:
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd).casefold().strip()
            if not title.startswith("clash royale -") or win32gui.IsIconic(hwnd):
                return
            try:
                left, top = win32gui.ClientToScreen(hwnd, (0, 0))
                _x1, _y1, right, bottom = win32gui.GetClientRect(hwnd)
                width, height = right, bottom
                if width <= 0 or height <= 0:
                    return
                rect = (left, top, width, height)
                foreground = hwnd == win32gui.GetForegroundWindow()
                candidates.append((hwnd, rect, foreground, width * height))
            except Exception:
                return

        win32gui.EnumWindows(visit, None)
        if not candidates:
            return None, None, False
        hwnd, rect, foreground, _area = max(candidates, key=lambda item: (item[2], item[3]))
        return hwnd, rect, foreground

    def _refresh_header_status(self) -> None:
        if self._game_hwnd is None:
            conn_state, conn_text = "searching", "Searching for Game..."
        elif self._game_foreground:
            conn_state, conn_text = "connected", "Game Connected"
        else:
            conn_state, conn_text = "connected", "Game Connected"
        mode_lbl = ("LIVE" if self.live_mode.get() else
                    "MOCK" if (self.use_mock.get() or self._game_hwnd is None) else "VISION")
        self.header.set_connection(conn_state, conn_text, self._current_elixir, mode_lbl)
        self._refresh_mode_hint()

    def _refresh_mode_hint(self) -> None:
        if self.live_mode.get():
            text = "LIVE: OpenRouter recommends, you deploy. Typed AI is off; local checks remain active."
        elif self.use_mock.get() or self._game_hwnd is None:
            text = "Mock simulates moves. Turn Mock off for OpenRouter scans. Typed AI only parses typed commands."
        else:
            text = "OpenRouter reads the screen and recommends a move. Preview sends no clicks."
        self.mode_hint.configure(text=text)
        self.deploy_button.configure(text="Deploy Move" if self.live_mode.get() else "Preview Move")

    def _mode_changed(self) -> None:
        if self.use_mock.get() and self._analysis_active:
            self._stop_analysis()
        self._refresh_header_status()
        self._refresh_deck()

    def _toggle_live_mode(self) -> None:
        if self.live_mode.get() and self._game_hwnd is None:
            self.live_mode.set(False)
            self.feedback.set_feedback(command="Live Deploy", status="rejected",
                                       reason="Open Clash Royale before enabling live input.")
            self._refresh_header_status()
            return
        if self.live_mode.get() and self.voice.is_listening:
            self.voice.close()
            self.live_mode.set(False)
            self.mic_hub.set_state("error", "Stop voice input before enabling live deploy")
            return
        live = self.live_mode.get()
        if live:
            self.use_mock.set(False)
            self.use_gemini.set(False)
        self.mock_check.configure(state="disabled" if live else "normal")
        self.gemini_check.configure(state="disabled" if live else "normal")
        self._refresh_header_status()

    def _toggle_analysis(self) -> None:
        if self._analysis_active:
            self._stop_analysis()
        else:
            self._request_battle_analysis()

    def _stop_analysis(self) -> None:
        self._analysis_active = False
        self._recommendations_after = time.monotonic()
        self._recommendation = None
        if self._analysis_after_id is not None:
            try:
                self.root.after_cancel(self._analysis_after_id)
            except Exception:
                pass
            self._analysis_after_id = None
        self.ready_button.configure(text="Get Ready")
        if self._recommendation is None and self._game_hwnd is not None:
            self._recommendation_message = "Move updates paused. Press Get Ready to resume."
        self._refresh_mode_hint()
        self._refresh_deck()

    def _scan_once(self) -> None:
        if self._game_hwnd is None or self._collapsed or self._busy:
            return
        self.controller.poll_vision_async(self._game_hwnd)

    def _poll_vision(self) -> None:
        self._analysis_after_id = None
        if not self._analysis_active:
            return
        if self._game_hwnd is None:
            self._stop_analysis()
            return
        self._scan_once()
        self._analysis_after_id = self.root.after(self.controller.vision_poll_delay_ms(), self._poll_vision)

    def _poll_window(self) -> None:
        hwnd, rect, foreground = self._find_game_window()
        if hwnd is None or rect is None:
            if self._game_hwnd is not None:
                self._unhook_location()
                self._stop_analysis()
                self._recommendation = None
                self._recommendation_message = "Waiting for Clash Royale."
            self._game_hwnd = None
            self._game_foreground = False
            self._refresh_deck()
        else:
            if hwnd != self._game_hwnd:
                self._unhook_location()
                self._game_hwnd = hwnd
                self._hook_location(hwnd)
                self.use_mock.set(False)
                self._recommendation = None
                self._recommendation_message = "Say or type 'Get ready for battle' to analyze this match."
                self._refresh_deck()
            self._game_hwnd = hwnd
            self._game_foreground = foreground
            self._place_beside(rect)
        self._refresh_header_status()
        self.root.after(WINDOW_SCAN_INTERVAL_MS, self._poll_window)

    def _hook_location(self, hwnd: int) -> None:
        """Use WinEvents for immediate movement updates, with scan fallback."""
        try:
            import win32process
            _thread_id, process_id = win32process.GetWindowThreadProcessId(hwnd)
            callback_type = ctypes.WINFUNCTYPE(
                None, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p,
                ctypes.c_long, ctypes.c_long, ctypes.c_uint, ctypes.c_uint,
            )
            self._location_callback_type = callback_type
            self._location_callback = callback_type(self._on_location_change)
            user32 = ctypes.windll.user32
            user32.SetWinEventHook.restype = ctypes.c_void_p
            user32.SetWinEventHook.argtypes = [
                ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, callback_type,
                ctypes.c_uint, ctypes.c_uint, ctypes.c_uint,
            ]
            hook = user32.SetWinEventHook(
                0x800B, 0x800B, None, self._location_callback,
                process_id, 0, 0,
            )
            self._location_hook = int(hook) if hook else None
        except Exception:
            self._location_hook = None
            self._location_callback = None
            self._location_callback_type = None

    def _on_location_change(
        self, _hook: Any, _event: int, hwnd: Any,
        object_id: int, _child_id: int, _event_thread: int, _event_time: int,
    ) -> None:
        if hwnd and int(hwnd) == self._game_hwnd and object_id == 0:
            self._location_changed.set()

    def _poll_location_events(self) -> None:
        if self._location_changed.is_set():
            self._location_changed.clear()
            self._sync_position()
        self.root.after(20, self._poll_location_events)

    def _sync_position(self) -> None:
        hwnd, rect, _foreground = self._find_game_window()
        if hwnd == self._game_hwnd and rect is not None:
            self._place_beside(rect)

    def _unhook_location(self) -> None:
        if self._location_hook is None:
            return
        try:
            user32 = ctypes.windll.user32
            user32.UnhookWinEvent.argtypes = [ctypes.c_void_p]
            user32.UnhookWinEvent(self._location_hook)
        except Exception:
            pass
        self._location_hook = None
        self._location_callback = None
        self._location_callback_type = None

    def _place_beside(self, rect: tuple[int, int, int, int]) -> None:
        import win32api

        left, top, width, height = rect
        screen_w = win32api.GetSystemMetrics(0)
        screen_h = win32api.GetSystemMetrics(1)
        gap = 12
        if width / height > PORTRAIT_ASPECT * 1.25:
            portrait_h = min(height, screen_h)
            portrait_w = int(round(portrait_h * PORTRAIT_ASPECT))
            viewport_left = left + max(0, (width - portrait_w) // 2)
            viewport_right = viewport_left + portrait_w
            x = viewport_right + gap
            available = max(0, screen_w - x)
            panel_w = min(portrait_w, available)
            if panel_w < 380:
                panel_w = min(max(420, portrait_w), screen_w)
                x = screen_w - panel_w
            panel_h = min(screen_h, int(round(panel_w / PORTRAIT_ASPECT)))
            y = max(0, min(screen_h - panel_h, top + (height - panel_h) // 2))
        else:
            panel_w = max(420, min(width, 540))
            panel_h = max(680, height)
            x = left + width + gap
            if x + panel_w > screen_w:
                x = max(0, screen_w - panel_w)
            y = max(0, min(screen_h - panel_h, top))

        self._full_height = panel_h
        target_h = 136 if self._collapsed else panel_h
        compact = target_h < 780 and not self._collapsed
        if compact != self._compact:
            self._compact = compact
            self._refresh_deck()

        geometry = f"{panel_w}x{target_h}+{x}+{y}"
        if geometry != self._last_geometry:
            self.root.geometry(geometry)
            self._last_geometry = geometry

    def _refresh_deck(self) -> None:
        if self._game_hwnd is None or self.use_mock.get():
            self.deck.show_message("Open Clash Royale, then say or type 'Get ready for battle'.")
        elif self._recommendation is not None:
            self.deck.set_cards([self._recommendation], live_hand=True, compact=self._compact)
        else:
            self.deck.show_message(self._recommendation_message)
        self._refresh_deploy_button()

    def _refresh_deploy_button(self) -> None:
        self.deploy_button.configure(
            state="normal" if self._recommendation is not None else "disabled",
            text="Deploy Move" if self.live_mode.get() else "Preview Move",
        )

    # -- Voice & Command interactions --

    def _clear_placeholder(self, _event: object) -> None:
        if self.command_entry.get().startswith("Type a move"):
            self.command_entry.delete(0, "end")

    def _on_card_command(self, spec: CommandCardSpec) -> None:
        if self._busy:
            return
        hint = (spec.card, spec.location)
        if spec.slot is not None:
            if self.live_mode.get() and spec is not self._recommendation:
                return
            age = time.monotonic() - (spec.generated_at or 0.0)
            if age < 0 or age > MAX_RECOMMENDATION_AGE:
                self._recommendation = None
                self._recommendation_message = "Recommendation expired; say 'Get ready for battle' to refresh it."
                self._refresh_deck()
                return
            self._dispatch_command(spec.command_text, parse_hint=hint,
                                   slot_hint=(spec.slot, spec.card, spec.location, spec.cost))
        else:
            self._dispatch_command(spec.command_text, parse_hint=hint)

    def _submit_entry(self) -> None:
        text = self.command_entry.get().strip()
        if not text or text.startswith("Type a move"):
            return
        if self._is_battle_ready_phrase(text):
            self._request_battle_analysis()
            return
        self._dispatch_command(text)

    @staticmethod
    def _is_battle_ready_phrase(text: str) -> bool:
        normalized = " ".join(re.sub(r"[^\w\s]", "", text.lower().replace("-", " ")).split())
        return normalized in {
            "get ready for battle", "ready for battle", "get ready battle",
            "analyze battle", "scan battle",
        }

    def _request_battle_analysis(self) -> None:
        if self._busy:
            self._recommendation_message = "Wait for the current move command to finish."
            self._refresh_deck()
            return
        if self._game_hwnd is None:
            self._recommendation_message = "Open Clash Royale first, then press Get Ready."
            self._refresh_deck()
            return
        self.use_mock.set(False)
        self._refresh_header_status()
        if not self._analysis_active:
            self._analysis_active = True
            self.ready_button.configure(text="Stop Updates")
            self._recommendation = None
            self._recommendation_message = "Reading the match; refresh interval follows model speed..."
        self._recommendation_message = "Reading the latest match frame..."
        self._refresh_deck()
        self.mic_hub.set_state("processing", "Analyzing battle...")
        self.feedback.set_feedback(command="Get ready for battle", status="processing",
                                   reason="Checking the latest frame and safe move.")
        self._scan_once()
        if self._analysis_after_id is None:
            self._analysis_after_id = self.root.after(self.controller.vision_poll_delay_ms(), self._poll_vision)

    def _deploy_recommendation(self) -> None:
        if self._recommendation is None:
            self.feedback.set_feedback(command="Move", status="rejected",
                                       reason="Press Get Ready and wait for a move recommendation.")
            return
        self._on_card_command(self._recommendation)

    def _toggle_mic(self) -> None:
        if self._busy:
            return
        if self.live_mode.get():
            self.mic_hub.set_state("error", "Voice deploy is disabled in Live mode; type the command")
            self._schedule_idle_reset(3000)
            return
        if self.voice.is_listening:
            self._finish_listening()
            return
        ok, msg = self.voice.start()
        if ok:
            self._cancel_reset_timer()
            self.mic_hub.set_state("listening", "Listening...")
        else:
            self.mic_hub.set_state("error", msg)
            self.feedback.set_feedback(command="Microphone", status="error", reason=msg)
            self._schedule_idle_reset(3000)

    def _finish_listening(self) -> None:
        self.mic_hub.set_state("processing", "Processing...")
        threading.Thread(target=self._transcribe_worker, daemon=True).start()

    def _transcribe_worker(self) -> None:
        transcript, note = self.voice.stop_and_transcribe()
        self.controller.events.put(("transcript", (transcript, note)))

    def _dispatch_command(self, command: str, parse_hint: tuple[str, str] | None = None,
                          slot_hint: tuple[int, str, str, int] | None = None) -> None:
        if (slot_hint is None and self._recommendation is not None
                and command.strip().casefold() == self._recommendation.command_text.casefold()):
            self._on_card_command(self._recommendation)
            return
        if self._busy:
            return
        self._cancel_reset_timer()
        self._busy = True
        if self.live_mode.get():
            self._recommendations_after = time.monotonic()
            self._recommendation = None
            self._recommendation_message = "Move submitted. Waiting for a new screen read."
            self._refresh_deck()
        self.send_btn.configure(state="disabled")
        self.mic_hub.set_state("processing" if self.use_gemini.get() else "executing",
                               "Thinking..." if self.use_gemini.get() else "Executing...")
        self.feedback.set_feedback(
            command=command,
            status="processing" if self.use_gemini.get() else "executing",
            reason="Validating command...",
            card=parse_hint[0] if parse_hint else None,
            location=parse_hint[1] if parse_hint else None,
        )
        self.controller.run_command_async(
            command,
            use_gemini=self.use_gemini.get() and not self.live_mode.get(),
            use_mock=(self.use_mock.get() or (self._game_hwnd is None)) and not self.live_mode.get(),
            game_hwnd=self._game_hwnd,
            live=self.live_mode.get(),
            slot_hint=slot_hint,
            parse_hint=parse_hint,
        )

    def _poll_events(self) -> None:
        if self.voice.is_listening and self.voice.should_auto_stop():
            self._finish_listening()

        try:
            while True:
                kind, payload = self.controller.events.get_nowait()
                if kind == "command_result":
                    self._handle_command_outcome(payload)
                elif kind == "transcript":
                    transcript, note = payload
                    if transcript:
                        self.command_entry.delete(0, "end")
                        self.command_entry.insert(0, transcript)
                        if self._is_battle_ready_phrase(transcript):
                            self._request_battle_analysis()
                        else:
                            self._dispatch_command(transcript)
                    else:
                        self.mic_hub.set_state("idle", "Tap Mic or Pick Card")
                        self.feedback.set_feedback(command="Voice Input", status="idle", reason=note)
                elif kind == "vision_snapshot" and isinstance(payload, dict):
                    self._current_state = payload
                    self.mic_hub.set_state("idle", "Tap Mic or Pick Card")
                    elixir = payload.get("elixir")
                    hand = payload.get("hand")
                    if elixir != self._current_elixir:
                        self._current_elixir = elixir
                        self._refresh_header_status()
                    if isinstance(hand, list) and hand != self._current_hand:
                        self._current_hand = hand
                    if (not payload.get("battle_active") or payload.get("errors")
                            or payload.get("elixir") is None
                            or (payload.get("minimum_deck_cost") is not None
                                and payload["elixir"] < payload["minimum_deck_cost"])
                            or not any(slot.get("playable") is True for slot in payload.get("hand", []))):
                        self._recommendation = None
                        if not payload.get("battle_active"):
                            self._recommendation_message = "Waiting for an active battle."
                        elif payload.get("elixir") is None:
                            self._recommendation_message = "Elixir is unclear; no move suggestion yet."
                        elif (payload.get("minimum_deck_cost") is not None
                              and payload["elixir"] < payload["minimum_deck_cost"]):
                            self._recommendation_message = (
                                f"Saving elixir — at least {payload['minimum_deck_cost']} needed for this deck."
                            )
                        else:
                            self._recommendation_message = "No hand card looks playable yet."
                        self.feedback.set_feedback(command="Battle scan", status="idle",
                                                   reason=self._recommendation_message)
                        self._refresh_deck()
                    elif (self._recommendation is not None and self._recommendation.generated_at is not None
                          and time.monotonic() - self._recommendation.generated_at > MAX_RECOMMENDATION_AGE):
                        self._recommendation = None
                        self._recommendation_message = "Recommendation expired; analyzing the latest frame."
                        self._refresh_deck()
                elif kind == "recommendation" and isinstance(payload, tuple):
                    state, report = payload
                    if (not self._analysis_active or self._busy
                            or report.get("captured_at", 0) <= self._recommendations_after):
                        continue
                    from pathlib import Path
                    import json
                    deck_data = json.loads(CARDS.read_text(encoding="utf-8"))
                    spec, message = make_recommendation(report, state, deck_data.get("cards", []))
                    self._current_state = state
                    self._recommendation = spec
                    self._recommendation_message = message
                    if spec is not None:
                        self.feedback.set_feedback(command="Recommended move", status="idle",
                                                   reason=spec.recommendation_reason,
                                                   card=spec.card, location=spec.location)
                    else:
                        self.feedback.set_feedback(command="Battle scan", status="idle", reason=message)
                    self.mic_hub.set_state("idle", "Tap Mic or Pick Card")
                    self._refresh_deck()
        except queue.Empty:
            pass
        self.root.after(60, self._poll_events)

    def _handle_command_outcome(self, outcome: CommandOutcome) -> None:
        if outcome.status == "unverified":
            self._recommendations_after = time.monotonic()
            self._recommendation = None
            self._refresh_deck()
        self._busy = False
        self.send_btn.configure(state="normal")
        self.feedback.set_feedback(
            command=outcome.command,
            status=outcome.status,
            reason=outcome.reason,
            elapsed_ms=outcome.elapsed_ms,
            card=outcome.card,
            location=outcome.location,
        )
        if outcome.status == "unverified":
            self.mic_hub.set_state("processing", "Action sent once; verify game")
            self._schedule_idle_reset(3200)
        elif outcome.status in {"success", "dry_run"}:
            lbl = "Dry-Run Ready" if outcome.status == "dry_run" else "Executed"
            self.mic_hub.set_state("success", lbl)
            if outcome.status == "dry_run" and not self.use_mock.get():
                self.feedback.set_feedback(
                    command=outcome.command, status="dry_run",
                    reason="Preview only. Enable Live to send this two-click move. " + outcome.reason,
                    elapsed_ms=outcome.elapsed_ms, card=outcome.card,
                    location=outcome.location,
                )
            self._schedule_idle_reset(2400)
        else:
            self.mic_hub.set_state("error", outcome.reason)
            self._schedule_idle_reset(3200)

    def _cancel_reset_timer(self) -> None:
        if self._reset_state_after_id is not None:
            try:
                self.root.after_cancel(self._reset_state_after_id)
            except Exception:
                pass
            self._reset_state_after_id = None

    def _schedule_idle_reset(self, delay_ms: int) -> None:
        self._cancel_reset_timer()
        self._reset_state_after_id = self.root.after(
            delay_ms, lambda: self.mic_hub.set_state("idle") if not self._busy and not self.voice.is_listening else None
        )

    def _animate(self) -> None:
        if not self._collapsed and not self._minimizing:
            amp = self.voice.amplitude if self.voice.is_listening else 0.0
            self.mic_hub.step_animation(amp)
            self.left_wall.tick()
            self.right_wall.tick()
        self.root.after(ANIMATION_INTERVAL_MS, self._animate)

    def _close(self) -> None:
        self._stop_analysis()
        self.voice.close()
        self._unhook_location()
        self.root.destroy()

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self.root:
            self.voice.close()
            self._unhook_location()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("The attached ClanPly panel requires Windows.")
    try:
        ClanPlyOverlay().run()
    except ImportError as exc:
        raise SystemExit("Install project dependencies first: pip install -r requirements.txt") from exc


if __name__ == "__main__":
    main()

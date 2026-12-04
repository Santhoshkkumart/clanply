"""Portrait Royale Voice Controller panel docked beside Clash Royale."""
from __future__ import annotations

import ctypes
import math
import queue
import sys
import threading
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

WINDOW_SCAN_INTERVAL_MS = 750
VISION_POLL_INTERVAL_MS = 1800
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
        self.root = tk.Tk()
        self.root.title("Royale Voice Controller")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=BG_OUTER)
        self.root.geometry("500x840+24+24")
        self.root.minsize(380, 136)

        self.assets = AssetLibrary()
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
        self._compact = False
        self._current_hand: list[dict[str, Any]] | None = None
        self._current_elixir: int | None = None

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
        self._poll_vision()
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
        self.deck.set_cards(build_dynamic_deck(None), live_hand=False, compact=False)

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
            bar, text="Gemini", variable=self.use_gemini, bg=BG_PANEL, fg=TEXT_MUTED,
            selectcolor="#09132b", activebackground=BG_PANEL, activeforeground=TEXT_PRIMARY,
            font=(FONT_DISPLAY, 8),
        )
        self.gemini_check.pack(side="left", padx=(0, 2))
        self.mock_check = tk.Checkbutton(
            bar, text="Mock", variable=self.use_mock, bg=BG_PANEL, fg=TEXT_MUTED,
            selectcolor="#09132b", activebackground=BG_PANEL, activeforeground=TEXT_PRIMARY,
            font=(FONT_DISPLAY, 8),
        )
        self.mock_check.pack(side="left", padx=(0, 2))
        self.live_check = tk.Checkbutton(
            bar, text="Live", variable=self.live_mode, bg=BG_PANEL, fg=GOLD_BRIGHT,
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

    def _toggle_live_mode(self) -> None:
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

    def _poll_window(self) -> None:
        hwnd, rect, foreground = self._find_game_window()
        if hwnd is None or rect is None:
            if self._game_hwnd is not None:
                self._unhook_location()
            self._game_hwnd = None
            self._game_foreground = False
        else:
            if hwnd != self._game_hwnd:
                self._unhook_location()
                self._game_hwnd = hwnd
                self._hook_location(hwnd)
                self.use_mock.set(False)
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

    # -- Dynamic hand/elixir vision polling --

    def _poll_vision(self) -> None:
        if self._game_hwnd is not None and not self._busy and not self._collapsed and not self.use_mock.get():
            self.controller.poll_vision_async()
        self.root.after(VISION_POLL_INTERVAL_MS, self._poll_vision)

    def _refresh_deck(self) -> None:
        specs = build_dynamic_deck(self._current_hand)
        live = bool(self._current_hand and any(s.get("name") for s in self._current_hand))
        self.deck.set_cards(specs, live_hand=live, compact=self._compact)

    # -- Voice & Command interactions --

    def _clear_placeholder(self, _event: object) -> None:
        if self.command_entry.get().startswith("Type a command"):
            self.command_entry.delete(0, "end")

    def _on_card_command(self, spec: CommandCardSpec) -> None:
        self._dispatch_command(spec.command_text, parse_hint=(spec.card, spec.location))

    def _submit_entry(self) -> None:
        text = self.command_entry.get().strip()
        if not text or text.startswith("Type a command"):
            return
        self._dispatch_command(text)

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

    def _dispatch_command(self, command: str, parse_hint: tuple[str, str] | None = None) -> None:
        if self._busy:
            return
        self._cancel_reset_timer()
        self._busy = True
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
                        self._dispatch_command(transcript)
                    else:
                        self.mic_hub.set_state("idle", "Tap Mic or Pick Card")
                        self.feedback.set_feedback(command="Voice Input", status="idle", reason=note)
                elif kind == "vision_snapshot" and isinstance(payload, dict):
                    elixir = payload.get("elixir")
                    hand = payload.get("hand")
                    if elixir != self._current_elixir:
                        self._current_elixir = elixir
                        self._refresh_header_status()
                    if isinstance(hand, list) and hand != self._current_hand:
                        self._current_hand = hand
                        self._refresh_deck()
        except queue.Empty:
            pass
        self.root.after(60, self._poll_events)

    def _handle_command_outcome(self, outcome: CommandOutcome) -> None:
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

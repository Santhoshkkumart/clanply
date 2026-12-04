"""Portrait ClanPly companion panel docked to the right of Clash Royale."""
from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
import ctypes
from typing import Any

from main import execute_command
from agent.tools import ToolRegistry
from core.executor import PyAutoGUIExecutor
from core.state import VisionStateProvider


BG = "#0b111b"
CARD = "#121d2b"
HEADER = "#080e18"
EDGE = "#26384a"
TEXT = "#edf4fa"
MUTED = "#9aafc1"
ACCENT = "#24cfac"
ENTRY_BG = "#0e1723"
WINDOW_SCAN_INTERVAL_MS = 750
PORTRAIT_ASPECT = 620 / 1028


class ClanPlyOverlay:
    """A portrait sidecar. It never sends mouse or keyboard input to the game."""

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("ClanPly")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=BG, highlightthickness=1, highlightbackground=EDGE)
        self.root.geometry("620x1028+24+24")
        self.root.minsize(420, 640)

        self._result_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._game_hwnd: int | None = None
        self._last_geometry: str | None = None
        self._busy = False
        self._location_hook: int | None = None
        self._location_callback: Any = None
        self._location_callback_type: Any = None
        self._location_changed = threading.Event()
        self.root.bind("<Destroy>", self._on_destroy)

        self._build()
        self._poll_window()
        self._poll_location_events()
        self._poll_result()

    def _build(self) -> None:
        header = tk.Frame(self.root, bg=HEADER, padx=24, pady=20)
        header.pack(fill="x")

        brand = tk.Frame(header, bg=HEADER)
        brand.pack(side="left")
        tk.Label(brand, text="CLANPLY", bg=HEADER, fg="#8de4d1",
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(brand, text="CLASH ROYALE COMPANION", bg=HEADER, fg="#b8cad9",
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(3, 0))

        self.link_var = tk.StringVar(value="Looking for Clash Royale...")
        self.link_label = tk.Label(header, textvariable=self.link_var, bg="#24445e",
                                   fg="#eff9ff", padx=10, pady=7,
                                   font=("Segoe UI", 8, "bold"))
        self.link_label.pack(side="right", padx=(8, 34))
        close = tk.Button(header, text="X", command=self._close, bg=HEADER,
                          fg="#d5e3ee", activebackground="#24445e",
                          activeforeground="#ffffff", bd=0, padx=8,
                          font=("Segoe UI", 10, "bold"), cursor="hand2")
        close.place(relx=1.0, x=-4, y=0, anchor="ne")

        body = tk.Frame(self.root, bg=BG, padx=22, pady=22)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="Battle companion", bg=BG, fg=TEXT,
                 font=("Segoe UI", 22, "bold")).pack(anchor="w")
        tk.Label(body, text="Type a move such as: play slot 2 at left bridge", bg=BG,
                 fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(4, 16))

        connection = tk.Frame(body, bg=CARD, padx=16, pady=14,
                              highlightthickness=1, highlightbackground=EDGE)
        connection.pack(fill="x", pady=(0, 16))
        tk.Label(connection, text="GAME CONNECTION", bg=CARD, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.connection_detail = tk.StringVar(value="Waiting for the game window")
        tk.Label(connection, textvariable=self.connection_detail, bg=CARD, fg=TEXT,
                 font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x", pady=(7, 0))

        command_card = tk.Frame(body, bg=CARD, padx=16, pady=16,
                                highlightthickness=1, highlightbackground=EDGE)
        command_card.pack(fill="x", pady=(0, 16))
        tk.Label(command_card, text="COMMAND", bg=CARD, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.command = tk.Entry(command_card, bg=ENTRY_BG, fg=TEXT,
                                insertbackground=TEXT, relief="flat",
                                font=("Segoe UI", 11), highlightthickness=1,
                                highlightbackground=EDGE, highlightcolor=ACCENT)
        self.command.pack(fill="x", ipady=12, pady=(8, 10))
        self.command.bind("<Return>", lambda _event: self._submit())
        self.command.insert(0, "Type a command...")
        self.command.bind("<FocusIn>", self._clear_placeholder)

        controls = tk.Frame(command_card, bg=CARD)
        controls.pack(fill="x")
        self.use_gemini = tk.BooleanVar(value=False)
        self.gemini_check = tk.Checkbutton(controls, text="Use Gemini", variable=self.use_gemini,
                                           bg=CARD, fg=MUTED, selectcolor=ENTRY_BG,
                                           activebackground=CARD, activeforeground=TEXT,
                                           font=("Segoe UI", 9))
        self.gemini_check.pack(side="left")
        self.live_mode = tk.BooleanVar(value=False)
        tk.Checkbutton(controls, text="Live deploy", variable=self.live_mode,
                       bg=CARD, fg="#ffcf7a", selectcolor=ENTRY_BG,
                       activebackground=CARD, activeforeground=TEXT,
                       font=("Segoe UI", 9, "bold"),
                       command=self._update_action_label).pack(side="left", padx=(10, 0))
        self.send_button = tk.Button(controls, text="Preview command",
                                     command=self._submit, bg=ACCENT, fg="#ffffff",
                                     activebackground="#0e927b", activeforeground="#ffffff",
                                     relief="flat", bd=0, padx=16, pady=9,
                                     font=("Segoe UI", 9, "bold"), cursor="hand2")
        self.send_button.pack(side="right")

        state_card = tk.Frame(body, bg="#15352e", padx=16, pady=14,
                              highlightthickness=1, highlightbackground="#24574b")
        state_card.pack(fill="x", pady=(0, 16))
        tk.Label(state_card, text="SAFE MODE", bg="#15352e", fg="#70dfc1",
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(state_card, text="Preview is default; live deploy requires an explicit toggle",
                 bg="#15352e", fg="#d6f5eb", font=("Segoe UI", 10, "bold"),
                 anchor="w").pack(fill="x", pady=(6, 0))
        tk.Label(state_card, text="Unclear battle state, card, elixir, or focus means no input is sent.",
                 bg="#15352e", fg="#9ec9be", font=("Segoe UI", 9),
                 anchor="w", wraplength=520, justify="left").pack(fill="x", pady=(5, 0))

        activity_head = tk.Frame(body, bg=BG)
        activity_head.pack(fill="x")
        tk.Label(activity_head, text="Activity", bg=BG, fg=TEXT,
                 font=("Segoe UI", 12, "bold")).pack(side="left")
        tk.Label(activity_head, text="LOCAL", bg="#1b2b3c", fg=MUTED,
                 padx=8, pady=4, font=("Segoe UI", 8, "bold")).pack(side="right")

        activity_log = tk.Frame(body, bg=CARD,
                                highlightthickness=1, highlightbackground=EDGE)
        activity_log.pack(fill="both", expand=True, pady=(8, 12))
        self.output = tk.Text(activity_log, height=12, bg=CARD, fg=TEXT,
                              insertbackground=TEXT, relief="flat", wrap="word",
                              font=("Cascadia Mono", 9), padx=12, pady=12,
                              state="disabled", yscrollcommand=lambda first, last:
                              self.output_scrollbar.set(first, last))
        self.output_scrollbar = tk.Scrollbar(activity_log, orient="vertical",
                                             command=self.output.yview)
        self.output.pack(side="left", fill="both", expand=True)
        self.output_scrollbar.pack(side="right", fill="y")
        self._write("Ready. Preview checks a command and shows the result here.")

        self.footer_var = tk.StringVar(value="Open Clash Royale to attach this panel.")
        tk.Label(body, textvariable=self.footer_var, bg=BG, fg=MUTED,
                 font=("Segoe UI", 8), anchor="w").pack(fill="x")

    def _update_action_label(self) -> None:
        live = self.live_mode.get()
        if live:
            self.use_gemini.set(False)
        self.gemini_check.configure(state="disabled" if live else "normal")
        self.send_button.configure(text="Deploy typed move" if live else "Preview command")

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

    def _poll_window(self) -> None:
        hwnd, rect, foreground = self._find_game_window()
        if hwnd is None or rect is None:
            if self._game_hwnd is not None:
                self._unhook_location()
            self._game_hwnd = None
            self.link_var.set("Waiting for game")
            self.connection_detail.set("Clash Royale window not found")
            self.footer_var.set("Open Clash Royale to attach this panel.")
        else:
            if hwnd != self._game_hwnd:
                self._unhook_location()
                self._game_hwnd = hwnd
                self._hook_location(hwnd)
            self._game_hwnd = hwnd
            self.link_var.set("CONNECTED" if foreground else "GAME OPEN")
            self.connection_detail.set("Clash Royale detected" + (" - focused" if foreground else ""))
            self.footer_var.set("Attached on the right · OS move tracking · preview only"
                                if self._location_hook else
                                "Attached on the right · position fallback active")
            self._place_beside(rect)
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
            # EVENT_OBJECT_LOCATIONCHANGE, delivered on this Tk message-loop thread.
            hook = user32.SetWinEventHook(
                0x800B, 0x800B, None, self._location_callback,
                process_id, 0, 0,
            )
            self._location_hook = int(hook) if hook else None
        except Exception:
            self._location_hook = None
            self._location_callback = None
            self._location_callback_type = None

    def _on_location_change(self, _hook: Any, _event: int, hwnd: Any,
                             object_id: int, _child_id: int,
                             _event_thread: int, _event_time: int) -> None:
        # WinEvent callbacks must not call Tkinter; only signal the UI loop.
        if hwnd and int(hwnd) == self._game_hwnd and object_id == 0:
            self._location_changed.set()

    def _poll_location_events(self) -> None:
        if self._location_changed.is_set():
            self._location_changed.clear()
            self._sync_position()
        self.root.after(20, self._poll_location_events)

    def _sync_position(self) -> None:
        self._sync_pending = False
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

    def _close(self) -> None:
        self._unhook_location()
        self.root.destroy()

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self.root:
            self._unhook_location()

    def _place_beside(self, rect: tuple[int, int, int, int]) -> None:
        import win32api

        left, top, width, height = rect
        screen_w = win32api.GetSystemMetrics(0)
        screen_h = win32api.GetSystemMetrics(1)
        gap = 12
        if width / height > PORTRAIT_ASPECT * 1.25:
            # Google Play Games can use a landscape fullscreen host around a
            # centered portrait viewport. Use its right letterbox area.
            portrait_h = min(height, screen_h)
            portrait_w = int(round(portrait_h * PORTRAIT_ASPECT))
            viewport_left = left + max(0, (width - portrait_w) // 2)
            viewport_right = viewport_left + portrait_w
            x = viewport_right + gap
            available = max(0, screen_w - x)
            panel_w = min(portrait_w, available)
            if panel_w < 320:
                panel_w = min(portrait_w, screen_w)
                x = screen_w - panel_w
            panel_h = min(screen_h, int(round(panel_w / PORTRAIT_ASPECT)))
            y = max(0, min(screen_h - panel_h, top + (height - panel_h) // 2))
        else:
            panel_w, panel_h = width, height
            x = left + width + gap
            if x + panel_w > screen_w:
                x = max(0, screen_w - panel_w)
            y = max(0, min(screen_h - panel_h, top))
        geometry = f"{panel_w}x{panel_h}+{x}+{y}"
        if geometry != self._last_geometry:
            self.root.geometry(geometry)
            self._last_geometry = geometry

    def _clear_placeholder(self, _event: object) -> None:
        if self.command.get() == "Type a command...":
            self.command.delete(0, "end")

    def _write(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.insert("end", text + "\n\n")
        self.output.see("end")
        self.output.configure(state="disabled")

    def _submit(self) -> None:
        command = self.command.get().strip()
        if not command or command == "Type a command..." or self._busy:
            return
        if self._game_hwnd is None:
            self._write("Cannot preview: Clash Royale window was not found.")
            return

        self._busy = True
        self.send_button.configure(state="disabled", text="Working...")
        self.link_var.set("PREPARING")
        hwnd = self._game_hwnd
        live = self.live_mode.get()
        use_gemini = self.use_gemini.get() and not live
        self._write(f"> {command}")
        threading.Thread(target=self._run_command,
                         args=(command, use_gemini, hwnd, live), daemon=True).start()

    def _run_command(self, command: str, use_gemini: bool, hwnd: int, live: bool = False) -> None:
        try:
            import time
            import win32gui

            win32gui.SetForegroundWindow(hwnd)
            time.sleep(0.15)
            if win32gui.GetForegroundWindow() != hwnd:
                self._result_queue.put(("error", "Windows did not focus the game; preview stopped."))
                return
            registry = (ToolRegistry(VisionStateProvider(), executor=PyAutoGUIExecutor(), live=True)
                        if live else None)
            result = execute_command(command, registry=registry,
                                     no_llm=live or not use_gemini)
            self._result_queue.put(("result", result))
        except Exception as exc:
            self._result_queue.put(("error", f"Preview stopped safely: {type(exc).__name__}: {exc}"))

    def _poll_result(self) -> None:
        try:
            while True:
                kind, payload = self._result_queue.get_nowait()
                if kind == "result":
                    self._write(json.dumps(payload, indent=2, ensure_ascii=False))
                    status = payload.get("status") if isinstance(payload, dict) else None
                    self.link_var.set("ACTION UNVERIFIED" if status == "unverified" else
                                      "BLOCKED" if status == "rejected" else "PREVIEW DONE")
                else:
                    self._write(str(payload))
                    self.link_var.set("STOPPED SAFELY")
                self._busy = False
                label = "Deploy typed move" if self.live_mode.get() else "Preview command"
                self.send_button.configure(state="normal", text=label)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_result)

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    if __import__("sys").platform != "win32":
        raise SystemExit("The attached ClanPly panel requires Windows.")
    try:
        ClanPlyOverlay().run()
    except ImportError as exc:
        raise SystemExit("Install project dependencies first: pip install -r requirements.txt") from exc


if __name__ == "__main__":
    main()

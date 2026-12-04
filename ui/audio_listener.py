"""Non-blocking audio monitoring and command execution controller for the UI."""
from __future__ import annotations

from dataclasses import dataclass
import math
import queue
import re
import threading
import time
from typing import Any, Callable

from core.state import MockStateProvider
from core.state import VisionStateProvider
from core.executor import PyAutoGUIExecutor
from agent.tools import ToolRegistry
from main import execute_command


@dataclass(frozen=True)
class CommandOutcome:
    command: str
    status: str
    reason: str
    elapsed_ms: float
    card: str | None = None
    location: str | None = None
    plan: dict[str, Any] | None = None
    raw: dict[str, Any] | None = None


class VoiceInputController:
    """Captures real microphone amplitude via sounddevice without blocking Tkinter."""

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self._stream: Any = None
        self._listening = False
        self._lock = threading.Lock()
        self._amplitude = 0.0
        self._chunks: list[Any] = []
        self._started_at = 0.0
        self._last_voice_at = 0.0
        self._speech_detected = False
        self._whisper_model: Any = None
        self._whisper_checked = False

    @property
    def is_listening(self) -> bool:
        return self._listening

    @property
    def amplitude(self) -> float:
        with self._lock:
            return self._amplitude

    def start(self) -> tuple[bool, str]:
        if self._listening:
            return True, "already listening"
        try:
            import numpy as np
            import sounddevice as sd
        except ImportError as exc:
            return False, f"Audio dependency missing: {exc}"

        self._chunks = []
        self._started_at = time.monotonic()
        self._last_voice_at = self._started_at
        self._speech_detected = False
        with self._lock:
            self._amplitude = 0.0

        def callback(indata: Any, _frames: int, _time_info: Any, _status: Any) -> None:
            if not self._listening:
                return
            mono = indata[:, 0] if indata.ndim > 1 else indata
            rms = float(np.sqrt(np.mean(np.square(mono))))
            # Scale raw float32 mic RMS into a responsive 0..1 visual curve.
            level = min(1.0, math.sqrt(max(0.0, rms) * 18.0))
            now = time.monotonic()
            if rms > 0.015:
                self._speech_detected = True
                self._last_voice_at = now
            with self._lock:
                self._amplitude = self._amplitude * 0.35 + level * 0.65
            self._chunks.append(mono.copy())

        try:
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=1024,
                callback=callback,
            )
            self._listening = True
            self._stream.start()
            return True, "Listening..."
        except Exception as exc:
            self._listening = False
            self._stream = None
            return False, f"Mic unavailable: {type(exc).__name__}"

    def should_auto_stop(self, *, silence_sec: float = 1.4, max_sec: float = 8.0) -> bool:
        if not self._listening:
            return False
        now = time.monotonic()
        if now - self._started_at >= max_sec:
            return True
        if self._speech_detected and (now - self._last_voice_at) >= silence_sec:
            return True
        return False

    def stop_and_transcribe(self) -> tuple[str | None, str]:
        """Stop mic stream and run optional local Whisper if installed."""
        self._listening = False
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        with self._lock:
            self._amplitude = 0.0

        if not self._chunks:
            return None, "No audio captured"

        transcript = self._try_whisper_transcribe()
        if transcript:
            return transcript, "Transcribed"
        return None, "Audio captured — type or tap a command card (local Whisper not configured)"

    def _try_whisper_transcribe(self) -> str | None:
        if not self._whisper_checked:
            self._whisper_checked = True
            try:
                from faster_whisper import WhisperModel
                self._whisper_model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
            except Exception:
                self._whisper_model = None
        if self._whisper_model is None:
            return None
        try:
            import numpy as np
            audio = np.concatenate(self._chunks, axis=0).astype("float32")
            segments, _info = self._whisper_model.transcribe(audio, vad_filter=True)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            return text or None
        except Exception:
            return None

    def close(self) -> None:
        self._listening = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None


class CompanionController:
    """Executes commands and polls vision state off the Tkinter thread."""

    def __init__(self) -> None:
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._vision_busy = False
        self._last_recommendation_at = 0.0
        # Leave headroom below OpenRouter free's 20 RPM cap and let slow
        # vision responses lengthen the next interval automatically.
        self._vision_poll_delay_seconds = 3.5

    def run_command_async(
        self,
        command: str,
        *,
        use_gemini: bool,
        use_mock: bool,
        game_hwnd: int | None,
        live: bool = False,
        slot_hint: tuple[int, str, str, int] | None = None,
        parse_hint: tuple[str, str] | None = None,
    ) -> None:
        threading.Thread(
            target=self._worker_command,
            args=(command, use_gemini, use_mock, game_hwnd, live, slot_hint, parse_hint),
            daemon=True,
        ).start()

    def _worker_command(
        self,
        command: str,
        use_gemini: bool,
        use_mock: bool,
        game_hwnd: int | None,
        live: bool,
        slot_hint: tuple[int, str, str, int] | None,
        parse_hint: tuple[str, str] | None,
    ) -> None:
        started = time.perf_counter()
        try:
            registry: ToolRegistry | None = None
            if live and (use_mock or game_hwnd is None):
                raise RuntimeError("Live deploy requires a detected Clash Royale window; Mock mode is off")
            if use_mock or game_hwnd is None:
                registry = ToolRegistry(MockStateProvider())
            else:
                import win32gui
                win32gui.SetForegroundWindow(game_hwnd)
                time.sleep(0.15)
                if win32gui.GetForegroundWindow() != game_hwnd:
                    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
                    self.events.put((
                        "command_result",
                        CommandOutcome(
                            command=command,
                            status="error",
                            reason="Windows did not focus the game; stopped safely.",
                            elapsed_ms=elapsed_ms,
                            card=parse_hint[0] if parse_hint else None,
                            location=parse_hint[1] if parse_hint else None,
                        ),
                    ))
                    return
                if live:
                    registry = ToolRegistry(VisionStateProvider(),
                                            executor=PyAutoGUIExecutor(), live=True)
                elif slot_hint is not None:
                    registry = ToolRegistry(VisionStateProvider())

            if slot_hint is not None and registry is not None:
                slot, card, location, cost = slot_hint
                raw = registry.dispatch("deploy_slot", {"slot": slot, "location": location,
                                                         "expected_cost": cost,
                                                         "expected_card": card})
            else:
                raw = execute_command(command, registry=registry,
                                      no_llm=live or not use_gemini)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            outcome = self._extract_outcome(command, raw, elapsed_ms, parse_hint)
            self.events.put(("command_result", outcome))
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            self.events.put((
                "command_result",
                CommandOutcome(
                    command=command,
                    status="error",
                    reason=f"{type(exc).__name__}: {exc}",
                    elapsed_ms=elapsed_ms,
                    card=parse_hint[0] if parse_hint else None,
                    location=parse_hint[1] if parse_hint else None,
                ),
            ))

    @staticmethod
    def _extract_outcome(
        command: str,
        raw: dict[str, Any],
        elapsed_ms: float,
        parse_hint: tuple[str, str] | None,
    ) -> CommandOutcome:
        status = str(raw.get("status") or "error")
        reason = str(raw.get("reason") or "")
        card = parse_hint[0] if parse_hint else None
        location = parse_hint[1] if parse_hint else None
        plan = raw.get("plan")

        tool_results = raw.get("tool_results")
        if isinstance(tool_results, list):
            for entry in reversed(tool_results):
                if isinstance(entry, dict) and (entry.get("tool") or entry.get("name")) in {"deploy_card", "deploy_slot", "recommend_move"}:
                    args = entry.get("args") or {}
                    card = args.get("card") or card
                    location = args.get("location") or location
                    res = entry.get("result") or {}
                    status = str(res.get("status") or status)
                    reason = str(res.get("reason") or reason or raw.get("message") or "")
                    plan = res.get("plan") or plan
                    break
        if not reason and raw.get("message"):
            reason = str(raw["message"])
        return CommandOutcome(
            command=command,
            status=status,
            reason=reason or status,
            elapsed_ms=elapsed_ms,
            card=card,
            location=location,
            plan=plan if isinstance(plan, dict) else None,
            raw=raw,
        )

    def poll_vision_async(self, game_hwnd: int, callback_tag: str = "vision_snapshot") -> None:
        if self._vision_busy:
            return
        self._vision_busy = True

        def work() -> None:
            try:
                import win32gui
                win32gui.SetForegroundWindow(game_hwnd)
                time.sleep(0.15)
                if win32gui.GetForegroundWindow() != game_hwnd:
                    self.events.put((callback_tag, {"errors": ["Could not focus Clash Royale for the requested scan."],
                                                    "hand": [], "elixir": None}))
                    return
                from vision.state import get_game_state
                snap = get_game_state()
                self.events.put((callback_tag, snap))
                if (not snap.get("battle_active") or not snap.get("window_focused")
                        or snap.get("errors") or snap.get("elixir") is None
                        or snap.get("elixir_confidence", 0.0) < 0.85):
                    return
                minimum_cost = snap.get("minimum_deck_cost")
                if not isinstance(minimum_cost, int) or snap["elixir"] < minimum_cost:
                    return
                if not any(slot.get("playable") is True for slot in snap.get("hand", [])):
                    return
                now = time.monotonic()
                self._last_recommendation_at = now
                from vision.state import get_visual_report
                report = get_visual_report()
                elapsed = report.get("elapsed_seconds")
                if isinstance(elapsed, (int, float)) and elapsed > 0:
                    self._vision_poll_delay_seconds = min(30.0, max(3.5, elapsed + 0.75))
                errors = report.get("errors") or []
                rate_limit_errors = [str(error) for error in errors if "HTTP 429" in str(error)]
                if rate_limit_errors:
                    # Avoid burning the daily quota during a temporary shared-pool throttle.
                    delay = 15.0
                    retry = re.search(r"retry-after=(\d+(?:\.\d+)?)", rate_limit_errors[-1])
                    reset = re.search(r"reset-at-ms=(\d+)", rate_limit_errors[-1])
                    if retry:
                        delay = max(delay, float(retry.group(1)))
                    if reset:
                        delay = max(delay, int(reset.group(1)) / 1000 - time.time())
                    self._vision_poll_delay_seconds = max(self._vision_poll_delay_seconds, delay)
                elif errors:
                    self._vision_poll_delay_seconds = max(self._vision_poll_delay_seconds, 8.0)
                # Refresh local measurements after the remote analysis so the
                # displayed candidate is checked against a current hand/elixir frame.
                fresh = get_game_state()
                self.events.put(("vision_snapshot", fresh))
                self.events.put(("recommendation", (fresh, report)))
            except Exception as exc:
                self.events.put((callback_tag, {"errors": [str(exc)], "hand": [], "elixir": None}))
            finally:
                self._vision_busy = False

        threading.Thread(target=work, daemon=True).start()

    def vision_poll_delay_ms(self) -> int:
        """Recommended delay after one scan, derived from model latency and limits."""
        return round(self._vision_poll_delay_seconds * 1000)

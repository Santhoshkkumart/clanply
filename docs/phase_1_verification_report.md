# ClanPly Phase 1 Verification Report

**Result: NOT READY.** The merged source is present and offline tests pass, but live battle vision and real Gemini function calling could not be verified. No game input was sent.

## Gate results

| Gate | Status | Command / evidence | Findings and remaining blockers |
|---|---|---|---|
| G0 Repository/integration | PASS | `git fetch origin`; `git log -5 --oneline`; `git status --short` | Starting `main`/`origin/main`: `9b86b98` (Dev2 controller scaffold merge). Dev2 source commit `61dbc3c` includes vision baseline. GitHub open PR count: 0; integration was already on main. Existing user changes preserved: `.env.example` deletion and two untracked handoff/reference files. |
| G1 Environment/static | PASS | `.venv\Scripts\python.exe -m pip install -r requirements.txt`; `pip check`; imports; `compileall`; `git diff --check` | Python 3.11.15, all required imports succeeded, no broken requirements. Added missing `mss`, `numpy`, `opencv-python` dependencies. Ollama is not installed. `.env`, `.venv`, calibration and frame output are ignored. |
| G2 Contract/tests | PASS (offline subset) | `.venv\Scripts\python.exe -m pytest -q` (17 passed, 1.08s); `git diff --check` (0) | Fake provider/client/executor tests cover dry-run, fresh state reads, malformed/unknown tools, stale state, focus, invalid schema, elixir/card rejection, recommendation, emergency stop, and bounded Gemini turns. There is no live executor, Qwen report consumer, or between-click stop path to test. Actual deck metadata is empty. |
| G3 Capture/calibration | BLOCKED (capture PASS) | `.venv\Scripts\python.exe -m vision.debug capture`; `.venv\Scripts\python.exe -m vision.debug state` | Live capture passed twice during the session: HWND 134052, focused, viewport 620x1028 at desktop (967,1). An active battle was visually observed (timer 0:50), then the game reached its reward screen. A local profile was derived from the active frame and its geometry preview inspected; no user selection was needed. The profile does not provide a battle detector: state returned `battle_active=false` with `battle status detector is not configured`, including on the active battle. |
| G4 Cards/elixir | BLOCKED | `.venv\Scripts\python.exe -m vision.debug detect --image debug/vision/frame.png`; `.venv\Scripts\python.exe -m vision.debug live --frames 10` | Profile geometry now loads and gives four slot centers. Cards are all unknown because `config/cards.json` is empty and there are no reference templates. Live samples returned elixir 3; a later reward-screen image returned null at confidence 0.538. An earlier active battle screenshot showed elixir 1, but the detector confidence was below the 0.55 threshold. This is fail-closed but not enough labeled evidence to claim elixir accuracy. Latest frame is a reward screen. |
| G5 Qwen | BLOCKED | `ollama list`; local `/api/tags` probe | Ollama command and local service are unavailable. No Qwen request or latency measurement. |
| G6 Gemini | BLOCKED (tool call) | `.venv\Scripts\python.exe main.py --check-api` (exit 0) | Local key is non-empty (not printed). The ignored `.env` selects `gemini-3.5-flash-lite`; the actual text-only check returned `OK` in 11.59s. Earlier attempts with `gemini-3.7-flash` returned 504 then 503. Real Gemini function calling remains unverified. Offline fake-client protocol tests pass. |
| G7 Integrated command dry-run | BLOCKED | `.venv\Scripts\python.exe main.py --dry-run --command "Drop Giant in the middle" --no-llm` (exit 1) | Synthetic fixture dry-run passes and sends no input. The actual vision path rejected the live request (`command does not name exactly one known card in hand`); this is safe fail-closed behavior, not a successful deploy dry-run. No known hand cards are configured; real Gemini tool calling was not tested. |
| G8 Authorized live input | NOT RUN | — | No live adapter is implemented; no authorized practice deployment was attempted. |
| G9 Regression/release | BLOCKED | `.venv\Scripts\python.exe -m pytest -q`; `git diff --check`; `git status --short` | 17 offline tests pass; diff check passes. README and setup instructions were updated. Release remains NOT READY. The final implementation commit is recorded in the repository history. |

## Changes made during verification

- Added the missing vision dependencies to `requirements.txt` and created the ignored Python 3.11 `.venv`.
- Added a bounded manual Gemini function-calling path, `--check-api`, and reusable `execute_command(text)`; expanded the tool declarations to include `get_visual_report`.
- Strengthened snapshot/deployment validation and added controller tests. Fixed a missing `tool_results` response field found by a failing test, then reran the targeted and full suites successfully.
- Updated capture to use `mss.MSS()`, reject unfocused and center-occluded captures, and corrected the PyWin32 `GA_ROOT` constant. An unfocused accidental capture was removed; no screenshot was sent to Gemini.
- Set the local `.env` model to `gemini-3.5-flash-lite`; its text-only API check returned `OK`. The key is present but never printed.

Google's current [Gemini API pricing page](https://ai.google.dev/gemini-api/docs/pricing) lists `gemini-3.5-flash-lite` with free input/output. A text-only API request succeeded, but project billing tier and function-calling access were not separately checked. The local ignored `.env` selects that model.

## Evidence and limitations

Sanitized command log: `debug/phase1_final/tests.txt` (local, ignored). Live screenshot: `debug/vision/frame.png` (local, ignored; latest frame is the reward screen; an earlier active battle frame and the calibration preview were visually inspected). Local calibration: `config/calibration.json` (ignored, derived from an actual battle frame; geometry preview `debug/vision/calibrated.png`). No model key or `.env` contents are included in the report.

The current `vision.state` implementation deliberately keeps `battle_active` false. The actual eight-card deck, card templates, battle detector, real Gemini function call, Qwen service, and physical-input adapter remain incomplete. The local calibration profile supplies candidate viewport regions/targets but still needs validation against repeated live frames and a selected deck. Organizer permission for hybrid cloud reasoning was not established here. See the log for exact outputs, including the earlier 503/504 attempts and the later successful text-only API check.

**Recommendation:** Do not begin Phase 2 yet. First open an authorized practice battle in the foreground, validate the viewport, and provide the actual eight-card deck/templates; then rerun capture, recognition, Gemini function calling and integrated dry-run gates. Keep real clicks disabled until the game setup is explicitly authorized and live safeguards exist.

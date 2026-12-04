# ClanPly

ClanPly is a Windows companion prototype for Clash Royale. Phase 1 is limited to typed commands, vision snapshots, validation, and dry-run planning. Physical game input is not implemented.

## Local setup

Use Python 3.11 and install the repository dependencies:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create an ignored `.env` file at the repository root with `GEMINI_API_KEY` and `GEMINI_MODEL`. The local model setting is `gemini-3.5-flash-lite`; free-tier access and quotas depend on the Google AI Studio project. Never commit `.env`.

## Attached overlay prototype

Start the small always-on-top panel with:

```powershell
.\.venv\Scripts\python.exe -m ui.overlay
```

The dark portrait panel docks on the right of Clash Royale and matches its portrait viewport. A Windows location-change hook keeps it attached as the game moves or resizes, with a slower scan as fallback. If the fullscreen host is landscape-sized, the panel uses the right-side letterbox area and stays inside the monitor rather than being placed off-screen. Its Preview button uses the existing command path; Gemini is optional and unchecked by default. The executor is still dry-run only, so the panel cannot send game input. A preview also requires the game window to remain foreground for vision validation.

## Verified dry-run commands

Run a deterministic synthetic-state dry-run without network access:

```powershell
.\.venv\Scripts\python.exe main.py --mock --dry-run --command "Valkyrie middle" --no-llm
```

Check Gemini connectivity with one small request:

```powershell
.\.venv\Scripts\python.exe main.py --check-api
```

The vision diagnostics are available as `python -m vision.debug --help`. Capture requires the game window to be foreground and unobscured. Calibration and recognition require an actual local `config/calibration.json`, the player's eight-card deck in `config/cards.json`, and local templates in `assets/cards/`.

## Current verification limits

- Synthetic-state unit tests pass, but live card/elixir recognition has not been validated. The current state provider always reports `battle_active: false` until a battle detector is implemented.
- The local deck metadata is empty and no calibration profile or card templates are configured.
- The configured `gemini-3.5-flash-lite` passed a text-only API check; real Gemini function calling remains unverified.
- Ollama/Qwen is unavailable in this environment.
- The executor is dry-run only. No mouse input is sent, and authorized live deployment has not been tested.

Do not treat mock results as live game compatibility or verified Phase 1 readiness. See [the verification report](docs/phase_1_verification_report.md) for gate results.

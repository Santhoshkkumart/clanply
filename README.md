<div align="center">

<img src="docs/assets/clanply-readme-hero.png" alt="Original ClanPly concept art showing a player and an AI-assisted game companion" width="100%">

# ClanPly

### See the match. Choose a move. Put it into play.

**A Windows companion for Clash Royale that turns a live match into a clear, player-controlled move recommendation.**

[![Platform](https://img.shields.io/badge/platform-Windows-1f6feb?style=flat-square)](#requirements)
[![Python](https://img.shields.io/badge/python-3.11-3776ab?style=flat-square&logo=python&logoColor=white)](#requirements)
[![Stage](https://img.shields.io/badge/stage-working%20prototype-8b5cf6?style=flat-square)](#what-works-today)
[![Tests](https://img.shields.io/badge/tests-62%20passing-22c55e?style=flat-square)](#verification-snapshot)

<img src="assets/ui/emblems/crown_shield.png" alt="ClanPly crown shield emblem" width="92">

</div>

> The banner above is original concept artwork. ClanPly is an independent prototype and is not affiliated with Supercell.

## What is ClanPly?

ClanPly is an accessibility-focused game companion. One OpenRouter request reads a Clash Royale screenshot and suggests a move. Local code checks the suggestion against fresh game state before presenting it in the command deck. The player chooses whether to preview or deploy.

The prototype is built around a simple boundary: AI may interpret and recommend; local code validates the card, elixir, target, freshness, and game focus before any live input.

<p align="center">
  <img src="assets/ui/cards/giant.png" alt="ClanPly Giant card artwork" height="132">
  &nbsp;&nbsp;&nbsp;
  <img src="assets/ui/cards/fireball.png" alt="ClanPly Fireball card artwork" height="132">
  &nbsp;&nbsp;&nbsp;
  <img src="assets/ui/cards/arrows.png" alt="ClanPly Arrows card artwork" height="132">
</p>

## How a move gets made

```mermaid
flowchart LR
    A[Press Get Ready] --> B[Capture game window]
    B --> C[Local battle, hand and elixir checks]
    B --> Q[OpenRouter reads and recommends]
    C --> E[Check suggestion against current state]
    Q --> E
    E --> F[Recommended Move card]
    F --> G[Preview Move]
    F --> H[Deploy Move with Live enabled]
    H --> I[Validate again, then click card and target]
```

After **Get Ready**, the first scan starts immediately. Follow-up scans wait at least 3.5 seconds and then adapt to the previous model latency; requests never overlap. A 429 response honors OpenRouter's retry/reset headers when available. The original image timestamp is retained; suggestions older than eight seconds cannot be deployed.

## Which mode should I use?

| Control | What it does | Use it when |
| --- | --- | --- |
| **Get Ready** | Starts match reads and move recommendations. Changes to **Stop Updates** while running. | You have opened a match and want a recommended move. |
| **Preview Move** | Runs the checks and shows the planned card and target. Sends no game clicks. | First, to confirm the command and coordinates. |
| **Live Deploy** | Arms the live two-click path. **Deploy Move** then selects the card and target in the game. | Only when the visible recommendation and game state are correct. |
| **Mock** | Uses synthetic state and never reads or controls the live match. | Offline UI and command testing. Turn it off for a real match. |
| **Typed AI** | Uses Gemini to interpret free-form typed commands. It is separate from OpenRouter battle recommendations. | Optional typed commands; Live mode disables this switch. |

**To make the recommended move:** open Clash Royale, press **Get Ready**, wait for a recommendation, enable **Live Deploy**, then press **Deploy Move**. The recommended card itself can also be clicked. With Live off, both paths remain previews.

The microphone uses local Faster Whisper transcription. Tap the mic and say “Get ready for battle” to start the same scan flow. The mic is disabled while Live Deploy is armed; use the on-screen buttons and typed commands in that mode.

## What works today

- A Windows overlay that docks beside the Clash Royale window and displays a crown-shield app icon.
- On-demand match scanning, with a response-aware refresh loop that the player can stop.
- A single OpenRouter image-analysis and move-recommendation request per eligible scan.
- A recommendation card filtered against local battle, focus, elixir, hand-slot, affordability, and target checks.
- A dedicated Preview/Deploy button, typed commands, and local microphone transcription.
- A dry-run executor and an explicitly armed live executor. Live input rechecks state and focus, then clicks the selected hand slot and target once.
- Tests for recommendation filtering, command validation, UI controls, and simulated live-click behavior.

## Setup

### Requirements

- Windows 10 or 11
- Python 3.11
- Clash Royale running in a visible Google Play Games window for live vision
- OpenRouter API key and vision model for image recognition
- Optional Gemini API key and model for typed AI commands

OpenRouter's `:free` models currently allow 20 requests per minute and 50 per day on a free account. The daily allowance increases to 1,000 after at least $10 in credits has been purchased; the per-minute cap stays 20. ClanPly spaces eligible battle requests by at least 3.5 seconds and backs off on rate-limit responses. A model's actual response latency varies by model, provider load, image size, and fallback routing; this project measures it per request instead of promising a fixed response time.

For a new installation, run `.\setup.ps1`. It installs the tested Windows/Python 3.11
dependency versions and preserves any existing `.env`. To install manually:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

Create a local `.env` from the example and configure OpenRouter. Gemini is optional for typed AI commands:

```powershell
Copy-Item .env.example .env
```

```dotenv
VISION_PROVIDER=openrouter
OPENROUTER_API_KEY=your_key
OPENROUTER_MODEL=nvidia/nemotron-3.5-super-vl:free
# Optional typed AI commands:
GEMINI_API_KEY=your_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

Keep `.env` private and out of Git.

## Run the overlay

```powershell
.\run.ps1
```

The launcher uses the project directory even when called from another folder.
`python -m ui.overlay` still works from the repository root. The UI resolves the
installed interpreter's Tcl/Tk location automatically when no custom location is set.

1. Open Clash Royale. The overlay should show **Game Connected**.
2. Keep **Mock** off and press **Get Ready**.
3. Wait for a recommended move to appear. The app will refresh while updates are active.
4. Press **Preview Move** to inspect the plan.
5. To send it, turn on **Live Deploy** and press **Deploy Move**.

Live input is deliberately separate from preview. A rejected move includes the failed validation reason; a sent move is reported as unverified until the player checks the game result.

## Developer checks

Check installation and initialize a hidden test window without sending game input
or contacting an AI provider:

```powershell
.\.venv\Scripts\python.exe -m doctor --gui
```

Warnings identify missing calibration, card templates, or OpenRouter configuration.
Mock mode can run without those resources. UI tests require access to the Windows
desktop and Tcl/Tk files; a restricted sandbox can block them.

For live reading, focus an active training match and run the guided calibration:

```powershell
.\.venv\Scripts\python.exe -m vision.debug calibrate
```

Select the four hand cards, the complete elixir bar, arena bounds, and seven target
points. Escape cancels. Invalid profiles are rejected before saving; the example
profile is a fixture and cannot authorize live input.

When a card lacks a local recognition template, save a calibrated game capture,
visually check its identity, then label its slot explicitly. For example, **only if
Giant is actually visible in slot 1**:

```powershell
.\.venv\Scripts\python.exe -m vision.debug capture
.\.venv\Scripts\python.exe -m vision.debug template --image debug/vision/frame.png --slot 1 --card Giant
```

Existing templates require `--replace` to overwrite. Templates remain local and
must be actual game crops, not decorative UI artwork. A model suggestion can
still be previewed without a template; live deployment requires a confidently
recognized current card and cost. Mock state can never authorize live input.

Check Gemini connectivity:

```powershell
.\.venv\Scripts\python.exe -m main --check-api
```

Run the test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run both stages on a saved game image and optionally save the JSON report:

```powershell
.\.venv\Scripts\python.exe -m vision.debug pipeline --image debug/vision/frame.png --output debug/vision/battle-report.json
```

OpenRouter receives the screenshot and returns both structured observations and a move suggestion. Local code validates the suggestion; the model has no deployment tools. Saved reports are optional diagnostics, not live authorization.

For an optional standalone Gemini diagnostic (not used by battle recommendations), send a saved observation/report JSON:

```powershell
.\.venv\Scripts\python.exe -m vision.debug plan-json --input debug/vision/battle-report.json
```

For Qwen-assisted calibration:

```powershell
.\.venv\Scripts\python.exe -m vision.debug qwen-calibrate --image debug/vision/frame.png
```

This writes a geometrically validated draft and labeled PNG under `debug/vision/`.
It does not modify `config/calibration.json`. Inspect every outlined card, elixir bar,
arena boundary and target. Correct any errors, remove `review_required` only after
review, and copy the reviewed profile to `config/calibration.json`. The runtime
refuses an unreviewed draft. Manual `vision.debug calibrate` remains available.

The `openrouter` debug command directly tests OpenRouter vision and recommendation output.

## Verification snapshot

- **Automated tests:** 62 passing with Windows desktop access, including UI startup,
  unknown-card rejection, shared coordinate checks, mock/live isolation, recommendation
  consumption, and non-finite timestamp rejection.
- **OpenRouter recommendation:** `nvidia/nemotron-3.5-super-vl:free` returned a structured hand and move recommendation in a live diagnostic scan.
- **Live match deployment:** not yet verified in this repair session. Simulated executor
  tests verify the card-then-target click sequence; hardware and game timing still need
  a live check. The API connectivity measurements above are historical, not rerun results.

Saved-frame evaluation is available with `python -m vision.replay <manifest.json>`.
The manifest contains `cases`, each with an image path relative to the manifest and
expected `hand` (four names or nulls), `elixir`, and/or `battle_active` fields.
It prints exact field matches and returns a nonzero exit code for mismatches.
Three existing local screenshots matched all three hand arrays, but the elixir
heuristic undercounted by one in each frame and battle detection rejected the frame
with a temporarily empty card slot. Only 5 of 9 exact fields matched. These samples
may overlap template sources; this is a smoke check, not an independent accuracy score.

## Current limits

The Windows input adapter now moves to each target, allows 50 ms for the pointer to settle, holds the left button for 100 ms, then releases it. This avoids an instantaneous press/release; it remains a compatibility improvement awaiting live-match verification. Typing the exact displayed recommendation preserves its card identity and cost for validation.

Similar projects such as [clash-royale-ai-bot](https://github.com/Duncan-17/clash-royale-ai-bot) use ADB taps with an Android emulator. That approach requires an accessible ADB device and a separate device-coordinate calibration. ClanPly currently uses the Windows input path with the documented [PyAutoGUI press/release API](https://pyautogui.readthedocs.io/en/latest/mouse.html).

- Card templates and local card identity recognition need more real match samples. The recommendation therefore checks model-recognized hand slots against the local playable-slot and elixir measurements.
- Playable-card and battle detection use image heuristics and may reject a valid move or fail to recognize one.
- OpenRouter can be rate-limited or slow. The adaptive schedule spaces requests according to measured model latency and rate-limit hints; the freshness check still rejects stale results. Model confidence is not a calibrated probability.
- The free tier's 20 RPM / 50 daily request caps limit how frequently and how long a match can be analyzed. Failed requests may count toward the daily cap.
- Live clicks depend on game focus, window geometry, calibration, elixir reading, and the selected hand slot. The player must verify the result.
- Speech is push-to-talk; a hands-free wake word is not implemented.

## Future implementations

1. **Improve card recognition:** collect consented gameplay samples, build per-card templates, and measure confidence across card rotations and visual effects.
2. **Calibrate more reliably:** add a guided calibration screen for hand slots, elixir, arena targets, DPI scaling, and different game window sizes.
3. **Read elixir and playability better:** replace color-only heuristics with tests across disabled cards, animations, overlays, and changing elixir levels.
4. **Make recommendations more useful:** combine visible enemy threats, card cycle, elixir advantage, and lane state, while showing a short reason and confidence.
5. **Reduce latency and API use:** resize frames, avoid redundant analysis when the board has not changed, measure per-stage timing, and handle free-model rate limits gracefully.
6. **Add safer hands-free controls:** optional wake-word support, explicit confirmation phrases, cancel/stop command, and voice status announcements.
7. **Validate live input:** test supported resolutions and window layouts, record failure reasons, and add a training-mode-only deployment checklist before broader use.

## Project structure

```text
agent/       Gemini client and registered tools
config/      Deck and screen calibration
core/        State validation and dry-run/live executors
vision/      Capture, local detectors, Qwen extraction and calibration drafts
ui/          Overlay, command deck, voice input, recommendations
tests/       Offline validation and simulated UI/input tests
docs/        Original concept art and project notes
```

## Hackathon summary

**ClanPly explores an accessibility layer for a fast real-time game:** the player asks for help, AI reads the scene, local code checks the move, and the player stays in control of whether it is sent. The prototype makes the route from vision to validated input visible, testable, and ready for measured improvement.

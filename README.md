<div align="center">

<img src="docs/assets/clanply-readme-hero.png" alt="Original concept artwork for a desktop game companion that reads a fantasy arena and supports player commands" width="100%">

# ClanPly

### From voice command to validated Clash Royale action.

**A hands-free game companion built to understand the board, check the move, and act with the player’s intent.**

[![Platform](https://img.shields.io/badge/platform-Windows-1f6feb?style=flat-square)](#requirements)
[![Language](https://img.shields.io/badge/python-3.11-3776ab?style=flat-square&logo=python&logoColor=white)](#requirements)
[![Project stage](https://img.shields.io/badge/hackathon-prototype-8b5cf6?style=flat-square)](#what-works-today)
[![Execution](https://img.shields.io/badge/game%20input-experimental%20opt--in-f4c779?style=flat-square)](#current-limits)

</div>

> **The banner is original concept artwork, not a screenshot or official Clash Royale art.**

ClanPly is an accessibility-focused companion for Clash Royale on Windows. The goal is simple: let a player say what they want to do, have AI interpret the request in the context of the match, validate the card and placement, and carry out the action safely.

The current build is the **Phase 1 foundation**: typed commands, game-window capture, AI integrations, validation, dry-run plans, and an explicitly armed experimental mouse path. Voice capture is still planned.

## Why ClanPly

Fast strategy games ask players to split attention between the battlefield, card rotation, elixir, and precise input. ClanPly is designed to reduce that interaction burden:

- **Speak naturally:** “Play Valkyrie in the middle.” *(Voice input is planned; typed commands are available now.)*
- **Understand the match:** combine exact visual measurements with AI scene descriptions.
- **Validate before acting:** confirm the requested card, elixir, focus, state freshness, and named placement.
- **Keep the player in control:** recommendations and actions pass through an explicit host-side tool registry and safety checks.

## The intended flow

```mermaid
flowchart LR
    V[Player speaks · planned] --> STT[Speech recognition · planned]
    T[Typed command · available] --> I[Intent and tool selection]
    STT --> I
    G[Visible game window] --> C[Window capture]
    C --> CV[OpenCV measurements]
    C -. on demand .-> VL[OpenRouter visual report]
    CV --> S[Game snapshot]
    S --> I
    VL --> I
    I --> H[Host validation]
    H --> P[Dry-run plan · default]
    P -. explicit live toggle .-> X[Two-click input with focus checks]
    X --> G
```

**Model responsibilities stay separate.** OpenCV is intended to provide precise card, elixir, and coordinate measurements. OpenRouter describes visible troops and the scene when requested. Gemini interprets the command and selects from ClanPly’s registered tools. Python validates requests and owns the execution boundary. No model can send arbitrary code or raw mouse coordinates.

## What works today

| Capability | Current state |
| --- | --- |
| Typed command entry | Implemented |
| Gemini command and tool-calling path | Implemented; real function-calling behavior still needs live verification |
| OpenRouter screenshot scene report | Implemented on demand; image is sent to the hosted model |
| Windows game-window capture | Implemented; requires a visible, focused, unobscured window |
| Card-template and elixir detection | Template path exists; deck screenshot is available, but card identity templates are not generated |
| Battle-state detection | Local timer and hand-row heuristic; checked against saved match and matchmaking captures |
| Deployment validation and mock dry run | Implemented |
| Physical mouse input | Experimental opt-in; sends hand-slot then target clicks with focus checks |
| Microphone and speech-to-text | Planned |

Live input has not been exercised in a match. The default remains preview-only, and live execution only accepts deterministic typed commands.

## See the prototype

### 1. Set up Python

Use Python 3.11 and install the dependencies:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configure hosted models (optional)

Copy the example file and add the keys locally:

```powershell
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` and `GEMINI_MODEL` for command interpretation. Set `OPENROUTER_API_KEY` to enable screenshot reports; the default is `nvidia/nemotron-3.5-super-vl:free`. Never commit `.env`.

### 3. Run a deterministic dry run

This uses synthetic state and does not require a game window or network access:

```powershell
.\.venv\Scripts\python.exe main.py --mock --dry-run --command "Valkyrie middle" --no-llm
```

### 4. Check Gemini connectivity

```powershell
.\.venv\Scripts\python.exe main.py --check-api
```

This is a small text check. It does not verify Gemini function calling or live gameplay compatibility.

### 5. Try the optional visual report

```powershell
.\.venv\Scripts\python.exe -m vision.debug openrouter --image path\to\screenshot.png
```

This sends the selected image to OpenRouter. The free Nemotron endpoint may log requests; use non-sensitive screenshots and review its [data-use notice](https://openrouter.ai/nvidia/nemotron-3.5-super-vl:free).

The attached overlay preview is available with:

```powershell
.\.venv\Scripts\python.exe -m ui.overlay
```

For a player-selected hand slot, type a command such as `play slot 2 at left bridge`. Leave **Live deploy** off to preview. Turn it on only when the game is focused and the selected card is visibly playable. ClanPly checks the battle HUD, elixir reading, hand-slot appearance, target, state freshness, and focus before clicking. Uncertain checks reject the command. The visual model does not choose or verify the card name in this slot-based path.

## Safety by design

- Commands resolve to registered tools such as `get_game_state`, `deploy_card`, and `deploy_slot`; arbitrary code execution is not exposed.
- Deployment validation rejects stale state, inactive or unfocused windows, uncertain elixir or slot playability, insufficient known elixir, and invalid targets.
- State age is limited to 0.5 seconds at the validation boundary.
- Dry run is the default. Live mouse input requires the overlay's explicit **Live deploy** toggle or the CLI's `--live --no-llm` flags.
- API failures do not trigger automatic deployment retries.

## Current limits and next milestones

The battle detector is a local UI heuristic, not a trained classifier. The card-deck screenshot does not contain individual templates, so slot-based commands rely on the player's explicit slot choice and a conservative playable-card appearance check. Live input is experimental and has only been tested with simulated clicks; it has not been verified against a live match. Voice recognition and AI-selected moves are not implemented.

The next milestones are:

1. Generate and validate separate card templates from the player's deck.
2. Verify battle detection, elixir, and playable-card checks across live match states and non-match screens.
3. Verify the experimental click path in a controlled live match before relying on it.
4. Add microphone capture and speech transcription, keeping the same typed-command validation path.
5. Only then evaluate a separately armed live-input adapter in an authorized test environment.

## Project map

```text
agent/       Gemini client and registered model tools
config/      Card metadata and configuration
core/        Snapshot contract, deployment validation, dry-run executor
vision/      Window capture, calibration, OpenCV detectors, OpenRouter reports
ui/          Windows attached preview overlay
tests/       Offline tests and synthetic fixtures
main.py      Typed-command CLI
docs/        Design notes and verification report
```

## Hackathon pitch

ClanPly explores a practical accessibility layer for real-time games: **natural language in, context-checked action out**. Its differentiator is the boundary between AI intent and actual input—models interpret, local vision measures, and host code validates. The current prototype makes that boundary visible and testable before voice and live execution are added.

No demo can guarantee a shortlist or win. ClanPly aims to make the problem, architecture, prototype status, and next steps easy for judges to evaluate.

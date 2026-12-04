<div align="center">

<img src="docs/assets/clanply-readme-hero.png" alt="Original concept artwork for a desktop game companion that reads a fantasy arena and supports player commands" width="100%">

# ClanPly

### From voice command to validated Clash Royale action.

**A hands-free game companion built to understand the board, check the move, and act with the player’s intent.**

[![Platform](https://img.shields.io/badge/platform-Windows-1f6feb?style=flat-square)](#requirements)
[![Language](https://img.shields.io/badge/python-3.11-3776ab?style=flat-square&logo=python&logoColor=white)](#requirements)
[![Project stage](https://img.shields.io/badge/hackathon-prototype-8b5cf6?style=flat-square)](#what-works-today)
[![Execution](https://img.shields.io/badge/game%20input-dry--run%20only-f4c779?style=flat-square)](#current-limits)

</div>

> **The banner is original concept artwork, not a screenshot or official Clash Royale art.**

ClanPly is an accessibility-focused companion for Clash Royale on Windows. The goal is simple: let a player say what they want to do, have AI interpret the request in the context of the match, validate the card and placement, and carry out the action safely.

The current build is the **Phase 1 foundation**: typed commands, game-window capture, AI integrations, validation, and dry-run plans. Voice capture and real game input are planned; they are not claimed as working features today.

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
    H --> P[Dry-run action plan · current]
    P -. future live adapter .-> G
```

**Model responsibilities stay separate.** OpenCV is intended to provide precise card, elixir, and coordinate measurements. OpenRouter describes visible troops and the scene when requested. Gemini interprets the command and selects from ClanPly’s registered tools. Python validates requests and owns the execution boundary. No model can send arbitrary code or raw mouse coordinates.

## What works today

| Capability | Current state |
| --- | --- |
| Typed command entry | Implemented |
| Gemini command and tool-calling path | Implemented; real function-calling behavior still needs live verification |
| OpenRouter screenshot scene report | Implemented on demand; image is sent to the hosted model |
| Windows game-window capture | Implemented; requires a visible, focused, unobscured window |
| Card-template and elixir detection | Code exists; actual deck, templates, and calibration are not configured |
| Battle-state detection | Not implemented; snapshots currently keep `battle_active` false |
| Deployment validation and mock dry run | Implemented |
| Physical mouse input | Not implemented; no game clicks are sent |
| Microphone and speech-to-text | Planned |

This status is deliberate: the prototype demonstrates the command, perception, and safety architecture without pretending that mock data or a model description proves live-game readiness.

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

## Safety by design

- Commands resolve to registered tools such as `get_game_state` and `deploy_card`; arbitrary code execution is not exposed.
- Deployment validation rejects stale state, inactive or unfocused windows, uncertain cards or elixir, insufficient elixir, and invalid targets.
- State age is limited to 0.5 seconds at the validation boundary.
- Dry run is the only execution mode currently available. The executor returns a coordinate plan and sends no clicks.
- API failures do not trigger automatic deployment retries.

## Current limits and next milestones

The live vision path is not yet actionable: `battle_active` is hardcoded false until a battle detector is built. The actual eight-card deck, local card templates, and machine-specific calibration are also missing. As a result, a real-game deployment is rejected by design.

The next milestones are:

1. Add the actual deck and calibrate the viewport, card slots, elixir bar, arena, and named targets.
2. Implement and validate battle detection against real match and non-match screens.
3. Verify card and elixir recognition across varied frames, including dimmed cards and animations.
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

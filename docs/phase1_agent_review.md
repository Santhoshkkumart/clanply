# Phase 1 Agent & Controller Review (Dev 2)

**Scope:** Non-invasive review of the current Phase 1 scaffold (`core/state.py`, `core/validator.py`, `core/executor.py`, `agent/tools.py`, `main.py`, `.env.example`, `.gitignore`) against the shared blueprint (`Refer_this.md`) and Phase 1 Dev 2 contract (`phase_1_dev2.md`).
**Status:** Review notes only; no production code, contract, or config files were modified.

---

## 1. Shared Contract (`core/state.py` & `core/validator.py`)

### What works well
- `MockStateProvider` matches the shared snapshot fields (`frame_id`, `captured_at`, `battle_active`, `window_focused`, `window_handle`, `viewport`, `elixir`, `elixir_confidence`, `hand` with 4 slots, `positions` with all 7 named landmarks, `errors`).
- `validate_deployment()` fails closed on `emergency_stop`, inactive battle, missing/invalid viewport, missing/negative/stale `captured_at` (`> 0.5s`), low-confidence/null elixir, low-confidence/null hand slot, insufficient elixir, unknown location, and out-of-viewport targets.

### Gaps & proposed fixes (for Codex)
1. **`MockStateProvider` timestamp goes stale after 0.5 s:**
   `MockStateProvider.__init__` sets `"captured_at": time.monotonic()` once at construction time. If a `MockStateProvider` instance outlives `0.5s` (e.g., while waiting on a Gemini API call in `--mock --dry-run`), `validate_deployment()` will reject it as stale.
   *Proposed fix:* Refresh `captured_at` inside `MockStateProvider.get_game_state()` when mocking live ticks (while keeping an optional frozen-timestamp flag for explicit stale-state unit tests).
2. **`get_visual_report()` missing from `StateProvider` and `TOOLS`:**
   The shared contract defines `vision.state.get_visual_report() -> dict` for strategic queries. `StateProvider` and `ToolRegistry` only define `get_game_state()` so far.
   *Proposed fix:* Add optional `get_visual_report()` to `StateProvider` / `ToolRegistry` (returning empty observations + error when unavailable) and ensure direct commands do not call it.
3. **`validate_snapshot()` checks are incomplete:**
   `validate_snapshot()` verifies top-level keys, positive `viewport.width/height`, and `len(hand) == 4`, but does not validate `viewport.left/top` integers, `window_handle`, `elixir_confidence`, individual hand slot fields (`slot`, `name`, `cost`, `center`, `confidence`), or `positions` coordinate shapes.
   *Proposed fix:* Validate `slot["center"]` (2-element int coords within viewport) and `viewport["left"]/["top"]` before `DryRunExecutor.deploy()` indexes them, so malformed provider frames return `rejected` rather than raising `KeyError`/`TypeError`.
4. **Card aliases and troop/spell placement rules:**
   `validate_deployment()` currently matches only `s.get("name").casefold() == card.casefold()` and checks viewport bounds, without `config/cards.json` alias mapping or troop-vs-spell placement constraints.
   *Proposed fix:* Add `config/cards.json` alias resolution and landmark legality check once Dev 1 finalizes the deck and calibration rules.

---

## 2. Safe Tool Dispatch (`agent/tools.py`, `core/executor.py`, `main.py`)

### What works well
- `ToolRegistry` dispatches strictly from an explicit `dispatch_map` allowlist (`get_game_state`, `deploy_card`, `wait`, `recommend_move`), exposing no shell, file, or arbitrary Python execution.
- `DryRunExecutor` defaults to `live=False`, returns desktop-translated coordinates without clicking, and refuses live execution when no live adapter is configured.
- `recommend_move` is cleanly isolated from `deploy_card` and `DryRunExecutor`.

### Gaps & proposed fixes (for Codex)
1. **Emergency stop & per-command caps are not wired into `ToolRegistry`:**
   `validate_deployment()` accepts `emergency_stop`, but `ToolRegistry.deploy_card()` never passes it, and `ToolRegistry` does not enforce the Phase 1 cap of **2 deployments per typed command** (nor does an agent loop yet enforce the **4-turn cap**).
   *Proposed fix:* Inject a thread-safe `emergency_stop` check (e.g. `threading.Event` / callback) into `ToolRegistry` and `DryRunExecutor`, track deployment count per command invocation, and clear pending sequential actions immediately on stop or failure.
2. **Incomplete argument validation in `ToolRegistry.dispatch()`:**
   - Passing a non-`dict` `args` raises `TypeError` on `fn(**args)` outside the `try` block.
   - Passing non-string `card` (e.g. `123`) causes `AttributeError: 'int' object has no attribute 'casefold'` inside `validate_deployment()` instead of a clean `rejected`.
   - Passing `wait(milliseconds=True)` succeeds because `bool` subclasses `int` in Python (`0 <= True <= 5000`).
   *Proposed fix:* Validate `isinstance(args, dict)`, `isinstance(card, str)` / `isinstance(location, str)` (and non-empty), and `type(milliseconds) is int` inside `dispatch()` / tool methods.
3. **Live execution click-path & verification:**
   When Codex implements the live PyAutoGUI adapter, it must re-check focus and `emergency_stop` **between** the card-slot click and the target click, keep `pyautogui.FAILSAFE = True`, verify card cycling / elixir drop on fresh post-action frames (returning `unverified` if uncertain), and **never** automatically retry an `unverified` or timed-out deployment.
4. **Diagnostic regex bug in `main.py`:**
   `direct_command()` uses `([a-z_]+)` for the location, which stops at spaces (e.g. `"Drop Valkyrie on right bridge"` captures `"right"` instead of `"right bridge"`), even though line 17 attempts `.replace(" ", "_")`.
   *Proposed fix:* Match multi-word locations such as `([a-z_ ]+)` (trimmed) or split after the preposition in the diagnostic parser.

---

## 3. CLI Focus Problem (`main.py`, `core/validator.py`)

- **Problem:** Running `python main.py --live --command "..."` from PowerShell or Windows Terminal leaves foreground focus on the terminal, so Clash Royale (`Google Play Games`) has `window_focused == False`. Clicking immediately would either fail validation or click the wrong window.
- **Current state:** `main.py` currently blocks non-`--mock --dry-run` invocations, and `validate_deployment()` only checks `window_focused` when `live=True`.
- **Proposed fixes for Codex:**
  1. Keep `--dry-run` default and non-blocking when unfocused, but explicitly flag in the dry-run output that live execution would be rejected while unfocused.
  2. For `--live`, implement an explicit arming countdown (e.g. 3â€“5 seconds) prompting the human to focus the game windowâ€”**never** call `SetForegroundWindow` or silently steal focus.
  3. Re-capture fresh state **after** the countdown finishes and verify `window_focused == True`, matching `window_handle`, `battle_active == True`, and `age <= 0.5s` before dispatching any click.
  4. Register an independent local emergency-stop mechanism (e.g. `Esc` hotkey or dedicated stop event) usable while the terminal is unfocused, and abort immediately if focus is lost between clicks.

---

## 4. `.env` Handling & API Failure Behavior (`.env.example`, `.gitignore`)

- **Current state:** `.env` is ignored in `.gitignore`, and `.env.example` contains empty `GEMINI_API_KEY=` and `GEMINI_MODEL=` placeholders with no secrets committed.
- **Proposed fixes for Codex (Gemini integration & `--check-api`):**
  1. Load `.env` via `python-dotenv` (`load_dotenv()`), validate that both `GEMINI_API_KEY` and `GEMINI_MODEL` are non-empty before making API calls, and fail with a sanitized `error` status if missing.
  2. Redact secrets from all logs, tracebacks, and `--check-api` output (log only model name, elapsed ms, and sanitized statusâ€”never headers, URLs with keys, or raw env values).
  3. Never hard-code an unverified free-tier model ID as guaranteed; keep it configurable in `.env`.
  4. Handle request timeouts and HTTP `429` / quota errors by returning `status: "error"` with zero physical clicks and **no automatic deployment retry**. Keep any `--no-llm` deterministic fallback explicitly labeled as diagnostic, never reported as Gemini success.
  5. Consider adding `debug/vision/*` (with `.gitkeep` exception) to `.gitignore` when aligning with Dev 1 so local frames are never committed accidentally.

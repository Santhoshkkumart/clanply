# Phase 1 Vision Contract & Calibration Review

**Scope:** Secondary review of the shared Phase 1 vision snapshot contract (`vision.state.get_game_state()`, `vision.state.get_visual_report()`), calibration schema, and fixture expectations.  
**Fixture file:** [vision_state_cases.json](file:///C:/Users/Santhosh/desktop/clanply/tests/fixtures/vision_state_cases.json) (all values are synthetic fixtures, not live game captures).  
**Local screenshot availability:** No local `debug/vision/` screenshots or `config/calibration.json` were present during this review; observations below are from inspecting the contract and current `vision/` modules read-only.

---

## 1. Fixture Scenarios & Expected Results

All five scenarios in `tests/fixtures/vision_state_cases.json` follow the shared snapshot schema (`frame_id`, `captured_at`, `battle_active`, `window_focused`, `window_handle`, `viewport`, `elixir`, `elixir_confidence`, `hand`, `positions`, `errors`).

| Case | Synthetic Condition | Expected Snapshot State | Expected Controller / Consumer Result |
|---|---|---|---|
| `valid_example` | Focused 9:16 client (`720x1280`), 4 matched cards, elixir `7` (`0.94`), age `0.12s` | `battle_active=true`, `errors=[]`, 4 non-null slots, 7 named targets | **Executable**: resolve requested card slot & target, add current `viewport.left`/`top` at execution |
| `unknown_card` | Slot 2 confidence `0.42` below threshold / margin | Slot 2 keeps `slot=2` and `center`, sets `name=null`, `cost=null`; other slots valid | **Partial**: allow moves for confirmed slots (`1, 3, 4`); **reject** moves requesting an unconfirmed/absent card |
| `low_confidence_elixir` | `elixir_confidence=0.38` (`< 0.55` gate in `vision/state.py`) | `elixir=null` (never `0`), `battle_active=true` | **Rejected**: refuse deployment because spendable elixir cannot be verified |
| `wrong_viewport` | Landscape/letterboxed client `1280x720` (`1.778` vs `0.5625`) | Fails closed: `battle_active=false`, `elixir=null`, all 4 slots null, `positions={}`, non-empty `errors` | **Rejected**: do not translate or click coordinates |
| `stale_frame` | `captured_at=1000.0` checked at `reference_now=1001.25` (`1.25s > 0.5s`) | Payload internally valid, `errors=[]` | **Rejected**: controller age check (`now - captured_at > max_age`) must reject stale state |

---

## 2. Contract & Implementation Observations (Read-Only Review)

While reviewing the contract against the existing `vision/` code (without modifying any production files):

1. **Elixir confidence formula inversion (`vision/elixir.py` lines 17–19 & `vision/state.py` line 49):**
   - `vision/elixir.py` computes `active = column_fill >= 0.35` and `confidence = np.clip(np.mean(np.abs(column_fill - active.astype(float)) * 2), 0, 1)`.
   - For cleanly filled purple columns (`column_fill = 1.0`, `active = 1.0`) or cleanly empty columns (`column_fill = 0.0`, `active = 0.0`), `abs(column_fill - active) * 2` equals **`0.0`**, so clean screenshots will yield low confidence (`< 0.55`) and cause `vision/state.py` to return `elixir: None`. Conversely, noisy columns hovering near `0.35` produce higher values. Codex should verify and invert/replace this confidence metric against real bar crops before Gate V2/V3.
2. **Placeholder `battle_active: False` (`vision/state.py` lines 47–50):**
   - `get_game_state()` currently hardcodes `"battle_active": False` and adds `"battle status detector is not configured"` to `errors`. This is safe and fail-closed for baseline plumbing, but live execution cannot pass until battle-screen detection is implemented.
3. **Capture timestamp timing (`vision/state.py` line 47 & `vision/capture.py` lines 72–77):**
   - `captured_at` is sampled with `time.monotonic()` *after* template matching and elixir detection finish rather than immediately when `sct.grab(bounds)` completes. If OpenCV processing takes tens or hundreds of milliseconds, downstream `0.5s` staleness checks will underestimate true frame age.
4. **Pixel rounding consistency (`vision/calibration.py` lines 21–27 vs `vision/debug.py` line 66):**
   - `point_pixels` and `rect_pixels` use `round(...)` without clamping to `[0, width]` / `[0, height]`, whereas `debug.py` overlay drawing uses `int(roi[i] * dim)`. Normalized coordinates near `0.0` or `1.0` should be clamped before array slicing.

---

## 3. Viewport & Client Coordinate Conversion Risks

1. **DPI Scaling Mismatch (Physical vs. Logical Pixels):**
   - `vision/capture.py` calls `win32gui.GetClientRect` and `win32gui.ClientToScreen` before `mss.mss()` is instantiated (`capture_window` lines 66–73, and `enumerate_windows` lines 40–43).
   - Because `mss` adjusts process/thread DPI awareness on Windows, calling Win32 window-rect APIs *before* DPI awareness is explicitly set (or mixing DPI modes once `PySide6` and `PyAutoGUI` are imported) on a 125%/150% scaled Windows display can cause `GetClientRect`/`ClientToScreen` to return virtualized logical coordinates while `mss` grabs physical pixels—resulting in clipped captures and offset click targets.
   - **Mitigation:** Declare consistent per-monitor DPI awareness once at process startup (before Win32/MSS/GUI/PyAutoGUI calls) and verify `frame.shape[:2]` matches `(viewport["height"], viewport["width"])`.
2. **Letterboxing & Pillarboxing Inside Client Area:**
   - Google Play Games on PC often renders portrait Clash Royale (`~9:16`) inside a wider resizable or maximized window with black sidebars inside the *client rectangle*.
   - `GetClientRect` includes those bars. `validate_profile()` (`vision/calibration.py` lines 14–16) checks only the full client aspect ratio (`abs(width / height - ratio) <= 0.015`). Maximizing or resizing the window will either fail aspect validation (as modeled in `wrong_viewport`) or, if bars change unevenly, shift normalized ROIs off cards and targets.
   - **Mitigation:** Lock a fixed client aspect ratio/size during play or calibrate and crop strictly to the active inner game viewport.
3. **Window Movement, Multi-Monitor DPI & Focus Race:**
   - `capture_window()` correctly re-reads `GetClientRect`/`ClientToScreen` immediately before `sct.grab(bounds)`, and snapshots store viewport-relative integer pixels plus `viewport.left`/`top`.
   - However, if the window is dragged, snapped, moved to an external monitor with different DPI scaling, or loses foreground focus *between* `get_game_state()` and the executor's two clicks (card select + target deploy), adding the snapshot's old `viewport.left`/`top` will click the wrong screen area.
   - **Mitigation:** Executor must re-verify HWND, foreground focus, unchanged client dimensions, and live `ClientToScreen(hwnd, (0, 0))` origin immediately before each click.

---

## 4. Visual Inspection Checklist (Card & Elixir Crops)

Use this checklist when inspecting `debug/vision/frame.png`, `debug/vision/calibrated.png`, and `debug/vision/detected.png` once local screenshots are captured:

- **Viewport & Capture (`frame.png`)**
  - [ ] No Windows title bar, border shadow, taskbar, or companion overlay inside the captured frame.
  - [ ] No black letterbox/pillarbox margins inside the calibrated play area (or aspect-ratio lock verified after window resize/move).
  - [ ] `frame.shape[1] == viewport["width"]` and `frame.shape[0] == viewport["height"]` at Windows display scaling (100% / 125% / 150%).
- **Card Slot Crops (`hand` slots 1–4 & `assets/cards/*.png`)**
  - [ ] Each slot ROI encloses only its card artwork without bleeding into adjacent slots, deck cycle preview, or elixir number overlays.
  - [ ] Card templates in `assets/cards/` match the exact crop framing used by `rect_pixels` (same aspect and border exclusion).
  - [ ] Tested on **playable (bright)**, **insufficient-elixir (dimmed)**, and **card-cycling animation** frames; uncertain/animating slots return `name: null, cost: null` rather than misidentifying another deck card.
  - [ ] Top-1 template score clears `0.78` and runner-up margin clears `0.06` across all 8 cards in the actual deck.
- **Elixir Bar Crop (`elixir` ROI)**
  - [ ] Elixir ROI spans strictly the horizontal purple fill track (0 to 10 segments), excluding the circular droplet icon on the left, dark border edges, and arena background pixels that might match purple HSV `[125..165, 65..255, 65..255]`.
  - [ ] Tested on **empty/low (0–3)**, **mid (4–6)**, **high (7–9)**, and **full (10)** elixir screenshots; fractional bars floor conservatively and never overestimate spendable elixir.
  - [ ] Uncertain/occluded bars yield `elixir: null` (never `0`).
- **Deployment Landmarks (`calibrated.png`)**
  - [ ] All 7 keys (`middle`, `left_bridge`, `right_bridge`, `left_lane`, `right_lane`, `back_left`, `back_right`) land on valid playable tiles and avoid unplaceable river/tower footprints for troops.

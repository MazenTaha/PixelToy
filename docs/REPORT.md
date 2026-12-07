# PixelToy 2.0: implementation report

## Stack

- **Python 3.11 + tkinter + ctypes (Win32) + Pillow.**
  - tkinter gives frameless, colour-keyed windows that Windows makes transparent and click-through.
  - ctypes reaches everything else directly: DPI, monitors, idle time, window styles, the tray and power events.
  - There is no GUI framework, no web runtime and no network code.
- **pytest** for the tests, **PyInstaller** for the single-file exe.

## What was built

- **Desktop window.**
  - Transparent, frameless and click-through outside the sprite's pixels. It never takes focus and stays out of the taskbar.
  - Always on top, which can be turned off.
  - Per-monitor DPI with automatic sizing.
  - Multiple monitors, work-area and taskbar aware.
  - Draggable, with a tray icon, start with Windows, persistent settings and state, and a single instance.
- **Behaviour engine.** A priority-layered state machine with 23 states. That is all 20 in the spec plus turning, jumping and dancing. Each state has an animation, layer, interruptibility, watchdog, cooldown and enter/update/exit/resume handlers. Every transition is logged with its reason.
- **Decisions.** Required states come first (physical, modes, environment). After that, options are scored with explanations. Randomness only breaks near-ties and varies timing.
- **Mouse.** Look, hover, click, double-click, petting by rubbing, hold, drag with dangling legs, throw/fall, gentle put-down, rapid-click dizziness and a right-click menu. Interacting while it sleeps wakes it first. Gestures are debounced and mutually exclusive.
- **Follow mode.** Walks toward the cursor, runs when far, decelerates and stops beside it, sits when the cursor rests, sits instead when tired, and follows across monitors.
- **Environment.**
  - It sits after 2 minutes idle and sleeps after 5; both are configurable.
  - When you come back it wakes, stretches and greets you.
  - It handles typing (inferred from idle time only), music (speaker level only), fullscreen apps (hide, quiet or ignore), sleep and resume, display changes, time of day, focus mode and break reminders.
- **Personality.** Happiness, energy, affection and curiosity, from 0 to 100, clamped and persisted. They change speed, jump height, napping, chasing and curiosity, and never punish you for being away.
- **Physics.** Delta-time integration with substeps, gravity, drag, momentum, wall and ceiling bounces, landing squash, wobble or dizziness by impact, and ground acceleration and deceleration. Walking on window tops is optional.
- **Animation.** A data-driven controller with loop, once and hold modes, chaining, callbacks, flip, speed sync to ground speed, non-interruptible clips and caching. Fifteen extra animations come from pixel-exact transforms of the original frames, with no new limbs or colours. Tests check this for every frame.
- **Menus and windows.** A pixel-art menu with every item routed through the engine, a settings window (validated, applied live, saved), a status window and the debug overlay.

## Character fidelity

The original 56 frames are used unchanged. The procedural poses only move existing pixels:

- face position;
- squash or stretch rows;
- longer legs drawn with the same outline and brown, at the existing feet;
- leg swing;
- leaf shift;
- shear.

Tests verify, for every frame of every animation:

- no new colours appear;
- the feet stay on the ground line;
- both eyes are present;
- there are exactly two legs.

## Tests

```
python -m pytest -q
106 passed in 1.6 s
```

They cover state transitions, priorities and cooldowns, gestures, animation, personality, physics and boundaries, inactivity, settings validation, persistence (atomic save, corrupt files, BOM, v1 migration), and a 10-minute randomized session that must never get stuck or leave the screen.

**Live checks on the real desktop** (1920×1080 at 120 DPI, auto-hide taskbar):

- sleep after 85 minutes away, then waking and stretching on return;
- click → jump → land → happy;
- double-click → play;
- hold → pick up → drag with dangling legs → throw → wobbly landing;
- petting;
- the menu, status and settings windows, including a live setting change;
- follow mode, from x 1332 to 397 with a smooth stop;
- click-through on transparent pixels;
- the built exe launching, with a second launch refused.

## Measured performance

Measured on the source version with `pythonw`, over 30 s windows, on a 20-thread laptop.

| Situation | CPU (one core) | CPU (whole machine) | Memory (working set) |
|---|---|---|---|
| Awake, cursor far away | 4.0 % | 0.20 % | 51 MB |
| Asleep | 0.10 % | < 0.01 % | 45 MB |

- One update of the behaviour core takes about 7 µs. Most of the cost is drawing.
- The frame rate adapts: 60 fps near the cursor or while moving, 30 when calm, 10 asleep, 2 when hidden by a fullscreen app.
- Sleep originally cost 3.2 % because the floating Z's forced 60 fps. Sleep now wins over drifting particles.

## Fixed during final testing

- A settings file saved with a UTF-8 byte-order mark (Notepad, PowerShell) was treated as corrupt and reset. It is now read normally, and there is a test for it.
- The v1 settings file kept affection and two switches under old names. These are carried over once into the new `state.json` and settings, and there is a test for it.

## Known limitations

- **Windows only** (10 and 11). The Win32 layer is isolated in `pixeltoy/platform/`, but there is no macOS or Linux port.
- **Colour-key transparency.** Edges are hard, which suits pixel art. A sprite pixel of exactly `#ff00fe` would show as a hole; the sprites don't use that colour.
- **Typing** is inferred from input without cursor movement, so mouse-wheel scrolling also counts.
- **Music** means any sound on the default output device: a video or a game sound also makes it dance.
- **Walking on windows** uses window rectangles. Rounded corners and shadows are ignored, and some apps that draw their own frames may report slightly larger rectangles.
- **Not exercised live on this machine:**
  - **Two monitors, mixed-DPI setups and unplugging a monitor.** This machine has one monitor, so these are covered only by tests with simulated monitors.
  - **A real system sleep and resume.** Simulated in tests: both the power message and a jump in the clock.
  - **Start with Windows after an actual reboot.**
- **The exe is unsigned,** so Windows SmartScreen may warn the first time it runs.
- **A one-file exe unpacks itself to a temp folder** on each start, which takes about 1–2 s.

## Missing assets

None required. The sprite sheet's 56 frames cover idle, blink, walk, run, sit, sleep, jump, play and stretch. The other animations are derived:

- look left/right/up;
- curious tilt and excited leaves;
- petted, picked up and dangling;
- falling, landing and balance;
- waking and turning;
- observe, focus and dance.

Hand-drawn frames for *picked up* and *dangling* would look a bit more expressive than the procedural ones. To add them, drop them into `assets/frames/` and reference them in `animation/definitions.py`.

## Run and build

- **Run from source:** `pythonw PixelToy.pyw` (needs Pillow). Add `--debug` via `python -m pixeltoy --debug` for the overlay.
- **Build:** `powershell -ExecutionPolicy Bypass -File tools\build.ps1` → `dist\PixelToy.exe` (16.8 MB).
- **Test:** `python -m pytest -q`.

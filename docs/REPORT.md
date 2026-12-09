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
- **Mouse.** Look, hover, click, double-click, petting by rubbing, hold, drag with dangling legs, throw/fall, gentle put-down, rapid-click dizziness and a right-click menu. Clicking, petting or dragging while it sleeps wakes it first; a nearby mouse wiggle only makes it stir. Gestures are debounced and mutually exclusive.
- **Follow mode.** Walks toward the cursor, runs when far, decelerates and stops beside it, sits when the cursor rests, sits instead when tired, and follows across monitors.
- **Environment.**
  - It sits after 2 minutes idle and sleeps after 5; both are configurable.
  - When you come back it wakes, stretches and greets you.
  - It handles typing (inferred from idle time only), music (speaker level only), fullscreen apps (hide, quiet or ignore), sleep and resume, display changes, time of day, focus mode and break reminders.
- **Personality.** Happiness, energy, affection and curiosity, from 0 to 100, clamped and persisted. They change speed, jump height, napping, chasing and curiosity, and never punish you for being away.
- **Physics.** Delta-time integration with substeps, gravity, drag, momentum, wall and ceiling bounces, landing squash, wobble or dizziness by impact, and ground acceleration and deceleration. Walking on window tops is optional.
- **Animation.** A data-driven controller with loop, once and hold modes, chaining, callbacks, flip, speed sync to ground speed, non-interruptible clips and caching. Fifteen extra animations come from pixel-exact transforms of the original frames, with no new limbs or colours. Tests check this for every frame.
- **Menus and windows.** A pixel-art menu with every item routed through the engine, a settings window (validated, applied live, saved), a status window and the debug overlay.

## Companion expansion

Added on top of 2.0 without replacing it: the behaviour engine, physics and animations above are unchanged, and the new parts act through the same state machine. Everything runs locally from editable JSON in `assets/companion/`. There is no AI model, network call or paid service.

| | Count |
|---|---|
| Routines (multi-step pose sequences) | 120 in 28 groups, built from 37 poses |
| Situations that pick a routine | 27 |
| Behaviour states | 24 (the 23 above plus `activity` for games) |
| Dialogue lines | 457 unique (trimmed from 644), in 58 categories: 45 speech, 8 thought, 5 status |
| Wordless emotion bubbles | ♥ ? ! ?! … |
| Emotions | 14 |
| Mini-games | 9 |
| Presets | Quiet, Balanced (default), Playful, Custom |

- **Behaviour variety.** Routine groups cover idle, looking, settling, sleepy, relaxed, seated fidgets, clicks, repeats, happy, excited, play, curiosity, approach, startle, hover, watching, the cursor leaving, petting, long petting, greeting, stretching, boredom, the screen edge, pride, shyness, confusion, rare moments and shaking off after a fall. Selection matches posture, never repeats the last routine and prefers ones not played recently.
- **Dialogue.** Categories: greetings (hello, morning, afternoon, evening, late, welcome, big welcome), interactions (click, double, repeat, enough, dizzy, petted, long pet, lift, carry, whee, throw, land, ouch, hey), activity (walk, run, play, chase, caught, win, lose, music, cheer, stretch), moods (happy, excited, curious, confused, bored, relax, sleepy, tired, thought, pun, rare), sleep (sleep, woken), place (edge), status (follow, focus, break, battery low, plugged in), and occasions (birthday, New Year, Valentine's Day, Halloween, winter holidays, New Year's Eve, days together, milestones). Line selection is described in [ARCHITECTURE.md](ARCHITECTURE.md#companion).
- **Emotions.** Calm, happy, excited, curious, playful, affectionate, relaxed, sleepy, surprised, confused, mildly annoyed, bored, proud and shy. They drift toward a target from energy, time of day, posture and how long you've been quiet, and jump on events. They set the routine pace and which lines apply.
- **Interactions recognised.**
  - Clicks: single, double, repeated (playful, then excited, then puzzled, then a gentle request to stop and mild annoyance), rapid (dizzy).
  - Hover: brief, prolonged (shy or watchful), circling, a slow or fast approach (curious or startled), and the cursor leaving.
  - Petting, with long petting leading to affection and sleepiness.
  - Drag: a gentle or fast lift; a slow carry or a fast swoop over a long distance; a gentle set-down (settles calmly); a drop from height (lands, then shakes out its leaves); a throw; a hard fall (dizzy).
  - While asleep: a nearby mouse wiggle makes it stir and doze off; the third within a minute wakes it. A click, petting or drag wakes it.
  - Being ignored: no nagging. Unprompted remarks share a budget of about six an hour, and it simply rests.
- **Sequences.** Routines are data. A step is a pose, or a branch that depends on energy or where the cursor is. Any state change interrupts a routine cleanly.
- **Games** (menu → Activities…): cursor chase, tag, follow the cursor, hide and seek, reaction time, jump challenge, foot tapping, obstacle jump and leaf memory. Each shows its goal and score in a status bubble, can be ended from the menu, and a round lasts at most 45 s. The list is ordered by how often you play each.
- **Memory and adaptation.** Counts of gestures, hours, games, dismissed categories and days together, plus the recent routine and line IDs, kept in `state.json`. It orders the games, spaces out categories you dismiss, and keeps lines from repeating across restarts. *Learn interaction preferences* turns it off (nothing is saved), and *Clear learned preferences* erases it.
- **Time and calendar.** One greeting per day: birthday, a date from `calendar.json`, or 7/30/100/365/730 days together, otherwise by time of day. It gets sleepier late at night.
- **Rare events.** A rare routine group with its own lines, at most once every 10 minutes and scaled by the *Rare reactions* knob, and a hidden double-click combo after petting.
- **Privacy.** Memory holds only counts of its own interactions and the IDs of its own lines. No keystrokes, screenshots, window contents or browsing history.

## Character fidelity

The original 56 frames are used unchanged. The procedural poses only move existing pixels:

- face position;
- squash or stretch rows;
- longer legs drawn with the same outline and brown, at the existing feet;
- leg swing;
- leaf shift;
- shear.

Tests verify, for every frame of every animation and every companion pose:

- no new colours appear;
- the feet stay on the ground line;
- both eyes are present (for poses: the same number of face pixels);
- there are exactly two legs.

## Tests

```
python -m pytest -q
165 passed in 2.1 s
```

They cover state transitions, priorities and cooldowns, gestures, animation, personality, physics and boundaries, inactivity, settings validation, persistence (atomic save, corrupt files, BOM, v1 migration), and a 10-minute randomized session that must never get stuck or leave the screen. For the companion they cover the content inventory, routine interruption, games, a focused hour, repeated gestures, memory across restarts, landings, a window closing underfoot, sleep stirring, calendar dates, slow repeated clicks and the anatomy of all 37 poses.

**Simulation** (`python tools/simulate_companion.py`, three seeds each, simulated clock):

| Scenario | Lines spoken | Unique | Line repeated within the last 20 | Routines | Routine repeated within the last 10 |
|---|---|---|---|---|---|
| One hour of normal use | 47 | 94 % | 0.8 % | 395 | 2.8 % |
| 90 minutes away, then back | 4 | 100 % | 0 % | 44 | 2.3 % |
| Repeated clicking | 15 | 100 % | 0 % | 87 | 3.1 % |
| Repeated petting | 6 | 100 % | 0 % | 47 | 2.0 % |
| Dragging and dropping | 11 | 100 % | 0 % | 45 | 8.2 % |
| Rapid mood swings | 33 | 100 % | 0 % | 304 | 5.2 % |
| Two hours in focus mode | 0 | | | 0 | |
| Five restarts with memory | 11 | 100 % | 0 % | 65 | 3.1 % |
| Eight hours of mixed use | 80 | 88 % | 0 % | 1850 | 4.6 % |
| Commands, events, calendar and games | 35 | 100 % | 0 % | 356 | 3.9 % |

- Every dialogue category (58/58), every situation (27/27) and every routine group (28/28) was reached; 302 distinct lines and 108 of 120 routines were shown.
- No invariant problems: the toy never left the screen and never floated.
- Focus mode stayed silent and still for two hours.
- Before the variety work, the eight-hour run spoke 286 lines of which 29 % were unique, and repeated a routine within the last ten 33.5 % of the time.

**Live checks on the real desktop** (1920×1080 at 120 DPI, auto-hide taskbar):

- sleep after 85 minutes away, then waking and stretching on return;
- click → jump → land → happy;
- double-click → play;
- hold → pick up → drag with dangling legs → throw → wobbly landing;
- petting;
- the menu, status and settings windows, including a live setting change;
- follow mode, from x 1332 to 397 with a smooth stop;
- click-through on transparent pixels;
- the built exe launching, with a second launch refused;
- after the companion expansion: the menu with Activities, going to sleep from the menu, follow mode and a 3-minute soak (figures below).

## Measured performance

Measured on the source version on an i7-13650HX laptop (1920×1080 at 120 DPI, plugged in, Balanced power plan). Frame rate and frame time come from timers inside the app. Windows' own per-process CPU counter charges time in 15.6 ms slices, so for short bursts of work like these it swings widely: from 1 % to 18 % for identical 10 s windows.

| Situation | Frame rate | Time per frame | CPU (one core) |
|---|---|---|---|
| Asleep | 9 fps | 0.74 ms | 0.7 % (process 1.4–2 %) |
| Awake and still, cursor resting nearby | 32 fps | 0.35 ms | 1.1 % |
| Awake, wandering and playing on its own | 32–61 fps | 0.6–1.3 ms | 2–6 % |
| Follow mode, walking after the cursor | 61 fps | 1.4 ms | 6.6–8.6 % |

The asleep and on-its-own rows were measured again after the companion expansion; the other rows are from before it. The companion adds about 0.01 ms of logic per update (10 µs median, 57 µs at the 99th percentile for a whole headless update in the simulation). Its window is larger than before (110×80 art pixels instead of 96×64, to fit game markers and bubbles), and that bigger redraw accounts for most of the 0.2 ms extra per frame when asleep.

- **Where the time goes.**
  - Behaviour logic (brain, physics and animation): about 0.07 ms per frame. Headless, it averages 7 µs per update.
  - Senses: 0.05–0.15 ms.
  - Drawing: 0.02 ms when nothing changes, and about 1.2 ms when the window moves, which is most of the cost while walking.
- **Frame rate.**
  - 60 fps while something moves, is held or dragged, or the menu is open.
  - 32 fps when calm, 9 fps asleep, and 2 fps when hidden by a fullscreen app.
- **Memory.**
  - Working set 50–55 MB and private memory 30–36 MB, flat over a 3-minute follow session (54.8 → 55.3 MB).
  - GDI handles stay around 85–100 and USER handles at 17–19, so nothing leaks.
- **Sprites.** A 10-minute session draws 119 distinct poses. Each costs 0.25 ms to build and 0.5 ms to hand to Tk the first time, then it is cached.
- **Startup to a visible toy.** The exe takes 1.8 s the first time, then about 1.0 s (it unpacks itself each start). From source it takes 0.33–0.45 s.

### Performance fixes from measuring

- **Sleep ran at 60 fps.** The floating Z's counted as movement and forced the fast rate (3.2 % of a core). Sleep now wins over drifting particles.
- **The 60 fps mode delivered about 30 fps.** Windows' default timer wakes every 15.6 ms, so tkinter's 16 ms wait became 31 ms. While the toy moves it now asks for 1 ms timer wake-ups, and it releases the request as soon as it is calm. On Windows 10 2004 and later this affects only its own process. Frames are also scheduled against a deadline, so the frame's own cost comes off the wait.
- **Calm mode ran at 21 fps** once frames were deadline-scheduled: a 33 ms wait rounded up to three 15.6 ms ticks. It now asks for 30 ms, which lands on two ticks (32 fps).
- **A resting cursor no longer forces 60 fps.** The toy only needs it for real movement.

## Fixed during final testing

- A settings file saved with a UTF-8 byte-order mark (Notepad, PowerShell) was treated as corrupt and reset. It is now read normally, and there is a test for it.
- The v1 settings file kept affection and two switches under old names. These are carried over once into the new `state.json` and settings, and there is a test for it.

## Known limitations

- **Companion.**
  - The anatomy test counts face pixels, so a pose that moves the face without changing its size (a vertical face shift on a seated frame) is not caught automatically; those poses were removed after checking them by eye.
  - Holidays are fixed dates. Moving holidays (Easter, Diwali, Lunar New Year…) and regional ones are not included, but can be added to `calendar.json` per year.
  - The routines are re-posings of the 56 original frames, so they are subtle. New hand-drawn frames would widen what it can express.
  - The games were checked in the simulator and in tests (start, win, lose, cancel, time out), but only tag, reaction time and cursor chase were played through to a result in the simulator; all nine were started and ran to the end of their 45 s round.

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

Hand-drawn frames for *picked up* and *dangling* would look a bit more expressive than the procedural ones. For the companion, frames that would add the most: eyes closed while happy, a head tilt, a seated look up, a startled pose and a tiptoe. Nothing in the companion needs them; every pose today is built from existing frames. To add them, drop them into `assets/frames/` and reference them in `animation/definitions.py`.

## Run and build

- **Run from source:** `pythonw PixelToy.pyw` (needs Pillow). Add `--debug` via `python -m pixeltoy --debug` for the overlay.
- **Build:** `powershell -ExecutionPolicy Bypass -File tools\build.ps1` → `dist\PixelToy.exe` (16.8 MB).
- **Test:** `python -m pytest -q`.

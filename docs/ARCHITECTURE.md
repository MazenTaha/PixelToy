# PixelToy architecture

This is for anyone changing the code: how one frame flows through the program, the rules that decide what Soso does, and how to add an animation or a state.

## Stack

- **Python 3.11** with the standard library's **tkinter** for windows and **ctypes** for Win32 calls.
- **Pillow** for sprite loading and pixel transforms.
- No other runtime dependencies. pytest is used for tests, PyInstaller for the exe.

tkinter can make a frameless, colour-keyed window that Windows treats as transparent *and* click-through (`-transparentcolor`). With a few extended window styles (`WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST`) the toy never shows in the taskbar and never steals focus. That covers what a desktop pet needs without a heavy GUI framework, and keeps the exe at about 17 MB.

## One frame

`app.App.tick` runs on a tkinter timer. The interval adapts: 16 ms (60 fps) while something moves, is held or dragged, or the menu is open; 30 ms when calm; 100 ms asleep; 500 ms hidden. The 60 fps mode asks Windows for 1 ms timer wake-ups (`platform.win32.TimerResolution`) and releases them when calm, because the default 15.6 ms timer would turn a 16 ms wait into 31 ms. Each wait is shortened by the time the frame itself took. Each tick calls `App.update(now)`:

1. **Safety.** Re-read monitors every 3 s, or at once on `WM_DISPLAYCHANGE` / work-area change / resume. Check for fullscreen apps every 1 s (hide or go quiet). Re-assert topmost every 1.5 s.
2. **Senses.** `environment.senses.Senses.update` reads the cursor, mouse buttons, the system idle tick, sound level and battery, and turns them into facts (cursor speed, typing, music…) and events (`shake`, `click`, `focus`, `typing_stopped`, `beat`, `plugged_in`…).
3. **Gestures.** `interaction.gestures.GestureRecognizer` turns presses, releases and cursor movement over the body into one gesture at a time: `click`, `double_click`, `rapid_clicks`, `hold`, `drag_start`, `release`, `hover_start` / `hover_end`, `pet`.
4. **Perception.** A frozen snapshot (`core.perception.Perception`) of all of that for this frame.
5. **`Pet.update`** in `core/pet.py`:
   1. `machine.update`: retry pending requests, run the watchdog.
   2. Activity events: idle, away, returned, resumed.
   3. Walkable surfaces.
   4. Sense events → `Behaviors.on_event`.
   5. Gestures → `interaction.controller.handle_gesture`.
   6. `Behaviors.update`: the current state's `update_<state>` handler.
   7. `DecisionMaker.decide` when a state finished, or `maybe_reconsider` every 0.5 s.
   8. Personality tick, `Companion.tick` (emotion drift, calendar greeting, idle routines), animation, particles and speech.
   9. `ensure_on_screen`.
6. **Render.** `ui.pet_window.PetWindow.render` asks the pet for its current frame (sprite key + procedural pose + facing) and redraws only when something changed. Scaled frames are cached.

Everything in `core/`, `physics/`, `animation/` (except loading PNGs), `personality/` and `interaction/` is plain Python with no window or Win32 access. Tests drive it through `tests/fakes.py`, which provides a fake desktop and a simulated clock.

## Packages

| Package | Responsibility |
|---|---|
| `core/states.py` | State names and `StateSpec` (animation, layer, interruptible, max time, cooldown, transient) |
| `core/machine.py` | `StateMachine`: priority rules, cooldowns, transient states, pending queue, watchdog, history |
| `core/behaviors.py` | What each state does: `enter_x`, `update_x`, `exit_x`, `resume_x`, plus reactions to events |
| `core/decision.py` | What to do next: `demand()` for required states, `options()` for scored choices |
| `core/pet.py` | The pet itself: owns body, machine, animation, personality, particles and speech; monitor handling |
| `core/companion.py` | `Companion` (`pet.mind`): emotions, preset knobs, local memory, the routine library and its pose overlays, reactions to state changes, landings and the calendar |
| `core/dialogue.py` | `Dialogue` (`pet.speech`): the line library, cooldowns, hourly budget, eligibility, silence, history-aware weighted choice |
| `core/rope.py` | `Rope` (`pet.rope`): the grappling hook's flight on its own gravity, a short throw falling back, hooking at the top, dropping and lying coiled before it disappears |
| `core/games.py` | The nine menu mini-games, run inside the `activity` state |
| `core/events.py` | A small event bus with history, used for the debug overlay and tests |
| `interaction/` | Gesture recognition, and mapping gestures and menu commands to state requests |
| `physics/engine.py` | `Body`, gravity, drag, landing, wall bounce, ground acceleration and deceleration |
| `physics/movement.py` | Walking and running gaits, steering to a target |
| `physics/collision.py` | Surfaces (floor of each work area, optional window tops), landing tests, clamping |
| `animation/definitions.py` | The animation table (data) |
| `animation/controller.py` | Plays animations: loop / once / hold, chaining, callbacks, speed |
| `animation/procedural.py` | Pixel-exact pose transforms on existing frames |
| `animation/sprites.py` | Loads and validates frames, falls back when one is missing, caches scaled images |
| `animation/particles.py` | Hearts, Zzz, dust, notes, stars |
| `environment/` | Monitors and DPI, idle tracking, senses, sound level |
| `personality/attributes.py` | Happiness, energy, affection, curiosity; event effects; profiles |
| `persistence/` | Settings schema and validation, character state, atomic JSON store |
| `platform/` | Win32 window styles, monitor enumeration, single instance, tray icon, Run-key startup |
| `ui/` | Pet window, rope window, pixel menu, settings, status, debug overlay, speech bubble |

## Priority layers

Lower numbers win. A state remembers the layer it was entered at.

| Layer | What |
|---|---|
| 1 | Safety: off-screen recovery, display changes, resume |
| 2 | Physical: picked up, dragged, jumping, falling, landing, recovering |
| 3 | Direct interaction: clicks, petting, hover, menu commands |
| 4 | User-selected modes: follow, focus |
| 5 | Environment: you're idle or away, typing, music, fullscreen apps |
| 6 | Personality-driven choices |
| 7 | Idle details: blinking, turning toward the cursor |

`StateMachine.can_enter(name, layer)` allows a change when any one of these holds:

- the current state has **finished** (its animation or handler called `complete`);
- the current state is **interruptible** and the request's layer ≤ the current layer;
- the request is a **transient** state (blink, turn) and the current state is interruptible. The current state is paused and **resumes** afterwards with its data intact;
- the current state is **not interruptible**: only layers 1–2 get through.

Requests at layer 3 or above also respect the target state's **cooldown**. A refused request at layer 4 or below can be **queued** (`queue=True`) and is retried every frame for a few seconds. Every state has a **watchdog** (`max_time`). If a state overstays, the watchdog forces it to finish, so Soso can never get stuck.

## States

| State | Animation | Layer | Interruptible | Max time (s) | Cooldown (s) | Transient |
|---|---|---|---|---|---|---|
| idle | idle | 7 | yes | 20 | - | |
| blinking | blink | 7 | yes | 1 | - | yes |
| turning | turn | 7 | yes | 1 | - | yes |
| curious | curious | 6 | yes | 8 | 4 | |
| observing | observe | 5 | yes | 180 | - | |
| happy | excited | 3 | yes | 6 | - | |
| walking | walk | 6 | yes | 40 | - | |
| running | run | 6 | yes | 20 | 6 | |
| following | idle | 4 | yes | ∞ | - | |
| sitting | sit_down | 6 | yes | 900 | - | |
| sleeping | sleep_in | 5 | yes | 14400 | - | |
| waking | wake | 5 | no | 3 | - | |
| playing | play | 6 | yes | 12 | 5 | |
| petted | petted | 3 | yes | 15 | - | |
| picked_up | picked_up | 2 | no | 600 | - | |
| dragged | dangle | 2 | no | 600 | - | |
| jumping | rise | 2 | no | 6 | - | |
| falling | fall | 2 | no | 10 | - | |
| landing | land | 2 | no | 2 | - | |
| recovering | balance | 2 | no | 4 | - | |
| stretching | stretch | 5 | yes | 4 | - | |
| focus | focus | 4 | yes | ∞ | - | |
| dancing | dance | 5 | yes | 300 | - | |
| climbing | look_up | 6 | no | 90 | - | |

**Climbing** runs in phases: aim, kick, watch the hook, climb, hang at the top, slide down. It is off the ground from the climb on, so `demand()` leaves it alone until it ends. Only being picked up (layer 2) can interrupt it. Leaving the state drops the rope. The rope is drawn by `ui/rope_window.py`, a click-through strip along the screen edge that sits just under the pet window. It builds the rope once per throw and then only moves the hook and a cover over the rope above it.

The layer column is the default. A request can name another layer: sitting is requested at 3 from the menu, 5 when you go idle and 6 when chosen.

Common paths:

- **Idle and away.** idle → sitting (idle) → sleeping (away) → waking → stretching → happy (greeting).
- **Click.** jumping (crouch → rise → apex) → falling → landing → happy.
- **Pick up.** picked_up → dragged → (release) falling → landing or recovering (dizzy on hard impact).
- **Gentle put-down.** Release within a few pixels of the ground → landing.
- **Waking up first.** Clicking a sleeping toy → waking, then the reaction.

## Decisions

`DecisionMaker.demand()` returns what the situation *requires*:

- falling with nothing underfoot;
- follow or focus mode;
- you're away → sleep, idle → sit;
- fullscreen quiet;
- you're typing → observing;
- music → dancing.

Otherwise, when a state finishes, `choose()` scores every option from `options()`: rest, look around, sit, nap, wander, zoomies, play, hop, approach, investigate, climb, rope climb, leave ledge, stretch. The scores come from personality, energy, time of day, how long since it last moved, and what you're doing. Then:

- walking starts high (about 0.8) and loses 0.09 for each walk in a row, so she walks most of the time and does something else every few walks. Below 25 energy, wandering is not offered and a nap scores 1.2;
- a novelty penalty applies to everything but walking: −0.25 for the last choice, −0.1 for recent ones;
- jitter of ±0.04 breaks near-ties;
- the best option wins.

The explanation and the top three scores are kept in `last_scores` and `reason_detail`, which the debug overlay and the log show. Turning off *Autonomous behavior* makes `decide()` return idle, so Soso only reacts to you.

## Animation

An animation is data (`AnimDef`): frames of `(sprite key, seconds, FX, flip)`, a mode (`loop`, `once`, `hold`), an optional `next`, `interruptible`, and `speed_ref` to sync the feet to walking or running speed. `AnimationController.play` refuses to cut a non-interruptible animation unless `force=True`, which is used for physical events.

The sprite sheet supplies idle, blink, walk, run, sit, sleep, jump, play and stretch: 56 frames. The other animations (look around, look up, curious tilt, excited leaves, petted, picked up, dangle, falling, landing, balance, waking, turning, observe, focus, dance) reuse those frames with procedural transforms (`animation/procedural.py`, `FX` fields):

| FX field | What it does |
|---|---|
| `face_x`, `face_y` | Move the eyes, mouth and cheeks together inside the pot |
| `squash` | Remove or repeat rows of the pot body (landing squash, stretch) |
| `lift` | Raise the body and draw the two existing legs longer (picked up, dangling) |
| `legs` | Swing the two legs left or right |
| `leaf` | Shift the leaf rows (wiggle, sway) |
| `tilt` | Shear the body above the feet (lean, balance) |

They only move existing pixels and only use colours already in the frame. They never add limbs and never change the character's colours. Tests check the palette, the anchor (feet stay on the ground line), the two eyes and the exactly-two-legs rule for every animation frame.

### Adding an animation

1. If it needs new art, add frames to `assets/frames/` (PNG, same size as the others) and list them in `assets/frames.json`. To recut the original sheet, run `python tools/extract_frames.py`.
2. Add an `AnimDef` to `_defs` in `animation/definitions.py`, for example:
   ```python
   AnimDef("wave_leaves", (F("idle_0", .15, leaf=1), F("idle_0", .15, leaf=-1)) * 3, "once", next="idle"),
   ```
3. Play it from a behaviour: `self.play("wave_leaves")`, or make it a state's `anim`.
4. Run `python -m pytest tests/test_animation.py`. It checks that every frame key exists and that every frame passes the character checks.

### Adding a state

1. Add a constant and a `StateSpec` to `core/states.py`: animation, layer, interruptible, `max_time`, cooldown.
2. In `core/behaviors.py`, add `enter_<name>(self, data)` and `update_<name>(self, dt)`, and optionally `exit_<name>` and `resume_<name>`. They are found by name. Finish the state with `self.m.complete("reason")`, or hand over with `self.chain((NEXT_STATE, layer, data), "reason")`.
3. Make something request it: a gesture in `interaction/controller.py`, a demand or option in `core/decision.py`, or an event in `Behaviors.on_event`. Always use `machine.request(name, layer, reason, ...)`, never set the animation directly.
4. Add a test in `tests/test_behavior.py` using `Harness` from `tests/fakes.py`. It can move the fake cursor, press buttons, change idle time and advance simulated time.

## Physics

Positions are in physical screen pixels. Speeds and gravity are given in art pixels and multiplied by the current scale, so the toy feels the same at every size.

- **Integration.** Semi-implicit Euler with 1/240 s substeps. The frame `dt` is capped at 0.1 s, so a stall (a dragged window, sleep/resume) can't make Soso tunnel through the floor.
- **Ground.** The bottom of each monitor's work area, so it sits above the taskbar and doesn't slide under an auto-hidden one. With *Walk on window tops* on, the visible tops of windows are surfaces too.
- **Air.** Drag, a terminal fall speed, and bounces off the walls and ceiling. The impact speed and fall height decide between a normal landing, a wobbly recovery and a dizzy one.
- **Ground motion.** Acceleration and deceleration, so walking starts and stops smoothly and follow mode never overshoots.

## Companion

`core/companion.py`, `core/dialogue.py` and `core/games.py` sit on top of the behaviour engine. They never move the body or change state by themselves except through the state machine, so priorities, physics and focus mode keep the last word.

**Data, all editable JSON in `assets/companion/`:**

| File | Holds |
|---|---|
| `dialogue.json` | 477 lines in 61 categories, in Egyptian Arabic; Soso speaks of herself in the feminine. A line is a string, or an object that overrides any `Line` field: `states`, `emotions`, `hours`, `energy`, `affection`, `interactions`, `weight`, `rarity`, `cooldown`, `duration`, `priority`, `interrupt` |
| `categories.json` | Per category: bubble `kind` (speech, thought, status), `cooldown`, `chance` of speaking at all, `ambient` (shares the hourly chatter budget), `priority`, `interrupt` |
| `sequences.json` | 120 routines in 28 groups. A routine is a list of pose names from `POSES` in `companion.py`, or a branch step (`rest_if_tired`, `look_at_cursor`) |
| `pools.json` | For each situation (27 of them: idle, hover, long_pet, greet, landing shake…), which routine groups may answer and with what weight |
| `calendar.json` | Dates that change the first greeting of a day, and the days-together counts it celebrates |

**Emotions.** 14 levels, each decaying by 8 % a second toward a target set by energy, the hour, how long you've been quiet and its posture. Events (`feel()`) push one up. The strongest becomes the current emotion only when it clearly leads, so moods don't flicker. The emotion changes the routine pace and which lines are eligible.

**Routines.** `Companion.pick(situation)` takes the situation's pool, drops routines whose start or end posture doesn't match (seated vs standing), never repeats the last one, and weights the rest by group weight × how long ago each was played (full weight after 24 other routines). The chosen poses are drawn over the state's own animation by `pet.render_frame`, using the same pixel-exact transforms as the animations.

**Dialogue.** `Dialogue.say(category, …)`:
1. a global gap between lines, longer when you've been dismissing that category;
2. the category cooldown and, for unprompted remarks, the hourly budget;
3. eligibility of each line (state, emotion, hour, energy, affection, how well it knows you, the line's own cooldown);
4. the category's chance roll: silence is a valid answer, and a refused roll retries sooner;
5. lines not in the 700-entry history first, otherwise the oldest third;
6. a weighted draw.
Sleep allows only sleep, waking and fall lines. Focus mode, typing and fullscreen apps clear and block bubbles.

Tk on Windows lays every line out as a left-to-right paragraph and draws bidi control marks as boxes. So `ui/bubble.py` wraps Arabic text itself and moves each line's closing punctuation to the front, which puts it on the left. Game prompts put the score last for the same reason.

**Presets.** Quiet, Balanced and Playful are fixed values for six knobs: dialogue frequency, exploration, playfulness, curiosity, expression and rare reactions. Moving a knob switches to Custom, starting from the preset in use.

**Memory.** `Memory` keeps capped counters (gestures, hours, games, dismissed categories, days together) and bounded deques of recent routines and line IDs. It is saved in `state.json`, restored at start, and cleared by *Clear learned preferences*.

### Adding content

- **A line:** add it to its category in `dialogue.json`. A new category also needs a `say("name")` call somewhere and, if it is not a plain speech line, an entry in `categories.json`.
- **A routine:** add a list of pose names to a group in `sequences.json`. A new pose goes in `POSES`; `tests/test_poses.py` checks that it keeps the palette, the feet, the face and two feet.
- **A date:** add `"MM-DD": "category"` to `calendar.json` and lines for that category.
- Run `python tools/simulate_companion.py` afterwards: it simulates hours of use and reports repetition, which categories and routines were reached, and the update cost.

## Persistence

All files live in `%APPDATA%\PixelToy`. Set `PIXELTOY_DATA` to use another folder, for example for testing.

| File | Contents |
|---|---|
| `settings.json` | Settings (schema in `persistence/settings.py`, validated on load and on every change) |
| `state.json` | Personality, monitor and position, last seen, counters, greeted day, and the companion's memory (interaction counts, recent routine and line IDs, greeted dates) unless *Learn interaction preferences* is off |
| `pixeltoy.log` | Rotating log (256 KB plus one backup) with every state transition and its reason |

Files are written atomically: a temp file, then a rename, retried if antivirus briefly locks it. A file that can't be parsed is renamed to `*.corrupt` and replaced with defaults. A UTF-8 byte-order mark (Notepad, PowerShell) is accepted.

## Robustness

- **Rapid clicks.** Debounced into one gesture per action. Five presses in two seconds is "rapid clicks" (dizzy), then clicks are ignored for 1.5 s.
- **Clicking during a physical action.** Ignored until it has landed.
- **A lost mouse-up** (released over another window). A release is synthesized after 0.15 s.
- **Display changes.** Monitors are re-read on display, work-area and DPI changes. If the toy's monitor disappears, it drops in from the top of the main screen. Scale follows the monitor's DPI.
- **Off screen.** `ensure_on_screen` runs every frame. Three exceptions in a row in the main loop relocate the toy and log the traceback instead of crashing.
- **Sleep and resume.** Detected through `WM_POWERBROADCAST` and also through a jump in the wall clock. The idle timers reset and it wakes up.
- **Missing or broken sprites.** Each file is validated: it must decode, have the expected size and not be empty. A missing frame falls back to the nearest frame of the same animation. Only a missing `idle_0` is fatal, with a clear error dialog.
- **Exit.** Exit saves state and removes the tray icon. A second launch exits immediately (named mutex plus window check).

## Tests

```powershell
python -m pytest -q
```

| File | Covers |
|---|---|
| `test_state_machine.py` | Layers, interruptibility, cooldowns, transients and resume, queue, watchdog |
| `test_behavior.py` | Mouse reactions, follow, focus, idle and away, sleep and wake, resume, decisions, a 10-minute random session that must never get stuck or leave the screen |
| `test_gestures.py` | Click vs double-click vs hold vs drag, petting, rapid clicks, lost releases, sensitivity |
| `test_animation.py` | Controller modes and chaining, asset presence, procedural transforms keep palette, anchor, eyes and two legs, sprite fallbacks |
| `test_physics.py` | Gravity, landing, wall bounce, delta-time independence, surfaces and clamping |
| `test_state_and_settings.py` | Personality rules, activity thresholds, senses, settings validation, corrupt or BOM files, atomic save, state round-trip |
| `test_companion.py` | Content inventory, routine interruption, games won and cancelled, a focused hour, repeated gestures, memory across restarts, landings, a window closing underfoot, sleep stirring, calendar dates, slow repeated clicks |
| `test_poses.py` | Every companion pose keeps the palette, the feet, the face and two feet; every routine step exists |

`tools/simulate_companion.py` is not a test but a report: ten scenarios (an hour of use, 90 minutes away, repeated clicking, petting, drag and drop, mood swings, two hours of focus, five restarts, eight mixed hours, and commands, events, the calendar and games) over three seeds.

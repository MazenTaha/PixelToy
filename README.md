# PixelToy

Sprout, a little pixel-art plant-pot toy that lives on your Windows desktop. It walks along the bottom of the screen, notices what you do, reacts to the mouse, follows you on request, and naps when you step away.

Everything runs locally. There are no network calls, no accounts and no cloud services.

## Run it

**The executable.** Run `dist\PixelToy.exe` (build it first, see below). Nothing else is needed.

**From source.** You need Python 3.10 or newer (developed on 3.11) and Pillow:

```powershell
pip install pillow
```

```powershell
pythonw PixelToy.pyw
```

`python -m pixeltoy --debug` starts it with the debug overlay on.

Only one toy runs at a time. Starting a second copy does nothing.

## Build the executable

```powershell
pip install pillow pyinstaller
```

```powershell
powershell -ExecutionPolicy Bypass -File tools\build.ps1
```

This writes `dist\PixelToy.exe`, about 17 MB, with the sprites and icon bundled inside. Copy the exe anywhere. It keeps its settings in `%APPDATA%\PixelToy`, not next to itself.

## Run the tests

```powershell
pip install pytest
```

```powershell
python -m pytest -q
```

The tests run headless against a simulated desktop and clock, so they don't open windows or move your mouse.

## What it does on its own

- **Lives on the bottom edge** of the work area (above the taskbar). It can optionally walk on top of your windows (setting *Walk on window tops*).
- **Chooses what to do** from its mood and the situation: rest, look around, wander, sit, nap, hop, play, stretch, or come over to say hi. Every choice is scored and the reason is logged, so it is never a coin flip. Small randomness only varies timing and picks between near-equal options.
- **Follows your activity.** It sits down after 2 minutes without input and falls asleep after 5 minutes (both configurable). When you come back, it wakes up, stretches and greets you.
- **Keeps you company quietly** while you type: it watches instead of running around, and doesn't talk. It only knows *that* input happened, never which key.
- **Dances** when sound is playing (it reads the speaker's volume level only), if *Dance to music* is on.
- **Stays out of the way** of fullscreen games and videos: hide, stay quiet, or ignore them (your choice).
- **Knows the time of day:** a good morning, sleepier at night, and an optional break reminder after long work sessions.

## Mouse

| You do | Sprout does |
|---|---|
| Move the cursor nearby | Looks at it and turns to face it |
| Hover over it | Gets curious, tilts and wiggles its leaves |
| Click | Happy jump |
| Double-click | Plays |
| Rub the cursor back and forth over it | Gets petted: hearts, "That tickles!" |
| Click and hold | Gets picked up |
| Drag | Dangles from the cursor, legs swinging |
| Let go in mid-air / throw | Falls, lands with a squash, regains its balance (a big drop makes it dizzy) |
| Let go close to the ground | Is put down gently |
| Click lots of times fast | Gets dizzy, then recovers |
| Click, pet or drag while it sleeps | Wakes up first, then reacts |
| Right-click | Opens the menu |

Clicks on the transparent area around it pass straight through to whatever is underneath. It never takes keyboard focus.

## Follow mode

Turn on with **Follow me** in the menu. It walks toward the cursor, runs when the cursor is far away, slows down and stops next to it, and sits down if you leave the cursor still for a few seconds. It follows onto another monitor by walking in from the edge. When it is tired it sits instead of chasing. **Stop following** turns it off.

## Menu

Right-click Sprout, or click the tray icon (double-click the tray icon for Pet status):

- Follow me / Stop following
- Let's play
- Sit down
- Go to sleep / Wake up
- Focus mode (it sits quietly, doesn't wander or talk, and only glances at the cursor)
- Pet status (happiness, energy, affection, curiosity and counters)
- Settings
- Reset position (drops it back onto your main screen)
- Exit

## Settings

Everything applies immediately and is saved to `%APPDATA%\PixelToy\settings.json`. Bad values are clamped or replaced with defaults. A broken file is set aside as `settings.json.corrupt` and the toy starts with defaults.

| Setting | Default | Range |
|---|---|---|
| Size | 0 = automatic (fits your display scaling) | 0–8 |
| Movement speed | 1.0 | 0.5–2 |
| Animation speed | 1.0 | 0.5–2 |
| Gravity strength | 1.0 | 0.4–2.5 |
| Interaction sensitivity | 1.0 | 0.5–2 (shorter hold, smaller petting rubs) |
| Personality | Balanced | Calm, Balanced, Playful |
| Sit after inactivity | 2 min | 0.5–60 |
| Sleep after inactivity | 5 min | 1–120, never less than *sit* |
| Follow mode | off | |
| Autonomous behavior | on | off: it only reacts to you |
| Focus mode | off | |
| Speech bubbles | on | |
| Dance to music | on | |
| Keep me company while I type | on | |
| Break reminders | on | |
| Always on top | on | |
| During fullscreen apps | hide | hide, quiet, ignore |
| Walk on window tops | off | |
| Preferred monitor | −1 = automatic | a monitor number; falls back if it is unplugged |
| Start with Windows | off | Adds itself to your user's Run key |
| Developer debug overlay | off | |

Two buttons reset its personality or all settings, each with a confirmation.

## Personality

Sprout has four values from 0 to 100: **happiness**, **energy**, **affection** and **curiosity**. They are saved between runs.

- Energy goes down with activity and comes back with rest and sleep.
- Happiness and curiosity drift back toward a friendly baseline.
- Affection grows when you pet and play with it, and never decays.
- Being away is never punished: it is rested and happy to see you when you return.
- They change behaviour: a tired Sprout walks slower, naps more and sits instead of chasing; a curious one investigates more; a happy one jumps higher.

## Privacy

- Uses the idle time Windows already tracks (`GetLastInputInfo`) to know *that* you are active or typing. It never reads which keys you press.
- Reads the speaker's peak volume level to notice music, never the audio itself.
- Reads the positions of top-level windows only when *Walk on windows* is on, and checks whether the foreground window is fullscreen. It never reads window contents or takes screenshots.
- Writes only to `%APPDATA%\PixelToy` (settings, state and a small rotating log).

## Debug mode

Turn on *Developer debug overlay* in Settings, or start with `--debug`. A small click-through panel next to Sprout shows:

- its state, priority layer and the reason for the last transition;
- animation and frame;
- the last event;
- position, velocity and whether it is grounded;
- its attributes, active cooldowns and timers;
- FPS and tick rate;
- the top-scored choices.

Every transition is also written to `%APPDATA%\PixelToy\pixeltoy.log`.

## Project layout

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how the parts fit together and how to add animations or states, and [docs/REPORT.md](docs/REPORT.md) for test results, measurements and known limitations.

```
PixelToy.pyw            launcher (no console)
pixeltoy/
  app.py                wires everything together: main loop, input, menu, tray
  core/                 state machine, states, behaviours, decisions, the Pet itself
  animation/            frame data, controller, sprite loading, procedural poses, particles
  physics/              gravity, landing, walking, surfaces
  interaction/          gesture recognition, mapping gestures and commands to behaviour
  environment/          desktop and monitors, activity (idle/away), senses, sound level
  personality/          the four attributes and how events change them
  persistence/          settings schema, character state, atomic JSON files
  platform/             Win32 calls, tray icon, start with Windows
  ui/                   pet window, pixel menu, settings, status, debug overlay
assets/                 sprite sheet, cut frames, frames.json, icons
tools/                  extract_frames.py, make_icon.py, build.ps1
tests/                  headless tests
```

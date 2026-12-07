# PixelToy

A little sprout toy that lives on your Windows desktop.

## Start

Double-click `PixelToy.pyw`, or run:

```powershell
pythonw E:\PixelToy\PixelToy.pyw
```

Needs Python 3 with Pillow (`pip install pillow`). Only one toy runs at a time.

## What it does

- Wanders along the bottom of the screen (the top of the taskbar), walks, runs, hops, sits, stretches and plays.
- Climbs onto the top edges of your windows, walks along them, and rides along when you move the window.
- Gets tired over time and falls asleep on the taskbar (floating Z's). It also naps when you're away from the computer and wakes up to greet you when you come back.
- Hides itself while a fullscreen game or video is in front.

## How it reacts to you

The toy has needs (energy, boredom, wanting company, and how much it likes you) and picks what to do from those and from what you're doing:

| You / your computer | The toy |
|---|---|
| Typing or scrolling | Sits down and quietly keeps you company; no running around, no chatter |
| Stop after a long typing session | Sometimes cheers you on |
| Working ~50 minutes without a pause | Stretches and suggests a break, when you next pause typing |
| Music or video sound playing | Dances, hops to the beat, floats music notes |
| Wiggle the mouse left-right near it | Starts a chase game, pounces at the cursor ("Gotcha!") |
| Rest the cursor next to it | Notices you and smiles |
| Click somewhere on screen | Turns to look |
| Switch to another window | Looks at it; when bored, walks over and may climb on top |
| Close or minimize the window it's standing on | "Hey!" and falls |
| Drag that window around fast | "Whoa!" (it rides along) |
| Plug in the charger / battery low | Happy hop / gets tired and says so |
| First time you're around in the morning | Says good morning |
| Late at night | Yawns and sleeps more |
| Ignore it for a long while | Gets lonely and comes to say hi (at most every 15 min, never while you type) |

Speech bubbles are rate-limited so it doesn't nag. Bubbles and break reminders can be turned off in the right-click menu, which also shows its current mood. How much it likes you is saved between runs.

Privacy: everything is checked locally by polling. The toy only knows *that* a key was pressed, never which one, and it only reads the speaker volume level, not the sound.

## Interacting

| You do | The toy does |
|---|---|
| Click | Hops with hearts, giggles, gets surprised, or plays |
| Click while it sleeps | Wakes up and stretches |
| Click 5 times fast | Runs away |
| Rub the cursor over it | Gets petted (hearts) |
| Drag it | Dangles; let go to drop or throw it |
| Right-click | Menu: play, sleep, chase on/off, size, start with Windows, hide 10 min, quit |

The toy never takes keyboard focus, and clicks on the transparent area around it go straight through to the window below.

## Files

- `pixeltoy/app.py`: physics, animation, input and the basic states
- `pixeltoy/brain.py`: needs, decisions, reactions and speech bubbles
- `pixeltoy/senses.py`: what it notices (typing, mouse, windows, sound, battery, time)
- `pixeltoy/winapi.py`: Win32 calls (overlay window, monitors, window ledges)
- `pixeltoy/sprites.py`: frame loading and the particle sprites
- `tools/extract_frames.py`: cuts `assets/spritesheet.png` into `assets/frames/` (run again if you change the sheet)

Settings are saved in `%APPDATA%\PixelToy\settings.json`.

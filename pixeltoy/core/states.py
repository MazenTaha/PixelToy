"""Behavior states and their rules.

Priority layers (lower number wins):
  1 safety / lifecycle / visibility
  2 physical (picked up, dragged, jumping, falling, landing, recovering)
  3 direct user interaction
  4 explicit user-selected modes (follow, focus, menu commands)
  5 environment and activity (you went idle / away / came back, music, typing)
  6 personality-driven choices
  7 subtle idle details (blinking, turning)

A request at layer L may replace the current state when the current state is
interruptible and L <= the layer the current state was entered at, or when
the current state has finished. Non-interruptible states only yield to
layers 1-2. Each state also has a watchdog (`max_time`) so the toy can never
get stuck, and an optional cooldown that stops the same reaction repeating.
"""
from dataclasses import dataclass

IDLE = "idle"
BLINKING = "blinking"
TURNING = "turning"
CURIOUS = "curious"
OBSERVING = "observing"
HAPPY = "happy"
WALKING = "walking"
RUNNING = "running"
FOLLOWING = "following"
SITTING = "sitting"
SLEEPING = "sleeping"
WAKING = "waking"
PLAYING = "playing"
PETTED = "petted"
PICKED_UP = "picked_up"
DRAGGED = "dragged"
JUMPING = "jumping"
FALLING = "falling"
LANDING = "landing"
RECOVERING = "recovering"
STRETCHING = "stretching"
FOCUS = "focus"
DANCING = "dancing"
CLIMBING = "climbing"

AIRBORNE = {JUMPING, FALLING}
HELD = {PICKED_UP, DRAGGED}
PHYSICAL = AIRBORNE | HELD | {LANDING, RECOVERING}
RESTING = {SITTING, SLEEPING, OBSERVING, FOCUS}


@dataclass(frozen=True)
class StateSpec:
    name: str
    anim: str                   # entry animation (handlers may switch frames)
    layer: int                  # default priority layer
    interruptible: bool = True
    max_time: float = 60.0      # watchdog: forced completion after this long
    cooldown: float = 0.0       # seconds before it may start again (layers >= 3)
    transient: bool = False     # returns to the previous state when done
    activity: str = "idle"      # energy bookkeeping (personality.ENERGY_RATES)
    entry: str = ""
    exit: str = ""


SPECS = {s.name: s for s in [
    StateSpec("activity", "play", 3, max_time=60, activity="play", entry="invited game", exit="finish or cancel"),
    StateSpec(IDLE, "idle", 7, max_time=20,
              entry="nothing more important to do",
              exit="its idle time ends (then a decision is made) or anything else"),
    StateSpec(BLINKING, "blink", 7, max_time=1.0, transient=True,
              entry="natural blink timer (2.5-6 s) while idle", exit="blink animation done"),
    StateSpec(TURNING, "turn", 7, max_time=1.0, transient=True,
              entry="cursor / target behind it while resting", exit="turn animation done"),
    StateSpec(CURIOUS, "curious", 6, max_time=8, cooldown=4,
              entry="cursor approaches or hovers (curiosity), something new appears",
              exit="cursor leaves or 2-6 s pass"),
    StateSpec(OBSERVING, "observe", 5, max_time=180, activity="rest",
              entry="you are typing / working", exit="typing stops for a while"),
    StateSpec(HAPPY, "excited", 3, max_time=6, activity="play",
              entry="after a happy jump, greeting, catching the cursor", exit="1-3 s"),
    StateSpec(WALKING, "walk", 6, max_time=40, activity="walk",
              entry="wander, go to a spot, approach you, investigate",
              exit="arrived, blocked by the screen edge, or timed out"),
    StateSpec(RUNNING, "run", 6, max_time=20, activity="run", cooldown=6,
              entry="burst of energy (zoomies) or long distance", exit="arrived / edge"),
    StateSpec(FOLLOWING, "idle", 4, max_time=1e9, activity="walk",
              entry="follow mode on", exit="follow mode off"),
    StateSpec(SITTING, "sit_down", 6, max_time=900, activity="rest",
              entry="tired, resting, you are idle, or asked to sit",
              exit="rested / you return / interaction (stands up)"),
    StateSpec(SLEEPING, "sleep_in", 5, max_time=4 * 3600, activity="sleep",
              entry="you are away, exhausted, late night, or asked to sleep",
              exit="woken by you, you return, or rested (always via waking)"),
    StateSpec(WAKING, "wake", 5, interruptible=False, max_time=3, activity="rest",
              entry="leaving sleep", exit="wake animation done -> stretch"),
    StateSpec(PLAYING, "play", 6, max_time=12, cooldown=5, activity="play",
              entry="double click, menu, or playful mood", exit="2-5 s or tired"),
    StateSpec(PETTED, "petted", 3, max_time=15, activity="rest",
              entry="cursor rubs over it", exit="petting stops for 0.8 s"),
    StateSpec(PICKED_UP, "picked_up", 2, interruptible=False, max_time=600, activity="carried",
              entry="click and hold", exit="dragged, or released"),
    StateSpec(DRAGGED, "dangle", 2, interruptible=False, max_time=600, activity="carried",
              entry="held and moved", exit="released -> falls with the throw speed"),
    StateSpec(JUMPING, "rise", 2, interruptible=False, max_time=6, activity="play",
              entry="jump launched", exit="top of the jump -> falling"),
    StateSpec(FALLING, "fall", 2, interruptible=False, max_time=10, activity="idle",
              entry="no ground underneath / released / thrown", exit="touches ground"),
    StateSpec(LANDING, "land", 2, interruptible=False, max_time=2,
              entry="soft touchdown", exit="landing animation done"),
    StateSpec(RECOVERING, "balance", 2, interruptible=False, max_time=4,
              entry="hard touchdown or dizzy", exit="balance regained"),
    StateSpec(STRETCHING, "stretch", 5, max_time=4, activity="rest",
              entry="after waking, long sit, break reminder", exit="stretch animation done"),
    StateSpec(FOCUS, "focus", 4, max_time=1e9, activity="rest",
              entry="focus mode on", exit="focus mode off"),
    StateSpec(DANCING, "dance", 5, max_time=300, activity="dance",
              entry="music is playing", exit="music stops, you type, or tired"),
    StateSpec(CLIMBING, "look_up", 6, interruptible=False, max_time=90, activity="climb",
              entry="walked to a corner to climb a rope",
              exit="slid back down (or picked up off the rope)"),
]}

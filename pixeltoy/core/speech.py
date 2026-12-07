"""What the toy says, and when it is allowed to say it (rate limited)."""

LINES = {
    "morning": ["Good morning!", "Morning!", "Hi! New day!"],
    "welcome": ["Welcome back!", "You're back!", "Missed you!"],
    "welcome_big": ["Yay, you're back!", "There you are!"],
    "break": ["Stretch break?", "Time for a break?", "Drink some water!", "Rest your eyes?"],
    "late": ["It's late...", "Sleepy time?"],
    "battery_low": ["Battery low!", "Charge me?"],
    "plugged": ["Yum, power!", "Ahh, charging!"],
    "music": ["Ooh, music!", "Dance time!"],
    "chase": ["Gonna get you!", "Hehe!"],
    "caught": ["Gotcha!", "Got it!"],
    "play": ["Play time!", "Wheee!", "Yay!"],
    "petted": ["Hehe", "That tickles!", "More!"],
    "woken": ["Huh?!", "Five more minutes...", "Wha-?"],
    "throw": ["Wheee!", "Weee!"],
    "ouch": ["Ouch...", "Dizzy...", "Whoa..."],
    "dizzy": ["Too many clicks!", "Spinny..."],
    "hey": ["Hey!", "Whoa!"],
    "whee": ["Whoa!", "Slow down!"],
    "cheer": ["Nice work!", "You got this!"],
    "curious": ["Ooh?", "What's that?", "Hmm?"],
    "sleepy": ["*yawn*", "So sleepy..."],
    "tired": ["Need a rest...", "*pant*"],
    "hello": ["Hi!", "Hello!"],
    "follow": ["Right behind you!", "Lead the way!"],
    "focus": ["I'll be quiet.", "Shh..."],
}


class Speech:
    """Holds the current bubble; refuses to chatter."""

    def __init__(self, rng):
        self.rng = rng
        self.enabled = True
        self.text = None
        self.until = 0.0
        self.serial = 0               # bumps when a new line starts (renderer redraws)
        self.last = -1e9
        self.said = {}

    def say(self, key, now, important=False, cooldown=60.0, seconds=2.6, muted=False):
        """muted: the situation forbids chatter (focus mode, typing, fullscreen)."""
        if not self.enabled or key not in LINES:
            return False
        if muted and not important:
            return False
        gap = 2.5 if important else 25.0
        if now - self.last < gap or now - self.said.get(key, -1e9) < cooldown:
            return False
        self.last = now
        self.said[key] = now
        self.text = self.rng.choice(LINES[key])
        self.until = now + seconds
        self.serial += 1
        return True

    def clear(self):
        if self.text is not None:
            self.text = None
            self.serial += 1

    def update(self, now):
        if self.text is not None and now >= self.until:
            self.clear()

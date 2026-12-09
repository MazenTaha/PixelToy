"""Invited activities. Each round owns its cue, deadline and score."""

from .states import AIRBORNE, HELD

GAMES = {"chase":"Cursor chase", "tag":"Tag", "trail":"Follow the cursor",
         "hide":"Hide and seek", "reaction":"Reaction time", "jump":"Jump challenge",
         "rhythm":"Foot tapping", "hurdle":"Obstacle jump", "memory":"Leaf memory"}
TAPS = {"single": "دوسة", "double": "دوستين"}   # how the memory game names each tap


class Games:
    def __init__(self, pet):
        self.pet = pet
        self.key = ""
        self.cue = ""
        self.score = 0
        self.last_result = ""
        self.marker = None

    def start(self, key):
        p = self.pet
        if (key not in GAMES or not p.body.grounded or p.machine.state in
                AIRBORNE|HELD|{"sleeping","waking","landing","recovering"} or p.settings.focus_mode):
            return False
        if not p.machine.request("activity",3,"invited to "+GAMES[key],restart=True):
            return False
        self.key = key
        self.score = 0
        self.deadline = p.now+45
        self.pattern = [p.rng.choice(("single","double")) for _ in range(3)]
        self.started = p.now
        self.last_result = ""
        self.latencies=[]
        self.next_round()
        p.mind.remember("game."+key)
        p.mind.remember("games")
        p.mind.feel("playful")
        p.say("play",important=True)
        return True

    def next_round(self):
        p,k = self.pet,self.key
        self.round_at = p.now
        self.go = p.now+p.rng.uniform(1.3,2.4)
        self.phase = "wait"
        self.armed = False
        self.marker = None

        lo,_,hi,_ = p.bounds
        self.target = (hi-p.half_w-2*p.scale if p.body.x<(lo+hi)/2 else lo+p.half_w+2*p.scale)
        if k in ("hide","tag"):
            span=min(75*p.scale,abs(self.target-p.body.x))
            self.target=p.body.x+span*(1 if self.target>p.body.x else -1)
        if k=="trail":
            travel=(hi-lo)/max(1,p.move.gait(p.pers.speed_factor()).walk)
            self.deadline=max(self.deadline,p.now+travel+12)
        if k=="hurdle":
            self.dir = 1 if self.target>p.body.x else -1
            self.marker = p.body.x+self.dir*18*p.scale
        self.cue = {"chase":"خدني بعيد وبعدين سيبني أمسكك!",
                    "tag":"امسكني بكليك لو تقدر!", "trail":"ودّيني لحد الحافة "+("اليمين" if self.target>p.body.x else "الشمال")+".",
                    "hide":"بص الناحية التانية لحد ما أستخبى.", "reaction":"استنى لما أقول دلوقتي، وبعدين اضغط.",
                    "jump":"اضغط لما ورقي يقف.", "rhythm":"اخبط على التالتة.",
                    "hurdle":"اضغط عشان أنط فوق الحاجز.",
                    "memory":"احفظ: "+" / ".join(TAPS[t] for t in self.pattern)}[k]

    def finish(self, result):
        if not self.key:
            return
        p=self.pet
        self.last_result=f"{GAMES[self.key]}: {result} ({self.score}/3)"
        if self.key=="reaction" and self.latencies:
            self.last_result+=f" · {min(self.latencies):.0f} ms best"
        self.key=self.cue=""
        self.marker=None
        if p.machine.state=="activity":
            p.machine.complete("game "+result)
        if result=="won":
            p.pers.apply("played")
            p.mind.feel("proud")
            if p.body.grounded:
                p.machine.request("happy",3,"completed game",dur=1.6)
            p.say("win",important=True,cooldown=8)
        elif result in ("time up","sequence missed"):
            p.say("lose",important=True,cooldown=8)

    def point(self):
        self.score+=1
        if self.score>=3:
            self.finish("won")
        else:
            self.next_round()

    def update(self, dt):
        if not self.key:
            return
        p,k=self.pet,self.key
        if (p.settings.focus_mode or p.p.fullscreen or p.activity.level=="away" or
                p.machine.state not in AIRBORNE|{"activity","landing","recovering"}):
            self.finish("cancelled")
            return
        if p.now>=self.deadline:
            self.finish("time up")
            return
        if p.machine.state!="activity":
            return
        if self.phase=="air":
            if k!="hurdle" or self.dir*(p.body.x-self.marker)>=0:
                self.point()
            else:
                self.next_round()
            return
        if not p.behaviors._grounded_ok():
            self.finish("cancelled")
            return
        dx,_,distance = p.cursor_rel()
        if k in ("tag","trail","hide","chase"):
            target = p.p.cursor[0] if k in ("trail","chase") else self.target
            target = min(max(target,p.bounds[0]+p.half_w),p.bounds[2]-p.half_w)
            run = abs(target-p.body.x)>60*p.scale
            gait = p.move.gait(p.pers.speed_factor())
            arrived,wall,direction = p.move.steer_to(p.body,target,gait.run if run else gait.walk,
                                                      dt,p.bounds,p.half_w,3*p.scale)
            if direction:
                p.facing=direction
            p.behaviors.play("sit" if arrived else "run" if run else "walk",restart=False)
            if k=="tag" and arrived:
                lo,_,hi,_ = p.bounds
                self.target=lo+p.half_w if p.body.x>(lo+hi)/2 else hi-p.half_w
            if k=="hide" and arrived:
                self.phase="hidden"
                p.behaviors.play("sit",restart=False)
                self.cue=""  # exposed leaves are the clue
            if k=="chase":
                self.armed |= abs(dx)>40*p.scale
                if self.armed and distance<18*p.scale:
                    if self.score == 0:
                        p.say("caught", important=True)
                    self.point()
            if k=="trail" and abs(self.target-p.body.x)<25*p.scale:
                self.point()
        elif k in ("jump","reaction") and p.now>=self.go:
            self.cue="دلوقتي! اضغط!"
            p.behaviors.play("excited",restart=False)
            if p.now>self.go+2:
                self.next_round()
        elif k=="rhythm":
            beat=int((p.now-self.round_at)/.75)%3
            self.cue=("واحد","اتنين","اخبط!")[beat]
            p.behaviors.play(("play","giggle","excited")[beat],restart=False)
        elif k=="memory" and p.now-self.round_at>3:
            self.phase="recall"
            self.cue=f"عيد الدوسات ({self.score+1}/3)."

    def gesture(self,name, data=None):
        if not self.key:
            return False
        if name in ("hold","drag_start"):
            self.finish("cancelled")
            return False
        if name not in ("click","double_click"):
            return True
        p,k=self.pet,self.key
        if p.machine.state!="activity":
            return True
        pressed=min(p.now,(data or {}).get("pressed_at",p.now))
        if k=="tag" or k=="hide" and self.phase=="hidden":
            self.point()
        elif k=="memory" and self.phase=="recall":
            if ("single" if name=="click" else "double")==self.pattern[self.score]:
                self.score+=1
                if self.score==3:
                    self.finish("won")
            else:
                self.finish("sequence missed")
        elif ((k=="rhythm" and pressed>=self.round_at and int((pressed-self.round_at)/.75)%3==2)
              or (k=="reaction" and self.go<=pressed<=self.go+2)):
            if k=="reaction":
                self.latencies.append(1000*(pressed-self.go))
            self.point()
        elif k=="hurdle" or k=="jump" and self.go<=pressed<=self.go+2:
            if p.behaviors.jump(25, self.dir*45 if k=="hurdle" else 0,layer=3,reason="game jump",
                                then=("activity",3,{})):
                self.phase="air"
        return True


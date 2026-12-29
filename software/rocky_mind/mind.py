"""Rocky's feelings. They last, they fade, and they decide which face fits and when.

    mind = Mind(face)
    mind.step(Sight(present=True, size=0.15, faces=1))      # often, with what the camera sees
    mind.heard("you're so cute")                            # everything you say
    mind.said("happy", 0.8)                                 # the feeling Claude picked for its answer
    mind.happened("finished")                               # anything in reactions.py
    mind.describe()                                         # a sentence for Claude about how Rocky feels
"""
import json
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime
from math import exp
from pathlib import Path

from .reactions import MOMENTS, REACTIONS, meaning

FILE = Path(os.environ.get("ROCKY_MIND", Path.home() / ".config" / "rocky" / "mind.json"))
KEPT = {"cheer": (-1, 1), "upset": (0, 1), "bond": (0, 1), "playful": (0, 1), "sensitive": (0, 1), "last_seen": (0, 1e11)}
GOOD = "happy excited laughing love proud wink cheeky starstruck relieved cool mischievous".split()
BAD = "sad worried pleading exhausted".split()
CROSS = "annoyed grumpy frustrated".split()
HOURS = [(0, .3), (4, .1), (7, .5), (10, .85), (14, .7), (18, .75), (21, .55), (24, .3)]     # how lively Rocky is over a day


@dataclass
class Sight:
    present: bool = False
    size: float = 0.0               # how much of the picture's width the face fills
    faces: int = 0


def clamp(v, low=0.0, high=1.0):
    return min(max(v, low), high)


def daily_energy(moment):
    hour = moment.hour + moment.minute / 60
    for (a, x), (b, y) in zip(HOURS, HOURS[1:]):
        if a <= hour <= b:
            return x + (y - x) * (hour - a) / (b - a)
    return 0.3


class Mind:
    def __init__(self, face, clock=time.monotonic, wall=datetime.now, rng=None, file=None, note=None):
        self.face, self.clock, self.wall, self.rng = face, clock, wall, rng or random.Random()
        self.file, self.note = Path(file or FILE), note or (lambda words: None)
        self.listener = lambda event: None              # told about everything that happens
        self.cheer, self.upset, self.boredom = 0.2, 0.0, 0.0
        self.bond = 0.0                                 # grows over days together
        self.playful, self.sensitive = 0.6, 0.5         # its character
        self.last_seen = 0.0                            # the date and time, so it survives a restart
        self._load()
        now = clock()
        self.energy = daily_energy(wall())
        self.present, self.since, self.why = False, now, "just started"
        self.sat_since = None
        self.on = True                                  # off: still notices who is there, but feels nothing
        self._last, self._gone, self._here = now, None, None
        self._blips, self._close, self._crowd = [], None, None
        self._shown, self._recent = {}, []
        self._moment = now + 60
        self._look_again, self._saved = now, now
        self._asleep, self._late, self._chatted = face.asleep, None, -1e9

    # --- things that happen --------------------------------------------------------
    def happened(self, event):
        """Feel it, and show it if the face isn't busy. Gives the face it chose, or None."""
        r, now = REACTIONS[event], self.clock()
        self.listener(event)
        if not self.on:
            return None
        self.cheer = clamp(self.cheer + r.cheer * (1.3 if r.cheer < 0 and self.sensitive > 0.6 else 1), -1, 1)
        self.energy, self.upset = clamp(self.energy + r.energy), clamp(self.upset + r.upset)
        self.boredom = clamp(self.boredom - 0.3)
        if now - self._shown.get(event, -1e9) < r.rest or self.face.asleep or not self.face.free:
            return None
        self._shown[event] = now
        face = self._pick(r.faces)
        self._show(face, r.seconds, r.why)
        return face

    def roused(self):
        """Woken by seeing you, so not grumpy about it."""
        self._asleep = False

    def try_out(self, event):
        """For testing: react now, whatever is on the screen and however recently it happened."""
        self._shown.pop(event, None)
        self.face.rest()
        return self.happened(event)

    def heard(self, text):
        """React to the tone of what you say. Gives the event it noticed, or None."""
        self._chatted, self.boredom = self.clock(), 0.0
        self.energy = clamp(self.energy + 0.03)
        self.bond = clamp(self.bond + 0.002)
        event = meaning(text) if self.on else None
        if event:
            self.happened(event)
        return event

    def said(self, emotion, strength=0.5):
        """The feeling behind Rocky's own answer rubs off on its mood."""
        if not self.on:
            return
        if emotion in GOOD:
            self.cheer = clamp(self.cheer + 0.1 * strength, -1, 1)
        elif emotion in BAD:
            self.cheer = clamp(self.cheer - 0.08 * strength, -1, 1)
        elif emotion in CROSS:
            self.upset = clamp(self.upset + 0.1 * strength)

    # --- every moment ----------------------------------------------------------------
    @property
    def company(self):
        """True while the camera sees more than one person."""
        return self._crowd is not None

    def step(self, sight=None):
        now, wall = self.clock(), self.wall()
        dt = clamp(now - self._last, 0, 5)
        self._last = now
        self._drift(dt, wall)
        if self.face.asleep != self._asleep:
            self._asleep = self.face.asleep
            if not self._asleep and not self.face.ringing:
                self.happened("woken")
        if sight:
            self._watch(sight, now, wall)
        if now >= self._look_again:
            self._look_again = now + 5
            self.face.mood = self.resting_face(now)
        if now >= self._moment and self.on:
            self._moment = now + self.rng.uniform(70, 260) / (0.5 + self.playful * 0.5 + self.energy * 0.5)
            if self.present and self.face.free and not self.face.asleep:
                self._show(self._pick(MOMENTS), self.rng.uniform(1.8, 3.2), "just because")
        if now - self._saved > 300:
            self.save()

    def _drift(self, dt, wall):
        """Everything fades back to normal: a grudge in minutes, a good mood in an hour or so."""
        self.cheer += (0.15 - self.cheer) * (1 - exp(-dt / 2400))
        self.upset *= exp(-dt / 420)
        self.energy += (daily_energy(wall) - self.energy) * (1 - exp(-dt / 1200))
        quiet = self.present and self._last - self._chatted > 300
        self.boredom = clamp(self.boredom + (dt / 2400 if quiet else -dt / 600))
        if self.present:
            self.bond = clamp(self.bond + dt / (60 * 3600))     # about 60 hours together to become best friends

    def _watch(self, sight, now, wall):
        stamp = wall.timestamp()
        if sight.present:
            self._here = self._here if self._here is not None else now
            if self._gone is not None and self.present:
                if 0.4 < now - self._gone < 3:                  # hidden for a moment
                    self._blips = [b for b in self._blips if now - b < 12] + [now]
                    if len(self._blips) >= 3:
                        self._blips = []
                        self.happened("peekaboo")
            self._gone = None
            if not self.present and now - self._here >= 0.8:
                self._arrived(now, wall, stamp - self.last_seen if self.last_seen else None)
            if self.present:
                self.last_seen = stamp
                if sight.size > 0.42:
                    self._close = self._close if self._close is not None else now
                    if now - self._close > 0.5:
                        self.happened_once("close")
                elif sight.size < 0.34:
                    self._close = None
                if sight.faces > 1:
                    self._crowd = self._crowd if self._crowd is not None else now
                    if now - self._crowd > 2:
                        self.happened_once("company")
                else:
                    self._crowd = None
                night = wall.date() if wall.hour < 4 else None
                if night and night != self._late and self.face.free:
                    self._late = night
                    self.happened("late")
        else:
            self._here, self._crowd, self._close = None, None, None
            self._gone = self._gone if self._gone is not None else now
            if self.present and now - self._gone > 8:
                self.present, stayed, self.since = False, self._gone - self.since, now
                if stayed > 60:
                    self.happened("left")
            if self.sat_since is not None and now - self._gone > 300:
                self.sat_since = None

    def happened_once(self, event):
        """For things that go on for a while: feel them again only when they may show again."""
        if self.clock() - self._shown.get(event, -1e9) >= REACTIONS[event].rest and self.face.free and not self.face.asleep:
            self.happened(event)

    def _arrived(self, now, wall, away):
        self.present, self.since = True, now
        self.sat_since = self.sat_since if self.sat_since is not None else now
        before = datetime.fromtimestamp(self.last_seen).date() if self.last_seen else None
        if away is None:
            event = "hello"
        elif before != wall.date() and 4 <= wall.hour < 12:
            event = "good_morning"
        elif away > 4 * 3600:
            event = "missed_you"
        elif away > 900:
            event = "welcome_back"
        else:
            event = "back"
        self.happened(event)

    # --- choosing faces -----------------------------------------------------------------
    def resting_face(self, now=None):
        """The face it wears when nothing is going on."""
        if not self.on:
            return "neutral"
        now = self.clock() if now is None else now
        stay = lambda face, start, stop: start if self.face.mood != face else stop       # no flickering back and forth
        if self.upset > stay("grumpy", 0.55, 0.3):
            return "grumpy"
        if self.cheer < stay("sad", -0.45, -0.25):
            return "sad"
        if self.energy < stay("sleepy", 0.25, 0.35):
            return "sleepy"
        if not self.present and now - self.since > 90:
            return "daydreaming"
        if self.boredom > stay("bored", 0.75, 0.5):
            return "bored"
        return "neutral"

    def _pick(self, options):
        weights = {f: max(0.0, w(self) if callable(w) else w) * (0.25 if f in self._recent else 1) for f, w in options.items()}
        total = sum(weights.values())
        face = self.rng.choices(list(weights), list(weights.values()))[0] if total > 0 else next(iter(options))
        self._recent = (self._recent + [face])[-3:]
        return face

    def _show(self, face, seconds, why):
        self.why = why
        self.face.show(face, seconds=seconds)
        self.note(f"{face.replace('_', ' ').capitalize()}: {why}")

    # --- telling others ------------------------------------------------------------------
    def describe(self):
        """For Claude's instructions, so its words match its face. Holds no names or pictures."""
        if not self.on:
            return "Your feelings are switched off. Be plain and calm."
        level = lambda v, low, high: 0 if v < low else 2 if v > high else 1
        feel = [["a bit down", "content", "cheerful"][level(self.cheer, -0.2, 0.45)], ["sleepy", "calm", "lively"][level(self.energy, 0.3, 0.7)]]
        if self.upset > 0.3:
            feel.append("a little hurt by something they said")
        if self.boredom > 0.6:
            feel.append("bored")
        text = f"Right now you feel {', '.join(feel)}. Let it colour your tone lightly, and never let it make you unhelpful."
        text += [" You two only met recently.", " You know each other fairly well.", " You're close friends by now."][level(self.bond, 0.15, 0.6)]
        if self.sat_since is not None and (hours := (self.clock() - self.sat_since) / 3600) > 1.5:
            text += f" They've been at the desk for about {hours:.0f} hours."
        return text

    def report(self):
        return dict(cheer=round(self.cheer, 2), energy=round(self.energy, 2), upset=round(self.upset, 2), boredom=round(self.boredom, 2),
                    bond=round(self.bond, 2), face=self.face.name, resting=self.face.mood, why=self.why, present=self.present)

    def save(self):
        self._saved = self.clock()
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            spare = self.file.with_suffix(".new")
            spare.write_text(json.dumps({k: getattr(self, k) for k in KEPT}))
            spare.replace(self.file)
        except OSError as problem:
            self.note(f"Couldn't save my mood: {problem}")

    def _load(self):
        try:
            saved = json.loads(self.file.read_text())
        except (OSError, ValueError):
            return
        for name, (low, high) in KEPT.items():
            value = saved.get(name) if isinstance(saved, dict) else None
            if isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high:
                setattr(self, name, value)

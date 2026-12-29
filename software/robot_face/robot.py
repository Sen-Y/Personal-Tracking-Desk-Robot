"""The face itself. Tell it what to show, then ask for a picture as often as you like.

    face = RobotFace()
    face.show("happy", seconds=2)          # goes back to neutral by itself
    face.show("event", time="10:30", title="Standup", when="in 10 min")
    face.look_at(0.5, 0)                   # -1 to 1, right and down are positive
    picture = face.render()                # a 320 x 170 Pillow image
"""
import random
import time
from math import exp, sin

from . import eyes
from .dots import Canvas
from .extras import EXTRAS
from .faces import FACES
from .motion import MOVES
from .screens import CARDS, LEVEL_COLOURS, SCREENS

FULL = ((98, 85), (222, 85), 1.0)       # eye centres and size when they fill the screen
SIDE = ((44, 85), (94, 85), 0.58)       # ...and when they make room for something

ALL = {**{n: "face" for n in FACES}, **{n: "screen" for n in SCREENS}}


def ease(k):
    k = min(max(k, 0.0), 1.0)
    return k * k * (3 - 2 * k)


def mix(a, b, k):
    return a + (b - a) * k


class RobotFace:
    def __init__(self, clock=time.monotonic, rng=None, lively=True):
        self.clock, self.rng, self.lively = clock, rng or random.Random(), lively
        self.canvas = Canvas()
        self.home = "neutral"
        self.voice = 0.0                # loudness of Rocky's own voice, 0 to 1, for "speaking"
        self._target = self._gaze = (0.0, 0.0)
        now = clock()
        self._last = now
        self._set("neutral", {}, now - 10)
        self._old = None
        self._until = None
        self._blink_at = now + 2.0
        self._dart, self._dart_at = (0.0, 0.0), now

    # --- telling it what to do ------------------------------------------------
    def show(self, name, seconds=None, **data):
        """Show a face or screen. Unknown names show the neutral face instead of crashing."""
        now = self.clock()
        if name not in ALL:
            name, data = self.home, {}
        if name in CARDS and data.get("level", "normal") not in LEVEL_COLOURS:
            data["level"] = "normal"
        self._until = now + seconds if seconds else None
        if name == self.name and name in FACES:
            return                      # already there, so don't restart it
        self._old = (self._shown, self._side_now, self.name, self._data, self._start)
        self._set(name, data, now)

    def look_at(self, x, y):
        self._target = (min(max(x, -1), 1), min(max(y, -1), 1))

    def blink(self):
        self._blink_at = self.clock()

    # --- drawing ----------------------------------------------------------------
    def _set(self, name, data, now):
        self.name, self._start = name, now
        self._screen = SCREENS.get(name) if name not in FACES else None
        self._face = FACES[self._screen.face if self._screen else name]
        self._data = {**(self._screen.data if self._screen else {}), **data}
        self._shown = (self._face.left, self._face.right)
        self._side_now = 1.0 if self._screen and self._screen.side else 0.0

    def _posed(self, eye, side, t):
        """The eye with this moment's movement added."""
        move = self._screen.move if self._screen else self._face.move
        x, y, taller, tilt, px, py = MOVES[move](t, self.voice)
        rest = self._screen.look if self._screen else (0, 0)
        gx, gy = self._gaze[0] * self._face.follow, self._gaze[1] * self._face.follow
        return eye.but(dx=eye.dx + x, dy=eye.dy + y, h=eye.h * (1 + taller), tilt=eye.tilt + tilt,
                       px=eye.px + px + (rest[0] + gx) * 15, py=eye.py + py + (rest[1] + gy) * 13)

    def _life(self, now):
        """Smooth the gaze and keep it alive with blinks and tiny eye movements."""
        step = min(max(now - self._last, 0), 0.2)
        self._last = now
        if self.lively and now >= self._dart_at:
            self._dart = (self.rng.uniform(-0.16, 0.16), self.rng.uniform(-0.1, 0.1)) if self.rng.random() < 0.6 else (0, 0)
            self._dart_at = now + self.rng.uniform(0.9, 2.6)
        k = 1 - exp(-step * 14)
        goal = (self._target[0] + self._dart[0], self._target[1] + self._dart[1])
        self._gaze = tuple(mix(a, b, k) for a, b in zip(self._gaze, goal))
        since = now - self._blink_at
        if since > 0.22:
            if self.lively:
                self._blink_at = now + (0.05 if self.rng.random() < 0.15 else self.rng.uniform(3, 7))
            return 0.0
        return sin(3.1416 * since / 0.22) ** 0.7 if since > 0 else 0.0

    def render(self):
        now = self.clock()
        if self._until and now >= self._until:
            self._until = None
            self.show(self.home)
        t = now - self._start
        blink = self._life(now)
        c = self.canvas
        c.clear()

        wants_side = 1.0 if self._screen and self._screen.side else 0.0
        target = tuple(self._posed(e, s, t) for e, s in ((self._face.left, 1), (self._face.right, -1)))
        shown, side = target, wants_side
        length = 0.08 if self._face.snap else 0.3
        if self._old and t < 0.6:
            before, side_before, old_name, old_data, old_start = self._old
            k = ease(t / length)
            shown = tuple(eyes.blend(a, b, k) for a, b in zip(before, target))
            shut = [0 if eyes.same_family(a, b) else 1 - abs(2 * k - 1) for a, b in zip(before, target)]
            side = mix(side_before, wants_side, ease(t / 0.35))
            old_screen = SCREENS.get(old_name) if old_name not in FACES else None
            if old_screen and t < 0.18:
                c.shift = 210 * ease(t / 0.18) if old_screen.side else 0
                if old_screen.side or t < 0.06:
                    old_screen.draw(c, now - old_start, old_data)
                c.shift = 0
        else:
            shut = (0, 0)
        self._shown, self._side_now = shown, side

        size = mix(FULL[2], SIDE[2], side)
        for i, (eye, s) in enumerate(zip(shown, (1, -1))):
            cx, cy = mix(FULL[i][0], SIDE[i][0], side), mix(FULL[i][1], SIDE[i][1], side)
            if self._face.extra == "shades" and t > 0.2:
                continue                # hidden behind the sunglasses
            eyes.draw(c, eye, cx, cy, s, size, max(blink, shut[i]), colour=self._face.colour, t=t)

        if self._screen:
            enter = ease((t - 0.15) / 0.3) if self._old else 1.0
            if enter > 0:
                c.shift = 210 * (1 - enter) if self._screen.side else 0
                self._screen.draw(c, t, self._data)
                c.shift = 0
        if self._face.extra and t > 0.2 and (not self._screen or self._screen.extras):
            EXTRAS[self._face.extra](c, t, self.voice)
        return c.image()

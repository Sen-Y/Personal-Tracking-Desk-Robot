"""Follows a person: the eyes move at once, then the head turns after them.

The camera sits in the head and turns with it. So each sighting is turned into a direction in
the room, using where the head pointed when that picture was taken.
"""
import threading
import time
from collections import deque
from datetime import datetime

import cv2

from .head import clamp
from .vision import choose, direction, position

ORANGE, BLUE, GREY = (79, 120, 226), (227, 212, 127), (170, 170, 170)      # blue, green, red


class Tracker:
    def __init__(self, camera, finder, head, face, tuning, clock=time.monotonic):
        self.camera, self.finder, self.head, self.face, self.tuning = camera, finder, head, face, tuning
        self.clock = clock
        self.lock = threading.RLock()
        self.mind = None                        # a rocky_mind.Mind, to react to what is seen
        self.screen = None                      # Rocky's own screen, if it has one
        self.following = True                   # off means the sliders move the head
        self.where = None                       # the person's direction in the room, in degrees
        self.seen_at = -1e9
        self.state = "Looking for someone"
        self.log = deque(maxlen=60)
        self.camera_problem = None
        self.watching = True                    # off means the camera itself is closed
        self.reopen = None                      # opens the camera again
        self._closed, self._tried = False, 0.0
        self.fps = self.think_ms = 0.0
        self.count = self.frames = 0
        self._target = None
        self._settled = True
        self._last_step = self._last_picture = None
        self._views = {}
        self._news = threading.Condition()
        self._running = False
        self._threads = []

    # --- seeing ----------------------------------------------------------------
    def see(self, picture, taken):
        """Look at one picture. `taken` is when the camera caught it."""
        t = self.tuning
        if t.upside_down:
            picture = cv2.flip(picture, -1)
        begun = time.perf_counter()
        faces = self.finder.find(picture)
        took = (time.perf_counter() - begun) * 1000
        shape = picture.shape[:2]
        with self.lock:
            if not self.watching:
                return picture, [], None
            sure = [f for f in faces if f.sure >= t.certainty]
            # Follow whoever was followed before, even if the head has turned since.
            last, pose = self._target, self.head.camera_at(taken)
            if last is not None and self.where and taken - self.seen_at < t.patience:
                x, y = position((self.where[0] - pose[0], self.where[1] - pose[1]), t.camera_view, shape)
                last.x, last.y = x - last.w / 2, y - last.h * 0.42
            else:
                last = None
            target = choose(sure, last, taken - self.seen_at)
            if target:
                right, up = direction(target.middle, t.camera_view, shape)
                spot = (pose[0] + right, pose[1] + up)
                fresh = self.where is None or taken - self.seen_at > 1
                k = 1.0 if fresh else 0.55      # steadies a jittery box
                self.where = spot if fresh else tuple(a + (b - a) * k for a, b in zip(self.where, spot))
                self._target, self.seen_at = target, taken
            if len(sure) != self.count:
                self.note("Nobody in view" if not sure else f"I see {len(sure)} face{'s' * (len(sure) > 1)}")
            self.count = len(sure)
            self.frames += 1
            if self._last_picture is not None and taken > self._last_picture:
                self.fps += (1 / (taken - self._last_picture) - self.fps) * 0.1
            self._last_picture = taken
            self.think_ms += (took - self.think_ms) * (0.1 if self.frames > 1 else 1)
        return picture, faces, target

    # --- moving ----------------------------------------------------------------
    def step(self, now):
        """Move the eyes and head a little. Call about 50 times a second."""
        t, head = self.tuning, self.head
        with self.lock:
            dt = clamp(now - self._last_step, 0, 0.1) if self._last_step is not None else 0.02
            self._last_step = now
            unseen = now - self.seen_at
            if self.face.asleep:
                state, look = "Asleep, holding still", (0, 0)
                self._settled = True
                head.stop()
                head.rest()                     # no buzzing motors at night
            elif not self.following:
                state, look = "You're driving", self._look(self.where) if self.where and unseen < 1 else (0, 0)
            elif not self.watching:
                state, look = "Camera off", (0, 0)
                head.aim(0, 0)
            elif self.where and unseen < t.patience:
                state = "Following you" if unseen < 0.6 else "Lost you, waiting"
                gap = max(abs(self.where[0] - head.pan), abs(self._reachable_tilt() - head.tilt) * 1.5)
                if gap > t.dead_zone:
                    self._settled = False
                elif gap < 1:
                    self._settled = True
                if not self._settled:
                    head.aim(*self.where)
                look = self._look(self.where)
            else:
                state, look = "Looking for someone", (0, 0)
                if self.where:
                    self.where = self._target = None
                self._settled = True
                head.aim(0, 0)
            if self.camera_problem and self.watching:
                state = "No picture from the camera"
            if state != self.state:
                self.note(state)
                self.state = state
            head.step(now, dt)
            self.face.look_at(*look)
            if self.mind:
                self._feel(unseen < 0.4)

    def _feel(self, seen):
        """Feelings are extra: a mistake in them must not stop the head."""
        from rocky_mind import Sight
        try:
            self.mind.step(Sight(seen, self._target.w if seen and self._target else 0.0, self.count) if self.watching and not self.camera_problem else None)
        except Exception as problem:
            self.mind = None
            self.note(f"Feelings switched off by an error: {problem!r}")

    def _reachable_tilt(self):
        return clamp(self.where[1], -self.tuning.tilt_limit, self.tuning.tilt_limit)

    def _look(self, where):
        """The screen faces the person, so the camera's right is the screen's left."""
        reach = self.tuning.eye_reach
        return -(where[0] - self.head.pan) / reach, -(where[1] - self.head.tilt) / reach

    # --- the controls ------------------------------------------------------------
    def follow(self, on):
        with self.lock:
            self.following = on
            self._settled = False
            self.head.stop()
            self.note("Following turned " + ("on" if on else "off"))

    def watch(self, on):
        """Off closes the camera, so nothing can look through it. The camera's own thread does the closing."""
        with self.lock:
            if self.watching != on:
                self.watching = on
                self.where = self._target = None
                self.seen_at, self.count = -1e9, 0
                self.fps, self._last_picture = 0.0, None
                self.note("Camera turned " + ("on" if on else "off"))

    def drive(self, pan, tilt):
        with self.lock:
            if not self.following:
                self.head.aim(pan, tilt)

    def motors(self, on):
        with self.lock:
            self.head.power(on)
            self._settled = False
            self.note("Motors " + ("on, starting from the middle" if on and self.head.servos.real else "on" if on else "off"))

    def halt(self):
        """The big stop button: motors off, and nothing moves until told."""
        with self.lock:
            self.following = False
            self.head.power(False)
            self.note("STOPPED. Motors off")

    def note(self, words):
        self.log.append((datetime.now().strftime("%H:%M:%S"), words))

    def report(self):
        with self.lock:
            now = self.clock()
            return dict(
                state=self.state, following=self.following, motors=self.head.powered, real=self.head.servos.real,
                camera=self.camera.name, problem=self.camera_problem if self.watching or not self._closed else None, watching=self.watching, faces=self.count, fps=round(self.fps, 1),
                think=round(self.think_ms, 1), pan=round(self.head.pan, 1), tilt=round(self.head.tilt, 1),
                goal=[round(g, 1) for g in self.head.goal], where=self.where and [round(w, 1) for w in self.where],
                fresh=now - self.seen_at < 0.6, sure=round(self._target.sure, 2) if self._target else None,
                asleep=self.face.asleep, view=self.tuning.camera_view, limit=self.tuning.pan_limit, log=list(self.log)[-14:])

    # --- running for real ----------------------------------------------------------
    def start(self):
        self._running = True
        self._threads = [threading.Thread(target=job, daemon=True) for job in (self._watch, self._move, self._paint)]
        for thread in self._threads:
            thread.start()

    def close(self):
        self._running = False
        for thread in self._threads:
            thread.join(2)
        with self.lock:
            self.head.power(False)
        if self.screen:
            self.screen.close()
        if not self._closed:
            self.camera.close()

    def _watch(self):
        import numpy as np
        while self._running:
            try:
                if not self.watching:
                    if not self._closed:
                        self.camera.close()
                        self._closed, self.camera_problem = True, None
                        self._share("camera", np.zeros((360, 640, 3), np.uint8))
                    time.sleep(0.1)
                    continue
                if self._closed:
                    self._open_again()
                picture = self.camera.read()
                if not self.watching:
                    continue
                seen = self.see(picture, self.clock() - self.tuning.camera_delay)
                self._share("camera", self.annotate(*seen))
                if self.camera_problem:
                    self.camera_problem = None
                    self.note("The camera is back")
            except Exception as problem:
                if str(problem) != self.camera_problem:
                    self.camera_problem = str(problem) or type(problem).__name__
                    self.note(self.camera_problem)
                    self._tried = time.monotonic()
                if self.reopen and time.monotonic() - self._tried > 5:      # it may have been unplugged and put back
                    self._tried = time.monotonic()
                    if not self._closed:
                        self.camera.close()
                        self._closed = True
                time.sleep(0.5)

    def _open_again(self):
        if self.reopen:
            self.camera = self.reopen()
        self._closed = False

    def _move(self):
        """A bug here must never leave the motors running on their own."""
        try:
            while self._running:
                self.step(self.clock())
                time.sleep(0.02)
        except Exception as problem:
            self.halt()
            self.note(f"Movement stopped by an error: {problem!r}")
            raise

    def _paint(self):
        import numpy as np
        while self._running:
            with self.lock:
                picture, brightness = self.face.render(), self.face.brightness
            if self.screen:
                try:
                    self.screen.show(picture, brightness)
                except Exception as problem:
                    self.screen = None
                    self.note(f"The screen stopped: {problem}")
            self._share("face", np.asarray(picture)[:, :, ::-1])
            time.sleep(0.04)

    def _share(self, name, picture):
        good, data = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 80])
        with self._news:
            self._views[name] = (self._views.get(name, (0,))[0] + 1, data.tobytes())
            self._news.notify_all()

    def view(self, name, after=0, timeout=2):
        """The newest picture, waiting for one newer than `after`. Gives (number, jpeg) or None."""
        with self._news:
            self._news.wait_for(lambda: self._views.get(name, (0,))[0] > after, timeout)
            got = self._views.get(name)
        return got if got and got[0] > after else None

    def annotate(self, picture, faces, target):
        picture = picture.copy()
        high, wide = picture.shape[:2]
        middle = (wide // 2, high // 2)
        # The ring is how far you can move before the head follows.
        ring = position((self.tuning.dead_zone, 0), self.tuning.camera_view, (high, wide))[0]
        cv2.circle(picture, middle, max(3, int(ring * wide) - middle[0]), GREY, 1, cv2.LINE_AA)
        cv2.drawMarker(picture, middle, GREY, cv2.MARKER_CROSS, 14, 1)
        for f in faces:
            picked, unsure = f is target, f.sure < self.tuning.certainty
            colour = ORANGE if picked else GREY if unsure else BLUE
            a, b = (int(f.x * wide), int(f.y * high)), (int((f.x + f.w) * wide), int((f.y + f.h) * high))
            cv2.rectangle(picture, a, b, colour, 3 if picked else 1)
            words = f"{'following ' if picked else 'unsure ' if unsure else ''}{f.sure:.0%}"
            cv2.putText(picture, words, (a[0], max(16, a[1] - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 4, cv2.LINE_AA)
            cv2.putText(picture, words, (a[0], max(16, a[1] - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, colour, 1, cv2.LINE_AA)
            if picked:
                spot = (int(f.middle[0] * wide), int(f.middle[1] * high))
                cv2.line(picture, middle, spot, ORANGE, 1, cv2.LINE_AA)
                cv2.circle(picture, spot, 5, ORANGE, -1, cv2.LINE_AA)
        return picture

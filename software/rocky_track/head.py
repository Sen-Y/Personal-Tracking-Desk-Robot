"""Smooth head movement: gentle starts and stops, never past the limits."""
from collections import deque


def clamp(value, low, high):
    return min(max(value, low), high)


class Head:
    def __init__(self, servos, tuning):
        self.servos, self.tuning = servos, tuning
        self.pan = self.tilt = 0.0
        self.goal = (0.0, 0.0)
        self._speed = [0.0, 0.0]
        self.powered = False
        self._resting = self._pulsing = False
        self._past = deque(maxlen=200)          # where the camera pointed, for the last few seconds

    def aim(self, pan, tilt):
        t = self.tuning
        self.goal = (clamp(pan, -t.pan_limit, t.pan_limit), clamp(tilt, -t.tilt_limit, t.tilt_limit))

    def stop(self):
        """Stay exactly here."""
        self.goal, self._speed = (self.pan, self.tilt), [0.0, 0.0]

    def power(self, on):
        if on and not self.powered and self.servos.real:
            # A servo can't say where it is, so the first pulse always jumps. Make it the middle.
            self.pan = self.tilt = 0.0
        self.stop()
        self.powered, self._resting, self._pulsing = on, False, False
        if not on:
            self.servos.release()

    def rest(self):
        """Hold still without power for as long as this keeps being called."""
        if self.powered and self._pulsing:
            self.servos.release()
            self._pulsing = False
        self._resting = True

    def step(self, now, dt):
        t = self.tuning
        self.aim(*self.goal)                    # the limits may have changed
        if self.powered or not self.servos.real:
            self.pan = self._ease(0, self.pan, self.goal[0], dt, t.pan_limit)
            self.tilt = self._ease(1, self.tilt, self.goal[1], dt, t.tilt_limit)
        resting, self._resting = self._resting, False
        if self.powered and not resting:
            pan = self.pan + t.pan_middle
            tilt = self.tilt + t.tilt_middle
            self._pulsing = True
            self.servos.write(-pan if t.pan_backwards else pan, -tilt if t.tilt_backwards else tilt)
        self._past.append((now, *self.camera()))

    def _ease(self, axis, at, goal, dt, limit):
        """A critically damped spring with a top speed: quick to react, no wobble."""
        smooth, top = self.tuning.smooth, self.tuning.speed
        pull = 2 / smooth
        gap = clamp(at - goal, -top * smooth, top * smooth)
        fade = 1 / (1 + pull * dt + 0.48 * (pull * dt) ** 2 + 0.235 * (pull * dt) ** 3)
        push = (self._speed[axis] + pull * gap) * dt
        speed = clamp((self._speed[axis] - pull * push) * fade, -top, top)
        new = (at - gap) + (gap + push) * fade
        if (goal - at > 0) == (new > goal):     # don't sail past
            new, speed = goal, 0.0
        new = clamp(new, at - top * dt, at + top * dt)
        self._speed[axis] = speed
        return clamp(new, -limit, limit)

    def camera(self):
        """Which way the camera points now. A webcam on a desk never turns with the pretend head."""
        return (self.pan, self.tilt) if self.servos.moves_camera else (0.0, 0.0)

    def camera_at(self, when):
        """Which way the camera pointed at an earlier moment."""
        for moment, pan, tilt in reversed(self._past):
            if moment <= when:
                return pan, tilt
        return self.camera() if not self._past else self._past[0][1:]

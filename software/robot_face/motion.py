"""How each face moves. A move takes seconds since the face appeared and returns
(x, y, taller, tilt, pupil x, pupil y) to add to both eyes. Each one repeats every 3 seconds."""
from math import pi, sin

LOOP = 3.0


def wave(t, times=1, late=0.0):
    """A sine that repeats `times` times per loop."""
    return sin(2 * pi * (t * times / LOOP - late))


def hold(t, *steps):
    """Step through values evenly over the loop, sliding quickly between them."""
    at = (t % LOOP) / LOOP * len(steps)
    i, part = int(at) % len(steps), at % 1
    k = min(part / 0.22, 1)
    k = k * k * (3 - 2 * k)
    return steps[i - 1] + (steps[i] - steps[i - 1]) * k


def pulse(t, start, length):
    """0 to 1 and back once per loop."""
    at = (t % LOOP - start) / length
    return sin(pi * at) if 0 < at < 1 else 0.0


MOVES = {
    "breathe": lambda t, v: (0, 1.6 * wave(t), 0.012 * wave(t), 0, 0, 0),
    "bob": lambda t, v: (0, 4 * wave(t, 3), 0, 0, 0, 0),
    "bounce": lambda t, v: (0, -9 * abs(wave(t, 3)), 0.05 * wave(t, 6), 0, 0, 0),
    "bounce_soft": lambda t, v: (0, -5 * abs(wave(t, 2)), 0, 0, 0, 0),
    "shake_laugh": lambda t, v: (2 * wave(t, 6), -6 * abs(wave(t, 9)), 0, 0, 0, 0),
    "sway": lambda t, v: (7 * wave(t), 2 * wave(t, 2), 0, 0, 0, 0),
    "tilt": lambda t, v: (0, 2 * wave(t), 0, 4 * wave(t), 2 * wave(t), 0),
    "pop": lambda t, v: (0, 0, 0.18 * max(0, 1 - t / 0.35) + 0.015 * wave(t, 2), 0, 0, 0),
    "glance": lambda t, v: (0, 0, 0, 0, hold(t, 0, 0, -10, 0), 0),
    "scan": lambda t, v: (0, 0, 0, 0, hold(t, 0, -34, -34, 0), 0),
    "sink": lambda t, v: (0, 4 * wave(t), -0.02 * wave(t), 0, 0, 2 * wave(t)),
    "tremble_soft": lambda t, v: (1.6 * wave(t, 18), 1.5 * wave(t), 0, 0, 0, 0),
    "tremble": lambda t, v: (3.2 * wave(t, 21), 1.8 * wave(t, 15), 0, 0, 0, 0),
    "shy": lambda t, v: (hold(t, 0, -4, 0), 3 * wave(t), 0, 0, hold(t, 0, -9, 0), hold(t, 0, 4, 0)),
    "nod_off": lambda t, v: (0, 9 * pulse(t, 0.4, 2.2) - 3 * pulse(t, 2.5, 0.4), -0.16 * pulse(t, 0.4, 2.2), 0, 0, 0),
    "sleep": lambda t, v: (0, 4 * wave(t), 0, 0, 0, 0),
    "wink": lambda t, v: (0, -4 * pulse(t, 0.2, 0.5), 0, 5 * pulse(t, 0.2, 1.4), 0, 0),
    "ponder": lambda t, v: (0, 1.5 * wave(t), 0, 0, hold(t, 0, 0, 22, 22), hold(t, 0, 2, -1, 1)),
    "talk": lambda t, v: (0, -5 * v, -0.10 + 0.24 * v, 0, 0, 0),
    "lift": lambda t, v: (0, -5 + 2 * wave(t), 0, 0, 0, 0),
    "focus": lambda t, v: (0, 0, -0.03 * wave(t, 2), 0, 0, 0),
    "eye_roll": lambda t, v: (0, 0, 0, 0, 18 * wave(t, 1), 5 * wave(t, 1, 0.25)),
    "wobble": lambda t, v: (6 * wave(t), 3 * wave(t, 2), 0, 9 * wave(t, 1, 0.25), 0, 0),
    "grump": lambda t, v: (hold(t, 0, -3, 3, 0), 0, 0, 0, 0, 0),
    "sigh": lambda t, v: (0, 6 * wave(t), -0.05 * wave(t), 0, 0, 0),
    "shake": lambda t, v: (5 * wave(t, 12) * pulse(t, 0.3, 1.2), 0, 0, 0, 0, 0),
    "drift": lambda t, v: (4 * wave(t), 3 * wave(t, 1, 0.25), 0, 0, 3 * wave(t), 0),
    "cool": lambda t, v: (0, 4 * pulse(t, 1.4, 0.4) + 4 * pulse(t, 1.9, 0.4), 0, 0, 0, 0),
    "glitch": lambda t, v: (hold(t, 0, 6, -5, 0, 0, 0, 0, 3), 0, 0, 0, 0, 0),
    "dance": lambda t, v: (6 * wave(t, 3), -8 * abs(wave(t, 6)), 0, 0, 0, 0),
    "watch": lambda t, v: (0, 1.5 * wave(t), 0, 0, 2 * wave(t, 2), 0),
    "ring": lambda t, v: (3 * wave(t, 24) * (t % 1.5 < 0.9), -5 * abs(wave(t, 4)), 0, 0, 0, 0),
    "still": lambda t, v: (0, 0, 0, 0, 0, 0),
}

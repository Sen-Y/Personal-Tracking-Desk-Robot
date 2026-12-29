"""Hearts, sparkles, question marks and the other little things around the eyes."""
import numpy as np

from . import art
from .motion import LOOP, pulse, wave


def _blinking(c, t, picture, x, y, late, colour="orange", small=art.PLUS):
    k = wave(t, 2, late)
    if k > 0:
        c.stamp(picture, x, y, colour)
    elif k > -0.7:
        c.stamp(small, x, y, colour)


def _rays(c, t, corners):
    grow = 5 * abs(wave(t, 3))
    for cx, cy, sx, sy in corners:
        for a in (0.1, 0.78, 1.46):
            dx, dy = sx * np.cos(a), sy * np.sin(a)
            c.line(cx + dx * (3 + grow), cy + dy * (3 + grow), cx + dx * (15 + grow), cy + dy * (15 + grow), 4, "orange")


UP = [(46, 46, -1, -1), (274, 46, 1, -1)]
DOWN = [(46, 126, -1, 1), (274, 126, 1, 1)]


def sparks(c, t, v):
    _blinking(c, t, art.SPARK, 278, 42, 0)
    _blinking(c, t, art.SPARK, 42, 124, 0.5)


def rays_up(c, t, v):
    _rays(c, t, UP)


def rays_all(c, t, v):
    _rays(c, t, UP + DOWN)


def hearts(c, t, v):
    beat = wave(t, 3) > -0.3
    c.stamp(art.BIG_HEART if beat else art.HEART, 278, 40, "orange")
    for x, start, late in ((42, 62, 0.0), (36, 140, 0.33), (282, 144, 0.66)):
        rise = (t / LOOP + late) % 1
        if rise < 0.85:
            c.stamp(art.HEART, x + 4 * wave(t, 2, late), start - 26 * rise, "orange")


def question(c, t, v):
    c.stamp(art.QUESTION, 284, 36 + 5 * wave(t, 2), "orange")


def blush(c, t, v):
    if wave(t, 1) > -0.85:
        c.stamp(art.BLUSH, 46, 134, "orange")
        c.stamp(art.BLUSH, 274, 134, "orange")


def _zs(c, t, count):
    for i in range(count):
        k = (t / LOOP + i / count) % 1
        if k < 0.88:
            c.stamp(art.SMALL_Z if k < 0.4 else art.Z, 254 + 34 * k + 3 * wave(t, 2, i / 2), 62 - 38 * k, "orange")


def one_z(c, t, v):
    _zs(c, t, 1)


def two_z(c, t, v):
    _zs(c, t, 2)


def sound(c, t, v):
    x, y = c.at(258, 85)
    d, wide = np.hypot(x, y), np.abs(y) < x * 0.9
    for i in range(3):
        lit = int(t * 4) % 4 > i
        c.fill(wide & (np.abs(d - 14 - i * 11) < 2.4), "blue" if lit else "slate")


def thought(c, t, v):
    step = int(t * 2) % 6
    if step >= 1:
        c.stamp("##\n##", 264, 60, "orange")
    if step >= 2:
        c.stamp(".##.\n####\n.##.", 273, 48, "orange")
    if step >= 3:
        c.stamp(art.THOUGHT, 288, 32, "orange")


def stars_right(c, t, v):
    _blinking(c, t, art.STAR, 274, 34, 0)
    _blinking(c, t, art.PLUS, 292, 56, 0.4)


def stars_both(c, t, v):
    stars_right(c, t, v)
    _blinking(c, t, art.PLUS, 28, 108, 0.6)
    _blinking(c, t, art.STAR, 44, 130, 0.2)


def drop(c, t, v):
    k = (t / LOOP) % 1
    if k < 0.8:
        c.stamp(art.DROP, 270, 74 + 58 * k * k, "blue")


def anger(c, t, v):
    if wave(t, 4) > -0.5:
        c.stamp(art.ANGER, 280, 38, "orange")


def cloud(c, t, v):
    drift = 4 * wave(t)
    c.stamp(art.CLOUD, 280 + drift, 30, "grey")
    c.stamp(".##.\n####\n.##.", 268 + drift * 0.6, 48, "grey")


def puff(c, t, v):
    k = pulse(t, 0.6, 1.8)
    if k > 0.15:
        c.stamp(art.PUFF, 276 + 8 * ((t % LOOP) / LOOP), 58 - 26 * ((t % LOOP) / LOOP), "grey")


def shades(c, t, v):
    """Sunglasses that drop into place."""
    fall = max(0.0, 1 - t / 0.35)
    y0 = 62 - 100 * fall * fall + MOVE_Y(t)
    x, y = c.at(0, y0)
    c.fill((x > 42) & (x < 278) & (y >= 0) & (y < 11), "grey")
    for cx, side in ((98, 1), (222, -1)):
        lens = (np.abs(x - cx) < 48 - np.maximum(0, y - 22) * 0.55) & (y >= 0) & (y < 50)
        c.fill(lens, "grey")
        glint = (x - cx) + y * 0.9
        sweep = 130 * ((t % LOOP) / LOOP) - 30
        c.fill(lens & (y > 12) & (y < 40) & ((np.abs(glint - 2) < 4) | (np.abs(glint - 16) < 4)), "off")
        c.fill(lens & (y > 10) & (np.abs(glint - sweep) < 5), "white")


def MOVE_Y(t):
    return 4 * pulse(t, 1.4, 0.4) + 4 * pulse(t, 1.9, 0.4)


EXTRAS = {f.__name__: f for f in (sparks, rays_up, rays_all, hearts, question, blush, one_z, two_z, sound, thought,
                                  stars_right, stars_both, drop, anger, cloud, puff, shades)}

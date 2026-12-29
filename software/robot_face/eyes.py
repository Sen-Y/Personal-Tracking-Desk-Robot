"""One eye is a short list of numbers. Faces are pairs of these, and movement is just changing them."""
from dataclasses import dataclass, fields, replace

import numpy as np


@dataclass(frozen=True)
class Eye:
    # "In" means towards the other eye, so the same numbers mirror for the right eye.
    kind: str = "open"        # open, arc (smiling shut), rest (sleeping), cross, spinner
    w: float = 68
    h: float = 68
    r: float = 17             # corner roundness
    dx: float = 0             # move the whole eye right
    dy: float = 0             # ...and down
    din: float = 0            # ...and inwards
    tilt: float = 0           # degrees clockwise
    top: float = 0            # upper lid, 0 open to 1 shut
    slope: float = 0          # upper lid slant in px: + angry, - sad
    bottom: float = 0         # lower lid
    cheek: float = 0          # px a cheek pushes up from below
    p: float = 30             # pupil size
    px: float = 0             # pupil right
    py: float = 0             # pupil down
    pin: float = 0            # pupil inwards
    shine: float = 0          # white glint size
    tail: float = 0           # speech-bubble tail
    pupil: str = "square"     # square, star, spiral
    brow: str = ""            # colour of the line along the upper lid
    under: str = ""           # colour of the line along the lower lid
    shade: str = ""           # colour of the lid itself (sleepy)
    crease: bool = False      # a dark line across the eye instead of a cut (proud)

    def but(self, **changes):
        return replace(self, **changes)


_NUMBERS = [f.name for f in fields(Eye) if f.type is float]


def blend(a, b, k):
    """Part way from eye a to eye b. Shapes that can't morph swap half way, while the eye is shut."""
    style = b if k >= 0.5 else a
    if same_family(a, b):
        return replace(style, **{n: getattr(a, n) + (getattr(b, n) - getattr(a, n)) * k for n in _NUMBERS})
    return style


def same_family(a, b):
    return a.kind == b.kind and a.pupil == b.pupil


def _rounded(x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    qx, qy = np.abs(x) - w / 2 + r, np.abs(y) - h / 2 + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) <= r


def draw(canvas, e, cx, cy, side, scale=1.0, blink=0.0, look=(0, 0), colour="white", t=0.0):
    """Draw one eye. side is +1 for the left eye (inwards is right) and -1 for the right eye."""
    x = (canvas.X - cx) / scale - e.dx - side * e.din
    y = (canvas.Y - cy) / scale - e.dy
    if e.tilt:
        a = np.radians(e.tilt)
        x, y = x * np.cos(a) + y * np.sin(a), y * np.cos(a) - x * np.sin(a)
    W, H = e.w / 2, e.h / 2
    dot = canvas.pitch / scale

    if e.kind in ("arc", "rest"):
        sign = 1 if e.kind == "arc" else -1
        tall, thick = (32, 11) if e.kind == "arc" else (20, 9)
        yy = sign * y / max(1 - blink, 0.2) - tall / 2
        outer = (x / W) ** 2 + (yy / tall) ** 2 <= 1
        inner = (x / (W - thick)) ** 2 + (yy / (tall - thick)) ** 2 < 1
        canvas.fill(outer & ~inner & (yy <= 0), colour)
        return
    if e.kind == "cross":
        yy = y / max(1 - blink, 0.15)
        canvas.fill((np.abs(np.abs(x) - np.abs(yy)) < 8) & (np.maximum(np.abs(x), np.abs(yy)) < 31), colour)
        return

    # Eyelids, including the blink
    slant = e.slope * side * x / W
    lid = np.maximum(-H + e.top * e.h + slant, -H + (H + 1) * blink)
    floor = np.minimum(H - e.bottom * e.h, H - (H - 6) * max(0.0, blink * 2 - 1))
    body = _rounded(x, y, e.w, e.h, e.r)
    if e.cheek:
        body &= (x / (W * 0.8)) ** 2 + ((y - H) / e.cheek) ** 2 > 1
    if e.tail:
        tx = side * x - W * 0.15
        tail = (tx >= 0) & (tx < 15) & (y >= H - 6) & (y < H - 2 + tx * e.tail)
        body |= tail
        if blink < 0.5:
            floor = np.where(tail, H + 20, floor)

    if e.kind == "spinner":
        shown = body & (y >= lid) & (y <= floor)
        canvas.fill(shown & ~_rounded(x, y, e.w - 11, e.h - 11, 2), colour)
        if blink < 0.3:
            for i in range(8):
                a = i * np.pi / 4
                age = (int(t * 8) - i) % 8
                tone = colour if age < 2 else "grey" if age < 4 else "slate"
                canvas.fill(shown & (np.hypot(x - 17 * np.sin(a), y + 17 * np.cos(a)) < 4.2), tone)
        return

    seen = body & (y <= floor) & (y >= (-H + 2 * H * blink * 0.52 if e.crease else lid))
    canvas.fill(seen, colour)
    if e.shade:
        canvas.fill(body & (y < lid), e.shade)

    if blink < 0.8:
        gx = np.clip(e.px + side * e.pin + look[0], -(W - 6), W - 6)
        gy = np.clip(e.py + look[1], -(H - 6), H - 6)
        x2, y2 = x - gx, y - gy
        window = seen & (y >= lid)
        if e.pupil == "star":
            size = e.p / 2 * (1 + 0.12 * np.sin(t * 4 * np.pi))
            hole = np.sqrt(np.abs(x2)) + np.sqrt(np.abs(y2)) < np.sqrt(size) * 1.12
        elif e.pupil == "spiral":
            d, a = np.hypot(x, y), np.arctan2(y, x)
            hole = (((d - a * 13 / (2 * np.pi) + t * 13 / 1.5) % 13) < 5.2) & (d < 28)
        else:
            hole = _rounded(x2, y2, e.p, e.p, e.p * 0.16)
        canvas.fill(window & hole, "off")
        if e.shine:
            s = e.shine / 2
            canvas.fill(window & hole & (np.abs(x2 - e.p * 0.2) <= s) & (np.abs(y2 + e.p * 0.2) <= s), colour)
            if e.p > 44:      # big pleading pupils get a second, smaller glint
                canvas.fill(window & hole & (np.abs(x2 - e.p * 0.2) <= s * .5) & (np.abs(y2 - e.p * 0.24) <= s * .5), colour)

    if e.crease and blink < 0.5:
        canvas.fill(body & (np.abs(y - lid) <= dot * 0.8), "off")
    if e.brow and blink < 0.8:
        canvas.fill((np.abs(x) <= W + 4) & (y < lid + 0.5) & (y >= lid - max(5, dot)), e.brow)
    if e.under and blink < 0.8:
        canvas.fill((np.abs(x) <= W - 1) & (y > floor) & (y <= floor + max(4, dot)), e.under)

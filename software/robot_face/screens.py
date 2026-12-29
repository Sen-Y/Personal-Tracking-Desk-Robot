"""Everything that isn't just a face: Wi-Fi, cards, fun modes and status screens."""
from dataclasses import dataclass, field
from datetime import datetime
from math import cos, pi, sin
from typing import Callable

import numpy as np
from PIL import Image

from . import art
from .motion import LOOP, pulse, wave

LEFT, RIGHT, MID = 126, 308, 217      # the area beside the small eyes
LEVEL_COLOURS = {"low": "cream", "normal": "blue", "urgent": "red"}


@dataclass(frozen=True)
class Screen:
    draw: Callable                     # draw(canvas, seconds since it appeared, data)
    face: str = "neutral"
    side: bool = True                  # small eyes on the left, content on the right
    look: tuple = (0, 0)               # where the pupils rest, -1 to 1
    move: str = "watch"
    loop: float = LOOP                 # how long until the animation repeats
    data: dict = field(default_factory=dict)   # sample content, replaced by show(name, ...)
    extras: bool = False               # keep the face's little pictures
    eyes: bool = True                  # some clocks have none


# --- Wi-Fi ---------------------------------------------------------------------
def _qr(text):
    import segno
    rows = np.array([list(r) for r in segno.make(text, error="l", micro=False).matrix], np.uint8)
    zoom = 118 // (len(rows) + 6)
    tile = np.full((118, 118, 3), (235, 229, 216), np.uint8)
    code = np.kron(rows, np.ones((zoom, zoom), np.uint8)).astype(bool)
    edge = (118 - len(code)) // 2
    tile[edge:edge + len(code), edge:edge + len(code)][code] = (11, 18, 32)
    return Image.fromarray(tile)


_qr_cache = {}


def wifi_setup(c, t, d):
    text = "WIFI:T:WPA;S:{};P:{};;".format(d["network"], d["password"])
    if text not in _qr_cache:
        _qr_cache.clear()
        _qr_cache[text] = _qr(text)
    c.text("Connect me!", MID, 24, 24)
    c.picture(_qr_cache[text], MID - 59, 40)


def connecting(c, t, d):
    on = int(t * 2) % 6
    for i in range(3):
        x, tall = 168 + i * 34, 34 + i * 24
        c.box(x, 126 - tall, x + 24, 126, "blue" if on > i else "deep")


def connected(c, t, d):
    art_rows = art.CHECK.strip("\n").split("\n")
    seen = int(min(t / 0.5, 1) * len(art_rows[0]))
    c.stamp("\n".join(r[:seen].ljust(len(r), ".") for r in art_rows), MID, 66, "green")
    c.text(d["network"], MID, 118, 26, width=RIGHT - LEFT)


def failed(c, t, d):
    c.stamp(art.ALERT, MID, 64 + 2 * wave(t, 2), "red")
    c.text(d["message"], MID, 122, 26, "cream", width=RIGHT - LEFT)


def _wifi(c, x, y, colour):
    dx, dy = c.at(x, y + 15)
    r, cone = np.hypot(dx, dy), -dy > np.abs(dx) * 0.9
    c.fill(r < 4.5, colour)
    for ring in (13, 22, 31):
        c.fill(cone & (np.abs(r - ring) < 1.9), colour)


def _moon(c, x, y, colour):
    dx, dy = c.at(x, y)
    c.fill((np.hypot(dx, dy) < 18) & (np.hypot(dx - 9, dy + 7) > 15), colour)


def _corner(picture, colour, slash=""):
    def draw(c, t, d):
        shown = colour(t) if callable(colour) else colour
        if callable(picture):
            picture(c, 286, 32, shown)
        else:
            c.stamp(picture, 288, 32, shown)
        if slash:
            c.line(267, 17, 303, 53, 7, "off")
            c.line(270, 14, 306, 50, 5, slash)
    return draw


# --- Cards -----------------------------------------------------------------------
def _card(c, t, level):
    """The frame around a card. Returns its colour and the width left for text."""
    colour = LEVEL_COLOURS[level]
    if level == "urgent":
        bright = wave(t, 3) > -0.4
        c.frame(4, 4, 315, 165, 12, colour if bright else (130, 54, 60), thick=4)
        c.frame(LEFT, 28, LEFT + 2, 142, 1, fill=colour)
        return colour, RIGHT - LEFT - 20
    c.frame(LEFT, 16, RIGHT, 154, 12, colour, thick=2)
    return colour, RIGHT - LEFT - 20


def _badge(c, text, y, level, colour):
    if level == "low":
        c.text(text, MID, y, 20, colour, width=160)
        return
    from .dots import fit, font
    text, size = fit(text, 20 if level == "normal" else 22, 150)
    half = font(size).getlength(text) / 2 + 9
    c.frame(MID - half, y - 14, MID + half, y + 13, 6, fill=colour)
    c.text(text, MID, y, size, (11, 18, 32) if level == "normal" else "white")


def _icon_card(picture, title, detail, animate=None):
    """A card with a picture, a big line and a small one. Lines are filled in from the data."""
    def draw(c, t, d):
        colour, room = _card(c, t, d["level"])
        y = 46 + (animate(t) if animate else 0)
        c.stamp(picture, MID, y, colour)
        if picture is art.CLOUD:
            for i in range(4):
                fall = (t * 2 / LOOP * 3 + i * 0.37) % 1
                x = MID - 15 + i * 11
                c.line(x, 58 + 13 * fall, x - 2, 63 + 13 * fall, 3, colour)
        c.text(title.format(**d), MID, 94, 30 if d["level"] == "urgent" else 28, "white" if d["level"] != "low" else "cream", width=room)
        _badge(c, detail.format(**d), 128, d["level"], colour)
    return draw


def event(c, t, d):
    colour, room = _card(c, t, d["level"])
    c.text(d["time"], MID, 46, 46 if d["level"] == "urgent" else 42, "white" if d["level"] != "low" else "cream", width=room)
    c.text(d["title"], MID, 88, 26, "cream", width=room)
    _badge(c, d["when"], 126, d["level"], colour)


def clock_left(seconds):
    seconds = max(0, int(np.ceil(seconds)))
    return f"{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}" if seconds >= 3600 else f"{seconds // 60}:{seconds % 60:02}"


def timer(c, t, d):
    colour, room = _card(c, t, d["level"])
    left = d["seconds"] - t
    c.text(d["label"], MID, 40, 22, "cream", width=room)
    c.text(clock_left(left), MID, 86, 54, "white" if d["level"] != "low" else "cream", width=room)
    share = max(0, min(1, left / d["total"]))
    c.frame(MID - 72, 122, MID + 72, 132, 5, fill="slate")
    if share * 144 > 10:
        c.frame(MID - 72, 122, MID - 72 + 144 * share, 132, 5, fill=colour)


def todo(c, t, d):
    colour, room = _card(c, t, d["level"])
    for i, (text, done) in enumerate(d["items"][:3]):
        y = 48 + i * 37
        x = LEFT + 16
        c.frame(x, y - 9, x + 18, y + 9, 3, colour, thick=2)
        if done:
            c.stroke([(x + 4, y), (x + 8, y + 4), (x + 15, y - 6)], colour)
        c.text(text, x + 28, y, 24, "grey" if done else "white", "lm", width=room - 34)


def morning(c, t, d):
    colour, room = _card(c, t, d["level"])
    x = LEFT + 16
    c.text(d["time"], x, 44, 36, "white" if d["level"] != "low" else "cream", "lm", width=room - 10)
    c.stamp(SMALL_SUN, x + 9, 86, "orange" if d["level"] == "urgent" else colour)
    c.text(d["weather"], x + 28, 86, 24, "cream", "lm", width=room - 34)
    c.text(d["event"], x, 124, 24, "white", "lm", width=room - 10)


SMALL_SUN = """
...#...
.#...#.
..###..
#.###.#
..###..
.#...#.
...#...
"""


# --- Fun -------------------------------------------------------------------------
def _now(d):
    return d.get("now") or datetime.now()


def _hour(d):
    return (_now(d).hour % 12) or 12


def clock_digital(c, t, d):
    c.digits(f"{_hour(d)}", 208, 85, 20, "white", "right")
    c.digits(f"{_now(d).minute:02}", 224, 85, 20, "white", "left")
    if t % 1 < 0.6:
        c.box(213, 70, 219, 76, "orange")
        c.box(213, 91, 219, 97, "orange")


def clock_analog(c, t, d):
    now, x, y = _now(d), MID, 85
    c.disc(x, y, 68, "white", inner=65)
    for i in range(12):
        a = i * pi / 6
        r0 = 52 if i % 3 == 0 else 57
        c.line(x + r0 * sin(a), y - r0 * cos(a), x + 60 * sin(a), y - 60 * cos(a), 4 if i % 3 == 0 else 3, "white" if i % 3 == 0 else "grey")
    minute = (now.minute + now.second / 60) * pi / 30
    hour = (now.hour % 12 + now.minute / 60) * pi / 6
    second = (int(t) + now.second) * pi / 30
    c.line(x, y, x + 32 * sin(hour), y - 32 * cos(hour), 8, "white")
    c.line(x, y, x + 47 * sin(minute), y - 47 * cos(minute), 5, "white")
    c.line(x, y, x + 50 * sin(second), y - 50 * cos(second), 3, "orange")
    c.disc(x, y, 6, "orange")


def clock_minimal(c, t, d):
    c.digits(f"{_hour(d)}", MID, 50, 22, "white")
    c.digits(f"{_now(d).minute:02}", MID, 120, 22, "white")
    if t % 1 < 0.6:
        c.disc(MID + 54, 85, 5, "orange")


def clock_text(moment):
    return f"{moment.hour % 12 or 12}:{moment.minute:02}", "AM" if moment.hour < 12 else "PM"


def _big_time(c, d, y, rows, colour, dots, tick=True):
    """Hours and minutes either side of a colon, moved over when the hour has one digit."""
    x = 0 if int(_hour(d)) > 9 else -rows * 1.1
    c.digits(f"{_hour(d)}", 148 + x, y, rows, colour, "right")
    c.digits(f"{_now(d).minute:02}", 172 + x, y, rows, colour, "left")
    if tick:
        for dy in (-rows * 0.75, rows * 0.75):
            c.box(155 + x, y + dy - 5, 164 + x, y + dy + 4, dots)


def full_clock(c, t, d):
    _big_time(c, d, 85, 34, "white", "orange", t % 1 < 0.6)


def _next_alarm(c, d, colour, words):
    if d.get("alarm"):
        text = " ".join(clock_text(datetime.strptime(d["alarm"], "%H:%M")))
        c.stamp(art.SMALL_BELL, 28, 148, colour)
        c.text(text, 44, 148, 20, words, "lm")


def alarm_clock(c, t, d):
    now = _now(d)
    c.text(d["date"] if "date" in d else f"{now:%A}, {now:%b} {now.day}", 18, 22, 20, "cream", "lm")
    c.text(clock_text(now)[1], 302, 22, 20, "orange", "rm")
    _big_time(c, d, 86, 32, "white", "orange", t % 1 < 0.6)
    _next_alarm(c, d, "orange", "cream")
    if not d.get("alarm"):
        c.text("No alarm set", 18, 148, 20, "grey", "lm")


def sleep_full(c, t, d):
    _big_time(c, d, 85, 32, "orange", "orange")
    _next_alarm(c, d, "orange", "orange")


def alarm(c, t, d):
    ringing = t % 1.5 < 0.9
    c.stamp(art.BELL, MID + (4 * sin(t * 50) if ringing else 0), 50, "orange", zoom=2)
    if ringing:
        for side in (-1, 1):
            for i, tall in enumerate((9, 15)):
                c.line(MID + side * (58 + i * 12), 50 - tall, MID + side * (58 + i * 12), 50 + tall, 4, "orange")
    c.text(clock_text(_now(d))[0], MID, 122, 48)

def sleep_clock(c, t, d):
    """Dim and still, so it doesn't catch your eye at night."""
    c.digits(f"{_hour(d)}", 208, 85, 20, "orange", "right")
    c.digits(f"{_now(d).minute:02}", 224, 85, 20, "orange", "left")
    c.box(213, 70, 219, 76, "orange")
    c.box(213, 91, 219, 97, "orange")


def music(c, t, d):
    for i, (x, y, picture) in enumerate(((34, 50, art.NOTES), (286, 40, art.NOTE), (292, 88, art.NOTE), (28, 100, art.NOTE))):
        c.stamp(picture, x + 4 * wave(t, 2, i / 4), y + 8 * wave(t, 1, i / 3), "grey")
    for i in range(16):
        level = abs(sin(2 * pi * (t * (2 + i % 3) / LOOP * 2 + i * 0.29))) * (0.55 + 0.45 * sin(i * 1.9) ** 2)
        for step in range(1 + int(level * 6)):
            x = 98 + i * 8 + (0 if i < 8 else 3)
            c.box(x, 152 - step * 6, x + 6, 155 - step * 6, "orange")


def _hand(c, shape, x, y):
    """A hand held up, palm away: four fingers from left to right, then the thumb."""
    up = {"rock": (0, 0, 0, 0), "paper": (50, 58, 56, 44), "scissors": (56, 56, 0, 0)}[shape]
    lean = {"rock": (0, 0, 0, 0), "paper": (-9, -3, 3, 10), "scissors": (-15, 13, 0, 0)}[shape]
    c.box(x - 15, y + 30, x + 15, y + 50, "white")                        # wrist
    c.box(x - 27, y - 2, x + 27, y + 32, "white")                         # palm
    c.box(x - 22, y + 30, x + 22, y + 38, "white")
    for i in range(4):
        fx = x - 20 + i * 13.5
        if up[i]:
            c.line(fx, y + 4, fx + lean[i], y + 8 - up[i], 13, "white")
        else:
            c.line(fx, y - 4, fx, y + 12, 13, "white")                    # curled finger
            c.line(fx - 5, y + 19, fx + 5, y + 19, 3, "off")
        if i and not (up[i] and up[i - 1]):
            c.line(fx - 6.7, y - 8, fx - 6.7, y + 18, 3, "off")
    if shape == "paper":
        c.line(x + 24, y + 22, x + 44, y + 2, 12, "white")
    else:
        c.line(x + 24, y + 25, x - 6, y + 27, 11, "white")                # thumb across the front
        c.line(x + 26, y + 18, x - 10, y + 20, 3, "off")


def rock_paper_scissors(c, t, d):
    s = t % 6
    if s < 1.8:                         # three shakes, then the answer
        _hand(c, "rock", MID, 74 - 24 * abs(sin(pi * s / 0.6)))
        c.text(["Rock…", "Paper…", "Scissors…"][min(int(s / 0.6), 2)], MID, 142, 26, "cream")
    else:
        _hand(c, d["choice"], MID, 74 - 8 * max(0, 1 - (s - 1.8) / 0.2))
        c.text(d["choice"].upper() + "!", MID, 142, 30, "orange")


def trivia(c, t, d):
    c.frame(LEFT, 16, RIGHT, 154, 12, "slate", thick=2)
    c.frame(LEFT, 16, RIGHT, 48, 12, fill="slate")
    c.text("TRIVIA", MID, 32, 20, "orange")
    lines = c.wrap(d["question"], 28, RIGHT - LEFT - 24)[:3]
    for i, line in enumerate(lines):
        c.text(line, MID, 101 + (i - (len(lines) - 1) / 2) * 32, 28, width=RIGHT - LEFT - 16)


def eight_ball(c, t, d):
    s = t % 6
    shake = 9 * sin(s * 32) * (s < 1.4)
    x, y = MID + shake, 76
    c.disc(x, y, 62, "slate")
    c.disc(x, y, 58, "off")
    c.line(x - 44, y - 16, x - 30, y - 38, 4, "grey")
    c.disc(x, y, 28, "white")
    c.digits("8", x, y, 11, "off")
    if s > 1.7:
        from .dots import fit, font
        text, size = fit(d["answer"], 28, 150)
        half = font(size).getlength(text) / 2 + 12
        y1 = 142 + 26 * max(0, 1 - (s - 1.7) / 0.2)
        c.frame(MID - half, y1 - 17, MID + half, y1 + 16, 6, fill="orange")
        c.text(text, MID, y1, size)


PIPS = {1: [(0, 0)], 2: [(-1, -1), (1, 1)], 3: [(-1, -1), (0, 0), (1, 1)],
        4: [(-1, -1), (1, 1), (-1, 1), (1, -1)], 5: [(-1, -1), (1, 1), (-1, 1), (1, -1), (0, 0)],
        6: [(-1, -1), (1, 1), (-1, 1), (1, -1), (-1, 0), (1, 0)]}


def dice(c, t, d):
    s = t % 6
    rolling = s < 1.5
    face = 1 + int(s * 11) * 5 % 6 if rolling else d["roll"]
    hop = 30 * abs(sin(pi * s / 0.5)) * (1 - s / 1.5) if rolling else 0
    x, y = MID, 80 - hop
    c.box(x - 43, y - 37, x + 43, y + 37, "white")
    c.box(x - 37, y - 43, x + 37, y + 43, "white")
    for px, py in PIPS[face]:
        c.disc(x + px * 23, y + py * 23, 8, "off")
    if not rolling:
        _sparkle(c, s, ((MID - 66, 40), (MID + 68, 112)))


def coin(c, t, d):
    s = t % 6
    flipping = s < 1.8
    x, y, squash = MID, 85, 1.0
    side = d["side"]
    if flipping:
        y -= 46 * sin(pi * s / 1.8)
        turn = cos(2 * pi * s / 0.6)
        squash, side = max(abs(turn), 0.12), "heads" if turn > 0 else "tails"
    dx, dy = c.at(x, y)
    r = np.hypot(dx, dy / squash)
    c.fill(r <= 40, "white")
    c.fill((r <= 34) & (r > 30), "off")
    if squash > 0.6:
        c.digits(side[0].upper(), x, y, 11, "off")
    if not flipping:
        c.text(side.upper() + "!", MID, 146, 26, "orange")
        _sparkle(c, s, ((MID - 58, 52), (MID + 60, 96)))


def _sparkle(c, t, spots):
    for i, (x, y) in enumerate(spots):
        if wave(t, 2, i / 2) > -0.2:
            c.stamp(art.PLUS, x, y, "orange")


def focus(c, t, d):
    left = d["seconds"] - t
    share = max(0, min(1, left / d["total"]))
    x, y = c.at(MID, 85)
    r, a = np.hypot(x, y), (np.arctan2(x, -y) / (2 * pi)) % 1
    ring = (r <= 69) & (r > 59)
    c.fill(ring, "slate")
    c.fill(ring & (a >= 1 - share), "blue")
    c.text(d["label"], MID, 60, 18, "grey", width=90)
    c.text(clock_left(left), MID, 92, 42, width=104)


def take_break(c, t, d):
    for i in range(2):
        for k in range(5):
            y = 40 - k * 5
            x = MID - 14 + i * 16 + 3 * sin(k * 1.3 + 2 * pi * t * 2 / LOOP)
            c.box(x, y, x + 3, y + 4, "grey")
    c.stamp(art.CUP, MID, 72, "white", zoom=1)
    c.text(d["message"], MID, 128, 30, width=RIGHT - LEFT)


def santa(c, t, d):
    x, y = c.at(160, 52 + 1.6 * wave(t))
    swing = 5 * wave(t, 2)
    dome = (x / 74) ** 2 + (y / 44) ** 2 <= 1
    c.fill(dome & (y < 0), "orange")
    c.line(206, 26, 244 + swing, 46, 26, "orange")
    c.fill((np.abs(x) < 86) & (y > -10) & (y < 8), "white")
    c.line(240, 40, 268 + swing, 56, 16, "orange")
    c.disc(276 + swing, 68, 12, "white")


def halloween(c, t, d):
    flap = art.BAT if wave(t, 9) > 0 else "\n".join(reversed(art.BAT.strip("\n").split("\n")))
    c.stamp(flap, 54 + 12 * wave(t), 30 + 6 * wave(t, 2), {"#": "grey", "o": "orange"})
    c.stamp(art.PUMPKIN, 274, 138 + 3 * wave(t, 2), "orange")


# --- Status ------------------------------------------------------------------------
def booting(c, t, d):
    share = d.get("share")
    share = (t % LOOP) / LOOP if share is None else share
    c.frame(52, 112, 268, 128, 3, "slate", thick=2)
    for i in range(int(share * 17)):
        c.box(57 + i * 12.3, 115, 66 + i * 12.3, 125, "cream")
    c.text(d["message"], 160, 146, 24)


def camera_on(c, t, d):
    c.stamp(art.CAMERA, 286, 30, "green")
    if t % 1 < 0.6:
        c.disc(258, 22, 4, "green")


def oops(c, t, d):
    c.stamp(art.WARNING, 62, 145, "red")
    c.text(d["message"], 86, 145, 26, "red", "lm", width=220)


CARDS = {
    "event": (event, dict(time="10:30", title="Standup", when="in 10 min")),
    "reminder": (_icon_card(art.BELL, "{text}", "{when}", lambda t: 3 * wave(t, 6) * pulse(t, 0, 1.5)), dict(text="Drink water", when="now")),
    "timer": (timer, dict(label="Pasta", seconds=272, total=600)),
    "weather": (_icon_card(art.SUN, "{temperature}", "{sky}", lambda t: 1.6 * wave(t)), dict(temperature="68°", sky="Clear")),
    "rain": (_icon_card(art.CLOUD, "Rain soon", "{when}"), dict(when="in 15 min")),
    "message": (_icon_card(art.ENVELOPE, "From {sender}", "New message", lambda t: -5 * abs(wave(t, 3)) * (t % LOOP < 1.5)), dict(sender="Sam")),
    "todo": (todo, dict(items=[("Email Alex", True), ("Buy milk", False), ("Water plant", False)])),
    "morning": (morning, dict(time="8:00 AM", weather="68° Clear", event="9:30 Sync")),
}

SCREENS = {
    "wifi_setup": Screen(wifi_setup, "curious", look=(0.5, -0.2), data=dict(network="Rocky-Setup", password="demo-only")),
    "connecting": Screen(connecting, "attentive", look=(0.8, 0)),
    "connected": Screen(connected, "happy", move="bob", data=dict(network="Home-WiFi")),
    "failed": Screen(failed, "worried", move="tremble_soft", data=dict(message="Try again")),
    "offline": Screen(_corner(_wifi, "orange", "cream"), side=False, move="breathe"),
    **{name: Screen(draw, "attentive", look=(0.7, 0), data=dict(data, level="normal")) for name, (draw, data) in CARDS.items()},
    "clock_digital": Screen(clock_digital, move="breathe"),
    "clock_analog": Screen(clock_analog, move="breathe"),
    "clock_minimal": Screen(clock_minimal, move="breathe"),
    "music": Screen(music, "happy", side=False, move="dance"),
    "rock_paper_scissors": Screen(rock_paper_scissors, "attentive", look=(0.8, 0), loop=6, data=dict(choice="scissors")),
    "trivia": Screen(trivia, "curious", look=(0.3, 0), move="tilt", data=dict(question="Planet #3?")),
    "eight_ball": Screen(eight_ball, "attentive", look=(0.7, 0), loop=6, data=dict(answer="YES!")),
    "dice": Screen(dice, "attentive", look=(0.8, 0), loop=6, data=dict(roll=6)),
    "coin": Screen(coin, "attentive", look=(0.8, 0), loop=6, data=dict(side="heads")),
    "focus": Screen(focus, "determined", move="focus", data=dict(label="FOCUS", seconds=1499, total=1500)),
    "break_time": Screen(take_break, "sleepy", move="breathe", data=dict(message="Stretch!")),
    "santa": Screen(santa, "costume_low", side=False, move="bob"),
    "halloween": Screen(halloween, "cool", side=False, move="cool", extras=True),
    "booting": Screen(booting, "waking_up", side=False, move="still", data=dict(message="BOOTING")),
    "mic_on": Screen(_corner(art.MIC, lambda t: "blue" if t % 1.5 < 1.1 else "deep"), "attentive", side=False, move="breathe"),
    "mic_off": Screen(_corner(art.MIC, "red", "red"), "attentive", side=False, move="breathe"),
    "camera_on": Screen(camera_on, "attentive", side=False, move="breathe"),
    "do_not_disturb": Screen(_corner(_moon, "orange"), "resting", side=False, move="sleep"),
    "oops": Screen(oops, "red_error", side=False, move="glitch", data=dict(message="Oops!")),
    "full_clock": Screen(full_clock, side=False, eyes=False),
    "alarm_clock": Screen(alarm_clock, side=False, eyes=False),
    "alarm": Screen(alarm, "excited", move="ring"),
    "sleep_full": Screen(sleep_full, "night_rest", side=False, eyes=False),
    "asleep": Screen(lambda c, t, d: None, "night_rest", side=False, move="sleep"),
    "sleep_clock": Screen(sleep_clock, "night_rest", move="sleep"),
    "night": Screen(lambda c, t, d: None, "night", side=False, move="breathe"),
}

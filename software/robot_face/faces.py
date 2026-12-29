"""Every emotion, as numbers you can edit. The eye settings are explained in eyes.py."""
from dataclasses import dataclass

from .eyes import Eye


@dataclass(frozen=True)
class Face:
    left: Eye
    right: Eye
    extra: str = ""          # little pictures around the eyes, drawn in extras.py
    move: str = "breathe"    # how the eyes move, in motion.py
    follow: float = 1.0      # how much the pupils follow a person, 0 to 1
    snap: bool = False       # jump to this face instead of easing in
    colour: str = "white"


OPEN = Eye(shine=6, p=28)


def pair(eye, **options):
    return Face(eye, eye, **options)


def two(left, right, **options):
    return Face(left, right, **options)


ARC = Eye(kind="arc")
ANGRY = OPEN.but(brow="grey")

FACES = {
    # --- Section A: 1 to 19 ---
    "neutral": pair(Eye()),
    "happy": pair(ARC, extra="sparks", move="bob"),
    "excited": pair(OPEN.but(r=30, cheek=16, h=64), extra="rays_all", move="bounce"),
    "laughing": pair(ARC, extra="rays_up", move="shake_laugh"),
    "love": pair(ARC, extra="hearts", move="sway"),
    "curious": two(OPEN.but(tilt=-9, px=8, py=-6, dy=5), OPEN.but(tilt=-9, px=9, py=-8, dy=-6), move="tilt"),
    "confused": two(OPEN.but(tilt=-9, px=6), OPEN.but(tilt=9, w=62, h=58, px=-8, dy=12), extra="question", move="tilt"),
    "surprised": pair(OPEN.but(h=84, p=26, r=22), move="pop", snap=True),
    "skeptical": pair(OPEN.but(top=0.42, bottom=0.06, px=16, py=4, p=26, brow="white"), move="glance"),
    "sad": pair(OPEN.but(top=0.26, slope=-16, py=14, pin=8, p=26, dy=4), move="sink"),
    "worried": pair(OPEN.but(top=0.24, slope=-16, py=6, pin=14, p=26), move="tremble_soft"),
    "embarrassed": pair(OPEN.but(top=0.12, slope=-9, bottom=0.14, py=8, pin=14, p=28, shine=0), extra="blush", move="shy"),
    "annoyed": pair(Eye(top=0.38, py=2, p=28, brow="white"), move="glance"),
    "sleepy": pair(OPEN.but(top=0.5, py=12, p=26, shade="slate"), extra="one_z", move="nod_off"),
    "sleeping": pair(Eye(kind="rest"), extra="two_z", move="sleep", follow=0),
    "wink": two(OPEN.but(px=12), ARC.but(dy=2), move="wink"),
    "listening": pair(OPEN.but(px=14), extra="sound", move="breathe"),
    "thinking": pair(OPEN.but(px=-8, py=-14), extra="thought", move="ponder"),
    "speaking": pair(OPEN.but(tail=0.9, h=60, dy=-4), move="talk"),
    # --- Part 2: 20 to 39 ---
    "proud": pair(OPEN.but(top=0.3, py=2, crease=True), extra="stars_right", move="lift"),
    "mischievous": pair(ANGRY.but(top=0.3, slope=8, bottom=0.12, px=15, p=25), move="glance"),
    "shy": pair(OPEN.but(w=56, h=58, r=22, py=9, pin=8, p=27), extra="blush", move="shy"),
    "determined": pair(ANGRY.but(top=0.2, slope=17, pin=8, py=2), move="focus"),
    "bored": pair(ANGRY.but(top=0.4, py=0, p=26), move="eye_roll"),
    "mind_blown": pair(Eye(w=74, h=74, p=14), extra="rays_up", move="pop", snap=True),
    "dizzy": pair(Eye(pupil="spiral", w=70, h=70, r=10), move="wobble", follow=0),
    "starstruck": pair(Eye(pupil="star", p=42), extra="stars_both", move="bounce_soft", follow=0),
    "grumpy": pair(ANGRY.but(top=0.18, slope=13, pin=6), move="grump"),
    "relieved": pair(ARC, extra="drop", move="sigh"),
    "suspicious": pair(ANGRY.but(top=0.36, bottom=0.32, px=17, p=24, under="grey"), move="scan"),
    "pleading": pair(Eye(w=74, h=72, r=24, p=54, shine=15), move="tremble_soft", follow=0.15),
    "frustrated": pair(ANGRY.but(top=0.18, slope=12, bottom=0.05, pin=9, p=24), extra="anger", move="shake"),
    "daydreaming": two(OPEN.but(tilt=-11, px=9, py=-14, p=26), OPEN.but(tilt=11, px=7, py=-14, p=26), extra="cloud", move="drift"),
    "processing": pair(Eye(kind="spinner", r=3), follow=0),
    "cool": pair(Eye(w=60, h=56), extra="shades", follow=0, move="cool"),
    "scared": pair(Eye(w=60, h=70, din=10, p=14, pin=5), move="tremble", snap=True),
    "cheeky": two(OPEN.but(px=9, py=-4), ARC.but(dy=2), move="wink"),
    "exhausted": pair(OPEN.but(top=0.42, slope=-9, bottom=0.04, py=8, p=25, brow="grey"), extra="puff", move="nod_off"),
    "error": pair(Eye(kind="cross"), move="glitch", follow=0),
    # --- Only used under other screens ---
    "attentive": pair(OPEN),
    "resting": pair(Eye(kind="rest", dy=10), move="sleep", follow=0),
    "waking_up": pair(OPEN.but(top=0.42, py=2, dy=-28), move="still", follow=0),
    "costume_low": pair(OPEN.but(dy=22, din=16), move="bob"),
    "red_error": pair(Eye(kind="cross", dy=-14), move="glitch", follow=0, colour="red"),
    "night": pair(OPEN, colour="night"),
    "night_rest": pair(Eye(kind="rest"), move="sleep", follow=0, colour="night"),
}
HIDDEN = {"attentive", "resting", "waking_up", "costume_low", "red_error", "night", "night_rest"}

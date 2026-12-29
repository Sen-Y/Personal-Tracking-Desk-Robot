import random
from datetime import datetime

import numpy as np
import pytest

from robot_face import ALL, RobotFace, demo
from robot_face.dots import MARGIN, fit, font
from robot_face.screens import CARDS


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def play(face, clock, seconds, step=0.04):
    for _ in range(round(seconds / step)):
        clock.now += step
        picture = face.render()
    return picture


@pytest.fixture
def rocky():
    clock = Clock()
    return RobotFace(clock, random.Random(1)), clock


def test_every_screen_draws_through_its_whole_animation(rocky):
    face, clock = rocky
    for name in ALL:
        face.show(name)
        assert play(face, clock, 6.5, 0.1).size == (320, 170), name


def test_everything_is_in_the_demo_list():
    from robot_face.faces import HIDDEN
    listed = {n for _, group in demo.SECTIONS for n in group}
    assert listed == set(ALL) - HIDDEN | {"night"}


def test_unknown_names_fall_back_to_neutral(rocky):
    face, clock = rocky
    face.show("happy")
    face.show("no such face", anything=1)
    assert face.name == "neutral"
    play(face, clock, 1)


def test_unknown_card_level_is_normal(rocky):
    face, clock = rocky
    face.show("event", level="panic")
    play(face, clock, 1)


def test_goes_back_to_neutral_after_the_time_given(rocky):
    face, clock = rocky
    face.show("happy", seconds=2)
    play(face, clock, 1.5)
    assert face.name == "happy"
    play(face, clock, 1)
    assert face.name == "neutral"


def test_eyes_follow_the_person(rocky):
    face, clock = rocky
    face.lively = False

    def pupil():
        play(face, clock, 1)
        c = face.canvas
        inside = (abs(c.X - 98) < 30) & (abs(c.Y - 85) < 28)
        return c.X[inside & (c.cells == 0)].mean()

    face.look_at(-1, 0)
    left = pupil()
    face.look_at(1, 0)
    assert pupil() - left > 6


def test_no_sudden_jump_when_a_face_changes(rocky):
    """Interrupting one change with another must carry on from what is on the screen."""
    face, clock = rocky
    face.lively = False
    play(face, clock, 1)
    face.show("sad")
    before = np.asarray(play(face, clock, 0.12), int)
    face.show("determined")
    clock.now += 0.001
    after = np.asarray(face.render(), int)
    assert (np.abs(after - before).max(axis=2) > 80).mean() < 0.02


def test_long_text_stays_inside_the_screen(rocky):
    face, clock = rocky
    long = "An extremely long calendar title that nobody could ever fit"
    samples = dict(title=long, text=long, sender=long, sky=long, network=long, message=long, label=long,
                   event=long, weather=long, items=[(long, False)] * 5, question=long, answer=long, when=long)
    for name in [*CARDS, "connected", "failed", "trivia", "eight_ball", "oops"]:
        face.show(name, **(samples if name != "message" else {**samples, "message": ""}))
        pixels = np.asarray(play(face, clock, 3), int)
        edge = pixels[20:150, 320 - MARGIN + 3:]
        assert edge.max() < 60, name


def test_shortened_text_ends_with_an_ellipsis():
    text, size = fit("A very long line of text indeed", 28, 90)
    assert text.endswith("…") and font(size).getlength(text) <= 90


@pytest.mark.parametrize("network", ["Rocky-Setup", "A much longer network name 12"])
def test_wifi_code_can_be_scanned(rocky, network):
    cv2 = pytest.importorskip("cv2")
    face, clock = rocky
    face.show("wifi_setup", network=network, password="test-only-pass")
    picture = np.asarray(play(face, clock, 1))[:, :, ::-1].copy()
    found = cv2.QRCodeDetector().detectAndDecode(cv2.resize(picture, None, fx=4, fy=4, interpolation=0))[0]
    assert found == f"WIFI:T:WPA;S:{network};P:test-only-pass;;"


def test_real_clock(rocky):
    face, clock = rocky
    face.show("clock_digital", now=datetime(2026, 1, 1, 0, 5))
    play(face, clock, 1)


def test_timer_stops_at_zero(rocky):
    face, clock = rocky
    face.show("timer", seconds=1, total=10)
    play(face, clock, 3)


def test_games_survive_every_instant():
    """The moments where one step hands over to the next are easy to get wrong."""
    from robot_face.dots import Canvas
    from robot_face.screens import SCREENS
    c = Canvas()
    for name in ("rock_paper_scissors", "dice", "coin", "eight_ball", "booting", "timer", "focus"):
        s = SCREENS[name]
        for t in np.nextafter(np.arange(0, 12.01, 0.1), 0):
            c.clear()
            s.draw(c, abs(t), s.data)


def test_a_frame_at_the_very_end_of_a_blink(rocky):
    face, clock = rocky
    face.lively = False
    for since in (0, 0.2199, 0.219999, 0.22, 0.2201):
        face._blink_at, clock.now = 0.0, since
        face.render()

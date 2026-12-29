import random
from datetime import datetime

import numpy as np
import pytest
from test_face import Clock, play

from robot_face import RobotFace
from robot_face.settings import Settings


class Wall:
    now = datetime(2026, 1, 1, 15, 0)

    def __call__(self):
        return self.now


@pytest.fixture
def rocky():
    clock, wall = Clock(), Wall()
    return RobotFace(clock, random.Random(1), settings=Settings(), wall=wall), clock, wall


def test_clock_and_bedtime_are_off_until_turned_on(rocky):
    face, clock, wall = rocky
    for hour in range(24):
        wall.now = datetime(2026, 1, 1, hour, 0)
        play(face, clock, 0.2)
        assert (face.name, face.asleep, face.brightness) == ("neutral", False, 1)


@pytest.mark.parametrize("style", ["digital", "analog", "minimal"])
def test_clock_is_the_resting_screen_once_on(rocky, style):
    face, clock, _ = rocky
    face.settings.change(mode="clock", clock_style=style)
    play(face, clock, 1)
    assert face.name == f"clock_{style}"
    face.show("happy", seconds=1)
    play(face, clock, 0.5)
    assert face.name == "happy"
    play(face, clock, 1)
    assert face.name == f"clock_{style}"
    face.settings.change(mode="face")
    play(face, clock, 1)
    assert face.name == "neutral"


def test_clock_keeps_real_time(rocky):
    face, clock, wall = rocky
    face.lively = False
    face._blink_at = -9
    face.settings.change(mode="clock")
    minutes = lambda: np.asarray(play(face, clock, 3))[40:130, 224:].copy()
    before = minutes()
    assert (minutes() == before).all()
    wall.now = datetime(2026, 1, 1, 15, 1)
    assert (minutes() != before).any()


def test_sleep_dims_and_wake_brings_it_back(rocky):
    face, clock, _ = rocky
    bright = np.asarray(play(face, clock, 1)).max()
    face.sleep()
    dark = np.asarray(play(face, clock, 3)).max()
    assert face.name == "asleep" and dark < bright * 0.3
    face.wake()
    assert np.asarray(play(face, clock, 3)).max() == bright and face.name == "neutral"


def test_everything_stays_dim_while_asleep(rocky):
    face, clock, _ = rocky
    face.sleep()
    play(face, clock, 3)
    face.show("event", seconds=2, level="urgent")
    assert np.asarray(play(face, clock, 1)).max() <= 255 * 0.26
    play(face, clock, 2)
    assert face.name == "asleep"


def test_sleep_can_be_fully_black(rocky):
    face, clock, _ = rocky
    face.settings.change(mode="clock", sleep_brightness=0)
    face.sleep()
    assert np.asarray(play(face, clock, 4)).max() == 0 and face.name == "sleep_clock"


def test_bedtime_past_midnight_and_waking_early(rocky):
    face, clock, wall = rocky
    face.settings.change(sleep_from="22:30", sleep_to="07:00")
    asleep = {}
    for h, m in ((22, 29), (22, 30), (0, 0), (6, 59), (7, 0)):
        wall.now = datetime(2026, 1, 1, h, m)
        play(face, clock, 0.2)
        asleep[h, m] = face.asleep
    assert list(asleep.values()) == [False, True, True, True, False]
    wall.now = datetime(2026, 1, 2, 23, 0)
    play(face, clock, 0.2)
    face.wake()
    wall.now = datetime(2026, 1, 3, 2, 0)
    play(face, clock, 0.2)
    assert not face.asleep                    # stays up after being woken
    wall.now = datetime(2026, 1, 3, 12, 0)
    play(face, clock, 0.2)
    wall.now = datetime(2026, 1, 3, 22, 30)
    play(face, clock, 0.2)
    assert face.asleep                        # and goes to bed again the next night


@pytest.mark.parametrize("bad", [dict(brightness=2), dict(brightness="high"), dict(mode="yes"), dict(alarm="7am"), dict(clock_style="round"),
                                 dict(sleep_from="25:00"), dict(volume=1)])
def test_wrong_choices_are_refused_and_change_nothing(bad):
    s = Settings()
    with pytest.raises(ValueError):
        s.change(sleep_brightness=0.5, **bad)
    assert s == Settings()


def test_choices_are_remembered_and_damage_is_survived(tmp_path):
    file = tmp_path / "deep" / "settings.json"
    Settings().change(mode="clock", brightness=0.4).save(file)
    assert Settings.load(file) == Settings(mode="clock", brightness=0.4)
    file.write_text('{"mode": "clock", "brightness": 9, "old": 1}')
    assert Settings.load(file) == Settings(mode="clock")
    for junk in ("{oops", "[]", ""):
        file.write_text(junk)
        assert Settings.load(file) == Settings()
    assert Settings.load(tmp_path / "missing.json") == Settings()


@pytest.mark.parametrize("mode, night", [("full_clock", "sleep_full"), ("alarm_clock", "sleep_full"), ("clock", "sleep_clock")])
def test_modes_and_what_they_sleep_as(rocky, mode, night):
    face, clock, _ = rocky
    face.settings.change(mode=mode)
    play(face, clock, 1)
    assert face.name in (mode, "clock_digital")
    face.sleep()
    play(face, clock, 1)
    assert face.name == night


def test_full_clock_has_no_eyes_and_they_come_back(rocky):
    face, clock, _ = rocky
    lit = lambda: (face.canvas.cells[:, :] > 0)[25:32].sum()
    face.lively = False
    face._blink_at = -9
    play(face, clock, 1)
    eyes = lit()
    face.settings.change(mode="full_clock")
    play(face, clock, 1)
    assert face._hidden == 1
    face.show("neutral")
    play(face, clock, 1)
    assert abs(lit() - eyes) < 12 and face._hidden == 0     # breathing moves a few dots


def test_alarm_rings_through_sleep_snoozes_and_stops(rocky):
    face, clock, wall = rocky
    face.settings.change(alarm="07:00", sleep_from="22:00", sleep_to="08:00")

    def at(day, h, m, s=0):
        wall.now = datetime(2026, 1, day, h, m, s)
        play(face, clock, 1)
        return face.ringing

    assert not at(2, 6, 59) and face.asleep
    assert at(2, 7, 0) and face.name == "alarm" and face.brightness > 0.9
    face.snooze()
    assert not at(2, 7, 0, 30) and face.name == "asleep"
    assert not at(2, 7, 8)
    assert at(2, 7, 9, 31)
    face.stop_alarm()
    assert not at(2, 7, 10) and not face.asleep and face.name == "neutral"
    assert at(3, 7, 0)                            # and again tomorrow
    assert not at(3, 7, 31)                       # gives up after half an hour


def test_no_alarm_unless_set(rocky):
    face, clock, wall = rocky
    for h in range(24):
        wall.now = datetime(2026, 1, 1, h, 0)
        play(face, clock, 0.1)
        assert not face.ringing


def test_a_card_does_not_cancel_the_alarm(rocky):
    face, clock, wall = rocky
    face.settings.change(alarm="07:00")
    wall.now = datetime(2026, 1, 1, 7, 0)
    play(face, clock, 0.2)
    face.show("event", seconds=1)
    play(face, clock, 2)
    assert face.ringing and face.name == "alarm"


@pytest.mark.parametrize("mode", ["full_clock", "alarm_clock"])
def test_every_time_of_day_fits_on_the_screen(mode):
    from robot_face.dots import Canvas
    from robot_face.screens import SCREENS
    c = Canvas()
    for minute in range(0, 24 * 60, 7):
        c.clear()
        SCREENS[mode].draw(c, 0, {"now": datetime(2026, 1, 1, minute // 60, minute % 60)})
        lit = c.X[c.cells > 0]
        assert lit.min() >= 9 and lit.max() <= 311, (minute, lit.min(), lit.max())

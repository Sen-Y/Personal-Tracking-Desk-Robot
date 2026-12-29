import json
import random
from collections import Counter
from datetime import datetime, timedelta

import pytest

from robot_face import ALL, RobotFace
from robot_face.settings import Settings
from rocky_mind import Mind, Sight
from rocky_mind.reactions import MOMENTS, REACTIONS, meaning


class Life:
    def __init__(self, folder, hour=15, seed=1, **kept):
        self.t, self.begin, self.log = 0.0, datetime(2026, 3, 4, hour, 0), []
        (folder / "m.json").write_text(json.dumps(kept))
        self.face = RobotFace(lambda: self.t, random.Random(seed), settings=Settings(), wall=self.wall)
        self.mind = Mind(self.face, lambda: self.t, self.wall, random.Random(seed), folder / "m.json", self.log.append)
        self.mind._moment = 1e9                 # no surprises unless a test wants them

    def wall(self):
        return self.begin + timedelta(seconds=self.t)

    def live(self, seconds, present=True, size=0.15, faces=1, step=0.2):
        for _ in range(round(seconds / step)):
            self.t += step
            self.mind.step(Sight(present, size, faces) if present else Sight())
            self.face._life(self.t)
            if self.face._until and self.t >= self.face._until or self.face._resting and self.face.name != self.face.home:
                self.face.rest()


def seen_ago(life_hour, hours):
    return (datetime(2026, 3, 4, life_hour, 0) - timedelta(hours=hours)).timestamp()


def test_every_face_and_reaction_exists(tmp_path):
    m = Life(tmp_path).mind
    for r in REACTIONS.values():
        assert all(f in ALL for f in r.faces)
        assert sum(w(m) if callable(w) else w for w in r.faces.values()) > 0
    assert all(f in ALL for f in MOMENTS)


@pytest.mark.parametrize("hours, why", [(0.1, "you came back"), (1, "you've been gone a while"), (8, "you were gone for hours")])
def test_greeting_depends_on_how_long_you_were_gone(tmp_path, hours, why):
    life = Life(tmp_path, last_seen=seen_ago(15, hours))
    life.live(2)
    assert why in life.log[0] and life.face.name != "neutral"


def test_first_meeting_and_good_morning(tmp_path):
    life = Life(tmp_path)
    life.live(2)
    assert "you're here" in life.log[0]
    life = Life(tmp_path, hour=8, last_seen=seen_ago(8, 10))
    life.live(2)
    assert "first time I see you today" in life.log[0]


def test_reactions_end_and_do_not_repeat_constantly(tmp_path):
    life = Life(tmp_path)
    life.live(8)
    assert life.face.name == "neutral"
    life.live(20)
    assert len(life.log) == 1


def test_a_short_camera_dropout_is_not_leaving(tmp_path):
    life = Life(tmp_path)
    life.live(90)
    life.live(5, present=False)
    life.live(5)
    assert life.mind.present and len(life.log) == 1
    life.live(9, present=False)
    assert "you left" in life.log[-1]


def test_peekaboo(tmp_path):
    life = Life(tmp_path)
    life.live(10)
    for _ in range(3):
        life.live(1, present=False)
        life.live(1)
    assert "peekaboo" in life.log[-1]


def test_coming_close_and_company_show_once(tmp_path):
    life = Life(tmp_path)
    life.live(10)
    life.live(10, size=0.5)
    assert sum("close" in x for x in life.log) == 1
    before = life.mind.energy
    life.live(20, faces=2)
    assert sum("somebody else" in x for x in life.log) == 1 and life.mind.energy < before + 0.15


def test_hurt_feelings_last_and_sorry_helps(tmp_path):
    life = Life(tmp_path)
    life.live(10)
    life.mind.heard("you're so stupid")
    life.live(6)
    life.mind.heard("shut up")
    life.live(12)
    assert life.face.name == "grumpy"           # still cross after the reaction is over
    assert "hurt" in life.mind.describe()
    life.mind.heard("I'm really sorry")
    life.live(12)
    assert life.face.name == "neutral"


def test_a_grudge_fades_by_itself(tmp_path):
    life = Life(tmp_path)
    life.live(5)
    life.mind.upset = 0.9
    life.live(1200, step=1)
    assert life.mind.upset < 0.1


def test_tired_at_night_and_bored_when_ignored(tmp_path):
    life = Life(tmp_path, hour=1)
    life.live(1500, step=1)
    assert life.face.mood == "sleepy" and any("late" in x for x in life.log)
    life = Life(tmp_path, hour=14)
    life.live(3000, step=1)
    assert life.face.mood == "bored"
    life.mind.heard("hi there")
    life.live(10)
    assert life.face.mood == "neutral"


def test_never_covers_something_more_important(tmp_path):
    life = Life(tmp_path)
    life.live(10)
    life.face.show("event", seconds=30)
    life.mind.heard("you're the best")
    assert life.face.name == "event" and life.mind.cheer > 0.4
    life.face.sleep()
    life.mind.happened("praise")
    assert life.face.name == "asleep"


def test_reactions_pop_up_over_a_clock_and_the_clock_returns(tmp_path):
    life = Life(tmp_path)
    life.face.settings.change(mode="full_clock")
    life.live(10)
    assert life.face.name == "full_clock"
    life.mind.heard("thank you")
    assert life.face.name in REACTIONS["thanks"].faces
    life.live(5)
    assert life.face.name == "full_clock"


def test_the_same_event_looks_different_with_a_friend(tmp_path):
    def faces(bond):
        got = Counter()
        for seed in range(60):
            life = Life(tmp_path, seed=seed, bond=bond)
            got[life.mind.happened("praise")] += 1
        return got
    assert faces(1.0)["love"] > faces(0.0)["love"] and len(faces(0.5)) >= 3


def test_little_moments_happen_but_not_too_often(tmp_path):
    life = Life(tmp_path)
    life.mind._moment = 0
    life.live(3600, step=0.5)
    moments = [x for x in life.log if "just because" in x]
    assert 12 < len(moments) < 60 and len(set(moments)) > 4


@pytest.mark.parametrize("text, event", [
    ("you're so cute", "praise"), ("You are not very smart", "insult"), ("good job Rocky", "praise"), ("thanks!", "thanks"),
    ("I'm sorry, what did you say?", None), ("sorry, I meant the other one", None), ("I'm so sorry", "sorry"),
    ("I had a rough day", "sad_news"), ("I'm not sad", None), ("I just passed my test", "good_news"), ("hahaha", "funny"),
    ("what time is it", None), ("is it a good idea to eat late", None), ("you\u2019re the best", "praise")])
def test_understands_tone(text, event):
    assert meaning(text) == event


def test_remembers_its_mood_and_survives_a_damaged_file(tmp_path):
    life = Life(tmp_path, cheer=0.7, bond=0.5, playful=99, last_seen="x")
    m = life.mind
    assert (m.cheer, m.bond, m.playful, m.last_seen) == (0.7, 0.5, 0.6, 0.0)
    m.save()
    assert Mind(life.face, file=m.file).bond == 0.5
    m.file.write_text("{oops")
    assert Mind(life.face, file=m.file).bond == 0.0

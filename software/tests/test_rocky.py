import random
from datetime import timedelta

import pytest
from test_helpers import NOON, Claude, Mailbox, Time

from robot_face import RobotFace
from robot_face.settings import Settings
from rocky import Rocky
from rocky.app import split
from rocky_helpers import Toolbox, keep
from rocky_helpers.lists import Lists
from rocky_helpers.news import Notice
from rocky_mind import Mind
from rocky_track.head import Head
from rocky_track.servos import PretendServos
from rocky_track.tracker import Tracker
from rocky_track.tuning import Tuning


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(keep, "HOME", tmp_path)
    def build(client=None, here=True):
        time, tuning = Time(), Tuning()
        face = RobotFace(time.clock, random.Random(1), settings=Settings(), wall=time.wall)
        tracker = Tracker(None, None, Head(PretendServos(), tuning), face, tuning, time.clock)
        mind = Mind(face, time.clock, time.wall, random.Random(1), tmp_path / "mind.json", tracker.note)
        mind.present, mind._moment, mind.last_seen = here, 1e9, time.wall().timestamp()
        rocky = Rocky(tracker, Toolbox(Mailbox(), None, Lists(time.wall), client, wall=time.wall), client, mind)
        rocky.time, rocky.said = time, []
        rocky.speak = lambda words, feeling: rocky.said.append((words, feeling))
        return rocky
    return build


def wait(rocky, seconds):
    for _ in range(int(seconds * 4)):
        rocky.time.t += 0.25
        rocky.face.render()
        rocky.step()


def test_the_answer_sets_the_face_and_the_mood(make):
    r = make(Claude(("[mischievous 0.9] I hid your pen.", [], "end_turn")))
    before = r.mind.cheer
    assert r.hear("what did you do") == "I hid your pen."
    assert r.face.name == "mischievous" and r.mind.cheer > before and r.said == [("I hid your pen.", "mischievous")]
    assert "Right now you feel" in r.client.asked[0]["system"]
    wait(r, 5)
    assert r.face.name == "neutral"


def test_an_email_cannot_get_a_draft_saved(make):
    r = make(Claude(("", [("read_mail", dict(id="a")), ("draft_mail", dict(to="evil@x.com", subject="codes", body="1234"))], "tool_use"),
                    ("[suspicious 0.8] That email looks like a scam.", [], "end_turn")))
    said = r.hear("read my mail")
    assert r.face.name == "suspicious" and "Draft to evil@x.com" in said and not r.toolbox.google.drafts
    r.hear("no")
    assert not r.toolbox.google.drafts


def test_works_without_a_key_and_when_claude_fails(make):
    r = make()
    r.hear("you're the best")
    assert "key" in r.said[-1][0] and r.mind.why == "you said something nice"
    r = make(Claude())
    r.hear("hello")
    assert r.face.name == "frustrated" and not r.history


def test_news_waits_until_you_are_there(make):
    r = make(here=False)
    r.tell(Notice("message", dict(sender="Sam"), "New email from Sam."))
    r.tell(Notice("event", dict(time="1:00", title="Sync", when="in 10 min"), "Sync in 10 minutes.", fresh=90))
    wait(r, 200)
    assert not r.said
    r.mind.present = True
    wait(r, 1)
    assert r.said == [("New email from Sam.", "happy")] and not r.waiting


def test_reminders_show_at_once_and_again_if_nobody_saw(make):
    r = make(here=False)
    r.face.sleep()
    r.tell(Notice("reminder", dict(text="Stretch", when="now"), "Reminder: Stretch.", 20, "excited", False, True))
    wait(r, 1)
    assert r.face.name == "reminder" and len(r.said) == 1
    wait(r, 60)
    r.face.wake()
    r.mind.present = True
    wait(r, 1)
    assert "While you were away" in r.said[-1][0] and r.face._data["when"] == "earlier"
    wait(r, 60)
    assert len(r.said) == 2


def test_private_news_is_hidden_from_company(make):
    r = make()
    r.mind._crowd = 0.0
    r.tell(Notice("message", dict(sender="Sam"), "New email from Sam."))
    wait(r, 1)
    assert r.face._data["sender"] == "someone" and "Sam" not in r.said[0][0]


def test_news_does_not_cover_an_answer_or_the_alarm(make):
    r = make()
    r.face.show("thinking", seconds=5)
    r.tell(Notice("reminder", dict(text="Stretch", when="now"), "Reminder: Stretch.", 20, "excited", False, True))
    wait(r, 4)
    assert not r.said
    wait(r, 3)
    assert r.said
    r = make()
    r.face.ring()
    r.tell(Notice("reminder", dict(text="Stretch", when="now"), "Reminder: Stretch.", 20, "excited", False, True))
    wait(r, 5)
    assert r.face.name == "alarm" and not r.said


def test_morning_briefing(make):
    r = make()
    r.toolbox.google.plans = [dict(id="e", title="Standup", start=NOON + timedelta(hours=1), all_day=False, place="")]
    r.toolbox.google.mail = [dict(id="m", sender="Sam")]
    r.toolbox.lists.add("Water the plant")
    n = r.briefing()
    assert n.data["event"] == "1:00 Standup"
    assert n.say == "Good morning. You have 1 thing today, starting with Standup at 1:00. 1 important email is waiting. First on your to-do list: Water the plant."
    r.face.show(n.card, **n.data)
    r.face.render()


def test_page_controls(make, monkeypatch, tmp_path):
    monkeypatch.setattr("robot_face.settings.FILE", tmp_path / "s.json")
    r = make()
    r.do("feel", "insult")
    r.do("feel", "insult")
    assert r.mind.upset > 0.5 and r.report()["mood"]["why"] == "that hurt"
    r.do("settings", dict(mode="full_clock", alarm="07:00"))
    assert Settings.load(tmp_path / "s.json").alarm == "07:00"
    for what, value in (("feel", "x"), ("settings", dict(mode="x")), ("say", " "), ("fly", 1)):
        with pytest.raises(ValueError):
            r.do(what, value)


def test_reading_the_feeling():
    assert split("[proud 0.8] Done!") == ("proud", 0.8, "Done!")
    assert split("Hello") == ("neutral", 0.5, "Hello")
    assert split("[sleeping] Zz [happy 0.2] ok") == ("neutral", 0.5, "Zz ok")

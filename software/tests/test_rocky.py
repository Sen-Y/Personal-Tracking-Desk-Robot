import random
from datetime import timedelta

import pytest
from test_helpers import NOON, Claude, Mailbox, Time

from robot_face import RobotFace
from robot_face.settings import Settings
from rocky import Rocky
from rocky.app import ALONE
from rocky_voice import config
from rocky_voice.robot import ASLEEP, AWAKE
from rocky_voice.voice import Silent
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
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    def build(client=None, here=True, voice=None):
        time, tuning = Time(), Tuning()
        face = RobotFace(time.clock, random.Random(1), settings=Settings(), wall=time.wall)
        tracker = Tracker(None, None, Head(PretendServos(), tuning), face, tuning, time.clock)
        mind = Mind(face, time.clock, time.wall, random.Random(1), tmp_path / "mind.json", tracker.note)
        mind.present, mind._moment, mind.last_seen = here, 1e9, time.wall().timestamp()
        rocky = Rocky(tracker, Toolbox(Mailbox(), None, Lists(time.wall), wall=time.wall), client, mind, voice=voice)
        rocky.time = time
        rocky.say = lambda text: (rocky.talker.hear(text), rocky.chat[-1][1])[1]
        return rocky
    return build


def wait(rocky, seconds):
    for _ in range(int(seconds * 4)):
        rocky.time.t += 0.25
        rocky.face.render()
        rocky.step()
        rocky.talker.tick()


def said(rocky):
    return [words for who, words in rocky.chat if who == "Rocky"]


def test_the_answer_sets_the_face_and_the_mood(make):
    r = make(Claude(("[mischievous 0.9] I hid your pen.", [], "end_turn")))
    before = r.mind.cheer
    assert r.say("what did you do") == "I hid your pen."
    assert r.face.name == "mischievous" and r.mind.cheer > before
    assert "Right now you feel" in r.talker.brain.client.asked[0]["system"]
    wait(r, 5)
    assert r.face.name == "neutral"


def test_an_email_cannot_get_a_draft_saved(make):
    r = make(Claude(("", [("read_mail", dict(id="a")), ("draft_mail", dict(to="evil@x.com", subject="codes", body="1234"))], "tool_use"),
                    ("[suspicious 0.8] That email looks like a scam.", [], "end_turn")))
    answer = r.say("read my mail")
    assert answer.startswith("That email looks like a scam. Draft to evil@x.com") and not r.toolbox.google.drafts
    r.say("no")
    assert not r.toolbox.google.drafts


def test_works_without_a_key_and_when_claude_fails(make):
    r = make()
    r.say("you're the best")
    assert not said(r) and r.mind.why == "you said something nice" and not r.face.free
    assert "key" in r.say("why is the sky blue")


def test_news_waits_until_you_are_there(make):
    r = make(here=False)
    r.tell(Notice("message", dict(sender="Sam"), "New email from Sam."))
    r.tell(Notice("event", dict(time="1:00", title="Sync", when="in 10 min"), "Sync in 10 minutes.", fresh=90))
    wait(r, 200)
    assert not said(r)
    r.mind.present = True
    wait(r, 1)
    assert said(r) == ["New email from Sam."] and not r.waiting and r.face.name == "message"


def test_reminders_show_at_once_and_again_if_nobody_saw(make):
    r = make(here=False)
    r.face.sleep()
    r.tell(Notice("reminder", dict(text="Stretch", when="now"), "Reminder: Stretch.", 20, "excited", False, True))
    wait(r, 1)
    assert r.face.name == "reminder" and len(said(r)) == 1
    wait(r, 60)
    r.face.wake()
    r.mind.present = True
    wait(r, 1)
    assert "While you were away" in said(r)[-1] and r.face._data["when"] == "earlier"
    wait(r, 60)
    assert len(said(r)) == 2


def test_private_news_is_hidden_from_company(make):
    r = make()
    r.mind._crowd = 0.0
    r.tell(Notice("message", dict(sender="Sam"), "New email from Sam."))
    wait(r, 1)
    assert r.face._data["sender"] == "someone" and "Sam" not in said(r)[0]


def test_news_does_not_cover_an_answer_or_the_alarm(make):
    r = make()
    r.face.show("thinking", seconds=5)
    r.tell(Notice("reminder", dict(text="Stretch", when="now"), "Reminder: Stretch.", 20, "excited", False, True))
    wait(r, 4)
    assert not said(r)
    wait(r, 3)
    assert said(r)
    r = make()
    r.face.ring()
    r.tell(Notice("reminder", dict(text="Stretch", when="now"), "Reminder: Stretch.", 20, "excited", False, True))
    wait(r, 5)
    assert r.face.name == "alarm" and not said(r)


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


def test_tools_skills_and_approval_share_one_conversation(make):
    r = make(Claude(("[curious 0.4] Sure.", [("add_event", dict(title="Lunch", start="2026-03-05T12:30"))], "tool_use"), ("", [], "end_turn")))
    assert "timer" not in r.say("set a pasta timer for ten minutes") and r.face.name == "timer" and not r.talker.brain.client.asked
    assert "Shall I?" in r.say("plan lunch")
    assert r.say("Rocky, yes please") == "Done, it's on your calendar." and r.toolbox.google.added
    assert r.talker.brain.history[-1]["content"] == "Done, it's on your calendar."
    r.say("forget everything")
    r.say("yes")
    assert not r.talker.brain.history and not r.toolbox.private


def test_an_interrupted_question_is_never_approved(make):
    r = make(Claude(("[curious 0.4] Sure.", [("add_event", dict(title="Lunch", start="2026-03-05T12:30"))], "tool_use"), ("", [], "end_turn")))
    talk = r.talker.brain.ask("plan lunch")
    next(talk)
    talk.close()
    assert r.toolbox.answer("yes") is None
    r.toolbox.next_question(), r.talker.brain.history.clear()
    make_sound, r.talker.voice.make = r.talker.voice.make, lambda *a, **k: (r.talker.stop.set(), (None, 0))[1]
    r.say("plan lunch")
    r.talker.voice.make = make_sound
    r.say("yes")
    assert not r.toolbox.google.added


def test_dozes_alone_and_greets_you_when_you_return(make):
    r = make(here=False)
    wait(r, ALONE + 5)
    assert r.dozing and r.face.asleep
    r.mind._arrived(r.time.t, r.time.wall(), 8 * 3600)
    assert not r.face.asleep and r.mind.why == "you were gone for hours"
    r.say("go to sleep")
    r.mind._arrived(r.time.t, r.time.wall(), 8 * 3600)
    assert r.face.asleep                    # it was told to sleep, so seeing you isn't enough


class Ears:
    talking = False
    def open(self): pass
    def close(self): pass
    def clear(self): pass
    def reset(self): pass


def test_ears_close_but_eyes_stay_open_while_you_are_there(make, monkeypatch):
    monkeypatch.setattr(config, "AFTER_SPEAKING", 0)
    ears = Ears()
    speaker = Silent(None)
    r = make(voice=dict(voice=type("V", (), {"make": lambda *a: (None, 0)})(), speaker=speaker, mic=ears, listener=ears))
    r.talker.wake_up()
    wait(r, 10)
    assert r.talker.state == AWAKE and r.face.free and r.report()["ears"] == "Listening"
    ears.talking = True
    wait(r, 2)
    assert r.face.name == "listening"
    ears.talking = False
    wait(r, config.SLEEP_AFTER + 5)
    assert r.talker.state == ASLEEP and not r.face.asleep and "hey Rocky" in r.report()["ears"]
    r.do("press", "")
    wait(r, 1)
    assert r.talker.state == AWAKE
    r.face.sleep()
    wait(r, 1)
    assert r.talker.state == ASLEEP


def test_quiet_time_and_the_microphone_switch(make, monkeypatch):
    monkeypatch.setattr(config, "AFTER_SPEAKING", 0)
    monkeypatch.setattr(config, "QUIET_LOOK", 0)
    ears, spoken = Ears(), []
    r = make(voice=dict(voice=type("V", (), {"make": lambda self, text, keep=False: (spoken.append(text), (None, 0))[1]})(), speaker=Silent(None), mic=ears, listener=ears))
    r.say("be quiet for an hour")
    r.tell(Notice("message", dict(sender="Sam"), "New email from Sam."))
    r.tell(Notice("reminder", dict(text="Stretch", when="now"), "Reminder: Stretch.", 20, "excited", False, True))
    wait(r, 60)
    assert "Reminder: Stretch." in spoken and "New email from Sam." not in spoken and "New email from Sam." in said(r)
    r.do("press", "m")
    wait(r, 1)
    r.do("press", "")
    wait(r, 1)
    assert r.report()["ears"] == "Microphone off"


def test_page_button_stops_the_alarm(make):
    r = make()
    r.face.ring()
    wait(r, 2)
    assert r.report()["ringing"]
    r.do("press", "")
    assert not r.face.ringing


def test_autostart_file():
    from rocky.autostart import service
    text = service("/usr/bin/python3", "/home/me/my robot", ["--voice"])
    assert 'WorkingDirectory=/home/me/my robot\n' in text and '"/usr/bin/python3" "-u" "-m" "rocky" "--quiet" "--voice"' in text


def test_lists_alarm_and_reminders_without_a_key(make):
    r = make()
    assert "Added" in r.say("add buy milk to my to-do list") and r.toolbox.lists.todos[-1]["text"] == "buy milk"
    assert "remind you" in r.say("remind me to call Sam tomorrow at 4") and r.toolbox.lists.reminders[-1]["text"] == "call Sam"
    r.face.settings.save = lambda: None
    assert "7:30 AM" in r.say("wake me up at 7:30") and r.face.settings.alarm == "07:30"
    assert "saved it" in r.say("why is the sky blue")

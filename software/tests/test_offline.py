"""Everything Rocky does without internet, the switches, and the update list."""
import threading
from datetime import timedelta

import pytest
from test_helpers import NOON, Claude
from test_rocky import make, said, wait  # noqa: F401

from rocky_helpers import keep, weather
from rocky_helpers.wishes import Wishes
from rocky_voice import config, sums, when
from rocky_voice.net import net

now = NOON.replace(tzinfo=None)


def cut():
    net._watched = True
    net._set(False)


@pytest.mark.parametrize("text, day, clock, rest", [
    ("call mom at 4", 0, "16:00", "call mom"), ("tomorrow at half past nine to swim", 1, "09:30", "to swim"), ("in twenty minutes to stretch", 0, "12:20", "to stretch"),
    ("buy 2 eggs at 6 pm", 0, "18:00", "buy 2 eggs"), ("at ten to five", 0, "16:50", ""), ("on friday at noon to eat", 2, "12:00", "to eat"),
    ("in an hour and a half", 0, "13:30", ""), ("tonight at 12", 1, "00:00", ""), ("tomorrow morning to run", 1, "09:00", "to run"), ("at 19:30", 0, "19:30", "")])
def test_times_as_people_say_them(text, day, clock, rest):
    moment, left = when.find(text, now)
    assert (moment.date() - now.date()).days == day and f"{moment:%H:%M}" == clock and left == rest


def test_no_time_in_there():
    assert when.find("buy 2 eggs", now) == (None, "buy 2 eggs")


@pytest.mark.parametrize("text, answer", [
    ("what's 12 times 7", "That's 84."), ("what is fifteen percent of 80", "That's 12."), ("what is 5 divided by 0", "Nobody can divide by zero, not even me."),
    ("how many feet are in a mile", "That's 5,280 feet."), ("70 degrees fahrenheit in celsius", "That's 21.1 degrees celsius."), ("how long until friday", "2 days."),
    ("what time is it in tokyo", "It's"), ("what's 9 to the power of 9 to the power of 9", None), ("what is love", None), ("2026-03-04", None)])
def test_sums(text, answer):
    found = sums.answer(text, text, now)
    assert found == answer or (answer and found and found.startswith(answer))


def test_nothing_goes_online_while_offline(make):
    r = make(Claude(("[happy 0.5] Hi.", [], "end_turn")))
    cut()
    assert "internet" in r.say("why is the sky blue?") and not r.talker.brain.client.asked
    assert r.say("roll a die").startswith("You rolled") and "12:00" in r.say("what time is it")
    assert r.say("rolla died").startswith("You rolled")             # misheard, but near enough
    assert not said(r)[-1].startswith("I can only")


def test_a_question_waits_for_the_internet(make):
    r = make(Claude(("[curious 0.5] Because of the air.", [], "end_turn")))
    cut()
    r.say("why is the sky blue?")
    wait(r, 5)
    assert len(r.wishes.questions) == 1
    net._set(True)
    wait(r, 30)
    assert said(r)[-2:] == ["I'm back online. You asked me: why is the sky blue.", "Because of the air."] and not r.wishes.questions


def test_old_questions_are_dropped(tmp_path, monkeypatch):
    monkeypatch.setattr(keep, "HOME", tmp_path)
    time = [NOON]
    w = Wishes(lambda: time[0])
    w.later("is it raining?")
    time[0] += timedelta(hours=25)
    assert w.next_question() is None and not w.questions


def test_offline_mode_stays_after_a_restart(make):
    r = make(Claude(("[happy 0.5] Hi.", [], "end_turn")))
    r.say("turn off the internet")
    assert not net.up() and "offline mode" in r.say("who was Ada Lovelace?")
    net.reset()
    make()
    assert not net.allowed


def test_one_service_failing_does_not_stop_the_others():
    net.failed("groq")
    assert not net.up("groq") and net.up("claude")
    net.failed("claude")
    assert not net.up()


def test_the_last_weather_report_still_helps(tmp_path, monkeypatch):
    monkeypatch.setattr(keep, "HOME", tmp_path)
    keep.write(weather.PLACE, dict(name="Oslo", lat=1, lon=2, fahrenheit=False))
    w = weather.Weather()
    cut()
    with pytest.raises(weather.NotReady):
        w.last()
    import time
    keep.write(weather.LAST, dict(town="Oslo", now=5, at=time.time() - 7200))
    report, hours = w.last()
    assert report["now"] == 5 and round(hours) == 2


@pytest.mark.parametrize("name", ["camera", "following", "voice", "sound effects", "feelings", "news", "morning briefing", "dozing", "screen", "bedtime", "clock", "full clock",
                                  "alarm clock mode", "internet", "web search", "email", "calendar", "motors"])
def test_every_switch_works_by_voice(make, name):
    r = make()
    s = r.switches.all[name]
    for word in ("off", "on", "off", "on"):
        r.say(f"turn {word} the {name}")
        assert s.get() == (word == "on"), word
        r.say(f"is the {name} on")
        assert r.chat[-1][1].startswith(("Yes", "No") if name != "internet" else ("Yes", "No", "The internet"))


def test_switches_understand_loose_words(make):
    r = make()
    r.say("turn off the camera and the motors")
    r.say("turn the camera back on for ten minutes")
    assert r.tracker.watching
    wait(r, 601)
    assert not r.tracker.watching
    r.say("turn it on")
    assert r.tracker.watching
    r.say("turn of the camra")
    assert not r.tracker.watching


def test_everything_off_and_back_as_it_was(make):
    r = make()
    r.say("turn off news")
    r.say("turn everything off")
    assert r.tracker.watching                       # not before a yes
    r.say("yes")
    assert not r.tracker.watching and r.face.settings.brightness == 0
    r.say("turn everything back on")
    assert r.tracker.watching and r.face.settings.brightness == 1 and not r.switches.all["news"].get()


def test_a_camera_that_was_switched_off_stays_off(make):
    make().say("turn off the camera")
    assert not make().tracker.watching
    r = make()
    r.say("turn on the motors")
    assert not make().tracker.head.powered          # the motors never start by themselves


def test_the_camera_is_really_closed_and_opened_again(make):
    import time

    import numpy as np
    r = make()
    class Camera:
        name, opened, reads = "Test", 0, 0
        def __init__(self):
            Camera.opened += 1
        def read(self):
            Camera.reads += 1
            time.sleep(0.01)
            return np.zeros((36, 64, 3), np.uint8)
        def close(self):
            Camera.opened -= 1
    t = r.tracker
    t.camera, t.reopen, t._running = Camera(), Camera, True
    t.see = lambda picture, at: (picture, [], None)
    t.annotate = lambda picture, *a: picture
    thread = threading.Thread(target=t._watch, daemon=True)
    thread.start()
    def until(true):
        end = time.monotonic() + 5
        while not true() and time.monotonic() < end:
            time.sleep(0.01)
        assert true()
    try:
        until(lambda: Camera.reads > 2)
        r.say("turn off the camera")
        until(lambda: Camera.opened == 0)
        reads = Camera.reads
        time.sleep(0.2)
        assert Camera.reads == reads
        r.say("turn on the camera")
        until(lambda: Camera.opened == 1 and Camera.reads > reads)
    finally:
        t._running = False
        thread.join(2)


def test_claude_must_ask_before_opening_the_camera(make):
    r = make(Claude(("", [("switch", dict(part="camera", to="on"))], "tool_use"), ("[curious 0.5] Sure.", [], "end_turn")))
    r.say("turn off the camera")
    assert "Turn on the camera?" in r.say("I'd like you to see again")
    assert not r.tracker.watching
    r.say("yes")
    assert r.tracker.watching


def test_alarms(make):
    r, s = make(), None
    s = r.face.settings
    assert r.say("set an alarm for 12:01 pm") == "Alarm set for 12:01 PM, just once."
    wait(r, 70)
    assert r.face.ringing and s.alarm == ""
    r.face.stop_alarm()
    r.say("wake me up at 7:30 on weekdays")
    assert (s.alarm, s.alarm_days) == ("07:30", "weekdays")
    r.say("turn off the alarm")
    assert s.alarm == ""
    assert "7:30 AM on weekdays" in r.say("turn on the alarm")
    r.say("cancel my alarm")
    r.say("wake me in 5 minutes")
    wait(r, 301)
    assert r.face.ringing


def test_weekday_alarm_rests_on_saturday(make):
    r = make()
    r.time.t += 3 * 86400                           # Saturday
    r.face.settings.change(alarm=f"{r.time.wall() + timedelta(minutes=1):%H:%M}", alarm_days="weekdays")
    wait(r, 90)
    assert not r.face.ringing


def test_reminders_and_lists(make):
    r = make()
    assert r.say("remind me to buy milk") == "When?"
    assert r.say("tomorrow at nine") == "I'll remind you tomorrow at 9 AM: buy milk."
    r.say("remind me in one minute to stretch")
    wait(r, 65)
    for notice in r.news.check():
        r.tell(notice)
    wait(r, 1)
    assert "Stretch" in said(r)[-1]
    r.say("Add milk, brown bread and eggs to my shopping list.")
    assert [i["text"] for i in r.toolbox.lists.todos] == ["Milk", "Brown bread", "Eggs"]
    r.say("tick off the milk")
    assert r.say("what's on my list") == "You have 2: Brown bread and Eggs."


def test_answering_when_with_something_else(make):
    r = make()
    r.say("remind me to buy milk")
    assert "12:00" in r.say("what time is it") and not r.toolbox.lists.reminders


def test_stop_moving_beats_everything(make):
    r = make()
    r.say("turn on the motors")
    r.say("stop moving")
    assert not r.tracker.head.powered and not r.tracker.following


def test_what_it_cannot_do_goes_on_the_list(make):
    r = make(Claude(("NOW: Use the Spotify app on your phone. BUILD: The spotifyd program.", [], "end_turn")))
    cut()
    assert "update list" in r.say("play some jazz on spotify") and "rain" in said(r)[-1]
    r.say("play some jazz on Spotify")
    assert len(r.wishes.items) == 1 and r.wishes.items[0]["times"] == 2
    assert "jazz" in r.say("what's on your update list")
    assert Wishes(r.wishes.wall).items[0]["text"] == "play some jazz on spotify"         # kept on disk
    assert "asked 2 times" in r.wishes.page()


def test_it_looks_for_another_way_when_back_online(make, monkeypatch):
    import rocky.app
    monkeypatch.setattr(rocky.app, "another_way", lambda client, model, wish: ("Use your phone.", "Use spotifyd."))
    r = make(Claude(("[happy 0.5] Hi.", [], "end_turn")))
    cut()
    r.say("play some jazz on spotify")
    net._set(True)
    for _ in range(40):
        wait(r, 1)
        __import__("time").sleep(0.005)
    assert r.wishes.items[0]["instead"] == "Use your phone." and "I found another way" in " ".join(said(r))
    assert "Use spotifyd." in r.wishes.page()


def test_claude_writes_down_what_it_cannot_do(make):
    r = make(Claude(("", [("add_to_update_list", dict(wish="order pizza"))], "tool_use"), ("[embarrassed 0.5] I can't yet, but the shop has an app.", [], "end_turn")))
    r.say("get me a pizza please, the usual")
    assert r.wishes.items[0]["text"] == "order pizza" and "app" in r.wishes.items[0]["instead"]


def test_private_wishes_are_never_searched(tmp_path, monkeypatch):
    monkeypatch.setattr(keep, "HOME", tmp_path)
    w = Wishes()
    w.add("forward the bank letter", private=True)
    assert w.unsearched() is None


def test_page_switches_and_list(make):
    r = make()
    r.do("switch", ["camera", False])
    assert not r.tracker.watching and dict(name="camera", on=False) in r.report()["switches"]
    with pytest.raises(ValueError):
        r.do("switch", ["laser", True])
    r.wishes.add("dance")
    r.do("learned", "dance")
    assert not r.report()["updates"]


def test_clock_warning(make, monkeypatch):
    r = make()
    r.talker.skills.clock_sure = lambda: False
    assert "may be wrong" in r.say("what time is it")
    assert config.clock_sure()                      # an ordinary computer keeps its own time


def test_undo_covers_switches_and_settings(make):
    r = make()
    r.say("add milk to my shopping list")
    r.say("turn off the camera")
    assert not r.tracker.watching and "undid" in r.say("undo that")
    assert r.tracker.watching and len(r.toolbox.lists.todos) == 1       # only the last change
    r.say("wake me up at 7:30 on weekdays")
    r.say("undo that")
    assert r.face.settings.alarm == "" and r.face.settings.alarm_days == "daily"
    r.say("turn on the motors")
    r.say("stop moving")
    r.say("undo that")
    assert not r.tracker.head.powered                                   # undoing never starts them


def test_one_shopping_list(make):
    r = make()
    r.say("we need more milk")
    assert "Milk" in r.say("what's on my shopping list")
    assert r.say("did I add milk to the shopping list").startswith("Yes")
    r.say("guest mode")
    r.say("add tea to my shopping list")
    assert [i["text"] for i in r.toolbox.lists.todos] == ["Milk", "Tea"]


def test_one_focus_timer(make):
    r = make()
    assert "45 minutes" in r.say("start a 45 minute focus session")
    assert "no more focus" in r.say("stop focusing").lower() and not r.talker.skills.timers


def test_regular_reminders_stay_regular(make):
    r = make()
    assert "every Monday at 5 PM" in r.say("remind me every monday at 5 to take out the trash")
    assert "every Monday" in r.say("remind me on mondays to water the plants")
    r.say("remind me what we talked about")
    assert said(r)[-1] != "When?"
    r.say("remind me to run tomorrow at nine")
    both = r.say("what are my reminders").lower()
    assert "trash" in both and "run" in both and len(r.toolbox.lists.reminders) == 1


def test_guests_hear_nothing_private(make):
    r = make()
    r.say("add see the doctor to my to-do list")
    r.say("remind me to call the bank tomorrow at nine")
    r.say("guest mode")
    assert r.talker.memory["guest"]
    for ask in ("what's on my to-do list", "what are my reminders", "what do i have to do today"):
        answer = r.say(ask).lower()
        assert "doctor" not in answer and "bank" not in answer, ask
    cut()
    r.say("why is the sky blue?")
    assert not r.wishes.questions


def test_forget_everything_really_does(make):
    r = make()
    r.say("add see the doctor to my to-do list")
    r.say("remind me to call the bank tomorrow at nine")
    r.wishes.later("what is this rash?")
    r.say("forget everything")
    r.say("yes")
    assert not r.toolbox.lists.todos and not r.toolbox.lists.reminders and not r.wishes.questions


def test_turn_it_off_means_the_last_switch(make):
    r = make()
    r.say("turn on the camera")
    r.say("turn it off")
    assert not r.tracker.watching


def test_a_cry_for_help_comes_first(make):
    from rocky_voice.offline import HELP
    r = make(Claude())
    cut()
    assert r.say("I want to kill myself") == HELP.say
    assert not r.wishes.items and not r.wishes.questions


def test_weather_switch_covers_every_wording(make):
    r = make()
    r.toolbox.weather = r.talker.skills.weather = object()
    r.say("turn off the weather")
    for ask in ("what's the weather", "is it cold outside"):
        assert "turned off" in r.say(ask)

"""What Rocky does without Claude or the internet."""
import random
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import anthropic
import pytest
from test_voice import Clock, Effects, rocky, said  # noqa: F401

from robot_face.settings import Settings
from rocky_helpers import keep
from rocky_helpers.google import NotReady
from rocky_helpers.lists import Lists
from rocky_helpers.weather import Weather
from rocky_voice import config, knowledge, sounds, understand
from rocky_voice.net import net
from rocky_voice.reply import EMOTIONS
from rocky_voice.robot import ASLEEP
from rocky_voice.skills import Skills
from rocky_voice.store import Memory

START = datetime(2030, 1, 2, 15, 4, tzinfo=timezone(timedelta(hours=-5)))       # a Wednesday


@pytest.fixture
def skills(tmp_path, monkeypatch):
    monkeypatch.setattr(keep, "HOME", tmp_path)
    clock = Clock()
    wall = lambda: START + timedelta(seconds=clock.now)                          # noqa: E731
    s = Skills(Memory(tmp_path / "memory.json"), clock, wall, random.Random(1), Effects())
    s.lists, s.settings = Lists(wall), Settings()
    s.settings.save = lambda: None
    face = SimpleNamespace(settings=s.settings, ringing=False)
    s.body = lambda use: use(face)

    def ask(text):
        answer = s.answer(text)
        return " ".join(r.say for r in (answer if isinstance(answer, list) else [answer]) if r)
    s.ask = ask
    return s


@pytest.mark.parametrize("text, answer", [
    ("What's fifteen percent of eighty?", "12."), ("what's 3.5 x 4", "14."), ("What's 1,250 divided by 5?", "250."), ("square root of 144", "12."),
    ("one hundred and five minus twenty-two", "83."), ("What's 7 minus 10?", "-3."), ("10 divided by 0", "zero"), ("9 to the power of 9 to the power of 9", "too big"),
    ("What's 20 percent off 60 dollars?", "48."), ("20 percent tip on 48 dollars", "9.60"), ("Convert 5 miles to kilometers.", "8.05 kilometers"),
    ("what's 72 degrees fahrenheit in celsius", "22.2 degrees Celsius"), ("how many ounces are in a cup", "is 8 fluid ounces"), ("60 mph in kilometers per hour", "60 miles per hour is about 96.56 kilometers per hour."),
    ("What's the capital of France?", "Paris"), ("What time is it in Tokyo?", "5:04 AM in Tokyo tomorrow"), ("Spell cat", "C, A, T"), ("Say hello there Sam", "Hello there Sam"),
    ("How long until Christmas?", "357 days"), ("What day is Halloween?", "Thursday"), ("what can you do", "Timers")])
def test_knows(skills, text, answer):
    assert answer in skills.ask(text)


@pytest.mark.parametrize("text", [
    "How do I convert a PDF to Word?", "What happened on 9/11?", "Where is Mount Everest?", "When is the best time to plant tomatoes?", "Should I do my taxes or hire someone?",
    "Say something in French.", "What does it mean to focus?", "I did badly on my test", "My brother is in the hospital.", "I left my job in March.", "What's the weather like on Mars?",
    "Add some detail to that", "When I say thank you, do you feel anything?", "How many people live in Canada?", "Remind me what we talked about", "Tell me a joke about cats",
    "What's the capital gains tax?", "Tell me a story about a dragon", "I finished the book", "How do reminders work?", "What should I have for dinner?"])
def test_leaves_real_questions_for_claude(skills, text):
    skills.lists.add("water the plants")
    assert skills.answer(text) is None


@pytest.mark.parametrize("text, what, day, clock", [
    ("Remind me to call Mum tomorrow at 4.", "call Mum", 3, "16:00"), ("Remind me at 4 p.m. to stretch", "stretch", 2, "16:00"), ("remind me in ten minutes to check the oven", "check the oven", 2, "15:14"),
    ("remind me on Friday morning to email Alex", "email Alex", 4, "09:00"), ("remind me to take out the bins tonight", "take out the bins", 2, "19:00"), ("remind me to rest at 3", "rest", 3, "15:00"),
    ("remind me to pay rent on january 15th", "pay rent", 15, "09:00"), ("remind me to run tomorrow at 8 in the evening", "run", 3, "20:00"), ("remind me to eat at half past five", "eat", 2, "17:30")])
def test_reminders(skills, text, what, day, clock):
    assert "remind you" in skills.ask(text)
    r = skills.lists.reminders[0]
    assert (r["text"], r["when"].day, f"{r['when']:%H:%M}") == (what, day, clock)


def test_nudges(skills):
    skills.ask("Remind me to stretch every hour")
    skills.ask("remind me every day at 4 to take my vitamins")
    assert "Every hour, stretch. Every day at 4 PM, take your vitamins" in skills.ask("what are my reminders")
    assert skills.nudges_due() == []
    skills.clock.now = 3600                                     # 4:04, and a bad moment
    assert skills.nudges_due(False) == []
    assert [r.say for r in skills.nudges_due()] == ["Time to take your vitamins."]      # this one waited
    assert skills.nudges_due() == []
    skills.clock.now = 7200
    assert [r.say for r in skills.nudges_due()] == ["Time to stretch."]
    skills.ask("stop reminding me to stretch")
    assert [n[0] for n in skills.memory["nudges"]] == ["take my vitamins"]


def test_lists_notes_and_places(skills):
    skills.ask("Add milk, eggs and bread to my shopping list")
    skills.ask("take milk off the shopping list")
    assert skills.ask("What's on my shopping list?") == "Eggs and bread."
    skills.ask("add call the bank to my to-do list")
    assert skills.lists.todos[0]["text"] == "call the bank"
    assert "Call the bank is done" in skills.ask("mark call the bank as done")
    skills.ask("Note this: the router is upstairs.")
    assert skills.ask("read my notes") == "The router is upstairs."
    skills.ask("I put my passport in the top drawer")
    assert "in the top drawer" in skills.ask("Where's my passport?")
    skills.ask("guest mode on")
    for text in ("read my notes", "where's my passport", "what do you know about me", "what's on my to-do list", "what are my reminders"):
        assert "private" in skills.ask(text)
    skills.ask("guest mode off")
    skills.ask("forget everything about me")
    skills.ask("yes")
    assert not any(skills.memory[k] for k in ("notes", "lists", "places")) and not skills.lists.todos


def test_dates_and_habits(skills):
    skills.ask("My mum's birthday is March 3rd")
    assert "60 days" in skills.ask("How long until my mum's birthday?")
    skills.ask("new habit reading")
    for day, answer in enumerate(("Day one", "2 days", "3 days")):
        skills.clock.now = day * 86400
        assert answer in skills.ask("I did reading today")
    skills.clock.now += 3 * 86400
    assert "Reading, 0 days" in skills.ask("how are my habits")


def test_focus_and_stopwatch(skills):
    skills.ask("Start a focus session")
    skills.clock.now = 1500
    assert "break" in skills.due()[0].say
    skills.clock.now = 1800
    assert "over" in skills.due()[0].say
    assert "1 round." in skills.ask("stop focusing") and skills.due() == []
    skills.ask("start a stopwatch")
    skills.clock.now += 5
    assert "5 seconds" in skills.ask("lap")
    assert "Stopped" in skills.ask("stop")


def test_alarm_and_screen(skills):
    skills.ask("wake me up at 7:30")
    assert skills.settings.alarm == "07:30" and "7:30 AM" in skills.ask("What's my alarm?")
    skills.ask("cancel my alarm")
    assert skills.settings.alarm == ""
    skills.ask("wake me up in 20 minutes")
    assert skills.timers[0][2] == 1200 and skills.settings.alarm == ""
    skills.ask("dim the screen")
    skills.ask("show me the clock")
    skills.ask("sleep from 11 to 7")
    s = skills.settings
    assert (s.brightness, s.mode, s.sleep_from, s.sleep_to) == (0.75, "clock", "23:00", "07:00")


def test_games(skills):
    skills.ask("play trivia")
    for _ in range(5):
        answer = skills.game.now[1]
        result = skills.ask(answer)
    assert "5 out of 5" in result and skills.game is None
    skills.ask("guess my number")
    skills.game.number = 40
    assert skills.ask("fifty") == "Lower." and "2 minutes" in skills.ask("set a timer for two minutes")      # commands still work
    assert skills.answer("Why is the sky blue?") is None and skills.game           # a real question isn't a guess
    assert "2 tries" in skills.ask("Is it 40?")
    skills.ask("tell me a riddle")
    assert "The answer was" in skills.ask("i give up") and skills.game is None
    skills.ask("let me vent")
    skills.ask("my boss was rude")
    assert "988" in skills.ask("I want to die")
    assert "on your side" in skills.ask("that's all")
    for answer in knowledge.rows(knowledge.TRIVIA) + knowledge.rows(knowledge.RIDDLES):
        assert 2 <= len(answer) <= 3 and answer[1]


def test_everything_it_mentions_exists():
    for story in knowledge.STORIES:
        for line in story.splitlines():
            _, sound, feeling = [p.strip() for p in line.split("|")]
            assert (not sound or sound in sounds.SOUNDS) and feeling in EMOTIONS
    for _, feeling, sound in knowledge.SECRETS.values():
        assert (not sound or sound in sounds.SOUNDS) and feeling in EMOTIONS


def test_dates_far_away():
    today = date(2030, 1, 2)
    assert understand.the_date("easter", today) == date(2030, 4, 21)
    assert understand.the_date("thanksgiving", today) == date(2030, 11, 28)
    assert understand.the_date("february 29th", today) == date(2032, 2, 29)
    assert understand.the_date("february 30th", today) is None


# --- the whole robot ------------------------------------------------------------------------
def test_shortcut(rocky):  # noqa: F811
    rocky.wake_up()
    said(rocky, "When I say movie time, turn the volume down, roll two dice and play a cat")
    played = said(rocky, "Movie time!")
    assert "Volume 55 percent." in played and "dice_many" in played and "cat" in played
    said(rocky, "when I say loop, say loop")
    said(rocky, "Loop")                                         # must end
    assert rocky.claude.asked == []


def test_say_again_slower_and_whisper(rocky):  # noqa: F811
    rocky.wake_up()
    paces, make = [], rocky.voice.make
    rocky.voice.make = lambda text, keep=False: paces.append(rocky.voice.pace) or make(text)
    said(rocky, "What time is it?")
    assert said(rocky, "Say that again") == said(rocky, "say that slower") == ["It's 3:04 PM."]
    assert paces == [1, 1, 1.3]
    said(rocky, "whisper")
    assert rocky.volume() == pytest.approx(70 * config.WHISPER)
    said(rocky, "stop whispering")
    rocky.skills.wall = lambda: datetime(2030, 1, 2, 23, 30)
    assert rocky.volume() == pytest.approx(70 * config.LATE_VOLUME)


def test_good_night(rocky):  # noqa: F811
    rocky.wake_up()
    assert "Good night." in said(rocky, "Good night, Rocky")
    assert rocky.state == ASLEEP and rocky.background == ("rain", 1800)


def test_no_internet(rocky):  # noqa: F811
    rocky.wake_up()

    def broken(**_):
        broken.tries += 1
        raise anthropic.APIConnectionError(request=None)
    broken.tries, works = 0, rocky.claude.stream
    rocky.claude.stream = broken
    assert "saved it" in said(rocky, "Why is the sky blue?")[-1]
    assert "Hello!" in said(rocky, "hello there")[-1]
    assert "Did you mean, tell me a joke" in said(rocky, "tell me the joke")[-1]
    assert "rimshot" in said(rocky, "yes")
    assert broken.tries == 1                                    # it doesn't make you wait every time
    rocky.claude.stream = works
    net.reset()
    assert "Hello there." in said(rocky, "answer my saved questions")
    assert rocky.claude.asked[0]["messages"][-1]["content"] == "Why is the sky blue?" and rocky.memory["later"] == []


def test_guests_and_style_reach_claude(rocky):  # noqa: F811
    said(rocky, "remember that I collect stamps")
    said(rocky, "talk like a pirate")
    said(rocky, "talk less")
    assert "collect stamps" in rocky.brain.rules() and "a pirate" in rocky.brain.rules() and "one short sentence" in rocky.brain.rules()
    said(rocky, "guest mode on")
    assert "collect stamps" not in rocky.brain.rules() and "guests" in rocky.brain.rules()


def test_old_weather_when_offline(skills, tmp_path):
    def get(*_, **__):
        raise __import__("requests").ConnectionError
    keep.write("place.json", dict(name="Here", lat=1, lon=1, fahrenheit=False))
    skills.weather = Weather(get)
    assert "can't get the weather" in skills.ask("what's the weather")
    days = [dict(day=d, sky="Rain", high=9, low=2, rain_chance=80) for d in ("Wednesday", "Thursday")]
    keep.write("weather.json", dict(town="Here", now=5, sky="Rain", days=days, at=__import__("time").time() - 7200))
    assert "2 hours ago" in skills.ask("what's the weather") and "Tomorrow: rain" in skills.ask("will it rain tomorrow")
    with pytest.raises(NotReady):
        skills.weather.now()


@pytest.mark.parametrize("text, answer", [
    ("Don't let me forget to call mom at six", "today at 6 PM: call mom"), ("set a reminder for 5 pm to feed the dog", "5 PM: feed the dog"), ("We need more milk", "Added milk"),
    ("how tall is 180 centimeters in feet", "5 feet 11 inches"), ("What's a third of 90?", "30."), ("What day is it tomorrow?", "Thursday, January 3"), ("roll a d20", "You rolled"),
    ("got any jokes?", "?"), ("can you hear me", "I'm here"), ("I'm bored", "Let's play"), ("set volume to max", "100"), ("set an alarm for seven thirty tomorrow morning", "7:30 AM"),
    ("is it a leap year", "No, 2030")])
def test_other_ways_to_say_it(skills, text, answer):
    assert answer in skills.ask(text)


@pytest.mark.parametrize("text", ["We need more time", "I need to get to work", "Don't forget who you are", "What did you do yesterday?", "Undo the last ten years"])
def test_similar_but_different(skills, text):
    assert skills.answer(text) is None


def test_undo(skills):
    skills.ask("add milk to my shopping list")
    skills.ask("remind me to run at 5")
    skills.ask("undo that")
    assert skills.lists.reminders == [] and skills.memory["lists"] == {"shopping": ["milk"]}
    assert "nothing to undo" in skills.ask("And do that.")            # how it's sometimes heard
    skills.ask("remember that I like tea")
    skills.ask("forget that I like tea")
    skills.ask("undo that")
    assert skills.memory["facts"] == []                         # forgetting is for good


def test_timer_changes(skills):
    skills.ask("set a timer for ten minutes")
    assert "15 minutes left" in skills.ask("add five minutes to the timer") and len(skills.timers) == 1
    skills.ask("pause the timer")
    skills.clock.now = 5000
    assert skills.due() == [] and "15 minutes left" in skills.ask("Resim the timer.")     # as it was once heard
    skills.clock.now += 900
    assert len(skills.due()) == 1


def test_weekly(skills):
    assert "every Monday and Thursday at 5 PM" in skills.ask("remind me every monday and thursday at 5 to go to the gym")
    assert "every weekday at 8 AM" in skills.ask("remind me every weekday at 8 to pack lunch")
    skills.nudges_due()
    found = []
    for hour in range(8 * 24):
        skills.clock.now = hour * 3600
        found += [(f"{skills.wall():%a %H}", r.say[8:14]) for r in skills.nudges_due()]
    assert [f for f in found if "go to" in f[1]] == [("Thu 17", "go to "), ("Mon 17", "go to ")]
    assert len([f for f in found if "pack" in f[1]]) == 6


def test_age(skills):
    for date_ in ("June 21st, 1995", "June twenty first, nineteen ninety-five", "the twenty first of June 1995"):
        assert "June 21, 1995. You're 34" in skills.ask("I was born on " + date_)
    skills.clock.now = 171 * 86400
    assert "35" in skills.ask("how old am I")

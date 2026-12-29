"""Rocky's voice, without a microphone, speaker, keys or internet."""
import random
import stat
import threading
from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pytest

from rocky_voice import config, sounds
from rocky_voice.brain import Brain
from rocky_voice.ears import without_name
from rocky_voice.face import NoFace
from rocky_voice.reply import EMOTIONS, Reply, sentences
from rocky_voice.robotize import robotize
from rocky_voice.robot import ASLEEP, AWAKE, MIC_OFF, Robot
from rocky_voice.skills import Skills, length
from rocky_voice.sound_list import SOUNDS
from rocky_voice.store import Memory, Usage


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class Effects:
    def has(self, name):
        return True

    def get(self, name):
        return name, 1


class Speaker:
    def __init__(self):
        self.played = []

    def play(self, sound, rate, volume, stop, mouth=True):
        self.played.append(sound)
        if not mouth or sound in ("thinking", "alarm"):
            stop.wait(0.01) if hasattr(stop, "wait") else None
        return True


class Claude:
    """Stands in for Anthropic's client."""
    def __init__(self, *pieces, stop="end_turn"):
        self.pieces, self.stop, self.asked, self.messages = pieces, stop, [], self

    def stream(self, **request):
        self.asked.append(request)
        return self

    def __enter__(self):
        return SimpleNamespace(text_stream=iter(self.pieces), get_final_message=lambda: SimpleNamespace(stop_reason=self.stop))

    def __exit__(self, *_):
        return False


@pytest.fixture
def rocky(tmp_path):
    clock, memory = Clock(), Memory(tmp_path / "memory.json")
    claude = Claude("[happy 0.8] Hello", " there. Nice day!")
    skills = Skills(memory, clock, lambda: datetime(2030, 1, 2, 15, 4), random.Random(1), Effects())
    brain = Brain(memory, Usage(tmp_path / "usage.json"), claude)
    voice = SimpleNamespace(make=lambda text, keep=False: (text, 0.0))
    robot = Robot(memory, skills, brain, voice, Speaker(), NoFace(quiet=True), clock=clock, effects=Effects())
    robot.claude, robot.path = claude, tmp_path
    yield robot
    robot._pause()


def said(robot, text):
    robot.speaker.played.clear()
    robot.hear(text)
    return robot.speaker.played


@pytest.mark.parametrize("text, seconds", [
    ("ten minutes", 600), ("an hour and a half", 5400), ("twenty five minutes", 1500), ("1 hour and 10 minutes", 4200),
    ("half an hour", 1800), ("two and a half minutes", 150), ("a couple of minutes", 120), ("ninety seconds", 90), ("later", 0)])
def test_lengths(text, seconds):
    assert length(text) == seconds


def test_local_things_never_reach_claude(rocky):
    rocky.wake_up()
    for text in ("What time is it?", "Set a timer for ten minutes.", "How long is left?", "Cancel the timer", "Roll two dice", "Flip a coin",
                 "Volume up", "Set the volume to 40 percent", "What's your name?", "Remember that I like tea", "What do you know about me?",
                 "Play a drumroll", "Make a cat noise", "Stop", "What day is it?", "Rock paper scissors", "Rock", "Tell me a joke", "Start a focus session", "Good night"):
        said(rocky, text)
    assert rocky.claude.asked == []


@pytest.mark.parametrize("text", ["What do you remember about World War Two?", "How do timers work in Python?", "Why do we sleep?",
                                  "How do I turn the volume up on my TV?", "Give me a recipe for soup", "Do you like dogs?",
                                  "What is my name in Japanese?", "Make me a plan for the weekend", "Play devil's advocate"])
def test_real_questions_do_reach_claude(rocky, text):
    rocky.wake_up()
    said(rocky, text)
    assert len(rocky.claude.asked) == 1


def test_timer(rocky):
    said(rocky, "Set a pasta timer for ten minutes")
    rocky.clock.now = 599
    rocky.speaker.played.clear()
    rocky.tick()
    assert rocky.speaker.played == []
    rocky.clock.now = 600
    rocky.tick()
    assert rocky.speaker.played == ["timer_done", "Your pasta timer is done!"]


def test_answer_is_spoken_a_sentence_at_a_time(rocky):
    played = said(rocky, "How are you?")
    assert [p for p in played if p != "thinking"] == ["chirp_happy", "Hello there.", "Nice day!"]
    assert rocky.claude.asked[0]["model"] == config.FAST


def test_chirps_are_occasional(rocky):
    assert "chirp_happy" in said(rocky, "How are you?")
    assert "chirp_happy" not in said(rocky, "And now?")
    assert "coin" in said(rocky, "Flip a coin")      # sounds with a purpose always play
    rocky.clock.now += config.CHIRP_GAP
    assert "chirp_happy" in said(rocky, "And now?")
    rocky.clock.now += config.CHIRP_GAP
    rocky.claude.pieces = ["[happy 0.6] Fine."]
    assert "chirp_happy" not in said(rocky, "And now?")


def test_think_harder(rocky):
    said(rocky, "Think harder about that")
    assert rocky.claude.asked == []
    said(rocky, "Why is the sky blue?")
    said(rocky, "Think harder about that")
    assert rocky.claude.asked[1]["model"] == config.SMART
    assert "sky blue" in rocky.claude.asked[1]["messages"][-1]["content"]


def test_interrupting_remembers_only_what_was_said(rocky):
    rocky.wake_up()
    rocky.claude.pieces = ["[happy 0.3] One. ", "Two. ", "Three. ", "Four. ", "Five. ", "Six. ", "Seven."]
    play = rocky.speaker.play

    def interrupted(sound, *a, **k):
        if sound == "One.":
            rocky.press("")
        return play(sound, *a, **k)
    rocky.speaker.play = interrupted
    played = said(rocky, "Count")
    assert "One." in played and "Two." not in played
    assert "Seven" not in rocky.brain.history[-1]["content"]


def test_memory_is_private_and_can_be_forgotten(rocky):
    said(rocky, "My name is Sam")
    said(rocky, "Remember that my bike is red")
    file = rocky.path / "memory.json"
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert "Sam" in rocky.brain.rules() and "bike is red" in rocky.brain.rules()
    said(rocky, "Tell me something")
    said(rocky, "Forget about my bike")
    assert "bike" not in file.read_text() and rocky.brain.history == []
    said(rocky, "Forget everything")
    assert "Sam" in file.read_text()
    said(rocky, "No")
    said(rocky, "Yes")                              # too late: this isn't answering anything
    assert "Sam" in file.read_text()
    said(rocky, "Forget everything")
    said(rocky, "Yes")
    assert "Sam" not in file.read_text() and "Sam" not in rocky.brain.rules()


def test_names(rocky):
    learned = []
    rocky.wake = SimpleNamespace(learn=learned.append, reset=lambda: None)
    said(rocky, "Your new nickname is Captain Sparky.")
    assert learned[-1] == ["Rocky", "Captain Sparky"]
    said(rocky, "Change your name to Pebbles")
    assert learned[-1] == ["Pebbles", "Captain Sparky"]
    said(rocky, "Forget the nickname Captain Sparky")
    assert learned[-1] == ["Pebbles"]
    assert without_name("Hey, Pebbles, what time is it?", rocky.memory.names) == "what time is it?"


def test_sleep_mic_off_and_shutdown(rocky):
    rocky.mic = SimpleNamespace(open=lambda: opened.append(1), close=lambda: opened.append(0), clear=lambda: None)
    opened = []
    rocky.wake_up()
    rocky.clock.now += config.SLEEP_AFTER + 1
    rocky.tick()
    assert rocky.state == ASLEEP
    rocky.wake_up()
    said(rocky, "Mic off")
    assert rocky.state == MIC_OFF and opened == [0]
    rocky.press("")
    rocky.tick()
    assert rocky.state == AWAKE and opened == [0, 1]
    said(rocky, "Go to sleep")
    assert rocky.state == ASLEEP
    said(rocky, "Shut down")
    assert rocky.shutdown and not rocky.running.is_set()


def test_background_sound(rocky):
    rocky.wake_up()
    said(rocky, "Play the sound of rain for ten minutes")
    assert rocky.player.is_alive() and rocky.background[0] == "rain"
    said(rocky, "What time is it?")
    assert rocky.player.is_alive()                  # carries on after an answer
    rocky.press("")
    rocky.player.join(1)
    assert not rocky.player.is_alive()
    said(rocky, "Play rain for ten minutes")
    rocky.clock.now += 601
    rocky.tick()
    assert rocky.player is None and rocky.background is None


def test_head_button(rocky):
    from rocky_voice.button import HeadButton
    pin = SimpleNamespace()
    HeadButton(rocky, pin)

    def tap():
        pin.when_released()
        rocky.tick()

    def hold():
        pin.when_held()
        pin.when_released()
        rocky.tick()
    tap()
    assert rocky.state == AWAKE
    hold()
    assert rocky.state == MIC_OFF
    tap()
    assert rocky.state == MIC_OFF                   # only a hold turns the microphone on
    hold()
    assert rocky.state == AWAKE
    rocky.go_to_sleep()
    hold()
    assert rocky.state == MIC_OFF


def test_quiet_time(rocky, monkeypatch):
    monkeypatch.setattr(config, "QUIET_LOOK", 0)
    rocky.wake_up()
    assert "quiet for 1 hour" in said(rocky, "Be quiet for an hour")[0]
    assert said(rocky, "What time is it?") == [] and said(rocky, "How are you?") == [] and said(rocky, "Flip a coin") == []
    assert "coin" in rocky.face.shown
    said(rocky, "Set a timer for ten minutes")
    rocky.clock.now += 601
    rocky.tick()
    assert rocky.speaker.played == ["timer_done", "Your timer is done!"]
    said(rocky, "Be quiet")                         # just means stop talking
    assert said(rocky, "You can talk again") == ["I can talk again."]
    said(rocky, "Quiet mode")
    rocky.clock.now += 3601
    assert said(rocky, "What time is it?") == ["It's 3:04 PM."]


def test_alarm_rings_until_pressed(rocky):
    rings = [True]
    rocky.face.ringing, rocky.face.stop_alarm = lambda: rings[0], lambda: rings.__setitem__(0, False)
    threading.Timer(0.1, rocky.press, [""]).start()
    rocky.tick()
    assert rings == [False] and "alarm" in rocky.speaker.played


def test_every_sound_and_feeling_is_real():
    assert set(sounds.FEELING) <= set(EMOTIONS)
    assert set(sounds.FEELING.values()) | set(sounds.ALSO.values()) <= set(SOUNDS)
    assert all(0.5 <= s <= 30 and len(p) <= 450 for _, s, _, p in SOUNDS.values())
    assert sounds.find("sad trombone") == "sad_trombone" and sounds.find("recipe") == ""


@pytest.mark.parametrize("pieces, expected", [
    (["[ha", "ppy 0.7]", " Hi Dr. Lee. It is 3.5", " miles! Bye"], [("Hi Dr. Lee.", "happy"), ("It is 3.5 miles!", "happy"), ("Bye", "happy")]),
    (["No tag here."], [("No tag here.", "neutral")]),
    (["[furious 2] Grr."], [("[furious 2] Grr.", "neutral")]),
    (["[furious 0.9] Grr."], [("Grr.", "neutral")]), ([], [])])
def test_sentences(pieces, expected):
    assert [(r.say, r.emotion) for r in sentences(pieces)] == expected


def test_limits(tmp_path):
    day = [datetime(2030, 1, 31)]
    usage = Usage(tmp_path / "usage.json", lambda: day[0])
    assert usage.take("letters", 90, 100) and not usage.take("letters", 11, 100) and usage.take("letters", 10, 100)
    day[0] = datetime(2030, 2, 1)
    assert usage.take("letters", 100, 100)


def test_google_falls_back_to_piper(tmp_path, monkeypatch):
    import requests

    from rocky_voice.voice import Voice
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setenv("GOOGLE_TTS_KEY", "x")
    asked = []

    def fail(*a, **k):
        asked.append(1)
        raise requests.ConnectionError
    monkeypatch.setattr(requests, "post", fail)
    voice = Voice(Usage(tmp_path / "usage.json"))
    voice._piper = lambda text: (np.zeros(1), 1)
    voice.make("Hello")
    assert voice.last == "piper" and asked == [1]
    monkeypatch.setattr(config, "GOOGLE_LIMIT", 6)
    voice.make("Hello")
    assert asked == [1]                             # over the limit: never asked


def test_robot_voice(rocky):
    rate = 24000
    x = (np.sin(np.arange(rate) / 20) * 0.3).astype(np.float32)
    assert robotize(x, rate, 0) is x
    for strength in (0.2, 0.4, 1):
        y = robotize(x, rate, strength)
        assert len(y) == len(x) and np.abs(y).max() < 1 and np.isfinite(y).all()
    assert rocky.memory["robotic"] == 0
    said(rocky, "Sound a bit more robotic")
    assert rocky.memory["robotic"] == 0.2
    said(rocky, "Use your normal voice")
    assert rocky.memory["robotic"] == 0 and rocky.claude.asked == []


def test_data():
    assert Reply("Hi", "furious", 3).data() == {"say": "Hi", "emotion": "neutral", "intensity": 1.0}


def test_real_face_from_two_threads(tmp_path, monkeypatch):
    monkeypatch.setenv("ROCKY_SETTINGS", str(tmp_path / "settings.json"))
    from rocky_voice.face import RealFace
    face, problems = RealFace(), []

    def draw():
        try:
            for _ in range(40):
                face._do("render")
        except Exception as e:
            problems.append(e)
    thread = threading.Thread(target=draw)
    thread.start()
    while thread.is_alive():
        for name in ("happy", "thinking", "mic_off", "listening"):
            face.show(name)
        face.show("timer", label="Pasta", seconds=5, total=9)
        face.voice(0.5)
    thread.join()
    assert problems == [] and face.ringing() is False


def test_hearing_test_plays_back_and_reports(capsys):
    import numpy as np

    from rocky_voice.__main__ import hearing_test
    played = []

    class Mic:
        def open(self): pass
        def close(self): pass
        def read(self): return np.full(1600, 0.01, np.float32)

    class Listener:
        def reset(self): pass
        def heard(self, block): return block

    class Words:
        used = "Groq"
        def read(self, clip): return "what time is it"

    class Speaker:
        def play(self, clip, *_): played.append(len(clip))

    hearing_test(Mic(), Listener(), Words(), Speaker(), ["Rocky"], tries=1)
    out = capsys.readouterr().out
    assert "very quiet" in out and "(Groq): what time is it" in out and played == [1600]


def test_talking_over_it_stops_it(rocky):
    import numpy as np
    r = rocky
    r.wake_up(greet=False)

    playing = threading.Event()

    class Mic:
        def open(self): pass
        def close(self): pass
        def clear(self): raise AssertionError("that would throw your words away")
        def read(self): return np.zeros(1600, np.float32)

    class Ears:
        def reset(self): pass
        def played(self, block): pass
        def heard(self, block): return playing.is_set()     # you start once it's talking
        def audio(self): return np.ones(800, np.float32)

    class Speaker:
        tap = None
        def play(self, sound, rate, volume, stop, mouth=True):
            playing.set()
            return not stop.wait(2)

    class Voice:
        pace = 1
        def make(self, text, keep=False): return np.zeros(100, np.float32), 16000

    r.mic, r.interrupter, r.speaker, r.voice = Mic(), Ears(), Speaker(), Voice()
    said_ = r.speak([Reply("A very long answer about the sky.", "curious", 0.5), Reply("And there is even more.", "curious", 0.5)])
    assert len(said_) == 1 and r.cut_in is not None and r.speaker.tap is None and not r.watching
    assert r._own_words("a very long answer") and not r._own_words("stop please now") and not r._own_words("stop")

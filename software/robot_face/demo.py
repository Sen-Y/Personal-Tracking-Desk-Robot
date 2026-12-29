"""The list of everything to look at, in the order of the design sheets, and a pretend voice."""
from math import pi, sin

from .faces import FACES, HIDDEN
from .screens import CARDS

CLOCK = ["clock_digital", "clock_analog", "clock_minimal", "full_clock", "alarm_clock", "alarm", "asleep", "sleep_clock",
         "sleep_full"]
FUN = ["music", "rock_paper_scissors", "trivia", "eight_ball",
       "dice", "coin", "focus", "break_time", "santa", "halloween"]
SECTIONS = [
    ("Emotions", [n for n in FACES if n not in HIDDEN]),
    ("Clock and sleep", CLOCK),
    ("Wi-Fi", ["wifi_setup", "connecting", "connected", "failed", "offline"]),
    ("Cards", list(CARDS)),
    ("Fun", FUN),
    ("Status", ["booting", "mic_on", "mic_off", "camera_on", "do_not_disturb", "oops", "night"]),
]
TITLES = {"wifi_setup": "Connect me", "failed": "Couldn't connect", "event": "Next event", "todo": "To-do list",
          "message": "New message", "rain": "Rain warning", "morning": "Morning summary", "eight_ball": "Magic 8 ball",
          "clock_digital": "Eyes and clock, digital", "clock_analog": "Eyes and clock, analog", "clock_minimal": "Eyes and clock, minimal",
          "break_time": "Break time", "focus": "Focus timer", "booting": "Starting up", "oops": "Something went wrong",
          "night": "Night", "sleep_clock": "Asleep, eyes and clock", "sleep_full": "Asleep, big clock",
          "full_clock": "Full-screen clock", "alarm_clock": "Alarm clock", "alarm": "Alarm ringing", "mind_blown": "Mind-blown", "coin": "Coin flip", "music": "Music mode"}


def title(name):
    return TITLES.get(name, name.replace("_", " ").capitalize())


def pretend_voice(t):
    """A loudness that rises and falls like talking. Repeats every 3 seconds."""
    talking = 1 if t % 3 < 2.5 else 0
    return talking * abs(sin(2 * pi * t * 5 / 3)) * (0.6 + 0.4 * sin(2 * pi * t * 2 / 3))

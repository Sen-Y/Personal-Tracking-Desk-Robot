"""Choices and keys. Everything private lives in ~/.config/rocky, outside the project."""
import os
from pathlib import Path

HOME = Path(os.environ.get("ROCKY_HOME", Path.home() / ".config" / "rocky"))
MODELS = Path(os.environ.get("ROCKY_MODELS", Path.home() / ".cache" / "rocky"))

# Voice
VOICE = "en-US-Chirp3-HD-Fenrir"        # any Google voice name works here
PIPER_VOICE = "en_US-ryan-medium"       # offline backup
ROBOTIC = 0                             # 0 natural, 1 full robot. Or say "sound more robotic"

# Little noises around its words. Sounds you ask for, games and timers always play.
CHIRP_FROM = 0.8                        # only feelings at least this strong get a noise
CHIRP_GAP = 90                          # and at most one in this many seconds
QUIET_LOOK = 1.5                        # in quiet time, how long each answer's face stays up
THINKING_AFTER = 1.5                    # seconds before the quiet thinking sound starts
GOOGLE_LIMIT = 900_000                  # letters a month. Google's free amount is 1,000,000

# Brain
FAST = "claude-haiku-5-5"
SMART = "claude-sonnet-5-6"             # only for "think harder"
DAILY_QUESTIONS = 300                   # stops a stuck microphone from spending all day

# Listening
STT = "whisper-large-v3-turbo"
WAKE_THRESHOLD = 0.1                    # higher means fewer false wakes, but more misses
WAKE_BOOST = 2.0
END_OF_SPEECH = 0.6                     # seconds of quiet that mean you've finished
SLEEP_AFTER = 10 * 60                   # seconds without you
LATE = (23, 6)                          # quieter between these hours. None turns that off
LATE_VOLUME = 0.6
WHISPER = 0.45
AFTER_SPEAKING = 0.3                    # keep ignoring the mic while the room goes quiet


# Talking over it
INTERRUPT = True                        # False: only the head or Enter stops it
INTERRUPT_AFTER = 0.2                   # seconds you have to keep talking before it stops
INTERRUPT_SURE = 0.4                    # how sure it must be that it's speech, 0 to 1
INTERRUPT_LOUD = 0.01                   # quieter than this is ignored


# The control on its head
HEAD = "touch"                          # "touch", "button", or "" for none
HEAD_PIN = 26
HOLD = 1.0                              # seconds to hold for the microphone switch


def load_keys():
    """Read KEY=value lines from the private keys file. Real environment variables win."""
    file = HOME / "keys.env"
    if file.exists():
        for line in file.read_text(encoding="utf-8-sig").splitlines():     # Notepad may add a hidden mark
            name, found, value = line.strip().partition("=")
            if found and not name.startswith("#"):
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def key(name):
    return os.environ.get(name, "")


def clock_sure():
    """A Pi has no clock of its own: after losing power it's wrong until it has asked the internet."""
    return not on_pi() or Path("/run/systemd/timesync/synchronized").exists() or Path("/dev/rtc0").exists()


def on_pi():
    """Only a real Pi may be switched off by voice, never the computer you're testing on."""
    try:
        return "Raspberry Pi" in Path("/proc/device-tree/model").read_text()
    except OSError:
        return False

"""Private files: what Rocky remembers, and how much it has used."""
import json
import os
import threading
from datetime import datetime
from pathlib import Path

from . import config


def read(file, default):
    try:
        return json.loads(Path(file).read_text())
    except FileNotFoundError:
        return default
    except ValueError:                      # damaged: keep it to look at, and start fresh
        Path(file).replace(Path(file).with_suffix(".broken"))
        return default


def write(file, data):
    """Only you can read it, and a power cut never leaves half a file."""
    file = Path(file)
    file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    spare = file.with_suffix(".new")
    with os.fdopen(os.open(spare, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    spare.replace(file)


# What you've told it. "Forget everything about me" empties these.
PRIVATE = {"notes": [], "lists": {}, "places": {}, "dates": {}, "habits": {}, "nudges": [], "shortcuts": {}, "later": []}


class Memory:
    def __init__(self, file):
        self.file = file
        self.data = {"name": "Rocky", "nicknames": [], "you": "", "facts": [], "volume": 70, "robotic": config.ROBOTIC, "sounds": True,
                     "pace": 1.0, "whisper": False, "talk": "normal", "style": "", "guest": False, "night_sound": "rain", "light": 1.0, "born": 0,
                     **{k: type(v)() for k, v in PRIVATE.items()}, **read(file, {})}

    def save(self):
        write(self.file, self.data)

    def __getitem__(self, what):
        return self.data[what]

    def __setitem__(self, what, value):
        self.data[what] = value
        self.save()

    @property
    def names(self):
        return [self["name"], *self["nicknames"]]


class Usage:
    """Counts per month or day, so a free amount is never passed."""
    def __init__(self, file, now=datetime.now):
        self.file, self.now, self.lock = file, now, threading.Lock()

    def take(self, what, amount, limit, every="month"):
        """Count it and say yes, or say no if that would go past the limit."""
        period = self.now().strftime("%Y-%m" if every == "month" else "%Y-%m-%d")
        with self.lock:
            data = read(self.file, {})
            used = data[what]["used"] if data.get(what, {}).get("period") == period else 0
            if used + amount > limit:
                return False
            data[what] = {"period": period, "used": used + amount}
            write(self.file, data)
            return True

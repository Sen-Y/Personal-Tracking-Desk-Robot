"""Choices that Rocky remembers, kept in a private file outside the project."""
import json
import os
import re
from dataclasses import asdict, dataclass, fields
from datetime import time
from pathlib import Path

FILE = Path(os.environ.get("ROCKY_SETTINGS", Path.home() / ".config" / "rocky" / "settings.json"))
MODES = ("face", "clock", "full_clock", "alarm_clock")
DAYS = ("daily", "weekdays", "once")
STYLES = ("digital", "analog", "minimal")


@dataclass
class Settings:
    mode: str = "face"               # what to rest on:
                                     #   face         just the eyes
                                     #   clock        small eyes beside a clock
                                     #   full_clock   the time across the whole screen
                                     #   alarm_clock  big time with the date and the next alarm
    clock_style: str = "digital"     # for the clock beside the eyes
    alarm: str = ""                  # rings every day at this time, such as "07:00". Empty means off
    alarm_days: str = "daily"        # daily, weekdays, or once: after ringing it clears itself
    brightness: float = 1.0          # 0 is off, 1 is full
    sleep_brightness: float = 0.25   # used while asleep. 0 turns the screen black
    sleep_from: str = ""             # such as "22:30". Empty means no bedtime
    sleep_to: str = ""               # such as "07:00"

    def change(self, **new):
        """Check and set several at once. Nothing changes if one of them is wrong."""
        known = {f.name for f in fields(self)}
        for name, value in new.items():
            if name not in known:
                raise ValueError(f"There is no setting called {name}")
            if name == "mode" and value not in MODES:
                raise ValueError("mode is one of " + ", ".join(MODES))
            if name == "clock_style" and value not in STYLES:
                raise ValueError("clock_style is one of " + ", ".join(STYLES))
            if name == "alarm_days" and value not in DAYS:
                raise ValueError("alarm_days is one of " + ", ".join(DAYS))
            if "brightness" in name and (isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1):
                raise ValueError(f"{name} goes from 0 to 1")
            if name in ("alarm", "sleep_from", "sleep_to") and value and not (isinstance(value, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value)):
                raise ValueError(f"{name} is a time such as 22:30, or empty")
        for name, value in new.items():
            setattr(self, name, value)
        return self

    def bedtime(self, now):
        """Is this time inside the sleeping hours? They may run past midnight."""
        if not self.sleep_from or not self.sleep_to:
            return False
        start, end, at = time.fromisoformat(self.sleep_from), time.fromisoformat(self.sleep_to), now.time()
        return start <= at < end if start <= end else at >= start or at < end

    def save(self, file=None):
        file = Path(file or FILE)
        file.parent.mkdir(parents=True, exist_ok=True)
        spare = file.with_suffix(".new")
        spare.write_text(json.dumps(asdict(self), indent=2))
        spare.replace(file)          # never leaves a half-written file behind

    @classmethod
    def load(cls, file=None):
        """Read the saved choices. Anything missing or damaged goes back to normal."""
        settings = cls()
        try:
            saved = json.loads(Path(file or FILE).read_text())
        except (OSError, ValueError):
            return settings
        for name, value in saved.items() if isinstance(saved, dict) else ():
            try:
                settings.change(**{name: value})
            except ValueError:
                pass
        return settings

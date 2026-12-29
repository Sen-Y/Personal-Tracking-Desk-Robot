"""The numbers you can change while Rocky runs, kept in a private file outside the project."""
import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

FILE = Path(os.environ.get("ROCKY_TRACKING", Path.home() / ".config" / "rocky" / "tracking.json"))


def number(default, low, high, step, label, unit=""):
    return field(default=default, metadata=dict(low=low, high=high, step=step, label=label, unit=unit))


def switch(default, label):
    return field(default=default, metadata=dict(label=label))


@dataclass
class Tuning:
    speed: float = number(80, 10, 200, 5, "Top speed", "°/s")
    smooth: float = number(0.35, 0.1, 1.5, 0.05, "Smoothness", "s")
    dead_zone: float = number(6, 0, 20, 1, "Ignore moves under", "°")
    eye_reach: float = number(28, 10, 60, 1, "Eyes reach the edge at", "°")
    patience: float = number(5, 1, 30, 1, "Wait before giving up", "s")
    certainty: float = number(0.6, 0.3, 0.95, 0.05, "How sure it's a face")
    camera_view: float = number(62, 30, 120, 1, "Camera's view, side to side", "°")
    camera_delay: float = number(0.08, 0, 0.4, 0.01, "Camera delay", "s")
    pan_middle: float = number(0, -30, 30, 1, "Turn: middle", "°")
    tilt_middle: float = number(0, -30, 30, 1, "Tilt: middle", "°")
    pan_limit: float = number(60, 10, 70, 5, "Turn: limit each way", "°")
    tilt_limit: float = number(15, 5, 20, 1, "Tilt: limit each way", "°")
    pan_backwards: bool = switch(False, "Turn goes the wrong way")
    tilt_backwards: bool = switch(False, "Tilt goes the wrong way")
    upside_down: bool = switch(False, "Camera is upside down")

    def change(self, **new):
        """Check and set several at once. Nothing changes if one of them is wrong."""
        known = {f.name: f for f in fields(self)}
        for name, value in new.items():
            if name not in known:
                raise ValueError(f"There is no setting called {name}")
            info = known[name].metadata
            if "low" not in info:
                if not isinstance(value, bool):
                    raise ValueError(f"{name} is on or off")
            elif isinstance(value, bool) or not isinstance(value, (int, float)) or not info["low"] <= value <= info["high"]:
                raise ValueError(f"{name} goes from {info['low']} to {info['high']}")
        for name, value in new.items():
            setattr(self, name, value)
        return self

    def describe(self):
        """Everything the monitor page needs to draw the controls."""
        return [dict(f.metadata, name=f.name, value=getattr(self, f.name)) for f in fields(self)]

    def save(self, file=None):
        file = Path(file or FILE)
        file.parent.mkdir(parents=True, exist_ok=True)
        spare = file.with_suffix(".new")
        spare.write_text(json.dumps(asdict(self), indent=2))
        spare.replace(file)

    @classmethod
    def load(cls, file=None):
        tuning = cls()
        try:
            saved = json.loads(Path(file or FILE).read_text())
        except (OSError, ValueError):
            return tuning
        for name, value in saved.items() if isinstance(saved, dict) else ():
            try:
                tuning.change(**{name: value})
            except ValueError:
                pass
        return tuning

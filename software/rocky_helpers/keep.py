"""Private files, readable only by you, outside the project."""
import json
import os
from pathlib import Path

HOME = Path(os.environ.get("ROCKY_HOME", Path.home() / ".config" / "rocky"))


def read(name, default):
    try:
        data = json.loads((HOME / name).read_text())
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def write(name, data):
    HOME.mkdir(parents=True, exist_ok=True)
    spare = HOME / (name + ".new")
    spare.unlink(missing_ok=True)
    with os.fdopen(os.open(spare, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(data, f, indent=2)
    spare.replace(HOME / name)

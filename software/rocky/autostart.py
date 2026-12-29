"""Start Rocky by itself whenever the Pi has power.

    python3 -m rocky.autostart --servos --screen --voice --share      # everything after autostart is passed on
    python3 -m rocky.autostart off
"""
import getpass
import os
import subprocess
import sys
from pathlib import Path

NAME = "rocky.service"


def service(python, folder, options):
    quote = lambda t: '"' + str(t).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'
    return f"""[Unit]
Description=Rocky the desk robot

[Service]
WorkingDirectory={str(folder).replace("%", "%%")}
ExecStart={" ".join(map(quote, [python, "-u", "-m", "rocky", "--quiet", *options]))}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
"""


def main():
    options = sys.argv[1:]
    control = lambda *what: subprocess.run(["systemctl", "--user", *what], check=True)
    file = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "systemd" / "user" / NAME
    if not options:
        raise SystemExit(__doc__)
    try:
        if options == ["off"]:
            control("disable", "--now", NAME)
            file.unlink(missing_ok=True)
            return print("Rocky won't start by itself anymore.")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(service(sys.executable, Path(__file__).resolve().parent.parent, options))
        control("daemon-reload")
        control("enable", NAME)
        control("restart", NAME)
        subprocess.run(["loginctl", "enable-linger", getpass.getuser()], check=True)     # start without logging in
    except (OSError, subprocess.CalledProcessError) as problem:
        raise SystemExit(f"That didn't work: {problem}")
    print("Rocky is running, and starts by itself from now on.\nIts link and any problems:  journalctl --user -u rocky -f")


if __name__ == "__main__":
    main()

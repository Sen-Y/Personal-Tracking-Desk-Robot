"""The two servo motors.

Angles are in degrees from the middle, as the camera sees it: pan is positive towards
the right of the picture, and tilt is positive upwards.
"""
import os
import time
from pathlib import Path

PERIOD = 20_000_000                     # nanoseconds: 50 pulses a second
MIDDLE, PER_DEGREE = 1500, 10           # microseconds. Typical for SG90 and MG90S servos
SHORTEST, LONGEST = 700, 2300           # never ask for more than this, whatever the settings say


def pulse(degrees):
    return min(max(MIDDLE + degrees * PER_DEGREE, SHORTEST), LONGEST)


class PretendServos:
    """No motors. `moves_camera` says whether the camera turns along with the pretend head."""
    real = False

    def __init__(self, moves_camera=False):
        self.moves_camera, self.at = moves_camera, None

    def write(self, pan, tilt):
        self.at = (pan, tilt)

    def release(self):
        self.at = None


class PiServos:
    """Real servos on the Pi's own pulse hardware: pan on GPIO 12, tilt on GPIO 13.

    Needs this line in /boot/firmware/config.txt, then a restart:
        dtoverlay=pwm-2chan,pin=12,func=4,pin2=13,func2=4
    """
    real = moves_camera = True

    def __init__(self, chip="/sys/class/pwm/pwmchip0"):
        self.chip = Path(chip)
        if not self.chip.exists():
            raise RuntimeError("The servo pins aren't switched on. Add the dtoverlay line from the README to "
                               "/boot/firmware/config.txt and restart the Pi.")
        self.on = False
        for channel in (0, 1):
            if not (self.chip / f"pwm{channel}").exists():
                (self.chip / "export").write_text(str(channel))
                for _ in range(50):             # the Pi needs a moment to hand over a new channel
                    if os.access(self.chip / f"pwm{channel}" / "enable", os.W_OK):
                        break
                    time.sleep(0.02)

    def _set(self, channel, name, value):
        (self.chip / f"pwm{channel}" / name).write_text(str(int(value)))

    def write(self, pan, tilt):
        for channel, degrees in enumerate((pan, tilt)):
            if not self.on:
                self._set(channel, "duty_cycle", 0)      # the period may not drop below it
                self._set(channel, "period", PERIOD)
            self._set(channel, "duty_cycle", pulse(degrees) * 1000)
            if not self.on:
                self._set(channel, "enable", 1)
        self.on = True

    def release(self):
        """Stop sending pulses, so the motors go quiet and limp."""
        for channel in (0, 1):
            self._set(channel, "enable", 0)
        self.on = False

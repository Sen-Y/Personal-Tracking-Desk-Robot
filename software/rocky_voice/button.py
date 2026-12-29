"""The one control on Rocky's head: a touch sensor or a push button. Only used on a Pi.

Tap:            wake up, interrupt, or stop the alarm
Hold a second:  microphone off, or on again

Touch sensor (TTP223):  power to 3.3 V (never 5 V), ground to ground, signal to GPIO 26 (pin 37)
Push button:            one leg to GPIO 26 (pin 37), the other to ground (pin 39)
"""
from . import config
from .robot import MIC_OFF


class HeadButton:
    def __init__(self, robot, button=None):
        if button is None:
            from gpiozero import Button
            touch = config.HEAD == "touch"      # a touch sensor sends power when touched, a button connects to ground
            button = Button(config.HEAD_PIN, pull_up=not touch, hold_time=config.HOLD, bounce_time=None if touch else 0.03)
        self.robot, self.button, self.held = robot, button, False
        button.when_held, button.when_released = self.hold, self.release

    def hold(self):
        self.held = True
        self.robot.press("m")

    def release(self):
        held, self.held = self.held, False
        # A stray tap must never switch the microphone back on. Only a hold does that.
        if not held and (self.robot.state != MIC_OFF or self.robot.face.ringing()):
            self.robot.press("")


def connect(robot):
    """The head button, or None on an ordinary computer."""
    if not config.HEAD or not config.on_pi():
        return None
    try:
        return HeadButton(robot)
    except Exception as e:
        print("The head button isn't working:", type(e).__name__, e)
        return None

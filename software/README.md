# Rocky's face

Every face, card and status screen for the 320 x 170 display, drawn and animated in Python.

## Try it in a window

Needs Python 3.10 or newer.

```
cd software
pip install -r requirements.txt
python -m robot_face
```

Left and right arrows change the face, up and down jump between sections, 1 / 2 / 3 set how urgent a card is, space blinks, A plays everything, and the eyes follow the mouse.
Start on a certain one with `python -m robot_face timer`.

## Clock, alarm and sleep

Everything here is off until you turn it on, and is remembered in `~/.config/rocky/settings.json`.

| Key | What it does |
|---|---|
| C | Change mode: face, small eyes with a clock, full-screen clock, alarm clock |
| V | Style of the clock beside the eyes: digital, analog, minimal |
| - and + | Brightness. While asleep, this changes the sleeping brightness instead |
| Z | Sleep or wake. Sleep dims the screen and closes the eyes |
| T, S, shift+S | Try the alarm, snooze 9 minutes, stop |
| R | Go to the resting screen |

The file also takes `alarm` (such as `"07:00"`, every day), and `sleep_from` and `sleep_to` for dimming by itself at night. `sleep_brightness` can be 0 for a black screen. The alarm shows on the screen at full brightness, even during sleep, but has no sound yet: play one while `face.ringing` is true.

```python
face.settings.change(mode="alarm_clock", alarm="07:00", sleep_from="22:30", sleep_to="07:00")
face.settings.save()
```

On the real screen, dimming the picture still leaves some glow from the backlight. When the screen is wired up, set the backlight from `face.brightness` and `face.dim_picture = False`.

## Use it from other code

```python
from robot_face import RobotFace

face = RobotFace()                 # or RobotFace(settings=Settings.load()) from robot_face.settings
face.show("happy", seconds=2)      # goes back to neutral by itself
face.show("event", time="10:30", title="Standup", when="in 10 min", level="urgent")
face.look_at(0.5, 0)               # follow a person: -1 to 1, right and down are positive
face.voice = 0.7                   # loudness while "speaking"
picture = face.render()            # a 320 x 170 Pillow image, call about 30 times a second
```

Names it doesn't know show the neutral face, so a bad reply can't crash it.

## Where to change things

| File | What's in it |
|---|---|
| `robot_face/faces.py` | Every emotion as a short list of numbers |
| `robot_face/motion.py` | How each one moves |
| `robot_face/extras.py`, `art.py` | Hearts, sparkles and small pictures |
| `robot_face/screens.py` | Wi-Fi, cards, fun and status screens |
| `robot_face/dots.py` | Colours, dot size, text |

`PITCH` in `dots.py` is the dot size. It is 3 (a 2 px dot and a 1 px gap), because the drawn faces have finer detail than the 5 on the style sheet can show.

## Tests and preview page

`pip install pytest opencv-python-headless`, then `python -m pytest`. `python tools/export_preview.py` builds the preview page in `preview/`.

## Not done yet

It has only run on a computer: not on a Pi, and not on the real screen. The screen's driver and the servos aren't connected. Roboto Condensed is included under the Apache 2.0 licence.

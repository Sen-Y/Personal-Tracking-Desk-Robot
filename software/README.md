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

# Following you

Finds your face with the camera. The eyes move first, then the head turns after them. It all runs on the device: no pictures are saved or sent anywhere.

## Try it on your computer

```
python -m rocky_track --pretend     # a made-up room and person, no camera needed
python -m rocky_track               # your own webcam, with pretend motors
```

A page opens showing what Rocky sees: boxes around faces, which one it follows and how sure it is, its live face, a view from above, a log, and sliders for everything. Changes save themselves in `~/.config/rocky/tracking.json`. **STOP** (or Esc) switches the motors off.

## On the Pi

1. With a current Raspberry Pi OS (Trixie): `sudo apt install python3-picamera2 python3-opencv python3-pil python3-segno`
2. Pan servo signal to GPIO 12 (pin 32), tilt servo signal to GPIO 13 (pin 33). Give the servos their own 5 V supply and join its ground to a Pi ground pin. Have someone who knows electronics check it before powering it.
3. Add `dtoverlay=pwm-2chan,pin=12,func=4,pin2=13,func2=4` to `/boot/firmware/config.txt` and restart. GPIO 18, 19 and 21 stay free for the speaker amp. Turn the headphone jack off with `dtparam=audio=off`, because it can share the same hardware.
4. `python3 -m rocky_track --servos --share`, then open the printed link on your computer. Without `--share` the page only opens on the Pi itself. Anyone on your network with the link can see the camera, so keep it private. It changes at every start.

First run, **before fitting the horns**: press Follow me to turn it off, press Motors on, and the servos go to their middle. Press STOP, unplug the servo power, fit the horns straight ahead, then try small moves with the sliders. If one goes the wrong way, tick its "wrong way" box. Servos can't report where they are, so they always jump to the middle when switched on: keep fingers clear.

Set "Camera's view" to match yours: about 54 for Camera Module 1, 62 for Module 2, 66 for Module 3 and 102 for Module 3 Wide.

The face finder is [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), under the MIT licence in `rocky_track/model/`.

# For working on the code

## Tests and preview page

`pip install pytest`, then `python -m pytest`. `python tools/export_preview.py` builds the preview page in `preview/`.

## Not done yet

It has only run on a computer: not on a Pi, with real servos, or on the real screen, whose driver isn't written yet. Roboto Condensed is included under the Apache 2.0 licence.

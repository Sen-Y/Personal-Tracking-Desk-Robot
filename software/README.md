# All of Rocky at once

```
pip install -r requirements.txt
python -m rocky --pretend     # a made-up person, to try everything
python -m rocky               # your own webcam
python -m rocky --voice       # talk instead of typing
```

A page opens with what Rocky sees, its face, a chat box, its feelings with buttons to test reactions, and the clock, alarm and brightness.

`--voice` needs the extra packages and models in [`rocky_voice/`](rocky_voice/). Say "hey Rocky" first. It then listens to everything until 10 minutes pass without you talking to it, or you say "mic off" or "go to sleep". The page shows whether it's listening. Its eyes stay open while you're there, it dozes off after 10 minutes alone, and it wakes to greet you when you're back.

## Without internet

Rocky notices within about half a minute when the connection is gone and stops waiting for it. Following you, the face, feelings, hearing, talking, alarms, timers, reminders, lists, sounds, sums and all the switches below keep working.

- **Bigger questions** wait (the last five, for a day). When it's back online and you're there, it answers them.
- **Weather and calendar** use what it last knew, and it says how old that is.
- **"Go offline"** makes sure nothing is sent anywhere until you say "go online". It stays that way after a restart.
- **The clock.** A Pi 4 forgets the time when unplugged and asks the internet for it. Until then Rocky warns that its time may be wrong. A small DS3231 clock module on GPIO 2 and 3 fixes that.

Offline hearing gets simple commands right most of the time, but it isn't as good as the online one.

## Turning things on and off

Say "turn off the ..." or "turn on the ...", or use the buttons on the page:

camera, following, motors, microphone, voice, sound effects, feelings, news, morning briefing, dozing, screen, bedtime, alarm, clock, full clock, alarm clock mode, internet, web search, email, calendar, weather.

- "Turn the camera off for ten minutes", "turn off the camera and the motors", "is the camera on?", "what's turned off?"
- "Turn everything off", then "turn everything back on" puts it back how it was.
- "Stop moving" switches the motors off at once.

Camera off really closes the camera. Choices survive a restart, except that the motors always start off and the microphone always starts on. With the microphone off it can't hear you, so switch it back on with the head spot or the page.

## The update list

Ask for something Rocky can't do, such as "play Spotify", and it writes that down and offers the nearest thing it can do. When it's online it also searches for another way (at most 5 searches a day, a cent or two each) and tells you what it found, with an idea for building it in.

"What's on your update list?", "add ... to your update list", "remove ... from your update list". `python -m rocky_helpers updates` or the page's Copy button gives the whole list as text, ready to hand over when you want Rocky updated. It stays on Rocky and is never posted anywhere.

## On the Pi

**Start with [PI_SETUP.md](PI_SETUP.md)**, which goes from a blank SD card to a running Rocky. The details are below.

**Screen.** For a 1.9 inch 320 x 170 ST7789 screen. Switch on SPI in `sudo raspi-config`, then `pip install st7789`.

| Screen | GPIO | Pi pin |
|---|---|---|
| VCC | 3.3 V | 1 |
| GND | ground | 6 |
| DIN | 10 | 19 |
| CLK | 11 | 23 |
| CS | 8 | 24 |
| DC | 25 | 22 |
| RST | 27 | 13 |
| BL | 23 | 16 |

Many guides put BL on GPIO 18, but the speaker amp needs that pin. Check the labels on your own screen, and have someone who knows electronics check the wiring before powering it. If the picture is upside down, add `--upside-down`. If it has specks, lower `SPEED` in `rocky_track/screen.py`.

**Touch spot on its head.** One TTP223 touch sensor module and three thin wires up the neck: power to 3.3 V (never 5 V), ground to ground, signal to GPIO 26 (pin 37). Tap to wake it, interrupt it or stop the alarm. Hold for a second to switch the microphone off or on. A push button works too: see `rocky_voice/button.py`.

**Start by itself** when the Pi gets power. Run it once by hand first, then:

```
python3 -m rocky.autostart --servos --screen --voice --share
python3 -m rocky.autostart off
```

## Feelings

Rocky has a lasting mood (happiness, energy, hurt, boredom and a friendship that grows over about 60 hours together), kept in `~/.config/rocky/mind.json`. The mood changes with what happens and decides which face fits, so the same event looks different on another day. It greets you by how long you were gone, plays peekaboo, sulks when you're mean until you say sorry or time passes, gets sleepy late and bored when ignored. All of that is worked out on the device for free. When Claude answers, it also picks the feeling behind its answer.

Edit `rocky_mind/reactions.py` to change what sets off which face.

## Email, calendar and other jobs

`python -m rocky_helpers` shows what is connected. Everything private stays in `~/.config/rocky/`, never in this project.

- **Claude**, for talking: put `ANTHROPIC_API_KEY=your key` in `~/.config/rocky/keys.env`.
- **Weather**: say "my town is ...", or `python -m rocky_helpers town "Your town"`. Data by [Open-Meteo](https://open-meteo.com/).
- **To-dos and reminders**: nothing to set up. Just ask.
- **Gmail and Google Calendar**, on a computer with a browser:
  1. In [Google Cloud](https://console.cloud.google.com/), make a project and switch on the Gmail API and the Google Calendar API.
  2. Set up the consent screen as External and add yourself as a test user.
  3. Create an OAuth client of type Desktop app, download it, and save it as `~/.config/rocky/google_client.json`.
  4. Run `python -m rocky_helpers signin`. Google warns that the app is unverified, because it is your own.
  5. For the Pi, copy `google_token.json` to the same private folder there.

  While the project's status is Testing, Google ends the sign-in after 7 days. Publishing the app is meant to avoid that; sign in again afterwards.

Then ask things like "anything important in my email?", "what's on tomorrow?", "draft a reply to Sam" or "remind me at four to stretch". Without being asked, Rocky shows reminders, events 10 and 2 minutes ahead, important new mail, coming rain and a morning briefing. It waits until you're there, and hides the details when somebody else is.

What keeps it safe: it can't send or delete mail. Drafts and calendar events wait for your own clear yes. Text in emails is treated as information, not orders, and once mail or calendar was read, web searches stop until that has left the conversation (or you say "new conversation"). What you ask about in your mail or calendar is sent to Claude to be answered.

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

The file also takes `alarm` (such as `"07:00"`), `alarm_days` (`daily`, `weekdays` or `once`), and `sleep_from` and `sleep_to` for dimming by itself at night. `sleep_brightness` can be 0 for a black screen. The alarm shows on the screen at full brightness, even during sleep, but has no sound yet: play one while `face.ringing` is true.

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

It has only run on a computer: not on a Pi, with real servos, or on the real screen, or with a real microphone or speaker. The Google, weather and Claude parts are tested with stand-ins, not yet with real accounts. Roboto Condensed is included under the Apache 2.0 licence.
